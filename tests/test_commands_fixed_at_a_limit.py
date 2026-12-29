"""`recheck --fixed` stopped by a limit says which setting to raise, and the command it prints can be run in the same place.

The same command meets the same limit again, so the line names the setting, the table and the file it is in, and its value
now, for hours and for dollars. A stop for another reason names no limit to raise. Every command `recheck --fixed` prints to
run again has `--yes` where it was given, and only there: a build has nobody to answer the question.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.commands_support import CODES, Project, cli, json_document, nexts, result_of
from tests.fixed_support import FIXED, SMALL, agent, checkout, hunted, options, put, swap, verdicts
from tests.look_support import Streams
from tests.test_commands_fixed_stops import HOURS, NOTHING, PRICED, no_token_count, runs_that_do_not_count

SLOW = agent(look="__import__('time').sleep(0.05) or getattr(tools, tool)(order)")
COUNTS_TOKENS = agent(meta='{"tokens_in": 500, "tokens_out": 500}')
AGAIN = "poisson-break recheck --fixed --yes"


@pytest.fixture(scope="module")
def one(tmp_path_factory: pytest.TempPathFactory) -> Project:
    return hunted(tmp_path_factory.mktemp("one"))


@pytest.fixture
def clone(one: Project, tmp_path: Path) -> Project:
    clone = checkout(one, tmp_path / "clone")
    put(clone, "desk.py", FIXED)
    return clone


LIMITS = {
    "hours": (SLOW, '"hours" = 0.0002', "the runs have taken the 0.0002 hours they may, so raise hours under [limits] in "
                                        "break.toml, now 0.0002"),
    "dollars": (COUNTS_TOKENS, PRICED, "the next run could pass the cap of $0.0185, so raise dollars under [limits] in "
                                       "break.toml, now 0.0185"),
}


@pytest.mark.parametrize("limit", LIMITS)
def test_the_setting_to_raise_is_named_with_its_value(clone: Project, limit: str) -> None:
    desk, line, said = LIMITS[limit]
    put(clone, "desk.py", desk)
    swap(clone, "break.toml", HOURS, line)
    ran = cli(clone, "recheck", "--yes", "--fixed")
    assert ran.exit == CODES["stopped"], ran
    assert result_of(ran, "stopped")[0] == f"stopped  {said}: {NOTHING}" and nexts(ran) == [AGAIN], ran
    doc = json_document(cli(clone, "recheck", "--fixed", "--strict", "--yes", "--except", "1", "--json"))
    assert (doc["sentence"], doc["reason"]) == (f"{said}: {NOTHING}", limit), doc
    assert options(doc["next"][0]) == {"--fixed": None, "--strict": None, "--yes": None, "--except": "1"}, doc

    # it is the setting that has to move: raised, the command it printed goes through
    swap(clone, "break.toml", line, line.replace("0.0002", "2").replace("0.0185", "1.85"))
    assert cli(clone, *AGAIN.split()[1:]).exit == CODES["done"]


@pytest.mark.parametrize("stop", [no_token_count, runs_that_do_not_count])
def test_another_stop_names_no_limit_to_raise(clone: Project, stop: object) -> None:
    stop(clone)  # type: ignore[operator]
    ran = cli(clone, "recheck", "--yes", "--fixed")
    assert ran.exit == CODES["stopped"] and "so raise" not in ran.out and nexts(ran) == [AGAIN], ran


def test_yes_is_on_the_line_only_where_it_was_given(clone: Project) -> None:
    """At a terminal the question is answered there, and the command printed asks it again."""
    swap(clone, "break.toml", HOURS, '"hours" = 0.0002')
    put(clone, "desk.py", SLOW)
    asked = cli(clone, "recheck", "--fixed", streams=Streams(stdin="pty", keys=(b"y\r",)))
    assert asked.exit == CODES["stopped"] and nexts(asked) == [AGAIN.removesuffix(" --yes")], asked


def test_the_line_with_twice_the_runs_has_it_too(clone: Project) -> None:
    put(clone, "desk.py", agent({"lookup_order": {"4821": 1}}))
    ran = cli(clone, "recheck", "--yes", "--fixed", "--json")
    doc = json_document(ran)
    assert ran.exit == CODES["done"] and verdicts(doc) == [SMALL], ran
    assert options(doc["next"][0]) == {"--fixed": None, "--repeats": "8", "--yes": None}, doc
