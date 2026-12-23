# Résultats — version QuantLib — courbes zéro-coupon OAT au 04/12/2026

> Fichier généré par `python -m zcurve_quantlib rapport` — ne pas éditer à la main.

QuantLib 1.44.1. Données : 52 OAT, règlement 08/12/2026 (calculé par QuantLib : J+2 TARGET). Contrôles de conventions : coupon couru QuantLib vs fichier max 4.9e-06 ; YTM QuantLib vs `AnnualYield` max 0.05 bp (arrondi du fichier).

La référence (`0#FRBMK=`) est une courbe de **rendements d'OAT benchmark** (voir le rapport de la version maison, section 1) : la comparaison principale est **taux pair modèle − référence**.

## 1. Univers

Filtre statistique (résidus `CubicBSplinesFitting`, z-score robuste > 3 et écart > 4 bp, extrémités protégées) : 6 OAT exclues.

| ISIN | Coupon | Maturite_ans | Ecart_bp | z_robuste |
|---|---|---|---|---|
| FR0013480613 | 0.75 | 25.48 | 13.20 | 6.70 |
| FR0014004J31 | 0.75 | 26.48 | 15.40 | 8.80 |
| FR0014002JM6 | 0.50 | 17.56 | 8.80 | 4.10 |
| FR0013404969 | 1.50 | 23.48 | 8.00 | 4.40 |
| FR0013515806 | 0.50 | 13.47 | 7.20 | 4.10 |
| FR0013234333 | 1.75 | 12.55 | 6.20 | 3.40 |

## 2. Synthèse des méthodes

`Fit` = erreur en échantillon ; `LOO` = erreur hors échantillon (validation croisée) ; `Rugosite_fwd` = RMS de f''(t) sur 1-30 ans ; `Ref_*` = écarts à la référence (bp) ; `Temps` = calibration QuantLib (s).

| Univers | Methode | N | Fit_RMSE_bp | LOO_RMSE_bp | Rugosite_fwd | Ref_pair_1-30A_max_bp | Ref_pair_1-30A_rmse_bp | Ref_ZC_1-30A_max_bp | Ref_pair_<1A_max_bp | Ref_pair_50A_bp | Temps_calibration_s |
|---|---|---|---|---|---|---|---|---|---|---|---|
| complet | ql_bootstrap_linear_zero | 52 | 0.00 | 4.00 | 37356.02 | 12.01 | 4.38 | 16.91 | 56.44 | 9.11 | 0.01 |
| complet | ql_bootstrap_flat_forward | 52 | 0.00 | 4.51 | 37334.08 | 12.05 | 4.36 | 17.01 | 56.44 | 12.40 | 0.00 |
| complet | ql_bootstrap_natural_cubic | 52 | 0.00 | 4.57 | 7871.47 | 12.86 | 4.34 | 18.42 | 56.00 | 7.52 | 0.05 |
| complet | ql_bootstrap_monotone_cubic | 52 | 0.00 | 3.82 | 22466.63 | 12.76 | 4.38 | 18.41 | 56.44 | 3.14 | 0.04 |
| complet | ql_bootstrap_kruger | 52 | 0.00 | 3.48 | 32483.52 | 12.58 | 4.37 | 18.06 | 56.44 | 5.33 | 0.01 |
| complet | ql_nelson_siegel | 52 | 9.03 | 6.96 | 2.62 | 17.77 | 6.87 | 35.63 | 17.20 | 34.70 | 0.15 |
| complet | ql_svensson | 52 | 6.92 | 7.26 | 2.07 | 15.28 | 5.41 | 28.79 | 30.19 | 27.24 | 0.91 |
| complet | ql_cubic_bsplines | 52 | 4.24 | 5.79 | 2.94 | 11.22 | 5.37 | 13.88 | 37.42 | 32.80 | 0.59 |
| complet | ql_exponential_splines | 52 | 4.23 | 6.36 | 2.74 | 10.80 | 5.42 | 13.34 | 36.48 | -6.99 | 0.42 |
| complet | ql_svensson_spread_bsplines | 52 | 4.55 | 5.42 | 3.87 | 11.94 | 5.56 | 14.71 | 36.28 | 33.05 | 0.84 |
| filtre | ql_bootstrap_linear_zero | 46 | 0.00 | 3.25 | 32978.80 | 7.03 | 2.99 | 8.08 | 56.44 | 10.12 | 0.00 |
| filtre | ql_bootstrap_flat_forward | 46 | 0.00 | 3.91 | 32863.26 | 6.93 | 2.95 | 7.99 | 56.44 | 13.39 | 0.00 |
| filtre | ql_bootstrap_natural_cubic | 46 | 0.00 | 6.11 | 7640.81 | 15.18 | 4.88 | 24.34 | 56.00 | 7.65 | 0.03 |
| filtre | ql_bootstrap_monotone_cubic | 46 | 0.00 | 3.36 | 19812.23 | 6.59 | 2.86 | 7.62 | 56.44 | 3.99 | 0.03 |
| filtre | ql_bootstrap_kruger | 46 | 0.00 | 2.97 | 29147.45 | 6.34 | 2.86 | 7.09 | 56.44 | 6.17 | 0.00 |
| filtre | ql_nelson_siegel | 46 | 9.14 | 4.97 | 2.76 | 16.35 | 7.29 | 34.21 | 13.82 | 35.07 | 0.09 |
| filtre | ql_svensson | 46 | 5.20 | 4.82 | 2.13 | 9.75 | 4.24 | 21.84 | 26.90 | 24.80 | 0.44 |
| filtre | ql_cubic_bsplines | 46 | 1.83 | 2.23 | 2.69 | 9.31 | 3.83 | 11.31 | 36.05 | 34.04 | 0.28 |
| filtre | ql_exponential_splines | 46 | 1.73 | 2.64 | 2.76 | 8.82 | 3.82 | 10.68 | 33.37 | 1.15 | 0.14 |
| filtre | ql_svensson_spread_bsplines | 46 | 2.29 | 2.99 | 3.67 | 10.95 | 4.09 | 13.68 | 34.66 | 34.40 | 0.76 |

![écarts](figures/03_ecarts_reference.png)


**Écarts taux pair − référence (bp), univers complet**

| Tenor | Ref_% | ql_bootstrap_linear_zero | ql_bootstrap_flat_forward | ql_bootstrap_natural_cubic | ql_bootstrap_monotone_cubic | ql_bootstrap_kruger | ql_nelson_siegel | ql_svensson | ql_cubic_bsplines | ql_exponential_splines | ql_svensson_spread_bsplines |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1M | 2.8 | 56.4 | 56.4 | 56.0 | 56.4 | 56.4 | 17.2 | 30.2 | 37.4 | 36.5 | 36.3 |
| 3M | 2.9 | 41.5 | 41.5 | 40.2 | 41.5 | 41.5 | 6.6 | 18.8 | 25.2 | 24.5 | 24.3 |
| 6M | 3.1 | 21.3 | 21.3 | 19.0 | 21.3 | 21.3 | -7.1 | 3.8 | 9.3 | 8.7 | 8.5 |
| 9M | 3.2 | 12.2 | 12.2 | 9.7 | 12.2 | 12.2 | -9.9 | -0.1 | 4.4 | 4.0 | 3.8 |
| 1Y | 3.3 | 1.8 | 1.8 | 0.1 | 1.8 | 1.8 | -14.0 | -5.4 | -1.8 | -2.1 | -2.2 |
| 2Y | 3.5 | -0.6 | -0.6 | -0.7 | -0.6 | -0.6 | -6.2 | -1.4 | -0.7 | -0.7 | -0.6 |
| 3Y | 3.6 | -1.9 | -1.9 | -2.2 | -2.1 | -2.1 | -2.1 | -0.6 | -1.6 | -1.5 | -1.4 |
| 4Y | 3.8 | -1.8 | -1.8 | -1.8 | -1.9 | -1.9 | 1.4 | 0.4 | -1.4 | -1.3 | -1.4 |
| 5Y | 3.9 | -2.6 | -2.6 | -2.5 | -2.7 | -2.8 | 4.2 | 1.3 | -0.6 | -0.6 | -0.8 |
| 6Y | 4.1 | -2.8 | -2.7 | -3.6 | -3.5 | -3.2 | 3.8 | -0.5 | -1.9 | -2.0 | -2.3 |
| 7Y | 4.2 | -1.6 | -1.6 | -1.6 | -1.6 | -1.6 | 3.3 | -2.0 | -2.6 | -2.8 | -3.1 |
| 8Y | 4.3 | -2.3 | -2.3 | -2.2 | -2.3 | -2.3 | 3.2 | -2.7 | -2.5 | -2.8 | -2.8 |
| 9Y | 4.4 | -2.0 | -2.0 | -1.9 | -2.0 | -2.0 | 3.0 | -3.3 | -2.5 | -2.8 | -2.3 |
| 10Y | 4.5 | -2.2 | -2.2 | -2.0 | -2.1 | -2.2 | 1.8 | -4.6 | -3.8 | -3.7 | -2.9 |
| 15Y | 4.9 | -7.1 | -7.0 | -6.0 | -6.1 | -6.1 | -4.4 | -8.9 | -11.2 | -10.8 | -11.6 |
| 20Y | 5.0 | -3.9 | -4.0 | -3.5 | -2.7 | -3.4 | -2.7 | -4.0 | -9.4 | -10.5 | -11.9 |
| 25Y | 5.0 | -12.0 | -12.1 | -12.9 | -12.8 | -12.6 | -3.4 | -2.2 | -6.1 | -6.3 | -5.5 |
| 30Y | 5.1 | -4.0 | -4.0 | -2.5 | -3.9 | -3.7 | -17.8 | -15.3 | -10.4 | -9.6 | -8.8 |
| 50Y | 4.3 | 9.1 | 12.4 | 7.5 | 3.1 | 5.3 | 34.7 | 27.2 | 32.8 | -7.0 | 33.0 |

**Écarts taux pair − référence (bp), univers filtre**

| Tenor | Ref_% | ql_bootstrap_linear_zero | ql_bootstrap_flat_forward | ql_bootstrap_natural_cubic | ql_bootstrap_monotone_cubic | ql_bootstrap_kruger | ql_nelson_siegel | ql_svensson | ql_cubic_bsplines | ql_exponential_splines | ql_svensson_spread_bsplines |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1M | 2.8 | 56.4 | 56.4 | 56.0 | 56.4 | 56.4 | 13.8 | 26.9 | 36.1 | 33.4 | 34.7 |
| 3M | 2.9 | 41.5 | 41.5 | 40.2 | 41.5 | 41.5 | 3.4 | 15.5 | 24.1 | 22.0 | 22.9 |
| 6M | 3.1 | 21.3 | 21.3 | 19.0 | 21.3 | 21.3 | -10.0 | 0.7 | 8.3 | 7.1 | 7.4 |
| 9M | 3.2 | 12.2 | 12.2 | 9.7 | 12.2 | 12.2 | -12.5 | -3.2 | 3.7 | 2.9 | 3.0 |
| 1Y | 3.3 | 1.8 | 1.8 | 0.1 | 1.8 | 1.8 | -16.4 | -8.4 | -2.3 | -2.7 | -2.7 |
| 2Y | 3.5 | -0.6 | -0.6 | -0.7 | -0.6 | -0.6 | -7.5 | -4.0 | -0.6 | -0.6 | -0.6 |
| 3Y | 3.6 | -1.9 | -1.9 | -2.2 | -2.1 | -2.1 | -2.6 | -2.7 | -1.5 | -1.5 | -1.3 |
| 4Y | 3.8 | -1.8 | -1.8 | -1.8 | -1.9 | -1.9 | 1.7 | -1.2 | -1.6 | -1.6 | -1.7 |
| 5Y | 3.9 | -2.6 | -2.6 | -2.5 | -2.7 | -2.8 | 5.1 | 0.2 | -1.0 | -0.9 | -1.4 |
| 6Y | 4.1 | -2.8 | -2.7 | -3.6 | -3.5 | -3.2 | 5.3 | -1.0 | -2.3 | -2.3 | -2.8 |
| 7Y | 4.2 | -1.6 | -1.6 | -1.6 | -1.6 | -1.6 | 5.2 | -2.0 | -2.8 | -3.0 | -2.9 |
| 8Y | 4.3 | -2.3 | -2.3 | -2.2 | -2.3 | -2.3 | 5.5 | -2.2 | -2.5 | -2.8 | -2.1 |
| 9Y | 4.4 | -2.0 | -2.0 | -1.9 | -2.0 | -2.0 | 5.5 | -2.2 | -2.4 | -2.5 | -1.5 |
| 10Y | 4.5 | -2.2 | -2.2 | -2.0 | -2.1 | -2.2 | 4.5 | -3.0 | -3.4 | -3.2 | -2.4 |
| 15Y | 4.9 | -7.0 | -6.9 | -6.7 | -6.6 | -6.3 | -1.3 | -5.1 | -9.3 | -8.8 | -10.9 |
| 20Y | 5.0 | -3.8 | -3.8 | -2.8 | -2.6 | -3.3 | 0.3 | 1.1 | -5.7 | -6.5 | -6.8 |
| 25Y | 5.0 | -2.2 | -2.0 | -15.2 | -2.1 | -2.3 | -0.9 | 3.5 | -0.7 | -1.0 | 1.3 |
| 30Y | 5.1 | -3.7 | -3.7 | -2.5 | -3.6 | -3.4 | -15.7 | -9.8 | -6.1 | -5.6 | -4.8 |
| 50Y | 4.3 | 10.1 | 13.4 | 7.7 | 4.0 | 6.2 | 35.1 | 24.8 | 34.0 | 1.1 | 34.4 |

## 3. Courbes

![zc](figures/01_courbes_zc.png)

![fwd](figures/02_forwards.png)

## 4. Validation croisée

![loo](figures/04_validation_croisee.png)

## 5. Optimisations permises par QuantLib

**a) Calibration des ajustements lissés** — QuantLib « nu » (simplexe, pas de poids, point de départ par défaut) vs calibration optimisée (poids en rendement, Levenberg-Marquardt + multi-départs + bornes pour NS/NSS, solution exacte des moindres carrés comme point de départ pour les splines). Attention : pour NS/NSS, le réglage par défaut obtient une erreur en échantillon plus faible **avec des paramètres absurdes** (β0 ≈ −4 466 en décimal, κ négatif : la courbe explose au-delà des données, voir `ZC_80A_%`) ; la version optimisée impose des paramètres admissibles.

| Methode | Calibration | RMSE_bp | Max_bp | ZC_80A_% | Admissible | Temps_s | Iterations_QL |
|---|---|---|---|---|---|---|---|
| ql_nelson_siegel | QuantLib par défaut | 5.63 | 16.47 | -4.33 | NON | 0.61 | 4174 |
| ql_nelson_siegel | optimisée | 9.14 | 24.89 | 3.09 | oui | 0.11 | 161 |
| ql_svensson | QuantLib par défaut | 4.10 | 17.83 | -4.72 | NON | 1.92 | 12089 |
| ql_svensson | optimisée | 5.20 | 14.55 | 0.83 | oui | 0.73 | 197 |
| ql_cubic_bsplines | QuantLib par défaut | 1.95 | 4.77 | 4.11 | oui | 1.85 | 1990 |
| ql_cubic_bsplines | optimisée | 1.83 | 4.70 | 4.15 | oui | 0.43 | 451 |
| ql_exponential_splines | QuantLib par défaut | 5.40 | 28.67 | 2.39 | oui | 0.48 | 2344 |
| ql_exponential_splines | optimisée | 1.73 | 4.79 | 1.19 | oui | 0.24 | 839 |
| ql_svensson_spread_bsplines | QuantLib par défaut | 2.41 | 6.85 | 4.24 | NON | 2.74 | 645 |
| ql_svensson_spread_bsplines | optimisée | 2.29 | 5.45 | 4.18 | oui | 1.09 | 416 |

![opt](figures/05_optimisations.png)

**b) Bootstrap itératif vs global** pour les interpolations non locales :

| Interpolation | Bootstrap | Statut | Max_ecart_bp | ZC_min_% | ZC_max_% | Rugosite_fwd |
|---|---|---|---|---|---|---|
| cubique naturelle | itératif (défaut) | échec : 1st iteration: failed at 40th alive instrument, pillar April 25th, 205 | — | — | — | — |
| cubique naturelle | global | converge | 9.44e-12 | 3.3 | 5.48 | 7.64e+03 |
| convexe-monotone | itératif (défaut) | échec : 3rd iteration: failed at 40th alive instrument, pillar April 25th, 205 | — | — | — | — |
| convexe-monotone | global | converge | 0.972 | 0.452 | 8.78 | 1.19e+05 |

La cubique naturelle n'est calculable qu'en bootstrap global. La convexe-monotone (Hagan-West) converge en global mais donne une courbe aberrante (ZC de signe et d'ordre de grandeur absurdes entre les piliers) : elle est donc écartée du registre des méthodes.


**c) Patron observateur** — la courbe est construite une fois ; changer la date et les quotes suffit, QuantLib recalcule tout seul à la première requête. Temps cumulés de calcul sur les 5 dates (hors lecture des fichiers) :

| Courbe | Observateur_s | Reconstruction_s |
|---|---|---|
| ql_bootstrap_kruger | 0.02 | 0.02 |
| ql_cubic_bsplines | 4.94 | 1.20 |

Pour un bootstrap, l'observateur est gratuit et automatique. Pour une courbe ajustée, il est **plus lent** : QuantLib relance alors son simplexe générique (depuis la solution de la veille), alors que la reconstruction explicite profite de la résolution exacte des moindres carrés. L'observateur reste utile pour la cohérence (aucune courbe ne peut rester « en retard » sur les prix).

## 6. Méthode retenue sur les 5 dates : `ql_cubic_bsplines` (univers filtré)

| Date | Reglement | Fit_RMSE_bp | ZC_1A_% | ZC_2A_% | ZC_5A_% | ZC_10A_% | ZC_20A_% | ZC_30A_% |
|---|---|---|---|---|---|---|---|---|
| 2026-12-04 | 2026-12-08 | 1.828 | 3.288 | 3.459 | 3.934 | 4.593 | 5.128 | 5.328 |
| 2026-12-07 | 2026-12-09 | 1.837 | 3.291 | 3.448 | 3.897 | 4.552 | 5.103 | 5.316 |
| 2026-12-08 | 2026-12-10 | 1.840 | 3.267 | 3.423 | 3.872 | 4.526 | 5.083 | 5.302 |
| 2026-12-09 | 2026-12-11 | 1.870 | 3.274 | 3.443 | 3.903 | 4.560 | 5.132 | 5.352 |
| 2026-12-10 | 2026-12-14 | 1.882 | 3.280 | 3.437 | 3.884 | 4.531 | 5.117 | 5.342 |

![historique](figures/06_historique.png)
