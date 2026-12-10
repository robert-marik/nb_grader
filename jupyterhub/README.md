# Kontrola notebooku přímo v JupyterHubu (TLJH)

Rozšíření JupyterLabu `nbcheck` přidá příkaz **Zkontrolovat notebook (AI)**. Příkaz pošle otevřený notebook,
i neuložený, skriptu, který určí admin. Výsledek se zobrazí v panelu vpravo od notebooku.
Výchozí skript [`check.py`](check.py) používá stejné jádro jako Streamlit aplikace (`grader/`, pravidla v
[`skill.md`](../skill.md)) a **Gemini klíč studenta z Notebook Intelligence** (`~/.jupyter/nbi/config.json`,
položka `api_key`). Model bere odtamtud (`model_id`), jinak z `/opt/tljh/user/share/jupyter/nbi/config.json`,
jinak `gemini-3.1-flash-lite`. Studenti bez klíče dostanou hlášku, ať ho nastaví v NBI → Settings.

Ověřeno s TLJH 2.0.0, JupyterLab 4.6.6, google-genai 3.6.1.

## Instalace na server (TLJH)

```bash
sudo git clone https://github.com/robert-marik/nb_grader /opt/nb_grader
sudo /opt/tljh/user/bin/pip install nbcheck-0.2.0-py3-none-any.whl markdown
```

Wheel je příloha [GitHub release](https://github.com/robert-marik/nb_grader/releases), nebo ho sestavte
podle oddílu Build. Pak Hub → Admin → *Stop All* a uživatelé si spustí server znovu.

Kontrola: `/opt/tljh/user/bin/jupyter server extension list` a `jupyter labextension list` musí ukázat
`nbcheck enabled`.

**Aktualizace pravidel nebo kódu kontroly:** `sudo git -C /opt/nb_grader pull`. Restart není potřeba,
skript se spouští při každé kontrole znovu. Nový wheel je potřeba jen při změně v `jupyterhub/src`,
`schema` nebo `nbcheck/`. Po jeho instalaci stačí studentům obnovit stránku (Ctrl+Shift+R).

## Kde se příkaz zobrazuje

Ve výchozím stavu je v menu **Kontrola**, v paletě příkazů (Ctrl+Shift+C) a v kontextovém menu notebooku
(pravé tlačítko). Tlačítko v liště notebooku je vypnuté, aby nepřekáželo, když se hub používá i na jinou práci.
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

První položka zapne tlačítko, druhá schová menu Kontrola. Použijte jen to, co chcete změnit.

## Vlastní skript

Příkaz se nastavuje v `/opt/tljh/user/etc/jupyter/jupyter_server_config.py`:

```python
c.NbCheck.command = ["/opt/tljh/user/bin/python3", "/opt/nb_grader/jupyterhub/check.py"]  # výchozí
c.NbCheck.timeout = 300  # s, pak se skript ukončí
```

Rozhraní skriptu: **stdin = JSON notebooku, `NBCHECK_PATH` = cesta k notebooku, stdout = Markdown
pro studenta, exit ≠ 0 → text ze stderr se ukáže jako chyba.** Skript běží pod studentem.
Různá pravidla pro různé úlohy: skript si je může vybrat podle `NBCHECK_PATH`.

Test skriptu bez Labu, pod uživatelem s klíčem v NBI:
`sudo -u jupyter-<user> -H /opt/tljh/user/bin/python3 /opt/nb_grader/jupyterhub/check.py < notebook.ipynb`.
Chyby skriptu jsou i v logu: `sudo journalctl -u jupyter-<user> | grep nbcheck`.

## Build

Stačí kdekoli s node ≥ 20:

```bash
cd jupyterhub
python3 -m venv /tmp/nbb && . /tmp/nbb/bin/activate && pip install jupyterlab==4.6.6 build
jlpm install && jlpm build && python -m build --wheel      # → dist/nbcheck-0.2.0-py3-none-any.whl
```

## Soubory

- `src/index.ts` – příkaz a panel s reportem
- `schema/plugin.json` – kde se příkaz zobrazuje (menu, kontextové menu, tlačítko v liště)
- `nbcheck/__init__.py` – serverová část: `POST /nbcheck` spustí skript (`python nbcheck/__init__.py` = self-test)
- `check.py` – výchozí skript nad `grader/`
