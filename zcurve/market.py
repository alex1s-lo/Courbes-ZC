"""Chargement des données obligataires et construction du « marché » (flux, prix, rendements).

Conventions retenues (OAT françaises) :
  * coupon annuel, versé à la date anniversaire de l'échéance ;
  * prix « dirty » = CleanPrice + AccruedInterest (fichier EGB) ;
  * temps des flux mesuré depuis la date de règlement, en ACT/365 fixe ;
  * rendement actuariel (YTM) calculé à la convention ICMA annuelle (ACT/ACT),
    ce qui reproduit la colonne ``AnnualYield`` du fichier (vérifié dans les tests).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import brentq

DATE_FMT = "%d/%b/%Y"


def _parse(d: str) -> date:
    return datetime.strptime(d, DATE_FMT).date()


def add_years(d: date, n: int) -> date:
    """Décale une date de ``n`` années (29/02 -> 28/02 si besoin)."""
    try:
        return d.replace(year=d.year + n)
    except ValueError:
        return d.replace(year=d.year + n, day=28)


def year_frac(d0: date, d1: date) -> float:
    """Fraction d'année ACT/365 fixe."""
    return (d1 - d0).days / 365.0


@dataclass
class Bond:
    isin: str
    coupon: float          # coupon annuel en % du nominal
    maturity: date
    clean: float           # prix pied de coupon (base 100)
    accrued: float         # coupon couru
    settlement: date
    file_yield: float = np.nan   # AnnualYield du fichier, en %
    issue_date: date | None = None

    @property
    def dirty(self) -> float:
        return self.clean + self.accrued

    def coupon_dates(self) -> list[date]:
        """Dates de coupon strictement postérieures au règlement (échéance incluse)."""
        dates, k = [], 0
        while True:
            d = add_years(self.maturity, -k)
            if d <= self.settlement:
                break
            dates.append(d)
            k += 1
        return dates[::-1]

    def cashflows(self) -> tuple[list[date], np.ndarray]:
        dates = self.coupon_dates()
        amounts = np.full(len(dates), self.coupon, dtype=float)
        amounts[-1] += 100.0
        return dates, amounts

    def ytm_exponents(self) -> np.ndarray:
        """Exposants ICMA (ACT/ACT annuel) : f + i, f = fraction de période jusqu'au prochain coupon."""
        dates = self.coupon_dates()
        nxt = dates[0]
        prev = add_years(nxt, -1)
        f = (nxt - self.settlement).days / (nxt - prev).days
        return f + np.arange(len(dates))

    def price_from_yield(self, y: float) -> float:
        """Prix dirty pour un rendement actuariel ``y`` (décimal)."""
        _, cf = self.cashflows()
        return float(np.sum(cf / (1.0 + y) ** self.ytm_exponents()))

    def yield_from_price(self, dirty: float | None = None) -> float:
        """Rendement actuariel ICMA (décimal) correspondant au prix dirty."""
        p = self.dirty if dirty is None else dirty
        return brentq(lambda y: self.price_from_yield(y) - p, -0.5, 2.0, xtol=1e-12)

    def modified_duration(self, y: float | None = None) -> float:
        y = self.yield_from_price() if y is None else y
        _, cf = self.cashflows()
        e = self.ytm_exponents()
        pv = cf / (1 + y) ** e
        return float(np.sum(e * pv) / np.sum(pv) / (1 + y))


@dataclass
class BondMarket:
    """Photographie d'un univers d'obligations à une date : matrice des flux, prix, rendements.

    ``C`` (n_obligations x n_dates) et ``times`` permettent d'écrire le prix de toutes les
    obligations sous la forme ``C @ df(times)`` pour n'importe quelle courbe.
    """
    bonds: list[Bond]
    trade_date: date
    settlement: date
    country: str = "FR"
    times: np.ndarray = field(init=False)
    C: np.ndarray = field(init=False)

    def __post_init__(self):
        self.bonds = sorted(self.bonds, key=lambda b: b.maturity)
        all_dates = sorted({d for b in self.bonds for d in b.coupon_dates()})
        idx = {d: i for i, d in enumerate(all_dates)}
        self.dates = all_dates
        self.times = np.array([year_frac(self.settlement, d) for d in all_dates])
        self.C = np.zeros((len(self.bonds), len(all_dates)))
        for i, b in enumerate(self.bonds):
            ds, cf = b.cashflows()
            for d, a in zip(ds, cf):
                self.C[i, idx[d]] += a
        self.dirty = np.array([b.dirty for b in self.bonds])
        self.ytm = np.array([b.yield_from_price() for b in self.bonds])
        self.mod_dur = np.array([b.modified_duration(y) for b, y in zip(self.bonds, self.ytm)])
        self.maturities = np.array([year_frac(self.settlement, b.maturity) for b in self.bonds])
        self.coupons = np.array([b.coupon for b in self.bonds])
        self.isins = [b.isin for b in self.bonds]

    def __len__(self) -> int:
        return len(self.bonds)

    def subset(self, mask) -> "BondMarket":
        mask = np.asarray(mask)
        if mask.dtype == bool:
            sel = [b for b, m in zip(self.bonds, mask) if m]
        else:
            sel = [self.bonds[i] for i in mask]
        return BondMarket(sel, self.trade_date, self.settlement, self.country)

    def model_yields(self, dirty_prices: np.ndarray) -> np.ndarray:
        """Rendements actuariels exacts correspondant à des prix modèles."""
        return np.array([b.yield_from_price(p) for b, p in zip(self.bonds, dirty_prices)])

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame({
            "ISIN": self.isins,
            "Coupon": self.coupons,
            "Echeance": [b.maturity for b in self.bonds],
            "Maturite_ans": self.maturities,
            "PrixClean": [b.clean for b in self.bonds],
            "PrixDirty": self.dirty,
            "YTM_%": self.ytm * 100,
            "YTM_fichier_%": [b.file_yield for b in self.bonds],
            "DurMod": self.mod_dur,
        })


def load_egb_csv(path: str | Path, country: str = "FR") -> BondMarket:
    """Charge un fichier ``EGB_Constits_AAMMJJ.csv`` et garde les emprunts d'un pays."""
    df = pd.read_csv(path, dtype={"BondId": str})
    df = df[df["Country"] == country]
    if df.empty:
        raise ValueError(f"Aucune obligation pour le pays {country} dans {path}")
    bonds = []
    for _, r in df.iterrows():
        if int(r["CouponFrequency"]) != 1:
            raise NotImplementedError("Seuls les coupons annuels sont gérés (OAT).")
        bonds.append(Bond(
            isin=r["ISIN"], coupon=float(r["Coupon"]), maturity=_parse(r["MaturityDate"]),
            clean=float(r["CleanPrice"]), accrued=float(r["AccruedInterest"]),
            settlement=_parse(r["SettlementDate"]), file_yield=float(r["AnnualYield"]),
            issue_date=_parse(r["FirstSettlementDate"]) if isinstance(r["FirstSettlementDate"], str) else None,
        ))
    trade = _parse(df["Date"].iloc[0])
    settle = _parse(df["SettlementDate"].iloc[0])
    return BondMarket(bonds, trade, settle, country)


TENOR_UNITS = {"M": 1 / 12, "Y": 1.0, "W": 7 / 365}


def tenor_to_years(t: str) -> float:
    return float(t[:-1]) * TENOR_UNITS[t[-1].upper()]


def load_reference_curve(path: str | Path) -> pd.DataFrame:
    """Lit la courbe de référence (Curve_1.xlsx) : colonnes Tenor, T (années), Taux_% ."""
    raw = pd.read_excel(path, header=None)
    rows = []
    for _, r in raw.iterrows():
        t, v = r.iloc[0], r.iloc[1]
        if isinstance(t, str) and t[:-1].replace(".", "").isdigit() and t[-1].upper() in TENOR_UNITS:
            rows.append((t, tenor_to_years(t), float(v)))
    out = pd.DataFrame(rows, columns=["Tenor", "T", "Taux_%"])
    out.attrs["description"] = str(raw.iloc[1, 1]) if raw.shape[0] > 1 else ""
    return out


def find_data_files(data_dir: str | Path = "data/raw") -> dict[date, Path]:
    """Associe chaque date de cotation à son fichier EGB."""
    out = {}
    for p in sorted(Path(data_dir).glob("EGB_Constits_*.csv")):
        s = p.stem.split("_")[-1]  # AAMMJJ
        out[date(2000 + int(s[:2]), int(s[2:4]), int(s[4:6]))] = p
    return out
