#!/usr/bin/env python3
# Copyright 2026 Robert Patrick
# SPDX-License-Identifier: Apache-2.0

"""Run Sunstone's browser tests in a container with no network. See docs/DEVELOPMENT.md.

    python3 scripts/e2e.py [ARGUMENTS FOR playwright test]
    SUNSTONE_E2E_CONTAINER=0 python3 scripts/e2e.py [...]   # on this host

`make e2e` runs this. It builds the image of scripts/e2e.Dockerfile from this
tree, web UI included, and runs `npx playwright test` in a container of it,
with the arguments given. The container has no network but its own loopback
(`--network=none`): the test servers and the browser are both inside it.
Other work on a host starts and stops containers, and each one changes the
host's network. A browser on the host then ends the requests it has in flight
(net::ERR_NETWORK_CHANGED), and tests fail at random. The container's network
stays as it is, and the container adds no network interface to the host.

Each run tags its image sunstone-e2e:run-<process id> beside sunstone-e2e,
runs that tag, and removes it at its end. The next run removes a tag, and its
stopped container, that a killed run left. After a failure, the traces are
copied out to frontend/test-results, where a run on the host leaves them.

SUNSTONE_E2E_CONTAINER=0 builds the web UI and runs the tests on this host,
with its Chromium, or with the browser that PW_WS_ENDPOINT names.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
DOCKERFILE = "scripts/e2e.Dockerfile"
IMAGE = "sunstone-e2e"
CONTAINER_SETTING = "SUNSTONE_E2E_CONTAINER"
# Where the image keeps the web UI (scripts/e2e.Dockerfile).
IMAGE_RESULTS = "/work/frontend/test-results"
# A run's own tag. Linux gives no process id past 4,194,304: seven digits.
RUN_TAG = re.compile(r"run-([1-9][0-9]{0,6})")
# What a shell returns for a command it cannot find.
NO_COMMAND = 127


def wants_container(environ: Mapping[str, str]) -> bool:
    """Report whether the tests run in the container: unless the setting is 0."""
    return environ.get(CONTAINER_SETTING, "").strip() != "0"


def run_tag(pid: int) -> str:
    """Return the image tag of the run with this process id."""
    return f"run-{pid}"


def container_name(pid: int) -> str:
    """Return the container name of the run with this process id."""
    return f"{IMAGE}-{pid}"


def leftover_runs(tags: Iterable[str], alive: Callable[[int], bool]) -> list[int]:
    """Return the process ids of the run tags whose process is gone."""
    gone = []
    for tag in tags:
        found = RUN_TAG.fullmatch(tag.strip())
        if found is not None and not alive(int(found[1])):
            gone.append(int(found[1]))
    return gone


def alive(pid: int) -> bool:
    """Report whether a process with this id runs here, another user's too."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def docker(*arguments: str, quiet: bool = False) -> subprocess.CompletedProcess[str]:
    """Run one docker command from the repository root. Quiet keeps its output."""
    return subprocess.run(
        ["docker", *arguments], cwd=ROOT, check=False, text=True, capture_output=quiet
    )


def remove_leftovers() -> None:
    """Remove the run tags, and their stopped containers, that killed runs left.

    A run removes its own at its end; a run killed at once cannot. A plain
    `docker rm` leaves a running container alone: it may be a run in another
    process namespace on the same Docker. Docker then keeps its image too.
    """
    listed = docker("images", IMAGE, "--format", "{{.Tag}}", quiet=True)
    if listed.returncode != 0:
        return
    for pid in leftover_runs(listed.stdout.splitlines(), alive):
        docker("rm", container_name(pid), quiet=True)
        if docker("image", "rm", f"{IMAGE}:{run_tag(pid)}", quiet=True).returncode == 0:
            print(
                f"e2e: removed {IMAGE}:{run_tag(pid)}, which a stopped run left",
                flush=True,
            )


def copy_results(name: str) -> None:
    """Copy the container's test results to frontend/test-results, over the old ones."""
    results = FRONTEND / "test-results"
    if results.is_dir():
        shutil.rmtree(results)
    copied = docker("cp", f"{name}:{IMAGE_RESULTS}", str(FRONTEND), quiet=True)
    if copied.returncode == 0:
        print(f"e2e: the traces of the failure are in {results}", flush=True)
    else:
        print("e2e: the container left no test results", flush=True)


def run_in_container(playwright: Sequence[str]) -> int:
    """Build the image, run the tests in a container of it, and remove both.

    Return the exit status of the build, or else of the tests.
    """
    pid = os.getpid()
    name = container_name(pid)
    image = f"{IMAGE}:{run_tag(pid)}"
    print(
        "e2e: in a container with no network, built from this tree"
        f" ({CONTAINER_SETTING}=0 runs here)",
        flush=True,
    )
    try:
        built = docker(
            "build", "--file", DOCKERFILE, "--tag", IMAGE, "--tag", image, "."
        )
    except FileNotFoundError:
        print(
            f"e2e: no docker here. Install it, or set {CONTAINER_SETTING}=0 to run here"
        )
        return NO_COMMAND
    try:
        if built.returncode != 0:
            print(f"e2e: the image did not build ({DOCKERFILE})")
            return built.returncode
        remove_leftovers()
        # A stopped container that a killed run of the same process id left.
        docker("rm", name, quiet=True)
        command = ["npx", "playwright", "test", *playwright]
        ran = docker(
            "run", "--init", "--network=none", f"--name={name}", image, *command
        )
        if ran.returncode != 0:
            copy_results(name)
        return ran.returncode
    finally:
        docker("rm", "--force", name, quiet=True)
        docker("image", "rm", image, quiet=True)


def run_here(playwright: Sequence[str]) -> int:
    """Build the web UI and run the tests on this host. Return the status."""
    print(f"e2e: on this host ({CONTAINER_SETTING}=0)", flush=True)
    built = subprocess.run(["npm", "run", "build"], cwd=FRONTEND, check=False)
    if built.returncode != 0:
        return built.returncode
    command = ["npx", "playwright", "test", *playwright]
    return subprocess.run(command, cwd=FRONTEND, check=False).returncode


def main(argv: Sequence[str] | None = None) -> int:
    """Run the browser tests with the arguments for `playwright test`."""
    playwright = list(sys.argv[1:] if argv is None else argv)
    if wants_container(os.environ):
        return run_in_container(playwright)
    return run_here(playwright)


if __name__ == "__main__":
    raise SystemExit(main())
