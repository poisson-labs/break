"""The two commands a finding comes with: the one that replays it, and Trace's for its whole report.

`findings N` prints them as its `next:` lines, and `--json` holds the same two. A finding whose hunt holds no stage of
its own has no Trace command: the line is left out, and the document's `trace` is null. A `confirm.json` that cannot be
read is refused in one line.
"""

from __future__ import annotations

import json
import re
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.confirm_support import PLANTED, confirm_module, ready, stand_in
from tests.test_commands_hunt_made_by_0_3_6 import unpacked

REPLAY = "poisson-break replay 1 --hunt desk-1"
TRACE = ("poisson-trace fix-check desk-1-confirm-control desk-1-confirm-1 --inputs all --event failed --max-mde 0.2 "
         "--store {store}")
TOO_DEEP = "[" * 1_000_000 + "]" * 1_000_000


def _with(path: Path, key: str, value: str) -> None:
    """The finding's file with one key's value replaced."""
    text, count = re.subn(rf"(?m)^{key} = .*$", lambda _: f"{key} = {value}", path.read_text(encoding="utf-8"))
    assert count == 1, key
    path.write_text(text, encoding="utf-8")


@pytest.fixture(scope="module")
def confirmed(tmp_path_factory: pytest.TempPathFactory) -> tuple[Any, Path, str]:
    """A hunt this version confirmed, where it was made, with its finding's file and what that holds."""
    with pytest.MonkeyPatch.context() as patch:
        folder = tmp_path_factory.mktemp("confirmed")
        stand_in(patch, folder)
        h = ready(folder / "hunts", PLANTED)
        confirm_module().confirm(h)
    path = Path(h.folder) / "findings" / "1.toml"
    return h, path, path.read_text(encoding="utf-8")


def test_a_file_as_break_wrote_it_reads_back_with_the_two_commands_it_holds(confirmed: tuple[Any, Path, str]) -> None:
    h, path, whole = confirmed
    path.write_text(whole, encoding="utf-8")
    held = tomllib.loads(whole)
    finding = confirm_module().read_finding(h, 1)
    assert (finding.replay, finding.trace) == (held["replay"], held["trace"])


@pytest.mark.parametrize("key", ["replay", "trace"])
def test_a_finding_s_commands_are_checked_when_its_file_is_read(confirmed: tuple[Any, Path, str], key: str) -> None:
    h, path, whole = confirmed
    path.write_text(whole, encoding="utf-8")
    finding = confirm_module().read_finding(h, 1)
    _with(path, key, '"another text"')
    assert confirm_module().read_finding(h, 1) == finding
    assert confirm_module().read_findings(h) == (finding,)


@pytest.fixture
def desk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The folder of a finished hunt that 0.3.6 made, with one finding, inside the project the command runs in."""
    made = unpacked(tmp_path, "finished")
    monkeypatch.setenv("HOME", str(made.home))
    monkeypatch.chdir(made.folder)
    return made.hunt("desk-1")


def _shown(capsys: pytest.CaptureFixture[str], *words: str) -> str:
    from poisson_break import cli

    assert cli.main(["findings", "1", "--hunt", "desk-1", *words]) == 0
    said = capsys.readouterr()
    assert said.err == ""
    return said.out


def _nexts(text: str) -> list[str]:
    return [line.removeprefix("next: ") for line in text.splitlines() if line.startswith("next: ")]


@pytest.mark.parametrize("key", [None, "replay", "trace"], ids=["as written", "replay", "trace"])
def test_the_command_shows_the_two_commands_in_words_and_in_the_document(
        desk: Path, capsys: pytest.CaptureFixture[str], key: str | None) -> None:
    if key is not None:
        _with(desk / "findings" / "1.toml", key, '"another text"')
    assert _nexts(_shown(capsys)) == [REPLAY, TRACE.format(store="break-runs/desk-1/store")]
    document = json.loads(_shown(capsys, "--json"))
    assert document["next"] == [REPLAY, TRACE.format(store=desk / "store")]
    assert [document["finding"]["replay"], document["finding"]["trace"]] == document["next"]


def _stages(change: Callable[[str], str]) -> Callable[[Path], None]:
    def made(hunt: Path) -> None:
        path = hunt / "confirm.json"
        text = path.read_text(encoding="utf-8")
        assert change(text) != text
        path.write_text(change(text), encoding="utf-8")
    return made


#: What leaves a hunt with no stage that the finding was confirmed in.
NO_STAGE: dict[str, Callable[[Path], None]] = {
    "the finding's stage is another": lambda hunt: _with(hunt / "findings" / "1.toml", "stage", "2"),
    "its arm is of no stage": lambda hunt: _with(hunt / "findings" / "1.toml", "arm", '"desk-1-search"'),
    "its arm is the control": lambda hunt: _with(hunt / "findings" / "1.toml", "arm", '"desk-1-confirm-control"'),
    "its control is another arm": lambda hunt: _with(hunt / "findings" / "1.toml", "control_arm", '"desk-1-control"'),
    "no stages on disk": lambda hunt: (hunt / "confirm.json").unlink(),
    "the stages are not JSON": _stages(lambda text: text[:40]),
}
#: Stages files that hold what no whole number or no reader can.
UNREADABLE: dict[str, Callable[[Path], None]] = {
    "a number past every number": _stages(lambda text: text.replace('"number": 1', '"number": 1e999')),
    "repeats past every number": _stages(lambda text: text.replace('"repeats": 3', '"repeats": 1e999')),
    "nested too deep": _stages(lambda text: text.replace('"stages": [', f'"more": {TOO_DEEP}, "stages": [')),
}


@pytest.mark.parametrize("how", [*NO_STAGE, *UNREADABLE])
def test_with_no_stage_of_the_findings_the_trace_line_is_left_out_and_nothing_else_changes(
        desk: Path, capsys: pytest.CaptureFixture[str], how: str) -> None:
    before, document = _shown(capsys).splitlines(), json.loads(_shown(capsys, "--json"))
    {**NO_STAGE, **UNREADABLE}[how](desk)
    after, now = _shown(capsys).splitlines(), json.loads(_shown(capsys, "--json"))
    assert _nexts("\n".join(after)) == now["next"] == [REPLAY]
    assert now["finding"]["trace"] is None
    if how.startswith(("the finding's", "its")):  # the edit itself is in what is shown
        assert len(after) == len(before) - 1 and now["finding"].keys() == document["finding"].keys()
    else:
        assert after == before[:-1]
        assert now == {**document, "next": [REPLAY], "finding": {**document["finding"], "trace": None}}


@pytest.mark.parametrize("how", UNREADABLE)
def test_a_stages_file_that_cannot_be_read_is_refused_in_one_line(
        desk: Path, capsys: pytest.CaptureFixture[str], how: str) -> None:
    from poisson_break import cli

    UNREADABLE[how](desk)
    assert cli.main(["confirm", "--hunt", "desk-1", "--yes"]) == 1
    said = capsys.readouterr()
    assert (said.out + said.err).strip() == ('error: the confirm stages of the hunt "desk-1" could not be read from its '
                                             "confirm.json")


def test_a_finding_with_no_trace_command_is_written_and_read_back_the_same(confirmed: tuple[Any, Path, str]) -> None:
    h, path, whole = confirmed
    path.write_text(whole, encoding="utf-8")
    _with(path, "stage", "7")
    finding = confirm_module().read_finding(h, 1)
    assert not finding.trace
    confirm_module().write_finding(h, finding)
    assert confirm_module().read_finding(h, 1) == finding
