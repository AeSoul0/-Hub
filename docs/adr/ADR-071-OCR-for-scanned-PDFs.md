# ADR-071: Optional OCR for scanned PDFs (Z7)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z7: "More formats: Word, Excel and PowerPoint; optional OCR for scanned PDFs". The three formats are in ADR-070).

## Context
- A scanned PDF (receipts, signed contracts, old letters) has pages that are only images. The index found them with no text, so search never saw them.
- OCR costs time and CPU, and the PC has 7.7 GB of RAM: it must be optional.
- Adding Pillow or a Python OCR engine would weigh on every install.

## Decision
1. **`AEHUB_DOCUMENTS_OCR`** (`on`/`off`, default `off`), in DOCUMENTS → Working folder.
   - With `on`, a PDF page with no text is read by **Tesseract**, in Italian and English if those languages are installed (otherwise English only).
   - Tesseract is a separate program: installed in the backend's Docker image, with Italian; on Windows it is installed apart and put in the PATH; if OCR is on but Tesseract is missing, DOCUMENTS says so (`ocr.available` in `GET /api/documents`) and scans stay without text, with no error.
2. **Images are taken from the page with pypdf and the standard library** (`app/documents/ocr.py`):

   | Image | Handling |
   |---|---|
   | JPEG, JPEG 2000 | As they are |
   | Fax black and white (CCITT) | As the TIFF pypdf builds |
   | Raw pixels: 8-bit grey or RGB, 1-bit black and white | Written as a PNM image |
   | JBIG2, indexed colours, CMYK, images under 64 pixels (icons) | Skipped; at most 4 images per page |

3. **Tesseract runs as a separate process:** the image reaches it on its input, with no shell; each image has a 120 s limit; an error or a timeout give a page with no text, not a failed indexing.
4. **Re-reading:**
   - a scan indexed before, with no chunks and no errors, is read again at the first sync with OCR on;
   - if it has no text even with OCR, the file gets the error "no text found, also with OCR" and is not read again at every sync. Its new version will be.
5. **Citations** stay per page (`[doc: receipt.pdf#p1]`), as for other PDFs.

```mermaid
flowchart LR
    P[PDF page] --> T{Has text?}
    T -- yes --> I[Indexed]
    T -- no --> O{AEHUB_DOCUMENTS_OCR=on<br/>and Tesseract present?}
    O -- no --> E[No text, no error]
    O -- yes --> X[Images out with pypdf] --> TS["Tesseract, separate process,<br/>≤ 120 s per image"]
    TS -- text --> I
    TS -- "nothing" --> N["'no text found, also with OCR'<br/>not read again until it changes"]
```

## Consequences
- **Tests:** `tests/agent_engine/test_document_ocr.py` checks, with real Tesseract (installed in CI too), that the scanned page of `tests/fixtures/scanned-receipt.pdf` is read only with OCR on, that an already indexed scan is read again once and then left alone, and that search finds it and cites it; that a file with no text even with OCR is not read again; image extraction and the PNM conversion; Tesseract failing or timing out; the state in `GET /api/documents`.
- **`frontend/tests/memory.test.tsx`:** OCR turns on from DOCUMENTS and the notice shows when Tesseract is missing.
- **Risks:** the images come from external files and Tesseract decodes them with its own libraries. That is why OCR is off by default, runs as a separate process and has a time limit. The backend's Docker image grows by about 40 MB.
- **[PC] To try with real scans:** text quality, times and CPU use over many pages.
