"""The settings' tool lines in the shape a run takes, and how each tool is reached, written once.

The hunt module and the re-apply module both turn the settings' `[tools]` into the mapping a
`Session` is made from, and both say how each tool that is not `off` reaches Break. The re-apply
module may not import the hunt module, since that loads Prove's store, so both take these from
the applying module, which loads nothing of Prove's:

- `apply.tool_lines(tools, *, stand_ins=True)`: a word where the class says it all, the line's own
  table otherwise. With `stand_ins` false no stand-in is named and a write tool that has one reads
  as safe to repeat, so a line can be checked with nothing of the user's loaded.
- `apply.how_reached(tools)`: one `Reached` for each tool not `off`, in the settings' order, from
  its `at` when it has one, else `wrap` when a `wrap` line under its name has run, else
  `not seen`.

Neither is offered in `__all__`: they are shared inside the package, not promised to users.
"""

from __future__ import annotations

import ast
import importlib
from pathlib import Path
from types import MappingProxyType, ModuleType

from tests.conftest import REPO

SRC = REPO / "src" / "poisson_break"


def apply() -> ModuleType:
    return importlib.import_module("poisson_break.apply")


def settings_module() -> ModuleType:
    return importlib.import_module("poisson_break.settings")


def line(name: str, tool_class: str, *, repeatable: bool = False, stand_in: str | None = None,
         at: str | None = None) -> object:
    return settings_module().ToolLine(name=name, tool_class=tool_class, repeatable=repeatable,
                                      stand_in=stand_in, at=at)


TOOLS = (
    line("lookup_order", "read"),
    line("issue_refund", "write", stand_in="my_app.fakes:refund"),
    line("send_note", "write", repeatable=True),
    line("audit", "off"),
    line("ledger", "write", stand_in="my_app.fakes:ledger", repeatable=True),
)


def _plain(lines: object) -> dict[str, object]:
    assert isinstance(lines, MappingProxyType), type(lines)
    return {k: (dict(v) if isinstance(v, MappingProxyType) else v) for k, v in lines.items()}


# ---------------------------------------------------------------------------
# what the helpers hand back
# ---------------------------------------------------------------------------

def test_tool_lines_gives_a_word_or_the_line_s_own_table() -> None:
    assert _plain(apply().tool_lines(TOOLS)) == {
        "lookup_order": "read",
        "issue_refund": {"class": "write", "stand_in": "my_app.fakes:refund"},
        "send_note": {"class": "write", "repeatable": True},
        "audit": "off",
        "ledger": {"class": "write", "repeatable": True, "stand_in": "my_app.fakes:ledger"},
    }


def test_tool_lines_without_stand_ins_names_none_and_reads_a_covered_write_as_repeatable() -> None:
    assert _plain(apply().tool_lines(TOOLS, stand_ins=False)) == {
        "lookup_order": "read",
        "issue_refund": {"class": "write", "repeatable": True},
        "send_note": {"class": "write", "repeatable": True},
        "audit": "off",
        "ledger": {"class": "write", "repeatable": True},
    }


def test_tool_lines_without_stand_ins_gives_a_read_with_a_stand_in_as_its_word() -> None:
    assert _plain(apply().tool_lines((line("search", "read", stand_in="my_app.fakes:search"),),
                                     stand_ins=False)) == {"search": "read"}


def test_a_session_takes_what_tool_lines_hands_back() -> None:
    lines = apply().tool_lines((line("lookup_order", "read"), line("send_note", "write", repeatable=True)))
    changes = importlib.import_module("poisson_break.changes")
    apply().Session(changes.Condition(changes=()), seed=0, tools=lines)


def test_how_reached_skips_off_and_says_not_seen_for_a_tool_nothing_wrapped() -> None:
    reached = apply().how_reached((line("never_wrapped_anywhere", "read"), line("audit", "off")))
    assert [(r.tool, r.how, r.at, r.places, r.held_elsewhere) for r in reached] == [
        ("never_wrapped_anywhere", "not seen", None, (), ())]
    assert isinstance(reached, tuple)


def test_how_reached_says_wrap_once_a_wrap_line_under_the_name_has_run() -> None:
    apply().wrap("wrapped_for_how_reached", lambda: None)
    (reached,) = apply().how_reached((line("wrapped_for_how_reached", "read"),))
    assert (reached.tool, reached.how) == ("wrapped_for_how_reached", "wrap")


def test_neither_helper_is_offered_in_all() -> None:
    for name in ("tool_lines", "how_reached"):
        assert hasattr(apply(), name), name
        assert name not in apply().__all__, name


# ---------------------------------------------------------------------------
# written once, and taken by name
# ---------------------------------------------------------------------------

def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def test_no_module_but_apply_writes_its_own_tool_lines_for_a_run() -> None:
    """The hunt and re-apply modules hold no function of their own that builds the lines."""
    for module in ("hunt.py", "reapply.py"):
        defined = {n.name for n in ast.walk(_tree(SRC / module)) if isinstance(n, ast.FunctionDef)}
        assert not defined & {"_tool_lines", "tool_lines", "_how_reached", "how_reached"}, module


def test_hunt_and_reapply_take_both_helpers_from_apply() -> None:
    for module in ("hunt.py", "reapply.py"):
        taken = {a.name for n in ast.walk(_tree(SRC / module))
                 if isinstance(n, ast.ImportFrom) and n.module == "poisson_break.apply" for a in n.names}
        assert {"tool_lines", "how_reached"} <= taken, (module, taken)


def _private_names_taken(path: Path) -> list[str]:
    """Each private name the module takes from another module of the package, by import or by
    attribute on a module it imported."""
    tree = _tree(path)
    found = []
    modules = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.module and n.module.startswith("poisson_break"):
            for a in n.names:
                if a.name.startswith("_") and not a.name.startswith("__"):
                    found.append(f"{n.module}.{a.name}")
                elif n.module == "poisson_break":
                    modules.add(a.asname or a.name)
        elif isinstance(n, ast.Import):
            for a in n.names:
                if a.name.startswith("poisson_break."):
                    modules.add(a.asname or a.name)
    for n in ast.walk(tree):
        if (isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in modules
                and n.attr.startswith("_") and not n.attr.startswith("__")):
            found.append(f"{n.value.id}.{n.attr}")
    return found


def test_reapply_takes_no_private_name_from_another_module() -> None:
    assert _private_names_taken(SRC / "reapply.py") == []


def test_the_private_name_check_catches_both_forms(tmp_path: Path) -> None:
    probe = tmp_path / "probe.py"
    probe.write_text("from poisson_break.apply import _wrap_has_run\n"
                     "from poisson_break import records\n"
                     "records._secret\n", encoding="utf-8")
    assert _private_names_taken(probe) == ["poisson_break.apply._wrap_has_run", "records._secret"]
