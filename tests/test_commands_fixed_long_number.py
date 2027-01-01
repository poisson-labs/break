"""`recheck --fixed --except` with a number too long for Python to read is refused as any other wrong value."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.commands_support import CODES
from tests.test_commands_fixed_refusals import NUMBERS

LONG = "1" * 4301


@pytest.mark.parametrize("given", [LONG, f"1,{LONG}", f"{LONG},1", f"one,{LONG}", "0", "1,0", "", "²", "+1", "1_0"],
                         ids=["long", "second", "first", "beside a word", "zero", "a zero", "none", "a power", "a sign", "a line"])
def test_what_is_no_number_of_a_finding_is_refused(given: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                  capsys: pytest.CaptureFixture[str]) -> None:
    from poisson_break import cli

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    assert cli.main(["recheck", "--fixed", "--except", given, "--yes"]) == CODES["refused"]
    said = capsys.readouterr()
    assert (said.out, said.err.strip()) == ("", f"error: {NUMBERS}")
