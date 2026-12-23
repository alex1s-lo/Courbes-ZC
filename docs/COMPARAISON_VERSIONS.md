# Comparaison croisée : version maison vs version QuantLib

> Généré par `python scripts/comparer_versions.py`.

## 1. France, toutes les méthodes équivalentes

Même date (04/12/2026), même univers, même critère d'ajustement. Écart = |ZC maison − ZC QuantLib| sur une grille 1-45 ans. Univers filtré : celui de la version maison (les deux versions n'ont plus exactement le même filtre depuis l'analyse multi-pays : spline de lissage côté maison, `CubicBSplinesFitting` côté QuantLib, OAT exclues : maison ['FR0013480613', 'FR0013515806', 'FR0014002JM6', 'FR0014004J31'], QuantLib ['FR0013234333', 'FR0013404969', 'FR0013480613', 'FR0013515806', 'FR0014002JM6', 'FR0014004J31']).

| Univers | Maison | QuantLib | RMSE maison (bp) | RMSE QuantLib (bp) | Écart ZC max (bp) | Écart ZC moyen (bp) |
|---|---|---|---|---|---|---|
| complet | `bootstrap_linear` | `ql_bootstrap_linear_zero` | 0.00 | 0.00 | 0.00 | 0.00 |
| complet | `bootstrap_flat_forward` | `ql_bootstrap_flat_forward` | 0.00 | 0.00 | 0.00 | 0.00 |
| complet | `bootstrap_cubic` | `ql_bootstrap_natural_cubic` | 0.00 | 0.00 | 1.74 | 0.01 |
| complet | `bootstrap_pchip` | `ql_bootstrap_monotone_cubic` | 0.00 | 0.00 | 4.47 | 0.51 |
| complet | `nelson_siegel` | `ql_nelson_siegel` | 8.16 | 9.03 | 15.32 | 6.09 |
| complet | `svensson` | `ql_svensson` | 7.43 | 6.92 | 9.10 | 1.44 |
| complet | `mcculloch` | `ql_cubic_bsplines` | 4.24 | 4.24 | 0.00 | 0.00 |
| filtre | `bootstrap_linear` | `ql_bootstrap_linear_zero` | 0.00 | 0.00 | 0.00 | 0.00 |
| filtre | `bootstrap_flat_forward` | `ql_bootstrap_flat_forward` | 0.00 | 0.00 | 0.00 | 0.00 |
| filtre | `bootstrap_cubic` | `ql_bootstrap_natural_cubic` | 0.00 | 0.00 | 1.74 | 0.01 |
| filtre | `bootstrap_pchip` | `ql_bootstrap_monotone_cubic` | 0.00 | 0.00 | 4.87 | 0.76 |
| filtre | `nelson_siegel` | `ql_nelson_siegel` | 7.83 | 9.06 | 19.00 | 7.45 |
| filtre | `svensson` | `ql_svensson` | 6.40 | 5.67 | 11.59 | 2.05 |
| filtre | `mcculloch` | `ql_cubic_bsplines` | 2.36 | 2.36 | 0.00 | 0.00 |

Lecture :
* bootstraps linéaire et flat-forward, et McCulloch ↔ `CubicBSplinesFitting` : **identiques** (écart < 0,01 bp) — les deux implémentations se valident mutuellement (conventions, échéanciers, prix, critère) ;
* cubique naturelle : écart moyen 0,01 bp, max < 2 bp, localisé avant la première OAT (conditions aux bords et extrapolation différentes) ;
* PCHIP (maison) et cubique monotone parabolique (QuantLib) ne sont pas la même interpolation : quelques bp entre les piliers ;
* Nelson-Siegel / Svensson : problème non convexe avec plusieurs minima locaux ; paramétrisations (τ vs κ = 1/τ) et contraintes légèrement différentes => solutions différentes de quelques bp (jusqu'à ~20 bp pour NS en extrapolation longue). C'est une limite connue de ces modèles.

## 2. Les 10 pays, méthodes à résultat identique attendu (univers complet)

Conventions reconstruites indépendamment dans les deux versions (semestriel, premiers coupons courts/longs, paiements ajustés, jumeaux verts) : rendements de marché et courbes doivent coïncider.

| Pays | N | YTM_max_ecart_bp | bootstrap_linear_max_bp | bootstrap_flat_forward_max_bp | mcculloch_max_bp |
|---|---|---|---|---|---|
| FR | 52 | 0.000 | 0.000 | 0.000 | 0.000 |
| DE | 58 | 0.000 | 0.000 | 0.000 | 0.000 |
| IT | 94 | 0.009 | 1.792 | 1.820 | 0.000 |
| ES | 53 | 0.001 | 0.123 | 0.130 | 0.000 |
| PT | 20 | 0.000 | 0.000 | 0.000 | 0.000 |
| AT | 32 | 0.000 | 0.000 | 0.000 | 0.000 |
| BE | 35 | 0.000 | 0.000 | 0.000 | 0.000 |
| FI | 26 | 0.000 | 0.000 | 0.000 | 0.000 |
| IE | 17 | 0.000 | 0.000 | 0.000 | 0.000 |
| NL | 24 | 0.000 | 0.000 | 0.000 | 0.000 |

Lecture :
* rendements de marché identiques à 0,01 bp près dans les 10 pays, McCulloch ↔ `CubicBSplinesFitting` identiques partout ;
* Italie et Espagne : les deux bootstraps repricent exactement tous les titres, mais placent leurs nœuds différemment. La version maison met le nœud à l'échéance, QuantLib (`BondHelper.pillarDate`) au remboursement effectif, décalé au jour ouvré suivant (25 BTP sur 94 : 1er avril 2028 → 3 avril 2028). Les deux courbes passent par les mêmes prix ; l'interpolation entre deux nœuds très proches diffère de 0,1 à 1,8 bp.
* L'écart McCulloch de 75 bp en Espagne relevé lors d'une première exécution venait d'une erreur de la version maison, corrigée : la base B-spline s'arrêtait à l'échéance du dernier titre, avant son remboursement effectif, si bien que le facteur d'actualisation de ce flux valait 0. La comparaison entre les deux versions a permis de trouver l'erreur.