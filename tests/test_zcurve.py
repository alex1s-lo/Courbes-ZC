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
