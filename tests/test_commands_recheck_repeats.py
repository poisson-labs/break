"""How to give a finding the repeats a recheck says would decide.

A row of `recheck` that is too small to tell says how many repeats would decide. One line under the table then says
the step that gives them, for the largest of those counts, since `recheck` runs a finding as often as `confirm` did.

- The step, done as printed from the folder the line was printed in, leaves no finding too small to tell.
- The line is there when a row names a count, plain and with `--old`, and not when every finding was decided.
- Where the rows name different counts it gives the largest.
- Where Trace says "too small to tell" and gives no count, as it can of two cases, there is no line and no count.
- `--json` says nothing new, and the exit code is the same.
"""

from __future__ import annotations

import contextlib
import re
import shutil
from pathlib import Path

import pytest

from tests.commands_support import CODES, REPO, Project, cases, cli, json_document, on, opened, prepared, project

#: The words every form of the line holds.
STEP = "under [confirm] in break.toml"
LINE = re.compile(r"^  repeats +to run each case (\d+) times, set repeats = (\d+) under \[confirm\] in break\.toml, "
                  r"hunt and confirm again with the agent as it was before the fix, then recheck$", re.MULTILINE)


@pytest.fixture
def desk(tmp_path: Path) -> Project:
    """The `full-loop` example, hunted and confirmed, with no fix put in."""
    proj = project(tmp_path, write=False)
    for path in (REPO / "examples" / "full-loop").iterdir():
        if path.is_file():
            shutil.copy(path, proj.folder / path.name)
    found(proj)
    return proj


def found(proj: Project) -> None:
    for words in (("hunt", "--yes"), ("confirm", "--yes")):
        ran = cli(proj, *words)
        assert ran.exit == CODES["done"], ran


def test_the_step_done_as_printed_decides_every_finding(desk: Project) -> None:
    ran = cli(desk, "recheck", "--yes")
    assert ran.exit == CODES["done"], ran
    counts = [int(count) for count in re.findall(r"(\d+) repeats would decide", ran.out)]
    assert len(counts) == 3, ran
    (line,) = LINE.findall(ran.out)
    assert line == (str(max(counts)), str(max(counts))), ran

    text = desk.settings.read_text(encoding="utf-8")
    confirm = text.index("[confirm]")
    head, table = text[:confirm], text[confirm:]
    assert table.count("\nrepeats = 3\n") == 1, text
    desk.settings.write_text(head + table.replace("\nrepeats = 3\n", f"\nrepeats = {line[1]}\n"), encoding="utf-8")
    found(desk)
    again = cli(desk, "recheck", "--yes")
    assert again.exit == CODES["done"] and again.out.count("no significant difference") == 3, again
    assert "too small to tell" not in again.out and STEP not in again.out, again


def test_the_line_is_there_beside_the_old_agent_and_gone_once_a_fix_is_told(desk: Project) -> None:
    fixed = (desk.folder / "agent_fixed.py").read_text(encoding="utf-8")
    (desk.folder / "agent.py").write_text(fixed, encoding="utf-8")
    told = cli(desk, "recheck", "--yes", "--check")
    assert told.exit == CODES["done"] and told.out.count("fails less") == 3 and STEP not in told.out, told
    same = cli(desk, "recheck", "--yes", "--check", "--old", "agent_fixed:order_desk")
    assert same.exit == CODES["done"] and LINE.findall(same.out) == [("4", "4")], same


def test_the_line_gives_the_largest_of_the_counts(tmp_path: Path) -> None:
    from poisson_break.confirm import confirm

    kinds = ["error", "timeout", "rate_limited"]
    proj = project(tmp_path, cases(12, rate=0.1, weak=0.6, weak_to=kinds), confirm={"repeats": 4},
                   search={"control_repeats": 3, "runs": 400})
    prepared(proj, tuple(on(kind) for kind in kinds))
    with contextlib.chdir(proj.folder):
        assert len(confirm(opened(proj, "desk-1")).findings) == 3
    ran = cli(proj, "recheck", "--yes")
    counts = {int(count) for count in re.findall(r"(\d+) repeats would decide", ran.out)}
    assert ran.exit == CODES["done"] and len(counts) > 1, ran
    assert LINE.findall(ran.out) == [(str(max(counts)), str(max(counts)))], ran


def test_with_no_count_from_trace_there_is_no_line(tmp_path: Path) -> None:
    """The example with two of its cases, five times each, and the agent with the fix on both sides."""
    proj = project(tmp_path, write=False)
    for path in (REPO / "examples" / "full-loop").iterdir():
        if path.is_file():
            shutil.copy(path, proj.folder / path.name)
    listed = proj.folder / "cases.jsonl"
    listed.write_text("".join(listed.read_text(encoding="utf-8").splitlines(keepends=True)[:2]), encoding="utf-8")
    text = proj.settings.read_text(encoding="utf-8")
    for old, new in (("\nrepeats = 3\n", "\nrepeats = 5\n"), ("\ncases_per_condition = 3\n", "\ncases_per_condition = 2\n")):
        assert text.count(old) == 1, text
        text = text.replace(old, new)
    proj.settings.write_text(text, encoding="utf-8")
    found(proj)
    shutil.copy(proj.folder / "agent_fixed.py", proj.folder / "agent.py")
    words = ("recheck", "--yes", "--old", "agent_fixed:order_desk")
    ran = cli(proj, *words)
    assert ran.exit == CODES["done"] and "too small to tell  0.000 before · 0.000 now\n" in ran.out, ran
    assert STEP not in ran.out and "would decide" not in ran.out, ran
    assert {one["repeats_needed"] for one in json_document(cli(proj, *words, "--json"))["findings"]} == {None}


def test_a_program_reads_what_it_read(desk: Project) -> None:
    ran = cli(desk, "recheck", "--yes", "--json")
    document = json_document(ran)
    assert ran.exit == CODES["done"] and STEP not in ran.out + ran.err, ran
    assert {one["repeats_needed"] for one in document["findings"]} == {8}
    assert sorted(document) == sorted(["schema", "verdict", "sentence", "hunt", "findings", "old", "check", "strict",
                                       "passed", "notes", "next"]), sorted(document)
