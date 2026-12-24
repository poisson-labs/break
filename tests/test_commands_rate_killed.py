"""A rate whose process was killed as its run was being made in the store, and one whose stored rows cannot be read.

The store makes a run's folder and then writes its manifest. Killed between the two, the folder is there with no
manifest and no row; killed while the manifest was being written, its temporary file is there too. Here a rate is
stopped by Ctrl-C at its first run, and its run's folder is then left as that kill leaves it. The rate is one that can
be finished: `rate` finishes it with the draws its design gives, and until then `rate --again` is refused and names
the command that finishes it.

Rows that are stored and cannot be read are another thing: no draw of such a rate can be told from one not made, so it
cannot be finished. `rate` says so in one line and runs nothing, and `rate --again` makes a new rate and leaves the old
one as it is.
"""

from __future__ import annotations

from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from tests.commands_support import files_under, hunt_names, refused_once
from tests.rate_support import AGAIN, RATE, Project, about, drawn, expected, measured, nexts, notes, project, rate, script

SECOND = "desk-rate-2"
FINISH = f"poisson-break rate --hunt {RATE}"
RUN = f"{RATE}-rate"

LEFT = {"its folder alone": (), "its folder and a manifest half written": ("manifest.json.tmp",)}


def run_folder(p: Project) -> Path:
    return p.hunt(RATE) / "store" / RUN


def killed_as_its_run_was_made(tmp_path: Path, also: tuple[str, ...]) -> Project:
    p = project(tmp_path)
    script(p, stop=[1])
    measured(p, code=130)
    assert sorted(path.name for path in run_folder(p).iterdir()) == ["episodes", "manifest.json"]
    assert not list((run_folder(p) / "episodes").iterdir()) and not p.runs()
    (run_folder(p) / "manifest.json").unlink()
    for name in also:
        (run_folder(p) / name).write_text('{"run_id": "desk-ra', encoding="utf-8")
    return p


@pytest.mark.parametrize("also", LEFT.values(), ids=LEFT.keys())
def test_a_rate_killed_as_its_run_was_being_made_is_finished(tmp_path: Path, also: tuple[str, ...]) -> None:
    p = killed_as_its_run_was_made(tmp_path, also)
    measured(p)
    assert about(p)["state"] == "finished" and hunt_names(p) == [RATE]
    assert drawn(p) == expected(p) and len(p.runs()) == 50


@pytest.mark.parametrize("also", LEFT.values(), ids=LEFT.keys())
def test_until_it_is_finished_a_new_rate_is_refused_and_the_command_named_finishes_it(
        tmp_path: Path, also: tuple[str, ...]) -> None:
    p = killed_as_its_run_was_made(tmp_path, also)
    left = files_under(p.hunts)
    ran = rate(p, "--again", "--yes")
    assert refused_once(ran, 1) == f"error: {RATE} is not finished (0 of 50 draws)"
    assert nexts(ran) == [FINISH]
    assert files_under(p.hunts) == left and not p.runs()
    measured(p, "--hunt", RATE, "--yes")
    assert about(p)["state"] == "finished" and drawn(p) == expected(p)


def test_a_folder_that_holds_anything_else_is_not_cleared(tmp_path: Path) -> None:
    """Only what the kill leaves is taken for it: a run's folder with a file nobody knows is left as it is."""
    p = killed_as_its_run_was_made(tmp_path, ())
    (run_folder(p) / "notes.txt").write_text("kept", encoding="utf-8")
    left = files_under(p.hunts)
    ran = rate(p, "--yes")
    assert ran.exit == 1 and files_under(p.hunts) == left and not p.runs()


# ---------------------------------------------------------------------------
# stored rows that cannot be read
# ---------------------------------------------------------------------------


def _meta_set(p: Project, text: str) -> None:
    """Every stored row's `meta` becomes this text; each part's footer still counts its rows."""
    for part in sorted((run_folder(p) / "episodes").glob("*.parquet")):
        table = pq.read_table(part)
        place = table.schema.get_field_index("meta")
        pq.write_table(table.set_column(place, table.schema.field("meta"), pa.array([text] * table.num_rows)), part)


UNREADABLE = {
    "rows that are not JSON": lambda p: _meta_set(p, "{"),
    "rows with no record": lambda p: _meta_set(p, "{}"),
    "rows with no manifest": lambda p: (run_folder(p) / "manifest.json").unlink(),
}


def stopped_then(tmp_path: Path, how: str) -> Project:
    p = project(tmp_path)
    script(p, stop=[31])
    measured(p, code=130)
    UNREADABLE[how](p)
    return p


@pytest.mark.parametrize("how", UNREADABLE)
def test_a_rate_whose_stored_rows_cannot_be_read_says_so_and_runs_nothing(tmp_path: Path, how: str) -> None:
    p = stopped_then(tmp_path, how)
    left = files_under(p.hunts)
    for words, then in ((("--yes",), AGAIN), (("--hunt", RATE, "--yes"), "poisson-break rate")):
        ran = rate(p, *words)
        line = refused_once(ran, 1)
        assert RUN in line, line
        assert nexts(ran) == [then]
        assert files_under(p.hunts) == left and len(p.runs()) == 30


@pytest.mark.parametrize("how", UNREADABLE)
def test_a_new_rate_may_be_made_beside_one_whose_stored_rows_cannot_be_read(tmp_path: Path, how: str) -> None:
    p = stopped_then(tmp_path, how)
    left = files_under(p.hunt(RATE))
    ran = measured(p, "--again", "--yes")
    assert any(RUN in note and note.endswith("so it is left as it is") for note in notes(ran)), ran
    assert hunt_names(p) == [RATE, SECOND] and files_under(p.hunt(RATE)) == left
    assert about(p, SECOND)["state"] == "finished" and drawn(p, SECOND) == expected(p, SECOND)
    assert len(p.runs()) == 30 + 50
