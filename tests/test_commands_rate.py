"""`rate`, the command: its plan, its question, its exit codes, its JSON documents and its help.

- BD.43  the verdict line first; `measured` exits 0, `no rate` and `stopped` 3, Ctrl-C 130, a refusal 1, a wrong command
  line 2; a no and a dry run leave nothing; the plan's rows in order with the estimate last; the two documents, field by
  field; and every `next:` that finishes or shows a rate names it
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.commands_support import (
    MIXED,
    REAL,
    VERBS,
    cli,
    err_lines,
    files_under,
    json_document,
    out_lines,
    paths_under,
    prepared,
    refused_once,
)
from tests.look_support import Streams
from tests.rate_support import (
    AGAIN,
    PLAN_FIELDS,
    RATE,
    RESULT_FIELDS,
    WEIGHTS,
    Project,
    about,
    cases,
    document_of,
    hunt_file,
    measured,
    nexts,
    notes,
    project,
    rate,
    rows,
    said,
    script,
    settings,
    strip,
    write_mix,
)

ID = "a3fbe99379e6"
NEEDS = "  needs     every run to start clean: no memory or data carried from one run to the next"


def plan_lines(lines: list[str]) -> list[str]:
    """The plan's own lines: its first line and the rows under it."""
    assert lines[0].startswith("plan  "), lines
    return [lines[0], *[text for text in lines[1:] if text.startswith("  ")]]


# ---------------------------------------------------------------------------
# the plan
# ---------------------------------------------------------------------------


def test_bd43_the_plan_says_the_mix_the_draws_and_what_a_range_needs(tmp_path: Path) -> None:
    """BD.43. The plan to the letter, its rows in order and the estimate last, for a mix with a label; then the note
    that tools are called for real; and nothing made, nothing run."""
    p = project(tmp_path, cases(3), name="busy hours", draws=200, limits={"dollars": 5.0, "input_per_million": 1.0,
                                                                         "output_per_million": 1.0})
    ran = rate(p, "--dry-run")
    ident = document_of(WEIGHTS, name="busy hours")["id"][:12]
    assert ran.exit == 0
    assert out_lines(ran) == [
        f'plan  a rate of desk under the mix "busy hours" ({ident}), 200 draws',
        '  mix       mix.toml, 3 conditions, "no change" 60.0%',
        "  draws     200, each one case of 3 and one condition from the mix, run once",
        "  target    tests.rate_targets:desk (rollout)",
        "  tools     lookup_order (read), check_policy (read)",
        NEEDS,
        "  cap       $5.00, 2 hours",
        "  estimate  200 runs, from the plan's counts",
    ]
    assert [text for text in notes(ran) if REAL in text] == notes(ran) != []
    assert paths_under(p.hunts) == [] and p.runs() == []


def test_bd43_the_plan_under_breaks_own_mix_calls_it_a_stress_mix(tmp_path: Path) -> None:
    """BD.43. The name of the agent is the word its rates are numbered from; a mix with no weight on "no change" says
    so in both kinds of mix."""
    p = project(tmp_path, weights=None, draws=None, entry="tests.rate_targets:night_desk")
    lines = plan_lines(out_lines(measured(p, "--dry-run")))
    assert lines[0].startswith("plan  a rate of night-desk under Break's stress mix of 6 changes (")
    assert lines[0].endswith("), 200 draws"), "200 draws where none is asked for"
    assert lines[1] == ("  mix       Break's own: equal weights on 6 single changes, no \"no change\". A stress mix, not "
                        "your traffic")
    p.write(settings())
    write_mix(p, {"tool:lookup_order#1=error": "1"})
    assert plan_lines(out_lines(rate(p, "--dry-run")))[1] == '  mix       mix.toml, 1 condition, no "no change"'


def test_bd43_a_finished_control_gives_the_estimate_in_dollars(tmp_path: Path) -> None:
    """BD.43. After a hunt's control the estimate is dollars, and where they are above the cap one line says what that
    means, before the estimate, which stays last."""
    prices = {"input_per_million": 1.0, "output_per_million": 0.0}
    p = project(tmp_path, cases(2, tokens=[4000, 0]), draws=200, limits={"dollars": 5.0, **prices},
                entry="tests.commands_targets:desk")
    prepared(p, [])
    lines = plan_lines(out_lines(rate(p, "--dry-run")))
    assert lines[-1] == "  estimate  about $0.80, from desk-1's control stage, $0.0040 a run"
    held = json_document(rate(p, "--dry-run", "--json"))
    assert held["estimate"] == "about $0.80" and held["dollars"] == pytest.approx(0.8)
    assert held["source"] == "desk-1's control stage, $0.0040 a run"
    p.write(p.settings.read_text(encoding="utf-8").replace('"dollars" = 5.0', '"dollars" = 0.5'))
    lines = plan_lines(out_lines(rate(p, "--dry-run")))
    assert lines[-3:] == [
        "  cap       $0.50, 2 hours",
        "  the estimate is above the cap: the rate would stop before its last draw, and give no rate until it is "
        "finished",
        "  estimate  about $0.80, from desk-1's control stage, $0.0040 a run"]


def test_bd43_finishing_a_rate_is_planned_as_that(tmp_path: Path) -> None:
    """BD.43. The plan's first line says what is left, the rest is the same, and it asks again before it runs."""
    p = project(tmp_path)
    before = plan_lines(out_lines(measured(p, "--dry-run")))
    script(p, stop=[31])
    measured(p, code=130)
    lines = plan_lines(out_lines(rate(p, "--dry-run")))
    assert lines[0] == f"plan  finish {RATE}: 20 of 50 draws left"
    assert lines[1:-1] == before[1:-1] and lines[-1] == "  estimate  20 runs, from the plan's counts"
    held = json_document(rate(p, "--hunt", RATE, "--dry-run", "--json"))
    assert (held["hunt"], held["draws"], held["left"]) == (RATE, 50, 20)
    assert len(rows(p)) == 30


# ---------------------------------------------------------------------------
# the question, and the exit codes
# ---------------------------------------------------------------------------


def test_bd43_a_no_runs_nothing_and_leaves_nothing(tmp_path: Path) -> None:
    """BD.43."""
    p = project(tmp_path)
    ran = rate(p, streams=Streams(stdin="pty", keys=(b"n\r",)))
    assert ran.exit == 0 and said(ran)[0] == "stopped  nothing was run", ran
    assert paths_under(p.hunts) == [] and p.runs() == []


def test_bd43_a_yes_runs_it(tmp_path: Path) -> None:
    p = project(tmp_path)
    ran = rate(p, streams=Streams(stdin="pty", keys=(b"y\r",)))
    assert ran.exit == 0 and said(ran)[0].startswith("measured  "), ran
    assert len(rows(p)) == 50


def test_bd43_with_no_terminal_and_no_yes_it_is_refused(tmp_path: Path) -> None:
    """BD.43. Exit 1, naming `--yes`, with nothing made."""
    p = project(tmp_path)
    ran = rate(p)
    assert ran.exit == 1 and any(text.startswith("error: ") and "--yes" in ran.err for text in err_lines(ran)), ran
    assert paths_under(p.hunts) == [] and p.runs() == []


def test_bd43_a_named_rate_and_a_new_one_together_are_a_wrong_command_line(tmp_path: Path) -> None:
    """BD.43. Exit 2."""
    p = project(tmp_path)
    measured(p)
    left = files_under(p.hunts)
    ran = rate(p, "--hunt", RATE, "--again", "--yes")
    line = refused_once(ran, 2)
    assert "--hunt" in line and "--again" in line
    assert files_under(p.hunts) == left


@pytest.mark.parametrize("text, words", [
    ("schema = 1", "schema"),
    ('schema = "poisson_break.distribution/1"\n[weights]\n"tool:send_email#1=error" = 1\n', "send_email"),
], ids=["not a mix", "a tool the settings do not list"])
def test_bd43_a_bad_mix_file_is_refused_before_any_run(tmp_path: Path, text: str, words: str) -> None:
    """BD.43. One line, exit 1, no folder."""
    p = project(tmp_path)
    (p.folder / "mix.toml").write_text(text, encoding="utf-8")
    assert words in refused_once(rate(p, "--yes"), 1)
    assert paths_under(p.hunts) == [] and p.runs() == []


def test_bd43_a_mix_file_that_is_not_there_and_nothing_to_draw_from_are_refused(tmp_path: Path) -> None:
    """BD.43. No file; and, with no mix named, settings that let Break change nothing."""
    p = project(tmp_path)
    (p.folder / "mix.toml").unlink()
    assert "mix.toml" in refused_once(rate(p, "--yes"), 1)
    p.write(settings(mix=None, vary={"tools": []}))
    assert "nothing" in refused_once(rate(p, "--yes"), 1)
    assert paths_under(p.hunts) == [] and p.runs() == []


# ---------------------------------------------------------------------------
# the documents
# ---------------------------------------------------------------------------


def _whole(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_the_mix(held: dict[str, Any], stored: dict[str, Any], no_change: str | None) -> None:
    assert list(held) == ["id", "kind", "name", "file", "conditions", "no_change"]
    assert held == {"id": stored["id"], "kind": stored["kind"], "name": stored["name"], "file": stored["file"],
                    "conditions": len(stored["entries"]), "no_change": no_change}
    assert _whole(held["conditions"]) and len(held["id"]) == 64


def test_bd43_the_plans_document_field_by_field(tmp_path: Path) -> None:
    """BD.43. `poisson_break.rate-plan/1`: the fields in order, each of its type; the hunt is the one that would be
    made; there is no `next` key."""
    p = project(tmp_path, name="busy hours")
    held = json_document(measured(p, "--dry-run", "--json"))
    assert tuple(held) == PLAN_FIELDS
    assert (held["schema"], held["verdict"]) == ("poisson_break.rate-plan/1", "plan")
    stored = document_of(WEIGHTS, name="busy hours")
    assert held["sentence"] == f'a rate of desk under the mix "busy hours" ({stored["id"][:12]}), 50 draws'
    assert (held["estimate"], held["source"], held["dollars"]) == ("50 runs", "the plan's counts", None)
    assert (held["hunt"], held["number"]) == (RATE, 1)
    _is_the_mix(held["distribution"], stored, "6/10")
    assert (held["draws"], held["left"], held["cases"]) == (50, 50, 2)
    assert all(_whole(held[key]) for key in ("number", "draws", "left", "cases"))
    assert held["cap"] == {"dollars": None, "hours": 2} and list(held["cap"]) == ["dollars", "hours"]
    assert paths_under(p.hunts) == []


@pytest.mark.parametrize("runs, code, verdict, state", [
    ({"failed": list(range(1, 11))}, 0, "measured", "finished"),
    ({"lost": [1, 2, 3, 4, 5, 6]}, 3, "no rate", "no_rate"),
    ({"unclassed": [9]}, 3, "stopped", "unfinished"),
])
def test_bd43_the_results_document_field_by_field(tmp_path: Path, runs: dict[str, Any], code: int, verdict: str,
                                             state: str) -> None:
    """BD.43. `poisson_break.rate-result/1` for each verdict: the fields in order, the result equal to the stored one,
    and `next` there only where there is a command to run."""
    p = project(tmp_path, weights=None)
    script(p, **runs)
    held = json_document(measured(p, "--yes", "--json", code=code))
    assert tuple(held) == (RESULT_FIELDS if verdict == "measured" else (*RESULT_FIELDS, "next"))
    assert (held["schema"], held["verdict"], held["state"]) == ("poisson_break.rate-result/1", verdict, state)
    assert (held["hunt"], held["number"], held["earlier"], held["notes"]) == (RATE, 1, [], [])
    _is_the_mix(held["distribution"], hunt_file(p)["distribution"], None)
    assert (held["distribution"]["name"], held["distribution"]["file"]) == (None, None)
    assert held["result"] == about(p)["result"] and (held["result"] is None) == (verdict == "stopped")
    if held["result"] is not None:
        assert held["sentence"] == held["result"]["sentence"]
        result = held["result"]
        assert all(_whole(result[key]) for key in ("failed", "counted", "not_counted", "draws"))
        assert result["draws"] == 50 and _whole(result["counts"]["changed"]["landed"])
    if verdict == "no rate":
        assert held["next"] == [AGAIN]
    elif verdict == "stopped":
        assert held["next"][-1] == f"poisson-break rate --hunt {RATE}"
        assert all(isinstance(text, str) for text in held["next"])


def test_bd43_the_printed_result_and_the_document_say_the_same(tmp_path: Path) -> None:
    p = project(tmp_path)
    script(p, failed=[1, 2, 3, 4, 5, 6, 7])
    first = said(measured(p))[0]
    assert first == "measured  " + json_document(rate(p, "--json"))["sentence"]


# ---------------------------------------------------------------------------
# naming the hunt
# ---------------------------------------------------------------------------


def _two_rates(p: Project) -> None:
    """The first stopped and left, because the seed moved; a second made; then the first's own seed put back."""
    script(p, stop=[21, 81])
    measured(p, code=130)
    p.write(settings(search={"seed": 77}))
    measured(p, "--again", "--yes")
    p.write(settings())


def test_bd43_every_next_line_for_the_older_rate_names_it(tmp_path: Path) -> None:
    """BD.43. With two rates on disk, a plain `rate` is about the second, so a command to go on with the first names
    it: from the first stopped again, and from another command that was handed it."""
    p = project(tmp_path)
    _two_rates(p)
    finish = f"poisson-break rate --hunt {RATE}"
    ran = measured(p, "--hunt", RATE, "--yes", code=130)
    assert said(ran)[0].startswith(f"stopped  {RATE} stopped at 30 of 50 draws (")
    assert nexts(ran) == [finish] and about(p)["state"] == "unfinished"
    assert nexts(cli(p, "findings", "--hunt", RATE)) == [finish]
    assert said(rate(p))[0].startswith("measured  ") and about(p, "desk-rate-2")["state"] == "finished"
    done = measured(p, "--hunt", RATE, "--yes")
    assert said(done)[0].startswith("measured  ") and len(rows(p)) == 50


# ---------------------------------------------------------------------------
# the help
# ---------------------------------------------------------------------------


def test_bd43_the_help_lists_the_command_and_its_options(tmp_path: Path) -> None:
    """`rate` is listed with the others, and its own help names each option it takes and says what leaving it out
    does."""
    p = project(tmp_path)
    top = strip(cli(p, "--help").out)
    assert "one of the nine commands below" in " ".join(top.split())
    assert all(any(line.split()[:1] == [verb] for line in top.splitlines()) for verb in (*VERBS, "rate"))
    own = " ".join(strip(cli(p, "rate", "--help").out).split())
    for option in ("--hunt", "--again", "--yes", "--dry-run", "--json", "--plain", "--debug"):
        assert option in own
    assert own.count("left out") >= 6


def test_bd43_cases_that_fail_with_no_change_do_not_stop_a_rate(tmp_path: Path) -> None:
    """The desk that fails half its runs is measured like any other: more than half failing sets nothing aside."""
    p = project(tmp_path, MIXED, entry="tests.commands_targets:desk", weights={"no change": "1"})
    measured(p)
    assert about(p)["result"]["failed"] == sum(one["outcome"] == "failed" for one in rows(p)) > 10
