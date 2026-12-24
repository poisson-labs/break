"""A hunt taken up again after `break.toml` was edited.

`tests/test_hunt_taken_up_at_every_stop.py` takes a hunt up under the settings it was made with. Here one setting has
moved since: `runs`, `candidates`, `cases_per_condition`, `strategy`, `[vary] tools` or `[vary] max_call`, up or down.
The hunt is made once for each strategy and each stage it can have stopped in, copied, and taken up under each move.

Held after every one of them:

- a hunt whose candidates were written, confirmed or not, prints what it found, makes no run and writes nothing;
- any other hunt goes on, or stops for `runs`, in a line that names the setting, and is never refused for a number
  Break worked out itself;
- `nothing found` is never printed over a hunt whose store holds a condition that failed more than the control;
- no stored run is made again, none is made under a change the settings now rule out, and none past `runs`;
- the search leaves what is held back for shrinking;
- taken up once more under the same settings, a hunt that ended makes no run and leaves every file as it was.

And for shrinking: what a hunt holds back is enough to shrink a pair neither of whose changes fails alone, and a hunt
stopped while shrinking and given more `runs` spends them on the shrinking.
"""

from __future__ import annotations

import json
import shutil
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.commands_support import FAULTS, cases, settings_text
from tests.test_hunt_taken_up_at_every_stop import NAME, Folder, _ctrl_c, _rounded, _stopping

BASE: dict[str, dict[str, Any]] = {
    "search": {"runs": 32, "cases_per_condition": 2},
    "confirm": {"candidates": 2},
    "vary": {"tools": list(FAULTS), "max_call": 2},
}
CONTROL = 6  # three cases, twice each


def _move(table: str, key: str, value: Any) -> tuple[str, dict[str, dict[str, Any]]]:
    return f"{key} = {json.dumps(value)}", {table: {key: value}}


MOVES = dict([
    _move("search", "runs", 60), _move("search", "runs", 26), _move("search", "runs", 14), _move("search", "runs", 9),
    _move("confirm", "candidates", 3), _move("confirm", "candidates", 1),
    _move("search", "cases_per_condition", 3), _move("search", "cases_per_condition", 1),
    _move("search", "strategy", "screen"), _move("search", "strategy", "random"),
    _move("search", "strategy", "tests.strategies:FollowsFailures"),
    _move("vary", "tools", ["timeout", "rate_limited"]), _move("vary", "tools", [*FAULTS, "empty"]),
    _move("vary", "max_call", 1), _move("vary", "max_call", 3),
])
STAGES = ("control", "search", "shrink", "finished", "confirmed")


class Edited(Folder):
    """A project folder whose settings can be moved one at a time from `BASE`."""

    def __init__(self, root: Path, strategy: str, monkeypatch: pytest.MonkeyPatch, *, entry: str | None = None,
                 **keys: Any) -> None:
        self.entry = entry
        super().__init__(root, strategy, monkeypatch)
        rows = cases(3, **(keys or {"weak_to": ["error"], "lookups": 2}))
        (root / "cases.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        self.move()

    def cap(self, dollars: float, runs: int = 60) -> None:
        self.move()

    def move(self, moved: Mapping[str, Mapping[str, Any]] | None = None) -> None:
        given = moved or {}
        tables = {name: {**held, **given.get(name, {})} for name, held in BASE.items()}
        tables["search"].setdefault("strategy", self.strategy)
        more = {} if self.entry is None else {"entry": self.entry}
        (self.root / "break.toml").write_text(settings_text(**tables, **more), encoding="utf-8")

    def files(self) -> dict[Path, tuple[bytes, int]]:
        return {path.relative_to(self.hunt): (path.read_bytes(), path.stat().st_mtime_ns)
                for path in self.hunt.rglob("*") if path.is_file()}


@dataclass
class Made:
    folder: Edited
    document: dict[str, Any]


@pytest.fixture(autouse=True)
def _own_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "path", list(sys.path))


def _made(root: Path, strategy: str, stage: str, monkeypatch: pytest.MonkeyPatch, **keys: Any) -> Made:
    """A hunt under `BASE` that got as far as `stage`: stopped by Ctrl-C part of the way through it, or left to run."""
    folder = Edited(root / "whole", strategy, monkeypatch, **keys)
    code, out = folder.new()
    assert code == 0 and json.loads(out)["verdict"] == "found", out
    stored = folder.stored()
    if stage == "confirmed":
        assert folder.run("confirm", "--yes", "--json")[0] == 0
    if stage in ("finished", "confirmed"):
        return Made(folder, _rounded(json.loads(out)))
    searched = len(stored["h-search"])
    at = {"control": 3, "search": CONTROL + searched // 2, "shrink": CONTROL + searched + max(1, len(stored.get("h-shrink", ())) // 2)}[stage]
    stopped = Edited(root / "stopped", strategy, monkeypatch, **keys)
    with _stopping(monkeypatch, at, _ctrl_c):
        assert stopped.new()[0] == 130
    return Made(stopped, {})


def _copy(made: Made, root: Path) -> Edited:
    copied = object.__new__(Edited)
    copied.__dict__.update(made.folder.__dict__, root=root, runs_log=root / "runs.jsonl")
    shutil.copytree(made.folder.root, root)
    return copied


def _failed_more(stored: Mapping[str, Any]) -> set[str]:
    """The conditions the search stored a failed run of. No control run of these agents fails."""
    assert not any(row[3] == "failed" for row in stored["h-control"])
    return {row[1] for row in stored.get("h-search", ()) if row[3] == "failed"}


def _ruled_out(condition: str, vary: Mapping[str, Any]) -> bool:
    pieces = [piece for piece in condition.split(" + ") if piece]
    return any(piece.rsplit("=", 1)[1] not in vary["tools"]
               or int(piece.split("#", 1)[1].split("=", 1)[0]) > vary["max_call"] for piece in pieces)


@pytest.mark.parametrize(("strategy", "stage"), [
    # `screen` proposes single changes, and they need no shrinking
    (strategy, stage) for strategy in ("screen", "random") for stage in STAGES if (strategy, stage) != ("screen", "shrink")])
def test_taken_up_after_a_setting_moved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, strategy: str,
                                        stage: str) -> None:
    # the agent `both` breaks on pairs alone, so that its hunt has something to shrink
    keys = {"entry": BOTH, "tokens": [1, 1]} if stage == "shrink" else {}
    made = _made(tmp_path, strategy, stage, monkeypatch, **keys)
    before = made.folder.stored()
    for number, (moved, tables) in enumerate(MOVES.items()):
        where = f"{strategy}, stopped in {stage}, then {moved}"
        folder = _copy(made, tmp_path / f"moved-{number}")
        files, runs = folder.files(), folder.made()
        folder.move(tables)

        code, out = folder.again()
        assert "budget is" not in out, f"{where}: {out}"
        document = _rounded(json.loads(out))
        stored = folder.stored()
        assert folder.made() == sum(len(rows) for rows in stored.values()), f"{where}: a stored run was made again"

        if stage in ("finished", "confirmed"):
            assert code == 0, f"{where}: {out}"
            assert folder.files() == files and folder.made() == runs, f"{where}: it ran or wrote something"
            same = {key: value for key, value in made.document.items() if key != "not_looked_at"}
            assert {key: value for key, value in document.items() if key != "not_looked_at"} == same, where
            if "vary" not in tables:
                assert document == made.document, where
            continue

        cap = tables.get("search", {}).get("runs", BASE["search"]["runs"])
        held = sum(len(stored.get(arm, ())) for arm in ("h-control", "h-search", "h-shrink"))
        assert held <= max(cap, runs), f"{where}: {held} runs under a cap of {cap}"
        now = {**BASE["search"], "strategy": strategy, **tables.get("search", {})}
        candidates = tables.get("confirm", {}).get("candidates", BASE["confirm"]["candidates"])
        reserve = 0 if now["strategy"] == "screen" else candidates * 3 * now["cases_per_condition"]
        searched, already = (len(rows.get("h-search", ())) for rows in (stored, before))
        assert searched <= max(already, cap - CONTROL - reserve), f"{where}: it searched on what is held to shrink with"
        vary = {**BASE["vary"], **tables.get("vary", {})}
        for arm in ("h-search", "h-shrink"):
            for row in set(stored.get(arm, ())) - set(before.get(arm, ())):
                assert not _ruled_out(row[1], vary), f"{where}: ran {row[1]}, which the settings rule out"

        if code == 3:
            assert document["reason"] == "runs" and "runs" in document["sentence"], f"{where}: {out}"
            continue
        assert code == 0, f"{where}: {out}"
        assert document["search"]["runs"] == len(stored.get("h-search", ())), f"{where}: a stored run is not counted"
        if _failed_more(stored):
            assert document["verdict"] == "found", f"{where}: {out}"
        files, runs = folder.files(), folder.made()
        code, again = folder.again()
        assert (code, _rounded(json.loads(again))) == (0, document), f"{where}, taken up twice"
        assert folder.files() == files and folder.made() == runs, f"{where}: taken up twice, it ran or wrote something"


def test_a_confirmed_hunt_under_runs_that_stop_short_of_what_failed_prints_what_it_found(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The condition that failed is the search's fifth, and 14 runs cover two: the hunt still found it."""
    made = _made(tmp_path, "screen", "confirmed", monkeypatch)
    for runs in (14, 9, 8, 7, 1):
        made.folder.move({"search": {"runs": runs}})
        code, out = made.folder.run("hunt", "--hunt", NAME, "--yes")
        assert code == 0 and "\nfound " in out and "nothing found" not in out, f"runs = {runs}: {out}"


def test_a_hunt_that_has_its_candidates_does_not_load_its_strategy_nor_call_a_fault_it_ran_not_looked_at(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    made = _made(tmp_path, "screen", "finished", monkeypatch)
    made.folder.move({"search": {"strategy": "tests.strategies:NotThere"}, "vary": {"tools": ["timeout"]}})
    code, out = made.folder.again()
    document = json.loads(out)
    assert code == 0 and document["candidates"] == made.document["candidates"], out
    assert not {"error", "rate_limited"} & set(document["not_looked_at"]["faults_off"]), "the hunt ran both"


def test_the_plan_of_a_hunt_that_has_its_candidates_says_nothing_is_left(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    made = _made(tmp_path, "screen", "finished", monkeypatch)
    made.folder.move({"search": {"runs": 60}})
    code, out = made.folder.run("hunt", "--hunt", NAME, "--dry-run", "--json")
    assert code == 0 and json.loads(out)["runs"] == 0
    code, out = made.folder.run("hunt", "--hunt", NAME, "--dry-run")
    left = next(line for line in out.splitlines() if line.split()[:1] == ["left"])
    assert "0 runs of 60" in left and "a new hunt searches further" in left


def test_a_refused_hunt_does_not_name_the_same_command_next(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A strategy that raises refuses the hunt taken up, and typing the same line again meets the same strategy."""
    made = _made(tmp_path, "screen", "search", monkeypatch)
    made.folder.move({"search": {"strategy": "tests.strategies:Raises"}})
    monkeypatch.chdir(made.folder.root)
    from tests.commands_support import Project, cli, nexts

    ran = cli(Project(folder=made.folder.root, home=tmp_path / "home", runs_log=made.folder.runs_log),
              "hunt", "--hunt", NAME, "--yes")
    assert ran.exit == 1 and "ZeroDivisionError" in str(ran.err)
    assert nexts(ran) == ["poisson-break doctor"]


def test_what_was_logged_under_a_fault_now_turned_off_is_not_run_and_what_is_stored_counts(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The log lists what `screen` meant to run. With `error` turned off since, its rows stay in the count and no more
    of them are made."""
    from poisson_break.changes import name
    from poisson_break.search import read_log

    made = _made(tmp_path, "screen", "search", monkeypatch)
    logged = [name(entry.condition) for entry in read_log(made.folder.hunt / "proposals.jsonl") if entry.state == "run"]
    stored = {row[1] for row in made.folder.stored()["h-search"]}
    waiting = {text for text in logged if text not in stored and text.endswith("=error")}
    assert waiting, "nothing logged under error was waiting to run"

    made.folder.move({"vary": {"tools": ["timeout", "rate_limited"]}})
    code, out = made.folder.again()
    assert code == 0, out
    after = {row[1] for row in made.folder.stored()["h-search"]}
    assert not waiting & after and stored <= after
    assert {text for text in logged if not text.endswith("=error")} <= after, "the rest of the log is run"


def test_what_a_refused_batch_held_is_tried_when_the_strategy_is_changed(tmp_path: Path) -> None:
    """A condition in a batch that was refused never ran, so a built-in strategy does not leave it out as tried."""
    from poisson_break.changes import name
    from tests.search_support import search, seen

    screen = search().Screen()
    first = screen.propose(seen(budget=4), 4, rng=None)[0]
    entry = search().LogEntry(strategy="mine", condition=first.condition, reason="mine", probability=1.0,
                              state="refused", cases=())
    again = screen.propose(seen(budget=4, proposals=(entry,)), 4, rng=None)[0]
    assert name(again.condition) == name(first.condition)


class Mended:
    """A strategy of one's own whose second batch holds a condition that is none, until `MENDED` says it is mended."""

    MENDED = False
    BAD: Any = None

    def propose(self, seen: Any, budget: int, *, rng: Any) -> list[Any]:
        from poisson_break.changes import name, parse

        tried = {name(entry.condition) for entry in seen.proposals if entry.condition is not None}
        for text in (f"tool:lookup_order#1={fault}" for fault in ("timeout", "error")):
            if text not in tried:
                batch = [parse(text), self.BAD] if tried and not self.MENDED else [parse(text)]
                return [SimpleNamespace(condition=one, reason="the next", probability=0.5) for one in batch]
        return []


def _slips() -> dict[str, Any]:
    from poisson_break.changes import Change, Condition

    def tool(name: Any, call: Any = "#1") -> Any:
        return Condition(changes=(Change(surface="tool", tool=name, fault="error", call=call),))

    return {"no such tool": tool("nope"), "a name with =": tool("look=up"), "a name with the join": tool("look + up"),
            "no name": tool(""), "no call": tool("lookup_order", None), "a call as a number": tool("lookup_order", 1),
            "a call in words": tool("lookup_order", "first"), "text": "tool:lookup_order#1=error"}


@pytest.mark.parametrize("slip", list(_slips()))
def test_a_hunt_whose_strategy_proposed_something_refused_is_taken_up_once_it_is_mended(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, slip: str) -> None:
    """The log holds what was refused, whatever it was. Taken up with the slip still there, the hunt is refused for it
    again and writes no second line of it; mended, it makes no stored run again and ends."""
    monkeypatch.setattr(Mended, "BAD", _slips()[slip])
    folder = Edited(tmp_path / "hunt", f"{__name__}:Mended", monkeypatch)
    log = folder.hunt / "proposals.jsonl"
    code, first = folder.new()
    assert code == 1, first
    logged, stored = log.read_text(encoding="utf-8"), folder.stored()
    assert [json.loads(line)["state"] for line in logged.splitlines()] == ["run", "refused", "refused"]

    assert folder.again() == (1, first)
    assert log.read_text(encoding="utf-8") == logged and folder.stored() == stored

    monkeypatch.setattr(Mended, "MENDED", True)
    code, out = folder.again()
    assert code == 0 and json.loads(out)["verdict"] == "found", out
    assert json.loads(out)["candidates"][0]["condition"] == "tool:lookup_order#1=error"
    after = folder.stored()["h-search"]
    assert after[:len(stored["h-search"])] == stored["h-search"] or set(stored["h-search"]) <= set(after)


# ---------------------------------------------------------------------------
# shrinking
# ---------------------------------------------------------------------------


def both(cfg: Mapping[str, Any], seed: int) -> Any:
    """An agent that gets by when one of its tools fails, and not when both do."""
    from poisson_prove import Episode

    from tests.commands_targets import FAILING, _note, check_policy, lookup_order

    _note("both", cfg, seed)
    failed = 0
    for call in (lambda: lookup_order(str(cfg["id"])), lambda: check_policy("refunds")):
        try:
            call()
        except Exception:
            failed += 1
    return Episode(outcome=FAILING if failed == 2 else "done", t=0.0, horizon=1.0,
                   meta={"reply": "done", "ended": "returned"})


BOTH = f"{__name__}:both"


@pytest.mark.parametrize("candidates", [1, 2, 3])
def test_what_is_held_back_shrinks_pairs_that_only_fail_together(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, candidates: int) -> None:
    """Each such pair is asked about whole and then without either change. At every cap from the smallest the plan
    takes, the hunt shrinks its candidates and ends."""
    from poisson_break.settings import SettingsError, loads, plan_hunt

    for runs in range(CONTROL + 2, 45):
        folder = Edited(tmp_path / f"runs-{runs}", "random", monkeypatch, entry=BOTH, tokens=[1, 1])
        folder.move({"search": {"runs": runs}, "confirm": {"candidates": candidates}})
        try:
            plan_hunt(loads((folder.root / "break.toml").read_text(encoding="utf-8")), cases=3)
        except SettingsError:
            continue
        code, out = folder.new()
        assert code == 0, f"{runs} runs, {candidates} candidates: {out}"


def test_a_hunt_stopped_while_shrinking_and_given_more_runs_shrinks_first(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    made = _made(tmp_path, "random", "shrink", monkeypatch, entry=BOTH, tokens=[1, 1])
    searched = made.folder.stored()["h-search"]
    spent = made.folder.made()

    made.folder.move({"search": {"runs": spent + 1}})
    code, out = made.folder.again()
    assert code == 3 and json.loads(out)["arm"] == "h-shrink", out
    assert made.folder.made() == spent + 1

    made.folder.move({"search": {"runs": 60}})
    code, out = made.folder.again()
    document = json.loads(out)
    assert code == 0 and document["verdict"] == "found", out
    assert made.folder.stored()["h-search"] == searched, "the runs it was given went to new searching"
    assert len(document["candidates"]) == 2


def test_one_run_of_two_candidates_shrinking_is_counted_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Two pairs that shrink to the same change ask about it on the same cases, and the second time it is not run
    again: the candidate's line counts the runs there are."""
    for runs in (32, 40, 50, 60):
        folder = Edited(tmp_path / f"runs-{runs}", "random", monkeypatch)
        folder.move({"search": {"runs": runs}, "confirm": {"candidates": 6}})
        code, out = folder.new()
        if code != 0:
            continue
        stored = folder.stored()
        for one in json.loads(out)["candidates"]:
            rows = [row for row in stored.get("h-shrink", ()) if row[1] == one["condition"]] or \
                   [row for row in stored["h-search"] if row[1] == one["condition"]]
            assert one["runs"] == len(rows), f"{runs} runs, {one}"
