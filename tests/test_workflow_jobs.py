"""CI's jobs and the release's: what each installs, and what waits for what.

- The jobs that hold every requirement at its lowest version name each one pyproject.toml declares, the runtime's and
  the dev extra's, at exactly the version declared there for the Python the job runs on, in CI and in the release:
  `floors` on Python 3.11, and `floors-3-14` on 3.14, where Break requires a later Trace and its tests a later
  mypy. A floor that moves in one
  place and not the other, or a requirement added with no job to test its floor, fails here.
- Which jobs of the release run, in each of the three ways it is started: a tag's push, by hand to publish, and by
  hand with `install_check_only`. Each job's `needs` and `if` are read from the file and worked out as GitHub does. A
  job whose `if` calls no status function runs only when every job it needs, and every job those need, succeeded, so
  one that was skipped further up skips it too.
- Nothing is uploaded to TestPyPI until every job that checks the tree or the built files has passed, the install check
  of the built wheel among them, and nothing to PyPI until a run on the tag's push passed.
- Each job that runs the suite prints why a test was skipped, and the slowest tests.
- The lowest-version jobs run the commands' tests in two parts, and every test file is in exactly one part.
- macOS runs the suite, in both parts, and the clean install: on Python 3.13 for a pull request, and on 3.11 and 3.13
  for a push to main and for a release.
- CI can be started by hand.
- The source distribution is installed, and used, in CI and in the release.
"""

from __future__ import annotations

import fnmatch
import re
import tomllib
from collections.abc import Mapping

import pytest
from packaging.requirements import Requirement

from tests.conftest import REPO
from tests.test_release_compat_text import WORKFLOWS, _jobs

CI = (WORKFLOWS / "ci.yml").read_text(encoding="utf-8")
RELEASE = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# the lowest versions
# ---------------------------------------------------------------------------


def _declared(python: str) -> dict[str, str]:
    """Every requirement of the runtime and of the dev extra that applies on `python`, with its lowest version."""
    project = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    found: dict[str, str] = {}
    for text in project["dependencies"] + project["optional-dependencies"]["dev"]:
        requirement = Requirement(text)
        if requirement.marker is not None and not requirement.marker.evaluate({"python_version": python}):
            continue
        (floor,) = requirement.specifier
        assert floor.operator == ">=", text
        assert requirement.name not in found, text
        found[requirement.name] = floor.version
    return found


@pytest.mark.parametrize("job, python", [("floors", "3.11"), ("floors-3-14", "3.14")])
@pytest.mark.parametrize("text", [CI, RELEASE], ids=["ci.yml", "release.yml"])
def test_the_floors_job_holds_every_requirement_at_the_version_pyproject_declares(text: str, job: str,
                                                                                 python: str) -> None:
    held_job = _jobs(text)[job]
    held = re.findall(r'"([A-Za-z0-9_.-]+)==([^"]+)"', held_job)
    assert len(held) == len(dict(held)), held
    assert dict(held) == _declared(python)
    assert f'python-version: "{python}"' in held_job and "-m pytest" in held_job


def test_the_floors_differ_on_3_14_only_in_trace_and_mypy() -> None:
    """Break requires a later Trace on 3.14 than on 3.11 to 3.13, and its tests a later mypy, and every other floor
    is the same."""
    before, after = _declared("3.11"), _declared("3.14")
    assert {n for n in before if before[n] != after[n]} == {"poisson-trace", "mypy"}, (before, after)


# ---------------------------------------------------------------------------
# what runs, and what waits
# ---------------------------------------------------------------------------

PUSH = {"event": "push", "only": False}
PUBLISH = {"event": "workflow_dispatch", "only": False}
ONLY = {"event": "workflow_dispatch", "only": True}


def _needs(job: str) -> list[str]:
    found = re.search(r"^    needs: (.+)$", job, re.M)
    return re.findall(r"[A-Za-z0-9_-]+", found[1]) if found else []


def _condition(job: str) -> str:
    """The job's own `if`, on one line. The steps' conditions are indented further."""
    found = re.search(r"^    if: (>-\n(?:      .*\n)+|.+\n)", job, re.M)
    return " ".join(found[1].removeprefix(">-").split()) if found else ""


def _holds(condition: str, way: Mapping[str, object], results: Mapping[str, str], above: set[str]) -> bool:
    """The condition as GitHub works it out, for the few words these files use; any other word fails to compile."""
    if not condition:
        condition = "success()"
    elif not re.search(r"\b(?:success|failure|cancelled|always)\(\)", condition):
        condition = f"success() && ({condition})"
    words = (condition.replace("github.event_name", "event").replace("inputs.install_check_only", "only")
             .replace("&&", " and ").replace("||", " or "))
    words = re.sub(r"needs\.([A-Za-z0-9_-]+)\.result", r"result['\1']", words)
    words = re.sub(r"!(?!=)", " not ", words)
    known = {"success": lambda: all(results[name] == "success" for name in above), "cancelled": lambda: False,
             "result": results, **way}
    return bool(eval(" ".join(words.split()), {"__builtins__": {}}, known))


def _run(jobs: Mapping[str, str], way: Mapping[str, object], *, failing: str | None = None) -> dict[str, str]:
    """Each job's result when the workflow is started this way, with one job failing if it runs."""
    results: dict[str, str] = {}
    above: dict[str, set[str]] = {}
    while len(results) < len(jobs):
        ready = [n for n in jobs if n not in results and all(need in results for need in _needs(jobs[n]))]
        assert ready, f"these jobs wait for each other: {sorted(set(jobs) - set(results))}"
        for name in ready:
            above[name] = {up for need in _needs(jobs[name]) for up in (need, *above[need])}
            ran = _holds(_condition(jobs[name]), way, results, above[name])
            results[name] = "skipped" if not ran else "failure" if name == failing else "success"
    return results


def _ran(results: Mapping[str, str]) -> set[str]:
    return {name for name, result in results.items() if result != "skipped"}


ON_THE_TAG = {"check", "build", "tests", "floors", "floors-3-14", "macos-tests", "clean-install", "macos-clean-install",
              "sdist-install", "wheel-check"}
TO_PUBLISH = {"check", "pypi-ready", "pypi", "pypi-check", "install-check"}


@pytest.mark.parametrize("way, want", [
    pytest.param(PUSH, ON_THE_TAG | {"testpypi", "testpypi-check"}, id="a tag's push"),
    pytest.param(PUBLISH, TO_PUBLISH, id="by hand, to publish"),
    pytest.param(ONLY, {"install-check"}, id="by hand, the install check only"),
])
def test_each_way_the_release_is_started_runs_its_jobs_and_no_others(way: dict[str, object], want: set[str]) -> None:
    assert _ran(_run(_jobs(RELEASE), way)) == want


@pytest.mark.parametrize("failing", sorted(ON_THE_TAG))
def test_nothing_reaches_testpypi_when_any_job_before_it_fails(failing: str) -> None:
    results = _run(_jobs(RELEASE), PUSH, failing=failing)
    assert results[failing] == "failure"
    assert results["testpypi"] == results["testpypi-check"] == "skipped", results


@pytest.mark.parametrize("failing", ["check", "pypi-ready"])
def test_nothing_reaches_pypi_when_a_check_before_it_fails(failing: str) -> None:
    results = _run(_jobs(RELEASE), PUBLISH, failing=failing)
    assert results["pypi"] == results["pypi-check"] == results["install-check"] == "skipped", results


def test_the_wheel_checked_before_the_upload_is_the_one_built() -> None:
    job = _jobs(RELEASE)["wheel-check"]
    assert "actions/download-artifact@" in job and "name: dist" in job
    assert "scripts/install_check.py --wheel" in job
    assert re.search(r'python: \["3\.11", "3\.12", "3\.13", "3\.14"\]', job)


@pytest.mark.parametrize("name", ["testpypi", "pypi"])
def test_an_upload_that_stopped_half_way_can_be_run_again(name: str) -> None:
    assert re.search(r"^          skip-existing: true$", _jobs(RELEASE)[name], re.M)


@pytest.mark.parametrize("text", [CI, RELEASE], ids=["ci.yml", "release.yml"])
@pytest.mark.parametrize("name", ["tests", "floors", "macos-tests"])
def test_each_test_job_prints_why_a_test_was_skipped_and_the_slowest_ones(text: str, name: str) -> None:
    job = _jobs(text)[name]
    runs = [line for line in job.splitlines() if "-m pytest" in line]
    assert len(runs) == (3 if name == "floors" else 2) and all(" $show " in line for line in runs), runs
    assert re.search(r'^ +show="-rs --durations=25\b', job, re.M), job


@pytest.mark.parametrize("text", [CI, RELEASE], ids=["ci.yml", "release.yml"])
@pytest.mark.parametrize("name", ["floors", "floors-3-14"])
def test_every_test_file_is_in_one_part_of_the_lowest_version_jobs(text: str, name: str) -> None:
    job = _jobs(text)[name]
    assert 'part: ["library", "commands-a-q", "commands-r-z"]' in job
    (first, second, library) = re.findall(r"-m pytest -q \$show (.+)", job.replace("\\\n", " "))
    parts = [set(files.split()) for files in (first, second)]
    left_out = set(re.findall(r"--ignore(?:-glob)?='?([^' \n]+)", library))
    for path in sorted(REPO.glob("tests/**/test_*.py")):
        here = path.relative_to(REPO).as_posix()
        held = [any(fnmatch.fnmatchcase(here, word) for word in part) for part in parts]
        held.append(not any(fnmatch.fnmatchcase(here, word) for word in left_out))
        assert held.count(True) == 1, (here, held)
    assert all(any(fnmatch.fnmatchcase(path.name, word.removeprefix("tests/")) for path in (REPO / "tests").iterdir())
               for part in parts for word in part), parts


@pytest.mark.parametrize("name", ["macos-tests", "macos-clean-install"])
def test_macos_runs_the_suite_and_the_clean_install_on_the_lowest_and_highest_python(name: str) -> None:
    ci, release = _jobs(CI)[name], _jobs(RELEASE)[name]
    by_event = """fromJSON(github.event_name == 'pull_request' && '["3.13"]' || '["3.11", "3.13"]')"""
    assert f"python: ${{{{ {by_event} }}}}\n" in ci, ci
    assert 'python: ["3.11", "3.13"]\n' in release, release
    for job in (ci, release):
        assert re.search(r"^    runs-on: macos-\d+$", job, re.M), "a pinned image, not a label GitHub moves"
        if name == "macos-tests":
            assert 'part: ["library", "commands"]' in job
        else:
            assert "scripts/clean_install.py --wheel" in job


# ---------------------------------------------------------------------------
# CI by hand, and the source distribution
# ---------------------------------------------------------------------------


def test_ci_can_be_started_by_hand() -> None:
    triggers = CI.split("\non:\n", 1)[1].split("\nconcurrency:", 1)[0]
    assert re.search(r"^  workflow_dispatch:\s*$", triggers, re.M), triggers


@pytest.mark.parametrize("text", [CI, RELEASE], ids=["ci.yml", "release.yml"])
def test_the_source_distribution_is_installed_and_runs_the_first_screen(text: str) -> None:
    job = _jobs(text)["sdist-install"]
    install = next(line for line in job.splitlines() if "-m pip install" in line and "dist/*.tar.gz" in line)
    after = job[job.index(install):]
    for command in ("--version", "init --example desk", "hunt --yes", "confirm --yes"):
        assert f"poisson-break {command}\n" in after, command
