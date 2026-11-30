# ADR-049: Risposta completa e risposta parlata (Z2b)

## Status
**Accepted** (2026-11-30; Roadmap 3, punto Z2b). Prima parte: la risposta completa e quella parlata (punti 1-7). Seconda parte: la voce durante il lavoro (punto 8).

## Context
- La risposta di una run era una sola: il testo accettato dal Critic.
  - Era il risultato della run, compariva nella conversazione del Nucleo e la voce lo leggeva tutto.
- Per una domanda semplice («chi sei?») andava bene.
- Per un calcolo, del codice, una tabella o un elenco di passaggi no:
  - la voce leggeva simboli e formule;
  - la conversazione si riempiva di testo tecnico.
- Il proprietario ha deciso (Roadmap 3, Z2b):
  - il modello che fa il lavoro scrive anche la versione parlata, **nella stessa chiamata**, senza un modello in più e senza altra attesa;
  - la versione parlata è quella della conversazione e quella che la voce legge;
  - la risposta completa, con ogni passaggio, resta nello storico della run (pagina RUN, dettaglio della run);
  - quanto è più corta dipende dalla richiesta: per «chi sei?» le due coincidono;
  - se la versione parlata manca, si dice la prima frase e poi «il resto è nello storico della run»;
  - il Critic controlla che la versione parlata concordi con quella completa.

## Decision
1. **Il formato.**
   - Quando la risposta finale ha codice, formule, tabelle o elenchi, oppure supera le tre frasi, il worker la chiude con `<spoken>…</spoken>`: da una a tre frasi semplici, con l'esito, nella lingua dell'utente.
   - Una risposta breve e discorsiva non ha il blocco, e viene detta così com'è.
   - L'istruzione (`SPOKEN_INSTRUCTION` in `app/agent_engine/spoken.py`) fa parte del prompt di sistema del worker a ogni turno.
   - È volutamente corta: la prima versione, più lunga, alzava il costo medio della valutazione del 12,6%, sopra il 10% concesso dal cancello di rilascio. Con questa l'aumento è dell'8%.
2. **Il Critic** riceve il risultato con il blocco. Una nuova regola gli dice che quel blocco viene letto ad alta voce: se contraddice il resto o aggiunge fatti, la risposta è `RETRY` con `SPOKEN_MISMATCH`.
3. **Il runtime separa le due versioni** quando la run è accettata (`AgentRuntime._keep_spoken`).
   - Il risultato della run è la risposta completa, senza il blocco. Quella la vede lo storico, e quella va alla memoria episodica.
   - La versione parlata resta nello stato della run (`worker_context.spoken`).
   - Per la run del comando, non per un subagente, la versione parlata va anche all'orchestratore, in uno `SpokenSlot` aperto per ogni comando (`collecting_spoken`). È lo stesso schema della bozza (`streaming_answer`).
4. **La regola senza modello** (`spoken_answer`), quando il blocco manca:
   - una risposta breve (fino a 400 caratteri) senza codice, formule, tabelle o elenchi è detta tutta;
   - altrimenti si dice la prima frase, seguita da «Il resto è nello storico della run.» (in inglese «The rest is in the run's history.»), nella lingua dell'interfaccia.
5. **La risposta del comando.**
   - `transcription` è la versione parlata, ripulita per la voce come prima. L'audio, o la lettura frase per frase del Nucleo, parte da quella.
   - In più la risposta porta `run_id` e `full_in_run`: vero quando lo storico dice più della conversazione.
6. **La bozza** che il Nucleo mostra mentre il modello scrive (ADR-040) è la risposta completa. Non mostra mai il blocco parlato, nemmeno l'inizio del suo tag (`visible_draft`).
7. **Nel Nucleo.**
   - Sotto una risposta con `full_in_run` compare il link «Risposta completa, passo per passo, nello storico della run», che apre `/control-plane/runs/view?id=…`.
   - Riaprendo una conversazione dalla CRONOLOGIA, ogni turno mostra di nuovo la versione parlata e lo stesso link (`GET /api/conversations/{id}`: `answer` è la versione parlata, più `full_in_run`).
   - Le run salvate prima di Z2b mostrano il loro risultato, come prima.

8. **La voce durante il lavoro**, senza modello (`frontend/src/lib/nucleo/progressVoice.ts`), solo con la voce accesa:
   - **Inizio:** quando arriva un comando che il triage giudica lungo (`answer.class` con `guess: "long"`), il Nucleo dice subito «Ci lavoro.» (in inglese «Working on it.»). Un comando semplice non dice niente, perché la sua risposta arriva presto.
   - **Stato intermedio:** solo ai passi di un piano (ADR-047). Quando un passo comincia, il Nucleo dice «Passo 2 di 4:» seguito dall'inizio del passo (80 caratteri al massimo).
     - Ogni passo è detto una volta.
     - Un piano di un passo solo non viene annunciato.
     - Il piano di un subagente non viene annunciato.
   - **Fine:** è la risposta stessa, nella sua versione parlata.
   - **Precedenza:** una riga di avanzamento non interrompe mai ciò che si sta dicendo; se la voce è occupata, la riga si salta. La risposta invece interrompe la riga di avanzamento.

## Consequences
- Nessuna chiamata in più e nessuna attesa in più.
  - Il blocco costa qualche decina di token di uscita, e solo nelle risposte lunghe o tecniche.
  - Il Critic legge qualche riga in più di istruzioni.
- Il Critic può rimandare indietro una risposta giusta con una versione parlata sbagliata. È voluto: ciò che si sente deve essere vero quanto ciò che si legge.
- Un modello che ignora l'istruzione non rompe niente: decide la regola del punto 4.
- I subagenti possono scrivere il blocco: viene tolto dal loro risultato e non arriva all'utente.
