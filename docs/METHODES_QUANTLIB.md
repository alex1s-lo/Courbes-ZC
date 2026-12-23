# Version QuantLib — méthodes et optimisations

Paquet `zcurve_quantlib/`, **indépendant** de la version maison `zcurve/` (aucun import croisé).
Même données, même univers (complet / filtré), même protocole d'évaluation, pour que les résultats
soient directement comparables ([COMPARAISON_VERSIONS.md](COMPARAISON_VERSIONS.md)).

## Ce que QuantLib prend en charge

| Élément | Objet QuantLib |
|---|---|
| Échéancier des coupons | `ql.Schedule` annuel ou semestriel (BTP), généré à rebours depuis l'échéance ; premier coupon court (date de début) ou long (`firstDate`), choisi d'après le coupon couru publié |
| Paiements (IT, ES) | `paymentConvention = ql.Following` : jour ouvré TARGET suivant |
| Base des coupons / coupon couru | `ActualActual(ISMA)` — reproduit `AccruedInterest` du fichier à 5·10⁻⁶ près |
| Date de règlement | J+2 ouvrés calendrier `TARGET` (`FixedRateBond(settlementDays=2)`) — 14/12 pour la cotation du jeudi 10/12 |
| Rendement, duration | `ql.BondFunctions.bondYield`, `ql.BondFunctions.duration` |
| Prix de marché | un `SimpleQuote` par titre dans un `BondHelper` (Bunds verts jumeaux retirés) |
| Valorisation modèle | `DiscountingBondEngine` sur la courbe |
| Courbe | `YieldTermStructure` (base des temps ACT/365F, comme la version maison) |

Un point de convention : l'OAT `FR0014018OI0` (3,25 % févr. 2032) a été émise en mai 2026 mais court
un coupon depuis le 25/02/2026 ; l'échéancier démarre donc à l'anniversaire de coupon précédant la
première date de règlement (sinon QuantLib calcule un premier coupon court et un couru faux).

## 10 pays · `zcurve_quantlib/europe.py`

`uv run zcurve-ql europe` applique les 10 méthodes aux 10 pays de `Curve_1.xlsx`
([results_quantlib/europe/RESULTATS_EUROPE.md](../results_quantlib/europe/RESULTATS_EUROPE.md)). Rendements et
coupons courus du fichier reproduits dans chaque pays ; rendements identiques à ceux de la version maison à 0,01 bp
près. Meilleure méthode hors échantillon sur les 10 pays : `ql_svensson_spread_bsplines` (LOO moyen 2,72 bp),
suivie de près par `ql_exponential_splines` (2,86 bp, < 10 bp de la référence dans 9 pays sur 10). Le filtre
(`CubicBSplinesFitting` + seuil de 4 bp) écarte encore l'obligation centenaire autrichienne, faute de flexibilité
au très long terme.

## Méthodes (10)

| Identifiant | Classe QuantLib | Équivalent maison |
|---|---|---|
| `ql_bootstrap_linear_zero` | `PiecewiseLinearZero` | `bootstrap_linear` |
| `ql_bootstrap_flat_forward` | `PiecewiseLogLinearDiscount` | `bootstrap_flat_forward` |
| `ql_bootstrap_natural_cubic` | `GlobalPiecewiseNaturalCubicZero` | `bootstrap_cubic` |
| `ql_bootstrap_monotone_cubic` | `GlobalPiecewiseMonotonicParabolicCubicZero` | ≈ `bootstrap_pchip` |
| `ql_bootstrap_kruger` | `PiecewiseCubicZero` (Kruger) | — |
| `ql_nelson_siegel` | `FittedBondDiscountCurve` + `NelsonSiegelFitting` | `nelson_siegel` |
| `ql_svensson` | `FittedBondDiscountCurve` + `SvenssonFitting` | `svensson` |
| `ql_cubic_bsplines` | `FittedBondDiscountCurve` + `CubicBSplinesFitting` | `mcculloch` |
| `ql_exponential_splines` | `FittedBondDiscountCurve` + `ExponentialSplinesFitting` | — (Li et al. 2001) |
| `ql_svensson_spread_bsplines` | `SpreadFittingMethod` (Svensson × B-spline) | — (hybride) |

Absentes de QuantLib (donc seulement dans la version maison) : la spline de lissage pénalisée (VRP) et
Smith-Wilson. Testée puis écartée : `GlobalPiecewiseConvexMonotoneZero` (Hagan-West) — le bootstrap
itératif échoue et le bootstrap global produit une courbe aberrante (ZC entre 0,5 % et 8,8 % entre deux OAT).

## Optimisations rendues possibles par QuantLib

Comparées systématiquement à l'appel « nu » (`optimise=False`) dans `results_quantlib/RESULTATS.md` § 5.

1. **Poids en rendement** `1/(P·Dmod)` passés à la `FittingMethod` (par défaut QuantLib pondère en 1/D).
2. **Levenberg-Marquardt** (`ql.LevenbergMarquardt`) au lieu du simplexe pour NS/NSS : 25 à 60× moins
   d'itérations ; **multi-départs** via l'argument `guess` ; **bornes**
   (`ql.NonhomogeneousBoundaryConstraint`). Sans elles, QuantLib converge vers des paramètres absurdes
   (β0 ≈ −4 466 en décimal, κ < 0 : ZC à −4 % à 80 ans) qui « ajustent » mieux en échantillon mais sont inutilisables.
3. **Solution exacte comme point de départ** pour les méthodes linéaires dans leurs coefficients
   (B-splines, splines exponentielles à κ fixé, spread B-spline) : la base est évaluée *par QuantLib*
   (constructeur « paramètres » de `FittedBondDiscountCurve`), on résout les moindres carrés pondérés,
   puis le simplexe QuantLib ne fait que polir (temps divisé par 1,7 à 3,5 ; splines exponentielles 5,4 → 1,7 bp).
4. **Bootstrap global** (`GlobalBootstrap`) pour les interpolations non locales : le bootstrap itératif
   par défaut échoue (« root not bracketed » sur les OAT avril/mai 2055, d'échéances très proches).
5. **Patron observateur** : obligations, quotes et helpers construits une fois ; `QLMarket.set_date()`
   met à jour la date d'évaluation et les quotes et toutes les courbes se recalculent seules. Gratuit pour
   les bootstraps ; pour les courbes ajustées c'est plus lent qu'une reconstruction (QuantLib relance son
   simplexe générique), résultat mesuré et rapporté tel quel.

## Pièges QuantLib rencontrés (et corrigés)

* **Effet de bord de l'observateur** : attacher un moteur de valorisation (`setPricingEngine`) à une
  obligation contenue dans un `BondHelper` notifie toutes les courbes construites dessus, qui se
  recalibrent silencieusement. On valorise donc sur une **copie indépendante** de chaque obligation.
* **Base B-spline** : `CubicBSplinesFitting` exige 3 nœuds de chaque côté de [0, t_max] pour former une
  partition de l'unité ; sinon le DF est mal représenté aux extrémités (18 bp d'erreur au lieu de 4).
  Au-delà du dernier nœud la base s'annule (DF = 0) : on prolonge à taux zéro plat après la dernière OAT.
* **Convexe-monotone** : pas d'extrapolation implémentée (« derivative not implemented »).
