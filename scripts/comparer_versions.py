"""Comparaison croisée des deux versions (maison vs QuantLib) sur les méthodes équivalentes.

    uv run python scripts/comparer_versions.py      ->  docs/COMPARAISON_VERSIONS.md

Les deux paquets restent indépendants : seul ce script importe les deux.
"""
from pathlib import Path

import numpy as np
import pandas as pd

from zcurve import methods as MZ
from zcurve.market import load_egb_csv
from zcurve.selection import select
from zcurve_quantlib import evaluation as EQ
from zcurve_quantlib import methodes as MQ
from zcurve_quantlib.marche import QLMarket

ROOT = Path(__file__).resolve().parents[1]
PAIRES = [
    ("bootstrap_linear", "ql_bootstrap_linear_zero"),
    ("bootstrap_flat_forward", "ql_bootstrap_flat_forward"),
    ("bootstrap_cubic", "ql_bootstrap_natural_cubic"),
    ("bootstrap_pchip", "ql_bootstrap_monotone_cubic"),
    ("nelson_siegel", "ql_nelson_siegel"),
    ("svensson", "ql_svensson"),
    ("mcculloch", "ql_cubic_bsplines"),
]


def main():
    f = ROOT / "data/raw/EGB_Constits_261204.csv"
    mz, mq = load_egb_csv(f), QLMarket(f)
    t = np.linspace(1, 45, 200)
    rows = []
    for U in ("complet", "filtre"):
        sz, _ = select(mz, U)
        iq, _ = EQ.univers(mq, U)
        assert set(sz.isins) == {mq.isins[i] for i in iq}, "les deux filtres doivent retenir les mêmes OAT"
        for a, b in PAIRES:
            rz, rq = MZ.fit(a, sz), MQ.fit(b, mq, iq)
            dz = (rz.curve.zero(t) - rq.courbe.zero(t)) * 1e4
            rows.append({"Univers": U, "Maison": a, "QuantLib": b,
                         "RMSE_maison_bp": rz.summary()["RMSE_bp"], "RMSE_QL_bp": rq.summary()["RMSE_bp"],
                         "Ecart_ZC_max_1-45A_bp": float(np.abs(dz).max()),
                         "Ecart_ZC_moyen_1-45A_bp": float(np.mean(np.abs(dz)))})
    df = pd.DataFrame(rows)
    L = ["# Comparaison croisée : version maison vs version QuantLib\n",
         "> Généré par `python scripts/comparer_versions.py`.\n",
         "Même date (04/12/2026), même univers (les deux filtres statistiques retiennent exactement les mêmes OAT), "
         "même critère d'ajustement. Écart = |ZC maison − ZC QuantLib| sur une grille 1-45 ans.\n",
         "| Univers | Maison | QuantLib | RMSE maison (bp) | RMSE QuantLib (bp) | Écart ZC max (bp) | Écart ZC moyen (bp) |",
         "|---|---|---|---|---|---|---|"]
    for _, r in df.iterrows():
        L.append(f"| {r.Univers} | `{r.Maison}` | `{r.QuantLib}` | {r.RMSE_maison_bp:.2f} | {r.RMSE_QL_bp:.2f} | "
                 f"{r['Ecart_ZC_max_1-45A_bp']:.2f} | {r['Ecart_ZC_moyen_1-45A_bp']:.2f} |")
    L.append("\nLecture :\n"
             "* bootstraps linéaire et flat-forward, et McCulloch ↔ `CubicBSplinesFitting` : **identiques** (écart < 0,01 bp) "
             "— les deux implémentations se valident mutuellement (conventions, échéanciers, prix, critère) ;\n"
             "* cubique naturelle : écart moyen 0,01 bp, max < 2 bp, localisé avant la première OAT (conditions aux "
             "bords et extrapolation différentes) ;\n"
             "* PCHIP (maison) et cubique monotone parabolique (QuantLib) ne sont pas la même interpolation : "
             "quelques bp entre les piliers ;\n"
             "* Nelson-Siegel / Svensson : problème non convexe avec plusieurs minima locaux ; paramétrisations "
             "(τ vs κ = 1/τ) et contraintes légèrement différentes => solutions différentes de quelques bp "
             "(jusqu'à ~20 bp pour NS en extrapolation longue). C'est une limite connue de ces modèles.\n")
    out = ROOT / "docs/COMPARAISON_VERSIONS.md"
    out.write_text("\n".join(L), encoding="utf-8")
    print(df.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
