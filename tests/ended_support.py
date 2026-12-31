"""What the tests of a hunt's `commands.json` share: the file read as another tool reads it and held to its shape, a
project whose commands are ended at a write of the test's choosing, and hunts to start from.

**The reader** (`ask`) is the program another tool runs on a hunt's folder, whole, and it knows nothing but the folder:
it says `ended`, `cut`, `rows gone` or `not recorded`. `said` reads the file itself and holds it to its shape every time.
`answer` is both.

**A desk** (`Desk`) is a project folder of `tests/commands_support.py`. `run` runs a command in it to its end, and hands
back what it printed with every write it made; with `do`, something is done to it at one of them (`tests/ended_child.py`).
`cut` ends it there. A test finds a write by what it is of, in the list an untouched run of the same command made, so none
counts writes by hand: the same command on the same folder makes the same ones.

**Where a test starts** (`start`) is a folder made once in a session by the commands themselves, and copied: `new`,
`hunted`, `confirmed`, `rechecked` and the others of `MAKING`. `COMMAND` is each command with the folder it runs on, and
`untouched` is that command run whole there, whose writes the others are ended at.

**Where a cut is made.** `CUTS` are the places that tell one mistake from another: before a command makes its first run;
right after the first run is stored; between two of its arms; before the last thing it writes; and before that is said.
Each is a write, so nothing waits for a time.
"""

from __future__ import annotations

import datetime
import json
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from poisson_prove.store import Store

from tests.commands_support import Project, cases, child_env, files_under, project
from tests.conftest import REPO
from tests.look_support import Ran
from tests.rate_support import project as rate_project

FILE = "commands.json"
SCHEMA = "poisson_break.commands/1"
KEYS = {"began", "ended", "how", "rows"}
#: How a command ended, and no other word.
WORDS = ("done", "stopped", "failed")
#: The stages of each command: the first word of a run's name after its hunt's.
STAGES = {"hunt": {"control", "search", "shrink"}, "confirm": {"confirm", "reference"}, "recheck": {"recheck"},
          "rate": {"rate"}}
HUNT, RATE = "desk-1", "desk-rate-1"

#: Weak to one fault on every run and to nothing else: one candidate, one finding.
WEAK = cases(3, weak_to=["error"])
#: Fails now and then by itself as well: one candidate is confirmed, and one is too small to tell and can be asked again.
MIXED = cases(3, weak_to=["error"], rate=0.4)
MIXED_SETTINGS: dict[str, Any] = {"search": {"seed": 2, "cases_per_condition": 3, "control_repeats": 1}}


# ---------------------------------------------------------------------------
# the file, read by another tool and by itself
# ---------------------------------------------------------------------------


def ask(folder: Path) -> tuple[str, Any]:
    """What another tool makes of a hunt's folder, from what the reference promises and nothing else: `ended`, `cut`,
    `rows gone` or `not recorded`, and what it rests on."""
    folder = Path(folder)
    store = Store(folder / "store")
    held = {run: store.count(run) for run in store.runs()}
    try:
        data = json.loads((folder / "commands.json").read_text(encoding="utf-8"))
        said = data["commands"] if data["schema"] == "poisson_break.commands/1" else {}
    except (FileNotFoundError, ValueError, KeyError, TypeError):
        return "not recorded", held
    if not said:
        return "not recorded", held
    cut = [name for name, one in said.items() if one["ended"] is None]
    if cut:
        return "cut", cut
    rows: dict[str, int] = {}
    for one in said.values():
        for run, count in one["rows"].items():
            rows[run] = max(count, rows.get(run, 0))
    gone = {run: (count, held.get(run, 0)) for run, count in rows.items() if held.get(run, 0) < count}
    if gone:
        return "rows gone", gone
    if held != rows:  # stored by an older Break, or by a program that calls the library itself
        return "not recorded", sorted(run for run in held if held[run] != rows.get(run))
    return "ended", {name: one["how"] for name, one in said.items()}


def _time(text: object) -> datetime.datetime:
    assert isinstance(text, str), text
    read = datetime.datetime.fromisoformat(text)
    assert read.utcoffset() == datetime.timedelta(0), f"not a time in UTC: {text}"
    return read


def said(folder: Path) -> dict[str, dict[str, Any]]:
    """The entries of a hunt's file, each held to its shape: its four keys, its times in UTC, how it ended said of a
    command that has ended and of no other, and the rows of its own stages alone."""
    path = folder / FILE
    assert path.exists(), f"{folder.name} holds no {FILE}: {sorted(one.name for one in folder.iterdir())}"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert set(data) == {"schema", "commands"} and data["schema"] == SCHEMA, data
    for name, one in data["commands"].items():
        assert name in STAGES, data
        assert set(one) == KEYS, data
        assert (one["ended"] is None) == (one["how"] is None), data
        assert one["how"] is None or one["how"] in WORDS, data
        assert one["ended"] is None or _time(one["began"]) <= _time(one["ended"]), data
        _time(one["began"])
        for run, count in one["rows"].items():
            assert run.startswith(f"{folder.name}-"), data
            assert run.removeprefix(f"{folder.name}-").split("-")[0] in STAGES[name], data
            assert type(count) is int and count >= 0, data
    return dict(data["commands"])


def held(folder: Path) -> dict[str, int]:
    """Every run of a hunt's store with the number of its rows, as Prove counts them."""
    store = Store(folder / "store")
    return {run: int(store.count(run)) for run in store.runs()}


def answer(folder: Path) -> tuple[str, Any]:
    """The reader's answer on a folder whose file, where there is one, is held to its shape."""
    if (folder / FILE).exists():
        said(folder)
    return ask(folder)


# ---------------------------------------------------------------------------
# a command's writes
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Writes:
    """The writes a command made, in order: each its event and the paths it is of, from the folder of hunts."""

    made: tuple[tuple[str, ...], ...] = ()

    def __len__(self) -> int:
        return len(self.made)

    def of(self, name: str) -> list[int]:
        """The writes of the file or folder of this name, of a file beside it that its name begins (`<name>.<more>`),
        and of whatever is moved onto it."""
        moved = {paths[0] for _, *paths in self.made if Path(paths[-1]).name == name}
        return [n for n, (_, *paths) in enumerate(self.made)
                if any(path in moved or part == name or part.startswith(f"{name}.")
                       for path in paths for part in Path(path).parts)]

    @property
    def rest(self) -> list[int]:
        """Everything but `commands.json`."""
        own = set(self.of(FILE))
        return [n for n in range(len(self)) if n not in own]

    @property
    def rows(self) -> list[int]:
        """The writes that put a run's row in the store."""
        return [n for n, (_, *paths) in enumerate(self.made) if Path(paths[-1]).match("episodes/part-*")]

    @property
    def arms(self) -> list[int]:
        """The first write of each Prove run the command stored rows in, in the order it began them."""
        runs = dict.fromkeys(Path(self.made[n][-1]).parts[2] for n in self.rows)
        return [self.of(run)[0] for run in runs]

    @property
    def end(self) -> int:
        """The first write by which the command says that it ended: the first of `commands.json` after all else."""
        after = [n for n in self.of(FILE) if n > self.rest[-1]]
        assert after, f"nothing was said of the command after its last write, {self.made[self.rest[-1]]}"
        return after[0]


FIRST_RUN, ONE_STORED, BETWEEN = "before its first run", "its first run stored", "between two arms"
LAST_WRITE, UNSAID, HALF_SAID = "before its last write", "all written and not said", "as it is said"
CUTS = (FIRST_RUN, ONE_STORED, BETWEEN, LAST_WRITE, UNSAID, HALF_SAID)


def at(writes: Writes, cut: str) -> int:
    """The number of the write at one of `CUTS`."""
    if cut == FIRST_RUN:
        return writes.arms[0]
    if cut == ONE_STORED:
        return writes.rows[0] + 1
    if cut == BETWEEN:  # a rate has one arm: half of its runs are stored
        return writes.arms[1] if len(writes.arms) > 1 else writes.rows[len(writes.rows) // 2]
    if cut == LAST_WRITE:
        return writes.rest[-1]
    if cut == UNSAID:
        return writes.end
    assert cut == HALF_SAID, cut
    return max(writes.end, len(writes) - 1)


# ---------------------------------------------------------------------------
# the command, run to its end or ended
# ---------------------------------------------------------------------------


class Commands:
    """The process that makes the commands' processes (`tests/ended_child.py`), one for a test session."""

    def __init__(self) -> None:
        self.process: subprocess.Popen[str] | None = None

    def ask(self, asked: Mapping[str, Any]) -> int:
        if self.process is None:
            env = child_env(Project(folder=REPO, home=REPO, runs_log=REPO))
            self.process = subprocess.Popen([sys.executable, "-W", "ignore::DeprecationWarning", "-m", "tests.ended_child"],
                                            cwd=REPO, env=env, text=True,
                                            stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        assert self.process.stdin is not None and self.process.stdout is not None
        self.process.stdin.write(json.dumps(asked) + "\n")
        self.process.stdin.flush()
        return int(self.process.stdout.readline())

    def close(self) -> None:
        if self.process is not None and self.process.stdin is not None:
            self.process.stdin.close()
            self.process.wait(timeout=60)
            self.process = None


COMMANDS = Commands()


@dataclass(frozen=True)
class Did(Ran):
    """A command that is over: what a `Ran` holds, and its writes. `exit` is below zero where a signal ended it."""

    writes: Writes = Writes()


@dataclass
class Running:
    """A command in its process, and the folder its streams and its writes are kept in."""

    pid: int
    folder: Path

    def _text(self, name: str) -> str:
        path = self.folder / name
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def wait(self) -> Did:
        code = COMMANDS.ask({"wait": self.pid})
        made = tuple(tuple(json.loads(line)) for line in self._text("writes").splitlines())
        return Did(code, self._text("out"), self._text("err"), writes=Writes(made))

    def until_held(self) -> None:
        """Wait for the write it is held at: that write is what is waited for, and the limit is for a test gone wrong."""
        deadline = time.monotonic() + 200
        while not (self.folder / "mark").exists():
            assert time.monotonic() < deadline and "error: " not in self._text("err"), \
                f"it was never held:\n{self._text('out')}\n{self._text('err')}"
            time.sleep(0.01)

    def let_go(self) -> Did:
        (self.folder / "go").touch()
        return self.wait()


OPENED = """\
from poisson_break import confirm, hunt
from poisson_break.settings import load, read_cases

s = load("break.toml")
c = read_cases(s.target.cases)
t = hunt.load_target(s)
"""


@dataclass
class Desk:
    """A project folder, and the commands run in it. `name` is the hunt, or the rate, that is asked about."""

    project: Project
    name: str = HUNT
    started: int = 0

    @property
    def folder(self) -> Path:
        return self.project.hunt(self.name)

    @property
    def file(self) -> bytes | None:
        path = self.folder / FILE
        return path.read_bytes() if path.exists() else None

    @property
    def runs(self) -> int:
        """How many runs the agent has made."""
        return len(self.project.runs())

    def start(self, *words: str, do: Sequence[Mapping[str, Any]] = (), program: str | None = None,
              **env: str) -> Running:
        self.started += 1
        own = self.project.folder.parent / f"command-{self.started}"
        own.mkdir()
        done = [{**one, "mark": str(own / "mark"), "go": str(own / "go")} for one in do]
        return Running(COMMANDS.ask({
            "folder": str(self.project.folder), "env": child_env(self.project, **env), "words": words, "do": done,
            "program": program, "out": str(own / "out"), "err": str(own / "err"), "log": str(own / "writes")}), own)

    def did(self, *words: str, **more: Any) -> Did:
        """The command run to whatever end it comes to."""
        return self.start(*words, **more).wait()

    def run(self, *words: str, exit: int = 0, **more: Any) -> Did:
        """The command run to its end, which must have this exit code."""
        ran = self.did(*words, **more)
        assert ran.exit == exit, (words, str(ran))
        return ran

    def cut(self, *words: str, by: str = "kill", at: int | None = None, stored: int | None = None, **more: Any) -> Did:
        """The command ended by the system at this write, or at the first one after this many of its runs are stored."""
        ran = self.did(*words, do=[{"what": by, "at": at} if stored is None else {"what": by, "stored": stored}], **more)
        assert ran.exit == 0 if by == "leave" else ran.exit < 0, (words, str(ran))
        assert len(ran.writes) == (len(ran.writes) if at is None else at + 1), (words, at, str(ran))
        # the last write noted is the one it was ended at, which was not made
        assert stored is None or sum(n < len(ran.writes) - 1 for n in ran.writes.rows) == stored, (words, str(ran))
        return ran

    def python(self, text: str, *, exit: int = 0, **more: Any) -> Did:
        """A program with the settings `s`, the cases `c` and the agent `t`, that goes on with `text`."""
        ran = self.did(program=OPENED + text, **more)
        assert ran.exit == exit, str(ran)
        return ran

    def settings(self, old: str, new: str) -> None:
        """One place of `break.toml` changed."""
        text = self.project.settings.read_text(encoding="utf-8")
        assert text.count(old) == 1, (old, text)
        self.project.settings.write_text(text.replace(old, new), encoding="utf-8")

    def copy(self, into: Path) -> Desk:
        """The folder as it stands, as one of its own."""
        made = self.project
        shutil.copytree(made.folder.parent, into, ignore=shutil.ignore_patterns("command-*"))
        return Desk(Project(folder=into / "project", home=into / "home", runs_log=into / "runs.jsonl",
                            env=dict(made.env)), self.name)

    def files(self) -> dict[str, bytes]:
        return files_under(self.project.hunts)


def desk(folder: Path, case_list: Sequence[Mapping[str, Any]] = WEAK, **settings: Any) -> Desk:
    """A project no command has run in: small numbers, and two faults to try unless told otherwise."""
    return Desk(project(folder, case_list, **{"vary": {"tools": ["error", "timeout"]}, **settings}))


def after(made: Desk, *commands: str) -> Desk:
    """The project once each of these commands has run to its end."""
    for words in commands:
        made.run(*words.split(), "--yes")
    return made


# ---------------------------------------------------------------------------
# where a test starts
# ---------------------------------------------------------------------------

#: Each start, made in the folder it is given.
MAKING: dict[str, Callable[[Path], Desk]] = {
    "new": desk,
    # a search that shrinks what it finds, so that a hunt has its three arms
    "shrinks": lambda folder: desk(folder, vary={}, search={"strategy": "random"}, confirm={"candidates": 2}),
    "hunted": lambda folder: after(desk(folder), "hunt"),
    "confirmed": lambda folder: after(desk(folder), "hunt", "confirm"),
    "rechecked": lambda folder: after(desk(folder), "hunt", "confirm", "recheck"),
    "mixed, hunted": lambda folder: after(desk(folder, MIXED, **MIXED_SETTINGS), "hunt"),
    "mixed": lambda folder: after(desk(folder, MIXED, **MIXED_SETTINGS), "hunt", "confirm"),
    "rate": lambda folder: Desk(rate_project(folder), RATE),
    "rated": lambda folder: after(Desk(rate_project(folder), RATE), "rate"),
}


@dataclass(frozen=True)
class Command:
    """A command of the five: the start it runs on, its words, the words that go on with it where it was cut, and the
    entry it has in the file."""

    start: str
    words: str
    again: str
    entry: str


OLD = "tests.commands_targets:old_desk"
COMMAND = {
    "hunt": Command("shrinks", "hunt --yes", f"hunt --hunt {HUNT} --yes", "hunt"),
    "confirm": Command("hunted", "confirm --yes", "confirm --yes", "confirm"),
    "recheck": Command("confirmed", "recheck --yes", "recheck --yes", "recheck"),
    "recheck --old": Command("confirmed", f"recheck --old {OLD} --yes", f"recheck --old {OLD} --yes", "recheck"),
    "rate": Command("rate", "rate --yes", "rate --yes", "rate"),
}


class Starts:
    """The starts and the untouched commands of a test session, each made the first time it is asked for."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.made: dict[str, Desk] = {}
        self.whole: dict[str, tuple[Desk, Did]] = {}

    def __call__(self, name: str, into: Path) -> Desk:
        if name not in self.made:
            self.made[name] = MAKING[name](self.root / f"start-{len(self.made)}")
        return self.made[name].copy(into)

    def untouched(self, command: str, start: str | None = None) -> tuple[Desk, Did]:
        """The folder a command left when it ran whole, not to be written to, and what it did. `command` is one of
        `COMMAND`, or any other words with the start they run on."""
        key = f"{command} on {start}"
        if key not in self.whole:
            known = COMMAND[command] if start is None else Command(start, command, "", "")
            made = self(known.start, self.root / f"whole-{len(self.whole)}")
            self.whole[key] = made, made.did(*known.words.split())
        return self.whole[key]

    def writes(self, command: str, start: str | None = None) -> Writes:
        return self.untouched(command, start)[1].writes


@pytest.fixture(scope="session")
def start(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Starts]:
    yield Starts(tmp_path_factory.mktemp("starts"))
    COMMANDS.close()
