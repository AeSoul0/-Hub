"""
@file backend/app/documents/office.py
@description The text of Word, Excel and PowerPoint files (Z7, ADR-070).

The three are ZIP archives of XML (Office Open XML). They are read with the
standard library, without new dependencies:
- .docx: the paragraphs of the body, a table row as "cell | cell", one per
  line, cited by line like a text file ("L3-9");
- .pptx: the text of each slide, cited as a page ("p3" is slide 3);
- .xlsx: each sheet with its name, a row as "value | value", cited as a page
  ("p2" is the second sheet).

A file is content from outside, so it is read defensively: the archive may
not unpack to more than UNPACKED_LIMIT bytes (a ZIP bomb stops there), and
an XML part with a DOCTYPE is refused (Office never writes one; entity
expansion needs it).
"""

from __future__ import annotations

import io
import posixpath
import re
import zipfile
import zlib
from typing import Dict, List, Tuple
from xml.etree import ElementTree

OFFICE_SUFFIXES = frozenset({".docx", ".xlsx", ".pptx"})
UNPACKED_LIMIT = 64 * 1024 * 1024
MAX_ROWS = 20000

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_SLIDE = re.compile(r"ppt/slides/slide(\d+)\.xml$")


class OfficeFileError(ValueError):
    """The file is not a readable Office document."""


class _Package:
    def __init__(self, data: bytes) -> None:
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as error:
            raise OfficeFileError("not a valid Office file") from error
        if sum(info.file_size for info in self.zip.infolist()) > UNPACKED_LIMIT:
            raise OfficeFileError("the file unpacks to too much data")
        self.names = set(self.zip.namelist())

    def xml(self, name: str) -> ElementTree.Element:
        if name not in self.names:
            raise OfficeFileError(f"missing part {name}")
        try:
            raw = self.zip.read(name)
        except (zipfile.BadZipFile, zlib.error, EOFError) as error:
            raise OfficeFileError(f"damaged part {name}") from error
        upper = raw.upper()
        if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
            raise OfficeFileError("an XML part declares a DOCTYPE")
        try:
            # A part with a DOCTYPE or an entity was refused above, so there is
            # nothing to expand; expat resolves no external entity.
            return ElementTree.fromstring(raw)  # nosec B314
        except ElementTree.ParseError as error:
            raise OfficeFileError(f"unreadable part {name}") from error


def _clean(text: str) -> str:
    return " ".join(text.replace("\x00", "").split())


def _paragraph(element: ElementTree.Element) -> str:
    parts: List[str] = []
    for node in element.iter():
        if node.tag == f"{_W}t" and node.text:
            parts.append(node.text)
        elif node.tag in (f"{_W}tab",):
            parts.append(" ")
        elif node.tag in (f"{_W}br", f"{_W}cr"):
            parts.append(" ")
    return _clean("".join(parts))


def docx_lines(data: bytes) -> List[str]:
    """The lines of a Word document: paragraphs, and table rows as "a | b"."""
    body = _Package(data).xml("word/document.xml").find(f"{_W}body")
    lines: List[str] = []
    if body is None:
        return lines
    for block in body:
        if block.tag == f"{_W}p":
            lines.append(_paragraph(block))
        elif block.tag == f"{_W}tbl":
            for row in block.iter(f"{_W}tr"):
                cells = [
                    " ".join(_paragraph(p) for p in cell.iter(f"{_W}p")).strip()
                    for cell in row.iter(f"{_W}tc")
                ]
                if any(cells):
                    lines.append(" | ".join(cells))
    return lines


def pptx_slides(data: bytes) -> List[str]:
    """The text of each slide, in slide order."""
    package = _Package(data)
    numbered = sorted(
        (int(match.group(1)), name) for name in package.names if (match := _SLIDE.match(name))
    )
    slides: List[str] = []
    for _, name in numbered:
        paragraphs = [
            _clean("".join(node.text or "" for node in paragraph.iter(f"{_A}t")))
            for paragraph in package.xml(name).iter(f"{_A}p")
        ]
        slides.append("\n".join(text for text in paragraphs if text))
    return slides


def _cell_value(cell: ElementTree.Element, shared: List[str]) -> str:
    kind = cell.get("t")
    if kind == "inlineStr":
        return _clean("".join(node.text or "" for node in cell.iter(f"{_S}t")))
    value = cell.findtext(f"{_S}v") or ""
    if kind == "s":
        try:
            return shared[int(value)]
        except (ValueError, IndexError):
            return ""
    if kind == "b":
        return "TRUE" if value == "1" else "FALSE"
    return _clean(value)


def xlsx_sheets(data: bytes) -> List[Tuple[str, str]]:
    """(name, text) of each sheet, in workbook order; a row is "a | b | c"."""
    package = _Package(data)
    shared: List[str] = []
    if "xl/sharedStrings.xml" in package.names:
        shared = [
            _clean("".join(node.text or "" for node in item.iter(f"{_S}t")))
            for item in package.xml("xl/sharedStrings.xml").iter(f"{_S}si")
        ]
    targets: Dict[str, str] = {}
    if "xl/_rels/workbook.xml.rels" in package.names:
        for rel in package.xml("xl/_rels/workbook.xml.rels").iter(f"{_REL}Relationship"):
            target = rel.get("Target", "")
            path = (
                target.lstrip("/")
                if target.startswith("/")
                else posixpath.normpath(posixpath.join("xl", target))
            )
            targets[rel.get("Id", "")] = path

    sheets: List[Tuple[str, str]] = []
    rows_left = MAX_ROWS
    for sheet in package.xml("xl/workbook.xml").iter(f"{_S}sheet"):
        part = targets.get(sheet.get(f"{_R}id", ""), "")
        if part not in package.names:
            continue
        rows: List[str] = []
        for row in package.xml(part).iter(f"{_S}row"):
            if rows_left <= 0:
                break
            values = [_cell_value(cell, shared) for cell in row.iter(f"{_S}c")]
            if any(values):
                rows.append(" | ".join(values))
                rows_left -= 1
        sheets.append((sheet.get("name", ""), "\n".join(rows)))
    return sheets


def office_text(suffix: str, data: bytes) -> str:
    """The whole text of an Office file, for reading it as a file."""
    if suffix == ".docx":
        return "\n".join(docx_lines(data))
    if suffix == ".pptx":
        return "\n\n".join(
            f"[slide {number}]\n{text}" for number, text in enumerate(pptx_slides(data), start=1)
        )
    if suffix == ".xlsx":
        return "\n\n".join(f"[sheet {name}]\n{text}" for name, text in xlsx_sheets(data))
    raise OfficeFileError(f"not an Office suffix: {suffix}")
