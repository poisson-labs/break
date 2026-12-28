"""The agent the `rate` command's tests run: a plain Prove target whose every run is decided beforehand, by its number.

The command runs in a child process, so what each run does is read from a file, not handed over. `BREAK_TEST_SCRIPT`
names a JSON file that lists runs by their number, from 1, counted over every time the command is started:

- `lost`: the target hands back something that is no episode, so the run is Break's own failure and is not counted;
- `failed`: the run reports the outcome the settings count as a failure;
- `ended`: `{"n": word}`: run `n` reports that word as its outcome;
- `crashed`: the agent falls over;
- `stop`: the first time run number `n` is reached, the command gets Ctrl-C from inside it, before the run is noted, so
  that run is made when the rate is taken up again and keeps its number;
- `unclassed`: the run calls a tool that no line of the settings names, which stops the command;
- `copy`: `{"at": n, "to": folder}`: when run `n` starts, the folder of hunts is copied as it then is;
- `wire`: `{"n": [lines]}`: what run `n` adds to `wire.jsonl` in its hunt's folder. `case`, `seed` and `arm` are filled in.
- `tokens`: `{"n": [in, out]}`: the two counts run `n` reports, in place of its case's; `null` for none.

Any run not listed passes. Each run made adds a line to the file `BREAK_TEST_RUNS_LOG` names, as every target of the
commands' tests does. A case may carry `lookups`, how many times the order is looked up (1 if not given), `tokens`, the
two counts each run reports, and `nap`, seconds slept first. `night_desk` is the same agent under another name.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from poisson_prove import Episode

from poisson_break.apply import wrap
from tests.commands_targets import FAILING, NOT_AN_EPISODE, check_policy, lookup_order

send_email = wrap("send_email", lambda to: "sent")


def _script() -> dict[str, Any]:
    path = os.environ.get("BREAK_TEST_SCRIPT")
    held: dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8")) if path else {}
    return held


def _stop_once(number: int, script: Mapping[str, Any]) -> None:
    said = Path(os.environ["BREAK_TEST_SCRIPT"] + f".stopped-{number}") if number in script.get("stop", ()) else None
    if said is not None and not said.exists():
        said.write_text("", encoding="utf-8")
        signal.raise_signal(signal.SIGINT)
        time.sleep(60)
        raise RuntimeError("the run was not interrupted")


def _wire(lines: list[dict[str, Any]], cfg: Mapping[str, Any], seed: int) -> None:
    (folder,) = Path("break-runs").glob("*-rate-*")
    with open(folder / "wire.jsonl", "a", encoding="utf-8") as out:
        for line in lines:
            named = {"schema": "poisson_break.wire/1", "mode": "hunt", "stage": "rate", "arm": f"{folder.name}-rate",
                     "case": cfg["id"], "seed": seed}
            out.write(json.dumps({**named, **line}) + "\n")


def _run(target: str, cfg: Mapping[str, Any], seed: int) -> Episode:
    script, log = _script(), Path(os.environ["BREAK_TEST_RUNS_LOG"])
    number = (len(log.read_text(encoding="utf-8").splitlines()) if log.exists() else 0) + 1
    if script.get("copy", {}).get("at") == number:
        shutil.copytree("break-runs", script["copy"]["to"])
    _stop_once(number, script)
    with open(log, "a", encoding="utf-8") as out:
        out.write(json.dumps({"target": target, "case": str(cfg["id"]), "seed": int(seed)}) + "\n")
    if cfg.get("nap"):
        time.sleep(float(cfg["nap"]))
    if number in script.get("unclassed", ()):
        send_email("someone")
    for look in [lambda: lookup_order(str(cfg["id"]))] * int(cfg.get("lookups", 1)) + [lambda: check_policy("refunds")]:
        try:
            look()
        except Exception:  # a fault makes no difference to this agent
            pass
    if "wire" in script:
        _wire(script["wire"].get(str(number), []), cfg, seed)
    if number in script.get("lost", ()):
        return NOT_AN_EPISODE  # type: ignore[return-value]
    if number in script.get("crashed", ()):
        raise RuntimeError("the agent fell over")
    meta: dict[str, Any] = {"reply": "done", "ended": "returned"}
    tokens = script.get("tokens", {}).get(str(number), cfg.get("tokens"))
    if tokens:
        meta["tokens_in"], meta["tokens_out"] = tokens
    word = script.get("ended", {}).get(str(number), FAILING if number in script.get("failed", ()) else "done")
    return Episode(outcome=word, t=0.0, horizon=1.0, meta=meta)


def desk(cfg: Mapping[str, Any], seed: int) -> Episode:
    return _run("desk", cfg, seed)


def night_desk(cfg: Mapping[str, Any], seed: int) -> Episode:
    return _run("night_desk", cfg, seed)
