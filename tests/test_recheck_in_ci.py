"""The workflow "Checking a fix" gives for CI does what the page says, run as the page prints it.

The workflow is read out of `docs/recheck.md` and its `run:` steps are run in order, each in a `bash -e` of its own as
GitHub runs them, in a clone two commits deep of a merge commit: what `actions/checkout` leaves on the runner for a
pull request. Only the step that installs is passed over: the Break under test is the one installed.

- The gate is red on a pull request that takes a merged fix out again and on one that makes the agent fail every
  request, and green on the fix itself and on one that changes nothing, whether or not the finding is fixed yet.
- It is so for an agent in one file, for one in a package whose fix is in another module than the agent's function,
  for one a folder down, and for tools reached by a `wrap` line and by `at` in `break.toml`.
- The old agent is the first parent of the merge that is tested, wherever main is by the time the job runs.
- With `--strict` a pull request that changes nothing is red until there are the repeats to tell: for the example, 8
  while a finding is not fixed, and 4 once it is.
- What the job printed is on the run's summary, as one block of text, and the job ends with Break's own exit code.
- The files the page says to commit are the only ones there.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import textwrap
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests import release_docs as docs
from tests.conftest import REPO, guarded_env
from tests.hunt_commit_support import git, shut_out

PAGE = "docs/recheck.md"

SETTINGS = """\
version = 1

[target]
kind = "rollout"
entry = "{entry}"
cases = "cases.jsonl"

[tools]
lookup_order = {{ class = "read", at = "{at}" }}

[fails]
outcomes = ["unresolved"]

[vary]
tools = ["error"]
inputs = []
max_call = 1

[search]
strategy = "screen"
runs = 60
control_repeats = 2
cases_per_condition = 3
seed = 7

[confirm]
candidates = 3
repeats = 6
"""
CASES = "".join(f'{{"id": "order-{n}", "input": "{n}"}}\n' for n in (4821, 4822, 4823))
TOOL = '''\
ORDERS = {"4821": "shipped", "4822": "delivered", "4823": "packed"}


def lookup_order(order):
    return ORDERS[order]
'''
LOOK = '''\
def look(order):
    for _ in range(TRIES):
        try:
            return lookup_order(order)
        except Exception:
            pass
    return None
'''
DESK = '''\
def desk(cfg, seed):
    found = look(cfg["input"])
    return Episode(outcome="resolved" if found else "unresolved", t=1.0, horizon=1.0, meta={"reply": found or "sorry"})
'''
EPISODE = "from poisson_prove import Episode\n"


def one_file(tries: int) -> dict[str, str]:
    return {"agent.py": f"{EPISODE}\nTRIES = {tries}\n{TOOL}\n\n{LOOK}\n\n{DESK}"}


def package(tries: int) -> dict[str, str]:
    """The tool, the look-up that is mended and the agent's function, each in a module of its own."""
    return {"my_app/__init__.py": "", "my_app/tools.py": TOOL,
            "my_app/looking.py": f"from my_app.tools import lookup_order\n\nTRIES = {tries}\n\n\n{LOOK}",
            "my_app/desk.py": f"{EPISODE}\nfrom my_app.looking import look\n\n\n{DESK}"}


def example(name: str) -> dict[str, str]:
    return {"agent.py": (REPO / "examples" / "full-loop" / name).read_text(encoding="utf-8")}


def failing(files: dict[str, str]) -> dict[str, str]:
    """The agent, giving every request up."""
    name, text = list(files.items())[-1]
    assert text.count('outcome="resolved"') == 1, name
    return {**files, name: text.replace('outcome="resolved"', 'outcome="unresolved"')}


@dataclass(frozen=True)
class Shape:
    """An agent as it was found failing and as mended, the files beside it, and the folder it is in."""

    broken: dict[str, str]
    mended: dict[str, str]
    beside: dict[str, str]
    folder: str = "."


def _settings(entry: str, at: str) -> dict[str, str]:
    return {"break.toml": SETTINGS.format(entry=entry, at=at), "cases.jsonl": CASES}


SHAPES = {
    "the example, with a wrap line": Shape(
        example("agent.py"), example("agent_fixed.py"),
        {name: (REPO / "examples" / "full-loop" / name).read_text(encoding="utf-8")
         for name in ("break.toml", "cases.jsonl")}),
    "one file, reached by at": Shape(one_file(1), one_file(3), _settings("agent:desk", "agent:lookup_order")),
    "a package, reached by at": Shape(package(1), package(3), _settings("my_app.desk:desk", "my_app.tools:lookup_order")),
    "one file, a folder down": Shape(one_file(1), one_file(3), _settings("agent:desk", "agent:lookup_order"), "desk"),
}


# ---------------------------------------------------------------------------
# the page's workflow
# ---------------------------------------------------------------------------


def shown(language: str) -> str:
    """The one block of a language the page shows."""
    (block,) = [b for b in docs.blocks((REPO / PAGE).read_text(encoding="utf-8"), PAGE) if b.language == language]
    return "\n".join(block.lines) + "\n"


def workflow() -> str:
    return shown("yaml")


def steps() -> list[str]:
    """What each `run:` of the workflow runs, in order: a line, or the block of lines under `run: |`."""
    lines = workflow().splitlines()
    found = []
    for n, line in enumerate(lines):
        start = re.match(r"^(\s+(?:- )?)run: (.*)$", line)
        if start is None:
            continue
        if start[2] != "|":
            found.append(start[2])
            continue
        deep = len(start[1])
        block = []
        for under in lines[n + 1:]:
            if under.strip() and len(under) - len(under.lstrip()) <= deep:
                break
            block.append(under)
        found.append(textwrap.dedent("\n".join(block)).rstrip() + "\n")
    return found


@dataclass(frozen=True)
class Job:
    """A job's end: the exit code of the step that failed, or 0, what was printed, and the run's summary."""

    exit: int
    printed: str
    summary: str
    folder: Path


# ---------------------------------------------------------------------------
# a repository on GitHub, and its runner
# ---------------------------------------------------------------------------


def _env(home: Path, **more: str) -> dict[str, str]:
    env = guarded_env()
    env.update(HOME=str(home), PATH=f"{Path(sys.executable).parent}:{env['PATH']}", **more)
    return env


class Hosted:
    """A repository whose main holds the agent as it was found failing, its hunt and its finding files, with only the
    files the page says to commit, and the job run on a pull request to it."""

    def __init__(self, tmp: Path, shape: Shape) -> None:
        self.tmp, self.shape = tmp, shape
        self.root = tmp / "repository"
        self.folder = self.root / shape.folder
        self.home = tmp / "home"
        self.home.mkdir()
        self.folder.mkdir(parents=True)
        self.jobs = 0
        git(self.root, "init", "-q", "-b", "main")
        self.write({**shape.beside, **shape.broken, ".gitignore": ignored()})
        for words in (("hunt", "--yes"), ("confirm", "--yes")):
            done = subprocess.run(["poisson-break", *words], cwd=self.folder, env=_env(self.home),
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
            assert done.returncode == 0, done.stdout + done.stderr
        self.commit("The agent, its hunt and its findings")
        held = {Path(path).relative_to(shape.folder).parts[2:] for path in git(self.root, "ls-files").stdout.splitlines()
                if "break-runs/" in path}
        findings = {("findings", path.name) for path in self.folder.glob("break-runs/*/findings/*.toml")}
        assert findings and held == {("hunt.json",), *findings}, held

    def write(self, files: dict[str, str]) -> None:
        for name, text in files.items():
            (self.folder / name).parent.mkdir(parents=True, exist_ok=True)
            (self.folder / name).write_text(text, encoding="utf-8")

    def commit(self, message: str) -> None:
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", message)

    def pull(self, files: dict[str, str], *, merged: bool = False,
             meanwhile: Callable[[], None] | None = None, strict: bool = False) -> Job:
        """The job run on a pull request that writes `files`, as GitHub tests it: on its merge into main. `meanwhile`
        is what lands on main once that merge is made and before the job starts."""
        self.jobs += 1
        branch = f"pull-{self.jobs}"
        git(self.root, "checkout", "-q", "-b", branch)
        self.write(files)
        self.commit(f"Pull request {self.jobs}")
        git(self.root, "checkout", "-q", "main")
        git(self.root, "checkout", "-q", "-b", f"{branch}-merge")
        git(self.root, "merge", "-q", "--no-ff", "-m", f"Merge {branch} into main", branch)
        git(self.root, "checkout", "-q", "main")
        if meanwhile is not None:
            meanwhile()
        job = self.run(f"{branch}-merge", strict)
        if merged:
            git(self.root, "merge", "-q", "--ff-only", f"{branch}-merge")
        return job

    def run(self, ref: str, strict: bool) -> Job:
        runner = self.tmp / f"runner-{self.jobs}"
        depth = re.search(r"^\s+fetch-depth: (\d+)$", workflow(), re.MULTILINE)
        git(self.tmp, "clone", "-q", "--depth", depth[1] if depth else "1", "--branch", ref, self.root.as_uri(),
            str(runner))
        summary = self.tmp / f"summary-{self.jobs}.md"
        summary.touch()
        printed, code = "", 0
        for script in steps():
            if script.startswith("pip install "):
                continue
            if strict:
                script = script.replace("recheck --yes --check ", "recheck --yes --check --strict ")
            done = subprocess.run(["bash", "--noprofile", "--norc", "-e", "-c", script], cwd=runner / self.shape.folder,
                                  env=_env(self.home, GITHUB_STEP_SUMMARY=str(summary)), stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=300)
            printed += done.stdout
            code = done.returncode
            if code:
                break
        return Job(code, printed, summary.read_text(encoding="utf-8"), runner / self.shape.folder)


def ignored() -> str:
    """The `.gitignore` the page gives, and Python's own files."""
    return shown("gitignore") + "__pycache__/\n"


def said(job: Job) -> list[str]:
    """What the job says of each finding: the phrase, with the share that failed before and now."""
    return re.findall(r"^\s+\d+  tool:lookup_order#1=\w+\s+(.+?)\s{2,}(\d\.\d+ before · \d\.\d+ now)", job.printed,
                      re.MULTILINE)


# ---------------------------------------------------------------------------
# the tests
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _git_shut_out(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    shut_out(monkeypatch, tmp_path)


@pytest.mark.parametrize("name", list(SHAPES))
def test_the_gate_is_red_when_a_fix_is_taken_out_and_green_when_nothing_changes(name: str, tmp_path: Path) -> None:
    shape = SHAPES[name]
    hosted = Hosted(tmp_path, shape)

    nothing = hosted.pull({"README.md": "The desk.\n"})
    assert nothing.exit == 0, nothing.printed
    assert said(nothing) and {numbers for _, numbers in said(nothing)} == {"1.000 before · 1.000 now"}, nothing.printed

    fix = hosted.pull(shape.mended, merged=True)
    assert fix.exit == 0, fix.printed
    assert set(said(fix)) == {("fails less", "1.000 before · 0.000 now")}, fix.printed

    nothing = hosted.pull({"README.md": "The desk.\n"})
    assert nothing.exit == 0, nothing.printed
    assert {numbers for _, numbers in said(nothing)} == {"0.000 before · 0.000 now"}, nothing.printed

    for files in (shape.broken, failing(shape.mended)):
        worse = hosted.pull(files)
        assert worse.exit == 4, worse.printed
        assert set(said(worse)) == {("fails more", "0.000 before · 1.000 now")}, worse.printed


@pytest.mark.parametrize("repeats, before_the_fix, after_it", [(3, 4, 4), (4, 4, 0), (8, 0, 0)])
def test_strict_is_for_when_every_finding_is_fixed_and_the_repeats_can_tell(repeats: int, before_the_fix: int,
                                                                            after_it: int, tmp_path: Path) -> None:
    """The three counts are the ones the page gives for its example."""
    page = " ".join((REPO / PAGE).read_text(encoding="utf-8").split())
    assert ("with the example's 3 a pull request that changes nothing is `too small to tell` and fails, and with 4 it is "
            "`no significant difference` and passes") in page
    assert ("with repeats enough, 8 in the example, a finding nobody fixed is `no significant difference` and "
            "passes") in page
    shape = SHAPES["the example, with a wrap line"]
    settings = shape.beside["break.toml"]
    assert settings.count("\nrepeats = 3\n") == 1, settings
    beside = {**shape.beside, "break.toml": settings.replace("\nrepeats = 3\n", f"\nrepeats = {repeats}\n")}
    hosted = Hosted(tmp_path, Shape(shape.broken, shape.mended, beside))
    unfixed = hosted.pull({"README.md": "The desk.\n"}, strict=True)
    assert unfixed.exit == before_the_fix and {phrase for phrase, _ in said(unfixed)} == {
        f"still fails, {'too small to tell' if before_the_fix else 'no significant difference'}"}, unfixed.printed
    hosted.write(shape.mended)
    hosted.commit("The fix")
    fixed = hosted.pull({"README.md": "The desk.\n"}, strict=True)
    assert fixed.exit == after_it, fixed.printed


def in_a_block(summary: str) -> str:
    """What the summary shows as one fenced block, and nothing beside it."""
    lines = summary.splitlines()
    assert lines[0] == lines[-1] == "```" and "```" not in lines[1:-1], summary
    return "\n".join(lines[1:-1]) + "\n"


def test_the_summary_of_the_run_says_which_finding_got_worse_and_the_exit_code_stays(tmp_path: Path) -> None:
    """A red pull request, a green one, and one Break refuses: each one's summary is what Break printed, whole, and
    the step ends as Break did."""
    shape = SHAPES["one file, reached by at"]
    hosted = Hosted(tmp_path, shape)
    hosted.write(shape.mended)
    hosted.commit("The fix")

    red = hosted.pull(shape.broken)
    assert red.exit == 4, red.printed
    shown = in_a_block(red.summary)
    assert re.search(r"^  1  tool:lookup_order#1=error  fails more  0\.000 before · 1\.000 now$", shown, re.MULTILINE), shown
    assert red.printed.endswith(shown), red.printed

    green = hosted.pull({"README.md": "The desk.\n"})
    assert green.exit == 0, green.printed
    assert green.printed.endswith(in_a_block(green.summary))

    refused = hosted.pull({"cases.jsonl": CASES + '{"id": "order-1", "input": "1"}\n'})
    assert refused.exit == 1, refused.printed
    assert in_a_block(refused.summary).startswith("error: "), refused.summary


def test_the_old_agent_is_the_one_the_pull_request_was_tested_against(tmp_path: Path) -> None:
    """Main moves on between the merge GitHub tests and the job: the fix is taken out of main itself. The pull request
    changes nothing and is still compared with the main it was merged into."""
    shape = SHAPES["one file, reached by at"]
    hosted = Hosted(tmp_path, shape)
    hosted.write(shape.mended)
    hosted.commit("The fix")

    def undone() -> None:
        hosted.write(shape.broken)
        hosted.commit("The fix taken out of main")

    job = hosted.pull({"README.md": "The desk.\n"}, meanwhile=undone)
    assert job.exit == 0, job.printed
    assert {numbers for _, numbers in said(job)} == {"0.000 before · 0.000 now"}, job.printed
    assert (job.folder / "before" / "agent.py").read_text(encoding="utf-8") == shape.mended["agent.py"]


def test_a_pull_request_whose_agent_is_not_on_main_is_refused(tmp_path: Path) -> None:
    """The agent's module moved: there is no agent of that name before the pull request, and the job says so, red. It
    is never compared with itself."""
    shape = SHAPES["one file, reached by at"]
    hosted = Hosted(tmp_path, shape)
    moved = {"desk.py": shape.broken["agent.py"], **_settings("desk:desk", "desk:lookup_order")}
    job = hosted.pull(moved)
    assert job.exit == 1, job.printed
    assert 'the target "agent_before:agent" could not be loaded' in job.printed, job.printed
    assert not said(job)


def test_an_agent_installed_as_a_copy_is_refused_and_not_compared_with_itself(tmp_path: Path) -> None:
    """A package installed without `-e` is loaded from where it was installed, on both sides alike unless the old one
    is taken from `before/`: the step takes it from there."""
    shape = SHAPES["a package, reached by at"]
    hosted = Hosted(tmp_path, shape)
    hosted.write(shape.mended)
    hosted.commit("The fix")
    installed = tmp_path / "installed"
    shutil.copytree(hosted.folder / "my_app", installed / "my_app")
    hosted.pull(shape.broken)
    runner = hosted.tmp / f"runner-{hosted.jobs}"
    assert (runner / "before" / "my_app" / "looking.py").read_text(encoding="utf-8") == shape.mended["my_app/looking.py"]
    loaded = subprocess.run(
        [sys.executable, "-c", "import sys\nsys.path[:0] = [sys.argv[1]]\nimport my_app.desk\nsys.path[:0] = ['.']\n"
         "import agent_before\nprint(agent_before.agent.__code__.co_filename)", str(installed)],
        cwd=runner, env=_env(hosted.home), capture_output=True, text=True, timeout=60)
    assert loaded.returncode == 0, loaded.stderr
    assert Path(loaded.stdout.strip()).samefile(runner / "before" / "my_app" / "desk.py")
