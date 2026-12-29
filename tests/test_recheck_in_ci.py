"""What `recheck --check` and `--old` do in CI, on the example of "Checking a fix", and what that page says of them.

- `--check` alone passes a fix taken out again: the finding still fails, no more often than when it was confirmed.
- `--old` beside a copy of the agent with the fix exits 4 on that, and 0 while the fix is in.
- It does not see it beside a copy from before the fix, where the fix is in a module both agents import, or where the
  settings that judge both agents changed with it.
- A small step back is too small to tell, which `--check` passes.
- With `--strict` a change that leaves every finding as it was fails until there are the repeats to tell: for the
  example, 8 while a finding is not fixed, and 4 once it is.
- The files the page says to commit are the only ones its `.gitignore` leaves in, and a clone with those rechecks.
  So it is for an agent in a folder of the repository with the `.gitignore` in that folder, as the page says, and not with
  it at the top, where the stored runs go in.
- A build of the example makes the runs the page says, with findings excepted too.
- They, and a reference run, hold what the page says they hold of the user's own, a setting taken out since included, and
  no input, reply or tool's result.
- The page's command takes the full path out of a finding's file that 0.3.8 wrote, and nothing else changes.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tests import release_docs as docs
from tests.commands_support import CODES, Project, cli, project
from tests.conftest import REPO
from tests.hunt_commit_support import git, shut_out
from tests.look_support import Ran
from tests.test_commands_made_by_0_3_8 import MADE_IN, records, unpacked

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
    tried_again = "            continue\n"
    assert FIXED.count(tried_again) == 1
    put(desk, agent=FIXED.replace(tried_again, '            if order.group() == "4821":\n                break\n'
                                  + tried_again))
    ran = cli(desk, *BESIDE)
    assert ran.exit == CODES["done"], ran
    assert said(ran) == {("too small to tell", "0.000 before · 0.167 now")}, ran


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


def test_what_a_build_costs_with_findings_excepted(made: Project) -> None:
    """The page's counts for its example, as the plan has them: with none excepted, two, and all three."""
    assert ("The example has 3 findings on 6 cases and runs each case 5 times: 120 runs on every pull request.") in page()
    assert "with two or all three excepted the example runs each case 4 times, 96 runs." in page()
    for excepted, runs in ((), 120), (("--except", "1,2"), 96), (("--except", "1,2,3"), 96):
        ran = cli(made, "recheck", "--fixed", *excepted, "--dry-run", "--json")
        assert ran.exit == CODES["done"] and json.loads(ran.out)["runs"] == runs, ran


@pytest.mark.parametrize("output", ["break-runs", "hunts"])
def test_the_ignore_file_goes_beside_break_toml(desk: Project, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                output: str) -> None:
    """The agent is in a folder of the repository, and its hunts in the folder `[output]` names."""
    assert ("Put it in the folder that holds `break.toml`, also where that is not the top of the repository: from anywhere "
            "else its lines match nothing, and `git add` takes the stored runs too. Where `[output] folder` has another name, "
            "put that in place of `break-runs`.") in page()
    shut_out(monkeypatch, tmp_path)
    top = tmp_path / "repository"
    shutil.copytree(desk.folder, top / "warehouse")
    (top / "warehouse" / "break-runs").rename(top / "warehouse" / output)
    git(top, "init", "-q", "-b", "main")

    def added(folder: Path) -> set[str]:
        """What `git add` takes of the hunts with the page's lines in this folder's ignore file."""
        file = folder / ".gitignore"
        file.write_text(ignored().replace("break-runs", output), encoding="utf-8")
        git(top, "add", "-A")
        held = {path for path in git(top, "ls-files").stdout.splitlines() if path.startswith(f"warehouse/{output}/")}
        git(top, "rm", "-r", "-q", "--cached", ".")
        file.unlink()
        return held

    hunt = f"warehouse/{output}/order-desk-1"
    committed = {f"{hunt}/hunt.json", *(f"{hunt}/findings/{n}.toml" for n in (1, 2, 3))}
    assert added(top / "warehouse") == committed
    assert any("/store/" in path for path in added(top)), "at the top it leaves nothing out"


#: An agent, its check and its files, with a word in capitals wherever something of the user's own could be kept.
OWN_FILES = {
    "agent.py": """\
from poisson_prove import Episode


def lookup_order(order):
    return "TOOL_RESULT"


def desk(cfg, seed):
    try:
        found = "AN_ENV_VALUE" not in cfg.get("prompt", "") and lookup_order(cfg["input"])
    except Exception:
        found = None
    return Episode(outcome="resolved" if found else "OUTCOME_WORD", t=1.0, horizon=1.0, meta={"reply": found or "THE_REPLY"})
""",
    "own_checks.py": """\
def check(run):
    return "CHECK_WORD" if run.outcome == "OUTCOME_WORD" else None
""",
    "mix.toml": """\
schema = "poisson_break.distribution/1"
name = "MIX_NAME"

[weights]
"no change" = 90.0
"tool:lookup_order#1=error" = 10.0
""",
}


def test_the_files_hold_what_the_page_says_they_hold(tmp_path: Path) -> None:
    listed = [{"id": f"CASE_ID_{n}", "input": f"CASE_INPUT_{n}", "tier": "CASE_KEY"} for n in (1, 2, 3)]
    desk = project(tmp_path, listed, entry="agent:desk", tools={"lookup_order": {"class": "read", "at": "agent:lookup_order"}},
                   fails={"outcomes": [], "own": "own_checks:check"}, vary={"tools": ["error"]},
                   env={"prompt": ["AN_ENV_VALUE", "ANOTHER_ENV_VALUE"]})
    for name, text in OWN_FILES.items():
        (desk.folder / name).write_text(text, encoding="utf-8")
    settings = desk.settings.read_text(encoding="utf-8")
    whole = settings.replace('"cases.jsonl"', json.dumps(str(desk.folder / "cases.jsonl")))
    assert whole != settings
    desk.settings.write_text(whole + '\n[rate]\nmix = "mix.toml"\n', encoding="utf-8")
    ran = cli(desk, "hunt", "--yes")
    assert ran.exit == CODES["done"], ran
    # the prompts and the full path are taken out of the settings before anything is confirmed
    desk.settings.write_text(settings[:settings.index("[vary.env]")], encoding="utf-8")
    ran = cli(desk, "confirm", "--yes")
    assert ran.exit == CODES["done"], ran

    hunt = (desk.hunt("desk-1") / "hunt.json").read_text(encoding="utf-8")
    findings = "".join(path.read_text(encoding="utf-8") for path in (desk.hunt("desk-1") / "findings").iterdir())
    made = {run: found for run, found in records(desk).items() if "-reference-" in run}
    manifests = [path.read_text(encoding="utf-8")
                 for path in (desk.hunt("desk-1") / "store").glob("*-reference-*/manifest.json")]
    assert len(made) == len(manifests) > 0
    held = {"hunt.json": hunt, "findings": findings, "reference": json.dumps(made) + "".join(manifests)}
    where = {word: [name for name, text in held.items() if word in text] for word in (
        "CASE_ID_1", "ENV_VALUE", str(desk.folder), "MIX_NAME", "mix.toml", "own_checks", "agent:lookup_order",
        "CHECK_WORD", "CASE_INPUT", "CASE_KEY", "TOOL_RESULT", "THE_REPLY", "OUTCOME_WORD")}
    everywhere, only_the_hunt = ["hunt.json", "findings", "reference"], ["hunt.json"]
    assert where == {
        "CASE_ID_1": everywhere, "ENV_VALUE": everywhere, str(desk.folder): only_the_hunt, "MIX_NAME": only_the_hunt,
        "mix.toml": only_the_hunt, "own_checks": only_the_hunt, "agent:lookup_order": only_the_hunt,
        "CHECK_WORD": ["findings", "reference"], "CASE_INPUT": [], "CASE_KEY": [], "TOOL_RESULT": [], "THE_REPLY": [],
        "OUTCOME_WORD": ["reference"]}


@pytest.mark.parametrize("folder", [MADE_IN, "/home/ana/my agents/desk", "/home/o'brien/desk"])
def test_the_page_s_command_takes_the_path_out_of_a_file_0_3_8_wrote(folder: str, tmp_path: Path) -> None:
    from poisson_break.confirm import _shown_command, _toml

    (block,) = [b for b in docs.blocks((REPO / PAGE).read_text(encoding="utf-8"), PAGE)
                if b.info == "sh" and b.lines[0].startswith("perl ")]
    old = unpacked(tmp_path)
    file = old.hunt("desk-1") / "findings" / "1.toml"
    made = file.read_text(encoding="utf-8")
    arms = ("desk-1-confirm-control", "desk-1-confirm-1")
    line = "trace = " + _toml(_shown_command(*arms, f"{MADE_IN}/break-runs/desk-1/store", 0.2))
    assert made.count(line) == 1, made
    made = made.replace(line, "trace = " + _toml(_shown_command(*arms, f"{folder}/break-runs/desk-1/store", 0.2)))
    file.write_text(made, encoding="utf-8")
    read = cli(old, "findings", "1", "--hunt", "desk-1", "--json")
    assert read.exit == CODES["done"], read
    for _ in range(2):  # and once more, which changes nothing
        subprocess.run(["sh", "-c", "\n".join(block.lines)], cwd=old.folder, check=True, timeout=60)
        now = file.read_text(encoding="utf-8")
        assert [(a, b) for a, b in zip(made.splitlines(), now.splitlines(), strict=True) if a != b
                and not a.startswith("trace = ")] == []
        assert folder not in now and "--store break-runs/desk-1/store" in now.replace("'", ""), now
        assert [path.name for path in file.parent.iterdir()] == ["1.toml"]
    assert cli(old, "findings", "1", "--hunt", "desk-1", "--json").out == read.out
