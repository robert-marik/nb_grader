"""Sestavení výsledné zpětné vazby: Markdown (dle skill.md) a HTML pro vložení do Canvasu."""

from __future__ import annotations

import html
import re

import markdown as md_lib

from .review import CHECKPOINTS, Finding, Review

SEVERITY_LABEL = {"nepropustna_chyba": "Nepropustná chyba", "doporuceni": "Doporučení"}
STATUS_LABEL = {"splneno": "splněno", "nedostatky": "s nedostatky", "chybi": "chybí"}


def labeled(label: str, text: str) -> str:
    """Popisek a text; obsahuje-li text víc odstavců, seznam či kód, dá popisek na samostatný řádek."""
    if "\n" in text.strip():
        return f"**{label}:**\n\n{text}"
    return f"**{label}:** {text}"


def finding_markdown(f: Finding, number: int | None = None) -> str:
    prefix = f"{number}. " if number is not None else ""
    return (
        f"### {prefix}{f.nazev} – **{SEVERITY_LABEL[f.zavaznost]}**\n\n"
        f"{labeled('Místo v textu', f.misto)}\n\n"
        f"{labeled('Popis problému', f.popis)}\n\n"
        f"{labeled('Proč je to problematické', f.proc)}\n\n"
        f"{labeled('Doporučená oprava', f.oprava)}\n"
    )


def review_to_markdown(review: Review, included: list[bool] | None = None, include_checklist: bool = False) -> str:
    findings = [f for i, f in enumerate(review.nalezy) if included is None or included[i]]
    out: list[str] = []

    if include_checklist and review.kontrolni_body:
        out.append("## Kontrolní body\n")
        for cp in review.kontrolni_body:
            out.append(f"- **{CHECKPOINTS[cp.bod]}:** {STATUS_LABEL[cp.stav]} – {cp.komentar}")
        out.append("")

    out.append("## Zjištěné nedostatky\n")
    if findings:
        out += [finding_markdown(f, n) for n, f in enumerate(findings, start=1)]
    else:
        out.append("V dokumentu nebyly zjištěny žádné formální nedostatky.\n")

    out.append("## Shrnutí k přepracování\n")
    if review.shrnuti:
        out += [f"- {bod}" for bod in review.shrnuti]
    else:
        out.append("- Bez požadavků na přepracování.")
    return "\n".join(out).strip() + "\n"


# --- Markdown → HTML pro Canvas ----------------------------------------------

_CODE_RE = re.compile(r"(`{3,}|~{3,}).*?\n.*?\1|`[^`\n]+`", re.S)
_DISPLAY_MATH_RE = re.compile(r"\$\$(.+?)\$\$", re.S)
_UNSAFE_HREF_RE = re.compile(r'href="\s*(?:javascript|data|vbscript):[^"]*"', re.I)
_INLINE_MATH_RE = re.compile(r"(?<![\\$])\$(?!\s)([^$\n]+?)(?<!\s)\$(?!\d)")


def markdown_to_canvas_html(text: str) -> str:
    """Převede Markdown na HTML. Matematiku převede na zápis, který Canvas vykreslí:
    řádkovou jako \\( … \\) a samostatnou jako $$ … $$.

    Text pochází z výstupu modelu, který cituje studentskou práci, proto se surové HTML
    neprovádí (znak „<“ se escapuje) a odkazy s nebezpečným schématem se odstraní."""
    stash: list[str] = []

    def keep(value: str) -> str:
        stash.append(value)
        return f"MATHSTASH{len(stash) - 1}X"

    def protect_math(chunk: str) -> str:
        chunk = _DISPLAY_MATH_RE.sub(lambda m: keep(f"$${html.escape(m.group(1).strip())}$$"), chunk)
        chunk = _INLINE_MATH_RE.sub(lambda m: keep(f"\\({html.escape(m.group(1))}\\)"), chunk)
        return chunk.replace("<", "&lt;")

    # Matematiku hledáme jen mimo bloky kódu.
    pieces, pos = [], 0
    for m in _CODE_RE.finditer(text):
        pieces.append(protect_math(text[pos : m.start()]))
        pieces.append(m.group(0))
        pos = m.end()
    pieces.append(protect_math(text[pos:]))

    body = md_lib.markdown("".join(pieces), extensions=["fenced_code", "tables", "sane_lists"])
    body = re.sub(r"MATHSTASH(\d+)X", lambda m: stash[int(m.group(1))], body)
    return _UNSAFE_HREF_RE.sub('href="#"', body)
