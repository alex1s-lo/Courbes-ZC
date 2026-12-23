"""Enveloppe autour d'un ``ql.YieldTermStructure`` : grandeurs dérivées homogènes entre méthodes."""
from __future__ import annotations

import numpy as np
import pandas as pd
import QuantLib as ql

from .marche import CURVE_DC


class Courbe:
    def __init__(self, ts: ql.YieldTermStructure, name: str = "courbe", t_extrap: float | None = None):
        """``t_extrap`` : au-delà, taux zéro prolongé plat (utile pour les bases B-splines de QuantLib,
        qui s'annulent après le dernier nœud et donneraient un DF nul)."""
        self.ts = ts
        self.ts.enableExtrapolation()
        self.name = name
        self.t_extrap = t_extrap

    def _disc(self, x):
        if self.t_extrap is not None and x > self.t_extrap:
            return self.ts.discount(self.t_extrap, True) ** (x / self.t_extrap)
        try:
            return self.ts.discount(x, True)
        except RuntimeError:
            # certaines interpolations QuantLib (convexe-monotone) n'implémentent pas l'extrapolation :
            # repli sur un taux zéro plat au-delà du dernier pilier
            tm = self.ts.maxTime()
            if x <= tm:
                raise
            return self.ts.discount(tm) ** (x / tm)

    def df(self, t):
        t = np.atleast_1d(np.asarray(t, float))
        return np.array([self._disc(float(max(x, 0.0))) for x in t])

    def zero(self, t, comp="annual"):
        """ZC actuariel (ou continu) déduit du DF QuantLib, base ACT/365F."""
        t = np.maximum(np.atleast_1d(np.asarray(t, float)), 1e-4)
        rc = -np.log(self.df(t)) / t
        return np.expm1(rc) if comp == "annual" else rc

    def forward(self, t, h=1e-4):
        """Forward instantané continu (dérivée numérique de log DF)."""
        t = np.atleast_1d(np.asarray(t, float))
        t0, t1 = np.maximum(t - h, 1e-6), t + h
        return (np.log(self.df(t0)) - np.log(self.df(t1))) / (t1 - t0)

    def par(self, T, freq: int = 1):
        """Taux pair d'une obligation d'échéance T à coupon de fréquence ``freq``, en taux annuel
        équivalent (même définition que la version maison)."""
        T = np.atleast_1d(np.asarray(T, float))
        out = np.empty_like(T)
        p = 1.0 / freq
        for i, x in enumerate(T):
            if x <= p:
                out[i] = self.zero(x)[0]
                continue
            ts = x - p * np.arange(int(np.ceil(x / p - 1e-9)))[::-1]
            ts = ts[ts > 1e-9]
            c = (1 - self.df(x)[0]) / (self.df(ts).sum() * p - (p - ts[0]))
            out[i] = c if freq == 1 else (1 + c / freq) ** freq - 1
        return out

    def table(self, tenors=None):
        if tenors is None:
            tenors = np.array([0.25, 0.5, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 15, 20, 25, 30, 40, 50])
        tenors = np.asarray(tenors, float)
        return pd.DataFrame({"T": tenors, "DF": self.df(tenors), "ZC_%": self.zero(tenors) * 100,
                             "ZC_cont_%": self.zero(tenors, "cont") * 100,
                             "Forward_inst_%": self.forward(tenors) * 100, "Pair_%": self.par(tenors) * 100})

    @staticmethod
    def time(d0, d1):
        return CURVE_DC.yearFraction(d0, d1)
