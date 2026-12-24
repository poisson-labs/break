"""What `chosen` holds each field of a finding file to, before it reads anything else.

Held here: `number` is a whole number from 1, of at most 64 bits; `hunt` is a hunt's name, as `open_hunt` allows one;
`arm` is one plain name, the run's own in the hunt's store, and begins with the name of that hunt; each of `cases` is an id that is not empty, and none is listed twice;
`judged_by` is not empty. A file that breaks one is `unknown finding`, in one line naming the file and the field, the
same alone and in its hunt's folder, and nothing of the hunt's folder is read for it. Every file a Break wrote, back
to 0.1.0, still reads.
"""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import REPO
from tests.reapply_support import LAB_FINDING, finding_text, finding_text_0_1_0, hunt_folder, reapply, refusal

NOT_A_NAME = ["", ".", "..", "a/b", "/a", "a/", "../a", "a\\b", "-a", ".a", "a b", "é"]

BROKEN: list[tuple[str, str, dict[str, Any]]] = [
    *[(f"arm {name!r}", "arm", {"arm": name}) for name in NOT_A_NAME if name],
    *[(f"hunt {name!r}", "hunt", {"hunt": name}) for name in NOT_A_NAME],
    ("hunt of 65 characters", "hunt", {"hunt": "h" * 65}),
    ("number 0", "number", {"number": 0}),
    ("number -3", "number", {"number": -3}),
    ("number of 64 bits and one", "number", {"number": 2**63}),
    *[(f"arm {name!r} of another hunt", "arm", {"arm": name})
      for name in ("other-confirm-1", "a", "desk", "desk-", "deskconfirm-1", "Desk-confirm-1", "x" * 200)],
    ("an empty case id", "cases", {"cases": ["k1", ""]}),
    ("a case listed twice", "cases", {"cases": ["k1", "k2", "k1"]}),
    ("judged_by empty", "judged_by", {"judged_by": ""}),
]


def _text(**fields: Any) -> str:
    given = dict(fields)
    arm = given.pop("arm", "desk-confirm-1")
    return finding_text(arm=arm, **given)


@pytest.mark.parametrize(("field", "fields"), [b[1:] for b in BROKEN], ids=[b[0] for b in BROKEN])
def test_a_file_alone_with_a_field_it_cannot_hold_is_unknown_finding(tmp_path: Path, field: str,
                                                                     fields: dict[str, Any]) -> None:
    path = tmp_path / "finding.toml"
    path.write_text(_text(**fields), encoding="utf-8")
    error = refusal(reapply().chosen, path)
    assert error.reason == "unknown finding"
    assert path.name in str(error) and field in str(error)


@pytest.mark.parametrize("key", ["arm", "hunt"])
@pytest.mark.parametrize("written", ['"a\\u0000b"', '"a\\nb"', '"a\\tb"', '"desk\\n"'])
def test_a_name_holding_a_character_that_is_not_printed_is_unknown_finding(tmp_path: Path, key: str,
                                                                           written: str) -> None:
    text = "".join(f"{key} = {written}\n" if line.startswith(f"{key} = ") else line
                   for line in finding_text().splitlines(keepends=True))
    assert written in text
    path = tmp_path / "finding.toml"
    path.write_text(text, encoding="utf-8")
    error = refusal(reapply().chosen, path)
    assert error.reason == "unknown finding" and f"a {key} that is not one plain name" in str(error)


@pytest.mark.parametrize("written", [
    "number = 1" + "0" * 5000, "number = 0x" + "f" * 6000, "schema = 0x" + "f" * 6000, "later = 1" + "0" * 5000,
    "later = " + "[" * 3000 + "]" * 3000, "cases = " + "[" * 3000 + "]" * 3000,
], ids=["number", "number in hex", "schema in hex", "a key not read", "lists in a key not read", "lists in cases"])
def test_a_file_too_big_to_read_is_unknown_finding_in_a_line_that_stays_short(tmp_path: Path, written: str) -> None:
    key = written.split(" = ")[0]
    text = "\n".join(line for line in finding_text().splitlines() if not line.startswith(f"{key} = "))
    path = tmp_path / "finding.toml"
    path.write_text(f"{written}\n{text}\n", encoding="utf-8")
    error = refusal(reapply().chosen, path)
    assert error.reason == "unknown finding" and path.name in str(error)
    assert len(str(error)) < len(str(path)) + 200


def test_a_condition_with_a_call_number_too_long_to_be_one_reads_and_is_not_pinnable(tmp_path: Path) -> None:
    path = tmp_path / "finding.toml"
    path.write_text(finding_text(condition="tool:lookup_order#" + "9" * 5000 + "=timeout"), encoding="utf-8")
    got = reapply().chosen(path)
    assert (got.pinnable, got.why_not) == (False, "bad condition")
    assert refusal(reapply().conditioned, print, got.condition).reason == "bad condition"


def test_an_empty_arm_is_unknown_finding(tmp_path: Path) -> None:
    path = tmp_path / "finding.toml"
    path.write_text(finding_text().replace('arm = "desk-confirm-1"', 'arm = ""'), encoding="utf-8")
    error = refusal(reapply().chosen, path)
    assert error.reason == "unknown finding" and "arm" in str(error)


@pytest.mark.parametrize(("field", "fields"),
                         [b[1:] for b in BROKEN if b[1] in ("arm", "cases", "judged_by") or b[0] == "number 0"],
                         ids=[b[0] for b in BROKEN if b[1] in ("arm", "cases", "judged_by") or b[0] == "number 0"])
def test_in_its_hunts_folder_the_same_file_is_refused_the_same(tmp_path: Path, field: str,
                                                               fields: dict[str, Any]) -> None:
    """The hunt's folder and its store are whole, with rows a seed could be taken from; the answer is the field's."""
    path = hunt_folder(tmp_path, [("k1", 11, "failed"), ("k2", 12, "ok")])
    if field == "number":
        path = path.rename(path.with_name("0.toml"))
    path.write_text(_text(**fields), encoding="utf-8")
    error = refusal(reapply().chosen, path)
    assert error.reason == "unknown finding"
    assert field in str(error) and "store" not in str(error)


@pytest.mark.parametrize("arm", ["desk-confirm-1", "desk-s2-c3", "desk-a", "desk-A.b_c-9", "desk-" + "x" * 200])
def test_an_arm_that_is_one_plain_name_reads(tmp_path: Path, arm: str) -> None:
    path = tmp_path / "finding.toml"
    path.write_text(_text(arm=arm), encoding="utf-8")
    assert reapply().chosen(path).seed is None


def test_every_file_a_break_wrote_still_reads(tmp_path: Path) -> None:
    with zipfile.ZipFile(REPO / "tests" / "made_by_0_3_6" / "hunts.zip") as archive:
        made_by_0_3_6 = archive.read("finished/project/break-runs/desk-1/findings/1.toml").decode("utf-8")
    for place, text in enumerate([finding_text_0_1_0(), finding_text(), LAB_FINDING, made_by_0_3_6]):
        path = tmp_path / f"{place}.toml"
        path.write_text(text, encoding="utf-8")
        got = reapply().chosen(path)
        assert got.pinnable and got.seed is None


def test_a_finding_0_3_6_wrote_gives_its_seed_in_its_hunts_folder(tmp_path: Path) -> None:
    with zipfile.ZipFile(REPO / "tests" / "made_by_0_3_6" / "hunts.zip") as archive:
        archive.extractall(tmp_path, [n for n in archive.namelist() if n.startswith("finished/")])
    got = reapply().chosen(tmp_path / "finished" / "project" / "break-runs" / "desk-1" / "findings" / "1.toml")
    assert (got.finding, got.hunt, got.seed_from) == (1, "desk-1", "first failed run")
    assert isinstance(got.seed, int)
