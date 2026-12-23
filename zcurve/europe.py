"""Analyse multi-pays : les mêmes méthodes appliquées aux 10 emprunts d'État de la zone euro pour
lesquels ``Curve_1.xlsx`` fournit une courbe benchmark (FR, DE, IT, ES, PT, AT, BE, FI, IE, NL).

Pourquoi : la France seule (52 titres, une référence) ne permet ni de juger la robustesse d'une
méthode ni de distinguer ce qui relève du modèle de ce qui relève de la référence. Dix marchés aux
structures très différentes (66 Bunds très liquides, 94 BTP semestriels, 17 titres irlandais,
obligations centenaires autrichiennes…) donnent un banc d'essai beaucoup plus exigeant.

Sorties dans ``results/europe/`` : ``RESULTATS_EUROPE.md``, ``figures/``, ``tables/``, ``courbes/``.
Lancement : ``python -m zcurve europe`` (≈ 10 minutes, validation croisée de toutes les méthodes).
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
from .market import find_data_files, load_egb_csv, load_reference_curve, reference_countries  # noqa: E402
from .report import GRID, INK, INK2, REF, SERIES, _md_table  # noqa: E402
from .selection import UNIVERSES, select  # noqa: E402

NOMS = {"FR": "France", "DE": "Allemagne", "IT": "Italie", "ES": "Espagne", "PT": "Portugal",
        "AT": "Autriche", "BE": "Belgique", "FI": "Finlande", "IE": "Irlande", "NL": "Pays-Bas"}
BID_TOL = 2.0        # |référence − rendement du titre| max (bp) pour une identification jugée fiable
SMOOTH_MAX = 100.0   # rugosité max (bp/an²) pour qu'une courbe soit jugée exploitable (forwards lisses)


# ------------------------------------------------------------------------------ contrôles
def controle_conventions(path, countries) -> pd.DataFrame:
    """Reproduction des données du fichier, pays par pays (aucune courbe en jeu)."""
    rows = []
    for c in countries:
        m = load_egb_csv(path, c)
        fy = np.array([b.file_yield for b in m.bonds])
        ytm_err = np.abs(m.ytm * 100 - fy) * 100
        # FI : la colonne AnnualYield vaut (1 + y/2)² - 1 (étiquetage du fichier), SemiAnnualYield = y
        raw = pd.read_csv(path).set_index("ISIN")
        semi = raw.loc[m.isins, "SemiAnnualYield"].values
        ytm_err = np.minimum(ytm_err, np.abs(m.ytm * 100 - semi) * 100)
        acc_err = np.abs([b.accrued_model() - b.accrued for b in m.bonds])
        rows.append({
            "Pays": c, "N_titres": len(m), "Frequence": m.frequency,
            "Maturite_min": round(float(m.maturities.min()), 2), "Maturite_max": round(float(m.maturities.max()), 2),
            "Premiers_coupons_irreguliers": int(sum(b.accrual_start is not None for b in m.bonds)),
            "Paiements_ajustes": bool(m.bonds[0].adjust_payments),
            "Jumeaux_retires": len(m.twins),
            "Ecart_YTM_max_bp": float(ytm_err.max()), "Ecart_couru_max": float(acc_err.max()),
        })
    return pd.DataFrame(rows)


def prime_verte(path) -> pd.DataFrame:
    """Bunds verts jumeaux : rendement du vert − rendement du conventionnel (même coupon, même échéance)."""
    full = load_egb_csv(path, "DE", drop_twins=False)
    by = {b.isin: (b, y) for b, y in zip(full.bonds, full.ytm)}
    twins = load_egb_csv(path, "DE").twins
    rows = []
    for _, t in twins.iterrows():
        b_g, y_g = by[t["ISIN"]]
        conv = [(b, y) for b, y in by.values() if b.isin != b_g.isin and b.coupon == b_g.coupon
                and b.maturity == b_g.maturity][0]
        rows.append({"ISIN_vert": b_g.isin, "ISIN_conventionnel": conv[0].isin, "Coupon": b_g.coupon,
                     "Echeance": b_g.maturity, "Maturite_ans": round((b_g.maturity - b_g.settlement).days / 365, 2),
                     "YTM_vert_%": y_g * 100, "YTM_conv_%": conv[1] * 100,
                     "Prime_verte_bp": (y_g - conv[1]) * 1e4})
    return pd.DataFrame(rows).sort_values("Maturite_ans")


# ------------------------------------------------------------------------------ calculs
def run(path, ref_path, countries, loo=True, log=print):
    out = {"markets": {}, "refs": {}, "sel": {}, "excl": {}, "fits": {}, "cmp": {}, "loo": {}}
    for c in countries:
        m = load_egb_csv(path, c)
        out["markets"][c] = m
        out["refs"][c] = load_reference_curve(ref_path, c)
        for U in UNIVERSES:
            mk, excl = select(m, U)
            out["sel"][(c, U)], out["excl"][(c, U)] = mk, excl
            for name in methods.METHODS:
                r = methods.fit(name, mk)
                out["fits"][(c, U, name)] = r
                out["cmp"][(c, U, name)] = ev.compare_to_reference(r.curve, out["refs"][c], mk)
                if loo and U == "filtre":
                    out["loo"][(c, U, name)] = ev.leave_one_out(name, mk, r)
        log(f"  {c} : {len(m)} titres, {len(out['excl'][(c, 'filtre')])} exclus par le filtre")
    return out


def synthese(res) -> pd.DataFrame:
    rows = []
    for (c, U, name), r in res["fits"].items():
        cmp = res["cmp"][(c, U, name)]
        core = cmp[cmp.Zone == ev.ZONE_COEUR].Ecart_pair_bp
        short = cmp[cmp.Zone == ev.ZONE_COURT].Ecart_pair_bp
        long_ = cmp[cmp.Zone == ev.ZONE_LONG].Ecart_pair_bp
        loo = res["loo"].get((c, U, name))
        rows.append({
            "Pays": c, "Univers": U, "Methode": name, "Famille": methods.METHODS[name][0],
            "N": len(r.market), "Fit_RMSE_bp": r.summary()["RMSE_bp"],
            "LOO_RMSE_bp": float(np.sqrt(np.mean(loo.Erreur_LOO_bp ** 2))) if loo is not None else np.nan,
            "Rugosite_fwd": ev.forward_roughness(r.curve, 1.0, min(30.0, float(r.market.maturities.max()) - 0.25)),
            "Coeur_max_bp": float(core.abs().max()), "Coeur_rmse_bp": float(np.sqrt(np.mean(core ** 2))),
            "Court_max_bp": float(short.abs().max()) if len(short) else np.nan,
            "Long_max_bp": float(long_.abs().max()) if len(long_) else np.nan,
        })
    return pd.DataFrame(rows)


def classement(summ: pd.DataFrame) -> pd.DataFrame:
    """Classement des méthodes sur les 10 pays (univers filtré) : critère principal = erreur hors
    échantillon moyenne (la référence n'intervient pas dans le choix)."""
    f = summ[summ.Univers == "filtre"]
    g = f.groupby("Methode")
    t = pd.DataFrame({
        "Famille": g.Famille.first(),
        "LOO_moyen_bp": g.LOO_RMSE_bp.mean(), "LOO_pire_pays_bp": g.LOO_RMSE_bp.max(),
        "Rugosite_mediane": g.Rugosite_fwd.median(),
        "Coeur_rmse_moyen_bp": g.Coeur_rmse_bp.mean(), "Coeur_max_moyen_bp": g.Coeur_max_bp.mean(),
        "Pays_coeur_max_<10bp": g.Coeur_max_bp.apply(lambda x: int((x < 10).sum())),
    }).sort_values("LOO_moyen_bp")
    t["Exploitable"] = np.where(t.Rugosite_mediane < SMOOTH_MAX, "oui", "non (forwards en dents de scie)")
    return t.reset_index()


def recommandee(cls: pd.DataFrame) -> str:
    ok = cls[cls.Exploitable == "oui"]
    return str(ok.sort_values("LOO_moyen_bp").Methode.iloc[0])


def decomposition_benchmark(res, name, window=1.0) -> pd.DataFrame:
    """Sépare, ténor par ténor, l'écart au ténor nominal en (a) erreur du modèle sur le titre
    benchmark et (b) effet du décalage de maturité du benchmark.

    La référence étant la chaîne des rendements des titres benchmark (voir la doc), on identifie
    pour chaque ténor le titre de maturité ±``window`` an dont le rendement de marché est le plus
    proche de la référence. **Attention** : cette identification utilise la référence ; c'est un
    outil de diagnostic, pas un critère d'évaluation ni de calibration."""
    rows = []
    for c, m in res["markets"].items():
        ref = res["refs"][c]
        excluded = {e["ISIN"] for e in res["excl"][(c, "filtre")]}
        curve = res["fits"][(c, "filtre", name)].curve
        cmp = res["cmp"][(c, "filtre", name)].set_index("Tenor")
        for _, r in ref.iterrows():
            if r["T"] < 1 or r["T"] > m.maturities.max() + window:
                continue
            near = np.flatnonzero(np.abs(m.maturities - r["T"]) <= window)
            if near.size == 0:
                continue
            j = near[np.argmin(np.abs(m.ytm[near] * 100 - r["Taux_%"]))]
            one = m.subset([j])
            y_mod = one.bonds[0].yield_from_price(curve.price(one)[0]) * 100
            nominal = float(cmp.loc[r["Tenor"], "Ecart_pair_bp"])
            titre = (y_mod - r["Taux_%"]) * 100
            rows.append({"Pays": c, "Tenor": r["Tenor"], "T": r["T"], "Ref_%": r["Taux_%"],
                         "Benchmark": m.isins[j], "Maturite_benchmark": round(float(m.maturities[j]), 2),
                         "Coupon": m.coupons[j], "YTM_marche_%": m.ytm[j] * 100,
                         "Bid_vs_marche_bp": (r["Taux_%"] - m.ytm[j] * 100) * 100,
                         "Ecart_nominal_bp": nominal, "Ecart_titre_benchmark_bp": titre,
                         "Effet_maturite_coupon_bp": nominal - titre,
                         "Exclu_par_filtre": m.isins[j] in excluded,
                         "Identification_fiable": abs(r["Taux_%"] - m.ytm[j] * 100) * 100 <= BID_TOL})
    d = pd.DataFrame(rows)
    d["Retenu"] = d.Identification_fiable & ~d.Exclu_par_filtre
    return d


def spreads_vs(res, name, base="DE", grid=np.arange(1, 31)) -> pd.DataFrame:
    zb = res["fits"][(base, "filtre", name)].curve.zero(grid)
    out = {"T": grid}
    for c in res["markets"]:
        if c != base:
            out[c] = (res["fits"][(c, "filtre", name)].curve.zero(grid) - zb) * 1e4
    return pd.DataFrame(out)


def historique(files, countries, name, tenors=(2, 5, 10, 30)) -> pd.DataFrame:
    rows = []
    for d, p in sorted(files.items()):
        for c in countries:
            mk, excl = select(load_egb_csv(p, c), "filtre")
            r = methods.fit(name, mk)
            rows.append({"Date": d, "Pays": c, "N": len(mk), "Exclus": len(excl),
                         "Fit_RMSE_bp": r.summary()["RMSE_bp"],
                         **{f"ZC_{t}A_%": float(r.curve.zero(t) * 100) for t in tenors}})
    return pd.DataFrame(rows)


# ------------------------------------------------------------------------------ figures
def fig_courbes(res, name, path):
    cs = list(res["markets"])
    fig, axes = plt.subplots(2, 5, figsize=(16, 6.4), sharey=True)
    for ax, c in zip(axes.flat, cs):
        m, ref = res["markets"][c], res["refs"][c]
        r = res["fits"][(c, "filtre", name)]
        tmax = max(m.maturities.max(), ref["T"].max())
        t = np.linspace(0.08, min(tmax, 60), 300)
        ax.axvspan(0, m.maturities.min(), color="#f3f3f3", zorder=0)
        ax.plot(t, r.curve.zero(t) * 100, color=SERIES[0], lw=1.6, label="ZC")
        ax.plot(t, r.curve.par(t, m.frequency) * 100, color=SERIES[1], lw=1.4, label="Taux pair")
        ax.scatter(m.maturities, m.ytm * 100, s=7, color=INK2, zorder=3, label="Rendements des titres")
        rr = ref[ref["T"] <= 60]
        ax.scatter(rr["T"], rr["Taux_%"], s=22, marker="D", facecolor="white", edgecolor=REF, zorder=4,
                   label="Référence benchmark")
        ax.set_title(f"{NOMS.get(c, c)} ({len(r.market)} titres)", fontsize=9.5)
        ax.set_xlim(0, min(tmax, 60) + 1)
    for ax in axes[:, 0]:
        ax.set_ylabel("Taux (%)")
    for ax in axes[1]:
        ax.set_xlabel("Maturité (années)")
    axes[0, 0].legend(fontsize=7, loc="lower right")
    fig.suptitle(f"Courbes au 04/12/2026 — méthode `{name}`, univers filtré (zone grise : avant le premier titre)",
                 fontsize=11)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def fig_heatmap(res, name, path):
    from matplotlib.colors import TwoSlopeNorm
    cs = list(res["markets"])
    tenors = ["1M", "3M", "6M", "9M", "1Y", "2Y", "3Y", "4Y", "5Y", "6Y", "7Y", "8Y", "9Y", "10Y",
              "15Y", "20Y", "25Y", "30Y", "40Y", "50Y", "60Y", "95Y"]
    M = np.full((len(cs), len(tenors)), np.nan)
    for i, c in enumerate(cs):
        cmp = res["cmp"][(c, "filtre", name)].set_index("Tenor")
        for j, t in enumerate(tenors):
            if t in cmp.index:
                M[i, j] = cmp.loc[t, "Ecart_pair_bp"]
    fig, ax = plt.subplots(figsize=(14, 4.6))
    im = ax.imshow(np.clip(M, -40, 40), cmap="RdBu_r", norm=TwoSlopeNorm(0, -40, 40), aspect="auto")
    for i in range(M.shape[0]):
        for j in range(M.shape[1]):
            if np.isfinite(M[i, j]):
                v = M[i, j]
                ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=7,
                        color="white" if abs(v) > 25 else INK, fontweight="bold" if abs(v) >= 10 else "normal")
    ax.set_xticks(range(len(tenors)), tenors)
    ax.set_yticks(range(len(cs)), [NOMS.get(c, c) for c in cs])
    ax.grid(False)
    ax.axvline(3.5, color=INK, lw=1)
    ax.text(1.5, -0.8, "< 1 an : extrapolé", ha="center", fontsize=8, color=INK2)
    fig.colorbar(im, ax=ax, label="Taux pair modèle − référence (bp)", shrink=0.85)
    ax.set_title(f"Écart à la référence par pays et ténor — `{name}`, univers filtré (gras : |écart| ≥ 10 bp)")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def fig_methodes(summ, cls, path):
    f = summ[summ.Univers == "filtre"]
    order = list(cls.Methode)
    cs = list(dict.fromkeys(f.Pays))
    fig, ax = plt.subplots(1, 2, figsize=(14, 4.8), sharey=True)
    for k, (col, title, xmax) in enumerate([("LOO_RMSE_bp", "Erreur hors échantillon (LOO, bp)", 12),
                                            ("Coeur_rmse_bp", "Écart à la référence 1-30 ans (RMSE, bp)", 12)]):
        a = ax[k]
        for i, mth in enumerate(order):
            v = f[f.Methode == mth].set_index("Pays")[col].reindex(cs)
            a.scatter(np.clip(v, 0, xmax), np.full(len(v), i), s=18, color=INK2, alpha=0.45, zorder=2)
            a.scatter(min(v.mean(), xmax), i, s=70, color=SERIES[0], marker="|", linewidths=3, zorder=3)
        a.set_title(title)
        a.set_xlim(0, xmax)
        a.set_yticks(range(len(order)), order)
        a.invert_yaxis()
    ax[0].text(0.98, 0.02, "points : pays ; trait : moyenne (valeurs écrêtées)", transform=ax[0].transAxes,
               ha="right", fontsize=7.5, color=INK2)
    fig.suptitle("Méthodes sur les 10 pays (univers filtré), classées par erreur hors échantillon moyenne", fontsize=11)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def fig_spreads(spr, path):
    cs = [c for c in spr.columns if c != "T"]
    cs = sorted(cs, key=lambda c: -spr[c].iloc[9])
    fig, axes = plt.subplots(3, 3, figsize=(12, 7.5), sharex=True, sharey=True)
    for ax, c in zip(axes.flat, cs):
        for o in cs:
            ax.plot(spr["T"], spr[o], color=GRID, lw=1, zorder=1)
        ax.plot(spr["T"], spr[c], color=SERIES[0], lw=2, zorder=3)
        ax.axhline(0, color=INK2, lw=0.7)
        ax.set_title(f"{NOMS.get(c, c)} : {spr[c].iloc[9]:.0f} bp à 10 ans", fontsize=9)
    for ax in axes[-1]:
        ax.set_xlabel("Maturité (années)")
    for ax in axes[:, 0]:
        ax.set_ylabel("Spread ZC vs Bund (bp)")
    fig.suptitle("Spreads zéro-coupon contre l'Allemagne (en gris : les autres pays)", fontsize=11)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def fig_decomposition(dec, path):
    cs = list(dict.fromkeys(dec.Pays))
    a = dec.groupby("Pays").Ecart_nominal_bp.apply(lambda x: x.abs().max()).reindex(cs)
    b = dec[dec.Retenu].groupby("Pays").Ecart_titre_benchmark_bp.apply(lambda x: x.abs().max()).reindex(cs)
    x = np.arange(len(cs))
    fig, ax = plt.subplots(figsize=(11, 3.8))
    ax.axhspan(0, 10, color="#f0f0f0", zorder=0)
    ax.bar(x - 0.2, a, 0.38, color=SERIES[1], label="taux pair au ténor nominal − référence")
    ax.bar(x + 0.2, b, 0.38, color=SERIES[0], label="rendement modèle du titre benchmark − référence (identifications fiables)")
    for xi, (va, vb) in enumerate(zip(a, b)):
        ax.text(xi - 0.2, va + 0.3, f"{va:.1f}", ha="center", fontsize=7.5)
        ax.text(xi + 0.2, vb + 0.3, f"{vb:.1f}", ha="center", fontsize=7.5)
    ax.set_xticks(x, [NOMS.get(c, c) for c in cs])
    ax.set_ylabel("Écart max sur 1 an → dernier titre (bp)")
    ax.set_title("Écart max à la référence, avant / après prise en compte de la maturité et du coupon réels du benchmark")
    ax.legend(loc="upper right", fontsize=8)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


# ------------------------------------------------------------------------------ rapport
def build(out_dir="results/europe", data_dir="data/raw", ref_path="data/raw/Curve_1.xlsx",
          ref_date="2026-12-04", loo=True, log=print):
    out = Path(out_dir)
    for d in ("figures", "tables", "courbes"):
        (out / d).mkdir(parents=True, exist_ok=True)
    files = find_data_files(data_dir)
    path = files[pd.Timestamp(ref_date).date()]
    countries = reference_countries(ref_path)
    log(f"Pays : {', '.join(countries)}")

    ctrl = controle_conventions(path, countries)
    ctrl.to_csv(out / "tables/controle_conventions.csv", index=False)
    green = prime_verte(path)
    green.to_csv(out / "tables/prime_verte_bunds.csv", index=False)

    res = run(path, ref_path, countries, loo=loo, log=log)
    summ = synthese(res)
    summ.to_csv(out / "tables/synthese_pays_methodes.csv", index=False)
    cls = classement(summ)
    cls.to_csv(out / "tables/classement_methodes.csv", index=False)
    name = recommandee(cls) if loo else "smoothing_spline"
    log(f"Méthode retenue : {name}")

    excl = pd.concat([pd.DataFrame(res["excl"][(c, "filtre")]).assign(Pays=c) for c in countries
                      if res["excl"][(c, "filtre")]], ignore_index=True)
    excl.to_csv(out / "tables/obligations_exclues.csv", index=False)
    dec = decomposition_benchmark(res, name)
    dec.to_csv(out / "tables/decomposition_benchmark.csv", index=False)
    spr = spreads_vs(res, name)
    spr.to_csv(out / "tables/spreads_zc_vs_bund.csv", index=False)
    gaps = pd.concat([res["cmp"][(c, "filtre", name)][["Tenor", "Ecart_pair_bp"]].set_index("Tenor")
                      .rename(columns={"Ecart_pair_bp": c}) for c in countries], axis=1)
    gaps.to_csv(out / "tables/ecarts_pair_vs_ref_recommandee.csv")
    grid = np.array([0.5, 1, 2, 3, 5, 7, 10, 15, 20, 25, 30, 40, 50])
    for c in countries:
        res["fits"][(c, "filtre", name)].curve.table(grid).to_csv(out / f"courbes/zc_20261204_{c}_{name}_filtre.csv",
                                                                index=False)
    hist = historique(files, countries, name)
    hist.to_csv(out / "tables/historique_pays.csv", index=False)

    fig_courbes(res, name, out / "figures/01_courbes_pays.png")
    fig_heatmap(res, name, out / "figures/02_ecarts_pays.png")
    fig_methodes(summ, cls, out / "figures/03_methodes_pays.png")
    fig_decomposition(dec, out / "figures/04_decomposition_benchmark.png")
    fig_spreads(spr, out / "figures/05_spreads_bund.png")
    write_markdown(out / "RESULTATS_EUROPE.md", ctrl, green, summ, cls, name, excl, dec, spr, hist, res)
    log(f"Rapport : {out / 'RESULTATS_EUROPE.md'}")
    return res, summ, cls


def write_markdown(path, ctrl, green, summ, cls, name, excl, dec, spr, hist, res):
    L = ["# Résultats multi-pays — 10 courbes d'État de la zone euro au 04/12/2026\n",
         "> Fichier généré automatiquement par `python -m zcurve europe` — ne pas éditer à la main.\n",
         "Mêmes méthodes, même critère, même filtre que pour la France ; chaque pays est comparé à sa propre "
         "courbe benchmark (`Curve_1.xlsx`, chaînes `0#XXBMK=`).\n"]

    L.append("## 1. Données et conventions\n")
    L.append("Chaque rendement et chaque coupon couru du fichier est recalculé à partir de l'échéancier reconstruit. "
             "Conventions ajoutées pour les nouveaux pays : coupons semestriels (BTP), premiers coupons courts ou "
             "longs (déduits du coupon couru publié), paiements ajustés au jour ouvré suivant (IT, ES), "
             "titres jumeaux retirés (Bunds verts).\n")
    L.append(_md_table(ctrl, "{:.3g}"))
    L.append("\n`Ecart_YTM_max_bp` : écart max entre notre rendement et celui du fichier. Pour la Finlande, la colonne "
             "`AnnualYield` contient en fait (1 + y/2)² − 1 et `SemiAnnualYield` le rendement annuel y : "
             "on compare donc à la colonne qui correspond.\n")
    L.append("**Prime verte des Bunds jumeaux** (rendement du titre vert − rendement du titre conventionnel de même "
             "coupon et même échéance) :\n")
    L.append(_md_table(green[["ISIN_vert", "Coupon", "Echeance", "Maturite_ans", "Prime_verte_bp"]], "{:.2f}"))
    L.append(f"\nPrime moyenne : **{green.Prime_verte_bp.mean():.1f} bp**. Les titres verts sont retirés de la "
             "calibration : leurs flux sont identiques à ceux du titre conventionnel (un ajustement exact serait "
             "impossible) et leur écart de prix n'est pas une information de courbe.\n")

    L.append("## 2. La référence est une courbe de rendements de titres benchmark, dans les 10 pays\n")
    b = dec.groupby("Pays").Bid_vs_marche_bp.agg(lambda x: np.median(np.abs(x)))
    L.append("Pour chaque ténor, il existe un titre de maturité proche (± 1 an) dont le rendement de marché égale la "
             "référence à quelques dixièmes de bp près (médiane de |référence − rendement du titre| par pays : "
             + ", ".join(f"{c} {v:.1f}" for c, v in b.items()) + " bp). Le diagnostic fait sur la France se "
             "généralise : la référence est la chaîne des rendements actuariels (annuels) des titres benchmark, cotés "
             "*bid*, pas une courbe zéro-coupon. Les BTP italiens sont cotés en rendement annuel comme les autres.\n")
    L.append("Conséquence nouvelle, visible seulement avec plusieurs pays : le titre benchmark d'un ténor n'a pas "
             "toujours la maturité du ténor (le « 2Y » belge est un titre de 2,9 ans, le « 4Y » allemand un titre de "
             "3,2 ans, le « 1Y » autrichien un titre de 1,9 an). Là où la courbe est pentue, cela crée à lui seul "
             "plus de 10 bp d'écart au ténor nominal, quelle que soit la méthode.\n")

    L.append("## 3. Choix de la méthode sur 10 marchés\n")
    L.append("Critère principal : l'erreur **hors échantillon** (chaque titre retiré à tour de rôle) moyenne sur les "
             f"10 pays ; seules les méthodes aux forwards lisses (rugosité médiane < {SMOOTH_MAX:.0f} bp/an²) sont "
             "jugées exploitables. La référence n'intervient pas dans ce choix.\n")
    L.append(_md_table(cls, "{:.2f}"))
    L.append(f"\n**Méthode retenue : `{name}`.**\n")
    L.append("![méthodes](figures/03_methodes_pays.png)\n")

    L.append("## 4. Écarts à la référence\n")
    f = summ[(summ.Univers == "filtre") & (summ.Methode == name)].set_index("Pays")
    tab = f[["N", "Fit_RMSE_bp", "LOO_RMSE_bp", "Coeur_max_bp", "Coeur_rmse_bp", "Court_max_bp", "Long_max_bp"]].reset_index()
    L.append(f"Méthode `{name}`, univers filtré. `Coeur` = de 1 an au dernier titre ; `Court` = moins d'un an "
             "(extrapolé, aucun titre) ; `Long` = ténors au-delà du dernier titre (extrapolés).\n")
    L.append(_md_table(tab, "{:.1f}"))
    L.append("\n![écarts](figures/02_ecarts_pays.png)\n")
    L.append("**Décomposition.** En comparant la référence au rendement modèle *du titre benchmark lui-même* "
             "(même maturité, même coupon), l'écart au ténor nominal se sépare en erreur du modèle et effet de "
             "maturité/coupon du benchmark. L'identification du benchmark utilise la référence (titre voisin au "
             "rendement le plus proche) : c'est un diagnostic, pas un critère de calibration.\n")
    g, gr = dec.groupby("Pays"), dec[dec.Retenu].groupby("Pays")
    d2 = pd.DataFrame({"Tenors": g.size(), "Retenus": gr.size(),
                       "Ecart_nominal_max_bp": g.Ecart_nominal_bp.apply(lambda x: x.abs().max()),
                       "Ecart_titre_benchmark_max_bp": gr.Ecart_titre_benchmark_bp.apply(lambda x: x.abs().max()),
                       "Ecart_titre_benchmark_rmse_bp": gr.Ecart_titre_benchmark_bp.apply(lambda x: np.sqrt(np.mean(x ** 2))),
                       }).reindex(list(res["markets"])).reset_index()
    L.append(f"Sont écartés de cette décomposition les ténors dont l'identification n'est pas fiable (|référence − "
             f"rendement du titre| > {BID_TOL:.0f} bp) et ceux dont le benchmark est un titre exclu par le filtre :\n")
    L.append(_md_table(d2, "{:.1f}"))
    odd = dec[~dec.Retenu]
    if len(odd):
        L.append("\nTénors écartés :\n")
        L.append(_md_table(odd[["Pays", "Tenor", "Benchmark", "Coupon", "Maturite_benchmark", "Bid_vs_marche_bp",
                                "Exclu_par_filtre", "Ecart_nominal_bp", "Ecart_titre_benchmark_bp"]], "{:.1f}"))
        L.append("\nQuand le benchmark est un titre exclu par le filtre (OAT 0,75 % 2052, OT portugaise 1,15 % 2042…), "
                 "la référence contient la prime propre à ce titre (coupon bas, convexité, rareté) que la courbe "
                 "écarte délibérément : l'écart au ténor y est structurel, pas une erreur de courbe.\n")
    L.append("\n![décomposition](figures/04_decomposition_benchmark.png)\n")
    L.append("La règle de sélection des benchmarks n'est pas reconstituable sans la référence : choisir l'émission la "
             "plus récente proche du ténor (date de première émission du fichier) ne retrouve le benchmark que dans "
             "un cas sur deux environ, moins bien que la maturité la plus proche. La comparaison officielle reste donc "
             "celle au ténor nominal.\n")

    L.append("## 5. Courbes\n")
    L.append("![courbes](figures/01_courbes_pays.png)\n")
    L.append("**Titres exclus par le filtre** (z robuste > 3 et écart > 4 bp aux résidus d'une spline de lissage) :\n")
    L.append(_md_table(excl[["Pays", "ISIN", "Coupon", "Maturite_ans", "Ecart_bp", "z_robuste"]], "{:.2f}"))

    L.append("\n## 6. Spreads contre l'Allemagne\n")
    s = spr.set_index("T").loc[[2, 5, 10, 20, 30]].T.reset_index().rename(columns={"index": "Pays"})
    s.columns = ["Pays"] + [f"{t}A_bp" for t in [2, 5, 10, 20, 30]]
    L.append(_md_table(s, "{:.0f}"))
    L.append("\n![spreads](figures/05_spreads_bund.png)\n")

    L.append("## 7. Stabilité sur les 5 dates\n")
    h = hist.pivot_table(index="Pays", columns="Date", values="Fit_RMSE_bp").reindex(list(res["markets"]))
    h.columns = [f"{d:%d/%m}" for d in h.columns]
    L.append("Erreur d'ajustement (RMSE, bp) de la méthode retenue, univers filtré, chaque jour :\n")
    L.append(_md_table(h.reset_index(), "{:.2f}"))
    d10 = hist.pivot_table(index="Date", columns="Pays", values="ZC_10A_%").diff().abs() * 100
    L.append("\nVariation quotidienne moyenne du ZC 10 ans (bp) : " +
             ", ".join(f"{c} {d10[c].mean():.1f}" for c in res["markets"]) + ".\n")
    Path(path).write_text("\n".join(L), encoding="utf-8")
