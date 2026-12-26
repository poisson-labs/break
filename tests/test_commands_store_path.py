"""The store's path in Trace's command, on the `next:` lines and in a finding's file: short where the folder the command
runs in holds the store, whole everywhere else.

`findings N` ends with the `poisson-trace fix-check` command behind the finding, and `recheck` with one for each
finding rechecked. What is held here:

- **printed for a person**, plain or pretty, the path after `--store` is taken from the folder the command runs in when
  the store is inside that folder, and is the full path when it is not. Nothing else on the line moves;
- a folder reached through a symlink is the folder it leads to, whichever of the two names the command or the settings
  use;
- the path is one word of a shell, spaces and all;
- a path that is one word is written `./store`: Trace's `--store` takes a folder or the name of a store `trace.toml`
  names, and a name never holds a slash;
- a finding read on another machine has the store of the hunt it is read in;
- **the finding's file**, which a person commits, holds the line as `confirm` would print it: the short path, and no
  folder of the machine it was made on, when the store is inside the folder; a file an earlier version wrote with the
  full path is read as before;
- **read by a program**, nothing moves: under `--json` the `trace` of each finding and the `next` list hold the full
  path;
- the printed line, run as printed from the folder it was printed in, gives what the full command gives, from the Trace
  installed beside Break, which is there on every Python.

`recheck` on `MIXED` runs 44 times and takes a few seconds, so each place it is asked from has one test.
"""

from __future__ import annotations

import contextlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest

from tests.commands_hunts import finished
from tests.commands_support import (
    CODES,
    MIXED,
    MIXED_CANDIDATES,
    MIXED_SETTINGS,
    Project,
    child_env,
    cli,
    files_under,
    json_document,
    nexts,
    opened,
    prepared,
    project,
)
from tests.look_support import PIPED, TERMINALS, Ran, Streams, launch
from tests.release_compat_support import held_trace_is_installed

SHORT = "break-runs/desk-1/store"
LOOKS = [pytest.param(PIPED, id="plain"), pytest.param(TERMINALS, id="pretty")]


def trace_lines(ran: Ran) -> list[str]:
    """The commands of the `next:` lines that are Trace's, as printed."""
    return [line for line in nexts(ran) if shlex.split(line)[0] == "poisson-trace"]


def store_of(line: str) -> str:
    words = shlex.split(line)
    assert words.count("--store") == 1, line
    return words[words.index("--store") + 1]


def but_the_store(line: str) -> list[str]:
    words = shlex.split(line)
    at = words.index("--store") + 1
    return [*words[:at], *words[at + 1:]]


def in_the_file(hunt: Path) -> str:
    """The finding's `trace` line, read from its file."""
    with (hunt / "findings" / "1.toml").open("rb") as held:
        line = tomllib.load(held)["trace"]
    assert isinstance(line, str)
    return line


def in_full(hunt: Path) -> str:
    """The finding's `trace` line with the store's full path, whatever path its file holds."""
    return shlex.join([*but_the_store(in_the_file(hunt)), str(hunt / "store")])


def run_in(proj: Project, where: Path, *words: str, streams: Streams = PIPED) -> Ran:
    """The command in `where`, as a shell that has changed to it runs it: `PWD` is the name it was reached by."""
    return launch([sys.executable, "-m", "poisson_break", *words], child_env(proj, PWD=str(where)), streams, cwd=where,
                  timeout=240.0)


def asked(line: str, where: Path) -> dict[str, Any]:
    """The line through a shell in `where`, with `--json` added: Trace's document, less the store's path, which it
    gives back as it was typed."""
    held_trace_is_installed()
    assert shlex.split(line)[0] == "poisson-trace", line
    path = os.pathsep.join([str(Path(sys.executable).parent), os.environ.get("PATH", "")])
    done = subprocess.run(f"{line} --json", shell=True, cwd=where, env={**os.environ, "PATH": path},
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=240)
    assert done.returncode == 0, (line, done.stdout, done.stderr)
    document: dict[str, Any] = json.loads(done.stdout)
    document["prove"].pop("store")
    document.pop("next", None)
    return document


def confirmed(tmp_path: Path, hunts: str = "break-runs") -> Project:
    """A project that keeps its hunts in `hunts`, with one finding, confirmed through the library."""
    from poisson_break.confirm import confirm

    proj = project(tmp_path, MIXED, folder=hunts, **MIXED_SETTINGS)
    prepared(proj, MIXED_CANDIDATES)
    with contextlib.chdir(proj.folder):
        assert [found.number for found in confirm(opened(proj, "desk-1")).findings] == [1]
    return proj


@pytest.fixture(scope="module")
def here(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """One finding, its hunt under the project's own `break-runs/`."""
    return finished(tmp_path_factory.mktemp("here"))


# ---------------------------------------------------------------------------
# the store under the folder the command runs in
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("streams", LOOKS)
def test_findings_gives_the_store_from_the_folder_it_runs_in(here: Project, streams: Streams) -> None:
    ran = cli(here, "findings", "1", streams=streams)
    assert ran.exit == CODES["done"], ran
    (line,) = trace_lines(ran)
    assert store_of(line) == SHORT, line
    assert line == in_the_file(here.hunt("desk-1"))
    assert str(here.folder) not in ran.out and str(here.folder.resolve()) not in ran.out, ran


@pytest.mark.parametrize("streams", LOOKS)
def test_recheck_gives_the_store_from_the_folder_it_runs_in_and_the_line_runs(here: Project, streams: Streams) -> None:
    """The line of a recheck, short and run as printed: what it says of the two runs is what the full path says."""
    ran = cli(here, "recheck", "--yes", streams=streams)
    assert ran.exit == CODES["done"], ran
    (line,) = trace_lines(ran)
    assert store_of(line) == SHORT, line
    assert str(here.folder) not in ran.out and str(here.folder.resolve()) not in ran.out, ran
    words = shlex.split(line)
    assert words[1:3] == ["fix-check", "desk-1-reference-1"] and words[3].startswith("desk-1-recheck-"), line
    whole = shlex.join([*but_the_store(line)[:-1], "--store", str(here.hunt("desk-1") / "store")])
    assert asked(line, here.folder) == asked(whole, here.home)


def test_the_line_of_findings_run_as_printed_is_the_whole_command(here: Project) -> None:
    (line,) = trace_lines(cli(here, "findings", "1"))
    before = files_under(here.folder)
    assert asked(line, here.folder) == asked(in_full(here.hunt("desk-1")), here.home)
    assert files_under(here.folder) == before


# ---------------------------------------------------------------------------
# what a program reads
# ---------------------------------------------------------------------------


def test_the_file_names_no_folder_of_the_machine_and_the_json_of_both_keeps_the_full_path(here: Project) -> None:
    store = here.hunt("desk-1") / "store"
    assert store_of(in_the_file(here.hunt("desk-1"))) == SHORT
    text = (here.hunt("desk-1") / "findings" / "1.toml").read_text(encoding="utf-8")
    assert str(here.folder) not in text and str(here.folder.resolve()) not in text, text
    held = files_under(here.hunt("desk-1") / "findings")

    shown = json_document(cli(here, "findings", "1", "--json"))
    assert Path(store_of(shown["finding"]["trace"])).samefile(store) and Path(store_of(shown["finding"]["trace"])).is_absolute()
    assert but_the_store(shown["finding"]["trace"]) == but_the_store(in_the_file(here.hunt("desk-1")))
    assert shown["next"][-1] == shown["finding"]["trace"]

    again = json_document(cli(here, "recheck", "--yes", "--json"))
    (one,) = again["findings"]
    assert store_of(one["trace"]) == store_of(shown["finding"]["trace"])
    assert again["next"] == [one["trace"]]
    assert files_under(here.hunt("desk-1") / "findings") == held


# ---------------------------------------------------------------------------
# the store elsewhere, a symlink, a space, and a folder inside the hunts' own
# ---------------------------------------------------------------------------


def test_a_store_outside_the_folder_keeps_its_full_path(tmp_path: Path) -> None:
    proj = confirmed(tmp_path, hunts=str(tmp_path / "kept elsewhere"))
    whole = in_the_file(tmp_path / "kept elsewhere" / "desk-1")
    assert store_of(whole) == str(tmp_path / "kept elsewhere" / "desk-1" / "store")
    assert trace_lines(cli(proj, "findings", "1")) == [whole]
    (line,) = trace_lines(cli(proj, "recheck", "--yes"))
    assert store_of(line) == store_of(whole)


def test_a_store_beside_the_folder_keeps_its_full_path(tmp_path: Path) -> None:
    """`../elsewhere`: the path as written goes through the folder, and the store is not inside it."""
    proj = confirmed(tmp_path, hunts="../elsewhere")
    (line,) = trace_lines(cli(proj, "findings", "1"))
    assert line == in_the_file(tmp_path / "elsewhere" / "desk-1")
    assert Path(store_of(line)).is_absolute(), line


@pytest.mark.parametrize("settings_say", ["the folder", "the link"])
@pytest.mark.parametrize("run_from", ["the folder", "the link"])
def test_a_folder_reached_through_a_symlink_is_the_folder_itself(tmp_path: Path, settings_say: str,
                                                                 run_from: str) -> None:
    """The settings name their hunts' folder whole, by the folder's own name or through the link, and the command runs
    in the one or the other."""
    link = tmp_path / "link"
    link.symlink_to(tmp_path / "project", target_is_directory=True)
    names = {"the folder": tmp_path / "project", "the link": link}
    proj = confirmed(tmp_path, hunts=str(names[settings_say] / "break-runs"))
    assert store_of(in_the_file(proj.hunt("desk-1"))) == SHORT
    (line,) = trace_lines(run_in(proj, names[run_from], "findings", "1"))
    assert store_of(line) == SHORT, line
    assert asked(line, names[run_from])["verdict"] == asked(in_full(proj.hunt("desk-1")), proj.home)["verdict"]


def test_a_hunts_folder_that_is_a_link_to_another_place_is_inside_by_its_name(tmp_path: Path) -> None:
    """`break-runs` may be a link to a larger disk: the path through it, from the folder, leads to the store."""
    (tmp_path / "disk").mkdir()
    (tmp_path / "project").mkdir()
    (tmp_path / "project" / "break-runs").symlink_to(tmp_path / "disk", target_is_directory=True)
    proj = confirmed(tmp_path)
    (line,) = trace_lines(cli(proj, "findings", "1"))
    assert store_of(line) == SHORT, line
    assert (proj.folder / store_of(line)).samefile(tmp_path / "disk" / "desk-1" / "store")


@pytest.mark.parametrize("streams", LOOKS)
def test_a_space_in_a_folder_s_name_leaves_the_path_one_word(tmp_path: Path, streams: Streams) -> None:
    proj = confirmed(tmp_path, hunts="late hunts")
    (line,) = trace_lines(cli(proj, "findings", "1", streams=streams))
    assert store_of(line) == "late hunts/desk-1/store", line
    assert line.endswith(" --store 'late hunts/desk-1/store'"), line
    assert line == in_the_file(proj.folder / "late hunts" / "desk-1")
    assert asked(line, proj.folder) == asked(in_full(proj.folder / "late hunts" / "desk-1"), proj.home)


def inside(proj: Project, where: Path, folder: str) -> None:
    """`where`, a folder of the hunts' own, given the project's settings with the hunts kept in `folder`."""
    text = proj.settings.read_text(encoding="utf-8")
    assert text.count('"folder" = "break-runs"') == 1, text
    (where / "break.toml").write_text(text.replace('"folder" = "break-runs"', f'"folder" = "{folder}"'),
                                      encoding="utf-8")
    shutil.copy(proj.folder / "cases.jsonl", where / "cases.jsonl")


def test_from_inside_break_runs_the_path_starts_there(tmp_path: Path) -> None:
    proj = finished(tmp_path)
    inside(proj, proj.hunts, ".")
    (line,) = trace_lines(run_in(proj, proj.hunts, "findings", "1"))
    assert store_of(line) == "desk-1/store", line
    assert asked(line, proj.hunts) == asked(in_full(proj.hunt("desk-1")), proj.home)


def test_a_path_of_one_word_is_never_read_as_a_store_s_name(tmp_path: Path) -> None:
    """In the hunt's own folder the path is the one word `store`. A `trace.toml` there that names another store `store`
    does not take the line over: it is printed `./store`."""
    proj = finished(tmp_path)
    where = proj.hunt("desk-1")
    inside(proj, where, "..")
    (line,) = trace_lines(run_in(proj, where, "findings", "1"))
    assert store_of(line) == "./store", line
    whole = asked(in_full(where), proj.home)
    assert asked(line, where) == whole
    (tmp_path / "another").mkdir()
    (where / "trace.toml").write_text(f'version = 1\n\n[store.store]\npath = "{tmp_path / "another"}"\n',
                                      encoding="utf-8")
    assert asked(line, where) == whole


def test_a_folder_that_opens_with_a_dash_is_not_read_as_an_option(tmp_path: Path) -> None:
    proj = confirmed(tmp_path, hunts="-hunts")
    (line,) = trace_lines(cli(proj, "findings", "1"))
    assert store_of(line) == "./-hunts/desk-1/store", line
    assert line == in_the_file(proj.folder / "-hunts" / "desk-1")
    assert asked(line, proj.folder) == asked(in_full(proj.folder / "-hunts" / "desk-1"), proj.home)


# ---------------------------------------------------------------------------
# a finding read on another machine
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("trace", [
    "poisson-trace fix-check a b --inputs all --store /home/someone/project/break-runs/desk-1/store",
    "poisson-trace fix-check a b --store x",
    "poisson-trace fix-check a b",
    "poisson-trace fix-check a b --store",
    "poisson-trace fix-check it's --store x",
])
def test_a_finding_read_on_another_machine_has_the_store_it_is_read_in(tmp_path: Path, trace: str) -> None:
    proj = finished(tmp_path)
    file = proj.hunt("desk-1") / "findings" / "1.toml"
    old, whole = in_the_file(proj.hunt("desk-1")), json_document(cli(proj, "findings", "1", "--json"))["finding"]["trace"]
    (line,) = trace_lines(cli(proj, "findings", "1"))
    text = file.read_text(encoding="utf-8")
    assert text.count(old) == 1, text
    file.write_text(text.replace(old, trace), encoding="utf-8")
    ran = cli(proj, "findings", "1")
    assert ran.exit == CODES["done"], ran
    assert trace_lines(ran) == [line], ran
    assert json_document(cli(proj, "findings", "1", "--json"))["finding"]["trace"] == whole


def test_a_finding_keeps_the_line_it_was_given_where_that_holds_no_store(tmp_path: Path) -> None:
    """`write_finding`, from Python, with a `trace` of no form Break writes: it is written as it is, and read back as
    the finding's own."""
    import dataclasses

    from poisson_break.confirm import read_finding, write_finding

    proj = confirmed(tmp_path)
    with contextlib.chdir(proj.folder):
        h = opened(proj, "desk-1")
        finding = read_finding(h, 1)
        for trace in ("", "poisson-trace fix-check a b", "poisson-trace fix-check a b --store", "it's --store x"):
            write_finding(h, dataclasses.replace(finding, trace=trace))
            assert in_the_file(proj.hunt("desk-1")) == trace
            assert read_finding(h, 1) == finding
