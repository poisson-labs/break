# What Break does not claim

Break reports what it ran and what it saw. This page says where that stops, so that a result is
read for what it is.

## A hunt that finds nothing

A hunt that ends `nothing found` means this: under the conditions the hunt tried, on the cases
you gave it, in the runs it had, no condition failed more than the control. It does not mean
the agent is safe, robust or reliable, and Break never says so. Three limits apply to every
hunt.

- **It tried only what was allowed and reachable.** A fault that `[vary]` leaves out was not
  tried. A tool no case calls was not touched. A tool classed `off`, or one that takes none
  of the faults that are on, got no fault. A call later than `max_call` was not changed.
  Every result prints these under `not looked at`, with a count of the single changes and the
  pairs that had no run.
- **It tried only your cases.** A request no case resembles was not tested. A case that fails every run
  with nothing changed is set aside, since no change can make it fail more, and the first line says how many
  of your cases were.
- **It tried each condition a few times.** The search runs a condition on a few cases. A
  failure that shows up one time in fifty can pass through a hunt unseen.

An agent that fails every case with nothing changed leaves no condition to try. The line then says
`the agent failed 60 of 60 runs with nothing changed, so there was nothing to compare`, and names
`poisson-break doctor --run`, which says what the agent does on its first case.

## A candidate

A hunt ends with candidates. A candidate is a condition that failed more than the control in
the few runs the search gave it, and it was chosen for having failed. That choice biases its
numbers upward. Break prints this under every list of candidates, and no candidate is called a
finding until the confirm stage has tested it on fresh runs.

## A finding

A finding is a candidate that the confirm stage tested against a control on fresh runs, every
case in both arms, and that failed more by Trace's test after the correction for testing
several candidates at once. (A case that failed every control run is set aside and is in
neither arm.) A finding says one thing: under this named condition, this agent failed more
often than under no change, on these cases, by this much.

It leaves three things unsaid.

- **It does not say how often the condition happens.** A finding says what the agent does when
  its look-up times out. It does not say how often your look-up times out.
- **It does not say that the failure matters.** `failed` means a run met the rule you set: an
  outcome you listed, a check of Break's, a check of your own. Whether that rule marks a real
  problem is your call.
- **It says nothing about other conditions.** A finding on a timeout says nothing about an
  error.

**A candidate that is `not confirmed` is not a pass,** and least of all where its line under `landed` says `in 0
of 60 runs`. Then no run met the fault, so nothing was tested there. The agent may not have made that call, a
fault that comes at a rate may have been drawn in none of the runs, or Break may not reach the tool. The count
is a count: Break does not know which of these it was.

The share a finding failed at in the confirm stage is from the stage that selected it, so it
runs high. Each finding also gets a reference run on fresh seeds, and a fix is compared with
that.

## A recheck

`recheck` runs each finding again on the agent as it is now and gives one of four phrases.
`fails less` means the finding's condition now fails less often than it did in its reference
run, by Trace's test. It does not mean the agent is fixed for conditions the finding does not
name. Nor does it mean that the agent copes with the finding's fault where that reached it in no new run:
`landed` then says `in 0 of 60 runs` beside `now`, and a note says that those runs do not show it.
`no significant difference` and `too small to tell` are not passes: the first saw no
change it could stand behind, and the second did not have the runs to see one. All four go by what
your settings call a failure: where the agent now ends runs as `failed` and `[fails] outcomes` does
not list the word, the first line says how many were not counted.

A recheck against old runs also spans time. If your agent calls a hosted model, that model may
have changed between the two sets of runs. Break prints the gap in days, and `recheck --old`
runs the old agent and the new one side by side instead.

`recheck --fixed` asks something else: whether a finding's fault breaks the agent as it is now. A pass
says four things less than it may seem to.

- **`stays fixed` is not proof that a fault does nothing.** It says that no more runs failed with the
  fault than without it, in the runs that were made. A fault that breaks the agent only now and then can
  pass; [more repeats](recheck.md#when-the-agent-does-not-fail-every-time) make that rarer.
- **It holds the findings you have and nothing else.** A fault that no finding names is not looked for.
- **It takes each run as the first.** Where the agent or its test environment remembers earlier runs, a fix
  taken out can stay green. Start each run clean.
- **It goes by the code and the settings in the pull request.** One that also changes what counts as a
  failure, or a finding's case, can pass with a fix taken out:
  [what it does not see](recheck.md#what-it-does-not-see).

## A rate

`rate` says how often the agent failed under one mix of conditions, on the cases you gave it, and
its sentence names both. Four things it does not say.

- **It is not a failure rate for your users,** unless the weights were counted from your own
  traffic as [the reference](reference.md#what-a-weight-is) says, what that rule takes for granted
  holds, and your cases stand for their requests. Break can check none of the three. On Break's own
  stress mix it is never one.
- **It does not compare two versions of an agent.** `confirm` and `recheck` do, with Trace's test.
- **It does not say which condition is to blame.** It is an average over the mix, and the counts
  under it are not findings.
- **Its range covers the luck of the draw and nothing else.** It needs every run to start clean, and
  is too narrow where one run can change the next.

## The numbers

Break computes no statistic. Every test, interval and adjusted p-value it prints comes from
Poisson Trace or Poisson Prove, and each finding prints the Trace command that gives its full
report. Break's own arithmetic is a failure share: failed runs divided by runs.

## Its own search

Break says what a hunt tried, what it found and what it did not look at. It quotes no figure
for how much faster its search finds failures than chance would. No such figure has been
measured.

## A check that calls a model

No model grades a run in Break's own checks. A check of your own may call one. Every finding
that rests on your check says so in its `judged by` line, and its numbers are as good as that
check.

## Your tools

Break calls your tools for real. A stand-in keeps a write tool from acting, and Break refuses a
write tool until its line says how it is made safe to repeat. Nothing else stands between a
hunt and what your tools do. Run Break against a test environment.

## What this version cannot test

- It cannot test an agent it cannot call as a Python function, or a tool it cannot reach: one
  neither named in `break.toml` nor wrapped in your code. Adapters for agent frameworks and for
  MCP servers are not in this version.
- A function you have not named as a tool is called as it is. Break does not look for tools on
  its own.
- It cannot change the conversation or the model's own calls. Those changes are named in the
  catalogue and need the adapters.
- It refuses `async def` tools, and an agent that is `async def` until a plain function runs
  it.
- It does not run on Windows. It runs on macOS and Linux.
