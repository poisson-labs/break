"""A finding's `cases` and `flagged` are lists of case ids, and a file that holds anything else there is refused.

Text was read as its letters and a table as its keys, so `cases = "c1"` was a finding on the cases `c` and `1`.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import CODES, Project, cli, refused_once
from tests.confirm_support import PLANTED, confirm_module, ready, refused, stand_in
from tests.fixed_support import checkout, hunted

WRONG = ['"k1"', '""', "{ k1 = 1 }", "{}", "1", "[1]", '["k1", 2]']


def _with(text: str, key: str, value: str) -> str:
    changed, count = re.subn(rf"(?m)^{key} = .*$", f"{key} = {value}", text)
    assert count == 1, (key, text)
    return changed


@pytest.fixture(scope="module")
def confirmed(tmp_path_factory: pytest.TempPathFactory) -> Any:
    with pytest.MonkeyPatch.context() as patch:
        folder = tmp_path_factory.mktemp("confirmed")
        stand_in(patch, folder)
        h = ready(folder / "hunts", PLANTED)
        confirm_module().confirm(h)
    path = Path(h.folder) / "findings" / "1.toml"
    return h, path, path.read_text(encoding="utf-8")


@pytest.mark.parametrize("key", ["cases", "flagged"])
@pytest.mark.parametrize("value", WRONG)
def test_what_is_no_list_of_ids_is_refused_and_the_key_is_named(confirmed: Any, key: str, value: str) -> None:
    h, path, whole = confirmed
    path.write_text(_with(whole, key, value), encoding="utf-8")
    for reader, given in ((confirm_module().read_finding, (h, 1)), (confirm_module().read_findings, (h,))):
        error = refused(reader, *given)
        assert error.reason == "unknown finding"
        assert str(error) == (f'finding 1 of the hunt "{h.name}" could not be read from 1.toml ({key} is not a list of '
                              "case ids)")


def test_a_list_of_ids_is_read_and_no_case_need_be_flagged(confirmed: Any) -> None:
    h, path, whole = confirmed
    path.write_text(_with(whole, "flagged", "[]"), encoding="utf-8")
    assert confirm_module().read_finding(h, 1).flagged == ()
    path.write_text(whole, encoding="utf-8")
    finding = confirm_module().read_finding(h, 1)
    assert finding.cases and finding.flagged and all(one in finding.cases for one in finding.flagged)


def test_the_commands_say_so_and_the_check_for_ci_is_red(tmp_path: Path) -> None:
    clone: Project = checkout(hunted(tmp_path / "made"), tmp_path / "clone")
    path = clone.hunt("desk-1") / "findings" / "1.toml"
    whole = path.read_text(encoding="utf-8")
    for key in ("cases", "flagged"):
        path.write_text(_with(whole, key, '"c4821"'), encoding="utf-8")
        why = f'finding 1 of the hunt "desk-1" could not be read from 1.toml ({key} is not a list of case ids)'
        line = refused_once(cli(clone, "findings"), CODES["refused"])
        assert line == f"error: {why}: mend or remove break-runs/desk-1/findings/1.toml"
        ran = cli(clone, "recheck", "--fixed", "--yes")
        assert ran.exit == CODES["check"] and why in " ".join(ran.out.split()), ran
