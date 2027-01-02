# Checking a fix

A finding names a condition under which your agent fails. After you change the agent, `recheck`
runs every finding's condition again on the agent as it is now, and says for each whether it
fails less than it did. Then one line in CI turns the build red when somebody takes the fix out:
`poisson-break recheck --yes --fixed` ([In CI](#in-ci)). This page goes round the whole loop on an
example that runs with no key and no network: hunt, confirm, put a fix in, recheck, keep it in.

## Find something to fix

```sh
mkdir desk-recheck
cd desk-recheck
poisson-break init --example full-loop
poisson-break hunt --yes
poisson-break confirm --yes
```

The example is an order desk in `agent.py` that looks an order up once and gives up when the
look-up fails. The confirm stage ends with three findings, one for each way the look-up was
made to fail: an error, a timeout and a rate limit. `poisson-break findings` lists them, and
[Reading a finding](findings.md) says what each number means.

## Put the fix in

The folder also holds `agent_fixed.py`: the same desk, except that a failed look-up is tried
again, twice at most. Keep the old agent under another name, and copy the fixed one over it.

```sh
cp agent.py agent_before.py
cp agent_fixed.py agent.py
```

With your own agent this step is your own change, however you make it. `recheck` runs whatever
`[target] entry` in `break.toml` names, as it is now.

## Recheck

```sh
poisson-break recheck --yes --check
```

```text
plan  recheck 3 findings on the agent as it is now
  findings  1 tool:lookup_order#1=error, 2 tool:lookup_order#1=timeout, 3 tool:lookup_order#1=rate_limited
  runs      54: each finding over the cases and repeats of its reference run
  cap       2 hours
  estimate  54 runs, about 0 s; no prices, so no dollars, from the control stage's 0 s a run
note: Break calls your tools for real: run it against a test environment, never against anything that matters
rechecked  3 of 3 findings now fail less
     condition                         verdict     rate
  1  tool:lookup_order#1=error         fails less  1.000 before · 0.000 now
  2  tool:lookup_order#1=timeout       fails less  1.000 before · 0.000 now
  3  tool:lookup_order#1=rate_limited  fails less  1.000 before · 0.000 now
     when    landed
  1  before  in 18 of 18 runs
     now     in 18 of 18 runs
  2  before  in 18 of 18 runs
     now     in 18 of 18 runs
  3  before  in 18 of 18 runs
     now     in 18 of 18 runs
  gap  0.0 days since the reference runs
next: poisson-trace fix-check order-desk-1-reference-1 order-desk-1-recheck-1-1 --inputs all --event failed --max-mde 0.2 --store break-runs/order-desk-1/store
```

The first line counts the findings that fail less. Where some fail more it counts those first: `2 of 3
findings now fail more, 1 fails less`.

It also says when the agent itself now ends runs as `failed` and Break does not count them. An agent that
used to crash, and now catches the error and ends the run as `failed`, fails less only because `[fails]
outcomes` does not list that word. In the example such a change gives `3 of 3 findings now fail less, with
54 of 54 new runs that ended "failed" not counted as failures`, and an `outcomes` row under the table has
the line to set in `break.toml`. Set it and `recheck` again: those runs then count as failures. Where
reference runs ended as `failed` too, the row says so and asks for a new hunt with the agent as it was
before the fix, since a reference run keeps the count it was made with. `--check` fails where a
finding fails more than it did, by the settings as they are. So it passes such an agent while the word is
not listed, and with the word listed it still passes where the reference runs failed as often.

The `next:` line is the `poisson-trace fix-check` command for one finding's whole report: one that
fails more, else one that fails less, else, where none changed, one that still fails or is too small to
tell. Both runs have the finding's number in their names, `reference-2` and `recheck-1-2` for finding 2,
so for another finding put its number there.
Run it from the same folder: the path after `--store` starts there. When the hunts are kept outside that
folder the line gives the store's full path. `--json` always does, and has the command of every finding
under `next`.

The plan comes first, as it does before anything that spends runs. Each finding is run over the
cases and repeats of its reference run, here 6 cases × 3 repeats, 18 runs a finding. Each row
of the table is one finding: its condition, a phrase under `verdict`, and under `rate` the
share of runs that failed before and now.

The second table says in how many runs of each the fault reached the agent. Here it did in all of them, so
the fixed desk met the fault and got through. `in 0 of 18 runs` beside `now` means that no new run met the
fault, so nothing was tested there, and a note above the result says so. If your fix was to stop making the
call, that is what you should see. If it was not, look for the reason: the agent may not make that call any
more, a fault that comes at a rate may have been drawn in none of the runs, or Break may no longer reach the
tool.

| Phrase | What it means |
|---|---|
| `fails less` | Trace found the two shares different, and the new one lower |
| `fails more` | Trace found them different, and the new one higher |
| `no significant difference` | Trace had the runs to see the difference you asked about and did not see one |
| `too small to tell` | there were too few runs to decide; the row says how many repeats would, where Trace gives a count, and where it is the same for every such finding a line under the table says it once |

`still fails` comes before the phrase when the finding failed before, fails now no less often, and
Trace does not say `fails more`: `still fails, too small to tell` of an agent that nobody has fixed.
A row without it, `too small to tell` with a lower share now, may be a fix that helps a little, and
one with 0.000 before and a share above that now is a failure that was not there before.
`--json` gives the phrase alone.

`recheck` runs a finding as often as `confirm` did. To give findings more repeats, set `repeats`
under `[confirm]` in `break.toml` to the count Break gives, then `hunt` and `confirm` again with
the agent as it was before the fix, and `recheck` the agent as it is now. A line under the table
gives this step where Trace gives a count. With very few cases it can give none, and there is then no
line: add cases to the case file, and make a new hunt.

A difference stands only after the p-values are adjusted across the findings rechecked
together, at the `q` in `[confirm]`.

## What the "before" is

A finding is chosen for having failed often in the confirm stage, so its share there runs high.
For that reason `confirm` gives every finding a second set of runs on fresh seeds, its
reference run, and `recheck` compares the agent as it is now with that.

The reference run was made when you confirmed, and the recheck is made now. `gap` says how many
days lie between them. If your agent calls a hosted model, the model may have changed in that
time, and a difference may be the model's and not your fix's. To rule that out, keep the old
agent importable and name it with `--old MODULE:NAME`, as in `recheck --old
agent_before:order_desk`. Break then runs the old agent and the new one now, on the same cases,
and compares those two sets of runs. That is twice the runs.

Both agents run in one Python process and in one folder, so what they share is on both sides as it is
now: a module both import, a prompt file both open, `[fails]`, the cases. A fix made there is not a
difference between the two.

Break has to reach the old agent's tools too. It does where both agents call the same functions, and
where each has a `wrap` line of its own. It does not where the old agent is a copy of a file that
defines a tool `break.toml` finds by `at`: the copy has a function of its own, its runs go without the
fault, and its share under `before` reads as if it did not fail. That can hide a fix that works, which then
reads as `too small to tell` or `no significant difference`, and an agent that nobody has fixed can read as
`fails more`.

Look under `landed` for `in 0 of 18 runs` beside `before`: no run of the old agent met the fault. Where the
agent as it is now did meet it, a note says so. If the old agent is a copy, have it import the tool your agent
calls, as in `from agent import lookup_order`, in place of defining its own. If it is not, it may not make that
call, or a fault that comes at a rate may have been drawn in none of its runs.

When none of a finding's reference runs could be counted, there is no "before" to compare with.
`recheck` then makes no run for that finding and names it as `not rechecked`, with why; the others
are rechecked. `--old` rechecks it too, since it runs both agents now.

## The exit code

A recheck that ran exits 0 whatever it found. `--check` makes the exit code carry the answer.

| Command | Exits 4 when |
|---|---|
| `poisson-break recheck --yes --check` | a finding fails more than it did |
| `poisson-break recheck --yes --check --strict` | a finding fails more, is too small to tell, or was not rechecked |

A check that failed ends with a `check` line that says why: `failed, exit 4: findings 1 and 3 fail more`.
Under `--strict` it also names the findings that are too small to tell or were not rechecked. Under
`--json` the document's `passed` says the same as the exit code.

`--strict` does not hold anyone to a fix: with repeats enough, 8 in the example, a finding nobody fixed is
`no significant difference` and passes. Beside `--old` it also needs the repeats to tell that
nothing changed once the finding is fixed: with the example's 3 a pull request that changes nothing
is `too small to tell` and fails, and with 4 it is `no significant difference` and passes.

**`--check` is not for CI.** Its "before" is an agent that still failed, and one that fails as it did then
has not got worse. So a pull request that takes the fix out again passes. The next part has the line that
does not let it.

## In CI

Put this line in the job that runs on every pull request:

```sh
poisson-break recheck --yes --fixed
```

It runs the agent as the pull request has it on the cases of every finding, with nothing changed and then
with the finding's own fault, and compares the two. It compares with no earlier run, so it works in a
fresh clone.

- **Green, exit code 0:** `passed  3 of 3 findings stay fixed`.
- **Red, exit code 4:** a fault breaks the agent again, or a finding could not be checked.

To see it red, take the fix out of the example by putting the old agent back:

```sh
cp agent_before.py agent.py
poisson-break recheck --yes --fixed  # exits 4
```

```text
plan  check that 3 findings stay fixed, on the agent as it is now
  findings  1 tool:lookup_order#1=error, 2 tool:lookup_order#1=timeout, 3 tool:lookup_order#1=rate_limited
  runs      120: 30 with no fault, and 30 with each finding's fault
  cap       2 hours
  estimate  120 runs, about 0 s; no prices, so no dollars, from the control stage's 0 s a run
note: Break calls your tools for real: run it against a test environment, never against anything that matters
failed  3 of 3 findings break the agent
     condition                         verdict           failed with the fault  failed without
  1  tool:lookup_order#1=error         breaks the agent  30 of 30               0 of 30
  2  tool:lookup_order#1=timeout       breaks the agent  30 of 30               0 of 30
  3  tool:lookup_order#1=rate_limited  breaks the agent  30 of 30               0 of 30
  never fixed?  --except 1,2,3 passes them until they are
next: poisson-break replay 1 --hunt order-desk-1
```

The `next:` line runs one finding once, in your own clone, and shows each call the agent made. Each row
says one of four things:

| A row says | What it means | The build |
|---|---|---|
| `breaks the agent` | runs fail with the fault that do not fail without it | red |
| `not checked` | Break could not ask, and a row under the table says why | red |
| `too few runs to tell` | more runs failed with the fault, by so few that it can be chance; `next:` gives the line with twice the runs | green |
| `stays fixed` | no more runs failed with the fault than without | green |

"More" goes case by case: each case with the fault is held beside the same case without it.

A finding is `not checked` when:

- its file or one of its cases is gone;
- your own check judged it, and `[fails]` names none now;
- Break no longer reaches its tool;
- every run of one of its cases failed with no fault at all. A run that crashed or hung is one of these
  whatever `[fails]` lists, so an agent that is down is never green;
- more than one in ten of the runs of one of its cases could not be counted, with the fault or without, as
  when your own check raises an error. At fewer than ten runs of a case, one is enough.

A fix taken out could hide behind each of these, so the build is red until it is mended, or the finding is
[excepted](#findings-nobody-has-fixed-yet).

**Where a tool only has a new name in your code,** keep the old one in `break.toml` and change its `at`:
`lookup_order = { class = "read", at = "agent:find_order" }`. With a `wrap` line, keep the old name there
too. The findings then hold as before. This is right only where the tool still does the same job.

### The workflow

On GitHub, as `.github/workflows/break.yml`:

```yaml
name: break
on: pull_request
permissions:
  contents: read
jobs:
  recheck:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - uses: actions/setup-python@5fda3b95a4ea91299a34e894583c3862153e4b97 # v7.0.0
        with:
          python-version: "3.12"
      # What your agent needs to run. If the repository is a Python package: pip install poisson-break .
      - run: pip install poisson-break
      - run: poisson-break recheck --yes --fixed
```

Break runs in the folder that holds `break.toml`. Where that is not the top of the repository, give the
last step a `working-directory`. If your agent calls a hosted model, give that step its key too.

### The files to commit

`recheck` reads a hunt and not only its findings. Beside your agent, `break.toml` and the case file,
commit two things from the hunt's folder, `break-runs/<hunt>/`: `hunt.json` and the `findings/`
folder. `--fixed` needs nothing more, and neither does `--old`. A plain `recheck` compares with the stored
runs, so in a clone, which has none, it says so and prints the `--fixed` command. This `.gitignore` keeps
those two and leaves out the rest, which is mostly the stored runs:

```gitignore
break-runs/*/*
!break-runs/*/hunt.json
!break-runs/*/findings/
```

Put it in the folder that holds `break.toml`, also where that is not the top of the repository: from
anywhere else its lines match nothing, and `git add` takes the stored runs too. Where `[output] folder` has
another name, put that in place of `break-runs`.

`replay` works in a clone with these files too. It takes the first case Trace flagged in the finding, or
the finding's first case where Trace flagged none, and a note says which; `--case ID` names another. A
`recheck` with neither `--fixed` nor `--old` also needs each finding's reference run, the folders
`break-runs/<hunt>/store/<hunt>-reference-<n>`.

**Read what they hold before you commit them.** Neither file holds a case's input, a reply or what a
tool returned. They do hold this of your own:

- **`hunt.json` holds every version of the settings the hunt ran under,** each one whole. A value you
  have taken out of `break.toml` since is still there. So are the values under `[vary.env]`, which can
  be whole prompts, and the paths of the case file, the mix and the hunts' folder as you wrote them.
- `hunt.json` also holds the case ids, the mix with its name, the ids of the commits the hunt ran on,
  and the names of your tools and of the modules that hold them.
- **A finding's file holds the ids of its cases and its condition.** The condition of a setting under
  `[vary.env]` holds the value. Where a check of your own failed the runs, the file holds the word the
  check gave.
- A reference run holds the case ids, the condition, the tools called, the outcome your agent reported,
  the word of a check of your own, and the system and the Python it ran on. One made by 0.3.6 or before
  can also hold text of your agent's, in the error line of a run that was not counted.

If one of these is not for the repository, such as a prompt or a case id that is a customer's address,
take it out of `break.toml` or the case file, then `hunt` and `confirm` again with the agent as it was
before the fix: a fixed agent gives no finding. Move the old hunt's folder out of `break-runs/` before you
commit, since the `.gitignore` above keeps these files of every hunt there. What you have committed
already stays in the repository's history.

**A hunt made by 0.3.8 or before holds two things more.** Each finding's file has the full path of its
folder in the `trace` line, and a later `confirm` leaves a file that is there as it is. This cuts the
path down to where `break-runs/` starts, in every one of them; where `[output] folder` has another
name, put that in its place. Break takes the store from the hunt the file is in, so nothing it reads
changes:

```sh
perl -pi -e 's{--store (\x27?)/.*/break-runs/}{--store $1break-runs/}' break-runs/*/findings/*.toml
```

And for a tool that `break.toml` finds by `at`, its `hunt.json` has the key of each place in a
dictionary that held the tool. If your keys name customers, make a new hunt.

`--fixed` holds one hunt at a time. Once you commit a second hunt with findings, give each one its own
line in the workflow, with `--hunt NAME`; until you do, the build is red and names them. Without
`--fixed`, `recheck` runs the findings of the hunt made last, or of the one `--hunt` names.

### Findings nobody has fixed yet

On the first day no finding is fixed, so the build is red. Name them on the line, and it is green:

```sh
poisson-break recheck --yes --fixed --except 1,2,3
```

The red screen has the option ready to copy, on its `never fixed?` row. The findings you except are still
run and shown, and fail nothing, also where their runs could not be counted. In the pull request that fixes
finding 2, take the 2 off: from then on the build holds it. If one is left on, the build says so: `finding
2 (tool:lookup_order#1=timeout) no longer breaks the agent: take 2 off --except`. Until you do, a pull
request that takes that fix out again passes. On GitHub it is a warning too: the run's page shows it in
full, and the pull request's Checks tab counts it. The build stays green, and the pull request's first page
says nothing of it. An agent that fails by chance can pass a finding once that nobody has fixed. When the
last one is fixed, take the option off.

A number belongs to its hunt: the same fault can have another number in the next one. Look the numbers up
again when the line names another hunt; `poisson-break findings` lists them.

An excepted finding is also the way out where the outcome a finding fails by is one your team now holds
to be right. Except it, hunt again, and then name the new hunt with `--hunt` or take the old hunt's folder
away.

### What it costs

One set of runs with no fault and one for each finding: the findings and one more, times their cases,
times the runs of a case. The example has 3 findings on 6 cases and runs each case 5 times: 120 runs on
every pull request. Eight findings on 3 cases are 162. An excepted finding is run too, but the runs of a case
go by the findings that are held: with two or all three excepted the example runs each case 4 times, 96 runs.

A case is run as often as `confirm` ran it, and at least 4 times for one finding, 5 for two to six, and 6
for seven to 23. That is enough for a fault that breaks one case every time to turn the build red, where
the agent does not fail by itself. The plan at the top of the output has the count, and `--dry-run` shows
it and runs nothing. `[limits]` in `break.toml` holds for each build by itself: what the hunt cost does not
count, and a build that meets a cap has checked nothing and exits 3. Its first line names the setting to
raise.

### When the agent does not fail every time

Where the agent never fails with no fault, a fault that breaks it every time it comes is always caught at
the usual count. Two kinds can be missed: a fault that breaks the agent now and then, and any fault on an
agent that often fails by itself. Give `--repeats 10`, which runs every case ten times with a fault and
with none. Of builds that take one fix out, with eight findings on 3 cases, this many turn red:

| With the fault the agent fails | At the usual 6 runs of a case | With `--repeats 10` |
|---|---|---|
| every run | all | all |
| half of its runs | 78 in 100 | more than 99 in 100 |
| a third of its runs | 25 in 100 | 83 in 100 |

`--repeats 10` is also the remedy where the agent often fails with no fault at all. A note then says how
often, as in `the agent failed 5 of 18 runs with no fault`, and the comparison allows for it. Where it
fails 1 run in 10, a build with every fix in is hardly ever red by chance: 3 in 1,000 at most. Where it
fails every second run, up to 10 in 100 are at the usual count, and fewer than 2 in 100 with `--repeats
10`. More cases, or one that fails more often than the rest, make it more frequent.

`--strict` asks for more: it is red too where a finding is `too few runs to tell`, and where its fault
landed in no run. It is for an agent that never fails by chance.

### What it does not see

- An excepted finding that gets worse, and a fault that no finding names.
- A fault that breaks the agent only now and then, at the usual count. Give `--repeats 10`.
- A fix taken out where the agent, or the test environment, remembers earlier runs. The runs with no fault
  come first, and the runs with a fault can find what they left behind: an answer in a cache, an order
  already in the queue. So [start each run clean](reference.md#what-the-range-needs). Break cannot put
  your test environment back, and `hunt` and `confirm` have the same limit.
- A fix taken out in a pull request that also does one of these. Each is in the diff for a reviewer to see:
  - It renames the outcome the agent ends with, to a word that is not `failed` and not in `[fails]`. A run
    the agent itself ends as `failed` always counts.
  - It takes out of `[fails]` a word that came in after the hunt, as when an outcome was renamed since, in
    the agent and in `[fails]`. Break knows the words `[fails]` has now and those in `hunt.json`: what it
    listed when the hunt was made, and each time runs were added to the hunt. A word in either still
    counts when it is taken out. One that only an earlier build saw does not.
  - It raises a number in `[fails]`, or loosens your own check or a tool's stand-in.
  - It edits a finding's case: its `input`, or what it should `expect`.
  - It stops reading a setting of your own that a finding changes (`env:...`).
  - It sends the call round Break, or answers it from a cache. The build is green, with the note `the fault
    landed in no run`, and `--strict` is red.
  - It edits `--except`, the workflow or a finding's file, or takes a whole hunt's folder away while
    another hunt has findings.

Three more things turn a build red with every fix in:

- **A pull request from a fork has no key for a hosted model,** so every run fails and every finding is
  `not checked`.
- **A case that rightly ends as `failed` with no fault** makes every finding that has it `not checked`.
  Except those findings.
- **A check of your own that now and then gives no answer,** as one that asks a model can. At fewer than ten
  runs of a case one such run is enough, and `--repeats 10` allows one in ten.

## What a recheck does not show

`fails less` is about one condition on your cases. It does not show that the agent now handles
conditions no finding names, and a fix can make a new failure elsewhere. A new hunt on the
changed agent is the way to look for that. See [What Break does not claim](claims.md).
