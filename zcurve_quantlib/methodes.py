"""Méthodes de courbe disponibles nativement dans QuantLib, et leur calibration optimisée.

Famille BOOTSTRAP — ``ql.Piecewise*`` sur des ``BondHelper`` (une OAT = un pilier, ajustement exact) :
    ql_bootstrap_linear_zero      PiecewiseLinearZero            (≈ bootstrap_linear maison)
    ql_bootstrap_flat_forward     PiecewiseLogLinearDiscount     (≈ bootstrap_flat_forward)
    ql_bootstrap_natural_cubic    GlobalPiecewiseNaturalCubicZero (≈ bootstrap_cubic)
    ql_bootstrap_monotone_cubic   GlobalPiecewiseMonotonicParabolicCubicZero (cubique monotone, ≈ PCHIP)
    ql_bootstrap_kruger           PiecewiseCubicZero             (cubique « contrainte » de Kruger, sans dépassement)
    (Hagan-West, GlobalPiecewiseConvexMonotoneZero, a été testée puis écartée : le bootstrap itératif
     échoue, le bootstrap global converge mais produit une courbe aberrante — ZC négatif à 3 mois,
     ~7 % à 20 ans — car l'interpolation convexe-monotone n'est pas adaptée à des piliers de titres
     couponnés très rapprochés. Voir ``rapport.bootstrap_iteratif_vs_global``.)

Famille AJUSTEMENT LISSÉ — ``ql.FittedBondDiscountCurve`` + une ``FittingMethod`` :
    ql_nelson_siegel              NelsonSiegelFitting
    ql_svensson                   SvenssonFitting
    ql_cubic_bsplines             CubicBSplinesFitting (spline sur la fonction d'actualisation, ≈ McCulloch)
    ql_exponential_splines        ExponentialSplinesFitting (Li-DeWetering-Lucas-Brenner-Shapiro / Vasicek-Fong)
    ql_svensson_spread_bsplines   SpreadFittingMethod : Svensson + correction B-spline multiplicative

Optimisations (``optimise=True``, défaut) par rapport à l'appel QuantLib « nu » (``optimise=False``) :
  1. **poids** ``1/(P·Dmod)`` passés à la FittingMethod -> on minimise des erreurs de rendement ;
  2. **Levenberg-Marquardt** (``ql.LevenbergMarquardt``) au lieu du simplexe par défaut pour NS/NSS ;
  3. **multi-départs** via l'argument ``guess`` de ``FittedBondDiscountCurve`` + bornes
     (``NonhomogeneousBoundaryConstraint``) qui interdisent les κ négatifs (exponentielles explosives) ;
  4. **solution exacte comme point de départ** pour les méthodes linéaires dans leurs coefficients
     (B-splines, splines exponentielles à κ fixé) : la base est évaluée par QuantLib lui-même
     (constructeur « paramètres » de ``FittedBondDiscountCurve``), on résout les moindres carrés
     pondérés en forme fermée, et le simplexe QuantLib ne fait plus que polir la solution ;
  5. bootstrap **global** (``GlobalBootstrap``) pour les interpolations non locales, là où le
     bootstrap itératif par défaut échoue ;
  6. réutilisation des objets (quotes/helpers) entre dates : patron observateur (voir ``marche.py``).
"""
from __future__ import annotations

import itertools
import time
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import QuantLib as ql

from .courbes import Courbe
from .marche import CALENDAR, CURVE_DC, SETTLEMENT_DAYS, QLMarket

ACCURACY, MAX_EVAL = 1e-10, 20000


@dataclass
class ResultatQL:
    method: str
    courbe: Courbe
    market: QLMarket
    idx: np.ndarray
    params: dict = field(default_factory=dict)
    info: dict = field(default_factory=dict)

    @property
    def yield_errors_bp(self) -> np.ndarray:
        return (self.market.model_yields(self.courbe.ts, self.idx) - self.market.ytm[self.idx]) * 1e4

    def summary(self) -> dict:
        e = self.yield_errors_bp
        return {"methode": self.method, "n_obligations": len(self.idx),
                "RMSE_bp": float(np.sqrt(np.mean(e ** 2))), "MAE_bp": float(np.mean(np.abs(e))),
                "Max_bp": float(np.max(np.abs(e)))}

    def bond_table(self) -> pd.DataFrame:
        df = self.market.to_frame().iloc[self.idx].reset_index(drop=True)
        e = self.yield_errors_bp
        df["YTM_modele_%"] = df["YTM_%"] + e / 100
        df["Ecart_bp"] = e
        return df


def _idx(market, idx):
    return np.arange(len(market)) if idx is None else np.asarray(idx)


# ============================================================================ BOOTSTRAP
# (classe QuantLib, bootstrap global ?) — les interpolations NON LOCALES (cubique naturelle, cubique
# monotone, convexe-monotone) font échouer le bootstrap itératif pilier par pilier (racine non encadrée
# quand deux OAT ont des échéances proches, ex. avril/mai 2055) : on utilise alors les classes
# ``GlobalPiecewise*`` de QuantLib, qui résolvent tous les piliers simultanément (``GlobalBootstrap``).
_PIECEWISE = {
    "ql_bootstrap_linear_zero": (ql.PiecewiseLinearZero, False),
    "ql_bootstrap_flat_forward": (ql.PiecewiseLogLinearDiscount, False),
    "ql_bootstrap_natural_cubic": (ql.GlobalPiecewiseNaturalCubicZero, True),
    "ql_bootstrap_monotone_cubic": (ql.GlobalPiecewiseMonotonicParabolicCubicZero, True),
    "ql_bootstrap_kruger": (ql.PiecewiseCubicZero, False),        # = Kruger dans QuantLib récent
}


def fit_bootstrap(name, market: QLMarket, idx=None, optimise=True, **_):
    idx = _idx(market, idx)
    cls, glob = _PIECEWISE[name]
    t0 = time.perf_counter()
    if glob:
        ts = cls(SETTLEMENT_DAYS, CALENDAR, market.helpers(idx), CURVE_DC, ql.GlobalBootstrap(1e-12))
    else:
        ts = cls(SETTLEMENT_DAYS, CALENDAR, market.helpers(idx), CURVE_DC)
    ts.enableExtrapolation()
    ts.discount(1.0)  # déclenche le calcul
    return ResultatQL(name, Courbe(ts, name), market, idx,
                      params={"classe": cls.__name__, "bootstrap": "global" if glob else "itératif"},
                      info={"temps_s": time.perf_counter() - t0})


# ============================================================================ AJUSTEMENTS
def _fitted(market, idx, method, guess=None, simplex_lambda=1.0):
    args = [SETTLEMENT_DAYS, CALENDAR, market.helpers(idx), CURVE_DC, method, ACCURACY, MAX_EVAL]
    if guess is not None:
        args += [ql.Array(list(map(float, guess))), simplex_lambda]
    ts = ql.FittedBondDiscountCurve(*args)
    ts.discount(1.0)
    return ts


def _cost(market, idx, ts) -> float:
    """Critère commun de sélection entre départs : RMSE des erreurs de prix pondérées (≈ bp)."""
    eng = ql.DiscountingBondEngine(ql.YieldTermStructureHandle(ts))
    e = []
    for i in idx:
        b = market.lines[i].pricer
        b.setPricingEngine(eng)
        e.append(b.dirtyPrice() - market.dirty[i])
    return float(np.sqrt(np.mean((np.array(e) * market.weights(idx) * 1e4) ** 2)))


def _multistart(market, idx, make_method, guesses, simplex_lambda=1.0):
    best = None
    for g in guesses:
        try:
            ts = _fitted(market, idx, make_method(), g, simplex_lambda)
            c = _cost(market, idx, ts)
        except RuntimeError:
            continue
        if not np.isfinite(c):
            continue
        if best is None or c < best[0]:
            best = (c, ts, g)
    if best is None:
        raise RuntimeError("aucun départ n'a convergé")
    return best


def _w(market, idx):
    return ql.Array(list(map(float, market.weights(idx))))


def _ns_guesses(market, idx, svensson):
    y = np.log1p(market.ytm[idx])
    b0, b1 = float(y[-5:].mean()), float(y[0] - y[-5:].mean())
    if svensson:  # paramètres QuantLib : [b0, b1, b2, κ1, b3, κ2], κ = 1/τ
        return [[b0, b1, 0.0, 1 / t1, 0.0, 1 / t2]
                for t1, t2 in itertools.product((0.5, 1, 2, 4, 8), (3, 6, 10, 15, 25)) if t2 > t1 + 1]
    return [[b0, b1, 0.0, 1 / t1] for t1 in (0.5, 1, 2, 3, 5, 8, 15)]


def fit_nelson_siegel(market, idx=None, optimise=True, warm=None, svensson=False, **_):
    idx = _idx(market, idx)
    name = "ql_svensson" if svensson else "ql_nelson_siegel"
    Fit = ql.SvenssonFitting if svensson else ql.NelsonSiegelFitting
    t0 = time.perf_counter()
    if not optimise:
        ts = _fitted(market, idx, Fit())
        cost, guess = _cost(market, idx, ts), None
    else:
        if svensson:
            lo, hi = [0.0, -0.3, -0.3, 1 / 30, -0.3, 1 / 60], [0.2, 0.3, 0.3, 20.0, 0.3, 20.0]
        else:
            lo, hi = [0.0, -0.3, -0.3, 1 / 30], [0.2, 0.3, 0.3, 20.0]
        cons = ql.NonhomogeneousBoundaryConstraint(ql.Array(lo), ql.Array(hi))
        make = lambda: Fit(_w(market, idx), ql.LevenbergMarquardt(), ql.Array(), 0.0, 1e10, cons)
        guesses = ([warm] if warm is not None else []) + _ns_guesses(market, idx, svensson)
        cost, ts, guess = _multistart(market, idx, make, guesses)
    sol = list(ts.fitResults().solution())
    keys = ["beta0", "beta1", "beta2", "kappa1", "beta3", "kappa2"][:len(sol)]
    return ResultatQL(name, Courbe(ts, name), market, idx, params=dict(zip(keys, sol)),
                      info={"temps_s": time.perf_counter() - t0, "cout": cost, "x": sol,
                            "iterations": ts.fitResults().numberOfIterations()})


def fit_svensson(market, idx=None, optimise=True, warm=None, **kw):
    return fit_nelson_siegel(market, idx, optimise, warm, svensson=True)


# ----------------------------------------------------- méthodes linéaires dans leurs coefficients
def _linear_solution(market, idx, method, n_params, extra_last=None):
    """Moindres carrés pondérés exacts pour une FittingMethod affine en ses paramètres.

    La base est évaluée par QuantLib : d(t; a) = d(t; 0) + Σ a_k [d(t; e_k) - d(t; 0)] grâce au
    constructeur ``FittedBondDiscountCurve(date, method, paramètres, maxDate, dc)``.
    ``extra_last`` : valeur fixée d'un dernier paramètre non linéaire (κ des splines exponentielles).
    """
    ref, maxd = market.settlement_ql, market.lines[idx[-1]].maturity + ql.Period(1, ql.Years)
    cfs = [market.cashflows(i) for i in idx]
    allt = np.unique(np.concatenate([c[0] for c in cfs]))
    pos = {t: j for j, t in enumerate(allt)}

    def disc(p):
        full = list(p) + ([extra_last] if extra_last is not None else [])
        c = ql.FittedBondDiscountCurve(ref, method, ql.Array(full), maxd, CURVE_DC)
        return np.array([c.discount(float(t), True) for t in allt])

    d0 = disc(np.zeros(n_params))
    Phi = np.column_stack([disc(np.eye(n_params)[k]) - d0 for k in range(n_params)])
    C = np.zeros((len(idx), len(allt)))
    for r, (t, a) in enumerate(cfs):
        for tt, aa in zip(t, a):
            C[r, pos[tt]] += aa
    w = market.weights(idx)
    X = (C @ Phi) * w[:, None]
    y = (market.dirty[idx] - C @ d0) * w
    a, *_ = np.linalg.lstsq(X, y, rcond=None)
    return a, float(np.sqrt(np.mean((X @ a - y) ** 2)) * 1e4)


def bspline_knots(market, idx, n_inner=None):
    mats = market.maturities[idx]
    # même règle que McCulloch (version maison) : ≈ √n paramètres
    n_inner = n_inner or max(2, int(round(np.sqrt(len(idx)))) - 2)
    inner = list(np.quantile(mats, np.linspace(0, 1, n_inner + 2)[1:-1]))
    t_max = float(mats.max()) + 0.5
    # 3 nœuds de part et d'autre de [0, t_max] : la base forme alors une partition de l'unité sur tout
    # le domaine des données (sans eux, le DF est mal représenté aux deux extrémités).
    return [-30.0, -20.0, -10.0, 0.0] + inner + [t_max, t_max + 10, t_max + 20, t_max + 30]


def fit_cubic_bsplines(market, idx=None, optimise=True, **_):
    idx = _idx(market, idx)
    knots = bspline_knots(market, idx)
    n = len(knots) - 4 - 1
    t0 = time.perf_counter()
    if not optimise:
        ts = _fitted(market, idx, ql.CubicBSplinesFitting(knots, True), [1.0] * n)
    else:
        a, _ = _linear_solution(market, idx, ql.CubicBSplinesFitting(knots, True, _w(market, idx)), n)
        ts = _fitted(market, idx, ql.CubicBSplinesFitting(knots, True, _w(market, idx)), a, 1e-4)
    tx = float(market.maturities[idx].max())
    return ResultatQL("ql_cubic_bsplines", Courbe(ts, "ql_cubic_bsplines", tx), market, idx,
                      params={"noeuds": [round(k, 2) for k in knots]},
                      info={"temps_s": time.perf_counter() - t0, "cout": _cost(market, idx, ts),
                            "iterations": ts.fitResults().numberOfIterations()})


def fit_exponential_splines(market, idx=None, optimise=True, **_):
    idx = _idx(market, idx)
    n_coef = 9  # QuantLib : 9 coefficients, dont 1 déduit de d(0)=1 => 8 libres + κ
    t0 = time.perf_counter()
    if not optimise:
        ts = _fitted(market, idx, ql.ExponentialSplinesFitting(True), [0.1] * n_coef)
        kappa = ts.fitResults().solution()[n_coef - 1]
    else:
        w = _w(market, idx)
        best = None
        for k in (0.03, 0.05, 0.08, 0.1, 0.15, 0.2, 0.3):  # κ fixé : problème linéaire, résolu exactement
            a, c = _linear_solution(market, idx, ql.ExponentialSplinesFitting(True, w), n_coef - 1, extra_last=k)
            if best is None or c < best[0]:
                best = (c, a, k)
        _, a, kappa = best
        # polissage par QuantLib, κ libre, à partir de la meilleure solution exacte
        ts = _fitted(market, idx, ql.ExponentialSplinesFitting(True, w), list(a) + [kappa], 1e-4)
        kappa = ts.fitResults().solution()[n_coef - 1]
    return ResultatQL("ql_exponential_splines", Courbe(ts, "ql_exponential_splines"), market, idx,
                      params={"kappa": float(kappa)},
                      info={"temps_s": time.perf_counter() - t0, "cout": _cost(market, idx, ts),
                            "iterations": ts.fitResults().numberOfIterations()})


def fit_svensson_spread(market, idx=None, optimise=True, **_):
    """Svensson (calibré comme ci-dessus) puis correction multiplicative B-spline sur le DF :
    d(t) = d_Svensson(t) × d_spread(t), via ``ql.SpreadFittingMethod``. Le Svensson capte la forme
    générale, la spline (peu de nœuds) corrige ce qu'il ne sait pas décrire (bosse 30 ans, chute après 40 ans)."""
    idx = _idx(market, idx)
    t0 = time.perf_counter()
    base = fit_svensson(market, idx, optimise=optimise)
    h = ql.YieldTermStructureHandle(base.courbe.ts)
    knots = bspline_knots(market, idx, n_inner=4)
    n = len(knots) - 5
    inner = lambda: ql.CubicBSplinesFitting(knots, True, _w(market, idx) if optimise else ql.Array())
    make = lambda: ql.SpreadFittingMethod(inner(), h)
    if optimise:
        a, _ = _linear_solution_spread(market, idx, knots, base.courbe.ts)
        ts = _fitted(market, idx, make(), a, 1e-4)
    else:
        ts = _fitted(market, idx, make(), [1.0] * n)
    tx = float(market.maturities[idx].max())
    return ResultatQL("ql_svensson_spread_bsplines", Courbe(ts, "ql_svensson_spread_bsplines", tx), market, idx,
                      params={**base.params, "noeuds_spread": [round(k, 2) for k in knots]},
                      info={"temps_s": time.perf_counter() - t0, "cout": _cost(market, idx, ts),
                            "iterations": ts.fitResults().numberOfIterations()})


def _linear_solution_spread(market, idx, knots, base_ts):
    """Spread multiplicatif : d = d_base · d_spline(a) reste affine en a -> même résolution exacte."""
    n = len(knots) - 5
    ref, maxd = market.settlement_ql, market.lines[idx[-1]].maturity + ql.Period(1, ql.Years)
    cfs = [market.cashflows(i) for i in idx]
    allt = np.unique(np.concatenate([c[0] for c in cfs]))
    pos = {t: j for j, t in enumerate(allt)}
    db = np.array([base_ts.discount(float(t), True) for t in allt])
    meth = ql.CubicBSplinesFitting(knots, True)

    def disc(p):
        c = ql.FittedBondDiscountCurve(ref, meth, ql.Array(list(p)), maxd, CURVE_DC)
        return np.array([c.discount(float(t), True) for t in allt]) * db

    d0 = disc(np.zeros(n))
    Phi = np.column_stack([disc(np.eye(n)[k]) - d0 for k in range(n)])
    C = np.zeros((len(idx), len(allt)))
    for r, (t, a) in enumerate(cfs):
        for tt, aa in zip(t, a):
            C[r, pos[tt]] += aa
    w = market.weights(idx)
    X, y = (C @ Phi) * w[:, None], (market.dirty[idx] - C @ d0) * w
    a, *_ = np.linalg.lstsq(X, y, rcond=None)
    return a, None


# ============================================================================ REGISTRE
METHODES = {
    "ql_bootstrap_linear_zero": ("Bootstrap", lambda m, **k: fit_bootstrap("ql_bootstrap_linear_zero", m, **k),
                                 "PiecewiseLinearZero : taux zéro linéaires entre OAT"),
    "ql_bootstrap_flat_forward": ("Bootstrap", lambda m, **k: fit_bootstrap("ql_bootstrap_flat_forward", m, **k),
                                  "PiecewiseLogLinearDiscount : forwards constants par morceaux"),
    "ql_bootstrap_natural_cubic": ("Bootstrap", lambda m, **k: fit_bootstrap("ql_bootstrap_natural_cubic", m, **k),
                                   "GlobalPiecewiseNaturalCubicZero : spline cubique naturelle (bootstrap global)"),
    "ql_bootstrap_monotone_cubic": ("Bootstrap", lambda m, **k: fit_bootstrap("ql_bootstrap_monotone_cubic", m, **k),
                                    "GlobalPiecewiseMonotonicParabolicCubicZero : cubique monotone (bootstrap global)"),
    "ql_bootstrap_kruger": ("Bootstrap", lambda m, **k: fit_bootstrap("ql_bootstrap_kruger", m, **k),
                            "PiecewiseCubicZero : cubique contrainte de Kruger"),
    "ql_nelson_siegel": ("Paramétrique", fit_nelson_siegel, "NelsonSiegelFitting"),
    "ql_svensson": ("Paramétrique", fit_svensson, "SvenssonFitting"),
    "ql_cubic_bsplines": ("Spline", fit_cubic_bsplines, "CubicBSplinesFitting (spline sur le DF, type McCulloch)"),
    "ql_exponential_splines": ("Spline", fit_exponential_splines,
                               "ExponentialSplinesFitting (splines exponentielles, Li et al. 2001)"),
    "ql_svensson_spread_bsplines": ("Hybride", fit_svensson_spread,
                                    "SpreadFittingMethod : Svensson × correction B-spline"),
}


def fit(name, market, idx=None, **opts) -> ResultatQL:
    if name not in METHODES:
        raise KeyError(f"Méthode inconnue '{name}'. Disponibles : {', '.join(METHODES)}")
    return METHODES[name][1](market, idx=idx, **opts)
