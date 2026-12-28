"""A `recheck --fixed` that stops before its end has checked nothing, and says so.

A cap in hours or in dollars, a cap no run gives the figures for, and too many runs that did not count: exit 3. Ctrl-C:
exit 130. Whichever it is, the document never says `passed`, no finding is said to hold, and the next command is the same
one, which begins again from its first run: two versions of an agent are never mixed in one comparison.
"""

from __future__ import annotations

import json
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import CODES, Project, child_env, cli, json_document, nexts, result_of
from tests.fixed_support import (
    BREAKS, FIXED, HOLDS, PHRASES, agent, checkout, counts, everywhere, gate, hunted, options, put, swap, verdicts)

NOTHING = "nothing was checked, and the same command begins again"
HOURS = '"hours" = 2'
PRICED = '"hours" = 2\n"dollars" = 0.0185\n"input_per_million" = 1.0\n"output_per_million" = 1.0'
OWN = '"run_seconds" = 30'


@pytest.fixture(scope="module")
def one(tmp_path_factory: pytest.TempPathFactory) -> Project:
    return hunted(tmp_path_factory.mktemp("one"))


@pytest.fixture
def clone(one: Project, tmp_path: Path) -> Project:
    clone = checkout(one, tmp_path / "clone")
    put(clone, "desk.py", FIXED)
    return clone


def hours(clone: Project) -> None:
    put(clone, "desk.py", agent(look="__import__('time').sleep(0.05) or getattr(tools, tool)(order)"))
    swap(clone, "break.toml", HOURS, '"hours" = 0.0002')


def dollars(clone: Project) -> None:
    """Enough for 18 of the 24 runs, at $0.001 each: the runs with no fault are done, and half of the others."""
    put(clone, "desk.py", agent(meta='{"tokens_in": 500, "tokens_out": 500}'))
    swap(clone, "break.toml", HOURS, PRICED)


def no_token_count(clone: Project) -> None:
    swap(clone, "break.toml", HOURS, PRICED)


def runs_that_do_not_count(clone: Project) -> None:
    put(clone, "checks.py", 'def ok(run):\n    raise RuntimeError("the check fell over")\n')
    swap(clone, "break.toml", OWN, f'{OWN}\n"own" = "checks:ok"')


def begins_again(said: str, commands: list[str], words: dict[str, str | None]) -> None:
    assert said.endswith(NOTHING) and said != NOTHING, "the reason, and then this"
    assert "kept" not in said and "go on" not in said and said.count("(") == said.count(")"), said
    (command,) = commands
    assert options(command) | {"--yes": None} == {"--fixed": None, "--yes": None, **words}, command


@pytest.mark.parametrize("stop", [hours, dollars, no_token_count, runs_that_do_not_count])
def test_a_stop(clone: Project, stop: Any) -> None:
    stop(clone)
    ran = cli(clone, "recheck", "--yes", "--fixed")
    assert ran.exit == CODES["stopped"] and "Traceback" not in ran.err, ran
    lines = result_of(ran, "stopped")
    assert not any(phrase in line for line in lines for phrase in PHRASES), ran
    begins_again(lines[0].removeprefix("stopped  "), nexts(ran), {})
    made = len(clone.runs())
    assert 0 < made < 24, "it stopped on its way"

    ran = cli(clone, "recheck", "--yes", "--fixed", "--repeats", "6", "--strict", "--hunt", "desk-1", "--json")
    assert ran.exit == CODES["stopped"], ran
    doc = json_document(ran)
    assert (doc["schema"], doc["verdict"], doc["hunt"]) == ("poisson_break.fixed-result/1", "stopped", "desk-1"), ran
    assert doc.get("passed") is not True, ran
    begins_again(doc["sentence"], doc["next"], {"--repeats": "6", "--strict": None, "--hunt": "desk-1"})


def test_after_a_stop_the_same_command_begins_from_its_first_run(clone: Project) -> None:
    dollars(clone)
    assert cli(clone, "recheck", "--yes", "--fixed").exit == CODES["stopped"]
    stopped = len(clone.runs())
    swap(clone, "break.toml", '"dollars" = 0.0185', '"dollars" = 1.0')
    # and the fix is out by then: the runs kept of the agent that had it would hide half of it
    put(clone, "desk.py", agent(everywhere("lookup_order"), meta='{"tokens_in": 500, "tokens_out": 500}'))
    doc = gate(clone, exit="check")
    assert verdicts(doc) == [BREAKS] and counts(doc) == [(12, 12, 0, 12)] and len(clone.runs()) == stopped + 24, doc


def test_runs_that_did_not_count_come_before_what_cannot_be_checked(tmp_path: Path) -> None:
    """One finding's file is gone, and the runs of the other could not be judged: exit 3, for nothing is known."""
    made = hunted(tmp_path / "made", findings=2, vary={"tools": ["error", "timeout"]})
    clone = checkout(made, tmp_path / "clone")
    (clone.hunt("desk-1") / "findings" / "2.toml").unlink()
    runs_that_do_not_count(clone)
    ran = cli(clone, "recheck", "--yes", "--fixed", "--json")
    assert ran.exit == CODES["stopped"] and json_document(ran)["verdict"] == "stopped", ran


def test_no_run_with_the_fault_counted(clone: Project) -> None:
    """A finding of one case is four runs, too few for the rule of one in ten. The fix is out, and the team's check falls
    over on every run that shows it: no failure is counted, and none of four is no sign of a fix."""
    swap(clone, "break-runs/desk-1/findings/1.toml", 'cases = ["c4821", "c4822", "c4823"]', 'cases = ["c4821"]')
    put(clone, "desk.py", agent(everywhere("lookup_order"), word="handed_over"))
    put(clone, "checks.py", 'def ok(run):\n    if run.outcome == "handed_over":\n        raise RuntimeError("the check fell over")\n')
    swap(clone, "break.toml", OWN, f'{OWN}\n"own" = "checks:ok"')
    ran = cli(clone, "recheck", "--yes", "--fixed", "--json")
    assert ran.exit == CODES["stopped"] and len(clone.runs()) == 8, ran
    begins_again(json_document(ran)["sentence"], json_document(ran)["next"], {})


def test_a_run_or_two_that_did_not_count_are_left_out_of_the_counts(clone: Project) -> None:
    """At most one in ten, as in every stage: neither a failure nor a run that went well."""
    put(clone, "checks.py", 'SEEN = []\n\n\ndef ok(run):\n    SEEN.append(run)\n    if len(SEEN) in (15, 40):\n'
                            '        raise RuntimeError("the check fell over")\n    return None\n')
    swap(clone, "break.toml", OWN, f'{OWN}\n"own" = "checks:ok"')
    doc = gate(clone, "--repeats", "10", exit="done")
    assert verdicts(doc) == [HOLDS] and counts(doc) == [(0, 29, 0, 29)] and doc["clean"]["counted"] == 29, doc


@pytest.mark.parametrize("json_too", [False, True])
def test_ctrl_c(clone: Project, tmp_path: Path, json_too: bool) -> None:
    """Sent while the first run with the fault is held where it starts."""
    marker = tmp_path / "held"
    put(clone, "desk.py", agent(look="hold() or getattr(tools, tool)(order)", load=(
        f"import pathlib\nimport time\n\nimport tools\n\n\ndef hold():\n    if len(open(os.environ['BREAK_TEST_RUNS_LOG'])"
        f".readlines()) == 13:\n        pathlib.Path({str(marker)!r}).touch()\n        time.sleep(60)")))
    process = subprocess.Popen(
        [sys.executable, "-m", "poisson_break", "recheck", "--yes", "--fixed", *(["--json"] if json_too else [])],
        cwd=clone.folder, env=child_env(clone), text=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, start_new_session=True,
        preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))  # noqa: PLW1509
    try:
        until = time.monotonic() + 60
        while not marker.exists() and process.poll() is None and time.monotonic() < until:
            time.sleep(0.02)
        process.send_signal(signal.SIGINT)
        out, err = process.communicate(timeout=30)
    finally:
        process.kill()
    assert process.returncode == CODES["interrupted"] and "Traceback" not in err, (process.returncode, out, err)
    assert len(clone.runs()) == 13, (out, err)
    if json_too:
        doc = json.loads(out)
        assert doc["verdict"] == "stopped" and doc.get("passed") is not True, doc
        begins_again(doc["sentence"], doc["next"], {})
    else:
        lines = [line.rstrip() for line in out.splitlines()]
        (stopped,) = [line for line in lines if line.startswith("stopped  ")]
        begins_again(stopped, [line.removeprefix("next: ") for line in lines if line.startswith("next: ")], {})
