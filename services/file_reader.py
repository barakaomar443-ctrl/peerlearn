"""
Turn an uploaded file into something the AI assistant can read. Free and offline: no paid
service is used, files are parsed on the server.

`read_upload(name, data)` returns a dict:

    name, size        the original file name and its size in bytes
    kind              "text"   extracted text (documents, code, spreadsheets, archives...)
                      "image"  a resized JPEG the vision model can look at
                      "binary" nothing readable (audio, video, unknown formats)
    text              extracted text ("" unless kind == "text"), capped at HARD_TEXT_CAP
    chars             length of the full extracted text before the cap
    image             {"mime", "b64", "bytes"} for images, else None
    note              short code explaining a problem, or "": see NOTES

Supported: plain text and source code of any language, Markdown, CSV/TSV, JSON, XML, HTML,
logs, Jupyter notebooks, PDF (with a text layer), Word (.docx), PowerPoint (.pptx), Excel
(.xlsx/.xlsm), ZIP file lists, and images (PNG, JPG, GIF, WEBP, BMP).
"""

import base64
import io
import json
import re
import zipfile
import xml.etree.ElementTree as ET

MAX_BYTES = 15 * 1024 * 1024        # larger uploads are refused
HARD_TEXT_CAP = 60_000              # chars kept per file; the chat trims further to its budget
IMAGE_MAX_SIDE = 1280
MAX_PDF_PAGES = 80
MAX_SHEET_ROWS = 300
MAX_SHEET_COLS = 40

# Codes the page turns into translated messages.
NOTES = {
    "too_large": "This file is too large for the assistant (limit 15 MB).",
    "empty": "This file is empty.",
    "scanned_pdf": "This PDF has no selectable text (probably a scan). Attach its pages as photos instead.",
    "pdf_as_images": "This PDF has no selectable text, so the assistant looks at its first pages as images (needs an AI that can see images).",
    "encrypted": "This file is password protected, so it cannot be read.",
    "legacy_office": "Old Office formats (.doc, .ppt, .xls) are not supported. Save the file as .docx, .pptx or .xlsx.",
    "unsupported": "The assistant cannot read this type of file. It only knows its name and size.",
    "av": "Audio and video files cannot be read yet. Attach a transcript or screenshots instead.",
    "image_error": "This image could not be opened.",
    "error": "This file could not be read (it may be damaged).",
    "missing_library": "A reader library is missing on the server. Run: pip install -r requirements.txt",
}

TEXT_EXTENSIONS = {
    ".txt", ".md", ".markdown", ".rst", ".csv", ".tsv", ".json", ".jsonl", ".xml", ".yaml", ".yml",
    ".toml", ".ini", ".cfg", ".conf", ".env", ".log", ".sql", ".html", ".htm", ".css", ".scss",
    ".js", ".jsx", ".ts", ".tsx", ".py", ".java", ".c", ".h", ".cpp", ".hpp", ".cc", ".cs", ".go",
    ".rs", ".rb", ".php", ".swift", ".kt", ".kts", ".dart", ".r", ".m", ".sh", ".bash", ".bat",
    ".ps1", ".lua", ".pl", ".scala", ".vb", ".asm", ".tex", ".bib", ".srt", ".vtt", ".gitignore",
}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
AV_EXTENSIONS = {".mp3", ".wav", ".ogg", ".m4a", ".flac", ".aac", ".mp4", ".webm", ".mov", ".m4v", ".avi", ".mkv"}
LEGACY_OFFICE = {".doc", ".ppt", ".xls", ".rtf", ".odt"}


def _ext(name: str) -> str:
    dot = name.rfind(".")
    return name[dot:].lower() if dot != -1 else ""


def _result(name, size, kind="binary", text="", image=None, note="", chars=None):
    return {"name": name, "size": size, "kind": kind, "text": text[:HARD_TEXT_CAP],
            "chars": len(text) if chars is None else chars, "image": image, "note": note}


def _decode(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    try:
        return data.decode("cp1256")        # Arabic Windows files
    except UnicodeDecodeError:
        return data.decode("latin-1", "replace")


def _looks_like_text(data: bytes) -> bool:
    sample = data[:4096]
    if b"\x00" in sample:
        return False
    try:
        sample.decode("utf-8")
        return True
    except UnicodeDecodeError:
        # a UTF-8 character can be cut at the sample boundary
        try:
            sample[:-3].decode("utf-8")
            return True
        except UnicodeDecodeError:
            return False


# ---------------------------------------------------------------------------
# Format readers (each returns text, or raises)
# ---------------------------------------------------------------------------
PDF_IMAGE_PAGES = 4


def _pdf_text_pymupdf(data: bytes):
    """Text per page with PyMuPDF (handles more PDFs than pypdf), plus rendered page images."""
    import pymupdf

    doc = pymupdf.open(stream=data, filetype="pdf")
    try:
        if doc.needs_pass and not doc.authenticate(""):
            return None, [], "encrypted"
        parts = []
        for number, page in enumerate(doc, 1):
            if number > MAX_PDF_PAGES:
                parts.append(f"[Only the first {MAX_PDF_PAGES} of {len(doc)} pages were read.]")
                break
            text = page.get_text().strip()
            if text:
                parts.append(f"--- Page {number} ---\n{text}")
        pages = []
        if not parts:        # scanned or text drawn as pictures: render pages for a vision model
            for page in list(doc)[:PDF_IMAGE_PAGES]:
                png = page.get_pixmap(dpi=110).tobytes("png")
                pages.append(_prepare_image(png))
        return "\n\n".join(parts), pages, ""
    finally:
        doc.close()


def _pdf_text_pypdf(data: bytes) -> tuple[str, str]:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        try:
            if not reader.decrypt(""):
                return "", "encrypted"
        except Exception:
            return "", "encrypted"
    parts = []
    for number, page in enumerate(reader.pages[:MAX_PDF_PAGES], 1):
        text = (page.extract_text() or "").strip()
        if text:
            parts.append(f"--- Page {number} ---\n{text}")
    if len(reader.pages) > MAX_PDF_PAGES and parts:
        parts.append(f"[Only the first {MAX_PDF_PAGES} of {len(reader.pages)} pages were read.]")
    return "\n\n".join(parts), ""


def _read_pdf(data: bytes):
    """Returns (text, note, page_images)."""
    try:
        text, pages, note = _pdf_text_pymupdf(data)
        if note:
            return "", note, []
        if text:
            return text, "", []
        if pages:
            return "", "pdf_as_images", pages
    except ImportError:
        pass
    except Exception:
        pass                      # damaged for MuPDF: try the pure-Python reader below
    text, note = _pdf_text_pypdf(data)
    if note:
        return "", note, []
    return (text, "", []) if text.strip() else ("", "scanned_pdf", [])


def _xml_text(raw: bytes, paragraph_tag: str, text_tag: str) -> list[str]:
    root = ET.fromstring(raw)
    lines = []
    for para in root.iter(paragraph_tag):
        chunk = "".join(node.text or "" for node in para.iter(text_tag))
        if chunk.strip():
            lines.append(chunk)
    return lines


_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def _read_docx(data: bytes) -> tuple[str, str]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if "word/document.xml" not in z.namelist():
            return "", "error"
        lines = _xml_text(z.read("word/document.xml"), _W + "p", _W + "t")
    return "\n".join(lines), ""


def _read_pptx(data: bytes) -> tuple[str, str]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        slides = sorted(
            (n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
            key=lambda n: int(re.findall(r"\d+", n)[-1]),
        )
        parts = []
        for number, slide in enumerate(slides, 1):
            lines = _xml_text(z.read(slide), _A + "p", _A + "t")
            parts.append(f"--- Slide {number} ---\n" + "\n".join(lines))
    return "\n\n".join(parts), ""


def _read_xlsx(data: bytes) -> tuple[str, str]:
    try:
        from openpyxl import load_workbook
    except ImportError:
        return "", "missing_library"
    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    parts = []
    try:
        for ws in wb.worksheets:
            rows = []
            for row in ws.iter_rows(max_row=MAX_SHEET_ROWS, max_col=MAX_SHEET_COLS, values_only=True):
                if any(cell not in (None, "") for cell in row):
                    rows.append("\t".join("" if c is None else str(c) for c in row).rstrip())
            parts.append(f"--- Sheet: {ws.title} ---\n" + "\n".join(rows))
    finally:
        wb.close()
    return "\n\n".join(parts), ""


def _read_ipynb(data: bytes) -> tuple[str, str]:
    nb = json.loads(_decode(data))
    parts = []
    for cell in nb.get("cells", []):
        source = "".join(cell.get("source", []))
        if not source.strip():
            continue
        if cell.get("cell_type") == "code":
            parts.append(f"```python\n{source}\n```")
        else:
            parts.append(source)
    return "\n\n".join(parts), ""


def _read_zip(data: bytes) -> tuple[str, str]:
    """List the archive and include a few small text files from it."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        infos = [i for i in z.infolist() if not i.is_dir()]
        lines = [f"Archive with {len(infos)} files:"]
        lines += [f"- {i.filename} ({i.file_size} bytes)" for i in infos[:150]]
        if len(infos) > 150:
            lines.append(f"... and {len(infos) - 150} more")
        shown = 0
        for info in infos:
            if shown >= 6:
                break
            if _ext(info.filename) in TEXT_EXTENSIONS and 0 < info.file_size <= 30_000:
                lines.append(f"\n=== {info.filename} ===\n{_decode(z.read(info))}")
                shown += 1
    return "\n".join(lines), ""


def _prepare_image(data: bytes):
    from PIL import Image, ImageOps

    img = Image.open(io.BytesIO(data))
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        background = Image.new("RGB", img.size, (255, 255, 255))
        background.paste(img, mask=img.split()[-1])
        img = background
    else:
        img = img.convert("RGB")
    img.thumbnail((IMAGE_MAX_SIDE, IMAGE_MAX_SIDE))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=85)
    raw = out.getvalue()
    return {"mime": "image/jpeg", "b64": base64.b64encode(raw).decode("ascii"), "bytes": raw}


# ---------------------------------------------------------------------------
def read_upload(name: str, data: bytes) -> dict:
    """Read one uploaded file for the AI assistant. Never raises."""
    name = name or "file"
    size = len(data)
    if size == 0:
        return _result(name, size, note="empty")
    if size > MAX_BYTES:
        return _result(name, size, note="too_large")
    ext = _ext(name)

    try:
        if ext in IMAGE_EXTENSIONS:
            try:
                return _result(name, size, kind="image", image=_prepare_image(data))
            except ImportError:
                return _result(name, size, note="missing_library")
            except Exception:
                return _result(name, size, note="image_error")
        if ext in AV_EXTENSIONS:
            return _result(name, size, note="av")
        if ext in LEGACY_OFFICE:
            return _result(name, size, note="legacy_office")

        if ext == ".pdf":
            try:
                text, note, pages = _read_pdf(data)
            except ImportError:
                return _result(name, size, note="missing_library")
            if pages:
                res = _result(name, size, kind="image", image=pages[0], note=note)
                res["pages"] = pages
                return res
            if note:
                return _result(name, size, note=note)
            return _result(name, size, kind="text", text=text)

        readers = {".docx": _read_docx, ".pptx": _read_pptx,
                   ".xlsx": _read_xlsx, ".xlsm": _read_xlsx, ".ipynb": _read_ipynb, ".zip": _read_zip}
        if ext in readers:
            try:
                text, note = readers[ext](data)
            except ImportError:
                return _result(name, size, note="missing_library")
            if note:
                return _result(name, size, note=note)
            if not text.strip():
                return _result(name, size, note="empty")
            return _result(name, size, kind="text", text=text)

        if ext in TEXT_EXTENSIONS or _looks_like_text(data):
            text = _decode(data)
            if not text.strip():
                return _result(name, size, note="empty")
            return _result(name, size, kind="text", text=text)
    except Exception:
        return _result(name, size, note="error")
    return _result(name, size, note="unsupported")
