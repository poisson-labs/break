# Checking a fix

A finding names a condition under which your agent fails. After you change the agent, `recheck`
runs every finding's condition again on the agent as it is now, and says for each whether it
fails less than it did. This page goes round the whole loop on an example that runs with no key
and no network: hunt, confirm, put a fix in, recheck.

## Find something to fix

```sh
poisson-break init --example full-loop
poisson-break hunt --yes
poisson-break confirm --yes
```

The example is an order desk in `agent.py` that looks an order up once and gives up when the
look-up fails. The confirm stage ends with three findings, one for each way the look-up was
made to fail:

```text
confirmed  3 of 3 candidates fail more than the control (0.000)
     condition                         verdict    rate   difference
  1  tool:lookup_order#1=error         confirmed  1.000  +1.000
  2  tool:lookup_order#1=timeout       confirmed  1.000  +1.000
  3  tool:lookup_order#1=rate_limited  confirmed  1.000  +1.000
  wrote      break-runs/order-desk-1/findings/1.toml, 2.toml, 3.toml
  reference  54 runs
next: poisson-break findings 1
```

## Put the fix in

The folder also holds `agent_fixed.py`: the same desk, except that a failed look-up is tried
again, twice at most. Copy it over the agent.

```sh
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
fails more, else one that still fails, else one too small to tell. Both runs have the finding's number in
their names, `reference-2` and `recheck-1-2` for finding 2, so for another finding put its number there.
Run it from the same folder: the path after `--store` starts there. When the hunts are kept outside that
folder the line gives the store's full path. `--json` always does, and has the command of every finding
under `next`.

The plan comes first, as it does before anything that spends runs. Each finding is run over the
cases and repeats of its reference run, here 6 cases × 3 repeats, 18 runs a finding. Each row
of the table is one finding: its condition, a phrase under `verdict`, and under `rate` the
share of runs that failed before and now.

| Phrase | What it means |
|---|---|
| `fails less` | Trace found the two shares different, and the new one lower |
| `fails more` | Trace found them different, and the new one higher |
| `no significant difference` | Trace had the runs to see the difference you asked about and did not see one |
| `too small to tell` | there were too few runs to decide; the row says how many repeats would, where Trace gives a count |

`still fails` comes before the phrase when the finding failed before, fails now no less often, and
Trace does not say `fails more`: `still fails, too small to tell` of an agent that nobody has fixed.
A row without it, `too small to tell` with a lower share now, may be a fix that helps a little, and
one with 0.000 before and a share above that now is a failure that was not there before.
`--json` gives the phrase alone.

`recheck` runs a finding as often as `confirm` did. To give findings more repeats, set `repeats`
under `[confirm]` in `break.toml` to the count the row says, then `hunt` and `confirm` again with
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
and compares those two sets of runs.

Break has to reach the old agent's tools too. It does where both agents call the same functions, and
where each has a `wrap` line of its own. It does not where the old agent is a copy of a file that
defines a tool `break.toml` finds by `at`: the copy has a function of its own, its runs go without the
fault, and its share under `before` reads as if it did not fail.

When none of a finding's reference runs could be counted, there is no "before" to compare with.
`recheck` then makes no run for that finding and names it as `not rechecked`, with why; the others
are rechecked. `--old` rechecks it too, since it runs both agents now.

## In CI

`--check` makes the exit code carry the answer.

| Command | Exits 4 when |
|---|---|
| `poisson-break recheck --yes --check` | a finding fails more than it did |
| `poisson-break recheck --yes --check --strict` | a finding fails more, is too small to tell, or was not rechecked |

A check that failed ends with a `check` line that says why: `failed, exit 4: findings 1 and 3 fail more`.
Under `--strict` it also names the findings that are too small to tell or were not rechecked. Without
`--check` a recheck that ran exits 0 whatever it found. Under `--json` the document's `passed` says the
same as the exit code.

With a finding that is not fixed yet, `--strict` fails every pull request that does not fix it, for as
long as the runs are too few to tell, so use it once every finding is fixed. It does not hold
anyone to a fix: with repeats enough, 8 in the example, a finding nobody fixed is
`no significant difference` and passes. Beside `--old` it also needs the repeats to tell that
nothing changed once the finding is fixed: with the example's 3 a pull request that changes nothing
is `too small to tell` and fails, and with 4 it is `no significant difference` and passes.

### A fix taken out again

`--check` alone cannot see a fix taken out again. Its "before" is the reference run, made while the
agent still failed, and an agent that fails as it did then has not got worse: the row says
`still fails`, and the exit code is 0.

`--old MODULE:NAME` compares with an agent you keep importable instead, such as a copy of the agent's
file made once the fix is in. In the example `agent_fixed.py` is that copy. With the fix taken out of
`agent.py`, `recheck --yes --check --old agent_fixed:order_desk` finds that each finding `fails more`,
0.000 before and 1.000 now, and exits 4. Each finding is run twice, once on each agent, so it makes
twice the runs. What it can see depends on four things:

- **The copy has the fix.** Beside a copy from before the fix, taking the fix out is no worse either. The
  copy is a file like any other, so a pull request can change it too.
- **The copy holds the code that was fixed.** Both agents run in one Python process and in one folder, so a
  module both import, or a prompt file both open, is on both sides as it is now, and a fix taken out of
  it is not seen. Nor is a copied file enough where `break.toml` finds a tool by `at`: see
  [above](#what-the-before-is).
- **Both sides are judged by the settings and the cases as they are now.** A pull request that changes
  `[fails]`, or what a case asks or expects, changes how both are judged, and can hide a step back.
- **There are the runs to tell.** A small step back can be `too small to tell`, which `--check` passes:
  with the fix taken out for one order of the example's six, the row reads 0.000 before and 0.167 now,
  and the exit code is 0.

### The files to commit

`recheck` reads a hunt and not only its findings. Beside your agent, `break.toml` and the case file,
commit two things from the hunt's folder, `break-runs/<hunt>/`: `hunt.json` and the `findings/`
folder. With `--old` nothing more is needed. This `.gitignore` keeps those two and leaves out the
rest, which is mostly the stored runs:

```gitignore
break-runs/*/*
!break-runs/*/hunt.json
!break-runs/*/findings/
```

Without `--old`, `recheck` also needs each finding's reference run, the folders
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

`recheck` runs the findings of the hunt made last. Once you commit a newer hunt, name the one you mean
with `--hunt NAME`, in one `recheck` for each hunt you want held.

## What a recheck does not show

`fails less` is about one condition on your cases. It does not show that the agent now handles
conditions no finding names, and a fix can make a new failure elsewhere. A new hunt on the
changed agent is the way to look for that. See [What Break does not claim](claims.md).
