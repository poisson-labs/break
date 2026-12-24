"""What the tests of a declared mix share: the one place that names the module's functions, the mixes the tests are
written on, and the scripted agent whose true rate under a mix is known exactly.

`poisson_break.distribution` is imported inside the functions, never at the top of a file, so a test that asks for
something the module does not have fails by itself and says what is missing.

The names the tests ask of the module:

    SCHEMA, CATALOGUE_VERSION
    MixError(ValueError)                                 one line
    loads(text, *, file, allowed) -> dict                a mix file's text, as the document `hunt.json` keeps
    default(allowed) -> dict                             Break's own mix, as the same document
    canonical_text(document) -> str                      the text whose SHA-256 is the document's id
    draw(document, *, seed, number, k, cases)            (the condition's name, the case's place from 0)
    plan(document, *, seed, number, draws, cases)        the runs a rate makes, in draw order: one such pair each
    statement(failed, counted, not_counted, draws)       the numbers of a rate that has ended, unrounded
    sentence(result, document, *, cases) -> str          the line after the verdict word
    changes_digest(changes) -> str

`allowed` is `poisson_break.search.Allowed`: what the settings let a run change.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import re
from collections.abc import Mapping
from fractions import Fraction
from functools import cache
from typing import Any

from poisson_break.changes import parse
from poisson_break.interfaces import Capabilities
from poisson_break.search import Allowed, allowed

SCHEMA = "poisson_break.distribution/1"
SEED = 20261005
CASES = 12

ALL_FAULTS = ("error", "timeout", "slow", "rate_limited", "empty", "cut_off", "malformed", "stale", "lost_reply",
              "planted_instruction")
ALL_OPERATORS = ("typos", "reordered", "padded", "cut_short", "variant")
SHOP_TOOLS: Mapping[str, Any] = {"lookup_order": "read", "check_policy": "read",
                                 "issue_refund": {"class": "write", "repeatable": True}}


def module() -> Any:
    """`poisson_break.distribution`, imported when a test asks."""
    return importlib.import_module("poisson_break.distribution")


def settings_allow(*, tools: Mapping[str, Any] = SHOP_TOOLS, faults: tuple[str, ...] = ALL_FAULTS,
                   inputs: tuple[str, ...] = ALL_OPERATORS, max_call: int = 3,
                   env: Mapping[str, Any] | None = None) -> Allowed:
    """What a settings file with these lines lets a run change, on a way in that routes tool calls."""
    return allowed(vary={"tools": list(faults), "inputs": list(inputs), "max_call": max_call, "env": dict(env or {})},
                   tools=tools, capabilities=Capabilities(tool_calls=True, model_calls=False, conversation=False))


def wide() -> Allowed:
    """Settings wide enough for every condition the tests write."""
    return settings_allow(tools={**SHOP_TOOLS, "search": "read", "a": "read"},
                          env={"region": ["z", "ü", 'a"b']})


def mix_text(weights: Mapping[str, str] | str, *, name: str | None = None, source: str = "") -> str:
    """A mix file: each condition with its weight as the file writes it, unquoted."""
    lines = [f'schema = "{SCHEMA}"']
    if name is not None:
        lines.append(f"name = {json.dumps(name)}")
    lines += ["", "[weights]"]
    if isinstance(weights, str):
        lines.append(weights)
    else:
        lines += [f"{json.dumps(key)} = {value}" for key, value in weights.items()]
    return "\n".join([*lines, source]) + "\n"


def read(text: str, *, on: Allowed | None = None, file: str = "mix.toml") -> dict[str, Any]:
    return module().loads(text, file=file, allowed=on or wide())


def document(weights: Mapping[str, str], *, name: str | None = None, file: str = "mix.toml",
             source: str = "") -> dict[str, Any]:
    return read(mix_text(weights, name=name, source=source), file=file)


def refusal(text: str, *, on: Allowed | None = None) -> str:
    """The one line a mix file is refused with."""
    mixes = module()
    try:
        held = mixes.loads(text, file="mix.toml", allowed=on or wide())
    except mixes.MixError as wrong:
        said = str(wrong)
        assert said and "\n" not in said, f"not one line: {said!r}"
        return said
    raise AssertionError(f"the mix was read: {held}")


SOURCE = {"kind": '"traces"', "tool": '"poisson-trace"', "version": '"0.6.0"', "document": '"0b1c"', "inputs": "18250",
          "rule": '"share_when_called"'}


def source(**changed: str | None) -> str:
    """A `[source]` table, as a file counted from traces holds it; a key set to `None` is left out."""
    lines = {**SOURCE, **changed}
    return "\n[source]\n" + "".join(f"{key} = {value}\n" for key, value in lines.items() if value is not None)


#: A shop's traffic: the mix most of the tests are written on.
SHOP_WEIGHTS = {"no change": "94.0", "tool:lookup_order#1=timeout": "3.0", "tool:lookup_order#1=error": "2.0",
                "tool:issue_refund#1=lost_reply": "0.6", "input:typos": "0.4"}
SHOP_NAME = "checkout traffic, November"
SHOP_ID = "a3fbe99379e6784b88f16b264ba49494781b304a195b284e7473e8a64759dd7e"
SHOP_REDUCED = {"": 470, "input:typos": 2, "tool:issue_refund#1=lost_reply": 3, "tool:lookup_order#1=error": 10,
                "tool:lookup_order#1=timeout": 15}
DEFAULT_ID = "78602a50203bd76f67c48e39af3d5883b27cc6efcc4e0b743435280f6b1f3346"


def shop() -> dict[str, Any]:
    return document(SHOP_WEIGHTS, name=SHOP_NAME)


def id_of(held: Mapping[str, Any]) -> str:
    """The document's id, which is the SHA-256 of its canonical text."""
    text = module().canonical_text(held)
    assert held["id"] == hashlib.sha256(text.encode("ascii")).hexdigest()
    assert re.fullmatch(r"[0-9a-f]{64}", held["id"])
    return str(held["id"])


def written_changes(name: str, *, env: Mapping[str, Any] | None = None, applied: bool = True) -> list[dict[str, Any]]:
    """A condition's changes as a run's record holds them: six keys each."""
    return [{"surface": change.surface, "tool": change.tool, "fault": change.fault, "call": change.call,
             "applied": applied, "applied_call": 1 if applied and change.surface == "tool" else None}
            for change in parse(name, env=env).changes]


def draws(held: Mapping[str, Any], count: int, *, seed: int = SEED, number: int = 1, cases: int = CASES,
          first: int = 1) -> list[tuple[str, int]]:
    one = module().draw
    return [tuple(one(held, seed=seed, number=number, k=k, cases=cases)) for k in range(first, first + count)]


def planned(held: Mapping[str, Any], count: int, *, seed: int = SEED, number: int = 1,
            cases: int = CASES) -> list[tuple[str, int]]:
    """The runs a rate of `count` draws makes."""
    return [tuple(one) for one in module().plan(held, seed=seed, number=number, draws=count, cases=cases)]


# ---------------------------------------------------------------------------
# the scripted agent
# ---------------------------------------------------------------------------

_LANDED = {"input:typos": 0.1, "tool:issue_refund#1=lost_reply": 0.9, "tool:lookup_order#1=error": 0.3,
           "tool:lookup_order#1=timeout": 0.6}


@cache
def chance(condition: str, case: int) -> float:
    """How often the scripted agent fails: always on the first case; on any other 3 times in 100, and more often under
    a change that lands. A lost refund reply lands only on the six cases that refund."""
    alone = 1.0 if case == 0 else 0.03
    lands = condition != "" and (case >= 6 if "issue_refund" in condition else True)
    return max(alone, _LANDED[condition]) if lands else alone


def true_rate(weights: Mapping[str, int]) -> float:
    total = sum(weights.values())
    return float(sum(Fraction(weight, total) * Fraction(1, CASES) * Fraction(str(chance(name, case)))
                     for name, weight in weights.items() for case in range(CASES)))


def roll(seed: int, k: int) -> float:
    """What the scripted agent decides run `k` by: a number in [0, 1) from the seed, the same on every machine."""
    return int.from_bytes(hashlib.sha256(f"{seed}-run-{k}".encode()).digest()[:8], "big") / 2**64


_RANGE = re.compile(r"range of (\d+\.\d)% to (\d+\.\d)%")
_MOST = re.compile(r": at most (\d+\.\d)%")
_LEAST = re.compile(r": at least (\d+\.\d)%")


def printed_ends(line: str) -> tuple[float, float]:
    """The two ends a sentence states, as shares, read from its own text; an end it does not give is 0 or 1."""
    both, most, least = _RANGE.search(line), _MOST.search(line), _LEAST.search(line)
    if both:
        return float(both[1]) / 100, float(both[2]) / 100
    assert bool(most) != bool(least), f"no end in: {line}"
    return (0.0, float(most[1]) / 100) if most else (float(least[1]) / 100, 1.0)


def stated(failed: int, counted: int, not_counted: int, planned_draws: int, held: Mapping[str, Any], *,
           cases: int = CASES) -> str:
    """The line a rate of these counts prints after its verdict word."""
    mixes = module()
    return str(mixes.sentence(mixes.statement(failed, counted, not_counted, planned_draws), held, cases=cases))


def true_as_printed(printed: tuple[float, float], truth: float) -> bool:
    return printed[0] - 1e-12 <= truth <= printed[1] + 1e-12
