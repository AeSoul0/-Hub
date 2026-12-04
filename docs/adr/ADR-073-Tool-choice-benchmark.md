# ADR-073: Tool-choice benchmark (Z8)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z8, entry «An eval case for every tool, which checks that the right one is chosen»).

## Context
- At the start of a run the skill index (ADR-021) picks from the task's text the 6 tools the model sees. A tool not picked cannot be called: for the run it does not exist.
- The agent suite tested the choice only for a few tools. A new tool, or a changed description or examples, could make a tool impossible to find without CI noticing. Two examples found while working on Z7: «update it» did not lead to `save_semantic_memory` (ADR-072), and «Do I have any appointments tomorrow?» led to nothing.
- Some tools exist only with a configuration: apps (`open_app`), home automation (`home_*`) and the browser.

## Decision
1. **`evals/tool_selection/requests.json`:** for **every** ÆHub tool, four natural requests, two in Italian and two in English, that need that tool. Today that is 37 tools and 148 requests. Only the plan tools stay out, which every run sees anyway.
2. **The measure** (`backend/app/evaluation/tool_choice.py`, `evals/run_tool_choice.py`):
   - uses the real registry, with every native skill as at start-up, and the real selection (`select_tools`, k = 6);
   - for the tools that depend on the configuration or on the PC it sets two apps, two devices, the browser installed and no container, so the benchmark is the same on every machine;
   - a request passes when its tool is among those picked;
   - if no word of the request matches a tool, the product shows them all. The request counts as missed, because the index did not pick it, and the report shows it separately (`fallback_rate`).
3. **The gate** (CI step «Tool Choice Benchmark Gate», baseline `evals/tool_choice_baseline.json`) fails if:
   - a tool has no requests, that is it is new and has no cases;
   - there are requests for a tool that no longer exists;
   - precision drops below the baseline or below 0.95;
   - a request that used to pick its tool no longer does.
4. **A defect found and fixed:** `calendar_list_events` had no English examples for «appointments» and «schedule». Precision is now 100%.

## Consequences
- **Tests:** `tests/unit/test_tool_choice_bench.py` checks:
  - every tool, the configuration-dependent ones included, is picked for its requests;
  - the gate sees missing tools, unknown tools, drops and lost requests;
  - a request that matches nothing counts as missed.
- **A new tool** brings its four requests in the same PR, otherwise CI fails.
- **What it measures:** whether the model **sees** the right tool, not whether it really picks it among those it sees. That choice is tested by the agent suite with the scripted model and the weekly check with the real models (N9).
