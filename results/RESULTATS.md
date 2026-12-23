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
* **filtre** : 48 OAT ; exclusion statistique itérative (z-score robuste > 3 et écart > 4 bp aux résidus d'une spline de lissage), **sans utiliser la référence** :

| ISIN | Coupon | Maturite_ans | Ecart_bp | z_robuste |
|---|---|---|---|---|
| FR0014002JM6 | 0.50 | 17.56 | 10.70 | 6.20 |
| FR0014004J31 | 0.75 | 26.48 | 8.10 | 4.00 |
| FR0013480613 | 0.75 | 25.48 | 8.90 | 6.00 |
| FR0013515806 | 0.50 | 13.47 | 5.40 | 3.20 |

Les titres écartés sont des OAT à coupon bas (≤ 0.75 %) qui cotent « cher » par rapport aux titres voisins : effet coupon / convexité et prime de liquidité bien connus sur les titres anciens à faible coupon.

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
| filtre | bootstrap_linear | 48 | 0.0 | 3.7 | 34500.3 | 7.0 | 3.3 | 8.8 | 56.4 | 33.6 |
| filtre | bootstrap_flat_forward | 48 | 0.0 | 4.3 | 34398.4 | 6.9 | 3.2 | 8.7 | 56.4 | 33.4 |
| filtre | bootstrap_cubic | 48 | 0.0 | 6.0 | 7964.9 | 19.2 | 5.8 | 32.0 | 56.4 | 33.2 |
| filtre | bootstrap_pchip | 48 | 0.0 | 3.5 | 30912.4 | 7.3 | 3.4 | 9.2 | 56.4 | 34.0 |
| filtre | nelson_siegel | 48 | 7.8 | 5.5 | 2.3 | 15.0 | 5.6 | 29.3 | 24.2 | 45.0 |
| filtre | svensson | 48 | 6.4 | 5.9 | 1.8 | 13.0 | 4.6 | 27.9 | 38.4 | 35.5 |
| filtre | mcculloch | 48 | 2.4 | 3.0 | 2.8 | 9.9 | 4.2 | 13.1 | 36.5 | 33.7 |
| filtre | smoothing_spline | 48 | 1.8 | 2.6 | 23.5 | 9.0 | 4.0 | 11.7 | 37.4 | 4.7 |
| filtre | smith_wilson | 48 | 0.0 | 10.5 | 7169.7 | 12.6 | 4.4 | 15.7 | 218.8 | 19.9 |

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
| 1M | 2.8 | 56.4 | 56.4 | 56.4 | 56.4 | 24.2 | 38.4 | 36.5 | 37.4 | 218.8 |
| 3M | 2.9 | 41.5 | 41.5 | 41.5 | 41.5 | 13.2 | 26.2 | 24.5 | 25.2 | 182.3 |
| 6M | 3.1 | 21.3 | 21.3 | 21.3 | 21.3 | -1.2 | 10.1 | 8.7 | 9.1 | 99.7 |
| 9M | 3.2 | 12.2 | 12.2 | 12.2 | 12.2 | -4.6 | 5.1 | 3.9 | 4.2 | 51.3 |
| 1Y | 3.3 | 1.8 | 1.8 | 1.8 | 1.8 | -9.4 | -1.2 | -2.1 | -2.0 | 12.6 |
| 2Y | 3.5 | -0.6 | -0.6 | -0.7 | -0.6 | -3.7 | -0.2 | -0.7 | -0.7 | -0.5 |
| 3Y | 3.6 | -1.9 | -1.9 | -2.1 | -2.2 | -1.5 | -1.3 | -1.5 | -1.4 | -2.0 |
| 4Y | 3.8 | -1.8 | -1.8 | -1.8 | -1.9 | 0.5 | -1.4 | -1.5 | -1.4 | -1.7 |
| 5Y | 3.9 | -2.6 | -2.6 | -2.5 | -2.8 | 2.1 | -1.0 | -0.9 | -1.8 | -2.5 |
| 6Y | 4.1 | -2.8 | -2.7 | -3.6 | -3.2 | 0.8 | -2.8 | -2.2 | -1.7 | -3.5 |
| 7Y | 4.2 | -1.6 | -1.6 | -1.6 | -1.6 | -0.4 | -4.0 | -2.8 | -2.4 | -1.5 |
| 8Y | 4.3 | -2.3 | -2.3 | -2.2 | -2.3 | -1.0 | -4.2 | -2.7 | -2.4 | -2.2 |
| 9Y | 4.4 | -2.0 | -2.0 | -1.9 | -2.0 | -1.5 | -4.1 | -2.7 | -2.1 | -1.9 |
| 10Y | 4.5 | -2.2 | -2.2 | -2.0 | -2.2 | -2.8 | -4.8 | -3.8 | -4.2 | -2.0 |
| 15Y | 4.9 | -7.0 | -6.9 | -5.9 | -6.2 | -8.3 | -6.3 | -9.9 | -9.0 | -6.0 |
| 20Y | 5.0 | -3.8 | -3.8 | -2.9 | -3.4 | -4.5 | -0.6 | -7.0 | -6.8 | -1.2 |
| 25Y | 5.0 | -5.5 | -5.1 | -19.2 | -7.3 | -2.9 | 0.8 | -2.1 | -4.0 | 5.1 |
| 30Y | 5.1 | -3.8 | -3.7 | -2.5 | -3.5 | -15.0 | -13.0 | -6.7 | -5.2 | -2.2 |
| 50Y | 4.3 | 33.6 | 33.4 | 33.2 | 34.0 | 45.0 | 35.5 | 33.7 | 4.7 | 19.9 |

## 4. Courbes

![zc](figures/02_courbes_zc.png)

![pair](figures/03_courbes_pair.png)

![fwd](figures/04_forwards.png)

## 5. Validation croisée

![loo](figures/07_validation_croisee.png)

## 6. Méthode recommandée sur les 5 dates : `smoothing_spline` (univers filtré)

| Date | N | Fit_RMSE_bp | ZC_1A_% | ZC_2A_% | ZC_5A_% | ZC_10A_% | ZC_20A_% | ZC_30A_% |
|---|---|---|---|---|---|---|---|---|
| 2026-12-04 | 48 | 1.826 | 3.290 | 3.458 | 3.925 | 4.582 | 5.109 | 5.367 |
| 2026-12-07 | 48 | 1.823 | 3.286 | 3.451 | 3.887 | 4.539 | 5.086 | 5.354 |
| 2026-12-08 | 46 | 1.355 | 3.256 | 3.430 | 3.862 | 4.512 | 5.055 | 5.361 |
| 2026-12-09 | 45 | 1.251 | 3.255 | 3.454 | 3.894 | 4.544 | 5.101 | 5.397 |
| 2026-12-10 | 48 | 1.671 | 3.261 | 3.448 | 3.874 | 4.518 | 5.121 | 5.403 |

OAT exclues par le filtre selon la date : 04/12 : 4; 07/12 : 4; 08/12 : 6; 09/12 : 7; 10/12 : 4

![historique](figures/08_historique.png)
