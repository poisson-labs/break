"""NOTICE says what is true of this package, and claims nothing about a file in another one.

- every package `pyproject.toml` requires has its section, and every package NOTICE says arrives with them has a version,
  a licence and the address of its licence file;
- a requirement with no upper bound is not called pinned;
- no line sends a reader to another package's NOTICE for what this one should say.
"""

from __future__ import annotations

import re
import tomllib

from tests.conftest import REPO

TEXT = (REPO / "NOTICE").read_text(encoding="utf-8")
RULE = "-" * 80
#: The packages that arrive only because Prove, Trace, Rich or prompt_toolkit requires them, on macOS and Linux.
ARRIVE = ("linkify-it-py", "markdown-it-py", "mdit-py-plugins", "mdurl", "numpy", "pandas", "platformdirs", "pyarrow",
          "Pygments", "python-dateutil", "scipy", "textual", "threadpoolctl", "typing_extensions", "tzdata", "wcwidth")


def sections() -> list[str]:
    return [part.strip("\n") for part in TEXT.split(RULE)]


def required() -> list[str]:
    with (REPO / "pyproject.toml").open("rb") as held:
        return list(tomllib.load(held)["project"]["dependencies"])


def test_every_requirement_has_a_section_and_none_is_called_pinned() -> None:
    bodies = [part for part in sections() if not part.startswith("Packages that arrive")]
    for line in required():
        name = re.match(r"[A-Za-z0-9._-]+", line)
        assert name is not None
        assert any(f"the {name.group()} distribution" in " ".join(part.split()) for part in bodies), name.group()
        assert "==" not in line and "<=" not in line, line
    assert "pinned" not in TEXT and "exact version" not in " ".join(TEXT.split())


def test_each_package_that_arrives_with_them_has_its_version_address_and_licence() -> None:
    (part,) = [part for part in sections() if part.startswith("Packages that arrive")]
    entries = re.findall(r"^(\S+) (\d\S*), through (.+)\n(https://github\.com/\S+)\nLicence: (\S.*)$", part, re.MULTILINE)
    assert tuple(name for name, *_ in entries) == ARRIVE


def test_no_line_rests_on_another_package_s_notice() -> None:
    assert re.findall(r"\bNOTICE\b", TEXT) == []
