"""`doctor --run` calls no agent ready that crashed on its own first case, and says how a run that failed went.

- A crash is `not ready`, exit 4, with what the agent raised and where as `replay` shows it, in an `error` row and in the
  document's `run`. The command under it is `doctor --run` again, and never `hunt`. The document keeps what it says of the
  agent when it is ready: `target`, `kind`, `tools`, `cases` and `reached`.
- What was raised is in no file.
- A run that failed in another way is said to have failed in the first line, and the agent is still ready.
- A run the agent ended as "failed", which `[fails] outcomes` does not list, has the row `hunt` has for it.
- A run that could not be counted says why.
- Every document of a `not ready` has `run`, null where there is no run to tell of: none was made, or the one made met a tool
  that `break.toml` does not list, which `unclassed` names.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import CODES, Project, cli, detail, json_document, nexts, project, result_of, verdict
from tests.hunt_support import case, hunt, open_new, settings_for
from tests.hunt_support import desk as hunt_desk
from tests.look_support import TERMINALS, Ran, strip

AGENT = '''
from poisson_prove import Episode


def look_up(order):
    return {"order": order}


def desk(cfg, seed):
    look_up(cfg["id"])
    if cfg.get("does") == "crash":
        word = "".join(["zan", "zibar"])
        raise LookupError(f"no key for {word}")  # here
    return Episode(outcome=cfg.get("ends", "done"), t=0.0, horizon=1.0, meta={"reply": "done"})


def check(run):
    raise RuntimeError("the check fell over")
'''
#: What the agent raised, put together as it runs so that no source file and no compiled one holds it.
PRIVATE = "zanzibar"
HERE = next(n for n, line in enumerate(AGENT.splitlines(), start=1) if line.endswith("# here"))
RAISED = f"LookupError: no key for {PRIVATE} (agent.py:{HERE})"
LOADS = "agent:desk loads, with 1 tool and 2 cases"


def desk(folder: Path, *, fails: dict[str, Any] | None = None, **first: Any) -> Project:
    """A desk whose first case has these keys, and whose second case passes."""
    proj = project(folder, [{"id": "k1", "input": "Order 1", **first}, {"id": "k2", "input": "Order 2"}], entry="agent:desk",
                   tools={"look_up": {"class": "read", "at": "agent:look_up"}}, fails=fails)
    (proj.folder / "agent.py").write_text(AGENT, encoding="utf-8")
    return proj


def once(proj: Project, *words: str, code: str = "done", **options: Any) -> Ran:
    ran = cli(proj, "doctor", "--run", "--yes", *words, **options)
    assert ran.exit == CODES[code] and "Traceback" not in ran.err, ran
    return ran


def rows(ran: Ran, word: str) -> dict[str, str]:
    """Each row by its label."""
    return dict(line.split(None, 1) for line in detail(result_of(ran, word)))  # type: ignore[misc]


def test_an_agent_that_crashes_on_its_first_case_is_not_ready_and_says_what_it_raised(tmp_path: Path) -> None:
    proj = desk(tmp_path, does="crash")
    ran = once(proj, code="check")
    assert verdict(ran) == ("not ready", "agent:desk crashed on its first case, k1, with nothing changed")
    assert rows(ran, "not ready") == {"error": RAISED}
    assert nexts(ran) == ["poisson-break doctor --run"] and "note: Break calls your tools for real" in ran.err
    document = json_document(once(proj, "--json", code="check"))
    assert (document["verdict"], document["next"]) == ("not ready", ["poisson-break doctor --run"])
    assert document["run"] == {"case": "k1", "outcome": "failed", "kind": "crashed", "error": RAISED}
    assert (document["key"], document["line"], document["unclassed"]) == (None, None, [])
    assert RAISED in " ".join(strip(once(proj, code="check", streams=TERMINALS).out).split())


def test_a_crash_keeps_what_the_document_says_of_the_agent(tmp_path: Path) -> None:
    crashed = json_document(once(desk(tmp_path / "crashed", does="crash"), "--json", code="check"))
    ready = json_document(once(desk(tmp_path / "ready"), "--json"))
    keys = ("target", "kind", "tools", "cases", "reached", "settings", "trace")
    assert {key: crashed.get(key) for key in keys} == {key: ready[key] for key in keys}
    assert crashed["tools"] == ["look_up"] and crashed["cases"] == 2 and crashed["reached"][0]["tool"] == "look_up"
    assert set(crashed) - set(ready) == {"key", "line", "unclassed"} and set(ready) <= set(crashed)


def test_a_run_that_met_a_tool_the_file_does_not_list_has_no_run_to_tell_of(tmp_path: Path) -> None:
    proj = desk(tmp_path)
    (proj.folder / "agent.py").write_text(AGENT.replace("def desk(", "ring = wrap('ring', print)\n\n\ndef desk(").replace(
        '    look_up(cfg["id"])', '    look_up(cfg["id"])\n    Path("ran").touch()\n    ring()').replace(
        "from poisson_prove", "from pathlib import Path\n\nfrom poisson_break.apply import wrap\nfrom poisson_prove"), encoding="utf-8")
    document = json_document(once(proj, "--json", code="check"))
    assert (document["unclassed"], document["run"]) == (["ring"], None) and (proj.folder / "ran").exists(), document


def test_what_it_raised_is_in_no_file(tmp_path: Path) -> None:
    proj = desk(tmp_path, does="crash")
    for words in ((), ("--json",)):
        assert PRIVATE in once(proj, *words, code="check").out
    assert not proj.hunts.exists()
    assert [str(path) for path in tmp_path.rglob("*") if path.is_file() and PRIVATE.encode() in path.read_bytes()] == []


@pytest.mark.parametrize(("first", "fails", "kind"), [
    ({"expect": {"reply_contains": "a refund"}}, {}, "wrong"),
    ({}, {"never_call": ["look_up"]}, "forbidden_call"),
    ({"ends": "failed"}, {"outcomes": ["failed"]}, "failed"),
], ids=["wrong", "forbidden_call", "an outcome the settings list"])
def test_an_agent_that_fails_its_first_case_another_way_is_ready_and_said_to_have_failed(
        tmp_path: Path, first: dict[str, Any], fails: dict[str, Any], kind: str) -> None:
    proj = desk(tmp_path, fails=fails, **first)
    ran = once(proj)
    assert verdict(ran) == ("ready", f"{LOADS}, and failed its first case, k1, with nothing changed")
    said = rows(ran, "ready")
    assert said["run"] == f"k1: failed ({kind})" and not {"error", "outcomes"} & set(said), ran
    assert nexts(ran) == ["poisson-break hunt"]
    document = json_document(once(proj, "--json"))
    assert document["run"] == {"case": "k1", "outcome": "failed", "kind": kind} and "outcomes_counted_ok" not in document


def test_a_run_ended_failed_that_nothing_counts_is_named_with_the_line_to_set(tmp_path: Path) -> None:
    proj = desk(tmp_path, ends="failed")
    ran = once(proj)
    assert verdict(ran) == ("ready", LOADS)
    assert rows(ran, "ready")["outcomes"] == (
        '1 of 1 run ended "failed", which is counted as no failure; if it is one, set '
        'outcomes = ["unresolved", "failed"] under [fails] in break.toml and then hunt')
    assert json_document(once(proj, "--json"))["outcomes_counted_ok"] == [{"outcome": "failed", "runs": 1}]


@pytest.mark.parametrize("ends", ["done", "escalated"])
def test_a_run_that_passed_says_so_and_no_more(tmp_path: Path, ends: str) -> None:
    ran = once(desk(tmp_path, ends=ends))
    said = rows(ran, "ready")
    assert verdict(ran) == ("ready", LOADS) and said["run"] == "k1: ok" and not {"error", "outcomes"} & set(said), ran


def test_a_crash_that_the_settings_do_not_count_leaves_the_agent_ready(tmp_path: Path) -> None:
    """As a hunt counts it: the settings say which checks fail a run."""
    ran = once(desk(tmp_path, does="crash", fails={"checks": ["hung", "wrong"]}))
    assert verdict(ran) == ("ready", LOADS) and rows(ran, "ready")["run"] == "k1: ok", ran
    assert nexts(ran) == ["poisson-break hunt"]


def test_a_run_that_could_not_be_counted_says_why(tmp_path: Path) -> None:
    proj = desk(tmp_path, fails={"own": "agent:check"})
    ran = once(proj)
    said = rows(ran, "ready")
    assert said["run"] == "k1: not counted" and "the check fell over" in said["error"], ran
    assert json_document(once(proj, "--json"))["run"]["error"] == said["error"]


def test_a_stored_row_never_has_what_was_raised(tmp_path: Path) -> None:
    """`run_once` hands back what was raised, and a hunt's rows of the same crash do not have it, as they are made and as
    they are read back. Every row has the outcome the agent reported."""
    held = [case("c1", does="crash"), case("c2")]
    crashed, passed = (hunt().run_once(settings_for(tmp_path / "once"), target=hunt_desk(), case=one) for one in held)
    assert crashed.kind == "crashed" and crashed.reported is None and re.fullmatch(r"\w+: .+ \(.+\.py:\d+\)", crashed.error)
    assert passed.error is None and passed.reported == "done"
    h = open_new(tmp_path / "hunts", cases=held)
    for kept in (hunt().control(h).rows, h.rows("control")):
        assert {(one.case, one.kind, one.error, one.reported) for one in kept} == {
            ("c1", "crashed", None, None), ("c2", None, None, "done")}
