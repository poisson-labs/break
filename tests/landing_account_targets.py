"""Agents that keep their own account of what reached them, for `tests/test_landing_own_account.py`.

Each run adds to `ACCOUNT` what became of its calls as the agent saw it: for each tool, a call each, whether the call
raised. Nothing of Break's is read for it. `threads` makes its calls from four threads at once, `tasks` from tasks that run
beside one another, and `picky` one after another, a different number of them by the run's seed. No model, no framework.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from poisson_prove import Episode

from poisson_break.apply import wrap

ACCOUNT: list[dict[str, Any]] = []

look = wrap("lookup_order", lambda order: f"Order {order} shipped on Tuesday.")
pay = wrap("create_refund", lambda order: f"Order {order} is refunded.")


def _met(tool: Any, cfg: Mapping[str, Any]) -> bool:
    try:
        tool(str(cfg["id"]))
    except Exception:
        return True
    return False


def _ended(cfg: Mapping[str, Any], looks: list[bool], pays: list[bool]) -> Episode:
    ACCOUNT.append({"lookup_order": looks, "create_refund": pays, "tone": cfg.get("tone")})
    return Episode(outcome="unresolved" if any(looks + pays) else "resolved", t=0.0, horizon=1.0, meta={"reply": "done"})


def threads(cfg: Mapping[str, Any], seed: int) -> Episode:
    with ThreadPoolExecutor(4) as pool:
        met = list(pool.map(lambda tool: _met(tool, cfg), [look, look, look, pay]))
    return _ended(cfg, met[:3], met[3:])


def tasks(cfg: Mapping[str, Any], seed: int) -> Episode:
    async def together() -> list[bool]:
        return await asyncio.gather(*(asyncio.to_thread(_met, tool, cfg) for tool in (look, look, look, pay)))

    met = asyncio.run(together())
    return _ended(cfg, met[:3], met[3:])


def picky(cfg: Mapping[str, Any], seed: int) -> Episode:
    looks = [_met(look, cfg) for _ in range(1 + seed % 2)]
    return _ended(cfg, looks, [_met(pay, cfg)] if seed % 3 else [])
