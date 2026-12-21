"""Famille 4 — SMITH–WILSON (méthode réglementaire EIOPA / Solvabilité II).

La fonction d'actualisation s'écrit
    P(t) = e^{-ω t} + Σ_j ζ_j Σ_i C_{j,i} W(t, u_i),     ω = ln(1 + UFR)
avec le noyau de Wilson
    W(t,u) = e^{-ω(t+u)} [ α min(t,u) - ½ e^{-α max(t,u)} (e^{α min(t,u)} - e^{-α min(t,u)}) ].

Les ζ sont obtenus par un système linéaire qui impose que **toutes les obligations soient
repricées exactement** : ζ = (C W Cᵀ)⁻¹ (p - C μ), μ_i = e^{-ω u_i}.
Au-delà des données, le forward converge vers l'UFR (Ultimate Forward Rate) à une vitesse
fixée par α. Méthode pensée pour l'extrapolation de long terme (assurance).

Paramètres par défaut : UFR = 3,30 % (UFR EIOPA de l'euro, à adapter), α = 0,10.
"""
from __future__ import annotations

import numpy as np

from ..curve import ZeroCurve
from ..fitting import FitResult
from ..market import BondMarket


def wilson(t, u, alpha, omega):
    t = np.asarray(t, float)[:, None]
    u = np.asarray(u, float)[None, :]
    mn, mx = np.minimum(t, u), np.maximum(t, u)
    return np.exp(-omega * (t + u)) * (alpha * mn - 0.5 * np.exp(-alpha * mx) * (np.exp(alpha * mn) - np.exp(-alpha * mn)))


class SmithWilsonCurve(ZeroCurve):
    def __init__(self, u, weights, alpha, ufr, name="smith_wilson"):
        self.u, self.weights = np.asarray(u), np.asarray(weights)  # weights = Cᵀ ζ
        self.alpha, self.ufr = alpha, ufr
        self.omega = np.log1p(ufr)
        self.name = name

    def df(self, t):
        t = np.asarray(t, float)
        shape = t.shape
        tt = t.ravel()
        d = np.exp(-self.omega * tt) + wilson(tt, self.u, self.alpha, self.omega) @ self.weights
        return d.reshape(shape)


def fit(market: BondMarket, ufr: float = 0.033, alpha: float = 0.1, **_) -> FitResult:
    omega = np.log1p(ufr)
    u = market.times
    C = market.C / 100.0                      # nominal 1
    p = market.dirty / 100.0
    W = wilson(u, u, alpha, omega)
    mu = np.exp(-omega * u)
    A = C @ W @ C.T
    zeta = np.linalg.solve(A, p - C @ mu)
    curve = SmithWilsonCurve(u, C.T @ zeta, alpha, ufr)
    return FitResult("smith_wilson", curve, market, params={"UFR": ufr, "alpha": alpha},
                     info={"cond": float(np.linalg.cond(A))})
