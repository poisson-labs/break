"""What the `rate` command's tests share: a project that asks for a rate, the command run in it on a script, and the
rate read back from its folder.

A rate is a hunt folder of its own, `<target>-rate-<n>`, with one arm, `<target>-rate-<n>-rate`, and `rate.json`. The
agent is `tests/rate_targets.py`: every run does what the script says for its number, so what a rate must print is known
before it starts. Everything is read from what the command printed and wrote, never from the code that made it.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from tests.commands_support import SEED, Project, cases, cli, notes, nexts, read_json, settings_text, stored, strip
from tests.commands_support import project as plain_project
from tests.distribution_support import mix_text, module, planned
from tests.look_support import Ran

RATE = "desk-rate-1"
AGAIN = "poisson-break rate --again"
#: The mix most of these tests draw from: some requests with nothing changed, two faults on the first lookup.
WEIGHTS = {"no change": "6", "tool:lookup_order#1=error": "3", "tool:lookup_order#1=timeout": "1"}
#: The last thing the settings' other tables hold in a project whose mix Break makes: three faults on two tools.
DEFAULT_CHANGES = 6

PLAN_FIELDS = ("schema", "verdict", "sentence", "estimate", "source", "dollars", "hunt", "number", "distribution",
               "draws", "left", "cases", "cap")
RESULT_FIELDS = ("schema", "verdict", "sentence", "hunt", "number", "distribution", "state", "result", "earlier",
                 "notes")
RATE_FIELDS = ("schema", "number", "state", "distribution", "design", "draws", "seed", "cases", "result")


def rate_table(*, mix: str | None = None, draws: int | None = None) -> str:
    lines = [f"mix = {json.dumps(mix)}"] if mix is not None else []
    lines += [f"draws = {draws}"] if draws is not None else []
    return "\n[rate]\n" + "\n".join(lines) + "\n" if lines else ""


def settings(*, mix: str | None = "mix.toml", draws: int | None = 50, entry: str = "tests.rate_targets:desk",
             **tables: Any) -> str:
    return settings_text(entry=entry, **tables) + rate_table(mix=mix, draws=draws)


def project(tmp_path: Path, case_list: Iterable[Mapping[str, Any]] | None = None, *,
            weights: Mapping[str, str] | None = WEIGHTS, name: str | None = None, draws: int | None = 50,
            **tables: Any) -> Project:
    """A project whose `break.toml` asks for a rate: on `mix.toml` with these weights, or on Break's own mix for
    `weights=None`. Two cases unless given."""
    made = plain_project(tmp_path, write=False)
    made.write(settings(mix=None if weights is None else "mix.toml", draws=draws, **tables),
               cases(2) if case_list is None else case_list)
    if weights is not None:
        write_mix(made, weights, name=name)
    return made


def write_mix(proj: Project, weights: Mapping[str, str], *, file: str = "mix.toml", name: str | None = None) -> None:
    (proj.folder / file).write_text(mix_text(weights, name=name), encoding="utf-8")


def script(proj: Project, **runs: Any) -> None:
    """What each run does, by its number: see `tests/rate_targets.py`."""
    path = proj.folder.parent / "script.json"
    path.write_text(json.dumps(runs), encoding="utf-8")
    proj.env["BREAK_TEST_SCRIPT"] = str(path)


def rate(proj: Project, *words: str, **options: Any) -> Ran:
    return cli(proj, "rate", *words, **options)


def measured(proj: Project, *words: str, code: int = 0) -> Ran:
    """`rate --yes`, which must end with this exit code."""
    ran = rate(proj, *(words or ("--yes",)))
    assert ran.exit == code, ran
    return ran


def about(proj: Project, hunt: str = RATE) -> dict[str, Any]:
    held = read_json(proj.hunt(hunt) / "rate.json")
    assert isinstance(held, dict)
    return held


def hunt_file(proj: Project, hunt: str = RATE) -> dict[str, Any]:
    held = read_json(proj.hunt(hunt) / "hunt.json")
    assert isinstance(held, dict)
    return held


def rows(proj: Project, hunt: str = RATE) -> list[dict[str, Any]]:
    """A rate's rows in draw order: the draw's number, the case and the condition the row's own record names, the run's
    seed, its outcome (`None` for a run not counted) and the record."""
    found = []
    for row in stored(proj, hunt, "rate"):
        record, cell = row["meta"]["poisson_break"], row["config"]
        assert (cell["case"], cell["condition"]) == (record["case"], record["condition"]["name"])
        assert set(cell) == {"case", "condition", "draw", "rate"}
        found.append({"draw": int(cell["draw"]), "rate": int(cell["rate"]), "case": record["case"],
                      "condition": record["condition"]["name"], "seed": int(row["seed"]),
                      "outcome": row["outcome"] if isinstance(row["outcome"], str) else None, "record": record})
    return sorted(found, key=lambda one: one["draw"])


def drawn(proj: Project, hunt: str = RATE) -> list[tuple[str, str]]:
    return [(one["condition"], one["case"]) for one in rows(proj, hunt)]


def expected(proj: Project, hunt: str = RATE, *, count: int | None = None) -> list[tuple[str, str]]:
    """The runs the pure draw gives for the design a rate's files hold: each a condition and a case's id."""
    design, held = about(proj, hunt), hunt_file(proj, hunt)
    return [(name, held["cases"][place]) for name, place in
            planned(held["distribution"], count or design["draws"], seed=design["seed"], number=design["number"],
                    cases=len(held["cases"]))]


def said(ran: Ran) -> list[str]:
    """Stdout's lines from the result's verdict line on: what a plain run prints under its plan."""
    lines = strip(ran.out).splitlines()
    starts = [n for n, text in enumerate(lines) if text.startswith(("measured  ", "no rate  ", "stopped  "))]
    assert len(starts) == 1, f"not one result:\n{ran}"
    return lines[starts[0]:]


def one_note(ran: Ran, start: str) -> str:
    found = [text for text in notes(ran) if text.startswith("note: " + start)]
    assert len(found) == 1, f"not one note starting {start!r}:\n{ran}"
    return found[0].removeprefix("note: ")


def document_of(weights: Mapping[str, str], *, name: str | None = None, file: str = "mix.toml") -> dict[str, Any]:
    from tests.distribution_support import document

    return document(weights, name=name, file=file)


def percentages(text: str) -> list[str]:
    import re

    return re.findall(r"\d+(?:\.\d+)?%", text)


__all__ = ["AGAIN", "DEFAULT_CHANGES", "PLAN_FIELDS", "RATE", "RATE_FIELDS", "RESULT_FIELDS", "SEED", "WEIGHTS",
           "Project", "Sequence", "about", "cases", "cli", "document_of", "drawn", "expected", "hunt_file", "measured",
           "module", "nexts", "notes", "one_note", "percentages", "project", "rate", "rate_table", "read_json", "rows",
           "said", "script", "settings", "strip", "write_mix"]
