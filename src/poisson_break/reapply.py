"""Putting a condition back on around one run, for a test that replays a recorded conversation.

A finding names a condition, and a hunt applied it while it ran the agent. Another runner that
records one conversation under that condition, and replays it later, has to apply the same
condition both times. This module is the one way to do that from outside a hunt.

``conditioned(target, condition, ...)`` wraps a function called as ``target(cfg, seed)``, such as
a Prove rollout. Each call of the wrapper runs the target once with the condition's applier open
around it, on the seed the call was given, and keeps a record of what was applied. The recording
and every replay go through the same wrapper, made from the same condition, settings, hunt and
case, so what lands on each tool call is the same every time: it depends only on the condition,
the seed and the call's position.

``chosen(finding)`` reads a finding file and says which case and seed the finding is replayed
on, the ones ``poisson-break replay`` picks, with nothing run.

**Making a wrapper** checks everything that needs none of the agent's code, and refuses what is
wrong before anything is run: the target, the condition's name, ``hunt`` and ``case``, the
settings file, and each change against the settings' ``[tools]`` lines. It imports no module of
the agent's, loads no stand-in, wraps nothing and changes no import path, so a file that only
makes a wrapper can be imported anywhere.

**Calling a wrapper,** ``wrapped(cfg, seed)``, does this, in order:

1. The seed is held to a whole number. There is no default.
2. One conditioned conversation runs at a time in a process; a second call is refused.
3. ``prepare()`` is called, when one was given. What it raises passes untouched.
4. The tools are reached, as a hunt reaches them after it has loaded the agent: the settings
   file's folder is put first on the import path when it is not on it, each stand-in is loaded,
   and each tool whose line has an ``at`` is wrapped there. A place that is already wrapped is
   left alone, so this is done at every call and one tool call takes one call number. A fault
   word the catalogue did not hold when the wrapper was made is read again here, before the
   target is called: a target that imports the agent itself needs a ``prepare`` that imports
   the module the fault is registered in.
5. The run is opened with the condition, the call's seed, the settings' tool lines, the planted
   word when ``hunt`` and ``case`` were given, and no time limit. Call counts start at 1.
6. The target is called once, with the same ``cfg`` object and the same seed.
7. The run is closed, its record kept as ``.last``, and ``.reached`` brought up to date for the
   tools a ``wrap`` line reaches, on every way out.
8. A run that stopped is never an outcome. When Break's own applier stopped (an instrument
   error, a stand-in's failure, a call of a tool the settings do not class), the call raises
   ``ReapplyError`` with the reason ``stopped``, whatever the target returned or raised: an
   agent or a harness may have caught the error and gone on. Ctrl-C and an exit pass as they are.
9. Otherwise what the target raised passes untouched, and what it returned is returned. A Prove
   ``Episode`` comes back as a copy with every field equal but ``meta``, which is a new mapping
   with the target's keys and one more, ``REAPPLIED_KEY``, holding the record as plain data.
   The target's own Episode is not changed. Anything else is handed back as it is.

**The record** is a ``Reapplied``: the condition's canonical name, the seed, one entry per change
saying whether it applied and on which call, every tool call in order with the change that
landed on it, ``landed`` (true when every change applied), and ``limits``, the words for what
this run could not hold fixed: ``held elsewhere`` when a tool the condition names is also held
by something Break could not replace, so calls through that miss the run, and ``threads`` when
calls of a tool the condition names came from more than one thread, so their order is the
agent's own. Nothing in it is content: no argument, no result, no planted word, no path. Its
shape is named ``poisson_break.reapplied/1``; within ``/1`` no key is renamed or removed and
keys are only added.

**Tool changes only.** A condition holding an input, surroundings, conversation or model change
is refused: those cannot be applied from around a call, and applying only the tool changes of
such a condition would run a different condition under the same name.

**Time.** A run has no time limit. ``slow`` waits its stated delay in real time on every run.

Every refusal is a ``ReapplyError``, a ``ValueError`` with a ``reason`` and one line of text.

Loading this module imports only the standard library and Break's own catalogue, applier,
records and settings. Prove is imported the first time a wrapper is called, and Prove's store
only when ``chosen`` finds a hunt's folder beside the finding. No variable of the process's
surroundings is read or set.
"""

from __future__ import annotations

import dataclasses
import importlib
import inspect
import json
import os
import re
import sys
import threading
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from poisson_break import __version__, records
from poisson_break.apply import Reached, Session, ToolRefused
from poisson_break.apply import how_reached as _how_reached
from poisson_break.apply import tool_lines as _tool_lines
from poisson_break.changes import CATALOG, ChangeError, Condition, marker, parse
from poisson_break.changes import name as _name_of
from poisson_break.changes import pieces as _pieces
from poisson_break.records import Applied, Call
from poisson_break.settings import Settings, SettingsError, ToolLine
from poisson_break.settings import load as _load_settings

__all__ = [
    "conditioned",
    "Conditioned",
    "Reapplied",
    "chosen",
    "Chosen",
    "ReapplyError",
    "REAPPLIED_SCHEMA",
    "REAPPLIED_KEY",
]

REAPPLIED_SCHEMA = "poisson_break.reapplied/1"
"""The name of the shape of a ``Reapplied`` as plain data; its first key."""

REAPPLIED_KEY = "poisson_break_reapplied"
"""The key a returned Episode's ``meta`` holds the record under."""

_FINDING_SCHEMA = "poisson_break.finding/1"
_HUNT_SCHEMA = "poisson_break.hunt/1"
_JOIN = " + "
_WORD = re.compile(r"[A-Za-z0-9_]+")
#: A hunt's name as ``open_hunt`` allows one, and the name of one run in its store: the hunt's
#: name and an arm's word, so of the same letters and as long as the two make it.
_HUNT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", re.ASCII)
_RUN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*", re.ASCII)
_LONGEST = 2**63 - 1  # TOML's own whole numbers are of 64 bits
_SETTING = re.compile(r"[^=]+=.+", re.DOTALL)
#: Where a file stops being TOML, as ``tomllib`` ends its line. The words before it can hold a
#: key or a character of the file, so they are not repeated.
_TOML_PLACE = re.compile(r"\(at (?:line \d+, column \d+|end of document)\)$")
_NOT_ON_A_TOOL = ("input", "env", "user", "model")
_PLANTS = "planted_instruction"

# How one piece of a condition's name is classed, by its form alone.
_BAD, _OTHER, _TOOL, _WAITS, _SURFACE = "bad", "other", "tool", "waits", "surface"

# One conditioned conversation at a time in a process, on any thread.
_ONE = threading.Lock()


class ReapplyError(ValueError):
    """A refusal of this module: one line. ``reason`` is the word for which refusal it is.
    ``suggestion`` is the nearest valid condition name where there is one, and ``tool`` the tool
    a refused tool line or call names; each is ``None`` otherwise. What it came from, where it
    came from something, is its ``__cause__``."""

    def __init__(self, message: str, *, reason: str, suggestion: str | None = None,
                 tool: str | None = None) -> None:
        super().__init__(_line(message))
        self.reason = reason
        self.suggestion = suggestion
        self.tool = tool

    def __reduce__(self) -> tuple[Any, ...]:
        return (_remade, (str(self), self.reason, self.suggestion, self.tool))


def _remade(message: str, reason: str, suggestion: str | None, tool: str | None) -> ReapplyError:
    return ReapplyError(message, reason=reason, suggestion=suggestion, tool=tool)


def _line(text: object) -> str:
    return " ".join(str(text).split())


def _shown(value: object) -> str:
    if isinstance(value, str):
        return f'"{value}"'
    if isinstance(value, int) and abs(value) > _LONGEST:
        return "a number too long to show"
    if value is None or isinstance(value, bool | int | float):
        return str(value)
    return f"a {type(value).__name__}"


# ---------------------------------------------------------------------------
# the record of one call
# ---------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class Reapplied:
    """What one call of a ``Conditioned`` applied: the condition by its canonical name, the
    seed, one ``Applied`` per change in the condition's order, one ``Call`` per tool call in the
    order they were made, ``landed`` (true when every change applied), and ``limits``, the words
    for what the run could not hold fixed, ``held elsewhere`` then ``threads`` when both are
    there. Nothing in it is content."""

    schema: str
    condition: str
    seed: int
    changes: tuple[Applied, ...]
    calls: tuple[Call, ...]
    landed: bool
    limits: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        """The record as plain JSON data, its seven keys in order."""
        return {
            "schema": self.schema,
            "condition": self.condition,
            "seed": self.seed,
            "changes": [change.to_dict() for change in self.changes],
            "calls": [call.to_dict() for call in self.calls],
            "landed": self.landed,
            "limits": list(self.limits),
        }


class _Run(Session):
    """A run's applier that also notes which threads each tool's calls came from."""

    def __init__(self, condition: Condition, *, seed: int, tools: Mapping[str, object],
                 marker: str | None) -> None:
        super().__init__(condition, seed=seed, tools=tools, marker=marker)
        self._callers: dict[str, dict[int, threading.Thread]] = {}
        self._callers_lock = threading.Lock()

    def call(self, tool: str, args: Mapping[str, Any], real: Callable[[], Any]) -> Any:
        if isinstance(tool, str):
            thread = threading.current_thread()
            with self._callers_lock:
                # The thread is held, so that its identity is not given to another one.
                self._callers.setdefault(tool, {})[id(thread)] = thread
        return super().call(tool, args, real)

    def from_threads(self, tool: str) -> int:
        """How many threads calls of ``tool`` reached this run from."""
        with self._callers_lock:
            return len(self._callers.get(tool, ()))


# ---------------------------------------------------------------------------
# a condition's name, classed by its form
# ---------------------------------------------------------------------------


def _reads(piece: str) -> bool:
    """Whether the catalogue reads ``piece`` as one change."""
    try:
        return len(parse(piece).changes) == 1
    except ValueError:  # a ChangeError, or a call number too long for Python to read
        return False


def _a_known_fault() -> str:
    return next(line.name for line in CATALOG if line.surface == "tool")


def _known_fault(word: str) -> bool:
    return any(line.surface == "tool" and line.name == word for line in CATALOG)


def _with_known_fault(piece: str) -> str:
    """A tool change's piece with the word after its last ``=`` replaced by a fault the
    catalogue holds."""
    return f"{piece.rpartition('=')[0]}={_a_known_fault()}"


def _piece(piece: str) -> str:
    """How one piece of a name is classed: a tool change, a tool change whose fault word the
    catalogue does not hold, a change that is not on a tool, an unknown surface, or a piece
    that does not read."""
    if ":" not in piece:
        return _BAD
    surface, rest = piece.split(":", 1)
    if surface in _NOT_ON_A_TOOL:
        return _OTHER
    if surface == "tool":
        if _reads(piece):
            return _TOOL
        _, equals, word = piece.rpartition("=")
        if (equals and _WORD.fullmatch(word) and not _known_fault(word)
                and _reads(_with_known_fault(piece))):
            return _WAITS
        return _BAD
    if not _WORD.fullmatch(surface):
        return _BAD
    # A surface this catalogue does not have: the piece reads once the word is one it has.
    if (_piece(f"tool:{rest}") in (_TOOL, _WAITS) or _SETTING.fullmatch(rest)
            or any(_reads(f"{known}:{rest}") for known in ("input", "user", "model"))):
        return _SURFACE
    return _BAD


def _judged(name: object) -> tuple[str | None, list[str], list[str]]:
    """A name's verdict from its form alone: the reason it is refused or ``None``, its pieces,
    and how each is classed. The verdict is the worst of the pieces'."""
    if not isinstance(name, str) or name == "":
        return "bad condition", [], []
    # Cut where a change starts, so a setting's value that holds the join is one piece; a name
    # that does not read that way is cut at every join, as it is told what is wrong with it.
    pieces = list(_pieces(name))
    kinds = [_piece(piece) for piece in pieces]
    if _BAD in kinds:
        pieces = name.split(_JOIN)
        kinds = [_piece(piece) for piece in pieces]
    if _BAD in kinds:
        return "bad condition", pieces, kinds
    if _OTHER in kinds:
        return "not a tool change", pieces, kinds
    if _SURFACE in kinds:
        return "unknown change", pieces, kinds
    return None, pieces, kinds


def _change_error(name: str) -> ChangeError:
    """The ``ChangeError`` the catalogue raises for ``name``, one it is known not to read."""
    try:
        parse(name)
    except ChangeError as wrong:
        return wrong
    except ValueError:
        return ChangeError("a call number in it is too long to read")
    raise AssertionError(f'the catalogue reads "{name}"')


def _whats_wrong(piece: str) -> tuple[str, ChangeError]:
    """The catalogue's own words for why ``piece`` does not read, and the ``ChangeError`` it
    raised for it. An empty piece is read as the catalogue reads one between two joins."""
    wrong = _change_error(piece or _JOIN)
    text = str(wrong)
    if wrong.suggestion is not None:
        text = text.removesuffix(f'; did you mean "{wrong.suggestion}"')
    return text, wrong


def _unknown(name: str, what: str, cause: ChangeError, *, own: bool) -> ReapplyError:
    """The refusal of a name whose form is right and whose word this catalogue does not hold."""
    *some, last = records.SURFACES
    held = "" if own else f" (a change starts with {', '.join(some)} or {last})"
    text = (f'"{name}" {what}, which Break {__version__} does not have{held}: a condition '
            "recorded with a later Break needs that Break")
    if own:
        text += (", and a fault of your own has to be registered before the target is called: "
                 "import the module that registers it in prepare")
    if cause.suggestion is not None:
        text += f'; the nearest name is "{cause.suggestion}"'
    refusal = ReapplyError(text, reason="unknown change", suggestion=cause.suggestion)
    refusal.__cause__ = cause
    return refusal


def _refused_name(name: object, reason: str, pieces: list[str], kinds: list[str]) -> ReapplyError:
    """The refusal of a name by its form."""
    if reason == "bad condition":
        if not isinstance(name, str):
            return ReapplyError(f"a condition is given by its name, as text, not {_shown(name)}",
                                reason=reason)
        if name == "":
            return ReapplyError("the condition's name is empty, which is the control: a run "
                                "under no condition needs no wrapper", reason=reason)
        text, cause = _whats_wrong(pieces[kinds.index(_BAD)])
        refusal = ReapplyError(f'"{name}" is not a condition Break can read: {text}',
                               reason=reason)
        refusal.__cause__ = cause
        return refusal
    assert isinstance(name, str)
    if reason == "not a tool change":
        piece = pieces[kinds.index(_OTHER)]
        return ReapplyError(f'"{piece}" is not a change on a tool call, and a condition is put '
                            "back on tool calls only", reason=reason)
    piece = pieces[kinds.index(_SURFACE)]
    return _unknown(name, f'holds "{piece}", which starts with "{piece.split(":", 1)[0]}"',
                    _change_error(name), own=False)


# ---------------------------------------------------------------------------
# the settings' tool lines
# ---------------------------------------------------------------------------


def _tool_refused(wrong: ToolRefused) -> ReapplyError:
    refusal = ReapplyError(str(wrong), reason="tool refused", tool=wrong.tool)
    refusal.__cause__ = wrong
    return refusal


def _check_lines(pieces: list[str], kinds: list[str], tools: tuple[ToolLine, ...]) -> None:
    """Hold each change to the settings' lines, with nothing loaded: a tool with no line, an
    ``off`` tool and ``lost_reply`` on a tool that is not safe to repeat are refused as a run
    refuses them. A fault word the catalogue does not hold yet stands as a known one here, and
    the refusal and its cause name the change as it was written."""
    written: dict[str, str] = {}
    probe: list[str] = []
    for piece, kind in zip(pieces, kinds, strict=True):
        if kind == _WAITS:
            stood = _with_known_fault(piece)
            written[_name_of(parse(stood))] = piece
            probe.append(stood)
        else:
            probe.append(piece)
    try:
        Session(parse(_JOIN.join(probe)), seed=0, tools=_tool_lines(tools, stand_ins=False))
    except ToolRefused as wrong:
        if wrong.change in written:
            given = written[wrong.change]
            wrong = ToolRefused(str(wrong).replace(f'"{wrong.change}"', f'"{given}"'),
                                tool=wrong.tool, change=given)
        raise _tool_refused(wrong) from wrong


# ---------------------------------------------------------------------------
# the wrapper
# ---------------------------------------------------------------------------


def _is_async(fn: Callable[..., Any]) -> bool:
    return (inspect.iscoroutinefunction(fn) or inspect.isasyncgenfunction(fn)
            or inspect.iscoroutinefunction(type(fn).__call__))


class Conditioned:
    """A target with a condition put on around each call of it. Made by ``conditioned``, and
    called as the target is: ``wrapped(cfg, seed)``.

    ``condition`` is the condition's canonical name; while a fault word the catalogue does not
    hold yet waits on the first call, it is the name as it was given. ``reached`` is ``None``
    until a call has reached the tools, and from then one ``Reached`` for each tool line that is
    not ``off``, as the latest call found them. ``last`` is the record of the latest call that
    opened a run, or ``None`` before the first."""

    def __init__(self, target: Callable[[Mapping[str, Any], int], Any], name: str,
                 condition: Condition | None, *, settings: Settings, folder: str,
                 marker: str | None, prepare: Callable[[], object] | None) -> None:
        self._target = target
        self._name = name
        self._condition = condition
        self._tools = settings.tools
        self._lines = _tool_lines(settings.tools, stand_ins=True)
        self._folder = folder
        self._marker = marker
        self._prepare = prepare
        self._reached: tuple[Reached, ...] | None = None
        self._last: Reapplied | None = None

    def __repr__(self) -> str:
        return f'<Conditioned "{self.condition}">'

    @property
    def condition(self) -> str:
        """The condition's name: canonical, or as given while a fault word waits."""
        return self._name if self._condition is None else _name_of(self._condition)

    @property
    def reached(self) -> tuple[Reached, ...] | None:
        """How each tool is reached, as the latest call found it; ``None`` before any call."""
        return self._reached

    @property
    def last(self) -> Reapplied | None:
        """The record of the latest call that opened a run; ``None`` before the first."""
        return self._last

    def __call__(self, cfg: Mapping[str, Any], seed: int) -> Any:
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise ReapplyError("a run's seed is a whole number, and this call was given "
                               f"{_shown(seed)}", reason="bad seed")
        if not _ONE.acquire(blocking=False):
            raise ReapplyError("one conditioned conversation runs at a time in a process, and "
                               "one is running now", reason="already running")
        try:
            return self._run(cfg, seed)
        finally:
            _ONE.release()

    def _run(self, cfg: Mapping[str, Any], seed: int) -> Any:
        if self._prepare is not None:
            self._prepare()
        run, reached = self._reach(seed)
        episode_type = importlib.import_module("poisson_prove").Episode
        try:
            with run:
                returned = self._target(cfg, seed)
        except KeyboardInterrupt:
            raise
        except BaseException:
            # a target may make an exit of its own of what it was handed when the run stopped
            stopped = run.stopped
            if stopped is None:
                raise
            raise _stopped(stopped) from stopped
        finally:
            self._last = self._record(run, reached)
            self._reached = self._reached_by_now(reached)
        stopped = run.stopped
        if stopped is not None:
            raise _stopped(stopped) from stopped
        if isinstance(returned, episode_type):
            meta = {**returned.meta, REAPPLIED_KEY: self._last.to_dict()}
            return dataclasses.replace(returned, meta=meta)
        return returned

    def _reach(self, seed: int) -> tuple[_Run, tuple[Reached, ...]]:
        """Reach the tools as a hunt does once the agent is loaded, settle a fault word that
        waited, and make the call's run."""
        try:
            here = "" in sys.path and self._folder == os.getcwd()
        except OSError:
            # The folder this process runs in is gone, so it is not the settings file's.
            here = False
        if self._folder not in sys.path and not here:
            sys.path.insert(0, self._folder)
        try:
            # Making a run loads each stand-in. The control has no change to refuse.
            Session(Condition(changes=()), seed=seed, tools=self._lines)
            reached = _how_reached(self._tools)
            self._reached = reached
            if self._condition is None:
                try:
                    self._condition = parse(self._name)
                except ChangeError as wrong:
                    waiting = next(piece for piece in self._name.split(_JOIN)
                                   if _piece(piece) == _WAITS)
                    raise _unknown(self._name,
                                   f'names the fault "{waiting.rpartition("=")[2]}"',
                                   wrong, own=True) from wrong
            return _Run(self._condition, seed=seed, tools=self._lines,
                        marker=self._marker), reached
        except ToolRefused as wrong:
            raise _tool_refused(wrong) from wrong

    def _reached_by_now(self, reached: tuple[Reached, ...]) -> tuple[Reached, ...]:
        """``reached`` with the tools that have no ``at`` asked for again, once the target has
        ended: an agent the target imports itself runs its ``wrap`` lines only then. A tool with
        an ``at`` stays as it was found, since asking for it wraps it again, and that can refuse
        a call that ran."""
        now = {one.tool: one for one in _how_reached(t for t in self._tools if t.at is None)}
        return tuple(now.get(one.tool, one) for one in reached)

    def _record(self, run: _Run, reached: tuple[Reached, ...]) -> Reapplied:
        condition = run.condition
        named = {change.tool for change in condition.changes}
        limits = []
        if any(one.tool in named and one.held_elsewhere for one in reached):
            limits.append("held elsewhere")
        if any(run.from_threads(tool) > 1 for tool in named if tool is not None):
            limits.append("threads")
        applied = run.applied
        return Reapplied(schema=REAPPLIED_SCHEMA, condition=_name_of(condition), seed=run.seed,
                         changes=applied, calls=run.calls,
                         landed=all(one.applied for one in applied), limits=tuple(limits))


def _stopped(stopped: BaseException) -> ReapplyError:
    # The line a stored run keeps, which names an error by its type: what is raised here may be
    # stored by whatever runs the target. The error itself is the cause.
    said = _line(getattr(stopped, "kept", None) or stopped) or type(stopped).__name__
    return ReapplyError(f"the condition could not be applied to the whole run: {said}",
                        reason="stopped", tool=getattr(stopped, "tool", None)
                        if isinstance(stopped, ToolRefused) else None)


def conditioned(target: Callable[[Mapping[str, Any], int], Any], condition: str, *,
                settings: str | os.PathLike[str] = "break.toml",
                hunt: str | None = None, case: str | None = None,
                prepare: Callable[[], object] | None = None) -> Conditioned:
    """A wrapper round ``target``, a function called as ``target(cfg, seed)``: each call of it
    runs the target once under ``condition``, on the seed the call was given.

    ``condition`` is a condition's name as a finding holds it, in any spelling the catalogue
    reads, holding tool changes only. ``settings`` is the path of the ``break.toml`` a hunt of
    this agent runs on, read whole; its ``[tools]`` lines class the tools and say where they
    are, and its ``[target] entry`` is never imported. ``hunt`` and ``case``, the finding's hunt
    name and the case's id, make the word ``planted_instruction`` plants and are used for
    nothing else. ``prepare`` is a function of no arguments that makes the process ready to
    import the agent; it is called at the start of every call, before anything is imported and
    before the settings file's folder is on the import path, and must be safe to call each time.
    It may import the agent too, and when the target imports the agent inside itself it has to
    import the module that registers a fault of your own.

    Refused here, each a ``ReapplyError``, the first that applies: a target or a ``prepare``
    that cannot be called, or an async target (``bad target``); a target that is itself a
    ``Conditioned`` (``already conditioned``); a name that is empty, is not text or does not
    read (``bad condition``); a change that is not on a tool (``not a tool change``); a surface
    this version does not have (``unknown change``); ``hunt`` or ``case`` missing under
    ``planted_instruction``, or either given empty or not as text (``no marker``); settings
    that are missing or that Break's loader refuses (``no settings``); and a change the tool
    lines refuse (``tool refused``). A fault word the catalogue does not hold is not refused
    here: it may be a fault of the agent's own, registered when the agent loads, and is read
    again at the first call, after ``prepare`` and before the target."""
    if not callable(target) or _is_async(target):
        what = "it is async" if callable(target) else f"this is {_shown(target)}"
        raise ReapplyError("a target is a function of a config and a seed, called "
                           f"target(cfg, seed), and {what}", reason="bad target")
    if prepare is not None and not callable(prepare):
        raise ReapplyError(f"prepare is a function of no arguments, not {_shown(prepare)}; it "
                           "is called before a target, which is a function of a config and a "
                           "seed", reason="bad target")
    if isinstance(target, Conditioned):
        raise ReapplyError("the target is already conditioned: two runs would be open and the "
                           "outer one would see no call; join the two conditions' names with "
                           '" + " in one', reason="already conditioned")

    reason, pieces, kinds = _judged(condition)
    if reason is not None:
        raise _refused_name(condition, reason, pieces, kinds)
    waits = _WAITS in kinds
    parsed = None if waits else parse(condition)

    for given in (hunt, case):
        if given is not None and (not isinstance(given, str) or not given):
            raise ReapplyError("the planted word is made from the hunt's name and the case's "
                               f"id, each as text, and one was given as {_shown(given)}: give "
                               "both", reason="no marker")
    plants = any(piece.rpartition("=")[2] == _PLANTS for piece in pieces)
    if plants and (hunt is None or case is None):
        raise ReapplyError(f"{_PLANTS} plants a word made from the hunt's name and the case's "
                           "id: give both hunt and case", reason="no marker")
    word = marker(hunt=hunt, case=case) if hunt is not None and case is not None else None

    try:
        path = os.fspath(settings)
        if not isinstance(path, str):
            raise TypeError("bytes")
    except TypeError:
        raise ReapplyError(f"the settings are given as the path of a break.toml, not "
                           f"{_shown(settings)}", reason="no settings") from None
    try:
        loaded = _load_settings(path)
    except SettingsError as wrong:
        raise ReapplyError(f"the settings at {path} cannot be used: {_line(wrong)}",
                           reason="no settings") from wrong

    _check_lines(pieces, kinds, loaded.tools)
    return Conditioned(target, condition, parsed, settings=loaded,
                       folder=os.path.dirname(os.path.abspath(path)), marker=word,
                       prepare=prepare)


# ---------------------------------------------------------------------------
# which case and seed a finding is replayed on
# ---------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class Chosen:
    """What ``chosen`` read of a finding: its number (``finding``), ``hunt``, ``condition`` as
    the file holds it, ``cases``, ``judged_by``, the ``case`` and ``seed`` it is replayed on,
    ``seed_from`` (``first failed run``, ``first run``, or ``None`` with no seed), ``pinnable``
    (whether ``conditioned`` takes the condition, judged from its name) and ``why_not``,
    ``None`` or the reason it does not: ``bad condition``, ``not a tool change`` or ``unknown
    change``. A fault this process has not registered reads as ``unknown change``, a fault of
    the agent's own included until its module is imported, though ``conditioned`` leaves such a
    one to the first call."""

    finding: int
    hunt: str
    condition: str
    cases: tuple[str, ...]
    judged_by: str
    case: str
    seed: int | None
    seed_from: str | None
    pinnable: bool
    why_not: str | None


def _unreadable(path: Path, what: str, cause: BaseException | None = None) -> ReapplyError:
    refusal = ReapplyError(f"the finding at {path} {what}", reason="unknown finding")
    refusal.__cause__ = cause
    return refusal


def _why_unread(wrong: OSError | ValueError) -> str:
    """Why a file could not be read, in the system's words and without the path. The error for
    bytes that are not UTF-8 quotes one of them, so for those it is the line they are on."""
    if isinstance(wrong, UnicodeDecodeError):
        line = wrong.object.count(b"\n", 0, wrong.start) + 1
        return f"line {line} is not text in UTF-8"
    if isinstance(wrong, OSError):
        return wrong.strerror or type(wrong).__name__
    return str(wrong)


def _finding_fields(path: Path) -> tuple[int, str, str, tuple[str, ...], str, str]:
    """The six fields ``chosen`` reads of a finding file: number, hunt, condition, cases, arm
    and judged_by. Any other key is passed over. Each is held to what Break writes there: a
    number from 1, a hunt's name, an arm that is one plain name beginning with that hunt's, case
    ids that are not empty and not repeated, and a judged_by that is not empty."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise _unreadable(path, "is not there: there is no such file") from None
    except (OSError, ValueError) as wrong:
        raise _unreadable(path, f"could not be read ({_why_unread(wrong)})", wrong) from wrong
    try:
        held = tomllib.loads(text)
    except tomllib.TOMLDecodeError as wrong:
        place = _TOML_PLACE.search(str(wrong))
        raise _unreadable(path, "is not TOML" if place is None else f"is not TOML {place.group()}",
                          wrong) from wrong
    except (ValueError, RecursionError) as wrong:
        raise _unreadable(path, "holds a number too long to read, or lists nested too deep",
                          wrong) from wrong
    if held.get("schema") != _FINDING_SCHEMA:
        raise _unreadable(path, f"is not a {_FINDING_SCHEMA} file: its schema is "
                                f"{_shown(held.get('schema'))}")
    for key in ("hunt", "condition", "arm", "judged_by"):
        if not isinstance(held.get(key), str):
            raise _unreadable(path, f"has no {key} that is text")
    number, cases = held.get("number"), held.get("cases")
    if isinstance(number, bool) or not isinstance(number, int):
        raise _unreadable(path, "has no number that is a whole number")
    if number > _LONGEST:
        raise _unreadable(path, "has a number too long to be a finding's")
    if number < 1:
        raise _unreadable(path, f"has the number {_shown(number)}, and findings are numbered "
                                "from 1")
    if not isinstance(cases, list) or not cases or not all(isinstance(c, str) for c in cases):
        raise _unreadable(path, "has no cases that are a list of at least one id")
    if not all(cases) or len(set(cases)) != len(cases):
        raise _unreadable(path, "has cases with an empty id, or with one id twice")
    for key, names in (("hunt", _HUNT_NAME), ("arm", _RUN_NAME)):
        if names.fullmatch(held[key]) is None:
            raise _unreadable(path, f"has a {key} that is not one plain name: letters, digits, "
                                    '".", "_" and "-", starting with a letter or a digit')
    if not held["arm"].startswith(f"{held['hunt']}-") or held["arm"] == f"{held['hunt']}-":
        raise _unreadable(path, f'has the arm "{held["arm"]}", which is not one of its hunt, '
                                f'"{held["hunt"]}"')
    if not held["judged_by"]:
        raise _unreadable(path, "has a judged_by that is empty")
    return number, held["hunt"], held["condition"], tuple(cases), held["arm"], held["judged_by"]


def _beside_its_hunt(path: Path, number: int, hunt: str) -> Path | None:
    """The hunt's folder, when the file is a hunt's own ``findings/<n>.toml`` and the
    ``hunt.json`` beside that folder reads as the hunt the finding names; else ``None``. A
    relative path is read from the folder the process runs in."""
    path = Path(os.path.abspath(path))
    if path.name != f"{number}.toml" or path.parent.name != "findings":
        return None
    folder = path.parent.parent
    try:
        about = json.loads((folder / "hunt.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    if (not isinstance(about, dict) or about.get("schema") != _HUNT_SCHEMA
            or about.get("name") != hunt):
        return None
    return folder


def _leads_outside(folder: Path, where: Path, arm: str) -> bool:
    """Whether the store, or a part of the arm's run in it, is a link out of the hunt's folder. A
    hunt's folder that is itself reached by a link is where that link leads."""
    inside = Path(os.path.realpath(folder))
    parts = [where, where / arm]
    for at, folders, files in os.walk(where / arm):
        parts += [Path(at) / name for name in (*folders, *files)]
    return not all(Path(os.path.realpath(part)).is_relative_to(inside) for part in parts)


def _arm_rows(path: Path, folder: Path, hunt: str, arm: str) -> list[tuple[str, int, str | None]]:
    """The confirm arm's stored rows, in the store's order, each as its case, its seed and its
    outcome (``None`` for a row that was not counted). A store that holds no run for the arm
    has none: a hunt with no store yet, or a store with nothing at the arm's place. A store
    that is there and cannot be read is refused: one that is not a folder, or an arm whose
    place holds no run Prove's store reads. So is one that leads outside the hunt's folder, and
    a run whose rows another hunt stored."""
    where = folder / "store"
    if not os.path.lexists(where):
        return []
    if _leads_outside(folder, where, arm):
        raise _unreadable(path, f"has its hunt beside it, and the store there, {where}, leads "
                                "outside the hunt's folder, so it is not read")
    try:
        if not where.is_dir():
            raise NotADirectoryError(f"{where} is not a folder")
        if not os.path.lexists(where / arm):
            return []
        store = importlib.import_module("poisson_prove.store").Store(where)
        if arm not in store.runs():
            raise FileNotFoundError(f"{where / arm} holds no manifest.json")
        if not store.count(arm):
            return []
        rows = []
        for row in store.read(arm).to_dict("records"):
            record = records.RunRecord.from_dict(row["meta"][records.META_KEY])
            if record.hunt != hunt:
                raise ValueError(f'the run was stored by the hunt {_shown(record.hunt)}, not '
                                 f'"{hunt}"')
            outcome = row["outcome"]
            rows.append((record.case, int(row["seed"]),
                         outcome if isinstance(outcome, str) else None))
        return rows
    except Exception as wrong:
        raise _unreadable(path, f"has its hunt beside it, and the store there, {where}, could "
                                f'not be read for the run "{arm}", so no seed can be given',
                          wrong) from wrong


def chosen(finding: str | os.PathLike[str], *, case: str | None = None) -> Chosen:
    """Which case and seed the finding in the file ``finding`` is replayed on, with nothing run.

    The case and the seed are the ones ``replay`` picks. With no ``case`` given: the first of
    the finding's cases with the most failed runs in its confirm arm, on the seed of that
    case's first failed run; or, with no failed run there, the finding's first case on the seed
    of its first run. With a ``case`` given: that case, on the seed of its first run, failed or
    not. Where the arm holds no run to take a seed from, ``seed`` is ``None``.

    The arm is read from the hunt's store when the file is a hunt's own
    ``<hunt folder>/findings/<n>.toml`` and the ``hunt.json`` beside it names the finding's
    hunt. A file anywhere else is a finding file alone: it carries no seed, so ``seed`` is
    ``None`` and the caller picks one.

    Refused, each a ``ReapplyError``: a file that is missing, is not TOML, has another schema,
    or lacks or mistypes a field read here, or holds in one a value that fails its check, and
    a hunt's store that cannot be read (``unknown finding``); a ``case`` that is
    not one of the finding's (``unknown case``). A key the file holds that is not read here is
    passed over. Nothing is run, no agent and no settings file is loaded, and nothing is
    written."""
    try:
        path = Path(finding)
    except TypeError:
        raise ReapplyError(f"a finding is given by its file's path, not {_shown(finding)}",
                           reason="unknown finding") from None
    number, hunt, condition, cases, arm, judged_by = _finding_fields(path)
    if case is not None and case not in cases:
        listed = ", ".join(f'"{one}"' for one in cases)
        raise ReapplyError(f"finding {number} has no case {_shown(case)}: its cases are "
                           f"{listed}", reason="unknown case")

    picked, seed, seed_from = (cases[0] if case is None else case), None, None
    folder = _beside_its_hunt(path, number, hunt)
    if folder is not None:
        by_case: dict[str, list[tuple[int, str | None]]] = {ident: [] for ident in cases}
        for ident, row_seed, outcome in _arm_rows(path, folder, hunt, arm):
            by_case.setdefault(ident, []).append((row_seed, outcome))
        if case is None:
            failed = {ident: [row for row in by_case[ident] if row[1] == "failed"]
                      for ident in cases}
            most = max(len(rows) for rows in failed.values())
            picked = next(ident for ident in cases if len(failed[ident]) == most)
            pool, seed_from = ((failed[picked], "first failed run") if failed[picked]
                               else (by_case[picked], "first run"))
        else:
            pool, seed_from = by_case[case], "first run"
        seed, seed_from = (pool[0][0], seed_from) if pool else (None, None)

    reason, _, kinds = _judged(condition)
    why_not = "unknown change" if reason is None and _WAITS in kinds else reason
    return Chosen(finding=number, hunt=hunt, condition=condition, cases=cases,
                  judged_by=judged_by, case=picked, seed=seed, seed_from=seed_from,
                  pinnable=why_not is None, why_not=why_not)
