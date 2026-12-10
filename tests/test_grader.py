import base64
import json

from grader.export import markdown_to_canvas_html, review_to_markdown
from grader.notebook import parse_document
from grader.review import Checkpoint, Finding, Review, _version_key

PNG = base64.b64encode(b"\x89PNG\r\n\x1a\nfake").decode()


def make_nb(metadata=None, cells=None) -> bytes:
    return json.dumps({"nbformat": 4, "nbformat_minor": 5, "metadata": metadata or {}, "cells": cells or []}).encode()


def test_notebook_metadata_and_cells():
    nb = make_nb(
        {"title": "Logistický růst", "authors": [{"name": "Jan Novák"}]},
        [
            {"cell_type": "markdown", "metadata": {}, "source": ["# Úvod\n", "Model $x' = rx$."]},
            {
                "cell_type": "code",
                "execution_count": 1,
                "metadata": {},
                "source": "plt.plot(x)",
                "outputs": [
                    {"output_type": "stream", "name": "stdout", "text": ["ahoj\n"]},
                    {
                        "output_type": "display_data",
                        "metadata": {},
                        "data": {"image/png": PNG, "text/plain": "<Figure>"},
                    },
                ],
            },
            {"cell_type": "code", "execution_count": None, "metadata": {}, "source": "x = 1", "outputs": []},
        ],
    )
    doc = parse_document("ukol.ipynb", nb)
    assert doc.error is None
    assert doc.title == "Logistický růst" and doc.authors == ["Jan Novák"]
    assert doc.metadata_ok
    assert (doc.n_markdown, doc.n_code, doc.n_unexecuted) == (1, 2, 1)
    assert len(doc.images) == 1 and doc.images[0].cell == 2
    assert "Buňka 1 · Markdown" in doc.text and "Obrázek 1 (výstup buňky 2)" in doc.text
    assert "<Figure>" not in doc.text  # textová reprezentace obrázku se neposílá
    assert "[buňka nebyla spuštěna]" in doc.text


def test_missing_metadata_is_reported():
    doc = parse_document("a.ipynb", make_nb(cells=[{"cell_type": "markdown", "metadata": {}, "source": "Jan Novák"}]))
    assert not doc.metadata_ok
    assert "Název práce (metadata → title): CHYBÍ" in doc.text
    assert "Autoři (metadata → authors): CHYBÍ" in doc.text


def test_invalid_notebook():
    assert parse_document("x.ipynb", b"not json").error
    assert parse_document("x.ipynb", b"{}").error


def test_markdown_file():
    doc = parse_document("x.md", b"# Ahoj")
    assert doc.kind == "md" and "# Ahoj" in doc.text


def sample_review() -> Review:
    return Review(
        kontrolni_body=[Checkpoint(bod="uvod_model", stav="chybi", komentar="Chybí.")],
        nalezy=[
            Finding(
                nazev="Chybí metadata",
                zavaznost="nepropustna_chyba",
                oblast="metadata_jazyk",
                misto="Metadata souboru",
                popis="Chybí $r_{max}$ a $K$.",
                proc="…",
                oprava='Vložte:\n\n```json\n{"title": "Název práce"}\n```',
            ),
            Finding(
                nazev="Typografie",
                zavaznost="doporuceni",
                oblast="jazyk_typografie",
                misto="Buňka 3",
                popis="…",
                proc="…",
                oprava="…",
            ),
        ],
        shrnuti=["Doplnit metadata."],
    )


def test_review_markdown_respects_selection():
    md = review_to_markdown(sample_review(), [True, False])
    assert "Chybí metadata – **Nepropustná chyba**" in md
    assert "Typografie" not in md
    assert "## Shrnutí k přepracování" in md and "- Doplnit metadata." in md
    assert "Kontrolní body" not in md
    assert "Kontrolní body" in review_to_markdown(sample_review(), include_checklist=True)


def test_canvas_html_math_and_code():
    html = markdown_to_canvas_html(review_to_markdown(sample_review()))
    assert r"\(r_{max}\)" in html  # podtržítka nesmí Markdown převést na kurzívu
    assert "<em>" not in html
    assert "<code" in html and "&quot;title&quot;" in html
    assert markdown_to_canvas_html("$$\na < b\n$$") == "<p>$$a &lt; b$$</p>"
    assert markdown_to_canvas_html("cena 5 $ a 6 $") == "<p>cena 5 $ a 6 $</p>"


def test_model_sorting_prefers_newest_stable_flash():
    names = ["gemini-2.5-pro", "gemini-3-flash-preview", "gemini-2.5-flash", "gemini-3-flash", "gemini-3-pro"]
    assert sorted(names, key=_version_key)[0] == "gemini-3-flash"


def test_canvas_html_escapes_raw_html():
    html = markdown_to_canvas_html('Citace: <img src=x onerror="alert(1)"> a [odkaz](javascript:alert(1)) a `<b>`')
    assert "<img" not in html and "&lt;img" in html
    assert "javascript:" not in html
    assert "<code>&lt;b&gt;</code>" in html


def test_referenced_cells():
    from grader.review import referenced_cells

    assert referenced_cells("Buňka 7: „Model popisuje…“") == [7]
    assert referenced_cells("buňky 3–5 a 9") == [3, 4, 5, 9]
    assert referenced_cells("Buňka č. 12, obrázek 2") == [12]
    assert referenced_cells("Chybějící sekce v dokumentu") == []


def test_cells_for_display():
    nb = make_nb(
        cells=[
            {"cell_type": "markdown", "metadata": {}, "source": "# Úvod"},
            {
                "cell_type": "code",
                "execution_count": 3,
                "metadata": {},
                "source": "df",
                "outputs": [
                    {
                        "output_type": "execute_result",
                        "metadata": {},
                        "data": {"text/html": "<table/>", "text/plain": "df"},
                    },
                    {"output_type": "error", "ename": "ValueError", "evalue": "x", "traceback": ["\x1b[31mTB"]},
                ],
            },
        ]
    )
    doc = parse_document("a.ipynb", nb)
    assert [c.kind for c in doc.cells] == ["markdown", "code"]
    assert doc.cells[1].execution_count == 3
    assert [o.kind for o in doc.cells[1].outputs] == ["html", "error"]
    assert doc.cells[1].outputs[1].data == b"TB"


METADATA_FIX = (
    "1. Otevřete *Property Inspector*.\n2. Vložte do metadat: ```json\n"
    '    {\n      "title": "Název práce",\n      "authors": [\n        {\n          "name": "Jméno a Příjmení"\n'
    "        }\n      ]\n    }\n    \n    ```\nPoté soubor uložte."
)


def test_metadata_fix_is_normalized():
    from grader.review import normalize_markdown

    out = normalize_markdown(METADATA_FIX)
    assert 'Vložte do metadat:\n\n```json\n{\n  "title": "Název práce",' in out
    assert '      "name": "Jméno a Příjmení"\n    }\n  ]\n}\n```\n\nPoté soubor uložte.' in out
    # doslovné \n místo zalomení řádků
    escaped = 'Vložte:\\n```json\\n{\\n  \\"title\\": \\"Název práce\\"\\n}\\n```'
    assert normalize_markdown(escaped) == 'Vložte:\n\n```json\n{\n  "title": "Název práce"\n}\n```'


def test_metadata_fix_in_canvas_html():
    review = sample_review()
    review.nalezy[0] = review.nalezy[0].model_copy(update={"oprava": METADATA_FIX})
    review = Review.model_validate(review.model_dump())  # projde validátory jako odpověď modelu
    md = review_to_markdown(review)
    assert "**Doporučená oprava:**\n\n1. Otevřete" in md
    html = markdown_to_canvas_html(md)
    assert '<pre><code class="language-json">{\n  &quot;title&quot;: &quot;Název práce&quot;,' in html
    assert "```" not in html


def test_samples_are_available():
    from grader.samples import list_samples

    samples = list_samples()
    ok = [s for s in samples if s.kind == "ok"]
    bad = [s for s in samples if s.kind == "chybne"]
    assert len(ok) == 5 and len(bad) == 6
    assert all(not s.errors for s in ok)
    assert all(s.errors for s in bad)
    all_errors = next(s for s in bad if "vsechny" in s.name)
    assert len(all_errors.errors) == 6 and all_errors.errors_text == "6 chyb"
    assert ok[0].label.startswith("1. Logistický růst populace")
    assert all(parse_document(s.name, s.read()).error is None for s in samples)


def test_recommended_model_is_flash_lite_3x():
    from grader.review import recommended_index

    models = ["gemini-3.5-pro", "gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite-preview"]
    assert models[recommended_index(models)] == "gemini-3.5-flash-lite"
    assert recommended_index(["gemini-3-flash", "gemini-2.5-flash-lite"]) == 0
