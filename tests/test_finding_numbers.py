"""What `read_finding` and the `findings` command hold a finding file's numbers to.

A share is a number from 0 to 1, a difference and its interval's ends from -1 to 1, and `q` is above 0 and below 1. The
finding's number, its repeats and its stage are whole numbers from 1, and every count is a whole number from 0, none
longer than TOML's own whole numbers, of 64 bits. A file that breaks one is refused in the one line any other broken
field gets, by the listing too, and so is a file whose lists are nested too deep to read. The ends of each range read.
Its three runs are plain names that begin with the hunt's, and it is run again only from a store in the hunt's folder.
"""

from __future__ import annotations

import json
import re
import shutil
import zipfile
from pathlib import Path
from typing import Any

import pytest

from tests.confirm_support import PLANTED, confirm_module, ready, refused, stand_in
from tests.conftest import REPO

LONG = "0x" + "f" * 6000
OUT: list[tuple[str, str]] = [
    *[(key, value) for key in ("rate", "control_rate", "p", "adjusted_p")
      for value in ("1.5", "-0.1", "nan", "inf", '"0.5"', "true", "1" + "0" * 400, LONG)],
    *[(key, value) for key in ("difference", "lo", "hi") for value in ("1.01", "-1.01", "nan", '"0.5"', LONG)],
    *[("q", value) for value in ("2.0", "0.0", "1.0", "-0.05", "nan", '"0.05"', "true", LONG)],
    *[(key, value) for key in ("number", "repeats", "stage")
      for value in ("0", "-1", "1.0", "true", "1" + "0" * 5000, LONG, str(2**63))],
    *[("gave_up", value) for value in ("-4", LONG, str(2**63))],
    ("cases", "[" * 3000 + "]" * 3000), ("cases", "[]"),
]
WITHIN = [("rate", "0.0"), ("rate", "1"), ("control_rate", "1.0"), ("p", "0.0"), ("adjusted_p", "1.0"), ("difference", "-1.0"),
          ("lo", "-1"), ("hi", "1.0"), ("q", "0.999"), ("q", "1e-9"), ("repeats", "1"), ("stage", str(2**63 - 1)),
          ("gave_up", "0")]


def _ids(pairs: list[tuple[str, str]]) -> list[str]:
    return [f"{key}={value[:8]}{'...' if len(value) > 8 else ''}{len(value) if len(value) > 8 else ''}" for key, value in pairs]


def _with(text: str, key: str, value: str) -> str:
    """The file with one key's value replaced, or the key added above the tables for a share that was left out."""
    changed, count = re.subn(rf"(?m)^{key} = .*$", lambda _: f"{key} = {value}", text)
    return changed if count else text.replace("\n[kinds]", f"{key} = {value}\n\n[kinds]", 1)


@pytest.fixture(scope="module")
def confirmed(tmp_path_factory: pytest.TempPathFactory) -> Any:
    with pytest.MonkeyPatch.context() as patch:
        folder = tmp_path_factory.mktemp("confirmed")
        stand_in(patch, folder)
        h = ready(folder / "hunts", PLANTED)
        confirm_module().confirm(h)
    path = Path(h.folder) / "findings" / "1.toml"
    return h, path, path.read_text(encoding="utf-8")


@pytest.mark.parametrize(("key", "value"), OUT, ids=_ids(OUT))
def test_a_number_out_of_its_range_is_refused_as_any_other_broken_field(confirmed: Any, key: str, value: str) -> None:
    h, path, whole = confirmed
    path.write_text(_with(whole, key, value), encoding="utf-8")
    for reader, given in ((confirm_module().read_finding, (h, 1)), (confirm_module().read_findings, (h,))):
        error = refused(reader, *given)
        assert error.reason == "unknown finding"
        assert str(error) == f'finding 1 of the hunt "{h.name}" could not be read from 1.toml'


@pytest.mark.parametrize(("key", "value"), WITHIN, ids=_ids(WITHIN))
def test_the_ends_of_a_range_read(confirmed: Any, key: str, value: str) -> None:
    h, path, whole = confirmed
    path.write_text(_with(whole, key, value), encoding="utf-8")
    finding = confirm_module().read_finding(h, 1)
    held = finding.signals["gave_up"] if key == "gave_up" else getattr(finding, key)
    assert held == float(value) if "." in value or "e" in value else held == int(value)


@pytest.mark.parametrize(("key", "value"), [("q", "2.0"), ("rate", "nan"), ("stage", LONG), OUT[-2]],
                         ids=["q", "rate", "stage", "cases"])
@pytest.mark.parametrize("which", [["1"], []], ids=["one", "listing"])
def test_the_command_refuses_in_one_line_and_names_the_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                            capsys: pytest.CaptureFixture[str], which: list[str], key: str,
                                                            value: str) -> None:
    from poisson_break import cli

    with zipfile.ZipFile(REPO / "tests" / "made_by_0_3_6" / "hunts.zip") as archive:
        archive.extractall(tmp_path, [n for n in archive.namelist() if n.startswith("finished/")])
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.chdir(tmp_path / "finished" / "project")
    path = Path("break-runs/desk-1/findings/1.toml")
    path.write_text(_with(path.read_text(encoding="utf-8"), key, value), encoding="utf-8")
    assert cli.main(["findings", *which, "--hunt", "desk-1"]) == 1
    said = capsys.readouterr()
    assert (said.out + said.err).strip() == (f'error: finding 1 of the hunt "desk-1" could not be read from 1.toml: '
                                             f"mend or remove {path.as_posix()}")


@pytest.mark.parametrize("key", ["arm", "control_arm", "reference"])
@pytest.mark.parametrize("run", ["other-confirm-1", "{hunt}", "{hunt}-", "{hunt}-a/../../b", "{hunt}-a b"])
def test_a_run_that_is_not_one_plain_name_of_the_hunt_is_another_hunts(confirmed: Any, key: str, run: str) -> None:
    h, path, whole = confirmed
    path.write_text(_with(whole, key, json.dumps(run.format(hunt=h.name))), encoding="utf-8")
    error = refused(confirm_module().read_finding, h, 1)
    assert error.reason == "unknown finding"
    assert str(error) == f'finding 1 is not one of the hunt "{h.name}"'


@pytest.mark.parametrize("verb", ["replay", "recheck"])
@pytest.mark.parametrize("what", ["store", "the run"])
def test_a_finding_is_not_run_again_from_a_store_outside_the_hunts_folder(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, verb: str, what: str) -> None:
    """Nothing is run and nothing is written there; put back in its place, the store is read again."""
    stand_in(monkeypatch, tmp_path)
    h = ready(tmp_path / "hunts", PLANTED)
    (finding,) = confirm_module().confirm(h).findings
    run = finding.arm if verb == "replay" else finding.reference
    inside = Path(h.store) if what == "store" else Path(h.store) / run
    outside = tmp_path / "elsewhere"
    shutil.move(inside, outside)
    inside.symlink_to(outside)
    before = sorted(path.relative_to(outside) for path in outside.rglob("*"))
    given = (h, 1) if verb == "replay" else (h,)
    error = refused(getattr(confirm_module(), verb), *given)
    assert error.reason == "unknown finding" and "outside" in str(error) and "\n" not in str(error)
    assert sorted(path.relative_to(outside) for path in outside.rglob("*")) == before
    inside.unlink()
    shutil.move(outside, inside)
    assert getattr(confirm_module(), verb)(*given)


# How deep Python reads differs by version and system: 3.14 reads 30,000 lists, and none reads a million.
TOO_DEEP = "[" * 1_000_000 + "]" * 1_000_000


@pytest.mark.parametrize("text", [TOO_DEEP, f'{{"schema": {TOO_DEEP}}}'], ids=["lists", "lists in a key"])
def test_a_hunt_file_nested_too_deep_to_read_is_refused_in_one_line(tmp_path: Path, text: str) -> None:
    from poisson_break.hunt import HuntError, _made, _read_file

    (tmp_path / "hunt.json").write_text(text, encoding="utf-8")
    with pytest.raises(HuntError, match="could not be read") as refusal:
        _read_file(tmp_path)
    assert "\n" not in str(refusal.value)
    assert _made(tmp_path) is None
