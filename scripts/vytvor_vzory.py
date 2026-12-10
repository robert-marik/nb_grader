"""Vytvoří a spustí vzorové studentské notebooky.

* vzory/          – správně zpracované práce splňující pokyny ze skill.md,
* vzory_chybne/   – tytéž práce se záměrně vloženými chybami (klíč chyb je v _KLIC_CHYB.md).

Spuštění: make vzory   (případně: uv run --group vzory python scripts/vytvor_vzory.py)
"""

from __future__ import annotations

import re
import textwrap
from dataclasses import dataclass, field
from pathlib import Path

import nbformat
from nbclient import NotebookClient
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

ROOT = Path(__file__).resolve().parent.parent
OUT_OK = ROOT / "vzory"
OUT_BAD = ROOT / "vzory_chybne"
AUTHOR = "Jan Novák"

# --- Pomocné funkce -------------------------------------------------------------------

_PROTECTED = re.compile(r"(\$\$.*?\$\$|\$[^$\n]+\$|`[^`\n]+`)", re.S)
_PREPOSITION = re.compile(r"(?<![\w\u00a0])([vkszouaiVKSZOUAI]) +")


def _outside_math(text: str, func) -> str:
    parts = _PROTECTED.split(text)
    return "".join(p if _PROTECTED.fullmatch(p) else func(p) for p in parts)


def typografie(text: str) -> str:
    """Za jednopísmenné předložky a spojky vloží nezlomitelnou mezeru (mimo vzorce a kód)."""
    return _outside_math(text, lambda p: _PREPOSITION.sub("\\1\u00a0", p))


def dedent(text: str) -> str:
    return textwrap.dedent(text).strip()


def md(text: str):
    return new_markdown_cell(typografie(dedent(text)))


def code(text: str):
    return new_code_cell(dedent(text))


SETUP = '''
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FuncFormatter
from scipy.integrate import solve_ivp


def cz(cislo, des_mist=2):
    """Zapíše číslo s desetinnou čárkou podle české typografie."""
    return f"{cislo:.{des_mist}f}".replace(".", ",")


def ceske_osy(ax):
    """Nastaví na osách grafu desetinnou čárku a typografické minus."""
    formatovac = FuncFormatter(lambda hodnota, _: f"{hodnota:g}".replace(".", ",").replace("-", "−"))
    ax.xaxis.set_major_formatter(formatovac)
    ax.yaxis.set_major_formatter(formatovac)


plt.rcParams.update({"figure.figsize": (9, 5), "axes.grid": True, "grid.alpha": 0.3})
'''


# --- Popis vzorové práce -------------------------------------------------------------


@dataclass
class Vzor:
    soubor: str
    nazev: str
    souvislost: str  # ekologická souvislost, končí uvedením rovnice
    rovnice: str  # LaTeX (bez $$)
    rovnice_text: str  # tatáž rovnice jako prostý text (pro chybu „rovnice bez LaTeXu“)
    vysvetleni: list[tuple[str, str]]  # (klíč, věta) – vysvětlení jednotlivých veličin
    doplneni: str  # text za vysvětlením veličin
    cil: str
    reseni_text: str
    kod_model: str
    kod_vypocet: str
    kod_graf: str
    komentar: str
    zaver: str
    # varianty pro chybné notebooky
    zaver_rozpor: str = ""
    kod_model_jiny: str = ""
    kod_model_jiny_popis: str = ""
    graf_anglicky: list[tuple[str, str]] = field(default_factory=list)
    # stručné texty bez slovního popisu veličin (pro chybu „nevysvětlené veličiny“)
    reseni_text_strucne: str = ""
    cil_strucne: str = ""


def _vysvetleni_text(items: list[tuple[str, str]]) -> str:
    vety = [veta for _, veta in items]
    return "kde " + ", ".join(vety[:-1]) + " a " + vety[-1] + "."


# =====================================================================================
# 1. Logistická rovnice – vliv rychlosti růstu r
# =====================================================================================

V1 = Vzor(
    soubor="01_logisticka_rovnice_vliv_r.ipynb",
    nazev="Logistický růst populace: vliv rychlosti růstu",
    souvislost=r"""
        Populace v prostředí s omezenými zdroji nemůže růst neomezeně. S rostoucím počtem jedinců ubývá
        potravy a úkrytů, zesiluje vnitrodruhová konkurence a růst populace se zpomaluje, až se populace
        ustálí na velikosti, kterou prostředí dokáže dlouhodobě uživit. Tento jev popisuje logistická rovnice
        """,
    rovnice=r"\frac{\mathrm{d}x}{\mathrm{d}t} = r\,x\left(1 - \frac{x}{K}\right), \qquad x(0) = x_0,",
    rovnice_text="dx/dt = r*x*(1 - x/K),   x(0) = x0,",
    vysvetleni=[
        ("t", "$t$ je čas měřený v letech"),
        ("x", "$x$ je velikost populace měřená v počtech jedinců"),
        ("r", "$r$ je rychlost růstu per capita bez započtení nosné kapacity prostředí"),
        ("K", "$K$ je nosná kapacita prostředí, tedy největší velikost populace, kterou prostředí dlouhodobě uživí"),
        ("x0", "$x_0$ je počáteční velikost populace"),
    ],
    doplneni=r"""
        Člen $r\,x$ vyjadřuje rozmnožování populace úměrné počtu jedinců a činitel
        $\left(1 - \frac{x}{K}\right)$ zpomalení růstu vlivem vnitrodruhové konkurence.
        """,
    cil=r"""
        Rychlost růstu $r$ se mezi druhy výrazně liší. Vysoké hodnoty mají druhy s mnoha potomky a krátkou
        generační dobou, například hlodavci nebo hmyz, nízké hodnoty druhy s malým počtem potomků a dlouhým
        životem, například velcí savci. Cílem práce je zjistit, jak rychlost růstu $r$ ovlivňuje časový průběh
        velikosti populace.
        """,
    reseni_text=r"""
        Rovnici řešíme numericky funkcí `solve_ivp` z knihovny SciPy pro nosnou kapacitu $K = 1000$,
        počáteční velikost populace $x_0 = 10$ a pět hodnot rychlosti růstu $r = 0{,}2$; $0{,}4$; $0{,}6$;
        $0{,}8$ a $1{,}0$ na časovém intervalu od 0 do 40 let.
        """,
    reseni_text_strucne=r"""
        Rovnici řešíme numericky funkcí `solve_ivp` z knihovny SciPy pro $K = 1000$, $x_0 = 10$ a pět hodnot
        $r = 0{,}2$; $0{,}4$; $0{,}6$; $0{,}8$ a $1{,}0$ na časovém intervalu od 0 do 40 let.
        """,
    kod_model='''
        def logisticky_model(t, x, r, K):
            """Pravá strana logistické rovnice dx/dt = r x (1 - x/K)."""
            return r * x * (1 - x / K)
        ''',
    kod_model_jiny='''
        def logisticky_model(t, x, r, K):
            """Pravá strana logistické rovnice dx/dt = r x (1 - x/K)."""
            return r * x * np.log(K / x)
        ''',
    kod_model_jiny_popis="kód řeší Gompertzovu rovnici $\\dot x = r x \\ln(K/x)$ místo logistické rovnice",
    kod_vypocet="""
        K = 1000                               # nosná kapacita
        x0 = 10                                # počáteční velikost populace
        hodnoty_r = [0.2, 0.4, 0.6, 0.8, 1.0]  # rychlosti růstu
        t = np.linspace(0, 40, 401)            # časy, ve kterých počítáme řešení (roky)

        reseni = {}
        for r in hodnoty_r:
            vysledek = solve_ivp(logisticky_model, (t[0], t[-1]), [x0], args=(r, K),
                                 t_eval=t, rtol=1e-8, atol=1e-8)
            reseni[r] = vysledek.y[0]
        """,
    kod_graf="""
        barvy = plt.cm.viridis(np.linspace(0, 0.85, len(hodnoty_r)))

        fig, ax = plt.subplots()
        for r, barva in zip(hodnoty_r, barvy):
            ax.plot(t, reseni[r], color=barva, label=f"$r$ = {cz(r, 1)}")
        ax.axhline(K, color="gray", linestyle="--", label="nosná kapacita $K$")
        ax.set(xlabel="čas $t$ (roky)", ylabel="velikost populace $x$ (počet jedinců)", ylim=(0, 1100),
               title="Logistický růst pro různé hodnoty rychlosti růstu")
        ceske_osy(ax)
        ax.legend(loc="lower right")
        plt.show()
        """,
    graf_anglicky=[("Logistický růst pro různé hodnoty rychlosti růstu", "Logistic growth for different growth rates")],
    komentar=r"""
        Graf ukazuje, že velikost populace roste pro všechny hodnoty $r$ podle esovité (sigmoidní) křivky.
        Zpočátku populace roste téměř exponenciálně, protože zdrojů je dostatek. Přibližně od poloviny nosné
        kapacity se růst zpomaluje a populace se postupně blíží k nosné kapacitě $K = 1000$ jedinců. Všechny
        křivky směřují ke stejné hodnotě, rychlost růstu tedy výslednou velikost populace neovlivňuje. Ovlivňuje
        pouze strmost křivky: pro $r = 1$ je populace prakticky ustálená již po deseti letech, zatímco pro
        $r = 0{,}2$ dosahuje ani po čtyřiceti letech nosné kapacity jen přibližně z 97 %.
        """,
    zaver=r"""
        Numerickým řešením logistické rovnice pro pět hodnot rychlosti růstu $r$ jsme zjistili, že se populace
        vždy ustálí na nosné kapacitě prostředí $K$. Dlouhodobá velikost populace je tedy dána prostředím,
        nikoliv rychlostí rozmnožování. Rychlost růstu určuje pouze to, jak rychle se populace k nosné kapacitě
        blíží.

        Z ekologického hlediska to znamená, že druhy s nízkou rychlostí růstu se po narušení, například po
        nadměrném lovu nebo přírodní katastrofě, obnovují výrazně pomaleji než druhy s vysokou rychlostí růstu,
        a jsou proto zranitelnější.
        """,
    zaver_rozpor=r"""
        Numerickým řešením logistické rovnice pro pět hodnot rychlosti růstu $r$ jsme zjistili, že rychlost
        růstu určuje velikost, na které se populace ustálí. Čím vyšší je rychlost růstu, tím větší populaci
        prostředí uživí: pro $r = 0{,}2$ se populace ustálila přibližně na 500 jedincích, zatímco pro $r = 1$
        dosáhla nosné kapacity. Druhy s vyšší rychlostí růstu proto v daném prostředí dosahují vyšších
        početností než druhy s nízkou rychlostí růstu.
        """,
)


# =====================================================================================
# 2. Logistická rovnice – vliv nosné kapacity K
# =====================================================================================

V2 = Vzor(
    soubor="02_logisticka_rovnice_vliv_K.ipynb",
    nazev="Logistický růst populace: vliv nosné kapacity",
    souvislost=r"""
        Velikost populace, kterou prostředí dokáže dlouhodobě uživit, je dána množstvím potravy, vody,
        vhodných hnízdišť nebo úkrytů a mění se s kvalitou stanoviště. Zničení části biotopu ji snižuje, obnova
        krajiny ji naopak zvyšuje. Růst populace v prostředí s omezenými zdroji popisuje logistická rovnice
        """,
    rovnice=V1.rovnice,
    rovnice_text=V1.rovnice_text,
    vysvetleni=V1.vysvetleni,
    doplneni="",
    cil=r"""
        Cílem práce je zjistit, jak nosná kapacita $K$ ovlivňuje průběh růstu populace a velikost, na které
        se populace ustálí.
        """,
    reseni_text=r"""
        Rovnici řešíme numericky funkcí `solve_ivp` z knihovny SciPy na časovém intervalu od 0 do 30 let
        s rychlostí růstu $r = 0{,}5$ a počáteční velikostí populace $x_0 = 50$ pro čtyři hodnoty nosné
        kapacity $K = 250$; $500$; $750$ a $1000$.
        """,
    reseni_text_strucne=r"""
        Rovnici řešíme numericky funkcí `solve_ivp` z knihovny SciPy na časovém intervalu od 0 do 30 let
        pro $r = 0{,}5$, $x_0 = 50$ a čtyři hodnoty nosné kapacity $K = 250$; $500$; $750$ a $1000$.
        """,
    kod_model=V1.kod_model,
    kod_model_jiny='''
        def logisticky_model(t, x, r, K):
            """Pravá strana logistické rovnice dx/dt = r x (1 - x/K)."""
            return r * x * (1 - x / K) ** 2
        ''',
    kod_model_jiny_popis="v kódu je činitel $(1 - x/K)$ umocněn na druhou",
    kod_vypocet="""
        r = 0.5                            # rychlost růstu
        x0 = 50                            # počáteční velikost populace
        hodnoty_K = [250, 500, 750, 1000]  # nosné kapacity
        t = np.linspace(0, 30, 301)        # časy, ve kterých počítáme řešení (roky)

        reseni = {}
        for K in hodnoty_K:
            vysledek = solve_ivp(logisticky_model, (t[0], t[-1]), [x0], args=(r, K),
                                 t_eval=t, rtol=1e-8, atol=1e-8)
            reseni[K] = vysledek.y[0]
        """,
    kod_graf="""
        barvy = plt.cm.viridis(np.linspace(0, 0.85, len(hodnoty_K)))

        fig, ax = plt.subplots()
        for K, barva in zip(hodnoty_K, barvy):
            ax.plot(t, reseni[K], color=barva, label=f"$K$ = {K}")
            ax.axhline(K, color=barva, linestyle=":", linewidth=1)
        ax.set(xlabel="čas $t$ (roky)", ylabel="velikost populace $x$ (počet jedinců)", ylim=(0, 1100),
               title="Logistický růst pro různé nosné kapacity")
        ceske_osy(ax)
        ax.legend(loc="lower right", title="nosná kapacita")
        plt.show()
        """,
    graf_anglicky=[
        ("Logistický růst pro různé nosné kapacity", "Logistic growth for different carrying capacities"),
        ('title="nosná kapacita"', 'title="carrying capacity"'),
    ],
    komentar=r"""
        Graf zobrazuje vývoj populací se stejnou počáteční velikostí 50 jedinců v prostředích s různou nosnou
        kapacitou, kterou vyznačují tečkované čáry. Každá populace se ustálí právě na nosné kapacitě svého
        prostředí, tedy na 250, 500, 750 a 1000 jedincích. Ve větším prostředí roste populace rychleji v počtu
        jedinců za rok, ustálení jí však trvá o něco déle: populace s nosnou kapacitou 250 jedinců je ustálená
        přibližně po deseti letech, populace s nosnou kapacitou 1000 jedinců přibližně po patnácti letech.
        """,
    zaver=r"""
        Numerickým řešením logistické rovnice pro čtyři hodnoty nosné kapacity jsme ukázali, že nosná kapacita
        $K$ určuje velikost, na které se populace dlouhodobě ustálí, zatímco tvar a délku růstové křivky
        ovlivňuje jen málo.

        Z ekologického hlediska je velikost populace dlouhodobě dána kvalitou a rozlohou prostředí. Ochrana
        ohroženého druhu proto musí zahrnovat i ochranu jeho biotopu.
        """,
    zaver_rozpor=r"""
        Numerickým řešením logistické rovnice jsme ukázali, že nosná kapacita výslednou velikost populace
        neovlivňuje. Všechny populace se ustálily na přibližně stejné velikosti kolem 600 jedinců, nosná
        kapacita má vliv pouze na rychlost růstu. Ochrana biotopu proto pro velikost populace není rozhodující.
        """,
)


# =====================================================================================
# 3. Logistická rovnice s konstantním lovem
# =====================================================================================

V3 = Vzor(
    soubor="03_logisticka_rovnice_s_lovem.ipynb",
    nazev="Logistický model populace s konstantním lovem",
    souvislost=r"""
        Rybolov, myslivost nebo těžba dřeva odebírají z populací každý rok určité množství jedinců či biomasy.
        Hospodaření je udržitelné, pokud populace odebrané množství dokáže nahradit vlastním přírůstkem.
        Při příliš intenzivním lovu může populace zkolabovat, jako se to stalo na počátku 90. let 20. století
        u populace tresky obecné u pobřeží Newfoundlandu. Častým způsobem regulace je pevná roční kvóta, tedy
        stejné množství odlovené každý rok bez ohledu na aktuální stav populace. Vývoj populace lovené podle
        pevné kvóty popisuje logistická rovnice doplněná o konstantní lov
        """,
    rovnice=r"\frac{\mathrm{d}x}{\mathrm{d}t} = r\,x\left(1 - \frac{x}{K}\right) - h, \qquad x(0) = x_0,",
    rovnice_text="dx/dt = r*x*(1 - x/K) - h,   x(0) = x0,",
    vysvetleni=[
        ("t", "$t$ je čas měřený v letech"),
        ("x", "$x$ je celková biomasa populace ryb měřená v tunách"),
        ("r", "$r$ je rychlost růstu per capita bez započtení nosné kapacity prostředí"),
        ("K", "$K$ je nosná kapacita prostředí, tedy největší biomasa, kterou prostředí dlouhodobě uživí"),
        ("h", "$h$ je intenzita lovu, tedy biomasa odlovená za jeden rok"),
        ("x0", "$x_0$ je počáteční biomasa populace"),
    ],
    doplneni=r"""
        První člen pravé strany popisuje přirozený přírůstek populace, člen $-h$ odebírání biomasy lovem.
        Model má smysl jen pro kladnou biomasu: jakmile biomasa klesne na nulu, populace vymřela a lov končí.
        """,
    cil="Cílem práce je zjistit, jak intenzita lovu ovlivňuje vývoj populace ryb a kdy populace zkolabuje.",
    reseni_text=r"""
        Rovnici řešíme numericky funkcí `solve_ivp` z knihovny SciPy s rychlostí růstu $r = 0{,}5$, nosnou
        kapacitou $K = 1000$ a počáteční biomasou $x_0 = 800$ pro pět intenzit lovu $h = 0$; $50$; $100$;
        $125$ a $150$ na časovém intervalu od 0 do 60 let. Okamžik vymření populace, tedy pokles biomasy na
        nulu, zachytíme pomocí události (parametr `events`), při které se výpočet ukončí.
        """,
    kod_model='''
        def model_s_lovem(t, x, r, K, h):
            """Pravá strana logistické rovnice s konstantním lovem dx/dt = r x (1 - x/K) - h."""
            return r * x * (1 - x / K) - h
        ''',
    kod_model_jiny='''
        def model_s_lovem(t, x, r, K, h):
            """Pravá strana logistické rovnice s konstantním lovem dx/dt = r x (1 - x/K) - h."""
            return r * x * (1 - x / K) - h * x / K
        ''',
    kod_model_jiny_popis="v kódu je lov úměrný biomase ($h x / K$) místo konstantního lovu $h$",
    kod_vypocet='''
        def vymreni(t, x, r, K, h):
            """Událost: biomasa populace klesla na nulu."""
            return x[0]


        vymreni.terminal = True    # při vymření výpočet ukončíme
        vymreni.direction = -1     # hlídáme pouze pokles biomasy

        r = 0.5                              # rychlost růstu
        K = 1000                             # nosná kapacita
        x0 = 800                             # počáteční biomasa
        hodnoty_h = [0, 50, 100, 125, 150]   # intenzity lovu
        t = np.linspace(0, 60, 601)          # časy, ve kterých počítáme řešení (roky)

        reseni = {}
        for h in hodnoty_h:
            vysledek = solve_ivp(model_s_lovem, (t[0], t[-1]), [x0], args=(r, K, h), events=vymreni,
                                 t_eval=t, rtol=1e-8, atol=1e-8)
            cas_vymreni = vysledek.t_events[0][0] if vysledek.t_events[0].size else None
            reseni[h] = (vysledek.t, vysledek.y[0], cas_vymreni)
        ''',
    kod_graf="""
        barvy = plt.cm.viridis(np.linspace(0, 0.85, len(hodnoty_h)))

        fig, ax = plt.subplots()
        for h, barva in zip(hodnoty_h, barvy):
            t_h, x_h, cas_vymreni = reseni[h]
            ax.plot(t_h, x_h, color=barva, label=f"$h$ = {h}")
            if cas_vymreni is not None:
                ax.plot(cas_vymreni, 0, "x", color=barva, ms=10, mew=2)
        ax.set(xlabel="čas $t$ (roky)", ylabel="biomasa populace $x$ (tuny)", ylim=(-20, 1050),
               title="Vývoj biomasy populace ryb při různé intenzitě lovu")
        ceske_osy(ax)
        ax.legend(loc="lower right", title="intenzita lovu")
        plt.show()
        """,
    graf_anglicky=[
        ("Vývoj biomasy populace ryb při různé intenzitě lovu", "Fish population biomass for different harvest rates"),
        ('title="intenzita lovu"', 'title="harvest rate"'),
    ],
    komentar=r"""
        Graf zobrazuje vývoj biomasy populace se stejnou počáteční biomasou 800 tun při pěti intenzitách lovu.
        Bez lovu populace roste k nosné kapacitě 1000 tun. Při lovu 50 a 100 tun za rok se biomasa ustálí na
        nižších hodnotách, přibližně 887 a 724 tun. Při lovu 125 tun za rok biomasa klesá stále pomaleji
        a ani po šedesáti letech se zcela neustálí; na konci sledovaného období činí přibližně 530 tun. Při lovu
        150 tun za rok biomasa klesá stále rychleji a populace přibližně po 18,6 roku vymře (křížek). Zvýšení
        lovu o 25 tun za rok tak rozhoduje mezi přežitím a zhroucením populace.
        """,
    zaver=r"""
        Numerickým řešením logistického modelu s konstantním lovem jsme ukázali, že populace snese jen omezenou
        intenzitu lovu. Při lovu do 100 tun za rok se biomasa ustálí na hodnotě, která je tím nižší, čím
        intenzivnější je lov. Při lovu 125 tun za rok se biomasa ustaluje jen velmi pomalu a při lovu 150 tun
        za rok populace přibližně za 19 let vymře.

        Pevná roční kvóta, která nebere ohled na aktuální stav populace, je proto rizikový způsob hospodaření.
        Kvóta blízká hranici, kterou populace ještě snese, může po nepříznivém roce vést ke zhroucení populace.
        """,
    zaver_rozpor=r"""
        Numerickým řešením jsme ukázali, že populace přežije při všech zkoumaných intenzitách lovu. Ani při
        nejvyšší intenzitě 150 tun za rok populace nevymře a její biomasa se ustálí přibližně na 400 tunách.
        Pevná roční kvóta je proto bezpečný způsob hospodaření.
        """,
)


# =====================================================================================
# 4. Konkurence dvou populací
# =====================================================================================

V4 = Vzor(
    soubor="04_konkurence_dvou_populaci.ipynb",
    nazev="Mezidruhová konkurence dvou populací",
    souvislost=r"""
        Jestliže dva druhy v jednom prostředí využívají stejný omezený zdroj, například potravu, světlo nebo
        místo k hnízdění, vzájemně si konkurují. Každý jedinec jednoho druhu pak snižuje množství zdroje
        dostupného pro druhý druh a zpomaluje jeho růst. Ruský biolog Georgij Gause ve 30. letech 20. století
        v pokusech se dvěma druhy trepek ukázal, že při silné konkurenci jeden druh druhý zcela vytlačí.
        Mezidruhovou konkurenci popisuje Lotkův–Volterrův model konkurence
        """,
    rovnice=r"""
        \begin{aligned}
        \frac{\mathrm{d}x}{\mathrm{d}t} &= r_1\,x\left(1 - \frac{x + \alpha_{12}\,y}{K_1}\right),\\
        \frac{\mathrm{d}y}{\mathrm{d}t} &= r_2\,y\left(1 - \frac{y + \alpha_{21}\,x}{K_2}\right),
        \end{aligned}
        \qquad x(0) = x_0,\quad y(0) = y_0,
        """,
    rovnice_text="dx/dt = r1*x*(1 - (x + a12*y)/K1),   dy/dt = r2*y*(1 - (y + a21*x)/K2),",
    vysvetleni=[
        ("t", "$t$ je čas měřený v letech"),
        ("xy", "$x$ a $y$ jsou velikosti populací prvního a druhého druhu měřené v počtech jedinců"),
        ("r", "$r_1$ a $r_2$ jsou rychlosti růstu per capita obou druhů bez započtení nosné kapacity prostředí"),
        ("K1", "$K_1$ je nosná kapacita prostředí pro první druh, pokud by žil samostatně"),
        ("K2", "$K_2$ je obdobná nosná kapacita pro druhý druh"),
        (
            "a12",
            r"$\alpha_{12}$ je koeficient konkurence, který vyjadřuje, kolika jedincům prvního druhu odpovídá "
            "svým vlivem na růst prvního druhu jeden jedinec druhého druhu",
        ),
        ("a21", r"$\alpha_{21}$ obdobně vyjadřuje vliv jedince prvního druhu na růst druhého druhu"),
        ("x0", "$x_0$ a $y_0$ jsou počáteční velikosti populací"),
    ],
    doplneni="Bez konkurenčního druhu se každá z rovnic změní na logistickou rovnici.",
    cil=r"""
        Cílem práce je zjistit, jak síla vlivu prvního druhu na druhý, vyjádřená koeficientem $\alpha_{21}$,
        rozhoduje o tom, zda oba druhy koexistují, nebo jeden druh druhý vytlačí.
        """,
    reseni_text=r"""
        Soustavu řešíme numericky funkcí `solve_ivp` z knihovny SciPy na časovém intervalu od 0 do 60 let
        s rychlostmi růstu $r_1 = 0{,}8$ a $r_2 = 0{,}6$, nosnými kapacitami $K_1 = 1000$ a $K_2 = 800$,
        koeficientem konkurence $\alpha_{12} = 0{,}6$ a počátečními velikostmi populací $x_0 = y_0 = 50$.
        Koeficient $\alpha_{21}$ volíme postupně $0{,}3$; $0{,}6$ a $1{,}0$.
        """,
    reseni_text_strucne=r"""
        Soustavu řešíme numericky funkcí `solve_ivp` z knihovny SciPy na časovém intervalu od 0 do 60 let
        pro $r_1 = 0{,}8$, $r_2 = 0{,}6$, $K_1 = 1000$, $K_2 = 800$, $\alpha_{12} = 0{,}6$, $x_0 = y_0 = 50$
        a tři hodnoty $\alpha_{21} = 0{,}3$; $0{,}6$ a $1{,}0$.
        """,
    cil_strucne=r"Cílem práce je zjistit, jak hodnota $\alpha_{21}$ ovlivňuje vývoj obou populací.",
    kod_model='''
        def model_konkurence(t, z, r1, r2, K1, K2, a12, a21):
            """Pravá strana Lotkova–Volterrova modelu konkurence dvou druhů."""
            x, y = z
            dx = r1 * x * (1 - (x + a12 * y) / K1)
            dy = r2 * y * (1 - (y + a21 * x) / K2)
            return [dx, dy]
        ''',
    kod_model_jiny='''
        def model_konkurence(t, z, r1, r2, K1, K2, a12, a21):
            """Pravá strana Lotkova–Volterrova modelu konkurence dvou druhů."""
            x, y = z
            dx = r1 * x * (1 - (x + a21 * y) / K1)
            dy = r2 * y * (1 - (y + a12 * x) / K2)
            return [dx, dy]
        ''',
    kod_model_jiny_popis="v kódu jsou zaměněny koeficienty konkurence $\\alpha_{12}$ a $\\alpha_{21}$",
    kod_vypocet="""
        r1, r2 = 0.8, 0.6              # rychlosti růstu
        K1, K2 = 1000, 800             # nosné kapacity
        a12 = 0.6                      # vliv druhu 2 na druh 1
        z0 = [50, 50]                  # počáteční velikosti populací
        hodnoty_a21 = [0.3, 0.6, 1.0]  # vliv druhu 1 na druh 2
        t = np.linspace(0, 60, 601)    # časy, ve kterých počítáme řešení (roky)

        reseni = {}
        for a21 in hodnoty_a21:
            vysledek = solve_ivp(model_konkurence, (t[0], t[-1]), z0, args=(r1, r2, K1, K2, a12, a21),
                                 t_eval=t, rtol=1e-8, atol=1e-8)
            reseni[a21] = vysledek.y
        """,
    kod_graf="""
        barvy = plt.cm.viridis(np.linspace(0, 0.85, len(hodnoty_a21)))

        fig, ax = plt.subplots()
        for a21, barva in zip(hodnoty_a21, barvy):
            x, y = reseni[a21]
            ax.plot(t, x, color=barva, label=f"$\\\\alpha_{{21}}$ = {cz(a21, 1)}")
            ax.plot(t, y, color=barva, linestyle="--")
        ax.plot([], [], color="gray", label="druh 1 (plná čára)")
        ax.plot([], [], color="gray", linestyle="--", label="druh 2 (čárkovaná čára)")
        ax.set(xlabel="čas $t$ (roky)", ylabel="velikost populace (počet jedinců)", ylim=(0, 1100),
               title="Vývoj dvou konkurujících si populací pro různé hodnoty $\\\\alpha_{21}$")
        ceske_osy(ax)
        ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1))
        plt.show()
        """,
    graf_anglicky=[
        ("Vývoj dvou konkurujících si populací pro různé hodnoty", "Two competing populations for different values of"),
        ("druh 1 (plná čára)", "species 1 (solid line)"),
        ("druh 2 (čárkovaná čára)", "species 2 (dashed line)"),
    ],
    komentar=r"""
        Graf zobrazuje vývoj obou populací pro tři hodnoty koeficientu $\alpha_{21}$; plné čáry odpovídají
        prvnímu druhu, čárkované druhému. Pro $\alpha_{21} = 0{,}3$ se oba druhy ustálí přibližně na
        634 a 610 jedincích a pro $\alpha_{21} = 0{,}6$ přibližně na 813 a 313 jedincích. Oba druhy tedy
        koexistují, ale se silnějším vlivem prvního druhu ubývá druhého druhu a prvnímu druhu se uvolňují zdroje.
        Pro $\alpha_{21} = 1$ populace druhého druhu nejprve roste, kolem pátého roku dosáhne maxima přibližně
        200 jedinců a poté ji první druh postupně vytlačí, až prakticky vymře. První druh se pak ustálí na své
        nosné kapacitě 1000 jedinců.
        """,
    zaver=r"""
        Numerickým řešením Lotkova–Volterrova modelu konkurence jsme ukázali, že při slabším vlivu prvního
        druhu na druhý ($\alpha_{21} = 0{,}3$ a $0{,}6$) oba druhy koexistují pod svými nosnými kapacitami,
        přičemž s rostoucím $\alpha_{21}$ početnost druhého druhu klesá. Při silném vlivu ($\alpha_{21} = 1$)
        první druh druhý zcela vytlačí.

        Model ilustruje princip konkurenčního vyloučení: druhy s velmi podobnými nároky na zdroje nemohou
        dlouhodobě sdílet stejné prostředí. Koexistence konkurentů v přírodě je proto obvykle spojena
        s rozdělením zdrojů, například s využíváním odlišné potravy nebo jiné části stanoviště.
        """,
    zaver_rozpor=r"""
        Numerickým řešením jsme ukázali, že oba druhy koexistují při všech zkoumaných hodnotách $\alpha_{21}$.
        Vyšší hodnota $\alpha_{21}$ zvyšuje početnost druhého druhu, protože druhý druh z konkurence
        s prvním druhem profituje.
        """,
)


# =====================================================================================
# 5. Slabý Alleeho efekt
# =====================================================================================

V5 = Vzor(
    soubor="05_slaby_alleeho_efekt.ipynb",
    nazev="Slabý Alleeho efekt v růstu populace",
    souvislost=r"""
        U mnoha druhů přináší malá hustota populace nevýhody: jedinci obtížně hledají partnera k páření, hůře
        se brání predátorům nebo méně úspěšně loví ve skupině a rostliny jsou méně často opylovány. Snížení
        zdatnosti jedinců při malé hustotě populace se podle amerického zoologa Wardera Clydea Alleeho nazývá
        Alleeho efekt. Při slabém Alleeho efektu je růst malé populace zpomalený, populace však nevymírá.
        Slabý Alleeho efekt popisuje modifikace logistické rovnice
        """,
    rovnice=r"\frac{\mathrm{d}x}{\mathrm{d}t} = r\,x^{1+a}\left(1 - \frac{x}{K}\right), \qquad x(0) = x_0,",
    rovnice_text="dx/dt = r*x^(1+a)*(1 - x/K),   x(0) = x0,",
    vysvetleni=[
        ("t", "$t$ je čas měřený v letech"),
        ("x", "$x$ je velikost populace vyjádřená jako podíl nosné kapacity prostředí"),
        ("r", "$r$ je rychlost růstu per capita bez započtení nosné kapacity prostředí"),
        ("K", "$K$ je nosná kapacita prostředí, která je při tomto vyjádření velikosti populace rovna jedné"),
        ("a", "$a$ je intenzita Alleeho efektu"),
        ("x0", "$x_0$ je počáteční velikost populace"),
    ],
    doplneni=r"""
        Pro $a = 0$ dostaneme logistickou rovnici. Pro $a > 0$ je přírůstek malé populace menší než
        v logistickém modelu, protože činitel $x^{a}$ je pro malé hodnoty $x$ blízký nule.
        """,
    cil=r"""
        Alleeho efekt je důležitý při ochraně ohrožených druhů a při reintrodukcích, kdy se do přírody vypouští
        malý počet jedinců. Cílem práce je zjistit, jak intenzita Alleeho efektu ovlivňuje růst malé populace.
        """,
    reseni_text=r"""
        Rovnici řešíme numericky funkcí `solve_ivp` z knihovny SciPy s rychlostí růstu $r = 1$, nosnou
        kapacitou $K = 1$ a počáteční velikostí populace $x_0 = 0{,}05$, tedy 5 % nosné kapacity, na časovém
        intervalu od 0 do 30 let. Intenzitu Alleeho efektu volíme $a = 0$; $0{,}25$; $0{,}5$; $0{,}75$ a $1$.
        """,
    kod_model='''
        def model_allee(t, x, r, K, a):
            """Pravá strana modelu se slabým Alleeho efektem dx/dt = r x^(1+a) (1 - x/K)."""
            return r * x ** (1 + a) * (1 - x / K)
        ''',
    kod_model_jiny='''
        def model_allee(t, x, r, K, a):
            """Pravá strana modelu se slabým Alleeho efektem dx/dt = r x^(1+a) (1 - x/K)."""
            return r * x ** a * (1 - x / K)
        ''',
    kod_model_jiny_popis="v kódu je exponent $a$ místo $1 + a$",
    kod_vypocet="""
        r = 1.0                              # rychlost růstu
        K = 1.0                              # nosná kapacita
        x0 = 0.05                            # počáteční velikost populace
        hodnoty_a = [0, 0.25, 0.5, 0.75, 1]  # intenzity Alleeho efektu
        t = np.linspace(0, 30, 601)          # časy, ve kterých počítáme řešení (roky)

        reseni = {}
        for a in hodnoty_a:
            vysledek = solve_ivp(model_allee, (t[0], t[-1]), [x0], args=(r, K, a), t_eval=t,
                                 rtol=1e-8, atol=1e-10)
            reseni[a] = vysledek.y[0]
        """,
    kod_graf="""
        barvy = plt.cm.viridis(np.linspace(0, 0.85, len(hodnoty_a)))

        fig, ax = plt.subplots()
        for a, barva in zip(hodnoty_a, barvy):
            popisek = f"$a$ = {cz(a)}" + (" (logistický model)" if a == 0 else "")
            ax.plot(t, reseni[a], color=barva, label=popisek)
        ax.axhline(K, color="gray", linestyle="--", label="nosná kapacita $K$")
        ax.set(xlabel="čas $t$ (roky)", ylabel="velikost populace $x$ (podíl nosné kapacity)", ylim=(0, 1.1),
               title="Růst populace pro různé intenzity Alleeho efektu")
        ceske_osy(ax)
        ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1))
        plt.show()
        """,
    graf_anglicky=[
        ("Růst populace pro různé intenzity Alleeho efektu", "Population growth for different Allee effect strengths"),
        ("(logistický model)", "(logistic model)"),
        ("velikost populace $x$ (podíl nosné kapacity)", "population size $x$ (fraction of capacity)"),
    ],
    komentar=r"""
        Graf zobrazuje vývoj populace s počáteční velikostí 5 % nosné kapacity. Všechny křivky mají esovitý tvar
        a směřují k nosné kapacitě, populace tedy při žádné intenzitě Alleeho efektu nevymírá. S rostoucím
        parametrem $a$ se však výrazně prodlužuje počáteční fáze, ve které populace roste jen velmi pomalu.
        Polovinu nosné kapacity dosáhne populace bez Alleeho efektu přibližně za 3 roky, pro $a = 1$ až přibližně
        za 21 let. Po překonání počáteční fáze roste populace přibližně stejně strmě jako v logistickém modelu.
        """,
    zaver=r"""
        Numerickým řešením modelu se slabým Alleeho efektem jsme ukázali, že populace při žádné ze zkoumaných
        intenzit Alleeho efektu nevymírá a vždy dosáhne nosné kapacity. Alleeho efekt však výrazně zpomaluje
        růst malé populace; zpomalení se projevuje především na začátku, dokud je populace malá.

        Pro ochranu přírody z toho plyne, že malá populace ohroženého druhu se může obnovovat velmi dlouho,
        i když jí prostředí poskytuje dostatek zdrojů. Při reintrodukci je proto vhodné vypouštět dostatečně
        velký počet jedinců najednou.
        """,
    zaver_rozpor=r"""
        Numerickým řešením jsme ukázali, že Alleeho efekt růst malé populace urychluje: čím vyšší je intenzita
        $a$, tím dříve populace dosáhne nosné kapacity. Pro $a = 1$ se populace ustálila již po pěti letech.
        Alleeho efekt je proto pro malé populace výhodný.
        """,
)

VZORY = [V1, V2, V3, V4, V5]


# --- Chybné varianty ------------------------------------------------------------------

CHYBY = {
    "metadata": "Chybí metadata notebooku (název práce a autor); jméno autora je uvedeno jen v textové buňce.",
    "vysvetleni": "Nejsou vysvětleny některé veličiny nebo parametry modelu.",
    "zaver": "Závěr není v souladu s výsledky (s grafem).",
    "kod": "Kód řeší jinou rovnici, než je uvedena v textu.",
    "preklepy": "Text obsahuje množství překlepů a pravopisných chyb.",
    "latex": "Rovnice modelu není zapsána v LaTeXu.",
    "bez_komentare": "Graf není v textu okomentován.",
    "bez_zaveru": "Chybí závěr.",
    "souvislost": "Chybí ekologická souvislost modelu.",
    "anglictina": "Popisky grafu jsou v angličtině.",
}

# (správně, s chybou) – v textu se nahradí první výskyt každého slova
PREKLEPY = [
    ("populace", "populance"),
    ("prostředí", "prostředi"),
    ("kapacity", "kapacyty"),
    ("rychlost", "rychlots"),
    ("výrazně", "výrazne"),
    ("například", "napřiklad"),
    ("zpomaluje", "zpomaluje se"),
    ("ustálí", "ustáli"),
    ("křivky", "křyvky"),
    ("počáteční", "počateční"),
    ("numericky", "numerycky"),
    ("hodnoty", "hodnotí"),
    ("velikost", "velikos"),
    ("jedinců", "jedincú"),
    ("vždy", "vždi"),
    ("druhy", "druhi"),
    ("které", "kterě"),
    ("zjistit", "zjistid"),
    ("než", "nez"),
    ("dosáhne", "dosahne"),
]


def vloz_preklepy(text: str, zapsane: list[str]) -> str:
    """Nahradí první výskyt každého slova ze seznamu PREKLEPY překlepem (mimo vzorce a kód)."""

    def nahrad(cast: str) -> str:
        for spravne, chybne in PREKLEPY:
            if spravne in zapsane:
                continue
            m = re.search(rf"(?<!\w){re.escape(spravne)}(?!\w)", cast)
            if m:
                cast = cast[: m.start()] + chybne + cast[m.end() :]
                zapsane.append(spravne)
        return cast

    return _outside_math(text, nahrad)


@dataclass
class Varianta:
    soubor: str
    vzor: Vzor
    chyby: list[str]
    bez_vysvetleni: tuple[str, ...] = ()


def sestav(vzor: Vzor, chyby: frozenset[str] = frozenset(), bez_vysvetleni: tuple[str, ...] = ()):
    """Sestaví notebook ze vzoru; `chyby` určuje, které chyby se do něj vloží."""
    zapsane_preklepy: list[str] = []

    def text(t: str) -> str:
        t = dedent(t)
        return vloz_preklepy(t, zapsane_preklepy) if "preklepy" in chyby else t

    souvislost = "Model je dán rovnicí" if "souvislost" in chyby else vzor.souvislost
    rovnice = dedent(vzor.rovnice_text) if "latex" in chyby else "$$\n" + dedent(vzor.rovnice) + "\n$$"
    vysvetleni = [(k, v) for k, v in vzor.vysvetleni if k not in bez_vysvetleni]
    odstavce = [
        "## Model",
        text(souvislost),
        rovnice,
        text(_vysvetleni_text(vysvetleni) + " " + dedent(vzor.doplneni)),
        text(vzor.cil_strucne if "vysvetleni" in chyby and vzor.cil_strucne else vzor.cil),
    ]

    kod_graf = dedent(vzor.kod_graf)
    if "anglictina" in chyby:
        for cesky, anglicky in [
            ("čas $t$ (roky)", "time $t$ (years)"),
            ("velikost populace $x$ (počet jedinců)", "population size $x$"),
            ("velikost populace (počet jedinců)", "population size"),
            ("biomasa populace $x$ (tuny)", "biomass $x$ (t)"),
            ("nosná kapacita $K$", "carrying capacity $K$"),
            *vzor.graf_anglicky,
        ]:
            kod_graf = kod_graf.replace(cesky, anglicky)

    kod_model = vzor.kod_model_jiny if "kod" in chyby else vzor.kod_model
    titulek = f"# {vzor.nazev}" + (f"\n\n{AUTHOR}" if "metadata" in chyby else "")
    cells = [
        md(titulek),
        md("\n\n".join(p.strip() for p in odstavce)),
        md(
            "## Numerické řešení\n\n"
            + text(vzor.reseni_text_strucne if "vysvetleni" in chyby and vzor.reseni_text_strucne else vzor.reseni_text)
        ),
        code(SETUP),
        code(dedent(kod_model) + "\n\n\n" + dedent(vzor.kod_vypocet)),
        md("## Vizualizace"),
        code(kod_graf),
    ]
    if "bez_komentare" not in chyby:
        cells.append(md(text(vzor.komentar)))
    if "bez_zaveru" not in chyby:
        cells.append(md("## Závěr\n\n" + text(vzor.zaver_rozpor if "zaver" in chyby else vzor.zaver)))

    nb = new_notebook(cells=cells)
    if "metadata" not in chyby:
        nb.metadata["title"] = vzor.nazev
        nb.metadata["authors"] = [{"name": AUTHOR}]
    nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3 (ipykernel)", "language": "python"}
    return nb, zapsane_preklepy


VARIANTY = [
    Varianta("chybne_01_logisticka_rovnice_vliv_r.ipynb", V1, ["metadata", "preklepy", "zaver"]),
    Varianta("chybne_02_logisticka_rovnice_vliv_K.ipynb", V2, ["vysvetleni", "latex", "anglictina"], ("r", "x0")),
    Varianta("chybne_03_logisticka_rovnice_s_lovem.ipynb", V3, ["souvislost", "bez_komentare", "bez_zaveru"]),
    Varianta("chybne_04_konkurence_dvou_populaci.ipynb", V4, ["kod", "vysvetleni", "preklepy"], ("K2", "a21")),
    Varianta("chybne_05_slaby_alleeho_efekt.ipynb", V5, ["metadata", "latex", "zaver"]),
    Varianta(
        "chybne_06_vsechny_chyby.ipynb",
        V1,
        ["metadata", "vysvetleni", "zaver", "kod", "preklepy", "latex"],
        ("K", "x0"),
    ),
]


# --- Spuštění ---------------------------------------------------------------------------


def spust(nb, cil: Path) -> None:
    print(f"Spouštím {cil.relative_to(ROOT)} …", flush=True)
    NotebookClient(nb, timeout=300, kernel_name="python3", resources={"metadata": {"path": str(cil.parent)}}).execute()
    nbformat.write(nb, cil)


def symboly(vzor: Vzor, klice: tuple[str, ...]) -> str:
    """Symboly veličin, jejichž vysvětlení bylo vynecháno (např. „$r$, $x_0$“)."""
    return ", ".join(re.match(r"(\$[^$]+\$)", veta).group(1) for k, veta in vzor.vysvetleni if k in klice)


def main() -> int:
    OUT_OK.mkdir(exist_ok=True)
    OUT_BAD.mkdir(exist_ok=True)
    for vzor in VZORY:
        nb, _ = sestav(vzor)
        spust(nb, OUT_OK / vzor.soubor)

    klic = [
        "# Klíč chyb ve vzorových noteboocích",
        "",
        "Notebooky v tomto adresáři vznikly ze správných vzorů v adresáři `vzory/` záměrným vložením chyb.",
        "Slouží ke kontrole, zda aplikace chyby najde; studentům tento soubor neposkytujte.",
        "",
    ]
    for var in VARIANTY:
        nb, preklepy = sestav(var.vzor, frozenset(var.chyby), var.bez_vysvetleni)
        spust(nb, OUT_BAD / var.soubor)
        klic += [f"## {var.soubor}", "", f"Vychází ze vzoru `{var.vzor.soubor}`.", ""]
        for ch in var.chyby:
            radek = f"- {CHYBY[ch]}"
            if ch == "vysvetleni":
                radek += (
                    f" V části Model chybí vysvětlení: {symboly(var.vzor, var.bez_vysvetleni)}"
                    " (komentář ke grafu je může zmiňovat nanejvýš nepřímo)."
                )
            elif ch == "kod":
                radek += (
                    f" Konkrétně {var.vzor.kod_model_jiny_popis}. Komentář grafu proto neodpovídá zobrazeným výsledkům."
                )
            elif ch == "preklepy":
                radek += f" Celkem {len(preklepy)} překlepů, ve slovech: {', '.join(preklepy)}."
            klic.append(radek)
        klic.append("")
    (OUT_BAD / "_KLIC_CHYB.md").write_text("\n".join(klic), encoding="utf-8")
    print(f"Hotovo: {OUT_OK.relative_to(ROOT)}/ a {OUT_BAD.relative_to(ROOT)}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
