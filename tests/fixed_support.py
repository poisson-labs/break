"""What the tests of `recheck --fixed` share: small repositories with a hunt in them, a copy that holds only the files a
team commits, and one gate run there and read back.

**A repository** (`hunted`) is a folder with an agent (`desk.py`), its tool (`tools.py`), three cases and a `break.toml`,
hunted and confirmed by the command itself while the agent is weak, so its `hunt.json` and its findings are ones Break
wrote. The agent is scripted: which of its runs fail is written at its top (`agent`), so a test says exactly how many
runs of which order end badly, with a fault and with none, and nothing rests on chance.

**A checkout** (`checkout`) is that folder as a fresh clone has it: the files beside `break.toml`, and of each hunt
`hunt.json` and `findings/`. No stored run is in it. A pull request is a change to files of a checkout (`put`, `swap`).

**A gate** (`gate`) is `recheck --yes --fixed` in a child process, read through `--json`. Every gate read this way is held
to what is true of all of them, whatever it was run for: the exit code, `verdict` and `passed` say the same; the document
holds its keys and no other; each finding's phrase is one of four; at most one command comes next; and the notes on
stderr are the document's. `screen` is the same command as a person sees it.
"""

from __future__ import annotations

import json
import re
import shlex
import shutil
import tomllib
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from tests.commands_support import (
    CODES, REAL, Project, cli, err_lines, files_under, json_document, notes, project, result_of, results)
from tests.look_support import Ran

ORDERS = ("4821", "4822", "4823")
CASES = tuple(f"c{order}" for order in ORDERS)
#: More runs than any gate here makes of an order.
ALWAYS = 1_000_000

BREAKS, HOLDS, SMALL, UNCHECKED = "breaks the agent", "stays fixed", "too few runs to tell", "not checked"
PHRASES = {BREAKS, HOLDS, SMALL, UNCHECKED}

#: The keys of the result's document, and of each finding in it. `next` is there when a command comes next.
KEYS = {"schema", "verdict", "sentence", "hunt", "passed", "strict", "excepted", "clean", "notes", "findings"}
FINDING_KEYS = {"number", "condition", "verdict", "excepted", "why", "failed", "counted", "failed_clean",
                "counted_clean", "landed", "p", "adjusted_p", "run", "trace"}

_AGENT = '''\
"""An order desk scripted for a test: which of its runs end badly is written here."""

import json
import os
from collections import Counter

from poisson_prove import Episode

LOAD
# the failed calls of a run, then the order: how many of such runs, the first ones, the desk gives up on
GIVES_UP = {}
# the order: how many of its runs in which no call failed, the first ones, end badly all the same
FAILS_ANYWAY = {}
# the end of the name of the one fault it gives up on, or "" for any
ONLY = ""
SEEN = Counter()


def ended_badly(order, hit):
    SEEN[order, hit] += 1
    calls = "+".join(tool for tool, _ in hit)
    allowed = GIVES_UP.get(calls, {}) if hit else FAILS_ANYWAY
    if hit and not hit[0][1].endswith(ONLY):
        return False
    return SEEN[order, hit] <= allowed.get(order, 0)


def desk(cfg, seed):
    order, hit = cfg["input"], ()
    with open(os.environ["BREAK_TEST_RUNS_LOG"], "a", encoding="utf-8") as log:
        log.write(json.dumps({"order": order}) + "\\n")
    for tool in TOOLS:
        try:
            LOOK
        except Exception as wrong:
            hit += ((tool, type(wrong).__name__ + str(getattr(wrong, "kind", ""))),)
    if ended_badly(order, hit):
        BADLY
    return Episode(outcome="END", t=1.0, horizon=1.0, meta=META)
'''


def everywhere(*calls: str) -> dict[str, dict[str, int]]:
    """The desk gives up on every order whenever one of these calls fails."""
    return {call: dict.fromkeys(ORDERS, ALWAYS) for call in calls}


def agent(gives_up: Mapping[str, Mapping[str, int]] | None = None, fails_anyway: Mapping[str, int] | None = None, *,
          tools: Sequence[str] = ("lookup_order",), load: str = "import tools",
          look: str = "getattr(tools, tool)(order)", word: str = "unresolved", badly: str | None = None,
          only: str = "", end: str = "resolved", meta: str = "{}") -> str:
    """The desk's file. `word` is the outcome of a run that ends badly, or `badly` is what the desk does there instead of
    ending; `end` is the outcome of every other run. With `only` it gives up on that one fault."""
    badly = badly or f'return Episode(outcome="{word}", t=0.0, horizon=1.0, meta={meta})'
    text = _AGENT
    for name, value in {"LOAD\n": f"{load}\n\n", "GIVES_UP = {}": f"GIVES_UP = {dict(gives_up or {})!r}",
                        "FAILS_ANYWAY = {}": f"FAILS_ANYWAY = {dict(fails_anyway or {})!r}",
                        'ONLY = ""': f"ONLY = {only!r}", "in TOOLS:": f"in {tuple(tools)!r}:", "LOOK\n": f"{look}\n", "BADLY\n": f"{badly}\n",
                        '"END"': f'"{end}"', "=META)": f"={meta})"}.items():
        assert text.count(name) == 1, name
        text = text.replace(name, value)
    return text


def tool_file(*names: str, wrapped: bool = False) -> str:
    """The module the tools are in: plain functions, or each behind a `wrap` line."""
    if not wrapped:
        return "\n\n".join(f'def {name}(order):\n    return "shipped"\n' for name in names)
    return "from poisson_break.apply import wrap\n\n\n" + "\n\n".join(
        f'def _{name}(order):\n    return "shipped"\n\n\n{name} = wrap("{name}", _{name})\n' for name in names)


#: What a desk does in place of ending with a word: it falls over.
FALLS_OVER = 'raise RuntimeError("the desk fell over")'

#: The desk before its fix, which gives up when its look-up fails, and with the fix in.
BROKEN = agent(everywhere("lookup_order"))
FIXED = agent()


def at(*names: str) -> dict[str, Any]:
    """`[tools]` lines that say where each tool is."""
    return {name: {"class": "read", "at": f"tools:{name}"} for name in names}


def orders(*wanted: str) -> list[dict[str, str]]:
    return [{"id": f"c{order}", "input": order} for order in wanted or ORDERS]


def written(folder: Path, files: Mapping[str, str], **settings: Any) -> Project:
    """The repository before any hunt: its files, three orders, and settings with one fault to try."""
    given: dict[str, Any] = {"entry": "desk:desk", "tools": at("lookup_order"), "vary": {"tools": ["error"]}, **settings}
    proj = project(folder, orders(), **given)
    for name, text in files.items():
        put(proj, name, text)
    return proj


def hunt(proj: Project, findings: int) -> Project:
    """Hunted and confirmed as a team does it, with this many findings: with none there is nothing to confirm."""
    for words in (("hunt", "--yes"), ("confirm", "--yes"))[:2 if findings else 1]:
        ran = cli(proj, *words)
        assert ran.exit == CODES["done"], ran
    newest = max(proj.hunts.iterdir(), key=lambda one: json.loads((one / "hunt.json").read_text())["created"])
    assert len(list((newest / "findings").glob("*.toml"))) == findings, ran
    return proj


def hunted(folder: Path, files: Mapping[str, str] | None = None, *, findings: int = 1, **settings: Any) -> Project:
    return hunt(written(folder, files or {"desk.py": BROKEN, "tools.py": tool_file("lookup_order")}, **settings), findings)


def committed(name: str) -> bool:
    """Whether a file of the folder, by its path in it, is one a team commits."""
    parts = Path(name).parts
    if "__pycache__" in parts:
        return False
    return parts[0] != "break-runs" or parts[2] == "hunt.json" or parts[2] == "findings"


def checkout(made: Project, into: Path) -> Project:
    """The repository as a fresh clone holds it, in a folder of its own."""
    shutil.rmtree(into, ignore_errors=True)
    clone = Project(folder=into / "project", home=into / "home", runs_log=into / "runs.jsonl", env=dict(made.env))
    clone.home.mkdir(parents=True)
    for path in made.folder.rglob("*"):
        name = path.relative_to(made.folder).as_posix()
        if path.is_file() and committed(name):
            (clone.folder / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(path, clone.folder / name)
    assert not list(clone.folder.glob("break-runs/*/store")), "a fresh clone holds no stored run"
    return clone


def kept(proj: Project) -> dict[str, bytes]:
    """Every file of the folder with its bytes, but for what Python writes by importing the agent."""
    return {name: held for name, held in files_under(proj.folder).items() if "__pycache__" not in name}


def put(proj: Project, name: str, text: str) -> None:
    path = proj.folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def swap(proj: Project, name: str, old: str, new: str) -> None:
    """One place of a file changed."""
    text = (proj.folder / name).read_text(encoding="utf-8")
    assert text.count(old) == 1, (name, old, text)
    put(proj, name, text.replace(old, new))


# ---------------------------------------------------------------------------
# the gate, and what it said
# ---------------------------------------------------------------------------


def said_notes(ran: Ran) -> list[str]:
    """The notes on stderr, less the one every command that runs an agent prints."""
    return [line.removeprefix("note: ") for line in notes(ran) if REAL not in line]


def gate(proj: Project, *words: str, exit: str, **env: str | None) -> dict[str, Any]:
    """One gate, and its document, held to what is true of every gate that ran to its end."""
    ran = cli(proj, "recheck", "--yes", "--fixed", *words, "--json", **env)
    assert ran.exit == CODES[exit], ran
    doc = json_document(ran)
    assert doc["schema"] == "poisson_break.fixed-result/1", ran
    assert set(doc) - {"next"} == KEYS and len(doc.get("next", [])) <= 1, ran
    assert (doc["verdict"], doc["passed"]) == {"done": ("passed", True), "check": ("failed", False)}[exit], ran
    assert doc["strict"] is ("--strict" in words), ran
    assert doc["notes"] == said_notes(ran), ran
    assert all(line.startswith("note: ") for line in err_lines(ran)), ran
    assert set(doc["clean"]) == {"failed", "counted"}, ran
    numbers = [one["number"] for one in doc["findings"]]
    assert numbers == sorted(set(numbers)) and set(doc["excepted"]) <= set(numbers), ran
    for one in doc["findings"]:
        assert set(one) == FINDING_KEYS and one["verdict"] in PHRASES, ran
        assert one["excepted"] is (one["number"] in doc["excepted"]), ran
        assert (one["why"] is not None) == (one["verdict"] == UNCHECKED), ran
    red = [one for one in doc["findings"] if not one["excepted"] and one["verdict"] in (BREAKS, UNCHECKED)]
    assert not red or exit == "check", ran
    return doc


def screen(proj: Project, *words: str, exit: str, **env: str | None) -> Ran:
    """The same command as a person sees it."""
    ran = cli(proj, "recheck", "--yes", "--fixed", *words, **env)
    assert ran.exit == CODES[exit], ran
    result_of(ran, {"done": "passed", "check": "failed"}[exit])
    return ran


def verdicts(doc: Mapping[str, Any]) -> list[str]:
    """Each finding's phrase, in the order of their numbers."""
    return [one["verdict"] for one in doc["findings"]]


def counts(doc: Mapping[str, Any]) -> list[tuple[int, int, int, int]]:
    """Of each finding: the runs that failed and that counted with its fault, then with none."""
    return [(one["failed"], one["counted"], one["failed_clean"], one["counted_clean"]) for one in doc["findings"]]


def numbered(proj: Project, name: str = "desk-1") -> dict[str, int]:
    """The number of each finding a hunt has a file for, by its condition."""
    files = (proj.hunt(name) / "findings").glob("*.toml")
    return {tomllib.loads(path.read_text(encoding="utf-8"))["condition"]: int(path.stem) for path in files}


def finding(doc: Mapping[str, Any], number: int) -> dict[str, Any]:
    (one,) = [one for one in doc["findings"] if one["number"] == number]
    return dict(one)


_ROW = re.compile(rf"  (\d+)  (\S.*?) {{2,}}((?:{'|'.join(sorted(PHRASES))})(?:, excepted)?) {{2,}}(\d+ of \d+) {{2,}}(\d+ of \d+)")


def table(ran: Ran) -> list[tuple[str, ...]]:
    """The rows of the result's table: number, condition, phrase, failed with the fault, failed without."""
    block = result_block(ran)
    return [found.groups() for line in block if (found := _ROW.fullmatch(line.rstrip()))]


def result_block(ran: Ran) -> list[str]:
    """The lines of the result, the plan's left out."""
    (block,) = [block for block in results(ran.out) if not block[0].startswith("plan ")]
    return [line.rstrip() for line in block]


def plan_block(ran: Ran) -> list[str]:
    (block,) = [block for block in results(ran.out) if block[0].startswith("plan ")]
    return [line.rstrip() for line in block]


def options(command: str) -> dict[str, str | None]:
    """A `poisson-break recheck` line as its options, each with its value: the order they come in is not held."""
    words = shlex.split(command)
    assert words[:2] == ["poisson-break", "recheck"], command
    found: dict[str, str | None] = {}
    for word in words[2:]:
        if word.startswith("--"):
            found[word] = None
        else:
            found[list(found)[-1]] = word
    return found


__all__ = [name for name in dir() if not name.startswith("_")]
