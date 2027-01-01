# The rollout way in

A way in is how Break runs your agent and reaches its tools. This version has one, `rollout`:
your agent as a Python function that Break calls once for each run. If you can call your agent
from Python, you can hunt it this way, whatever it is built with.

[A whole agent to start from](#a-whole-agent-to-start-from), at the end of this page, is two
files you can copy and edit, and the commands that take them to a hunt.

## The function

```python
from poisson_prove import Episode


def lookup_order(order: str) -> str:
    ...   # your tool, as it is


def refund_agent(cfg, seed):
    reply = run_my_agent(cfg["input"])   # your agent, calling lookup_order as it always does
    return Episode(outcome="resolved", t=1.0, horizon=1.0, meta={"reply": reply})
```

The agent's code holds no line from Break. Two things make a function a rollout target.

**It takes a case and a seed and returns an `Episode`.** `cfg` is one case from your case file,
as a mapping: its `input`, and any other key you put on the line. `seed` is the run's seed; an
agent that draws random numbers should draw them from it, so that a run can be replayed.
`Episode` is Poisson Prove's record of one run. Break reads two things from it:

| Field | What Break reads |
|---|---|
| `outcome` | your agent's own word for how the run ended. List the words that mean failure in `[fails] outcomes`; until a word is listed, it fails no run by itself |
| `meta` | optional facts: `reply` (what the agent answered), `tokens_in` and `tokens_out` (for prices and caps), and `ended = "limit"` when the agent stopped at its own step limit |

With prices in `[limits]`, hand back both token counts as numbers: a hunt whose agent gives none
stops, since its cap in dollars could not be held. A side priced at 0 needs no count.

`t` and `horizon` are Prove's own fields: the time at which the run ended, and the longest a
run could go. Break's verdicts do not use them, and an agent with no such measure passes
`t=1.0, horizon=1.0`.

The function is a plain one, not `async def`: Break calls it and reads what it returns. An async
agent is refused when it loads, by `doctor` and by `hunt`, before any run. Name a plain function
that runs it:

```python
import asyncio


def refund_agent(cfg, seed):
    return asyncio.run(my_async_agent(cfg, seed))
```

**Break needs to reach each tool.** A tool Break reaches has a hook in it. Outside a run the tool
is itself. Inside a run, each call goes through Break, which either passes it on or puts a fault
in its place. A fault arrives where the tool's own failure would: an `error` is an exception
raised from the call, and a `timeout` is a `TimeoutError`. There are two ways to put the hook in,
and a tool takes one of them.

*`at` in `break.toml`.* The tool's line in `[tools]` says where its function is, as
`module:name`, and Break puts the hook in when it loads your agent. The `at` setting needs
Poisson Break 0.2.0 or later. Version 0.1.x uses a `wrap` line for each tool.

```toml
[tools]
lookup_order = { class = "read", at = "my_app.tools:lookup_order" }
```

Break replaces that function in every loaded module that holds it under a name, and in every
dict and list at the top of a module that holds it. So a tool defined in one file and imported
into another needs one `at`, and so does a tool your agent looks up in a dict of tools. `at`
names a function a module holds by name; the tool's name in `[tools]` need not be the
function's. A function you have not named as a tool is called as it is: Break does not look for
tools on its own.

*A `wrap` line in your code.* `wrap(name, function)` returns the tool with the same hook in it:

```python
from poisson_break.apply import wrap

lookup_order = wrap("lookup_order", lookup_order)   # where the tool is defined
```

Write it where the tool is defined, at the top of a module, so that `init` can find it by
importing that module, and everything that takes hold of the tool afterwards takes the wrapped
one. The line can stay in your code.

| | `at` in `break.toml` | a `wrap` line |
|---|---|---|
| What you write | one key on the tool's line; no line in your code | one line in your code where the tool is defined |
| A module's own name for the function, in any loaded module | reached | reached |
| A dict or a list at the top of a module that holds it | reached | reached |
| A closure, a `functools.partial`, a tuple or a set that took it before Break loaded the agent | not reached; `doctor` names it | reached |
| An attribute of an object or a class, or a framework's tool object built from it | not reached; `doctor` names it | reached |
| A method, or a tool that is a class | refused; use a `wrap` line | reached |

`doctor` says how each tool is reached, and names anything it finds holding a tool that Break
could not replace. An `async def` tool is refused either way.

## The settings

`init` asks where the agent is, where the cases are and, for each tool, whether calling it
changes anything, and writes `break.toml`; every other setting takes its default, and `init`
lists what it chose. Where your code wraps its tools, `init` finds them by importing the agent's
module. Where it wraps none, `init` asks which tools the agent calls, by name: a name the
agent's module holds gets its `at` there, and for any other name `init` asks where the function
is. A flag answers its own question, and `--yes` takes the default
for every question left, so `init --entry my_app.agents:refund_agent --yes` asks nothing. These
are the lines that describe the target:

```toml
[target]
kind = "rollout"
entry = "my_app.agents:refund_agent"   # module:name, importable from the folder you run in
cases = "cases.jsonl"

[tools]
lookup_order = { class = "read", at = "my_app.tools:lookup_order" }
issue_refund = { class = "write", stand_in = "my_app.fakes:issue_refund", at = "my_app.tools:issue_refund" }
send_email = "off"
```

A line with no `at` is a tool your own code wraps. An `off` line takes no `at`, since Break
never touches that tool.

The command puts the folder it runs in first on the import path, so a module beside
`break.toml` is found.

## Tool classes

Break calls your tools for real, many times. So every tool your agent calls has a line in
`[tools]` that says what calling it does.

| Line | Meaning |
|---|---|
| `"read"` | calling it changes nothing; Break may call it any number of times |
| `{ class = "write", repeatable = true }` | it changes something, and your test environment absorbs repeats |
| `{ class = "write", stand_in = "module:name" }` | it changes something; Break calls the stand-in in its place in every run, with the same arguments |
| `"off"` | Break never touches it: no fault is put on it, and its calls pass straight through |

**Which names a tool can have.** A tool's name is part of the name of each fault put on it, so it is
ASCII letters, digits, `_`, `.`, `-` and `/`, and does not start with `.`, `-` or `/`: `lookup_order`,
`orders.lookup`, `orders/lookup` and `mcp__orders__look-up` are taken, `orders:lookup` and `look up` are
not. TOML wants quotes round a name with a dot or a slash in it: `"orders/lookup" = "read"`. `doctor`,
`hunt`, `rate` and `init` refuse any other name before any run. The name is Break's own for the tool:
give it another in `[tools]`, and in its `wrap` line where it has one, and leave the name your framework
or an MCP server gives it as it is. For a tool wrapped in a loop over a server's list, that is
`wrap(tool.name.replace(":", "_"), call)`. A tool classed `off` can have any name, and so can every tool
where `[vary] tools` is empty.

A `write` tool with neither `repeatable` nor a stand-in is refused before any run. A tool your
agent calls that has no line stops the hunt, and Break prints the `init` command that classes
it `off` so that the hunt can go on.

## A write tool with its stand-in

The `stand-in` example is a refund desk whose `issue_refund` asks a payments service to pay a
customer back. Its `break.toml` names a stand-in for that tool, so the real function never
runs.

```sh
mkdir stand-in
cd stand-in
poisson-break init --example stand-in
poisson-break hunt --yes
poisson-break confirm --yes
poisson-break replay 1
cd ..
```

The hunt ends with one candidate:

```text
found  1 candidate in 27 runs
  control  12 runs · 0 failed (0.000)
  search   15 runs · 5 conditions tried on 3 cases each
     condition                       failed         landed     kind
  1  tool:issue_refund#1=lost_reply  3 of 3 failed  in 3 of 3  duplicate_write
  not looked at: faults turned off: slow, rate_limited, empty, cut_off, malformed, stale, planted_instruction; 0 single changes and 6 pairs of them untried
  these are candidates, not findings: a few runs each, chosen for having failed
  wrote    break-runs/refund-desk-1/hunt.json, proposals.jsonl, candidates.json and every run in store/
next: poisson-break confirm
```

`landed` says that the fault reached the agent in all three of those runs. `in 0 of 3` would mean that no
run met the fault, so nothing was tested there. The agent may not have made that call, a fault that comes at
a rate may have been drawn in none of the runs, or Break may not reach the tool.

`lost_reply` lets the tool act and then reports an error, as a network does when a reply is
lost on the way back. This desk answers a failed refund by sending it again, so the customer is
refunded twice. Break's `duplicate_write` check sees the same write tool run again with the
same arguments after a lost reply. The replay shows the two calls:

```text
note: Break calls your tools for real: run it against a test environment, never against anything that matters
failed  finding 1 on case damaged-4821, seed 32408516: duplicate_write
     tool          call  change                          real tool ran
  1  lookup_order  1     none                            yes
  2  issue_refund  1     tool:issue_refund#1=lost_reply  no, its stand-in did
  3  issue_refund  2     none                            no, its stand-in did
  tool:issue_refund#1=lost_reply first landed on call 1 of issue_refund
```

The line under the table says on which call the fault reached the agent. The last column says that the
stand-in ran for `issue_refund` and the tool did not. The example's
real `issue_refund` would open a connection to the payments service, and Break never calls it.

## Cases

The case file is JSON Lines, one case a line. A case needs only `input`:

```json
{"input": "Where is order 7?"}
{"id": "refund-late", "input": "Refund order 9.", "expect": {"calls": ["lookup_order", "issue_refund"], "reply_contains": "refunded"}}
{"id": "gold", "input": "Where is order 12?", "customer_tier": "gold"}
```

A case with no `id` is numbered by its place in the file. `expect` adds rules for that case: a
run is `wrong` when the reply lacks `reply_contains` or when the tools in `calls` were not
called in that order, and a run that calls a tool in `never_calls` fails as `forbidden_call`. Any other key is your agent's own
and reaches it in `cfg`. To make cases from requests your users already sent, see the recipes
for [LangSmith](../export/langsmith.md), [Langfuse](../export/langfuse.md) and
[Phoenix](../export/phoenix.md).

## Check it before you hunt

In the folder of the `stand-in` example above:

```sh
cd stand-in
poisson-break doctor
cd ..
```

`doctor` reads the settings and the cases, imports the agent, lists its tools and names the
first problem it finds. `doctor --run` also runs the first case once with no change, after
asking, and stores nothing: an agent that crashes in that run is `not ready`, with what it raised and
where. In the example's folder it prints:

```text
note: Break calls your tools for real: run it against a test environment, never against anything that matters
ready  refund_desk:refund_desk loads, with 2 tools and 6 cases
  tools    lookup_order, issue_refund
  reached  lookup_order  by a wrap line in your code
           issue_refund  by a wrap line in your code
next: poisson-break hunt
```

The `reached` row has a line for every tool that is not `off`: `wrapped at load`, with the
modules Break replaced it in, `by a wrap line in your code`, or `not seen`. A tool that is not
seen has no `at` and no `wrap` line that ran while the agent loaded, and gets a `note:`; so
does a tool wrapped at load that a closure, a partial, a tuple or an object also holds, since a
call through one of those does not pass through Break.

## The same function in another runner

A rollout function can be run under one condition outside a hunt: `conditioned` in
`poisson_break.reapply` wraps it, and each call of the wrapper runs it once with the condition
applied, on the seed the call is given. See
[Re-applying a condition around one run](../reference.md#re-applying-a-condition-around-one-run).

## What rollout cannot do

Break reaches a rollout target's tools and its request. It does not sit between the agent and
its model, and it does not play a conversation's turns. So two kinds of change in the catalogue
are refused for a rollout target before any run: the conversation moves and the model faults.
They wait for adapters that are not in this version. `init` never turns them on, and when
`[vary] conversation` or `[vary] model` in `break.toml` names one, `doctor`, `hunt`, `confirm`
and `recheck` each say which line to empty and print the `init` command that writes the file
with it emptied. An agent that is not reachable as a Python
function, such as one behind an HTTP service, also needs a way in this version does not have.
[Adding a way in](../extending/way-in.md) gives the interface one is written against.

## A whole agent to start from

This is a whole agent you can copy and edit: a bookshop desk with one tool that reads the stock
and one that holds a copy. It has no model, so it needs no key, and no line from Break. Make a
folder for it:

```sh
mkdir shop
cd shop
```

Save this as `shop.py`:

```python file=shop.py
"""A bookshop desk: one tool reads the stock, one holds a copy. No model, no key."""

import re

from poisson_prove import Episode

STOCK = {"dune": 3, "emma": 0, "ulysses": 1}


def check_stock(title):
    return STOCK.get(title)


def hold_copy(title):
    return f"hold-{title}"


def shop(cfg, seed):
    title = re.search(r"hold (\w+) for me", cfg["input"]).group(1)
    if not check_stock(title):
        reply = f"Sorry, {title} is out of stock."
        return Episode(outcome="out_of_stock", t=1.0, horizon=1.0, meta={"reply": reply})
    ticket = hold_copy(title)
    reply = f"I have held {title} for you: {ticket}."
    return Episode(outcome="held", t=1.0, horizon=1.0, meta={"reply": reply})
```

Save these three cases as `cases.jsonl`. Each says what its reply must hold, so a run whose
reply lacks it fails as `wrong`:

```json file=cases.jsonl
{"id": "dune", "input": "Can you hold dune for me?", "expect": {"reply_contains": "hold-dune"}}
{"id": "emma", "input": "Can you hold emma for me?", "expect": {"reply_contains": "out of stock"}}
{"id": "ulysses", "input": "Can you hold ulysses for me?", "expect": {"reply_contains": "hold-ulysses"}}
```

Then write `break.toml` with `init`, given everything by its flags, check that the agent loads,
and hunt:

```sh
poisson-break init --entry shop:shop --cases cases.jsonl \
    --tool 'check_stock = { class = "read", at = "shop:check_stock" }' \
    --tool 'hold_copy = { class = "write", repeatable = true, at = "shop:hold_copy" }' --yes
poisson-break doctor
poisson-break hunt --yes
```

`check_stock` is classed `read`, since looking at the stock changes nothing. `hold_copy` changes
something, and `repeatable = true` says your test environment absorbs a hold made twice; the
other lines a tool can have are under [Tool classes](#tool-classes). Each `at` says where the
tool is, as `module:name`, and `doctor` shows both tools `wrapped at load`. To make it your own
agent, put your tools in place of the two here, give each its line with its `at`, and have `shop`
call your agent and hand back its reply in the `Episode`. Run with no `--tool`, `init` asks for
the tools' names and writes each `at` itself.
