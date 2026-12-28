"""A replay of a run the agent ends as "failed" does not say only that it did not fail, while `[fails] outcomes` lists no such word.

- The first line goes on to say that the run ended "failed" and is counted as no failure, and an `outcomes` row under the
  calls has the line to set. Put in as printed, the same replay fails.
- `--json` has `outcomes_counted_ok`, and no such key where there is none. The verdict word, `outcome`, `kind` and the exit
  code are what they were.
- Any other word is not named, and a run that failed or did not says what it said. From Python the word is `reported`.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import pytest

from tests.commands_support import CODES, Project, cli, detail, json_document, result_of
from tests.look_support import Ran
from tests.test_commands_recheck_outcomes_counted_ok import CAUGHT, HALF, LINE, MENDED, ends, hunted, listing

SAID = ': the run ended "failed", which is counted as no failure'


@pytest.fixture(scope="module")
def desk(tmp_path_factory: pytest.TempPathFactory) -> Project:
    return hunted(tmp_path_factory.mktemp("replayed"), HALF, HALF)


def replay(proj: Project, *words: str) -> Ran:
    ran = cli(proj, "replay", "1", *words)
    assert ran.exit == CODES["done"], ran
    return ran


def row(ran: Ran, verdict: str) -> str | None:
    lines = detail(result_of(ran, verdict))
    found = [line.split(None, 1)[1] for line in lines if line.split()[:1] == ["outcomes"]]
    assert not found or (len(found) == 1 and lines[-1].endswith(found[0])), ran
    return found[0] if found else None


def test_the_first_line_and_a_row_say_that_the_run_ended_failed(desk: Project) -> None:
    ends(desk, MENDED, MENDED)
    healthy, document = replay(desk), json_document(replay(desk, "--json"))
    ends(desk, CAUGHT, CAUGHT)
    ran, held = replay(desk), json_document(replay(desk, "--json"))
    plain = result_of(healthy, "did not fail")[0]
    assert result_of(ran, "did not fail")[0] == plain + SAID
    assert row(ran, "did not fail") == ('1 of 1 run ended "failed", which is counted as no failure; if it is one, set '
                                        f"{LINE} under [fails] in break.toml and replay it again")
    assert held == {**document, "sentence": document["sentence"] + SAID, "outcomes_counted_ok": [{"outcome": "failed", "runs": 1}]}
    assert (held["verdict"], held["outcome"], held["kind"], held["error"]) == ("did not fail", "ok", None, None)


@pytest.mark.parametrize(("now", "verdict", "tail"), [
    pytest.param(MENDED, "did not fail", "", id="mended"),
    pytest.param({"escalated": 1.0}, "did not fail", "", id="another word"),
    pytest.param({"unresolved": 1.0}, "failed", ": failed", id="a word the settings list"),
])
def test_any_other_run_says_what_it_said(desk: Project, now: Mapping[str, float], verdict: str, tail: str) -> None:
    ends(desk, now, now)
    ran, held = replay(desk), json_document(replay(desk, "--json"))
    first = result_of(ran, verdict)[0]
    assert first == f"{verdict}  finding 1 on case {held['case']}, seed {held['seed']}{tail}" and row(ran, verdict) is None, ran
    assert "outcomes_counted_ok" not in held and held["outcome"] == ("ok" if verdict == "did not fail" else "failed")


def test_the_line_put_in_as_printed_makes_the_replay_fail(tmp_path: Path) -> None:
    desk = hunted(tmp_path, HALF, HALF)
    ends(desk, CAUGHT, CAUGHT)
    assert LINE in (row(replay(desk), "did not fail") or "")
    listing(desk)
    ran = replay(desk)
    assert result_of(ran, "failed")[0].endswith(": failed") and row(ran, "failed") is None, ran


def test_from_python_the_word_is_reported(desk: Project, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_break.confirm import replay as replay_it
    from poisson_break.hunt import load_target, open_hunt
    from poisson_break.settings import load, read_cases

    monkeypatch.chdir(desk.folder)
    monkeypatch.syspath_prepend(str(desk.folder))
    settings = load(Path("break.toml"))
    hunt = open_hunt(settings, target=load_target(settings), cases=read_cases(Path("cases.jsonl")), name="desk-1", existing=True)
    for word in ("failed", "escalated", "unresolved"):
        ends(desk, {word: 1.0}, {word: 1.0})
        done = replay_it(hunt, 1)
        assert (done.reported, done.outcome) == (word, "failed" if word == "unresolved" else "ok")
