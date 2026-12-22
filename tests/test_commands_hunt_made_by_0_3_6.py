"""A hunt Break 0.3.6 made is opened, taken up and rechecked as 0.3.6 does it.

`tests/made_by_0_3_6/hunts.zip` holds two project folders, each written by `poisson-break` 0.3.6 as installed from
PyPI, with the desk of `tests/commands_targets.py` as the agent, six cases weak to `error`, each run priced at $0.001:

- `stopped`: `hunt --yes --name desk-1` under a cap of $0.0165, which stops the search after four of its runs
  (exit 3);
- `finished`: `hunt --yes --name desk-1` and `confirm --yes` under a cap of $100: one candidate, confirmed, finding 1
  written and its reference arm run.

Nothing in the archive was edited afterwards. `tests/made_by_0_3_6/expected.json` is what 0.3.6 itself then did with a
copy of each: every command's exit code and output, and what the hunt's folder held afterwards (`state` below), with
the folder the copy stood in written as `<folder>`. The commands are the ones run here, in this order:

- on `stopped`, with the cap raised to $100: `hunt --hunt desk-1 --yes`;
- on `finished`: `findings --json`, `findings 1 --json`, `hunt --hunt desk-1 --yes --json`, `confirm --yes --json`,
  `replay 1 --json`, `recheck --yes --json`.

Held here: this version gives the same exit codes, the same stored rows on the same seeds, the same candidates,
proposals and finding files, and the same printed documents. Of a recheck's document the numbers Trace computes are
left to Trace's own tests; what Break decides is compared.

What is held is that the two versions agree, not that each end is the right one: taken up again, the stopped hunt
makes no run for the four proposals its log lists and its store lacks, in 0.3.6 and here.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import Project, cli, files_under, opened, refused_once
from tests.conftest import REPO

MADE = REPO / "tests" / "made_by_0_3_6"
EXPECTED: dict[str, Any] = json.loads((MADE / "expected.json").read_text(encoding="utf-8"))

#: The keys of one finding in a recheck's document that Trace computes; the rest are Break's.
TRACES_OWN = ("lo", "hi", "p", "adjusted_p", "repeats_needed", "gap_days")


def unpacked(folder: Path, which: str) -> Project:
    with zipfile.ZipFile(MADE / "hunts.zip") as archive:
        archive.extractall(folder, [name for name in archive.namelist() if name.startswith(which + "/")])
    home = folder / which / "home"
    home.mkdir()
    return Project(folder=folder / which / "project", home=home, runs_log=folder / which / "runs.jsonl")


def state(proj: Project) -> dict[str, Any]:
    """What the hunt's folder holds: each arm's rows as case, condition, repeat, seed, outcome, kind and stage, the
    arms and stages `hunt.json` names, and the candidates, the proposals and the finding files as text."""
    from poisson_prove.store import Store

    hunt = proj.hunt("desk-1")
    store = Store(hunt / "store")
    arms: dict[str, list[list[Any]]] = {}
    for run_id in sorted(store.runs()):
        rows = []
        for row in store.read(run_id).to_dict("records"):
            record = row["meta"]["poisson_break"]
            rows.append([record["case"], record["condition"]["name"], int(row["replicate_index"]), int(row["seed"]),
                         row["outcome"] if isinstance(row["outcome"], str) else None, record["failure"]["kind"],
                         record["stage"]])
        arms[run_id] = sorted(rows, key=lambda row: (row[0], row[1], row[2]))
    about = json.loads((hunt / "hunt.json").read_text(encoding="utf-8"))
    out: dict[str, Any] = {"arms": arms, "stages": about["stages"], "cases": about["cases"],
                           "arm_table": dict(sorted(about["arms"].items()))}
    for name in ("candidates.json", "proposals.jsonl"):
        out[name] = (hunt / name).read_text(encoding="utf-8") if (hunt / name).exists() else None
    findings = hunt / "findings"
    out["findings"] = ({path.name: path.read_text(encoding="utf-8") for path in sorted(findings.glob("*.toml"))}
                       if findings.exists() else {})
    return out


def printed(ran: Any, folder: Path) -> str:
    return str(ran.out).replace(str(folder), "<folder>")


def rounded(value: Any) -> Any:
    """A printed document with each number that is not whole held to nine places: a sum of dollars differs in its
    last place between Python 3.11 and later, which sum floats differently."""
    if isinstance(value, dict):
        return {key: rounded(item) for key, item in value.items()}
    if isinstance(value, list):
        return [rounded(item) for item in value]
    return round(value, 9) if isinstance(value, float) else value


def result_lines(text: str) -> list[str]:
    """The result of a command printed as text: from its verdict's line on, without the plan above it."""
    lines = text.splitlines()
    first = next(place for place, line in enumerate(lines) if not line.startswith(("plan", " ")))
    return [" ".join(line.split()) for line in lines[first:]]


def test_the_archive_is_as_0_3_6_wrote_it(tmp_path: Path) -> None:
    """Both hunts name no commit of this repository's work and no version but 0.3.6, and the stopped one stopped in
    its search."""
    for which, stages in (("stopped", ["control", "search"]), ("finished", ["control", "search", "confirm",
                                                                             "reference"])):
        proj = unpacked(tmp_path, which)
        about = json.loads((proj.hunt("desk-1") / "hunt.json").read_text(encoding="utf-8"))
        assert about["schema"] == "poisson_break.hunt/1" and about["stages"] == stages
        manifests = [json.loads(path.read_text(encoding="utf-8"))
                     for path in (proj.hunt("desk-1") / "store").glob("*/manifest.json")]
        assert manifests and {m["environment"]["poisson_break_version"] for m in manifests} == {"0.3.6"}
    stopped = unpacked(tmp_path / "again", "stopped")
    assert len(state(stopped)["arms"]["desk-1-search"]) == 4
    assert not (stopped.hunt("desk-1") / "candidates.json").exists()


def test_a_hunt_0_3_6_stopped_is_taken_up_to_the_same_end(tmp_path: Path) -> None:
    proj = unpacked(tmp_path, "stopped")
    text = proj.settings.read_text(encoding="utf-8")
    assert '"dollars" = 0.0165' in text
    proj.settings.write_text(text.replace('"dollars" = 0.0165', '"dollars" = 100.0'), encoding="utf-8")
    assert dict(opened(proj, "desk-1").stored()) == {"control": 12, "search": 4}

    ran = cli(proj, "hunt", "--hunt", "desk-1", "--yes")
    assert ran.exit == EXPECTED["stopped_resume_exit"] == 0, ran
    assert state(proj) == EXPECTED["stopped_resumed"]
    assert result_lines(str(ran.out)) == result_lines(EXPECTED["stopped_resume_out"])
    made = [(run["case"], run["seed"]) for run in proj.runs()]
    rows = EXPECTED["stopped_resumed"]["arms"]["desk-1-search"]
    assert len(made) == len(rows) - 4, "only the runs the stopped search lacked were made"
    assert set(made) <= {(row[0], row[3]) for row in rows}


@pytest.fixture(scope="module")
def finished(tmp_path_factory: pytest.TempPathFactory) -> tuple[Project, dict[str, Any]]:
    """The finished hunt with the six commands run on it, in the order 0.3.6 ran them."""
    folder = tmp_path_factory.mktemp("finished")
    proj = unpacked(folder, "finished")
    before = state(proj)
    ran: dict[str, Any] = {"before": before, "folder": folder}
    for key, words in (("findings", ("findings", "--json")), ("finding_1", ("findings", "1", "--json")),
                       ("resume", ("hunt", "--hunt", "desk-1", "--yes", "--json")),
                       ("confirm_again", ("confirm", "--yes", "--json")),
                       ("replay", ("replay", "1", "--json")),
                       ("recheck", ("recheck", "--yes", "--json"))):
        ran[key] = cli(proj, *words)
        if key == "replay":
            ran["before_recheck"] = state(proj)
    return proj, ran


def test_a_hunt_0_3_6_finished_opens_with_every_arm_it_stored(finished: tuple[Project, dict[str, Any]]) -> None:
    _proj, ran = finished
    before = ran["before"]
    assert {arm: len(rows) for arm, rows in before["arms"].items()} == {
        "desk-1-control": 12, "desk-1-search": 12, "desk-1-confirm-control": 18, "desk-1-confirm-1": 18,
        "desk-1-reference-1": 18}
    assert list(before["findings"]) == ["1.toml"]


@pytest.mark.parametrize("key", ["findings", "finding_1", "resume", "confirm_again", "replay"])
def test_reading_and_taking_up_a_hunt_0_3_6_finished_prints_what_0_3_6_prints(finished: tuple[Project, dict[str, Any]],
                                                                              key: str) -> None:
    _proj, ran = finished
    assert ran[key].exit == EXPECTED[f"finished_{key}_exit"] == 0, ran[key]
    assert rounded(json.loads(printed(ran[key], ran["folder"]))) == rounded(json.loads(EXPECTED[f"finished_{key}_out"]))


def test_reading_and_taking_up_a_finished_hunt_runs_and_writes_nothing(finished: tuple[Project, dict[str, Any]]) -> None:
    """Before the recheck: every arm is as 0.3.6 stored it, and the only runs made are the replay's one."""
    _proj, ran = finished
    assert ran["before_recheck"] == ran["before"]


def test_a_finding_of_0_3_6_is_rechecked_on_the_same_runs_to_the_same_answer(finished: tuple[Project,
                                                                                            dict[str, Any]]) -> None:
    proj, ran = finished
    assert ran["recheck"].exit == EXPECTED["finished_recheck_exit"] == 0, ran["recheck"]
    assert state(proj) == EXPECTED["finished_after"]
    got = json.loads(printed(ran["recheck"], ran["folder"]))
    expected = json.loads(EXPECTED["finished_recheck_out"])
    for document in (got, expected):
        for finding in document["findings"]:
            for key in TRACES_OWN:
                finding.pop(key)
    assert rounded(got) == rounded(expected)


def reversed_cases(proj: Project) -> None:
    path = proj.folder / "cases.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    assert len(lines) == 6
    path.write_text("".join(reversed(lines)), encoding="utf-8")


def test_a_hunt_0_3_6_stopped_is_taken_up_the_same_with_its_cases_in_another_order(tmp_path: Path) -> None:
    proj = unpacked(tmp_path, "stopped")
    text = proj.settings.read_text(encoding="utf-8")
    proj.settings.write_text(text.replace('"dollars" = 0.0165', '"dollars" = 100.0'), encoding="utf-8")
    reversed_cases(proj)

    ran = cli(proj, "hunt", "--hunt", "desk-1", "--yes")
    assert ran.exit == EXPECTED["stopped_resume_exit"] == 0, ran
    assert state(proj) == EXPECTED["stopped_resumed"], "the hunt goes on in its own order of cases"
    assert result_lines(str(ran.out)) == result_lines(EXPECTED["stopped_resume_out"])


def test_a_finding_of_0_3_6_is_rechecked_the_same_with_the_cases_in_another_order(tmp_path: Path) -> None:
    proj = unpacked(tmp_path, "finished")
    reversed_cases(proj)

    ran = cli(proj, "recheck", "--yes", "--json")
    assert ran.exit == EXPECTED["finished_recheck_exit"] == 0, ran
    assert state(proj) == EXPECTED["finished_after"]


@pytest.mark.parametrize("words", [("hunt", "--hunt", "desk-1", "--dry-run"), ("hunt", "--hunt", "desk-1", "--yes"),
                                   ("findings",), ("confirm", "--yes"), ("recheck", "--dry-run"),
                                   ("recheck", "--yes")])
def test_a_hunt_with_a_stored_row_cut_short_is_refused_in_one_line_by_each_command(tmp_path: Path,
                                                                                    words: tuple[str, ...]) -> None:
    proj = unpacked(tmp_path, "finished")
    part = sorted((proj.hunt("desk-1") / "store" / "desk-1-control" / "episodes").glob("*.parquet"))[0]
    part.write_bytes(part.read_bytes()[:40])
    before = files_under(proj.hunt("desk-1"))

    ran = cli(proj, *words)
    told = refused_once(ran, 1)
    assert "store" in told and "could not be read" in told, ran
    assert "unexpected failure" not in str(ran.err)
    assert proj.runs() == [], "nothing is run on a hunt that cannot be read"
    assert files_under(proj.hunt("desk-1")) == before
