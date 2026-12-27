"""How `hunt.json` says which places held a tool: by the name that holds it, and never by a key.

A tool with an `at` is replaced wherever a module holds it: under a name, in a dictionary, in a list. A dictionary's
key is the agent's own data, a customer's name for one, and `hunt.json` is a file people commit.

- A place in a dictionary or a list is written `module:name[...]`, once for each, whatever the key is.
- No file of the hunt holds the key, in `later_reached` either.
- `doctor --json` and `Reached.places`, which are printed and handed back and kept nowhere, say the key as before.
- A hunt whose file has the keys, as 0.3.8 wrote it, goes on: what it holds stays, and with the tool where it was,
  nothing is added to it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import CODES, Project, cli, files_under, json_document, on, project

KEY = "tenant@example.invalid"
AGENT = f"""\
from poisson_prove import Episode


def lookup_order(order):
    return "shipped"


REGISTRY = {{"{KEY}": lookup_order, 4821: lookup_order, "a:b[c]": lookup_order}}
IN_ORDER = [len, lookup_order]


def desk(cfg, seed):
    try:
        found = REGISTRY["{KEY}"](cfg["input"])
    except Exception:
        found = None
    return Episode(outcome="resolved" if found else "unresolved", t=1.0, horizon=1.0, meta={{"reply": found or ""}})
"""
WITH_KEYS = ["agent:IN_ORDER[1]", "agent:REGISTRY[4821]", "agent:REGISTRY[a:b[c]]", f"agent:REGISTRY[{KEY}]",
             "agent:lookup_order"]
KEPT = ["agent:IN_ORDER[...]", "agent:REGISTRY[...]", "agent:lookup_order"]


@pytest.fixture
def hunted(tmp_path: Path) -> Project:
    proj = project(tmp_path, entry="agent:desk", tools={"lookup_order": {"class": "read", "at": "agent:lookup_order"}},
                   fails={"outcomes": ["unresolved"]}, vary={"tools": ["error"], "inputs": [], "max_call": 1})
    (proj.folder / "agent.py").write_text(AGENT, encoding="utf-8")
    ran = cli(proj, "hunt", "--yes")
    assert ran.exit == CODES["done"], ran
    return proj


def held(proj: Project) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((proj.hunt("desk-1") / "hunt.json").read_text(encoding="utf-8"))
    return data


def places(reached: list[dict[str, Any]]) -> list[str]:
    (one,) = reached
    assert (one["tool"], one["how"], one["at"]) == ("lookup_order", "at load", "agent:lookup_order")
    listed: list[str] = one["places"]
    return listed


def test_the_hunt_s_file_says_what_holds_the_tool_and_not_under_which_key(hunted: Project) -> None:
    assert places(held(hunted)["reached"]) == KEPT
    for words in (("confirm", "--yes"), ("recheck", "--yes")):
        ran = cli(hunted, *words)
        assert ran.exit == CODES["done"], ran
    files = files_under(hunted.hunt("desk-1"))
    assert any(name.endswith("findings/1.toml") for name in files), sorted(files)
    assert [name for name, data in files.items() if KEY.encode() in data] == []


def test_a_place_that_is_new_is_added_without_its_key(hunted: Project) -> None:
    agent = hunted.folder / "agent.py"
    agent.write_text(AGENT + f'\nLATER = {{"{KEY}": lookup_order}}\n', encoding="utf-8")
    ran = cli(hunted, "confirm", "--yes")
    assert ran.exit == CODES["done"], ran
    (later,) = held(hunted)["later_reached"]
    assert places(later["reached"]) == sorted([*KEPT, "agent:LATER[...]"])


def test_doctor_says_the_key_as_before(hunted: Project) -> None:
    ran = cli(hunted, "doctor", "--json")
    assert ran.exit == CODES["done"], ran
    assert places(json_document(ran)["reached"]) == WITH_KEYS


@pytest.mark.parametrize("where", ["reached", "later_reached"])
def test_a_hunt_that_holds_the_keys_goes_on_with_nothing_added(hunted: Project, where: str) -> None:
    """The file as 0.3.8 writes it: made with the keys, or run again by it since."""
    file, data = hunted.hunt("desk-1") / "hunt.json", held(hunted)
    old = [{**data["reached"][0], "places": WITH_KEYS}]
    if where == "reached":
        data["reached"] = old
    else:
        data["later_reached"] = [{"from": "2026-12-26T18:43:00+00:00", "reached": old}]
    file.write_text(json.dumps(data, indent=2), encoding="utf-8")
    for words in (("confirm", "--yes"), ("recheck", "--yes")):
        ran = cli(hunted, *words)
        assert ran.exit == CODES["done"] and on("error") in ran.out, ran
    after = held(hunted)
    assert "desk-1-recheck-1-1" in after["arms"]
    assert (after["reached"], after.get("later_reached")) == (data["reached"], data.get("later_reached"))


@pytest.mark.parametrize("reached", [None, {}, [], "agent:REGISTRY", [None], [{"tool": "lookup_order"}],
                                     [{"places": None}], [{"places": [None]}]], ids=repr)
def test_a_hunt_whose_file_says_it_in_no_shape_break_writes_goes_on(hunted: Project, reached: Any) -> None:
    """Such a value was only ever compared with, so it still stops nothing: the answer now is added after it."""
    file, data = hunted.hunt("desk-1") / "hunt.json", held(hunted)
    file.write_text(json.dumps({**data, "reached": reached}, indent=2), encoding="utf-8")
    ran = cli(hunted, "confirm", "--yes")
    assert ran.exit == CODES["done"], ran
    (later,) = held(hunted)["later_reached"]
    assert held(hunted)["reached"] == reached and places(later["reached"]) == KEPT
