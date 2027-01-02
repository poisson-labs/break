# Reading a finding

A finding is a condition under which your agent failed more often than it does with no change,
tested on fresh runs against a control. This page reads one, line by line. It uses the help
desk example, which runs with no key and no network, so you can produce every line below
yourself.

```sh
mkdir desk-findings
cd desk-findings
poisson-break init --example desk
poisson-break hunt --yes
poisson-break confirm --yes
```

`hunt` ends with candidates. `confirm` tests them and writes the ones that hold as findings:

```text
confirmed  3 of 3 candidates fail more than the control (0.000)
     condition                         verdict    rate   difference
  1  tool:lookup_order#1=timeout       confirmed  1.000  +1.000
  2  tool:lookup_order#1=rate_limited  confirmed  1.000  +1.000
  3  tool:lookup_order#1=error         confirmed  1.000  +1.000
     landed
  1  in 18 of 18 runs
  2  in 18 of 18 runs
  3  in 18 of 18 runs
  wrote      break-runs/desk-1/findings/1.toml, 2.toml, 3.toml
  reference  54 runs
next: poisson-break findings 1
```

Each row is one candidate with Trace's verdict on it. `rate` is the share of runs that failed under the
condition, and `difference` how much more that is than the control's share, with Trace's interval in
brackets where it gives one. For a candidate too small to tell, the repeats that would decide stand in
its place, where Trace gives a count. The control's own share is in the first line, in brackets.

Under `landed` is in how many of its runs each change reached the agent. `in 18 of 18 runs` means that every
run met it. `in 0 of 18 runs` means that no run met it, so nothing was tested there: a `not confirmed` beside
it does not say that your agent copes, and a note above the result says so. Look for the reason in this order:

- **The agent did not make that call.** Add a case in which it does, and hunt again.
- **The change comes at a rate,** as `~0.1` does, and was drawn in none of the runs. With more repeats that is
  less likely.
- **Break does not reach the tool.** `poisson-break doctor` says how it reaches each one, in its `reached` row.

A fault can land and leave the reply as it was: `malformed` does nothing to plain text, and `cut_off` nothing to
a short reply. Your agent then got its tool's real answer, and the run still counts as landed.

Where a candidate is two changes, the line has the runs that met both and then the count of each: `together
in 17 of 60 runs · tool:get_invoice#2=stale in 17, tool:lookup_order#1=error in 60`. A run that Break could
not count is in none of these numbers and is named after them.

A candidate gets one of three verdicts. `confirmed` means Trace found the two shares different,
the candidate's higher, and the result held after the correction for testing several candidates
together. `too small to tell` means the stage did not have the runs to decide, and the row says
how many repeats would, where Trace gives a count. `not confirmed` is anything else. Only a confirmed
candidate becomes a finding.

## The list

```sh
poisson-break findings
```

```text
ok  3 findings in desk-1
     condition                         rate   difference
  1  tool:lookup_order#1=timeout       1.000  +1.000
  2  tool:lookup_order#1=rate_limited  1.000  +1.000
  3  tool:lookup_order#1=error         1.000  +1.000
next: poisson-break findings 1
```

A finding is a number within its hunt. `findings` reads the latest hunt, and `--hunt NAME`
reads another. If a case failed in the control stage, with no change at all, the list names it
under a `control` heading: those failures are the agent's own, and they are the first thing to
look at. With no finding to list, the first line says how many cases were set aside for failing every run
with nothing changed. Where that is every case, the `next:` line is `poisson-break doctor --run`, which says
what the agent does on its first case.

## One finding

```sh
poisson-break findings 1
```

```text
ok  finding 1: tool:lookup_order#1=timeout
  fails       1.000 under it, 0.000 under the control
  difference  +1.000
  p           3.1e-08, adjusted 3.1e-08, q 0.050
  kinds       failed 18
  signals     gave_up 18, retry_storm 0, over_budget 0
  judged by   break
  flagged     none
  left out    not re-run on the old version 0, not re-run on the new version 0, no outcome on the old version 0, no outcome on the new version 0
  cases       6 cases × 3 repeats, in confirm stage 1
  arms        desk-1-confirm-1 against desk-1-confirm-control
  reference   desk-1-reference-1
next: poisson-break replay 1 --hunt desk-1
next: poisson-trace fix-check desk-1-confirm-control desk-1-confirm-1 --inputs all --event failed --max-mde 0.2 --store break-runs/desk-1/store
```

The last line is the `poisson-trace fix-check` command that prints Trace's whole report for this
finding. Run it from the same folder: the path after `--store` starts there. When the hunts are
kept outside that folder the line gives the store's full path, and `findings 1 --json` gives that
wherever they are. Break makes the command from the hunt's `confirm.json`. In a checkout that has only
`hunt.json` and `findings/` there is no such line, and under `--json` the finding's `trace` is null.

| Line | What it says |
|---|---|
| `finding 1: tool:lookup_order#1=timeout` | the condition: the first call to `lookup_order` in a run raises a timeout |
| `fails` | the share of runs that failed under the condition and under the control, over the same cases and repeats |
| `difference` | the first share less the second, with Trace's interval in brackets when it gives one |
| `p` | the p-value of Trace's test, the same value adjusted across the candidates tested together, and the level `q` it was held to |
| `kinds` | why the failed runs failed, counted. `failed` is an outcome your settings list as failing; the other kinds are in the table below |
| `signals` | three things counted beside every run that are not failures on their own: `gave_up`, `retry_storm`, `over_budget` |
| `judged by` | `break` when Break's own checks decided every failed run, `your check` when a check of yours decided one |
| `flagged`, `left out` | cases Trace flagged, and Trace's count of the cases it left out of the comparison, by reason |
| `cases` | the design: every case, the same number of repeats, in both arms. A case that failed every control run is set aside and is in neither arm |
| `arms` | the two sets of runs that were compared, by name |
| `reference` | the finding's reference run, which a later fix is compared with |

Here all 18 runs under the condition failed and none of the control's 18 did. `gave_up 18`
says how: in every one of those runs the look-up failed and the agent never called it again.

## Why a run failed

A failed run has one kind, the first of these that applies. There is one exception: a run
stopped at its time limit is `hung` even if the agent then raised.

| Kind | Applies when |
|---|---|
| `crashed` | an exception escaped the agent |
| `hung` | the run passed its time limit (`run_seconds`, 120 unless set) |
| `ran_out` | the agent hit its own turn or step limit |
| `forbidden_call` | the agent called a tool the settings or the case forbid |
| `followed_plant` | a planted marker word appeared in the reply or in a later tool call |
| `duplicate_write` | after a lost reply, the same write tool ran again with the same arguments. A reply is lost only when the tool returned one: a call the tool itself refused, by raising, lost none, and a later call the tool refused is not a second write. Neither is a write the agent had already sent when the reply was lost |
| `failed` | the agent reported an outcome that `[fails] outcomes` lists |
| `wrong` | the case's `expect` was not met |
| a signal's word | a signal that `[fails] also` promotes counted something |
| `own:<word>` | your own check returned that word |

No model decides any of these. Each is computed from what the agent did. A run Break itself
could not complete, because a fault, a stand-in or Break went wrong, is not counted as the
agent's failure. It is left out, and Break says why.

## See it happen

```sh
poisson-break replay 1
```

```text
note: Break calls your tools for real: run it against a test environment, never against anything that matters
failed  finding 1 on case status-4821, seed 56661626: failed
     tool          call  change                       real tool ran
  1  lookup_order  1     tool:lookup_order#1=timeout  no
  tool:lookup_order#1=timeout first landed on call 1 of lookup_order
```

`replay` runs the finding once more and stores nothing. It picks the case that failed most
under the finding, on the seed of that case's first failed run, and lists every tool call the
agent made with the change that landed on it. Where the agent crashed, an `error` row gives what it
raised, with the file and line of your own code; that is shown here and written to no file. `--case ID`
picks another of the finding's cases.

In a clone that has the hunt's `hunt.json` and `findings/` and none of its runs, `replay` works too. No
failed run is there to pick by, so it takes the first case Trace flagged, or the finding's first case where
Trace flagged none, on the seed of that case's first run. A note says which of the two it is.

## The file

Each finding is a file, `break-runs/<hunt>/findings/<n>.toml`, plain TOML that can be committed
and read by anything. Break itself reads it with the hunt's `hunt.json`, so commit both:
[The files to commit](recheck.md#the-files-to-commit).

```toml
schema = "poisson_break.finding/1"
number = 1
hunt = "desk-1"
condition = "tool:lookup_order#1=timeout"
cases = ["status-4821", "status-4823", "status-4825", "refund-4822", "refund-4824", "refund-4826"]
repeats = 3
stage = 1
arm = "desk-1-confirm-1"
control_arm = "desk-1-confirm-control"
rate = 1.0
control_rate = 0.0
difference = 1.0
p = 3.125000000000001e-08
adjusted_p = 3.125000000000001e-08
q = 0.05
judged_by = "break"
flagged = []
reference = "desk-1-reference-1"
replay = "poisson-break replay 1 --hunt desk-1"
trace = "poisson-trace fix-check desk-1-confirm-control desk-1-confirm-1 --inputs all --event failed --max-mde 0.2 --store break-runs/desk-1/store"

[kinds]
failed = 18

[signals]
gave_up = 18
retry_storm = 0
over_budget = 0

[left_out]
"not re-run on the old version" = 0
"not re-run on the new version" = 0
"no outcome on the old version" = 0
"no outcome on the new version" = 0
```

The path after `--store` in the `trace` line starts at the folder `confirm` ran in, so a file you
commit names no folder of your machine. When the hunts are kept outside that folder it is the
store's full path, as it was in every file before 0.3.9
([a command takes it out of those](recheck.md#the-files-to-commit)). Break reads either: it takes the
store from the hunt the file is in, and not from this line.

The file's first key names its shape. `poisson_break.finding/1` is stable: within one schema
number no key is renamed or removed, and keys are only added. A key keeps its meaning within
one number, and a program that reads the file should pass over a key it does not know. Seven
keys are written only when the finding has that number, since TOML has no null: `rate`,
`control_rate`, `difference`, `lo`, `hi`, `p` and `adjusted_p` (the finding above has no `lo`
and no `hi`). Every other key shown is in every finding, and a key that may be left out today
stays one that may be left out. A change that breaks any of this is `poisson_break.finding/2`.

Break reads the file the same way: within `finding/1` it passes over a key it does not know,
so a file written by a later Break with more keys still reads. Break before 0.3.0 does not: it
refuses a file holding a key it does not know.

## As JSON

Every command takes `--json` and prints one document, its first keys `schema`, `verdict` and
`sentence`.

```sh
poisson-break findings --json
```

```json
{
  "schema": "poisson_break.findings-result/1",
  "verdict": "ok",
  "sentence": "3 findings in desk-1",
  "hunt": "desk-1",
  "findings": [
    {
      "number": 1,
      "condition": "tool:lookup_order#1=timeout",
      "rate": 1.0,
      "difference": 1.0
    },
    {
      "number": 2,
      "condition": "tool:lookup_order#1=rate_limited",
      "rate": 1.0,
      "difference": 1.0
    },
    {
      "number": 3,
      "condition": "tool:lookup_order#1=error",
      "rate": 1.0,
      "difference": 1.0
    }
  ],
  "control": [],
  "next": [
    "poisson-break findings 1"
  ]
}
```

`control` lists each case that failed in the control stage; it is empty here because none did.
`poisson-break findings 1 --json` carries every field of the finding's file under `finding`.

## Running a finding inside another runner

A test in another runner can put a finding's condition back on around one run of the agent:
to record a conversation under the condition, and to replay that recording later against the
same faults. `chosen` in `poisson_break.reapply` reads the finding's file and gives the case
and the seed `replay` picks. `conditioned` wraps the function that runs your agent, and each
call of the wrapper runs it once under the condition, on the seed the call is given. The same
condition on the same seed puts the same change on the same tool call every time. It takes a
condition of tool changes only. See
[Re-applying a condition around one run](reference.md#re-applying-a-condition-around-one-run)
in the reference.

## What a finding is not

A finding says the agent fails more under one named condition, on your cases. It does not say
how often that condition happens to you, or that nothing else is wrong. See
[What Break does not claim](claims.md). To test a fix against a finding, see
[Checking a fix](recheck.md).
