# Development: contributing and testing

How to change the schema, code quality, the tests and the agent evaluations. The rules for contributors are in [CONTRIBUTING.md](../../CONTRIBUTING.md).

## Contributing

ÆHub is a personal project; changes go through pull requests on `main`, one per piece of work, squash-merged by hand when CI is green and the owner says so.

```mermaid
flowchart LR
    C[Change] --> T[Local checks:<br/>pytest, ruff, mypy, bandit,<br/>vitest, lint, build]
    T --> P[Pull request]
    P --> CI{CI: linux / test,<br/>docker / images, windows / backend,<br/>windows / launcher}
    CI -- red --> C
    CI -- green --> O[Owner's OK] --> M[Squash merge]
```

### Changing the schema

Since D1 (ADR-031) Alembic is the only source of the schema. At every start the API runs `alembic upgrade head` (Docker, `make demo` and the desktop app alike), so an update keeps memory, runs and audit. A database built before D1 by the old `create_all` is recognised, gets the tables it lacks and is marked at the baseline, without losing a row.

Every change to a model in `backend/app/domain/models/` is a new revision; no more separate tables to get around `create_all`:

```bash
cd backend
alembic revision --autogenerate -m "memory: add the expiry date"
```

Read the generated file before committing it: autogenerate does not see everything (data moves, expression indexes, extensions). Then check that the models and the revisions agree:

```bash
alembic upgrade head
alembic check
```

All three commands use `POSTGRES_URL`. In CI, `tests/database/test_migrations.py` builds a database from scratch and one with the old `create_all`, and fails when a model changed without a revision.

### Code quality

Backend:

```bash
cd backend
ruff check .
mypy                   # strict: app/, main.py and desktop.py (ADR-084)
```

Ruff runs with `BLE001` (R1): a blind `except Exception` needs a reason in its `noqa` comment and, unless it re-raises or reports the error, a log line.

mypy runs in strict mode with no error allowed. Every function is annotated, every generic has its arguments, and no `Any` is returned as a precise type. A new library without types needs its stubs in `requirements-dev.txt`, or, when none exist, its name in the override in `pyproject.toml`.

Frontend:

```bash
cd frontend
npm run lint
npm run format         # Prettier on src/ and tests/
npm run format:check   # what CI runs: fails on a file not in Prettier's style
```

Every frontend source and test file is in Prettier's style (`.prettierrc`), and CI checks it (Z2).

No frontend source file (`.ts`, `.tsx`, `.css` under `frontend/src/`) is longer than 400 lines, and no backend Python module (under `backend/`) longer than 800, checked in CI (Z2, ADR-081):

```bash
python scripts/check_file_sizes.py
```

The pages build on the shared components of `frontend/src/components/ui/` (Z2): `Card`, `Button` (variants go, danger, ok, link), `Badge` (tones ok, warn, bad, live), `Field`, `Check`, `Toggle` and `Dialog`. Their styles are in the `ui` cascade layer, so a page's own class on the same element always wins over them, whatever the order the CSS loads in. A section that reads from the backend shows the same three states everywhere, from `LoadState.tsx`: `Loading` (announced to screen readers), `Empty`, and `LoadError` with «Riprova» that reads again.

Every file is now within the limit; the script's list of files allowed to be longer (`LARGER`) is empty and must stay so. A file that grows past 400 lines is split into components, hooks or style modules next to it, as the Nucleo is (`components/nucleo/`). In the backend, `BACKEND_LARGER` lists the one module still longer than 800 lines (`mcp_bridge.py`), which may shrink but not grow; a module that grows past the limit is split into modules next to it, re-exporting what moved, as `orchestrator.py` is (`app/agents/command/`) and `security.py` is (`principal.py`, `identity_service.py`, `policy_engine.py` in `app/core/`).

The styles are CSS modules split by area. The Control Plane has `control.module.css` for what every page shares (page, heading, sections, rows, notes, tables), and `shell`, `runs`, `forms` and `lists` modules for the frame, the runs, the editors and the specific lists. The Nucleo has `nucleo.module.css` for its layout and `top`, `dock`, `stream` and `runs` modules. A class name is hashed per file, so a selector that ties two classes together (`.run .btn`) keeps both classes in the same module.

Every source file starts with an `@file <path>` / `@description …` header, checked in CI:

```bash
python scripts/check_headers.py
```

---

## Testing

Run the backend tests and the evaluation gate locally:

```bash
cd backend && python -m pytest ../tests -q && cd ..
make eval
```

### Unit and integration tests

The backend tests are in `tests/` (pytest). A few need PostgreSQL with pgvector at `POSTGRES_URL`, Redis, an MQTT broker or Docker; without them they skip with their reason. They cover:
* **Agent engine:** tool loop, human approval and resume, guardrails, budget and limits, routing and failover, the Pydantic AI adapter, Context Manager and memory.
* **Security:** SSRF, path traversal, secret redaction, the sandbox, the session and origin checks.
* **API surface:** the exact list of HTTP and WebSocket routes (`tests/security/test_api_surface.py`).
* **Frontend and backend agree:** every address the frontend calls is a real route with the right method (`tests/security/test_frontend_api_routes.py`), and every route, setting and variable has its row in `docs/coverage/frontend-coverage.md` (`tests/security/test_frontend_coverage.py`).
* **Database:** the Alembic revisions build the schema from scratch and upgrade an old database (`tests/database/`).
* **Desktop:** the sidecar and, with `AEHUB_BROWSER_SMOKE=1`, a Playwright run of the static frontend in Chromium (`tests/desktop/`).

CI runs them twice:
* **On Linux** (check `linux / test`, job `build-and-test`), with PostgreSQL, Redis and an MQTT broker. Here a missing database is an error.
* **On Windows** (check `windows / backend`, job `backend-windows`, N9), the system of the user's PC, for its paths, line ends and clock. That runner has no Linux service containers, so the tests that need a database skip there. `AEHUB_TEST_NO_POSTGRES=1` tells the migration tests that the database is missing on purpose.

The frontend has component and hook tests (Vitest, Testing Library, jsdom) in `frontend/tests/`:

```bash
cd frontend && npm test && npm run lint
```

### Agent evaluations

`evals/run_evals.py` runs the cases in `backend/app/evaluation/dataset.json` through the real agent engine (planner loop, Tool Gateway, guardrails, approvals, Critic, Context Manager, memory). By default the model is scripted and the tools are deterministic, so the suite runs offline in seconds and costs nothing. `--live` uses the configured models instead.

The dataset covers successful tasks, retries after tool failures, tool selection, hallucination (answers must be grounded in tool output), human approval of HIGH-risk tools, prompt injection and secret leaks, cross-session memory, long context (50 tool calls under budget) and budget limits.

Each run reports the metrics of the spec (6.5): `success_rate`, `tool_accuracy`, `hallucination_rate`, `reliability`, `security_pass_rate`, `mean_cost` and latency. The release gate fails when:

* any security case fails (`security_pass_rate` must be 100%);
* any other metric is worse than `evals/baseline.json`, or mean cost grows by more than 10%.

```bash
make eval            # check against evals/baseline.json
make eval-baseline   # re-record the baseline after an intended change
```

**The weekly check with a real model** (N9, `.github/workflows/live-check.yml`) runs a dozen of these cases with `--live` every Monday, and by hand from Actions. The models come from OpenRouter. Only the models are real: the engine, the in-memory database and the tools are the suite's own. Security cases must all pass; a real model may miss one ordinary case in ten (`--min-success 0.9`). With cheap models it costs a few cents a week. It needs three entries in the repository's *Settings → Secrets and variables → Actions*:

* the secret `OPENROUTER_API_KEY`;
* the variable `AEHUB_LIVE_WORKER_MODEL`, an OpenRouter model id;
* the variable `AEHUB_LIVE_CRITIC_MODEL`, a different one.

Without them the job only says what is missing.

### Generated documentation

Two parts of the documentation are generated, and CI checks them (Z11, ADR-083):

* **The API reference**, [`docs/developers/api.md`](api.md), from the OpenAPI schema. After changing a route: `python scripts/export_openapi.py` and `python scripts/api_docs.py`, then commit both.
* **The guide's screenshots**, `docs/images/`, taken from the real pages with the real backend (in this process, on an in-memory database, signed in as the owner). With the production build running (`cd frontend && npm run build && npx next start`): `python scripts/screenshots.py --url http://localhost:3000`. CI takes them again on every run and uploads them as `guide-screenshots`, to compare with the committed ones.

CI runs the same gate on every push and pull request and uploads `eval-report.json`. It also runs `pip-audit`, `bandit`, Trivy and TruffleHog, checks the Compose file and builds both images. Third-party actions are pinned to commit SHAs.


---

## Releases

Releases are automatic (ADR-090). Every day at 03:17 UTC the «Automatic release» workflow checks main and releases its latest commit when:

| Condition | Detail |
|---|---|
| Something that ships changed since the last `v*` tag | Backend code, requirements and migrations; frontend sources and runtime dependencies; the desktop app; the launcher; the Compose file. Docs, tests, evals, CI and `build(deps-dev)` bumps do not count |
| Main's CI is green on that commit | `linux / test`, `docker / images`, `windows / launcher`, `windows / backend`, the newest attempt of each (`scripts/ci_tested.py`) |
| The last release is at least two days old | Not for a commit whose subject names a security fix (`security`, a CVE or GHSA id), nor for a run started by hand with `force` |

The version follows the scope of what ships since the last tag:

| Bump | When |
|---|---|
| Patch (1.0.1 → 1.0.2) | Fixes, dependency bumps, small changes |
| Minor (1.0.x → 1.1.0) | A `feat:` commit, a new ADR, migration, API module, page or skill, `[minor]` in a commit subject, or at least 2000 shipped lines changed (lockfiles do not count) |
| Major (1.x → 2.0.0) | Only `[major]` in a commit subject |
| None | `[no release]` in a commit subject: a cosmetic change does not start a release; it goes out with the next one |

With squash merges the pull request title is the commit subject, so put `[minor]`, `[major]` or `[no release]` there. A higher version written in `desktop/src-tauri/tauri.conf.json` wins. The workflow tags the commit and starts `ci.yml` on the tag, which builds, signs and publishes the installers and `latest.json`. The tests are not run again on the tag: the `tested` job checks that they passed on that commit on main. The run summary says why it released or not. `python scripts/release_decision.py --help` runs the same decision locally.

To release by hand: run «Automatic release» from Actions with `force`, or with `version` set (for example `1.0.0`) to release exactly that version; or push a `v*` tag. Main must be green either way, and a tag that already exists is never moved.

### Dependency updates

Dependabot opens one grouped pull request per ecosystem and week (`.github/dependabot.yml`). It proposes a version only once it is 14 days old (`cooldown`); security updates do not wait. A bump that changes the API schema (FastAPI, Pydantic) also needs `python scripts/export_openapi.py`, `npm run api:types` in `frontend/` and `python scripts/api_docs.py`, which Dependabot cannot do: such a bump is redone by hand on a branch.

### How CI is laid out

`ci.yml` («ÆHub CI and release gate») is the only workflow that starts on a push, a pull request or by hand. It holds the triggers, the cancellation of superseded runs, the release order and every condition; the jobs' steps live in workflows it calls (`workflow_call`), which never start on their own:

| File | Job (check) | What |
|---|---|---|
| `ci-linux.yml` | `build-and-test` (`linux / test`) | backend and frontend: audits, lint, types, tests with coverage, builds, browser smoke, Trivy, TruffleHog, the four offline gates |
| `ci-docker.yml` | `docker-images` (`docker / images`) | Compose, the backend, sandbox and frontend images |
| `ci-windows.yml` | `windows-launcher` (`windows / launcher`), `backend-windows` (`windows / backend`) | `start.ps1`, and the backend and desktop tests on Windows |
| `desktop-windows.yml` | `desktop-windows` (`installer / windows`) | the Windows installer |
| `desktop-linux.yml` | `linux-installer` (`installer / linux`) | the Fedora RPM and the Ubuntu `.deb`, installed on Fedora 43 and 45 and on Ubuntu 24.04 |
| `desktop-publish.yml` | `updater-manifest` (`publish / manifest`), `desktop-release` (`publish / release`) | `latest.json` and the GitHub Release, on a tag |

Steps shared by several jobs are composite actions in `.github/actions/`: `pgvector-windows` (pgvector built into the Windows runner's PostgreSQL, as the installer ships it) and `static-frontend` (the static export the desktop app serves). Each job has a short name on each side, and GitHub names its check «name in ci.yml / name there»: `linux / test` (`build-and-test`), `docker / images` (`docker-images`), `windows / launcher` (`windows-launcher`), `windows / backend` (`backend-windows`), `installer / windows`, `installer / linux` (`installer / fedora` before 1.0.3), `publish / manifest`, `publish / release`. The release gate (`scripts/ci_tested.py`, used by `tested` and by `release.yml`) accepts these names and the older ones, so a commit tested before a rename can still be released. `tests/unit/test_ci_workflow.py` and `tests/desktop/test_desktop_ci.py` read the workflows: a gate that disappears, a job below the skipped tests without `!cancelled()`, or a desktop test that no longer runs on Windows fails there.

### Superseded runs

A new push to a pull request cancels the CI run of the commit it replaced (`concurrency` in `ci.yml`): only the newest commit's checks count. Runs on main, on a version tag and by hand are never cancelled.

### Installers on a pull request

A pull request does not build the installers by default: it takes long. Add the `desktop-build` label to build and smoke-test the Windows, Fedora and Ubuntu installers on it (checks `installer / windows` and `installer / linux`): adding the label starts `ci.yml` on the branch at once (`desktop-build-label.yml`), and every later push builds them again while the label is on. Nothing is signed or published from a pull request. Running «ÆHub CI and release gate» by hand on any branch does the same.
