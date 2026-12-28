"""`recheck`: the findings run on the agent as it is now, and Trace's answer for each, from the command.

Invariants held here (the commands module):
- BK8.14  `recheck --check` exits 4 when any finding fails more, and `--strict` adds too small to tell; Trace missing is
          one line before any run.
- BK8.13  The plan is shown and asked before any run, and `--dry-run` runs nothing.
- BK8.9   "Break calls your tools for real" after the plan, as a `note:` on stderr.
- BK8.2   `--json` is one strict document, with the same exit code (4 included).
- BK8.7   `recheck` works with no hunt named; the full report's command names runs, never a hash.
- Report  Per finding, one of the four phrases, with the rates before and now as the look prints them, and the Trace
          command for its full report; `--old ENTRY` runs the old and the new agent side by side.

One finding, `error` on the look-up, confirmed through the library on a desk failing a tenth of its control runs and
six tenths of its runs under `error`. The agent changed is the environment's: `BREAK_TEST_MENDED=1` mends it (it fails
less), `BREAK_TEST_WEAK=1.0` makes it worse (it fails more), and nothing set leaves it as it was, where the pinned
Trace says the first recheck is too small to tell.

Also held here: the gap is a detail line in days, to one decimal below ten days and whole from ten, from Trace's
`gap_seconds` over 86,400, and no line under `--old`; `recheck` with no finding written is refused, exit 1, with the
`confirm` command as its `next:`; under `--json` only the result's document, and the plan's when it is the result;
"start?" answered no says `stopped  nothing was run` and exits 0; `--dry-run` writes nothing; the schema
`poisson_break.recheck-result/1`.
"""

from __future__ import annotations

import contextlib
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import (
    CODES,
    PROG,
    REAL,
    Project,
    cases,
    child_env,
    cli,
    detail,
    errors,
    files_under,
    paths_under,
    findings_of,
    hashes,
    holds_number,
    json_document,
    nexts,
    no_two_alike,
    notes,
    on,
    opened,
    prepared,
    project,
    refused_once,
    result_of,
    results,
    store_runs,
    verdict,
    written_rate,
)
from tests.test_commands_confirm import stand_in

RECHECK = cases(12, rate=0.1, weak=0.6, weak_to=["error"])
SETTINGS: dict[str, Any] = {"confirm": {"repeats": 4}, "search": {"control_repeats": 3, "runs": 400}}


def with_a_finding(tmp_path: Path) -> Project:
    from poisson_break.confirm import confirm

    proj = project(tmp_path, RECHECK, **SETTINGS)
    prepared(proj, (on("error"),))
    with contextlib.chdir(proj.folder):
        done = confirm(opened(proj, "desk-1"))
    assert [f.number for f in done.findings] == [1]
    return proj


def line_of(ran: Any) -> str:
    block = result_of(ran, "rechecked")
    found = [line for line in detail(block) if line.split()[:2] == ["1", on("error")]]
    assert len(found) == 1, block
    return found[0]


def recheck_runs(proj: Project) -> list[str]:
    return [r for r in store_runs(proj, "desk-1") if "-recheck-" in r]


@pytest.fixture(scope="module")
def finding(tmp_path_factory: pytest.TempPathFactory) -> Project:
    return with_a_finding(tmp_path_factory.mktemp("recheck"))


# ---------------------------------------------------------------------------
# the four phrases and --check
# ---------------------------------------------------------------------------


def asked_of_trace(proj: Project, old: str, new: str) -> dict[str, Any]:
    """Trace's own answer for two of the hunt's runs: its command called directly here, as Break calls it (failed
    runs counted, every case, the settings' largest difference), from the project's folder on the hunt's store."""
    done = subprocess.run([sys.executable, "-m", "poisson_trace", "fix-check", old, new, "--store",
                           str(proj.hunt("desk-1") / "store"), "--event", "failed", "--inputs", "all",
                           "--max-mde", "0.2", "--json"],
                          cwd=proj.folder, env=child_env(proj), stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, timeout=240)
    document: dict[str, Any] = json.loads(done.stdout)
    assert document["schema"].startswith("poisson-trace.fix-check/"), done
    return document


def test_the_agent_mended_fails_less_and_the_numbers_are_trace_s(finding: Project) -> None:
    """The two shares on the finding's line are Trace's: its failed runs over its runs for the reference run and for
    the recheck's, from a direct call of Trace's command on those two runs, not counted here from the rows. The line
    is held whole: the finding's number, its condition, the phrase, the share before and then the share now, each as
    a rate is written. The two shares do not print alike, so one in the other's place is seen."""
    made = recheck_runs(finding)
    ran = cli(finding, "recheck", "--yes", BREAK_TEST_MENDED="1")
    assert ran.exit == CODES["done"], ran
    final = results(ran.out)[-1]
    assert final[0].startswith("rechecked  "), ran
    (latest,) = [r for r in recheck_runs(finding) if r not in made]
    document = asked_of_trace(finding, "desk-1-reference-1", latest)
    assert (document["verdict"], document["direction"]) == ("different", "failed less in new"), document
    counted = document["rows"]
    assert counted["old"]["runs"] == counted["new"]["runs"] == 12 * 4, counted
    shown = {"before": written_rate(counted["old"]["failed"] / counted["old"]["runs"]),
             "now": written_rate(counted["new"]["failed"] / counted["new"]["runs"])}
    no_two_alike(shown)
    assert line_of(ran) == f"  1  {on('error')}  fails less  {shown['before']} before · {shown['now']} now"
    assert ["condition", "verdict", "rate"] in [line.split() for line in results(ran.out)[-1]], ran


def test_with_check_the_agent_mended_exits_0(finding: Project) -> None:
    ran = cli(finding, "recheck", "--yes", "--check", BREAK_TEST_MENDED="1")
    assert ran.exit == CODES["done"], ran
    assert "fails less" in line_of(ran)


def test_with_check_a_finding_that_fails_more_exits_4(finding: Project) -> None:
    """BK8.14: the check asked for did not pass. The result is still printed, with the phrase on the finding's line."""
    ran = cli(finding, "recheck", "--yes", "--check", BREAK_TEST_WEAK="1.0")
    assert ran.exit == CODES["check"], ran
    assert "fails more" in line_of(ran)
    assert "Traceback" not in ran.err


def test_without_check_a_finding_that_fails_more_exits_0(finding: Project) -> None:
    ran = cli(finding, "recheck", "--yes", BREAK_TEST_WEAK="1.0")
    assert ran.exit == CODES["done"], ran
    assert "fails more" in line_of(ran)


def test_under_json_a_failed_check_is_one_document_and_still_exits_4(finding: Project) -> None:
    ran = cli(finding, "recheck", "--yes", "--check", "--json", BREAK_TEST_WEAK="1.0")
    assert ran.exit == CODES["check"], ran
    document = json_document(ran)
    assert list(document)[:3] == ["schema", "verdict", "sentence"]
    assert document["verdict"] == "rechecked"


def test_too_small_to_tell_fails_the_check_only_under_strict(tmp_path: Path) -> None:
    """The agent as it was, rechecked once with `--check` and once with `--check --strict`, each the first recheck of a
    fresh hunt, which the pinned Trace calls too small to tell: exit 0, then exit 4."""
    plain = with_a_finding(tmp_path / "plain")
    ran = cli(plain, "recheck", "--yes", "--check")
    assert "too small to tell" in line_of(ran), ran
    assert ran.exit == CODES["done"], ran
    strict = with_a_finding(tmp_path / "strict")
    ran = cli(strict, "recheck", "--yes", "--check", "--strict")
    assert "too small to tell" in line_of(ran), ran
    assert ran.exit == CODES["check"], ran


def test_strict_without_check_changes_no_exit_code(finding: Project) -> None:
    ran = cli(finding, "recheck", "--yes", "--strict", BREAK_TEST_WEAK="1.0")
    assert ran.exit == CODES["done"], ran


# ---------------------------------------------------------------------------
# what a recheck shows
# ---------------------------------------------------------------------------


def test_each_finding_s_full_report_is_trace_s_command_naming_runs_not_hashes(finding: Project) -> None:
    made = recheck_runs(finding)
    ran = cli(finding, "recheck", "--yes", BREAK_TEST_MENDED="1")
    (latest,) = [r for r in recheck_runs(finding) if r not in made and not r.endswith("-old")]
    shown = "\n".join(results(ran.out)[-1])
    commands = [shlex.split(m) for m in re.findall(r"(poisson-trace fix-check .*\S)", shown)]
    assert commands, shown
    words = commands[-1]
    assert words[2:4] == ["desk-1-reference-1", latest], words
    assert hashes((ran.out + ran.err).replace(str(finding.folder.parent), "")) == []


def test_old_runs_the_old_and_the_new_agent_side_by_side(finding: Project) -> None:
    """`recheck --old ENTRY`: the old agent's arm beside the new one's, under the recheck's number, and the old agent's
    own runs among what was made."""
    made = len(finding.runs())
    ran = cli(finding, "recheck", "--yes", "--old", "tests.commands_targets:old_desk", BREAK_TEST_MENDED="1")
    assert ran.exit == CODES["done"], ran
    runs = recheck_runs(finding)
    olds = [r for r in runs if r.endswith("-old")]
    assert olds, runs
    assert olds[-1][: -len("-old")] in runs
    assert {r["target"] for r in finding.runs()[made:]} == {"desk", "old_desk"}
    assert "fails less" in line_of(ran)
    assert not [line for line in detail(result_of(ran, "rechecked")) if re.search(r"\bdays?\b", line)], \
        "side by side, with no gap in days"


def test_each_side_s_manifest_names_the_function_that_ran_there(tmp_path: Path) -> None:
    """The old side's names `--old`'s, at the manifest's `target_id` and in the plan it keeps, and so does nothing else
    the hunt stores."""
    from poisson_prove.store import Store

    here, old = "tests.commands_targets:desk", "tests.commands_targets:old_desk"
    proj = with_a_finding(tmp_path)
    ran = cli(proj, "recheck", "--yes", "--old", old)
    assert ran.exit == CODES["done"], ran
    store = Store(proj.hunt("desk-1") / "store")
    manifests = {run: store.manifest(run) for run in store.runs()}
    sides = [run for run in manifests if run.endswith("-old")]
    assert sides and all(run[: -len("-old")] in manifests for run in sides), sorted(manifests)
    assert {run: manifests[run].target_id for run in manifests} == {
        run: old if run in sides else here for run in manifests}
    planned = {run: made.environment["sweep"]["target_id"] for run, made in manifests.items()
               if "sweep" in made.environment}
    assert set(sides) <= set(planned)
    assert planned == {run: manifests[run].target_id for run in planned}


def test_the_note_follows_the_plan(finding: Project) -> None:
    ran = cli(finding, "recheck", "--yes", BREAK_TEST_MENDED="1")
    assert results(ran.out)[0][0].startswith("plan  ")
    assert [n for n in notes(ran) if REAL in n], ran.err


# ---------------------------------------------------------------------------
# the plan, refusals and which hunt
# ---------------------------------------------------------------------------


def test_a_dry_run_shows_the_plan_and_runs_nothing(finding: Project) -> None:
    arms = recheck_runs(finding)
    runs = len(finding.runs())
    ran = cli(finding, "recheck", "--dry-run")
    assert ran.exit == CODES["done"], ran
    assert verdict(ran)[0] == "plan"
    assert recheck_runs(finding) == arms and len(finding.runs()) == runs


def test_without_a_terminal_and_without_yes_the_plan_is_shown_and_refused(finding: Project) -> None:
    arms = recheck_runs(finding)
    ran = cli(finding, "recheck")
    assert ran.exit == CODES["refused"], ran
    assert verdict(ran)[0] == "plan"
    assert len(errors(ran)) == 1 and "--yes" in errors(ran)[0]
    assert recheck_runs(finding) == arms


def test_a_recheck_begun_the_other_way_is_refused_before_its_plan(tmp_path: Path) -> None:
    """It stopped short without the old agent, so it is not finished with it."""
    from tests.commands_hunts import stopped_recheck

    proj = stopped_recheck(tmp_path)
    for words in (("--yes",), ("--dry-run",)):
        ran = cli(proj, "recheck", *words, "--old", "tests.commands_targets:old_desk")
        assert (ran.exit, ran.out) == (CODES["refused"], ""), ran
        assert len(errors(ran)) == 1 and "stopped short" in errors(ran)[0], ran


def test_trace_missing_is_one_line_before_any_run(finding: Project, tmp_path: Path) -> None:
    arms = recheck_runs(finding)
    ran = cli(finding, "recheck", "--yes", **stand_in(finding, tmp_path, BREAK_TEST_TRACE_MISSING="1"))
    assert ran.exit == CODES["refused"], ran
    assert len(errors(ran)) == 1, ran
    assert recheck_runs(finding) == arms
    assert "Traceback" not in ran.err


def test_recheck_takes_the_latest_hunt_and_hunt_names_another(finding: Project) -> None:
    """A second hunt, with no finding, made after the first: named, the first is rechecked."""
    if "desk-2" not in [p.name for p in finding.hunts.iterdir()]:
        prepared(finding, (), name="desk-2")
    ran = cli(finding, "recheck", "--hunt", "desk-1", "--yes", BREAK_TEST_MENDED="1")
    assert ran.exit == CODES["done"], ran
    assert "fails less" in line_of(ran)


def test_every_command_recheck_names_starts_with_the_name_it_was_run_under(finding: Project) -> None:
    ran = cli(finding, "recheck", "--hunt", "desk-1", "--yes", prog="poisson break", BREAK_TEST_MENDED="1")
    assert ran.exit == CODES["done"], ran
    assert "poisson-break" not in ran.out + ran.err, ran
    assert PROG not in ran.out.replace("poisson-trace", "")


# ---------------------------------------------------------------------------
# the gap in days
# ---------------------------------------------------------------------------


def aged(tmp_path: Path, days: float) -> Project:
    """A project whose finding's reference arm reads as started `days` before now: its manifest's start moved back, the
    start Trace reads for its gap."""
    import json
    from datetime import UTC, datetime, timedelta

    proj = with_a_finding(tmp_path)
    (one,) = findings_of(proj, "desk-1")
    manifest = proj.hunt("desk-1") / "store" / one.reference / "manifest.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["created_at"] = (datetime.now(UTC) - timedelta(days=days)).isoformat().replace("+00:00", "Z")
    manifest.write_text(json.dumps(data), encoding="utf-8")
    return proj


def gap_lines(ran: Any) -> list[str]:
    return [line for line in detail(result_of(ran, "rechecked")) if re.search(r"\bdays\b", line)]


@pytest.mark.parametrize(("days", "shown", "not_shown"), [(3.4, "3.4", None), (12.3, "12", "12.3")])
def test_the_gap_since_the_reference_run_is_a_detail_line_in_days(tmp_path: Path, days: float, shown: str,
                                                                   not_shown: str | None) -> None:
    """One decimal below ten days, whole from ten."""
    proj = aged(tmp_path, days)
    ran = cli(proj, "recheck", "--yes", BREAK_TEST_MENDED="1")
    assert ran.exit == CODES["done"], ran
    lines = gap_lines(ran)
    assert len(lines) == 1, ran
    assert holds_number(lines[0], shown), lines
    if not_shown is not None:
        assert not holds_number(lines[0], not_shown), lines


def test_a_gap_of_seconds_is_shown_as_0_0_days(finding: Project) -> None:
    """Trace's gap is there, and under a tenth of a day."""
    ran = cli(finding, "recheck", "--yes", "--hunt", "desk-1", BREAK_TEST_MENDED="1")
    lines = gap_lines(ran)
    assert len(lines) == 1 and holds_number(lines[0], "0.0"), ran


# ---------------------------------------------------------------------------
# no finding written
# ---------------------------------------------------------------------------


def test_recheck_with_no_finding_written_is_refused_naming_confirm(tmp_path: Path) -> None:
    proj = project(tmp_path, RECHECK, **SETTINGS)
    prepared(proj, (on("error"),))
    arms = store_runs(proj, "desk-1")
    ran = cli(proj, "recheck", "--yes")
    refused_once(ran, CODES["refused"])
    assert shlex.split(nexts(ran)[0])[:2] == [PROG, "confirm"], ran
    assert store_runs(proj, "desk-1") == arms
    assert proj.runs() == []


# ---------------------------------------------------------------------------
# on desk-1 by name: an earlier test makes a later hunt in the same folder
# ---------------------------------------------------------------------------


def test_recheck_s_document_is_the_result_s_only_named_recheck_result(finding: Project) -> None:
    ran = cli(finding, "recheck", "--yes", "--json", "--hunt", "desk-1", BREAK_TEST_MENDED="1")
    assert ran.exit == CODES["done"], ran
    document = json_document(ran)
    assert document["verdict"] == "rechecked"
    assert document["schema"] == "poisson_break.recheck-result/1"


def test_under_json_without_a_terminal_the_plan_is_the_document_and_the_refusal_on_stderr(finding: Project) -> None:
    arms = recheck_runs(finding)
    ran = cli(finding, "recheck", "--json", "--hunt", "desk-1")
    assert ran.exit == CODES["refused"], ran
    assert json_document(ran)["verdict"] == "plan"
    assert len(errors(ran)) == 1 and "--yes" in errors(ran)[0]
    assert recheck_runs(finding) == arms


def test_start_answered_no_runs_nothing_and_says_so(finding: Project) -> None:
    from tests.look_support import Streams

    arms = recheck_runs(finding)
    ran = cli(finding, "recheck", "--hunt", "desk-1", streams=Streams(stdin="pty", keys=(b"n\r",)))
    assert ran.exit == CODES["done"], ran
    assert [b[0] for b in results(ran.out)][1:] == ["stopped  nothing was run"], ran
    assert recheck_runs(finding) == arms


def test_a_dry_run_writes_nothing(tmp_path: Path) -> None:
    """On a project of its own, so no earlier command in a shared folder has written what this one must not."""
    proj = with_a_finding(tmp_path)
    before, paths = files_under(proj.folder), paths_under(proj.folder)
    for words in (["recheck", "--dry-run"], ["recheck", "--dry-run", "--json"]):
        assert cli(proj, *words, PYTHONDONTWRITEBYTECODE="1").exit == CODES["done"]
        assert files_under(proj.folder) == before
        assert paths_under(proj.folder) == paths
