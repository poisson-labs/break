"""The agents the tests of the landing counts run: order desks whose every run is written down beforehand.

A desk reads what its next run does from a script, one line for a run, in the order Break makes them. The line is the
calls it makes, a letter each, and how it ends, one mark:

- `o` looks the order up, `i` reads the invoice, `r` sends the refund;
- `.` it ends well, `x` it ends as `unresolved`, which the settings list as failing, `f` it ends as `failed`, which
  they do not, `!` it falls over, `?` it hands back no episode, so the run is not counted, and `^` the user presses
  Ctrl-C.

So `oox` looks up twice and fails, whatever its calls came back with. A call that raises is caught and the next one is
made. A line may give one order a run of its own: `oo. k1=o?` is `o?` for the order `k1` and `oo.` for any other.

Which of an arm's runs meet a change on the second look-up, which fail and which are not counted are three things
the script sets apart from one another, and a test knows all three before Break counts any.

`BREAK_TEST_SCRIPT` names the script and `BREAK_TEST_RUNS_LOG` the file every run adds a line to: the number of lines
there says which run this is, over every command run in a project. With no script a run is `oi.`.

`desk` and `old_desk` call the tools Break wraps. `copied_desk` is a desk from another file, with a look-up of its own
that Break does not reach. No model, no framework.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from poisson_prove import Episode

from poisson_break.apply import wrap

WORDS = {".": "resolved", "x": "unresolved", "f": "failed"}


def _shipped(order: str) -> str:
    return f"Order {order} shipped on Tuesday."


TOOLS = {letter: wrap(name, _shipped) for letter, name in
         {"o": "lookup_order", "i": "get_invoice", "r": "create_refund"}.items()}
COPIES: dict[str, Callable[[str], Any]] = dict.fromkeys(TOOLS, _shipped)


def _run(name: str, tools: Mapping[str, Callable[[str], Any]], cfg: Mapping[str, Any]) -> Episode:
    line = "oi."
    if os.environ.get("BREAK_TEST_SCRIPT"):
        log = Path(os.environ["BREAK_TEST_RUNS_LOG"])
        with log.open("a", encoding="utf-8") as out:
            out.write(json.dumps({"target": name, "case": cfg["id"], "input": cfg["input"],
                                  "tone": cfg.get("tone")}) + "\n")
        made = len(log.read_text(encoding="utf-8").splitlines())
        line = Path(os.environ["BREAK_TEST_SCRIPT"]).read_text(encoding="utf-8").splitlines()[made - 1]
        line, *own = line.split()
        line = dict(one.split("=") for one in own).get(str(cfg["id"]), line)
    for letter in line[:-1]:
        try:
            tools[letter](str(cfg["input"]))
        except Exception:  # a change that raised: the desk makes its next call
            pass
    if line[-1] == "^":
        raise KeyboardInterrupt
    if line[-1] == "!":
        raise RuntimeError("the desk fell over")
    if line[-1] == "?":
        return "not an episode"  # type: ignore[return-value]
    return Episode(outcome=WORDS[line[-1]], t=0.0, horizon=1.0, meta={"reply": "done", "ended": "returned"})


def desk(cfg: Mapping[str, Any], seed: int) -> Episode:
    """The agent as it is now."""
    return _run("desk", TOOLS, cfg)


def old_desk(cfg: Mapping[str, Any], seed: int) -> Episode:
    """The agent before a change, which calls the tools `desk` calls."""
    return _run("old_desk", TOOLS, cfg)


def copied_desk(cfg: Mapping[str, Any], seed: int) -> Episode:
    """The agent before a change, kept as a copy with tools of its own."""
    return _run("copied_desk", COPIES, cfg)


class Listed:
    """A strategy that proposes the conditions `BREAK_TEST_PROPOSES` lists, a line each, in that order."""

    def propose(self, seen: Any, budget: int, *, rng: Any) -> list[Any]:
        from poisson_break.changes import parse
        from poisson_break.search import Proposal

        listed = os.environ["BREAK_TEST_PROPOSES"].splitlines()
        return [] if seen.proposals else [Proposal(condition=parse(one), reason="listed", probability=1.0) for one in listed]
