"""Where `chosen` finds a finding's hunt, and what it says when the store beside the finding cannot be read.

Held here:
- A relative path is read from the folder the process runs in: `chosen("1.toml")` run from `<hunt>/findings`, with
  `./1.toml` and `Path("1.toml")`, and `chosen("findings/1.toml")` run from `<hunt>`, each read the hunt beside the
  file and give what the absolute path gives.
- With the hunt beside the finding, a store that is there and cannot be read is `unknown finding`, naming the store,
  and never a `Chosen` with no seed: `store` that is a file or a link to nothing, the arm's folder that is a file,
  the arm's folder with no `manifest.json`, or with a `manifest.json` that is a folder or does not read.
- A store that holds no run for the arm is read, and is empty: no `store` folder yet, a store with no folder for the
  arm, and an arm with no rows each give the case with no seed, as a case with no run does.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

import pytest

from tests.reapply_support import hunt_folder, reapply, refusal

ARM = "desk-confirm-1"
ROWS = [("k1", 10, "ok"), ("k2", 20, "failed"), ("k2", 21, "failed")]


def _chosen(path: Any, **kw: Any) -> Any:
    return reapply().chosen(path, **kw)


def _picked(got: Any) -> tuple[Any, ...]:
    return (got.case, got.seed, got.seed_from)


# ---------------------------------------------------------------------------
# a relative path
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("where", "given"), [
    ("findings", "1.toml"),
    ("findings", "./1.toml"),
    ("findings", Path("1.toml")),
    ("hunt", "findings/1.toml"),
    ("hunt", "./findings/1.toml"),
])
def test_a_relative_path_reads_the_hunt_beside_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, where: str,
                                                  given: Any) -> None:
    path = hunt_folder(tmp_path, ROWS)
    expected = _picked(_chosen(path.resolve()))
    assert expected == ("k2", 20, "first failed run")
    monkeypatch.chdir(path.parent if where == "findings" else path.parent.parent)
    assert _picked(_chosen(given)) == expected
    assert _picked(_chosen(given, case="k1")) == ("k1", 10, "first run")


def test_a_relative_path_outside_a_hunt_is_still_a_finding_file_alone(tmp_path: Path,
                                                                     monkeypatch: pytest.MonkeyPatch) -> None:
    path = hunt_folder(tmp_path, ROWS)
    copy = tmp_path / "elsewhere" / "1.toml"
    copy.parent.mkdir()
    copy.write_bytes(path.read_bytes())
    monkeypatch.chdir(copy.parent)
    assert _picked(_chosen("1.toml")) == ("k1", None, None)


# ---------------------------------------------------------------------------
# a store that is there and cannot be read
# ---------------------------------------------------------------------------


def _damage(store: Path, how: str) -> None:
    arm = store / ARM
    if how == "the store is a file":
        shutil.rmtree(store)
        store.write_text("not a store\n", encoding="utf-8")
    elif how == "the store is a link to nothing":
        shutil.rmtree(store)
        store.symlink_to(store.parent / "gone")
    elif how == "the arm's folder is a file":
        shutil.rmtree(arm)
        arm.write_text("not a run\n", encoding="utf-8")
    elif how == "the arm has no manifest":
        (arm / "manifest.json").unlink()
    elif how == "the arm's manifest is a folder":
        (arm / "manifest.json").unlink()
        (arm / "manifest.json").mkdir()
    elif how == "the arm's manifest does not read":
        (arm / "manifest.json").write_text("{ not json", encoding="utf-8")
    else:
        raise AssertionError(how)


DAMAGED = ["the store is a file", "the store is a link to nothing", "the arm's folder is a file",
           "the arm has no manifest", "the arm's manifest is a folder", "the arm's manifest does not read"]


@pytest.mark.parametrize("how", DAMAGED)
@pytest.mark.parametrize("given", [None, "k1"], ids=["no case", "a case"])
def test_a_store_that_cannot_be_read_is_unknown_finding(tmp_path: Path, how: str, given: str | None) -> None:
    path = hunt_folder(tmp_path, ROWS)
    store = path.parent.parent / "store"
    assert list((store / ARM / "episodes").glob("*.parquet"))
    _damage(store, how)
    error = refusal(_chosen, path, case=given) if given is not None else refusal(_chosen, path)
    assert error.reason == "unknown finding"
    assert "store" in str(error) and str(store) in str(error)


# ---------------------------------------------------------------------------
# a store that holds no run for the arm
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("how", ["no store folder yet", "no folder for the arm", "an arm with no rows"])
def test_a_store_that_holds_no_run_for_the_arm_gives_no_seed(tmp_path: Path, how: str) -> None:
    path = hunt_folder(tmp_path, [] if how == "an arm with no rows" else ROWS)
    store = path.parent.parent / "store"
    if how == "no store folder yet":
        shutil.rmtree(store)
    elif how == "no folder for the arm":
        shutil.rmtree(store / ARM)
        assert store.is_dir()
    assert _picked(_chosen(path)) == ("k1", None, None)
    assert _picked(_chosen(path, case="k2")) == ("k2", None, None)
    assert not os.path.lexists(store) if how == "no store folder yet" else store.is_dir()
