# ADR-055: Attempt limit and lockout of the access key (Z5)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z5, entry «Protected access: attempt limit and temporary lockout on the access key»).

## Context
- The login (`POST /api/auth/login`) had a limit of 5 requests in 5 minutes per address. That limit:
  - counted successful logins too, so whoever signed in and out several times was stopped;
  - after the 5 minutes, started over: whoever tries random keys could make 5 attempts every 5 minutes, forever, that is about 1,440 a day;
  - did not say how long to wait.

## Decision
1. **Only wrong keys count**, per address (`app/core/login_guard.py`). The right key resets the count. Wrong keys older than 15 minutes are forgotten.
2. **After 5 wrong keys the address is locked for 5 minutes.** Each new lockout within the next 24 hours doubles the time: 5, 10, 20, 40 minutes, then 1 hour (the maximum).
   - So whoever guesses makes at most about thirty attempts a day, no longer about 1,440.
   - A user who mistypes waits at most 5 minutes.
3. **During the lockout the key is not even checked**: not even the right one gets through. An attempt made during the lockout cannot succeed, so it gives no information.
4. **The answer is 429**, with the `Retry-After` header (in seconds) and the message «Too many wrong access keys: try again in N min.» (or the Italian version). The sign-in form shows it as it is.
5. **The state lives in the cache:** in Redis, or in the process for the desktop app. A backend restart does not reset it, a Redis restart does. Every lockout also goes to the log, as a warning.
6. The lockout is **per address, not global.** ÆHub listens only on `127.0.0.1`, so in practice there is a single address. A global lockout would give no more protection, and would let anyone lock the user out.

## Consequences
- `tests/security/test_login_guard.py` checks:
  - the lockout after 5 wrong keys and the doubling up to an hour;
  - that the right key resets the count and that old wrong keys are forgotten;
  - that, on the route, even the right key gets 429 during the lockout, with `Retry-After` and the localised message, and that after the lockout you get in.
- `tests/test_auth.py` replaces the lockout only in its own tests. Before, it replaced `check_rate_limit` for the whole test session, switching off the API's request limit in the other tests too.
- The per-user request limit on the other routes (`main.py`) stays as it was.
