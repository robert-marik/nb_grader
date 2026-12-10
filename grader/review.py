"""Volání modelu Gemini a strukturované schéma zpětné vazby podle pokynů ze skill.md."""

from __future__ import annotations

import re
import textwrap
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from google import genai
from google.genai import errors, types
from pydantic import BaseModel, Field, field_validator

from .notebook import ParsedDocument

SKILL_PATH = Path(__file__).resolve().parent.parent / "skill.md"

# Kontrolní body podle bodu 1 v skill.md (klíč → popisek v UI).
CHECKPOINTS: dict[str, str] = {
    "metadata_jazyk": "Metadata a jazyk",
    "uvod_model": "Úvod a definice modelu",
    "formalni_zapis": "Formální zápis modelu",
    "soulad_kodu": "Soulad kódu a modelu",
    "vystupy_zaver": "Výstupy a závěr",
}
AREAS: dict[str, str] = {**CHECKPOINTS, "jazyk_typografie": "Jazyk, pravopis a typografie"}

CheckpointKey = Literal["metadata_jazyk", "uvod_model", "formalni_zapis", "soulad_kodu", "vystupy_zaver"]
AreaKey = Literal["metadata_jazyk", "uvod_model", "formalni_zapis", "soulad_kodu", "vystupy_zaver", "jazyk_typografie"]


class Checkpoint(BaseModel):
    bod: CheckpointKey
    stav: Literal["splneno", "nedostatky", "chybi"] = Field(
        description="splneno = bez nedostatků; nedostatky = část existuje, ale má chyby; chybi = část zcela chybí"
    )
    komentar: str = Field(description="Jedna až dvě věty zdůvodnění stavu.")


_FENCE_RE = re.compile(r"[ \t]*```[ \t]*([\w+-]*)[ \t]*\n?(.*?)\n?[ \t]*```", re.S)


def normalize_markdown(text: str) -> str:
    """Opraví časté vady Markdownu ve výstupu modelu, hlavně u bloků kódu (šablona JSON pro metadata):
    blok začínající uprostřed řádku, blok odsazený uvnitř seznamu, doslovné „\\n“ místo zalomení."""
    text = text.replace("\r\n", "\n")
    if "\\n" in text and text.count("\n") < text.count("\\n"):
        text = text.replace("\\n", "\n").replace('\\"', '"')

    def block(m: re.Match) -> str:
        body = textwrap.dedent(m.group(2)).strip("\n")
        return f"\n\n```{m.group(1)}\n{body}\n```\n\n"

    text = _FENCE_RE.sub(block, text)
    # Bloky kódu stojí na samostatném řádku, mimo ně nenecháváme víc než jeden prázdný řádek.
    parts = re.split(r"(```.*?```)", text, flags=re.S)
    parts = [p if p.startswith("```") else re.sub(r"[ \t]+\n", "\n", re.sub(r"\n{3,}", "\n\n", p)) for p in parts]
    return "".join(parts).strip()


class Finding(BaseModel):
    nazev: str = Field(description="Stručný název problému (bez označení závažnosti).")
    zavaznost: Literal["nepropustna_chyba", "doporuceni"]
    oblast: AreaKey
    misto: str = Field(
        description="Místo v textu: přesná citace nebo popis buňky/sekce (např. „Buňka 7“), "
        "případně „Chybějící sekce v dokumentu“."
    )
    popis: str = Field(description="Popis problému.")
    proc: str = Field(description="Proč je to problematické z formálního či metodického hlediska.")
    oprava: str = Field(description="Doporučená oprava (Markdown, může obsahovat bloky kódu).")

    @field_validator("misto", "popis", "proc", "oprava")
    @classmethod
    def _clean(cls, value: str) -> str:
        return normalize_markdown(value)


class Review(BaseModel):
    kontrolni_body: list[Checkpoint]
    nalezy: list[Finding]
    shrnuti: list[str] = Field(description="Odrážky sekce „Shrnutí k přepracování“.")


APP_INSTRUCTIONS = """

---

## Technické pokyny aplikace (doplňují výše uvedená pravidla)

* Notebook dostáváš převedený na text. Buňky jsou označeny „Buňka N“ – v poli `misto` se na ně odkazuj tímto číslem a podle možnosti přidej krátkou citaci.
* Obrázky a grafy z výstupů jsou přiloženy jako samostatné obrázky se štítkem „Obrázek K (výstup buňky N)“. Prohlédni je: ověř popisky os, legendu a jazyk textu v grafu a to, zda je obrázek v textu okomentován.
* Údaje v sekci „METADATA NOTEBOOKU“ zjistila aplikace přímo ze souboru `.ipynb` a jsou spolehlivé. Údaj „CHYBÍ“ znamená, že položka v metadatech skutečně chybí (i když je jméno či název uveden v textové buňce).
* Výstup vrať výhradně jako JSON podle zadaného schématu, nikoliv jako volný Markdown. Aplikace z něj sestaví Markdown ve struktuře podle bodu 4:
  * `kontrolni_body`: právě jedna položka pro každý z bodů 1a–1e.
  * `nalezy`: jednotlivé chyby a doporučení seřazené podle pořadí výskytu v dokumentu. Pole `nazev`, `misto`, `popis`, `proc`, `oprava` odpovídají struktuře z bodu 4b; závažnost uveď v poli `zavaznost`, ne v názvu. Oblast `jazyk_typografie` použij pro pravopis, jazyk a typografii mimo body 1a–1e.
  * `shrnuti`: odrážky pro sekci „Shrnutí k přepracování“.
* Bloky kódu (např. šablonu JSON pro metadata) zapisuj jako standardní Markdown: řádek s ```json, pak kód, pak řádek s ```; ohraničení vždy na samostatném řádku, bez odsazení a mimo odrážkové seznamy. Kroky návodu uveď jako číslovaný seznam a blok kódu umísti až za něj.
* Uvnitř textových polí používej Markdown a matematiku v $\\LaTeX$u ($…$ pro řádkové, $$…$$ pro samostatné vzorce).
* Nevymýšlej chyby, které v dokumentu nejsou.
"""


def load_skill() -> str:
    return SKILL_PATH.read_text(encoding="utf-8")


# --- Modely ---------------------------------------------------------------

FALLBACK_MODELS = ["gemini-3-flash-preview", "gemini-3-pro-preview", "gemini-2.5-flash", "gemini-2.5-pro"]
_EXCLUDE = ("embedding", "image", "tts", "audio", "live", "robotics", "computer-use", "nano", "aqa", "learnlm")


def _version_key(name: str) -> tuple:
    nums = re.findall(r"\d+(?:\.\d+)?", name)
    version = float(nums[0]) if nums else 0.0
    # Stabilní verze před preview, Flash před Pro před Lite (pro výběr výchozího modelu).
    tier = 0 if "flash" in name and "lite" not in name else 1 if "pro" in name else 2
    return (-version, "preview" in name or "exp" in name, tier, name)


def list_models(api_key: str) -> list[str]:
    """Vrátí textové modely Gemini dostupné pro daný klíč, nejnovější první."""
    client = genai.Client(api_key=api_key)
    names = []
    for m in client.models.list():
        name = (m.name or "").removeprefix("models/")
        actions = m.supported_actions or []
        if "gemini" in name and "generateContent" in actions and not any(x in name for x in _EXCLUDE):
            names.append(name)
    return sorted(set(names), key=_version_key)


def recommended_index(models: list[str]) -> int:
    """Index doporučeného modelu (Flash-Lite 3.5 nebo 3.1, nejnovější první); jinak 0."""
    return next((i for i, m in enumerate(models) if "flash-lite" in m and re.search(r"3\.[15]", m)), 0)


# --- Analýza --------------------------------------------------------------


@dataclass
class ReviewResult:
    review: Review
    model: str
    seconds: float
    prompt_tokens: int | None
    output_tokens: int | None


class ReviewError(Exception):
    """Chyba srozumitelná pro uživatele."""


def _friendly_error(exc: errors.APIError) -> str:
    code = getattr(exc, "code", None)
    msg = getattr(exc, "message", None) or str(exc)
    if code in (400,) and "API key" in msg:
        return "API klíč je neplatný. Zkontrolujte jej v Google AI Studiu."
    if code in (401, 403):
        return f"Přístup odepřen ({code}) – zkontrolujte API klíč a jeho oprávnění. Detail: {msg}"
    if code == 404:
        return f"Zvolený model není pro tento klíč dostupný. Vyberte jiný model. Detail: {msg}"
    if code == 429:
        return (
            "Byl vyčerpán limit požadavků (kvóta) pro tento klíč nebo model. Počkejte chvíli, nebo zvolte jiný model."
        )
    if code and code >= 500:
        return (
            f"Služba Gemini je momentálně přetížená nebo nedostupná ({code}). Zkuste to znovu nebo zvolte jiný model."
        )
    return f"Chyba Gemini API ({code}): {msg}"


def build_contents(doc: ParsedDocument) -> list[types.Part]:
    parts = [types.Part.from_text(text=f"Zde je studentská práce „{doc.name}“ ke kontrole:\n\n{doc.text}")]
    for img in doc.images:
        parts.append(types.Part.from_text(text=f"{img.label}:"))
        parts.append(types.Part.from_bytes(data=img.data, mime_type=img.mime))
    return parts


def review_document(api_key: str, model: str, skill: str, doc: ParsedDocument) -> ReviewResult:
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=10 * 60 * 1000,  # ms
            retry_options=types.HttpRetryOptions(attempts=3, http_status_codes=[429, 500, 502, 503, 504]),
        ),
    )
    config = types.GenerateContentConfig(
        system_instruction=skill + APP_INSTRUCTIONS,
        response_mime_type="application/json",
        response_schema=Review,
    )
    start = time.perf_counter()
    try:
        response = client.models.generate_content(model=model, contents=build_contents(doc), config=config)
    except errors.APIError as exc:
        raise ReviewError(_friendly_error(exc)) from exc

    if not response.text:
        reason = response.candidates[0].finish_reason if response.candidates else "neznámý"
        raise ReviewError(f"Model nevrátil žádnou odpověď (důvod ukončení: {reason}). Zkuste to znovu.")
    try:
        review = Review.model_validate_json(response.text)
    except ValueError as exc:
        raise ReviewError(f"Odpověď modelu nemá očekávaný formát: {exc}") from exc

    usage = response.usage_metadata
    return ReviewResult(
        review=review,
        model=model,
        seconds=time.perf_counter() - start,
        prompt_tokens=usage.prompt_token_count if usage else None,
        output_tokens=usage.candidates_token_count if usage else None,
    )


_CELL_REF_RE = re.compile(
    r"buň(?:k[ayáeuoi]?|ce|kám|kách|kami)\s+((?:č\.\s*)?\d+(?:\s*(?:[–—-]|,|a|až|č\.)\s*\d+)*)", re.I
)


def referenced_cells(location: str) -> list[int]:
    """Vytáhne čísla buněk z pole „Místo v textu“ (např. „Buňka 7“, „buňky 3–5 a 9“)."""
    cells: list[int] = []
    for match in _CELL_REF_RE.finditer(location):
        spec = match.group(1)
        for a, b in re.findall(r"(\d+)\s*(?:(?:[–—-]|až)\s*(\d+))?", spec):
            start, end = int(a), int(b or a)
            if end - start <= 50:
                cells.extend(range(start, end + 1))
    return sorted(set(cells))
