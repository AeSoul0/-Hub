# ADR-071: OCR facoltativo dei PDF scansionati (Z7)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z7, voce «Più formati: Word, Excel e PowerPoint; OCR facoltativo per i PDF scansionati». I tre formati sono in ADR-070).

## Context
- Un PDF scansionato (ricevute, contratti firmati, vecchie lettere) ha pagine che sono solo immagini. L'indice le trovava senza testo, quindi la ricerca non le vedeva mai.
- L'OCR costa tempo e CPU, e il PC ha 7,7 GB di RAM: deve essere facoltativo.
- Aggiungere Pillow o un motore OCR in Python appesantirebbe tutte le installazioni.

## Decision
1. **`AEHUB_DOCUMENTS_OCR`** (`on`/`off`, predefinito `off`), in DOCUMENTI → Cartella di lavoro.
   - Con `on`, una pagina PDF senza testo viene letta da **Tesseract**, in italiano e in inglese se quelle lingue sono installate (altrimenti solo in inglese).
   - Tesseract è un programma separato:
     - è installato nell'immagine Docker del backend, con l'italiano;
     - su Windows si installa a parte e si mette nel PATH;
     - se l'OCR è attivo ma Tesseract manca, DOCUMENTI lo dice (`ocr.available` in `GET /api/documents`) e le scansioni restano senza testo, senza errori.
2. **Le immagini si estraggono dalla pagina con pypdf e la libreria standard** (`app/documents/ocr.py`):
   - JPEG e JPEG 2000 così come sono;
   - il bianco e nero dei fax (CCITT) come il TIFF che pypdf costruisce;
   - i pixel grezzi, in grigio o RGB a 8 bit oppure in bianco e nero a 1 bit, scritti come immagine PNM;
   - si saltano JBIG2, i colori indicizzati, CMYK e le immagini sotto i 64 pixel (icone), con al massimo 4 immagini per pagina.
3. **Tesseract gira come processo separato:**
   - l'immagine gli arriva sull'ingresso, senza shell;
   - ogni immagine ha un limite di 120 s;
   - un errore o un tempo scaduto danno una pagina senza testo, non un fallimento dell'indicizzazione.
4. **Riletture:**
   - una scansione indicizzata prima, senza pezzi e senza errori, viene riletta alla prima sincronizzazione con l'OCR attivo;
   - se anche con l'OCR non ha testo, il file riceve l'errore «no text found, also with OCR» e non viene riletto a ogni sincronizzazione. Lo sarà la sua versione nuova.
5. **Le citazioni** restano per pagina (`[doc: ricevuta.pdf#p1]`), come per gli altri PDF.

## Consequences
- **Test:** `tests/agent_engine/test_document_ocr.py` controlla:
  - con Tesseract vero (installato anche nella CI): la pagina scansionata di `tests/fixtures/scanned-receipt.pdf` si legge solo con l'OCR attivo, la scansione già indicizzata si rilegge una volta e poi resta ferma, la ricerca la trova e la cita;
  - senza testo anche con l'OCR, il file non viene riletto;
  - l'estrazione delle immagini e la conversione in PNM;
  - Tesseract che fallisce o scade;
  - lo stato in `GET /api/documents`.
- **`frontend/tests/memory.test.tsx`:** l'OCR si attiva da DOCUMENTI e l'avviso compare quando Tesseract manca.
- **Rischi:**
  - le immagini vengono da file esterni e Tesseract le decodifica con le sue librerie. Per questo l'OCR è spento per default, gira come processo separato e ha un limite di tempo;
  - l'immagine Docker del backend cresce di circa 40 MB.
- **[PC] Da provare con scansioni vere:** qualità del testo, tempi e uso della CPU su molte pagine.
