"""An arm that ends with runs made and none of them counted is no result, in `hunt`, `confirm` and `recheck`.

The tenth rule stops an arm once ten of its runs are stored. An arm of fewer, three cases three times here, can end
before that with nothing counted. What is held:

- the command stops where the arm ends: exit 3, how many runs could not be counted and why the last could not, and no
  run made after them. It prints neither `nothing found` nor `nothing confirmed`, and nor does the same command again;
- its `next:` line, run as printed once the cause is mended, comes to the answer. Such an arm is full, so it is not
  made again: `hunt` and `confirm` name a new hunt, `recheck` begins its next one, and after a reference arm, whose
  finding is written, `confirm` gives the stage's answer;
- an arm with a run that counted is judged as before: the accepted control of each;
- a stage an earlier version finished with such an arm keeps its answer where it confirmed something, and is a stop
  where it did not.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, NamedTuple

import pytest

from tests.commands_support import WEAK_TO_ERROR, cases, project, settings_text

OLD = ("--old", "tests.commands_targets:old_desk")
PAIR = "tool:check_policy#1=error + tool:lookup_order#1=error"
NEW_HUNT = "poisson-break hunt"


class Said(NamedTuple):
    code: int
    out: str
    runs: int

    @property
    def verdict(self) -> str:
        """The line of the result: the last that starts at the margin and is no `next:`, `note:` or `plan`."""
        lines = [line for line in self.out.splitlines()
                 if line and line[0] != " " and not line.startswith(("next: ", "note: ", "plan  "))]
        return lines[-1]

    @property
    def nexts(self) -> list[str]:
        return [line.removeprefix("next: ") for line in self.out.splitlines() if line.startswith("next: ")]


class Desk:
    """A project whose commands run in this process: what each says, and how many runs it made."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
                 case_list: Iterable[Mapping[str, Any]] = WEAK_TO_ERROR, **settings: Any) -> None:
        self.settings: dict[str, Any] = {
            "vary": {"tools": ["error"]}, "search": {"control_repeats": 3}, "confirm": {"repeats": 3}, **settings}
        self.made = project(tmp_path, case_list, **self.settings)
        self._patch, self._capsys = monkeypatch, capsys
        monkeypatch.setenv("HOME", str(self.made.home))
        monkeypatch.setenv("BREAK_TEST_RUNS_LOG", str(self.made.runs_log))
        monkeypatch.chdir(self.made.folder)

    def __call__(self, *words: str, broken: tuple[int, int] | None = None, yes: bool = True) -> Said:
        """`poisson-break <words>`, the way in wrong for the command's own runs `broken` names, counted from 1."""
        from poisson_break import cli

        before = len(self.made.runs())
        self._patch.delenv("BREAK_TEST_BROKEN_RUNS", raising=False)
        if broken is not None:
            self._patch.setenv("BREAK_TEST_BROKEN_RUNS", f"{before + broken[0]}-{before + broken[1]}")
        code = cli.main([*words, "--yes"] if yes else [*words])
        self._patch.delenv("BREAK_TEST_BROKEN_RUNS", raising=False)
        return Said(code, self._capsys.readouterr().out, len(self.made.runs()) - before)

    def follow(self, said: Said) -> Said:
        """The first `next:` line, run as it was printed."""
        prog, *words = said.nexts[0].split()
        assert prog == "poisson-break"
        return self(*words, yes=words[0] in ("hunt", "confirm", "recheck"))

    def own_check(self, path: str | None) -> None:
        """The settings with `[fails] own` set to a check, or taken out again."""
        fails = {} if path is None else {"fails": {"own": path}}
        self.made.write(settings_text(**{**self.settings, **fails}))


@pytest.fixture
def desk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> Desk:
    return Desk(tmp_path, monkeypatch, capsys)


def raises(run: Any) -> str | None:
    """A user's own check that is broken."""
    raise ValueError("no reply to read")


class ProposesThePair:
    """A strategy that proposes the two changes together, so that there is something to shrink."""

    def propose(self, seen: Any, budget: int, *, rng: Any) -> list[Any]:
        from poisson_break.changes import parse
        from poisson_break.search import Proposal

        return [] if seen.proposals else [Proposal(condition=parse(PAIR), reason="both", probability=1.0)]


def _is_the_stop(said: Said, arm: str, runs: int) -> None:
    assert said.code == 3, said
    held = "it is kept" if runs == 1 else "they are kept"
    assert re.fullmatch(rf"stopped  {runs} of the {runs} runs? of [a-z0-9-]+-{arm} could not be counted "
                        rf"\(the last: .+\): {held}", said.verdict), said
    assert "nothing found" not in said.out and "nothing confirmed" not in said.out, said


# ---------------------------------------------------------------------------
# hunt
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("arm", "broken", "runs"), [("control", (1, 9), 9), ("search", (10, 99), 4)])
def test_a_hunt_stops_where_an_arm_ends_with_no_run_counted(desk: Desk, arm: str, broken: tuple[int, int],
                                                            runs: int) -> None:
    said = desk("hunt", "--name", "h", broken=broken)
    _is_the_stop(said, arm, runs)
    assert said.runs == broken[0] - 1 + runs  # nothing after the arm
    assert said.nexts == [NEW_HUNT]
    again = desk("hunt", "--hunt", "h")
    assert (again.code, again.runs, again.nexts) == (3, 0, [NEW_HUNT]), again
    assert again.verdict == f"stopped  {runs} of the {runs} runs of h-{arm} could not be counted: they are kept"
    found = desk.follow(said)
    assert (found.code, found.verdict.split("  ")[0]) == (0, "found"), found
    assert desk.follow(found).verdict.startswith("confirmed  1 of 1 candidate")


def test_a_hunt_stops_where_shrinking_ends_with_no_run_counted(desk: Desk) -> None:
    """Shrinking on runs that were not counted would keep any smaller change."""
    desk.settings["search"]["strategy"] = "tests.test_commands_none_counted:ProposesThePair"
    desk.own_check(None)
    said = desk("hunt", "--name", "h", broken=(12, 99))
    _is_the_stop(said, "shrink", said.runs - 11)
    assert said.nexts == [NEW_HUNT] and not (desk.made.hunt("h") / "candidates.json").exists()
    again = desk("hunt", "--hunt", "h")
    assert (again.code, again.runs, again.nexts) == (3, 0, [NEW_HUNT]), again
    found = desk.follow(said)
    assert found.code == 0 and "tool:lookup_order#1=error" in found.out and PAIR not in found.out, found


@pytest.mark.parametrize("dead", [(9, 9), (1, 8), (10, 12)], ids=["one of nine", "eight of nine", "three of the four"])
def test_a_hunt_goes_on_past_an_arm_with_a_run_that_counted(desk: Desk, dead: tuple[int, int]) -> None:
    said = desk("hunt", "--name", "h", broken=dead)
    assert (said.code, said.verdict.split("  ")[0]) == (0, "nothing found" if dead == (10, 12) else "found"), said


def test_an_arm_of_one_run_is_said_in_the_singular(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                   capsys: pytest.CaptureFixture[str]) -> None:
    desk = Desk(tmp_path, monkeypatch, capsys, cases(1), search={"control_repeats": 1, "cases_per_condition": 1})
    said = desk("hunt", broken=(1, 1))
    _is_the_stop(said, "control", 1)
    assert "1 of the 1 run of" in said.verdict


def test_the_stop_as_a_document(desk: Desk) -> None:
    said = desk("hunt", "--name", "h", "--json", broken=(1, 9))
    document = json.loads(said.out)
    assert said.code == 3
    assert {key: document[key] for key in ("verdict", "reason", "arm", "kept", "next")} == {
        "verdict": "stopped", "reason": "not counted", "arm": "h-control", "kept": 9, "next": [NEW_HUNT]}


@pytest.mark.parametrize(("each", "goes_on"), [(2, False), (3, True)], ids=["ten of ten", "ten of fifteen"])
def test_after_the_tenth_rule_the_same_hunt_is_named_only_where_the_arm_has_runs_left(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], each: int,
        goes_on: bool) -> None:
    desk = Desk(tmp_path, monkeypatch, capsys, cases(5, weak_to=["error"]), search={"control_repeats": each})
    said = desk("hunt", "--name", "h", broken=(1, 99))
    _is_the_stop(said, "control", 10)
    assert said.nexts == ["poisson-break hunt --hunt h" if goes_on else NEW_HUNT]
    assert desk.follow(said).verdict.startswith("found  ")


# ---------------------------------------------------------------------------
# confirm
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("arm", "broken"), [("confirm-control", (1, 9)), ("confirm-1", (10, 18))])
def test_a_confirm_stops_where_an_arm_ends_with_no_run_counted(desk: Desk, arm: str, broken: tuple[int, int]) -> None:
    assert desk("hunt", "--name", "h").code == 0
    said = desk("confirm", broken=broken)
    _is_the_stop(said, arm, 9)
    assert (said.runs, said.nexts) == (broken[1], [NEW_HUNT])
    again = desk("confirm", "--hunt", "h")
    assert (again.code, again.runs, again.nexts) == (3, 0, [NEW_HUNT]), again
    assert again.verdict == f"stopped  9 of the 9 runs of h-{arm} could not be counted: they are kept"
    found = desk.follow(said)
    assert found.verdict.startswith("found  "), found
    assert desk.follow(found).verdict.startswith("confirmed  1 of 1 candidate")


def test_a_broken_check_of_the_user_s_own_stops_the_stage_it_broke_in(desk: Desk) -> None:
    """The hunt ran before the check was set, `doctor` finds it ready, since it loads, and it raises on every run it is
    asked about."""
    assert desk("hunt", "--name", "h").code == 0
    desk.own_check("tests.test_commands_none_counted:raises")
    assert desk("doctor", yes=False).code == 0
    said = desk("confirm")
    _is_the_stop(said, "confirm-control", 9)
    assert "(the last: your check raised ValueError: no reply to read)" in said.verdict
    assert said.runs == 9
    desk.own_check(None)
    assert desk.follow(desk.follow(said)).verdict.startswith("confirmed  1 of 1 candidate")


def test_a_dead_reference_arm_stops_the_command_and_the_finding_stands(desk: Desk) -> None:
    assert desk("hunt", "--name", "h").code == 0
    said = desk("confirm", broken=(19, 27))
    _is_the_stop(said, "reference-1", 9)
    assert said.nexts == ["poisson-break confirm --hunt h"]
    assert (desk.made.hunt("h") / "findings" / "1.toml").exists()
    answer = desk.follow(said)
    assert (answer.code, answer.runs) == (0, 0) and answer.verdict.startswith("confirmed  "), answer
    more = desk("confirm", "--hunt", "h", "--repeats", "5")
    assert (more.code, more.runs) == (1, 0), more  # refused, as ever: it called no candidate too small to tell


@pytest.mark.parametrize(("dead", "word"), [((9, 9), "confirmed"), ((18, 18), "confirmed"),
                                            ((1, 8), "nothing confirmed"), ((10, 17), "nothing confirmed")])
def test_a_confirm_judges_an_arm_with_a_run_that_counted(desk: Desk, dead: tuple[int, int], word: str) -> None:
    assert desk("hunt", "--name", "h").code == 0
    said = desk("confirm", broken=dead)
    assert (said.code, said.verdict.split("  ")[0]) == (0, word), said


TWO = {"case_list": cases(3, weak_to=["error", "timeout"]), "vary": {"tools": ["error", "timeout"]}}


@pytest.mark.parametrize(("dead", "confirmed"), [((1, 9), 0), ((10, 27), 0), ((19, 27), 1)],
                         ids=["its control", "both candidates", "one candidate of two"])
def test_a_stage_an_earlier_version_finished_with_such_an_arm(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                              capsys: pytest.CaptureFixture[str],
                                                              dead: tuple[int, int], confirmed: int) -> None:
    from poisson_break import confirm as module

    desk = Desk(tmp_path, monkeypatch, capsys, **TWO)
    assert desk("hunt", "--name", "h").verdict.startswith("found  2 candidates")
    with monkeypatch.context() as earlier:
        earlier.setattr(module, "check_counted", lambda *_: None, raising=False)
        was = desk("confirm", broken=dead)
    assert was.code == 0 and f"{confirmed} of 2 candidates" in was.verdict, was
    said = desk("confirm", "--hunt", "h")
    more = desk("confirm", "--hunt", "h", "--repeats", "5")
    assert (said.runs, more.runs) == (0, 0)
    if confirmed:
        assert said.code == 0 and said.verdict.startswith("confirmed  confirm stage 1 of h is already finished"), said
        assert more.code == 1, more  # refused, as ever: it called no candidate too small to tell
    else:
        assert said.code == 3 and said.nexts == [NEW_HUNT] and "nothing confirmed" not in said.out, said
        assert (more.code, more.nexts, more.verdict) == (3, [NEW_HUNT], said.verdict), more


# ---------------------------------------------------------------------------
# recheck
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("old", "broken", "arm"), [((), (1, 9), "recheck-1-1"), (OLD, (1, 9), "recheck-1-1-old"),
                                                    (OLD, (10, 18), "recheck-1-1"), ((), (10, 18), "recheck-1-2")],
                         ids=["the first finding", "the old agent", "beside the old agent", "the second finding"])
def test_a_recheck_stops_where_an_arm_ends_with_no_run_counted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                               capsys: pytest.CaptureFixture[str],
                                                               old: tuple[str, ...], broken: tuple[int, int],
                                                               arm: str) -> None:
    """The next recheck is a new one, whatever of this one was left to run."""
    desk = Desk(tmp_path, monkeypatch, capsys, **TWO)
    assert desk("hunt", "--name", "h").code == 0
    assert desk("confirm").verdict.startswith("confirmed  2 of 2 candidates")
    said = desk("recheck", *old, broken=broken)
    _is_the_stop(said, arm, 9)
    assert (said.runs, said.nexts) == (broken[1], [" ".join(["poisson-break recheck --hunt h", *old])])
    again = desk.follow(said)
    assert (again.code, again.runs) == (0, 36 if old else 18), again
    assert "plan  recheck 2 findings" in again.out and "h-recheck-2-1" in again.out, again
    assert again.verdict.startswith("rechecked  "), again


def test_a_recheck_goes_on_past_an_arm_with_a_run_that_counted(desk: Desk) -> None:
    assert desk("hunt", "--name", "h").code == 0
    assert desk("confirm").code == 0
    said = desk("recheck", broken=(1, 8))
    assert (said.code, said.runs) == (0, 9) and said.verdict.startswith("rechecked  "), said


@pytest.mark.parametrize(("command", "arm", "broken"), [("confirm", "reference-1", (21, 99)),
                                                         ("recheck", "recheck-1-1", (1, 99))])
def test_after_the_tenth_rule_an_arm_the_hunt_can_do_without_names_its_own_command(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], command: str, arm: str,
        broken: tuple[int, int]) -> None:
    """Ten runs is where the tenth rule first looks, and it is all of the arm: the hunt is not over for that."""
    desk = Desk(tmp_path, monkeypatch, capsys, cases(5, weak_to=["error"]), confirm={"repeats": 2})
    assert desk("hunt", "--name", "h").code == 0
    if command == "recheck":
        assert desk("confirm").code == 0
    said = desk(command, broken=broken)
    _is_the_stop(said, arm, 10)
    assert said.nexts == [f"poisson-break {command} --hunt h"]
    after = desk.follow(said)
    assert (after.code, after.verdict.split("  ")[0]) == (0, f"{command}ed"), after


def _dead_reference(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
                    *, both: bool = False) -> Desk:
    """Two findings confirmed; no run of the first one's reference arm was counted, nor, with `both`, of the other's."""
    desk = Desk(tmp_path, monkeypatch, capsys, **TWO)
    assert desk("hunt", "--name", "h").code == 0
    _is_the_stop(desk("confirm", broken=(28, 36)), "reference-1", 9)
    again = desk("confirm", "--hunt", "h", broken=(1, 9) if both else None)
    assert (again.code, again.runs) == (3 if both else 0, 9), again
    return desk


def _printed(said: Said) -> dict[str, Any]:
    """The last document of a command run with `--json`."""
    document: dict[str, Any] = json.JSONDecoder().raw_decode(said.out[said.out.rindex('{\n  "schema"'):])[0]
    return document


def test_a_finding_whose_reference_has_no_run_counted_is_named_and_the_others_are_rechecked(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    desk = _dead_reference(tmp_path, monkeypatch, capsys)
    why = "none of the 9 runs of h-reference-1 was counted"
    (first, second) = ("tool:lookup_order#1=timeout", "tool:lookup_order#1=error")
    for number in ("1", "2"):  # a finished recheck is followed by a new one, as ever
        said = desk("recheck")
        assert (said.code, said.runs) == (0, 9), said
        plan, result = said.out.split("\nrechecked  ")
        assert f"findings       2 {second}" in plan and "recheck 1 finding on" in plan, plan
        for part in (plan, result):
            assert " ".join(f"not rechecked  1 {first}: {why}".split()) in " ".join(part.split()), part
        assert f"h-recheck-{number}-2 " in result and f"h-recheck-{number}-1 " not in result, result

    left = [{"number": 1, "condition": first, "why": why}]
    planned = _printed(desk("recheck", "--dry-run", "--json", yes=False))
    assert (planned["findings"], planned["runs"], planned["not_rechecked"]) == ([2], 9, left)
    document = _printed(desk("recheck", "--json"))
    assert ([one["number"] for one in document["findings"]], document["not_rechecked"]) == ([2], left)


def test_strict_does_not_pass_a_finding_it_could_not_recheck(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """`--check` fails on a finding that fails more, and `--strict` on one it cannot tell about."""
    desk = _dead_reference(tmp_path, monkeypatch, capsys)
    monkeypatch.setenv("BREAK_TEST_MENDED", "1")
    assert desk("recheck", "--check").code == 0
    assert desk("recheck", "--check", "--strict").code == 4


def test_a_recheck_beside_the_old_agent_needs_no_reference_run(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    said = _dead_reference(tmp_path, monkeypatch, capsys)("recheck", *OLD)
    assert (said.code, said.runs) == (0, 36) and "of 2 findings" in said.verdict, said
    assert "not rechecked" not in said.out


def test_a_recheck_with_nothing_it_can_compare_is_refused_before_any_run(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    from poisson_break.confirm import ConfirmError, recheck
    from tests.commands_support import opened

    desk = _dead_reference(tmp_path, monkeypatch, capsys, both=True)
    for words in ((), ("--dry-run",)):
        assert desk("recheck", *words)[0::2] == (1, 0)
    with pytest.raises(ConfirmError, match="none of the 9 runs of h-reference-1 was counted") as refused:
        recheck(opened(desk.made, "h"))
    assert refused.value.reason == "unfinished"
    assert desk("recheck", *OLD).code == 0


def test_a_recheck_with_a_reference_run_missing_is_refused_before_its_plan(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """The confirm stopped at the first finding's reference runs, before it made the second's."""
    desk = Desk(tmp_path, monkeypatch, capsys, **TWO)
    assert desk("hunt", "--name", "h").code == 0
    assert desk("confirm", broken=(28, 36)).code == 3
    for words in ((), ("--dry-run",)):
        said = desk("recheck", *words)
        assert (said.code, said.runs, said.out) == (1, 0, ""), said
    assert desk("recheck", *OLD).code == 0


@pytest.mark.parametrize(("then", "now"), [((29, 36), (1, 8)), ((28, 35), (2, 9))], ids=["the last case now", "the first case now"])
def test_a_finding_that_shares_no_counted_case_with_its_reference_is_named_and_the_others_are_shown(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
        then: tuple[int, int], now: tuple[int, int]) -> None:
    desk = Desk(tmp_path, monkeypatch, capsys, **TWO)
    assert desk("hunt", "--name", "h").code == 0
    assert desk("confirm", broken=then).code == 0
    said = desk("recheck", broken=now)
    why = "no case has a counted run in both h-reference-1 and h-recheck-1-1"
    first = "tool:lookup_order#1=timeout"
    assert (said.code, said.runs) == (0, 18) and "of 1 finding " in said.verdict, said
    assert f"not rechecked 1 {first}: {why}" in " ".join(said.out.split()), said
    assert "h-recheck-1-2 " in said.out and "h-recheck-1-1 --" not in said.out, said
    monkeypatch.setenv("BREAK_TEST_MENDED", "1")  # so `--strict` has only the first finding to fail on
    document = _printed(desk("recheck", "--json", "--check", "--strict", broken=now))
    assert [(one["number"], one["phrase"]) for one in document["findings"]] == [(2, "fails less")]
    assert not document["passed"]
    assert document["not_rechecked"] == [{"number": 1, "condition": first, "why": why.replace("k-1-1", "k-2-1")}]


def test_a_recheck_that_shares_no_counted_case_with_any_reference_says_so(
        desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_break.confirm import ConfirmError, recheck
    from tests.commands_support import opened

    assert desk("hunt", "--name", "h").code == 0
    assert desk("confirm", broken=(20, 27)).code == 0
    made = len(desk.made.runs())
    monkeypatch.setenv("BREAK_TEST_BROKEN_RUNS", f"{made + 1}-{made + 8}")
    with pytest.raises(ConfirmError, match="no finding could be compared: for finding 1, no case has a counted "
                                           "run in both h-reference-1 and h-recheck-1-1. The runs are kept"):
        recheck(opened(desk.made, "h"))


def test_the_plan_of_a_recheck_counts_the_runs_it_makes_after_a_later_finding(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """A finding confirmed after a finished recheck is no part of it, so the next one is new and runs every finding."""
    desk = Desk(tmp_path, monkeypatch, capsys, **TWO)
    assert desk("hunt", "--name", "h").code == 0
    assert desk("confirm", broken=(19, 26)).verdict.startswith("confirmed  1 of 2 candidates")
    assert desk("recheck").runs == 9
    assert "confirmed  1 of 1 candidate" in desk("confirm", "--repeats", "5").out
    planned = _printed(desk("recheck", "--dry-run", "--json", yes=False))
    said = desk("recheck")
    assert (said.code, said.runs) == (0, 9 + 15), said
    assert "plan  recheck 2 findings" in said.out and "h-recheck-2-1" in said.out, said
    assert (planned["findings"], planned["runs"]) == ([1, 2], said.runs)


# ---------------------------------------------------------------------------
# what does not change
# ---------------------------------------------------------------------------


def test_the_findings_of_a_hunt_whose_control_has_no_run_counted_are_listed(desk: Desk) -> None:
    assert desk("hunt", "--name", "h", broken=(1, 99)).code != 1
    said = desk("findings", "--hunt", "h", yes=False)
    assert (said.code, said.verdict) == (0, "ok  0 findings in h"), said
