# ADR-076: La misura delle prestazioni, con un comando (Z9)

## Status
**Accepted** (2026-12-03; Roadmap 3, punto Z9, voci:
- «Script di misura di RAM, CPU e tempi di Z1, da lanciare con un comando: gira in CI e, [PC], sul PC dell'utente»;
- «Sotto carico: 10 comandi insieme, entro i tempi di Z1»;
- «Avvio a freddo: si misura il tempo della prima risposta dopo `up`, e i modelli locali vengono caricati quando servono».)

## Context
- Z1 (ADR-048) ha dato a ogni classe di comando una promessa: istantaneo entro 0,3 s; semplice, con il primo segno entro 1,5 s; con strumenti entro 2 s; agentico entro 5 s. Misura i tempi dei comandi veri in SISTEMA → Tempi delle risposte.
- Mancava una misura ripetibile, uguale in CI e sul PC, del tempo che ÆHub aggiunge di suo, separato da quello del modello: è la parte che il codice controlla. Mancava anche una prova sotto carico, e la memoria e la CPU non si guardavano.

## Decision
1. **`python evals/run_perf.py`** (`backend/app/evaluation/perf.py`) fa girare il motore vero:
   - runtime, Tool Gateway, guardrail, Critic, audit e memoria;
   - con un modello scritto che risponde subito, e su un database SQLite. Per i comandi in parallelo il database è un file, con una connessione per thread, come il pool di PostgreSQL.
2. **Cosa misura:**
   - ogni classe di Z1, 12 volte di fila:
     - semplice: una risposta;
     - con strumenti: uno strumento;
     - agentico: un piano di tre passi con due strumenti;
     - istantaneo: due timer, uno in italiano e uno in inglese;
   - **sotto carico:** 10 comandi delle tre classi insieme;
   - **avvio a freddo:** il primo comando del motore appena creato, il tempo dall'avvio del processo alla fine del primo comando, e quali modelli locali sono in memoria (embedder, voce), che devono essere nessuno;
   - la memoria (RSS) del processo, quanto cresce durante la misura, e il tempo di CPU per comando.
3. **Il gate** (passo «Performance Gate» della CI) fallisce se:
   - il 95° percentile di ÆHub da solo supera **il 20% della promessa** della sua classe, perché il resto è del modello. Un comando istantaneo non ha modello, quindi può usare tutta la sua promessa;
   - un comando sotto carico supera la promessa intera della sua classe;
   - il primo comando dopo l'avvio supera 1,5 s, oppure all'avvio è già caricato un modello locale;
   - la memoria supera 700 MB, o cresce di più di 120 MB durante la misura.
4. **Sul PC:** `python scripts/aehub.py perf`, con lo stack acceso. Non manda comandi ai modelli, quindi non costa nulla:
   - fa la stessa misura dentro il container del backend, sull'hardware del PC;
   - legge RAM e CPU di ogni container con `docker stats`;
   - accede con la chiave del keyring, senza mai stamparla, e legge i tempi dei comandi veri dati finora (`GET /api/system/timings`) contro le promesse, voce compresa.
5. **Problema emerso:** la prima versione della prova sotto carico usava la connessione SQLite in memoria della suite degli agenti, che è una sola. Usata da più thread, SQLite dava «bad parameter or other API misuse», e il richiamo della memoria veniva saltato. È un limite della prova e non del prodotto: il prodotto usa PostgreSQL con un pool. La suite ora ha un database su file quando servono comandi in parallelo (`eval_environment(concurrent=True)`), e ha anche la tabella delle impostazioni, che prima mancava e produceva un avviso.

6. **Su Windows** la cartella del database va cancellata dopo che il motore ha chiuso le sue connessioni: Windows non cancella un file aperto. Il modulo dei dispositivi di casa legge il database già quando viene registrato, quindi la suite sostituisce il database prima di registrare le skill. Prima tentava di raggiungere il PostgreSQL vero e aspettava la scadenza del tempo.

## Consequences
- **Misura di oggi** (container della CI, 95° percentile):

  | Classe | ÆHub da solo | Quota consentita |
  | --- | --- | --- |
  | istantaneo | 0,014 s | 0,3 s |
  | semplice | 0,04 s | 0,3 s |
  | con strumenti | 0,06 s | 0,4 s |
  | agentico | 0,16 s | 1,0 s |

  - Dieci comandi insieme finiscono in 0,7 s.
  - La memoria è a 104 MB.
  - Il primo comando dopo l'avvio impiega 0,08 s, senza modelli locali caricati.
- **Test:** `tests/unit/test_perf.py` controlla:
  - una misura breve che rispetta ogni promessa;
  - il gate che vede ogni tipo di sforamento;
  - il comando `perf` del launcher, che legge i container e i tempi veri e non stampa la chiave.
- **[PC] Da lanciare sul PC dell'utente:** `python scripts/aehub.py perf`, con i modelli veri e i 7,7 GB di RAM.
- **Fuori da questa misura:** il tempo di avvio dei container dopo `up`, cioè build, PostgreSQL e Redis, dipende da Docker e dal disco. Il launcher lo vede già con il controllo di salute del backend.
- **Correzione (2026-12-03): un giro di riscaldamento per classe.** Prima del conteggio ogni classe fa un giro non misurato. Il primo `tools` pagava il caricamento del proprio percorso (0,107 s contro 0,05 s a regime): con 2 ripetizioni su Windows quel solo campione era il 95° percentile e sforava. L'avvio a freddo resta misurato a parte, e i giri di riscaldamento entrano nel calcolo della CPU per comando. Il budget non cambia.
