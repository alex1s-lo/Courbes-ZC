"""Sélection de l'univers d'obligations utilisé pour calibrer la courbe.

Deux univers sont proposés et comparés systématiquement :

``complet``  : toutes les OAT du fichier (aucun jugement).

``filtre``   : exclusion **statistique** des obligations aberrantes, sans jamais regarder la
               courbe de référence. Procédure itérative :
               1. on ajuste une courbe lisse et flexible (spline de lissage pénalisée, λ = 1) ;
               2. on calcule l'écart de rendement de chaque titre ;
               3. on retire le titre dont l'écart robuste |e - médiane| / (1,4826·MAD) est le
                  plus grand s'il dépasse ``k`` (3 par défaut) **et** dont l'écart absolu à la
                  médiane dépasse ``min_bp`` (4 bp) ; on recommence.

               Version 1 (données françaises seules) : spline de régression McCulloch et pas de
               seuil absolu. Les données des 10 pays ont montré ses deux défauts : avec des nœuds
               aux quantiles des échéances, McCulloch sous-ajuste le très long terme des marchés où
               les titres courts dominent (AT : le filtre éliminait l'obligation centenaire 2117,
               écart de −24 bp dû au modèle) ; sans seuil absolu, sur un marché très propre (DE, FI, IE) le z-score
               désignait des écarts de 2-3 bp, de l'ordre du bruit de cotation. L'ancienne règle
               reste disponible (``fitter="mcculloch", min_bp=0``).
               C'est l'approche habituelle des banques centrales (BCE, Fed GSW, BdF), qui
               écartent les titres dont le prix reflète autre chose que la courbe des taux
               (liquidité, effet coupon / convexité des titres à coupon très bas, etc.).

Le filtre ne retire pas les titres qui portent l'unique information sur un segment de
maturité (le plus court et le plus long), sinon la courbe y deviendrait une pure extrapolation.
"""
from __future__ import annotations

import numpy as np

from .market import BondMarket

UNIVERSES = ("complet", "filtre")


def robust_z(e):
    med = np.median(e)
    mad = 1.4826 * np.median(np.abs(e - med))
    return (e - med) / max(mad, 1e-6)


def outlier_filter(market: BondMarket, k: float = 3.0, min_bp: float = 4.0, fitter: str = "spline",
                   max_iter: int = 25, keep_ends: bool = True):
    """Retourne (marché filtré, liste des ISIN exclus avec leur z-score)."""
    from .methods import splines

    keep = np.ones(len(market), bool)
    excluded = []
    for _ in range(max_iter):
        sub = market.subset(keep)
        res = (splines.fit_mcculloch(sub) if fitter == "mcculloch"
               else splines.fit_smoothing_spline(sub, lam=1.0))
        e = res.yield_errors_bp
        z = robust_z(e)
        cand = np.where(np.abs(e - np.median(e)) > min_bp, np.abs(z), 0.0)
        if keep_ends:
            cand[[0, -1]] = 0.0
        j = int(np.argmax(cand))
        if cand[j] <= k:
            break
        idx_full = np.flatnonzero(keep)[j]
        excluded.append({"ISIN": sub.isins[j], "Coupon": sub.coupons[j],
                         "Maturite_ans": round(float(sub.maturities[j]), 2),
                         "Ecart_bp": round(float(e[j]), 1), "z_robuste": round(float(z[j]), 1)})
        keep[idx_full] = False
    return market.subset(keep), excluded


def select(market: BondMarket, universe: str = "complet", **kw):
    if universe == "complet":
        return market, []
    if universe == "filtre":
        return outlier_filter(market, **kw)
    raise ValueError(f"univers inconnu : {universe} (choix : {UNIVERSES})")
