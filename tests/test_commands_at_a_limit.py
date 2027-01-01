"""`hunt`, `confirm`, `recheck` and `rate` stopped by a limit say which setting to raise, and the command they print goes on.

The same command meets the same limit again, so the first line names the setting, the table and the file it is in, and its
value now, for hours and for dollars, as `recheck --fixed` does. What is kept is said as it was. The command printed has
`--yes` where it was given and only there, so a build can run it as it stands. With the setting raised, it ends.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest

from tests.commands_support import CODES, WEAK_TO_ERROR, Project, cli, json_document, nexts, project, result_of, settings_text
from tests.look_support import Streams

#: A desk that gives up on a look-up that fails, takes a fiftieth of a second and uses a thousand tokens.
DESK = '''
import time

from poisson_break.apply import wrap
from poisson_prove import Episode

look_up = wrap("lookup_order", lambda order: "shipped")


def desk(cfg, seed):
    time.sleep(0.02)
    try:
        ended = look_up("7") and "resolved"
    except Exception:
        ended = "unresolved"
    return Episode(outcome=ended, t=1.0, horizon=1.0, meta={"reply": ".", "tokens_in": 500, "tokens_out": 500})
'''
#: Each run costs a tenth of a cent: three fit under the cap.
WIDE = {"hours": 2, "dollars": 100, "input_per_million": 1.0, "output_per_million": 1.0}
LOW = {"hours": 0.00001, "dollars": 0.0035}
RAISE = {"hours": "so raise hours under [limits] in break.toml, now 1e-05",
         "dollars": "the next run could pass {} cap of $0.0035, so raise dollars under [limits] in break.toml, now 0.0035"}
WHOSE = {"hunt": "the", "confirm": "the", "recheck": "the", "rate": "its"}
NAMES = {"hunt": "desk-1", "confirm": "desk-1", "recheck": "desk-1", "rate": "desk-rate-1"}
KEPT = {"hunt": r"\d+ runs? of desk-1-control (is|are) kept", "confirm": r"\d+ runs? of desk-1-confirm-control (is|are) kept",
        "recheck": r"\d+ runs? of desk-1-recheck-1-1 (is|are) kept", "rate": r"No rate until it is finished\."}


def limited(proj: Project, **limits: float) -> None:
    proj.write(settings_text(entry="agent:desk", tools={"lookup_order": "read"}, vary={"tools": ["error"]},
                             limits={**WIDE, **limits}) + "\n[rate]\ndraws = 50\n", WEAK_TO_ERROR)


@pytest.fixture(scope="module")
def stages(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """The folder each command is run in: with no hunt, with one that found something, and with a finding."""
    held = {}
    proj = project(tmp_path_factory.mktemp("made"), write=False)
    (proj.folder / "agent.py").write_text(DESK, encoding="utf-8")
    limited(proj)
    for verb, words in (("hunt", None), ("confirm", "hunt"), ("recheck", "confirm")):
        if words is not None:
            ran = cli(proj, words, "--yes")
            assert ran.exit == CODES["done"], ran
        held[verb] = proj.folder.parent.with_name(f"before-{verb}")
        shutil.copytree(proj.folder.parent, held[verb])
    return {**held, "rate": held["hunt"]}


def at(stages: dict[str, Path], verb: str, into: Path) -> Project:
    shutil.copytree(stages[verb], into)
    return Project(folder=into / "project", home=into / "home", runs_log=into / "runs.jsonl")


@pytest.mark.parametrize("limit", LOW)
@pytest.mark.parametrize("verb", NAMES)
def test_the_setting_to_raise_is_named_and_the_command_goes_on(stages: dict[str, Path], tmp_path: Path, verb: str,
                                                               limit: str) -> None:
    proj = at(stages, verb, tmp_path / "at")
    limited(proj, **{limit: LOW[limit]})
    ran = cli(proj, verb, "--yes")
    assert ran.exit == CODES["stopped"], ran
    first = " ".join(result_of(ran, "stopped"))
    assert RAISE[limit].format(WHOSE[verb]) in first and re.search(KEPT[verb], first), ran
    assert limit != "hours" or "have taken the 1e-05 hours" in first, ran
    then = f"poisson-break {verb} --hunt {NAMES[verb]} --yes"
    assert nexts(ran) == [then], ran

    # as it is, the command stops there again, and its document says the same
    again = json_document(cli(proj, *then.split()[1:], "--json"))
    assert again["next"] == [then] and RAISE[limit].format(WHOSE[verb]) in again["sentence"], again
    limited(proj)
    assert cli(proj, *then.split()[1:]).exit == CODES["done"]


@pytest.mark.parametrize("verb", ["hunt", "rate"])
def test_yes_is_on_the_line_only_where_it_was_given(stages: dict[str, Path], tmp_path: Path, verb: str) -> None:
    proj = at(stages, verb, tmp_path / "at")
    limited(proj, dollars=LOW["dollars"])
    asked = cli(proj, verb, streams=Streams(stdin="pty", keys=(b"y\r",)))
    assert asked.exit == CODES["stopped"] and nexts(asked) == [f"poisson-break {verb} --hunt {NAMES[verb]}"], asked
