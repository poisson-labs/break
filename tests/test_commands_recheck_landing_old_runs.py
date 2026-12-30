"""The note beside `recheck --old MODULE:NAME` says no more than the runs do: whose runs they are, and what to do where a
change landed in none of them.

**Whose runs.** A recheck cut short and finished with another old agent has runs of both. The note names the agent the
stored runs of that finding were made by, as each run's record says, and not the one typed last. Where the records name
two, or some name none, as those of an older Break do, it says `the old agent`, and gives no advice.

**What to do.** A change at a rate can miss every run by the draw alone, and then the agent made the call and there is
no copy to mend. A change that landed in a run that was not counted did reach the agent's tool. So the advice stands only
beside a change on a numbered call that landed in no old run, counted or not.
"""

from __future__ import annotations

from typing import Any

import pytest

from tests.commands_support import Project, json_document
from tests.landing_support import (
    COPIED_DESK, FIRST, INVOICE, OLD_DESK, SECOND, THIRD, TWO, by_number, counts, play, rewritten, said_notes, scripted)
from tests.look_support import Ran

ONE_TOOL = (". Either it never makes this call, or Break does not reach its copy of the tool: have it import the tool "
            "your agent calls in place of its copy, and Break reaches both")
A_TOOL = (". Either it never makes such a call, or Break does not reach its copy of a tool: have it import the tools "
          "your agent calls in place of its copies, and Break reaches both")


def one(number: int, condition: str, old: str) -> str:
    return (f"finding {number} ({condition}): this change landed in no run of {old}, so its runs do not show what that "
            "agent does when it lands")


def several(number: int, condition: str, old: str) -> str:
    return (f"finding {number} ({condition}): these changes landed together in no run of {old}, so its runs do not show "
            "what that agent does when they land together")


def targets(proj: Project, arm: str) -> list[Any]:
    from tests.commands_support import stored

    return [row["meta"]["poisson_break"].get("target") for row in stored(proj, "desk-1", arm)]


# ---------------------------------------------------------------------------
# whose runs they are
# ---------------------------------------------------------------------------

EVERY = (FIRST, SECOND, THIRD, INVOICE, TWO)


def nameless(row: dict[str, Any]) -> None:
    """A stored run as a Break that did not write the agent down left it."""
    del row["meta"]["poisson_break"]["target"]


@pytest.fixture(scope="module")
def finished_by_another(tmp_path_factory: pytest.TempPathFactory) -> tuple[Project, Ran, Ran]:
    """A recheck begun beside one old agent, cut in the old arm of finding 4, and finished beside another. None of the
    old runs has a call. The records of finding 1's old arm name no agent, and those of finding 2's name one in five
    runs of nine."""
    proj = scripted(tmp_path_factory.mktemp("another"), EVERY, orders=3, repeats=3)
    play(proj, ("confirm", "--yes"), ["o."] * 9, *[["ioooox"] * 9] * 10)
    old, new = ["."] * 9, ["ioooox"] * 9
    words = ("recheck", "--yes", "--old")
    play(proj, (*words, COPIED_DESK), old, new, old, new, old, new, ["."] * 4 + ["^"], exit="interrupted")
    rewritten(proj, "recheck-1-1-old", lambda _, row: nameless(row))
    rewritten(proj, "recheck-1-2-old", lambda at, row: nameless(row) if at < 4 else None)
    text = play(proj, (*words, OLD_DESK), ["."] * 5, new, old, new)
    again = play(proj, (*words, OLD_DESK, "--json"), *(old, new) * 5)
    return proj, text, again


def test_the_note_names_the_agent_that_made_the_stored_runs(finished_by_another: tuple[Project, Ran, Ran]) -> None:
    """Finding 3 has nine runs of the first agent, 4 has some of each, and 5 has nine of the second, which was typed."""
    proj, text, _ = finished_by_another
    made = [set(targets(proj, f"recheck-1-{number}-old")) for number in (1, 2, 3, 4, 5)]
    assert made == [{None}, {None, COPIED_DESK}, {COPIED_DESK}, {COPIED_DESK, OLD_DESK}, {OLD_DESK}]
    assert said_notes(text) == [
        one(1, FIRST, "the old agent"), one(2, SECOND, "the old agent"), one(3, THIRD, COPIED_DESK) + ONE_TOOL,
        one(4, INVOICE, "the old agent"), several(5, TWO, OLD_DESK) + A_TOOL]


def test_where_one_agent_made_them_all_it_is_the_one_typed(finished_by_another: tuple[Project, Ran, Ran]) -> None:
    _, _, again = finished_by_another
    notes = [one(1, FIRST, OLD_DESK) + ONE_TOOL, one(2, SECOND, OLD_DESK) + ONE_TOOL, one(3, THIRD, OLD_DESK) + ONE_TOOL,
             one(4, INVOICE, OLD_DESK) + ONE_TOOL, several(5, TWO, OLD_DESK) + A_TOOL]
    assert said_notes(again) == notes and json_document(again)["notes"] == notes


# ---------------------------------------------------------------------------
# a change at a rate
# ---------------------------------------------------------------------------

RATE = "tool:lookup_order~0.5=error"
WITH_INVOICE = f"{INVOICE} + {RATE}"
WITH_REFUND = f"tool:create_refund#1=error + {RATE}"


def test_a_change_at_a_rate_that_landed_in_no_old_run_has_no_advice(tmp_path: Any) -> None:
    """Findings 1 and 2: what did not land is at a rate. The others: a numbered call that did not land has its advice,
    beside a rate that landed (3), beside one that did not (4), and alone (5)."""
    proj = scripted(tmp_path, (RATE, WITH_INVOICE, WITH_REFUND, f"tool:create_refund#2=error + {RATE}", FIRST), orders=3,
                    repeats=3)
    looks = "o" * 12
    whole = [f"irr{looks}x"] * 9
    play(proj, ("confirm", "--yes"), ["o."] * 9, *[whole] * 10)
    ran = play(proj, ("recheck", "--yes", "--old", OLD_DESK, "--json"),
               ["i."] * 9, whole, ["i."] * 9, whole, [f"{looks}."] * 9, whole, ["r."] * 9, whole, ["i."] * 9, whole)
    listed = by_number(json_document(ran))
    assert all(found["landing_now"]["landed"] for found in listed.values()), ran
    each = {number: [change["landed"] for change in found["landing_before"]["changes"]] for number, found in listed.items()}
    assert each[1] == [0] and each[2] == [9, 0] and each[4] == [0, 0] and each[5] == [0], each
    assert each[3][0] == 0 < each[3][1], each
    for number, found in listed.items():
        assert found["landing_before"] == counts(proj, f"recheck-1-{number}-old", found["condition"]), number
    said = [one(1, RATE, OLD_DESK), several(2, WITH_INVOICE, OLD_DESK), several(3, WITH_REFUND, OLD_DESK) + A_TOOL,
            several(4, f"tool:create_refund#2=error + {RATE}", OLD_DESK) + A_TOOL, one(5, FIRST, OLD_DESK) + ONE_TOOL]
    assert said_notes(ran) == said and json_document(ran)["notes"] == said


# ---------------------------------------------------------------------------
# a call made in a run that was not counted
# ---------------------------------------------------------------------------


def test_a_change_that_landed_in_an_old_run_not_counted_has_no_advice(tmp_path: Any) -> None:
    """Findings 1 and 2: the one old run that made the call was not counted, so the agent does make it and Break does
    reach its tool. In 3 the invoice was read in that run and the second look-up in none. In 4 that run made no call."""
    proj = scripted(tmp_path, (FIRST, f"tool:create_refund#1=error + {FIRST}", TWO, THIRD), orders=3, repeats=3)
    whole = ["iroooox"] * 9
    play(proj, ("confirm", "--yes"), ["o."] * 9, *[whole] * 8)
    ran = play(proj, ("recheck", "--yes", "--old", OLD_DESK, "--json"),
               ["i."] * 8 + ["o?"], whole, ["r."] * 8 + ["o?"], whole, ["o."] * 8 + ["io?"], whole, ["o."] * 8 + ["?"], whole)
    listed = by_number(json_document(ran))
    assert all((found["landing_before"]["landed"], found["landing_before"]["not_counted"]) == (0, 1)
               for found in listed.values()), ran
    said = [one(1, FIRST, OLD_DESK), several(2, f"tool:create_refund#1=error + {FIRST}", OLD_DESK),
            several(3, TWO, OLD_DESK) + A_TOOL, one(4, THIRD, OLD_DESK) + ONE_TOOL]
    assert said_notes(ran) == [note.replace("in no run of", "in no counted run of") for note in said]
