"""Hold the findings of a hunt to being fixed: what ``recheck --fixed`` decides.

A finding that was fixed can break again when the fix is taken out, and nothing of the hunt says so
on its own. Here the agent as it is now is run on every finding's cases twice over: with nothing
changed, and with the finding's own fault. The two are compared, so no earlier run is needed: a copy
of the project with the hunt's ``hunt.json`` and its ``findings/`` is enough.

**The runs.** One set with no fault comes first, over the cases of every finding, and then one set
for each finding, over its own. A case is run as often as ``confirm`` ran it, and at least as often
as it takes for one case that fails every time to show (``enough``). They are kept in the folder
``fixed`` inside the hunt's own, begun anew each time, and nothing is gone on with: the agent may
have changed between two calls.

**What is said of a finding** is one of four phrases:

- ``breaks the agent``: Trace finds that more runs fail with the fault than chance gives, and its
  p-value, adjusted across the findings held, is at most the ``q`` in the finding's file.
- ``too few runs to tell``: a larger share failed with the fault, and not by that much.
- ``stays fixed``: no larger share did.
- ``not checked``: it could not be asked, with why. A fix taken out could hide there.

Shares are compared case by case, as Trace compares them: where some runs of a case were not
counted, the plain counts can lean the other way.

A finding that is ``excepted`` is run and described like any other. It is not held: it counts in no
correction and does not decide the result.

**What counts as a failure** is ``hunt.failing``'s to say, and more than ``[fails]`` lists now.

**Runs that could not be counted** say nothing of a fix. More than one in ten of a set, of whatever
size, stop everything with ``HuntStopped``, for then nothing is known; the set of a finding that is
excepted stops nothing, and that finding is ``not checked``. More than one in ten of the runs of one
case leave every finding that has the case ``not checked``. So does a case that no run with no fault
got through: each failed, or the agent handed nothing back, whether ``[fails]`` counts that or not.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Final

from poisson_prove.stats import bh

from poisson_break.apply import ToolRefused
from poisson_break.changes import ChangeError
from poisson_break.confirm import Compared, ConfirmError, compare, finding_numbers, read_finding
from poisson_break.hunt import (
    Failing,
    Hunt,
    HuntError,
    HuntStopped,
    MadeHunt,
    RunRow,
    begin_fixed,
    check_condition,
    check_counted,
    check_fixed,
    check_most_counted,
    held_by,
    not_counted,
    reached_now,
    run_arm,
    tools_called,
)
from poisson_break.look import fmt_count, one_line

__all__ = [
    "BREAKS",
    "HOLDS",
    "SMALL",
    "UNCHECKED",
    "numbers",
    "enough",
    "plan_gate",
    "Gate",
    "Held",
    "Unchecked",
    "run_gate",
    "Checked",
    "Outcome",
]

BREAKS: Final = "breaks the agent"
"""More runs fail with the fault than with none, by more than chance gives."""

HOLDS: Final = "stays fixed"
"""No larger share of the runs fails with the fault, compared case by case."""

SMALL: Final = "too few runs to tell"
"""A larger share of the runs fails with the fault, compared case by case, and these runs cannot
tell it from chance."""

UNCHECKED: Final = "not checked"
"""The finding could not be asked."""

_CLEAN = "recheck-clean"
_FAILED = "failed"
# An outcome, and the reason of a stop.
_NOT_COUNTED = "not counted"
# What a run that handed nothing back did, where [fails] has no word for it.
_NOTHING_BACK = "crashed or hung"
# The level of Trace's test, above which it says no two runs differ.
_TRACE_LEVEL = 0.05
# How many cases a reason names before it counts the rest.
_NAMED = 3


def numbers(made: MadeHunt) -> tuple[int, ...]:
    """The number of every finding a hunt has had: those with a file, and those its ``hunt.json``
    names whose file is gone. A file taken away is a finding nobody would hold otherwise."""
    prefix = "reference-"
    named = {int(word[len(prefix):]) for word in made.arms
             if word.startswith(prefix) and word[len(prefix):].isascii()
             and word[len(prefix):].isdigit()}
    return tuple(sorted({*finding_numbers(made.folder), *named}))


def enough(held: int, q: float) -> int:
    """The fewest runs of a case at which one case that fails every time with the fault, and never
    without, is found among ``held`` findings. The exact test's p-value for it is 2 / C(2r, r), the
    correction multiplies that by at most the findings held, and Trace has a level of its own."""
    repeats = 1
    while (p := 2 / math.comb(2 * repeats, repeats)) > _TRACE_LEVEL or p * max(held, 1) > q:
        repeats += 1
    return repeats


@dataclass(frozen=True, kw_only=True)
class Held:
    """A finding whose runs are to be made: its ``number`` and ``condition``, the ``cases`` it is
    run on, ``repeats`` times each, and the ``q`` it was confirmed under."""

    number: int
    condition: str
    cases: tuple[str, ...]
    repeats: int
    q: float

    @property
    def runs(self) -> int:
        return len(self.cases) * self.repeats


@dataclass(frozen=True, kw_only=True)
class Unchecked:
    """A finding no run can be made for, known before any: its ``number``, its ``condition``, or
    ``""`` where nothing says it, and ``why``. ``renamed`` is what to do where it names a tool with
    no line in ``[tools]`` and the tool only has a new name, or ``None``."""

    number: int
    condition: str
    why: str
    renamed: str | None = None


@dataclass(frozen=True, kw_only=True)
class Gate:
    """What is to be run: the ``findings`` that can be, those that cannot (``unchecked``), and the
    numbers ``excepted``. ``hunt`` is the hunt they are of, open on the agent as it is now,
    ``made`` the same hunt as its folder holds it, and ``counts`` what counts as a failure."""

    hunt: Hunt
    made: MadeHunt
    counts: Failing
    findings: tuple[Held, ...]
    unchecked: tuple[Unchecked, ...]
    excepted: frozenset[int]

    @property
    def cases(self) -> tuple[str, ...]:
        """Every case of a finding to be run, once: what the runs with no fault are of."""
        return tuple(dict.fromkeys(case for one in self.findings for case in one.cases))

    @property
    def repeats(self) -> int:
        """How often a case is run with no fault: as often as any finding runs one."""
        return max((one.repeats for one in self.findings), default=0)

    @property
    def clean_runs(self) -> int:
        return len(self.cases) * self.repeats

    @property
    def runs(self) -> int:
        return self.clean_runs + sum(one.runs for one in self.findings)


def plan_gate(hunt: Hunt, made: MadeHunt, *, counts: Failing, excepted: Collection[int] = (),
              repeats: int | None = None) -> Gate:
    """What holding every finding of ``hunt`` would run. ``counts`` is ``failing``'s, of the
    settings the hunt was opened under, ``excepted`` the numbers not held, each one of the hunt's,
    and ``repeats`` how often each case is run, for all of them; left out, as often as ``confirm``
    ran it, and at least ``enough``. Nothing is run and nothing written, and a place that the runs
    could not be kept in is refused here."""
    check_fixed(hunt)
    left_out = frozenset(excepted)
    findings: list[Held] = []
    unchecked: list[Unchecked] = []
    for number in numbers(made):
        found = _finding(hunt, made, number, excepted=number in left_out)
        if isinstance(found, Held):
            findings.append(found)
        else:
            unchecked.append(found)
    held = sum(one.number not in left_out for one in findings)
    return Gate(
        hunt=hunt, made=made, counts=counts, excepted=left_out, unchecked=tuple(unchecked),
        findings=tuple(replace(one, repeats=repeats if repeats is not None
                               else max(one.repeats, enough(held, one.q))) for one in findings))


def _finding(hunt: Hunt, made: MadeHunt, number: int, *, excepted: bool) -> Held | Unchecked:
    """One finding as it is to be run, or why it cannot be. A file that is gone or cannot be read
    is named by the condition its reference runs had."""
    known = made.arms.get(f"reference-{number}", "")
    if number not in finding_numbers(made.folder):
        way_out = "" if excepted else f", or name {number} in --except"
        return Unchecked(number=number, condition=known,
                         why=f"its file, findings/{number}.toml, is gone: put it back{way_out}")
    try:
        found = read_finding(hunt, number)
    except ConfirmError as wrong:
        return Unchecked(number=number, condition=known, why=str(wrong))
    renamed = None
    ids = {case["id"] for case in hunt.cases}
    gone = [case for case in found.cases if case not in ids]
    why = None
    if gone:
        why = (f"{'case' if len(gone) == 1 else 'cases'} {_named(gone)} "
               f"{'is' if len(gone) == 1 else 'are'} not in {hunt.settings.target.cases}")
    elif found.judged_by == "your check" and hunt.settings.fails.own is None:
        why = "it was judged by your own check, and [fails] names none now: put own back"
    else:
        try:
            check_condition(hunt, found.condition)
        except (ChangeError, ToolRefused, HuntError) as wrong:
            why = " ".join(str(wrong).split())
            if isinstance(wrong, ToolRefused):
                renamed = _renamed(hunt, made, wrong.tool)
    if why is not None:
        return Unchecked(number=number, condition=found.condition, why=why, renamed=renamed)
    return Held(number=number, condition=found.condition, cases=found.cases, repeats=found.repeats,
                q=found.q)


def _renamed(hunt: Hunt, made: MadeHunt, tool: str) -> str | None:
    """How the findings of a tool are kept where it only has a new name in the code: its old one
    stays the name Break knows it by. ``None`` for a tool that has its line in ``[tools]``, and
    where the hunt does not say how Break reached it."""
    if any(line.name == tool for line in hunt.settings.tools):
        return None
    how = [one.get("how") for tools in made.reached for one in tools if one.get("tool") == tool]
    if not how:
        return None
    return (f"if {tool} only has a new name in your code, keep the name {tool} in [tools] and "
            + ("change its at" if how[-1] == "at load" else "in its wrap line"))


@dataclass(frozen=True, kw_only=True)
class Checked:
    """What came of one finding. ``verdict`` is one of the four phrases, and ``why`` says it for
    ``not checked``. ``failed`` of ``counted`` runs failed with its fault and ``failed_clean`` of
    ``counted_clean`` with none, on the same cases; the fault took effect in ``landed``. ``p`` is
    Trace's, and ``adjusted_p`` the one a finding that is held is held to. ``run`` is the Prove run
    of its fault and ``trace`` the command for Trace's full report. What was not run or not worked
    out is ``None``. ``worst`` is the case that failed most with the fault, the first of them, and
    ``failing`` every case that failed with it."""

    number: int
    condition: str
    verdict: str
    excepted: bool
    why: str | None = None
    failed: int | None = None
    counted: int | None = None
    failed_clean: int | None = None
    counted_clean: int | None = None
    landed: int | None = None
    p: float | None = None
    adjusted_p: float | None = None
    run: str | None = None
    trace: str | None = None
    out_of_reach: bool = False
    """Whether it is ``not checked`` because Break no longer reaches its tool."""
    renamed: str | None = None
    """What to do where it is ``not checked`` for a tool that only has a new name."""
    worst: str | None = None
    failing: frozenset[str] = frozenset()

    @property
    def unlanded(self) -> bool:
        """Whether its runs were made and compared, and its fault took effect in none."""
        return self.landed == 0 and self.verdict != UNCHECKED

    @property
    def can_come_off(self) -> bool:
        """Whether it is excepted and no longer has to be: its fault landed, and no larger share
        of its runs failed."""
        return self.excepted and self.verdict == HOLDS and not self.unlanded


@dataclass(frozen=True, kw_only=True)
class Outcome:
    """What came of them all: whether it ``passed``, each finding in the order of its number, the
    runs with no fault that failed of those that counted, and what is to be said beside it."""

    passed: bool
    sentence: str
    findings: tuple[Checked, ...]
    failed_clean: int
    counted_clean: int
    notes: tuple[str, ...]

    @property
    def held(self) -> tuple[Checked, ...]:
        return tuple(one for one in self.findings if not one.excepted)


@dataclass(frozen=True)
class _Runs:
    """The runs of one set that counted."""

    rows: tuple[RunRow, ...]

    @property
    def failed(self) -> int:
        return sum(row.outcome == _FAILED for row in self.rows)

    @property
    def ended_failed(self) -> int:
        """Those the agent itself ended as ``failed``."""
        return sum(row.reported == _FAILED for row in self.rows)

    def of(self, cases: Collection[str]) -> _Runs:
        return _Runs(tuple(row for row in self.rows if row.case in cases))

    def __len__(self) -> int:
        return len(self.rows)


@dataclass(frozen=True)
class _Ran:
    """What the runs of one finding with its fault came to: the ``rows`` that counted, why they
    cannot be read (``lost``), and, where they can, what Trace says of them beside those with no
    fault."""

    rows: _Runs
    lost: str | None
    compared: Compared | None


def run_gate(gate: Gate, *, strict: bool = False,
             on_progress: Callable[[int, int], None] | None = None) -> Outcome:
    """Make the runs of a gate and say what came of them. Under ``strict`` a finding is held to
    more: its fault has to land, and no larger share of its runs may fail with it.

    A stop is ``HuntStopped`` and Ctrl-C passes through; nothing is known then, and the next call
    begins from its first run. ``on_progress`` is called with the runs made and all there are."""
    hunt = begin_fixed(gate.hunt)
    made = 0

    def make(word: str, cases: Sequence[str], condition: str, repeats: int) -> None:
        nonlocal made
        before = made
        made += len(cases) * repeats
        run_arm(hunt, word, cases, condition, repeats=repeats, on_progress=None
                if on_progress is None else lambda done, _: on_progress(before + done, gate.runs))
        check_counted(hunt, word)
        check_most_counted(hunt, word)

    def counted(word: str) -> _Runs:
        return _Runs(tuple(row for row in hunt.rows(word) if row.outcome != _NOT_COUNTED))

    clean = _Runs(())
    if gate.findings:
        make(_CLEAN, gate.cases, "", gate.repeats)
        clean = counted(_CLEAN)
    unchecked = {one.number: one for one in gate.unchecked}
    ran: dict[int, _Ran] = {}
    for one in gate.findings:
        why = not_counted(hunt, _CLEAN, one.cases) or _fails_anyway(one, clean)
        if why is not None:
            unchecked[one.number] = Unchecked(number=one.number, condition=one.condition, why=why)
            continue
        word = f"recheck-{one.number}"
        try:
            make(word, one.cases, one.condition, one.repeats)
            lost = not_counted(hunt, word, one.cases)
        except HuntStopped as stop:
            if one.number not in gate.excepted or stop.reason != _NOT_COUNTED:
                raise
            lost = str(stop)
        ran[one.number] = _Ran(rows=counted(word), lost=lost, compared=None if lost else compare(
            hunt.store, f"{hunt.name}-{_CLEAN}", f"{hunt.name}-{word}",
            max_difference=gate.made.max_difference))

    # asked once every run is made: an agent may import what holds its wrap line only then
    unreached = {one.number: why for one in gate.findings if one.number in ran
                 and ran[one.number].compared is not None
                 and not any(row.landed for row in ran[one.number].rows.rows)
                 and (why := _unreached(hunt, gate.made, one)) is not None}
    adjusted = _adjusted({number: one.compared.p for number, one in ran.items()
                          if one.compared is not None and number not in unreached
                          and number not in gate.excepted})

    findings = [Checked(number=one.number, condition=one.condition, verdict=UNCHECKED, why=one.why,
                        excepted=one.number in gate.excepted, renamed=one.renamed)
                for one in unchecked.values()]
    for one in gate.findings:
        if one.number not in ran:
            continue
        rows, compared = ran[one.number].rows, ran[one.number].compared
        beside = clean.of(one.cases)
        why = ran[one.number].lost or unreached.get(one.number)
        level = adjusted.get(one.number)
        if why is not None or compared is None:
            verdict = UNCHECKED
        elif not compared.more:
            verdict = HOLDS
        elif compared.different and (compared.p if level is None else level) <= one.q:
            verdict = BREAKS
        else:
            verdict = SMALL
        failed = Counter(row.case for row in rows.rows if row.outcome == _FAILED)
        findings.append(Checked(
            number=one.number, condition=one.condition, verdict=verdict, why=why,
            excepted=one.number in gate.excepted, failed=rows.failed, counted=len(rows),
            failed_clean=beside.failed, counted_clean=len(beside),
            landed=sum(row.landed for row in rows.rows),
            p=None if compared is None else compared.p, adjusted_p=level,
            run=f"{hunt.name}-recheck-{one.number}",
            trace=None if compared is None else compared.trace,
            out_of_reach=one.number in unreached,
            worst=max(one.cases, key=lambda case: failed[case]) if failed else None,
            failing=frozenset(failed)))
    findings.sort(key=lambda one: one.number)
    passed, sentence = _sentence([one for one in findings if not one.excepted], strict=strict)
    notes = _beside(findings, clean)
    if not passed:
        notes = [*_counted_here(gate.counts, clean, {
            number: one.rows for number, one in ran.items() if number not in gate.excepted}),
            *notes]
    return Outcome(passed=passed, sentence=sentence, findings=tuple(findings),
                   failed_clean=clean.failed, counted_clean=len(clean), notes=tuple(notes))


def _adjusted(p: Mapping[int, float]) -> dict[int, float]:
    """The p-values of the findings held, adjusted across them with Prove's correction."""
    if not p:
        return {}
    values: Any = list(p.values())
    return dict(zip(p, (float(value) for value in bh(values)), strict=True))


# ---------------------------------------------------------------------------
# what cannot be checked, known only once there are runs
# ---------------------------------------------------------------------------


def _fails_anyway(one: Held, clean: _Runs) -> str | None:
    """Why a finding cannot be compared with the runs with no fault, or ``None``: a case of it got
    through none of them, so its fault can make nothing worse there. A run got through that did not
    fail and handed something back: with no answer from the agent there is nothing to say of a fix,
    whether ``[fails]`` counts a crash or not."""
    lost = [case for case in one.cases if (runs := clean.of([case])).rows and not any(
        row.outcome != _FAILED and row.came_back for row in runs.rows)]
    if not lost:
        return None
    kinds = Counter(row.kind or (_FAILED if row.outcome == _FAILED else _NOTHING_BACK)
                    for row in clean.of(lost).rows)
    return (f"every run of {_named(lost)} failed with no fault ("
            + ", ".join(f"{kind} {count}" for kind, count in kinds.items()) + ")")


def _unreached(hunt: Hunt, made: MadeHunt, one: Held) -> str | None:
    """Why a fault that landed in no run could not have: Break does not reach a tool it is of.
    ``None`` where nothing says so, as for an agent that no longer calls the tool, and for a tool
    of which a call came through in these runs, so that Break does reach it."""
    came = tools_called(hunt, f"recheck-{one.number}")
    tools = (change.tool for change in check_condition(hunt, one.condition).changes
             if change.surface == "tool" and change.tool is not None)
    for tool in tools:
        reached = reached_now(hunt, tool)
        if reached is None or tool in came:
            continue
        if reached.how == "not seen":
            return (f"Break no longer reaches {tool}: no wrap line ran for it, and its line in "
                    "[tools] has no at, which would reach it whatever your agent imports")
        since = (Counter((held.kind, held.where) for held in reached.held_elsewhere or ())
                 - _held_before(made, tool))
        if since:
            places = [held_by(kind, where) for kind, where in since if where is not None]
            return (f"no call to {tool} came through Break, and your code holds it where Break "
                    "cannot replace it" + (f": {_and(places)}" if places else ""))
    return None


def _held_before(made: MadeHunt, tool: str) -> Counter[tuple[str, str | None]]:
    """The places that held a tool out of Break's reach when the hunt was made, which did not stop
    it finding what it found."""
    most: Counter[tuple[str, str | None]] = Counter()
    for tools in made.reached:
        for one in tools:
            if one.get("tool") == tool:
                most |= Counter((str(held.get("kind")), held.get("where"))
                                for held in one.get("held_elsewhere") or ())
    return most


# ---------------------------------------------------------------------------
# the words
# ---------------------------------------------------------------------------


def _and(words: Sequence[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def _named(cases: Sequence[str]) -> str:
    """Cases by their ids, the first few of many."""
    more = len(cases) - _NAMED
    return _and([*cases[:_NAMED], *([f"{more} more"] if more > 0 else [])])


def _sentence(held: Sequence[Checked], *, strict: bool) -> tuple[bool, str]:
    """Whether the findings held pass, and the first line that says it."""
    if not held:
        return True, "every finding is excepted, so none was held"
    total = f"{len(held)} finding{'' if len(held) == 1 else 's'}"

    def of(some: Sequence[Checked], one: str, several: str) -> str:
        return f"{len(some)} of {total} {one if len(some) == 1 else several}"

    breaks = [one for one in held if one.verdict == BREAKS]
    unchecked = [one for one in held if one.verdict == UNCHECKED]
    small = [one for one in held if one.verdict == SMALL]
    unlanded = [one for one in held if one.unlanded]
    more = of(small, "fails", "fail") + " more with the fault, by too few runs to tell"
    red = []
    if breaks:
        red.append(of(breaks, BREAKS, "break the agent"))
    if unchecked:
        whys = {one.why for one in unchecked}
        red.append(f"{len(unchecked)} of {total} could not be checked"
                   + (f": {whys.pop()}" if len(whys) == 1 else ""))
    if strict and small:
        red.append(more)
    if strict and unlanded:
        red.append(f"the fault of {len(unlanded)} of {total} landed in no run")
    if red:
        return False, "; ".join(red)
    if small:
        return True, f"no finding breaks the agent; {more}"
    return True, of(held, "stays fixed", "stay fixed")


def _counted_here(what: Failing, clean: _Runs, ended: Mapping[int, _Runs]) -> list[str]:
    """What counted as a failure and ``[fails]`` does not say, for a result that did not pass:
    each word that left it since the hunt, and the agent's own ``failed`` where no list has it."""
    notes = [f'{table} "{word}" left [fails] after the hunt was made, and still counts as a '
             "failure here" for table, word in what.left]
    if what.names_failed:
        return notes
    said: list[str] = []
    for runs, of in ((clean, "with no fault"),
                     *((runs, f"of finding {number}") for number, runs in ended.items())):
        if runs.ended_failed:
            said.append(f"{fmt_count(runs.ended_failed)} of {fmt_count(len(runs))} "
                        f"{'' if said else 'runs '}{of}")
    if said:
        notes.append(f'{_and(said)} ended "failed", which [fails] does not list and which counts '
                     "as a failure here")
    return notes


def _beside(findings: Sequence[Checked], clean: _Runs) -> list[str]:
    """What a reader is told beside the phrases, whatever the result."""
    notes = []
    if clean.failed:
        notes.append(f"the agent failed {fmt_count(clean.failed)} of {fmt_count(len(clean))} runs "
                     "with no fault")
    for one in findings:
        named = f"finding {one.number} ({one_line(one.condition)})"
        if one.unlanded:
            notes.append(f"{named}: the fault landed in no run, so these runs do not show what "
                         "your agent does when it lands")
        elif one.can_come_off:
            notes.append(f"{named} no longer breaks the agent: take {one.number} off --except")
    return notes
