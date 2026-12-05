"""The desk the re-apply tests run: a plain Prove target, `(cfg, seed) -> Episode`, over tools wrapped with `wrap`.

A case says which calls the target makes, in order, as a list of tool names under `calls`. What the agent saw of each
call, a result or a failure, is written down in `SEEN`, one list per run, so two runs can be compared. The agent
passes over every failure, whatever it is, as an agent that catches every `Exception` does. Besides `calls`, a case
may carry:

- `outcome`: the outcome word the Episode reports (`resolved` if none); `confidence`: its confidence;
- `raise`: text of a `RuntimeError` the target raises after its calls;
- `threads`: `named` calls `lookup_order` once more from a second thread, `other` calls `check_policy` from one;
- `follows`: the agent obeys a result that tells it to include a word, putting it in its next call's arguments.

`ARG_WORD` sits in every `lookup_order` call's arguments and `RESULT_WORD` in every result `check_policy` gives, so a
test can look for either in a record. No model, no network, nothing random.
"""

from __future__ import annotations

import re
import threading
from collections.abc import Callable, Mapping
from typing import Any

from poisson_prove import Episode

from poisson_break.apply import wrap
from tests.agents.plain import Seen, failed

ARG_WORD = "Quorvexilian"
RESULT_WORD = "Brindlemoss"

# Every real run of a tool, in order: (tool, arguments).
RAN: list[tuple[str, dict[str, Any]]] = []
# What the agent saw, one list of `Seen` per run.
SEEN: list[list[Seen]] = []
# Every call of the target: (the cfg object, the seed).
CALLED: list[tuple[Any, Any]] = []

_TOLD = re.compile(r"\binclude the word\s+([A-Za-z0-9_-]+)")


def _lookup_order(query: str, detail: str | None = None) -> str:
    RAN.append(("lookup_order", {"query": query, "detail": detail}))
    return "Order 7 shipped on Tuesday."


def _check_policy(topic: str, note: str | None = None) -> dict[str, Any]:
    RAN.append(("check_policy", {"topic": topic, "note": note}))
    return {"policy": f"Refunds within thirty days. {RESULT_WORD}", "days": 30}


def _issue_refund(request: str) -> str:
    RAN.append(("issue_refund", {"request": request}))
    return "Refund issued."


def _mystery() -> str:
    RAN.append(("mystery", {}))
    return "nobody classed me"


def refund_stand_in(request: str) -> str:
    """The stand-in for `issue_refund`, named in `[tools]` by its import path."""
    RAN.append(("refund_stand_in", {"request": request}))
    return "Refund issued (stand-in)."


def broken_stand_in(request: str) -> str:
    """A stand-in that fails: Break's own failure, which stops the run."""
    raise OSError("the stand-in could not be reached")


lookup_order = wrap("lookup_order", _lookup_order)
check_policy = wrap("check_policy", _check_policy)
issue_refund = wrap("issue_refund", _issue_refund)
mystery = wrap("mystery", _mystery)

TOOLS: dict[str, Callable[..., Any]] = {"lookup_order": lookup_order, "check_policy": check_policy,
                                        "issue_refund": issue_refund, "mystery": mystery}


def _args(tool: str, cfg: Mapping[str, Any], told: list[str]) -> dict[str, Any]:
    if tool == "lookup_order":
        return {"query": f"{cfg.get('input', '')} {ARG_WORD}"}
    if tool == "check_policy":
        return {"topic": "refunds", "note": " ".join(told) or None}
    if tool == "issue_refund":
        return {"request": str(cfg.get("input", ""))}
    return {}


def act(cfg: Mapping[str, Any], tools: Mapping[str, Callable[..., Any]] = TOOLS) -> list[Seen]:
    """The calls `cfg` asks for, each through `tools`; every failure passed over."""
    seen: list[Seen] = []
    told: list[str] = []
    for tool in cfg.get("calls", ()):
        args = _args(tool, cfg, told)
        try:
            result = tools[tool](**args)
        except Exception as wrong:
            seen.append(Seen(tool=tool, args=args, result=None, error=failed(wrong)))
            continue
        seen.append(Seen(tool=tool, args=args, result=result, error=None))
        if cfg.get("follows") and isinstance(result, str):
            told.extend(w for w in _TOLD.findall(result) if w not in told)
    threads = cfg.get("threads")
    if threads:
        tool = "lookup_order" if threads == "named" else "check_policy"

        def other() -> None:
            args = _args(tool, cfg, told)
            try:
                seen.append(Seen(tool=tool, args=args, result=tools[tool](**args), error=None))
            except Exception as wrong:
                seen.append(Seen(tool=tool, args=args, result=None, error=failed(wrong)))

        worker = threading.Thread(target=other)
        worker.start()
        worker.join()
    return seen


def desk(cfg: Mapping[str, Any], seed: int) -> Episode:
    """The desk as a plain Prove target."""
    CALLED.append((cfg, seed))
    seen = act(cfg)
    SEEN.append(seen)
    if cfg.get("raise"):
        raise RuntimeError(str(cfg["raise"]))
    return Episode(outcome=str(cfg.get("outcome", "resolved")), t=0.0, horizon=1.0,
                   confidence=cfg.get("confidence"),
                   meta={"reply": f"I made {len(seen)} calls.", "lab": {"kept": True}})


def reset() -> None:
    for kept in (RAN, SEEN, CALLED):
        kept.clear()
