"""What "Checking a fix" says of a recheck in CI is what the commands do, on the page's own example.

- `--check` alone passes a fix taken out again: the finding still fails, no more often than when it was confirmed.
- `--old` beside a copy of the agent with the fix exits 4 on that, and 0 while the fix is in.
- It does not see it beside a copy from before the fix, where the fix is in a module both agents import, or where the
  settings that judge both agents changed with it.
- A small step back is too small to tell, which `--check` passes.
- With `--strict` a change that leaves every finding as it was fails until there are the repeats to tell: for the
  example, 8 while a finding is not fixed, and 4 once it is.
- The files the page says to commit are the only ones its `.gitignore` leaves in, and a clone with those rechecks.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest

from tests import release_docs as docs
from tests.commands_support import CODES, Project, cli, project
from tests.conftest import REPO
from tests.hunt_commit_support import git, shut_out
from tests.look_support import Ran

PAGE = "docs/recheck.md"
EXAMPLE = REPO / "examples" / "full-loop"
BROKEN = (EXAMPLE / "agent.py").read_text(encoding="utf-8")
FIXED = (EXAMPLE / "agent_fixed.py").read_text(encoding="utf-8")
#: The page's own command, beside the copy of the agent that has the fix.
CHECK = ("recheck", "--yes", "--check")
BESIDE = (*CHECK, "--old", "agent_fixed:order_desk")


def page() -> str:
    return " ".join((REPO / PAGE).read_text(encoding="utf-8").split())


def said(ran: Ran) -> set[tuple[str, str]]:
    """What a recheck says of its findings: each phrase, with the share that failed before and now."""
    rows = re.findall(r"^  \d  tool:lookup_order#1=\w+\s+(.+?)\s{2,}(\d\.\d+ before · \d\.\d+ now)", ran.out, re.MULTILINE)
    assert len(rows) == 3, ran
    return set(rows)


def hunted(folder: Path, repeats: int = 3, agent: dict[str, str] | None = None) -> Project:
    """The page's example in a folder, hunted and confirmed while the agent still failed."""
    proj = project(folder, write=False)
    for path in EXAMPLE.iterdir():
        if path.is_file():
            shutil.copy(path, proj.folder / path.name)
    put(proj, **(agent or {}))
    text = proj.settings.read_text(encoding="utf-8")
    assert text.count("\nrepeats = 3\n") == 1, text
    proj.settings.write_text(text.replace("\nrepeats = 3\n", f"\nrepeats = {repeats}\n"), encoding="utf-8")
    for words in (("hunt", "--yes"), ("confirm", "--yes")):
        ran = cli(proj, *words)
        assert ran.exit == CODES["done"], ran
    return proj


def put(proj: Project, **modules: str) -> None:
    for name, text in modules.items():
        (proj.folder / f"{name}.py").write_text(text, encoding="utf-8")


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> Project:
    return hunted(tmp_path_factory.mktemp("made"))


@pytest.fixture
def desk(made: Project, tmp_path: Path) -> Project:
    """A copy of the hunted example, whose `agent.py` has no fix in it."""
    shutil.copytree(made.folder, tmp_path / "project")
    (tmp_path / "home").mkdir()
    return Project(folder=tmp_path / "project", home=tmp_path / "home", runs_log=tmp_path / "runs.jsonl")


# ---------------------------------------------------------------------------
# a fix taken out again
# ---------------------------------------------------------------------------


def test_check_alone_passes_a_fix_taken_out_and_the_old_agent_beside_it_does_not(desk: Project) -> None:
    assert ("the row says `still fails`, and the exit code is 0" in page()
            and "`recheck --yes --check --old agent_fixed:order_desk` finds that each finding `fails more`, 0.000 before "
                "and 1.000 now, and exits 4" in page())
    alone = cli(desk, *CHECK)
    assert alone.exit == CODES["done"], alone
    assert said(alone) == {("still fails, too small to tell", "1.000 before · 1.000 now")}, alone
    beside = cli(desk, *BESIDE)
    assert beside.exit == CODES["check"], beside
    assert said(beside) == {("fails more", "0.000 before · 1.000 now")}, beside

    put(desk, agent=FIXED)
    for words in (CHECK, BESIDE):
        ran = cli(desk, *words)
        assert ran.exit == CODES["done"] and all(numbers.endswith("0.000 now") for _, numbers in said(ran)), ran


def test_a_copy_from_before_the_fix_does_not_see_it_taken_out(desk: Project) -> None:
    put(desk, agent_before=BROKEN)
    ran = cli(desk, *CHECK, "--old", "agent_before:order_desk")
    assert ran.exit == CODES["done"], ran
    assert {numbers for _, numbers in said(ran)} == {"1.000 before · 1.000 now"}, ran


def test_a_fix_taken_out_of_a_module_both_agents_import_is_not_seen(tmp_path: Path) -> None:
    """The copy is of `agent.py`, and the look-up that was fixed is in `looking.py`, which both import."""
    agent = "from looking import order_desk as answer\n\n\ndef order_desk(cfg, seed):\n    return answer(cfg, seed)\n"
    desk = hunted(tmp_path, agent={"agent": agent, "looking": BROKEN})
    put(desk, agent_before=agent)
    ran = cli(desk, *CHECK, "--old", "agent_before:order_desk")
    assert ran.exit == CODES["done"], ran
    assert {numbers for _, numbers in said(ran)} == {"1.000 before · 1.000 now"}, ran


def test_settings_changed_with_the_fix_judge_both_agents(desk: Project) -> None:
    """The desk gives up on every request, and `[fails]` no longer lists the word it gives up with."""
    text = desk.settings.read_text(encoding="utf-8")
    assert text.count('outcomes = ["unresolved"]') == 1, text
    desk.settings.write_text(text.replace('outcomes = ["unresolved"]', 'outcomes = ["abandoned"]'), encoding="utf-8")
    ran = cli(desk, *BESIDE)
    assert ran.exit == CODES["done"], ran
    assert said(ran) == {("too small to tell", "0.000 before · 0.000 now")}, ran


def test_a_small_step_back_is_too_small_to_tell(desk: Project) -> None:
    assert ("with the fix taken out for one order of the example's six, the row reads 0.000 before and 0.167 now, and the "
            "exit code is 0") in page()
    tried_again = "            continue\n"
    assert FIXED.count(tried_again) == 1
    put(desk, agent=FIXED.replace(tried_again, '            if order.group() == "4821":\n                break\n'
                                  + tried_again))
    ran = cli(desk, *BESIDE)
    assert ran.exit == CODES["done"], ran
    ((phrase, numbers),) = said(ran)
    assert phrase.endswith("too small to tell") and numbers == "0.000 before · 0.167 now", ran


# ---------------------------------------------------------------------------
# --strict
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("repeats, before_the_fix, after_it", [(3, "check", "check"), (4, "check", "done"),
                                                               (8, "done", "done")])
def test_strict_is_for_when_every_finding_is_fixed_and_the_repeats_can_tell(repeats: int, before_the_fix: str,
                                                                            after_it: str, tmp_path: Path) -> None:
    """The three counts are the ones the page gives for its example. Nothing changes: each agent is beside itself."""
    assert ("with the example's 3 a pull request that changes nothing is `too small to tell` and fails, and with 4 it is "
            "`no significant difference` and passes") in page()
    assert ("with repeats enough, 8 in the example, a finding nobody fixed is `no significant difference` and "
            "passes") in page()
    desk = hunted(tmp_path, repeats)
    put(desk, agent_before=BROKEN)
    unfixed = cli(desk, *CHECK, "--strict", "--old", "agent_before:order_desk")
    assert unfixed.exit == CODES[before_the_fix], unfixed
    assert {phrase for phrase, _ in said(unfixed)} == {
        f"still fails, {'too small to tell' if before_the_fix == 'check' else 'no significant difference'}"}, unfixed
    put(desk, agent=FIXED)
    fixed = cli(desk, *BESIDE, "--strict")
    assert fixed.exit == CODES[after_it], fixed


# ---------------------------------------------------------------------------
# the files to commit
# ---------------------------------------------------------------------------


def ignored() -> str:
    """The `.gitignore` the page gives."""
    (block,) = [b for b in docs.blocks((REPO / PAGE).read_text(encoding="utf-8"), PAGE) if b.language == "gitignore"]
    return "\n".join(block.lines) + "\n"


def test_a_clone_with_the_files_the_page_says_to_commit_rechecks(desk: Project, tmp_path: Path,
                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    shut_out(monkeypatch, tmp_path)
    (desk.folder / ".gitignore").write_text(ignored() + "__pycache__/\n", encoding="utf-8")
    git(desk.folder, "init", "-q", "-b", "main")
    git(desk.folder, "add", "-A")
    git(desk.folder, "commit", "-q", "-m", "The agent, its hunt and its findings")
    hunt = "break-runs/order-desk-1"
    held = {path for path in git(desk.folder, "ls-files").stdout.splitlines() if path.startswith("break-runs/")}
    assert held == {f"{hunt}/hunt.json", *(f"{hunt}/findings/{n}.toml" for n in (1, 2, 3))}

    git(tmp_path, "clone", "-q", desk.folder.as_uri(), str(tmp_path / "clone"))
    clone = Project(folder=tmp_path / "clone", home=desk.home, runs_log=desk.runs_log)
    ran = cli(clone, *BESIDE)
    assert ran.exit == CODES["check"], ran
    assert said(ran) == {("fails more", "0.000 before · 1.000 now")}, ran
    alone = cli(clone, *CHECK)
    assert alone.exit == CODES["refused"], alone
