"""The `[rate]` table: what it takes, what a file with none reads and prints as, and what `doctor` says of it.

- BD.31  `draws` is from 50 to 1,000,000; `doctor` says nothing of a mix unless one is asked for, and is `not ready` on a
  bad one
- BD.37  the settings file `init` writes holds no table an older Break would refuse, unless a rate is asked for
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

from tests.commands_support import cli, detail, json_document, nexts, result_of, verdict
from tests.look_support import strip
from tests.rate_support import measured, project, rate, rows, settings, write_mix
from tests.settings_support import SAMPLE, doc, refused_at, settings as module

MODULE_NAME = "my_app.agents:refund_agent"
#: What `doctor` prints on this project with no rate asked for, as the last release prints it.
READY = """\
ready  tests.rate_targets:desk loads, with 2 tools and 2 cases
  tools    lookup_order, check_policy
  reached  lookup_order  by a wrap line in your code
           check_policy  by a wrap line in your code
next: poisson-break hunt
"""


@pytest.mark.parametrize("value", ["49", "1000001", "0", "-50", "200.0", '"200"', "true"])
def test_bd31_draws_out_of_range_or_not_a_whole_number_are_refused(value: str) -> None:
    """BD.31. The refusal names the key and its line."""
    refused_at(doc(rate=f"draws = {value}"), "rate.draws", f"draws = {value}")


@pytest.mark.parametrize("value", ["50", "200", "1000000"])
def test_bd31_draws_in_range_are_read_and_written_back(value: str) -> None:
    """BD.31, its two ends."""
    s = module()
    read = s.loads(doc(rate=f"draws = {value}"))
    assert tomllib.loads(s.dump(read))["rate"] == {"draws": int(value)}
    assert s.loads(s.dump(read)) == read


@pytest.mark.parametrize("line, key", [("mix = 3", "rate.mix"), ('mix = ""', "rate.mix"), ('mixx = "a"', "rate.mixx")])
def test_bd37_a_mix_that_is_no_path_and_an_unknown_key_are_refused(line: str, key: str) -> None:
    refused_at(doc(rate=line), key, line)


def test_bd37_a_file_that_asks_for_no_rate_holds_no_rate_table() -> None:
    """BD.37. The table is written commented out, with both keys, so an older Break still reads the file. What a rate
    then uses is not written as if it had been asked for."""
    s = module()
    for text in (doc(), SAMPLE, doc(rate="")):
        written = s.dump(s.loads(text))
        assert "rate" not in tomllib.loads(written)
        found = re.search(r'^# \[rate\]\n# mix = "[^"\n]+".*\n# draws = 200\b.*$', written, re.M)
        assert found is not None, written
        live = written.replace(found.group(0), found.group(0).replace("# [", "[").replace("\n# ", "\n"))
        assert set(tomllib.loads(live)["rate"]) == {"mix", "draws"}, "the lines read once the marks are taken off"


@pytest.mark.parametrize("lines, held", [('mix = "traffic.toml"', {"mix": "traffic.toml"}), ("draws = 500", {"draws": 500}),
                                         ('mix = "traffic.toml"\ndraws = 500', {"mix": "traffic.toml", "draws": 500})])
def test_bd31_a_rate_asked_for_is_written_and_carried_by_the_flags(lines: str, held: dict[str, object]) -> None:
    """The table is live when a key in it is set, the key not set stays commented out, and `init` takes both."""
    s = module()
    read = s.loads(doc(rate=lines))
    assert tomllib.loads(s.dump(read))["rate"] == held
    assert "\n[rate]\n" in s.dump(read)
    flags = ["--kind", "rollout", "--entry", MODULE_NAME, "--cases", "cases.jsonl", "--tool",
             'lookup_order = "read"']
    if "mix" in held:
        flags += ["--mix", "traffic.toml"]
    if "draws" in held:
        flags += ["--draws", "500"]
    assert s.settings_from_init_args(flags) == read


def test_bd37_init_writes_a_file_an_older_break_reads(tmp_path: Path) -> None:
    """BD.37. `init` with no rate asked for leaves the table commented out; with one, it writes it."""
    p = project(tmp_path)
    p.settings.unlink()
    words = ["init", "--yes", "--force", "--entry", "tests.rate_targets:desk", "--cases", "cases.jsonl"]
    assert cli(p, *words).exit == 0
    text = p.settings.read_text(encoding="utf-8")
    assert "rate" not in tomllib.loads(text) and "\n# [rate]\n" in text
    assert cli(p, *words, "--mix", "mix.toml", "--draws", "60").exit == 0
    assert tomllib.loads(p.settings.read_text(encoding="utf-8"))["rate"] == {"mix": "mix.toml", "draws": 60}
    assert {"--mix", "--draws"} <= set(strip(cli(p, "init", "--help").out).split())


def test_bd31_doctor_says_what_it_said_where_no_rate_is_asked_for(tmp_path: Path) -> None:
    """BD.31. Byte for byte."""
    p = project(tmp_path)
    p.write(settings(mix=None, draws=None))
    ran = cli(p, "doctor")
    assert (ran.exit, ran.out) == (0, READY)


@pytest.mark.parametrize("asked, row", [
    ({"mix": "mix.toml", "draws": None}, 'mix.toml, 3 conditions, "no change" 60.0%'),
    ({"mix": None, "draws": 50}, "Break's own: equal weights on 6 single changes, no \"no change\". A stress mix, not "
                                 "your traffic"),
], ids=["a mix", "only the draws"])
def test_bd31_doctor_shows_the_mix_where_a_rate_is_asked_for(tmp_path: Path, asked: dict[str, object], row: str) -> None:
    """BD.31. One line more, the plan's own `mix` row, and nothing else moved."""
    p = project(tmp_path)
    p.write(settings(**asked))  # type: ignore[arg-type]
    ran = cli(p, "doctor")
    assert ran.exit == 0
    lines, before = ran.out.splitlines(), READY.splitlines()
    added = [line for line in lines if line not in before]
    assert [" ".join(line.split()) for line in added] == [f"mix {row}"]
    assert added[0] in detail(result_of(ran, "ready")) and [line for line in lines if line not in added] == before


def test_bd31_doctor_is_not_ready_on_a_bad_mix(tmp_path: Path) -> None:
    """BD.31. Exit 4, and `rate` refuses the same file with exit 1, in the same words."""
    p = project(tmp_path)
    write_mix(p, {"no change": "1", "tool:send_email#1=error": "1"})
    ran = cli(p, "doctor")
    assert ran.exit == 4 and verdict(ran)[0] == "not ready", ran
    assert "send_email" in verdict(ran)[1]
    assert "send_email" in rate(p, "--yes").err


def test_bd31_a_mix_is_found_beside_the_settings_file(tmp_path: Path) -> None:
    """The path is the settings file's own way of writing one: relative to `break.toml`."""
    p = project(tmp_path)
    (p.folder / "mixes").mkdir()
    write_mix(p, {"no change": "1"}, file="mixes/quiet.toml")
    p.write(settings(mix="mixes/quiet.toml"))
    held = json_document(measured(p, "--yes", "--json"))
    assert held["distribution"]["no_change"] == "1/1" and held["distribution"]["file"] == "mixes/quiet.toml"
    assert {one["condition"] for one in rows(p)} == {""} and nexts(rate(p)) == ["poisson-break hunt"]


# ---------------------------------------------------------------------------
# `--mix none`, and where a mix is looked for
# ---------------------------------------------------------------------------


INIT_FLAGS = ["--kind", "rollout", "--entry", MODULE_NAME, "--cases", "cases.jsonl", "--tool", 'lookup_order = "read"']


@pytest.mark.parametrize("word", ["none", "NONE", " none "])
def test_init_takes_mix_none_as_breaks_own_mix(word: str) -> None:
    """As its help says: `none` is no file, the same as leaving the flag out."""
    s = module()
    assert s.settings_from_init_args([*INIT_FLAGS, "--mix", word]) == s.settings_from_init_args(INIT_FLAGS)
    asked = s.settings_from_init_args([*INIT_FLAGS, "--mix", word, "--draws", "500"])
    assert (asked.rate.mix, asked.rate.draws) == (None, 500)
    with pytest.raises(s.SettingsError, match="--mix is given twice"):
        s.settings_from_init_args([*INIT_FLAGS, "--mix", word, "--mix", "mix.toml"])


def test_a_mix_file_named_none_is_carried_by_the_flags_as_a_file() -> None:
    """A file may be called `none`. The command that writes these settings back says so in a way that reads as the
    file, not as no mix."""
    import shlex

    s = module()
    read = s.loads(doc(rate='mix = "none"'))
    assert read.rate.mix == "none"
    words = shlex.split(s.equivalent_init_command(read, prog="poisson-break"))
    assert s.settings_from_init_args(words[2:]) == read


def test_init_with_mix_none_writes_no_mix_and_doctor_looks_for_no_file(tmp_path: Path) -> None:
    p = project(tmp_path)
    p.settings.unlink()
    assert cli(p, "init", "--yes", "--force", "--entry", "tests.rate_targets:desk", "--cases", "cases.jsonl",
               "--mix", "none").exit == 0
    assert "rate" not in tomllib.loads(p.settings.read_text(encoding="utf-8"))
    ran = cli(p, "doctor")
    assert "no mix file" not in ran.out + ran.err and '"none"' not in ran.out + ran.err


def test_a_mix_is_found_from_the_settings_files_folder_from_python_too(tmp_path: Path, monkeypatch: pytest.MonkeyPatch
                                                                       ) -> None:
    """Break called from Python in another folder than the settings file's: the mix is the one beside the settings
    file, not one of the same name where the process runs."""
    from poisson_break.hunt import load_target, mix_in_force
    from tests.distribution_support import mix_text
    from tests.rate_support import WEIGHTS, document_of

    p = project(tmp_path)
    (tmp_path / "mix.toml").write_text(mix_text({"no change": "1"}), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    s = module()
    for path in ("project/break.toml", Path("project") / "break.toml", "./project/../project/break.toml"):
        read = s.load(path)
        assert Path(read.rate.mix) == Path("project") / "mix.toml"
        assert mix_in_force(read, load_target(read))["id"] == document_of(WEIGHTS)["id"]
    whole = s.load(p.settings)
    assert Path(whole.rate.mix) == p.folder / "mix.toml"
    assert mix_in_force(whole, load_target(whole))["id"] == document_of(WEIGHTS)["id"]


def test_a_mix_path_that_needs_no_folder_is_left_as_written(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """From the settings file's own folder, as the command runs, and for a path given whole."""
    p = project(tmp_path)
    monkeypatch.chdir(p.folder)
    s = module()
    assert s.load("break.toml").rate.mix == "mix.toml" == s.load(Path("break.toml")).rate.mix
    # however the settings file in this folder is named, so a hunt made here keeps the mix file's name as written
    assert s.load(p.settings).rate.mix == "mix.toml" == s.load(f"../{p.folder.name}/break.toml").rate.mix
    assert s.loads(p.settings.read_text(encoding="utf-8")).rate.mix == "mix.toml"
    whole = str(tmp_path / "elsewhere" / "mix.toml")
    p.write(settings(mix=whole))
    monkeypatch.chdir(tmp_path)
    assert s.load("project/break.toml").rate.mix == whole
    p.write(settings(mix=None))
    assert s.load("project/break.toml").rate.mix is None
