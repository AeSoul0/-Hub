# ADR-080: Interface languages generated from English

## Status
**Accepted** (2026-12-03; asked by the user after Z10: «translations with the fast LLM»).

## Context
- **The interface spoke only English and Italian**, written by hand next to the code: `catalog({ en, it })`, 75 catalogues and 1,266 texts.
- **Adding a language** meant writing another entry in every catalogue, by hand.
- **The request:**
  - English stays the source;
  - one JSON catalogue per language;
  - a `scripts/translate.py --lang xx` command with a glossary;
  - CI checks that the catalogue is complete and that the `{…}` placeholders are right;
  - a missing text stays in English;
  - a new language is the command plus one line.

## Decision
1. **Every catalogue has a name** (`catalog("nucleoText.TEXT", {...})`) and registers its English text. English and Italian stay hand-written in the code: Italian is the user's language, and it is checked by the type (same shape as English).
2. **The English source is a file:** `frontend/src/locales/en.json`, flat (`"nucleoText.TEXT.draft": "draft"`), written by the test `tests/translations.test.ts`.
   - The test fails if the file does not match the code. It is regenerated with `AEHUB_WRITE_LOCALES=1 npx vitest run tests/translations.test.ts`.
   - A text made by a function (`(minutes) => \`Expires in ${minutes} min\``) becomes a template with numbered placeholders: `"Expires in {0} min"`. The function is called first with `"{0}"` and then, if it computes, with numbers no text contains.
   - Of the 138 functions, 134 become templates. The 4 that choose words in code (for example «on/off») stay in English.
3. **`python scripts/translate.py --lang fr`**:
   - sends to the fast worker, at `low` effort and in blocks of 60, only the texts that are missing or changed in English;
   - the prompt says: keep the placeholders, the short tone, the glossary's names (`scripts/translate_glossary.json`: ÆHub, Nucleo, Critic, the provider names…) and each language's terms;
   - a translation that loses a placeholder is asked again once on its own. If it is still wrong it stays out, and so in English, until the next round;
   - it writes `fr.json` (the translations), `fr.sources.json` (the English each translation comes from, to notice changed texts) and `src/locales/index.ts` (the generated languages, for the pages);
   - `--check` only says how many texts are missing.
4. **To offer the language** one line in `LANGS` (`frontend/src/lib/i18n.tsx`), with name and locale, plus the code in `INTERFACE_LANGUAGES` (`backend/app/core/runtime_config.py`), is enough. It is the backend's only list, and both the setting and Aurora use it.
5. **The pages** build a generated language from English on first use: every text the catalogue has goes in that language, the rest stays English (`translate`, `src/lib/translations.ts`).
6. **Checks in CI** (in the Vitest suite):
   - `en.json` matches the code;
   - every catalogue has a name different from the others;
   - for each generated language: all the texts are there, translated from today's English, with the same placeholders and no extra text. Also, the language is in `LANGS`.

## Consequences
- **Today there is no generated language.** The command calls the fast worker with the settings' key, and this development container has no keys. It is run on the PC or in the Codespace: `python scripts/translate.py --lang fr`, then the two lines.
- **A changed English text fails CI** until the command is run again for each generated language. That is intended: so a language does not fall behind unnoticed. If the key is missing, the language is removed from `LANGS` and the check stops.
- **The weight:** pages load only the catalogues of the generated languages, about 20 KB compressed each (the English source: 80 KB, 19 KB with gzip). `en.json` serves only the tests and the script.
- **The backend's texts** (short replies, «Done: …», stop notes) stay in English for a generated language.
- **Tests:**
  - `frontend/tests/translations.test.ts`: source, names, generated languages, templates and on-the-fly translation;
  - `tests/unit/test_translate_script.py`: the script with a fake fast worker (only what changed, lost placeholders, index, language code).

## Alternatives considered
- **Moving Italian to JSON too:** it would have meant rewriting 75 catalogues and losing the type check on a hand-curated language. Rejected.
- **An i18n library (i18next, FormatJS):** it would have brought a new format for plurals and one more dependency. The `{0}` templates are enough for today's texts.
- **Translating on the fly in the browser:** every page would wait for the model, and the text would change from one time to the next. Rejected.
