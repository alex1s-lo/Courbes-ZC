# Documentation complète — Courbes-ZC

Construction de la courbe zéro-coupon de l'État français à partir des prix des OAT.

Ce document est autonome : il explique les notions financières, les données, la formulation
mathématique, chaque méthode avec ses formules, la façon dont on évalue les courbes, les résultats,
l'utilisation de l'outil et l'organisation du code. Les documents plus courts du dépôt
([METHODES.md](METHODES.md), [METHODES_QUANTLIB.md](METHODES_QUANTLIB.md),
[COMPARAISON_VERSIONS.md](COMPARAISON_VERSIONS.md), les deux `RESULTATS.md`) en sont des résumés ou
des sorties chiffrées.

---

## Sommaire

1. [Objectif et vue d'ensemble](#1-objectif-et-vue-densemble)
2. [Notions financières](#2-notions-financières)
3. [Les données](#3-les-données)
4. [Formulation mathématique du problème](#4-formulation-mathématique-du-problème)
5. [Méthodes de la version maison](#5-méthodes-de-la-version-maison-zcurve)
6. [La version QuantLib](#6-la-version-quantlib-zcurve_quantlib)
7. [Sélection de l'univers d'obligations](#7-sélection-de-lunivers-dobligations)
8. [Évaluation des courbes](#8-évaluation-des-courbes)
9. [Résultats et interprétation](#9-résultats-et-interprétation)
10. [Utilisation de l'outil](#10-utilisation-de-loutil)
11. [Architecture du code et tests](#11-architecture-du-code-et-tests)
12. [Limites et pistes d'amélioration](#12-limites-et-pistes-damélioration)
13. [Glossaire](#13-glossaire)
14. [Références](#14-références)

---

## 1. Objectif et vue d'ensemble

**Problème.** On observe chaque jour le prix d'une cinquantaine d'OAT (obligations de l'État français),
chacune avec son coupon et son échéance. On veut en déduire **une seule fonction** : le taux
auquel le marché actualise, aujourd'hui, un euro payé à une date future quelconque. C'est la **courbe
des taux zéro-coupon** (courbe ZC). Elle sert ensuite à tout : valoriser n'importe quel flux certain,
calculer des forwards, des spreads, des sensibilités, etc.

**Difficulté.** Une OAT n'est pas un zéro-coupon : elle verse plusieurs flux. Son prix mélange donc les
taux de toutes les dates de ses coupons. Il faut « démêler » ces prix. Il y a moins d'obligations que de
dates de flux (52 obligations, 134 dates de flux distinctes), et les prix contiennent du bruit (liquidité,
effets techniques) : le problème n'a pas de solution unique, d'où la multiplicité des méthodes.

**Ce que fait l'outil.**

```mermaid
flowchart LR
    A[Fichier EGB<br/>prix des OAT] --> B[Marché<br/>flux, prix dirty, YTM]
    B --> C{Univers<br/>complet / filtré}
    C --> D[Méthode de courbe<br/>bootstrap, NS, Svensson,<br/>splines, Smith-Wilson...]
    D --> E[Courbe : fonction d'actualisation d·]
    E --> F[ZC, forwards, taux pair]
    F --> G[Évaluation<br/>ajustement, validation croisée,<br/>référence, stabilité]
    G --> H[Rapports, figures, CSV]
```

Deux implémentations indépendantes suivent ce même schéma :

* `zcurve/` — **version maison** : tout est codé avec numpy/scipy, chaque formule est visible ;
* `zcurve_quantlib/` — **version QuantLib** : les conventions et les algorithmes sont ceux de la
  bibliothèque de référence du domaine, avec des optimisations de calibration.

---

## 2. Notions financières

### 2.1 Obligation à taux fixe, OAT

Une obligation à taux fixe de **nominal** $N$ (ici exprimé en base 100) et de **coupon** $c$ (en % du
nominal par an) verse :

* un coupon $c$ à chaque date anniversaire de l'échéance ;
* le coupon et le nominal, $c + 100$, à l'**échéance** $T$.

Les **OAT** (Obligations Assimilables du Trésor) sont les obligations à moyen et long terme de l'État
français : coupon **annuel**, remboursement in fine. Les **BTF** (Bons du Trésor à taux Fixe) sont les
titres de moins d'un an, sans coupon (absents de nos fichiers).

### 2.2 Prix pied de coupon, coupon couru, prix plein

Entre deux dates de coupon, le vendeur a « gagné » une fraction du prochain coupon. Le marché cote le
**prix pied de coupon** (*clean price*) et l'acheteur paie en plus le **coupon couru** (*accrued interest*) :

$$
P_{\text{dirty}} = P_{\text{clean}} + \text{CC}, \qquad
\text{CC} = c \times \frac{\text{jours depuis le dernier coupon}}{\text{jours de la période de coupon}}
$$

Le prix qui correspond à la valeur actuelle des flux futurs est le **prix plein** (*dirty price*). C'est
lui qu'on compare à la courbe.

Exemple réel (fichier du 04/12/2026, règlement le 08/12) : OAT 0,75 % 25/11/2028, 13 jours depuis le
coupon du 25/11/2026 : $\text{CC} = 0{,}75 \times 13/365 = 0{,}02671$ — exactement la colonne
`AccruedInterest`.

### 2.3 Date de règlement

Une transaction conclue le jour $J$ (date de cotation) est réglée à **J+2 jours ouvrés** (calendrier
TARGET de la zone euro). Le 04/12/2026 (vendredi) se règle le 08/12 (mardi) ; le 10/12 (jeudi) se règle
le 14/12 (lundi). **Toutes les durées sont mesurées depuis la date de règlement**, car c'est la date à
laquelle le prix est payé.

### 2.4 Conventions de décompte des jours

Transformer deux dates en une durée en années nécessite une convention :

| Convention | Formule | Usage ici |
|---|---|---|
| ACT/365 fixe | $\tau = \dfrac{\text{nb de jours}}{365}$ | temps de la courbe (les deux versions) |
| ACT/ACT ICMA | fraction de la période de coupon, $\dfrac{\text{jours écoulés}}{\text{jours de la période}}$ | coupon couru et rendement actuariel des OAT |

### 2.5 Facteur d'actualisation et taux zéro-coupon

Le **facteur d'actualisation** $d(t)$ est la valeur aujourd'hui d'un euro payé dans $t$ années
(c'est le prix d'un zéro-coupon de nominal 1). Il vérifie $d(0) = 1$ et, avec des taux positifs,
décroît avec $t$.

Le **taux zéro-coupon** de maturité $t$ est le taux qui, composé, donne ce facteur :

$$
d(t) = \frac{1}{(1 + z_a(t))^{t}} \quad \text{(actuariel / annuel)}, \qquad
d(t) = e^{-z_c(t)\, t} \quad \text{(continu)},
$$

donc $z_c(t) = -\dfrac{\ln d(t)}{t}$ et $z_a(t) = e^{z_c(t)} - 1$.
Les tableaux de l'outil donnent les deux (`ZC_%` = actuariel, `ZC_cont_%` = continu).

### 2.6 Taux forward

Le **taux forward** entre $t_1$ et $t_2$ est le taux que l'on peut verrouiller aujourd'hui pour prêter
entre ces deux dates :

$$
\left(1 + F(t_1, t_2)\right)^{t_2 - t_1} = \frac{d(t_1)}{d(t_2)}.
$$

Le **forward instantané** est la limite quand $t_2 \to t_1$ :

$$
f(t) = -\frac{\mathrm{d}\ln d(t)}{\mathrm{d}t}, \qquad
d(t) = \exp\!\left(-\int_0^t f(s)\,\mathrm{d}s\right), \qquad
z_c(t) = \frac{1}{t}\int_0^t f(s)\,\mathrm{d}s .
$$

Le taux ZC continu est donc la **moyenne** des forwards instantanés. Conséquence importante : le
moindre bruit sur la courbe ZC est amplifié sur les forwards (dérivée). C'est pourquoi on juge la
qualité d'une courbe en regardant ses forwards.

### 2.7 Rendement actuariel (YTM)

Le **rendement actuariel** (*yield to maturity*) $y$ d'une obligation est le taux **unique** qui
actualise tous ses flux à son prix plein. À la convention ICMA annuelle :

$$
P_{\text{dirty}} = \sum_{i=0}^{n-1} \frac{\text{CF}_i}{(1+y)^{\,\phi + i}}, \qquad
\phi = \frac{\text{jours (règlement} \to \text{prochain coupon)}}{\text{jours (coupon précédent} \to \text{prochain coupon)}}
$$

où $\text{CF}_i = c$ pour les coupons intermédiaires et $c + 100$ pour le dernier flux. On résout en $y$
par recherche de racine (méthode de Brent). Notre calcul reproduit la colonne `AnnualYield` du fichier
à moins de 0,05 bp (écart dû à l'arrondi du fichier à 3 décimales).

Le YTM est une **moyenne** des taux ZC des dates de flux, pondérée par les flux actualisés. Ce
n'est pas un taux ZC.

### 2.8 Duration modifiée et convexité

La **duration modifiée** mesure la sensibilité relative du prix au rendement :

$$
D_{\text{mod}} = -\frac{1}{P}\frac{\partial P}{\partial y}
= \frac{1}{P\,(1+y)} \sum_i (\phi + i)\,\frac{\text{CF}_i}{(1+y)^{\phi+i}} .
$$

Au premier ordre, $\Delta P \approx -P \, D_{\text{mod}} \, \Delta y$. Cette relation est la clé du critère
d'ajustement (§ 4.3). La **convexité** est le terme du second ordre : à duration égale, un titre plus
convexe (typiquement à coupon bas et très long) vaut davantage quand les taux sont volatils, ce qui fait
baisser son rendement. Ce phénomène explique une partie des « anomalies » des OAT à coupon très bas (§ 7).

### 2.9 Taux pair et effet coupon

Le **taux pair** de maturité $T$ est le coupon $c(T)$ qui donne à une obligation fictive d'échéance $T$
un prix égal à 100 :

$$
c(T) = \frac{1 - d(T)}{\sum_{i} d(t_i)}, \qquad t_i = \text{dates de coupon } (T,\,T-1,\,T-2,\,\dots) .
$$

Dans le code, quand $T$ n'est pas un nombre entier d'années, le premier coupon est en cours et on retire la
fraction déjà courue $a = 1 - t_1$ :
$c(T) = \dfrac{1 - d(T)}{\sum_i d(t_i) - a}$ (prix plein $= 100 + c \cdot a$). Pour $T \le 1$, le taux
pair est le taux ZC actuariel.

**Effet coupon.** Quand la courbe monte, un titre couponné reçoit une partie de ses flux tôt, à des taux
plus bas : son rendement est **inférieur** au taux ZC de son échéance. Ici, la courbe monte de 3,3 %
(1 an) à environ 5,3 % (30 ans) : à 30 ans l'écart entre ZC et taux pair dépasse 20 bp. C'est
fondamental pour comprendre la comparaison à la référence (§ 8.4).

### 2.10 Courbe de taux benchmark, bid / mid

Une **courbe benchmark** (comme la chaîne Reuters `0#FRBMK=`) liste, pour des ténors standards
(1M, 3M, …, 10Y, 30Y, 50Y), le **rendement actuariel d'un titre de référence** existant (le
« benchmark »), généralement l'émission la plus récente et la plus liquide autour de ce ténor. Ce
n'est **pas** une courbe ZC. La cotation **bid** est le prix (ou rendement) auquel le marché achète ; le
**mid** est le milieu entre bid et ask. En prix, bid < mid, donc en rendement bid > mid
(de l'ordre de 0,5 à 2 bp ici).

### 2.11 Point de base

$1 \text{ bp} = 0{,}01\,\% = 10^{-4}$. Toutes les erreurs de l'outil sont exprimées en bp de rendement.

### 2.12 Extrapolation, UFR

Hors de la plage des maturités observées (ici avant 1,2 an et après 45,5 ans), une courbe n'est pas
déterminée par les données : elle est **extrapolée** selon une règle propre à chaque méthode (taux
plat, forward constant, forme paramétrique…). L'**UFR** (*Ultimate Forward Rate*) est un taux forward
de très long terme, fixé de façon réglementaire (EIOPA, Solvabilité II), vers lequel certaines méthodes
font converger la courbe.

---

## 3. Les données

### 3.1 Fichiers d'obligations `data/raw/EGB_Constits_AAMMJJ.csv`

Ce sont les constituants d'un indice d'emprunts d'États de la zone euro (EGB) : 470 obligations de 14 pays par
fichier, 5 dates de cotation (04, 07, 08, 09 et 10/12/2026). On garde les obligations dont `Country = FR` :
**52 OAT**, les mêmes à chaque date, d'échéance 1,2 an (février 2028) à 45,5 ans (mai 2072).

Colonnes utilisées :

| Colonne | Sens | Usage |
|---|---|---|
| `ISIN` | identifiant du titre | clé |
| `Date`, `SettlementDate` | cotation, règlement | origine des temps |
| `Coupon`, `CouponFrequency` | coupon annuel (%), fréquence (1) | échéancier |
| `MaturityDate` | échéance | échéancier |
| `FirstSettlementDate` | 1re date de règlement | début de l'échéancier (version QuantLib) |
| `CleanPrice`, `AccruedInterest` | prix pied de coupon, couru | prix plein |
| `AnnualYield` | rendement actuariel annuel | contrôle de nos calculs |

Les autres colonnes (performances d'indice, spreads, poids…) ne servent pas.

### 3.2 Courbe de référence `data/raw/Curve_1.xlsx`

19 points (1M, 3M, 6M, 9M, 1Y à 10Y, 15Y, 20Y, 25Y, 30Y, 50Y), intitulés *« 0#FRBMK= (December 4th,
2026) Bid Yield »*. Il s'agit des rendements bid des OAT/BTF benchmark au 04/12/2026 (démonstration au § 8.4).
Les ténors sont convertis en années : $1\text{M} = 1/12$, $1\text{Y} = 1$.

### 3.3 Échéancier des flux

Pour une OAT d'échéance $T$ et de coupon $c$ : dates $T, T-1\text{ an}, T-2\text{ ans}, \dots$ tant qu'elles
sont postérieures au règlement ; flux $c$ à chaque date, $c + 100$ à l'échéance. Le temps de chaque flux
est $t = (\text{date} - \text{règlement})/365$.

En réunissant toutes les OAT, on obtient la **matrice des flux** $C \in \mathbb{R}^{n \times m}$
($n = 52$ obligations, $m = 134$ dates distinctes) : $C_{jk}$ = flux de l'obligation $j$ à la date $t_k$.

---

## 4. Formulation mathématique du problème

### 4.1 Prix théorique

Toute méthode produit une fonction d'actualisation $d(\cdot)$. Le prix plein théorique des obligations est

$$
\hat{P}_j = \sum_k C_{jk}\, d(t_k) \quad\Longleftrightarrow\quad \hat{\mathbf P} = C\,\mathbf d .
$$

Toutes les grandeurs (ZC, forwards, taux pair) se déduisent ensuite de $d$ par les formules du § 2. Dans le
code, chaque méthode n'implémente **que** $d(t)$ ; le reste est calculé à un seul endroit
(`zcurve/curve.py`, `zcurve_quantlib/courbes.py`), ce qui garantit des comparaisons homogènes.

### 4.2 Deux philosophies

* **Ajustement exact** : on impose $\hat P_j = P_j$ pour toutes les obligations (bootstrap,
  Smith-Wilson). La courbe passe exactement par les prix, bruit compris.
* **Ajustement lissé** : on choisit $d$ dans une famille régulière (paramétrique ou spline) et on
  minimise les écarts. La courbe ne passe pas exactement par chaque prix, mais elle est régulière.

### 4.3 Critère d'ajustement pondéré « en rendement »

Minimiser les erreurs de **prix** favoriserait les obligations longues (une erreur de 1 bp de rendement
coûte environ 0,2 point de prix sur un 30 ans, 0,02 sur un 2 ans). On veut plutôt minimiser des erreurs de
**rendement**. Avec $\Delta P \approx -P\,D_{\text{mod}}\,\Delta y$ :

$$
\varepsilon_j \;=\; \hat y_j - y_j \;\approx\; -\frac{\hat P_j - P_j}{P_j\, D_{\text{mod},j}}
\qquad\Longrightarrow\qquad
\min_{\theta} \sum_j w_j^2 \left(\hat P_j(\theta) - P_j\right)^2, \quad w_j = \frac{1}{P_j\, D_{\text{mod},j}} .
$$

C'est le critère commun à toutes les méthodes lissées des deux versions (`fitting.yield_weights`,
`QLMarket.weights`). Pour **mesurer** la qualité, on ne se contente pas de cette approximation : on calcule
le rendement actuariel exact $\hat y_j$ correspondant au prix modèle $\hat P_j$, et l'erreur
$\hat y_j - y_j$ en bp.

---

## 5. Méthodes de la version maison (`zcurve/`)

Neuf méthodes, en quatre familles. Identifiants à utiliser dans la ligne de commande entre parenthèses.

### 5.1 Famille Bootstrap (ajustement exact) — `methods/bootstrap.py`

**Principe.** On place un nœud à l'échéance $T_j$ de chaque obligation et on cherche les taux zéro
continus aux nœuds, $\mathbf z = (z_1, \dots, z_n)$, tels que toutes les obligations soient repricées :

$$
F_j(\mathbf z) \;=\; \frac{\sum_k C_{jk}\, e^{-\tilde z(t_k;\mathbf z)\, t_k} - P_j}{P_j} = 0, \qquad j = 1..n,
$$

où $\tilde z(t; \mathbf z)$ est la courbe obtenue en interpolant les nœuds. C'est un système de $n$
équations à $n$ inconnues, résolu par la méthode de Newton (Powell hybride, `scipy.optimize.root`), en
partant des rendements actuariels. Le bootstrap « classique » résout nœud par nœud ; la résolution
globale donne le même résultat pour les interpolations locales, et elle fonctionne aussi pour les
interpolations non locales (cubique). Avant le premier nœud et après le dernier, le taux zéro est
prolongé plat.

Les quatre variantes ne diffèrent que par l'interpolation entre deux nœuds $T_i < t < T_{i+1}$ :

| Identifiant | Interpolation | Formule |
|---|---|---|
| `bootstrap_linear` | linéaire sur les zéros | $z(t) = z_i + \frac{t - T_i}{T_{i+1} - T_i}(z_{i+1} - z_i)$ |
| `bootstrap_flat_forward` | linéaire sur $\ln d$ | $z(t)\,t$ linéaire ⇒ forward constant $f = \frac{z_{i+1}T_{i+1} - z_i T_i}{T_{i+1}-T_i}$ par morceau |
| `bootstrap_cubic` | spline cubique naturelle sur les zéros | polynôme de degré 3 par morceau, $C^2$, $z''=0$ aux extrémités |
| `bootstrap_pchip` | cubique monotone de Fritsch-Carlson | polynôme de degré 3 par morceau, $C^1$, pentes choisies pour ne pas dépasser les nœuds |

**Lecture.** Erreur d'ajustement nulle par construction, mais tout le bruit des prix passe dans la courbe :
les forwards font des dents de scie (§ 8.3). La spline cubique naturelle oscille entre des nœuds très
rapprochés (avril/mai 2055).

### 5.2 Famille paramétrique — `methods/parametric.py`

**Nelson-Siegel** (`nelson_siegel`, 4 paramètres $\beta_0, \beta_1, \beta_2, \tau$). Avec
$L(x) = \dfrac{1 - e^{-x}}{x}$ :

$$
z_c(t) = \beta_0 + \beta_1\, L\!\left(\tfrac{t}{\tau}\right) + \beta_2 \left[ L\!\left(\tfrac{t}{\tau}\right) - e^{-t/\tau} \right],
\qquad
f(t) = \beta_0 + \beta_1 e^{-t/\tau} + \beta_2 \tfrac{t}{\tau} e^{-t/\tau}.
$$

Interprétation : $z_c(\infty) = \beta_0$ (niveau long), $z_c(0) = \beta_0 + \beta_1$ (taux court, donc
$\beta_1$ = pente), $\beta_2$ = bosse dont la position dépend de $\tau$.

**Svensson** (`svensson`, 6 paramètres), méthode utilisée par la BCE et de nombreuses banques centrales :
on ajoute une seconde bosse

$$
z_c(t) = \text{NS}(t) + \beta_3 \left[ L\!\left(\tfrac{t}{\tau_2}\right) - e^{-t/\tau_2} \right].
$$

**Calibration.** Moindres carrés non linéaires sur le critère du § 4.3 (`scipy.optimize.least_squares`,
région de confiance). Le problème est non convexe : on lance l'optimisation depuis une grille de départs
($\tau \in \{0{,}5;1;2;3;5;8\}$ pour NS ; $(\tau_1,\tau_2) \in \{0{,}5;1;2;4\}\times\{3;6;10;15;25\}$ pour
Svensson) et on garde le meilleur. Contraintes : $0 \le \beta_0 \le 20\,\%$,
$|\beta_{1,2,3}| \le 30\,\%$, $\tau_1 \in [0{,}05;30]$, et $\tau_2 = \tau_1 + \Delta\tau$ avec
$\Delta\tau \ge 1$ an. Sans cette dernière contrainte, les deux bosses se confondent, $\beta_2$ et $\beta_3$
deviennent colinéaires et partent à l'infini en sens opposés.

**Lecture.** Courbes très lisses et paramètres interprétables, mais forme trop rigide pour cette courbe
(bosse vers 30 ans puis chute après 40 ans) : 10 à 18 bp d'erreur sur le segment long, et des paramètres
souvent en butée.

### 5.3 Famille splines

#### Rappel : B-splines

Une **B-spline** cubique est une fonction polynomiale de degré 3 par morceaux, $C^2$, définie sur une
suite de nœuds $\kappa_0 \le \kappa_1 \le \dots$. Les fonctions de base $B_k$ se construisent par la
récurrence de Cox-de Boor :

$$
B_{k,0}(t) = \mathbb 1_{[\kappa_k, \kappa_{k+1})}(t), \qquad
B_{k,p}(t) = \frac{t - \kappa_k}{\kappa_{k+p} - \kappa_k} B_{k,p-1}(t) + \frac{\kappa_{k+p+1} - t}{\kappa_{k+p+1} - \kappa_{k+1}} B_{k+1,p-1}(t).
$$

Propriétés utiles : support local (chaque $B_k$ n'est non nul que sur 4 intervalles), positivité,
**partition de l'unité** ($\sum_k B_k = 1$ sur le domaine, si l'on répète les nœuds aux bords
— nœuds « clampés »). Toute spline cubique s'écrit $s(t) = \sum_k a_k B_k(t)$.

#### McCulloch : spline de régression sur la fonction d'actualisation (`mcculloch`)

McCulloch (1971, 1975) modélise directement $d(t) = \sum_{k=0}^{K} a_k B_k(t)$. Avec des nœuds clampés
en 0, seule $B_0$ vaut 1 en 0, donc la contrainte $d(0) = 1$ s'écrit $a_0 = 1$. Le prix est **linéaire**
dans les coefficients :

$$
\hat{\mathbf P} = C\, B\, \mathbf a = X \mathbf a, \qquad X = C B, \quad B_{k\ell} = B_\ell(t_k).
$$

Avec $W = \operatorname{diag}(w_j)$, le critère du § 4.3 est un moindre carré pondéré **à solution
fermée** :

$$
\mathbf a_{1:K} = \arg\min \left\| W\left(X_{:,1:K}\, \mathbf a_{1:K} - (\mathbf P - X_{:,0})\right)\right\|^2 .
$$

Nœuds : règle de McCulloch, environ $\sqrt n$ paramètres, nœuds intérieurs aux quantiles des échéances
(au 04/12, univers filtré : 2,9 ; 5,2 ; 8,2 ; 11,9 ; 25,0 ans). Au-delà de la dernière échéance, taux zéro
prolongé plat.

#### Spline de lissage pénalisée sur les forwards (`smoothing_spline`)

Approche de Fisher, Nychka et Zervos (1995), dans la variante « VRP » (*variable roughness penalty*) de
Waggoner (1997), utilisée par la Fed et la Bank of England. Le **forward** est une spline sur une base
riche (25 B-splines, nœuds tous les 0,5 à 5 ans) :

$$
f(t) = \sum_k \beta_k B_k(t), \qquad d(t) = \exp\!\left(-\sum_k \beta_k \int_0^t B_k(s)\,\mathrm ds\right).
$$

On minimise l'erreur d'ajustement **plus** une pénalité de courbure :

$$
\min_{\boldsymbol\beta}\; \sum_j \varepsilon_j(\boldsymbol\beta)^2 \;+\; \int_0^{T_{\max}} \lambda(t)\, f''(t)^2\, \mathrm dt .
$$

La pénalité s'écrit $\int \lambda f''^2 = \|R\boldsymbol\beta\|^2$ (quadrature sur 600 points), ce qui permet
de l'ajouter comme des résidus supplémentaires dans un Levenberg-Marquardt (jacobien analytique). Profil
de pénalité :

$$
\lambda(t) = \lambda_0 \times 10^{-5} \times
\begin{cases}
1 & \text{si } t_{\min} \le t < 10 \text{ ans} \\
1000 & \text{sinon (long terme, et zone sans donnée avant la 1re OAT)}
\end{cases}
$$

Plus de flexibilité est permise entre la première OAT et 10 ans, où les données sont denses. Waggoner met une pénalité
quasi nulle sous 1 an parce qu'il dispose de T-bills ; ici, sans titre de moins de 1,2 an, on rend au contraire
cette zone rigide.

**Choix de $\lambda_0$ par validation croisée** (5 blocs, grille de 0,01 à 100) : on calibre sur 4/5 des
OAT et on mesure l'erreur de rendement sur le 1/5 restant ; on retient le $\lambda_0$ qui minimise
l'erreur hors échantillon (au 04/12 : 0,3 pour l'univers complet, 3 pour l'univers filtré). La
référence n'intervient jamais dans ce choix.

### 5.4 Smith-Wilson (`smith_wilson`) — `methods/smith_wilson.py`

Méthode réglementaire de l'EIOPA (Solvabilité II). Avec $\omega = \ln(1 + \text{UFR})$ :

$$
d(t) = e^{-\omega t} + \sum_{j} \zeta_j \sum_{k} C_{jk}\, W(t, t_k),
$$

$$
W(t,u) = e^{-\omega(t+u)} \left[ \alpha \min(t,u) - \tfrac12 e^{-\alpha \max(t,u)} \left( e^{\alpha\min(t,u)} - e^{-\alpha\min(t,u)} \right) \right].
$$

Le premier terme est la courbe « ultime » ; le second est une correction dans un espace de fonctions
régulières (le noyau de Wilson). Imposer que toutes les obligations soient exactement repricées donne un
système **linéaire** (nominal ramené à 1) :

$$
C\,\mathbf d = \mathbf p \quad\Longrightarrow\quad
\boldsymbol\zeta = \left(C\, W\, C^\top\right)^{-1}\left(\mathbf p - C\,\boldsymbol\mu\right), \qquad \mu_k = e^{-\omega t_k}.
$$

Au-delà des données, le forward converge vers l'UFR à une vitesse fixée par $\alpha$. Paramètres par
défaut : UFR = 3,30 % (UFR de l'euro), $\alpha = 0{,}10$.

**Lecture.** Inadapté ici : la méthode a été conçue pour des swaps liquides jusqu'à 20 ans avec un UFR
proche du marché. Avec des taux à 5 %, un UFR de 3,3 % et beaucoup de dates de coupon, la correction
oscille fortement entre les OAT (ZC proche de 6 % à 25 ans) et la partie courte est aberrante. On la
conserve comme contre-exemple.

---

## 6. La version QuantLib (`zcurve_quantlib/`)

[QuantLib](https://www.quantlib.org) est la bibliothèque open source de référence en finance
quantitative (C++, utilisée ici via son interface Python, version 1.44).

### 6.1 Ce que QuantLib prend en charge

| Élément | Objet QuantLib |
|---|---|
| Échéancier | `ql.Schedule` annuel, généré à rebours depuis l'échéance |
| Coupon couru, rendement | `ActualActual(ISMA)`, `ql.BondFunctions.bondYield` |
| Duration | `ql.BondFunctions.duration` (modifiée) |
| Règlement | `FixedRateBond(settlementDays=2)` + calendrier `TARGET` |
| Prix de marché | `ql.SimpleQuote` dans un `ql.BondHelper` |
| Valorisation modèle | `ql.DiscountingBondEngine` |
| Courbe | `ql.YieldTermStructure`, base des temps ACT/365F (comme la version maison) |

Contrôles : coupon couru QuantLib = fichier à $5 \cdot 10^{-6}$ près, rendement à 0,05 bp près.

Cas particulier traité : l'OAT `FR0014018OI0` (3,25 % 25/02/2032), émise en mai 2026, court un coupon
depuis le 25/02/2026. L'échéancier doit donc commencer à l'anniversaire de coupon qui précède la première date de
règlement. Sinon, QuantLib suppose un premier coupon court, et le coupon couru calculé est faux de 0,79 point.

### 6.2 Méthodes

| Identifiant | Classe QuantLib | Équivalent maison |
|---|---|---|
| `ql_bootstrap_linear_zero` | `PiecewiseLinearZero` | `bootstrap_linear` |
| `ql_bootstrap_flat_forward` | `PiecewiseLogLinearDiscount` | `bootstrap_flat_forward` |
| `ql_bootstrap_natural_cubic` | `GlobalPiecewiseNaturalCubicZero` | `bootstrap_cubic` |
| `ql_bootstrap_monotone_cubic` | `GlobalPiecewiseMonotonicParabolicCubicZero` | proche de `bootstrap_pchip` |
| `ql_bootstrap_kruger` | `PiecewiseCubicZero` (cubique contrainte de Kruger) | — |
| `ql_nelson_siegel` | `FittedBondDiscountCurve` + `NelsonSiegelFitting` | `nelson_siegel` |
| `ql_svensson` | `FittedBondDiscountCurve` + `SvenssonFitting` | `svensson` |
| `ql_cubic_bsplines` | `FittedBondDiscountCurve` + `CubicBSplinesFitting` | `mcculloch` |
| `ql_exponential_splines` | `FittedBondDiscountCurve` + `ExponentialSplinesFitting` | — |
| `ql_svensson_spread_bsplines` | `SpreadFittingMethod` | — |

Formules propres à QuantLib :

* **Paramétrisation NS/NSS** : QuantLib utilise $\kappa = 1/\tau$, avec un vecteur
  $(\beta_0, \beta_1, \beta_2, \kappa_1, \beta_3, \kappa_2)$.
* **Splines exponentielles** (Li, DeWetering, Lucas, Brenner, Shapiro, 2001, dans l'esprit de
  Vasicek-Fong) : $d(t) = \sum_{k=1}^{9} c_k\, e^{-k\kappa t}$, avec $d(0)=1$ imposé (8 coefficients libres + $\kappa$).
  Les exponentielles décroissantes donnent une extrapolation naturelle du long terme.
* **Spread multiplicatif** : $d(t) = d_{\text{Svensson}}(t) \times d_{\text{spline}}(t)$. Le Svensson capte la
  forme générale, et une B-spline à peu de nœuds corrige ce qu'il ne sait pas décrire.
* **`CubicBSplinesFitting`** : même modèle que McCulloch, $d(t) = \sum_k a_k B_k(t)$, mais la contrainte
  $d(0)=1$ est imposée en exprimant un coefficient en fonction des autres. Il faut 3 nœuds de part et
  d'autre de $[0, T_{\max}]$ (on utilise $-30, -20, -10, 0, \dots, T_{\max}, T_{\max}{+}10, T_{\max}{+}20, T_{\max}{+}30$)
  pour que la base forme une partition de l'unité. Au-delà du dernier nœud la base s'annule, donc on prolonge
  à taux zéro plat après la dernière OAT.

Non disponibles dans QuantLib, donc seulement dans la version maison : la spline de lissage pénalisée et
Smith-Wilson. Testée puis écartée : `GlobalPiecewiseConvexMonotoneZero` (Hagan-West). Le bootstrap itératif
échoue, et le bootstrap global converge mais donne une courbe aberrante (ZC entre 0,5 % et 8,8 % entre deux OAT).

### 6.3 Optimisations permises par la bibliothèque

On les compare systématiquement à l'appel QuantLib « nu » (`optimise=False`) dans
`results_quantlib/RESULTATS.md`.

1. **Poids en rendement** $w_j = 1/(P_j D_j)$ passés à la `FittingMethod` (par défaut, QuantLib pondère en
   $1/D_j$).
2. **Levenberg-Marquardt** (`ql.LevenbergMarquardt`) au lieu du simplexe par défaut pour NS/NSS, avec
   **plusieurs points de départ** (argument `guess` de `FittedBondDiscountCurve`) et des **bornes**
   (`ql.NonhomogeneousBoundaryConstraint`) : 25 à 60 fois moins d'itérations. Surtout, le réglage par
   défaut converge vers des paramètres absurdes ($\beta_0 \approx -4466$, $\kappa < 0$ : ZC à −4 % à
   80 ans). Son erreur en échantillon est plus faible, mais la courbe est inutilisable.
3. **Solution exacte comme point de départ** pour les méthodes linéaires en leurs coefficients
   (B-splines, splines exponentielles à $\kappa$ fixé, spread B-spline). La fonction
   $\mathbf a \mapsto d(t;\mathbf a)$ est affine :
   $$d(t;\mathbf a) = d(t;\mathbf 0) + \sum_k a_k\,\big[d(t;\mathbf e_k) - d(t;\mathbf 0)\big].$$
   On évalue la base **avec QuantLib lui-même** (constructeur « paramètres » de
   `FittedBondDiscountCurve`), on résout le moindre carré pondéré du § 5.3, puis le simplexe QuantLib ne fait
   plus que polir. Pour les splines exponentielles, on balaie une grille de $\kappa$. Gains : temps divisé par
   1,7 à 3,5, et 5,4 → 1,7 bp d'erreur pour les splines exponentielles.
4. **Bootstrap global** (`ql.GlobalBootstrap`) pour les interpolations non locales : le bootstrap itératif
   par défaut échoue (« root not bracketed » sur les OAT avril/mai 2055, d'échéances distantes d'un mois).
5. **Patron observateur** : les obligations, quotes et helpers sont construits une fois ;
   `QLMarket.set_date(fichier)` met à jour la date d'évaluation et les prix, et toute courbe construite
   dessus se recalcule automatiquement à la prochaine requête. C'est gratuit pour un bootstrap. Pour une
   courbe ajustée, c'est mesuré plus lent qu'une reconstruction explicite (QuantLib relance son simplexe
   générique au lieu de la résolution exacte).

### 6.4 Pièges rencontrés

* **Effet de bord de l'observateur** : attacher un moteur de valorisation (`setPricingEngine`) à une
  obligation contenue dans un `BondHelper` notifie toutes les courbes construites dessus, qui se
  recalibrent silencieusement. On valorise donc sur une **copie indépendante** de chaque obligation
  (`_Line.pricer`).
* **Base B-spline incomplète** : sans le troisième nœud extérieur à chaque bord, l'erreur passait de 4 à 18 bp.
* **Hagan-West** : pas d'extrapolation implémentée (« derivative not implemented ») ; l'enveloppe
  `Courbe` prolonge alors à taux plat.

---

## 7. Sélection de l'univers d'obligations

Deux univers sont évalués pour chaque méthode :

* **complet** : les 52 OAT ;
* **filtré** : exclusion **statistique** des titres aberrants, sans jamais utiliser la référence.

Procédure itérative (`zcurve/selection.py`, `zcurve_quantlib/evaluation.py`) :

1. ajuster une spline de régression McCulloch (resp. `CubicBSplinesFitting`) sur les titres retenus ;
2. calculer les écarts de rendement $e_j$ et leur **z-score robuste**
   $$z_j = \frac{e_j - \operatorname{médiane}(e)}{1{,}4826 \times \operatorname{MAD}(e)}, \qquad \operatorname{MAD}(e) = \operatorname{médiane}\big|e - \operatorname{médiane}(e)\big| ;$$
   (le facteur 1,4826 rend la MAD comparable à un écart-type pour une loi normale ; médiane et MAD ne
   sont pas influencées par les valeurs aberrantes, contrairement à la moyenne et l'écart-type) ;
3. retirer le titre de plus grand $|z_j|$ s'il dépasse 3, puis recommencer.

La plus courte et la plus longue OAT sont protégées : elles portent seules l'information sur leur segment.

Résultat au 04/12/2026 (identique dans les deux versions) : 6 OAT exclues, **toutes à coupon bas**.

| ISIN | Coupon | Maturité | Écart (bp) | z robuste |
|---|---|---|---|---|
| FR0013480613 | 0,75 % | 25,5 ans | +13,2 | 6,7 |
| FR0014004J31 | 0,75 % | 26,5 ans | +15,4 | 8,8 |
| FR0014002JM6 | 0,50 % | 17,6 ans | +8,8 | 4,1 |
| FR0013404969 | 1,50 % | 23,5 ans | +8,0 | 4,4 |
| FR0013515806 | 0,50 % | 13,5 ans | +7,2 | 4,1 |
| FR0013234333 | 1,75 % | 12,6 ans | +6,2 | 3,4 |

Un écart positif signifie que le rendement modèle est supérieur au rendement de marché : ces titres cotent
« cher ». C'est un phénomène connu : à duration égale, un titre à coupon bas est plus convexe (§ 2.8), il
est souvent détenu par des investisseurs qui ne le vendent pas (rareté), et il a parfois des traitements
fiscaux ou comptables particuliers. Son prix reflète donc autre chose que la courbe des taux. C'est la même
logique que les filtres des banques centrales (BCE, Fed, Banque de France).

---

## 8. Évaluation des courbes

Code : `zcurve/evaluation.py` et `zcurve_quantlib/evaluation.py`.

### 8.1 Ajustement en échantillon

Erreur exacte de rendement par obligation, $\varepsilon_j = \hat y_j - y_j$ (bp), et ses statistiques :

$$
\text{RMSE} = \sqrt{\tfrac1n \textstyle\sum_j \varepsilon_j^2}, \qquad
\text{MAE} = \tfrac1n \textstyle\sum_j |\varepsilon_j|, \qquad
\text{Max} = \max_j |\varepsilon_j| .
$$

Ces mesures ne suffisent pas : un ajustement exact a une erreur nulle mais n'est pas forcément une bonne courbe.

### 8.2 Validation croisée « leave-one-out » (LOO)

Pour chaque OAT $j$ (sauf la première et la dernière, dont la prévision serait une extrapolation), on
recalibre la méthode **sans** elle, puis on mesure l'erreur de rendement sur cette OAT :

$$
\text{LOO-RMSE} = \sqrt{\frac{1}{n-2}\sum_{j=2}^{n-1}\left(\hat y_j^{(-j)} - y_j\right)^2} .
$$

C'est le critère principal de choix de méthode. Il mesure la capacité à **prévoir** le prix d'un titre
non utilisé, donc à séparer le signal (la courbe) du bruit. Un bootstrap y perd son avantage, puisqu'il
« apprenait » le bruit. Pour aller vite, les méthodes non linéaires repartent de la solution complète (départ à chaud).

### 8.3 Régularité des forwards

$$
\text{Rugosité} = \sqrt{\frac{1}{N}\sum_{i} f''(t_i)^2}, \qquad t_i \in [1, 30] \text{ ans (600 points)}, \text{ en bp/an}^2 .
$$

Une courbe économiquement plausible a des forwards lisses (2 à 20 bp/an² pour les méthodes lissées). Les
bootstraps sont de l'ordre de $10^4$ : forwards en dents de scie, inutilisables pour calculer des
forwards ou couvrir.

### 8.4 Comparaison à la courbe de référence

**Nature de la référence.** Pour chaque ténor, on cherche l'OAT de maturité voisine (±1,5 an) dont le
rendement de marché est le plus proche de la référence :

| Ténor | Référence | OAT | Maturité | YTM marché | Écart |
|---|---|---|---|---|---|
| 10Y | 4,5309 % | 3,70 % nov. 2036 | 9,97 ans | 4,5247 % | 0,6 bp |
| 15Y | 4,8869 % | 3,60 % mai 2042 | 15,47 ans | 4,8761 % | 1,1 bp |
| 20Y | 4,9897 % | 4,10 % mai 2046 | 19,47 ans | 4,9851 % | 0,5 bp |
| 30Y | 5,1322 % | 4,40 % mai 2057 | 30,48 ans | 5,1274 % | 0,5 bp |
| 50Y | 4,3153 % | 0,50 % mai 2072 | 45,49 ans | 4,2979 % | 1,7 bp |

(tableau complet dans `results/tables/diagnostic_reference.csv`). Les écarts de 0,5 à 2 bp, toujours dans
le même sens (cotation bid), montrent que la référence est la **chaîne des rendements des OAT benchmark**.
On remarque aussi que le benchmark « 15 ans » a en réalité 15,5 ans et que le « 50 ans » est un titre de
45,5 ans à coupon 0,5 %.

**Conséquence : trois comparaisons, toujours en bp.**

1. **Principale** : taux pair du modèle (§ 2.9) − référence. On compare des rendements de titres couponnés
   à des rendements de titres couponnés.
2. ZC du modèle − **ZC implicite de la référence**. La référence est « bootstrappée » comme une courbe de
   taux pair : taux pair interpolés linéairement aux échéances annuelles $n = 1, 2, \dots$, puis
   $$d(n) = \frac{1 - c_n \sum_{i<n} d(i)}{1 + c_n}, \qquad z_a(n) = d(n)^{-1/n} - 1 ;$$
   sous 1 an, le taux de référence est pris comme taux ZC (BTF). La version QuantLib fait la même chose avec
   un `PiecewiseLogLinearDiscount` sur des `FixedRateBondHelper` au pair et des `BondHelper` zéro-coupon.
3. Pour mémoire : ZC du modèle − référence brute. Cette comparaison n'est pas homogène : l'écart croît avec la maturité (effet coupon,
   jusqu'à +30 bp).

**Zones**, rapportées séparément :

* **court < 1 an (extrapolé)** : aucune OAT de moins de 1,2 an, la référence y reflète des BTF (taux
  monétaires, plus bas que l'extrapolation de la courbe obligataire) ;
* **cœur 1-30 ans** : zone couverte par les OAT, c'est là que l'objectif « moins de 10 bp » a un sens ;
* **très long 50 ans (extrapolé)** : la dernière OAT a 45,5 ans.

### 8.5 Stabilité dans le temps

La méthode recommandée est recalibrée sur les 5 dates (même univers filtré). On vérifie que l'erreur
d'ajustement reste stable (1,4 à 1,5 bp en maison, 1,7 à 1,8 bp en QuantLib) et que les mouvements de
courbe sont réguliers (quelques bp par jour, de façon cohérente sur toute la courbe).

---

## 9. Résultats et interprétation

Date : 04/12/2026. Rapports complets : [results/RESULTATS.md](../results/RESULTATS.md) et
[results_quantlib/RESULTATS.md](../results_quantlib/RESULTATS.md).

### 9.1 Synthèse, univers filtré (46 OAT)

| Version | Méthode | Ajust. RMSE (bp) | LOO RMSE (bp) | Rugosité fwd | max \|pair − réf\| 1-30A | RMSE 1-30A | < 1A max | 50A |
|---|---|---|---|---|---|---|---|---|
| maison | bootstrap_linear | 0,0 | 3,3 | 32 979 | 7,0 | 3,0 | 56,4 | 33,8 |
| maison | bootstrap_flat_forward | 0,0 | 3,9 | 32 863 | 6,9 | 2,9 | 56,4 | 33,6 |
| maison | bootstrap_cubic | 0,0 | 6,1 | 7 640 | 15,2 | 4,9 | 56,4 | 33,5 |
| maison | bootstrap_pchip | 0,0 | 3,0 | 29 138 | 6,3 | 2,9 | 56,4 | 34,4 |
| maison | nelson_siegel | 7,8 | 5,3 | 2,3 | 14,3 | 5,4 | 23,6 | 45,5 |
| maison | svensson | 6,1 | 5,5 | 1,9 | 11,8 | 4,2 | 39,3 | 35,5 |
| maison | mcculloch | 1,8 | 2,2 | 2,7 | 9,3 | 3,8 | 36,1 | 34,0 |
| maison | **smoothing_spline** | **1,5** | **2,2** | 18,9 | **8,3** | 3,6 | 37,4 | **4,7** |
| maison | smith_wilson | 0,0 | 9,2 | 5 773 | 34,2 | 10,1 | 210,3 | 21,7 |
| QuantLib | ql_bootstrap_linear_zero | 0,0 | 3,3 | 32 979 | 7,0 | 3,0 | 56,4 | 10,1 |
| QuantLib | ql_bootstrap_flat_forward | 0,0 | 3,9 | 32 863 | 6,9 | 3,0 | 56,4 | 13,4 |
| QuantLib | ql_bootstrap_natural_cubic | 0,0 | 6,1 | 7 641 | 15,2 | 4,9 | 56,0 | 7,7 |
| QuantLib | ql_bootstrap_monotone_cubic | 0,0 | 3,4 | 19 812 | 6,6 | 2,9 | 56,4 | 4,0 |
| QuantLib | ql_bootstrap_kruger | 0,0 | 3,0 | 29 147 | 6,3 | 2,9 | 56,4 | 6,2 |
| QuantLib | ql_nelson_siegel | 9,1 | 5,0 | 2,8 | 16,4 | 7,3 | 13,8 | 35,1 |
| QuantLib | ql_svensson | 5,2 | 4,8 | 2,1 | 9,8 | 4,2 | 26,9 | 24,8 |
| QuantLib | **ql_cubic_bsplines** | **1,8** | **2,2** | 2,7 | **9,3** | 3,8 | 36,1 | 34,0 |
| QuantLib | ql_exponential_splines | 1,7 | 2,6 | 2,8 | 8,8 | 3,8 | 33,4 | 1,2 |
| QuantLib | ql_svensson_spread_bsplines | 2,3 | 3,0 | 3,7 | 11,0 | 4,1 | 34,7 | 34,4 |

Sur l'univers complet, toutes les méthodes lissées se dégradent : LOO de 4 à 7 bp, et 11 à 18 bp d'écart
max à la référence sur 1-30 ans. Cela justifie le filtre.

### 9.2 Ce qu'il faut retenir

* **Méthode recommandée** : une spline lissée sur l'univers filtré — `smoothing_spline` (maison) ou
  `ql_cubic_bsplines` (QuantLib, identique à `mcculloch`). Le choix repose sur la meilleure erreur hors
  échantillon (2,2 bp) et sur des forwards lisses, **pas sur la référence**.
* **Objectif des 10 bp** : atteint sur toute la zone couverte par les OAT (1-30 ans), avec un écart max de
  8,3 bp (maison) et 9,3 bp (QuantLib). L'écart max est au 15 ans, dont le benchmark a 15,5 ans : à cette
  maturité la courbe monte d'environ 6 bp par demi-année, ce qui explique l'essentiel de l'écart.
* **Bootstraps** : très proches de la référence (6-7 bp), ce qui est logique puisqu'elle est faite de rendements de
  titres individuels. En revanche, leurs forwards sont inexploitables et ils reproduisent le bruit de prix.
* **Nelson-Siegel / Svensson** : trop rigides pour une courbe qui monte jusqu'à 30 ans puis redescend après
  40 ans. Erreurs de 10 à 18 bp sur le long terme et paramètres en butée.
* **Smith-Wilson** : inadapté à ces données (§ 5.4).
* **Sous 1 an** : 14 à 60 bp d'écart selon la méthode (210 bp pour Smith-Wilson). C'est irréductible avec
  ces données : il faudrait des BTF. Nous ne l'avons pas « forcé ».
* **À 50 ans** : les méthodes qui prolongent la tendance des forwards (spline de lissage, splines
  exponentielles, bootstraps QuantLib) restent à moins de 15 bp. Celles qui prolongent à taux zéro plat
  sont à environ 30 bp. C'est une extrapolation : le résultat dépend de la règle choisie, pas des données.
* **Les deux versions se valident mutuellement** : les méthodes équivalentes donnent des courbes identiques
  à moins de 0,01 bp (bootstraps linéaire et flat-forward, McCulloch ↔ `CubicBSplinesFitting`). Les écarts
  restants viennent d'interpolations qui ne sont pas strictement les mêmes (PCHIP vs cubique monotone
  parabolique) ou des minima locaux de NS/Svensson ([COMPARAISON_VERSIONS.md](COMPARAISON_VERSIONS.md)).

### 9.3 Figures

| Figure | Contenu |
|---|---|
| `results/figures/01_nature_reference.png` | ZC vs taux pair vs rendements d'OAT vs référence ; écart ZC/pair à la référence |
| `results/figures/02_courbes_zc.png`, `03_courbes_pair.png`, `04_forwards.png` | courbes par famille, zones d'extrapolation grisées |
| `results/figures/05_ecarts_reference.png` | écarts taux pair − référence par ténor, méthode et univers |
| `results/figures/06_residus.png` | résidus par OAT, titres exclus et coupons bas signalés |
| `results/figures/07_validation_croisee.png` | erreurs LOO par OAT |
| `results/figures/08_historique.png` | courbe recommandée sur les 5 dates |
| `results_quantlib/figures/01`-`06` | mêmes analyses côté QuantLib + gain des optimisations (`05`) |

---

## 10. Utilisation de l'outil

### 10.1 Installation

Le projet est décrit par `pyproject.toml` (dépendances : numpy, scipy, pandas, openpyxl, matplotlib,
QuantLib ; groupe `dev` : pytest), et les versions exactes sont figées dans `uv.lock`.

```bash
uv sync            # crée .venv et installe tout
uv run pytest -q   # 47 tests
```

### 10.2 Ligne de commande

Deux commandes, une par version : `zcurve` et `zcurve-ql` (ou `python -m zcurve` / `python -m zcurve_quantlib`).

| Sous-commande | Rôle | Options principales |
|---|---|---|
| `methodes` | liste des méthodes | — |
| `courbe` | construit une courbe et affiche/écrit sa table | `--fichier`, `--methode`, `--univers complet\|filtre`, `--tenors 1,2,5`, `--sortie courbe.csv`, `--residus residus.csv`, `--pays FR` |
| `comparer` | compare les méthodes à la référence | `--fichier`, `--reference`, `--methode`, `--univers`, `--detail` |
| `rapport` | régénère le dossier de résultats | `--sortie`, `--date-ref`, `--recommandee`, `--sans-loo` |

```bash
uv run zcurve courbe --fichier data/raw/EGB_Constits_261210.csv --methode smoothing_spline \
                     --univers filtre --sortie courbe.csv --residus residus.csv
uv run zcurve-ql courbe --fichier data/raw/EGB_Constits_261210.csv --methode ql_cubic_bsplines
uv run zcurve comparer --detail
uv run zcurve rapport                       # ~30 s
uv run zcurve-ql rapport                    # ~4 min (validation croisée de 10 méthodes x 2 univers)
uv run python scripts/comparer_versions.py  # -> docs/COMPARAISON_VERSIONS.md
```

**Ajouter une date** : déposer un nouveau fichier `EGB_Constits_AAMMJJ.csv` dans `data/raw/`. La date est lue
dans le nom du fichier, et le rapport l'inclut dans l'historique. **Autre pays** : `--pays DE`, etc. Seuls les
coupons annuels sont gérés, ce qui couvre la plupart des emprunts d'État de la zone euro ; l'Italie est semestrielle.

### 10.3 API Python

```python
# version maison
from zcurve.market import load_egb_csv
from zcurve.selection import select
from zcurve import methods

m = load_egb_csv("data/raw/EGB_Constits_261204.csv")
m_f, exclues = select(m, "filtre")
res = methods.fit("smoothing_spline", m_f)
res.curve.df([1, 5, 30])         # facteurs d'actualisation
res.curve.zero(10)               # ZC actuariel 10 ans (décimal) ; zero(t, "cont") pour le continu
res.curve.forward(10)            # forward instantané
res.curve.par(10)                # taux pair
res.curve.table()                # tout, sur une grille de maturités
res.bond_table()                 # écarts OAT par OAT
res.summary()                    # RMSE / MAE / Max

# version QuantLib
from zcurve_quantlib.marche import QLMarket
from zcurve_quantlib import methodes, evaluation
m = QLMarket("data/raw/EGB_Constits_261204.csv")
idx, exclues = evaluation.univers(m, "filtre")
res = methodes.fit("ql_cubic_bsplines", m, idx)
res.courbe.ts                    # ql.YieldTermStructure utilisable partout dans QuantLib
m.set_date("data/raw/EGB_Constits_261210.csv")   # nouvelle date : les courbes suivent
```

### 10.4 Sorties

| Fichier | Contenu |
|---|---|
| `courbes/zc_AAAAMMJJ_<methode>_filtre.csv` | colonnes `T`, `DF`, `ZC_%` (actuariel), `ZC_cont_%`, `Forward_inst_%`, `Pair_%` |
| `courbes/zc_AAAAMMJJ_toutes_methodes_<univers>.csv` | ZC actuariel (%) de chaque méthode sur une grille de maturités |
| `tables/synthese_methodes.csv` | tableau du § 9.1 (les deux univers) |
| `tables/comparaison_ref_<univers>_<methode>.csv` | comparaison ténor par ténor (pair, ZC implicite, ZC brut, zone) |
| `tables/ecarts_pair_vs_ref_<univers>.csv` | écarts taux pair − référence, toutes méthodes |
| `tables/obligations_exclues.csv` | titres écartés par le filtre |
| `tables/obligations_residus_recommandee.csv` | prix et rendements modèles OAT par OAT |
| `tables/historique_recommandee.csv` | méthode recommandée sur les 5 dates |
| `tables/diagnostic_reference.csv` (maison) | appariement ténor de référence ↔ OAT benchmark |
| `tables/optimisations.csv`, `bootstrap_iteratif_vs_global.csv` (QuantLib) | gains des optimisations |

---

## 11. Architecture du code et tests

```
data/raw/                     entrées : 5 fichiers EGB + Curve_1.xlsx
zcurve/                       VERSION MAISON
  market.py                   Bond (échéancier, YTM ICMA, duration), BondMarket (matrice C, prix, YTM),
                              lecture des fichiers et de la référence
  curve.py                    ZeroCurve : df -> zero / forward / par / table (commun à toutes les méthodes)
  fitting.py                  poids en rendement, FitResult (erreurs exactes, résumés)
  selection.py                univers complet / filtré
  methods/__init__.py         registre METHODS : identifiant -> (famille, fonction, description)
  methods/bootstrap.py        NodeCurve + résolution du système exact
  methods/parametric.py       NelsonSiegelSvensson + calibration multi-départs
  methods/splines.py          McCulloch (SplineDiscountCurve), spline de lissage (ForwardSplineCurve), CV
  methods/smith_wilson.py     noyau de Wilson, SmithWilsonCurve
  evaluation.py               référence (ParBootstrapCurve), zones, diagnostic, LOO, rugosité, stabilité
  report.py                   figures, CSV, RESULTATS.md
  __main__.py                 ligne de commande
zcurve_quantlib/              VERSION QUANTLIB (même découpage, aucun import de zcurve)
  marche.py                   QLMarket : obligations QuantLib, quotes, helpers, set_date
  courbes.py                  Courbe : enveloppe d'un YieldTermStructure
  methodes.py                 bootstraps, FittedBondDiscountCurve, optimisations, registre METHODES
  evaluation.py               filtre, référence QuantLib, LOO, observateur, tableau des optimisations
  rapport.py, __main__.py
scripts/comparer_versions.py  seul endroit qui importe les deux versions
results/, results_quantlib/   sorties générées (ne pas éditer à la main)
docs/                         cette documentation + résumés
tests/                        test_zcurve.py (26 tests), test_quantlib.py (21 tests)
```

**Ajouter une méthode** (version maison) : écrire une fonction `fit(market, **options) -> FitResult` qui
construit une sous-classe de `ZeroCurve` implémentant `df(t)`, puis l'enregistrer dans
`methods/__init__.py`. Elle est alors disponible en ligne de commande et figure automatiquement dans les
rapports, la validation croisée et les comparaisons. Même principe côté QuantLib avec `METHODES`.

**Ce que vérifient les tests :**

* conventions : notre YTM et celui de QuantLib reproduisent `AnnualYield`, le couru QuantLib reproduit
  `AccruedInterest`, la date de règlement est la bonne ;
* cohérence : une courbe plate donne un taux pair égal au taux ZC ; bootstrapper une courbe de taux pair puis
  recalculer les taux pair redonne l'entrée ;
* méthodes : les ajustements exacts repricent à moins de 0,001 bp, toutes les courbes sont saines
  ($0 < d < 1$, $d(0) = 1$, taux entre 2 et 7 %), les méthodes lissées ajustent à moins de 10 bp, la
  calibration Svensson optimisée a des paramètres admissibles ;
* QuantLib : le patron observateur met bien à jour la courbe quand on change de date ;
* objectif : la méthode recommandée de chaque version reste sous 10 bp de la référence sur 1-30 ans.

---

## 12. Limites et pistes d'amélioration

* **Partie courte** : ajouter des BTF, ou un ancrage monétaire (€STR), comme instruments zéro-coupon. Avec
  la structure actuelle, il suffirait de les ajouter à la matrice des flux (un seul flux de 100).
* **Effet coupon / convexité** : plutôt que d'exclure les OAT à coupon bas, on pourrait modéliser
  explicitement leur prime (terme de convexité dépendant de la volatilité, ou spread fonction du coupon).
* **Comparaison benchmark exacte** : connaître la liste des titres benchmark Reuters permettrait de comparer
  le rendement modèle de **chaque** benchmark à sa cotation, au lieu d'un taux pair au ténor nominal.
* **Bid / mid** : la référence est cotée bid ; un écart systématique de 0,5 à 2 bp en provient.
* **Smith-Wilson** : un UFR et un « point de dernière liquidité » adaptés (ou une calibration sur des
  swaps) le rendraient pertinent pour l'extrapolation très longue.
* **Lissage temporel** : utiliser la courbe de la veille comme a priori (pénalité de variation) stabiliserait
  encore la courbe dans le temps.

---

## 13. Glossaire

| Terme | Définition |
|---|---|
| **bp** | point de base, 0,01 % |
| **BTF** | Bon du Trésor à taux Fixe, titre de moins d'un an sans coupon |
| **Bootstrap** | construction d'une courbe en ajustant exactement les instruments, de proche en proche ou globalement |
| **Clean / dirty price** | prix pied de coupon / prix plein (avec coupon couru) |
| **Coupon couru** | fraction du coupon en cours due au vendeur |
| **Courbe benchmark** | rendements des titres de référence à des ténors standards |
| **Duration modifiée** | sensibilité relative du prix au rendement |
| **Effet coupon** | écart entre le rendement d'un titre couponné et le taux ZC de son échéance |
| **Extrapolation** | prolongement de la courbe hors de la plage des données |
| **Facteur d'actualisation** $d(t)$ | valeur aujourd'hui d'un euro payé en $t$ |
| **Forward instantané** $f(t)$ | taux d'emprunt sur un instant futur, $-\mathrm d\ln d/\mathrm dt$ |
| **ICMA / ACT-ACT** | convention de décompte des obligations d'État de la zone euro |
| **LOO** | validation croisée « leave-one-out » |
| **MAD** | écart absolu médian, mesure de dispersion robuste |
| **OAT** | Obligation Assimilable du Trésor (France) |
| **Patron observateur** | mécanisme QuantLib où les objets dépendants se recalculent quand une donnée change |
| **Taux pair** | coupon d'une obligation qui vaut exactement 100 |
| **Ténor** | maturité standard (1M, 2Y, 10Y…) |
| **UFR** | taux forward ultime vers lequel converge une courbe extrapolée (réglementation EIOPA) |
| **YTM** | rendement actuariel, taux unique actualisant tous les flux au prix |
| **ZC** | zéro-coupon : taux d'actualisation d'un flux unique |

---

## 14. Références

* Nelson, C. R., Siegel, A. F. (1987). *Parsimonious Modeling of Yield Curves*. Journal of Business, 60(4).
* Svensson, L. E. O. (1994). *Estimating and Interpreting Forward Interest Rates: Sweden 1992–1994*. NBER WP 4871.
* McCulloch, J. H. (1971). *Measuring the Term Structure of Interest Rates*. Journal of Business, 44(1) ;
  (1975) *The Tax-Adjusted Yield Curve*. Journal of Finance, 30(3).
* Vasicek, O., Fong, H. G. (1982). *Term Structure Modeling Using Exponential Splines*. Journal of Finance, 37(2).
* Fisher, M., Nychka, D., Zervos, D. (1995). *Fitting the Term Structure of Interest Rates with Smoothing Splines*. FEDS 95-1.
* Waggoner, D. F. (1997). *Spline Methods for Extracting Interest Rate Curves from Coupon Bond Prices*. FRB Atlanta WP 97-10.
* Li, B., DeWetering, E., Lucas, G., Brenner, R., Shapiro, A. (2001). *Merrill Lynch Exponential Spline Model*. Merrill Lynch Working Paper.
* Anderson, N., Sleath, J. (2001). *New Estimates of the UK Real and Nominal Yield Curves*. Bank of England WP 126.
* Gürkaynak, R., Sack, B., Wright, J. (2007). *The U.S. Treasury Yield Curve: 1961 to the Present*. Journal of Monetary Economics, 54(8).
* Hagan, P., West, G. (2006). *Interpolation Methods for Curve Construction*. Applied Mathematical Finance, 13(2).
* Smith, A., Wilson, T. (2001). *Fitting Yield Curves with Long Term Constraints*. Bacon & Woodrow ;
  EIOPA (2022). *Technical documentation of the methodology to derive EIOPA's risk-free interest rate term structures*.
* Fritsch, F. N., Carlson, R. E. (1980). *Monotone Piecewise Cubic Interpolation*. SIAM J. Numer. Anal., 17(2).
* Ballabio, L. *Implementing QuantLib* ; documentation QuantLib : <https://www.quantlib.org>.
