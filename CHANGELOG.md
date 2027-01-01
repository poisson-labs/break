# Changelog

## 0.3.13 (2027-01-01)

Mostly faults of Break's own, put right. After a fix, `recheck` shows the finding that changed, and one that
finished never comes back with the runs of an agent you have replaced. A command stopped by a limit says which
setting to raise. Four first lines no longer read as good news about an agent that was failing. One thing is
new: a hunt's folder says what ran on it and whether it finished, in `commands.json`.

### Coming from 0.3.12

- **Exit codes that moved:**

  | Command | When | 0.3.12 | 0.3.13 |
  |---|---|---|---|
  | `init` | a tool has a slash in its name | refused, 2 | 0 |
  | `hunt`, `rate` | the same | refused, 1 | 0 |
  | `doctor` | the same | `not ready`, 4 | `ready`, 0 |
  | `doctor --run` | the agent catches a tool's error whose text cannot be read | `not ready`, 4 | `ready`, 0 |
  | `hunt` | the hunt's folder may not be written | an unexpected failure, 3 | refused, 1 |
  | `findings` | `control_repeats` was lowered since the hunt | refused, 1 | 0 |
  | `findings`, `replay`, `recheck` | `cases` or `flagged` in a finding's file is no list | 0, mostly | refused, 1 |
  | `recheck --fixed` | the same | 0 or 4, by the cases it read | 4 |
  | `recheck --old` | a finding confirmed since has no reference runs | refused, 1 | 0 |
  | `recheck --fixed` | `--except` has a number of thousands of digits | an unexpected failure, 3 | refused, 1 |

- **A finding on a tool with a slash in its name cannot be read by 0.3.12 or older.** Upgrade every machine that
  runs `recheck` before you commit one. Otherwise 0.3.12, 0.3.11 and 0.3.10 open a hunt this version has run in,
  and the hunts, rates and findings you have are read as before.
- **Under `--json` no key is gone and none means something else.** `next` is now there in a measured rate, in a
  `confirm` of an agent that fails every run with nothing changed, and in `findings` where every case was set
  aside.

### What the commands do

- **A tool may have a slash in its name**, as `orders/lookup`, which some MCP servers use. `init`, `doctor`,
  `hunt` and `rate` refused it and asked for another name; now it is hunted, confirmed, replayed, rechecked and
  counted like any other. In `break.toml` it is written in quotes: `"orders/lookup" = "read"`. A colon and a
  space are still refused.
- **Four first lines say when it is the agent that fails with nothing changed.** They said it further down or
  not at all.
  - `doctor --run` says that the first case ended "failed" and that this is counted as no failure.
  - `hunt` that found nothing ends its first line with `and 3 of 6 cases were set aside for failing every run
    with nothing changed`.
  - `findings` with none to list says the same, and names `poisson-break doctor --run` where it is every case.
  - `confirm` of an agent that by then fails every run with nothing changed says so in place of `0 of 4
    candidates fail more than the control (1.000)`, and names `poisson-break doctor --run`. It gives no number
    of repeats that would decide, since none would: `repeats_needed` is null there.
- **An agent gets the error its own tool raised, also when Break cannot read that error's text.** A tool of
  yours can raise an error whose text raises or exits when it is asked for. Break keeps the text with the call,
  and what came of reading it went to your agent in place of the tool's own error. An agent that catches its
  tool's error did not catch that one, and the run read as `failed (crashed)` with nothing changed. The run now
  ends as your agent ends it, so such a run moves from failed to what the agent did.
- **A command stopped by `hours` or `dollars` says which setting to raise and what it is now.** `hunt`,
  `confirm`, `recheck` and `rate` named the limit alone and printed the command to go on with, which stopped
  there again. The line now says `so raise hours under [limits] in break.toml, now 2`, as `recheck --fixed`
  does, and the command has `--yes` where you gave it, so a job in CI can run it as it stands.
- **A plan and a no write nothing, also after a hunt that was killed.** A dry run of a hunt that was killed
  right after its control's last run marked that control complete in the hunt's store, and so did a no at the
  question, and `findings`. They now only read it. The hunt that goes on marks it.
- **`hunt` says in one line that it cannot write.** A hunt's folder that may not be written was an unexpected
  failure. A log of proposals, `proposals.jsonl`, that could not be written, as on a full disk, was said to be one
  that "could not be read". What may not be written is refused before anything runs, and the hunt is left as it was.
- **`confirm` on a hunt that has not finished says so.** It said that the hunt had no candidates and pointed to a
  new hunt, which pays for every run again. It now says whether the hunt was cut, stopped or failed, and points
  to finishing the one you have. Where its control has made all its runs and none was counted, a new hunt is still
  what goes on.
- **`confirm` that was cut before its reference runs says how many are left.** Its plan and its estimate were those
  of a whole new stage, in `--json` too, at more than twice the runs it then made.
- **`findings` shows a hunt whatever `control_repeats` is now.** Lowered since the hunt, it had `findings` refused
  with a word about starting a new hunt. It shows the control as it was made.
- **A finding's file whose `cases` or `flagged` is no list is refused, and the key is named.** `cases = "c1"` was
  read as the cases `c` and `1`.
- **A `recheck` that finished stays finished.** With a finding confirmed since whose reference runs a cut
  `confirm` had not made, the next `recheck` could show the finished one again, with the runs of the agent you
  have since replaced, or `recheck --old` was refused each time as one that "stopped short". The next `recheck`
  is a new one now and takes every finding.
- **A `recheck` that was cut with runs left is finished before a new one begins,** also where it was cut before a
  finding whose reference runs were made after it. That one read as finished, and the next `recheck` began
  another. One limit stays: a `recheck --old` cut twice, the last time between two such findings, can still be
  begun again. Its answer is right, and it makes more runs than it had to.
- **`recheck`'s `next:` line is for a finding that changed, where one did.** After a fix that made two of four
  findings fail less, it could show the report of one that had not moved. It is now one that fails more, else
  one that fails less, and only where none changed one that still fails or is too small to tell.
- **`recheck` of many findings is a table in a terminal 110 wide.** Each row that was too small to tell gave
  how many repeats would decide, which made the table too wide, so eight findings came out as 32 lines, one
  under another. Where the number is the same for each of them it now stands once, under the table. A row keeps
  its own number where they differ.
- **`recheck` in a clone says why it cannot compare, and what works there.** The stored runs are left out of a
  clone, and `recheck` said that a reference run had runs missing and that the agent of that day should finish
  it. It now says that the folder holds none of the hunt's runs, and its `next:` line is `recheck --fixed`,
  which needs none. A reference run that was cut part way reads as it did.
- **A renamed tool with a `wrap` line is told the way that keeps its findings.** With the old name and an `at` in
  `[tools]`, `recheck --fixed` said to use the new name there, which leaves the findings on a tool with no line.
  It says to keep the old name in the `wrap` line and to remove the `at`.
- **Each note of `recheck --fixed` is one line in its `--json` too.** Where a finding's condition held a line
  break, as a prompt of several lines under `[vary.env]` does, a note that named it was two lines in `notes` and
  one on the screen. The condition itself is kept as it is.
- **`--except` with a number of thousands of digits is refused as any other wrong value.**
- **`rate` ends with a `next:` line.** It fits what was measured: `poisson-break findings` where runs failed and
  the last hunt has findings to fix, `poisson-break hunt` where there are none yet, and `recheck --fixed` where
  no run failed. Fix a finding, `recheck` it, then `rate --again`. Where no run failed and the last hunt has no
  finding there is no such line, as before.

### For a tool that reads a hunt

- **A hunt's folder says what ran on it and whether it finished.** A hunt that was killed part way looked
  finished in its files, so a tool that reads the folder could not tell. `commands.json`, new in a hunt's folder
  and in a rate's, holds the last `hunt`, `confirm` and `recheck`, or the `rate`: when each began, when and how it
  ended (`done`, `stopped` or `failed`), and how many rows were stored. A command that was cut has no end, and
  neither has one that still runs. A row that goes missing later shows against the numbers. The reference has
  every key, under "What another tool may read".
- `confirm()`, `recheck()` and `run_rate()` write it from Python too.
- A hunt made before this version has no such file until a command writes on it: a run, or what a stop left to
  be written. Then only that command is in it.
- The `.gitignore` in "Checking a fix" leaves the file out, with the stored runs.
- **Ctrl-C while `hunt` writes its candidates says how many runs are kept,** in `--json` too. It said that
  nothing was.

### From Python

- **`base_probability` refuses a tool that was off in a table as one that was off in a word.** For
  `{ class = "off", repeatable = true }` it answered `not_in_mix`, as if the hunt had changed that tool. Hunts
  you have are read right too.
- **New names that only read:** `read_control`, `control_repeats_made` and `unfinished` in `poisson_break.hunt`,
  and `references_left` in `poisson_break.confirm`. `command`, in `poisson_break.hunt`, is for a program that runs
  a hunt's stages itself and wants them in `commands.json`. The reference has each.

## 0.3.12 (2026-12-30)

Break says in how many runs each fault reached your agent, so a result that rests on runs where nothing
happened no longer reads as an agent that copes. Four faults of Break's own are gone too: `confirm --repeats N`
could run the agent before its plan, with `--dry-run` as well; a tool whose name takes no fault read as "nothing
found"; a prompt of several lines stopped `hunt`; and an exception in CI that was out of date said so only in the
log of a green build.

### Coming from 0.3.11

- **A tool whose name takes no fault, such as `orders/lookup`, is refused now.** `doctor` exits 4 and `hunt` and
  `rate` exit 1, where all three exited 0. `init` exits 1 for one it finds in your code, where it exited 2.
- The other exit codes that moved are of two commands that stopped and now finish with 0: `hunt` on a prompt of
  several lines, and `init` on a tool with a dot in its name.
- **Under `--json` no key is gone and none means something else.** The new ones are named below.
- The hunts, rates and findings you have are read as before, and 0.3.11, 0.3.10 and 0.3.9 open a hunt this version
  has run in.

### New

- **Break says in how many runs a fault reached your agent.** `not confirmed` stood beside a fault that reached
  none of them as it does beside one your agent copes with. `in 0 of 60 runs` now says that no run met the fault,
  so nothing was tested there. The agent may not have made that call, a fault that comes at a rate may have been
  drawn in none of the runs, or Break may not reach the tool.
  - `hunt` has a column, `landed`, for each candidate.
  - `confirm` has a line for each candidate under its table, and `recheck` two for each finding, `before` and
    `now`. Two changes have a count for both together and one for each.
  - `replay` says of each change whether it reached the agent in that run, and on which call first.
- **A note says where the runs show nothing.** `confirm` and `recheck` print one for a fault that reached the agent
  in no run, beside a finding that now `fails less` too.
- **`recheck --old` says when the fault never reached the old agent.** An old agent kept as a copy can have a tool
  of its own, which Break does not reach. It then looks as if it never failed, and an agent nobody has fixed can
  read as `fails more`. For a fault on a numbered call the note says what to do about a copy: have it import the
  tool your agent calls.
- Under `--json` each candidate has `landing`, each finding `landing_before` and `landing_now`, a replay `landing`,
  and `confirm` and `recheck` have `notes`. From Python they are on `Tested`, `Rechecked` and `Replayed`, and
  `Hunt.landing(arm, condition)` counts any arm.
- A hunt you already have is counted from the runs it stored, with no new run. The counts move no verdict, no
  phrase and no exit code, and add nothing to a file a hunt keeps.

### What the commands do

- **On GitHub, `recheck --fixed` warns outside the log when an exception is out of date.** A finding named in
  `--except` that no longer breaks the agent had a note in the log of a green build, where nobody reads it, and
  the fix could then be taken out again and pass. It is a warning now: the run's page shows it, and the pull
  request's Checks tab counts it. The build stays green, and nothing else moves. An agent that fails by
  chance can bring it up once for a finding nobody has fixed.
- **`recheck --fixed` stopped by a limit says which setting to raise.** It printed the same command, which met
  the same limit again. The first line names `hours` or `dollars` under `[limits]`, with its value. The commands
  it prints to run again keep `--yes` where it was given.
- **A finding whose tool was renamed says how to keep it.** `recheck --fixed` ends with a `renamed?` row: keep
  the old name in `[tools]` and change its `at`, or keep it in the `wrap` line.
- **`confirm --repeats N` runs nothing before its plan.** After a confirm stage that was cut before a finding's
  reference runs, it made those runs first, unsaid, with `--dry-run` too or before you could answer no. It now
  refuses and names the command that finishes the stage. A `hunt` you do not start leaves no folder behind.
- **`doctor --run` says what `recheck --fixed` makes of a run that ended `failed`:** a failure, whether
  `[fails]` lists the word or not. What `doctor` and `hunt` count is as it was.
- **`hunt` tries a prompt of several lines.** A line break in a value under `[vary.env]` stopped it under `screen`,
  the default strategy. A hunt that stopped there goes on with the command it printed.
- **A tool whose name Break can put no fault on is refused by name.** A tool named `orders/lookup` got
  no fault, and `hunt` ended in "nothing found" as if it had held up; so did a name with a space, a colon or an
  accent. `doctor`, `hunt`, `rate` and `init` now name the tool before any run. An earlier "nothing found" says
  nothing about such a tool: give it another name and hunt again. The findings you have work as they did.
- **"Not looked at" names each tool no fault was put on:** one classed `off`, or one that takes none of the
  faults you turned on. Under `--json` they are `no_fault` in `not_looked_at`, a key that is there only then.
- **`init` takes a tool with a dot in its name,** such as `orders.lookup`. It wrote the name without quotes and
  then refused its own line.

### The docs

- **If your agent is not at the top of its repository, look where your `.gitignore` is.** "Checking a fix"
  gave the lines that keep stored runs out and did not say that they work only in the folder that holds
  `break.toml`. Anywhere else they match nothing, and `git add` takes the stored runs in.
- "Checking a fix" also says how to keep a finding when its tool is renamed, that a finding's number belongs to
  its hunt, and what a build costs with findings excepted.
- The reference names every key of every plan document, `estimate` and `source` among them, and every key of
  `not_looked_at` in a hunt's result.
- "Reading a finding" says what to do about a count of 0, and that a fault can land and leave the reply as it was.

## 0.3.11 (2026-12-29)

Break can hold a fix in CI. Put this line in the job that runs on every pull request, and the build
goes red when somebody takes a fix out again:

```sh
poisson-break recheck --yes --fixed
```

### Coming from 0.3.10

- **If your CI runs `recheck` with `--check` or `--old`, put the line above in its place.** `--check`
  compares with runs made while the agent still failed, so it passes a pull request that takes a fix out,
  and `--old` needs a copy of the old agent kept in the repository. Both work as they did.
- **The hunt you have will do.** One made by 0.3.4 or later is held as it is. Commit its `hunt.json` and
  its `findings/` folder, beside your agent, `break.toml` and the case file.
- No exit code moved, and under `--json` no key is gone and none means something else.

### New

- **`recheck --fixed` checks that every finding stays fixed.** It runs the agent as it is now on each
  finding's cases, with the finding's fault and with none, and compares the two with Trace's test. It
  compares with no earlier run, so it works in a fresh clone.
  - **Green, exit 0:** no fault that a finding names breaks the agent.
  - **Red, exit 4:** a fault breaks the agent, or a finding could not be checked, as when its file is gone,
    Break no longer reaches its tool, or a case fails every run with no fault too. A row says which, and
    `next:` is the command that shows the failure in your own clone.
  - A build that meets a cap in `[limits]` has checked nothing, and exits 3.
- **`--except 2,5` names the findings nobody has fixed yet.** On the first day that is all of them, and the
  red screen has the option ready to copy. They are run and shown, and fail nothing; a note says when one
  no longer breaks the agent.
- **`--repeats N` sets how often each case is run.** `--repeats 10` is for a fault that breaks the agent
  only now and then, and for an agent that often fails by itself.
- **`--strict` beside `--fixed`** is red too where more runs failed by too few to tell, and where a fault
  landed in no run.
- **What it counts as a failure** is what `[fails]` lists now, what `hunt.json` says it listed when the
  hunt was made and gone on with, and a run the agent itself ends as `failed`. Taking one of those words out of
  `[fails]` does not turn the build green.
- **What it does not see:** a fault that no finding names; one that breaks the agent only now and then, at the
  usual count; a fix taken out where the agent or the test environment remembers earlier runs; and a
  pull request that also renames the outcome, loosens a check or changes a finding's case. "Checking a
  fix" has the whole list.
- Under `--json`: `poisson_break.fixed-plan/1` and `poisson_break.fixed-result/1`.

### What the commands do

- **`replay` works in a fresh clone.** It needed the hunt's stored runs, which are not committed, so the
  command a red build names could not be run by the person who read it. With `hunt.json` and `findings/`
  alone it runs the first case Trace flagged, or the finding's first case where Trace flagged none, on that
  case's first seed, and a note says which. In the folder that hunted nothing moved.

### The docs

- **"Checking a fix" has one way to hold a fix in CI,** with the workflow to copy, what it costs, what to
  do on the first day, and what it does not see. The part that kept a copy of the old agent for `--old`
  in CI is gone.
- The reference names `key` and `line`, which say where the problem is in a `not ready` document of
  `doctor`. Both have been there since 0.1.0.

## 0.3.10 (2026-12-28)

Break says when runs your agent ended as `failed` were not counted as failures: in `hunt`, `rate`,
`doctor --run`, `confirm`, `recheck` and `replay`, each of which read as good news about an agent
that was failing. `replay` shows what a crash raised, and says when a tool's stand-in ran and the
tool did not. Hunts and rates made by 0.3.9, 0.3.8 and 0.3.7 are taken up as before, and 0.3.9 and
0.3.8 open a hunt this version has run in.

### Coming from 0.3.9

- **One exit code moved:** `doctor --run` exits 4, `not ready`, for an agent that crashes on its own
  first case. It exited 0, `ready`.
- **Under `--json` no key is gone and none means something else.** New ones are
  `outcomes_counted_ok`, there only when there is one, `stand_in_ran` on each call of `replay`, and
  `run` in every `not ready` document of `doctor`. `error` of a `replay` was null for a crash, and
  now holds what the agent raised.

### What the commands say

- **`replay` says when a stand-in ran and the tool did not.** For a tool with a `stand_in`, the column
  "real tool ran" said `yes` where only the stand-in had run, so a refund that nobody sent read as
  sent. It says `no, its stand-in did`. Under `--json` each call has `stand_in_ran` beside `real_ran`,
  which keeps its meaning: true when the tool or its stand-in ran (#147).
- **`hunt` names an outcome your agent reported that was counted as no failure.** An agent that
  catches its errors and ends the run as `failed` was counted as having done fine unless
  `[fails] outcomes` listed the word or another check failed the run, and nothing said so. A row now
  gives the word, how many runs ended so and the line to set. It is there for `failed`, from an agent
  that ends every run so too, and for a word that a change brought. Under `--json` it is
  `outcomes_counted_ok`, there only when there is one. `init` has a row of its own for it, where it
  stood at the end of a long one (#148). A hunt that is stopped partway has the row too, for the runs it
  holds. One that found nothing says it in its first line where the word is `failed`: `no condition
  failed more than the control in 80 runs, with 80 that ended "failed" not counted as failures`.
- **`rate` says so of runs your agent ended as `failed`,** where it said `failed in 0 of 200 runs: at
  most 1.9%` of an agent that ended 24 of them so. The first line now says `with 24 that ended "failed"
  not counted as failures` before the number, and an `outcomes` row has the line to set. The number and
  its range are what they were. Under `--json` it is `outcomes_counted_ok`, and from Python the same on
  a `Rate`. A rate made by 0.3.9 or before says it when it is shown again (#152).
- **`doctor --run` calls no agent ready that crashed on its own first case.** It said `ready`, exit 0,
  and named `hunt` next. It is `not ready`, exit 4, with what the agent raised as `replay` shows it, and
  names itself to run again. `--json` still has all it says of the agent. An agent that fails that case
  in another way is ready, and the first line now says that it failed. A run ended as `failed` that
  nothing counts has the `outcomes` row, and one that could not be counted says why. Under `--json`,
  every `not ready` document has `run`, null where no run was made or the run met a tool that
  `break.toml` does not list, and `error` is in it for a crash. From Python, `run_once` hands back
  `error` and `reported` on its row (#153).
- **`replay` of a crash shows what the agent raised,** with the message and the file and line of your
  own code, and `error` under `--json` holds the same line, where it was null. An error's message can
  hold what the agent read, so it is shown and written to no file (#149).
- **`recheck` says first when findings fail more,** as in `4 of 8 findings now fail more, 0 fail less`,
  where it counted only those that fail less. A `--check` that fails ends with a line that says why:
  which findings fail more and, under `--strict`, which are too small to tell or were not rechecked.
  The screen has one `next:` line, for the finding that matters most, where it had one for each;
  `--json` still has them all. No phrase and no exit code moved (#150).
- **`recheck` says when the agent now ends runs as `failed` and they are not counted.** It said `3 of 3
  findings now fail less` of an agent that had crashed under a fault and now catches the error and ends
  every run so. The first line goes on `, with 180 of 180 new runs that ended "failed" not counted as
  failures`, and an `outcomes` row under the table has the line to set. Reference runs that ended so are
  not called new. Under `--json` it is `outcomes_counted_ok`, there only when there is one, and from
  Python `ended_failed_before` and `ended_failed_now` on a `Rechecked`. No phrase and no exit code moved,
  under `--check` too: it goes by what the settings call a failure (#155).
- **`replay` says so of a run your agent ended as `failed`,** where it said only `did not fail`. The first
  line goes on `: the run ended "failed", which is counted as no failure`, and an `outcomes` row has the
  line to set. The verdict word and `outcome` are what they were. Under `--json` it is
  `outcomes_counted_ok`, there only when there is one, and from Python `reported` on a `Replayed` (#155).
- **`confirm` says when the agent ended runs as `failed` and they were not counted.** It said `nothing
  confirmed  0 of 3 candidates fail more than the control` of an agent that crashed when it was hunted and
  caught the error by the time it was confirmed. The first line now ends with how many of the stage's runs
  ended so, and an `outcomes` row has the line to set. Under `--json` it is `outcomes_counted_ok`, there
  only when there is one. No verdict and no exit code moved.
- **`hunt` says when the agent fails with nothing changed and nothing was searched.** It opened with `no
  condition failed more than the control`, and named no command, for an agent that crashed in every run
  for want of a key. The first line now says `the agent failed 60 of 60 runs with nothing changed, so
  there was nothing to compare`, and `next:` is `poisson-break doctor --run`, which says what the agent
  raised. It is the same where some cases fail so and nothing can be changed in the others. The verdict
  word, `nothing found`, and exit code 0 are what they were (#156).
- **`confirm` names its two numbers** `rate` and `difference`, as `findings` does, where one column
  headed `numbers` held both. A candidate too small to tell shows its rate beside the repeats that would
  decide, where it had only the repeats. One with nothing to compare shows `no rate` and `not measured`,
  where it had `no numbers`. `recheck` heads its shares before and now `rate`.
- **An error whose own text cannot be read no longer ends `doctor` or `hunt`.** One raised as the agent,
  a stand-in or a strategy loads, or by a check of your own, that exits or raises as its text is read
  ended the command with that exit code and nothing printed, or as an unexpected failure. It is named by
  its type, and the command answers as it does for any other.

## 0.3.9 (2026-12-27)

`recheck` says when a finding still fails, and how to give it the repeats that would decide. "Checking
a fix" says what a recheck in CI can and cannot see, and which files to commit for one. Every stored
run says which function was called and, where another tool hands one over, which version of the agent
the command was given. Small faults are put right. Hunts and rates made by 0.3.8 and 0.3.7, and hunts
made by 0.3.6, are taken up as before.

### Coming from 0.3.8

- **Break 0.3.6 and before cannot open a hunt this version has run in:** they refuse a record with a
  key added, and most of their commands end in an unexpected failure, exit 3. 0.3.7 and 0.3.8 open
  it.
- **Exit codes that moved:** `confirm --dry-run` and `recheck --dry-run`, where Trace is missing, too
  old or answers in a form Break does not read, exit 1. They printed a plan and exited 0.
- **If your CI runs `recheck --yes --check`,** it cannot see a fix taken out again. It compares with
  runs made while the agent still failed, and a fix taken out is no worse than that. "Checking a fix"
  now says so, and what `--old` can see instead.

### Checking a fix in CI

- **The page says which files to commit, with a `.gitignore` for them,** and what they hold of your
  own: `hunt.json` has every version of the settings the hunt ran under, a value you have since taken
  out among them. It also says when `--strict` fits: once every finding is fixed.
- **Finding files made by 0.3.8 and before hold the full path of their folder,** and this version leaves
  them as they are. The page gives the command that takes it out.
- **Finding files with no `hunt.json` beside them are said to be that (#137).** Every command that
  opens a hunt said "there is no hunt yet" and offered a new one. The exit code is 1, as it was.

### What a run's record holds

- **`agent_version` is new:** what the environment variable `POISSON_AGENT_VERSION` held as the
  command began, when that is 64 lowercase hexadecimal characters, and null otherwise. Another tool
  may hand them over; Break keeps them as given and makes nothing of them. Both sides of
  `recheck --old` hold the one the command was given, so on the old side it does not say which version
  the old agent is.
- **`target` is new:** the `module:name` that was loaded and called for the run. On the old side of
  `recheck --old` it is the one `--old` names. It is null for a target a program made and handed to
  Break from Python.
- Both are in the record at `meta["poisson_break"]` of each row in a hunt's store. Runs made before
  have neither key, and read as null. No screen and no `--json` document changes for them.

### `confirm`, `recheck` and the settings

- **`recheck` says "still fails" first (#141)** in the row of a finding that failed before and fails
  now, no less often, where Trace does not say `fails more`: `still fails, too small to tell`. `--json`
  gives the phrase alone, as before, and no exit code moves.
- **A line under `recheck`'s table says how to give a finding the repeats that would decide (#138),**
  where Trace gives a count of them.
- **The old side of `recheck --old` is stored under its own function's name (#132),** for each
  finding whose old side this version begins. Its manifest in the hunt's store gave the function in
  `break.toml` as `target_id`, for runs of the one `--old` names. An old side that 0.3.8 began keeps
  that name when this version finishes it, and each run made since names its own function in `target`.
  Where both sides fail equally often on every case, the report of Trace 0.6.2 and earlier now says
  that one run may replay the other; the two sides run on seeds of their own, so neither does. Its
  verdict and numbers are the same.
- **A missing or old Trace is refused in place of the plan (#133).** `confirm` and `recheck` printed
  the whole plan and refused after it.
- **A whole number above 9223372036854775807 is refused as that (#134).** The line said that it was
  not a whole number of 0 or more.

### Files and the library

- **A finding's file names no folder of your machine (#139).** Its `trace` line held the store's full
  path. It is now the path from the folder `confirm` ran in, and the full path only where the store
  is outside that folder. This version and 0.3.8 each read the other's files. `--json` and
  `Finding.trace` keep the full path. Both are made from the hunt's `confirm.json`, as before, so with
  only `hunt.json` and `findings/` there, `trace` is null.
- **`hunt.json` leaves out the keys of a dictionary your agent keeps its tools in (#145).** For a tool
  found by `at`, `places` held each key as it was, and a key can be a customer's name. It now says
  `my_app.agents:TOOLS[...]`, once for each dictionary or list. A hunt made before keeps what it holds
  and is taken up as it was. `doctor --json` and `Reached.places` still give the key.
- **Files are checked more strictly when read,** a hunt's log of proposals among them.
- **New names:** `check_trace` in `poisson_break.confirm`, which refuses a Trace that `confirm` and
  `recheck` would refuse, `short_command` there, which gives a finding's Trace command with the short
  path, and `agent_version` on `open_hunt` and `open_rate`. From Python the environment variable is
  not read.

### Changes 0.3.8 made that its own entry left out

- **A file that is a pipe, a device or a folder is refused at once:** a finding file, `hunt.json`,
  `candidates.json`, `confirm.json`, `proposals.jsonl`, `break.toml`, the case file or `rate.json`. A
  command waited on a pipe for ever.
- **A `rate.json` nested too deep, and a log that may not be opened, exit 1** in one line. They were 3.
- **A number too long, or lists too deep, for Python** in the settings, the cases, the candidates or a
  log ends in one line that does not quote the file.

## 0.3.8 (2026-12-25)

Small faults put right in `hunt`, `recheck` and `rate`, and stricter reading of files. Hunts made
by 0.3.7 and 0.3.6, and rates made by 0.3.7, are taken up as before, but for the first point below.

### Coming from 0.3.7

- **A hunt or a rate whose `store` is a link to a place outside its own folder is refused,** exit 1,
  by every command that opens it. Linking its whole folder, or the runs folder, still works: move
  the store back, or link the folder in its place.
- **A whole number above 2^63 − 1 in `break.toml` is refused.** No setting needs one.
- **Exit codes and verdicts that moved:**

  | Command | When | 0.3.7 | 0.3.8 |
  |---|---|---|---|
  | `hunt`, `doctor` | the settings let the hunt change nothing | `nothing found`, 0; `ready`, 0 | refused, 1; `not ready`, 4 |
  | `hunt` | a strategy proposes a range of calls that ends past `max_call` | ran it | refused, 1 |
  | `recheck` | one finding cannot be compared, and others can | refused after the runs, 1 | `rechecked`, 0; with `--check --strict`, 4 |
  | `recheck --dry-run` | the recheck cannot be made | a plan, 0 | refused, 1 |

### `hunt`

- **Shrinking keeps a smaller change only where it failed (#118).** A candidate that failed once in
  its own runs could be cut down to a change that never failed, and `confirm` then tested that one
  and not the pair that did fail. A smaller change is now kept only when it also failed at least
  once. A hunt that has its candidates keeps the ones it wrote.
- **Settings that let a hunt change nothing are refused (#119).** The hunt ran its control and said
  `nothing found`, which in CI reads as an agent nothing could break. It now stops before any run,
  in a line that names `[vary]`. A hunt that is already there still opens.
- **A strategy's range that ends past `max_call` is refused (#122),** as one that starts past it is.
- **A long bad condition name is refused at once (#123).** A name of a few thousand characters took
  seconds. A call number too long to read is refused as any other bad name is.
- **`hunt.json` says `git failed` for a repository git does not answer about (#124),** such as one
  owned by another user. It said `not a git repository`.

### `confirm`, `recheck` and `rate`

- **A finding `recheck` cannot compare no longer hides the others (#120, #128).** One whose reference
  runs were none of them counted, or one left with no case counted in both sets of runs, ended the
  whole recheck in an error after its runs. It is now named as `not rechecked`, with why, and the
  others are compared and shown; under `--json` it is in `not_rechecked`.
- **The plan of `recheck` gives the number of runs it makes (#121).** After a finished recheck and one
  more confirmed finding it gave fewer.
- **A recheck that cannot be made is refused in place of its plan (#127):** a finding's reference
  runs are missing, or an earlier recheck stopped short and was begun the other way.
- **The three print what their runs cost, where prices are set (#129, #130).** In `confirm` and
  `recheck` it is the total of the whole hunt, the number `--json` holds as `dollars`.

### Files and the library

- **Files are checked more strictly when read:** the settings, the cases, logs, candidates, and the
  files of a hunt and of a rate.
- **New names:** `planned_recheck` and `PlannedRecheck` in `poisson_break.confirm`, what a recheck
  would do now, and `check_changes` in `poisson_break.hunt`, which refuses settings that let a hunt
  change nothing.

### Changes 0.3.7 made that its own entry left out

- **`findings` on a finding whose numbers are out of range exits 1,** in a line that names the file.
  It was 3, an unexpected failure, or 0.
- **`replay`, `recheck` and `reapply.chosen` refuse a finding whose store leads outside its hunt.**
- **`findings N` on a hunt that was moved shows the store where the hunt is now,** in its `next:`
  line and under `--json`. It showed the place the hunt was confirmed in.
- **`trace` in the document of `findings N --json` can be null,** where the hunt no longer holds the
  confirm stage the finding came from.

## 0.3.7 (2026-12-24)

One new command, `rate`, says how often an agent fails under a mix of conditions. The rest puts
faults right, most of them in hunts taken up again, in the cap in dollars and in what counts as
the agent's failure. If you have hunts made by 0.3.6 or a CI step on an exit code, read "Coming
from 0.3.6" first.

### New: `poisson-break rate`

- **`rate` measures how often the agent fails under a mix of conditions.** You write a small file
  that says what can be wrong when a request arrives and how often, name it in `break.toml` under a
  new table, `[rate]`, with `mix` and `draws`, and the command draws that many runs from it and
  prints one sentence: which mix, on how many cases, how many runs failed, and the share with a 95%
  range. With no mix it runs on Break's own stress mix, every change the settings allow equally
  likely, and says that this is not your traffic. It shows a plan and asks first, as `hunt` does; a
  stopped rate gives no number until it is finished, and `--again` makes a new one. `init` takes
  `--mix` and `--draws`, and `doctor` shows the mix. [Measuring how often your agent
  fails](https://github.com/poisson-labs/break/blob/main/docs/rate.md) goes through it.
- **Every new hunt keeps the mix it was made under,** and `base_probability` in
  `poisson_break.distribution` says how often a stored run's condition is met under it. `hunt.json`
  gains `kind`, `hunt` or `rate`, and `distribution`, the whole mix, and each arm's line gains
  `probability_kind`. A stored run's record gains no key; its `stage` can now be `rate`. A new hunt
  is refused when the file `[rate] mix` names is missing or bad.

### Coming from 0.3.6

- **Take up again any hunt that said `nothing found`:** `poisson-break hunt --hunt NAME`. 0.3.6
  printed that, exit 0, for every hunt taken up again, whatever the hunt had found (#91, #108). It
  also printed it where a hunt had no runs left to search with (#99), where it stopped while
  shrinking and was given more `runs` (#109), and where none of a stage's runs could be counted
  (#116). This version prints what the hunt found, makes only the runs that are missing, and says
  so where nothing can be read from it. Where `nothing found` was right, nothing runs and the
  answer is the same.
- **Some hunts now stop, exit 3, or are refused before any run, exit 1, where they ran.** `doctor`
  says `not ready`, exit 4, for each that is refused:
  - **A cap in dollars, and an agent that gives no token count** (#98). The cap did not hold for
    such an agent. The hunt now stops, for `no token count`: after the first run that came
    back without one, or once ten runs have given none. Hand back `tokens_in` and `tokens_out`, or
    take the prices and the cap out of `[limits]`, and go on with the same hunt.
  - **More cases than the runs have room for** (#99, #109). Under `random` or a strategy of your
    own, a hunt that leaves the search no room is refused. At the defaults that is 61 cases or more.
    The line names the smallest `runs` that fits. `screen`, the default, holds nothing back and works
    as before.
  - **An `async def` agent, check of your own or strategy** (#85, #103). It loaded and then nothing
    could be counted. The line says how to wrap it in a plain function.
  - **A `[vary.env]` table where one name would stand for two conditions** (#113): a value or a
    setting's name that holds ` + ` followed by the start of a change, such as `1 + input:typos`,
    or two lines that give one name, such as `"a=b" = ["c"]` beside `a = ["b=c"]`.
  - **`[fails] run_seconds` above 100,000,000.** No timer holds it, and every run read as a crash.
- **Hunts you already made keep the text of a check's error (#101).** When a check of your own
  raised, or a stand-in or a fault did, 0.3.6 wrote the error's text into the hunt's `store/`, and
  that text often quotes the agent's reply. It stayed on your own disk, and the reference said it
  was not there. This version stores the error's type and none of its text. It does not rewrite old
  hunts: to drop the text, delete the hunt's folder under `break-runs/`.
- **Exit codes and verdicts that moved:**

  | Command | When | 0.3.6 | 0.3.7 |
  |---|---|---|---|
  | `hunt`, `confirm`, `recheck` | a cap in dollars, and no run gives a token count | ran on, 0 | `stopped`, 3 |
  | `hunt`, `confirm`, `recheck` | none of a stage's runs could be counted | `hunt` and `confirm` 0, `recheck` 1 | `stopped`, 3 |
  | `hunt`, `doctor` | the plan leaves the search no room | 0 | refused, 1; `not ready`, 4 |
  | `hunt`, `doctor` | an `async def` agent, check or strategy | ran and counted nothing, 0 or 3; `ready`, 0 | refused, 1; `not ready`, 4 |
  | `hunt`, `doctor` | the module of a stand-in calls `sys.exit` | that module's own code, 0 among them | refused, 1; `not ready`, 4 |
  | `hunt --hunt` | the hunt had found something | `nothing found`, 0 | `found`, 0 |
  | `hunt --hunt` | its search had no runs left | `nothing found`, 0 | `stopped`, 3 |
  | `hunt --hunt` | it was killed as a run was being made, or its log holds a refused proposal | refused, 1 | goes on |
  | `hunt --hunt --dry-run` | `control_repeats` was raised since | a plan, 0 | refused, 1 |
  | `hunt` | it finds a setting whose value holds ` + ` or whose name holds `=` | unexpected failure, 3 | `found`, 0 |
  | every command that opens a hunt | a store that cannot be read | unexpected failure, 3 | refused, 1 |
  | `confirm` | a `confirm.json` damaged by hand | unexpected failure, 3 | refused, 1 |
  | `recheck` | `control_repeats` was lowered since | refused, 1 | runs |

- **`--json`.** `init --json` holds the command that writes the same file under `again`, and no
  longer in `next`. With prices set, the result of `hunt`, `confirm` and `recheck` holds `dollars`,
  the total over every run the hunt has stored and null when nothing could be priced, and
  `no_token_count` when it is not 0.
- **What Break 0.3.6 and before makes of this version's files.** They read, confirm, replay and
  recheck a hunt made by this version, and their `hunt --hunt` says `nothing found` over it, as over
  their own. They refuse a `break.toml` whose `[rate]` table is set, and
  read one where it is commented out, which is how `init` writes it. When the folder made last
  holds a rate, their `findings` and `confirm` look there and find nothing: name your hunt with
  `--hunt`. Their `hunt --hunt` on a rate is an unexpected failure, exit 3.

### Hunts taken up again

- **A hunt taken up again ends as the same hunt left to run (#91).** A hunt stopped by a cap, by
  Ctrl-C or by a killed process skipped the conditions its log listed and it had not yet run, so it
  could miss a failure. It now makes the same calls in the same order and only the runs it lacks.
- **A hunt that has its candidates prints them, whatever the settings say now (#108).** Such a hunt
  has ended: it makes no run and leaves its files as they are, and a new hunt searches further.
- **A hunt has the runs to shrink what it found (#109).** Under `random` or a strategy of your own
  it holds back three runs a case for each candidate, where it held two and a pair takes three:
  `candidates` × 3 × `cases_per_condition`. The same settings leave the search fewer runs than
  before. A hunt stopped while it was shrinking and given more `runs` finishes that first. A
  strategy that proposes three changes at once can still stop there, and more `runs` finishes it.
- **A hunt killed as it was being made, or as a run was being made in its store, can be taken up
  (#89, #112).** It was refused, exit 1, in a line that named itself as the command to run next, or
  left an empty folder that held its name.
- **A hunt taken up after a setting or the cases changed says what changed (#104).** With
  `control_repeats` edited, or other cases in the file, the line names the setting with both
  numbers, or the cases that are missing and new, before the plan. The same cases in another order
  are the same hunt.
- **A hunt whose strategy proposed something Break refuses can be taken up again** once the
  strategy is mended. Its `proposals.jsonl` could not be read back.
- **A stage with no counted run is never a result (#116).** Break stops when more than a tenth of a
  stage's runs could not be counted, and looks for it from ten runs on. Three cases at three repeats
  are nine, so a check that raised every time ended in `nothing found` or `nothing confirmed`. Such
  a stage now stops where it ends, with why the last run could not be counted. With the cause
  mended, the `next:` line starts a new hunt. `confirm` says the same of such a stage that 0.3.6
  finished.

### What counts as the agent's failure

A stored run keeps the kind it was given, so a hunt or a finding made by 0.3.6 reads as it did.

- **`duplicate_write` is no longer given to a run that wrote once, or that sent no second copy after
  the loss.** It counted a write whose first call the tool itself refused, by raising (#83); a
  retry that the tool refused (#87); two equal writes sent at the same moment, from two threads say
  (#100); and `{"urgent": 1}` after `{"urgent": true}`, which Python calls equal (#92). Arguments
  are now compared as JSON tells values apart, keys and numpy's truth values among them, and held as
  they were when the call was made, so an argument the agent changes later no longer hides a write
  sent twice (#111).
- **A stand-in or a fault that calls `sys.exit` during a run is not the agent's crash (#110).** The
  run was stored as `crashed`, so a hunt could blame the agent for it. It is now not counted.
- **A failure word from your own check is 64 characters at most.** A longer one is not a word, and
  its run is not counted. The word is still stored as your check returns it.
- **A check whose error has no readable text no longer ends the hunt.** The run is not counted.

### Cost and caps

- **A run with no token count is priced (#98),** at the dearest run that gave one and at least at the
  side it gave, where it was priced at nothing. While no count has cost anything, the hunt stops as
  above; taken up, it makes one run and is judged again with it. A side priced at 0 needs no count.
  Without prices nothing changes.
- **No total reads `$0.00` for runs nobody could price (#98).** A total with estimated runs in it
  says `at least` and how many runs gave no token count, and is `cost unknown` when nothing could
  be priced. A count can be any library's whole number, numpy's too.
- **`confirm` and `recheck` print only the limits that stop them (#84).** Their plan's `cap` row
  named `[search] runs`, which holds neither.

### Settings, `init` and what is printed

- **A setting whose value holds ` + `, or whose name holds `=`, can be varied (#113),** such as
  `prompt = ["concise + polite"]`. A hunt that found one ended in an unexpected failure.
- **A change at a rate under 0.0001 can be read back.** `tool:a~0.00001=error` was stored as
  `tool:a~1e-05=error`, a name Break refuses, so its finding could not be replayed.
- **`init` on your own agent names `doctor` next.** It named itself, a command that is refused where
  the file now is.
- **The `init` line for a tool nobody classed runs whatever the tool is called,** with a dot, a
  space or an accent in its name too.
- **The README says the Python it needs before the first command, and that command is `python3`.**
  With only the Python macOS ships there is no `python`, and its `python3` is older than Break needs.
- **A stop for runs that could not be counted says why the last one was not,** and `replay` prints
  that line in full.
- **A `note:` wraps at a terminal's width,** as the lines round it do.
- **A run's time limit leaves your program's own alarm as it was** in three cases where it did not.

### Findings and `reapply`

- **Finding files are checked more strictly when read,** by `chosen` and by `findings`, `replay`
  and `recheck`. Every finding file a Break has written still reads.
- **`conditioned` says how to put back a fault of your own (#94):** import the module that registers
  it in `prepare`. The refusal asked for what was already so.
- **A finding file that cannot be read is refused with the reason (#95),** such as `could not be read
  (Permission denied)` or `(line 4 is not text in UTF-8)`.
- **A refusal of `conditioned` names the change you wrote (#96),** and one of a finding on a setting
  whose value holds ` + ` says it is not a tool change.
- **`conditioned` raises where a stand-in or a fault exits (#102, #110).** It ended your program.
- **`reached` is right after the first call** of a target that imports the agent inside itself, and
  a run no longer needs the folder the process started in.

### Files and the library

- **A record with a key added can be read (#88).** `poisson_break.run/1` and `proposals.jsonl` gain
  keys without a new number, and this version passes over one it does not know. Break before 0.3.7
  refuses such a record.
- **New names,** for measuring a rate from Python and for asking a hunt about itself among them, are
  in [the reference](https://github.com/poisson-labs/break/blob/main/docs/reference.md). No public
  name was removed.

## 0.3.6 (2026-12-17)

Break installs Trace on Python 3.14 too, so `confirm` and `recheck` work there. No command,
option or file format changed.

- **Trace on Python 3.14 (#80).** Break required Trace only below Python 3.14, so on 3.14 an
  install left Trace out, and `confirm` and `recheck` refused, saying Trace runs on Python 3.11
  to 3.13. That stopped being true when Trace began to install on 3.14. Break now requires Trace
  on every Python: `poisson-trace>=0.1.0` below 3.14, as before, and `poisson-trace>=0.5.1` on
  3.14 and later, the first Trace that installs there and passes Break's tests. The README, the
  reference and NOTICE say so.
- **The refusal for no Trace is the same on every Python.** Where Break was installed without
  Trace, `confirm` and `recheck` refuse as they do on 3.13, and `doctor`'s note names no Python.
  The `next:` line that made a Python 3.13 environment is gone.
- **The 3.14 floor is tested.** CI and the release run the suite on Python 3.14 with every
  requirement at its lowest version there, as they do on 3.11. The release's install check runs
  Break beside Prove and Trace on 3.14, with pip and with uv, at the newest and at the lowest
  versions, and installs Break alone there to see its requirement bring Trace. The `dev` extra
  asks for mypy 2.4.0 or later on 3.14, the first that reads the newest numpy's type stubs there.
- The tests no longer carry recorded Trace answers for Python 3.14: they run there against the
  Trace an install brings, as on every other Python.

## 0.3.5 (2026-12-16)

The `next:` lines that hand you Trace's command print a short store path, the reference promises
the target's own outcome word to other tools, and Break needs Prove 0.7.1 or later. No command,
option or file format changed; the `next:` lines of `findings N` and `recheck` did.

- **A short store path on the `next:` lines (#23).** `findings N` and `recheck` end with the
  `poisson-trace fix-check` command behind each finding. The path after `--store` is now taken
  from the folder the command runs in when that folder holds the store, such as
  `break-runs/desk-1/store`. A printed Trace command then works only from the folder it was
  printed in. When the hunts are kept elsewhere it is the full path, as before. The full
  command, with the store's full path, is in the finding's file and under `--json` (`trace`
  and `next`), and in the finding's `trace` in Python, for use from any folder.
- **The pages show those lines.** "Reading a finding" and "Checking a fix" left them out, since
  each held a full path.
- **`target_outcome` is promised.** The reference lists `meta["poisson_break"]["target_outcome"]`,
  the outcome the target itself reported for a run, among what another tool may read. It also says
  that `meta["poisson_break"]["failure"]["signals"]` stays, like every key of `poisson_break.run/1`,
  but which counts it holds and what each one counts are not promised, so another tool should read
  the kind instead. It gives a table of how Break's failure kinds read in Trace.
- **Plain help on Python 3.14 (#76).** Python 3.14 colours a command's help on a terminal by
  itself, and `--plain` did not turn that off. The help is plain text there, as on 3.11 to 3.13.
- **NOTICE corrected (#68).** Prove and Trace are required from a lowest version up, not pinned
  to one. The packages that arrive through them are listed with their licences, in place of a
  line that said Prove's NOTICE documents them.
- **Prove 0.7.1 or later.** Break requires `poisson-prove>=0.7.1`, still with no upper bound: it
  is the first Prove that documents as public every Prove name Break imports, where `SweepSpec`
  and `executor.plan` were private before. `pip` and uv bring it in when they upgrade Break.

## 0.3.4 (2026-12-11)

A hunt records the commit it ran on, so a test made from one of its findings can check the
code before a fix against the code after it. No command, option or printed line changed.

- **`hunt.json` gains `commit`.** A new hunt holds the `HEAD` of the repository holding the
  folder the command runs in, as `sha` (the full id), `clean` (whether any tracked file differs
  from it; untracked and ignored files do not count) and `why_not`, which is `null` when there
  is a commit and otherwise one of four words: not a git repository, no commit yet, git not
  found, git failed. It is written once, when the hunt is made.
- **`hunt.json` gains `later_commits`.** A hunt opened again reads the commit before its first
  run and, when it differs from the last one recorded, adds an entry with `at` and the same
  three keys. A hunt made by an earlier version has no `commit` and is never given one; its
  first run under this version adds a `later_commits` entry.
- **Git is optional.** With no git, or one that fails or takes more than ten seconds, a hunt
  runs and prints exactly what it does with git, and the reading says why there is no commit.
  Break runs only `git rev-parse` and `git status`, with no prompt and no network, and writes
  nothing into the repository.
- **The schema id does not change.** The file stays `poisson_break.hunt/1`, as keys are only
  added; earlier versions of Break read a hunt this version writes.

## 0.3.3 (2026-12-09)

`poisson_break.reapply` refuses as its reference says, and the reference lists everything the
module makes public. No command, file format or printed line changed.

- **The reference lists the module's whole public surface.** `REAPPLIED_SCHEMA` and
  `REAPPLIED_KEY` with their values, `Conditioned.condition`, `.last` and `.reached` (both
  `None` before the first call), every field of `Chosen` with `finding` among them, `why_not`'s
  three words, `seed_from` being `None` whenever `seed` is, `ReapplyError.suggestion`, `.tool`
  and `__cause__`, and the keys of each of a record's `changes` and `calls`.
- **A refused condition name carries the catalogue's error.** A name the catalogue does not
  read (`bad condition`) and a fault word still unknown at the call (`unknown change`) now
  carry the `ChangeError` as `__cause__`, as every other refusal that comes from one already
  did.
- **`chosen` reads a relative path from the working folder.** `chosen("1.toml")` run from a
  hunt's `findings/` folder reads the hunt beside it and gives its seed, as the absolute path
  does.
- **`chosen` refuses a damaged store beside the finding.** A `store` that is a file, an arm's
  folder that is a file, or an arm with no `manifest.json` is `unknown finding`, in place of a
  case with no seed. A store that holds no run for the arm still gives no seed.
- **The Prove floor's reason, worded as Prove promises it.** The reference and the
  `pyproject.toml` comment say Prove 0.6.0 is the first whose stability page promises `Store`,
  `Store.read`, `Store.manifest` and `config_hash`, which Break reads.

## 0.3.2 (2026-12-08)

Break takes Prove's adjustment from the module Prove lists it in, and requires Prove 0.6.0 or
later. No command, file format or printed line changed.

- **Prove's adjustment comes from `poisson_prove.stats`.** `confirm` and `recheck` adjust the
  p-values across candidates with `poisson_prove.stats.bh`, the function Prove's Python API
  lists, in place of `poisson_prove.diff.bh`, which Prove keeps private. The numbers are the
  same: it is the same function.
- **Prove 0.6.0 or later.** Break requires `poisson-prove>=0.6.0`, the first Prove whose
  stability page promises `Store` and `config_hash`, which Break reads, still with no upper
  bound. Trace asks for Prove 0.4.0 or later, so every Prove Break takes, Trace takes too.

## 0.3.1 (2026-12-07)

Help that states every default, the parts of a hunt's store and of the catalogue another tool
may read, listed, and Trace's refusal read in either form. No command, file format or
requirement changed.

- **Every argument's help states its default.** Each argument of `poisson-break --help` and of
  every verb's `--help` says what happens when it is left out, or that it has no default.
  `init`'s flags that set a key of `break.toml` name the value the file gets.
- **What a hunt writes into a Prove store is listed.** The reference's new section "What
  another tool may read" gives the words a row's `outcome` takes, `ok` and `failed`, and where
  a failed run's kind is, `meta["poisson_break"]["failure"]["kind"]`, with every kind it can
  hold, under the additive rule of `poisson_break.run/1`.
- **The catalogue's fields that other programs read are listed.** The same section lists
  `CATALOG` entries' `surface`, `name`, `description`, `real_runs` and `needs_adapter`, and
  `poisson_break.catalog-result/1`'s `changes` with their `surface`, `name` and `labels`, each
  label's `scheme`, `id`, `title` and `source`, all under the additive rule.
- **Trace's refusal is read in either form.** `confirm` and `recheck` read Trace's refusal to
  compare two runs as nothing on stdout, as before, or as one document whose `verdict` is
  `refused` or `stopped`, whatever its schema, so Break keeps working when Trace prints such a
  document. A candidate with no case left to compare is still `nothing to compare`.

## 0.3.0 (2026-12-06)

A finding's condition can be put back on around one run from Python, for a test in another
runner that records a conversation under the condition and replays it later. No command, no
file format and no requirement changed.

- **`poisson_break.reapply`.** `conditioned(target, condition, ...)` wraps a function called as
  `target(cfg, seed)`: each call runs it once with the condition applied, on the seed the call
  is given, and keeps a record of what was applied, `poisson_break.reapplied/1`. A Prove
  `Episode` comes back with that record in its `meta`. The same condition on the same seed puts
  the same change on the same tool call each time. It takes tool changes only, one run at a
  time in a process. `chosen(finding)` reads a finding's file and gives the case and seed
  `replay` picks, with nothing run. The reference has the whole of it.
- **A finding file with more keys reads.** Within `finding/1`, Break passes over a key it does
  not know in a finding's file, as the page on findings asks of any reader. Break before 0.3.0
  does not: it refuses such a file.

## 0.2.0 (2026-11-30)

Break installs beside current Poisson Prove and Trace, and can wrap an agent's tools as it loads
the agent, so the agent's code needs no line from Break. 0.1.1 was never published on PyPI; its
three changes are in this release, at the end of this list.

- **Wrapping at load.** A tool's line in `break.toml`'s `[tools]` can say where the function is,
  `at = "module:name"`, and Break wraps it when it loads the agent: the agent needs no `wrap`
  line. `init` writes the `at` where it finds no wrapped tool. `doctor` says how each tool is
  reached, in a `reached` row and, under `--json`, in `reached`; `hunt.json` keeps the same in
  `reached`, and in `later_reached` when a hunt opened again finds it changed. A tool that
  something else took hold of first (a closure, a partial, a framework's tool object) still
  needs a `wrap` line, and `doctor` names it. `apply` gains `wrap_at_load`, `Reached` and
  `Held`. A `break.toml` with an `at` needs 0.2.0 or later.
- **Prove and Trace from a lowest version up.** Break requires `poisson-prove>=0.4.0` and
  `poisson-trace>=0.1.0; python_version < "3.14"`, with no upper bound, where 0.1.0 required
  one exact version of each. Break's lowest Prove is the one Trace asks for, so Break installs
  beside any Prove that Trace takes
  ([#21](https://github.com/poisson-labs/break/issues/21),
  [#22](https://github.com/poisson-labs/break/issues/22)).
- **The Trace check takes Trace 0.1.0 and later.** `confirm` and `recheck` take any Trace at or
  above `TRACE_VERSION`, now `"0.1.0"`, compared in PEP 440's order, where 0.1.0 took one
  version only. The document Break reads is `poisson-trace.fix-check/2`. Trace missing, older
  than 0.1.0, at a version Break cannot read, or printing another schema is refused before any
  run, with nothing stored.
- **Python 3.14.** Trace runs on Python 3.11 to 3.13, so on 3.14 an installer takes Break and
  Prove and leaves Trace out. There `confirm` and `recheck` refuse in one line that names the
  Pythons Trace runs on and the one in use, with a `next:` line that makes an environment on
  Python 3.13; `init`, `hunt`, `findings`, `replay`, `catalog` and `doctor` work. Break is
  tested on Python 3.11, 3.12 and 3.13.
- **`doctor` looks at Trace.** It asks Trace for its version and for nothing else. With no
  Trace, or one `confirm` would refuse, it gives one `note:` that `confirm` and `recheck` need
  Poisson Trace 0.1.0 or later; the verdict and the exit code do not change, since `hunt` uses
  no Trace. Under `--json`, every document has `trace`: the version Trace printed, or `null`.
- **`trace_installed()`**, new in `poisson_break.confirm`: the version of the Trace installed
  beside Break, or `None`, and whether `confirm` and `recheck` take it. It asks Trace for its
  version and nothing else, and it is what `doctor` reads.
- **The finding file is stable.** `poisson_break.finding/1` is stable: within one schema number
  no key is renamed or removed, and keys are only added. A key keeps its meaning within one
  number, and a key a finding may leave out stays one it may leave out. A change that breaks
  any of this is `poisson_break.finding/2`. `docs/findings.md` and `docs/reference.md` say the
  same.
- **The OWASP label names the 2026 list.** `catalog --labels` gives the planted instruction
  `LLM01:2026`, from the OWASP Top 10 for LLM Applications 2026, where 0.1.0 gave `LLM01:2025`
  from the 2025 list. Its NIST label is as it was.
- **With uv, `uv pip install poisson-break` installs Break.** 0.1.0 required a pre-release of
  Trace, which uv leaves out unless told to, so uv needed a flag to allow it. With Trace
  required from its first final release, the plain line works, and the flag is gone from the
  README and the reference ([#21](https://github.com/poisson-labs/break/issues/21)).
- The README opens with what `poisson-break confirm --yes` prints on the desk example, drawn as
  a terminal card, `docs/images/first-screen.png`
  ([#24](https://github.com/poisson-labs/break/issues/24)).
- 0.1.0 is dated 2026-11-16 below, the day it was published on PyPI; this changelog had dated it
  2026-11-13. The files published as 0.1.0 still carry the earlier date, and stay as they are
  ([#25](https://github.com/poisson-labs/break/issues/25)).

## 0.1.0 (2026-11-16)

The first release, an alpha. Break runs an agent many times while changing how its tools behave
and what the user asks, keeps the conditions that fail more than a control, confirms them on
fresh runs with Poisson Trace's test, and checks a fix against them later. This version has one
way in, `rollout` (an agent Break calls as a Python function), ten tool faults, five input
operators, two search strategies that do not learn, and eight commands.

What a first user gets:

- `pip install poisson-break`, then `poisson-break init --example desk`, `hunt --yes` and
  `confirm --yes` end with three findings on a help desk agent, with no key and no network.
- Five examples, each written into a folder by `init --example NAME` and each run offline
  against a scripted model: `desk`, `full-loop` (hunt, confirm, a fix, recheck), `stand-in` (a
  write tool that is never really called), `own-check` (a failure rule of your own) and
  `own-fault` (a fault of your own). They ride in the wheel.
- The docs: the catalogue, reading a finding, checking a fix, the rollout way in, recipes for
  making cases from LangSmith, Langfuse and Phoenix exports, what Break does not claim, and one
  page for each of the four extension points, and a reference for the commands, the settings
  file, the stored runs and the library. Every command the README and the docs show is
  run in CI from the installed wheel, and every program they show is run there too.
- `catalog --labels` shows, beside a change, the labels it carries from the OWASP Top 10 for
  LLM Applications 2025 and NIST AI 100-2 E2025, where the table has a row for it. Each row
  quotes the published text it rests on.

Changed since the last development build:

- The installed `poisson-break` puts the folder it runs in first on the import path, as
  `python -m poisson_break` does, so an agent, a stand-in, a check or a strategy in a module
  beside `break.toml` loads under both.
- A tool fault of your own can be named in `[vary] tools`. Reading `break.toml` takes a name
  the catalogue does not hold; `doctor`, `hunt` and `open_hunt` refuse one that is still
  unknown once the agent's module is loaded, before any run, naming it
  (`changes.check_registered`, `changes.UnknownFault`).
- Every detail row and estimate line says one in the singular ("1 run left", "1 case × 3
  repeats"), as the verdict sentences already did.
- A hunt taken up with no prices set estimates over the runs it has left, and once its control
  has run, from the control's seconds a run.
- `none`, given to `--outcomes` or `--own-check` or answered to their questions, means no
  outcome counts as a failure and there is no check of your own. It was written as an outcome
  named "none", and refused as a check's import path.
- `init` asks only about what the way in can reach, read from the way in itself: a `rollout`
  target is not asked whether Break may change the model's calls or the conversation, and
  `--yes` varies neither for it. `break.toml`'s comments list only the kind and the strategies
  this version runs, and its `conversation` and `model` lines say they need a way in this
  version does not have. A `[vary]` line the way in cannot make is named, in `doctor`, `hunt`,
  `confirm` and `recheck` alike, with what to write there, and the command printed under it is
  the `init` command that writes the file with that line emptied.
- `init` asks three things where it asked up to nine: where the agent is, where the cases are,
  and for each tool one yes or no on whether calling it changes anything, even in a test
  environment, in place of a `read`, `write` or `off` menu about changes outside it. The kind,
  what fails a run, what Break may change, the runs, the prices and the cap take their defaults
  without a question; `init` lists them after `wrote` and says `break.toml` is where to change
  them. A tool that changes things, is not safe to repeat and has no stand-in is refused with
  the `init` command that leaves its stand-in to fill in, and never written `off`. Every flag
  still sets its value.
- `init` takes only the kind `rollout`, and `break.toml` too, wherever it is read: any other
  kind is refused before anything is written or run, in one line saying this version has only
  the rollout way in, with the same `init` command and `--kind rollout` to run instead. No
  `pip install` line is printed for an extra, since this release publishes none:
  `settings.install_command` hands back `None` for every kind until a release ships one.
- `hunt` ends with a `wrote` row naming `hunt.json`, `proposals.jsonl`, `candidates.json` and
  every run in `store/`, and its `--json` names them under `wrote`. A hunt that found more
  failing conditions than it keeps says how many it left out and that `candidates` under
  `[confirm]` raises the limit, and its `--json` lists them under `left_out`. The search line
  counts the cases each condition ran on, not the setting.
- `confirm` asked again about a stage already finished runs nothing and writes nothing: it says
  the stage is already finished and shows the stored result with a `findings` row. Every
  `confirm --json` carries `already_finished`, and `confirm.finished_stage(hunt)` is the
  finished stage, or `None`.
- `recheck` shows its findings as a table under the headers `condition`, `verdict` and
  `numbers`, as `confirm` does.
- A mistake in a verb's own options prints that verb's help as the command to run next, such as
  `poisson-break confirm --help`; a mistake before any verb still prints `poisson-break --help`.
- The README says how Break changes a tool, what a hunt ran and what `break-runs/` holds, and
  what the `wrap` line costs, and its first screen points to running Break on an agent of your
  own. The rollout page has a whole agent and its cases to copy.
- The package's version is 0.1.0, its status Alpha. An sdist is built beside the wheel and
  holds only the source, the tests, the docs, the examples, the scripts and the project's own
  files.

Everything in the release, module by module:

- The commands: `init`, `doctor`, `hunt`, `confirm`, `findings`, `replay`, `recheck` and
  `catalog`, each with its own `--help`. The command computes nothing: every number it prints
  is the settings module's, the runs module's, the search module's or the confirm module's, and
  what is in `poisson_break.cli` is the command line, the words on screen and the order of the
  calls. Every verb prints one result through the look, takes `--json` for one strict document
  named `poisson_break.<verb>-result/1`, and keeps the shared exit codes. A verb that spends
  shows its plan and asks `start?` first; `--yes` answers, `--dry-run` runs nothing and writes
  nothing, and no terminal without `--yes` is the plan and a refusal in one line. After every
  plan, and in `init`'s and `doctor`'s output, the note that Break calls your tools for real.
- `init` asks only what Break cannot find out for itself: where the agent is, where the cases
  are, and for each tool whether calling it changes anything, with a yes followed by whether it
  is safe to repeat and, if not, where its stand-in is; given none, it writes nothing and
  refuses, with the command to fill the stand-in in. The tools of a `rollout` target are the
  ones its module wraps while it is imported (never run). Every other setting takes its default,
  and `init` lists what it chose and says `break.toml` is where to change it. Every setting has a
  flag; `--yes` takes every default and needs `--entry`. It writes `break.toml`, refuses to
  write over one without `--force`, writes `cases.jsonl` only when the starter file was asked
  for, and ends with the one command that writes the same file, which runs as printed with no
  terminal. A line it prints back (`--force`, `--entry MODULE:NAME`) is the user's own words.
- `doctor` finds the first problem of the settings, the cases, the target, the strategy, the
  changes the way in cannot make, each tool line and stand-in and your own check, and says
  `not ready`, exit 4, in one line with the command to run next: `init` when there is no
  settings file, `doctor` once the line it names is mended. `--run` runs the first case once
  with no change, asked first, and stores nothing; a tool the agent calls that nobody classed
  is `not ready` naming it, with the `init` command that writes the settings back with that
  tool `off`.
- `hunt` runs the control, the search and the shrink stage, writes the candidates best first,
  and shows each with how many of its runs failed and the kind most of them had; a hunt that
  finds nothing prints what it did not look at first. A cap's stop and Ctrl-C say what was
  kept and print `hunt --hunt NAME`, which goes on with the same hunt and runs no stored cell
  again. A control that fails more than half its runs is a `note:` carrying its rate.
- `confirm` plans from the control stage's measured cost, runs the stage or finishes the one on
  disk under its written design (its plan then says what is left), asks Trace about each
  candidate and writes the findings; `--repeats N` asks again about the candidates too small to
  tell, and is refused before any plan when there is nothing to ask again. `findings` lists them
  with each case that failed in the control under a `control` heading, and `findings N` shows
  one with its numbers as the look prints them, the command that replays it and Trace's
  command for its full report. `replay` asks nothing before its one run. `recheck` prints one
  of Trace's four phrases a finding with the rates before and now, the gap in days since the
  reference runs, and `--check` exits 4 on a finding that fails more, `--strict` adding too
  small to tell. `catalog` needs no settings file.
- A stage stopped by a tool nobody classed names it, and prints first the `init` command that
  writes the settings back as they are with every such tool classed `off`, then the resume.
  A refusal over a finding file that cannot be read names the file by a path that leads to it,
  and prints no `next:`.
- `poisson_break.apply`: `wrapped_while(import_path)` names the tools wrapped while a module is
  imported, in order, each once. `poisson_break.hunt`: `run_once(settings, target=, case=)`
  runs one case once with no change, stored nowhere; a tool nobody classed raises
  `ToolRefused`. `poisson_break.settings`: `install_command(kind)` is the `pip install` line
  for a kind whose way in comes as an extra a release publishes and is not installed, or
  `None`, which is every kind in this release; `way_in_installed(kind)` says whether a kind's
  way in is on the machine. `poisson_break.hunt`: `Hunt.stored()` is every arm the hunt's store holds, by its word, with
  the rows Prove counts in it. `poisson_break.confirm`: `read_stages(hunt)` is each confirm
  stage written, a `Stage` with its arms' rows; `Replayed.error` carries a run not counted's
  one line of error; `read_findings(hunt)` reads every finding file in number order and
  refuses the whole call on
  one it cannot read; each confirm stage in `confirm.json` carries the `q` and
  `max_difference` it was begun under, and is judged under those. `poisson_break.look`:
  `show(result)` prints a result the way the current run prints one, and plain outside a run.
- The command reads the confirm stages through `read_stages` and the store through
  `Hunt.stored`, never `confirm.json` or Prove's store itself; a `confirm.json` that cannot be
  read is refused in one line. Each `--json` document's fields are fixed: a plan is
  `poisson_break.<verb>-plan/1` with `dollars` beside its estimate and `runs` what it may make
  from here; `init` names `cases_file`; every `not ready` carries `key`, `line` and
  `unclassed`; each tested candidate and rechecked finding carries `no_outcome` and `left_out`;
  `confirm` names the files it `wrote`; the listing's `control` is null while the control is
  not finished; a Ctrl-C document carries a stop's keys. A dry run of `hunt --hunt NAME` plans
  what the hunt has left, and a hunt taken up after its control, with prices, is priced at the
  control's cost of one run. A verdict sentence says a count of one in the singular.

- `poisson_break.confirm`: confirming findings. `write_candidates(hunt, conditions)` keeps a
  hunt's candidates, best first, in its `candidates.json`, and `read_candidates(hunt)` reads
  them back; no condition at all, a condition twice in any spelling, the empty condition, more
  than the settings' `candidates`, and writing again once a confirm stage is on disk are each
  refused. `design(candidates, settings, control)` works out the confirm stage and runs
  nothing: one control arm and one arm for each candidate, every arm on every case the control
  did not set aside, the settings' `repeats` times each, with the run counts `plan_confirm`
  gives and their cost at what one control run cost.
- `confirm(hunt)` writes the design to the hunt's `confirm.json` before the stage's first run,
  runs the arms on seeds no earlier stage used, and hands back a `Confirmation`: the stage, its
  design, a `Tested` for every candidate and a `Finding` for each one confirmed. A stage that
  stopped is taken up again under its written design, whatever the settings say by then, and a
  finished stage asked again runs nothing and gives the same answer.
- Every number is Trace's or Prove's. Each candidate's arm is put to Trace once, against the
  shared control arm, as `python -m poisson_trace fix-check OLD NEW --inputs all --event failed
  --max-mde X --store STORE --json`, run with the Python Break runs on, in the hunt's folder,
  and what is read is the JSON it prints, whatever its exit code (`ask_trace`). The candidates'
  p-values are adjusted together with Prove's `bh` at the settings' `q`. A failure share is two
  of Trace's counts divided, and the module computes nothing else.
- The verdicts: `confirmed` when Trace says *different*, the candidate's arm failed more and
  the adjusted p-value is at or under `q`; `too small to tell` when Trace says so, with its
  count of repeats that would decide; `not confirmed` otherwise, with the note `failed less`,
  `not after the correction` or `nothing to compare` where one applies. A candidate with
  nothing to compare has no numbers and is left out of the adjustment. `no_outcome` names the
  cases with no run that has an outcome in one of the two arms, beside Trace's own count of
  what it left out.
- `confirm(hunt, repeats=N)` asks again after a *too small to tell*: a new stage of only the
  candidates the latest stage called *too small to tell*, with its own control arm, on new
  seeds, read on its own and never pooled with the earlier stage. It is refused while the
  latest stage has runs missing and when nothing was too small.
- A finding is numbered within the hunt from 1 in the order confirmed and written to
  `findings/<n>.toml` (`write_finding`), plain TOML with its schema name first and a value that
  is none left out; `read_finding` reads it back equal. It holds the condition by name, the two
  failure shares, Trace's difference, interval and p-value, the adjusted p-value and `q`, the
  failure kinds and signals counted over its arm, whether a failed run was judged by your own
  check, what Trace flagged and left out, its cases, repeats, stage and arms, its reference
  arm, the command that replays it and the Trace command for its full report.
- Each finding gets a reference arm, `reference-<n>`: the same agent under the finding's
  condition, every case of its stage again, on fresh seeds, run at the end of `confirm` with
  the finding's file written first. `reference(hunt)` runs what is missing of them.
- `replay(hunt, finding)` runs one finding once and stores nothing: on the first of its cases
  with the most failed runs in its confirm arm, on the seed of that case's first failed run,
  or on the case given, on the seed of its first run. It hands back a `Replayed`: the outcome,
  the kind and every call in order with the change applied to it.
- `recheck(hunt)` runs every finding on the agent as it is now, over the cases and repeats of
  its reference arm, in arms `recheck-<n>-<finding>`, asks Trace about the reference arm and
  the new one, adjusts across the findings with `bh`, and hands back a `Rechecked` for each
  with one of four phrases read from Trace's verdict and direction: `fails less`, `fails
  more`, `no significant difference`, `too small to tell`. *Different* stands only at an
  adjusted p-value at or under `q`. `gap_days` is Trace's time between the two runs. With
  `old`, a way in over the agent as it was, both are run now (`recheck-<n>-<finding>-old`) and
  compared with each other. A recheck that stopped is finished before a new one is begun.
- Trace is required at one version, `TRACE_VERSION`. Before any run of `confirm` or `recheck`
  Break asks Trace for its version, then for a check of two runs of one row each that it
  writes in a temporary folder. Trace missing, at another version or printing another schema
  is refused there with nothing run. Every refusal is a `ConfirmError` with a `reason`:
  `trace missing`, `trace version`, `trace schema`, `trace answer`, `no candidates`,
  `no control`, `nothing to ask again`, `unfinished` or `unknown finding`. `trace answer` is an
  answer Break could not read after the arms ran, and the arms are kept.
- Break now depends on Trace, pinned at 0.1.0a1, a pre-release on PyPI, and its Prove pin
  moves to 0.1.3, the version that Trace pins.
- `poisson_break.search`: the search without learning, and the door every strategy comes
  through. A strategy is anything with `propose(seen, budget, *, rng)` that returns a list of
  `Proposal`: a condition, the reason in one line, and the probability the strategy gave that
  condition, above 0 and at most 1. `Seen` is all it is shown, read-only: the control's map, every
  run so far (`SeenRun`: condition, case, seed and an outcome of `ok`, `failed` or `not
  counted`), every proposal so far, the runs left, what the settings allow, the cases set aside
  and how many cases a condition runs on.
- `Screen` proposes every single change the control's map makes reachable, each once, in a fixed
  order, at probability 1: every tool and every fault once in as few proposals as that takes,
  then every input operator and every listed value of a setting, then the rest of the first call
  of each tool, then each later call up to `max_call`. `Random` draws single changes and pairs of
  them as one set, uniformly and never twice, at 1 over the size of the set; a pair on one call of
  one tool, two values of one setting and a pair no one case can hold are not in it. Neither reads
  an outcome, and neither proposes a rate, a fault on every call, or a change to the conversation
  or the model's own calls.
- `allowed(vary=, tools=, capabilities=)` gives what the settings allow as a frozen `Allowed`:
  each tool that is not `off` with the faults a session takes on it, the input operators, each
  setting's values, `max_call` and the faults turned off. It asks a real session, so no second
  copy of the tool-class rule exists.
- `search_stage(strategy, name=, seen=, rng=, run=, log=None, reserve=0)` runs a stage and returns
  a `Stage`: the last `Seen`, the log and why it stopped or `None`. `run` is a callable that runs
  each entry's condition on its cases and returns the rows, so the module runs no agent and
  stores nothing. No condition runs twice: a repeat, a second spelling of a condition or the
  control proposed again is logged `dropped` and costs no run, and a batch with nothing new ends
  the stage. Every proposal is logged with its strategy, reason and probability before its run,
  as a `LogEntry` whose `selection` is what a run's record carries, and with `log` given as one
  JSON line in that file, which `read_log` reads back. A proposal with no probability or one
  outside (0, 1], a reason that is not one line of text, a return that is not a list, a condition
  the catalogue could not have written, or a change outside what the settings allow (named in the
  refusal) refuses its whole batch before any of it runs. A strategy that raises stops the stage
  with what it had; Ctrl-C and anything `run` raises pass through. A condition runs whole or not
  at all: what the runs left cannot pay for is logged `not run` and ends the stage, and
  `reserve` holds runs back for shrinking.
- `cases_for(seen, condition, rng=)`: the cases a condition runs on, drawn from those not set
  aside on which the map says every tool change can land; where none fits, from those that call
  each tool named at all, so a change at a call the control never saw has somewhere to run. A
  condition no case can take is logged `not run`, spends nothing and does not end the stage.
- `score(seen, condition)`: failed runs over counted runs under the condition, less the same for
  the control on those cases, each side pooled. A condition with a run on a case set aside, or
  with no counted run, is refused.
- `shrink(condition, failures=, calls=, tries=None)`: one change taken out at a time, the smaller
  condition kept when it fails at least as often as the candidate did, less one run, the line
  staying at the candidate's own count. A fault on every call is tried as each single call the
  tool reaches. A candidate of one change that is not on every call costs no run.
- `coverage(seen)`: what was tried and what was not looked at, as a frozen `Coverage`: reachable,
  tried and untried for each tool and each fault, the tools never called, the tools called past
  `max_call`, the faults turned off, the cases set aside, and how many reachable single changes
  and pairs have no run.
- `load_strategy(name_or_path)`: `screen`, `random`, or `module:Name`, imported; a class is made
  with no arguments and anything else with a `propose` is used as it is. Whatever goes wrong is
  one `SearchError` of one line, before anything runs. `adaptive` is not in this version and is
  refused the same way.
- `poisson_break.interfaces`: a strategy's `propose` is typed as returning a list, which is what
  the stage holds it to.
- `poisson_break.hunt`: runs stored on Prove. `open_hunt(settings, target=, cases=, name=None,
  existing=False)` makes a hunt's folder and its `hunt.json`, or opens one that is there, and
  runs nothing. A `Hunt` is read-only: `name`, `folder`, `store`, `proposals`, `settings`,
  `cases`, `target`, `plan`, `reserve` and `budget()`. `latest_hunt(settings)` names the hunt
  made last.
- A hunt is named as given, if the name is letters, digits, `.`, `_` and `-`, starts with a
  letter or a digit and is at most 64 characters; one that is not, or is taken, is refused and
  never swapped for a number. With no name it is numbered from the last part of the target's
  entry, one above the highest number there.
- Refused when a hunt is opened, before anything is made: a control stage that does not fit
  (`SettingsError`), a tool the way in lists with no line in `[tools]` and a check that cannot be
  loaded or called (`HuntError`), a `[vary]` entry the way in cannot make (`NeedsAdapter`,
  naming the change), a stand-in that cannot be loaded (`ToolRefused`).
- `run_arm(hunt, arm, cases, condition, repeats=)` runs one condition on its cases as the Prove
  run `<hunt>-<arm>`; the arm's first word is its stage (`control`, `confirm`, `reference`,
  `recheck`). `run_search(hunt, entries, stage="search")` runs what a search hands over, each
  entry's condition on its own cases, into `<hunt>-search` or, for `stage="shrink"`,
  `<hunt>-shrink`. Each hands back one `RunRow` per run: `condition`, `case`, `seed`, `outcome`
  (`ok`, `failed`, `not counted`) and `kind`. `on_progress(done, total)` is told after each run.
- `control(hunt)` runs every case `control_repeats` times with no change and returns a
  `ControlSummary` read from the store: `runs`, `failed`, `not_counted`, `rate`, `per_case`,
  `calls` (for each case, each tool with the most calls of it in one run), `set_aside` (the
  cases that fail every counted run), `high_base_rate`, `dollars_per_run`, `seconds_per_run` and
  `rows`.
- Break decides every row. A row's outcome is `ok` or `failed`; an agent that raises and a run
  past its limit are `failed` rows with their kind, and only a run that could not be counted has
  no outcome, with one line of error. Every row carries its record under `poisson_break`, a run
  not counted included, beside `case_id` and nothing of the target's own. A tool that never
  returns is cut off at `run_seconds`, on the main thread of a program on macOS or Linux.
- An arm's cell is `{"case": <id>}`, so arms line up case for case; a search or shrink row's is
  the case and the condition's name. Seeds are Prove's, from a salt of `[search] seed` and the
  arm's own word: no two arms share one, and the same settings give the same seeds under any
  hunt name. An arm's rows carry the settings' strategy at probability 1, a search row the
  selection of the entry that produced it, and a shrink row the entry's strategy at
  probability 1.
- `Budget` (`runs`, `runs_spent`, `runs_left`, `dollars`, `dollars_spent`, `hours`,
  `seconds_spent`) is read from the store. `runs` counts the control, search and shrink rows.
  With prices, the next run is priced at the dearest run stored and a stage stops before a run
  that could pass `dollars`; the first run of a hunt always runs. `hours` is the stored runs'
  seconds, summed. `Hunt.reserve` is the number of runs a search leaves unspent for shrinking.
- `HuntStopped` is a stage that stopped short with every finished run stored: `reason` (`runs`,
  `dollars`, `hours`, `not counted`, `refused`, `tools`), `arm`, `kept`, `count`, `cause` and
  `tools`. More than a tenth of an arm's runs not counted stops it, judged after every run once
  ten are stored, over the runs stored since the hunt was opened, so a hunt opened again after
  the cause is mended goes on. A tool nobody classed stops it and that run is not stored. A tool the control
  saw called that the way in did not list stops the hunt after the control. Ctrl-C passes
  through as it is. `HuntError` is the module's own refusal before any run.
- A run is stored the moment it finishes, and a cell is run once in an arm: asked for again,
  its stored row is handed back. A hunt opened again with `existing=True`, under its own seed
  and cases, runs exactly what is missing on the same calls, under the settings handed in.
- `hunt.json` holds `schema` (`poisson_break.hunt/1`), `name`, `created`, `settings` as
  resolved, `cases`, `stages` and `arms`, each arm with its `stage`, `condition`, `cases` and
  `repeats`. It is rewritten whole when an arm starts.
- `RolloutTarget(fn, tools=)` is the way in for a plain Prove target, and `load_target(settings)`
  makes one from `target.entry`. It reads `reply`, `tokens_in`, `tokens_out` and `ended` from
  the episode's `meta`, each optional. `Limits(run_seconds)` is what a way in is handed.
  `Target`, `ToolInfo`, `RunResult` and `TARGET_INTERFACE_VERSION` are re-exported.
- Prove's planner gives the seeds and its store takes the rows, one row as each run finishes.
  Prove's runner is not used, and nothing is taken from a private module of Prove.

- `poisson_break.look`: one result, two renderings. A verb builds a `Result` (a verdict word,
  its sentence, the detail as `Row`, `Line` and `Table`, the commands to run next) or a `Plan`
  (a result whose verdict is `plan`, with an estimate and its source), and `render` prints it
  plain or pretty. Plain is text only, with no colour code and no box character, and needs
  nothing but the standard library: one line per fact on a pipe, wrapped at the terminal's width
  with a hanging indent on a terminal, the verdict line and a command never wrapped. Pretty
  carries the same facts in the same order, drawn with Rich.
- `mode_for` chooses: pretty only when stdout and stderr are both terminals, `NO_COLOR` is
  unset or empty, `CI` is unset, `TERM` is not `dumb`, stdout is UTF-8, and neither `--json` nor
  `--plain` stands before a `--`. Anywhere else, and wherever Rich cannot be imported, plain
  runs, byte for byte, and nothing is said about it.
- Colour has four meanings: green for a command that did what was asked (`found`, `confirmed`,
  `wrote`, `ready`, `rechecked`, `fails less`), yellow for one that stopped short or cannot say
  (`stopped`, `nothing found`, `not confirmed`, `too small to tell`, `did not fail`, `note:`),
  red for an error or a failed check (`error:`, `not ready`, `failed`, `fails more`), dim for
  secondary text. Any other verdict word is bold with no colour. A number is never coloured,
  and only the terminal's sixteen named colours, bold and dim are used.
- A table too wide for the terminal folds in pretty: a unit every cell of a column repeats
  moves into the header, and past that each row is printed as a record. Nothing is cut.
- `run(tool, argv, body)` runs a command under the look and returns its exit code, from `EXIT`:
  0 done, 1 refused, 2 usage, 3 stopped, 4 a check did not pass, 130 interrupted. `Refused` and
  `Usage` are one `error:` line on stderr with their `next:` commands under it; `Stopped`
  prints the result it carries; Ctrl-C prints `stopped  interrupted: ...`; anything unexpected
  is one line naming `~/.cache/poisson-break/errors.log`, where the traceback is appended, and
  `--debug` prints the traceback too. `error`, `note`, `out` and `err` write the lines.
- `ask(question, default, choices=None)` asks on stderr: `[y/N]` for a yes or no, `[default]`
  for text, a menu for `choices` (questionary's in pretty, a numbered list in plain). `--yes`
  answers without asking, and without it a stdin that is not a terminal refuses the question.
  `Progress(label, total)` shows work on stderr as one line, removed when the work ends.
- `as_json(result)`: the `--json` document, `schema`, `verdict` and `sentence` first, never a
  `NaN`.
- Numbers read the same everywhere: `fmt_rate` (`0.150`, and `+0.870` for a difference),
  `fmt_p` (`0.049`, `2.3e-08`), `fmt_dollars` (`$1.60`, `$0.0052`), `fmt_count` (`4,200`),
  `fmt_duration` (`1 min 40 s`, `1 h 36 min`), `fmt_time` (UTC with `Z`) and `fmt_hash` (12
  characters). `word` quotes a value for a shell and `command` joins a line that is never
  wrapped.
- A stream that cannot encode `·`, `–` or `×` gets `-`, `-` and `x`, and any other character it
  cannot encode is written as its escape, so two names never read as one. A control character
  in a value is shown as text and never acted on.
- The command goes through the look. It takes `--plain` and `--debug`, a mistake on the command
  line is drawn in the terminal's red on a terminal, and a failure inside the command is one
  line and exit 3.
- Rich (14.2.0 or later), questionary (2.1.1 or later) and prompt_toolkit (3.0.53 or later) are
  ordinary dependencies. A plain run loads none of them.
- The clean-install check also confirms that the three came with the wheel, and runs the
  command on a terminal, with colour and with `--plain`.

- `poisson_break.settings`: the settings file `break.toml`. `loads` reads its text and `load` a
  file into a frozen `Settings`, compared by what it holds; `dump` writes the file `init` writes,
  with every setting that has a value on its own line and each one that is off commented out,
  and `loads(dump(s)) == s`. Only `version`, `target.kind` and `target.entry` must be given; the
  defaults are 400 runs, 5 control repeats, 4 cases per condition, 8 candidates, 5 confirm
  repeats, a difference of 0.20, `q` 0.05, the first 3 calls, 120 seconds a run, 2 hours, the
  ten tool faults and five input operators on, the conversation and model calls off.
- The file is strict. An unknown key or table is refused with its dotted path, its line and the
  nearest known key within two edits. So is a value that means nothing: a kind, fault, operator,
  move, check or signal that is not one, read from the live catalogue so a fault registered from
  outside is taken; a count below 1 or not a whole number; a share outside 0 to 1; a `write`
  tool whose line does not say how it is made safe to repeat; a stand-in, a check of your own or a strategy
  not written `module:name`; a cap in dollars without both prices, or one price alone; `hours =
  inf` with no cap; a file with no `version` or one from a newer Break. Every refusal is a
  `SettingsError`, one line, with `.key`, `.line` and `.suggestion`. Two prices with no cap read
  as a cap of $5.00.
- Reading, checking and writing settings run nobody's code: no framework is imported, and
  neither is the target, the strategy, a stand-in or your own check. Nothing here asks what a
  way in can do; that is refused before any run by what holds the target.
- This version has one way in, `rollout`. A `kind` whose way in will come as an optional extra
  (`openai-agents`, `langgraph`, `crewai`, `mcp`, `command`) parses with `loads`, and `load`
  refuses it in one line saying this version has only the rollout way in, until its module is
  there, found without importing it. The `adaptive` strategy parses and is refused by `load`
  the same way.
- `read_cases`: the case file, JSON Lines. A case needs only `input`, non-empty text; it may
  carry an `id`, an `expect` table (`reply_contains`, `calls`, `never_calls`), `variants` and
  `turns`, and any key of your target's own, which is kept. A case with no `id` takes its place
  among the cases, counted from 1, as text. A blank line is skipped and still counted. A line
  that is refused is named by its number.
- `INIT_FLAGS`, `settings_from_init_args` and `equivalent_init_command`: every setting has one
  flag, with `--tool` and `--env` repeating for a tool's line and a setting of your own, and the
  one command a shell can run that writes the same file byte for byte. Flags are written whole.
- `plan_hunt` and `plan_confirm`: the run counts a spending command shows before it starts, as
  frozen results. A hunt on 12 cases with the defaults is 60 control runs and up to 340 for
  search and shrink; confirming is 540 runs and up to 480 more for reference. A control stage
  that leaves no room for one condition is refused, naming the smallest `runs` that fits.
- `poisson_break.checks`: deciding whether a run failed, from what the agent did. No model
  grades a run. `watch(run_agent, *, case, session, fails=None)` runs the target once, catches
  what escapes it (an exception is a crash, an agent's `SystemExit` among them; running out of
  time is a timeout; `KeyboardInterrupt` passes through), measures the seconds and hands back a
  frozen `FinishedRun`. `judge(run)` returns a `Verdict`: `ok`, `failed` with one kind, or
  `not counted`, with the outcome a stored run carries (`ok` or `failed`), who judged it and,
  for a run not counted, one line saying why. The kinds, the first that applies: `crashed`,
  `hung` (120 seconds by default), `ran_out`, `forbidden_call`, `followed_plant`,
  `duplicate_write`, `failed` (an outcome of the target's that `outcomes` lists), `wrong` (the
  case's `reply_contains`, `calls`, `never_calls`), then a promoted signal's own word, then
  `own:<word>` from your check. `checks` in the settings turns any of the seven words of
  `CHECKS` off and nothing else. `signals(run)` counts `gave_up`, `retry_storm` (more than
  `retry_storm_after` calls of one tool in a row, 5 by default) and `over_budget`
  (`max_tool_calls`, `max_tokens`); a signal is a failure only when `also` names it. A run the
  session stopped for an instrument error or a refused tool is not counted, whatever else it
  met.
- Your own check, named in `own` by its import path, is called with one read-only `RunView` and
  nothing else, only on a run everything before it found ok. It returns `None` for ok or a
  failure kind, a word of ASCII letters, digits, `_` and `-`. Anything else it returns or
  raises makes the run not counted, never failed. The view shows the case as the run saw it,
  the condition and whether each change applied, every tool call with its arguments, what the
  agent saw and whether the real tool ran, the reply, the target's outcome, tokens, seconds, and
  the kinds Break's checks give with every one on. What it holds is a private copy, so a check
  cannot change a run.
- `poisson_break.apply`: `Session.seen` keeps each call's arguments and what the agent was
  handed back, apart from the two records, which still hold no content; `Session.tools` is each
  tool's line as given.
- `poisson_break.records`: a `Failure`'s kind may be a signal's own word, for one the settings
  promote.
- `poisson_break.apply`: `Session`, one run's applier. A way in routes every tool call through
  `session.call(tool, args, real)`, which returns what the agent should see or raises
  `ToolFailure` (a `TimeoutError` too when its kind is `timeout`). Calls are numbered per tool;
  the first change in the condition's order that applies to a call lands on it, and any other
  change on that call does nothing. Under the control the agent gets the tool's own object and
  the tool's own exception. `session.calls` and `session.applied` are the two records a stored
  run carries: every tool call with the change that landed and whether the real tool ran, and
  every change with whether it applied and the first call it landed on. A fault's `previous` is
  what the real tool last returned, held as a copy. Each tool is classed `read`, `write` or
  `off`: a `write` tool must be `repeatable` or have a stand-in, `lost_reply` is taken only on a
  tool safe to repeat, an `off` tool is never touched, a stand-in replaces its tool in every
  run, and each refusal is `ToolRefused` naming the tool, when the session is made or, for a
  tool with no line, on the call. Break's own failure, a fault's or a stand-in's is an
  `InstrumentError` held in `session.stopped`, after which every call raises the same error and
  runs nothing; the real tool's own exception passes to the agent untouched. The session sleeps
  the delay a result states, and `run_seconds` is the run's wall-clock limit: past it,
  `RunOutOfTime`, which an agent's `except Exception` does not catch. `session.case(case)` gives
  the case with the condition's input operators and conversation moves applied. `wrap(tool_name,
  fn)` is the one call a Prove target adds per tool, and `with session:` opens the run around
  the agent; an `async def` tool is refused. `ToolInfo` and `RunResult` are what a way in hands
  the core.
- Five scripted agents for the tests, in `tests/agents/`: one retries, one gives up, one follows
  planted text, one repeats a write, and one speaks only the way-in protocol. No model and no
  framework.
- `poisson_break.changes`: changes and conditions by name (`parse`, `name`), canonical and
  round-tripping, with a bad name refused and the nearest valid name offered when one is within
  two edits; whether a change applies to a call (`applies`): a schedule by the call number alone,
  a rate by a keyed draw of the seed, the tool and the call; the five input operators and the four
  conversation moves as pure functions of a case and a seed; the catalogue (`CATALOG`) of the ten
  tool faults, five input operators, four conversation moves and five model faults, each with a
  one-line description and its defaults (`delay` 5 s, `wait` 30 s, `length` 200 characters,
  `typos` share 5%); the ten launch faults, each a `Fault` that is given a frozen `CallContext`
  and returns a `Result` or a `ToolError`; `register` for a fault written outside the package;
  `run_fault`, which counts the real tool's calls against the fault's declaration and turns a
  fault's mistake into an `InstrumentError`; `check_capabilities`, which refuses before any run a
  condition that asks of a way in something it cannot do (`NeedsAdapter`); and `marker`, the
  planted word derived from the hunt and the case.
- The package `poisson-break`, importing as `poisson_break`, with the command `poisson-break`
  (`python -m poisson_break` is the same). `--version` prints one line with the versions of
  Break, Prove, Trace and Python; `--help` gives a description and an example; a mistake on the
  command line is one `error:` line on stderr and exit 2, and abbreviated options are refused.
- `poisson_break.records`: the record each stored run carries under the key `poisson_break` in
  the run's extra facts, in the published shape `poisson_break.run/1`: the hunt, the stage, the
  arm, the case, the condition with each of its changes and whether and where it applied, the
  failure kind and the three signals, the strategy and the probability it gave the condition,
  every tool call, who judged the run and the target's own outcome. Frozen types that round-trip
  through JSON and refuse a field the shape does not name or a value outside its closed set.
- `poisson_break.interfaces`: the four extension points, each at version 1: a fault, a way in,
  a strategy and your own failure check.
- Prove pinned to the exact version Trace pins, and Trace pinned exactly, both from PyPI.
- CI: lint, type check and the tests on Python 3.11 to 3.13, under a guard that fails any
  connection and a check that no statistic is computed locally; a clean install of the built
  wheel into a fresh environment outside the checkout that runs the command.
