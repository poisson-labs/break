"""A finding that fails as often as it did is said to still fail, before Trace's phrase.

- Where the share before is above zero and the share now is no lower, the row's verdict begins `still fails`, with
  Trace's phrase after it, whether Trace had the runs to decide or not, and with `--old` as without.
- It does not where nothing failed before, where the share fell, or where Trace says `fails more`.
- `--json` holds Trace's phrase alone, and no exit code moves.
- At a terminal the verdict keeps the colour of Trace's phrase.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.commands_support import CODES, Project, cli, json_document, on, written_rate
from tests.look_support import TERMINALS
from tests.test_commands_recheck import line_of, with_a_finding

SMALL = "too small to tell"
#: How often the desk fails under the condition now, and what the row says. It failed 0.521 of the time before.
NOW = [
    pytest.param({}, f"still fails, {SMALL}", id="as often"),
    pytest.param({"BREAK_TEST_WEAK": "0.65"}, f"still fails, {SMALL}", id="more often, by too little to tell"),
    pytest.param({"BREAK_TEST_WEAK": "0.45"}, SMALL, id="less often, by too little to tell"),
    pytest.param({"BREAK_TEST_WEAK": "1.0"}, "fails more", id="fails more"),
    pytest.param({"BREAK_TEST_MENDED": "1"}, "fails less", id="fails less"),
]


@pytest.fixture(scope="module")
def finding(tmp_path_factory: pytest.TempPathFactory) -> Project:
    return with_a_finding(tmp_path_factory.mktemp("still"))


@pytest.mark.parametrize("env, words", NOW)
def test_a_row_says_first_that_the_finding_still_fails(finding: Project, env: dict[str, str], words: str) -> None:
    ran = cli(finding, "recheck", "--yes", **env)
    assert ran.exit == CODES["done"], ran
    said = re.fullmatch(rf"  1  {re.escape(on('error'))}  (.+?)  (0\.\d+) before · (\d\.\d+) now(?: · \d+ repeats would "
                        r"decide)?", line_of(ran))
    assert said is not None, ran
    assert said[1] == words, ran
    assert words.startswith("still fails") == (float(said[3]) >= float(said[2]) and words != "fails more"), ran


@pytest.mark.parametrize("env, words", NOW)
def test_the_document_and_the_exit_codes_are_trace_s_phrase(finding: Project, env: dict[str, str], words: str) -> None:
    ran = cli(finding, "recheck", "--yes", "--check", "--json", **env)
    (one,) = json_document(ran)["findings"]
    assert one["phrase"] == words.removeprefix("still fails, ")
    assert "still fails" not in ran.out + ran.err, ran
    assert ran.exit == CODES["check" if words == "fails more" else "done"], ran


def test_a_finding_neither_side_fails_is_not_said_to_still_fail(finding: Project) -> None:
    """Both agents mended: nothing failed on either side, so the share is no lower than before, and it is zero."""
    ran = cli(finding, "recheck", "--yes", "--old", "tests.commands_targets:desk", BREAK_TEST_MENDED="1")
    assert ran.exit == CODES["done"], ran
    line, none = line_of(ran), written_rate(0.0)
    assert f"{none} before · {none} now" in line and "still fails" not in line, ran


def test_a_failure_that_was_not_there_before_is_not_said_to_stand_still(finding: Project) -> None:
    """The old agent is mended and the new one fails some of the time, too little for Trace to tell: what failed is
    new, so the row has Trace's phrase alone."""
    ran = cli(finding, "recheck", "--yes", "--old", "tests.commands_targets:mended_desk", BREAK_TEST_WEAK="0.1")
    assert ran.exit == CODES["done"], ran
    said = re.fullmatch(rf"  1  {re.escape(on('error'))}  (.+?)  0\.000 before · (0\.\d+) now(?: · \d+ repeats would "
                        r"decide)?", line_of(ran))
    assert said is not None and float(said[2]) > 0, ran
    assert said[1] == SMALL, ran


def test_the_old_agent_beside_one_that_fails_as_often(finding: Project) -> None:
    ran = cli(finding, "recheck", "--yes", "--old", "tests.commands_targets:old_desk", BREAK_TEST_WEAK="1.0")
    assert ran.exit == CODES["done"], ran
    assert re.search(r"  still fails, (?:too small to tell|no significant difference)  1\.000 before · 1\.000 now",
                     line_of(ran)), ran


@pytest.mark.parametrize("phrase", [SMALL, "no significant difference"])
def test_at_a_terminal_the_words_keep_the_colour_of_trace_s_phrase(phrase: str) -> None:
    from poisson_break import look

    assert look._meaning(f"still fails, {phrase}") == look._meaning(phrase) == "yellow"


def test_at_a_terminal_the_row_says_it_too(tmp_path: Path) -> None:
    ran = cli(with_a_finding(tmp_path), "recheck", "--yes", streams=TERMINALS)
    assert ran.exit == CODES["done"] and "still fails, too small to tell" in ran.out, ran
