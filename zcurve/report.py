"""Génération du rapport complet : tableaux CSV, figures PNG et ``results/RESULTATS.md``.

Lancement : ``python -m zcurve rapport`` (≈ 1 à 2 minutes, validation croisée comprise).
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from . import evaluation as ev  # noqa: E402
from . import methods  # noqa: E402
from .market import find_data_files, load_egb_csv, load_reference_curve  # noqa: E402
from .selection import UNIVERSES, select  # noqa: E402

# Palette catégorielle (ordre fixe) + encres texte
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
INK, INK2, GRID, REF = "#191919", "#666666", "#e5e5e5", "#191919"
FAMILY_ORDER = ["Bootstrap", "Paramétrique", "Spline", "Smith-Wilson"]
TENOR_GRID = np.array([0.25, 0.5, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 15, 20, 25, 30, 35, 40, 45, 50])

plt.rcParams.update({
    "figure.dpi": 110, "savefig.dpi": 160, "font.size": 9, "axes.edgecolor": INK2,
    "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.6, "axes.spines.top": False, "axes.spines.right": False,
    "legend.frameon": False, "lines.linewidth": 2,
})


def _families():
    fam = {}
    for name, (f, _, _) in methods.METHODS.items():
        fam.setdefault(f, []).append(name)
    return [(f, fam[f]) for f in FAMILY_ORDER if f in fam]


def _md_table(df: pd.DataFrame, floatfmt="{:.1f}") -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        cells = []
        for c in cols:
            v = r[c]
            cells.append(floatfmt.format(v) if isinstance(v, (float, np.floating)) else str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


# ------------------------------------------------------------------------------ calculs
def run_all(data_dir="data/raw", ref_path="data/raw/Curve_1.xlsx", ref_date="2026-12-04", loo=True):
    files = find_data_files(data_dir)
    ref = load_reference_curve(ref_path)
    markets = {d: load_egb_csv(p) for d, p in files.items()}
    d_ref = pd.Timestamp(ref_date).date()
    m = markets[d_ref]
    out = {"ref": ref, "markets": markets, "date": d_ref, "fits": {}, "cmp": {}, "loo": {}, "excluded": {}}
    for U in UNIVERSES:
        mk, excl = select(m, U)
        out["excluded"][U] = excl
        for name in methods.METHODS:
            r = methods.fit(name, mk)
            out["fits"][(U, name)] = r
            out["cmp"][(U, name)] = ev.compare_to_reference(r.curve, ref, mk)
            if loo:
                out["loo"][(U, name)] = ev.leave_one_out(name, mk, r)
    return out


def summary_table(res) -> pd.DataFrame:
    rows = []
    for (U, name), r in res["fits"].items():
        cmp = res["cmp"][(U, name)]
        zp = ev.zone_metrics(cmp, "Ecart_pair_bp")["MaxAbs_bp"]
        zz = ev.zone_metrics(cmp, "Ecart_zc_bp")["MaxAbs_bp"]
        core = cmp[cmp.Zone == ev.ZONE_COEUR]
        s = r.summary()
        loo = res["loo"].get((U, name))
        rows.append({
            "Univers": U, "Methode": name, "Famille": methods.METHODS[name][0],
            "N": s["n_obligations"],
            "Fit_RMSE_bp": s["RMSE_bp"], "Fit_Max_bp": s["Max_bp"],
            "LOO_RMSE_bp": float(np.sqrt(np.mean(loo.Erreur_LOO_bp ** 2))) if loo is not None else np.nan,
            "Rugosite_fwd": ev.forward_roughness(r.curve),
            "Ref_pair_1-30A_max_bp": zp.get(ev.ZONE_COEUR, np.nan),
            "Ref_pair_1-30A_rmse_bp": float(np.sqrt(np.mean(core.Ecart_pair_bp ** 2))),
            "Ref_ZC_1-30A_max_bp": zz.get(ev.ZONE_COEUR, np.nan),
            "Ref_pair_<1A_max_bp": zp.get(ev.ZONE_COURT, np.nan),
            "Ref_pair_50A_bp": float(cmp.loc[cmp["T"] == cmp["T"].max(), "Ecart_pair_bp"].iloc[0]),
        })
    return pd.DataFrame(rows)


# ------------------------------------------------------------------------------ figures
def fig_reference_nature(res, path):
    """Pourquoi la référence n'est pas une courbe ZC : ZC vs taux pair vs référence."""
    U, name = "filtre", "smoothing_spline"
    r = res["fits"][(U, name)]
    ref = res["ref"]
    t = np.linspace(0.1, 50, 400)
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
    ax[0].plot(t, r.curve.zero(t) * 100, color=SERIES[0], label="ZC modèle")
    ax[0].plot(t, r.curve.par(t) * 100, color=SERIES[1], label="Taux pair modèle")
    ax[0].scatter(r.market.maturities, r.market.ytm * 100, s=14, color=INK2, zorder=3, label="Rendements des OAT")
    ax[0].scatter(ref["T"], ref["Taux_%"], s=40, marker="D", facecolor="white", edgecolor=REF, zorder=4,
                  label="Référence 0#FRBMK=")
    ax[0].set(xlabel="Maturité (années)", ylabel="Taux (%)", title="Courbes au 04/12/2026 (spline de lissage, univers filtré)")
    ax[0].legend(loc="lower right")
    cmp = res["cmp"][(U, name)]
    x = np.arange(len(cmp))
    ax[1].axhspan(-10, 10, color="#f0f0f0", zorder=0)
    ax[1].plot(x, cmp["Ecart_zc_brut_bp"], color=SERIES[0], marker="o", ms=5, label="ZC modèle − référence")
    ax[1].plot(x, cmp["Ecart_pair_bp"], color=SERIES[1], marker="o", ms=5, label="Taux pair modèle − référence")
    ax[1].axhline(0, color=INK2, lw=0.8)
    ax[1].set_xticks(x, cmp["Tenor"])
    ax[1].set(ylabel="Écart (bp)", title="La référence se compare à un taux pair, pas à un ZC")
    ax[1].legend(loc="upper left")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def fig_curves(res, path, kind="zero", U="filtre"):
    fams = _families()
    t = np.linspace(0.05, 50, 500)
    ref = res["ref"]
    refzc = ev.ParBootstrapCurve(ref["T"], ref["Taux_%"])
    fig, axes = plt.subplots(1, len(fams), figsize=(4.0 * len(fams), 3.8), sharey=True)
    for ax, (fam, names) in zip(axes, fams):
        for i, n in enumerate(names):
            c = res["fits"][(U, n)].curve
            y = {"zero": c.zero(t), "forward": c.forward(t), "par": c.par(t)}[kind] * 100
            ax.plot(t, y, color=SERIES[i], lw=1.6 if kind != "forward" else 1.2, label=n)
        if kind == "zero":
            ax.plot(t, refzc.zero(t) * 100, color=INK2, lw=1, ls="--", label="ZC implicite réf.")
        elif kind == "par":
            ax.scatter(ref["T"], ref["Taux_%"], s=30, marker="D", facecolor="white", edgecolor=REF, zorder=4, label="Référence")
        ax.axvspan(0, res["fits"][(U, names[0])].market.maturities.min(), color="#f3f3f3", zorder=0)
        ax.axvspan(res["fits"][(U, names[0])].market.maturities.max(), 50, color="#f3f3f3", zorder=0)
        ax.set_title(fam)
        ax.set_xlabel("Maturité (années)")
        ax.legend(loc="lower right", fontsize=7.5)
    axes[0].set_ylabel({"zero": "Taux zéro-coupon actuariel (%)", "forward": "Forward instantané (%)",
                        "par": "Taux pair (%)"}[kind])
    if kind == "forward":
        axes[0].set_ylim(1, 8)
    else:
        axes[0].set_ylim(2.5, 6.0)
    fig.suptitle({"zero": "Courbes zéro-coupon", "forward": "Courbes forward instantanées",
                  "par": "Courbes de taux pair"}[kind] + f" — univers {U} — zones grisées = extrapolation", y=1.0)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def fig_ref_errors(res, path, col="Ecart_pair_bp"):
    names = list(methods.METHODS)
    fig, axes = plt.subplots(3, 3, figsize=(13, 8.5), sharey=True)
    for ax, n in zip(axes.ravel(), names):
        x = None
        for k, U in enumerate(UNIVERSES):
            cmp = res["cmp"][(U, n)]
            x = np.arange(len(cmp))
            ax.bar(x + (k - 0.5) * 0.4, np.clip(cmp[col], -60, 60), width=0.38, color=SERIES[k],
                   label=f"univers {U}", edgecolor="white", linewidth=0.5)
        ax.axhspan(-10, 10, color="#eeeeee", zorder=0)
        ax.axhline(0, color=INK2, lw=0.8)
        ax.set_xticks(x, res["cmp"][(UNIVERSES[0], n)]["Tenor"], fontsize=6.5, rotation=90)
        ax.set_title(n)
        ax.set_ylim(-40, 60)
    axes[0, 0].legend(loc="upper right", fontsize=7)
    for a in axes[:, 0]:
        a.set_ylabel("Écart (bp)")
    fig.suptitle("Écart à la référence (taux pair modèle − référence), bande grise = ±10 bp ; valeurs écrêtées à ±60 bp",
                 y=1.0)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def fig_residuals(res, path):
    names = list(methods.METHODS)
    fig, axes = plt.subplots(3, 3, figsize=(13, 8.5), sharey=True)
    for ax, n in zip(axes.ravel(), names):
        for k, U in enumerate(UNIVERSES):
            key = (U, n)
            if key in res["loo"]:
                d = res["loo"][key]
                ax.scatter(d["Maturite_ans"], d["Erreur_LOO_bp"], s=12 + 6 * k, color=SERIES[k],
                           edgecolor="white", linewidth=0.6, label=f"LOO univers {U}", zorder=3 - k)
        ax.axhline(0, color=INK2, lw=0.8)
        ax.set_title(n)
        ax.set_ylim(-30, 30)
    axes[0, 0].legend(fontsize=7)
    for a in axes[:, 0]:
        a.set_ylabel("Erreur hors échantillon (bp)")
    for a in axes[-1]:
        a.set_xlabel("Maturité (années)")
    fig.suptitle("Validation croisée « leave-one-out » : erreur de rendement sur l'OAT retirée de la calibration", y=1.0)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def fig_in_sample_residuals(res, path, U="complet"):
    names = [n for n in methods.METHODS if not n.startswith("bootstrap") and n != "smith_wilson"]
    fig, ax = plt.subplots(figsize=(10, 4))
    m = res["fits"][(U, names[0])].market
    for i, n in enumerate(names):
        ax.plot(m.maturities, res["fits"][(U, n)].yield_errors_bp, color=SERIES[i], marker="o", ms=4, lw=1, label=n)
    low = m.coupons < 1.0
    ax.scatter(m.maturities[low], np.full(low.sum(), -27), marker="^", color=INK2, s=25, label="OAT coupon < 1 %")
    excl = {e["ISIN"] for e in res["excluded"]["filtre"]}
    for j, isin in enumerate(m.isins):
        if isin in excl:
            ax.axvline(m.maturities[j], color="#cccccc", lw=4, zorder=0)
    ax.axhline(0, color=INK2, lw=0.8)
    ax.set(xlabel="Maturité (années)", ylabel="YTM modèle − YTM marché (bp)", ylim=(-30, 40),
           title="Résidus en échantillon (univers complet) ; barres grises = OAT écartées par le filtre statistique")
    ax.legend(ncol=3, fontsize=7.5, loc="upper left")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def fig_dates(stab: dict, path, name):
    fig, ax = plt.subplots(figsize=(8, 4))
    t = np.linspace(0.5, 45, 400)
    for i, (d, c) in enumerate(sorted(stab.items())):
        ax.plot(t, c.zero(t) * 100, color=SERIES[i], lw=1.5, label=d.strftime("%d/%m/%Y"))
    ax.set(xlabel="Maturité (années)", ylabel="Taux ZC actuariel (%)", title=f"Courbe ZC jour par jour — {name} (univers filtré)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


# ------------------------------------------------------------------------------ rapport
def build_report(out_dir="results", data_dir="data/raw", ref_path="data/raw/Curve_1.xlsx",
                 ref_date="2026-12-04", recommended="smoothing_spline", loo=True):
    out = Path(out_dir)
    (out / "figures").mkdir(parents=True, exist_ok=True)
    (out / "tables").mkdir(parents=True, exist_ok=True)
    (out / "courbes").mkdir(parents=True, exist_ok=True)
    res = run_all(data_dir, ref_path, ref_date, loo)
    ref, m = res["ref"], res["markets"][res["date"]]

    # --- tableaux
    summ = summary_table(res)
    summ.to_csv(out / "tables/synthese_methodes.csv", index=False)
    diag = ev.benchmark_diagnostic(m, ref)
    diag.to_csv(out / "tables/diagnostic_reference.csv", index=False)
    pd.DataFrame(res["excluded"]["filtre"]).to_csv(out / "tables/obligations_exclues.csv", index=False)
    for (U, n), cmp in res["cmp"].items():
        cmp.to_csv(out / f"tables/comparaison_ref_{U}_{n}.csv", index=False)
    for U in UNIVERSES:
        zc = pd.DataFrame({"T": TENOR_GRID})
        for n in methods.METHODS:
            zc[n] = res["fits"][(U, n)].curve.zero(TENOR_GRID) * 100
        zc.to_csv(out / f"courbes/zc_{res['date']:%Y%m%d}_toutes_methodes_{U}.csv", index=False)
        pair = pd.DataFrame({"Tenor": ref["Tenor"], "Ref_%": ref["Taux_%"]})
        for n in methods.METHODS:
            pair[n] = res["cmp"][(U, n)]["Ecart_pair_bp"].values
        pair.to_csv(out / f"tables/ecarts_pair_vs_ref_{U}.csv", index=False)
    # bond tables
    res["fits"][("filtre", recommended)].bond_table().to_csv(out / "tables/obligations_residus_recommandee.csv", index=False)

    # --- historique : méthode recommandée chaque jour
    stab_curves, stab_rows, excl_days = {}, [], {}
    for d, mk in sorted(res["markets"].items()):
        sub, ex = select(mk, "filtre")
        excl_days[d] = [e["ISIN"] for e in ex]
        r = methods.fit(recommended, sub)
        stab_curves[d] = r.curve
        tab = r.curve.table(TENOR_GRID)
        tab.to_csv(out / f"courbes/zc_{d:%Y%m%d}_{recommended}_filtre.csv", index=False)
        stab_rows.append({"Date": d, "N": len(sub), "Fit_RMSE_bp": r.summary()["RMSE_bp"],
                          **{f"ZC_{int(t) if t >= 1 else t}A_%": float(r.curve.zero(t) * 100) for t in (1, 2, 5, 10, 20, 30)}})
    stab = pd.DataFrame(stab_rows)
    stab.to_csv(out / "tables/historique_recommandee.csv", index=False)

    # --- figures
    fig_reference_nature(res, out / "figures/01_nature_reference.png")
    fig_curves(res, out / "figures/02_courbes_zc.png", "zero")
    fig_curves(res, out / "figures/03_courbes_pair.png", "par")
    fig_curves(res, out / "figures/04_forwards.png", "forward")
    fig_ref_errors(res, out / "figures/05_ecarts_reference.png")
    fig_in_sample_residuals(res, out / "figures/06_residus.png")
    if loo:
        fig_residuals(res, out / "figures/07_validation_croisee.png")
    fig_dates(stab_curves, out / "figures/08_historique.png", recommended)

    # --- markdown
    write_markdown(out / "RESULTATS.md", res, summ, diag, stab, recommended, excl_days)
    return res, summ


def write_markdown(path, res, summ, diag, stab, recommended, excl_days):
    ref = res["ref"]
    L = []
    L.append("# Résultats — courbes zéro-coupon OAT au 04/12/2026\n")
    L.append("> Fichier généré automatiquement par `python -m zcurve rapport` — ne pas éditer à la main.\n")
    L.append(f"Référence : `Curve_1.xlsx` — *{ref.attrs.get('description', '')}*. Données : "
             f"`EGB_Constits_261204.csv`, {len(res['markets'][res['date']])} OAT, règlement le "
             f"{res['markets'][res['date']].settlement:%d/%m/%Y}.\n")

    L.append("## 1. Nature de la courbe de référence\n")
    L.append("Pour chaque ténor, l'OAT de maturité voisine (±1,5 an) dont le rendement de marché est le plus proche "
             "de la référence. Les écarts de 0,5 à 2 bp (référence légèrement au-dessus : cotation *bid*) montrent que "
             "la référence est **la chaîne des rendements actuariels des OAT benchmark**, pas une courbe zéro-coupon :\n")
    L.append(_md_table(diag, "{:.4g}"))
    L.append("\n![nature](figures/01_nature_reference.png)\n")
    L.append("Conséquence : la comparaison pertinente est **taux pair du modèle vs référence** (même nature : "
             "rendement d'un titre couponné). Le ZC du modèle est aussi comparé au *ZC implicite de la référence* "
             "(référence bootstrappée comme une courbe de taux pair). Comparer un ZC brut à la référence "
             "donnerait un écart purement conventionnel qui croît avec la maturité (effet coupon).\n")

    L.append("## 2. Univers d'obligations\n")
    ex = pd.DataFrame(res["excluded"]["filtre"])
    L.append(f"* **complet** : {len(res['markets'][res['date']])} OAT.\n"
             f"* **filtre** : {len(res['markets'][res['date']]) - len(ex)} OAT ; exclusion statistique itérative "
             "(z-score robuste > 3 et écart > 4 bp aux résidus d'une spline de lissage), **sans utiliser la référence** :\n")
    L.append(_md_table(ex, "{:.2f}"))
    if len(ex):
        L.append(f"\nLes titres écartés sont des OAT à coupon bas (≤ {ex.Coupon.max():.2f} %) qui cotent « cher » par "
                 "rapport aux titres voisins : effet coupon / convexité et prime de liquidité bien connus sur les "
                 "titres anciens à faible coupon.\n")
    L.append("![résidus](figures/06_residus.png)\n")

    L.append("## 3. Synthèse des méthodes\n")
    L.append("Colonnes : `Fit` = erreur de rendement en échantillon ; `LOO` = erreur **hors échantillon** "
             "(chaque OAT retirée à tour de rôle) ; `Rugosite_fwd` = RMS de f''(t) sur 1-30 ans (bp/an², plus "
             "c'est bas plus les forwards sont lisses) ; `Ref_pair_1-30A` = écart taux pair − référence "
             "sur 1-30 ans ; `Ref_ZC_1-30A` = écart ZC − ZC implicite de la référence ; `<1A` et `50A` : zones extrapolées.\n")
    cols = ["Univers", "Methode", "N", "Fit_RMSE_bp", "LOO_RMSE_bp", "Rugosite_fwd", "Ref_pair_1-30A_max_bp",
            "Ref_pair_1-30A_rmse_bp", "Ref_ZC_1-30A_max_bp", "Ref_pair_<1A_max_bp", "Ref_pair_50A_bp"]
    L.append(_md_table(summ[cols]))
    L.append("\n![écarts](figures/05_ecarts_reference.png)\n")
    for U in UNIVERSES:
        tab = pd.read_csv(Path(path).parent / f"tables/ecarts_pair_vs_ref_{U}.csv")
        L.append(f"\n**Écarts taux pair − référence (bp), univers {U}**\n")
        L.append(_md_table(tab))
    L.append("\n## 4. Courbes\n")
    L.append("![zc](figures/02_courbes_zc.png)\n\n![pair](figures/03_courbes_pair.png)\n\n![fwd](figures/04_forwards.png)\n")
    L.append("## 5. Validation croisée\n")
    L.append("![loo](figures/07_validation_croisee.png)\n")
    L.append(f"## 6. Méthode recommandée sur les 5 dates : `{recommended}` (univers filtré)\n")
    L.append(_md_table(stab, "{:.3f}"))
    L.append("\nOAT exclues par le filtre selon la date : " +
             "; ".join(f"{d:%d/%m} : {len(v)}" for d, v in excl_days.items()) + "\n")
    L.append("![historique](figures/08_historique.png)\n")
    Path(path).write_text("\n".join(L), encoding="utf-8")
