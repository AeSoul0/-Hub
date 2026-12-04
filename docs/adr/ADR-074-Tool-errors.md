# ADR-074: Tool errors that are clear, in the chosen language, with what to do (Z8)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z8: "Tool errors that are clear, in the chosen language (Italian or English), with what to do").

## Context
- A tool's error reaches the user on the RUNS pages and in the Nucleo, translated by `app.core.messages` (Z2). The translation check (`test_backend_messages.py`), though, looked at one skill only, `skill_md.py`: the other skills' errors stayed in English.
- Many errors said what was wrong but not what to do: "… is outside the allowed directories", "The working folder … does not exist", "The screenshot was not saved".

## Decision
1. **The translation check covers every skill:** every `ValueError`, `RuntimeError`, `LookupError` or `FileExistsError` raised in `app/skills/` must have its Italian version in `messages_it.py`. The exception is `skills/registry.py`: its errors happen only at start-up and go to the log, never to a page.
2. **Errors say what to do**, after the colon, in English for the model and in Italian for the user:

   | Error | What to do |
   |---|---|
   | A path outside the allowed folders | Use a path inside one of them, or add its folder in TOOLS |
   | A trash item outside the allowed folders | First add its folder in TOOLS |
   | The working folder is missing | Create it, or choose another one when ÆHub starts |
   | The screenshot was not saved | Check that the working folder can be written |
   | An empty search, in documents and on the web | Say what to look for |
   | An empty memory | Say what to remember |
   | An imported skill not found | Check the name, or turn the skill on in SKILLS |
   | Delegation unavailable, or a subagent's budget spent | Do the rest in the run itself, or raise the run's budget in SETTINGS |
   | The plan | The allowed steps, or "write it with plan_steps" |

3. **Pages** are named as in the menu, in both languages: TOOLS/STRUMENTI, SETTINGS/IMPOSTAZIONI, SKILLS/SKILL.

## Consequences
- **Tests:** `tests/unit/test_backend_messages.py` scans every skill except the registry; `tests/unit/test_tool_errors.py` checks that the main errors say what to do, that in Italian they say it with the right words, and that in English they stay as they are.
- **A new tool raising an error** with no Italian version fails CI.
- **Tool answers that are not errors** (for example "X is not a file.") are read by the model, which answers the user in their language: they do not go through the translation.
