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

**The draw.** A rate runs one case under one condition for each draw. ``draw`` says which: the
condition by its weight, and the case with an equal chance for each, the two apart from each other.
Both come from a hash of the seed, the rate's number and the draw's own number, so a draw is the
same on every machine and does not move with any other draw, with how many are planned, or with
what a run came to. ``plan`` lists the draws a rate makes. A pair that is drawn again is run again
and counted again: leaving it out would bias the rate.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tomllib
from bisect import bisect_right
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict
from decimal import Decimal, InvalidOperation
from itertools import accumulate
from pathlib import PurePath
from typing import Any

from poisson_break.changes import Change, ChangeError, Condition, _parse_one, parse
from poisson_break.changes import name as _name_of
from poisson_break.search import Allowed, _outside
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
    "draw",
    "plan",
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

_LONG = 300
"""The longest condition a refusal shows whole. A longer one is shown cut, and no nearest name is
looked for: that takes time by the square of the length, and minutes for a very long name."""

_LATER_SCHEMA = re.compile(re.escape(SCHEMA.rpartition("/")[0]) + r"/[1-9][0-9]*")
_LONG_NUMBER = re.compile(r"\s*=\s*[+-]?[0-9][0-9_]{99,}")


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
        text, _ = _file_text(path, "mix file")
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
    as a plain ``ValueError`` that says nothing of where."""
    for number, line in enumerate(text.splitlines(), 1):
        try:
            tomllib.loads(line)
        except tomllib.TOMLDecodeError:
            continue
        except ValueError:
            key = _LONG_NUMBER.split(line)[0].strip()
            return f"{key[:_LONG]} on line {number}"
    return "a value"


def _nothing_unknown(table: Mapping[str, Any], known: tuple[str, ...], under: str) -> None:
    for key in table:
        if key not in known:
            near = _nearest(key, ((word, under + word) for word in known))
            nearest = "" if near is None else f"; the nearest is {near}"
            raise MixError(f"{under}{_key_text(key[:_LONG])} is not a key of a mix file{nearest}")


def _label(name: object, *, given: bool) -> str:
    """A name that can stand between quotes in a printed sentence, or a refusal."""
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
        if by_rate and counted:
            raise MixError(f"{_said(key)} is by rate, which source.rule does not cover: how much "
                           "of the time a tool is flaky is not a count of calls")
        read.append((condition, _weight(key, written)))
    return read


def _condition(key: str, on: Allowed) -> Condition:
    """The condition a key names, held to the settings, or a refusal that names the key."""
    if key in ("", _NO_CHANGE):
        return Condition(changes=())
    try:
        if len(key) > _LONG:
            for piece in key.split(" + "):
                _parse_one(piece, on.env)
        condition = parse(key, env=on.env)
    except ChangeError as wrong:
        why = str(wrong) if len(key) <= _LONG else "the catalogue cannot read it"
        raise MixError(why if key in why else f"{_said(key)}: {why}") from None
    except ValueError:  # a call number of more digits than Python reads
        raise MixError(f"{_said(key)} gives a call number too long to be read") from None
    trouble = _outside(condition, on)
    if trouble is None:
        return condition
    change, why = trouble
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
