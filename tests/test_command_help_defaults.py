"""Every argument's help says what happens when it is left out.

The shared look's rule 2: every verb's `--help` gives help text for every argument with its
default, or says it has none. Break's help says it in one of three ways: `left out, ...` with
what happens, `no default`, or the hunt option's `... when left out`. The `init` flags that set a
key of the settings file name the value the file gets, read from the settings module itself, so
the help cannot drift from what `init` writes.
"""

from __future__ import annotations

import argparse
import importlib
import re

import pytest

from tests.conftest import run_command

#: The ways a help text may state its default.
STATES = re.compile(r"\bleft out\b|\bno default\b")


def _parsers() -> list[tuple[str, argparse.ArgumentParser]]:
    cli = importlib.import_module("poisson_break.cli")
    top = cli.build_parser("poisson-break")
    found = [("poisson-break", top)]
    for action in top._actions:
        if isinstance(action, argparse._SubParsersAction):
            found += sorted(action.choices.items())
    return found


def _helps() -> list[tuple[str, str, str]]:
    """Each argument of the command and of every verb, as (verb, argument, help), leaving out
    argparse's own `-h`."""
    out = []
    for verb, parser in _parsers():
        for action in parser._actions:
            if isinstance(action, argparse._HelpAction):
                continue
            name = "/".join(action.option_strings) or action.metavar or action.dest
            out.append((verb, str(name), str(action.help)))
    return out


def test_there_are_arguments_to_read() -> None:
    verbs = {verb for verb, _, _ in _helps()}
    assert verbs == {"poisson-break", "init", "doctor", "catalog", "hunt", "confirm", "findings", "replay",
                     "recheck", "rate"}
    assert len(_helps()) > 60


@pytest.mark.parametrize("verb, name, text", _helps(), ids=[f"{v} {n}" for v, n, _ in _helps()])
def test_every_argument_states_its_default(verb: str, name: str, text: str) -> None:
    assert STATES.search(re.sub(r"\s+", " ", text)), f"{verb} {name}: {text!r}"


def test_no_init_flag_leaves_its_default_unnamed() -> None:
    vague = [(verb, name) for verb, name, text in _helps() if "takes its default" in text]
    assert vague == []


def _init_help(flag: str) -> str:
    parser = dict(_parsers())["init"]
    (action,) = [a for a in parser._actions if flag in a.option_strings]
    return re.sub(r"\s+", " ", str(action.help))


@pytest.mark.parametrize("flag, said", [
    ("--kind", "left out, rollout"),
    ("--checks", "left out, crashed, hung, ran_out, forbidden_call, followed_plant, duplicate_write, wrong"),
    ("--outcomes", "left out, none"),
    ("--retry-storm-after", "left out, 5"),
    ("--max-tool-calls", "left out, none"),
    ("--run-seconds", "left out, 120"),
    ("--vary-inputs", "left out, typos, reordered, padded, cut_short, variant"),
    ("--vary-model", "left out, none"),
    ("--max-call", "left out, 3"),
    ("--strategy", "left out, screen"),
    ("--runs", "left out, 400"),
    ("--seed", "left out, 20261005"),
    ("--max-difference", "left out, 0.2"),
    ("--q", "left out, 0.05"),
    ("--dollars", "left out, none"),
    ("--hours", "left out, 2"),
    ("--folder", "left out, break-runs"),
])
def test_an_init_flag_names_the_value_init_writes(flag: str, said: str) -> None:
    assert said in _init_help(flag), _init_help(flag)


def test_each_init_value_flag_names_what_the_settings_module_reads_when_it_is_left_out() -> None:
    """Every flag that sets one key names that key's value in settings made from the fewest
    flags `init` needs, written as the flag takes it."""
    settings = importlib.import_module("poisson_break.settings")
    made = settings.settings_from_init_args(["--kind", "rollout", "--entry", "my_app.agent:run",
                                             "--cases", "cases.jsonl"])
    for flag, key in settings.INIT_FLAGS.items():
        if flag in ("--entry", "--cases", "--tool", "--env"):
            continue
        table, name = key.split(".")
        value = getattr(getattr(made, table), name)
        if value is None or value == ():
            shown = "none"
        elif isinstance(value, tuple):
            shown = ", ".join(value)
        elif isinstance(value, float):
            shown = f"{value:g}"
        else:
            shown = str(value)
        assert f"left out, {shown}" in _init_help(flag), (flag, _init_help(flag))


def test_replay_s_finding_has_no_default_and_the_help_says_so() -> None:
    ran = run_command(["replay", "--help"])
    assert ran.exit == 0
    assert re.search(r"^\s+N\s+.*no default", ran.stdout, re.MULTILINE), ran.stdout
