# Comparaison croisée : version maison vs version QuantLib

> Généré par `python scripts/comparer_versions.py`.

Même date (04/12/2026), même univers (les deux filtres statistiques retiennent exactement les mêmes OAT), même critère d'ajustement. Écart = |ZC maison − ZC QuantLib| sur une grille 1-45 ans.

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
| filtre | `bootstrap_pchip` | `ql_bootstrap_monotone_cubic` | 0.00 | 0.00 | 3.90 | 0.58 |
| filtre | `nelson_siegel` | `ql_nelson_siegel` | 7.83 | 9.14 | 19.73 | 7.74 |
| filtre | `svensson` | `ql_svensson` | 6.08 | 5.20 | 12.11 | 2.34 |
| filtre | `mcculloch` | `ql_cubic_bsplines` | 1.83 | 1.83 | 0.00 | 0.00 |

Lecture :
* bootstraps linéaire et flat-forward, et McCulloch ↔ `CubicBSplinesFitting` : **identiques** (écart < 0,01 bp) — les deux implémentations se valident mutuellement (conventions, échéanciers, prix, critère) ;
* cubique naturelle : écart moyen 0,01 bp, max < 2 bp, localisé avant la première OAT (conditions aux bords et extrapolation différentes) ;
* PCHIP (maison) et cubique monotone parabolique (QuantLib) ne sont pas la même interpolation : quelques bp entre les piliers ;
* Nelson-Siegel / Svensson : problème non convexe avec plusieurs minima locaux ; paramétrisations (τ vs κ = 1/τ) et contraintes légèrement différentes => solutions différentes de quelques bp (jusqu'à ~20 bp pour NS en extrapolation longue). C'est une limite connue de ces modèles.
