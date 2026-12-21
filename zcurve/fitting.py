"""Briques communes de calibration : critère d'erreur et objet résultat.

Critère standard (toutes les méthodes « lissantes ») : erreurs de prix pondérées par
l'inverse de (prix x duration modifiée). Au premier ordre, c'est l'écart de rendement
actuariel de chaque obligation : on minimise donc des erreurs **en points de base de taux**,
ce qui évite que les obligations longues (très sensibles en prix) dominent la calibration.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .curve import ZeroCurve
from .market import BondMarket


def yield_weights(market: BondMarket) -> np.ndarray:
    """Poids w_i tels que w_i * (P_modele - P_marche) ≈ erreur de rendement (décimal)."""
    return 1.0 / (market.dirty * market.mod_dur)


def residuals_bp(curve: ZeroCurve, market: BondMarket) -> np.ndarray:
    """Erreurs de rendement approchées (bp) : modèle - marché."""
    return -(curve.price(market) - market.dirty) * yield_weights(market) * 1e4


@dataclass
class FitResult:
    method: str
    curve: ZeroCurve
    market: BondMarket
    params: dict = field(default_factory=dict)
    info: dict = field(default_factory=dict)

    @property
    def model_prices(self) -> np.ndarray:
        return self.curve.price(self.market)

    @property
    def yield_errors_bp(self) -> np.ndarray:
        """Écart exact de rendement actuariel (bp) : YTM modèle - YTM marché."""
        if not hasattr(self, "_ye"):
            self._ye = (self.market.model_yields(self.model_prices) - self.market.ytm) * 1e4
        return self._ye

    def bond_table(self) -> pd.DataFrame:
        df = self.market.to_frame()
        df["PrixModele"] = self.model_prices
        df["YTM_modele_%"] = df["YTM_%"] + self.yield_errors_bp / 100
        df["Ecart_bp"] = self.yield_errors_bp
        return df

    def summary(self) -> dict:
        e = self.yield_errors_bp
        return {
            "methode": self.method,
            "n_obligations": len(self.market),
            "RMSE_bp": float(np.sqrt(np.mean(e ** 2))),
            "MAE_bp": float(np.mean(np.abs(e))),
            "Max_bp": float(np.max(np.abs(e))),
        }
