# Résultats multi-pays (QuantLib) — 10 courbes d'État de la zone euro au 04/12/2026

> Fichier généré automatiquement par `python -m zcurve_quantlib europe` — ne pas éditer à la main.

Conventions déléguées à QuantLib (`ql.Schedule` annuel/semestriel, premier coupon court/long via `firstDate`, paiements `Following` pour IT/ES, `ActualActual(ISMA)`), titres jumeaux retirés, filtre `CubicBSplinesFitting` (z robuste > 3 et écart > 4 bp).

## 1. Contrôle des conventions

| Pays | N_titres | Frequence | Echeanciers | Jumeaux_retires | Ecart_couru_max |
|---|---|---|---|---|---|
| FR | 52 | 1 | regulier 52 | 0 | 4.932e-06 |
| DE | 58 | 1 | regulier 47, long 11 | 8 | 4.795e-06 |
| IT | 94 | 2 | regulier 93, court 1 | 0 | 5e-06 |
| ES | 53 | 1 | regulier 51, court 2 | 0 | 4.795e-06 |
| PT | 20 | 1 | regulier 19, long 1 | 0 | 4.932e-06 |
| AT | 32 | 1 | regulier 30, long 2 | 0 | 4.795e-06 |
| BE | 35 | 1 | regulier 35 | 0 | 4.795e-06 |
| FI | 26 | 1 | regulier 25, court 1 | 0 | 4.521e-06 |
| IE | 17 | 1 | regulier 17 | 0 | 4.932e-06 |
| NL | 24 | 1 | regulier 23, court 1 | 0 | 4.795e-06 |

## 2. Classement des méthodes (univers filtré, 10 pays)

Critère : erreur hors échantillon moyenne ; méthodes exploitables = rugosité médiane < 100.

| Methode | Famille | Pays_calibres | LOO_moyen_bp | LOO_pire_pays_bp | Rugosite_mediane | Coeur_rmse_moyen_bp | Coeur_max_moyen_bp | Pays_coeur_max_<10bp | Exploitable |
|---|---|---|---|---|---|---|---|---|---|
| ql_svensson_spread_bsplines | Hybride | 10 | 2.72 | 4.60 | 3.45 | 3.92 | 7.91 | 7 | oui |
| ql_bootstrap_linear_zero | Bootstrap | 10 | 2.83 | 5.70 | 4328.67 | 3.68 | 7.39 | 8 | non (forwards en dents de scie) |
| ql_exponential_splines | Spline | 10 | 2.86 | 5.57 | 3.25 | 3.72 | 7.17 | 9 | oui |
| ql_bootstrap_kruger | Bootstrap | 10 | 2.90 | 6.61 | 2387.58 | 3.76 | 7.71 | 8 | non (forwards en dents de scie) |
| ql_cubic_bsplines | Spline | 10 | 3.03 | 7.05 | 3.25 | 4.02 | 8.13 | 7 | oui |
| ql_bootstrap_flat_forward | Bootstrap | 10 | 3.29 | 6.36 | 4358.12 | 3.62 | 7.19 | 8 | non (forwards en dents de scie) |
| ql_bootstrap_monotone_cubic | Bootstrap | 10 | 3.37 | 8.82 | 1739.58 | 3.79 | 7.76 | 8 | non (forwards en dents de scie) |
| ql_nelson_siegel | Paramétrique | 10 | 4.07 | 5.58 | 2.49 | 5.98 | 11.94 | 4 | oui |
| ql_bootstrap_natural_cubic | Bootstrap | 10 | 4.15 | 11.21 | 987.18 | 4.34 | 9.76 | 7 | non (forwards en dents de scie) |
| ql_svensson | Paramétrique | 10 | 4.26 | 5.31 | 1.05 | 5.58 | 10.70 | 6 | oui |

**Méthode retenue : `ql_svensson_spread_bsplines`.**

![méthodes](figures/02_methodes_pays.png)


## 3. Écarts à la référence de la méthode retenue

| Pays | N | Fit_RMSE_bp | LOO_RMSE_bp | Coeur_max_bp | Coeur_rmse_bp | Court_max_bp | Long_max_bp |
|---|---|---|---|---|---|---|---|
| FR | 46 | 2.3 | 3.0 | 10.9 | 4.1 | 34.7 | 34.4 |
| DE | 58 | 1.7 | 2.1 | 5.5 | 2.5 | 44.2 | 3.3 |
| IT | 94 | 3.5 | 3.8 | 13.4 | 5.9 | 31.6 | 5.0 |
| ES | 52 | 2.2 | 2.7 | 5.9 | 3.3 | 37.7 | — |
| PT | 18 | 0.7 | 1.1 | 4.5 | 2.7 | 14.8 | 3.2 |
| AT | 28 | 1.7 | 2.2 | 7.8 | 4.4 | 17.3 | 23.8 |
| BE | 35 | 3.4 | 4.6 | 13.1 | 7.7 | 9.7 | 23.5 |
| FI | 26 | 1.6 | 2.7 | 4.9 | 2.2 | — | 5.0 |
| IE | 17 | 1.8 | 3.0 | 7.5 | 3.8 | — | 2.0 |
| NL | 24 | 1.2 | 2.0 | 5.5 | 2.5 | 24.8 | 1.2 |

![écarts](figures/01_ecarts_pays.png)


## 4. Titres exclus par le filtre

| Pays | ISIN | Coupon | Maturite_ans | Ecart_bp | z_robuste |
|---|---|---|---|---|---|
| FR | FR0013480613 | 0.75 | 25.48 | 13.20 | 6.70 |
| FR | FR0014004J31 | 0.75 | 26.48 | 15.40 | 8.80 |
| FR | FR0014002JM6 | 0.50 | 17.56 | 8.80 | 4.10 |
| FR | FR0013404969 | 1.50 | 23.48 | 8.00 | 4.40 |
| FR | FR0013515806 | 0.50 | 13.47 | 7.20 | 4.10 |
| FR | FR0013234333 | 1.75 | 12.55 | 6.20 | 3.40 |
| ES | ES0000012G00 | 1.00 | 23.91 | 8.30 | 3.70 |
| PT | PTOTECOE0037 | 1.00 | 25.36 | 6.20 | 5.10 |
| PT | PTOTEPOE0032 | 1.15 | 15.35 | 5.80 | 4.50 |
| AT | AT0000A1XML2 | 2.10 | 90.84 | -23.90 | -8.90 |
| AT | AT0000A2QQB6 | 0.70 | 44.39 | 11.70 | 4.20 |
| AT | AT0000A3V234 | 3.55 | 14.79 | -8.70 | -3.30 |
| AT | AT0000A0VRQ6 | 3.15 | 17.55 | -9.40 | -3.60 |