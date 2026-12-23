# Résultats multi-pays — 10 courbes d'État de la zone euro au 04/12/2026

> Fichier généré automatiquement par `python -m zcurve europe` — ne pas éditer à la main.

Mêmes méthodes, même critère, même filtre que pour la France ; chaque pays est comparé à sa propre courbe benchmark (`Curve_1.xlsx`, chaînes `0#XXBMK=`).

## 1. Données et conventions

Chaque rendement et chaque coupon couru du fichier est recalculé à partir de l'échéancier reconstruit. Conventions ajoutées pour les nouveaux pays : coupons semestriels (BTP), premiers coupons courts ou longs (déduits du coupon couru publié), paiements ajustés au jour ouvré suivant (IT, ES), titres jumeaux retirés (Bunds verts).

| Pays | N_titres | Frequence | Maturite_min | Maturite_max | Premiers_coupons_irreguliers | Paiements_ajustes | Jumeaux_retires | Ecart_YTM_max_bp | Ecart_couru_max |
|---|---|---|---|---|---|---|---|---|---|
| FR | 52 | 1 | 1.22 | 45.5 | 0 | False | 0 | 0.0497 | 4.93e-06 |
| DE | 58 | 1 | 1.02 | 29.7 | 11 | False | 8 | 0.0464 | 4.79e-06 |
| IT | 94 | 2 | 1.15 | 45.3 | 1 | True | 0 | 0.0492 | 5e-06 |
| ES | 53 | 1 | 1.15 | 44.9 | 2 | True | 0 | 0.0633 | 4.79e-06 |
| PT | 20 | 1 | 1.86 | 27.5 | 1 | False | 0 | 0.0431 | 4.93e-06 |
| AT | 32 | 1 | 1.2 | 93.6 | 2 | False | 0 | 0.0497 | 4.79e-06 |
| BE | 35 | 1 | 1.3 | 44.6 | 0 | False | 0 | 0.0486 | 4.79e-06 |
| FI | 26 | 1 | 1.57 | 28.4 | 1 | False | 0 | 0.0457 | 4.52e-06 |
| IE | 17 | 1 | 1.44 | 28.9 | 0 | False | 0 | 0.0452 | 4.93e-06 |
| NL | 24 | 1 | 1.1 | 29.1 | 1 | False | 0 | 0.0491 | 4.79e-06 |

`Ecart_YTM_max_bp` : écart max entre notre rendement et celui du fichier. Pour la Finlande, la colonne `AnnualYield` contient en fait (1 + y/2)² − 1 et `SemiAnnualYield` le rendement annuel y : on compare donc à la colonne qui correspond.

**Prime verte des Bunds jumeaux** (rendement du titre vert − rendement du titre conventionnel de même coupon et même échéance) :

| ISIN_vert | Coupon | Echeance | Maturite_ans | Prime_verte_bp |
|---|---|---|---|---|
| DE000BU35025 | 2.10 | 2029-04-12 | 2.35 | -1.68 |
| DE0001030708 | 0.00 | 2030-08-15 | 3.69 | -0.56 |
| DE0001030732 | 0.00 | 2031-08-15 | 4.69 | -0.46 |
| DE000BU3Z005 | 2.30 | 2033-02-15 | 6.19 | -0.15 |
| DE000BU3Z047 | 2.50 | 2035-02-15 | 8.19 | -0.19 |
| DE000BU3F007 | 2.60 | 2041-05-15 | 14.44 | -1.04 |
| DE0001030724 | 0.00 | 2050-08-15 | 23.70 | -1.45 |
| DE0001030757 | 1.80 | 2053-08-15 | 26.70 | -0.92 |

Prime moyenne : **-0.8 bp**. Les titres verts sont retirés de la calibration : leurs flux sont identiques à ceux du titre conventionnel (un ajustement exact serait impossible) et leur écart de prix n'est pas une information de courbe.

## 2. La référence est une courbe de rendements de titres benchmark, dans les 10 pays

Pour chaque ténor, il existe un titre de maturité proche (± 1 an) dont le rendement de marché égale la référence à quelques dixièmes de bp près (médiane de |référence − rendement du titre| par pays : AT 0.7, BE 1.1, DE 0.3, ES 1.2, FI 0.5, FR 0.8, IE 0.7, IT 0.8, NL 1.0, PT 2.1 bp). Le diagnostic fait sur la France se généralise : la référence est la chaîne des rendements actuariels (annuels) des titres benchmark, cotés *bid*, pas une courbe zéro-coupon. Les BTP italiens sont cotés en rendement annuel comme les autres.

Conséquence nouvelle, visible seulement avec plusieurs pays : le titre benchmark d'un ténor n'a pas toujours la maturité du ténor (le « 2Y » belge est un titre de 2,9 ans, le « 4Y » allemand un titre de 3,2 ans, le « 1Y » autrichien un titre de 1,9 an). Là où la courbe est pentue, cela crée à lui seul plus de 10 bp d'écart au ténor nominal, quelle que soit la méthode.

## 3. Choix de la méthode sur 10 marchés

Critère principal : l'erreur **hors échantillon** (chaque titre retiré à tour de rôle) moyenne sur les 10 pays ; seules les méthodes aux forwards lisses (rugosité médiane < 100 bp/an²) sont jugées exploitables. La référence n'intervient pas dans ce choix.

| Methode | Famille | LOO_moyen_bp | LOO_pire_pays_bp | Rugosite_mediane | Coeur_rmse_moyen_bp | Coeur_max_moyen_bp | Pays_coeur_max_<10bp | Exploitable |
|---|---|---|---|---|---|---|---|---|
| smoothing_spline | Spline | 3.15 | 8.70 | 20.67 | 3.73 | 7.24 | 9 | oui |
| bootstrap_linear | Bootstrap | 3.49 | 7.87 | 3830.52 | 3.73 | 7.65 | 8 | non (forwards en dents de scie) |
| bootstrap_pchip | Bootstrap | 3.64 | 7.64 | 2327.58 | 3.82 | 8.01 | 8 | non (forwards en dents de scie) |
| bootstrap_flat_forward | Bootstrap | 3.68 | 8.05 | 3825.30 | 3.68 | 7.49 | 8 | non (forwards en dents de scie) |
| mcculloch | Spline | 3.81 | 11.20 | 3.48 | 4.16 | 8.23 | 8 | oui |
| svensson | Paramétrique | 4.09 | 8.20 | 1.74 | 4.13 | 8.72 | 7 | oui |
| nelson_siegel | Paramétrique | 4.79 | 8.52 | 2.11 | 5.45 | 11.33 | 3 | oui |
| bootstrap_cubic | Bootstrap | 4.89 | 11.22 | 1010.55 | 4.14 | 9.29 | 7 | non (forwards en dents de scie) |
| smith_wilson | Smith-Wilson | 8.29 | 41.88 | 958.54 | 5.74 | 15.45 | 7 | non (forwards en dents de scie) |

**Méthode retenue : `smoothing_spline`.**

![méthodes](figures/03_methodes_pays.png)

## 4. Écarts à la référence

Méthode `smoothing_spline`, univers filtré. `Coeur` = de 1 an au dernier titre ; `Court` = moins d'un an (extrapolé, aucun titre) ; `Long` = ténors au-delà du dernier titre (extrapolés).

| Pays | N | Fit_RMSE_bp | LOO_RMSE_bp | Coeur_max_bp | Coeur_rmse_bp | Court_max_bp | Long_max_bp |
|---|---|---|---|---|---|---|---|
| FR | 48 | 1.8 | 2.6 | 9.0 | 4.0 | 37.4 | 4.7 |
| DE | 58 | 1.1 | 1.5 | 5.8 | 2.5 | 34.6 | 1.3 |
| IT | 94 | 3.2 | 3.7 | 9.8 | 5.7 | 35.4 | 9.3 |
| ES | 50 | 1.1 | 1.7 | 7.7 | 3.6 | 32.0 | nan |
| PT | 19 | 1.6 | 3.2 | 6.6 | 3.0 | 13.0 | 5.4 |
| AT | 32 | 2.0 | 8.7 | 6.0 | 3.8 | 18.2 | 22.3 |
| BE | 35 | 2.7 | 4.0 | 14.3 | 7.7 | 16.9 | 12.1 |
| FI | 26 | 0.8 | 2.0 | 3.7 | 2.1 | nan | 3.0 |
| IE | 17 | 1.2 | 2.2 | 5.7 | 2.8 | nan | 1.9 |
| NL | 24 | 1.0 | 1.9 | 3.9 | 2.1 | 21.2 | 1.9 |

![écarts](figures/02_ecarts_pays.png)

**Décomposition.** En comparant la référence au rendement modèle *du titre benchmark lui-même* (même maturité, même coupon), l'écart au ténor nominal se sépare en erreur du modèle et effet de maturité/coupon du benchmark. L'identification du benchmark utilise la référence (titre voisin au rendement le plus proche) : c'est un diagnostic, pas un critère de calibration.

Sont écartés de cette décomposition les ténors dont l'identification n'est pas fiable (|référence − rendement du titre| > 2 bp) et ceux dont le benchmark est un titre exclu par le filtre :

| Pays | Tenors | Retenus | Ecart_nominal_max_bp | Ecart_titre_benchmark_max_bp | Ecart_titre_benchmark_rmse_bp |
|---|---|---|---|---|---|
| FR | 14 | 13 | 9.0 | 5.1 | 2.2 |
| DE | 14 | 14 | 5.8 | 3.7 | 1.4 |
| IT | 13 | 11 | 9.1 | 6.4 | 3.1 |
| ES | 14 | 13 | 7.7 | 2.1 | 1.4 |
| PT | 12 | 5 | 6.6 | 2.3 | 1.7 |
| AT | 15 | 12 | 5.3 | 2.7 | 1.4 |
| BE | 13 | 13 | 14.3 | 7.1 | 2.5 |
| FI | 9 | 8 | 3.7 | 3.0 | 1.5 |
| IE | 10 | 7 | 4.6 | 2.2 | 1.2 |
| NL | 13 | 11 | 3.9 | 2.3 | 1.4 |

Ténors écartés :

| Pays | Tenor | Benchmark | Coupon | Maturite_benchmark | Bid_vs_marche_bp | Exclu_par_filtre | Ecart_nominal_bp | Ecart_titre_benchmark_bp |
|---|---|---|---|---|---|---|---|---|
| FR | 25Y | FR0013480613 | 0.8 | 25.5 | 3.8 | True | -4.0 | 12.5 |
| IT | 15Y | IT0005694630 | 4.0 | 14.8 | 2.5 | False | -7.3 | -6.7 |
| IT | 20Y | IT0005162828 | 2.7 | 20.2 | 2.6 | False | -7.7 | -1.9 |
| ES | 20Y | ES0000012S30 | 4.2 | 20.6 | 2.3 | True | -7.7 | -7.5 |
| PT | 1Y | PTOTEVOE0018 | 2.1 | 1.9 | -2.1 | False | -3.0 | 2.0 |
| PT | 4Y | PTOTELOE0028 | 0.5 | 3.9 | 3.2 | False | -3.2 | -3.8 |
| PT | 5Y | PTOTEOOE0033 | 0.3 | 4.9 | 2.4 | False | -2.3 | -2.2 |
| PT | 6Y | PTOTEYOE0031 | 1.6 | 5.6 | 2.0 | False | 1.1 | -1.8 |
| PT | 8Y | PTOTESOE0021 | 2.9 | 7.9 | 3.1 | False | -2.8 | -3.1 |
| PT | 15Y | PTOTEPOE0032 | 1.1 | 15.3 | -2.6 | True | 3.4 | 12.2 |
| PT | 20Y | PTOTEEOE0019 | 3.9 | 19.5 | 4.2 | False | -6.6 | -6.3 |
| AT | 1Y | AT0000A2VB47 | 0.0 | 1.9 | -2.3 | False | -5.3 | -0.7 |
| AT | 15Y | AT0000A3V234 | 3.5 | 14.8 | -3.5 | False | -0.1 | -0.4 |
| AT | 60Y | AT0000A1PEF7 | 1.5 | 59.9 | 4.4 | False | 2.5 | -1.3 |
| FI | 20Y | FI4000242870 | 1.4 | 20.4 | -2.7 | False | -2.4 | 3.1 |
| IE | 1Y | IE00BDHDPR44 | 0.9 | 1.4 | -7.2 | False | 4.6 | 7.7 |
| IE | 2Y | IE00BDHDPR44 | 0.9 | 1.4 | 2.7 | False | 0.3 | -2.3 |
| IE | 3Y | IE00BJ38CR43 | 2.4 | 3.4 | 3.4 | False | -3.3 | -3.3 |
| NL | 2Y | NL0015000LS8 | 0.0 | 2.1 | 2.7 | False | -3.9 | -2.8 |
| NL | 15Y | NL0009446418 | 3.8 | 15.1 | -4.0 | False | 3.0 | 3.3 |

Quand le benchmark est un titre exclu par le filtre (OAT 0,75 % 2052, OT portugaise 1,15 % 2042…), la référence contient la prime propre à ce titre (coupon bas, convexité, rareté) que la courbe écarte délibérément : l'écart au ténor y est structurel, pas une erreur de courbe.


![décomposition](figures/04_decomposition_benchmark.png)

La règle de sélection des benchmarks n'est pas reconstituable sans la référence : choisir l'émission la plus récente proche du ténor (date de première émission du fichier) ne retrouve le benchmark que dans un cas sur deux environ, moins bien que la maturité la plus proche. La comparaison officielle reste donc celle au ténor nominal.

## 5. Courbes

![courbes](figures/01_courbes_pays.png)

**Titres exclus par le filtre** (z robuste > 3 et écart > 4 bp aux résidus d'une spline de lissage) :

| Pays | ISIN | Coupon | Maturite_ans | Ecart_bp | z_robuste |
|---|---|---|---|---|---|
| FR | FR0014002JM6 | 0.50 | 17.56 | 10.70 | 6.20 |
| FR | FR0014004J31 | 0.75 | 26.48 | 8.10 | 4.00 |
| FR | FR0013480613 | 0.75 | 25.48 | 8.90 | 6.00 |
| FR | FR0013515806 | 0.50 | 13.47 | 5.40 | 3.20 |
| ES | ES0000012J07 | 1.00 | 15.65 | 4.90 | 3.30 |
| ES | ES0000012G42 | 1.20 | 13.91 | 5.40 | 4.50 |
| ES | ES0000012S30 | 4.25 | 20.65 | -4.00 | -4.20 |
| PT | PTOTEPOE0032 | 1.15 | 15.35 | 4.20 | 4.40 |

## 6. Spreads contre l'Allemagne

| Pays | 2A_bp | 5A_bp | 10A_bp | 20A_bp | 30A_bp |
|---|---|---|---|---|---|
| FR | 44 | 88 | 133 | 146 | 168 |
| IT | 30 | 67 | 101 | 113 | 131 |
| ES | 10 | 27 | 54 | 63 | 83 |
| PT | -0 | 18 | 44 | 52 | 53 |
| AT | 7 | 21 | 29 | 28 | 29 |
| BE | 27 | 69 | 104 | 124 | 143 |
| FI | 8 | 27 | 39 | 41 | 59 |
| IE | -1 | 1 | 13 | 6 | 17 |
| NL | 3 | 6 | 9 | 2 | -5 |

![spreads](figures/05_spreads_bund.png)

## 7. Stabilité sur les 5 dates

Erreur d'ajustement (RMSE, bp) de la méthode retenue, univers filtré, chaque jour :

| Pays | 04/12 | 07/12 | 08/12 | 09/12 | 10/12 |
|---|---|---|---|---|---|
| FR | 1.83 | 1.82 | 1.35 | 1.25 | 1.67 |
| DE | 1.09 | 1.09 | 1.10 | 1.09 | 1.10 |
| IT | 3.17 | 2.88 | 2.87 | 2.91 | 2.94 |
| ES | 1.08 | 1.12 | 1.64 | 1.11 | 1.13 |
| PT | 1.56 | 1.86 | 1.89 | 1.84 | 1.84 |
| AT | 2.03 | 1.64 | 1.59 | 1.64 | 1.36 |
| BE | 2.67 | 1.97 | 1.98 | 2.00 | 2.22 |
| FI | 0.82 | 0.90 | 0.91 | 0.89 | 0.91 |
| IE | 1.21 | 1.28 | 1.22 | 1.16 | 1.14 |
| NL | 1.02 | 1.02 | 1.03 | 1.08 | 1.06 |

Variation quotidienne moyenne du ZC 10 ans (bp) : FR 3.2, DE 2.6, IT 2.1, ES 1.8, PT 1.9, AT 2.8, BE 4.3, FI 2.7, IE 2.6, NL 2.4.
