# Measuring how often your agent fails

`hunt` goes looking for what breaks your agent. It picks its runs to find failures, so the share
of them that failed says nothing about an ordinary day. `poisson-break rate` answers that other
question: **when requests meet this mix of conditions, how often does the agent fail?**

A **mix** is a small file you write. It says what can be wrong when a request arrives, a look-up
that times out, a message full of typos, and how often each is so. Break draws runs from it, one
at a time, and prints one sentence with a number and a range.

This page does it on an example that runs with no key and no network.

## Write down the mix

```sh
mkdir desk-rate
cd desk-rate
poisson-break init --example desk
```

The example is a help desk with two tools. Say that in nine requests out of ten nothing is wrong,
that the order look-up times out in six out of a hundred, that the policy check fails in two or
three, and that the rest are badly typed. That is this file, `mix.toml`, beside `break.toml`:

```toml file=mix.toml
schema = "poisson_break.distribution/1"
name = "a week in November"

[weights]
"no change"                   = 90.0
"tool:lookup_order#1=timeout" = 6.0
"tool:check_policy#1=error"   = 2.5
"input:typos"                 = 1.5
```

Each line is a condition and its weight. A condition is named as everywhere in Break:
`tool:lookup_order#1=timeout` is a timeout on the first call to `lookup_order`.
[The catalogue](catalog.md) lists them, and `"no change"` is a request with nothing wrong. Only
the sizes of the weights beside each other matter, so they need not add up to 100.

Name the file in `break.toml`, and say how many runs to make:

```sh
printf '\n[rate]\nmix = "mix.toml"\ndraws = 200\n' >> break.toml
```

`poisson-break doctor` now shows the mix, and names the line if something in it cannot be used.

## Measure

```sh
poisson-break rate --yes
```

```text
plan  a rate of desk under the mix "a week in November" (de5074816c54), 200 draws
  mix       mix.toml, 4 conditions, "no change" 90.0%
  draws     200, each one case of 6 and one condition from the mix, run once
  target    desk_agent:desk (rollout)
  tools     lookup_order (read), check_policy (read)
  needs     every run to start clean: no memory or data carried from one run to the next
  cap       2 hours
  estimate  200 runs, from the plan's counts
note: Break calls your tools for real: run it against a test environment, never against anything that matters
measured  Under the mix "a week in November" (de5074816c54), on 6 cases, the agent failed in 11 of 200 runs: 5.5%, with a 95% range of 3.0% to 9.6%.
  drawn "no change"  184 runs, 0 failed
  drawn a change     16 runs, 11 failed; the change landed in 13, and 11 of those failed
  failures           failed 11
  The range is Prove's Wilson interval. It holds for this mix and this case file, with each run starting clean.
next: poisson-break hunt
```

Before it runs, Break shows the plan and asks. `--yes` answers for you, and `--dry-run` stops at
the plan. Then the result:

- **The first line is the answer, and can be copied on its own.** It names the mix, how many
  cases the runs were drawn over and how many runs there were.
- **The range is there because these are only 200 runs.** Another 200 from the same mix would give
  a slightly different share. The share this agent and this mix really have is likely to lie
  between the two ends. More `draws` give a narrower range.
- **The lines under it count the runs by what was drawn.** `the change landed in` counts the runs
  the change really reached: a timeout on a tool the agent never called changes nothing, and that
  run counts as the ordinary run it was.
- **`failures` says how the failed runs failed.** `failed` is an outcome you listed under `[fails]
  outcomes`. The other words, `crashed` and `ran_out` among them, are in
  [How Break decides a run failed](reference.md#how-break-decides-a-run-failed).
- **`spent` is there when `[limits]` holds prices.** It is every run the rate made and what they
  cost, as in `200 runs ($0.52)`, with the runs that gave no token count said beside it.

Here every failure came with a change, and with nothing wrong the desk never failed.

The `next:` line is the way to a lower number. With no finding yet it is `poisson-break hunt`, which looks for
the conditions the agent fails under. Once `confirm` has written findings it is `poisson-break findings`. Fix
one, `recheck` it, then measure again with `poisson-break rate --again`. Where no run failed it is
`recheck --fixed`, which checks that the findings stay fixed. There is no such line where no run failed and the
last hunt has no finding either.

## When there is no single number

| The first line says | What it means |
|---|---|
| `at most 3.6%, the top of the 95% range` | Fewer than five runs failed. That is too few to give a share, so only the upper end is printed |
| `at least 96.4%, the bottom of the 95% range` | Fewer than five runs passed. Only the lower end is printed |
| `3 of 200 not counted` | Break, a stand-in or your own check failed in those runs, so nobody knows how they would have ended. The range covers both: all of them passes, and all of them failures |
| `with 24 that ended "failed" not counted as failures` | Your agent ended those runs as `failed`, and `[fails] outcomes` does not list that word, so each counts as a pass. If the word means that it failed, the number is too low. The `outcomes` row under it has the line to set, and `poisson-break rate --again` then counts them |
| `no rate` | More than a tenth of the planned runs could not be counted. The rate ends there, with exit code 3. Mend what failed, then `poisson-break rate --again` |

## Stop, finish, ask again

Ctrl-C, a cap or a closed terminal loses no finished run. A rate that stopped gives no number yet. At a
cap its line names the setting to raise first, `hours` or `dollars` under `[limits]`, and what it is now.
The same command goes on with the runs that are missing and ends with the result it would have had:

```sh
poisson-break rate --yes
```

```text
measured  Under the mix "a week in November" (de5074816c54), on 6 cases, the agent failed in 11 of 200 runs: 5.5%, with a 95% range of 3.0% to 9.6%.
  drawn "no change"  184 runs, 0 failed
  drawn a change     16 runs, 11 failed; the change landed in 13, and 11 of those failed
  failures           failed 11
  The range is Prove's Wilson interval. It holds for this mix and this case file, with each run starting clean.
next: poisson-break hunt
```

This one had finished, so nothing ran and the same result is printed. To measure again, after a
change to the agent or to the mix, ask for a new one:

```sh
poisson-break rate --again --yes
```

```text
plan  a rate of desk under the mix "a week in November" (de5074816c54), 200 draws
  mix       mix.toml, 4 conditions, "no change" 90.0%
  draws     200, each one case of 6 and one condition from the mix, run once
  target    desk_agent:desk (rollout)
  tools     lookup_order (read), check_policy (read)
  needs     every run to start clean: no memory or data carried from one run to the next
  cap       2 hours
  estimate  200 runs, from the plan's counts
note: Break calls your tools for real: run it against a test environment, never against anything that matters
note: 1 earlier rate of this target is on disk: desk-rate-1 gave a rate.
measured  Under the mix "a week in November" (de5074816c54), on 6 cases, the agent failed in 8 of 200 runs: 4.0%, with a 95% range of 2.0% to 7.7%.
  drawn "no change"  185 runs, 0 failed
  drawn a change     15 runs, 8 failed; the change landed in 15, and 8 of those failed
  failures           failed 8
  The range is Prove's Wilson interval. It holds for this mix and this case file, with each run starting clean.
next: poisson-break hunt
```

The new rate draws its own runs, so its number differs a little even though nothing changed. The
two are never added together. The note names every earlier rate of the same agent, so that several
tries for one good number show beside the number. `--again` is refused while the last rate can
still be finished. One whose stored runs cannot be read cannot be: `rate` says so in one line, and
`--again` makes a new rate and leaves that one as it is.

## Where the weights come from

**A weight is how often things are in that state when a request arrives, whether or not the
request would have noticed.** Counting failed requests in your logs gives a smaller number, since
a request that never calls a tool does not fail when the tool is down. So divide by the requests
that made the call:

- 2,000 requests made a second call to `lookup_order`, and it timed out on 200 of them. The weight
  of `tool:lookup_order#2=timeout` is 10, out of 100.

[The reference](reference.md#what-a-weight-is) has the rule for each kind of condition, each with
an example, and what the rule takes for granted.

**With no mix, `rate` still runs,** on Break's own stress mix: every single change your settings
allow, each equally likely, and never a request with nothing wrong. That says how the agent holds
up when something is always wrong. It is not a failure rate for your users, and the result says so.

## What the number needs from your agent

**Every run must start clean.** If one run can change the next, the range is too narrow, and Break
cannot tell. [The reference](reference.md#what-the-range-needs) lists the three ways this happens
and what to do about each: memory the agent keeps, a test database that is not put back, and a
service with a quota.

## What it does not say

- It holds for this mix and these cases. With other weights or other cases it is another number.
- To compare two versions of an agent, use `confirm` and `recheck`, which test the difference
  ([Checking a fix](recheck.md)). Two ranges side by side are not a test.
- It does not say which condition is to blame. `hunt` and `confirm` do
  ([Reading a finding](findings.md)).
