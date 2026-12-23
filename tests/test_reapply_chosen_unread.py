"""Why `chosen` could not read a finding file is in the refusal's own line.

Held here: a file that may not be read, a folder, a path through a file, bytes that are not UTF-8 and text that is not
TOML are each `unknown finding`, each with its own reason in one line that names the path once, and with the error it
came from as `__cause__`. The line holds nothing of what the file holds: Python's own errors quote a byte or a key of
it, so the line gives the place and not their words.
"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any

import pytest

from tests.reapply_support import finding_text, reapply, refusal

MARK = "Quorvexilian"


def _refused(path: Path, cause: type[BaseException]) -> str:
    """The refusal's line after the path, with all that holds of every one checked."""
    error = refusal(reapply().chosen, path)
    assert error.reason == "unknown finding"
    assert isinstance(error.__cause__, cause), repr(error.__cause__)
    text = str(error)
    assert text.count(str(path)) == 1 and MARK not in text, text
    lead = f"the finding at {path} "
    assert text.startswith(lead), text
    return text.removeprefix(lead)


def test_a_file_that_may_not_be_read_says_permission_denied(tmp_path: Path) -> None:
    path = tmp_path / "finding.toml"
    path.write_text(finding_text(), encoding="utf-8")
    path.chmod(0)
    if os.access(path, os.R_OK):
        pytest.skip("this user may read any file")
    assert _refused(path, PermissionError) == "could not be read (Permission denied)"


def test_a_folder_says_it_is_one(tmp_path: Path) -> None:
    path = tmp_path / "finding.toml"
    path.mkdir()
    assert _refused(path, IsADirectoryError) == "could not be read (Is a directory)"


def test_a_path_through_a_file_says_so(tmp_path: Path) -> None:
    (tmp_path / "finding.toml").write_text(finding_text(), encoding="utf-8")
    assert _refused(tmp_path / "finding.toml" / "1.toml", NotADirectoryError) == "could not be read (Not a directory)"


@pytest.mark.parametrize(("lines", "line"), [(0, 1), (3, 4), (40_000, 40_001)])
def test_bytes_that_are_not_utf_8_name_their_line(tmp_path: Path, lines: int, line: int) -> None:
    path = tmp_path / "finding.toml"
    path.write_bytes(b"# a line\n" * lines + f'note = "{MARK}'.encode() + b'\xff"\n')
    assert _refused(path, UnicodeDecodeError) == f"could not be read (line {line} is not text in UTF-8)"


@pytest.mark.parametrize(("text", "place"), [
    ("a = \n", "line 1, column 5"),
    (f"a = 1\r\n{MARK} = \r\n", f"line 2, column {len(MARK) + 4}"),
    # tomllib's words for these hold the key, or the character
    (f"[{MARK}]\n[{MARK}]\n", f"line 2, column {len(MARK) + 2}"),
    (f"a = {{ {MARK} = 1, {MARK} = 2 }}\n", None),
    ("a = '\x01'\n", None),
    (f'a = """{MARK}', "end of document"),
], ids=["no value", "the second line", "a table twice", "a key twice", "a control character", "text never closed"])
def test_text_that_is_not_toml_names_its_place(tmp_path: Path, text: str, place: Any) -> None:
    path = tmp_path / "finding.toml"
    path.write_bytes(text.encode())
    said = _refused(path, tomllib.TOMLDecodeError)
    if place is not None:
        assert said == f"is not TOML (at {place})"
    else:
        assert said.startswith("is not TOML (at line 1, column ") and "\x01" not in said and "\\x01" not in said


def test_a_key_that_looks_like_a_place_is_not_taken_for_one(tmp_path: Path) -> None:
    path = tmp_path / "finding.toml"
    key = '"(at line 9, column 9)"'
    path.write_text(f"[{key}]\n[{key}]\n", encoding="utf-8")
    said = _refused(path, tomllib.TOMLDecodeError)
    assert said.startswith("is not TOML (at line 2, column ") and "9" not in said
