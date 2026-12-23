"""Interface en ligne de commande.

Exemples :
    python -m zcurve methodes
    python -m zcurve courbe --fichier data/raw/EGB_Constits_261204.csv --methode smoothing_spline --univers filtre
    python -m zcurve courbe --fichier data/raw/EGB_Constits_261210.csv --methode svensson --sortie ma_courbe.csv
    python -m zcurve comparer --fichier data/raw/EGB_Constits_261204.csv --reference data/raw/Curve_1.xlsx
    python -m zcurve rapport            # régénère results/ (figures, tableaux, RESULTATS.md)
    python -m zcurve europe             # analyse des 10 pays -> results/europe/
    python -m zcurve comparer --pays DE --detail
"""
from __future__ import annotations

import argparse
import sys

import numpy as np
import pandas as pd

from . import evaluation as ev
from . import methods
from .market import load_egb_csv, load_reference_curve
from .selection import UNIVERSES, select


def _parse_tenors(s):
    return np.array([float(x) for x in s.split(",")]) if s else None


def cmd_methodes(_):
    for name, (fam, _, desc) in methods.METHODS.items():
        print(f"{name:24s} [{fam:13s}] {desc}")


def cmd_courbe(a):
    m = load_egb_csv(a.fichier, a.pays)
    sub, excl = select(m, a.univers)
    r = methods.fit(a.methode, sub)
    s = r.summary()
    print(f"{a.pays} — date {m.trade_date:%d/%m/%Y}, règlement {m.settlement:%d/%m/%Y} — {s['n_obligations']} titres "
          f"(univers {a.univers}, {len(excl)} exclue(s))")
    print(f"Méthode {a.methode} : RMSE {s['RMSE_bp']:.2f} bp, max {s['Max_bp']:.2f} bp")
    if r.params:
        print("Paramètres :", {k: (round(v, 6) if isinstance(v, float) else v) for k, v in r.params.items()})
    tab = r.curve.table(_parse_tenors(a.tenors))
    with pd.option_context("display.float_format", "{:.4f}".format, "display.width", 200):
        print(tab.to_string(index=False))
    if a.sortie:
        tab.to_csv(a.sortie, index=False)
        print(f"-> {a.sortie}")
    if a.residus:
        r.bond_table().to_csv(a.residus, index=False)
        print(f"-> {a.residus}")


def cmd_comparer(a):
    m = load_egb_csv(a.fichier, a.pays)
    ref = load_reference_curve(a.reference, a.pays)
    rows = []
    names = [a.methode] if a.methode else list(methods.METHODS)
    for U in ([a.univers] if a.univers else UNIVERSES):
        sub, _ = select(m, U)
        for n in names:
            r = methods.fit(n, sub)
            cmp = ev.compare_to_reference(r.curve, ref, sub)
            if a.detail:
                print(f"\n=== {n} / univers {U}")
                print(cmp.round(2).to_string(index=False))
            z = ev.zone_metrics(cmp)["MaxAbs_bp"]
            rows.append({"univers": U, "methode": n, "fit_rmse_bp": r.summary()["RMSE_bp"],
                         **{f"max|pair-ref| {k}": v for k, v in z.items()}})
    with pd.option_context("display.float_format", "{:.1f}".format, "display.width", 250):
        print(pd.DataFrame(rows).to_string(index=False))


def cmd_rapport(a):
    from .report import build_report
    _, summ = build_report(a.sortie, a.donnees, a.reference, a.date_ref, a.recommandee, loo=not a.sans_loo)
    print(f"Rapport écrit dans {a.sortie}/RESULTATS.md")


def cmd_europe(a):
    from .europe import build
    build(a.sortie, a.donnees, a.reference, a.date_ref, loo=not a.sans_loo)


def main(argv=None):
    p = argparse.ArgumentParser(prog="zcurve", description="Construction de courbes zéro-coupon d'emprunts d'État (OAT et zone euro)")
    sp = p.add_subparsers(dest="cmd", required=True)

    sp.add_parser("methodes", help="liste des méthodes").set_defaults(f=cmd_methodes)

    c = sp.add_parser("courbe", help="construit une courbe ZC")
    c.add_argument("--fichier", required=True, help="fichier EGB_Constits_*.csv")
    c.add_argument("--methode", default="smoothing_spline", choices=list(methods.METHODS))
    c.add_argument("--univers", default="filtre", choices=UNIVERSES)
    c.add_argument("--pays", default="FR")
    c.add_argument("--tenors", help="maturités en années séparées par des virgules")
    c.add_argument("--sortie", help="CSV de la courbe")
    c.add_argument("--residus", help="CSV des écarts obligation par obligation")
    c.set_defaults(f=cmd_courbe)

    k = sp.add_parser("comparer", help="compare une ou toutes les méthodes à la courbe de référence")
    k.add_argument("--fichier", default="data/raw/EGB_Constits_261204.csv")
    k.add_argument("--reference", default="data/raw/Curve_1.xlsx")
    k.add_argument("--methode", choices=list(methods.METHODS))
    k.add_argument("--univers", choices=UNIVERSES)
    k.add_argument("--pays", default="FR")
    k.add_argument("--detail", action="store_true", help="affiche le détail ténor par ténor")
    k.set_defaults(f=cmd_comparer)

    r = sp.add_parser("rapport", help="génère results/ (figures, tableaux, RESULTATS.md)")
    r.add_argument("--sortie", default="results")
    r.add_argument("--donnees", default="data/raw")
    r.add_argument("--reference", default="data/raw/Curve_1.xlsx")
    r.add_argument("--date-ref", default="2026-12-04")
    r.add_argument("--recommandee", default="smoothing_spline", choices=list(methods.METHODS))
    r.add_argument("--sans-loo", action="store_true", help="saute la validation croisée (plus rapide)")
    r.set_defaults(f=cmd_rapport)

    e = sp.add_parser("europe", help="analyse multi-pays (10 courbes benchmark) -> results/europe/")
    e.add_argument("--sortie", default="results/europe")
    e.add_argument("--donnees", default="data/raw")
    e.add_argument("--reference", default="data/raw/Curve_1.xlsx")
    e.add_argument("--date-ref", default="2026-12-04")
    e.add_argument("--sans-loo", action="store_true", help="saute la validation croisée (plus rapide)")
    e.set_defaults(f=cmd_europe)

    a = p.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    sys.exit(main())
