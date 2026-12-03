# ADR-074: Errori degli strumenti chiari, nella lingua scelta, con cosa fare (Z8)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z8, voce «Errori degli strumenti chiari, nella lingua scelta (italiano o inglese), con cosa fare»).

## Context
- L'errore di uno strumento arriva all'utente nelle pagine delle RUN e nel Nucleo, tradotto da `app.core.messages` (Z2). Il controllo delle traduzioni (`test_backend_messages.py`) però guardava una sola skill, `skill_md.py`: gli errori delle altre skill restavano in inglese.
- Molti errori dicevano cosa non andava ma non cosa fare: «… is outside the allowed directories», «The working folder … does not exist», «The screenshot was not saved».

## Decision
1. **Controllo delle traduzioni esteso a tutte le skill:**
   - ogni `ValueError`, `RuntimeError`, `LookupError` o `FileExistsError` sollevato in `app/skills/` deve avere la sua versione italiana in `messages_it.py`;
   - fa eccezione `skills/registry.py`: i suoi errori nascono solo all'avvio e vanno nel log, mai in una pagina.
2. **Gli errori dicono cosa fare**, dopo i due punti, in inglese per il modello e in italiano per l'utente:
   - percorso fuori dalle cartelle consentite: «usa un percorso dentro una di loro, o aggiungi la sua cartella in STRUMENTI»;
   - elemento del cestino fuori dalle cartelle consentite: «prima aggiungi la sua cartella in STRUMENTI»;
   - cartella di lavoro mancante: «creala, o scegline un'altra all'avvio di ÆHub»;
   - screenshot non salvato: «controlla che nella cartella di lavoro si possa scrivere»;
   - ricerca vuota, nei documenti e sul web: «di' cosa cercare»;
   - memoria vuota: «di' cosa ricordare»;
   - skill importata non trovata: «controlla il nome, o attiva la skill in SKILL»;
   - delega non disponibile, o budget finito per un sub-agente: «fai il resto nella run stessa, o alza il budget della run in IMPOSTAZIONI»;
   - piano: i passi ammessi, oppure «scrivilo con plan_steps».
3. **Le pagine** sono nominate come nel menu, nelle due lingue: TOOLS/STRUMENTI, SETTINGS/IMPOSTAZIONI, SKILLS/SKILL.

## Consequences
- **Test:**
  - `tests/unit/test_backend_messages.py` scandisce tutte le skill tranne il registro;
  - `tests/unit/test_tool_errors.py` controlla che gli errori principali dicano cosa fare, che in italiano lo dicano con le parole giuste e che in inglese restino come sono.
- **Uno strumento nuovo che solleva un errore** senza versione italiana fa fallire la CI.
- **Le risposte degli strumenti che non sono errori** (per esempio «X is not a file.») le legge il modello, che risponde all'utente nella sua lingua: non passano dalla traduzione.
