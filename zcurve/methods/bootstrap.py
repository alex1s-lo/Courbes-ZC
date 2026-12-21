"""Famille 1 — BOOTSTRAP (ajustement exact, interpolation entre nœuds).

Principe : un nœud de courbe par obligation, placé à sa date d'échéance. On cherche les
taux zéro-coupon aux nœuds tels que **chaque obligation soit repricée exactement**. Entre
les nœuds, la courbe est obtenue par une règle d'interpolation ; c'est cette règle qui
différencie les variantes :

* ``linear``      : interpolation linéaire des taux zéro (continus) ;
* ``flat_forward``: interpolation linéaire de log(DF) => forwards constants par morceaux ;
* ``cubic``       : spline cubique naturelle sur les taux zéro ;
* ``pchip``       : interpolation cubique monotone (Fritsch–Carlson) sur les taux zéro.

Avant le premier nœud et après le dernier, le taux zéro est extrapolé plat.

Pour les interpolations locales (linear, flat_forward) on pourrait résoudre nœud par nœud
(bootstrap séquentiel classique) ; pour rester générique on résout le système complet
F(z) = 0 (n équations, n inconnues) par Newton (``scipy.optimize.root``), ce qui donne le
même résultat et fonctionne aussi pour les interpolations non locales (cubic).
"""
from __future__ import annotations

import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator
from scipy.optimize import root

from ..curve import ZeroCurve
from ..fitting import FitResult
from ..market import BondMarket

INTERPOLATIONS = ("linear", "flat_forward", "cubic", "pchip")


class NodeCurve(ZeroCurve):
    """Courbe définie par des taux zéro continus en des nœuds + une interpolation."""

    def __init__(self, nodes, zeros, interp="linear", name="bootstrap"):
        self.nodes = np.asarray(nodes, float)
        self.zeros = np.asarray(zeros, float)
        self.interp = interp
        self.name = name
        if interp == "cubic":
            self._f = CubicSpline(self.nodes, self.zeros, bc_type="natural")
        elif interp == "pchip":
            self._f = PchipInterpolator(self.nodes, self.zeros)
        elif interp not in ("linear", "flat_forward"):
            raise ValueError(f"interpolation inconnue : {interp}")

    def zero_cont(self, t):
        t = np.asarray(t, float)
        tc = np.clip(t, self.nodes[0], self.nodes[-1])
        if self.interp == "linear":
            return np.interp(tc, self.nodes, self.zeros)
        if self.interp == "flat_forward":
            # log DF linéaire entre nœuds ; plat en taux en dehors
            logdf = np.interp(tc, self.nodes, -self.zeros * self.nodes)
            return -logdf / np.maximum(tc, 1e-12)
        return self._f(tc)

    def df(self, t):
        t = np.asarray(t, float)
        return np.exp(-self.zero_cont(t) * t)


def fit(market: BondMarket, interp: str = "linear", **_) -> FitResult:
    nodes = market.maturities
    z0 = np.log1p(market.ytm)  # point de départ : rendements actuariels

    def F(z):
        c = NodeCurve(nodes, z, interp)
        return (c.price(market) - market.dirty) / market.dirty

    sol = root(F, z0, method="hybr", options={"xtol": 1e-13})
    if not sol.success or np.max(np.abs(F(sol.x))) > 1e-9:
        sol = root(F, z0, method="lm", options={"xtol": 1e-14, "ftol": 1e-14})
    curve = NodeCurve(nodes, sol.x, interp, name=f"bootstrap_{interp}")
    return FitResult(curve.name, curve, market,
                     params={"interpolation": interp, "n_noeuds": len(nodes)},
                     info={"converge": bool(sol.success), "max_err_prix": float(np.max(np.abs(F(sol.x))))})
