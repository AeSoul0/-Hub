# ADR-078: Tests and CI with no warnings, and frontend coverage (Z10)

## Status
**Accepted** (2026-12-03; Roadmap 3, item Z10:
- "Coverage with thresholds: backend 85% (already there), frontend 75%";
- "Zero warnings in the tests";
- "The end-to-end tests (Z2) and the timing tests (Z1) in CI";
- the proposal to bring the backend's weak files above 70%.)

## Context
- The backend already had its 85% threshold (`--cov-fail-under=85`, ADR-064); the frontend did not measure coverage.
- CI reported "0 warnings", but only because Python hides `ResourceWarning`s by default: files, sockets and processes left open. Vitest's output had 27 lines of jsdom errors ("getContext not implemented") and a React warning.
- Z2's end-to-end tests and Z1's timing tests already ran in CI: the former in the "Browser Smoke (Playwright)" step, 3 tests plus the SSRF guard's 6; the latter (`test_timings.py`, `test_overhead.py`) in the suite. In the main suite the browser tests are skipped on purpose, because they run in that step.

## Decision

### 1. Frontend coverage
- `npm run test:coverage` (v8 provider) fails under **75%** of lines, statements, branches and functions of `src/`. The CI step now runs this command.
- Before this work, lines covered were 74.6%, and four files that jsdom cannot run had no tests: `Orb.tsx` and `StarField.tsx` (they draw on a canvas), `audio.ts` and `wakeListener.ts` (microphone and Web Audio).
- **`tests/canvas.test.tsx`** uses a fake 2D context that records the drawing, and animates the frames by hand: the sphere draws every mode, with moons and sparks; the sky starts only once the page is idle, stays still with `prefers-reduced-motion`, and both stop when they leave the page.
- **`tests/webaudio.test.ts`** uses a fake Web Audio: the voice level, the end of a command after silence, the tone, the spoken answer and its interruption; the wake word (wakes once, then pause, resume and stop, and waits for the first touch when the browser holds the audio suspended).
- The tests were checked by breaking the code on purpose: without honouring "reduced motion", or without cancelling the frames, they fail.

### 2. Zero warnings

| Runner | Rule |
|---|---|
| pytest | `filterwarnings = error` in `pytest.ini`, `ResourceWarning`s included; `asyncio_default_fixture_loop_scope = function`, which pytest-asyncio asked for |
| Vitest | A test that writes to `console.error` or `console.warn` without expecting it fails (`tests/setup.ts`). jsdom has no 2D canvas, so `getContext` gives `null`, as in a browser without a canvas |
| Windows | A closed connection finishes closing only on a later loop iteration (Proactor), while pytest-asyncio closes each test's loop as soon as the test ends. So the connection stayed open and was reported, in some later test, when it was collected. The real backend's loop stays on, so it never meets this |

On Windows, two general attempts did not work and made the run 3 times longer (a pause after each async test, a garbage collection after each test). So, on Windows only, these two warnings are ignored (`unclosed <socket.socket`, `unclosed transport <_Proactor`) with a narrow filter in `tests/conftest.py`. On Linux they stay errors, and a real leak shows there.

### 3. The backend's weak files
Brought over 95% with new tests: `resources.py`, `api/tools.py` (trash and MCP), `home/mqtt.py`, `web_search.py`, `sandbox_skill.py`.

## Problems found and fixed

| Where | Problem | Fix |
|---|---|---|
| `resources.py` | Subagents refused on an 8 GB PC: the task's class came from words searched inside other words («imagine» counted as «image», 8 GB required; «shopping» as «ping»), and any task with «video» needed 16 GB free, so on the user's 7.7 GB PC that subagent was always refused. A subagent is a model loop through the API, inside the backend's process: it loads no local model | Words count only whole; the RAM required is the real one, from 128 MB to at most 1 GB; the refusal says how much RAM is free and how much is needed |
| `wakeListener.ts` | When the word's model was missing, the other two models (mel and embedding) stayed loaded | They are freed |
| `instant/apps.py` | On Linux and macOS a closed app's process stayed as a zombie until Python happened to collect it | A thread collects it as soon as the app closes |
| SKILLS page | A React warning: the link field and the file field were the same reused `<input>`, switching from controlled to uncontrolled | Each has its own `key` |
| Tests | The fake HTTP servers of the sandbox and the SSRF guard did not close their socket; a screenshot test opened a file without closing it | Closed |

## Consequences
- **Frontend:** lines covered 86.2% (was 74.6%), branches 78.9%, functions 77.6%. 33 test files become 35, 249 tests become 268. No error or warning left in the output.
- **Backend:** 1,122 tests, 90% coverage, no warning even with `ResourceWarning`s on.
- **A new warning**, from a library or the code, fails CI: the cause is fixed; or, if it comes from a library and cannot be fixed, a narrow filter is added in `pytest.ini`, with the reason in the PR.
- **Still under 70%:** `desktop/postgres.py`, which runs with the real PostgreSQL in CI; `browser_skill.py`, which needs Chromium and is tried in the "Browser Smoke" step, which does not count in coverage; `evaluation/tools.py` and `tool_choice.py`, run by the evaluation scripts. The review of 2026-12-04 confirmed them (44% and 66% for the first two) and left them for a desktop-focused PR.
