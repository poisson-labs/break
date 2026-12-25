"""A bad condition name of any length is refused at once, in one line that a terminal can show.

The line quotes the start of what was written. A name of ordinary length is quoted whole and may be told the nearest one,
as `test_changes_names.py` holds.
"""

from __future__ import annotations

import time
from typing import Any

import pytest

from tests.changes_support import changes

MANY = 100_000
ENV = {"inventory": ("full", "empty")}
#: Names no catalogue reads, each written `n` characters long.
BAD: dict[str, Any] = {
    "a fault": lambda n: "tool:x#1=" + "a" * n,
    "a tool": lambda n: "tool:" + "x" * n + "#1=eror",
    "a tool no tool is called": lambda n: "tool:" + "!" * n + "#1=error",
    "a rate": lambda n: "tool:x~" + "9" * n + "=error",
    "a rate that is no number": lambda n: "tool:x~" + "z" * n + "=error",
    "a call": lambda n: "tool:x#" + "9" * n + "=error",
    "a position": lambda n: "tool:x#" + "z" * n + "=error",
    "the start of a range": lambda n: "tool:x#" + "9" * n + "-1=error",
    "the end of a range": lambda n: "tool:x#1-" + "9" * n + "=error",
    "a turn": lambda n: "user:repeats@" + "9" * n,
    "a model's call": lambda n: "model:refusal#" + "9" * n,
    "an operator": lambda n: "input:" + "typos" * (n // 5),
    "a setting": lambda n: "env:" + "inventory" * (n // 9) + "=full",
    "a setting's value": lambda n: "env:inventory=" + "full" * (n // 4),
    "a surface": lambda n: "tools" * (n // 5) + ":x#1=error",
    "no colon": lambda n: "x" * n,
    "many changes, one bad": lambda n: " + ".join(["tool:x#1=error"] * (n // 17)) + " + tool:x#1=eror",
    "many changes, all bad": lambda n: " + ".join(["tool:x#1=eror"] * (n // 16)),
}


def _refusal(text: str) -> tuple[str, float]:
    began = time.perf_counter()
    with pytest.raises(changes().ChangeError) as refused:
        changes().parse(text, env=ENV)
    return str(refused.value), time.perf_counter() - began


@pytest.mark.parametrize("size", [5_000, MANY])
@pytest.mark.parametrize("write", BAD.values(), ids=BAD)
def test_a_long_bad_name_is_refused_at_once_in_one_line(write: Any, size: int) -> None:
    said, took = _refusal(write(size))
    assert len(said) < 1_500 and "\n" not in said, said[:300]
    assert "did you mean" not in said
    assert took < 5


def test_a_call_number_of_too_many_digits_is_a_change_error_that_says_so() -> None:
    for text in ("tool:x#" + "9" * 5_000 + "=error", "tool:x#1-" + "9" * 5_000 + "=error", "user:repeats@" + "9" * 5_000):
        assert _refusal(text)[0].endswith("holds a number of too many digits to be read")


def test_a_name_of_ordinary_length_is_quoted_whole_with_the_nearest_one() -> None:
    tool = "x" * 200
    said, _ = _refusal(f"tool:{tool}#1=eror")
    assert f'"tool:{tool}#1=eror"' in said and said.endswith(f'did you mean "tool:{tool}#1=error"')


def test_a_long_name_the_catalogue_reads_is_read_as_ever() -> None:
    text = " + ".join(f"tool:t{number:05}#1=error" for number in range(4_000))
    assert len(changes().parse(text).changes) == 4_000
