# ADR-070: Word, Excel and PowerPoint in the documents (Z7)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z7, entry «More formats: Word, Excel and PowerPoint; optional OCR for scanned PDFs». This ADR covers the three formats; OCR has its own, ADR-071).

## Context
- The document index read text, Markdown and PDF. The most common home and work documents (contracts, account sheets, presentations) stayed out.
- `.docx`, `.xlsx` and `.pptx` are ZIP archives of XML (Office Open XML). They can be read with Python's standard library, with no new dependency: the backend stays light for a 7.7 GB PC.
- They are files that come from outside: an archive can blow up into gigabytes (ZIP bomb), and an XML can declare entities that expand.

## Decision
1. **`app/documents/office.py`** extracts the text with its structure:
   - **Word:** the body's paragraphs, a table row as «cell | cell», one per line. It is cited by lines, like a text file (`[doc: contract.docx#L3-9]`);
   - **PowerPoint:** the text of each slide. It is cited as a page, that is the slide (`[doc: talk.pptx#p3]`); empty slides give no chunks, but the others keep their number;
   - **Excel:** each sheet with its name, a row as «value | value» (shared strings, inline text, booleans). It is cited as a page, that is the sheet (`[doc: accounts.xlsx#p2]`); at most 20000 rows per file.
2. **Defensive reading:**
   - the archive cannot exceed 64 MB unpacked;
   - an XML part with `DOCTYPE` or `ENTITY` is refused (Office never writes them);
   - a broken archive or a missing part give a readable error;
   - the file appears in the list with its error, like an encrypted PDF, and the synchronisation goes on with the others.
3. **Where the new formats count:**
   - the index (`SUPPORTED_SUFFIXES`);
   - the upload from DOCUMENTS;
   - the description of the `search_documents` tool;
   - the agent's `read_file`, which reads the three formats as text («[slide 2]», «[sheet Expenses]»).

## Consequences
- **Tests:** `tests/agent_engine/test_office_documents.py` checks:
  - Word lines and tables, slides and sheets with their numbers;
  - indexing with the right citations;
  - the broken file in the error list;
  - refusing XML entities, ZIP bombs, invalid archives and missing parts;
  - `read_file`.
- **Formats not read:** the old `.doc`, `.xls` and `.ppt`, and the OpenDocument formats (`.odt`, `.ods`, `.odp`). If needed, the same structure extends to the OpenDocument ones, which are ZIPs of XML too.
- **Excel:** formulas, charts and formatting are not read, only the values stored in the cells. A date is a serial number, as Excel stores it.
- **[PC] To be tried with real** Word, Excel and PowerPoint files, large ones included.
