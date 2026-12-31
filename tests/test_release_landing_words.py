"""What the pages say of a count of 0, and of a fault that leaves the reply as it was.

Break counts in how many runs a change reached the agent, and does not know why it reached none. So no page, no line of
the changelog and no docstring says that a 0 means the agent never made the call: it says that no run met the fault, that
nothing was tested there, and what that can be: a call that was not made, a rate that drew none, a tool Break does not
reach. A page that explains a 0 names all three, in that order.
"""

from __future__ import annotations

import ast
import re

import pytest

from tests.conftest import REPO

#: A 0 read as a call that was not made, in the ways a sentence can say so.
A_REASON = re.compile(
    r"(?:\bmeans?\b|\bmeant\b|\bsays?\b|\bshows?\b|\bbecause\b|\bso\b|\bThe agent then\b|\bit then\b)(?: that)?"
    r"(?: (?:the|your|its|old|new|an?|agent|desk|it))* (?:never|did not|does not|no longer|didn't|doesn't) (?:made|make|makes)\b"
    r"|\bThe agent then never made\b|\bthe call is gone\b", re.IGNORECASE)

#: Each page that says what a 0 is.
EXPLAINED = ("README.md", "CHANGELOG.md", "examples/README.md", "docs/claims.md", "docs/findings.md", "docs/recheck.md",
             "docs/reference.md", "docs/ways-in/rollout.md")
REASONS = (r"not (?:have )?ma(?:k|d)e that call", r"\brate\b", r"\breach(?:es)? (?:the|a) tool|tool (?:that )?Break does not reach")


def flat(text: str) -> str:
    return " ".join(text.split())


def written() -> dict[str, str]:
    """Every page, the changelog's part on the next release, and each docstring of the package."""
    said = {str(path.relative_to(REPO)): path.read_text(encoding="utf-8")
            for path in (REPO / "README.md", *sorted((REPO / "docs").rglob("*.md")), *sorted((REPO / "examples").rglob("*.md")))}
    said["CHANGELOG.md"] = (REPO / "CHANGELOG.md").read_text(encoding="utf-8").split("\n## 0.3.12")[1].split("\n## ")[0]
    for path in sorted((REPO / "src" / "poisson_break").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        said[path.name] = "\n\n".join(filter(None, (
            ast.get_docstring(node) for node in ast.walk(tree)
            if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef))))
    return said


def test_nothing_says_that_a_0_is_a_call_the_agent_never_made() -> None:
    found = [(name, flat(paragraph)) for name, text in written().items() for paragraph in text.split("\n\n")
             if re.search(r"\blanded\b|in 0 of|reached (?:the|your|its) agent|fails less", paragraph) and A_REASON.search(flat(paragraph))]
    assert not found, "\n".join(f"{name}: {paragraph}" for name, paragraph in found)


@pytest.mark.parametrize("said", [
    "`in 0 of 18 runs` would mean the agent never made that call, so nothing was tested there.",
    "`in 0 of 60 runs`. The agent then never made the call the fault is on.",
    "`in 0 of 18 runs` beside `now` means the agent did not make that call in any new run",
    "`in 0 of 60 runs` now says that the agent never made the call",
    "`in 0 of 3` would mean it never made that call", "`in 0 of 18 runs` would mean the desk never made that call"])
def test_the_pattern_reads_the_ways_it_has_been_said(said: str) -> None:
    assert A_REASON.search(said)


@pytest.mark.parametrize("page", EXPLAINED)
def test_a_page_that_explains_a_0_gives_what_it_can_be_the_likeliest_first(page: str) -> None:
    text = flat(written()[page])
    starts = [match.start() for match in re.finditer(r"\b[Nn]o (?:new )?run met (?:the fault|it)\b", text)]
    assert starts, f"{page} does not say that no run met the fault"
    for start in starts:
        said = text[start:start + 700]
        at = [match.start() if (match := re.search(reason, said)) else -1 for reason in REASONS]
        assert -1 not in at and at == sorted(at), f"{page}: {said}"
        assert re.search(r"nothing was tested there", said), f"{page}: {said}"


@pytest.mark.parametrize("page", ["docs/findings.md", "docs/reference.md"])
def test_a_fault_that_leaves_the_reply_as_it_was_is_said_to_count_as_landed(page: str) -> None:
    said = [flat(one) for one in written()[page].split("\n\n") if "`malformed`" in one and "`cut_off`" in one and "landed" in one]
    assert any(re.search(r"plain text", one) and re.search(r"short", one) for one in said), page


def test_the_page_on_a_fix_promises_no_phrase_beside_an_old_copy() -> None:
    (said,) = [flat(one) for one in written()["docs/recheck.md"].split("\n\n") if "the copy has a function of its own" in one]
    assert "`too small to tell`" in said and "`no significant difference`" in said, said
    assert not re.search(r"works then reads as", said), said


@pytest.mark.parametrize(("fault", "reply", "same"), [
    ("malformed", "packed", True), ("cut_off", "packed", True),
    ("malformed", '{"state": "packed"}', False), ("cut_off", "packed " * 40, False)])
def test_the_faults_leave_those_replies_as_they_were(fault: str, reply: str, same: bool) -> None:
    """What the two pages say of `malformed` and `cut_off` is what they do, and all four land."""
    from poisson_break.apply import Session
    from poisson_break.changes import parse

    session = Session(parse(f"tool:lookup_order#1={fault}"), seed=7, tools={"lookup_order": "read"})
    with session:
        got = session.call("lookup_order", {}, lambda: reply)
    assert (got == reply) is same and [one.applied for one in session.applied] == [True]
