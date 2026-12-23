"""Sélection de l'univers, comparaison à la référence, validation croisée, stabilité (version QuantLib).

Même protocole que la version maison (voir ``zcurve/evaluation.py`` pour la discussion sur la
nature de la référence), mais tout est calculé avec des objets QuantLib :
  * ZC implicite de la référence : bootstrap QuantLib (``PiecewiseLogLinearDiscount``) de
    ``DepositRateHelper`` (< 1 an) et de ``FixedRateBondHelper`` au pair (≥ 1 an) ;
  * filtre statistique : résidus d'une ``CubicBSplinesFitting`` (équivalent McCulloch), z robuste > 3
    et écart > 4 bp ;
  * stabilité : **une seule** courbe QuantLib par méthode, recalculée automatiquement quand on
    change la date et les quotes (patron observateur).
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd
import QuantLib as ql

from . import methodes as M
from .courbes import Courbe
from .marche import BOND_DC, CALENDAR, CURVE_DC, QL_FREQ, QLMarket

ZONE_COURT, ZONE_COEUR, ZONE_LONG = "court <1A (extrapolé)", "coeur 1A-30A", "très long 50A (extrapolé)"
UNIVERS = ("complet", "filtre")


# ------------------------------------------------------------------------ sélection
def filtre_statistique(market: QLMarket, k: float = 3.0, min_bp: float = 4.0, max_iter: int = 25):
    """Retrait itératif du titre de plus grand z-score robuste s'il dépasse ``k`` et si son écart
    à la médiane dépasse ``min_bp`` (seuil absolu ajouté avec les données multi-pays : sur un
    marché très propre, le z-score seul désigne des écarts de 2-3 bp, du bruit de cotation).
    Courbe de référence du filtre : ``CubicBSplinesFitting`` (QuantLib n'a pas de spline de
    lissage pénalisée, utilisée par le filtre de la version maison)."""
    keep = np.arange(len(market))
    exclues = []
    for _ in range(max_iter):
        e = M.fit_cubic_bsplines(market, keep).yield_errors_bp
        med = np.median(e)
        z = (e - med) / max(1.4826 * np.median(np.abs(e - med)), 1e-6)
        cand = np.where(np.abs(e - med) > min_bp, np.abs(z), 0.0)
        cand[[0, -1]] = 0.0          # extrémités protégées
        j = int(np.argmax(cand))
        if cand[j] <= k:
            break
        i = keep[j]
        exclues.append({"ISIN": market.isins[i], "Coupon": market.coupons[i],
                        "Maturite_ans": round(float(market.maturities[i]), 2),
                        "Ecart_bp": round(float(e[j]), 1), "z_robuste": round(float(z[j]), 1)})
        keep = np.delete(keep, j)
    return keep, exclues


def univers(market: QLMarket, nom: str):
    if nom == "complet":
        return np.arange(len(market)), []
    if nom == "filtre":
        return filtre_statistique(market)
    raise ValueError(nom)


# ------------------------------------------------------------------------ référence
def courbe_reference_zc(market: QLMarket, ref: pd.DataFrame) -> Courbe:
    """ZC implicite de la référence, bootstrappé par QuantLib (la référence = taux pair)."""
    settle = market.settlement_ql
    helpers = []
    for _, r in ref.iterrows():
        rate = r["Taux_%"] / 100
        mat = settle + r["Period"]
        if r["T"] < 1:   # < 1 an : zéro-coupon (BTF) de taux actuariel ``rate``
            T = CURVE_DC.yearFraction(settle, mat)
            zcb = ql.ZeroCouponBond(2, CALENDAR, 100.0, mat, ql.Unadjusted, 100.0, settle)
            helpers.append(ql.BondHelper(ql.QuoteHandle(ql.SimpleQuote(100 / (1 + rate) ** T)), zcb))
        else:            # ≥ 1 an : obligation au pair, coupon de la fréquence du marché (annuel, semestriel)
            f = getattr(market, "frequency", 1)
            sch = ql.Schedule(settle, mat, ql.Period(QL_FREQ[f]), CALENDAR, ql.Unadjusted,
                              ql.Unadjusted, ql.DateGeneration.Backward, False)
            cpn = f * ((1 + rate) ** (1 / f) - 1)       # taux annuel -> coupon nominal
            helpers.append(ql.FixedRateBondHelper(ql.QuoteHandle(ql.SimpleQuote(100.0)), 2, 100.0, sch,
                                                  [cpn], BOND_DC, ql.Unadjusted))
    ts = ql.PiecewiseLogLinearDiscount(settle, helpers, CURVE_DC)
    return Courbe(ts, "reference_zc_implicite")


def comparer_reference(res: M.ResultatQL, ref: pd.DataFrame, ref_zc: Courbe) -> pd.DataFrame:
    m = res.market
    T = ref["T"].values
    tmax = m.maturities[res.idx].max()
    par = res.courbe.par(T, getattr(m, "frequency", 1)) * 100
    zc = res.courbe.zero(T) * 100
    zr = ref_zc.zero(T) * 100
    return pd.DataFrame({
        "Tenor": ref["Tenor"], "T": T,
        "Zone": [ZONE_COURT if t < 1 - 1e-9 else (ZONE_LONG if t > tmax else ZONE_COEUR) for t in T],
        "Ref_%": ref["Taux_%"].values, "Pair_modele_%": par, "Ecart_pair_bp": (par - ref["Taux_%"].values) * 100,
        "ZC_ref_implicite_%": zr, "ZC_modele_%": zc, "Ecart_zc_bp": (zc - zr) * 100,
        "Ecart_zc_brut_bp": (zc - ref["Taux_%"].values) * 100})


def max_zone(cmp, col="Ecart_pair_bp"):
    return cmp.groupby("Zone", sort=False)[col].apply(lambda x: float(np.abs(x).max()))


# ------------------------------------------------------------------------ LOO
def leave_one_out(name: str, market: QLMarket, idx, full: M.ResultatQL) -> pd.DataFrame:
    opts = {}
    if name in ("ql_nelson_siegel", "ql_svensson"):
        opts = {"warm": full.info["x"]}       # départ à chaud : la solution complète
    rows = []
    for j in range(1, len(idx) - 1):
        sub = np.delete(idx, j)
        i = idx[j]
        try:
            if name in ("ql_nelson_siegel", "ql_svensson"):
                r = _fit_warm_only(name, market, sub, full.info["x"])
            else:
                r = M.fit(name, market, sub, **opts)
            e = (market.model_yields(r.courbe.ts, [i])[0] - market.ytm[i]) * 1e4
        except RuntimeError:          # échec de calibration : compté, pas masqué
            e = np.nan
        rows.append({"ISIN": market.isins[i], "Maturite_ans": market.maturities[i], "Erreur_LOO_bp": e})
    return pd.DataFrame(rows)


def _fit_warm_only(name, market, idx, x):
    """NS/NSS en LOO : un seul départ (la solution sur l'échantillon complet) avec Levenberg-Marquardt."""
    Fit = ql.SvenssonFitting if name == "ql_svensson" else ql.NelsonSiegelFitting
    meth = Fit(M._w(market, idx), ql.LevenbergMarquardt())
    ts = M._fitted(market, idx, meth, x)
    return M.ResultatQL(name, Courbe(ts, name), market, idx)


# ------------------------------------------------------------------------ lissage / stabilité
def rugosite_forward(c: Courbe, t0=1.0, t1=30.0, n=600) -> float:
    t = np.linspace(t0, t1, n)
    f = c.forward(t) * 1e4
    return float(np.sqrt(np.mean(np.gradient(np.gradient(f, t), t) ** 2)))


def historique_observateur(name: str, market: QLMarket, fichiers: dict, idx):
    """Construit la courbe UNE fois puis fait défiler les dates : QuantLib recalcule seul.

    Retourne (tableau des taux par date, temps total observateur, temps total reconstruction)."""
    rows, t_obs = [], 0.0
    dates = sorted(fichiers)
    market.set_date(fichiers[dates[0]])
    t = time.perf_counter()
    res = M.fit(name, market, idx)
    t_obs += time.perf_counter() - t
    for d in dates:
        market.set_date(fichiers[d])          # mise à jour des quotes et de la date (hors chrono)
        t = time.perf_counter()
        res.courbe.ts.discount(1.0)           # QuantLib recalibre à la première requête
        t_obs += time.perf_counter() - t
        rows.append({"Date": d, "Reglement": market.settlement,
                     "Fit_RMSE_bp": res.summary()["RMSE_bp"],
                     **{f"ZC_{x}A_%": float(res.courbe.zero(x)[0] * 100) for x in (1, 2, 5, 10, 20, 30)}})
    # comparaison : reconstruction complète à chaque date
    t_rebuild = 0.0
    for d in dates:
        market.set_date(fichiers[d])
        t = time.perf_counter()
        M.fit(name, market, idx)
        t_rebuild += time.perf_counter() - t
    return pd.DataFrame(rows), t_obs, t_rebuild


def tableau_optimisations(market: QLMarket, idx) -> pd.DataFrame:
    """QuantLib « nu » (réglages par défaut) vs calibration optimisée, pour chaque ajustement lissé.

    ``Admissible`` : paramètres économiquement acceptables (κ > 0, taux long β0 entre 0 et 20 %) et
    ZC à 80 ans entre 0 et 10 % — un ajustement « meilleur » en échantillon mais explosif ne vaut rien."""
    rows = []
    for name in ("ql_nelson_siegel", "ql_svensson", "ql_cubic_bsplines", "ql_exponential_splines",
                 "ql_svensson_spread_bsplines"):
        for opt in (False, True):
            t = time.perf_counter()
            r = M.fit(name, market, idx, optimise=opt)
            dt = time.perf_counter() - t
            s = r.summary()
            p = r.params
            z80 = float(r.courbe.zero(80.0)[0] * 100)
            ok = (0 <= z80 <= 10) and all(p[k] > 0 for k in ("kappa1", "kappa2", "kappa") if k in p) \
                and (0 <= p.get("beta0", 0.05) <= 0.2)
            rows.append({"Methode": name, "Calibration": "optimisée" if opt else "QuantLib par défaut",
                         "RMSE_bp": s["RMSE_bp"], "Max_bp": s["Max_bp"], "ZC_80A_%": z80,
                         "Admissible": "oui" if ok else "NON", "Temps_s": dt,
                         "Iterations_QL": r.info.get("iterations")})
    return pd.DataFrame(rows)
