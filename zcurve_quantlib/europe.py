"""Analyse multi-pays, version QuantLib : les 10 méthodes QuantLib sur les 10 emprunts d'État de la
zone euro qui ont une courbe benchmark dans ``Curve_1.xlsx``.

Même protocole que ``zcurve/europe.py`` (indépendant : aucun import de ``zcurve``) :
univers filtré, erreur hors échantillon (LOO), comparaison du taux pair au benchmark de chaque pays.
Sorties dans ``results_quantlib/europe/``. Lancement : ``python -m zcurve_quantlib europe``.
"""
from __future__ import annotations

import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from . import evaluation as ev  # noqa: E402
from . import methodes as M  # noqa: E402
from .marche import QLMarket, data_files, load_reference, reference_countries  # noqa: E402
from .rapport import INK, INK2, SERIES, _md  # noqa: E402

NOMS = {"FR": "France", "DE": "Allemagne", "IT": "Italie", "ES": "Espagne", "PT": "Portugal",
        "AT": "Autriche", "BE": "Belgique", "FI": "Finlande", "IE": "Irlande", "NL": "Pays-Bas"}
SMOOTH_MAX = 100.0


def run(path, ref_path, countries, loo=True, log=print):
    rows, cmps, fits, excl, markets = [], {}, {}, {}, {}
    for c in countries:
        m = QLMarket(path, c)
        markets[c] = m
        ref = load_reference(ref_path, c)
        idx, ex = ev.univers(m, "filtre")
        excl[c] = ex
        ref_zc = ev.courbe_reference_zc(m, ref)
        for name in M.METHODES:
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    r = M.fit(name, m, idx)
                    cmp = ev.comparer_reference(r, ref, ref_zc)
                    s = r.summary()
                    lo = ev.leave_one_out(name, m, idx, r) if loo else None
            except RuntimeError as e:   # échec de calibration QuantLib : rapporté tel quel
                rows.append({"Pays": c, "Methode": name, "Famille": M.METHODES[name][0], "N": len(idx),
                             "Erreur": str(e)[:80]})
                continue
            fits[(c, name)], cmps[(c, name)] = r, cmp
            core = cmp[cmp.Zone == ev.ZONE_COEUR].Ecart_pair_bp
            short = cmp[cmp.Zone == ev.ZONE_COURT].Ecart_pair_bp
            long_ = cmp[cmp.Zone == ev.ZONE_LONG].Ecart_pair_bp
            rows.append({
                "Pays": c, "Methode": name, "Famille": M.METHODES[name][0], "N": len(idx),
                "Fit_RMSE_bp": s["RMSE_bp"],
                "LOO_RMSE_bp": float(np.sqrt(np.nanmean(lo.Erreur_LOO_bp ** 2))) if lo is not None else np.nan,
                "LOO_echecs": int(lo.Erreur_LOO_bp.isna().sum()) if lo is not None else 0,
                "Rugosite_fwd": ev.rugosite_forward(r.courbe, 1.0, min(30.0, float(m.maturities[idx].max()) - 0.25)),
                "Coeur_max_bp": float(core.abs().max()), "Coeur_rmse_bp": float(np.sqrt(np.mean(core ** 2))),
                "Court_max_bp": float(short.abs().max()) if len(short) else np.nan,
                "Long_max_bp": float(long_.abs().max()) if len(long_) else np.nan,
            })
        log(f"  {c} : {len(m)} titres, {len(ex)} exclus")
    return pd.DataFrame(rows), cmps, fits, excl, markets


def classement(summ):
    f = summ.dropna(subset=["Coeur_max_bp"])
    g = f.groupby("Methode")
    t = pd.DataFrame({
        "Famille": g.Famille.first(), "Pays_calibres": g.Pays.count(),
        "LOO_moyen_bp": g.LOO_RMSE_bp.mean(), "LOO_pire_pays_bp": g.LOO_RMSE_bp.max(),
        "Rugosite_mediane": g.Rugosite_fwd.median(),
        "Coeur_rmse_moyen_bp": g.Coeur_rmse_bp.mean(), "Coeur_max_moyen_bp": g.Coeur_max_bp.mean(),
        "Pays_coeur_max_<10bp": g.Coeur_max_bp.apply(lambda x: int((x < 10).sum())),
    }).sort_values("LOO_moyen_bp")
    t["Exploitable"] = np.where(t.Rugosite_mediane < SMOOTH_MAX, "oui", "non (forwards en dents de scie)")
    return t.reset_index()


def fig_heatmap(cmps, name, countries, path):
    from matplotlib.colors import TwoSlopeNorm
    tenors = ["1M", "3M", "6M", "9M", "1Y", "2Y", "3Y", "4Y", "5Y", "6Y", "7Y", "8Y", "9Y", "10Y",
              "15Y", "20Y", "25Y", "30Y", "40Y", "50Y", "60Y", "95Y"]
    A = np.full((len(countries), len(tenors)), np.nan)
    for i, c in enumerate(countries):
        if (c, name) not in cmps:
            continue
        cmp = cmps[(c, name)].set_index("Tenor")
        for j, t in enumerate(tenors):
            if t in cmp.index:
                A[i, j] = cmp.loc[t, "Ecart_pair_bp"]
    fig, ax = plt.subplots(figsize=(14, 4.6))
    im = ax.imshow(np.clip(A, -40, 40), cmap="RdBu_r", norm=TwoSlopeNorm(0, -40, 40), aspect="auto")
    for i in range(A.shape[0]):
        for j in range(A.shape[1]):
            if np.isfinite(A[i, j]):
                v = A[i, j]
                ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=7,
                        color="white" if abs(v) > 25 else INK, fontweight="bold" if abs(v) >= 10 else "normal")
    ax.set_xticks(range(len(tenors)), tenors)
    ax.set_yticks(range(len(countries)), [NOMS.get(c, c) for c in countries])
    ax.grid(False)
    ax.axvline(3.5, color=INK, lw=1)
    fig.colorbar(im, ax=ax, label="Taux pair modèle − référence (bp)", shrink=0.85)
    ax.set_title(f"Écart à la référence par pays et ténor — `{name}` (QuantLib), univers filtré")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def fig_methodes(summ, cls, path):
    order = list(cls.Methode)
    cs = list(dict.fromkeys(summ.Pays))
    fig, ax = plt.subplots(1, 2, figsize=(14, 4.8), sharey=True)
    for k, (col, title) in enumerate([("LOO_RMSE_bp", "Erreur hors échantillon (LOO, bp)"),
                                      ("Coeur_rmse_bp", "Écart à la référence 1 an → dernier titre (RMSE, bp)")]):
        a = ax[k]
        for i, mth in enumerate(order):
            v = summ[summ.Methode == mth].set_index("Pays")[col].reindex(cs)
            a.scatter(np.clip(v, 0, 12), np.full(len(v), i), s=18, color=INK2, alpha=0.45, zorder=2)
            a.scatter(min(v.mean(), 12) if v.notna().any() else np.nan, i, s=70, color=SERIES[0], marker="|", linewidths=3, zorder=3)
        a.set_title(title)
        a.set_xlim(0, 12)
        a.set_yticks(range(len(order)), order)
        a.invert_yaxis()
    fig.suptitle("Méthodes QuantLib sur les 10 pays (univers filtré) — points : pays ; trait : moyenne", fontsize=11)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def build(out_dir="results_quantlib/europe", data_dir="data/raw", ref_path="data/raw/Curve_1.xlsx",
          ref_date="2026-12-04", loo=True, log=print):
    out = Path(out_dir)
    for d in ("figures", "tables"):
        (out / d).mkdir(parents=True, exist_ok=True)
    path = data_files(data_dir)[pd.Timestamp(ref_date).date()]
    countries = reference_countries(ref_path)
    summ, cmps, fits, excl, markets = run(path, ref_path, countries, loo=loo, log=log)
    summ.to_csv(out / "tables/synthese_pays_methodes.csv", index=False)
    cls = classement(summ)
    cls.to_csv(out / "tables/classement_methodes.csv", index=False)
    ok = cls[cls.Exploitable == "oui"]
    name = str(ok.Methode.iloc[0]) if loo else "ql_cubic_bsplines"
    conv = pd.DataFrame([{"Pays": c, "N_titres": len(m), "Frequence": m.frequency,
                          "Echeanciers": ", ".join(f"{k} {v}" for k, v in
                                                   pd.Series(m.schedule_kind).value_counts().items()),
                          "Jumeaux_retires": len(m.twins),
                          "Ecart_couru_max": float(np.abs(m.accrued - m.file_accrued).max())}
                         for c, m in markets.items()])
    conv.to_csv(out / "tables/controle_conventions.csv", index=False)
    ex = pd.concat([pd.DataFrame(v).assign(Pays=c) for c, v in excl.items() if v], ignore_index=True)
    ex.to_csv(out / "tables/obligations_exclues.csv", index=False)
    gaps = pd.concat([cmps[(c, name)][["Tenor", "Ecart_pair_bp"]].set_index("Tenor")
                      .rename(columns={"Ecart_pair_bp": c}) for c in countries if (c, name) in cmps], axis=1)
    gaps.to_csv(out / "tables/ecarts_pair_vs_ref_recommandee.csv")
    fig_heatmap(cmps, name, countries, out / "figures/01_ecarts_pays.png")
    fig_methodes(summ.dropna(subset=["Coeur_max_bp"]), cls, out / "figures/02_methodes_pays.png")

    L = ["# Résultats multi-pays (QuantLib) — 10 courbes d'État de la zone euro au 04/12/2026\n",
         "> Fichier généré automatiquement par `python -m zcurve_quantlib europe` — ne pas éditer à la main.\n",
         "Conventions déléguées à QuantLib (`ql.Schedule` annuel/semestriel, premier coupon court/long via "
         "`firstDate`, paiements `Following` pour IT/ES, `ActualActual(ISMA)`), titres jumeaux retirés, filtre "
         "`CubicBSplinesFitting` (z robuste > 3 et écart > 4 bp).\n",
         "## 1. Contrôle des conventions\n", _md(conv, "{:.4g}"),
         "\n## 2. Classement des méthodes (univers filtré, 10 pays)\n",
         f"Critère : erreur hors échantillon moyenne ; méthodes exploitables = rugosité médiane < {SMOOTH_MAX:.0f}.\n",
         _md(cls, "{:.2f}"), f"\n**Méthode retenue : `{name}`.**\n", "![méthodes](figures/02_methodes_pays.png)\n"]
    errs = summ[summ.get("Erreur", pd.Series(dtype=str)).notna()] if "Erreur" in summ else summ.iloc[:0]
    if len(errs):
        L.append("Échecs de calibration QuantLib (rapportés, non masqués) :\n")
        L.append(_md(errs[["Pays", "Methode", "Erreur"]]))
    f = summ[summ.Methode == name].set_index("Pays")
    L += ["\n## 3. Écarts à la référence de la méthode retenue\n",
          _md(f[["N", "Fit_RMSE_bp", "LOO_RMSE_bp", "Coeur_max_bp", "Coeur_rmse_bp", "Court_max_bp",
                 "Long_max_bp"]].reset_index(), "{:.1f}"),
          "\n![écarts](figures/01_ecarts_pays.png)\n",
          "\n## 4. Titres exclus par le filtre\n", _md(ex[["Pays", "ISIN", "Coupon", "Maturite_ans", "Ecart_bp",
                                                       "z_robuste"]], "{:.2f}") if len(ex) else "Aucun.\n"]
    (out / "RESULTATS_EUROPE.md").write_text("\n".join(L), encoding="utf-8")
    log(f"Rapport : {out / 'RESULTATS_EUROPE.md'} (méthode retenue {name})")
    return summ, cls
