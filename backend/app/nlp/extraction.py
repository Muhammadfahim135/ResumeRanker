"""Turns an uploaded PDF, DOCX or plain text file into text in reading order.

Files are untrusted: type is decided by content, sizes are bounded, and every failure becomes an
`ExtractionError` with a message a recruiter can act on. The server calls this module through
`app.nlp.reader`, which runs it in a process of its own.
"""

import io
import math
import re
import threading
import unicodedata
import zipfile
from bisect import bisect_left
from dataclasses import dataclass, field

import docx
import pymupdf
from docx.oxml.ns import qn

from app.core.config import get_settings
from app.nlp import resources

pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)
_pdf_lock = threading.Lock()  # MuPDF must not be used from two threads at once

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
TEXT_MIME = "text/plain"
_MAX_UNZIPPED = 80 * 1024 * 1024
_MAX_TEXT = 200_000  # characters; a long CV has about 20,000
_MIN_TEXT = 60
_MIN_PAGE_TEXT = 40
# OCR draws the page first. A page or image of absurd size would ask for gigabytes of memory.
_OCR_DPI, _OCR_MIN_DPI = 220, 100
_OCR_MAX_PIXELS = 24_000_000
_IMAGE_MAX_PIXELS = 100_000_000


class ExtractionError(Exception):
    pass


@dataclass
class ExtractedDocument:
    text: str
    page_count: int = 1
    ocr_used: bool = False
    warnings: list[str] = field(default_factory=list)


def detect_type(data: bytes, name: str = "") -> str | None:
    """MIME type from the file's own bytes; the declared type is not trusted.

    Plain text has no signature, so it also needs a ".txt" name. A text file called "cv.pdf" is
    refused, because it is not what its name says.
    """
    if data[:1024].lstrip().startswith(b"%PDF-"):
        return PDF_MIME
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if "word/document.xml" in archive.namelist():
                    return DOCX_MIME
        except zipfile.BadZipFile:
            return None
    if name.lower().endswith(".txt") and _decode(data) is not None:
        return TEXT_MIME
    return None


def extract(data: bytes, kind: str | None = None) -> ExtractedDocument:
    """`kind` is the type found when the file was uploaded, needed only for plain text."""
    if not data:
        raise ExtractionError("The file is empty.")
    kind = detect_type(data, ".txt" if kind == TEXT_MIME else "")
    if kind == PDF_MIME:
        with _pdf_lock:
            document = _extract_pdf(data)
    elif kind == DOCX_MIME:
        document = _extract_docx(data)
    elif kind == TEXT_MIME:
        document = ExtractedDocument(_decode(data) or "")
    else:
        raise ExtractionError("This is not a readable PDF, DOCX or TXT file.")
    if len(document.text) > _MAX_TEXT:
        document.text = document.text[:_MAX_TEXT]
        document.warnings.append("The file is unusually long, so only the first part was read.")
    document.text = clean_text(document.text)
    if len(document.text) < _MIN_TEXT:
        raise ExtractionError(
            "No readable text was found. The file may be blank or a low-quality scan."
        )
    return document


def _decode(data: bytes) -> str | None:
    """Text in UTF-8, UTF-16 with a byte order mark, or Windows-1252; None for binary data."""
    encodings = ("utf-16",) if data[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252")
    for encoding in encodings:
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        return None if re.search(r"[\x00-\x08\x0e-\x1f]", text) else text
    return None


# --- Cleaning ----------------------------------------------------------------------------------

_BULLETS = re.compile(r"^[ \t]*[•●▪■◦○‣⁃∙·➢➤►✓✔❖\uf0b7\uf0a7\uf0d8»*–—-][ \t]+", re.MULTILINE)


def clean_text(text: str) -> str:
    """Normalise Unicode, bullets, dashes and whitespace without changing the wording."""
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"[\u200b-\u200f\u2060\ufeff\u00ad]", "", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x0b", "\n").replace("\x0c", "\n")
    text = re.sub(r"[‐‑‒–—―−]", "-", text)
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    text = "".join(c for c in text if c in "\n\t" or unicodedata.category(c) != "Cc")
    text = _BULLETS.sub("• ", text)
    # A bullet glyph alone on its line belongs to the next line.
    text = re.sub(r"^[ \t]*[•●▪■◦○·\uf0b7*-][ \t]*\n+(?=\S)", "• ", text, flags=re.MULTILINE)
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    text = re.sub(r" {2,}", "  ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


# --- PDF ---------------------------------------------------------------------------------------


def _extract_pdf(data: bytes) -> ExtractedDocument:
    try:
        pdf = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise ExtractionError("The PDF is damaged and cannot be opened.") from exc
    with pdf:
        if pdf.needs_pass:
            raise ExtractionError("The PDF is password protected. Upload an unlocked copy.")
        limit = get_settings().max_pdf_pages
        if pdf.page_count == 0:
            raise ExtractionError("The PDF has no pages.")
        if pdf.page_count > limit:
            raise ExtractionError(f"The PDF has {pdf.page_count} pages; the limit is {limit}.")
        warnings: list[str] = []
        pages: list[str] = []
        ocr_used = False
        for number, page in enumerate(pdf, start=1):
            try:
                text = _page_text(page)
                if len(text.strip()) < _MIN_PAGE_TEXT and (page.get_images() or not text.strip()):
                    dpi = _ocr_resolution(page)
                    if dpi is None:
                        warnings.append(f"Page {number} is too large to be read as a scan.")
                        pages.append(text)
                        continue
                    recognised = _ocr_page(page, dpi)
                    if recognised is None:
                        if page.get_images():
                            warnings.append(
                                f"Page {number} is an image and OCR is not set up on this server."
                            )
                    elif len(recognised.strip()) > len(text.strip()):
                        text, ocr_used = recognised, True
            except Exception as exc:
                raise ExtractionError(f"Page {number} of the PDF is damaged.") from exc
            pages.append(text)
        if ocr_used:
            warnings.append("Text was read from a scan. Check the extracted details for errors.")
        return ExtractedDocument("\n\n".join(pages), pdf.page_count, ocr_used, warnings)


def _ocr_resolution(page) -> int | None:
    """Dots per inch that keep the drawn page within the pixel limit, or None if none does."""
    if any(width * height > _IMAGE_MAX_PIXELS for _, _, width, height, *_ in page.get_images()):
        return None
    square_inches = page.rect.width * page.rect.height / 72**2
    dpi = min(_OCR_DPI, int(math.sqrt(_OCR_MAX_PIXELS / max(square_inches, 0.01))))
    return dpi if dpi >= _OCR_MIN_DPI else None


def _ocr_page(page, dpi: int) -> str | None:
    if not resources.ocr_available():
        return None
    settings = get_settings()
    textpage = page.get_textpage_ocr(
        language=settings.ocr_language, dpi=dpi, full=True, tessdata=str(resources.tessdata_dir())
    )
    return _page_text(page, textpage)


@dataclass
class _Line:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str


def _page_text(page, textpage=None) -> str:
    raw = page.get_text("dict", textpage=textpage, flags=pymupdf.TEXTFLAGS_TEXT)
    lines = []
    for block in raw["blocks"]:
        for line in block.get("lines", []):
            text = "".join(span["text"] for span in line["spans"])
            if text.strip():
                lines.append(_Line(*line["bbox"], text.strip()))
    if not lines:
        return ""
    split = _column_split(lines, page.rect.width)
    if split is None:
        return _join_rows(lines)

    # Full-width lines (a name banner, say) divide the page; within each part read the left
    # column to its end, then the right one.
    output, left, right = [], [], []

    def flush() -> None:
        for column in (left, right):
            if column:
                output.append(_join_rows(column))
                column.clear()

    for line in sorted(lines, key=lambda item: item.y0):
        if line.x1 <= split + 3:
            left.append(line)
        elif line.x0 >= split - 3:
            right.append(line)
        else:
            flush()
            output.append(line.text)
    flush()
    return "\n".join(output)


def _column_split(lines: list[_Line], width: float) -> float | None:
    """x position of the gutter if the page has two columns, else None."""
    best, best_crossing = None, 1.0
    for percent in range(24, 77, 2):
        x = width * percent / 100
        left = sum(line.x1 <= x + 3 for line in lines)
        right = sum(line.x0 >= x - 3 for line in lines)
        crossing = 1 - (left + right) / len(lines)
        if min(left, right) >= max(6, 0.18 * len(lines)) and crossing < min(0.12, best_crossing):
            best, best_crossing = x, crossing
    if best is None:
        return None
    # Right-aligned dates look like a column. A real one has text of its own: longer lines that
    # mostly do not sit on the same rows as the left side.
    right_lines = [line for line in lines if line.x0 >= best - 3]
    left_rows = sorted(line.y0 for line in lines if line.x1 <= best + 3)

    def has_neighbour(y: float) -> bool:
        at = bisect_left(left_rows, y)
        return any(abs(y - row) < 3 for row in left_rows[max(0, at - 1): at + 1])

    paired = sum(has_neighbour(line.y0) for line in right_lines)
    average_length = sum(len(line.text) for line in right_lines) / len(right_lines)
    if average_length < 24 and paired / len(right_lines) > 0.7:
        return None
    return best


def _join_rows(lines: list[_Line]) -> str:
    """Join fragments on the same visual row, and keep paragraph gaps as blank lines."""
    rows: list[list[_Line]] = []
    for line in sorted(lines, key=lambda item: (item.y0, item.x0)):
        if rows:
            anchor = rows[-1][0]
            height = max(anchor.y1 - anchor.y0, 1)
            if abs((line.y0 + line.y1) / 2 - (anchor.y0 + anchor.y1) / 2) < 0.45 * height:
                rows[-1].append(line)
                continue
        rows.append([line])
    output, previous = [], None
    for row in rows:
        row.sort(key=lambda item: item.x0)
        top, bottom = min(i.y0 for i in row), max(i.y1 for i in row)
        if previous is not None and top - previous > 0.9 * (bottom - top):
            output.append("")
        output.append("\t".join(item.text for item in row))
        previous = bottom
    return "\n".join(output)


# --- DOCX --------------------------------------------------------------------------------------


def _extract_docx(data: bytes) -> ExtractedDocument:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if sum(item.file_size for item in archive.infolist()) > _MAX_UNZIPPED:
            raise ExtractionError("The document is too large once unpacked.")
    try:
        document = docx.Document(io.BytesIO(data))
        parts: list[str] = []
        header = document.sections[0].header if document.sections else None
        if header is not None and not header.is_linked_to_previous:
            parts += [p.text for p in header.paragraphs if p.text.strip()]
        parts += _docx_blocks(document.element.body)
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError("The Word document is damaged and cannot be opened.") from exc
    return ExtractedDocument("\n".join(parts))


def _docx_blocks(element) -> list[str]:
    output: list[str] = []
    for child in element.iterchildren():
        if child.tag == qn("w:p"):
            text = _docx_paragraph(child)
            if text.strip() and child.find(f".//{qn('w:numPr')}") is not None:
                text = f"• {text.strip()}"
            output += text.split("\n")
            for box in child.iter(qn("w:txbxContent")):
                output += _docx_blocks(box)
        elif child.tag == qn("w:tbl"):
            for row in child.iterchildren(qn("w:tr")):
                cells = [_docx_blocks(cell) for cell in row.iterchildren(qn("w:tc"))]
                cells = [[line for line in cell if line.strip()] for cell in cells]
                if all(len(cell) <= 1 for cell in cells):
                    output.append("\t".join(cell[0] for cell in cells if cell))
                else:  # a layout table: read one cell after the other
                    for cell in cells:
                        output += [*cell, ""]
        elif child.tag == qn("w:sdt"):
            content = child.find(qn("w:sdtContent"))
            if content is not None:
                output += _docx_blocks(content)
    return output


def _docx_paragraph(paragraph) -> str:
    pieces = []
    for node in paragraph.iter():
        if any(parent.tag == qn("w:txbxContent") for parent in node.iterancestors()):
            continue
        if node.tag == qn("w:t"):
            pieces.append(node.text or "")
        elif node.tag == qn("w:tab") and node.getparent().tag == qn("w:r"):
            pieces.append("\t")
        elif node.tag in (qn("w:br"), qn("w:cr")):
            pieces.append("\n")
    return "".join(pieces)
