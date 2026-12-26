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
     condition                         verdict    numbers
  1  tool:lookup_order#1=error         confirmed  1.000   +1.000
  2  tool:lookup_order#1=timeout       confirmed  1.000   +1.000
  3  tool:lookup_order#1=rate_limited  confirmed  1.000   +1.000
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
     condition                         verdict     numbers
  1  tool:lookup_order#1=error         fails less  1.000 before · 0.000 now
  2  tool:lookup_order#1=timeout       fails less  1.000 before · 0.000 now
  3  tool:lookup_order#1=rate_limited  fails less  1.000 before · 0.000 now
  gap  0.0 days since the reference runs
next: poisson-trace fix-check order-desk-1-reference-1 order-desk-1-recheck-1-1 --inputs all --event failed --max-mde 0.2 --store break-runs/order-desk-1/store
next: poisson-trace fix-check order-desk-1-reference-2 order-desk-1-recheck-1-2 --inputs all --event failed --max-mde 0.2 --store break-runs/order-desk-1/store
next: poisson-trace fix-check order-desk-1-reference-3 order-desk-1-recheck-1-3 --inputs all --event failed --max-mde 0.2 --store break-runs/order-desk-1/store
```

Each `next:` line is the `poisson-trace fix-check` command for one finding's whole report. Run it
from the same folder: the path after `--store` starts there. When the hunts are kept outside that
folder the line gives the store's full path, and `--json` always does.

The plan comes first, as it does before anything that spends runs. Each finding is run over the
cases and repeats of its reference run, here 6 cases × 3 repeats, 18 runs a finding. Each row
of the table is one finding: its condition, a phrase under `verdict`, and under `numbers` the
share of runs that failed before and now.

| Phrase | What it means |
|---|---|
| `fails less` | Trace found the two shares different, and the new one lower |
| `fails more` | Trace found them different, and the new one higher |
| `no significant difference` | Trace had the runs to see the difference you asked about and did not see one |
| `too small to tell` | there were too few runs to decide; the line says how many repeats would |

`still fails` comes before the phrase when the finding fails now, no less often than before, and
Trace does not say `fails more`: `still fails, too small to tell` of an agent that nobody has fixed.
A row without it, `too small to tell` with a lower share now, may be a fix that helps a little.
`--json` gives the phrase alone.

`recheck` runs a finding as often as `confirm` did. To give findings more repeats, set `repeats`
under `[confirm]` in `break.toml` to the count the line says, then `hunt` and `confirm` again with
the agent as it was before the fix, and `recheck` the agent as it is now. A line under the table
says so whenever a finding is too small to tell.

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
where the old one has a `wrap` line of its own. It does not where the old agent is a copy of a file
that defines a tool `break.toml` finds by `at`: the copy has a function of its own, its runs go
without the fault, and its share under `before` reads as if it did not fail. The workflow
[below](#a-gate-for-pull-requests) loads the old agent in a way that reaches either.

When none of a finding's reference runs could be counted, there is no "before" to compare with.
`recheck` then makes no run for that finding and names it as `not rechecked`, with why; the others
are rechecked. `--old` rechecks it too, since it runs both agents now.

## In CI

`--check` makes the exit code carry the answer.

| Command | Exits 4 when |
|---|---|
| `poisson-break recheck --yes --check` | a finding fails more than it did |
| `poisson-break recheck --yes --check --strict` | a finding fails more, is too small to tell, or was not rechecked |

Without `--check` a recheck that ran exits 0 whatever it found. Under `--json` the document's
`passed` says the same as the exit code.

With a finding that is not fixed yet, `--strict` fails every pull request, whatever it changes, for
as long as the runs are too few to tell, so use it once every finding is fixed. It does not hold
anyone to a fix: with repeats enough, 8 in the example, a finding nobody fixed is
`no significant difference` and passes. Beside `--old` it also needs the repeats to tell that
nothing changed once the finding is fixed: with the example's 3 a pull request that changes nothing
is `too small to tell` and fails, and with 4 it is `no significant difference` and passes.

### A gate for pull requests

`--check` alone cannot see a fix taken out again: its "before" is the reference run, made while the
agent still failed, and an agent that fails as it did then has not got worse. A gate for pull
requests compares with the agent as it was before the pull request, which `--old` names. Then a
pull request that takes a fix out exits 4, and so does one that makes the agent fail every request.
The fix itself exits 0, and so does a pull request that changes nothing.

This workflow is that gate for a repository on GitHub. Save it as `.github/workflows/break.yml`.
Where `break.toml` is at the top of the repository, the install line is all there is to change: add
what your agent needs to it.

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
          fetch-depth: 2
          persist-credentials: false
      - uses: actions/setup-python@5fda3b95a4ea91299a34e894583c3862153e4b97 # v7.0.0
        with:
          python-version: "3.12"
      - run: pip install poisson-break
      - name: Take the agent as it was before the pull request
        run: |
          mkdir before
          git archive HEAD^1 | tar -x -C before
          cat > agent_before.py <<'EOF'
          import importlib, operator, sys, tomllib
          from pathlib import Path

          here, before = Path.cwd(), Path.cwd() / "before"
          settings = tomllib.loads(Path("break.toml").read_text(encoding="utf-8"))
          module, _, function = settings["target"]["entry"].partition(":")

          # Forget each module the agent has loaded from this repository, so that the import below
          # takes them from before/.
          files = {name: Path(getattr(held, "__file__", None) or "/") for name, held in sys.modules.items()}
          ours = {name.partition(".")[0] for name, file in files.items()
                  if file.is_relative_to(here) and not file.is_relative_to(sys.prefix)}
          ours = (ours | {module.partition(".")[0]}) - {__name__, "__main__"}
          for name in files:
              if name.partition(".")[0] in ours:
                  del sys.modules[name]
          sys.path[:0] = [str(before), str(before / "src")]
          loaded = importlib.import_module(module)
          if not Path(loaded.__file__).is_relative_to(before):
              raise ImportError(f"{module} is not in before/")
          agent = operator.attrgetter(function)(loaded)
          EOF
      - name: Recheck every finding
        run: |
          set -o pipefail
          echo '```' >> "$GITHUB_STEP_SUMMARY"
          poisson-break recheck --yes --check --old agent_before:agent 2>&1 | tee -a "$GITHUB_STEP_SUMMARY" || code=$?
          echo '```' >> "$GITHUB_STEP_SUMMARY"
          exit "${code:-0}"
```

For a pull request GitHub checks out a merge of it into main, and tests that. `HEAD^1`, the merge's
first parent, is main as the pull request was merged into it; main itself may have moved on by the
time the job runs. The second step writes that agent into `before/`, and `agent_before.py` loads it
from there under its own module names, so that a package's modules, and the tools `break.toml` finds
by `at`, are the old ones too.

The last step writes what `recheck` prints to the run's summary page, which the failed check on the
pull request links to, and ends with `recheck`'s own exit code. The table there says which finding
fails more, and by how much:

| Exit code | The job is | Because |
|---|---|---|
| 0 | green | no finding fails more than it did before the pull request |
| 4 | red | a finding fails more |
| 1 | red | `recheck` compared nothing, and its `error:` line says why |
| 3 | red | it stopped partway, at a cap or on runs that could not be counted, or failed inside Break |

What it covers:

- An agent in one file, in several, or in a package, at the top of the repository or under `src/`.
  Install a package of your own with `-e`, as in `pip install poisson-break -e .`. For an agent in a
  folder of the repository, with its `break.toml` in that folder, name the folder at
  `defaults: run: working-directory:`.
- Both sides run with the packages the pull request installs, so a new version of a library shows no
  difference between them.
- A file the agent opens by a path from the current folder, such as `prompts/system.md`, is the pull
  request's on both sides, so a change to it is not seen. One it finds from its own code, with
  `Path(__file__)`, is seen. A module of your own that is imported inside a function, once the agent
  is running, is the old one on both sides, and a change to it is not seen either.
- A finding that fails every time on main cannot fail more, so nothing about it can turn the build
  red until its fix is merged.
- A pull request that moves or renames the agent has no agent of that name before it. The job says
  that `agent_before:agent` could not be loaded, and exits 1.

Each finding is run twice, once on each agent, so a recheck with `--old` makes twice the runs. A key
your agent needs goes in the repository's secrets, as for any test that calls a model.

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

`recheck` runs the findings of the hunt made last. Once you commit a newer hunt, name the one the
gate is for with `--hunt NAME`, in one `recheck` for each hunt you want held.

## What a recheck does not show

`fails less` is about one condition on your cases. It does not show that the agent now handles
conditions no finding names, and a fix can make a new failure elsewhere. A new hunt on the
changed agent is the way to look for that. See [What Break does not claim](claims.md).
