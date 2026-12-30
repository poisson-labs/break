"""No arm that was begun and is not whole reads as ended, whoever began it and whatever ended well after it.

`commands.json` is what another tool refuses a cut hunt by, so a run that no command stands for must show. Three kinds of
it are held here. A `recheck --old` that was cut, whose finding got its reference arm only later: it is still the last
recheck, and is finished with the old agent before another begins. An arm a program made itself, by `run_arm()`: no
command's, whatever its first word is and whether or not it is whole. And a run of another hunt in the same store.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from tests.commands_support import CODES, refused_once
from tests.ended_support import HUNT, OLD, Desk, Starts, answer, held, said, start
from tests.test_ended_from_python import OPEN

__all__ = ["start"]

RECHECK_OLD = ("recheck", "--old", OLD, "--yes")
ALL_DONE = ("ended", {"hunt": "done", "confirm": "done", "recheck": "done"})
SIZE = 9  # the runs of an arm of the desk's one finding: three cases, three times each


# ---------------------------------------------------------------------------
# a recheck that was cut before its finding had its reference
# ---------------------------------------------------------------------------


def before_its_reference(start: Starts, into: Path) -> Desk:
    """A hunt whose confirm was cut with its finding written and the reference arm not begun."""
    made = start("hunted", into)
    made.cut("confirm", "--yes", at=start.writes("confirm").arms[2])
    assert (made.folder / "findings/1.toml").exists() and f"{HUNT}-reference-1" not in held(made.folder)
    return made


@pytest.mark.parametrize(("how", "word"), [("kill", "cut"), ("interrupt", "ended")], ids=["killed", "Ctrl-C"])
@pytest.mark.parametrize("stored", [1, SIZE + 2], ids=["on its old side", "on its new side"])
def test_a_cut_recheck_is_finished_though_its_reference_was_made_after_it(stored: int, how: str, word: str,
                                                                         start: Starts, tmp_path: Path) -> None:
    made = before_its_reference(start, tmp_path / "desk")
    ran = made.did(*RECHECK_OLD, do=[{"what": how, "stored": stored}])
    assert ran.exit != 0
    begun = f"{HUNT}-recheck-1-1" + ("-old" if stored < SIZE else "")
    assert 0 < held(made.folder)[begun] < SIZE
    made.run("confirm", "--yes")
    assert answer(made.folder)[0] == word and said(made.folder)["recheck"]["how"] != "done"

    left = made.files()
    line = refused_once(made.did("recheck", "--yes"), CODES["refused"])
    assert "recheck 1" in line and "old agent" in line
    assert made.files() == left

    made.run(*RECHECK_OLD)
    assert answer(made.folder) == ALL_DONE
    assert said(made.folder)["recheck"]["rows"] == {f"{HUNT}-recheck-1-1-old": SIZE, f"{HUNT}-recheck-1-1": SIZE}


def test_a_finding_confirmed_after_a_whole_recheck_does_not_open_it_again(start: Starts, tmp_path: Path) -> None:
    """The other half of the rule: a recheck that has every side of what it was begun for is over."""
    made = before_its_reference(start, tmp_path / "desk")
    made.run(*RECHECK_OLD)
    made.run("confirm", "--yes")
    made.run("recheck", "--yes")
    assert answer(made.folder) == ALL_DONE
    assert set(said(made.folder)["recheck"]["rows"]) == {f"{HUNT}-recheck-{one}" for one in ("1-1-old", "1-1", "2-1")}


# ---------------------------------------------------------------------------
# an arm a program made
# ---------------------------------------------------------------------------

#: A program that makes one arm by itself, whole or until its first run is stored.
ARM = OPEN + """\
def tell(done, total):
    if {cut}:
        raise KeyboardInterrupt
try:
    hunt.run_arm(h, "{arm}", [str(one["id"]) for one in c][:{cases}], "{under}", repeats=3, on_progress=tell)
except KeyboardInterrupt:
    pass
"""
#: Each command, the start it runs on, and an arm of its stages' words that is a program's: by a name Break never gives,
#: and by one it would give, to a candidate or a finding that is not there.
OWN = {
    "confirm-pilot": ("hunted", ("confirm", "--yes")),
    "confirm-control-pilot": ("hunted", ("confirm", "--yes")),
    "confirm-1-pilot": ("hunted", ("confirm", "--yes")),
    "reference-pilot": ("hunted", ("confirm", "--yes")),
    "recheck-pilot": ("confirmed", ("recheck", "--yes")),
    "recheck-old": ("confirmed", ("recheck", "--yes")),
    "confirm-9": ("hunted", ("confirm", "--yes")),
    "confirm-2-control": ("hunted", ("confirm", "--yes")),
    "reference-9": ("hunted", ("confirm", "--yes")),
    "recheck-1-9": ("confirmed", ("recheck", "--yes")),
}
NOT_BREAK_S = [arm for arm in OWN if not arm[-1].isdigit() and arm != "confirm-2-control"]


def program(made: Desk, arm: str, *, cut: bool, cases: int = 3) -> None:
    under = "" if arm.startswith("confirm-control") else "tool:lookup_order#1=timeout"
    made.python(ARM.format(arm=arm, cut=cut, cases=cases, under=under))


@pytest.mark.parametrize("arm", OWN)
def test_an_arm_a_program_began_and_left_is_no_command_s(arm: str, start: Starts, tmp_path: Path) -> None:
    on, command = OWN[arm]
    made = start(on, tmp_path / "desk")
    program(made, arm, cut=True)
    run = f"{HUNT}-{arm}"
    assert held(made.folder)[run] == 1
    shows = ("not recorded", [run])
    assert answer(made.folder) == shows
    made.run(*command)
    assert answer(made.folder) == shows
    made.run(*command)
    assert answer(made.folder) == shows, "asked again, too"


@pytest.mark.parametrize("arm", NOT_BREAK_S)
def test_an_arm_of_a_program_s_own_name_is_no_command_s_when_it_is_whole(arm: str, start: Starts,
                                                                       tmp_path: Path) -> None:
    on, command = OWN[arm]
    made = start(on, tmp_path / "desk")
    program(made, arm, cut=False)
    assert held(made.folder)[f"{HUNT}-{arm}"] == SIZE
    made.run(*command)
    assert answer(made.folder) == ("not recorded", [f"{HUNT}-{arm}"])


def test_a_control_of_a_program_s_own_is_not_the_hunt_s(start: Starts, tmp_path: Path) -> None:
    made = start("new", tmp_path / "desk")
    made.cut("hunt", "--yes", at=start.writes("hunt --yes", "new").rows[8] + 1)
    made.python(ARM.format(arm="control-pilot", cut=True, cases=3, under=""))
    made.run("hunt", "--hunt", HUNT, "--yes")
    assert answer(made.folder) == ("not recorded", [f"{HUNT}-control-pilot"])


def test_a_command_that_stops_does_not_take_a_program_s_arm_for_its_own(start: Starts, tmp_path: Path) -> None:
    """It ended with work left, and the arm a program left is not that work."""
    made = start("hunted", tmp_path / "desk")
    program(made, "confirm-9", cut=True)
    made.run("confirm", "--yes", exit=CODES["interrupted"], do=[{"what": "interrupt", "stored": 4}])
    assert said(made.folder)["confirm"]["rows"] == {f"{HUNT}-confirm-control": 4}
    made.run("confirm", "--yes")
    assert answer(made.folder) == ("not recorded", [f"{HUNT}-confirm-9"])


def test_an_arm_a_command_stopped_in_and_never_finished_leaves_the_rows_once_it_is_done(start: Starts,
                                                                                       tmp_path: Path) -> None:
    """An older Break can end a stage without an arm this one had begun in it. The command is done, and the arm is not:
    the rows said while it had stopped do not stand for an arm that was made for more."""
    made = start("confirmed", tmp_path / "desk")
    program(made, "confirm-9", cut=True)
    path = made.folder / "commands.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["commands"]["confirm"]["how"] = "stopped"
    data["commands"]["confirm"]["rows"][f"{HUNT}-confirm-9"] = 1
    path.write_text(json.dumps(data), encoding="utf-8")
    assert answer(made.folder) == ("ended", {"hunt": "done", "confirm": "stopped"})
    made.run("confirm", "--yes")
    assert said(made.folder)["confirm"]["how"] == "done"
    assert answer(made.folder) == ("not recorded", [f"{HUNT}-confirm-9"])


def test_an_arm_a_program_began_as_the_command_would_is_finished_by_it(start: Starts, tmp_path: Path) -> None:
    """`confirm-1` under the hunt's own candidate, on its cases: the command goes on with it, and it is the command's."""
    made = start("hunted", tmp_path / "desk")
    made.python(OPEN + "def tell(done, total):\n    raise KeyboardInterrupt\ntry:\n    hunt.run_arm(h, 'confirm-1', "
                "[str(one['id']) for one in c], confirm.read_candidates(h)[0], repeats=3, on_progress=tell)\n"
                "except KeyboardInterrupt:\n    pass\n")
    assert answer(made.folder) == ("not recorded", [f"{HUNT}-confirm-1"])
    made.run("confirm", "--yes")
    assert answer(made.folder) == ("ended", {"hunt": "done", "confirm": "done"})


# ---------------------------------------------------------------------------
# a run of another hunt
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("other", ["confirm-backup-control", "confirm-2-control", "confirm-7"])
def test_a_run_of_a_hunt_whose_name_begins_the_same_is_not_counted(other: str, start: Starts, tmp_path: Path) -> None:
    """Such as the control of a hunt named `desk-1-confirm-backup`: this hunt's own file does not name it."""
    made, run = start("hunted", tmp_path / "desk"), f"{HUNT}-{other}"
    shutil.copytree(made.folder / "store" / f"{HUNT}-control", made.folder / "store" / run)
    made.run("confirm", "--yes")
    assert answer(made.folder) == ("not recorded", [run])
