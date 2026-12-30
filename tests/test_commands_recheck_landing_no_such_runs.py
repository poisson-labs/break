"""Where a finding's file was edited to another condition, its reference runs hold none of the condition, which is not
the same as runs the change missed. The note of `recheck` then says nothing of the runs before, and the line `before` is
empty. A condition written another way is the same condition, and its reference runs are counted.
"""

from __future__ import annotations

from tests.commands_support import Project, json_document
from tests.landing_support import FIRST, HUNT, INVOICE, SECOND, THIRD, TWO, by_number, counts, landed_pairs, play, said_notes, scripted

NEVER = f"{INVOICE} + tool:lookup_order#4=error"
RATE = "tool:lookup_order~0.5=error"


def edited(proj: Project, number: int, before: str, after: str) -> None:
    path = proj.hunt(HUNT) / "findings" / f"{number}.toml"
    text = path.read_text(encoding="utf-8")
    assert f'condition = "{before}"' in text
    path.write_text(text.replace(f'condition = "{before}"', f'condition = "{after}"'), encoding="utf-8")


def test_a_note_says_nothing_of_runs_that_were_never_made(tmp_path) -> None:
    """Findings 1, 2 and 3 were edited to a condition no run before had; one of 3's new runs is not counted. Finding 4
    was not edited, and landed in none of its new runs. Finding 5 was written another way."""
    proj = scripted(tmp_path, (FIRST, TWO, INVOICE, SECOND, RATE), orders=3, repeats=3)
    whole = ["ioooooooox"] * 9
    play(proj, ("confirm", "--yes"), ["o."] * 9, *[whole] * 10)
    for number, before, after in ((1, FIRST, THIRD), (2, TWO, NEVER), (3, INVOICE, THIRD), (5, RATE, RATE.replace("0.5", "0.50"))):
        edited(proj, number, before, after)
    now = ["ox"] * 9, ["iox"] * 9, ["ox"] * 8 + ["o?"], ["ox"] * 9, whole
    said = [f"finding 1 ({THIRD}): this change landed in no run now, so the new runs do not show what your agent does when it "
            "lands",
            f"finding 2 ({NEVER}): these changes landed together in no run now, so the new runs do not show what your agent "
            "does when they land together",
            f"finding 3 ({THIRD}): this change landed in no counted run now, so the new runs do not show what your agent does "
            "when it lands",
            f"finding 4 ({SECOND}): this change landed in 9 runs before and in no run now, so the new runs do not show what "
            "your agent does when it lands"]
    text, machine = play(proj, ("recheck", "--yes"), *now), play(proj, ("recheck", "--yes", "--json"), *now)
    assert said_notes(text) == said and said_notes(machine) == said and json_document(machine)["notes"] == said
    pairs, listed = landed_pairs(text), by_number(json_document(machine))
    assert [pairs[number][0] for number in (1, 2, 3, 4)] == ["", "", "", "in 9 of 9 runs"], text
    assert [listed[number]["landing_before"]["runs"] for number in (1, 2, 3, 4, 5)] == [0, 0, 0, 9, 9]
    assert listed[5]["landing_before"] == counts(proj, "reference-5", RATE) and listed[5]["landing_before"]["landed"]
