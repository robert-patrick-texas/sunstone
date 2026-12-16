# Copyright 2026 Robert Patrick
# SPDX-License-Identifier: Apache-2.0
"""Tests for scripts/build_docs.py: its command line, which builds nothing when it shows help or refuses.

Dependencies:
    pytest: Test runner.
    build_docs: The module under test, imported from this directory.

Safety:
    Each test runs in an empty folder, and fails if it starts md2html.

Example:
    $ uv run pytest scripts
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path, PurePosixPath

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_docs  # noqa: E402 - found through the path set just above

USAGE = "usage: build_docs.py [-h] [OUT_DIR]"


@pytest.fixture(autouse=True)
def nothing_runs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Fail a test that calls subprocess.run, which starts md2html. Run each in an empty folder."""

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError(f"a command ran: {args}")

    monkeypatch.setattr(subprocess, "run", refuse)
    monkeypatch.chdir(tmp_path)
    # argparse colors its help when FORCE_COLOR or PYTHON_COLORS=1 is set.
    # PYTHON_COLORS=0 turns the color off. NO_COLOR turns it off under
    # python -E, which skips PYTHON_COLORS. argparse wraps the help to the
    # width in COLUMNS. The tests read plain text.
    monkeypatch.setenv("PYTHON_COLORS", "0")
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("COLUMNS", "80")


def status(argv: list[str]) -> int | str | None:
    """Run main() and return the exit status the script would give."""
    try:
        return build_docs.main(argv)
    except SystemExit as stop:
        return stop.code


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_help_prints_the_usage_to_stdout_exits_0_and_builds_nothing(
    flag: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert status([flag]) == 0
    said = capsys.readouterr()
    assert said.out.startswith(f"{USAGE}\n")
    assert "OUT_DIR     the folder to build in" in said.out
    assert said.err == ""
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("argv", "reason"),
    [
        (["-x"], "unrecognized arguments: -x"),
        (["-"], "OUT_DIR must not start with '-': -"),
        (["-1"], "OUT_DIR must not start with '-': -1"),
        (["--", "-x"], "OUT_DIR must not start with '-': -x"),
        (["site", "more"], "unrecognized arguments: more"),
    ],
)
def test_a_bad_argument_prints_the_usage_and_a_reason_to_stderr_exits_2_and_builds_nothing(
    argv: list[str], reason: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert status(argv) == 2
    said = capsys.readouterr()
    assert said.out == ""
    assert said.err.splitlines() == [USAGE, f"build_docs.py: error: {reason}"]
    assert list(tmp_path.iterdir()) == []


def test_the_license_copied_with_the_port_names_is_no_page() -> None:
    license_md = "backend/src/sunstone/netops-contract/LICENSE.md"
    assert (build_docs.ROOT / license_md).is_file()
    # md2html matches each --exclude pattern against the whole path.
    assert any(PurePosixPath(license_md).full_match(p) for p in build_docs.EXCLUDE)


def test_out_dir_is_site_with_no_folder_named_and_the_named_folder_with_one(tmp_path: Path) -> None:
    assert build_docs.out_dir([]) == build_docs.ROOT / "_site"
    assert build_docs.out_dir(["--"]) == build_docs.ROOT / "_site"
    assert build_docs.out_dir(["out"]) == (tmp_path / "out").resolve()
    assert build_docs.out_dir(["--", "out"]) == (tmp_path / "out").resolve()
