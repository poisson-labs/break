"""A tool named with a slash, as an MCP server may name one, goes through every command.

`orders/lookup` is written by `init` and takes faults in `hunt`, and the finding on it is confirmed, shown, replayed,
rechecked, held by `recheck --fixed` and counted by `rate`, each under the tool's own name. A colon and a space are still
no part of a name a fault can be put on.
"""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest

from poisson_break.changes import ChangeError, name, parse
from tests.commands_support import CODES, SOUND, Project, cli, json_document, project, settings_text

TOOL = "orders/lookup"
CONDITION = f"tool:{TOOL}#1=error"
#: An agent that gives up when its one look-up fails, or, once `FIXED` is there, answers all the same.
AGENT = f'''
import pathlib

from poisson_break.apply import wrap
from poisson_prove import Episode

look_up = wrap("{TOOL}", lambda order: "shipped")
FIXED = pathlib.Path(__file__).with_name("fixed").exists()


def desk(cfg, seed):
    try:
        ended = look_up("7") and "resolved"
    except Exception:
        ended = "resolved" if FIXED else "unresolved"
    return Episode(outcome=ended, t=1.0, horizon=1.0, meta={{"reply": "."}})
'''


def _loop(proj: Project, *words: str) -> dict[str, object]:
    ran = cli(proj, *words, "--json")
    assert ran.exit == CODES["done"], ran
    return json_document(ran)


def test_a_tool_with_a_slash_goes_through_the_whole_loop(tmp_path: Path) -> None:
    proj = project(tmp_path, write=False)
    (proj.folder / "agent.py").write_text(AGENT, encoding="utf-8")
    (proj.folder / "cases.jsonl").write_text("".join(json.dumps(one) + "\n" for one in SOUND), encoding="utf-8")
    assert cli(proj, "init", "--entry", "agent:desk", "--yes").exit == CODES["done"]
    assert tomllib.loads(proj.settings.read_text(encoding="utf-8"))["tools"] == {TOOL: "read"}
    proj.write(settings_text(entry="agent:desk", tools={TOOL: "read"}) + "\n[rate]\ndraws = 50\n")

    assert _loop(proj, "doctor")["verdict"] == "ready"
    found = _loop(proj, "hunt", "--yes")
    assert CONDITION in [one["condition"] for one in found["candidates"]], found
    assert _loop(proj, "confirm", "--yes")["verdict"] == "confirmed"
    findings = _loop(proj, "findings")["findings"]
    number = next(one["number"] for one in findings if one["condition"] == CONDITION)
    written = (proj.hunt("desk-1") / "findings" / f"{number}.toml").read_text(encoding="utf-8")
    assert tomllib.loads(written)["condition"] == CONDITION
    again = _loop(proj, "replay", str(number))
    assert again["verdict"] == "failed" and CONDITION in json.dumps(again), again
    assert _loop(proj, "recheck", "--yes")["verdict"] == "rechecked"
    (proj.folder / "fixed").touch()
    held = _loop(proj, "recheck", "--fixed", "--yes")
    assert held["passed"] is True and CONDITION in [one["condition"] for one in held["findings"]], held
    assert _loop(proj, "rate", "--yes")["verdict"] == "measured"


@pytest.mark.parametrize("tool", [TOOL, "a/b/c", "server/orders.look-up", "orders/", "_/x"])
def test_a_condition_s_name_reads_back_with_the_slash(tool: str) -> None:
    text = f"tool:{tool}#2=error + tool:{tool}~0.3=timeout"
    held = parse(text)
    assert {change.tool for change in held.changes} == {tool} and name(held) == text


@pytest.mark.parametrize("tool", ["/orders", "orders:lookup", "orders lookup", "orders/look up"])
def test_what_was_refused_beside_it_still_is(tool: str) -> None:
    with pytest.raises(ChangeError, match='a tool\'s name is letters, digits, "_", ".", "-" and "/"'):
        parse(f"tool:{tool}#1=error")
