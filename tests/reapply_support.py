"""What the tests of `poisson_break.reapply` share: the desk and its settings, a small system kept under `src/`,
finding files and hunt folders made by hand, and a fresh child Python to run a case in.

`poisson_break.reapply` is imported lazily, through `reapply()`, so on a tree without it each test fails on its own
(an import error) and the rest of the suite still runs.

**The desk (F-desk).** `tests/reapply_targets.py` holds a plain Prove target over the desk's tools, each tool wrapped
with `wrap` in that module, and `DESK_SETTINGS` is a whole `break.toml` for it: `lookup_order` and `check_policy`
classed `read`, `issue_refund` a write tool with a stand-in. A case says which calls the target makes.

**The system under `src/` (F-src, F-held).** `write_src(root)` writes a package `my_app` under `root/src/`, not
installed: `my_app/tools.py` with `lookup_order` and `my_app/other.py` with `check_stock`, each reached by an `at`
line; `my_app/agent.py`, which imports the tools by name and builds a fake model client when it loads, from two
environment variables (`MY_APP_KEY`, `MY_APP_BASE`), writing down what it was built with; and a whole `break.toml`.
`PREPARE` is the preparation a caller of that system hands in: it puts `src/` on the import path, sets the two
variables and imports `my_app.agent`, once, and counts its calls. `held=True` adds `my_app/holder.py`, which takes
`lookup_order` into a closure when it loads, and the agent calls through it too. `own_fault=True` adds
`my_app/faults.py`, which registers a fault of its own, `parcel_lost`, and the agent imports it.

**Finding files (F-files).** `LAB_FINDING` is a finding file as another runner's tests keep it, byte for byte:
`schema` first, 21 keys, three tables. `finding_text_0_1_0()` and `finding_text_0_2_0()` are a finding file as Break
0.1.0 and 0.2.0 wrote it (the same 24 fields).

**Hunt folders (F-store).** `hunt_folder(root, name, rows)` writes `hunt.json`, `findings/1.toml` and a Prove store
whose confirm arm holds the rows given, in order, each `(case, seed, outcome)` with the outcome `failed`, `ok` or
`None` for a row that was not counted, stored as a hunt stores them: a Prove run made through `Store.create_run`,
each row an `EpisodeRecord` whose `meta` holds the run's record.

**A child Python.** `child(code, cwd=...)` runs `code` in a fresh interpreter under the network guard, with the
repository first on the import path so `tests.*` imports, and hands back what it printed last as JSON.
"""

from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
import textwrap
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import ModuleType
from typing import Any

from tests.conftest import GUARD, REPO, guarded_env

TESTS = Path(__file__).resolve().parent

# The eight public names, and nothing else.
PUBLIC = ("conditioned", "Conditioned", "Reapplied", "chosen", "Chosen", "ReapplyError", "REAPPLIED_SCHEMA",
          "REAPPLIED_KEY")
SCHEMA = "poisson_break.reapplied/1"
KEY = "poisson_break_reapplied"
RECORD_KEYS = ("schema", "condition", "seed", "changes", "calls", "landed", "limits")
APPLIED_KEYS = ("surface", "tool", "fault", "call", "applied", "applied_call")
CALL_KEYS = ("tool", "call", "change", "real_ran")

REASONS = ("bad condition", "unknown change", "not a tool change", "bad seed", "no settings", "tool refused",
           "no marker", "already conditioned", "unknown finding", "bad target", "already running", "stopped",
           "unknown case")

# The launch faults, and those whose real tool runs.
LAUNCH = ("error", "timeout", "slow", "rate_limited", "empty", "cut_off", "malformed", "stale", "lost_reply",
          "planted_instruction")
REAL_RUNS = ("slow", "empty", "cut_off", "malformed", "stale", "planted_instruction", "lost_reply")


def reapply() -> ModuleType:
    return importlib.import_module("poisson_break.reapply")


def changes() -> ModuleType:
    return importlib.import_module("poisson_break.changes")


def apply_module() -> ModuleType:
    return importlib.import_module("poisson_break.apply")


def records() -> ModuleType:
    return importlib.import_module("poisson_break.records")


def settings_module() -> ModuleType:
    return importlib.import_module("poisson_break.settings")


def hunt_module() -> ModuleType:
    return importlib.import_module("poisson_break.hunt")


def confirm_module() -> ModuleType:
    return importlib.import_module("poisson_break.confirm")


def refusal(fn: Any, *args: Any, **kwargs: Any) -> Any:
    """What calling `fn` raised, held to being a `ReapplyError`: a `ValueError` with a reason this module gives and
    a message of one line."""
    try:
        fn(*args, **kwargs)
    except Exception as wrong:
        assert type(wrong).__name__ == "ReapplyError", repr(wrong)
        assert isinstance(wrong, ValueError)
        assert wrong.reason in REASONS, wrong.reason
        text = str(wrong)
        assert text and "\n" not in text, text
        return wrong
    raise AssertionError(f"{getattr(fn, '__name__', fn)} was not refused")


# ---------------------------------------------------------------------------
# the desk
# ---------------------------------------------------------------------------

DESK_SETTINGS = """version = 1

[target]
kind = "rollout"
entry = "tests.reapply_targets:desk"

[tools]
lookup_order = "read"
check_policy = "read"
issue_refund = { class = "write", stand_in = "tests.reapply_targets:refund_stand_in" }
"""


def desk_settings(folder: Path, text: str = DESK_SETTINGS, name: str = "break.toml") -> Path:
    """The desk's `break.toml` written into `folder`."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(text, encoding="utf-8")
    return path


def case(*calls: str, ident: str = "k1", **keys: Any) -> dict[str, Any]:
    """A desk case making `calls`, in order, each a tool's name."""
    return {"id": ident, "input": f"Where is order {ident}?", "calls": list(calls), **keys}


def plain(record: Any) -> Any:
    """A record as JSON holds it."""
    return json.loads(json.dumps(record.to_dict()))


def calls_of(record: Any) -> list[tuple[str, int, str | None, bool]]:
    return [(c.tool, c.call, c.change, c.real_ran) for c in record.calls]


def applied_of(record: Any) -> list[tuple[str, bool, int | None]]:
    """Each change of a record as (its name, applied, applied_call)."""
    names = changes().name
    out = []
    for one in record.changes:
        change = changes().Change(surface=one.surface, tool=one.tool, fault=one.fault, call=one.call)
        out.append((names(change), one.applied, one.applied_call))
    return out


# ---------------------------------------------------------------------------
# the system under src/
# ---------------------------------------------------------------------------

SRC_SETTINGS = """version = 1

[target]
kind = "rollout"
entry = "my_app.agent:run"

[tools]
lookup_order = { class = "read", at = "my_app.tools:lookup_order" }
"""

SRC_SETTINGS_BOTH = """version = 1

[target]
kind = "rollout"
entry = "my_app.agent:run"

[tools]
lookup_order = { class = "read", at = "my_app.tools:lookup_order" }
check_stock = { class = "read", at = "my_app.other:check_stock" }
"""

SRC_SETTINGS_WRAP = """version = 1

[target]
kind = "rollout"
entry = "my_app.agent:run"

[tools]
lookup_order = "read"
"""

_TOOLS = '''
"""The system's own tool. With MY_APP_TOOLS set to an address, it asks the tool host there."""
import json
import os
import urllib.request

ASKED = []


def _host(tool, args):
    base = os.environ.get("MY_APP_TOOLS", "")
    if not base.startswith("http://127.0.0.1"):
        return None
    request = urllib.request.Request(base + "/tool", data=json.dumps({"tool": tool, "args": args}).encode(),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=10) as answer:
        return json.loads(answer.read())["result"]


def lookup_order(query):
    ASKED.append(query)
    hosted = _host("lookup_order", {"query": query})
    return hosted if hosted is not None else f"Order {query} shipped on Tuesday."
'''

_TOOLS_AT = _TOOLS

_TOOLS_WRAP = _TOOLS + '''

from poisson_break.apply import wrap

lookup_order = wrap("lookup_order", lookup_order)
'''

_OTHER = '''
"""A second tool, at another place."""
ASKED = []


def check_stock(item):
    ASKED.append(item)
    return f"{item}: 3 in stock."
'''

_CLIENT = '''
"""A fake model client: it is built from a key and a base address, and asks the model at that address when it is a
loopback one, or answers itself."""
import json
import urllib.request


class Client:
    def __init__(self, *, key, base):
        self.key = key
        self.base = base

    def ask(self, text):
        if not str(self.base).startswith("http://127.0.0.1"):
            return f"answer to: {text}"
        request = urllib.request.Request(self.base + "/model", data=json.dumps({"text": text}).encode(),
                                         headers={"Content-Type": "application/json",
                                                  "Authorization": "Bearer " + str(self.key)})
        with urllib.request.urlopen(request, timeout=10) as answer:
            return json.loads(answer.read())["text"]
'''

_AGENT = '''
"""The system's agent: it imports its tools by name and builds its model client when it loads."""
import os

from my_app.client import Client
from my_app.tools import lookup_order
from my_app.other import check_stock
{extra_imports}
CLIENT = Client(key=os.environ["MY_APP_KEY"], base=os.environ["MY_APP_BASE"])
BUILT = {{"key": CLIENT.key, "base": CLIENT.base}}
HANDLES = {handles}


SAW = []


def _look(question):
    try:
        found = lookup_order(question)
    except Exception as wrong:
        if not HANDLES:
            raise
        found = "the lookup failed: " + type(wrong).__name__
    SAW.append(found)
    return found


def run(question, *, stock=False, twice=False):
    first = CLIENT.ask(question)
    found = _look(question)
    if twice:
        found = str(found) + " / " + str(_look(question))
{extra_calls}
    if stock:
        try:
            found += " " + check_stock("parcel")
        except Exception as wrong:
            if not HANDLES:
                raise
            found += " the stock check failed: " + type(wrong).__name__
    return CLIENT.ask(first + " / " + str(found))
'''

_HOLDER = '''
"""Takes the tool into a closure when it loads: no module names what it holds."""
from my_app.tools import lookup_order as _taken


def _make(fn):
    def through(query):
        return fn(query)
    return through


THROUGH = _make(_taken)
del _taken
'''

_FAULTS = '''
"""A fault of the system's own, registered when this module loads."""
from poisson_break.changes import Result, register


class ParcelLost:
    name = "parcel_lost"
    surface = "tool"
    description = "the parcel is reported lost, and the real tool does not run"
    parameters = {}
    real_runs = False

    def apply(self, call, *, real, params, rng):
        return Result(value="Your parcel was lost.")


register(ParcelLost())
'''


def write_src(root: Path, *, held: bool = False, own_fault: bool = False, wrap_line: bool = False,
              handles: bool = True, settings: str | None = None) -> Path:
    """F-src under `root`: `root/src/my_app/` and `root/break.toml`. Hands back `root`."""
    package = root / "src" / "my_app"
    package.mkdir(parents=True, exist_ok=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "tools.py").write_text(_TOOLS_WRAP if wrap_line else _TOOLS_AT, encoding="utf-8")
    (package / "other.py").write_text(_OTHER, encoding="utf-8")
    (package / "client.py").write_text(_CLIENT, encoding="utf-8")
    imports, calls = [], []
    if held:
        (package / "holder.py").write_text(_HOLDER, encoding="utf-8")
        imports.append("from my_app.holder import THROUGH")
        calls.append("    found += \" / \" + str(THROUGH(question))")
    if own_fault:
        (package / "faults.py").write_text(_FAULTS, encoding="utf-8")
        imports.append("import my_app.faults  # noqa: F401")
    (package / "agent.py").write_text(
        _AGENT.format(extra_imports="\n".join(imports), extra_calls="\n".join(calls), handles=handles),
        encoding="utf-8")
    text = settings if settings is not None else (SRC_SETTINGS_WRAP if wrap_line else SRC_SETTINGS)
    (root / "break.toml").write_text(text, encoding="utf-8")
    return root


# The preparation and the target a caller of F-src writes, as source a child runs. `ROOT` is the folder `write_src`
# wrote. `PREPARED` holds, for each call of `prepare`, the modules of `my_app` loaded when it was called.
PREPARE = '''
import os, sys
ROOT = {root!r}
SRC = os.path.join(ROOT, "src")
PREPARED = []


def prepare():
    PREPARED.append(sorted(m for m in sys.modules if m == "my_app" or m.startswith("my_app.")))
    if SRC not in sys.path:
        sys.path.insert(0, SRC)
    os.environ["MY_APP_KEY"] = "placeholder-key"
    os.environ["MY_APP_BASE"] = {base!r}
    import my_app.agent  # noqa: F401


def target(cfg, seed):
    from poisson_prove import Episode
    from my_app import agent
    answer = agent.run(cfg["input"], stock=bool(cfg.get("stock")), twice=bool(cfg.get("twice")))
    return Episode(outcome="resolved", t=0.0, horizon=1.0, meta={{"answer": answer}})
'''


def prepare_source(root: Path, *, base: str = "http://model.invalid") -> str:
    return PREPARE.format(root=str(root), base=base)


# ---------------------------------------------------------------------------
# a child Python
# ---------------------------------------------------------------------------


def child_env(extra: Mapping[str, str] | None = None, *, drop: Sequence[str] = ()) -> dict[str, str]:
    env = guarded_env()
    env["PYTHONPATH"] = os.pathsep.join([str(GUARD), str(REPO)])
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for name in ("MY_APP_KEY", "MY_APP_BASE", "MY_APP_TOOLS", *drop):
        env.pop(name, None)
    env.update(extra or {})
    return env


def child(code: str, *, cwd: Path, env: Mapping[str, str] | None = None, timeout: float = 120) -> Any:
    """Run `code` in a fresh interpreter in `cwd` and hand back its last line of output, read as JSON. A child that
    fails is an assertion error carrying what it said."""
    done = subprocess.run([sys.executable, "-c", textwrap.dedent(code)], capture_output=True, text=True,
                          timeout=timeout, env=dict(env) if env is not None else child_env(), cwd=cwd,
                          stdin=subprocess.DEVNULL)
    assert done.returncode == 0, f"the child failed ({done.returncode}):\n{done.stdout}\n{done.stderr}"
    lines = [line for line in done.stdout.splitlines() if line.strip()]
    assert lines, f"the child printed nothing:\n{done.stderr}"
    return json.loads(lines[-1])


# What a child prints of a refusal, so the parent can read it.
SHOW_REFUSAL = '''
def shown(wrong):
    return {"type": type(wrong).__name__, "value_error": isinstance(wrong, ValueError),
            "reason": getattr(wrong, "reason", None), "text": str(wrong), "tool": getattr(wrong, "tool", None),
            "suggestion": getattr(wrong, "suggestion", None),
            "cause": None if wrong.__cause__ is None else type(wrong.__cause__).__name__}
'''


# ---------------------------------------------------------------------------
# finding files
# ---------------------------------------------------------------------------

LAB_FINDING = '''schema = "poisson_break.finding/1"
number = 3
hunt = "nightly"
condition = "tool:lookup_order#1=timeout"
cases = ["order-status"]
repeats = 12
stage = 2
arm = "nightly-s2-c3"
control_arm = "nightly-s2-control"
rate = 0.75
control_rate = 0.0833333333333333
difference = 0.6666666666666667
lo = 0.31
hi = 0.87
p = 0.0012
adjusted_p = 0.0048
q = 0.05
judged_by = "break"
flagged = []
reference = "nightly-reference"
replay = "poisson-break replay 3 --case order-status"
trace = "poisson-trace fix-check nightly-s2-control nightly-s2-c3"

[kinds]
tool_error = 9

[signals]
errored = 9
slow = 0
looped = 0

[left_out]
'''


def finding_text(*, number: int = 1, hunt: str = "desk", condition: str = "tool:lookup_order#1=timeout",
                 cases: Sequence[str] = ("k1", "k2", "k3"), arm: str | None = None, judged_by: str = "break") -> str:
    """A finding file as Break 0.2.0 writes it: the 24 fields, `schema` first, the three counts as tables at the
    end, a share that is none left out."""
    arm = arm or f"{hunt}-confirm-1"
    listed = ", ".join(json.dumps(c) for c in cases)
    return (f'schema = "poisson_break.finding/1"\n'
            f"number = {number}\n"
            f"hunt = {json.dumps(hunt)}\n"
            f"condition = {json.dumps(condition)}\n"
            f"cases = [{listed}]\n"
            f"repeats = 5\n"
            f"stage = 1\n"
            f"arm = {json.dumps(arm)}\n"
            f'control_arm = "{hunt}-confirm-control"\n'
            f"rate = 0.8\n"
            f"control_rate = 0.1\n"
            f"difference = 0.7\n"
            f"lo = 0.4\n"
            f"hi = 0.9\n"
            f"p = 0.001\n"
            f"adjusted_p = 0.003\n"
            f"q = 0.05\n"
            f"judged_by = {json.dumps(judged_by)}\n"
            f"flagged = []\n"
            f'reference = "{hunt}-reference-1"\n'
            f'replay = "poisson-break replay {number} --hunt {hunt}"\n'
            f'trace = "poisson-trace fix-check {hunt}-confirm-control {arm}"\n'
            f"\n[kinds]\nfailed = 4\n"
            f"\n[signals]\ngave_up = 0\nretry_storm = 0\nover_budget = 0\n"
            f'\n[left_out]\n"not re-run on the old version" = 0\n"not re-run on the new version" = 0\n'
            f'"no outcome on the old version" = 0\n"no outcome on the new version" = 0\n')


def finding_text_0_2_0(**kw: Any) -> str:
    return finding_text(**kw)


def finding_text_0_1_0(**kw: Any) -> str:
    """As 0.1.0 wrote it: the same fields, with the shares that are none left out (0.1.0 left out `lo` and `hi`
    when a design gave no interval)."""
    text = finding_text(**kw)
    return "\n".join(line for line in text.splitlines() if not line.startswith(("lo = ", "hi = "))) + "\n"


# ---------------------------------------------------------------------------
# hunt folders
# ---------------------------------------------------------------------------

Row = tuple[str, int, "str | None"]


def hunt_folder(root: Path, rows: Sequence[Row], *, name: str = "desk", cases: Sequence[str] = ("k1", "k2", "k3"),
                condition: str = "tool:lookup_order#1=timeout", hunt_json: str | None = None) -> Path:
    """A hunt's folder under `root/name`, made by hand: `hunt.json`, `findings/1.toml` and a Prove store whose
    confirm arm holds `rows`, in order. Hands back the finding file's path."""
    from poisson_prove import Episode
    from poisson_prove.store import EpisodeRecord, RunManifest, Store

    rec = records()
    folder = root / name
    (folder / "findings").mkdir(parents=True, exist_ok=True)
    arm = f"{name}-confirm-1"
    about = {"schema": "poisson_break.hunt/1", "name": name, "created": "2026-12-01T10:00:00+00:00",
             "settings": {}, "cases": list(cases), "stages": ["confirm"], "arms": {arm: {"stage": "confirm"}}}
    (folder / "hunt.json").write_text(hunt_json if hunt_json is not None else json.dumps(about, indent=2) + "\n",
                                      encoding="utf-8")
    path = folder / "findings" / "1.toml"
    path.write_text(finding_text(hunt=name, condition=condition, cases=cases, arm=arm), encoding="utf-8")

    store = Store(folder / "store")
    store.create_run(RunManifest(run_id=arm, target_id="tests.reapply_targets:desk", t_unit="seconds",
                                 run_salt="salt", axis_types={"case": "str"}, backend="poisson-break",
                                 environment={"hunt": name, "stage": "confirm"}))
    parsed = changes().parse(condition)
    kept = []
    counts: dict[str, int] = {}
    for ident, seed, outcome in rows:
        counts[ident] = counts.get(ident, 0) + 1
        failed = outcome == "failed"
        record = rec.RunRecord(
            hunt=name, stage="confirm", arm=arm, case=ident,
            condition=rec.Condition(name=condition, changes=tuple(
                rec.Applied(surface=c.surface, tool=c.tool, fault=c.fault, call=c.call, applied=True, applied_call=1)
                for c in parsed.changes)),
            failure=rec.Failure(kind="failed" if failed else None,
                                signals=rec.Signals(gave_up=0, retry_storm=0, over_budget=0)),
            selection=rec.Selection(strategy="confirm", probability=1.0),
            calls=(rec.Call(tool="lookup_order", call=1, change=condition, real_ran=False),),
            judged_by="break", target_outcome="done")
        meta = {rec.META_KEY: record.to_dict(), "case_id": ident}
        config = {"case": ident}
        if outcome is None:
            kept.append(EpisodeRecord.errored(run_id=arm, config=config, seed=seed,
                                              replicate_index=counts[ident] - 1, error="not counted",
                                              wall_time=0.1, backend_meta={}, meta=meta))
        else:
            kept.append(EpisodeRecord.from_episode(Episode(outcome=outcome, t=0.1, horizon=120.0, meta=meta),
                                                   run_id=arm, config=config, seed=seed,
                                                   replicate_index=counts[ident] - 1, wall_time=0.1))
    if kept:
        store.append(arm, kept)
    return path


def snapshot(folder: Path) -> dict[str, bytes]:
    """Every file under `folder`, by its path, with its bytes."""
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}
