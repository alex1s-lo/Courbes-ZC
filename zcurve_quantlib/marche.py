"""Marché obligataire construit avec les objets QuantLib.

Tout ce qui relève des conventions est délégué à QuantLib :
  * échéancier : ``ql.Schedule`` annuel, généré à rebours depuis l'échéance ;
  * base de calcul des coupons : ``ActualActual(ISMA)`` (convention des OAT) ;
  * règlement : J+2 ouvrés calendrier ``TARGET`` (``FixedRateBond(settlementDays=2)``) ;
  * coupon couru, rendement actuariel et duration : ``Bond`` / ``BondFunctions`` ;
  * prix de marché : un ``SimpleQuote`` par obligation, encapsulé dans un ``BondHelper``.

Optimisation QuantLib : les obligations, quotes et helpers sont construits **une seule fois**.
Changer de date de cotation consiste à mettre à jour ``evaluationDate`` et les quotes
(``set_date``) : grâce au patron observateur de QuantLib, toutes les courbes construites sur
ces helpers sont automatiquement invalidées puis recalculées à la demande.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import QuantLib as ql

CALENDAR = ql.TARGET()
BOND_DC = ql.ActualActual(ql.ActualActual.ISMA)
CURVE_DC = ql.Actual365Fixed()          # base des temps de la courbe (identique à la version maison)
SETTLEMENT_DAYS = 2


def to_ql(d) -> ql.Date:
    t = pd.Timestamp(d)
    return ql.Date(t.day, t.month, t.year)


def to_py(d: ql.Date) -> date:
    return date(d.year(), d.month(), d.dayOfMonth())


@dataclass
class _Line:
    isin: str
    coupon: float
    maturity: ql.Date
    bond: ql.FixedRateBond          # obligation de calibration (dans le BondHelper)
    quote: ql.SimpleQuote
    helper: ql.BondHelper
    pricer: ql.FixedRateBond        # copie indépendante, utilisée uniquement pour valoriser


class QLMarket:
    """Univers d'OAT. ``lines`` est fixe ; les prix et la date changent via :meth:`set_date`."""

    def __init__(self, csv_path: str | Path, country: str = "FR"):
        df = self._read(csv_path, country)
        today = to_ql(df["Date"].iloc[0])
        ql.Settings.instance().evaluationDate = today
        self.lines: list[_Line] = []
        for _, r in df.sort_values("Life").iterrows():
            mat = to_ql(r["MaturityDate"])
            # début de l'échéancier = anniversaire de coupon précédant la 1re date de règlement
            # (certaines OAT nouvelles courent un coupon depuis une date antérieure à leur émission)
            first = to_ql(r["FirstSettlementDate"])
            n = 0
            while mat - ql.Period(n, ql.Years) > first:
                n += 1
            eff = mat - ql.Period(n, ql.Years)
            sch = ql.Schedule(eff, mat, ql.Period(ql.Annual), ql.NullCalendar(), ql.Unadjusted, ql.Unadjusted,
                              ql.DateGeneration.Backward, False)
            mk = lambda: ql.FixedRateBond(SETTLEMENT_DAYS, 100.0, sch, [float(r["Coupon"]) / 100], BOND_DC,
                                          ql.Unadjusted, 100.0, eff, CALENDAR)
            bond = mk()
            q = ql.SimpleQuote(float(r["CleanPrice"]))
            # Piège QuantLib : attacher un moteur de valorisation à l'obligation d'un BondHelper
            # notifie toutes les courbes construites dessus, qui se recalibrent. On valorise donc
            # sur une copie indépendante (``pricer``).
            self.lines.append(_Line(r["ISIN"], float(r["Coupon"]), mat, bond, q,
                                    ql.BondHelper(ql.QuoteHandle(q), bond), mk()))
        self.country = country
        self._snapshot(df)

    # ------------------------------------------------------------------ données
    @staticmethod
    def _read(path, country):
        df = pd.read_csv(path)
        df = df[df["Country"] == country]
        if df.empty:
            raise ValueError(f"Aucune obligation {country} dans {path}")
        return df

    def set_date(self, csv_path: str | Path):
        """Passe à une autre date de cotation (mêmes titres) en ne touchant qu'aux quotes."""
        df = self._read(csv_path, self.country).set_index("ISIN")
        missing = {l.isin for l in self.lines} - set(df.index)
        if missing:
            raise ValueError(f"Titres absents du fichier : {sorted(missing)}")
        ql.Settings.instance().evaluationDate = to_ql(df["Date"].iloc[0])
        for l in self.lines:
            l.quote.setValue(float(df.loc[l.isin, "CleanPrice"]))
        self._snapshot(df.reset_index())
        return self

    def _snapshot(self, df):
        """Grandeurs de marché à la date courante (prix dirty, YTM, duration) via QuantLib."""
        f = df.set_index("ISIN")
        self.trade_date = to_py(ql.Settings.instance().evaluationDate)
        self.settlement_ql = self.lines[0].bond.settlementDate()
        self.settlement = to_py(self.settlement_ql)
        self.file_accrued = np.array([f.loc[l.isin, "AccruedInterest"] for l in self.lines])
        self.file_yield = np.array([f.loc[l.isin, "AnnualYield"] for l in self.lines])
        self.clean = np.array([l.quote.value() for l in self.lines])
        self.accrued = np.array([l.bond.accruedAmount(self.settlement_ql) for l in self.lines])
        self.dirty = self.clean + self.accrued
        self.ytm = np.array([self.market_yield(i) for i in range(len(self))])
        self.mod_dur = np.array([
            ql.BondFunctions.duration(l.bond, ql.InterestRate(y, BOND_DC, ql.Compounded, ql.Annual),
                                      ql.Duration.Modified, self.settlement_ql)
            for l, y in zip(self.lines, self.ytm)])
        self.maturities = np.array([CURVE_DC.yearFraction(self.settlement_ql, l.maturity) for l in self.lines])
        self.coupons = np.array([l.coupon for l in self.lines])
        self.isins = [l.isin for l in self.lines]

    def __len__(self):
        return len(self.lines)

    def market_yield(self, i: int) -> float:
        l = self.lines[i]
        return ql.BondFunctions.bondYield(l.bond, ql.BondPrice(l.quote.value(), ql.BondPrice.Clean),
                                          BOND_DC, ql.Compounded, ql.Annual, self.settlement_ql)

    def helpers(self, idx=None):
        idx = range(len(self)) if idx is None else idx
        return [self.lines[i].helper for i in idx]

    def cashflows(self, i: int):
        """(temps ACT/365 depuis le règlement, montants) des flux futurs de l'obligation i."""
        ts, cf = [], []
        for c in self.lines[i].bond.cashflows():
            if c.date() > self.settlement_ql:
                ts.append(CURVE_DC.yearFraction(self.settlement_ql, c.date()))
                cf.append(c.amount())
        return np.array(ts), np.array(cf)

    def weights(self, idx=None) -> np.ndarray:
        """Poids 1/(P·Dmod) : erreurs de prix ≈ erreurs de rendement (comme la version maison)."""
        idx = np.arange(len(self)) if idx is None else np.asarray(idx)
        return 1.0 / (self.dirty[idx] * self.mod_dur[idx])

    def model_yields(self, curve: ql.YieldTermStructure, idx=None) -> np.ndarray:
        """YTM modèles : chaque obligation est valorisée par ``DiscountingBondEngine`` sur la courbe."""
        idx = range(len(self)) if idx is None else idx
        eng = ql.DiscountingBondEngine(ql.YieldTermStructureHandle(curve))
        out = []
        for i in idx:
            b = self.lines[i].pricer
            b.setPricingEngine(eng)
            out.append(b.bondYield(BOND_DC, ql.Compounded, ql.Annual))
        return np.array(out)

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame({"ISIN": self.isins, "Coupon": self.coupons,
                             "Echeance": [to_py(l.maturity) for l in self.lines],
                             "Maturite_ans": self.maturities, "PrixClean": self.clean,
                             "PrixDirty": self.dirty, "YTM_%": self.ytm * 100,
                             "YTM_fichier_%": self.file_yield, "DurMod": self.mod_dur})


def load_reference(path) -> pd.DataFrame:
    raw = pd.read_excel(path, header=None)
    rows = []
    for _, r in raw.iterrows():
        t, v = r.iloc[0], r.iloc[1]
        if isinstance(t, str) and t[:-1].isdigit() and t[-1] in "MY":
            p = ql.Period(int(t[:-1]), ql.Months if t[-1] == "M" else ql.Years)
            rows.append((t, p, int(t[:-1]) / (12 if t[-1] == "M" else 1), float(v)))
    out = pd.DataFrame(rows, columns=["Tenor", "Period", "T", "Taux_%"])
    out.attrs["description"] = str(raw.iloc[1, 1])
    return out


def data_files(data_dir="data/raw") -> dict:
    out = {}
    for p in sorted(Path(data_dir).glob("EGB_Constits_*.csv")):
        s = p.stem.split("_")[-1]
        out[date(2000 + int(s[:2]), int(s[2:4]), int(s[4:6]))] = p
    return out
