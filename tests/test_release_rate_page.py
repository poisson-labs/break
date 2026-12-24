"""The page on measuring a rate (`docs/rate.md`) is what the command does, and the README leads to it.

The page's commands run as the other pages' do (`tests/test_release_transcripts.py`): from the wheel, installed in a
fresh environment outside the checkout, in the page's order, in one shell, in a fresh empty folder, with no terminal, no
key and the network guard on. This page also writes a file, the mix, and it is written where it stands in the page. Every
block of output the page shows is all that its command printed, byte for byte."""

from __future__ import annotations

import os
import re
import shlex
import subprocess
from pathlib import Path

import pytest

from poisson_break import distribution
from poisson_break.hunt import RolloutTarget
from poisson_break.search import allowed
from tests import release_docs as docs
from tests.conftest import REPO, guarded_env, run_command
from tests.look_support import VERDICT_LINE
from tests.test_release_transcripts import OUTPUT, PROBE, body, installed  # noqa: F401
from tests.test_release_words import hits

PAGE = "docs/rate.md"
TEXT = (REPO / PAGE).read_text(encoding="utf-8")
BLOCKS = docs.blocks(TEXT, PAGE)
SHOWN = [block for block in BLOCKS if block.info in OUTPUT]


@pytest.fixture(scope="module")
def printed(installed: Path, tmp_path_factory: pytest.TempPathFactory) -> dict[str, list[str]]:  # noqa: F811
    """What each command of the page printed, both streams in the order written: a list for each command, in order."""
    work = tmp_path_factory.mktemp("page")
    folder, home, out = work / "folder", work / "home", work / "out"
    for made in (folder, home, out):
        made.mkdir()
    script, commands = ["set -u"], []
    for block in BLOCKS:
        if docs.file_name(block) is not None:
            script.append(f"cat >{docs.file_name(block)} <<'{docs.FILE_END}'\n{body(block)}{docs.FILE_END}")
        elif block.info == "sh":
            for command in docs.commands_of(block):
                log = shlex.quote(str(out / str(command.line)))
                script += [f"{{\n{command.command}\n}} >{log}.output 2>&1", f"echo $? >{log}.exit"]
                commands.append(command)
    env = guarded_env()
    env.update(PYTHONPATH=str(PROBE), HOME=str(home), BREAK_TEST_NETWORK_LOG=str(work / "network.log"),
               PATH=os.pathsep.join([str(installed), env.get("PATH", "")]))
    done = subprocess.run(["sh", "-c", "\n".join(script)], cwd=folder, env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, (done.stdout, done.stderr)
    found: dict[str, list[str]] = {}
    for command in commands:
        output = (out / f"{command.line}.output").read_bytes().decode("utf-8")
        code = int((out / f"{command.line}.exit").read_text(encoding="utf-8"))
        assert code == docs.exit_of(command), (command, output)
        assert str(REPO) not in output
        found.setdefault(command.command, []).append(output)
    assert not (work / "network.log").exists(), "a connection was attempted"
    return found


def test_every_block_of_output_is_what_the_command_above_it_printed(printed: dict[str, list[str]]) -> None:
    left = {command: list(outputs) for command, outputs in printed.items()}
    shown = 0
    for before, block in zip(BLOCKS, BLOCKS[1:], strict=False):
        if block.info in OUTPUT:
            (command,) = docs.commands_of(before)
            assert body(block) == left[command.command].pop(0), f"{PAGE}:{block.fence_line}: `{command.command}`"
            shown += 1
    assert shown == len(SHOWN) == 3


def test_the_page_quotes_the_result_s_own_words() -> None:
    """Each phrase the page explains is one the command prints: the forms of the sentence, held by their own tests."""
    result = [line for block in SHOWN for line in block.lines if VERDICT_LINE.match(line)]
    assert [line.split("  ")[0] for line in result] == ["plan", "measured", "measured", "plan", "measured"]
    printed = "\n".join(distribution.sentence(distribution.statement(failed, counted, 200 - counted, 200),
                                              distribution.default(ALLOWED), cases=3)
                        for failed, counted in ((2, 200), (198, 200), (14, 197)))
    for phrase in ("at most 3.6%, the top of the 95% range", "at least 96.4%, the bottom of the 95% range",
                   "3 of 200 not counted"):
        assert phrase in TEXT and phrase in printed


def test_the_readme_leads_to_the_page() -> None:
    assert f"https://github.com/poisson-labs/break/blob/main/{PAGE}" in (REPO / "README.md").read_text(encoding="utf-8")


ALLOWED = allowed(vary={"tools": ["error", "timeout", "lost_reply"], "inputs": ["typos"], "max_call": 3},
                  tools={"lookup_order": "read", "issue_refund": {"class": "write", "repeatable": True}},
                  capabilities=RolloutTarget(lambda cfg, seed: None, tools=[]).capabilities())


def test_the_mix_file_in_the_reference_is_one_the_command_reads(tmp_path: Path) -> None:
    text = (REPO / "docs" / "reference.md").read_text(encoding="utf-8")
    (block,) = [b for b in docs.blocks(text, "docs/reference.md")
                if b.language == "toml" and any("poisson_break.distribution/1" in line for line in b.lines)]
    (tmp_path / "mix.toml").write_text(body(block), encoding="utf-8")
    document = distribution.load(tmp_path / "mix.toml", allowed=ALLOWED)
    assert document["name"] == "checkout traffic, November" and len(document["entries"]) == 5


@pytest.mark.parametrize("page", ["README.md", PAGE, "docs/reference.md", "docs/claims.md", "CHANGELOG.md"])
def test_no_page_says_how_often_the_range_is_right_but_as_it_was_measured(page: str) -> None:
    """A 95% range is named by its method. It is not true 95 times in 100, and no page says it is."""
    text = " ".join((REPO / page).read_text(encoding="utf-8").split())
    assert not re.search(r"(?i)true 95|95% of the time|95 times in|19 times in 20|95% (sure|confident|certain)", text)
    for said in re.finditer(r"92\.8%", text):
        assert text[said.start() - 9:].startswith("at least 92.8%, at the worst true rate, for every size we checked")


def test_the_verb_s_help_says_no_banned_word(tmp_path: Path) -> None:
    ran = run_command(["rate", "--help"], cwd=tmp_path)
    assert ran.exit == 0, ran.stderr
    assert hits(ran.stdout + ran.stderr) == []
