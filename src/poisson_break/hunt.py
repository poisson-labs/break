"""Runs stored on Prove: a hunt's folder, its arms, the control stage, the caps, and resuming.

A **hunt** is a folder, ``<output folder>/<name>``, holding ``hunt.json``, the proposals file a
search writes, and a Prove store. ``open_hunt`` makes one, or opens one that is there, and runs
nothing: every refusal a hunt can meet before its first run is met here. ``latest_hunt`` names
the hunt made last. ``hunt.json`` also keeps, whole, the mix the settings gave when the hunt was
made: how often each condition is met, as ``poisson_break.distribution`` writes it
(``mix_in_force``). So the condition of a stored run can be looked up in it later.

**Every run is a row in a Prove run, and Break decides its outcome.** An arm is one Prove run
in the hunt's store, named ``<hunt>-<arm>``, which Prove's own ``Store`` reads. ``run_arm``
runs one condition on its cases, each a number of times; ``run_search`` runs what a search
hands it, each condition on its own cases, into the one run of the search stage or of the
shrink stage; ``control`` runs the control arm and says what it measured. Each run goes through
the applier and the failure check, and its row's outcome is ``ok`` or ``failed``: an agent that
raises and a run past its limit are failed rows with their kind. Only a run that is not counted
has no outcome, and it carries one line saying why.

**What a run was made with.** Its record names the function that was called, ``target``, which is
the one ``load_target`` loaded and not the one the settings name: a recheck beside the old agent
runs two. It also holds ``agent_version``, the agent's version as another tool handed it over and
as ``open_hunt`` or ``open_rate`` was given it. Nothing here reads either back.

**What a row holds.** Its cell is the case, ``{"case": <id>}``, so arms line up case for case;
a search or shrink row's is the case and the condition by name. Its extra facts hold the run's
record under ``poisson_break`` and ``case_id``, and nothing of the target's own. Its seed is
Prove's, from the arm's salt and the cell, and the salt is the settings' seed and the arm's own
word, so no two arms share a seed and the same settings give the same seeds under any name.

**A run is stored the moment it finishes,** so a stop of any kind loses nothing finished, and a
cell is run once in an arm: asked for again, its stored row is handed back. That is the whole
of resuming. Open the hunt again, make the same calls, and exactly what is missing runs.

**How a stage stops short.** ``HuntStopped`` says why (``reason``), in which arm, and how many
rows the arm keeps: the run cap (``runs``), the dollar cap (``dollars``), a dollar cap that
cannot be held because no run gives a token count (``no token count``), the time cap
(``hours``), more than a tenth of the arm's runs not counted (``not counted``), a tool nobody
classed (``refused``), or a tool the control saw that the way in did not list (``tools``).
The tenth is judged over the runs this opening of the hunt has stored in the arm, once it has
stored ten, so a hunt opened again after the cause is mended goes on from where it stopped.
An arm of fewer can end first: ``check_counted`` stops at one that has ended with none of its
runs counted, for whoever reads a result from it.
Ctrl-C passes through as it is. ``HuntError`` is this module's own refusal, before any run.

**What a run costs.** Its tokens in and out at the settings' two prices. A side priced at 0
needs no count: a run that gave every side with a price above 0 gave its count, and its cost is
known. Any other run is priced at the dearest run of the hunt that gave its count, and at least
at the side it gave. A counted run that cost nothing prices nothing. While no run's count has
cost anything there is nothing to price by: with a cap in dollars the stage stops before its
next run once a run came back without a count, or once ten runs have given none. An agent that
crashed or hung could not say, so that alone stops nothing before the tenth. A hunt whose runs
all gave their count goes on, whatever they cost. The first run of each opening of a hunt is
made whatever its stored runs gave, and the hunt is judged again with that run among them: so a
hunt that stopped for want of a count goes on once the agent gives one, and stops again after
one run when it still gives none.

**The commit a hunt ran on.** A new hunt's ``hunt.json`` holds ``commit``: the ``HEAD`` of the
repository holding the folder the process runs in, whether any tracked file differs from it,
and, when there is no commit to name, why not (``COMMIT_WHY_NOT``). It is written once. A hunt
opened again reads the commit once, before its first run, and adds an entry to
``later_commits`` when it differs from the last one recorded. Git is optional: without it, or
with one that fails, the hunt runs the same and the reading says why.

**What ran on a hunt.** A hunt's folder holds ``commands.json``: for each of ``hunt``, ``confirm``
and ``recheck``, or for ``rate``, that the last of its kind began, when and how it ended, and how
many rows the store then held of its stages. ``command`` is one command, around all it does;
``begin_command`` comes before each thing it writes, and the end is written after the last. So a
command that was killed has no end, and one that wrote nothing leaves the file as it was.

**A way in** is any object with the shape of ``Target``. ``RolloutTarget`` is the first: a plain
Prove target, ``(cfg, seed) -> Episode``, whose tools are wrapped with
``poisson_break.apply.wrap``. ``load_target`` makes one from the settings.

Prove's planner gives the seeds and Prove's store takes the rows. Prove's own runner is not
used: it stores a run that raised with none of its extra facts, and it finishes a run that a
search must keep adding to.
"""

from __future__ import annotations

import contextlib
import datetime
import importlib
import importlib.metadata
import inspect
import json
import math
import numbers
import os
import platform
import re
import shutil
import signal
import sys
import threading
import time
import tomllib
import traceback
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from types import FrameType, MappingProxyType, TracebackType
from typing import Any, Final

from poisson_prove import Episode
from poisson_prove.executor import plan as _plan_run
from poisson_prove.sampler import SweepSpec
from poisson_prove.store import EpisodeRecord, RunManifest, Store, StoreError, config_hash

from poisson_break import __version__, records
from poisson_break import distribution as _distribution
from poisson_break.apply import (
    Reached,
    RunOutOfTime,
    RunResult,
    Session,
    ToolInfo,
    ToolRefused,
    _is_async,
)
from poisson_break.apply import how_reached as _how_reached
from poisson_break.apply import tool_lines as _tool_lines
from poisson_break.changes import (
    _TOOL_NAME,
    CATALOG,
    Change,
    ChangeError,
    Condition,
    InstrumentError,
    NeedsAdapter,
    _kind_of,
    _text_outside,
    marker,
    parse,
    pieces,
)
from poisson_break.changes import check_capabilities as _check_capabilities
from poisson_break.changes import check_registered as _check_registered
from poisson_break.changes import name as _name_of
from poisson_break.checks import _check as _load_check
from poisson_break.checks import _fails as _read_fails
from poisson_break.checks import _word, judge, signals, watch
from poisson_break.distribution import MixError
from poisson_break.interfaces import TARGET_INTERFACE_VERSION, Capabilities, Target
from poisson_break.search import Allowed, _outside
from poisson_break.search import allowed as _allowed
from poisson_break.settings import (
    _LONGEST_RUN_SECONDS,
    DEFAULT_DRAWS,
    FailsTable,
    HuntPlan,
    Settings,
    _held_back,
    _plan_made,
    dump,
    plan_hunt,
)

__all__ = [
    "Hunt",
    "open_hunt",
    "open_held",
    "MadeHunt",
    "made_hunt",
    "made_hunts",
    "Failing",
    "failing",
    "check_fixed",
    "begin_fixed",
    "latest_hunt",
    "passed_over",
    "run_arm",
    "run_search",
    "control",
    "ControlSummary",
    "Budget",
    "RunRow",
    "run_once",
    "HuntStopped",
    "HuntError",
    "NotAsMade",
    "HoldsARate",
    "MixError",
    "mix_in_force",
    "Rate",
    "new_rate",
    "read_rate",
    "latest_rate",
    "earlier_rates",
    "rate_spent",
    "refuse_a_rate",
    "cannot_go_on",
    "open_rate",
    "run_rate",
    "rate_stopped",
    "control_cost",
    "faults_from_outside",
    "Target",
    "RolloutTarget",
    "WAYS_IN",
    "way_in_can",
    "check_vary",
    "check_tool_names",
    "check_changes",
    "check_loads",
    "check_control",
    "check_counted",
    "check_most_counted",
    "not_counted",
    "tools_called",
    "control_measured",
    "read_control",
    "control_repeats_made",
    "check_condition",
    "check_cases",
    "first_seed",
    "reached_now",
    "held_by",
    "load_target",
    "Limits",
    "command",
    "begin_command",
    "close_command",
    "unfinished",
    "ToolInfo",
    "RunResult",
    "TARGET_INTERFACE_VERSION",
]

HUNT_SCHEMA: Final = "poisson_break.hunt/1"
"""The name of the shape of ``hunt.json``; its first key."""

RATE_SCHEMA: Final = "poisson_break.rate/1"
"""The name of the shape of ``rate.json``, which a rate's folder holds beside ``hunt.json``; its
first key."""

COMMANDS_SCHEMA: Final = "poisson_break.commands/1"
"""The name of the shape of ``commands.json``; its first key."""

COMMANDS: Final = MappingProxyType({
    "hunt": re.compile(r"control|search|shrink"),
    "confirm": re.compile(r"confirm-(([2-9]|[1-9][0-9]+)-)?(control|[1-9][0-9]*)"
                          r"|reference-[1-9][0-9]*"),
    "recheck": re.compile(r"recheck-[1-9][0-9]*-[1-9][0-9]*(-old)?"),
    "rate": re.compile(r"rate")})
"""The commands ``commands.json`` has an entry for, each with the names it gives the arms its
stages make: counted from 1, and a confirm stage named from the second on. An arm of another name
is a program's own, whatever its first word."""

ENDS: Final = ("done", "stopped", "failed")
"""How a command ended, as its entry says under ``how``: it did all it had to do, it stopped with
work left, or it ended on an error. A closed list; a command that has not ended has none of them."""

RATE_STATES: Final = ("unfinished", "finished", "no_rate")
"""Where a rate stands, as its ``rate.json`` says under ``state``: runs are left to make; it ended
and gives a rate, or the one end of one; or it ended with more than a tenth of its planned runs not
counted, and gives none."""

ARM_STAGES: Final = ("control", "confirm", "reference", "recheck")
"""The stages an arm can belong to: the first word of the arm's own name."""

SEARCH_STAGES: Final = ("search", "shrink")
"""The two stages ``run_search`` stores, each one Prove run of its own."""

KINDS: Final = ("hunt", "rate", "fixed")
"""What a hunt's folder holds, as its ``hunt.json`` says under ``kind``: a hunt that searches, one
rate, or, in the folder ``fixed`` of a hunt's own, the runs of the last ``recheck --fixed``. A file
with no ``kind`` is an older Break's, and is a hunt."""

REASONS: Final = ("runs", "dollars", "no token count", "hours", "not counted", "refused",
                  "tools")
"""Why a stage stopped short, as ``HuntStopped.reason`` says it."""

COMMIT_WHY_NOT: Final = ("not a git repository", "no commit yet", "git not found", "git failed")
"""Why ``hunt.json``'s ``commit`` holds no commit, as its ``why_not`` says it: a closed list."""

# How long one run of git may take, in seconds, before it is killed and the reading is
# "git failed". Read at each run, not bound once.
_GIT_SECONDS = 10
# Variables that would point git at another repository than the folder's own: a hunt started
# from inside a git hook still reads the repository of the folder it runs in.
_GIT_ELSEWHERE = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                  "GIT_OBJECT_DIRECTORY", "GIT_NAMESPACE")
_COMMIT_ID = re.compile(rb"([0-9a-f]{40}|[0-9a-f]{64})\n?")

_BUDGETED = ("control", "search", "shrink")
# The stages whose arms a hunt has one of, for good. A recheck is numbered on, and a finding
# stands without its reference arm.
_NOT_NUMBERED_ON = ("control", "confirm")
_HUNT_FILE = "hunt.json"
_CANDIDATES_FILE = "candidates.json"
_RATE_FILE = "rate.json"
_COMMANDS_FILE = "commands.json"
# The one stage of a rate, which is also its one arm's word and the word its numbers follow.
_RATE = "rate"
# The kind, and the folder inside the hunt's own, of the runs that hold its findings to being fixed.
_FIXED = "fixed"
# The outcome an agent gives a run it knows it failed. A finding held to being fixed counts it as a
# failure whether ``[fails] outcomes`` lists it or not.
_SAID_FAILED = "failed"
_WORDS = ("outcomes", "checks", "also", "never_call")
# What a way in that answers requests writes of each one, in its hunt's folder.
_WIRE_FILE = "wire.jsonl"
_TIME_UNIT = "seconds"
_BACKEND = "poisson-break"
_NOT_COUNTED = "not counted"
_NO_TOKENS = "no token count"
# How many runs may give no token count, none having given one, before a hunt with a cap in
# dollars stops: as many as it stores before it judges the runs it could not count.
_RUNS_WITH_NO_TOKENS = 10
# Beside the tokens of a stored run that did not give both counts: whether the agent came
# back, and so could have given them, or crashed, hung or was stopped.
_CAME_BACK = "came_back"
_SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
_NAME_ROOM = 48
_MILLION = 1_000_000
_HOUR = 3600.0
# The two things Prove's own tally reads in a row's error line: a run its runner cut off, and a
# fault of its backend. A row Break did not count is neither, whatever its line happens to say.
_PROVES_MARKS = ("timeout", "infra: ")


# ---------------------------------------------------------------------------
# the two refusals
# ---------------------------------------------------------------------------


class HuntError(ValueError):
    """The runs module's own refusal, before any run: one plain line. A name that is not safe
    or is taken, a hunt that is not there, an arm whose first word is no stage, a case the hunt
    does not have, a check or a target that cannot be loaded, a listed tool with no line."""

    def __init__(self, message: str) -> None:
        super().__init__(" ".join(str(message).split()))


class NotAsMade(HuntError):
    """A hunt opened again with other cases than its own, or an arm asked for again as it was not
    made: refused before any run, in a line that names what changed. What changed is put back, or
    a new hunt is started; the same call is refused again."""


class HuntStopped(Exception):
    """A stage that stopped short after work started, with every finished run stored.

    ``reason`` is one of ``REASONS``. ``arm`` is the Prove run the stage was writing,
    ``<hunt>-<arm>``, and ``kept`` the rows that run holds. ``count`` is, for the reason
    ``not counted``, how many rows were not counted: of those this opening of the hunt stored in
    that run, or of all it holds where it ended with none counted. ``cause`` is the refusal
    itself, for the reason ``refused``. ``tools`` names the tools the control saw called that the
    way in did not list, for the reason ``tools``. ``final`` is whether the same hunt, opened
    again, would stop there again with nothing run: an arm that is run once in a hunt is full,
    and none of its runs was counted. A rate stops for the reasons ``dollars``, ``no token
    count``, ``hours`` and ``refused``."""

    def __init__(self, message: str, *, reason: str, arm: str, kept: int,
                 count: int | None = None, cause: BaseException | None = None,
                 tools: Sequence[str] = (), final: bool = False) -> None:
        super().__init__(" ".join(str(message).split()))
        self.reason = reason
        self.arm = arm
        self.kept = kept
        self.count = count
        self.cause = cause
        self.tools = tuple(tools)
        self.final = final


class HoldsARate(HuntError):
    """A rate, asked for where a hunt that searches is wanted: it holds no candidate and no
    finding. ``name`` is the rate's name."""

    def __init__(self, name: str) -> None:
        super().__init__(f'"{name}" holds a rate only: it has no candidates or findings')
        self.name = name


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------


def _shown(value: object) -> str:
    """A value in a sentence, without a Python repr of a list or a mapping."""
    if isinstance(value, str):
        return f'"{value}"'
    if value is None or isinstance(value, bool | int | float):
        return str(value)
    return f"a {type(value).__name__}"


def _async_refusal(what: str, fn: object) -> str:
    """The one line that refuses an async target: Break calls a target as a plain function, so
    an async one would run none of its body. It says how to wrap one."""
    name = getattr(fn, "__name__", None)
    name = name if isinstance(name, str) and name.isidentifier() else "agent"
    return (f"{what} is async, and Break calls a plain function and reads the Episode it "
            "returns: name a plain function that runs it, such as "
            f"def run(cfg, seed): return asyncio.run({name}(cfg, seed))")


def _one_line(wrong: BaseException) -> str:
    text = _text_outside(wrong)
    return f"{type(wrong).__name__}: {text}" if text else type(wrong).__name__


def _listed(words: Sequence[str]) -> str:
    if len(words) < 2:
        return "".join(words)
    return ", ".join(words[:-1]) + " and " + words[-1]


#: What reading or writing a damaged store raises: the store's own refusal, the file system's,
#: and what a file that is not the store's own makes of its readers.
_STORE_TROUBLE = (StoreError, OSError, ValueError, KeyError, TypeError, AttributeError)


@contextlib.contextmanager
def _store(doing: str) -> Iterator[None]:
    """Turn what a store that cannot be read or written raises into this module's refusal, in
    one line that says what was being done. A refusal of this module's own passes through."""
    try:
        yield
    except HuntError:
        raise
    except _STORE_TROUBLE as wrong:
        raise HuntError(f"{doing} ({_one_line(wrong)})") from wrong


def _plural(count: int, one: str, many: str | None = None) -> str:
    return f"{count} {one if count == 1 else (many or one + 's')}"


def _number(value: object) -> float | None:
    """A count of tokens as a number, whatever library's number it is, or ``None`` for anything
    that is not one: text, a count below nought, one too large to hold."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        return None
    try:
        count = float(value)
    except (OverflowError, ValueError):
        return None
    return count if math.isfinite(count) and count >= 0 else None


# ---------------------------------------------------------------------------
# the frozen objects a stage hands back
# ---------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class Limits:
    """What a way in is handed as a run's limits: ``run_seconds``, the run's wall-clock limit,
    the one number the run's session and the failure check hold too. A later limit is a new
    field."""

    run_seconds: float


@dataclass(frozen=True, kw_only=True)
class RunRow:
    """One run, as a stage hands it back: the ``condition`` it ran under, the ``case`` by its
    id, its ``seed``, which is the one in the stored row, its ``outcome`` (``ok``, ``failed`` or
    ``not counted``) and the failure ``kind``, or ``None``. ``reported`` is the outcome the target
    itself reported, or ``None`` where it reported none.

    ``error`` is there in the row ``run_once`` hands back, for a run that crashed, with what the
    agent raised and where, and for one that was not counted, with why. No store holds that text, so
    the row of a stored run never has it. ``landed`` is whether every change of the condition took
    effect in the run; with no change there is none that did not. ``came_back`` is whether the
    agent handed anything back: not where it crashed or was cut off, whatever ``[fails]`` counts."""

    condition: Condition
    case: str
    seed: int
    outcome: str
    kind: str | None
    reported: str | None = None
    error: str | None = None
    landed: bool = True
    came_back: bool = True


@dataclass(frozen=True, kw_only=True)
class Budget:
    """What a hunt may spend and what it has spent, read from what is stored.

    ``runs`` is the cap, the settings' ``search.runs``; ``runs_spent`` counts the stored rows of
    the control, search and shrink stages, runs not counted among them, and ``runs_left`` is the
    rest. ``dollars`` is the cap or ``None``; ``dollars_spent`` is what every stored run cost at
    the two prices, ``None`` when the settings give no prices and when no run gave a token count
    to price by. ``hours`` is the time cap, and ``seconds_spent`` the stored runs' seconds,
    summed. ``no_token_count`` is how many of the stored runs gave no token count for a side
    with a price above 0: each is in ``dollars_spent`` at an estimate, the dearest run that gave
    its count. It is 0 when the settings give no prices."""

    runs: int
    runs_spent: int
    runs_left: int
    dollars: float | None
    dollars_spent: float | None
    hours: float
    seconds_spent: float
    no_token_count: int = 0


@dataclass(frozen=True, kw_only=True)
class ControlSummary:
    """What the control stage measured, read from its stored rows.

    ``runs``, ``failed`` and ``not_counted`` count the rows. ``rate`` is failed over the runs
    that counted, and ``per_case`` the same for each case by its id; a rate with no counted run
    under it is ``None``. ``calls`` is the map of where a tool fault can land: for each case,
    each tool it called with the most calls of it in one run. ``set_aside`` names the cases that
    failed every run that counted, in the cases' own order. ``high_base_rate`` says whether more
    than half the counted runs failed. ``dollars_per_run`` is the mean cost of the runs that
    gave a token count, ``None`` without prices and when none gave one, and ``seconds_per_run``
    the mean time of a run. ``rows`` is every control run."""

    runs: int
    failed: int
    not_counted: int
    rate: float | None
    per_case: Mapping[str, float | None]
    calls: Mapping[str, Mapping[str, int]]
    set_aside: tuple[str, ...]
    high_base_rate: bool
    dollars_per_run: float | None
    seconds_per_run: float | None
    rows: tuple[RunRow, ...]


# ---------------------------------------------------------------------------
# the `rollout` kind: a plain Prove target
# ---------------------------------------------------------------------------


class RolloutTarget:
    """The ``rollout`` way in: a plain Prove target, ``fn(cfg, seed) -> Episode``.

    ``tools`` names the tools it lists. A run opens ``with session:`` around the target, so
    that each tool the target wrapped with ``poisson_break.apply.wrap`` reaches the run, and
    hands the target the case's own mapping as ``cfg``. The target's ``Episode`` says the rest:
    its ``outcome`` is the target's own outcome, and its ``meta`` may carry ``reply``,
    ``tokens_in``, ``tokens_out`` and ``ended``, which says ``limit`` for the agent's own step
    limit. It routes tool calls and nothing more.

    ``reached`` says how each tool is reached, one ``Reached`` a tool, as ``load_target`` found
    it when it loaded the agent; a target made by hand has none. It is this way in's own, and no
    part of what a way in must give. So is the import path ``load_target`` loaded it by, which
    each run's record names; a target made by hand has none, whatever the settings say. So is the
    folder it was loaded or made in, which a crash names the agent's files from."""

    kind = "rollout"
    framework_versions: Sequence[str] = ()
    #: What every rollout target can do, read without making one: route the tool calls.
    CAN: Final = Capabilities(tool_calls=True, model_calls=False, conversation=False)

    def __init__(self, fn: Callable[[Mapping[str, Any], int], Any], *,
                 tools: Iterable[str], reached: Iterable[Reached] = ()) -> None:
        if not callable(fn):
            raise HuntError(f"a rollout target is a function of a case and a seed, not "
                            f"{_shown(fn)}")
        if _is_async(fn):
            raise HuntError(_async_refusal(f"the rollout target {_shown(fn)}", fn))
        if isinstance(tools, str):
            raise HuntError(f"a rollout target's tools are a list of names, not {_shown(tools)}")
        names = tuple(tools)
        for tool in names:
            if not isinstance(tool, str) or not tool:
                raise HuntError(f"a rollout target lists its tools by name, not by "
                                f"{_shown(tool)}")
        self._fn = fn
        self._tools = names
        self._loaded_by: str | None = None
        self._loaded_in = _here()
        self.reached: tuple[Reached, ...] = tuple(reached)

    def tools(self) -> list[ToolInfo]:
        return [ToolInfo(name=tool) for tool in self._tools]

    def capabilities(self) -> Capabilities:
        return self.CAN

    def run(self, case: Mapping[str, Any], session: Session, *, seed: int,
            limits: Limits) -> RunResult:
        with session:
            episode = self._fn(dict(case), seed)
        if inspect.isawaitable(episode):
            # A plain function that hands back its async agent's coroutine: nothing at load
            # says so. Closed here, so that it is not left to be collected never awaited.
            close = getattr(episode, "close", None)
            if callable(close):
                close()
            raise InstrumentError("the target handed back something to await, not an Episode: "
                                  "Break calls a plain function and reads what it returns, so "
                                  "run the async agent inside it, as asyncio.run(...) does")
        if not isinstance(episode, Episode):
            # A reply handed back as it is among them, so the stored line names its type only.
            rest = "and a Prove target hands back an Episode"
            raise InstrumentError(f"the target handed back {_shown(episode)}, {rest}",
                                  kept=f"the target handed back {_kind_of(episode)}, {rest}")
        said = episode.meta
        return RunResult(
            reply=said.get("reply"),
            outcome=episode.outcome,
            tokens_in=said.get("tokens_in"),
            tokens_out=said.get("tokens_out"),
            ended="limit" if said.get("ended") == "limit" else "returned",
        )


WAYS_IN: Final[Mapping[str, type[RolloutTarget]]] = MappingProxyType({
    RolloutTarget.kind: RolloutTarget})
"""Each kind this version has a way in for, by the name the settings file uses, and its class."""


def way_in_can(kind: str) -> Capabilities | None:
    """What the way in for ``kind`` can do, read from its class, so nothing is loaded or run;
    ``None`` for a kind this version has no way in for."""
    way_in = WAYS_IN.get(kind)
    return None if way_in is None else way_in.CAN


def _loaded_by(target: object) -> str | None:
    """The import path ``load_target`` loaded a target by, or ``None`` for one a program made and
    handed over: nothing says what that one is called, and the settings may name another."""
    return target._loaded_by if isinstance(target, RolloutTarget) else None


def load_target(settings: Settings) -> Target:
    """The settings' own way in, made and not run: for ``kind = "rollout"``, the function
    ``target.entry`` names by its import path, ``module:name``, listing every tool ``[tools]``
    names. An entry of another form, one that cannot be imported, one that cannot be called and
    one that is async are each a ``HuntError``: Break calls the target as a plain function, and
    the line says how to wrap an async one.

    Each tool whose ``[tools]`` line has an ``at`` is then wrapped where that says it is, by
    ``poisson_break.apply.wrap_at_load``: a line it refuses is a ``ToolRefused`` naming the
    tool, with nothing replaced. The target's ``reached`` says how each tool that is not ``off``
    is reached, in the file's order: at load, by a ``wrap`` line that has run in this process by
    now, or not seen."""
    if not isinstance(settings, Settings):
        raise TypeError(f"a target is loaded from settings, not {type(settings).__name__}")
    kind, entry = settings.target.kind, settings.target.entry
    if kind != "rollout":
        raise HuntError(f'target.kind is "{kind}", and this loads the rollout kind: a way in '
                        "of another kind is made by its own module and handed to open_hunt")
    if not records.is_import_path(entry):
        raise HuntError(f'target.entry is "{entry}", and a rollout target is named by its '
                        "import path, written module:name")
    module_name, _, attribute = entry.partition(":")
    here = _here()  # the module may leave this folder as it is imported
    try:
        found: Any = importlib.import_module(module_name)
        for part in attribute.split("."):
            found = getattr(found, part)
    except KeyboardInterrupt:
        raise
    except BaseException as wrong:
        # A module that exits while it is imported is one that did not load.
        raise HuntError(f'the target "{entry}" could not be loaded '
                        f"({_one_line(wrong)})") from wrong
    if not callable(found):
        raise HuntError(f'the target "{entry}" is {_shown(found)}, not something that can be '
                        "called")
    if _is_async(found):
        raise HuntError(_async_refusal(f'the target "{entry}"', found))
    reached = _how_reached(settings.tools)
    made = RolloutTarget(found, tools=[tool.name for tool in settings.tools], reached=reached)
    made._loaded_by = entry
    made._loaded_in = here
    return made


# ---------------------------------------------------------------------------
# a hunt
# ---------------------------------------------------------------------------


class Hunt:
    """A hunt that is open: where it is kept, what it was opened with, and its plan.

    ``name`` is the hunt's name and ``folder`` where it is kept, ``<output folder>/<name>``.
    ``store`` is its Prove store, ``folder / "store"``, and ``proposals`` the file a search
    writes its proposals to, ``folder / "proposals.jsonl"``, which this module never writes.
    ``settings``, ``cases`` and ``target`` are what it was opened with, and ``plan`` the run
    counts ``plan_hunt`` gives for these cases. ``reserve`` is how many runs a search leaves
    unspent so that shrinking has some: none under ``screen``, and for any other strategy the
    settings' candidates, times three, times the cases a condition runs on; times two for a hunt
    Break 0.3.6 or before made, which planned its search on that. ``budget()`` reads what the hunt
    has spent, ``stored()`` how many rows its store holds of each arm, ``rows()`` the rows of one,
    and ``landing()`` in how many of an arm's runs a condition reached the agent. ``kind`` is
    ``hunt``, or ``rate`` for one that holds a rate. Nothing here can be assigned."""

    __slots__ = ("name", "kind", "folder", "store", "proposals", "settings", "cases", "target",
                 "plan", "reserve", "_listed", "_capabilities", "_lines", "_fails", "_env", "_read",
                 "_since", "_why_not", "_commit", "_agent_version", "_commands")

    name: str
    kind: str
    folder: Path
    store: Path
    proposals: Path
    settings: Settings
    cases: tuple[Mapping[str, Any], ...]
    target: Target
    plan: HuntPlan
    reserve: int
    _listed: tuple[str, ...]
    _capabilities: Capabilities
    _lines: Mapping[str, Any]
    _fails: Mapping[str, Any]
    _env: Mapping[str, tuple[Any, ...]]
    _read: dict[str, list[_Kept]]
    _since: dict[str, list[int]]
    _why_not: dict[str, dict[str, str]]
    _commit: list[dict[str, Any]]
    _agent_version: str | None
    _commands: list[_Command]

    def __init__(self, *, name: str, folder: Path, settings: Settings,
                 cases: tuple[Mapping[str, Any], ...], target: Target, plan: HuntPlan,
                 listed: tuple[str, ...], capabilities: Capabilities,
                 kind: str = "hunt", agent_version: str | None = None) -> None:
        held: dict[str, Any] = {
            "name": name,
            "kind": kind,
            "folder": folder,
            "store": folder / "store",
            "proposals": folder / "proposals.jsonl",
            "settings": settings,
            "cases": cases,
            "target": target,
            "plan": plan,
            "reserve": _held_back(settings),
            "_listed": listed,
            "_capabilities": capabilities,
            "_lines": _tool_lines(settings.tools),
            "_fails": _fails_table(settings),
            "_env": MappingProxyType({one.name: tuple(one.values) for one in settings.vary.env}),
            # Each arm's rows as last read, so a stage does not read the whole store again for
            # every call. It is checked against the store's own count before it is believed.
            "_read": {},
            # For each arm, how many runs this opening of the hunt has stored in it and how
            # many of those were not counted: what the tenth is judged over.
            "_since": {},
            # For each arm, why the last of those of each case was not counted, in full, the last of
            # them all at the end: what a stop says and the store does not keep.
            "_why_not": {},
            # The commit this opening of the hunt runs on, read once: a new hunt holds the
            # reading it was made with; a hunt opened again reads it before its first run.
            "_commit": [],
            # What this opening of the hunt was handed as the agent's version, for the runs it
            # makes. It is kept nowhere else: another opening may be handed another.
            "_agent_version": agent_version if records.is_agent_version(agent_version) else None,
            # The commands under way on this opening of the hunt, the innermost last: what a
            # beginning is written for.
            "_commands": [],
        }
        for field, value in held.items():
            object.__setattr__(self, field, value)

    def __setattr__(self, field: str, value: object) -> None:
        raise AttributeError(f"a hunt is read-only: {field} cannot be assigned")

    def __delattr__(self, field: str) -> None:
        raise AttributeError(f"a hunt is read-only: {field} cannot be deleted")

    def __repr__(self) -> str:
        return f'<Hunt "{self.name}" in {self.folder}>'

    @property
    def tools(self) -> Mapping[str, Any]:
        """Each tool's line by the tool's name, in the shape a run takes: what the search's
        ``allowed`` takes as ``tools``. Read-only."""
        return self._lines

    def budget(self) -> Budget:
        """What the hunt may spend and what it has spent so far, read from its store. A store
        that cannot be read is a ``HuntError``."""
        return _spent(self, _read_file(self.folder)).budget(self.settings)

    def stored(self) -> Mapping[str, int]:
        """Every arm the hunt's store holds, by its word (the Prove run's name less
        ``<hunt>-``: ``control``, ``search``, ``confirm-1``, ``recheck-1-1-old``), to the rows
        the store holds of it, as Prove counts them: runs not counted are rows. Empty for a
        hunt with no store yet. Read from the store each time it is asked, and read-only; it
        runs nothing, asks Trace nothing and writes nothing. A store that cannot be read is a
        ``HuntError``."""
        if not self.store.is_dir():
            return MappingProxyType({})
        prefix = f"{self.name}-"
        with _store(f'the store of the hunt "{self.name}" could not be read'):
            store = Store(self.store)
            return MappingProxyType({run_id[len(prefix):]: int(store.count(run_id))
                                     for run_id in store.runs() if run_id.startswith(prefix)})

    def rows(self, arm: str) -> tuple[RunRow, ...]:
        """The rows the hunt's store holds of one arm, by its word, in the store's own order,
        which is not the order they were made in; none for an arm that is not there. It runs
        nothing and writes nothing, and it reads a row whatever the settings say of its condition
        now. A store that cannot be read is a ``HuntError``."""
        if not self.store.is_dir():
            return ()
        with _store(f'the store of the hunt "{self.name}" could not be read'):
            store = Store(self.store)
        return tuple(kept.row(kept.condition)
                     for kept in _rows_of(self, store, f"{self.name}-{arm}"))

    def landing(self, arm: str, condition: Condition | str) -> Mapping[str, Any]:
        """In how many of the runs the store holds of one arm, by its word, a condition, given as
        ``run_arm`` takes it, reached the agent. Read-only, with ``runs``, the runs that were
        counted; ``landed``, those of them in which every change of the condition took effect;
        ``not_counted``, the runs that were not counted, which are in neither; and ``changes``, for
        each change its name, ``change``, and in how many of the counted runs it took effect itself,
        ``landed``.

        Whether a change took effect is what the run's own record says. An arm of a search holds
        runs of other conditions too, and they are passed over; of a condition the arm has no run
        of, every count is 0. It runs nothing and writes nothing. A store that cannot be read is a
        ``HuntError``."""
        text = condition if isinstance(condition, str) else _name_of(_resolved(self, condition))
        held: dict[str, list[_Kept]] = {}
        if self.store.is_dir():
            with _store(f'the store of the hunt "{self.name}" could not be read'):
                store = Store(self.store)
            for row in _rows_of(self, store, f"{self.name}-{arm}"):
                held.setdefault(_name_of(row.condition), []).append(row)
        if text not in held:
            # written another way than the store has it: the two are one where both read the same
            text = _canonical(self, text)
            text = next((name for name in held if _canonical(self, name) == text), text)
        kept = held.get(text, [])
        counted = [row for row in kept if row.outcome is not None]
        names = [_name_of(change) for change in kept[0].condition.changes] if kept else pieces(text)
        return MappingProxyType({
            "runs": len(counted),
            "landed": sum(row.landed for row in counted),
            "not_counted": len(kept) - len(counted),
            "changes": tuple(MappingProxyType({
                "change": name, "landed": sum(row.applied[at].applied for row in counted)})
                for at, name in enumerate(names)),
        })

    def none_counted(self, arm: str) -> bool:
        """Whether the hunt's store holds runs of one arm, by its word, and none of them was
        counted. It runs nothing and writes nothing."""
        rows = self.rows(arm)
        return bool(rows) and all(row.outcome == _NOT_COUNTED for row in rows)

    def runs_not_counted(self) -> tuple[Mapping[str, Any], ...]:
        """The runs of the control, search and shrink stages that were not counted: for each
        ``stage`` and ``condition`` with some (empty for no change), in the stages' order and the
        most first, its ``runs``, how many of them were ``not_counted``, and ``why``: each stored
        line that says it, with how many runs hold it. It runs nothing and writes nothing."""
        if not self.store.is_dir():
            return ()
        with _store(f'the store of the hunt "{self.name}" could not be read'):
            store = Store(self.store)
        made: Counter[tuple[str, str]] = Counter()
        lost: dict[tuple[str, str], Counter[str]] = {}
        for stage in _BUDGETED:
            for row in _rows_of(self, store, f"{self.name}-{stage}"):
                made[key := (stage, _name_of(row.condition))] += 1
                if row.outcome is None:
                    lost.setdefault(key, Counter())[row.error or ""] += 1
        order = sorted(lost, key=lambda key: (_BUDGETED.index(key[0]), -lost[key].total(), key[1]))
        return tuple(MappingProxyType({
            "stage": key[0], "condition": key[1], "runs": made[key],
            "not_counted": lost[key].total(), "why": MappingProxyType(dict(
                sorted(lost[key].items(), key=lambda one: (-one[1], one[0]))))}) for key in order)

    def outcomes_counted_ok(self) -> tuple[tuple[str, int], ...]:
        """Each outcome the agent reported that may be a failure and was counted as none, with how
        many of the hunt's runs ended so, the most first: over the control, search and shrink
        stages, where ``[fails] outcomes`` does not list it.

        ``failed`` is one wherever a run ended so, faults or none: no healthy agent ends every run
        so. Any other outcome is one where a change brought it: a run under a change ended so, and
        no run of its case without a change did. One that every counted run without a change ended
        in is never one: a healthy agent has such an outcome. In a rate it is ``failed`` alone. It
        runs nothing and writes nothing."""
        if not self.store.is_dir():
            return ()
        with _store(f'the store of the hunt "{self.name}" could not be read'):
            store = Store(self.store)
        if self.kind == _RATE:
            return _ended_failed(_rows_of(self, store, f"{self.name}-{_RATE}"))
        rows = [row for arm in _BUDGETED for row in _rows_of(self, store, f"{self.name}-{arm}")
                if row.outcome is not None]
        plain = [row for row in rows if not row.condition.changes]
        usual = {row.reported for row in plain}
        by_case: dict[str, set[str | None]] = {}
        for row in plain:
            by_case.setdefault(row.case, set()).add(row.reported)
        fine = [row for row in rows if row.outcome == "ok" and row.reported is not None]
        named = {row.reported for row in fine
                 if row.reported == "failed" or row.reported not in by_case.get(row.case, usual)}
        counts = Counter(row.reported for row in fine if row.reported in named)
        return tuple(sorted(((str(word), runs) for word, runs in counts.items()),
                            key=lambda one: (-one[1], one[0])))


def _fails_table(settings: Settings) -> Mapping[str, Any]:
    """The settings' ``[fails]`` as the mapping the failure check reads."""
    fails = settings.fails
    table: dict[str, Any] = {
        "checks": list(fails.checks),
        "outcomes": list(fails.outcomes),
        "also": list(fails.also),
        "never_call": list(fails.never_call),
        "retry_storm_after": fails.retry_storm_after,
        "run_seconds": fails.run_seconds,
    }
    for key, value in (("own", fails.own), ("max_tool_calls", fails.max_tool_calls),
                       ("max_tokens", fails.max_tokens)):
        if value is not None:
            table[key] = value
    return MappingProxyType(table)


# --- names ---------------------------------------------------------------------------------


def _output_folder(settings: Settings) -> Path:
    """Where the settings keep their hunts. A relative folder is taken from the current one."""
    folder = Path(settings.output.folder)
    return folder if folder.is_absolute() else Path.cwd() / folder


def _target_name(entry: str) -> str:
    """The word a numbered hunt is named from: the last part of the target's entry, lower-cased,
    with each run of anything but ASCII letters and digits turned into one dash."""
    last = re.split(r"[:.]", entry)[-1]
    word = re.sub(r"[^a-z0-9]+", "-", last.lower()).strip("-")[:_NAME_ROOM].strip("-")
    return word or "hunt"


def _next_number(root: Path, word: str) -> int:
    """One more than the highest number a folder ``<word>-<n>`` has there, from 1."""
    numbered = re.compile(re.escape(word) + r"-([0-9]+)")
    highest = 0
    if root.is_dir():
        for path in root.iterdir():
            found = numbered.fullmatch(path.name)
            if found is not None:
                highest = max(highest, int(found.group(1)))
    return highest + 1


def _safe(name: object, what: str) -> str:
    if not isinstance(name, str) or _SAFE_NAME.fullmatch(name) is None:
        raise HuntError(f"{what} is {_shown(name)}, and a name is letters, digits, dots, "
                        "underscores and dashes, starting with a letter or a digit, at most 64 "
                        "characters")
    return name


# --- hunt.json -----------------------------------------------------------------------------


def _plain(value: Any) -> Any:
    """Settings as JSON holds them: a number that is not finite is written as TOML writes it."""
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_plain(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return "nan" if math.isnan(value) else ("inf" if value > 0 else "-inf")
    return value


def _settings_data(settings: Settings) -> dict[str, Any]:
    """The settings as resolved, in the file's own tables and keys, defaults included."""
    data: dict[str, Any] = _plain(tomllib.loads(dump(settings)))
    return data


def _kept_places(places: Iterable[str]) -> list[str]:
    """Each place that holds a tool, as ``hunt.json`` holds it: one in a dictionary or a list is
    the name that holds it with ``[...]`` after it, once. A dictionary's key is the agent's own
    data, which can be a customer's name, and the file is one that people commit."""
    return list(dict.fromkeys(f"{name}[...]" if inside else name for name, inside, _ in
                              (place.partition("[") for place in places)))


def _as_kept(reached: Any) -> Any:
    """What a hunt's file holds of how each tool was reached, as this version writes it: Break
    0.3.8 and before wrote the keys. A value of another shape is handed back as it is."""
    try:
        return [{**one, "places": _kept_places(one["places"])} for one in reached]
    except (TypeError, KeyError, AttributeError):
        return reached


def _reached_data(target: object) -> list[dict[str, Any]] | None:
    """How the rollout way in reached each tool, as ``hunt.json`` holds it; ``None`` for a way
    in of another kind, which says in its own words what it writes."""
    if not isinstance(target, RolloutTarget):
        return None
    return [{"tool": one.tool, "how": one.how, "at": one.at, "places": _kept_places(one.places),
             "held_elsewhere": None if one.held_elsewhere is None else [
                 {"kind": held.kind, "where": held.where} for held in one.held_elsewhere]}
            for one in target.reached]


def _write_file(folder: Path, data: Mapping[str, Any], file: str = _HUNT_FILE) -> None:
    """Write ``hunt.json``, or another of the folder's files, whole, through a temporary file, so a
    reader never finds half. The temporary file is this writer's own, named by its process and
    thread, and is taken away when the write does not finish, so the file is then as it was."""
    path = folder / file
    text = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    temporary = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        temporary.write_text(text, encoding="utf-8")
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            temporary.unlink()
        raise


def _read_file(folder: Path) -> dict[str, Any]:
    """A hunt's file, read and held to its shape."""
    path = folder / _HUNT_FILE
    try:
        data = json.loads(records.plain_file(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise HuntError(f'there is no hunt at "{folder}": it holds no {_HUNT_FILE}') from None
    except (OSError, ValueError, RecursionError) as wrong:
        why = ("it is not text in UTF-8" if isinstance(wrong, UnicodeDecodeError)
               else _one_line(wrong))
        raise HuntError(f'"{path}" could not be read ({why})') from None
    if not isinstance(data, dict) or data.get("schema") != HUNT_SCHEMA:
        raise HuntError(f'"{path}" is not a hunt this Break reads: its schema is not '
                        f"{HUNT_SCHEMA}")
    if not isinstance(data.get("arms"), dict) or not isinstance(data.get("stages"), list):
        raise HuntError(f'"{path}" does not say which runs are which arms')
    odd = _odd_part(data)
    if odd is not None:
        raise HuntError(f'"{path}" could not be read: its {odd} is not as Break writes it')
    return data


def _odd_part(data: Mapping[str, Any]) -> str | None:
    """The first part of a hunt's file that is missing or of another kind than Break writes, of
    those a command reads and has no words of its own for; ``None`` where there is none. A part
    that an older Break did not write may be missing."""
    def every(held: object, kind: type) -> bool:
        return isinstance(held, list) and all(isinstance(one, kind) for one in held)

    try:
        datetime.datetime.fromisoformat(data["created"])
    except (KeyError, TypeError, ValueError):
        return "created"
    settings = data["settings"] if isinstance(data.get("settings"), dict) else {}
    target = settings["target"] if isinstance(settings.get("target"), dict) else {}
    rate = _kind_held(data) == _RATE
    for part, whole in (
            ("kind", _kind_held(data) in ("hunt", _RATE, _FIXED)),
            ("settings.search", isinstance(settings.get("search"), dict)),
            ("later_settings", every(data.get("later_settings", []), dict)),
            ("later_reached", every(data.get("later_reached", []), dict)),
            ("arms", every(list(data["arms"].values()), dict)
             and all(arm.get("cases") is None or every(arm["cases"], str)
                     for arm in data["arms"].values())),
            ("cases", not rate or every(data.get("cases"), str)),
            ("settings.target", not rate or every([target.get("kind"), target.get("entry")], str)),
            ("distribution", not rate or _distribution._is_whole(data.get("distribution")))):
        if not whole:
            return part
    return None


def _kind_held(data: Mapping[str, Any]) -> object:
    """What a hunt's file says its folder holds; a file an older Break wrote says nothing, and is
    of a hunt."""
    return data.get("kind", "hunt")


def _made(folder: Path) -> tuple[datetime.datetime, dict[str, Any]] | None:
    """When the hunt in ``folder`` was made and what its file holds, or ``None`` for a folder that
    is no hunt."""
    try:
        data = json.loads(records.plain_file(folder / _HUNT_FILE).read_text(
            encoding="utf-8"))
        made = datetime.datetime.fromisoformat(data["created"])
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None
    if not isinstance(data, dict) or data.get("schema") != HUNT_SCHEMA:
        return None
    return made if made.tzinfo is not None else made.replace(tzinfo=datetime.UTC), data


def _hunts(root: Path, kind: str | None = None
           ) -> list[tuple[datetime.datetime, str, dict[str, Any]]]:
    """Every hunt kept in ``root``, or every one of one kind, oldest first: when it was made, its
    name, and what its file holds."""
    if not root.is_dir():
        return []
    found = []
    for path in root.iterdir():
        held = _made(path) if path.is_dir() else None
        if held is not None and (kind is None or _kind_held(held[1]) == kind):
            found.append((held[0], path.name, held[1]))
    return sorted(found, key=lambda one: one[:2])


def latest_hunt(settings: Settings) -> str | None:
    """The name of the hunt made last in the settings' output folder, or ``None`` when it holds
    none. Made last, not touched last: working on an older hunt does not make it the latest. A
    folder that holds a rate is passed over."""
    if not isinstance(settings, Settings):
        raise TypeError(f"hunts are looked for by settings, not {type(settings).__name__}")
    found = _hunts(_output_folder(settings), "hunt")
    return found[-1][1] if found else None


def passed_over(settings: Settings, latest: str) -> str | None:
    """Why a hunt that may be newer than ``latest``, the one :func:`latest_hunt` names, could not be
    read, or ``None`` where there is none. When it was made is in the file nobody can read, so its
    number says it: one of the same target with a lower number is older. A rate is no hunt, and
    where ``latest`` is the rate :func:`latest_rate` names, this is asked of the rates alone."""
    root = _output_folder(settings)
    rate = (root / latest / _RATE_FILE).exists()

    def numbered(name: str) -> tuple[bool, int]:
        word, _, number = name.rpartition("-")
        ours = word == latest.rpartition("-")[0] and number.isascii() and number.isdigit()
        return ours, int(number) if ours else 0

    for folder in sorted(root.iterdir(), reverse=True,
                         key=lambda one: (numbered(one.name), one.name)):
        if ((folder / _HUNT_FILE).exists() and (folder / _RATE_FILE).exists() == rate
                and _made(folder) is None
                and not (True, 0) <= numbered(folder.name) < numbered(latest)):
            try:
                _read_file(folder)
            except HuntError as wrong:
                return str(wrong)
    return None


# --- the commit a hunt ran on --------------------------------------------------------------


def _no_commit(why: str) -> dict[str, Any]:
    return {"sha": None, "clean": None, "why_not": why}


def _commit_reading() -> dict[str, Any]:
    """The commit of the repository holding the folder this process runs in, as ``hunt.json``
    holds it: ``sha`` (the full id of ``HEAD``), ``clean`` (no tracked file differs from it)
    and ``why_not`` (one of ``COMMIT_WHY_NOT`` when there is no commit to name).

    Git is optional, and nothing here raises, prints or stops a hunt. At most three runs of
    git, each with no shell, no input, no prompt, its own error stream taken and dropped, and a
    time limit of ``_GIT_SECONDS``. Untracked and ignored files do not count, nor does what a
    submodule holds untracked. ``--no-optional-locks`` keeps ``status`` from rewriting the
    index, so the repository is only read."""
    import shutil
    import subprocess

    git = shutil.which("git")
    if git is None:
        return _no_commit("git not found")
    try:
        folder = os.getcwd()
    except OSError:
        # The folder this process runs in is gone, so no repository holds it.
        return _no_commit("not a git repository")
    env = {key: value for key, value in os.environ.items() if key not in _GIT_ELSEWHERE}
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_OPTIONAL_LOCKS"] = "0"
    env["LC_ALL"] = "C"  # so that git says in English that there is no repository

    def run(*words: str) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(
            [git, "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", folder, *words],
            stdin=subprocess.DEVNULL, capture_output=True, env=env, timeout=_GIT_SECONDS,
            check=False)

    try:
        inside = run("rev-parse", "--is-inside-work-tree")
        if inside.returncode < 0:
            return _no_commit("git failed")
        if inside.returncode != 0 and b"not a git repository" not in inside.stderr.lower():
            # There is one, and git does not answer about it: one it does not trust, say.
            return _no_commit("git failed")
        if inside.returncode != 0 or inside.stdout.strip() != b"true":
            return _no_commit("not a git repository")
        head = run("rev-parse", "--verify", "--quiet", "HEAD^{commit}")
        if head.returncode == 1 and not head.stdout:
            return _no_commit("no commit yet")
        found = _COMMIT_ID.fullmatch(head.stdout)
        if head.returncode != 0 or found is None:
            return _no_commit("git failed")
        status = run("status", "--porcelain=v1", "--untracked-files=no",
                     "--ignore-submodules=untracked")
        if status.returncode != 0:
            return _no_commit("git failed")
    except subprocess.TimeoutExpired:
        return _no_commit("git failed")
    except OSError:
        # A git on the path that cannot be started.
        return _no_commit("git not found")
    except subprocess.SubprocessError:
        return _no_commit("git failed")
    return {"sha": found.group(1).decode("ascii"), "clean": not status.stdout,
            "why_not": None}


_COMMIT_KEYS = ("sha", "clean", "why_not")


def _recorded(value: object, *, at: bool = False) -> dict[str, Any] | None:
    """A commit as ``hunt.json`` holds it, made ready to compare with a reading: its three keys
    (a ``later_commits`` entry less its ``at``), or ``None`` for anything of another shape,
    which reads as "not recorded" and differs from every reading."""
    keys = {*_COMMIT_KEYS, "at"} if at else set(_COMMIT_KEYS)
    if not isinstance(value, dict) or set(value) != keys:
        return None
    return {key: value[key] for key in _COMMIT_KEYS}


# --- what is refused before a hunt is made -------------------------------------------------


def _case_ids(cases: Sequence[Mapping[str, Any]]) -> tuple[str, ...]:
    ids: list[str] = []
    for case in cases:
        if not isinstance(case, Mapping):
            raise HuntError(f"a case is the mapping of its line, not {_shown(case)}")
        ident = case.get("id")
        if not isinstance(ident, str) or not ident:
            raise HuntError(f"a case's id is {_shown(ident)}, and each case a hunt is opened "
                            "with has an id, as the case file's reader gives it")
        if ident in ids:
            raise HuntError(f'two cases have the id "{ident}"')
        ids.append(ident)
    return tuple(ids)


def _asked_of(target: Target, settings: Settings) -> tuple[tuple[str, ...], Capabilities]:
    """Ask the way in for its tools and for what it can do, and hold both to the settings: a
    listed tool with no line is refused, and so is a ``[vary]`` entry the way in cannot make."""
    try:
        listed = tuple(info.name for info in target.tools())
        capabilities = target.capabilities()
    except KeyboardInterrupt:
        raise
    except BaseException as wrong:
        raise HuntError("the way in could not say what tools it has and what it can do "
                        f"({_one_line(wrong)})") from wrong
    if not isinstance(capabilities, Capabilities):
        raise HuntError(f"the way in said it can do {_shown(capabilities)}, and a way in "
                        "answers with what it can do of tool calls, model calls and a "
                        "conversation")
    classed = {tool.name for tool in settings.tools}
    for tool in listed:
        if not isinstance(tool, str) or not tool:
            raise HuntError(f"the way in lists a tool by {_shown(tool)}, not by its name")
        if tool not in classed:
            raise HuntError(f'the agent has the tool "{tool}", and [tools] has no line for it: '
                            "class it read, write or off")
    _check_registered(settings.vary.tools)
    check_vary(settings, capabilities, kind=getattr(target, "kind", None))
    return listed, capabilities


#: The line of ``[vary]`` the changes of each surface come from.
_VARY_LINES = {"tool": "tools", "user": "conversation", "model": "model"}


def check_vary(settings: Settings, capabilities: Capabilities, *,
               kind: str | None = None) -> None:
    """Refuse, before any run, a ``[vary]`` entry the way in cannot make: ``NeedsAdapter``
    naming the change at its first position, the line of ``break.toml`` it comes from (its
    ``key``, such as ``vary.model``), and what to write there. ``kind`` names the way in."""
    for change in _varied(settings):
        try:
            _check_capabilities(Condition(changes=(change,)), capabilities)
        except NeedsAdapter as wrong:
            line = _VARY_LINES[change.surface]
            way_in = f"the {kind} way in" if isinstance(kind, str) and kind else "this way in"
            raise NeedsAdapter(
                f'[vary] {line} in break.toml asks for "{wrong.change}", and {way_in} cannot '
                f"{wrong.doing or 'make it'}: set {line} = [] under [vary]",
                change=wrong.change, doing=wrong.doing, key=f"vary.{line}") from None


def check_tool_names(settings: Settings, *, kind: str | None = None) -> None:
    """Refuse, before any run, a tool Break may put a fault on whose name the name of a change
    cannot hold: a search would take that for a tool no fault fits, and end as if it had looked.
    A ``HuntError`` in one line that names every such tool. A tool that is ``off``, and settings
    with every tool fault off, ask for no fault and are not refused. ``kind`` names the way in.
    It is for what chooses the faults to try, a hunt and a rate: a condition already named, as a
    finding's is, is on another tool, and is run as before."""
    if not settings.vary.tools:
        return
    named = [tool.name for tool in settings.tools
             if tool.tool_class != "off" and not _TOOL_NAME.fullmatch(tool.name)]
    if not named:
        return
    shown = _listed([json.dumps(name, ensure_ascii=not name.isprintable()) for name in named])
    tools, each = ("the tool", "it") if len(named) == 1 else ("the tools", "each")
    where = ("the wrap line in your code, if it has one" if kind in (None, "", "rollout")
             else f"the {kind} way in")
    raise HuntError(
        f"Break can put no fault on {tools} {shown}: a tool's name is ASCII letters, digits, "
        f'"_", ".", "-" and "/", and does not start with ".", "-" or "/": give {each} another '
        f"name in [tools] in break.toml and in {where}; the name your model sees can stay")


def _varied(settings: Settings) -> Iterator[Change]:
    """Each ``[vary]`` entry that asks something of a way in, as a change at its first
    position, in the file's order. A tool fault is asked about on the first tool Break may
    touch; inputs and surroundings ask for nothing."""
    vary = settings.vary
    first = next((tool.name for tool in settings.tools if tool.tool_class != "off"), None)
    if first is not None:
        for fault in vary.tools:
            yield Change(surface="tool", tool=first, fault=fault, call="#1")
    for move in vary.conversation:
        yield Change(surface="user", tool=None, fault=move, call="@1")
    for fault in vary.model:
        yield Change(surface="model", tool=None, fault=fault, call="#1")


def check_loads(settings: Settings, capabilities: Capabilities) -> None:
    """Refuse, before any run, a check of the user's own or a tool's line that a run could not
    use: ``HuntError`` in one line. The check and every stand-in are loaded and neither is run."""
    own = settings.fails.own
    if own is not None:
        try:
            _load_check(own)
        except InstrumentError as wrong:
            raise HuntError(str(wrong)) from wrong
    try:
        Session(Condition(changes=()), seed=0, tools=_tool_lines(settings.tools),
                capabilities=capabilities)
    except InstrumentError as wrong:
        raise HuntError(str(wrong)) from wrong


def _on(settings: Settings, capabilities: Capabilities) -> Allowed:
    """What the settings let a run change, as a search is held to it."""
    vary = settings.vary
    return _allowed(vary={"tools": vary.tools, "inputs": vary.inputs, "max_call": vary.max_call,
                          "env": {one.name: one.values for one in vary.env}},
                    tools=_tool_lines(settings.tools), capabilities=capabilities)


def mix_in_force(settings: Settings, target: Target) -> dict[str, Any] | None:
    """The mix these settings give, as the document ``poisson_break.distribution`` makes: the one
    in the file ``[rate] mix`` names, or Break's own where none is named. Settings loaded from a
    file hold that path from the file's own folder; in settings made any other way it is taken
    from the folder this process runs in. ``None`` where none is named and the settings let
    Break change nothing, so that there is none to make. A file that is not there or is not a mix
    these settings allow is a ``MixError``, whose line names it."""
    return _mix_given(settings, target.capabilities())


def _anything(on: Allowed) -> bool:
    return any(on.tools.values()) or any(on.env.values()) or bool(on.inputs)


def check_changes(settings: Settings, capabilities: Capabilities) -> None:
    """Refuse, before any run, settings that let a hunt change nothing, since it would search for
    nothing: a ``HuntError`` in one line naming ``[vary]``. A rate drawn from a mix of the
    user's own may need no change, and is not asked."""
    if _anything(_on(settings, capabilities)):
        return
    if settings.vary.tools:
        raise HuntError("[vary] in break.toml names tool faults alone, and [tools] has no tool "
                        "Break may change, so a hunt would try nothing: give a tool a class other "
                        'than "off", or name an input operator in inputs or a value in env')
    raise HuntError("[vary] in break.toml names nothing to change, so a hunt would try nothing: "
                    "name a fault in tools, an input operator in inputs or a value in env")


def _mix_given(settings: Settings, capabilities: Capabilities) -> dict[str, Any] | None:
    on = _on(settings, capabilities)
    file = settings.rate.mix
    if file is None:
        return _distribution.default(on) if _anything(on) else None
    try:
        return _distribution.load(file, allowed=on)
    except MixError as wrong:
        said = str(wrong)
        raise MixError(said if file in said else f"{file}: {said}") from None


def refuse_a_rate(settings: Settings, name: str) -> None:
    """Raise ``HoldsARate`` where the folder ``name`` in the settings' output folder holds a rate.
    Anything else about it is left to whoever opens it: a name that cannot be a hunt's, no such
    folder, or a file that cannot be read."""
    try:
        folder = _output_folder(settings) / _safe(name, "the hunt's name")
        rate = folder.is_dir() and _kind_held(_read_file(folder)) == _RATE
    except HuntError:
        return
    if rate:
        raise HoldsARate(name)


def open_hunt(settings: Settings, *, target: Target, cases: Sequence[Mapping[str, Any]],
              name: str | None = None, existing: bool = False,
              agent_version: str | None = None) -> Hunt:
    """Make a new hunt, or with ``existing=True`` open one that is there. Nothing is run.

    ``target`` is the way in, already made, and is not compared with the settings' ``kind``.
    ``cases`` is what ``read_cases`` gives. ``name`` is the hunt's name as given: letters,
    digits, ``.``, ``_`` and ``-``, starting with a letter or a digit, at most 64 characters;
    one that is not, or is taken, is refused and never swapped for a number. With no name a new
    hunt is numbered from the target's name, one above the highest number there.

    Before anything is made: ``plan_hunt`` refuses a plan with no room to search
    (``SettingsError``), and for a hunt that is there only a control stage that does not fit, or
    nothing where its candidates are written, since it has no run left to make; a
    tool the way in lists with no line in ``[tools]``, and a check that
    cannot be loaded or called, are each a ``HuntError``; a ``[vary]`` entry the way in cannot
    make is ``NeedsAdapter``, naming the change; a stand-in a session refuses is
    ``ToolRefused``; and for a new hunt, settings that let it change nothing are a ``HuntError``,
    as is a tool whose name no change can hold (``check_tool_names``),
    and a file ``[rate] mix`` names that is missing or bad is a ``MixError``. A new hunt then has
    its folder and its ``hunt.json``, which holds the commit of the folder this process runs in
    and, whole, the mix the settings give
    (``mix_in_force``), so that each run's condition can be looked up in it later; a hunt opened
    again runs no git here, keeps the mix it was made with and does not read the mix file. The
    commit is read before the folder is made, and a hunt whose file could not be written, or whose
    making was interrupted, leaves no folder: its name and its number are free.

    A hunt that is there is opened under the settings handed in, which apply from then on, so a
    raised cap lets a stopped hunt go on. Its seed and its case ids must be the hunt's own; other
    cases are ``NotAsMade``, a ``HuntError`` that names the ones that are missing or new. The
    cases may come in another order: the hunt goes on in the order it was made with, which is
    the order of ``cases`` on the hunt handed back. A ``[vary.env]`` value the hunt was made or
    run with stays readable in a condition's name after the settings drop it. A folder that holds
    a rate is not opened here: ``HoldsARate``, said before the settings, the cases or the plan
    are held to anything, since none of what a hunt needs is asked of a rate.

    ``agent_version`` is kept as given in the record of each run this opening makes, and nothing
    else is made of it: 64 lowercase hexadecimal characters another tool may hand over. Anything
    else is kept as ``None``. The environment is not read here: the command reads it."""
    if existing and name is not None:
        refuse_a_rate(settings, name)
    held = tuple(cases)
    ids = _case_ids(held)
    if not existing:
        plan = plan_hunt(settings, cases=len(held))
    root = _output_folder(settings)

    if existing:
        if name is None:
            raise HuntError("a hunt that is there is opened by its name, and none was given")
        folder, data = _there(settings, name)
        if records.leads_outside(folder, folder / "store", ""):
            raise HuntError(f'the store of the hunt "{name}" leads outside the hunt\'s folder')
        _same_hunt(data, settings, ids, name)
        plan = _plan_made(settings, cases=len(held),
                          ended=(folder / _CANDIDATES_FILE).is_file())
        # The hunt's own order, whatever order the cases came in: an arm is made on its cases
        # in order, and a search draws from them in order.
        by_id = dict(zip(ids, held, strict=True))
        ids = tuple(data["cases"])
        held = tuple(by_id[ident] for ident in ids)
    elif name is not None:
        folder = root / _safe(name, "the hunt's name")
        if folder.exists():
            raise HuntError(f'a hunt named "{name}" is already in "{root}": give another name, '
                            "or none for a numbered one")

    listed, capabilities = _asked_of(target, settings)
    check_loads(settings, capabilities)

    commit: dict[str, Any] | None = None
    if not existing:
        check_tool_names(settings, kind=getattr(target, "kind", None))
        check_changes(settings, capabilities)
        folder, name, commit = _make_hunt(
            root, name, _target_name(settings.target.entry), settings=settings, target=target,
            ids=ids, kind="hunt", mix=_mix_given(settings, capabilities))
    assert name is not None
    opened = Hunt(name=name, folder=folder, settings=settings, cases=held, target=target,
                  plan=plan, listed=listed, capabilities=capabilities,
                  agent_version=agent_version)
    if commit is not None:
        # A hunt made here runs on the reading it was made with and takes no second one.
        opened._commit.append(commit)
    if existing:
        object.__setattr__(opened, "_env", _env_known(settings, data))
        if "kind" not in data:
            # Break 0.3.6 and before, whose hunt.json has no kind, held back two asks for each
            # candidate. The search proposes by what is left to it, so a hunt planned on that is
            # taken up on it, and proposes what it proposed.
            object.__setattr__(opened, "reserve", _held_back(settings, asks=2))
    return opened


def _there(settings: Settings, name: str) -> tuple[Path, dict[str, Any]]:
    """The folder of the hunt ``name``, and what its file holds."""
    root = _output_folder(settings)
    folder = root / _safe(name, "the hunt's name")
    if not folder.is_dir():
        raise HuntError(f'there is no hunt named "{name}" in "{root}"')
    return folder, _read_file(folder)


def _make_hunt(root: Path, name: str | None, word: str, *, settings: Settings, target: Target,
               ids: Sequence[str], kind: str, mix: Mapping[str, Any] | None,
               beside: Callable[[Path, str], None] | None = None
               ) -> tuple[Path, str, dict[str, Any]]:
    """Make a new hunt's folder and write its ``hunt.json``: the folder, the hunt's name, and the
    commit it was made on. With no name it is numbered from ``word``. ``beside`` writes what else
    the folder must hold, and is called first, so that a folder with a ``hunt.json`` holds it."""
    # Read before the folder is made: git can take seconds, and an interrupt there must leave
    # nothing behind.
    commit = _commit_reading()
    folder, name = _make_folder(root, name, word)
    try:
        made = datetime.datetime.now(datetime.UTC)
        others = [when for when, other, _ in _hunts(root) if other != name]
        if others and made <= others[-1]:
            made = others[-1] + datetime.timedelta(microseconds=1)
        about = _about(name, kind, made, settings=settings, target=target, commit=commit, ids=ids,
                       mix=mix)
        if beside is not None:
            beside(folder, name)
        _write_file(folder, about)
    except BaseException:
        # A folder with no hunt.json is no hunt, and would hold its name and its number. It was
        # made here and holds nothing else, so it is taken away; one that holds anything is left.
        with contextlib.suppress(OSError):
            if not (folder / _HUNT_FILE).exists():
                (folder / _RATE_FILE).unlink(missing_ok=True)
            folder.rmdir()
        raise
    return folder, name, commit


def _about(name: str, kind: str, made: datetime.datetime, *, settings: Settings, target: Target,
           commit: Mapping[str, Any], ids: Sequence[str], mix: Mapping[str, Any] | None
           ) -> dict[str, Any]:
    """What a new ``hunt.json`` holds, before any run."""
    about: dict[str, Any] = {
        "schema": HUNT_SCHEMA,
        "name": name,
        "kind": kind,
        "created": made.isoformat(),
        "settings": _settings_data(settings),
        "commit": dict(commit),
        "cases": list(ids),
        "distribution": mix,
        "stages": [],
        "arms": {},
    }
    reached = _reached_data(target)
    if reached is not None:
        about["reached"] = reached
    return about


def _recorded_settings(data: Mapping[str, Any]) -> list[Any]:
    """The settings a hunt's file holds: those it was made with, then those of each later opening
    that ran under others, as they are written."""
    later = data.get("later_settings")
    return [data.get("settings"),
            *(entry.get("settings") for entry in (later if isinstance(later, list) else [])
              if isinstance(entry, dict))]


def _env_known(settings: Settings, data: Mapping[str, Any]) -> Mapping[str, tuple[Any, ...]]:
    """The ``[vary.env]`` values a hunt opened again reads a condition's name against: the
    settings' own, first and as they list them, then each value the hunt's file says it was
    made or later run with and the settings no longer list. So a condition stored under a
    value since removed is still read, and its value is passed with the type it had."""
    known: dict[str, list[Any]] = {one.name: list(one.values) for one in settings.vary.env}
    for made in _recorded_settings(data):
        vary = made.get("vary") if isinstance(made, dict) else None
        env = vary.get("env") if isinstance(vary, dict) else None
        if not isinstance(env, dict):
            continue
        for setting, values in env.items():
            if not isinstance(setting, str) or not isinstance(values, list):
                continue
            listed = known.setdefault(setting, [])
            written = {str(value) for value in listed}
            for value in values:
                if isinstance(value, str | int | float | bool) and str(value) not in written:
                    listed.append(value)
                    written.add(str(value))
    return MappingProxyType({setting: tuple(values) for setting, values in known.items()})


def _same_hunt(data: Mapping[str, Any], settings: Settings, ids: tuple[str, ...],
               name: str) -> None:
    """Hold a hunt opened again to what must equal the hunt as made: the seed and the case
    ids, in any order. Without them a resumed arm could not equal an unstopped one."""
    made = data.get("settings")
    seed = made.get("search", {}).get("seed") if isinstance(made, dict) else None
    if seed != settings.search.seed:
        raise HuntError(f'the hunt "{name}" was made with search.seed {_shown(seed)}, and these '
                        f"settings give {settings.search.seed}: a hunt is opened again under "
                        "its own seed")
    kept = data.get("cases")
    if (not isinstance(kept, list) or not all(isinstance(ident, str) for ident in kept)
            or len(set(kept)) != len(kept)):
        raise HuntError(f'the hunt "{name}" has no list of the cases it was made with in its '
                        f"{_HUNT_FILE}")
    _refuse_changed(name, _cases_changed(kept, ids))


def _refuse_changed(name: str, changed: str) -> None:
    if changed:
        raise NotAsMade(f'the hunt "{name}" was made with other cases than these: {changed}. Put '
                        "them back, or start a new hunt")


# ---------------------------------------------------------------------------
# a hunt whose findings are held to being fixed
# ---------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class MadeHunt:
    """A hunt as its folder holds it, read and not opened: no agent is loaded for it and nothing is
    written. ``arms`` is each arm its file names, by the arm's word, to the condition it ran under;
    ``reached`` how Break reached the tools when the hunt was made and at each later opening that
    differed, a list for each in the file's own shape, and empty in a file that does not say;
    ``max_difference`` the largest difference its confirm stage was to see."""

    name: str
    folder: Path
    arms: Mapping[str, str]
    reached: tuple[tuple[Mapping[str, Any], ...], ...]
    max_difference: float


def _made_hunt(folder: Path, data: Mapping[str, Any]) -> MadeHunt:
    name, prefix = folder.name, f"{folder.name}-"
    try:
        difference = float(data["settings"]["confirm"]["max_difference"])
        if not 0 < difference < 1:
            raise ValueError(difference)
        reached = tuple(
            tuple(one for one in tools if isinstance(one, dict))
            for tools in (data.get("reached") or (),
                          *(entry["reached"] for entry in data.get("later_reached") or ())))
    except (KeyError, TypeError, ValueError):
        raise HuntError(f'the hunt "{name}" does not hold the settings it was made with in its '
                        f"{_HUNT_FILE}") from None
    arms = {run_id[len(prefix):]: str(about.get("condition", ""))
            for run_id, about in data["arms"].items()
            if run_id.startswith(prefix) and isinstance(about, dict)}
    return MadeHunt(name=name, folder=folder, arms=MappingProxyType(arms), reached=reached,
                    max_difference=difference)


def made_hunt(settings: Settings, name: str) -> MadeHunt:
    """The hunt ``name`` as its folder holds it. One that is not there, or whose file cannot be
    read, is a ``HuntError``, and a rate is ``HoldsARate``."""
    folder, data = _there(settings, name)
    if _kind_held(data) == _RATE:
        raise HoldsARate(name)
    return _made_hunt(folder, data)


def made_hunts(settings: Settings) -> tuple[MadeHunt, ...]:
    """Every hunt in the settings' output folder as its folder holds it, in the order of their
    names; a rate is passed over. A ``hunt.json`` that cannot be read is a ``HuntError`` and is
    not passed over: what it holds is not known."""
    root = _output_folder(settings)
    if not root.is_dir():
        return ()
    held = [(folder, _read_file(folder)) for folder in sorted(root.iterdir())
            if (folder / _HUNT_FILE).exists()]
    return tuple(_made_hunt(folder, data) for folder, data in held if _kind_held(data) != _RATE)


@dataclass(frozen=True, kw_only=True)
class Failing:
    """What counts as a failure where a hunt's finding is held to the agent as it is now.

    ``fails`` is the ``[fails]`` a run is judged by. ``left`` is each word the hunt had in one of
    its lists and the settings have no more, with the list's name: it counts all the same.
    ``names_failed`` is whether ``outcomes`` lists ``failed`` now or did for the hunt; it counts
    either way."""

    fails: FailsTable
    left: tuple[tuple[str, str], ...]
    names_failed: bool


def _failing(settings: Settings, name: str, data: Mapping[str, Any]) -> Failing:
    """:func:`failing`, of what the hunt's file holds."""
    now = settings.fails
    recorded = []
    for made in _recorded_settings(data):
        table = made.get("fails") if isinstance(made, dict) else None
        if not isinstance(table, dict) or not all(
                isinstance(table.get(key, []), list)
                and all(isinstance(word, str) for word in table.get(key, [])) for key in _WORDS):
            raise HuntError(f'the hunt "{name}" does not hold what counted as a failure for it in '
                            f"its {_HUNT_FILE}")
        recorded.append(table)
    left: list[tuple[str, str]] = []
    lists: dict[str, tuple[str, ...]] = {}
    for key in _WORDS:
        words = getattr(now, key)
        more = tuple(dict.fromkeys(word for table in recorded for word in table.get(key, ())
                                   if word not in words))
        lists[key] = (*words, *more)
        left += [(key, word) for word in more]
    names_failed = _SAID_FAILED in lists["outcomes"]
    if not names_failed:
        lists["outcomes"] += (_SAID_FAILED,)
    fails = replace(now, outcomes=lists["outcomes"], checks=lists["checks"], also=lists["also"],
                    never_call=lists["never_call"])
    if ("also", "over_budget") in left and fails.max_tool_calls is None \
            and fails.max_tokens is None:
        # The word counts what is over a number, and the numbers left with it: the hunt's last.
        last = [table for table in recorded if "over_budget" in table.get("also", ())][-1]
        fails = replace(fails, max_tool_calls=last.get("max_tool_calls"),
                        max_tokens=last.get("max_tokens"))
    return Failing(fails=fails, left=tuple(left), names_failed=names_failed)


def failing(settings: Settings, name: str) -> Failing:
    """What counts as a failure where the findings of the hunt ``name`` are held to the agent as
    it is now: the one place that says it.

    A run fails by a word of ``outcomes``, ``checks``, ``also`` or ``never_call`` that the settings
    list now, or that the hunt's file holds, which has the settings of every opening that stored a
    run: a change that takes a fix out can take its word out too. It fails where the agent itself
    ends it as ``failed``, listed or not. The numbers of ``[fails]`` and the user's own check are
    the settings' own, for an agent grows; only where ``over_budget`` left and took both its numbers
    with it are they the hunt's last. A check or a signal of the hunt's that Break does not know is
    a ``HuntError``: no run could be judged by it."""
    counts = _failing(settings, name, _there(settings, name)[1])
    try:
        _read_fails(_fails_table(replace(settings, fails=counts.fails)))
    except InstrumentError as wrong:
        raise HuntError(str(wrong)) from None
    return counts


def open_held(settings: Settings, *, target: Target, cases: Sequence[Mapping[str, Any]],
              name: str, agent_version: str | None = None) -> Hunt:
    """Open a hunt that is there to hold its findings to the agent as it is now. Nothing is run,
    and nothing of the hunt is written.

    It asks less of the hunt than ``open_hunt``: the cases, their order and the seed of the
    settings may be others than the hunt was made with, so a case may have been added since, and a
    finding's own cases are its caller's to look for. What counts as a failure is what
    :func:`failing` says. ``[vary]`` has no say, for it is what a search may try. The settings,
    the way in, the user's check and the tools' lines are refused as ``open_hunt`` refuses them,
    and a rate is ``HoldsARate``."""
    refuse_a_rate(settings, name)
    held = tuple(cases)
    _case_ids(held)
    folder, data = _there(settings, name)
    judged = replace(settings, fails=_failing(settings, name, data).fails)
    nothing = replace(settings.vary, tools=(), inputs=(), conversation=(), model=())
    listed, capabilities = _asked_of(target, replace(judged, vary=nothing))
    check_loads(judged, capabilities)
    hunt = Hunt(name=name, folder=folder, settings=judged, cases=held, target=target,
                plan=_plan_made(judged, cases=len(held), ended=True), listed=listed,
                capabilities=capabilities, agent_version=agent_version)
    object.__setattr__(hunt, "_env", _env_known(judged, data))
    return hunt


def check_fixed(hunt: Hunt) -> Path:
    """The folder ``fixed`` in the hunt's own, there or not. :func:`begin_fixed` empties it, so it
    is a ``HuntError`` where it is not this command's to empty: a link in its place, one that leads
    out of the hunt's folder, and one that holds a hunt, which is what a ``hunt.json`` that does not
    say the folder is for these runs is taken for."""
    hunt = _of(hunt)
    folder = hunt.folder / _FIXED
    if folder.is_symlink() or records.leads_outside(hunt.folder, folder, ""):
        raise HuntError(f'"{folder}" leads outside the folder of the hunt "{hunt.name}"')
    for held in (folder, folder / "store"):
        if not os.path.lexists(held / _HUNT_FILE):
            continue
        try:
            ours = held == folder and _kind_held(_read_file(held)) == _FIXED
        except HuntError:
            ours = False
        if not ours:
            raise HuntError(f'"{folder}" is emptied to keep these runs in, and '
                            f'"{held / _HUNT_FILE}" is not of such runs: move the hunt that is '
                            "there to another folder")
    return folder


def begin_fixed(hunt: Hunt) -> Hunt:
    """Make the folder ``fixed`` in the hunt's own, for runs that hold its findings to being
    fixed, and hand back the hunt that keeps its runs there: the same cases, settings and way in,
    with a ``hunt.json`` and a store of its own, so the hunt's files are only read and its caps
    count these runs alone. What an earlier call kept there is thrown away, for it was of another
    agent."""
    hunt = _of(hunt)
    commit = _commit_reading()
    folder = check_fixed(hunt)
    try:
        folder.mkdir(exist_ok=True)
        (folder / _HUNT_FILE).unlink(missing_ok=True)
        if (folder / "store").exists():
            shutil.rmtree(folder / "store")
        _write_file(folder, _about(
            hunt.name, _FIXED, datetime.datetime.now(datetime.UTC), settings=hunt.settings,
            target=hunt.target, commit=commit, ids=[str(case["id"]) for case in hunt.cases],
            mix=None))
    except OSError as wrong:
        raise HuntError(f'"{folder}", where these runs are kept, could not be made anew '
                        f"({wrong.strerror})") from None
    made = Hunt(name=hunt.name, folder=folder, settings=hunt.settings, cases=hunt.cases,
                target=hunt.target, plan=hunt.plan, listed=hunt._listed,
                capabilities=hunt._capabilities, kind=_FIXED, agent_version=hunt._agent_version)
    object.__setattr__(made, "_env", hunt._env)
    made._commit.append(commit)
    return made


#: How many case ids a line names on each side before it counts the rest.
_NAMED = 3


def _cases_changed(made: Sequence[str], now: Sequence[str]) -> str:
    """What differs between the cases a hunt or an arm was made with and those it is given now,
    in any order: the ids missing, then the new ones. Empty when they are the same."""
    said = []
    for ids, word in (([one for one in made if one not in set(now)], "missing"),
                      ([one for one in now if one not in set(made)], "new")):
        if not ids:
            continue
        names = [_shown(ident) for ident in ids[:_NAMED]]
        if len(ids) > _NAMED:
            names.append(f"{len(ids) - _NAMED} more")
        said.append(f"{_listed(names)} {'is' if len(ids) == 1 else 'are'} {word}")
    return ", and ".join(said)


def _make_folder(root: Path, name: str | None, word: str) -> tuple[Path, str]:
    """Make the hunt's folder, numbered from ``word`` when no name was given."""
    if name is not None:
        folder = root / name
        try:
            folder.mkdir(parents=True)
        except FileExistsError:
            raise HuntError(f'a hunt named "{name}" is already in "{root}"') from None
        except OSError as wrong:
            raise HuntError(f'"{root}" cannot be written ({wrong.strerror})') from None
        return folder, name
    while True:
        numbered = f"{word}-{_next_number(root, word)}"
        try:
            (root / numbered).mkdir(parents=True)
        except FileExistsError:
            continue
        except OSError as wrong:
            raise HuntError(f'"{root}" cannot be written ({wrong.strerror})') from None
        return root / numbered, numbered


# ---------------------------------------------------------------------------
# what the store holds
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Kept:
    """One stored row, as far as this module reads it back."""

    key: tuple[str, int]
    condition: Condition
    case: str
    seed: int
    outcome: str | None
    kind: str | None
    seconds: float
    tokens: tuple[float | None, float | None]
    came_back: bool
    calls: tuple[records.Call, ...]
    reported: str | None
    """The outcome the target reported, or ``None`` where it reported none."""
    applied: tuple[records.Applied, ...]
    """The record's changes, in the condition's order, each with whether it took effect and on
    which call first."""
    error: str | None
    """The stored line that says why the run was not counted; ``None`` for one that was."""

    @property
    def landed(self) -> bool:
        return _all_landed(self.applied)

    def row(self, condition: Condition) -> RunRow:
        return RunRow(condition=condition, case=self.case, seed=self.seed,
                      outcome=_NOT_COUNTED if self.outcome is None else self.outcome,
                      kind=self.kind, reported=self.reported, landed=self.landed,
                      came_back=self.came_back)


def _all_landed(changes: Iterable[records.Applied]) -> bool:
    """Whether every change of a run's condition took effect in it, by the run's own record: what it
    is for a run to have landed. With no change there is none that did not."""
    return all(change.applied for change in changes)


def _rows_of(hunt: Hunt, store: Store, run_id: str) -> list[_Kept]:
    """A Prove run's rows, read by Prove's store; none for a run that is not there yet. What
    was read last is kept and used again while the store counts as many rows as it holds: a run
    only ever gains rows."""
    with _store(f'the run "{run_id}" could not be read from the hunt\'s store'):
        if run_id not in store.runs():
            return []
        known = hunt._read.get(run_id)
        if known is not None and len(known) == store.count(run_id):
            return known
        kept = _kept_rows(store, run_id)
    hunt._read[run_id] = kept
    return kept


def _kept_rows(store: Store, run_id: str) -> list[_Kept]:
    """A Prove run's rows as this module reads them back."""
    with _store(f'the run "{run_id}" could not be read from the hunt\'s store'):
        found = store.read(run_id).to_dict("records")
    kept: list[_Kept] = []
    for row in found:
        try:
            record = records.RunRecord.from_dict(row["meta"][records.META_KEY])
        except (KeyError, TypeError, records.RecordError) as wrong:
            raise HuntError(f'the run "{run_id}" holds a row with no record Break can read '
                            f"({_one_line(wrong)})") from None
        with _store(f'the run "{run_id}" in the hunt\'s store holds a row Break cannot read'):
            spent = row["backend_meta"]
            spent = spent.get(records.META_KEY) if isinstance(spent, Mapping) else None
            spent = spent if isinstance(spent, dict) else {}
            outcome = row["outcome"] if isinstance(row["outcome"], str) else None
            kind = record.failure.kind
            # A row an earlier version stored does not say whether the agent came back: one
            # that counted, and neither crashed nor hung, did.
            came_back = spent.get(_CAME_BACK, outcome is not None
                                  and kind not in ("crashed", "hung"))
            kept.append(_Kept(
                key=(str(row["config_hash"]), int(row["replicate_index"])),
                condition=Condition(changes=tuple(
                    Change(surface=one.surface, tool=one.tool, fault=one.fault, call=one.call)
                    for one in record.condition.changes)),
                case=record.case,
                seed=int(row["seed"]),
                outcome=outcome,
                kind=kind,
                seconds=float(row["wall_time"]),
                tokens=(_number(spent.get("tokens_in")), _number(spent.get("tokens_out"))),
                came_back=came_back is True,
                calls=record.calls,
                reported=record.target_outcome,
                applied=record.condition.changes,
                error=row["error"] if isinstance(row["error"], str) else None,
            ))
    return kept


def _gave_both(tokens: tuple[float | None, float | None]) -> bool:
    """Whether a run gave both sides of its token count."""
    return tokens[0] is not None and tokens[1] is not None


def _gave_count(tokens: tuple[float | None, float | None], settings: Settings) -> bool:
    """Whether a run gave the counts its cost needs: every side with a price above 0. A side
    priced at 0 costs nothing however many tokens it had, so it needs no count."""
    limits = settings.limits
    return all(count is not None or price == 0 for count, price in
               zip(tokens, (limits.input_per_million, limits.output_per_million), strict=True))


def _cost(tokens: tuple[float | None, float | None], settings: Settings) -> float:
    """What a run's known tokens cost at the two prices: the whole of a run that gave every
    side with a price above 0, and the least that any other can have cost."""
    limits = settings.limits
    paid = 0.0
    for count, price in zip(tokens, (limits.input_per_million, limits.output_per_million),
                            strict=True):
        if count is not None and price is not None:
            paid += count * price
    return paid / _MILLION


def _cap_text(settings: Settings) -> str:
    """The cap in dollars, in cents where it is a whole number of them: $0.10, and not $0.1."""
    cap = settings.limits.dollars or 0.0
    return f"${cap:.2f}" if round(cap, 2) == cap else f"${cap:g}"


def _hours_text(settings: Settings) -> str:
    """The hours the runs may take, as a line writes them."""
    return f"{settings.limits.hours:g} hour{'' if settings.limits.hours == 1 else 's'}"


def _has_prices(settings: Settings) -> bool:
    return settings.limits.input_per_million is not None


def _exactly(costs: Sequence[float]) -> float:
    """The sum of some costs, the same in whatever order the runs were read; one too large to
    hold is infinite, which is past any cap."""
    try:
        return math.fsum(costs)
    except OverflowError:
        return math.inf


class _Money:
    """What stored runs cost, at the settings' two prices.

    A run that gave its token count, every side with a price above 0, costs what its tokens
    cost. Any other is priced at the dearest run that gave one, and at least at the side it gave.
    It follows from which runs are there and not from their order, so a hunt taken up again
    comes to the sums it had when it stopped."""

    def __init__(self, settings: Settings, rows: Iterable[_Kept]) -> None:
        self._settings = settings
        self._costs: list[float] = []
        self._least: list[float] = []
        self._dearest = 0.0
        self.came_back_without = False
        for row in rows:
            self.add(row)

    def add(self, row: _Kept) -> None:
        cost = _cost(row.tokens, self._settings)
        if _gave_count(row.tokens, self._settings):
            self._costs.append(cost)
            self._dearest = max(self._dearest, cost)
        else:
            self._least.append(cost)
            self.came_back_without = self.came_back_without or row.came_back

    @property
    def without_count(self) -> int:
        """How many of the runs gave no token count."""
        return len(self._least)

    @property
    def none_can_be_priced(self) -> bool:
        """Whether there is no run to price the others by, and no reason to wait for one: no
        run's count has cost anything, and a run came back without a count or ten gave none. A
        counted run that cost nothing prices nothing, so it does not count as one to price by."""
        return not self._dearest and (self.came_back_without
                                      or len(self._least) >= _RUNS_WITH_NO_TOKENS)

    def silent(self) -> str:
        """Why nothing can be priced, in one clause."""
        runs = len(self._least)
        if not self._costs:
            return ("the agent gives no token count" if self.came_back_without else
                    f"none of the hunt's {runs} runs gave a token count")
        said = ("a run came back with no token count" if self.came_back_without else
                f"{runs} of the hunt's runs gave no token count")
        return f"{said}, and no run that gave one has cost anything"

    def total(self) -> float:
        return _exactly([*self._costs, *(max(self._dearest, one) for one in self._least)])

    def dearest(self) -> float:
        """The price of the dearest run, which is what the next one is priced at."""
        return max([self._dearest, *self._least])

    def known_total(self) -> float | None:
        """The total to tell a reader: ``None`` when it would be nothing for runs that gave no
        count, which nobody could price."""
        total = self.total()
        return None if self._least and not total else total

    def mean(self) -> float | None:
        """The mean cost of the runs that gave their count. ``None`` when none did, and when
        those that did cost nothing while others gave none: that is no price for a run."""
        if not self._costs or (self._least and not self._dearest):
            return None
        return _exactly(self._costs) / len(self._costs)


@dataclass
class _Spent:
    """What a hunt has stored, counted for its caps: the rows of the control, search and shrink
    stages, every row's tokens and seconds, and each arm's rows by the arm's name."""

    arms: dict[str, list[_Kept]]
    stages: dict[str, str]

    def budget(self, settings: Settings) -> Budget:
        every = [row for rows in self.arms.values() for row in rows]
        runs = sum(len(rows) for run_id, rows in self.arms.items()
                   if self.stages.get(run_id) in _BUDGETED)
        money = _Money(settings, every) if _has_prices(settings) else None
        return Budget(
            runs=settings.search.runs,
            runs_spent=runs,
            runs_left=max(0, settings.search.runs - runs),
            dollars=settings.limits.dollars,
            dollars_spent=None if money is None else money.known_total(),
            hours=settings.limits.hours,
            seconds_spent=sum(row.seconds for row in every),
            no_token_count=0 if money is None else money.without_count,
        )


def _spent(hunt: Hunt, data: Mapping[str, Any]) -> _Spent:
    """Read what the hunt has stored, arm by arm, as its file names them."""
    with _store(f'the store of the hunt "{hunt.name}" could not be read'):
        store = Store(hunt.store)
    stages = {run_id: str(about.get("stage")) for run_id, about in data["arms"].items()
              if isinstance(about, dict)}
    return _Spent(arms={run_id: list(_rows_of(hunt, store, run_id)) for run_id in stages},
                  stages=stages)


# ---------------------------------------------------------------------------
# one run
# ---------------------------------------------------------------------------


class _CutOff:
    """Cuts a run off at its limit, so that a tool that never returns ends the run and not the
    hunt. It raises ``RunOutOfTime`` inside the target, which the failure check reads as a run
    past its limit. This can be done on the main thread of a program, where the system can
    interrupt what is running; anywhere else it does nothing, and a run past its limit is still
    caught by its session's clock on its next call, and by the measured time."""

    def __init__(self, seconds: float) -> None:
        self._seconds = seconds
        self._on = (hasattr(signal, "setitimer") and hasattr(signal, "SIGALRM")
                    and threading.current_thread() is threading.main_thread())
        self._armed = False
        self._due = 0.0
        self._started = 0.0
        self._before: Any = None
        self._pending: tuple[float, float] = (0.0, 0.0)

    def _leaving(self, frame: FrameType | None) -> bool:
        """Whether the alarm went off while this timer was being taken down: ``__exit__`` is
        what was running, or what called it."""
        while frame is not None:
            if frame.f_code is _CutOff.__exit__.__code__ and frame.f_locals.get("self") is self:
                return True
            frame = frame.f_back
        return False

    def _fire(self, signum: int, frame: FrameType | None) -> None:
        if not self._armed:
            return
        if self._leaving(frame):
            # The run is over and the timer is being put back: raising here would leave the
            # alarm set and this handler in place for the rest of the program.
            self._armed = False
            return
        left = self._due - time.monotonic()
        if left > 0:
            signal.setitimer(signal.ITIMER_REAL, min(left, _LONGEST_RUN_SECONDS))
            return
        # Asked again a second later, for an agent that swallowed the first.
        signal.setitimer(signal.ITIMER_REAL, 1.0)
        raise RunOutOfTime(f"the run passed its limit of {self._seconds:g} seconds and was "
                           "cut off")

    def __enter__(self) -> _CutOff:
        if self._on:
            self._started = time.monotonic()
            self._due = self._started + self._seconds
            # The program's own timer is stopped before its handler is replaced, so an alarm of
            # its own cannot arrive at this one, and what it had left is kept to give back.
            self._pending = signal.setitimer(signal.ITIMER_REAL, 0)
            self._before = signal.signal(signal.SIGALRM, self._fire)
            try:
                self._armed = True
                # A limit longer than the system's timer holds is timed at the longest it does.
                signal.setitimer(signal.ITIMER_REAL, min(self._seconds, _LONGEST_RUN_SECONDS))
            except BaseException:
                self._put_back()
                raise
        return self

    def __exit__(self, kind: type[BaseException] | None, wrong: BaseException | None,
                 trace: TracebackType | None) -> None:
        if not self._on:
            return
        self._put_back()

    def _put_back(self) -> None:
        self._armed = False
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, self._before)
        delay, interval = self._pending
        if delay > 0:
            # A timer the program had running before the run is given back what it had left.
            left = max(delay - (time.monotonic() - self._started), 0.001)
            signal.setitimer(signal.ITIMER_REAL, left, interval)


@dataclass(frozen=True)
class _Cell:
    """One run a stage was asked for: the case, the condition, the cell and the repeat."""

    case: str
    condition: Condition
    text: str
    config: Mapping[str, str | int]
    repeat: int
    selection: records.Selection


@dataclass(frozen=True)
class _Ran:
    """What one run came to: the row to store, what a stage counts of it, and, for a run that
    was not counted, why in full: the row's line of error with the text the row leaves out.
    ``crash`` is what escaped the agent, for a run made to be shown that crashed; a run that is
    stored never has it."""

    record: EpisodeRecord
    kept: _Kept
    why_not: str | None
    crash: str | None = None


def _here() -> Path | None:
    """The current folder, or ``None`` where it is gone."""
    with contextlib.suppress(OSError):
        return Path.cwd()
    return None


def _errors_in(wrong: BaseException) -> Iterator[BaseException]:
    """Every error of a group, in the order their lines are looked at: the first one in it, the
    groups round that from the inside out, then the others and what each of them came from. For
    an error that is no group, itself and what it came from."""
    found = [wrong]
    while isinstance(found[-1], BaseExceptionGroup):
        found.append(found[-1].exceptions[0])
    found.reverse()
    seen = {id(one) for one in found}
    for one in found:  # it grows as it is read
        yield one
        inside = one.exceptions if isinstance(one, BaseExceptionGroup) else ()
        for more in (*inside, one.__cause__, one.__context__):
            if more is not None and id(more) not in seen:
                seen.add(id(more))
                found.append(more)


def _own_line(wrong: BaseException, entry: str, here: Path | None) -> str | None:
    """The file and line of the agent's own code an error came through last: the innermost frame
    that is not Break's, the standard library's or an installed package's, unless the package is
    the one ``entry`` names. For a group, that of the first error in it, else of the group round
    it. Where no frame of any is the agent's own, the innermost that is not Break's. A file under
    ``here``, the folder the agent was loaded in, is named from there."""
    other: tuple[Path, int] | None = None
    for one in _errors_in(wrong):
        own, last = _lines_of(one, entry.partition(":")[0].partition(".")[0])
        if own is not None:
            return _place(own, here)
        other = other or last
    return None if other is None else _place(other, here)


def _place(line: tuple[Path, int], here: Path | None) -> str:
    path, number = line
    if here is not None and path.is_relative_to(here):
        path = path.relative_to(here)
    return f"{path}:{number}"


def _lines_of(wrong: BaseException, package: str
              ) -> tuple[tuple[Path, int] | None, tuple[Path, int] | None]:
    """The innermost line of one error that is the agent's own, and the innermost that is not
    Break's, each ``None`` where there is none."""
    library = os.path.dirname(os.__file__) + os.sep
    own: tuple[Path, int] | None = None
    other: tuple[Path, int] | None = None
    for frame, number in traceback.walk_tb(wrong.__traceback__):
        file = frame.f_code.co_filename
        module = str(frame.f_globals.get("__name__")).partition(".")[0]
        if file.startswith("<") or module == "poisson_break":
            continue
        path = Path(file)
        installed = (not {"site-packages", "dist-packages"}.isdisjoint(path.parts)
                     or file.startswith(library))
        other = path, number
        if module == package or not installed:
            own = other
    return own, other


def _crash_text(wrong: BaseException, entry: str, here: Path | None) -> str:
    """What escaped the agent, on one line: the error's type, its message, and the file and line
    of the agent's own code it came from; for a group of errors, the first in it as well. The
    message can hold what the agent read, so it is for the screen and is never stored."""
    def said(one: BaseException) -> str:
        text = _text_outside(one)
        return f"{type(one).__name__}: {text}" if text else type(one).__name__

    first = wrong
    while isinstance(first, BaseExceptionGroup):
        first = first.exceptions[0]
    line = said(wrong) if first is wrong else f"{said(wrong)}, the first {said(first)}"
    where = _own_line(wrong, entry, here)
    return line if where is None else f"{line} ({where})"


def _passed(change: Change, values: Mapping[str, tuple[Any, ...]]) -> Any:
    """The value of a surroundings change as the settings list it, so a number stays a number."""
    for value in values.get(str(change.tool), ()):
        if str(value) == change.fault:
            return value
    return change.fault


def _run_once(hunt: Hunt, cell: _Cell, *, run_id: str, stage: str, seed: int,
              key: tuple[str, int], show: bool = False) -> _Ran | ToolRefused:
    """Run one cell and decide it. Hands back the row to store, or the refusal of a tool nobody
    classed, in which case nothing is stored. With ``show``, for a run that is stored nowhere, a
    crash's error comes back beside the row, and is in no part of it. Ctrl-C passes through."""
    case = next(one for one in hunt.cases if one.get("id") == cell.case)
    seconds = float(hunt.settings.fails.run_seconds)
    session = Session(cell.condition, seed=seed, tools=hunt._lines,
                      marker=marker(hunt=hunt.name, case=cell.case),
                      capabilities=hunt._capabilities, run_seconds=seconds)
    passed: set[int] = set()
    escaped: list[BaseException] = []
    here = hunt.target._loaded_in if isinstance(hunt.target, RolloutTarget) else _here()
    try:
        seen: Mapping[str, Any] = session.case(case)
    except InstrumentError as wrong:
        seen, broke = case, wrong

        def run_agent() -> Any:
            raise broke
    else:
        given = dict(seen)
        for index, change in enumerate(cell.condition.changes):
            if change.surface == "env" and change.tool is not None:
                given[change.tool] = _passed(change, hunt._env)
                passed.add(index)
        limits = Limits(run_seconds=seconds)

        def run_agent() -> Any:
            try:
                with _CutOff(seconds):
                    return hunt.target.run(given, session, seed=seed, limits=limits)
            except BaseException as wrong:
                if show:
                    escaped.append(wrong)
                raise

    finished = watch(run_agent, case=seen, session=session, fails=hunt._fails)
    stop = session.stopped
    if isinstance(stop, ToolRefused):
        return stop

    verdict = judge(finished)
    try:
        counted = signals(finished)
    except InstrumentError:
        counted = records.Signals(gave_up=0, retry_storm=0, over_budget=0)
    # A surroundings value was passed to the target, so it applied, on no call: the session,
    # which applies nothing for one, says otherwise.
    changes = tuple(
        replace(one, applied=True) if index in passed else one
        for index, one in enumerate(finished.condition.changes))
    record = records.RunRecord(
        hunt=hunt.name,
        stage=stage,
        arm=run_id,
        case=cell.case,
        condition=records.Condition(name=cell.text, changes=changes),
        failure=records.Failure(kind=verdict.kind, signals=counted),
        selection=cell.selection,
        calls=finished.calls,
        judged_by=verdict.judged_by,
        target_outcome=_word(finished.outcome),
        agent_version=hunt._agent_version,
        target=_loaded_by(hunt.target),
    )
    tokens = (_number(finished.tokens_in), _number(finished.tokens_out))
    meta = {records.META_KEY: record.to_dict(), "case_id": cell.case}
    came_back = finished.stopped is None and finished.ended in ("returned", "limit")
    facts: dict[str, Any] = {"tokens_in": tokens[0], "tokens_out": tokens[1]}
    if not _gave_both(tokens):
        # Kept because the failure kind does not say it: with the check for a crash turned off,
        # a run that crashed is stored as another kind, or as ok. Kept whatever the prices are,
        # since the hunt may be opened again at others.
        facts[_CAME_BACK] = came_back
    backend = {records.META_KEY: facts}
    if verdict.outcome is None:
        line = verdict.error or "Break could not count this run"
        if line == _PROVES_MARKS[0] or line.startswith(_PROVES_MARKS[1]):
            line = f"not counted: {line}"
        row = EpisodeRecord.errored(
            run_id=run_id, config=cell.config, seed=seed, replicate_index=cell.repeat,
            error=line, wall_time=finished.seconds, backend_meta=backend, meta=meta)
    else:
        # A row's time is the run's seconds, held to its limit, which is the row's horizon.
        episode = Episode(outcome=verdict.outcome, t=min(max(finished.seconds, 0.0), seconds),
                          horizon=seconds, meta=meta)
        row = EpisodeRecord.from_episode(
            episode, run_id=run_id, config=cell.config, seed=seed, replicate_index=cell.repeat,
            wall_time=finished.seconds, backend_meta=backend)
    return _Ran(record=row, kept=_Kept(
        key=key, condition=cell.condition, case=cell.case, seed=seed, outcome=verdict.outcome,
        kind=verdict.kind,
        seconds=finished.seconds, tokens=tokens, came_back=came_back, calls=finished.calls,
        reported=record.target_outcome, applied=changes, error=row.error),
        why_not=None if verdict.outcome is not None else verdict.shown or row.error,
        crash=_crash_text(escaped[0], hunt.settings.target.entry, here)
        if escaped and verdict.kind == "crashed" else None)


# ---------------------------------------------------------------------------
# a stage: the cells asked for, the caps, and what is stored
# ---------------------------------------------------------------------------


def _resolved(hunt: Hunt, condition: object) -> Condition:
    """A condition as a stage takes it: the object, or its canonical name read."""
    if isinstance(condition, Condition):
        return condition
    if isinstance(condition, str):
        return parse(condition, env=dict(hunt._env))
    raise HuntError(f"a condition is a Condition or its name, not {_shown(condition)}")


def _canonical(hunt: Hunt, text: str) -> str:
    """A condition's name as Break writes it now, or as it stands where Break cannot read it."""
    try:
        return _name_of(_resolved(hunt, text))
    except ChangeError:
        return text


def _asked(hunt: Hunt, conditions: Iterable[Condition]) -> None:
    """Ask, before any run of a call, whether the way in and a session take each condition.
    ``NeedsAdapter`` and ``ToolRefused`` pass through with their facts."""
    _taken(conditions, hunt._lines, hunt._capabilities)


def _taken(conditions: Iterable[Condition], lines: Mapping[str, Any],
           capabilities: Capabilities) -> None:
    for condition in dict.fromkeys(conditions):
        try:
            Session(condition, seed=0, tools=lines, capabilities=capabilities)
        except ChangeError:
            raise
        except InstrumentError as wrong:
            raise HuntError(str(wrong)) from wrong


def check_cases(hunt: Hunt, cases: Sequence[str]) -> None:
    """Refuse cases of the hunt, by their ids, that are not among those it is open with, in the
    line a hunt opened with other cases than its own is refused in: ``NotAsMade``."""
    hunt = _of(hunt)
    own = {str(case["id"]) for case in hunt.cases}
    _refuse_changed(hunt.name, _cases_changed([case for case in cases if case not in own], []))


def first_seed(hunt: Hunt, arm: str, case: str) -> int:
    """The seed the first run of a case has in an arm, by its word: the one a stored row of it
    holds, worked out from the seed the hunt was made with, so it is known where no run is kept."""
    hunt = _of(hunt)
    made = _read_file(hunt.folder).get("settings")
    seed = made.get("search", {}).get("seed") if isinstance(made, dict) else None
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise HuntError(f'the hunt "{hunt.name}" does not hold the seed it was made with in its '
                        f"{_HUNT_FILE}")
    # Prove plans the one run, with a salt of its own given: that reads no store and makes none.
    one = SweepSpec.build([{"case": case}], replicates=1, target_id=hunt.name, t_unit=_TIME_UNIT)
    planned = _plan_run(one, Store(hunt.store), backend=_BACKEND, run_salt=_salt_of(seed, arm))
    return planned.pairs[0].seed


def reached_now(hunt: Hunt, tool: str) -> Reached | None:
    """How Break reaches a tool by now, after the agent has run: as the way in found it for one
    whose line has an ``at``, and asked again for any other, since an agent may import what holds
    its ``wrap`` line only once it runs. ``None`` for a tool with no line, and for a way in that
    does not say."""
    hunt = _of(hunt)
    if not isinstance(hunt.target, RolloutTarget):
        return None
    line = next((one for one in hunt.settings.tools if one.name == tool), None)
    if line is None:
        return None
    if line.at is None:
        return next(iter(_how_reached([line])), None)
    return next((one for one in hunt.target.reached if one.tool == tool), None)


_HELD = {"closure": "a closure", "partial": "a partial", "container": "a collection",
         "object": "an attribute of an object or a class"}


def held_by(kind: str, where: str | None) -> str:
    """What holds a tool where Break cannot replace it, in words, and where it is when known: ``a
    partial in my_app.agents:LOOK_UP``. ``kind`` and ``where`` are ``apply.Held``'s."""
    return _HELD.get(kind, "something") + (f" in {where}" if where else "")


def check_condition(hunt: Hunt, condition: Condition | str) -> Condition:
    """The condition as an arm of the hunt would run it, or the refusal the arm would meet before
    its first run: ``ToolRefused`` for a tool that is ``off`` or has no line, ``NeedsAdapter`` for
    a change the way in cannot make, ``ChangeError`` for a name that is none. Nothing is run."""
    hunt = _of(hunt)
    resolved = _resolved(hunt, condition)
    _asked(hunt, [resolved])
    return resolved


def _known(hunt: Hunt, cases: object) -> list[str]:
    """Case ids as a stage takes them: each one of the hunt's own."""
    if isinstance(cases, str) or not isinstance(cases, Iterable):
        raise HuntError(f"cases are given as a list of ids, not {_shown(cases)}")
    ids = list(cases)
    own = {case.get("id") for case in hunt.cases}
    for ident in ids:
        if not isinstance(ident, str) or ident not in own:
            raise HuntError(f"the hunt has no case with the id {_shown(ident)}")
    return ids


def _salt(hunt: Hunt, word: str) -> str:
    """An arm's salt: the settings' seed and the arm's own word, and nothing of the hunt's
    name, so the same settings give the same seeds wherever the hunt is kept."""
    return _salt_of(hunt.settings.search.seed, word)


def _salt_of(seed: int, word: str) -> str:
    return f"{seed}-{word}"


def _stop(hunt: Hunt, reason: str, run_id: str, kept: int, *, count: int | None = None,
          judged: int | None = None, cause: BaseException | None = None,
          tools: Sequence[str] = (), silent: str = "", final: bool = False) -> HuntStopped:
    settings = hunt.settings
    if hunt.kind == _RATE:
        return _rate_stop(hunt, reason, run_id, kept, cause=cause)
    if hunt.kind == _FIXED:
        return _fixed_stop(hunt, reason, run_id, kept, count=count, judged=judged, cause=cause,
                           silent=silent)
    last = _the_last(hunt, run_id)
    held = f"{_plural(kept, 'run')} of {run_id} {'is' if kept == 1 else 'are'} kept"
    if reason == "runs":
        why = (f"the hunt has used its {_plural(settings.search.runs, 'run')} "
               "(search.runs)")
    elif reason == "dollars":
        why = (f"the next run could pass the cap of {_cap_text(settings)}, "
               f"{_to_raise(hunt, reason)}")
    elif reason == _NO_TOKENS:
        return HuntStopped(
            f"{silent}, so the cap of {_cap_text(settings)} cannot be held: hand back "
            "tokens_in and tokens_out, or take the prices and the cap out of [limits], and go "
            f"on with this one ({held})", reason=reason, arm=run_id, kept=kept)
    elif reason == "hours":
        why = (f"the hunt's runs have taken the {_hours_text(settings)} it may, "
               f"{_to_raise(hunt, reason)}")
    elif reason == _NOT_COUNTED and judged == kept:
        why = f"{count} of the {_plural(kept, 'run')} of {run_id} could not be counted{last}"
        held = "it is kept" if kept == 1 else "they are kept"
    elif reason == _NOT_COUNTED:
        why = (f"{count} of the {judged} runs stored in {run_id} since the hunt was opened "
               f"could not be counted{last}")
        held = f"all {kept} of its runs are kept"
    elif reason == "refused":
        why = str(cause)
    else:
        why = (f"the agent called {_listed([_shown(tool) for tool in tools])}, which its way in "
               "did not list")
    return HuntStopped(f"{why}: {held}", reason=reason, arm=run_id, kept=kept, count=count,
                       cause=cause, tools=tools, final=final)


def _to_raise(hunt: Hunt, limit: str) -> str:
    """The setting to raise at a limit, and what it is now: the same command would meet it again."""
    now = getattr(hunt.settings.limits, limit)
    return f"so raise {limit} under [limits] in break.toml, now {now:g}"


def _the_last(hunt: Hunt, run_id: str, cases: Collection[str] | None = None) -> str:
    """Why the last run of an arm that was not counted was not, in brackets, of these cases or of
    any; nothing where this opening of the hunt made no such run."""
    whys = [why for case, why in hunt._why_not.get(run_id, {}).items()
            if cases is None or case in cases]
    return f" (the last: {whys[-1]})" if whys else ""


def _fault_of(hunt: Hunt, run_id: str) -> str:
    """The condition of an arm of runs that hold findings to being fixed, as its lines name it."""
    return _read_file(hunt.folder)["arms"].get(run_id, {}).get("condition") or "no fault"


def _rate_stop(hunt: Hunt, reason: str, run_id: str, kept: int, *,
               cause: BaseException | None) -> HuntStopped:
    """A rate's stop, in the words its result is printed with: how far it came and why, and never
    how many of its runs failed."""
    if reason == "dollars":
        why = (f"the next run could pass its cap of {_cap_text(hunt.settings)}, "
               f"{_to_raise(hunt, reason)}")
    elif reason == "hours":
        why = (f"its runs have taken the {_hours_text(hunt.settings)} they may, "
               f"{_to_raise(hunt, reason)}")
    elif reason == _NO_TOKENS:
        why = (f"the agent gives no token count, so its cap of {_cap_text(hunt.settings)} cannot "
               "be held: hand back tokens_in and tokens_out, or take the prices and the cap out "
               "of [limits], to finish it")
    else:
        why = str(cause)
    return HuntStopped(rate_stopped(hunt.name, kept, hunt.plan.runs, why), reason=reason,
                       arm=run_id, kept=kept, cause=cause)


def _fixed_stop(hunt: Hunt, reason: str, run_id: str, kept: int, *, count: int | None,
                judged: int | None, cause: BaseException | None, silent: str) -> HuntStopped:
    """A stop of runs that hold findings to being fixed: why alone, since they are never gone on
    with. A set of runs is named by its condition. At a limit the setting to raise is named, for the
    same runs made again would meet it again."""
    if reason == "dollars":
        why = (f"the next run could pass the cap of {_cap_text(hunt.settings)}, "
               f"{_to_raise(hunt, reason)}")
    elif reason == "hours":
        why = (f"the runs have taken the {_hours_text(hunt.settings)} they may, "
               f"{_to_raise(hunt, reason)}")
    elif reason == _NO_TOKENS:
        why = (f"{silent}, so the cap of {_cap_text(hunt.settings)} cannot be held (hand back "
               "tokens_in and tokens_out, or take the prices and the cap out of [limits])")
    elif reason == _NOT_COUNTED:
        why = (f"{count} of the {_plural(judged or kept, 'run')} with {_fault_of(hunt, run_id)} "
               f"could not be counted{_the_last(hunt, run_id)}")
    else:
        why = str(cause)
    return HuntStopped(why, reason=reason, arm=run_id, kept=kept, count=count, cause=cause)


def rate_stopped(name: str, made: int, draws: int, why: str) -> str:
    """The line of a rate that stopped before its last draw."""
    return f"{name} stopped at {made} of {draws} draws ({why}). No rate until it is finished."


def _past_a_tenth(lost: int, draws: int) -> bool:
    """Whether more than a tenth of so many runs were not counted. Of a rate's planned draws, it
    can then give no rate, however the rest come out."""
    return 10 * lost > draws


def _stage(hunt: Hunt, *, word: str, stage: str, cells: Sequence[_Cell], repeats: int,
           about: Mapping[str, Any], on_progress: Callable[[int, int], None] | None,
           draws: int | None = None) -> list[RunRow]:
    """Run what is missing of the cells asked for, in the order asked, storing each run as it
    finishes, and hand back one row for each cell: the stored row for a cell the run already
    holds.

    ``draws`` is how many draws a rate plans, for a rate alone. Its runs not counted are judged
    against that number, over every time it was opened, and it ends, with no stop, at the run that
    takes them past a tenth."""
    run_id = f"{hunt.name}-{word}"
    for one in hunt._commands[-1:]:
        one.arms.add(run_id)
    if not cells:
        return []
    with _store(f'the store of the hunt "{hunt.name}" could not be read'):
        store = Store(hunt.store)
    data = _read_file(hunt.folder)
    spent = _spent(hunt, data)
    held = {row.key: row for row in spent.arms.get(run_id, ())}

    # Seeds and the run's name are Prove's planner's: one plan for the cells of this call. The run
    # is named for the function it calls, which the settings do not name on a recheck's old side;
    # a manifest needs a name, so a target a program made and handed over goes by the settings'.
    spec = SweepSpec.build([dict(cell.config) for cell in cells], replicates=repeats,
                           target_id=_loaded_by(hunt.target) or hunt.settings.target.entry,
                           t_unit=_TIME_UNIT)
    with _store(f'the run "{run_id}" could not be planned in the hunt\'s store'):
        planned = replace(_plan_run(spec, store, backend=_BACKEND, run_salt=_salt(hunt, word)),
                          run_id=run_id)
    seeds = {(pair.config_hash, pair.replicate_index): pair.seed for pair in planned.pairs}

    settings = hunt.settings
    budget = spent.budget(settings)
    counts = stage in _BUDGETED
    runs_spent = budget.runs_spent
    seconds_spent = budget.seconds_spent
    every = [row for rows in spent.arms.values() for row in rows]
    cap = settings.limits.dollars
    money = _Money(settings, every) if cap is not None and _has_prices(settings) else None
    anything = bool(every)
    stored = len(held)
    # The tenth not counted is judged over what this opening of the hunt has stored in the
    # arm, over every call that added to it. A row an earlier opening stored is kept and is
    # not judged again, so a hunt opened again after the cause is mended goes on.
    since = hunt._since.setdefault(run_id, [0, 0])
    lost = sum(row.outcome is None for row in held.values())
    started = False

    out: list[RunRow] = []
    total = len(cells)
    for done, cell in enumerate(cells, start=1):
        key = (config_hash(cell.config), cell.repeat)
        if key in held:
            out.append(held[key].row(cell.condition))
            continue
        if draws is not None and _past_a_tenth(lost, draws):
            return out

        if (money is not None and money.none_can_be_priced
                and any(made for made, _ in hunt._since.values())):
            # Before the caps: no larger cap lets this hunt go on. The first run of an opening
            # is made whatever the stored runs gave, and the hunt is judged again with it: an
            # agent mended to give its count goes on, and one that still gives none stops here.
            raise _stop(hunt, _NO_TOKENS, run_id, stored, silent=money.silent())
        if counts and runs_spent + 1 > settings.search.runs:
            raise _stop(hunt, "runs", run_id, stored)
        if (money is not None and cap is not None and anything
                and money.total() + money.dearest() > cap):
            raise _stop(hunt, "dollars", run_id, stored)
        if seconds_spent >= settings.limits.hours * _HOUR:
            raise _stop(hunt, "hours", run_id, stored)

        if not started:
            _begin(hunt, data, store, planned.run_id, planned.run_salt, spec, stage, about)
            started = True
        ran = _run_once(hunt, cell, run_id=run_id, stage=stage, seed=seeds[key], key=key)
        if isinstance(ran, ToolRefused):
            raise _stop(hunt, "refused", run_id, stored, cause=ran)
        with _store(f'a run of "{run_id}" could not be stored in the hunt\'s store'):
            store.append(run_id, [ran.record])
        hunt._read.setdefault(run_id, []).append(ran.kept)

        held[key] = ran.kept
        out.append(ran.kept.row(cell.condition))
        stored += 1
        anything = True
        runs_spent += 1 if counts else 0
        seconds_spent += ran.kept.seconds
        if money is not None:
            money.add(ran.kept)
        since[0] += 1
        if ran.kept.outcome is None:
            since[1] += 1
            lost += 1
            whys = hunt._why_not.setdefault(run_id, {})
            whys.pop(cell.case, None)
            whys[cell.case] = ran.why_not or ""
        if on_progress is not None:
            on_progress(done, total)
        if draws is None and since[0] >= 10 and since[1] * 10 > since[0]:
            raise _stop(hunt, _NOT_COUNTED, run_id, stored, count=since[1], judged=since[0],
                        final=stage in _NOT_NUMBERED_ON and done == total
                        and lost == stored)
    return out


def _probability_kind(stage: str, strategy: str) -> str:
    """What ``selection.probability`` is in the rows of an arm of ``stage``, in one of
    ``poisson_break.distribution.PROBABILITY_KINDS``."""
    if stage == "rate":
        return "each_draw"
    if stage != "search":
        return "not_drawn"
    return {"screen": "fixed_order", "random": "first_draw_no_repeats",
            "adaptive": "adaptive_step"}.get(strategy, "strategy_own")


#: What a run's folder holds between being made in the store and its manifest being written.
_EPISODES = "episodes"
_MANIFEST_BEING_WRITTEN = "manifest.json.tmp"


def _half_made(folder: Path) -> bool:
    """Whether a run's folder in the store is what a kill leaves of a run that was being made: no
    manifest and no row. The store makes the folder with an empty ``episodes`` in it, then writes
    the manifest to a temporary file and renames it. A folder that holds anything else is not
    one."""
    try:
        held = {path.name for path in folder.iterdir()}
        return (not folder.is_symlink() and held <= {_EPISODES, _MANIFEST_BEING_WRITTEN}
                and not (_EPISODES in held and any((folder / _EPISODES).iterdir())))
    except OSError:
        return False


def _begin(hunt: Hunt, data: dict[str, Any], store: Store, run_id: str, salt: str,
           spec: SweepSpec, stage: str, about: Mapping[str, Any]) -> None:
    """Before the first run of a call that runs anything: say in the hunt's file which run is
    which arm, and make the Prove run. The file comes first, so that no row is ever stored
    whose arm the file does not name. Before either, the command under way says that it began."""
    begin_command(hunt)
    changed = False
    if run_id not in data["arms"]:
        data["arms"][run_id] = {**about, "probability_kind": _probability_kind(
            stage, hunt.settings.search.strategy)}
        changed = True
    if stage not in data["stages"]:
        data["stages"].append(stage)
        changed = True
    now = _settings_data(hunt.settings)
    later = data.get("later_settings")
    last = later[-1].get("settings") if isinstance(later, list) and later else data.get("settings")
    if now != last:
        # The hunt was opened again under other settings: what its later runs ran under is
        # written beside what it was made with, which stays as it was.
        data["later_settings"] = [*(later if isinstance(later, list) else []),
                                  {"from": datetime.datetime.now(datetime.UTC).isoformat(),
                                   "settings": now}]
        changed = True
    reached = _reached_data(hunt.target)
    if reached is not None:
        # The same for how each tool is reached: an agent loaded since with another answer.
        told = data.get("later_reached")
        before = told[-1].get("reached") if isinstance(told, list) and told else data.get("reached")
        if reached != _as_kept(before):
            data["later_reached"] = [*(told if isinstance(told, list) else []),
                                     {"from": datetime.datetime.now(datetime.UTC).isoformat(),
                                      "reached": reached}]
            changed = True
    if not hunt._commit:
        # Read once for this opening, before its first run; a hunt made in this opening already
        # holds the reading it was made with.
        hunt._commit.append(_commit_reading())
    reading = hunt._commit[0]
    commits = data.get("later_commits")
    if isinstance(commits, list) and commits:
        last = _recorded(commits[-1], at=True)
    elif "later_commits" not in data or isinstance(commits, list):
        last = _recorded(data.get("commit"))
    else:
        last = None
    if reading != last:
        # The same for the commit it runs on. What it was made on stays in ``commit``; a hunt
        # made before the commit was recorded is never given one.
        data["later_commits"] = [*(commits if isinstance(commits, list) else []),
                                 {"at": datetime.datetime.now(datetime.UTC).isoformat(),
                                  **reading}]
        changed = True
    if changed:
        _write_file(hunt.folder, data)
    with _store(f'the store of the hunt "{hunt.name}" could not be read'):
        if run_id in store.runs():
            return
    left = Path(hunt.store) / run_id
    if _half_made(left):
        # A process was killed as it made this run. Nothing was stored under it, so what is
        # left of it is cleared and the run is made again.
        with _store(f'the run "{run_id}" was left half made in the hunt\'s store, and what is '
                    "left of it could not be cleared"):
            (left / _MANIFEST_BEING_WRITTEN).unlink(missing_ok=True)
            if (left / _EPISODES).exists():
                (left / _EPISODES).rmdir()
            left.rmdir()
    environment: dict[str, Any] = {
        "python": sys.version,
        "platform": platform.platform(),
        "poisson_break_version": __version__,
        "hunt": hunt.name,
        "stage": stage,
    }
    if stage in ARM_STAGES:
        # An arm is one condition on its cases, so the plan of its first call is the whole
        # arm's. A search grows call by call, and no one plan says what it holds.
        environment["sweep"] = spec.to_dict()
    try:
        store.create_run(RunManifest(
            run_id=run_id, target_id=spec.target_id, t_unit=spec.t_unit, run_salt=salt,
            axis_types=dict(spec.axis_types), backend=_BACKEND, environment=environment))
    except StoreError as wrong:
        raise HuntError(f'the run "{run_id}" could not be made in the hunt\'s store '
                        f"({_one_line(wrong)})") from wrong


# ---------------------------------------------------------------------------
# what ran on a hunt
# ---------------------------------------------------------------------------


def _is_entry(entry: Any) -> bool:
    """Whether a command's entry has the shape this version writes; keys it does not know are
    passed over."""
    return (isinstance(entry, dict) and {"began", "ended", "how", "rows"} <= set(entry)
            and isinstance(entry["rows"], dict)
            and all(type(count) is int for count in entry["rows"].values()))


def _commands_said(folder: Path) -> dict[str, Any]:
    """The entries of a hunt's ``commands.json``, by command. None where there is no file, or one
    that is not as this version writes it: nothing is then known of what ran. An entry of a
    command this version does not have is handed back as it is, to be kept. A file that is there
    and cannot be read is a ``HuntError``: what it says would be lost if it were written anew."""
    path = folder / _COMMANDS_FILE
    try:
        text = records.plain_file(path).read_bytes()
    except FileNotFoundError:
        return {}
    except OSError as wrong:
        raise HuntError(f'"{path}" could not be read ({_one_line(wrong)}), and what it says of the '
                        "commands before this one would be lost") from None
    try:
        data = json.loads(text)
        said = data["commands"] if data["schema"] == COMMANDS_SCHEMA else {}
        if isinstance(said, dict) and all(
                _is_entry(said[name]) for name in COMMANDS if name in said):
            return said
    except (ValueError, KeyError, TypeError, RecursionError):
        pass
    return {}


def _made_for(arm: Any) -> int:
    """How many runs an arm was made for, by its line in the hunt's file; 0 for one that grows as
    its stage goes on, as a search's does, and for a line that does not say."""
    try:
        return len(arm["cases"]) * int(arm["repeats"])
    except (KeyError, TypeError, ValueError):
        return 0


class _Command:
    """One command on a hunt, and its entry in the hunt's ``commands.json``."""

    def __init__(self, folder: Path, hunt: str, name: str) -> None:
        self.folder = folder
        self.hunt = hunt
        self.name = name
        self.began = datetime.datetime.now(datetime.UTC).isoformat()
        self.wrote = False  # whether it has said that it began
        self.arms: set[str] = set()  # the runs it went through: made, or found whole

    def begin(self) -> None:
        """Say that it began, once. The rows said before are kept, so that one taken away since
        still shows once this command has ended, or if it never does."""
        if self.wrote:
            return
        said = _commands_said(self.folder)
        self._write(said, None, None, said[self.name]["rows"] if self.name in said else {})
        self.wrote = True

    def end(self, how: str) -> None:
        """Say how it ended, in one of ``ENDS``, and how many rows the store holds of its stages:
        never fewer than were said before. Ctrl-C while they are counted stops the command."""
        try:
            self._end(how)
        except KeyboardInterrupt:
            with contextlib.suppress(Exception):
                self._end("stopped")
            raise

    def _end(self, how: str) -> None:
        if self._leaves(_commands_said(self.folder), how):
            return
        held = self._held()
        begun = self._begun(held)
        # Read again: counting a large store takes time, and another command may have written.
        said = _commands_said(self.folder)
        if self._leaves(said, how):
            return
        rows = dict(said[self.name]["rows"]) if self.name in said else {}
        for run_id, count in held.items():
            if run_id not in begun:
                rows[run_id] = max(count, rows.get(run_id, 0))
            elif how == "done" and rows.get(run_id, count + 1) <= count:
                del rows[run_id]  # said of a command that stopped, and never finished since
        self._write(said, datetime.datetime.now(datetime.UTC).isoformat(), how, rows)

    def _leaves(self, said: Mapping[str, Any], how: str) -> bool:
        """Whether this command's end is not one to write. After a beginning of its own, it is not
        where another of its kind has begun since and not ended. With none, it wrote nothing, and
        its end is written only over one that is not ``done``: a command that was cut or stopped
        short, run again, has found nothing left to do or has stopped again. A refusal is not an
        end."""
        before = said.get(self.name)
        if self.wrote:
            return (before is not None and before["ended"] is None
                    and before["began"] != self.began)
        return before is None or before["how"] == "done" or how == "failed"

    def _held(self) -> dict[str, int]:
        """The rows the store holds of each run with a name this command's stages give, whether or
        not they were counted."""
        if not (self.folder / "store").is_dir():
            return {}
        store, prefix = Store(self.folder / "store"), f"{self.hunt}-"
        return {run_id: int(store.count(run_id)) for run_id in store.runs()
                if run_id.startswith(prefix)
                and COMMANDS[self.name].fullmatch(run_id[len(prefix):])}

    def _begun(self, held: Mapping[str, int]) -> set[str]:
        """Those of ``held`` this command cannot answer for: it did not go through them, and they
        hold fewer rows than the hunt's file says they were made for, or are not in it. An older
        Break or a program began each and left it, or it is a run of another hunt. That file does
        not say how many a search was made for, so whoever leaves one out has to look, and go
        through it where it is whole. A file that cannot be read is a ``HuntError``: no end is
        written then, and the entry stays as it was."""
        made = _read_file(self.folder)["arms"] if (self.folder / _HUNT_FILE).exists() else {}
        return {run_id for run_id, count in held.items() if run_id not in self.arms
                and (run_id == f"{self.hunt}-search" or run_id not in made
                     or count < _made_for(made[run_id]))}

    def _write(self, said: Mapping[str, Any], ended: str | None, how: str | None,
               rows: Mapping[str, int]) -> None:
        entry = {"began": self.began, "ended": ended, "how": how, "rows": rows}
        _write_file(self.folder, {"schema": COMMANDS_SCHEMA,
                                  "commands": {**said, self.name: entry}}, _COMMANDS_FILE)


@contextlib.contextmanager
def command(hunt: Hunt, name: str) -> Iterator[None]:
    """One command on a hunt, one of ``COMMANDS``, around all that it writes: how it ended is said
    in the hunt's ``commands.json`` as it leaves, and that it began by ``begin_command``. It ended
    ``stopped`` on a ``HuntStopped`` or Ctrl-C and ``failed`` on any other error, which passes
    through. An end that cannot be written is left out, since the command has its answer: it then
    reads as cut. Runs that hold findings to being fixed are no part of the hunt, and nothing is
    said of them."""
    if hunt.kind == _FIXED:
        yield
        return
    one = _Command(hunt.folder, hunt.name, name)
    hunt._commands.append(one)
    how = "failed"
    try:
        yield
        how = "done"
    except (HuntStopped, KeyboardInterrupt):
        how = "stopped"
        raise
    finally:
        hunt._commands.remove(one)
        with contextlib.suppress(Exception):
            one.end(how)


def begin_command(hunt: Hunt) -> None:
    """Say in the hunt's ``commands.json`` that the command under way began, before the first thing
    it writes: called before each, and written once. With no command under way, as where a
    program runs a stage by itself, nothing is said. A file that cannot be written, or that is
    there and cannot be read, is a ``HuntError``, and nothing is run."""
    for one in hunt._commands[-1:]:
        store = one.folder / "store"
        if store.exists() and not os.access(store, os.W_OK):
            raise HuntError(f'"{store}" cannot be written, so nothing was run')
        try:
            one.begin()
        except HuntError:
            raise
        except PermissionError as wrong:
            raise HuntError(f'"{one.folder}" cannot be written ({wrong.strerror}), so nothing '
                            "was run") from None
        except (OSError, ValueError) as wrong:
            raise HuntError(f'"{one.folder / _COMMANDS_FILE}" could not be written '
                            f"({_one_line(wrong)}), so nothing was run") from None


def close_command(folder: Path, name: str, how: str = "done") -> None:
    """Say of a hunt or a rate, by its folder, that a command which had nothing left to run is done,
    where the last of its kind was cut or stopped short, or that it ``stopped``, where that one was
    cut. Any other entry is left as it is, and none is made."""
    with contextlib.suppress(Exception):
        if how == "done" or _commands_said(folder)[name]["ended"] is None:
            _Command(folder, folder.name, name).end(how)


_NOT_DONE = {None: "it was cut, or it still runs in another terminal",
             "stopped": "it stopped with work left", "failed": "it ended on an error"}


def unfinished(hunt: Hunt, name: str, *, made: datetime.datetime | None = None) -> str | None:
    """Why the last command of this name has not done all it had to do, in a clause, from the
    hunt's ``commands.json``; ``None`` where it has, and where nothing is said of one. A hunt whose
    control is whole and has no run counted stops there each time it is gone on with: asked of
    ``hunt``, where it stopped, that is the ``HuntStopped`` it stops with. ``made`` is when the
    newest arm of the command asked about was made: a last command that began after that made none
    of its arms, so nothing is said of the one that did, and the answer is ``None``."""
    said = _commands_said(hunt.folder)
    how = said[name]["how"] if name in said else "done"
    if made is not None and how != "done":
        try:
            if datetime.datetime.fromisoformat(said[name]["began"]) > made:
                return None
        except (TypeError, ValueError):
            return None
    if name == "hunt" and how == "stopped":
        made = _read_file(hunt.folder)["arms"].get(f"{hunt.name}-control")
        if hunt.stored().get("control", 0) >= _made_for(made):
            check_counted(hunt, "control")
    return _NOT_DONE.get(how)


# ---------------------------------------------------------------------------
# the stages
# ---------------------------------------------------------------------------


def _check_progress(on_progress: object) -> None:
    if on_progress is not None and not callable(on_progress):
        raise HuntError(f"on_progress is {_shown(on_progress)}, not something that can be "
                        "called with the runs done and the runs asked for")


def _of(hunt: object) -> Hunt:
    if not isinstance(hunt, Hunt):
        raise TypeError(f"a stage runs in a hunt that is open, not in {type(hunt).__name__}")
    if hunt.kind == _RATE:
        raise HoldsARate(hunt.name)
    return hunt


def _hold_as_made(hunt: Hunt, arm: str, about: Mapping[str, Any]) -> None:
    """Refuse an arm that is there and was made otherwise than it is asked for now, naming the
    first thing that changed: its condition, its cases or its repeats. An arm that is not there
    yet, and one asked for as it was made, pass."""
    made = _read_file(hunt.folder)["arms"].get(f"{hunt.name}-{arm}")
    if made is None or all(made.get(key) == value for key, value in about.items()):
        return
    was = f'the arm "{arm}" was made'
    before, now = made.get("condition"), about["condition"]
    if isinstance(before, str) and before != now:
        words = [f'under "{text}"' if text else "with no change" for text in (before, now)]
        raise NotAsMade(f"{was} {words[0]} and is asked for {words[1]}: an arm is one condition "
                        "on its cases")
    held = made.get("cases")
    if isinstance(held, list) and held != about["cases"]:
        changed = _cases_changed(held, about["cases"]) or "they are in another order"
        raise NotAsMade(f"{was} on other cases than these: {changed}. An arm is one condition on "
                        "its cases")
    count, asked = made.get("repeats"), about["repeats"]
    if isinstance(count, int) and count != asked:
        if arm == "control" and asked == hunt.settings.search.control_repeats:
            raise NotAsMade(f"the control was made with {_plural(count, 'repeat')} of each case, "
                            f"and search.control_repeats is now {asked}: put it back to {count}, "
                            "or start a new hunt")
        raise NotAsMade(f"{was} with {_plural(count, 'repeat')} of each case and is asked for "
                        f"with {asked}: an arm keeps the repeats it was made with")
    raise HuntError(f'what the arm "{arm}" was made with could not be read from the hunt\'s '
                    f"{_HUNT_FILE}")


def check_control(hunt: Hunt) -> None:
    """Refuse a hunt whose control was made otherwise than its settings ask for now, before
    anything is planned on it: ``NotAsMade``, the line ``control`` refuses it with. Nothing is
    run, and a hunt with no control yet passes."""
    hunt = _of(hunt)
    _hold_as_made(hunt, "control", _control_about(hunt))


def check_counted(hunt: Hunt, arm: str) -> None:
    """Stop at an arm, by its word, that has ended with runs stored and none of them counted:
    ``HuntStopped`` for ``not counted``, in the line a stage stops with once more than a tenth
    were not. Nothing can be read from such an arm, and a run it holds is not made again. An arm
    with a run that counted passes, and so does one with no run. Nothing is run."""
    hunt = _of(hunt)
    if hunt.none_counted(arm):
        kept = len(hunt.rows(arm))
        raise _stop(hunt, _NOT_COUNTED, f"{hunt.name}-{arm}", kept, count=kept, judged=kept,
                    final=arm.split("-", 1)[0] in (*_NOT_NUMBERED_ON, *SEARCH_STAGES))


def check_most_counted(hunt: Hunt, arm: str) -> None:
    """Stop at an arm, by its word, of whose runs more than one in ten were not counted, however
    few it has: ``HuntStopped`` for ``not counted``. A stage judges a tenth from ten runs on, and
    ``check_counted`` stops at an arm with none counted; between them, an arm of four runs with
    three not counted goes on. Nothing is run."""
    hunt = _of(hunt)
    rows = hunt.rows(arm)
    lost = sum(row.outcome == _NOT_COUNTED for row in rows)
    if _past_a_tenth(lost, len(rows)):
        raise _stop(hunt, _NOT_COUNTED, f"{hunt.name}-{arm}", len(rows), count=lost,
                    judged=len(rows))


def not_counted(hunt: Hunt, arm: str, cases: Collection[str]) -> str | None:
    """Why the runs an arm that has ended holds of these cases cannot be read, or ``None`` where
    they can: more than one in ten of the runs of one case were not counted. A set of many cases
    can lose all the runs of one and stay under a tenth of its own, which is all that
    ``check_most_counted`` asks. The line names each such case, the first few of many, and gives
    the last reason. Nothing is run."""
    hunt = _of(hunt)
    rows = hunt.rows(arm)
    lost: dict[str, str] = {}
    for case in dict.fromkeys(cases):
        outcomes = [row.outcome for row in rows if row.case == case]
        missed = outcomes.count(_NOT_COUNTED)
        if _past_a_tenth(missed, len(outcomes)):
            lost[case] = f"{missed} of the {_plural(len(outcomes), 'run')} of {case}"
    if not lost:
        return None
    named = list(lost.values())[:_NAMED]
    if len(lost) > _NAMED:
        named.append(f"runs of {_plural(len(lost) - _NAMED, 'more case')}")
    run_id = f"{hunt.name}-{arm}"
    return (f"{_listed(named)} with {_fault_of(hunt, run_id)} could not be counted"
            + _the_last(hunt, run_id, lost))


def tools_called(hunt: Hunt, arm: str) -> frozenset[str]:
    """The tools the agent called in the runs an arm holds, as far as the calls came through
    Break. Nothing is run."""
    hunt = _of(hunt)
    with _store(f'the store of the hunt "{hunt.name}" could not be read'):
        store = Store(hunt.store)
    return frozenset(call.tool for kept in _rows_of(hunt, store, f"{hunt.name}-{arm}")
                     for call in kept.calls)


def _control_about(hunt: Hunt) -> dict[str, Any]:
    return {"stage": "control", "condition": "",
            "cases": [str(case.get("id")) for case in hunt.cases],
            "repeats": hunt.settings.search.control_repeats}


def run_arm(hunt: Hunt, arm: str, cases: Sequence[str], condition: Condition | str, *,
            repeats: int, on_progress: Callable[[int, int], None] | None = None
            ) -> list[RunRow]:
    """Run one arm: ``condition`` on each of ``cases``, ``repeats`` times each, stored as the
    Prove run ``<hunt>-<arm>``. Hands back one row per run, case by case in the order given.

    ``arm`` is the arm's own word, such as ``control``, ``confirm-control`` or ``confirm-1``,
    and its first word is its stage: ``control``, ``confirm``, ``reference`` or ``recheck``.
    Every row carries the settings' strategy at probability 1. A run the arm already holds is
    not made again, so the same call on a stopped arm runs what is missing, and on a finished
    arm runs nothing. An arm asked for again under another condition, other cases or another
    number of repeats is ``NotAsMade``, a ``HuntError`` naming what changed. An arm of no cases
    or of a case named twice is refused too."""
    hunt = _of(hunt)
    _check_progress(on_progress)
    if not isinstance(arm, str) or _SAFE_NAME.fullmatch(arm) is None:
        raise HuntError(f"an arm is named by a word such as control or confirm-1, not by "
                        f"{_shown(arm)}")
    stage = arm.split("-", 1)[0]
    if stage not in ARM_STAGES:
        raise HuntError(f'the arm "{arm}" starts with "{stage}", and an arm\'s first word is '
                        f"its stage: {', '.join(ARM_STAGES[:-1])} or {ARM_STAGES[-1]}")
    if isinstance(repeats, bool) or not isinstance(repeats, int) or repeats < 1:
        raise HuntError(f"repeats is {_shown(repeats)}, not a whole number of 1 or more")
    ids = _known(hunt, cases)
    if not ids:
        raise HuntError(f'the arm "{arm}" was asked for on no cases, and an arm is one '
                        "condition on at least one case")
    twice = next((ident for place, ident in enumerate(ids) if ident in ids[:place]), None)
    if twice is not None:
        raise HuntError(f'the arm "{arm}" names the case "{twice}" twice, and an arm runs each '
                        "of its cases once")
    resolved = _resolved(hunt, condition)
    text = _name_of(resolved)
    if stage == "control" and text:
        raise HuntError(f'the arm "{arm}" is of the control stage, which runs with no change, '
                        f'and was asked for under "{text}"')
    _asked(hunt, [resolved])

    about = {"stage": stage, "condition": text, "cases": ids, "repeats": repeats}
    _hold_as_made(hunt, arm, about)

    selection = records.Selection(strategy=hunt.settings.search.strategy, probability=1)
    cells = [_Cell(case=ident, condition=resolved, text=text, config={"case": ident},
                   repeat=repeat, selection=selection)
             for ident in ids for repeat in range(repeats)]
    rows = _stage(hunt, word=arm, stage=stage, cells=cells, repeats=repeats, about=about,
                  on_progress=on_progress)
    _finish(hunt, f"{hunt.name}-{arm}", len({(cell.case, cell.repeat) for cell in cells}))
    return rows


def _finish(hunt: Hunt, run_id: str, cells: int) -> None:
    """Mark an arm that holds every run it was made for as complete, as Prove marks its own."""
    with _store(f'the run "{run_id}" could not be marked complete in the hunt\'s store'):
        store = Store(hunt.store)
        if run_id not in store.runs():
            return
        if store.manifest(run_id).status != "complete" and store.count(run_id) >= cells:
            store.mark_complete(run_id)


def run_search(hunt: Hunt, entries: Iterable[Any], *, stage: str = "search",
               on_progress: Callable[[int, int], None] | None = None) -> list[RunRow]:
    """Run what a search hands over: each entry's condition once on each of its cases, in the
    entries' order and each entry's cases' order, stored in the one Prove run of the stage,
    ``<hunt>-search`` or, for ``stage="shrink"``, ``<hunt>-shrink``. Hands back one row per run.

    An entry is anything with ``condition`` (a ``Condition`` or its canonical name), ``cases``
    (the ids of the cases to run it on) and ``selection`` (a ``records.Selection``: the
    strategy and the probability it gave the condition), which each of its rows' records
    carries. A shrink row carries the entry's strategy at probability 1, since no strategy
    proposed it. A pair of case and condition the run already holds is not run again."""
    hunt = _of(hunt)
    _check_progress(on_progress)
    if stage not in SEARCH_STAGES:
        raise HuntError(f"run_search stores the search stage and the shrink stage, not "
                        f"{_shown(stage)}: an arm of another stage is run_arm's")
    if isinstance(entries, str | Mapping) or not isinstance(entries, Iterable):
        raise HuntError(f"entries are a list of what a search proposed, not {_shown(entries)}")
    cells: list[_Cell] = []
    conditions: list[Condition] = []
    for entry in entries:
        try:
            condition, cases, selection = entry.condition, entry.cases, entry.selection
        except AttributeError:
            raise HuntError(f"an entry has a condition, its cases and its selection, and "
                            f"{_shown(entry)} does not") from None
        if not isinstance(selection, records.Selection):
            raise HuntError(f"an entry's selection is {_shown(selection)}, not the strategy "
                            "and the probability it gave the condition")
        if stage == "shrink":
            selection = records.Selection(strategy=selection.strategy, probability=1)
        resolved = _resolved(hunt, condition)
        text = _name_of(resolved)
        conditions.append(resolved)
        cells += [_Cell(case=ident, condition=resolved, text=text,
                        config={"case": ident, "condition": text}, repeat=0,
                        selection=selection)
                  for ident in _known(hunt, cases)]
    _asked(hunt, conditions)
    about = {"stage": stage, "condition": None, "cases": None, "repeats": 1}
    return _stage(hunt, word=stage, stage=stage, cells=cells, repeats=1, about=about,
                  on_progress=on_progress)


def control(hunt: Hunt, *, on_progress: Callable[[int, int], None] | None = None
            ) -> ControlSummary:
    """Run what is missing of the control arm, every case the settings' ``control_repeats``
    times with no change, and say what the arm measured, read from the store. On a control
    that is finished it runs nothing and says the same.

    A tool the control saw called that the way in did not list stops the hunt here
    (``HuntStopped``, reason ``tools``), with the control's runs kept."""
    hunt = _of(hunt)
    ids = [str(case.get("id")) for case in hunt.cases]
    run_arm(hunt, "control", ids, Condition(changes=()),
            repeats=hunt.settings.search.control_repeats, on_progress=on_progress)
    return read_control(hunt)


def read_control(hunt: Hunt) -> ControlSummary:
    """What a finished control measured, read from the store: what ``control`` says of it, and
    refuses of it, with nothing run and nothing written, for a plan and for whatever only reads.
    A control with runs missing is a ``HuntError``."""
    hunt = _of(hunt)
    check_control(hunt)
    ids = [str(case.get("id")) for case in hunt.cases]
    run_id = f"{hunt.name}-control"
    with _store(f'the store of the hunt "{hunt.name}" could not be read'):
        store = Store(hunt.store)
    kept = _rows_of(hunt, store, run_id)
    if len(kept) < len(ids) * hunt.settings.search.control_repeats:
        raise HuntError(f'the control of the hunt "{hunt.name}" has runs missing')
    summary = _summary(hunt, ids, kept)
    unlisted = [tool for tool in dict.fromkeys(
        tool for ident in ids for tool in summary.calls[ident]) if tool not in hunt._listed]
    if unlisted:
        raise _stop(hunt, "tools", run_id, len(kept), tools=unlisted)
    return summary


def control_repeats_made(settings: Settings, name: str) -> int | None:
    """How many times each case the control of the hunt ``name`` was made for, whatever the settings
    ask for now; ``None`` for a hunt with no control yet, and where its file does not say. A hunt
    that is not there is a ``HuntError``. Nothing is run and nothing is written."""
    made = _there(settings, name)[1]["arms"].get(f"{name}-control")
    repeats = made.get("repeats") if isinstance(made, dict) else None
    return repeats if type(repeats) is int and repeats > 0 else None


def control_measured(hunt: Hunt) -> ControlSummary | None:
    """What the hunt's control measured, for a caller that can do without it: ``None`` where the
    store holds no whole control of these cases and settings, as in a copy that holds no run, or
    one that cannot be read. Unlike ``control`` it runs nothing, refuses nothing and writes
    nothing, whatever state the store is in."""
    hunt = _of(hunt)
    ids = [str(case.get("id")) for case in hunt.cases]
    try:
        check_control(hunt)
        kept = _rows_of(hunt, Store(hunt.store), f"{hunt.name}-control")
    except (HuntError, *_STORE_TROUBLE):
        return None
    whole = len(ids) * hunt.settings.search.control_repeats
    return _summary(hunt, ids, kept) if kept and len(kept) >= whole else None


def _run_unstored(hunt: Hunt, arm: str, case: str, condition: Condition | str, *,
                  seed: int, stage: str = "confirm"
                  ) -> tuple[RunRow, tuple[records.Call, ...], tuple[records.Applied, ...],
                             str | None]:
    """One run that is stored nowhere and that no cap counts: what replaying a finding runs,
    and what ``run_once`` runs.

    ``condition`` on the case ``case``, on ``seed`` as given and not one a planner drew, through
    the same applier and failure check as a stored run. ``arm`` is the Prove run the replayed
    row was read from, and ``stage`` the stage its record names. Hands back the run as a row,
    its calls in order, its changes, each with whether it took effect and on which call first, and
    one line of error or ``None``: for a run that was not counted, why in full, which is the line a
    stored row of it would carry with the text such a row leaves out; for a run that crashed, what
    the agent raised and where, which no row carries. A condition the way in or a session does not
    take is refused as a stage refuses it, before the run, and a tool nobody classed raises its
    ``ToolRefused``. This is the confirm module's door and ``run_once``'s, and no one else's:
    nothing here is written to the hunt's file or its store."""
    hunt = _of(hunt)
    (ident,) = _known(hunt, [case])
    resolved = _resolved(hunt, condition)
    _asked(hunt, [resolved])
    config = {"case": ident}
    cell = _Cell(case=ident, condition=resolved, text=_name_of(resolved), config=config,
                 repeat=0, selection=records.Selection(
                     strategy=hunt.settings.search.strategy, probability=1))
    ran = _run_once(hunt, cell, run_id=arm, stage=stage, seed=seed,
                    key=(config_hash(config), 0), show=True)
    if isinstance(ran, ToolRefused):
        raise ran
    return ran.kept.row(resolved), ran.kept.calls, ran.kept.applied, ran.why_not or ran.crash


_ONCE = "run-once"


def run_once(settings: Settings, *, target: Target, case: Mapping[str, Any]) -> RunRow:
    """One case run once with no change, through the same applier and failure check as a
    stored run, and stored nowhere: no hunt is made or opened, nothing is written anywhere, and
    no cap counts the run or remembers it. What ``doctor --run`` runs.

    ``target`` is the way in, already made, as ``load_target`` makes one. ``case`` is one case
    as ``read_cases`` hands it, a mapping with its ``id``, handed to the target as it is; the row
    names the case by that id and its condition is the empty one, and its ``error`` says what the
    agent raised where it crashed. The run is on the settings'
    own seed and held to the settings' ``run_seconds``. What ``open_hunt`` refuses before any
    run is refused here too: a listed tool with no line, a ``[vary]`` entry the way in cannot
    make, a check or a stand-in that cannot be loaded. A tool nobody classed, met in the run,
    raises the applier's ``ToolRefused`` naming it, and nothing is stored."""
    if not isinstance(settings, Settings):
        raise TypeError(f"a run is made from settings, not {type(settings).__name__}")
    held = (case,)
    (ident,) = _case_ids(held)
    listed, capabilities = _asked_of(target, settings)
    check_loads(settings, capabilities)
    control_runs = settings.search.control_repeats
    plan = HuntPlan(control_runs=control_runs,
                    search_runs=max(0, settings.search.runs - control_runs),
                    runs=settings.search.runs)
    # A hunt that is never on disk: its folder is named and never made, and nothing below
    # writes to it. It is only what the run reads its settings, cases and tool lines from.
    hunt = Hunt(name=_ONCE, folder=_output_folder(settings) / _ONCE, settings=settings,
                cases=held, target=target, plan=plan, listed=listed, capabilities=capabilities)
    row, _, _, error = _run_unstored(hunt, _ONCE, ident, Condition(changes=()),
                                     seed=settings.search.seed, stage="control")
    return replace(row, error=error)


def _rate(failed: int, counted: int) -> float | None:
    return failed / counted if counted else None


def _summary(hunt: Hunt, ids: Sequence[str], kept: Sequence[_Kept]) -> ControlSummary:
    """The control arm, counted: rates over the runs that counted, the map of each case's
    calls, the cases that always fail, and the cost and time of one run."""
    by_case: dict[str, list[_Kept]] = {ident: [] for ident in ids}
    for row in kept:
        by_case.setdefault(row.case, []).append(row)
    per_case: dict[str, float | None] = {}
    calls: dict[str, Mapping[str, int]] = {}
    set_aside: list[str] = []
    for ident in ids:
        rows = sorted(by_case[ident], key=lambda row: row.key[1])
        failed = sum(1 for row in rows if row.outcome == "failed")
        counted = sum(1 for row in rows if row.outcome is not None)
        per_case[ident] = _rate(failed, counted)
        if counted and failed == counted:
            set_aside.append(ident)
        most: dict[str, int] = {}
        for row in rows:
            made: dict[str, int] = {}
            for call in row.calls:
                made[call.tool] = made.get(call.tool, 0) + 1
            for tool, count in made.items():
                most[tool] = max(most.get(tool, 0), count)
        calls[ident] = MappingProxyType(most)

    failed = sum(1 for row in kept if row.outcome == "failed")
    not_counted = sum(1 for row in kept if row.outcome is None)
    counted = len(kept) - not_counted
    money = _Money(hunt.settings, kept) if _has_prices(hunt.settings) else None
    empty = Condition(changes=())
    ordered = [row for ident in ids for row in sorted(by_case[ident], key=lambda row: row.key[1])]
    return ControlSummary(
        runs=len(kept),
        failed=failed,
        not_counted=not_counted,
        rate=_rate(failed, counted),
        per_case=MappingProxyType(per_case),
        calls=MappingProxyType(calls),
        set_aside=tuple(set_aside),
        high_base_rate=2 * failed > counted,
        dollars_per_run=None if money is None else money.mean(),
        seconds_per_run=sum(row.seconds for row in kept) / len(kept) if kept else None,
        rows=tuple(row.row(empty) for row in ordered),
    )


# ---------------------------------------------------------------------------
# a rate
# ---------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class Rate:
    """One rate, as its folder holds it, or as ``new_rate`` would make it.

    ``name`` and ``folder`` are the hunt's it lives in, ``number`` is its own, which is part of
    every draw, and ``state`` is one of ``RATE_STATES``. ``mix`` is the document it draws from,
    ``draws`` how many runs it plans, ``cases`` how many cases they are drawn over, ``seed`` the
    seed, and ``made`` how many of its runs are stored. ``kind`` and ``entry`` are the target it
    was made for. ``result`` is what it came to, as ``rate.json`` holds it, or ``None`` until it
    ends. ``outcomes_counted_ok`` is ``failed`` with how many of its runs the agent ended so and
    were counted as no failure, as ``Hunt.outcomes_counted_ok`` gives it; empty where none was, and
    until the rate ends."""

    name: str
    folder: Path
    number: int
    state: str
    mix: Mapping[str, Any]
    draws: int
    cases: int
    seed: int
    made: int
    kind: str
    entry: str
    result: Mapping[str, Any] | None
    outcomes_counted_ok: tuple[tuple[str, int], ...] = ()

    @property
    def under(self) -> str:
        """The mix as a sentence names it, with the start of its id."""
        return _distribution._mix(self.mix)


def _ended_failed(rows: Iterable[_Kept]) -> tuple[tuple[str, int], ...]:
    """``failed``, with how many of a rate's runs the agent ended so and were counted as no
    failure; nothing where none was. A rate has no control to tell another word by."""
    runs = sum(row.outcome == "ok" and row.reported == "failed" for row in rows)
    return (("failed", runs),) if runs else ()


def latest_rate(settings: Settings) -> str | None:
    """The name of the rate made last in the settings' output folder, of any target, or ``None``
    when it holds none. Where there are rates and none can be read, what is wrong with the first is
    a ``HuntError``: a new one would pay for its runs again."""
    root = _output_folder(settings)
    found = _hunts(root, _RATE)
    for path in () if found else sorted(root.glob(f"*/{_RATE_FILE}")):
        if (path.parent / _HUNT_FILE).exists():
            _read_file(path.parent)
    return found[-1][1] if found else None


def read_rate(settings: Settings, name: str) -> Rate:
    """The rate kept under ``name``, read from its files. A name that is not there, a hunt that is
    not a rate, one whose files cannot be read, and one not finished whose stored rows cannot be
    read are each a ``HuntError``."""
    root = _output_folder(settings)
    folder = root / _safe(name, "the rate's name")
    if not folder.is_dir():
        raise HuntError(f'there is no rate named "{name}" in "{root}"')
    data = _read_file(folder)
    if _kind_held(data) != _RATE:
        raise HuntError(f'"{name}" is a hunt, not a rate')
    if records.leads_outside(folder, folder / "store", ""):
        raise HuntError(f'the store of the rate "{name}" leads outside the rate\'s folder')
    about = _rate_file(folder, name, data)
    target = data["settings"]["target"]
    with _store(f'the store of the rate "{name}" could not be read'):
        store = Store(folder / "store")
        run_id = f"{name}-{_RATE}"
        listed = run_id in store.runs()
        made = int(store.count(run_id)) if listed else 0
    if about["state"] == "unfinished":
        # It is finished from its stored rows, and a row that cannot be read is a draw nobody can
        # tell from one not made: said here, where a new rate is still allowed beside it.
        left = folder / "store" / run_id
        if listed:
            _kept_rows(store, run_id)
        elif left.exists() and not _half_made(left):
            raise HuntError(f'the run "{run_id}" in the rate\'s store has no manifest, so what '
                            "it holds cannot be read")
    result: Mapping[str, Any] | None = about["result"]
    named: tuple[tuple[str, int], ...] = ()
    if result is not None and listed:
        with contextlib.suppress(HuntError):  # rows that cannot be read hide no rate
            named = _ended_failed(_kept_rows(store, run_id))
    if result is not None and named:
        # a rate that 0.3.9 or an older Break ended has a sentence that does not say so
        result = {**result, "sentence": _distribution.sentence(
            result, data["distribution"], cases=about["cases"], ended_failed=named[0][1])}
    return Rate(name=name, folder=folder, number=about["number"], state=about["state"],
                mix=data["distribution"], draws=about["draws"], cases=about["cases"],
                seed=about["seed"], made=made, kind=target["kind"], entry=target["entry"],
                result=result, outcomes_counted_ok=named)


def _rate_file(folder: Path, name: str, data: Mapping[str, Any]) -> dict[str, Any]:
    """A rate's own file, held to its shape and to the ``hunt.json`` beside it."""
    try:
        text = records.plain_file(folder / _RATE_FILE).read_text(encoding="utf-8")
        try:
            about = json.loads(text)
        except (ValueError, RecursionError):
            raise ValueError("it is not as Break writes it") from None
        whole = all(type(about[key]) is int and about[key] >= least for key, least in
                    (("number", 1), ("draws", 1), ("cases", 1), ("seed", 0)))
        ended = about["state"] != "unfinished"
        if not (about["schema"] == RATE_SCHEMA and whole and about["state"] in RATE_STATES
                and (_result_whole(about["result"], data["distribution"], about["cases"])
                     if ended else about["result"] is None)
                and about["cases"] == len(data["cases"])
                and about["distribution"] == data["distribution"]["id"]):
            raise ValueError("it is not as Break writes it")
    except (OSError, ValueError, KeyError, TypeError) as wrong:
        raise HuntError(f'the rate "{name}" could not be read from its {_RATE_FILE} '
                        f"({_one_line(wrong)})") from None
    held: dict[str, Any] = about
    return held


def rate_spent(settings: Settings, rate: Rate) -> Budget:
    """What a rate may spend and what its stored runs have cost at these settings' prices, read
    from its store with nothing opened: what ``Hunt.budget`` gives for the same rate. A store that
    cannot be read is a ``HuntError``."""
    run_id = f"{rate.name}-{_RATE}"
    with _store(f'the store of the rate "{rate.name}" could not be read'):
        store = Store(rate.folder / "store")
        listed = run_id in store.runs()
    rows = _kept_rows(store, run_id) if listed else []
    return _Spent(arms={run_id: rows}, stages={run_id: _RATE}).budget(settings)


def _result_whole(result: Any, mix: Mapping[str, Any], cases: int) -> bool:
    """Whether what an ended rate came to holds everything a reader of it reads, each as Break
    writes it: its sentence and the numbers that sentence is made of, its run counts, and for each
    condition of several changes a count for each of them."""
    def count(value: object) -> bool:
        return type(value) is int and value >= 0

    try:
        counts = result["counts"]
        clean, changed, several, kinds = (counts[key] for key in ("no_change", "changed",
                                                                  "several", "kinds"))
        return (isinstance(result["sentence"], str) and count(result["not_counted"])
                and (clean is None or (count(clean["runs"]) and count(clean["failed"])))
                and all(count(changed[key])
                        for key in ("runs", "failed", "landed", "landed_failed"))
                and (changed["given"] is None or count(changed["given"]))
                and isinstance(several, list) and isinstance(kinds, dict)
                and all(isinstance(one["condition"], str) and count(one["runs"])
                        and isinstance(one["landed"], list)
                        and len(one["landed"]) == len(pieces(one["condition"]))
                        and all(count(landed) for landed in one["landed"]) for one in several)
                and all(isinstance(kind, str) and count(runs) for kind, runs in kinds.items())
                and all(count(result[key]) for key in ("failed", "counted", "draws"))
                and bool(_distribution.sentence(result, mix, cases=cases)))
    except (KeyError, TypeError, ValueError, ArithmeticError):
        return False


def earlier_rates(settings: Settings, rate: Rate) -> tuple[tuple[str, str], ...]:
    """Every other rate of the same target in the settings' output folder that was made before
    ``rate``, oldest first, each as its name and its state. One whose ``rate.json`` cannot be read
    gives no rate anybody can see, and is there as ``unfinished``."""
    found = []
    for _, name, data in _hunts(_output_folder(settings), _RATE):
        if name == rate.name:
            break
        try:
            target = data["settings"]["target"]
            if (target["kind"], target["entry"]) != (rate.kind, rate.entry):
                continue
            state = str(_rate_file(_output_folder(settings) / name, name, data)["state"])
        except (KeyError, TypeError):
            continue
        except HuntError:
            state = "unfinished"
        found.append((name, state))
    return tuple(found)


def new_rate(settings: Settings, *, target: Target, cases: Sequence[Mapping[str, Any]]) -> Rate:
    """The rate ``open_rate`` would make under these settings, with nothing made: its name, its
    number, its mix and its draws. Whatever refuses it before its first run refuses it here: what
    refuses a hunt, less the search's own plan; a mix file that is missing or bad, and settings that
    leave nothing to draw from, each a ``MixError``."""
    return _planned_rate(settings, target=target, cases=tuple(cases))[0]


def _planned_rate(settings: Settings, *, target: Target, cases: tuple[Mapping[str, Any], ...]
                  ) -> tuple[Rate, tuple[str, ...], Capabilities]:
    ids = _case_ids(cases)
    if not ids:
        raise HuntError("a rate is drawn over at least one case, and there is none")
    listed, capabilities = _asked_of(target, settings)
    check_tool_names(settings, kind=getattr(target, "kind", None))
    check_loads(settings, capabilities)
    mix = _mix_given(settings, capabilities)
    if mix is None:
        mix = _distribution.default(_on(settings, capabilities))  # which refuses it in its words
    env = {one.name: one.values for one in settings.vary.env}
    _taken((parse(entry["condition"], env=env) for entry in mix["entries"]),
           _tool_lines(settings.tools), capabilities)
    root = _output_folder(settings)
    word = f"{_target_name(settings.target.entry)}-{_RATE}"
    number = _next_number(root, word)
    name = f"{word}-{number}"
    return (Rate(name=name, folder=root / name, number=number, state="unfinished", mix=mix,
                 draws=settings.rate.draws or DEFAULT_DRAWS, cases=len(ids),
                 seed=settings.search.seed, made=0, kind=settings.target.kind,
                 entry=settings.target.entry, result=None), listed, capabilities)


def cannot_go_on(rate: Rate, settings: Settings, *, target: Target,
                 cases: Sequence[Mapping[str, Any]]) -> str | None:
    """Why a rate that is not finished cannot be finished under these settings, in one clause, or
    ``None`` when it can. Its seed, its cases and its target must be the ones it was made with, and
    every condition of the mix it keeps must still be one the settings allow. The mix the settings
    give now, their draws and their caps are nothing to it."""
    if settings.search.seed != rate.seed:
        return f"search.seed is now {settings.search.seed}, and it was made with {rate.seed}"
    data = _read_file(rate.folder)
    if rate.name.rpartition("-")[2] != str(rate.number):
        return f"its {_RATE_FILE} says it is number {rate.number}, and its name does not"
    made = data["arms"].get(f"{rate.name}-{_RATE}", {}).get("draws", rate.draws)
    if made != rate.draws:
        return f"its {_RATE_FILE} says {rate.draws} draws, and it was made for {made}"
    changed = _cases_changed(data["cases"], _case_ids(tuple(cases)))
    if changed:
        return f"it was made with other cases than these: {changed}"
    now = (settings.target.kind, settings.target.entry)
    if now != (rate.kind, rate.entry):
        words = [f"{entry} ({kind})" if now[1] == rate.entry else entry
                 for kind, entry in (now, (rate.kind, rate.entry))]
        return f"the target is now {words[0]}, and it was made for {words[1]}"
    if rate.mix["catalogue"] != _distribution.CATALOGUE_VERSION:
        return "the names in its mix do something else in this version of Break"
    on = _on(settings, target.capabilities())
    env = dict(_env_known(settings, data))
    for entry in rate.mix["entries"]:
        name = entry["condition"]
        try:
            outside = _outside(parse(name, env=env), on, whole=True)
        except ChangeError as wrong:
            return f'its mix holds "{name}", which this Break cannot read: {_one_line(wrong)}'
        if outside is not None:
            return f'its mix holds "{outside[0]}", and {outside[1]}'
    return None


def open_rate(settings: Settings, *, target: Target, cases: Sequence[Mapping[str, Any]],
              name: str | None = None, agent_version: str | None = None) -> Hunt:
    """Make the next rate, or open the one named ``name`` to finish it. Nothing is run.

    A new one is refused as ``new_rate`` refuses it, and has its folder,
    ``<target>-rate-<number>``, its whole design in ``rate.json`` and its ``hunt.json``, all before
    its first run. One that is there is opened under the settings handed in, so a raised cap lets it
    go on, and keeps its own mix and its own draws; one that ``cannot_go_on`` is ``NotAsMade``.
    ``agent_version`` is kept with each run this opening makes, as ``open_hunt`` keeps it."""
    held = tuple(cases)
    if name is None:
        planned, listed, capabilities = _planned_rate(settings, target=target, cases=held)

        def design(folder: Path, name: str) -> None:
            _write_file(folder, {
                "schema": RATE_SCHEMA,
                "number": int(name.rpartition("-")[2]),
                "state": "unfinished",
                "distribution": planned.mix["id"],
                "design": "draws_with_repeats",
                "draws": planned.draws,
                "seed": planned.seed,
                "cases": planned.cases,
                "result": None,
            }, _RATE_FILE)

        folder, made, commit = _make_hunt(
            planned.folder.parent, None, planned.name.rpartition("-")[0], settings=settings,
            target=target, ids=_case_ids(held), kind=_RATE, mix=planned.mix, beside=design)
        opened = _rate_hunt(made, folder, settings, held, target, planned.draws, listed,
                            capabilities, agent_version)
        opened._commit.append(commit)
        return opened
    rate = read_rate(settings, name)
    why = cannot_go_on(rate, settings, target=target, cases=held)
    if why is not None:
        raise NotAsMade(f"{name} cannot go on: {why}")
    listed, capabilities = _asked_of(target, settings)
    check_tool_names(settings, kind=getattr(target, "kind", None))
    check_loads(settings, capabilities)
    data = _read_file(rate.folder)
    # its own order, whatever order the cases came in: a draw is of a place among them
    by_id = dict(zip(_case_ids(held), held, strict=True))
    opened = _rate_hunt(name, rate.folder, settings, tuple(by_id[one] for one in data["cases"]),
                        target, rate.draws, listed, capabilities, agent_version)
    object.__setattr__(opened, "_env", _env_known(settings, data))
    _asked(opened, (_resolved(opened, entry["condition"]) for entry in rate.mix["entries"]))
    return opened


def _rate_hunt(name: str, folder: Path, settings: Settings, cases: tuple[Mapping[str, Any], ...],
               target: Target, draws: int, listed: tuple[str, ...],
               capabilities: Capabilities, agent_version: str | None) -> Hunt:
    return Hunt(name=name, folder=folder, settings=settings, cases=cases, target=target,
                plan=HuntPlan(control_runs=0, search_runs=0, runs=draws), listed=listed,
                capabilities=capabilities, kind=_RATE, agent_version=agent_version)


def run_rate(hunt: Hunt, *, on_progress: Callable[[int, int], None] | None = None) -> Rate:
    """Run what is missing of a rate's draws, in order, and end it: hands back the rate as it then
    is, with its result. On one that has ended it runs nothing and hands back the same.

    The draws are ``poisson_break.distribution.plan``'s for the design its files hold. A draw is one
    run of one case under one condition, and a pair that is drawn again is run and stored again:
    every row's cell holds its draw's number and the rate's. Its record says the stage ``rate``, and
    under ``selection`` the condition's share of the mix. A rate stops as a stage of a hunt does, at
    its own cap in dollars or in hours or at a tool nobody classed (``HuntStopped``), and the cap on
    the search's runs is not its. More than a tenth of the draws it planned not counted, over every
    time it was opened, ends it for good with no rate."""
    if not isinstance(hunt, Hunt) or hunt.kind != _RATE:
        raise TypeError("run_rate runs a rate that open_rate opened")
    with command(hunt, _RATE):
        return _run_draws(hunt, on_progress)


def _run_draws(hunt: Hunt, on_progress: Callable[[int, int], None] | None) -> Rate:
    """``run_rate``, once it is known to be a rate."""
    _check_progress(on_progress)
    rate = read_rate(hunt.settings, hunt.name)
    if rate.state != "unfinished":
        return rate
    mix, total = rate.mix, int(rate.mix["total"])
    conditions = {one["condition"]: _resolved(hunt, one["condition"]) for one in mix["entries"]}
    selections = {one["condition"]: records.Selection(
        strategy="base", probability=int(one["weight"]) / total) for one in mix["entries"]}
    ids = [str(case.get("id")) for case in hunt.cases]
    cells = [_Cell(case=ids[place], condition=conditions[name], text=name,
                   config={"case": ids[place], "condition": name, "draw": k, "rate": rate.number},
                   repeat=0, selection=selections[name])
             for k, (name, place) in enumerate(_distribution.plan(
                 mix, seed=rate.seed, number=rate.number, draws=rate.draws, cases=rate.cases), 1)]
    _stage(hunt, word=_RATE, stage=_RATE, cells=cells, repeats=1, on_progress=on_progress,
           about={"stage": _RATE, "condition": None, "cases": None, "repeats": 1,
                  "draws": rate.draws}, draws=rate.draws)
    _finish(hunt, f"{hunt.name}-{_RATE}", rate.draws)
    begin_command(hunt)  # a rate cut after its last draw has its result still to write
    _end_rate(rate)
    return read_rate(hunt.settings, hunt.name)


def _end_rate(rate: Rate) -> None:
    """Write what a rate came to, once, from the rows it stored."""
    run_id = f"{rate.name}-{_RATE}"
    with _store(f'the run "{run_id}" could not be read from the rate\'s store'):
        rows = [(records.RunRecord.from_dict(row["meta"][records.META_KEY]), int(row["seed"]),
                 row["outcome"] if isinstance(row["outcome"], str) else None)
                for row in Store(rate.folder / "store").read(run_id).to_dict("records")]
    counted = [(record, seed, outcome == "failed") for record, seed, outcome in rows
               if outcome is not None]
    said = _distribution.statement(sum(failed for _, _, failed in counted), len(counted),
                                   len(rows) - len(counted), rate.draws)
    ended_failed = sum(not failed and record.target_outcome == "failed"
                       for record, _, failed in counted)
    result = {**said, "prove": importlib.metadata.version("poisson-prove"),
              "sentence": _distribution.sentence(said, rate.mix, cases=rate.cases,
                                                 ended_failed=ended_failed),
              "counts": _rate_counts(rate, run_id, counted)}
    about = json.loads((rate.folder / _RATE_FILE).read_text(encoding="utf-8"))
    about.update(state="no_rate" if said["shown"] == "no_rate" else "finished", result=result)
    _write_file(rate.folder, about, _RATE_FILE)


def _rate_counts(rate: Rate, run_id: str,
                 counted: Sequence[tuple[records.RunRecord, int, bool]]) -> dict[str, Any]:
    """A rate's counted runs by what was drawn: with nothing changed; with a change, and of those
    the ones where every change landed; for each condition of several changes, how often each of
    them landed; and the failed runs by their kind, most first. A run's change landed where its own
    record says so, whatever it changed. Break's changed answer is counted as given over the runs
    a change landed in: in a condition of several changes, one of them is enough."""
    clean = [failed for record, _, failed in counted if not record.condition.changes]
    changed = [(record, seed, failed) for record, seed, failed in counted
               if record.condition.changes]
    landed = [(record, seed, failed) for record, seed, failed in changed
              if _all_landed(record.condition.changes)]
    several: dict[str, list[tuple[records.Applied, ...]]] = {}
    for record, _, _ in changed:
        if len(record.condition.changes) > 1:
            several.setdefault(record.condition.name, []).append(record.condition.changes)
    kinds: dict[str, int] = {}
    for record, _, failed in counted:
        if failed:
            kind = str(record.failure.kind)
            kinds[kind] = kinds.get(kind, 0) + 1
    given = _given(rate.folder / _WIRE_FILE, run_id)
    return {
        "no_change": {"runs": len(clean), "failed": sum(clean)}
        if any(not one["condition"] for one in rate.mix["entries"]) else None,
        "changed": {
            "runs": len(changed),
            "failed": sum(failed for _, _, failed in changed),
            "landed": len(landed),
            "landed_failed": sum(failed for _, _, failed in landed),
            "given": None if given is None else sum(
                (record.case, seed) in given for record, seed, _ in changed
                if any(change.applied for change in record.condition.changes)),
        },
        "several": [{"condition": name, "runs": len(runs),
                     "landed": [sum(changes[at].applied for changes in runs)
                                for at in range(len(runs[0]))]}
                    for name, runs in sorted(several.items())],
        "kinds": dict(sorted(kinds.items(), key=lambda one: (-one[1], one[0]))),
    }


def _given(path: Path, run_id: str) -> set[tuple[str, int]] | None:
    """The runs of an arm that were handed an answer Break had changed, each as its case and its
    seed, read from the file a way in that answers requests keeps in the hunt's folder: ``None``
    where there is no such file. The file holds a line for each request, under the execution it was
    part of, and one that seals the execution; a run is its last sealed one. A line cut short by a
    kill is no line."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return None
    except OSError as wrong:
        raise HuntError(f'"{path}" could not be read ({_one_line(wrong)})') from None
    changed: dict[tuple[object, ...], bool] = {}
    last: dict[tuple[str, int], bool] = {}
    for line in text.splitlines():
        try:
            said = json.loads(line)
            if (said["mode"], said["stage"], said["arm"]) != ("hunt", _RATE, run_id):
                continue
            run = (str(said["case"]), int(said["seed"]))
            execution = (said["exec"], *run)
            changed[execution] = changed.get(execution, False) or said.get("gave") == "fault"
            if said["kind"] == "seal":
                last[run] = changed[execution]
        except (ValueError, KeyError, TypeError):
            continue
    return {run for run, was in last.items() if was}


def control_cost(settings: Settings) -> tuple[str, float] | None:
    """What one run of the settings' target cost, at the settings' prices, as the control of the
    hunt made last on that target measured it: the hunt's name and the dollars. ``None`` without
    prices, and where no hunt on the target has a finished control whose runs gave a token count."""
    if not _has_prices(settings):
        return None
    root = _output_folder(settings)
    for _, name, data in reversed(_hunts(root, "hunt")):
        run_id = f"{name}-control"
        try:
            target, line = data["settings"]["target"], data["arms"][run_id]
            if (target["kind"], target["entry"]) != (settings.target.kind, settings.target.entry):
                continue
            store = Store(root / name / "store")
            if store.count(run_id) < len(line["cases"]) * line["repeats"]:
                continue
            mean = _Money(settings, _kept_rows(store, run_id)).mean()
        except (HuntError, *_STORE_TROUBLE):
            continue  # a hunt that cannot be read prices nothing, and is no trouble of a rate's
        if mean is not None:
            return name, mean
    return None


def faults_from_outside(mix: Mapping[str, Any]) -> tuple[str, ...]:
    """The faults a mix names that Break does not own, in the order of their names: registered by
    somebody else's module, so that the mix's id does not say what they do."""
    own = {line.name for line in CATALOG
           if line.fault is None or type(line.fault).__module__.split(".")[0] == "poisson_break"}
    named = {piece.rpartition("=")[2] for entry in mix["entries"]
             for piece in pieces(entry["condition"]) if piece.startswith(("tool:", "model:"))}
    return tuple(sorted(named - own))
