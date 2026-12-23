# Documentation complète — Courbes-ZC

Construction de la courbe zéro-coupon de l'État français à partir des prix des OAT, étendue aux
10 principaux émetteurs souverains de la zone euro (France, Allemagne, Italie, Espagne, Portugal, Autriche,
Belgique, Finlande, Irlande, Pays-Bas).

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
9. [Résultats pour la France](#9-résultats-pour-la-france)
10. [Analyse multi-pays : 10 courbes de la zone euro](#10-analyse-multi-pays--10-courbes-de-la-zone-euro)
11. [Utilisation de l'outil](#11-utilisation-de-loutil)
12. [Architecture du code et tests](#12-architecture-du-code-et-tests)
13. [Limites et pistes d'amélioration](#13-limites-et-pistes-damélioration)
14. [Glossaire](#14-glossaire)
15. [Références](#15-références)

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

La France est le cas d'étude détaillé (§ 9). Le même outil construit les courbes des 9 autres pays dont
`Curve_1.xlsx` fournit une référence (§ 10). Avoir 10 marchés différents a servi à éprouver les conventions,
le filtre et le choix de méthode, et à corriger ce qui ne tenait que sur la France.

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

### 2.13 Spread souverain, titres verts

Les États de la zone euro empruntent tous en euros, mais pas au même taux : le **spread** d'un pays est l'écart
entre son taux et celui de l'Allemagne (le Bund, référence sans risque de la zone) à la même maturité. Il
rémunère le risque de crédit et la liquidité. Comparer des **taux zéro-coupon** (et non des rendements de titres
aux coupons différents) donne un spread propre à chaque maturité, sans effet coupon.

Un **titre vert** (*green bond*) finance des dépenses environnementales. L'Allemagne émet des Bunds verts
« jumeaux » d'un Bund conventionnel (même coupon, même échéance). Leur rendement légèrement plus bas, de
l'ordre du point de base, est la **prime verte** (*greenium*) que les investisseurs acceptent de payer.

---

## 3. Les données

### 3.1 Fichiers d'obligations `data/raw/EGB_Constits_AAMMJJ.csv`

Ce sont les constituants d'un indice d'emprunts d'États de la zone euro (EGB) : 469 obligations de 14 pays par
fichier, 5 dates de cotation (04, 07, 08, 09 et 10/12/2026), les mêmes titres à chaque date. Pour la France :
**52 OAT**, d'échéance 1,2 an (février 2028) à 45,5 ans (mai 2072). Les 10 pays qui ont une courbe de
référence :

| Pays | Titres | Coupon | Maturités (ans) | Particularités |
|---|---|---|---|---|
| France (FR) | 52 | annuel | 1,2 – 45,5 | — |
| Allemagne (DE) | 66 (58 après retrait des jumeaux verts) | annuel | 1,0 – 29,7 | 8 Bunds verts jumeaux, 11 premiers coupons longs |
| Italie (IT) | 94 | **semestriel** | 1,2 – 45,3 | paiements ajustés au jour ouvré |
| Espagne (ES) | 53 | annuel | 1,2 – 44,9 | paiements ajustés au jour ouvré |
| Portugal (PT) | 20 | annuel | 1,9 – 27,5 | |
| Autriche (AT) | 32 | annuel | 1,2 – **93,6** | deux obligations centenaires (2117, 2120) |
| Belgique (BE) | 35 | annuel | 1,3 – 44,6 | |
| Finlande (FI) | 26 | annuel | 1,6 – 28,4 | colonnes de rendement inversées dans le fichier |
| Irlande (IE) | 17 | annuel | 1,4 – 28,9 | |
| Pays-Bas (NL) | 24 | annuel | 1,1 – 29,1 | |

Colonnes utilisées :

| Colonne | Sens | Usage |
|---|---|---|
| `ISIN`, `Country` | identifiant du titre, pays | clé, sélection |
| `Date`, `SettlementDate` | cotation, règlement | origine des temps |
| `Coupon`, `CouponFrequency` | coupon annuel (%), fréquence (1 ou 2) | échéancier |
| `MaturityDate` | échéance | échéancier |
| `FirstSettlementDate` | 1re date de règlement (émission) | premier coupon irrégulier |
| `CleanPrice`, `AccruedInterest` | prix pied de coupon, couru | prix plein ; déduction de l'échéancier |
| `AnnualYield`, `SemiAnnualYield` | rendements actuariels | contrôle de nos calculs |
| `FaceValue` | encours | choix entre titres jumeaux |

Les autres colonnes (performances d'indice, spreads, poids…) ne servent pas.

### 3.2 Courbes de référence `data/raw/Curve_1.xlsx`

Une colonne par pays, intitulée *« 0#XXBMK= (December 4th, 2026) Bid Yield »* (XX = FR, DE, IT, ES, PT, AT,
BE, FI, IE, NL) ; ténors de 1M à 95Y, tous les pays ne cotant pas tous les ténors (19 points pour la France,
18 pour l'Allemagne, 20 pour l'Autriche qui va jusqu'à 95 ans, 10 pour la Finlande). Il s'agit des
rendements bid des titres benchmark de chaque pays au 04/12/2026 (démonstration au § 8.4). La première version
du fichier ne contenait que la colonne France, dont les valeurs sont inchangées. Les ténors sont convertis en
années : $1\text{M} = 1/12$, $1\text{Y} = 1$.

### 3.3 Échéancier des flux

Pour un titre d'échéance $T$, de coupon annuel $c$ et de fréquence $f$ (1 ou 2) : dates
$T, T - \tfrac{1}{f}, T - \tfrac{2}{f}, \dots$ tant qu'elles sont postérieures au règlement (sans règle de fin
de mois : un BTP au 30 avril paie le 30 octobre) ; flux $c/f$ à chaque date, $c/f + 100$ à l'échéance. Le temps
de chaque flux est $t = (\text{date de paiement} - \text{règlement})/365$.

En réunissant tous les titres d'un pays, on obtient la **matrice des flux** $C \in \mathbb{R}^{n \times m}$
($n = 52$ obligations, $m = 134$ dates distinctes pour la France) : $C_{jk}$ = flux de l'obligation $j$ à la
date $t_k$.

### 3.4 Conventions propres à certains pays

Toutes ces règles ont été établies en exigeant que l'outil **reproduise le coupon couru et le rendement publiés
dans le fichier** pour les titres des 14 pays (rendement à 0,05 bp près en général, 0,12 bp au plus pour les
10 pays de référence ; une seule exception, un titre slovène de 1,2 an à 0,5 bp) : ce sont des faits de données,
pas des choix de modélisation.

**Premier coupon irrégulier.** Un titre émis entre deux dates anniversaires court ses intérêts depuis sa date
d'émission $s$ (`FirstSettlementDate`), et son premier coupon, à la date $d_1$, est :

* **court** si $s$ est postérieur à la date régulière $q_0 = d_1 - \tfrac1f$ :
  $\text{CF}_1 = \dfrac{c}{f}\,\dfrac{d_1 - s}{d_1 - q_0}$ ;
* **long** si $s$ précède $q_0$ (la première date régulière est sautée) :
  $\text{CF}_1 = \dfrac{c}{f}\left(1 + \dfrac{q_0 - s}{q_0 - q_{-1}}\right)$, avec $q_{-1} = q_0 - \tfrac1f$
  (convention ICMA en quasi-périodes).

Le coupon couru se calcule de même par quasi-périodes. Le fichier ne donne pas $d_1$. L'outil essaie donc les trois
structures (régulière, courte, longue) et retient celle qui reproduit le coupon couru publié ; à égalité,
celle qui reproduit le rendement publié (`infer_first_coupon`). Exemple : le Schatz `DE000BU22155`, émis le
08/10/2026 et à échéance du 13/12/2028, ne paie pas de coupon en décembre 2026 mais un coupon long de
$3 \times 431/365 = 3{,}54$ en décembre 2027. Une OAT peut aussi courir un coupon depuis une date
**antérieure** à son émission (OAT `FR0014018OI0`, émise en mai 2026, qui court depuis février) : c'est la
structure régulière.

**Paiements ajustés.** Pour l'Italie et l'Espagne, les rendements de marché sont calculés avec les dates de
paiement décalées au jour ouvré TARGET suivant (convention *Following* : week-ends, 1er janvier, Vendredi saint,
lundi de Pâques, 1er mai, 25 et 26 décembre). Sans cela, l'écart de rendement atteint 1,4 bp sur les titres
courts dont l'échéance tombe un week-end. Pour les autres pays, les dates non ajustées reproduisent le fichier
et l'ajustement le dégraderait. L'exposant du rendement devient $\tfrac{\phi + i}{f} + \tfrac{\text{jours de décalage}}{365}$.

**Coupon semestriel et rendement annuel.** Pour les BTP, l'exposant ICMA est
$\tfrac{\phi + i}{2}$ et le rendement reste exprimé en **taux annuel**, comme la colonne `AnnualYield` et comme
la référence italienne.

**Titres jumeaux.** L'Allemagne émet des Bunds verts « jumeaux » : même coupon et même échéance qu'un Bund
conventionnel, encours plus faible. Leurs flux sont identiques, ce qui rend impossible un ajustement exact
(deux lignes égales dans $C$ avec deux prix différents). Pour chaque groupe, on garde le titre de plus gros
encours (`FaceValue`) ; l'écart de rendement des titres verts (la **prime verte**, *greenium*) est mesuré à
part.

**Étiquetage du fichier.** Pour la Finlande, la colonne `AnnualYield` contient $(1+y/2)^2 - 1$ et la colonne
`SemiAnnualYield` contient le rendement annuel $y$ (inversion des colonnes). Notre calcul est correct ; les contrôles
comparent à la colonne correspondante.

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
titres et on mesure l'erreur de rendement sur le 1/5 restant ; on retient le $\lambda_0$ qui minimise
l'erreur hors échantillon. La référence n'intervient jamais dans ce choix. Les blocs sont **entrelacés par
maturité** : les titres étant classés par échéance (le plus court et le plus long toujours conservés), le bloc
$k$ contient les titres $k, k+5, k+10, \dots$ Chaque bloc couvre ainsi toute la courbe et le choix est
déterministe. La première version tirait les blocs au hasard ; sur l'Autriche, un bloc pouvait vider le segment
des obligations centenaires et le $\lambda_0$ choisi sautait de 0,01 à 100 d'un jour à l'autre. Avec les blocs
entrelacés, il est stable sur les 5 dates (1 à 3 pour l'Autriche, 10 pour l'Italie à partir du 07/12, 0,3 pour
l'Espagne chaque jour).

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
| Échéancier | `ql.Schedule` annuel (`ql.Annual`) ou semestriel (`ql.Semiannual`), généré à rebours depuis l'échéance |
| Premier coupon irrégulier | date de début des courus (court) ou argument `firstDate` de `ql.Schedule` (long) |
| Paiements ajustés (IT, ES) | `paymentConvention = ql.Following` de `FixedRateBond` |
| Coupon couru, rendement | `ActualActual(ISMA)`, `ql.BondFunctions.bondYield` |
| Duration | `ql.BondFunctions.duration` (modifiée) |
| Règlement | `FixedRateBond(settlementDays=2)` + calendrier `TARGET` |
| Prix de marché | `ql.SimpleQuote` dans un `ql.BondHelper` |
| Valorisation modèle | `ql.DiscountingBondEngine` |
| Courbe | `ql.YieldTermStructure`, base des temps ACT/365F (comme la version maison) |

Contrôles : coupon couru QuantLib = fichier à $5 \cdot 10^{-6}$ près, rendement à 0,05 bp près, pour les 14 pays
du fichier (même exception slovène que la version maison). Les rendements de marché des deux versions coïncident
à 0,01 bp près pour les 10 pays.

Échéancier : comme dans la version maison, plusieurs échéanciers candidats (régulier, premier coupon court, premier
coupon long) sont construits, et on retient celui dont le coupon couru QuantLib reproduit le fichier
(`marche._schedules`). Au 04/12/2026 : 11 premiers coupons longs en Allemagne, 2 en Autriche, 1 au Portugal,
et des premiers coupons courts en Italie, Espagne, Finlande et aux Pays-Bas.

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
* **Échéancier candidat incohérent** : pour certains BTP, l'un des échéanciers candidats fait lever à QuantLib
  l'erreur « invalid dates: d1 < refPeriodStart < refPeriodEnd < d2 » lors du calcul du rendement. Le candidat
  est alors simplement écarté.
* **Taux pair semestriel** : `Courbe.par(T, freq=2)` et un bootstrap de la référence italienne sur des
  `FixedRateBondHelper` semestriels (coupon nominal $2((1+r)^{1/2} - 1)$ pour un taux annuel $r$).

---

## 7. Sélection de l'univers d'obligations

Deux univers sont évalués pour chaque méthode :

* **complet** : tous les titres du pays (52 OAT pour la France), jumeaux verts exceptés (§ 3.4) ;
* **filtré** : exclusion **statistique** des titres aberrants, sans jamais utiliser la référence.

Procédure itérative (`zcurve/selection.py`, `zcurve_quantlib/evaluation.py`) :

1. ajuster une courbe lisse et flexible sur les titres retenus : **spline de lissage** pénalisée à
   $\lambda_0 = 1$ (§ 5.3) dans la version maison, `CubicBSplinesFitting` dans la version QuantLib (qui n'a pas
   de spline pénalisée) ;
2. calculer les écarts de rendement $e_j$ et leur **z-score robuste**
   $$z_j = \frac{e_j - \operatorname{médiane}(e)}{1{,}4826 \times \operatorname{MAD}(e)}, \qquad \operatorname{MAD}(e) = \operatorname{médiane}\big|e - \operatorname{médiane}(e)\big| ;$$
   (le facteur 1,4826 rend la MAD comparable à un écart-type pour une loi normale ; médiane et MAD ne
   sont pas influencées par les valeurs aberrantes, contrairement à la moyenne et l'écart-type) ;
3. retirer le titre de plus grand $|z_j|$ si $|z_j| > 3$ **et** $|e_j - \operatorname{médiane}(e)| > 4$ bp, puis
   recommencer.

Le titre le plus court et le plus long sont protégés : ils portent seuls l'information sur leur segment.

**Pourquoi cette règle (version 2).** La première version, construite sur la France seule, utilisait une spline de
régression McCulloch et le seul critère $|z| > 3$. Les données des 10 pays ont révélé deux défauts :

* avec des nœuds placés aux quantiles des échéances, la spline de régression McCulloch n'a qu'un segment pour
  tout le très long terme quand les titres courts dominent. En Autriche (titres jusqu'à 94 ans), elle ne suit pas
  le segment 50-95 ans et le filtre retirait 4 titres, dont l'obligation centenaire 2117 (écart −24 bp, dû au
  modèle et non au titre) ; au Portugal, il retirait un titre à 2,5 bp. La spline de lissage, dont la flexibilité est
  répartie sur toute la courbe, ne retire aucun titre autrichien et un seul titre portugais ;
* sur un marché très propre (Allemagne, Finlande, Irlande), la MAD est si petite que le z-score seul désigne
  des écarts de 2 à 3 bp, de l'ordre du bruit de cotation. Le seuil absolu de 4 bp les protège.

La règle a été choisie sur ce critère de robustesse entre pays, sans regarder la référence. Pour la
France, le résultat change peu : 4 OAT exclues au lieu de 6, les mêmes titres à coupon bas, les deux titres réintégrés
(1,5 % 2050 et 1,75 % 2039) étant à la limite. La version QuantLib garde `CubicBSplinesFitting` avec le seuil de 4 bp
(ses nœuds extérieurs au-delà du dernier titre la rendent moins fragile aux extrémités) et retire toujours
6 OAT françaises.

Résultat au 04/12/2026 pour la France (version maison) : 4 OAT exclues, **toutes à coupon bas**.

| ISIN | Coupon | Maturité | Écart (bp) | z robuste |
|---|---|---|---|---|
| FR0014002JM6 | 0,50 % | 17,6 ans | +10,7 | 6,2 |
| FR0014004J31 | 0,75 % | 26,5 ans | +8,1 | 4,0 |
| FR0013480613 | 0,75 % | 25,5 ans | +8,9 | 6,0 |
| FR0013515806 | 0,50 % | 13,5 ans | +5,4 | 3,2 |

(La version QuantLib exclut en plus FR0013404969, 1,5 % 2050, et FR0013234333, 1,75 % 2039.)

Un écart positif signifie que le rendement modèle est supérieur au rendement de marché : ces titres cotent
« cher ». C'est un phénomène connu : à duration égale, un titre à coupon bas est plus convexe (§ 2.8), il
est souvent détenu par des investisseurs qui ne le vendent pas (rareté), et il a parfois des traitements
fiscaux ou comptables particuliers. Son prix reflète donc autre chose que la courbe des taux. C'est la même
logique que les filtres des banques centrales (BCE, Fed, Banque de France). Les exclusions des autres pays
sont listées au § 10.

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
\text{Rugosité} = \sqrt{\frac{1}{N}\sum_{i} f''(t_i)^2}, \qquad t_i \in [1, \min(30, T_{\max} - 0{,}25)] \text{ ans (600 points)}, \text{ en bp/an}^2 .
$$

La borne $T_{\max}$ (dernier titre) n'intervient que pour les pays dont le dernier titre a moins de 30 ans
(Allemagne, Finlande, Irlande, Pays-Bas, Portugal) : au-delà commence l'extrapolation, et le raccord d'une
extrapolation à taux zéro plat crée un saut du forward qui ne dit rien de la qualité de la courbe dans la zone
couverte par les titres. On s'arrête 3 mois avant le dernier titre : la dérivée numérique enjamberait sinon le
raccord et produirait un faux pic (mesuré à plusieurs centaines de bp/an² sur des courbes en réalité lisses).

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

**Le même diagnostic sur les 10 pays.** Avec les courbes de référence des 9 autres pays, le constat se
généralise : à chaque ténor d'au moins 1 an, un titre de maturité voisine (± 1 an) a un rendement égal à la
référence à quelques dixièmes de bp près (médiane de 0,3 à 2 bp selon les pays). Les références sont donc toutes des chaînes de
rendements de titres benchmark cotés bid, et non des courbes zéro-coupon. Les rendements italiens sont cotés en taux annuel
(la conversion semestrielle les éloigne). Deux conséquences apparaissent seulement avec plusieurs pays :

* **le benchmark d'un ténor n'a pas toujours la maturité du ténor** : le « 2Y » belge est un titre de 2,9 ans, le
  « 4Y » allemand un titre de 3,2 ans, le « 1Y » autrichien un titre de 1,9 an. Sur une courbe pentue (15 à 25 bp
  par an sur le court terme), ce décalage crée à lui seul plus de 10 bp d'écart au ténor nominal, quelle que soit
  la méthode ;
* **le benchmark peut être un titre que le filtre a écarté** : le « 25Y » français correspond à une OAT 0,75 % qui
  cote cher, le « 15Y » portugais à une OT 1,15 %. La référence contient alors la prime propre à ce titre.

**Décomposition de l'écart** (`europe.decomposition_benchmark`). Pour chaque ténor, on identifie le titre
benchmark (titre à ± 1 an dont le rendement de marché est le plus proche de la référence) et on écrit

$$
\underbrace{\text{pair}(T) - \text{réf}(T)}_{\text{écart au ténor nominal}}
= \underbrace{\big(\hat y_{\text{bench}} - \text{réf}(T)\big)}_{\text{erreur du modèle sur le titre benchmark}}
+ \underbrace{\big(\text{pair}(T) - \hat y_{\text{bench}}\big)}_{\text{effet de maturité et de coupon du benchmark}}
$$

où $\hat y_{\text{bench}}$ est le rendement **modèle** du titre benchmark (même maturité, même coupon). On ne garde
que les identifications fiables ($|\text{réf} - y_{\text{marché}}| \le 2$ bp) de titres non exclus. Cette
identification utilise la référence : c'est un **diagnostic** pour interpréter les écarts, jamais un critère de
calibration ou de choix de méthode. Une règle sans référence a été testée : prendre comme benchmark
l'émission la plus récente proche du ténor (d'après la date de première émission). Elle ne retrouve le titre que
dans un cas sur deux environ (52 à 55 % selon la fenêtre, contre 67 % pour la maturité la plus proche). La
comparaison officielle reste donc celle au ténor nominal.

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
* **cœur 1-30 ans** (de 1 an au dernier titre pour les autres pays) : zone couverte par les titres, c'est là que
  l'objectif « moins de 10 bp » a un sens ;
* **très long 50 ans (extrapolé)** : la dernière OAT a 45,5 ans (ténors au-delà du dernier titre pour les autres pays).

Pour l'Italie, le taux pair est calculé avec un coupon semestriel et exprimé en taux annuel, comme la référence :
$c = \dfrac{1 - d(T)}{\tfrac12 \sum_i d(t_i) - (\tfrac12 - t_1)}$, puis $(1 + c/2)^2 - 1$ ; le bootstrap de la
référence est semestriel lui aussi.

### 8.5 Stabilité dans le temps

La méthode recommandée est recalibrée sur les 5 dates (même univers filtré). On vérifie que l'erreur
d'ajustement reste stable (1,4 à 1,5 bp en maison, 1,7 à 1,8 bp en QuantLib) et que les mouvements de
courbe sont réguliers (quelques bp par jour, de façon cohérente sur toute la courbe).

---

## 9. Résultats pour la France

Date : 04/12/2026. Rapports complets : [results/RESULTATS.md](../results/RESULTATS.md) et
[results_quantlib/RESULTATS.md](../results_quantlib/RESULTATS.md).

### 9.1 Synthèse, univers filtré

Les deux versions n'ont plus exactement le même univers filtré (§ 7) : 48 OAT côté maison (4 exclues), 46 côté
QuantLib (6 exclues). Entre parenthèses, le nombre d'OAT.

| Version | Méthode | Ajust. RMSE (bp) | LOO RMSE (bp) | Rugosité fwd | max \|pair − réf\| 1-30A | RMSE 1-30A | < 1A max | \|50A\| |
|---|---|---|---|---|---|---|---|---|
| maison (48) | bootstrap_linear | 0,0 | 3,7 | 34 500 | 7,0 | 3,3 | 56,4 | 33,6 |
| maison (48) | bootstrap_flat_forward | 0,0 | 4,3 | 34 398 | 6,9 | 3,2 | 56,4 | 33,4 |
| maison (48) | bootstrap_cubic | 0,0 | 6,0 | 7 965 | 19,2 | 5,8 | 56,4 | 33,2 |
| maison (48) | bootstrap_pchip | 0,0 | 3,5 | 30 912 | 7,3 | 3,4 | 56,4 | 34,0 |
| maison (48) | nelson_siegel | 7,8 | 5,5 | 2,3 | 15,0 | 5,6 | 24,2 | 45,0 |
| maison (48) | svensson | 6,4 | 5,9 | 1,8 | 13,0 | 4,6 | 38,4 | 35,5 |
| maison (48) | mcculloch | 2,4 | 3,0 | 2,8 | 9,9 | 4,2 | 36,5 | 33,7 |
| maison (48) | **smoothing_spline** | **1,8** | **2,6** | 23,5 | **9,0** | 4,0 | 37,4 | 4,7 |
| maison (48) | smith_wilson | 0,0 | 10,5 | 7 170 | 12,6 | 4,4 | 218,8 | 19,9 |
| QuantLib (46) | ql_bootstrap_linear_zero | 0,0 | 3,3 | 32 979 | 7,0 | 3,0 | 56,4 | 10,1 |
| QuantLib (46) | ql_bootstrap_flat_forward | 0,0 | 3,9 | 32 863 | 6,9 | 2,9 | 56,4 | 13,4 |
| QuantLib (46) | ql_bootstrap_natural_cubic | 0,0 | 6,1 | 7 641 | 15,2 | 4,9 | 56,0 | 7,7 |
| QuantLib (46) | ql_bootstrap_monotone_cubic | 0,0 | 3,4 | 19 812 | 6,6 | 2,9 | 56,4 | 4,0 |
| QuantLib (46) | ql_bootstrap_kruger | 0,0 | 3,0 | 29 147 | 6,3 | 2,9 | 56,4 | 6,2 |
| QuantLib (46) | ql_nelson_siegel | 9,1 | 5,0 | 2,8 | 16,4 | 7,3 | 13,8 | 35,1 |
| QuantLib (46) | ql_svensson | 5,2 | 4,8 | 2,1 | 9,8 | 4,2 | 26,9 | 24,8 |
| QuantLib (46) | **ql_cubic_bsplines** | **1,8** | **2,2** | 2,7 | **9,3** | 3,8 | 36,1 | 34,0 |
| QuantLib (46) | ql_exponential_splines | 1,7 | 2,6 | 2,8 | 8,8 | 3,8 | 33,4 | 1,1 |
| QuantLib (46) | ql_svensson_spread_bsplines | 2,3 | 3,0 | 3,7 | 10,9 | 4,1 | 34,7 | 34,4 |

Sur l'univers complet (52 OAT), toutes les méthodes se dégradent : LOO de 3,5 à 7 bp, et 11 à 17 bp d'écart
max à la référence sur 1-30 ans. Cela justifie le filtre.

### 9.2 Ce qu'il faut retenir

* **Méthode recommandée** : une spline lissée sur l'univers filtré — `smoothing_spline` (maison) ou
  `ql_cubic_bsplines` (QuantLib, identique à `mcculloch`). Le choix repose sur la meilleure erreur hors
  échantillon (2,6 et 2,2 bp) et sur des forwards lisses, **pas sur la référence**. Sur les 10 pays (§ 10), la
  spline de lissage reste la meilleure méthode maison.
* **Objectif des 10 bp** : atteint sur toute la zone couverte par les OAT (1-30 ans), avec un écart max de
  9,0 bp (maison) et 9,3 bp (QuantLib). L'écart max est au 15 ans, dont le benchmark a 15,5 ans : à cette
  maturité la courbe monte d'environ 6 bp par demi-année, ce qui explique l'essentiel de l'écart. Mesuré sur
  le titre benchmark lui-même (§ 10.4), l'écart max tombe à 5,1 bp.
* **Bootstraps** : très proches de la référence (6-7 bp, sauf la cubique naturelle, qui oscille), ce qui est logique puisqu'elle est faite de rendements de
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
  à moins de 0,01 bp (bootstraps linéaire et flat-forward, McCulloch ↔ `CubicBSplinesFitting`), en France
  comme dans les 9 autres pays (à 0,1-1,8 bp près pour les bootstraps italien et espagnol, dont les nœuds sont
  placés différemment). Les écarts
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

## 10. Analyse multi-pays : 10 courbes de la zone euro

Rapports : [results/europe/RESULTATS_EUROPE.md](../results/europe/RESULTATS_EUROPE.md) (maison) et
[results_quantlib/europe/RESULTATS_EUROPE.md](../results_quantlib/europe/RESULTATS_EUROPE.md) (QuantLib).
Commandes : `uv run zcurve europe` et `uv run zcurve-ql europe`.

Le fichier `Curve_1.xlsx` fourni en second contient les courbes benchmark de 10 pays. On applique à chacun
**exactement le même protocole** que pour la France : mêmes méthodes, même filtre, même critère de choix (hors
échantillon), même comparaison au ténor nominal. Rien n'est réglé pays par pays. Ce test est bien plus exigeant
qu'un seul marché : une méthode ou un réglage qui ne marchait en France que par chance ne résiste pas à 10 marchés
de tailles (17 à 94 titres), de pentes et de conventions différentes.

### 10.1 Ce que les nouvelles données ont changé dans le modèle

| Constat sur les nouveaux pays | Correction apportée (les deux versions) |
|---|---|
| Bunds : rendements recalculés faux jusqu'à 131 bp | premiers coupons longs et courts, déduits du coupon couru publié (§ 3.4) |
| BTP italiens semestriels | fréquence de coupon par titre, taux pair semestriel exprimé en annuel |
| IT, ES : 14 à 18 bp d'écart sur certains titres | paiements décalés au jour ouvré TARGET suivant |
| Allemagne : bootstraps impossibles (nœuds en double), Smith-Wilson singulier | Bunds verts jumeaux retirés, prime verte mesurée à part |
| Finlande : colonne `AnnualYield` incohérente | convention du fichier identifiée : on compare au rendement annuel effectivement publié |
| Filtre v1 : retire l'obligation centenaire autrichienne (écart dû au modèle) et du bruit de 2-3 bp | filtre v2 : spline de lissage + seuil absolu de 4 bp (§ 7) |
| Spline de lissage : λ passe de 0,01 à 100 d'un jour à l'autre en Autriche | validation croisée en blocs entrelacés par maturité (§ 5.3) |
| Rugosité gonflée artificiellement pour les marchés < 30 ans | rugosité mesurée jusqu'au dernier titre (§ 8.3) |
| McCulloch maison ≠ QuantLib de 75 bp en Espagne | **erreur corrigée** : la base B-spline s'arrêtait à l'échéance, avant le remboursement effectif décalé au jour ouvré suivant (facteur d'actualisation nul pour ce flux) |

Après ces corrections, chaque rendement et chaque coupon couru du fichier est reproduit dans les 10 pays, à 0,06 bp
et $5 \cdot 10^{-6}$ près (contrôle `controle_conventions.csv`). Les deux versions donnent les mêmes rendements à
0,01 bp près et des courbes McCulloch ↔ `CubicBSplinesFitting` identiques partout
([COMPARAISON_VERSIONS.md](COMPARAISON_VERSIONS.md)). La dernière erreur du tableau n'apparaissait qu'en comparant
les deux versions : elle montre l'intérêt d'avoir deux implémentations indépendantes.

### 10.2 Choix de la méthode sur 10 marchés

Critère fixé à l'avance, sans la référence : **erreur hors échantillon (LOO) moyenne** sur les 10 pays, parmi
les méthodes aux forwards lisses (rugosité médiane < 100 bp/an²).

| Version maison | LOO moyen | LOO pire pays | Rugosité médiane | Pays < 10 bp (1A-dernier titre) | Exploitable |
|---|---|---|---|---|---|
| **smoothing_spline** | **3,15** | 8,70 (AT) | 21 | **9 / 10** | oui |
| bootstrap_linear | 3,49 | 7,87 | 3 831 | 8 / 10 | non |
| mcculloch | 3,81 | 11,20 | 3,5 | 8 / 10 | oui |
| svensson | 4,09 | 8,20 | 1,7 | 7 / 10 | oui |
| nelson_siegel | 4,79 | 8,52 | 2,1 | 3 / 10 | oui |
| smith_wilson | 8,29 | 41,88 | 959 | 7 / 10 | non |

| Version QuantLib | LOO moyen | LOO pire pays | Rugosité médiane | Pays < 10 bp | Exploitable |
|---|---|---|---|---|---|
| **ql_svensson_spread_bsplines** | **2,72** | 4,60 | 3,5 | 7 / 10 | oui |
| ql_exponential_splines | 2,86 | 5,57 | 3,3 | **9 / 10** | oui |
| ql_cubic_bsplines | 3,03 | 7,05 | 3,3 | 7 / 10 | oui |
| ql_nelson_siegel | 4,07 | 5,58 | 2,5 | 4 / 10 | oui |
| ql_svensson | 4,26 | 5,31 | 1,1 | 6 / 10 | oui |

**Conclusion.** La recommandation de la version maison **ne change pas** : la spline de lissage est la meilleure
hors échantillon sur 10 marchés comme sur la France seule. Son pire LOO (Autriche, 8,7 bp) vient uniquement des
obligations à 60 et 91 ans : retirer l'une laisse un trou de 30 à 50 ans. Sans elles, le LOO autrichien est de
3,5 bp. Côté QuantLib, le critère désigne le modèle hybride Svensson × B-spline. Les splines exponentielles le suivent
à 0,14 bp, soit un écart non significatif, et restent sous 10 bp de la référence dans 9 pays sur 10 au lieu de 7. On garde la
méthode désignée par le critère fixé, sans retenir celle qui colle le mieux à la référence. Pour la France seule,
`ql_cubic_bsplines` reste la meilleure (LOO 2,2 bp). Les bootstraps ont un LOO correct, mais leurs forwards en dents de scie
les excluent. Smith-Wilson est inadapté partout.

### 10.3 Écarts à la référence, méthode maison retenue

`Cœur` = de 1 an au dernier titre (zone couverte par les titres) ; écarts = taux pair − référence.

| Pays | Titres | Ajust. RMSE | LOO | Cœur max | Cœur RMSE | < 1 an max | Long (extrapolé) max |
|---|---|---|---|---|---|---|---|
| FR | 48 | 1,8 | 2,6 | 9,0 | 4,0 | 37,4 | 4,7 |
| DE | 58 | 1,1 | 1,5 | 5,8 | 2,5 | 34,6 | 1,3 |
| IT | 94 | 3,2 | 3,7 | 9,8 | 5,7 | 35,4 | 9,3 |
| ES | 50 | 1,1 | 1,7 | 7,7 | 3,6 | 32,0 | — |
| PT | 19 | 1,6 | 3,2 | 6,6 | 3,0 | 13,0 | 5,4 |
| AT | 32 | 2,0 | 8,7 | 6,0 | 3,8 | 18,2 | 22,3 |
| BE | 35 | 2,7 | 4,0 | **14,3** | 7,7 | 16,9 | 12,1 |
| FI | 26 | 0,8 | 2,0 | 3,7 | 2,1 | — | 3,0 |
| IE | 17 | 1,2 | 2,2 | 5,7 | 2,8 | — | 1,9 |
| NL | 24 | 1,0 | 1,9 | 3,9 | 2,1 | 21,2 | 1,9 |

L'objectif de 10 bp est atteint dans **9 pays sur 10** sur toute la zone couverte. Seule la Belgique le dépasse, au
ténor 2 ans, dont le benchmark est un titre de 2,9 ans (voir ci-dessous). Sous 1 an, l'écart de 13 à 37 bp est
le même partout : il faudrait des bons du Trésor, absents des données.

### 10.4 Décomposition : erreur du modèle ou décalage du benchmark ?

Avec la décomposition du § 8.4, on compare la référence au rendement modèle **du titre benchmark lui-même**. Ne sont
retenus que les ténors à identification fiable (|réf − rendement du titre| ≤ 2 bp) dont le benchmark n'est pas
exclu par le filtre :

| Pays | Ténors retenus | Écart au ténor nominal, max | Écart sur le titre benchmark, max | RMSE |
|---|---|---|---|---|
| FR | 13 / 14 | 9,0 | 5,1 | 2,2 |
| DE | 14 / 14 | 5,8 | 3,7 | 1,4 |
| IT | 11 / 13 | 9,1 | 6,4 | 3,1 |
| ES | 13 / 14 | 7,7 | 2,1 | 1,4 |
| PT | 5 / 12 | 6,6 | 2,3 | 1,7 |
| AT | 12 / 15 | 5,3 | 2,7 | 1,4 |
| BE | 13 / 13 | 14,3 | 7,1 | 2,5 |
| FI | 8 / 9 | 3,7 | 3,0 | 1,5 |
| IE | 7 / 10 | 4,6 | 2,2 | 1,2 |
| NL | 11 / 13 | 3,9 | 2,3 | 1,4 |

Mesurée sur les titres que la référence cote réellement, l'erreur de la courbe est **au plus de 7 bp dans les
10 pays** (RMSE de 1,2 à 3,1 bp). L'écart belge de 14,3 bp au 2 ans se décompose en −1,7 bp d'erreur de modèle et
−12,6 bp d'effet de maturité : le benchmark a 2,9 ans, et la courbe belge monte d'environ 14 bp par an à cet endroit. Les
ténors écartés le sont surtout au Portugal (identifications peu nettes, écarts bid/marché de 2 à 4 bp) ;
deux benchmarks sont des titres exclus par le filtre (OAT 0,75 % 2052 au 25 ans, OT 1,15 % 2042 au 15 ans), et
la référence y contient la prime propre au titre.

### 10.5 Ce que les autres pays apprennent sur la France

* La **nature de la référence** (rendements de benchmarks bid, pas de ZC) est la même dans les 10 pays : la comparaison
  par taux pair était le bon choix.
* Le **plus grand écart français** (15 ans, 9 bp) est du même type que l'écart belge : le benchmark « 15 ans » a 15,5
  ans. Sur le titre lui-même, l'écart maximal français est de 5,1 bp.
* L'**effet coupon** qui motive le filtre français (OAT à coupon bas qui cotent cher) s'observe aussi en Espagne et
  au Portugal (Bonos de 1 à 1,2 % et OT 1,15 % exclus). Il est absent des marchés très liquides et homogènes (Allemagne, Pays-Bas, Finlande).
  C'est un phénomène de marché, pas un artefact de la méthode.
* La France a la courbe la plus pentue et le **spread le plus élevé** contre l'Allemagne : 133 bp à 10 ans,
  devant la Belgique (104) et l'Italie (101).

### 10.6 Résultats annexes

**Spreads ZC contre l'Allemagne** (spline de lissage, bp) :

| Pays | 2 ans | 5 ans | 10 ans | 20 ans | 30 ans |
|---|---|---|---|---|---|
| FR | 44 | 88 | 133 | 146 | 168 |
| BE | 27 | 69 | 104 | 124 | 143 |
| IT | 30 | 67 | 101 | 113 | 131 |
| ES | 10 | 27 | 54 | 63 | 83 |
| PT | 0 | 18 | 44 | 52 | 53 |
| FI | 8 | 27 | 39 | 41 | 59 |
| AT | 7 | 21 | 29 | 28 | 29 |
| IE | −1 | 1 | 13 | 6 | 17 |
| NL | 3 | 6 | 9 | 2 | −5 |

**Prime verte** des 8 Bunds verts : de −0,15 à −1,7 bp, −0,8 bp en moyenne. Les investisseurs paient un peu plus cher le
titre vert, qui a pourtant les mêmes flux que son jumeau.

**Stabilité** : sur les 5 dates, l'erreur d'ajustement de la spline de lissage reste stable dans chaque pays
(0,8 à 3,2 bp), et le ZC 10 ans varie en moyenne de 2 à 4 bp par jour.

**Version QuantLib** : son filtre (`CubicBSplinesFitting`, identique à la spline de régression McCulloch) a
encore le défaut corrigé côté maison. Il retire l'obligation centenaire autrichienne (écart −24 bp dû au modèle),
ce qui explique ses 24 bp d'écart à 60 ans en Autriche, ainsi que 6 OAT françaises au lieu de 4.

### 10.7 Figures

| Figure | Contenu |
|---|---|
| `results/europe/figures/01_courbes_pays.png` | courbes ZC des 10 pays |
| `results/europe/figures/02_ecarts_pays.png` | carte des écarts à la référence (pays × ténor) |
| `results/europe/figures/03_methodes_pays.png` | LOO et écart au cœur par méthode et par pays |
| `results/europe/figures/04_decomposition_benchmark.png` | écart au ténor nominal vs écart sur le titre benchmark |
| `results/europe/figures/05_spreads_bund.png` | spreads ZC contre l'Allemagne |
| `results_quantlib/europe/figures/01`-`02` | écarts et méthodes, version QuantLib |

---

## 11. Utilisation de l'outil

### 11.1 Installation

Le projet est décrit par `pyproject.toml` (dépendances : numpy, scipy, pandas, openpyxl, matplotlib,
QuantLib ; groupe `dev` : pytest), et les versions exactes sont figées dans `uv.lock`.

```bash
uv sync            # crée .venv et installe tout
uv run pytest -q   # 71 tests
```

### 11.2 Ligne de commande

Deux commandes, une par version : `zcurve` et `zcurve-ql` (ou `python -m zcurve` / `python -m zcurve_quantlib`).

| Sous-commande | Rôle | Options principales |
|---|---|---|
| `methodes` | liste des méthodes | — |
| `courbe` | construit une courbe et affiche/écrit sa table | `--fichier`, `--methode`, `--univers complet\|filtre`, `--tenors 1,2,5`, `--sortie courbe.csv`, `--residus residus.csv`, `--pays FR` |
| `comparer` | compare les méthodes à la référence du pays | `--fichier`, `--reference`, `--pays`, `--methode`, `--univers`, `--detail` |
| `rapport` | régénère le dossier de résultats France | `--sortie`, `--date-ref`, `--recommandee`, `--sans-loo` |
| `europe` | analyse des 10 pays → `results/europe/` (resp. `results_quantlib/europe/`) | `--sortie`, `--date-ref`, `--sans-loo` |

```bash
uv run zcurve courbe --fichier data/raw/EGB_Constits_261210.csv --methode smoothing_spline \
                     --univers filtre --sortie courbe.csv --residus residus.csv
uv run zcurve-ql courbe --fichier data/raw/EGB_Constits_261210.csv --methode ql_cubic_bsplines
uv run zcurve courbe --fichier data/raw/EGB_Constits_261204.csv --pays IT   # BTP italiens
uv run zcurve comparer --detail
uv run zcurve comparer --pays DE --methode smoothing_spline --detail
uv run zcurve rapport                       # ~1 min
uv run zcurve-ql rapport                    # ~5 min (validation croisée de 10 méthodes x 2 univers)
uv run zcurve europe                        # ~40 min (validation croisée de 9 méthodes x 10 pays)
uv run zcurve-ql europe                     # ~40 min
uv run python scripts/comparer_versions.py  # -> docs/COMPARAISON_VERSIONS.md
```

**Ajouter une date** : déposer un nouveau fichier `EGB_Constits_AAMMJJ.csv` dans `data/raw/`. La date est lue
dans le nom du fichier, et le rapport l'inclut dans l'historique. **Autre pays** : `--pays DE`, `--pays IT`, etc.
Coupons annuels et semestriels, premiers coupons irréguliers et paiements ajustés sont gérés (§ 3.4) ; la
comparaison à la référence est possible pour les 10 pays de `Curve_1.xlsx`, les 4 autres (GR, SK, SI, LU) peuvent
être calibrés sans référence.

### 11.3 API Python

```python
# version maison
from zcurve.market import load_egb_csv
from zcurve.selection import select
from zcurve import methods

m = load_egb_csv("data/raw/EGB_Constits_261204.csv")          # pays="FR" par défaut
m_f, exclues = select(m, "filtre")
res = methods.fit("smoothing_spline", m_f)
res.curve.df([1, 5, 30])         # facteurs d'actualisation
res.curve.zero(10)               # ZC actuariel 10 ans (décimal) ; zero(t, "cont") pour le continu
res.curve.forward(10)            # forward instantané
res.curve.par(10)                # taux pair
res.curve.table()                # tout, sur une grille de maturités
res.bond_table()                 # écarts OAT par OAT
res.summary()                    # RMSE / MAE / Max

it = load_egb_csv("data/raw/EGB_Constits_261204.csv", "IT")    # BTP : it.frequency == 2
res_it = methods.fit("smoothing_spline", select(it, "filtre")[0])
res_it.curve.par(10, freq=2)     # taux pair d'un BTP 10 ans, en taux annuel
from zcurve.market import load_reference_curve
ref_de = load_reference_curve("data/raw/Curve_1.xlsx", "DE")    # courbe 0#DEBMK=

# version QuantLib
from zcurve_quantlib.marche import QLMarket
from zcurve_quantlib import methodes, evaluation
m = QLMarket("data/raw/EGB_Constits_261204.csv")
idx, exclues = evaluation.univers(m, "filtre")
res = methodes.fit("ql_cubic_bsplines", m, idx)
res.courbe.ts                    # ql.YieldTermStructure utilisable partout dans QuantLib
m.set_date("data/raw/EGB_Constits_261210.csv")   # nouvelle date : les courbes suivent
```

### 11.4 Sorties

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
| `europe/tables/synthese_pays_methodes.csv` | 10 pays × méthodes × univers : ajustement, LOO, rugosité, écarts par zone |
| `europe/tables/classement_methodes.csv` | classement des méthodes sur les 10 pays |
| `europe/tables/decomposition_benchmark.csv` (maison) | écart au ténor nominal vs écart au titre benchmark |
| `europe/tables/spreads_zc_vs_bund.csv` (maison) | spreads ZC contre l'Allemagne de 1 à 30 ans |
| `europe/tables/prime_verte_bunds.csv` (maison) | prime verte des 8 Bunds jumeaux |
| `europe/tables/controle_conventions.csv` | reproduction du fichier pays par pays |
| `europe/courbes/zc_20261204_<pays>_<methode>_filtre.csv` (maison) | courbe de chaque pays |

---

## 12. Architecture du code et tests

```
data/raw/                     entrées : 5 fichiers EGB (14 pays) + Curve_1.xlsx (10 courbes benchmark)
zcurve/                       VERSION MAISON
  market.py                   Bond (échéancier annuel/semestriel, coupons irréguliers, jours ouvrés TARGET,
                              YTM ICMA, duration), BondMarket (matrice C, prix, YTM), titres jumeaux,
                              lecture des fichiers et des références par pays
  curve.py                    ZeroCurve : df -> zero / forward / par / table (commun à toutes les méthodes)
  fitting.py                  poids en rendement, FitResult (erreurs exactes, résumés)
  selection.py                univers complet / filtré
  methods/__init__.py         registre METHODS : identifiant -> (famille, fonction, description)
  methods/bootstrap.py        NodeCurve + résolution du système exact
  methods/parametric.py       NelsonSiegelSvensson + calibration multi-départs
  methods/splines.py          McCulloch (SplineDiscountCurve), spline de lissage (ForwardSplineCurve), CV
  methods/smith_wilson.py     noyau de Wilson, SmithWilsonCurve
  evaluation.py               référence (ParBootstrapCurve), zones, diagnostic, LOO, rugosité, stabilité
  report.py                   figures, CSV, RESULTATS.md (France)
  europe.py                   analyse des 10 pays, décomposition benchmark, spreads, prime verte
  __main__.py                 ligne de commande
zcurve_quantlib/              VERSION QUANTLIB (même découpage, aucun import de zcurve)
  marche.py                   QLMarket : obligations QuantLib (échéanciers candidats, jumeaux), quotes,
                              helpers, set_date, références par pays
  courbes.py                  Courbe : enveloppe d'un YieldTermStructure
  methodes.py                 bootstraps, FittedBondDiscountCurve, optimisations, registre METHODES
  evaluation.py               filtre, référence QuantLib, LOO, observateur, tableau des optimisations
  rapport.py, europe.py, __main__.py
scripts/comparer_versions.py  seul endroit qui importe les deux versions
results/, results_quantlib/   sorties générées (ne pas éditer à la main), dont europe/ (10 pays)
docs/                         cette documentation + résumés
tests/                        test_zcurve.py, test_quantlib.py (71 tests)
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
* multi-pays : lecture des 10 références ; reproduction du coupon couru et du rendement publiés pour chaque pays
  dans les deux versions ; BTP semestriel avec premier coupon court ; Schatz à premier coupon long ; jumeaux verts ;
  jour ouvré suivant (30/04/2028 → 02/05/2028) ; taux pair semestriel ; McCulloch maison = `CubicBSplinesFitting`
  sur un marché à paiements ajustés (Espagne) ; le filtre ne touche pas aux marchés propres ni aux titres
  centenaires autrichiens ;
* objectif : la méthode recommandée de chaque version reste sous 10 bp de la référence sur 1-30 ans.

---

## 13. Limites et pistes d'amélioration

* **Partie courte** : ajouter des BTF, ou un ancrage monétaire (€STR), comme instruments zéro-coupon. Avec
  la structure actuelle, il suffirait de les ajouter à la matrice des flux (un seul flux de 100).
* **Effet coupon / convexité** : plutôt que d'exclure les OAT à coupon bas, on pourrait modéliser
  explicitement leur prime (terme de convexité dépendant de la volatilité, ou spread fonction du coupon).
* **Comparaison benchmark exacte** : connaître la liste des titres benchmark Reuters permettrait de comparer
  le rendement modèle de **chaque** benchmark à sa cotation, au lieu d'un taux pair au ténor nominal. La
  décomposition du § 10 le fait de façon approchée ; la règle « émission la plus récente » ne suffit pas à
  retrouver les benchmarks.
* **Information croisée entre pays** : les courbes sont calibrées pays par pays. Une modélisation conjointe
  (courbe allemande + spread lisse par pays) aiderait les petits marchés (17 titres irlandais) et les zones peu
  peuplées.
* **Bid / mid** : la référence est cotée bid ; un écart systématique de 0,5 à 2 bp en provient.
* **Filtre QuantLib** : le remplacer par un filtre à pénalité de courbure (comme côté maison) ou par
  `ExponentialSplinesFitting` pour qu'il cesse d'écarter l'obligation centenaire autrichienne.
* **Smith-Wilson** : un UFR et un « point de dernière liquidité » adaptés (ou une calibration sur des
  swaps) le rendraient pertinent pour l'extrapolation très longue.
* **Lissage temporel** : utiliser la courbe de la veille comme a priori (pénalité de variation) stabiliserait
  encore la courbe dans le temps.

---

## 14. Glossaire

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

## 15. Références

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
