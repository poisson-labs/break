"""The install check a release runs: Break installed beside the packages it is used with, by pip
and by uv, on each Python, and then used.

    python scripts/install_check.py --wheel dist/poisson_break-X.Y.Z-py3-none-any.whl --work WORK
    python scripts/install_check.py --version X.Y.Z --work WORK
    python scripts/install_check.py --version X.Y.Z --wait-only [--index-url URL]

The first form is for before the upload: the wheel is installed from its file and everything
else comes from PyPI. The second is for after it: Break comes from PyPI too, as
`poisson-break==X.Y.Z`, so the files checked are the files users get. Both run the same lanes.
WORK is a folder outside the checkout; every lane makes a fresh environment under it. The check
needs the network and real interpreters. The release workflow (`.github/workflows/release.yml`)
runs it on GitHub's runners, one job for each Python: the first form on the tag's wheel before it
goes to TestPyPI, the second once the version is on PyPI.

**Waiting for the index.** Right after an upload, PyPI's JSON can list a version a little
before the index pip installs from does, and uv's view of the index can trail pip's. So the
second form first asks pip's index (`pip index versions`) until it lists the version, every 15
seconds for at most `--wait` seconds (600 by default; 0 does not wait), and fails if it never
does. When a uv lane is to run, it then asks uv the same way, on the same timeout, until uv
resolves `poisson-break==X.Y.Z` with the index read afresh (`uv pip compile --refresh` of that
one requirement), and fails if it never does. `--wait-only` waits for pip's index and nothing
else, on the index `--index-url` names (PyPI's by default), for a step that installs by itself
with pip.

**The lanes.** Each is one fresh environment and one install line.

  * `beside`: on Python 3.11, 3.12, 3.13 and 3.14, with pip and with uv (eight lanes), Break
    beside the newest Prove and Trace this release was tested with (PROVE and TRACE, below) and the
    packages an agent's own code commonly brings (BESIDE, below). The install succeeds; `pip
    check` (`uv pip check` for uv) reports nothing; the installed Break, Prove and Trace are the
    versions named; `poisson-break --version` prints one line whose first two words are
    `poisson-break` and the version; and in an empty folder `init --example desk`, `hunt --yes`
    and `confirm --yes` end with findings written, with no key in the environment, so the
    installed Trace is taken end to end.
  * `oldest`: the same line with Prove and Trace both at the lowest versions Break admits on
    that Python, with pip, held to the same checks: on Python 3.11 (OLDEST_PROVE and
    OLDEST_TRACE, below), and on 3.14, where Break requires a later Trace (OLDEST_TRACE_3_14).
  * `alone`: on Python 3.14, with pip and with uv (two lanes), Break alone, so the requirement
    and not the install line brings Trace. The install brings this release and not an older
    one, with Prove, and Trace at or above OLDEST_TRACE_3_14; `--version`'s first two words
    hold; and `init --example desk`, `hunt --yes` and `confirm --yes` end with findings written.
    After the upload of a final release the install line is plain `poisson-break`, as a user
    types it, so an installer that went back to an older release would be caught; for a
    pre-release it is `poisson-break==X.Y.Z`.

`--lane`, `--python` and `--installer` narrow what runs, each given as many times as needed; with
none, every lane runs, one after another. An interpreter is `pythonX.Y` on PATH, or the one `uv
python find X.Y` names, or the path given as `--interpreter X.Y=PATH`.

Prints one `ok  ` or `FAIL` line per check under each lane's heading, writes WORK/results.json,
and exits 0 only when every check of every lane held. A lane whose interpreter or installer is
not on this machine fails; it is not skipped.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
NAME = "poisson-break"
# The newest Prove and Trace this release was tested with.
PROVE, TRACE = "0.7.3", "0.5.2"
# The lowest Prove and Trace it admits, as pyproject.toml declares them: Trace's on Python 3.11 to
# 3.13, and on 3.14 and later.
OLDEST_PROVE, OLDEST_TRACE, OLDEST_TRACE_3_14 = "0.7.1", "0.1.0", "0.5.1"
# What an agent's own code commonly brings into the same environment.
BESIDE = ("mcp>=2.3,<3", "openai>=3.60", "httpx>=0.29", "requests>=2.34", "opentelemetry-api",
          "opentelemetry-sdk>=1.45")
PYTHONS = ("3.11", "3.12", "3.13", "3.14")
# The Python of the `alone` lanes, and of the second `oldest` lane: the first where Break requires
# a later Trace.
LATER = "3.14"
INSTALLERS = ("pip", "uv")
LANES = ("beside", "oldest", "alone")
FINAL = re.compile(r"\d+(?:\.\d+)*")
INSTALLED = ("import importlib.metadata as m, json\n"
             "def v(n):\n"
             "    try:\n        return m.version(n)\n"
             "    except m.PackageNotFoundError:\n        return None\n"
             "print(json.dumps({n: v(n) for n in ('poisson-break', 'poisson-prove', "
             "'poisson-trace')}))\n")


def fresh_env(home: Path) -> dict[str, str]:
    """The environment a lane's commands run in: a HOME of its own, and nothing that names a
    key, a token, a secret or a password."""
    (home / "tmp").mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items()
           if not any(w in k.upper() for w in ("KEY", "TOKEN", "SECRET", "PASSWORD"))
           and k not in ("PYTHONPATH", "VIRTUAL_ENV", "PYTHONHOME", "PYTHONSTARTUP")}
    env.update(HOME=str(home), TMPDIR=str(home / "tmp"), LANG="C.UTF-8", LC_ALL="C.UTF-8",
               PYTHONIOENCODING="utf-8")
    return env


def run(argv: list[str], *, cwd: Path | None = None, env: dict[str, str] | None = None,
        timeout: int = 1800) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as wrong:
        return subprocess.CompletedProcess(argv, 127, "", f"{type(wrong).__name__}: {wrong}")


def said(done: subprocess.CompletedProcess[str]) -> str:
    """What a command that went wrong printed, for the line that reports it."""
    return "" if done.returncode == 0 else f"\n{done.stdout}\n{done.stderr}".rstrip()


def interpreter(python: str, given: dict[str, str]) -> str | None:
    """The interpreter for Python `python` (`3.12`): the one given, `pythonX.Y` on PATH, or the
    one uv names; `None` when there is none, or when the one found is another Python."""
    found = given.get(python) or shutil.which(f"python{python}")
    if found is None and shutil.which("uv"):
        asked = run(["uv", "python", "find", python], timeout=120)
        found = asked.stdout.strip() if asked.returncode == 0 else None
    if not found:
        return None
    is_it = run([found, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"], timeout=60)
    return found if is_it.stdout.strip() == python else None


def index_lists(version: str, *, python: str = sys.executable,
                index_url: str | None = None) -> bool:
    """Whether pip's index lists `version` of Break now, as `pip index versions` reads it, with
    no cache, pre-releases included."""
    words = [python, "-m", "pip", "index", "versions", "--no-cache-dir", "--pre", NAME]
    if index_url:
        words += ["--index-url", index_url]
    done = run(words, timeout=120)
    for line in done.stdout.splitlines():
        if line.startswith("Available versions:"):
            return version in [one.strip() for one in line.split(":", 1)[1].split(",")]
    if done.returncode != 0 and "No matching distribution" not in done.stderr:
        print(f"  note pip index versions exited {done.returncode}{said(done)}", flush=True)
    return False


def uv_resolves(version: str, *, uv: str = "uv", python_version: str = "3.11",
                index_url: str | None = None) -> bool:
    """Whether uv resolves `poisson-break==version` now, with the index read afresh: `uv pip
    compile --refresh --no-deps` of that one requirement, for `python_version`, prints it back
    pinned. Nothing is installed and no environment is needed."""
    with tempfile.TemporaryDirectory(prefix="uv-resolves-") as folder:
        asked = Path(folder) / "requirements.in"
        asked.write_text(f"{NAME}=={version}\n", encoding="utf-8")
        words = [uv, "pip", "compile", str(asked), "--refresh", "--no-deps", "--no-header",
                 "--no-annotate", "--quiet", "--python-version", python_version]
        if index_url:
            words += ["--index-url", index_url]
        done = run(words, timeout=120)
    if done.returncode == 0:
        return f"{NAME}=={version}" in [line.strip() for line in done.stdout.splitlines()]
    if "no version of" not in done.stderr:
        print(f"  note uv pip compile exited {done.returncode}{said(done)}", flush=True)
    return False


def _wait(waiting: str, ok: str, failed: str, ask: Callable[[], bool], *, seconds: float,
          every: float, sleep: Callable[[float], None], clock: Callable[[], float]) -> bool:
    """Ask until `ask` says yes, every `every` seconds for at most `seconds`; whether it did.
    It is always asked once, however short the wait."""
    print(f"waiting    for {waiting}, at most {seconds:g} s", flush=True)
    start = clock()
    while True:
        if ask():
            print(f"  ok   {ok} after {clock() - start:.0f} s", flush=True)
            return True
        if clock() - start + every > seconds:
            print(f"  FAIL {failed} within {seconds:g} s", flush=True)
            return False
        sleep(every)


def wait_for_index(version: str, *, seconds: float, index_url: str | None = None,
                   every: float = 15.0, asked: Callable[[], bool] | None = None,
                   sleep: Callable[[float], None] = time.sleep,
                   clock: Callable[[], float] = time.monotonic) -> bool:
    """Ask pip's index until it lists `version`, every `every` seconds for at most `seconds`;
    whether it did. It is always asked once, however short the wait."""
    ask = asked or (lambda: index_lists(version, index_url=index_url))
    where = index_url or "PyPI"
    return _wait(f"pip's index ({where}) to list {NAME} {version}",
                 f"pip's index lists {NAME} {version}",
                 f"pip's index did not list {NAME} {version}", ask, seconds=seconds,
                 every=every, sleep=sleep, clock=clock)


def wait_for_uv(version: str, *, seconds: float, python_version: str = "3.11",
                every: float = 15.0, asked: Callable[[], bool] | None = None,
                sleep: Callable[[float], None] = time.sleep,
                clock: Callable[[], float] = time.monotonic) -> bool:
    """Ask uv until it resolves `poisson-break==version` from PyPI, read afresh each time,
    every `every` seconds for at most `seconds`; whether it did. It is always asked once,
    however short the wait."""
    ask = asked or (lambda: uv_resolves(version, python_version=python_version))
    return _wait(f"uv to resolve {NAME}=={version} (PyPI)", f"uv resolves {NAME}=={version}",
                 f"uv did not resolve {NAME}=={version}", ask, seconds=seconds, every=every,
                 sleep=sleep, clock=clock)


class Lane:
    """One fresh environment, by one installer on one Python, and the checks held of it."""

    def __init__(self, kind: str, python: str, installer: str, work: Path,
                 results: list[dict[str, object]]) -> None:
        self.kind, self.python, self.installer = kind, python, installer
        self.name = f"{kind}, Python {python}, {installer}"
        self.folder = work / f"{kind}-{python}-{installer}"
        self.results = results
        self.py = self.folder / "venv" / "bin" / "python"
        self.env: dict[str, str] = {}

    def check(self, ok: bool, what: str) -> bool:
        print(f"  {'ok  ' if ok else 'FAIL'} {what}", flush=True)
        self.results.append({"lane": self.name, "check": what.split("\n")[0], "ok": bool(ok)})
        return bool(ok)

    def make(self, given: dict[str, str]) -> bool:
        """A fresh environment on the lane's Python, made the way the lane's installer makes
        one."""
        print(self.name, flush=True)
        shutil.rmtree(self.folder, ignore_errors=True)
        self.folder.mkdir(parents=True)
        self.env = fresh_env(self.folder / "home")
        found = interpreter(self.python, given)
        if not self.check(found is not None, f"a Python {self.python} interpreter is on this "
                                             f"machine ({found or 'none found'})"):
            return False
        assert found is not None
        if self.installer == "uv" and not self.check(shutil.which("uv") is not None,
                                                     "uv is on this machine"):
            return False
        venv = str(self.folder / "venv")
        made = run(["uv", "venv", "--python", found, venv] if self.installer == "uv"
                   else [found, "-m", "venv", venv], env=self.env, timeout=600)
        return self.check(made.returncode == 0, "a fresh environment is made" + said(made))

    def install(self, requirements: list[str]) -> bool:
        line = (["uv", "pip", "install", "--python", str(self.py)] if self.installer == "uv"
                else [str(self.py), "-m", "pip", "install", "--quiet"])
        done = run([*line, *requirements], env=self.env)
        shown = " ".join(Path(r).name if r.endswith(".whl") else r for r in requirements)
        if not self.check(done.returncode == 0, f"{self.installer} installs {shown}" + said(done)):
            return False
        checked = run(["uv", "pip", "check", "--python", str(self.py)] if self.installer == "uv"
                      else [str(self.py), "-m", "pip", "check"], env=self.env, timeout=600)
        name = "uv pip check" if self.installer == "uv" else "pip check"
        return self.check(checked.returncode == 0, f"{name} reports nothing" + said(checked))

    def installed(self) -> dict[str, str | None]:
        done = run([str(self.py), "-c", INSTALLED], env=self.env, timeout=120)
        try:
            return dict(json.loads(done.stdout))
        except ValueError:
            return {}

    def command(self, *words: str, cwd: Path) -> subprocess.CompletedProcess[str]:
        """`poisson-break WORDS`, as the environment's own script, piped."""
        return run([str(self.py.parent / NAME), *words], cwd=cwd, env=self.env)

    def version_line(self, version: str) -> None:
        done = self.command("--version", cwd=self.folder)
        lines = done.stdout.splitlines()
        self.check(done.returncode == 0 and len(lines) == 1
                   and lines[0].split()[:2] == [NAME, version],
                   f"--version prints one line that starts '{NAME} {version}' "
                   f"({done.stdout.strip() or done.stderr.strip()})")

    def hunted(self) -> Path | None:
        """The desk example written and hunted in an empty folder; the folder, or `None` when
        either did not end well."""
        folder = Path(tempfile.mkdtemp(prefix="desk-", dir=self.folder))
        for words in (("init", "--example", "desk"), ("hunt", "--yes")):
            done = self.command(*words, cwd=folder)
            if not self.check(done.returncode == 0, f"{NAME} {' '.join(words)} exits 0"
                              + said(done)):
                return None
        return folder

    def findings(self, folder: Path) -> list[Path]:
        return sorted(folder.glob("break-runs/*/findings/*.toml"))


def beside(lane: Lane, given: dict[str, str], break_as: str, version: str, prove: str,
           trace: str) -> None:
    if not lane.make(given):
        return
    if not lane.install([break_as, f"poisson-prove=={prove}", f"poisson-trace=={trace}",
                         *BESIDE]):
        return
    want = {"poisson-break": version, "poisson-prove": prove, "poisson-trace": trace}
    got = lane.installed()
    lane.check(got == want, f"Break {version}, Prove {prove} and Trace {trace} are installed "
                            f"({got})")
    lane.version_line(version)
    folder = lane.hunted()
    if folder is None:
        return
    done = lane.command("confirm", "--yes", cwd=folder)
    written = lane.findings(folder)
    lane.check(done.returncode == 0 and bool(written),
               f"{NAME} confirm --yes exits 0 with findings written ({len(written)})"
               + said(done))


def final_key(version: str | None) -> tuple[int, ...]:
    """A version's numbers, to order two final releases; nothing for no version."""
    return tuple(int(part) for part in re.findall(r"\d+", version or "")[:3])


def alone(lane: Lane, given: dict[str, str], break_as: str, version: str) -> None:
    if not lane.make(given):
        return
    if not lane.install([break_as]):
        return
    got = lane.installed()
    lane.check(got.get("poisson-break") == version and got.get("poisson-prove") is not None
               and got.get("poisson-trace") is not None
               and final_key(got.get("poisson-trace")) >= final_key(OLDEST_TRACE_3_14),
               f"Break {version} is installed with Prove, and with Trace {OLDEST_TRACE_3_14} or "
               f"later ({got})")
    lane.version_line(version)
    folder = lane.hunted()
    if folder is None:
        return
    done = lane.command("confirm", "--yes", cwd=folder)
    written = lane.findings(folder)
    lane.check(done.returncode == 0 and bool(written),
               f"{NAME} confirm --yes exits 0 with findings written ({len(written)})"
               + said(done))


def uv_lanes(lanes: set[str], pythons: set[str], installers: list[str]) -> bool:
    """Whether any lane asked for installs with uv: `beside` on any Python, or `alone` on 3.14.
    `oldest` runs with pip alone."""
    return "uv" in installers and (("beside" in lanes and bool(pythons & set(PYTHONS)))
                                   or ("alone" in lanes and LATER in pythons))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    which = ap.add_mutually_exclusive_group(required=True)
    which.add_argument("--wheel", help="the built wheel, for before the upload")
    which.add_argument("--version", help="the released version on PyPI, for after the upload")
    ap.add_argument("--work", help="a folder outside the checkout to work in")
    ap.add_argument("--wait", type=float, default=600.0, metavar="SECONDS",
                    help="with --version, how long to wait for pip's index to list it, and then "
                         "for uv to resolve it when a uv lane runs; 0 does not wait (default 600)")
    ap.add_argument("--wait-only", action="store_true",
                    help="with --version, wait for pip's index to list it and do nothing else")
    ap.add_argument("--index-url", help="with --wait-only, the index to ask (default PyPI's)")
    ap.add_argument("--lane", action="append", choices=LANES, help="run only these lanes")
    ap.add_argument("--python", action="append", choices=PYTHONS,
                    help="run only the lanes on these Pythons")
    ap.add_argument("--installer", action="append", choices=INSTALLERS,
                    help="run only the lanes of these installers")
    ap.add_argument("--interpreter", action="append", default=[], metavar="X.Y=PATH",
                    help="the interpreter to use for Python X.Y")
    args = ap.parse_args()

    if args.wait_only or args.index_url:
        if not (args.version and args.wait_only):
            ap.error("--wait-only needs --version, and --index-url needs --wait-only")
        return 0 if wait_for_index(args.version, seconds=args.wait,
                                   index_url=args.index_url) else 1
    if not args.work:
        ap.error("--work is needed to run the lanes")
    work = Path(args.work).resolve()
    if REPO in work.parents or work == REPO:
        print(f"FAIL the work folder must be outside the checkout: {work}")
        return 1
    work.mkdir(parents=True, exist_ok=True)
    given = dict(pair.split("=", 1) for pair in args.interpreter if "=" in pair)

    if args.wheel:
        wheel = Path(args.wheel).resolve()
        named = re.fullmatch(r"poisson_break-(.+)-py3-none-any\.whl", wheel.name)
        if not wheel.is_file() or not named:
            print(f"FAIL not a wheel of {NAME}: {wheel}")
            return 1
        version, break_as, plain = named.group(1), str(wheel), str(wheel)
    else:
        version = args.version
        break_as = f"{NAME}=={version}"
        plain = NAME if FINAL.fullmatch(version) else break_as
    print(f"checking   {Path(break_as).name if args.wheel else break_as}", flush=True)
    lanes, pythons, installers = (set(args.lane or LANES),
                                  set(args.python or PYTHONS),
                                  [i for i in INSTALLERS if i in (args.installer or INSTALLERS)])
    if args.version and args.wait > 0:
        if not wait_for_index(version, seconds=args.wait):
            return 1
        if uv_lanes(lanes, pythons, installers) and shutil.which("uv") and not wait_for_uv(
                version, seconds=args.wait,
                python_version=min(pythons, key=lambda p: tuple(map(int, p.split("."))))):
            return 1

    results: list[dict[str, object]] = []
    for python in PYTHONS:
        for installer in installers:
            if "beside" in lanes and python in pythons:
                beside(Lane("beside", python, installer, work, results), given, break_as,
                       version, PROVE, TRACE)
    for python, trace in ((PYTHONS[0], OLDEST_TRACE), (LATER, OLDEST_TRACE_3_14)):
        if "oldest" in lanes and python in pythons and "pip" in installers:
            beside(Lane("oldest", python, "pip", work, results), given, break_as, version,
                   OLDEST_PROVE, trace)
    for installer in installers:
        if "alone" in lanes and LATER in pythons:
            alone(Lane("alone", LATER, installer, work, results), given, plain, version)

    (work / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    failed = [f"{r['lane']}: {r['check']}" for r in results if not r["ok"]]
    print(f"{len(results) - len(failed)} of {len(results)} checks held"
          + (f"; failed: {'; '.join(failed)}" if failed else ""))
    if not results:
        print("FAIL no lane matched what was asked for")
        return 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
