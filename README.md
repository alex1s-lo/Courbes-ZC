# Courbes-ZC — construction de courbes zéro-coupon OAT

Outil Python qui construit la **courbe zéro-coupon de l'État français** à partir des prix des OAT
(fichiers `EGB_Constits_*.csv`, 52 OAT, du 04 au 10/12/2026) et la compare à une courbe de référence
(`Curve_1.xlsx`, Reuters `0#FRBMK=` du 04/12/2026).

> 📘 **Documentation complète** (notions, données, formules de chaque méthode, évaluation, résultats,
> utilisation, architecture) : **[docs/DOCUMENTATION.md](docs/DOCUMENTATION.md)**

**Deux versions indépendantes**, même protocole, résultats comparables :

| | Version maison `zcurve/` | Version QuantLib `zcurve_quantlib/` |
|---|---|---|
| Moteur | numpy / scipy, tout codé à la main et lisible | QuantLib 1.44 (conventions, bootstraps, ajustements) |
| Méthodes | 9 (4 bootstraps, NS, Svensson, McCulloch, spline de lissage VRP, Smith-Wilson) | 10 (5 bootstraps dont globaux, NS, Svensson, B-splines, splines exponentielles, Svensson×B-spline) |
| Documentation | [docs/METHODES.md](docs/METHODES.md) | [docs/METHODES_QUANTLIB.md](docs/METHODES_QUANTLIB.md) |
| Rapport complet | [results/RESULTATS.md](results/RESULTATS.md) | [results_quantlib/RESULTATS.md](results_quantlib/RESULTATS.md) |
| Méthode recommandée | `smoothing_spline` (univers filtré) | `ql_cubic_bsplines` (univers filtré) |

Comparaison croisée des méthodes équivalentes : [docs/COMPARAISON_VERSIONS.md](docs/COMPARAISON_VERSIONS.md)
— bootstraps et McCulloch ↔ `CubicBSplinesFitting` **identiques à < 0,01 bp** entre les deux versions.

## Installation (uv)

```bash
uv sync                     # crée .venv avec les dépendances (pyproject.toml + uv.lock)
uv run pytest -q            # 47 tests (les deux versions)
```

## Utilisation

```bash
# --- version maison
uv run zcurve methodes
uv run zcurve courbe --fichier data/raw/EGB_Constits_261210.csv --methode smoothing_spline \
                     --univers filtre --sortie courbe.csv --residus residus.csv
uv run zcurve comparer --detail           # toutes les méthodes vs la référence, ténor par ténor
uv run zcurve rapport                     # régénère results/            (~30 s)

# --- version QuantLib
uv run zcurve-ql methodes
uv run zcurve-ql courbe --fichier data/raw/EGB_Constits_261210.csv --methode ql_cubic_bsplines
uv run zcurve-ql comparer --detail
uv run zcurve-ql rapport                  # régénère results_quantlib/   (~4 min, validation croisée incluse)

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
data/raw/                 données d'entrée (5 fichiers EGB + courbe de référence)
zcurve/                   VERSION MAISON
  market.py               lecture, échéanciers, prix dirty, YTM ICMA, matrice des flux
  curve.py                objet courbe commun : DF -> ZC, forwards, taux pair
  fitting.py              critère d'erreur commun (en rendement) + objet résultat
  selection.py            univers complet / filtré (outliers statistiques)
  methods/                bootstrap.py, parametric.py, splines.py, smith_wilson.py
  evaluation.py           référence, leave-one-out, rugosité, stabilité
  report.py, __main__.py  rapport et ligne de commande
zcurve_quantlib/          VERSION QUANTLIB (même découpage)
  marche.py               OAT en objets QuantLib (Schedule, FixedRateBond, BondHelper, SimpleQuote)
  courbes.py              enveloppe d'un ql.YieldTermStructure
  methodes.py             Piecewise*/GlobalPiecewise*, FittedBondDiscountCurve + optimisations
  evaluation.py           filtre, référence (bootstrap QuantLib), LOO, observateur, optimisations
  rapport.py, __main__.py
results/                  sorties de la version maison (RESULTATS.md, figures/, tables/, courbes/)
results_quantlib/         sorties de la version QuantLib (même structure)
scripts/comparer_versions.py
docs/                     DOCUMENTATION.md (doc complète), METHODES.md, METHODES_QUANTLIB.md, COMPARAISON_VERSIONS.md
tests/                    test_zcurve.py, test_quantlib.py
```

## Point important : ce qu'est la courbe de référence

`0#FRBMK=` est la chaîne Reuters des **rendements actuariels des OAT benchmark**, pas une courbe
zéro-coupon. Preuve : à chaque ténor, une OAT du fichier a un rendement à 0,5-2 bp de la référence
(10Y = OAT 3,70 % nov. 2036 : 4,5247 % vs 4,5309 % ; 30Y = OAT 4,40 % mai 2057 ; 50Y = OAT 0,5 % mai 2072 ;
la référence est un peu au-dessus car cotée *bid*). Comparer un ZC à un rendement de titre couponné crée
un écart purement conventionnel (**effet coupon** : +20 à +30 bp à 20-30 ans quand la courbe monte).
La comparaison homogène est donc **taux pair du modèle vs référence** ; on donne aussi ZC du modèle vs
*ZC implicite* de la référence (référence bootstrappée).

![nature](results/figures/01_nature_reference.png)

Zones d'extrapolation (aucune donnée, écarts rapportés à part et non « forcés ») :
* **< 1 an (1M-9M)** : aucune OAT n'a moins de 1,2 an ; la référence y reflète des BTF (taux monétaires).
  Écarts de 14 à 60 bp selon la méthode (210 bp pour Smith-Wilson), irréductibles sans titres courts dans les données.
* **50 ans** : la plus longue OAT a 45,5 ans.

## Univers

* **complet** : 52 OAT.
* **filtré** : exclusion statistique itérative (z-score robuste > 3 sur les résidus d'une spline de
  régression, extrémités protégées), **sans regarder la référence**. Les deux versions excluent les mêmes
  6 OAT, toutes à coupon bas (0,5 % à 1,75 %) qui cotent 5 à 15 bp « cher » (effet coupon / convexité).

## Résultats au 04/12/2026 — univers filtré (46 OAT)

`LOO` = erreur hors échantillon (validation croisée leave-one-out) ; écarts = taux pair − référence (bp).

| Version | Méthode | Ajust. RMSE | LOO RMSE | max \|écart\| 1-30A | RMSE écart 1-30A | 50A |
|---|---|---|---|---|---|---|
| maison | bootstrap_linear | 0,0 | 3,3 | 7,0 | 3,0 | 33,8 |
| maison | bootstrap_pchip | 0,0 | 3,0 | 6,3 | 2,9 | 34,4 |
| maison | nelson_siegel | 7,8 | 5,3 | 14,3 | 5,4 | 45,5 |
| maison | svensson | 6,1 | 5,5 | 11,8 | 4,2 | 35,5 |
| maison | mcculloch | 1,8 | 2,2 | 9,3 | 3,8 | 34,0 |
| maison | **smoothing_spline** | **1,5** | **2,2** | **8,3** | 3,6 | **4,7** |
| maison | smith_wilson | 0,0 | 9,2 | 34,2 | 10,1 | 21,7 |
| QuantLib | ql_bootstrap_kruger | 0,0 | 3,0 | 6,3 | 2,9 | 6,2 |
| QuantLib | ql_svensson | 5,2 | 4,8 | 9,8 | 4,2 | 24,8 |
| QuantLib | **ql_cubic_bsplines** | **1,8** | **2,2** | **9,3** | 3,8 | 34,0 |
| QuantLib | ql_exponential_splines | 1,7 | 2,6 | 8,8 | 3,8 | 1,2 |
| QuantLib | ql_svensson_spread_bsplines | 2,3 | 3,0 | 11,0 | 4,1 | 34,4 |

(tableaux complets, univers complet inclus, dans les deux `RESULTATS.md`)

Lecture :
* **Recommandation** : une spline lissée sur l'univers filtré — `smoothing_spline` (maison) ou
  `ql_cubic_bsplines` (QuantLib). Choix fondé sur l'erreur **hors échantillon** (2,2 bp) et la régularité
  des forwards, pas sur la référence. Résultat : **écart à la référence < 10 bp sur toute la zone 1-30 ans**
  (max 8,3 / 9,3 bp, atteint au 15 ans dont le benchmark a en réalité 15,5 ans).
* Les **bootstraps** collent aussi à la référence (6-7 bp) — logique, elle est faite de rendements de titres —
  mais leurs forwards sont inexploitables (dents de scie, rugosité 10⁴ fois supérieure).
* **Nelson-Siegel / Svensson** sont trop rigides pour cette courbe (bosse à 30 ans puis chute après 40 ans).
* **Smith-Wilson** (UFR 3,3 %) est inadapté ici : oscillations entre les OAT et partie courte aberrante.
* Le **filtre** améliore toutes les méthodes lissantes et ramène les bootstraps sous 10 bp.
* À **50 ans** (extrapolation), les méthodes qui prolongent la tendance des forwards (spline de lissage,
  splines exponentielles, bootstraps QuantLib) restent à moins de 15 bp de la référence ; celles qui
  extrapolent à taux zéro plat après la dernière OAT s'en écartent d'environ 30 bp.

![écarts maison](results/figures/05_ecarts_reference.png)
![courbes maison](results/figures/02_courbes_zc.png)
![courbes QuantLib](results_quantlib/figures/01_courbes_zc.png)

## Apports de QuantLib (détail : [docs/METHODES_QUANTLIB.md](docs/METHODES_QUANTLIB.md))

* Conventions gérées par la bibliothèque (échéanciers, ACT/ACT ISMA, J+2 TARGET) — couru et rendements
  du fichier reproduits exactement.
* Calibration optimisée vs QuantLib « nu » : Levenberg-Marquardt + multi-départs + bornes (25 à 60× moins
  d'itérations, et surtout des paramètres admissibles : sans bornes Nelson-Siegel/Svensson convergent vers
  des courbes explosives) ; solution exacte des moindres carrés comme point de départ des splines
  (temps ÷ 1,7 à 3,5, splines exponentielles 5,4 → 1,7 bp) ; bootstrap global là où l'itératif échoue.
* Patron observateur : changer de date = mettre à jour les quotes ; les courbes suivent automatiquement.

![optimisations](results_quantlib/figures/05_optimisations.png)
