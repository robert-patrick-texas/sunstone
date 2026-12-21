# Copyright 2026 Robert Patrick
# SPDX-License-Identifier: Apache-2.0
"""Tests for scripts/e2e.py: when it takes the container, what it removes, its pins.

Dependencies:
    pytest: Test runner.
    e2e: The module under test, imported from this directory.

Safety:
    No test runs docker: each one that would gets a stand-in for it.

Example:
    $ uv run pytest scripts
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import e2e  # noqa: E402 - found through the path set just above

ROOT = Path(__file__).resolve().parents[1]


def test_the_container_unless_the_setting_is_0() -> None:
    assert e2e.wants_container({})
    assert e2e.wants_container({"SUNSTONE_E2E_CONTAINER": "1"})
    assert not e2e.wants_container({"SUNSTONE_E2E_CONTAINER": "0"})
    assert not e2e.wants_container({"SUNSTONE_E2E_CONTAINER": " 0 "})


def test_leftovers_are_run_tags_whose_process_is_gone() -> None:
    tags = ["latest", "run-12", "run-34", "run-0", "run-12345678", "run-5x", "<none>"]
    assert e2e.leftover_runs(tags, alive=lambda pid: pid == 34) == [12]


def test_the_image_takes_the_package_builders_pins() -> None:
    def pins(path: Path) -> set[str]:
        lines = path.read_text(encoding="utf-8").splitlines()
        return {
            line
            for line in lines
            if line.startswith(("FROM ghcr.io/astral-sh/uv:", "FROM node:"))
        }

    pinned = pins(ROOT / "scripts" / "e2e.Dockerfile")
    assert len(pinned) == 2
    assert all("@sha256:" in line for line in pinned)
    assert pinned == pins(ROOT / "packaging" / "Dockerfile")


def test_the_build_context_leaves_out_local_files() -> None:
    lines = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    for entry in (".git/", ".claude/", "STATUS.md", "CLAUDE.local.md", "local-notes/"):
        assert entry in lines
    for entry in ("backend/.venv/", "frontend/node_modules/", "frontend/build/"):
        assert entry in lines


class Docker:
    """A stand-in for docker that records each command and answers from a table."""

    def __init__(self, fails: tuple[str, ...] = (), tags: str = "") -> None:
        self.calls: list[tuple[str, ...]] = []
        self.fails = fails
        self.tags = tags

    def __call__(
        self, *arguments: str, quiet: bool = False
    ) -> subprocess.CompletedProcess[str]:
        self.calls.append(arguments)
        out = self.tags if arguments[0] == "images" else ""
        return subprocess.CompletedProcess(
            arguments, 1 if arguments[0] in self.fails else 0, out, ""
        )

    def verbs(self) -> list[str]:
        return [
            " ".join(call[:2]) if call[0] in ("image", "rm") else call[0]
            for call in self.calls
        ]


@pytest.fixture
def docker(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Docker:
    stand_in = Docker()
    monkeypatch.setattr(e2e, "docker", stand_in)
    monkeypatch.setattr(e2e, "FRONTEND", tmp_path)
    monkeypatch.setattr(e2e.os, "getpid", lambda: 4321)
    return stand_in


def test_a_run_in_the_container_removes_its_container_and_tag(docker: Docker) -> None:
    assert e2e.run_in_container(["e2e/search.spec.ts"]) == 0
    build = docker.calls[0]
    assert (
        build[0] == "build"
        and "sunstone-e2e" in build
        and "sunstone-e2e:run-4321" in build
    )
    run = next(call for call in docker.calls if call[0] == "run")
    assert run[:4] == ("run", "--init", "--network=none", "--name=sunstone-e2e-4321")
    assert run[4:] == (
        "sunstone-e2e:run-4321",
        "npx",
        "playwright",
        "test",
        "e2e/search.spec.ts",
    )
    assert docker.calls[-2:] == [
        ("rm", "--force", "sunstone-e2e-4321"),
        ("image", "rm", "sunstone-e2e:run-4321"),
    ]
    assert "cp" not in docker.verbs()


def test_a_failed_run_copies_the_traces_out(docker: Docker, tmp_path: Path) -> None:
    (tmp_path / "test-results").mkdir()
    (tmp_path / "test-results" / "old.txt").write_text("old", encoding="utf-8")
    docker.fails = ("run",)
    assert e2e.run_in_container([]) == 1
    assert (
        "cp",
        "sunstone-e2e-4321:/work/frontend/test-results",
        str(tmp_path),
    ) in docker.calls
    assert not (tmp_path / "test-results").exists()
    assert docker.calls[-1] == ("image", "rm", "sunstone-e2e:run-4321")


def test_a_failed_build_runs_nothing(docker: Docker) -> None:
    docker.fails = ("build",)
    assert e2e.run_in_container([]) == 1
    assert "run" not in docker.verbs()
    assert docker.calls[-1] == ("image", "rm", "sunstone-e2e:run-4321")


def test_leftovers_go_before_the_run(
    docker: Docker, monkeypatch: pytest.MonkeyPatch
) -> None:
    docker.tags = "latest\nrun-77\nrun-4321\n"
    monkeypatch.setattr(e2e, "alive", lambda pid: pid == 4321)
    e2e.run_in_container([])
    verbs = docker.verbs()
    assert ("rm", "sunstone-e2e-77") in docker.calls
    assert ("image", "rm", "sunstone-e2e:run-77") in docker.calls
    assert verbs.index("run") > docker.calls.index(
        ("image", "rm", "sunstone-e2e:run-77")
    )
