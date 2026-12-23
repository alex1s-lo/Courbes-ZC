"""Marché obligataire construit avec les objets QuantLib.

Tout ce qui relève des conventions est délégué à QuantLib :
  * échéancier : ``ql.Schedule`` annuel ou semestriel (BTP), généré à rebours depuis l'échéance ;
    premier coupon court ou long déduit du coupon couru publié (``_schedule``) ;
  * paiements ajustés au jour ouvré suivant pour IT et ES (convention de leurs rendements) ;
  * base de calcul des coupons : ``ActualActual(ISMA)`` (convention des emprunts d'État euro) ;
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
# rendements de marché calculés avec paiements ajustés (Following) : vérifié sur les fichiers
ADJUSTED_PAYMENT_COUNTRIES = {"IT", "ES"}
QL_FREQ = {1: ql.Annual, 2: ql.Semiannual, 4: ql.Quarterly}


def to_ql(d) -> ql.Date:
    t = pd.Timestamp(d)
    return ql.Date(t.day, t.month, t.year)


def to_py(d: ql.Date) -> date:
    return date(d.year(), d.month(), d.dayOfMonth())


def _twins(df: pd.DataFrame) -> pd.DataFrame:
    """Titres jumeaux (même coupon et même échéance, ex. Bunds verts) hors plus gros encours."""
    g = df.groupby(["Coupon", "MaturityDate"])["FaceValue"]
    dup = df.duplicated(["Coupon", "MaturityDate"], keep=False)
    return df[dup & ~df.index.isin(g.idxmax().values)]


def _schedules(mat: ql.Date, first_settle: ql.Date, freq: int, settle: ql.Date):
    """Échéanciers candidats : (nature, Schedule, date de début des courus).

    * ``regulier`` : courus depuis la date anniversaire précédant la 1re date de règlement
      (certains titres courent un coupon depuis une date antérieure à leur émission) ;
    * ``court`` / ``long`` : courus depuis la 1re date de règlement, premier coupon à la
      première / deuxième date régulière qui suit (``firstDate`` de ``ql.Schedule``)."""
    tenor = ql.Period(QL_FREQ[freq])
    step = 12 // freq
    n = 0
    while mat - ql.Period(n * step, ql.Months) > first_settle:
        n += 1
    eff = mat - ql.Period(n * step, ql.Months)
    mk = lambda e, fd=ql.Date(): ql.Schedule(e, mat, tenor, ql.NullCalendar(), ql.Unadjusted, ql.Unadjusted,
                                            ql.DateGeneration.Backward, False, fd)
    yield "regulier", mk(eff), eff
    if eff == first_settle:
        return
    reg_after = [mat - ql.Period(k * step, ql.Months) for k in range(n - 1, -1, -1)]   # > first_settle
    # seulement pour un titre encore dans sa première période de coupon (sinon sans effet)
    prev_settle = [d for d in reg_after if d <= settle]
    if len(prev_settle) >= 2:
        return
    if reg_after and reg_after[0] > settle:
        yield "court", mk(first_settle), first_settle
    if len(reg_after) >= 2 and reg_after[1] > settle and reg_after[1] < mat:
        yield "long", mk(first_settle, reg_after[1]), first_settle


@dataclass
class _Line:
    isin: str
    coupon: float
    maturity: ql.Date
    bond: ql.FixedRateBond          # obligation de calibration (dans le BondHelper)
    quote: ql.SimpleQuote
    helper: ql.BondHelper
    pricer: ql.FixedRateBond        # copie indépendante, utilisée uniquement pour valoriser
    frequency: int = 1


class QLMarket:
    """Univers d'OAT. ``lines`` est fixe ; les prix et la date changent via :meth:`set_date`."""

    def __init__(self, csv_path: str | Path, country: str = "FR", drop_twins: bool = True):
        df = self._read(csv_path, country)
        self.drop_twins = drop_twins
        self.twins = _twins(df) if drop_twins else df.iloc[:0]
        df = df.drop(self.twins.index)
        today = to_ql(df["Date"].iloc[0])
        ql.Settings.instance().evaluationDate = today
        settle = CALENDAR.advance(today, SETTLEMENT_DAYS, ql.Days)
        pay_conv = ql.Following if country in ADJUSTED_PAYMENT_COUNTRIES else ql.Unadjusted
        self.lines: list[_Line] = []
        self.schedule_kind = {}
        for _, r in df.sort_values("Life").iterrows():
            mat = to_ql(r["MaturityDate"])
            freq = int(r["CouponFrequency"])
            cpn = float(r["Coupon"])
            best = None
            for kind, sch, eff in _schedules(mat, to_ql(r["FirstSettlementDate"]), freq, settle):
                mk = (lambda sch=sch, eff=eff: ql.FixedRateBond(
                    SETTLEMENT_DAYS, 100.0, sch, [cpn / 100], BOND_DC, pay_conv, 100.0, eff, CALENDAR))
                b = mk()
                try:
                    acc_err = abs(b.accruedAmount(settle) - float(r["AccruedInterest"]))
                    y = ql.BondFunctions.bondYield(b, ql.BondPrice(float(r["CleanPrice"]), ql.BondPrice.Clean),
                                                   BOND_DC, ql.Compounded, ql.Annual, settle) * 100
                except RuntimeError:   # échéancier candidat incohérent pour QuantLib
                    continue
                y_err = min(abs(y - float(r["AnnualYield"])), abs(y - float(r.get("SemiAnnualYield", np.nan)))
                            if np.isfinite(r.get("SemiAnnualYield", np.nan)) else np.inf)
                score = (round(acc_err, 3), y_err)
                if best is None or score < best[0]:
                    best = (score, kind, mk)
            _, kind, mk = best
            self.schedule_kind[r["ISIN"]] = kind
            bond = mk()
            q = ql.SimpleQuote(float(r["CleanPrice"]))
            # Piège QuantLib : attacher un moteur de valorisation à l'obligation d'un BondHelper
            # notifie toutes les courbes construites dessus, qui se recalibrent. On valorise donc
            # sur une copie indépendante (``pricer``).
            self.lines.append(_Line(r["ISIN"], cpn, mat, bond, q,
                                    ql.BondHelper(ql.QuoteHandle(q), bond), mk(), freq))
        self.country = country
        freqs = [l.frequency for l in self.lines]
        self.frequency = max(set(freqs), key=freqs.count)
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
        df = self._read(csv_path, self.country)
        df = df.drop(_twins(df).index) if self.drop_twins else df
        df = df.set_index("ISIN")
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


def reference_countries(path) -> list[str]:
    hdr = pd.read_excel(path, header=None).iloc[1].astype(str)
    return [h.split("#")[1][:2] for h in hdr if "BMK=" in h]


def load_reference(path, country: str = "FR") -> pd.DataFrame:
    """Courbe benchmark ``0#XXBMK=`` d'un pays (une colonne par pays dans ``Curve_1.xlsx``)."""
    raw = pd.read_excel(path, header=None)
    hdr = raw.iloc[1].astype(str)
    cols = [j for j, h in enumerate(hdr) if f"0#{country}BMK" in h]
    if not cols:
        raise ValueError(f"Pas de courbe de référence pour {country}")
    j = cols[0]
    rows = []
    for _, r in raw.iterrows():
        t, v = r.iloc[0], r.iloc[j]
        if isinstance(t, str) and t[:-1].isdigit() and t[-1] in "MY" and pd.notna(v):
            p = ql.Period(int(t[:-1]), ql.Months if t[-1] == "M" else ql.Years)
            rows.append((t, p, int(t[:-1]) / (12 if t[-1] == "M" else 1), float(v)))
    out = pd.DataFrame(rows, columns=["Tenor", "Period", "T", "Taux_%"])
    out.attrs["description"] = str(hdr.iloc[j])
    out.attrs["country"] = country
    return out


def data_files(data_dir="data/raw") -> dict:
    out = {}
    for p in sorted(Path(data_dir).glob("EGB_Constits_*.csv")):
        s = p.stem.split("_")[-1]
        out[date(2000 + int(s[:2]), int(s[2:4]), int(s[4:6]))] = p
    return out
