"""What the tests of the landing counts share: a project whose agent does exactly what a test wrote down, a hunt's stored
rows read and rewritten through Prove's own store, and the counts of an arm worked out here.

**The script.** `scripted` makes a project whose agent is a desk of `tests/landing_targets.py` and a hunt of it with
its control stage run and its candidates written. `play` writes what each run of a command does, arm by arm in the order
Break makes them, runs the command, and holds that it made that many runs and no more. So the runs an arm has, counts,
fails and lands are four things a test chose, and none hangs on another.

**The counts.** `counts` reads an arm's rows through Prove's `Store` and counts them itself: a run counts when it ended
`ok` or `failed`, a change landed where the row's record says `applied`, and a run landed where every change of its
condition did. No function of Break's is asked. `rewritten` writes an arm anew with rows a test changed by hand, for a
store Break itself would not have made.

**What is printed.** `landed_table` and `landed_pairs` read the second table of `confirm` and of `recheck`, `said_notes`
the notes that are not the one every command that runs an agent prints.
"""

from __future__ import annotations

import contextlib
import copy
import shutil
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from tests.commands_support import (
    CODES, REAL, Project, cases, cli, notes, prepared, project, results, stored)
from tests.look_support import Ran

DESK = "tests.landing_targets:desk"
OLD_DESK = "tests.landing_targets:old_desk"
COPIED_DESK = "tests.landing_targets:copied_desk"

TOOLS = {"lookup_order": "read", "get_invoice": "read", "create_refund": "read"}

FIRST = "tool:lookup_order#1=error"
SECOND = "tool:lookup_order#2=error"
THIRD = "tool:lookup_order#3=error"
INVOICE = "tool:get_invoice#1=error"
TWO = f"{INVOICE} + {SECOND}"

HUNT = "desk-1"


# ---------------------------------------------------------------------------
# a project whose agent does what is written down
# ---------------------------------------------------------------------------


def desk_project(folder: Path, *, orders: int | Iterable[Mapping[str, Any]] = 12, repeats: int = 5,
                 vary: Mapping[str, Any] | None = None, search: Mapping[str, Any] | None = None,
                 **settings: Any) -> Project:
    """A project whose agent does what its script says, and no hunt in it: twelve orders five times each make an arm of
    sixty runs."""
    made = project(folder, cases(orders) if isinstance(orders, int) else orders, entry=DESK, tools=TOOLS,
                   confirm={"max_difference": 0.3, "repeats": repeats}, search={"runs": 400, **(search or {})},
                   vary={"tools": ["error", "timeout"], "max_call": 3, **(vary or {})}, **settings)
    (folder / "script.txt").touch()
    made.runs_log.touch()
    made.env["BREAK_TEST_SCRIPT"] = str(folder / "script.txt")
    return made


def scripted(folder: Path, conditions: Sequence[str], **settings: Any) -> Project:
    """The project with a hunt in it that is ready for `confirm`: its control stage run, on no script, and these
    conditions its candidates."""
    from poisson_break.changes import parse
    from poisson_break.confirm import write_candidates

    made = desk_project(folder, **settings)
    hunt = prepared(made, [], name=HUNT)
    with contextlib.chdir(made.folder):
        write_candidates(hunt, [parse(one, env=settings.get("env")) for one in conditions])
    return made


def write_script(proj: Project, *arms: Sequence[str]) -> int:
    """What the next runs do, after those written before. How many runs are written down in all is handed back."""
    path = Path(proj.env["BREAK_TEST_SCRIPT"])
    lines = [*path.read_text(encoding="utf-8").splitlines(), *(run for arm in arms for run in arm)]
    path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
    return len(lines)


def play(proj: Project, words: Sequence[str], *arms: Sequence[str], exit: str = "done", **how: Any) -> Ran:
    """A command run on the desk, whose runs are the ones written here."""
    asked = write_script(proj, *arms)
    ran = cli(proj, *words, **how)
    assert ran.exit == CODES[exit], ran
    assert len(proj.runs()) == asked, f"{len(proj.runs())} runs made of the {asked} written down:\n{ran}"
    return ran


def copied(made: Project, folder: Path) -> Project:
    """A project as it stands, in a folder of its own, for a walk that must not change what another reads."""
    shutil.copytree(made.folder.parent, folder, ignore=shutil.ignore_patterns("__pycache__"))
    script = folder / "script.txt"
    return Project(folder=folder / "project", home=folder / "home", runs_log=folder / "runs.jsonl",
                   env={**made.env, "BREAK_TEST_SCRIPT": str(script)})


# ---------------------------------------------------------------------------
# an arm of the store, read and rewritten
# ---------------------------------------------------------------------------


def _is_counted(row: Mapping[str, Any]) -> bool:
    return row["outcome"] in ("ok", "failed")


def applied(row: Mapping[str, Any]) -> list[bool]:
    """Of each change of a stored run's condition, whether its record says it took effect."""
    return [change["applied"] for change in row["meta"]["poisson_break"]["condition"]["changes"]]


def counts(proj: Project, arm: str, condition: str, hunt: str = HUNT) -> dict[str, Any]:
    """The counts of one arm as `--json` gives them, worked out here from the rows in the store."""
    rows = [row for row in stored(proj, hunt, arm) if row["config"].get("condition", condition) == condition]
    assert rows, (arm, condition)
    counted = [applied(row) for row in rows if _is_counted(row)]
    names = condition.split(" + ")
    assert all(len(one) == len(names) for one in counted), (condition, counted)
    return {"runs": len(counted), "landed": sum(all(one) for one in counted), "not_counted": len(rows) - len(counted),
            "changes": [{"change": name, "landed": sum(one[at] for one in counted)} for at, name in enumerate(names)]}


def rewritten(proj: Project, arm: str, change: Callable[[int, dict[str, Any]], Any], hunt: str = HUNT) -> None:
    """An arm written anew through Prove's store, each row as `change(number, row)` left it, the first being 0."""
    from poisson_prove.store import EpisodeRecord, Store

    store = Store(proj.hunt(hunt) / "store")
    run = f"{hunt}-{arm}"
    manifest, held = store.manifest(run), []
    for number, row in enumerate(stored(proj, hunt, arm)):
        row = {key: None if value != value else copy.deepcopy(value) for key, value in row.items()}
        change(number, row)
        held.append(EpisodeRecord(run_id=run, **{key: row[key] for key in (
            "config_hash", "config", "seed", "replicate_index", "outcome", "t", "horizon", "confidence", "meta", "error",
            "wall_time", "backend_meta")}))
    shutil.rmtree(proj.hunt(hunt) / "store" / run)
    store = Store(proj.hunt(hunt) / "store")
    store.create_run(replace(manifest, status="partial"))
    store.append(run, held)
    if manifest.status == "complete":
        store.mark_complete(run)


def uncount(row: dict[str, Any]) -> None:
    """A stored run made one that was not counted."""
    row.update(outcome=None, t=None, horizon=None, confidence=None, error="not counted: the check broke")


def apply(row: dict[str, Any], *flags: bool) -> None:
    """Which changes of a stored run's record took effect."""
    for one, flag in zip(row["meta"]["poisson_break"]["condition"]["changes"], flags, strict=True):
        one["applied"] = flag


# ---------------------------------------------------------------------------
# what was printed
# ---------------------------------------------------------------------------


def said_notes(ran: Ran) -> list[str]:
    """The notes on stderr, less the one every command that runs an agent prints."""
    return [line.removeprefix("note: ") for line in notes(ran) if REAL not in line]


def result_lines(ran: Ran) -> list[str]:
    """The lines of the result, the plan's and the `next:` lines left out."""
    (block,) = [block for block in results(ran.out) if not block[0].startswith("plan ")]
    return [line.rstrip() for line in block if not line.startswith("next: ")]


def _second_table(ran: Ran, head: list[str]) -> list[str]:
    lines = result_lines(ran)
    heads = [at for at, line in enumerate(lines) if line.split() == head]
    assert len(heads) == 1, f"not one table headed {head}:\n{ran}"
    return lines[heads[0] + 1:]


def landed_table(ran: Ran) -> dict[int, str]:
    """`confirm`'s table headed `landed`: each candidate's number with its line."""
    found: dict[int, str] = {}
    for line in _second_table(ran, ["landed"]):
        number, _, said = line.strip().partition("  ")
        if not number.isdigit():
            break
        found[int(number)] = said.strip()
    return found


def landed_pairs(ran: Ran) -> dict[int, tuple[str, str]]:
    """`recheck`'s table headed `when` and `landed`: each finding's number with its lines `before` and `now`."""
    lines, found = _second_table(ran, ["when", "landed"]), {}
    for first, second in zip(lines[::2], lines[1::2], strict=False):
        number, before, was = (first.strip().split("  ", 2) + ["", ""])[:3]
        now, _, is_ = second.strip().partition("  ")
        if (before.strip(), now) != ("before", "now"):
            break
        found[int(number)] = (was.strip(), is_.strip())
    return found


def by_number(document: Mapping[str, Any]) -> dict[int, dict[str, Any]]:
    """The candidates or the findings of a document, by their numbers."""
    listed = document["candidates"] if "candidates" in document else document["findings"]
    return {one["number"]: one for one in listed}


def line_of(landing: Mapping[str, Any]) -> str:
    """One arm's line, written here from its counts."""
    def many(count: int, noun: str) -> str:
        return f"{count} {noun}" if count == 1 else f"{count} {noun}s"

    several = len(landing["changes"]) > 1
    parts = [("together " if several else "") + f"in {landing['landed']} of "
             + many(landing["runs"], "counted run" if landing["not_counted"] else "run")]
    if several:
        parts.append(", ".join(f"{one['change']} in {one['landed']}" for one in landing["changes"]))
    if landing["not_counted"]:
        parts.append(f"{many(landing['not_counted'], 'run')} not counted")
    return " · ".join(parts)
