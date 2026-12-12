# Kontrola notebooku přímo v JupyterHubu (TLJH)

Rozšíření JupyterLabu `nbcheck` přidá do menu **MENDELU** podmenu **Zkontrolovat notebook pro předmět DMP**
se seznamem modelů Gemini, které jsou právě dostupné pro klíč studenta. Nejnovější jsou nahoře, model
předvolený v NBI je označený „(výchozí)“. Student tak může zkusit nejlepší model, na který dosáhne.
Zvolený model pošle otevřený notebook, i neuložený, skriptu, který určí admin. Výsledek se zobrazí v panelu
vpravo od notebooku.
Výchozí skript [`check.py`](check.py) používá stejné jádro jako Streamlit aplikace (`grader/`, pravidla v
[`skill.md`](../skill.md)) a **Gemini klíč studenta z Notebook Intelligence** (`~/.jupyter/nbi/config.json`,
položka `api_key`). Výchozí model bere odtamtud (`model_id`), jinak z `/opt/tljh/user/share/jupyter/nbi/config.json`,
jinak `gemini-3.1-flash-lite`. Studentům bez klíče se místo seznamu modelů ukáže hláška, ať ho nastaví v NBI → Settings.
Po nastavení klíče stačí v podmenu kliknout na poslední položku **Načíst seznam modelů znovu**.

Stejný seznam nabízí rozšíření i v **NBI → Settings**: pod polem **Model** je rozbalovací menu, výběr se zapíše
do pole a uloží tlačítkem Save. Ručně napsat jiný model jde dál. Bez klíče je menu neaktivní s hláškou; po uložení
klíče stačí nastavení zavřít a otevřít znovu. Pole se hledá podle placeholderu NBI 6.3 (anglicky a česky),
po upgradu NBI zkontrolovat, že se menu pořád ukazuje.

Ověřeno s TLJH 2.0.0, JupyterLab 4.6.6, google-genai 3.6.1.

## Instalace na server (TLJH)

```bash
sudo git clone https://github.com/robert-marik/nb_grader /opt/nb_grader
sudo /opt/tljh/user/bin/pip install nbcheck-0.12.0-py3-none-any.whl markdown
```

Wheel je příloha [GitHub release](https://github.com/robert-marik/nb_grader/releases), nebo ho sestavte
podle oddílu Build. Pak Hub → Admin → *Stop All* a uživatelé si spustí server znovu.

Kontrola: `/opt/tljh/user/bin/jupyter server extension list` a `jupyter labextension list` musí ukázat
`nbcheck enabled`.

**Aktualizace pravidel nebo kódu kontroly:** `sudo git -C /opt/nb_grader pull`. Restart není potřeba,
skript se spouští při každé kontrole znovu. Nový wheel je potřeba jen při změně v `jupyterhub/src`,
`schema` nebo `nbcheck/`. Po jeho instalaci stačí studentům obnovit stránku (Ctrl+Shift+R).

## Sdílení notebooků (služba `verejne` na TLJH)

Rozšíření podporuje službu hubu `/services/verejne/` (`verejne.py` v konfiguraci TLJH, návod v jejím NAVOD.md,
oddíl 8). Sdílené kopie jsou v `~/sdilene/<název>-<32 hex>/` (symlink do `/srv/verejne/sdilene/<jmeno>`, zakládá hub
při startu serveru). Sdílet odkazem může každý, do seznamu zveřejněných jen ten, koho správce přidá do unixové skupiny
`verejne` (`GET /nbcheck/seznam` → `{"povoleno": bool}`); ostatním dialog i přehled ukážou „čeká na schválení“.
- **MENDELU → Sdílet…**: dialog (zařazení do seznamu zveřejněných, název, autoři, klíčová slova), pak uloží kopii
  notebooku a ukáže odkaz. Znovu = aktualizace téže kopie, odkaz se nemění (cesta v metadatech `verejne.cesta`).
- **MENDELU → Moje sdílené notebooky**: přehled sdílení (odkaz, do seznamu / jen odkazem, upravit, zrušit).
- **MENDELU → Zrušit sdílení**: smaže kopii otevřeného notebooku.
- **MENDELU → Vlastnosti notebooku…**: totéž jako dialog sdílení, jen uloží metadata (`title`, `authors: [{name}]`,
  `keywords: [str]`, `verejne: {cesta, seznam}`).
- **MENDELU → Zveřejněné notebooky** otevře jejich seznam v nové záložce.
- `lab?nbopen=<hub>/services/verejne/raw/X.ipynb` zkopíruje notebook do aktuální složky a otevře ho.
  Na tuto adresu vede tlačítko „Otevřít v mém Jupyteru“ na zveřejněné stránce.
  Jiné adresy rozšíření ignoruje. Bez služby se položky v menu ukážou, ale nefungují.

## Odevzdávání notebooků učitelům (služba `odevzdani` na TLJH)

Server část přeposílá `/nbcheck/odevzdani/<cesta>` službě `odevzdani.py` (konfigurace TLJH, NAVOD.md oddíl 9;
adresa `c.NbCheck.odevzdani_url`, výchozí `http://127.0.0.1:10102`) s tokenem serveru uživatele, podle kterého služba
pozná, kdo volá. Třídy (učitelé, studenti, úkoly), archiv verzí a e-maily řeší služba.
- **MENDELU → Odevzdat…**: odevzdá otevřený notebook (výběr třídy a úkolu, poznámka).
- **MENDELU → Odevzdání**: přehled (student: moje úkoly, učitel: studenti × úkoly), verze s komentáři, Otevřít
  (kopie do `~/odevzdani/…`), Porovnat s předchozí (nbdime, `pip install nbdime`), Otevřít k hodnocení, Uznat bez komentářů.
- **MENDELU → Vložit komentář učitele**: pod aktivní buňku markdown buňka ve žlutém rámečku
  (`<div class="alert alert-warning">`, styl z JupyterLabu, platí i v nbdime a na stránce verejne.py) s `💬 **jméno:**`.
  V Labu má celá buňka s komentářem žluté pozadí (třída `nbcheck-komentar`), i v režimu úprav.
- Otevřít jde jen verze na tahu: učitel odevzdanou, student vrácenou, po uznání oba. Po odevzdání, vrácení
  nebo uznání se kopie z `~/odevzdani/` zavře; znovu odevzdat před vrácením odmítne služba.
- Lokální kopie verzí mají zamčené buňky (metadata `editable`/`deletable: false`): učitel buňky studenta
  (spouštět je smí), student komentáře (buňky s metadaty `odevzdani.komentar`). Do archivu jdou bez zámků.
- **MENDELU → Vrátit k přepracování…** / **Uznat jako splněné…**: na verzi otevřené k hodnocení (metadata
  `odevzdani: {trida, ukol, student, n}`), s celkovým komentářem.

## Zveřejnění jako GitHub gist

- **MENDELU → Zveřejnit jako gist…**: uloží notebook (i s neuloženými změnami) jako gist pod účtem uživatele a ukáže
  odkaz (náhled i na nbviewer.org/gist/<id>). Poprvé se volí tajný (výchozí, najde ho jen ten, kdo má odkaz) nebo veřejný gist.
  Znovu = aktualizace téhož gistu (metadata `gist: {id, soubor, verejny}`). Má-li notebook jiné jméno než soubor
  v gistu (přejmenovaný, zkopírovaný), zeptá se: Aktualizovat, nebo Nový gist. Do gistu nejdou metadata `gist`
  a `verejne`; cizí gist (stažená kopie) se neaktualizuje, vznikne nový.
- **MENDELU → GitHub token…**: každý uživatel vloží svůj token s oprávněním `gist` (classic token, odkaz v dialogu;
  prázdné = smazat). Token ověří GitHub a uloží se na serveru do `~/.config/nbcheck/github-token` (600), do prohlížeče
  ani do notebooku se nedostane. Bez tokenu se dialog ukáže sám při prvním zveřejnění. Server musí mít přístup
  na api.github.com.

## Kde se příkaz zobrazuje

Ve výchozím stavu je výběr modelu v menu **MENDELU**. Kontrolu výchozím modelem spustí také paleta příkazů
(Ctrl+Shift+C) a kontextové menu notebooku (pravé tlačítko). Tlačítko **Kontrola DMP** v liště notebooku,
rovněž s výchozím modelem, je vypnuté, aby nepřekáželo, když se hub používá i na jinou práci.
Admin to přepne pro všechny v `/opt/tljh/user/share/jupyter/lab/settings/overrides.json`.
Soubor vytvořte, pokud neexistuje. Změna se projeví po *Stop All*.

```json
{
  "@jupyterlab/notebook-extension:panel": {
    "toolbar": [{ "name": "nbcheck", "disabled": false }]
  },
  "@jupyterlab/mainmenu-extension:plugin": {
    "menus": [{ "id": "jp-mainmenu-nbcheck", "disabled": true }]
  }
}
```

První položka zapne tlačítko, druhá schová menu MENDELU (i s položkami ke zveřejňování). Použijte jen to, co chcete změnit.

## Vlastní skript

Příkaz se nastavuje v `/opt/tljh/user/etc/jupyter/jupyter_server_config.py`:

```python
c.NbCheck.command = ["/opt/tljh/user/bin/python3", "/opt/nb_grader/jupyterhub/check.py"]  # výchozí
c.NbCheck.timeout = 300  # s, pak se skript ukončí
```

Rozhraní skriptu: **stdin = JSON notebooku, `NBCHECK_PATH` = cesta k notebooku, `NBCHECK_MODEL` = model
zvolený v menu (prázdné = výchozí), stdout = Markdown pro studenta, exit ≠ 0 → text ze stderr se ukáže jako chyba.**
Pro podmenu se skript volá s parametrem `--models` a vypíše `{"models": [...], "default": "..."}`.
Při chybě se poslední řádek stderr ukáže v podmenu místo seznamu. Skript běží pod studentem.
Různá pravidla pro různé úlohy: skript si je může vybrat podle `NBCHECK_PATH`.

Test skriptu bez Labu, pod uživatelem s klíčem v NBI:
`sudo -u jupyter-<user> -H /opt/tljh/user/bin/python3 /opt/nb_grader/jupyterhub/check.py < notebook.ipynb`.
Chyby skriptu jsou i v logu: `sudo journalctl -u jupyter-<user> | grep nbcheck`.

## Build

Stačí kdekoli s node ≥ 20:

```bash
cd jupyterhub
python3 -m venv /tmp/nbb && . /tmp/nbb/bin/activate && pip install jupyterlab==4.6.6 build
jlpm install && jlpm build && python -m build --wheel      # → dist/nbcheck-0.12.0-py3-none-any.whl
```

## Soubory

- `src/index.ts` – příkaz a panel s reportem
- `schema/plugin.json` – kde se příkaz zobrazuje (menu, kontextové menu, tlačítko v liště). Podmenu má
  20 pevných položek (`slot` 0–19), které se naplní názvy modelů. Nepoužité jsou skryté.
- `nbcheck/__init__.py` – serverová část: `POST /nbcheck` spustí skript, `/nbcheck/gist` gisty
  (`python nbcheck/__init__.py` = self-test, Python ≥ 3.11)
- `check.py` – výchozí skript nad `grader/`
