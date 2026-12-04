# ADR-075: Gli strumenti del PC provati con processi veri (Z8)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z8, voce «Test degli strumenti del PC (app, cartelle, schermo) su `windows-latest`, con processi finti»).

## Context
- Gli strumenti del PC avviano programmi: PowerShell per il volume e lo screenshot, `rundll32` per bloccare lo schermo, l'app scelta dall'utente.
- I test esistenti (`test_system_skill.py`) sostituivano `subprocess.run` con una funzione: nessun processo partiva. Non provavano quindi la parte più fragile su Windows: la riga di comando costruita dal sistema, con le virgolette, gli apostrofi, gli spazi e i `$` dello script PowerShell. Non provavano nemmeno un programma che fallisce o che non risponde.
- Il job `backend-windows` della CI esegue già tutta la suite su `windows-latest`.

## Decision
1. **Un programma finto** (`tests/fixtures/fake_program.py`) prende il posto di quello vero:
   - è un processo vero, avviato da Python;
   - registra esattamente gli argomenti che riceve dal sistema operativo;
   - si comporta come chiede il test: riesce, fallisce con un errore su stderr, oppure non risponde;
   - quando riceve lo script PowerShell dello screenshot, salva un PNG dove lo script lo salverebbe.
2. **`tests/agent_engine/test_pc_tools_processes.py`** avvia gli strumenti con il ramo Windows del codice, e su `windows-latest` con la riga di comando di Windows:
   - volume, blocco dello schermo e screenshot: gli argomenti arrivano intatti, compreso il percorso di una cartella di lavoro con spazi e apostrofo («Documenti di Sam's PC»), raddoppiato dentro lo script PowerShell, e il PNG viene trovato;
   - un programma che fallisce produce «failed: Access is denied.»; uno che non risponde viene fermato con «did not answer»; uno che non esiste produce «is not installed»;
   - uno screenshot che il programma non ha salvato è un errore;
   - un'app parte staccata, `launch` torna subito e l'app riceve i suoi argomenti con gli spazi;
   - un'app che non c'è viene nominata nell'errore;
   - una cartella nota si apre con l'apertura del sistema: `os.startfile` su Windows, l'opener altrove. Una cartella che manca dà un errore.

## Consequences
- I test girano su ogni sistema; su `windows-latest` provano la riga di comando di Windows.
- **Cosa resta da provare sul PC** (voce Z8 «[PC] Prova vera degli strumenti del PC»): che PowerShell vero alzi davvero il volume, blocchi lo schermo e catturi lo schermo, e che le app e le cartelle si aprano davvero. Queste prove richiedono una sessione desktop, che la CI non ha.
