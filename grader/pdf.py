"""Převod odevzdaného notebooku do PDF (nbconvert + Chromium přes Playwright)."""

from __future__ import annotations

PDF_SETUP_HINT = (
    "Pro export do PDF je potřeba prohlížeč Chromium: spusťte `make install` "
    "(nebo `uv run playwright install chromium`)."
)


# Dlouhé řádky kódu a výstupů se v PDF zalamují, aby nebyly oříznuté na okraji stránky.
PRINT_CSS = """<style>
  .jp-InputArea-editor pre, .jp-OutputArea-output pre, .highlight pre {
    white-space: pre-wrap !important; overflow-wrap: anywhere; }
  .jp-OutputArea-output img { max-width: 100%; height: auto; }
</style>"""


def _exporter():
    from nbconvert import WebPDFExporter

    class _Exporter(WebPDFExporter):
        def run_playwright(self, html):
            return super().run_playwright(html.replace("</head>", PRINT_CSS + "</head>", 1))

    return _Exporter(paginate=True)


class PdfError(Exception):
    """Chyba srozumitelná pro uživatele."""


def notebook_to_pdf(raw: bytes, title: str | None = None) -> bytes:
    """Vykreslí notebook jako v Jupyteru (včetně vzorců a grafů) a vrátí PDF."""
    import nbformat

    try:
        nb = nbformat.reads(raw.decode("utf-8-sig"), as_version=4)
    except Exception as exc:
        raise PdfError(f"Notebook nelze načíst: {exc}") from exc

    # JavaScriptové výstupy (interaktivní widgety apod.) do tisku nepatří a nespouštíme je.
    for cell in nb.cells:
        for out in cell.get("outputs", []):
            data = out.get("data")
            if data:
                for mime in [m for m in data if "javascript" in m or m.startswith("application/vnd.jupyter.widget")]:
                    del data[mime]

    exporter = _exporter()
    resources = {"metadata": {"name": title}} if title else None
    try:
        pdf, _ = exporter.from_notebook_node(nb, resources=resources)
    except Exception as exc:
        msg = str(exc)
        if "chromium" in msg.lower() or "executable" in msg.lower():
            raise PdfError(PDF_SETUP_HINT) from exc
        raise PdfError(f"Převod do PDF selhal: {msg}") from exc
    return pdf
