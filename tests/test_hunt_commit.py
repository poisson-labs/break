"""The commit a hunt records when it is made: `hunt.json`'s `commit`, in each state a folder can be in.

Every test makes the hunt through the library, in this process, with the working folder set to the project's as the
command sets it (`tests/hunt_commit_support.py`), and reads `hunt.json` back.

Invariants held here:
- BK19.1   A hunt made in a clean repository holds `commit` equal to `{"sha": HEAD, "clean": true, "why_not": null}`,
           exactly those three keys; `sha` is 40 lower-case hex; `schema` is `poisson_break.hunt/1` and the first key,
           and `HUNT_SCHEMA` is unchanged; `commit` is at the top level and `settings` holds none; the other keys are
           0.3.3's; there is no `later_commits`; the file is strict JSON.
- BK19.2   In a folder that is in no repository: `not a git repository`; the hunt is made and its control runs.
- BK19.3   In a repository with no commit yet, with nothing staged and with a file staged: `no commit yet`.
- BK19.4   With no git on `PATH`, or a `git` that cannot be started: `git not found`; nothing raised or printed.
- BK19.5   A git that does not answer: `git failed` when it sleeps past the limit, when `status` fails after the commit
           was read, and when it prints what is no commit id; the hunt is made each time. The sleeping git is killed
           within three limits and a margin. A git that writes to its error stream and answers gives the real reading,
           and none of its line is in what Break prints or raises.
- BK19.6   `clean`, case by case: tracked changes, staged only (left as staged, or put back), deleted and a mode
           changed make it false; untracked, ignored and touched-but-the-same files leave it true; a submodule's own
           untracked files leave it true and the submodule on another commit makes it false. `sha` is `HEAD` and
           `why_not` null throughout.
- BK19.7   The hunt's own folder does not count: inside the repository and not ignored, it is untracked, and a second
           hunt reads `clean` true.
- BK19.8   A detached `HEAD`: `sha` is the commit checked out, not the branch's tip, and no value names the branch.
- BK19.9   The repository is found from the working folder: a project in a subfolder reads the repository's `HEAD`
           and a change outside the subfolder; a linked worktree reads its own `HEAD`; an output folder outside the
           repository changes nothing; a folder whose name holds a space, a quote and `$(` reads the same.
- BK19.10  With `GIT_DIR`, `GIT_WORK_TREE` and `GIT_INDEX_FILE` naming another repository, the folder's own is read.
- BK19.19  A repository made with SHA-256 objects: `sha` is 64 lower-case hex, equal to `HEAD`.
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import Project
from tests.hunt_commit_support import (
    KEYS_0_3_3,
    KEYS_SINCE,
    LOUD,
    SLEEP_SECONDS,
    Repo,
    Shim,
    commit_of,
    control,
    desk_plain,
    desk_project,
    desk_repo,
    git,
    hunt_file,
    hunt_path,
    init,
    make,
    no_commit,
    no_git_path,
    shut_out,
    strict,
)
from tests.hunt_support import hunt

SHA_1 = re.compile(r"[0-9a-f]{40}")
SHA_256 = re.compile(r"[0-9a-f]{64}")


@pytest.fixture(autouse=True)
def _quiet_git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    shut_out(monkeypatch, tmp_path)


def _committed(repo: Repo) -> dict[str, Any]:
    return {"sha": repo.head(), "clean": True, "why_not": None}


# ---------------------------------------------------------------------------
# BK19.1
# ---------------------------------------------------------------------------


def test_bk19_1_a_hunt_made_in_a_clean_repository_holds_its_head_and_clean(tmp_path: Path) -> None:
    repo, proj = desk_repo(tmp_path)
    made = make(proj)
    text = hunt_path(proj).read_text(encoding="utf-8")
    data = hunt_file(proj)
    assert list(data)[0] == "schema" and data["schema"] == "poisson_break.hunt/1", list(data)
    assert hunt().HUNT_SCHEMA == "poisson_break.hunt/1"
    assert data["commit"] == _committed(repo), data["commit"]
    assert set(data["commit"]) == {"sha", "clean", "why_not"}
    assert SHA_1.fullmatch(data["commit"]["sha"]), data["commit"]
    assert set(data) == KEYS_0_3_3 | {"commit"} | KEYS_SINCE, sorted(data)
    assert "later_commits" not in data
    assert "commit" not in data["settings"]
    assert all(not isinstance(table, dict) or "commit" not in table for table in data["settings"].values())
    assert made.name == "desk-1" and text.endswith("\n")


def test_bk19_1_the_hunt_s_file_is_strict_json_with_the_commit_beside_the_settings(tmp_path: Path) -> None:
    _, proj = desk_repo(tmp_path)
    make(proj)
    data = hunt_file(proj)
    keys = list(data)
    assert keys.index("commit") > 0 and "commit" not in keys[:1]
    assert isinstance(data["commit"], dict) and isinstance(data["settings"], dict)


# ---------------------------------------------------------------------------
# BK19.2
# ---------------------------------------------------------------------------


def test_bk19_2_a_folder_in_no_repository_is_not_a_git_repository_and_the_hunt_runs(tmp_path: Path) -> None:
    proj = desk_plain(tmp_path)
    made = make(proj)
    assert commit_of(proj) == no_commit("not a git repository")
    summary = control(proj, made)
    assert summary is not None
    assert "control" in hunt_file(proj)["stages"]


@pytest.mark.parametrize("sub", [None, "agents/desk"], ids=["at its root", "in a folder of it"])
def test_bk19_2_a_repository_git_does_not_trust_is_git_failed(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sub: str | None) -> None:
    """Git answers nothing about a repository another user owns until it is told that it is safe. It is a repository."""
    _, proj = desk_repo(tmp_path, sub=sub)
    monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
    if git(proj.folder, "rev-parse", "--is-inside-work-tree", check=False).returncode == 0:
        pytest.skip("this git trusts a repository whoever owns it")
    made = make(proj)
    assert commit_of(proj) == no_commit("git failed")
    assert control(proj, made) is not None


def test_bk19_2_an_empty_git_folder_is_no_repository(tmp_path: Path) -> None:
    proj = desk_plain(tmp_path)
    (proj.folder / ".git").mkdir()
    make(proj)
    assert commit_of(proj) == no_commit("not a git repository")


# ---------------------------------------------------------------------------
# BK19.3
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("staged", [False, True], ids=["nothing staged", "a file staged"])
def test_bk19_3_a_repository_with_no_commit_yet(tmp_path: Path, staged: bool) -> None:
    repo, proj = desk_repo(tmp_path, commit=False)
    if staged:
        repo.git("add", "break.toml")
        assert "A  break.toml" in repo.status()
    assert repo.git("rev-parse", "--verify", "--quiet", "HEAD", check=False).returncode != 0
    make(proj)
    assert commit_of(proj) == no_commit("no commit yet")


# ---------------------------------------------------------------------------
# BK19.4
# ---------------------------------------------------------------------------


def test_bk19_4_with_no_git_on_path_it_is_git_not_found(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                         capfd: pytest.CaptureFixture[str]) -> None:
    _, proj = desk_repo(tmp_path)
    monkeypatch.setenv("PATH", no_git_path(tmp_path))
    made = make(proj)
    control(proj, made)
    assert commit_of(proj) == no_commit("git not found")
    printed = capfd.readouterr()
    assert printed.out == "" and printed.err == "", printed


def test_bk19_4_a_git_that_cannot_be_started_is_git_not_found(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                              capfd: pytest.CaptureFixture[str]) -> None:
    _, proj = desk_repo(tmp_path)
    broken = tmp_path / "broken-bin"
    broken.mkdir()
    script = broken / "git"
    script.write_bytes(b"\x7fELF this is no program\n")
    script.chmod(0o755)
    monkeypatch.setenv("PATH", str(broken))
    make(proj)
    assert commit_of(proj) == no_commit("git not found")
    printed = capfd.readouterr()
    assert printed.out == "" and printed.err == "", printed


# ---------------------------------------------------------------------------
# BK19.5
# ---------------------------------------------------------------------------


def _gone(pid: int) -> bool:
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    return False


def test_bk19_5_a_git_that_sleeps_past_the_limit_is_killed_and_is_git_failed(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _, proj = desk_repo(tmp_path)
    limit = 1
    monkeypatch.setattr(hunt(), "_GIT_SECONDS", limit)
    shim = Shim(tmp_path / "shim", "sleep")
    shim.put_first(monkeypatch)
    started = time.monotonic()
    make(proj)
    took = time.monotonic() - started
    assert took < 3 * limit + 4, f"open_hunt took {took:.1f} s with a limit of {limit} s"
    assert took < SLEEP_SECONDS
    assert commit_of(proj) == no_commit("git failed")
    assert shim.calls(), "the sleeping git was never run"
    pid = int(shim.pid.read_text(encoding="utf-8").strip())
    assert _gone(pid), f"the git that slept (process {pid}) is still there"


@pytest.mark.parametrize("mode", ["status_fails", "no_id"])
def test_bk19_5_a_git_that_does_not_answer_as_asked_is_git_failed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                   mode: str) -> None:
    repo, proj = desk_repo(tmp_path)
    shim = Shim(tmp_path / "shim", mode)
    shim.put_first(monkeypatch)
    made = make(proj)
    assert commit_of(proj) == no_commit("git failed")
    assert made.folder.is_dir()
    words = [call.words for call in shim.calls()]
    if mode == "status_fails":
        assert any("status" in one for one in words), words
    else:
        assert any("--verify" in one for one in words), words
    assert repo.head()


def test_bk19_5_a_git_that_talks_on_its_error_stream_gives_the_real_reading_and_none_of_its_line(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]) -> None:
    repo, proj = desk_repo(tmp_path)
    shim = Shim(tmp_path / "shim", "loud")
    shim.put_first(monkeypatch)
    made = make(proj)
    control(proj, made)
    assert commit_of(proj) == _committed(repo)
    assert shim.calls(), "the loud git was never run"
    printed = capfd.readouterr()
    assert LOUD not in printed.out and LOUD not in printed.err, printed
    assert LOUD not in hunt_path(proj).read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# BK19.6
# ---------------------------------------------------------------------------


def _submodule(tmp_path: Path, repo: Repo) -> tuple[Repo, str]:
    """A submodule `lib`, added from a repository on disk with two commits, on its second; its first commit's id."""
    lib = init(tmp_path / "lib-source")
    (lib.root / "lib.txt").write_text("one\n", encoding="utf-8")
    first = lib.commit("one", everything=True)
    (lib.root / "lib.txt").write_text("two\n", encoding="utf-8")
    lib.commit("two")
    repo.git("submodule", "add", "-q", str(lib.root), "lib")
    repo.commit("the submodule")
    return Repo(repo.root / "lib"), first


def _edited(tmp_path: Path, repo: Repo) -> None:
    repo.edit()


def _staged(tmp_path: Path, repo: Repo) -> None:
    repo.edit()
    repo.git("add", "notes.txt")
    assert repo.git("diff", "--quiet", check=False).returncode == 0, "the working tree differs from the index"


def _staged_and_put_back(tmp_path: Path, repo: Repo) -> None:
    repo.edit()
    repo.git("add", "notes.txt")
    repo.edit(text="notes\n")


def _deleted(tmp_path: Path, repo: Repo) -> None:
    (repo.root / "notes.txt").unlink()


def _mode_changed(tmp_path: Path, repo: Repo) -> None:
    path = repo.root / "notes.txt"
    path.chmod(path.stat().st_mode | 0o111)


def _untracked(tmp_path: Path, repo: Repo) -> None:
    (repo.root / "new.txt").write_text("new\n", encoding="utf-8")


def _ignored(tmp_path: Path, repo: Repo) -> None:
    (repo.root / "debug.log").write_text("ignored\n", encoding="utf-8")


def _touched(tmp_path: Path, repo: Repo) -> None:
    path = repo.root / "notes.txt"
    path.write_bytes(path.read_bytes())
    os.utime(path, (time.time() - 3600, time.time() - 3600))


def _submodule_untracked(tmp_path: Path, repo: Repo) -> None:
    lib, _ = _submodule(tmp_path, repo)
    (lib.root / "scratch.txt").write_text("its own\n", encoding="utf-8")
    assert any("lib" in line for line in repo.git("status", "--porcelain").stdout.splitlines()), (
        "the submodule's untracked file is not seen by a plain status, so the case shows nothing")


def _submodule_other_commit(tmp_path: Path, repo: Repo) -> None:
    lib, first = _submodule(tmp_path, repo)
    lib.git("checkout", "-q", first)


CLEAN_CASES = {
    "a tracked file edited": (_edited, False),
    "a change staged, the file as staged": (_staged, False),
    "a change staged and the file put back": (_staged_and_put_back, False),
    "a tracked file deleted": (_deleted, False),
    "a tracked file's mode changed": (_mode_changed, False),
    "an untracked file added": (_untracked, True),
    "an ignored file added": (_ignored, True),
    "a tracked file touched, its bytes the same": (_touched, True),
    "a submodule holding an untracked file": (_submodule_untracked, True),
    "a submodule on another commit": (_submodule_other_commit, False),
}


@pytest.mark.parametrize("case", list(CLEAN_CASES))
def test_bk19_6_clean_case_by_case(tmp_path: Path, case: str) -> None:
    change, clean = CLEAN_CASES[case]
    repo, proj = desk_repo(tmp_path)
    change(tmp_path, repo)
    make(proj)
    assert commit_of(proj) == {"sha": repo.head(), "clean": clean, "why_not": None}, case


# ---------------------------------------------------------------------------
# BK19.7
# ---------------------------------------------------------------------------


def test_bk19_7_the_hunt_s_own_folder_does_not_count(tmp_path: Path) -> None:
    repo, proj = desk_repo(tmp_path)
    first = make(proj, "desk-1")
    control(proj, first)
    assert first.folder.is_relative_to(repo.root)
    assert "?? break-runs/" in repo.status(), repo.status()
    make(proj, "desk-2")
    assert commit_of(proj, "desk-1") == _committed(repo)
    assert commit_of(proj, "desk-2") == _committed(repo)


# ---------------------------------------------------------------------------
# BK19.8
# ---------------------------------------------------------------------------


def test_bk19_8_a_detached_head_is_the_commit_checked_out(tmp_path: Path) -> None:
    repo, proj = desk_repo(tmp_path)
    first = repo.head()
    repo.edit(text="second\n")
    tip = repo.commit("second")
    repo.detach(first)
    assert repo.git("symbolic-ref", "-q", "HEAD", check=False).returncode != 0
    make(proj)
    held = commit_of(proj)
    assert held == {"sha": first, "clean": True, "why_not": None}, held
    assert held["sha"] != tip
    assert not any(value in ("main", "HEAD", "refs/heads/main") for value in held.values())


# ---------------------------------------------------------------------------
# BK19.9
# ---------------------------------------------------------------------------


def test_bk19_9_a_project_in_a_subfolder_reads_the_whole_repository(tmp_path: Path) -> None:
    repo, proj = desk_repo(tmp_path, sub="services/desk")
    make(proj, "desk-1")
    assert commit_of(proj, "desk-1") == _committed(repo)
    repo.edit()
    assert not (proj.folder / "notes.txt").exists()
    make(proj, "desk-2")
    assert commit_of(proj, "desk-2") == {"sha": repo.head(), "clean": False, "why_not": None}


def test_bk19_9_a_linked_worktree_reads_its_own_head(tmp_path: Path) -> None:
    repo, _ = desk_repo(tmp_path)
    other = repo.worktree(tmp_path / "other-tree", "other")
    other.edit(text="on the other branch\n")
    there = other.commit("other")
    assert there != repo.head()
    proj = Project(folder=other.root, home=tmp_path / "repo-outside" / "home",
                   runs_log=tmp_path / "repo-outside" / "runs.jsonl")
    make(proj)
    assert commit_of(proj) == {"sha": there, "clean": True, "why_not": None}


def test_bk19_9_an_output_folder_outside_the_repository_changes_nothing(tmp_path: Path) -> None:
    outside = tmp_path / "kept-elsewhere"
    repo, proj = desk_repo(tmp_path, folder=str(outside))
    made = make(proj)
    assert made.folder.is_relative_to(outside) and not made.folder.is_relative_to(repo.root)
    data = (outside / "desk-1" / "hunt.json").read_text(encoding="utf-8")
    assert git(outside, "rev-parse", "--is-inside-work-tree", check=False).returncode != 0
    assert strict(data)["commit"] == _committed(repo)


def test_bk19_9_a_folder_name_with_a_space_a_quote_and_a_dollar_reads_the_same(tmp_path: Path) -> None:
    repo, proj = desk_repo(tmp_path, sub="desk's $(copy")
    assert " " in proj.folder.name and "'" in proj.folder.name and "$(" in proj.folder.name
    make(proj)
    assert commit_of(proj) == _committed(repo)


# ---------------------------------------------------------------------------
# BK19.10
# ---------------------------------------------------------------------------


def test_bk19_10_git_s_variables_naming_another_repository_are_not_followed(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, proj = desk_repo(tmp_path)
    other = init(tmp_path / "other")
    (other.root / "other.txt").write_text("other\n", encoding="utf-8")
    elsewhere = other.commit("other", everything=True)
    assert elsewhere != repo.head()
    monkeypatch.setenv("GIT_DIR", str(other.root / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other.root))
    monkeypatch.setenv("GIT_INDEX_FILE", str(other.root / ".git" / "index"))
    make(proj)
    assert commit_of(proj) == _committed(repo)


# ---------------------------------------------------------------------------
# BK19.19
# ---------------------------------------------------------------------------


def test_bk19_19_a_sha_256_repository_gives_the_whole_64_character_id(tmp_path: Path) -> None:
    repo = init(tmp_path / "repo", object_format="sha256")
    proj = desk_project(repo.root, tmp_path / "outside")
    head = repo.commit("the desk", everything=True)
    assert SHA_256.fullmatch(head), head
    make(proj)
    held = commit_of(proj)
    assert held == {"sha": head, "clean": True, "why_not": None}, held
    assert SHA_256.fullmatch(held["sha"])
