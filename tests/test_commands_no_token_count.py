"""What the commands do and print when a run gives no token count, under a cap in dollars (#98).

`hunt`, `confirm` and `recheck` are run in this process, through `main`, on the desk of `tests/commands_targets.py`, each
run that gives a count priced at $0.001. Held here:

- a hunt whose agent crashes under a fault is stopped at each of its runs in turn, by Ctrl-C and by a kill, and taken up:
  it ends as the same hunt left to run ends, whether that is a finished search, the cap, or no token count at all;
- `confirm` and `recheck` stay under the cap by what the agent really made, though most of their runs give no count;
- no total reads `$0.00` for runs nobody could price, one with estimates in it says so, and a plan whose control gave no
  count says the cost is unknown;
- a side priced at 0 needs no count: the three commands run to their end, and their totals are no estimate;
- a stop for no token count says so in its sentence and under `--json`, exits 3, and names the same hunt next: taken
  up, it makes one run, and goes on from there once the agent gives its count.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import cases, settings_text
from tests.test_hunt_taken_up_at_every_stop import (
    NAME,
    PRICE,
    Folder,
    Killed,
    _ctrl_c,
    _killed_before_stored,
    _own_path,
    _rounded,
    _stopping,
)

__all__ = ["_own_path"]  # the fixture that puts the import path back, for every test here too

COUNTS = [100, 0]
LIMITS = {"hours": 2, "input_per_million": 10, "output_per_million": 10}

#: Under `error` the agent falls over, and gives no count; under anything else it gives one.
CRASHES = cases(3, crash_to=["error"], tokens=COUNTS)
#: It falls over on every run, whatever is changed.
ALWAYS = cases(6, crash=True)
#: It comes back every time, and never gives a count.
SILENT = cases(3, weak_to=["error"])


class Desk(Folder):
    """A project folder with its own cases and settings; `dollars` as `None` leaves the prices out."""

    def __init__(self, root: Path, monkeypatch: pytest.MonkeyPatch, case_list: list[dict[str, Any]],
                 dollars: float | None, **over: Any) -> None:
        self.over = over
        super().__init__(root, over.pop("strategy", "screen"), monkeypatch)
        (root / "cases.jsonl").write_text("".join(json.dumps(case) + "\n" for case in case_list), encoding="utf-8")
        self.price(dollars)

    def price(self, dollars: float | None) -> None:
        limits = {"hours": 2} if dollars is None else {**LIMITS, **self.over.get("limits", {}), "dollars": dollars}
        search = {"strategy": self.strategy, "runs": 60, "cases_per_condition": 2, **self.over.get("search", {})}
        (self.root / "break.toml").write_text(
            settings_text(search=search, confirm={"candidates": 2, "repeats": 3}, limits=limits,
                          fails=self.over.get("fails")), encoding="utf-8")


def ended(desk: Desk, ran: tuple[int, str]) -> dict[str, Any]:
    """The end of a hunt: its exit code, its document and what it left. A total's last digit is rounded away."""
    return {"code": ran[0], "document": _rounded(json.loads(ran[1])), "stored": desk.stored(),
            "candidates": desk.text("candidates.json"), "proposals": desk.text("proposals.jsonl")}


# ---------------------------------------------------------------------------
# stopped at every run, and taken up
# ---------------------------------------------------------------------------

HUNTS: dict[str, tuple[list[dict[str, Any]], float, dict[str, Any], tuple[int, str]]] = {
    "to its end": (CRASHES, 100.0, {}, (0, "found")),
    "to its end, random": (CRASHES, 100.0, {"strategy": "random"}, (0, "found")),
    "to the cap": (CRASHES, PRICE * 13.5, {}, (3, "dollars")),
    "to the cap, random": (CRASHES, PRICE * 13.5, {"strategy": "random"}, (3, "dollars")),
    "to ten that gave none": (ALWAYS, 100.0, {}, (3, "no token count")),
    "to ten that gave none, the crash check off": (ALWAYS, 100.0, {"fails": {"checks": ["hung"]}},
                                                   (3, "no token count")),
}


@pytest.mark.parametrize("which", HUNTS)
def test_stopped_at_any_run_and_taken_up_it_ends_as_the_hunt_left_to_run(which: str, tmp_path: Path,
                                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    case_list, dollars, over, (code, how) = HUNTS[which]
    whole = Desk(tmp_path / "whole", monkeypatch, case_list, dollars, **over)
    end = ended(whole, whole.new())
    assert (end["code"], end["document"].get("reason", end["document"]["verdict"])) == (code, how), end["document"]
    runs = whole.made()
    assert runs >= 10 and (which.startswith("to ten") or runs > 12)

    for stop, exits in ((_ctrl_c, None), (_killed_before_stored, Killed)):
        for at in range(1, runs + 1):
            desk = Desk(tmp_path / f"{stop.__name__}-{at}", monkeypatch, case_list, dollars, **over)
            with _stopping(monkeypatch, at, stop):
                if exits is None:
                    assert desk.new()[0] == 130
                else:
                    with pytest.raises(exits):
                        desk.new()
            assert ended(desk, desk.again()) == end, f"{stop.__name__} at run {at}"


def test_a_hunt_stopped_at_its_cap_and_taken_up_as_it_was_stops_again_and_makes_no_run(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    desk = Desk(tmp_path / "cap", monkeypatch, CRASHES, PRICE * 13.5)
    first = ended(desk, desk.new())
    made = desk.made()
    assert first["code"] == 3
    assert ended(desk, desk.again()) == first and desk.made() == made


def test_a_hunt_stopped_for_no_token_count_and_taken_up_as_it_was_makes_one_run_and_stops_again(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    desk = Desk(tmp_path / "silent", monkeypatch, SILENT, 5.0)
    first = json.loads(desk.new()[1])
    assert (first["reason"], first["kept"], desk.made()) == ("no token count", 1, 1)
    for kept in (2, 3):
        code, out = desk.again()
        again = json.loads(out)
        assert (code, again["reason"], again["kept"], desk.made()) == (3, "no token count", kept, kept)


def test_a_hunt_stopped_for_no_token_count_goes_on_once_the_agent_gives_its_count(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Mended, the hunt taken up ends as the hunt of an agent that always gave its count: the same rows in every arm
    and the same candidates. Its first run, stored with no count, is in the total as an estimate."""
    mended = cases(3, weak_to=["error"], tokens=COUNTS)
    whole = Desk(tmp_path / "whole", monkeypatch, mended, 5.0)
    end = ended(whole, whole.new())
    assert end["code"] == 0

    desk = Desk(tmp_path / "silent", monkeypatch, SILENT, 5.0)
    assert desk.new()[0] == 3 and desk.made() == 1
    (desk.root / "cases.jsonl").write_text("".join(json.dumps(case) + "\n" for case in mended), encoding="utf-8")
    code, out = desk.again()
    document = json.loads(out)
    assert (code, document["verdict"], desk.made()) == (0, end["document"]["verdict"], whole.made())
    assert (desk.stored(), desk.text("candidates.json")) == (end["stored"], end["candidates"])
    assert document["no_token_count"] == 1 and document["dollars"] == pytest.approx(whole.made() * PRICE)


# ---------------------------------------------------------------------------
# the cap, by what the agent really made
# ---------------------------------------------------------------------------


def test_confirm_and_recheck_stay_under_the_cap_though_their_runs_crash(tmp_path: Path,
                                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    """The candidate is the fault that crashes the agent, so half of confirm's arms and all of a recheck's give no
    count. Every run really costs $0.001: the runs made, at that price, are never past the cap."""
    desk = Desk(tmp_path / "project", monkeypatch, CRASHES, 100.0)
    assert desk.new()[0] == 0
    hunted = desk.made()

    desk.price(PRICE * (hunted + 12.5))
    code, out = desk.run("confirm", "--yes", "--json")
    stop = json.loads(out)
    assert (code, stop["reason"], stop["arm"]) == (3, "dollars", f"{NAME}-confirm-1"), out
    assert desk.made() == hunted + 12, "nine of its control, then three that crash, each at the dearest run"

    desk.price(100.0)
    code, out = desk.run("confirm", "--yes", "--json")
    assert code == 0 and json.loads(out)["findings"] == [1], out
    confirmed = desk.made()

    desk.price(PRICE * (confirmed + 4.5))
    code, out = desk.run("recheck", "--yes", "--json")
    stop = json.loads(out)
    assert (code, stop["reason"], stop["kept"]) == (3, "dollars", 4), out
    assert desk.made() == confirmed + 4


# ---------------------------------------------------------------------------
# what is printed
# ---------------------------------------------------------------------------


def test_a_total_with_estimates_in_it_says_at_least_and_how_many(tmp_path: Path,
                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    desk = Desk(tmp_path / "project", monkeypatch, CRASHES, 100.0)
    code, out = desk.run("hunt", "--yes", "--name", NAME)
    silent = sum(row[3] is not None and row[4] == "crashed" for arm in desk.stored().values() for row in arm)
    made = desk.made()
    assert code == 0 and silent == 2
    first = next(line for line in out.splitlines() if line.startswith("found"))
    assert first == f"found  1 candidate in {made} runs (at least ${made * PRICE:.3f}: 2 runs gave no token count)"
    assert re.search(r"^  control .* · \$0\.0010 a run$", out, re.MULTILINE), out

    document = json.loads(desk.again()[1])
    assert document["dollars"] == pytest.approx(made * PRICE) and document["no_token_count"] == 2


def test_confirm_and_recheck_say_what_the_hunt_cost_under_json_as_hunt_does(tmp_path: Path,
                                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    """Where prices are set: `dollars`, over every run the hunt has stored, and `no_token_count` when it is not 0."""
    desk = Desk(tmp_path / "project", monkeypatch, CRASHES, 100.0)
    assert desk.new()[0] == 0
    for verb in ("confirm", "recheck"):
        code, out = desk.run(verb, "--yes", "--json")
        document = json.loads(out)
        silent = sum(row[3] is not None and row[4] == "crashed" for arm in desk.stored().values() for row in arm)
        assert code == 0 and "reason" not in document, out
        assert document["dollars"] == pytest.approx(desk.made() * PRICE), verb
        assert document["no_token_count"] == silent > 2, verb


def test_confirm_and_recheck_whose_runs_all_gave_a_count_say_dollars_alone(tmp_path: Path,
                                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    desk = Desk(tmp_path / "project", monkeypatch, cases(3, weak_to=["error"], tokens=COUNTS), 100.0)
    assert desk.new()[0] == 0
    for verb in ("confirm", "recheck"):
        document = json.loads(desk.run(verb, "--yes", "--json")[1])
        assert document["dollars"] == pytest.approx(desk.made() * PRICE) and "no_token_count" not in document, verb


def test_with_no_prices_confirm_and_recheck_say_nothing_of_money(tmp_path: Path,
                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    """Their documents are then as they were."""
    desk = Desk(tmp_path / "project", monkeypatch, cases(3, weak_to=["error"], tokens=COUNTS), None)
    assert desk.new()[0] == 0
    for verb in ("confirm", "recheck"):
        document = json.loads(desk.run(verb, "--yes", "--json")[1])
        assert "dollars" not in document and "no_token_count" not in document, verb


def test_a_total_with_no_estimate_in_it_is_as_it_was(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    desk = Desk(tmp_path / "project", monkeypatch, cases(3, weak_to=["error"], tokens=COUNTS), 100.0)
    code, out = desk.run("hunt", "--yes", "--name", NAME)
    made = desk.made()
    assert code == 0 and f"in {made} runs (${made * PRICE:.3f})\n" in out, out
    assert "no_token_count" not in json.loads(desk.again()[1])


@pytest.mark.parametrize(("free", "tokens"), [("input_per_million", [None, 100]), ("output_per_million", [100, None])])
def test_with_one_side_priced_at_0_the_other_side_is_a_count(free: str, tokens: Any, tmp_path: Path,
                                                            monkeypatch: pytest.MonkeyPatch) -> None:
    desk = Desk(tmp_path / "project", monkeypatch, cases(3, weak_to=["error"], tokens=tokens), 100.0, limits={free: 0})
    code, out = desk.run("hunt", "--yes", "--name", NAME)
    made = desk.made()
    assert code == 0 and f"in {made} runs (${made * PRICE:.3f})\n" in out, out
    document = json.loads(desk.again()[1])
    assert document["dollars"] == pytest.approx(made * PRICE) and "no_token_count" not in document
    for verb in ("confirm", "recheck"):
        code, out = desk.run(verb, "--yes", "--json")
        assert json.loads(out)["schema"].startswith("poisson_break") and "reason" not in json.loads(out), out
        assert desk.made() > made, verb
        made = desk.made()


def test_a_hunt_nobody_could_price_says_its_cost_is_unknown_and_never_nothing(tmp_path: Path,
                                                                            monkeypatch: pytest.MonkeyPatch) -> None:
    """Made with no prices, then given them: what it stored holds no count. Taken up it has nothing to run, so it prints
    its result; `confirm` has, so it says so in its plan, makes one run, which gives no count either, and stops."""
    desk = Desk(tmp_path / "project", monkeypatch, SILENT, None)
    code, unpriced = desk.run("hunt", "--yes", "--name", NAME)
    assert code == 0 and "$" not in unpriced and "token" not in unpriced, unpriced
    made = desk.made()
    desk.price(5.0)

    code, out = desk.run("hunt", "--hunt", NAME, "--yes")
    assert code == 0 and "$0.00" not in out, out
    assert f"in {made} runs (cost unknown: {made} runs gave no token count)" in out
    assert re.search(r"^  control .* · cost unknown$", out, re.MULTILINE), out
    assert re.search(r"^  estimate +\d+ runs, cost unknown, from the control stage, where no run gave a token count$",
                     out, re.MULTILINE), out
    document = json.loads(desk.again()[1])
    assert (document["dollars"], document["no_token_count"]) == (None, made)

    code, plan = desk.run("confirm", "--dry-run", "--json")
    assert code == 0 and json.loads(plan)["dollars"] is None and "cost unknown" in json.loads(plan)["estimate"]
    code, out = desk.run("confirm", "--yes", "--json")
    stop = json.loads(out)
    assert (code, stop["reason"], stop["kept"], desk.made()) == (3, "no token count", 1, made + 1), out

    desk.price(None)
    assert desk.run("confirm", "--yes")[0] == 0, "with the prices taken out it goes on"


def test_the_stop_says_why_and_what_to_run_next(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    desk = Desk(tmp_path / "project", monkeypatch, SILENT, 0.1)
    code, out = desk.run("hunt", "--yes", "--name", NAME)
    lines = out.splitlines()
    first = next(line for line in lines if line.startswith("stopped"))
    assert code == 3 and desk.made() == 1
    assert first == ("stopped  the agent gives no token count, so the cap of $0.10 cannot be held: hand back tokens_in and "
                     "tokens_out, or take the prices and the cap out of [limits], and go on with this one "
                     f"(1 run of {NAME}-control is kept)")
    assert [line.split("next: ")[1] for line in lines if "next: " in line] == [f"poisson-break hunt --hunt {NAME}"]
    assert json.loads(desk.again()[1])["reason"] == "no token count"

    desk.price(None)
    assert desk.again()[0] == 0, "with the prices taken out it goes on"


# ---------------------------------------------------------------------------
# an agent mended after the hunt, before `confirm` and `recheck`
# ---------------------------------------------------------------------------


def test_confirm_and_recheck_go_on_from_a_hunt_made_before_the_agent_gave_its_count(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The hunt ran with no prices on an agent that gave no count. With prices, a cap and the agent mended, `confirm`
    and then `recheck` make their first run, are priced by it, and run to their end."""
    desk = Desk(tmp_path / "project", monkeypatch, SILENT, None)
    assert desk.run("hunt", "--yes", "--name", NAME)[0] == 0
    hunted = desk.made()
    desk.price(5.0)
    (desk.root / "cases.jsonl").write_text(
        "".join(json.dumps(case) + "\n" for case in cases(3, weak_to=["error"], tokens=COUNTS)), encoding="utf-8")

    code, out = desk.run("confirm", "--yes", "--json")
    assert code == 0 and json.loads(out)["findings"] == [1], out
    confirmed = desk.made()
    assert confirmed > hunted
    code, out = desk.run("recheck", "--yes", "--json")
    assert "reason" not in json.loads(out) and desk.made() > confirmed, out
