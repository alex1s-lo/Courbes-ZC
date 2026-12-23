"""Évaluation des courbes : comparaison à la référence, validation croisée, stabilité.

Point clé sur la référence (``Curve_1.xlsx``, « 0#FRBMK= ... Bid Yield ») : il s'agit de la
chaîne Reuters des **rendements actuariels des OAT benchmark**, pas de taux zéro-coupon.
Comparer directement un taux ZC à un rendement de titre couponné est biaisé (effet coupon :
quand la courbe monte, ZC > rendement pair, l'écart atteint ~30 bp à 30 ans ici).

On compare donc trois choses, toujours dans la même unité :
  1. ``Ecart_pair_bp``   : taux pair du modèle  -  rendement de référence      (comparaison principale)
  2. ``Ecart_zc_bp``     : ZC du modèle         -  ZC implicite de la référence (référence « bootstrappée »
                           comme une courbe de taux pair : même information, exprimée en ZC)
  3. ``Ecart_zc_brut_bp``: ZC du modèle         -  rendement de référence      (pour mémoire : non homogène)

Zones : les OAT disponibles vont de ~1,2 an à ~45,5 ans. En dessous de 1 an (1M-9M) et à 50 ans,
la courbe est **extrapolée** : aucune obligation du fichier n'y apporte d'information. Les écarts
sont donc rapportés séparément par zone.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import methods
from .curve import ZeroCurve
from .fitting import FitResult, yield_weights
from .market import BondMarket

ZONE_COURT, ZONE_COEUR, ZONE_LONG = "court <1A (extrapolé)", "coeur 1A-30A", "très long 50A (extrapolé)"


# ----------------------------------------------------------------- référence -> ZC implicite
class ParBootstrapCurve(ZeroCurve):
    """ZC implicite d'une courbe de taux pair (coupon annuel) : bootstrap classique.

    * T < 1 an : le taux de référence est pris comme taux zéro-coupon actuariel ;
    * T >= 1 an : taux pair interpolés linéairement aux échéances annuelles puis
      DF(n) = (1 - c_n Σ_{i<n} DF(i)) / (1 + c_n) ; interpolation linéaire des ZC continus.
    """

    def __init__(self, tenors, rates_pct, name="reference_zc_implicite", freq: int = 1):
        T = np.asarray(tenors, float)
        r = np.asarray(rates_pct, float) / 100
        self.name = name
        short = T < 1
        p = 1.0 / freq
        grid = np.arange(1, int(np.ceil(T.max() / p)) + 1) * p
        par = np.interp(grid, T[~short], r[~short])
        par = freq * ((1 + par) ** (1 / freq) - 1)      # taux annuel -> coupon nominal
        dfs = []
        for c in par:
            dfs.append((1 - c * p * sum(dfs)) / (1 + c * p))
        dfs = np.array(dfs)
        keep = grid >= 1 - 1e-9
        nodes = np.concatenate([T[short], grid[keep]])
        z = np.concatenate([np.log1p(r[short]), (-np.log(dfs) / grid)[keep]])
        self.nodes, self.zc = nodes, z

    def df(self, t):
        t = np.asarray(t, float)
        z = np.interp(t, self.nodes, self.zc)
        return np.exp(-z * t)


def zone_of(T, t_min_bond, t_max_bond):
    if T < 1.0 - 1e-9:
        return ZONE_COURT
    if T > t_max_bond:
        return ZONE_LONG
    return ZONE_COEUR


def compare_to_reference(curve: ZeroCurve, ref: pd.DataFrame, market: BondMarket) -> pd.DataFrame:
    T = ref["T"].values
    r = ref["Taux_%"].values
    ref_zc = ParBootstrapCurve(T, r, freq=getattr(market, "frequency", 1))
    par = curve.par(T, getattr(market, "frequency", 1)) * 100
    zc = curve.zero(T) * 100
    zc_ref = ref_zc.zero(T) * 100
    return pd.DataFrame({
        "Tenor": ref["Tenor"], "T": T,
        "Zone": [zone_of(x, market.maturities.min(), market.maturities.max()) for x in T],
        "Ref_%": r,
        "Pair_modele_%": par,
        "Ecart_pair_bp": (par - r) * 100,
        "ZC_ref_implicite_%": zc_ref,
        "ZC_modele_%": zc,
        "Ecart_zc_bp": (zc - zc_ref) * 100,
        "Ecart_zc_brut_bp": (zc - r) * 100,
    })


def zone_metrics(cmp: pd.DataFrame, col: str = "Ecart_pair_bp") -> pd.DataFrame:
    g = cmp.groupby("Zone", sort=False)[col]
    return pd.DataFrame({"MaxAbs_bp": g.apply(lambda x: np.abs(x).max()),
                         "RMSE_bp": g.apply(lambda x: np.sqrt(np.mean(x ** 2)))})


def benchmark_diagnostic(market: BondMarket, ref: pd.DataFrame, window: float = 1.5) -> pd.DataFrame:
    """Pour chaque ténor ≥ 1 an, l'OAT de maturité proche (± ``window`` an) dont le rendement de
    marché est le plus proche de la référence. Sert uniquement à **montrer la nature** de la
    référence (rendements de titres benchmark, cotés « bid »), pas à calibrer quoi que ce soit."""
    rows = []
    for _, r in ref.iterrows():
        if r["T"] < 1:
            continue
        near = np.flatnonzero(np.abs(market.maturities - r["T"]) <= window)
        if near.size == 0:
            near = np.array([int(np.argmin(np.abs(market.maturities - r["T"])))])
        j = near[np.argmin(np.abs(market.ytm[near] * 100 - r["Taux_%"]))]
        rows.append({"Tenor": r["Tenor"], "Ref_%": r["Taux_%"], "OAT": market.isins[j],
                     "Coupon": market.coupons[j], "Maturite_ans": round(float(market.maturities[j]), 2),
                     "YTM_marche_%": round(float(market.ytm[j] * 100), 4),
                     "Ecart_bp": round(float((r["Taux_%"] - market.ytm[j] * 100) * 100), 1)})
    return pd.DataFrame(rows)


# ------------------------------------------------------------ validation croisée (LOO)
def _loo_options(res: FitResult) -> dict:
    if res.method == "smoothing_spline":
        return {"lam": res.params["lambda"]}
    if res.method in ("svensson", "nelson_siegel"):
        return {"warm_start": res.info["x"], "tau1_grid": (), "tau2_grid": ()}
    return dict(res.params) if res.method == "smith_wilson" else {}


def leave_one_out(name: str, market: BondMarket, full: FitResult | None = None) -> pd.DataFrame:
    """Retire chaque obligation à tour de rôle, recalibre, et mesure l'erreur de rendement
    **hors échantillon** sur l'obligation retirée. Les deux extrémités sont exclues du test
    (leur prévision serait une extrapolation)."""
    full = full or methods.fit(name, market)
    opts = _loo_options(full)
    if name == "smith_wilson":
        opts = {"ufr": full.params["UFR"], "alpha": full.params["alpha"]}
    out = []
    for i in range(1, len(market) - 1):
        keep = np.ones(len(market), bool)
        keep[i] = False
        r = methods.fit(name, market.subset(keep), **opts)
        test = market.subset([i])
        p = r.curve.price(test)[0]
        e = (test.bonds[0].yield_from_price(p) - test.ytm[0]) * 1e4
        out.append({"ISIN": market.isins[i], "Maturite_ans": market.maturities[i], "Erreur_LOO_bp": e})
    return pd.DataFrame(out)


# ----------------------------------------------------------------------- stabilité / lissage
def forward_roughness(curve: ZeroCurve, t0=1.0, t1=30.0, n=600) -> float:
    """Rugosité de la courbe forward : RMS de f''(t) sur [t0, t1] (en bp / an²).
    Une courbe économiquement plausible a des forwards lisses ; les méthodes d'ajustement
    exact produisent des forwards en dents de scie (bruit de prix reporté sur la courbe)."""
    t = np.linspace(t0, t1, n)
    f = curve.forward(t) * 1e4
    d2 = np.gradient(np.gradient(f, t), t)
    return float(np.sqrt(np.mean(d2 ** 2)))


def daily_stability(name: str, markets: dict, universe: str = "complet",
                    tenors=(2, 5, 10, 15, 20, 30)) -> pd.DataFrame:
    """Courbe ZC calibrée chaque jour ; renvoie les taux par date et ténor."""
    from .selection import select
    rows = []
    for d, m in sorted(markets.items()):
        sub, _ = select(m, universe)
        c = methods.fit(name, sub).curve
        rows.append({"Date": d, **{f"{t}A": float(c.zero(t) * 100) for t in tenors}})
    return pd.DataFrame(rows).set_index("Date")


def weighted_in_sample(res: FitResult) -> np.ndarray:
    return (res.model_prices - res.market.dirty) * yield_weights(res.market) * 1e4
