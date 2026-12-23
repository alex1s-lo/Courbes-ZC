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


IDENTIQUES = PAIRES[:2] + [PAIRES[-1]]
PAYS = ["FR", "DE", "IT", "ES", "PT", "AT", "BE", "FI", "IE", "NL"]


def _ecarts(rz, rq, t):
    dz = (rz.curve.zero(t) - rq.courbe.zero(t)) * 1e4
    return float(np.abs(dz).max()), float(np.mean(np.abs(dz)))


def main():
    f = ROOT / "data/raw/EGB_Constits_261204.csv"
    mz, mq = load_egb_csv(f), QLMarket(f)
    t = np.linspace(1, 45, 200)
    rows, filtres = [], {}
    for U in ("complet", "filtre"):
        sz, _ = select(mz, U)
        # les deux versions ont chacune leur filtre (spline de lissage maison, B-spline QuantLib) : pour
        # comparer les méthodes, on calibre les deux sur le MÊME univers, celui retenu par la version maison
        iq = np.array([i for i, x in enumerate(mq.isins) if x in set(sz.isins)])
        if U == "filtre":
            filtres = {"maison": set(mz.isins) - set(sz.isins),
                       "QuantLib": {mq.isins[i] for i in set(range(len(mq))) - set(EQ.univers(mq, U)[0])}}
        for a, b in PAIRES:
            rz, rq = MZ.fit(a, sz), MQ.fit(b, mq, iq)
            mx, mo = _ecarts(rz, rq, t)
            rows.append({"Univers": U, "Maison": a, "QuantLib": b,
                         "RMSE_maison_bp": rz.summary()["RMSE_bp"], "RMSE_QL_bp": rq.summary()["RMSE_bp"],
                         "Ecart_ZC_max_1-45A_bp": mx, "Ecart_ZC_moyen_1-45A_bp": mo})
    df = pd.DataFrame(rows)

    multi = []
    for c in PAYS:
        mzc, mqc = load_egb_csv(f, c), QLMarket(f, c)
        assert mzc.isins == mqc.isins, c
        tc = np.linspace(1, min(45, mzc.maturities.max()), 150)
        row = {"Pays": c, "N": len(mzc), "YTM_max_ecart_bp": float(np.abs(mzc.ytm - mqc.ytm).max() * 1e4)}
        for a, b in IDENTIQUES:
            row[f"{a}_max_bp"] = _ecarts(MZ.fit(a, mzc), MQ.fit(b, mqc), tc)[0]
        multi.append(row)
    dm = pd.DataFrame(multi)

    L = ["# Comparaison croisée : version maison vs version QuantLib\n",
         "> Généré par `python scripts/comparer_versions.py`.\n",
         "## 1. France, toutes les méthodes équivalentes\n",
         "Même date (04/12/2026), même univers, même critère d'ajustement. Écart = |ZC maison − ZC QuantLib| sur une "
         "grille 1-45 ans. Univers filtré : celui de la version maison (les deux versions n'ont plus exactement le même "
         "filtre depuis l'analyse multi-pays : spline de lissage côté maison, `CubicBSplinesFitting` côté QuantLib, "
         f"OAT exclues : maison {sorted(filtres['maison'])}, QuantLib {sorted(filtres['QuantLib'])}).\n",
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
    L.append("## 2. Les 10 pays, méthodes à résultat identique attendu (univers complet)\n")
    L.append("Conventions reconstruites indépendamment dans les deux versions (semestriel, premiers coupons courts/"
             "longs, paiements ajustés, jumeaux verts) : rendements de marché et courbes doivent coïncider.\n")
    L.append("| " + " | ".join(dm.columns) + " |")
    L.append("|" + "---|" * len(dm.columns))
    for _, r in dm.iterrows():
        L.append("| " + " | ".join(str(v) if isinstance(v, (str, int, np.integer)) else f"{v:.3f}" for v in r) + " |")
    L.append("\nLecture :\n"
             "* rendements de marché identiques à 0,01 bp près dans les 10 pays, McCulloch ↔ `CubicBSplinesFitting` "
             "identiques partout ;\n"
             "* Italie et Espagne : les deux bootstraps repricent exactement tous les titres, mais placent leurs nœuds "
             "différemment. La version maison met le nœud à l'échéance, QuantLib (`BondHelper.pillarDate`) au "
             "remboursement effectif, décalé au jour ouvré suivant (25 BTP sur 94 : 1er avril 2028 → 3 avril 2028). "
             "Les deux courbes passent par les mêmes prix ; l'interpolation entre deux nœuds très proches diffère "
             "de 0,1 à 1,8 bp.\n"
             "* L'écart McCulloch de 75 bp en Espagne relevé lors d'une première exécution venait d'une erreur de la "
             "version maison, corrigée : la base B-spline s'arrêtait à l'échéance du dernier titre, avant son "
             "remboursement effectif, si bien que le facteur d'actualisation de ce flux valait 0. La comparaison "
             "entre les deux versions a permis de trouver l'erreur.")
    out = ROOT / "docs/COMPARAISON_VERSIONS.md"
    out.write_text("\n".join(L), encoding="utf-8")
    print(df.round(2).to_string(index=False))
    print(dm.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
