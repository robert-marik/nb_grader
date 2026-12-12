# Kontrola studentských notebooků

Streamlit aplikace, která pomocí modelu Gemini kontroluje studentské Jupyter notebooky
po formální, metodické a strukturní stránce a připraví zpětnou vazbu pro studenta.
Pravidla kontroly jsou v souboru [`skill.md`](skill.md) – posílají se modelu jako systémová instrukce
a lze je upravovat bez zásahu do kódu.

Kontrola jde spustit i přímo v JupyterHubu (TLJH) z menu **MENDELU** v JupyterLabu. Rozšíření nbcheck je v repu
[tljh](https://github.com/robert-marik/tljh/tree/main/nbcheck), zde je jen skript [`jupyterhub/check.py`](jupyterhub/check.py),
který rozšíření na serveru spouští (`/opt/nb_grader/jupyterhub/check.py`).

## Spuštění na lokále

Potřebujete pouze [uv](https://docs.astral.sh/uv/getting-started/installation/) a `make`.
Správnou verzi Pythonu i všechny balíčky si uv stáhne sám; `make install` stáhne také Chromium pro export do PDF.

```bash
make env    # vytvoří .env – doplňte do něj GEMINI_API_KEY (https://aistudio.google.com/apikey)
make run    # nainstaluje závislosti a spustí aplikaci na http://localhost:8501
```

Klíč lze zadat i přímo v aplikaci v levém panelu. Přehled všech příkazů: `make help`.

| Příkaz              | Popis                                                              |
| ------------------- | ------------------------------------------------------------------ |
| `make run`          | spustí aplikaci (`PORT=8502 make run` pro jiný port)               |
| `make dev`          | spustí aplikaci s automatickým načtením při změně kódu             |
| `make check`        | lint (ruff) a testy (pytest)                                       |
| `make format`       | naformátuje kód                                                    |
| `make upgrade`      | aktualizuje závislosti na nejnovější verze a přegeneruje `requirements.txt` |
| `make vzory`        | vygeneruje a spustí vzorové notebooky do `vzory/` a `vzory_chybne/` |
| `make clean`        | smaže `.venv` a mezisoubory                                        |

## Jak aplikace funguje

1. Nahrajete jeden nebo více souborů `.ipynb` (případně `.md`), nebo vyberete některý ze vzorových notebooků
   (správně zpracované i se záměrnými chybami; u chybných aplikace zobrazí klíč chyb pro porovnání).
2. Aplikace převede notebook na text s očíslovanými buňkami, přečte metadata (`title`, `authors`)
   a přiloží obrázky z výstupů, aby model mohl zkontrolovat i grafy.
3. Model vrátí strukturovaný výsledek: stav pěti kontrolních bodů a seznam nálezů
   (nepropustná chyba / doporučení).
4. Vedle nálezů vidíte vykreslený odevzdaný notebook; u buněk jsou štítky s čísly nálezů, které se jich týkají.
   Notebook lze stáhnout i jako PDF (vzhled jako v Jupyteru, včetně vzorců a grafů).
5. Nálezy, se kterými nesouhlasíte, vyřadíte zaškrtávátkem a zpětnou vazbu zkopírujete
   jedním tlačítkem jako formátovaný text (případně stáhnete jako Markdown nebo HTML).

## Struktura

- `app.py` – uživatelské rozhraní (Streamlit)
- `skill.md` – pokyny pro kontrolu
- `grader/notebook.py` – převod notebooku na text a obrázky
- `grader/review.py` – volání Gemini a schéma odpovědi
- `grader/export.py` – sestavení zpětné vazby (Markdown a HTML)
- `grader/samples.py` – vzorové notebooky dostupné v aplikaci
- `grader/pdf.py` – export notebooku do PDF (nbconvert + Chromium přes Playwright)
- `vzory/` – vzorové notebooky splňující všechny body ze `skill.md`; generuje je `scripts/vytvor_vzory.py`
- `vzory_chybne/` – tytéž notebooky se záměrnými chybami pro testování aplikace; seznam chyb je v `_KLIC_CHYB.md`
- `jupyterhub/check.py` – skript kontroly pro rozšíření nbcheck v JupyterHubu (rozšíření je v repu tljh)
- `requirements.txt` – generovaný z `uv.lock` (`make requirements`) pro prostředí bez uv, např. Streamlit Community Cloud
