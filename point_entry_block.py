#!/usr/bin/env python3
"""Bloc « SAISIE D'UN POINT » : ce que le Route Planner et le Datacard Generator ont de commun quand on saisit un point d'une route (sa rangée, sa position, son heure), écrit une fois
et injecté tel quel dans les deux outils.

Deux textes, identiques à l'octet dans les deux dist/ :
  build_css()   — la feuille : la rangée d'un point et son en-tête (.pt-head, .pt-row, .pt-num, .pt-del, le champ de la vitesse et son cadenas .gs-*, le bloc d'un point .pt-blk), la ligne Position d'un point ou d'une référence (.pt-pos),
                  la ligne d'heure d'un point (.pt-tm et le cadenas .tm-lock) et le pied des listes (.pts-add), aux paliers de la ligne de point ; rien d'autre
  build_block() — le script : peHeadHtml, peRowHtml, peGsLockNone, peGsLockHtml, peGsInfo, peLegPos, peDistText, pePosHtml, peTimeHtml et peLockGuard (des fonctions sans état : chaque outil garde son branchement)

Le bloc ne dépend que de gridDest (projection_block.py, qui appelle legDest), de readNum et de esc de l'outil et des variables de thème communes.

peHeadHtml(o) : l'en-tête des colonnes d'un point ; o : no, name, alt, spd, ref (les cinq intitulés ; la sixième colonne, celle de ×, n'en a pas).
peRowHtml(o) : la rangée N° / Nom / Alt. / Vit. / Réf. / × (le gabarit du Route Planner). o : i (le rang, écrit en data-i), sel (rangée sélectionnée), num { attr } (avec attr, un bouton ; sans, le numéro seul, sans geste),
  name { value, attr }, alt { value, attr }, gs { label, none (le texte du champ grisé) } et, quand la vitesse se saisit, field { cls, value, ph, title, attr, lockHtml } ; ref { value ('AGL' ou 'MSL'), agl, msl, label, attr, none }
  (avec none, un champ grisé qui montre ce texte, à la place de la liste) ; del { attr, label, off }. Chaque attr porte les attributs propres à l'outil (data-act, data-path…), sans espace en tête.
peGsLockNone(p, gsDef) : rien à verrouiller (ni vitesse propre au point ni vitesse par défaut). peGsLockHtml(o) : le cadenas de vitesse, o : lock, none, label, svg (le dessin du cadenas, rendu par l'outil).
peGsInfo(p, lg, o) : ce que le champ Vit. de la branche qui arrive au point p montre ({ value, cls, ph, title }) ; lg la branche (rtmCompute), o : gsDef (la vitesse par défaut, km/h), disp(km/h) (l'entier de l'unité affichée),
  defTip, autoTip, errTip() (le message d'une branche en erreur).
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
/* la rangée d'un point : N°, Nom, Alt., Vit., Réf., ×, sous son en-tête (point_entry_block.py ; la rangée .pt-row sans .pts est aussi celle d'un point de référence du Route Planner) */
.pt-row { display: grid; grid-template-columns: 30px 1fr 84px 76px 34px; gap: 6px; align-items: center; margin-bottom: 6px; }
.pt-row.sel .pt-num { background: var(--amber-dark); color: var(--paper-light); }
.pt-num { font-family: var(--f-stencil); font-weight: 700; color: var(--paper); border: 1px solid var(--khaki); height: 40px; background: transparent; padding: 0;
  display: flex; align-items: center; justify-content: center; font-size: 13px; cursor: pointer; }
.pt-del { height: 40px; border: 1px solid var(--khaki); background: transparent; color: var(--mp-text-2); cursor: pointer; font-size: 16px; padding: 0; }
.pt-del:hover, .pt-del:focus-visible { border-color: var(--red-faded); color: var(--paper-light); background: var(--rust); }
.pt-head { display: grid; grid-template-columns: 30px 1fr 84px 76px 34px; gap: 6px; margin-bottom: 4px; }
.pt-head[hidden] { display: none; }
.pt-head span { font-family: var(--f-ui); font-weight: 500; font-size: 13px; letter-spacing: .02em; color: var(--mp-text-2); min-width: 0; }
body[data-theme^="cartes-"] .pt-head span { letter-spacing: 0; }       /* B612 est plus large : « VIT. KM/H » tient sur une ligne de sa colonne */
.pt-row.pts, .pt-head.pts { grid-template-columns: 30px minmax(0, 1fr) 58px 62px 66px 34px; column-gap: 4px; }
.pt-row.pts input.in[data-k="alt"], .pt-row.pts input.in[data-k="gs"] { padding: 8px 5px 8px 7px; }
.pt-row.pts input.in[data-k="name"] { padding-left: 4px; padding-right: 4px; }       /* un nom de onze caractères tient dans sa case, sous chaque thème */
/* le cadenas de vitesse : dans le champ, à droite (ni colonne ni largeur de plus) */
.gs-wrap { position: relative; display: block; min-width: 0; }
.gs-wrap > input.in { width: 100%; box-sizing: border-box; }
.pt-row.pts .gs-wrap > input.in[data-k="gs"] { padding-left: 3px; padding-right: 22px; }
.gs-lock { position: absolute; right: 0; top: 0; bottom: 0; width: 20px; min-width: 0; min-height: 0; padding: 0; display: flex; align-items: center; justify-content: center; color: var(--mp-field-hint); opacity: .65; background: transparent; border: 0; border-radius: 0; cursor: pointer; }
.gs-lock.on { opacity: 1; color: var(--mp-field-fg); }
.pt-row.pts input.in.gs-own { font-weight: 700; }       /* une vitesse saisie : en gras ; la vitesse par défaut (gs-dflt) est au poids normal */
.pt-row.pts input.in.gs-auto { font-style: italic; color: var(--mp-sig-orange); }       /* une vitesse déduite des deux heures : en italique ambre, sans fond */
.pt-row.pts input.in.gs-err { color: var(--mp-sig-red); border-color: var(--mp-sig-red); }       /* une branche sans vitesse dont un point n'a pas d'heure : contour et texte rouges, le fond du champ ne change pas */
/* la vitesse par défaut, en tête du tableau des points */
.gs-def-row { display: flex; align-items: center; gap: 8px; margin: 0 0 10px; }
.gs-def-row .lbl { margin: 0; white-space: nowrap; }
.gs-def-row .in { width: 84px; flex: none; }
.gs-def-u { font-size: 12px; color: var(--mp-text-2); white-space: nowrap; }
/* un point et sa ligne d'heure forment un bloc */
.pt-blk { margin-bottom: 10px; }
.pt-blk > .pt-row { margin-bottom: 6px; }
.pt-blk:last-child .pt-tm { border-bottom: 0; padding-bottom: 0; }
.pt-blk.sel .pt-tm-n { background: var(--amber-dark); }
.gs-lock .tm-ico { width: 13px; height: 13px; }
.gs-lock:focus-visible { outline: 2px solid var(--amber); outline-offset: -2px; opacity: 1; }
@media (max-width: 479.98px) {
  .pt-row .in.tbm-trigger { padding: 8px 18px 8px 6px; font-size: 12px; background-position: right 5px center; }
  .pt-row.pts .in.tbm-trigger { padding: 8px 14px 8px 5px; background-position: right 4px center; }
  .pt-row, .pt-head { grid-template-columns: 28px 1fr 62px 80px 30px; gap: 4px; }
  .pt-row.pts, .pt-head.pts { grid-template-columns: 28px minmax(0, 1fr) 62px 54px 64px 30px; }
  .pt-row.pts select.in { padding: 8px 14px 8px 5px; background-position: right 4px center; }
  .pt-row select.in { padding: 8px 18px 8px 6px; font-size: 12px; background-position: right 5px center; }
}
/* sous 480 px la ligne de point (.pt-row.pts et son en-tête seulement) passe sur deux lignes : le nom en haut, entre le n° et ✕ ; dessous l'altitude, la vitesse et la référence en trois colonnes égales (au doigt : 1, 1,5 et 1, plus bas) ;
   le n° et ✕ font 44 px de large et prennent les deux lignes ; un filet pointillé sépare deux points. La ligne des points de référence ne change pas. */
@media (max-width: 479.98px) {
  .pt-row.pts, .pt-head.pts { grid-template-columns: 44px repeat(3, minmax(0, 1fr)) 44px; gap: 4px; }
  .pt-row.pts > .pt-num { grid-column: 1; grid-row: 1 / span 2; height: auto; align-self: stretch; }
  .pt-row.pts > .pt-del { grid-column: 5; grid-row: 1 / span 2; height: auto; align-self: stretch; }
  .pt-row.pts > input[data-k="name"] { grid-column: 2 / span 3; grid-row: 1; }
  .pt-row.pts > input[data-k="alt"] { grid-column: 2; grid-row: 2; }
  .pt-row.pts > input[data-k="gs"], .pt-row.pts > .gs-wrap { grid-column: 3; grid-row: 2; }
  .pt-row.pts > .tbm-trigger { grid-column: 4; grid-row: 2; }
  .pt-blk + .pt-blk > .pt-head.pts { border-top: 1px dashed var(--khaki); padding-top: 6px; }       /* chaque point est dans un bloc, l'en-tête des colonnes en tête : le filet pointillé qui sépare deux points s'y pose (et non sur la rangée), au lieu du filet plein de la ligne d'heure */
  .pt-blk .pt-tm { border-bottom: 0; padding-bottom: 0; }
  .pt-head.pts > :nth-child(1) { grid-column: 1; grid-row: 1; }
  .pt-head.pts > :nth-child(2) { grid-column: 2 / span 3; grid-row: 1; }
  .pt-head.pts > :nth-child(3) { grid-column: 2; grid-row: 2; }
  .pt-head.pts > :nth-child(4) { grid-column: 3; grid-row: 2; }
  .pt-head.pts > :nth-child(5) { grid-column: 4; grid-row: 2; }
  .pt-head.pts > :nth-child(6) { grid-column: 5; grid-row: 1; }
}
/* sous 480 px la ligne de point passe sur deux lignes : au doigt, le texte de ses champs et de sa liste est à 16 px (la page ne zoome plus pendant la saisie) ; la ligne des points de référence garde le sien */
@media (pointer: coarse) and (max-width: 479.98px) {
  .pt-row.pts .in { font-size: 16px !important; }
  .pt-row.pts select.in, .pt-row.pts .in.tbm-trigger { font-size: 16px !important; }
}
@media (pointer: coarse) {
  .pt-num, .pt-del { min-width: 0; }
  :is(.pt-row, .pt-head):not(.pts) { grid-template-columns: 44px minmax(0, 1fr) 58px 66px 44px; gap: 4px; }       /* la ligne d'une référence : n° et ✕ de 44 × 44 */
  .pt-row:not(.pts) > :is(.pt-num, .pt-del) { min-width: 44px; height: 44px; }
  .gs-lock { width: 24px; }                                         /* à partir de 1 024 px, le cadenas de vitesse : 24 de large sur toute la hauteur du champ (44) ; la colonne de saisie est trop étroite pour plus */
  .pt-row.pts .gs-wrap > input.in[data-k="gs"] { padding-left: 3px; padding-right: 23px; }
}
/* sous 480 px au doigt : la colonne de la vitesse est la plus large ; le cadenas fait 44 px au plus et laisse le centre du champ libre de 3 px */
@media (pointer: coarse) and (max-width: 479.98px) {
  .pt-row.pts, .pt-head.pts { grid-template-columns: 44px minmax(0, 1fr) minmax(0, 1.5fr) minmax(0, 1fr) 44px; }
  .gs-lock { width: min(44px, calc(50% - 3px)); }
  .pt-row.pts .gs-wrap > input.in[data-k="gs"] { padding-left: 3px; padding-right: min(44px, calc(50% - 3px)); }
  .pt-row.pts input.in[data-k="alt"] { padding-left: 3px; padding-right: 3px; }       /* cinq chiffres (une altitude en pieds) à 360 px */
}
/* la ligne de point d'une seule rangée (à partir de 480 px) : n° et ✕ d'au moins 44 × 44 px, les colonnes ALT. et RÉF. inchangées, le nom prend le reste */
@media (pointer: coarse) and (min-width: 480px) {
  .pt-row.pts, .pt-head.pts { grid-template-columns: 44px minmax(0, 1fr) 58px 62px 66px 44px; }
  .pt-row.pts > .pt-num, .pt-row.pts > .pt-del { min-width: 44px; height: 44px; }
}
/* de 480 à 1 023,98 px : la colonne VIT. passe à 96 px pour un cadenas de 44 */
@media (pointer: coarse) and (min-width: 480px) and (max-width: 1023.98px) {
  .pt-row.pts, .pt-head.pts { grid-template-columns: 44px minmax(0, 1fr) 58px 96px 66px 44px; }
  .gs-lock { width: 44px; }
  .pt-row.pts .gs-wrap > input.in[data-k="gs"] { padding-right: 44px; }
}
/* de 480 à 719 px les champs de la ligne de point gardent la taille de texte de la base : les 16 px de la suite n'y tiendraient pas à côté des colonnes fixes (un nom serait coupé) ; sous 480 px la ligne est sur deux lignes (plus haut) */
@media (pointer: coarse) and (max-width: 719.98px) {
  .pt-row .in { font-size: 13px !important; }
  .pt-row select.in, .pt-row .in.tbm-trigger { font-size: 12px !important; }
}
/* la ligne Position sous un point ou une référence (point_entry_block.py) : la cellule du n° (vide, elle se colore avec la sélection), les coordonnées, puis Cap et Dist. depuis le point d'avant.
   À partir de 480 px une seule ligne ; sous 480 px (le palier de la ligne de point) les coordonnées prennent toute la ligne, Cap et Dist. dessous. La première colonne suit celle de la ligne d'heure (.pt-tm). */
.pt-pos { display: grid; grid-template-columns: 30px minmax(0, 1fr) auto 46px auto 54px; gap: 5px; align-items: center; margin: 0 0 6px; }
.pt-pos .pt-tm-n { align-self: stretch; }
.pt-pos .pt-tm-w { font-family: var(--f-ui); font-weight: 500; font-size: 13px; letter-spacing: .02em; color: var(--mp-text-2); white-space: nowrap; }
.pt-pos input.in { min-width: 0; width: 100%; box-sizing: border-box; padding: 8px 6px; font-family: var(--f-mono); font-size: 12px; }
.pt-pos input.in:disabled { opacity: .45; }
@media (max-width: 479.98px) {
  .pt-pos { grid-template-columns: 44px auto minmax(0, 1fr) auto minmax(0, 1fr); }
  .pt-pos .pt-tm-n { grid-column: 1; grid-row: 1 / span 2; }
  .pt-pos > input.in:first-of-type { grid-column: 2 / -1; grid-row: 1; }       /* les coordonnées : le premier champ de la ligne */
}
@media (pointer: coarse) and (min-width: 480px) { .pt-pos { grid-template-columns: 44px minmax(0, 1fr) auto 46px auto 54px; } }
@media (pointer: coarse) { .pt-pos input.in { min-height: 44px; } }
@media (pointer: coarse) and (max-width: 719.98px) { .pt-pos input.in { font-size: 16px; } }
/* la ligne d'heure sous un point : la cellule du n° (vide), l'heure, son cadenas, le mot du libellé horaire, puis le rôle ou le libellé ; mêmes paliers que la ligne Position (44 px sous 480 px et au doigt) */
.pt-tm { display: grid; grid-template-columns: 30px auto minmax(0, 96px) 34px auto minmax(0, 1fr); gap: 6px; align-items: center; padding-bottom: 10px; border-bottom: 1px solid color-mix(in srgb, var(--amber) 22%, transparent); }
.pt-tm .pt-tm-n { align-self: stretch; }
.pt-tm .pt-tm-w { font-family: var(--f-ui); font-weight: 500; font-size: 13px; letter-spacing: .02em; color: var(--mp-text-2); white-space: nowrap; }
.pt-tm input.in.pt-t { padding: 8px 6px; min-width: 0; width: 100%; box-sizing: border-box; font-family: var(--f-mono); }
.pt-tm input.in.pt-t.typed { font-weight: 700; }
.pt-tm input.in.pt-t.red { color: var(--mp-sig-red); border-color: var(--mp-sig-red); }
.pt-tm input.in.pt-t.amb { color: var(--mp-sig-orange); border-color: var(--mp-sig-orange); }
.pt-tm .tm-lock { width: 34px; height: 34px; color: var(--mp-text-2); border-color: var(--khaki); }
.pt-tm input.in.pt-tl { min-width: 0; width: 100%; box-sizing: border-box; padding: 8px 6px; }
.pt-tm .pt-role { display: flex; align-items: center; justify-content: center; box-sizing: border-box; min-width: 0; width: 100%; min-height: 40px; padding: 0 4px; border: 1px dashed currentColor; color: var(--mp-text-2); font-size: 12px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; white-space: nowrap; cursor: default; }
/* le cadenas d'une heure (un point, ou une ligne du tableau de la Navigation) */
.tm-lock:focus-visible { outline: 2px solid var(--amber); outline-offset: 1px; }
.tm-lock { box-sizing: border-box; display: inline-flex; align-items: center; justify-content: center; flex: none; width: 28px; height: 28px; padding: 0; color: #1f1c16; background: transparent; border: 1px solid #463f30; border-radius: 0; cursor: pointer; }
.tm-lock .tm-ico { width: 16px; height: 16px; }
.tm-lock[aria-pressed="true"] { color: #f0e8d6; background: #1f1c16; }
.tm-lock:disabled { opacity: .4; cursor: default; }
@media (pointer: coarse) { .tm-lock { width: 44px; height: 44px; } }
@media (pointer: coarse) and (max-width: 719.98px) { .pt-tm input.in { font-size: 16px; } }
/* sous 480 px la ligne d'heure tient sur deux rangées (comme la ligne Position) : Heure, champ, cadenas ; dessous, le mot du libellé horaire sur une ligne et son champ (ou le rôle) sur toute la largeur restante */
@media (max-width: 479.98px) { .pt-tm { grid-template-columns: 44px auto minmax(0, 1fr) auto; gap: 4px; } .pt-tm .pt-tm-n { grid-column: 1; grid-row: 1 / span 2; } .pt-tm > .pt-tm-w:not(.pt-tm-2l) { grid-column: 2; grid-row: 1; } .pt-tm > input.pt-t { grid-column: 3; grid-row: 1; } .pt-tm > .tm-lock { grid-column: 4; grid-row: 1; } .pt-tm > .pt-tm-2l { grid-column: 2; grid-row: 2; white-space: nowrap; } .pt-tm > .pt-tl, .pt-tm > .pt-role { grid-column: 3 / span 2; grid-row: 2; } }
@media (pointer: coarse) and (min-width: 480px) { .pt-tm { grid-template-columns: 44px auto minmax(0, 96px) 44px auto minmax(0, 1fr); } }
@media (pointer: coarse) { .pt-tm .tm-lock { width: 44px; height: 44px; } .pt-tm input.in, .pt-tm .pt-role { min-height: 44px; } }
/* le pied d'une liste : « + Point » sous les points, « + Réf. » sous les références */
.pts-add { display: flex; margin: 6px 0 10px; }
.pts-add .tb-btn { flex: 1; }
"""

_JS = r"""
/* L'en-tête des colonnes d'un point, et sa rangée : voir l'en-tête de point_entry_block.py */
function peAttr(a) { return a ? ' ' + a : ''; }
function peHeadHtml(o) {
  return '<div class="pt-head pts"><span>' + esc(o.no) + '</span><span>' + esc(o.name) + '</span><span>' + esc(o.alt) + '</span><span>' +
    esc(o.spd) + '</span><span>' + esc(o.ref) + '</span><span></span></div>';
}
function peRowHtml(o) {
  const g = o.gs, f = g.field, r = o.ref, d = o.del;
  const grey = (k, label, text) => '<input class="in" data-k="' + k + '" type="text" disabled tabindex="-1" aria-label="' + esc(label) + '" value="' + esc(text) + '">';
  return '<div class="pt-row pts' + (o.sel ? ' sel' : '') + '" data-i="' + o.i + '">' +
    (o.num.attr ? '<button type="button" class="pt-num" ' + o.num.attr + '>' + o.i + '</button>' : '<span class="pt-num">' + o.i + '</span>') +
    '<input class="in" data-k="name" type="text" autocomplete="off" spellcheck="false"' + peAttr(o.name.attr) + ' value="' + esc(o.name.value) + '">' +
    '<input class="in" data-k="alt" type="text" inputmode="numeric" autocomplete="off"' + peAttr(o.alt.attr) + ' value="' + esc(o.alt.value) + '">' +
    (!f ? grey('gs', g.label, g.none)
      : f.free ? '<input class="in" data-k="gs" type="text" inputmode="numeric" autocomplete="off"' + peAttr(f.attr) + ' aria-label="' + esc(g.label) + '" value="' + esc(f.value) + '">'
      : '<span class="gs-wrap"><input class="in' + f.cls + '" data-k="gs" type="text" inputmode="numeric" autocomplete="off"' + peAttr(f.attr) + ' aria-label="' + esc(g.label) + '" value="' + esc(f.value) + '" placeholder="' + esc(f.ph) + '" title="' + esc(f.title) + '">' + f.lockHtml + '</span>') +
    (r.none != null ? grey('altRef', r.label, r.none)
      : '<select class="in" data-k="altRef"' + peAttr(r.attr) + '><option value="AGL"' + (r.value === 'AGL' ? ' selected' : '') + '>' + esc(r.agl) + '</option>' +
        '<option value="MSL"' + (r.value === 'MSL' ? ' selected' : '') + '>' + esc(r.msl) + '</option></select>') +
    '<button type="button" class="pt-del" ' + d.attr + ' title="' + esc(d.label) + '" aria-label="' + esc(d.label) + '"' + (d.off ? ' disabled' : '') + '>×</button></div>';
}
/* La vitesse de la branche qui arrive à un point et son cadenas : voir l'en-tête de point_entry_block.py */
function peGsLockNone(p, gsDef) { return p.gsLock !== true && !(gsDef > 0) && !(typeof p.gs === 'number' && p.gs > 0); }      /* rien à verrouiller : ni vitesse propre ni vitesse par défaut (une vitesse déduite est écrite dans le point : son cadenas reste actif) */
function peGsLockHtml(o) {
  const lbl = esc(o.label);
  return '<button type="button" class="gs-lock' + (o.lock ? ' on' : '') + '" data-act="gslock"' + (o.none ? ' disabled' : '') + ' aria-label="' + lbl + '" title="' + lbl + '">' + o.svg + '</button>';
}
/* Ce que le champ VIT. montre : sa valeur, sa classe (une seule : gs-dflt la vitesse par défaut, poids normal ; gs-own une vitesse saisie, en gras ; gs-auto une vitesse déduite des deux heures, en italique ambre ;
   gs-err une branche en erreur, contour et texte rouges), son exemple et son infobulle */
function peGsInfo(p, lg, o) {
  const r = { value: '', cls: '', ph: '', title: o.defTip };
  const own = typeof p.gs === 'number' && isFinite(p.gs) && p.gs > 0 && p.gsAuto !== true;
  if (lg && lg.err) { r.cls = ' gs-err'; r.ph = '\u2014'; r.title = o.errTip() || r.title; }
  else if (lg && lg.auto) { r.cls = ' gs-auto'; r.title = o.autoTip; r.value = String(o.disp(p.gsAuto === true && typeof p.gs === 'number' ? p.gs : lg.v)); }
  else if (own) { r.cls = ' gs-own'; r.value = String(o.disp(p.gs)); }
  else if (o.gsDef > 0) { r.cls = ' gs-dflt'; r.value = String(o.disp(o.gsDef)); }
  return r;
}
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
