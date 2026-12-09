# ADR-090: Automatic releases

## Status
**Accepted** (2026-12-09; the owner asked to automate releases «when it makes sense», then for the version to follow the scope: small steps for fixes, a minor for new things).

## Context
- A release already does everything by itself once a `v*` tag exists: `ci.yml` builds, signs and smoke-tests the Windows and Fedora installers, writes `latest.json` for the updater and publishes the GitHub Release (ADR-089, `desktop-release`).
- What was manual is the tag: someone had to decide that main deserved a release, pick the version and push the tag. v1.0.1 was the first.
- Releasing on every merge would ship a new installer for a documentation fix or a test, and push one update after another to the installed apps. Releasing rarely by hand leaves fixes waiting.

## Decision
1. **A daily workflow decides** (`.github/workflows/release.yml`, 03:17 UTC, or by hand from Actions). It releases main's latest commit when all three hold:

   | Condition | Why |
   |---|---|
   | Something that ships changed since the last tag: backend code, requirements and migrations, frontend sources and runtime dependencies, the desktop app, the launcher, the Compose file | Docs, tests, evals, CI and `build(deps-dev)` bumps change nothing for the user |
   | The required CI jobs (`build-and-test`, `docker-images`, `windows-launcher`, `backend-windows`) succeeded on that commit, the newest attempt of each | A red main is never released |
   | The last release is at least two days old | A busy week makes one or two releases, not ten updates; a commit whose subject names a security fix (`security`, a CVE or GHSA id) does not wait, nor a run started by hand with `force` |

2. **The version follows the scope** (`scripts/release_decision.py`). Only commits that ship count, so an ADR or a marker on a docs-only commit changes nothing:

   | Bump | Example | When |
   |---|---|---|
   | Patch | 1.0.1 → 1.0.2 | Fixes, dependency bumps, small changes: everything that is not a minor or a major |
   | Minor | 1.0.x → 1.1.0 | Something new: a `feat:` commit, a new ADR, a new migration, a new API module, a new page, a new skill, or `[minor]` in a commit subject. Or a lot of change: at least 2000 shipped lines added or removed since the last tag (`git diff --numstat`; lockfiles and binaries do not count) |
   | Major | 1.x → 2.0.0 | Only when a commit subject says `[major]`: never guessed from size or features |
   | None | — | A commit subject says `[no release]`: a cosmetic change (an icon, a wording) does not start a release by itself and goes out with the next one, whose scope it does not change |

   When `desktop/src-tauri/tauri.conf.json` already names a higher version, that one wins, so the owner can always choose. The reason names the bump and why (for example «minor (a new migration (backend/alembic/versions/0009_inbox.py))»). With squash merges the commit subject is the pull request title, so `[minor]`, `[major]` or `[no release]` goes there.
3. **How it releases:** the workflow creates the tag on the commit it checked and starts `ci.yml` on that tag with `workflow_dispatch`. A tag pushed with the workflow token starts no workflow by itself; a dispatch does. On a tag, `ci.yml` does not run the four test jobs again on a commit main already tested: its `tested` job checks that they succeeded on that commit, and the installers are built and smoke-tested at once. A tag on a commit main never tested stops there. Every job after the skipped tests says when it runs (`!cancelled()` and the result of the jobs it needs): GitHub would otherwise skip it too, and the release would never be published; `tests/unit/test_ci_workflow.py` checks it, since no pull request runs these jobs.
4. **Every run leaves its reason** in the run summary: released (version and why), or not (CI not green, nothing shipped, or waiting for the cadence).

## Consequences
- `tests/unit/test_release_decision.py` pins the rules: docs, tests, CI, dev-only bumps and `[no release]` commits never release; a shipped change waits for the cadence unless it is a security fix or forced; fixes and bumps are a patch; something new, or 2000 shipped lines, is a minor; a major only with `[major]`; the configured version wins only when higher; renames count by their new path; the command line writes `$GITHUB_OUTPUT` lines.
- The installed apps see at most one update every two days in normal times.
- A release can still be made by hand: push a `v*` tag, or run «Automatic release» with `force`, or with `version` to release exactly that version (main still green, the tag new).
- Release notes are GitHub's generated notes from the merged pull requests.
