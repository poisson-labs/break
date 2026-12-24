# Changelog

## 0.3.7

- **`poisson-break rate` measures how often the agent fails under a mix of conditions.** You write
  a small file that says what can be wrong when a request arrives and how often, name it in
  `break.toml` under a new table, `[rate]`, with `mix` and `draws`, and the command draws that many
  runs from it and prints one sentence: which mix, on how many cases, how many runs failed, and the
  share with a 95% range. With no mix it runs on Break's own stress mix, every change the settings
  allow equally likely, and says that this is not your traffic. It shows a plan and asks first, as
  `hunt` does; a stopped rate gives no number until it is finished, and `--again` makes a new one.
  `init` takes `--mix` and `--draws`, and `doctor` shows the mix where `[rate]` sets a mix or a
  number of draws. [Measuring how often your agent
  fails](https://github.com/poisson-labs/break/blob/main/docs/rate.md) goes through it.
- **Every new hunt keeps the mix it was made under.** `hunt.json` gains `kind`, `hunt` or `rate`,
  and `distribution`, the whole mix, and each arm's line gains `probability_kind`. A stored run's
  record gains no key; its `stage` can now be `rate`. `poisson_break.distribution` is new:
  `base_probability` says how often a stored run's condition is met under its hunt's mix, for every
  run the hunt stored, those made after its settings changed among them. A new hunt
  is refused when the file `[rate] mix` names is missing or bad; without `[rate]`, `hunt`, `confirm`
  and `recheck` run as they did.
- **What Break 0.3.6 and before makes of it.** They read a hunt made by this version. They refuse a
  `break.toml` whose `[rate]` table is set, and read one where it is commented out, which is how
  `init` writes it. When the folder made last holds a rate, their `findings` and `confirm` look there
  and find nothing: name your hunt with `--hunt`.
- **A change at a rate under 0.0001 can be read back.** `tool:a~0.00001=error` was stored as
  `tool:a~1e-05=error`, a name Break refuses, so a finding made under it could not be replayed. The
  rate is now written out. Every other name is the name it was.
- **The cap in dollars holds when a run gives no token count (#98).** A run with no count was
  priced at nothing, so an agent that gave none, gave one side only or gave text was never
  stopped by `dollars`, and one that crashes under a fault was stopped late or not at all, in
  `hunt` and in `confirm`. Such a run is now priced at the dearest run that gave a count, and at
  least at the side it gave, in `hunt`, `confirm`, `recheck` and `rate`. While no run's count has
  cost anything, a hunt with a cap stops, exit 3, for the new reason `no token count`: after the
  first run that came back without one, or once ten runs have given none. If your agent gives no
  token count, a hunt with prices that ran to its end before now stops: hand back `tokens_in` and
  `tokens_out`, or take the prices and the cap out, and go on with the same hunt. Taken up, it
  makes one run and is judged again with it, so a mended agent goes on and one that still gives
  no count stops after that run. A side priced at 0 needs no count: a run that gives the other
  side is priced at what it cost. Without prices nothing changes.
- **No total reads `$0.00` for runs nobody could price (#98).** A total with estimated runs in it
  says `at least` and how many runs gave no token count, and is `cost unknown` when nothing could
  be priced; so are the control's cost of a run and the estimate of `confirm`, `recheck` and a
  hunt taken up again. Under `--json`, with prices set, the result of `hunt`, `confirm`, `recheck`
  and `rate` holds `dollars`, the total over every run the hunt has stored and null when nothing
  could be priced, and `no_token_count` when it is not 0. `Budget` gains `no_token_count`. The
  control's cost of a run is now the mean of the runs that gave a count.
- **A token count can be any library's number (#98).** A whole number of numpy's was not read as
  a count, and one too large for a float ended the hunt with an `OverflowError`; it now reads as
  no count.
- **A hunt with no runs left to search with no longer says `nothing found` (#99).** Under
  `random` or a strategy of your own, a hunt holds runs back for shrinking, and when the control
  left no more than those it tried no fault, printed `nothing found` and exited 0: 67 cases at
  the defaults did. Such a plan is now refused before any run, exit 1, in a line that names the
  settings to change and the smallest `runs` that fits, and `doctor` says `not ready` for it, exit
  4. `doctor` now says so too for a control that does not fit, which only `hunt` refused. A hunt
  already made whose search ran nothing for want of runs ends `stopped`, exit 3, for `runs`:
  raise `runs` as its line says and take it up again. `screen` holds nothing back, and works as
  before. `Stage` in `poisson_break.search` gains `out_of_runs`.
- **A hunt taken up again no longer says `nothing found` over what it found (#91).** In 0.3.6
  and before, `hunt --hunt NAME` printed `nothing found` and exited 0 on any hunt taken up
  again. A hunt stopped by a cap, by Ctrl-C or by a killed process, then taken up as the stop's
  own `next:` line says, did not run the proposals its log listed and its store lacked, so it
  could miss a failure the same hunt left to run finds; and a finished hunt taken up again
  printed no candidate. If you took up a hunt and it found nothing, take it up again with this
  version: it runs what the search had not run and prints what the hunt finds. A hunt taken up
  again now makes the same calls in the same order on the same generator, reads its
  `proposals.jsonl` back as it goes and makes only the runs its store lacks, so it ends with the
  same runs, candidates and result as the same hunt left to run. `search_stage` takes up a stage
  from its log in the same way, and a proposal logged `run` with no stored run behind it is no
  longer a repeat.
- **A hunt that has its candidates prints them, whatever the settings say now (#108).** With `runs`,
  `strategy`, `candidates`, `cases_per_condition` or `[vary]` edited since, `hunt --hunt NAME`
  printed `nothing found` over a hunt that had found something, confirmed or not, and under some
  edits ran more and wrote after the end of its log. Such a hunt has ended: it now makes no run,
  leaves its files as they are and prints what it found, and a new hunt searches further. The line
  that says how many failing conditions were left out says so too. A hunt that has no candidates
  yet goes on under the settings there are now, and makes a run its log lists only where they still
  allow its change. `Hunt` gains `rows`, which reads one arm's stored rows, and `Allowed` in
  `poisson_break.search` gains `refuses`.
- **A hunt has the runs to shrink what it found (#109).** Under `random` or a strategy of your own,
  a hunt held back two runs a case for each candidate it may shrink, and a pair whose changes fail
  only together takes three, so the hunt could stop for `runs` with no candidate written, and with
  more `runs` it printed `nothing found`. It now holds back three, `candidates` × 3 ×
  `cases_per_condition`, and a hunt stopped while it was shrinking and given more `runs` finishes
  that first. The same settings leave the search fewer runs than before, and a plan with no room
  for them is refused as above: at the defaults, 61 cases or more. `screen` proposes no pair and
  works as before.
- **A hunt killed as a run was being made in its store can be taken up (#112).** Break makes a
  Prove run before the first run of the control, the search, the shrink and each arm of `confirm`
  and `recheck`. A process killed at that moment left the run's folder with no manifest, and
  every later `hunt --hunt NAME`, `confirm` or `recheck` was refused, exit 1, naming itself as
  the command to run next. A folder left that way holds no row: it is now cleared and the run is
  made, and the command ends as the same command left to run ends. `rate` does the same.
- **A setting whose value holds ` + `, or whose name holds `=`, is read back (#113).** With
  `prompt = ["concise + polite"]` or `"a=b" = ["c"]` under `[vary.env]`, a hunt that found the
  setting ended in an unexpected failure, exit 3, with no candidates written, and
  `proposals.jsonl` read `env:a=b=c` back as a setting nobody listed. A name is now cut into
  changes at each ` + ` that the start of a change follows, and a setting is the one the settings
  list, in `hunt`, `confirm`, `findings`, `replay`, `recheck`, `rate` and a mix file. No name
  changes, and a name that read before reads as it did. `poisson_break.changes.pieces` cuts a
  name the same way, and `read_log` takes the table as `env`. A table where one name would stand
  for two conditions is refused when the settings are read: a value or a setting's name that
  holds ` + ` followed by the start of a change, such as `1 + input:typos`, and two lines that
  give the same name, such as `"a=b" = ["c"]` beside `a = ["b=c"]`. A hunt took such a table
  before, and put two conditions under one name.
- **A write with `true` is no longer the same as one with `1` (#92).** `duplicate_write` compared
  the arguments of the two calls with Python's `==`, where `True == 1`, so a second call that
  asked for something else, `{"urgent": 1}` after `{"urgent": true}` or `0` after `false`, was
  called a duplicate. Arguments are now compared as JSON tells values apart, at any depth. `1`
  and `1.0` stay equal, being one JSON number, and a list now equals a tuple holding the same.
- **What a write sent is held and compared as it was sent (#111).** A key `true` was the key `1`,
  numpy's `True` was `1`, and an argument with one part that cannot be copied, a lock or a
  connection, was not copied at all, so what the agent did to the rest of it after the call
  changed what Break held as sent. Each could make `duplicate_write` of two different writes, or
  hide one sent twice. The rest of such an argument is now copied, and so is the rest of a result
  that a check reads.
- **A refused write is no longer called a duplicate write.** With `lost_reply` on a call that
  the tool itself refused, by raising, Break called the run `duplicate_write` when the agent
  sent the call again, and `confirm` confirmed it, though the tool acted once. A reply now
  counts as lost only when the tool returned one. `Seen` in `poisson_break.apply` gains
  `returned`, which says so for each call.
- **A retry the tool refused is no longer a second write (#87).** After a lost reply, an agent that
  sent the write again and had it refused by the tool, by raising, was still called
  `duplicate_write`, though the tool acted once. The later call now counts only when the tool
  returned, as the first does.
- **A run record with a key added can be read (#88).** The record of a stored run,
  `poisson_break.run/1`, gains keys without a new number, and the reader refused any key it did
  not know, so a hunt written by a later Break could not be resumed, confirmed, replayed or
  rechecked. `RunRecord.from_dict` and `read_log` now pass over a key they do not know, in the
  record at every level and in a line of `proposals.jsonl`, and still refuse a missing key or a
  wrong value. Nothing written changes. Break before 0.3.7 still refuses such a record.
- **A hunt is opened again as it was made, and is not left half made (#89).** Five faults in
  opening and reading a hunt. A hunt interrupted while it was being made left an empty folder
  that held its name, or its number; the folder is now made last and taken away if `hunt.json`
  cannot be written. A hunt opened with the same cases in another order was accepted and then
  failed at its first stage; it now goes on in the order it was made with, on the same seeds. A
  stored row made under a `[vary.env]` value since removed from the settings could not be read;
  the hunt now knows every value its `hunt.json` has recorded. `run_arm` on no cases stored
  nothing and said nothing, and on a case named twice stored one row for two runs; both are
  refused. A store that could not be read, such as a row's file cut short, surfaced as the
  store's own error and the commands called it an unexpected failure (exit 3); it is now a
  `HuntError` in one line and the commands refuse with it (exit 1) before any run. No file is
  written differently.
- **`init` names `doctor` next.** It named itself: its last line was the `init` command that writes
  the same file, which is refused where the file now is. That command is still printed, on a line
  that says what it is for, and under `--json` it moved from `next` to a key of its own, `again`.
- **The `init` line for a tool nobody classed runs whatever the tool is called.** When the agent
  calls a tool that `[tools]` does not class, `hunt`, `confirm`, `recheck`, `rate` and
  `doctor --run` print the `init` command that classes it `off`. For a name with a dot, a space or
  an accent in it, such as `crm.look_up`, `init` refused that command. The name is now quoted
  where the settings file quotes it.
- **The page says the Python it needs before the first command, and that command is `python3`.** With
  only the Python macOS ships there is no `python`, and its `python3` is older than Break needs.
- **A `note:` wraps at a terminal's width,** as the lines round it do.
- **A hunt whose own strategy slipped can be taken up again.** A strategy that proposed something no
  condition is called, a change on a tool with no name say, had it refused and written to
  `proposals.jsonl`, which `hunt --hunt NAME` could then not read, however the strategy was mended.
  It now reads the line back as a refused proposal and the hunt goes on.
- **Finding files are checked more strictly when read,** by `chosen` and by `findings`, `replay`
  and `recheck`. Every finding file a Break has written reads as before.
- **A run's time limit is held to what a timer can hold.** `[fails] run_seconds` above
  100,000,000 was accepted, the timer could not be set, and every run then read as the agent
  crashing; it is now refused when the settings are read. The timer that cuts a run off also
  leaves the program's own `SIGALRM` handler and timer as it found them in three cases where
  it did not: a limit longer than the system holds, an alarm that goes off as the run is being
  left, and the program's own alarm going off as the run starts.
- **`confirm` and `recheck` print only the limits that stop them.** Their plan's `cap` row named
  the hunt's run limit (`[search] runs`), which holds neither: a confirm stage that said
  `cap 120 runs, 2 hours` made 126 runs. The row now names the dollars, where runs are priced,
  and the hours, such as `cap 2 hours` or `cap $5.00, 2 hours`. A hunt's row is as it was, and
  so is what stops each command.
- **An async agent is refused when it loads.** With `[target] entry` naming an `async def`
  function, `doctor` said `ready` and `hunt` ran it, counted nothing and printed Python's "was
  never awaited" warning. `doctor` now says `not ready` and `hunt`, `confirm`, `replay` and
  `recheck` refuse before any run, in one line that says Break calls a plain function and how
  to wrap an async one. `load_target` and `RolloutTarget` raise `HuntError` for it.
- **`conditioned` says how to put back a fault of your own (#94).** A target that imports the agent
  inside itself had such a fault refused on every call, `unknown change`, in a line that asked for
  what was already so. The refusal and the reference now say what works: import the module that
  registers the fault in `prepare`. `reached` is also right after the first call of such a target,
  where it said `not seen` of a tool a `wrap` line reaches until the second.
- **A finding file that cannot be read is refused with the reason (#95).** `chosen` said "could not
  be read as text" of a file you may not read, of a folder and of a file in another encoding alike.
  The line now says which: `could not be read (Permission denied)`, `(Is a directory)`, or `(line 4
  is not text in UTF-8)`. A file that is not TOML is refused with its line and column. It is still
  `unknown finding`, and the line holds nothing of what the file holds.
- **A refusal of `conditioned` names the change you wrote (#96).** With a fault Break does not hold
  yet on a tool the settings do not class, the cause of the refusal, which a traceback prints
  first, named another change, with `error` in the fault's place. The cause and its `change` now
  hold the name as written. A name with a mistyped start, such as `tools:lookup_order#0=timeout`,
  is refused in a line that lists what a change starts with. The reasons are the same.
- **A re-applied run no longer needs the folder the process started in.** Under `python -c` or an
  interactive Python whose folder had been deleted, every call of a `Conditioned` raised a bare
  `FileNotFoundError`. It now runs.
- **Two writes sent at once are no longer a duplicate write (#100).** When an agent sent the same
  write twice at the same moment, from two threads say, and the first one's reply was then lost,
  Break called the run `duplicate_write`, though the second was sent before anything was lost. A
  later write now counts only when it was sent after the agent was handed the loss; one sent again
  after it still counts. `Seen` in `poisson_break.apply` gains `sent` and `answered`, which say
  when. Nothing new is stored, and a stored run keeps the kind it was given.
- **The store keeps no text from a check's error (#101).** The one line on a stored run that was
  not counted held the text of the error your own check raised, or the text it returned, and that
  often quotes the agent's reply. The same line held the reply itself when a target handed back
  text and not an `Episode`, and the text of an error from a stand-in or a fault of your own. It
  stayed on your own disk, in the hunt's `store/`, and the reference said it was not there. The
  store now keeps the type and none of the text: `your check raised ValueError`. The text shows on
  the terminal instead: a hunt that stops because its runs could not be counted now says why the
  last one was not, and `replay` prints the line in full. The failure word a check returns is still
  kept as written, and is now 64 characters at most: a longer one is not a word, and its run is not
  counted. When a stand-in or a fault stops a run of `conditioned`, the line it raises names the
  error by its type too, with the error itself as the cause. A hunt made before this keeps the lines
  it has; delete its folder to drop them. `Verdict` and `FinishedRun` in `poisson_break.checks` gain
  `shown`, and `InstrumentError` gains `kept`, for a way in of your own.
- **An error that cannot give its own text no longer ends the hunt.** A check that raised one was
  an unexpected failure inside Break (exit 3); its run is now one that was not counted.
- **A stage with no counted run is never a result (#116).** Break stops when more than a tenth of a
  stage's runs could not be counted, and looks for it from ten runs on. Three cases at three repeats
  are nine, so when none of them counted, because your own check raised for instance, `hunt` printed
  `nothing found` and `confirm` printed `nothing confirmed`, both exit 0. Such a stage now stops
  `hunt`, `confirm` and `recheck` where it ends, exit 3, with how many runs could not be counted and
  why the last one could not. Its runs are all made, and the same hunt does not make them again:
  with the cause mended, the `next:` line starts a new hunt, or the next recheck. A finding whose
  reference runs end so stands, and there the `next:` line gives the answer. A stage with even one
  run counted is judged as before. `HuntStopped` gains `final`, `Hunt` gains `none_counted`, and
  `poisson_break.hunt` gains `check_counted`.
- **A stand-in's module that exits is refused (#102).** When the module a `stand_in` names called
  `sys.exit()` as it was imported, `doctor` and `hunt` printed nothing and ended with that
  module's exit code, so with `sys.exit(0)` a CI step on `doctor` passed though nothing was
  checked, and a program that called `conditioned` was ended on the spot. `doctor` now says `not
  ready` (exit 4), `hunt` refuses (exit 1), and `conditioned` raises as it does for any stand-in
  that cannot be loaded.
- **A stand-in or a fault that exits during a run is not the agent's crash (#110).** One that called
  `sys.exit()` while a run was made had the run stored as `crashed`, so a hunt could blame the
  agent on every case, or find a fault of your own as a failure, and a program that called
  `conditioned` was ended on the spot. Such a run is now not counted, and `conditioned` raises, as
  for any other error of a stand-in or a fault. Ctrl-C and a run's time limit get through as before.
- **`doctor` and `hunt` word a check or a stand-in they cannot load in the same way.** `doctor`
  said `could not be loaded (0)` where `hunt` said `could not be loaded (SystemExit: 0)`, and that
  something "is not something that can be called" where `hunt` said what it is. Both now print the
  line `hunt` printed, from one function, `check_loads` in `poisson_break.hunt`.
- **An async check of your own is refused before any run (#103).** With `[fails] own` naming an
  `async def`, `doctor` said `ready`, and `hunt` made ten runs, counted none of them and did not
  say why. `doctor` now says `not ready` (exit 4) and `hunt` refuses (exit 1), in one line that
  says how to wrap it. A strategy whose `propose` is async, which was refused only after the
  control had run, is refused in the same place.
- **A hunt taken up after a setting or the cases changed says what changed (#104).** With `[search]
  control_repeats` edited, `hunt --hunt NAME` said the control "was made under another condition,
  other cases or another number of repeats", after printing its plan, and its `next:` line was the
  same command; `confirm` said there was no finished control. Both now name the
  setting with both numbers, before the plan and under `--dry-run` too. With the case file
  changed, `hunt --hunt`, `confirm`, `replay` and `recheck` name the cases that are missing and new,
  three at most of each. The `next:` line of both refusals is a new hunt. From Python they are
  `NotAsMade`, a `HuntError`, from `poisson_break.hunt`, and an arm asked for again under another
  condition is named too.
- **`recheck` runs with `control_repeats` lowered.** It was refused, though it runs the finding's
  own cases and repeats and takes nothing but a price from the control.
- **`replay` on a store it cannot read is one plain line, exit 1.** With a finding's stored runs
  damaged, a file cut short by a full disk or one its owner cannot read, `replay` said "an
  unexpected failure inside poisson-break", exit 3, with the reason in a log file. It now names
  the run that could not be read, as `hunt`, `confirm` and `findings` did.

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
