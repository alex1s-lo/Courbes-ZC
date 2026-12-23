"""Objet courbe commun à toutes les méthodes.

Chaque méthode produit une sous-classe de :class:`ZeroCurve` qui n'a qu'une chose à fournir :
le facteur d'actualisation ``df(t)``. Tout le reste (taux zéro-coupon, forwards, taux pair)
est déduit ici, de la même façon pour toutes les méthodes, ce qui garantit des comparaisons
homogènes.
"""
from __future__ import annotations

import numpy as np


class ZeroCurve:
    name: str = "courbe"

    # --- à implémenter -------------------------------------------------------------
    def df(self, t):
        raise NotImplementedError

    # --- grandeurs dérivées ----------------------------------------------------------
    def zero(self, t, comp: str = "annual"):
        """Taux zéro-coupon (décimal). ``comp`` : 'annual' (actuariel, défaut) ou 'cont'."""
        t = np.asarray(t, dtype=float)
        ts = np.maximum(t, 1e-6)
        d = self.df(ts)
        r_cont = -np.log(d) / ts
        if comp == "cont":
            return r_cont
        if comp == "annual":
            return np.expm1(r_cont)
        raise ValueError(comp)

    def forward(self, t, h: float = 1e-4):
        """Taux forward instantané (continu, décimal)."""
        t = np.asarray(t, dtype=float)
        t0 = np.maximum(t - h, 1e-6)
        t1 = t + h
        return (np.log(self.df(t0)) - np.log(self.df(t1))) / (t1 - t0)

    def forward_rate(self, t1, t2):
        """Taux forward actuariel entre t1 et t2."""
        return (self.df(np.asarray(t1)) / self.df(np.asarray(t2))) ** (1 / (np.asarray(t2) - np.asarray(t1))) - 1

    def par(self, T, freq: int = 1):
        """Taux de rendement pair d'une obligation fictive d'échéance T, coupon de fréquence
        ``freq`` (1 = annuel, 2 = semestriel), exprimé en taux **annuel** équivalent.

        Coupons c/f aux dates T, T-1/f, T-2/f, ... > 0 ; le premier coupon peut être brisé :
        règlement aujourd'hui avec coupon couru c·(1/f - t_1), i.e. le c tel que
        prix dirty = 1 + c·(1/f - t_1)  ⇔  c = (1 - DF(T)) / (Σ DF(t_i)/f - (1/f - t_1)).
        Pour f > 1, le taux nominal c est converti en taux annuel (1 + c/f)^f - 1.
        """
        T = np.atleast_1d(np.asarray(T, dtype=float))
        out = np.empty_like(T)
        p = 1.0 / freq
        for i, Ti in enumerate(T):
            if Ti <= p:
                out[i] = self.zero(Ti)  # pas de coupon intermédiaire : pair = zéro actuariel
                continue
            n = int(np.ceil(Ti / p - 1e-9))
            ts = Ti - p * np.arange(n)[::-1]      # dates de coupons
            ts = ts[ts > 1e-9]
            acc = p - ts[0]                       # durée déjà courue du coupon en cours (années)
            c = (1 - self.df(Ti)) / (np.sum(self.df(ts)) * p - acc)
            out[i] = c if freq == 1 else (1 + c / freq) ** freq - 1
        return out if out.size > 1 else out[0]

    # --- prix -------------------------------------------------------------------------
    def price(self, market):
        """Prix dirty modèles des obligations d'un :class:`BondMarket`."""
        return market.C @ self.df(market.times)

    def table(self, tenors=None):
        import pandas as pd
        if tenors is None:
            tenors = np.array([0.25, 0.5, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 15, 20, 25, 30, 40, 50])
        tenors = np.asarray(tenors, dtype=float)
        return pd.DataFrame({
            "T": tenors,
            "DF": self.df(tenors),
            "ZC_%": self.zero(tenors) * 100,
            "ZC_cont_%": self.zero(tenors, "cont") * 100,
            "Forward_inst_%": self.forward(tenors) * 100,
            "Pair_%": self.par(tenors) * 100,
        })


class FunctionCurve(ZeroCurve):
    """Courbe définie par une fonction ``t -> taux zéro continu``."""

    def __init__(self, zero_cont_func, name="courbe"):
        self._z = zero_cont_func
        self.name = name

    def df(self, t):
        t = np.asarray(t, dtype=float)
        return np.exp(-self._z(t) * t)
