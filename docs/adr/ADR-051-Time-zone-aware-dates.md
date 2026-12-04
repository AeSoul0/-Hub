# ADR-051: Time-zone-aware dates (Z4)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z4, last entry).

## Context
- The backend created dates with `datetime.utcnow()`: UTC times but with no zone. Python is removing it, and the test suite gave more than 4,000 warnings.
- Dates reached the frontend without a zone, and each page read them its own way.
  - Some added a `Z`.
  - Others did not, and the browser read the time as local. So the conversation history showed the UTC time as if it were Italian time: one or two hours behind.
- Mixing dates with and without a zone breaks comparisons (`TypeError`). It had to be done everywhere at once.

## Decision
1. **A single clock:** `app/core/clock.py`. `utc_now()` returns the current time with the UTC zone. `utcnow()` and `utcfromtimestamp()` are no longer used; `tests/unit/test_dates_have_a_zone.py` checks it.
2. **Database columns: `UTCDateTime`.**
   - In Postgres the column stays a `timestamp` in UTC: no migration.
   - What goes in is converted to UTC.
   - What comes out carries the zone.
   - An old date without a zone counts as UTC, as it was written.
3. **Towards the frontend:** ISO 8601 with the offset (`+00:00`). The frontend reads every date with `lib/time.ts` (`parseTime`, `timeOf`). It accepts `Z`, `+00:00` and the zone-less dates of old files, always as UTC.
4. **The audit chain does not change.** In the hash the date always enters in its old form: UTC without a zone. So the records written before this change still verify (a test checks it).
5. **Local times stay local** where they are meant to: reminders, screenshot names, Google Calendar.

## Consequences
- The tests give no more warnings: from 4,340 to 0.
- The times shown in the Control Plane are right in every zone.
- A new date column must be declared `UTCDateTime`; a test checks it.
