#!/usr/bin/env python3
"""Bloc « SAISIE D'UN POINT » : ce que le Route Planner et le Datacard Generator ont de commun quand on tape la position d'un point, écrit une fois
et injecté tel quel dans les deux outils.

Deux textes, identiques à l'octet dans les deux dist/ :
  build_css()   — la feuille : la ligne Position d'un point ou d'une référence (.pt-pos) et le pied des listes (.pts-add), aux paliers de la ligne de point ; rien d'autre
  build_block() — le script : peLegPos et peDistText

Le bloc ne dépend que de gridDest (projection_block.py, qui appelle legDest), de readNum de l'outil et des variables de thème communes.

peLegPos(theatre, base, cur, field, capText, distText, decl, nm) : le point { lat, lon } où mène un Cap ou une Distance saisis, ou null.
  base  le point dont on part ; cur { brg, km } le cap grille et la distance actuels de la branche, ou null ; field 'course' ou 'distance' (le champ qui vient d'être saisi)
  capText, distText  les deux textes (celui du champ saisi, et l'autre champ) ; decl la déclinaison au point base (degrés, + vers l'Est), null en cap vrai ; nm vrai : la distance saisie est en NM
  La règle est celle de dgPosByLeg du Datacard Generator : un Cap (0 à 360) garde la distance actuelle (ou prend la distance saisie sans cur), une Distance (> 0) garde le cap actuel (ou prend le cap saisi sans cur) ;
  le cap saisi est un cap magnétique quand decl n'est pas nul : il devient un cap grille ((cap + decl) % 360). Une valeur illisible ou hors bornes rend null.
peDistText(km, nm, lang) : la distance sans unité, une décimale sous 100 et entière au-delà, virgule en français ('fr').

Usage (par les builds) : from point_entry_block import build_block, build_css, verify
"""
import hashlib

BLOCK_BEGIN = '/* ===== SAISIE D\'UN POINT (peLegPos) ===== */'
BLOCK_END = '/* ===== FIN DE LA SAISIE D\'UN POINT ===== */'
CSS_BEGIN = '/* ===== SAISIE D\'UN POINT : feuille ===== */'
CSS_END = '/* ===== FIN DE LA FEUILLE DE LA SAISIE D\'UN POINT ===== */'

_CSS = r"""
/* la ligne Position sous un point ou une référence (point_entry_block.py) : la cellule du n° (vide, elle se colore avec la sélection), les coordonnées, puis Cap et Dist. depuis le point d'avant.
   À partir de 520,02 px une seule ligne ; sous 519,98 px (le palier de la ligne de point) les coordonnées prennent toute la ligne, Cap et Dist. dessous. La première colonne suit celle de la ligne d'heure (.pt-tm). */
.pt-pos { display: grid; grid-template-columns: 30px minmax(0, 1fr) auto 46px auto 54px; gap: 6px; align-items: center; margin: 0 0 6px; }
.pt-pos .pt-tm-n { align-self: stretch; }
.pt-pos .pt-tm-w { font-size: 10px; letter-spacing: 1.2px; color: var(--khaki-light); text-transform: uppercase; white-space: nowrap; }
.pt-pos input.in { min-width: 0; width: 100%; box-sizing: border-box; padding: 8px 6px; font-family: var(--f-mono); font-size: 12px; }
.pt-pos input.in:disabled { opacity: .45; }
@media (max-width: 519.98px) {
  .pt-pos { grid-template-columns: 44px auto minmax(0, 1fr) auto minmax(0, 1fr); }
  .pt-pos .pt-tm-n { grid-column: 1; grid-row: 1 / span 2; }
  .pt-pos input.in[data-pk="coord"] { grid-column: 2 / -1; grid-row: 1; }
}
@media (pointer: coarse) and (min-width: 520.02px) { .pt-pos { grid-template-columns: 44px minmax(0, 1fr) auto 46px auto 54px; } }
@media (pointer: coarse) { .pt-pos input.in { min-height: 44px; } }
@media (pointer: coarse) and (max-width: 759px) { .pt-pos input.in { font-size: 16px; } }
/* le pied d'une liste : « + Point » sous les points, « + Réf. » sous les références */
.pts-add { display: flex; margin: 6px 0 10px; }
.pts-add .tb-btn { flex: 1; }
"""

_JS = r"""
/* La saisie d'un Cap ou d'une Distance sur la ligne Position d'un point : voir l'en-tête de point_entry_block.py. Rend { lat, lon } (brut : l'outil arrondit) ou null. */
const PE_NM_KM = 1.852;
function peGrid(cap, decl) { return decl == null ? cap : (((cap + decl) % 360) + 360) % 360; }
function peLegPos(theatre, base, cur, field, capText, distText, decl, nm) {
  const cap = readNum(capText), dist = readNum(distText);
  let brg, km;
  if (field === 'course') {
    if (cap == null || cap > 360) return null;
    brg = peGrid(cap, decl);
    if (dist != null && dist > 0 && !cur) km = nm ? dist * PE_NM_KM : dist;
    else if (cur) km = cur.km;
    else return null;
  } else {
    if (dist == null || !(dist > 0)) return null;
    km = nm ? dist * PE_NM_KM : dist;
    if (cur) brg = cur.brg;
    else if (cap != null && cap <= 360) brg = peGrid(cap, decl);
    else return null;
  }
  return gridDest(theatre, base, brg, km);
}
/* La distance sans unité : une décimale sous 100, entière au-delà (la règle de fmtDist), virgule en français */
function peDistText(km, nm, lang) {
  const v = nm ? km / PE_NM_KM : km, r = Math.round(v * 10) / 10;
  const txt = r < 100 ? r.toFixed(1) : String(Math.round(v));
  return lang === 'fr' ? txt.replace('.', ',') : txt;
}
"""


def build_css():
    """La feuille du bloc, délimitée par ses deux commentaires, terminée par un saut de ligne."""
    return CSS_BEGIN + _CSS + CSS_END + '\n'


def build_block():
    """Le script du bloc, délimité par ses deux commentaires, terminé par un saut de ligne."""
    return BLOCK_BEGIN + _JS + BLOCK_END + '\n'


def fingerprint():
    """L'empreinte du bloc (feuille puis script) : sha256, 16 premiers caractères."""
    return hashlib.sha256((build_css() + build_block()).encode('utf-8')).hexdigest()[:16]


def verify(html):
    """Garde-fou de build : le bloc (feuille et script) est dans le livrable, tel quel, en un seul exemplaire ; imprime l'empreinte."""
    if build_css() not in html or build_block() not in html:
        raise SystemExit("[ERREUR] bloc de la saisie d'un point absent du livrable ou modifié")
    if html.count('function peLegPos(') != 1 or html.count(BLOCK_BEGIN) != 1 or html.count(CSS_BEGIN) != 1:
        raise SystemExit("[ERREUR] le bloc de la saisie d'un point n'est pas en un seul exemplaire dans le livrable")
    if '@@POINT_ENTRY_' in html:
        raise SystemExit("[ERREUR] un emplacement de la saisie d'un point (@@POINT_ENTRY_…) est resté dans le livrable")
    print("[OK] bloc de la saisie d'un point inséré tel quel, empreinte %s" % fingerprint())


if __name__ == '__main__':
    print(f"[OK] bloc de la saisie d'un point : script {len(build_block())} caractères, feuille {len(build_css())}, empreinte {fingerprint()}")
