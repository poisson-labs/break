"""Four rules a hunt keeps, each held here by what a run or a hunt comes to.

- A run past its limit is cut off again a second later when the agent swallowed the first cut-off, so an agent that
  catches everything and waits again does not hold the hunt.
- An alarm that goes off before the limit does not end the run.
- A new hunt is dated after every hunt that is there, so it is the latest though the clock has stepped back.
- A run Break could not count is never marked with the words Prove's own tally reads as a timeout or a backend's fault.
"""

from __future__ import annotations

import datetime
import json
import signal
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from tests.hunt_support import desk, hunt, open_new, rows, settings_for, some_cases
from tests.test_hunt_stops import root

timed = pytest.mark.skipif(
    not (hasattr(signal, "setitimer") and hasattr(signal, "SIGALRM"))
    or threading.current_thread() is not threading.main_thread(),
    reason="a run is cut off on the main thread of a program with SIGALRM")


def one_run(tmp_path: Path, before: Any, seconds: float) -> Any:
    """A hunt of one run whose target calls `before` first, held to `seconds`; its control's one row."""
    h = open_new(root(tmp_path), target=desk(before=before), cases=some_cases(1), search={"control_repeats": 1},
                 fails={"run_seconds": seconds})
    (row,) = hunt().control(h).rows
    return row


@timed
def test_an_agent_that_swallows_the_cut_off_and_waits_again_is_cut_off_again(tmp_path: Path) -> None:
    """It would wait eight seconds the second time. It is asked again a second after the first."""
    swallowed: list[BaseException] = []

    def stubborn(_run: int) -> None:
        try:
            time.sleep(8)
        except BaseException as cut:  # noqa: BLE001 - what an agent's bare `except:` does
            swallowed.append(cut)
        time.sleep(8)

    began = time.monotonic()
    row = one_run(tmp_path, stubborn, 0.3)
    took = time.monotonic() - began
    assert (row.outcome, row.kind) == ("failed", "hung")
    assert [type(one) for one in swallowed] == [hunt().RunOutOfTime]
    assert took < 6, f"the run held the hunt for {took:.1f} seconds"


@timed
def test_an_alarm_before_the_limit_does_not_end_the_run(tmp_path: Path) -> None:
    after: list[bool] = []

    def alarmed(_run: int) -> None:
        signal.raise_signal(signal.SIGALRM)
        after.append(True)

    row = one_run(tmp_path, alarmed, 30.0)
    assert after == [True] and (row.outcome, row.kind) == ("ok", None)


@timed
def test_a_run_is_still_cut_off_at_its_limit_after_an_alarm_before_it(tmp_path: Path) -> None:
    def alarmed(_run: int) -> None:
        signal.raise_signal(signal.SIGALRM)
        time.sleep(8)

    began = time.monotonic()
    assert one_run(tmp_path, alarmed, 0.3).kind == "hung"
    assert time.monotonic() - began < 6


@pytest.mark.parametrize("name", ["newer", None])
def test_a_new_hunt_is_the_latest_though_the_clock_has_stepped_back(tmp_path: Path, name: str | None) -> None:
    older = open_new(root(tmp_path), name="older")
    about = json.loads((older.folder / "hunt.json").read_text(encoding="utf-8"))
    ahead = datetime.datetime.now(datetime.UTC) + datetime.timedelta(minutes=5)
    about["created"] = ahead.isoformat()
    (older.folder / "hunt.json").write_text(json.dumps(about), encoding="utf-8")

    newer = open_new(root(tmp_path), name=name)
    assert hunt().latest_hunt(settings_for(root(tmp_path))) == newer.name != "older"
    created = json.loads((newer.folder / "hunt.json").read_text(encoding="utf-8"))["created"]
    assert datetime.datetime.fromisoformat(created) > ahead


@pytest.mark.parametrize("said", ["timeout", "infra: no sandbox"])
def test_a_run_not_counted_is_never_marked_in_proves_own_words(tmp_path: Path, said: str) -> None:
    """Prove reads `timeout` and `infra: ` in a row's error line as its own runner's cut-off and its backend's fault."""
    from poisson_break.apply import InstrumentError
    from poisson_prove.store import Store

    def fails(_run: int) -> None:
        raise InstrumentError(said)

    h = open_new(root(tmp_path), target=desk(before=fails), cases=some_cases(2), search={"control_repeats": 1})
    assert hunt().control(h).not_counted == 2
    tally = Store(h.store).tally(f"{h.name}-control")
    assert (tally.timed_out, tally.infra, tally.other) == (0, 0, 2), tally
    assert all(said in row["error"] for row in rows(h, "control")), "what the way in said is kept"
