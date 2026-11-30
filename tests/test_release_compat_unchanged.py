"""What Prove and Trace as floors must leave as it was.

Invariant held here (Break — Plan, release compatibility):
- BK17.17  Everything else is as it was: no public name is removed from any module; the confirm module's refusal
           reasons, the schema it reads from Trace and the command's exit codes are what they were; and the probe is
           the same call of Trace's command on two runs of one row each, `ok` then `failed`. Every other test of the
           suite holding as it is, but for those the release changes, is CI's to show.

The names are those of version 0.1.1, written out here so that a name taken away fails by name.
"""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

from tests.confirm_support import PLANTED, calls, confirm_module, ready, stand_in

#: Each module's `__all__` in version 0.1.1.
PUBLIC: dict[str, tuple[str, ...]] = {
    "apply": ("Applied", "Held", "InstrumentError", "Reached", "RunOutOfTime", "RunResult", "Seen", "Session",
              "ToolFailure", "ToolInfo", "ToolRefused", "wrap", "wrap_at_load", "wrapped_while"),
    "changes": ("CATALOG", "CallContext", "Change", "ChangeError", "Condition", "Entry", "FAULT_INTERFACE_VERSION",
                "Fault", "InstrumentError", "NeedsAdapter", "Result", "ToolError", "UnknownFault", "applies",
                "check_capabilities", "check_registered", "cut_short", "goes_quiet", "interrupts", "marker", "name",
                "padded", "parse", "presses", "register", "reordered", "repeats", "run_fault", "typos", "variant"),
    "checks": ("CHECKS", "CHECK_INTERFACE_VERSION", "FinishedRun", "RunView", "SIGNALS", "Verdict", "judge",
               "signals", "watch"),
    "cli": ("build_parser", "main", "version_line"),
    "confirm": ("ConfirmError", "Confirmation", "Design", "Finding", "Rechecked", "Replayed", "Stage",
                "TRACE_VERSION", "Tested", "ask_trace", "confirm", "design", "finished_stage", "read_candidates",
                "read_finding", "read_findings", "read_stages", "recheck", "reference", "replay", "write_candidates",
                "write_finding"),
    "hunt": ("Budget", "ControlSummary", "Hunt", "HuntError", "HuntStopped", "Limits", "RolloutTarget", "RunResult",
             "RunRow", "TARGET_INTERFACE_VERSION", "Target", "ToolInfo", "WAYS_IN", "check_vary", "control",
             "latest_hunt", "load_target", "open_hunt", "run_arm", "run_once", "run_search", "way_in_can"),
    "interfaces": ("CHECK_INTERFACE_VERSION", "Capabilities", "Check", "FAULT_INTERFACE_VERSION", "Fault",
                   "STRATEGY_INTERFACE_VERSION", "Strategy", "TARGET_INTERFACE_VERSION", "Target"),
    "look": ("EXIT", "Line", "Plan", "Progress", "Refused", "Result", "Row", "Stopped", "Table", "Usage", "as_json",
             "ask", "command", "err", "error", "errors_log_path", "fmt_count", "fmt_dollars", "fmt_duration",
             "fmt_hash", "fmt_p", "fmt_rate", "fmt_time", "mode_for", "note", "out", "render", "run", "show", "word"),
    "records": ("Applied", "Call", "Condition", "Failure", "JUDGED_BY", "KINDS", "META_KEY", "OWN_PREFIX",
                "RecordError", "RunRecord", "SCHEMA", "SIGNALS", "STAGES", "SURFACES", "Selection", "Signals"),
    "search": ("Allowed", "Count", "Coverage", "LogEntry", "Proposal", "Random", "STRATEGY_INTERFACE_VERSION",
               "Screen", "SearchError", "Seen", "SeenRun", "Stage", "Strategy", "allowed", "cases_for", "coverage",
               "load_strategy", "read_log", "score", "search_stage", "shrink"),
    "settings": ("ConfirmPlan", "ConfirmTable", "EnvSetting", "FailsTable", "HuntPlan", "INIT_FLAGS", "LimitsTable",
                 "OutputTable", "SCHEMA_VERSION", "SearchTable", "Settings", "SettingsError", "TargetTable",
                 "ToolLine", "VaryTable", "dump", "equivalent_init_command", "install_command", "load", "loads",
                 "plan_confirm", "plan_hunt", "read_cases", "settings_from_init_args", "way_in_installed"),
}
REASONS = ("trace missing", "trace version", "trace schema", "trace answer", "no candidates", "no control",
           "nothing to ask again", "unfinished", "unknown finding")
EXITS = {"EXIT_DONE": 0, "EXIT_USAGE": 2, "EXIT_STOPPED": 3, "EXIT_CHECK": 4, "EXIT_INTERRUPTED": 130}


@pytest.mark.parametrize("module", sorted(PUBLIC))
def test_no_public_name_is_taken_away(module: str) -> None:
    loaded = importlib.import_module(f"poisson_break.{module}")
    gone = [name for name in PUBLIC[module] if name not in loaded.__all__ or not hasattr(loaded, name)]
    assert gone == []


def test_the_refusal_reasons_and_the_schema_read_are_as_they_were() -> None:
    module = confirm_module()
    assert module.REASONS == REASONS
    assert module.FIX_CHECK_SCHEMA == "poisson-trace.fix-check/2"


def test_the_exit_codes_are_as_they_were() -> None:
    cli = importlib.import_module("poisson_break.cli")
    assert {name: getattr(cli, name) for name in EXITS} == EXITS


def test_the_probe_is_the_same_call_on_two_runs_of_one_row(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`--version`, then `fix-check` on Break's own two-run store in a temporary folder, with the flags of every call,
    and Trace's answer read as a `poisson-trace.fix-check/2` document."""
    log = stand_in(monkeypatch, tmp_path)
    h = ready(tmp_path / "hunts", PLANTED)
    confirm_module().confirm(h)
    first, probe = calls(log)[:2]
    assert first["argv"] == ["--version"]
    assert probe["probe"] is True
    words = probe["argv"]
    assert words[0] == "fix-check" and len(words) == 12, words
    flags = {words[i]: words[i + 1] for i in range(3, len(words) - 1) if words[i].startswith("--")}
    assert flags["--inputs"] == "all" and flags["--event"] == "failed" and "--json" in words
    assert float(flags["--max-mde"]) == h.settings.confirm.max_difference
    store = Path(flags["--store"])
    assert Path(h.folder).resolve() not in store.resolve().parents
    assert not store.exists(), "the probe's store outlived the check"
