"""Confirming findings: the confirm stage, the findings it leaves, replaying one, and rechecking
a fix.

A hunt ends with **candidates**: conditions that failed more than the control in the few runs a
search gave them. A candidate is not a finding. ``write_candidates`` keeps a hunt's candidates,
best first, in its ``candidates.json``, and ``confirm`` tests them.

**The design is fixed before the first run.** One control arm, every case the control did not
set aside, each a number of times with no change; one arm for each candidate, the same cases the
same number of times under that candidate; all on seeds no earlier stage used. Every case is in
every arm, so no case is chosen for having failed, and the candidates share the one control arm.
``design`` works it out and runs nothing. ``confirm`` writes it to the hunt's ``confirm.json``
before the stage's first run, and a stage that stopped is taken up again under what was written,
whatever the settings say by then. ``read_stages`` reads the stages written, each a ``Stage``
with the rows the store holds of each of its arms, and runs nothing.

**Break computes none of the numbers.** The arms are Prove runs in the hunt's store. Each
candidate's arm is put to Trace once, against the control arm, as a command::

    python -m poisson_trace fix-check OLD NEW --store STORE --event failed --inputs all \\
        --max-mde X --json

run with the Python Break runs on, in the hunt's folder, and what is read is the JSON document
it prints: never its exit code. The difference, its interval, the p-value, the verdict, the
direction and the count of repeats that would decide are Trace's. The candidates are tested
together, so their p-values are adjusted together with Prove's ``bh``. A failure share is two of
Trace's counts, divided, and that is all the arithmetic here. ``ask_trace`` is the one place
Trace's test is asked for and its document read.

**The verdicts,** one for each candidate, in a ``Tested``: ``confirmed`` when Trace says
*different*, the candidate's arm failed more, and the adjusted p-value is at or under ``q``;
``too small to tell`` when Trace says so, with Trace's count of repeats; and ``not confirmed``
otherwise, with a note where there is something to say: ``failed less``, ``not after the
correction``, or ``nothing to compare`` when no case is left with an outcome in both arms.
``confirm(hunt, repeats=N)`` asks again about the candidates the latest stage called *too small
to tell*: a new stage with its own control arm, on new seeds, read on its own.
``finished_stage`` gives the latest stage's answer when nothing of it is left to run or write,
and runs nothing. An arm that ends with none of its runs counted stops ``confirm`` and
``recheck`` there (``check_counted`` of the runs module), since nothing can be read from it.

**A finding** is a confirmed candidate, numbered within the hunt from 1 in the order confirmed,
written to ``findings/<n>.toml`` and read back equal (``write_finding``, ``read_finding``). Each
gets a **reference arm**: the unchanged agent under the finding's condition, every case again,
on fresh seeds, run at the end of ``confirm``. A finding's file is written before its reference
arm runs, and ``reference`` runs whatever is missing of them.

``replay`` runs one finding once, on the case that failed most in its confirm arm and on a seed
it failed on, and stores nothing. ``recheck`` runs every finding on the agent as it is now, over
the cases and repeats of its reference arm, puts the reference arm and the new one to Trace, and
reads Trace's verdict and direction as one of four phrases: ``fails less``, ``fails more``,
``no significant difference``, ``too small to tell``. With ``old``, a second way in, the old and
the new agent are both run now and compared with each other.

**Trace is required, at ``TRACE_VERSION`` or later.** Before any run of ``confirm`` or
``recheck``, Trace is asked for its version, which must be at or above ``TRACE_VERSION`` in the
order PEP 440 gives versions, and then for a check of two runs of one row each that Break writes
in a temporary folder, whose document must carry the schema this module reads. Trace missing,
older than that, at a version this module cannot read, or printing another schema is refused
there, with nothing run and nothing stored. Break requires Trace on every Python it installs
on, so Trace is missing only where Break was installed without its requirements.

A refusal of this module's own is a ``ConfirmError``: one line, with ``reason``, one of
``REASONS``. All but ``trace answer`` are raised before any run; ``trace answer`` is a document
Break could not read after the arms ran, and the arms are kept. What the runs module raises
(``HuntStopped``, ``HuntError``) and Ctrl-C pass through as they are, with every finished run
stored: the same call again runs what is missing.
"""

from __future__ import annotations

import contextlib
import datetime
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, fields, replace
from pathlib import Path
from types import MappingProxyType
from typing import Any, Final

from poisson_prove import Episode
from poisson_prove.stats import bh
from poisson_prove.store import EpisodeRecord, RunManifest, Store

from poisson_break import records
from poisson_break.changes import ChangeError, Condition, parse
from poisson_break.changes import name as _name_of
from poisson_break.hunt import (
    ControlSummary,
    Hunt,
    HuntError,
    Target,
    _run_unstored,
    _store,
    begin_command,
    check_cases,
    check_counted,
    command,
    control,
    first_seed,
    open_held,
    open_hunt,
    read_control,
    run_arm,
    unfinished,
)
from poisson_break.reapply import _RUN_NAME
from poisson_break.settings import Settings, _key_text, _quoted, plan_confirm

__all__ = [
    "TRACE_VERSION",
    "ConfirmError",
    "write_candidates",
    "read_candidates",
    "design",
    "Design",
    "confirm",
    "finished_stage",
    "references_left",
    "Confirmation",
    "read_stages",
    "Stage",
    "Tested",
    "Finding",
    "write_finding",
    "read_finding",
    "read_findings",
    "finding_numbers",
    "short_command",
    "reference",
    "replay",
    "Replayed",
    "holds_runs_of",
    "case_replayed",
    "recheck",
    "Rechecked",
    "planned_recheck",
    "PlannedRecheck",
    "ask_trace",
    "compare",
    "Compared",
    "trace_installed",
    "check_trace",
]

TRACE_VERSION: Final = "0.1.0"
"""The oldest version of Trace this module reads. A later Trace is read too, for as long as its
``fix-check`` document carries ``FIX_CHECK_SCHEMA``."""

FIX_CHECK_SCHEMA: Final = "poisson-trace.fix-check/2"
"""The name of the document Trace's ``fix-check --json`` prints, as this module reads it."""

CANDIDATES_SCHEMA: Final = "poisson_break.candidates/1"
"""The name of the shape of ``candidates.json``; its first key."""

CONFIRM_SCHEMA: Final = "poisson_break.confirm/1"
"""The name of the shape of ``confirm.json``; its first key."""

FINDING_SCHEMA: Final = "poisson_break.finding/1"
"""The name of the shape of a finding's file; its first key."""

REASONS: Final = ("trace missing", "trace version", "trace schema", "trace answer",
                  "no candidates", "no control", "nothing to ask again", "unfinished",
                  "unknown finding")
"""Why this module refused, as ``ConfirmError.reason`` says it."""

VERDICTS: Final = ("confirmed", "not confirmed", "too small to tell")
"""What the confirm stage says of a candidate."""

NOTES: Final = ("failed less", "not after the correction", "nothing to compare")
"""What a candidate that is not confirmed may carry beside its verdict."""

PHRASES: Final = ("fails less", "fails more", "no significant difference", "too small to tell")
"""What a recheck says of a finding."""

_TRACE = "poisson_trace"
_TRACE_VERDICTS = ("different", "no significant difference", "too small to tell")
_TRACE_DIRECTIONS = ("failed less in new", "failed more in new", "no direction")
_DIFFERENT, _NOT_DIFFERENT, _TOO_SMALL = _TRACE_VERDICTS
_LESS, _MORE, _NO_DIRECTION = _TRACE_DIRECTIONS
_CANDIDATES_FILE = "candidates.json"
_CONFIRM_FILE = "confirm.json"
_FINDINGS_FOLDER = "findings"
_HUNT_FILE = "hunt.json"
_DAY = 86_400
_YOUR_CHECK = "your check"


# ---------------------------------------------------------------------------
# the refusal
# ---------------------------------------------------------------------------


class ConfirmError(ValueError):
    """This module's refusal: one plain line, and ``reason``, one of ``REASONS``.

    ``trace missing``, ``trace version`` and ``trace schema`` say Trace cannot be used as it
    is; ``no candidates`` and ``no control`` that there is nothing to confirm yet;
    ``nothing to ask again`` and ``unfinished`` that a stage cannot be begun now; and
    ``unknown finding`` that a finding is not there to be read. Each of those is raised before
    any run. ``trace answer`` is an answer from Trace that Break could not read, and can come
    after the arms ran, which are kept."""

    def __init__(self, message: str, *, reason: str) -> None:
        if reason not in REASONS:
            raise ValueError(f"a refusal's reason is one of {', '.join(REASONS)}, not {reason!r}")
        super().__init__(" ".join(str(message).split()))
        self.reason = reason


# ---------------------------------------------------------------------------
# what the module hands back
# ---------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class Design:
    """A confirm stage before it runs: who is run on what, and what it costs.

    ``cases`` are the case ids every arm holds, and ``repeats`` how many times each. ``arms``
    is each arm's own word with its condition by name, the control arm first with no condition:
    ``("confirm-control", "")``, then ``("confirm-1", <name>)`` for the first candidate.
    ``confirm_runs`` is the stage's runs, ``reference_per_finding`` the runs of one finding's
    reference arm, ``reference_runs`` those of all of them were every candidate confirmed, and
    ``runs`` the sum: the counts ``plan_confirm`` gives. ``dollars`` and ``reference_dollars``
    price ``confirm_runs`` and ``reference_runs`` at what one control run cost, and are ``None``
    when the settings give no prices and when no control run gave a token count."""

    cases: tuple[str, ...]
    repeats: int
    arms: tuple[tuple[str, str], ...]
    confirm_runs: int
    reference_per_finding: int
    reference_runs: int
    runs: int
    dollars: float | None
    reference_dollars: float | None


@dataclass(frozen=True, kw_only=True)
class Tested:
    """One candidate, tested: a candidate, never a finding.

    ``number`` is the candidate's own, from 1 as written, ``condition`` its name, and ``arm``
    the Prove run it ran in. ``verdict`` is one of ``VERDICTS`` and ``note`` one of ``NOTES`` or
    ``None``. ``rate`` and ``control_rate`` are the failure shares of its arm and of the control
    arm over the cases Trace compared; ``difference``, ``lo`` and ``hi`` Trace's difference and
    its interval; ``p`` Trace's p-value and ``adjusted_p`` Prove's adjustment of it across the
    stage's candidates. ``repeats_needed`` and ``inputs_needed`` are Trace's counts of what
    would decide, there when the verdict is ``too small to tell`` and the control did not fail
    every run. ``left_out`` is Trace's count
    of the cases it left out, by why; ``flagged`` the cases Trace flagged as changed on their
    own; ``no_outcome`` the cases with no run that has an outcome in one of the two arms, read
    from the stored rows. A candidate with ``nothing to compare`` has no numbers. ``landing`` is
    in how many runs of its arm the condition reached the agent, as ``Hunt.landing`` counts them;
    ``confirm`` always fills it in."""

    number: int
    condition: str
    arm: str
    verdict: str
    note: str | None
    rate: float | None
    control_rate: float | None
    difference: float | None
    lo: float | None
    hi: float | None
    p: float | None
    adjusted_p: float | None
    repeats_needed: int | None
    inputs_needed: int | None
    left_out: Mapping[str, int]
    flagged: tuple[str, ...]
    no_outcome: tuple[str, ...]
    landing: Mapping[str, Any] | None = None


@dataclass(frozen=True, kw_only=True)
class Finding:
    """A confirmed candidate, as its file holds it.

    ``number`` is the finding's, within the hunt from 1 in the order confirmed; ``hunt`` the
    hunt's name; ``condition`` the condition by name. ``cases``, ``repeats`` and ``stage`` are
    the confirm stage it was confirmed in, and ``arm`` and ``control_arm`` its two Prove runs.
    ``rate``, ``control_rate``, ``difference``, ``lo``, ``hi``, ``p`` and ``adjusted_p`` are the
    tested candidate's, and ``q`` the level it was held to. ``kinds`` counts the failure kinds
    seen in its arm and ``signals`` the three signals over it; ``judged_by`` is ``your check``
    when a failed run of its arm was judged by the user's own check, and ``break`` otherwise.
    ``flagged`` and ``left_out`` are Trace's. ``reference`` names its reference arm, ``replay``
    is the command that replays it, and ``trace`` the Trace command for its full report, or ``""``
    where the hunt no longer holds the stage it was confirmed in."""

    number: int
    hunt: str
    condition: str
    cases: tuple[str, ...]
    repeats: int
    stage: int
    arm: str
    control_arm: str
    rate: float | None
    control_rate: float | None
    difference: float | None
    lo: float | None
    hi: float | None
    p: float | None
    adjusted_p: float | None
    q: float
    kinds: Mapping[str, int]
    signals: Mapping[str, int]
    judged_by: str
    flagged: tuple[str, ...]
    left_out: Mapping[str, int]
    reference: str
    replay: str
    trace: str


@dataclass(frozen=True, kw_only=True)
class Confirmation:
    """What a confirm stage came to: its number, its ``design``, every candidate ``tested``, in
    the candidates' order, and the ``findings``: one for each candidate confirmed, and none for
    any other."""

    stage: int
    design: Design
    tested: tuple[Tested, ...]
    findings: tuple[Finding, ...]


@dataclass(frozen=True, kw_only=True)
class Replayed:
    """One finding, run once and stored nowhere: the ``finding``'s number, the ``case`` and the
    ``seed`` it ran on, its ``outcome`` (``ok``, ``failed`` or ``not counted``), the failure
    ``kind`` or ``None``, and its ``calls`` in order, each with the change applied to it."""

    finding: int
    case: str
    seed: int
    outcome: str
    kind: str | None
    calls: tuple[records.Call, ...]
    error: str | None = None
    """For a run that was not counted, its one line of error in full: the line a stored row of it
    carries, with the text of an error or of what was handed back, which a stored row leaves
    out. For a run that crashed, what the agent raised: the error's type, its message, and the
    file and line of the agent's own code, which no stored row carries. ``None`` for any other
    run."""
    reported: str | None = None
    """The outcome the agent itself reported, or ``None`` where it reported none. ``failed`` beside
    an ``outcome`` of ``ok`` is a run the agent ended so and that was counted as no failure, since
    ``[fails] outcomes`` does not list the word."""
    applied: tuple[records.Applied, ...] = ()
    """Each change of the finding's condition, in its order, with whether it took effect in this run
    and, for a change on a tool, the first call it took effect on."""


@dataclass(frozen=True, kw_only=True)
class Rechecked:
    """One finding, rechecked on the agent as it is now.

    ``finding`` is its number and ``condition`` its condition by name. ``phrase`` is one of
    ``PHRASES``. ``before`` and ``now`` are the two Prove runs Trace compared: the finding's
    reference arm, or the old agent's arm when one was given, and the arm run now.
    ``rate_before`` and ``rate_now`` are their failure shares over the cases Trace compared;
    ``difference``, ``lo``, ``hi`` and ``p`` are Trace's, and ``adjusted_p`` Prove's adjustment
    across the findings rechecked. ``repeats_needed`` is Trace's count when the phrase is
    ``too small to tell``. ``ended_failed_before`` and ``ended_failed_now`` are how many runs of
    each the agent ended as ``failed`` and were counted as no failure, since ``[fails] outcomes``
    did not list the word: the two rates leave them out of the failures.
    ``left_out`` is Trace's count of the cases it left out and
    ``no_outcome`` the cases with no run that has an outcome in one of the two arms.
    ``gap_days`` is how far apart Trace says the two runs started, in days: ``None`` when both
    were run now, side by side, and when Trace could not read a start. ``trace`` is the Trace
    command for the full report. ``landing_before`` and ``landing_now`` are in how many runs of
    each arm the condition reached the agent, as ``Hunt.landing`` counts them; ``recheck`` always
    fills them in."""

    finding: int
    condition: str
    phrase: str
    before: str
    now: str
    rate_before: float
    rate_now: float
    difference: float
    lo: float | None
    hi: float | None
    p: float
    adjusted_p: float
    repeats_needed: int | None
    left_out: Mapping[str, int]
    no_outcome: tuple[str, ...]
    gap_days: float | None
    trace: str
    ended_failed_before: int = 0
    ended_failed_now: int = 0
    landing_before: Mapping[str, Any] | None = None
    landing_now: Mapping[str, Any] | None = None


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------


def _of(hunt: object) -> Hunt:
    if not isinstance(hunt, Hunt):
        raise TypeError(f"this runs in a hunt that is open, not in {type(hunt).__name__}")
    return hunt


def _check_progress(on_progress: object) -> None:
    if on_progress is not None and not callable(on_progress):
        raise HuntError("on_progress is not something that can be called with the runs done "
                        "and the runs asked for")


def _plural(count: int, one: str, many: str | None = None) -> str:
    return f"{count} {one if count == 1 else (many or one + 's')}"


def _env_of(hunt: Hunt) -> dict[str, tuple[Any, ...]]:
    """The ``[vary.env]`` table as reading a condition's name takes it: the settings' own, and
    for a hunt opened again the values it was made or run with that the settings dropped."""
    return dict(hunt._env)


def _canonical(hunt: Hunt, condition: object) -> str:
    """A condition's canonical name, from the condition or from a name of it in any spelling.
    ``ChangeError`` passes through for one the catalogue cannot read."""
    if isinstance(condition, Condition):
        condition = _name_of(condition)
    if not isinstance(condition, str):
        raise ChangeError(f"a condition is a Condition or its name, not "
                          f"{type(condition).__name__}")
    return _name_of(parse(condition, env=_env_of(hunt)))


def _write_text(path: Path, text: str) -> None:
    """Write a file whole, through a temporary one, so a reader never finds half."""
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def _write_json(path: Path, data: Mapping[str, Any]) -> None:
    _write_text(path, json.dumps(data, indent=2, allow_nan=False) + "\n")


def _read_only(counts: Mapping[str, int]) -> Mapping[str, int]:
    return MappingProxyType(dict(counts))


# ---------------------------------------------------------------------------
# what the store holds
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Row:
    """One stored row, as far as this module reads it."""

    case: str
    seed: int
    outcome: str | None
    record: records.RunRecord


def _unread(run_id: str) -> str:
    return f'the run "{run_id}" could not be read from the hunt\'s store'


class _Stored:
    """A hunt's stored rows, read through Prove's own store, each run read once for as long as
    it holds as many rows as when it was read. A store that cannot be read is a ``HuntError`` of
    one line naming what could not be."""

    def __init__(self, hunt: Hunt) -> None:
        self._name = hunt.name
        self._store = Store(hunt.store)
        self._read: dict[str, tuple[int, list[_Row]]] = {}

    def runs(self) -> list[str]:
        with _store(f'the store of the hunt "{self._name}" could not be read'):
            return list(self._store.runs())

    def count(self, run_id: str) -> int:
        with _store(_unread(run_id)):
            return self._store.count(run_id) if run_id in self._store.runs() else 0

    def holds(self, run_id: str, cells: int) -> bool:
        """Whether the run holds every row it was made for."""
        return self.count(run_id) >= cells

    def made(self, run_id: str) -> datetime.datetime | None:
        """When the run was made, as Prove's store wrote it down; ``None`` for a run that is
        not there or whose time cannot be read."""
        if run_id not in self.runs():
            return None
        try:
            when = datetime.datetime.fromisoformat(
                self._store.manifest(run_id).created_at.replace("Z", "+00:00"))
        except (ValueError, OSError):
            return None
        return when if when.tzinfo is not None else when.replace(tzinfo=datetime.UTC)

    def rows(self, run_id: str) -> list[_Row]:
        count = self.count(run_id)
        if count == 0:
            return []
        known = self._read.get(run_id)
        if known is not None and known[0] == count:
            return known[1]
        rows: list[_Row] = []
        with _store(_unread(run_id)):
            held = self._store.read(run_id).to_dict("records")
        for row in held:
            try:
                record = records.RunRecord.from_dict(row["meta"][records.META_KEY])
            except (KeyError, TypeError, records.RecordError):
                raise HuntError(f'the run "{run_id}" holds a row with no record Break can '
                                "read") from None
            outcome = row["outcome"]
            rows.append(_Row(case=record.case, seed=int(row["seed"]),
                             outcome=outcome if isinstance(outcome, str) else None,
                             record=record))
        self._read[run_id] = (count, rows)
        return rows

    def ended_failed(self, run_id: str) -> int:
        """How many of a run's rows the agent ended as ``failed`` and were counted as no
        failure."""
        return sum(row.outcome == "ok" and row.record.target_outcome == "failed"
                   for row in self.rows(run_id))

    def no_outcome(self, runs: Sequence[str], cases: Sequence[str]) -> tuple[str, ...]:
        """The cases with no row that has an outcome in one of ``runs``, in the cases' order."""
        counted = [{row.case for row in self.rows(run_id) if row.outcome is not None}
                   for run_id in runs]
        return tuple(case for case in cases if any(case not in have for have in counted))


# ---------------------------------------------------------------------------
# Trace: the command, its document, and the check before any run
# ---------------------------------------------------------------------------


def _trace(words: Sequence[str], folder: Path) -> str:
    """Run Trace's command with the Python Break runs on, in ``folder``, and hand back what it
    printed. Its exit code is not read, here or anywhere."""
    try:
        done = subprocess.run([sys.executable, "-m", _TRACE, *words], cwd=folder,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", check=False)
    except OSError as wrong:
        raise ConfirmError(f"Trace's command could not be started ({type(wrong).__name__})",
                           reason="trace missing") from wrong
    return done.stdout


def _command(old_run: str, new_run: str, store: Path | str, max_difference: float) -> list[str]:
    """The words of Trace's test of two stored runs, as Break asks for it and as a finding
    shows it: every flag the reading rests on stated, and no level, so Trace's own is used."""
    return ["fix-check", old_run, new_run, "--inputs", "all", "--event", "failed",
            "--max-mde", repr(float(max_difference)), "--store", str(store)]


def _shown_command(old_run: str, new_run: str, store: Path | str, max_difference: float) -> str:
    return shlex.join(["poisson-trace", *_command(old_run, new_run, store, max_difference)])


def _from_here(store: Path) -> str | None:
    """``store`` as a path from the folder the command runs in, when that folder holds it, else
    ``None``. Folders are compared as the places they are, not by name, so one reached through a
    symlink is the folder it leads to. A path of one word starts with ``./``: Trace's ``--store``
    also takes the name of a store ``trace.toml`` names, and a name holds no slash. So does one
    that opens with a dash, which would read as an option."""
    if not store.is_absolute():
        return None
    with contextlib.suppress(OSError, RuntimeError):  # a loop of links, or a folder gone
        for path in (store, store.resolve()):
            for folder in path.parents:
                short = path.relative_to(folder)
                if ".." not in short.parts and folder.exists() and folder.samefile(Path()):
                    bare = len(short.parts) > 1 and not str(short).startswith("-")
                    return str(short) if bare else f"./{short}"
    return None


def short_command(command: str) -> str:
    """Trace's command for a finding with the path after ``--store`` taken from the folder this
    runs in, where that folder holds the store, and every other word as it was. Where it does
    not, or the text holds no such path, the command as it was given."""
    try:
        words = shlex.split(command)
        at = words.index("--store") + 1
        short = _from_here(Path(words[at]))
    except (ValueError, IndexError):
        return command
    return command if short is None else shlex.join([*words[:at], short, *words[at + 1:]])


_REFUSALS = ("refused", "stopped")
"""The verdicts of a document Trace prints in place of its test when it refuses or is stopped."""

_REFUSED = "it refused to compare them"


def _no_answer(why: str, old_run: str, new_run: str) -> ConfirmError:
    return ConfirmError(f"Trace gave no answer Break can read for {old_run} against {new_run}: "
                        f"{why}. The runs are kept", reason="trace answer")


_ROUNDING = 1e-12
"""A difference in share this small is none: adding up the cases rounds by less."""


def _is_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _is_count(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _held(doc: Mapping[str, Any]) -> str | None:
    """What is wrong with a document as this module reads one, or ``None``."""
    if doc.get("schema") != FIX_CHECK_SCHEMA:
        return f"its schema is not {FIX_CHECK_SCHEMA}"
    if doc.get("verdict") not in _TRACE_VERDICTS:
        return "its verdict is a word Trace does not have"
    if doc.get("direction") not in _TRACE_DIRECTIONS:
        return "its direction is a word Trace does not have"
    if doc["verdict"] == _DIFFERENT and doc["direction"] == _NO_DIRECTION:
        return "it says the runs are different, in no direction"
    test, difference, rows = doc.get("test"), doc.get("difference"), doc.get("rows")
    if not isinstance(test, Mapping) or not _is_number(test.get("p")):
        return "it has no p-value"
    if not isinstance(difference, Mapping) or not _is_number(difference.get("points")):
        return "it has no difference"
    for bound in ("lo", "hi"):
        if bound not in difference or not (difference[bound] is None
                                           or _is_number(difference[bound])):
            return "its difference has no interval"
    if not isinstance(rows, Mapping):
        return "it does not count the runs compared"
    for side in ("old", "new"):
        counted = rows.get(side)
        if (not isinstance(counted, Mapping) or not _is_count(counted.get("failed"))
                or not _is_count(counted.get("runs")) or counted["runs"] == 0):
            return "it does not count the runs compared"
    if "guidance" not in doc or not (doc["guidance"] is None
                                     or isinstance(doc["guidance"], Mapping)):
        return "it does not say what would decide"
    guidance = doc["guidance"] or {}
    for key in ("repeats", "inputs"):
        if not (guidance.get(key) is None or _is_count(guidance.get(key))):
            return "it does not say what would decide"
    inputs = doc.get("inputs")
    left_out = inputs.get("left_out") if isinstance(inputs, Mapping) else None
    if not isinstance(left_out, Mapping) or not all(
            isinstance(key, str) and _is_count(value) for key, value in left_out.items()):
        return "it does not count the cases left out"
    changes = doc.get("changes")
    listed = changes.get("rows") if isinstance(changes, Mapping) else None
    if not isinstance(listed, list):
        return "it does not list the cases one by one"
    for row in listed:
        config = row.get("config") if isinstance(row, Mapping) else None
        if (not isinstance(config, Mapping) or not isinstance(config.get("case"), str)
                or "flag" not in row):
            return "it does not list the cases one by one"
    if "gap_seconds" not in doc or not (doc["gap_seconds"] is None
                                        or _is_number(doc["gap_seconds"])):
        return "it does not say how far apart the runs started"
    return None


def ask_trace(store: Path | str, old_run: str, new_run: str, *, max_difference: float,
              folder: Path | str | None = None) -> Mapping[str, Any] | None:
    """Ask Trace for its test of two runs of ``store``, ``old_run`` against ``new_run``, and
    hand back the document it printed: the one place Trace's test is asked for and read.

    Trace is run as ``python -m poisson_trace fix-check OLD NEW --inputs all --event failed
    --max-mde X --store STORE --json``, with the Python Break runs on, so the Trace installed
    beside Break answers and not one found on ``PATH``. ``X`` is ``max_difference``, the largest
    difference worth finding. It runs in ``folder``, by default the folder the store is in,
    which for a hunt is the hunt's own: a ``trace.toml`` anywhere else changes nothing. The
    store is handed to Trace by its whole path, so it is found from whichever folder that is.

    The document is read whatever the command's exit code. ``None`` means Trace refused to
    compare the two runs, in either of the forms a refusal takes: nothing printed, or one
    document whose ``verdict`` is ``refused`` or ``stopped``, whatever its schema. Anything else
    printed that is not a document of ``FIX_CHECK_SCHEMA`` with the fields this module reads is a
    ``ConfirmError`` with the reason ``trace answer``."""
    kept = Path(store).absolute()
    where = Path(folder) if folder is not None else kept.parent
    printed = _trace([*_command(old_run, new_run, kept, max_difference), "--json"], where)
    if not printed.strip():
        return None
    try:
        doc = json.loads(printed)
    except ValueError:
        raise _no_answer("what it printed is not JSON", old_run, new_run) from None
    if not isinstance(doc, dict):
        raise _no_answer("what it printed is not a document", old_run, new_run)
    if doc.get("verdict") in _REFUSALS:
        return None
    wrong = _held(doc)
    if wrong is not None:
        raise _no_answer(wrong, old_run, new_run)
    return doc


@dataclass(frozen=True, kw_only=True)
class Compared:
    """What Trace says of two runs of one store. ``more`` is whether the second failed more than
    the first, compared case by case, and ``different`` whether they differ by more than chance
    gives, before any correction for asking several times. ``p`` is the p-value of its test, and
    ``trace`` the command that prints its full report."""

    more: bool
    different: bool
    p: float
    trace: str


def compare(store: Path | str, old_run: str, new_run: str, *, max_difference: float) -> Compared:
    """Trace's answer on two runs of ``store`` that share a case, read: ``ask_trace`` with what
    it says in this module's words. Trace refusing to compare them is a ``ConfirmError`` with the
    reason ``trace answer``."""
    doc = ask_trace(store, old_run, new_run, max_difference=max_difference)
    if doc is None:
        raise _no_answer(_REFUSED, old_run, new_run)
    # shares that are the same can come out of the sum over the cases a rounding error apart
    more = doc["direction"] == _MORE and float(doc["difference"]["points"]) > _ROUNDING
    return Compared(more=more, different=doc["verdict"] == _DIFFERENT, p=float(doc["test"]["p"]),
                    trace=_shown_command(old_run, new_run, store, max_difference))


def _installed_version(folder: Path) -> str | None:
    """What ``python -m poisson_trace --version`` says its version is, or ``None`` when no
    Trace answered."""
    words = _trace(["--version"], folder).split()
    if len(words) >= 2 and words[0] == "poisson-trace":
        return words[1]
    return None


_VERSION = re.compile(r"(\d+(?:\.\d+)*)(?:(a|b|rc)(\d+))?(?:\.post(\d+))?(?:\.dev(\d+))?")
_PRE = {"a": 0, "b": 1, "rc": 2}


def _version_key(version: str) -> tuple[Any, ...] | None:
    """Where ``version`` stands in the order PEP 440 gives versions, or ``None`` when it is not
    in the form this module reads: numbers joined by dots, then ``aN``, ``bN`` or ``rcN``, then
    ``.postN``, then ``.devN``, each of the three optional. Anything else is not read, a local
    label (``+...``) and a leading ``v`` among them.

    Release numbers compare as numbers and missing ones are zero, so ``0.1`` is ``0.1.0``. A
    ``.dev`` release comes before the release it leads to, a pre-release before its final
    release, and a ``.post`` release after it."""
    read = _VERSION.fullmatch(version)
    if read is None:
        return None
    numbers, letter, pre, post, dev = read.groups()
    release = [int(number) for number in numbers.split(".")]
    while len(release) > 1 and release[-1] == 0:
        release.pop()
    if letter is not None:
        before = (_PRE[letter], int(pre))
    elif post is None and dev is not None:
        before = (-1, 0)  # a .dev of the release itself comes before its first pre-release
    else:
        before = (len(_PRE), 0)
    return (tuple(release), before, -1 if post is None else int(post),
            (1, 0) if dev is None else (0, int(dev)))


def _reads(found: str | None) -> bool:
    """Whether a Trace that says its version is ``found`` is one this module reads: a version
    it can read, at or above ``TRACE_VERSION``. ``None``, no Trace, is not."""
    if found is None:
        return False
    key, oldest = _version_key(found), _version_key(TRACE_VERSION)
    return key is not None and oldest is not None and key >= oldest


def trace_installed(folder: Path | str | None = None) -> tuple[str | None, bool]:
    """The Trace installed beside Break, and whether ``confirm`` and ``recheck`` take it: the
    version ``python -m poisson_trace --version`` says, or ``None`` when no Trace answers, and
    whether that version is one this module reads, at or above ``TRACE_VERSION``.

    Trace is asked for its version and nothing else, with the Python Break runs on, in
    ``folder`` (by default the folder the caller is in). Nothing is run or stored, and nothing
    is refused: a Trace that cannot be started is no Trace. The schema of Trace's document is
    not asked for here; ``confirm`` and ``recheck`` hold it before their first run."""
    try:
        found = _installed_version(Path(folder) if folder is not None else Path.cwd())
    except ConfirmError:
        found = None
    return found, _reads(found)


def _write_probe(store: Store) -> tuple[str, str]:
    """Two runs of one case and one row each, ``ok`` in the first and ``failed`` in the second,
    in the shape a hunt's arms have. No agent is run."""
    names = ("probe-before", "probe-after")
    for seed, (run_id, outcome) in enumerate(zip(names, ("ok", "failed"), strict=True)):
        failed = outcome == "failed"
        record = records.RunRecord(
            hunt="probe", stage="confirm", arm=run_id, case="probe",
            condition=records.Condition(name="", changes=()),
            failure=records.Failure(
                kind="failed" if failed else None,
                signals=records.Signals(gave_up=0, retry_storm=0, over_budget=0)),
            selection=records.Selection(strategy="screen", probability=1),
            calls=(), judged_by="break", target_outcome=None)
        episode = Episode(outcome=outcome, t=0.0, horizon=1.0,
                          meta={records.META_KEY: record.to_dict(), "case_id": "probe"})
        store.create_run(RunManifest(
            run_id=run_id, target_id="poisson_break.confirm:probe", t_unit="seconds",
            run_salt="probe", axis_types={"case": "categorical"}, backend="poisson-break",
            environment={"hunt": "probe", "stage": "confirm"}))
        store.append(run_id, [EpisodeRecord.from_episode(
            episode, run_id=run_id, config={"case": "probe"}, seed=seed, replicate_index=0,
            wall_time=0.0)])
        store.mark_complete(run_id)
    return names


def check_trace(hunt: Hunt) -> None:
    """Hold Trace to the versions and the schema this module reads, before any run: its
    version first, then its answer to a check of two runs Break writes in a temporary folder.
    ``confirm`` and ``recheck`` ask it themselves; it is here for a caller with something to say
    before either is begun, as the command has its plan. Nothing of the hunt is run or stored.
    Refused with the reason ``trace missing``, ``trace version`` or ``trace schema``."""
    found = _installed_version(hunt.folder)
    if found is None:
        raise ConfirmError("Trace is not installed beside Break, and confirming a finding and "
                           "rechecking one are Trace's test: python -m poisson_trace --version "
                           "printed no version", reason="trace missing")
    if _version_key(found) is None:
        raise ConfirmError(f"Trace says its version is {found}, which Break cannot read as a "
                           f"version, and this Break reads Trace {TRACE_VERSION} or later",
                           reason="trace version")
    if not _reads(found):
        raise ConfirmError(f"Trace {found} is installed, and this Break reads Trace "
                           f"{TRACE_VERSION} or later", reason="trace version")
    with tempfile.TemporaryDirectory(prefix="poisson-break-") as temporary:
        folder = Path(temporary)
        before, after = _write_probe(Store(folder / "store"))
        try:
            answer = ask_trace(folder / "store", before, after,
                               max_difference=hunt.settings.confirm.max_difference,
                               folder=folder)
        except ConfirmError:
            answer = None
    if answer is None:
        raise ConfirmError(f"Trace {found} answered a check of two runs with something other "
                           f"than a {FIX_CHECK_SCHEMA} document, which is what this Break "
                           "reads", reason="trace schema")


# ---------------------------------------------------------------------------
# the candidates
# ---------------------------------------------------------------------------


def write_candidates(hunt: Hunt, conditions: Iterable[Condition | str]) -> None:
    """Keep the hunt's candidates, best first, in its ``candidates.json``, for ``confirm`` to
    read: each with its number from 1 and its condition by name.

    Refused, with nothing written and the reason ``no candidates``: no condition at all, a
    condition twice (by its canonical name, so in any spelling), the empty condition, which is
    the control, more conditions than the settings' ``candidates``, and writing again once a
    confirm stage is on disk, since its design is fixed."""
    hunt = _of(hunt)
    if isinstance(conditions, str | Condition) or not isinstance(conditions, Iterable):
        raise ConfirmError("candidates are given as a list of conditions",
                           reason="no candidates")
    names: list[str] = []
    for condition in conditions:
        try:
            names.append(_canonical(hunt, condition))
        except ChangeError as wrong:
            raise ConfirmError(f"a candidate is not a condition Break can read ({wrong})",
                               reason="no candidates") from None
    most = hunt.settings.confirm.candidates
    if not names:
        raise ConfirmError("there is no candidate to write: a hunt hands over at least one",
                           reason="no candidates")
    if "" in names:
        raise ConfirmError("the empty condition is the control, not a candidate",
                           reason="no candidates")
    twice = next((name for name in names if names.count(name) > 1), None)
    if twice is not None:
        raise ConfirmError(f'the condition "{twice}" is among the candidates twice',
                           reason="no candidates")
    if len(names) > most:
        raise ConfirmError(f"{_plural(len(names), 'candidate')} were given, and the settings "
                           f"confirm at most {most} (confirm.candidates)",
                           reason="no candidates")
    if _read_stages(hunt):
        raise ConfirmError(f'the hunt "{hunt.name}" has a confirm stage on disk, whose design '
                           "is fixed: its candidates cannot be written again",
                           reason="no candidates")
    _write_json(hunt.folder / _CANDIDATES_FILE, {
        "schema": CANDIDATES_SCHEMA,
        "candidates": [{"number": number, "condition": name}
                       for number, name in enumerate(names, start=1)],
    })


def _candidate_names(hunt: Hunt) -> tuple[str, ...]:
    path = hunt.folder / _CANDIDATES_FILE
    try:
        text = records.plain_file(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ConfirmError(f'the hunt "{hunt.name}" has no candidates to confirm: a hunt writes '
                           f"them to its {_CANDIDATES_FILE}", reason="no candidates") from None
    except (OSError, ValueError):
        raise ConfirmError(f'the candidates of the hunt "{hunt.name}" could not be read from '
                           f"its {_CANDIDATES_FILE}", reason="no candidates") from None
    try:
        data = json.loads(text)
        if data["schema"] != CANDIDATES_SCHEMA:
            raise ValueError(data["schema"])
        names = []
        for number, entry in enumerate(data["candidates"], start=1):
            if entry["number"] != number:
                raise ValueError(entry["number"])
            names.append(_canonical(hunt, entry["condition"]))
    except (ValueError, KeyError, TypeError, RecursionError):
        raise ConfirmError(f'the candidates of the hunt "{hunt.name}" could not be read from '
                           f"its {_CANDIDATES_FILE}", reason="no candidates") from None
    if not names:
        raise ConfirmError(f'the hunt "{hunt.name}" has no candidates to confirm',
                           reason="no candidates")
    return tuple(names)


def read_candidates(hunt: Hunt) -> tuple[Condition, ...]:
    """The hunt's candidates as written, best first. With no ``candidates.json``, or one that
    cannot be read, there is nothing to confirm: ``ConfirmError``, reason ``no candidates``."""
    hunt = _of(hunt)
    env = _env_of(hunt)
    return tuple(parse(name, env=env) for name in _candidate_names(hunt))


# ---------------------------------------------------------------------------
# the design, and the stages on disk
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Stage:
    """One confirm stage as ``confirm.json`` holds it: with the ``q`` and ``max_difference`` it
    was written under, which it is judged under however the settings read later."""

    number: int
    repeats: int
    cases: tuple[str, ...]
    arms: tuple[tuple[str, str], ...]
    q: float
    max_difference: float

    @property
    def cells(self) -> int:
        """How many runs each arm of the stage holds."""
        return len(self.cases) * self.repeats


def _counts(settings: Settings, stage: _Stage, per_run: float | None) -> Design:
    """A stage as a design: its runs as ``plan_confirm`` counts them at the stage's own
    repeats, each priced at what one control run cost."""
    at_repeats = replace(settings, confirm=replace(settings.confirm, repeats=stage.repeats))
    plan = plan_confirm(at_repeats, cases=len(stage.cases), candidates=len(stage.arms) - 1)
    return Design(
        cases=stage.cases, repeats=stage.repeats, arms=stage.arms,
        confirm_runs=plan.confirm_runs, reference_per_finding=plan.reference_per_finding,
        reference_runs=plan.reference_runs, runs=plan.runs,
        dollars=None if per_run is None else plan.confirm_runs * per_run,
        reference_dollars=None if per_run is None else plan.reference_runs * per_run)


def _first_stage(names: Sequence[str], settings: Settings, summary: ControlSummary) -> _Stage:
    cases = tuple(case for case in summary.per_case if case not in summary.set_aside)
    if not cases:
        raise ConfirmError("the control set every case aside, each having failed every run "
                           "with no change, so there is no case to confirm on",
                           reason="no control")
    if not names:
        raise ConfirmError("there is no candidate to confirm", reason="no candidates")
    arms = (("confirm-control", ""),
            *((f"confirm-{number}", name) for number, name in enumerate(names, start=1)))
    return _Stage(number=1, repeats=settings.confirm.repeats, cases=cases, arms=arms,
                  q=settings.confirm.q, max_difference=settings.confirm.max_difference)


def design(candidates: Sequence[Condition | str], settings: Settings,
           control: ControlSummary) -> Design:
    """The first confirm stage's design for these candidates, worked out and nothing run.

    One control arm and one arm for each candidate, in the candidates' order, every arm on the
    cases the control did not set aside, in the cases' own order, each the settings' confirm
    ``repeats`` times. The counts are ``plan_confirm``'s for these cases and candidates, and
    the dollars the control's cost of one run times the runs, ``None`` without prices or with
    no control run that gave a token count."""
    if not isinstance(settings, Settings):
        raise TypeError(f"a design is worked out from settings, not {type(settings).__name__}")
    if not isinstance(control, ControlSummary):
        raise TypeError("a design is worked out from what the control measured, not "
                        f"{type(control).__name__}")
    names = [_name_of(one) if isinstance(one, Condition) else str(one) for one in candidates]
    return _counts(settings, _first_stage(names, settings, control), control.dollars_per_run)


def _read_stages(hunt: Hunt) -> list[_Stage]:
    """The confirm stages the hunt has on disk, in order; none for a hunt with no file."""
    path = hunt.folder / _CONFIRM_FILE
    try:
        text = records.plain_file(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        raise HuntError(f'the confirm stages of the hunt "{hunt.name}" could not be read from '
                        f"its {_CONFIRM_FILE}") from None
    try:
        data = json.loads(text)
        if data["schema"] != CONFIRM_SCHEMA:
            raise ValueError(data["schema"])
        stages = []
        for number, held in enumerate(data["stages"], start=1):
            arms = tuple((str(arm["arm"]), str(arm["condition"])) for arm in held["arms"])
            q, most = held["q"], held["max_difference"]
            if not all(isinstance(value, float) and 0 < value < 1 for value in (q, most)):
                raise ValueError(number)
            stage = _Stage(number=int(held["number"]), repeats=int(held["repeats"]),
                           cases=tuple(str(case) for case in held["cases"]), arms=arms,
                           q=q, max_difference=most)
            if stage.number != number or stage.repeats < 1 or not stage.cases or len(arms) < 2:
                raise ValueError(number)
            stages.append(stage)
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
        raise HuntError(f'the confirm stages of the hunt "{hunt.name}" could not be read from '
                        f"its {_CONFIRM_FILE}") from None
    return stages


@dataclass(frozen=True, kw_only=True)
class Stage:
    """One confirm stage as the hunt's ``confirm.json`` holds it, with what the store holds of
    it: ``number``, from 1; ``repeats``, ``cases`` and ``arms`` as written, the arms as
    ``Design.arms`` gives them (each arm's word and its condition's name, the control first
    with ``""``); the ``q`` and ``max_difference`` it is judged under; and ``counts``, each
    arm's word, in the arms' order, to the rows the store holds of it, runs not counted
    included and 0 for an arm with no run. A stage holds ``len(cases) * repeats`` rows an arm
    when it is finished. Nothing here can be changed."""

    number: int
    repeats: int
    cases: tuple[str, ...]
    arms: tuple[tuple[str, str], ...]
    q: float
    max_difference: float
    counts: Mapping[str, int]


def read_stages(hunt: Hunt) -> tuple[Stage, ...]:
    """The confirm stages the hunt has written, in order, each with the rows the store holds of
    its arms when asked: none for a hunt with no ``confirm.json``. A file that cannot be read is
    the runs module's ``HuntError``, as ``confirm`` refuses it. Runs nothing, asks Trace
    nothing and writes nothing."""
    hunt = _of(hunt)
    stages = _read_stages(hunt)
    held = hunt.stored() if stages else {}
    return tuple(Stage(number=stage.number, repeats=stage.repeats, cases=stage.cases,
                       arms=stage.arms, q=stage.q, max_difference=stage.max_difference,
                       counts=_read_only({word: held.get(word, 0) for word, _ in stage.arms}))
                 for stage in stages)


def _write_stages(hunt: Hunt, stages: Sequence[_Stage]) -> None:
    begin_command(hunt)
    _write_json(hunt.folder / _CONFIRM_FILE, {
        "schema": CONFIRM_SCHEMA,
        "stages": [{"number": stage.number, "repeats": stage.repeats,
                    "cases": list(stage.cases), "q": stage.q,
                    "max_difference": stage.max_difference,
                    "arms": [{"arm": word, "condition": name} for word, name in stage.arms]}
                   for stage in stages],
    })


def _finished(hunt: Hunt, stage: _Stage, stored: _Stored) -> bool:
    return all(stored.holds(f"{hunt.name}-{word}", stage.cells) for word, _ in stage.arms)


def _need_control(hunt: Hunt, stored: _Stored) -> None:
    """Refuse a hunt whose control arm does not hold every run it was made for. Read from the
    hunt's file and its store, with nothing run."""
    run_id = f"{hunt.name}-control"
    try:
        about = json.loads(records.plain_file(hunt.folder / _HUNT_FILE).read_text(
            encoding="utf-8"))
        line = about["arms"].get(run_id)
        cells = None if line is None else len(line["cases"]) * int(line["repeats"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise HuntError(f'the hunt "{hunt.name}" could not be read from its '
                        f"{_HUNT_FILE}") from None
    if cells is None or not stored.holds(run_id, cells):
        raise ConfirmError(f'the hunt "{hunt.name}" has no finished control, and candidates '
                           "are confirmed against what the control measured",
                           reason="no control")


# ---------------------------------------------------------------------------
# progress across the arms of a stage
# ---------------------------------------------------------------------------


class _Progress:
    """Counts a stage's runs across its arms for ``on_progress``: the runs done so far and the
    runs the stage holds, as the runs module counts one arm's."""

    def __init__(self, on_progress: Callable[[int, int], None] | None) -> None:
        self._tell = on_progress
        self._before = 0
        self.total = 0

    def arm(self, cells: int) -> Callable[[int, int], None] | None:
        """What to hand ``run_arm`` for the next arm, of ``cells`` runs."""
        before = self._before
        self._before += cells
        if self._tell is None:
            return None
        tell = self._tell
        return lambda done, _asked: tell(before + done, self.total)


# ---------------------------------------------------------------------------
# the confirm stage
# ---------------------------------------------------------------------------


def _rate(doc: Mapping[str, Any], side: str) -> float:
    """A failure share: two of Trace's counts, divided."""
    counted = doc["rows"][side]
    return float(counted["failed"] / counted["runs"])


def _adjusted(docs: Sequence[Mapping[str, Any]], q: float) -> list[float]:
    """Prove's adjustment of Trace's p-values, in the order given."""
    if not docs:
        return []
    # Prove's function takes anything an array can be made from; a list is handed over as it is.
    values: Any = [float(doc["test"]["p"]) for doc in docs]
    return [float(value) for value in bh(values, q)]


def _optional(value: float | None) -> float | None:
    return None if value is None else float(value)


def _flagged(doc: Mapping[str, Any]) -> tuple[str, ...]:
    return tuple(row["config"]["case"] for row in doc["changes"]["rows"]
                 if row["flag"] is not None)


def _judge(hunt: Hunt, stage: _Stage, stored: _Stored) -> tuple[Tested, ...]:
    """Put each candidate's arm to Trace once, against the stage's control arm, and read the
    verdicts off Trace's words and Prove's adjustment across the candidates Trace answered,
    under the stage's own ``q`` and ``max_difference``."""
    control_run = f"{hunt.name}-{stage.arms[0][0]}"
    asked: list[tuple[str, str, str, Mapping[str, Any] | None, tuple[str, ...]]] = []
    for word, name in stage.arms[1:]:
        run_id = f"{hunt.name}-{word}"
        doc = ask_trace(hunt.store, control_run, run_id,
                        max_difference=stage.max_difference, folder=hunt.folder)
        missing = stored.no_outcome((control_run, run_id), stage.cases)
        if doc is None and len(missing) < len(stage.cases):
            # Trace refused while there are cases with an outcome in both arms.
            raise _no_answer(_REFUSED, control_run, run_id)
        asked.append((word, name, run_id, doc, missing))

    adjusted = iter(_adjusted([doc for _, _, _, doc, _ in asked if doc is not None], stage.q))
    tested: list[Tested] = []
    for word, name, run_id, doc, missing in asked:
        number = int(word.rsplit("-", 1)[1])
        landing = hunt.landing(word, name)
        if doc is None:
            tested.append(Tested(
                number=number, condition=name, arm=run_id, verdict="not confirmed",
                note="nothing to compare", rate=None, control_rate=None, difference=None,
                lo=None, hi=None, p=None, adjusted_p=None, repeats_needed=None,
                inputs_needed=None, left_out=_read_only({}), flagged=(), no_outcome=missing,
                landing=landing))
            continue
        after = next(adjusted)
        said, direction = doc["verdict"], doc["direction"]
        note: str | None = None
        if said == _TOO_SMALL:
            verdict = "too small to tell"
        elif said == _DIFFERENT and direction == _LESS:
            verdict, note = "not confirmed", "failed less"
        elif said == _DIFFERENT and after <= stage.q:
            verdict = "confirmed"
        elif said == _DIFFERENT:
            verdict, note = "not confirmed", "not after the correction"
        else:
            verdict = "not confirmed"
        control_rate = _rate(doc, "old")
        # none can fail more than a control that failed every run, so no count would decide
        guidance = doc["guidance"] or {} if control_rate < 1 else {}
        tested.append(Tested(
            number=number, condition=name, arm=run_id, verdict=verdict, note=note,
            rate=_rate(doc, "new"), control_rate=control_rate,
            difference=float(doc["difference"]["points"]),
            lo=_optional(doc["difference"]["lo"]), hi=_optional(doc["difference"]["hi"]),
            p=float(doc["test"]["p"]), adjusted_p=after,
            repeats_needed=guidance.get("repeats"), inputs_needed=guidance.get("inputs"),
            left_out=_read_only(doc["inputs"]["left_out"]), flagged=_flagged(doc),
            no_outcome=missing, landing=landing))
    return tuple(tested)


def _answer(hunt: Hunt, stage: _Stage, stored: _Stored) -> tuple[Tested, ...]:
    """``_judge`` for a stage whose arms are full. A stage an earlier version finished can have an
    arm with none of its runs counted: it keeps what it confirmed, and with nothing confirmed it
    has no answer, and stops at that arm."""
    tested = _judge(hunt, stage, stored)
    if all(one.verdict != "confirmed" for one in tested):
        for word, _ in stage.arms:
            check_counted(hunt, word)
    return tested


def _replay_command(hunt: Hunt, number: int) -> str:
    return shlex.join(["poisson-break", "replay", str(number), "--hunt", hunt.name])


def _trace_command(hunt: Hunt, finding: Finding) -> str:
    """Trace's command for a finding's full report: its two arms, in the hunt's store, at the
    ``max_difference`` its confirm stage was judged under. ``""`` where the hunt's stages cannot
    be read or hold no such stage."""
    try:
        stages = _read_stages(hunt)
    except HuntError:
        return ""
    for stage in stages:
        control_run, *arms = (f"{hunt.name}-{word}" for word, _ in stage.arms)
        if (stage.number == finding.stage and finding.control_arm == control_run
                and finding.arm in arms):
            return _shown_command(control_run, finding.arm, hunt.store, stage.max_difference)
    return ""


def _new_finding(hunt: Hunt, stage: _Stage, tested: Tested, number: int,
                 stored: _Stored) -> Finding:
    """A confirmed candidate as a finding: the tested candidate's numbers, and what its arm's
    stored rows say of how it failed."""
    kinds: dict[str, int] = {}
    counted = dict.fromkeys(records.SIGNALS, 0)
    judged_by = "break"
    for row in stored.rows(tested.arm):
        failure = row.record.failure
        if failure.kind is not None:
            kinds[failure.kind] = kinds.get(failure.kind, 0) + 1
        for signal in counted:
            counted[signal] += getattr(failure.signals, signal)
        if row.outcome == "failed" and row.record.judged_by == _YOUR_CHECK:
            judged_by = _YOUR_CHECK
    control_run = f"{hunt.name}-{stage.arms[0][0]}"
    return Finding(
        number=number, hunt=hunt.name, condition=tested.condition, cases=stage.cases,
        repeats=stage.repeats, stage=stage.number, arm=tested.arm, control_arm=control_run,
        rate=tested.rate, control_rate=tested.control_rate, difference=tested.difference,
        lo=tested.lo, hi=tested.hi, p=tested.p, adjusted_p=tested.adjusted_p,
        q=stage.q, kinds=_read_only(kinds), signals=_read_only(counted),
        judged_by=judged_by, flagged=tested.flagged, left_out=tested.left_out,
        reference=f"{hunt.name}-reference-{number}",
        replay=_replay_command(hunt, number),
        trace=_shown_command(control_run, tested.arm, hunt.store, stage.max_difference))


def _findings_of(hunt: Hunt, stage: _Stage, tested: Sequence[Tested],
                 stored: _Stored) -> tuple[Finding, ...]:
    """The stage's findings: the file of each confirmed candidate that has one, and a new
    finding, numbered on from the hunt's last and written, for each that has none."""
    written = {finding.arm: finding for finding in _written(hunt)}
    number = max((finding.number for finding in written.values()), default=0)
    findings: list[Finding] = []
    for one in tested:
        if one.verdict != "confirmed":
            continue
        finding = written.get(one.arm)
        if finding is None:
            number += 1
            finding = _new_finding(hunt, stage, one, number, stored)
            begin_command(hunt)
            write_finding(hunt, finding)
        findings.append(finding)
    return tuple(findings)


def _run_stage(hunt: Hunt, stage: _Stage, stored: _Stored,
               on_progress: Callable[[int, int], None] | None) -> Confirmation:
    """Run what is missing of a stage's arms, put them to Trace, write the findings, and run
    what is missing of every written finding's reference arm. It stops at an arm that has ended
    with none of its runs counted."""
    per_run = control(hunt).dollars_per_run
    progress = _Progress(on_progress)
    progress.total = len(stage.arms) * stage.cells
    finished = _finished(hunt, stage, stored)
    for word, name in stage.arms:
        run_arm(hunt, word, stage.cases, name, repeats=stage.repeats,
                on_progress=progress.arm(stage.cells))
        if not finished:
            check_counted(hunt, word)
    tested = _answer(hunt, stage, stored)
    findings = _findings_of(hunt, stage, tested, stored)
    _run_references(hunt, stored, progress)
    return Confirmation(stage=stage.number, design=_counts(hunt.settings, stage, per_run),
                        tested=tested, findings=findings)


def confirm(hunt: Hunt, *, repeats: int | None = None,
            on_progress: Callable[[int, int], None] | None = None) -> Confirmation:
    """Confirm the hunt's candidates: run the confirm stage, read Trace's test of each
    candidate against the shared control, write the findings and run their reference arms.

    With no confirm stage on disk, the first is designed from the candidates written and what
    the control measured, written to ``confirm.json``, and run. With one on disk, the latest is
    taken up again under its written design: what is missing of it runs, and a stage that is
    finished runs nothing and gives the same answer, Trace asked again. ``repeats=N`` asks
    again after a *too small to tell*: a new stage, numbered on, of the candidates the latest
    stage called *too small to tell*, each ``N`` times, with its own control arm
    (``confirm-<k>-control`` and ``confirm-<k>-<candidate>`` for stage ``k``), on new seeds and
    read on its own; its findings are numbered on from the hunt's last, after any the latest
    stage confirmed and had not yet written.

    ``on_progress(done, total)`` is called after each run made, with the stage's runs done and
    the runs it holds; the total grows by the reference arms once the findings are known.

    Refused before any run, each a ``ConfirmError`` by its ``reason``: ``no candidates`` and
    ``no control`` when there is nothing to confirm or nothing to confirm against;
    ``trace missing``, ``trace version`` and ``trace schema``; and, with ``repeats``,
    ``unfinished`` while the latest stage has runs missing and ``nothing to ask again`` when it
    called no candidate *too small to tell*, or when there is no stage yet. ``trace answer``
    comes after the arms ran, which are kept.

    It stops, with ``HuntStopped``, where one of the stage's arms ends with none of its runs
    counted, and again each time it is asked: that arm is not made again. A finding's reference
    arm that ends so stops it once, and the stage's answer stands."""
    hunt = _of(hunt)
    with command(hunt, "confirm"):
        return _confirm(hunt, repeats, on_progress)


def _confirm(hunt: Hunt, repeats: int | None,
             on_progress: Callable[[int, int], None] | None) -> Confirmation:
    """``confirm``, in a hunt that is open."""
    _check_progress(on_progress)
    if repeats is not None and (isinstance(repeats, bool) or not isinstance(repeats, int)
                                or repeats < 1):
        raise HuntError("repeats is not a whole number of 1 or more")
    stored = _Stored(hunt)
    stages = _read_stages(hunt)

    if repeats is None and stages:
        stage = stages[-1]
        check_trace(hunt)
    elif repeats is None:
        names = _candidate_names(hunt)
        _need_control(hunt, stored)
        check_trace(hunt)
        stage = _first_stage(names, hunt.settings, control(hunt))
        _write_stages(hunt, [stage])
    else:
        if not stages:
            raise ConfirmError(f'the hunt "{hunt.name}" has no confirm stage yet, so nothing '
                               "was too small to tell: confirm first, at the settings' "
                               "repeats", reason="nothing to ask again")
        latest = stages[-1]
        if not _finished(hunt, latest, stored):
            raise ConfirmError(f"confirm stage {latest.number} of the hunt \"{hunt.name}\" has "
                               "runs missing: finish it before asking again",
                               reason="unfinished")
        check_trace(hunt)
        judged = _judge(hunt, latest, stored)
        small = [one for one in judged if one.verdict == "too small to tell"]
        if not small:
            raise ConfirmError(f"confirm stage {latest.number} of the hunt \"{hunt.name}\" "
                               "called no candidate too small to tell, so there is nothing to "
                               "ask again", reason="nothing to ask again")
        # A candidate the latest stage confirmed is a finding before any later stage begins:
        # a stage that stopped after its last run, with its findings unwritten, loses none.
        _findings_of(hunt, latest, judged, stored)
        number = latest.number + 1
        stage = _Stage(number=number, repeats=repeats, cases=latest.cases,
                       arms=((f"confirm-{number}-control", ""),
                             *((f"confirm-{number}-{one.number}", one.condition)
                               for one in small)),
                       q=hunt.settings.confirm.q,
                       max_difference=hunt.settings.confirm.max_difference)
        _write_stages(hunt, [*stages, stage])
    return _run_stage(hunt, stage, stored, on_progress)


def finished_stage(hunt: Hunt) -> Confirmation | None:
    """The latest confirm stage's answer when nothing of it is left to run or write: its arms
    hold every run, each candidate it confirms has its finding written, and the reference arm of
    every finding written holds every run. It is the answer ``confirm`` gives that stage asked
    again, Trace checked and asked again as ``confirm`` asks it.

    ``None`` for a hunt with no confirm stage, and for a stage that ``confirm`` would go on with:
    runs missing from its arms, from a reference arm or from the hunt's control, or a candidate it
    confirms with no finding file yet, as after a stage stopped once its last run was stored.
    Runs nothing and writes nothing; Trace is asked only of a stage whose arms are full. Refused
    as ``confirm`` refuses Trace (``trace missing``, ``trace version``, ``trace schema``,
    ``trace answer``), and stopped as it stops where the stage confirmed nothing and none of an
    arm's runs was counted."""
    hunt = _of(hunt)
    stages = _read_stages(hunt)
    if not stages:
        return None
    stage = stages[-1]
    stored = _Stored(hunt)
    written = _written(hunt)
    if not _finished(hunt, stage, stored) or not all(
            stored.holds(finding.reference, len(finding.cases) * finding.repeats)
            for finding in written):
        return None
    try:
        _need_control(hunt, stored)  # what the stage's answer reads the cost of a run from
    except ConfirmError:
        return None
    check_trace(hunt)
    tested = _answer(hunt, stage, stored)
    by_arm = {finding.arm: finding for finding in written}
    confirmed = [one.arm for one in tested if one.verdict == "confirmed"]
    if not all(arm in by_arm for arm in confirmed):
        return None
    return Confirmation(stage=stage.number,
                        design=_counts(hunt.settings, stage, read_control(hunt).dollars_per_run),
                        tested=tested, findings=tuple(by_arm[arm] for arm in confirmed))


def references_left(hunt: Hunt) -> int:
    """How many runs ``confirm`` has left to make once the arms of its latest stage hold every run:
    what is missing of the reference arm of every finding written, and a whole arm for each
    candidate the stage confirms with no finding file yet. 0 for a hunt with no stage. Runs nothing
    and writes nothing. Trace is asked, and it is refused and stopped, as ``finished_stage`` is."""
    hunt = _of(hunt)
    stages = _read_stages(hunt)
    if not stages:
        return 0
    stage, stored, written = stages[-1], _Stored(hunt), _written(hunt)
    check_trace(hunt)
    arms = {finding.arm for finding in written}
    new = [one for one in _answer(hunt, stage, stored)
           if one.verdict == "confirmed" and one.arm not in arms]
    return len(new) * stage.cells + sum(
        max(len(one.cases) * one.repeats - stored.count(one.reference), 0) for one in written)


# ---------------------------------------------------------------------------
# a finding's file
# ---------------------------------------------------------------------------

_TABLES = ("kinds", "signals", "left_out")
_SHARES = ("rate", "control_rate", "difference", "lo", "hi", "p", "adjusted_p")
_TEXTS = ("hunt", "condition", "arm", "control_arm", "judged_by", "reference", "replay",
          "trace")
_WHOLE = ("number", "repeats", "stage")
_SIGNED = ("difference", "lo", "hi")
_LONGEST = 2**63 - 1  # TOML's own whole numbers are of 64 bits
_LISTS = ("cases", "flagged")


def _share(name: str, value: object) -> float:
    """A finding's share, held to its range: ``q`` above 0 and below 1 as the settings hold it,
    a difference and the ends of its interval from -1 to 1, and any other from 0 to 1."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(name)
    within = 0 < value < 1 if name == "q" else (-1 if name in _SIGNED else 0) <= value <= 1
    if not within:
        raise ValueError(name)
    return float(value)


def _whole(name: str, value: object, least: int) -> int:
    """A finding's whole number, from ``least`` up."""
    if (isinstance(value, bool) or not isinstance(value, int)
            or not least <= value <= _LONGEST):
        raise ValueError(name)
    return value


def _finding_path(hunt: Hunt, number: int) -> Path:
    return hunt.folder / _FINDINGS_FOLDER / f"{number}.toml"


def _toml(value: object) -> str:
    if isinstance(value, str):
        return _quoted(value)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    assert isinstance(value, tuple | list)
    return "[" + ", ".join(_toml(item) for item in value) + "]"


def _own(hunt: Hunt, finding: Finding) -> None:
    """Hold a finding to being one of this hunt's, numbered from 1."""
    if not isinstance(finding, Finding):
        raise TypeError(f"a finding is a Finding, not {type(finding).__name__}")
    if isinstance(finding.number, bool) or not isinstance(finding.number, int) \
            or finding.number < 1:
        raise ConfirmError("a finding is numbered from 1", reason="unknown finding")
    prefix = f"{hunt.name}-"
    if finding.hunt != hunt.name or not all(
            isinstance(run, str) and run.startswith(prefix) and run != prefix
            and _RUN_NAME.fullmatch(run)
            for run in (finding.arm, finding.control_arm, finding.reference)):
        raise ConfirmError(f'finding {finding.number} is not one of the hunt "{hunt.name}"',
                           reason="unknown finding")


def write_finding(hunt: Hunt, finding: Finding) -> Path:
    """Write a finding to the hunt's ``findings/<n>.toml`` and hand back the file's path.

    The file is plain TOML with ``schema`` first, then the finding field by field, the three
    counts as tables at its end. A value that is ``None`` is left out, since TOML has no null.
    ``trace`` is written as :func:`short_command` gives it, so that a file which is committed
    names no folder of this machine; ``read_finding`` takes that command from the hunt, and
    reads the file back as the same finding. A finding of another hunt is refused
    (``unknown finding``)."""
    hunt = _of(hunt)
    _own(hunt, finding)
    lines = [f"schema = {_toml(FINDING_SCHEMA)}"]
    for field in fields(finding):
        value = getattr(finding, field.name)
        if field.name == "trace":
            value = short_command(value)
        if value is None or field.name in _TABLES:
            continue
        lines.append(f"{field.name} = {_toml(float(value) if field.name in _SHARES else value)}")
    for table in _TABLES:
        lines += ["", f"[{table}]"]
        lines += [f"{_key_text(key)} = {_toml(count)}"
                  for key, count in getattr(finding, table).items()]
    path = _finding_path(hunt, finding.number)
    path.parent.mkdir(exist_ok=True)
    _write_text(path, "\n".join(lines) + "\n")
    return path


def _read_finding_file(hunt: Hunt, number: int) -> Finding:
    path = _finding_path(hunt, number)
    try:
        text = records.plain_file(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ConfirmError(f'the hunt "{hunt.name}" has no finding {number}',
                           reason="unknown finding") from None
    except (OSError, ValueError):
        raise ConfirmError(f'finding {number} of the hunt "{hunt.name}" could not be read from '
                           f"{path.name}", reason="unknown finding") from None
    why = ""
    try:
        held = tomllib.loads(text)
        if held.pop("schema") != FINDING_SCHEMA:
            raise ValueError("schema")
        values: dict[str, Any] = {}
        for field in fields(Finding):
            name = field.name
            if name in _SHARES:
                values[name] = None if name not in held else _share(name, held.pop(name))
            elif name == "q":
                values[name] = _share(name, held.pop(name))
            elif name in _WHOLE:
                values[name] = _whole(name, held.pop(name), 1)
            elif name in _TEXTS:
                values[name] = held.pop(name)
                if not isinstance(values[name], str):
                    raise ValueError(name)
            elif name in _LISTS:
                given = held.pop(name)
                if not isinstance(given, list) or not all(isinstance(item, str) for item in given) \
                        or (name == "cases" and not given):
                    why = f" ({name} is not a list of case ids)" if given != [] else ""
                    raise ValueError(name)
                values[name] = tuple(given)
            else:
                values[name] = _read_only({word: _whole(name, count, 0)
                                           for word, count in held.pop(name).items()})
        # A key this version does not know is passed over: a later Break may write more.
        if values["number"] != number:
            raise ValueError("fields")
        values["condition"] = _canonical(hunt, values["condition"])
        finding = Finding(**values)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        # tomllib's own error and the catalogue's are both ValueErrors.
        raise ConfirmError(f'finding {number} of the hunt "{hunt.name}" could not be read from '
                           f"{path.name}{why}", reason="unknown finding") from None
    _own(hunt, finding)
    return replace(finding, replay=_replay_command(hunt, number),
                   trace=_trace_command(hunt, finding))


def read_finding(hunt: Hunt, number: int) -> Finding:
    """Finding ``number`` of the hunt, read from its file: equal to the finding the file was
    written from, but for its ``trace`` where the hunt's ``confirm.json`` is not there or cannot be
    read, which is then ``""``. A key the file holds that this version does not know is passed
    over, so a file a later Break wrote with more keys still reads. A finding that is not there,
    or whose file cannot be read as one, is a ``ConfirmError`` with the reason ``unknown
    finding``."""
    hunt = _of(hunt)
    if isinstance(number, bool) or not isinstance(number, int) or number < 1:
        raise ConfirmError("a finding is read by its number, from 1", reason="unknown finding")
    return _read_finding_file(hunt, number)


def read_findings(hunt: Hunt) -> tuple[Finding, ...]:
    """Every finding the hunt has a file for, read from its file, in the order of their
    numbers: ``findings/<n>.toml`` for each plain whole number ``n`` from 1, whatever stage
    wrote it, a missing number passed over. What is on disk decides, so a hunt opened again
    gives the same. A hunt with no finding gives an empty tuple and does nothing. One file that
    cannot be read as a finding refuses the whole call (``unknown finding``), naming it."""
    return tuple(_written(_of(hunt)))


def finding_numbers(folder: Path) -> tuple[int, ...]:
    """The numbers of the findings a hunt's folder has a file for, in order, read from the files'
    names alone."""
    held = folder / _FINDINGS_FOLDER
    if not held.is_dir():
        return ()
    return tuple(sorted(int(path.stem) for path in held.glob("*.toml")
                        if path.stem.isascii() and path.stem.isdigit() and int(path.stem) >= 1
                        and str(int(path.stem)) == path.stem))


def _written(hunt: Hunt) -> list[Finding]:
    """Every finding the hunt has a file for, in the order of their numbers."""
    return [_read_finding_file(hunt, number) for number in finding_numbers(hunt.folder)]


def _word(hunt: Hunt, run_id: str) -> str:
    """An arm's own word, from the name of its Prove run."""
    return run_id[len(hunt.name) + 1:]


# ---------------------------------------------------------------------------
# the reference arms
# ---------------------------------------------------------------------------


def _run_references(hunt: Hunt, stored: _Stored, progress: _Progress) -> tuple[str, ...]:
    """Run what is missing of every written finding's reference arm: the finding's condition
    on every case of its stage, its repeats times, on seeds of the arm's own."""
    findings = _written(hunt)
    missing = [finding.number for finding in findings
               if not stored.holds(finding.reference, len(finding.cases) * finding.repeats)]
    progress.total += sum(len(finding.cases) * finding.repeats for finding in findings
                          if finding.number in missing)
    for finding in findings:
        # An arm that holds every run is asked for too: it runs nothing, and an arm whose last
        # run was stored just as the stage stopped is marked complete here.
        tell = (progress.arm(len(finding.cases) * finding.repeats)
                if finding.number in missing else None)
        run_arm(hunt, _word(hunt, finding.reference), finding.cases, finding.condition,
                repeats=finding.repeats, on_progress=tell)
        if finding.number in missing:
            check_counted(hunt, _word(hunt, finding.reference))
    return tuple(finding.reference for finding in findings)


def reference(hunt: Hunt, *,
              on_progress: Callable[[int, int], None] | None = None) -> tuple[str, ...]:
    """Run what is missing of the reference arm of every finding the hunt has written, and
    hand back the arms' names, in the findings' order: none for a hunt with no finding.

    ``confirm`` runs the reference arms at its end; this takes up a reference stage that
    stopped short. The hunt must be open on the agent the findings were confirmed on, since a
    reference arm is that agent under the finding's condition. Trace is not asked."""
    hunt = _of(hunt)
    _check_progress(on_progress)
    return _run_references(hunt, _Stored(hunt), _Progress(on_progress))


# ---------------------------------------------------------------------------
# replay
# ---------------------------------------------------------------------------


def _inside(hunt: Hunt, finding: Finding, run: str) -> None:
    """Refuse a finding whose run in the store is not in the hunt's folder."""
    if records.leads_outside(hunt.folder, hunt.store, run):
        raise ConfirmError(f"finding {finding.number} cannot be run again: the store of the hunt "
                           f'"{hunt.name}" leads outside the hunt\'s folder',
                           reason="unknown finding")


def _given(hunt: Hunt, finding: int | Finding) -> Finding:
    """A finding from its number, read from its file, or a finding handed in, held to being
    this hunt's."""
    if isinstance(finding, Finding):
        _own(hunt, finding)
        return finding
    return read_finding(hunt, finding)


def holds_runs_of(folder: Path, number: int) -> bool:
    """Whether a hunt's folder holds runs of a finding's confirm arm, which a copy of the hunt
    with its ``hunt.json`` and its findings alone does not. A folder with nothing of a run in it
    holds none, as one that is there for a ``.gitkeep``. Runs that cannot be read are there; so
    are those of a finding whose file is not there or cannot be read, since nothing says which
    they would be: what opens them says what is wrong."""
    try:
        arm = tomllib.loads(records.plain_file(folder / _FINDINGS_FOLDER / f"{number}.toml")
                            .read_text(encoding="utf-8"))["arm"]
    except (OSError, ValueError, KeyError, RecursionError):
        return True
    return not isinstance(arm, str) or not _RUN_NAME.fullmatch(arm) or _holds_arm(folder, arm)


def _holds_arm(folder: Path, arm: str) -> bool:
    """Whether a store's folder of this name holds anything of a run: a manifest or a file of
    rows. What cannot be looked into, or is no folder, is taken for a run that is damaged."""
    kept = folder / "store" / arm
    if not os.path.lexists(kept):
        return False
    try:
        if kept.is_symlink() or os.path.lexists(kept / "manifest.json"):
            return True
        return any(kept.glob("episodes/*.parquet")) if os.listdir(kept) else False
    except OSError:
        return True


def _case_flagged(found: Finding) -> str:
    """The case that shows a finding best where none of its runs are there to say: the first that
    Trace flagged, or the finding's first where it flagged none."""
    return next((ident for ident in found.flagged if ident in found.cases), found.cases[0])


def _rows_by_case(hunt: Hunt, found: Finding) -> dict[str, list[_Row]]:
    """The runs of a finding's confirm arm, by their case, each case of the finding there."""
    by_case: dict[str, list[_Row]] = {ident: [] for ident in found.cases}
    for row in _Stored(hunt).rows(found.arm):
        by_case.setdefault(row.case, []).append(row)
    return by_case


def _case_most_failed(found: Finding, by_case: Mapping[str, Sequence[_Row]]) -> str:
    """The first of a finding's cases with the most failed runs in its confirm arm."""
    return max(found.cases, key=lambda ident: sum(row.outcome == "failed"
                                                  for row in by_case[ident]))


def case_replayed(hunt: Hunt, finding: int | Finding) -> str | None:
    """The case ``replay`` takes in this folder when it is given none, or ``None`` where the
    finding or its runs cannot be read, so that it would be refused. Nothing is run."""
    hunt = _of(hunt)
    try:
        found = _given(hunt, finding)
        _inside(hunt, found, found.arm)
        if not _holds_arm(hunt.folder, found.arm):
            return _case_flagged(found)
        return _case_most_failed(found, _rows_by_case(hunt, found))
    except (ConfirmError, HuntError):
        return None


def replay(hunt: Hunt, finding: int | Finding, *, case: str | None = None) -> Replayed:
    """Run one finding once, and store nothing: no row, no line in the hunt's file, and nothing
    a cap counts.

    ``finding`` is a number, read from its file, or a ``Finding``; the condition run is the one
    it holds. The case is the first of the finding's cases with the most failed runs in its
    confirm arm, and the seed that of the case's first failed run there, so an agent that
    decides by its seed fails the same way. ``case`` picks another of the finding's cases, on
    the seed of that case's first run in the arm. Hands back the outcome, the kind and every
    call in order with the change applied to it.

    Where the hunt's folder holds none of the arm's runs, as a fresh copy of the hunt's
    ``hunt.json`` and findings does not, the case is the first Trace flagged, or the finding's
    first where it flagged none, on the seed of its first run in the arm, which is worked out
    from the hunt's own settings. What fails the run is then what ``hunt.failing`` says, as for a
    hunt opened with ``open_held``, however this one was opened. Every case of the finding has to
    be one of the cases the hunt was opened with: ``NotAsMade`` otherwise."""
    hunt = _of(hunt)
    found = _given(hunt, finding)
    _inside(hunt, found, found.arm)
    if case is not None and case not in found.cases:
        raise HuntError(f"finding {found.number} has no case with the id \"{case}\"")
    if not _holds_arm(hunt.folder, found.arm):
        check_cases(hunt, found.cases)
        first = _case_flagged(found) if case is None else case
        held = open_held(hunt.settings, target=hunt.target, cases=hunt.cases, name=hunt.name,
                         agent_version=hunt._agent_version)
        return _replayed(held, found, first, first_seed(held, _word(held, found.arm), first))
    by_case = _rows_by_case(hunt, found)
    chosen = _case_most_failed(found, by_case) if case is None else case
    pool = by_case[chosen]
    if case is None:
        pool = [row for row in pool if row.outcome == "failed"] or pool
    if not pool:
        raise ConfirmError(f"finding {found.number} cannot be replayed: its confirm arm, "
                           f"{found.arm}, holds no run of the case to take a seed from",
                           reason="unknown finding")
    return _replayed(hunt, found, chosen, pool[0].seed)


def _replayed(hunt: Hunt, found: Finding, case: str, seed: int) -> Replayed:
    ran, calls, applied, error = _run_unstored(hunt, found.arm, case, found.condition, seed=seed)
    return Replayed(finding=found.number, case=case, seed=seed, outcome=ran.outcome,
                    kind=ran.kind, calls=calls, error=error, reported=ran.reported,
                    applied=applied)


# ---------------------------------------------------------------------------
# recheck
# ---------------------------------------------------------------------------


def _rechecks(hunt: Hunt, stored: _Stored) -> dict[int, set[str]]:
    """Each recheck the store holds an arm of, by its number, with its arms' own words."""
    found: dict[int, set[str]] = {}
    prefix = f"{hunt.name}-recheck-"
    for run_id in stored.runs():
        if not run_id.startswith(prefix):
            continue
        number = run_id[len(prefix):].split("-", 1)[0]
        if number.isascii() and number.isdigit():
            found.setdefault(int(number), set()).add(_word(hunt, run_id))
    return found


@dataclass(frozen=True, kw_only=True)
class PlannedRecheck:
    """What a recheck would do with the hunt as it is: its ``number``; whether it finishes the
    one that stopped short (``goes_on``) or begins another; whether the old agent runs beside
    the new one (``beside_old``); the ``findings`` it runs; ``left_out``, each finding it cannot
    compare, with why; and the ``runs`` it has to make."""

    number: int
    goes_on: bool
    beside_old: bool
    findings: tuple[Finding, ...]
    left_out: tuple[tuple[Finding, str], ...]
    runs: int

    def sides(self, finding: Finding) -> tuple[str, ...]:
        """A finding's arms by their own words, in the order they are run."""
        now = f"recheck-{self.number}-{finding.number}"
        return (f"{now}-old", now) if self.beside_old else (now,)

    def nothing_shared(self, hunt: Hunt, finding: Finding) -> str:
        """Why ``recheck`` handed back nothing for a finding whose arms it ran."""
        now = f"{hunt.name}-{self.sides(finding)[-1]}"
        before = f"{now}-old" if self.beside_old else finding.reference
        return f"no case has a counted run in both {before} and {now}"

    def ended_failed(self, hunt: Hunt, finding: Finding) -> tuple[int, int]:
        """How many runs of a finding ``recheck`` ran the agent ended as ``failed`` and were
        counted as no failure: of its reference, and of the new ones. They are counted for a
        finding with nothing to compare too."""
        stored = _Stored(hunt)
        now = f"{hunt.name}-{self.sides(finding)[-1]}"
        return stored.ended_failed(finding.reference), stored.ended_failed(now)

    def old_side(self, hunt: Hunt, finding: Finding) -> tuple[str | None, frozenset[int]]:
        """What the records of a finding's old runs say, those not counted among them: the import
        path of the agent that made them, and which changes of the condition, by their place in it,
        took effect in one of them. The agent is ``None`` where they name more than one, or one of
        them names none: a recheck that stopped short may have been finished with another old agent
        than it was begun with."""
        rows = _Stored(hunt).rows(f"{hunt.name}-{self.sides(finding)[0]}")
        made_by = {row.record.target for row in rows}
        return (made_by.pop() if len(made_by) == 1 else None,
                frozenset(at for row in rows
                          for at, one in enumerate(row.record.condition.changes) if one.applied))


def planned_recheck(hunt: Hunt, *, beside_old: bool = False) -> PlannedRecheck:
    """What ``recheck`` would do now, worked out as it works it out, for a plan shown before it.
    Nothing is run and nothing is written. Refused, with the reason ``unfinished``, wherever
    ``recheck`` is for what the hunt has stored."""
    hunt = _of(hunt)
    return _plan_recheck(hunt, _Stored(hunt), _written(hunt), beside_old)


def _plan_recheck(hunt: Hunt, stored: _Stored, findings: Sequence[Finding],
                  beside_old: bool) -> PlannedRecheck:
    for finding in findings:
        _inside(hunt, finding, finding.reference)
    # none but what an earlier recheck made, as in a clone
    if findings and not beside_old and all(
            run_id.startswith(f"{hunt.name}-recheck-") for run_id in stored.runs()):
        raise ConfirmError(
            "this folder holds none of the hunt's runs, which are left out of a clone, so there is "
            "nothing to compare with: run recheck --fixed, which needs none, or recheck with the "
            "old agent side by side", reason="unfinished")
    sizes = {finding.number: len(finding.cases) * finding.repeats for finding in findings}
    left_out = tuple(
        (finding, f"none of the {_plural(sizes[finding.number], 'run')} of {finding.reference} "
                  "was counted")
        for finding in findings if stored.holds(finding.reference, sizes[finding.number])
        and hunt.none_counted(_word(hunt, finding.reference)))
    dead = {finding.number for finding, _ in left_out}
    if dead and len(dead) == len(findings) and not beside_old:
        first, why = left_out[0]
        raise ConfirmError(f"no finding can be compared with the agent as it was: for finding "
                           f"{first.number}, {why}. Recheck with the old agent side by side",
                           reason="unfinished")

    def plan(number: int, beside: bool, goes_on: bool) -> PlannedRecheck:
        ran = tuple(one for one in findings if beside or one.number not in dead)
        made = PlannedRecheck(number=number, goes_on=goes_on, beside_old=beside, findings=ran,
                        left_out=() if beside else left_out, runs=0)
        return replace(made, runs=sum(
            max(sizes[one.number] - stored.count(f"{hunt.name}-{word}"), 0)
            for one in ran for word in made.sides(one)))

    held = _rechecks(hunt, stored)
    number = max(held, default=0)
    words = held.get(number, ())
    last = plan(number, any(word.endswith("-old") for word in words), True)
    # The findings a stored recheck was begun for: those whose reference arm was made before
    # its first arm was, and those it holds a side of. A confirm that had been cut before its
    # references makes one later, or not yet: until a recheck beside the old agent is done, a
    # finding whose confirm arm was made before it is its own too. One without the old agent is
    # begun only once every reference is whole. Any other finding confirmed since is not part of
    # it, so a recheck that was finished stays finished when a later confirm adds one.
    times = [when for when in (stored.made(f"{hunt.name}-{word}") for word in words)
             if when is not None]
    began = min(times, default=None)
    cut = (last.beside_old and began is not None
           and unfinished(hunt, "recheck", made=max(times)) is not None)

    def its_own(one: Finding) -> bool:
        if began is None:
            return False
        referred = stored.made(one.reference)
        return (referred is not None and referred <= began
                or not set(last.sides(one)).isdisjoint(words)
                or cut and (stored.made(one.arm) or began) <= began)

    its_arms = [(word, sizes[one.number]) for one in last.findings if its_own(one)
                for word in last.sides(one)]
    full = [word for word, cells in its_arms if stored.holds(f"{hunt.name}-{word}", cells)]
    # A recheck that stopped at an arm with none of its runs counted is over: that arm is full.
    if len(full) < len(its_arms) and not any(hunt.none_counted(word) for word in full):
        if last.beside_old != beside_old:
            raise ConfirmError(
                f'recheck {number} of the hunt "{hunt.name}" stopped short, and was begun '
                + ("with the old agent beside the new one: give the old agent again to finish it"
                   if last.beside_old else
                   "without the old agent: finish it as it was begun before one side by side"),
                reason="unfinished")
        planned = last
    else:
        planned = plan(number + 1, beside_old, False)
    if not beside_old:
        short = [one.number for one in findings
                 if not stored.holds(one.reference, sizes[one.number])]
        if short:
            raise ConfirmError(
                f"the reference run of finding {short[0]} has runs missing, and the agent as "
                "it is now cannot finish it: finish it on the agent the finding was confirmed "
                "on, or recheck with the old agent side by side", reason="unfinished")
    return planned


def recheck(hunt: Hunt, *, old: Target | None = None,
            on_progress: Callable[[int, int], None] | None = None) -> list[Rechecked]:
    """Recheck every finding the hunt has written on the agent as it is now: the hunt opened
    with the agent changed. Hands back one ``Rechecked`` for each finding, in their order, and
    none for a hunt with no finding. Without ``old``, a finding whose reference arm ended with
    none of its runs counted has nothing to be compared with: it is left out, with no run made
    for it. One left with no case that has a counted run in both arms once they ran is left out
    too, and where that is every finding it is refused with the reason ``trace answer``.

    Each finding's condition is run over the cases and repeats of its reference arm, in the arm
    ``recheck-<n>-<finding>``, where ``n`` is one above the highest recheck stored; a recheck
    that stopped short is finished first instead, and no new one is begun; a finding confirmed
    after a recheck began is not part of it, and does not make it unfinished. A recheck stops,
    with ``HuntStopped``, where an arm ends with none of its runs counted, and is over: the next
    one is new, since that arm is not made again. Trace is then asked
    once for each finding, the reference arm against the new one, and its p-values are adjusted
    across the findings with Prove's ``bh``. The phrase is read from Trace's verdict and
    direction: *different* at an adjusted p-value at or under ``q`` is ``fails less`` or
    ``fails more``; *different* above it is ``no significant difference``; the other two are
    Trace's own words.

    With ``old``, a way in over the agent as it was, both are run now, side by side: the old
    one in ``recheck-<n>-<finding>-old``, first, and Trace compares those two, so there is no
    gap between the runs to report. Without it, ``gap_days`` is the time between the reference
    arm and this one, as Trace gives it.

    Refused before any run: Trace missing, older than ``TRACE_VERSION`` or printing another
    schema; and,
    with the reason ``unfinished``, a recheck that stopped short and was begun the other way
    (with ``old`` and now without, or without and now with), and, without ``old``, a finding
    whose reference arm has runs missing, which only the agent as it was can run, and a hunt
    none of whose findings can be compared. ``trace
    answer`` comes after the arms ran, which are kept."""
    hunt = _of(hunt)
    _check_progress(on_progress)
    stored = _Stored(hunt)
    findings = _written(hunt)
    if not findings:
        return []  # it had nothing to do, which is not the end of a recheck that was cut
    with command(hunt, "recheck"):
        return _recheck(hunt, old, on_progress, stored, findings)


def _recheck(hunt: Hunt, old: Target | None, on_progress: Callable[[int, int], None] | None,
             stored: _Stored, findings: list[Finding]) -> list[Rechecked]:
    """``recheck``, in a hunt with findings."""
    side_by_side = old is not None
    planned = _plan_recheck(hunt, stored, findings, side_by_side)
    sizes = {finding.number: len(finding.cases) * finding.repeats for finding in findings}
    findings = list(planned.findings)
    check_trace(hunt)

    old_hunt = None if old is None else open_hunt(
        hunt.settings, target=old, cases=hunt.cases, name=hunt.name, existing=True,
        agent_version=hunt._agent_version)
    if old_hunt is not None:
        old_hunt._commands.extend(hunt._commands)  # its runs are this recheck's
    progress = _Progress(on_progress)
    progress.total = sum(sizes[one.number] * len(planned.sides(one)) for one in findings)
    for finding in findings:
        for word in planned.sides(finding):
            side = old_hunt if old_hunt is not None and word.endswith("-old") else hunt
            run_arm(side, word, finding.cases, finding.condition, repeats=finding.repeats,
                    on_progress=progress.arm(sizes[finding.number]))
            check_counted(side, word)

    settings = hunt.settings.confirm
    asked: list[tuple[Finding, str, str, Mapping[str, Any]]] = []
    for finding in findings:
        now = f"{hunt.name}-{planned.sides(finding)[-1]}"
        before = f"{now}-old" if side_by_side else finding.reference
        doc = ask_trace(hunt.store, before, now, max_difference=settings.max_difference,
                        folder=hunt.folder)
        if doc is not None:
            asked.append((finding, before, now, doc))
        elif len(stored.no_outcome((before, now), finding.cases)) < len(finding.cases):
            # Trace refused while there are cases with an outcome in both arms.
            raise _no_answer(_REFUSED, before, now)
    if not asked:
        raise ConfirmError(f"no finding could be compared: for finding {findings[0].number}, "
                           f"{planned.nothing_shared(hunt, findings[0])}. The runs are kept",
                           reason="trace answer")

    adjusted = _adjusted([doc for _, _, _, doc in asked], settings.q)
    rechecked: list[Rechecked] = []
    for (finding, before, now, doc), after in zip(asked, adjusted, strict=True):
        said, direction = doc["verdict"], doc["direction"]
        if said == _DIFFERENT and after <= settings.q:
            phrase = "fails less" if direction == _LESS else "fails more"
        elif said == _DIFFERENT:
            phrase = "no significant difference"
        else:
            phrase = said
        gap = doc["gap_seconds"]
        rechecked.append(Rechecked(
            finding=finding.number, condition=finding.condition, phrase=phrase, before=before,
            now=now, rate_before=_rate(doc, "old"), rate_now=_rate(doc, "new"),
            difference=float(doc["difference"]["points"]),
            lo=_optional(doc["difference"]["lo"]), hi=_optional(doc["difference"]["hi"]),
            p=float(doc["test"]["p"]), adjusted_p=after,
            repeats_needed=(doc["guidance"] or {}).get("repeats"),
            left_out=_read_only(doc["inputs"]["left_out"]),
            no_outcome=stored.no_outcome((before, now), finding.cases),
            gap_days=None if side_by_side or gap is None else float(gap) / _DAY,
            trace=_shown_command(before, now, hunt.store, settings.max_difference),
            ended_failed_before=stored.ended_failed(before),
            ended_failed_now=stored.ended_failed(now),
            landing_before=(old_hunt or hunt).landing(_word(hunt, before), finding.condition),
            landing_now=hunt.landing(_word(hunt, now), finding.condition)))
    return rechecked
