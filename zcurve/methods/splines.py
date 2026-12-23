"""Famille 3 — SPLINES (ajustement lissé non paramétrique).

Deux approches classiques :

``mcculloch`` — McCulloch (1971/1975) : la **fonction d'actualisation** est une spline cubique
    d(t) = Σ a_k B_k(t), avec d(0) = 1. Le prix d'une obligation est alors *linéaire* en a :
    P = C · d(t) = X a. La calibration est un simple moindres carrés pondérés (solution
    fermée). Nœuds : règle de McCulloch, ≈ √n nœuds placés aux quantiles des échéances.

``smoothing_spline`` — spline de lissage pénalisée sur le **forward instantané**
    (Fisher–Nychka–Zervos 1995 ; version « VRP » de Waggoner 1997 utilisée par la Fed /
    Bank of England) : f(t) = Σ β_k B_k(t) sur une base de B-splines riche, et l'on minimise
        Σ (erreurs de rendement)²  +  Σ λ(t) ∫ f''(t)² dt
    avec λ(t) croissant avec la maturité (on accepte plus de flexibilité à court terme).
    Le niveau de λ peut être choisi automatiquement par validation croisée (``lam='cv'``).
"""
from __future__ import annotations

import numpy as np
from scipy.interpolate import BSpline
from scipy.optimize import least_squares

from ..curve import ZeroCurve
from ..fitting import FitResult, yield_weights
from ..market import BondMarket


def _clamped_knots(inner, t_max, k=3):
    inner = np.asarray(sorted(inner), float)
    return np.concatenate([[0.0] * (k + 1), inner, [t_max] * (k + 1)])


def _design(knots, x, k=3, deriv=0):
    """Matrice B[j, k] = B_k^{(deriv)}(x_j)."""
    n = len(knots) - k - 1
    out = np.empty((len(x), n))
    for i in range(n):
        c = np.zeros(n)
        c[i] = 1.0
        s = BSpline(knots, c, k, extrapolate=False)
        out[:, i] = np.nan_to_num(s(x, nu=deriv) if deriv else s(x))
    return out


# --------------------------------------------------------------------------- McCulloch
class SplineDiscountCurve(ZeroCurve):
    def __init__(self, knots, coefs, k=3, name="mcculloch"):
        self.spline = BSpline(knots, coefs, k, extrapolate=False)
        self.t_max = knots[-1]
        self.name = name

    def df(self, t):
        t = np.asarray(t, float)
        inside = np.clip(t, 0, self.t_max)
        d = self.spline(inside)
        # extrapolation au-delà de la dernière échéance : taux zéro plat
        z_end = -np.log(self.spline(self.t_max - 1e-9)) / self.t_max
        return np.where(t <= self.t_max, d, np.exp(-z_end * t))


def fit_mcculloch(market: BondMarket, n_knots: int | None = None, **_) -> FitResult:
    t_max = max(market.maturities.max(), market.times.max()) + 1e-6  # dernier flux (paiement ajusté IT/ES)
    n = len(market)
    if n_knots is None:
        n_knots = max(2, int(round(np.sqrt(n))) - 2)  # nb de nœuds intérieurs (≈ √n paramètres)
    q = np.linspace(0, 1, n_knots + 2)[1:-1]
    inner = np.quantile(market.maturities, q)
    knots = _clamped_knots(inner, t_max)
    B = _design(knots, market.times)          # (n_dates, n_basis)
    X = market.C @ B                          # (n_bonds, n_basis)
    w = yield_weights(market)
    # contrainte d(0) = 1 : seul B_0 vaut 1 en 0 => a_0 = 1
    y = (market.dirty - X[:, 0]) * w
    A = X[:, 1:] * w[:, None]
    a_rest, *_ = np.linalg.lstsq(A, y, rcond=None)
    coefs = np.concatenate([[1.0], a_rest])
    c = SplineDiscountCurve(knots, coefs)
    return FitResult("mcculloch", c, market, params={"noeuds_interieurs": np.round(inner, 2).tolist()},
                     info={"n_parametres": len(coefs) - 1})


# ------------------------------------------------------------------- spline de lissage
class ForwardSplineCurve(ZeroCurve):
    """Forward instantané = B-spline ; DF(t) = exp(-∫0^t f)."""

    def __init__(self, knots, coefs, k=3, name="smoothing_spline"):
        self.knots, self.coefs, self.k = np.asarray(knots), np.asarray(coefs), k
        self.t_max = knots[-1]
        self.f = BSpline(knots, coefs, k, extrapolate=False)
        self.F = self.f.antiderivative()
        self.f_end = float(self.f(self.t_max - 1e-9))
        self.F_end = float(self.F(self.t_max - 1e-9))
        self.name = name

    def df(self, t):
        t = np.asarray(t, float)
        inside = np.clip(t, 0, self.t_max - 1e-9)
        I = self.F(inside)
        # au-delà : forward prolongé constant
        I = np.where(t <= self.t_max, I, self.F_end + self.f_end * (t - self.t_max))
        return np.exp(-I)


def _penalty_matrix(knots, t_max, lam_fn, k=3, n_grid=600):
    """Approximation de Σ λ(t) ∫ f''(t)² dt = β' Ω β par quadrature."""
    g = np.linspace(0, t_max, n_grid)
    D2 = _design(knots, g, k, deriv=2)
    wq = np.full(n_grid, t_max / (n_grid - 1))
    wq[[0, -1]] /= 2
    lam = lam_fn(g) * wq
    return np.sqrt(lam)[:, None] * D2  # R tel que β'Ωβ = ||R β||²


def vrp_lambda(t, level=1.0, t_min=0.0):
    """Profil λ(t) « VRP » : plus faible avant 10 ans, élevé au-delà (Waggoner 1997, en log).

    Waggoner utilise un λ quasi nul sous 1 an (où il dispose de T-bills) ; ici aucune OAT n'a
    moins de ~1,2 an : avant la première échéance ``t_min`` (zone sans donnée) on applique
    au contraire le λ fort, pour que la courbe y reste rigide au lieu d'osciller."""
    t = np.asarray(t, float)
    return level * 1e-5 * np.where((t < 10) & (t >= t_min), 1.0, 1000.0)


def _fit_spline(market, knots, lam_level, beta0=None):
    w = yield_weights(market)
    nb = len(knots) - 4
    # Intégrale des B-splines aux dates de flux : DF = exp(-Bint @ β)
    B_int = np.empty((len(market.times), nb))
    for i in range(nb):
        c = np.zeros(nb)
        c[i] = 1.0
        B_int[:, i] = BSpline(knots, c, 3, extrapolate=False).antiderivative()(np.minimum(market.times, knots[-1] - 1e-9))
    t_min = market.maturities.min()
    R = _penalty_matrix(knots, knots[-1], lambda g: vrp_lambda(g, lam_level, t_min))

    def resid(beta):
        d = np.exp(-B_int @ beta)
        e = (market.C @ d - market.dirty) * w * 1e4      # bp
        return np.concatenate([e, R @ beta * 1e4])

    def jac(beta):
        d = np.exp(-B_int @ beta)
        Jp = -(market.C * d[None, :]) @ B_int            # dP/dβ
        return np.vstack([Jp * w[:, None] * 1e4, R * 1e4])

    if beta0 is None:
        beta0 = np.full(nb, np.log1p(market.ytm.mean()))
    r = least_squares(resid, beta0, jac=jac, method="lm", xtol=1e-12, ftol=1e-12, max_nfev=2000)
    return r.x


def default_knots(market: BondMarket):
    t_max = max(market.maturities.max(), market.times.max()) + 1e-6  # dernier flux (paiement ajusté IT/ES)
    inner = [0.5, 1, 1.5, 2, 2.5, 3, 4, 5, 6, 7, 8, 9, 10, 12, 14, 16, 18, 20, 23, 26, 30, 35, 40]
    # pas de nœud avant la première échéance : aucune donnée ne contraindrait la courbe
    inner = [x for x in inner if market.maturities.min() + 0.25 < x < t_max - 0.5]
    return _clamped_knots(inner, t_max)


def choose_lambda_cv(market: BondMarket, grid=(0.01, 0.03, 0.1, 0.3, 1, 3, 10, 30, 100), n_folds=5):
    """Choix de λ par validation croisée K-fold (erreur hors échantillon en rendement).

    Blocs **entrelacés par maturité** (titres classés par échéance, le k-ième bloc prend un titre sur K) :
    chaque bloc couvre toute la courbe et le choix est déterministe. Avec des blocs tirés au hasard
    (version 1), un bloc pouvait vider un segment peu peuplé (obligations centenaires autrichiennes) :
    le λ choisi sautait d'un bout à l'autre de la grille d'un jour à l'autre (Autriche : 0,01 puis 100)."""
    knots = default_knots(market)
    idx = np.arange(len(market))            # titres déjà classés par échéance
    inner = idx[1:-1]                       # on garde toujours les extrémités pour éviter l'extrapolation
    folds = [inner[k::n_folds] for k in range(n_folds)]
    scores = {}
    for lam in grid:
        errs = []
        for f in folds:
            train = market.subset(np.setdiff1d(idx, f))
            test = market.subset(f)
            beta = _fit_spline(train, knots, lam)
            c = ForwardSplineCurve(knots, beta)
            errs.append((c.price(test) - test.dirty) * yield_weights(test) * 1e4)
        scores[lam] = float(np.sqrt(np.mean(np.concatenate(errs) ** 2)))
    best = min(scores, key=scores.get)
    return best, scores


def fit_smoothing_spline(market: BondMarket, lam="cv", **_) -> FitResult:
    knots = default_knots(market)
    cv_scores = None
    if lam == "cv":
        lam, cv_scores = choose_lambda_cv(market)
    beta = _fit_spline(market, knots, float(lam))
    c = ForwardSplineCurve(knots, beta)
    return FitResult("smoothing_spline", c, market, params={"lambda": lam, "n_bsplines": len(beta)},
                     info={"cv_rmse_bp": cv_scores})
