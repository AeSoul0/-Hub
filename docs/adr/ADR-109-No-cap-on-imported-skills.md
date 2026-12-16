# ADR-109: No cap on imported skills, and none unseen

## Status
**Accepted** (2026-12-16). Roadmap point 10, first part (the owner's "migliorare l'app Aurora" brief): say whether the skill index caps how many skills there are or how big they are, and whether some skills are never seen; if so, an index that scales with search, the content loaded only when asked. Extends ADR-021 (the skill index) and ADR-026 §4 (`use_skill`), whose trust rules stay as they are.

## Context
The answer to the brief's question, read in the code:
- **No cap on the number.** `imported_skills` has no limit on rows; a skill's text is capped at 100,000 characters and its description at 1,024 (`skill_md.py`). Nothing stops a hundred skills being on.
- **But the skills shared one entry of the index.** `use_skill` was one tool whose index document was every enabled skill's name and description joined. Two consequences:
  - the embedder reads 256 tokens (`embeddings.MAX_TOKENS`, all-MiniLM-L6-v2's own limit), so the meaning of the joined text was the first few skills' only. A task found by meaning, not by its words (another language, other words), picked `use_skill` only for those first skills: the rest were **never seen** that way. A test reproduces it: with 300 skills, "organizza una gita in barca a vela" did not reach the sailing skill at position 288;
  - the model saw the names only (ADR-026 §4), so a skill with an unclear name was hard to choose even when the tool was picked.
- **The enum grew with every skill.** Every enabled name was in `use_skill`'s schema, sent with each run that picked the tool, without a bound.

## Decision
1. **One entry per skill.** `ToolMetadata.index_entries` holds separate texts of the skill index for a tool that stands for many things; `use_skill` has one per enabled skill (name and description). Each is indexed as its own document (`use_skill#<n>`), so BM25 and the embedder see each skill alone. A hit on any entry picks the tool; rankings of entries become rankings of tools before they are fused, and **k counts tools, never entries** (an index searched `k + entries` deep, so one tool's entries cannot hide the others).
2. **`find_skill(query)`**, low risk, comes with `use_skill` whenever a skill is on (`TOGETHER` in `tool_selection.py`: picking one picks both). It returns up to 8 enabled skills that match the query, best first (a word of the name counts twice), each as `- name: description` cut to 160 characters. Its output is **untrusted**, like a skill's text: the descriptions are third-party text, so a run that read them waits for approval before any high-risk action (ADR-026). The model's tool list still carries no description.
3. **A bounded enum.** `use_skill`'s enum holds the names while they fit in 4,000 characters (about 200 names). Past that the tool takes any name and checks it when called; a wrong name says that `find_skill` searches them. The description says how many skills are on.
4. Nothing changes in storage, routes or the SKILLS page; the Tools catalogue names `find_skill` in both languages.

## Consequences
- Any number of skills can be on: each is found by its own words or meaning, and the model can search them by what they do.
- After a skill is turned on or off the index is rebuilt (as before, by signature), now with one document per skill; the embedder embeds a few hundred short texts once, then they are cached.
- `find_skill` takes one call more when the names do not say enough; that call marks the run as having read untrusted text, as reading the skill does.
- **Tests**:
  - `tests/agent_engine/test_skill_index_entries.py`: one entry per skill and k counting tools; a skill far down the list found by meaning through an embedder that reads 256 tokens like the real one (the same test fails on the code before this ADR); names and never descriptions in the tool list; `find_skill`'s answer, its limit and cut; past the budget any enabled name, and the hint on a wrong one; no skill, no tool;
  - `tests/desktop/test_desktop_skill_index.py`: the real engine with its own Postgres and its index in the data folder; 250 skills imported and turned on from the routes; a task matching one far down the list; the model shown the pair and no description, finding the skill, refused on a wrong name, reading it, the run completed; the same index after a restart.
- **Limits.** With a wrong name under the enum the gateway's validation error echoes the schema (up to the 4,000-character budget). The skill browser and plugins are point 10's second part.
