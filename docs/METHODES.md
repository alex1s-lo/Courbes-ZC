# Méthodes de construction de la courbe zéro-coupon

Toutes les méthodes partagent **le même socle** (`zcurve/market.py`, `zcurve/curve.py`, `zcurve/fitting.py`) :

| Élément | Convention |
|---|---|
| Instruments | OAT (pays `FR`) du fichier `EGB_Constits_AAMMJJ.csv` |
| Prix | dirty = `CleanPrice` + `AccruedInterest` |
| Flux | coupon annuel à la date anniversaire de l'échéance + 100 à l'échéance |
| Temps | ACT/365 fixe depuis la date de règlement (J+2) |
| Rendement actuariel | ICMA annuel (ACT/ACT) — reproduit `AnnualYield` du fichier à < 0,06 bp |
| Sortie | fonction d'actualisation `df(t)` ; d'où ZC actuariel, ZC continu, forwards, taux pair |
| Critère d'ajustement (méthodes lissantes) | Σ [(P_modèle − P_marché) / (P · D_mod)]² ≈ Σ (erreur de rendement)² |

Le critère pondéré par `1/(P·D_mod)` transforme les erreurs de prix en erreurs de **rendement** :
sans lui, les titres longs (très sensibles en prix) domineraient la calibration.

---

## Famille 1 — Bootstrap (ajustement exact) · `zcurve/methods/bootstrap.py`

Un nœud par OAT, à sa date d'échéance ; on résout les taux zéro aux nœuds pour que **chaque OAT soit repricée exactement** (système de n équations à n inconnues résolu par Newton). Seule change la règle d'interpolation entre nœuds :

| Identifiant | Interpolation |
|---|---|
| `bootstrap_linear` | linéaire sur les taux zéro continus |
| `bootstrap_flat_forward` | linéaire sur log(DF) ⇒ forwards constants par morceaux |
| `bootstrap_cubic` | spline cubique naturelle sur les taux zéro |
| `bootstrap_pchip` | cubique monotone (Fritsch-Carlson) |

✅ simple, transparent, aucune erreur de pricing.
❌ reporte tout le bruit de prix sur la courbe : forwards en dents de scie (rugosité 10³ à 10⁴ fois plus forte que les méthodes lissées), très sensible aux titres « anormaux » ; la spline cubique oscille entre nœuds rapprochés.

## Famille 2 — Paramétrique · `zcurve/methods/parametric.py`

* `nelson_siegel` : z(t) = β0 + β1·L(t/τ) + β2·[L(t/τ) − e^{−t/τ}], L(x) = (1−e^{−x})/x — 4 paramètres.
* `svensson` : NS + β3·[L(t/τ2) − e^{−t/τ2}] — 6 paramètres (méthode de la BCE et de nombreuses banques centrales).

Moindres carrés non linéaires multi-départs (grille de τ). Contraintes : β0 ≥ 0, |βi| ≤ 30 %, τ2 ≥ τ1 + 1 an.

✅ très lisse, paramètres interprétables (niveau, pente, courbure), extrapolation stable.
❌ trop rigide pour cette courbe : bosse vers 30 ans puis chute marquée au-delà de 40 ans (OAT 2066 et 2072). Erreurs de 10-20 bp sur le segment long ; paramètres souvent en butée.

## Famille 3 — Splines · `zcurve/methods/splines.py`

* `mcculloch` — **McCulloch (1975)** : la fonction d'actualisation est une spline cubique (B-splines), d(0)=1. Les prix sont *linéaires* dans les coefficients ⇒ moindres carrés pondérés en forme fermée. ≈ √n paramètres, nœuds aux quantiles des échéances.
* `smoothing_spline` — **spline de lissage pénalisée sur le forward** (Fisher-Nychka-Zervos 1995, variante « VRP » de Waggoner 1997, utilisée par la Fed et la Bank of England) : f(t) = Σ βk Bk(t) sur une base riche (≈ 25 B-splines), avec pénalité λ(t)∫f''² ; λ(t) faible avant 10 ans, forte au-delà et dans la zone sans donnée (< 1re échéance). **Le niveau de λ est choisi par validation croisée 5-fold** sur les OAT (jamais sur la référence).

✅ bon compromis ajustement/lissage, meilleure erreur hors échantillon.
❌ McCulloch peut onduler sur les zones peu denses ; la spline de lissage dépend d'un hyper-paramètre (d'où la CV).

## Famille 4 — Smith-Wilson · `zcurve/methods/smith_wilson.py`

Méthode réglementaire EIOPA (Solvabilité II) : P(t) = e^{−ωt} + Σ ζj Σi Cj,i W(t, ui), ω = ln(1+UFR), noyau de Wilson. Ajustement exact par système linéaire, forward convergeant vers l'UFR (3,30 %, α = 0,10 par défaut, paramétrables).

✅ ajustement exact + extrapolation encadrée vers un taux long « ultime ».
❌ conçue pour des swaps liquides jusqu'à 20 ans et un UFR proche du niveau de marché ; ici (taux ~5 %, UFR 3,3 %, flux de coupons nombreux) le noyau produit de fortes oscillations entre les OAT et une partie courte aberrante. Gardée comme contre-exemple instructif.

---

## Univers d'obligations · `zcurve/selection.py`

* `complet` : tous les titres du pays (52 OAT).
* `filtre` : exclusion **statistique** itérative, sans regarder la référence : un titre est retiré si son résidu à une spline de lissage (λ = 1) a un z-score robuste (médiane/MAD) > 3 **et** s'écarte de plus de 4 bp de la médiane. Les extrémités (plus courte et plus longue maturité) sont protégées : elles portent seules l'information sur leur segment. Au 04/12/2026, 4 OAT sont écartées, toutes à **coupon bas (0,5 % à 0,75 %)** : leur rendement est 5 à 15 bp sous celui des voisines (effet coupon/convexité, prime de rareté des titres anciens). Le seuil de 4 bp et la spline de lissage (au lieu de la spline de régression de McCulloch) viennent de l'analyse multi-pays : l'ancien filtre retirait 4 titres autrichiens dont l'obligation centenaire (écart dû au modèle, pas au titre), et un z-score seul signalait du bruit de 2 à 3 bp sur les marchés très propres (Allemagne, Finlande).

## Évaluation · `zcurve/evaluation.py`

1. **Ajustement en échantillon** : écart de rendement actuariel exact (YTM modèle − YTM marché).
2. **Validation croisée leave-one-out** : chaque OAT (hors extrémités) est retirée, la courbe recalibrée, l'erreur mesurée sur le titre retiré. C'est **le** critère qui départage un ajustement exact (qui « apprend » le bruit) d'un vrai modèle.
3. **Rugosité du forward** : RMS de f''(t) sur 1-30 ans (ou jusqu'au dernier titre s'il a moins de 30 ans).
4. **Comparaison à la référence** — voir la section dédiée du README : la référence étant une courbe de *rendements de titres*, on compare le **taux pair** du modèle (et, en complément, le ZC du modèle au ZC implicite de la référence), par zone (extrapolation < 1 an, cœur 1-30 ans, extrapolation 50 ans).
5. **Stabilité** sur les 5 dates disponibles.

La spline de lissage choisit λ par validation croisée en 5 blocs **entrelacés par maturité** (déterministe, chaque bloc couvre toute la courbe).

## Autres pays · `zcurve/europe.py`

Mêmes méthodes appliquées aux 10 pays de `Curve_1.xlsx` (FR, DE, IT, ES, PT, AT, BE, FI, IE, NL) : voir `results/europe/RESULTATS_EUROPE.md` et la section 10 de `docs/DOCUMENTATION.md`.
