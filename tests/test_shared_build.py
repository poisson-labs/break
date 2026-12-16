"""The tree is built once in a test run, and the tests that read what it builds share that build.

- The wheel and the sdist the `dist` fixture hands over are the two a build of this tree makes, and are the same files
  for every test that asks, in every worker when the suite runs in several.
- No other test file starts a build of its own, but the one that changes the tree first: what it builds is not this
  tree, so it cannot share.
"""

from __future__ import annotations

from pathlib import Path

import poisson_break
from tests.conftest import TESTS, Dist

#: The files that start a build, and why each may.
BUILD = {"conftest.py": "the shared build", "test_release_compat_text.py": "a tree with other requirements"}


def test_the_shared_build_is_this_version_s_wheel_and_sdist(dist: Dist, wheel: Path) -> None:
    version = poisson_break.__version__
    assert dist.wheel.name == f"poisson_break-{version}-py3-none-any.whl"
    assert dist.sdist.name == f"poisson_break-{version}.tar.gz"
    assert wheel == dist.wheel
    assert sorted(p.name for p in dist.wheel.parent.iterdir()) == sorted([dist.wheel.name, dist.sdist.name])


def test_no_other_test_file_builds_the_tree() -> None:
    command = '"hatchling", ' + '"build"'
    found = {p.name for p in TESTS.glob("*.py") if command in p.read_text(encoding="utf-8")}
    assert found == set(BUILD)
