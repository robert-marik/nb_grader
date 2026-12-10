"""Vzorové notebooky dodávané s aplikací (adresáře vzory/ a vzory_chybne/)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_DIRS = {"ok": ROOT / "vzory", "chybne": ROOT / "vzory_chybne"}
KEY_FILE = SAMPLE_DIRS["chybne"] / "_KLIC_CHYB.md"


@dataclass(frozen=True)
class Sample:
    name: str  # název souboru
    path: Path
    kind: str  # "ok" | "chybne"
    title: str  # nadpis notebooku
    errors: tuple[str, ...] = ()  # záměrně vložené chyby (jen u chybných vzorů)

    @property
    def label(self) -> str:
        number = re.match(r"(?:chybne_)?(\d+)", self.name)
        prefix = f"{int(number.group(1))}. " if number else ""
        if self.kind == "chybne":
            return f"{prefix}{self.title} · {self.errors_text}"
        return f"{prefix}{self.title}"

    @property
    def errors_text(self) -> str:
        """Počet chyb se správným tvarem slova („1 chyba“, „3 chyby“, „6 chyb“)."""
        count = len(self.errors)
        return f"{count} " + ("chyba" if count == 1 else "chyby" if 2 <= count <= 4 else "chyb")

    def read(self) -> bytes:
        return self.path.read_bytes()


def _title(path: Path) -> str:
    """Nadpis z první Markdown buňky; jinak název souboru."""
    try:
        nb = json.loads(path.read_text(encoding="utf-8"))
        for cell in nb.get("cells", []):
            if cell.get("cell_type") == "markdown":
                first = "".join(cell.get("source", [])).strip().splitlines()[0]
                return first.lstrip("#").strip().replace(" ", " ")
    except (OSError, ValueError, IndexError):
        pass
    return path.stem.replace("_", " ")


def error_keys() -> dict[str, str]:
    """Soubor → text klíče chyb (Markdown) podle _KLIC_CHYB.md."""
    if not KEY_FILE.exists():
        return {}
    sections = re.split(r"^## ", KEY_FILE.read_text(encoding="utf-8"), flags=re.M)[1:]
    keys = {}
    for section in sections:
        name, _, body = section.partition("\n")
        keys[name.strip()] = body.strip()
    return keys


@cache
def list_samples() -> tuple[Sample, ...]:
    keys = error_keys()
    samples = []
    for kind, folder in SAMPLE_DIRS.items():
        for path in sorted(folder.glob("*.ipynb")):
            errors = tuple(line[2:].strip() for line in keys.get(path.name, "").splitlines() if line.startswith("- "))
            samples.append(Sample(path.name, path, kind, _title(path), errors))
    return tuple(samples)
