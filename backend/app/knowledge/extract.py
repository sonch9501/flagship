"""Text extraction for imported documents. Only text is indexed; the original file is kept for download."""
from __future__ import annotations

import io
import re
import zipfile
from xml.etree import ElementTree

SUPPORTED = {
    ".md": "text/markdown", ".markdown": "text/markdown", ".txt": "text/plain", ".log": "text/plain",
    ".csv": "text/csv", ".json": "application/json", ".yaml": "text/yaml", ".yml": "text/yaml",
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".html": "text/html", ".htm": "text/html",
}
MAX_BYTES = 25 * 1024 * 1024


class UnsupportedFile(Exception):
    pass


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp932", "euc-jp", "utf-16"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    return "\n\n".join((p.extract_text() or "").strip() for p in reader.pages)


def _docx(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        xml = z.read("word/document.xml")
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    root = ElementTree.fromstring(xml)
    paras = []
    for p in root.iter(f"{{{ns['w']}}}p"):
        paras.append("".join(t.text or "" for t in p.iter(f"{{{ns['w']}}}t")))
    return "\n".join(paras)


def _html(data: bytes) -> str:
    s = _decode(data)
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</h[1-6]>|</li>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    import html
    return re.sub(r"\n{3,}", "\n\n", html.unescape(s)).strip()


def extract(filename: str, data: bytes) -> tuple[str, str]:
    """Returns (mime, text)."""
    if len(data) > MAX_BYTES:
        raise UnsupportedFile("too_large")
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    mime = SUPPORTED.get(ext)
    if mime is None:
        raise UnsupportedFile("unsupported_type")
    if ext == ".pdf":
        text = _pdf(data)
    elif ext == ".docx":
        text = _docx(data)
    elif ext in (".html", ".htm"):
        text = _html(data)
    else:
        text = _decode(data)
    text = text.replace("\x00", "").strip()
    return mime, text
