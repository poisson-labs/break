"""A note is one line in a document's `notes`, as it is on stderr: a line break or a tab in a setting's value is written
there as the screen writes it. The condition in the document's other keys keeps the value as it is.
"""

from __future__ import annotations

from tests.commands_support import json_document
from tests.landing_support import OLD_DESK, SECOND, by_number, play, said_notes, scripted

TONE = "short\nand\tplain"
CONDITION = f"env:tone={TONE} + {SECOND}"
SHOWN = f"env:tone=short and\\tplain + {SECOND}"


def test_a_note_is_one_line_in_the_document_too(tmp_path) -> None:
    proj = scripted(tmp_path, [CONDITION], orders=3, repeats=3, env={"tone": [TONE]})
    first = play(proj, ("confirm", "--yes", "--json"), ["o."] * 9, ["ox"] * 9, ["ox"] * 9)
    now = play(proj, ("recheck", "--yes", "--json"), ["ox"] * 9)
    old = play(proj, ("recheck", "--yes", "--old", OLD_DESK, "--json"), ["o."] * 9, ["oox"] * 9)
    for ran, opens in ((first, f"candidate 1 ({SHOWN}): "), (now, f"finding 1 ({SHOWN}): "), (old, f"finding 1 ({SHOWN}): ")):
        document = json_document(ran)
        (note,) = document["notes"]
        assert note.startswith(opens) and [note] == said_notes(ran), ran
        assert by_number(document)[1]["condition"] == CONDITION
