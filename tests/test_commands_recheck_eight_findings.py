"""A recheck of eight findings is one table in a terminal 110 wide.

A row too small to tell says how many repeats would decide. Where that is the same number for each such row it stands once,
in a line under the table, and the row is short enough for the table to fit. The document has each finding's own number, as
it had, and so has a row where the numbers differ (`tests/test_commands_recheck_repeats.py`). A single finding keeps it on
its row.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest

from tests.commands_support import CODES, Project, cases, cli, json_document, project
from tests.look_support import Streams, strip

AGENT = '''
import pathlib

from poisson_break.apply import wrap
from poisson_prove import Episode

find_customer = wrap("find_customer", lambda order: "Ada")
find_order = wrap("find_order", lambda order: "shipped")
MENDED = pathlib.Path(__file__).with_name("mended")


def desk(cfg, seed):
    mended = MENDED.read_text().split() if MENDED.exists() else []
    ended = "resolved"
    for tool, called in (("find_customer", find_customer), ("find_order", find_order)):
        try:
            found = called("7")
        except Exception:
            found = ""
        if not found and tool not in mended:
            ended = "unresolved"
    return Episode(outcome=ended, t=1.0, horizon=1.0, meta={"reply": "."})
'''
FAULTS = ["error", "timeout", "rate_limited", "empty"]
ONCE = re.compile(r"^  (\d+) repeats would decide each finding too small to tell$", re.MULTILINE)
WIDE = Streams(out="pty", err="pty", columns=110)


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """Eight findings, four faults on each of two tools, of an agent that nobody has mended."""
    proj = project(tmp_path_factory.mktemp("eight"), cases(4), entry="agent:desk",
                   tools={"find_customer": "read", "find_order": "read"}, vary={"tools": FAULTS},
                   search={"runs": 200}, confirm={"repeats": 3})
    (proj.folder / "agent.py").write_text(AGENT, encoding="utf-8")
    for words in (("hunt", "--yes"), ("confirm", "--yes")):
        ran = cli(proj, *words)
        assert ran.exit == CODES["done"], ran
    assert len(list((proj.hunt("desk-1") / "findings").glob("*.toml"))) == 8, ran
    return proj


def rows(text: str) -> list[str]:
    """The rows of the first table: a finding's number, its condition, its phrase and its two shares on one line."""
    return re.findall(r"^  \d  tool:find_\w+#1=\w+ +\w.*?  \d\.\d{3} before · \d\.\d{3} now.*$", text, re.MULTILINE)


def test_eight_findings_are_a_table_with_the_number_once_under_it(made: Project) -> None:
    ran = cli(made, "recheck", "--yes", streams=WIDE)
    out = strip(ran.out)
    assert ran.exit == CODES["done"] and len(rows(out)) == 8, ran
    assert out.count("would decide") == 1 and len(ONCE.findall(out)) == 1, ran
    assert max(map(len, rows(out))) <= 110 and "condition   tool:" not in out, ran
    (needed,) = {one["repeats_needed"] for one in json_document(cli(made, "recheck", "--yes", "--json"))["findings"]}
    assert ONCE.findall(out) == [str(needed)], ran


def test_so_are_they_where_only_some_are_too_small_to_tell(made: Project, tmp_path: Path) -> None:
    half = Project(folder=tmp_path / "project", home=tmp_path / "home", runs_log=tmp_path / "runs.jsonl")
    half.home.mkdir()
    shutil.copytree(made.folder, half.folder)
    (half.folder / "mended").write_text("find_order", encoding="utf-8")
    ran = cli(half, "recheck", "--yes", streams=WIDE)
    out = strip(ran.out)
    assert ran.exit == CODES["done"] and out.count("  fails less  ") == 4 and out.count("too small to tell  ") == 4, ran
    assert len(rows(out)) == 8 and len(ONCE.findall(out)) == 1, ran
