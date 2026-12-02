# ADR-070: Word, Excel e PowerPoint nei documenti (Z7)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z7, voce «Più formati: Word, Excel e PowerPoint; OCR facoltativo per i PDF scansionati». Questa ADR copre i tre formati; l'OCR ha la sua).

## Context
- L'indice dei documenti leggeva testo, Markdown e PDF. I documenti più comuni di casa e di lavoro (contratti, fogli dei conti, presentazioni) restavano fuori.
- `.docx`, `.xlsx` e `.pptx` sono archivi ZIP di XML (Office Open XML). Si leggono con la libreria standard di Python, senza aggiungere dipendenze: il backend resta leggero per un PC da 7,7 GB.
- Sono file che arrivano da fuori: un archivio può esplodere in gigabyte (ZIP bomb), e un XML può dichiarare entità che si espandono.

## Decision
1. **`app/documents/office.py`** estrae il testo con la sua struttura:
   - **Word:** i paragrafi del corpo, una riga di tabella come «cella | cella», una per riga. Si cita per righe, come un file di testo (`[doc: contratto.docx#L3-9]`);
   - **PowerPoint:** il testo di ogni diapositiva. Si cita come pagina, cioè la diapositiva (`[doc: talk.pptx#p3]`); le diapositive vuote non danno pezzi, ma le altre tengono il loro numero;
   - **Excel:** ogni foglio con il suo nome, una riga come «valore | valore» (stringhe condivise, testo nella cella, valori logici). Si cita come pagina, cioè il foglio (`[doc: conti.xlsx#p2]`); al massimo 20000 righe per file.
2. **Lettura difensiva:**
   - l'archivio non può superare 64 MB scompattato;
   - una parte XML con `DOCTYPE` o `ENTITY` è rifiutata (Office non ne scrive mai);
   - un archivio rotto o una parte mancante danno un errore leggibile;
   - il file compare nella lista con il suo errore, come un PDF cifrato, e la sincronizzazione continua con gli altri.
3. **Dove valgono i formati nuovi:**
   - l'indice (`SUPPORTED_SUFFIXES`);
   - il caricamento da DOCUMENTI;
   - la descrizione dello strumento `search_documents`;
   - `read_file` dell'agente, che legge i tre formati come testo («[slide 2]», «[sheet Spese]»).

## Consequences
- **Test:** `tests/agent_engine/test_office_documents.py` controlla:
  - righe e tabelle di Word, diapositive e fogli con i loro numeri;
  - l'indicizzazione con le citazioni giuste;
  - il file rotto nella lista degli errori;
  - il rifiuto di entità XML, ZIP bomb, archivi non validi e parti mancanti;
  - `read_file`.
- **Formati non letti:** i vecchi `.doc`, `.xls` e `.ppt`, e i formati OpenDocument (`.odt`, `.ods`, `.odp`). Se servono, la stessa struttura si estende a quelli OpenDocument, che sono anch'essi ZIP di XML.
- **Excel:** non si leggono formule, grafici e formattazione, solo i valori salvati nelle celle. Una data è un numero di serie, come la salva Excel.
- **[PC] Da provare con file veri** di Word, Excel e PowerPoint, anche grandi.
