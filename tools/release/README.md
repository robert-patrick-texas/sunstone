# release

Builds, checksums, SSH-signs, verifies, tags, and publishes a GitHub release. It is a portable scaffolding tool (blueprint section 29): everything project-specific lives in `release.toml`, and the code imports nothing from the project it releases. Copied from vakr, where it was written; Sunstone's release procedure is in the [docs/RELEASING.md](../../docs/RELEASING.md). Sunstone's copy differs in two ways: its notes catch up on versions never released on their own, where vakr's take the one section, and it joins the changelog's wrapped lines so the notes take GitHub's full width (both in step 6).

## Usage

```sh
uv run tools/release/release.py --dry-run         # everything except tag, push, release
uv run tools/release/release.py                   # a real release
uv run tools/release/release.py --print-version deb             # from VERSION
uv run tools/release/release.py --print-version deb --version 1.4.0-rc.1
```

| Option | Meaning |
|---|---|
| `--config FILE` | Configuration file; default `release.toml` beside the script |
| `--root DIR` | Repository root; default the current directory |
| `--dry-run` | Run every check and step except tag, push, and release. Sign with a throwaway key if the real key is absent. |
| `--print-version FORM` | Print `VERSION` (or `--version`) as `semver`, `pep440`, `deb`, `tag`, or `next-patch`, then exit. Build scripts use this so the mapping exists once. |

Exit status: 0 on success (or a dry run that a real release would pass), 1 when a check or step fails, and 2 for a usage, configuration, or version error.

## What a release does

1. **Preflight.** `VERSION_OVERRIDE` must be unset. The working tree must be clean, `HEAD` must be on `branch`, and the tag must exist neither locally nor on `remote`. Every GitHub check run for `HEAD` must have passed (`gh api repos/<repo>/commits/<sha>/check-runs`), except those named in `ci_ignore_checks`. The changelog needs a `## <version>` section, and the line for it names any other versions the notes carry (`git ls-remote --tags <remote>` lists the releases). `allowed_signers` must list at least one key. Each program in `build_tools` must answer `--version`, and when `node_version_file` is set, `node --version` must match it at the precision it is written with (`24` admits any 24.x). Last, `update_check` runs and must exit 0, so dependency currency is judged when the release starts, not when it was prepared; a dependency published an hour ago counts.
2. **Build** with `build_command`, with `VERSION_OVERRIDE` removed from its environment.
3. **Stage** the files matching `artifacts` (required) and `optional_artifacts` into `output_dir`, and write `SHA256SUMS` in `sha256sum` format.
4. **Sign** with `ssh-keygen -Y sign -f <signing_key> -n <namespace> SHA256SUMS`.
5. **Verify** with `ssh-keygen -Y verify -f <allowed_signers> -I <identity> -n <namespace>`, and stop if it fails. Then do the same with the signers file of the last final release (its `v<version>` tag), when that lists a key; a clone without the tags stops here. The reason: a host checks with the signers it has installed, so it refuses a release signed with a newer key.
6. **Publish:** `git tag --annotate`, `git push <remote> refs/tags/<tag>`, then `gh release create <tag> --verify-tag` with `release-notes.txt` from `output_dir` as notes and `--prerelease` according to the `prerelease` rule. The notes are the version's changelog section. When the changelog has sections for versions after the newest `v<version>` tag on `remote` and before this one, never released on their own, they come along too, newest first, each under its own heading, after a line naming them; without any earlier tag, every older section does. A release candidate counts as a release. The run prints which versions the notes cover. Since GitHub shows every line break in the notes, the wrapped lines of each paragraph and list item are joined; headings, table rows, fenced code, and hard breaks stay as they are.

A real release stops at the first failed preflight check, before building. A dry run reports every failure and carries on, so one run shows everything to fix.

## Configuration

`release.toml` keys, all required except `build_tools`, `node_version_file`, `ci_ignore_checks`, and `update_check`. Relative paths are relative to the repository root; `~` expands to the home directory of the user running the tool.

| Key | Example | Meaning |
|---|---|---|
| `repo` | `owner/name` | GitHub repository for status checks and the release |
| `package` | `vakr` | `{package}` in patterns |
| `version_file` | `VERSION` | The single version source |
| `changelog` | `CHANGELOG.md` | Source of release notes |
| `branch`, `remote` | `main`, `origin` | Where releases are cut from and tags go |
| `signing_key` | `~/.config/vakr-release/release_ed25519` | Private SSH key, kept off GitHub |
| `namespace`, `identity` | `vakr-release` | Signature namespace and `allowed_signers` principal |
| `allowed_signers` | `packaging/release-signers` | The trusted signers file the product ships |
| `build_command` | `["make", "deb"]` | Argument list; never run through a shell |
| `artifacts`, `optional_artifacts` | `["dist/{package}_{deb_version}_amd64.deb"]` | Glob patterns relative to the root, with placeholders `{package}`, `{version}`, `{pep440}`, `{deb_version}`, `{tag}` |
| `output_dir` | `dist/release/{tag}` | Where `SHA256SUMS`, the signature, notes, and artifact copies go |
| `prerelease` | `rc-or-major-zero` | `rc-or-major-zero`, `rc`, `always`, or `never` |
| `build_tools` (optional) | `["node", "npm"]` | Programs the release host must have; each is run with `--version` in preflight. Absent or empty: no check |
| `node_version_file` (optional) | `web/.node-version` | The installed `node` must be on the version this file names. Absent or empty: no check |
| `ci_ignore_checks` (optional) | `["Dependabot"]` | Check-run names the CI check disregards, such as Dependabot's update jobs on a commit that changes `.github/dependabot.yml`. Absent or empty: every check run counts |
| `update_check` (optional) | `["uv", "run", "tools/check-updates/check_updates.py", "--gate"]` | Argument list run in preflight; the release stops unless it exits 0. The preflight line shows the command's last output line. Absent or empty: no check |

Unknown or mistyped keys are errors.

## Requirements

Python 3.15 (standard library only), `git`, `ssh-keygen` (OpenSSH 8.1 or newer), an authenticated `gh` for the CI check and the release itself, and whatever `build_tools` names (for vakr, Node.js and npm, ADR-035).

## Files and tests

| File | Purpose |
|---|---|
| `release.py` | Entry point and orchestration |
| `release_version.py` | `VERSION` to PEP 440, Debian/RPM, and tag forms; prerelease rule |
| `release_config.py` | Loads and validates `release.toml` |
| `release_checks.py` | Preflight checks, including the GitHub check-run evaluation |
| `release_artifacts.py` | Collection, `SHA256SUMS`, signing, verification, throwaway keys |
| `release_publish.py` | Changelog notes, caught up across versions never released and unwrapped for GitHub, and the tag, push, and release commands |
| `release_proc.py` | Runs external commands with argument lists |

`uv run pytest tools/release` runs the tests. They use real `git` repositories with a local bare remote and real `ssh-keygen` keys, all under a temporary directory. Only `gh`, `git push`, and the `build_tools` versions are replaced by a fake runner, so no test touches GitHub or needs Node.

To reuse the tool in another project, copy this directory and edit `release.toml`.
