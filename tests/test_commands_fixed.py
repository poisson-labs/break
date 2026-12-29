"""`recheck --fixed` through the life of a fix: red while the agent is not fixed, green with the fix in, green when nothing
changed, and red again when a pull request takes the fix out.

Four repositories, each gate in a folder that holds only the files a team commits: the `full-loop` example, the
`own-fault` example with a fault of the team's own, and a package whose fix is in a worker process it spawns, installed
as a copy and installed as a link to its source.

- The first screen, to the letter: the plan, the table, the line that offers `--except`, and the one command that comes
  next; exit 4. Then each later one, with its counts.
- An excepted finding is run, shown and passed, and the line says when it can go.
- The run with the fault is made with the fault: every one of them had it land.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import sysconfig
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests import release_docs as docs
from tests.commands_support import CODES, Project, cli, project
from tests.conftest import REPO
from tests.fixed_support import (
    BREAKS, BROKEN, HOLDS, ORDERS, checkout, counts, finding, gate, hunt, orders, plan_block, put, result_block, screen, swap, table,
    tool_file, verdicts, written)
from tests.hunt_commit_support import git, shut_out

LOOKED_UP = [f"tool:lookup_order#1={fault}" for fault in ("error", "timeout", "rate_limited")]


def example(folder: Path, name: str) -> Project:
    """An example of Break's own, hunted and confirmed as its files stand."""
    proj = project(folder, write=False)
    for path in (REPO / "examples" / name).iterdir():
        if path.is_file():
            shutil.copy(path, proj.folder / path.name)
    for words in (("hunt", "--yes"), ("confirm", "--yes")):
        ran = cli(proj, *words)
        assert ran.exit == CODES["done"], ran
    return proj


@pytest.fixture(scope="module")
def full_loop(tmp_path_factory: pytest.TempPathFactory) -> Project:
    return example(tmp_path_factory.mktemp("full-loop"), "full-loop")


@pytest.fixture(scope="module")
def own_fault(tmp_path_factory: pytest.TempPathFactory) -> Project:
    return example(tmp_path_factory.mktemp("own-fault"), "own-fault")


def fix_full_loop(clone: Project) -> None:
    put(clone, "agent.py", (clone.folder / "agent_fixed.py").read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# full-loop, screen by screen
# ---------------------------------------------------------------------------


def test_the_first_time_nothing_is_fixed_and_the_screen_says_what_to_do(full_loop: Project, tmp_path: Path) -> None:
    clone = checkout(full_loop, tmp_path / "clone")
    ran = screen(clone, exit="check")
    plan = plan_block(ran)
    assert plan[:4] == [
        "plan  check that 3 findings stay fixed, on the agent as it is now",
        "  findings  1 tool:lookup_order#1=error, 2 tool:lookup_order#1=timeout, 3 tool:lookup_order#1=rate_limited",
        "  runs      120: 30 with no fault, and 30 with each finding's fault",
        "  cap       2 hours"], ran
    assert result_block(ran) == [
        "failed  3 of 3 findings break the agent",
        "     condition                         verdict           failed with the fault  failed without",
        "  1  tool:lookup_order#1=error         breaks the agent  30 of 30               0 of 30",
        "  2  tool:lookup_order#1=timeout       breaks the agent  30 of 30               0 of 30",
        "  3  tool:lookup_order#1=rate_limited  breaks the agent  30 of 30               0 of 30",
        "  never fixed?  --except 1,2,3 passes them until they are",
        "next: poisson-break replay 1 --hunt order-desk-1"], ran

    # and the command it gives shows the failure, in this folder that holds none of the hunt's runs
    again = cli(clone, "replay", "1", "--hunt", "order-desk-1")
    assert again.exit == CODES["done"] and again.out.startswith("failed  finding 1 on case "), again


def test_a_fix_goes_in_stays_in_and_is_taken_out(full_loop: Project, tmp_path: Path) -> None:
    clone = checkout(full_loop, tmp_path / "clone")
    unfixed = (clone.folder / "agent.py").read_text(encoding="utf-8")
    excepted = gate(clone, "--except", "1,2,3", exit="done")
    assert excepted["sentence"] == "every finding is excepted, so none was held", excepted
    assert verdicts(excepted) == [BREAKS] * 3 and excepted["notes"] == [], excepted

    fix_full_loop(clone)
    ran = screen(clone, exit="done")
    assert result_block(ran)[0] == "passed  3 of 3 findings stay fixed", ran
    assert table(ran) == [(str(n), name, HOLDS, "0 of 30", "0 of 30") for n, name in enumerate(LOOKED_UP, start=1)], ran
    assert "next:" not in ran.out and "never fixed?" not in ran.out, ran

    left_on = screen(clone, "--except", "2", exit="done")
    assert "note: finding 2 (tool:lookup_order#1=timeout) no longer breaks the agent: take 2 off --except" \
        in left_on.err.splitlines(), left_on
    assert result_block(left_on)[0] == "passed  2 of 2 findings stay fixed", left_on
    assert [row[2] for row in table(left_on)] == [HOLDS, f"{HOLDS}, excepted", HOLDS], left_on

    nothing = gate(clone, exit="done")
    assert nothing["sentence"] == "3 of 3 findings stay fixed" and nothing["notes"] == [], nothing
    assert [one["landed"] for one in nothing["findings"]] == [30, 30, 30], nothing

    put(clone, "agent.py", unfixed)
    out = gate(clone, exit="check")
    assert out["sentence"] == "3 of 3 findings break the agent", out
    assert verdicts(out) == [BREAKS] * 3 and counts(out) == [(30, 30, 0, 30)] * 3, out
    assert out["next"] == ["poisson-break replay 1 --hunt order-desk-1"], out


def test_a_clone_made_by_git_with_the_page_s_gitignore_is_enough(full_loop: Project, tmp_path: Path,
                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """The copy the other tests use is what git gives with the ignore file `docs/recheck.md` prints."""
    shut_out(monkeypatch, tmp_path)
    shutil.copytree(full_loop.folder, tmp_path / "team")
    page = "docs/recheck.md"
    (block,) = [b for b in docs.blocks((REPO / page).read_text(encoding="utf-8"), page) if b.language == "gitignore"]
    (tmp_path / "team" / ".gitignore").write_text("\n".join([*block.lines, "__pycache__/"]) + "\n", encoding="utf-8")
    git(tmp_path / "team", "init", "-q", "-b", "main")
    git(tmp_path / "team", "add", "-A")
    git(tmp_path / "team", "commit", "-q", "-m", "The agent, its hunt and its findings")
    git(tmp_path, "clone", "-q", (tmp_path / "team").as_uri(), str(tmp_path / "git" / "project"))
    clone = Project(folder=tmp_path / "git" / "project", home=full_loop.home, runs_log=tmp_path / "runs.jsonl")
    copied = checkout(full_loop, tmp_path / "copied")
    names = [{path.relative_to(one.folder).as_posix() for path in one.folder.rglob("*") if path.is_file()
              and ".git" not in path.parts} - {".gitignore"} for one in (clone, copied)]
    assert names[0] == names[1]
    assert verdicts(gate(clone, exit="check")) == [BREAKS] * 3
    fix_full_loop(clone)
    assert verdicts(gate(clone, exit="done")) == [HOLDS] * 3
    assert git(clone.folder, "status", "--porcelain").stdout.split() == ["M", "agent.py"], "a gate leaves nothing to commit"


# ---------------------------------------------------------------------------
# a fault of the team's own
# ---------------------------------------------------------------------------


def test_a_fault_of_the_team_s_own(own_fault: Project, tmp_path: Path) -> None:
    clone = checkout(own_fault, tmp_path / "clone")
    unfixed = (clone.folder / "shop_agent.py").read_text(encoding="utf-8")
    first = gate(clone, exit="check")
    assert first["sentence"] == "1 of 1 finding breaks the agent", first
    assert finding(first, 1)["condition"] == "tool:lookup_order#1=error_page", first
    assert counts(first) == [(24, 24, 0, 24)], first
    assert verdicts(gate(clone, "--except", "1", exit="done")) == [BREAKS]

    line = '            record = lookup_order(order.group() if order else "")\n'
    swap(clone, "shop_agent.py", line, line + '            if "state: " not in record:\n                continue\n')
    for _ in range(2):  # the fix goes in, then a pull request that changes nothing
        held = gate(clone, exit="done")
        assert held["sentence"] == "1 of 1 finding stays fixed" and counts(held) == [(0, 24, 0, 24)], held
        assert finding(held, 1)["landed"] == 24, held
    put(clone, "shop_agent.py", unfixed)
    assert counts(gate(clone, exit="check")) == [(24, 24, 0, 24)]


@pytest.mark.parametrize("settings, condition, breaks", [
    ({"env": {"policy": ["strict"]}, "vary": {"tools": []}}, "env:policy=strict", 'cfg.get("policy") == "strict"'),
    ({"vary": {"tools": [], "inputs": ["padded"]}}, "input:padded", "len(order) > 40"),
])
def test_a_finding_that_is_no_tool_s(tmp_path: Path, settings: dict[str, Any], condition: str, breaks: str) -> None:
    """A setting of the agent's own, and a change to what it is asked."""
    unfixed = BROKEN.replace('order, hit = cfg["input"], ()\n', f'order, hit = cfg["input"], ()\n    odd = {breaks}\n').replace(
        "    if ended_badly(order, hit):", "    if odd:")
    made = written(tmp_path / "made", {"desk.py": unfixed, "tools.py": tool_file("lookup_order")}, **settings)
    made.write(case_list=[{"id": f"c{order}", "input": f"where is order {order}"} for order in ORDERS])
    clone = checkout(hunt(made, findings=1), tmp_path / "clone")
    first = gate(clone, exit="check")
    assert finding(first, 1)["condition"] == condition and counts(first) == [(12, 12, 0, 12)], first
    text = clone.settings.read_text(encoding="utf-8")
    clone.settings.write_text(text.partition("\n[vary.env]")[0] + "\n", encoding="utf-8")
    assert counts(gate(clone, exit="check")) == [(12, 12, 0, 12)], "a value taken out of [vary.env] is still the finding's"
    swap(clone, "desk.py", "    if odd:", "    if False:")
    held = gate(clone, "--strict", exit="done")
    assert finding(held, 1)["landed"] == 12 and counts(held) == [(0, 12, 0, 12)] and held["notes"] == [], held


# ---------------------------------------------------------------------------
# an installed package, whose fix runs in a process it spawns
# ---------------------------------------------------------------------------

DESK = '''\
import concurrent.futures
import multiprocessing

from poisson_prove import Episode

from my_app import tools, worker


def desk(cfg, seed):
    try:
        tools.lookup_order(cfg["input"])
    except Exception:
        with concurrent.futures.ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn")) as pool:
            if not pool.submit(worker.recovers).result():
                return Episode(outcome="unresolved", t=0.0, horizon=1.0, meta={})
    return Episode(outcome="resolved", t=1.0, horizon=1.0, meta={})
'''
WORKER = "def recovers():\n    return {}\n"


def environment(folder: Path) -> tuple[Path, Path]:
    """A virtual environment laid out by hand, its Python and its packages' folder: what runs these tests is on its path,
    so nothing is fetched and no installer is run."""
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(folder)], check=True, timeout=120)
    (packages,) = folder.glob("lib/python*/site-packages")
    ours = {sysconfig.get_path("purelib"), sysconfig.get_path("platlib")}
    (packages / "the_tests_own.pth").write_text("".join(f"{path}\n" for path in sorted(ours)), encoding="utf-8")
    return folder / "bin" / "python", packages


def as_a_copy(source: Path, packages: Path) -> None:
    """What `pip install .` leaves: the package copied, so the checkout's own files are not the ones that run."""
    shutil.rmtree(packages / "my_app", ignore_errors=True)
    shutil.copytree(source / "src" / "my_app", packages / "my_app", ignore=shutil.ignore_patterns("__pycache__"))


def as_a_link(source: Path, packages: Path) -> None:
    """What `pip install -e .` leaves for a `src` layout: a line on the path."""
    (packages / "_my_app.pth").write_text(f"{source / 'src'}\n", encoding="utf-8")


@pytest.mark.parametrize("install", [as_a_copy, as_a_link])
def test_an_installed_package_whose_fix_is_in_a_spawned_worker(install: Callable[[Path, Path], None], tmp_path: Path,
                                                               monkeypatch: pytest.MonkeyPatch) -> None:
    python, packages = environment(tmp_path / "venv")
    monkeypatch.setattr("tests.commands_support.sys.executable", str(python))
    repository = tmp_path / "repository"
    for name, text in {"__init__.py": "", "tools.py": tool_file("lookup_order"), "desk.py": DESK}.items():
        path = repository / "src" / "my_app" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    worker = repository / "src" / "my_app" / "worker.py"

    def pull_request(*, fixed: bool) -> None:
        worker.write_text(WORKER.format(fixed), encoding="utf-8")
        install(repository, packages)

    pull_request(fixed=False)
    made = written(tmp_path / "made", {}, entry="my_app.desk:desk",
                   search={"cases_per_condition": 1, "control_repeats": 1},
                   tools={"lookup_order": {"class": "read", "at": "my_app.tools:lookup_order"}})
    made.write(case_list=orders("4821", "4822"))
    hunt(made, findings=1)
    clone = checkout(made, tmp_path / "clone")
    first = gate(clone, exit="check")
    assert verdicts(first) == [BREAKS] and counts(first) == [(8, 8, 0, 8)], first
    pull_request(fixed=True)
    for _ in range(2):
        assert counts(gate(clone, exit="done")) == [(0, 8, 0, 8)]
    pull_request(fixed=False)
    assert counts(gate(clone, exit="check")) == [(8, 8, 0, 8)]
