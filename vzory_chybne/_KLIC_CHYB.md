# Klíč chyb ve vzorových noteboocích

Notebooky v tomto adresáři vznikly ze správných vzorů v adresáři `vzory/` záměrným vložením chyb.
Slouží ke kontrole, zda aplikace chyby najde; studentům tento soubor neposkytujte.

## chybne_01_logisticka_rovnice_vliv_r.ipynb

Vychází ze vzoru `01_logisticka_rovnice_vliv_r.ipynb`.

- Chybí metadata notebooku (název práce a autor); jméno autora je uvedeno jen v textové buňce.
- Text obsahuje množství překlepů a pravopisných chyb. Celkem 18 překlepů, ve slovech: populace, prostředí, zpomaluje, ustálí, jedinců, velikost, kapacity, rychlost, počáteční, výrazně, například, hodnoty, druhy, zjistit, numericky, křivky, které, než.
- Závěr není v souladu s výsledky (s grafem).

## chybne_02_logisticka_rovnice_vliv_K.ipynb

Vychází ze vzoru `02_logisticka_rovnice_vliv_K.ipynb`.

- Nejsou vysvětleny některé veličiny nebo parametry modelu. V části Model chybí vysvětlení: $r$, $x_0$ (komentář ke grafu je může zmiňovat nanejvýš nepřímo).
- Rovnice modelu není zapsána v LaTeXu.
- Popisky grafu jsou v angličtině.

## chybne_03_logisticka_rovnice_s_lovem.ipynb

Vychází ze vzoru `03_logisticka_rovnice_s_lovem.ipynb`.

- Chybí ekologická souvislost modelu.
- Graf není v textu okomentován.
- Chybí závěr.

## chybne_04_konkurence_dvou_populaci.ipynb

Vychází ze vzoru `04_konkurence_dvou_populaci.ipynb`.

- Kód řeší jinou rovnici, než je uvedena v textu. Konkrétně v kódu jsou zaměněny koeficienty konkurence $\alpha_{12}$ a $\alpha_{21}$. Komentář grafu proto neodpovídá zobrazeným výsledkům.
- Nejsou vysvětleny některé veličiny nebo parametry modelu. V části Model chybí vysvětlení: $K_2$, $\alpha_{21}$ (komentář ke grafu je může zmiňovat nanejvýš nepřímo).
- Text obsahuje množství překlepů a pravopisných chyb. Celkem 13 překlepů, ve slovech: prostředí, například, zpomaluje, druhy, jedinců, kapacity, počáteční, zjistit, numericky, hodnoty, ustálí, populace, dosáhne.

## chybne_05_slaby_alleeho_efekt.ipynb

Vychází ze vzoru `05_slaby_alleeho_efekt.ipynb`.

- Chybí metadata notebooku (název práce a autor); jméno autora je uvedeno jen v textové buňce.
- Rovnice modelu není zapsána v LaTeXu.
- Závěr není v souladu s výsledky (s grafem).

## chybne_06_vsechny_chyby.ipynb

Vychází ze vzoru `01_logisticka_rovnice_vliv_r.ipynb`.

- Chybí metadata notebooku (název práce a autor); jméno autora je uvedeno jen v textové buňce.
- Nejsou vysvětleny některé veličiny nebo parametry modelu. V části Model chybí vysvětlení: $K$, $x_0$ (komentář ke grafu je může zmiňovat nanejvýš nepřímo).
- Závěr není v souladu s výsledky (s grafem).
- Kód řeší jinou rovnici, než je uvedena v textu. Konkrétně kód řeší Gompertzovu rovnici $\dot x = r x \ln(K/x)$ místo logistické rovnice. Komentář grafu proto neodpovídá zobrazeným výsledkům.
- Text obsahuje množství překlepů a pravopisných chyb. Celkem 17 překlepů, ve slovech: populace, prostředí, zpomaluje, ustálí, jedinců, velikost, kapacity, rychlost, výrazně, například, hodnoty, druhy, zjistit, numericky, křivky, které, než.
- Rovnice modelu není zapsána v LaTeXu.
