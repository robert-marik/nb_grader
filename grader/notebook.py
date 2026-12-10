"""Převod Jupyter notebooku (.ipynb) nebo Markdownu na text a obrázky pro jazykový model."""

from __future__ import annotations

import base64
import binascii
import json
import re
from dataclasses import dataclass, field

# Kolik znaků textového výstupu jedné buňky posíláme modelu (delší výstupy se zkracují).
MAX_OUTPUT_CHARS = 2500
# Kolik znaků textového výstupu zobrazujeme v aplikaci.
MAX_DISPLAY_CHARS = 20000
# Limity pro obrázky, aby požadavek nepřekročil velikost povolenou API.
MAX_IMAGES = 40
MAX_IMAGE_BYTES_TOTAL = 15 * 1024 * 1024

IMAGE_MIMES = ("image/png", "image/jpeg", "image/gif", "image/webp")
ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


@dataclass
class NotebookImage:
    number: int  # pořadové číslo obrázku v dokumentu (1, 2, …)
    cell: int  # číslo buňky (1, 2, …)
    mime: str
    data: bytes
    origin: str  # „výstup“ nebo „příloha“

    @property
    def label(self) -> str:
        return f"Obrázek {self.number} ({self.origin} buňky {self.cell})"


@dataclass
class CellOutput:
    """Jeden výstup buňky pro vykreslení v aplikaci."""

    kind: str  # text | stderr | error | image | svg | html | markdown | latex | note
    content: str = ""
    data: bytes | None = None


@dataclass
class CellView:
    """Buňka notebooku pro vykreslení v aplikaci (čísla buněk odpovídají textu pro model)."""

    number: int
    kind: str  # markdown | code | raw
    source: str
    outputs: list[CellOutput] = field(default_factory=list)
    attachments: list[bytes] = field(default_factory=list)
    execution_count: int | None = None


@dataclass
class ParsedDocument:
    name: str
    kind: str  # "ipynb" | "md"
    text: str = ""
    images: list[NotebookImage] = field(default_factory=list)
    cells: list[CellView] = field(default_factory=list)
    language: str = "python"
    title: str | None = None
    authors: list[str] = field(default_factory=list)
    n_markdown: int = 0
    n_code: int = 0
    n_unexecuted: int = 0
    warnings: list[str] = field(default_factory=list)
    error: str | None = None

    @property
    def is_notebook(self) -> bool:
        return self.kind == "ipynb"

    @property
    def metadata_ok(self) -> bool:
        return bool(self.title) and bool(self.authors)


def _join(source: str | list[str] | None) -> str:
    if source is None:
        return ""
    if isinstance(source, list):
        return "".join(source)
    return str(source)


def _truncate(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    text = text.rstrip()
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n… [výstup zkrácen, celkem {len(text)} znaků]"


def _fence(text: str, lang: str = "") -> str:
    """Obalí text do bloku kódu s dostatečně dlouhým ohraničením."""
    longest = max((len(m) for m in re.findall(r"`{3,}", text)), default=2)
    ticks = "`" * max(3, longest + 1)
    return f"{ticks}{lang}\n{text}\n{ticks}"


def _authors(raw) -> list[str]:
    if not raw:
        return []
    if isinstance(raw, (str, dict)):
        raw = [raw]
    names = []
    for item in raw:
        if isinstance(item, dict):
            name = item.get("name") or item.get("given-names") or ""
        else:
            name = str(item)
        if name.strip():
            names.append(name.strip())
    return names


def _decode(b64: str | list[str]) -> bytes | None:
    try:
        return base64.b64decode(_join(b64).replace("\n", ""), validate=False)
    except (binascii.Error, ValueError):
        return None


class _ImageCollector:
    def __init__(self, doc: ParsedDocument):
        self.doc = doc
        self.total_bytes = 0
        self.skipped = 0

    def add(self, data: bytes | None, mime: str, cell: int, origin: str) -> str:
        if data is None:
            return "[Obrázek nelze dekódovat]"
        if len(self.doc.images) >= MAX_IMAGES or self.total_bytes + len(data) > MAX_IMAGE_BYTES_TOTAL:
            self.skipped += 1
            return "[Obrázek – nepřiložen kvůli limitu velikosti požadavku]"
        self.total_bytes += len(data)
        image = NotebookImage(len(self.doc.images) + 1, cell, mime, data, origin)
        self.doc.images.append(image)
        return f"[{image.label} – přiložen samostatně]"


def _render_outputs(outputs: list[dict], view: CellView, images: _ImageCollector) -> list[str]:
    """Vrátí textové části pro model a zároveň naplní view.outputs pro zobrazení."""
    parts: list[str] = []
    shown = view.outputs
    for out in outputs:
        otype = out.get("output_type")
        if otype == "stream":
            text = _join(out.get("text"))
            if text.strip():
                stderr = out.get("name") == "stderr"
                label = "Chybový výstup (stderr)" if stderr else "Výstup"
                parts.append(f"{label}:\n{_fence(_truncate(text), 'text')}")
                shown.append(CellOutput("stderr" if stderr else "text", _truncate(text, MAX_DISPLAY_CHARS)))
        elif otype in ("execute_result", "display_data"):
            data = out.get("data", {})
            image_mime = next((m for m in IMAGE_MIMES if m in data), None)
            if image_mime:
                raw = _decode(data[image_mime])
                parts.append(images.add(raw, image_mime, view.number, "výstup"))
                shown.append(CellOutput("image", data=raw) if raw else CellOutput("note", "Obrázek nelze dekódovat."))
            elif "image/svg+xml" in data:
                parts.append("[Obrázek ve formátu SVG – nepřiložen]")
                shown.append(CellOutput("svg", _join(data["image/svg+xml"])))
            elif "text/latex" in data:
                latex = _join(data["text/latex"])
                parts.append(f"Výstup (LaTeX):\n{_fence(_truncate(latex), 'latex')}")
                shown.append(CellOutput("latex", latex))
            elif "text/markdown" in data:
                text = _join(data["text/markdown"])
                parts.append(f"Výstup (Markdown):\n{_fence(_truncate(text), 'markdown')}")
                shown.append(CellOutput("markdown", _truncate(text, MAX_DISPLAY_CHARS)))
            elif "text/html" in data:
                # Tabulky (pandas) zobrazujeme jako HTML, modelu posíláme raději textovou podobu.
                text = _join(data.get("text/plain") or data["text/html"])
                parts.append(f"Výstup:\n{_fence(_truncate(text), 'text')}")
                shown.append(CellOutput("html", _join(data["text/html"])))
            elif "text/plain" in data:
                text = _join(data["text/plain"])
                parts.append(f"Výstup:\n{_fence(_truncate(text), 'text')}")
                shown.append(CellOutput("text", _truncate(text, MAX_DISPLAY_CHARS)))
        elif otype == "error":
            tb = ANSI_RE.sub("", "\n".join(out.get("traceback", [])))
            summary = f"{out.get('ename', 'Error')}: {out.get('evalue', '')}"
            parts.append(f"Chyba při běhu buňky ({summary}):\n{_fence(_truncate(tb), 'text')}")
            shown.append(CellOutput("error", summary, data=_truncate(tb, MAX_DISPLAY_CHARS).encode()))
    return parts


def parse_notebook(name: str, raw: bytes) -> ParsedDocument:
    doc = ParsedDocument(name=name, kind="ipynb")
    try:
        nb = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        doc.error = f"Soubor není platný Jupyter notebook (chyba JSON: {exc})."
        return doc
    if not isinstance(nb, dict) or not isinstance(nb.get("cells"), list):
        doc.error = "Soubor neobsahuje seznam buněk – nejde o platný Jupyter notebook."
        return doc

    meta = nb.get("metadata") or {}
    title = meta.get("title")
    doc.title = title.strip() if isinstance(title, str) and title.strip() else None
    doc.authors = _authors(meta.get("authors"))
    lang = (meta.get("kernelspec") or {}).get("language") or (meta.get("language_info") or {}).get("name") or "python"
    doc.language = lang

    images = _ImageCollector(doc)
    blocks: list[str] = []
    for i, cell in enumerate(nb["cells"], start=1):
        ctype = cell.get("cell_type")
        source = _join(cell.get("source"))
        if ctype == "markdown":
            doc.n_markdown += 1
            view = CellView(i, "markdown", source)
            text = source
            for att_name, bundle in (cell.get("attachments") or {}).items():
                mime = next((m for m in IMAGE_MIMES if m in bundle), None)
                if mime:
                    raw_img = _decode(bundle[mime])
                    marker = images.add(raw_img, mime, i, "příloha")
                    text = text.replace(f"attachment:{att_name}", marker)
                    if raw_img:
                        view.attachments.append(raw_img)
            doc.cells.append(view)
            blocks.append(f"──── Buňka {i} · Markdown ────\n{text}")
        elif ctype == "code":
            doc.n_code += 1
            header = f"──── Buňka {i} · Kód ({lang}) ────"
            if cell.get("execution_count") is None and source.strip():
                doc.n_unexecuted += 1
                header += " [buňka nebyla spuštěna]"
            view = CellView(i, "code", source, execution_count=cell.get("execution_count"))
            doc.cells.append(view)
            parts = [header, _fence(source, lang)]
            parts += _render_outputs(cell.get("outputs") or [], view, images)
            blocks.append("\n".join(parts))
        else:  # raw buňky
            doc.cells.append(CellView(i, "raw", source))
            blocks.append(f"──── Buňka {i} · Raw ────\n{_fence(source, 'text')}")

    if images.skipped:
        doc.warnings.append(f"{images.skipped} obrázků nebylo modelu přiloženo kvůli limitu velikosti požadavku.")
    if doc.n_unexecuted:
        doc.warnings.append(f"{doc.n_unexecuted} buněk s kódem nebylo spuštěno (chybí výstupy).")

    authors = ", ".join(doc.authors) if doc.authors else "CHYBÍ"
    header = (
        "=== METADATA NOTEBOOKU (zjištěno aplikací přímo ze souboru .ipynb) ===\n"
        f"Název práce (metadata → title): {f'„{doc.title}“' if doc.title else 'CHYBÍ'}\n"
        f"Autoři (metadata → authors): {authors}\n"
        f"Počet buněk: {doc.n_markdown} Markdown, {doc.n_code} kód; přiložených obrázků: {len(doc.images)}\n\n"
        "=== OBSAH NOTEBOOKU ==="
    )
    doc.text = header + "\n\n" + "\n\n".join(blocks)
    return doc


def parse_markdown(name: str, raw: bytes) -> ParsedDocument:
    doc = ParsedDocument(name=name, kind="md")
    text = raw.decode("utf-8-sig", errors="replace")
    doc.n_markdown = 1
    doc.cells.append(CellView(1, "markdown", text))
    doc.text = (
        "=== POZNÁMKA APLIKACE ===\n"
        "Dokument je soubor Markdown, nikoliv Jupyter notebook. Metadata notebooku proto nelze ověřit "
        "a kontrolní bod týkající se metadat nehodnoť jako chybu; jazyk textu ověř.\n\n"
        "=== OBSAH DOKUMENTU ===\n\n" + text
    )
    return doc


def parse_document(name: str, raw: bytes) -> ParsedDocument:
    if name.lower().endswith(".ipynb"):
        return parse_notebook(name, raw)
    return parse_markdown(name, raw)
