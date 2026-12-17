"""What the release says about Prove and Trace, what the lab reads from a finding file, the release's own check of
the requirements, and CI's lanes.

Invariants held here (release compatibility):
- BK17.3   It runs at the floors and at the newest: CI keeps the suite on 3.11, 3.12, 3.13 and 3.14 at the newest
           Prove and Trace the resolver takes (Trace on 3.14 too), and adds one lane on 3.11 at
           `poisson-prove==0.7.1` and `poisson-trace==0.1.0`, and one on 3.14 at `poisson-prove==0.7.1` and the
           first Trace that runs there, inside the existing `ci.yml`; no workflow is added.
           (Whether the suite passes there is CI's to say. The other floors, and the release's jobs, are held in
           `tests/test_workflow_jobs.py`.)
- BK17.13  No line cites a private issue or the old pins: no file under `src`, `tests`, `docs`, `examples`,
           `scripts`, the README, or the changelog's next entry names the issue that lives only in Trace's private
           archive, or that archive; no page a user reads says Prove or Trace is pinned or at one exact version, or
           names 0.1.0a1. The README and the reference say that `confirm` and `recheck` need Trace, which an install
           brings on 3.14 as on 3.11 to 3.13, and no page says Trace runs on 3.11 to 3.13 only; the reference
           gives the floors and the markers.
- BK17.15  `poisson_break.finding/1`'s keys hold: a finding file written today has every key a finding always has, by
           name, and of the keys a finding may leave out (a value that is none, since TOML has no null) only those;
           its three tables hold their keys; and `docs/findings.md` and `docs/reference.md` each say the schema is
           stable, in the sentence the promise is made in.
- BK17.16  The release check reads floors: `release_check.py dist` refuses a `pyproject.toml` that pins Prove or Trace
           with `==`, caps either, leaves Trace out on any Python, or requires it on 3.14 under the floor it holds
           for 3.11 to 3.13, naming the requirement, and passes the floors.
- BK17.18  The copy holds: the files the release changes outside the pages (the project file, the release check,
           the clean-install script, CI's workflow, and the modules that print the new lines) name no decision
           number, no session, no module id and no person. The pages are read by the words test
           (`test_release_words.py`).
"""

from __future__ import annotations

import dataclasses
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest

from tests.confirm_support import PLANTED, confirm_module, ready, stand_in
from tests.conftest import REPO
from tests.release_compat_support import TRACE_FLOOR_3_14

#: Built from parts, so this file does not hold what it looks for.
PRIVATE = ("trace" + "#31", "trace" + "-archive", "trace/issues/" + "31")
OLD_TRACE = "0.1.0" + "a1"

PAGES = [REPO / "README.md", *sorted((REPO / "docs").rglob("*.md")), *sorted((REPO / "examples").rglob("*.md"))]


def _section(text: str, heading: str) -> str:
    found = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    assert found, f"no ## {heading}"
    return found.group(1)


def _paragraphs(text: str) -> list[str]:
    return [" ".join(p.split()) for p in re.split(r"\n\s*\n", text) if p.strip()]


def _next_changelog_entry() -> str:
    """The changelog's first section when it is a release after 0.1.1; nothing while 0.1.1 is the latest."""
    text = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    sections = re.split(r"(?m)^(?=## )", text)
    first = next((s for s in sections if s.startswith("## ")), "")
    return "" if re.match(r"## 0\.1\.1\b", first) else first


# ---------------------------------------------------------------------------
# BK17.13  no private issue, no old pins
# ---------------------------------------------------------------------------


def test_no_file_cites_the_private_issue_or_archive() -> None:
    files = [p for top in ("src", "tests", "docs", "examples", "scripts") for p in sorted((REPO / top).rglob("*"))
             if p.is_file() and "__pycache__" not in p.parts]
    files.append(REPO / "README.md")
    found = []
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        found += [f"{path.relative_to(REPO)}: {needle}" for needle in PRIVATE if needle in text]
    found += [f"CHANGELOG.md (next entry): {needle}" for needle in PRIVATE if needle in _next_changelog_entry()]
    assert found == [], found


def test_no_page_says_prove_or_trace_is_pinned_or_names_the_old_trace() -> None:
    pinned = re.compile(r"\bpinned\b|\bpins?\b|\bexact(?:ly)? (?:pin|version)", re.I)
    found = []
    for path in PAGES:
        for paragraph in _paragraphs(path.read_text(encoding="utf-8")):
            if OLD_TRACE in paragraph:
                found.append(f"{path.relative_to(REPO)}: {OLD_TRACE}: {paragraph[:120]}")
            if re.search(r"\b(?:Prove|Trace|poisson-prove|poisson-trace)\b", paragraph) and pinned.search(paragraph):
                found.append(f"{path.relative_to(REPO)}: pinned: {paragraph[:120]}")
    entry = _next_changelog_entry()
    if OLD_TRACE in entry:
        found.append(f"CHANGELOG.md (next entry): {OLD_TRACE}")
    assert found == [], found


def test_the_readme_says_confirm_and_recheck_need_trace_and_an_install_brings_it_on_3_14() -> None:
    text = (REPO / "README.md").read_text(encoding="utf-8")
    first_screen = text[:text.index("\n## ")]
    status = _section(text, "Status")
    for where, part in (("the first screen", first_screen), ("Status", status)):
        said = [p for p in _paragraphs(part) if "3.11" in p]
        assert said, f"{where} gives no Python"
        assert any("3.14" in p and "Trace" in p and "confirm" in p for p in said), (where, said)


def test_no_page_says_trace_runs_on_3_11_to_3_13_only() -> None:
    found = [f"{path.relative_to(REPO)}: {paragraph[:160]}"
             for path in PAGES for paragraph in _paragraphs(path.read_text(encoding="utf-8"))
             if "Trace" in paragraph and re.search(r"3\.11 to 3\.13", paragraph)]
    assert found == [], found


def test_the_reference_gives_the_floors_and_the_markers() -> None:
    depends = " ".join(_section((REPO / "docs" / "reference.md").read_text(encoding="utf-8"),
                                "What it depends on").split())
    for fact in ("poisson-prove>=0.7.1", "poisson-trace>=0.1.0", f"poisson-trace>={TRACE_FLOOR_3_14}", "3.14"):
        assert fact in depends, (fact, depends)


# ---------------------------------------------------------------------------
# BK17.15  finding/1's keys
# ---------------------------------------------------------------------------

ALWAYS = {"schema", "number", "hunt", "condition", "cases", "repeats", "stage", "arm", "control_arm", "q",
          "judged_by", "flagged", "reference", "replay", "trace", "kinds", "signals", "left_out"}
MAY_LEAVE_OUT = {"rate", "control_rate", "difference", "lo", "hi", "p", "adjusted_p"}
SIGNALS = {"gave_up", "retry_storm", "over_budget"}
LEFT_OUT = {"not re-run on the old version", "not re-run on the new version", "no outcome on the old version",
            "no outcome on the new version"}
PROMISE = ("poisson_break.finding/1 is stable: within one schema number no key is renamed or removed, and keys "
           "are only added.")


def _held_to_finding_1(held: dict[str, Any], where: str) -> None:
    assert held["schema"] == "poisson_break.finding/1", where
    keys = set(held)
    assert ALWAYS <= keys, (where, sorted(ALWAYS - keys))
    assert keys <= ALWAYS | MAY_LEAVE_OUT, (where, sorted(keys - ALWAYS - MAY_LEAVE_OUT))
    assert set(held["signals"]) == SIGNALS, where
    assert set(held["left_out"]) == LEFT_OUT, where
    assert held["kinds"] and all(isinstance(k, str) and isinstance(v, int) for k, v in held["kinds"].items()), where


@pytest.fixture(scope="module")
def written(tmp_path_factory: pytest.TempPathFactory) -> tuple[Any, Any]:
    """A hunt with a finding written by the confirm stage, and that finding."""
    tmp = tmp_path_factory.mktemp("finding")
    with pytest.MonkeyPatch.context() as monkeypatch:
        stand_in(monkeypatch, tmp / "trace")
        h = ready(tmp / "hunts", PLANTED)
        (finding, *_) = confirm_module().confirm(h).findings
    return h, finding


def test_a_finding_written_today_has_every_key_it_always_has_and_only_those_it_may_leave_out(
        written: tuple[Any, Any]) -> None:
    h, finding = written
    path = Path(h.folder) / "findings" / f"{finding.number}.toml"
    held = tomllib.loads(path.read_text(encoding="utf-8"))
    _held_to_finding_1(held, str(path))
    assert MAY_LEAVE_OUT <= set(held), "a confirmed finding has every number"


def test_a_finding_whose_numbers_are_none_leaves_out_those_keys_only(written: tuple[Any, Any]) -> None:
    """Its numbers none and nothing flagged: the numbers go, and `flagged` stays, an empty list."""
    h, finding = written
    bare = dataclasses.replace(finding, number=finding.number + 50, flagged=(), **{k: None for k in MAY_LEAVE_OUT})
    path = confirm_module().write_finding(h, bare)
    held = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    _held_to_finding_1(held, str(path))
    assert set(held) == ALWAYS
    assert held["flagged"] == []


def test_the_finding_file_the_docs_show_is_a_finding_1() -> None:
    text = (REPO / "docs" / "findings.md").read_text(encoding="utf-8")
    block = re.search(r"```toml\n(schema = \"poisson_break\.finding/1\".*?)```", text, re.S)
    assert block, "docs/findings.md shows no finding file"
    _held_to_finding_1(tomllib.loads(block.group(1)), "docs/findings.md")


@pytest.mark.parametrize("page", ["findings.md", "reference.md"])
def test_the_docs_say_finding_1_is_stable(page: str) -> None:
    text = " ".join((REPO / "docs" / page).read_text(encoding="utf-8").replace("`", "").split())
    assert PROMISE in text, page


# ---------------------------------------------------------------------------
# BK17.16  the release check reads floors
# ---------------------------------------------------------------------------

BEFORE = "\"poisson-trace>=0.1.0; python_version < '3.14'\""
FROM_3_14 = f"\"poisson-trace>={TRACE_FLOOR_3_14}; python_version >= '3.14'\""
FLOORS = ('"poisson-prove>=0.7.1"', f"{BEFORE},\n    {FROM_3_14}")
REQUIREMENTS = [
    pytest.param(FLOORS, None, id="the floors"),
    pytest.param(('"poisson-prove==0.7.1"', FLOORS[1]), "poisson-prove", id="prove pinned"),
    pytest.param((FLOORS[0], f"\"poisson-trace==0.1.0; python_version < '3.14'\",\n    {FROM_3_14}"), "poisson-trace",
                 id="trace pinned"),
    pytest.param((FLOORS[0], f"{BEFORE},\n    \"poisson-trace=={TRACE_FLOOR_3_14}; python_version >= '3.14'\""),
                 "poisson-trace", id="trace pinned on 3.14"),
    pytest.param(('"poisson-prove>=0.7.1,<0.8"', FLOORS[1]), "poisson-prove", id="prove capped"),
    pytest.param((FLOORS[0], f"\"poisson-trace>=0.1.0,<0.2; python_version < '3.14'\",\n    {FROM_3_14}"),
                 "poisson-trace", id="trace capped"),
    pytest.param((FLOORS[0], BEFORE), "poisson-trace", id="trace left out on 3.14"),
    pytest.param((FLOORS[0], FROM_3_14), "poisson-trace", id="trace left out before 3.14"),
    pytest.param((FLOORS[0], '"poisson-trace>=0.1.0"'), "poisson-trace", id="trace from 0.1.0 on 3.14"),
    pytest.param((FLOORS[0], f"{BEFORE},\n    \"poisson-trace>=0.1.0; python_version >= '3.14'\""),
                 "poisson-trace", id="trace on 3.14 under the older floor"),
    pytest.param((FLOORS[0], f"\"poisson-trace>=0.1.0; python_version < '3.15'\",\n    {FROM_3_14}"),
                 "poisson-trace", id="trace with another marker"),
    pytest.param(('"poisson-prove==0.7.1"', '"poisson-trace==0.1.0a1"'), "poisson-prove", id="the old pins"),
]


def _tree(root: Path, prove: str, trace: str) -> None:
    """A copy of what the release builds from, with Prove and Trace required as given."""
    for name in ("src", "examples"):
        shutil.copytree(REPO / name, root / name, ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("README.md", "LICENSE", "NOTICE", "CHANGELOG.md"):
        shutil.copy(REPO / name, root / name)
    (root / ".github" / "release").mkdir(parents=True)
    shutil.copy(REPO / ".github" / "release" / "release_check.py", root / ".github" / "release" / "release_check.py")
    text = (REPO / "pyproject.toml").read_text(encoding="utf-8")
    deps = re.search(r"(?ms)^dependencies = \[\n(.*?)^\]", text)
    assert deps, "pyproject.toml has no dependencies list"
    others = [line for line in deps.group(1).splitlines()
              if line.strip() and not re.search(r'"poisson-(?:prove|trace)\b', line)]
    lines = [f"    {prove},", f"    {trace},", *others]
    (root / "pyproject.toml").write_text(text[:deps.start(1)] + "\n".join(lines) + "\n" + text[deps.end(1):],
                                         encoding="utf-8")


@pytest.mark.parametrize("requirements, named", REQUIREMENTS)
def test_the_release_check_refuses_pins_caps_and_a_missing_marker_and_passes_the_floors(
        tmp_path: Path, requirements: tuple[str, str], named: str | None) -> None:
    root = tmp_path / "tree"
    _tree(root, *requirements)
    built = subprocess.run([sys.executable, "-m", "hatchling", "build", "-t", "wheel", "-t", "sdist", "-d", "dist"],
                           cwd=root, capture_output=True, text=True, timeout=300)
    assert built.returncode == 0, built.stdout + built.stderr
    checked = subprocess.run([sys.executable, str(root / ".github" / "release" / "release_check.py"), "dist", "dist"],
                             cwd=root, capture_output=True, text=True, timeout=300)
    said = checked.stdout + checked.stderr
    if named is None:
        assert checked.returncode == 0, said
    else:
        assert checked.returncode == 1, said
        assert named in said, said


# ---------------------------------------------------------------------------
# BK17.3  CI's lanes
# ---------------------------------------------------------------------------

WORKFLOWS = REPO / ".github" / "workflows"


def _jobs(text: str) -> dict[str, str]:
    """Each job of a workflow by its id, with its text: the lines indented under it in `jobs:`."""
    body = text.split("\njobs:\n", 1)[1]
    found: dict[str, str] = {}
    name = None
    for line in body.splitlines():
        top = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if top:
            name = top.group(1)
            found[name] = ""
        elif name is not None and (line.startswith("    ") or not line.strip()):
            found[name] += line + "\n"
        elif line.strip() and not line.startswith(" "):
            break
    return found


def test_no_workflow_is_added() -> None:
    assert sorted(p.name for p in WORKFLOWS.iterdir()) == ["ci.yml", "release.yml"]


def test_ci_runs_the_suite_on_3_11_to_3_14() -> None:
    jobs = _jobs((WORKFLOWS / "ci.yml").read_text(encoding="utf-8"))
    newest = [text for text in jobs.values() if re.search(r'python:\s*\["3\.11",\s*"3\.12",\s*"3\.13",\s*"3\.14"\]', text)
              and "pytest" in text]
    assert newest, "no job runs the suite on 3.11, 3.12, 3.13 and 3.14"


def test_ci_runs_the_suite_on_3_14_at_its_floors() -> None:
    """One lane at `poisson-prove==0.7.1` and the first Trace that runs on 3.14, on 3.14: the job that names the two
    runs pytest and names 3.14."""
    jobs = _jobs((WORKFLOWS / "ci.yml").read_text(encoding="utf-8"))
    floor = [text for text in jobs.values()
             if "poisson-prove==0.7.1" in text and f"poisson-trace=={TRACE_FLOOR_3_14}" in text]
    assert len(floor) == 1, list(jobs)
    (text,) = floor
    assert '"3.14"' in text and "pytest" in text, text


def test_ci_runs_the_suite_on_3_11_at_the_floors() -> None:
    """One lane at `poisson-prove==0.7.1` and `poisson-trace==0.1.0` on 3.11, as its own job or as an entry of the
    suite's matrix: the job that names the two floors runs pytest and names 3.11."""
    jobs = _jobs((WORKFLOWS / "ci.yml").read_text(encoding="utf-8"))
    floor = [text for text in jobs.values() if "poisson-prove==0.7.1" in text and "poisson-trace==0.1.0" in text]
    assert len(floor) == 1, list(jobs)
    (text,) = floor
    assert "3.11" in text and "pytest" in text, text


# ---------------------------------------------------------------------------
# BK17.18  the copy holds outside the pages
# ---------------------------------------------------------------------------

PROCESS = re.compile(r"\bruling\b|\bruled\b|\bTaylor\b|\bSession [AB]\b|\bBK\d+|§|\byes/no\b|\bOWED\b", re.I)
CHANGED = ("pyproject.toml", ".github/release/release_check.py", "scripts/clean_install.py",
           ".github/workflows/ci.yml", "src/poisson_break/confirm.py", "src/poisson_break/cli.py")


@pytest.mark.parametrize("name", CHANGED)
def test_the_files_the_release_changes_carry_no_internal_process_words(name: str) -> None:
    lines = (REPO / name).read_text(encoding="utf-8").splitlines()
    found = [f"{name}:{n}: {line.strip()}" for n, line in enumerate(lines, 1) if PROCESS.search(line)]
    assert found == [], found
