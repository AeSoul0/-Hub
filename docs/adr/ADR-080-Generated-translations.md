# ADR-080: Lingue dell'interfaccia generate dall'inglese

## Status
**Accepted** (2026-12-03; richiesto dall'utente dopo Z10: «traduzioni con l'LLM veloce»).

## Context
- **L'interfaccia parlava solo inglese e italiano**, scritti a mano accanto al codice: `catalog({ en, it })`, 75 cataloghi e 1.266 testi.
- **Aggiungere una lingua** voleva dire scrivere un'altra voce in ogni catalogo, a mano.
- **La richiesta:**
  - l'inglese resta la fonte;
  - un catalogo JSON per lingua;
  - un comando `scripts/translate.py --lang xx` con un glossario;
  - la CI controlla che il catalogo sia completo e che i segnaposto `{…}` siano giusti;
  - un testo che manca resta in inglese;
  - una lingua nuova è il comando più una riga.

## Decision
1. **Ogni catalogo ha un nome** (`catalog("nucleoText.TEXT", {...})`) e registra il suo testo inglese. L'inglese e l'italiano restano scritti a mano nel codice: l'italiano è la lingua dell'utente, ed è controllato dal tipo (stessa forma dell'inglese).
2. **La fonte inglese è un file:** `frontend/src/locales/en.json`, piatto (`"nucleoText.TEXT.draft": "draft"`), scritto dal test `tests/translations.test.ts`.
   - Il test fallisce se il file non corrisponde al codice. Si rigenera con `AEHUB_WRITE_LOCALES=1 npx vitest run tests/translations.test.ts`.
   - Un testo fatto da una funzione (`(minutes) => \`Scade fra ${minutes} min\``) diventa un modello con segnaposto numerati: `"Scade fra {0} min"`. La funzione si chiama prima con `"{0}"` e poi, se fa conti, con numeri che nessun testo contiene.
   - Delle 138 funzioni, 134 diventano modelli. Le 4 che scelgono le parole nel codice (per esempio «on/off») restano in inglese.
3. **`python scripts/translate.py --lang fr`**:
   - manda al fast worker, a impegno `low` e in blocchi da 60, solo i testi che mancano o che sono cambiati in inglese;
   - il prompt dice: tieni i segnaposto, il tono breve, i nomi del glossario (`scripts/translate_glossary.json`: ÆHub, Nucleo, Critic, i nomi dei provider…) e i termini di ogni lingua;
   - una traduzione che perde un segnaposto si richiede una volta da sola. Se sbaglia ancora resta fuori, e quindi in inglese, fino al prossimo giro;
   - scrive `fr.json` (le traduzioni), `fr.sources.json` (l'inglese da cui viene ogni traduzione, per accorgersi dei testi cambiati) e `src/locales/index.ts` (le lingue generate, per le pagine);
   - `--check` dice solo quanti testi mancano.
4. **Per offrire la lingua** basta una riga in `LANGS` (`frontend/src/lib/i18n.tsx`), con nome e locale, più il codice in `INTERFACE_LANGUAGES` (`backend/app/core/runtime_config.py`). È l'unico elenco del backend, e lo usano sia l'impostazione sia Aurora.
5. **Le pagine** costruiscono una lingua generata dall'inglese al primo uso: ogni testo che il catalogo ha va in quella lingua, il resto resta inglese (`translate`, `src/lib/translations.ts`).
6. **Controlli in CI** (nella suite Vitest):
   - `en.json` corrisponde al codice;
   - ogni catalogo ha un nome diverso dagli altri;
   - per ogni lingua generata: ci sono tutti i testi, tradotti dall'inglese di oggi, con gli stessi segnaposto e nessun testo in più. In più, la lingua è in `LANGS`.

## Consequences
- **Oggi non c'è nessuna lingua generata.** Il comando chiama il fast worker con la chiave delle impostazioni, e questo container di sviluppo non ha chiavi. Si lancia sul PC o nel Codespace: `python scripts/translate.py --lang fr`, poi le due righe.
- **Un testo inglese cambiato fa fallire la CI** finché non si rilancia il comando per ogni lingua generata. È voluto: così una lingua non resta indietro senza che nessuno se ne accorga. Se la chiave non c'è, la lingua si toglie da `LANGS` e il controllo si ferma.
- **Il peso:** le pagine caricano solo i cataloghi delle lingue generate, circa 20 KB compressi ciascuno (la fonte inglese: 80 KB, 19 KB con gzip). `en.json` serve solo ai test e allo script.
- **I testi del backend** (risposte brevi, «Fatto: …», note di stop) per una lingua generata restano in inglese.
- **Test:**
  - `frontend/tests/translations.test.ts`: fonte, nomi, lingue generate, modelli e traduzione al volo;
  - `tests/unit/test_translate_script.py`: lo script con un fast worker finto (solo ciò che è cambiato, segnaposto persi, indice, codice della lingua).

## Alternatives considered
- **Spostare anche l'italiano in JSON:** avrebbe voluto dire riscrivere 75 cataloghi e perdere il controllo dei tipi su una lingua curata a mano. Scartato.
- **Una libreria di i18n (i18next, FormatJS):** avrebbe portato un formato nuovo per i plurali e una dipendenza in più. I modelli `{0}` bastano per i testi di oggi.
- **Tradurre al volo nel browser:** ogni pagina aspetterebbe il modello, e il testo cambierebbe da una volta all'altra. Scartato.
