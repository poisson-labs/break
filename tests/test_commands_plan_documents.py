"""Every key of every plan document is named in the reference, and the reference names no key a plan does not have.

The plans are the command's own, each printed by `--dry-run --json`: every verb that shows one, in each form whose document
has a key of its own. The reference has a table with a row for each plan, and says beside it what the keys all plans share are.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import CODES, Project, cli, json_document
from tests.conftest import REPO
from tests.fixed_support import BROKEN, agent, hunt, hunted, put, tool_file, written
from tests.test_commands_none_counted import _dead_reference, _printed

REFERENCE = (REPO / "docs" / "reference.md").read_text(encoding="utf-8")
SHARED = {"schema", "verdict", "sentence", "estimate", "source", "dollars"}
STOPS = """\
import os
import signal

import tools

ASKED = []


def stop_in_the_second_run():
    ASKED.append(1)
    if len(ASKED) == 2:
        os.kill(os.getpid(), signal.SIGINT)
"""
MIX = 'schema = "poisson_break.distribution/1"\nname = "m"\n\n[weights]\n"no change" = 50.0\n"tool:lookup_order#1=error" = 50.0\n'


def plan(proj: Project, *words: str) -> dict[str, Any]:
    ran = cli(proj, *words, "--dry-run", "--json")
    assert ran.exit == CODES["done"], ran
    doc = json_document(ran)
    assert doc["verdict"] == "plan" and set(doc) >= SHARED, doc
    return doc


@pytest.fixture(scope="module")
def plans(tmp_path_factory: pytest.TempPathFactory) -> dict[str, set[str]]:
    """The keys each plan has beside those they share, over every form of it."""
    folder = tmp_path_factory.mktemp("plans")
    files = {"desk.py": BROKEN, "tools.py": tool_file("lookup_order"), "mix.toml": MIX}
    searched = hunt(written(folder / "searched", files), 0)
    proj = hunted(folder / "confirmed", files)
    docs = [plan(proj, "hunt"), plan(proj, "hunt", "--hunt", "desk-1"), plan(searched, "confirm"), plan(proj, "recheck"),
            plan(proj, "recheck", "--fixed")]

    # a recheck that stopped on its way is gone on with: Ctrl-C in its second run, however long a run takes
    put(proj, "desk.py", agent(load=STOPS, look="stop_in_the_second_run() or getattr(tools, tool)(order)"))
    before = proj.settings.read_text(encoding="utf-8")
    assert cli(proj, "recheck", "--yes").exit == CODES["interrupted"]
    proj.settings.write_text(before + '\n[rate]\nmix = "mix.toml"\ndraws = 50\n', encoding="utf-8")
    docs += [plan(proj, "recheck"), plan(proj, "rate")]
    docs.append(asked_again(folder / "small"))
    found: dict[str, set[str]] = {}
    for doc in docs:
        found.setdefault(doc["schema"], set()).update(set(doc) - SHARED)
    return found


def asked_again(folder: Path) -> dict[str, Any]:
    """`confirm --repeats`, about a candidate that was too small to tell."""
    files = {"desk.py": BROKEN, "tools.py": tool_file("lookup_order")}
    proj = hunt(written(folder, files, confirm={"repeats": 1}), 0)
    ran = cli(proj, "confirm", "--yes", "--json")
    assert [one["verdict"] for one in json.loads(ran.out)["candidates"]] == ["too small to tell"], ran
    return plan(proj, "confirm", "--repeats", "6")


def table() -> dict[str, set[str]]:
    rows = re.findall(r"^\| `(poisson_break\.\w+-plan/1)` \|(.*)\|$", REFERENCE, re.MULTILINE)
    named = {schema: set(re.findall(r"`(\w+)`", keys)) for schema, keys in rows}
    assert len(named) == len(rows), rows
    return named


def test_the_reference_names_every_key_of_every_plan(plans: dict[str, set[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                     capsys: pytest.CaptureFixture[str]) -> None:
    desk = _dead_reference(tmp_path, monkeypatch, capsys)  # one of its two findings has nothing to compare with
    left_out = _printed(desk("recheck", "--dry-run", "--json", yes=False))
    assert left_out["not_rechecked"], left_out
    whole = {**plans, left_out["schema"]: plans[left_out["schema"]] | set(left_out) - SHARED}
    assert table() == whole


def test_every_plan_the_command_can_print_is_here(plans: dict[str, set[str]]) -> None:
    source = (REPO / "src" / "poisson_break" / "cli.py").read_text(encoding="utf-8")
    assert {f"poisson_break.{verb}-plan/1" for verb in re.findall(r'_plan_schema\("(\w+)"\)', source)} == set(plans)


def test_the_keys_all_plans_share_are_said() -> None:
    before = REFERENCE[:REFERENCE.index("| `poisson_break.hunt-plan/1` |")]
    said = " ".join(before[before.rindex("**The keys of a plan.**"):].split())
    assert all(f"`{key}`" in said for key in SHARED), said


def test_the_estimate_and_its_source_are_the_two_halves_of_the_row(plans: dict[str, set[str]], tmp_path: Path) -> None:
    """What the reference says they are: `estimate` as printed, and `source` what it was worked out from."""
    proj = written(tmp_path, {"desk.py": BROKEN, "tools.py": tool_file("lookup_order")})
    doc = plan(proj, "hunt")
    ran = cli(proj, "hunt", "--dry-run")
    (row,) = [line for line in ran.out.splitlines() if line.startswith("  estimate")]
    assert row.split(None, 1)[1] == f"{doc['estimate']}, from {doc['source']}", ran
