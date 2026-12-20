#!/usr/bin/env python3
"""Bloc « SAISIE D'UN POINT » : ce que le Route Planner et le Datacard Generator ont de commun quand on tape la position d'un point, écrit une fois
et injecté tel quel dans les deux outils.

Deux textes, identiques à l'octet dans les deux dist/ :
  build_css()   — la feuille : la ligne Position d'un point ou d'une référence (.pt-pos), la ligne d'heure d'un point (.pt-tm et le cadenas .tm-lock) et le pied des listes (.pts-add), aux paliers de la ligne de point ; rien d'autre
  build_block() — le script : peLegPos, peDistText, pePosHtml, peTimeHtml et peLockGuard

Le bloc ne dépend que de gridDest (projection_block.py, qui appelle legDest), de readNum et de esc de l'outil et des variables de thème communes.

peLegPos(theatre, base, cur, field, capText, distText, decl, nm) : le point { lat, lon } où mène un Cap ou une Distance saisis, ou null.
  base  le point dont on part ; cur { brg, km } le cap grille et la distance actuels de la branche, ou null ; field 'course' ou 'distance' (le champ qui vient d'être saisi)
  capText, distText  les deux textes (celui du champ saisi, et l'autre champ) ; decl la déclinaison au point base (degrés, + vers l'Est), null en cap vrai ; nm vrai : la distance saisie est en NM
  La règle est celle de dgPosByLeg du Datacard Generator : un Cap (0 à 360) garde la distance actuelle (ou prend la distance saisie sans cur), une Distance (> 0) garde le cap actuel (ou prend le cap saisi sans cur) ;
  le cap saisi est un cap magnétique quand decl n'est pas nul : il devient un cap grille ((cap + decl) % 360). Une valeur illisible ou hors bornes rend null.
peDistText(km, nm, lang) : la distance sans unité, une décimale sous 100 et entière au-delà, virgule en français ('fr').
pePosHtml(o) : le HTML de la ligne Position d'un point ou d'une référence (le gabarit du Route Planner). o : i (le rang, écrit en data-i ; absent : aucun data-i), first (Cap et Dist. grisés, vides, avec un tiret en exemple),
  nul (une branche nulle : Cap et Dist. vides, actifs, avec un tiret), ro (les trois champs en lecture seule), coord { value, title, label, ph (un exemple, facultatif) }, cap { value, label }, dist { value, label },
  capWord, distWord (les deux mots) et attr(k) (k : 'coord', 'cap' ou 'dist') : les attributs propres à l'outil de chaque champ (le Route Planner : data-pk="…").
peTimeHtml(o) : le HTML de la ligne d'heure d'un point (le gabarit du Route Planner) : le mot de l'heure, le champ, le cadenas, le mot du libellé horaire, puis le rôle (Décollage, RTB) ou le champ du libellé.
  o : i (écrit en data-i ; absent : aucun data-i), word (le mot de l'heure), time { value, cls (' typed red amb'), ph, title, label, attr (les attributs propres à l'outil) }, lockHtml (le bouton, rendu par l'outil),
  lblWord (le mot du libellé horaire), puis role { text, title } (un rôle figé) ou label { value, ph, title, label, attr, max (maxlength), ro (lecture seule, facultatif) }.
peLockGuard(root, isTimeInput) : sur root, un cadenas de ligne d'heure (.pt-tm .tm-lock) ne prend pas le focus d'un champ d'heure ouvert (isTimeInput(élément actif) vrai) : sa saisie se valide à son geste, jamais avant.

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
  .pt-pos > input.in:first-of-type { grid-column: 2 / -1; grid-row: 1; }       /* les coordonnées : le premier champ de la ligne */
}
@media (pointer: coarse) and (min-width: 520.02px) { .pt-pos { grid-template-columns: 44px minmax(0, 1fr) auto 46px auto 54px; } }
@media (pointer: coarse) { .pt-pos input.in { min-height: 44px; } }
@media (pointer: coarse) and (max-width: 759px) { .pt-pos input.in { font-size: 16px; } }
/* la ligne d'heure sous un point : la cellule du n° (vide), l'heure, son cadenas, le mot du libellé horaire, puis le rôle ou le libellé ; mêmes paliers que la ligne Position (44 px sous 520 px et au doigt) */
.pt-tm { display: grid; grid-template-columns: 30px auto minmax(0, 96px) 34px auto minmax(0, 1fr); gap: 6px; align-items: center; padding-bottom: 10px; border-bottom: 1px solid color-mix(in srgb, var(--amber) 22%, transparent); }
.pt-tm .pt-tm-n { align-self: stretch; }
.pt-tm .pt-tm-w { font-size: 10px; letter-spacing: 1.2px; color: var(--khaki-light); text-transform: uppercase; white-space: nowrap; }
.pt-tm input.in.pt-t { padding: 8px 6px; min-width: 0; width: 100%; box-sizing: border-box; font-family: var(--f-mono); }
.pt-tm input.in.pt-t.typed { font-weight: 700; }
.pt-tm input.in.pt-t.red { color: var(--mp-sig-red); border-color: var(--mp-sig-red); }
.pt-tm input.in.pt-t.amb { color: var(--mp-sig-orange); border-color: var(--mp-sig-orange); }
.pt-tm .tm-lock { width: 34px; height: 34px; color: var(--khaki-light); border-color: var(--khaki); }
.pt-tm input.in.pt-tl { min-width: 0; width: 100%; box-sizing: border-box; padding: 8px 6px; }
.pt-tm .pt-role { display: flex; align-items: center; justify-content: center; box-sizing: border-box; min-width: 0; width: 100%; min-height: 40px; padding: 0 4px; border: 1px dashed currentColor; color: var(--khaki-light); font-size: 12px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; white-space: nowrap; cursor: default; }
/* le cadenas d'une heure (un point, ou une ligne du tableau de la Navigation) */
.tm-lock:focus-visible { outline: 2px solid var(--amber); outline-offset: 1px; }
.tm-lock { box-sizing: border-box; display: inline-flex; align-items: center; justify-content: center; flex: none; width: 28px; height: 28px; padding: 0; color: #1f1c16; background: transparent; border: 1px solid #463f30; border-radius: 0; cursor: pointer; }
.tm-lock .tm-ico { width: 16px; height: 16px; }
.tm-lock[aria-pressed="true"] { color: #f0e8d6; background: #1f1c16; }
.tm-lock:disabled { opacity: .4; cursor: default; }
@media (pointer: coarse) { .tm-lock { width: 44px; height: 44px; } }
@media (pointer: coarse) and (max-width: 759px) { .pt-tm input.in { font-size: 16px; } }
@media (max-width: 519.98px) { .pt-tm { grid-template-columns: 44px auto minmax(0, 96px) 34px auto minmax(0, 1fr); gap: 4px; } }
@media (pointer: coarse) and (min-width: 520.02px) { .pt-tm { grid-template-columns: 44px auto minmax(0, 96px) 44px auto minmax(0, 1fr); } }
@media (pointer: coarse) and (max-width: 519.98px) { .pt-tm { grid-template-columns: 44px auto minmax(0, 96px) 44px auto minmax(0, 1fr); } }
@media (pointer: coarse) { .pt-tm .tm-lock { width: 44px; height: 44px; } .pt-tm input.in, .pt-tm .pt-role { min-height: 44px; } }
/* sous 519,98 px le mot du libellé horaire tient sur deux lignes */
@media (max-width: 519.98px) { .pt-tm .pt-tm-w.pt-tm-2l { white-space: normal; line-height: 1.15; max-width: 9ch; } .pt-tm .pt-role { padding: 0 1px; letter-spacing: 0; } }       /* le mot plus large rend la colonne du rôle plus étroite : Décollage garde sa place */
@media (max-width: 379.98px) { .pt-tm .pt-role { font-size: 10px; } .pt-tm .pt-tm-w.pt-tm-2l { max-width: 7ch; } }       /* les téléphones les plus étroits (360 px) */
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

/* La ligne Position d'un point (ou d'une référence) : voir l'en-tête de point_entry_block.py */
function pePosHtml(o) {
  const at = k => o.attr ? ' ' + o.attr(k) : '', rd = o.ro ? ' readonly' : '';
  const num = (k, f) => '<input class="in" type="text" inputmode="decimal" autocomplete="off" spellcheck="false"' + at(k) + ' aria-label="' + esc(f.label) + '" title="' + esc(f.label) + '"' +
    (o.first ? ' value="" disabled tabindex="-1" placeholder="\u2014"' : ' value="' + esc(o.nul ? '' : f.value) + '"' + (o.nul ? ' placeholder="\u2014"' : '') + rd) + '>';
  return '<div class="pt-pos"' + (o.i != null ? ' data-i="' + o.i + '"' : '') + '><span class="pt-tm-n" aria-hidden="true"></span>' +
    '<input class="in" type="text" inputmode="text" autocomplete="off" autocapitalize="off" spellcheck="false"' + at('coord') + ' value="' + esc(o.coord.value) + '"' + (o.coord.ph != null ? ' placeholder="' + esc(o.coord.ph) + '"' : '') + ' title="' + esc(o.coord.title) + '" aria-label="' + esc(o.coord.label) + '"' + rd + '>' +
    '<span class="pt-tm-w">' + esc(o.capWord) + '</span>' + num('cap', o.cap) +
    '<span class="pt-tm-w">' + esc(o.distWord) + '</span>' + num('dist', o.dist) + '</div>';
}
/* La ligne d'heure d'un point : voir l'en-tête de point_entry_block.py */
function peTimeHtml(o) {
  const f = o.time, l = o.label;
  return '<div class="pt-tm"' + (o.i != null ? ' data-i="' + o.i + '"' : '') + '><span class="pt-tm-n" aria-hidden="true"></span><span class="pt-tm-w">' + esc(o.word) + '</span>' +
    '<input class="in pt-t' + f.cls + '" type="text" autocomplete="off" spellcheck="false" ' + f.attr + ' value="' + esc(f.value) + '" placeholder="' + esc(f.ph) + '" title="' + esc(f.title) + '" aria-label="' + esc(f.label) + '">' +
    o.lockHtml +
    '<span class="pt-tm-w pt-tm-2l">' + esc(o.lblWord) + '</span>' +
    (o.role ? '<span class="pt-role" title="' + esc(o.role.title) + '">' + esc(o.role.text) + '</span>'
      : '<input class="in pt-tl" type="text" maxlength="' + l.max + '" autocomplete="off" spellcheck="false" list="tl-sugg" ' + l.attr + ' value="' + esc(l.value) + '" placeholder="' + esc(l.ph) + '" title="' + esc(l.title) + '" aria-label="' + esc(l.label) + '"' + (l.ro ? ' readonly' : '') + '>') + '</div>';
}
/* Le cadenas d'une ligne d'heure ne prend pas le focus du champ d'heure ouvert : la saisie se valide à son geste (l'outil l'écrit dans son clic, avant de basculer le cadenas) */
function peLockGuard(root, isTimeInput) {
  root.addEventListener('pointerdown', ev => { if (ev.target.closest && ev.target.closest('.pt-tm .tm-lock') && document.activeElement && isTimeInput(document.activeElement)) ev.preventDefault(); });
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
