"""Two facts on every run Break stores: the agent's version, as another tool handed it over, and the function called.

`agent_version` is what the variable `POISSON_AGENT_VERSION` held as the command began, when that is 64 lowercase
hexadecimal characters, and null otherwise. `target` is the `module:name` that was loaded and called for the run: on the
old side of `recheck --old` that is `--old`'s, and it is null for a target a program made and handed over. Both are in
the run's own record, under `meta["poisson_break"]` in its row.

Held here, from the command and read back through Prove's own store:

- every run of `hunt` (its control, its search and its shrinking), `confirm` (its arms and its reference runs),
  `recheck`, both sides of `recheck --old`, and `rate` has both, a run that crashed and one not counted among them;
  `replay` and `doctor --run` store nothing;
- the variable is read once, before the agent is imported: an agent that sets it or takes it out changes nothing;
- a hunt, or a rate, taken up under another version: each run has the version its own command was handed;
- a variable that is missing, or holds anything but 64 lowercase hexadecimal characters, is null, and nothing is said;
- nothing else moves: not a name, a seed, a cell, a file of the hunt's or a printed document.

And from Python, where no command began, the variable is not read.
"""

from __future__ import annotations

import contextlib
import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
from poisson_prove.store import Store

from tests.commands_support import (
    MIXED,
    MIXED_CANDIDATES,
    MIXED_SETTINGS,
    Project,
    cases,
    cli,
    errors,
    files_under,
    notes,
    on,
    prepared,
    project,
    store_runs,
    stored,
)
from tests.rate_support import RATE, script
from tests.rate_support import project as rate_project
from tests.run_facts_targets import MEDDLED

VARIABLE = "POISSON_AGENT_VERSION"
ONE = "0123456789abcdef" * 4
TWO = "fedcba9876543210" * 4
DESK, OLD = "tests.commands_targets:desk", "tests.commands_targets:old_desk"
PRICES = {"input_per_million": 1.0, "output_per_million": 1.0}
#: A desk weak to `error` on its lookup, three cases, each run $0.001.
WEAK = cases(3, weak_to=["error"], tokens=[1000, 0])


def facts(proj: Project, hunt: str = "desk-1") -> dict[str, list[tuple[Any, Any]]]:
    """Each arm of a hunt, by its own word, to what each of its runs holds of the two."""
    return {run_id[len(hunt) + 1:]: [_two(row) for row in stored(proj, hunt, run_id[len(hunt) + 1:])]
            for run_id in store_runs(proj, hunt)}


def _two(row: Mapping[str, Any]) -> tuple[Any, Any]:
    held = row["meta"]["poisson_break"]
    assert "agent_version" in held and "target" in held, sorted(held)
    return held["agent_version"], held["target"]


def each(proj: Project, hunt: str = "desk-1") -> dict[str, set[tuple[Any, Any]]]:
    return {arm: set(rows) for arm, rows in facts(proj, hunt).items()}


def done(proj: Project, *words: str, version: str | None = None, code: int = 0, **env: str | None) -> Any:
    ran = cli(proj, *words, **{VARIABLE: version, **env})
    assert ran.exit == code, ran
    return ran


def set_cap(proj: Project, dollars: float) -> None:
    text = proj.settings.read_text(encoding="utf-8")
    new, count = re.subn(r'(?m)^"dollars" = .*$', f'"dollars" = {dollars!r}', text)
    assert count == 1, text
    proj.settings.write_text(new, encoding="utf-8")


# ---------------------------------------------------------------------------
# every stage of every command that stores a run
# ---------------------------------------------------------------------------


def test_every_run_of_a_hunt_a_confirm_and_a_recheck_has_both(tmp_path: Path) -> None:
    proj = project(tmp_path, WEAK)
    done(proj, "hunt", "--yes", version=ONE)
    assert each(proj) == {"control": {(ONE, DESK)}, "search": {(ONE, DESK)}}
    done(proj, "confirm", "--yes", version=TWO)
    done(proj, "recheck", "--yes", version=ONE)
    assert each(proj) == {"control": {(ONE, DESK)}, "search": {(ONE, DESK)}, "confirm-control": {(TWO, DESK)},
                          "confirm-1": {(TWO, DESK)}, "reference-1": {(TWO, DESK)}, "recheck-1-1": {(ONE, DESK)}}


def test_each_side_of_a_recheck_names_the_function_that_ran_there(tmp_path: Path) -> None:
    proj = project(tmp_path, WEAK)
    done(proj, "hunt", "--yes")
    done(proj, "confirm", "--yes")
    before = len(proj.runs())
    done(proj, "recheck", "--old", OLD, "--yes", version=TWO)
    held = each(proj)
    assert (held["recheck-1-1-old"], held["recheck-1-1"]) == ({(TWO, OLD)}, {(TWO, DESK)})
    called = [run["target"] for run in proj.runs()[before:]]
    assert called == ["old_desk"] * (len(called) // 2) + ["desk"] * (len(called) // 2) and called


def test_a_run_made_to_shrink_a_candidate_has_both(tmp_path: Path) -> None:
    """A pair is proposed first and shrunk to its smaller half, so the shrink stage has runs of its own."""
    proj = project(tmp_path, WEAK, search={"strategy": "tests.test_commands_none_counted:ProposesThePair"})
    done(proj, "hunt", "--yes", version=ONE)
    held = each(proj)
    assert set(held) == {"control", "search", "shrink"}
    assert set.union(*held.values()) == {(ONE, DESK)}


def test_every_draw_of_a_rate_has_both(tmp_path: Path) -> None:
    proj = rate_project(tmp_path)
    done(proj, "rate", "--yes", version=ONE)
    assert facts(proj, RATE) == {"rate": [(ONE, "tests.rate_targets:desk")] * 50}


def test_a_run_that_crashed_and_one_not_counted_have_both(tmp_path: Path) -> None:
    proj = rate_project(tmp_path)
    script(proj, crashed=[2], lost=[3])
    done(proj, "rate", "--yes", version=ONE)
    rows = stored(proj, RATE, "rate")
    assert sorted(str(row["outcome"]) for row in rows if row["outcome"] != "ok") == ["None", "failed"]
    assert {_two(row) for row in rows} == {(ONE, "tests.rate_targets:desk")}


def test_replay_and_doctor_store_nothing(tmp_path: Path) -> None:
    proj = project(tmp_path, WEAK)
    done(proj, "hunt", "--yes")
    done(proj, "confirm", "--yes")
    before, made = files_under(proj.hunts), len(proj.runs())
    done(proj, "replay", "1", version=ONE)
    done(proj, "doctor", "--run", "--yes", version=ONE)
    assert len(proj.runs()) == made + 2
    assert files_under(proj.hunts) == before


# ---------------------------------------------------------------------------
# when the variable is read
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("handed", [ONE, None], ids=["a version", "none"])
def test_an_agent_that_sets_or_clears_the_variable_changes_nothing(tmp_path: Path, handed: str | None) -> None:
    """It is set as the agent's module is imported, and set or taken out in every run."""
    here, old = "tests.run_facts_targets:desk", "tests.run_facts_targets:old_desk"
    proj = project(tmp_path, WEAK, entry=here)
    for words in (("hunt", "--yes"), ("confirm", "--yes"), ("recheck", "--old", old, "--yes")):
        done(proj, *words, version=handed)
    held = each(proj)
    assert held.pop("recheck-1-1-old") == {(handed, old)}
    assert set(held) == {"control", "search", "confirm-control", "confirm-1", "reference-1", "recheck-1-1"}
    assert set.union(*held.values()) == {(handed, here)}
    assert handed != MEDDLED


def test_an_old_agent_that_sets_the_variable_as_it_is_loaded_changes_nothing(tmp_path: Path) -> None:
    proj = project(tmp_path, WEAK)
    done(proj, "hunt", "--yes")
    done(proj, "confirm", "--yes")
    done(proj, "recheck", "--old", "tests.run_facts_targets:old_desk", "--yes", version=ONE)
    held = each(proj)
    assert held["recheck-1-1-old"] == {(ONE, "tests.run_facts_targets:old_desk")}
    assert held["recheck-1-1"] == {(ONE, DESK)}


@pytest.mark.parametrize("second", [TWO, None], ids=["another version", "none"])
def test_a_hunt_taken_up_under_another_version_has_each_runs_own(tmp_path: Path, second: str | None) -> None:
    proj = project(tmp_path, WEAK, limits={"dollars": 0.0085, **PRICES})
    done(proj, "hunt", "--yes", version=ONE, code=3)
    assert facts(proj) == {"control": [(ONE, DESK)] * 6, "search": [(ONE, DESK)] * 2}
    set_cap(proj, 100.0)
    ran = done(proj, "hunt", "--hunt", "desk-1", "--yes", version=second)
    held = facts(proj)
    assert held["control"] == [(ONE, DESK)] * 6
    assert sorted(held["search"], key=str) == sorted(
        [(ONE, DESK)] * 2 + [(second, DESK)] * (len(held["search"]) - 2), key=str)
    assert len(held["search"]) > 2
    assert errors(ran) == [] and len(notes(ran)) == 1, "the one note is that the tools are called for real"
    assert ONE not in ran.out + ran.err and TWO not in ran.out + ran.err


def test_a_rate_and_an_old_side_taken_up_under_another_version_have_each_runs_own(tmp_path: Path) -> None:
    proj = rate_project(tmp_path / "rate")
    script(proj, stop=[21])
    done(proj, "rate", "--yes", version=ONE, code=130)
    done(proj, "rate", "--yes", version=TWO)
    by_draw = {int(row["config"]["draw"]): _two(row)[0] for row in stored(proj, RATE, "rate")}
    assert [by_draw[draw] for draw in sorted(by_draw)] == [ONE] * 20 + [TWO] * 30

    proj = project(tmp_path / "recheck", WEAK, limits={"dollars": 100.0, **PRICES})
    done(proj, "hunt", "--yes")
    done(proj, "confirm", "--yes")
    set_cap(proj, (len(proj.runs()) + 4) * 0.001 + 0.0005)
    done(proj, "recheck", "--old", OLD, "--yes", version=ONE, code=3)
    assert facts(proj)["recheck-1-1-old"] == [(ONE, OLD)] * 4
    set_cap(proj, 100.0)
    done(proj, "recheck", "--old", OLD, "--yes", version=TWO)
    held = facts(proj)
    assert sorted(held["recheck-1-1-old"]) == sorted([(ONE, OLD)] * 4 + [(TWO, OLD)] * 5)
    assert held["recheck-1-1"] == [(TWO, DESK)] * 9


# ---------------------------------------------------------------------------
# what the variable may hold
# ---------------------------------------------------------------------------

NOT_A_VERSION = {
    "empty": "", "capitals": ONE.upper(), "one capital": ONE[:-1] + "F", "63 characters": ONE[:-1],
    "65 characters": ONE + "0", "a space before": " " + ONE, "a space after": ONE + " ", "a line end after": ONE + "\n",
    "a line end before": "\n" + ONE, "a letter past f": ONE[:-1] + "g", "digits of another script": "\u0661" * 64,
    "two of them": f"{ONE}\n{TWO}", "its algorithm before it": f"sha256:{ONE}",
}


@pytest.fixture(scope="module")
def with_none(tmp_path_factory: pytest.TempPathFactory) -> tuple[Project, Any]:
    proj = project(tmp_path_factory.mktemp("none"), WEAK)
    return proj, done(proj, "hunt", "--yes")


def _printed(ran: Any) -> tuple[str, str]:
    """What was printed, less the times, which are measured."""
    return tuple(re.sub(r"\b\d+(\.\d+)? (s|ms|min)\b", "<time>", text) for text in (ran.out, ran.err))  # type: ignore[return-value]


@pytest.mark.parametrize("held", NOT_A_VERSION.values(), ids=NOT_A_VERSION.keys())
def test_what_is_no_version_is_null_and_nothing_is_said(tmp_path: Path, with_none: tuple[Project, Any],
                                                        held: str) -> None:
    proj = project(tmp_path, WEAK)
    ran = done(proj, "hunt", "--yes", version=held)
    assert set.union(*each(proj).values()) == {(None, DESK)}
    assert _printed(ran) == _printed(with_none[1])


def test_with_no_variable_it_is_null(with_none: tuple[Project, Any]) -> None:
    assert set.union(*each(with_none[0]).values()) == {(None, DESK)}


# ---------------------------------------------------------------------------
# nothing else moves
# ---------------------------------------------------------------------------


def _less_the_two(row: Mapping[str, Any]) -> dict[str, Any]:
    """A row's facts that do not depend on the clock, without the two."""
    record = {key: value for key, value in row["meta"]["poisson_break"].items()
              if key not in ("agent_version", "target")}
    return {"record": record, "seed": int(row["seed"]), "cell": row["config_hash"], "config": dict(row["config"]),
            "repeat": int(row["replicate_index"]), "outcome": str(row["outcome"])}


def _document(ran: Any) -> Any:
    held = json.JSONDecoder().raw_decode(ran.out[ran.out.rindex('{\n  "schema"'):])[0]
    return re.sub(r'"(gap_days|seconds)": [0-9.e-]+', "", json.dumps(held))


def test_a_version_moves_no_name_seed_cell_file_or_document(tmp_path: Path) -> None:
    """The same commands, with a version and without: they differ in the runs' `agent_version` and nowhere else."""
    walk: Sequence[tuple[str, ...]] = (("hunt", "--yes", "--json"), ("confirm", "--yes", "--json"),
                                       ("recheck", "--old", OLD, "--yes", "--json"), ("findings", "1", "--json"))
    said, rows, arms, files = [], [], [], []
    for version in (ONE, None):
        folder = tmp_path / str(version is None)
        proj = project(folder, WEAK)
        said.append([_document(done(proj, *words, version=version)).replace(str(folder), "") for words in walk])
        rows.append({run: [_less_the_two(row) for row in stored(proj, "desk-1", run[len("desk-1-"):])]
                     for run in store_runs(proj, "desk-1")})
        arms.append(json.loads((proj.hunt("desk-1") / "hunt.json").read_text(encoding="utf-8")))
        files.append(sorted(name for name in files_under(proj.hunts) if "/store/" not in name))
        for name, held in files_under(proj.hunts).items():
            if not name.endswith(".parquet"):
                assert ONE.encode() not in held, name
    assert said[0] == said[1] and ONE not in json.dumps(said)
    assert "agent_version" not in json.dumps(said)
    assert rows[0] == rows[1] and {"desk-1-search", "desk-1-recheck-1-1-old"} <= set(rows[0])
    assert files[0] == files[1]
    for held in arms:
        held.pop("created")
    assert arms[0] == arms[1]


# ---------------------------------------------------------------------------
# from Python, where no command began
# ---------------------------------------------------------------------------


def test_from_python_the_variable_is_not_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(VARIABLE, ONE)
    proj = project(tmp_path, MIXED, **MIXED_SETTINGS)
    prepared(proj, MIXED_CANDIDATES)  # `open_hunt` on what `load_target` loaded, and `control`
    assert each(proj) == {"control": {(None, DESK)}}


def _opened(proj: Project, target: Any, **given: Any) -> Any:
    from poisson_break.hunt import open_hunt
    from poisson_break.settings import load, read_cases

    settings = load(proj.settings)
    return open_hunt(settings, target=target, cases=read_cases(Path(settings.target.cases)), **given)


def test_a_target_a_program_made_has_no_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Neither the settings' entry, which is another function's name, nor a name the object says of itself."""
    from poisson_break.hunt import RolloutTarget, control
    from tests.commands_targets import TOOLS, old_desk

    monkeypatch.setenv(VARIABLE, ONE)
    proj = project(tmp_path, WEAK)
    made = RolloutTarget(old_desk, tools=TOOLS)
    made.entry = made.target = "somewhere:else"  # type: ignore[attr-defined]
    with contextlib.chdir(proj.folder):
        control(_opened(proj, made))
    assert each(proj) == {"control": {(None, None)}}


def test_an_old_target_a_program_made_has_no_name_and_the_new_one_has_its_own(tmp_path: Path) -> None:
    from poisson_break.confirm import confirm, recheck, write_candidates
    from poisson_break.changes import parse
    from poisson_break.hunt import RolloutTarget, control, load_target
    from poisson_break.settings import load
    from tests.commands_targets import TOOLS, old_desk

    proj = project(tmp_path, WEAK)
    with contextlib.chdir(proj.folder):
        h = _opened(proj, load_target(load(proj.settings)))
        control(h)
        write_candidates(h, [parse(on("error"))])
        confirm(h)
        recheck(h, old=RolloutTarget(old_desk, tools=TOOLS))
    held = each(proj)
    assert (held["recheck-1-1-old"], held["recheck-1-1"]) == ({(None, None)}, {(None, DESK)})
    store = Store(proj.hunt("desk-1") / "store")
    assert store.manifest("desk-1-recheck-1-1-old").target_id == DESK, "a manifest needs a name: the settings' entry"
