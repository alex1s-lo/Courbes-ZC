# Courbes-ZC — construction de courbes zéro-coupon souveraines

Outil Python qui construit la **courbe zéro-coupon de l'État français** à partir des prix des OAT
(fichiers `EGB_Constits_*.csv`, du 04 au 10/12/2026), et celles des **9 autres grands émetteurs de la zone euro**
(DE, IT, ES, PT, AT, BE, FI, IE, NL), et les compare aux courbes de référence Reuters `0#XXBMK=`
(`Curve_1.xlsx`, 10 pays, 04/12/2026).

> 📘 **Documentation complète** (notions, données, formules de chaque méthode, évaluation, résultats,
> utilisation, architecture) : **[docs/DOCUMENTATION.md](docs/DOCUMENTATION.md)**

**Deux versions indépendantes**, même protocole, résultats comparables :

| | Version maison `zcurve/` | Version QuantLib `zcurve_quantlib/` |
|---|---|---|
| Moteur | numpy / scipy, tout codé à la main et lisible | QuantLib 1.44 (conventions, bootstraps, ajustements) |
| Méthodes | 9 (4 bootstraps, NS, Svensson, McCulloch, spline de lissage VRP, Smith-Wilson) | 10 (5 bootstraps dont globaux, NS, Svensson, B-splines, splines exponentielles, Svensson×B-spline) |
| Documentation | [docs/METHODES.md](docs/METHODES.md) | [docs/METHODES_QUANTLIB.md](docs/METHODES_QUANTLIB.md) |
| Rapport France | [results/RESULTATS.md](results/RESULTATS.md) | [results_quantlib/RESULTATS.md](results_quantlib/RESULTATS.md) |
| Rapport 10 pays | [results/europe/RESULTATS_EUROPE.md](results/europe/RESULTATS_EUROPE.md) | [results_quantlib/europe/RESULTATS_EUROPE.md](results_quantlib/europe/RESULTATS_EUROPE.md) |
| Méthode recommandée France | `smoothing_spline` (univers filtré) | `ql_cubic_bsplines` (univers filtré) |
| Meilleure sur 10 pays (hors échantillon) | `smoothing_spline` | `ql_svensson_spread_bsplines` (`ql_exponential_splines` à 0,14 bp) |

Comparaison croisée des méthodes équivalentes : [docs/COMPARAISON_VERSIONS.md](docs/COMPARAISON_VERSIONS.md)
— bootstraps et McCulloch ↔ `CubicBSplinesFitting` **identiques à < 0,01 bp** entre les deux versions, dans les
10 pays (rendements de marché identiques à 0,01 bp près).

## Installation (uv)

```bash
uv sync                     # crée .venv avec les dépendances (pyproject.toml + uv.lock)
uv run pytest -q            # 71 tests (les deux versions)
```

## Utilisation

```bash
# --- version maison
uv run zcurve methodes
uv run zcurve courbe --fichier data/raw/EGB_Constits_261210.csv --methode smoothing_spline \
                     --univers filtre --sortie courbe.csv --residus residus.csv
uv run zcurve comparer --detail           # toutes les méthodes vs la référence, ténor par ténor
uv run zcurve comparer --pays IT --methode smoothing_spline --detail   # un autre pays
uv run zcurve rapport                     # régénère results/            (~1 min)
uv run zcurve europe                      # 10 pays -> results/europe/   (~40 min, validation croisée incluse)

# --- version QuantLib
uv run zcurve-ql methodes
uv run zcurve-ql courbe --fichier data/raw/EGB_Constits_261210.csv --methode ql_cubic_bsplines
uv run zcurve-ql comparer --detail
uv run zcurve-ql rapport                  # régénère results_quantlib/   (~5 min, validation croisée incluse)
uv run zcurve-ql europe                   # 10 pays -> results_quantlib/europe/

# --- comparaison des deux versions
uv run python scripts/comparer_versions.py   # -> docs/COMPARAISON_VERSIONS.md
```

En Python :

```python
# maison
from zcurve.market import load_egb_csv
from zcurve.selection import select
from zcurve import methods
m, _ = select(load_egb_csv("data/raw/EGB_Constits_261204.csv"), "filtre")
res = methods.fit("smoothing_spline", m)
res.curve.zero(10); res.curve.df([1, 5, 30]); res.curve.table(); res.bond_table()
it, _ = select(load_egb_csv("data/raw/EGB_Constits_261204.csv", "IT"), "filtre")   # BTP semestriels
methods.fit("smoothing_spline", it).curve.par(10, freq=2)

# QuantLib
from zcurve_quantlib.marche import QLMarket
from zcurve_quantlib import methodes, evaluation
m = QLMarket("data/raw/EGB_Constits_261204.csv")
idx, _ = evaluation.univers(m, "filtre")
res = methodes.fit("ql_cubic_bsplines", m, idx)
res.courbe.ts                      # le ql.YieldTermStructure, utilisable partout dans QuantLib
m.set_date("data/raw/EGB_Constits_261210.csv")   # nouvelle date : la courbe se recalcule seule
```

## Organisation du dépôt

```
data/raw/                 données d'entrée (5 fichiers EGB, 14 pays + courbes de référence de 10 pays)
zcurve/                   VERSION MAISON
  market.py               lecture, échéanciers (annuels/semestriels, coupons irréguliers, jours ouvrés),
                          prix dirty, YTM ICMA, matrice des flux, titres jumeaux
  curve.py                objet courbe commun : DF -> ZC, forwards, taux pair
  fitting.py              critère d'erreur commun (en rendement) + objet résultat
  selection.py            univers complet / filtré (outliers statistiques)
  methods/                bootstrap.py, parametric.py, splines.py, smith_wilson.py
  evaluation.py           référence, leave-one-out, rugosité, stabilité
  report.py, __main__.py  rapport France et ligne de commande
  europe.py               analyse des 10 pays (classement, décomposition benchmark, spreads, prime verte)
zcurve_quantlib/          VERSION QUANTLIB (même découpage)
  marche.py               OAT en objets QuantLib (Schedule, FixedRateBond, BondHelper, SimpleQuote)
  courbes.py              enveloppe d'un ql.YieldTermStructure
  methodes.py             Piecewise*/GlobalPiecewise*, FittedBondDiscountCurve + optimisations
  evaluation.py           filtre, référence (bootstrap QuantLib), LOO, observateur, optimisations
  rapport.py, europe.py, __main__.py
results/                  sorties de la version maison (RESULTATS.md, figures/, tables/, courbes/)
results_quantlib/         sorties de la version QuantLib (même structure)
scripts/comparer_versions.py
docs/                     DOCUMENTATION.md (doc complète), METHODES.md, METHODES_QUANTLIB.md, COMPARAISON_VERSIONS.md
tests/                    test_zcurve.py, test_quantlib.py
```

## Point important : ce qu'est la courbe de référence

`0#FRBMK=` (et ses équivalents des 9 autres pays) est la chaîne Reuters des **rendements actuariels des titres
benchmark**, pas une courbe zéro-coupon. À chaque ténor, un titre du fichier a un rendement à quelques dixièmes de
bp de la référence (médiane 0,3 à 2 bp selon le pays ; la référence est un peu au-dessus car cotée *bid*). Comparer un
ZC à un rendement de titre couponné crée un écart purement conventionnel (**effet coupon** : +20 à +30 bp à
20-30 ans quand la courbe monte). La comparaison homogène est donc **taux pair du modèle vs référence**.

Le benchmark d'un ténor n'a pas toujours la maturité du ténor (le « 2Y » belge a 2,9 ans, le « 15Y » français
15,5 ans). Sur une courbe pentue, ce décalage crée à lui seul jusqu'à 12 bp d'écart, quelle que soit la méthode. On
le mesure à part, sans s'en servir pour calibrer (décomposition benchmark).

![nature](results/figures/01_nature_reference.png)

Zones d'extrapolation (aucune donnée, écarts rapportés à part et non « forcés ») :
* **< 1 an** : aucun titre de moins de 1 an dans les données ; la référence y reflète des bons du Trésor (BTF…).
  Écarts de 13 à 37 bp selon le pays, irréductibles sans titres courts.
* **au-delà du dernier titre** (50 ans en France, la plus longue OAT ayant 45,5 ans).

## Univers

* **complet** : tous les titres du pays (52 OAT ; Bunds verts jumeaux retirés en Allemagne).
* **filtré** : exclusion statistique itérative (z-score robuste > 3 **et** écart > 4 bp aux résidus d'une spline de
  lissage, extrémités protégées), **sans regarder la référence**. En France, 4 OAT exclues, toutes à coupon bas
  (0,5 % et 0,75 %) qui cotent 5 à 11 bp « cher » (effet coupon / convexité) ; 0 à 3 titres dans les autres pays.

## Résultats France au 04/12/2026 — univers filtré

`LOO` = erreur hors échantillon (validation croisée leave-one-out) ; écarts = taux pair − référence (bp).

| Version | Méthode | Ajust. RMSE | LOO RMSE | max \|écart\| 1-30A | RMSE écart 1-30A | 50A |
|---|---|---|---|---|---|---|
| maison | bootstrap_linear | 0,0 | 3,7 | 7,0 | 3,3 | 33,6 |
| maison | bootstrap_pchip | 0,0 | 3,5 | 7,3 | 3,4 | 34,0 |
| maison | nelson_siegel | 7,8 | 5,5 | 15,0 | 5,6 | 45,0 |
| maison | svensson | 6,4 | 5,9 | 13,0 | 4,6 | 35,5 |
| maison | mcculloch | 2,4 | 3,0 | 9,9 | 4,2 | 33,7 |
| maison | **smoothing_spline** | **1,8** | **2,6** | **9,0** | 4,0 | **4,7** |
| maison | smith_wilson | 0,0 | 10,5 | 12,6 | 4,4 | 19,9 |
| QuantLib | ql_bootstrap_kruger | 0,0 | 3,0 | 6,3 | 2,9 | 6,2 |
| QuantLib | ql_svensson | 5,2 | 4,8 | 9,8 | 4,2 | 24,8 |
| QuantLib | **ql_cubic_bsplines** | **1,8** | **2,2** | **9,3** | 3,8 | 34,0 |
| QuantLib | ql_exponential_splines | 1,7 | 2,6 | 8,8 | 3,8 | 1,1 |
| QuantLib | ql_svensson_spread_bsplines | 2,3 | 3,0 | 10,9 | 4,1 | 34,4 |

(48 OAT côté maison, 46 côté QuantLib, dont le filtre exclut 2 OAT de plus ; tableaux complets dans les deux `RESULTATS.md`)

Lecture :
* **Recommandation** : une spline lissée sur l'univers filtré — `smoothing_spline` (maison) ou
  `ql_cubic_bsplines` (QuantLib). Choix fondé sur l'erreur **hors échantillon** et la régularité des forwards,
  pas sur la référence. Résultat : **écart à la référence < 10 bp sur toute la zone 1-30 ans** (max 9,0 / 9,3 bp,
  au 15 ans, dont le benchmark a en réalité 15,5 ans ; 5,1 bp au plus mesuré sur les titres benchmark eux-mêmes).
* Les **bootstraps** collent aussi à la référence (6-7 bp) — logique, elle est faite de rendements de titres —
  mais leurs forwards sont inexploitables (dents de scie, rugosité 10⁴ fois supérieure).
* **Nelson-Siegel / Svensson** sont trop rigides pour cette courbe (bosse à 30 ans puis chute après 40 ans).
* **Smith-Wilson** (UFR 3,3 %) est inadapté ici : oscillations entre les OAT et partie courte aberrante.

![écarts maison](results/figures/05_ecarts_reference.png)
![courbes maison](results/figures/02_courbes_zc.png)

## Résultats sur les 10 pays (détail : [results/europe/RESULTATS_EUROPE.md](results/europe/RESULTATS_EUROPE.md))

Même protocole partout, rien n'est réglé pays par pays. Spline de lissage, univers filtré, écarts en bp :

| | FR | DE | IT | ES | PT | AT | BE | FI | IE | NL |
|---|---|---|---|---|---|---|---|---|---|---|
| Titres | 48 | 58 | 94 | 50 | 19 | 32 | 35 | 26 | 17 | 24 |
| LOO | 2,6 | 1,5 | 3,7 | 1,7 | 3,2 | 8,7 | 4,0 | 2,0 | 2,2 | 1,9 |
| max \|pair − réf\| (1 an → dernier titre) | 9,0 | 5,8 | 9,8 | 7,7 | 6,6 | 6,0 | 14,3 | 3,7 | 5,7 | 3,9 |
| max sur le titre benchmark | 5,1 | 3,7 | 6,4 | 2,1 | 2,3 | 2,7 | 7,1 | 3,0 | 2,2 | 2,3 |
| Spread ZC 10 ans vs Bund | 133 | — | 101 | 54 | 44 | 29 | 104 | 39 | 13 | 9 |

* La **spline de lissage reste la meilleure méthode** hors échantillon sur les 10 marchés : la conclusion française
  tient.
* **< 10 bp dans 9 pays sur 10** ; la Belgique dépasse au 2 ans (14,3 bp), dont le benchmark est un titre de 2,9 ans.
  Mesurée sur les titres benchmark eux-mêmes, l'erreur ne dépasse **7 bp dans aucun pays**.
* Le LOO autrichien (8,7 bp) vient des obligations à 60 et 91 ans, isolées ; sans elles il est de 3,5 bp.
* Les nouvelles données ont fait corriger plusieurs points, valables aussi pour la France : premiers coupons
  irréguliers, BTP semestriels, paiements au jour ouvré suivant, Bunds verts jumeaux (prime verte −0,8 bp en
  moyenne), un filtre plus robuste, une validation croisée stable. Une erreur de la spline McCulloch maison
  n'est apparue qu'en comparant les deux versions sur l'Espagne.

![écarts 10 pays](results/europe/figures/02_ecarts_pays.png)
![décomposition](results/europe/figures/04_decomposition_benchmark.png)
![spreads](results/europe/figures/05_spreads_bund.png)

## Apports de QuantLib (détail : [docs/METHODES_QUANTLIB.md](docs/METHODES_QUANTLIB.md))

* Conventions gérées par la bibliothèque (échéanciers annuels/semestriels, premiers coupons irréguliers via
  `firstDate`, paiements `Following`, ACT/ACT ISMA, J+2 TARGET) — couru et rendements du fichier reproduits
  exactement dans les 10 pays.
* Calibration optimisée vs QuantLib « nu » : Levenberg-Marquardt + multi-départs + bornes (25 à 60× moins
  d'itérations, et surtout des paramètres admissibles : sans bornes Nelson-Siegel/Svensson convergent vers
  des courbes explosives) ; solution exacte des moindres carrés comme point de départ des splines
  (temps ÷ 1,7 à 3,5, splines exponentielles 5,4 → 1,7 bp) ; bootstrap global là où l'itératif échoue.
* Patron observateur : changer de date = mettre à jour les quotes ; les courbes suivent automatiquement.

![optimisations](results_quantlib/figures/05_optimisations.png)
