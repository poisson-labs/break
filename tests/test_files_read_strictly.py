"""A file Break reads that holds something no reader takes is refused in one line, which shows none of the file.

The files here are the settings, the cases, the log of proposals, a hunt's own file, its candidates, stages, findings
and store, a rate's file and store, and the words `init` is given.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.commands_hunts import finished
from tests.commands_support import (WEAK_TO_ERROR, Project, child_env, cli, errors, files_under, json_document, nexts, notes, prepared, project,
                                    refused_once, settings_text)
from tests.distribution_support import mix_text, read, wide
from tests.rate_support import RATE, measured
from tests.rate_support import project as rate_project
from tests.look_support import Ran
from tests.search_support import search

DIGITS = "7" * (sys.get_int_max_str_digits() + 700)
DEEP = "[" * 100_000 + "]" * 100_000
as_a_user = pytest.mark.skipif(os.geteuid() == 0, reason="root may write any folder")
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


def _is_read(text: str) -> bool:
    """Whether this Python's own reader takes it: how deep a list may be differs between them."""
    try:
        json.loads(text)
    except (ValueError, RecursionError):
        return False
    return True


@pytest.mark.parametrize("held", HELD.values(), ids=HELD)
@pytest.mark.parametrize("key", ["probability", "cases", "a key of a later version"])
def test_a_log_line_that_cannot_be_read_is_refused_by_its_number(tmp_path: Path, held: str, key: str) -> None:
    fields: dict[str, Any] = {"strategy": '"screen"', "condition": '"tool:a#1=error"', "reason": '"why"',
                              "probability": "0.5", "state": '"run"', "cases": '["k1"]', key: held}
    path = tmp_path / "proposals.jsonl"
    path.write_text("{" + ", ".join(f'"{name}": {value}' for name, value in fields.items()) + "}\n", encoding="utf-8")
    if key == "a key of a later version" and _is_read(held):
        assert len(search().read_log(path)) == 1  # a list this Python reads, under a key that is passed over
        return
    with pytest.raises(search().SearchError) as refused:
        search().read_log(path)
    assert str(refused.value).startswith("line 1 of proposals.jsonl is not a logged proposal: ")
    _one_line_of_ours(str(refused.value))


#: What a log's last line may hold that no reader takes.
UNREAD = {"one": b"secret \xff\n", "two": b"secret \xe2\x82\n", "three": "secret \u20ac\n".encode("utf-16-le"),
          "four": b"secret \xed\xa0\x80\n"}


@pytest.mark.parametrize("held", UNREAD.values(), ids=UNREAD)
@pytest.mark.parametrize("before", [0, 2])
def test_a_log_no_reader_takes_is_refused_by_its_line(tmp_path: Path, held: bytes, before: int) -> None:
    line = {"strategy": "screen", "condition": "tool:a#1=error", "reason": "caf\u00e9", "probability": 0.5, "state": "run",
            "cases": ["k1"]}
    path = tmp_path / "proposals.jsonl"
    path.write_bytes((json.dumps(line, ensure_ascii=False) + "\n").encode("utf-8") * before + held)
    with pytest.raises(search().SearchError) as refused:
        search().read_log(path)
    assert str(refused.value) == f"line {before + 1} of proposals.jsonl is not text in UTF-8"


def test_a_hunt_with_such_a_log_is_refused_once_and_runs_nothing(tmp_path: Path) -> None:
    p = project(tmp_path, WEAK_TO_ERROR)
    assert cli(p, "hunt", "--yes").exit == 0
    folder, ran = p.hunt("desk-1"), len(p.runs())
    (folder / "candidates.json").unlink()
    log = folder / "proposals.jsonl"
    log.write_bytes(log.read_bytes() + b"secret \xff\n")
    line = log.read_bytes().count(b"\n")
    before = files_under(folder)
    for words in (("--yes",), ("--yes", "--json"), ("--dry-run",), ("--dry-run", "--json")):
        said = cli(p, "hunt", "--hunt", "desk-1", *words)
        assert said.exit == 1, said
        (one,) = errors(said)
        assert f"line {line} of proposals.jsonl is not text in UTF-8" in one and "secret" not in said.out + said.err, said
        assert "unexpected" not in said.err, said
        assert nexts(said) == [] and "plan" not in said.out + said.err, said
    assert (files_under(folder), len(p.runs())) == (before, ran)


def test_a_log_whose_last_line_was_cut_short_is_planned_as_ever(tmp_path: Path) -> None:
    """A write that was cut leaves half a line, in the middle of a character too: going on takes it off."""
    p = project(tmp_path, WEAK_TO_ERROR)
    assert cli(p, "hunt", "--yes").exit == 0
    folder = p.hunt("desk-1")
    (folder / "candidates.json").unlink()
    log = folder / "proposals.jsonl"
    whole = log.read_bytes()
    log.write_bytes(whole + b'{"strategy": "caf\xc3')
    assert cli(p, "hunt", "--hunt", "desk-1", "--dry-run").exit == 0
    assert cli(p, "hunt", "--hunt", "desk-1", "--yes").exit == 0
    assert log.read_bytes() == whole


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


# ---------------------------------------------------------------------------
# a hunt's own folder
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """A finished hunt with one finding."""
    return finished(tmp_path_factory.mktemp("made"))


@pytest.fixture
def copied(made: Project, tmp_path: Path) -> Project:
    shutil.copytree(made.folder.parent, tmp_path / "copy", symlinks=True)
    return Project(folder=tmp_path / "copy" / "project", home=made.home, runs_log=tmp_path / "copy" / "runs.jsonl")


OPENING = [("findings",), ("findings", "1"), ("hunt", "--hunt", "desk-1", "--yes"), ("hunt", "--hunt", "desk-1", "--dry-run"),
           ("confirm", "--yes"), ("confirm", "--dry-run"), ("replay", "1"), ("recheck", "--yes")]


@pytest.fixture
def here(copied: Project, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> Callable[..., Ran]:
    """A command in the copied project, run in this process."""
    from poisson_break import cli as commands

    monkeypatch.setenv("HOME", str(copied.home))
    monkeypatch.setenv("BREAK_TEST_RUNS_LOG", str(copied.runs_log))
    monkeypatch.chdir(copied.folder)

    def run(*words: str) -> Ran:
        code = commands.main([*words])
        said = capsys.readouterr()
        return Ran(exit=code, out=said.out, err=said.err)

    return run


#: A part of `hunt.json`, by the keys that lead to it, and what stands there; `GONE` takes it out.
GONE = object()
ODD: dict[str, tuple[tuple[str, ...], object]] = {
    "no time it was made": (("created",), GONE),
    "a time that is none": (("created",), "x"),
    "a kind Break does not write": (("kind",), None),
    "no search": (("settings", "search"), GONE),
    "a search that is null": (("settings", "search"), None),
    "settings that are a list": (("settings",), []),
    "later settings that are a number": (("later_settings",), 7),
    "later settings that are no tables": (("later_settings",), [None]),
    "later reached that is text": (("later_reached",), "x"),
    "later reached that are no tables": (("later_reached",), ["x"]),
    "an arm that is null": (("arms", "desk-1-control"), None),
    "an arm's cases that are text": (("arms", "desk-1-control", "cases"), "x"),
    "an arm's cases that are tables": (("arms", "desk-1-control", "cases"), [{}]),
}


def _put(path: Path, keys: tuple[str, ...], held: object) -> None:
    whole = json.loads(path.read_text(encoding="utf-8"))
    table = whole
    for key in keys[:-1]:
        table = table[key]
    if held is GONE:
        del table[keys[-1]]
    else:
        table[keys[-1]] = held
    path.write_text(json.dumps(whole), encoding="utf-8")


@pytest.mark.parametrize(("keys", "held"), ODD.values(), ids=ODD)
def test_a_part_of_hunt_json_that_is_not_as_written_is_one_plain_line(
        copied: Project, here: Callable[..., Ran], keys: tuple[str, ...], held: object) -> None:
    file = copied.hunt("desk-1") / "hunt.json"
    _put(file, keys, held)
    left, ran = files_under(copied.hunts), len(copied.runs())
    part = "settings.search" if keys[0] == "settings" else keys[0]
    for words in (*OPENING, ("findings", "--hunt", "desk-1"), ("recheck", "--fixed", "--yes")):
        said = refused_once(here(*words), 1)
        assert said == f'error: "{file}" could not be read: its {part} is not as Break writes it', words
    assert (files_under(copied.hunts), len(copied.runs())) == (left, ran)


@pytest.mark.parametrize("words", [(), ("--hunt", "desk-1")], ids=["the latest", "the one named"])
@pytest.mark.parametrize("command", ["findings", "confirm", "replay", "recheck"])
def test_a_hunt_json_that_is_not_text_is_named_and_none_of_it_is_shown(
        copied: Project, here: Callable[..., Ran], command: str, words: tuple[str, ...]) -> None:
    file = copied.hunt("desk-1") / "hunt.json"
    file.write_bytes(b"\xff\xfe{}")
    said = here(command, *(("1",) if command == "replay" else ()), *words)
    assert refused_once(said, 1) == f'error: "{file}" could not be read (it is not text in UTF-8)'
    assert "poisson-break hunt" not in nexts(said), said


@pytest.mark.parametrize("held", [b"{", b"\xff", b'{"schema": "another"}', None], ids=["cut", "no text", "a schema", "a part"])
@pytest.mark.parametrize("words", [
    ("findings",), ("findings", "--hunt", "desk-1"), ("confirm", "--yes"), ("replay", "1"), ("recheck", "--yes"),
    ("recheck", "--fixed", "--hunt", "desk-1", "--yes"), ("hunt", "--hunt", "desk-1", "--yes")], ids=" ".join)
def test_no_command_is_named_where_hunt_json_cannot_be_read(
        copied: Project, here: Callable[..., Ran], words: tuple[str, ...], held: bytes | None) -> None:
    """`doctor` does not read the file and says `ready`, and then `hunt`, which would pay for the runs again."""
    file = copied.hunt("desk-1") / "hunt.json"
    if held is None:
        _put(file, ("arms",), 7)
    else:
        file.write_bytes(held)
    said = here(*words)
    assert refused_once(said, 1).startswith(f'error: "{file}" ') and nexts(said) == [], said


@as_a_user
@pytest.mark.parametrize("words", [("recheck", "--yes"), ("confirm", "--repeats", "5", "--yes")], ids=" ".join)
def test_a_hunt_s_folder_that_may_not_be_written_is_one_plain_line(
        copied: Project, here: Callable[..., Ran], words: tuple[str, ...]) -> None:
    folder, ran = copied.hunt("desk-1"), len(copied.runs())
    for shut, why in ((folder, " (Permission denied)"), (folder / "store", "")):
        shut.chmod(0o500)
        try:
            said = here(*words)
        finally:
            shut.chmod(0o700)
        assert errors(said) == [f'error: "{shut}" cannot be written{why}, so nothing was run'], said
        assert (said.exit, len(copied.runs())) == (1, ran)


@as_a_user
@pytest.mark.parametrize("words", [("hunt", "--yes"), ("rate", "--yes")], ids=" ".join)
@pytest.mark.parametrize("there", [True, False], ids=["there", "not there yet"])
def test_a_place_for_hunts_that_may_not_be_written_is_one_plain_line(
        copied: Project, here: Callable[..., Ran], words: tuple[str, ...], there: bool) -> None:
    ran, shut = len(copied.runs()), copied.hunts if there else copied.folder
    if not there:
        shutil.rmtree(copied.hunts)
    shut.chmod(0o500)
    try:
        said = here(*words)
    finally:
        shut.chmod(0o700)
    assert errors(said) == [f'error: "{copied.hunts}" cannot be written (Permission denied)'], said
    assert (said.exit, len(copied.runs()), nexts(said)) == (1, ran, []), said


@as_a_user
def test_the_folder_of_recheck_fixed_that_may_not_be_written_is_one_plain_line(
        copied: Project, here: Callable[..., Ran]) -> None:
    folder = copied.hunt("desk-1")
    folder.chmod(0o500)
    try:
        said = here("recheck", "--fixed", "--yes")
    finally:
        folder.chmod(0o700)
    assert errors(said) == [f'error: "{folder / "fixed"}", where these runs are kept, could not be made anew '
                            "(Permission denied)"], said


@pytest.mark.parametrize(("key", "known"), [("checks", "crashed, hung, "), ("also", "gave_up, ")])
@pytest.mark.parametrize("answer", ["--yes", "--dry-run"])
def test_a_check_of_the_hunt_s_that_break_does_not_know_is_refused_before_the_plan(
        copied: Project, here: Callable[..., Ran], key: str, known: str, answer: str) -> None:
    _put(copied.hunt("desk-1") / "hunt.json", ("settings", "fails", key), ["vanished"])
    left, ran = files_under(copied.hunts), len(copied.runs())
    said = here("recheck", "--fixed", answer)
    assert refused_once(said, 1).startswith(
        f"error: the settings' {key} names \"vanished\", which is not one of {known}") and nexts(said) == [], said
    assert (files_under(copied.hunts), len(copied.runs())) == (left, ran)


def _beside(p: Project, name: str, held: bytes, made: str = "desk-1") -> Path:
    """Another hunt's folder, as a copy of the made one whose `hunt.json` holds these bytes."""
    shutil.copytree(p.hunt(made), p.hunt(name), symlinks=True)
    file = p.hunt(name) / "hunt.json"
    file.write_bytes(held)
    return file


@pytest.mark.parametrize("words", [("findings",), ("findings", "--json"), ("findings", "1"), ("confirm", "--dry-run"),
                                   ("replay", "1"), ("recheck", "--dry-run")], ids=" ".join)
def test_a_newer_hunt_that_cannot_be_read_is_named_in_one_note(
        copied: Project, here: Callable[..., Ran], words: tuple[str, ...]) -> None:
    before = here(*words)
    _beside(copied, "desk-2", b"{")
    file = _beside(copied, "desk-10", b"\xff\xfe{}")
    said = here(*words)
    note = (f'note: "{file}" could not be read (it is not text in UTF-8), so this is desk-1, the latest hunt that '
            "can be read")
    assert (said.exit, said.out) == (before.exit, before.out)
    assert [line for line in notes(said) if line not in notes(before)] == [note], said
    assert here(*words, "--hunt", "desk-1").err == before.err


@pytest.mark.parametrize(("name", "held", "named"), [
    ("desk-0", b"{", False), ("other-1", b"{", True), ("kept", b"{", True), ("desk-2", b'{"schema": "another"}', True),
    ("desk-rate-1", b"{", False)], ids=["an older one", "another target's", "one with no number", "another schema", "a rate"])
def test_a_hunt_that_cannot_be_read_is_named_only_where_it_may_be_the_newer(
        copied: Project, here: Callable[..., Ran], name: str, held: bytes, named: bool) -> None:
    file = _beside(copied, name, held)
    if "rate" in name:
        (file.parent / "rate.json").write_text("{}", encoding="utf-8")
    said = here("findings")
    assert said.exit == 0 and [str(file) in line for line in notes(said)] == [True] * named, said


def test_a_hunt_that_is_older_by_its_own_date_is_not_named(copied: Project, here: Callable[..., Ran]) -> None:
    held = json.loads((copied.hunt("desk-1") / "hunt.json").read_text(encoding="utf-8"))
    del held["settings"]
    _beside(copied, "kept", json.dumps({**held, "created": "2020-01-01T00:00:00+00:00"}).encode())
    said = here("findings")
    assert said.exit == 0 and notes(said) == [], said


def _moved_out(p: Project, tmp_path: Path, part: str) -> None:
    inside = p.hunt("desk-1") / "store" / part
    inside.rename(tmp_path / "kept")
    inside.symlink_to(tmp_path / "kept")


@pytest.mark.parametrize("part", ["", "desk-1-control"], ids=["whole", "a part"])
def test_a_hunt_s_store_is_checked_when_the_hunt_is_opened(copied: Project, tmp_path: Path, part: str) -> None:
    _moved_out(copied, tmp_path, part)
    held, ran = sorted(files_under(tmp_path / "kept")), len(copied.runs())
    for words in OPENING:
        said = refused_once(cli(copied, *words), 1)
        _one_line_of_ours(said)
        assert '"desk-1"' in said and "outside" in said, (words, said)
    assert (sorted(files_under(tmp_path / "kept")), len(copied.runs())) == (held, ran)


@pytest.mark.parametrize("which", ["the hunt's folder", "the runs folder", "the store, to a place inside"])
def test_a_hunt_kept_elsewhere_whole_is_opened_as_ever(copied: Project, tmp_path: Path, which: str) -> None:
    folder = copied.hunt("desk-1")
    kept = tmp_path / "kept"
    if which == "the hunt's folder":
        folder.rename(kept)
        folder.symlink_to(kept)
    elif which == "the runs folder":
        folder.parent.rename(kept)
        folder.parent.symlink_to(kept)
    else:
        (folder / "store").rename(folder / "own")
        (folder / "store").symlink_to("own")
    for words in OPENING[:6]:
        assert cli(copied, *words).exit == 0, words


def _put_in_its_place(path: Path, how: str) -> None:
    path.unlink()
    if how == "one":
        os.mkfifo(path)
    elif how == "two":
        path.symlink_to(os.devnull)
    else:
        path.mkdir()


KINDS = ["one", "two", "three"]


@pytest.mark.parametrize("how", KINDS)
def test_a_log_no_reader_takes_leaves_an_ended_hunt_as_it_is(copied: Project, how: str) -> None:
    path = copied.hunt("desk-1") / "proposals.jsonl"
    path.touch()
    _put_in_its_place(path, how)
    assert cli(copied, "hunt", "--hunt", "desk-1", "--yes", timeout=30).exit == 0
    with pytest.raises(search().SearchError, match="proposals.jsonl could not be read"):
        search().read_log(path)


@pytest.mark.parametrize("how", KINDS)
def test_a_finding_s_file_is_checked_when_it_is_read(copied: Project, how: str) -> None:
    _put_in_its_place(copied.hunt("desk-1") / "findings" / "1.toml", how)
    for words in (("findings",), ("findings", "1"), ("replay", "1"), ("recheck", "--yes")):
        _one_line_of_ours(refused_once(cli(copied, *words, timeout=60), 1))


@pytest.mark.parametrize("how", KINDS)
def test_a_finding_chosen_by_its_file_is_checked_when_it_is_read(copied: Project, how: str) -> None:
    path = copied.hunt("desk-1") / "findings" / "1.toml"
    _put_in_its_place(path, how)
    code = ("import sys; from poisson_break.reapply import chosen\n"
            "try: chosen(sys.argv[1])\nexcept ValueError as wrong: print(wrong)")
    ran = subprocess.run([sys.executable, "-c", code, str(path)], env=child_env(copied), capture_output=True, text=True, timeout=60)
    assert ran.returncode == 0, ran.stderr
    _one_line_of_ours(ran.stdout.strip().replace(str(path), "1.toml"))


def test_a_finding_kept_elsewhere_is_read_as_ever(copied: Project, tmp_path: Path) -> None:
    path = copied.hunt("desk-1") / "findings" / "1.toml"
    path.rename(tmp_path / "1.toml")
    path.symlink_to(tmp_path / "1.toml")
    assert cli(copied, "findings", "1").exit == 0


@pytest.fixture(scope="module")
def rated(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """A finished rate."""
    proj = rate_project(tmp_path_factory.mktemp("rated"))
    measured(proj)
    return proj


@pytest.fixture
def rate_copied(rated: Project, tmp_path: Path) -> Project:
    shutil.copytree(rated.folder.parent, tmp_path / "copy", symlinks=True)
    return Project(folder=tmp_path / "copy" / "project", home=rated.home, runs_log=tmp_path / "copy" / "runs.jsonl")


RATE_OPENING = [("rate",), ("rate", "--json"), ("rate", "--hunt", RATE)]


def _unfinished(p: Project, **changed: int) -> Path:
    """The rate as one cut between its last run and its result, with these numbers put in its file by hand."""
    path = p.hunt(RATE) / "rate.json"
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "state": "unfinished", "result": None,
                                **changed}), encoding="utf-8")
    return path


def test_a_newer_rate_that_cannot_be_read_is_named_in_one_note(rate_copied: Project) -> None:
    """Where the older one is shown and where it is finished, and in the document; never where a new one is asked for."""
    shown, document = cli(rate_copied, "rate"), json_document(cli(rate_copied, "rate", "--json"))
    _beside(rate_copied, "other-7", b"{", RATE).with_name("rate.json").unlink()  # a hunt: nothing to a rate
    _beside(rate_copied, RATE[:-1] + "0", b"{", RATE)  # an older one
    assert cli(rate_copied, "rate").err == shown.err
    file = _beside(rate_copied, RATE[:-1] + "2", b"\xff", RATE)
    note = f'"{file}" could not be read (it is not text in UTF-8), so this is {RATE}, the latest rate that can be read'
    said = cli(rate_copied, "rate")
    assert (said.exit, said.out, notes(said)) == (shown.exit, shown.out, [f"note: {note}", *notes(shown)]), said
    assert json_document(cli(rate_copied, "rate", "--json")) == {**document, "notes": [note, *document["notes"]]}
    for words in (("--hunt", RATE), ("--again", "--dry-run")):
        assert note not in cli(rate_copied, "rate", *words).err, words
    _unfinished(rate_copied)
    said = cli(rate_copied, "rate", "--yes")
    assert said.exit == 0 and f"note: {note}" in notes(said), said


@pytest.mark.parametrize(("changed", "why"), [
    ({"draws": 60}, "its rate.json says 60 draws, and it was made for 50"),
    ({"draws": 49}, "its rate.json says 49 draws, and it was made for 50"),
    ({"number": 4}, "its rate.json says it is number 4, and its name does not")], ids=["more", "fewer", "the number"])
def test_a_rate_s_number_changed_by_hand_is_refused_before_the_plan(
        rate_copied: Project, changed: dict[str, int], why: str) -> None:
    _unfinished(rate_copied, **changed)
    left, ran = files_under(rate_copied.hunts), len(rate_copied.runs())
    for words in (("--yes",), ("--dry-run",), ("--hunt", RATE, "--yes")):
        said = cli(rate_copied, "rate", *words)
        assert refused_once(said, 1) == f"error: {RATE} cannot go on: {why}", words
        assert nexts(said) == ["poisson-break rate --again"]
    assert (files_under(rate_copied.hunts), len(rate_copied.runs())) == (left, ran)


@pytest.mark.parametrize("part", ["", f"{RATE}-rate"], ids=["whole", "a part"])
def test_a_rate_s_store_is_checked_when_the_rate_is_opened(rate_copied: Project, tmp_path: Path, part: str) -> None:
    inside = rate_copied.hunt(RATE) / "store" / part
    inside.rename(tmp_path / "kept")
    inside.symlink_to(tmp_path / "kept")
    for words in RATE_OPENING:
        said = refused_once(cli(rate_copied, *words), 1)
        _one_line_of_ours(said)
        assert f'"{RATE}"' in said and "outside" in said, (words, said)


@pytest.mark.parametrize("which", ["the rate's folder", "the runs folder"])
def test_a_rate_kept_elsewhere_whole_is_opened_as_ever(rate_copied: Project, tmp_path: Path, which: str) -> None:
    folder = rate_copied.hunt(RATE) if which == "the rate's folder" else rate_copied.hunts
    folder.rename(tmp_path / "kept")
    folder.symlink_to(tmp_path / "kept")
    for words in RATE_OPENING:
        assert cli(rate_copied, *words).exit == 0, words


@pytest.mark.parametrize("held", [*HELD.values(), "{"], ids=[*HELD, "a broken line"])
def test_a_rate_s_file_is_checked_when_it_is_read(rate_copied: Project, held: str) -> None:
    path = rate_copied.hunt(RATE) / "rate.json"
    path.write_text(path.read_text(encoding="utf-8").replace('"draws": 50', f'"draws": {held}'), encoding="utf-8")
    for words in RATE_OPENING:
        said = refused_once(cli(rate_copied, *words), 1)
        _one_line_of_ours(said)
        assert said.endswith("(ValueError: it is not as Break writes it)"), said


READ_BY = {"hunt.json": ("findings", "--hunt", "desk-1"), "candidates.json": ("confirm", "--yes"), "confirm.json": ("confirm", "--yes"),
           "proposals.jsonl": ("hunt", "--hunt", "desk-1", "--yes"), "break.toml": ("hunt", "--yes"),
           "cases.jsonl": ("hunt", "--yes")}


@pytest.mark.parametrize("name", READ_BY)
@pytest.mark.parametrize("how", KINDS[:2])
def test_a_file_break_reads_is_checked_when_it_is_read(copied: Project, name: str, how: str) -> None:
    path = (copied.hunt("desk-1") if name not in ("break.toml", "cases.jsonl") else copied.folder) / name
    path.touch()
    _put_in_its_place(path, how)
    if name == "proposals.jsonl":  # read by a hunt that has not ended
        for made in ("candidates.json", "confirm.json"):
            (copied.hunt("desk-1") / made).unlink()
    ran = cli(copied, *READ_BY[name], timeout=30)
    (said,) = errors(ran)
    _one_line_of_ours(said)
    assert ran.exit == 1, ran
    assert name in said or name == "hunt.json" and "is not a plain file" in said, said


def test_a_mix_may_be_handed_over_as_it_is_written(tmp_path: Path) -> None:
    from poisson_break.distribution import load

    path, text = tmp_path / "mix.toml", mix_text({"no change": "0.9", "tool:a#1=error": "0.1"})
    os.mkfifo(path)
    threading.Thread(target=path.write_text, args=(text,), daemon=True).start()
    assert load(path, allowed=wide(), file="mix.toml") == read(text)
