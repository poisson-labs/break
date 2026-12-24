"""A hunt stopped at any run and taken up again ends where the same hunt left to run ends.

`hunt` is run in this process, through `main`, on a small hunt of the desk in `tests/commands_targets.py`: three cases
weak to `error`, each run priced at $0.001. It is run once to its end, and then again in a fresh folder for each way it
can stop, stopped at each of its runs in turn and taken up with `hunt --hunt NAME`:

- **Ctrl-C** as a run starts: the run is not made, and the opening exits 130;
- **a killed process** after a run was made and before it was stored: nothing past that point runs, and the run is
  made again when the hunt is taken up, since it was never stored;
- **a killed process** as a run is being made in the store, before any run of it: its folder is left with no manifest,
  and the hunt, `confirm` and `recheck` each clear it and go on;
- **the dollar cap**, raised by one run's price at each opening, so the hunt stops at every run in turn, each stop
  taken up in a new opening: one stop after another.

Each ends, once taken up, with the same rows by condition, case and seed in every arm, the same candidates in the same
order, the same proposals file, the same printed document and the same exit code as the hunt left to run, and no row
that was stored is made again. This is held for `screen`, `random` and a strategy from outside whose proposals follow
what it is shown, the generator it is handed and its own earlier answers.

A strategy from outside that draws on something Break does not hand it is held to less: every proposal its log lists
has its runs, no stored run is made again, and the result counts every stored run.
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import cases, settings_text

PRICE = 0.001  # each run's tokens, 100 in and none out, at $10 a million
NAME = "h"
STRATEGIES = ("screen", "random", "tests.strategies:FollowsFailures")


class Killed(BaseException):
    """The process killed: nothing Break catches catches it."""


def _settings(strategy: str, dollars: float, runs: int = 60) -> str:
    return settings_text(search={"strategy": strategy, "runs": runs, "cases_per_condition": 2},
                         confirm={"candidates": 2},
                         limits={"hours": 2, "input_per_million": 10, "output_per_million": 10, "dollars": dollars})


class Folder:
    """A project folder of its own, and `hunt` run in it in this process."""

    def __init__(self, root: Path, strategy: str, monkeypatch: pytest.MonkeyPatch, *,
                 weak_to: str = "error") -> None:
        self.root = root
        self.strategy = strategy
        self.monkeypatch = monkeypatch
        root.mkdir(parents=True)
        self.runs_log = root / "runs.jsonl"
        (root / "cases.jsonl").write_text("".join(json.dumps(case) + "\n" for case in
                                                  cases(3, weak_to=[weak_to], tokens=[100, 0])), encoding="utf-8")
        self.cap(100.0)

    def cap(self, dollars: float, runs: int = 60) -> None:
        (self.root / "break.toml").write_text(_settings(self.strategy, dollars, runs), encoding="utf-8")

    @property
    def hunt(self) -> Path:
        return self.root / "break-runs" / NAME

    def made(self) -> int:
        """How many runs the agent has made in this folder."""
        if not self.runs_log.exists():
            return 0
        return len([line for line in self.runs_log.read_text(encoding="utf-8").splitlines() if line])

    def run(self, *words: str) -> tuple[int, str]:
        from poisson_break.cli import main

        self.monkeypatch.chdir(self.root)
        self.monkeypatch.setenv("BREAK_TEST_RUNS_LOG", str(self.runs_log))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(words), prog="poisson-break")
        return code, out.getvalue()

    def new(self) -> tuple[int, str]:
        return self.run("hunt", "--yes", "--json", "--name", NAME)

    def again(self) -> tuple[int, str]:
        return self.run("hunt", "--hunt", NAME, "--yes", "--json")

    def stored(self) -> dict[str, list[tuple[str, str, int, Any, Any]]]:
        """Each arm's rows as case, condition, seed, outcome and kind, in a fixed order."""
        from poisson_prove.store import Store

        store = Store(self.hunt / "store")
        arms = {}
        for run_id in sorted(store.runs()):
            rows = []
            for row in store.read(run_id).to_dict("records"):
                record = row["meta"]["poisson_break"]
                rows.append((record["case"], record["condition"]["name"], int(row["seed"]),
                             row["outcome"] if isinstance(row["outcome"], str) else None, record["failure"]["kind"]))
            arms[run_id] = sorted(rows)
        return arms

    def text(self, name: str) -> str | None:
        path = self.hunt / name
        return path.read_text(encoding="utf-8") if path.exists() else None


def _rounded(value: Any) -> Any:
    """A document with each number that is not whole held to nine places: a sum of dollars in another order differs in
    its last place."""
    if isinstance(value, dict):
        return {key: _rounded(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_rounded(item) for item in value]
    return round(value, 9) if isinstance(value, float) else value


@pytest.fixture(autouse=True)
def _own_path(monkeypatch: pytest.MonkeyPatch) -> None:
    """`main` puts the folder it runs in first on the import path: it is put back after each test."""
    monkeypatch.setattr(sys, "path", list(sys.path))


@contextlib.contextmanager
def _stopping(monkeypatch: pytest.MonkeyPatch, at: int, how: Callable[[Callable[[], Any]], Any]) -> Iterator[None]:
    """Each run is counted as it is reached; the `at`th is handed to `how`, with the run itself to make or not."""
    import poisson_break.hunt as hunt_module

    made = hunt_module._run_once
    reached = [0]

    def counted(*args: Any, **kwargs: Any) -> Any:
        reached[0] += 1
        if reached[0] == at:
            return how(lambda: made(*args, **kwargs))
        return made(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(hunt_module, "_run_once", counted)
        yield


def _ctrl_c(run: Callable[[], Any]) -> Any:
    raise KeyboardInterrupt


def _killed_before_stored(run: Callable[[], Any]) -> Any:
    run()
    raise Killed


class Whole:
    """The hunt left to run: what it stored, wrote and printed, and how many runs it made."""

    def __init__(self, folder: Folder) -> None:
        self.code, out = folder.new()
        self.document = _rounded(json.loads(out))
        self.stored = folder.stored()
        self.candidates = folder.text("candidates.json")
        self.proposals = folder.text("proposals.jsonl")
        self.runs = folder.made()


def _same_end(folder: Folder, whole: Whole, code: int, out: str, where: str) -> None:
    assert code == whole.code, f"{where}: exit {code}, not {whole.code}\n{out}"
    assert _rounded(json.loads(out)) == whole.document, where
    assert folder.stored() == whole.stored, where
    assert folder.text("candidates.json") == whole.candidates, where
    assert folder.text("proposals.jsonl") == whole.proposals, where


@pytest.fixture(scope="module")
def wholes(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Whole]:
    made = {}
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sys, "path", list(sys.path))
        for strategy in STRATEGIES:
            folder = Folder(tmp_path_factory.mktemp("whole") / "project", strategy, patch)
            made[strategy] = Whole(folder)
    return made


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_the_hunt_left_to_run_searches_shrinks_and_finds(wholes: dict[str, Whole], strategy: str) -> None:
    """What the stops below are held to: a hunt that ran each stage, and found its candidate."""
    whole = wholes[strategy]
    assert whole.code == 0 and whole.document["verdict"] == "found"
    assert whole.document["candidates"][0]["condition"] == "tool:lookup_order#1=error"
    assert {"h-control", "h-search"} <= set(whole.stored)
    if strategy == "random":
        assert whole.stored["h-shrink"], "random draws pairs, so a candidate is shrunk"
    assert whole.runs == sum(len(rows) for rows in whole.stored.values())


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_stopped_by_ctrl_c_at_any_run_and_taken_up_it_ends_as_the_hunt_left_to_run(
        wholes: dict[str, Whole], strategy: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    whole = wholes[strategy]
    for at in range(1, whole.runs + 1):
        folder = Folder(tmp_path / f"at-{at}", strategy, monkeypatch)
        with _stopping(monkeypatch, at, _ctrl_c):
            code, out = folder.new()
        assert code == 130, f"run {at}: {out}"
        kept = folder.made()
        assert kept == at - 1

        code, out = folder.again()
        _same_end(folder, whole, code, out, f"stopped at run {at}")
        assert folder.made() == whole.runs, f"stopped at run {at}: a stored run was made again"


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_killed_after_any_run_and_before_it_was_stored_it_ends_as_the_hunt_left_to_run(
        wholes: dict[str, Whole], strategy: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    whole = wholes[strategy]
    for at in range(1, whole.runs + 1):
        folder = Folder(tmp_path / f"at-{at}", strategy, monkeypatch)
        with _stopping(monkeypatch, at, _killed_before_stored), pytest.raises(Killed):
            folder.new()
        assert folder.made() == at

        code, out = folder.again()
        _same_end(folder, whole, code, out, f"killed at run {at}")
        assert folder.made() == whole.runs + 1, f"killed at run {at}: only the run never stored is made again"


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_killed_after_its_last_run_before_its_candidates_were_written_it_writes_them_and_runs_nothing(
        wholes: dict[str, Whole], strategy: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import poisson_break.confirm as confirm_module

    whole = wholes[strategy]
    folder = Folder(tmp_path / "project", strategy, monkeypatch)

    def killed(*_args: Any, **_kwargs: Any) -> None:
        raise Killed

    with monkeypatch.context() as patch:
        patch.setattr(confirm_module, "write_candidates", killed)
        with pytest.raises(Killed):
            folder.new()
    assert folder.made() == whole.runs and folder.text("candidates.json") is None

    code, out = folder.again()
    _same_end(folder, whole, code, out, "killed before the candidates were written")
    assert folder.made() == whole.runs


#: What a kill leaves of a run that was being made in the store: its folder, or that and a manifest half written.
LEFT = {"its folder alone": (), "its folder and a manifest half written": ("manifest.json.tmp",)}


@contextlib.contextmanager
def _killed_making(monkeypatch: pytest.MonkeyPatch, folder: Folder, run_id: str, also: tuple[str, ...]) -> Iterator[None]:
    """The store makes a run's folder and then writes its manifest. The process is killed between the two as this run
    is made: its folder is there, with no row and no manifest."""
    from poisson_prove.store import Store

    make = Store.create_run

    def killed(self: Any, manifest: Any, **more: Any) -> None:
        make(self, manifest, **more)
        if manifest.run_id == run_id:
            left = folder.hunt / "store" / run_id
            (left / "manifest.json").unlink()
            for name in also:
                (left / name).write_text('{"run_id": "h-', encoding="utf-8")
            raise Killed

    with monkeypatch.context() as patch:
        patch.setattr(Store, "create_run", killed)
        yield


@pytest.mark.parametrize("also", LEFT.values(), ids=LEFT.keys())
@pytest.mark.parametrize("strategy", ["screen", "random"])
def test_killed_as_any_of_its_runs_was_being_made_in_the_store_it_ends_as_the_hunt_left_to_run(
        wholes: dict[str, Whole], strategy: str, also: tuple[str, ...], tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch) -> None:
    whole = wholes[strategy]
    assert {"h-control", "h-search"} <= set(whole.stored)
    for run_id in whole.stored:
        folder = Folder(tmp_path / run_id, strategy, monkeypatch)
        with _killed_making(monkeypatch, folder, run_id, also), pytest.raises(Killed):
            folder.new()
        assert run_id not in folder.stored()

        code, out = folder.again()
        _same_end(folder, whole, code, out, f"killed as {run_id} was made")
        assert folder.made() == whole.runs, f"killed as {run_id} was made: a stored run was made again"


@pytest.mark.parametrize("also", LEFT.values(), ids=LEFT.keys())
def test_confirm_and_recheck_killed_as_a_run_was_being_made_in_the_store_go_on_to_the_same_end(
        also: tuple[str, ...], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The stages after the hunt make their runs the same way. Each of them, killed as any run of its own was made and
    asked again, ends with the rows, the document and the exit code of the stage left to run, and makes no run twice."""
    def stage(folder: Folder, word: str) -> tuple[int, Any]:
        code, out = folder.run(word, "--yes", "--json")
        for root in (folder.root.resolve(), folder.root):  # a document names its store by its path
            out = out.replace(str(root), "ROOT")
        return code, _rounded(json.loads(out))

    whole = Folder(tmp_path / "whole", "screen", monkeypatch)
    assert whole.new()[0] == 0
    ends, makes = {}, {}
    for word in ("confirm", "recheck"):
        before = set(whole.stored())
        ends[word] = (*stage(whole, word), whole.stored(), whole.made())
        makes[word] = sorted(set(whole.stored()) - before)
    assert len(makes["confirm"]) >= 2 and makes["recheck"], makes

    for word in ("confirm", "recheck"):
        for run_id in makes[word]:
            folder = Folder(tmp_path / f"{word}-{run_id}", "screen", monkeypatch)
            assert folder.new()[0] == 0
            if word == "recheck":
                assert stage(folder, "confirm") == ends["confirm"][:2]
            with _killed_making(monkeypatch, folder, run_id, also), pytest.raises(Killed):
                folder.run(word, "--yes", "--json")
            assert run_id not in folder.stored()
            assert (*stage(folder, word), folder.stored(), folder.made()) == ends[word], f"{word}, killed as {run_id} was made"


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_stopped_by_its_dollar_cap_at_every_run_in_turn_it_ends_as_the_hunt_left_to_run(
        wholes: dict[str, Whole], strategy: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """One stop after another: each opening is let make one run more than the last, and stops at the next."""
    whole = wholes[strategy]
    folder = Folder(tmp_path / "project", strategy, monkeypatch)
    folder.cap(PRICE * 1.5)
    code, out = folder.new()
    for at in range(2, whole.runs + 1):
        assert code == 3 and json.loads(out)["reason"] == "dollars", f"before run {at}: {out}"
        assert folder.made() == at - 1, f"before run {at}: a stored run was made again, or none was made"
        folder.cap(PRICE * (at + 0.5))
        code, out = folder.again()
    _same_end(folder, whole, code, out, "stopped at every run in turn")
    assert folder.made() == whole.runs


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_a_finished_hunt_taken_up_again_runs_nothing_and_prints_what_it_found(
        wholes: dict[str, Whole], strategy: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    whole = wholes[strategy]
    folder = Folder(tmp_path / "project", strategy, monkeypatch)
    folder.new()
    written = (folder.hunt / "candidates.json").stat().st_mtime_ns

    for _ in range(2):
        code, out = folder.again()
        _same_end(folder, whole, code, out, "taken up when finished")
        assert folder.made() == whole.runs
        assert (folder.hunt / "candidates.json").stat().st_mtime_ns == written, "candidates.json is left as it was"


def test_a_finished_hunt_taken_up_again_prints_the_same_text(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = Folder(tmp_path / "project", "screen", monkeypatch)
    first = folder.run("hunt", "--yes", "--name", NAME)
    again = folder.run("hunt", "--hunt", NAME, "--yes")
    assert first[0] == again[0] == 0
    assert _result(first[1])[0].startswith("found")
    assert _result(first[1]) == _result(again[1])


def _result(text: str) -> list[str]:
    """What a hunt printed from its verdict's line on, without the plan above it, whose `left` row a hunt taken up adds."""
    lines = text.splitlines()
    return lines[next(place for place, line in enumerate(lines) if line.startswith(("found", "nothing found"))):]


# ---------------------------------------------------------------------------
# taken up under more runs, and a strategy Break cannot put back as it was
# ---------------------------------------------------------------------------


def test_a_hunt_that_used_its_runs_taken_up_with_more_goes_on_to_where_a_hunt_made_with_them_ends(
        wholes: dict[str, Whole], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Under 10 runs the search has room for two conditions, and the one that fails is not among them. With 60, the hunt
    goes on, and ends as the hunt made with 60 ended: the settings handed in apply from then on."""
    folder = Folder(tmp_path / "project", "screen", monkeypatch)
    folder.cap(100.0, runs=10)
    code, out = folder.new()
    assert code == 0 and json.loads(out)["verdict"] == "nothing found"
    assert json.loads(out)["search"] == {"runs": 4, "conditions": 2}

    folder.cap(100.0, runs=60)
    code, out = folder.again()
    _same_end(folder, wholes["screen"], code, out, "taken up with more runs")
    assert folder.made() == wholes["screen"].runs


@pytest.mark.parametrize("runs", [20, 26, 32])
def test_random_taken_up_with_more_runs_goes_on_and_keeps_every_run_it_logged(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, runs: int) -> None:
    """`random` draws by its budget, so under more runs it proposes otherwise from its first batch, and its end is not
    promised to be the end of a hunt made with them. What is, for a hunt that found nothing: it goes on searching, every
    proposal its log lists has its runs, no stored run is made again, and the result counts every run stored."""
    from poisson_break.changes import name
    from poisson_break.search import read_log

    folder = Folder(tmp_path / "project", "random", monkeypatch, weak_to="a fault that is off")
    folder.cap(100.0, runs=runs)
    code, out = folder.new()
    assert code == 0 and json.loads(out)["verdict"] == "nothing found", out
    before = json.loads(out)["search"]["runs"]

    folder.cap(100.0, runs=60)
    code, out = folder.again()
    document = json.loads(out)
    stored = folder.stored()
    assert code == 0, out
    assert folder.made() == sum(len(rows) for rows in stored.values()), "no stored run was made again"
    held = {(row[1], row[0]) for row in stored["h-search"]}
    for entry in read_log(folder.hunt / "proposals.jsonl"):
        if entry.state == "run":
            assert {(name(entry.condition), case) for case in entry.cases} <= held
    assert document["search"]["runs"] == len(stored["h-search"]) > before, "it went on searching"


def test_a_hunt_whose_candidates_a_confirm_stage_fixed_prints_what_it_found_under_more_runs(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Its candidates cannot be written again, so a hunt with a confirm stage on disk, taken up under settings that would
    search further, makes no run and leaves every file as it was: it prints what it found, as it does taken up as it
    was."""
    folder = Folder(tmp_path / "project", "screen", monkeypatch, weak_to="timeout")
    folder.cap(100.0, runs=10)
    code, out = folder.new()
    assert code == 0 and json.loads(out)["candidates"][0]["condition"] == "tool:lookup_order#1=timeout"
    assert folder.run("confirm", "--yes", "--json")[0] == 0
    made = folder.made()
    files = {path: path.read_bytes() for path in folder.hunt.rglob("*") if path.is_file()}

    code, again = folder.again()
    assert code == 0 and _rounded(json.loads(again))["candidates"] == _rounded(json.loads(out))["candidates"]

    folder.cap(100.0, runs=60)
    code, more = folder.again()
    assert code == 0 and _rounded(json.loads(more)) == _rounded(json.loads(again)), more
    assert folder.made() == made, "nothing was run"
    assert {path: path.read_bytes() for path in folder.hunt.rglob("*") if path.is_file()} == files


def test_a_strategy_with_draws_of_its_own_taken_up_runs_every_proposal_logged_and_counts_every_stored_run(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """What is promised for a strategy whose proposals Break cannot put back as they were: every proposal its log lists
    has its runs, no stored run is made again, and the result counts every run stored. Not promised: the end the same
    hunt left to run would have reached, since the strategy proposes otherwise each time."""
    strategy = "tests.strategies:OwnDraws"
    for at in range(7, 19):
        folder = Folder(tmp_path / f"at-{at}", strategy, monkeypatch)
        with _stopping(monkeypatch, at, _ctrl_c):
            assert folder.new()[0] == 130
        code, out = folder.again()
        document = json.loads(out)
        stored = folder.stored()
        assert code == 0, out
        assert folder.made() == sum(len(rows) for rows in stored.values()), "no stored run was made again"
        held = {(row[1], row[0]) for row in stored["h-search"]}
        from poisson_break.search import read_log

        for entry in read_log(folder.hunt / "proposals.jsonl"):
            if entry.state == "run":
                from poisson_break.changes import name

                assert {(name(entry.condition), case) for case in entry.cases} <= held, f"stopped at run {at}"
        assert document["search"]["runs"] == len(stored["h-search"])
        assert document["verdict"] == "found"
        assert document["candidates"][0]["condition"] == "tool:lookup_order#1=error"
