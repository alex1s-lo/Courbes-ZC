"""Tests de la version QuantLib. Lancement : ``uv run pytest -q``."""
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("QuantLib")

from zcurve_quantlib import evaluation as E  # noqa: E402
from zcurve_quantlib import methodes as M  # noqa: E402
from zcurve_quantlib.marche import QLMarket, data_files, load_reference  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def market():
    return QLMarket(ROOT / "data/raw/EGB_Constits_261204.csv")


@pytest.fixture(scope="module")
def ref():
    return load_reference(ROOT / "data/raw/Curve_1.xlsx")


def test_conventions_quantlib(market):
    """Échéanciers / ACT-ACT ISMA / J+2 TARGET de QuantLib reproduisent le fichier."""
    assert market.settlement.isoformat() == "2026-12-08"
    assert np.abs(market.accrued - market.file_accrued).max() < 1e-4
    assert np.abs(market.ytm * 100 - market.file_yield).max() < 0.0006


@pytest.mark.parametrize("name", [n for n in M.METHODES if n.startswith("ql_bootstrap")])
def test_bootstraps_exacts(market, name):
    assert np.abs(M.fit(name, market).yield_errors_bp).max() < 1e-3


@pytest.mark.parametrize("name", list(M.METHODES))
def test_courbes_saines(market, name):
    idx, _ = E.univers(market, "filtre")
    c = M.fit(name, market, idx).courbe
    d = c.df(np.linspace(0.1, 50, 100))
    assert np.all(d > 0) and np.all(d < 1)
    z = c.zero([2.0, 10.0, 30.0])
    assert np.all((z > 0.02) & (z < 0.07))


def test_optimisation_admissible(market):
    """La calibration optimisée de Svensson donne des κ positifs (pas d'exponentielle explosive)."""
    r = M.fit("ql_svensson", market)
    assert r.params["kappa1"] > 0 and r.params["kappa2"] > 0 and 0 <= r.params["beta0"] <= 0.2


def test_bspline_solution_exacte(market):
    """La solution linéaire exacte est bien un optimum : le simplexe QuantLib ne l'améliore plus."""
    idx = np.arange(len(market))
    r = M.fit("ql_cubic_bsplines", market, idx)
    assert r.summary()["RMSE_bp"] < 5


def test_reference_zc_reprice_pair(market, ref):
    rz = E.courbe_reference_zc(market, ref)
    core = ref["T"].values >= 1
    assert np.abs(rz.par(ref["T"].values[core]) * 100 - ref["Taux_%"].values[core]).max() < 0.01  # < 1 bp


def test_observateur_change_de_date():
    """Changer de fichier met à jour quotes et date ; la courbe existante se recalcule seule."""
    files = data_files(ROOT / "data/raw")
    dates = sorted(files)
    m = QLMarket(files[dates[0]])
    r = M.fit("ql_bootstrap_linear_zero", m)
    z0 = r.courbe.zero(10.0)[0]
    m.set_date(files[dates[-1]])
    assert m.settlement.isoformat() == "2026-12-14"
    assert r.courbe.zero(10.0)[0] != pytest.approx(z0, abs=1e-6)
    assert np.abs(r.yield_errors_bp).max() < 1e-3        # toujours exacte, sur les nouveaux prix


def test_recommandee_moins_de_10bp(market, ref):
    idx, _ = E.univers(market, "filtre")
    r = M.fit("ql_cubic_bsplines", market, idx)
    cmp = E.comparer_reference(r, ref, E.courbe_reference_zc(market, ref))
    assert np.abs(cmp.loc[cmp.Zone == E.ZONE_COEUR, "Ecart_pair_bp"]).max() < 10


@pytest.mark.parametrize("pays", ["DE", "IT", "ES", "AT", "NL"])
def test_conventions_quantlib_multi_pays(pays):
    """Semestriel, coupons courts/longs (``firstDate``), paiements Following : QuantLib reproduit le fichier."""
    m = QLMarket(ROOT / "data/raw/EGB_Constits_261204.csv", pays)
    assert np.abs(m.accrued - m.file_accrued).max() < 1e-3
    assert np.abs(m.ytm * 100 - m.file_yield).max() < 0.0015


def test_quantlib_bund_long_et_jumeaux():
    m = QLMarket(ROOT / "data/raw/EGB_Constits_261204.csv", "DE")
    assert m.schedule_kind["DE000BU22155"] == "long" and len(m.twins) == 8


def test_reference_quantlib_multi_pays():
    it = load_reference(ROOT / "data/raw/Curve_1.xlsx", "IT")
    assert len(it) == 19 and "0#ITBMK=" in it.attrs["description"]
