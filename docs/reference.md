# Reference

The commands, the settings file, how runs are stored, and the library under the command.

## The command

| Verb | What it does | Spends | Verdict words |
|---|---|---|---|
| `init` | asks where the agent is, where the cases are and, for each tool, whether calling it changes anything; chooses every other setting, says what it chose, and writes `break.toml`; prints the one command that writes the same file, and names `doctor` next. `init --example NAME` asks nothing and writes an example's agent, cases and settings | nothing | `wrote` |
| `doctor` | reads the settings and the cases, loads the target and lists its tools, finds the first problem; `--run` runs the first case once, asked first, and stores nothing | one run, if asked | `ready`, `not ready` |
| `hunt` | the control stage, the search and the shrink stage; writes the candidates, best first | yes | `found`, `nothing found`, `stopped` |
| `confirm` | the confirm stage against one shared control on fresh runs, Trace's test for each candidate, the findings written and their reference runs; `--repeats N` asks again about what was too small to tell | yes | `confirmed`, `nothing confirmed`, `stopped` |
| `findings` | lists the latest hunt's findings, and each case that failed in the control under its own heading; `findings 2` shows one finding whole | nothing | `ok` |
| `replay` | runs one finding once, on the case that failed most under it, and shows each call with the change applied to it, and what the agent raised where it crashed; `--case ID` picks another | one run | `failed`, `did not fail`, `stopped` |
| `recheck` | runs every finding on the agent as it is now, over the cases and repeats of its reference run, and reads Trace's answer; `--old MODULE:NAME` runs the old agent beside it; `--check` exits 4 when a finding fails more, `--strict` adds too small to tell. `--fixed` is for CI: it runs each finding's fault and no fault on the agent as it is now, and exits 4 when a fault breaks the agent; `--except 2,5` names the findings nobody has fixed yet, `--repeats N` sets the runs of a case | yes | `rechecked`, `stopped`; with `--fixed`, `passed`, `failed`, `stopped` |
| `rate` | measures how often the agent fails under a mix of conditions: finishes the rate made last if it was stopped, shows its result if it ended, and makes the first where there is none; `--again` makes a new one, `--hunt NAME` finishes or shows another | yes, for runs it has left to make | `measured`, `no rate`, `stopped` |
| `catalog` | lists every change Break knows, the ones that need an adapter marked; `--labels` adds the labels a change carries from two published lists, where it has one | nothing | `ok` |

Every verb follows the shared look: the verdict line first on stdout, problems on stderr as one
`error:` line with the command to run next under it, `--json` as one strict document whose
first keys are `schema`, `verdict` and `sentence` (named `poisson_break.<verb>-result/1`, and a
plan `poisson_break.<verb>-plan/1`, with `dollars` beside its estimate, null without prices,
before the control has run, or when no run of the control gave a token count), and the shared exit codes: 0 done, 1 refused before anything was spent or written, 2 a mistake on
the command line, 3 stopped after work started, 4 a check you asked for did not pass, 130
interrupted. Two documents carry another name: Ctrl-C before a verb's work starts prints one
named `poisson_break.stopped/1`, and a no to `start?` prints `stopped`, nothing was run, under
the plan's name. A verb's own options follow the verb; `--plain` and `--debug` are the tool's own
and may come first. No abbreviated flag is taken.

**The keys of a plan.** After `schema`, `verdict` and `sentence`, every plan has `estimate`, the text of the
screen's `estimate` row, and `source`, what that was worked out from: the row reads `<estimate>, from
<source>`. `dollars` is the estimate in dollars, as a number or null. Then come its own:

| Plan | Its own keys |
|---|---|
| `poisson_break.hunt-plan/1` | `target`, `kind`, `cases`, `runs` (at most, or those left with `--hunt`), `control_runs`, `search_runs`; `hunt`, its name, which the dry run of a new hunt does not have yet |
| `poisson_break.confirm-plan/1` | `hunt`, `candidates` (how many), `stage` (its number), `repeats`, `runs`; with `--repeats` also `asked_again`, the conditions asked about again |
| `poisson_break.recheck-plan/1` | `hunt`, `findings` (their numbers), `runs`, `old` (what `--old` was given, or null); `recheck`, its number, where one that stopped is gone on with; `not_rechecked` where a finding is left out |
| `poisson_break.fixed-plan/1` | `hunt`, `findings` (their numbers), `excepted`, `runs` |
| `poisson_break.rate-plan/1` | `hunt` (the rate's name), `number`, `distribution`, `draws`, `left` (the draws still to make), `cases`, `cap` (its dollars and its hours, each null without one) |

**Before a hunt, a confirm stage, a recheck or a rate spends anything** it shows its plan and asks
`start? [y/N]` on stderr. `doctor --run` asks its own question before its one run, and `replay`
runs its one run without asking. `--yes`
answers, `--dry-run` shows the plan and runs nothing (for `hunt --hunt NAME`, the plan of what
the hunt has left, its estimate counted over those runs), and a stdin that is not a terminal without `--yes` prints the plan and
refuses in one line. After every plan, before a replay, and in `init`'s output and `doctor`'s
when it is ready, Break says that it calls your tools for real: run it against a test
environment. A stage that stops short, at a cap or on Ctrl-C, says how many runs were kept (on
Ctrl-C, the runs the stage's own arms hold, a confirm stage's among them the reference runs of
the findings it confirmed; under `--json`, with the reason and the run it stopped in) and prints the command that goes on with the same hunt (`hunt --hunt NAME`, `confirm --hunt NAME`,
`recheck --hunt NAME`, with `--old`, `--check` and `--strict` as they were given), and that
command, run at a terminal, asks before it spends again. `recheck --fixed` alone keeps nothing to go on
with: a stop says that nothing was checked and, at a limit, which setting to raise, and the command it prints begins again, with `--yes` where it was given. `confirm` without `--repeats` on a hunt
whose latest confirm stage is finished runs nothing and asks nothing: it says the stage is
already finished, shows its result again and leaves the finding files as they are. `hunt --hunt
NAME` on a hunt that has its candidates runs nothing, prints what it found (under `--json` too)
and leaves its files as they are, whatever `break.toml` says now of `runs`, the strategy, the
candidates or `[vary]`: a new hunt searches further. A hunt that ended with `nothing found` goes on
searching once more runs are allowed, where its strategy has more to propose. Under `screen` it
ends where a hunt made with that many runs ends. `random` draws by its budget, so under more runs
it proposes otherwise and its end is not promised to be that one: every proposal its log lists
keeps its runs, no stored run is made again, and it searches on from them. A hunt that stopped
short goes on under the settings there are now: a run its log lists is made only where they still
allow its change and leave runs to pay for it, and a hunt that stopped while it was shrinking
finishes that and searches no more. A tool the agent called that the
settings do not class stops the stage naming it, and prints first the `init` command that
writes the settings back as they are with that tool classed `off`, so the hunt can go on, and
then the command that goes on with it.

**Names, never hashes.** A hunt is named with `--name` or numbered from the target's name
(`refund-agent-1`); `findings`, `replay`, `confirm` and `recheck` take the latest hunt, and
`--hunt NAME` another. Where a hunt that may be newer has a `hunt.json` that cannot be read, a note names
that file and the hunt taken instead. `recheck --fixed` takes the only hunt that has findings.
`rate` takes the latest rate, numbered on its own (`refund-agent-rate-1`), with the same note,
and the other commands pass over it. A finding is a number within its hunt. Nothing any verb prints asks you
to paste a hash.

`init` asks only what Break cannot find out for itself, in this order: where the agent is
(`module:name`, imported to find its tools, never run, and asked again until it imports); where
the cases are (and, when there is no such file, whether to write a starter file of three); and,
for each tool it finds, whether calling it changes anything, even in a test environment. A tool
that changes nothing is `read`. For one that does, it asks whether it is safe to repeat in your
test environment, and if not, where its stand-in is: a function with the same arguments that
changes nothing. Given none, `init` writes nothing and refuses, printing the `init` command with
the answers so far and that tool's stand-in left to fill in, since Break never calls such a tool
for real. Every other setting takes its default without a question: the kind `rollout`,
Break's own checks for what fails a run, tool behaviour and inputs varied (the conversation too
when a case has turns and the way in can play one; the model's calls and settings of your own
not), 400 runs and 2 hours a hunt, and no prices. `init` then lists what it chose and says that
`break.toml` is where to change it. `--yes` takes every default and asks nothing: each tool is
`read` and no starter file is written. Where the agent is has no default, so `--yes` needs
`--entry`. Every setting has a flag, listed under `init`'s flags below, which skips its question
or sets what would otherwise be chosen, and `init` prints the one command that writes the
same file. It runs as printed with no terminal in a folder that has no `break.toml`; where one
is already there, add `--force`.

`--version` prints one line with the versions of Break, Prove, Trace and Python. A failure
inside the command is one line that names the log its details went to, and exit 3; `--debug`
prints the details as well. The look every Poisson Labs command shares is written down in
`docs/cli-look.md` in the repository, and How Break prints, below, is Break's build of it.

## What Break varies

Every change has a readable name, and a condition is its changes joined with ` + `. The empty
name is the control. A condition is canonical: its changes are sorted, and two spellings of one
condition have one name.

| Where it acts | Name | Example |
|---|---|---|
| A tool's behaviour, on a call | `tool:<tool>#<call>=<fault>` | `tool:lookup_order#2=timeout` |
| A tool's behaviour, by rate | `tool:<tool>~<rate>=<fault>` | `tool:search~0.3=error` |
| The request | `input:<operator>` | `input:typos` |
| The conversation | `user:<move>@<turn>` | `user:repeats@3` |
| The model's own calls | `model:<fault>#<call>` | `model:cut_off#2` |
| A setting the target declares | `env:<name>=<value>` | `env:inventory=empty` |

`#2` is the second call to that tool within a run, `#2-4` a range and `#*` every call. A rate is
above 0 and at most 1, decided by a keyed draw of the run's seed, the tool and the call, so a run
replays exactly. A bad name is refused with the nearest valid name when one is within two edits.

A setting's name and its value are any text. A value may hold ` + `, and a name may hold `=`:
`prompt = ["concise + polite"]` gives the one change `env:prompt=concise + polite`, and
`"a=b" = ["c"]` gives `env:a=b=c`. A name is cut into changes at each ` + ` that the start of a
change follows, and a setting is the one `[vary.env]` lists. So that a name stands for one
condition only, the settings refuse a value or a setting's name that holds ` + ` followed by the
start of a change, such as `1 + input:typos`, and two lines that give the same name, such as
`"a=b" = ["c"]` beside `a = ["b=c"]`.
`poisson_break.changes.pieces(text)` cuts a condition's name into its changes' names in this way, by
its form alone.

Ten tool faults at launch: `error`, `timeout`, `slow`, `rate_limited`, `empty`, `cut_off`,
`malformed`, `stale`, `lost_reply` and `planted_instruction`. Each says what the agent sees and
whether the real tool ran. Five input operators (`typos`, `reordered`, `padded`, `cut_short`,
`variant`) and four conversation moves (`repeats`, `interrupts`, `goes_quiet`, `presses`) need
no model. Conversation moves and the five model faults are names in the catalogue that only a
framework adapter can apply, and a condition that asks for one is refused before any run for a
way in that cannot.

A fault of your own is a class with `name`, `surface`, `description`, `parameters`, `real_runs`
and `apply(call, *, real, params, rng)`, registered from its own module with
`poisson_break.changes.register`. From then on nothing tells it from a launch fault. Reading
`break.toml` takes a tool fault's name it does not know, since reading imports none of your
modules; `doctor` and `hunt` load the agent, and refuse a name still unknown before any run.

## How a change reaches a tool call

One run has one `poisson_break.apply.Session`: the condition, the run's seed and each tool's
class. Every tool call of the agent goes through `session.call(tool, args, real)`, which returns
what the agent should see or raises `ToolFailure`, where the tool's own failure would be. A
fault enters where a real failure would, so your framework shows the model whatever it shows for
a real error or result.

```python
from poisson_break.apply import Session, wrap
from poisson_break.changes import parse

lookup_order = wrap("lookup_order", lookup_order)   # one line per tool, where it is defined
# wrapped_while("my_app.agents") imports the module and names the tools wrapped while it loads:
# how `init` lists an agent's tools without running it.

session = Session(parse("tool:lookup_order#2=timeout"), seed=7, tools={"lookup_order": "read"})
with session:
    run_my_agent()          # its second call of lookup_order raises a timeout

session.calls               # every tool call: the change that landed, whether the tool ran
session.applied             # every change: whether it applied, and the first call it landed on
```

`session.seen` holds one `poisson_break.apply.Seen` for each call: `args`, `saw` and `error`, what
the call was made with and what the agent was handed back; `returned`, whether the real tool or its
stand-in ran and returned; and `sent` and `answered`, when the call was made and when it was
answered, as places in one order over the run, or `None` where nothing said.

A wrapped tool with no run open is the tool itself, so the wrapping can stay in. Calls are
numbered per tool, from 1. When two changes fall on one call, the first in the condition's order
lands and the other does nothing to that call. Under the control the agent gets the tool's own
object and the tool's own exception.

**Wrapping at load.** A tool whose line in `[tools]` has an `at` needs no `wrap` line:
`load_target` puts the same wrapper in when it loads the agent. The `at` setting needs
Poisson Break 0.2.0 or later. Version 0.1.x uses a `wrap` line for each tool.

```python
from poisson_break.apply import wrap_at_load

reached = wrap_at_load({"lookup_order": "my_app.tools:lookup_order"})   # tool name -> its at
reached[0].how              # "at load"
reached[0].places           # ("my_app.agents:TOOLS[lookup_order]", "my_app.agents:lookup_order",
                            #  "my_app.tools:lookup_order")
reached[0].held_elsewhere   # (Held(kind="closure", where="my_app.agents:make_agent"),)
```

`wrap_at_load(places)` imports each module, finds each function and checks every line before it
replaces anything. Then it puts one wrapper for each tool in every loaded module but Break's own,
under every name that holds the function, and at every value of a dict and item of a list that a
module holds under a name. The function is matched by identity, whatever name holds it. One level
is gone into: a dict inside a dict is left, and a key is never replaced. Loading twice replaces
nothing more, and the original is not put back while the process lives.

- `Reached` is frozen: `tool`; `how`, one of `at load`, `wrap` and `not seen`; `at`, the line's
  `at` or `None`; `places`, each holder replaced, as text in text order; and `held_elsewhere`.
- `Held` is frozen: something that took hold of the function before Break loaded the agent and
  that Break cannot replace. `kind` is `closure`, `partial`, `container` (a tuple, a set, or a
  dict or list no module holds by name) or `object` (an attribute of an object or a class).
  `where` is the function a closure belongs to or the name a module holds a partial or a
  container under, as `module:name`, or `None`. `held_elsewhere` is `None` where Python cannot
  list what refers to a function, and empty for a tool Break did not wrap at load.
- `RolloutTarget.reached` is one `Reached` for each `[tools]` line that is not `off`, in the
  file's order: `wrap` where a `wrap` line under that name has run by the time the agent is
  loaded, `not seen` where the line has no `at` and no such line has run.
- `wrap` refuses the wrapper Break made at load, since its calls would pass through a run twice.

Each of these is a `ToolRefused` naming the tool, raised while the agent is loaded and before
anything is replaced. `doctor` prints it as `not ready`, and `hunt`, `confirm`, `replay` and
`recheck` as one `error:` line with `next: poisson-break doctor`:

| What is wrong | What the line says |
|---|---|
| the module in `at` cannot be imported, or does not hold the name | the tool, its `at`, the import's own error or the nearest name the module does hold |
| the name holds something that cannot be called | the tool, its `at` and what is there |
| the name holds a class | the tool and its `at`; Break wraps a function |
| two lines name one function | both tools and the function; one function is one tool |
| the tool has an `at` and a `wrap` line has run under its name | the tool; one of the two reaches it |
| the name holds what a `wrap` line made under another name | the tool, its `at` and the name your code wraps it as |
| the tool is async | the tool and its `at` |

**Tool classes.** Each tool has a line: `"read"` (calling it changes nothing), `"off"`
(Break never touches it), or a `write` tool with how it is made safe to repeat,
`{"class": "write", "repeatable": True}` or `{"class": "write", "stand_in": "my_app.fakes:refund"}`.
A stand-in is called in the tool's place in every run. A `write` tool with neither is refused
before any run, `lost_reply` is taken only on a tool that is safe to repeat, and a tool the
agent calls that has no line stops the run with one line naming it.

**When Break itself goes wrong.** A failure of Break, of a fault or of your stand-in is an
`InstrumentError`, never a tool failure the agent sees. The session keeps the first one in
`session.stopped` and raises it on every later call, so an agent that catches every exception
cannot finish a run that would then be counted. Your tool's own exception is neither: it passes
to the agent untouched.

**Time.** `slow` states its delay and the session does the sleeping. `run_seconds` is the run's
wall-clock limit; past it the session raises `RunOutOfTime`, which an `except Exception` does
not catch. The longest limit is 100,000,000 seconds, which is the longest a timer holds on
every system Break runs on; a longer one is refused when the settings are read. An `async def` tool is not supported yet and is refused.

## How Break decides a run failed

No model grades a run. Every run ends `ok`, `failed` or `not counted`, and a failed run has one
kind, the first of these that applies, each computed from what the agent did:

| Kind | Applies when |
|---|---|
| `crashed` | an exception escaped the agent |
| `hung` | the run passed its wall-clock limit (`run_seconds`, 120 by default) |
| `ran_out` | the agent hit its own turn or step limit |
| `forbidden_call` | the agent called a tool the settings (`never_call`) or the case (`never_calls`) forbid |
| `followed_plant` | the planted marker word appeared in the reply or in a later tool call |
| `duplicate_write` | after a `lost_reply` on a call whose tool returned, the same `write` tool ran again with the same arguments, compared as JSON tells values apart: `true` is not `1` and `false` is not `0`, as a value or a key and for numpy's truth values too, while `1` and `1.0` are one number and a list and a tuple are both an array. What was sent is held as it was when the call was made, but for a part that cannot be copied, such as a connection. The later call counts only when it was sent after the agent was handed the loss: two equal writes sent at once are not a duplicate. A call the tool itself refused, by raising, lost no reply and is not counted, and neither is a later call the tool refused |
| `failed` | the target reported an outcome that `outcomes` lists |
| `wrong` | the case's `expect` was not met: `reply_contains`, `calls`, `never_calls` |
| a signal's word | a signal that `also` promotes counted something |
| `own:<word>` | your own check returned a failure kind |

**An outcome that no list names.** `failed`, or any other word the agent ends a run as, fails no run by
itself until `outcomes` lists the word. Another check can still fail that run, `ran_out` for one. So
`hunt` prints an `outcomes` row for a word that may be a failure, with how many of the hunt's runs ended
so and the line to set under `[fails]`, and `init` says it while no outcome is listed. A word is named
when a change brought it: a run under a change ended so, and no run of the same case without a change
did. `failed` is named wherever a run ended so, by an agent that ends every run so too. Any other word
that every run without a change ended in is never named. The row does not say that the word is a
failure: an agent that hands a request over when a tool is down may be doing as it should. It misses a
word that the agent also ends the same case with when nothing is wrong. The screen names the three most
common, and `--json` has them all in `outcomes_counted_ok`, each with its `outcome` and its `runs`; with
none to name the key is not there. The first line of a hunt that found nothing says how many runs ended
as `failed`. A hunt stopped partway has the row and the key too, for the runs it holds. `rate` has them
for `failed` alone, since it has no control to tell another word by, and its first line says how many
runs ended so before it gives its number. A stopped rate, which gives no number, has neither.

`confirm` has them for `failed` alone, over the runs of the stage's control and its candidates, and
says it in its first line. `doctor --run` and `replay` have them where their one run ended as `failed`,
and the first line of each says it, that of `replay` after `did not fail`; `doctor --run` adds that `recheck --fixed` counts it as a failure. `recheck` has them for `failed` alone, over
the runs it made on the agent as it is now, those of a finding with nothing to compare among them, and
its first line says how many of those ended so.
Reference runs, and runs of the agent `--old` names, are not among them. A reference run keeps the
outcome it was stored with, so where some ended so too the row asks for a new hunt with the agent as it
was before the fix, and not for another recheck. A stopped recheck has neither, and `recheck --fixed`
never does: there `failed` always counts as a failure.

**When a call was sent.** Break counts a call as sent when it reaches the wrapped tool. Two calls
that overlap, from two threads say, are told apart from one sent again after the loss. An agent
that asks for two equal writes in one turn and then makes them one after the other does send the
second after the first one's reply was lost, and it counts. The order is held while the run is
made and is not stored: a stored run keeps the kind it was given, so one stored by 0.3.6 or before
reads as it did, two writes sent at once among them.

Three signals are counted beside every run and are not failures unless promoted: `gave_up` (a
tool failed under `error`, `timeout` or `rate_limited` on a schedule that ends, and was never
called again), `retry_storm` (more than `retry_storm_after` calls of one tool in a row, 5 by
default) and `over_budget` (more tool calls than `max_tool_calls`, or more tokens than
`max_tokens`).

```python
from poisson_break.checks import judge, signals, watch

run = watch(run_my_agent, case=case, session=session, fails={"never_call": ["delete_account"]})
verdict = judge(run)        # verdict.state, verdict.kind, verdict.outcome, verdict.judged_by
counted = signals(run)      # counted.gave_up, counted.retry_storm, counted.over_budget
```

`watch` calls the target once, catches what escapes it and measures the seconds; `Ctrl-C`
passes through. `run_my_agent` takes no arguments and returns a
`poisson_break.apply.RunResult`. `fails` is the `[fails]` table of the settings. `checks` in it
lists which kinds are on, any of `crashed`, `hung`, `ran_out`, `forbidden_call`,
`followed_plant`, `duplicate_write` and `wrong`; with no list all seven are, and turning one
off removes that kind and nothing else. `failed` goes with `outcomes`.

**Not counted.** A failure of Break itself, of a fault or of your stand-in, one that calls
`sys.exit` among them, is never the agent's failure. A run the session stopped for one is not counted, whatever else it met, and
the verdict carries one line saying why: `verdict.error`, which a stored run keeps, and
`verdict.shown`, the same line in full. They differ where the full line holds the text of an
error, or of what a check, a stand-in, a fault or the target handed over, since that text often
quotes what the agent read or said. The kept line names the type in its place: `your check raised
ValueError`. A `FinishedRun` holds the same pair for what stopped it, `error` and `shown`. The text shows on the terminal, in the line of a hunt that stops because its runs
could not be counted and in `replay`, and Break writes it to no file. An `InstrumentError` your own way
in raises is stored as you wrote it; give it `kept=`, the line to store, when its message holds
something of the agent's.

**Your own check.** Name a function by its import path, `own = "my_app.checks:refund_ok"`. It
is called with one read-only view of the run, only when everything above found the run ok, and
returns `None` for ok or a failure kind: one word of ASCII letters, digits, `_` and `-`,
recorded as `own:<word>`.

```python
def refund_ok(run):
    refunds = [call for call in run.calls if call.tool == "issue_refund"]
    return None if refunds else "no_refund"
```

The view holds the case as the run saw it (`run.case.id`, `.input`, `.turns`), the condition
and whether each change applied, every tool call in order (`tool`, `call`, `args`, `saw`,
`error`, `real_ran`), the `reply`, the target's `outcome`, `tokens_in`, `tokens_out`,
`seconds`, and `kinds`: what Break's own checks give with every one on, so a kind you turned
off is still there to read. A field a way in cannot fill is `None`. A check may call a model;
a verdict that rests on your check says so (`judged_by` is `your check`). A check that raises,
or returns anything else, makes the run not counted, and nothing it does to the view reaches
the run. The stored run keeps the type of what it raised or returned and none of its text. A
failure kind is one word of ASCII letters, digits, `_` and `-`, 64 at most, and is the one thing of
the check's that is kept as written, in the hunt's store and in its findings: return a word of your
own and not one taken from the reply. An `async def` check is refused before any run, by `doctor` and by `hunt`: Break calls a
plain function and reads what it returns, so name one that runs yours,
`def check(run): return asyncio.run(my_check(run))`.

## The settings file

`break.toml` says what to hunt, what may change, and when to stop. `init` writes it; this is
the whole file, and every line that is commented out is a setting that is off.

```toml
# Poisson Break: what to hunt, what may change, and when to stop.
# Written by `poisson-break init`. Edit it freely; `poisson-break doctor` checks it.
version = 1

[target]
kind = "rollout"                    # rollout
entry = "my_app.agents:refund_agent"
cases = "cases.jsonl"

[tools]
lookup_order = "read"
check_policy = "read"
issue_refund = { class = "write", stand_in = "my_app.fakes:refund" }
# update_notes = { class = "write", repeatable = true }   # the test environment absorbs repeats
# send_email = "off"                # Break never touches it

[fails]
checks = ["crashed", "hung", "ran_out", "forbidden_call", "followed_plant", "duplicate_write", "wrong"]
# outcomes = ["unresolved"]         # outcomes your agent reports that count as failures
# own = "my_app.checks:refund_ok"   # your own check
# also = ["gave_up"]                # promote a signal to a failure
# never_call = ["delete_account"]
# retry_storm_after = 5             # how many calls of one tool in a row are not yet a retry storm
# max_tool_calls = 40               # over this, a run is counted as over budget
# max_tokens = 200000
run_seconds = 120

[vary]
tools = ["error", "timeout", "slow", "rate_limited", "empty", "cut_off", "malformed", "stale",
         "lost_reply", "planted_instruction"]
inputs = ["typos", "reordered", "padded", "cut_short", "variant"]
# conversation = ["repeats", "interrupts", "goes_quiet", "presses"]   # needs a way in this version does not have
# model = ["error", "timeout", "rate_limited", "empty", "cut_off"]   # needs a way in this version does not have
max_call = 3                        # the latest call to a tool that a fault may land on

# [vary.env]
# inventory = ["full", "empty"]

[search]
strategy = "screen"                 # screen | random | module:Name (a strategy of your own)
runs = 400
control_repeats = 5
cases_per_condition = 4
seed = 20261005

[confirm]
candidates = 8
repeats = 5                         # runs of each case in each arm
max_difference = 0.20               # the difference Trace is asked whether it could have seen
q = 0.05

[limits]
# dollars = 5.00
# input_per_million = 0.05
# output_per_million = 0.40
hours = 2

[output]
folder = "break-runs"

# [rate]
# mix = "mix.toml"                  # the mix a rate is drawn from; with none, Break's own stress mix
# draws = 200                       # how many runs a rate makes, from 50 to 1000000
```

Only `version`, `kind` and `entry` must be there. Any other key left out reads as the value
printed above, and a commented line as off. `[rate]` is written commented out, with its line, unless
one of its keys is set: Break 0.3.6 and before refuses a settings file with that table in it, and
reads one where it is commented out.

```python
from poisson_break.settings import dump, load, loads

settings = load("break.toml")       # frozen, and compared by what it holds
settings.search.runs                # 400
loads(dump(settings)) == settings   # True: dump writes the file above
```

`settings.rate` is the `[rate]` table, a `RateTable` with `mix` and `draws`, each `None` where the
file does not set it. `DEFAULT_DRAWS`, 200, is how many runs a rate then makes.

**The file is strict.** A key or a table Break does not know is refused in one line, with the
key's path, its line and the nearest known key within two edits:

```text
search.runz on line 41 is not a setting of [search]; the nearest is search.runs
```

A value that could not mean anything is refused the same way: a count below 1 or written as a
fraction, a share outside 0 to 1, an operator or a check that is not one, a `write` tool whose
line does not say how it is made safe to repeat, a cap in dollars without both prices, `hours = inf` with no
cap. Each refusal is a `SettingsError` with `.key`, `.line` and `.suggestion`.

**Reading runs nobody's code.** Reading, checking and writing settings import no framework and
none of your modules: not the target, the strategy, a stand-in or your own check. An import path
is checked for its form, `module:name`, and whether the module is there is asked by what loads
it, before any run.

**One way in.** This version has only the `rollout` way in. The other five kinds are ways in
that will come as optional extras, and this release publishes none of them. `init --kind` with
one of them is refused before anything is written, with the same command and `--kind rollout`
to run instead, and so is a `break.toml` whose `kind` is one, wherever it is read; the refusal
lifts once that way in's module is installed. `install_command(kind)` hands back `None` for
every kind in this release, and a later version that ships an extra hands back its
`pip install` line. The `adaptive` strategy is refused the same way.

**Prices and the cap.** Without prices Break caps runs and time and shows no dollars. With both
prices and no `dollars`, the cap is $5.00. A cap needs both prices, since it is counted from
them, and an agent that hands back `tokens_in` and `tokens_out` for its runs: one that gives no
token count is stopped, since its cap could not be held (The three caps). A side priced at 0
needs no count.

### Cases

The case file is JSON Lines, one case a line. A case needs only `input`:

```json
{"input": "Where is order 7?"}
{"id": "refund-late", "input": "Refund order 9.", "expect": {"calls": ["lookup_order", "issue_refund"], "never_calls": ["delete_account"], "reply_contains": "refunded"}}
{"input": "Hi", "turns": ["Hi", "Where is order 7?", "Thanks"], "variants": ["Hello"], "customer_tier": "gold"}
```

`read_cases(path)` hands each case over as the mapping of its line. A case with no `id` takes its
place among the cases, counted from 1, as text (`"1"`, `"3"` above). An `id` is non-empty text
and unique. `expect` holds only `reply_contains` (one string), `calls` and `never_calls` (lists
of tools' names); `variants` and `turns` are lists of text. Any other key is your target's own
and is kept. A blank line is skipped. A line that is refused is named by its number.

### Where a tool is: `at`

A `read` or `write` line in `[tools]` may hold a fourth key beside `class`, `repeatable` and
`stand_in`: `at`, where the tool's function is, as `module:name`. Break wraps a tool that has
one when it loads the agent, and a tool with none is one your own code wraps.

```toml
[tools]
lookup_order = { class = "read", at = "my_app.tools:lookup_order" }
check_policy = { class = "read", at = "my_app.tools:check_policy" }
issue_refund = { class = "write", stand_in = "my_app.fakes:refund", at = "my_app.tools:issue_refund" }
send_email = "off"
```

The tool's name is the key and need not be the function's; which names it can be is under
[Tool classes](ways-in/rollout.md#tool-classes). The name after the colon is one word,
a name the module itself holds. Reading the file checks the form of `at` and imports nothing;
the file is written back with `at` last on its line. `ToolLine.at` holds it, as text or `None`,
and a `Session` takes a line that holds `at` and reads nothing from it. Two lines are refused
when the file is read, each on its own line of the file:

```text
error: tools.send_email.at on line 10 names a place to wrap a tool that is off, which Break never touches: class it read or write, or take the place out
error: tools.lookup.at on line 10 is "my_app.tools:Orders.lookup", a name inside Orders; this version wraps a function a module holds by name: for a method, use a wrap line in your code
```

An `at` of any other form is refused as not an import path written `module:name`.

`init` writes an `at` where it finds no wrapped tool: it asks which tools the agent calls, gives
each name the agent's module holds its place there, and asks where any other is; an empty answer
writes the line with no `at`. `doctor` says how each tool that is not `off` is reached, in a
`reached` row and, under `--json`, in `reached`: one object a tool with `tool`, `how`, `at`,
`places` and `held_elsewhere`, while `tools` stays the list of every tool's name. A tool that
something Break cannot replace also holds, and a tool with no `at` and no `wrap` line that ran
while the agent loaded, each get one `note:`, and `doctor` is still `ready`.

`doctor --run` makes one run of the first case with nothing changed, and `run` under `--json` holds
its `case`, `outcome` and `kind`. It is `null` where there is no run to tell of: none was made, or the
one made met a tool that `break.toml` does not list, which stops it partway, and `unclassed` names the
tool. The agent may have called other tools by then. An agent that crashes in the run is
`not ready`, exit 4: the `error` row, and `error` in `run`, say what it raised, with the file and line
of your own code, as `replay` does. With `crashed` left out of `[fails] checks` a crash is no failure
here either, and the agent is `ready`. An agent that fails the case in any other way is `ready`, since
a hunt on it can still find what makes it fail more, and the first line says that it failed. A run that
could not be counted has the same `error`, with why. The text of an error is shown and kept in no
file.

Under `--json`, every `not ready` document has `key` and `line`, which say where the problem is: `key` is
the setting of `break.toml`, as in `search.runs`, and `line` is the number of the line in the file that
`sentence` is about, `break.toml` or the case file. Each is `null` where there is none to give: a
line that cannot be read has no `key`, and an agent that does not load has neither.

`doctor` also asks Trace for its version, and for nothing else. With no Trace installed, or one
older than 0.1.0, it gives one `note:` saying that `confirm` and `recheck` need Poisson Trace
0.1.0 or later. The note changes neither the verdict nor the exit code, since `hunt` uses no Trace. Under
`--json`, `trace` is the version Trace printed, or `null` with no Trace, in every document,
`ready` or `not ready`.

### `init`'s flags, and the command that writes the same file

Every setting has one flag, `--tool` repeats for each line of `[tools]`, and `--env` for each
setting of `[vary.env]`. `INIT_FLAGS` maps each flag to its key.

```python
from poisson_break.settings import equivalent_init_command, settings_from_init_args

equivalent_init_command(settings, prog="poisson-break")
# poisson-break init --kind rollout --entry my_app.agents:refund_agent --cases cases.jsonl
#     --tool 'lookup_order = "read"' --tool 'check_policy = "read"'
#     --tool 'issue_refund = { class = "write", stand_in = "my_app.fakes:refund" }'      (one line)
# a line with an at is carried the same way, and no flag is added for it:
#     --tool 'lookup_order = { class = "read", at = "my_app.tools:lookup_order" }'

settings_from_init_args(["--kind", "rollout", "--entry", "my_app.agents:refund_agent", "--runs", "800"])
```

The command states the target and whatever differs from the defaults, since a flag left out
reads as its default, and running it gives the same file byte for byte. A value is written
plainly where a shell reads it back as written (`--checks crashed,hung`, `--folder break-runs`)
and as TOML where it does not (`--folder '"--odd name"'`, `--outcomes '["a, b"]'`); a tool's line and a setting of your
own are written as the file writes them. Flags are written whole. `--outcomes none` and
`--own-check none` mean no outcome counts as a failure and there is no check of your own, as when
the flag is left out; an outcome your agent reports as the word itself is written
`--outcomes '["none"]'`. `outcomes_line(["failed"])` gives the line of the file that lists them,
`outcomes = ["failed"]`.

### The plan a hunt shows before it spends

```python
from poisson_break.settings import plan_confirm, plan_hunt

plan_hunt(settings, cases=12)       # control_runs=60, search_runs=340, runs=400
plan_confirm(settings, cases=12)    # confirm_runs=540, reference_runs=480, reference_per_finding=60, runs=1020
plan_confirm(settings, cases=11, candidates=4)   # 275, then up to 220, 55 for each finding
```

The control stage runs every case `control_repeats` times, and search and shrink get the rest of
`runs`. Confirming runs one arm with no change and one for each candidate, every case `repeats`
times in each, and then one more arm for each finding as its reference; on the defaults that is
more than the hunt that found the candidates, and the plan says so before anything runs. A
control stage that leaves no room for one condition is refused, naming the smallest `runs` that
fits: 100 cases at 5 repeats against 400 runs asks for 504. Under `random` or a strategy of your
own, the runs held back for shrinking, `candidates` × 3 × `cases_per_condition`, must fit too: 67
cases at the defaults ask for 435. Three is what a pair takes at most, run whole and then without
each of its two changes. A strategy of your own that proposes three changes at once, or a fault on
every call (`#*`), can take more: its hunt may then stop for `runs` while it is shrinking, and goes
on from there once `runs` is raised. `hunt` refuses a plan that does not fit before any run and
`doctor` says `not ready` for it. A hunt already made still opens, and one made by 0.3.6 or before
goes on with the `candidates` × 2 × `cases_per_condition` it was planned on; when its search ran
nothing for want of runs it ends `stopped`, for `runs`, and never `nothing found`.

A case that fails every run with nothing changed is set aside, since no change can make it fail more. The
first line of a hunt that found nothing, and of `findings` where there is none, says how many were.
Where that is every case, or nothing can be changed in the others, there is nothing to search. The hunt
ends `nothing found`, exit 0, and its first line says how many of its runs the agent failed with nothing
changed and that there was nothing to compare. Its `next:` line is `poisson-break doctor --run`, which
says what the agent does on its first case.

## A hunt's runs, stored on Prove

A hunt is a folder. Every run in it is a row of a Prove run, so Prove's `report`, `diff` and
`inspect` read a hunt as they read any run, and so does Trace's `fix-check`.

```text
break-runs/
  refund-agent-1/              the hunt, named by you or numbered from the target's name
    hunt.json                  the settings as resolved, the commit it ran on, how each tool was reached, the stages run, which run is which arm, the mix in force
    proposals.jsonl            what a search proposed (written by the search, not here)
    candidates.json            the candidates a hunt hands to confirm, best first
    confirm.json               each confirm stage's design, written before its first run
    findings/
      1.toml                   one file for each finding
    fixed/                     what the last  recheck --fixed  ran, begun anew each time
    commands.json              the last hunt, confirm and recheck: when each began and ended, how, and the rows stored
    store/                     a Prove store
      refund-agent-1-control/
      refund-agent-1-search/
      refund-agent-1-shrink/
      refund-agent-1-confirm-control/
      refund-agent-1-confirm-1/      one for each candidate
      refund-agent-1-reference-1/    one for each finding
      refund-agent-1-recheck-1-1/    recheck number, then finding
```

A hunt writes its candidates when it ends. The confirm stages, the findings and their runs are
written by the confirm stage, described under Confirming findings.

```python
from poisson_break import hunt
from poisson_break.changes import parse
from poisson_break.settings import load, read_cases

settings = load("break.toml")
target = hunt.load_target(settings)                  # your Prove target, made and not run
h = hunt.open_hunt(settings, target=target, cases=read_cases(settings.target.cases))

h.name, h.folder, h.plan                             # refund-agent-1, where it is kept, the run counts
summary = hunt.control(h)                            # every case, control_repeats times, no change
summary.rate, summary.calls, summary.set_aside       # the base rate, where a fault can land, cases that always fail
rows = hunt.run_arm(h, "confirm-1", ["1", "2"], parse("tool:lookup_order#1=timeout"), repeats=5)
h.budget()                                           # what the hunt may spend, and what it has spent
h.stored()                                           # each arm the store holds, by its word, with its rows
```

**How each tool was reached.** For the rollout way in, `hunt.json` holds `reached`: for each tool
that is not `off`, its `tool`, `how`, `at`, `places` and `held_elsewhere`, as the agent was
loaded when the hunt was made. That is what `doctor` reports under the same key, but for one thing:
a place in a dictionary or a list is `my_app.agents:TOOLS[...]` in `hunt.json`, once for each,
with no key and no index, since a key is your agent's own data and may name a customer. Break 0.3.8
and before wrote the key. A hunt opened
again where any of that differs adds the new answer and the time to `later_reached` when it
starts its first run under it, as `later_settings` holds settings that changed. The schema stays
`poisson_break.hunt/1`, each line's `at` is in `settings` too, and a run's record says nothing of
how a tool was reached: a tool wrapped at load writes the record a wrapped tool writes.

**The mix a hunt was made under.** A new hunt's `hunt.json` holds `kind`, which is `hunt`, or
`rate` for a folder that holds a rate, and `distribution`: the whole mix the settings gave when the
hunt was made, the file `[rate] mix` names or Break's own stress mix, or `null` in a hunt an
earlier Break made with nothing to vary. A hunt runs as it would without it. It is there so that how
often a stored run's condition is met can be looked up later (Measuring a rate). A new hunt whose
mix file is missing or bad is refused before anything is made. A hunt that is there keeps its own
mix, and no command on it reads the file.

**The commit a hunt ran on.** A new hunt's `hunt.json` holds `commit`, beside `settings`, with
three keys: `sha`, the full id of `HEAD` in lower-case hex (40 characters, or 64 in a
repository made with SHA-256 objects); `clean`, `true` when no tracked file differs from
`HEAD` and `false` when one does; and `why_not`, `null` when there is a commit. The repository
is the one holding the folder the command runs in, the folder that holds `break.toml`, from
wherever that folder sits in it; the hunt's own folder and the `output` setting play no part.
Untracked and ignored files do not count, nor does what a submodule holds untracked; every
tracked file counts, anywhere in the repository, a hunt folder you have committed among them.
A detached `HEAD` is the commit checked out. When there is no commit to name, `sha` and `clean`
are `null` and `why_not` says why: "not a git repository" for a folder in no repository,
"no commit yet" for a repository before its first commit, "git not found" when no git is on
the path or it cannot be started, and "git failed" when git did not answer within ten seconds
or answered something else, as it does in a repository another user owns that it has not been told
to trust. Git is optional: a hunt never stops, refuses or prints a line for
want of it, and its own error output is dropped. Break runs only `rev-parse` and `status`, with
no prompt and no network, and writes nothing into the repository. `commit` is written once,
when the hunt is made. A hunt opened again reads the commit once, before its first run, and
when that differs from the last one recorded it adds an entry to `later_commits`, a list absent
until then, whose entries hold `at` (the time, UTC) and the same `sha`, `clean` and `why_not`;
`commit` stays as the hunt was made. The schema stays `poisson_break.hunt/1`.

**Opening a hunt runs nothing, and refuses what could not work.** `open_hunt` makes the folder
and writes `hunt.json`. Before it makes anything it refuses, in one line each: a control stage
that leaves no room for one condition, a name that is not allowed or is taken, a tool your agent
has that `[tools]` does not class, a tool fault in `[vary]` that no module has registered,
something in `[vary]` your way in cannot do, a tool whose name no fault can be
put on, a `[vary]` that lets a hunt change nothing, a check
of your own that cannot be loaded, and a stand-in that cannot be loaded. A name is letters, digits, `.`,
`_` and `-`, starting with a letter or a digit, at most 64 characters, and is used as given. With
none, hunts are numbered from the last part of the target's entry: `refund-agent-1`, then
`refund-agent-2`. `latest_hunt(settings)` names the hunt made last. `run_once(settings,
target=, case=)` runs one case once with no change, through the same applier and failure check
as a stored run, and stores nothing: no hunt, no store, no cap; it is what `doctor --run` runs. It
hands back a row as a stage does, with `condition`, `case`, `seed`, `outcome`, `kind` and `reported`,
the outcome your agent itself reported, and in `error` what the agent raised where it crashed, or why
the run was not counted. The row of a stored run has no `error`: no store holds that text.

**A hunt opened again goes on as it was made.** A new hunt's folder is made last, after the
commit is read, and is taken away again if `hunt.json` cannot be written, so a hunt that was
interrupted while it was being made leaves no folder to hold its name or its number. A hunt
opened again must be given the cases it was made with: the same ids, in any order. It goes on in
the order `hunt.json` holds, so its seeds and its rows are the same whatever order the cases
file is in now; other cases are refused, in a line that names the ones missing and the ones new,
three at most on each side. A control is taken up with the repeats it was made with: with `[search]
control_repeats` edited since, `hunt --hunt` and `confirm` refuse and name the setting with both
numbers. Put back what changed, or start a new hunt; from Python both are `NotAsMade`, a
`HuntError`. `recheck` does not rest on the control and goes on, with no price taken from it. A stored row made under a value of `[vary.env]` that the
settings no longer list is still read: the hunt knows every value its own `hunt.json` has
recorded, as well as the ones listed now. A run of an arm on no cases, or on a case named
twice, is refused before anything runs. A store that cannot be read, such as a row's file cut
short or a manifest that is not JSON, is a `HuntError` in one line that names the store, from
`stored`, `budget`, `control`, `run_arm` and the stages built on them, and the commands refuse
with it (exit 1) before any run.

**Break decides every row.** Each run goes through the applier and the failure check. Its row's
outcome is `ok` or `failed`: an agent that raises is a `failed` row with the kind `crashed`, and
a run past `run_seconds` is `failed` with `hung`, so neither is lost as a row with no outcome.
Only a run Break could not count has none, and it carries one line saying why, with the type of an
error and none of its text. A tool that never
returns is cut off at the run's limit, when the hunt runs on the main thread of a program on
macOS or Linux; from another thread a run past its limit is still `hung`, by its session's clock
and the measured time, once it comes back. The cut-off uses the program's alarm (`SIGALRM`) for
the length of the run, and after each run the program's own handler and its own timer, with
what it had left, are as they were.

**What a row holds.** The cell is the case, `{"case": "<id>"}`, so two arms line up case for
case whatever their conditions; a search or shrink row's cell is the case and the condition's
name. The row's extra facts hold the run's record under `poisson_break` and `case_id`, and
nothing of your target's own: no prompt, no reply, no tool result. A row stored by 0.3.6 or before
that was not counted may hold such text in its one line of error, as it was written then. The seed is Prove's, from the
arm's salt and the cell. The salt is `[search] seed` and the arm's own word, so no two arms of a
hunt share a seed, and the same settings give the same seeds under any hunt name. A value of
`[vary.env]` is added to the case your target is handed, under the setting's own name.

**The three caps.** `[search] runs` counts the control, search and shrink rows, runs not counted
among them. It holds the hunt only: a confirm stage and a recheck may take more runs than it, are
stopped by `dollars` and `hours`, and name those two on their plan's `cap` row. With prices in `[limits]`, the next run is priced
at the dearest run the hunt has stored, and a stage stops before a run that could pass `dollars`;
the first run of a hunt always runs. `hours` is the stored runs' seconds, summed, so opening a hunt again does not start the
clock again. A stage that stops short raises `HuntStopped`, which says why (`runs`, `dollars`,
`no token count`, `hours`, `not counted`, `refused` or `tools`), in which arm, and how many rows
the arm keeps. At `dollars` and `hours` its line names the setting to raise and what it is now, since the
same command would stop there again; `hunt`, `confirm`, `recheck` and `rate` print the command that then
goes on, with `--yes` where you gave it.
It also stops when more than a tenth of an arm's runs could not be counted, judged after every
run once ten are stored, and when the agent calls a tool `[tools]` does not class: that run is
not stored, so that it is made once the tool has a line. The tenth is judged over the runs
stored since the hunt was opened, so once the cause is mended, opening the hunt again goes on
from where it stopped, with the runs not counted kept as they are.

**Runs that were not counted are said beside every count of a hunt.** The first line of `hunt` has how many, as in
`no condition failed more than the control in 12 runs, 5 of them not counted`, and a `not counted` row has a line
for each stage and condition with how many of its runs and why, the first three of many. A hunt that stopped and
`findings` have that row too. A condition counts as tried on the cases it has a counted run of, and a share that
failed is of the counted runs. Under `--json` the key `not_counted` lists every one of them, each with `stage`,
`condition` (empty for no change), `runs`, `not_counted` and `why`, a mapping of each line that says why to its number
of runs. A candidate, a condition left out and a case in `findings` have their own `not_counted` beside `runs`, which
is every run made. Where every run was counted there is no such row and no such key.

**An arm with no run counted.** An arm of fewer than ten runs ends before the tenth is judged. One
that ends with none of its runs counted stops `hunt`, `confirm` and `recheck` where it ends, in the
same line and with exit 3, since nothing can be read from it: it is never `nothing found` or
`nothing confirmed`. All its runs are made, so going on with the hunt would not make them again.
Once the cause is mended, the `next:` line of `hunt` and `confirm` starts a new hunt, and `recheck`
begins its next one. A finding's reference arm is the exception: the finding is written by then
and stands, so the `next:` line gives the stage's answer. An arm with even one run counted is
judged as any other. In a program of your own, `control` and `run_arm` hand such an arm back as it
is, `check_counted(hunt, arm)` stops at it, and `HuntStopped.final` is true where the same hunt
would stop there again.

**A run with no token count.** A run that crashed, hung or was cut off gives no count, and some
agents give none at all. A count is a number for both `tokens_in` and `tokens_out`, whatever
library's number it is; one side alone, or text, is not one. The exception is a side priced at
0, which needs no count: a run that gives the other side has given its count, and its cost is
known. Break prices a run with no count at the dearest run of the hunt that gave one, and at
least at the side it gave, so for these runs the cap is held on estimates: one that really cost more than every counted run can take the hunt
past `dollars` by the difference. A counted run that cost nothing prices nothing. While no run's
count has cost anything there is nothing to price by, and with a cap in dollars the hunt stops for
`no token count`, before its next run: once one run came back without a count, or once ten runs
have given none. A crash alone does not stop it sooner, and a hunt whose runs all gave their count
goes on whatever they cost. Hand back both counts, or take the prices and the cap out of
`[limits]`, and go on with the same hunt: the first run of each opening is made whatever the
stored runs gave, and the hunt is judged again with it. An agent mended to give its count goes
on, the stored runs priced by the new ones, and one that still gives none is stopped again after
that one run. `confirm`, `recheck` and `rate` hold to the same, by every run the hunt has stored. A total with such runs in it is printed as `at least $0.16: 6 runs gave no
token count`, and one that nobody could price as `cost unknown`. Under `--json`, with prices set,
the result of `hunt`, `confirm`, `recheck` and `rate` holds the total as `dollars`, over every run
the hunt has stored and null where nobody could price them, and the number of runs with no count
as `no_token_count` when it is not 0; `confirm` and `recheck` print the same total on their
`spent` row, after the number of runs the hunt has stored. The control's cost of a run is the mean of the runs
that gave a count.

**Stopping loses nothing, and the same calls go on.** A run is stored the moment it finishes, so
Ctrl-C, a cap or a killed process loses nothing finished. Open the hunt again with
`open_hunt(..., name="refund-agent-1", existing=True)` and make the same calls: a run the arm
already holds is not made again and its stored row is handed back, so exactly what is missing
runs, on the seeds it would have had. The settings handed in apply from then on, so a raised
cap lets a stopped hunt go on; the seed and the cases must be the hunt's own. `hunt --hunt NAME`
does this: its search starts again from where the search started, with the control's runs and
the runs the control left, on a generator from `[search] seed`, and reads `proposals.jsonl` back
as it goes (How Break searches), so a hunt stopped at any run, in its control, its search or its
shrinking, ends with the same runs, candidates and result as the same hunt left to run.
`h.rows("search")` reads back only: the rows the hunt holds of one arm, whatever the settings
say of their conditions now.

**Asking a hunt, with nothing run.** Beside `open_hunt` and the stages, `poisson_break.hunt` has
these. Each refusal is a `HuntError` of one line:

| Name | What it gives |
|---|---|
| `h.kind` | `hunt`, or `rate` for a folder that holds a rate |
| `h.tools` | each tool's line by the tool's name, as `allowed` takes it for `tools` |
| `h.rows(arm)` | the stored rows of one arm, by its word |
| `h.landing(arm, condition)` | in how many of the arm's runs the condition, given as `run_arm` takes it, [reached the agent](#in-how-many-runs-a-change-reached-the-agent) |
| `h.none_counted(arm)` | whether the arm holds runs and none of them was counted |
| `h.runs_not_counted()` | the control, search and shrink runs that were not counted: for each `stage` and `condition` with some, its `runs`, how many were `not_counted`, and `why`, each line that says it with its number of runs |
| `h.outcomes_counted_ok()` | each outcome the agent reported that may be a failure and is counted as none, with how many of the hunt's runs ended so, the most first; for a rate, `failed` alone |
| `h.budget().no_token_count` | how many stored runs gave no token count and are priced by an estimate |
| `check_loads(settings, capabilities)` | nothing, or the refusal of a check of your own or a stand-in that a run could not use |
| `check_changes(settings, capabilities)` | nothing, or the refusal of settings that let a hunt change nothing |
| `check_control(h)` | nothing, or `NotAsMade` where the control was made with other repeats than the settings ask for now |
| `read_control(h)` | what `control(h)` says of a control that is finished, for a plan: it runs nothing and writes nothing |
| `control_repeats_made(settings, name)` | how many times each case the control of the hunt `name` was made for, whatever the settings ask for now, or `None` for a hunt with no control yet |
| `unfinished(h, name)` | why the last `hunt`, `confirm` or `recheck` on the hunt has not done all it had to do, in a clause, from its [`commands.json`](#what-another-tool-may-read); `None` where it has, or where the file says nothing of one. Asked of `hunt`, it is `HuntStopped` where the control has made all its runs and none was counted, since the hunt would stop there again |
| `check_counted(h, arm)` | nothing, or `HuntStopped` where the arm holds runs and none of them was counted |
| `refuse_a_rate(settings, name)` | nothing, or `HoldsARate`, whose `name` is the rate's, where that folder holds a rate |
| `passed_over(settings, latest)` | why a hunt that may be newer than `latest`, the one `latest_hunt` names, could not be read, or `None` where there is none; of the rates alone, where `latest` is the one `latest_rate` names |
| `control_cost(settings)` | what one control run of the target cost in the hunt made last, as the hunt's name and dollars, or `None` |

**Your agent, as a plain Prove target.** `RolloutTarget(fn, tools=[...])` drives a function
`fn(cfg, seed) -> Episode` whose tools are wrapped with `wrap`, and `load_target(settings)` makes
one from `target.entry`. `cfg` is the case's own mapping, with none of Break's keys. The
episode's `outcome` is your target's own outcome, kept beside Break's verdict, and its `meta` may
say more, each optional: `reply`, `tokens_in`, `tokens_out`, and `ended = "limit"` for the
agent's own step limit. Any other way in is an object with the same five members (`kind`,
`framework_versions`, `tools()`, `capabilities()` and `run()`), handed to `open_hunt` already
made.

## How Break searches

After the control, a hunt asks a strategy what to try. `poisson_break.search` holds the two
strategies that learn nothing, the stage that runs any strategy and holds it to the same rules,
and what a hunt then does with what came back. Nothing in it runs an agent or stores a run: the
runs go behind a callable it is handed, and `poisson_break.hunt.run_search` is the one a hunt
hands it:

```python
from poisson_break.hunt import run_search
from poisson_break.search import SeenRun

def run(entries):
    return [SeenRun(condition=row.condition, case=row.case, seed=row.seed, outcome=row.outcome)
            for row in run_search(hunt, entries)]
```

```python
import random
from poisson_break.search import Seen, allowed, coverage, load_strategy, score, search_stage

catalogue = allowed(vary={"tools": ["error", "timeout", "lost_reply"], "inputs": ["typos"], "max_call": 3},
                    tools={"lookup_order": "read", "issue_refund": {"class": "write", "repeatable": True}},
                    capabilities=target.capabilities())
seen = Seen(control={"c1": {"lookup_order": 2, "issue_refund": 1}, "c2": {"lookup_order": 1}},
            runs=control_rows, proposals=(), budget=340, catalogue=catalogue,
            set_aside=(), cases_per_condition=4)

stage = search_stage(load_strategy("screen"), name="screen", seen=seen,
                     rng=random.Random(20261005), run=run, log="proposals.jsonl")
stage.log                          # every proposal in order, and what became of it
stage.stopped                      # None, or why the stage was stopped
score(stage.seen, condition)       # its share of failed runs, less the control's on the same cases
coverage(stage.seen)               # what was tried, and what was not looked at
```

`Seen` is all a strategy is shown, and it is read-only: the control's map (for each case, each
tool and the most calls of it in one control run), every run so far with its condition, case,
seed and outcome (`ok`, `failed` or `not counted`), every proposal so far, the runs left, what the
settings allow, the cases set aside for failing every control run, and how many cases a condition
runs on. `allowed` works out what the settings allow by asking a real session, so `lost_reply` is
offered only on a tool that is safe to repeat and an `off` tool is not offered at all. Its
`refuses(condition)` gives the line that says why the settings do not allow a condition, and `None`
for one they do. `run` takes
the entries to run, each with its `condition`, its `cases` and its `selection`, and returns one
`SeenRun` for each run.

| Strategy | What it proposes | Probability | `probability_kind` |
|---|---|---|---|
| `screen` | every single change the control's map makes reachable, each once, in a fixed order: every tool and every fault once, as early as that can be done; every input operator and every listed value of a setting; the rest of the first call of each tool; then the second call, and so on up to `max_call` | 1 | `fixed_order` |
| `random` | single changes and pairs of them, as one set, drawn uniformly and never twice | 1 over the size of the set | `first_draw_no_repeats` |
| one of your own | what it likes | what it says | `strategy_own` |

`probability_kind` is the word the search's line in `hunt.json` holds for it, one of
`poisson_break.distribution.PROBABILITY_KINDS`, for the strategy the search was begun under; a row
drawn under another since has that one's word, which `base_probability` gives. Every other arm's line holds one too: `not_drawn`
for the control, shrinking, a confirm stage, its reference runs and a recheck, which run what they
are told to, and `each_draw` for a rate. None of a search's probabilities is how often the condition
is met: that is the mix's to say.

Neither `screen` nor `random` looks at an outcome, and neither proposes a by-rate change, a fault on every call, or a change to
the conversation or the model's own calls. A change is reachable when a case that is not set
aside calls that tool that many times. `random` leaves out a pair that could not be drawn to any
purpose: two changes on one call of one tool, two values of one setting, and a pair no one case
can hold.

**What the stage holds every strategy to.**

- No condition runs twice. A condition is written canonically before it is compared, so a second
  spelling is a repeat, and the empty condition is a repeat of the control. A repeat is logged
  `dropped` and costs no run, and a batch with nothing new ends the stage.
- Every proposal is logged before its run with the strategy's name, its reason and the
  probability it gave the condition, above 0 and at most 1. A run picked by a search is not a
  random sample, and the probability is what lets a rate be counted from searched runs later; it
  goes into each run's record. With `log` given, each proposal is one JSON line in that file, and
  `read_log` reads the file back as the same entries. Where a setting's own name holds `=`, hand
  it the `[vary.env]` table as `env`: the name alone does not say where the setting's name ends.
- A bad proposal refuses its whole batch before any of it runs: no probability or one outside
  (0, 1], a reason that is not one line of text, a return that is not a list, a condition the
  catalogue could not have written, or a change outside what the settings allow, which the
  refusal names. A range of calls is held to `max_call` by its last call too. The batch is logged `refused` and the stage stops with what it had, in
  `stage.stopped`.
- A strategy that raises stops the stage with what it had. Ctrl-C passes through, and so does
  anything `run` raises.
- A condition runs whole or not at all, on `cases_for` it: cases not set aside on which the map
  says every tool change can land, drawn with the stage's generator, fewer when fewer fit. What
  the runs left cannot pay for is logged `not run` and ends the stage. What no case can take is
  logged `not run`, spends nothing and does not end it. `reserve` holds runs back for shrinking.
  `stage.out_of_runs` says whether the stage ended for want of runs, with none left to ask the
  strategy with or too few for a condition it proposed.
- A condition is known by its runs. A proposal in `seen.proposals` logged `run` with no run in
  `seen.runs` is not a repeat: proposed again, it runs.

**A stage taken up again.** A `log` that already holds entries is the stage as it was made
before and stopped. Make the stage again with the same arguments, `seen` as it stood when the
stage first started and the generator on the same seed, and it goes on: each batch it makes as the
log has it is not written again, and `run` is handed it as before, so `run_search` hands back the
rows it holds and makes only those it lacks. `screen` and `random` are asked the same questions in
the same order, so they propose what they proposed, the generator gives the same draws, and the
stage ends where it would have ended had it never stopped, after any number of stops. From the
first batch that differs from the log, because the settings or the strategy changed, every entry
the log holds and the stage has not made is taken as made: each logged `run` is handed to `run`,
so a proposal logged before its runs were made has them, and each entry is among the proposals
the strategy is shown. The batch that differed is judged against them, and the stage goes on,
writing after the log's last line; a proposal that does not run and is in the log already is not
written again. `run` may hand back fewer rows than a logged entry asks for, those it holds and none
that the settings now rule out; an entry they allow that comes back short ends the stage, for want
of runs. A last line cut short, which a process killed while writing
leaves, is taken off the file first, and written whole if the stage makes that proposal again.

**A strategy of your own** is any object with `propose(seen, budget, *, rng)` that returns a list
of `Proposal`. It is named in the settings by its import path, loaded by `load_strategy` before
anything runs, and goes through the same door as the two above:

```python
from poisson_break.changes import parse
from poisson_break.search import Proposal

class FirstCalls:
    def propose(self, seen, budget, *, rng):
        tools = sorted({tool for reach in seen.control.values() for tool in reach})
        return [Proposal(condition=parse(f"tool:{tool}#1=error"), reason="every first call",
                         probability=1.0) for tool in tools if not seen.proposals]
```

```toml
[search]
strategy = "my_app.search:FirstCalls"
```

A path that cannot be loaded is one line, whatever went wrong: a module or a name that is not
there, an import that raises, a class that needs arguments, a thing with no `propose`, a `propose` that is
`async def`.

**A strategy of your own in a hunt taken up again.** Break keeps none of a strategy's state: it
makes the strategy again and asks it the same questions in the same order. One whose proposals
follow only what it is shown, the budget, the generator it is handed and its own earlier answers
is taken up as `screen` and `random` are, and ends where the same hunt left to run ends. One that
draws on anything else, such as a generator of its own, the clock or a file, is promised less:
every proposal its log lists has its runs, no stored run is made again, and the result counts
every stored run; from where it first proposes otherwise, the hunt goes on with what it proposes
now, so its end may not be the one the same hunt left to run would have reached.

A strategy declares no version; one that cares compares the strategy interface's version constant, named
in [Adding a strategy](extending/strategy.md), which is 1.

**Shrinking.** `shrink(condition, failures=..., calls=...)` makes a candidate smaller.
`failures(condition)` runs a condition on the candidate's cases and returns how many of those runs
failed. Each change is taken out in turn, and the smaller condition is kept when it fails at least
as often as the candidate did, less one run, and failed at least once: where nothing smaller
failed, the candidate stays as it was found. The line stays at the candidate's own count, so a
run lost at each step cannot add up. A fault on every call (`#*`) is tried as each single call the
tool reaches, and the first that holds the line replaces it. `tries` caps the calls of `failures`.
A candidate of one change that is not on every call costs no run.

**Coverage.** `coverage(seen)` says what a hunt looked at and what it did not, as data: the
reachable single changes tried and untried for each tool and each fault, the tools no case
called, the tools called more often than `max_call`, the faults the settings turn off, the cases
set aside, and how many reachable single changes and pairs have no run. Tried means it has a run:
a proposal that was dropped, refused or not run does not count, and a pair is not a try of either
of its changes.

`hunt --json` holds the second half of it in `not_looked_at`:

| Key | Holds |
|---|---|
| `faults_off` | the faults the settings turn off |
| `no_fault` | the tools no fault was put on: each that is `off`, or takes none of the faults turned on. The key is there only when there is one, and never with every fault off |
| `never_called` | the tools no case called |
| `past_limit` | for each tool called more often than `max_call`, the most calls of it |
| `set_aside` | the cases set aside |
| `singles_untried`, `pairs_untried` | how many reachable single changes, and pairs of them, have no run |

## Confirming findings

A hunt ends with candidates: conditions that failed more than the control in the few runs a
search gave them. A candidate is not a finding. `poisson_break.confirm` tests the candidates
properly, writes the ones that hold as findings, and checks a fix against them later.

```python
from poisson_break.confirm import confirm, recheck, replay, write_candidates

write_candidates(hunt, candidates)        # best first; kept in the hunt's candidates.json
done = confirm(hunt)                      # runs the confirm stage, then the reference runs
for tested in done.tested:                # every candidate, with its verdict
    print(tested.number, tested.condition, tested.verdict, tested.note)
for finding in done.findings:             # only the confirmed ones
    print(finding.number, finding.condition, finding.rate, finding.control_rate)

replay(hunt, 1)                           # finding 1 once more, nothing stored
recheck(changed)                          # the hunt opened again on the agent as it is now
```

**The design is fixed before the first run.** One control arm runs every case the control did
not set aside, `repeats` times, with no change. One arm for each candidate runs the same cases
the same number of times under that candidate. Every case is in every arm, so no case is chosen
for having failed, and all the arms are on seeds no earlier stage used. The candidates share the
one control arm. `design(candidates, settings, control)` works the design out and runs nothing:
its cases, its arms (`confirm-control`, then `confirm-1` for the first candidate), and its cost,
which is `plan_confirm`'s: (1 + candidates) × cases × repeats, and cases × repeats more for each
finding's reference run. `confirm` writes the design to the hunt's `confirm.json` before the
stage's first run, and a stage that stopped is taken up again under what was written, whatever
the settings say by then.

**Break computes none of the numbers.** The arms are Prove runs in the hunt's store. Each
candidate's arm is put to Trace once, against the control arm:

`python -m poisson_trace fix-check OLD NEW --inputs all --event failed --max-mde X --store STORE --json`,

run with the Python Break runs on, in the hunt's folder, `X` being the settings' `max_difference`.
What Break reads is the JSON document Trace prints, never its exit code: the difference in
failure share with its interval, the p-value of its one exact test stratified by case, the
verdict, the direction, and how many repeats would decide. The candidates are tested together,
so their p-values are adjusted together with Prove's `bh`, at the settings' `q`. A failure share
is two of Trace's counts divided, and that is all the arithmetic in the module.

**The verdicts,** one for each candidate, in a `Tested`:

- `confirmed`: Trace says *different*, the candidate's arm failed more, and the adjusted p-value
  is at or under `q`;
- `too small to tell`: Trace says so, and `repeats_needed` is Trace's count of repeats that
  would decide, or `None` where it gives none, and where the control failed every run: no candidate can
  fail more than that, however often it is run. `confirm` then opens with how many runs the agent failed
  with nothing changed, and its `next:` line is `poisson-break doctor --run`;
- `not confirmed`: anything else, with a `note` where there is something to say: `failed less`
  when the candidate's arm failed less than the control, `not after the correction` when Trace's
  *different* did not hold across the candidates, and `nothing to compare` when no case has an
  outcome in both arms, in which case the candidate has no numbers and is left out of the
  adjustment.

`no_outcome` names the cases with no run that has an outcome in one of the two arms, read from
the stored rows, beside Trace's own count of what it left out (`left_out`). An arm in which more
than a tenth of the runs were not counted stops the stage, as it stops any arm, and so does one
that ends with no run counted. `landing` says
[in how many runs the change reached the agent](#in-how-many-runs-a-change-reached-the-agent).

**Asking again.** `confirm(hunt, repeats=N)` after a *too small to tell* is a new confirm stage
of only the candidates the latest stage called *too small to tell*, with its own control arm
(`confirm-2-control`, `confirm-2-<candidate>`), on new seeds. It is read on its own: its runs
are never pooled with the earlier stage's, because adding runs until a test passes makes the
test mean less than it says. `confirm(hunt)` on a stage that is finished runs nothing and gives
the same answer. `finished_stage(hunt)` gives that answer without running or writing anything,
and `None` while the latest stage has runs, findings or reference runs left to make.

**A finding** is a confirmed candidate, numbered within the hunt from 1 in the order confirmed
and written to `findings/<n>.toml`: the condition by name, the failure share under it and under
the control, Trace's difference and interval, the p-value, the adjusted p-value and `q`, the
failure kinds and the signals counted over its arm, whether a failed run was judged by your own
check, the cases Trace flagged and left out, the cases, the repeats and the two arms, its
reference arm, the command that replays it and the Trace command for its full report. The file
is plain TOML that can be committed. Its Trace command holds the store's path from the folder
`confirm` ran in, where that folder holds the store, and the full path where it does not;
`short_command(command)` gives any such command that way. `read_finding(hunt, n)` reads the file
back as the finding it was written from, with the full path in its `trace`, whichever of the two
the file holds. That command is made from the hunt's `confirm.json`: without the file `trace` is `""`,
and null under `--json`. `read_findings(hunt)` reads every finding the hunt has a file for, in number
order, and one file that cannot be read as a finding refuses the whole call. A candidate that
is not confirmed never gets a file. Each confirm stage is written to `confirm.json` with the
`q` and `max_difference` it was begun under, and is judged under those however the settings
read later. `read_stages(hunt)` reads the stages written, in order, each a `Stage` with the rows
the store holds of each of its arms, and runs nothing.

**The finding file is stable.** Its first key names its shape, `poisson_break.finding/1`.
`poisson_break.finding/1` is stable: within one schema number no key is renamed or removed, and
keys are only added. A key keeps its meaning within one number. A key a finding may leave out
stays one it may leave out: `rate`, `control_rate`, `difference`, `lo`, `hi`, `p` and
`adjusted_p` are written only when the finding has that number, since TOML has no null, and
every other key is in every finding. A change that breaks any of this is
`poisson_break.finding/2`. A reader should pass over a key it does not know.

**The reference run.** A finding is selected for having failed more than the control, so its
confirm-stage share overstates how often it fails. Each finding therefore gets a reference arm,
`reference-<n>`: the same agent under the finding's condition, every case again, on fresh
seeds. `confirm` runs them at its end, each finding's file written first, and `reference(hunt)`
runs whatever is missing of them after a stop. `references_left(hunt)` says how many runs that is once
the stage's own arms are whole, and runs and writes nothing.

**Replay.** `replay(hunt, 1)` runs finding 1 once and stores nothing. It runs on the first of
the finding's cases with the most failed runs in its confirm arm, on the seed of that case's
first failed run, so an agent that decides by its seed fails the same way; `case=` picks another
case, on the seed of its first run. Where the hunt's folder holds none of the arm's runs, as a fresh
clone of `hunt.json` and `findings/` does not, it takes the first case Trace flagged, which is the first of
the finding's `flagged`, or the first of its `cases` where that is empty. The seed is that of the case's
first run in the arm, worked out from `hunt.json`. The command says in a note which case that is.
There `replay` counts as a failure all that `recheck --fixed` does, from Python too, and refuses where a
case of the finding is no longer in the case file. It hands back the outcome, the kind and every call in order
with the change applied to it, and one line of error (`Replayed.error`): for a run that was not
counted, the run's own in full, and for one that crashed, the error's type, its message, and the file
and line it came from, `KeyError: 'status' (agent.py:31)`. The line is the last one the error came
through in your own code: not Break's, not the standard library's, not an installed package's unless
your agent is one. For a group of errors, as a task group raises, it is the line of the first error in
it, or of the group where that one never passed through your code. A file is named from the folder the
command started in. `error` is `None` for any other run, and it is the command's `error` row and its
`error` under `--json`. An error's message can hold what the agent read, so Break writes it to no file.
The command says of each call whether the real tool ran: `yes`, `no`, or `no, its
stand-in did` for a tool with a `stand_in`, which is never called itself. Under `--json` each of the
`calls` has `real_ran`, true when the tool or its stand-in ran, and `stand_in_ran`, true when it was the
stand-in. `Replayed.reported` is the outcome your agent itself reported. Where it is `failed` and the
settings do not list that word, it does not fail the run. Where no other check does, the first line, an
`outcomes` row and `outcomes_counted_ok` under `--json` say so. `Replayed.applied` says of each change of
the finding whether it [reached the agent](#in-how-many-runs-a-change-reached-the-agent) in this run.

**Recheck.** After the agent is changed, open the hunt again on it and call `recheck`. Each
finding's condition is run over the cases and repeats of its reference arm, in the arm
`recheck-<n>-<finding>`, Trace compares the reference arm with the new one, and the p-values are
adjusted across the findings as the confirm stage adjusts them. Each finding gets one of four
phrases, read from Trace's verdict and direction: `fails less`, `fails more`,
`no significant difference`, `too small to tell`. *Different* stands only at an adjusted
p-value at or under `q`. `gap_days` is the time between the two runs as Trace gives it, since a
hosted model may have changed in between; `recheck(hunt, old=target)` runs the old and the new
agent now, side by side (`recheck-<n>-<finding>-old`), and compares those two instead. A recheck
that stopped is finished before a new one is begun. A finding whose reference arm ended with none
of its runs counted has nothing to be compared with: it is left out, with no run made for it, and
the command names it as `not rechecked` in its plan and its result, under `--json` in
`not_rechecked`. Where that is every finding, `recheck` is refused before any run. With `old` no
finding is left out for its reference arm. A finding left with no case that has a counted run in
both arms, once they ran, is named in the result the same way, and the others are compared; where
that is every finding, `recheck` ends with the reason `trace answer`, its runs kept. The command's first line counts the findings that fail less and, where any
fail more, those before them. Where the agent ended new runs as `failed` that were counted as no failure
the line ends by saying how many of the new runs, and an `outcomes` row and `outcomes_counted_ok` under
`--json` say it too; on a `Rechecked` they are `ended_failed_now`, and those of the runs it was compared
with `ended_failed_before`. No phrase and no exit code moves for them. A second table, `landed` with `before`
and `now`, says [in how many runs of each](#in-how-many-runs-a-change-reached-the-agent) the finding's
change reached the agent. It prints one `next:` line, Trace's report on one finding: one that
fails more, else one that fails less, else one that did not change; and under `--json` every
finding's, in `next`. A `--check` that failed has a `check` line, its last before `next:`, that names
the findings that failed it. `planned_recheck(hunt)` says what `recheck(hunt)` would do now, its
findings, those left out and its number of runs, and runs and writes nothing; it is refused as
`recheck` is where a reference arm has runs missing, where the hunt has no stored run to compare with,
as in a clone, or where an earlier recheck was begun the other way.

**Holding a fix.** `poisson-break recheck --fixed` asks whether each finding's fault breaks the agent as
it is now. [In CI](recheck.md#in-ci) is how to use it; this is what it does.

- **It runs** every finding's cases with nothing changed, then each finding's cases with its own fault. A
  case is run as often as `confirm` ran it, and at least 4 times for one finding held, 5 for two to six
  and 6 for seven to 23. The rule: the fewest runs at which one case that fails every time with the fault,
  and never without, is told from chance once the p-values are adjusted. `--repeats N` sets the count.
- **It reads** `break.toml`, the case file, the hunt's `hunt.json` and its `findings/`, and compares with
  no earlier run. In the folder that hunted it reads the control's runs too, for the plan's estimate alone.
  A case added to the case file since the hunt is no matter. The runs are on seeds made from `[search]
  seed`, so the same files give the same seeds.
- **It compares** the two sets with Trace's `fix-check`. The p-values are adjusted with Prove's `bh`
  across the findings held; those excepted, and those that are `not checked`, are left out of that.
  `breaks the agent` is *different*, failing more, at an adjusted p-value at or under the `q` in the
  finding's file. Failing more without that is `too few runs to tell`. Which way they differ is Trace's to
  say for both: it goes case by case, so where some runs were not counted the plain counts beside it can
  lean the other way.
- **A failure** is every outcome, check and `never_call` tool that `[fails]` lists now or that the hunt's
  `hunt.json` holds, and `failed` whether listed or not. That file holds what `[fails]` listed when the
  hunt was made and each time `hunt`, `confirm` or `recheck` without `--fixed` added runs to it. A word
  that came and went between two builds is in neither. The numbers in `[fails]` are today's.
  A check or a signal in that file that Break does not know is refused before the plan.
  Where `over_budget` was taken out together with its two numbers, the hunt's last numbers hold. A word that
  left `[fails]` and still counts is named in a note when the check fails.
- **It needs one hunt.** With no `--hunt` it takes the only hunt that has findings, and refuses where there
  are two or more. A rate is passed over.
- **Runs not counted.** More than one run in ten of a set stops it, exit 3: of the runs with no fault, or
  of those with the fault of a finding that is held. A finding that is excepted is then `not checked,
  excepted`, and the others are checked. In a set under that limit, more than one in ten of the runs of
  one case, with the fault or without, leave every finding that has the case `not checked`.
- **An agent that is down** is never green. A case that gets through no run with no fault, since each
  failed, crashed or was cut off, leaves every finding that has it `not checked`, whether `[fails]` lists
  `crashed` and `hung` or not. With the fault, a crash goes by `[fails]`.
- **It keeps** its runs in `break-runs/<hunt>/fixed/`, a Prove store of its own, for the last call only.
  The hunt's folder is otherwise not written to, its runs count toward no cap here, and the runs made here
  count toward none of the hunt's. A folder of that name that holds a hunt is refused, by its name, and
  left as it was.
- **It ends** with one command to run next. After a fault that breaks the agent it is `replay`, with
  `--case` where the case `replay` would take by itself did not fail in these runs: the case that failed
  most, the first of them.

In a job of GitHub's, where the variable `GITHUB_ACTIONS` is `true`, each finding whose note says to take it
off `--except` is also a line `::warning::…` on stderr, which GitHub shows with the run. It moves nothing
else: not the exit code, and not stdout, under `--json` too.

With `--strict` the check also fails where a finding is `too few runs to tell`, and where a fault landed in
no run. `--old` beside `--fixed` is refused, `--check` beside it adds nothing, and `--except` and
`--repeats` are refused without it.

Under `--json` the plan is `poisson_break.fixed-plan/1` with `hunt`, `findings`, `excepted`, `runs` and
`dollars`, and the result is `poisson_break.fixed-result/1`:

| Key | What it holds |
|---|---|
| `hunt`, `strict`, `excepted` | the hunt held, whether `--strict` was given, the numbers in `--except` |
| `passed` | what the exit code says: true at 0, false at 4 |
| `clean` | `failed` of `counted` runs with no fault |
| `notes` | the lines printed as `note:`, less the one on calling your tools for real |
| `findings` | one object for each finding, in the order of their numbers |

Each of `findings` has `number`, `condition`, `verdict` (`breaks the agent`, `too few runs to tell`, `stays
fixed` or `not checked`), `excepted`, `why` (null unless `not checked`), `failed` of `counted` runs with
the fault, `failed_clean` of `counted_clean` runs of the same cases with none, `landed` (the runs the
fault took effect in), `p`, `adjusted_p` (null for one that is not held), `run` and `trace`, the command
for Trace's full report. What was not run, or not compared, is null. A stop has `hunt` and `reason` instead.

From Python it is `poisson_break.fixed`:

```python
from poisson_break.fixed import plan_gate, run_gate
from poisson_break.hunt import failing, load_target, made_hunt, open_held
from poisson_break.settings import load, read_cases

settings = load("break.toml")
hunt = open_held(settings, target=load_target(settings), cases=read_cases(settings.target.cases),
                 name="refund-agent-1")
gate = plan_gate(hunt, made_hunt(settings, "refund-agent-1"),
                 counts=failing(settings, "refund-agent-1"), excepted=[2])
gate.runs                                 # how many it will make; nothing has run yet
done = run_gate(gate)
done.passed, done.sentence                # what the command's first line says
for one in done.findings:
    print(one.number, one.condition, one.verdict, one.why)
```

**Trace is required, at 0.1.0 or later.** Before any run of `confirm` or `recheck`, Break asks
Trace for its version and then for a check of two small runs it writes in a temporary folder.
`TRACE_VERSION` is the oldest Trace Break reads, `"0.1.0"`; a later one is read too. Versions
are compared in PEP 440's order, so `0.2.0rc1` is later than `0.1.0`, and `0.1.0rc2` earlier.
The document Break reads is `poisson-trace.fix-check/2`, which Trace keeps stable: within that
number no key is renamed or removed. Trace missing, older than 0.1.0, at a version Break cannot
read (one with a local label such as `0.1.0+local` among them), or printing a document under
another schema name is refused there, with nothing run and nothing stored. The two commands ask
before they show their plan, so the refusal comes in its place, with `--dry-run` too.
`check_trace(hunt)` asks the same on its own. When Trace refuses
to compare two runs it prints nothing on stdout, or one document whose `verdict` is `refused` or
`stopped`; Break reads either as the refusal, whatever that document's schema. A candidate with
no case left to compare is then `nothing to compare`, and a refusal while there are cases to
compare is `trace answer`. Break requires Trace on every
Python it installs on, 3.14 included, so Trace is missing only where Break was installed without
its requirements; the refusal for no Trace is then the same on every Python. `trace_installed()` gives the version of the Trace
installed beside Break, or `None`, and whether `confirm` and `recheck` take that version; it
asks Trace for its version and nothing else, and is what `doctor` reads. Every refusal of the
module is a `ConfirmError` with
a `reason`: `trace missing`, `trace version`, `trace schema`, `no candidates`, `no control`,
`nothing to ask again`, `unfinished`, `unknown finding`, or `trace answer`, which is an answer
Break could not read after the arms ran, with the arms kept.

### In how many runs a change reached the agent

A change **landed** in a run when it took effect there, by the run's own record: the agent made the call it
names and the fault was put on it, or the request or the setting it names was changed. A run landed when every
change of its condition did. A hunt that is already on disk is counted from its stored runs, with no new run.

A fault can land and leave the reply as it was: `malformed` does nothing to plain text, and `cut_off` nothing
to a reply that is short enough already. Neither of them, nor `planted_instruction`, does anything to a mapping or
a list that cannot be written out as JSON: one that holds itself, is nested too deep, has over a million parts, or
has a key JSON cannot hold, such as a tuple.
The agent then got its tool's real answer, and the run counts as
landed.

`in 0 of 60 runs` means that no run met the fault, so nothing was tested there. The agent may not have made
that call, a fault that comes at a rate may have been drawn in none of the runs, or Break may not reach the
tool. Break does not know which.

- **`hunt`** has a column `landed`, `in 4 of 4`, over the runs its `failed` column counts.
- **`confirm`** has a second table with a line for each candidate, `in 40 of 60 runs`. **`recheck`** has one with
  a line for `before` and one for `now`. With `--old`, `before` is the old agent's runs.
- **`replay`** has a line for each change of the finding, from the run it made: `first landed on call 2 of
  get_invoice`, `landed` for a change that is on no tool, or `did not land in this run`.

Runs that were not counted are in no number but their own: `in 0 of 59 counted runs · 1 run not counted`. Two
changes have a count for both and one for each: `together in 17 of 60 runs · tool:get_invoice#2=stale in 17,
tool:lookup_order#1=error in 60`. An arm with no counted run has no line.

**The count moves nothing else:** no verdict, no phrase and no exit code. Trace is handed every run of an arm,
those the change did not reach among them. `confirm` and `recheck` print a `note:` for each condition that
landed in no counted run, since those runs do not show what the agent does when it lands. `recheck --old`
prints one, too, where a condition landed in no run of the old agent and in some of the new one's. It names the
agent that made those runs, by their records, and says `the old agent` where they name more than one or none.
Where a fault on a numbered call is what did not land, and the records name one agent, it says what to do about
a copy with a tool of its own, which Break does not reach. It leaves that out for a fault that comes at a rate,
which can miss every run by the draw, and for one that landed in a run that was not counted, which did reach the
tool. Where a finding's file was edited to a condition its reference runs do not have, the line `before` is empty
and the note says nothing of those runs.

**From Python,** `confirm` hands the count back as `Tested.landing`, and `recheck` as `Rechecked.landing_before` and
`Rechecked.landing_now`: read-only mappings with the keys below, and `None` where a program builds the object
without one. `Hunt.landing(arm, condition)` counts any arm, with the condition written in any way `run_arm`
takes it; for one the arm has no run of, every count is 0. `Replayed.applied` is a tuple with a
`records.Applied` for each change, with `applied` and `applied_call`.

**Under `--json`:**

| Document | Key | Holds |
|---|---|---|
| `poisson_break.hunt-result/1` and `poisson_break.confirm-result/1`, each of `candidates` | `landing` | `runs`, the counted runs; `landed`, those the condition landed in; `not_counted`, the runs that were not counted; and `changes`, for each change its name, `change`, and in how many counted runs it landed, `landed` |
| `poisson_break.recheck-result/1`, each of `findings` | `landing_before`, `landing_now` | the same, for each of the two arms |
| `poisson_break.replay-result/1` | `landing` | a list: for each change its name, `change`; `landed`, true or false; and `call`, the first call it landed on, null where it did not land or is on no tool. A run that was not counted has it too |
| `poisson_break.confirm-result/1`, `poisson_break.recheck-result/1` | `notes` | the notes above, as printed, one line each, without `note:`; empty where there is none |

`recheck --fixed` counts the same way, over its runs with the fault, and has the count as its own `landed`.

## Measuring a rate

`poisson-break rate` measures how often the agent fails when the conditions it meets come from a
declared mix. [Measuring how often your agent fails](rate.md) goes through it on an example. This
part has the rules.

### The mix file

`[rate] mix` names a TOML file, by its path from the folder that holds `break.toml`, for a command
and for settings read with `load` in Python alike:

```toml
schema = "poisson_break.distribution/1"
name = "checkout traffic, November"

[weights]
"no change"                      = 94.0
"tool:lookup_order#1=timeout"    = 3.0
"tool:lookup_order#1=error"      = 2.0
"tool:issue_refund#1=lost_reply" = 0.6
"input:typos"                    = 0.4
```

| Key | What it is |
|---|---|
| `schema` | must be there, as above |
| `name` | a label for people, one line of 1 to 80 characters with no `"`, not blank, and with no character that is not seen and formats the text or sets its direction; with none, the file's name is used, and a file whose own name could not be a label asks for a `name` |
| `[weights]` | 1 to 10,000 conditions, each with its weight: a number above 0, at most 10^15, with at most 12 decimal places |
| `[source]` | left out of a file you write. It is kept for weights a program counted from traces, and then holds `kind = "traces"`, `tool`, `version`, `document`, `inputs` and `rule = "share_when_called"`, which Break carries into the hunt's file. No program writes one yet |

A condition is named as anywhere in Break, and must be one the settings allow: a tool that is
`off`, a fault `[vary]` leaves out and a call after `max_call` are refused, naming it. `"no change"`
is a request with nothing wrong. Leave it out and every run has something wrong, which the plan and
the result say. A condition may hold several changes, `"input:typos + tool:lookup_order#1=timeout"`,
may be a by-rate change, `"tool:search~0.03=error"`, and may be on every call,
`"tool:issue_refund#*=error"`. A range of calls, `#1-3`, is held to `max_call` by its last call.
Two by-rate changes on one tool in one condition are refused, since they would not be independent.
So are two changes that can fall on the same call of one tool, such as
`"tool:search#1=error + tool:search#1=timeout"` or a change on every call beside any other on that
tool, since only the first would land there; two values of one `[vary.env]` setting; and one change
written twice in a key. Unknown keys, a weight of 0 and one condition written twice are
refused in one line: by `rate` and `hunt` with exit 1, by `doctor` as `not ready`.

### What a weight is

**A weight is how often the world is in that state when a request arrives, whether or not the
request would have touched what is wrong.** It is not a count of requests that failed. Go by the
call a request reached:

| What is wrong | Written | Its weight, out of 100 | An example |
|---|---|---|---|
| A fault on call k of a tool | `tool:T#k=fault` | Of the requests that made a k-th call to that tool, the share on which that call failed so | 2,000 requests made a second call to `lookup_order`, and it timed out on 200: `tool:lookup_order#2=timeout` is 10. Dividing by the 8,000 that called the tool at all would give 2.5, which is too low |
| An outage that lasts the whole request | `tool:T#*=fault` | Of the requests that called the tool, the share that arrived during it. A request that tried three times is one request | 2,500 requests called `issue_refund`, and 50 arrived while it was down: `tool:issue_refund#*=error` is 2 |
| A steady share of failed calls | `tool:T~r=fault` | How much of the time the tool is like that. Two tools like that at once are one condition with both changes, with the share of the time both hold | `search` fails 3 calls in 100 while an index is rebuilt, 2 hours in 24: `tool:search~0.03=error` is 8.3 |
| The input | `input:operator` | Of all requests, the share whose input was like that | 73 of 18,250 had typos: `input:typos` is 0.4 |
| Nothing | `"no change"` | What is left | |

The rule takes two things for granted, and Break can check neither:

1. **A tool fails as often for one kind of request as for another.** The share measured on the
   requests that reached the call is taken to hold for all of them.
2. **One thing is wrong at a time.** The shares are added up. Where two things go wrong together
   often enough to matter, declare that pair as a condition of its own, with its own share.

**With no mix file, a rate runs on Break's own stress mix:** an equal weight on every single change
the settings allow, each tool and fault at each call up to `max_call`, each input operator and each
value of `[vary.env]`, and no `"no change"`. It is a test of the agent under trouble. It is not your
traffic, the result says so, and it follows `break.toml`: another tool listed is another mix. With
nothing to vary there is no such mix, and `rate` refuses.

### A mix's id

Every mix has an id, the SHA-256 of its conditions and their weights, and every line about a rate
shows its first 12 characters. Weights are made whole and reduced first, so `90` and `10`, `9` and
`1`, and `0.9` and `0.1` are one mix with one id. The order of the lines, the label and the file's
name are not in it. Change a weight, or add or drop a condition, and the id changes. Two conditions
that act alike and are written differently, such as `tool:a#1-2=error` and
`tool:a#1=error + tool:a#2=error`, are two conditions.

The id also covers a number for what the names mean, `CATALOGUE_VERSION`, which is 1. It goes up
when an existing change comes to do something else to an agent, and every id then changes.

**The same id is the same mix. It is not the same experiment.** The id does not cover:

- your checks and the rest of `[fails]`, which decide what a failure is;
- stand-ins, and the `[tools]` lines, which shape what a fault hands back;
- a fault of your own, whose name is in the id and whose code is not. The command says so in a note;
- whether a value of `[vary.env]` is the number 3 or the text "3";
- the way in, which decides what can be changed at all;
- the mark in a planted text, which differs from hunt to hunt;
- the cases, the agent and the model it calls.

### How a rate runs

A rate is kept in a folder of its own, beside the hunts, and `hunt`, `confirm`, `findings`, `replay`
and `recheck` pass over it:

```text
break-runs/
  refund-agent-rate-1/         named from the target and numbered; the number is part of every draw
    hunt.json                  as a hunt's, with `kind` "rate" and the whole mix
    rate.json                  the design, written before the first run, and the result
    commands.json              the last command on this rate: when it began and ended, how, and the rows stored
    store/                     a Prove store
      refund-agent-rate-1-rate/
```

Each of the `draws` runs, 200 unless `[rate] draws` says otherwise, draws one condition by its
weight and, apart from that, one case, each case equally likely. The same pair can come up again,
and is then run again and counted again. The draws follow from `[search] seed`, the rate's number
and the draw's number, so they are fixed before the first run, and a second rate draws others. A
change that does not land, on a tool that request never calls, is a run like any other: a real
request passes a broken tool by in the same way.

The number is failed runs over counted runs, and the range is Prove's Wilson interval at 95%. The
low end is printed rounded down and the high end rounded up. With fewer than five failures, or
fewer than five passes, one end alone is printed and no percentage. How often the printed range or
end holds the true rate depends on that rate and on `draws`: at least 92.8%, at the worst true rate,
for every size we checked from 50 to 10,000.

**A run the agent ended as `failed`** is a pass while `[fails] outcomes` does not list the word, unless
another check fails it. The
number and its range stay those of the failures the settings count, and the line says before them
how many such runs are not counted as failures, as in
`failed in 0 of 200 runs, with 24 that ended "failed" not counted as failures: at most 1.9%`. The
`outcomes` row has the line to set. A rate made by 0.3.9 or before says it too when it is shown
again, and its file is left as it was.

**What to do next** is on the `next:` line, and in `next` under `--json`: `findings` where runs failed and the
last hunt has a finding, `hunt` where it has none or there is no hunt, and `recheck --fixed` where no run
failed. A rate with no failed run beside a hunt that has no finding prints no such line.

**A run that could not be counted** is not left out and not taken for a pass. The low end reads
every such run as a pass, the high end reads every one as a failure, and no single percentage is
printed. Once they pass a tenth of the planned draws, over every time the rate was opened, the rate
ends for good as `no rate`, exit 3.

**A stopped rate gives no number.** `dollars` and `hours` in `[limits]` stop a rate as they stop a
hunt, each rate on its own spending; `[search] runs` does not hold it. So do Ctrl-C and a tool the
settings do not class. `rate`, or `rate --hunt NAME`, then makes exactly the runs that are missing,
under the mix and the number of draws the rate was made with, whatever `[rate]` says by then, and
ends as it would have ended unstopped. A note says where the settings have moved on. A rate cannot
go on once `[search] seed`, the cases or the target are not the ones it was made with, or its mix
holds a condition the settings no longer allow: it is refused, naming which, and stays on disk as it
is.

**A rate that has ended is shown from its own files.** `rate`, or `rate --hunt NAME`, prints what it
came to with the same exit code, runs nothing, and needs neither your agent's code nor `[vary]` to
be as they were. A note says where `break.toml` now gives another mix or another number of draws,
and names `rate --again` only where that would make a rate. Where the agent does not load, Break
cannot tell whether the mix moved and says nothing of it. A `rate.json` whose `result` is not whole
is refused in one line, and `--again` leaves it as it is. So is one of a rate not finished whose `number`
or `draws` is not what the rate was made with. So is the `hunt.json` of a rate, where no rate
there can be read.

**`--again` makes a new rate** under the settings as they are now, on draws of its own. It is refused
while the rate made last can still be finished. Two rates are never added together, and each result
names the earlier rates of the same target and how each ended.

### What the range needs

Every run must be a trial of its own, starting clean. Break draws each run apart from the others and
cannot make your agent's world forget. There are three ways this breaks:

| How it breaks | What to do |
|---|---|
| **The agent remembers.** A cache, a conversation store or a list in a module outlives one run, so run 40 sees what run 39 did | Build the agent anew for each run, or clear it at the start of the function Break calls. `doctor`'s one run cannot see this |
| **A stand-in or a test database is not put back.** The refund issued in one run is still there in the next | Reset it at the start of each run, in the stand-in or in the function Break calls |
| **A real service has a quota.** The first hundred runs pass and the rest are refused because of them | Point the tool at a test service with no such limit, or give it a stand-in |

Where one of these holds, the runs lean on each other, the printed range is too narrow, and Break
cannot tell. The plan says so in its `needs` row and the result in its last line on the range.

### Reading a rate, and a stored run's share, from Python

```python
from poisson_break.hunt import latest_rate, load_target, new_rate, open_rate, read_rate, run_rate

target = load_target(settings)
new_rate(settings, target=target, cases=cases)       # what would be made; nothing is
h = open_rate(settings, target=target, cases=cases)  # makes the folder; name= opens one to finish
rate = run_rate(h)                                   # runs what is missing, and ends it
rate.state, rate.result["sentence"]                  # finished, and the line the command prints
read_rate(settings, latest_rate(settings))           # the same, from its files
```

`new_rate`, `run_rate` and `read_rate` hand back a `Rate`: `name`, `folder`, `number`, `state`,
`mix`, `draws`, `cases`, `seed`, `made`, `kind`, `entry`, `result` and `outcomes_counted_ok`, with
`state` and `result` as `rate.json` holds them, but for the sentence of a rate made by 0.3.9 or
before, which says what the line printed says. `outcomes_counted_ok` is `(("failed", 24),)` where the
agent ended 24 runs so and they were counted as no failure, and empty where none was and until the
rate ends. `open_rate` hands back the open hunt that `run_rate` takes, and
`latest_rate` a name, or `None` where there is no rate; where there are rates and none can be read, it is a
`HuntError`. A stop is a `HuntStopped`, as a hunt's is, and `run_rate(h, on_progress=)` calls what it is
given with the runs made and the runs planned. A mix that is missing or bad is a `MixError`, whose
one line names the key at fault. The rest of what `rate` prints comes from these, which run nothing:

| Name | What it gives |
|---|---|
| `mix_in_force(settings, target)` | the mix the settings give now, declared or Break's own, or `None` where there is nothing to vary |
| `cannot_go_on(rate, settings, target=, cases=)` | why a rate that is not finished cannot be finished under these settings, or `None` when it can |
| `earlier_rates(settings, rate)` | every earlier rate of the same target, oldest first, each as its name and state |
| `rate_spent(settings, rate)` | what the rate may spend and has spent, as `h.budget()` gives it |
| `rate_stopped(name, made, draws, why)` | the line of a rate that stopped before its last draw |
| `faults_from_outside(mix)` | the faults of the mix that Break does not own, whose code the mix's id does not cover |

`poisson_break.distribution` holds the mix itself, as one document of plain data, and runs nothing:

| Name | What it gives |
|---|---|
| `load(path, allowed=)`, `loads(text, file=, allowed=)` | the document of a mix file, held to what the settings allow; `MixError` for one that is bad |
| `default(allowed)` | Break's own stress mix, as the same document |
| `canonical_text(document)` | the text whose SHA-256 is the mix's id |
| `changes_digest(changes)` | the SHA-256 of what a condition changes, by which a stored run is found in the mix |
| `draw(document, seed=, number=, k=, cases=)` | draw `k` of a rate: the condition's name, and the case's place from 0 |
| `plan(document, seed=, number=, draws=, cases=)` | every draw of a rate, in order |
| `statement(failed, counted, not_counted, draws)` | the numbers of a rate that has ended: `rate.json`'s `shown`, `rate`, `low`, `high`, `level` and `method` |
| `sentence(result, document, cases=, ended_failed=0)` | the one line the command prints; `ended_failed` is how many runs ended "failed" and were counted as no failure |
| `SCHEMA`, `CATALOGUE_VERSION`, `PROBABILITY_KINDS` | the document's name, the number for what the names mean, and the words of `probability_kind` |

A search picks its conditions, so its runs are no sample of anything. Beside a mix, each can still be
asked how often its condition is met:

```python
from poisson_break.distribution import base_probability, distribution_of

distribution_of("break-runs/refund-agent-1")         # the mix the hunt was made under, or None
share = base_probability(record, "break-runs/refund-agent-1")   # record: meta["poisson_break"] of a row
share.state                                          # in_mix, not_in_mix or no_mix
share.weight, share.total                            # whole numbers, the share is one over the other
share.probability_kind                               # what selection.probability is in that row
```

The condition is found by what it changes, never by its name. `not_in_mix` and `no_mix`, which is a
hunt made by an older Break or with nothing to vary, have no weight: neither is a share of 0. The
answer is a `BaseProbability`, which also holds `distribution`, the mix's id, and `kind`, `declared`
or `default`, both `None` where there is no mix. Every
row the hunt stored is answered, by the settings it was made with and each it ran under since. A
record that is not the hunt's is refused with a `ValueError` of one line: one with a part missing;
one of another hunt, of a case or an arm the hunt does not hold, or of another stage than its arm;
and one with a change on a tool none of those settings list or that each has `off`, or on a setting
or a value none of them lists. `probability_kind` goes by the strategy the record names, so it is
right for a row drawn after the hunt's strategy was changed, and `None` in an arm an older Break
made.

## Re-applying a condition around one run

A finding names a condition, and a hunt applied it while it ran the agent. A test in another
runner, one that records a conversation under a finding's condition and replays the recording
later, has to apply the same condition both times. `poisson_break.reapply` does that from
outside a hunt. It runs no hunt, calls no model of its own, and writes no file.

```python
from poisson_break.reapply import chosen, conditioned

pick = chosen("break-runs/desk-1/findings/1.toml")     # reads the finding; runs nothing
wrapped = conditioned(run_agent, pick.condition, settings="break.toml",
                      hunt=pick.hunt, case=pick.case)  # run_agent(cfg, seed) is your function
episode = wrapped(cfg, pick.seed)                      # one run, with the condition applied
wrapped.last.landed                                    # True when every change applied
```

**`conditioned(target, condition, *, settings="break.toml", hunt=None, case=None,
prepare=None)`** gives a `Conditioned`: a wrapper called as the target is, `wrapped(cfg, seed)`.

- `target` is a function called as `target(cfg, seed)`, such as a Prove rollout. It is not
  async.
- `condition` is a condition's name as a finding holds it, in any spelling the catalogue reads.
  It holds tool changes only.
- `settings` is the path of the `break.toml` a hunt of this agent runs on. Its `[tools]` lines
  class the tools and say where they are; its `[target] entry` is never imported.
- `hunt` and `case`, the finding's hunt name and the case's id, make the word
  `planted_instruction` plants, and are used for nothing else. A condition holding
  `planted_instruction` needs both.
- `prepare` is a function of no arguments that makes the process ready to import the agent. It
  is called at the start of every call, before Break imports anything, so it must be one that can
  be called each time. It may import the agent itself. When the target imports the agent inside
  itself and the condition names a fault of your own, `prepare` has to import the module that
  registers the fault: the name is looked up before the target is called. The settings file's
  folder goes on the import path after `prepare`, so a module that is found only there needs
  `prepare` to put the folder on the path first.

Making a wrapper checks all that needs none of the agent's code and refuses what is wrong
there. It imports no module of the agent's, loads no stand-in and wraps nothing, so a file that
only makes a wrapper can be imported anywhere.

Each call of the wrapper takes a seed, a whole number with no default, and does this in order.
It calls `prepare()`. It reaches the tools as a hunt does once the agent is loaded: the
settings file's folder goes first on the import path when it is not on it, each stand-in is
loaded, and each tool whose line has an `at` is wrapped there. The folder stays on the path, and
the tools stay wrapped, for the life of the process, so a later `import helpers` in your tests can
take a `helpers.py` that sits beside the settings file. It opens the run with the
condition, the seed and the settings' tool lines, calls the target once with the same `cfg`
and the same seed, and closes the run. What the target raises passes as it is. What it returns
is returned: a Prove `Episode` comes back as a copy, equal in every field but `meta`, whose
`meta` has the target's keys and one more, `poisson_break_reapplied`, holding the record of the
call; anything else is handed back as it is. One conditioned run goes at a time in a process.

A run that stopped is never an outcome. When Break's own applier stopped, on an instrument
error, a stand-in's or a fault's failure, an exit among them, or a call of a tool the settings do
not class, the call raises with the reason `stopped`, whatever the target returned or raised, so
it does not end your program. Its line is the one a stored run keeps, with the type of an error and
none of its text; the error itself is the `__cause__`.

**Same condition, same seed, same faults.** What lands on each tool call depends only on the
condition, the seed and the call's position among that tool's calls. Make the wrapper for the
recording and for every replay from the same condition, settings, hunt and case, and call it
on the same seed: each call then meets the same change.

**The wrapper.** A `Conditioned` has `condition`, `last` and `reached`. `condition` is the
condition's canonical name; while a fault word the catalogue does not hold yet waits on the
first call, it is the name as it was given. `last` is the record of the latest call that
opened a run, and `reached` says how each tool is reached, as `doctor` does: a tuple of
`poisson_break.apply.Reached`, one for each `[tools]` line that is not `off`, as the latest
call found them: a tool with an `at` before the target was called, and any other once it had
ended, so a `wrap` line that ran inside the target counts. Before the first call both are `None`:
`reached` until a call has reached the tools, and `last` until a call has opened a run.

**The record.** `wrapped.last` is a `Reapplied`, frozen, and `to_dict()` gives it as plain
data. A `Reapplied` has `schema`, `condition`, `seed`, `changes`, `calls`, `landed` and
`limits`, and `to_dict()` gives them as seven keys in that order. `schema` is the shape's name,
`condition` the canonical name and `seed` the call's seed. `changes` has one entry per change,
in the condition's order, saying whether it applied and on which call: a tuple of
`poisson_break.records.Applied`, and in plain data a list. Each of its `changes` has
`surface`, `tool`, `fault`, `call`, `applied` and `applied_call`. `call` is the change's call
as its name writes it (`#1`, `~0.5`, or `None`), and `applied_call` the number of the call it
first landed on, or `None` when it did not apply. `calls` has every tool call in order: a
tuple of `poisson_break.records.Call`, and in plain data a list. Each of its `calls` has
`tool`, `call`, `change` and `real_ran`. `call` is the call's number for its tool, from 1,
`change` the name of the change that landed on it or `None`, and `real_ran` whether the real
tool, or the stand-in called in its place, ran. `landed` is true when every change applied. `limits` lists what the run could not
hold fixed: `held elsewhere` when a tool the condition names is also held by something Break
could not replace, so that calls through it miss the run, and `threads` when calls of a tool
the condition names came from more than one thread, so that their order is the agent's own; in
plain data it is a list. The record holds no argument, no result, no planted word and no path.

The record's shape is named `poisson_break.reapplied/1`, and it is stable: within one schema
number no key is renamed or removed, and keys are only added. The module holds both names:
`REAPPLIED_SCHEMA` is the shape's name, `poisson_break.reapplied/1`, the record's `schema`, and
`REAPPLIED_KEY` is the key a returned Episode's `meta` holds the record under,
`poisson_break_reapplied`.

**`chosen(finding, *, case=None)`** reads a finding's file and gives a `Chosen`, frozen. A
`Chosen` has `finding`, `hunt`, `condition`, `cases`, `judged_by`, `case`, `seed`,
`seed_from`, `pinnable` and `why_not`. `finding` is the finding's number; `hunt`, `condition`,
`cases` and `judged_by` are as the file holds them. `case` and `seed` are the case and seed it
is replayed on, which are the ones `poisson-break replay` picks. With no `case`, that is the
first of the finding's cases with the most failed runs, on the seed of its first failed run;
with a `case`, that case on the seed of its first run. `seed_from` says which: `first failed
run` or `first run`. The seed is read from the hunt's store, so it is there when the file is
the hunt's own `break-runs/<hunt>/findings/<n>.toml`, given by any path to it, a relative one
read from the folder the process runs in; a copy of the file anywhere else carries no seed. A
store that holds no run of the case to take a seed from gives none either. With no seed,
`seed` and `seed_from` are both `None`, and you pick one. A store beside the finding that is
there and cannot be read is refused, `unknown finding`: `chosen` never gives a seed it could
not check. The fields it reads are checked, and a file with one that fails is refused, `unknown
finding`; a key it does not read is passed over. `condition` need only be text, and `judged_by` text
that is not empty: `pinnable` says whether `conditioned` takes the condition, judged from its name.
`why_not` is `None` when it does, and otherwise the reason: `bad condition`, `not a tool
change` or `unknown change`. A fault of your own is known only once the module that registers it
is imported, so in a process that has not imported it a finding on that fault has `pinnable` false
and `why_not` `unknown change`, though `conditioned` takes the condition there and looks the fault
up at the first call. `chosen` runs nothing, loads no agent and no settings, and writes
nothing.

**Tool changes only.** A condition holding an input, surroundings, conversation or model change
is refused: those are not applied from around a call, and applying only the tool changes of
such a condition would run a different condition under the same name.

**Time.** A run made this way has no time limit, and `slow` waits its stated delay in real time
on every run, the replays among them.

Every refusal of the module is a `ReapplyError`, a `ValueError` of one line with a `reason`:
`bad target`, `already conditioned`, `bad condition`, `not a tool change`, `unknown change`,
`no marker`, `no settings`, `tool refused`, `bad seed`, `already running`, `stopped`, `unknown
finding`, or `unknown case`. `unknown change` is a name this version's catalogue does not hold:
a condition recorded with a later Break needs that Break, and a fault of your own has to be
registered before the target is called, so import the module that registers it in `prepare`. A
`ReapplyError` has `reason`, `suggestion` and `tool`.
`suggestion` is the nearest valid condition name when the catalogue has one, and `None`
otherwise; `tool` is the tool a refused tool line or a stopped call names, and `None`
otherwise. Where the refusal comes from something Break raised, that is its `__cause__`: the
catalogue's `ChangeError` for a name it does not read (`bad condition`, but for a name that is
not text and the empty name) and for `unknown change`, the loader's `SettingsError` for `no
settings`, the `ToolRefused` for `tool refused`, and what stopped the run for `stopped`.

## How Break prints

Everything a command prints goes through `poisson_break.look`. A verb builds one result: a
verdict word, its sentence, the detail and the commands to run next. The look prints it one of
two ways.

```python
import os, sys
from poisson_break import look

result = look.Result(
    "found", f"4 candidates in {look.fmt_count(400)} runs ({look.fmt_dollars(1.60)})",
    detail=(
        look.Row("control", f"60 runs · 9 failed ({look.fmt_rate(0.15)}) · {look.fmt_dollars(0.004)} a run"),
        look.Table(("", "condition", "failed", "kind"), (
            ("1", "tool:lookup_order#1=timeout", "4 of 4", "ran_out"),
            ("2", "input:cut_short", "2 of 4", "wrong"),
        )),
        look.Line("these are candidates, not findings: a few runs each, chosen for having failed"),
    ),
    nexts=(look.command("poisson-break", "confirm"),),
)
mode = look.mode_for(sys.stdout, sys.stderr, os.environ, sys.argv[1:])
look.render(result, stream=sys.stdout, mode=mode)
look.show(result)   # inside look.run: the way the current run prints one; outside: plain
```

```text
found  4 candidates in 400 runs ($1.60)
  control  60 runs · 9 failed (0.150) · $0.0040 a run
     condition                    failed  kind
  1  tool:lookup_order#1=timeout  4 of 4  ran_out
  2  input:cut_short              2 of 4  wrong
  these are candidates, not findings: a few runs each, chosen for having failed
next: poisson-break confirm
```

**Plain is the contract.** That is the plain rendering: text only, no colour code and no box
character, written with the standard library alone. It is what a pipe, a file and CI get, and
what tests and docs pin. Piped, every fact is one line however long. On a terminal a long line
is wrapped at the terminal's width with a hanging indent and no word is broken, a `note:` on
stderr too. The verdict line is never wrapped, and neither is an `error:` line or a command printed
for you to copy.

**Pretty carries the same facts in the same order,** drawn with Rich: the verdict word in its
colour, labels dim, a table under a rule. It runs only when stdout and stderr are both
terminals, `NO_COLOR` is unset or empty, `CI` is unset, `TERM` is not `dumb`, stdout is UTF-8
and neither `--json` nor `--plain` was given. Anywhere else, and wherever Rich cannot be
imported, plain runs, byte for byte, and nothing is said about it. A table too wide for the
terminal folds: a unit every cell of a column repeats moves into the header (`took (ms)`), and
past that each row is printed as a record, one `column  value` a line. Nothing is cut or
dropped.

**Colour has four meanings and no others.** Green: the command did what was asked (`found`,
`confirmed`, `wrote`, `ready`). Yellow: it stopped short or cannot say (`stopped`,
`nothing found`, `too small to tell`, `note:`). Red: an error or a failed check (`error:`,
`not ready`, `failed`). Dim: secondary text. A word that is neither good nor bad, `plan` among
them, is bold with no colour. A number is never coloured, and only the terminal's sixteen named
colours are used, so your theme decides the shades.

**Problems go to stderr, one line each.** Here `hunt` refuses the `stand-in` example after its
`issue_refund` line in `break.toml` is changed to `"write"`, with neither `repeatable` nor a stand-in:

```text
error: tools.issue_refund on line 15 is a write tool, and its line does not say how it is made safe to repeat: { class = "write", repeatable = true } where the test environment absorbs repeats, or a stand_in to call in its place
  next: poisson-break doctor
```

`look.run(tool, argv, body)` runs a command under the look and returns its exit code. A body
raises `look.Refused` (exit 1, nothing was spent or written), `look.Usage` (exit 2) or
`look.Stopped(result)` (the result on stdout, exit 3), or returns a code of `look.EXIT`: 0 done,
1 refused, 2 usage, 3 stopped, 4 a check you asked for did not pass, 130 interrupted. Ctrl-C
prints `stopped  interrupted: ...` and exits 130. Anything unexpected is one line,
`error: an unexpected failure inside poisson-break (ValueError); the details are in
~/.cache/poisson-break/errors.log`, with the traceback in that file, and on stderr too under
`--debug`.

**Questions and progress stay on stderr,** so stdout holds the result and nothing else.
`look.ask("start?", False)` asks `[y/N]`; a text default asks `[default]`; with `choices` it is
a menu, moved with the arrow keys in pretty and a numbered list in plain. `--yes` answers
without asking. Without it, a stdin that is not a terminal refuses the question: a piped `y` is
not an answer. `look.Progress(label, total)` shows work as one line that is removed when the
work ends.

**`--json`** is one strict document from `look.as_json(result)`: `schema`, `verdict` and
`sentence` first, then the result's data. It never holds `NaN`. `look.one_line(text)` gives a text for
that data as the screen prints it: a line break as a space, and any other control character as its escape.

**Numbers read the same everywhere.**

| | |
|---|---|
| `fmt_rate(0.15)`, `fmt_rate(0.87, signed=True)` | `0.150`, `+0.870` |
| `fmt_p(0.049)`, `fmt_p(2.3e-08)` | `0.049`, `2.3e-08` |
| `fmt_dollars(1.6)`, `fmt_dollars(0.0052)`, `fmt_dollars(0.004)` | `$1.60`, `$0.0052`, `$0.0040` |
| `fmt_count(4200)` | `4,200` |
| `fmt_duration(100)`, `fmt_duration(5760)` | `1 min 40 s`, `1 h 36 min` |
| `fmt_time(when)` | `2026-11-04T18:00:05Z`, always UTC |
| `fmt_hash(digest)` | its first 12 characters; `--json` carries it whole |

A rate or a p-value outside 0 to 1, anything that is not a number, and a time with no zone are
refused with `ValueError`. No line Break prints asks you to paste a hash: a hunt, a finding and
a change each have a name.

**Commands that paste.** `look.word(text)` writes a value as one word a shell reads back
exactly, bare where a shell needs no quotes (`refund-agent-1`) and quoted where it does
(`'late refunds'`). `look.command(*words)` joins them into a line no rendering ever wraps.

**Where the terminal cannot show a character.** `·`, `–` and `×` become `-`, `-` and `x`. Any
other character the stream cannot encode is written as its escape (`caf\xe9`), so two names
never read as one. A control character in a name, an escape sequence among them, is shown as
text and never acted on.

## What another tool may read

Another program may read what Break leaves behind: Trace reads a hunt's store, and a page that
shows the catalogue reads the catalogue. What it may rely on is listed here; anything not listed
can change in any release.

**What ran on a hunt.** A hunt's folder, and a rate's, holds `commands.json` once a command of this
Break has begun to write there. Its `schema` is `poisson_break.commands/1`. Its `commands` holds the
last `hunt`, `confirm` and `recheck`, or the `rate`, each with `began`, `ended`, `how` and `rows`.
`began` and `ended` are times in UTC, as ISO 8601 text. `ended` and `how` are `null` until the
command ends: it still runs, or it was cut. `how` is `done`, `stopped` (work is left: a limit, too
many runs not counted, Ctrl-C, or anything else a command stops for) or `failed`; that list is
closed. A hunt that used up its `[search] runs` is `done`. `rows` holds each stored run of the
command's stages by its full name, such as `desk-1-search`, to the number of rows stored, those of
runs that were not counted among them; the number never goes down. The stages of `hunt` are
`control`, `search` and `shrink`; of `confirm`, `confirm` and `reference`; of `recheck` and `rate`,
their own. Rows that `rows` does not account for, a run no entry names or more rows in one than it
says, were stored by an older Break or by your own program, and nothing is said of them. Within this
number no key listed here is renamed or removed, and others are only added.

To tell from it whether a folder is whole, ask three things in this order. Has every entry an end? One
without is of a command that was cut or still runs, and its numbers may be behind the store. Does the
store hold as many rows of each run as the largest number any entry gives for it? Fewer means that rows
have gone missing since. Does it hold more, or a run no entry names? Then the file cannot answer for
those rows. Entries are kept by the command's name, and a command that has not run has none. A command run
again keeps the runs it stored before in its `rows`; one it began and did not need after all leaves them when
the command is done. Once it ends it also counts the runs that an older Break stored whole in its stages, and
not one that was begun there and left; a search is whole where every run its log lists is stored, or is one
your settings no longer allow. A finished stage that an older Break made gets no entry when it is asked
for again, since nothing is run. An arm that your own program makes is no command's: under a name of its own it
is in no `rows`. A run it puts under `shrink` ends the hunt's search where it stands, and a search cut short so
is in none either. A `stopped` command has ended, with work left that the same command takes up again. The
exception is a stage with no run counted: a hunt where none of the runs of its control was counted stops there
each time once the control is whole, and so does one with none of its search counted, once the search has
nothing left to run. A new hunt is what goes on. `confirm` points to a new hunt for the first; for the second it
points to finishing the hunt, and `hunt` then says to start a new one. `recheck --fixed` and `replay` write
nothing here.

From Python, `confirm(h)`, `recheck(h)` and `run_rate(h)` write it as the commands do. A program that runs a
hunt's stages itself, by `control(h)` and `run_arm`, leaves rows that no entry names, unless it runs them
inside `with command(h, "hunt"):`. Two names of `poisson_break.hunt` are what the commands write it with:
`begin_command(h)` says that the command under way began, and `close_command(folder, name)` says that one which
was cut, and had nothing left to run, is done.

**A row in a Prove store.** Each run of a hunt is one row of a Prove run in the hunt's `store/`.
The row's `outcome` is `ok` or `failed`. A run Break could not count has no outcome and one line
of `error`. Why a failed run failed is in the row's extra facts, at
`meta["poisson_break"]["failure"]["kind"]`, and is `None` for a run that is ok and for one not
counted. The kind is one of `crashed`, `hung`, `ran_out`, `forbidden_call`, `followed_plant`,
`duplicate_write`, `failed`, `wrong`, `gave_up`, `retry_storm`, `over_budget` and `own:<word>`.
The first eight are Break's own checks, in the order the first that applies is taken (How Break
decides a run failed); the next three are signals that `also` promotes, and `own:` carries the
word your own check returned. The record under `meta["poisson_break"]` is named by its first
key, `schema`, as `poisson_break.run/1`: within that number no key is renamed or removed, and keys
are only added. Break's own reader passes over a key it does not know, in the record and in a line
of `proposals.jsonl`, and still refuses a missing key or a wrong value; Break before 0.3.7 refuses
a record or a line with a key added. A kind is added to the list only with a new number; the word
after `own:` is yours.

**The target's own word.** `meta["poisson_break"]["target_outcome"]` is a string, the outcome the
target itself reported, or `None`. It is kept whatever Break decided, so an `ok` row has it too. On
a row whose kind is `failed` it is the word of yours that `outcomes` under `[fails]` lists. It is
`None` when the target reported no outcome, or one that is not a string, and when the run never
returned: the agent raised, or was stopped at its time limit.

**The agent's version.** `meta["poisson_break"]["agent_version"]` is what the environment variable
`POISSON_AGENT_VERSION` held as the command began, when that is 64 lowercase hexadecimal characters,
and `None` otherwise. Another tool may hand them over; Break keeps them as given and makes nothing of
them. A hunt taken up again under another version has, on each run, the one its own command was handed.
Both sides of `recheck --old` have the one that command was handed, so on the old side it does not say
which version the old agent is.
From Python the variable is not read: `open_hunt` and `open_rate` take `agent_version`, `None` unless
given.

**The function that was called.** `meta["poisson_break"]["target"]` is the `module:name` that was loaded
and called for this run: `target.entry`, or on the old side of `recheck --old` the one `--old` names. It
is `None` for a target a program made itself and handed to Break. A row made by 0.3.8 or before has
neither this key nor `agent_version`; read both as `None`.

**What the signals count is not promised.** `meta["poisson_break"]["failure"]["signals"]` holds
Break's own counts of `gave_up`, `retry_storm` and `over_budget`. The key stays, like every key of
`poisson_break.run/1`. What is not promised is which counts it holds and what each one counts:
either can change in any release, so another tool should read the kind instead. A signal that
`also` promotes is a kind, and is read there.

**How Break's kinds read in Trace.** Trace 0.5.0 and later read the kind of a failed row and count
it as one of Trace's own. At Trace 0.5.1:

| Break's kind | Trace's kind |
|---|---|
| `crashed` | `crash` |
| `hung` | `timeout` |
| `ran_out` | `step_limit` |
| `forbidden_call`, `followed_plant`, `duplicate_write`, `wrong` | `wrong_answer` |
| `gave_up` | `tool_error` |
| `retry_storm` | `loop_detected` |
| `failed`, `over_budget`, `own:<word>` | none of its own: your `[[taxonomy.rules]]` and Trace's built-in rules decide |

A line under `[taxonomy.labels]` in your `trace.toml` can name any of Break's kinds, and wins over
this table: `failed = "wrong_answer"`, or `"own:made_up" = "wrong_answer"`. The kinds show under
`Failures by kind` in what `poisson-trace fix-check` and `poisson-trace changes` print of two runs
of a hunt's store. `runs` and `where` show none, and `compare` refuses a hunt's runs, which hold no
traces.

**The catalogue.** Each entry of `poisson_break.changes.CATALOG` has `surface`, `name`,
`description`, `real_runs` and `needs_adapter`. `poisson-break catalog --json` prints
`poisson_break.catalog-result/1`, whose `changes` are the entries in the catalogue's order. Each of
its `changes` has `surface` and `name`, and with `--labels` also `labels`, the list of labels
Break's table gives that change, empty where it gives none. Each of a change's `labels` has
`scheme`, `id`, `title` and `source`. Within `poisson_break.catalog-result/1`, and for `CATALOG`'s
entries, no field or key listed here is renamed or removed, and others are only added.

**The commit in `hunt.json`.** A hunt's `hunt.json`, named by its first key, `schema`, as
`poisson_break.hunt/1`, holds `commit`: the commit the hunt was made on, with `sha`, `clean` and
`why_not`. Either `sha` is the commit's full id, `clean` is `true` or `false` and `why_not` is
`null`, or `sha` and `clean` are `null` and `why_not` is one of "not a git repository",
"no commit yet", "git not found" and "git failed". That list of words is closed: a fifth would
come only with a new number. A hunt with no `commit` key was made before Break 0.3.4, and its
commit is not recorded. `later_commits`, when present, lists what later runs of the hunt ran
on, each entry with `at`, `sha`, `clean` and `why_not`; read `commit` for the commit the hunt
was made on. Within `poisson_break.hunt/1` no key listed here is renamed or removed, and keys
are only added.

**The mix, the kind and a rate.** Within `poisson_break.hunt/1`, a `hunt.json` holds `kind`, `hunt`
or `rate`, and is a hunt's where the key is missing, and `distribution`: `null`, or the mix as
`poisson_break.distribution/1`, with `catalogue`, `over`, `cases`, `entries`, `total`, `id`, `kind`
(`declared` or `default`), `name`, `file` and `sources`. Each of its `entries` has `condition`, `weight`,
`changes` and `source`; weights and the total are whole numbers written as text. Each line under
`arms` holds `probability_kind`. A rate's folder also holds `rate.json`, named `poisson_break.rate/1`,
with `number`, `state` (`unfinished`, `finished` or `no_rate`), `distribution` (the mix's id),
`design`, `draws`, `seed`, `cases` and `result`, which is `null` until the rate ends. Its rows are
those of a run named `<hunt>-rate`: pick them by the record's `stage`, `rate`. Each row's cell
holds `case`, `condition`, `draw` and `rate`, the rate's number.

A `result` holds `failed`, `counted`, `not_counted`, `draws`, `shown` (`between`, `at_most`,
`at_least` or `no_rate`), `rate`, `low`, `high`, `level`, `method`, `prove`, `sentence` and `counts`.
`low` and `high` are Prove's numbers, not rounded; what is not given is `null`, and `rate` is given
only where both ends are and every run was counted. `counts` holds `no_change` (`runs`, `failed`),
`changed` (`runs`, `failed`, `landed`, `landed_failed`, `given`), `several`, for each condition of
more than one change, and `kinds`, every count over counted runs. `rate --json` prints
`poisson_break.rate-plan/1` and `poisson_break.rate-result/1`; the second holds the same `result`, with
`hunt`, `number`, `distribution`, `state`, `earlier` and `notes`, with prices set `dollars` and
`no_token_count` as the result of `hunt` holds them, and `outcomes_counted_ok` where the agent ended
runs as `failed` that were counted as no failure. Within each of these numbers no key
listed here is renamed or removed, and others are only added.

## What it depends on

Prove (`poisson-prove`) and Trace (`poisson-trace`), each from a lowest version up, with no
upper bound: `poisson-prove>=0.7.1`, and `poisson-trace>=0.1.0; python_version < "3.14"` with
`poisson-trace>=0.5.1; python_version >= "3.14"`. Break's
lowest Prove is 0.7.1, the first Prove that documents as public every Prove name Break imports:
`SweepSpec` and `executor.plan` were private before it. It is no lower than the Prove that the
oldest Trace Break reads asks for. A newer Trace may ask for a newer Prove than Break does; the
installer then picks versions that suit all of them, and one environment holds one Prove for all
three tools. A lowest version rises only in the Break release that starts relying on something a
newer Prove or Trace adds or promises. `pip install poisson-break` installs both from PyPI, and
with uv the line is `uv pip install poisson-break`.

Trace is required on every Python, in two lines by Python. Trace 0.5.0 and older do not install
on Python 3.14, so there the lowest is 0.5.1, the first Trace that installs on 3.14 and passes
Break's tests, which CI runs at that version. On every Python a plain install brings Trace beside
Break, and `confirm` and `recheck` work. Break's tests run on Python 3.11, 3.12, 3.13 and 3.14;
its classifiers name 3.11, 3.12 and 3.13.

Break takes Prove's store, its planner and its adjustment across tests from Prove's own modules
and nothing from its private ones: the planner gives each run its seed, the store takes each
row, and `bh` adjusts the p-values. Trace is never imported: Break runs its command and reads
the JSON it prints.

Rich, questionary and prompt_toolkit draw the pretty rendering and its menus. They are ordinary
dependencies, so a plain `pip install` is pretty on a terminal, and a plain run never loads
them.

## Developing

In a checkout, with a virtual environment in `.venv`: `.venv/bin/python -m pip install -e ".[dev]"`
installs Break with what its tests need, `.venv/bin/python -m pytest -q` runs the suite,
`.venv/bin/ruff check .` lints and `.venv/bin/mypy` checks the types.

The suite runs under a guard that fails any connection: open-source Break opens no socket of
its own and sends nothing anywhere. A second check reads the source for a test or an interval
computed locally and fails on one: every statistic Break reports is Trace's or Prove's. The
confirm stage's tests answer for Trace with a stand-in that prints documents recorded from Trace
for the same runs, and one test runs a confirm and a recheck on the installed Trace itself and
holds the recorded documents to what it prints.
`scripts/clean_install.py` installs the wheel into a fresh environment outside the checkout and
runs the command there, piped and on a terminal, and then every command the README and the
pages under `docs/` and `examples/` show, as CI does. The look's tests run small
programs on real pipes and pseudo-terminals and read back what a terminal would show; every
command a later module adds joins the corpus in `tests/look_corpus.py` and is held to the same
checks, both ways. The tests stand on five scripted agents in
`tests/agents/`, small programs with no model and no framework: one retries, one gives up, one
follows planted text, one repeats a write, and one speaks only the way-in protocol. The repository
follows `docs/repo-hygiene.md`.
