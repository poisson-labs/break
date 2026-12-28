"""A finding that fails as often as it did is said to still fail, before Trace's phrase.

- Where the share before is above zero and the share now is no lower, the row's verdict begins `still fails`, with
  Trace's phrase after it, whether Trace had the runs to decide or not, and with `--old` as without.
- It does not where nothing failed before, where the share fell, or where Trace says `fails more`.
- `--json` holds Trace's phrase alone, and no exit code moves.
- At a terminal the verdict keeps the colour of Trace's phrase.

The desk fails exactly the share of an arm's 48 runs that `shares.json` gives, the same runs each time, so no row hangs on
which recheck of the hunt it is, and the tests pass in any order.
"""

from __future__ import annotations

import re

import pytest

from tests.commands_support import CODES, Project, cases, cli, json_document, on, project, written_rate
from tests.look_support import TERMINALS
from tests.test_commands_recheck import line_of
from tests.test_commands_recheck_says_why import DESK, shares

SMALL = "too small to tell"
#: The agents a recheck runs beside the desk: one that never fails, and one that always does.
OLD = '''

def always(cfg, seed):
    return answer(cfg, seed, {"error": 1.0})
'''
#: How often the desk fails under the condition now, and what the row says. It failed half the time before.
NOW = [
    pytest.param(0.5, f"still fails, {SMALL}", id="as often"),
    pytest.param(0.625, f"still fails, {SMALL}", id="more often, by too little to tell"),
    pytest.param(0.4375, SMALL, id="less often, by too little to tell"),
    pytest.param(1.0, "fails more", id="fails more"),
    pytest.param(0.0, "fails less", id="fails less"),
]


@pytest.fixture(scope="module")
def finding(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """One finding, of a fault under which the desk failed half its runs."""
    proj = project(tmp_path_factory.mktemp("still"), cases(12), entry="desk:desk", vary={"tools": ["error"]},
                   confirm={"repeats": 4}, search={"cases_per_condition": 12},
                   tools={"lookup_order": {"class": "read", "at": "desk:lookup_order"}})
    (proj.folder / "desk.py").write_text(DESK.replace("look_up", "lookup_order") + OLD, encoding="utf-8")
    fails_now(proj, 0.5)
    for words in (("hunt", "--yes"), ("confirm", "--yes")):
        ran = cli(proj, *words)
        assert ran.exit == CODES["done"], ran
    assert ran.out.count("  confirmed  ") == 1, ran
    return proj


def fails_now(proj: Project, share: float) -> None:
    shares(proj, share, 0.0, 0.0)


@pytest.mark.parametrize("share, words", NOW)
def test_a_row_says_first_that_the_finding_still_fails(finding: Project, share: float, words: str) -> None:
    fails_now(finding, share)
    ran = cli(finding, "recheck", "--yes")
    assert ran.exit == CODES["done"], ran
    said = re.fullmatch(rf"  1  {re.escape(on('error'))}  (.+?)  (0\.\d+) before · (\d\.\d+) now(?: · \d+ repeats would "
                        r"decide)?", line_of(ran))
    assert said is not None, ran
    assert (said[1], said[2], said[3]) == (words, written_rate(0.5), written_rate(share)), ran
    assert words.startswith("still fails") == (float(said[3]) >= float(said[2]) and words != "fails more"), ran


@pytest.mark.parametrize("share, words", NOW)
def test_the_document_and_the_exit_codes_are_trace_s_phrase(finding: Project, share: float, words: str) -> None:
    fails_now(finding, share)
    ran = cli(finding, "recheck", "--yes", "--check", "--json")
    (one,) = json_document(ran)["findings"]
    assert one["phrase"] == words.removeprefix("still fails, ")
    assert "still fails" not in ran.out + ran.err, ran
    assert ran.exit == CODES["check" if words == "fails more" else "done"], ran


def test_a_finding_neither_side_fails_is_not_said_to_still_fail(finding: Project) -> None:
    """Both agents mended: nothing failed on either side, so the share is no lower than before, and it is zero."""
    fails_now(finding, 0.0)
    ran = cli(finding, "recheck", "--yes", "--old", "desk:sound")
    assert ran.exit == CODES["done"], ran
    line, none = line_of(ran), written_rate(0.0)
    assert f"{none} before · {none} now" in line and "still fails" not in line, ran


def test_a_failure_that_was_not_there_before_is_not_said_to_stand_still(finding: Project) -> None:
    """The old agent is mended and the new one fails 2 runs in 48, too little for Trace to tell: what failed is new, so the
    row has Trace's phrase alone."""
    fails_now(finding, 2 / 48)
    ran = cli(finding, "recheck", "--yes", "--old", "desk:sound")
    assert ran.exit == CODES["done"], ran
    said = re.fullmatch(rf"  1  {re.escape(on('error'))}  (.+?)  0\.000 before · (0\.\d+) now(?: · \d+ repeats would "
                        r"decide)?", line_of(ran))
    assert said is not None and said[2] == written_rate(2 / 48), ran
    assert said[1] == SMALL, ran


def test_the_old_agent_beside_one_that_fails_as_often(finding: Project) -> None:
    fails_now(finding, 1.0)
    ran = cli(finding, "recheck", "--yes", "--old", "desk:always")
    assert ran.exit == CODES["done"], ran
    assert re.search(r"  still fails, (?:too small to tell|no significant difference)  1\.000 before · 1\.000 now",
                     line_of(ran)), ran


@pytest.mark.parametrize("phrase", [SMALL, "no significant difference"])
def test_at_a_terminal_the_words_keep_the_colour_of_trace_s_phrase(phrase: str) -> None:
    from poisson_break import look

    assert look._meaning(f"still fails, {phrase}") == look._meaning(phrase) == "yellow"


def test_at_a_terminal_the_row_says_it_too(finding: Project) -> None:
    fails_now(finding, 0.5)
    ran = cli(finding, "recheck", "--yes", streams=TERMINALS)
    assert ran.exit == CODES["done"] and "still fails, too small to tell" in ran.out, ran
