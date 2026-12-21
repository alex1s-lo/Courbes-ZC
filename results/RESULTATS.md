# Résultats — courbes zéro-coupon OAT au 04/12/2026

> Fichier généré automatiquement par `python -m zcurve rapport` — ne pas éditer à la main.

Référence : `Curve_1.xlsx` — *0#FRBMK=  (December 4th, 2026) Bid Yield*. Données : `EGB_Constits_261204.csv`, 52 OAT, règlement le 08/12/2026.

## 1. Nature de la courbe de référence

Pour chaque ténor, l'OAT de maturité voisine (±1,5 an) dont le rendement de marché est le plus proche de la référence. Les écarts de 0,5 à 2 bp (référence légèrement au-dessus : cotation *bid*) montrent que la référence est **la chaîne des rendements actuariels des OAT benchmark**, pas une courbe zéro-coupon :

| Tenor | Ref_% | OAT | Coupon | Maturite_ans | YTM_marche_% | Ecart_bp |
|---|---|---|---|---|---|---|
| 1Y | 3.311 | FR001400AIN5 | 0.75 | 1.22 | 3.329 | -1.8 |
| 2Y | 3.462 | FR0013341682 | 0.75 | 1.97 | 3.457 | 0.5 |
| 3Y | 3.63 | FR0013451507 | 0 | 2.97 | 3.613 | 1.7 |
| 4Y | 3.781 | FR0013516549 | 0 | 3.97 | 3.772 | 0.9 |
| 5Y | 3.92 | FR0014002WK3 | 0 | 4.97 | 3.908 | 1.2 |
| 6Y | 4.072 | FR001400BKZ3 | 2 | 5.97 | 4.059 | 1.2 |
| 7Y | 4.208 | FR001400L834 | 3.5 | 6.97 | 4.201 | 0.8 |
| 8Y | 4.325 | FR001400QMF9 | 3 | 7.97 | 4.318 | 0.8 |
| 9Y | 4.429 | FR0014012II5 | 3.5 | 8.97 | 4.425 | 0.5 |
| 10Y | 4.531 | FR0014018YR0 | 3.7 | 9.97 | 4.525 | 0.6 |
| 15Y | 4.887 | FR001400WYO4 | 3.6 | 15.47 | 4.876 | 1.1 |
| 20Y | 4.99 | FR0014015MU5 | 4.1 | 19.47 | 4.985 | 0.5 |
| 25Y | 5.019 | FR0014004J31 | 0.75 | 26.48 | 5.003 | 1.6 |
| 30Y | 5.132 | FR0014016CV2 | 4.4 | 30.48 | 5.127 | 0.5 |
| 50Y | 4.315 | FR0014001NN8 | 0.5 | 45.49 | 4.298 | 1.7 |

![nature](figures/01_nature_reference.png)

Conséquence : la comparaison pertinente est **taux pair du modèle vs référence** (même nature : rendement d'un titre couponné). Le ZC du modèle est aussi comparé au *ZC implicite de la référence* (référence bootstrappée comme une courbe de taux pair). Comparer un ZC brut à la référence donnerait un écart purement conventionnel qui croît avec la maturité (effet coupon).

## 2. Univers d'obligations

* **complet** : 52 OAT.
* **filtre** : 46 OAT ; exclusion statistique itérative (z-score robuste > 3 sur les résidus d'une spline de régression), **sans utiliser la référence** :

| ISIN | Coupon | Maturite_ans | Ecart_bp | z_robuste |
|---|---|---|---|---|
| FR0013480613 | 0.75 | 25.48 | 13.20 | 6.70 |
| FR0014004J31 | 0.75 | 26.48 | 15.40 | 8.80 |
| FR0014002JM6 | 0.50 | 17.56 | 8.80 | 4.10 |
| FR0013404969 | 1.50 | 23.48 | 8.00 | 4.40 |
| FR0013515806 | 0.50 | 13.47 | 7.20 | 4.10 |
| FR0013234333 | 1.75 | 12.55 | 6.20 | 3.40 |

Les titres écartés sont tous des OAT à coupon bas (≤ 1,75 %) qui cotent « cher » par rapport aux titres voisins : effet coupon / convexité et prime de liquidité bien connus sur les titres anciens à faible coupon.

![résidus](figures/06_residus.png)

## 3. Synthèse des méthodes

Colonnes : `Fit` = erreur de rendement en échantillon ; `LOO` = erreur **hors échantillon** (chaque OAT retirée à tour de rôle) ; `Rugosite_fwd` = RMS de f''(t) sur 1-30 ans (bp/an², plus c'est bas plus les forwards sont lisses) ; `Ref_pair_1-30A` = écart taux pair − référence sur 1-30 ans ; `Ref_ZC_1-30A` = écart ZC − ZC implicite de la référence ; `<1A` et `50A` : zones extrapolées.

| Univers | Methode | N | Fit_RMSE_bp | LOO_RMSE_bp | Rugosite_fwd | Ref_pair_1-30A_max_bp | Ref_pair_1-30A_rmse_bp | Ref_ZC_1-30A_max_bp | Ref_pair_<1A_max_bp | Ref_pair_50A_bp |
|---|---|---|---|---|---|---|---|---|---|---|
| complet | bootstrap_linear | 52 | 0.0 | 4.0 | 37356.2 | 12.0 | 4.4 | 17.9 | 56.4 | 33.0 |
| complet | bootstrap_flat_forward | 52 | 0.0 | 4.5 | 37334.2 | 12.1 | 4.4 | 18.0 | 56.4 | 32.8 |
| complet | bootstrap_cubic | 52 | 0.0 | 4.6 | 7870.3 | 12.9 | 4.4 | 19.4 | 56.4 | 33.4 |
| complet | bootstrap_pchip | 52 | 0.0 | 3.5 | 32480.1 | 12.6 | 4.4 | 19.1 | 56.4 | 33.6 |
| complet | nelson_siegel | 52 | 8.2 | 6.7 | 2.2 | 17.2 | 6.4 | 32.1 | 25.5 | 42.5 |
| complet | svensson | 52 | 7.4 | 7.2 | 1.9 | 16.1 | 5.7 | 31.5 | 35.7 | 34.8 |
| complet | mcculloch | 52 | 4.2 | 5.8 | 2.9 | 11.2 | 5.4 | 15.2 | 37.4 | 32.8 |
| complet | smoothing_spline | 52 | 2.8 | 4.3 | 37.7 | 11.5 | 5.0 | 16.2 | 40.1 | 5.4 |
| complet | smith_wilson | 52 | 0.0 | 6.6 | 7653.6 | 12.6 | 5.2 | 17.0 | 225.4 | 19.0 |
| filtre | bootstrap_linear | 46 | 0.0 | 3.3 | 32979.0 | 7.0 | 3.0 | 9.2 | 56.4 | 33.8 |
| filtre | bootstrap_flat_forward | 46 | 0.0 | 3.9 | 32863.4 | 6.9 | 2.9 | 9.1 | 56.4 | 33.6 |
| filtre | bootstrap_cubic | 46 | 0.0 | 6.1 | 7639.9 | 15.2 | 4.9 | 25.4 | 56.4 | 33.5 |
| filtre | bootstrap_pchip | 46 | 0.0 | 3.0 | 29138.0 | 6.3 | 2.9 | 8.3 | 56.4 | 34.4 |
| filtre | nelson_siegel | 46 | 7.8 | 5.3 | 2.3 | 14.3 | 5.4 | 28.6 | 23.6 | 45.5 |
| filtre | svensson | 46 | 6.1 | 5.5 | 1.9 | 11.8 | 4.2 | 26.8 | 39.3 | 35.5 |
| filtre | mcculloch | 46 | 1.8 | 2.2 | 2.7 | 9.3 | 3.8 | 12.4 | 36.1 | 34.0 |
| filtre | smoothing_spline | 46 | 1.5 | 2.2 | 18.9 | 8.3 | 3.6 | 10.9 | 37.4 | 4.7 |
| filtre | smith_wilson | 46 | 0.0 | 9.2 | 5773.4 | 34.2 | 10.1 | 76.4 | 210.3 | 21.7 |

![écarts](figures/05_ecarts_reference.png)


**Écarts taux pair − référence (bp), univers complet**

| Tenor | Ref_% | bootstrap_linear | bootstrap_flat_forward | bootstrap_cubic | bootstrap_pchip | nelson_siegel | svensson | mcculloch | smoothing_spline | smith_wilson |
|---|---|---|---|---|---|---|---|---|---|---|
| 1M | 2.8 | 56.4 | 56.4 | 56.4 | 56.4 | 25.5 | 35.7 | 37.4 | 40.1 | 225.4 |
| 3M | 2.9 | 41.5 | 41.5 | 41.5 | 41.5 | 14.4 | 23.7 | 25.2 | 27.5 | 187.9 |
| 6M | 3.1 | 21.3 | 21.3 | 21.3 | 21.3 | -0.1 | 8.1 | 9.3 | 10.8 | 102.0 |
| 9M | 3.2 | 12.2 | 12.2 | 12.2 | 12.2 | -3.6 | 3.5 | 4.4 | 5.2 | 51.8 |
| 1Y | 3.3 | 1.8 | 1.8 | 1.8 | 1.8 | -8.4 | -2.4 | -1.8 | -1.5 | 12.6 |
| 2Y | 3.5 | -0.6 | -0.6 | -0.7 | -0.6 | -3.1 | -0.4 | -0.7 | -0.7 | -0.5 |
| 3Y | 3.6 | -1.9 | -1.9 | -2.1 | -2.2 | -1.2 | -0.9 | -1.6 | -1.4 | -2.0 |
| 4Y | 3.8 | -1.8 | -1.8 | -1.8 | -1.9 | 0.6 | -0.7 | -1.4 | -1.2 | -1.7 |
| 5Y | 3.9 | -2.6 | -2.6 | -2.5 | -2.8 | 2.0 | -0.2 | -0.6 | -1.8 | -2.5 |
| 6Y | 4.1 | -2.8 | -2.7 | -3.6 | -3.2 | 0.4 | -2.2 | -1.9 | -1.6 | -3.5 |
| 7Y | 4.2 | -1.6 | -1.6 | -1.6 | -1.6 | -0.9 | -3.6 | -2.6 | -2.2 | -1.5 |
| 8Y | 4.3 | -2.3 | -2.3 | -2.2 | -2.3 | -1.7 | -4.2 | -2.5 | -2.4 | -2.2 |
| 9Y | 4.4 | -2.0 | -2.0 | -1.9 | -2.0 | -2.4 | -4.5 | -2.5 | -1.9 | -1.9 |
| 10Y | 4.5 | -2.2 | -2.2 | -2.0 | -2.2 | -3.9 | -5.5 | -3.8 | -3.5 | -2.0 |
| 15Y | 4.9 | -7.1 | -7.0 | -6.0 | -6.1 | -9.9 | -8.9 | -11.2 | -10.9 | -6.0 |
| 20Y | 5.0 | -3.9 | -4.0 | -3.5 | -3.4 | -6.4 | -4.0 | -9.4 | -6.0 | -1.8 |
| 25Y | 5.0 | -12.0 | -12.1 | -12.9 | -12.6 | -5.0 | -2.7 | -6.1 | -11.5 | -11.4 |
| 30Y | 5.1 | -4.0 | -4.0 | -2.5 | -3.7 | -17.2 | -16.1 | -10.4 | -5.1 | -2.5 |
| 50Y | 4.3 | 33.0 | 32.8 | 33.4 | 33.6 | 42.5 | 34.8 | 32.8 | 5.4 | 19.0 |

**Écarts taux pair − référence (bp), univers filtre**

| Tenor | Ref_% | bootstrap_linear | bootstrap_flat_forward | bootstrap_cubic | bootstrap_pchip | nelson_siegel | svensson | mcculloch | smoothing_spline | smith_wilson |
|---|---|---|---|---|---|---|---|---|---|---|
| 1M | 2.8 | 56.4 | 56.4 | 56.4 | 56.4 | 23.6 | 39.3 | 36.1 | 37.4 | 210.3 |
| 3M | 2.9 | 41.5 | 41.5 | 41.5 | 41.5 | 12.6 | 27.0 | 24.1 | 25.1 | 175.6 |
| 6M | 3.1 | 21.3 | 21.3 | 21.3 | 21.3 | -1.8 | 10.7 | 8.3 | 9.1 | 98.2 |
| 9M | 3.2 | 12.2 | 12.2 | 12.2 | 12.2 | -5.1 | 5.6 | 3.7 | 4.1 | 50.8 |
| 1Y | 3.3 | 1.8 | 1.8 | 1.8 | 1.8 | -9.9 | -0.8 | -2.3 | -2.1 | 12.5 |
| 2Y | 3.5 | -0.6 | -0.6 | -0.7 | -0.6 | -4.0 | -0.2 | -0.6 | -0.7 | -0.5 |
| 3Y | 3.6 | -1.9 | -1.9 | -2.1 | -2.2 | -1.6 | -1.5 | -1.5 | -1.4 | -2.0 |
| 4Y | 3.8 | -1.8 | -1.8 | -1.8 | -1.9 | 0.5 | -1.7 | -1.6 | -1.4 | -1.7 |
| 5Y | 3.9 | -2.6 | -2.6 | -2.5 | -2.8 | 2.2 | -1.2 | -1.0 | -1.8 | -2.5 |
| 6Y | 4.1 | -2.8 | -2.7 | -3.6 | -3.2 | 1.1 | -2.9 | -2.3 | -1.8 | -3.5 |
| 7Y | 4.2 | -1.6 | -1.6 | -1.6 | -1.6 | -0.0 | -3.9 | -2.8 | -2.3 | -1.5 |
| 8Y | 4.3 | -2.3 | -2.3 | -2.2 | -2.3 | -0.5 | -4.0 | -2.5 | -2.5 | -2.2 |
| 9Y | 4.4 | -2.0 | -2.0 | -1.9 | -2.0 | -1.0 | -3.7 | -2.4 | -2.3 | -1.9 |
| 10Y | 4.5 | -2.2 | -2.2 | -2.0 | -2.2 | -2.3 | -4.2 | -3.4 | -3.9 | -2.0 |
| 15Y | 4.9 | -7.0 | -6.9 | -6.7 | -6.3 | -7.6 | -5.1 | -9.3 | -8.3 | -7.0 |
| 20Y | 5.0 | -3.8 | -3.8 | -2.8 | -3.3 | -3.8 | 0.8 | -5.7 | -6.4 | -0.6 |
| 25Y | 5.0 | -2.2 | -2.0 | -15.2 | -2.3 | -2.2 | 2.2 | -0.7 | -2.2 | 34.2 |
| 30Y | 5.1 | -3.7 | -3.7 | -2.5 | -3.4 | -14.3 | -11.8 | -6.1 | -5.1 | -1.9 |
| 50Y | 4.3 | 33.8 | 33.6 | 33.5 | 34.4 | 45.5 | 35.5 | 34.0 | 4.7 | 21.7 |

## 4. Courbes

![zc](figures/02_courbes_zc.png)

![pair](figures/03_courbes_pair.png)

![fwd](figures/04_forwards.png)

## 5. Validation croisée

![loo](figures/07_validation_croisee.png)

## 6. Méthode recommandée sur les 5 dates : `smoothing_spline` (univers filtré)

| Date | N | Fit_RMSE_bp | ZC_1A_% | ZC_2A_% | ZC_5A_% | ZC_10A_% | ZC_20A_% | ZC_30A_% |
|---|---|---|---|---|---|---|---|---|
| 2026-12-04 | 46 | 1.520 | 3.290 | 3.458 | 3.925 | 4.586 | 5.115 | 5.358 |
| 2026-12-07 | 46 | 1.463 | 3.285 | 3.451 | 3.887 | 4.541 | 5.094 | 5.353 |
| 2026-12-08 | 46 | 1.455 | 3.255 | 3.430 | 3.863 | 4.515 | 5.076 | 5.338 |
| 2026-12-09 | 46 | 1.414 | 3.255 | 3.454 | 3.894 | 4.545 | 5.131 | 5.397 |
| 2026-12-10 | 46 | 1.409 | 3.261 | 3.448 | 3.874 | 4.515 | 5.117 | 5.386 |

OAT exclues par le filtre selon la date : 04/12 : 6; 07/12 : 6; 08/12 : 6; 09/12 : 6; 10/12 : 6

![historique](figures/08_historique.png)
