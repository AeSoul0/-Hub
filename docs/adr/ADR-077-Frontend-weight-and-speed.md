# ADR-077: The frontend's weight and speed, checked in CI (Z9)

## Status
**Accepted** (2026-12-03; Roadmap 3, item Z9: "Frontend: a ceiling on the bundle size and Lighthouse Performance ≥ 90 in CI").

## Context
- No check looked at how much JavaScript each page downloads, nor how fast it shows. A heavy dependency could come in unnoticed.
- Next.js 16 no longer prints per-page sizes at the end of the build.
- The wake word's ONNX runtime weighs about 15 MB and must load only when the word is on.
- The first Lighthouse measure, phone profile: the Nucleo scored **86**, with 4.8 s of main-thread work. Nearly all of it came from the animated star field: 460 stars drawn as circles, 60 times a second, from the page's opening. On the desktop profile every page already scored 100.

## Decision
1. **`scripts/check_frontend_perf.py`**, after `npm run build`:
   - for every pre-rendered page, it adds up the JavaScript and CSS the page loads at once, gzipped as the browser receives them;
   - ceiling: **240 KB of JavaScript** and **20 KB of CSS** per page;
   - no page may name a `.wasm` file at load: the ONNX runtime stays on demand.
2. **Lighthouse ≥ 90** in Performance on five main pages (Nucleo, Control Plane, Runs, Settings, Documents):
   - on the **phone profile** (slow CPU and network): Lighthouse's default and the strictest, the one that will matter when ÆHub reaches other devices;
   - Lighthouse is pinned at 13.6.0 and fetched by `npx`;
   - **the phone is the same on every machine.** Lighthouse slows the CPU 4 times, which turns a fast desktop (benchmarkIndex 1500–2000) into a mid-range phone. On a slower machine, such as the CI runner, the same 4 times simulate a much slower phone than any real one. Lighthouse's documentation (`docs/throttling.md`) asks to tune the multiplier to the machine's benchmarkIndex. So the check makes a first measure to read it, and measures the pages with `benchmarkIndex / 450`, at least 1: about 4 times on a fast desktop and 2 on a slow one, as in the documentation's table;
   - a page under the threshold is measured twice more and the median counts, because a single measure varies by a few points;
   - in CI, the step "Frontend Weight and Lighthouse" starts the build with `next start` and runs the check.
3. **The star field is lighter**, with the same look:
   - it starts when the page is loaded and idle (`requestIdleCallback`; on Safari, after 300 ms);
   - it draws 30 frames a second instead of 60: the drift is a few pixels a second;
   - stars under 0.9 px of radius are small squares (`fillRect`) instead of circles: at that size the eye sees no difference, and they cost far less.

## Consequences
- **Measured** (Lighthouse, phone profile):

  | Page | Performance |
  |---|---|
  | Nucleo | 96–99 (was 86) |
  | Control Plane | 99 |
  | Runs | 99 |
  | Settings | 97 |
  | Documents | 99 |

  On the Nucleo, main-thread work goes from 4.8 s to 0.6 s, and the Largest Contentful Paint from 3.4 s to 0.9 s.
- **Tests:** `tests/unit/test_frontend_perf.py` checks the tuning (4 times on a fast desktop, about 2 on a slow one, never under 1); the page weighed with gzip as the browser gets it; a page over the ceiling, or with a `.wasm` loaded at once, failing the check.
- **A new dependency** that pushes a page over 240 KB fails CI. It is then loaded on demand, or the ceiling is raised with the reason in the PR. It happened with ADR-087: `react-markdown` took the Nucleo to 257.2 KB; loaded lazily, only when a written answer shows, the Nucleo is back at 212.8 KB.
- **The first CI run** (with the fixed multiplier): the Nucleo scored 78, with a TBT of 980 ms, against 96–99 here. The long task was React and Next.js starting, the same on every page, not the star field: without the canvas, at a slowed CPU, it stayed the same. The difference came from the machine, which is why the multiplier is tuned.
- **Pages without a backend:** Lighthouse measures pages that get no data (there is no backend in CI). Data loads after the first paint, so the first-paint measure stays valid.
