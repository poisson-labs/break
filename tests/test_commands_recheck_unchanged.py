"""`recheck` without `--fixed` answers what it answered: whether a fix worked, against the runs of the agent before it.

`tests/recheck_before_fixed.json` holds what the commands of `WALK` printed, in that order in one folder, before `--fixed`
was an option of `recheck`: their exit codes, both streams, and the runs and files the hunt held at the end. Paths of the
folder are written as `<folder>`, the seconds a run took as `<n>`, and a long fraction to six figures. Put in since: the
table that says in how many runs each change landed, before and now, and its keys and `notes` in a document.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import CODES, Project, cli, json_document, paths_under, store_runs
from tests.fixed_support import ORDERS, agent, everywhere, hunted, put, swap, tool_file

RECORDED = Path(__file__).with_name("recheck_before_fixed.json")
UNFIXED = agent(everywhere("lookup_order"))
HALF = agent({"lookup_order": dict.fromkeys(ORDERS, 3)})
FIXED = agent()

#: The desk that is in place, and the words of each command.
WALK: Mapping[str, tuple[str, tuple[str, ...]]] = {
    "the plan": (FIXED, ("--dry-run",)),
    "the plan's document": (FIXED, ("--dry-run", "--json")),
    "fixed": (FIXED, ("--yes",)),
    "fixed, the document": (FIXED, ("--yes", "--json")),
    "fixed, checked": (FIXED, ("--yes", "--check", "--json")),
    "fixed, checked strictly": (FIXED, ("--yes", "--check", "--strict")),
    "not fixed": (UNFIXED, ("--yes",)),
    "not fixed, checked": (UNFIXED, ("--yes", "--check")),
    "half fixed, checked": (HALF, ("--yes", "--check", "--json")),
    "half fixed, checked strictly": (HALF, ("--yes", "--check", "--strict")),
    "the old agent beside it": (FIXED, ("--yes", "--old", "old_desk:desk", "--json")),
    "the old agent beside it, checked": (UNFIXED, ("--yes", "--old", "fixed_desk:desk", "--check")),
    "not answered": (FIXED, ()),
    "strict alone": (FIXED, ("--yes", "--strict")),
    "another hunt": (FIXED, ("--yes", "--hunt", "desk-9")),
}


def written(text: str, proj: Project) -> str:
    """What was printed, with what differs from one machine or folder to the next left out."""
    for folder in sorted({str(proj.folder), str(proj.folder.resolve())}, key=len, reverse=True):
        text = text.replace(folder, "<folder>")
    text = re.sub(r"\b\d+(?:\.\d+)? (?=s\b)", "<n> ", text)
    return re.sub(r"\d\.\d{7,}(?:e-?\d+)?", lambda found: f"{float(found[0]):.6g}", text)


def walk(folder: Path) -> dict[str, Any]:
    proj = hunted(folder, {"desk.py": UNFIXED, "old_desk.py": UNFIXED, "fixed_desk.py": FIXED,
                           "tools.py": tool_file("lookup_order")}, confirm={"repeats": 5})
    said: dict[str, Any] = {}
    for name, (desk, words) in WALK.items():
        put(proj, "desk.py", desk)
        ran = cli(proj, "recheck", *words)
        said[name] = {"exit": ran.exit, "out": written(ran.out, proj).splitlines(), "err": written(ran.err, proj).splitlines()}
    hunt = proj.hunt("desk-1")
    said["the hunt after them"] = {
        "runs": store_runs(proj, "desk-1"), "files": [name for name in paths_under(hunt) if not name.startswith("store/")]}
    return said


@pytest.fixture(scope="module")
def walked(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    return walk(tmp_path_factory.mktemp("walked"))


@pytest.mark.parametrize("name", [*WALK, "the hunt after them"])
def test_plain_recheck_is_as_it_was(walked: Mapping[str, Any], name: str) -> None:
    assert walked[name] == json.loads(RECORDED.read_text(encoding="utf-8"))[name]


def test_every_command_of_the_walk_is_recorded() -> None:
    assert list(json.loads(RECORDED.read_text(encoding="utf-8"))) == [*WALK, "the hunt after them"]


def test_a_run_that_did_not_count_in_a_small_set_does_not_stop_it(tmp_path: Path) -> None:
    """One of nine: `--fixed` stops there, and a plain recheck compares the runs that counted, as it did."""
    proj = hunted(tmp_path / "made")
    put(proj, "desk.py", FIXED)
    put(proj, "checks.py", 'SEEN = []\n\n\ndef ok(run):\n    SEEN.append(run)\n    if len(SEEN) == 5:\n'
                           '        raise RuntimeError("the check fell over")\n    return None\n')
    swap(proj, "break.toml", '"run_seconds" = 30', '"run_seconds" = 30\n"own" = "checks:ok"')
    ran = cli(proj, "recheck", "--yes", "--json")
    (one,) = json_document(ran)["findings"]
    assert ran.exit == CODES["done"] and (one["rate_before"], one["rate_now"]) == (1.0, 0.0), ran
