"""`replay` of a crash says what the agent raised and where, and none of it is kept.

- The error's type, its message and the file and line of the agent's own code it came from: on the screen in an `error`
  row, and in `error` under `--json`.
- The line is the innermost one that is the agent's: not Break's, not the standard library's, not an installed package's,
  unless the agent is itself the installed package. A file under the folder the command started in is named from there,
  wherever the agent has gone since. For a group of errors it is the first one's line, else the line of the group round it: a
  library's own line is shown only where no line in any of them is the agent's.
- An error's message can hold what the agent read. It is in no file: not in the store, `hunt.json`, a finding or the log,
  nor anywhere else under the project or the home folder, after a hunt, a confirm stage, a recheck and the replay itself.
- A run that failed in another way, or did not fail, has no such row, and `error` is null.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from tests.commands_support import CODES, Project, cases, child_env, cli, detail, json_document, project, result_of
from tests.look_support import TERMINALS, strip

AGENT = '''
from poisson_prove import Episode

import parts


def look_up(order):
    return {"status": "shipped", "order": order}


def desk(cfg, seed):
    try:
        got = look_up(cfg["id"])
    except Exception:
        got = {}
    return Episode(outcome=parts.read(got), t=0.0, horizon=1.0, meta={"reply": "done"})
'''
#: What the agent handled, put together as it runs so that no source file and no compiled one holds it.
PRIVATE = "zanzibar"
PARTS = '''
def read(got):
    if "status" not in got:
        word = "".join(["zan", "zibar"])
        raise ValueError(f"no status for {word}")  # here
    return "done"
'''


def the_line(text: str) -> int:
    (found,) = [n for n, line in enumerate(text.splitlines(), start=1) if line.endswith("# here")]
    return found


def desk(folder: Path) -> Project:
    proj = project(folder, cases(6), entry="agent:desk", vary={"tools": ["error"]},
                   tools={"look_up": {"class": "read", "at": "agent:look_up"}})
    (proj.folder / "agent.py").write_text(AGENT, encoding="utf-8")
    (proj.folder / "parts.py").write_text(PARTS, encoding="utf-8")
    return proj


@pytest.fixture(scope="module")
def crashed(tmp_path_factory: pytest.TempPathFactory) -> Project:
    proj = desk(tmp_path_factory.mktemp("crashed"))
    for words in (("hunt", "--yes"), ("confirm", "--yes")):
        ran = cli(proj, *words)
        assert ran.exit == CODES["done"], ran
    return proj


def error_of(proj: Project, verdict: str = "failed") -> str | None:
    """The `error` row of a replay, which is what `--json` has too."""
    ran = cli(proj, "replay", "1")
    assert ran.exit == CODES["done"], ran
    rows = [line.split(None, 1)[1] for line in detail(result_of(ran, verdict)) if line.split()[0] == "error"]
    assert len(rows) <= 1, ran
    said = rows[0] if rows else None
    assert json_document(cli(proj, "replay", "1", "--json"))["error"] == said
    return said


def with_parts(proj: Project, text: str) -> int:
    (proj.folder / "parts.py").write_text(text, encoding="utf-8")
    return the_line(text) if "# here" in text else 0


def test_the_type_the_message_and_the_agent_s_own_line_are_shown(crashed: Project) -> None:
    line = with_parts(crashed, PARTS)
    assert error_of(crashed) == f"ValueError: no status for {PRIVATE} (parts.py:{line})"
    ran = cli(crashed, "replay", "1", streams=TERMINALS)
    assert f"ValueError: no status for {PRIVATE} (parts.py:{line})" in " ".join(strip(ran.out).split()), ran


def test_none_of_it_is_in_any_file(tmp_path: Path) -> None:
    proj = desk(tmp_path)
    for words in (("hunt", "--yes"), ("confirm", "--yes"), ("replay", "1"), ("replay", "1", "--json"),
                  ("--debug", "replay", "1"), ("recheck", "--yes"), ("findings", "1")):
        ran = cli(proj, *words)
        assert ran.exit == CODES["done"], ran
        assert (PRIVATE in ran.out) == ("replay" in words), ran
    files = [path for path in tmp_path.rglob("*") if path.is_file()]
    assert len(files) > 20 and proj.hunt("desk-1") / "findings" / "1.toml" in files
    assert [str(path) for path in files if PRIVATE.encode() in path.read_bytes()] == []


IN_A_LIBRARY = '''
import json


def read(got):
    return "done" if "status" in got else json.loads("{")  # here
'''
IN_A_PACKAGE = '''
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent / "lib" / "site-packages"))

import helper


def read(got):
    return "done" if "status" in got else helper.fall_over()  # here
'''
A_GROUP = '''
def read(got):
    if "status" in got:
        return "done"
    wrong = []
    for word in ("first", "second"):
        try:
            raise KeyError(word)  # here
        except KeyError as one:
            wrong.append(one)
    raise ExceptionGroup("two parts fell over", [ExceptionGroup("inner", wrong), OSError("third")])
'''
A_LIBRARY_S_TASK = '''
import asyncio


async def work():
    async with asyncio.TaskGroup() as group:  # here
        group.create_task(asyncio.wait_for(asyncio.sleep(5), 0))


def read(got):
    return "done" if "status" in got else asyncio.run(work())
'''
#: Its first error has no line of the agent's: it is made in the library and handed on.
INNER_GROUP = '''
import json
from concurrent.futures import ThreadPoolExecutor


def inner():
    with ThreadPoolExecutor(1) as pool:
        wrong = pool.submit(json.loads, "").exception()
    raise ExceptionGroup("inner", [wrong])  # here


def read(got):
    if "status" in got:
        return "done"
    try:
        inner()
    except ExceptionGroup as one:
        raise ExceptionGroup("outer", [one, OSError("second")])
'''
CANNOT_BE_READ = '''
class Mute(Exception):
    def __str__(self):
        raise RuntimeError("no text")


def read(got):
    if "status" not in got:
        raise Mute  # here
    return "done"
'''


@pytest.mark.parametrize("text, said", [
    pytest.param(IN_A_LIBRARY, "JSONDecodeError: Expecting property name enclosed in double quotes: line 1 column 2 "
                               "(char 1) (parts.py:{line})", id="raised in the standard library"),
    pytest.param(IN_A_PACKAGE, "LookupError: nothing there (parts.py:{line})", id="raised in an installed package"),
    pytest.param(A_GROUP, "ExceptionGroup: two parts fell over (2 sub-exceptions), the first KeyError: 'first' "
                          "(parts.py:{line})", id="a group"),
    pytest.param(A_LIBRARY_S_TASK, "ExceptionGroup: unhandled errors in a TaskGroup (1 sub-exception), the first TimeoutError "
                                   "(parts.py:{line})", id="a group whose first error is a library's"),
    pytest.param(INNER_GROUP, "ExceptionGroup: outer (2 sub-exceptions), the first JSONDecodeError: Expecting value: line 1 column 1 "
                              "(char 0) (parts.py:{line})", id="the group nearest the first error"),
    pytest.param(CANNOT_BE_READ, "Mute (parts.py:{line})", id="its text cannot be read"),
    pytest.param(CANNOT_BE_READ.replace('RuntimeError("no text")', "SystemExit(17)"), "Mute (parts.py:{line})",
                 id="its text exits"),
    pytest.param("import asyncio\n" + CANNOT_BE_READ.replace('RuntimeError("no text")', "asyncio.CancelledError"),
                 "Mute (parts.py:{line})", id="its text is cancelled"),
    pytest.param('def read(got):\n    if not got:\n        raise ValueError  # here\n    return "done"\n',
                 "ValueError (parts.py:{line})", id="no text"),
    pytest.param('import os\n\n\ndef read(got):\n    if got:\n        return "done"\n    os.makedirs("data", exist_ok=True)\n'
                 '    os.chdir("data")\n    raise ValueError("lost")  # here\n', "ValueError: lost (parts.py:{line})",
                 id="the agent is in another folder"),
    pytest.param('def read(got):\n    if not got:\n        raise SystemExit(3)  # here\n    return "done"\n',
                 "SystemExit: 3 (parts.py:{line})", id="the agent exits"),
    pytest.param('def read(got):\n    if not got:\n        raise ValueError("one\\n  two\\x1b[31m")  # here\n    return "done"\n',
                 "ValueError: one two\\x1b[31m (parts.py:{line})", id="several lines and an escape"),
])
def test_each_way_to_fall_over_names_the_agent_s_own_line(crashed: Project, text: str, said: str) -> None:
    installed = crashed.folder / "lib" / "site-packages"
    installed.mkdir(parents=True, exist_ok=True)
    (installed / "helper.py").write_text('def fall_over():\n    raise LookupError("nothing there")\n', encoding="utf-8")
    line = with_parts(crashed, text)
    ran = cli(crashed, "replay", "1")
    assert f"  error  {said.format(line=line)}" in strip(ran.out).splitlines(), ran


def test_an_agent_that_does_not_catch_the_fault_is_shown_its_own_call(tmp_path: Path) -> None:
    """The fault is raised inside Break, and the line shown is where the agent called the tool. The agent is an installed
    package here, outside the current folder, so its file is named whole."""
    installed = tmp_path / "site-packages"
    installed.mkdir()
    text = ('from poisson_prove import Episode\n\n\ndef look_up(order):\n    return order\n\n\ndef desk(cfg, seed):\n'
            '    look_up(cfg["id"])  # here\n    return Episode(outcome="done", t=0.0, horizon=1.0, meta={"reply": "a"})\n')
    (installed / "whole.py").write_text(text, encoding="utf-8")
    proj = project(tmp_path, cases(6), entry="whole:desk", vary={"tools": ["timeout"]},
                   tools={"look_up": {"class": "read", "at": "whole:look_up"}})
    proj.env["PYTHONPATH"] = f"{child_env(proj)['PYTHONPATH']}:{installed}"
    for words in (("hunt", "--yes"), ("confirm", "--yes")):
        assert cli(proj, *words).exit == CODES["done"]
    said = error_of(proj)
    assert said is not None and said.endswith(f" ({installed / 'whole.py'}:{the_line(text)})"), said
    assert said.startswith("ToolTimeout: ") or said.startswith("TimeoutError: "), said


def test_an_agent_that_leaves_a_folder_that_is_gone_is_still_shown_its_line(crashed: Project) -> None:
    line = with_parts(crashed, 'import os\nimport tempfile\n\n\ndef read(got):\n    if got:\n        return "done"\n'
                               '    gone = tempfile.mkdtemp()\n    os.chdir(gone)\n    os.rmdir(gone)\n'
                               '    raise ValueError("lost")  # here\n')
    ran = cli(crashed, "replay", "1")
    assert ran.exit == CODES["done"], ran
    assert strip(ran.out).splitlines()[-1] == f"  error  ValueError: lost (parts.py:{line})", ran


def a_library_s() -> ValueError:
    """An error with no line in it but the library's."""
    try:
        json.loads("")
    except ValueError as wrong:
        assert wrong.__traceback__ is not None
        return wrong.with_traceback(wrong.__traceback__.tb_next)
    raise AssertionError


@pytest.mark.parametrize("where", ["another error of the group", "what the first came from"])
def test_the_agent_s_line_is_looked_for_in_every_error_there_is(where: str) -> None:
    from poisson_break.hunt import _crash_text

    alone = a_library_s()
    try:
        raise OSError("mine")  # mine
    except OSError as wrong:
        mine = wrong
    line = next(n for n, text in enumerate(Path(__file__).read_text(encoding="utf-8").splitlines(), start=1)
                if text.endswith("  # mine"))
    if where == "what the first came from":
        alone.__cause__ = mine
    said = _crash_text(ExceptionGroup("a group", [alone] if alone.__cause__ else [alone, mine]), "agent:desk", Path(__file__).parent)
    assert said.endswith(f"(char 0) ({Path(__file__).name}:{line})"), said


def test_a_library_s_line_is_shown_where_none_is_the_agent_s() -> None:
    """No agent called as a function comes to it: its own line is in whatever escapes it."""
    from poisson_break.hunt import _crash_text

    said = _crash_text(ExceptionGroup("a group", [a_library_s()]), "agent:desk", None)
    assert re.fullmatch(r"ExceptionGroup: a group \(1 sub-exception\), the first JSONDecodeError: .* \(/.+/json/decoder\.py:\d+\)", said), said


def test_ctrl_c_as_the_text_is_read_stops_the_replay(crashed: Project) -> None:
    with_parts(crashed, CANNOT_BE_READ.replace('RuntimeError("no text")', "KeyboardInterrupt"))
    ran = cli(crashed, "replay", "1", "--json")
    assert ran.exit == CODES["interrupted"] and json_document(ran)["verdict"] == "stopped", ran


def test_a_run_past_its_limit_has_no_error(crashed: Project) -> None:
    """What ends it is Break's own, raised in the agent, and the kind says it all."""
    with_parts(crashed, 'import time\n\n\ndef read(got):\n    time.sleep(0 if got else 20)\n    return "done"\n')
    text = crashed.settings.read_text(encoding="utf-8")
    assert text.count('"run_seconds" = 30') == 1, text
    crashed.settings.write_text(text.replace('"run_seconds" = 30', '"run_seconds" = 1'), encoding="utf-8")
    try:
        assert error_of(crashed) is None
        assert cli(crashed, "replay", "1").out.splitlines()[0].endswith(": hung")
    finally:
        crashed.settings.write_text(text, encoding="utf-8")


def test_a_run_that_did_not_crash_has_no_error(crashed: Project) -> None:
    with_parts(crashed, 'def read(got):\n    return "done" if got else "unresolved"\n')
    assert error_of(crashed) is None
    with_parts(crashed, 'def read(got):\n    return "done"\n')
    assert error_of(crashed, "did not fail") is None
