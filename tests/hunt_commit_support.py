"""What the tests of a hunt's `commit` share: git repositories built in the test, a folder in no repository, a `PATH`
with no git, a git that writes down how it was called, and a hunt as Break 0.3.3 left it.

Every folder here is made under the test's own temporary folder, at test time; nothing is recorded and nothing reaches
the network. Git is the machine's own: a test that needs it and finds none fails, it does not skip.

- **A repository** (`desk_repo`): `git init` in a temporary folder, holding the desk project the commands' tests use
  (`break.toml`, `cases.jsonl`, the scripted desk of `tests/commands_targets.py`) with a tracked `notes.txt` and a
  `.gitignore` that ignores `*.log`, all in one commit. It is built with the machine's settings shut out
  (`shut_out`): no global or system git config, the author and committer given in the environment, no signing, and
  `GIT_CEILING_DIRECTORIES` at the temporary folder's parent, so a repository above the temporary folder is never
  found. `Repo` commits again, detaches, edits, stages or deletes a tracked file, adds an untracked one and a linked
  worktree, and `head()` asks git itself.
- **A plain folder** (`desk_plain`): the same project in a temporary folder that is in no repository.
- **No git** (`no_git_path`): a `PATH` that is one empty folder. A command's child is started with
  `sys.executable`, so it still starts.
- **The git shim** (`Shim`): a folder put first on `PATH` holding an executable `git`, a shell script that writes, for
  each call, its words, the six variables Break takes out of git's environment and the two it sets as the script sees
  them, and whether its input is a terminal; and then, by its mode, runs the real git (`real`), sleeps past the limit
  having written its process id (`sleep`), answers the commit and exits 3 on `status` (`status_fails`), prints a line
  that is no commit id for the commit (`no_id`), or writes a loud line to its error stream and runs the real git
  (`loud`).
- **A hunt from 0.3.3** (`as_0_3_3`): a hunt made in the test with its `commit` taken out of `hunt.json`, the file's
  keys checked to be the seven 0.3.3 writes and `reached`.

The hunts themselves are made through the library in the project's folder (`make`, `reopen`, `run_some`), with the
working folder set to the project's as the command sets it, or by the command in a child (`tests/commands_support.py`).
"""

from __future__ import annotations

import contextlib
import json
import os
import shlex
import shutil
import stat
import subprocess
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import WEAK_TO_ERROR, Project, cases, on, opened, prepared, settings_text

#: The machine's git, found before any test changes `PATH`.
GIT = shutil.which("git")

#: The variables Break takes out of git's environment, and the two it sets, with their values.
REMOVED = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_NAMESPACE")
SET = {"GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"}

#: Every run of git starts with these words and the folder; then one of the three forms, in this order.
PREFIX = ("--no-optional-locks", "-c", "core.fsmonitor=false", "-C")
FORMS = (
    ("rev-parse", "--is-inside-work-tree"),
    ("rev-parse", "--verify", "--quiet", "HEAD^{commit}"),
    ("status", "--porcelain=v1", "--untracked-files=no", "--ignore-submodules=untracked"),
)

#: `why_not`'s closed list, in order, and the keys of `commit` and of a `later_commits` entry.
WHY_NOT = ("not a git repository", "no commit yet", "git not found", "git failed")
COMMIT_KEYS = {"sha", "clean", "why_not"}
LATER_KEYS = {"at", "sha", "clean", "why_not"}

#: The keys a hunt made by 0.3.3 on the rollout way in holds: the seven it always writes and `reached`.
KEYS_0_3_3 = {"schema", "name", "created", "settings", "cases", "stages", "arms", "reached"}
#: The keys added since `commit`: what the folder holds, and the mix a row's share is read from.
KEYS_SINCE = {"kind", "distribution"}

#: The condition a run is made under when a test needs one run and nothing more.
ERROR = on("error")

LOUD = "LOUD-GIT-LINE: fatal: only git says this"


def no_commit(word: str) -> dict[str, Any]:
    return {"sha": None, "clean": None, "why_not": word}


def real_git() -> str:
    assert GIT is not None, "these tests need git on PATH, and there is none"
    return GIT


# ---------------------------------------------------------------------------
# git with the machine's settings shut out
# ---------------------------------------------------------------------------


def quiet_env(tmp: Path) -> dict[str, str]:
    """No global or system config, a fixed author and committer, and no repository found above `tmp`."""
    return {
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Desk Tester",
        "GIT_AUTHOR_EMAIL": "desk@example.com",
        "GIT_COMMITTER_NAME": "Desk Tester",
        "GIT_COMMITTER_EMAIL": "desk@example.com",
        "GIT_CEILING_DIRECTORIES": str(tmp.resolve().parent),
    }


def shut_out(monkeypatch: pytest.MonkeyPatch, tmp: Path) -> None:
    """The test's process, and every child it starts, under `quiet_env`, with none of the six variables Break takes
    out set from outside (a suite run from inside a git hook has `GIT_DIR` set)."""
    for name, value in quiet_env(tmp).items():
        monkeypatch.setenv(name, value)
    for name in REMOVED:
        monkeypatch.delenv(name, raising=False)


def git(folder: Path, *words: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    """The real git, run by the test in `folder`, never with the six variables, whatever `PATH` is."""
    env = {key: value for key, value in os.environ.items() if key not in REMOVED}
    env["GIT_TERMINAL_PROMPT"] = "0"
    done = subprocess.run([real_git(), "-c", "commit.gpgsign=false", "-c", "protocol.file.allow=always", "-C",
                           str(folder), *words], capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL,
                          timeout=60, check=False)
    if check:
        assert done.returncode == 0, (words, done.stdout, done.stderr)
    return done


@dataclass
class Repo:
    root: Path

    def git(self, *words: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return git(self.root, *words, check=check)

    def head(self) -> str:
        return self.git("rev-parse", "HEAD").stdout.strip()

    def commit(self, message: str = "change", *, everything: bool = False) -> str:
        """Commit what is tracked as it now is (`add -u`), or with `everything` every file that is not ignored
        (`add -A`): a hunt's folder is never committed unless a test says so."""
        self.git("add", "-A" if everything else "-u")
        self.git("commit", "-q", "-m", message)
        return self.head()

    def edit(self, name: str = "notes.txt", text: str = "edited\n") -> None:
        (self.root / name).write_text(text, encoding="utf-8")

    def detach(self, sha: str) -> None:
        self.git("checkout", "-q", "--detach", sha)

    def status(self) -> list[str]:
        """The test's own `git status --porcelain`, untracked files listed."""
        return self.git("status", "--porcelain").stdout.splitlines()

    def worktree(self, path: Path, branch: str) -> Repo:
        self.git("worktree", "add", "-q", "-b", branch, str(path))
        return Repo(path)


def init(folder: Path, *, object_format: str | None = None) -> Repo:
    folder.mkdir(parents=True, exist_ok=True)
    words = ["init", "-q", "-b", "main"] + ([f"--object-format={object_format}"] if object_format else [])
    git(folder, *words)
    return Repo(folder)


# ---------------------------------------------------------------------------
# the project, in a repository and in none
# ---------------------------------------------------------------------------


def desk_project(where: Path, outside: Path, case_list: Sequence[Mapping[str, Any]] | None = None,
                 **settings: Any) -> Project:
    """The desk project in the folder `where`: `break.toml` and `cases.jsonl` as the commands' tests write them,
    the cases `WEAK_TO_ERROR` unless others are given. Its home and the targets' run log are in `outside`, which is
    no part of any repository a test builds."""
    where.mkdir(parents=True, exist_ok=True)
    outside.mkdir(parents=True, exist_ok=True)
    (outside / "home").mkdir(exist_ok=True)
    proj = Project(folder=where, home=outside / "home", runs_log=outside / "runs.jsonl")
    proj.write(settings_text(**settings), WEAK_TO_ERROR if case_list is None else case_list)
    return proj


def desk_repo(tmp: Path, *, sub: str | None = None, name: str = "repo", commit: bool = True,
              case_list: Sequence[Mapping[str, Any]] | None = None, **settings: Any) -> tuple[Repo, Project]:
    """A repository at `tmp/<name>` holding the desk project, at its root or in the subfolder `sub`, with a tracked
    `notes.txt` and a `.gitignore` of `*.log` beside it, in one commit unless `commit` is false."""
    repo = init(tmp / name)
    (repo.root / "notes.txt").write_text("notes\n", encoding="utf-8")
    (repo.root / ".gitignore").write_text("*.log\n", encoding="utf-8")
    proj = desk_project(repo.root if sub is None else repo.root / sub, tmp / f"{name}-outside", case_list,
                        **settings)
    if commit:
        repo.commit("the desk", everything=True)
    return repo, proj


def desk_plain(tmp: Path, **settings: Any) -> Project:
    """The same project in a folder that is in no repository."""
    proj = desk_project(tmp / "plain", tmp / "plain-outside", **settings)
    found = git(proj.folder, "rev-parse", "--is-inside-work-tree", check=False)
    assert found.returncode != 0, f"the plain folder is inside a repository: {found.stdout}"
    return proj


def no_git_path(tmp: Path) -> str:
    """A `PATH` of one empty folder."""
    empty = tmp / "no-git-bin"
    empty.mkdir(exist_ok=True)
    return str(empty)


# ---------------------------------------------------------------------------
# the git shim
# ---------------------------------------------------------------------------

_SHIM = r"""#!/bin/sh
log={log}
{{
  printf 'CALL\n'
  for word in "$@"; do printf 'ARG %s\n' "$word"; done
  for name in {names}; do
    eval "given=\${{$name+x}}"
    eval "value=\${{$name-}}"
    if [ -n "$given" ]; then printf 'ENV %s=%s\n' "$name" "$value"; fi
  done
  if [ -t 0 ]; then printf 'TTY yes\n'; else printf 'TTY no\n'; fi
  printf 'END\n'
}} >> "$log"
mode=$(cat {mode})
case "$mode" in
  sleep)
    echo $$ > {pid}
    exec sleep {sleep}
    ;;
  status_fails)
    for word in "$@"; do
      if [ "$word" = status ]; then exit 3; fi
    done
    ;;
  no_id)
    for word in "$@"; do
      if [ "$word" = --verify ]; then echo 'this-is-no-commit-id'; exit 0; fi
    done
    ;;
  loud)
    echo {loud} >&2
    ;;
esac
exec {git} "$@"
"""

#: How long the sleeping git sleeps: well past a lowered limit, and short enough that a build with no limit fails
#: the test in seconds rather than hanging it.
SLEEP_SECONDS = 15


@dataclass(frozen=True)
class Call:
    words: tuple[str, ...]
    env: Mapping[str, str]
    tty: bool


class Shim:
    """An executable `git` in its own folder, first on `PATH` once `put_first` is called."""

    def __init__(self, folder: Path, mode: str = "real") -> None:
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.log = folder / "calls.log"
        self.pid = folder / "pid"
        self._mode = folder / "mode"
        script = _SHIM.format(log=shlex.quote(str(self.log)), names=" ".join((*REMOVED, *SET)),
                              mode=shlex.quote(str(self._mode)), pid=shlex.quote(str(self.pid)),
                              sleep=SLEEP_SECONDS, loud=shlex.quote(LOUD), git=shlex.quote(real_git()))
        path = folder / "git"
        path.write_text(script, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        self.mode(mode)
        self.log.write_text("", encoding="utf-8")

    def mode(self, mode: str) -> None:
        assert mode in ("real", "sleep", "status_fails", "no_id", "loud"), mode
        self._mode.write_text(mode + "\n", encoding="utf-8")

    def put_first(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("PATH", str(self.folder) + os.pathsep + os.environ.get("PATH", ""))
        assert shutil.which("git") == str(self.folder / "git"), shutil.which("git")

    def clear(self) -> None:
        self.log.write_text("", encoding="utf-8")

    def calls(self) -> list[Call]:
        found: list[Call] = []
        words: list[str] = []
        env: dict[str, str] = {}
        tty = False
        for line in self.log.read_text(encoding="utf-8").splitlines():
            if line == "CALL":
                words, env, tty = [], {}, False
            elif line.startswith("ARG "):
                words.append(line[4:])
            elif line.startswith("ENV "):
                name, _, value = line[4:].partition("=")
                env[name] = value
            elif line.startswith("TTY "):
                tty = line == "TTY yes"
            elif line == "END":
                found.append(Call(tuple(words), env, tty))
        return found


@contextlib.contextmanager
def terminal_on_stdin() -> Iterator[None]:
    """The test process's standard input is a terminal for the block, so a child that inherits it sees one."""
    master, slave = os.openpty()
    saved = os.dup(0)
    os.dup2(slave, 0)
    try:
        assert os.isatty(0)
        yield
    finally:
        os.dup2(saved, 0)
        os.close(saved)
        os.close(slave)
        os.close(master)


# ---------------------------------------------------------------------------
# hunts, made and run through the library in the project's folder
# ---------------------------------------------------------------------------


def make(proj: Project, name: str = "desk-1") -> Any:
    """A new hunt of the project's, made as `hunt` makes it, from the project's folder."""
    from poisson_break.hunt import load_target, open_hunt
    from poisson_break.settings import load, read_cases

    with contextlib.chdir(proj.folder):
        settings = load(proj.settings)
        return open_hunt(settings, target=load_target(settings), cases=read_cases(Path(settings.target.cases)),
                         name=name)


def reopen(proj: Project, name: str = "desk-1") -> Any:
    """The hunt opened again, from the project's folder, with nothing run."""
    from poisson_break.hunt import load_target, open_hunt
    from poisson_break.settings import load, read_cases

    with contextlib.chdir(proj.folder):
        settings = load(proj.settings)
        return open_hunt(settings, target=load_target(settings), cases=read_cases(Path(settings.target.cases)),
                         name=name, existing=True)


def control(proj: Project, made: Any) -> Any:
    from poisson_break.hunt import control as run_control

    with contextlib.chdir(proj.folder):
        return run_control(made)


def run_some(proj: Project, made: Any, arm: str) -> list[Any]:
    """One run of a new arm: the error on the first case, once."""
    from poisson_break.hunt import run_arm

    with contextlib.chdir(proj.folder):
        return run_arm(made, arm, [made.cases[0]["id"]], ERROR, repeats=1)


#: A desk failing a tenth of its control runs and six tenths of its runs under the error, on twelve cases, and the
#: settings that confirm it as a finding: the commands' recheck tests' own.
CONFIRMED_CASES = cases(12, rate=0.1, weak=0.6, weak_to=["error"])
CONFIRMED_SETTINGS: dict[str, Any] = {"confirm": {"repeats": 4}, "search": {"control_repeats": 3, "runs": 400}}


def with_a_finding(proj: Project, name: str = "desk-1") -> Any:
    """The hunt made, its control run, the error written as its one candidate and confirmed as finding 1, through the
    library from the project's folder, as `hunt` and `confirm` leave it."""
    from poisson_break.confirm import confirm

    prepared(proj, (ERROR,), name=name)
    with contextlib.chdir(proj.folder):
        done = confirm(opened(proj, name))
    assert [found.number for found in done.findings] == [1], done
    return done


def hunt_path(proj: Project, name: str = "desk-1") -> Path:
    return proj.hunt(name) / "hunt.json"


def strict(text: str) -> Any:
    def refuse(word: str) -> Any:
        raise ValueError(f"{word} is not strict JSON")

    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        keys = [key for key, _ in items]
        assert len(keys) == len(set(keys)), f"a key twice: {keys}"
        return dict(items)

    return json.loads(text, parse_constant=refuse, object_pairs_hook=pairs)


def hunt_file(proj: Project, name: str = "desk-1") -> dict[str, Any]:
    data: dict[str, Any] = strict(hunt_path(proj, name).read_text(encoding="utf-8"))
    return data


def commit_of(proj: Project, name: str = "desk-1") -> Any:
    data = hunt_file(proj, name)
    assert "commit" in data, f"hunt.json has no commit: {sorted(data)}"
    return data["commit"]


def write_hunt_file(proj: Project, data: Mapping[str, Any], name: str = "desk-1") -> None:
    """`hunt.json` written as Break writes it."""
    hunt_path(proj, name).write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                                     encoding="utf-8")


def as_0_3_3(proj: Project, name: str = "desk-1") -> dict[str, Any]:
    """The hunt's file as 0.3.3 writes it: `commit` and what came after it taken out, and the keys left checked to be 0.3.3's."""
    data = hunt_file(proj, name)
    assert "commit" in data, f"the hunt was made with no commit to take out: {sorted(data)}"
    for key in ("commit", *KEYS_SINCE):
        del data[key]
    for line in data["arms"].values():
        del line["probability_kind"]
    assert set(data) == KEYS_0_3_3, sorted(data)
    write_hunt_file(proj, data, name)
    return data


def keys_anywhere(value: Any) -> set[str]:
    """Every key of every mapping inside `value`."""
    found: set[str] = set()
    if isinstance(value, Mapping):
        for key, item in value.items():
            found.add(str(key))
            found |= keys_anywhere(item)
    elif isinstance(value, list | tuple):
        for item in value:
            found |= keys_anywhere(item)
    return found


def every_file(folder: Path) -> dict[str, bytes]:
    return {str(path.relative_to(folder)): path.read_bytes() for path in sorted(folder.rglob("*")) if path.is_file()}


def same_folder(word: str, folder: Path) -> bool:
    try:
        return Path(word).resolve() == folder.resolve()
    except OSError:
        return False


def words_in(text: str, words: Sequence[str]) -> list[str]:
    return [word for word in words if word in text]


__all__ = [
    "COMMIT_KEYS", "CONFIRMED_CASES", "CONFIRMED_SETTINGS", "ERROR", "FORMS", "GIT", "KEYS_0_3_3", "KEYS_SINCE", "LATER_KEYS",
    "LOUD", "PREFIX", "REMOVED", "SET", "SLEEP_SECONDS", "WHY_NOT", "Call", "Repo", "Shim", "as_0_3_3", "commit_of",
    "control", "desk_plain", "desk_project", "desk_repo", "every_file", "git", "hunt_file", "hunt_path", "init",
    "keys_anywhere", "make", "no_commit", "no_git_path", "quiet_env", "real_git", "reopen", "run_some", "same_folder",
    "shut_out", "strict", "terminal_on_stdin", "with_a_finding", "words_in", "write_hunt_file",
]
