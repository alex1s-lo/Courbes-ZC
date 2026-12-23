"""Chargement des données obligataires et construction du « marché » (flux, prix, rendements).

Conventions retenues (emprunts d'État de la zone euro) :
  * coupon annuel (OAT, Bund, Bonos…) ou semestriel (BTP italiens), versé aux dates
    anniversaires de l'échéance (sans règle de fin de mois) ;
  * premier coupon irrégulier (court ou long) déduit du coupon couru publié ;
  * dates de paiement ajustées au jour ouvré TARGET suivant pour IT et ES (convention des
    rendements de ces marchés), non ajustées ailleurs ;
  * prix « dirty » = CleanPrice + AccruedInterest (fichier EGB) ;
  * temps des flux mesuré depuis la date de règlement, en ACT/365 fixe ;
  * rendement actuariel (YTM) calculé à la convention ICMA (ACT/ACT) et exprimé en taux
    **annuel** quelle que soit la fréquence, ce qui reproduit la colonne ``AnnualYield``
    du fichier (vérifié dans les tests).
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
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


def add_months(d: date, n: int) -> date:
    """Décale une date de ``n`` mois (jour ramené au dernier jour du mois si nécessaire)."""
    import calendar
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    last = calendar.monthrange(y, m)[1]
    return date(y, m, min(d.day, last))


def year_frac(d0: date, d1: date) -> float:
    """Fraction d'année ACT/365 fixe."""
    return (d1 - d0).days / 365.0


def _easter(y: int) -> date:
    """Dimanche de Pâques (algorithme de Meeus/Jones/Butcher)."""
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    month = (h + l_ - 7 * m + 114) // 31
    day = (h + l_ - 7 * m + 114) % 31 + 1
    return date(y, month, day)


def is_target_holiday(d: date) -> bool:
    """Jour fermé du calendrier TARGET : week-end, 1/1, Vendredi saint, lundi de Pâques, 1/5, 25-26/12."""
    if d.weekday() >= 5 or (d.month, d.day) in {(1, 1), (5, 1), (12, 25), (12, 26)}:
        return True
    e = _easter(d.year)
    return d in (e - timedelta(days=2), e + timedelta(days=1))


def following(d: date) -> date:
    """Convention « Following » : premier jour ouvré TARGET à partir de ``d``."""
    while is_target_holiday(d):
        d += timedelta(days=1)
    return d


# Pays dont les rendements de marché (colonne AnnualYield) sont calculés avec les dates de
# paiement ajustées au jour ouvré suivant ; ailleurs, dates non ajustées (vérifié sur les fichiers).
ADJUSTED_PAYMENT_COUNTRIES = {"IT", "ES"}


@dataclass
class Bond:
    """Obligation à taux fixe, coupon de fréquence ``frequency`` (1 = annuel, 2 = semestriel).

    Premier coupon irrégulier : si ``accrual_start`` est renseigné, les intérêts courent depuis
    cette date (et non depuis la date anniversaire précédente) jusqu'au premier coupon
    ``first_coupon`` ; période courte si ``accrual_start`` est postérieur à la date régulière qui
    précède ``first_coupon``, longue sinon (convention ICMA en quasi-périodes)."""
    isin: str
    coupon: float          # coupon annuel en % du nominal
    maturity: date
    clean: float           # prix pied de coupon (base 100)
    accrued: float         # coupon couru
    settlement: date
    file_yield: float = np.nan   # AnnualYield du fichier, en %
    issue_date: date | None = None
    frequency: int = 1           # nombre de coupons par an
    accrual_start: date | None = None   # début de courus d'un premier coupon irrégulier
    first_coupon: date | None = None    # date du premier coupon (si irrégulier)
    adjust_payments: bool = False       # paiements décalés au jour ouvré suivant
    country: str = ""

    @property
    def dirty(self) -> float:
        return self.clean + self.accrued

    # --- échéancier -------------------------------------------------------------------------
    def _regular(self, k: int) -> date:
        """k-ième date régulière avant l'échéance (k=0 : échéance)."""
        if self.frequency == 1:
            return add_years(self.maturity, -k)
        # pas de règle de fin de mois : les BTP au 30/04 paient le 30/10 (vérifié sur les courus)
        return add_months(self.maturity, -(12 // self.frequency) * k)

    def _all_regular_after(self, d0: date) -> list[date]:
        out, k = [], 0
        while (d := self._regular(k)) > d0:
            out.append(d)
            k += 1
        return out[::-1]

    def _prev_regular(self, d: date) -> date:
        k = 0
        while self._regular(k) >= d:
            k += 1
        return self._regular(k)

    def coupon_dates(self) -> list[date]:
        """Dates (non ajustées) des coupons strictement postérieures au règlement."""
        dates = self._all_regular_after(self.settlement)
        if self.first_coupon is not None:
            dates = [d for d in dates if d >= self.first_coupon]
        return dates

    def payment_dates(self) -> list[date]:
        ds = self.coupon_dates()
        return [following(d) for d in ds] if self.adjust_payments else ds

    def _first_period(self):
        """(q0, q_1) : quasi-dates régulières précédant le premier coupon à venir."""
        d1 = self.coupon_dates()[0]
        q0 = self._prev_regular(d1)
        return d1, q0, self._prev_regular(q0)

    def _irregular(self) -> bool:
        return (self.accrual_start is not None and self.first_coupon is not None
                and self.coupon_dates()[0] == self.first_coupon)

    def cashflows(self) -> tuple[list[date], np.ndarray]:
        """Dates de paiement et montants (base 100)."""
        dates = self.payment_dates()
        cpn = self.coupon / self.frequency
        amounts = np.full(len(dates), cpn, dtype=float)
        if self._irregular():
            d1, q0, qm1 = self._first_period()
            s = self.accrual_start
            if s >= q0:   # premier coupon court
                amounts[0] = cpn * (d1 - s).days / (d1 - q0).days
            else:         # premier coupon long
                amounts[0] = cpn * (1 + (q0 - s).days / (q0 - qm1).days)
        amounts[-1] += 100.0
        return dates, amounts

    def accrued_model(self) -> float:
        """Coupon couru ICMA recalculé à partir de l'échéancier (contrôle des données)."""
        cpn = self.coupon / self.frequency
        d1, q0, qm1 = self._first_period()
        if not self._irregular():
            return cpn * (self.settlement - q0).days / (d1 - q0).days
        s = self.accrual_start
        if s >= q0 or self.settlement >= q0:
            part = 0.0 if s >= q0 else (q0 - s).days / (q0 - qm1).days
            start = max(s, q0)
            return cpn * (part + (self.settlement - start).days / (d1 - q0).days)
        return cpn * (self.settlement - s).days / (q0 - qm1).days

    def ytm_exponents(self) -> np.ndarray:
        """Exposants ICMA en années : (φ + i) / fréquence, φ = fraction de période jusqu'au
        prochain coupon (quasi-périodes pour un premier coupon long) ; avec un taux annuel y,
        le facteur d'actualisation est (1+y)^-exposant. Si les paiements sont ajustés, on
        ajoute le décalage (jours / 365) entre date de paiement et date théorique."""
        d1, q0, qm1 = self._first_period()
        if self.settlement < q0:   # dans la 1re quasi-période d'un coupon long
            phi = 1 + (q0 - self.settlement).days / (q0 - qm1).days
        else:
            phi = (d1 - self.settlement).days / (d1 - q0).days
        e = (phi + np.arange(len(self.coupon_dates()))) / self.frequency
        if self.adjust_payments:
            e = e + np.array([(p - d).days for p, d in zip(self.payment_dates(), self.coupon_dates())]) / 365.0
        return e

    def price_from_yield(self, y: float) -> float:
        """Prix dirty pour un rendement actuariel annuel ``y`` (décimal)."""
        _, cf = self.cashflows()
        return float(np.sum(cf / (1.0 + y) ** self.ytm_exponents()))

    def yield_from_price(self, dirty: float | None = None) -> float:
        """Rendement actuariel ICMA annuel (décimal) correspondant au prix dirty."""
        p = self.dirty if dirty is None else dirty
        return brentq(lambda y: self.price_from_yield(y) - p, -0.5, 2.0, xtol=1e-12)

    def modified_duration(self, y: float | None = None) -> float:
        y = self.yield_from_price() if y is None else y
        _, cf = self.cashflows()
        e = self.ytm_exponents()
        pv = cf / (1 + y) ** e
        return float(np.sum(e * pv) / np.sum(pv) / (1 + y))


def infer_first_coupon(b: Bond, file_accrued: float, file_yields=()) -> Bond:
    """Déduit l'échéancier réel d'un titre récemment émis.

    Les fichiers ne donnent pas la date du premier coupon. Trois structures sont possibles :
    régulière (courus depuis la date anniversaire), premier coupon court ou premier coupon
    long (courus depuis la date d'émission ``issue_date``). On retient celle qui reproduit le
    coupon couru publié ; à égalité (règlement dans la dernière période), celle qui reproduit le
    rendement publié. Ce sont des données statiques du titre : aucune information de courbe."""
    s = b.issue_date
    if s is None or s <= b._prev_regular(b._prev_regular(b.settlement)):
        return b
    nxt = b._all_regular_after(s)
    cands = [b]
    if len(nxt) >= 1 and nxt[0] > b.settlement:
        cands.append(replace(b, accrual_start=s, first_coupon=nxt[0]))       # court
    if len(nxt) >= 2 and nxt[1] > b.settlement:
        cands.append(replace(b, accrual_start=s, first_coupon=nxt[1]))       # long

    def score(c: Bond):
        acc = abs(c.accrued_model() - file_accrued)
        y = c.yield_from_price() * 100
        ye = min((abs(y - fy) for fy in file_yields if np.isfinite(fy)), default=0.0)
        return (round(acc, 3), ye)
    return min(cands, key=score)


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
        all_dates = sorted({d for b in self.bonds for d in b.payment_dates()})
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
        freqs = [b.frequency for b in self.bonds]
        self.frequency = max(set(freqs), key=freqs.count)   # fréquence usuelle du marché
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


def twin_bonds(df: pd.DataFrame) -> pd.DataFrame:
    """Titres « jumeaux » : même coupon et même échéance qu'un autre titre du même émetteur
    (Bunds verts allemands, émis en miroir d'un Bund conventionnel). Pour chaque groupe, tous
    sauf le plus gros encours (``FaceValue``) sont renvoyés."""
    g = df.groupby(["Coupon", "MaturityDate"])["FaceValue"]
    biggest = df.index.isin(g.idxmax().values)
    dup = df.duplicated(["Coupon", "MaturityDate"], keep=False)
    return df[dup & ~biggest]


def load_egb_csv(path: str | Path, country: str = "FR", drop_twins: bool = True) -> BondMarket:
    """Charge un fichier ``EGB_Constits_AAMMJJ.csv`` et garde les emprunts d'un pays.

    ``drop_twins`` : retire les titres jumeaux (même coupon, même échéance) de plus petit
    encours ; leurs flux sont identiques à ceux du titre conservé, ce qui rendrait les
    ajustements exacts impossibles (et leur écart de prix est une prime « verte », pas une
    information de courbe). Ils restent accessibles dans ``market.twins``."""
    df = pd.read_csv(path, dtype={"BondId": str})
    df = df[df["Country"] == country]
    if df.empty:
        raise ValueError(f"Aucune obligation pour le pays {country} dans {path}")
    twins = twin_bonds(df) if drop_twins else df.iloc[:0]
    df = df.drop(twins.index)
    bonds = []
    for _, r in df.iterrows():
        freq = int(r["CouponFrequency"])
        if freq not in (1, 2, 4):
            raise NotImplementedError(f"Fréquence de coupon non gérée : {freq}")
        b = Bond(frequency=freq, country=country,
                 isin=r["ISIN"], coupon=float(r["Coupon"]), maturity=_parse(r["MaturityDate"]),
                 clean=float(r["CleanPrice"]), accrued=float(r["AccruedInterest"]),
                 settlement=_parse(r["SettlementDate"]), file_yield=float(r["AnnualYield"]),
                 issue_date=_parse(r["FirstSettlementDate"]) if isinstance(r["FirstSettlementDate"], str) else None,
                 adjust_payments=country in ADJUSTED_PAYMENT_COUNTRIES)
        file_yields = (float(r["AnnualYield"]), float(r.get("SemiAnnualYield", np.nan)))
        bonds.append(infer_first_coupon(b, float(r["AccruedInterest"]), file_yields))
    trade = _parse(df["Date"].iloc[0])
    settle = _parse(df["SettlementDate"].iloc[0])
    m = BondMarket(bonds, trade, settle, country)
    m.twins = twins[["ISIN", "IssuerName", "Coupon", "MaturityDate", "CleanPrice", "AnnualYield", "FaceValue"]].copy()
    return m


TENOR_UNITS = {"M": 1 / 12, "Y": 1.0, "W": 7 / 365}


def tenor_to_years(t: str) -> float:
    return float(t[:-1]) * TENOR_UNITS[t[-1].upper()]


def reference_countries(path: str | Path) -> list[str]:
    """Pays présents dans le fichier de référence (colonnes ``0#XXBMK=``)."""
    raw = pd.read_excel(path, header=None)
    hdr = raw.iloc[1].astype(str)
    return [h.split("#")[1][:2] for h in hdr if "BMK=" in h]


def load_reference_curve(path: str | Path, country: str = "FR") -> pd.DataFrame:
    """Lit la courbe benchmark d'un pays dans ``Curve_1.xlsx`` (une colonne ``0#XXBMK=`` par pays) :
    colonnes Tenor, T (années), Taux_% ; les ténors non cotés pour ce pays sont ignorés."""
    raw = pd.read_excel(path, header=None)
    hdr = raw.iloc[1].astype(str)
    cols = [j for j, h in enumerate(hdr) if f"0#{country}BMK" in h]
    if not cols:
        raise ValueError(f"Pas de courbe de référence pour {country} dans {path}")
    j = cols[0]
    rows = []
    for _, r in raw.iterrows():
        t, v = r.iloc[0], r.iloc[j]
        if (isinstance(t, str) and t[:-1].replace(".", "").isdigit() and t[-1].upper() in TENOR_UNITS
                and pd.notna(v)):
            rows.append((t, tenor_to_years(t), float(v)))
    out = pd.DataFrame(rows, columns=["Tenor", "T", "Taux_%"])
    out.attrs["description"] = str(hdr.iloc[j])
    out.attrs["country"] = country
    return out


def find_data_files(data_dir: str | Path = "data/raw") -> dict[date, Path]:
    """Associe chaque date de cotation à son fichier EGB."""
    out = {}
    for p in sorted(Path(data_dir).glob("EGB_Constits_*.csv")):
        s = p.stem.split("_")[-1]  # AAMMJJ
        out[date(2000 + int(s[:2]), int(s[2:4]), int(s[4:6]))] = p
    return out
