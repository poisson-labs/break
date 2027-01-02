"""What the landing counts add to a hunt's screens and documents is all that changed in them.

`tests/before_landing_counts.json` holds what Break 0.3.11 printed for the commands of `walk`, each in words and as a
document, on one scripted hunt with runs that were not counted; what it printed for `recheck --fixed` on the same hunt
and agent; and the keys it wrote into the finding files, the stored records and `hunt.json`. The folder is written as
`<folder>`, the seconds a run took as `<n>`, and a long fraction to six figures. What is held:

- every key and value a document had is what it was, and the new keys are the ones listed here and no others;
- every line a screen had is what it was, and in its place among the rest, and each number a new line prints is its key;
- but for what `hunt` has said since of the run that was not counted, which is listed here;
- `recheck --fixed` prints what it printed, to the byte;
- no key is added to a file the hunt keeps;
- nothing is said of what the agent was given or saw, which this way in does not record, and no line gives a reason for
  a change that did not land or takes it for a fix.
"""

from __future__ import annotations

import json
import re
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import Project, json_document, store_runs, stored
from tests.landing_support import FIRST, HUNT, SECOND, TWO, counts, desk_project, line_of, play, said_notes
from tests.look_support import Ran, strip
from tests.test_commands_recheck_unchanged import written

RECORDED = Path(__file__).with_name("before_landing_counts.json")

HUNTED = (["oi."] * 6, ["ioox"] * 3, ["ox"] * 2 + ["o?"], ["ioox"] * 3, ["i."] * 3, ["oo."] * 3)
CONFIRMED = (["oi."] * 9, ["ox"] * 9, ["ioox"] * 8 + ["io?"], ["ox"] * 9, ["ioox"] * 7 + ["ix", "io?"])
RECHECKED = (["o."] * 9, ["io."] * 8 + ["io?"])
#: The gate runs each finding with its change, and every order with none, five times each.
GATED = (["io."] * 45,)

#: The commands of one hunt, in this order, each with the runs it makes in words and then as a document. A stage that is
#: finished is read back and makes none.
COMMANDS: Mapping[str, tuple[tuple[str, ...], tuple[Any, ...], tuple[str, ...], tuple[Any, ...]]] = {
    "hunt": (("hunt", "--yes", "--name", HUNT), HUNTED, ("hunt", "--yes", "--hunt", HUNT, "--json"), ()),
    "confirm": (("confirm", "--yes"), CONFIRMED, ("confirm", "--json"), ()),
    "recheck": (("recheck", "--yes"), RECHECKED, ("recheck", "--yes", "--json"), RECHECKED),
    "replay": (("replay", "2"), (["iox"],), ("replay", "2", "--json"), (["iox"],)),
    "recheck --fixed": (("recheck", "--yes", "--fixed"), GATED, ("recheck", "--yes", "--fixed", "--json"), GATED),
}
OURS = ("hunt", "confirm", "recheck", "replay")

#: The keys each document gains: its own, and those of each candidate or finding in it.
GAINED: Mapping[str, tuple[set[str], set[str]]] = {
    "hunt": ({"not_counted"}, {"landing"}), "confirm": ({"notes"}, {"landing"}),
    "recheck": ({"notes"}, {"landing_before", "landing_now"}), "replay": ({"landing"}, set())}

#: What `hunt` says of the run that was not counted, in the place of the line it had, each as its words.
LOST = ", 1 of them not counted"
SINCE: Mapping[str, tuple[str, ...]] = {
    "found 2 candidates in 21 runs": (f"found 2 candidates in 21 runs{LOST}",),
    "search 6 runs · 2 conditions tried on 3 cases each": (
        "search 6 runs · 1 not counted · 2 conditions tried, 1 on 3 cases each and 1 on 2 cases each",
        "not counted 1 run: Break, a stand-in or your check failed in it",
        f"{FIRST} 1 of 3 runs in the search stage: the target handed back a str, and a Prove target hands back an Episode"),
    f"1 {FIRST} 2 of 3 failed failed": (f"1 {FIRST} 2 of 2 failed · 1 not counted failed",)}


def keys(value: Any, at: str = "") -> set[str]:
    """Every key of a value, by its path in it."""
    if isinstance(value, Mapping):
        return {f"{at}.{key}" for key in value}.union(*(keys(held, f"{at}.{key}") for key, held in value.items()))
    if isinstance(value, list | tuple):
        return set().union(*(keys(held, f"{at}[]") for held in value))
    return set()


def kept_keys(proj: Project) -> dict[str, list[str]]:
    """The keys of what the hunt keeps: of its `hunt.json`, of its finding files, and of every stored record."""
    hunt = proj.hunt(HUNT)
    records = [row["meta"] for run in store_runs(proj, HUNT) for row in stored(proj, HUNT, run.removeprefix(f"{HUNT}-"))]
    findings = [tomllib.loads(path.read_text(encoding="utf-8")) for path in sorted((hunt / "findings").glob("*.toml"))]
    assert len(findings) == 2 and len(records) > 100
    return {"hunt.json": sorted(keys(json.loads((hunt / "hunt.json").read_text(encoding="utf-8")))),
            "findings": sorted(set().union(*map(keys, findings))), "records": sorted(set().union(*map(keys, records)))}


def walk(folder: Path) -> tuple[Project, dict[str, tuple[Ran, Ran]]]:
    """The hunt, and what each command printed on it: in words, and as a document."""
    proj = desk_project(folder, orders=3, repeats=3, search={
        "strategy": "tests.landing_targets:Listed", "control_repeats": 2, "cases_per_condition": 3})
    proj.env["BREAK_TEST_PROPOSES"] = f"{TWO}\n{FIRST}"
    return proj, {name: (play(proj, words, *runs), play(proj, again, *more))
                  for name, (words, runs, again, more) in COMMANDS.items()}


def recorded(folder: Path) -> dict[str, Any]:
    """The walk as the file beside this one holds it."""
    proj, said = walk(folder)
    return {"said": {name: [{"exit": ran.exit, "out": written(ran.out, proj).splitlines(),
                             "err": written(ran.err, proj).splitlines()} for ran in both]
                     for name, both in said.items()}, "keys": kept_keys(proj)}


@pytest.fixture(scope="module")
def walked(tmp_path_factory: pytest.TempPathFactory) -> tuple[Project, dict[str, tuple[Ran, Ran]]]:
    return walk(tmp_path_factory.mktemp("documents"))


@pytest.fixture(scope="module")
def before() -> dict[str, Any]:
    return dict(json.loads(RECORDED.read_text(encoding="utf-8")))


def entries(document: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The candidates of a document, or its findings where each is an entry of its own."""
    listed = document.get("candidates") or document.get("findings") or []
    return [one for one in listed if isinstance(one, dict)]


@pytest.mark.parametrize("name", OURS)
def test_a_document_is_what_it_was_with_the_new_keys_and_no_others(
        walked: tuple[Project, dict[str, tuple[Ran, Ran]]], before: dict[str, Any], name: str) -> None:
    proj, said = walked
    ran = said[name][1]
    was = before["said"][name][1]
    document, held = json.loads(written(ran.out, proj)), json.loads("\n".join(was["out"]))
    own, each = GAINED[name]
    if name == "hunt":
        assert [one.pop("not_counted", 0) for one in entries(document)] == [1, 0]
        held["sentence"] += LOST
    assert set(document) - set(held) == own and len(entries(document)) == len(entries(held))
    assert [set(new) - set(old) for new, old in zip(entries(document), entries(held), strict=True)] == [each] * len(
        entries(held))
    for key in own:
        del document[key]
    for one in entries(document):
        for key in each:
            del one[key]
    assert (ran.exit, document) == (was["exit"], held)


def test_each_number_a_line_prints_is_its_key_and_the_stores_count(
        walked: tuple[Project, dict[str, tuple[Ran, Ran]]]) -> None:
    """The arms of the pair hold a run that was not counted, which is in the `failed` column's number of runs in `hunt`
    and in no number of these."""
    proj, said = walked
    hunted, confirmed, rechecked = (json_document(said[name][1]) for name in ("hunt", "confirm", "recheck"))
    names = [one["condition"] for one in entries(hunted)]
    assert names == [FIRST, TWO] == [one["condition"] for one in entries(confirmed)]
    assert [one["landing"] for one in entries(hunted)] == [counts(proj, "search", FIRST), counts(proj, "shrink", TWO)]
    assert entries(hunted)[0]["landing"]["not_counted"] == 1
    for number, name in enumerate(names, start=1):
        landing = entries(confirmed)[number - 1]["landing"]
        assert landing == counts(proj, f"confirm-{number}", name)
        assert f"  {number}  {line_of(landing)}" in said["confirm"][0].out.splitlines()
        one = entries(rechecked)[number - 1]
        assert (one["landing_before"], one["landing_now"]) == (
            counts(proj, f"reference-{number}", name), counts(proj, f"recheck-2-{number}", name))
        assert f"  {number}  before  {line_of(one['landing_before'])}" in said["recheck"][0].out.splitlines()
        assert f"     now     {line_of(one['landing_now'])}" in said["recheck"][0].out.splitlines()
    assert entries(confirmed)[1]["landing"]["not_counted"] == entries(rechecked)[1]["landing_now"]["not_counted"] == 1


def _less_what_is_new(name: str, lines: list[str]) -> list[str]:
    """A screen's lines less the ones the landing counts add, and less the column of `hunt`."""
    if name == "hunt":
        return [re.sub(r"(  failed) {2,}landed( +)", r"\1\2", re.sub(r"(  \d of \d failed.*)  in \d of \d( +)", r"\1\2", line))
                for line in lines]
    new = re.compile(r" +landed| +when +landed|  \d  (before  )?(together )?in \d.*| +now +(together )?in \d.*"
                     r"|  tool:\S+ (first landed on call \d of \w+|did not land in this run)")
    return [line for line in lines if not new.fullmatch(line)]


@pytest.mark.parametrize("name", OURS)
def test_a_screen_is_what_it_was_with_the_new_lines_among_the_others(
        walked: tuple[Project, dict[str, tuple[Ran, Ran]]], before: dict[str, Any], name: str) -> None:
    proj, said = walked
    ran, was = said[name][0], before["said"][name][0]
    lines, held = written(ran.out, proj).splitlines(), was["out"]
    less = _less_what_is_new(name, lines)
    assert lines != less, f"no new line:\n{ran}"
    if name == "hunt":
        # the column's width is the look's, so a row is compared as its words
        less, held = ([" ".join(line.split()) for line in text] for text in (less, held))
        assert set(SINCE) <= set(held)
        held = [line for was_said in held for line in SINCE.get(was_said, (was_said,))]
    assert (ran.exit, less) == (was["exit"], held)
    kept = [line for line in written(ran.err, proj).splitlines() if "landed" not in line]
    assert kept == was["err"]


def test_the_gate_prints_what_it_printed(
        walked: tuple[Project, dict[str, tuple[Ran, Ran]]], before: dict[str, Any]) -> None:
    """The same hunt and agent without `--fixed` print the counts and a note. The pair's invoice landed in every run and
    its second look-up in none, so the pair landed in none, in the gate's own count too."""
    proj, said = walked
    now = [{"exit": ran.exit, "out": written(ran.out, proj).splitlines(), "err": written(ran.err, proj).splitlines()}
           for ran in said["recheck --fixed"]]
    assert now == before["said"]["recheck --fixed"]
    single, pair = json_document(said["recheck --fixed"][1])["findings"]
    assert (pair["landed"], pair["counted"], single["landed"], single["counted"]) == (0, 15, 15, 15)
    found = counts(proj, "recheck-2-2", TWO)
    assert (found["landed"], found["changes"]) == (0, [
        {"change": "tool:get_invoice#1=error", "landed": 8}, {"change": SECOND, "landed": 0}])
    assert "     now     together in 0 of 8 counted runs · " in said["recheck"][0].out
    assert said_notes(said["recheck"][0]) == [
        f"finding 2 ({TWO}): these changes landed together in 7 counted runs before and in no counted run now, so the "
        "new runs do not show what your agent does when they land together"]


def test_no_key_is_added_to_what_the_hunt_keeps(
        walked: tuple[Project, dict[str, tuple[Ran, Ran]]], before: dict[str, Any]) -> None:
    assert kept_keys(walked[0]) == before["keys"]


@pytest.mark.parametrize("name", OURS)
def test_nothing_is_said_of_what_was_given_or_of_why(
        walked: tuple[Project, dict[str, tuple[Ran, Ran]]], name: str) -> None:
    proj, said = walked
    assert not list(proj.hunts.rglob("wire.jsonl"))
    for ran in said[name]:
        text = strip(ran.out) + strip(ran.err)
        assert not re.search(r"\b(given|seen)\b", text), ran
        for word in ("fixed", "cannot tell", "no longer makes", "coped", "survived", "handled", "Trace compared"):
            assert word not in text, (word, str(ran))
