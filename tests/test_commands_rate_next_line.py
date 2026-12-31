"""A rate ends with the command that fits what it measured.

- Runs failed: `findings`, the list of what to fix, where the last hunt has findings, and `hunt` where it has none or there
  is no hunt yet.
- No run failed: `recheck --fixed`, which holds the findings to staying fixed, where there are any, and `hunt` where nothing
  was hunted yet. Where a hunt has looked and has no finding there is no command to print.
- The command printed runs from the same folder, the rate shown again prints the same, `--json` has it in `next`, and a rate
  made since is no hunt.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.commands_support import CODES, WEAK_TO_ERROR, Project, cli, json_document, nexts, project, settings_text

#: A desk that gives up when its look-up fails, or, once `sound` is there, answers all the same.
AGENT = '''
import pathlib

from poisson_break.apply import wrap
from poisson_prove import Episode

look_up = wrap("lookup_order", lambda order: "shipped")
SOUND = pathlib.Path(__file__).with_name("sound")


def desk(cfg, seed):
    try:
        ended = look_up("7") and "resolved"
    except Exception:
        ended = "resolved" if SOUND.exists() else "unresolved"
    return Episode(outcome=ended, t=1.0, horizon=1.0, meta={"reply": "."})
'''
HUNT, FINDINGS, FIXED = "poisson-break hunt", "poisson-break findings", "poisson-break recheck --fixed --hunt desk-1"
STAGES: dict[str, tuple[str, ...]] = {"no hunt": (), "nothing found": ("hunt",), "a finding": ("hunt", "confirm")}


def _with(tmp_path: Path, stage: str) -> Project:
    """A project whose last hunt has a finding, has none, or is not there."""
    proj = project(tmp_path, write=False)
    proj.write(settings_text(entry="agent:desk", tools={"lookup_order": "read"}) + "\n[rate]\ndraws = 50\n", WEAK_TO_ERROR)
    (proj.folder / "agent.py").write_text(AGENT, encoding="utf-8")
    _sound(proj, stage == "nothing found")
    for verb in STAGES[stage]:
        ran = cli(proj, verb, "--yes")
        assert ran.exit == CODES["done"], ran
    return proj


def _sound(proj: Project, is_so: bool) -> None:
    (proj.folder / "sound").touch() if is_so else (proj.folder / "sound").unlink(missing_ok=True)


@pytest.mark.parametrize(("stage", "fails", "then"), [
    ("no hunt", True, [HUNT]), ("nothing found", True, [HUNT]), ("a finding", True, [FINDINGS]),
    ("no hunt", False, [HUNT]), ("nothing found", False, []), ("a finding", False, [FIXED])])
def test_a_rate_ends_with_what_fits_it(tmp_path: Path, stage: str, fails: bool, then: list[str]) -> None:
    proj = _with(tmp_path, stage)
    _sound(proj, not fails)
    ran = cli(proj, "rate", "--yes")
    assert ran.exit == CODES["done"] and nexts(ran) == then, ran
    assert nexts(cli(proj, "rate")) == then, "shown again"
    document = json_document(cli(proj, "rate", "--json"))
    assert document.get("next", []) == then and (document["result"]["failed"] > 0) == fails, document
    if then in ([FINDINGS], [FIXED]):
        follow = cli(proj, *then[0].split()[1:], *(["--yes"] if then == [FIXED] else []))
        assert follow.exit == CODES["done"], follow
