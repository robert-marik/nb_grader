"""Kontrola studentských Jupyter notebooků pomocí Gemini – Streamlit aplikace."""

from __future__ import annotations

import hashlib
import json
import os
import re

import streamlit as st

from grader.export import SEVERITY_LABEL, labeled, markdown_to_canvas_html, review_to_markdown
from grader.notebook import CellOutput, ParsedDocument, parse_document
from grader.pdf import PdfError, notebook_to_pdf
from grader.review import (
    AREAS,
    CHECKPOINTS,
    FALLBACK_MODELS,
    ReviewError,
    ReviewResult,
    list_models,
    load_skill,
    recommended_index,
    referenced_cells,
    review_document,
)
from grader.samples import Sample, list_samples

st.set_page_config(page_title="Kontrola notebooků", page_icon="📝", layout="wide")

STATUS_ICON = {"splneno": "✅", "nedostatky": "⚠️", "chybi": "❌"}
STATUS_TEXT = {"splneno": "Splněno", "nedostatky": "S nedostatky", "chybi": "Chybí"}

if "results" not in st.session_state:
    st.session_state.results = {}  # file_id -> ReviewResult | str (chybová zpráva)


# --- Pomocné funkce -----------------------------------------------------------


def env_api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    if not key:
        try:
            key = st.secrets.get("GEMINI_API_KEY", "")
        except Exception:  # žádný soubor secrets.toml
            key = ""
    return key


@st.cache_data(show_spinner=False)
def parse_cached(name: str, raw: bytes) -> ParsedDocument:
    return parse_document(name, raw)


@st.cache_data(show_spinner=False, max_entries=30)
def pdf_cached(raw: bytes, title: str | None) -> bytes:
    return notebook_to_pdf(raw, title)


@st.cache_data(show_spinner=False, ttl=3600)
def models_cached(api_key: str) -> list[str]:
    return list_models(api_key)


def file_id(name: str, raw: bytes) -> str:
    return hashlib.sha256(name.encode() + raw).hexdigest()[:16]


def excluded(fid: str) -> set[int]:
    """Indexy nálezů, které učitel vyřadil ze zpětné vazby (drženo mimo stav widgetů,
    aby výběr přežil i skrytí nálezu filtrem)."""
    return st.session_state.setdefault(f"excluded_{fid}", set())


def toggle_finding(fid: str, i: int) -> None:
    excluded(fid).symmetric_difference_update({i})


def reset_selection(fid: str) -> None:
    st.session_state.pop(f"excluded_{fid}", None)


def copy_button(html_body: str, plain: str) -> None:
    """Tlačítko, které zkopíruje formátovaný text (HTML) do schránky – pro vložení do editoru Canvasu."""
    payload = json.dumps({"html": html_body, "plain": plain}).replace("</", "<\\/")
    st.iframe(
        f"""
<style>
  body {{ margin: 0; font-family: "Source Sans Pro", sans-serif; }}
  button {{ background: #ff4b4b; color: white; border: 0; border-radius: .5rem; padding: .5rem 1rem;
           font-size: 1rem; cursor: pointer; }}
  button:hover {{ background: #ff2b2b; }}
  #m {{ margin-left: .75rem; color: #21c354; font-size: .95rem; }}
</style>
<button id="b">📋 Zkopírovat formátovanou zpětnou vazbu</button><span id="m"></span>
<script>
  const data = {payload};
  const msg = document.getElementById("m");
  const done = (t) => {{ msg.textContent = t; setTimeout(() => msg.textContent = "", 4000); }};
  function fallback() {{
    const el = document.createElement("div");
    el.contentEditable = true; el.innerHTML = data.html;
    document.body.appendChild(el);
    const r = document.createRange(); r.selectNodeContents(el);
    const s = getSelection(); s.removeAllRanges(); s.addRange(r);
    const ok = document.execCommand("copy");
    s.removeAllRanges(); el.remove();
    done(ok ? "✔ Zkopírováno" : "Kopírování selhalo – použijte HTML níže.");
  }}
  document.getElementById("b").onclick = async () => {{
    try {{
      await navigator.clipboard.write([new ClipboardItem({{
        "text/html": new Blob([data.html], {{type: "text/html"}}),
        "text/plain": new Blob([data.plain], {{type: "text/plain"}}),
      }})]);
      done("✔ Zkopírováno – vložte do editoru v Canvasu (Ctrl+V)");
    }} catch (e) {{ fallback(); }}
  }};
</script>
""",
        height=48,
    )


# --- Postranní panel ------------------------------------------------------------

with st.sidebar:
    st.header("⚙️ Nastavení")

    default_key = env_api_key()
    if default_key:
        st.success("API klíč načten z prostředí (`GEMINI_API_KEY`).", icon="🔑")
        override = st.text_input("Použít jiný klíč (nepovinné)", type="password")
        api_key = override or default_key
    else:
        api_key = st.text_input(
            "Gemini API klíč",
            type="password",
            help="Klíč získáte zdarma v Google AI Studiu (aistudio.google.com/apikey). "
            "Lze jej také nastavit v proměnné prostředí `GEMINI_API_KEY` nebo v souboru `.env`.",
        )

    models, models_error = FALLBACK_MODELS, None
    if api_key:
        try:
            models = models_cached(api_key) or FALLBACK_MODELS
        except Exception as exc:
            models_error = str(exc)
    model = st.selectbox(
        "Model",
        models,
        index=recommended_index(models),
        accept_new_options=True,
        help="Seznam se načítá z API podle vašeho klíče, nejnovější modely jsou nahoře. "
        "Modely Flash jsou rychlé a levné, Pro jsou důkladnější. Název modelu lze i napsat.",
    )
    st.caption(
        "💡 **Doporučení:** vybírejte rychlé a levné modely, tj. **Gemini Flash-Lite** verze **3.1** nebo **3.5**. "
        "Na kontrolu notebooků stačí a odpověď je výrazně rychlejší i levnější než u modelů Pro."
    )
    if models_error:
        st.caption(f"⚠️ Seznam modelů se nepodařilo načíst: {models_error}")

    st.divider()
    side_by_side = st.toggle(
        "Notebook vedle nálezů",
        value=True,
        help="Zobrazí odevzdaný notebook v pravém sloupci vedle nálezů. Vypněte na menších obrazovkách – "
        "notebook pak najdete v samostatné záložce.",
    )

    st.divider()
    try:
        skill = load_skill()
    except OSError:
        skill = ""
        st.error("Soubor `skill.md` s pokyny nebyl nalezen.")
    with st.expander("📜 Pokyny pro kontrolu (skill.md)"):
        st.caption("Pokyny se posílají modelu jako systémová instrukce. Upravíte je v souboru `skill.md`.")
        st.markdown(skill)

    st.divider()
    st.caption(
        "**Postup:** 1) nahrajte notebooky · 2) spusťte kontrolu · 3) projděte nálezy a vypněte ty, "
        "se kterými nesouhlasíte · 4) zkopírujte zpětnou vazbu do Canvasu."
    )


# --- Hlavní stránka ----------------------------------------------------------

st.title("📝 Kontrola studentských notebooků")
st.caption(
    "Formální, metodická a strukturní kontrola Jupyter notebooků podle pokynů v `skill.md`. "
    "Výsledek je připravený pro vložení do Canvasu; hodnocení zůstává na učiteli."
)

uploads = st.file_uploader(
    "Nahrajte práce studentů",
    type=["ipynb", "md"],
    accept_multiple_files=True,
    help="Můžete nahrát více souborů najednou. Podporované formáty: Jupyter Notebook (.ipynb) a Markdown (.md).",
)

# Vzorové notebooky dodávané s aplikací
samples = {s.name: s for s in list_samples()}
chosen: list[Sample] = []
if samples:
    with st.expander("📚 Vzorové notebooky – vyzkoušejte kontrolu bez nahrávání", expanded=not uploads):
        st.caption(
            "Správně zpracované vzory splňují všechny body pokynů. Vzory s chybami obsahují záměrně vložené chyby; "
            "jejich seznam (klíč) uvidíte u výsledku a můžete jej porovnat s tím, co našel model. "
            "Vybrané vzory se přidají ke kontrolovaným souborům."
        )
        for kind, label in (("ok", "Správně zpracované"), ("chybne", "Se záměrnými chybami")):
            names = [n for n, smp in samples.items() if smp.kind == kind]
            if names:
                picked = st.pills(
                    label,
                    names,
                    selection_mode="multi",
                    format_func=lambda n: samples[n].label,
                    key=f"samples_{kind}",
                )
                chosen += [samples[n] for n in picked]

if not uploads and not chosen:
    st.info(
        "Začněte nahráním jednoho nebo více notebooků (.ipynb) – soubory můžete přetáhnout myší – "
        "nebo vyberte některý ze vzorových notebooků výše.",
        icon="⬆️",
    )
    st.stop()

docs: dict[str, ParsedDocument] = {}
raws: dict[str, bytes] = {}
sample_of: dict[str, Sample] = {}  # file_id → vzor (jen u vzorových notebooků)
for name, raw, sample in [(up.name, up.getvalue(), None) for up in uploads or []] + [
    (smp.name, smp.read(), smp) for smp in chosen
]:
    fid = file_id(name, raw)
    docs[fid], raws[fid] = parse_cached(name, raw), raw
    if sample:
        sample_of[fid] = sample


def origin_of(fid: str) -> str:
    sample = sample_of.get(fid)
    if sample is None:
        return "nahraný soubor"
    return "vzor bez chyb" if sample.kind == "ok" else "vzor s chybami"


results: dict[str, ReviewResult | str] = st.session_state.results


def status_of(fid: str) -> str:
    doc, res = docs[fid], results.get(fid)
    if doc.error:
        return "⛔ Nelze načíst"
    if res is None:
        return "⏳ Čeká na kontrolu"
    if isinstance(res, str):
        return "❌ Chyba analýzy"
    blocking = sum(f.zavaznost == "nepropustna_chyba" for f in res.review.nalezy)
    return f"✅ Hotovo – {blocking} nepropustných chyb" if blocking else "✅ Hotovo – bez nepropustných chyb"


# Přehled nahraných souborů
st.dataframe(
    [
        {
            "Soubor": d.name,
            "Původ": origin_of(fid),
            "Název (metadata)": d.title or ("— chybí —" if d.is_notebook else "n/a"),
            "Autor (metadata)": ", ".join(d.authors) or ("— chybí —" if d.is_notebook else "n/a"),
            "Buňky": d.n_markdown + d.n_code,
            "Obrázky": len(d.images),
            "Stav": status_of(fid),
        }
        for fid, d in docs.items()
    ],
    hide_index=True,
    width="stretch",
)

pending = [fid for fid, d in docs.items() if not d.error and not isinstance(results.get(fid), ReviewResult)]
c1, c2 = st.columns([1, 3], vertical_alignment="center")
with c1:
    run_clicked = st.button(
        f"🚀 Zkontrolovat ({len(pending)})" if pending else "✔ Vše zkontrolováno",
        type="primary",
        disabled=not pending or not api_key or not skill,
        width="stretch",
    )
with c2:
    if not api_key:
        st.warning("Pro spuštění kontroly zadejte v levém panelu Gemini API klíč.", icon="🔑")
    elif pending:
        st.caption(f"Model **{model}**. Kontrola jednoho notebooku trvá obvykle 20 s až 2 min.")


def run_review(fids: list[str]) -> None:
    with st.status(f"Kontroluji {len(fids)} soubor(ů)…", expanded=True) as status:
        for n, fid in enumerate(fids, start=1):
            doc = docs[fid]
            status.update(label=f"Kontroluji {n}/{len(fids)}: {doc.name}")
            st.write(f"⏳ {doc.name}")
            try:
                results[fid] = review_document(api_key, model, skill, doc)
                reset_selection(fid)
                st.write(f"✅ {doc.name} – hotovo za {results[fid].seconds:.0f} s")
            except ReviewError as exc:
                results[fid] = str(exc)
                st.write(f"❌ {doc.name}: {exc}")
            except Exception as exc:  # neočekávaná chyba – zobrazíme ji, ale nepřerušíme dávku
                results[fid] = f"Neočekávaná chyba: {exc}"
                st.write(f"❌ {doc.name}: {exc}")
        failed = sum(isinstance(results.get(f), str) for f in fids)
        status.update(
            label="Kontrola dokončena" + (f" ({failed} s chybou)" if failed else ""),
            state="error" if failed == len(fids) else "complete",
            expanded=bool(failed),
        )


if run_clicked:
    run_review(pending)
    st.rerun()

for d in docs.values():
    if d.error:
        st.error(f"**{d.name}:** {d.error}", icon="⛔")


# --- Detail vybraného souboru -------------------------------------------------

st.divider()
valid = [fid for fid, d in docs.items() if not d.error]
if not valid:
    st.stop()

if len(valid) > 1:
    selected = st.selectbox(
        "Zobrazit výsledek pro",
        valid,
        format_func=lambda f: f"{docs[f].name}  ·  {status_of(f)}",
    )
else:
    selected = valid[0]


def render_findings(fid: str, res: ReviewResult) -> None:
    findings = res.review.nalezy
    if not findings:
        st.success("Model nenašel žádné nedostatky.", icon="🎉")
        return
    show = st.segmented_control(
        "Filtr",
        ["Vše", "Nepropustné chyby", "Doporučení"],
        default="Vše",
        key=f"filter_{fid}",
        label_visibility="collapsed",
    )
    st.caption("Odškrtnutím vyřadíte nález z výsledné zpětné vazby (např. pokud s ním nesouhlasíte).")
    for i, f in enumerate(findings):
        blocking = f.zavaznost == "nepropustna_chyba"
        if (show == "Nepropustné chyby" and not blocking) or (show == "Doporučení" and blocking):
            continue
        included = i not in excluded(fid)
        with st.container(border=True):
            head, toggle = st.columns([5, 1], vertical_alignment="center")
            with head:
                st.badge(
                    SEVERITY_LABEL[f.zavaznost],
                    icon=":material/block:" if blocking else ":material/lightbulb:",
                    color="red" if blocking else "blue",
                )
                title = f"**{i + 1}. {f.nazev}**"
                st.markdown(title if included else f"~~{title}~~")
                st.caption(f"{AREAS.get(f.oblast, f.oblast)} · {f.misto}")
            with toggle:
                st.checkbox(
                    "Zahrnout",
                    value=included,
                    key=f"inc_{fid}_{i}_{included}",
                    on_change=toggle_finding,
                    args=(fid, i),
                )
            if included:
                st.markdown(labeled("Popis problému", f.popis))
                st.markdown(labeled("Proč je to problematické", f.proc))
                st.markdown(labeled("Doporučená oprava", f.oprava))


def render_export(fid: str, res: ReviewResult) -> None:
    included = [i not in excluded(fid) for i in range(len(res.review.nalezy))]
    with_checklist = st.toggle("Přidat přehled kontrolních bodů", value=False, key=f"chk_{fid}")
    md_text = review_to_markdown(res.review, included, include_checklist=with_checklist)
    html_text = markdown_to_canvas_html(md_text)
    stem = docs[fid].name.rsplit(".", 1)[0]

    st.markdown(
        f"Do zpětné vazby je zahrnuto **{sum(included)} z {len(included)}** nálezů. "
        "Tlačítkem zkopírujete formátovaný text – v Canvasu jej vložte do editoru obsahu (Ctrl+V); "
        "matematické vzorce Canvas vykreslí automaticky."
    )
    copy_button(html_text, md_text)
    d1, d2, _ = st.columns([1, 1, 2])
    d1.download_button("⬇️ Markdown (.md)", md_text, f"{stem}_zpetna_vazba.md", "text/markdown", width="stretch")
    d2.download_button("⬇️ HTML (.html)", html_text, f"{stem}_zpetna_vazba.html", "text/html", width="stretch")

    view = st.segmented_control(
        "Zobrazení", ["Náhled", "Markdown", "HTML pro Canvas"], default="Náhled", key=f"view_{fid}"
    )
    with st.container(border=True, height=600):
        if view == "Markdown":
            st.code(md_text, language="markdown", wrap_lines=True)
        elif view == "HTML pro Canvas":
            st.caption("Alternativa: v editoru Canvasu přepněte do režimu HTML (ikona </>) a vložte tento kód.")
            st.code(html_text, language="html", wrap_lines=True)
        else:
            st.markdown(md_text)


def cell_marks(fid: str, res: ReviewResult | None) -> dict[int, list[tuple[int, bool]]]:
    """Buňka → seznam (číslo nálezu, je nepropustná chyba) pro zahrnuté nálezy."""
    marks: dict[int, list[tuple[int, bool]]] = {}
    if isinstance(res, ReviewResult):
        for i, f in enumerate(res.review.nalezy):
            if i not in excluded(fid):
                for cell in referenced_cells(f.misto):
                    marks.setdefault(cell, []).append((i + 1, f.zavaznost == "nepropustna_chyba"))
    return marks


def render_output(out: CellOutput) -> None:
    if out.kind == "text":
        st.code(out.content, language=None, wrap_lines=True)
    elif out.kind == "stderr":
        st.caption("stderr")
        st.code(out.content, language=None, wrap_lines=True)
    elif out.kind == "error":
        st.error(out.content, icon=":material/error:")
        with st.expander("Traceback"):
            st.code((out.data or b"").decode(), language=None)
    elif out.kind == "image" and out.data:
        st.image(out.data)
    elif out.kind == "svg":
        st.image(out.content)
    elif out.kind == "html":
        st.html(out.content)  # Streamlit HTML sanitizuje, skripty se nespouštějí
    elif out.kind in ("markdown", "latex"):
        st.markdown(out.content)
    elif out.kind == "note":
        st.caption(out.content)


_DISPLAY_MATH = re.compile(r"\$\$(.+?)\$\$", re.S)


def jupyter_markdown(text: str) -> str:
    """Streamlit vykreslí $$…$$ jako samostatný vzorec, jen když ohraničení stojí na vlastních řádcích."""
    return _DISPLAY_MATH.sub(lambda m: f"\n\n$$\n{m.group(1).strip()}\n$$\n\n", text)


def render_submitted(doc: ParsedDocument, marks: dict[int, list[tuple[int, bool]]]) -> None:
    """Vykreslí odevzdaný notebook tak, jak jej vidí student (Markdown, kód, výstupy)."""
    if doc.is_notebook:
        st.markdown(
            f"**Metadata** – název: {doc.title or ':red[chybí]'} · autor: {', '.join(doc.authors) or ':red[chybí]'}"
        )
    for cell in doc.cells:
        if doc.is_notebook:
            with st.container(horizontal=True, vertical_alignment="center", gap="small"):
                label = {"markdown": "Markdown", "code": "Kód", "raw": "Raw"}[cell.kind]
                if cell.kind == "code":
                    label += f" [{cell.execution_count}]" if cell.execution_count else " – nespuštěno"
                st.caption(f"**Buňka {cell.number}** · {label}", width="content")
                for n, blocking in marks.get(cell.number, []):
                    st.badge(
                        f"{'Chyba' if blocking else 'Doporučení'} {n}",
                        icon=":material/block:" if blocking else ":material/lightbulb:",
                        color="red" if blocking else "blue",
                        width="content",
                    )
        if cell.kind == "markdown":
            if cell.source.strip():
                st.markdown(jupyter_markdown(cell.source))
            for img in cell.attachments:
                st.image(img)
        elif cell.kind == "code":
            st.code(cell.source, language=doc.language, wrap_lines=True)
            for out in cell.outputs:
                render_output(out)
        else:
            st.code(cell.source, language=None, wrap_lines=True)
    if not doc.cells:
        st.caption("Notebook neobsahuje žádné buňky.")


def render_model_input(doc: ParsedDocument) -> None:
    st.caption("Takto aplikace předává notebook modelu: text s očíslovanými buňkami a přiložené obrázky.")
    with st.container(border=True, height=600):
        st.code(doc.text, language="markdown", wrap_lines=True)
    if doc.images:
        st.markdown(f"**Přiložené obrázky ({len(doc.images)})**")
        cols = st.columns(3)
        for n, img in enumerate(doc.images):
            cols[n % 3].image(img.data, caption=img.label)


def file_controls(fid: str, doc: ParsedDocument) -> None:
    """Stažení vzorového notebooku a tlačítko „Vytvořit PDF“ (po převodu nahrazené stažením PDF)."""
    if not doc.is_notebook:
        return
    with st.container(horizontal=True):
        if fid in sample_of:
            st.download_button(
                "Stáhnout notebook",
                raws[fid],
                doc.name,
                "application/x-ipynb+json",
                icon=":material/download:",
                key=f"dlnb_{fid}",
            )
        pdf_button(fid, doc)


def pdf_button(fid: str, doc: ParsedDocument) -> None:
    key = f"pdf_{fid}"
    if key in st.session_state:
        st.download_button(
            "Stáhnout PDF",
            st.session_state[key],
            f"{doc.name.rsplit('.', 1)[0]}.pdf",
            "application/pdf",
            icon=":material/download:",
            key=f"dl_{fid}",
        )
    elif st.button(
        "Vytvořit PDF",
        icon=":material/picture_as_pdf:",
        key=f"mkpdf_{fid}",
        help="Převede odevzdaný notebook do PDF tak, jak vypadá v Jupyteru (včetně vzorců a grafů).",
    ):
        with st.spinner("Převádím notebook do PDF…"):
            try:
                st.session_state[key] = pdf_cached(raws[fid], doc.title)
            except PdfError as exc:
                st.error(str(exc), icon="📄")
                return
        st.rerun(scope="fragment")


def submitted_panel(fid: str, doc: ParsedDocument, marks: dict[int, list[tuple[int, bool]]], height: int = 900) -> None:
    file_controls(fid, doc)
    for w in doc.warnings:
        st.warning(w, icon="⚠️")
    with st.container(border=True, height=height):
        render_submitted(doc, marks)


@st.fragment
def render_detail(fid: str) -> None:
    doc, res = docs[fid], results.get(fid)

    st.subheader(doc.name)
    sample = sample_of.get(fid)
    if sample and sample.kind == "ok":
        st.success(
            "Vzorový notebook bez chyb – splňuje všechny body pokynů. Kontrola by v něm neměla najít "
            "žádnou nepropustnou chybu.",
            icon="📚",
        )
    elif sample:
        with st.expander(f"🔑 Klíč chyb – vzor obsahuje záměrně vložené chyby ({sample.errors_text})"):
            st.caption("Porovnejte se zjištěními modelu. Studentům klíč neposkytujte.")
            st.markdown("\n".join(f"- {e}" for e in sample.errors))

    if not isinstance(res, ReviewResult):
        if res is None:
            st.info("Soubor zatím nebyl zkontrolován. Spusťte kontrolu tlačítkem výše.", icon="⏳")
        else:
            st.error(res, icon="❌")
            if st.button("🔁 Zkusit znovu", key=f"retry_{fid}", disabled=not api_key):
                run_review([fid])
                st.rerun()
        t1, t2 = st.tabs(["📓 Odevzdaný notebook", "🤖 Vstup pro model"])
        with t1:
            submitted_panel(fid, doc, {})
        with t2:
            render_model_input(doc)
        return

    review = res.review
    blocking = sum(f.zavaznost == "nepropustna_chyba" for f in review.nalezy)
    recommendations = len(review.nalezy) - blocking
    ok_points = sum(cp.stav == "splneno" for cp in review.kontrolni_body)
    marks = cell_marks(fid, res)

    if side_by_side:
        left, right = st.columns([1, 1], gap="medium")
    else:
        left, right = st.container(), None

    with left:
        m1, m2, m3 = st.columns(3)
        m1.metric("Nepropustné chyby", blocking, border=True)
        m2.metric("Doporučení", recommendations, border=True)
        m3.metric("Kontrolní body", f"{ok_points} / {len(CHECKPOINTS)}", border=True, help="Počet splněných bodů")

        tokens = (
            f" · {res.prompt_tokens:,} + {res.output_tokens:,} tokenů".replace(",", " ") if res.prompt_tokens else ""
        )
        info, again = st.columns([3, 2], vertical_alignment="center")
        info.caption(f"Model {res.model} · {res.seconds:.0f} s{tokens}")
        if again.button(
            "🔁 Zkontrolovat znovu",
            key=f"again_{fid}",
            disabled=not api_key,
            width="stretch",
            help=f"Spustí novou kontrolu modelem {model}.",
        ):
            run_review([fid])
            st.rerun()

        labels = ["🔎 Nálezy", "✅ Kontrolní body", "📤 Pro Canvas"]
        if not side_by_side:
            labels.append("📓 Odevzdaný notebook")
        labels.append("🤖 Vstup pro model")
        tabs = dict(zip(labels, st.tabs(labels), strict=True))
        with tabs["🔎 Nálezy"]:
            render_findings(fid, res)
        with tabs["✅ Kontrolní body"]:
            by_key = {cp.bod: cp for cp in review.kontrolni_body}
            for key, label in CHECKPOINTS.items():
                cp = by_key.get(key)
                with st.container(border=True):
                    if cp:
                        st.markdown(f"{STATUS_ICON[cp.stav]} **{label}** — {STATUS_TEXT[cp.stav]}")
                        st.caption(cp.komentar)
                    else:
                        st.markdown(f"❔ **{label}** — model bod nevyhodnotil")
        with tabs["📤 Pro Canvas"]:
            render_export(fid, res)
        if "📓 Odevzdaný notebook" in tabs:
            with tabs["📓 Odevzdaný notebook"]:
                submitted_panel(fid, doc, marks)
        with tabs["🤖 Vstup pro model"]:
            render_model_input(doc)

    if right is not None:
        with right:
            st.markdown("**📓 Odevzdaný notebook**")
            st.caption("Štítky u buněk ukazují čísla nálezů, které se k buňce vztahují.")
            submitted_panel(fid, doc, marks, height=1000)


render_detail(selected)
