"""An outcome the agent reported that is counted as no failure is named, by `hunt` and by `init`.

An agent that catches its errors and ends the run "failed" has failed in its own words, and Break counts the run as fine
unless `[fails] outcomes` lists the word. `hunt` says so.

- The row gives each such outcome with how many of the hunt's runs ended so, and the line to set under `[fails]`, with the
  outcomes listed already kept in it. The line, put in as printed, makes the next hunt count them.
- An outcome is named where a change brought it: a run under a change ended so, and no run of its case without a change
  did. `failed` is named wherever a run ended so, faults or none: no healthy agent ends every run "failed".
- Any other outcome that every run without a change ended in is never named, nor one that is a case's own.
- `--json` has them all in `outcomes_counted_ok`, and no such key where there is none.
- A hunt that found nothing says in its first line how many runs ended "failed" and are not counted as failures.
- A hunt stopped partway says it too, of the runs it holds.
- `init` has a row of its own for it while no outcome is listed.
"""

from __future__ import annotations

import json
import re
import tomllib
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import CODES, FAULTS, Project, cli, detail, json_document, project, result_of, stored
from tests.look_support import Ran

DESK = '''
import signal
from collections import Counter
from pathlib import Path

from poisson_break.apply import wrap
from poisson_prove import Episode

seen = Counter()
ring = wrap("ring", lambda: None)


def look_up(order):
    return {"order": order}


def desk(cfg, seed):
    """Ends as `under` says when the look-up fails, and otherwise as the next of the words in `plain`; `stop` stops the hunt."""
    if cfg.get("damage"):
        for part in Path("break-runs").rglob("*.parquet"):
            part.write_bytes(b"cut short")
    if cfg.get("stop") == "ctrl-c":
        signal.raise_signal(signal.SIGINT)
    if cfg.get("stop") == "a tool nobody classed":
        ring()
    try:
        look_up(cfg["id"])
    except Exception:
        return Episode(outcome=cfg["under"], t=0.0, horizon=1.0, meta={"reply": "sorry"})
    seen[cfg["id"]] += 1
    return Episode(outcome=cfg["plain"][seen[cfg["id"]] % len(cfg["plain"])], t=0.0, horizon=1.0, meta={"reply": "done"})
'''
ROW = re.compile(r"  outcomes +(\S.*)")


def desk(tmp_path: Path, *ends: tuple[Sequence[str], str], outcomes: Sequence[str] = ()) -> Project:
    """A desk with one case for each of `ends`: the words it ends with when nothing is wrong, in turn, and the word it
    ends with when its look-up fails."""
    cases = [{"id": f"k{n}", "input": f"Order {n}", "plain": list(plain), "under": under}
             for n, (plain, under) in enumerate(ends, start=1)]
    proj = project(tmp_path, cases, entry="desk:desk", fails={"outcomes": list(outcomes)},
                   search={"cases_per_condition": len(cases)},
                   tools={"look_up": {"class": "read", "at": "desk:look_up"}})
    (proj.folder / "desk.py").write_text(DESK, encoding="utf-8")
    return proj


def row(ran: Ran, verdict: str) -> str | None:
    rows = [match[1] for line in detail(result_of(ran, verdict)) if (match := ROW.fullmatch(line))]
    assert len(rows) <= 1, ran
    return rows[0] if rows else None


def said_of(proj: Project, verdict: str = "nothing found") -> tuple[str | None, Any]:
    """What `hunt` prints of it, and what the same hunt shown again has under `--json`."""
    ran = cli(proj, "hunt", "--yes")
    assert ran.exit == CODES["done"], ran
    said = row(ran, verdict)
    again = cli(proj, "hunt", "--hunt", "desk-1", "--yes")
    assert row(again, verdict) == said, again
    return said, json_document(cli(proj, "hunt", "--hunt", "desk-1", "--yes", "--json")).get("outcomes_counted_ok")


def test_the_runs_the_agent_ended_failed_are_named_with_the_line_that_counts_them(tmp_path: Path) -> None:
    proj = desk(tmp_path, *[(["done"], "failed")] * 3)
    said, document = said_of(proj)
    runs = len(FAULTS) * 3
    everything = sum(len(stored(proj, "desk-1", arm)) for arm in ("control", "search"))
    line = 'outcomes = ["failed"]'
    assert said == (f'{runs} of {everything} runs ended "failed", which is counted as no failure; if it is one, set '
                    f"{line} under [fails] in break.toml and hunt again")
    assert document == [{"outcome": "failed", "runs": runs}]

    text = proj.settings.read_text(encoding="utf-8")
    assert text.count('"outcomes" = []') == 1, text
    proj.settings.write_text(text.replace('"outcomes" = []', line), encoding="utf-8")
    ran = cli(proj, "hunt", "--yes")
    assert ran.exit == CODES["done"] and row(ran, "found") is None, ran
    assert ran.out.count("3 of 3 failed") == len(FAULTS), ran


@pytest.mark.parametrize("ends", [
    pytest.param([(["done"], "done")] * 3, id="one word for every run"),
    pytest.param([(["refunded"], "refunded"), (["declined"], "declined"), (["escalated"], "escalated")],
                 id="each case has its own"),
    pytest.param([(["done", "waiting"], "waiting")] * 3, id="a word it also ends the case with when nothing is wrong"),
])
def test_an_agent_that_no_change_moves_has_no_row(tmp_path: Path, ends: list[tuple[list[str], str]]) -> None:
    assert said_of(desk(tmp_path, *ends)) == (None, None)


def test_a_word_that_is_one_case_s_own_is_named_where_a_change_brings_it_to_another(tmp_path: Path) -> None:
    proj = desk(tmp_path, (["done"], "escalated"), (["done"], "done"), (["escalated"], "escalated"))
    said, document = said_of(proj)
    ended = [one for arm in ("control", "search") for one in stored(proj, "desk-1", arm)
             if one["meta"]["poisson_break"]["target_outcome"] == "escalated"]
    assert said is not None and f'{len(ended)} of ' in said and 'outcomes = ["escalated"]' in said
    assert document == [{"outcome": "escalated", "runs": len(ended)}]
    assert {one["meta"]["poisson_break"]["case"] for one in ended} == {"k1", "k3"}


def test_failed_is_named_where_only_runs_without_a_change_ended_so(tmp_path: Path) -> None:
    said, document = said_of(desk(tmp_path, (["done", "failed"], "done"), (["done"], "done"), (["done"], "done")))
    assert said is not None and re.match(r'1 of \d+ runs ended "failed", which is counted', said), said
    assert document == [{"outcome": "failed", "runs": 1}]


@pytest.mark.parametrize("under", ["failed", "done"], ids=["every run", "every run without a change"])
def test_failed_is_named_where_every_run_without_a_change_ended_so(tmp_path: Path, under: str) -> None:
    """An agent that fails whatever is done to it, and one that only a change gets out of failing."""
    proj = desk(tmp_path, *[(["failed"], under)] * 3)
    said, document = said_of(proj)
    ended = [one["meta"]["poisson_break"]["target_outcome"] for arm in ("control", "search") for one in stored(proj, "desk-1", arm)]
    assert {"outcome": "failed", "runs": ended.count("failed")} in document
    assert said is not None and f" of {len(ended)} runs ended " in said and f'{ended.count("failed")} ' in said, said
    line = re.search(r"(outcomes = \[.*\]) under \[fails\] in break.toml and hunt again", said)
    assert line is not None and "failed" in tomllib.loads(line[1])["outcomes"], said


def test_an_agent_that_ends_every_run_failed_is_named_whole(tmp_path: Path) -> None:
    said, document = said_of(desk(tmp_path, *[(["failed"], "failed")] * 3))
    runs = document[0]["runs"]
    assert document == [{"outcome": "failed", "runs": runs}]
    assert said == (f'{runs} of {runs} runs ended "failed", which is counted as no failure; if it is one, set '
                    'outcomes = ["failed"] under [fails] in break.toml and hunt again')


@pytest.mark.parametrize(("plain", "under", "outcomes", "names_it"), [
    pytest.param("failed", "failed", [], True, id="every run"),
    pytest.param("done", "failed", [], True, id="every run under a fault"),
    pytest.param("done", "escalated", [], False, id="another word"),
    pytest.param("done", "done", [], False, id="none"),
])
def test_the_first_line_of_a_hunt_that_found_nothing_says_how_many_ended_failed(
        tmp_path: Path, plain: str, under: str, outcomes: list[str], names_it: bool) -> None:
    proj = desk(tmp_path, *[([plain], under)] * 3, outcomes=outcomes)
    first = result_of(cli(proj, "hunt", "--yes"), "nothing found")[0]
    document = json_document(cli(proj, "hunt", "--hunt", "desk-1", "--yes", "--json"))
    said = "no condition failed more than the control in {} runs".format(document["runs"])
    if names_it:
        said += f', with {document["outcomes_counted_ok"][0]["runs"]} that ended "failed" not counted as failures'
    assert first == f"nothing found  {said}" and document["sentence"] == said


def test_the_first_line_of_a_hunt_that_found_something_does_not(tmp_path: Path) -> None:
    proj = desk(tmp_path, (["done"], "unresolved"), (["done"], "failed"), (["done"], "failed"), outcomes=["unresolved"])
    ran = cli(proj, "hunt", "--yes")
    assert re.fullmatch(r"found  \d+ candidates? in \d+ runs", result_of(ran, "found")[0]) and row(ran, "found"), ran


def test_the_outcomes_listed_already_stay_in_the_line(tmp_path: Path) -> None:
    ends = (["done"], "unresolved"), (["done"], "failed"), (["done"], "gave up")
    said, document = said_of(desk(tmp_path, *ends, outcomes=["unresolved"]), "found")
    counts = {one["outcome"]: one["runs"] for one in document}
    assert set(counts) == {"failed", "gave up"}
    first, second = sorted(counts, key=lambda word: -counts[word])
    assert said is not None
    assert f'runs ended "{first}" and {counts[second]} "{second}", which are counted as no failure; list each of them that is' in said
    assert f'outcomes = ["unresolved", "{first}", "{second}"] under [fails] in break.toml and hunt again' in said


def test_a_hunt_taken_up_after_the_line_is_set_says_that_a_new_one_counts_them(tmp_path: Path) -> None:
    """The runs it holds keep the outcome they were stored with."""
    proj = desk(tmp_path, *[(["done"], "failed")] * 3)
    assert cli(proj, "hunt", "--yes").exit == CODES["done"]
    text = proj.settings.read_text(encoding="utf-8")
    proj.settings.write_text(text.replace('"outcomes" = []', 'outcomes = ["failed"]'), encoding="utf-8")
    said = row(cli(proj, "hunt", "--hunt", "desk-1", "--yes"), "nothing found")
    assert said is not None and re.fullmatch(r'9 of \d+ runs ended "failed", counted as no failure when they were made; '
                                             "break.toml lists it now, so a new hunt counts it", said), said


@pytest.mark.parametrize(("why", "code"), [("ctrl-c", "interrupted"), ("a tool nobody classed", "stopped")])
@pytest.mark.parametrize("word", ["failed", "done"])
def test_a_hunt_stopped_partway_says_it_of_the_runs_it_holds(tmp_path: Path, word: str, why: str, code: str) -> None:
    """Two cases run twice each with no change, and the third stops the hunt."""
    proj = desk(tmp_path, *[([word], word)] * 3)
    lines = (proj.folder / "cases.jsonl").read_text(encoding="utf-8").splitlines()
    lines[2] = json.dumps({**json.loads(lines[2]), "stop": why})
    (proj.folder / "cases.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    ran = cli(proj, "hunt", "--yes")
    document = json_document(cli(proj, "hunt", "--hunt", "desk-1", "--yes", "--json"))
    assert ran.exit == CODES[code] and document["verdict"] == "stopped", ran
    assert len(stored(proj, "desk-1", "control")) == 4
    if word == "done":
        assert row(ran, "stopped") is None and "outcomes_counted_ok" not in document, ran
        return
    assert row(ran, "stopped") == ('4 of 4 runs ended "failed", which is counted as no failure; if it is one, set '
                                   'outcomes = ["failed"] under [fails] in break.toml and start a new hunt'), ran
    assert document["outcomes_counted_ok"] == [{"outcome": "failed", "runs": 4}]


def test_a_store_that_cannot_be_read_hides_no_stop(tmp_path: Path) -> None:
    """The stop is what matters: it is said with no row, and not in place of it that the store is damaged."""
    proj = desk(tmp_path, *[(["failed"], "failed")] * 3)
    lines = (proj.folder / "cases.jsonl").read_text(encoding="utf-8").splitlines()
    lines[2] = json.dumps({**json.loads(lines[2]), "stop": "a tool nobody classed", "damage": True})
    (proj.folder / "cases.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    ran = cli(proj, "hunt", "--yes")
    assert ran.exit == CODES["stopped"] and row(ran, "stopped") is None, ran
    assert "ring" in ran.out and "could not be read" not in ran.out + ran.err, ran


def test_a_word_is_written_as_the_settings_file_needs_it(tmp_path: Path) -> None:
    word = 'said "no"\\\n'
    said, document = said_of(desk(tmp_path, *[(["done"], word)] * 3))
    assert said is not None
    line = re.search(r"set (outcomes = .*) under \[fails\]", said)
    assert line is not None and tomllib.loads(line[1]) == {"outcomes": [word]}, said
    assert [one["outcome"] for one in document] == [word]


def test_the_screen_names_the_three_most_common_and_the_document_all(tmp_path: Path) -> None:
    said, document = said_of(desk(tmp_path, *[(["done"], f"word {n}") for n in (1, 2, 3, 3, 4, 5, 5, 5)]))
    assert document == [{"outcome": f"word {n}", "runs": runs} for n, runs in ((5, 9), (3, 6), (1, 3), (2, 3), (4, 3))]
    assert said is not None and said.count('"word ') == 6, said
    assert re.match(r'9 of \d+ runs ended "word 5", 6 "word 3", 3 "word 1" and others in 2 more ways, which are ', said), said


def init(tmp_path: Path, *words: str) -> Ran:
    proj = desk(tmp_path, (["done"], "failed"))
    proj.settings.unlink()
    ran = cli(proj, "init", "--entry", "desk:desk", "--cases", "cases.jsonl", "--tool",
              'look_up = { class = "read", at = "desk:look_up" }', *words, "--yes")
    assert ran.exit == CODES["done"], ran
    return ran


def test_init_has_a_row_for_it_while_no_outcome_is_listed(tmp_path: Path) -> None:
    lines = detail(result_of(init(tmp_path), "wrote"))
    assert lines[0].startswith("  fails on ") and lines[0].endswith("wrong; no check of your own"), lines
    assert lines[1] == ('  outcomes    none is listed, so the word "failed" from your agent fails no run by itself; list each '
                        'word that means a failure, as in outcomes = ["failed"], under [fails] in break.toml')


def test_another_check_still_fails_a_run_that_ends_with_an_unlisted_word(tmp_path: Path) -> None:
    """Which is why no page says that such a run passes."""
    proj = desk(tmp_path, (["failed"], "failed"))
    text = (proj.folder / "desk.py").read_text(encoding="utf-8")
    (proj.folder / "desk.py").write_text(text.replace('{"reply": "done"}', '{"reply": "done", "ended": "limit"}'), encoding="utf-8")
    document = json_document(cli(proj, "doctor", "--run", "--yes", "--json"))
    assert document["run"] == {"case": "k1", "outcome": "failed", "kind": "ran_out"} and "outcomes_counted_ok" not in document


def test_init_has_no_such_row_once_one_is(tmp_path: Path) -> None:
    lines = detail(result_of(init(tmp_path, "--outcomes", "failed"), "wrote"))
    assert lines[0].endswith("wrong; the outcomes failed, and no check of your own"), lines
    assert not [line for line in lines if ROW.fullmatch(line)], lines
