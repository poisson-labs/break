"""`findings` shows a finished hunt as it was made, however often `break.toml` now asks for the control of the next one."""

from __future__ import annotations

import contextlib

import pytest

from tests.commands_support import (
    CODES, MIXED, MIXED_CANDIDATES, MIXED_SETTINGS, Project, cli, files_under, json_document, opened, prepared, project)


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> Project:
    """A confirmed hunt whose control has three runs of each case, some of them failed."""
    from poisson_break.confirm import confirm

    proj = project(tmp_path_factory.mktemp("made"), MIXED, **MIXED_SETTINGS)
    prepared(proj, MIXED_CANDIDATES)
    with contextlib.chdir(proj.folder):
        confirm(opened(proj, "desk-1"))
    return proj


@pytest.mark.parametrize("now", [1, 5], ids=["fewer", "more"])
def test_a_hunt_is_shown_as_it_was_made(now: int, made: Project) -> None:
    whole = made.settings.read_text(encoding="utf-8")
    assert whole.count('"control_repeats" = 3') == 1
    shown = [cli(made, *words) for words in (("findings",), ("findings", "--json"), ("findings", "1"))]
    assert {ran.exit for ran in shown} == {CODES["done"]}
    control = json_document(shown[1])["control"]
    assert control and {one["runs"] for one in control} == {3}
    held = files_under(made.hunts)
    made.settings.write_text(whole.replace('"control_repeats" = 3', f'"control_repeats" = {now}'), encoding="utf-8")
    try:
        for words, before in zip((("findings",), ("findings", "--json"), ("findings", "1")), shown, strict=True):
            ran = cli(made, *words)
            assert (ran.exit, ran.out, ran.err) == (before.exit, before.out, before.err), ran
    finally:
        made.settings.write_text(whole, encoding="utf-8")
    assert files_under(made.hunts) == held


def test_a_hunt_that_is_not_there_is_refused_as_ever(made: Project) -> None:
    ran = cli(made, "findings", "--hunt", "desk-9")
    assert ran.exit == CODES["refused"] and 'there is no hunt named "desk-9"' in ran.err, ran
