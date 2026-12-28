"""A rate of an agent that ends runs as "failed" does not read as good news while `[fails] outcomes` lists no such word.

- The first line says how many runs ended "failed" and are not counted as failures, in every form that gives a number, and
  the number and its range are what they were.
- An `outcomes` row under it gives the count and the line to set under `[fails]`; put in as printed, the next rate counts
  them. `--json` has `outcomes_counted_ok`, and no such key where there is none. It names `failed` and no other word.
- A rate that ended before the first line said it, says it when it is shown again, and its file is left as it was.
- A stopped rate gives no number, and none of this.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import detail, files_under, json_document, result_of
from tests.distribution_support import module, shop
from tests.look_support import Ran
from tests.rate_support import AGAIN, RATE, Project, about, measured, project, rate, said, script
from tests.test_commands_rate_killed import UNREADABLE

SAID = 'with {} that ended "failed" not counted as failures'
LINE = 'outcomes = ["unresolved", "failed"]'


def ending(tmp_path: Path, word: str, runs: Sequence[int], **more: Any) -> Project:
    """A project whose agent ends these of its 50 runs with `word`, which the settings do not list."""
    p = project(tmp_path)
    script(p, ended={str(n): word for n in runs}, **more)
    return p


def row(ran: Ran, verdict: str = "measured") -> str | None:
    found = [line for line in detail(result_of(ran, verdict)) if line.split()[:1] == ["outcomes"]]
    assert len(found) <= 1, ran
    return found[0].split(None, 1)[1] if found else None


def listing(p: Project, words: str) -> None:
    text = p.settings.read_text(encoding="utf-8")
    assert text.count('"outcomes" = ["unresolved"]') == 1, text
    p.settings.write_text(text.replace('"outcomes" = ["unresolved"]', words), encoding="utf-8")


def as_an_older_break_left_it(p: Project) -> None:
    """The rate's file as 0.3.9 wrote it: its sentence says nothing of the runs that ended "failed"."""
    held = about(p)
    held["result"]["sentence"], swaps = re.subn(r', with \d+ that ended "failed" not counted as failures', "", held["result"]["sentence"])
    assert swaps == 1
    (p.hunt(RATE) / "rate.json").write_text(json.dumps(held), encoding="utf-8")


def test_the_first_line_and_a_row_say_which_runs_were_not_counted(tmp_path: Path) -> None:
    p = ending(tmp_path, "failed", range(1, 25))
    ran = measured(p)
    head = f"the agent failed in 0 of 50 runs, {SAID.format(24)}: at most 7.2%, the top of the 95% range. Too few failures to give a rate."
    assert said(ran)[0].endswith(f"on 2 cases, {head}"), ran
    assert row(ran) == ('24 of 50 runs ended "failed", which is counted as no failure; if it is one, set '
                        f"{LINE} under [fails] in break.toml and ask for a new rate with --again")
    held = json_document(rate(p, "--json"))
    assert held["outcomes_counted_ok"] == [{"outcome": "failed", "runs": 24}]
    assert held["sentence"] == held["result"]["sentence"] == about(p)["result"]["sentence"]
    assert said(ran)[0] == f"measured  {held['sentence']}"

    listing(p, LINE)
    script(p, ended={str(n): "failed" for n in range(51, 75)})
    again = measured(p, "--again", "--yes")
    assert "the agent failed in 24 of 50 runs: 48.0%" in said(again)[0] and row(again) is None, again


def test_the_number_and_its_range_are_what_they_were(tmp_path: Path) -> None:
    """Two agents that fail the same 14 runs as the settings count, one of which ends 9 others "failed"."""
    one, other = ending(tmp_path / "one", "failed", range(20, 29), failed=list(range(1, 15))), project(tmp_path / "other")
    script(other, failed=list(range(1, 15)))
    first, second = (said(measured(p))[0] for p in (one, other))
    assert first == second.replace("14 of 50 runs:", f"14 of 50 runs, {SAID.format(9)}:") != second
    with_them, without = (about(p)["result"] for p in (one, other))
    assert {**with_them, "sentence": ""} == {**without, "sentence": ""}


@pytest.mark.parametrize("word", ["escalated", "done", "gave up"])
def test_no_other_word_is_named(tmp_path: Path, word: str) -> None:
    ran = measured(ending(tmp_path, word, range(1, 25)))
    assert "the agent failed in 0 of 50 runs: at most 7.2%" in said(ran)[0] and row(ran) is None, ran


def test_a_word_the_settings_list_is_a_failure_and_has_no_row(tmp_path: Path) -> None:
    p = ending(tmp_path, "failed", range(1, 25))
    listing(p, LINE)
    ran = measured(p)
    assert "the agent failed in 24 of 50 runs: 48.0%" in said(ran)[0] and row(ran) is None, ran
    assert "outcomes_counted_ok" not in json_document(rate(p, "--json"))


def test_a_rate_shown_after_the_line_is_set_says_that_a_new_one_counts_them(tmp_path: Path) -> None:
    p = ending(tmp_path, "failed", [7])
    first = measured(p)
    listing(p, LINE)
    ran = rate(p)
    assert said(ran)[0] == said(first)[0] and SAID.format(1) in said(ran)[0], ran
    assert row(ran) == ('1 of 50 runs ended "failed", counted as no failure when they were made; break.toml lists it now, so a new rate '
                        "counts it")


def test_a_rate_an_older_break_ended_says_it_too_and_its_file_is_left(tmp_path: Path) -> None:
    p = ending(tmp_path, "failed", range(1, 25))
    first = measured(p)
    whole = json_document(rate(p, "--json"))
    as_an_older_break_left_it(p)
    left = files_under(p.hunts)
    assert said(rate(p)) == said(first)
    assert json_document(rate(p, "--json")) == whole
    assert files_under(p.hunts) == left


@pytest.mark.parametrize("how", ["rows that are not JSON", "rows with no record"])
def test_a_rate_whose_rows_cannot_be_read_is_still_shown_as_its_file_has_it(tmp_path: Path, how: str) -> None:
    p = ending(tmp_path, "failed", range(1, 25))
    first = measured(p)
    UNREADABLE[how](p)
    ran = rate(p)
    assert ran.exit == 0 and said(ran)[0] == said(first)[0] and row(ran) is None and "Traceback" not in ran.err, ran


def test_with_no_rate_the_row_is_there_and_the_line_is_as_it_was(tmp_path: Path) -> None:
    p = ending(tmp_path, "failed", [1, 2], lost=[3, 4, 5, 6, 7, 8])
    ran = measured(p, code=3)
    assert "so there is no rate" in said(ran)[0] and "ended" not in said(ran)[0], ran
    text = row(ran, "no rate")
    assert text is not None and text.startswith('2 of 8 runs ended "failed", which is counted as no failure'), ran


def test_a_stopped_rate_gives_no_count(tmp_path: Path) -> None:
    p = ending(tmp_path, "failed", range(1, 25), stop=[41])
    ran = measured(p, "--yes", "--json", code=130)
    held = json_document(ran)
    assert "outcomes_counted_ok" not in held and held["result"] is None and AGAIN not in held["next"], ran
    assert '"failed"' not in ran.out


def test_from_python_the_rate_and_the_open_hunt_have_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_break.hunt import load_target, open_rate, read_rate
    from poisson_break.settings import load, read_cases

    p = ending(tmp_path, "failed", range(1, 25))
    measured(p)
    as_an_older_break_left_it(p)
    monkeypatch.chdir(p.folder)
    settings = load(Path("break.toml"))
    held = read_rate(settings, RATE)
    assert held.outcomes_counted_ok == (("failed", 24),)
    assert held.result is not None and SAID.format(24) in held.result["sentence"]
    opened = open_rate(settings, target=load_target(settings), cases=read_cases(Path("cases.jsonl")), name=RATE)
    assert opened.outcomes_counted_ok() == (("failed", 24),)


@pytest.mark.parametrize("counts", [(14, 200, 0, 200), (2, 200, 0, 200), (198, 200, 0, 200), (14, 197, 3, 200), (2, 197, 3, 200),
                                    (194, 197, 3, 200)], ids=lambda counts: "-".join(map(str, counts)))
def test_every_form_that_gives_a_number_says_it_before_the_number(counts: tuple[int, int, int, int]) -> None:
    mixes = module()
    held = mixes.statement(*counts)
    plain = mixes.sentence(held, shop(), cases=12)
    assert mixes.sentence(held, shop(), cases=12, ended_failed=0) == plain
    told = mixes.sentence(held, shop(), cases=12, ended_failed=2)
    head, _, rest = plain.partition(": ")
    joined = f'{head} and 2 that ended "failed" not counted as failures' if counts[2] else f"{head}, {SAID.format(2)}"
    assert told == f"{joined}: {rest}"


def test_the_form_with_no_rate_says_nothing_of_it() -> None:
    mixes = module()
    held = mixes.statement(12, 179, 21, 200)
    assert mixes.sentence(held, shop(), cases=12, ended_failed=2) == mixes.sentence(held, shop(), cases=12)


def test_the_page_quotes_the_line() -> None:
    page = (Path(__file__).parents[1] / "docs" / "rate.md").read_text(encoding="utf-8")
    assert f"`{SAID.format(24)}`" in page and AGAIN in page
