"""A file Break reads that holds something no reader takes is refused in one line, which shows none of the file.

The files here are the settings, the log of proposals, a hunt's candidates, and the words `init` is given.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import WEAK_TO_ERROR, Project, cli, prepared, project, refused_once, settings_text
from tests.search_support import search

DIGITS = "7" * (sys.get_int_max_str_digits() + 700)
DEEP = "[" * 100_000 + "]" * 100_000
#: What a file may hold in the place of a value.
HELD = {"a number": DIGITS, "a list": DEEP}


def _one_line_of_ours(said: str) -> None:
    assert len(said) < 300 and "\n" not in said, said[:400]
    for theirs in ("7777", "[[[", "set_int_max_str_digits", "recursion", "Traceback"):
        assert theirs not in said, said[:400]


@pytest.mark.parametrize("held", HELD.values(), ids=HELD)
@pytest.mark.parametrize("line", ["runs = {}", "nothing_known = {}"])
def test_settings_that_cannot_be_read_are_refused(tmp_path: Path, held: str, line: str) -> None:
    from poisson_break.settings import SettingsError, loads

    text = settings_text().replace("[search]\n", f"[search]\n{line.format(held)}\n").replace('"runs" = 60\n', "")
    with pytest.raises(SettingsError) as refused:
        loads(text)
    _one_line_of_ours(str(refused.value))


def test_settings_with_a_number_no_run_could_have_are_refused() -> None:
    from poisson_break.settings import SettingsError, loads

    with pytest.raises(SettingsError) as refused:
        loads(settings_text().replace('"runs" = 60', f'"runs" = 0x{"f" * 5000}'))
    _one_line_of_ours(str(refused.value))


@pytest.mark.parametrize("held", HELD.values(), ids=HELD)
def test_the_commands_refuse_such_settings_once(tmp_path: Path, held: str) -> None:
    p = project(tmp_path)
    p.write(settings_text().replace("[search]\n", f"[search]\nnothing_known = {held}\n"))
    _one_line_of_ours(refused_once(cli(p, "hunt", "--yes"), 1))
    asked = cli(p, "doctor")
    assert asked.exit == 4 and asked.out.startswith("not ready  "), asked
    _one_line_of_ours(asked.out.splitlines()[0])


@pytest.mark.parametrize("held", HELD.values(), ids=HELD)
@pytest.mark.parametrize("key", ["probability", "cases", "a key of a later version"])
def test_a_log_line_that_cannot_be_read_is_refused_by_its_number(tmp_path: Path, held: str, key: str) -> None:
    fields: dict[str, Any] = {"strategy": '"screen"', "condition": '"tool:a#1=error"', "reason": '"why"',
                              "probability": "0.5", "state": '"run"', "cases": '["k1"]', key: held}
    path = tmp_path / "proposals.jsonl"
    path.write_text("{" + ", ".join(f'"{name}": {value}' for name, value in fields.items()) + "}\n", encoding="utf-8")
    with pytest.raises(search().SearchError) as refused:
        search().read_log(path)
    assert str(refused.value).startswith("line 1 of proposals.jsonl is not a logged proposal: ")
    _one_line_of_ours(str(refused.value))


@pytest.fixture
def with_candidates(tmp_path: Path) -> Project:
    p = project(tmp_path, WEAK_TO_ERROR)
    prepared(p, ["tool:lookup_order#1=error"])
    return p


@pytest.mark.parametrize("held", HELD.values(), ids=HELD)
def test_candidates_that_cannot_be_read_are_refused(with_candidates: Project, held: str) -> None:
    path = with_candidates.hunt("desk-1") / "candidates.json"
    path.write_text(path.read_text(encoding="utf-8").replace('"candidates": [', f'"candidates": [{held}, ', 1), encoding="utf-8")
    _one_line_of_ours(refused_once(cli(with_candidates, "confirm", "--yes"), 1))


@pytest.mark.parametrize("held", HELD.values(), ids=HELD)
@pytest.mark.parametrize("flag", ["--runs", "--inputs", "--tool"])
def test_a_flag_that_cannot_be_read_is_refused(flag: str, held: str) -> None:
    from poisson_break.settings import SettingsError, settings_from_init_args

    word = f"lookup = {held}" if flag == "--tool" else held
    with pytest.raises(SettingsError) as refused:
        settings_from_init_args(["--target", "a:b", flag, word])
    assert "\n" not in str(refused.value) and "set_int_max_str_digits" not in str(refused.value)
