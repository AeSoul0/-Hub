# ADR-076: Measuring performance with one command (Z9)

## Status
**Accepted** (2026-12-03; Roadmap 3, item Z9:
- "A script measuring RAM, CPU and the Z1 times, run with one command: it runs in CI and, [PC], on the user's PC";
- "Under load: 10 commands at once, within the Z1 times";
- "Cold start: the time of the first answer after `up` is measured, and local models are loaded when needed".)

## Context
- Z1 (ADR-048) gave each command class a promise: instant within 0.3 s; simple, with the first sign within 1.5 s; with tools within 2 s; agentic within 5 s. It measures real commands' times in SYSTEM → Response times.
- What was missing was a repeatable measure, the same in CI and on the PC, of the time ÆHub adds on its own, apart from the model's: the part the code controls. There was also no test under load, and memory and CPU were not watched.

## Decision
1. **`python evals/run_perf.py`** (`backend/app/evaluation/perf.py`) runs the real engine (runtime, Tool Gateway, guardrails, Critic, audit and memory) with a scripted model that answers at once, on an SQLite database. For the parallel commands the database is a file, with one connection per thread, like PostgreSQL's pool.
2. **What it measures:**

   | Measure | How |
   |---|---|
   | Each Z1 class, 12 times in a row | Simple: one answer. With tools: one tool. Agentic: a three-step plan with two tools. Instant: two timers, one in Italian and one in English |
   | Under load | 10 commands of the three classes at once |
   | Cold start | The first command of a new engine; the time from the process start to the end of the first command; which local models are in memory (embedder, voice), which must be none |
   | Resources | The process's memory (RSS), how much it grows during the measure, and CPU time per command |

3. **The gate** (the CI step "Performance Gate") fails when:
   - the 95th percentile of ÆHub alone exceeds **20% of its class's promise**, because the rest belongs to the model. An instant command has no model, so it may use its whole promise;
   - a command under load exceeds its class's whole promise;
   - the first command after start-up exceeds 1.5 s, or a local model is already loaded at start-up;
   - memory exceeds 700 MB, or grows more than 120 MB during the measure.
4. **On the PC:** `python scripts/aehub.py perf`, with the stack running. It sends no command to the models, so it costs nothing:
   - it runs the same measure inside the backend container, on the PC's hardware;
   - it reads each container's RAM and CPU with `docker stats`;
   - it signs in with the keyring's key, never printing it, and reads the real commands' times so far (`GET /api/system/timings`) against the promises, voice included.
5. **A problem found:** the first load test used the agent suite's in-memory SQLite connection, which is a single one. Used from several threads, SQLite gave "bad parameter or other API misuse", and memory recall was skipped. A limit of the test, not of the product: the product uses PostgreSQL with a pool. The suite now has a file database when parallel commands are needed (`eval_environment(concurrent=True)`), and also the settings table, which was missing and produced a warning.
6. **On Windows** the database folder must be deleted after the engine has closed its connections: Windows does not delete an open file. The home devices module reads the database as soon as it is registered, so the suite replaces the database before registering the skills. Before, it tried to reach the real PostgreSQL and waited for the timeout.

## Consequences
- **Today's measure** (the CI container, 95th percentile):

  | Class | ÆHub alone | Allowed share |
  |---|---|---|
  | instant | 0.014 s | 0.3 s |
  | simple | 0.04 s | 0.3 s |
  | with tools | 0.06 s | 0.4 s |
  | agentic | 0.16 s | 1.0 s |

  Ten commands at once end in 0.7 s; memory is at 104 MB; the first command after start-up takes 0.08 s, with no local model loaded.
- **Tests:** `tests/unit/test_perf.py` checks a short measure keeping every promise; the gate seeing every kind of overrun; the launcher's `perf` command, which reads the containers and the real times and does not print the key.
- **[PC] To run on the user's PC:** `python scripts/aehub.py perf`, with the real models and the 7.7 GB of RAM.
- **Outside this measure:** the containers' start time after `up` (build, PostgreSQL and Redis) depends on Docker and the disk. The launcher already sees it with the backend's health check.
- **Fix (2026-12-03): one warm-up round per class.** Before counting, each class does one unmeasured round. The first `tools` command paid for loading its own path (0.107 s against 0.05 s at steady state): with 2 repetitions on Windows that single sample was the 95th percentile, and went over. The cold start stays measured apart, and the warm-up rounds count in the CPU per command. The budget does not change.
- **Fix (2026-12-04, PR #224):** on Windows the eval database file uses WAL with `synchronous=NORMAL`, and the reminders an instant sample creates are cancelled after it, so the instant class stays inside its promise.
