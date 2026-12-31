"""A program that calls `confirm()`, `recheck()` or `run_rate()` leaves the same record as the command does.

Each says for itself that it began and how it ended. A program that runs a hunt's stages one by one, by `control()` and
`run_arm()`, leaves rows that no entry names, since no one call is the whole hunt: the folder reads `not recorded`, and
never `ended`.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.ended_support import FILE, HUNT, RATE, Starts, answer, desk, held, said, start

__all__ = ["start"]

OPEN = f'h = hunt.open_hunt(s, target=t, cases=c, name="{HUNT}", existing=True)\n'
OPEN_RATE = f'h = hunt.open_rate(s, target=t, cases=c, name="{RATE}")\n'
#: Each call: the start it runs on, how it is opened, the call, and its entry. `HOW` is what the program does as it goes.
CALLS = {
    "confirm": ("hunted", OPEN, "confirm.confirm(h, on_progress=tell)\n", "confirm"),
    "recheck": ("confirmed", OPEN, "confirm.recheck(h, on_progress=tell)\n", "recheck"),
    "recheck, the old agent beside it": ("confirmed", OPEN, "confirm.recheck(h, old=t, on_progress=tell)\n", "recheck"),
    "run_rate": ("rate", "hunt.new_rate(s, target=t, cases=c)\nh = hunt.open_rate(s, target=t, cases=c)\n",
                 "hunt.run_rate(h, on_progress=tell)\n", "rate"),
}
PASS = "def tell(done, total):\n    pass\n"
#: What a program does after its fourth run, how that ends it, and how the file says it ended.
WAYS = {
    "Ctrl-C": ("raise KeyboardInterrupt", 130, "stopped"),
    "an error of the program's own": ("raise RuntimeError('mine')", 1, "failed"),
    "it leaves": ("import os; os._exit(9)", 9, None),
}


@pytest.mark.parametrize("call", CALLS)
def test_a_call_that_ends_says_so(call: str, start: Starts, tmp_path: Path) -> None:
    on, opening, text, entry = CALLS[call]
    made = start(on, tmp_path / "desk")
    made.python(PASS + opening + text)
    word, how = answer(made.folder)
    assert (word, how[entry]) == ("ended", "done")


@pytest.mark.parametrize("way", WAYS)
@pytest.mark.parametrize("call", CALLS)
def test_a_call_that_does_not_end_well_says_how(call: str, way: str, start: Starts, tmp_path: Path) -> None:
    on, opening, text, entry = CALLS[call]
    does, code, how = WAYS[way]
    made = start(on, tmp_path / "desk")
    made.python(f"def tell(done, total):\n    if done == 4:\n        {does}\n" + opening + text, exit=code)
    assert said(made.folder)[entry]["how"] == how
    assert answer(made.folder)[0] == ("cut" if how is None else "ended")


def test_a_limit_stops_a_call(start: Starts, tmp_path: Path) -> None:
    made = start("hunted", tmp_path / "desk")
    made.settings('"hours" = 2', '"hours" = 1e-10')
    ran = made.python(PASS + OPEN + "confirm.confirm(h)\n", exit=1)
    assert "HuntStopped" in ran.err
    assert answer(made.folder) == ("ended", {"hunt": "done", "confirm": "stopped"})


@pytest.mark.parametrize("there", [True, False], ids=["the file there", "no file"])
@pytest.mark.parametrize("text", [
    "import pytest\nwith pytest.raises(confirm.ConfirmError):\n    confirm.confirm(h, repeats=3)\n",
    "confirm.confirm(h)\n"], ids=["refused", "nothing left to run"])
def test_a_call_that_runs_nothing_leaves_the_file(text: str, there: bool, start: Starts, tmp_path: Path) -> None:
    made = start("confirmed", tmp_path / "desk")
    assert answer(made.folder) == ("ended", {"hunt": "done", "confirm": "done"})
    if not there:
        (made.folder / FILE).unlink()
    before = made.file
    made.python(OPEN + text)
    assert made.file == before


def test_a_finished_rate_asked_again_leaves_the_file(start: Starts, tmp_path: Path) -> None:
    made = start("rated", tmp_path / "desk")
    assert answer(made.folder) == ("ended", {"rate": "done"})
    before = made.file
    made.python(OPEN_RATE + "hunt.run_rate(h)\n")
    assert made.file == before


def test_a_hunt_a_program_runs_by_its_stages_is_not_recorded(tmp_path: Path) -> None:
    made = desk(tmp_path)
    made.python(f'h = hunt.open_hunt(s, target=t, cases=c, name="{HUNT}")\nhunt.control(h)\n')
    assert answer(made.folder)[0] == "not recorded"
    # a command on it says what it did, and nothing of what the program did
    made.python(OPEN + "from poisson_break.changes import parse\n"
                "confirm.write_candidates(h, [parse('tool:lookup_order#1=error')])\n")
    made.run("confirm", "--yes")
    assert set(said(made.folder)) == {"confirm"}
    assert answer(made.folder) == ("not recorded", [f"{HUNT}-control"])


@pytest.mark.parametrize("after", [None, "recheck"], ids=["as it was left", "after a recheck that ended"])
def test_rows_a_program_stores_after_an_end_show(after: str | None, start: Starts, tmp_path: Path) -> None:
    made = start("confirmed", tmp_path / "desk")
    assert answer(made.folder)[0] == "ended"
    made.python(OPEN + "hunt.run_arm(h, 'confirm-9', [str(one['id']) for one in c], 'tool:lookup_order#1=timeout', "
                "repeats=1)\n")
    if after is not None:
        made.run(after, "--yes")
    assert held(made.folder)[f"{HUNT}-confirm-9"] == 3
    assert answer(made.folder) == ("not recorded", [f"{HUNT}-confirm-9"])
