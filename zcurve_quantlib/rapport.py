"""Rapport de la version QuantLib : ``results_quantlib/`` (figures, CSV, RESULTATS.md).

Lancement : ``python -m zcurve_quantlib rapport`` (≈ 3-4 minutes avec la validation croisée).
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import QuantLib as ql  # noqa: E402

from . import evaluation as E  # noqa: E402
from . import methodes as M  # noqa: E402
from .courbes import Courbe  # noqa: E402
from .marche import QLMarket, data_files, load_reference  # noqa: E402

SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
INK, INK2, GRID = "#191919", "#666666", "#e5e5e5"
FAMILLES = ["Bootstrap", "Paramétrique", "Spline", "Hybride"]
GRILLE = np.array([0.25, 0.5, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 15, 20, 25, 30, 35, 40, 45, 50])

plt.rcParams.update({
    "figure.dpi": 110, "savefig.dpi": 160, "font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK,
    "xtick.color": INK2, "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
    "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False, "lines.linewidth": 2,
})


def _md(df, fmt="{:.1f}"):
    cols = list(df.columns)
    out = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        out.append("| " + " | ".join(fmt.format(v) if isinstance(v, (float, np.floating)) and np.isfinite(v)
                                     else ("—" if isinstance(v, (float, np.floating)) else str(v)) for v in r) + " |")
    return "\n".join(out)


def _familles():
    fam = {}
    for n, (f, _, _) in M.METHODES.items():
        fam.setdefault(f, []).append(n)
    return [(f, fam[f]) for f in FAMILLES if f in fam]


# ------------------------------------------------------------------------ calculs
def calculer(data_dir="data/raw", ref_path="data/raw/Curve_1.xlsx", ref_date="2026-12-04", loo=True):
    fichiers = data_files(data_dir)
    d_ref = pd.Timestamp(ref_date).date()
    m = QLMarket(fichiers[d_ref])
    ref = load_reference(ref_path)
    rz = E.courbe_reference_zc(m, ref)
    out = {"m": m, "ref": ref, "ref_zc": rz, "fichiers": fichiers, "date": d_ref,
           "fits": {}, "cmp": {}, "loo": {}, "idx": {}, "exclues": {}}
    for U in E.UNIVERS:
        idx, ex = E.univers(m, U)
        out["idx"][U], out["exclues"][U] = idx, ex
        for n in M.METHODES:
            r = M.fit(n, m, idx)
            out["fits"][(U, n)] = r
            out["cmp"][(U, n)] = E.comparer_reference(r, ref, rz)
            if loo:
                out["loo"][(U, n)] = E.leave_one_out(n, m, idx, r)
    return out


def synthese(res) -> pd.DataFrame:
    rows = []
    for (U, n), r in res["fits"].items():
        cmp = res["cmp"][(U, n)]
        zp, zz = E.max_zone(cmp), E.max_zone(cmp, "Ecart_zc_bp")
        core = cmp[cmp.Zone == E.ZONE_COEUR]
        loo = res["loo"].get((U, n))
        s = r.summary()
        rows.append({
            "Univers": U, "Methode": n, "Famille": M.METHODES[n][0], "N": s["n_obligations"],
            "Fit_RMSE_bp": s["RMSE_bp"], "Fit_Max_bp": s["Max_bp"],
            "LOO_RMSE_bp": float(np.sqrt(np.nanmean(loo.Erreur_LOO_bp ** 2))) if loo is not None else np.nan,
            "Rugosite_fwd": E.rugosite_forward(r.courbe),
            "Ref_pair_1-30A_max_bp": zp.get(E.ZONE_COEUR, np.nan),
            "Ref_pair_1-30A_rmse_bp": float(np.sqrt(np.mean(core.Ecart_pair_bp ** 2))),
            "Ref_ZC_1-30A_max_bp": zz.get(E.ZONE_COEUR, np.nan),
            "Ref_pair_<1A_max_bp": zp.get(E.ZONE_COURT, np.nan),
            "Ref_pair_50A_bp": float(cmp["Ecart_pair_bp"].iloc[-1]),
            "Temps_calibration_s": r.info.get("temps_s", np.nan),
        })
    return pd.DataFrame(rows)


# ------------------------------------------------------------------------ figures
def fig_courbes(res, path, kind="zero", U="filtre"):
    fams = _familles()
    t = np.linspace(0.05, 50, 300)
    fig, axes = plt.subplots(1, len(fams), figsize=(4.0 * len(fams), 3.8), sharey=True)
    m = res["m"]
    tmin, tmax = m.maturities[res["idx"][U]].min(), m.maturities[res["idx"][U]].max()
    for ax, (fam, names) in zip(axes, fams):
        if kind == "zero":
            ax.plot(t, res["ref_zc"].zero(t) * 100, color=INK2, lw=1, ls="--", label="ZC implicite réf.")
        for i, n in enumerate(names):
            c = res["fits"][(U, n)].courbe
            y = (c.zero(t) if kind == "zero" else c.forward(t)) * 100
            ax.plot(t, y, color=SERIES[i], lw=1.5 if kind == "zero" else 1.1, label=n.replace("ql_", ""))
        ax.axvspan(0, tmin, color="#f3f3f3", zorder=0)
        ax.axvspan(tmax, 50, color="#f3f3f3", zorder=0)
        ax.set(title=fam, xlabel="Maturité (années)")
        ax.legend(loc="lower right", fontsize=7)
    axes[0].set_ylabel("Taux ZC actuariel (%)" if kind == "zero" else "Forward instantané (%)")
    axes[0].set_ylim((2.5, 6.0) if kind == "zero" else (1, 8))
    fig.suptitle(("Courbes zéro-coupon" if kind == "zero" else "Forwards instantanés")
                 + f" QuantLib — univers {U} — zones grisées = extrapolation", y=1.0)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def fig_ecarts(res, path):
    names = list(M.METHODES)
    ncol = 4
    nrow = int(np.ceil(len(names) / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(16, 3.0 * nrow), sharey=True)
    for ax, n in zip(axes.ravel(), names):
        for k, U in enumerate(E.UNIVERS):
            cmp = res["cmp"][(U, n)]
            x = np.arange(len(cmp))
            ax.bar(x + (k - 0.5) * 0.4, np.clip(cmp["Ecart_pair_bp"], -60, 60), width=0.38, color=SERIES[k],
                   label=f"univers {U}", edgecolor="white", linewidth=0.5)
        ax.axhspan(-10, 10, color="#eeeeee", zorder=0)
        ax.axhline(0, color=INK2, lw=0.8)
        ax.set_xticks(x, cmp["Tenor"], fontsize=6, rotation=90)
        ax.set_title(n.replace("ql_", ""), fontsize=9)
        ax.set_ylim(-40, 60)
    for ax in axes.ravel()[len(names):]:
        ax.axis("off")
    axes.ravel()[0].legend(fontsize=7)
    fig.suptitle("QuantLib — écart taux pair modèle − référence (bp), bande grise ±10 bp, écrêté à ±60 bp", y=1.0)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def fig_loo(res, path):
    names = list(M.METHODES)
    ncol = 4
    nrow = int(np.ceil(len(names) / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(16, 3.0 * nrow), sharey=True)
    for ax, n in zip(axes.ravel(), names):
        for k, U in enumerate(E.UNIVERS):
            d = res["loo"].get((U, n))
            if d is not None:
                ax.scatter(d["Maturite_ans"], d["Erreur_LOO_bp"], s=12 + 6 * k, color=SERIES[k],
                           edgecolor="white", linewidth=0.6, label=f"univers {U}", zorder=3 - k)
        ax.axhline(0, color=INK2, lw=0.8)
        ax.set_title(n.replace("ql_", ""), fontsize=9)
        ax.set_ylim(-30, 30)
    for ax in axes.ravel()[len(names):]:
        ax.axis("off")
    axes.ravel()[0].legend(fontsize=7)
    fig.suptitle("QuantLib — validation croisée leave-one-out (erreur de rendement hors échantillon, bp)", y=1.0)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def fig_optimisations(opt: pd.DataFrame, path):
    meths = opt["Methode"].unique()
    x = np.arange(len(meths))
    fig, ax = plt.subplots(1, 2, figsize=(12, 3.8))
    for k, cal in enumerate(["QuantLib par défaut", "optimisée"]):
        d = opt[opt.Calibration == cal].set_index("Methode").loc[meths]
        bars = ax[0].bar(x + (k - 0.5) * 0.4, d["RMSE_bp"], width=0.38, color=SERIES[k], label=cal, edgecolor="white")
        for b, adm in zip(bars, d["Admissible"]):
            if adm != "oui":
                b.set_hatch("////")
                ax[0].text(b.get_x() + b.get_width() / 2, b.get_height() + 0.15, "non\nadmissible",
                           ha="center", va="bottom", fontsize=7, color=INK)
        ax[1].bar(x + (k - 0.5) * 0.4, d["Temps_s"], width=0.38, color=SERIES[k], label=cal, edgecolor="white")
    ax[0].set_ylim(0, opt["RMSE_bp"].max() * 1.3)
    for a, t in zip(ax, ["Erreur d'ajustement (RMSE, bp) — hachuré : paramètres non admissibles",
                         "Temps de calibration (s)"]):
        a.set_xticks(x, [m.replace("ql_", "") for m in meths], rotation=20, fontsize=8)
        a.set_title(t)
    from matplotlib.patches import Patch
    ax[0].legend(handles=[Patch(color=SERIES[0], label="QuantLib par défaut"), Patch(color=SERIES[1], label="optimisée")])
    fig.suptitle("Gain des optimisations QuantLib (univers filtré, 04/12/2026)", y=1.0)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def fig_historique(hist, path, name):
    fig, ax = plt.subplots(figsize=(8, 3.8))
    cols = [c for c in hist.columns if c.startswith("ZC_")]
    for i, c in enumerate(cols):
        ax.plot(range(len(hist)), (hist[c] - hist[c].iloc[0]) * 100, color=SERIES[i], marker="o", ms=5,
                label=c.replace("ZC_", "").replace("_%", ""))
    ax.set_xticks(range(len(hist)), [d.strftime("%d/%m") for d in hist["Date"]])
    ax.axhline(0, color=INK2, lw=0.8)
    ax.set(ylabel="Variation depuis le 04/12 (bp)", title=f"Évolution des taux ZC — {name} (univers filtré)")
    ax.legend(ncol=3, fontsize=8)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


# ------------------------------------------------------------------------ rapport
def construire(out_dir="results_quantlib", data_dir="data/raw", ref_path="data/raw/Curve_1.xlsx",
               ref_date="2026-12-04", recommandee="ql_cubic_bsplines", loo=True):
    out = Path(out_dir)
    for sub in ("figures", "tables", "courbes"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    res = calculer(data_dir, ref_path, ref_date, loo)
    m, ref = res["m"], res["ref"]

    synth = synthese(res)
    synth.to_csv(out / "tables/synthese_methodes.csv", index=False)
    pd.DataFrame(res["exclues"]["filtre"]).to_csv(out / "tables/obligations_exclues.csv", index=False)
    for (U, n), cmp in res["cmp"].items():
        cmp.to_csv(out / f"tables/comparaison_ref_{U}_{n}.csv", index=False)
    for U in E.UNIVERS:
        zc = pd.DataFrame({"T": GRILLE})
        ec = pd.DataFrame({"Tenor": ref["Tenor"], "Ref_%": ref["Taux_%"]})
        for n in M.METHODES:
            zc[n] = res["fits"][(U, n)].courbe.zero(GRILLE) * 100
            ec[n] = res["cmp"][(U, n)]["Ecart_pair_bp"].values
        zc.to_csv(out / f"courbes/zc_{res['date']:%Y%m%d}_toutes_methodes_{U}.csv", index=False)
        ec.to_csv(out / f"tables/ecarts_pair_vs_ref_{U}.csv", index=False)
    res["fits"][("filtre", recommandee)].bond_table().to_csv(out / "tables/obligations_residus_recommandee.csv",
                                                             index=False)

    idx_f = res["idx"]["filtre"]
    opt = E.tableau_optimisations(m, idx_f)
    opt.to_csv(out / "tables/optimisations.csv", index=False)
    boot = bootstrap_iteratif_vs_global(m, idx_f)
    boot.to_csv(out / "tables/bootstrap_iteratif_vs_global.csv", index=False)

    # historique : patron observateur (même univers filtré que le 04/12)
    hist, t_obs, t_reb = E.historique_observateur(recommandee, m, res["fichiers"], idx_f)
    _, tb_obs, tb_reb = E.historique_observateur("ql_bootstrap_kruger", m, res["fichiers"], idx_f)
    hist.to_csv(out / "tables/historique_recommandee.csv", index=False)
    for d, f in sorted(res["fichiers"].items()):
        m.set_date(f)
        M.fit(recommandee, m, idx_f).courbe.table(GRILLE).to_csv(
            out / f"courbes/zc_{d:%Y%m%d}_{recommandee}_filtre.csv", index=False)
    m.set_date(res["fichiers"][res["date"]])

    fig_courbes(res, out / "figures/01_courbes_zc.png", "zero")
    fig_courbes(res, out / "figures/02_forwards.png", "forward")
    fig_ecarts(res, out / "figures/03_ecarts_reference.png")
    if loo:
        fig_loo(res, out / "figures/04_validation_croisee.png")
    fig_optimisations(opt, out / "figures/05_optimisations.png")
    fig_historique(hist, out / "figures/06_historique.png", recommandee)

    ecrire_markdown(out / "RESULTATS.md", res, synth, opt, boot, hist, (t_obs, t_reb, tb_obs, tb_reb), recommandee)
    return res, synth


def bootstrap_iteratif_vs_global(m, idx):
    rows = []
    for name, it_cls, gl_cls in [("cubique naturelle", ql.PiecewiseNaturalCubicZero, ql.GlobalPiecewiseNaturalCubicZero),
                                 ("convexe-monotone", ql.PiecewiseConvexMonotoneZero, ql.GlobalPiecewiseConvexMonotoneZero)]:
        for mode, cls in [("itératif (défaut)", it_cls), ("global", gl_cls)]:
            try:
                args = [2, ql.TARGET(), m.helpers(idx), ql.Actual365Fixed()]
                ts = cls(*args, ql.GlobalBootstrap(1e-12)) if mode == "global" else cls(*args)
                ts.enableExtrapolation()
                ts.discount(1.0)
                e = (m.model_yields(ts, idx) - m.ytm[idx]) * 1e4
                c = Courbe(ts)
                z = c.zero(np.linspace(0.1, 45, 300)) * 100
                rows.append({"Interpolation": name, "Bootstrap": mode, "Statut": "converge",
                             "Max_ecart_bp": float(np.abs(e).max()), "ZC_min_%": float(z.min()),
                             "ZC_max_%": float(z.max()), "Rugosite_fwd": E.rugosite_forward(c)})
            except RuntimeError as ex:
                rows.append({"Interpolation": name, "Bootstrap": mode, "Statut": "échec : " + str(ex)[:70],
                             "Max_ecart_bp": np.nan})
    return pd.DataFrame(rows)


def ecrire_markdown(path, res, synth, opt, boot, hist, temps, rec):
    t_obs, t_reb, tb_obs, tb_reb = temps
    m, ref = res["m"], res["ref"]
    L = ["# Résultats — version QuantLib — courbes zéro-coupon OAT au 04/12/2026\n",
         "> Fichier généré par `python -m zcurve_quantlib rapport` — ne pas éditer à la main.\n",
         f"QuantLib {ql.__version__}. Données : {len(m)} OAT, règlement {m.settlement:%d/%m/%Y} "
         "(calculé par QuantLib : J+2 TARGET). Contrôles de conventions : coupon couru QuantLib vs fichier "
         f"max {np.abs(m.accrued - m.file_accrued).max():.1e} ; YTM QuantLib vs `AnnualYield` max "
         f"{np.abs(m.ytm * 100 - m.file_yield).max() * 100:.2f} bp (arrondi du fichier).\n",
         "La référence (`0#FRBMK=`) est une courbe de **rendements d'OAT benchmark** (voir le rapport de la "
         "version maison, section 1) : la comparaison principale est **taux pair modèle − référence**.\n",
         "## 1. Univers\n",
         f"Filtre statistique (résidus `CubicBSplinesFitting`, z-score robuste > 3 et écart > 4 bp, extrémités protégées) : "
         f"{len(res['exclues']['filtre'])} OAT exclues.\n",
         _md(pd.DataFrame(res["exclues"]["filtre"]), "{:.2f}"),
         "\n## 2. Synthèse des méthodes\n",
         "`Fit` = erreur en échantillon ; `LOO` = erreur hors échantillon (validation croisée) ; `Rugosite_fwd` = "
         "RMS de f''(t) sur 1-30 ans ; `Ref_*` = écarts à la référence (bp) ; `Temps` = calibration QuantLib (s).\n"]
    cols = ["Univers", "Methode", "N", "Fit_RMSE_bp", "LOO_RMSE_bp", "Rugosite_fwd", "Ref_pair_1-30A_max_bp",
            "Ref_pair_1-30A_rmse_bp", "Ref_ZC_1-30A_max_bp", "Ref_pair_<1A_max_bp", "Ref_pair_50A_bp",
            "Temps_calibration_s"]
    L.append(_md(synth[cols], "{:.2f}"))
    L.append("\n![écarts](figures/03_ecarts_reference.png)\n")
    for U in E.UNIVERS:
        L.append(f"\n**Écarts taux pair − référence (bp), univers {U}**\n")
        L.append(_md(pd.read_csv(Path(path).parent / f"tables/ecarts_pair_vs_ref_{U}.csv")))
    L.append("\n## 3. Courbes\n\n![zc](figures/01_courbes_zc.png)\n\n![fwd](figures/02_forwards.png)\n")
    if res["loo"]:
        L.append("## 4. Validation croisée\n\n![loo](figures/04_validation_croisee.png)\n")
    L.append("## 5. Optimisations permises par QuantLib\n")
    L.append("**a) Calibration des ajustements lissés** — QuantLib « nu » (simplexe, pas de poids, point de départ "
             "par défaut) vs calibration optimisée (poids en rendement, Levenberg-Marquardt + multi-départs + bornes "
             "pour NS/NSS, solution exacte des moindres carrés comme point de départ pour les splines). "
             "Attention : pour NS/NSS, le réglage par défaut obtient une erreur en échantillon plus faible **avec des "
             "paramètres absurdes** (β0 ≈ −4 466 en décimal, κ négatif : la courbe explose au-delà des données, "
             "voir `ZC_80A_%`) ; la version optimisée impose des paramètres admissibles.\n")
    L.append(_md(opt, "{:.2f}"))
    L.append("\n![opt](figures/05_optimisations.png)\n")
    L.append("**b) Bootstrap itératif vs global** pour les interpolations non locales :\n")
    L.append(_md(boot, "{:.3g}"))
    L.append("\nLa cubique naturelle n'est calculable qu'en bootstrap global. La convexe-monotone (Hagan-West) "
             "converge en global mais donne une courbe aberrante (ZC de signe et d'ordre de grandeur absurdes "
             "entre les piliers) : elle est donc écartée du registre des méthodes.\n")
    L.append("\n**c) Patron observateur** — la courbe est construite une fois ; changer la date et les quotes "
             "suffit, QuantLib recalcule tout seul à la première requête. Temps cumulés de calcul sur les 5 dates "
             "(hors lecture des fichiers) :\n")
    L.append(_md(pd.DataFrame([
        {"Courbe": "ql_bootstrap_kruger", "Observateur_s": tb_obs, "Reconstruction_s": tb_reb},
        {"Courbe": rec, "Observateur_s": t_obs, "Reconstruction_s": t_reb}]), "{:.2f}"))
    L.append("\nPour un bootstrap, l'observateur est gratuit et automatique. Pour une courbe ajustée, il est "
             "**plus lent** : QuantLib relance alors son simplexe générique (depuis la solution de la veille), alors "
             "que la reconstruction explicite profite de la résolution exacte des moindres carrés. L'observateur "
             "reste utile pour la cohérence (aucune courbe ne peut rester « en retard » sur les prix).\n")
    L.append(f"## 6. Méthode retenue sur les 5 dates : `{rec}` (univers filtré)\n")
    L.append(_md(hist, "{:.3f}"))
    L.append("\n![historique](figures/06_historique.png)\n")
    Path(path).write_text("\n".join(L), encoding="utf-8")
