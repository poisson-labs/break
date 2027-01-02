"""The command a user types: ``poisson-break``, and its nine verbs.

``init`` asks the questions of the settings file and writes ``break.toml``; ``doctor`` checks
the settings, loads the target and lists its tools, and runs one case once if asked; ``hunt``
runs the control, search and shrink stages and writes the candidates; ``confirm`` tests them
against a control on fresh runs and keeps what holds as findings; ``findings`` lists them or
shows one; ``replay`` runs one finding once and shows what the agent did, call by call;
``recheck`` runs the findings on the agent as it is now and prints Trace's answer for each, and
with ``--fixed`` fails a build in which a finding's fault breaks the agent again;
``rate`` measures how often the agent fails under a mix of conditions, and finishes or shows a rate
that is there; ``catalog`` lists every change Break knows. ``python -m poisson_break`` is the same
command.

**The command computes nothing.** Every number it prints is the library's: the settings module
reads and writes ``break.toml`` and works out a plan's counts, the runs module runs and stores
the arms, draws a rate's runs and works out what it came to, the search module proposes and scores,
the confirm module asks Trace and writes the findings, the fixed module holds them to being fixed.
What is here is the command line, the words
on screen, and the order of the calls.

**Everything printed goes through the look** (``poisson_break.look``): one result a verb,
pretty on a terminal and plain anywhere else, problems as one ``error:`` line on stderr with the
command to run next under it, questions on stderr, progress on stderr only where that is a
terminal, and ``--json`` as one strict document. ``--plain`` and ``--debug`` are the tool's own
options and may come before or after the verb; a verb's own options follow it. A mistake on the
command line is exit 2, a refusal before anything was spent exit 1, a stop after work started
exit 3, a check asked for that did not pass exit 4, Ctrl-C exit 130.

**Before anything is spent** a verb shows its plan and asks ``start?``; ``--yes`` answers,
``--dry-run`` shows the plan and runs nothing, and a stdin that is not a terminal without
``--yes`` prints the plan and refuses. The note that Break calls your tools for real follows
every plan, and is in ``init``'s and ``doctor``'s output. A stage that stops short says what was
kept and prints the command that goes on with the same hunt, and no command printed here asks
anyone to paste a hash: hunts and arms are named, findings numbered.

``main(argv=None, *, prog=None)`` runs the command on ``argv`` (the process's own arguments by
default) and returns its exit code. ``prog`` is the command's name as the user typed it, and
every command named in any output is rendered from it, never from a literal, so the same code
runs as ``poisson break`` without a change here. The command reaches the library through public
names only, which a test holds by reading this file. It reads no key and opens no socket.
"""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import functools
import json
import os
import random
import re
import sys
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from poisson_break import look
from poisson_break.apply import ToolRefused, wrapped_while
from poisson_break.changes import (
    CATALOG,
    ChangeError,
    Condition,
    InstrumentError,
    NeedsAdapter,
    check_registered,
)
from poisson_break.changes import name as condition_name
from poisson_break.changes import pieces as _pieces
from poisson_break.settings import (
    DEFAULT_DRAWS,
    INIT_FLAGS,
    Settings,
    SettingsError,
    ToolLine,
    dump,
    equivalent_init_command,
    install_command,
    load,
    outcomes_line,
    plan_confirm,
    plan_hunt,
    read_cases,
    settings_from_init_args,
    way_in_installed,
)

__all__ = ["main", "build_parser", "version_line"]

DEFAULT_PROG = "poisson-break"
SETTINGS_FILE = "break.toml"

EXIT_DONE = look.EXIT["done"]
EXIT_USAGE = look.EXIT["usage"]
EXIT_STOPPED = look.EXIT["stopped"]
EXIT_CHECK = look.EXIT["check"]
EXIT_INTERRUPTED = look.EXIT["interrupted"]

#: The sentence every plan is followed by, and ``init`` and ``doctor`` end with.
REAL = ("Break calls your tools for real: run it against a test environment, never against "
        "anything that matters")

#: The variable another tool may hand the agent's version over in. It goes into the record of each
#: run the command stores, and nothing else is made of it.
_AGENT_VERSION = "POISSON_AGENT_VERSION"

#: The variable that is ``true`` in every job GitHub runs.
_ON_GITHUB = "GITHUB_ACTIONS"

#: The look's own two options, which the lines `init` prints back leave out.
_LOOKS_OWN = ("--plain", "--debug")
#: The one placeholder a printed command may hold, where only the user knows the value.
_ENTRY_PLACEHOLDER = "MODULE:NAME"
_DEFAULT_KIND = "rollout"
#: How many of the outcomes counted as no failure `hunt` names on the screen; --json has them all.
_OUTCOMES_SHOWN = 3
_LOST_SHOWN = 3
_STARTER_CASES = (
    {"id": "order-status", "input": "Where is my order 4821?"},
    {"id": "refund", "input": "I want a refund for order 4821, it arrived broken."},
    {"id": "address", "input": "Change the delivery address of order 4821 to 12 Elm Street."},
)

_DESCRIPTION = (
    "Poisson Break finds where an AI agent fails. It runs the agent you already have, many "
    "times, while changing what the user asks, how the tools behave and how the conversation "
    "goes, and keeps the conditions that fail more than a control. Break calls your tools for "
    "real: run it against a test environment."
)

#: Each verb, with the one line its help opens with.
_VERBS: Mapping[str, str] = {
    "init": ("ask where the agent and its cases are and what each tool changes, and write "
             "break.toml, the settings every other command reads"),
    "doctor": ("check break.toml, load the target and list its tools; with --run, run one case "
               "once, asked first"),
    "hunt": "run the control, search and shrink stages, and write the candidates",
    "confirm": ("test the candidates against a control on fresh runs, and keep the ones that "
                "fail more as findings"),
    "findings": "list the latest hunt's findings, or show one",
    "replay": "run one finding once and show what the agent did, call by call",
    "recheck": ("run the findings on the agent as it is now, and say for each whether it fails "
                "less, with Trace's full report"),
    "rate": ("measure how often the agent fails when requests meet a mix of conditions, or finish "
             "or show the rate made last"),
    "catalog": "list every change Break knows, one line each",
}


def _schema(verb: str) -> str:
    """The name of the document ``--json`` writes for a verb's result."""
    return f"poisson_break.{verb}-result/1"


def _ours(prog: str, *words: str) -> str:
    """A command of ours for the user to run: ``prog`` as the user typed it, then each word
    quoted as a shell needs it."""
    return look.command(prog, *(look.word(word) for word in words))


def _trace_line(call: _Call, command: str) -> str:
    """Trace's command behind a finding, as its ``next:`` line prints it: with the store's path
    short, as :func:`~poisson_break.confirm.short_command` has it. Under ``--json`` the command
    is left whole, so that a program can run it from any folder."""
    from poisson_break.confirm import short_command

    return command if call.args.json else short_command(command)


def _n(count: int, noun: str) -> str:
    """A count and its noun, as every line says it: the noun singular for one."""
    return f"{look.fmt_count(count)} {noun if count == 1 else noun + 's'}"


def _hours(hours: float) -> str:
    """A cap in hours, the word singular for one."""
    return f"{hours:g} {'hour' if hours == 1 else 'hours'}"


def _plan_schema(verb: str) -> str:
    """The name of the document ``--json`` writes for a verb's plan: one name a verb, since
    each verb's plan has its own fields."""
    return f"poisson_break.{verb}-plan/1"


# ---------------------------------------------------------------------------
# the command line
# ---------------------------------------------------------------------------


class _Usage(Exception):
    """A mistake on the command line, in plain words, and the verb whose parser found it: none
    when the tool's own parser did, before any verb or over the verb itself."""

    def __init__(self, message: str, verb: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.verb = verb


class _Exit(Exception):
    """The command is to leave with a code: the help was printed, or a question was answered
    no and the result that says so is on stdout."""

    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code = code


class _Formatter(argparse.HelpFormatter):
    """argparse's own formatter, except that the examples and the exit codes are kept as
    written, one per line."""

    def _fill_text(self, text: str, width: int, indent: str) -> str:
        if text.lstrip().startswith(("examples:", "exit codes:")):
            return "\n".join(indent + line for line in text.splitlines())
        return super()._fill_text(text, width, indent)


class _Parser(argparse.ArgumentParser):
    """A command-line mistake raises ``_Usage``; leaving raises ``_Exit``; nothing here calls
    ``sys.exit``, so ``main`` always returns a code. What argparse prints goes through the look.
    A verb's parser knows its verb, so that its mistakes name that verb's help."""

    def __init__(self, *args: Any, verb: str | None = None, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.verb = verb
        # From Python 3.14 argparse colours the help it draws on a terminal, and --plain could
        # not turn that off. The help is plain text on every Python.
        self.color = False

    def parse_known_args(self, args: Any = None, namespace: Any = None) -> Any:
        """A verb's parser refuses words it does not know itself, where argparse would hand
        them up to the tool's parser and the mistake would no longer say which verb it was in."""
        parsed, extras = super().parse_known_args(args, namespace)
        if self.verb is not None and extras:
            self.error("unrecognized arguments: " + " ".join(extras))
        return parsed, extras

    def error(self, message: str) -> None:  # type: ignore[override]
        raise _Usage(_plain_words(message), self.verb)

    def exit(self, status: int = 0, message: str | None = None) -> None:  # type: ignore[override]
        if message:
            look.err(message)
        raise _Exit(status)

    def _print_message(self, message: str, file: object = None) -> None:
        if message:
            (look.err if file is sys.stderr else look.out)(message)


def _plain_words(message: str) -> str:
    """argparse's message as one plain sentence, with no Python value in it."""
    prefix = "unrecognized arguments: "
    if message.startswith(prefix):
        words = message[len(prefix):].split()
        first = words[0] if words else ""
        what = "an option" if first.startswith("-") else "a command"
        return f'"{first}" is not {what} this command knows'
    head, _, rest = message.partition(": ")
    if head.startswith("argument ") and rest.startswith("invalid choice: "):
        chosen = rest[len("invalid choice: "):].split(" (", 1)[0].strip("'\"")
        return f'"{chosen}" is not a command this command knows'
    if head.startswith("argument ") and rest.startswith("invalid int value: "):
        given = rest[len("invalid int value: "):].strip("'\"")
        return f'{head[len("argument "):]} takes a whole number, and "{given}" is not one'
    if head.startswith("argument ") and rest.startswith("ignored explicit argument"):
        return f"{head[len('argument '):]} takes no value"
    if head.startswith("argument ") and rest.startswith("expected one argument"):
        return f"{head[len('argument '):]} needs a value after it"
    if message.startswith("the following arguments are required: "):
        return f"{message[len('the following arguments are required: '):]} is needed"
    return message.replace("'", "")


def _examples(prog: str, *lines: str) -> str:
    return "examples:\n" + "\n".join(f"  {prog} {line}".rstrip() for line in lines)


_PLAIN_HELP = ("print plain text, with no colour, on a terminal too; left out, plain unless "
               "stdout and stderr are both terminals")
_DEBUG_HELP = ("print the details of an unexpected failure as well as writing them to the log; "
               "left out, they go to the log only")


def _init_left_out(flag: str) -> str:
    """What an ``init`` flag that sets one key says happens when it is left out: the question
    for ``--entry`` and ``--cases``, and otherwise the value the settings get, read from the
    settings module and written as the flag takes it."""
    if flag == "--entry":
        return "no default: left out, it is asked, and --yes needs it"
    if flag == "--cases":
        return "left out, it is asked, and --yes takes cases.jsonl"
    table, key = INIT_FLAGS[flag].split(".")
    value = getattr(getattr(_init_defaults(), table), key)
    if value is None or value == ():
        shown = "none"
    elif isinstance(value, tuple):
        shown = ", ".join(str(one) for one in value)
    elif isinstance(value, float):
        shown = f"{value:g}"
    else:
        shown = str(value)
    said = {"--outcomes": "; none means no outcome counts as a failure",
            "--own-check": "; none means no check of your own",
            "--mix": "; none means Break's own stress mix",
            "--draws": f"; a rate then makes {DEFAULT_DRAWS} runs",
            "--vary-tools": ", or none where the way in cannot reach tool calls",
            "--vary-conversation": ", or every move where a case has turns and the way in can "
                                   "reach the conversation"}.get(flag, "")
    return f"left out, {shown}{said}"


@functools.cache
def _init_defaults() -> Settings:
    """The settings ``init`` writes from the fewest flags it needs."""
    return settings_from_init_args(["--kind", _DEFAULT_KIND, "--entry", "module:name",
                                    "--cases", "cases.jsonl"])


def _common(parser: argparse.ArgumentParser) -> None:
    """What every verb takes: the look's two options, which may also come before the verb, and
    ``--json``."""
    parser.add_argument("--plain", action="store_true", default=argparse.SUPPRESS,
                        help=_PLAIN_HELP)
    parser.add_argument("--debug", action="store_true", default=argparse.SUPPRESS,
                        help=_DEBUG_HELP)
    parser.add_argument("--json", action="store_true",
                        help="print the result as one JSON document instead of text; left out, "
                             "text")


def _spending(parser: argparse.ArgumentParser, what: str) -> None:
    """What a verb that spends takes: the answer to its question, and the plan alone."""
    parser.add_argument("--yes", action="store_true",
                        help=f"answer yes to the question before {what}, so nothing is asked; "
                             "left out, it is asked")
    parser.add_argument("--dry-run", action="store_true",
                        help="show the plan and run nothing; left out, the plan is shown and "
                             "runs once agreed to")


def _hunt_option(parser: argparse.ArgumentParser, what: str, besides: str = "") -> None:
    parser.add_argument("--hunt", metavar="NAME", help=f"the hunt to {what}, by its name; the "
                        f"latest hunt when left out{besides}")


def build_parser(prog: str) -> argparse.ArgumentParser:
    """The command's parser, every usage line and command it names starting with ``prog``."""
    parser = _Parser(
        prog=prog,
        description=_DESCRIPTION + " Each command's own help says what it does and takes.",
        epilog=(_examples(prog, "init", "doctor", "hunt", "confirm", "findings 1", "--version")
                + "\n\nexit codes:\n"
                "  0  done\n"
                "  1  refused: nothing was spent or written\n"
                "  2  the command line is wrong\n"
                "  3  stopped after work started, a rate that could not be given, or an "
                "unexpected failure\n"
                "  4  a check you asked for did not pass\n"
                "  130  interrupted"),
        formatter_class=_Formatter,
        allow_abbrev=False,
    )
    parser.add_argument("--version", action="store_true",
                        help="print the versions of Break, Prove, Trace and Python on one line, "
                             "and exit; left out, the command runs")
    parser.add_argument("--plain", action="store_true", help=_PLAIN_HELP)
    parser.add_argument("--debug", action="store_true", help=_DEBUG_HELP)
    verbs = parser.add_subparsers(dest="verb", metavar="command", parser_class=_Parser,
                                  help="one of the nine commands below; each has its own --help; "
                                       "left out, this help is printed")
    made: dict[str, argparse.ArgumentParser] = {}
    for verb, what in _VERBS.items():
        made[verb] = verbs.add_parser(
            verb, verb=verb, help=what, formatter_class=_Formatter, allow_abbrev=False,
            description=(f"{prog} {verb}: {what}. The settings are read from {SETTINGS_FILE} "
                         "in the folder the command runs in, and hunts are kept under the "
                         "folder those settings name."),
            epilog=_examples(prog, *_VERB_EXAMPLES[verb]))
        _common(made[verb])

    init = made["init"]
    for flag, key in INIT_FLAGS.items():
        if flag in ("--tool", "--env"):
            init.add_argument(flag, action="append", metavar="LINE",
                              help=(f"one line of [{key}] as the settings file writes it, such "
                                    + ("as 'lookup_order = \"read\"'; repeat it for each tool; "
                                       "left out, init finds the tools and asks about each, and "
                                       "--yes takes each as read"
                                       if flag == "--tool" else
                                       "as 'inventory = [\"full\", \"empty\"]'; repeat it for "
                                       "each setting of your own; left out, none")))
        else:
            init.add_argument(flag, metavar="VALUE", help=f"sets {key}; {_init_left_out(flag)}")
    init.add_argument("--yes", action="store_true",
                      help="take every question's default without asking: each tool read, "
                           "and no starter file of cases; it needs --entry, which has no "
                           "default; left out, each question is asked")
    init.add_argument("--example", metavar="NAME",
                      help="write the example of this name into the folder, with its agent, its "
                           "cases and its settings, and ask nothing: "
                           + ", ".join(_example_names()) + "; each runs with no key; left out, "
                           "no example is written")
    init.add_argument("--force", action="store_true",
                      help=f"write over a {SETTINGS_FILE}, or an example's file, that is already "
                           "here; left out, a file already here is refused")

    doctor = made["doctor"]
    doctor.add_argument("--run", action="store_true",
                        help="also run the first case once, with no change, asked first; "
                             "nothing is stored; left out, nothing is run")
    doctor.add_argument("--yes", action="store_true",
                        help="answer yes to the question --run asks, so nothing is asked; left "
                             "out, it is asked")

    made["catalog"].add_argument("--labels", action="store_true",
                                 help="show, on the line of each change that has one, the labels "
                                      "it carries from two published lists: the OWASP Top 10 for "
                                      "LLM Applications 2026 and NIST AI 100-2 E2025; left out, "
                                      "no label is shown")

    hunt = made["hunt"]
    _spending(hunt, "the first run")
    hunt.add_argument("--name", metavar="NAME",
                      help="the new hunt's name: letters, digits, dots, dashes and underscores, "
                           "at most 64; left out, the hunt is numbered from the target's name")
    hunt.add_argument("--hunt", metavar="NAME",
                      help="go on with the hunt of this name where it stopped, instead of "
                           "starting a new one; left out, a new hunt starts")

    confirm = made["confirm"]
    _spending(confirm, "the first run")
    _hunt_option(confirm, "confirm the candidates of")
    confirm.add_argument("--repeats", type=int, metavar="N",
                         help="ask again about the candidates the latest stage called too small "
                              "to tell, each N times on fresh runs; left out, the stage runs or "
                              "is finished as it was written")

    findings = made["findings"]
    findings.add_argument("number", nargs="?", type=int, metavar="N",
                          help="the finding to show whole; left out, every finding is listed")
    _hunt_option(findings, "read")

    replay = made["replay"]
    replay.add_argument("number", type=int, metavar="N",
                        help="the number of the finding to run once; no default")
    _hunt_option(replay, "read")
    replay.add_argument("--case", metavar="ID",
                        help="the case to run it on, one of the finding's; left out, the case "
                             "that failed most under it")

    recheck = made["recheck"]
    _spending(recheck, "the first run")
    _hunt_option(recheck, "recheck the findings of",
                 ", and with --fixed the only one that has findings")
    recheck.add_argument("--old", metavar="MODULE:NAME",
                         help="the agent as it was, to run beside the agent as it is now, so the "
                              "two are compared on runs made at the same time; left out, the "
                              "findings' own reference runs are the before")
    recheck.add_argument("--check", action="store_true",
                         help="exit 4 when any finding fails more than it did; left out, the "
                              "exit code does not depend on the findings, except with --fixed, "
                              "which sets it itself")
    recheck.add_argument("--strict", action="store_true",
                         help="with --check, a finding too small to tell fails the check too; with "
                              "--fixed, so does one that fails more by too few runs to tell, and "
                              "one whose fault landed in no run; left out, only a finding that "
                              "fails more fails it, and with --fixed one that breaks the agent or "
                              "could not be checked")
    recheck.add_argument("--fixed", action="store_true",
                         help="for CI: check that the findings stay fixed; each is run on the "
                              "agent as it is now, with its fault and with none, and the exit code "
                              "is 4 where the fault breaks the agent or a finding cannot be "
                              "checked; left out, each is compared with how it failed before")
    recheck.add_argument("--except", dest="excepted", metavar="N[,N]",
                         help="with --fixed, the numbers of the findings nobody has fixed yet, as "
                              "in 2,5: they are run and shown and do not fail the check; left out, "
                              "every finding is held")
    recheck.add_argument("--repeats", type=int, metavar="N",
                         help="with --fixed, how often each case is run with a fault and with "
                              "none; left out, as often as confirm ran it, and at least 4 times")

    rate = made["rate"]
    rate.add_argument("--hunt", metavar="NAME",
                      help="the rate to finish or to show, by its name; left out, the rate made "
                           "last, and a new one where there is none")
    rate.add_argument("--again", action="store_true",
                      help="make a new rate under the settings as they are now, once the one made "
                           "last has ended; left out, the one made last is finished or shown")
    _spending(rate, "the first run")
    return parser


_VERB_EXAMPLES: Mapping[str, tuple[str, ...]] = {
    "init": ("init", "init --example desk",
             "init --kind rollout --entry my_app.agents:refund_agent", "init --yes"),
    "doctor": ("doctor", "doctor --run"),
    "hunt": ("hunt", "hunt --name nightly", "hunt --dry-run", "hunt --hunt refund-agent-1"),
    "confirm": ("confirm", "confirm --repeats 10", "confirm --hunt refund-agent-1 --yes"),
    "findings": ("findings", "findings 2", "findings --hunt refund-agent-1"),
    "replay": ("replay 2", "replay 2 --case refund-7"),
    "recheck": ("recheck", "recheck --yes --fixed", "recheck --yes --fixed --except 2,5",
                "recheck --old my_app.agents:refund_agent_v1"),
    "rate": ("rate", "rate --dry-run", "rate --again", "rate --hunt refund-agent-rate-1"),
    "catalog": ("catalog", "catalog --labels", "catalog --json"),
}


def version_line() -> str:
    """``poisson-break X (poisson-prove Y, poisson-trace Z, Python P)``: what is installed."""
    import importlib.metadata
    import platform

    from poisson_break import __version__

    def installed(distribution: str) -> str:
        try:
            return importlib.metadata.version(distribution)
        except importlib.metadata.PackageNotFoundError:
            return "not installed"

    return (f"poisson-break {__version__} (poisson-prove {installed('poisson-prove')}, "
            f"poisson-trace {installed('poisson-trace')}, Python {platform.python_version()})")


def main(argv: Sequence[str] | None = None, *, prog: str | None = None) -> int:
    """Run the command on ``argv`` and return its exit code; ``prog`` is the command's name as
    the user typed it."""
    prog = prog or DEFAULT_PROG
    words = list(sys.argv[1:] if argv is None else argv)
    # read here and nowhere else, before any code of the user's is imported or run
    agent_version = os.environ.get(_AGENT_VERSION)
    _folder_first()
    return look.run(prog, words, lambda: _command(prog, words, agent_version))


def _folder_first() -> None:
    """Put the folder the command runs in first on the import path, before any verb loads an
    agent, a stand-in, a check or a strategy by its import path. ``python -m poisson_break``
    starts with it there; the installed script starts with its own folder there instead, and
    would not find a module that sits beside ``break.toml``."""
    here = os.getcwd()
    if sys.path[:1] not in ([""], [here]):
        sys.path.insert(0, "")


@dataclass(frozen=True)
class _Call:
    """One run of the command: its name, the words after it, what the parser read, and what the
    environment held as the agent's version when it began."""

    prog: str
    words: tuple[str, ...]
    args: Any
    agent_version: str | None

    @property
    def own_words(self) -> tuple[str, ...]:
        """The user's own words, less the look's two options, which a line printed back for the
        user to run leaves out so that the plain and the pretty run print the same line."""
        return tuple(word for word in self.words if word not in _LOOKS_OWN)


def _command(prog: str, words: Sequence[str], agent_version: str | None) -> int:
    """What the command does, under the look: a mistake on the command line is the look's
    ``Usage``, and anything unexpected is the look's one line."""
    parser = build_parser(prog)
    try:
        args = parser.parse_args(list(words))
    except _Usage as wrong:
        help_of = (wrong.verb,) if wrong.verb is not None else ()
        raise look.Usage(wrong.message, nexts=(_ours(prog, *help_of, "--help"),)) from None
    except _Exit as left:
        return left.code
    if args.version:
        look.out(version_line() + "\n")
        return EXIT_DONE
    if args.verb is None:
        look.out(parser.format_help())
        return EXIT_DONE
    from poisson_break.hunt import HuntError

    try:
        return _RUN[args.verb](_Call(prog, tuple(words), args, agent_version))
    except _Exit as left:
        return left.code
    except HuntError as wrong:
        # a hunt that could not be read where a verb did not expect it: still one plain line
        raise look.Refused(_one_line(wrong),
                           nexts=_or_new_hunt(prog, wrong, _ours(prog, "doctor"))) from None


# ---------------------------------------------------------------------------
# what the verbs share
# ---------------------------------------------------------------------------


def _refusals() -> tuple[type[Exception], ...]:
    """What the library refuses with, before any run or after: each is one plain line."""
    from poisson_break.confirm import ConfirmError
    from poisson_break.hunt import HuntError, MixError
    from poisson_break.search import SearchError

    return (SettingsError, HuntError, MixError, ChangeError, ToolRefused, SearchError,
            ConfirmError, InstrumentError)


def _one_line(wrong: BaseException) -> str:
    text = " ".join(str(wrong).split())
    return text or type(wrong).__name__


def _or_new_hunt(prog: str, wrong: BaseException, line: str) -> tuple[str, ...]:
    """The step after a refusal: ``line``, or a new hunt where the hunt is not as it was made,
    since ``doctor`` finds nothing wrong there and the same command is refused again. None where
    the hunt's own file is what is wrong, or a folder that cannot be written: no command reads
    past it or mends it."""
    from poisson_break.hunt import NotAsMade

    if re.match(r'".*(/hunt\.json" |" cannot be written)', str(wrong)):
        return ()
    return (_ours(prog, "hunt") if isinstance(wrong, NotAsMade) else line,)


def _after_refusal(wrong: BaseException, resume: str) -> tuple[str, ...]:
    """What to run after ``confirm`` or ``recheck`` was refused: the same command again, once
    what it named is mended."""
    return (resume,)


def _settings(call: _Call) -> Settings:
    """The settings of the folder the command runs in, or a refusal naming ``doctor``; with
    no settings file, naming ``init``."""
    path = Path(SETTINGS_FILE)
    try:
        return load(path)
    except SettingsError as wrong:
        verb = "doctor" if path.exists() else "init"
        raise look.Refused(_one_line(wrong), nexts=(_ours(call.prog, verb),)) from None


def _cases(call: _Call, settings: Settings) -> tuple[dict[str, Any], ...]:
    try:
        return read_cases(Path(settings.target.cases))
    except SettingsError as wrong:
        raise look.Refused(_one_line(wrong), nexts=(_ours(call.prog, "doctor"),)) from None


def _target(call: _Call, settings: Settings) -> Any:
    from poisson_break.hunt import load_target

    try:
        return load_target(settings)
    except _refusals() as wrong:
        raise look.Refused(_one_line(wrong), nexts=(_ours(call.prog, "doctor"),)) from None


def _which(call: _Call, settings: Settings) -> str:
    """The hunt a reading or confirming verb works on: the one named with ``--hunt``, else the
    latest; with no hunt yet, a refusal naming ``hunt``."""
    from poisson_break.hunt import latest_hunt, made_hunts, passed_over

    if call.args.hunt is not None:
        return str(call.args.hunt)
    latest = latest_hunt(settings)
    if latest is None:
        _refuse_findings_alone(settings)
        made_hunts(settings)  # refuses one that is there and cannot be read
        raise look.Refused("there is no hunt yet", nexts=(_ours(call.prog, "hunt"),))
    wrong = passed_over(settings, latest)
    if wrong is not None:
        look.note(f"{wrong}, so this is {latest}, the latest hunt that can be read")
    return latest


def _refuse_findings_alone(settings: Settings, name: str | None = None) -> None:
    """Finding files with no ``hunt.json`` beside them, in the hunt named or in any there is: what
    a repository holds where only the finding files were committed. The refusal says so and names
    no command, since a new hunt is not what is missing."""
    root = Path(settings.output.folder)
    with contextlib.suppress(OSError):  # a folder that cannot be listed: what opens it says so
        folders = [root / name] if name is not None else sorted(root.iterdir())
        alone = [folder.as_posix() for folder in folders
                 if not (folder / "hunt.json").exists() and _finding_numbers(folder)]
        if alone:
            raise look.Refused(f"{_and(alone)} {'holds' if len(alone) == 1 else 'hold'} finding "
                               "files and no hunt.json, which a hunt is opened by: put it back "
                               "beside findings/, from where the hunt was made")


def _refuse_a_rate(call: _Call, settings: Settings, name: str) -> None:
    """A rate named to a command on hunts is said to be one before anything else is asked of the
    settings, the cases or the agent: none of it is what the rate needs."""
    from poisson_break.hunt import HoldsARate, refuse_a_rate

    try:
        refuse_a_rate(settings, name)
    except HoldsARate as wrong:
        raise look.Refused(_one_line(wrong), nexts=(
            _ours(call.prog, "rate", "--hunt", wrong.name),)) from None


def _open(call: _Call, settings: Settings, *, name: str | None, existing: bool,
          target: Any = None) -> Any:
    """A hunt opened, or made: every refusal the runs module has before any run, as one line
    naming ``doctor``, or ``hunt`` for a hunt that is not there."""
    from poisson_break.hunt import HoldsARate, HuntError, open_hunt

    if existing and name is not None:
        _refuse_a_rate(call, settings, name)
        _refuse_findings_alone(settings, name)
    cases = _cases(call, settings)
    made = _target(call, settings) if target is None else target
    try:
        return open_hunt(settings, target=made, cases=cases, name=name, existing=existing,
                         agent_version=call.agent_version)
    except HoldsARate as wrong:
        raise look.Refused(_one_line(wrong), nexts=(
            _ours(call.prog, "rate", "--hunt", wrong.name),)) from None
    except HuntError as wrong:
        verb = "hunt" if existing and "no hunt named" in str(wrong) else "doctor"
        raise look.Refused(_one_line(wrong), nexts=_or_new_hunt(
            call.prog, wrong, _ours(call.prog, verb))) from None
    except NeedsAdapter as wrong:
        raise look.Refused(_one_line(wrong),
                           nexts=_cannot_nexts(call, settings, cases, wrong)) from None
    except _refusals() as wrong:
        raise look.Refused(_one_line(wrong), nexts=(_ours(call.prog, "doctor"),)) from None


def _has_turns(cases: Iterable[Mapping[str, Any]]) -> bool:
    return any("turns" in case for case in cases)


def _init_line(call: _Call, settings: Settings, cases: Iterable[Mapping[str, Any]]) -> str:
    """The one ``init`` command that writes these settings as they are: the settings module's own
    equivalent command, stating the conversation when a case has turns and the settings leave it
    empty (so that ``--yes``, whose conversation default is yes, changes nothing), then ``--yes
    --force`` so it runs as printed where ``break.toml`` already is and no terminal is there to
    ask on."""
    words = [equivalent_init_command(settings, prog=call.prog)]
    if _has_turns(cases) and not settings.vary.conversation:
        words += ["--vary-conversation", look.word("[]")]
    words += ["--yes", "--force"]
    return " ".join(words)


def _cannot_nexts(call: _Call, settings: Settings, cases: Iterable[Mapping[str, Any]],
                  wrong: NeedsAdapter) -> tuple[str, ...]:
    """What to run when the way in cannot make what a line of ``[vary]`` asks for: the ``init``
    command that writes the settings back as they are with that line emptied; ``doctor`` for a
    change that came from no line of the settings."""
    key = wrong.key or ""
    table, _, line = key.partition(".")
    if table != "vary" or not hasattr(settings.vary, line):
        return (_ours(call.prog, "doctor"),)
    emptied: dict[str, Any] = {line: ()}
    mended = dataclasses.replace(settings, vary=dataclasses.replace(settings.vary, **emptied))
    return (_init_line(call, mended, cases),)


def _classing_line(call: _Call, settings: Settings, cases: Iterable[Mapping[str, Any]],
                   tools: Sequence[str]) -> str:
    """The ``init`` command that classes each of ``tools`` off, every other choice kept: off,
    since that is the one class under which Break does nothing new to a tool it knows nothing
    about, so the hunt can start; the user reclasses it read or write to have Break vary it."""
    off = [ToolLine(name=tool, tool_class="off", repeatable=False, stand_in=None)
           for tool in tools]
    return _init_line(call, dataclasses.replace(settings, tools=(*settings.tools, *off)), cases)


def _unclassed(stop: Any) -> list[str]:
    """The tools a stop names as classed by nobody: every tool the control saw that the way in
    did not list, or the one tool a run called that the settings do not class."""
    tools = list(getattr(stop, "tools", ()) or ())
    cause = getattr(stop, "cause", None)
    if not tools and isinstance(cause, ToolRefused) and cause.tool and cause.change is None:
        tools = [cause.tool]
    return tools


def _stopped(call: _Call, settings: Settings, hunt: Any, stop: Any, verb: str,
             resume: str) -> look.Stopped:
    """A stage that stopped short, as a result: the runs module's own line, then, for a tool
    nobody classed, the ``init`` command that classes it off, then the command that goes on
    with the same hunt, or with a new one where the same would stop there again; exit 3."""
    nexts: list[str] = []
    tools = _unclassed(stop)
    if tools:
        nexts.append(_classing_line(call, settings, hunt.cases, tools))
    nexts.append(_ours(call.prog, "hunt") if getattr(stop, "final", False)
                 else _raised(call, stop, resume))
    data: dict[str, Any] = {"hunt": hunt.name, "reason": str(getattr(stop, "reason", "")),
                            "arm": str(getattr(stop, "arm", "")),
                            "kept": int(getattr(stop, "kept", 0)), "unclassed": tools}
    detail: tuple[look.Row | look.Line, ...] = ()
    if verb == "hunt":
        detail, held = _hunt_so_far(hunt)
        data.update(held)
    return look.Stopped(look.Result("stopped", _one_line(stop), detail=detail,
                                    nexts=tuple(nexts), schema=_schema(verb), data=data),
                        code=EXIT_STOPPED)


def _raised(call: _Call, stop: Any, resume: str) -> str:
    """The command that goes on once the limit a stop names is raised, with ``--yes`` where it was
    given: nothing else of it changes."""
    limit = getattr(stop, "reason", "") in ("hours", "dollars")
    return f"{resume} --yes" if limit and call.args.yes else resume


def _interrupted(call: _Call, hunt: Any, verb: str, resume: str, *, kept: int,
                 arm: str | None) -> look.Stopped:
    """Ctrl-C after work started: the runs kept, and how to go on; exit 130. The document
    carries a stop's keys: the reason ``interrupted``, the Prove run whose run was interrupted
    (``None`` between two), and ``kept``, the runs the stage's own arms hold."""
    data: dict[str, Any] = {"hunt": hunt.name, "reason": "interrupted",
                            "arm": None if arm is None else f"{hunt.name}-{arm}", "kept": kept,
                            "unclassed": []}
    detail: tuple[look.Row | look.Line, ...] = ()
    if verb == "hunt":
        detail, held = _hunt_so_far(hunt)
        data.update(held)
    return look.Stopped(look.Result("stopped", f"interrupted: kept {_n(kept, 'run')}",
                                    detail=detail, nexts=(resume,), schema=_schema(verb),
                                    data=data),
                        code=EXIT_INTERRUPTED)


def _hunt_wrote(hunt: Any) -> tuple[tuple[look.Row, ...], list[str]]:
    """What a hunt has written, as confirm names its findings: the hunt's files that are there,
    in the order the hunt makes them, the first from the folder the command runs in and each
    after it from the hunt's folder, then its store, which holds every run. The detail row, and
    each path in full for the document."""
    folder = (Path(hunt.settings.output.folder) / hunt.name).as_posix()
    files = [one for one in ("hunt.json", "proposals.jsonl", "candidates.json")
             if (Path(hunt.folder) / one).is_file()]
    store = Path(hunt.store).is_dir()
    paths = [f"{folder}/{one}" for one in files] + ([f"{folder}/store"] if store else [])
    if not files:
        return ((look.Row("wrote", f"every run in {folder}/store/"),) if store else (), paths)
    text = ", ".join([f"{folder}/{files[0]}", *files[1:]])
    if store:
        text += " and every run in store/"
    return (look.Row("wrote", text),), paths


def _hunt_so_far(hunt: Any) -> tuple[tuple[look.Row | look.Line, ...], dict[str, Any]]:
    """What a hunt that stopped partway says of the runs it holds: those not counted, the outcomes
    counted as no failure that may be one, and what it wrote. A store that cannot be read hides no
    stop."""
    wrote_row, wrote = _hunt_wrote(hunt)
    try:
        named, runs = hunt.outcomes_counted_ok(), hunt.budget().runs_spent
        lost = hunt.runs_not_counted()
    except _refusals():
        named, runs, lost = (), 0, ()
    said = (_counted_ok(hunt.settings, named, runs, then="start a new hunt"),) if named else ()
    return ((*_lost_rows(lost), *said, *wrote_row),
            {"wrote": wrote, **_lost_data(lost), **_counted_ok_data(named)})


def _arm_running(order: Sequence[tuple[str, int]], held: Mapping[str, int]) -> str | None:
    """Of arms run one after another, in ``order`` with the runs each is made for, the one whose
    run was under way: the first the store holds with runs missing. ``None`` between two arms,
    when the next has not begun."""
    for word, cells in order:
        if word in held and held[word] < cells:
            return word
        if word not in held:
            return None
    return None


def _confirm_kept(hunt: Any, number: int) -> tuple[int, str | None]:
    """What a confirm stage stopped by Ctrl-C keeps: the rows its own arms hold (its arms, and
    the reference arms of the findings it confirmed), and the arm whose run was under way, in
    the order the confirm module runs them, the reference arms of every finding written last.
    Read through the confirm module and the runs module, after the stop."""
    from poisson_break.confirm import read_findings, read_stages

    try:
        stage = next((one for one in read_stages(hunt) if one.number == number), None)
        findings = read_findings(hunt)
    except _refusals():
        return 0, None
    if stage is None:  # stopped before the stage was written: none of its runs were made
        return 0, None
    held = hunt.stored()
    cells = len(stage.cases) * stage.repeats
    own = [word for word, _ in stage.arms]
    order = [(word, cells) for word in own]
    for finding in findings:
        reference = finding.reference[len(hunt.name) + 1:]
        order.append((reference, len(finding.cases) * finding.repeats))
        if finding.stage == number:
            own.append(reference)
    return sum(held.get(word, 0) for word in own), _arm_running(order, held)


def _recheck_kept(hunt: Any, findings: Sequence[Any], number: int,
                  with_old: bool) -> tuple[int, str | None]:
    """What a recheck stopped by Ctrl-C keeps: the rows its arms hold, both sides beside the old
    agent, and the arm whose run was under way, in the order the confirm module runs them.
    ``number`` is the recheck the plan began or took up; one numbered past it is the one the
    confirm module began instead. Read through the runs module, after the stop."""
    held = hunt.stored()
    number = max([number, *_recheck_numbers(held)])
    prefix = f"recheck-{number}-"
    order = []
    for finding in findings:
        cells = len(finding.cases) * finding.repeats
        if with_old:
            order.append((f"{prefix}{finding.number}-old", cells))
        order.append((f"{prefix}{finding.number}", cells))
    kept = sum(rows for word, rows in held.items() if word.startswith(prefix))
    return kept, _arm_running(order, held)


def _start(call: _Call, plan: look.Plan) -> bool:
    """Show the plan, say that the tools are called for real, and ask ``start?``: whether to go
    on. ``--dry-run`` shows the plan and does not. Under ``--json`` the plan is written only when
    it is the result: on a dry run, and when the question cannot be asked, where the document is
    the plan and the refusal is one line on stderr. A no is the result ``stopped  nothing was
    run``, exit 0."""
    args = call.args
    shown = not args.json or args.dry_run
    if shown:
        look.show(plan)
    look.note(REAL)
    if args.dry_run:
        return False
    try:
        go = look.ask("start?", False)
    except look.Refused:
        if not shown:
            look.show(plan)
        raise
    if not go:
        look.show(look.Result("stopped", "nothing was run", schema=plan.schema))
        raise _Exit(EXIT_DONE)
    return True


def _cap(settings: Settings, *, runs: bool = True) -> str:
    """The limits a command is held to, for its plan's ``cap`` row. A hunt stops at its runs,
    its dollars and its hours. Nothing holds ``confirm`` or ``recheck`` to the hunt's runs, so
    they ask for the row with ``runs`` false and it names the dollars and the hours only."""
    limits = settings.limits
    held = [] if limits.dollars is None else [look.fmt_dollars(limits.dollars)]
    if runs:
        held.append(_n(settings.search.runs, "run"))
    held.append(_hours(limits.hours))
    return ", ".join(held)


def _priced(settings: Settings) -> bool:
    return settings.limits.input_per_million is not None and settings.limits.dollars is not None


def _spent_text(settings: Settings, spent: Any) -> str:
    """What a hunt's runs cost, after its count of runs: nothing without prices. A total that
    holds runs with no token count says how many, since each is in it at an estimate, and one
    nobody could price is unknown."""
    if not _priced(settings):
        return ""
    silent = f"{_n(spent.no_token_count, 'run')} gave no token count"
    if spent.dollars_spent is None:
        return f" (cost unknown: {silent})"
    total = look.fmt_dollars(spent.dollars_spent)
    return f" (at least {total}: {silent})" if spent.no_token_count else f" ({total})"


def _spent_rows(settings: Settings, hunt: Any) -> list[look.Row]:
    """What every run the hunt has stored cost, for a stage's result: no row without prices."""
    if not _priced(settings):
        return []
    made = sum(hunt.stored().values())
    return [look.Row("spent", f"{_n(made, 'run')}{_spent_text(settings, hunt.budget())}, "
                              "the whole hunt's")]


def _money_data(settings: Settings, spent: Any) -> dict[str, Any]:
    """What the stored runs cost, as a result's document says it where prices are set: ``dollars``,
    null where nobody could price them, and ``no_token_count`` when it is not 0. Nothing without
    prices."""
    if not _priced(settings):
        return {}
    data: dict[str, Any] = {"dollars": spent.dollars_spent}
    if spent.no_token_count:
        data["no_token_count"] = spent.no_token_count
    return data


def _tools_text(settings: Settings) -> str:
    said = []
    for tool in settings.tools:
        how = tool.tool_class
        if tool.stand_in:
            how += ", stand-in"
        elif tool.repeatable:
            how += ", repeatable"
        said.append(f"{tool.name} ({how})")
    return ", ".join(said) or "none"


def _rate(value: float | None) -> str:
    return "no rate" if value is None else look.fmt_rate(value)


def _days(days: float) -> str:
    """A gap in days: to one decimal below ten days, whole from ten."""
    return f"{days:.1f}" if days < 10 else f"{round(days)}"


def _control_complete(hunt: Any) -> bool:
    """Whether the hunt's control arm holds every run it was made for, as the runs module reads
    its store, so that asking it for the control runs nothing."""
    cells = int(len(hunt.cases)) * int(hunt.settings.search.control_repeats)
    return bool(hunt.stored().get("control", 0) >= cells)


def _control_is_as_made(hunt: Any) -> bool:
    """Whether the hunt's control is the one its settings ask for now."""
    from poisson_break.hunt import NotAsMade, check_control

    try:
        check_control(hunt)
    except NotAsMade:
        return False
    return True


def _progress(label: str, total: int) -> tuple[look.Progress, Callable[[int, int], None]]:
    """Progress on stderr for a stage, and the callback that moves it to what the library has
    done so far."""
    bar = look.Progress(label, total)

    def tell(done: int, _total: int) -> None:
        if done > bar.done:
            bar.advance(done - bar.done)

    return bar, tell


# ---------------------------------------------------------------------------
# hunt
# ---------------------------------------------------------------------------


def _hunt(call: _Call) -> int:
    from poisson_break.hunt import (
        HuntStopped,
        begin_command,
        check_changes,
        check_control,
        check_counted,
        check_tool_names,
        command,
        control,
        mix_in_force,
    )
    from poisson_break.search import load_strategy

    args = call.args
    if args.name is not None and args.hunt is not None:
        raise look.Usage("give --name for a new hunt, or --hunt to go on with one, not both",
                         nexts=(_ours(call.prog, "hunt", "--help"),))
    resumed = args.hunt is not None
    settings = _settings(call)
    if resumed:
        _refuse_a_rate(call, settings, args.hunt)
    cases = _cases(call, settings)
    strategy: Any = None
    try:
        if not resumed:
            strategy = load_strategy(settings.search.strategy)
            plan = plan_hunt(settings, cases=len(cases))
    except _refusals() as wrong:
        raise look.Refused(_one_line(wrong), nexts=(_ours(call.prog, "doctor"),)) from None
    target = _target(call, settings)
    try:
        # the target's module is imported now, and with it any fault of the user's own
        check_registered(settings.vary.tools)
        check_tool_names(settings)
        if not resumed and args.dry_run:
            # a new hunt is refused so when it is opened, and a dry run opens none
            check_changes(settings, target.capabilities())
        if not resumed and settings.rate.mix is not None:
            # a new hunt keeps the mix the settings name, so a dry run says it cannot be read too
            mix_in_force(settings, target)
    except _refusals() as wrong:
        raise look.Refused(_one_line(wrong), nexts=(_ours(call.prog, "doctor"),)) from None
    hunt: Any = None
    if resumed:
        # opened even for a dry run, so its plan is the hunt's own and what is left of it:
        # opening one that is there writes nothing, and a name that is not a hunt is refused
        hunt = _open(call, settings, name=args.hunt, existing=True, target=target)
        plan = hunt.plan
    word = settings.target.entry.rsplit(":", 1)[-1].split(".")[-1]
    rows: list[look.Row | look.Line | look.Table] = [
        look.Row("target", f"{settings.target.entry} ({settings.target.kind})"),
        look.Row("tools", _tools_text(settings)),
        look.Row("may change", _may_change(settings)),
        look.Row("strategy", settings.search.strategy),
        look.Row("stages", f"control {_n(plan.control_runs, 'run')}, search and "
                           f"shrink up to {look.fmt_count(plan.search_runs)}"),
        look.Row("cap", _cap(settings)),
    ]
    sentence = f"a hunt of {word} on {_n(len(cases), 'case')}, at most {_n(plan.runs, 'run')}"
    estimate, source = _hunt_estimate(settings, plan.runs)
    data: dict[str, Any] = {"dollars": None, "target": settings.target.entry,
                            "kind": settings.target.kind, "cases": len(cases), "runs": plan.runs,
                            "control_runs": plan.control_runs, "search_runs": plan.search_runs}
    if args.dry_run and not resumed:
        # a new hunt's dry run opens none, since opening one makes its folder
        _start(call, look.Plan(sentence, estimate=estimate, source=source, detail=tuple(rows),
                               schema=_plan_schema("hunt"), data=data))
        return EXIT_DONE

    fresh: list[Path] = []  # the folders over a new hunt that are not there yet, innermost first
    if not resumed:
        root = Path.cwd() / settings.output.folder
        fresh = [one for one in (root, *root.parents) if not one.exists()]
        hunt = _open(call, settings, name=args.name, existing=False, target=target)
    kept: tuple[Condition, ...] | None = None  # a hunt's candidates, once it has ended with some
    if resumed:
        try:
            check_control(hunt)
            kept = _candidates_kept(hunt)
            if kept is None:
                _check_log(hunt, settings)
            # a hunt that has its candidates searches no more, whatever its strategy is now
            strategy = None if kept is not None else load_strategy(settings.search.strategy)
            left = max(plan.runs - hunt.budget().runs_spent, 0) if kept is None else 0
            rows.append(look.Row("left", f"{_n(left, 'run')} of {look.fmt_count(plan.runs)}"
                                 + ("" if kept is None else
                                    ": it has its candidates, and a new hunt searches further")))
            data["runs"] = left
            measured = (_control_summary(call, settings, hunt, "hunt")
                        if _control_complete(hunt) else None)
            if _priced(settings):
                # its control has run, so what is left is priced at what one control run cost, as
                # confirm prices a stage
                if measured is not None:
                    estimate, source = _spend_estimate(settings, measured, left)
                    data["dollars"] = _spend_dollars(settings, measured, left)
            elif measured is not None and measured.seconds_per_run is not None:
                # no prices: the runs left, timed at what one control run took
                estimate, source = _spend_estimate(settings, measured, left)
            else:
                estimate, source = _hunt_estimate(settings, left)
        except _refusals() as wrong:
            # what the hunt holds could not be read, or its control is not the one the settings
            # ask for now: nothing has run, so it is a refusal
            raise look.Refused(_one_line(wrong), nexts=_or_new_hunt(
                call.prog, wrong, _ours(call.prog, "doctor"))) from None
    data = {"dollars": data.pop("dollars"), "hunt": hunt.name, **data}
    try:
        if not _start(call, look.Plan(sentence, estimate=estimate, source=source,
                                      detail=tuple(rows), schema=_plan_schema("hunt"),
                                      data=data)):
            return EXIT_DONE
    except (look.Refused, _Exit, KeyboardInterrupt):
        if not resumed:
            _discard_unused(hunt, fresh)
        raise
    resume = _ours(call.prog, "hunt", "--hunt", hunt.name)
    # after a refusal: the hunt just made is there to go on with, and the command that was
    # refused would meet the same thing again
    after = (_ours(call.prog, "doctor") if resumed else resume,)

    search_rows: list[Any] = []
    shrink_rows: list[Any] = []
    arm = "control"  # the stage under way, and the arm its runs are stored in
    try:
        with command(hunt, "hunt"):
            bar, tell = _progress("control", plan.control_runs)
            with bar:
                summary = control(hunt, on_progress=tell)
            check_counted(hunt, "control")
            if summary.high_base_rate and summary.rate is not None:
                look.note(f"the agent fails {look.fmt_rate(summary.rate)} of its control runs: a "
                          "search can at best find failures about twice as fast as chance here, "
                          "and those failures are the first thing to fix")
            arm = "search"
            # A hunt that has begun to shrink has ended its search, whatever the settings say now:
            # the runs it is given since are for the shrinking.
            over = kept is not None or "shrink" in hunt.stored()
            seen = _search(hunt, settings, None if over else strategy, summary, plan, search_rows,
                           ended=kept is not None)
            arm = "shrink"
            found, left_out = _candidates(hunt, settings, seen, summary, shrink_rows, kept=kept)
            if found and kept is None:
                from poisson_break.confirm import write_candidates

                begin_command(hunt)  # a hunt cut after its last run has these still to write
                write_candidates(hunt, found)
    except HuntStopped as stop:
        raise _stopped(call, settings, hunt, stop, "hunt", resume) from None
    except KeyboardInterrupt:
        raise _interrupted(call, hunt, "hunt", resume, kept=hunt.budget().runs_spent,
                           arm=arm if arm in hunt.stored() else None) from None
    except _refusals() as wrong:
        raise look.Refused(_one_line(wrong), nexts=after) from None

    look.show(_hunt_result(call, settings, hunt, summary, seen, found, left_out, search_rows,
                           shrink_rows))
    return EXIT_DONE


def _may_change(settings: Settings) -> str:
    vary = settings.vary
    parts = [f"tool behaviour ({_n(len(vary.tools), 'fault')})",
             f"inputs ({_n(len(vary.inputs), 'operator')})"]
    if vary.conversation:
        parts.append(f"the conversation ({_n(len(vary.conversation), 'move')})")
    if vary.model:
        parts.append(f"model calls ({_n(len(vary.model), 'fault')})")
    if vary.env:
        parts.append(f"settings of your own ({look.fmt_count(len(vary.env))})")
    return ", ".join(parts)


def _hunt_estimate(settings: Settings, runs: int) -> tuple[str, str]:
    if _priced(settings):
        return (f"not known until the control stage has run; the cap is "
                f"{look.fmt_dollars(settings.limits.dollars or 0.0)}",
                "the control stage's measured cost a run, once it has run")
    return (f"at most {_n(runs, 'run')} and {_hours(settings.limits.hours)}, "
            "with no prices to put in dollars", "the settings' limits")


def _has_confirm_stage(hunt: Any) -> bool:
    """Whether a confirm stage of the hunt is on disk."""
    from poisson_break.confirm import read_stages

    return bool(read_stages(hunt))


def _check_log(hunt: Any, settings: Settings) -> None:
    """Refuse a hunt that has not ended and whose log of proposals cannot be read, before its plan.
    No command is named, since none mends the file."""
    from poisson_break.search import SearchError, read_log

    try:
        read_log(hunt.proposals, env={one.name: one.values for one in settings.vary.env},
                 cut_short="shrink" not in hunt.stored())
    except SearchError as wrong:
        raise look.Refused(_one_line(wrong)) from None


def _candidates_kept(hunt: Any) -> tuple[Condition, ...] | None:
    """The candidates of a hunt that ended with some, best first, as its ``candidates.json`` holds
    them; ``None`` for a hunt that has written none, or none that can be read. With a confirm
    stage on disk, which was designed on them, a file that cannot be read is refused: it cannot
    be written again."""
    from poisson_break.confirm import ConfirmError, read_candidates

    try:
        return tuple(read_candidates(hunt))
    except ConfirmError:
        if _has_confirm_stage(hunt):
            raise
        return None


def _discard_unused(hunt: Any, fresh: Iterable[Path]) -> None:
    """Take away a hunt that was made for this run and never used, with the ``fresh`` folders
    made for it: nothing was run, so nothing is lost, and the next hunt takes its number."""
    import shutil

    if hunt.budget().runs_spent == 0 and not hunt.store.exists():
        shutil.rmtree(hunt.folder, ignore_errors=True)
        with contextlib.suppress(OSError):  # one that holds something by now stays
            for folder in fresh:
                folder.rmdir()


def _search(hunt: Any, settings: Settings, strategy: Any, summary: Any, plan: Any,
            search_rows: list[Any], *, ended: bool) -> Any:
    """The search stage, run through the search module on the hunt's budget, with every row
    the runs module made or found stored kept for the result's lines. The hunt as the stage
    left it, as a strategy is shown it. With no ``strategy`` the search is over, and it is read
    back from the hunt's store in the order the log lists it: no run is made and nothing is
    written. A log that cannot be read is refused, but for a hunt that has ``ended``, whose
    candidates do not hang on the order.

    It starts from where the search stage started, whatever the hunt has stored since: the
    control's runs, no proposal, and the runs the control left. A hunt taken up again so makes
    the same calls, in the same order, on the same generator: the search module reads its log
    back, and each row the hunt holds is handed back rather than made again. The settings may
    have changed since the log was written, so a run it lists and the store lacks is made only
    where they still allow its condition, and where the runs they give the search pay for it."""
    from poisson_break.hunt import begin_command, check_counted, run_search
    from poisson_break.search import (
        SearchError,
        Seen,
        SeenRun,
        allowed,
        read_log,
        search_stage,
    )

    vary = {"tools": settings.vary.tools, "inputs": settings.vary.inputs,
            "max_call": settings.vary.max_call,
            "env": {one.name: one.values for one in settings.vary.env}}
    catalogue = allowed(vary=vary, tools=hunt.tools,
                        capabilities=hunt.target.capabilities())
    budget = max(0, settings.search.runs - len(summary.rows))

    def shown(rows: Iterable[Any]) -> tuple[Any, ...]:
        return tuple(SeenRun(condition=row.condition, case=row.case, seed=row.seed,
                             outcome=row.outcome) for row in rows)

    seen = Seen(control=summary.calls, runs=shown(summary.rows), proposals=(), budget=budget,
                catalogue=catalogue, set_aside=summary.set_aside,
                cases_per_condition=settings.search.cases_per_condition)
    held = {(condition_name(row.condition), row.case): row for row in hunt.rows("search")}

    def lacking(entries: Iterable[Any]) -> list[Any]:
        """The entries with a run to make, each with the cases it lacks."""
        to_make = []
        left = budget - hunt.reserve - len(held)
        for entry in entries:
            cases = tuple(case for case in entry.cases
                          if (condition_name(entry.condition), case) not in held)
            if not cases or catalogue.refuses(entry.condition) is not None:
                continue
            left -= len(cases)
            if left < 0:
                break
            to_make.append(dataclasses.replace(entry, cases=cases))
        return to_make

    if strategy is None:
        try:
            logged = read_log(hunt.proposals, env=catalogue.env)
        except SearchError:
            if not ended:
                raise
            logged = ()
        made = [(condition_name(entry.condition), case) for entry in logged
                if entry.condition is not None for case in entry.cases]
        if held.keys() <= set(made) and not lacking(logged):
            run_search(hunt, [])  # it is whole, so this command can say how many rows it holds
        search_rows.extend(held[key] for key in dict.fromkeys((*made, *held)) if key in held)
        return dataclasses.replace(seen, runs=(*seen.runs, *shown(search_rows)))
    bar, tell = _progress("search", plan.search_runs)

    def run(entries: Sequence[Any]) -> tuple[Any, ...]:
        for row in run_search(hunt, lacking(entries)):
            held[condition_name(row.condition), row.case] = row
        rows = [held[key] for entry in entries for case in entry.cases
                if (key := (condition_name(entry.condition), case)) in held]
        search_rows.extend(rows)
        tell(len(search_rows), plan.search_runs)
        return shown(rows)

    with bar:
        stage = search_stage(strategy, name=settings.search.strategy, seen=seen,
                             rng=random.Random(settings.search.seed), run=run,
                             log=hunt.proposals, reserve=hunt.reserve,
                             on_write=lambda: begin_command(hunt))
    if stage.stopped is not None:
        raise stage.stopped
    check_counted(hunt, "search")
    if stage.out_of_runs and not search_rows:
        raise _searched_nothing(settings, hunt, len(summary.rows))
    return stage.seen


def _searched_nothing(settings: Settings, hunt: Any, control_runs: int) -> Exception:
    """The stop of a hunt whose search ran nothing because no runs were left for it, which must
    not read as a search that found nothing."""
    from poisson_break.hunt import HuntStopped

    size = settings.search.cases_per_condition
    held = (f" and {look.fmt_count(hunt.reserve)} are held back for shrinking"
            if hunt.reserve else "")
    lower = "candidates or cases_per_condition" if hunt.reserve else "cases_per_condition"
    return HuntStopped(
        f"the search ran nothing: the control stage took {look.fmt_count(control_runs)} of the "
        f"{_n(settings.search.runs, 'run')} it may (search.runs){held}, which leaves no room for "
        f"one condition on {_n(size, 'case')}: set runs to {control_runs + hunt.reserve + size} "
        f"or more, or lower {lower}", reason="runs", arm=f"{hunt.name}-search", kept=0)


class _NotHeld(Exception):
    """A run that shrinking asks for, that the hunt does not hold and may not make."""


def _candidates(hunt: Any, settings: Settings, seen: Any, summary: Any,
                shrink_rows: list[Any], *, kept: tuple[Condition, ...] | None
                ) -> tuple[list[Condition], list[Condition]]:
    """The candidates: the conditions that failed, best first, at most the settings' number,
    each shrunk to the smallest change that still fails as often. A condition failed when its
    score is above nothing: a larger share of its runs failed than of the control's on its
    cases. And the conditions that failed past that number, best first, which are left out:
    those no candidate was shrunk to.

    ``kept`` is the candidates a hunt that has ended wrote. They are the candidates still, no
    run is made, and what was left out is worked out from the runs the hunt holds. In a hunt
    that has not ended, a run under a change the settings now rule out is not made: a candidate
    that holds one stays as it was found."""
    from poisson_break.hunt import check_counted, run_search
    from poisson_break.search import LogEntry, SearchError, score, shrink

    first_seen: dict[Condition, int] = {}
    for at, row in enumerate(seen.runs):
        if row.condition.changes and row.condition not in first_seen:
            first_seen[row.condition] = at
    scored: list[tuple[float, int, int, Condition]] = []
    for condition, at in first_seen.items():
        try:
            value = score(seen, condition)
        except SearchError:
            continue
        if value > 0:
            scored.append((-value, len(condition.changes), at, condition))
    scored.sort()
    reach: dict[str, int] = {}
    for per_case in summary.calls.values():
        for tool, count in per_case.items():
            reach[tool] = max(reach.get(tool, 0), count)
    failed = [condition for _, _, _, condition in scored]
    held = {(condition_name(row.condition), row.case): row for row in hunt.rows("shrink")}

    def shrunk(condition: Condition, over: int = 0) -> Condition:
        cases = tuple(dict.fromkeys(row.case for row in seen.runs if row.condition == condition))

        def failures(smaller: Condition) -> int:
            text = condition_name(smaller)
            lacking = tuple(case for case in cases if (text, case) not in held)
            if lacking:
                ruled_out = seen.catalogue.refuses(smaller)
                if kept is not None or (ruled_out is not None and smaller == condition):
                    raise _NotHeld(ruled_out)
                if ruled_out is not None:
                    return -1  # not known to fail, so it is not what the candidate shrinks to
                entry = LogEntry(strategy=settings.search.strategy, condition=smaller,
                                 reason="shrinking a candidate", probability=1.0, state="run",
                                 cases=lacking)
                for row in run_search(hunt, [entry], stage="shrink"):
                    held[text, row.case] = row
            failed_in: int = sum(held[text, case].outcome == "failed" for case in cases)
            return failed_in + over

        return shrink(condition, failures=failures, calls=reach)

    if kept is not None:
        names = {condition_name(one) for one in kept}

        def became_one(condition: Condition) -> bool:
            # Break 0.3.7 and earlier kept a smaller condition that never failed where the
            # candidate failed once or not at all: one failure more on every count is that rule.
            for over in (0, 1):
                with contextlib.suppress(_NotHeld):
                    if condition_name(shrunk(condition, over)) in names:
                        return True
            return False

        taken = 0
        for condition in failed:
            if condition_name(condition) not in names and not became_one(condition):
                break
            taken += 1
        shrink_rows.extend(held.values())
        return list(kept), [one for one in failed[taken:] if condition_name(one) not in names]

    found: list[Condition] = []
    most = settings.confirm.candidates
    bar, tell = _progress("shrink", len(failed[:most]))
    with bar:
        for condition in failed[:most]:
            try:
                smallest = shrunk(condition)
            except _NotHeld as wrong:
                look.note(f"{condition_name(condition)} is kept as it was found, not shrunk: the "
                          f"settings now rule out a run it takes ({wrong})")
                smallest = condition
            if smallest not in found:
                found.append(smallest)
            tell(len(found), len(scored))
    check_counted(hunt, "shrink")
    shrink_rows.extend(held.values())
    return found, [one for one in failed[most:] if one not in found]


def _main_kind(rows: Sequence[Any]) -> str:
    """The kind most of the failed rows have; ties go to the earlier kind in the order the
    record types list them."""
    from poisson_break.records import KINDS, SIGNALS

    order = [*KINDS, *SIGNALS]
    kinds = [row.kind for row in rows if row.outcome == "failed" and row.kind]
    if not kinds:
        return "none"
    most = max(kinds.count(kind) for kind in kinds)
    return str(min((kind for kind in kinds if kinds.count(kind) == most),
                   key=lambda kind: order.index(kind) if kind in order else len(order)))


def _no_fault(settings: Settings, seen: Any) -> dict[str, str]:
    """Each tool the hunt could put no fault on, with why: one that is ``off``, or one that takes
    none of the faults that are on. A tool it ran a fault on before the settings changed is not
    one, and with every fault off the line of what was not looked at has said so."""
    if not settings.vary.tools:
        return {}
    ran = {change.tool for row in seen.runs for change in row.condition.changes
           if change.surface == "tool"}
    return {tool.name: "off" if tool.tool_class == "off" else "takes none of the faults turned on"
            for tool in settings.tools
            if tool.name not in ran and not seen.catalogue.tools.get(tool.name)}


def _coverage_line(settings: Settings, cover: Any, no_fault: Mapping[str, str]) -> look.Line:
    bits = []
    if cover.faults_off:
        bits.append("faults turned off: " + ", ".join(cover.faults_off))
    if no_fault:
        bits.append("tools no fault was put on: "
                    + ", ".join(f"{tool} ({why})" for tool, why in no_fault.items()))
    if cover.never_called:
        bits.append("tools never called: " + ", ".join(cover.never_called))
    if cover.past_limit:
        bits.append(f"call numbers past {settings.vary.max_call}: "
                    + ", ".join(f"{tool} ({_n(count, 'call')})"
                                for tool, count in cover.past_limit.items()))
    if cover.set_aside:
        bits.append("cases set aside: " + ", ".join(cover.set_aside))
    bits.append(f"{_n(cover.singles_untried, 'single change')} and "
                f"{_n(cover.pairs_untried, 'pair')} of them untried")
    return look.Line("not looked at: " + "; ".join(bits))


def _tried(ran_on: Mapping[Condition, set[str]]) -> str:
    """The conditions the search ran, by the number of cases each ran on: one number when every
    condition ran on as many, and otherwise how many ran on each number, the most cases first."""
    tried = f"{_n(len(ran_on), 'condition')} tried"
    sizes = sorted({len(cases) for cases in ran_on.values()}, reverse=True)
    if not sizes:
        return tried
    if len(sizes) == 1:
        return f"{tried} on {_n(sizes[0], 'case')} each"
    parts = [f"{look.fmt_count(sum(len(cases) == size for cases in ran_on.values()))} on "
             f"{_n(size, 'case')} each" for size in sizes]
    return f"{tried}, {', '.join(parts[:-1])} and {parts[-1]}"


def _counted_ok(settings: Settings, named: Sequence[tuple[str, int]], runs: int, *,
                what: str = "hunt", then: str = "hunt again", of: str = "run") -> look.Row:
    """The outcomes the agent reported that were counted as no failure and may be one, the most
    common first, and the line that lists them. The row calls the ``runs`` by ``of``. ``then``
    is what counts them once the line is set, and ``what`` where it is set already."""
    shown = named[:_OUTCOMES_SHOWN]
    (first, count), *others = shown
    more = len(named) - len(shown)
    words = [f'{look.fmt_count(count)} of {_n(runs, of)} ended "{first}"']
    words += [f'{look.fmt_count(times)} "{word}"' for word, times in others]
    if more:
        words.append(f"others in {_n(more, 'more way')}")
    ended = words[0] if len(words) == 1 else ", ".join(words[:-1]) + f" and {words[-1]}"
    listed = settings.fails.outcomes
    if all(word in listed for word, _ in named):
        # the hunt was taken up after its runs were made and the line was set
        them = "it" if len(named) == 1 else "them"
        return look.Row("outcomes",
                        f"{ended}, counted as no failure when they were made; {SETTINGS_FILE} "
                        f"lists {them} now, so a new {what} counts {them}")
    line = outcomes_line(dict.fromkeys([*listed, *(word for word, _ in shown)]))
    if len(named) == 1:
        said = f"which is counted as no failure; if it is one, set {line} under [fails]"
    else:
        said = ("which are counted as no failure; list each of them that is one, as in "
                f"{line} under [fails]")
    return look.Row("outcomes", f"{ended}, {said} in {SETTINGS_FILE} and {then}")


def _counted_ok_data(named: Sequence[tuple[str, int]]) -> dict[str, Any]:
    """The same outcomes as a result's document holds them: every one, and no key where there is
    none."""
    return {"outcomes_counted_ok": [{"outcome": word, "runs": runs} for word, runs in named]
            } if named else {}


def _not_failures(count: int, among: str = "") -> str:
    """How a first line ends where the agent ended runs as ``failed`` that were counted as no
    failure: ``count`` of them, of the runs ``among`` names where the line has not named them."""
    runs = look.fmt_count(count) + (f" of {among}" if among else "")
    return f', with {runs} that ended "failed" not counted as failures'


def _aside(summary: Any) -> str:
    """How a first line ends where the control set cases aside; empty where it set none."""
    count = len(summary.set_aside)
    return "" if not count else (
        f", and {look.fmt_count(count)} of {_n(len(summary.per_case), 'case')} "
        f"{'was' if count == 1 else 'were'} set aside for failing every run with nothing changed")


def _lost_rows(lost: Sequence[Mapping[str, Any]]) -> tuple[look.Row | look.Line, ...]:
    """How many of a hunt's runs were not counted, then under which conditions and why, the first
    few of many; nothing where every run was."""
    if not lost:
        return ()
    runs = sum(one["not_counted"] for one in lost)
    rows: list[look.Row | look.Line] = [
        look.Row("not counted", f"{_n(runs, 'run')}: Break, a stand-in or your check failed in "
                                f"{'it' if runs == 1 else 'them'}")]
    for one in lost[:_LOST_SHOWN]:
        why = ", ".join(line if len(one["why"]) == 1 else f"{line} in {look.fmt_count(count)}"
                        for line, count in one["why"].items())
        rows.append(look.Line(f"  {one['condition'] or 'no change'}  "
                              f"{look.fmt_count(one['not_counted'])} of {_n(one['runs'], 'run')} "
                              f"in the {one['stage']} stage: {why}"))
    if more := lost[_LOST_SHOWN:]:
        rows.append(look.Line(f"  {_n(len(more), 'more condition')}  "
                              f"{_n(sum(one['not_counted'] for one in more), 'run')}"))
    return tuple(rows)


def _lost_data(lost: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The same as a document holds it: every condition, and no key where every run was counted."""
    return {"not_counted": _plain(lost)} if lost else {}


def _failed_of(rows: Sequence[Any]) -> tuple[str, dict[str, int]]:
    """How many of some runs failed, as a screen says it, of those that were counted and with how
    many were not; and as a document holds it, where ``runs`` is every run made."""
    failed = sum(row.outcome == "failed" for row in rows)
    lost = sum(row.outcome == "not counted" for row in rows)
    text = f"{look.fmt_count(failed)} of {look.fmt_count(len(rows) - lost)} failed"
    data = {"failed": failed, "runs": len(rows)}
    return (text, data) if not lost else (f"{text} · {look.fmt_count(lost)} not counted",
                                          {**data, "not_counted": lost})


def _hunt_result(call: _Call, settings: Settings, hunt: Any, summary: Any, seen: Any,
                 found: Sequence[Condition], left_out: Sequence[Condition],
                 search_rows: Sequence[Any], shrink_rows: Sequence[Any]) -> look.Result:
    from poisson_break.search import coverage

    spent = hunt.budget()
    money = _spent_text(settings, spent)
    lost = hunt.runs_not_counted()
    if lost:
        uncounted = look.fmt_count(sum(one["not_counted"] for one in lost))
        money = f", {uncounted} of them not counted{money}"
    control_text = (f"{_n(summary.runs, 'run')} · {look.fmt_count(summary.failed)} "
                    f"failed ({_rate(summary.rate)})")
    if summary.not_counted:
        control_text += f" · {look.fmt_count(summary.not_counted)} not counted"
    if _priced(settings):
        control_text += (" · cost unknown" if summary.dollars_per_run is None else
                         f" · {look.fmt_dollars(summary.dollars_per_run)} a run")
    if summary.set_aside:
        count = len(summary.set_aside)
        fails = "case fails" if count == 1 else "cases fail"
        control_text += (f" · {look.fmt_count(count)} {fails} every time, set aside: "
                         f"{', '.join(summary.set_aside)}")
    ran_on: dict[Condition, set[str]] = {}
    for row in search_rows:
        if row.condition.changes:
            ran_on.setdefault(row.condition, set()).update(
                () if row.outcome == "not counted" else (row.case,))
    conditions = set(ran_on)
    search_lost = _failed_of(search_rows)[1].get("not_counted", 0)
    search_text = (f"{_n(len(search_rows), 'run')} · "
                   + (f"{look.fmt_count(search_lost)} not counted · " if search_lost else "")
                   + _tried(ran_on))
    cover = coverage(seen)
    no_fault = _no_fault(settings, seen)
    cover_line = _coverage_line(settings, cover, no_fault)
    detail: list[look.Row | look.Line | look.Table] = []
    listed: list[dict[str, Any]] = []
    if not found:
        detail.append(cover_line)
    detail += [look.Row("control", control_text), look.Row("search", search_text),
               *_lost_rows(lost)]
    counted_ok = hunt.outcomes_counted_ok()
    if counted_ok:
        detail.append(_counted_ok(settings, counted_ok, spent.runs_spent))
    if found:
        table = []
        for number, condition in enumerate(found, start=1):
            shrunk = [row for row in shrink_rows if row.condition == condition]
            rows = shrunk or [row for row in search_rows if row.condition == condition]
            failed, counts = _failed_of(rows)
            kind = _main_kind(rows)
            text = condition_name(condition)
            landing = hunt.landing("shrink" if shrunk else "search", text)
            landed = (f"in {look.fmt_count(landing['landed'])} of "
                      f"{look.fmt_count(landing['runs'])}" if landing["runs"] else "")
            table.append((str(number), text, failed, landed, kind))
            listed.append({"number": number, "condition": text, **counts,
                           "kind": None if kind == "none" else kind,
                           "landing": _plain(landing)})
        detail.append(look.Table(("", "condition", "failed", "landed", "kind"), tuple(table)))
        if left_out:
            count = len(left_out)
            were = "condition failed and was" if count == 1 else "conditions failed and were"
            detail.append(look.Line(
                f"{look.fmt_count(count)} more {were} left out: this hunt kept "
                f"{_n(len(found), 'candidate')}, and a new hunt keeps more with candidates "
                f"raised under [confirm] in {SETTINGS_FILE}"))
        detail.append(cover_line)
        detail.append(look.Line("these are candidates, not findings: a few runs each, chosen "
                                "for having failed"))
    wrote_row, wrote = _hunt_wrote(hunt)
    detail += wrote_row
    dropped = []
    for condition in left_out:
        rows = [row for row in search_rows if row.condition == condition]
        kind = _main_kind(rows)
        dropped.append({"condition": condition_name(condition), **_failed_of(rows)[1],
                        "kind": None if kind == "none" else kind})
    data: dict[str, Any] = {
        "hunt": hunt.name, "runs": spent.runs_spent,
        "dollars": spent.dollars_spent if _priced(settings) else None,
        "control": {"runs": summary.runs, "failed": summary.failed, "rate": summary.rate,
                    "set_aside": list(summary.set_aside)},
        "search": {"runs": len(search_rows), "conditions": len(conditions)},
        "candidates": listed,
        "left_out": dropped,
        "not_looked_at": {"faults_off": list(cover.faults_off),
                          "never_called": list(cover.never_called),
                          "past_limit": dict(cover.past_limit),
                          "set_aside": list(cover.set_aside),
                          "singles_untried": cover.singles_untried,
                          "pairs_untried": cover.pairs_untried},
        "wrote": wrote,
    }
    if no_fault:
        data["not_looked_at"]["no_fault"] = list(no_fault)
    if spent.no_token_count:
        data["no_token_count"] = spent.no_token_count
    data.update({**_lost_data(lost), **_counted_ok_data(counted_ok)})
    if found:
        return look.Result("found", f"{_n(len(found), 'candidate')} in "
                                    f"{_n(spent.runs_spent, 'run')}{money}",
                           detail=tuple(detail), nexts=(_ours(call.prog, "confirm"),),
                           schema=_schema("hunt"), data=data)
    sentence = f"no condition failed more than the control in {_n(spent.runs_spent, 'run')}{money}"
    if ended_failed := dict(counted_ok).get("failed"):
        sentence += _not_failures(ended_failed)
    sentence += _aside(summary)
    nexts: tuple[str, ...] = ()
    if summary.set_aside and not search_rows and not cover.singles_untried:
        # not a search that found nothing: the cases it could have run on failed without a change
        others = ("" if len(summary.set_aside) == len(summary.per_case) else
                  ", and no other case had anything to change")
        passed = _not_failures(ended_failed) if ended_failed else ""
        sentence = (f"the agent failed {look.fmt_count(summary.failed)} of "
                    f"{_n(summary.runs, 'run')}{money}{',' if lost else ''} with nothing changed"
                    f"{passed}{others}, so there was nothing to compare")
        nexts = (_ours(call.prog, "doctor", "--run"),)
    return look.Result("nothing found", sentence, detail=tuple(detail), nexts=nexts,
                       schema=_schema("hunt"), data=data)


# ---------------------------------------------------------------------------
# in how many runs a change reached the agent
# ---------------------------------------------------------------------------


def _counted_n(count: int, landing: Mapping[str, Any]) -> str:
    """A number of an arm's runs: ``40 runs``, and ``40 counted runs`` where the arm had others."""
    return _n(count, "counted run" if landing["not_counted"] else "run")


def _landed_line(landing: Mapping[str, Any]) -> str:
    """The line of one arm: ``in 40 of 60 runs``; for several changes, together and then each on
    its own; and last the runs that were not counted, where there are some. Nothing for an arm
    with no counted run."""
    if not landing["runs"]:
        return ""
    said = f"in {look.fmt_count(landing['landed'])} of {_counted_n(landing['runs'], landing)}"
    changes = landing["changes"]
    if len(changes) > 1:
        each = ", ".join(f"{one['change']} in {look.fmt_count(one['landed'])}" for one in changes)
        said = f"together {said} · {each}"
    if landing["not_counted"]:
        said += f" · {_n(landing['not_counted'], 'run')} not counted"
    return said


def _landed_in(landing: Mapping[str, Any]) -> str:
    """The runs of an arm a condition landed in, as a note says them: ``40 runs`` or ``no run``."""
    if landing["landed"]:
        return _counted_n(landing["landed"], landing)
    return "no counted run" if landing["not_counted"] else "no run"


def _landed_pair(one: Any) -> tuple[tuple[str, ...], ...]:
    """The two rows of a finding that was rechecked: its runs before, and those made now."""
    return ((str(one.finding), "before", _landed_line(one.landing_before)),
            ("", "now", _landed_line(one.landing_now)))


def _never_landed(landing: Mapping[str, Any]) -> bool:
    """Whether an arm has counted runs and its condition landed in none of them."""
    return bool(landing["runs"]) and not landing["landed"]


def _landed_words(landing: Mapping[str, Any]) -> tuple[str, str]:
    """How a note opens, and how it ends, for one change and for several."""
    if len(landing["changes"]) > 1:
        return "these changes landed together", "when they land together"
    return "this change landed", "when it lands"


def _show_noted(result: look.Result) -> None:
    """Show a result after the notes its document holds, each a line on stderr."""
    for note in (result.data or {})["notes"]:
        look.note(note)
    look.show(result)


def _candidate_notes(tested: Iterable[Any]) -> list[str]:
    """A note for each candidate whose change reached the agent in none of its runs: whatever its
    verdict, those runs do not show what the agent does then."""
    notes = []
    for one in tested:
        if _never_landed(one.landing):
            landed, when = _landed_words(one.landing)
            notes.append(f"candidate {one.number} ({one.condition}): {landed} in "
                         f"{_landed_in(one.landing)}, so these runs do not show what your agent "
                         f"does {when}")
    return [look.one_line(note) for note in notes]


def _finding_notes(done: Iterable[Any],
                   olds: Mapping[int, tuple[str | None, Collection[int]]] | None) -> list[str]:
    """A note for each finding whose change reached the agent in none of the new runs; and with
    ``--old``, for each whose change reached the new agent and never the old one. ``olds`` is then
    what each finding's old runs say, as ``PlannedRecheck.old_side`` reads them; without ``--old``
    it is None."""
    notes = []
    for one in done:
        before, now = one.landing_before, one.landing_now
        landed, when = _landed_words(now)
        named = f"finding {one.finding} ({one.condition}): {landed}"
        if _never_landed(now):
            # an arm with no run of the condition did not miss it: nothing is said of that arm
            was = f"in {_landed_in(before)} before and " if before["runs"] else ""
            notes.append(f"{named} {was}in {_landed_in(now)} now, so the new runs do not show what "
                         f"your agent does {when}")
        elif olds is not None and _never_landed(before):
            made_by, met = olds[one.finding]
            notes.append(f"{named} in {_landed_in(before)} of {made_by or 'the old agent'}, so its "
                         f"runs do not show what that agent does {when}"
                         + (_out_of_reach(before, met) if made_by else ""))
    return [look.one_line(note) for note in notes]


def _out_of_reach(landing: Mapping[str, Any], met: Collection[int]) -> str:
    """Why a change may have reached the old agent in no run, and what to do about it. It is said
    where a change on a numbered call of a tool took effect in no run, counted or not: only a tool
    can be out of Break's reach, and a change at a rate can miss every run by the draw. ``met`` is
    the places in the condition of the changes that took effect in some run."""
    changes = landing["changes"]
    if not any(one["change"].startswith("tool:") and "~" not in one["change"] and at not in met
               for at, one in enumerate(changes)):
        return ""
    call, copy, instead = (
        ("such a call", "a tool", "the tools your agent calls in place of its copies")
        if len(changes) > 1 else
        ("this call", "the tool", "the tool your agent calls in place of its copy"))
    return (f". Either it never makes {call}, or Break does not reach its copy of {copy}: have it "
            f"import {instead}, and Break reaches both")


# ---------------------------------------------------------------------------
# confirm
# ---------------------------------------------------------------------------


def _stage_left(stage: Any) -> int:
    """How many runs a confirm stage has left: each arm's runs less the rows the confirm module
    read in it."""
    cells = len(stage.cases) * stage.repeats
    return sum(max(cells - count, 0) for count in stage.counts.values())


def _control_summary(call: _Call, settings: Settings, hunt: Any, verb: str) -> Any:
    """What the control measured, read by the runs module from a control that is finished, so
    nothing runs and nothing is written; a control with runs missing is a refusal naming the hunt
    to finish, and one made with another number of repeats than the settings ask for now is one
    naming both."""
    from poisson_break.hunt import HuntStopped, check_control, read_control

    check_control(hunt)
    if not _control_complete(hunt):
        raise look.Refused(f'the hunt "{hunt.name}" has no finished control, and candidates are '
                           "confirmed against what the control measured",
                           nexts=(_ours(call.prog, "hunt", "--hunt", hunt.name),))
    try:
        return read_control(hunt)
    except HuntStopped as stop:
        raise _stopped(call, settings, hunt, stop, verb,
                       _ours(call.prog, verb, "--hunt", hunt.name)) from None


def _confirm(call: _Call) -> int:
    from poisson_break.confirm import (
        ConfirmError,
        check_trace,
        confirm,
        design,
        finished_stage,
        read_candidates,
        read_stages,
        references_left,
    )
    from poisson_break.hunt import HuntStopped, close_command, unfinished

    args = call.args
    settings = _settings(call)
    name = _which(call, settings)
    hunt = _open(call, settings, name=name, existing=True)
    resume = _ours(call.prog, "confirm", "--hunt", hunt.name)
    try:
        stages = read_stages(hunt)
    except _refusals() as wrong:
        # no command mends a stages file that cannot be read, and each would meet it again
        raise look.Refused(_one_line(wrong)) from None
    latest = stages[-1] if stages else None

    if args.repeats is not None:
        if args.repeats < 1:
            raise look.Usage("--repeats takes a whole number of 1 or more",
                             nexts=(_ours(call.prog, "confirm", "--help"),))
        if latest is None:
            raise look.Refused(f'the hunt "{hunt.name}" has no confirm stage yet, so nothing was '
                               "too small to tell: confirm first", nexts=(resume,))
        try:
            # read and never finished here: nothing runs before the plan and the question
            judged = None if _stage_left(latest) else finished_stage(hunt)
        except HuntStopped as stop:
            raise _stopped(call, settings, hunt, stop, "confirm", resume) from None
        except _refusals() as wrong:
            raise look.Refused(_one_line(wrong), nexts=_after_refusal(wrong, resume)) from None
        if judged is None:
            raise look.Refused(f"confirm stage {latest.number} of the hunt "
                               f'"{hunt.name}" has runs missing: finish it before asking again',
                               nexts=(resume,))
        small = [one for one in judged.tested if one.verdict == "too small to tell"]
        if not small:
            raise look.Refused(f"confirm stage {judged.stage} of the hunt \"{hunt.name}\" called "
                               "no candidate too small to tell, so there is nothing to ask again",
                               nexts=(_ours(call.prog, "findings", "--hunt", hunt.name),))

    try:
        candidates = read_candidates(hunt)
    except ConfirmError as wrong:
        try:
            why = unfinished(hunt, "hunt")
        except HuntStopped as stop:  # it would stop there again, so a new hunt is what goes on
            raise look.Refused(_one_line(stop), nexts=(_ours(call.prog, "hunt"),)) from None
        except _refusals() as unread:
            raise look.Refused(_one_line(unread), nexts=(resume,)) from None
        if why is not None:
            raise look.Refused(f'the hunt "{hunt.name}" has not finished, so it has no candidates '
                               f"yet: {why}",
                               nexts=(_ours(call.prog, "hunt", "--hunt", hunt.name),)) from None
        raise look.Refused(_one_line(wrong), nexts=(_ours(call.prog, "hunt"),)) from None
    summary = _control_summary(call, settings, hunt, "confirm")
    try:
        planned = design(candidates, settings, summary)
    except ConfirmError as wrong:
        raise look.Refused(_one_line(wrong), nexts=(_ours(call.prog, "hunt"),)) from None

    left = _stage_left(latest) if latest is not None and args.repeats is None else 0
    of_references = False
    if latest is not None and args.repeats is None and not left:
        # a stage with nothing left to run or write: its answer again, with no plan and no question
        try:
            answered = finished_stage(hunt)
            if answered is None:
                left, of_references = references_left(hunt), True
        except HuntStopped as stop:
            if not args.dry_run:
                close_command(hunt.folder, "confirm", "stopped")
            raise _stopped(call, settings, hunt, stop, "confirm", resume) from None
        except _refusals() as wrong:
            raise look.Refused(_one_line(wrong), nexts=_after_refusal(wrong, resume)) from None
        if answered is not None:
            if not args.dry_run:
                close_command(hunt.folder, "confirm")
            _show_noted(_confirm_result(call, settings, hunt, answered, already=True))
            return EXIT_DONE

    try:
        check_trace(hunt)  # no plan for what this Trace would refuse
    except _refusals() as wrong:
        raise look.Refused(_one_line(wrong), nexts=_after_refusal(wrong, resume)) from None

    rows: list[look.Row | look.Line | look.Table] = []
    data: dict[str, Any] = {"dollars": None, "hunt": hunt.name, "candidates": len(candidates)}
    if left or of_references:
        assert latest is not None
        arms = len(latest.arms) - 1
        sentence = (f"go on with confirm stage {latest.number} of {hunt.name}: "
                    f"{_n(arms, 'candidate')} against a control")
        rows += [look.Row("design", f"{_n(len(latest.cases), 'case')} × "
                                    f"{_n(latest.repeats, 'repeat')}, "
                                    "once with no change and once under each candidate, as "
                                    "written"),
                 look.Row("left", _n(left, "reference run" if of_references else "run"))]
        runs = left
        number = latest.number
        data.update(candidates=arms, stage=number, repeats=latest.repeats, runs=left)
    elif args.repeats is not None:
        assert latest is not None
        cases = len(latest.cases)
        again = plan_confirm(dataclasses.replace(
            settings, confirm=dataclasses.replace(settings.confirm, repeats=args.repeats)),
            cases=max(cases, 1), candidates=len(small))
        sentence = (f"ask again about {_n(len(small), 'candidate')} too small to tell, "
                    f"{_n(args.repeats, 'time')} each")
        rows += [look.Row("design", f"{_n(cases, 'case')} × "
                                    f"{_n(args.repeats, 'repeat')}, once with no change "
                                    f"and once under each candidate · "
                                    f"{_n(again.confirm_runs, 'run')}"),
                 look.Row("reference", f"up to {_more(again.reference_runs)}, "
                                       f"{look.fmt_count(again.reference_per_finding)} for each "
                                       "candidate that is confirmed")]
        runs = again.runs
        number = latest.number + 1
        data.update(candidates=len(small), stage=number, repeats=args.repeats,
                    asked_again=[one.condition for one in small], runs=again.runs)
    else:
        sentence = f"confirm {_n(len(candidates), 'candidate')} against a control"
        rows += [look.Row("design", f"{_n(len(planned.cases), 'case')} × "
                                    f"{_n(planned.repeats, 'repeat')}, once with no "
                                    "change and once under each candidate · "
                                    f"{_n(planned.confirm_runs, 'run')}"),
                 look.Row("reference", f"up to {_more(planned.reference_runs)}, "
                                       f"{look.fmt_count(planned.reference_per_finding)} "
                                       "for each candidate that is confirmed")]
        runs = planned.runs
        number = 1
        data.update(stage=1, repeats=planned.repeats, runs=planned.runs)
    rows.append(look.Row("cap", _cap(settings, runs=False)))
    rows.append(look.Line("Trace will say if this is too small to see a difference of "
                          f"{look.fmt_rate(settings.confirm.max_difference)}, and how many "
                          "repeats would be enough"))
    estimate, source = _spend_estimate(settings, summary, runs)
    data["dollars"] = _spend_dollars(settings, summary, runs)
    if not _start(call, look.Plan(sentence, estimate=estimate, source=source, detail=tuple(rows),
                                  schema=_plan_schema("confirm"), data=data)):
        return EXIT_DONE

    try:
        # told once for each run made: what the stage held before is not in the plan's count
        with look.Progress("confirm", runs) as bar:
            done = confirm(hunt, repeats=args.repeats, on_progress=lambda *_: bar.advance())
    except HuntStopped as stop:
        raise _stopped(call, settings, hunt, stop, "confirm", resume) from None
    except KeyboardInterrupt:
        kept, arm = _confirm_kept(hunt, number)
        raise _interrupted(call, hunt, "confirm", resume, kept=kept, arm=arm) from None
    except _refusals() as wrong:
        raise look.Refused(_one_line(wrong), nexts=_after_refusal(wrong, resume)) from None
    _show_noted(_confirm_result(call, settings, hunt, done))
    return EXIT_DONE


def _spend_dollars(settings: Settings, summary: Any, runs: int) -> float | None:
    """What the estimate puts in dollars, as a number: the runs at what the control stage
    measured one to cost; ``None`` without prices, before the control has run, and when no run
    of the control gave a token count."""
    if summary is not None and _priced(settings) and summary.dollars_per_run is not None:
        return float(runs * summary.dollars_per_run)
    return None


def _spend_estimate(settings: Settings, summary: Any, runs: int) -> tuple[str, str]:
    """A stage's estimate from what the control stage measured a run to cost."""
    if _priced(settings) and summary.dollars_per_run is not None:
        return (f"about {look.fmt_dollars(runs * summary.dollars_per_run)} for "
                f"{_n(runs, 'run')}",
                f"the control stage's {look.fmt_dollars(summary.dollars_per_run)} a run")
    if _priced(settings):
        return (f"{_n(runs, 'run')}, cost unknown",
                "the control stage, where no run gave a token count")
    if summary.seconds_per_run is not None:
        return (f"{_n(runs, 'run')}, about "
                f"{look.fmt_duration(runs * summary.seconds_per_run)}; no prices, so no dollars",
                f"the control stage's {look.fmt_duration(summary.seconds_per_run)} a run")
    return _n(runs, "run"), "the plan's counts"


def _more(runs: int) -> str:
    """A count of further runs, the noun singular for one."""
    return f"{look.fmt_count(runs)} more {'run' if runs == 1 else 'runs'}"


#: The difference between two shares that nothing gave: no case had a counted run on both sides.
_UNMEASURED = "not measured"


def _two_shares(one: Any) -> tuple[str, str]:
    """A tested candidate's ``rate`` and ``difference``, under the names ``findings`` gives them:
    the share of its runs that failed, and how much more that is than the control's, with
    Trace's interval. For one too small to tell, the repeats that would decide stand in the
    difference's place where Trace gives them: with both, the table is too wide for most
    terminals."""
    if one.verdict == "too small to tell" and one.repeats_needed is not None:
        return _rate(one.rate), f"{_n(one.repeats_needed, 'repeat')} would decide"
    difference = (_UNMEASURED if one.difference is None
                  else look.fmt_rate(one.difference, signed=True))
    if one.difference is not None and one.lo is not None and one.hi is not None:
        difference += (f" ({look.fmt_rate(one.lo, signed=True)} to "
                       f"{look.fmt_rate(one.hi, signed=True)})")
    return _rate(one.rate), difference


def _confirm_result(call: _Call, settings: Settings, hunt: Any, done: Any, *,
                    already: bool = False) -> look.Result:
    """A confirm stage's answer. ``already`` for a stage that was finished before this command,
    which ran nothing and wrote nothing: the sentence says so, and the finding files are named
    without a ``wrote`` line."""
    table = []
    listed = []
    control_rate = None
    for one in done.tested:
        if one.control_rate is not None:
            control_rate = one.control_rate
        verdict = one.verdict + (f", {one.note}" if one.note else "")
        table.append((str(one.number), one.condition, verdict, *_two_shares(one)))
        listed.append({"number": one.number, "condition": one.condition,
                       "verdict": one.verdict, "note": one.note, "rate": one.rate,
                       "control_rate": one.control_rate, "difference": one.difference,
                       "lo": one.lo, "hi": one.hi, "p": one.p, "adjusted_p": one.adjusted_p,
                       "repeats_needed": one.repeats_needed,
                       "no_outcome": list(one.no_outcome), "left_out": dict(one.left_out),
                       "landing": _plain(one.landing)})
    detail: list[look.Row | look.Line | look.Table] = [
        look.Table(("", "condition", "verdict", "rate", "difference"), tuple(table))]
    ran = [row for arm, _ in done.design.arms for row in hunt.rows(arm)]
    ended_failed = sum(row.outcome == "ok" and row.reported == "failed" for row in ran)
    named = (("failed", ended_failed),) if ended_failed else ()
    if named:
        detail.append(_counted_ok(settings, named, len(ran)))
    landed = tuple((str(one.number), line) for one in done.tested
                   if (line := _landed_line(one.landing)))
    if landed:
        detail.append(look.Table(("", "landed"), landed))
    folder = Path(settings.output.folder) / hunt.name / "findings"
    if done.findings:
        paths = [f"{folder.as_posix()}/{done.findings[0].number}.toml"]
        paths += [f"{finding.number}.toml" for finding in done.findings[1:]]
        detail.append(look.Row("findings" if already else "wrote", ", ".join(paths)))
        reference_runs = len(done.findings) * done.design.reference_per_finding
        detail.append(look.Row("reference", _n(reference_runs, "run")))
    detail += _spent_rows(settings, hunt)
    shown = "" if control_rate is None else f" ({look.fmt_rate(control_rate)})"
    verdict = "confirmed" if done.findings else "nothing confirmed"
    nexts = ((_ours(call.prog, "findings", str(done.findings[0].number)),)
             if done.findings else ())
    data: dict[str, Any] = {
        "hunt": hunt.name, "stage": done.stage, "candidates": listed,
        "findings": [finding.number for finding in done.findings],
        "wrote": [] if already else [f"{folder.as_posix()}/{finding.number}.toml"
                                     for finding in done.findings],
        "reference_runs": len(done.findings) * done.design.reference_per_finding,
        "already_finished": already, "notes": _candidate_notes(done.tested),
        **_counted_ok_data(named),
        **_money_data(settings, hunt.budget())}
    fail = "fails" if len(done.findings) == 1 else "fail"
    sentence = (f"{look.fmt_count(len(done.findings))} of {_n(len(done.tested), 'candidate')} "
                f"{fail} more than the control{shown}")
    if control_rate == 1.0 and all(one.control_rate in (None, 1.0) for one in done.tested):
        # no candidate can fail more than that, so the runs say nothing of any of them
        control = hunt.rows(done.design.arms[0][0])
        failed = sum(row.outcome == "failed" for row in control)
        sentence = (f"the agent failed {look.fmt_count(failed)} of {_n(len(control), 'run')} with "
                    "nothing changed, so there was nothing to compare")
        nexts = (_ours(call.prog, "doctor", "--run"),)
    if named:
        sentence += _not_failures(ended_failed, _n(len(ran), "run"))
    if already:
        sentence = (f"confirm stage {done.stage} of {hunt.name} is already finished, so nothing "
                    f"ran: {sentence}")
    return look.Result(verdict, sentence, detail=tuple(detail), nexts=nexts,
                       schema=_schema("confirm"), data=data)


# ---------------------------------------------------------------------------
# findings and replay
# ---------------------------------------------------------------------------


def _finding_refused(call: _Call, settings: Settings, hunt: Any, wrong: Exception,
                     numbers: Iterable[int]) -> look.Refused:
    """A refusal over a finding: for a file that is there and cannot be read as one, the path
    that leads to it from here and no command to run next, since the listing would meet the
    same file; otherwise the confirm module's line, with the listing as the next command."""
    from poisson_break.confirm import ConfirmError, read_finding

    folder = Path(settings.output.folder) / hunt.name / "findings"
    if isinstance(wrong, ConfirmError) and wrong.reason == "unknown finding":
        for number in numbers:
            path = folder / f"{number}.toml"
            if not path.exists():
                continue
            try:
                read_finding(hunt, number)
            except ConfirmError:
                return look.Refused(f"{_one_line(wrong)}: mend or remove {path.as_posix()}")
    return look.Refused(_one_line(wrong),
                        nexts=(_ours(call.prog, "findings", "--hunt", hunt.name),))


def _numbered(settings: Settings, hunt: Any) -> list[int]:
    """The numbers of the finding files a hunt has, in order."""
    return _finding_numbers(Path(settings.output.folder) / hunt.name)


def _finding_numbers(hunt_folder: Path) -> list[int]:
    """The numbers of the finding files in a hunt's folder, in order."""
    folder = hunt_folder / "findings"
    if not folder.is_dir():
        return []
    return sorted(int(path.stem) for path in folder.glob("*.toml")
                  if path.stem.isascii() and path.stem.isdigit() and int(path.stem) >= 1
                  and str(int(path.stem)) == path.stem)


def _findings(call: _Call) -> int:
    from poisson_break.confirm import read_finding, read_findings
    from poisson_break.hunt import HuntError, control_repeats_made

    args = call.args
    settings = _settings(call)
    name = _which(call, settings)
    with contextlib.suppress(HuntError):  # opening it says what is wrong
        # nothing runs here, so its control is read as it was made
        settings = dataclasses.replace(settings, search=dataclasses.replace(
            settings.search, control_repeats=control_repeats_made(settings, name)
            or settings.search.control_repeats))
    hunt = _open(call, settings, name=name, existing=True)
    if args.number is None:
        try:
            found = read_findings(hunt)
        except _refusals() as wrong:
            raise _finding_refused(call, settings, hunt, wrong, _numbered(settings, hunt)) \
                from None
        look.show(_listing(call, settings, hunt, found))
        return EXIT_DONE
    try:
        finding = read_finding(hunt, int(args.number))
    except _refusals() as wrong:
        raise _finding_refused(call, settings, hunt, wrong, [int(args.number)]) from None
    look.show(_one_finding(call, hunt, finding))
    return EXIT_DONE


def _control_failures(
        call: _Call, settings: Settings, hunt: Any
) -> tuple[list[look.Row | look.Line | look.Table], list[dict[str, Any]] | None, Any]:
    """Each case that failed in the control, with its failed runs of its runs and its kinds,
    the cases set aside marked so, under a ``control`` heading, and the control's summary;
    nothing when the control is not finished, since asking for it would run it, and ``None`` for
    the document and the summary then."""
    if not _control_complete(hunt):
        return [], None, None
    summary = _control_summary(call, settings, hunt, "findings")
    by_case: dict[str, list[Any]] = {}
    for row in summary.rows:
        by_case.setdefault(row.case, []).append(row)
    lines: list[look.Row | look.Line | look.Table] = []
    listed: list[dict[str, Any]] = []
    for case, rows in by_case.items():
        failed = [row for row in rows if row.outcome == "failed"]
        if not failed:
            continue
        kinds = list(dict.fromkeys(row.kind for row in failed if row.kind))
        aside = case in summary.set_aside
        text, counts = _failed_of(rows)
        lines.append(look.Line(f"{case}  {text}  " + ", ".join(kinds)
                               + ("  set aside" if aside else "")))
        listed.append({"case": case, **counts, "kinds": kinds, "set_aside": aside})
    if lines:
        lines.insert(0, look.Line("control"))
    return lines, listed, summary


def _listing(call: _Call, settings: Settings, hunt: Any, found: Sequence[Any]) -> look.Result:
    rows = tuple((str(finding.number), finding.condition, _rate(finding.rate),
                  _UNMEASURED if finding.difference is None
                  else look.fmt_rate(finding.difference, signed=True)) for finding in found)
    detail: list[look.Row | look.Line | look.Table] = []
    if rows:
        detail.append(look.Table(("", "condition", "rate", "difference"), rows))
    control_lines, control_data, summary = _control_failures(call, settings, hunt)
    lost = hunt.runs_not_counted()
    detail += [*control_lines, *_lost_rows(lost)]
    nexts = (_ours(call.prog, "findings", str(found[0].number)),) if found else ()
    sentence = f"{_n(len(found), 'finding')} in {hunt.name}"
    if not found and summary is not None:
        sentence += _aside(summary)
        if len(summary.set_aside) == len(summary.per_case):  # the agent fails whatever is changed
            nexts = (_ours(call.prog, "doctor", "--run"),)
    data = {"hunt": hunt.name,
            "findings": [{"number": finding.number, "condition": finding.condition,
                          "rate": finding.rate, "difference": finding.difference}
                         for finding in found],
            "control": control_data, **_lost_data(lost)}
    return look.Result("ok", sentence, detail=tuple(detail), nexts=nexts,
                       schema=_schema("findings"), data=data)


def _counts_text(counts: Mapping[str, int]) -> str:
    return ", ".join(f"{word} {look.fmt_count(count)}" for word, count in counts.items()) or "none"


def _one_finding(call: _Call, hunt: Any, finding: Any) -> look.Result:
    span = ("" if finding.lo is None or finding.hi is None else
            f" ({look.fmt_rate(finding.lo, signed=True)} to "
            f"{look.fmt_rate(finding.hi, signed=True)})")
    detail = (
        look.Row("fails", f"{_rate(finding.rate)} under it, {_rate(finding.control_rate)} under "
                          "the control"),
        look.Row("difference", (_UNMEASURED if finding.difference is None
                                else look.fmt_rate(finding.difference, signed=True)) + span),
        look.Row("p", (f"{'none' if finding.p is None else look.fmt_p(finding.p)}, adjusted "
                       f"{'none' if finding.adjusted_p is None else look.fmt_p(finding.adjusted_p)}"
                       f", q {look.fmt_p(finding.q)}")),
        look.Row("kinds", _counts_text(finding.kinds)),
        look.Row("signals", _counts_text(finding.signals)),
        look.Row("judged by", finding.judged_by),
        look.Row("flagged", ", ".join(finding.flagged) or "none"),
        look.Row("left out", _counts_text(finding.left_out)),
        look.Row("cases", f"{_n(len(finding.cases), 'case')} × "
                          f"{_n(finding.repeats, 'repeat')}, in confirm stage "
                          f"{look.fmt_count(finding.stage)}"),
        look.Row("arms", f"{finding.arm} against {finding.control_arm}"),
        look.Row("reference", finding.reference),
    )
    nexts = [_ours(call.prog, "replay", str(finding.number), "--hunt", hunt.name)]
    if finding.trace:
        nexts.append(_trace_line(call, finding.trace))
    data = {"hunt": hunt.name,
            "finding": {**{field.name: _plain(getattr(finding, field.name))
                           for field in dataclasses.fields(finding)},
                        "trace": finding.trace or None}}
    return look.Result("ok", f"finding {finding.number}: {finding.condition}", detail=detail,
                       nexts=tuple(nexts), schema=_schema("findings"), data=data)


def _plain(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _plain(held) for key, held in value.items()}
    if isinstance(value, (tuple, list)):
        return [_plain(item) for item in value]
    return value


def _stand_in_ran(hunt: Any, one: Any) -> bool:
    """Whether what ran on a call was the tool's stand-in: a tool whose line names one is never
    called itself."""
    line = hunt.tools.get(one.tool)
    return one.real_ran and isinstance(line, Mapping) and "stand_in" in line


def _replay(call: _Call) -> int:
    from poisson_break.confirm import holds_runs_of, read_finding, replay
    from poisson_break.hunt import HuntError, NotAsMade, check_cases

    args = call.args
    settings = _settings(call)
    name = _which(call, settings)
    # a copy with the hunt's files and none of its runs, as a fresh clone is
    fresh = not holds_runs_of(Path(settings.output.folder) / name, int(args.number))
    hunt = (_open_held(call, settings, name) if fresh
            else _open(call, settings, name=name, existing=True))
    try:
        finding = read_finding(hunt, int(args.number))
    except _refusals() as wrong:
        raise _finding_refused(call, settings, hunt, wrong, [int(args.number)]) from None
    if args.case is not None and args.case not in finding.cases:
        raise look.Refused(f'finding {finding.number} has no case with the id "{args.case}"',
                           nexts=(_ours(call.prog, "findings", str(finding.number),
                                               "--hunt", hunt.name),))
    if fresh:
        try:
            check_cases(hunt, finding.cases)
        except NotAsMade as wrong:
            raise look.Refused(_one_line(wrong), nexts=(_ours(call.prog, "hunt"),)) from None
        flagged = any(case in finding.cases for case in finding.flagged)
        which = (f"case {args.case}" if args.case is not None else
                 "the first case Trace flagged," if flagged else "the finding's first case")
        look.note(f"this folder holds none of the hunt's runs, so this is {which} on its first "
                  "seed")
    look.note(REAL)
    try:
        done = replay(hunt, finding, case=args.case)
    except HuntError as wrong:
        raise look.Refused(_one_line(wrong), nexts=(_ours(
            call.prog, "findings", str(finding.number), "--hunt", hunt.name),)) from None
    except _refusals() as wrong:
        raise look.Refused(_one_line(wrong), nexts=(_ours(
            call.prog, "findings", "--hunt", hunt.name),)) from None
    landing = list(zip(_pieces(finding.condition), done.applied, strict=True))
    data = {"hunt": hunt.name, "finding": done.finding, "case": done.case, "seed": done.seed,
            "outcome": done.outcome, "kind": done.kind, "error": done.error,
            "calls": [{"tool": one.tool, "call": one.call, "change": one.change,
                       "real_ran": one.real_ran, "stand_in_ran": _stand_in_ran(hunt, one)}
                      for one in done.calls],
            "landing": [{"change": name, "landed": one.applied, "call": one.applied_call}
                        for name, one in landing]}
    if done.outcome not in ("failed", "ok"):
        raise look.Stopped(look.Result("stopped", done.error or "the run was not counted",
                                       schema=_schema("replay"), data=data), code=EXIT_STOPPED)
    rows = tuple((str(at), one.tool, str(one.call), one.change or "none",
                  "no, its stand-in did" if _stand_in_ran(hunt, one)
                  else "yes" if one.real_ran else "no")
                 for at, one in enumerate(done.calls, start=1))
    sentence = f"finding {done.finding} on case {done.case}, seed {done.seed}"
    if done.kind:
        sentence += f": {done.kind}"
    detail: list[look.Row | look.Line | look.Table] = [
        look.Table(("", "tool", "call", "change", "real tool ran"), rows)]
    for name, one in landing:
        said = "landed"
        if not one.applied:
            said = "did not land in this run"
        elif one.applied_call is not None:
            said = f"first landed on call {look.fmt_count(one.applied_call)} of {one.tool}"
        detail.append(look.Line(f"{name} {said}"))
    if done.error is not None:
        detail.append(look.Row("error", done.error))
    if done.outcome == "ok" and done.reported == "failed":
        named = ((done.reported, 1),)
        sentence += f': the run ended "{done.reported}", which is counted as no failure'
        detail.append(_counted_ok(settings, named, 1, then="replay it again"))
        data.update(_counted_ok_data(named))
    look.show(look.Result("failed" if done.outcome == "failed" else "did not fail", sentence,
                          detail=tuple(detail), schema=_schema("replay"), data=data))
    return EXIT_DONE


# ---------------------------------------------------------------------------
# recheck
# ---------------------------------------------------------------------------


def _recheck_numbers(held: Mapping[str, int]) -> list[int]:
    """The number of every recheck an arm of the store is of, from its words."""
    numbers = []
    for word in held:
        if word.startswith("recheck-"):
            head = word[len("recheck-"):].split("-", 1)[0]
            if head.isascii() and head.isdigit():
                numbers.append(int(head))
    return numbers


def _not_rechecked(left_out: Iterable[tuple[Any, str]]) -> tuple[list[look.Row], dict[str, Any]]:
    """The findings a recheck could not compare, each with why: their rows, and what a document
    says of them."""
    listed = [{"number": finding.number, "condition": finding.condition, "why": why}
              for finding, why in left_out]
    return ([look.Row("not rechecked", f"{one['number']} {one['condition']}: {one['why']}")
             for one in listed], {"not_rechecked": listed} if listed else {})


def _still_fails(one: Any) -> bool:
    """Whether a finding stands, which its phrase alone does not say: it failed before, and does now
    as often or more, and not so much more that Trace says so."""
    return bool(0 < one.rate_before <= one.rate_now and one.phrase != "fails more")


def _why_failed(done: Iterable[Any], left_out: Iterable[int], *, strict: bool) -> str | None:
    """Which findings a ``--check`` fails on, or None where it passes: those that fail more and,
    under ``--strict``, those too small to tell and those not rechecked, by number."""
    def of(numbers: Sequence[int], one: str, several: str) -> list[str]:
        if not numbers:
            return []
        named = _and([str(number) for number in numbers])
        return [f"finding {named} {one}" if len(numbers) == 1 else f"findings {named} {several}"]

    by_phrase: dict[str, list[int]] = {}
    for found in done:
        by_phrase.setdefault(found.phrase, []).append(found.finding)
    why = of(by_phrase.get("fails more", ()), "fails more", "fail more")
    if strict:
        told = [*of(by_phrase.get("too small to tell", ()), "is too small to tell",
                    "are too small to tell"),
                *of(tuple(left_out), "was not rechecked", "were not rechecked")]
        if told:
            why.append(f"{_and(told)}, which --strict does not pass")
    return "; ".join(why) or None


def _recheck_counted_ok(settings: Settings, ended: Sequence[tuple[int, int]], runs: int, *,
                        beside_old: bool) -> tuple[str, list[look.Row], dict[str, Any]]:
    """What a recheck says of the new runs the agent ended as ``failed`` that were counted as no
    failure, out of ``runs`` new ones: the end of its first line, its row, and its document's key;
    nothing where there is none. ``ended`` is how many ended so for each finding it ran, those with
    nothing to compare among them: of its reference, and of the new ones. Runs of the reference
    that ended so are not new. They keep the outcome they were stored with, so with the line set a
    recheck would hold them to another count than the new ones, and only a new hunt on the agent as
    it was counts both alike."""
    now = sum(new for _, new in ended)
    if not now:
        return "", [], {}
    before = 0 if beside_old else sum(held for held, _ in ended)
    then = "recheck again" if not before else (
        "hunt again with the agent as it was before the fix, then confirm and recheck, since "
        f"{look.fmt_count(before)} of {_n(runs, 'reference run')} ended so too")
    named = (("failed", now),)
    return (_not_failures(now, _n(runs, "new run")),
            [_counted_ok(settings, named, runs, what="hunt" if before else "recheck", then=then,
                         of="new run")],
            _counted_ok_data(named))


def _matters_most(done: Sequence[Any]) -> Any:
    """The finding whose report comes first: one that fails more, else one that fails less, so
    that the command is for a finding that changed where one did; else one that still fails, else
    one too small to tell, else any; of those alike, the one whose share rose most, then the
    first."""
    def place(one: Any) -> tuple[int, float, int]:
        first = (0 if one.phrase == "fails more" else 1 if one.phrase == "fails less"
                 else 2 if _still_fails(one) else 3 if one.phrase == "too small to tell" else 4)
        return first, one.rate_before - one.rate_now, one.finding

    return min(done, key=place)


def _recheck(call: _Call) -> int:
    from poisson_break.confirm import check_trace, planned_recheck, read_findings, recheck
    from poisson_break.hunt import HuntStopped

    args = call.args
    if args.fixed:
        return _fixed(call)
    for option, given in (("--except", args.excepted), ("--repeats", args.repeats)):
        if given is not None:
            raise look.Refused(f"{option} goes with --fixed")
    settings = _settings(call)
    hunt = _open(call, settings, name=_which(call, settings), existing=True)
    try:
        findings = read_findings(hunt)
    except _refusals() as wrong:
        raise _finding_refused(call, settings, hunt, wrong, _numbered(settings, hunt)) from None
    if not findings:
        raise look.Refused(f'the hunt "{hunt.name}" has no finding to recheck: confirm its '
                           "candidates first", nexts=(_ours(call.prog, "confirm"),))
    old = None
    if args.old is not None:
        old = _target(call, dataclasses.replace(
            settings, target=dataclasses.replace(settings.target, entry=str(args.old))))

    try:
        planned = planned_recheck(hunt, beside_old=old is not None)
    except _refusals() as wrong:
        nexts = _ours(call.prog, "findings", "--hunt", hunt.name)
        # none but what an earlier recheck made, as in a clone
        if old is None and all(arm.startswith("recheck-") for arm in hunt.stored()):
            nexts = _ours(call.prog, "recheck", "--fixed", *(["--yes"] if args.yes else []),
                          "--hunt", hunt.name, *(["--strict"] if args.strict else []))
        raise look.Refused(_one_line(wrong), nexts=(nexts,)) from None
    resume_words = ["recheck", "--hunt", hunt.name]
    if args.old is not None:
        resume_words += ["--old", str(args.old)]
    if args.check:
        resume_words.append("--check")
    if args.strict:
        resume_words.append("--strict")
    resume = _ours(call.prog, *resume_words)
    try:
        check_trace(hunt)  # no plan for what this Trace would refuse
    except _refusals() as wrong:
        raise look.Refused(_one_line(wrong), nexts=_after_refusal(wrong, resume)) from None
    findings, runs, number = planned.findings, planned.runs, planned.number
    # a finding with nothing to compare with: no run is made for it, and the plan and the result
    # name it with why, on a document too
    apart, named = _not_rechecked(planned.left_out)
    rows: list[look.Row | look.Line | look.Table] = [
        look.Row("findings", ", ".join(f"{finding.number} {finding.condition}"
                                       for finding in findings)), *apart]
    data: dict[str, Any] = {"dollars": None, "hunt": hunt.name,
                            "findings": [finding.number for finding in findings],
                            "runs": runs, "old": args.old, **named}
    if planned.goes_on:
        sentence = f"go on with recheck {look.fmt_count(number)} of {hunt.name}, as it was begun"
        rows.append(look.Row("left", _n(runs, "run")))
        data.update(recheck=number)
    else:
        sentence = (f"recheck {_n(len(findings), 'finding')} on the agent as it is now"
                    + (", beside the agent as it was" if old is not None else ""))
        rows.append(look.Row("runs", f"{look.fmt_count(runs)}: each finding over the cases and "
                                     "repeats of its reference run"
                                     + (", twice" if old is not None else "")))
    rows.append(look.Row("cap", _cap(settings, runs=False)))
    # a recheck runs the findings' own cases and repeats: the control only prices it, and one the
    # settings no longer ask for prices nothing
    summary = _control_summary(call, settings, hunt, "recheck") \
        if _control_is_as_made(hunt) and _control_complete(hunt) else None
    estimate, source = (_spend_estimate(settings, summary, runs) if summary is not None
                        else (_n(runs, "run"), "the plan's counts"))
    data["dollars"] = _spend_dollars(settings, summary, runs)
    if not _start(call, look.Plan(sentence, estimate=estimate, source=source, detail=tuple(rows),
                                  schema=_plan_schema("recheck"), data=data)):
        return EXIT_DONE

    try:
        bar, tell = _progress("recheck", runs)
        with bar:
            done = recheck(hunt, old=old, on_progress=tell)
    except HuntStopped as stop:
        raise _stopped(call, settings, hunt, stop, "recheck", resume) from None
    except KeyboardInterrupt:
        kept, arm = _recheck_kept(hunt, findings, number, old is not None)
        raise _interrupted(call, hunt, "recheck", resume, kept=kept, arm=arm) from None
    except _refusals() as wrong:
        raise look.Refused(_one_line(wrong), nexts=_after_refusal(wrong, resume)) from None

    # with those it ran and could not compare: no case has a counted run on both sides
    compared = {one.finding for one in done}
    apart, named = _not_rechecked(sorted(
        [*planned.left_out, *((finding, planned.nothing_shared(hunt, finding))
                              for finding in findings if finding.number not in compared)],
        key=lambda one: one[0].number))
    detail: list[look.Row | look.Line | look.Table] = []
    listed = []
    table = []
    # one count for all of them stands once, under the table, which is then narrow enough to be one
    needed = [one.repeats_needed for one in done if one.phrase == "too small to tell"]
    alike = needed[0] if len(done) > 1 and len(set(needed)) == 1 else None
    for one in done:
        numbers = f"{look.fmt_rate(one.rate_before)} before · {look.fmt_rate(one.rate_now)} now"
        if one.phrase == "too small to tell" and one.repeats_needed not in (None, alike):
            numbers += f" · {_n(one.repeats_needed, 'repeat')} would decide"
        table.append((str(one.finding), one.condition,
                      f"still fails, {one.phrase}" if _still_fails(one) else one.phrase, numbers))
        listed.append({"number": one.finding, "condition": one.condition, "phrase": one.phrase,
                       "rate_before": one.rate_before, "rate_now": one.rate_now,
                       "difference": one.difference, "lo": one.lo, "hi": one.hi, "p": one.p,
                       "adjusted_p": one.adjusted_p, "repeats_needed": one.repeats_needed,
                       "gap_days": None if one.gap_days is None else float(_days(one.gap_days)),
                       "before": one.before, "now": one.now, "trace": one.trace,
                       "no_outcome": list(one.no_outcome), "left_out": dict(one.left_out),
                       "landing_before": _plain(one.landing_before),
                       "landing_now": _plain(one.landing_now)})
    landed = tuple(row for one in done for row in _landed_pair(one))
    olds = None if old is None else {finding.number: planned.old_side(hunt, finding)
                                     for finding in findings}
    said, outcomes, counted_ok = _recheck_counted_ok(
        settings, [planned.ended_failed(hunt, finding) for finding in findings],
        sum(len(finding.cases) * finding.repeats for finding in findings),
        beside_old=old is not None)
    detail += [look.Table(("", "condition", "verdict", "rate"), tuple(table)), *outcomes]
    if alike is not None:
        detail.append(look.Line(f"{_n(alike, 'repeat')} would decide each finding too small to "
                                "tell"))
    detail += [look.Table(("", "when", "landed"), landed), *apart]
    short = [count for count in needed if count is not None]
    if short:
        # a finding is run as often as confirm ran it, so only another confirm stage gives it more
        most = max(short)
        detail.append(look.Row("repeats", f"to run each case {_n(most, 'time')}, set repeats = "
                                          f"{most} under [confirm] in break.toml, hunt and "
                                          "confirm again with the agent as it was before the fix, "
                                          "then recheck"))
    gaps = [one.gap_days for one in done if one.gap_days is not None]
    if gaps and old is None:
        detail.append(look.Row("gap", f"{_days(max(gaps))} days since the reference runs"))
    detail += _spent_rows(settings, hunt)
    why = _why_failed(done, [one["number"] for one in named.get("not_rechecked", ())],
                      strict=args.strict) if args.check else None
    code = EXIT_DONE if why is None else EXIT_CHECK
    if why is not None:
        detail.append(look.Row("check", f"failed, exit {code}: {why}"))
    more = sum(one.phrase == "fails more" for one in done)
    less = sum(one.phrase == "fails less" for one in done)
    of = f"of {_n(len(done), 'finding')} now"
    sentence = f"{'fails' if less == 1 else 'fail'} less"
    if more:
        sentence = (f"{look.fmt_count(more)} {of} {'fails' if more == 1 else 'fail'} more, "
                    f"{look.fmt_count(less)} {sentence}")
    else:
        sentence = f"{look.fmt_count(less)} {of} {sentence}"
    sentence += said
    # a document has the command behind every finding; a screen has room for the one to read first
    behind = done if args.json else [_matters_most(done)]
    data = {"hunt": hunt.name, "findings": listed, **named, "old": args.old,
            "check": bool(args.check), "strict": bool(args.strict), "passed": code == EXIT_DONE,
            "notes": _finding_notes(done, olds), **counted_ok,
            **_money_data(settings, hunt.budget())}
    _show_noted(look.Result("rechecked", sentence, detail=tuple(detail),
                            nexts=tuple(_trace_line(call, one.trace) for one in behind),
                            schema=_schema("recheck"), data=data))
    return code


def _held_hunt(call: _Call, settings: Settings) -> Any:
    """The hunt ``--fixed`` holds, as its folder has it: the one named with ``--hunt``, else the
    one hunt with a finding. Two of them are refused, since a line that held one alone would pass
    with a fix of the other taken out."""
    from poisson_break.fixed import numbers
    from poisson_break.hunt import HuntError, made_hunt, made_hunts

    name = call.args.hunt
    try:
        if name is not None:
            _refuse_a_rate(call, settings, name)
            _refuse_findings_alone(settings, name)
            made = made_hunt(settings, name)
        else:
            _refuse_findings_alone(settings)
            held = [one for one in made_hunts(settings) if numbers(one)]
            if len(held) > 1:
                named = [one.name for one in held]
                raise look.Refused(
                    f"{len(held)} hunts have findings, {_and(named)}, and --fixed holds one at a "
                    "time: give each hunt you want held its own line, with "
                    + _and([f"--hunt {one}" for one in named]))
            made = held[0] if held else made_hunt(settings, _which(call, settings))
    except HuntError as wrong:
        nexts = (_ours(call.prog, "hunt"),) if "no hunt named" in str(wrong) else ()
        raise look.Refused(_one_line(wrong), nexts=nexts) from None
    if not numbers(made):
        raise look.Refused(f'the hunt "{made.name}" has no finding to check')
    return made


def _excepted(given: str | None) -> list[int]:
    """The numbers ``--except`` was given, in order."""
    if given is None:
        return []
    words = [word.strip() for word in given.split(",")]
    with contextlib.suppress(ValueError):  # as int raises for a number too long to read
        numbers = sorted({int(word) for word in words})
        if all(word.isascii() and word.isdigit() for word in words) and numbers[0] >= 1:
            return numbers
    raise look.Refused("--except takes the numbers of findings with commas between, as in "
                       "--except 2,5")


def _open_held(call: _Call, settings: Settings, name: str) -> Any:
    """A hunt opened to hold its findings to the agent as it is now, which asks for no more of the
    hunt's cases than the findings have."""
    from poisson_break.hunt import open_held

    _refuse_a_rate(call, settings, name)
    _refuse_findings_alone(settings, name)
    cases, target = _cases(call, settings), _target(call, settings)
    try:
        return open_held(settings, target=target, cases=cases, name=name,
                         agent_version=call.agent_version)
    except _refusals() as wrong:
        raise look.Refused(_one_line(wrong), nexts=(_ours(call.prog, "doctor"),)) from None


def _finding_named(one: Any) -> str:
    return f"{one.number} {one.condition}".rstrip()


def _not_checked(findings: Iterable[Any], excepted: Collection[int]) -> list[look.Row]:
    """A row for each finding that cannot be checked, with why."""
    return [look.Row("not checked, excepted" if one.number in excepted else "not checked",
                     f"{_finding_named(one)}: {one.why}") for one in findings]


def _fixed_plan(settings: Settings, gate: Any) -> look.Plan:
    """What ``recheck --fixed`` is to run."""
    from poisson_break.hunt import control_measured

    held = [one for one in gate.findings if one.number not in gate.excepted]
    apart = [one for one in gate.findings if one.number in gate.excepted]
    rows: list[look.Row | look.Line | look.Table] = []
    for label, some in (("findings", held), ("excepted", apart)):
        if some:
            rows.append(look.Row(label, ", ".join(_finding_named(one) for one in some)))
    rows += _not_checked(gate.unchecked, gate.excepted)
    runs = look.fmt_count(gate.runs)
    if gate.findings:
        sizes = [look.fmt_count(size) for size in sorted({one.runs for one in gate.findings})]
        each = sizes[0] if len(sizes) == 1 else ", ".join(sizes[:-1]) + " or " + sizes[-1]
        runs += (f": {look.fmt_count(gate.clean_runs)} with no fault, and {each} with "
                 + ("the finding's fault" if len(gate.findings) == 1 else "each finding's fault"))
    rows += [look.Row("runs", runs), look.Row("cap", _cap(settings, runs=False))]
    listed = sorted(one.number for one in (*gate.findings, *gate.unchecked))
    count = len([number for number in listed if number not in gate.excepted])
    said = (f"check that {_n(count, 'finding')} {'stays' if count == 1 else 'stay'} fixed, on the "
            "agent as it is now" if count else
            f"run {_n(len(listed), 'finding')} on the agent as it is now, with none of them held")
    # for the estimate alone, so a folder with no control, or a damaged one, has none
    summary = control_measured(gate.hunt)
    estimate, source = (_spend_estimate(settings, summary, gate.runs) if summary is not None
                        else (_n(gate.runs, "run"), "the plan's counts"))
    return look.Plan(said, estimate=estimate, source=source, detail=tuple(rows),
                     schema=_plan_schema("fixed"),
                     data={"dollars": _spend_dollars(settings, summary, gate.runs),
                           "hunt": gate.hunt.name, "findings": listed,
                           "excepted": sorted(gate.excepted), "runs": gate.runs})


def _github_warning(text: str) -> str:
    """A line GitHub takes out of a job's log and shows with the run, as a warning. The text is
    escaped as GitHub reads it back, so that text of the user's own stays in this one line."""
    for sign, escaped in (("%", "%25"), ("\r", "%0D"), ("\n", "%0A")):
        text = text.replace(sign, escaped)
    return f"::warning::{text}\n"


def _fixed(call: _Call) -> int:
    """``recheck --fixed``: the findings held to being fixed, for CI."""
    from poisson_break.confirm import check_trace
    from poisson_break.fixed import plan_gate, run_gate
    from poisson_break.hunt import HuntStopped, failing

    args = call.args
    on_github = os.environ.get(_ON_GITHUB) == "true"  # before the agent, which could change it
    if args.old is not None:
        raise look.Refused("--fixed and --old answer two questions: --fixed runs the agent as it "
                           "is now with each fault and with none, --old compares it with another "
                           "agent. Give one of them")
    if args.repeats is not None and args.repeats < 1:
        raise look.Refused("--repeats is a whole number of 1 or more")
    excepted = _excepted(args.excepted)
    settings = _settings(call)
    made = _held_hunt(call, settings)
    _refuse_unknown(made, excepted)
    hunt = _open_held(call, settings, made.name)
    try:
        gate = plan_gate(hunt, made, counts=failing(settings, made.name), excepted=excepted,
                         repeats=args.repeats)
        check_trace(hunt)  # no plan for what this Trace would refuse
    except _refusals() as wrong:
        raise look.Refused(_one_line(wrong)) from None
    if not _start(call, _fixed_plan(settings, gate)):
        return EXIT_DONE

    def again(repeats: int | None) -> str:
        """This command with every option it was given, at ``repeats`` runs of a case."""
        words = ["recheck", "--fixed", *(["--yes"] if args.yes else [])]
        if args.hunt is not None:
            words += ["--hunt", args.hunt]
        if excepted:
            words += ["--except", ",".join(map(str, excepted))]
        if repeats is not None:
            words += ["--repeats", str(repeats)]
        return _ours(call.prog, *words, *(["--strict"] if args.strict else []))

    def stopped(why: str, reason: str, code: int) -> look.Stopped:
        return look.Stopped(look.Result(
            "stopped", f"{why}: nothing was checked, and the same command begins again",
            nexts=(again(args.repeats),), schema=_schema("fixed"),
            data={"hunt": made.name, "reason": reason}), code=code)

    bar, tell = _progress("recheck", gate.runs)
    ran = 0

    def told(done: int, total: int) -> None:
        nonlocal ran
        ran = done
        tell(done, total)

    try:
        with bar:
            out = run_gate(gate, strict=args.strict, on_progress=told)
    except HuntStopped as stop:
        raise stopped(_one_line(stop), stop.reason, EXIT_STOPPED) from None
    except KeyboardInterrupt:
        raise stopped(f"interrupted after {_n(ran, 'run')}", "interrupted",
                      EXIT_INTERRUPTED) from None
    except _refusals() as wrong:
        raise look.Refused(_one_line(wrong)) from None
    for line in out.notes:
        look.note(line)
    if on_github:
        # the note is in the log of a green build, which nobody opens; on stderr, as --json needs
        for one in out.findings:
            if one.can_come_off:
                look.err(_github_warning(
                    f"{call.prog}: take {one.number} off --except: finding {one.number} "
                    f"({one.condition}) no longer breaks the agent"))
    look.show(_fixed_result(call, gate, out, excepted, again))
    return EXIT_DONE if out.passed else EXIT_CHECK


def _refuse_unknown(made: Any, excepted: Sequence[int]) -> None:
    """Refuse an ``--except`` that names a finding the hunt never had."""
    from poisson_break.fixed import numbers

    held = numbers(made)
    for number in excepted:
        if number not in held:
            raise look.Refused(f"--except {number} names no finding of {made.name}, which has "
                               + _and([str(one) for one in held]))


def _fixed_result(call: _Call, gate: Any, out: Any, excepted: Sequence[int],
                  again: Callable[[int | None], str]) -> look.Result:
    """What ``recheck --fixed`` says of every finding, and the one thing to do next."""
    from poisson_break.confirm import case_replayed
    from poisson_break.fixed import BREAKS, SMALL, UNCHECKED

    table = tuple(
        (str(one.number), one.condition, f"{one.verdict}, excepted" if one.excepted
         else one.verdict, f"{look.fmt_count(one.failed)} of {look.fmt_count(one.counted)}",
         f"{look.fmt_count(one.failed_clean)} of {look.fmt_count(one.counted_clean)}")
        for one in out.findings if one.counted is not None)
    detail: list[look.Row | look.Line | look.Table] = []
    if table:
        detail.append(look.Table(("", "condition", "verdict", "failed with the fault",
                                  "failed without"), table))
    detail += _not_checked([one for one in out.findings if one.verdict == UNCHECKED],
                           gate.excepted)
    detail += [look.Row("renamed?", way_out) for way_out in dict.fromkeys(
        one.renamed for one in out.held) if way_out is not None]
    breaks = [one for one in out.held if one.verdict == BREAKS]
    if breaks:
        every = ",".join(map(str, sorted({*excepted, *(one.number for one in breaks)})))
        detail.append(look.Row("never fixed?", f"--except {every} passes " + (
            "it until it is" if len(breaks) == 1 else "them until they are")))
    unlanded = [one.number for one in out.held if one.unlanded]
    nexts: tuple[str, ...] = ()
    if breaks:
        first = breaks[0]
        words = ["replay", str(first.number), "--hunt", gate.hunt.name]
        taken = case_replayed(gate.hunt, first.number)
        if taken is not None and taken not in first.failing and first.worst is not None:
            # the case it takes by itself went well here, and would show nothing
            words += ["--case", first.worst]
        nexts = (_ours(call.prog, *words),)
    elif any(one.out_of_reach for one in out.held):
        nexts = (_ours(call.prog, "doctor", "--run"),)
    elif any(one.verdict == SMALL for one in out.held):
        nexts = (again(2 * gate.repeats),)
    elif call.args.strict and unlanded:
        # the calls the agent makes now, and that none of them is the one the fault is for
        nexts = (_ours(call.prog, "replay", str(unlanded[0]), "--hunt", gate.hunt.name),)
    return look.Result(
        "passed" if out.passed else "failed", out.sentence, detail=tuple(detail), nexts=nexts,
        schema=_schema("fixed"),
        data={"hunt": gate.hunt.name, "passed": out.passed, "strict": bool(call.args.strict),
              "excepted": list(excepted),
              "clean": {"failed": out.failed_clean, "counted": out.counted_clean},
              "notes": list(out.notes),
              "findings": [{"number": one.number, "condition": one.condition,
                            "verdict": one.verdict, "excepted": one.excepted, "why": one.why,
                            "failed": one.failed, "counted": one.counted,
                            "failed_clean": one.failed_clean, "counted_clean": one.counted_clean,
                            "landed": one.landed, "p": one.p, "adjusted_p": one.adjusted_p,
                            "run": one.run, "trace": one.trace} for one in out.findings]})


# ---------------------------------------------------------------------------
# doctor
# ---------------------------------------------------------------------------


def _and(words: Sequence[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def _reached_data(target: object) -> list[dict[str, Any]]:
    """How the rollout way in reached each tool, in the shape ``hunt.json`` holds it and with the
    key of each place in a dictionary, which that file leaves out, read from the target's public
    ``reached``; empty for a way in of another kind."""
    from poisson_break.hunt import RolloutTarget

    if not isinstance(target, RolloutTarget):
        return []
    return [{"tool": one.tool, "how": one.how, "at": one.at, "places": list(one.places),
             "held_elsewhere": None if one.held_elsewhere is None else [
                 {"kind": held.kind, "where": held.where} for held in one.held_elsewhere]}
            for one in target.reached]


def _reached_rows(reached: Sequence[Mapping[str, Any]]) -> list[look.Row]:
    """The ``reached`` row of a ``ready``: a line for each tool that is not ``off``, saying how
    Break reaches it, and for a tool wrapped at load the modules it was wrapped in, the one its
    line names first."""
    width = max((len(one["tool"]) for one in reached), default=0)
    rows: list[look.Row] = []
    for one in reached:
        if one["how"] == "at load":
            modules = [one["at"].partition(":")[0]]
            modules += [module for module in dict.fromkeys(place.partition(":")[0]
                                                           for place in one["places"])
                        if module not in modules]
            how = f"wrapped at load, in {_and(modules)}"
        elif one["how"] == "wrap":
            how = "by a wrap line in your code"
        else:
            how = "not seen"
        rows.append(look.Row("" if rows else "reached", f"{one['tool'].ljust(width)}  {how}"))
    return rows


def _reached_notes(reached: Sequence[Mapping[str, Any]]) -> list[str]:
    """What ``doctor`` says of the tools Break does not reach, or not wholly: one note for each
    tool that something Break cannot replace also holds, one for each tool nothing was seen to
    reach, and one where what else holds the tools could not be checked."""
    from poisson_break.hunt import held_by

    notes = []
    for one in reached:
        held = [held_by(part["kind"], part["where"]) for part in one["held_elsewhere"] or ()]
        if held:
            it = "it" if len(held) == 1 else "them"
            notes.append(f"{one['tool']} is also held by {_and(held)}, which Break cannot "
                         f"replace. A call through {it} does not pass through Break. A wrap line "
                         f"where {one['tool']} is defined reaches {it}.")
    unchecked = [one["tool"] for one in reached
                 if one["how"] == "at load" and one["held_elsewhere"] is None]
    if unchecked:
        notes.append(f"this Python cannot list what refers to a function, so Break did not "
                     f"check what else holds {_and(unchecked)}: a call through a closure, a "
                     "partial or an attribute of an object does not pass through Break")
    for one in reached:
        if one["how"] == "not seen":
            notes.append(f"{one['tool']} has no wrap line that ran while loading and no  at  in "
                         f"{SETTINGS_FILE}; Break reaches it only if your code wraps it later")
    return notes


def _trace_note() -> tuple[str | None, str | None]:
    """The version of the Trace installed beside Break, or ``None`` with no Trace, and the note
    ``doctor`` gives when ``confirm`` and ``recheck`` would refuse that Trace for its version,
    or ``None`` when they would take it."""
    from poisson_break.confirm import TRACE_VERSION, trace_installed

    found, taken = trace_installed()
    if taken:
        return found, None
    has = "no Trace is installed here" if found is None else f"the Trace installed here is {found}"
    note = (f"confirm and recheck need Poisson Trace {TRACE_VERSION} or later, and {has}; "
            "the other commands, hunt among them, do not use it")
    return found, note


def _doctor(call: _Call) -> int:
    from poisson_break.hunt import (
        check_changes,
        check_loads,
        check_tool_names,
        check_vary,
        new_rate,
        run_once,
    )
    from poisson_break.search import load_strategy

    args = call.args
    path = Path(SETTINGS_FILE)
    # on every result, ready or not: hunt needs no Trace, so this is a note and never a problem
    trace, trace_note = _trace_note()

    def problem(sentence: str, nexts: Sequence[str], detail: Sequence[look.Row] = (),
                **data: Any) -> int:
        # one shape for every problem: each key null or empty where it does not apply
        held = {"key": None, "line": None, "unclassed": [], "run": None, **data}
        if trace_note is not None:
            look.note(trace_note)
        look.show(look.Result("not ready", sentence, detail=tuple(detail), nexts=tuple(nexts),
                              schema=_schema("doctor"),
                              data={"settings": SETTINGS_FILE, **held, "trace": trace}))
        return EXIT_CHECK

    try:
        settings = load(path)
        cases = read_cases(Path(settings.target.cases))
    except SettingsError as wrong:
        verb = "doctor" if path.exists() else "init"
        return problem(_one_line(wrong), (_ours(call.prog, verb),),
                       key=wrong.key, line=wrong.line)
    again = (_ours(call.prog, "doctor"),)
    try:
        target = _target(call, settings)
    except look.Refused as refused:
        return problem(refused.sentence, again)
    try:
        load_strategy(settings.search.strategy)
        check_registered(settings.vary.tools)
        capabilities = target.capabilities()
        check_vary(settings, capabilities, kind=getattr(target, "kind", None))
        check_tool_names(settings)
        check_loads(settings, capabilities)
        check_changes(settings, capabilities)
    except NeedsAdapter as wrong:
        return problem(_one_line(wrong), _cannot_nexts(call, settings, cases, wrong))
    except _refusals() as wrong:
        return problem(_one_line(wrong), again)
    try:
        plan_hunt(settings, cases=len(cases))
    except SettingsError as wrong:
        return problem(_one_line(wrong), again, key=wrong.key, line=wrong.line)
    mix = None
    if settings.rate.mix is not None or settings.rate.draws is not None:
        try:
            mix = new_rate(settings, target=target, cases=cases).mix
        except _refusals() as wrong:
            return problem(_one_line(wrong), again)
    tools = [tool.name for tool in target.tools()]
    reached = _reached_data(target)
    detail: list[look.Row | look.Line | look.Table] = [
        look.Row("tools", ", ".join(tools) or "none"), *_reached_rows(reached)]
    if mix is not None:
        detail.append(look.Row("mix", _mix_text(mix)))
    data: dict[str, Any] = {"settings": SETTINGS_FILE, "target": settings.target.entry,
                            "kind": settings.target.kind, "tools": tools,
                            "cases": len(cases), "run": None, "reached": reached,
                            "trace": trace}
    sentence = (f"{settings.target.entry} loads, with {_n(len(tools), 'tool')} and "
                f"{_n(len(cases), 'case')}")
    if args.run and look.ask("run the first case once, with no change?", False):
        first = cases[0]
        try:
            row = run_once(settings, target=target, case=first)
        except ToolRefused as refused:
            return problem(_one_line(refused),
                           (_classing_line(call, settings, cases, [refused.tool]),),
                           unclassed=[refused.tool])
        made = {"case": row.case, "outcome": row.outcome, "kind": row.kind}
        error = [] if row.error is None else [look.Row("error", row.error)]
        if error:
            made["error"] = row.error
        if row.kind == "crashed":
            # with nothing changed: a hunt would set the case aside, or have none left to search
            look.note(REAL)
            return problem(f"{settings.target.entry} crashed on its first case, {row.case}, with "
                           "nothing changed", (_ours(call.prog, "doctor", "--run"),), error,
                           **{**data, "run": made})
        if row.outcome == "failed":
            sentence += f", and failed its first case, {row.case}, with nothing changed"
        said = f"{row.case}: {row.outcome}" + (f" ({row.kind})" if row.kind else "")
        detail += [look.Row("run", said), *error]
        data["run"] = made
        if row.outcome == "ok" and row.reported == "failed":
            sentence += (f', and its first case, {row.case}, ended "failed" with nothing changed, '
                         "which is counted as no failure")
            named = ((row.reported, 1),)
            detail.append(_counted_ok(settings, named, 1, then="then hunt"))
            detail.append(look.Row(
                "in CI", "recheck --fixed counts it as a failure, listed or not: a finding with a "
                "case that always ends so is not checked, and the build is red"))
            data.update(_counted_ok_data(named))
    look.note(REAL)
    for note in _reached_notes(reached):
        look.note(note)
    if trace_note is not None:
        look.note(trace_note)
    look.show(look.Result("ready", sentence, detail=tuple(detail),
                          nexts=(_ours(call.prog, "hunt"),), schema=_schema("doctor"), data=data))
    return EXIT_DONE


# ---------------------------------------------------------------------------
# rate
# ---------------------------------------------------------------------------

#: How a rate that is on disk ended, as the note about earlier ones says it.
_ENDED = {"finished": "gave a rate", "no_rate": "gave none", "unfinished": "was not finished"}


def _measure(call: _Call) -> int:
    """``rate``: finish or show the rate made last, or the one named; with none there, or with
    ``--again`` once the last has ended, make one."""
    from poisson_break.hunt import (
        HuntError,
        HuntStopped,
        cannot_go_on,
        close_command,
        faults_from_outside,
        latest_rate,
        new_rate,
        open_rate,
        passed_over,
        rate_stopped,
        read_rate,
        run_rate,
    )

    args = call.args
    if args.hunt is not None and args.again:
        raise look.Usage("give --hunt to finish or show one rate, or --again to make a new one, "
                         "not both", nexts=(_ours(call.prog, "rate", "--help"),))
    settings = _settings(call)
    doctor, again = _ours(call.prog, "doctor"), _ours(call.prog, "rate", "--again")
    notes: list[str] = []

    def tell(sentence: str) -> None:
        look.note(sentence)
        notes.append(sentence)

    rate: Any = None
    name = args.hunt
    try:
        if name is None:
            name = latest_rate(settings)
            over = passed_over(settings, name) if name is not None and not args.again else None
            if over is not None:
                tell(f"{over}, so this is {name}, the latest rate that can be read")
        if name is not None:
            rate = read_rate(settings, name)
    except HuntError as wrong:
        if not args.again:
            raise look.Refused(_one_line(wrong), nexts=(
                again if args.hunt is None else _ours(call.prog, "rate"),)) from None
        tell(f"{_one_line(wrong)}, so it is left as it is")

    def tell_outside(mix: Mapping[str, Any]) -> None:
        outside = faults_from_outside(mix)
        if outside:
            tell(f"this mix names faults Break does not own ({', '.join(outside)}): its id does "
                 "not say what they do")

    if rate is not None and rate.state != "unfinished" and not args.again:
        # shown from what its folder holds: neither the agent nor the settings' mix is needed
        _tell_since(call, settings, rate, tell)
        tell_outside(rate.mix)
        if not args.dry_run:
            close_command(rate.folder, "rate")
        return _show_rate(call, settings, rate, tell, notes)
    target = _target(call, settings)
    try:
        if rate is not None and rate.state == "unfinished":
            why = cannot_go_on(rate, settings, target=target, cases=_cases(call, settings))
            if args.again and why is None:
                raise look.Refused(f"{name} is not finished ({rate.made} of {rate.draws} draws)",
                                   nexts=(_ours(call.prog, "rate", "--hunt", rate.name),))
            if args.again:
                tell(f"{name} was left at {rate.made} of {rate.draws} draws: {why}.")
            elif why is not None:
                raise look.Refused(f"{name} cannot go on: {why}", nexts=(again,))
        hunt: Any = None
        if rate is None or args.again:
            rate = new_rate(settings, target=target, cases=_cases(call, settings))
        else:
            _tell_moved(settings, target, rate, tell)
            # opened before its plan, which says what is left of its cap: opening writes nothing
            hunt = open_rate(settings, target=target, cases=_cases(call, settings),
                             name=rate.name, agent_version=call.agent_version)
    except _refusals() as wrong:
        raise look.Refused(_one_line(wrong), nexts=(doctor,)) from None
    tell_outside(rate.mix)

    go_on = _ours(call.prog, "rate", "--hunt", rate.name)
    left = rate.draws - rate.made
    if left or args.dry_run:
        if not _start(call, _rate_plan(settings, rate, hunt, left)):
            return EXIT_DONE
    stopped: tuple[str, int, tuple[str, ...]]
    try:
        if hunt is None:
            hunt = open_rate(settings, target=target, cases=_cases(call, settings),
                             agent_version=call.agent_version)
        bar, moved = _progress("rate", rate.draws)
        with bar:
            rate = run_rate(hunt, on_progress=moved)
        return _show_rate(call, settings, rate, tell, notes)
    except HuntStopped as stop:
        tools = _unclassed(stop)
        go_on = _raised(call, stop, go_on)
        stopped = (_one_line(stop), EXIT_STOPPED,
                   (_classing_line(call, settings, hunt.cases, tools),) if tools else ())
    except KeyboardInterrupt:
        if hunt is None:  # stopped while it was being made: nothing was run
            raise
        kept = hunt.stored().get("rate", 0)
        stopped = (rate_stopped(hunt.name, kept, rate.draws, "interrupted"), EXIT_INTERRUPTED, ())
    except _refusals() as wrong:
        raise look.Refused(_one_line(wrong), nexts=(
            _or_new_hunt(call.prog, wrong, doctor) if hunt is None
            else (_ours(call.prog, "rate", "--hunt", hunt.name),))) from None
    sentence, code, first = stopped
    rate = read_rate(settings, hunt.name)
    earlier = _tell_earlier(settings, rate, tell)
    raise look.Stopped(look.Result(
        "stopped", sentence, nexts=(*first, go_on),
        schema=_schema("rate"), data=_rate_data(settings, rate, earlier, notes)), code=code)


def _tell_moved(settings: Settings, target: Any, rate: Any, tell: Callable[[str], None]) -> None:
    """Say where the settings now give another mix or another number of draws than a rate that is
    being finished, or name a mix that cannot be read: the rate keeps its own."""
    from poisson_break.hunt import MixError, mix_in_force

    own = f"the mix {rate.mix['id'][:12]}, {rate.draws} draws"
    try:
        now = mix_in_force(settings, target)
    except MixError:
        tell(f"the mix {SETTINGS_FILE} names cannot be read. {rate.name} keeps its own: {own}.")
        return
    if (now is not None and now["id"] == rate.mix["id"]
            and (settings.rate.draws or DEFAULT_DRAWS) == rate.draws):
        return
    tell(f"{SETTINGS_FILE} now gives another mix or another number of draws. {rate.name} is "
         f"finishing under its own: {own}.")


def _tell_since(call: _Call, settings: Settings, rate: Any, tell: Callable[[str], None]) -> None:
    """For a rate that has ended: say where the settings now give another mix or another number of
    draws than it ran under, as far as Break can tell. Where the agent or the settings as they are
    now cannot be loaded it cannot tell, and says nothing. ``rate --again`` is named only where it
    would make a rate."""
    from poisson_break.hunt import MixError, mix_in_force, new_rate

    own = f"the mix {rate.mix['id'][:12]}, {rate.draws} draws"
    cannot: tuple[type[Exception], ...] = (look.Refused, *_refusals())
    try:
        target = _target(call, settings)
        now = mix_in_force(settings, target)
    except MixError:
        tell(f"the mix {SETTINGS_FILE} names cannot be read. {rate.name} keeps its own: {own}.")
        return
    except cannot:
        return
    if now is None:
        tell(f"{SETTINGS_FILE} now lets Break change nothing, so it gives no mix. {rate.name} ran "
             f"under its own: {own}.")
        return
    if now["id"] == rate.mix["id"] and (settings.rate.draws or DEFAULT_DRAWS) == rate.draws:
        return
    moved = (f"{SETTINGS_FILE} now gives another mix or another number of draws than {rate.name} "
             f"ran under ({own}).")
    try:
        new_rate(settings, target=target, cases=_cases(call, settings))
    except cannot:
        tell(moved)
        return
    tell(f"{moved} For a rate under the settings as they are now: "
         f"{_ours(call.prog, 'rate', '--again')}")


def _tell_earlier(settings: Settings, rate: Any, tell: Callable[[str], None]
                  ) -> list[dict[str, str]]:
    """Say how each earlier rate of the same target ended, so that several tries to get one number
    show beside the number; and hand them back as the document lists them."""
    from poisson_break.hunt import earlier_rates

    earlier = earlier_rates(settings, rate)
    if earlier:
        ended = ", ".join(f"{name} {_ENDED[state]}" for name, state in earlier)
        tell(f"{_whole(len(earlier), 'earlier rate')} of this target "
             f"{'is' if len(earlier) == 1 else 'are'} on disk: {ended}.")
    return [{"hunt": name, "state": state} for name, state in earlier]


def _whole(count: int, noun: str) -> str:
    """A count and its noun as a rate's lines write them: the digits with nothing between them, as
    in the sentence the lines stand under."""
    return f"{count} {noun if count == 1 else noun + 's'}"


def _rate_plan(settings: Settings, rate: Any, hunt: Any, left: int) -> look.Plan:
    """The plan of a rate: of a new one, or, with its ``hunt`` open, of what is left of one."""
    from poisson_break.hunt import control_cost

    fresh = hunt is None
    target = rate.name.rpartition("-rate-")[0]
    rows: list[look.Row | look.Line | look.Table] = [
        look.Row("mix", _mix_text(rate.mix)),
        look.Row("draws", f"{rate.draws}, each one case of {rate.cases} and one condition from the "
                          "mix, run once"),
        look.Row("target", f"{settings.target.entry} ({settings.target.kind})"),
        look.Row("tools", _tools_text(settings)),
        look.Row("needs", "every run to start clean: no memory or data carried from one run to the "
                          "next"),
        look.Row("cap", _cap(settings, runs=False)),
    ]
    cost = control_cost(settings)
    dollars: float | None = None
    estimate, source = _whole(left, "run"), "the plan's counts"
    if cost is not None:
        measured, each = cost
        dollars = left * each
        estimate = f"about {look.fmt_dollars(dollars)}"
        source = f"{measured}'s control stage, {look.fmt_dollars(each)} a run"
        spent = 0.0 if fresh else hunt.budget().dollars_spent or 0.0
        if settings.limits.dollars is not None and spent + dollars > settings.limits.dollars:
            rows.append(look.Line("the estimate is above the cap: the rate would stop before its "
                                  "last draw, and give no rate until it is finished"))
    hours = settings.limits.hours
    return look.Plan(
        f"a rate of {target} under {rate.under}, {rate.draws} draws" if fresh else
        f"finish {rate.name}: {left} of {rate.draws} draws left",
        estimate=estimate, source=source, detail=tuple(rows), schema=_plan_schema("rate"),
        data={"dollars": dollars, "hunt": rate.name, "number": rate.number,
              "distribution": _mix_data(rate.mix), "draws": rate.draws, "left": left,
              "cases": rate.cases,
              "cap": {"dollars": settings.limits.dollars,
                      "hours": hours if hours != float("inf") else None}})


def _clean_weight(mix: Mapping[str, Any]) -> tuple[int, int] | None:
    """The weight a mix gives "no change", and its total; ``None`` where it holds none."""
    return next(((int(one["weight"]), int(mix["total"])) for one in mix["entries"]
                 if not one["condition"]), None)


def _mix_text(mix: Mapping[str, Any]) -> str:
    """A mix as a plan and ``doctor`` show it: how many conditions, and how often nothing is
    changed. Break's own is called what it is."""
    count, clean = len(mix["entries"]), _clean_weight(mix)
    if mix["kind"] == "default":
        return (f'Break\'s own: equal weights on {_whole(count, "single change")}, no "no change". '
                "A stress mix, not your traffic")
    held = f"{mix['file']}, {_whole(count, 'condition')}"
    if clean is None:
        return f'{held}, no "no change"'
    weight, total = clean
    tenths = (2000 * weight + total) // (2 * total)
    share = ("under 0.1%" if not tenths else "over 99.9%" if tenths == 1000 and weight < total
             else f"{tenths // 10}.{tenths % 10}%")
    return f'{held}, "no change" {share}'


def _mix_data(mix: Mapping[str, Any]) -> dict[str, Any]:
    clean = _clean_weight(mix)
    return {"id": mix["id"], "kind": mix["kind"], "name": mix["name"], "file": mix["file"],
            "conditions": len(mix["entries"]),
            "no_change": None if clean is None else f"{clean[0]}/{clean[1]}"}


def _rate_spent(settings: Settings, rate: Any) -> Any:
    """What a rate's stored runs have cost, or ``None`` where the settings hold no prices."""
    from poisson_break.hunt import HuntError, rate_spent

    try:
        return rate_spent(settings, rate) if _priced(settings) else None
    except HuntError:  # the result is in the rate's own file: rows that cannot be read hide no rate
        return None


def _rate_data(settings: Settings, rate: Any, earlier: list[dict[str, str]],
               notes: list[str]) -> dict[str, Any]:
    spent = _rate_spent(settings, rate)
    money = {} if spent is None else _money_data(settings, spent)
    return {"hunt": rate.name, "number": rate.number, "distribution": _mix_data(rate.mix),
            "state": rate.state, "result": None if rate.result is None else dict(rate.result),
            "earlier": earlier, "notes": list(notes), **money,
            **_counted_ok_data(rate.outcomes_counted_ok)}


def _show_rate(call: _Call, settings: Settings, rate: Any, tell: Callable[[str], None],
               notes: list[str]) -> int:
    """A rate that has ended, from what its file holds: the same whether it ended just now or
    earlier. Exit 0 with a rate, and 3 with none."""
    given = rate.state == "finished"
    earlier = _tell_earlier(settings, rate, tell)
    look.show(look.Result(
        "measured" if given else "no rate", rate.result["sentence"],
        detail=_rate_rows(rate, settings),
        nexts=(_after_rate(call, settings, rate.result["failed"]) if given
               else (_ours(call.prog, "rate", "--again"),)), schema=_schema("rate"),
        data=_rate_data(settings, rate, earlier, notes)))
    return EXIT_DONE if given else EXIT_STOPPED


def _after_rate(call: _Call, settings: Settings, failed: int) -> tuple[str, ...]:
    """What to do with a rate: where runs failed, the findings to mend, or a hunt for them; where
    none did, whether the findings stay fixed. Nothing where a hunt has looked and found none."""
    from poisson_break.hunt import latest_hunt

    name = latest_hunt(settings)
    if name is not None and _finding_numbers(Path(settings.output.folder) / name):
        return (_ours(call.prog, "findings") if failed else
                _ours(call.prog, "recheck", "--fixed", "--hunt", name),)
    return (_ours(call.prog, "hunt"),) if failed or name is None else ()


def _rate_rows(rate: Any, settings: Settings) -> tuple[look.Row | look.Line, ...]:
    """The counts under a rate's sentence, by what was drawn, what its runs cost where the settings
    hold prices, and what the rate holds for. Every count but ``not counted`` and ``spent`` is of
    runs that were counted, and none is given as a share."""
    counts = rate.result["counts"]
    clean, changed = counts["no_change"], counts["changed"]
    rows: list[look.Row | look.Line] = [
        look.Row('drawn "no change"', 'none: this mix has no "no change"' if clean is None else
                 f"{_whole(clean['runs'], 'run')}, {clean['failed']} failed")]
    said = "none"
    if changed["runs"]:
        said = (f"{_whole(changed['runs'], 'run')}, {changed['failed']} failed; the change landed "
                f"in {changed['landed']}, and {changed['landed_failed']} of those failed")
        if changed["given"] is not None:
            said += f"; Break's changed answer was given in {changed['given']}"
    rows.append(look.Row("drawn a change", said))
    for one in counts["several"]:
        each = [f"{change} {'landed ' if not at else ''}in {landed}" for at, (change, landed) in
                enumerate(zip(_pieces(one["condition"]), one["landed"], strict=True))]
        rows.append(look.Line(f"  {one['condition']}  {_whole(one['runs'], 'run')}: "
                              + ", ".join(each)))
    if counts["kinds"]:
        rows.append(look.Row("failures", ", ".join(
            f"{kind} {count}" for kind, count in counts["kinds"].items())))
    made = changed["runs"] + (clean or {"runs": 0})["runs"] + rate.result["not_counted"]
    if rate.outcomes_counted_ok:
        rows.append(_counted_ok(settings, rate.outcomes_counted_ok, made, what="rate",
                                then="ask for a new rate with --again"))
    if rate.result["not_counted"]:
        rows.append(look.Row("not counted", f"{_whole(rate.result['not_counted'], 'run')}: Break, "
                                            "a stand-in or your check failed in them"))
    spent = _rate_spent(settings, rate)
    if spent is not None:
        rows.append(look.Row("spent", _n(made, "run") + _spent_text(settings, spent)))
    if rate.state == "finished":
        rows.append(look.Line("The range is Prove's Wilson interval. It holds for this mix and "
                              "this case file, with each run starting clean."))
    if rate.mix["kind"] == "default":
        changes = len(rate.mix["entries"])
        each_one = ("the 1 change it holds is in every run" if changes == 1 else
                    f"each of the {changes} changes is equally likely here")
        rows += [
            look.Line(f'This is not a failure rate for your users: {each_one}, and "no change" '
                      "never happens."),
            look.Line(f"The mix follows {SETTINGS_FILE}: list another tool or allow another call "
                      "number and it is another mix with another id."),
            look.Line("To get a rate for your traffic, declare your mix: [rate] mix in "
                      f"{SETTINGS_FILE}."),
        ]
    return tuple(rows)


# ---------------------------------------------------------------------------
# catalog
# ---------------------------------------------------------------------------


LABELS_FILE = "labels.toml"


def _labels() -> list[dict[str, str]]:
    """The labels table the package carries, read where it is installed: one row a label, in
    the table's order."""
    import tomllib

    with (Path(__file__).resolve().parent / LABELS_FILE).open("rb") as held:
        rows = tomllib.load(held).get("label", [])
    return [dict(row) for row in rows]


def _catalog(call: _Call) -> int:
    rows = []
    listed: list[dict[str, Any]] = []
    with_labels = bool(call.args.labels)
    table = _labels() if with_labels else []
    for entry in CATALOG:
        what = entry.description + (" (needs an adapter: a way in that can make it)"
                                    if entry.needs_adapter else "")
        change = f"{entry.surface}:{entry.name}"
        mine = [row for row in table if row.get("change") == change]
        if mine:
            what += " [" + ", ".join(row["id"] for row in mine) + "]"
        rows.append(look.Row(change, what))
        listed.append({"surface": entry.surface, "name": entry.name,
                       "description": entry.description, "needs_adapter": entry.needs_adapter})
        if with_labels:
            listed[-1]["labels"] = [{key: value for key, value in row.items() if key != "change"}
                                    for row in mine]
    look.show(look.Result("ok", f"{_n(len(rows), 'change')} Break knows",
                          detail=tuple(rows), schema=_schema("catalog"),
                          data={"changes": listed}))
    return EXIT_DONE


# ---------------------------------------------------------------------------
# init
# ---------------------------------------------------------------------------


def _dest(flag: str) -> str:
    return flag.lstrip("-").replace("-", "_")


class _Dialogue:
    """``init``'s questions, asked through the look, or answered by their flags and defaults.

    ``init`` asks only what Break cannot find out for itself: where the agent is, where the
    cases are, and for each tool whether calling it changes anything. Every other setting takes
    its default without a question, and its flag still sets it. A question is skipped when its
    flag was given. Under ``--yes`` each takes its own default and nothing is asked; a question
    that cannot be asked otherwise (no terminal) is the look's refusal. The answers are gathered
    as the words of the one ``init`` command that writes the same file, and the settings module
    reads them."""

    def __init__(self, call: _Call) -> None:
        self.call = call
        self.yes = bool(call.args.yes)
        self.given: dict[str, list[str]] = {}
        for flag in INIT_FLAGS:
            value = getattr(call.args, _dest(flag), None)
            if value is not None:
                self.given[flag] = list(value) if isinstance(value, list) else [str(value)]
        self.words: list[str] = []

    def put(self, flag: str, *values: str) -> None:
        for value in values:
            self.words += [flag, value]

    def ask(self, question: str, default: str) -> str:
        return default if self.yes else look.ask(question, default)

    def ask_yes_no(self, question: str, default: bool) -> bool:
        return default if self.yes else look.ask(question, default)

    def run(self) -> tuple[Settings, bool, str]:
        """Ask what is not given, in the file's order, and hand back the settings the answers
        read as, whether a case has turns, and the kind."""
        kind = self.given["--kind"][0] if "--kind" in self.given else _DEFAULT_KIND
        self.put("--kind", kind)
        entry = self.entry()
        cases_file = self.cases_file()
        self.tools(kind, entry)
        turns = self.has_turns(cases_file)
        self.may_change(kind, turns)
        for flag, values in self.given.items():
            if flag not in self.words:
                self.put(flag, *values)
        from poisson_break.hunt import HuntError, check_tool_names

        try:
            settings = settings_from_init_args(self.words)
            check_tool_names(settings, kind=kind)
        except (SettingsError, HuntError) as wrong:
            raise look.Usage(_one_line(wrong),
                             nexts=(_ours(self.call.prog, "init", "--help"),)) from None
        return settings, turns, kind

    # --- where the agent is

    def entry(self) -> str:
        if "--entry" in self.given:
            entry = self.given["--entry"][0]
        else:
            if self.yes or not look_can_ask():
                raise look.Refused(
                    "init cannot ask where the agent is: give it with --entry, as module:name",
                    nexts=(_ours(self.call.prog, *self.call.own_words, "--entry",
                                    _ENTRY_PLACEHOLDER),))
            entry = self.import_path("Where is your agent? Its module and its name, as "
                                     "module:name", "agent", empty_is_none=False)
        self.put("--entry", entry)
        return entry

    def import_path(self, question: str, what: str, *, empty_is_none: bool) -> str:
        """An import path asked until it is one: written ``module:name``, and its module there
        to import from this folder. Each answer that is not says why in one ``note:`` line. With
        ``empty_is_none`` an empty answer is taken, and means none."""
        import importlib.util

        if "" not in sys.path:
            sys.path.insert(0, "")
        while True:
            answer = look.ask(question, "")
            module, colon, attribute = answer.partition(":")
            if not answer:
                if empty_is_none:
                    return ""
                look.note(f"no {what} was named: write it as module:name")
                continue
            if not colon or not module or not attribute:
                look.note(f'"{answer}" is not written module:name')
                continue
            try:
                found = importlib.util.find_spec(module) is not None
            except (ImportError, ValueError, AttributeError):
                found = False
            if not found:
                look.note(f'"{answer}" cannot be imported: there is no module "{module}" on the '
                          "import path from this folder")
                continue
            return answer

    # --- where the cases are

    def cases_file(self) -> str:
        if "--cases" in self.given:
            cases_file = self.given["--cases"][0]
        else:
            cases_file = self.ask("Where are your test cases? A file of JSON lines", "cases.jsonl")
            if not Path(cases_file).exists() and self.ask_yes_no(
                    "There is no such file. Write a starter file of three cases to edit?", False):
                Path(cases_file).write_text(
                    "".join(json.dumps(case) + "\n" for case in _STARTER_CASES), encoding="utf-8")
        self.put("--cases", cases_file)
        return cases_file

    # --- what each tool changes

    def tools(self, kind: str, entry: str) -> None:
        if "--tool" in self.given:
            self.put("--tool", *self.given["--tool"])
            return
        found: list[str] = []
        if kind == _DEFAULT_KIND:
            if "" not in sys.path:
                sys.path.insert(0, "")
            try:
                found = list(wrapped_while(entry.partition(":")[0]))
            except Exception as wrong:
                raise look.Refused(f'init could not import "{entry}" to find its tools '
                                   f"({_one_line(wrong)})",
                                   nexts=(_ours(self.call.prog, *self.call.own_words,
                                                   "--entry", _ENTRY_PLACEHOLDER),)) from None
        places: dict[str, str] = {}
        self.can_be_named(kind, found)
        if not found:
            typed = self.ask("No tool was found. Which tools does your agent call? Their names, "
                             "with a comma between two", "")
            found = [name.strip() for name in typed.split(",") if name.strip()]
            self.can_be_named(kind, found)
            if kind == _DEFAULT_KIND:
                places = self.places(entry.partition(":")[0], found)
        for tool in found:
            at = f', at = "{places[tool]}"' if tool in places else ""
            # a bare dot parts two keys in TOML, and a bare slash is no part of one
            key = f'"{tool}"' if "." in tool or "/" in tool else tool
            if not self.ask_yes_no(f"Does calling {tool} change anything, even in a test "
                                   "environment?", False):
                self.put("--tool", f'{key} = {{ class = "read"{at} }}' if at
                         else f'{key} = "read"')
                continue
            if self.ask_yes_no(f"Is {tool} safe to repeat in your test environment, so that "
                               "Break may call it again and again?", False):
                self.put("--tool", f'{key} = {{ class = "write", repeatable = true{at} }}')
                continue
            where = self.import_path(f"Where is the stand-in Break calls in place of {tool}, "
                                     "a function with the same arguments that changes nothing? "
                                     "As module:name", "stand-in", empty_is_none=True)
            if not where:
                # off would pass every call to the real tool, so nothing is written
                filled = (f'{key} = {{ class = "write", stand_in = "{_ENTRY_PLACEHOLDER}"'
                          f"{at} }}")
                raise look.Refused(
                    f"{tool} changes things and is not safe to repeat, so Break needs a stand-in "
                    "to call in its place: a function with the same arguments that changes "
                    "nothing, given as module:name; nothing was written",
                    nexts=(_ours(self.call.prog, "init", *self.words, "--tool", filled),))
            self.put("--tool", f'{key} = {{ class = "write", stand_in = "{where}"{at} }}')

    def can_be_named(self, kind: str, tools: Sequence[str]) -> None:
        """Refuse a tool found or typed whose name takes no fault, before a question about it."""
        from poisson_break.hunt import HuntError, check_tool_names

        lines = tuple(ToolLine(name=tool, tool_class="read", repeatable=False, stand_in=None)
                      for tool in tools)
        try:
            check_tool_names(dataclasses.replace(_init_defaults(), tools=lines), kind=kind)
        except HuntError as wrong:
            raise look.Refused(_one_line(wrong), nexts=(
                _ours(self.call.prog, *self.call.own_words),)) from None

    def places(self, module: str, tools: Sequence[str]) -> dict[str, str]:
        """Where each tool named is, for Break to wrap it when it loads the agent: in the
        agent's own module where that holds a function of the name, and where the user says
        otherwise. A tool with no place is one the user's own code wraps. Nothing is replaced
        here, and no file of the user's is written."""
        try:
            held: Mapping[str, Any] = vars(sys.modules.get(module))
        except TypeError:  # the module is not loaded, or holds no names
            held = {}
        width = max((len(tool) for tool in tools), default=0)
        places: dict[str, str] = {}
        for tool in tools:
            if callable(held.get(tool)):
                places[tool] = f"{module}:{tool}"
                look.err(f"  {tool.ljust(width)}  is in {module}; Break will wrap it when it "
                         "loads your agent\n")
        for tool in tools:
            if tool in places:
                continue
            while True:
                where = self.import_path(f"Where is {tool}? As module:name, or nothing if your "
                                         "code wraps it", "place", empty_is_none=True)
                if "." not in where.partition(":")[2]:
                    break
                look.note(f'"{where}" is a name inside a class or an object, and Break wraps a '
                          "function a module holds by name")
            if where:
                places[tool] = where
                look.err(f"  {tool.ljust(width)}  is at {where}; Break will wrap it when it "
                         "loads your agent\n")
            else:
                look.err(f"  {tool.ljust(width)}  has no place, so Break reaches it only "
                         "through a wrap line in your code\n")
        return places

    def has_turns(self, cases_file: str) -> bool:
        """Whether a case in the file is a conversation. The file is read line by line as JSON,
        not through the case reader, since this is asked before the settings are written and a
        file the reader would refuse still says whether its cases have turns."""
        if not Path(cases_file).is_file():
            return False
        try:
            lines = Path(cases_file).read_text(encoding="utf-8").splitlines()
        except (OSError, ValueError):
            return False
        for line in lines:
            if not line.strip():
                continue
            try:
                case = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if isinstance(case, dict) and "turns" in case:
                return True
        return False

    # --- what Break may change, taken without a question

    def may_change(self, kind: str, turns: bool) -> None:
        """Each surface takes its default unless its flag was given: tool behaviour and inputs
        on, the conversation on when a case has turns, the model's calls and settings of your own
        off. A surface the way in cannot reach is never on by default. What it can reach is the
        way in's own word, read without loading anything."""
        from poisson_break.hunt import way_in_can

        can = way_in_can(kind)
        moves = ",".join(entry.name for entry in CATALOG if entry.surface == "user")
        for flag in ("--vary-tools", "--vary-inputs", "--vary-conversation", "--vary-model",
                     "--env"):
            if flag in self.given:
                self.put(flag, *self.given[flag])
        if "--vary-tools" not in self.given and can is not None and not can.tool_calls:
            self.put("--vary-tools", "[]")
        if ("--vary-conversation" not in self.given and turns and can is not None
                and can.conversation):
            self.put("--vary-conversation", moves)


def look_can_ask() -> bool:
    """Whether a question can be asked at all: stdin is a terminal."""
    try:
        return bool(sys.stdin is not None and sys.stdin.isatty())
    except (AttributeError, ValueError):
        return False


def _examples_root() -> Path:
    """Where the examples are: in the package as the wheel carries them, or, in a checkout
    installed for development, the repository's own folder."""
    packaged = Path(__file__).resolve().parent / "examples"
    return packaged if packaged.is_dir() else Path(__file__).resolve().parents[2] / "examples"


def _example_names() -> list[str]:
    root = _examples_root()
    if not root.is_dir():
        return []
    return sorted(folder.name for folder in root.iterdir()
                  if folder.is_dir() and (folder / SETTINGS_FILE).is_file())


def _init_example(call: _Call, name: str) -> int:
    """Write an example's files into the folder, every one or none: an unknown name, another
    answer given beside it, and a file already here without ``--force`` are each refused before
    anything is written."""
    given = [flag for flag in INIT_FLAGS if getattr(call.args, _dest(flag), None) is not None]
    if given:
        raise look.Usage(f"--example writes the example's own settings and takes no {given[0]}",
                         nexts=(_ours(call.prog, "init", "--example", name),))
    names = _example_names()
    if name not in names:
        raise look.Refused(f'there is no example named "{name}": the examples are '
                           + ", ".join(names),
                           nexts=tuple(_ours(call.prog, "init", "--example", one)
                                       for one in names[:1]))
    source = _examples_root() / name
    files = sorted(path.relative_to(source) for path in source.rglob("*")
                   if path.is_file() and "__pycache__" not in path.parts
                   and path.suffix != ".pyc")
    taken = [path for path in files if path.exists()]
    if taken and not call.args.force:
        raise look.Refused(f"{taken[0].as_posix()} is already here",
                           nexts=(_ours(call.prog, *call.own_words, "--force"),))
    for path in files:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((source / path).read_bytes())
    settings = load(Path(SETTINGS_FILE))
    look.note(REAL)
    data = {"file": SETTINGS_FILE, "kind": settings.target.kind, "entry": settings.target.entry,
            "cases_file": settings.target.cases,
            "tools": [{"name": tool.name, "class": tool.tool_class} for tool in settings.tools],
            "install": None}
    look.show(look.Result("wrote", f"the example {name}: "
                                   + ", ".join(path.as_posix() for path in files),
                          nexts=(_ours(call.prog, "hunt"),), schema=_schema("init"), data=data))
    return EXIT_DONE


def _only_rollout(call: _Call) -> None:
    """Refuse, before anything is asked or written, a ``--kind`` whose way in is not on this
    machine, with the same command and the kind this version has."""
    from poisson_break.hunt import WAYS_IN

    kind = call.args.kind
    if kind is None or way_in_installed(kind):
        return
    have = " and ".join(WAYS_IN)
    words: list[str] = []
    for word in call.own_words:
        if word == kind and words and words[-1] == "--kind":
            word = _DEFAULT_KIND
        elif word == f"--kind={kind}":
            word = f"--kind={_DEFAULT_KIND}"
        words.append(word)
    raise look.Refused(f'--kind is "{kind}", and this version of Break has only the {have} way '
                       f"in: give --kind {_DEFAULT_KIND}, or leave it out",
                       nexts=(_ours(call.prog, *words),))


def _init(call: _Call) -> int:
    if call.args.example is not None:
        return _init_example(call, str(call.args.example))
    _only_rollout(call)
    path = Path(SETTINGS_FILE)
    if path.exists() and not call.args.force:
        raise look.Refused(f"{SETTINGS_FILE} is already here",
                           nexts=(_ours(call.prog, *call.own_words, "--force"),))
    settings, turns, kind = _Dialogue(call).run()
    path.write_text(dump(settings), encoding="utf-8")
    look.note(REAL)
    nexts = []
    install = install_command(kind)
    if install is not None:
        nexts.append(install)
    nexts.append(_ours(call.prog, "doctor"))
    stated = [equivalent_init_command(settings, prog=call.prog)]
    if turns and not settings.vary.conversation:
        stated += ["--vary-conversation", look.word("[]")]
    again = look.command(*stated, "--yes")
    data = {"file": SETTINGS_FILE, "kind": settings.target.kind, "entry": settings.target.entry,
            "cases_file": settings.target.cases,
            "tools": [{"name": tool.name, "class": tool.tool_class} for tool in settings.tools],
            "install": install, "again": again}
    *chosen, where = _chosen(settings)
    detail = (*chosen,
              look.Line("This line writes the same file again, in another folder or here with "
                        "--force:"),
              look.Line(again), where)
    look.show(look.Result("wrote", SETTINGS_FILE, detail=detail, nexts=tuple(nexts),
                          schema=_schema("init"), data=data))
    return EXIT_DONE


def _chosen(settings: Settings) -> tuple[look.Row | look.Line, ...]:
    """What ``init`` did not ask, as the file now says it: what fails a run, what Break may
    change, how far a hunt may go and what it costs; then where to change any of it."""
    fails = settings.fails
    own = [f"your check {fails.own}" if fails.own else "no check of your own"]
    unlisted: list[look.Row] = []
    if fails.outcomes:
        own.insert(0, f"the outcomes {', '.join(fails.outcomes)}")
    else:
        unlisted.append(look.Row(
            "outcomes", 'none is listed, so the word "failed" from your agent fails no run by '
                        "itself; list each word that means a failure, as in "
                        f"{outcomes_line(['failed'])}, under [fails] in {SETTINGS_FILE}"))
    limits = settings.limits
    if limits.input_per_million is not None and limits.output_per_million is not None:
        prices = (f"{look.fmt_dollars(limits.input_per_million)} a million tokens in, "
                  f"{look.fmt_dollars(limits.output_per_million)} out")
        if limits.dollars is not None:
            prices += f", and a hunt spends at most {look.fmt_dollars(limits.dollars)}"
    else:
        prices = "none, so no dollars are shown"
    return (
        look.Row("fails on", ", ".join(fails.checks) + "; " + ", and ".join(own)),
        *unlisted,
        look.Row("may change", _may_change(settings)),
        look.Row("runs", f"at most {look.fmt_count(settings.search.runs)} a hunt, over at most "
                         f"{_hours(limits.hours)}"),
        look.Row("prices", prices),
        look.Line(f"Break chose what it did not ask. Change any of it in {SETTINGS_FILE}, and "
                  "doctor checks the file."),
    )


_RUN: Mapping[str, Callable[[_Call], int]] = {
    "init": _init, "doctor": _doctor, "hunt": _hunt, "confirm": _confirm,
    "findings": _findings, "replay": _replay, "recheck": _recheck, "rate": _measure,
    "catalog": _catalog,
}
