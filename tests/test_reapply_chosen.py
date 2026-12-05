"""Which case and seed a finding is replayed on, read from its file and its hunt's store, with nothing run.

Invariants held here:
- BK18.16  For a finding in its hunt's folder, `chosen(path)` and `chosen(path, case=c)` for each case give the case
           and seed `replay` gives. And by the rule itself, on stores written by hand: the most failed runs wins and
           a tie goes to the finding's order, with the seed of that case's first failed run; with no failed run, the
           first case and its first run's seed; with a case given, that case's first run's seed even when it passed
           and a later one failed; no run of the case, no seed; a case the finding does not list, `unknown case`; a
           store that cannot be read, `unknown finding`.
- BK18.17  `chosen` runs nothing: the hunt's entry is not imported, no settings file is opened, the store's and the
           file's bytes are as they were, nothing is written; on a finding file alone, Prove's store is not imported.
- BK18.18  A finding file alone (another runner's fixture text, byte for byte) gives its condition, cases, hunt and
           `judged_by`, the first case or the one given, and no seed; the same beside a `hunt.json` that names
           another hunt or does not read.
- BK18.19  Files as 0.1.0 and 0.2.0 wrote them read the same; a file with a key added reads; another schema, text
           that is not TOML, a missing file, a missing `condition`, a `cases` empty or not a list of strings are each
           `unknown finding`; `condition` is handed back as written; `pinnable` and `why_not` say whether this Break
           takes the condition, judged from its name.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from tests.confirm_support import PLANTED, confirm_module, ready, stand_in
from tests.reapply_support import (
    LAB_FINDING,
    child,
    finding_text,
    finding_text_0_1_0,
    finding_text_0_2_0,
    hunt_folder,
    reapply,
    refusal,
    snapshot,
)

FIELDS = ("finding", "hunt", "condition", "cases", "judged_by", "case", "seed", "seed_from", "pinnable", "why_not")


def _fields(got: Any) -> dict[str, Any]:
    return {name: getattr(got, name) for name in FIELDS}


def _chosen(path: Path, **kw: Any) -> Any:
    return reapply().chosen(path, **kw)


# ---------------------------------------------------------------------------
# BK18.16
# ---------------------------------------------------------------------------


def test_bk18_16_chosen_gives_what_replay_gives_on_a_confirmed_hunt(tmp_path: Path,
                                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    stand_in(monkeypatch, tmp_path)
    h = ready(tmp_path / "hunts", PLANTED)
    (finding,) = confirm_module().confirm(h).findings
    path = Path(h.folder) / "findings" / f"{finding.number}.toml"
    before = path.read_bytes()

    got = _chosen(path)
    replayed = confirm_module().replay(h, finding.number)
    assert (got.case, got.seed) == (replayed.case, replayed.seed)
    assert got.seed_from == "first failed run"
    assert (got.finding, got.hunt, got.cases) == (finding.number, "planted", tuple(finding.cases))
    for one in finding.cases:
        mine = _chosen(path, case=one)
        theirs = confirm_module().replay(h, finding.number, case=one)
        assert (mine.case, mine.seed, mine.seed_from) == (theirs.case, theirs.seed, "first run"), one
    assert path.read_bytes() == before


TABLE = [
    ("the most failed runs wins, with that case's first failed run",
     [("k1", 10, "ok"), ("k1", 11, "failed"), ("k2", 20, "failed"), ("k2", 21, "ok"), ("k2", 22, "failed"),
      ("k3", 30, "ok"), ("k9", 90, "failed"), ("k9", 91, "failed"), ("k9", 92, "failed")],
     None, ("k2", 20, "first failed run")),
    ("a tie goes to the finding's order, at its first failed run and not its first run",
     [("k3", 30, "failed"), ("k1", 10, "ok"), ("k1", 11, "failed"), ("k1", 12, "ok")],
     None, ("k1", 11, "first failed run")),
    ("no failed run: the first case and its first run",
     [("k2", 20, "ok"), ("k1", 10, "ok"), ("k1", 11, None), ("k1", 12, "ok")],
     None, ("k1", 10, "first run")),
    ("no failed run and no run of the first case: no seed",
     [("k2", 20, "ok"), ("k3", 30, "ok")],
     None, ("k1", None, None)),
    ("a case given: its first run even when it passed and a later one failed",
     [("k1", 10, "ok"), ("k1", 11, "failed"), ("k2", 20, "failed")],
     "k1", ("k1", 10, "first run")),
    ("a case given that has no run: no seed",
     [("k1", 10, "failed"), ("k2", 20, "failed")],
     "k3", ("k3", None, None)),
    ("an empty arm: the first case and no seed",
     [],
     None, ("k1", None, None)),
]


@pytest.mark.parametrize(("rows", "given", "expected"), [t[1:] for t in TABLE], ids=[t[0] for t in TABLE])
def test_bk18_16_the_case_and_seed_follow_replay_s_rule(tmp_path: Path, rows: list[Any], given: str | None,
                                                       expected: tuple[Any, ...]) -> None:
    path = hunt_folder(tmp_path, rows)
    got = _chosen(path, case=given) if given is not None else _chosen(path)
    assert (got.case, got.seed, got.seed_from) == expected


def test_bk18_16_a_case_the_finding_does_not_list_is_unknown_case(tmp_path: Path) -> None:
    path = hunt_folder(tmp_path, [("k1", 10, "failed")])
    error = refusal(_chosen, path, case="k9")
    assert error.reason == "unknown case"
    assert "k9" in str(error) and "k1" in str(error)
    alone = tmp_path / "alone.toml"
    alone.write_text(LAB_FINDING, encoding="utf-8")
    assert refusal(_chosen, alone, case="refund").reason == "unknown case"


@pytest.mark.parametrize("how", ["a stored part is damaged", "a row holds no record"])
def test_bk18_16_a_store_that_cannot_be_read_is_unknown_finding(tmp_path: Path, how: str) -> None:
    path = hunt_folder(tmp_path, [("k1", 10, "failed")])
    store = path.parent.parent / "store"
    if how == "a stored part is damaged":
        parts = [p for p in store.rglob("*.parquet")]
        assert parts
        for part in parts:
            part.write_bytes(b"not a parquet file")
    else:
        from poisson_prove import Episode
        from poisson_prove.store import EpisodeRecord, Store

        Store(store).append("desk-confirm-1", [EpisodeRecord.from_episode(
            Episode(outcome="failed", t=0.1, horizon=1.0, meta={"case_id": "k2"}), run_id="desk-confirm-1",
            config={"case": "k2"}, seed=5, replicate_index=0, wall_time=0.1)])
    error = refusal(_chosen, path)
    assert error.reason == "unknown finding"
    assert "store" in str(error)


# ---------------------------------------------------------------------------
# BK18.17
# ---------------------------------------------------------------------------

WATCHED = r'''
import json, sys
opened = []
def hook(event, args):
    if event == "open":
        opened.append([str(args[0]), args[1] if isinstance(args[1], str) else None, int(args[2] or 0)])
sys.addaudithook(hook)
from poisson_break.reapply import chosen
got = chosen(PATH)
print(json.dumps({"case": got.case, "seed": got.seed, "opened": opened, "loaded": sorted(sys.modules)}))
'''


def test_bk18_17_chosen_imports_no_entry_opens_no_settings_and_writes_nothing(tmp_path: Path) -> None:
    path = hunt_folder(tmp_path / "hunts", [("k1", 10, "ok"), ("k2", 20, "failed")])
    about = json.loads((path.parent.parent / "hunt.json").read_text(encoding="utf-8"))
    about["settings"] = {"target": {"kind": "rollout", "entry": "desk_entry:rollout"}}
    (path.parent.parent / "hunt.json").write_text(json.dumps(about), encoding="utf-8")
    for folder in (tmp_path, tmp_path / "hunts", path.parent.parent):
        (folder / "break.toml").write_text('version = 1\n[target]\nkind = "rollout"\nentry = "desk_entry:rollout"\n',
                                           encoding="utf-8")
    (tmp_path / "desk_entry.py").write_text("open('IMPORTED', 'w').write('yes')\ndef rollout(cfg, seed): pass\n",
                                            encoding="utf-8")
    files = snapshot(tmp_path)
    out = child(WATCHED.replace("PATH", repr(str(path))), cwd=tmp_path)
    assert (out["case"], out["seed"]) == ("k2", 20)
    assert "desk_entry" not in out["loaded"]
    assert not any(name.endswith("break.toml") for name, _, _ in out["opened"])
    writes = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
    assert [o for o in out["opened"] if (o[1] and set(o[1]) & set("wax+")) or o[2] & writes] == []
    assert snapshot(tmp_path) == files


def test_bk18_17_on_a_finding_file_alone_prove_s_store_is_not_imported(tmp_path: Path) -> None:
    path = tmp_path / "finding.toml"
    path.write_text(LAB_FINDING, encoding="utf-8")
    files = snapshot(tmp_path)
    out = child(WATCHED.replace("PATH", repr(str(path))), cwd=tmp_path)
    assert (out["case"], out["seed"]) == ("order-status", None)
    assert "poisson_prove.store" not in out["loaded"]
    assert snapshot(tmp_path) == files


# ---------------------------------------------------------------------------
# BK18.18
# ---------------------------------------------------------------------------


def test_bk18_18_a_finding_file_alone_gives_its_fields_and_no_seed(tmp_path: Path) -> None:
    path = tmp_path / "pins" / "order-status" / "finding.toml"
    path.parent.mkdir(parents=True)
    path.write_bytes(LAB_FINDING.encode())
    got = _chosen(path)
    assert _fields(got) == {"finding": 3, "hunt": "nightly", "condition": "tool:lookup_order#1=timeout",
                            "cases": ("order-status",), "judged_by": "break", "case": "order-status", "seed": None,
                            "seed_from": None, "pinnable": True, "why_not": None}
    assert _chosen(path, case="order-status").case == "order-status"


@pytest.mark.parametrize("hunt_json", ['{"schema": "poisson_break.hunt/1", "name": "someone-else", "arms": {}, '
                                       '"stages": []}', "{ not json", ""],
                         ids=["another hunt", "does not read", "empty"])
def test_bk18_18_beside_a_hunt_json_that_is_not_its_hunt_there_is_no_seed(tmp_path: Path, hunt_json: str) -> None:
    path = hunt_folder(tmp_path, [("k1", 10, "failed"), ("k2", 20, "failed")], hunt_json=hunt_json)
    got = _chosen(path)
    assert (got.case, got.seed, got.seed_from) == ("k1", None, None)
    assert _chosen(path, case="k2").seed is None


def test_bk18_18_beside_no_hunt_json_there_is_no_seed(tmp_path: Path) -> None:
    path = hunt_folder(tmp_path, [("k2", 20, "failed")])
    (path.parent.parent / "hunt.json").unlink()
    assert (_chosen(path).case, _chosen(path).seed) == ("k1", None)


# ---------------------------------------------------------------------------
# BK18.19
# ---------------------------------------------------------------------------


def _file(tmp_path: Path, text: str, name: str = "finding.toml") -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_bk18_19_files_as_0_1_0_and_0_2_0_wrote_them_read_the_same(tmp_path: Path) -> None:
    old = _chosen(_file(tmp_path, finding_text_0_1_0(), "old.toml"))
    new = _chosen(_file(tmp_path, finding_text_0_2_0(), "new.toml"))
    assert _fields(old) == _fields(new)
    assert (new.finding, new.hunt, new.cases, new.case, new.judged_by) == (1, "desk", ("k1", "k2", "k3"), "k1",
                                                                            "break")


@pytest.mark.parametrize("added", ['later = "a key from a later Break"', "later = 3", 'later = ["a", "b"]',
                                   '[later]\nwhat = "a table"'], ids=["text", "number", "list", "table"])
def test_bk18_19_a_file_with_a_key_added_reads(tmp_path: Path, added: str) -> None:
    plain = _chosen(_file(tmp_path, finding_text(), "plain.toml"))
    text = finding_text()
    text = text + "\n" + added + "\n" if added.startswith("[") else text.replace("judged_by =", added + "\njudged_by =")
    assert _fields(_chosen(_file(tmp_path, text, "added.toml"))) == _fields(plain)


DAMAGED = {
    "another schema": finding_text().replace("poisson_break.finding/1", "poisson_break.finding/2"),
    "not toml": "this is = = not toml\n",
    "no condition": "\n".join(line for line in finding_text().splitlines() if not line.startswith("condition"))
    + "\n",
    "empty cases": finding_text().replace('cases = ["k1", "k2", "k3"]', "cases = []"),
    "cases of numbers": finding_text().replace('cases = ["k1", "k2", "k3"]', "cases = [1, 2]"),
    "cases as text": finding_text().replace('cases = ["k1", "k2", "k3"]', 'cases = "k1"'),
    "condition a number": finding_text().replace('condition = "tool:lookup_order#1=timeout"', "condition = 3"),
}


@pytest.mark.parametrize("how", ["missing", *DAMAGED])
def test_bk18_19_a_file_chosen_cannot_read_is_unknown_finding(tmp_path: Path, how: str) -> None:
    path = tmp_path / "finding.toml"
    if how != "missing":
        path.write_text(DAMAGED[how], encoding="utf-8")
    error = refusal(_chosen, path)
    assert error.reason == "unknown finding"
    assert str(path.name) in str(error)


def test_bk18_19_the_condition_is_handed_back_as_written(tmp_path: Path) -> None:
    written = "tool:lookup_order#2-2=error + tool:check_policy#1=timeout"
    got = _chosen(_file(tmp_path, finding_text(condition=written)))
    assert got.condition == written
    assert got.pinnable is True and got.why_not is None


@pytest.mark.parametrize(("condition", "why_not"), [
    ("input:typos", "not a tool change"),
    ("env:inventory=empty", "not a tool change"),
    ("tool:lookup_order#1=timeout + input:typos", "not a tool change"),
    ("tool:lookup_order#1=lost_write", "unknown change"),
    ("tools:lookup_order#1=timeout", "unknown change"),
    ("not::valid", "bad condition"),
])
def test_bk18_19_pinnable_says_whether_this_break_takes_the_condition(tmp_path: Path, condition: str,
                                                                     why_not: str) -> None:
    got = _chosen(_file(tmp_path, finding_text(condition=condition)))
    assert (got.pinnable, got.why_not) == (False, why_not)
    assert got.condition == condition


def test_bk18_19_the_lab_fixture_is_pinnable(tmp_path: Path) -> None:
    got = _chosen(_file(tmp_path, LAB_FINDING))
    assert (got.pinnable, got.why_not) == (True, None)
