"""What a recheck says first, why its `--check` failed, and the one command under it.

- The first line counts the findings that now fail more, before those that fail less, once there is one. With none it is
  as it was.
- A `--check` that failed has one `check` line, the last before `next:`, that names the findings that failed it: those that
  fail more and, under `--strict`, those too small to tell and those not rechecked. A check that passed, and a recheck
  with no `--check`, have none.
- The screen has one `next:` line, Trace's report on the finding that matters most: one that fails more, else one that
  fails less, else one that still fails, else one too small to tell. `--json` has every finding's, in the findings' order.
- No phrase and no exit code is another than it was.

The desk fails exactly the share of an arm's 48 runs that `shares.json` gives for the arm's fault, the same runs each
time, so one recheck can have every phrase and none hangs on a draw.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from tests.commands_support import CODES, Project, cases, cli, detail, json_document, nexts, project, result_of
from tests.look_support import TERMINALS, Ran, strip
from tests.test_commands_none_counted import _dead_reference

DESK = '''
import json
from collections import Counter
from pathlib import Path

from poisson_prove import Episode

runs = Counter()


def look_up(order):
    return order


def answer(cfg, seed, shares):
    failed = False
    try:
        look_up(cfg["id"])
    except Exception as wrong:
        # the nth of the four runs of each of twelve cases, spread over the arm
        at = (int(cfg["id"][1:]) - 1) * 4 + runs[cfg["id"], wrong.kind] % 4
        runs[cfg["id"], wrong.kind] += 1
        failed = at * 29 % 48 < shares[wrong.kind] * 48
    return Episode(outcome="unresolved" if failed else "done", t=0.0, horizon=1.0, meta={"reply": "done"})


def desk(cfg, seed):
    return answer(cfg, seed, json.loads(Path("shares.json").read_text(encoding="utf-8")))


def sound(cfg, seed):
    return answer(cfg, seed, dict.fromkeys(["error", "timeout", "rate_limited"], 0.0))


def sound_but_one(cfg, seed):
    return answer(cfg, seed, {"error": 0.0, "timeout": 0.5, "rate_limited": 0.0})
'''
KINDS = ("error", "timeout", "rate_limited")


@pytest.fixture(scope="module")
def desk(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """Three findings, each of a fault under which the desk failed half its runs."""
    proj = project(tmp_path_factory.mktemp("three"), cases(12), entry="desk:desk", confirm={"repeats": 4},
                   search={"cases_per_condition": 12, "runs": 200}, tools={"look_up": {"class": "read", "at": "desk:look_up"}})
    (proj.folder / "desk.py").write_text(DESK, encoding="utf-8")
    shares(proj, 0.5, 0.5, 0.5)
    for words in (("hunt", "--yes"), ("confirm", "--yes")):
        ran = cli(proj, *words)
        assert ran.exit == CODES["done"], ran
    assert ran.out.count("  confirmed  ") == 3, ran
    return proj


def shares(proj: Project, *of: float) -> None:
    (proj.folder / "shares.json").write_text(json.dumps(dict(zip(KINDS, of, strict=True))), encoding="utf-8")


def said(ran: Ran) -> tuple[str, dict[str, str], str | None]:
    """The first line of a recheck, each fault's number and phrase, and what its `check` line says."""
    block = result_of(ran, "rechecked")
    rows = {kind: (number, phrase) for number, kind, phrase in
            re.findall(r"^  (\d)  tool:look_up#1=(\w+) +(\w.*?)  +\d\.\d+ before", "\n".join(block), re.MULTILINE)}
    assert set(rows) == set(KINDS), ran
    lines = detail(block)
    check = [line.removeprefix("  check").strip() for line in lines if line.startswith("  check ")]
    assert len(check) <= 1 and (not check or lines[-1].startswith("  check ")), ran
    return block[0], rows, check[0] if check else None


def test_the_first_line_counts_those_that_fail_more_and_the_check_names_them(desk: Project) -> None:
    shares(desk, 1.0, 0.0, 1.0)
    ran = cli(desk, "recheck", "--yes", "--check")
    first, rows, check = said(ran)
    assert ran.exit == CODES["check"], ran
    assert {kind: phrase for kind, (_, phrase) in rows.items()} == {
        "error": "fails more", "timeout": "fails less", "rate_limited": "fails more"}, ran
    assert first == "rechecked  2 of 3 findings now fail more, 1 fails less"
    one, two = sorted((rows["error"][0], rows["rate_limited"][0]))
    assert check == f"failed, exit 4: findings {one} and {two} fail more"


def test_strict_says_which_are_too_small_to_tell(desk: Project) -> None:
    shares(desk, 1.0, 0.45, 0.0)
    ran = cli(desk, "recheck", "--yes", "--check", "--strict")
    first, rows, check = said(ran)
    assert ran.exit == CODES["check"] and rows["timeout"][1].endswith("too small to tell"), ran
    assert first == "rechecked  1 of 3 findings now fails more, 1 fails less"
    assert check == (f"failed, exit 4: finding {rows['error'][0]} fails more; finding {rows['timeout'][0]} is too small to "
                     "tell, which --strict does not pass")

    shares(desk, 0.0, 0.45, 0.45)
    ran = cli(desk, "recheck", "--yes", "--check", "--strict")
    first, rows, check = said(ran)
    assert first == "rechecked  1 of 3 findings now fails less"
    one, two = sorted((rows["timeout"][0], rows["rate_limited"][0]))
    assert ran.exit == CODES["check"]
    assert check == f"failed, exit 4: findings {one} and {two} are too small to tell, which --strict does not pass"


def test_a_check_that_passed_and_a_recheck_without_one_have_no_such_line(desk: Project) -> None:
    shares(desk, 0.0, 0.45, 0.45)
    ran = cli(desk, "recheck", "--yes", "--check")
    assert ran.exit == CODES["done"] and said(ran)[2] is None, ran
    shares(desk, 1.0, 0.45, 0.45)
    for words in ((), ("--strict",)):
        ran = cli(desk, "recheck", "--yes", *words)
        first, _, check = said(ran)
        assert ran.exit == CODES["done"] and check is None, ran
        assert first == "rechecked  1 of 3 findings now fails more, 0 fail less"


@pytest.mark.parametrize("now, kind", [
    pytest.param((0.0, 1.0, 1.0), None, id="fails more"),
    pytest.param((0.4, 0.45, 0.55), "rate_limited", id="still fails"),
    pytest.param((0.4, 0.4, 0.45), "rate_limited", id="too small to tell"),
])
def test_the_one_command_is_for_the_finding_that_matters_most(desk: Project, now: tuple[float, float, float],
                                                             kind: str | None) -> None:
    shares(desk, *now)
    ran = cli(desk, "recheck", "--yes")
    _, rows, _ = said(ran)
    if kind is None:
        assert rows["timeout"][1] == rows["rate_limited"][1] == "fails more", ran
        wanted = {rows["timeout"][0], rows["rate_limited"][0]}
    else:
        assert not rows[kind][1].startswith("fails"), ran
        wanted = {rows[kind][0]}
    (command,) = nexts(ran)
    named = re.match(r"poisson-trace fix-check desk-1-reference-(\d) desk-1-recheck-\d+-(\d) ", command)
    assert named is not None and named[1] == named[2] and named[1] in wanted, ran


def test_a_finding_that_still_fails_comes_before_a_new_failure_too_small_to_tell(desk: Project) -> None:
    """The new failure's share rose, and the other's stands where it was."""
    shares(desk, 0.1, 0.5, 0.0)
    ran = cli(desk, "recheck", "--yes", "--old", "desk:sound_but_one")
    _, rows, _ = said(ran)
    assert rows["error"][1] == "too small to tell" and rows["timeout"][1].startswith("still fails, "), ran
    (command,) = nexts(ran)
    assert re.search(rf" desk-1-recheck-\d+-{rows['timeout'][0]} --inputs", command), ran


def test_the_document_has_every_command_and_the_same_first_line(desk: Project) -> None:
    shares(desk, 1.0, 0.0, 1.0)
    ran = cli(desk, "recheck", "--yes", "--check", "--json", "--old", "desk:sound")
    document = json_document(ran)
    assert ran.exit == CODES["check"] and document["passed"] is False
    assert document["sentence"] == "2 of 3 findings now fail more, 0 fail less"
    assert document["next"] == [one["trace"] for one in document["findings"]] and len(document["next"]) == 3
    assert [one["number"] for one in document["findings"]] == [1, 2, 3]


def test_at_a_terminal_the_same(desk: Project) -> None:
    shares(desk, 1.0, 0.0, 1.0)
    ran = cli(desk, "recheck", "--yes", "--check", streams=TERMINALS)
    out = strip(ran.out)
    assert ran.exit == CODES["check"] and out.count("next:") == 1, ran
    assert "2 of 3 findings now fail more, 1 fails less" in out and "failed, exit 4: findings " in out, ran


def test_strict_says_which_was_not_rechecked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                             capsys: pytest.CaptureFixture[str]) -> None:
    desk = _dead_reference(tmp_path, monkeypatch, capsys)
    monkeypatch.setenv("BREAK_TEST_MENDED", "1")
    ran = desk("recheck", "--check", "--strict")
    assert ran.code == CODES["check"], ran
    assert "  check          failed, exit 4: finding 1 was not rechecked, which --strict does not pass\n" in ran.out, ran
    monkeypatch.delenv("BREAK_TEST_MENDED")
    ran = desk("recheck", "--check", "--strict")
    assert ("failed, exit 4: finding 2 is too small to tell and finding 1 was not rechecked, which --strict does not pass\n"
            in ran.out), ran
