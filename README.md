# Courbes-ZC — construction de courbes zéro-coupon OAT

Outil Python qui construit la **courbe zéro-coupon de l'État français** à partir des prix des OAT
(fichiers `EGB_Constits_*.csv`), avec **9 méthodes** regroupées en 4 familles, et qui les compare
à une courbe de référence (`Curve_1.xlsx`, Reuters `0#FRBMK=` du 04/12/2026).

```
Courbes-ZC/
├── data/raw/                 données d'entrée (5 fichiers EGB du 04 au 10/12/2026 + courbe de référence)
├── zcurve/                   VERSION « MAISON » (numpy/scipy, tout est codé et lisible)
│   ├── market.py             lecture des fichiers, échéanciers, prix dirty, YTM ICMA, matrice des flux
│   ├── curve.py              objet courbe commun : DF -> ZC, forwards, taux pair
│   ├── fitting.py            critère d'erreur commun (rendement) + objet résultat
│   ├── selection.py          univers d'OAT : complet / filtré (outliers statistiques)
│   ├── methods/              une famille de méthodes par fichier
│   │   ├── bootstrap.py      4 bootstraps exacts (linéaire, flat-forward, cubique, PCHIP)
│   │   ├── parametric.py     Nelson-Siegel, Svensson
│   │   ├── splines.py        McCulloch, spline de lissage VRP (λ par validation croisée)
│   │   └── smith_wilson.py   Smith-Wilson (EIOPA)
│   ├── evaluation.py         comparaison à la référence, leave-one-out, rugosité, stabilité
│   ├── report.py             génération de results/ (figures, CSV, RESULTATS.md)
│   └── __main__.py           ligne de commande
├── results/                  résultats générés de la version maison (RESULTATS.md = rapport complet)
├── docs/METHODES.md          description détaillée de chaque méthode
└── tests/                    tests unitaires (pytest)
```

## Installation et utilisation

```bash
pip install -r requirements.txt

python -m zcurve methodes                                   # liste des méthodes
python -m zcurve courbe --fichier data/raw/EGB_Constits_261210.csv \
       --methode smoothing_spline --univers filtre --sortie courbe.csv --residus residus.csv
python -m zcurve comparer --detail                          # toutes les méthodes vs la référence
python -m zcurve rapport                                    # régénère results/ (~30 s)
python -m pytest -q                                         # tests
```

Utilisation en Python :

```python
from zcurve.market import load_egb_csv
from zcurve.selection import select
from zcurve import methods

m = load_egb_csv("data/raw/EGB_Constits_261204.csv")      # 52 OAT
m_filtre, exclues = select(m, "filtre")
res = methods.fit("smoothing_spline", m_filtre)
res.curve.zero(10)        # taux ZC actuariel 10 ans
res.curve.df([1, 5, 30])  # facteurs d'actualisation
res.curve.table()         # ZC, forwards, taux pair sur une grille
res.bond_table()          # écarts obligation par obligation
```

## Les méthodes (détail : [docs/METHODES.md](docs/METHODES.md))

| Famille | Identifiant | Principe |
|---|---|---|
| Bootstrap | `bootstrap_linear`, `bootstrap_flat_forward`, `bootstrap_cubic`, `bootstrap_pchip` | ajustement exact de chaque OAT, interpolation entre échéances |
| Paramétrique | `nelson_siegel`, `svensson` | forme fonctionnelle à 4 / 6 paramètres |
| Spline | `mcculloch`, `smoothing_spline` | spline sur la fonction d'actualisation / spline pénalisée sur le forward |
| Smith-Wilson | `smith_wilson` | méthode EIOPA, convergence vers un UFR |

Chaque méthode est testée sur deux univers : **complet** (52 OAT) et **filtré** (exclusion statistique
des titres aberrants, ici 6 OAT à coupon bas qui cotent « cher » — le filtre n'utilise jamais la référence).

## Point important : ce qu'est la courbe de référence

`0#FRBMK=` est la chaîne Reuters des **rendements actuariels des OAT benchmark**, pas une courbe
zéro-coupon. Preuve : à chaque ténor, une OAT du fichier a un rendement à 0,5-2 bp de la référence
(ex. 10Y = OAT 3,70 % nov. 2036 : 4,5247 % vs 4,5309 % ; 30Y = OAT 4,40 % mai 2057 ; 50Y = OAT 0,5 % mai 2072).
Comparer un ZC à un rendement de titre couponné crée un écart purement conventionnel
(**effet coupon** : +20 à +30 bp à 20-30 ans quand la courbe monte). La comparaison homogène est donc
**taux pair du modèle vs référence** ; on donne aussi ZC du modèle vs *ZC implicite* de la référence.

![nature](results/figures/01_nature_reference.png)

Par ailleurs :
* **< 1 an (1M-9M)** : aucune OAT du fichier n'a moins de 1,2 an ; la référence y reflète des BTF
  (taux monétaires). Toute courbe construite sur ces données y est une **extrapolation** — écarts de 25 à 60 bp
  selon la méthode, non réductibles sans ajouter des titres courts (on ne les a pas « forcés »).
* **50 ans** : la plus longue OAT a 45,5 ans ; c'est aussi une extrapolation.

## Résultats au 04/12/2026 (rapport complet : [results/RESULTATS.md](results/RESULTATS.md))

Univers filtré (46 OAT). `LOO` = erreur hors échantillon (validation croisée). Écarts à la référence en bp
(taux pair − référence) sur la zone couverte par les OAT (1-30 ans).

| Méthode | Ajust. RMSE | LOO RMSE | Rugosité fwd | max \|écart\| 1-30A | RMSE écart 1-30A | 50A |
|---|---|---|---|---|---|---|
| bootstrap_linear | 0,0 | 3,3 | 32 979 | 7,0 | 3,0 | 33,8 |
| bootstrap_flat_forward | 0,0 | 3,9 | 32 863 | 6,9 | 2,9 | 33,6 |
| bootstrap_cubic | 0,0 | 6,1 | 7 640 | 15,2 | 4,9 | 33,5 |
| bootstrap_pchip | 0,0 | 3,0 | 29 138 | 6,3 | 2,9 | 34,4 |
| nelson_siegel | 7,8 | 5,3 | 2,3 | 14,3 | 5,4 | 45,5 |
| svensson | 6,1 | 5,5 | 1,9 | 11,8 | 4,2 | 35,5 |
| mcculloch | 1,8 | 2,2 | 2,7 | 9,3 | 3,8 | 34,0 |
| **smoothing_spline** | **1,5** | **2,2** | 18,9 | **8,3** | 3,6 | **4,7** |
| smith_wilson | 0,0 | 9,2 | 5 773 | 34,2 | 10,1 | 21,7 |

Lecture :
* **Méthode recommandée : `smoothing_spline` sur univers filtré.** Meilleure erreur hors échantillon
  (2,2 bp), forwards lisses, et **écart à la référence < 10 bp sur tout 1-30 ans** (max 8,3 bp, au 15 ans dont
  le benchmark a en réalité 15,5 ans) ainsi qu'à 50 ans (4,7 bp). Le choix repose sur la validation croisée
  et la régularité, pas sur la référence. `mcculloch` est une alternative très proche (plus lisse, 9,3 bp max).
* Les **bootstraps** collent aussi à la référence (6-7 bp) — logique, elle est faite de rendements de titres —
  mais leurs forwards sont inexploitables (dents de scie) et ils extrapolent mal.
* **Nelson-Siegel / Svensson** sont trop rigides pour la forme de la courbe (bosse à 30 ans puis chute après 40 ans) :
  10-18 bp d'écart sur le segment long.
* **Smith-Wilson** (UFR 3,3 %) est inadapté ici : oscillations entre les OAT et partie courte aberrante.
* Le **filtre** améliore toutes les méthodes lissantes (LOO de 4-7 bp à 2-5 bp) et ramène les bootstraps sous 10 bp.
* La méthode recommandée tourne sur les 5 dates avec une erreur d'ajustement stable (1,4-1,5 bp).

![écarts](results/figures/05_ecarts_reference.png)
![courbes](results/figures/02_courbes_zc.png)

Les courbes ZC produites sont dans `results/courbes/` (une par date pour la méthode recommandée, toutes
les méthodes au 04/12).
