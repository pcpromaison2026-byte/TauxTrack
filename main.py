#!/usr/bin/env python3
"""TauxTrack mobile (Kivy) - estimation d'alcoolémie par la formule de Widmark.

Version téléphone de la v4 (interface en cartes, une seule page qui défile) : même logique (durée de consommation, coefficient r ajusté, seuils
0,2 / 0,5 g/L, archive, jours de soirée) et même format de sauvegarde JSON que la version Tkinter.

Lancer :
  - Pydroid 3 (Android) : pip -> installer « kivy », puis ouvrir ce fichier et lancer ;
  - ordinateur (test)   : pip install kivy ; python TauxTrack_mobile.py ;
  - APK                 : buildozer, avec  requirements = python3,kivy

ATTENTION : simple estimation, jamais un outil pour décider de conduire.
Seul un éthylotest ou une prise de sang fait foi.
"""

import json
import re
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Optional

from kivy.app import App
from kivy.clock import Clock
from kivy.core.text import Label as CoreLabel
from kivy.core.window import Window
from kivy.graphics import Color, Line, Mesh, Rectangle, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.utils import escape_markup, get_color_from_hex

FICHIER = Path.home() / ".alcoolemie_widmark.json"  # remplacé au démarrage par le dossier de l'appli

THEMES = {
    "clair": dict(bg="#f3f4f7", fg="#23262d", carte="#ffffff", champ="#f1f3f6", graphe_bg="#ffffff", bord="#e2e5ea",
                  bouton="#eceef2", note="#7b8290", ok="#4fa56f", warn="#d79a3b", bad="#d5645b",
                  grave="#a83d52", axe="#dfe2e8", texte_axe="#8a909c", accent="#4a73d6",
                  accent_fg="#ffffff"),
    "sombre": dict(bg="#14161a", fg="#e5e8ed", carte="#1c1f25", champ="#262a32", graphe_bg="#1c1f25", bord="#2d323b",
                   bouton="#2a2e36", note="#8c94a3", ok="#6cb98a", warn="#dfb067", bad="#e4837b",
                   grave="#c85a72", axe="#363b45", texte_axe="#8c94a3", accent="#7ba3f2",
                   accent_fg="#101319"),
}
THEME_COURANT = "clair"

DENSITE_ALCOOL = 0.8
ELIMINATION = 0.15  # g/L par heure
LIMITE_FR = 0.5
LIMITE_PROBATOIRE = 0.2
SEUIL_MORT = 5.0
COEF = {"Homme": 0.7, "Femme": 0.6}
PROFIL_DEFAUT = "Moi"
DEFAUT_TAILLE = "175"
DEFAUT_MUSCLE = "5"
GRAMMES_VERRE_STANDARD = 10
DUREE_MAX_MIN = 720
COULEURS = ["#5b8def", "#e0706a", "#58a878", "#e0a050", "#9a79d1", "#4fb0bd", "#d8709b", "#9a7b66"]
RAPIDES = [("Demi", "Bière (demi, 250 ml, 5 %)"), ("Pinte", "Bière (pinte, 500 ml, 5 %)"),
           ("Verre de vin", "Vin rouge (verre, 125 ml, 13 %)"), ("Shot", "Shot (3 cl, 40 %)")]

BOISSONS = {
    "Bière (demi, 250 ml, 5 %)": (250, 5), "Bière (bouteille, 330 ml, 5 %)": (330, 5),
    "Bière (pinte, 500 ml, 5 %)": (500, 5), "Bière légère (250 ml, 3 %)": (250, 3),
    "Bière forte / IPA (330 ml, 8 %)": (330, 8), "Bière trappiste (330 ml, 9 %)": (330, 9),
    "Panaché (250 ml, 2 %)": (250, 2), "Radler / shandy (330 ml, 2,5 %)": (330, 2.5),
    "Vin rouge (verre, 125 ml, 13 %)": (125, 13), "Vin blanc (verre, 125 ml, 12 %)": (125, 12),
    "Vin rosé (verre, 125 ml, 12 %)": (125, 12), "Vin (grand verre, 200 ml, 12,5 %)": (200, 12.5),
    "Champagne (flûte, 100 ml, 12 %)": (100, 12), "Prosecco / crémant (125 ml, 11 %)": (125, 11),
    "Cidre (250 ml, 5 %)": (250, 5), "Poiré (250 ml, 4 %)": (250, 4),
    "Sangria (200 ml, 8 %)": (200, 8), "Vin chaud (200 ml, 8 %)": (200, 8),
    "Hydromel (100 ml, 14 %)": (100, 14), "Saké (100 ml, 15 %)": (100, 15), "Kir (125 ml, 9 %)": (125, 9),
    "Pastis (2 cl, 45 %)": (20, 45), "Pastis (4 cl, 45 %)": (40, 45), "Porto (7 cl, 20 %)": (70, 20),
    "Martini / vermouth (6 cl, 15 %)": (60, 15), "Muscat / Banyuls (7 cl, 16 %)": (70, 16),
    "Pineau des Charentes (7 cl, 17 %)": (70, 17), "Suze / Get 27 (4 cl, 20 %)": (40, 20),
    "Campari (4 cl, 25 %)": (40, 25), "Spritz (200 ml, 8 %)": (200, 8),
    "Whisky (4 cl, 40 %)": (40, 40), "Vodka (4 cl, 40 %)": (40, 40), "Rhum (4 cl, 40 %)": (40, 40),
    "Gin (4 cl, 40 %)": (40, 40), "Tequila (4 cl, 40 %)": (40, 40),
    "Cognac / armagnac (4 cl, 40 %)": (40, 40), "Calvados (4 cl, 40 %)": (40, 40),
    "Eau-de-vie / marc (4 cl, 45 %)": (40, 45), "Absinthe (2 cl, 60 %)": (20, 60),
    "Shot (3 cl, 40 %)": (30, 40), "Liqueur (4 cl, 25 %)": (40, 25), "Limoncello (4 cl, 28 %)": (40, 28),
    "Crème de whisky / Baileys (4 cl, 17 %)": (40, 17), "Jägermeister (4 cl, 35 %)": (40, 35),
    "Cointreau / Grand Marnier (4 cl, 40 %)": (40, 40), "Gin tonic (250 ml, 6 %)": (250, 6),
    "Cuba libre / rhum-coca (250 ml, 6 %)": (250, 6), "Vodka-orange (250 ml, 6 %)": (250, 6),
    "Mojito (200 ml, 10 %)": (200, 10), "Margarita (120 ml, 20 %)": (120, 20),
    "Piña colada (200 ml, 8 %)": (200, 8), "Cocktail (150 ml, 15 %)": (150, 15),
    "Personnalisée": (0, 0),
}


# ======================================================================================
#  LOGIQUE (identique à la version Tkinter)
# ======================================================================================
def melanger(c1, c2, f):
    rgb = [round(int(c1[i:i + 2], 16) * (1 - f) + int(c2[i:i + 2], 16) * f) for i in (1, 3, 5)]
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def couleur_taux(v):
    t = THEMES[THEME_COURANT]
    pts = [(0.0, t["ok"]), (LIMITE_PROBATOIRE, t["warn"]), (LIMITE_FR, t["bad"]),
           (1.2, t["grave"]), (2.0, t["grave"])]
    if v <= pts[0][0]:
        return pts[0][1]
    for (a, ca), (b, cb) in zip(pts, pts[1:]):
        if v <= b:
            return melanger(ca, cb, (v - a) / (b - a))
    return pts[-1][1]


def fmt_seuil(s):
    return f"{s:g}".replace(".", ",")


def fmt2(x):
    return f"{x:.2f}".replace(".", ",")


def fmt1(x):
    return f"{x:.1f}".replace(".", ",")


def etat_taux(v):
    if v < 0.005:
        return "ok", "Taux nul"
    if v <= LIMITE_PROBATOIRE:
        return "ok", "Sous 0,2 g/L"
    if v <= LIMITE_FR:
        return "warn", "Entre 0,2 et 0,5 g/L"
    return "bad", "Au-dessus de 0,5 g/L"


def fmt_duree(delta):
    minutes = max(0, round(delta.total_seconds() / 60))
    if minutes < 1:
        return "moins d'une minute"
    if minutes >= 10:
        minutes = int(round(minutes / 5) * 5)
    h, m = divmod(minutes, 60)
    if h == 0:
        return f"{m} min"
    return f"{h} h {m:02d}" if m else f"{h} h"


def fmt_heure(dt, now):
    if dt.date() == now.date():
        return f"{dt:%H:%M}"
    if dt.date() == (now + timedelta(days=1)).date():
        return f"demain {dt:%H:%M}"
    return f"{dt:%d/%m %H:%M}"


def fmt_plage(v, now):
    auj = v.heure.date() == now.date()
    debut = f"{v.heure:%H:%M}" if auj else f"{v.heure:%d/%m %H:%M}"
    if v.fin_effective == v.heure:
        return debut
    return f"{debut} – {v.fin:%H:%M}"


def analyser_fin(texte, debut):
    """Fin saisie : heure (« 22:40 », « 22h40 ») ou durée (« 20 », « +20 », « 20 min »)."""
    s = texte.strip().lower()
    if not s:
        return None
    m = re.fullmatch(r"\+?\s*(\d{1,4})\s*(?:min|mn|m|')?", s)
    if m:
        fin = debut + timedelta(minutes=int(m.group(1)))
    else:
        m = re.fullmatch(r"(\d{1,2})\s*[:h]\s*(\d{2})?", s)
        if not m or int(m.group(1)) > 23 or int(m.group(2) or 0) > 59:
            raise ValueError("fin invalide")
        fin = debut.replace(hour=int(m.group(1)), minute=int(m.group(2) or 0), second=0, microsecond=0)
        if fin < debut:
            fin += timedelta(days=1)
    if fin - debut > timedelta(minutes=DUREE_MAX_MIN):
        raise ValueError("fin trop tardive")
    return fin if fin > debut else None


def verres_en_cours(verres, now):
    limite = now - timedelta(minutes=DUREE_MAX_MIN)
    return [i for i, v in enumerate(verres)
            if limite <= v.heure < now and (v.fin is None or v.fin > now)]


def fin_maintenant(verre, now):
    fin = max(now.replace(second=0, microsecond=0), verre.heure + timedelta(minutes=1))
    return min(fin, verre.heure + timedelta(minutes=DUREE_MAX_MIN))


def taux_a(pts, instant):
    if not pts or instant < pts[0][0]:
        return 0.0
    if instant >= pts[-1][0]:
        return pts[-1][1]
    i = bisect_right([q[0] for q in pts], instant)
    (qa, va), (qb, vb) = pts[i - 1], pts[i]
    return va + (vb - va) * (instant - qa).total_seconds() / max((qb - qa).total_seconds(), 1)


def heure_retour(pts, now, seuil):
    dernier = now if taux_a(pts, now) > seuil else None
    futur = [q for q in pts if q[0] > now]
    for instant, v in futur:
        if v > seuil:
            dernier = instant
    if dernier is None:
        return None
    return next((q[0] for q in futur if q[0] > dernier and q[1] <= seuil), None)


def coef_widmark(sexe, poids, taille, muscle):
    r = COEF[sexe]
    imc = poids / (taille / 100) ** 2
    r -= 0.004 * (imc - 22)
    r *= 1 + 0.012 * (muscle - 5)
    return min(0.85, max(0.45, r))


def profil_vide():
    return {"poids": "70", "sexe": "Homme", "taille": DEFAUT_TAILLE, "muscle": DEFAUT_MUSCLE, "verres": []}


@dataclass
class Verre:
    heure: datetime
    volume_ml: float
    degre: float
    nom: str = ""
    fin: Optional[datetime] = None

    def __post_init__(self):
        if self.fin is not None:
            if self.fin <= self.heure:
                self.fin = None
            else:
                self.fin = min(self.fin, self.heure + timedelta(minutes=DUREE_MAX_MIN))

    @property
    def grammes(self) -> float:
        return self.volume_ml * self.degre / 100 * DENSITE_ALCOOL

    @property
    def fin_effective(self) -> datetime:
        return self.fin or self.heure

    def vers_dict(self) -> dict:
        d = {"heure": self.heure.isoformat(), "volume_ml": self.volume_ml,
             "degre": self.degre, "nom": self.nom}
        if self.fin:
            d["fin"] = self.fin.isoformat()
        return d

    @staticmethod
    def depuis_dict(d: dict) -> "Verre":
        fin = None
        if d.get("fin"):
            try:
                fin = datetime.fromisoformat(d["fin"])
            except (ValueError, TypeError):
                fin = None
        return Verre(datetime.fromisoformat(d["heure"]), d["volume_ml"], d["degre"], d.get("nom", ""), fin)


def migrer(data: dict) -> dict:
    if "profils" in data:
        return data
    return {"actif": PROFIL_DEFAUT,
            "profils": {PROFIL_DEFAUT: {"poids": data.get("poids", "70"), "sexe": data.get("sexe", "Homme"),
                                        "taille": DEFAUT_TAILLE, "muscle": DEFAUT_MUSCLE,
                                        "verres": data.get("verres", [])}},
            "boissons_perso": {}}


def courbe(verres, poids, r, debut, fin, pas_min=5):
    verres = sorted(verres, key=lambda v: v.heure)
    points, taux, i, t = [], 0.0, 0, debut
    en_cours = []
    minute = 0
    while t <= fin:
        while i < len(verres) and verres[i].heure <= t:
            if verres[i].fin_effective > verres[i].heure:
                en_cours.append([verres[i], 0.0])
            else:
                taux += verres[i].grammes / (poids * r)
            i += 1
        for e in en_cours:
            v = e[0]
            part = min(1.0, (t - v.heure) / (v.fin - v.heure))
            taux += (part - e[1]) * v.grammes / (poids * r)
            e[1] = part
        en_cours = [e for e in en_cours if e[1] < 1.0]
        if minute % pas_min == 0:
            points.append((t, taux))
        if taux > 0:
            taux = max(0.0, taux - ELIMINATION / 60)
        t += timedelta(minutes=1)
        minute += 1
    return points


def bilan_session(verres, r, now, seuil):
    verres = sorted(verres, key=lambda v: v.heure)
    pts = r["pts"]
    compteur, grammes = Counter(), Counter()
    for v in verres:
        nom = v.nom or "Verre"
        compteur[nom] += 1
        grammes[nom] += v.grammes
    top = max(compteur, key=lambda n: (compteur[n], grammes[n]))
    periodes = []
    for (qa, va), (qb, vb) in zip(pts, pts[1:]):
        if va <= seuil and vb <= seuil:
            continue
        debut, fin = qa, qb
        if va > seuil >= vb:
            fin = qa + (qb - qa) * ((va - seuil) / (va - vb))
        elif vb > seuil >= va:
            debut = qa + (qb - qa) * ((seuil - va) / (vb - va))
        if periodes and debut <= periodes[-1][1]:
            periodes[-1][1] = fin
        else:
            periodes.append([debut, fin])
    zero_td = timedelta()
    duree = sum((f - d for d, f in periodes), zero_td)
    futur = sum((max(zero_td, f - max(d, now)) for d, f in periodes), zero_td)
    dernier = max(v.fin_effective for v in verres)
    total = sum(v.grammes for v in verres)
    return {"nb": len(verres), "top": top, "n_top": compteur[top], "total": total,
            "standard": total / GRAMMES_VERRE_STANDARD, "pic": r["pic"], "duree": duree, "futur": futur,
            "periodes": periodes, "zero": next((q[0] for q in pts if q[0] > dernier and q[1] <= 0.0), None),
            "premier": verres[0].heure, "dernier": dernier, "seuil": seuil}


def texte_bilan(b, now):
    pic = b["pic"]
    l = [f"Verres : {b['nb']}  (≈ {fmt1(b['standard'])} standard, {fmt1(b['total'])} g d'alcool pur)",
         f"Le plus bu : {b['top']} × {b['n_top']}",
         f"Premier verre : {b['premier']:%d/%m %H:%M}",
         f"Dernier verre : {fmt_heure(b['dernier'], now)}"]
    if pic:
        l.append(f"Pic estimé : {fmt2(pic[1])} g/L à {fmt_heure(pic[0], now)}")
    s = fmt_seuil(b["seuil"])
    if b["periodes"]:
        t = f"Au-dessus de {s} g/L pendant {fmt_duree(b['duree'])}"
        if b["futur"] > timedelta():
            t += f" (encore ~{fmt_duree(b['futur'])})"
        l.append(t)
    else:
        l.append(f"Jamais au-dessus de {s} g/L")
    l.append(f"Retour à 0,0 g/L : {fmt_heure(b['zero'], now) if b['zero'] else 'au-delà de 25 h'}")
    return "\n".join(l)


def ecrire_json(chemin, data):
    tmp = chemin.with_suffix(chemin.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(chemin)


# ======================================================================================
#  OUTILS D'INTERFACE
# ======================================================================================
PERSO = "Perso · "  # préfixe des boissons perso (glyphes simples : la police par défaut de Kivy est Roboto)


def T():
    return THEMES[THEME_COURANT]


def rgba(h, a=1.0):
    c = list(get_color_from_hex(h))
    c[3] = a
    return c


def texte_sur(h):
    r, g, b = (int(h[i:i + 2], 16) for i in (1, 3, 5))
    return "#000000" if 0.299 * r + 0.587 * g + 0.114 * b > 150 else "#ffffff"


def lbl(texte="", taille=14, couleur="fg", gras=False, auto=True, halign="left", **kw):
    """Label ; auto=True : largeur du parent, retour à la ligne, hauteur ajustée au texte."""
    l = Label(text=texte, font_size=sp(taille), color=rgba(T()[couleur]), bold=gras, markup=True,
              halign=halign, **kw)
    if auto:
        l.size_hint_y = None
        l.height = dp(2)  # un libellé vide ne doit pas garder la hauteur par défaut
        l.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
        l.bind(texture_size=lambda w, ts: setattr(w, "height", ts[1] + dp(2)))
    else:
        l.valign = "middle"
        l.bind(size=lambda w, s: setattr(w, "text_size", s))
    return l


class Bouton(Button):
    """Bouton plat à coins arrondis, avec bord fin facultatif."""

    def __init__(self, texte, cb, fond="champ", fg="fg", rayon=10, hauteur=44, bord=False, gauche=False,
                 gras=False, **kw):
        super().__init__(text=texte, background_normal="", background_down="", background_color=(0, 0, 0, 0),
                         color=rgba(T()[fg]), font_size=sp(15), bold=gras, markup=True,
                         size_hint_y=None, height=dp(hauteur), **kw)
        self._fond, self._rayon = fond, dp(rayon)
        with self.canvas.before:
            self._c = Color(*rgba(T()[fond]))
            self._r = RoundedRectangle(radius=[self._rayon])
            self._cb = Color(*rgba(T()["bord"], 1 if bord else 0))
            self._l = Line(rounded_rectangle=(0, 0, 0, 0, self._rayon), width=1)
        self.bind(pos=self._maj, size=self._maj, state=self._etat)
        if gauche:
            self.halign, self.valign = "left", "middle"
            self.bind(size=lambda w, s: setattr(w, "text_size", (s[0], s[1])))
            self.padding_x = dp(12)
        if cb:
            self.bind(on_release=lambda *_: cb())

    def _maj(self, *_):
        self._r.pos, self._r.size = self.pos, self.size
        self._l.rounded_rectangle = (self.x, self.y, self.width, self.height, self._rayon)

    def _etat(self, _, etat):
        c = rgba(T()[self._fond])
        if etat == "down":
            c = [x * 0.88 for x in c[:3]] + [1]
        self._c.rgba = c

    def colorer(self, fond, fg="fg", bord=False):
        self._fond = fond
        self._c.rgba = rgba(T()[fond])
        self._cb.rgba = rgba(T()["bord"], 1 if bord else 0)
        self.color = rgba(T()[fg])


class Carte(BoxLayout):
    """Carte à bord fin (comme .carte du HTML) ; auto=True : la hauteur suit le contenu."""

    def __init__(self, auto=True, **kw):
        kw.setdefault("orientation", "vertical")
        kw.setdefault("padding", dp(14))
        kw.setdefault("spacing", dp(8))
        kw.setdefault("size_hint_y", None)
        if auto:
            kw.setdefault("height", 0)
        super().__init__(**kw)
        if auto:
            self.bind(minimum_height=self.setter("height"))
        with self.canvas.before:
            Color(*rgba(T()["carte"]))
            self._r = RoundedRectangle(radius=[dp(14)])
            Color(*rgba(T()["bord"]))
            self._l = Line(rounded_rectangle=(0, 0, 0, 0, dp(14)), width=1)
        self.bind(pos=self._maj, size=self._maj)

    def _maj(self, *_):
        self._r.pos, self._r.size = self.pos, self.size
        self._l.rounded_rectangle = (self.x, self.y, self.width, self.height, dp(14))


class Champ(BoxLayout):
    """Champ de saisie arrondi avec bord fin."""

    def __init__(self, texte="", indice="", numerique=False, **kw):
        super().__init__(size_hint_y=None, height=dp(46), **kw)
        t = T()
        with self.canvas.before:
            Color(*rgba(t["champ"]))
            self._r = RoundedRectangle(radius=[dp(10)])
            Color(*rgba(t["bord"]))
            self._l = Line(rounded_rectangle=(0, 0, 0, 0, dp(10)), width=1)
        self.ti = TextInput(text=texte, hint_text=indice, multiline=False, font_size=sp(16),
                            input_type="number" if numerique else "text", background_normal="",
                            background_active="", background_color=(0, 0, 0, 0),
                            foreground_color=rgba(t["fg"]), hint_text_color=rgba(t["note"]),
                            cursor_color=rgba(t["accent"]), padding=[dp(11), dp(12)])
        self.add_widget(self.ti)
        self.bind(pos=self._maj, size=self._maj)

    def _maj(self, *_):
        self._r.pos, self._r.size = self.pos, self.size
        self._l.rounded_rectangle = (self.x, self.y, self.width, self.height, dp(10))

    @property
    def text(self):
        return self.ti.text

    @text.setter
    def text(self, v):
        self.ti.text = v

    @property
    def focus(self):
        return self.ti.focus

    def lier(self, cb):
        """Appelle cb quand on valide ou qu'on quitte le champ."""
        self.ti.bind(focus=lambda i, f: (not f) and cb())
        self.ti.bind(on_text_validate=lambda *_: cb())


class Pastille(Label):
    """Badge d'état arrondi (taille ajustée au texte)."""

    def __init__(self, **kw):
        super().__init__(size_hint=(None, None), font_size=sp(14), bold=True, **kw)
        with self.canvas.before:
            self._c = Color(0, 0, 0, 0)
            self._r = RoundedRectangle(radius=[dp(15)])
        self.bind(texture_size=lambda w, ts: setattr(w, "size", (ts[0] + dp(24), ts[1] + dp(10))),
                  pos=self._maj, size=self._maj)

    def _maj(self, *_):
        self._r.pos, self._r.size = self.pos, self.size

    def fixer(self, texte, couleur):
        self.text = texte
        self._c.rgba = rgba(couleur)
        self.color = rgba(texte_sur(couleur))


class Ligne(BoxLayout):
    """Ligne de liste avec filet de séparation en haut."""

    def __init__(self, filet=True, **kw):
        super().__init__(size_hint_y=None, **kw)
        self._filet = None
        if filet:
            with self.canvas.before:
                Color(*rgba(T()["bord"]))
                self._filet = Line(points=[0, 0, 0, 0], width=1)
            self.bind(pos=self._maj, size=self._maj)

    def _maj(self, *_):
        self._filet.points = [self.x, self.top, self.right, self.top]


class Section(Carte):
    """Carte repliable (comme <details> du HTML)."""

    def __init__(self, titre, **kw):
        super().__init__(**kw)
        self.titre, self.ouvert = titre, False
        self.corps = BoxLayout(orientation="vertical", size_hint_y=None, height=0, spacing=dp(10))
        self.corps.bind(minimum_height=self.corps.setter("height"))
        self.entete = Bouton("", self.basculer, "carte", gauche=True, gras=True, hauteur=32)
        self.entete.padding_x = 0
        self.add_widget(self.entete)
        self._maj_etat()

    def basculer(self):
        self.ouvert = not self.ouvert
        self._maj_etat()

    def _maj_etat(self):
        self.entete.text = f"{self.titre}    {'–' if self.ouvert else '+'}"
        if self.ouvert and self.corps.parent is None:
            self.add_widget(self.corps)
        elif not self.ouvert and self.corps.parent is not None:
            self.remove_widget(self.corps)


def colonne(titre, widget, hauteur=74):
    c = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(hauteur), spacing=dp(4))
    c.add_widget(lbl(titre, 13, "note"))
    c.add_widget(widget)
    return c


def rangee(*cols):
    r = BoxLayout(size_hint_y=None, height=dp(74), spacing=dp(10))
    for c in cols:
        r.add_widget(c)
    return r


class Graphe(Widget):
    """Courbe du taux : aire teintée, seuils 0,2 et 0,5, repère « maintenant », pic annoté."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.pts = []
        self.bind(pos=self.dessiner, size=self.dessiner)

    def maj(self, pts):
        self.pts = pts or []
        self.dessiner()

    def _texte(self, txt, x, y, col, ancre="c", taille=10):
        cl = CoreLabel(text=txt, font_size=sp(taille))
        cl.refresh()
        tex = cl.texture
        tw, th = tex.size
        px = x - tw / 2 if ancre == "c" else (x - tw if ancre == "r" else x)
        Color(*rgba(col))
        Rectangle(texture=tex, pos=(px, y - th / 2), size=(tw, th))

    def dessiner(self, *_):
        self.canvas.clear()
        t = T()
        if self.width < 60 or self.height < 40:
            return
        with self.canvas:
            if len(self.pts) < 2:
                self._texte("Ajoutez un verre pour voir la courbe.", self.x + dp(2), self.center_y, t["note"],
                            "l", 13)
                return
            pts = self.pts
            gx, gy = self.x + dp(34), self.y + dp(22)
            gw, gh = self.width - dp(34) - dp(8), self.height - dp(22) - dp(14)
            a = pts[0][0] - timedelta(minutes=15)
            b = pts[-1][0]
            span = max(1.0, (b - a).total_seconds())
            peak = max(v for _, v in pts)
            ym = max(0.6, peak * 1.15)
            X = lambda q: gx + gw * (q - a).total_seconds() / span
            Y = lambda v: gy + gh * min(v, ym) / ym
            for seuil, cle in ((LIMITE_PROBATOIRE, "warn"), (LIMITE_FR, "bad")):
                if seuil < ym:
                    Color(*rgba(t[cle], 0.7))
                    Line(points=[gx, Y(seuil), gx + gw, Y(seuil)], width=dp(1), dash_length=dp(4),
                         dash_offset=dp(4))
                    self._texte(f"{seuil:g}".replace(".", ","), gx - dp(4), Y(seuil), t[cle], "r")
            Color(*rgba(t["bord"]))
            Line(points=[gx, gy, gx + gw, gy], width=dp(1))
            # aire sous la courbe
            verts = []
            for q, v in pts:
                x = X(q)
                verts += [x, gy, 0, 0, x, Y(v), 0, 0]
            Color(*rgba(t["accent"], 0.16))
            Mesh(vertices=verts, indices=list(range(len(verts) // 4)), mode="triangle_strip")
            Color(*rgba(t["accent"]))
            Line(points=[c for q, v in pts for c in (X(q), Y(v))], width=dp(1.8), joint="round")
            # heures
            n = min(4, max(1, int(span // 3600)))
            for k in range(n + 1):
                q = a + timedelta(seconds=span * k / n)
                self._texte(f"{q:%H:%M}", X(q), gy - dp(11), t["note"], "l" if k == 0 else "r" if k == n else "c")
            now = datetime.now()
            if a <= now <= b:
                Color(*rgba(t["note"]))
                Line(points=[X(now), gy, X(now), gy + gh], width=dp(1), dash_length=dp(2), dash_offset=dp(3))
            pk = max(pts, key=lambda q: q[1])
            px = min(max(X(pk[0]), gx + dp(55)), gx + gw - dp(55))
            self._texte(f"pic {fmt2(pk[1])} · {pk[0]:%H:%M}", px, min(Y(peak) + dp(9), gy + gh + dp(6)),
                        t["fg"], "c", 11)


# ======================================================================================
#  APPLICATION
# ======================================================================================
class TauxTrackApp(App):
    title = "TauxTrack"

    # ---------- démarrage / état ----------
    def build(self):
        global FICHIER, THEME_COURANT
        Window.softinput_mode = "below_target"  # le clavier ne cache pas le champ en cours
        try:
            FICHIER = Path(self.user_data_dir) / "alcoolemie_widmark.json"
            FICHIER.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        self.profils, self.archive, self.perso = {}, {}, {}
        self.jours_soiree, self.masques = set(), set()
        self.actif, self.theme = None, "clair"
        self.soiree = self.probatoire = False
        self.alertes = True
        self.encours = False
        self.choix = "Bière (demi, 250 ml, 5 %)"
        self._morts = {}
        self._att_effacer = None
        self.charger()
        THEME_COURANT = self.theme
        self.scroll = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.col = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(12),
                             padding=[dp(12), dp(16), dp(12), dp(48)])
        self.col.bind(minimum_height=self.col.setter("height"))
        self.scroll.add_widget(self.col)
        self.construire()
        Clock.schedule_interval(self.rafraichir, 30)
        return self.scroll

    @property
    def verres(self):
        return self.profils[self.actif]["verres"]

    def seuil_conduite(self):
        return LIMITE_PROBATOIRE if self.probatoire else LIMITE_FR

    def toutes_boissons(self):
        d = {f"{PERSO}{n}": v for n, v in sorted(self.perso.items())}
        d.update(BOISSONS)
        return d

    # ---------- feuilles (fenêtres modales) ----------
    def feuille(self, titre, hauteur=0.5):
        fv = ModalView(size_hint=(0.92, hauteur), background="", background_color=(0, 0, 0, 0),
                       overlay_color=(0, 0, 0, 0.55))
        carte = Carte(auto=False, size_hint_y=1, padding=dp(16), spacing=dp(10))
        carte.add_widget(lbl(titre, 17, gras=True))
        fv.add_widget(carte)
        return fv, carte

    def info(self, titre, texte, hauteur=0.55):
        fv, c = self.feuille(titre, hauteur)
        sv = ScrollView(do_scroll_x=False)
        sv.add_widget(lbl(texte, 15))
        c.add_widget(sv)
        c.add_widget(Bouton("OK", fv.dismiss, "accent", "accent_fg", gras=True))
        fv.open()

    def confirmer(self, texte, cb, oui="Confirmer"):
        fv, c = self.feuille("Confirmation", 0.38)
        c.add_widget(lbl(texte, 15, auto=False, size_hint_y=1))
        ligne = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        ligne.add_widget(Bouton("Annuler", fv.dismiss))
        ligne.add_widget(Bouton(oui, lambda: (fv.dismiss(), cb()), "bad", "accent_fg", gras=True))
        c.add_widget(ligne)
        fv.open()

    def choisir(self, titre, options, cb):
        fv, c = self.feuille(titre, 0.85)
        sv = ScrollView(do_scroll_x=False)
        liste = BoxLayout(orientation="vertical", size_hint_y=None, height=0, spacing=dp(6))
        liste.bind(minimum_height=liste.setter("height"))
        for o in options:
            liste.add_widget(Bouton(escape_markup(o), lambda o=o: (fv.dismiss(), cb(o)), "champ", gauche=True))
        sv.add_widget(liste)
        c.add_widget(sv)
        c.add_widget(Bouton("Fermer", fv.dismiss))
        fv.open()

    def saisir(self, titre, cb, defaut=""):
        fv, c = self.feuille(titre, 0.34)
        ch = Champ(defaut)
        c.add_widget(ch)
        c.add_widget(Widget())
        ligne = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        ligne.add_widget(Bouton("Annuler", fv.dismiss))
        ligne.add_widget(Bouton("OK", lambda: (fv.dismiss(), cb(ch.text.strip())), "accent", "accent_fg",
                                gras=True))
        c.add_widget(ligne)
        fv.open()
        Clock.schedule_once(lambda dt: setattr(ch.ti, "focus", True), 0.25)

    # ---------- construction de l'interface (une seule page qui défile) ----------
    def construire(self):
        Window.clearcolor = rgba(T()["bg"])
        col = self.col
        col.clear_widgets()
        w = self.w = SimpleNamespace()

        col.add_widget(lbl("TauxTrack", 24, gras=True))
        col.add_widget(lbl("Simple estimation : ne vous en servez jamais pour décider de conduire. "
                           "Seul un éthylotest ou une prise de sang fait foi.", 12, "note"))

        # puces des profils
        w.chips_sv = ScrollView(size_hint_y=None, height=dp(44), do_scroll_y=False, bar_width=0)
        w.chips = BoxLayout(size_hint_x=None, spacing=dp(8))
        w.chips.bind(minimum_width=w.chips.setter("width"))
        w.chips_sv.add_widget(w.chips)
        col.add_widget(w.chips_sv)

        # nouveau profil (affiché à la demande)
        w.carte_nv = Carte()
        w.carte_nv.add_widget(lbl("Nom du nouveau profil", 13, "note"))
        l = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        w.nv_nom = Champ()
        l.add_widget(w.nv_nom)
        l.add_widget(Bouton("Créer", self.creer_profil, "accent", "accent_fg", gras=True,
                            size_hint_x=None, width=dp(90)))
        w.carte_nv.add_widget(l)

        # carte principale : taux, état, retours
        hero = Carte()
        w.taux = lbl("", 56, gras=True, auto=False, size_hint_y=None, height=dp(70))
        w.badge = Pastille()
        rb = BoxLayout(size_hint_y=None, height=dp(34))
        rb.add_widget(w.badge)
        rb.add_widget(Widget())
        w.alerte = lbl("", 14, "bad")
        w.retours = BoxLayout(orientation="vertical", size_hint_y=None, height=0, spacing=dp(2))
        w.retours.bind(minimum_height=w.retours.setter("height"))
        w.stats = lbl("", 13, "note")
        for x in (w.taux, rb, w.alerte, w.retours, w.stats):
            hero.add_widget(x)
        col.add_widget(hero)

        # courbe
        c = Carte(padding=[dp(8), dp(12), dp(8), dp(8)])
        w.graphe = Graphe(size_hint_y=None, height=dp(200))
        c.add_widget(w.graphe)
        col.add_widget(c)

        col.add_widget(self._carte_ajout())

        # liste des verres
        cv = Carte()
        cv.add_widget(lbl("Verres des 48 dernières heures", 16, gras=True))
        w.liste = BoxLayout(orientation="vertical", size_hint_y=None, height=0)
        w.liste.bind(minimum_height=w.liste.setter("height"))
        cv.add_widget(w.liste)
        w.btn_effacer = Bouton("Tout effacer", self.tout_effacer)
        cv.add_widget(w.btn_effacer)
        col.add_widget(cv)

        # profil
        w.sec_profil = Section("Profil de la personne active")
        w.nom, w.poids, w.taille, w.muscle = Champ(), Champ(numerique=True), Champ(numerique=True), \
            Champ(numerique=True)
        w.btn_sexe = Bouton("", self.choisir_sexe, "champ", gauche=True, bord=True, hauteur=46)
        w.nom.lier(self.valider_nom)
        for ch in (w.poids, w.taille, w.muscle):
            ch.lier(self.valider_profil)
        w.lbl_prof_err = lbl("", 13, "bad")
        b = w.sec_profil.corps
        b.add_widget(colonne("Nom", w.nom))
        b.add_widget(rangee(colonne("Poids (kg)", w.poids), colonne("Sexe", w.btn_sexe)))
        b.add_widget(rangee(colonne("Taille (cm)", w.taille), colonne("Musculature (1 à 10)", w.muscle)))
        b.add_widget(w.lbl_prof_err)
        w.lbl_coef = lbl("", 13, "note")
        b.add_widget(w.lbl_coef)
        b.add_widget(lbl("Le coefficient de diffusion de Widmark est ajusté selon l'IMC et la musculature.",
                         12, "note"))
        b.add_widget(Bouton("Supprimer ce profil", self.supprimer_profil, "champ"))
        col.add_widget(w.sec_profil)

        # historique et bilan
        w.sec_hist = Section("Bilan et historique")
        w.sec_hist.corps.add_widget(Bouton("Bilan de la session en cours", self.bilan_session_actuelle,
                                           "accent", "accent_fg", gras=True))
        w.col_hist = BoxLayout(orientation="vertical", size_hint_y=None, height=0, spacing=dp(6))
        w.col_hist.bind(minimum_height=w.col_hist.setter("height"))
        w.sec_hist.corps.add_widget(w.col_hist)
        w.sec_hist.corps.add_widget(Bouton("Vider l'historique", lambda: self.confirmer(
            "Oublier les verres archivés et les jours de soirée ? (Les verres des profils restent.)",
            self.vider_historique, "Vider")))
        col.add_widget(w.sec_hist)

        # réglages
        w.sec_reg = Section("Réglages")
        w.sw = {}
        for cle, texte, cb in (("prob", "Permis probatoire (seuil 0,2 g/L)", self.toggle_probatoire),
                               ("soiree", "Mode soirée (jours notés dans l'historique)", self.toggle_soiree),
                               ("theme", "Thème sombre", self.basculer_theme)):
            ligne = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
            ligne.add_widget(lbl(texte, 15, auto=False))
            w.sw[cle] = Bouton("Non", cb, "champ", rayon=16, hauteur=38, size_hint_x=None, width=dp(66),
                               pos_hint={"center_y": .5}, gras=True)
            ligne.add_widget(w.sw[cle])
            w.sec_reg.corps.add_widget(ligne)
        col.add_widget(w.sec_reg)

        self.charger_champs_profil()
        self.appliquer_boisson(self.choix)
        self.rafraichir()

    def _carte_ajout(self):
        w = self.w
        c = Carte()
        c.add_widget(lbl("Ajouter un verre", 16, gras=True))
        g = GridLayout(cols=2, spacing=dp(8), size_hint_y=None, height=dp(44 * 2 + 8))
        for nom, cle in RAPIDES:
            g.add_widget(Bouton(nom, lambda k=cle: self.ajout_rapide(k)))
        c.add_widget(g)
        c.add_widget(lbl("Boisson", 13, "note"))
        w.btn_boisson = Bouton("", self.choisir_boisson, "champ", gauche=True, bord=True)
        c.add_widget(w.btn_boisson)
        w.zone_perso = BoxLayout(orientation="vertical", size_hint_y=None, height=0, spacing=dp(8))
        w.zone_perso.bind(minimum_height=w.zone_perso.setter("height"))
        c.add_widget(w.zone_perso)
        w.volume, w.degre = Champ("250", "ml", True), Champ("5", "%", True)
        w.ligne_vd = rangee(colonne("Volume (ml)", w.volume), colonne("Degré (%)", w.degre))
        w.btn_sauver_perso = Bouton("Enregistrer cette boisson", self.sauver_boisson)
        w.btn_suppr_perso = Bouton("Supprimer cette boisson perso", self.supprimer_boisson_perso)
        w.heure, w.fin = Champ("", "maintenant"), Champ("", "bu d'un coup")
        c.add_widget(rangee(colonne("Début (HH:MM)", w.heure), colonne("Durée (min) ou fin (HH:MM)", w.fin)))
        l = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        l.add_widget(lbl("Je la bois encore (bouton « Fini » ensuite)", 14, auto=False))
        w.sw_encours = Bouton("Non", self.toggle_encours, "champ", rayon=16, hauteur=38, size_hint_x=None,
                              width=dp(66), pos_hint={"center_y": .5}, gras=True)
        l.add_widget(w.sw_encours)
        c.add_widget(l)
        c.add_widget(Bouton("Ajouter le verre", self.ajouter, "accent", "accent_fg", hauteur=50, gras=True))
        return c

    # ---------- profils ----------
    def charger_champs_profil(self):
        w, p = self.w, self.profils[self.actif]
        w.nom.text = self.actif
        w.poids.text = str(p.get("poids", "70"))
        w.taille.text = str(p.get("taille", DEFAUT_TAILLE))
        w.muscle.text = str(p.get("muscle", DEFAUT_MUSCLE))
        w.btn_sexe.text = p["sexe"]
        w.lbl_prof_err.text = ""

    def changer_profil(self, nom):
        self.valider_profil(silencieux=True)
        self.actif = nom
        self.sauver()
        self.charger_champs_profil()
        self.rafraichir()

    def toggle_nv(self):
        c, col = self.w.carte_nv, self.col
        if c.parent:
            col.remove_widget(c)
        else:
            col.add_widget(c, index=len(col.children) - 3)  # juste sous les puces
            Clock.schedule_once(lambda dt: setattr(self.w.nv_nom.ti, "focus", True), 0.2)

    def creer_profil(self):
        nom = self.w.nv_nom.text.strip()[:20]
        if not nom or nom in self.profils:
            self.info("Nom invalide", "Choisissez un nom non vide qui n'existe pas déjà.", 0.35)
            return
        self.valider_profil(silencieux=True)
        self.profils[nom] = profil_vide()
        self.actif = nom
        self.w.nv_nom.text = ""
        self.toggle_nv()
        self.w.sec_profil.ouvert = True
        self.w.sec_profil._maj_etat()
        self.sauver()
        self.charger_champs_profil()
        self.rafraichir()

    def valider_nom(self):
        nom = self.w.nom.text.strip()[:20]
        if not nom or nom == self.actif:
            self.w.nom.text = self.actif
            return
        if nom in self.profils:
            self.info("Nom invalide", "Ce profil existe déjà.", 0.3)
            self.w.nom.text = self.actif
            return
        self.profils[nom] = self.profils.pop(self.actif)
        if self.actif in self.archive:
            self.archive[nom] = self.archive.pop(self.actif)
        self.actif = nom
        self.sauver()
        self.rafraichir()

    def supprimer_profil(self):
        if len(self.profils) <= 1:
            self.info("Impossible", "Il faut garder au moins un profil.", 0.3)
            return

        def go():
            del self.profils[self.actif]
            self.archive.pop(self.actif, None)
            self.actif = sorted(self.profils)[0]
            self.sauver()
            self.charger_champs_profil()
            self.rafraichir()
        self.confirmer(f"Supprimer le profil « {escape_markup(self.actif)} » et ses verres ?", go, "Supprimer")

    def choisir_sexe(self):
        def ok(s):
            self.profils[self.actif]["sexe"] = s
            self.w.btn_sexe.text = s
            self.sauver()
            self.rafraichir()
        self.choisir("Sexe", list(COEF), ok)

    def lire_profil(self, p):
        try:
            poids = float(str(p["poids"]).replace(",", "."))
            taille = float(str(p.get("taille", DEFAUT_TAILLE)).replace(",", "."))
            muscle = int(float(str(p.get("muscle", DEFAUT_MUSCLE)).replace(",", ".")))
        except ValueError:
            raise ValueError("Poids, taille ou musculature invalide.") from None
        if not (20 <= poids <= 300):
            raise ValueError("Poids entre 20 et 300 kg.")
        if not (100 <= taille <= 250):
            raise ValueError("Taille entre 100 et 250 cm.")
        if not (1 <= muscle <= 10):
            raise ValueError("Musculature entre 1 et 10.")
        return poids, taille, muscle

    def valider_profil(self, silencieux=False):
        w, p = self.w, self.profils[self.actif]
        essai = dict(p, poids=w.poids.text, taille=w.taille.text, muscle=w.muscle.text)
        try:
            self.lire_profil(essai)
        except ValueError as e:
            if not silencieux:
                w.lbl_prof_err.text = str(e)
            return
        if (p["poids"], p["taille"], p["muscle"]) == (w.poids.text, w.taille.text, w.muscle.text):
            w.lbl_prof_err.text = ""
            return
        p["poids"], p["taille"], p["muscle"] = w.poids.text, w.taille.text, w.muscle.text
        w.lbl_prof_err.text = ""
        self.sauver()
        if not silencieux:
            self.rafraichir()

    # ---------- réglages ----------
    def toggle_probatoire(self):
        self.probatoire = not self.probatoire
        self.sauver()
        self.rafraichir()

    def toggle_soiree(self):
        self.soiree = not self.soiree
        self.sauver()
        self.rafraichir()

    def toggle_encours(self):
        self.encours = not self.encours
        self.maj_interrupteur(self.w.sw_encours, self.encours)

    def basculer_theme(self):
        global THEME_COURANT
        self.theme = THEME_COURANT = "sombre" if self.theme == "clair" else "clair"
        self.sauver()
        ouvertes = [s.ouvert for s in (self.w.sec_profil, self.w.sec_hist, self.w.sec_reg)]
        self.construire()
        for s, o in zip((self.w.sec_profil, self.w.sec_hist, self.w.sec_reg), ouvertes):
            s.ouvert = o
            s._maj_etat()

    def maj_interrupteur(self, b, actif):
        b.text = "Oui" if actif else "Non"
        b.colorer("accent" if actif else "champ", "accent_fg" if actif else "fg")

    # ---------- boissons ----------
    def choisir_boisson(self):
        self.choisir("Boisson", list(self.toutes_boissons()), self.appliquer_boisson)

    def appliquer_boisson(self, cle):
        w = self.w
        if cle not in self.toutes_boissons():
            cle = "Bière (demi, 250 ml, 5 %)"
        self.choix = cle
        w.btn_boisson.text = escape_markup(cle)
        vol, deg = self.toutes_boissons()[cle]
        w.zone_perso.clear_widgets()
        if cle == "Personnalisée":
            w.volume.text = w.degre.text = ""
            w.zone_perso.add_widget(w.ligne_vd)
            w.zone_perso.add_widget(w.btn_sauver_perso)
        else:
            w.volume.text, w.degre.text = f"{vol:g}", f"{deg:g}"
            if cle.startswith(PERSO):
                w.zone_perso.add_widget(w.btn_suppr_perso)

    def sauver_boisson(self):
        w = self.w
        try:
            vol = float(w.volume.text.replace(",", "."))
            deg = float(w.degre.text.replace(",", "."))
            assert vol > 0 and 0 < deg <= 100
        except (ValueError, AssertionError):
            self.info("Boisson perso", "Renseignez d'abord un volume et un degré valides.", 0.32)
            return

        def ok(nom):
            if not nom or len(nom) > 40:
                self.info("Nom invalide", "Le nom doit faire entre 1 et 40 caractères.", 0.3)
                return
            self.perso[nom] = (vol, deg)
            self.sauver()
            self.appliquer_boisson(f"{PERSO}{nom}")
        self.saisir("Nom de la boisson", ok)

    def supprimer_boisson_perso(self):
        if self.choix.startswith(PERSO):
            self.perso.pop(self.choix[len(PERSO):], None)
            self.sauver()
            self.appliquer_boisson("Bière (demi, 250 ml, 5 %)")

    # ---------- verres ----------
    def lire_heure(self, texte):
        texte = texte.strip()
        now = datetime.now()
        if not texte:
            return now.replace(second=0, microsecond=0)
        try:
            h, m = map(int, texte.replace("h", ":").split(":"))
        except ValueError:
            raise ValueError("heure invalide (HH:MM)") from None
        if not (0 <= h < 24 and 0 <= m < 60):
            raise ValueError("heure invalide (HH:MM)")
        quand = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if quand > now + timedelta(minutes=30):  # probablement hier soir
            quand -= timedelta(days=1)
        return quand

    def ajouter(self):
        w = self.w
        try:
            vol = float(w.volume.text.replace(",", "."))
            deg = float(w.degre.text.replace(",", "."))
            if not (vol > 0 and 0 < deg <= 100):
                raise ValueError
            quand = self.lire_heure(w.heure.text)
            fin = analyser_fin(w.fin.text, quand)
        except ValueError:
            self.info("Erreur", "Vérifiez volume, degré, heure (HH:MM) et durée/fin "
                                f"(minutes ou HH:MM, {DUREE_MAX_MIN // 60} h au maximum).", 0.38)
            return
        if fin is None and self.encours:
            fin = quand + timedelta(minutes=DUREE_MAX_MIN)
        choix = self.choix
        nom = choix[len(PERSO):] if choix.startswith(PERSO) else choix.split(" (")[0]
        self.verres.append(Verre(quand, vol, deg, nom, fin))
        w.fin.text = w.heure.text = ""
        self.sauver()
        self.rafraichir()

    def ajout_rapide(self, cle):
        vol, deg = BOISSONS[cle]
        h = datetime.now().replace(second=0, microsecond=0)
        fin = h + timedelta(minutes=DUREE_MAX_MIN) if self.encours else None
        self.verres.append(Verre(h, vol, deg, cle.split(" (")[0], fin))
        self.sauver()
        self.rafraichir()

    def supprimer_verre(self, v):
        if v in self.verres:
            self.verres.remove(v)
            self.sauver()
            self.rafraichir()

    def dupliquer_verre(self, v):
        now = datetime.now().replace(second=0, microsecond=0)
        fin = now + (v.fin - v.heure) if v.fin else None
        self.verres.append(Verre(now, v.volume_ml, v.degre, v.nom, fin))
        self.sauver()
        self.rafraichir()

    def finir(self, v):
        v.fin = fin_maintenant(v, datetime.now())
        self.sauver()
        self.rafraichir()

    def tout_effacer(self):
        w = self.w
        if not self.verres:
            return
        if self._att_effacer is None:  # premier appui : demande de confirmation (3,5 s)
            w.btn_effacer.text = "Confirmer : tout effacer ?"
            w.btn_effacer.colorer("bad", "accent_fg")
            self._att_effacer = Clock.schedule_once(self._annuler_effacer, 3.5)
            return
        self._att_effacer.cancel()
        self._annuler_effacer()
        self.archive.setdefault(self.actif, []).extend(self.verres)
        self.verres.clear()
        self.sauver()
        self.rafraichir()

    def _annuler_effacer(self, *_):
        self._att_effacer = None
        self.w.btn_effacer.text = "Tout effacer"
        self.w.btn_effacer.colorer("champ", "fg")

    # ---------- historique / bilan ----------
    def marquer_soiree(self):
        jour = date.today().isoformat()
        if jour in self.jours_soiree:
            return False
        self.jours_soiree.add(jour)
        return True

    def verres_historiques(self, nom):
        p = self.profils.get(nom)
        actifs = list(p["verres"]) if p else []
        return sorted(actifs + self.archive.get(nom, []), key=lambda v: v.heure)

    def carte_jours(self):
        jours = {}
        for nom in self.profils:
            for v in self.verres_historiques(nom):
                jours.setdefault(v.heure.date(), {}).setdefault(nom, []).append(v)
        return jours

    def bilan_session_actuelle(self):
        now = datetime.now()
        r = self.serie_profil(self.actif, now)
        if not r:
            self.info("Bilan", f"Aucun verre enregistré pour {escape_markup(self.actif)}.", 0.3)
            return
        b = bilan_session(self.verres, r, now, self.seuil_conduite())
        self.info(f"Bilan de {self.actif}", escape_markup(texte_bilan(b, now)))

    def bilan_jour(self, jour):
        now = datetime.now()
        morceaux = []
        for nom in sorted(self.profils):
            du_jour = [v for v in self.verres_historiques(nom) if v.heure.date() == jour]
            if not du_jour:
                continue
            r = self.serie_profil(nom, now, verres=du_jour, historique=True)
            if r:
                b = bilan_session(du_jour, r, now, self.seuil_conduite())
                morceaux.append(f"[b]{escape_markup(nom)}[/b]\n{escape_markup(texte_bilan(b, now))}")
        self.info(f"Bilan du {jour:%d/%m/%Y}", "\n\n".join(morceaux) or "Aucune donnée exploitable pour ce jour.",
                  0.7)

    def vider_historique(self):
        self.archive, self.jours_soiree = {}, set()
        self.sauver()
        self.rafraichir()

    # ---------- calcul ----------
    def serie_profil(self, nom, now, verres=None, historique=False):
        p = self.profils[nom]
        verres = sorted(list(p["verres"] if verres is None else verres), key=lambda v: v.heure)
        try:
            poids, taille, muscle = self.lire_profil(p)
        except ValueError:
            return None
        if not verres or p["sexe"] not in COEF:
            return None
        r = coef_widmark(p["sexe"], poids, taille, muscle)
        dernier = max(v.fin_effective for v in verres)
        fin = (dernier if historique else max(now, dernier)) + timedelta(hours=25)
        pts = courbe(verres, poids, r, verres[0].heure, fin)
        coupe = [q for q in pts if q[0] <= dernier or q[1] > 0]
        coupe.append((coupe[-1][0] + timedelta(minutes=5), 0.0))
        pic = max(pts, key=lambda q: q[1]) if pts else None
        return {"pts": pts, "coupe": coupe, "actuel": taux_a(pts, now),
                "total": sum(v.grammes for v in verres), "pic": pic, "r": r,
                "retour_05": heure_retour(pts, now, LIMITE_FR),
                "retour_02": heure_retour(pts, now, LIMITE_PROBATOIRE),
                "retour_0": heure_retour(pts, now, 0.0)}

    # ---------- affichage ----------
    def rafraichir(self, *_):
        w, now = self.w, datetime.now()
        self.verres.sort(key=lambda v: v.heure)
        if self.soiree and self.marquer_soiree():
            self.sauver()
        resultats = {nom: self.serie_profil(nom, now) for nom in sorted(self.profils)}
        self.verifier_stades(resultats)
        self.maj_chips(resultats)
        self.maj_hero(resultats.get(self.actif), now)
        r = resultats.get(self.actif)
        w.graphe.maj(r["coupe"] if r else [])
        self.maj_liste(now)
        self.maj_historique()
        self.maj_interrupteur(w.sw["prob"], self.probatoire)
        self.maj_interrupteur(w.sw["soiree"], self.soiree)
        self.maj_interrupteur(w.sw["theme"], self.theme == "sombre")
        self.maj_interrupteur(w.sw_encours, self.encours)
        w.lbl_coef.text = f"Coefficient de diffusion : r = {fmt2(r['r'])}" if r else ""

    def maj_chips(self, resultats):
        row = self.w.chips
        row.clear_widgets()
        for nom in sorted(self.profils):
            r = resultats.get(nom)
            actif = nom == self.actif
            b = Bouton(f"{escape_markup(nom)}  [b]{fmt2(r['actuel'] if r else 0.0)}[/b]",
                       lambda n=nom: self.changer_profil(n), "accent" if actif else "carte",
                       "accent_fg" if actif else "fg", rayon=20, hauteur=40, bord=not actif, size_hint_x=None)
            b.bind(texture_size=lambda x, ts: setattr(x, "width", ts[0] + dp(30)))
            row.add_widget(b)
        row.add_widget(Bouton("+", self.toggle_nv, "carte", rayon=20, hauteur=40, bord=True, size_hint_x=None,
                              width=dp(46), gras=True))

    def maj_hero(self, r, now):
        w, t = self.w, T()
        w.retours.clear_widgets()
        try:
            self.lire_profil(self.profils[self.actif])
        except ValueError as e:
            w.taux.text, w.taux.color = "--", rgba(t["note"])
            w.badge.fixer("Profil à corriger", t["warn"])
            w.alerte.text, w.alerte.color = str(e), rgba(t["bad"])
            w.stats.text = ""
            return
        taux = r["actuel"] if r else 0.0
        cle, libelle = etat_taux(taux)
        w.taux.text = f"{fmt2(taux)}[size=20sp] g/L[/size]"
        w.taux.color = rgba(t[cle])
        w.badge.fixer(libelle, t[cle])
        if not r:
            w.alerte.text, w.alerte.color = f"Aucun verre enregistré pour {escape_markup(self.actif)}.", rgba(t["note"])
            w.stats.text = ""
            return
        if taux > LIMITE_FR:
            w.alerte.text, w.alerte.color = "Au-dessus de la limite légale (0,5 g/L) : ne conduisez pas.", rgba(t["bad"])
        elif taux > LIMITE_PROBATOIRE:
            w.alerte.text, w.alerte.color = "Au-dessus de 0,2 g/L (limite des permis probatoires).", rgba(t["warn"])
        else:
            w.alerte.text = ""
        for seuil, titre, cle_r in ((LIMITE_FR, "Sous 0,5 g/L", "retour_05"),
                                    (LIMITE_PROBATOIRE, "Sous 0,2 g/L", "retour_02"), (0.005, "Taux nul", "retour_0")):
            q = r[cle_r]
            if taux > seuil and q:
                w.retours.add_widget(lbl(f"{titre} vers [b]{fmt_heure(q, now)}[/b]   "
                                         f"[color={t['note']}]dans ~{fmt_duree(q - now)}[/color]", 15))
        std = r["total"] / GRAMMES_VERRE_STANDARD
        s = f"Alcool pur : {r['total']:.1f} g (≈ {std:.1f} verre{'s' if std >= 2 else ''} standard)"
        if r["pic"]:
            q = r["pic"][0]
            quand = f"{q:%H:%M}" if q.date() == now.date() else f"{q:%d/%m %H:%M}"
            s += f"\nPic estimé : {r['pic'][1]:.2f} g/L à {quand}"
        w.stats.text = s.replace(".", ",")

    def maj_liste(self, now):
        w, t = self.w, T()
        w.liste.clear_widgets()
        if not self.verres:
            w.liste.add_widget(lbl("Aucun verre enregistré.", 14, "note"))
            return
        en_cours = {id(v) for v in self.verres if v.fin and v.fin > now}
        for k, v in enumerate(sorted(self.verres, key=lambda v: v.heure, reverse=True)):
            encore = id(v) in en_cours
            ligne = Ligne(filet=k > 0, height=dp(64), spacing=dp(6), padding=[0, dp(6)])
            note = f"{fmt_plage(v, now)} · {fmt1(v.grammes)} g d'alcool pur{' · en cours' if encore else ''}"
            ligne.add_widget(lbl(f"[b]{escape_markup(v.nom or 'Verre')}[/b]\n[color={t['note']}]{note}[/color]",
                                 14, auto=False))
            if encore:
                ligne.add_widget(Bouton("Fini", lambda v=v: self.finir(v), "accent", "accent_fg", rayon=10,
                                        hauteur=40, size_hint_x=None, width=dp(58), pos_hint={"center_y": .5},
                                        gras=True))
            ligne.add_widget(Bouton("+1", lambda v=v: self.dupliquer_verre(v), "champ", hauteur=40,
                                    size_hint_x=None, width=dp(46), pos_hint={"center_y": .5}))
            ligne.add_widget(Bouton("×", lambda v=v: self.supprimer_verre(v), "champ", hauteur=40,
                                    size_hint_x=None, width=dp(42), pos_hint={"center_y": .5}, gras=True))
            w.liste.add_widget(ligne)

    def maj_historique(self):
        col = self.w.col_hist
        col.clear_widgets()
        jours = self.carte_jours()
        soirees = set()
        for s in self.jours_soiree:
            try:
                soirees.add(date.fromisoformat(s))
            except ValueError:
                pass
        tous = sorted(set(jours) | soirees, reverse=True)[:60]
        if not tous:
            col.add_widget(lbl("Aucun historique pour l'instant.", 14, "note"))
        for j in tous:
            detail = ", ".join(f"{nom} : {len(vs)}" for nom, vs in sorted(jours.get(j, {}).items())) or "aucun verre"
            soiree = "  (soirée)" if j in soirees else ""
            col.add_widget(Bouton(f"{j:%d/%m/%Y}{soiree}  –  {escape_markup(detail)}",
                                  lambda j=j: self.bilan_jour(j), "champ", gauche=True))

    def verifier_stades(self, resultats):
        for nom, r in resultats.items():
            mort = bool(r and r["actuel"] > SEUIL_MORT)
            deja = self._morts.get(nom)
            self._morts[nom] = mort
            if mort and deja is False:
                Clock.schedule_once(lambda dt, n=nom, tx=r["actuel"]: self.info(
                    "ALERTE", f"{escape_markup(n)} : {fmt2(tx)} g/L estimés.\nÀ ce niveau, la vie est en danger : "
                              "appelez le 15 ou le 112.", 0.4), 0.1)

    # ---------- sauvegarde (même format que la version Tkinter) ----------
    def sauver(self):
        data = {
            "actif": self.actif,
            "profils": {nom: {"poids": p["poids"], "sexe": p["sexe"], "couleur": p.get("couleur"),
                              "taille": p.get("taille", DEFAUT_TAILLE), "muscle": p.get("muscle", DEFAUT_MUSCLE),
                              "verres": [v.vers_dict() for v in p["verres"]]}
                        for nom, p in self.profils.items()},
            "boissons_perso": {n: list(v) for n, v in self.perso.items()},
            "archive": {n: [v.vers_dict() for v in vs] for n, vs in self.archive.items() if vs},
            "jours_soiree": sorted(self.jours_soiree),
            "theme": self.theme, "soiree": self.soiree, "probatoire": self.probatoire,
            "alertes": self.alertes, "masques": sorted(self.masques),
        }
        try:
            ecrire_json(FICHIER, data)
        except OSError:
            pass

    def charger(self):
        if not FICHIER.exists():
            self.profils = {PROFIL_DEFAUT: profil_vide()}
            self.actif = PROFIL_DEFAUT
            return
        try:
            data = migrer(json.loads(FICHIER.read_text(encoding="utf-8")))
            limite = datetime.now() - timedelta(days=2)
            for nom, p in data["profils"].items():
                verres, anciens = [], []
                for d in p.get("verres", []):
                    try:
                        v = Verre.depuis_dict(d)
                    except (ValueError, KeyError, TypeError):
                        continue
                    (verres if v.heure >= limite else anciens).append(v)
                couleur = p.get("couleur")
                if not (isinstance(couleur, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", couleur)):
                    couleur = None
                self.profils[nom] = {"poids": str(p.get("poids", "70")), "sexe": p.get("sexe", "Homme"),
                                     "verres": verres, "taille": str(p.get("taille", DEFAUT_TAILLE)),
                                     "muscle": str(p.get("muscle", DEFAUT_MUSCLE)), "couleur": couleur}
                if anciens:
                    self.archive.setdefault(nom, []).extend(anciens)
            for nom, liste in data.get("archive", {}).items():
                for d in liste:
                    try:
                        self.archive.setdefault(nom, []).append(Verre.depuis_dict(d))
                    except (ValueError, KeyError, TypeError):
                        continue
            self.jours_soiree = {j for j in data.get("jours_soiree", []) if isinstance(j, str)}
            self.perso = {n: tuple(v) for n, v in data.get("boissons_perso", {}).items()}
            if data.get("theme") in THEMES:
                self.theme = data["theme"]
            self.soiree = bool(data.get("soiree", False))
            self.probatoire = bool(data.get("probatoire", False))
            self.alertes = bool(data.get("alertes", True))
            self.masques = {n for n in data.get("masques", []) if isinstance(n, str)}
            self.actif = data.get("actif") if data.get("actif") in self.profils else None
        except (ValueError, KeyError, TypeError, AttributeError, OSError):
            self.profils = {}
        if not self.profils:
            self.profils = {PROFIL_DEFAUT: profil_vide()}
        if not self.actif:
            self.actif = sorted(self.profils)[0]


if __name__ == "__main__":
    TauxTrackApp().run()
