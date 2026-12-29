"""`doctor --run` on an agent that ends its first case as `failed` says what `recheck --fixed` will make of it.

`hunt` counts such a run by `[fails]`, and `recheck --fixed` counts it as a failure listed or not. So `doctor` says both: the
count stays as it is, with the line to set, and a row under it says what the check for CI does. What the row says is held
to the check itself. There is no such row where the two agree.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import CODES, Project, cli, detail, json_document, result_of
from tests.fixed_support import HOLDS, UNCHECKED, agent, checkout, gate, hunted, put, swap, verdicts

ROW = ('  in CI     recheck --fixed counts it as a failure, listed or not: a finding with a case that always ends so is '
       "not checked, and the build is red")
COUNTED = '1 of 1 run ended "failed", which is counted as no failure; if it is one, set outcomes = '


@pytest.fixture(scope="module")
def one(tmp_path_factory: pytest.TempPathFactory) -> Project:
    return hunted(tmp_path_factory.mktemp("one"))


def doctor(proj: Project) -> tuple[list[str], dict[str, Any]]:
    ran = cli(proj, "doctor", "--run", "--yes")
    assert ran.exit == CODES["done"], ran
    return detail(result_of(ran, "ready")), json_document(cli(proj, "doctor", "--run", "--yes", "--json"))


def test_the_row_says_what_the_check_does(one: Project, tmp_path: Path) -> None:
    clone = checkout(one, tmp_path / "clone")
    put(clone, "desk.py", agent(end="failed"))
    rows, doc = doctor(clone)
    assert rows[-1] == ROW and COUNTED in rows[-2], rows
    assert doc["outcomes_counted_ok"] == [{"outcome": "failed", "runs": 1}] and doc["run"]["outcome"] == "ok", doc
    red = gate(clone, exit="check")
    assert verdicts(red) == [UNCHECKED] and "failed with no fault" in red["findings"][0]["why"], red


def test_no_row_where_the_two_agree(one: Project, tmp_path: Path) -> None:
    clone = checkout(one, tmp_path / "clone")
    put(clone, "desk.py", agent(end="handed_over"))
    assert not any("recheck --fixed" in line for line in doctor(clone)[0])
    assert verdicts(gate(clone, exit="done")) == [HOLDS]
    put(clone, "desk.py", agent(end="failed"))
    swap(clone, "break.toml", '"outcomes" = ["unresolved"]', '"outcomes" = ["unresolved", "failed"]')
    rows, doc = doctor(clone)
    assert not any("recheck --fixed" in line for line in rows) and doc["run"]["outcome"] == "failed", rows
