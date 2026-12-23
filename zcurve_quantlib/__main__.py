"""Ligne de commande de la version QuantLib.

    python -m zcurve_quantlib methodes
    python -m zcurve_quantlib courbe --fichier data/raw/EGB_Constits_261210.csv --methode ql_cubic_bsplines
    python -m zcurve_quantlib comparer --detail
    python -m zcurve_quantlib rapport
"""
from __future__ import annotations

import argparse
import sys

import numpy as np
import pandas as pd

from . import evaluation as E
from . import methodes as M
from .marche import QLMarket, load_reference

DEFAUT = "ql_cubic_bsplines"


def cmd_methodes(_):
    for n, (f, _, d) in M.METHODES.items():
        print(f"{n:30s} [{f:12s}] {d}")


def cmd_courbe(a):
    m = QLMarket(a.fichier, a.pays)
    idx, ex = E.univers(m, a.univers)
    r = M.fit(a.methode, m, idx)
    s = r.summary()
    print(f"Date {m.trade_date:%d/%m/%Y}, règlement {m.settlement:%d/%m/%Y} — {len(idx)} OAT (univers {a.univers}, "
          f"{len(ex)} exclue(s))")
    print(f"{a.methode} : RMSE {s['RMSE_bp']:.2f} bp, max {s['Max_bp']:.2f} bp")
    tenors = np.array([float(x) for x in a.tenors.split(",")]) if a.tenors else None
    tab = r.courbe.table(tenors)
    with pd.option_context("display.float_format", "{:.4f}".format, "display.width", 200):
        print(tab.to_string(index=False))
    if a.sortie:
        tab.to_csv(a.sortie, index=False)
    if a.residus:
        r.bond_table().to_csv(a.residus, index=False)


def cmd_comparer(a):
    m = QLMarket(a.fichier, a.pays)
    ref = load_reference(a.reference, a.pays)
    rz = E.courbe_reference_zc(m, ref)
    rows = []
    for U in ([a.univers] if a.univers else E.UNIVERS):
        idx, _ = E.univers(m, U)
        for n in ([a.methode] if a.methode else M.METHODES):
            r = M.fit(n, m, idx)
            cmp = E.comparer_reference(r, ref, rz)
            if a.detail:
                print(f"\n=== {n} / {U}\n" + cmp.round(2).to_string(index=False))
            rows.append({"univers": U, "methode": n, "fit_rmse_bp": r.summary()["RMSE_bp"],
                         **{f"max|pair-ref| {k}": v for k, v in E.max_zone(cmp).items()}})
    with pd.option_context("display.float_format", "{:.1f}".format, "display.width", 250):
        print(pd.DataFrame(rows).to_string(index=False))


def cmd_europe(a):
    from .europe import build
    build(a.sortie, a.donnees, a.reference, a.date_ref, loo=not a.sans_loo)


def cmd_rapport(a):
    from .rapport import construire
    construire(a.sortie, a.donnees, a.reference, a.date_ref, a.recommandee, loo=not a.sans_loo)
    print(f"Rapport écrit dans {a.sortie}/RESULTATS.md")


def main(argv=None):
    p = argparse.ArgumentParser(prog="zcurve_quantlib", description="Courbes zéro-coupon OAT avec QuantLib")
    sp = p.add_subparsers(dest="cmd", required=True)
    sp.add_parser("methodes").set_defaults(f=cmd_methodes)
    c = sp.add_parser("courbe")
    c.add_argument("--fichier", required=True)
    c.add_argument("--methode", default=DEFAUT, choices=list(M.METHODES))
    c.add_argument("--univers", default="filtre", choices=E.UNIVERS)
    c.add_argument("--pays", default="FR")
    c.add_argument("--tenors")
    c.add_argument("--sortie")
    c.add_argument("--residus")
    c.set_defaults(f=cmd_courbe)
    k = sp.add_parser("comparer")
    k.add_argument("--fichier", default="data/raw/EGB_Constits_261204.csv")
    k.add_argument("--reference", default="data/raw/Curve_1.xlsx")
    k.add_argument("--methode", choices=list(M.METHODES))
    k.add_argument("--univers", choices=E.UNIVERS)
    k.add_argument("--pays", default="FR")
    k.add_argument("--detail", action="store_true")
    k.set_defaults(f=cmd_comparer)
    r = sp.add_parser("rapport")
    r.add_argument("--sortie", default="results_quantlib")
    r.add_argument("--donnees", default="data/raw")
    r.add_argument("--reference", default="data/raw/Curve_1.xlsx")
    r.add_argument("--date-ref", default="2026-12-04")
    r.add_argument("--recommandee", default=DEFAUT, choices=list(M.METHODES))
    r.add_argument("--sans-loo", action="store_true")
    r.set_defaults(f=cmd_rapport)
    e = sp.add_parser("europe", help="analyse multi-pays -> results_quantlib/europe/")
    e.add_argument("--sortie", default="results_quantlib/europe")
    e.add_argument("--donnees", default="data/raw")
    e.add_argument("--reference", default="data/raw/Curve_1.xlsx")
    e.add_argument("--date-ref", default="2026-12-04")
    e.add_argument("--sans-loo", action="store_true")
    e.set_defaults(f=cmd_europe)

    a = p.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    sys.exit(main())
