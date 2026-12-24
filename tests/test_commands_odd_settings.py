"""A setting of one's own whose value holds the join, or whose name holds `=`, through the commands.

`prompt = ["concise + polite"]` and `"a=b" = ["c"]` are lines of `[vary.env]` a hunt takes. Each is one change, named
`env:prompt=concise + polite` and `env:a=b=c`. The agent of `tests/setting_targets.py` fails under exactly that value
of that setting, so a run that failed is a run that was handed it. Held here, for each line:

- `rate` on Break's own mix and on a mix file draws it, hands the agent that setting, counts its runs under its own
  name and prints its rows; a stopped rate is finished; each stored row's condition has its share of the mix;
- a mix file may join it to another change, and the rate's rows show each change of the pair;
- `hunt` finds it, a hunt stopped at any run of its search and taken up ends as the hunt left to run, and `confirm`,
  `findings`, `replay` and `recheck` read the finding made from it.
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import Project, cases, cli, json_document, settings_text
from tests.commands_support import project as plain_project
from tests.rate_support import about, drawn, expected, hunt_file, measured, project, rows, script

ENTRY = "tests.setting_targets:desk"
TABLE = {"prompt": ["concise + polite", "plain"], "a=b": ["c"]}
ODD = {"a value that holds the join": ("prompt", "concise + polite"), "a name that holds =": ("a=b", "c")}
PLAIN = "env:prompt=plain"


def name_of(setting: str, value: str) -> str:
    return f"env:{setting}={value}"


def weak_under(setting: str, value: str, n: int = 2) -> list[dict[str, Any]]:
    return cases(n, fails_under=[[setting, value]])


# ---------------------------------------------------------------------------
# rate
# ---------------------------------------------------------------------------


def _held_to_its_draws(p: Project, name: str) -> None:
    """Every draw ran what the design gives, and the runs that failed are the draws of the one condition."""
    assert about(p)["state"] == "finished" and drawn(p) == expected(p)
    failed = [one["condition"] for one in rows(p) if one["outcome"] == "failed"]
    assert failed and set(failed) == {name}
    assert len(failed) == sum(1 for condition, _ in expected(p) if condition == name)


def _shares(p: Project) -> set[str]:
    from poisson_break.distribution import base_probability

    return {base_probability(one["record"], p.hunt("desk-rate-1")).state for one in rows(p)}


@pytest.mark.parametrize("setting, value", ODD.values(), ids=ODD.keys())
def test_rate_on_breaks_own_mix_draws_the_setting_and_hands_it_to_the_agent(tmp_path: Path, setting: str,
                                                                            value: str) -> None:
    p = project(tmp_path, weak_under(setting, value), weights=None, entry=ENTRY, env=TABLE, draws=60)
    measured(p)
    _held_to_its_draws(p, name_of(setting, value))
    assert _shares(p) == {"in_mix"}
    held = {entry["condition"] for entry in hunt_file(p)["distribution"]["entries"]}
    assert {name_of(*pair) for pair in ODD.values()} | {PLAIN} <= held, "each line is a change of the mix"
    assert measured(p).exit == 0, "shown again in text, with its rows"


@pytest.mark.parametrize("setting, value", ODD.values(), ids=ODD.keys())
def test_rate_on_a_mix_file_that_names_the_setting_draws_it_and_a_stopped_one_is_finished(
        tmp_path: Path, setting: str, value: str) -> None:
    name = name_of(setting, value)
    p = project(tmp_path, weak_under(setting, value), weights={"no change": "2", name: "2", PLAIN: "1"}, entry=ENTRY,
                env=TABLE)
    script(p, stop=[21])
    measured(p, code=130)
    measured(p)
    _held_to_its_draws(p, name)
    assert _shares(p) == {"in_mix"}


def test_a_mix_file_joins_the_setting_to_another_change_and_the_rate_shows_both(tmp_path: Path) -> None:
    pair = "env:prompt=concise + polite + tool:lookup_order#1=error"
    p = project(tmp_path, weak_under("prompt", "concise + polite"), weights={"no change": "1", pair: "3"}, entry=ENTRY,
                env=TABLE)
    ran = measured(p, "--yes", "--json")
    _held_to_its_draws(p, pair)
    (counted,) = [one for one in json_document(ran)["result"]["counts"]["several"] if one["condition"] == pair]
    assert len(counted["landed"]) == 2
    shown = measured(p)
    assert "env:prompt=concise + polite" in str(shown.out) and "tool:lookup_order#1=error" in str(shown.out)


@pytest.mark.parametrize("lines", ['z = ["1", "1 + env:z=1 + input:typos"]', '"a=b" = ["c"]\na = ["b=c"]'],
                         ids=["a value that reads as other changes", "two lines with one name"])
def test_a_table_where_one_name_stands_for_two_conditions_is_refused_before_anything_runs(tmp_path: Path,
                                                                                         lines: str) -> None:
    p = project(tmp_path, weights=None)
    p.settings.write_text(p.settings.read_text(encoding="utf-8") + "\n[vary.env]\n" + lines + "\n", encoding="utf-8")
    for words in (("rate", "--yes"), ("hunt", "--yes"), ("doctor",)):
        ran = cli(p, *words)
        said = str(ran.out) + str(ran.err)
        assert ran.exit != 0 and "vary.env" in said and "Traceback" not in said, ran
    assert not p.runs() and not p.hunts.exists()


# ---------------------------------------------------------------------------
# hunt, and the finding made from it
# ---------------------------------------------------------------------------


class Killed(BaseException):
    pass


@pytest.fixture(autouse=True)
def _own_path(monkeypatch: pytest.MonkeyPatch) -> None:
    """`main` puts the folder it runs in first on the import path: it is put back after each test."""
    monkeypatch.setattr(sys, "path", list(sys.path))


def hunted(tmp_path: Path, setting: str, value: str) -> Project:
    p = plain_project(tmp_path, write=False)
    p.write(settings_text(entry=ENTRY, env=TABLE, search={"strategy": "screen", "cases_per_condition": 2},
                          confirm={"candidates": 1}), weak_under(setting, value, 3))
    return p


def run(p: Project, monkeypatch: pytest.MonkeyPatch, *words: str) -> tuple[int, Any]:
    """The command in this process, and the document it printed."""
    from poisson_break.cli import main

    monkeypatch.chdir(p.folder)
    monkeypatch.setenv("BREAK_TEST_RUNS_LOG", str(p.runs_log))
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main([*words, "--json"], prog="poisson-break")
    text = out.getvalue()
    for root in (p.folder.resolve(), p.folder):
        text = text.replace(str(root), "ROOT")
    return code, json.loads(text) if text.strip() else err.getvalue()


@contextlib.contextmanager
def _ctrl_c_at(monkeypatch: pytest.MonkeyPatch, at: int) -> Iterator[None]:
    import poisson_break.hunt as hunt_module

    made, reached = hunt_module._run_once, [0]

    def counted(*args: Any, **kwargs: Any) -> Any:
        reached[0] += 1
        if reached[0] == at:
            raise KeyboardInterrupt
        return made(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(hunt_module, "_run_once", counted)
        yield


def _kept(p: Project) -> tuple[Any, ...]:
    from poisson_prove.store import Store

    store = Store(p.hunt("h") / "store")
    held = {run_id: sorted((row["meta"]["poisson_break"]["case"], row["meta"]["poisson_break"]["condition"]["name"],
                            json.dumps(row["meta"]["poisson_break"]["condition"]["changes"], sort_keys=True),
                            int(row["seed"]), str(row["outcome"])) for row in store.read(run_id).to_dict("records"))
            for run_id in store.runs()}
    return held, (p.hunt("h") / "proposals.jsonl").read_text(encoding="utf-8")


@pytest.mark.parametrize("setting, value", ODD.values(), ids=ODD.keys())
def test_a_hunt_stopped_at_any_run_of_its_search_and_taken_up_ends_as_the_hunt_left_to_run(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, setting: str, value: str) -> None:
    whole = hunted(tmp_path / "whole", setting, value)
    code, document = run(whole, monkeypatch, "hunt", "--yes", "--name", "h")
    assert code == 0 and document["candidates"][0]["condition"] == name_of(setting, value), document
    end, runs, control = _kept(whole), len(whole.runs()), document["control"]["runs"]
    assert runs > control

    for at in range(control + 1, runs + 1):
        p = hunted(tmp_path / f"at-{at}", setting, value)
        with _ctrl_c_at(monkeypatch, at):
            assert run(p, monkeypatch, "hunt", "--yes", "--name", "h")[0] == 130
        assert run(p, monkeypatch, "hunt", "--hunt", "h", "--yes") == (code, document), f"stopped at run {at}"
        assert _kept(p) == end and len(p.runs()) == runs, f"stopped at run {at}"


@pytest.mark.parametrize("setting, value", ODD.values(), ids=ODD.keys())
def test_the_finding_made_from_it_is_confirmed_listed_replayed_and_rechecked(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, setting: str, value: str) -> None:
    name = name_of(setting, value)
    p = hunted(tmp_path, setting, value)
    assert run(p, monkeypatch, "hunt", "--yes", "--name", "h")[0] == 0
    code, confirmed = run(p, monkeypatch, "confirm", "--yes")
    assert code == 0 and confirmed["verdict"] == "confirmed", confirmed
    code, listed = run(p, monkeypatch, "findings")
    assert code == 0 and [one["condition"] for one in listed["findings"]] == [name], listed
    code, shown = run(p, monkeypatch, "findings", "1")
    assert code == 0 and name in json.dumps(shown), shown
    made = len(p.runs())
    code, replayed = run(p, monkeypatch, "replay", "1")
    assert (code, replayed["verdict"]) == (0, "failed") and len(p.runs()) == made + 1, replayed
    code, rechecked = run(p, monkeypatch, "recheck", "--yes")
    assert code == 0 and rechecked["findings"][0]["condition"] == name, rechecked
