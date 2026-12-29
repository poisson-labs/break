"""Break's command in a process of its own, with one thing done to it at one of its writes.

`python -m tests.ended_child` reads Break and what it is built on once, and then makes a process for each command it is
asked for by a fork of itself, so a test that ends a command at each of many writes does not pay for the imports each
time. The process a command runs in is its own: it is ended by a signal of the system's, as a user's is.

**A write.** Each time a command's process is about to open a file for writing in the folder of hunts beside it, or to
move, link, remove or make something there, that is a write, numbered from 0. Python says so in an audit event just
before the system is asked, so what is done at a write is done before it has changed anything. Every write is noted in a
file as it comes, so what a process did is known though it was killed.

**What is asked** is one JSON line on stdin. `start` holds `folder`, `env`, `words`, `out` and `err` (the files its two
streams go to), `log` (the file its writes are noted in), `program` (Python source to run in place of the command, for a
program that calls the library, or null) and `do`, a list of what is done at which write; the answer is the process's id.
`wait` holds such an id; the answer is how that process ended, as `subprocess` writes it, or 98 where it was still there
after five minutes, and was killed.

The readers of the store start threads as they are imported. They are idle at every fork, and Arrow makes its own anew in
the process that comes of one, so Python's warning of a fork beside threads is turned off where this is started.

Each entry of `do` has `at`, the number of a write; or `stored`, for the first write after that many runs are stored; or
`rows_from`, the number of a write, for that one and every later one that puts a run in the store, since a store that is
refused may try another way. And it has `what`:

- `kill`, `hang up`, `terminate`, `interrupt`: the process sends itself that signal (Ctrl-C is the last);
- `leave`: it is over at once, with exit code 0, as an agent that calls `os._exit` ends it;
- `full`: the disk has no room, from this write on;
- `refuse`: the disk has no room for this one write;
- `fault`: Break itself goes wrong there, with an error nothing expects;
- `hold`: it makes the file `mark`, and waits until the file `go` is there.
"""

from __future__ import annotations

import contextlib
import errno
import importlib
import json
import os
import signal
import sys
import time
import traceback
from typing import Any

#: What the commands import as they go, and nothing of the agent's.
READ_ONCE = ("pandas", "plistlib", "pyarrow.dataset", "pyarrow.pandas_compat", "pyarrow.parquet", "scipy.stats",
             "poisson_prove.executor", "poisson_prove.store", "poisson_break.cli", "poisson_break.checks",
             "poisson_break.confirm", "poisson_break.distribution", "poisson_break.fixed", "poisson_break.hunt",
             "poisson_break.search")
WRITING = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
#: The events that change a folder, each with how many of its arguments are paths.
CHANGES = {"os.rename": 2, "os.remove": 1, "os.mkdir": 1, "os.rmdir": 1, "os.link": 2, "os.symlink": 2,
           "os.truncate": 1, "shutil.rmtree": 1}
SIGNALS = {"kill": signal.SIGKILL, "hang up": signal.SIGHUP, "terminate": signal.SIGTERM, "interrupt": signal.SIGINT}


def _named(event: str, args: tuple[Any, ...]) -> tuple[Any, ...]:
    """The paths a write is of, or nothing for an event that writes nothing."""
    if event == "open":
        path, _, flags = args
        return (path,) if isinstance(flags, int) and flags & WRITING else ()
    return args[:CHANGES[event]]


def _wait(mark: str, go: str) -> None:
    with open(mark, "w", encoding="utf-8"):
        pass
    deadline = time.monotonic() + 240
    while not os.path.exists(go):
        if time.monotonic() > deadline:
            os._exit(97)  # the test that holds it is gone
        time.sleep(0.01)


def _act(one: dict[str, Any]) -> None:
    what = one["what"]
    if what in SIGNALS:
        os.kill(os.getpid(), SIGNALS[what])
        while what != "interrupt":
            time.sleep(1)  # the signal is on its way, and nothing is written before it comes
    elif what == "leave":
        os._exit(0)
    elif what in ("full", "refuse"):
        raise OSError(errno.ENOSPC, "No space left on device")
    elif what == "fault":
        raise RuntimeError("a fault inside Break")
    elif what == "hold":
        _wait(one["mark"], one["go"])


def watch(asked: dict[str, Any], folder: str) -> None:
    """Note every write under `folder`, and do at each what was asked."""
    log = os.open(asked["log"], os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    inside = os.path.realpath(folder) + os.sep
    count, stored, busy = 0, 0, False

    def hook(event: str, args: tuple[Any, ...]) -> None:
        nonlocal count, stored, busy
        if busy or (event != "open" and event not in CHANGES):
            return
        busy = True  # what follows opens files of its own
        try:
            paths = [os.path.realpath(os.fsdecode(path)) for path in _named(event, args)
                     if isinstance(path, str | bytes | os.PathLike)]
            named = [path[len(inside):] for path in paths if path.startswith(inside)]
            if not named:
                return
            number, count = count, count + 1
            os.write(log, (json.dumps([event, *named]) + "\n").encode())
            row = os.path.basename(named[-1]).startswith("part-")
            due = [one for one in asked["do"] if number == one.get("at") or stored == one.get("stored")
                   or (row and number >= one.get("rows_from", number + 1))
                   or (one["what"] == "full" and number > one.get("at", number))]
            asked["do"] = [one for one in asked["do"] if one["what"] == "full" or "rows_from" in one or one not in due]
            stored += row
            for one in due:
                _act(one)
        finally:
            busy = False

    sys.addaudithook(hook)


def _command(asked: dict[str, Any]) -> int:
    """The command, or the program, in the process that is its own from here on."""
    signal.signal(signal.SIGINT, signal.default_int_handler)  # a job in a shell's background ignores it
    os.chdir(asked["folder"])
    os.environ.clear()
    os.environ.update(asked["env"])
    nothing = os.open(os.devnull, os.O_RDONLY)
    streams = [os.open(asked[name], os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644) for name in ("out", "err")]
    for place, opened in enumerate((nothing, *streams)):
        os.dup2(opened, place)
    sys.stdin, sys.stdout, sys.stderr = (
        open(place, mode, encoding="utf-8", closefd=False) for place, mode in enumerate(("r", "w", "w")))
    watch(asked, "break-runs")
    if asked["program"] is not None:
        sys.path.insert(0, "")
        exec(compile(asked["program"], "program.py", "exec"), {"__name__": "__main__"})
        return 0
    from poisson_break.cli import main

    return main(asked["words"], prog="poisson-break")


def _run(asked: dict[str, Any]) -> None:
    code = 1
    try:
        code = _command(asked)
    except SystemExit as left:
        code = left.code if isinstance(left.code, int) else int(left.code is not None)
    except KeyboardInterrupt:
        code = 130
    except BaseException:
        traceback.print_exc()
    finally:
        for stream in (sys.stdout, sys.stderr):
            with contextlib.suppress(Exception):
                stream.flush()
        os._exit(code)


def _ended(process: int) -> int:
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        found, status = os.waitpid(process, os.WNOHANG)
        if found:
            return os.waitstatus_to_exitcode(status)
        time.sleep(0.002)
    os.kill(process, signal.SIGKILL)
    os.waitpid(process, 0)
    return 98


def serve() -> None:
    for name in READ_ONCE:
        importlib.import_module(name)
    asking = os.fdopen(os.dup(0), "r", encoding="utf-8")
    answering = os.fdopen(os.dup(1), "w", encoding="utf-8")
    for line in asking:
        asked = json.loads(line)
        if "wait" in asked:
            answer = _ended(asked["wait"])
        else:
            answer = os.fork()
            if answer == 0:
                _run(asked)
        answering.write(f"{answer}\n")
        answering.flush()


if __name__ == "__main__":
    serve()
