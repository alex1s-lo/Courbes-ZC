"""Famille 2 — MODÈLES PARAMÉTRIQUES (Nelson–Siegel, Svensson).

Le taux zéro continu est une fonction explicite de quelques paramètres :

Nelson–Siegel (1987), 4 paramètres :
    z(t) = b0 + b1 * L(t/τ1) + b2 * [L(t/τ1) - exp(-t/τ1)],     L(x) = (1 - e^{-x}) / x

Svensson (1994), 6 paramètres — méthode utilisée par la BCE et de nombreuses banques centrales :
    z(t) = NS(t) + b3 * [L(t/τ2) - exp(-t/τ2)]

Interprétation : b0 = niveau long terme, b1 = pente (z(0) = b0 + b1), b2/b3 = bosses
dont la position est fixée par τ1/τ2.

Contraintes : b0 >= 0, |b1|,|b2|,|b3| <= 30 %, τ1 > 0 et τ2 = τ1 + Δτ avec Δτ >= 1 an (les deux bosses doivent
être distinctes, sinon b2 et b3 deviennent colinéaires et explosent en sens opposés).

Calibration : moindres carrés non linéaires sur les erreurs de prix pondérées en rendement
(cf. ``fitting.yield_weights``). Le problème est non convexe : on lance plusieurs
optimisations à partir d'une grille de (τ1, τ2) et on garde la meilleure.
"""
from __future__ import annotations

import itertools

import numpy as np
from scipy.optimize import least_squares

from ..curve import ZeroCurve
from ..fitting import FitResult, yield_weights
from ..market import BondMarket


def _L(x):
    x = np.maximum(x, 1e-10)
    return -np.expm1(-x) / x


class NelsonSiegelSvensson(ZeroCurve):
    def __init__(self, b0, b1, b2, tau1, b3=0.0, tau2=None, name="svensson"):
        self.b0, self.b1, self.b2, self.tau1 = b0, b1, b2, tau1
        self.b3, self.tau2 = b3, tau2
        self.name = name

    def zero_cont(self, t):
        t = np.asarray(t, float)
        x1 = t / self.tau1
        z = self.b0 + self.b1 * _L(x1) + self.b2 * (_L(x1) - np.exp(-x1))
        if self.tau2 is not None and self.b3 != 0.0:
            x2 = t / self.tau2
            z = z + self.b3 * (_L(x2) - np.exp(-x2))
        return z

    def df(self, t):
        t = np.asarray(t, float)
        return np.exp(-self.zero_cont(t) * t)

    @property
    def params(self):
        p = {"beta0": self.b0, "beta1": self.b1, "beta2": self.b2, "tau1": self.tau1}
        if self.tau2 is not None:
            p.update({"beta3": self.b3, "tau2": self.tau2})
        return p


def _make(p, svensson):
    if svensson:  # τ2 = τ1 + Δτ (Δτ > 0) : évite que les deux bosses se confondent
        return NelsonSiegelSvensson(p[0], p[1], p[2], p[3], p[4], p[3] + p[5])
    return NelsonSiegelSvensson(p[0], p[1], p[2], p[3], name="nelson_siegel")


def _fit(market: BondMarket, svensson: bool, tau1_grid, tau2_grid, warm_start=None):
    w = yield_weights(market)

    def resid(p):
        c = _make(p, svensson)
        return (c.price(market) - market.dirty) * w * 1e4  # en bp

    y = np.log1p(market.ytm)
    b0 = y[-5:].mean()
    b1 = y[0] - b0
    if svensson:
        lb = [0.0, -0.3, -0.3, 0.05, -0.3, 1.0]
        ub = [0.2, 0.3, 0.3, 30.0, 0.3, 60.0]
        starts = [[b0, b1, 0.0, t1, 0.0, t2 - t1] for t1, t2 in itertools.product(tau1_grid, tau2_grid) if t2 > t1 + 1.0]
    else:
        lb = [0.0, -0.3, -0.3, 0.05]
        ub = [0.2, 0.3, 0.3, 30.0]
        starts = [[b0, b1, 0.0, t1] for t1 in tau1_grid]
    if warm_start is not None:
        starts = [list(warm_start)] + starts
    best = None
    lb, ub = np.array(lb), np.array(ub)
    for s in starts:
        s = np.clip(s, lb + 1e-9, ub - 1e-9)
        r = least_squares(resid, s, bounds=(lb, ub), method="trf", x_scale="jac", max_nfev=4000)
        if best is None or r.cost < best.cost - 1e-12:
            best = r
    best.at_bound = [i for i, (x, l, u) in enumerate(zip(best.x, lb, ub)) if min(x - l, u - x) < 1e-6 * (u - l)]
    return best


def fit_nelson_siegel(market: BondMarket, tau1_grid=(0.5, 1, 2, 3, 5, 8), warm_start=None, **_) -> FitResult:
    r = _fit(market, False, tau1_grid, (), warm_start)
    c = _make(r.x, False)
    return FitResult("nelson_siegel", c, market, params=c.params, info={"cout": float(r.cost), "x": r.x, "parametres_en_butee": len(r.at_bound)})


def fit_svensson(market: BondMarket, tau1_grid=(0.5, 1, 2, 4), tau2_grid=(3, 6, 10, 15, 25),
                 warm_start=None, **_) -> FitResult:
    r = _fit(market, True, tau1_grid, tau2_grid, warm_start)
    c = _make(r.x, True)
    return FitResult("svensson", c, market, params=c.params,
                     info={"cout": float(r.cost), "x": r.x, "parametres_en_butee": len(r.at_bound)})
