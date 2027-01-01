"""A tool no fault can be put on is named, and never ends in a plain `nothing found`.

A fault's name holds its tool's, in ASCII letters, digits, `_`, `.`, `-` and `/` with none of the last three first. The desk
here fails whenever its one look-up fails, so a hunt that put a fault on the tool finds it, and one that finds nothing
tried none. Held here:

- a tool with any other name is refused by `doctor`, `hunt`, `rate` and `init` in the same line, which names each such
  tool, before any run and with nothing written; a name that is taken is found, written by `init` and hunted;
- a tool that is `off`, and any tool where no tool fault is on, has whatever name it likes;
- a hunt or a rate made before with such a tool is refused in that line too and its files are left as they are, while the
  findings it has on its other tools are read, replayed and rechecked;
- the line of what was not looked at names each tool that is `off` or takes none of the faults that are on, and the
  document lists them under `no_fault`, a key that is there only then.
"""

from __future__ import annotations

import contextlib
import io
import itertools
import json
import sys
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from tests.commands_dialogue import Asked, converse
from tests.commands_support import SOUND, Project, child_env, files_under, project, settings_text

BAD = {"a slash first": "/lookup", "a space": "orders lookup", "a colon": "orders:lookup", "a hash": "orders#lookup",
       "an accent": "commande_é", "a line break": "orders\nlookup", "an equals": "orders=lookup",
       "a tilde": "orders~lookup", "a dot first": ".lookup", "a dash first": "-lookup",
       "a line break last": "lookup\n", "200 characters and a colon": "l" * 199 + ":"}
GOOD = {"plain": "lookup_order", "a dot": "orders.lookup", "a slash": "orders/lookup", "a server's": "mcp__x__orders-lookup",
        "an underscore first": "_lookup", "a digit first": "2lookup", "200 characters": "l" * 200}
RULE = ('a tool\'s name is ASCII letters, digits, "_", ".", "-" and "/", and does not start with ".", "-" or "/"')
CHOOSES = (("doctor",), ("hunt", "--dry-run"), ("hunt", "--yes"), ("rate", "--dry-run"), ("rate", "--yes"))
_number = itertools.count(1)

AGENT = '''
from poisson_prove import Episode
from poisson_break.apply import wrap

def _tool(order):
    return "shipped"

TOOLS = [wrap(name, _tool) for name in {names!r}]

def agent(cfg, seed):
    with open({log!r}, "a", encoding="utf-8") as held:
        held.write("{{}}\\n")
    said = []
    for tool in TOOLS:
        try:
            said.append(tool("7"))
        except Exception:
            said.append("")
    ended = "resolved" if said[0] else "unresolved"
    return Episode(outcome=ended, t=1.0, horizon=1.0, meta={{"reply": "."}})
'''


@pytest.fixture(autouse=True)
def _own_path(monkeypatch: pytest.MonkeyPatch) -> None:
    """`main` puts the folder it runs in first on the import path: it is put back after each test."""
    monkeypatch.setattr(sys, "path", list(sys.path))


def desk(tmp_path: Path, tools: Mapping[str, Any], **settings: Any) -> Project:
    """A project whose agent calls each of `tools` once and fails when the first does, with its line for each."""
    p = project(tmp_path, write=False)
    module = f"named_tools_{next(_number)}"
    agent(p, module, tools)
    p.write(settings_text(entry=f"{module}:agent", tools=tools, **settings), SOUND)
    return p


def agent(p: Project, module: str, tools: Mapping[str, Any]) -> None:
    (p.folder / f"{module}.py").write_text(AGENT.format(names=list(tools), log=str(p.runs_log)), encoding="utf-8")


def said(p: Project, monkeypatch: pytest.MonkeyPatch, *words: str) -> tuple[int, str, str]:
    """The command in this process with the agent's module loaded afresh: its exit, its stdout and its stderr."""
    from poisson_break.cli import main

    monkeypatch.chdir(p.folder)
    for held in [name for name in sys.modules if name.startswith("named_tools_")]:
        del sys.modules[held]
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(words), prog="poisson-break")
    return code, out.getvalue(), err.getvalue()


def document(p: Project, monkeypatch: pytest.MonkeyPatch, *words: str) -> dict[str, Any]:
    code, out, err = said(p, monkeypatch, *words, "--json")
    assert code == 0, (out, err)
    return dict(json.loads(out))


def in_one_line(text: str) -> str:
    return " ".join(text.split())


def held_to_the_line(text: str, *names: str) -> None:
    """The refusal is there, names each of `names` as TOML would write it, gives the rule, and says what to do."""
    line = in_one_line(text)
    for name in names:
        assert json.dumps(name, ensure_ascii=not name.isprintable()) in line, line
    assert RULE in line and "[tools] in break.toml" in line and "wrap line" in line, line
    assert line.count("next: ") == 1, line


# ---------------------------------------------------------------------------
# what chooses the faults to try
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", BAD.values(), ids=BAD.keys())
def test_a_name_no_fault_can_be_put_on_is_refused_before_any_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                 name: str) -> None:
    p = desk(tmp_path, {name: "read"}, vary={"inputs": ["typos"]})
    for words in CHOOSES:
        code, out, err = said(p, monkeypatch, *words)
        assert code == (4 if words == ("doctor",) else 1), (words, out, err)
        held_to_the_line(out + err, name)
    assert p.runs() == [] and not p.hunts.exists()


@pytest.mark.parametrize("name", GOOD.values(), ids=GOOD.keys())
def test_a_name_that_is_taken_is_hunted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    p = desk(tmp_path, {name: "read"})
    assert said(p, monkeypatch, "doctor")[0] == 0
    found = document(p, monkeypatch, "hunt", "--yes")
    assert f"tool:{name}#1=error" in [one["condition"] for one in found["candidates"]]
    assert "no_fault" not in found["not_looked_at"]


def test_every_such_tool_is_named_at_once_and_no_other(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    p = desk(tmp_path, {"lookup_order": "read", "mail:send": "read", "look up": "read", "x:y": "off"})
    _, out, _ = said(p, monkeypatch, "doctor")
    held_to_the_line(out, "mail:send", "look up")
    assert '"lookup_order"' not in out and '"x:y"' not in out


def test_a_tool_wrapped_at_load_is_refused_too(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    p = desk(tmp_path, {"plain": "read"})
    module = tomllib.loads(p.settings.read_text(encoding="utf-8"))["target"]["entry"].partition(":")[0]
    p.write(settings_text(entry=f"{module}:agent", tools={"plain": "read", "at:load": {
        "class": "read", "at": f"{module}:_tool"}}))
    _, out, _ = said(p, monkeypatch, "doctor")
    held_to_the_line(out, "at:load")


@pytest.mark.parametrize("over", [{"tools": {"orders:lookup": "off"}},
                                  {"tools": {"orders:lookup": "read"}, "none_on": True}],
                         ids=["the tool is off", "no tool fault is on"])
def test_a_tool_no_fault_is_asked_for_has_any_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                   over: dict[str, Any]) -> None:
    vary = {"inputs": ["typos"], **({"tools": []} if over.get("none_on") else {})}
    p = desk(tmp_path, over["tools"], vary=vary)
    assert said(p, monkeypatch, "doctor")[0] == 0
    assert document(p, monkeypatch, "hunt", "--yes")["verdict"] == "nothing found"
    assert said(p, monkeypatch, "rate", "--dry-run")[0] == 0


def test_a_way_in_of_ones_own_is_named_in_place_of_the_wrap_line(tmp_path: Path) -> None:
    from poisson_break.hunt import HuntError
    from tests.hunt_support import desk as own_way_in
    from tests.hunt_support import open_new

    target = own_way_in(listed=("orders:lookup",))
    with pytest.raises(HuntError, match=r'"orders:lookup".*\[tools\] in break\.toml and in the desk way in'):
        open_new(tmp_path / "hunts", target=target, tools={"orders:lookup": "read"})
    assert target.runs == 0 and not (tmp_path / "hunts").exists()


# ---------------------------------------------------------------------------
# init
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", BAD.values(), ids=BAD.keys())
def test_init_refuses_it_found_in_the_code_or_given_as_a_flag(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                              name: str) -> None:
    p = desk(tmp_path, {name: "read"})
    entry = tomllib.loads(p.settings.read_text(encoding="utf-8"))["target"]["entry"]
    p.settings.unlink()
    flag = f'{json.dumps(name)} = "read"'
    for words, exit_code in (((), 1), (("--tool", flag), 2)):
        code, out, err = said(p, monkeypatch, "init", "--entry", entry, "--yes", *words)
        assert code == exit_code and out == "", (out, err)
        held_to_the_line(err, name)
        assert not p.settings.exists()
    code, _, err = said(p, monkeypatch, "init", "--entry", entry, "--yes", "--tool", flag, "--vary-tools", "[]")
    assert code == 0, err


@pytest.mark.parametrize("name", GOOD.values(), ids=GOOD.keys())
def test_init_writes_a_name_that_is_taken(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    p = desk(tmp_path, {name: "read"})
    entry = tomllib.loads(p.settings.read_text(encoding="utf-8"))["target"]["entry"]
    p.settings.unlink()
    code, _, err = said(p, monkeypatch, "init", "--entry", entry, "--yes")
    assert code == 0, err
    assert tomllib.loads(p.settings.read_text(encoding="utf-8"))["tools"] == {name: "read"}


def test_init_refuses_a_name_typed_before_it_asks_about_the_tool(tmp_path: Path) -> None:
    p = desk(tmp_path, {})
    entry = tomllib.loads(p.settings.read_text(encoding="utf-8"))["target"]["entry"]
    p.settings.unlink()

    def answer(asked: Asked) -> str:
        assert asked.question.startswith("No tool was found"), asked.question
        return "lookup_order, orders:lookup"

    ran, asked = converse(p, ["init", "--entry", entry, "--cases", "cases.jsonl"], answer,
                          PYTHONPATH=f"{p.folder}:" + child_env(p)["PYTHONPATH"])
    assert ran.exit == 1 and len(asked) == 1, (ran, asked)
    held_to_the_line(ran.err.replace("\r", "").rpartition("error: ")[2], "orders:lookup")
    assert not p.settings.exists()


# ---------------------------------------------------------------------------
# what was made before
# ---------------------------------------------------------------------------


def as_made_before(p: Project, was: str, name: str, *also: str) -> None:
    """The project as an earlier Break left it with the tool `was` under the name `name`: its settings and each file
    named in `also`."""
    for path in (p.settings, *(p.hunts / one for one in also)):
        text = path.read_text(encoding="utf-8")
        assert json.dumps(was) in text
        path.write_text(text.replace(json.dumps(was), json.dumps(name)), encoding="utf-8")


def test_a_hunt_made_before_says_the_line_and_keeps_its_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    p = desk(tmp_path, {"lookup_order": "read"})
    document(p, monkeypatch, "hunt", "--yes", "--name", "h")
    as_made_before(p, "lookup_order", "orders:lookup", "h/hunt.json")
    module = tomllib.loads(p.settings.read_text(encoding="utf-8"))["target"]["entry"].partition(":")[0]
    agent(p, module, {"orders:lookup": "read"})
    before, runs = files_under(p.hunts), len(p.runs())
    for words in (("--dry-run",), ("--yes",)):
        code, out, err = said(p, monkeypatch, "hunt", "--hunt", "h", *words)
        assert code == 1 and out == "", (out, err)
        held_to_the_line(err, "orders:lookup")
    assert files_under(p.hunts) == before and len(p.runs()) == runs


def test_a_rate_left_unfinished_says_the_line_and_keeps_its_files(tmp_path: Path,
                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_break.hunt import load_target, open_rate
    from poisson_break.settings import load, read_cases

    p = desk(tmp_path, {"lookup_order": "read", "second": "read"})
    monkeypatch.chdir(p.folder)
    monkeypatch.syspath_prepend(str(p.folder))
    settings = load(p.settings)
    made = open_rate(settings, target=load_target(settings), cases=read_cases(p.folder / "cases.jsonl"))
    file = p.hunt(made.name) / "rate.json"
    held = json.loads(file.read_text(encoding="utf-8"))
    assert held["state"] == "unfinished"
    # as an earlier Break made it: a mix with no fault on the second tool, whose name takes none
    from poisson_break import distribution
    from poisson_break.search import allowed

    vary = {"tools": settings.vary.tools, "inputs": (), "max_call": 1}
    mix = distribution.default(allowed(vary=vary, tools={"lookup_order": "read"},
                                       capabilities=made.target.capabilities()))
    hunt_json = p.hunt(made.name) / "hunt.json"
    whole = json.loads(hunt_json.read_text(encoding="utf-8"))
    hunt_json.write_text(json.dumps({**whole, "distribution": mix}), encoding="utf-8")
    file.write_text(json.dumps({**held, "distribution": mix["id"]}), encoding="utf-8")
    as_made_before(p, "second", "mail:send", f"{made.name}/hunt.json")
    before = files_under(p.hunts)
    code, out, err = said(p, monkeypatch, "rate", "--yes")
    assert code == 1 and out == "", (out, err)
    held_to_the_line(err, "mail:send")
    assert files_under(p.hunts) == before and p.runs() == []


def test_the_findings_on_its_other_tools_work_as_they_did(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import poisson_break.hunt as hunt

    p = desk(tmp_path, {"lookup_order": "read", "mail:send": "read"}, confirm={"candidates": 1})
    with monkeypatch.context() as earlier:  # a hunt as an earlier Break made it
        earlier.setattr(hunt, "check_tool_names", lambda *_, **__: None)
        assert document(p, earlier, "hunt", "--yes")["verdict"] == "found"
    assert document(p, monkeypatch, "confirm", "--yes")["verdict"] == "confirmed"
    assert len(document(p, monkeypatch, "findings")["findings"]) == 1
    assert document(p, monkeypatch, "replay", "1")["verdict"] == "failed"
    assert document(p, monkeypatch, "recheck", "--yes")["verdict"] == "rechecked"
    code, out, err = said(p, monkeypatch, "recheck", "--yes", "--fixed")
    assert code == 4 and "never fixed?" in out, (out, err)


# ---------------------------------------------------------------------------
# what was not looked at
# ---------------------------------------------------------------------------

NONE_FIT = "takes none of the faults turned on"


@pytest.mark.parametrize("tools, faults, named", [
    ({"lookup_order": "off"}, ["error"], {"lookup_order": "off"}),
    ({"lookup_order": "read"}, ["lost_reply"], {"lookup_order": NONE_FIT}),
    ({"lookup_order": "off", "second": "read"}, ["lost_reply"], {"lookup_order": "off", "second": NONE_FIT}),
], ids=["a tool that is off", "a tool no fault that is on fits", "one of each"])
def test_a_tool_that_got_no_fault_is_named_where_nothing_was_found(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tools: dict[str, str], faults: list[str],
        named: dict[str, str]) -> None:
    p = desk(tmp_path, tools, vary={"tools": faults, "inputs": ["typos"]})
    code, out, err = said(p, monkeypatch, "hunt", "--yes", "--name", "h")
    assert code == 0, err
    assert "nothing found" in out
    line = "tools no fault was put on: " + ", ".join(f"{tool} ({why})" for tool, why in named.items()) + ";"
    assert line in in_one_line(out), out
    again = document(p, monkeypatch, "hunt", "--yes", "--name", "again")
    assert again["not_looked_at"]["no_fault"] == list(named)


def test_a_tool_beside_one_that_failed_is_named_too(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    p = desk(tmp_path, {"lookup_order": "read", "second": "off"})
    found = document(p, monkeypatch, "hunt", "--yes")
    assert found["verdict"] == "found" and found["not_looked_at"]["no_fault"] == ["second"]


def test_a_tool_the_hunt_ran_a_fault_on_is_not_named_once_it_is_off(tmp_path: Path,
                                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    p = desk(tmp_path, {"lookup_order": "read", "second": "read"})
    document(p, monkeypatch, "hunt", "--yes", "--name", "h")
    p.settings.write_text(p.settings.read_text(encoding="utf-8").replace('"lookup_order" = "read"',
                                                                         '"lookup_order" = "off"'), encoding="utf-8")
    assert "no_fault" not in document(p, monkeypatch, "hunt", "--hunt", "h", "--yes")["not_looked_at"]
