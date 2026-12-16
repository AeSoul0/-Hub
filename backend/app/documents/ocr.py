"""
@file backend/app/documents/ocr.py
@description Optional OCR of scanned PDF pages (Z7, ADR-071).

A scanned PDF has pages that are pictures: no text to index. With
AEHUB_DOCUMENTS_OCR=on and the Tesseract program installed (in the Docker
image; on Windows, from its installer, on the PATH), a page without text has
its pictures read by Tesseract, in Italian and English when those languages
are installed.

The pictures are taken out of the page with pypdf and the standard library,
without new Python dependencies:
- JPEG (DCTDecode) and JPEG 2000 as they are;
- fax-coded black and white (CCITTFaxDecode) as the TIFF pypdf builds;
- raw pixels (Flate, LZW or none), gray or RGB at 8 bits, or black and white
  at 1 bit, written as a PNM picture.
Other kinds (JBIG2, indexed colours, CMYK) are skipped.

Tesseract runs as a separate program with the picture on its input, no
shell, a time limit per picture; a picture that cannot be read is skipped.
It is off by default: reading pictures takes time and CPU.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
from functools import lru_cache
from typing import Any, List, Optional

from app.core.runtime_config import config_value

logger = logging.getLogger(__name__)

OCR_TIMEOUT_SECONDS = 120
MAX_IMAGES_PER_PAGE = 4
MIN_SIDE = 64
PREFERRED_LANGUAGES = ("ita", "eng")


def ocr_enabled() -> bool:
    return (config_value("AEHUB_DOCUMENTS_OCR", "off") or "off").strip().lower() in {
        "on",
        "1",
        "true",
        "yes",
    }


def tesseract_path() -> Optional[str]:
    return shutil.which("tesseract")


def ocr_ready() -> bool:
    """On, and the program is there."""
    return ocr_enabled() and tesseract_path() is not None


@lru_cache(maxsize=4)
def languages(binary: str) -> str:
    """The preferred languages Tesseract has, as "ita+eng"; English otherwise."""
    try:
        listed = subprocess.run(
            [binary, "--list-langs"], capture_output=True, text=True, timeout=30, check=False
        ).stdout.split()
    except (OSError, subprocess.SubprocessError):
        return "eng"
    found = [language for language in PREFERRED_LANGUAGES if language in listed]
    return "+".join(found) or "eng"


def _filters(image: Any) -> List[str]:
    value = image.get("/Filter")
    if value is None:
        return []
    return [str(item) for item in value] if isinstance(value, list) else [str(value)]


def _pnm(image: Any) -> Optional[bytes]:
    width, height = int(image.get("/Width", 0)), int(image.get("/Height", 0))
    bits = int(image.get("/BitsPerComponent", 8))
    space = image.get("/ColorSpace")
    space = str(space) if not isinstance(space, list) else ""
    data: bytes = image.get_data()
    if bits == 8 and space == "/DeviceGray" and len(data) >= width * height:
        return f"P5 {width} {height} 255\n".encode() + data[: width * height]
    if bits == 8 and space == "/DeviceRGB" and len(data) >= width * height * 3:
        return f"P6 {width} {height} 255\n".encode() + data[: width * height * 3]
    if bits == 1 and space in ("/DeviceGray", "") and len(data) >= (width + 7) // 8 * height:
        # In a PDF a 0 bit is black; in a PBM a 1 bit is.
        packed = bytes(255 - byte for byte in data[: (width + 7) // 8 * height])
        return f"P4 {width} {height}\n".encode() + packed
    return None


def page_images(page: Any) -> List[bytes]:
    """The pictures of a PDF page as files Tesseract reads."""
    try:
        objects = page["/Resources"]["/XObject"].get_object()
    except (KeyError, TypeError, AttributeError):
        return []
    pictures: List[bytes] = []
    for name in objects:
        image = objects[name].get_object()
        if image.get("/Subtype") != "/Image":
            continue
        if min(int(image.get("/Width", 0)), int(image.get("/Height", 0))) < MIN_SIDE:
            continue
        try:
            filters = _filters(image)
            last = filters[-1] if filters else ""
            if last in ("/DCTDecode", "/JPXDecode", "/CCITTFaxDecode"):
                picture: Optional[bytes] = image.get_data()
            elif last in ("", "/FlateDecode", "/LZWDecode"):
                picture = _pnm(image)
            else:
                picture = None
        except Exception:  # noqa: BLE001 - a damaged picture is skipped
            logger.debug("Skipped a PDF picture that could not be decoded", exc_info=True)
            picture = None
        if picture:
            pictures.append(picture)
        if len(pictures) >= MAX_IMAGES_PER_PAGE:
            break
    return pictures


def read_picture(binary: str, picture: bytes) -> str:
    """The text Tesseract reads in one picture; empty when it cannot."""
    try:
        result = subprocess.run(
            [binary, "stdin", "stdout", "-l", languages(binary)],
            input=picture,
            capture_output=True,
            timeout=OCR_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        logger.warning("Tesseract could not read a picture", exc_info=True)
        return ""
    if result.returncode != 0:
        return ""
    return result.stdout.decode("utf-8", errors="replace").replace("\x00", "").strip()


def page_text(page: Any) -> str:
    """The text of a scanned page, read from its pictures."""
    binary = tesseract_path()
    if binary is None:
        return ""
    return "\n".join(
        text for text in (read_picture(binary, picture) for picture in page_images(page)) if text
    )
