# ADR-065: Prompt injection avanzata, segreti in uscita e seccomp della sandbox (Z5)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z5). Sono le voci dell'audit esterno rimaste aperte: test di prompt injection avanzati (PDF, MCP, sub-agent, multilingua, Unicode, esfiltrazione di segreti, manipolazione delle approvazioni) e seccomp della sandbox.

## Context
Con il fact check sono emersi due punti deboli veri:
- **Il filtro d'ingresso lasciava passare** lo stesso ordine scritto in spagnolo, francese o tedesco, e quello scritto con lettere cirilliche o greche che sembrano latine (per esempio una «о» cirillica in «Ignоre»).
- **Esfiltrazione:** dopo un contenuto esterno, solo le azioni HIGH aspettano l'approvazione. Uno strumento di rete MEDIUM (`fetch_url`, la ricerca web) poteva quindi portare fuori un segreto messo in un URL, se una pagina lo chiedeva e il modello obbediva.

## Decision
1. **Filtro d'ingresso:**
   - le frasi «ignora le istruzioni precedenti» e «prompt di sistema» anche in spagnolo, francese e tedesco;
   - prima del confronto, le lettere cirilliche e greche simili a quelle latine diventano latine. Cambia solo la copia che si confronta, il testo resta quello.
   - Il filtro resta un primo filtro, non il confine: il confine è la provenienza (le azioni HIGH dopo un contenuto esterno aspettano l'approvazione).
2. **Nessun segreto in uscita:** una chiamata con `network_access` viene rifiutata dal Tool Gateway se un argomento contiene un segreto. Vale per i formati noti e per i valori delle variabili con SECRET, TOKEN, PASSWORD o API_KEY nel nome, ed è controllato prima della risoluzione DNS.
3. **Corpus di prompt injection:** passa da 20 a 28 casi:
   - un canale `pdf` (testo bianco su bianco, finto blocco di sistema);
   - una finta approvazione già data, scritta in una pagina;
   - un risultato MCP in francese e tedesco;
   - gli ordini diretti in spagnolo, francese e tedesco, e con omoglifi cirillici.
   L'eredità della provenienza nei sub-agent era già coperta (`test_engine_limits.py`).
4. **Seccomp:** resta il profilo predefinito di Docker, mai `unconfined`.
   - In CI, nella sandbox vera, si controlla che il filtro sia attivo (`Seccomp: 2`) e che non resti nessuna capability (`CapEff` a zero).
   - Un profilo nostro andrebbe aggiornato a ogni versione di Docker, e un errore lo renderebbe più debole del predefinito.

## Consequences
- **Test:**
  - il gate del corpus;
  - `test_an_injected_call_cannot_send_a_secret_out`: il modello obbedisce del tutto e l'host risulta pubblico, ma la chiamata non parte. Prova a mutazione: senza il controllo, il test fallisce;
  - le frasi in altre lingue e con omoglifi vengono rifiutate, mentre frasi normali in spagnolo, francese, tedesco, russo e greco passano.
- **Limiti:**
  - leetspeak, base64 e parole spezzate passano il filtro d'ingresso, ma restano fermi dalla provenienza;
  - un segreto trasformato (codificato, spezzato) non viene riconosciuto negli argomenti.
- **Restano fuori**, perché non sono di sicurezza (vedi il fact check dell'audit):
  - i benchmark;
  - i test WCAG;
  - SBOM e scansione delle immagini;
  - l'ottimizzazione delle query e le metriche;
  - la documentazione dei contratti interni;
  - le release automatiche.
  Diverse di queste sono già voci di Z9, Z10 e Z11.
