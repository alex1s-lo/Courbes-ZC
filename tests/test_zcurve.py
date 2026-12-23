"""Tests de l'outil maison. Lancement : ``python -m pytest -q``."""
from pathlib import Path

import numpy as np
import pytest

from zcurve import evaluation as ev
from zcurve import methods
from zcurve.curve import FunctionCurve
from zcurve.market import Bond, load_egb_csv, load_reference_curve
from zcurve.selection import select

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/raw/EGB_Constits_261204.csv"
REF = ROOT / "data/raw/Curve_1.xlsx"


@pytest.fixture(scope="module")
def market():
    return load_egb_csv(DATA)


@pytest.fixture(scope="module")
def ref():
    return load_reference_curve(REF)


# ---------------------------------------------------------------- données & conventions
def test_load(market, ref):
    assert len(market) == 52
    assert market.settlement.isoformat() == "2026-12-08"
    assert len(ref) == 19 and ref["T"].iloc[-1] == 50


def test_ytm_matches_file(market):
    """Notre YTM ICMA reproduit la colonne AnnualYield (arrondie à 3 décimales)."""
    file_y = np.array([b.file_yield for b in market.bonds])
    assert np.max(np.abs(market.ytm * 100 - file_y)) < 0.0006


def test_cashflow_matrix(market):
    # somme des flux = 100 + coupons restants
    for i, b in enumerate(market.bonds):
        n = len(b.coupon_dates())
        assert market.C[i].sum() == pytest.approx(100 + n * b.coupon)


def test_flat_curve_prices_at_yield():
    """Sur une courbe plate à y (actuariel), le prix d'un titre au pair-coupon = sa formule de rendement."""
    from datetime import date
    b = Bond("X", 4.0, date(2036, 12, 8), 100.0, 0.0, date(2026, 12, 8))
    y = 0.04
    c = FunctionCurve(lambda t: np.full_like(t, np.log1p(y)))
    # coupons exactement annuels depuis le règlement => exposants entiers, ACT/365 ≈ ACT/ACT
    p_curve = sum(cf * c.df(np.array([(d - b.settlement).days / 365]))[0] for d, cf in zip(*b.cashflows()))
    # écart résiduel dû aux années bissextiles (ACT/365 vs exposants entiers ICMA) : ~3e-4
    assert p_curve == pytest.approx(b.price_from_yield(y), rel=5e-4)
    assert b.price_from_yield(y) == pytest.approx(100.0, abs=1e-9)


def test_par_rate_of_flat_curve():
    c = FunctionCurve(lambda t: np.full_like(t, np.log1p(0.035)))
    assert c.par(10.0) == pytest.approx(0.035, abs=1e-10)
    assert c.zero(7.3) == pytest.approx(0.035, abs=1e-12)


# --------------------------------------------------------------------------- méthodes
@pytest.mark.parametrize("name", [n for n in methods.METHODS if n.startswith("bootstrap")] + ["smith_wilson"])
def test_exact_methods_reprice(market, name):
    r = methods.fit(name, market)
    assert np.max(np.abs(r.yield_errors_bp)) < 1e-3


@pytest.mark.parametrize("name", list(methods.METHODS))
def test_curve_sanity(market, name):
    r = methods.fit(name, select(market, "filtre")[0])
    t = np.linspace(0.1, 50, 200)
    d = r.curve.df(t)
    assert np.all(d > 0) and np.all(d < 1)
    assert r.curve.df(np.array([0.0]))[0] == pytest.approx(1.0, abs=1e-6)
    z = r.curve.zero(np.array([2.0, 10.0, 30.0]))
    assert np.all((z > 0.02) & (z < 0.07))


@pytest.mark.parametrize("name", ["mcculloch", "smoothing_spline", "svensson", "nelson_siegel"])
def test_smooth_methods_fit_quality(market, name):
    r = methods.fit(name, select(market, "filtre")[0])
    assert r.summary()["RMSE_bp"] < 10


def test_reference_par_bootstrap_roundtrip():
    """Bootstrapper une courbe de taux pair puis recalculer les taux pair redonne l'entrée."""
    T = np.array([1, 2, 3, 5, 10, 20, 30.0])
    r = np.array([3.0, 3.2, 3.4, 3.8, 4.4, 4.9, 5.0])
    c = ev.ParBootstrapCurve(T, r)
    assert np.allclose(c.par(T) * 100, r, atol=1e-8)


def test_filter_does_not_use_reference(market):
    sub, excl = select(market, "filtre")
    assert 0 < len(excl) < 10
    assert sub.isins[0] == market.isins[0] and sub.isins[-1] == market.isins[-1]


def test_recommended_within_10bp_on_core(market, ref):
    """Méthode recommandée : écart taux pair − référence < 10 bp sur la zone couverte par les OAT (1-30 ans)."""
    sub, _ = select(market, "filtre")
    cmp = ev.compare_to_reference(methods.fit("smoothing_spline", sub).curve, ref, sub)
    core = cmp[cmp.Zone == ev.ZONE_COEUR]
    assert np.abs(core["Ecart_pair_bp"]).max() < 10


# ---------------------------------------------------------------- multi-pays (Curve_1 à 10 colonnes)
PAYS = ["FR", "DE", "IT", "ES", "PT", "AT", "BE", "FI", "IE", "NL"]


def test_reference_multi_pays():
    from zcurve.market import reference_countries
    assert reference_countries(REF) == PAYS
    de = load_reference_curve(REF, "DE")
    assert "0#DEBMK=" in de.attrs["description"] and len(de) == 18   # 40Y, 50Y, 60Y, 95Y absents
    at = load_reference_curve(REF, "AT")
    assert at["T"].max() == 95


@pytest.mark.parametrize("pays", PAYS)
def test_conventions_multi_pays(pays):
    """Échéanciers reconstruits (semestriel, coupons irréguliers, paiements ajustés) : le coupon couru
    et le rendement du fichier sont reproduits pour chaque pays."""
    import pandas as pd
    m = load_egb_csv(DATA, pays)
    acc = np.abs([b.accrued_model() - b.accrued for b in m.bonds])
    assert acc.max() < 1e-3
    raw = pd.read_csv(DATA).set_index("ISIN").loc[m.isins]
    err = np.minimum(np.abs(m.ytm * 100 - raw.AnnualYield.values),        # FI : colonnes inversées
                     np.abs(m.ytm * 100 - raw.SemiAnnualYield.values)) * 100
    assert err.max() < 0.15


def test_btp_semestriel_et_coupon_court():
    m = load_egb_csv(DATA, "IT")
    assert m.frequency == 2
    b = next(b for b in m.bonds if b.isin == "IT0005733636")    # émis le 01/10/2026, coupon 1/2 - 1/8
    assert b.accrual_start is not None and b.first_coupon.isoformat() == "2027-02-01"
    ds, cf = b.cashflows()
    assert cf[0] < b.coupon / 2                                  # premier coupon court
    assert ds[1].month == 8                                      # puis semestriel


def test_bund_premier_coupon_long_et_jumeaux_verts():
    m = load_egb_csv(DATA, "DE")
    b = next(b for b in m.bonds if b.isin == "DE000BU22155")    # émis le 08/10/2026, échéance 13/12/2028
    assert b.first_coupon.isoformat() == "2027-12-13"
    assert b.cashflows()[1][0] > b.coupon                        # coupon long > coupon annuel
    assert len(m.twins) == 8 and len(load_egb_csv(DATA, "DE", drop_twins=False)) == 66


def test_paiements_ajustes_espagne():
    from zcurve.market import following
    from datetime import date
    assert following(date(2028, 4, 30)) == date(2028, 5, 2)     # dimanche -> mardi (1er mai férié)
    m = load_egb_csv(DATA, "ES")
    assert m.bonds[0].adjust_payments and not load_egb_csv(DATA, "FR").bonds[0].adjust_payments


def test_par_semestriel():
    c = FunctionCurve(lambda t: np.full_like(np.asarray(t, float), np.log1p(0.04)))
    # sur une courbe plate à 4 % annuel, le taux pair semestriel exprimé en annuel vaut 4 %
    assert abs(c.par(7.0, freq=2) - 0.04) < 1e-10


def test_filtre_robuste_multi_pays():
    """Le filtre ne touche ni aux marchés propres ni aux titres très longs autrichiens (défaut de la
    version McCulloch, qui retirait l'obligation centenaire)."""
    for pays, n_max in [("ES", 4), ("AT", 0), ("DE", 0), ("FI", 0), ("NL", 0)]:
        _, ex = select(load_egb_csv(DATA, pays), "filtre")
        assert len(ex) <= n_max
        assert all(e["Maturite_ans"] < 25 for e in ex)


def test_mcculloch_paiement_ajuste_apres_echeance():
    """Espagne : le dernier remboursement est payé le jour ouvré suivant l'échéance, après le dernier
    nœud si celui-ci est placé à l'échéance. La base doit couvrir le dernier flux."""
    m = load_egb_csv(DATA, "ES")
    assert m.times.max() > m.maturities.max()
    r = methods.fit("mcculloch", m)
    assert r.summary()["Max_bp"] < 15
