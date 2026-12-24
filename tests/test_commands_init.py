"""`init`: `break.toml` written from its flags, and the one command that writes the same file.

Invariants held here (the commands module):
- BK8.3   What `init` writes is what its flags say: the file is the settings module's `dump` of what the flags read as,
          and the equivalent command it prints writes a byte-identical file, under both progs and both renderings.
- BK8.4   `init` never runs the agent, reads no key, and writes one file, refusing to overwrite without `--force`.
- BK8.9   "Break calls your tools for real" is in `init`'s output.
- BK8.2   `--json` is one strict document.
- Flags   Every key has a flag, and a flag is written whole: an abbreviated one is a mistake on the command line.

The dialogue itself (BK8.3's scripted answers, the questions Break cannot answer for itself and BK8.5's tool
questions) is held in `tests/test_commands_dialogue.py`. Every test here answers no question: `--yes` takes each
default, and the flags say the rest.
"""

from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import (
    CODES,
    PROG,
    REAL,
    child_env,
    cli,
    files_under,
    json_document,
    nexts,
    project,
    refused_once,
    verdict,
)
from tests.look_support import TERMINALS, launch, strip

TARGET = ["--kind", "rollout", "--entry", "tests.commands_targets:desk", "--cases", "cases.jsonl",
          "--tool", 'lookup_order = "read"', "--tool", 'check_policy = "read"']
# Flags off their defaults, a write tool with a stand-in, a value that must be written as TOML, a float to its last
# bit, a list, a setting of one's own, and prices with a cap.
MANY = [*TARGET, "--tool", 'issue_refund = { class = "write", stand_in = "tests.commands_targets:desk" }',
        "--runs", "123", "--seed", "7", "--confirm-repeats", "6", "--max-difference", "0.1234567890123",
        "--checks", "crashed,hung,wrong", "--env", 'inventory = ["full", "empty"]', "--folder", '"--odd folder"',
        "--input-per-million", "0.05", "--output-per-million", "0.4", "--dollars", "2.5"]


def empty(tmp_path: Path) -> Any:
    """A project folder holding only the cases file: what `init` starts from."""
    proj = project(tmp_path, write=False)
    proj.write(case_list=[{"id": "k1", "input": "Where is order 1?"}])
    return proj


def expected(words: list[str]) -> str:
    from poisson_break.settings import dump, settings_from_init_args

    return str(dump(settings_from_init_args(words)))


def printed_command(ran: Any) -> list[str]:
    """The one command `init` printed that writes the same file, as words: the line, wherever it stands, that a shell
    reads as `<prog> init ...`."""
    lines = [*nexts(ran), *(line.strip() for line in strip(ran.out + ran.err).splitlines())]
    found = []
    for line in lines:
        try:
            words = shlex.split(line)
        except ValueError:
            continue
        if len(words) > 1 and words[1] == "init" and " ".join(words[:1]) in (PROG, "poisson"):
            found.append(words)
        elif words[:3] == ["poisson", "break", "init"]:
            found.append(words)
    assert found, f"no init command printed:\n{ran}"
    return found[-1]


@pytest.mark.parametrize("words", [TARGET, MANY], ids=["target", "many"])
def test_init_writes_what_its_flags_say_and_says_wrote(tmp_path: Path, words: list[str]) -> None:
    proj = empty(tmp_path)
    ran = cli(proj, "init", "--yes", *words)
    assert ran.exit == CODES["done"], ran
    assert verdict(ran)[0] == "wrote"
    assert proj.settings.read_text(encoding="utf-8") == expected(words)


@pytest.mark.parametrize("words", [TARGET, MANY], ids=["target", "many"])
def test_the_printed_command_is_the_settings_module_s_equivalent_command(tmp_path: Path, words: list[str]) -> None:
    from poisson_break.settings import equivalent_init_command, settings_from_init_args

    proj = empty(tmp_path)
    ran = cli(proj, "init", "--yes", *words)
    want = equivalent_init_command(settings_from_init_args(words), prog=PROG)
    assert printed_command(ran) in (shlex.split(want), [*shlex.split(want), "--yes"])  # one trailing --yes
    assert any(want == line.strip() or want in line for line in strip(ran.out + ran.err).splitlines()), \
        "the command is printed whole, on one line"


@pytest.mark.parametrize("prog", [PROG, "poisson break"])
@pytest.mark.parametrize("terminal", [False, True], ids=["piped", "terminal"])
def test_the_printed_command_run_again_writes_a_byte_identical_file(tmp_path: Path, prog: str, terminal: bool) -> None:
    """BK8.3, BK4.4: under both progs and both renderings, run through a real shell in another folder."""
    first = empty(tmp_path / "first")
    words = ["init", "--yes", *MANY]
    if terminal:
        code = f"import sys; from poisson_break.cli import main; sys.exit(main(sys.argv[1:], prog={prog!r}))"
        ran = launch([sys.executable, "-c", code, *words], child_env(first), TERMINALS, cwd=first.folder)
    else:
        ran = cli(first, *words, prog=prog)
    assert ran.exit == CODES["done"], ran
    command = printed_command(ran)
    assert command[: len(shlex.split(prog))] == shlex.split(prog)
    second = empty(tmp_path / "second")
    runner = "import sys; from poisson_break.cli import main; sys.exit(main(sys.argv[1:], prog=sys.argv[0]))"
    tail = command[len(shlex.split(prog)):]
    line = shlex.join([sys.executable, "-c", runner.replace("prog=sys.argv[0]", f"prog={prog!r}"), *tail, "--yes"])
    again = launch(["/bin/sh", "-c", line], child_env(second), cwd=second.folder)
    assert again.exit == CODES["done"], again
    assert second.settings.read_bytes() == first.settings.read_bytes()


@pytest.mark.parametrize("words", [["--yes", *TARGET], ["--yes", *MANY]], ids=["target", "many"])
def test_what_comes_next_is_doctor_and_the_init_line_says_what_it_is_for(tmp_path: Path, words: list[str]) -> None:
    """The next command runs as printed: it is not `init` again, which is refused where `break.toml` now is. The line
    that writes the same file stands under a line of its own saying so."""
    proj = empty(tmp_path)
    ran = cli(proj, "init", *words)
    assert nexts(ran) == [f"{PROG} doctor"]
    lines = [line.strip() for line in strip(ran.out).splitlines()]
    (at,) = [n for n, line in enumerate(lines) if line.startswith(f"{PROG} init ")]
    assert "the same file" in lines[at - 1] and "--force" in lines[at - 1]
    after = cli(proj, *shlex.split(nexts(ran)[0])[1:])
    assert after.exit in (CODES["done"], CODES["check"]), after
    again = cli(proj, *shlex.split(lines[at])[1:], "--force")
    assert again.exit == CODES["done"], again


def test_init_says_break_calls_your_tools_for_real(tmp_path: Path) -> None:
    ran = cli(empty(tmp_path), "init", "--yes", *TARGET)
    assert REAL in strip(ran.out + ran.err)


def test_init_under_json_is_one_strict_document(tmp_path: Path) -> None:
    proj = empty(tmp_path)
    ran = cli(proj, "init", "--yes", "--json", *TARGET)
    assert ran.exit == CODES["done"], ran
    document = json_document(ran)
    assert list(document)[:3] == ["schema", "verdict", "sentence"]
    assert document["verdict"] == "wrote"
    assert proj.settings.read_text(encoding="utf-8") == expected(TARGET)


# ---------------------------------------------------------------------------
# BK8.4: no run, no key, one file, no overwrite
# ---------------------------------------------------------------------------


def test_init_writes_one_file_in_its_folder_and_nothing_anywhere_else(tmp_path: Path) -> None:
    """The folder gains `break.toml` and nothing else; the home folder gains nothing; the target is never run. Byte code
    is turned off in the child so Python's own caches are not counted as files `init` wrote."""
    proj = empty(tmp_path)
    before, home = files_under(proj.folder), files_under(proj.home)
    ran = cli(proj, "init", "--yes", *MANY, PYTHONDONTWRITEBYTECODE="1")
    assert ran.exit == CODES["done"], ran
    after = files_under(proj.folder)
    assert set(after) - set(before) == {"break.toml"}
    assert {k: v for k, v in after.items() if k != "break.toml"} == before
    assert files_under(proj.home) == home
    assert proj.runs() == []


def test_init_reads_no_key(tmp_path: Path) -> None:
    """No environment variable whose name says key, token, secret or password is read while `init` runs, with such
    variables set; read the way the package's own test reads it (`tests/test_package.py`)."""
    proj = empty(tmp_path)
    probe = (
        "import json, os, sys\n"
        "read = []\n"
        "_g, _c = os._Environ.__getitem__, os._Environ.__contains__\n"
        "os._Environ.__getitem__ = lambda self, k: (read.append(str(k)), _g(self, k))[1]\n"
        "os._Environ.__contains__ = lambda self, k: (read.append(str(k)), _c(self, k))[1]\n"
        "from poisson_break.cli import main\n"
        "code = main(sys.argv[1:])\n"
        "sys.stderr.write('READ=' + json.dumps(sorted(set(read))) + '\\n')\n"
        "sys.exit(code)\n")
    env = {"OPENAI_API_KEY": "not-a-real-key", "ANTHROPIC_API_KEY": "not-a-real-key", "MY_TOKEN": "t"}
    ran = launch([sys.executable, "-c", probe, "init", "--yes", *TARGET], child_env(proj, **env), cwd=proj.folder)
    assert ran.exit == CODES["done"], ran
    read = json.loads(ran.err.rsplit("READ=", 1)[1].splitlines()[0])
    assert [k for k in read if any(w in k.upper() for w in ("KEY", "TOKEN", "SECRET", "PASSWORD"))] == []


def test_init_refuses_to_write_over_break_toml_without_force(tmp_path: Path) -> None:
    proj = empty(tmp_path)
    proj.settings.write_text("# mine\n", encoding="utf-8")
    ran = cli(proj, "init", "--yes", *TARGET)
    refused_once(ran, CODES["refused"])
    assert proj.settings.read_text(encoding="utf-8") == "# mine\n"


def test_with_force_init_writes_over_break_toml(tmp_path: Path) -> None:
    proj = empty(tmp_path)
    proj.settings.write_text("# mine\n", encoding="utf-8")
    ran = cli(proj, "init", "--yes", "--force", *TARGET)
    assert ran.exit == CODES["done"], ran
    assert proj.settings.read_text(encoding="utf-8") == expected(TARGET)


# ---------------------------------------------------------------------------
# the command line
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("flag", ["--ru", "--forc", "--confirm-rep"])
def test_an_abbreviated_flag_is_a_mistake_on_the_command_line(tmp_path: Path, flag: str) -> None:
    proj = empty(tmp_path)
    ran = cli(proj, "init", "--yes", *TARGET, flag, "5")
    refused_once(ran, CODES["usage"])
    assert not proj.settings.exists()
    whole = {"--ru": ["--runs", "5"], "--forc": ["--force"], "--confirm-rep": ["--confirm-repeats", "5"]}[flag]
    assert cli(proj, "init", "--yes", *TARGET, *whole).exit == CODES["done"], "the flag written whole is taken"


def test_an_unknown_flag_is_a_mistake_on_the_command_line(tmp_path: Path) -> None:
    proj = empty(tmp_path)
    refused_once(cli(proj, "init", "--yes", *TARGET, "--bogus", "1"), CODES["usage"])
    assert not proj.settings.exists()
    assert cli(proj, "init", "--yes", *TARGET).exit == CODES["done"], "the same command without it is taken"


def test_every_flag_init_flags_names_is_taken(tmp_path: Path) -> None:
    """Each flag of `INIT_FLAGS` reaches `init`: given with a value the settings module takes, the file is that value's
    file. One `init` per flag would be slow, so the flags are given together, each off its default where it can be."""
    from poisson_break.settings import INIT_FLAGS

    named = set(INIT_FLAGS)
    given = {word for word in MANY if word.startswith("--")} | {"--kind", "--entry", "--cases", "--tool"}
    rest = sorted(named - given)
    values = {"--strategy": "random", "--control-repeats": "4", "--cases-per-condition": "3", "--candidates": "5",
              "--q": "0.04", "--max-call": "2", "--hours": "3", "--run-seconds": "60", "--retry-storm-after": "6",
              "--max-tool-calls": "30", "--max-tokens": "1000", "--outcomes": "unresolved", "--also": "gave_up",
              "--never-call": "delete_account", "--own-check": "tests.commands_targets:unresolved",
              "--vary-tools": "error,timeout", "--vary-inputs": "typos", "--vary-conversation": "repeats",
              "--vary-model": "error", "--mix": "mix.toml", "--draws": "100"}
    words = list(MANY)
    for flag in rest:
        assert flag in values, f"no value chosen for {flag}"
        words += [flag, values[flag]]
    proj = empty(tmp_path)
    ran = cli(proj, "init", "--yes", *words)
    assert ran.exit == CODES["done"], ran
    assert proj.settings.read_text(encoding="utf-8") == expected(words)


# ---------------------------------------------------------------------------
# none: no outcomes and no own check
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("word", ["none", "None"])
def test_none_given_to_outcomes_and_own_check_is_no_outcomes_and_no_own_check(tmp_path: Path, word: str) -> None:
    """`--outcomes none` and `--own-check none` write what leaving both out writes: no outcome counts as a failure and
    there is no check of your own. The word is not an outcome named "none", and the printed command does not carry
    it."""
    proj = empty(tmp_path)
    ran = cli(proj, "init", "--yes", *TARGET, "--outcomes", word, "--own-check", word)
    assert ran.exit == CODES["done"], ran
    assert proj.settings.read_text(encoding="utf-8") == expected(TARGET)
    command = printed_command(ran)
    assert "--outcomes" not in command and "--own-check" not in command, command


def test_the_file_names_only_the_ways_in_and_the_strategies_this_version_runs(tmp_path: Path) -> None:
    """The comments beside `kind` and `strategy` list what this version can run: the kinds it has a way in for, and the
    strategies it has built, beside a strategy of your own."""
    import re

    proj = empty(tmp_path)
    assert cli(proj, "init", "--yes", *TARGET).exit == CODES["done"]
    text = proj.settings.read_text(encoding="utf-8")
    kind = re.search(r"^kind = .*#\s*(.*)$", text, re.MULTILINE)
    strategy = re.search(r"^strategy = .*#\s*(.*)$", text, re.MULTILINE)
    assert kind is not None and strategy is not None, text
    assert kind.group(1) == "rollout", kind.group(0)
    assert strategy.group(1) == "screen | random | module:Name (a strategy of your own)", strategy.group(0)


def test_the_commented_conversation_and_model_lines_say_they_need_a_way_in_this_version_does_not_have(
        tmp_path: Path) -> None:
    """The example lines for `[vary] conversation` and `[vary] model` stay in the file, commented out, and each says in
    a short comment that it needs a way in this version does not have."""
    proj = empty(tmp_path)
    assert cli(proj, "init", "--yes", *TARGET).exit == CODES["done"]
    lines = proj.settings.read_text(encoding="utf-8").splitlines()
    for key in ("conversation", "model"):
        (line,) = [one for one in lines if one.startswith(f"# {key} = [")]
        assert line.rstrip().endswith("# needs a way in this version does not have"), line


# ---------------------------------------------------------------------------
# this version takes only the kind rollout
# ---------------------------------------------------------------------------

OTHER_KINDS = ("openai-agents", "langgraph", "crewai", "mcp", "command")


@pytest.mark.parametrize("given", ["apart", "joined"])
@pytest.mark.parametrize("kind", OTHER_KINDS)
def test_a_kind_this_version_has_no_way_in_for_is_refused_with_the_command_for_rollout(
        tmp_path: Path, kind: str, given: str) -> None:
    """`init --kind KIND` for any kind but rollout writes nothing and is refused in one line saying this version has
    only the rollout way in; its `next:` is the same command with `--kind rollout`, and no `pip install` line is
    printed for an extra that does not exist."""
    proj = empty(tmp_path)
    before = files_under(proj.folder)
    kind_words = ["--kind", kind] if given == "apart" else [f"--kind={kind}"]
    rest = ["--entry", "tests.commands_targets:desk", "--tool", 'lookup_order = "read"', "--tool",
            'check_policy = "read"']
    ran = cli(proj, "init", "--yes", *kind_words, *rest)
    line = refused_once(ran, CODES["refused"])
    assert "only the rollout way in" in line and kind in line, line
    assert files_under(proj.folder) == before
    assert "pip" not in ran.out + ran.err, ran
    (command,) = nexts(ran)
    rollout = ["--kind", "rollout"] if given == "apart" else ["--kind=rollout"]
    assert shlex.split(command) == [PROG, "init", "--yes", *rollout, *rest], command
    again = cli(proj, *shlex.split(command)[1:])
    assert again.exit == CODES["done"], again


@pytest.mark.parametrize(("kind", "module"), [("langgraph", "adapters/langgraph.py"), ("mcp", "mcp.py")])
def test_a_kind_whose_way_in_s_module_is_there_is_taken(tmp_path: Path, kind: str, module: str) -> None:
    """The refusal lifts the day the way in's module is installed, as an installed extra adds it to the package: `init`
    writes the file with no `pip install` line, since this release publishes no extra."""
    from tests.commands_spies import spying

    planted = tmp_path / "planted_package"
    (planted / "adapters").mkdir(parents=True)
    (planted / "adapters" / "__init__.py").write_text("", encoding="utf-8")
    (planted / module).write_text("", encoding="utf-8")
    proj = empty(tmp_path)
    env = spying(proj, tmp_path / "spy", f"import poisson_break\npoisson_break.__path__.append({str(planted)!r})\n")
    words = ["--kind", kind, "--entry", "tests.commands_targets:desk", "--tool", 'lookup_order = "read"']
    ran = cli(proj, "init", "--yes", *words, **env)
    assert ran.exit == CODES["done"], ran
    assert proj.settings.read_text(encoding="utf-8") == expected(words)
    assert "pip" not in ran.out + ran.err, ran
