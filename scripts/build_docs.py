#!/usr/bin/env python3
# Copyright 2026 Robert Patrick
# SPDX-License-Identifier: Apache-2.0

"""Build Sunstone's documentation site with tools/md2html. See docs/DEVELOPMENT.md.

    python3 scripts/build_docs.py            # build _site/ and check every link
    python3 scripts/build_docs.py OUT_DIR    # build somewhere else

Every Markdown file in the repository becomes a page, and README.md is the
index. Every page's left-hand index opens with the project name linking to the
GitHub repository. A picture works from Markdown (![alt](images/x.png)) and from
a raw HTML <img> tag. A broken internal link, anchor, or image fails the build,
and nothing is published.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MD2HTML = ROOT / "tools" / "md2html" / "md2html.py"
DEFAULT_OUT = ROOT / "_site"
# Not documentation: GitHub's pull request template, what a failed browser
# test leaves behind (Playwright writes an error-context.md), and the license
# copied with netops-contract's port names.
EXCLUDE = [
    ".github",
    "frontend/test-results",
    "frontend/playwright-report",
    "backend/.pytest_cache",
    "backend/src/sunstone/netops-contract/LICENSE.md",
]


def project() -> tuple[str, str]:
    """Return the project name and its GitHub URL from tools/release/release.toml."""
    doc = tomllib.loads((ROOT / "tools" / "release" / "release.toml").read_text(encoding="utf-8"))
    return "Sunstone", f"https://github.com/{doc['repo']}"


def out_dir(argv: list[str]) -> Path:
    """Return the folder to build in, from the command line.

    --help prints the usage and exits 0. A bad argument prints the usage and
    the reason, and exits 2. Either exits before anything is built.
    """
    parser = argparse.ArgumentParser(prog="build_docs.py", description=__doc__.splitlines()[0])
    parser.add_argument(
        "out",
        nargs="?",
        metavar="OUT_DIR",
        help="the folder to build in (default: _site/ in the repository, emptied first)",
    )
    out = parser.parse_args(argv).out
    if out is None:
        return DEFAULT_OUT
    # argparse takes "-", "-1", and a name after "--" as OUT_DIR. Such a name
    # is most likely a mistyped option, and must not become a folder.
    if out.startswith("-"):
        parser.error(f"OUT_DIR must not start with '-': {out}")
    return Path(out).resolve()


def main(argv: list[str]) -> int:
    out = out_dir(argv)
    if out == DEFAULT_OUT and out.exists():
        # md2html never empties its output. In the default build a page whose
        # source was removed must not linger; other directories are left alone.
        shutil.rmtree(out)
    name, url = project()
    command = [
        "uv",
        "run",
        "--quiet",
        str(MD2HTML),
        str(ROOT),
        str(out),
        "--title",
        name,
        "--repo-url",
        url,
        "--branch",
        "main",
        "--repo-in-index",
        "--check",
    ]
    for pattern in EXCLUDE:
        command += ["--exclude", pattern]
    return subprocess.run(command, cwd=ROOT, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
