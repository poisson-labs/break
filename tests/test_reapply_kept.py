"""What the re-apply module keeps as it was, what the wheel still requires, and what the pages say of it.

Invariants held here:
- BK18.26  `replay --finding x` is a wrong command line, exit 2; a finding file this version writes equals 0.2.0's,
           byte for byte, for the same finding; every name of every module's `__all__` at 0.2.0 is still there.
- BK18.27  The wheel's `Requires-Dist` is 0.2.0's five lines; the re-apply tests need no Trace (they run where Trace is
           not installed, and at the floors, in CI's floor lane).
- BK18.28  `docs/reference.md` has a section for the module with the two signatures, the thirteen reasons and the
           sentence naming `poisson_break.reapplied/1` stable; `docs/findings.md` says in prose, with no fenced block,
           how a finding is run inside another runner; the changelog's next entry names the module; the lines these
           pages gain hold no word Break may not say; no changed page names the lab's package or variables.
"""

from __future__ import annotations

import importlib
import re
import subprocess
import sys
import zipfile
from email.parser import Parser
from pathlib import Path

import pytest

from tests.confirm_support import LEFT_OUT, PLANTED, open_scenario
from tests.conftest import REPO, run_command
from tests.reapply_support import REASONS, confirm_module
from tests.test_release_words import hits

# Every module's public names at 0.2.0.
NAMES_0_2_0 = {
    "poisson_break._pretty": ["Bar", "listing", "menu", "problem", "question", "result"],
    "poisson_break.apply": ["Session", "wrap", "ToolFailure", "ToolRefused", "RunOutOfTime", "ToolInfo", "RunResult",
                            "Seen", "Applied", "InstrumentError", "wrapped_while", "wrap_at_load", "Reached", "Held"],
    "poisson_break.changes": ["FAULT_INTERFACE_VERSION", "Fault", "Change", "Condition", "CallContext", "Result",
                              "ToolError", "Entry", "CATALOG", "ChangeError", "NeedsAdapter", "UnknownFault",
                              "InstrumentError", "parse", "name", "applies", "register", "check_capabilities",
                              "check_registered", "run_fault", "marker", "typos", "reordered", "padded", "cut_short",
                              "variant", "repeats", "interrupts", "goes_quiet", "presses"],
    "poisson_break.checks": ["watch", "FinishedRun", "judge", "Verdict", "signals", "CHECKS", "SIGNALS", "RunView",
                             "CHECK_INTERFACE_VERSION"],
    "poisson_break.cli": ["main", "build_parser", "version_line"],
    "poisson_break.confirm": ["TRACE_VERSION", "ConfirmError", "write_candidates", "read_candidates", "design",
                              "Design", "confirm", "finished_stage", "Confirmation", "read_stages", "Stage", "Tested",
                              "Finding", "write_finding", "read_finding", "read_findings", "reference", "replay",
                              "Replayed", "recheck", "Rechecked", "ask_trace", "trace_installed"],
    "poisson_break.hunt": ["Hunt", "open_hunt", "latest_hunt", "run_arm", "run_search", "control", "ControlSummary",
                           "Budget", "RunRow", "run_once", "HuntStopped", "HuntError", "Target", "RolloutTarget",
                           "WAYS_IN", "way_in_can", "check_vary", "load_target", "Limits", "ToolInfo", "RunResult",
                           "TARGET_INTERFACE_VERSION"],
    "poisson_break.interfaces": ["FAULT_INTERFACE_VERSION", "TARGET_INTERFACE_VERSION", "STRATEGY_INTERFACE_VERSION",
                                 "CHECK_INTERFACE_VERSION", "Fault", "Capabilities", "Target", "Strategy", "Check"],
    "poisson_break.look": ["EXIT", "Line", "Plan", "Progress", "Refused", "Result", "Row", "Stopped", "Table", "Usage",
                           "as_json", "ask", "command", "err", "error", "errors_log_path", "fmt_count", "fmt_dollars",
                           "fmt_duration", "fmt_hash", "fmt_p", "fmt_rate", "fmt_time", "mode_for", "note", "out",
                           "render", "run", "show", "word"],
    "poisson_break.records": ["META_KEY", "SCHEMA", "STAGES", "KINDS", "OWN_PREFIX", "SIGNALS", "SURFACES",
                              "JUDGED_BY", "RecordError", "Applied", "Condition", "Signals", "Failure", "Selection",
                              "Call", "RunRecord"],
    "poisson_break.search": ["STRATEGY_INTERFACE_VERSION", "Strategy", "SearchError", "Proposal", "SeenRun",
                             "LogEntry", "Allowed", "allowed", "Seen", "Stage", "search_stage", "read_log",
                             "cases_for", "Screen", "Random", "load_strategy", "score", "shrink", "Count", "Coverage",
                             "coverage"],
    "poisson_break.settings": ["SCHEMA_VERSION", "Settings", "TargetTable", "ToolLine", "FailsTable", "VaryTable",
                               "EnvSetting", "SearchTable", "ConfirmTable", "LimitsTable", "OutputTable",
                               "SettingsError", "load", "loads", "dump", "read_cases", "INIT_FLAGS",
                               "settings_from_init_args", "equivalent_init_command", "install_command",
                               "way_in_installed", "HuntPlan", "ConfirmPlan", "plan_hunt", "plan_confirm"],
    "poisson_break": ["__version__"],
}

# What 0.2.0's `write_finding` writes for `_finding()`, byte for byte.
WRITTEN_0_2_0 = (
    'schema = "poisson_break.finding/1"\nnumber = 1\nhunt = "planted"\ncondition = "tool:lookup_order#1=error"\n'
    'cases = ["k1", "k2"]\nrepeats = 5\nstage = 1\narm = "planted-confirm-1"\ncontrol_arm = "planted-confirm-control"\n'
    "rate = 0.8\ncontrol_rate = 0.1\ndifference = 0.7\np = 0.001\nadjusted_p = 0.002\nq = 0.05\n"
    'judged_by = "break"\nflagged = ["k2"]\nreference = "planted-reference-1"\n'
    'replay = "poisson-break replay 1 --hunt planted"\n'
    'trace = "poisson-trace fix-check planted-confirm-control planted-confirm-1 --store x"\n\n'
    "[kinds]\nfailed = 4\n\n[signals]\ngave_up = 1\nretry_storm = 0\nover_budget = 0\n\n"
    '[left_out]\n"not re-run on the old version" = 0\n"not re-run on the new version" = 0\n'
    '"no outcome on the old version" = 0\n"no outcome on the new version" = 0\n'
)

REQUIRES_0_2_0 = [
    "poisson-prove>=0.4.0",
    "poisson-trace>=0.1.0; python_version < '3.14'",
    "rich>=14.2.0",
    "questionary>=2.1.1",
    "prompt_toolkit>=3.0.53",
]


# ---------------------------------------------------------------------------
# BK18.26
# ---------------------------------------------------------------------------


def test_bk18_26_replay_has_no_finding_option() -> None:
    ran = run_command(["replay", "--finding", "x"])
    assert ran.exit == 2
    assert ran.stderr.strip()


def _finding() -> object:
    return confirm_module().Finding(
        number=1, hunt="planted", condition="tool:lookup_order#1=error", cases=("k1", "k2"), repeats=5, stage=1,
        arm="planted-confirm-1", control_arm="planted-confirm-control", rate=0.8, control_rate=0.1, difference=0.7,
        lo=None, hi=None, p=0.001, adjusted_p=0.002, q=0.05, kinds={"failed": 4},
        signals={"gave_up": 1, "retry_storm": 0, "over_budget": 0}, judged_by="break", flagged=("k2",),
        left_out={k: 0 for k in LEFT_OUT}, reference="planted-reference-1",
        replay="poisson-break replay 1 --hunt planted",
        trace="poisson-trace fix-check planted-confirm-control planted-confirm-1 --store x")


def test_bk18_26_a_finding_file_is_written_byte_for_byte_as_0_2_0_wrote_it(tmp_path: Path) -> None:
    h = open_scenario(tmp_path / "hunts", PLANTED)
    path = Path(confirm_module().write_finding(h, _finding()))
    assert path.read_bytes() == WRITTEN_0_2_0.encode()


@pytest.mark.parametrize("module", sorted(NAMES_0_2_0))
def test_bk18_26_every_public_name_of_0_2_0_is_still_there(module: str) -> None:
    loaded = importlib.import_module(module)
    have = set(getattr(loaded, "__all__", ()))
    assert [name for name in NAMES_0_2_0[module] if name not in have] == []
    for name in NAMES_0_2_0[module]:
        assert hasattr(loaded, name), (module, name)


# ---------------------------------------------------------------------------
# BK18.27
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def wheel(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("wheel")
    done = subprocess.run([sys.executable, "-m", "hatchling", "build", "-t", "wheel", "-d", str(out)], cwd=REPO,
                          capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr
    (built,) = out.glob("*.whl")
    return built


def test_bk18_27_the_wheel_requires_what_0_2_0_required(wheel: Path) -> None:
    with zipfile.ZipFile(wheel) as archive:
        name = next(n for n in archive.namelist() if n.endswith(".dist-info/METADATA"))
        meta = Parser().parsestr(archive.read(name).decode())
    requires = [r for r in meta.get_all("Requires-Dist") or [] if "extra ==" not in r]
    def norm(line: str) -> str:
        name, rest = re.match(r"([A-Za-z0-9_.-]+)(.*)", line).groups()  # type: ignore[union-attr]
        return re.sub(r"[-_.]+", "-", name).lower() + rest.replace('"', "'").replace(" ;", ";")

    assert sorted(norm(r) for r in requires) == sorted(norm(r) for r in REQUIRES_0_2_0)
    assert len(requires) == 5


def test_bk18_27_the_reapply_tests_need_no_trace() -> None:
    files = sorted((REPO / "tests").glob("test_reapply_*.py")) + sorted((REPO / "tests").glob("reapply_*.py"))
    files.append(REPO / "tests" / "test_finding_unknown_keys.py")
    assert len(files) >= 10
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"^\s*(import|from)\s+poisson_trace\b", text, re.M), path
    source = (REPO / "src" / "poisson_break" / "reapply.py").read_text(encoding="utf-8")
    assert "poisson_trace" not in source


# ---------------------------------------------------------------------------
# BK18.28
# ---------------------------------------------------------------------------

DOCS = REPO / "docs"


def _section(text: str, heading: str) -> str:
    """The section under the heading that starts with `heading`, to the next heading of the same or a higher level."""
    lines = text.split("\n")
    for place, line in enumerate(lines):
        mark = re.match(r"(#+) ", line)
        if mark and line[len(mark.group(1)) + 1:].startswith(heading):
            level = len(mark.group(1))
            out = []
            for later in lines[place + 1:]:
                other = re.match(r"(#+) ", later)
                if other and len(other.group(1)) <= level:
                    break
                out.append(later)
            return "\n".join(out)
    raise AssertionError(f"no section {heading!r}")


def _headings(text: str) -> list[str]:
    return [re.sub(r"^#+ ", "", line) for line in text.split("\n") if re.match(r"#+ ", line)]


def _changelog_entry_for_0_3_0() -> str:
    """The changelog's section for 0.3.0, the release that carries the module."""
    text = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    sections = re.split(r"(?m)^## ", text)[1:]
    assert sections, "the changelog has no section"
    mine = [section for section in sections if re.match(r"0\.3\.0\b", section)]
    assert len(mine) == 1, "the changelog has no section for 0.3.0"
    return mine[0]


def test_bk18_28_the_reference_has_a_section_for_the_module_after_confirming_findings() -> None:
    text = (DOCS / "reference.md").read_text(encoding="utf-8")
    heads = _headings(text)
    mine = next(i for i, h in enumerate(heads) if h.startswith("Re-applying a condition around one run"))
    confirming = next(i for i, h in enumerate(heads) if h.startswith("Confirming findings"))
    assert mine > confirming
    section = _section(text, "Re-applying a condition around one run")
    flat = re.sub(r"\s+", " ", section)
    assert "poisson_break.reapply" in flat
    assert re.search(r"conditioned\(target, condition, \*", flat)
    assert re.search(r"chosen\(finding, \*, case", flat)
    for argument in ("settings", "hunt", "case", "prepare"):
        assert argument in flat, argument
    for reason in REASONS:
        assert f"`{reason}`" in section or reason in flat, reason
    assert any("poisson_break.reapplied/1" in p and "stable" in p for p in re.split(r"\n\s*\n", section))
    assert "```python" in section
    assert hits(section) == []


def test_bk18_28_the_findings_page_says_in_prose_how_a_finding_is_run_inside_another_runner() -> None:
    text = (DOCS / "findings.md").read_text(encoding="utf-8")
    part = _section(text, "Running a finding inside another runner")
    assert "```" not in part
    assert "chosen" in part and "conditioned" in part
    assert "seed" in part
    assert "reference" in part
    assert hits(part) == []


def test_bk18_28_the_changelog_s_next_entry_names_the_module() -> None:
    entry = _changelog_entry_for_0_3_0()
    assert "poisson_break.reapply" in entry
    assert hits(entry) == []


def test_bk18_28_the_rollout_page_and_the_package_say_a_word_of_it() -> None:
    page = (DOCS / "ways-in" / "rollout.md").read_text(encoding="utf-8")
    assert "conditioned" in page
    import poisson_break

    assert "poisson_break.reapply" in (poisson_break.__doc__ or "")


def test_bk18_28_no_changed_page_names_the_lab() -> None:
    import poisson_break

    texts = [(DOCS / "reference.md").read_text(encoding="utf-8"), (DOCS / "findings.md").read_text(encoding="utf-8"),
             (DOCS / "ways-in" / "rollout.md").read_text(encoding="utf-8"),
             (REPO / "CHANGELOG.md").read_text(encoding="utf-8"), poisson_break.__doc__ or ""]
    for text in texts:
        assert "poisson_labs" not in text and "POISSON_LABS" not in text
