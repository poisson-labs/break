"""A mix of conditions: how often each state of the world is met when a request arrives.

A **mix** gives each condition a weight, and a condition's share is its weight over the sum of
them all. ``"no change"`` is a condition like any other. A team writes its own mix in a small TOML
file::

    schema = "poisson_break.distribution/1"
    name = "checkout traffic, November"

    [weights]
    "no change"                   = 94.0
    "tool:lookup_order#1=timeout" = 3.0
    "input:typos"                 = 0.4

A weight is how often the world is in that state when a request arrives, whether or not that
request would have touched what is wrong. It is not a count of requests seen to fail.

**Reading a file.** ``load`` reads one from disk and ``loads`` reads its text. Everything is checked
before anything is run, and what is wrong is a ``MixError``: one line that names the key.

- ``schema`` is needed, and is the text above. ``name`` is a label for people: one line of 1 to 80
  characters with no ``"`` and no control character, so it can stand in a printed sentence as it
  is. With none, the label is the file's own name.
- A weight is a whole number or a decimal, above 0 and at most 10^15, with at most 12 decimal
  places. It is read as the exact decimal that is written, never as a binary fraction. A condition
  that is never met is left out.
- A condition is read by the catalogue and held to the settings, as one a search proposes is. Two
  keys that are one condition are refused. Two conditions that act alike under different names
  (``tool:a#1-2=error``, and ``tool:a#1=error + tool:a#2=error``) are two.
- One condition holds at most one by-rate change on a tool: two would be decided by the same draw,
  so they would never be independent.
- A file counted from traces says so in a ``[source]`` table of six keys: ``kind``, ``tool``,
  ``version``, ``document``, ``inputs`` and ``rule``. They are carried as written. The one rule,
  ``share_when_called``, counts calls, and how much of the time a tool is flaky is not a count of
  calls, so such a file holds no by-rate change.

**The document and its id.** A mix is kept as one document of plain data, and its ``id`` is the
SHA-256 of ``canonical_text``: the conditions and their weights, reduced to whole numbers with no
common divisor, and the catalogue's number. Two files that give every condition the same share have
one id, whatever they are called, whatever order they are in and wherever their weights came from.
The id does not cover the cases, the agent, the checks, the stand-ins, the tools' own lines in the
settings, or a fault registered from outside this package.

``default`` is Break's own mix, for when none is declared: every single change the settings allow,
each as likely as the next, and never ``"no change"``. It is a stress mix and not anybody's traffic,
and it moves with the settings.

**What a name does.** ``CATALOGUE_VERSION`` is the number of what the catalogue's names do to an
agent. It goes up when anything an agent can read or meet from a name that is already there
changes: a fault's error or its words, a planted text, a delay, a returned value, the calls a
by-rate change lands on, what a call number counts, or how a name is written. It does not go up
when a name is added, or when the words of Break's own screens and refusals change.

``changes_digest`` names a condition by its changes, not by its name: the same digest for the same
changes, in any order, whether or not they landed. It is how a stored run finds its condition in a
mix.

**A stored run's share.** Every hunt keeps the mix that was in force when it was made, whole, in
its ``hunt.json``. ``distribution_of`` hands it back, and ``base_probability`` says how often a
stored run's condition is met under it: its weight over the total, or that the mix does not hold it,
or that the hunt has no mix. The last two are not a share of nought, and are never given as one. The
answer also says, in one of ``PROBABILITY_KINDS``, what the probability in the run's own record is,
which is another number: how the run came to be made.

**The draw.** A rate runs one case under one condition for each draw. ``draw`` says which: the
condition by its weight, and the case with an equal chance for each, the two apart from each other.
Both come from a hash of the seed, the rate's number and the draw's own number, so a draw is the
same on every machine and does not move with any other draw, with how many are planned, or with
what a run came to. ``plan`` lists the draws a rate makes. A pair that is drawn again is run again
and counted again: leaving it out would bias the rate.

**What a rate says.** ``statement`` gives the numbers of a rate that has ended and ``sentence`` the
one line it prints, which names the mix, the first 12 characters of its id and the count of cases,
so it stands alone when it is copied. The rate is failed runs over counted runs, with no weights,
since the draws came from the mix itself. The range is Prove's Wilson interval, at the level Prove
gives; nothing here works one out.

- With fewer than five failures there is no low end and no percentage, and with fewer than five
  passes no high end and no percentage: the line gives the one end it can.
- A run that was not counted is read both ways: as a pass for the low end, and as a failure for the
  high one. With more than a tenth of the planned draws not counted there is no rate.
- Runs the agent ended as ``failed`` and that were counted as no failure are said to be that, before
  the number.
- An end is printed to a tenth of a percent, the low one rounded down and the high one up, so the
  printed range is never narrower than Prove's.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tomllib
import unicodedata
from bisect import bisect_right
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal, InvalidOperation
from itertools import accumulate
from pathlib import Path, PurePath
from typing import Any, Final

from poisson_prove.stats import wilson

from poisson_break.changes import (
    _JOIN,
    Change,
    ChangeError,
    Condition,
    _parse_one,
    parse,
    pieces,
)
from poisson_break.changes import name as _name_of
from poisson_break.records import RunRecord
from poisson_break.search import Allowed, _is_off, _outside
from poisson_break.settings import (
    SettingsError,
    _file_text,
    _has_surrogate,
    _key_text,
    _nearest,
    _not_toml,
    _quoted,
)

__all__ = [
    "SCHEMA",
    "CATALOGUE_VERSION",
    "MixError",
    "load",
    "loads",
    "default",
    "canonical_text",
    "changes_digest",
    "PROBABILITY_KINDS",
    "BaseProbability",
    "base_probability",
    "distribution_of",
    "draw",
    "plan",
    "statement",
    "sentence",
]

SCHEMA = "poisson_break.distribution/1"
"""The published shape's name: the first key of a mix file and of the document made from it."""

CATALOGUE_VERSION = 1
"""The number of what the catalogue's names do to an agent. Raise it when a name that is already
there comes to do anything else."""

_CHANGES_SCHEMA = "poisson_break.changes/1"
_CHANGE_KEYS = ("surface", "tool", "fault", "call")

_NO_CHANGE = "no change"
"""How a mix file writes the condition that changes nothing. The empty name is the same."""

_KEYS = ("schema", "name", "weights", "source")
_SOURCE_KEYS = ("kind", "tool", "version", "document", "inputs", "rule")
_TRACES = "traces"
_RULE = "share_when_called"

_MOST_CONDITIONS = 10_000
_LONGEST_NAME = 80
_MOST = 10**15
"""The largest weight, and the most requests a source may say it counted."""
_PLACES = 12
"""The most decimal places a weight may have."""

_FEWEST = 5
"""The fewest failures a low end is given on, and the fewest passes a high end is."""

_LONG = 300
"""The longest condition a refusal shows whole. A longer one is shown cut, and no nearest name is
looked for: that takes time by the square of the length, and minutes for a very long name."""

_LATER_SCHEMA = re.compile(re.escape(SCHEMA.rpartition("/")[0]) + r"/[1-9][0-9]*")
_LONG_NUMBER = re.compile(r"\s*=\s*[+-]?[0-9][0-9_]{99,}")

_LINES_TRIED = 16
"""How many lines that read alone as a key with a number too long are tried as the one that
stopped the file's reading. Each try reads the file down to that line."""


class MixError(ValueError):
    """A mix that is refused: one line, naming the key at fault where there is one."""

    def __init__(self, message: str) -> None:
        super().__init__(" ".join(message.split()))


# ---------------------------------------------------------------------------
# reading a mix file
# ---------------------------------------------------------------------------


def load(path: str | os.PathLike[str], *, allowed: Allowed, file: str | None = None
         ) -> dict[str, Any]:
    """The mix a file on disk holds, checked as ``loads`` checks it. ``file`` is the file's name as
    the settings write it, and the path itself when none is given. A file that is not there, cannot
    be read or is not text in UTF-8 is refused with ``MixError`` too."""
    try:
        text, _ = _file_text(path, "mix file", plain=False)
    except SettingsError as wrong:
        raise MixError(str(wrong)) from None
    except ValueError:
        raise MixError(f"{_quoted(str(path))} is not a path a file can have") from None
    return loads(text, file=str(path) if file is None else file, allowed=allowed)


def loads(text: str, *, file: str, allowed: Allowed) -> dict[str, Any]:
    """The mix a file's text holds, as one document of plain data. ``file`` is the file's name as
    the settings write it, and ``allowed`` is what the settings let a run change. Refused with
    ``MixError``, before any run, when anything in it is not as a mix file is written.

    The document holds ``schema``, ``id``, ``catalogue`` (the catalogue's number), ``over`` and
    ``cases`` (what a share is over, and how a case is picked: one value each today), ``kind``
    (``declared``, or ``default`` for Break's own mix), ``name`` (the label), ``file``, ``total``,
    ``entries`` and ``sources``. An entry is a condition's canonical name (empty for no change),
    its reduced weight, the digest of its changes, and where the weight came from. Weights and
    their total are whole numbers written as text. The entries are in the order of their names,
    whatever order the file has them in."""
    held = _toml(text)
    schema = held.get("schema")
    if schema != SCHEMA:
        if isinstance(schema, str) and _LATER_SCHEMA.fullmatch(schema):
            raise MixError(f'schema is {_said(schema)}, which a newer version of Break writes: '
                           f'this one reads "{SCHEMA}"')
        wrong = "missing" if schema is None else "not a mix file's"
        raise MixError(f'schema is {wrong}: a mix file starts with schema = "{SCHEMA}"')
    _nothing_unknown(held, _KEYS, "")
    label = _label(held["name"] if "name" in held else PurePath(file).name, given="name" in held)
    source = _source(held["source"]) if "source" in held else {"kind": "declared"}
    return _document(_weights(held.get("weights"), allowed, counted=source["kind"] == _TRACES),
                     kind="declared", name=label, file=file, source=source)


def _exact(written: str) -> Decimal:
    """A number as the exact decimal it is written as. One whose exponent is past what a decimal
    can hold is not a number here."""
    try:
        return Decimal(written)
    except InvalidOperation:
        return Decimal("nan")


def _toml(text: str) -> dict[str, Any]:
    if not isinstance(text, str):
        raise TypeError(f"loads takes the text of a mix file, not {type(text).__name__}")
    if _has_surrogate(text):
        raise MixError("the mix holds a character that is not text")
    try:
        return tomllib.loads(text, parse_float=_exact)
    except tomllib.TOMLDecodeError as wrong:
        raise MixError(str(_not_toml(text, wrong))) from None
    except RecursionError:
        raise MixError("the mix nests lists or tables too deeply to be read") from None
    except ValueError:
        raise MixError(f"{_too_long(text)} is a whole number of too many digits to be read"
                       ) from None


def _too_long(text: str) -> str:
    """The key whose whole number has more digits than Python reads, which its TOML reader raises
    as a plain ``ValueError`` that says nothing of where. Each line is read alone, and one that
    reads as such a key may be a line of a string: it is the key only if the file, read down to
    that line, stops at the number. No more than a few such lines are tried."""
    lines = text.splitlines()
    tried = 0
    for number, line in enumerate(lines, 1):
        try:
            tomllib.loads(line)
        except (tomllib.TOMLDecodeError, RecursionError):  # a line of a string, read alone
            continue
        except ValueError:
            if tried == _LINES_TRIED:
                break
            tried += 1
            if _stops_at_a_number("\n".join(lines[:number])):
                key = _LONG_NUMBER.split(line)[0].strip()
                return f"{key[:_LONG]} on line {number}"
    return "a value"


def _stops_at_a_number(text: str) -> bool:
    try:
        tomllib.loads(text)
    except (tomllib.TOMLDecodeError, RecursionError):
        return False
    except ValueError:
        return True
    return False


def _nothing_unknown(table: Mapping[str, Any], known: tuple[str, ...], under: str) -> None:
    for key in table:
        if key not in known:
            near = _nearest(key, ((word, under + word) for word in known))
            nearest = "" if near is None else f"; the nearest is {near}"
            raise MixError(f"{under}{_key_text(key[:_LONG])} is not a key of a mix file{nearest}")


def _label(name: object, *, given: bool) -> str:
    """A name that can stand between quotes in a printed sentence, or a refusal. A character of
    Unicode's format class is refused: none is seen, and one that sets direction prints the rest
    of the rate's line backwards."""
    if not isinstance(name, str):
        why = "is not text"
    elif not name:
        why = "is empty"
    elif len(name) > _LONGEST_NAME:
        why = f"is {len(name)} characters long, and {_LONGEST_NAME} is the most"
    elif name.splitlines() != [name]:
        why = "is more than one line"
    elif '"' in name:
        why = 'holds a "'
    elif any(ord(char) < 0x20 or 0x7F <= ord(char) < 0xA0 for char in name):
        why = "holds a control character"
    elif not name.strip():
        why = "is blank"
    elif any(unicodedata.category(char) == "Cf" for char in name):
        unseen = next(char for char in name if unicodedata.category(char) == "Cf")
        why = (f"holds U+{ord(unseen):04X}, a character that is not seen and formats the text or "
               "sets its direction")
    else:
        return name
    raise MixError(f"name {why}" if given else
                   f"name is missing, and the file's own name {why}: give the mix a name")


def _source(held: object) -> dict[str, Any]:
    """The ``[source]`` table, checked and carried as written, in its own order of keys."""
    if not isinstance(held, Mapping):
        raise MixError("source is not a table")
    _nothing_unknown(held, _SOURCE_KEYS, "source.")
    for key in _SOURCE_KEYS:
        if key not in held:
            raise MixError(f"source.{key} is missing: a source has {', '.join(_SOURCE_KEYS)}")
        value = held[key]
        if key == "inputs":
            if isinstance(value, bool) or not isinstance(value, int) or not 0 < value <= _MOST:
                raise MixError("source.inputs is not a whole number of requests, from 1 to "
                               f"{_MOST}")
        elif not isinstance(value, str):
            raise MixError(f"source.{key} is not text")
    for key, only in (("kind", _TRACES), ("rule", _RULE)):
        if held[key] != only:
            raise MixError(f'source.{key} is not "{only}", the one {key} this version of Break '
                           "reads")
    return {key: held[key] for key in _SOURCE_KEYS}


def _weights(held: object, on: Allowed, *, counted: bool) -> list[tuple[Condition, int]]:
    """Each condition of ``[weights]`` with its weight, in units of the last decimal place a weight
    may have. ``counted`` says the weights were counted from traces."""
    if not isinstance(held, Mapping) or not held:
        raise MixError("weights is not a table of one condition or more, each with its weight")
    if len(held) > _MOST_CONDITIONS:
        raise MixError(f"weights holds {len(held)} conditions, and {_MOST_CONDITIONS} is the most")
    read: list[tuple[Condition, int]] = []
    keys: dict[str, str] = {}
    for key, written in held.items():
        condition = _condition(key, on)
        name = _name_of(condition)
        if name in keys:
            raise MixError(f"{_said(keys[name])} and {_said(key)} are one condition: give it one "
                           "weight")
        keys[name] = key
        by_rate = [change.tool for change in condition.changes
                   if change.surface == "tool" and (change.call or "").startswith("~")]
        for tool in by_rate:
            if by_rate.count(tool) > 1:
                raise MixError(f'{_said(key)} holds two by-rate changes on the tool "{tool}": one '
                               "draw would decide both, so they would never be independent")
        _can_hold_together(key, condition)
        if by_rate and counted:
            raise MixError(f"{_said(key)} is by rate, which source.rule does not cover: how much "
                           "of the time a tool is flaky is not a count of calls")
        read.append((condition, _weight(key, written)))
    return read


def _can_hold_together(key: str, condition: Condition) -> None:
    """Refuse a condition two of whose changes cannot both hold in one run: two that can fall on
    the same call of one tool, where only the first would land, and two values of one setting,
    where the request is handed the last."""
    on_tools = [change for change in condition.changes if change.surface == "tool"]
    for at, one in enumerate(on_tools):
        for other in on_tools[at + 1:]:
            if one.tool == other.tool and _meet(one.call, other.call):
                raise MixError(f"{_said(key)} holds two changes that can fall on the same call of "
                               f"the tool {_quoted(one.tool or '')}: only the first would land "
                               "there")
    settings = [change.tool or "" for change in condition.changes if change.surface == "env"]
    for setting in settings:
        if settings.count(setting) > 1:
            raise MixError(f"{_said(key)} holds two values of the setting {_quoted(setting)}: a "
                           "request is handed one")


def _meet(one: str | None, other: str | None) -> bool:
    """Whether two changes on one tool, written at these positions, can fall on the same call. A
    change on every call and a by-rate change can fall on any."""
    (first, last), (start, end) = _calls(one), _calls(other)
    return (end is None or first <= end) and (last is None or start <= last)


def _calls(position: str | None) -> tuple[int, int | None]:
    """The first and the last call a position can reach; no last for every call or a rate."""
    if position is None or position == "#*" or position.startswith("~"):
        return 1, None
    first, _, last = position[1:].partition("-")
    return int(first), int(last or first)


def _written_twice(key: str, on: Allowed) -> str | None:
    """The first change a key writes twice, by its name: reading the key keeps one of them, so the
    file would say two changes where a run has one."""
    try:
        written = [_parse_one(piece, on.env) for piece in pieces(key)]
    except ChangeError:
        written = [_parse_one(piece, on.env) for piece in key.split(_JOIN)]
    names = [_name_of(change) for change in written]
    return next((name for at, name in enumerate(names) if name in names[:at]), None)


def _condition(key: str, on: Allowed) -> Condition:
    """The condition a key names, held to the settings, or a refusal that names the key."""
    if key in ("", _NO_CHANGE):
        return Condition(changes=())
    try:
        if len(key) > _LONG:
            for piece in pieces(key):
                _parse_one(piece, on.env)
        condition = parse(key, env=on.env)
        twice = _written_twice(key, on) if _JOIN in key else None
    except ChangeError as wrong:
        why = str(wrong) if len(key) <= _LONG else "the catalogue cannot read it"
        raise MixError(why if key in why else f"{_said(key)}: {why}") from None
    except ValueError:  # a call or a turn of more digits than Python reads
        raise MixError(f"{_said(key)} holds a number of too many digits to be read") from None
    if twice is not None:
        raise MixError(f"{_said(key)} holds {_said(twice)} twice: write a change once in a "
                       "condition")
    trouble = _outside(condition, on, whole=True)
    if trouble is None:
        return condition
    change, why = trouble
    if len(why) > _LONG:  # a call number of very many digits, written out
        why = f"its call is past the settings' max_call of {on.max_call}"
    holds = "" if change == key else f"{_said(key)} holds "
    raise MixError(f"{holds}{_said(change)}, which is outside what the settings allow: {why}")


def _said(key: str) -> str:
    """Text of the file as a refusal shows it: as it is written, cut where it is very long."""
    return _quoted(key if len(key) <= _LONG else key[:60] + "…")


def _weight(key: str, written: object) -> int:
    """A weight in units of the last decimal place it may have, so that it is a whole number, or a
    refusal that names the key. Nothing here rounds."""
    if isinstance(written, bool) or not isinstance(written, int | Decimal):
        why = "is not a number"
    elif isinstance(written, Decimal) and not written.is_finite():
        why = "is not a number Break can read"
    elif written <= 0:
        why = "is not above 0: leave out a condition that is never met"
    elif written > _MOST:
        why = f"is above {_MOST}"
    else:
        _, digits, exponent = Decimal(written).as_tuple()
        assert isinstance(exponent, int)  # it is a word only for a number that is not finite
        kept = "".join(map(str, digits)).rstrip("0")
        places = -(exponent + len(digits) - len(kept))
        if places <= _PLACES:
            return int(kept + "0" * (_PLACES - places))
        why = f"has more than {_PLACES} decimal places"
    raise MixError(f"the weight of {_said(key)} {why}")


# ---------------------------------------------------------------------------
# the digest of a condition's changes
# ---------------------------------------------------------------------------


def changes_digest(changes: Sequence[Mapping[str, object]]) -> str:
    """The SHA-256, in lower-case hex, of what a condition changes. ``changes`` is the list a run's
    record holds under ``condition``: one mapping for each change. Its surface, tool, fault and
    call are read; whether the change landed, and on which call, is passed over. A change written
    twice counts once, the order does not matter, and no change is the empty list.

    Anything else is a ``TypeError``: a condition's name, a list of texts, a mapping without one
    of the four, or one of the four that is neither text nor ``None``."""
    if isinstance(changes, str | bytes) or not isinstance(changes, Sequence):
        raise TypeError("changes are the list a run's record holds, not "
                        f"{type(changes).__name__}")
    held: dict[str, list[object]] = {}
    for change in changes:
        if not isinstance(change, Mapping) or not all(key in change for key in _CHANGE_KEYS):
            raise TypeError("a change is a mapping with surface, tool, fault and call, as a run's "
                            "record holds one")
        four = [change[key] for key in _CHANGE_KEYS]
        if not all(value is None or isinstance(value, str) for value in four):
            raise TypeError("a change's surface, tool, fault and call are each text or None")
        held[_ascii_json(four)] = four
    return _sha256(_ascii_json({"changes": [held[text] for text in sorted(held)],
                                "schema": _CHANGES_SCHEMA}))


def _ascii_json(value: object) -> str:
    """The one JSON text of a value: keys sorted, no space outside a string, and every character
    past ASCII as its escape."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("ascii")).hexdigest()


# ---------------------------------------------------------------------------
# the document
# ---------------------------------------------------------------------------


def default(allowed: Allowed) -> dict[str, Any]:
    """Break's own mix, as the same document: a weight of 1 for every single change the settings
    allow, which is each fault on each call of each tool it can land on up to ``max_call``, each
    input operator, and each listed value of each setting. It holds no pair and no "no change", and
    has no name and no file. Settings that let Break change nothing are refused with ``MixError``:
    there is nothing to draw from."""
    singles = [Change(surface="tool", tool=tool, fault=fault, call=f"#{call}")
               for tool, faults in allowed.tools.items() for fault in faults
               for call in range(1, allowed.max_call + 1)]
    singles += [Change(surface="input", tool=None, fault=word, call=None)
                for word in allowed.inputs]
    singles += [Change(surface="env", tool=setting, fault=value, call=None)
                for setting, values in allowed.env.items() for value in values]
    if not singles:
        raise MixError("there is nothing to draw from: the settings let Break change nothing")
    return _document([(Condition(changes=(change,)), 1) for change in singles],
                     kind="default", name=None, file=None, source={"kind": "default"})


def canonical_text(document: Mapping[str, Any]) -> str:
    """The exact text a document's id is the SHA-256 of: ASCII, one line of JSON with its keys
    sorted and no space outside a string. It holds the catalogue's number, what a share is over, how
    a case is picked, the schema, and each condition's name with its weight as text.

    The entries stand as the document has them, which is the order a draw walks them in: a document
    whose entries were moved gives another text, and no longer the one its id names."""
    return _ascii_json({
        "cases": document["cases"],
        "catalogue": document["catalogue"],
        "entries": [[entry["condition"], entry["weight"]] for entry in document["entries"]],
        "over": document["over"],
        "schema": document["schema"],
    })


def _document(weights: Iterable[tuple[Condition, int]], *, kind: str, name: str | None,
              file: str | None, source: Mapping[str, Any]) -> dict[str, Any]:
    """The one document of a mix, from its conditions and their weights as whole numbers."""
    named = {_name_of(condition): (condition, weight) for condition, weight in weights}
    shared = math.gcd(*(weight for _, weight in named.values()))
    document = {
        "schema": SCHEMA,
        "id": "",
        "catalogue": CATALOGUE_VERSION,
        "over": "condition",
        "cases": "uniform",
        "kind": kind,
        "name": name,
        "file": file,
        "total": str(sum(weight for _, weight in named.values()) // shared),
        "entries": [{"condition": text, "weight": str(weight // shared),
                     "changes": changes_digest([asdict(change) for change in condition.changes]),
                     "source": source["kind"]} for text, (condition, weight) in sorted(
                         named.items(), key=lambda one: one[0])],
        "sources": [dict(source)],
    }
    document["id"] = _sha256(canonical_text(document))
    return document


# ---------------------------------------------------------------------------
# a stored run's share of its hunt's mix
# ---------------------------------------------------------------------------

PROBABILITY_KINDS: Final = ("each_draw", "first_draw_no_repeats", "fixed_order", "adaptive_step",
                            "strategy_own", "not_drawn")
"""What ``selection.probability`` is in an arm's rows, as the arm's line of ``hunt.json`` says it.

- ``each_draw``: the condition's share of the mix, on each draw of a rate.
- ``first_draw_no_repeats``: one over the size of the space ``random`` draws from, the chance of a
  first draw; it does not draw a condition twice.
- ``fixed_order``: 1, since ``screen`` draws nothing.
- ``adaptive_step``: the chance ``adaptive`` gave the condition at that step, after what it had
  seen.
- ``strategy_own``: whatever a strategy from outside logged.
- ``not_drawn``: 1, since a control, a shrink, a confirm stage, its reference and a recheck run what
  they are told to."""


@dataclass(frozen=True, kw_only=True)
class BaseProbability:
    """How often a stored run's condition is met under its hunt's mix.

    ``state`` is ``in_mix``, with the condition's reduced ``weight`` and the mix's ``total``, whole
    numbers whose quotient is the share; ``not_in_mix``, where the hunt's mix does not hold the
    condition; or ``no_mix``, where the hunt holds none, because an older Break made it or there
    was nothing to vary. ``weight`` and ``total`` are ``None`` in the last two: neither is a share
    of nought. ``distribution`` is the mix's id and ``kind`` whether it was ``declared`` or is
    Break's ``default``, both ``None`` with ``no_mix``. ``probability_kind`` is the word of
    ``PROBABILITY_KINDS`` for the probability the run's record holds, by the strategy that drew the
    run, or ``None`` for a run in an arm an older Break made."""

    state: str
    weight: int | None
    total: int | None
    distribution: str | None
    kind: str | None
    probability_kind: str | None


def distribution_of(hunt: str | os.PathLike[str]) -> dict[str, Any] | None:
    """The mix a hunt keeps, as the document it was made with, or ``None`` for a hunt that has
    none. ``hunt`` is the hunt's folder. A folder that holds no hunt is a ``ValueError``."""
    held = _hunt_file(hunt).get("distribution")
    return held if isinstance(held, dict) else None


def base_probability(record: Any, hunt: str | os.PathLike[str]) -> BaseProbability:
    """How often the condition of a stored run is met under its hunt's mix. ``record`` is the run's
    record, as the mapping its row holds under ``poisson_break`` or as a ``RunRecord``, and ``hunt``
    the hunt's folder.

    The condition is found by what it changes (``changes_digest``) and never by its name. The
    hunt's settings are those it was made with and each it ran under since, so every row it stored
    is answered. A record that is not this hunt's is refused with a ``ValueError`` of one line: one
    with a part missing, one of another hunt, of a case or an arm the hunt does not hold or of
    another stage than its arm, and one with a change on a tool that none of the hunt's settings
    list or that each has ``off``, or on a setting or a value none of them lists. It is never
    answered as a condition that is not in the mix.

    ``probability_kind`` is that of the strategy that drew the row, whichever the hunt was under
    when the arm was begun."""
    from poisson_break.hunt import _probability_kind

    held = _hunt_file(hunt)
    told = record if isinstance(record, RunRecord) else RunRecord.from_dict(_unnamed(record))
    name = _quoted(str(held["name"]))
    if told.hunt != held["name"]:
        raise ValueError(f"the record is of the hunt {_quoted(told.hunt)}, and this folder holds "
                         f"{name}")
    line = held["arms"].get(told.arm)
    if line is None:
        raise ValueError(f"the hunt {name} holds no arm {_quoted(told.arm)}")
    if told.stage != line["stage"]:
        raise ValueError(f"the record is of the stage {_quoted(told.stage)}, and the arm "
                         f"{_quoted(told.arm)} is of {_quoted(str(line['stage']))}")
    if told.case not in held["cases"]:
        raise ValueError(f"the hunt {name} holds no case {_quoted(told.case)}")
    tools, env = _ran_under(held)
    for change in told.condition.changes:
        if change.surface == "tool" and change.tool not in tools:
            raise ValueError(f"the record changes the tool {_quoted(str(change.tool))}, which "
                             f"the settings of the hunt {name} do not list, or have off")
        if change.surface == "env" and change.fault not in env.get(str(change.tool), ()):
            raise ValueError(f"the record has the setting {_quoted(str(change.tool))} at "
                             f"{_quoted(change.fault)}, which the settings of the hunt {name} do "
                             "not vary")
    # an arm an older Break made holds no word for it, and its rows get none
    word = (_probability_kind(told.stage, told.selection.strategy)
            if line.get("probability_kind") is not None else None)
    mix = held.get("distribution")
    if mix is None:
        return BaseProbability(state="no_mix", weight=None, total=None, distribution=None,
                               kind=None, probability_kind=word)
    digest = changes_digest([change.to_dict() for change in told.condition.changes])
    entry = next((one for one in mix["entries"] if one["changes"] == digest), None)
    return BaseProbability(state="not_in_mix" if entry is None else "in_mix",
                           weight=None if entry is None else int(entry["weight"]),
                           total=None if entry is None else int(mix["total"]),
                           distribution=mix["id"], kind=mix["kind"], probability_kind=word)


def _unnamed(record: Any) -> Any:
    """A run's record as a mapping, with a stand-in for the name of its condition, which may have
    been blanked and is not read: the condition is its changes."""
    condition = record.get("condition") if isinstance(record, Mapping) else None
    if not isinstance(condition, Mapping) or "name" not in condition:
        return record
    return {**record, "condition": {**condition, "name": "-" if condition.get("changes") else ""}}


def _ran_under(held: Mapping[str, Any]) -> tuple[set[str], dict[str, set[str]]]:
    """What a hunt's file says it was made or later run under: the tools some settings of it had
    in a class that is changed, and the values some settings of it varied each setting over, as a
    condition writes them."""
    tools: set[str] = set()
    env: dict[str, set[str]] = {}
    later = held.get("later_settings", ())
    for settings in (held["settings"], *(one["settings"] for one in later)):
        tools.update(tool for tool, kind in settings.get("tools", {}).items() if not _is_off(kind))
        for setting, values in settings.get("vary", {}).get("env", {}).items():
            env.setdefault(setting, set()).update(str(value) for value in values)
    return tools, env


def _hunt_file(hunt: str | os.PathLike[str]) -> dict[str, Any]:
    # the runs module takes this one's names, so its reader is taken when it is asked for
    from poisson_break.hunt import _read_file

    return _read_file(Path(hunt))


# ---------------------------------------------------------------------------
# the draw
# ---------------------------------------------------------------------------


def draw(document: Mapping[str, Any], *, seed: int, number: int, k: int, cases: int
         ) -> tuple[str, int]:
    """Draw ``k`` of the rate numbered ``number`` under ``seed``: the canonical name of the
    condition, and the place of the case among the hunt's ``cases``, from 0. Draws and rates are
    counted from 1."""
    return _drawn(*_running(document), seed=seed, number=number, k=k, cases=cases)


def plan(document: Mapping[str, Any], *, seed: int, number: int, draws: int, cases: int
         ) -> list[tuple[str, int]]:
    """The runs a rate of ``draws`` draws makes, in order: draw 1 to draw ``draws``, each as
    ``draw`` gives it, a pair that comes again among them."""
    names, upto = _running(document)
    return [_drawn(names, upto, seed=seed, number=number, k=k, cases=cases)
            for k in range(1, draws + 1)]


def _running(document: Mapping[str, Any]) -> tuple[list[str], list[int]]:
    """The conditions in the document's order, and the sum of the weights up to each."""
    entries = document["entries"]
    return ([entry["condition"] for entry in entries],
            list(accumulate(int(entry["weight"]) for entry in entries)))


def _drawn(names: Sequence[str], upto: Sequence[int], *, seed: int, number: int, k: int,
           cases: int) -> tuple[str, int]:
    if number < 1 or k < 1 or cases < 1:
        raise ValueError("rates and draws are counted from 1, and a draw needs a case: this is "
                         f"draw {k} of rate {number} on {cases} cases")
    place = _hashed(f"{seed}-rate-{number}-{k}-condition") % upto[-1]
    return names[bisect_right(upto, place)], _hashed(f"{seed}-rate-{number}-{k}-case") % cases


def _hashed(text: str) -> int:
    """A text's SHA-256 as one whole number, its most significant byte first."""
    return int.from_bytes(hashlib.sha256(text.encode("ascii")).digest(), "big")


# ---------------------------------------------------------------------------
# what a rate says
# ---------------------------------------------------------------------------


def statement(failed: int, counted: int, not_counted: int, draws: int) -> dict[str, Any]:
    """The numbers of a rate that has ended, from its counts: runs that failed, runs counted, runs
    not counted, and the draws planned.

    ``shown`` is which line they make: ``between`` with both ends, ``at_most`` with the high end
    alone, ``at_least`` with the low end alone, or ``no_rate`` where more than a tenth of the
    planned draws were not counted. ``low`` and ``high`` are Prove's ends as Prove gives them, and
    ``level`` and ``method`` are Prove's too. ``rate`` is failed over counted, given only with both
    ends and every run counted. What is not given is ``None``.

    Counts no rate can have are a ``ValueError``, and so are those of a rate that is not finished:
    only one that ends with no rate may have made fewer runs than it planned."""
    made = counted + not_counted
    if not 0 <= failed <= counted or not 0 <= not_counted or made > draws:
        raise ValueError(f"no rate of {draws} draws has {failed} failed of {counted} counted runs "
                         f"and {not_counted} not counted")
    low = high = None
    shown = "no_rate"
    if 10 * not_counted <= draws:
        if made < draws:
            raise ValueError(f"the rate is not finished: it has made {made} of {draws} draws")
        low = wilson(failed, draws) if failed >= _FEWEST else None
        high = wilson(failed + not_counted, draws) if counted - failed >= _FEWEST else None
        if low is None and high is None:
            raise ValueError(f"a rate of {draws} draws is too small to state either end: it needs "
                             f"{_FEWEST} failures or {_FEWEST} passes")
        shown = "at_most" if low is None else "at_least" if high is None else "between"
    given = high if low is None else low
    return {
        "failed": failed,
        "counted": counted,
        "not_counted": not_counted,
        "draws": draws,
        "shown": shown,
        "rate": failed / counted if shown == "between" and not_counted == 0 else None,
        "low": None if low is None else low.lo,
        "high": None if high is None else high.hi,
        "level": None if given is None else given.level,
        "method": None if given is None else given.method,
    }


def sentence(result: Mapping[str, Any], document: Mapping[str, Any], *, cases: int,
             ended_failed: int = 0) -> str:
    """The one line a rate that has ended prints, after its verdict word. ``result`` is what
    ``statement`` gives, ``document`` the mix the draws came from, and ``cases`` how many cases
    they were drawn over. ``ended_failed`` is how many of its runs the agent ended as ``failed``
    and were counted as no failure: the line says so before its number, which they do not move."""
    failed, counted, lost, draws = (result[key] for key in ("failed", "counted", "not_counted",
                                                            "draws"))
    under = f"Under {_mix(document)}, on {_count(cases, 'case')},"
    if result["shown"] == "no_rate":
        return (f"{under} {lost} of the {counted + lost} runs made were not counted, more than a "
                f"tenth of the {draws} planned, so there is no rate. Break, a stand-in or your "
                "check failed in them.")
    apart = [f"{lost} of {draws} not counted"] if lost else []
    if ended_failed:
        apart.append(f'{ended_failed} that ended "failed" not counted as failures')
    of = f"{counted} counted runs" if lost else f"{draws} runs"
    if apart:
        of += f", with {' and '.join(apart)}"
    head = f"{under} the agent failed in {failed} of {of}:"
    level = f"{100 * result['level']:g}%"
    if result["shown"] == "at_most":
        read = ", reading every run not counted as a failure" if lost else ""
        return (f"{head} at most {_percent(_tenths(result['high'], ROUND_CEILING))}, the top of "
                f"the {level} range{read}. Too few failures to give a rate.")
    if result["shown"] == "at_least":
        read = ", reading every run not counted as a pass" if lost else ""
        return (f"{head} at least {_percent(_tenths(result['low'], ROUND_FLOOR))}, the bottom of "
                f"the {level} range{read}. Too few passes to give a rate.")
    ends = (f"a {level} range of {_percent(_tenths(result['low'], ROUND_FLOOR))} to "
            f"{_percent(_tenths(result['high'], ROUND_CEILING))}")
    if lost:
        return f"{head} {ends}, reading every run not counted as a pass, then as a failure."
    # to the nearest tenth, a half rounded up, on the counts themselves
    return f"{head} {_percent((2000 * failed + counted) // (2 * counted))}, with {ends}."


def _mix(document: Mapping[str, Any]) -> str:
    """A mix as a sentence names it: a declared one by its label, and Break's own as the stress
    mix it is, each with the start of its id."""
    short = document["id"][:12]
    if document["kind"] == "default":
        return f"Break's stress mix of {_count(len(document['entries']), 'change')} ({short})"
    return f'the mix "{document["name"]}" ({short})'


def _is_whole(document: Any) -> bool:
    """Whether a mix read back from a hunt's file is as Break wrote it: its id is that of what it
    holds, and its weights add up to its total."""
    try:
        return bool(document["id"] == _sha256(canonical_text(document))
                    and isinstance(document["kind"], str)
                    and all(isinstance(document[key], str | None) for key in ("name", "file"))
                    and int(document["total"]) == sum(int(one["weight"])
                                                      for one in document["entries"]))
    except (KeyError, TypeError, ValueError, RecursionError):
        return False


def _count(number: int, what: str) -> str:
    return f"{number} {what}{'' if number == 1 else 's'}"


def _tenths(share: float, rounding: str) -> int:
    """A share as tenths of a percent, rounded one way from the number's own decimal text."""
    return int(Decimal(repr(float(share))).quantize(Decimal("0.001"), rounding=rounding) * 1000)


def _percent(tenths: int) -> str:
    return f"{tenths // 10}.{tenths % 10}%"
