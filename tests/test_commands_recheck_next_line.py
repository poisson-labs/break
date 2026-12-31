"""The one command under a recheck is for a finding that changed, where one did.

The first line of a recheck counts the findings that now fail more and those that fail less. The `next:` line opens Trace's
report on one finding, so it is on one of those: one that fails more, else one that fails less, and of several the one whose
share came out highest against before. Only where nothing changed is it on one that still fails, else on one too small to
tell.
"""

from __future__ import annotations

import re

import pytest

from tests.commands_support import Project, cli, nexts
from tests.test_commands_recheck_says_why import desk, said, shares

__all__ = ["desk"]


@pytest.mark.parametrize("now, kinds", [
    pytest.param((0.0, 0.3, 0.55), {"error"}, id="one fails less, one still fails"),
    pytest.param((0.0, 0.0, 0.4), {"error", "timeout"}, id="two fail less, one too small to tell"),
    pytest.param((0.0, 0.1, 0.55), {"timeout"}, id="of two that fail less, the one that moved least"),
    pytest.param((0.0, 0.5, 1.0), {"rate_limited"}, id="one that fails more comes first"),
    pytest.param((0.4, 0.5, 0.55), {"rate_limited"}, id="none changed, two still fail"),
])
def test_the_command_is_for_a_finding_that_changed(desk: Project, now: tuple[float, float, float], kinds: set[str]) -> None:
    shares(desk, *now)
    ran = cli(desk, "recheck", "--yes")
    first, rows, _ = said(ran)
    (command,) = nexts(ran)
    named = re.match(r"poisson-trace fix-check desk-1-reference-(\d) desk-1-recheck-\d+-(\d) ", command)
    assert named is not None and named[1] == named[2], ran
    assert named[1] in {rows[kind][0] for kind in kinds}, ran
    changed = {number for number, phrase in rows.values() if phrase in ("fails more", "fails less")}
    assert (named[1] in changed) == bool(changed), f"{first}\n{ran}"
