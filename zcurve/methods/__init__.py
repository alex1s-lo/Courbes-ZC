"""Registre des méthodes de construction de courbe.

Chaque entrée : identifiant -> (famille, fonction fit(market, **options) -> FitResult, description).
"""
from functools import partial

from . import bootstrap, parametric, smith_wilson, splines

METHODS = {
    # Famille 1 : bootstrap (ajustement exact)
    "bootstrap_linear": ("Bootstrap", partial(bootstrap.fit, interp="linear"),
                         "Bootstrap exact, taux zéro interpolés linéairement"),
    "bootstrap_flat_forward": ("Bootstrap", partial(bootstrap.fit, interp="flat_forward"),
                               "Bootstrap exact, forwards constants par morceaux (log-DF linéaire)"),
    "bootstrap_cubic": ("Bootstrap", partial(bootstrap.fit, interp="cubic"),
                        "Bootstrap exact, spline cubique naturelle sur les taux zéro"),
    "bootstrap_pchip": ("Bootstrap", partial(bootstrap.fit, interp="pchip"),
                        "Bootstrap exact, interpolation cubique monotone (PCHIP)"),
    # Famille 2 : paramétriques
    "nelson_siegel": ("Paramétrique", parametric.fit_nelson_siegel,
                      "Nelson-Siegel (4 paramètres)"),
    "svensson": ("Paramétrique", parametric.fit_svensson,
                 "Nelson-Siegel-Svensson (6 paramètres, méthode BCE)"),
    # Famille 3 : splines
    "mcculloch": ("Spline", splines.fit_mcculloch,
                  "Spline cubique de régression sur la fonction d'actualisation (McCulloch)"),
    "smoothing_spline": ("Spline", splines.fit_smoothing_spline,
                         "Spline de lissage pénalisée sur le forward (VRP), λ par validation croisée"),
    # Famille 4 : Smith-Wilson
    "smith_wilson": ("Smith-Wilson", smith_wilson.fit,
                     "Smith-Wilson (EIOPA), ajustement exact + convergence vers l'UFR"),
}


def get(name):
    if name not in METHODS:
        raise KeyError(f"Méthode inconnue '{name}'. Disponibles : {', '.join(METHODS)}")
    return METHODS[name]


def fit(name, market, **opts):
    return get(name)[1](market, **opts)
