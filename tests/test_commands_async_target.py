"""An async agent is refused when it loads, before any run.

Break calls a target as a plain function, `(cfg, seed)`, and reads the `Episode` it returns. Called that way, an
`async def` function runs none of its body and hands back a coroutine, so every run would be one that could not be
counted. `load_target` and `RolloutTarget` refuse such a function, an async generator function and an object whose
call is async, in one line that names the target, says Break calls a plain function and says how to wrap an async
one. So `doctor` says `not ready` and exits 4; `hunt` refuses with exit 1 and `next: poisson-break doctor`, with and
without `--dry-run`; and `recheck --old` refuses an old agent that is async. No run is made and nothing is written.

A plain function that hands back a coroutine cannot be told at load. Its run is one that could not be counted, the
line says the target handed back something to await, and the coroutine is closed, so Python prints no "never
awaited" warning. The async agent wrapped as the refusal says loads and runs.
"""

from __future__ import annotations

import contextlib
import gc
import shlex
import warnings
from pathlib import Path
from typing import Any

import pytest

from tests import commands_hunts as hunts
from tests.commands_support import CODES, PROG, Project, cases, cli, errors, json_document, nexts, project, verdict

ASYNC = "tests.commands_async_targets"
REFUSED = ("desk", "streams", "an_object")
NEVER_AWAITED = "was never awaited"


def proj_for(tmp_path: Path, name: str) -> Project:
    return project(tmp_path, cases(3), entry=f"{ASYNC}:{name}")


def nothing_ran(proj: Project) -> None:
    assert proj.runs() == [] and not proj.runs_log.exists()
    assert not proj.hunts.exists(), sorted(proj.hunts.rglob("*"))


def one_line(text: str, name: str) -> None:
    """The refusal: the target by its entry, that it is async, that Break calls a plain function, and the wrap."""
    assert f'"{ASYNC}:{name}"' in text, text
    assert "is async" in text and "plain function" in text, text
    assert "asyncio.run(" in text and "def " in text, text
    assert "\n" not in text.strip(), text


# ---------------------------------------------------------------------------
# the library
# ---------------------------------------------------------------------------


def loaded(proj: Project) -> Any:
    from poisson_break.hunt import load_target
    from poisson_break.settings import load

    with contextlib.chdir(proj.folder):
        return load_target(load(proj.settings))


@pytest.mark.parametrize("name", REFUSED)
def test_load_target_refuses_an_async_target(tmp_path: Path, name: str) -> None:
    from poisson_break.hunt import HuntError

    with pytest.raises(HuntError) as refused:
        loaded(proj_for(tmp_path, name))
    one_line(str(refused.value), name)


@pytest.mark.parametrize("name", REFUSED)
def test_a_rollout_target_made_by_hand_refuses_an_async_function(name: str) -> None:
    from poisson_break.hunt import HuntError, RolloutTarget
    from tests import commands_async_targets as targets

    with pytest.raises(HuntError, match="is async") as refused:
        RolloutTarget(getattr(targets, name), tools=["lookup_order"])
    assert "plain function" in str(refused.value) and "asyncio.run(" in str(refused.value)


def test_the_async_agent_wrapped_as_the_refusal_says_loads_and_runs(tmp_path: Path) -> None:
    from poisson_break.hunt import run_once
    from poisson_break.settings import load

    proj = proj_for(tmp_path, "wrapped")
    with contextlib.chdir(proj.folder):
        row = run_once(load(proj.settings), target=loaded(proj), case=cases(1)[0])
    assert (row.outcome, row.kind) == ("ok", None)


def test_a_plain_function_that_hands_back_a_coroutine_is_not_counted_and_nothing_is_left_to_await(
        tmp_path: Path) -> None:
    from poisson_break.apply import InstrumentError, Session
    from poisson_break.changes import Condition
    from poisson_break.hunt import run_once
    from poisson_break.settings import load

    proj = proj_for(tmp_path, "hands_back_a_coroutine")
    target = loaded(proj)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        session = Session(Condition(changes=()), seed=0, tools={"lookup_order": "read", "check_policy": "read"})
        with pytest.raises(InstrumentError) as stopped:
            target.run(cases(1)[0], session, seed=0, limits=None)
        with contextlib.chdir(proj.folder):
            row = run_once(load(proj.settings), target=target, case=cases(1)[0])
        gc.collect()
    assert "something to await" in str(stopped.value) and "asyncio.run(" in str(stopped.value), stopped.value
    assert (row.outcome, row.kind) == ("not counted", None), row


# ---------------------------------------------------------------------------
# the commands
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", REFUSED)
def test_doctor_says_not_ready_for_an_async_target(tmp_path: Path, name: str) -> None:
    proj = proj_for(tmp_path, name)
    ran = cli(proj, "doctor")
    assert ran.exit == CODES["check"], ran
    word, sentence = verdict(ran)
    assert word == "not ready", ran
    one_line(sentence, name)
    assert NEVER_AWAITED not in ran.out + ran.err, ran
    document = json_document(cli(proj, "doctor", "--json"))
    assert document["verdict"] == "not ready" and "is async" in document["sentence"], document
    nothing_ran(proj)


@pytest.mark.parametrize("words", [("hunt", "--yes"), ("hunt", "--dry-run"), ("doctor", "--run", "--yes")])
def test_no_command_runs_an_async_target(tmp_path: Path, words: tuple[str, ...]) -> None:
    proj = proj_for(tmp_path, "desk")
    ran = cli(proj, *words)
    assert ran.exit == (CODES["check"] if words[0] == "doctor" else CODES["refused"]), ran
    assert NEVER_AWAITED not in ran.out + ran.err, ran
    nothing_ran(proj)


def test_hunt_refuses_an_async_target_in_one_line_with_doctor_next(tmp_path: Path) -> None:
    proj = proj_for(tmp_path, "desk")
    ran = cli(proj, "hunt", "--yes")
    assert ran.exit == CODES["refused"], ran
    (line,) = errors(ran)
    one_line(line, "desk")
    assert [PROG, "doctor"] in [shlex.split(n) for n in nexts(ran)], nexts(ran)
    assert ran.out == "", ran


def test_recheck_refuses_an_old_agent_that_is_async(tmp_path: Path) -> None:
    proj = hunts.finished(tmp_path)
    before = hunts.stored_counts(proj)
    ran = cli(proj, "recheck", "--old", f"{ASYNC}:desk", "--yes")
    assert ran.exit == CODES["refused"], ran
    (line,) = errors(ran)
    one_line(line, "desk")
    assert hunts.stored_counts(proj) == before
