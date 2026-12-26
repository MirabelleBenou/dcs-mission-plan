#!/usr/bin/env python3
"""Bloc « INTERFACE COMMUNE » : la fenêtre de suite, la confirmation, le geste « Remplacer », les notes, la couleur d'avertissement,
le repli et l'export en une fenêtre, écrits une fois et injectés tels quels dans les six modules qui ont une interface à fenêtres
(HQ, Route Planner, Briefing Generator, Datacard Generator, Flight Configurator, Recon Station).

Quatre textes, identiques à l'octet dans les six dist/ (les deux derniers, la liste au thème de l'interface, y sont posés à la place où chaque module avait sa copie, @@TBM_CSS@@ et @@TBM_JS@@) :
  build_css()   — la feuille : --mp-warn, .ui-modal / .ui-panel (la fenêtre de suite), .ui-btn, .ui-note / .ui-avert / .ui-bandeau,
                  .ui-fold-head / .ui-sum (le repli) et .ui-foldic (l'icône « Tout replier » de chaque en-tête), .ui-seg (boutons segmentés), les champs de la fenêtre d'export
  build_block() — le script : askConfirm, replaceWithRestore, le piège du focus et Échap des fenêtres, l'état du repli (uiFold*) et l'icône « Tout replier » (uiFoldAll),
                  la fenêtre d'export (uiExport*)
  build_tbm_css() / build_tbm_block() — le composant des listes déroulantes au thème de l'interface (tbm* : le bouton qui remplace le <select> masqué, le panneau, la liste,
                  la recherche, le clavier, le placement au-dessus du clavier de l'écran) : une seule copie pour HQ, Route Planner, Briefing Generator, Datacard Generator,
                  Flight Configurator et Recon Station ; ce qui diffère d'un module à l'autre se règle par TBM.cfg (voir l'en-tête du script)

Le bloc ne dépend que des variables de thème communes (--olive-dark, --amber, --khaki, --khaki-light, --paper, --green-radar,
--f-stencil, --f-ui, --f-typewriter), de t() du module (clés ui.cancel, ui.close, ui.restore, ui.restore.refused, ui.foldall, ui.unfoldall, ui.fmt,
ui.pages, ui.fname, ui.export, ui.all, et f.search pour la recherche d'une liste) et de showToast() du bloc de messages (messages_block.py).

Les paliers de largeur de la suite, les mêmes dans les sept outils et à l'accueil (hors @container, @media print et conditions de hauteur) ; une règle de mise en page s'accroche à un palier, jamais à une largeur propre à un outil :
  appoint du petit téléphone  (max-width: 479.98px)   / (min-width: 480px)     compact  (max-width: 719.98px)    / (min-width: 720px)
  large, les deux colonnes    (max-width: 1023.98px)  / (min-width: 1024px)    grand écran  (max-width: 1599.98px)  / (min-width: 1600px)

askConfirm({ title, text, verb, danger, cancel } : cancel, facultatif, est le libellé du bouton de renoncement (« Annuler » par défaut).

Usage (par les builds) : from ui_block import build_block, build_css, fingerprint
"""
import hashlib
import re

BLOCK_BEGIN = '/* ===== INTERFACE COMMUNE (fenêtre, confirmation, repli, notes) ===== */'
BLOCK_END = '/* ===== FIN DE L\'INTERFACE COMMUNE ===== */'
CSS_BEGIN = '/* ===== INTERFACE COMMUNE : feuille ===== */'
CSS_END = '/* ===== FIN DE LA FEUILLE DE L\'INTERFACE COMMUNE ===== */'
CHARTE_BEGIN = '/* ===== CHARTE v3 : feuille ===== */'
CHARTE_END = '/* ===== FIN DE LA FEUILLE DE LA CHARTE v3 ===== */'
TBM_BEGIN = '/* ===== LISTES AU THÈME DE L\'INTERFACE (tbm*) ===== */'
TBM_END = '/* ===== FIN DES LISTES AU THÈME DE L\'INTERFACE ===== */'
TBM_CSS_BEGIN = '/* ===== LISTES AU THÈME DE L\'INTERFACE : feuille ===== */'
TBM_CSS_END = '/* ===== FIN DE LA FEUILLE DES LISTES ===== */'

_BAR_CSS = r"""/* la barre qui manque de place se réduit dans un seul ordre, par la même règle « s'il tient » (uiBarFit, classes tb-st1 à tb-st7, cumulatives) : 1 le tampon de décor (et le tampon posé par le shell), 2 le numéro de version,
   3 le libellé d'une liste de la barre (« Théâtre »), 4 le texte d'Affichage (l'icône seule), 5 le texte des boutons (icônes seules), 6 les filets séparateurs partent et l'écart entre enfants passe de 8 à 4 px, 7 le titre long, qui passe au sigle court (titre et sous-titre masqués), 8 « ⋯ » et 9 les écarts serrés à 2 px (voir plus bas) ;
   aucun seuil de largeur propre à un outil, le Field Manual compris (il prend ce même texte : build_bar_css), ne retire plus rien de cela */
.toolbar.tb-fit, .toolbar.tb-fit * { transition: none !important; }
.toolbar.tb-st1 .tb-classif, .toolbar.tb-st1 .mp-wing-stamp { display: none; }
.toolbar.tb-st2 .tb-version { display: none; }
.toolbar.tb-st3 .tb-label { display: none; }
.toolbar.tb-st4 #btn-display > span, .toolbar.tb-st4 #btn-display > .dsp-chev { display: none; }
.toolbar.tb-st5 .tb-btn .tb-btn-label { display: none; }
.toolbar.tb-st5 .tb-btn { padding: 0 10px; width: auto; }
/* 6 les filets (.tb-sep, celui qui marque la fin du groupe des fichiers compris : « ⋯ » le lit toujours, par sa classe, non par son affichage) partent, et l'écart entre enfants vaut 4 px (column-gap ; les marges de ◄ et du ressort restent celles de l'état complet) ; les boutons gardent 44 px, la marge intérieure de la barre ne change pas */
.toolbar.tb-st6 .tb-sep, .toolbar.tb-st6 > .tb-sep.tb-files-end { display: none; }
.toolbar.tb-st6 { column-gap: 4px !important; --fade-gap: 4px; }       /* le fondu des outils (::before, ::after) annule son propre écart : il suit celui de la barre */
.toolbar.tb-st7 .tb-brand-main, .toolbar.tb-st7 .tb-brand-sub { display: none; }
.toolbar.tb-st7 .tb-brand-short { display: inline; }
/* 8 « ⋯ » : si, les sept étapes prises, la barre déborde encore, un bouton « ⋯ » paraît au bout droit et ce qui suit le groupe des fichiers et Affichage part dans son menu, le dernier d'abord (data-mp-off : masqué, rien d'autre ne change : id, écouteurs et état restent ceux de l'élément) ;
   8 tout espace entre enfants à 2 px (écarts, marge du ressort, marge de ◄) et la marge intérieure de la barre à 2 px, seulement si tout ce qui peut partir est parti et que la barre déborde encore. Tant que « ⋯ » est là et que tout tient, la barre ne défile pas et ne montre pas de fondu.
   La décision des étapes 8 et 9 se prend barre défilante, la marge de fin comprise, au sous-pixel ; « visible » (tb-nos) ne se pose qu'une fois la décision prise et que tout tient. */
.toolbar [data-mp-off] { display: none !important; }
.toolbar [data-mp-off][data-mp-anchor], .toolbar [data-mp-anchor] { display: inline-flex !important; position: fixed !important; visibility: hidden; pointer-events: none; }
/* à l'étape 9, tout espace entre deux enfants vaut 2 px : l'écart, la marge du ressort (celle, négative, du Route Planner comprise) et celle de ◄ posée par le shell ; la marge intérieure de la barre vaut 2 px de chaque côté */
.toolbar.tb-st9 { column-gap: 2px !important; padding-left: 2px !important; padding-right: 2px !important; }
.toolbar.tb-st9 > * { margin-left: 0 !important; margin-right: 0 !important; }
.toolbar.tb-st8 { overflow-x: auto; overflow-y: hidden; }
.toolbar.tb-st8.tb-nos { overflow: visible; }
.toolbar.tb-st8.tb-over { overflow-x: auto; overflow-y: hidden; }
.toolbar.tb-st8:not(.tb-over)::before, .toolbar.tb-st8:not(.tb-over)::after { display: none !important; }
.toolbar .tb-btn.tb-more-btn {
  box-sizing: border-box; flex: 0 0 44px; width: 44px !important; min-width: 44px !important; height: 44px !important; min-height: 44px !important;
  padding: 0 !important; margin-left: auto; display: inline-flex; align-items: center; justify-content: center;
  font-size: 24px; line-height: 1; letter-spacing: 0; text-transform: none;
}
.toolbar .tb-btn.tb-more-btn[aria-expanded="true"] { border-color: var(--amber) !important; color: var(--amber); }
.tbm-panel.tb-more-panel { right: auto; }
.tb-more-panel .tbm-opt { gap: 12px; padding: 0 16px 0 14px; }
.tb-more-panel .tbm-txt { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
.tb-more-ic { flex: none; width: 22px; height: 22px; display: inline-flex; align-items: center; justify-content: center; }
.tb-more-ic svg { display: block; flex: none; }
.tb-more-ic .tbm-mark { margin: 0; }
.tb-more-ic svg:not([viewBox="0 0 20 14"]) { width: 18px; height: 18px; }
.tb-more-chev { flex: none; margin-left: auto; padding-left: 14px; color: var(--khaki); }
.tb-more-col { flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; justify-content: center; padding: 4px 0; }
.tb-more-why { margin-top: 2px; font-family: var(--f-ui); font-weight: 500; font-size: 12px; line-height: 1.3; letter-spacing: 0; text-transform: none; white-space: normal; color: var(--paper); }
/* Changer d'outil (uiSwitchSet) : la marque de la barre (.tb-brand : le sigle, ou le titre et son sous-titre) devient un bouton, suivie de « ▾ » (khaki ; ambre liste ouverte, comme « ⋯ ») ; 44 px de haut au moins, la largeur de la marque et du chevron ; le dessin du titre et du sigle ne change pas */
.toolbar .tb-brand.tb-switch { position: relative; box-sizing: border-box; min-width: 0; min-height: 44px; justify-content: center; padding-right: 7px; cursor: pointer; -webkit-tap-highlight-color: transparent; }
.toolbar .tb-brand.tb-switch::after { content: '▾'; position: absolute; right: 0; top: 50%; transform: translateY(-50%); font-family: var(--f-ui); font-weight: 700; font-size: 12px; line-height: 1; color: var(--khaki); pointer-events: none; }
.toolbar .tb-brand.tb-switch[aria-expanded="true"]::after { color: var(--amber); }
.toolbar .tb-brand.tb-switch { margin-right: -7px; }       /* en titre, le chevron vit dans l'écart qui sépare la marque de l'élément suivant : largeur nette zéro */
.toolbar.tb-st7 .tb-brand.tb-switch { margin-right: 0; }       /* au sigle, le chevron coûte 4 px (l'espacement des lettres du sigle lui est rendu, ci-dessous) */
.toolbar .tb-brand.tb-switch .tb-brand-short { margin-right: -3px; }       /* l'espacement des lettres qui suit le dernier signe du sigle (3 px) est rendu au chevron : le sigle ne bouge pas */
@media (pointer: coarse) {       /* au doigt, la marque a 44 px de large : la règle des 44 px (plus bas, en :where) ne l'atteint pas, la largeur nulle ci-dessus l'emporterait */
  .toolbar .tb-brand.tb-switch { min-width: 44px; }
}
.toolbar .tb-brand.tb-switch:focus-visible { outline: 2px solid var(--amber); outline-offset: 2px; }
.tbm-panel.tb-sw-panel { right: auto; }
.tb-sw-panel .tbm-opt { gap: 12px; padding: 0 16px 0 14px; outline: none; }
.tb-sw-panel .tbm-txt { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
.tb-sw-panel .tbm-opt.active, .tb-sw-panel .tbm-opt:focus-visible { background: var(--olive); color: color-mix(in srgb, var(--amber) 55%, #fff); }
.tb-sw-panel .tbm-opt:focus-visible { outline: 2px solid var(--amber); outline-offset: -2px; }
.tb-sw-sq { display: block; flex: none; width: 10px; height: 10px; }
.tb-sw-sep { list-style: none; height: 0; margin: 2px 0; border-top: 1px solid rgba(168,154,114,.25); }
.tb-sw-cur { color: color-mix(in srgb, var(--amber) 55%, #fff); font-weight: 700; }
.tb-sw-cur .tbm-mark { margin-left: auto; background: var(--amber); border-color: var(--amber); }
/* La check-list (la liste des outils et le menu Check-list de l'accueil) : le numéro de l'étape, puis l'état au bout de la ligne ; le compte du rôle au bout de son titre */
.tb-sw-panel .tbm-group { display: flex; align-items: baseline; justify-content: space-between; gap: 14px; }
.tb-sw-count { flex: none; font-weight: 500; letter-spacing: .6px; text-transform: none; font-size: 12px; color: var(--mp-text, var(--paper)); white-space: nowrap; }
.tb-sw-n { flex: none; min-width: 9px; text-align: right; font-family: var(--f-mono, var(--f-ui)); font-size: 12px; font-weight: 500; letter-spacing: 0; color: var(--mp-text-2, var(--khaki-light)); }
.tb-sw-st { flex: none; margin-left: auto; display: inline-flex; align-items: center; gap: 5px; font-size: 12px; font-weight: 500; letter-spacing: .5px; text-transform: none; color: var(--mp-text-2, var(--khaki-light)); }
.tb-sw-ico { display: inline-block; width: 12px; text-align: center; font-size: 12px; line-height: 1; }
.tb-sw-suivante { color: var(--mp-action, var(--amber)); font-weight: 700; letter-spacing: 0; }       /* « À faire maintenant » est la ligne la plus longue : sans interlettrage, le nom de l'outil reste entier à 360 px */
.tb-sw-panel .tbm-opt .tb-sw-st + .tbm-mark { margin-left: 0; }
"""

_BAR_JS = r"""/* ---- la réduction de la barre : une seule séquence. Elle part de l'état le plus complet et retire, tant que son contenu déborde (scrollWidth > clientWidth), l'étape suivante : 1 le tampon, 2 la version, 3 le libellé d'une liste de la barre (« Théâtre »),
   4 le texte d'Affichage (l'icône seule), 5 le texte des boutons, 6 les filets partent et les écarts passent à 4 px, 7 le titre long. Un outil qui n'a pas l'élément d'une étape (pas de liste, pas d'Affichage) la passe : rien à retirer, la séquence reste la même pour tous.
   La mesure des étapes 1 à 7 se fait barre défilante (celle du shell), marge de fin comprise (scrollWidth > clientWidth) ; celle des étapes 8 et 9 se fait au sous-pixel (le bord droit du dernier enfant affiché et la marge de fin, contre la largeur utile de la barre : uiBarFitsExact, sans l'arrondi de scrollWidth) ;
   « ⋯ » reste le dernier enfant de la barre (le shell déplace #btn-lang en fin de barre au chargement de l'outil).
   Si, les sept prises, la barre déborde encore : 8 un bouton « ⋯ » paraît au bout droit et ce qui suit le groupe des fichiers (le dernier enfant qui est .tb-file ou .tb-files-end ; ◄, le sigle, le bouton d'étape et ce groupe ne partent jamais) part dans son menu, un élément à la fois,
   le dernier de la barre d'abord, Affichage (#btn-display) le tout dernier (sa ligne ouvre le même menu Affichage, sous « ⋯ »), jusqu'à ce que tout tienne, « ⋯ » compris ; 9 si tout ce qui peut partir est parti et que la barre déborde encore, tout espace entre enfants passe à 2 px (écarts, marge du ressort, marge de ◄) et la marge intérieure de la barre à 2 px.
   Un élément parti n'est que masqué (data-mp-off) : son id, ses écouteurs et son état restent les siens ; sa ligne du menu fait ce qu'il fait.
   Elle s'arrête dès que tout tient. La décision se prend toujours en repartant de l'état complet (classes retirées, éléments remis, ainsi que le fondu du shell, mp-fade-r, sans transition le temps de la mesure) : elle ne dépend que de la largeur, de la langue et du contenu,
   jamais de l'état d'avant, donc pas de bascule en boucle ; une fenêtre plus étroite ne garde jamais plus dans la barre qu'une plus large, sauf une exception préexistante : la marge intérieure des modules passe de 8 à 14 px à 480 px, si bien que HQ et FC, à 471-479 px, tiennent sans « ⋯ » alors qu'à 480 px il paraît. Sous 720 px, les cinq premières étapes sont toujours prises ; la sixième et la septième se décident par la mesure, comme au-dessus.
   Recalculée au chargement, après les polices, au redimensionnement, au changement de langue et quand le contenu de la barre change (un bouton, un tampon qui apparaît). Un menu « ⋯ » ouvert (et la liste ouverte depuis lui) reste ouvert tant que la décision est la même (les mêmes éléments dans « ⋯ », la même étape) :
   il reste aligné sur « ⋯ », ses lignes se refont si leur texte ou leur état change ; il se ferme quand la décision change, au redimensionnement de la fenêtre et aux gestes du menu. Ce texte est aussi celui du Field Manual (build_bar_js). ---- */
const UISTEPS = ['tb-st1', 'tb-st2', 'tb-st3', 'tb-st4', 'tb-st5', 'tb-st6', 'tb-st7'];
const UIMORE = { btn: null, panel: null, list: null, units: [], rows: [], sig: '', bound: false };
/* la barre : celle de l'outil (.toolbar) ; à l'accueil, qui n'a pas de .toolbar, le groupe de commandes du rail (.rail .ctrl) : même code, même séquence */
function uiBarEl() { return document.querySelector('.toolbar') || document.querySelector('.rail .ctrl'); }
function uiBarStep(bar, k) { UISTEPS.forEach((c, i) => bar.classList.toggle(c, i < k)); }
function uiBarLang() { let l = ''; try { l = typeof CURRENT_LANG !== 'undefined' ? CURRENT_LANG : ''; } catch (e) { l = ''; } if (l !== 'fr' && l !== 'en') l = (document.documentElement.lang || 'fr').slice(0, 2).toLowerCase(); return l === 'en' ? 'en' : 'fr'; }
function uiBarT(key, fr, en) { try { const v = t(key); if (v !== undefined && v !== key) return v; } catch (e) { /* sans t() : le texte de repli */ } return uiBarLang() === 'en' ? en : fr; }
/* l'étape 8 : ce qui peut partir = les enfants visibles de la barre après le groupe des fichiers (et Affichage) : un bouton, une liste (le bouton qui remplace le <select> masqué, avec son libellé s'il en a un), le bouton de langue */
function uiBarUnits(bar) {
  const kids = Array.prototype.slice.call(bar.children), out = [];
  let from = -1, dsp = -1;
  kids.forEach((e, i) => { if (e.matches('.tb-file, .tb-files-end')) from = i; else if (e.id === 'btn-display') dsp = i; });
  if (dsp < from) dsp = -1;                              /* Affichage n'est une unité que s'il suit le groupe des fichiers : il part le dernier (après les réglages qui le suivent) */
  if (from < 0 && dsp < 0) return out;
  for (let i = (from < 0 ? dsp : from + 1); i < kids.length; i++) {
    const e = kids[i];
    if (e.tagName !== 'BUTTON' || e === UIMORE.btn || getComputedStyle(e).display === 'none') continue;
    if (e.id === 'btn-display') out.push({ kind: 'btn', el: e, els: [e], anchor: true });
    else if (e.id === 'btn-lang' || e.classList.contains('tb-lang-btn')) out.push({ kind: 'lang', el: e, els: [e] });
    else if (e.classList.contains('tbm-trigger')) {
      const p = e.previousElementSibling, lab = p && p.classList.contains('tb-label') ? p : null, sel = e.nextElementSibling;
      out.push({ kind: 'list', el: e, els: lab ? [lab, e] : [e], lab: lab, sel: sel && sel.tagName === 'SELECT' ? sel : null });
    } else if (e.classList.contains('tb-btn')) out.push({ kind: 'btn', el: e, els: [e] });
  }
  return out;
}
function uiBarMoreBtn(bar) {
  if (UIMORE.btn && UIMORE.btn.parentNode === bar) return UIMORE.btn;
  const b = document.createElement('button');
  b.type = 'button'; b.className = 'tb-btn tb-more-btn'; b.id = 'tb-more-btn'; b.textContent = '⋯';
  b.setAttribute('aria-haspopup', 'menu'); b.setAttribute('aria-expanded', 'false'); b.setAttribute('data-mp-off', '');
  b.addEventListener('click', ev => { ev.stopPropagation(); if (UIMORE.panel) uiBarMoreClose(); else uiBarMoreOpen(); });
  if (!UIMORE.bound) {
    UIMORE.bound = true;
    document.addEventListener('pointerdown', uiBarMoreOutside, true);
    document.addEventListener('keydown', uiBarMoreKeydown, true);
    document.addEventListener('keyup', ev => { if (ev.key === ' ' && UIMORE.btn && ev.target === UIMORE.btn) ev.preventDefault(); }, true);       /* Espace ouvre au keydown : le clic que certains navigateurs lancent au keyup n'est pas voulu */
    window.addEventListener('resize', () => uiBarMoreClose());       /* le redimensionnement ferme le menu (comme les listes) : un recalcul qui garde la même décision, lui, ne le ferme pas */
  }
  bar.appendChild(b);
  UIMORE.btn = b;
  return b;
}
/* un toucher hors du menu (et hors de « ⋯ », qui le bascule lui-même) le ferme sans agir sur ce qu'il touche : le clic qui suit est avalé (tbmSwallowNext, comme pour les listes), sauf sur le déclencheur d'une liste, qui s'ouvre par son propre clic */
/* les déclencheurs des menus de la barre du haut (ceux du module, TBM.cfg.trig, s'ils sont dans la .toolbar ; le Sommaire du Field Manual) : un toucher sur l'un d'eux, « ⋯ » ou la liste des outils ouverts, les ferme et ouvre ce menu d'un seul geste (son propre clic passe).
   Un bouton du contenu (la barre du paquet, le choix de route) n'en est pas un : il ne fait que fermer ; les listes au thème (.tbm-trigger) gardent leur geste d'avant. */
function uiBarTrig() { return ((typeof TBM !== 'undefined' && TBM.cfg && TBM.cfg.trig) || '.tbm-trigger') + ', #btn-toc'; }
/* un bouton qui ouvre une fenêtre d'un seul geste (Exporter) porte data-tb-direct : un toucher dessus ferme ce qui est ouvert et son propre clic passe, comme pour un déclencheur de menu ; toutes les gardes qui avalent le clic lisent ce repère, aucune ne nomme un bouton */
/* La boîte « Importer » (lot mp-lde-fichiers) : dépliée quand la section est vide, repliée sinon. L'état ne change que quand la section passe de vide à non vide, ou l'inverse : un pliage à la main tient tant que la vacuité ne change pas,
   même si la page se redessine (un redessin reprend l'état d'ici, et le focus du résumé). */
const UIIMP = {};
function uiImpState(id, empty) { let r = UIIMP[id]; if (!r || r.empty !== !!empty) r = UIIMP[id] = { empty: !!empty, open: !!empty }; return r.open; }
function uiImpApply(id, empty) { const d = document.getElementById(id); if (d) d.open = uiImpState(id, empty); }
/* Où rendre le focus à la fermeture d'une fenêtre ouverte par un bouton « Importer » : le même bouton après un redessin (retrouvé par son id), son résumé si la boîte s'est repliée */
function uiImpShown(e) { return e.checkVisibility ? e.checkVisibility() : e.getClientRects().length > 0; }       /* le contenu d'un <details> replié a des cadres mais n'est pas visible : checkVisibility() le sait */
function uiImpReturn(o) {
  if (o && !o.isConnected && o.id) o = document.getElementById(o.id);
  if (o && o.isConnected && !uiImpShown(o) && o.closest) { const b = o.closest('.ui-impbox'), sm = b && b.querySelector('summary'); if (sm) o = sm; }
  return o;
}
function uiImpFocus() { const a = document.activeElement, b = a && a.closest ? a.closest('.ui-impbox') : null; return b && b.id ? { box: b.id, id: a.id } : null; }
function uiImpRefocus(f) {
  if (!f) return;
  let e = f.id ? document.getElementById(f.id) : null;
  if (!e || !uiImpShown(e)) e = document.querySelector('#' + f.box + ' > summary');
  if (e && document.activeElement !== e) e.focus({ preventScroll: true });
}
document.addEventListener('toggle', e => { const d = e.target; if (d && d.classList && d.classList.contains('ui-impbox') && UIIMP[d.id]) UIIMP[d.id].open = d.open; }, true);
function uiDirectBtn(t) { return t && t.closest ? t.closest('[data-tb-direct]') : null; }
function uiBarMenuTrig(t) {
  if (!t || !t.closest) return null;
  if (t.closest('.tbm-trigger')) return t.closest('.tbm-trigger');
  const e = t.closest(uiBarTrig());
  return e && e.closest('.toolbar') ? e : null;
}
function uiBarMoreOutside(ev) {
  if (!UIMORE.panel) return;
  const t = ev.target;
  if (UIMORE.panel.contains(t) || (UIMORE.btn && UIMORE.btn.contains(t))) return;
  uiBarMoreClose();
  const other = t && t.closest ? (t.closest('.tb-switch') || uiBarMenuTrig(t) || uiDirectBtn(t)) : null;       /* la marque ouvre la liste des outils par son propre clic ; un autre menu de la barre, par le sien */
  if (!other && typeof tbmSwallowNext === 'function') tbmSwallowNext();
}
function uiBarMoreClose() {
  if (UIMORE.panel) { UIMORE.panel.remove(); UIMORE.panel = null; }
  UIMORE.rows = [];
  if (UIMORE.btn) UIMORE.btn.setAttribute('aria-expanded', 'false');
}
/* la liste (le théâtre) ouverte depuis une ligne du menu : son panneau, tant qu'elle est ouverte */
function uiBarListPanel() {
  const p = UIMORE.list;
  if (p && typeof TBM !== 'undefined' && TBM.cur && TBM.cur.panel === p) return p;
  UIMORE.list = null;
  return null;
}
/* Affichage parti sous « ⋯ » : son menu s'ouvre sous « ⋯ » (le bouton d'origine, masqué, reprend la place de « ⋯ » sans rien montrer le temps que le menu est ouvert) */
function uiBarAnchor(e) {
  const b = UIMORE.btn; if (!b) return;
  const r = b.getBoundingClientRect();
  e.setAttribute('data-mp-anchor', '');
  e.style.cssText += ';left:' + r.left + 'px;top:' + r.top + 'px;width:' + r.width + 'px;height:' + r.height + 'px;margin:0;';
  const done = () => { e.removeAttribute('data-mp-anchor'); e.style.left = e.style.top = e.style.width = e.style.height = e.style.margin = ''; try { mo.disconnect(); } catch (x) { /* rien */ } if (UIMORE.btn && !UIMORE.btn.hasAttribute('data-mp-off') && (!document.activeElement || document.activeElement === document.body)) { try { UIMORE.btn.focus({ preventScroll: true }); } catch (x) { /* sans focus */ } } uiBarFit(); };       /* le menu fermé, le bouton rend la place de « ⋯ » : la barre est recalculée aussitôt */
  const mo = new MutationObserver(() => { if (e.getAttribute('aria-expanded') !== 'true') done(); });
  mo.observe(e, { attributes: true, attributeFilter: ['aria-expanded'] });
  setTimeout(() => { if (e.getAttribute('aria-expanded') !== 'true' && e.hasAttribute('data-mp-anchor')) done(); }, 0);
}
function uiBarMoreRow(icon, text, chev, disabled, onclick, why) {
  const li = document.createElement('li'); li.className = 'tbm-opt'; li.setAttribute('role', 'menuitem'); li.tabIndex = -1;
  const ic = document.createElement('span'); ic.className = 'tb-more-ic';
  if (icon) ic.appendChild(icon); else { const m = document.createElement('span'); m.className = 'tbm-mark'; ic.appendChild(m); }
  const tx = document.createElement('span'); tx.className = 'tbm-txt'; tx.textContent = text;
  li.appendChild(ic);
  if (disabled && why) {                                 /* une ligne grisée dit pourquoi : la raison (le title de l'élément), sous le texte, en plus petit */
    const col = document.createElement('span'); col.className = 'tb-more-col';
    const w = document.createElement('span'); w.className = 'tb-more-why'; w.textContent = why;
    col.appendChild(tx); col.appendChild(w); li.appendChild(col);
  } else li.appendChild(tx);
  if (chev) { const c = document.createElement('span'); c.className = 'tb-more-chev'; c.setAttribute('aria-hidden', 'true'); c.textContent = '▸'; li.appendChild(c); }
  if (disabled) li.setAttribute('aria-disabled', 'true');
  if (disabled) li.addEventListener('mousedown', ev => ev.preventDefault());       /* un toucher ou un clic sur une ligne grisée ne lui donne pas le focus (le clavier les saute déjà) ; tabindex reste -1 comme les autres */
  li.addEventListener('click', ev => { ev.stopPropagation(); if (!disabled) onclick(); });
  return li;
}
function uiBarFlag(u) {
  const cur = uiBarLang();
  let svg = null;
  try { svg = typeof FLAG_FR !== 'undefined' && typeof FLAG_EN !== 'undefined' ? (cur === 'fr' ? FLAG_FR : FLAG_EN) : null; } catch (e) { svg = null; }
  if (svg) { const d = document.createElement('div'); d.innerHTML = svg; return d.firstElementChild; }
  const own = u.el.querySelector('svg'); return own ? own.cloneNode(true) : null;
}
/* le texte de la ligne d'un élément parti */
function uiBarMoreText(u) {
  const e = u.el, sep = uiBarLang() === 'en' ? ': ' : ' : ';
  if (u.kind === 'lang') return uiBarT('ui.more.lang', 'Langue', 'Language') + sep + uiBarLang().toUpperCase();
  if (u.kind === 'list') {
    const o = u.sel && u.sel.options[u.sel.selectedIndex], name = (u.lab ? u.lab.textContent : e.getAttribute('aria-label') || '').trim();
    return name + sep + (o ? (o.label || o.text) : e.textContent.trim());
  }
  const lab = e.querySelector('.tb-btn-label');
  return (lab ? lab.textContent : (e.getAttribute('aria-label') || e.title || e.textContent)).trim();
}
/* la raison d'une ligne grisée : le title de l'élément, quand il diffère du texte de la ligne (« Configuration fournie par … » sous « Exemple ») ; rien pour une ligne active */
function uiBarMoreWhy(u) {
  /* la raison d'une commande grisée : l'attribut data-mp-why, posé par le code qui la grise (le title décrit la commande, il n'est pas lu) */
  if (!u.el.disabled) return '';
  return (u.el.getAttribute('data-mp-why') || '').trim();
}
/* ce que montre le menu (les textes, les lignes grisées et leur raison) : s'il change sans que la décision change, les lignes se refont ; sinon elles restent */
function uiBarMoreKey() { return uiBarLang() + '\n' + UIMORE.units.map(u => uiBarMoreText(u) + (u.el.disabled ? '\u0001' + uiBarMoreWhy(u) : '')).join('\n'); }
function uiBarMoreFill(ul) {
  const b = UIMORE.btn, had = UIMORE.rows.findIndex(r => r === document.activeElement);       /* des lignes refaites sous le clavier : la ligne courante reprend le focus */
  while (ul.firstChild) ul.removeChild(ul.firstChild);
  const pass = (u, after) => { uiBarMoreClose(); try { b.focus({ preventScroll: true }); } catch (e) { /* sans focus */ } after(); };
  UIMORE.units.forEach(u => {
    const e = u.el, text = uiBarMoreText(u);
    if (u.kind === 'lang') {
      ul.appendChild(uiBarMoreRow(uiBarFlag(u), text, false, e.disabled, () => pass(u, () => e.click()), uiBarMoreWhy(u)));
    } else if (u.kind === 'list') {
      ul.appendChild(uiBarMoreRow(null, text, true, e.disabled, () => pass(u, () => {
        e.click();                                     /* la même liste au thème : elle s'ouvre sous « ⋯ » (le bouton de la liste est masqué) */
        const p = typeof TBM !== 'undefined' && TBM.cur ? TBM.cur.panel : null;
        if (p) { UIMORE.list = p; uiBarMorePlace(p); }
      }), uiBarMoreWhy(u)));
    } else {
      const svg = e.querySelector('svg'); let ic = null;
      if (svg) { ic = svg.cloneNode(true); if (!e.disabled) ic.style.color = getComputedStyle(e).color; }       /* une ligne grisée l'est entière : l'icône garde la couleur de la ligne */
      ul.appendChild(uiBarMoreRow(ic, text, e.getAttribute('aria-haspopup') === 'menu', e.disabled, () => pass(u, () => { if (u.anchor) uiBarAnchor(e); e.click(); }), uiBarMoreWhy(u)));
    }
  });
  UIMORE.rows = Array.prototype.slice.call(ul.children);
  if (had >= 0) uiBarMoreActive(had, 0);
}
/* le clavier : le menu se parcourt comme la liste des outils (uiSwKeydown) ; les lignes grisées sont sautées, en boucle ; le focus réel suit la ligne courante (classe active) */
function uiBarMoreRowOk(r) { return !!r && r.getAttribute('aria-disabled') !== 'true'; }
function uiBarMoreActive(k, dir) {
  const rows = UIMORE.rows, n = rows.length;
  if (!n) return;
  let i = ((k % n) + n) % n, tries = 0;
  while (!uiBarMoreRowOk(rows[i]) && tries++ < n) i = (((i + (dir || 1)) % n) + n) % n;
  if (!uiBarMoreRowOk(rows[i])) return;
  rows.forEach((r, j) => r.classList.toggle('active', j === i));
  try { rows[i].focus({ preventScroll: true }); } catch (e) { /* sans focus */ }
}
function uiBarMoreKeydown(ev) {
  const b = UIMORE.btn, k = ev.key;
  if (ev.ctrlKey || ev.metaKey || ev.altKey) return;
  if (b && ev.target === b && (k === 'Enter' || k === ' ' || k === 'ArrowDown')) {         /* ouvert au clavier : le focus va à la première ligne active ; au doigt ou à la souris, rien ne change (le clic de « ⋯ ») */
    ev.preventDefault(); ev.stopPropagation();
    if (UIMORE.panel && k !== 'ArrowDown') uiBarMoreClose(); else if (!UIMORE.panel) { uiBarMoreOpen(); uiBarMoreActive(0, 1); }
    else uiBarMoreActive(0, 1);
    return;
  }
  if (!UIMORE.panel) return;
  const rows = UIMORE.rows, cur = rows.findIndex(r => r === document.activeElement);
  if (k === 'Escape') { ev.stopPropagation(); ev.preventDefault(); uiBarMoreClose(); if (b) { try { b.focus({ preventScroll: true }); } catch (e) { /* sans focus */ } } return; }
  if (cur < 0 && !(UIMORE.panel.contains(document.activeElement))) return;       /* le focus est ailleurs (un clic souris ouvert) : le menu ne prend pas les flèches */
  if (k === 'ArrowDown') { ev.preventDefault(); ev.stopPropagation(); uiBarMoreActive(cur + 1, 1); }
  else if (k === 'ArrowUp') { ev.preventDefault(); ev.stopPropagation(); uiBarMoreActive(cur < 0 ? -1 : cur - 1, -1); }
  else if (k === 'Home') { ev.preventDefault(); ev.stopPropagation(); uiBarMoreActive(0, 1); }
  else if (k === 'End') { ev.preventDefault(); ev.stopPropagation(); uiBarMoreActive(-1, -1); }
  else if ((k === 'Enter' || k === ' ') && cur >= 0) { ev.preventDefault(); ev.stopPropagation(); if (uiBarMoreRowOk(rows[cur])) rows[cur].click(); }
  else if (k === 'Tab') { uiBarMoreClose(); if (b) { try { b.focus({ preventScroll: true }); } catch (e) { /* sans focus */ } } }       /* le focus revient à « ⋯ », puis Tab le porte plus loin */
}
function uiBarMoreOpen() {
  const b = UIMORE.btn;
  if (UIMORE.panel || !b || b.hasAttribute('data-mp-off') || !UIMORE.units.length) return;
  uiSwClose(false);                                      /* la liste des outils ouverte se ferme */
  const panel = document.createElement('div'); panel.className = 'tbm-panel tb-more-panel';
  const ul = document.createElement('ul'); ul.className = 'tbm-list'; ul.setAttribute('role', 'menu'); ul.setAttribute('aria-labelledby', b.id); panel.appendChild(ul);       /* le menu est la liste elle-même, nommée par « ⋯ » */
  uiBarMoreFill(ul);
  panel.setAttribute('data-key', uiBarMoreKey());
  document.body.appendChild(panel);
  UIMORE.panel = panel;
  uiBarMorePlace(panel);
  b.setAttribute('aria-expanded', 'true');
}
/* sous « ⋯ », aligné sur son bord droit, entier dans l'écran, à la marge de la barre des bords (celle de son remplissage : 2 px à l'étape 9), jamais coupé par la barre (le panneau est posé en fin de <body>) */
function uiBarMorePlace(p) {
  const bar = UIMORE.btn.parentNode, cs = bar ? getComputedStyle(bar) : null;
  const ml = cs ? parseFloat(cs.paddingLeft) || 0 : 8, mr = cs ? parseFloat(cs.paddingRight) || 0 : 8;
  const r = UIMORE.btn.getBoundingClientRect(), vw = document.documentElement.clientWidth, vh = window.innerHeight, top = Math.round(r.bottom + 2);
  p.style.top = top + 'px';
  p.style.maxHeight = Math.max(60, Math.min(0.62 * vh, 440, vh - top - 8)) + 'px';
  p.style.maxWidth = Math.min(340, vw - ml - mr) + 'px';
  const w = p.getBoundingClientRect().width;
  p.style.left = Math.max(ml, Math.min(vw - mr - w, r.right - w)) + 'px';
}
/* un recalcul qui garde la même décision (les mêmes éléments dans « ⋯ », la même étape) laisse le menu ouvert (et la liste ouverte depuis lui) : ses lignes se refont si leur texte ou leur état a changé, et il reste aligné sur « ⋯ » ;
   si la décision change, ou si « ⋯ » n'est plus là, il se ferme (la liste aussi) */
function uiBarMoreSettle(same) {
  const b = UIMORE.btn, keep = same && !!b && !b.hasAttribute('data-mp-off') && b.isConnected;
  const list = uiBarListPanel();
  if (!keep) {
    uiBarMoreClose();
    if (list && typeof tbmClose === 'function') tbmClose(false);
    return;
  }
  if (UIMORE.panel) {
    const key = uiBarMoreKey();
    if (UIMORE.panel.getAttribute('data-key') !== key) { uiBarMoreFill(UIMORE.panel.firstChild); UIMORE.panel.setAttribute('data-key', key); }
    uiBarMorePlace(UIMORE.panel);
  }
  if (list) uiBarMorePlace(list);
}
/* la décision : l'étape et les éléments partis, dans l'ordre de la barre */
function uiBarSig(bar, k) {
  const kids = Array.prototype.slice.call(bar.children);
  return k + (bar.classList.contains('tb-st9') ? 's9' : '') + (bar.classList.contains('tb-over') ? 'o' : '') + ':' + UIMORE.units.map(u => kids.indexOf(u.el)).join(',');
}
function uiBarMoreReset(bar) {                          /* le menu ouvert n'est pas fermé ici : uiBarMoreSettle le garde ou le ferme, une fois la décision prise */
  Array.prototype.forEach.call(bar.querySelectorAll('[data-mp-off]'), e => e.removeAttribute('data-mp-off'));
  if (UIMORE.btn) UIMORE.btn.setAttribute('data-mp-off', '');
  bar.classList.remove('tb-st8', 'tb-st9', 'tb-over', 'tb-nos');
  UIMORE.units = [];
}
/* la mesure des étapes 8 et 9, au sous-pixel : le bord droit du dernier enfant affiché (sa marge comprise, compté depuis le début du contenu : le défilement de la barre s'y ajoute) et la marge de fin de la barre, contre sa largeur utile ; scrollWidth et clientWidth, entiers, arrondiraient en faveur de la barre */
function uiBarFitsExact(bar) {
  const cs = getComputedStyle(bar), r = bar.getBoundingClientRect();
  const brd = parseFloat(cs.borderRightWidth) || 0, pr = parseFloat(cs.paddingRight) || 0;
  let end = 0;
  Array.prototype.forEach.call(bar.children, e => {
    const s = getComputedStyle(e);
    if (s.display === 'none') return;
    end = Math.max(end, e.getBoundingClientRect().right + (parseFloat(s.marginRight) || 0));
  });
  end += bar.scrollLeft;                                /* en coordonnées du contenu : une barre défilée ramène ses enfants vers la gauche de ce qu'elle a défilé */
  return end + pr <= r.right - brd + 0.001;
}
function uiBarMore(bar) {
  const units = uiBarUnits(bar);
  if (!units.length) return;
  const b = uiBarMoreBtn(bar);
  b.removeAttribute('data-mp-off');
  b.setAttribute('aria-label', uiBarT('ui.more', 'Autres commandes', 'More commands'));
  b.title = uiBarT('ui.more', 'Autres commandes', 'More commands');
  bar.classList.add('tb-st8');                           /* la barre défile encore (feuille) : « ⋯ » se mesure comme un enfant de la barre, marge de fin comprise */
  let n = units.length, fit = false;
  while (n > 0) {
    n--;
    units[n].els.forEach(e => e.setAttribute('data-mp-off', ''));
    if (uiBarFitsExact(bar)) { fit = true; break; }
  }
  if (!fit) { bar.classList.add('tb-st9'); fit = uiBarFitsExact(bar); }       /* tout ce qui peut partir est parti : les écarts se serrent */
  if (fit) bar.scrollLeft = 0;
  bar.classList.toggle('tb-over', !fit);
  bar.classList.toggle('tb-nos', fit);                   /* la décision est prise et tout tient : la barre ne défile plus */
  UIMORE.units = units.slice(n);
}
function uiBarFit() {
  const bar = uiBarEl();
  if (!bar || !bar.clientWidth) return;                 /* un outil masqué (largeur nulle) garde son état */
  let k = UISTEPS.length;
  const more = UIMORE.btn && UIMORE.btn.parentNode === bar ? UIMORE.btn : null, focused = !!more && document.activeElement === more;
  if (more && bar.lastElementChild !== more) bar.appendChild(more);       /* « ⋯ » reste le dernier enfant de la barre (le shell déplace #btn-lang après lui) */
  const fade = bar.classList.contains('mp-fade-r'), before = UIMORE.sig;
  bar.classList.add('tb-fit');                          /* sans transition le temps de la mesure : la largeur lue est celle de l'état final, jamais celle d'une animation en cours */
  uiBarMoreReset(bar);                                  /* l'état complet : rien de parti, ni « ⋯ », ni écarts serrés */
  bar.classList.remove('mp-fade-r');                    /* le fondu du shell n'entre pas dans la mesure, sous 720 px comme au-dessus : la décision ne lit pas l'état d'avant */
  const phone = !!(window.matchMedia && window.matchMedia('(max-width: 719.98px)').matches);       /* sous 720 px, les cinq premières étapes sont toujours prises ; la sixième (le titre long cède au sigle) se décide par la mesure, comme au-dessus */
  for (k = phone ? 5 : 0; k < UISTEPS.length; k++) { uiBarStep(bar, k); if (bar.scrollWidth <= bar.clientWidth) break; }
  uiBarStep(bar, k);
  if (k === UISTEPS.length && bar.scrollWidth > bar.clientWidth) uiBarMore(bar);       /* étapes 8 et 9 : « ⋯ », puis les écarts */
  if (fade && !bar.classList.contains('tb-st8')) bar.classList.add('mp-fade-r');       /* hors de l'étape 8, le fondu du shell revient comme il était */
  UIMORE.sig = uiBarSig(bar, k);
  void bar.scrollWidth;                                 /* l'état final est calculé avant le retour des transitions : rien ne s'anime */
  bar.classList.remove('tb-fit');
  if (UIMORE.panel || uiBarListPanel()) uiBarMoreSettle(UIMORE.sig === before);       /* le menu ouvert reste ouvert tant que la décision est la même */
  if (focused && more.isConnected && !more.hasAttribute('data-mp-off') && document.activeElement !== more) { try { more.focus({ preventScroll: true }); } catch (e) { /* sans focus */ } }       /* le recalcul ne prend pas le focus à « ⋯ » */
  if (UISW.panel && UISW.brand && UISW.brand.isConnected) uiSwPlace(UISW.panel);       /* la liste des outils ouverte reste sous la marque */
  if (typeof uiBarDisplaySync === 'function') uiBarDisplaySync();     /* Affichage réduit à l'icône (étape 4) : son infobulle et son nom accessible suivent */
}
function uiBarFitInit() {
  const bar = uiBarEl();
  if (!bar) return;
  let queued = false;
  const later = () => { if (queued) return; queued = true; Promise.resolve().then(() => { queued = false; uiBarFit(); }); };
  if (window.ResizeObserver) new ResizeObserver(later).observe(bar);
  window.addEventListener('resize', later);
  if (window.MutationObserver) new MutationObserver(rs => { if (rs.some(r => !(r.target === bar && r.attributeName === 'class'))) later(); })
    .observe(bar, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['hidden', 'class', 'style', 'disabled'] });
  try { if (document.fonts) { document.fonts.ready.then(later); document.fonts.addEventListener('loadingdone', later); } } catch (e) { /* sans polices : les mesures suivent */ }
  uiBarFit();
}
/* ---- changer d'outil depuis la barre : la marque (.tb-brand) est le bouton, « ▾ » à sa suite (feuille : tb-switch). Le shell donne le geste : au chargement de l'outil, puis à chaque changement de la barre ou de la langue, il appelle
   uiSwitchSet({ name, items }) ; items = [{ kind: 'back' | 'group' | 'tool' | 'sep', text, color, current, run }], dans l'ordre de l'accueil (le shell le lit : MODULES et ses deux cadres). Le panneau est un .tbm-panel (niveau 2 du shell, comme « ⋯ »).
   Gestes : toucher la marque ouvre ou ferme ; un toucher au-dehors, Échap, Tab et le redimensionnement la ferment (Échap rend le focus à la marque) ; elle ferme « ⋯ » et toute liste ouverte, et l'inverse ;
   au clavier : Entrée, Espace ou ↓ ouvrent (le focus va à la première ligne), flèches, Début et Fin parcourent les lignes (les titres sont sautés), Entrée choisit. Choisir ferme la liste puis fait ce que dit la ligne (le shell ouvre l'outil : chargé s'il ne l'était pas, tel quel sinon). ---- */
const UISW = { brand: null, panel: null, items: [], name: '', key: '', rows: [], x0: 0, y0: 0, swallow: false, bound: false };
/* le texte que la marque affiche : ses parties qui ne sont pas masquées (le titre et son sous-titre, ou le sigle, selon l'étape de la barre), sans « ▾ » (c'est un pseudo-élément) */
function uiSwShown(brand) {
  const parts = [];
  Array.prototype.forEach.call(brand.children, c => {
    const cs = getComputedStyle(c);
    if (cs.display === 'none' || cs.visibility === 'hidden') return;
    const x = (c.textContent || '').replace(/\s+/g, ' ').trim();
    if (x) parts.push(x);
  });
  return parts.length ? parts.join(' ') : (brand.children.length ? '' : (brand.textContent || '').replace(/\s+/g, ' ').trim());
}
function uiSwitchSet(cfg) {
  const bar = uiBarEl(), brand = bar ? bar.querySelector('.tb-brand') : null;
  if (!brand || !cfg || !cfg.items || !cfg.items.length) return;
  const shown = uiSwShown(brand), key = (cfg.name || '') + '\n' + (cfg.suffix || '') + '\n' + shown + '\n' + cfg.items.map(it => [it.kind, it.text, it.color, it.current ? 1 : 0, it.n || '', it.etat || '', it.st || '', it.count || '', it.aria || '', it.key || ''].join('|')).join('\n');
  if (UISW.brand === brand && UISW.key === key) return;
  UISW.items = cfg.items; UISW.name = cfg.name || ''; UISW.key = key;
  if (UISW.brand !== brand) {
    UISW.brand = brand;
    brand.addEventListener('click', ev => { ev.stopPropagation(); if (UISW.panel) uiSwClose(false); else uiSwOpen(false); });
    brand.addEventListener('keydown', ev => {
      if (ev.altKey || ev.ctrlKey || ev.metaKey) return;
      if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); if (UISW.panel) uiSwClose(false); else uiSwOpen(true); }
      else if (ev.key === 'ArrowDown' && !UISW.panel) { ev.preventDefault(); uiSwOpen(true); }
    });
    if (!UISW.bound) {
      UISW.bound = true;
      document.addEventListener('pointerdown', uiSwOutside, true);
      document.addEventListener('keydown', uiSwKeydown, true);
      window.addEventListener('click', uiSwSwallowClick, true);
      window.addEventListener('resize', () => uiSwClose(false));
      window.addEventListener('scroll', ev => {
        if (!UISW.panel || !UISW.brand || (ev.target && ev.target.nodeType && UISW.panel.contains(ev.target))) return;
        const r = UISW.brand.getBoundingClientRect();
        if (Math.abs(r.left - UISW.x0) > 0.5 || Math.abs(r.top - UISW.y0) > 0.5) uiSwClose(false);       /* la marque a bougé (la barre défile) : la liste se ferme */
      }, true);
    }
  }
  brand.classList.add('tb-switch');
  brand.setAttribute('role', 'button'); brand.setAttribute('tabindex', '0');
  brand.setAttribute('aria-haspopup', 'menu'); brand.setAttribute('aria-expanded', UISW.panel ? 'true' : 'false');
  brand.setAttribute('aria-label', shown ? shown + (cfg.suffix || ', ' + UISW.name) : UISW.name); brand.title = UISW.name;       /* le nom accessible contient le texte affiché (WCAG 2.5.3) : le sigle ou le titre, sans « ▾ » ; l'infobulle dit l'action */
  if (UISW.panel) {
    const ae = document.activeElement, row = UISW.rows.find(r => r.el === ae), kept = row && row.it.key ? row.it.key : null;       /* la ligne qui a le focus (rôle et numéro d'étape) le garde quand l'état change */
    UISW.panel.setAttribute('aria-label', UISW.name); uiSwFill(UISW.panel.firstChild); uiSwPlace(UISW.panel);
    if (kept) { const again = UISW.rows.find(r => r.it.key === kept); if (again) again.el.focus({ preventScroll: true }); }
  }
}
function uiSwFill(ul) {
  while (ul.firstChild) ul.removeChild(ul.firstChild);
  UISW.rows = [];
  UISW.items.forEach(it => {
    const li = document.createElement('li');
    if (it.kind === 'group') {
      li.className = 'tbm-head tbm-group'; li.setAttribute('role', 'presentation');
      if (it.count) {       /* la check-list : le compte du rôle (« 1 / 2 faites ») au bout de son titre */
        const gt = document.createElement('span'); gt.className = 'tb-sw-gt'; gt.textContent = it.text; li.appendChild(gt);
        const gc = document.createElement('span'); gc.className = 'tb-sw-count'; gc.textContent = it.count; li.appendChild(gc);
      } else li.textContent = it.text;
      ul.appendChild(li); return;
    }
    if (it.kind === 'sep') { li.className = 'tb-sw-sep'; li.setAttribute('role', 'separator'); ul.appendChild(li); return; }
    li.className = 'tbm-opt' + (it.current ? ' tb-sw-cur' : ''); li.setAttribute('role', 'menuitem'); li.tabIndex = -1;
    if (it.kind === 'tool') {
      const ic = document.createElement('span'); ic.className = 'tb-more-ic';
      const sq = document.createElement('span'); sq.className = 'tb-sw-sq'; sq.style.background = it.color || 'var(--amber)'; ic.appendChild(sq); li.appendChild(ic);
    }
    if (it.tip) li.title = it.tip;       /* la check-list : ce qui rend l'étape faite (l'infobulle de la ligne) */
    if (it.aria) li.setAttribute('aria-label', it.aria);       /* la check-list : une phrase par ligne (numéro, outil, état), à la place de ses morceaux */
    if (it.n) { const nn = document.createElement('span'); nn.className = 'tb-sw-n'; nn.textContent = String(it.n); li.appendChild(nn); }       /* la check-list : le numéro de l'étape, avant le nom de l'outil */
    const tx = document.createElement('span'); tx.className = 'tbm-txt'; tx.textContent = it.text; li.appendChild(tx);
    if (it.etat) {       /* son état (✓ fait, ○ à faire, ◇ si besoin, ● à faire maintenant), en glyphe et en mot : la couleur ne porte rien seule */
      const st = document.createElement('span'); st.className = 'tb-sw-st tb-sw-' + it.etat;
      const ico = document.createElement('span'); ico.className = 'tb-sw-ico'; ico.setAttribute('aria-hidden', 'true'); ico.textContent = { fait: '✓', afaire: '○', suivante: '●', option: '◇' }[it.etat] || '';
      st.appendChild(ico); st.appendChild(document.createTextNode(it.st || '')); li.appendChild(st);
    }
    if (it.current) { li.setAttribute('aria-current', 'page'); const m = document.createElement('span'); m.className = 'tbm-mark'; m.setAttribute('aria-hidden', 'true'); li.appendChild(m); }
    li.addEventListener('click', ev => { ev.stopPropagation(); uiSwChoose(it); });
    ul.appendChild(li);
    UISW.rows.push({ el: li, it: it });
  });
}
function uiSwOpen(focus) {
  const b = UISW.brand;
  if (UISW.panel || !b || !UISW.items.length) return;
  uiBarMoreClose();                                      /* « ⋯ » et toute liste ouverte se ferment */
  if (typeof tbmClose === 'function') tbmClose(false);
  if (typeof fmTocSet === 'function') fmTocSet(false, false);
  const panel = document.createElement('div'); panel.className = 'tbm-panel tb-sw-panel';
  const ul = document.createElement('ul'); ul.className = 'tbm-list'; ul.setAttribute('role', 'menu'); ul.setAttribute('aria-label', UISW.name); panel.appendChild(ul);
  uiSwFill(ul);
  document.body.appendChild(panel);
  UISW.panel = panel;
  const r = b.getBoundingClientRect(); UISW.x0 = r.left; UISW.y0 = r.top;
  uiSwPlace(panel);
  b.setAttribute('aria-expanded', 'true');
  if (focus && UISW.rows.length) uiSwActive(0);
}
function uiSwClose(refocus) {
  if (UISW.panel) { UISW.panel.remove(); UISW.panel = null; }
  if (!UISW.brand) return;
  UISW.brand.setAttribute('aria-expanded', 'false');
  if (refocus) { try { UISW.brand.focus({ preventScroll: true }); } catch (e) { /* sans focus */ } }
}
/* sous la marque, aligné sur son bord gauche, entier dans l'écran, à la marge de la barre des bords ; hauteur maximale : la fenêtre sous le panneau, moins 8 px */
function uiSwPlace(p) {
  const b = UISW.brand, bar = b.parentNode, cs = bar ? getComputedStyle(bar) : null;
  const ml = cs ? parseFloat(cs.paddingLeft) || 0 : 8, mr = cs ? parseFloat(cs.paddingRight) || 0 : 8;
  const r = b.getBoundingClientRect(), vw = document.documentElement.clientWidth, vh = window.innerHeight, top = Math.round(r.bottom + 2);
  p.style.top = top + 'px';
  p.style.maxHeight = Math.max(60, vh - top - 8) + 'px';
  p.style.maxWidth = Math.min(UISW.items.some(it => it.etat) ? 380 : 340, vw - ml - mr) + 'px';       /* la check-list a une colonne d'état de plus */
  const w = p.getBoundingClientRect().width;
  p.style.left = Math.max(ml, Math.min(vw - mr - w, r.left)) + 'px';
}
function uiSwChoose(it) {
  uiSwClose(false);
  if (it.kind === 'tool' && it.current) { try { UISW.brand.focus({ preventScroll: true }); } catch (e) { /* sans focus */ } return; }
  try { if (typeof it.run === 'function') it.run(); } catch (e) { console.warn('[M·P] changer d’outil : ' + e); }
}
function uiSwActive(k) {
  const n = UISW.rows.length;
  if (!n) return;
  k = ((k % n) + n) % n;
  UISW.rows.forEach((r, i) => r.el.classList.toggle('active', i === k));
  try { UISW.rows[k].el.focus({ preventScroll: true }); } catch (e) { /* sans focus */ }
}
function uiSwKeydown(ev) {
  if (!UISW.panel) return;
  const k = ev.key, cur = UISW.rows.findIndex(r => r.el === document.activeElement);
  if (k === 'Escape') { ev.stopPropagation(); ev.preventDefault(); uiSwClose(true); }
  else if (k === 'ArrowDown') { ev.preventDefault(); ev.stopPropagation(); uiSwActive(cur + 1); }
  else if (k === 'ArrowUp') { ev.preventDefault(); ev.stopPropagation(); uiSwActive(cur < 0 ? -1 : cur - 1); }
  else if (k === 'Home') { ev.preventDefault(); ev.stopPropagation(); uiSwActive(0); }
  else if (k === 'End') { ev.preventDefault(); ev.stopPropagation(); uiSwActive(-1); }
  else if ((k === 'Enter' || k === ' ') && cur >= 0) { ev.preventDefault(); ev.stopPropagation(); uiSwChoose(UISW.rows[cur].it); }
  else if (k === 'Tab') uiSwClose(true);       /* le focus revient à la marque, puis Tab le porte plus loin */
}
/* un toucher hors de la liste (et hors de la marque, qui la bascule elle-même) la ferme sans agir sur ce qu'il touche : le clic qui suit est avalé, sauf sur « ⋯ » et sur le bouton d'une liste, qui s'ouvrent par leur propre clic */
function uiSwOutside(ev) {
  if (!UISW.panel) return;
  const t = ev.target;
  if (UISW.panel.contains(t) || (UISW.brand && UISW.brand.contains(t))) return;
  uiSwClose(false);
  if (t && t.closest && (uiBarMenuTrig(t) || t.closest('.tb-more-btn') || uiDirectBtn(t))) return;       /* « ⋯ » et les menus de la barre s'ouvrent par leur propre clic, en un seul geste */
  UISW.swallow = true;
  const rel = () => { document.removeEventListener('pointerup', rel, true); document.removeEventListener('pointercancel', rel, true); setTimeout(() => { UISW.swallow = false; }, 350); };
  document.addEventListener('pointerup', rel, true);
  document.addEventListener('pointercancel', rel, true);
}
function uiSwSwallowClick(ev) {
  if (!UISW.swallow) return;
  UISW.swallow = false;
  ev.stopPropagation();
  ev.preventDefault();
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', uiBarFitInit); else uiBarFitInit();
"""

_CSS = r"""
:root { --mp-warn: #e8806a; --mp-sig-orange: #e07a12; --mp-sig-orange-line: #a95604; --mp-sig-red: #c0392b; }

/* ---- l'état de sauvegarde en mots : sous le nom du bouton qui sauvegarde le travail (l'accueil le pose aussi sur le sien), Oswald 500, 11 px, sans capitales, au texte secondaire (--mp-text-2) ; sur le plein de Sauvegarder, au texte de l'action (--mp-on-action).
   Quand le bouton n'a plus son nom (étape 5 de la barre, donc toute la mise en page téléphone), la même phrase s'écrit sur une ligne de 26 px sous la barre (et sous la ligne de la mission d'HQ, s'il y en a une) et le contenu descend d'autant (--mp-top) ; « vide » : ni mot ni ligne ---- */
.mp-sv-col { display: inline-flex; flex-direction: column; align-items: flex-start; justify-content: center; min-width: 0; line-height: 1.05; }
.mp-sv-word { font-family: var(--f-ui); font-weight: 500; font-size: 12px; line-height: 1.15; letter-spacing: .02em; text-transform: none; white-space: nowrap; color: var(--mp-text-2); }
.mp-sv-word[hidden] { display: none; }
.toolbar.tb-st5 .mp-sv-col { display: none; }
.mp-sv-line {
  position: fixed; top: 60px; left: 0; right: 0; z-index: 899; box-sizing: border-box; height: 26px; margin: 0; padding: 0 14px; display: flex; align-items: center; overflow: hidden; white-space: nowrap;
  font-family: var(--f-ui); font-weight: 500; font-size: 12px; letter-spacing: .02em; color: var(--mp-text-2); background: rgba(0,0,0,.25); border-bottom: 1px solid rgba(185,173,140,.3);
}
.mp-sv-line[hidden] { display: none; }
/* la région annoncée (role="status") : masquée à l'œil, jamais display:none, pour que le lecteur d'écran la lise */
.mp-sv-live { position: absolute; width: 1px; height: 1px; margin: -1px; padding: 0; border: 0; overflow: hidden; clip: rect(0 0 0 0); clip-path: inset(50%); white-space: nowrap; }
body.mp-ml-on .mp-sv-line { top: 86px; }
body.mp-svl-on { --mp-top: 86px; }
body.mp-svl-on.mp-ml-on { --mp-top: 112px; }
@media print { .mp-sv-line { display: none !important; } }

/* ---- la fenêtre de suite ---- */
.ui-modal[hidden] { display: none !important; }
.ui-modal { position: fixed; inset: 0; z-index: 10000; display: flex; align-items: center; justify-content: center; padding: 16px; box-sizing: border-box; }
#ui-confirm { z-index: 10500; }
.ui-backdrop { position: absolute; inset: 0; background: rgba(0,0,0,.55); }
.ui-panel {
  position: relative; box-sizing: border-box; width: 440px; max-width: calc(100vw - 24px); max-height: 90vh; max-height: 90dvh; overflow: auto;
  background: var(--olive-dark); color: var(--paper); border: 1px solid var(--amber); border-top: 3px solid var(--amber);
  padding: 18px 18px 16px; box-shadow: 0 8px 40px rgba(0,0,0,.6); font-family: var(--f-ui); font-weight: 500; text-align: left;
}
.ui-panel.ui-wide { width: 720px; }
.ui-panel > h2, .ui-title { margin: 0 44px 14px 0; font-family: var(--f-stencil); font-weight: 400; font-size: 16px; letter-spacing: 1.5px; text-transform: uppercase; color: var(--amber); line-height: 1.25; overflow-wrap: anywhere; }
.ui-close {
  position: absolute; top: 0; right: 0; width: 44px; height: 44px; padding: 0; background: none; border: 0; cursor: pointer;
  color: var(--paper); font-family: inherit; font-size: 24px; line-height: 1;
}
.ui-close:hover, .ui-close:focus-visible { color: var(--amber); }
/* la fenêtre coupe ce qui déborde : le contour reste à l'intérieur de la croix */
.ui-close:focus-visible { outline-offset: -4px; }
/* le lien de la fenêtre d'import : même couleur de contour que le reste */
button.imp-link:focus-visible { outline-color: var(--amber); }
.ui-actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; margin-top: 14px; }
.ui-btn {
  box-sizing: border-box; display: inline-flex; align-items: center; justify-content: center; gap: 6px; min-height: 44px; padding: 0 16px;
  font-family: var(--f-ui); font-weight: 500; font-size: 12px; letter-spacing: 1.5px; text-transform: uppercase;
  background: rgba(0,0,0,.2); color: var(--paper-light); border: 1px solid var(--khaki); border-radius: 0; cursor: pointer;
}
.ui-btn:hover { background: var(--olive); border-color: var(--amber); color: var(--amber); }
.ui-btn.primary { border-color: var(--amber); color: var(--amber); }
.ui-btn.primary:hover { background: var(--amber-dark, var(--olive)); color: var(--paper-light); }
.ui-btn.danger, .ui-btn.primary.danger { background: var(--mp-warn); border-color: var(--mp-warn); color: #14110a; }
.ui-btn.danger:hover, .ui-btn.primary.danger:hover { background: var(--paper-light); border-color: var(--mp-warn); color: #14110a; }
.ui-btn:disabled { opacity: .4; cursor: default; }
.ui-btn:disabled:hover { background: rgba(0,0,0,.2); border-color: var(--khaki); color: var(--paper-light); }
.ui-btn.primary:disabled:hover { border-color: var(--amber); color: var(--amber); }
.ui-btn.danger:disabled:hover { background: var(--mp-warn); border-color: var(--mp-warn); color: #14110a; }
@media (max-width: 719.98px) { .ui-modal { padding: 8px; } .ui-panel { padding: 14px 14px 12px; } }
@media print { .ui-modal { display: none !important; } }

/* ---- les notes ---- */
.ui-note { margin: 0; font-family: 'Roboto Mono', 'Courier New', monospace; font-weight: 400; font-size: 12px; line-height: 1.4; color: var(--khaki-light); overflow-wrap: anywhere; }
/* les imports d'un fichier ou d'un autre outil, dans la section qui s'en sert : « Importer », une boîte qui se replie, ses boutons à deux lignes (le nom, puis ce qu'ils prennent) */
.ui-impbox, .ui-tplrow { margin: 12px 0 0; }
.ui-impbox > .ui-fold-head { font-size: 13px; letter-spacing: .04em; color: var(--mp-text-2); }
.ui-tplrow > .ui-impbox-t { padding: 6px 0 8px; font-size: 13px; letter-spacing: .04em; color: var(--mp-text-2); }
.ui-impbox > .ui-impbtn, .ui-tplrow > .ui-impbtn { display: block; width: 100%; min-height: 44px; height: auto; padding: 8px 12px; margin: 0 0 8px; text-align: left; white-space: normal; line-height: 1.25; }
.ui-impbox > .ui-impbtn:last-child, .ui-tplrow > .ui-impbtn:last-child { margin-bottom: 0; }
.ui-imp-t { display: block; }
.ui-imp-h { display: block; margin-top: 3px; font-family: 'Roboto Mono', 'Courier New', monospace; font-weight: 400; font-size: 12px; letter-spacing: 0; text-transform: none; color: var(--khaki-light); }
.ui-avert { margin: 6px 0 0; font-family: 'Roboto Mono', 'Courier New', monospace; font-weight: 400; font-size: 12px; line-height: 1.4; color: var(--mp-warn); overflow-wrap: anywhere; }
.ui-bandeau {
  box-sizing: border-box; margin: 0 0 12px; padding: 7px 12px; font-family: 'Roboto Mono', 'Courier New', monospace; font-weight: 400; font-size: 12px; line-height: 1.4;
  color: var(--paper-light); background: var(--olive-dark); border: 1px solid var(--khaki); border-left: 3px solid var(--khaki); overflow-wrap: anywhere;
}
.ui-bandeau.ok { border-left-color: var(--green-radar); color: var(--paper); }
.ui-bandeau.err { border-left-color: var(--mp-warn); color: var(--paper); }
#ui-confirm .ui-note { white-space: pre-line; font-size: 12px; margin: 0 0 4px; }

/* ---- le repli : un triangle plein à la couleur du module (--mp-accent), à gauche du titre ; tout l'en-tête est la cible ---- */
.ui-fold-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-start; min-height: 44px; box-sizing: border-box; cursor: pointer; list-style: none; user-select: none; }
.ui-fold-head::-webkit-details-marker { display: none; }
.ui-fold-head::before {
  content: ''; flex: none; width: 0; height: 0; margin: 0 14px 0 0; border-left: 7px solid var(--mp-action);
  border-top: 5px solid transparent; border-bottom: 5px solid transparent; transition: transform .2s;
}
details[open] > .ui-fold-head::before, .ui-fold-head[aria-expanded="true"]::before { transform: rotate(90deg); }
.ui-sum {
  display: none; flex: 0 0 100%; box-sizing: border-box; min-width: 0; max-width: 100%; margin: -6px 0 8px; padding-left: 21px;
  font-family: 'Roboto Mono', 'Courier New', monospace; font-weight: 400; font-size: 12px; line-height: 1.4; letter-spacing: 0; text-transform: none; text-align: left;
  color: var(--khaki-light); white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
details:not([open]) > .ui-fold-head > .ui-sum:not(:empty), .ui-fold-head[aria-expanded="false"] > .ui-sum:not(:empty) { display: block; }
/* « Tout replier » : une icône à droite de l'en-tête de chaque section du panneau (44 px de large, toute la hauteur de l'en-tête, un filet à sa gauche) ; l'en-tête lui réserve sa place */
.ui-fa-on.ui-fa-on { position: relative; padding-right: 56px; }
.ui-fa-box { position: relative; }
.ui-foldic {
  position: absolute; top: 0; right: 0; bottom: 0; z-index: 1; width: 44px; min-width: 44px; min-height: 44px; box-sizing: border-box; margin: 0; padding: 0;
  display: flex; align-items: center; justify-content: center; background: none; border: 0; border-left: 1px solid var(--khaki); border-radius: 0;
  color: var(--mp-text-2); cursor: pointer; text-transform: none; letter-spacing: 0;
}
.ui-foldic:hover { background: rgba(255,255,255,.06); }
.ui-foldic:focus-visible { outline: 2px solid var(--amber); outline-offset: -3px; }
.ui-foldic svg { flex: none; width: 18px; height: 18px; pointer-events: none; }

/* ---- boutons segmentés et champs de la fenêtre d'export ---- */
.ui-field { margin: 0 0 14px; }
.ui-lbl { display: block; margin: 0 0 5px; font-family: var(--f-ui); font-weight: 500; font-size: 13px; letter-spacing: .02em; text-transform: none; color: var(--mp-text-2); }
.ui-seg { display: flex; flex-wrap: wrap; margin: 0 0 6px; }
.ui-seg-btn {
  box-sizing: border-box; min-height: 44px; min-width: 56px; padding: 0 16px; margin: 0 -1px 0 0; font-family: var(--f-ui); font-weight: 500; font-size: 12px; letter-spacing: 1.5px; text-transform: uppercase;
  background: rgba(0,0,0,.2); color: var(--paper-light); border: 1px solid var(--khaki); border-radius: 0; cursor: pointer;
}
.ui-seg-btn:hover { background: var(--olive); color: var(--amber); }
.ui-seg-btn[aria-pressed="true"] { background: var(--amber-dark, var(--olive)); color: #fff; border-color: var(--amber); box-shadow: inset 0 -3px 0 var(--amber); position: relative; }
.ui-seg-btn:focus-visible { position: relative; }
.ui-seg-btn:disabled { opacity: .4; cursor: default; }
/* la fenêtre d'export : ses quatre formats tiennent sur une ligne à 360 px ; B612, la police de Salle des cartes, est plus large : sans interlettrage, à 10 px de marge */
@media (max-width: 479.98px) {
  .ui-xbody .ui-seg-btn { padding: 0 11px; }
  body[data-theme^="cartes-"] .ui-xbody .ui-seg-btn { padding: 0 10px; letter-spacing: 0; }
}
.ui-row { display: flex; align-items: center; gap: 8px; }
.ui-in {
  flex: 1 1 auto; min-width: 0; box-sizing: border-box; min-height: 44px; padding: 10px 11px; background: var(--mp-field-bg); border: 1px solid var(--khaki); border-left: 3px solid var(--amber-dark, var(--amber));
  font-family: 'Roboto Mono', 'Courier New', monospace; font-weight: 400; font-size: 13px; color: var(--mp-field-fg); border-radius: 0;
}
.ui-in:focus { box-shadow: 0 0 0 1px var(--amber); }
.ui-ext { flex: none; font-family: 'Roboto Mono', 'Courier New', monospace; font-weight: 400; font-size: 13px; color: var(--khaki-light); }
.ui-pick { margin: 6px 0 0; }
.ui-pick[hidden] { display: none; }
@media print { .ui-print-hide { display: none !important; } }

/* ---- le focus visible (la même règle dans toute la suite) : un contour plein de 2 px à la couleur --amber, décalé de 2 px ; le focus à la souris ne change pas ---- */
button:focus-visible, select:focus-visible, input:focus-visible, textarea:focus-visible, summary:focus-visible,
a[href]:focus-visible, [tabindex]:focus-visible, [role="button"]:focus-visible {
  outline: 2px solid var(--mp-action); outline-offset: 2px;
}

/* ---- cases à cocher et boutons radio (I2, C1) : une seule case pour la suite, 24 px, aux couleurs du thème, pour les outils, le shell et leurs fenêtres. La coche (radio : le point) est dessinée, sans image.
   Les deux bascules de la légende de Recon Station (.cartouche-point-cb, .amorce-cb) restent invisibles : elles dessinent leur propre marque. :not(#_) : plus fort que les règles des modules, sans !important ---- */
:where(input[type="checkbox"], input[type="radio"]) { cursor: inherit; }
input:is([type="checkbox"], [type="radio"]):not(.cartouche-point-cb, .amorce-cb):not(#_):not(#_) {
  -webkit-appearance: none; appearance: none; box-sizing: border-box; flex: none; width: 24px; height: 24px; min-width: 24px; min-height: 24px; margin: 0; padding: 0; vertical-align: middle;
  background: var(--mp-field-bg); border: 1px solid var(--mp-text-2); border-radius: 2px !important; -webkit-print-color-adjust: exact; print-color-adjust: exact;
}
input:is([type="checkbox"], [type="radio"]):not(.cartouche-point-cb, .amorce-cb):not(#_):not(#_)[type="radio"] { border-radius: 50% !important; }       /* !important : sous Archives, tout l'éditeur est à angles droits ; la case garde son coin et le bouton radio reste rond */
input:is([type="checkbox"], [type="radio"]):not(.cartouche-point-cb, .amorce-cb):not(#_):not(#_):checked { background: var(--mp-action); border-color: var(--mp-action); }
input:is([type="checkbox"], [type="radio"]):not(.cartouche-point-cb, .amorce-cb):not(#_):not(#_):checked::before { content: ''; display: block; width: 14px; height: 14px; margin: 4px; background: var(--mp-on-action); clip-path: polygon(14% 47%, 0 62%, 39% 100%, 100% 18%, 85% 4%, 38% 68%); }
input:is([type="checkbox"], [type="radio"]):not(.cartouche-point-cb, .amorce-cb):not(#_):not(#_)[type="radio"]:checked::before { width: 10px; height: 10px; margin: 6px; clip-path: circle(50%); }
input:is([type="checkbox"], [type="radio"]):not(.cartouche-point-cb, .amorce-cb):not(#_):not(#_):disabled { opacity: .55; }
:is(.pk-chk, .imp-chk, .rt-row, .bi-src, .imp-flight).off input:is([type="checkbox"], [type="radio"]):not(.cartouche-point-cb, .amorce-cb):not(#_):not(#_):disabled { opacity: 1; }       /* le libellé est déjà atténué : l'atténuation ne se cumule pas */
input:is([type="checkbox"], [type="radio"]):not(.cartouche-point-cb, .amorce-cb):not(#_):not(#_):focus-visible { outline: 2px solid var(--mp-action); outline-offset: 2px; }
@media (forced-colors: active) {
  input:is([type="checkbox"], [type="radio"]):not(.cartouche-point-cb, .amorce-cb):not(#_):not(#_) { -webkit-appearance: auto; appearance: auto; }
  input:is([type="checkbox"], [type="radio"]):not(.cartouche-point-cb, .amorce-cb):not(#_):not(#_):checked::before { content: none; }
}

/* ---- la barre : 60 px, des cibles de 44 px au moins, le texte des boutons en Oswald 700, le drapeau en Roboto Mono 400 ---- */
.toolbar { height: 60px; }
.toolbar .tb-btn, .toolbar .tb-sel, .toolbar .tb-select, .toolbar .tbm-trigger, .toolbar .tb-lang-btn, .toolbar .seg-btn, .toolbar .mp-back-injected {
  box-sizing: border-box; min-width: 44px !important; min-height: 44px !important;
}
.toolbar .tb-btn, .toolbar .tb-sel, .toolbar .tb-select, .toolbar .tbm-trigger, .toolbar .seg-btn { font-family: var(--f-ui); font-weight: 700; }
.toolbar .tb-lang-btn { font-family: 'Roboto Mono', 'Courier New', monospace; font-weight: 400; }
.toolbar .tb-seg { height: auto; min-height: 44px; }
/* le séparateur qui suit le groupe des fichiers : visible à toutes les largeurs (les modules masquent les leurs quand la barre se resserre) */
.toolbar > .tb-sep.tb-files-end { display: block; }
/* dans la suite, le module laisse le thème à l'accueil : sa liste de thème n'est pas là (le drapeau reste) */
html.mp-in-shell #theme-select, html.mp-in-shell #theme, html.mp-in-shell [aria-controls="tbm-list-theme-select"], html.mp-in-shell [aria-controls="tbm-list-theme"] { display: none !important; }
@@BAR_CSS@@
/* la barre au téléphone : sous 720 px, le seuil de la suite, les cinq premières étapes de la séquence ci-dessus sont prises (la sixième se mesure) ; ces deux règles disent, dès la première peinture et sans attendre le script, ce que les étapes 3 et 4 disent déjà
   (même rendu, elles ne changent rien de plus). Le libellé d'une liste de la barre (« Théâtre ») est masqué (la liste garde son nom accessible) ;
   dans la suite, un bouton de réglage à texte et à icône (Affichage) n'a plus que l'icône (son infobulle et son nom accessible gardent son nom : uiBarDisplaySync) */
@media (max-width: 719.98px) {
  .toolbar .tb-label { display: none; }
  html.mp-in-shell #btn-display > span, html.mp-in-shell #btn-display > .dsp-chev { display: none; }
}
/* ---- au doigt : 44 px, et des champs de 16 px au téléphone (charte C4 ; ce que le bloc dit ici vaut pour les sept outils et pour l'accueil, qui en prend la feuille) ----
   Sous « pointer: coarse » seulement : la souris ne change pas. La règle grandit la zone de toucher, pas le dessin (un bouton-icône garde son icône, centrée : min-height et min-width,
   pas de height ni de padding). Exclus : cases à cocher et boutons radio (leur libellé, s'il se touche, compte), liens dans une phrase (a[href] n'y est pas), tout ce qui est dans une carte Leaflet (.leaflet-container : repères, croix des fiches, attribution : le module qui veut une commande de carte plus grande le dit lui-même),
   lignes d'un menu ouvert (déjà à 44 px). Une règle d'un module qui l'emporte par sa spécificité est corrigée dans le module, sous la même condition. */
@media (pointer: coarse) {
  :where(:is(button, [role="button"], [role="tab"], .tbm-trigger, summary, select, textarea,
    input:not([type="checkbox"]):not([type="radio"]):not([type="hidden"])):not(.leaflet-marker-icon):not(.leaflet-container *)) { min-width: 44px; min-height: 44px; }
  /* cases à cocher et boutons radio : la zone de toucher est le libellé qui les porte, 44 × 44 au moins ; la case fait 24 px (sa règle est plus haut) et ne grandit pas avec la zone. Un libellé en ligne devient une boîte en ligne qui centre sa case et son texte (:where : le module qui dit autre chose l'emporte) */
  label:has(> input[type="checkbox"], > input[type="radio"]):not(.leaflet-container *) { min-width: 44px; min-height: 44px; box-sizing: border-box; align-content: center; }
  :where(label:has(> input[type="checkbox"], > input[type="radio"]):not(.leaflet-container *)) { display: inline-flex; align-items: center; column-gap: .35em; }
  /* « Ouvrir » du Briefing Generator rend 3 px de son espacement à la marque de la barre, qui a 44 px (+ 4,5 px) : la barre garde les mêmes étapes de réduction (l'id l'emporte sur la feuille de l'outil, 10 px à gauche) */
  .toolbar #btn-load { padding-left: 7px; }
}
/* au téléphone (sous 720 px, le seuil de la suite), le texte des champs est à 16 px : un iPhone zoomerait sur la page à la saisie sinon ; les listes des barres (.toolbar, le rail de l'accueil) ne sont pas des champs.
   :is() prend la spécificité de son argument le plus fort (celui des :not de input) pour toute la liste : la taille de la suite l'emporte sur les 11 à 13 px des modules, textarea comprise */
@media (pointer: coarse) and (max-width: 719.98px) {
  :is(input:not([type="checkbox"]):not([type="radio"]):not([type="hidden"]):not([type="range"]):not([type="file"]):not([type="color"]):not([type="button"]):not([type="submit"]):not([type="image"]), select, textarea,
    .tbm-trigger:not(.toolbar .tbm-trigger):not(.rail .tbm-trigger)) { font-size: 16px; }
}
/* Les champs de saisie sont sombres, à texte clair, dans les quatre thèmes : le papier sert aux documents, pas à la saisie. Trois jetons par thème (fond, texte, indice) ; un outil ouvert sans thème posé prend ceux de cw-nato.
   :where() garde la spécificité à zéro : le repli sur :root ne l'emporte jamais sur le jeton du thème posé sur le body. Le chevron des listes (.tbm-field) se dessine en --mp-field-hint. */
:where(:root), :where(body[data-theme="cw-nato"]) { --mp-field-bg: #17140d; --mp-field-fg: #e6dcc4; --mp-field-hint: #b3a789; }
:where(body[data-theme="cw-soviet"]) { --mp-field-bg: #14150f; --mp-field-fg: #e6dcc4; --mp-field-hint: #b3a789; }
:where(body[data-theme="modern-nato"]) { --mp-field-bg: #0f1216; --mp-field-fg: #e6dcc4; --mp-field-hint: #b3a789; }
:where(body[data-theme="modern-east"]) { --mp-field-bg: #15110c; --mp-field-fg: #e6dcc4; --mp-field-hint: #b3a789; }
@@TOKENS_CSS@@
:where(input, textarea)::placeholder { color: var(--mp-field-hint); opacity: 1; }
/* MP-20 begin */
/* Contrastes (texte sous 18 px, 4,5 : 1 au moins) : couleur du texte seule, la palette commune ne bouge pas. */
:where(body[data-theme="cw-nato"]) .toast-action { color: #c49037; }
/* au focus clavier, le libellé de la liste de thème (fond de survol) prend une couleur qui tient 4,5 : 1 dans les quatre thèmes */
.toolbar .tb-select:focus-visible, .toolbar .tb-sel:focus-visible { color: var(--paper-light); }
/* le bouton « Remise à zéro » du HQ et du BG : une seule couleur par thème (la plus claire des deux anciennes), la même dans les deux outils ; :not(:hover) pour que le survol garde la sienne */
:where(body[data-theme="cw-nato"]) .wing-action-reset:not(:hover) { color: #c17064; }
:where(body[data-theme="cw-soviet"]) .wing-action-reset:not(:hover) { color: #b27171; }
:where(body[data-theme="modern-nato"]) .wing-action-reset:not(:hover) { color: #818181; }
:where(body[data-theme="modern-east"]) .wing-action-reset:not(:hover) { color: #aa7373; }
:where(body[data-theme="cw-nato"]) .ui-note { color: #ab9e78; }
:where(body[data-theme="cw-nato"]) .ui-sum { color: #cbc2aa; }
:where(body[data-theme="cw-soviet"]) .ui-note { color: #95a08a; }
:where(body[data-theme="cw-soviet"]) .ui-ext { color: #879279; }
:where(body[data-theme="cw-soviet"]) .ui-sum { color: #9fa995; }
:where(body[data-theme="modern-nato"]) .ui-note { color: #8e9ca7; }
:where(body[data-theme="modern-nato"]) .ui-sum { color: #929fab; }
:where(body[data-theme="modern-east"]) .ui-note { color: #989e8a; }
:where(body[data-theme="modern-east"]) .ui-ext { color: #888e78; }
:where(body[data-theme="modern-east"]) .ui-sum { color: #9da28f; }
/* Soviet et Modern Eastern Bloc : le sous-titre de la barre, l'état d'une coordonnée (Datacard Generator) et le numéro d'étape d'un tableau (Flight Configurator) à 4,5 : 1 au moins ; le tampon de la barre (« NAV LOG // RESTRICTED » et ses pareils), texte et bordure.
   Le sélecteur du thème est nu (non :where) : les règles de couleur des outils, de même poids sinon, ne les défont pas. */
body[data-theme="cw-soviet"] :is(.ed-coord.ok, .rt-tab .rt-n) { color: #9aac85; }
body[data-theme="modern-east"] :is(.ed-coord.ok, .rt-tab .rt-n) { color: #97a081; }
body[data-theme="cw-soviet"] .tb-classif { color: #d59595; border-color: #d59595; }
body[data-theme="modern-east"] .tb-classif { color: #d08a8a; border-color: #d08a8a; }
/* Soviet et Modern Eastern Bloc : les derniers textes pâles (Datacard Generator : étiquette .snap-tag, nombre d'unités .rt-u, en-tête du tableau d'emport ; Flight Configurator : .rt-sub ; barre d'onglets du bas ; Recon Station : onglet inactif de sa barre)
   à 4,5 : 1 au moins contre chaque arrêt du fond réel : la teinte et la saturation du texte ne bougent pas (HSL, luminosité seule). */
body[data-theme="cw-soviet"] :is(.snap-tag, .rt-u, .rt-sub) { color: #809766; }
body[data-theme="cw-soviet"] .lo-tab th { color: #809766; }
body[data-theme="cw-soviet"] .ui-tabbar > [role="tab"]:not(.current) { color: #809766; }
body[data-theme="cw-soviet"] .tab-btn:not(.active) { color: #809766; }
body[data-theme="modern-east"] :is(.snap-tag, .rt-u, .rt-sub) { color: #86906c; }
body[data-theme="modern-east"] .lo-tab th { color: #86906c; }
body[data-theme="modern-east"] .ui-tabbar > [role="tab"]:not(.current) { color: #86906c; }
body[data-theme="modern-east"] .tab-btn:not(.active) { color: #86906c; }
/* Cold War NATO et Modern NATO : le même tampon, texte et bordure, éclairci en luminosité seule (la teinte ne bouge pas) jusqu'à 4,5 : 1 au moins contre chaque arrêt du fond de la barre ; ce sont les valeurs que le Recon Station, le Field Manual et HQ donnaient déjà au texte */
body[data-theme="cw-nato"] .tb-classif { color: #d4847b; border-color: #d4847b; }
body[data-theme="modern-nato"] .tb-classif { color: #898989; border-color: #898989; }
/* MP-20 end */
/* ---- la barre d'onglets du bas (téléphone et tablette : sous 1 024 px ; au-dessus, elle n'existe pas) : un seul style, une seule hauteur (68 px, plus la zone sûre du bas), des onglets de même largeur sans défilement ni fondu ;
   pictogramme au-dessus, libellé dessous sur une ligne, entier. Le module pose <nav class="ui-tabbar" role="tablist"> et ses boutons <button role="tab" data-tab> (.tab-ico, puis le libellé) ; uiTabsMark() marque l'onglet courant ;
   le toast se pose au-dessus (toastPlace). Les sections d'un onglet se montrent par les règles du module ; une section seule dans son onglet porte data-solo (uiTabsSolo) : ni en-tête, ni bordure, toujours ouverte ---- */
.ui-tabbar { display: none; }
@media (max-width: 1023.98px) {
  .ui-tabbar {
    display: flex; position: fixed; left: 0; right: 0; bottom: 0; z-index: 999;
    box-sizing: border-box; height: calc(68px + env(safe-area-inset-bottom, 0px));
    padding: 6px 4px calc(6px + env(safe-area-inset-bottom, 0px)); gap: 2px; overflow: hidden;
    background: linear-gradient(180deg, var(--olive-dark) 0%, var(--olive-deep) 100%);
    border-top: 2px solid var(--amber-dark);
  }
  .ui-tabbar > [role="tab"] {
    flex: 1 1 0; min-width: auto; min-height: 44px; box-sizing: border-box; overflow: hidden; white-space: nowrap;
    display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; text-align: center;
    background: transparent; border: 1px solid transparent; color: var(--khaki-light); cursor: pointer; transition: all .15s;
    font-family: var(--f-ui); font-weight: 700; font-size: 12px; letter-spacing: .3px; line-height: 1.15; text-transform: uppercase; padding: 6px 2px;
  }
  .ui-tabbar > [role="tab"] .tab-ico { display: flex; justify-content: center; align-items: center; height: 20px; line-height: 1; }
  .ui-tabbar > [role="tab"] .tab-ico svg { display: block; flex: none; }
  .ui-tabbar > [role="tab"].current { background: var(--mp-action); color: var(--mp-on-action); border-color: var(--mp-action); }
  .ui-tabbar > [role="tab"]:active { transform: translateY(1px); }
  .ed-section[data-solo] { border: none; }
  .ed-section[data-solo] > summary { display: none; }
  .ed-section[data-solo] > .ed-content { display: flex !important; padding: 0; padding-top: 8px; }
  /* le clavier de l'écran est ouvert (uiKbCheck pose html.ui-kb) : la barre se cache et le contenu (.app) reprend sa place, jusqu'au bas de la fenêtre visible */
  html.ui-kb .ui-tabbar { display: none; }
  html.ui-kb .app { bottom: var(--ui-kb-bottom, 0px); }
}
@media print { .ui-tabbar { display: none !important; } }
"""

_JS = r"""
/* ---- dans la suite : le module le sait par window.self !== window.top, à son démarrage ---- */
try { if (window.self !== window.top) document.documentElement.classList.add('mp-in-shell'); } catch (e) { document.documentElement.classList.add('mp-in-shell'); }

/* ---- la garde commune des copies clé par clé : un objet lu d'un fichier, du stockage, d'un paquet, d'une route, d'un .miz ou d'un message ne se recopie pas par ces trois clés (__proto__ changerait le prototype de la copie) ---- */
function uiKeyOk(k) { return k !== '__proto__' && k !== 'constructor' && k !== 'prototype'; }
/* Copie propre d'un objet lu (fichier, stockage, .miz, message) : clé par clé, sans les clés qui changent un prototype ; Object.assign(uiCopy(x), extras) remplace Object.assign({}, x, extras) */
function uiCopy(o) { const r = {}; if (o && typeof o === 'object') Object.keys(o).forEach(k => { if (uiKeyOk(k)) r[k] = o[k]; }); return r; }

/* ---- Salle des cartes (cartes-nuit, cartes-jour) : la casse des textes, calculée à l'affichage ; sous les quatre autres thèmes, aucun de ces textes ne change ---- */
/* Les sigles que la casse de titre garde en capitales */
const UI_KEEP_CAPS = ['SITAC', 'ATC', 'HQ', 'MGRS', 'UHF', 'VHF', 'FM', 'DCS', 'METAR'];
function uiCartes() { return /^cartes-/.test(document.body.getAttribute('data-theme') || ''); }
function uiArchives() { return /^archives-/.test(document.body.getAttribute('data-theme') || ''); }
/* Archives, le panneau en formulaire : le titre d'une section au rang `rank` (0 = A), sans son numéro d'origine ; les cases des rangées d'une section, numérotées à la suite de `n` (une case sans libellé n'a pas de numéro) : rend le dernier numéro.
   Calculés à l'affichage, les dictionnaires ne changent pas. */
function uiArTitle(rank, title) { return String.fromCharCode(65 + rank) + '. ' + String(title).replace(/^\s*\d\d\s+/, ''); }
function uiArBoxes(section, n) {
  section.querySelectorAll(':scope > .ed-content > .ed-field-row > .ed-field > label').forEach(l => { if (l.textContent.trim()) l.dataset.arn = ++n; else delete l.dataset.arn; });
  return n;
}

/* Le critère « ordinateur » de la suite : un pointeur précis qui survole (souris, pavé tactile), relu à chaque appel. Écrit ici une seule fois : la recherche des listes, la saisie sur place du Datacard et du Briefing le prennent. */
const UI_FINE = '(hover: hover) and (pointer: fine)';
function uiFinePointer() { return !!(window.matchMedia && window.matchMedia(UI_FINE).matches); }
/* Le critère suit en direct : fn est appelée quand il change (une souris branchée ou débranchée, un clavier ajouté ou retiré à la tablette) */
function uiFineWatch(fn) {
  const q = window.matchMedia && window.matchMedia(UI_FINE);
  if (!q) return;
  if (q.addEventListener) q.addEventListener('change', fn); else if (q.addListener) q.addListener(fn);
}
/* Casse de titre : chaque mot à capitale, le reste en minuscules, sauf les sigles de la liste */
function uiTitleCase(s) {
  return String(s).toLowerCase().replace(/(^|[\s(\/·-])([^\s)\/·-]+)/g, (m, sep, w) => {
    const bare = w.replace(/[^A-Za-zÀ-ÿ]/g, '').toUpperCase();
    return sep + (UI_KEEP_CAPS.indexOf(bare) !== -1 ? w.toUpperCase() : w.replace(/^([^A-Za-zÀ-ÿ0-9]*)([a-zà-ÿ])/, (mm, lead, c) => lead + c.toUpperCase()));       /* la première lettre du mot, après un guillemet ou une parenthèse qui l'ouvre */
  });
}
/* La casse d'une valeur saisie : toute en capitales, elle passe en casse de titre ; avec une minuscule, elle s'écrit telle que tapée */
function uiUserCase(v) { const s = String(v === undefined || v === null ? '' : v); return s === s.toUpperCase() ? uiTitleCase(s) : s; }
/* Le titre d'une section du panneau, sans son numéro ni ses capitales (« 03 SITAC » → « SITAC », « 05 PLAN RADIO » → « Plan radio ») ; les dictionnaires ne changent pas */
function uiPanelTitle(s) {
  const m = /^\s*\d\d\s+(.*)$/.exec(s), r = (m ? m[1] : s).toLowerCase()
    .replace(/[^\s()\/·-]+/g, w => UI_KEEP_CAPS.indexOf(w.replace(/[^A-Za-zÀ-ÿ]/g, '').toUpperCase()) !== -1 ? w.toUpperCase() : w);
  return r.charAt(0).toUpperCase() + r.slice(1);
}
/* Un changement de thème (le shell pose l'attribut lui-même, sans passer par applyTheme) : fn(thème, thème d'avant) ; rien si le thème n'a pas changé */
function uiThemeWatch(fn) {
  let seen = document.body.getAttribute('data-theme');
  new MutationObserver(() => {
    const now = document.body.getAttribute('data-theme'), was = seen;
    if (now === was) return;
    seen = now;
    fn(now, was);
  }).observe(document.body, { attributes: true, attributeFilter: ['data-theme'] });
}
/* les icônes « Tout replier » ne sont reposées que si un des deux thèmes (celui qu'on quitte, celui qu'on prend) est de Salle des cartes : entre les quatre autres, rien ne bouge */
function uiFoldIconsWatch() { uiThemeWatch((now, was) => { if (/^(cartes|archives)-/.test(now) || /^(cartes|archives)-/.test(was)) uiFoldIconsPlace(); }); }
if (document.body) uiFoldIconsWatch(); else document.addEventListener('DOMContentLoaded', uiFoldIconsWatch);

/* ---- l'indicateur de sauvegarde : le shell dit l'état (vide, s, u, n) et sa phrase ; elle s'écrit sous le nom du bouton qui sauvegarde le travail (#btn-save ; #btn-json-export au Datacard Generator), ou sur une ligne sous la barre quand le bouton n'a plus son nom (étape 5) ;
   elle précède aussi son infobulle et son nom accessible (le texte d'origine est gardé dans data-mp-t0, jamais préfixé deux fois). Le mot et la ligne sont cachés au lecteur d'écran : le nom accessible dit déjà la phrase ---- */
const UISV = { st: 'vide', phrase: '', line: null, hold: false };
/* Le Route Planner demande que la ligne se cache tant que le clavier de l'écran est levé (la recherche de la carte et les champs du panneau ont besoin de toute la hauteur visible) : elle revient quand le clavier se ferme */
function uiSvHold(on) {
  on = !!on;
  if (!UISV.sub) { UISV.sub = true; uiKbOnChange(uiSvSync); }
  if (UISV.hold === on) return;
  UISV.hold = on;
  uiSvSync();
}
function uiSvSync() {
  const b = document.getElementById('btn-save') || document.getElementById('btn-json-export');
  if (!b) return;
  const has = UISV.st !== 'vide' && UISV.phrase !== '', bar = b.closest('.toolbar'), lab = b.querySelector('.tb-btn-label');
  let w = b.querySelector('.mp-sv-word');
  if (!w && lab) {
    const col = document.createElement('span'); col.className = 'mp-sv-col';
    lab.parentNode.insertBefore(col, lab); col.appendChild(lab);
    w = document.createElement('span'); w.className = 'mp-sv-word'; w.setAttribute('aria-hidden', 'true'); col.appendChild(w);
  }
  if (w) { w.dataset.st = UISV.st; w.textContent = has ? UISV.phrase : ''; w.hidden = !has; }
  if (!bar) return;
  if (!UISV.line) {
    UISV.line = document.createElement('div'); UISV.line.className = 'mp-sv-line'; UISV.line.setAttribute('aria-hidden', 'true'); UISV.line.hidden = true;
    bar.insertAdjacentElement('afterend', UISV.line);
    if (window.MutationObserver) {                       /* la barre prend ou perd l'étape 5 : la ligne paraît ou s'efface */
      let was = bar.classList.contains('tb-st5');
      new MutationObserver(() => { const now = bar.classList.contains('tb-st5'); if (now !== was) { was = now; uiSvSync(); } }).observe(bar, { attributes: true, attributeFilter: ['class'] });
    }
  }
  const show = has && !(UISV.hold && UIKB.on) && bar.classList.contains('tb-st5'), was = document.body.classList.contains('mp-svl-on');
  UISV.line.dataset.st = UISV.st; UISV.line.textContent = has ? UISV.phrase : ''; UISV.line.hidden = !show;
  document.body.classList.toggle('mp-svl-on', show);
  if (was !== show) window.dispatchEvent(new Event('resize'));       /* la ligne paraît ou s'efface (jamais à un simple changement d'état) : le contenu change de hauteur, les outils se remettent en page */
}
/* La phrase de l'état, dite par une région role="status" aria-live="polite" (hors du shell ; dans le shell, celle de l'accueil parle seule) quand l'état (ou la phrase) change, jamais à chaque recalcul ; vide pour « vide ». Le mot et la ligne gardent leur aria-hidden */
function uiSvSay() {
  if (document.documentElement.classList.contains('mp-in-shell')) return;       /* dans le shell, la région de l'accueil dit la phrase seule : l'outil ne crée pas la sienne */
  let r = document.getElementById('mp-sv-live');
  if (!r) {
    r = document.createElement('div'); r.id = 'mp-sv-live'; r.className = 'mp-sv-live'; r.setAttribute('role', 'status'); r.setAttribute('aria-live', 'polite');
    document.body.appendChild(r);
  }
  const txt = UISV.st !== 'vide' ? UISV.phrase : '', key = UISV.st + '|' + txt;
  if (UISV.said === key) return;
  UISV.said = key;
  r.textContent = txt;
}
window.MP_SAVE_STATE = function (st, phrase) {
  const b = document.getElementById('btn-save') || document.getElementById('btn-json-export');
  if (!b) return;
  UISV.st = st; UISV.phrase = phrase && st !== 'vide' ? phrase : '';
  b.mpSave = UISV.phrase;
  uiSvSay();
  const apply = () => {
    const pre = b.mpSave ? b.mpSave + ' — ' : '';
    ['title', 'aria-label'].forEach(a => {
      const cur = b.getAttribute(a) || '';
      const base = b.mpPre && cur.indexOf(b.mpPre) === 0 ? cur.slice(b.mpPre.length) : cur;       /* le texte d'origine ; l'outil a peut-être retraduit depuis */
      if (a === 'title') b.setAttribute('data-mp-t0', base);
      if (cur !== pre + base) b.setAttribute(a, pre + base);
    });
    b.mpPre = pre;
  };
  apply();
  if (!b.mpObs && window.MutationObserver) {       /* l'outil retraduit ses infobulles (changement de langue) : la phrase les précède de nouveau */
    b.mpObs = new MutationObserver(apply);
    b.mpObs.observe(b, { attributes: true, attributeFilter: ['title', 'aria-label'] });
  }
  uiSvSync();
};

/* ---- la liste de thème suit le thème appliqué (le shell pousse data-theme sur le body du module) ---- */
(function uiThemeFollow() {
  const sync = () => {
    const th = document.body && document.body.getAttribute('data-theme');
    const s = document.getElementById('theme-select') || document.getElementById('theme');
    if (th && s && s.value !== th) s.value = th;
  };
  const go = () => { sync(); new MutationObserver(sync).observe(document.body, { attributes: true, attributeFilter: ['data-theme'] }); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', go); else go();
})();

/* ---- la barre : le même ordre à toutes les largeurs, écrit dans le HTML de chaque module (retour, sigle, les boutons de fichier .tb-file,
   le séparateur .tb-files-end, puis le reste) ; rien ne se déplace, ni selon la largeur ni selon l'état d'un outil (le « Wing » d'HQ reste à sa place).
   Ce qui suit ne sert qu'à raccourcir sans déplacer : la réduction de la barre est écrite une fois, dans la feuille et dans la séquence ci-dessus (sous 720 px : les cinq premières étapes sont prises) ;
   uiBarDisplaySync() tient l'infobulle et le nom accessible d'Affichage ; le passage de 720 px, dans les deux sens, est suivi sans rechargement (uiBarChanged() du module, s'il en a une). ---- */
const UIBAR = { mq: null };
@@BAR_JS@@
function uiBarCompact() { return document.documentElement.classList.contains('mp-in-shell') && !!UIBAR.mq && UIBAR.mq.matches; }
/* Affichage réduit à l'icône (étape 4 de la séquence, ou sous 720 px dans la suite) : l'infobulle et le nom accessible disent « Affichage » ; sinon, ceux du bouton entier (data-i18n-title, et data-i18n-aria-label s'il en a un) */
function uiBarDisplaySync() {
  const d = document.getElementById('btn-display'), lbl = d && d.querySelector(':scope > span');
  if (!d || !lbl) return;
  let title, aria;
  const bar = d.closest('.toolbar');
  if (uiBarCompact() || (bar && bar.classList.contains('tb-st4'))) { title = aria = lbl.textContent.trim(); }
  else {
    title = d.dataset.i18nTitle ? uiT(d.dataset.i18nTitle, d.title) : d.title;
    aria = d.dataset.i18nAriaLabel ? uiT(d.dataset.i18nAriaLabel, title) : null;
  }
  if (d.title !== title) d.title = title;
  if (aria === null) { if (d.hasAttribute('aria-label')) d.removeAttribute('aria-label'); }
  else if (d.getAttribute('aria-label') !== aria) d.setAttribute('aria-label', aria);
}
function uiBarInit() {
  if (UIBAR.mq || !window.matchMedia) return;
  UIBAR.mq = window.matchMedia('(max-width: 719.98px)');
  const dsp = document.getElementById('btn-display');
  if (dsp && window.MutationObserver) new MutationObserver(uiBarDisplaySync).observe(dsp, { attributes: true, attributeFilter: ['title', 'aria-label'], childList: true, characterData: true, subtree: true });
  const go = () => { uiBarDisplaySync(); try { if (typeof uiBarChanged === 'function') uiBarChanged(); } catch (e) { /* le module réagit au passage de 720 px */ } };
  if (UIBAR.mq.addEventListener) UIBAR.mq.addEventListener('change', go); else UIBAR.mq.addListener(go);
  go();
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', uiBarInit); else uiBarInit();

const UIK = { cf: null, top: null, restore: null, ex: null, busy: null };
function uiT(key, fb) { let v; try { v = t(key); } catch (e) { v = key; } return (v === undefined || v === key) ? (fb !== undefined ? fb : key) : v; }

/* ---- la fenêtre de suite : Échap (= croix = Annuler) et le piège du focus, pour la fenêtre du dessus ---- */
function uiModalsOpen() { return Array.prototype.filter.call(document.querySelectorAll('.ui-modal'), m => !m.hidden); }
function uiTopModal() { const c = document.getElementById('ui-confirm'); if (c && !c.hidden) return c; const l = uiModalsOpen(); return l.length ? l[l.length - 1] : null; }
function uiFocusables(m) {
  return Array.prototype.filter.call(m.querySelectorAll('button, input, select, textarea, a[href], [tabindex]'), e =>
    !e.disabled && !e.hidden && e.type !== 'hidden' && e.tabIndex >= 0 && e.getClientRects().length > 0);
}
window.addEventListener('keydown', () => { UIK.top = uiTopModal(); }, true);
window.addEventListener('keydown', e => {
  const m = UIK.top; UIK.top = null;
  if (!m || m.hidden || e.defaultPrevented) return;
  if (e.key === 'Escape') {
    const x = m.querySelector('.ui-close');
    if (x) { e.preventDefault(); x.click(); }
  } else if (e.key === 'Tab') {
    const els = uiFocusables(m);
    if (!els.length) return;
    const first = els[0], last = els[els.length - 1], a = document.activeElement;
    if (e.shiftKey && (a === first || !m.contains(a))) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && (a === last || !m.contains(a))) { e.preventDefault(); first.focus(); }
  }
});

/* ---- askConfirm({ title, text, verb, danger, cancel }) → promesse : true (le verbe) ou false (le bouton de renoncement, la croix, Échap, le fond) ;
   cancel (facultatif) : le libellé du bouton de renoncement, « Annuler » (ui.cancel) s'il manque — dit à chaque appel, la fenêtre est resservie ---- */
function uiConfirmEl() {
  let m = document.getElementById('ui-confirm');
  if (m) return m;
  const mk = (tag, cls, id) => { const e = document.createElement(tag); if (cls) e.className = cls; if (id) e.id = id; return e; };
  m = mk('div', 'ui-modal', 'ui-confirm');
  m.hidden = true;
  m.setAttribute('role', 'dialog'); m.setAttribute('aria-modal', 'true'); m.setAttribute('aria-labelledby', 'ui-confirm-title');
  const bd = mk('div', 'ui-backdrop', 'ui-confirm-backdrop');
  const p = mk('div', 'ui-panel'); p.setAttribute('role', 'document');
  const x = mk('button', 'ui-close', 'ui-confirm-close'); x.type = 'button'; x.textContent = '×';
  const h = mk('h2', 'ui-title', 'ui-confirm-title');
  const tx = mk('p', 'ui-note', 'ui-confirm-text');
  const ac = mk('div', 'ui-actions');
  const no = mk('button', 'ui-btn', 'ui-confirm-cancel'); no.type = 'button';
  const ok = mk('button', 'ui-btn primary', 'ui-confirm-ok'); ok.type = 'button';
  ac.appendChild(no); ac.appendChild(ok);
  p.appendChild(x); p.appendChild(h); p.appendChild(tx); p.appendChild(ac);
  m.appendChild(bd); m.appendChild(p);
  (document.body || document.documentElement).appendChild(m);
  const end = v => { if (UIK.cf) UIK.cf.done(v); };
  x.addEventListener('click', () => end(false));
  no.addEventListener('click', () => end(false));
  ok.addEventListener('click', () => end(true));
  bd.addEventListener('click', e => { if (e.detail >= 2 && UIK.cf && performance.now() - UIK.cf.at < 400) return; end(false); });
  return m;
}
function askConfirm(o) {
  o = o || {};
  if (UIK.cf) UIK.cf.done(false);                      /* une seule question à la fois */
  const m = uiConfirmEl();
  const opener = document.activeElement;
  const $ = id => document.getElementById(id);
  $('ui-confirm-title').textContent = o.title || '';
  const tx = $('ui-confirm-text');
  tx.textContent = o.text || ''; tx.hidden = !o.text;
  $('ui-confirm-close').setAttribute('aria-label', uiT('ui.close'));
  $('ui-confirm-cancel').textContent = o.cancel || uiT('ui.cancel');
  const ok = $('ui-confirm-ok');
  ok.textContent = o.verb || 'OK';
  ok.className = 'ui-btn primary' + (o.danger ? ' danger' : '');
  return new Promise(resolve => {
    UIK.cf = {
      at: performance.now(),
      done: v => {
        UIK.cf = null; m.hidden = true;
        if (opener && opener.focus && opener.isConnected && !opener.disabled) { try { opener.focus({ preventScroll: true }); } catch (e) { /* ignore */ } }
        resolve(!!v);
      }
    };
    m.hidden = false;
    (o.danger ? $('ui-confirm-cancel') : ok).focus({ preventScroll: true });
  });
}

/* ---- le geste « Remplacer » : on fait, on garde l'ancien, un toast à action « Restaurer » 12 s ----
   o.keys : les clés de localStorage que l'action écrit ; o.mem() : copie de l'état en mémoire ; o.back(copie) : remet l'état et redessine ;
   o.run() : l'action (rend false si rien n'a changé ; peut rendre une promesse) ; o.msg : la phrase du résultat, sans « · » (ou une fonction qui la rend, une fois l'action faite). Un second remplacement efface la copie du premier. */
function replaceWithRestore(o) {
  /* La copie d'un geste vaut dès qu'il commence, pas à sa fin : un second geste du même module (même fonction o.back, comparée par son texte : les gestes d'un module partagent la leur) lancé avant la fin du premier,
     ou pendant que le toast « Restaurer » du premier est à l'écran, garde la copie du premier, et « Restaurer » rend l'état d'avant le premier geste. Le toast fermé ou expiré, et aucun geste en cours, la copie suivante remplace l'ancienne.
     Tant qu'un geste dure (UIK.busy, la copie en cours), « Restaurer » ne fait rien et le toast ne paraît qu'à la fin du dernier geste. Un verrou de plus de 30 s est tenu pour oublié. */
  const prev = UIK.restore, bz = UIK.busy;
  const same = p => !!(p && p.back && o.back && String(p.back) === String(o.back));
  const live = !!(prev && UIK.restoreN === showToast._n && mpToastEl().classList.contains('show') && same(prev));
  let snap;
  if (bz && same(bz) && performance.now() - bz.t0 < 30000) snap = bz;
  else if (live) snap = prev;
  else {
    const mem = o.mem ? o.mem() : null;                 /* d'abord la copie en mémoire (un module peut y vider son écriture en attente), puis les clés */
    const ls = {};
    (o.keys || []).forEach(k => { try { ls[k] = localStorage.getItem(k); } catch (e) { ls[k] = null; } });
    snap = { ls: ls, mem: mem, back: o.back, keys: (o.keys || []).slice(), after: null, busy: 0, changed: false, shown: false, msg: '', t0: performance.now() };
  }
  UIK.restore = null;                                    /* le toast d'un geste précédent ne rend rien tant que celui-ci dure ; il en reparaît un (ou le même, si ce geste ne change rien) à sa fin */
  snap.busy++; snap.t0 = performance.now(); UIK.busy = snap;
  const fin = r => {
    snap.busy = Math.max(0, snap.busy - 1);
    if (r !== false) { snap.changed = true; snap.msg = o.msg; }
    if (snap.busy > 0) return r !== false;              /* un autre geste du module dure encore : le dernier posera la copie et le toast */
    if (UIK.busy === snap) UIK.busy = null;
    if (!snap.changed) return false;
    snap.after = uiKeysNow(snap.keys);                  /* l'état écrit après le remplacement : « Restaurer » ne vaut que tant qu'il est encore là */
    UIK.restore = snap;
    if (r === false && snap.shown && UIK.restoreN === showToast._n && mpToastEl().classList.contains('show')) return false;       /* ce geste n'a rien changé : le toast déjà à l'écran vaut toujours */
    showToast((typeof snap.msg === 'function' ? snap.msg() : snap.msg) + ' ·', { action: { label: uiT('ui.restore'), fn: () => uiRestore(snap) }, ms: 12000 });
    UIK.restoreN = showToast._n; snap.shown = true;
    return true;
  };
  let r;
  try { r = o.run(); } catch (e) { fin(false); throw e; }
  return (r && typeof r.then === 'function') ? r.then(fin, e => { fin(false); throw e; }) : fin(r);
}
function uiKeysNow(keys) {
  const r = {};
  keys.forEach(k => { try { r[k] = localStorage.getItem(k); } catch (e) { r[k] = null; } });
  return r;
}
function uiRestoreKeys(snap) {
  Object.keys(snap.ls).forEach(k => { try { if (snap.ls[k] === null) localStorage.removeItem(k); else localStorage.setItem(k, snap.ls[k]); } catch (e) { /* ignore */ } });
}
function uiRestore(snap) {
  if (UIK.restore !== snap) return;
  UIK.restore = null;
  if (snap.after) {                                   /* une de ces clés a changé depuis (Tout effacer, un autre outil, un autre geste) : rien n'est écrit, rien ne revient */
    const now = uiKeysNow(snap.keys);
    if (snap.keys.some(k => now[k] !== snap.after[k])) { showToast(uiT('ui.restore.refused'), { type: 'err' }); return; }
  }
  uiRestoreKeys(snap);
  try { if (snap.back) snap.back(snap.mem); } catch (e) { console.warn('[ui] restauration', e); }
  uiRestoreKeys(snap);                                /* le stockage redevient, à l'octet, celui d'avant le geste */
}

/* ---- le repli : l'état se garde par module (<module>_folds_v1 : { section: true (ouverte) | false (repliée) }) ---- */
function uiFoldRead(key) {
  try { const o = JSON.parse(localStorage.getItem(key)); return (o && typeof o === 'object' && !Array.isArray(o)) ? o : {}; } catch (e) { return {}; }
}
function uiFoldOpen(key, id, defOpen) { const o = uiFoldRead(key); return typeof o[id] === 'boolean' ? o[id] : !!defOpen; }
function uiFoldSave(key, id, open) {
  const o = uiFoldRead(key);
  o[id] = !!open;
  try { localStorage.setItem(key, JSON.stringify(o)); } catch (e) { /* ignore */ }
}
function uiFoldSaveAll(key, map) {
  const o = uiFoldRead(key);
  Object.keys(map).forEach(k => { o[k] = !!map[k]; });
  try { localStorage.setItem(key, JSON.stringify(o)); } catch (e) { /* ignore */ }
}
/* La ligne de résumé d'un en-tête replié : text vide = rien. */
function uiSum(head, text) {
  if (!head) return;
  let s = head.querySelector(':scope > .ui-sum');
  const v = (text === undefined || text === null) ? '' : String(text);
  if (!v) { if (s) s.remove(); return; }
  if (!s) { s = document.createElement('span'); s.className = 'ui-sum'; head.appendChild(s); }
  if (s.textContent !== v) s.textContent = v;
}
function uiFoldAllLabel(anyOpen) { return uiT(anyOpen ? 'ui.foldall' : 'ui.unfoldall'); }
/* « Tout replier » : l'icône posée à droite de l'en-tête de chaque section d'un panneau (deux au moins ; une section seule n'en porte pas, sauf si le panneau demande un seuil d'un : cfg.min).
   heads : les en-têtes du panneau (un <summary>, un <button> enveloppé d'un .ui-fa-box, un en-tête de boîte) ; cfg : { any : une section au moins est ouverte, min : le nombre d'en-têtes à partir duquel l'icône paraît (2 par défaut),
   label(any) : le texte de l'icône (title et aria-label), go() : le geste, qui replie ou déplie toutes les sections du panneau et rappelle uiFoldAll }.
   Le geste est celui de l'icône seule : l'en-tête ne bascule pas. L'icône garde le focus (elle n'est jamais refaite) ; replié ou déplié, seule son image change. */
const UIFA_SVG = {
  fold: '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="7 4 12 9 17 4"/><polyline points="7 20 12 15 17 20"/></svg>',
  unfold: '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="7 9 12 4 17 9"/><polyline points="7 15 12 20 17 15"/></svg>'
};
function uiFoldAllHost(h) { return (h.parentNode && h.parentNode.classList && h.parentNode.classList.contains('ui-fa-box')) ? h.parentNode : h; }
function uiFoldAllOff(heads) {
  Array.prototype.slice.call(heads || []).forEach(h => {
    if (!h) return;
    const b = uiFoldAllHost(h).querySelector(':scope > .ui-foldic');
    if (b) b.remove();
    h.classList.remove('ui-fa-on');
  });
}
function uiFoldAll(heads, cfg) {
  const list = Array.prototype.slice.call(heads || []).filter(Boolean);
  if (list.length < (cfg.min || 2)) { uiFoldAllOff(list); return; }
  const state = cfg.any ? 'fold' : 'unfold', lab = cfg.label(!!cfg.any);
  list.forEach(h => {
    const host = uiFoldAllHost(h);
    let b = host.querySelector(':scope > .ui-foldic');
    if (!b) {
      b = document.createElement('button'); b.type = 'button'; b.className = 'ui-foldic';
      b.addEventListener('click', e => { e.preventDefault(); e.stopPropagation(); if (b._uiGo) b._uiGo(); });
      host.appendChild(b);
    }
    b._uiGo = cfg.go;
    if (b.dataset.state !== state) { b.dataset.state = state; b.innerHTML = UIFA_SVG[state]; }
    if (b.title !== lab) b.title = lab;
    if (b.getAttribute('aria-label') !== lab) b.setAttribute('aria-label', lab);
    h.classList.add('ui-fa-on');
    const cs = getComputedStyle(host);       /* l'icône a la hauteur de l'en-tête, filets compris : un filet sous l'en-tête passe derrière elle */
    const top = cs.borderTopWidth, bot = cs.borderBottomWidth;
    b.style.top = top === '0px' ? '' : '-' + top;
    b.style.bottom = bot === '0px' ? '' : '-' + bot;
  });
}
/* L'icône « Tout replier » reprend la hauteur de son en-tête, filets compris : à chaque changement de thème (les en-têtes de Salle des cartes n'ont plus de filet), elle est reposée sur le filet d'aujourd'hui */
function uiFoldIconsPlace() {
  if (window.UI_KEEP_FOLD_ICONS) return;       /* un outil dont le panneau ne bouge pas (le Briefing Generator) garde ses icônes comme elles étaient */
  document.querySelectorAll('.ui-foldic').forEach(b => {
    if (!b.parentNode || b.parentNode === document.body) return;
    const cs = getComputedStyle(b.parentNode), top = cs.borderTopWidth, bot = cs.borderBottomWidth;
    b.style.top = top === '0px' ? '' : '-' + top;
    b.style.bottom = bot === '0px' ? '' : '-' + bot;
  });
}
function uiJoin(parts) { return parts.filter(p => p !== undefined && p !== null && String(p).trim() !== '').map(p => String(p).trim()).join(' · '); }

/* ---- la barre d'onglets du bas : l'onglet courant (classe current, aria-selected sur lui seul), la section seule d'un onglet (data-solo), le toast au-dessus de la barre ---- */
function uiTabsMark(id) {
  document.querySelectorAll('.ui-tabbar > [role="tab"]').forEach(b => {
    const on = b.dataset.tab === id;
    b.classList.toggle('current', on);
    b.setAttribute('aria-selected', on ? 'true' : 'false');
    b.tabIndex = on ? 0 : -1;                       /* le motif « Tabs » de WAI-ARIA : seul l'onglet courant est dans l'ordre de Tab, les flèches font le reste */
  });
}
/* Les onglets au clavier et leurs sections. panels : { onglet (data-tab) : [éléments que l'onglet montre] } ; chaque onglet reçoit un id et aria-controls (les identifiants séparés d'une espace), chaque section role="tabpanel" et aria-labelledby ;
   un onglet absent de panels (masqué par le format) n'a pas d'aria-controls. À rappeler quand les sections sont refaites. */
function uiTabsWire(panels) {
  document.querySelectorAll('.ui-tabbar > [role="tab"]').forEach(b => {
    const k = b.dataset.tab;
    if (!b.id) b.id = 'tab-' + k;
    const ids = (panels[k] || []).filter(e => e).map(e => {
      if (!e.id) e.id = 'tp-' + (e.dataset.section || k);
      e.setAttribute('role', 'tabpanel'); e.setAttribute('aria-labelledby', b.id);
      return e.id;
    });
    if (ids.length) b.setAttribute('aria-controls', ids.join(' ')); else b.removeAttribute('aria-controls');
  });
  if (!uiTabsWire.bound) { uiTabsWire.bound = true; document.addEventListener('keydown', uiTabsKeydown); }
}
/* ← → Début Fin : l'onglet visible voisin devient courant par le chemin du toucher (son clic) et reçoit le focus, en boucle ; un onglet masqué est sauté */
function uiTabsKeydown(ev) {
  const b = ev.target && ev.target.closest ? ev.target.closest('.ui-tabbar > [role="tab"]') : null, k = ev.key;
  if (!b || ev.ctrlKey || ev.metaKey || ev.altKey || ev.shiftKey || (k !== 'ArrowLeft' && k !== 'ArrowRight' && k !== 'Home' && k !== 'End')) return;
  const tabs = Array.prototype.filter.call(document.querySelectorAll('.ui-tabbar > [role="tab"]'), e => getComputedStyle(e).display !== 'none'), n = tabs.length, cur = tabs.indexOf(b);
  if (cur < 0) return;
  const i = k === 'Home' ? 0 : (k === 'End' ? n - 1 : (cur + (k === 'ArrowRight' ? 1 : -1) + n) % n);
  ev.preventDefault();
  tabs[i].click();
  try { tabs[i].focus(); } catch (e) { /* sans focus */ }
}
/* all : les sections de l'éditeur ; solo : celles qui sont seules dans leur onglet (au format affiché) */
function uiTabsSolo(all, solo) { all.forEach(d => { if (solo.indexOf(d) >= 0) d.setAttribute('data-solo', ''); else d.removeAttribute('data-solo'); }); }
/* Le toast commun (messages_block.py) se pose 12 px au-dessus de la barre d'onglets du bas quand elle est visible (téléphone, tablette) : il ne la recouvre jamais.
   Sans barre d'onglets (grand écran), la variable est ôtée et le toast reste à 20 px du bas. Le shell de la suite lit cette variable pour son propre toast. */
const TOAST_GAP = 12;
function toastPlace() {
  const root = document.documentElement, bar = document.querySelector('.ui-tabbar');
  const r = bar && bar.getClientRects().length ? bar.getBoundingClientRect() : null;
  if (!r || !r.height) { root.style.removeProperty('--mp-toast-bottom'); return; }
  const px = Math.round(root.clientHeight - r.top + TOAST_GAP) + 'px';
  if (root.style.getPropertyValue('--mp-toast-bottom') !== px) root.style.setProperty('--mp-toast-bottom', px);
}
/* ---- le clavier de l'écran est ouvert : une seule détection pour la suite (BG, DG, RP) ----
   Un champ de saisie (input texte, recherche, nombre…, textarea) a le focus ET la hauteur visible a baissé de plus de 120 px depuis le repos, à largeur égale.
   Hauteur visible : visualViewport.height (rendue à l'échelle 1 : un zoom au pincement ne la fait pas baisser), sinon innerHeight. Le repos suit la fenêtre tant qu'aucun champ n'a le focus ;
   un changement de largeur (orientation comprise) le remet. Ouvert : html.ui-kb (la barre d'onglets se cache, le toast retombe à 20 px du bas) et --ui-kb-bottom (la part du bas de la fenêtre que le clavier recouvre
   sans réduire la fenêtre, 0 sinon). uiKbOnChange(fn) : fn(ouvert) à chaque changement. */
const UIKB = { rest: 0, w: 0, on: false, subs: [], ready: false };
const UIKB_DROP = 120;
function uiKbVis() { const v = window.visualViewport; return v ? v.height * v.scale : window.innerHeight; }
function uiKbIsField(el) {
  if (!el || !el.tagName) return false;
  if (el.tagName === 'TEXTAREA') return true;
  return el.tagName === 'INPUT' && /^(text|search|number|tel|email|url|password)$/.test(el.type);
}
function uiKbCheck() {
  const w = window.innerWidth, vis = uiKbVis(), field = uiKbIsField(document.activeElement);
  if (w !== UIKB.w) { UIKB.w = w; UIKB.rest = vis; }
  const on = field && UIKB.rest - vis > UIKB_DROP;
  if (!on && (!field || vis > UIKB.rest)) UIKB.rest = vis;
  const root = document.documentElement, v = window.visualViewport;
  if (on) {
    const px = v && v.scale === 1 ? Math.max(0, Math.round(window.innerHeight - v.offsetTop - v.height)) + 'px' : '0px';
    if (root.style.getPropertyValue('--ui-kb-bottom') !== px) root.style.setProperty('--ui-kb-bottom', px);
  } else if (root.style.getPropertyValue('--ui-kb-bottom')) root.style.removeProperty('--ui-kb-bottom');
  if (on === UIKB.on) return;
  UIKB.on = on;
  root.classList.toggle('ui-kb', on);
  toastPlace();
  UIKB.subs.forEach(f => f(on));
}
function uiKbOnChange(fn) { UIKB.subs.push(fn); }
function uiKbInit() {
  if (UIKB.ready) return;
  UIKB.ready = true;
  window.addEventListener('resize', uiKbCheck);
  if (window.visualViewport) window.visualViewport.addEventListener('resize', uiKbCheck);
  document.addEventListener('focusin', uiKbCheck);
  document.addEventListener('focusout', () => setTimeout(uiKbCheck, 0));
  uiKbCheck();
}
function initToastPlace() {
  const bar = document.querySelector('.ui-tabbar');
  if (bar && window.ResizeObserver) new ResizeObserver(toastPlace).observe(bar);
  window.addEventListener('resize', toastPlace);
  uiKbInit();
  toastPlace();
}

/* ---- la fenêtre d'export (BG, DG) : format, pages, nom du fichier ----
   cfg : modal (id de la fenêtre), title, note { pdf, png, kb? }, pages [{ id, label, dis }], page (le choix de départ), pick (élément montré sous les pages quand page === 'pick'),
         defName(fmt, page) → nom sans extension, ext(fmt, page) → '.pdf' | '.png' | '.zip', count(page) → nombre de pages choisies, clean(nom), go({ fmt, page, name }),
         send (facultatif, avec note.kb) : le libellé du bouton du troisième format, « Kneeboard » (dans le shell seulement : les pages vont au Flight Configurator) ; ce format n'a pas de nom de fichier.
         note.rr (facultatif) : le format « Ready Room » (le BG, dans une Ready Room), avec rrEl (l'élément de l'outil, montré entre Format et Pages), rrReady() (faux : le bouton est inactif) et send ; son nom de fichier reste */
function uiExportEl(id) { return document.getElementById(id); }
function uiExportFmts(cfg) { const n = cfg.note || {}; return ['pdf', 'png'].concat(n.kb ? ['kb'] : [], n.rr ? ['rr'] : []); }
function uiExportBuild(cfg) {
  const m = uiExportEl(cfg.modal), body = m.querySelector('.ui-xbody');
  const mk = (tag, cls, id) => { const e = document.createElement(tag); if (cls) e.className = cls; if (id) e.id = id; return e; };
  body.textContent = '';
  const f1 = mk('div', 'ui-field');
  const l1 = mk('span', 'ui-lbl', 'export-fmt-lbl'); l1.textContent = uiT('ui.fmt');
  const s1 = mk('div', 'ui-seg'); s1.setAttribute('role', 'group'); s1.setAttribute('aria-labelledby', 'export-fmt-lbl');
  uiExportFmts(cfg).forEach(v => {
    const b = mk('button', 'ui-seg-btn', 'export-fmt-' + v); b.type = 'button'; b.dataset.v = v; b.textContent = v === 'kb' ? 'Kneeboard' : v === 'rr' ? 'Ready Room' : v.toUpperCase();
    b.addEventListener('click', () => { UIK.ex.fmt = v; uiExportSync(true); });
    s1.appendChild(b);
  });
  const n1 = mk('p', 'ui-note', 'export-fmt-note');
  f1.appendChild(l1); f1.appendChild(s1); f1.appendChild(n1);
  const f2 = mk('div', 'ui-field');
  const l2 = mk('span', 'ui-lbl', 'export-pg-lbl'); l2.textContent = uiT('ui.pages');
  const s2 = mk('div', 'ui-seg'); s2.setAttribute('role', 'group'); s2.setAttribute('aria-labelledby', 'export-pg-lbl');
  cfg.pages.forEach(p => {
    const b = mk('button', 'ui-seg-btn', 'export-pg-' + p.id); b.type = 'button'; b.dataset.v = p.id; b.textContent = p.label; if (p.dis) b.disabled = true;
    b.addEventListener('click', () => { UIK.ex.page = p.id; uiExportSync(true); });
    s2.appendChild(b);
  });
  f2.appendChild(l2); f2.appendChild(s2);
  if (cfg.pick) { const w = mk('div', 'ui-pick', 'export-pick'); w.appendChild(cfg.pick); f2.appendChild(w); }
  const f3 = mk('div', 'ui-field', 'export-fname-field');
  const l3 = mk('label', 'ui-lbl'); l3.setAttribute('for', 'export-png-fname'); l3.textContent = uiT('ui.fname');
  const r3 = mk('div', 'ui-row');
  const inp = mk('input', 'ui-in', 'export-png-fname');
  inp.type = 'text'; inp.autocomplete = 'off'; inp.setAttribute('autocapitalize', 'off'); inp.spellcheck = false; inp.maxLength = 100;
  inp.addEventListener('input', () => { UIK.ex.name = inp.value; UIK.ex.edited = true; uiExportSync(false); });
  inp.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); if (!e.repeat) uiExportGo(); } });
  const ext = mk('span', 'ui-ext', 'export-png-ext');
  r3.appendChild(inp); r3.appendChild(ext); f3.appendChild(l3); f3.appendChild(r3);
  const ac = mk('div', 'ui-actions');
  const no = mk('button', 'ui-btn', 'export-cancel'); no.type = 'button'; no.textContent = uiT('ui.cancel');
  no.addEventListener('click', uiExportClose);
  const go = mk('button', 'ui-btn primary', 'export-png-go'); go.type = 'button';
  const gl = mk('span', '', 'export-go-label'); gl.textContent = uiT('ui.export');
  const gc = mk('span', '', 'export-png-count');
  go.appendChild(gl); go.appendChild(gc);
  go.addEventListener('click', uiExportGo);
  ac.appendChild(no); ac.appendChild(go);
  body.appendChild(f1); body.appendChild(f2); body.appendChild(f3); body.appendChild(ac);
  if (cfg.rrEl) { const w = mk('div', 'ui-field', 'export-rr-field'); w.appendChild(cfg.rrEl); body.insertBefore(w, f2); }
}
function uiExportSync(rename) {
  const x = UIK.ex; if (!x) return;
  const c = x.cfg, $ = id => document.getElementById(id);
  uiExportFmts(c).forEach(v => $('export-fmt-' + v).setAttribute('aria-pressed', String(x.fmt === v)));
  c.pages.forEach(p => $('export-pg-' + p.id).setAttribute('aria-pressed', String(x.page === p.id)));
  $('export-fmt-note').textContent = c.note[x.fmt];
  const pk = $('export-pick'); if (pk) pk.hidden = x.page !== 'pick';
  const inp = $('export-png-fname');
  if (rename && !x.edited) { x.name = c.clean(c.defName(x.fmt, x.page)); inp.value = x.name; }
  $('export-png-ext').textContent = x.fmt === 'kb' ? '' : c.ext(x.fmt, x.page);
  const kb = x.fmt === 'kb', rr = x.fmt === 'rr', n = c.count(x.page);
  const rf = $('export-rr-field'); if (rf) rf.hidden = !rr;
  $('export-fname-field').hidden = kb;       /* « Kneeboard » : rien n'est téléchargé, aucun nom de fichier */
  if (!x.busy) {       /* pendant un envoi, le bouton dit son avancement */
    $('export-go-label').textContent = kb || rr ? c.send : uiT('ui.export');
    $('export-png-count').textContent = ((x.fmt === 'png' || kb || rr) && n > 1) ? ' (' + n + ')' : '';
  }
  $('export-png-go').disabled = n === 0 || (!kb && c.clean(x.name) === '') || (rr && !c.rrReady()) || x.busy;
}
function uiExportOpen(cfg) {
  const m = uiExportEl(cfg.modal);
  UIK.ex = { cfg: cfg, fmt: 'pdf', page: cfg.page || 'all', name: '', edited: false, busy: false, opener: document.activeElement, at: performance.now() };
  m.querySelector('.ui-title').textContent = cfg.title;
  m.querySelector('.ui-close').setAttribute('aria-label', uiT('ui.close'));
  uiExportBuild(cfg);
  uiExportSync(true);
  m.hidden = false;
  const go = document.getElementById('export-png-go');
  (go && !go.disabled ? go : document.getElementById('export-fmt-pdf')).focus({ preventScroll: true });       /* le bouton principal, comme toute fenêtre de suite */
}
/* Le module change ce que la fenêtre propose (cases cochées, pages) : elle se met à jour sans toucher au nom écrit à la main. */
function uiExportRefresh(rename) { if (UIK.ex) uiExportSync(rename !== false); }
function uiExportClose() {
  const x = UIK.ex; if (!x) return;
  const m = uiExportEl(x.cfg.modal);
  m.hidden = true;
  UIK.ex = null;
  const o = x.opener;
  if (o && o.focus && o.isConnected && !o.disabled) { try { o.focus({ preventScroll: true }); } catch (e) { /* ignore */ } }
}
function uiExportGo() {
  const x = UIK.ex; if (!x || x.busy) return;
  const c = x.cfg, name = c.clean(x.name);
  if ((name === '' && x.fmt !== 'kb') || c.count(x.page) === 0 || (x.fmt === 'rr' && !c.rrReady())) return;
  c.go({ fmt: x.fmt, page: x.page, name: name });
}
function uiExportBusy(on) { if (UIK.ex) { UIK.ex.busy = !!on; document.getElementById('export-png-go').disabled = !!on || document.getElementById('export-png-go').disabled; if (!on) uiExportSync(false); } }
function uiExportBind(modalId) {
  const m = document.getElementById(modalId);
  m.querySelector('.ui-close').addEventListener('click', uiExportClose);
  m.querySelector('.ui-backdrop').addEventListener('click', e => { if (e.detail >= 2 && UIK.ex && performance.now() - UIK.ex.at < 400) return; uiExportClose(); });
}
/* Le PDF : le nom saisi devient le titre du document le temps de l'impression, les pages non choisies sont masquées (hide : les éléments à masquer ; last : la dernière page visible, qui reçoit .ui-print-last pour que le module n'y force pas de saut de page) ; puis tout revient. */
function uiPrintAs(name, hide, last) {
  const title = document.title, hidden = (hide || []).filter(Boolean);
  let done = false;
  const apply = () => { document.title = name; hidden.forEach(e => e.classList.add('ui-print-hide')); if (last) last.classList.add('ui-print-last'); };
  const undo = () => {
    if (done) return; done = true;
    window.removeEventListener('beforeprint', apply); window.removeEventListener('afterprint', undo);
    document.title = title; hidden.forEach(e => e.classList.remove('ui-print-hide')); if (last) last.classList.remove('ui-print-last');
  };
  window.addEventListener('beforeprint', apply);
  window.addEventListener('afterprint', undo);
  apply();
  setTimeout(() => { try { window.print(); } catch (e) { undo(); } }, 50);
}
"""


_TBM_CSS = r"""
/* ---------- Listes de la barre au thème de l'interface ----------
   Le <select> reste dans la page, masqué ; un bouton de mêmes classes prend sa place (voir initToolbarMenus). */
select[data-tbm-src] { display: none !important; }
.tbm-trigger { display: inline-block; text-align: left; white-space: nowrap; }
.tbm-lbl { display: block; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; text-align: left; padding: 4px 0; margin: -3.25px 0 -2.75px; pointer-events: none; }
.tbm-lbl.tbm-has-chip { position: relative; padding-left: 27px; }
.tbm-chip { display: inline-block; box-sizing: border-box; flex: none; width: 18px; height: 18px; margin-right: 8px; border-radius: 3px; text-align: center; font: 700 12px/18px var(--f-ui); letter-spacing: 0; text-transform: none; color: #f4ecd8; }
.tbm-lbl > .tbm-chip { position: absolute; left: 1px; top: 50%; margin: -9px 0 0; }
.tbm-chip.tbm-chip-ink { box-shadow: 0 0 0 1px #f4ecd8; }
.tbm-opt > .tbm-chip { margin-right: -2px; }       /* dans la liste ouverte : 10 px d'écart de la ligne moins 2 = 8 px entre le carré et le texte */
.tbm-lbl::after { content: attr(data-w); display: block; height: 0; overflow: hidden; visibility: hidden; white-space: pre; }
@supports (width: calc-size(max-content, round(up, size, 1px))) { .tbm-lbl::after { width: calc-size(max-content, round(up, size, 1px)); } }
.tbm-trigger-open { border-color: var(--amber) !important; }
.tbm-panel {
  position: fixed; z-index: 10500; min-width: 180px; max-width: min(340px, calc(100vw - 16px));
  max-height: min(62vh, 440px); overflow-y: auto; overscroll-behavior: contain;
  background: linear-gradient(180deg, var(--olive-dark) 0%, var(--olive-deep) 100%);
  border: 1px solid var(--amber-dark); border-top: 3px solid var(--amber);
  box-shadow: 0 12px 28px rgba(0,0,0,.55), 0 2px 0 rgba(0,0,0,.35);
  padding: 4px 0; margin: 0; list-style: none; scrollbar-width: thin; scrollbar-color: var(--amber-dark) transparent;
  transform-origin: top left; animation: tbm-in .12s ease-out;
}
@keyframes tbm-in { from { opacity: 0; transform: translateY(-4px); } to { opacity: 1; transform: none; } }
.tbm-head {
  font-family: var(--f-ui); font-weight: 500; font-size: 12px; letter-spacing: 1.8px; text-transform: uppercase;
  color: color-mix(in srgb, var(--paper) 72%, var(--olive-dark)); padding: 8px 14px 6px; border-bottom: 1px solid rgba(168,154,114,.25); margin-bottom: 2px;
}
.tbm-opt {
  position: relative; display: flex; align-items: center; gap: 10px; min-height: 44px; padding: 0 16px 0 18px;
  font-family: var(--f-ui); font-weight: 500; font-size: 13px; letter-spacing: 1.3px; text-transform: uppercase;
  color: var(--paper); cursor: pointer; white-space: nowrap; user-select: none;
}
.tbm-opt + .tbm-opt { border-top: 1px solid rgba(168,154,114,.14); }
.tbm-list .tbm-group { margin-top: 2px; border-top: 1px solid rgba(168,154,114,.25); list-style: none; }
.tbm-opt .tbm-mark { width: 7px; height: 7px; flex: none; transform: rotate(45deg); border: 1px solid var(--khaki); }
/* Lisibilité (WCAG 4,5 au moins, haut et bas du dégradé, quatre thèmes) : l'en-tête, la ligne choisie et la ligne survolée prennent un ton dérivé des variables du thème (aucune ne change) ; l'accent ambre reste celui du liseré, du losange et du filet du panneau */
.tbm-opt.active, .tbm-opt:hover, .tbm-opt:focus-visible { background: var(--olive); color: color-mix(in srgb, var(--amber) 55%, #fff); }
.tbm-opt.active .tbm-mark, .tbm-opt:hover .tbm-mark, .tbm-opt:focus-visible .tbm-mark { border-color: var(--amber); }
.tbm-opt[aria-selected="true"] { color: color-mix(in srgb, var(--amber) 55%, #fff); font-weight: 700; }
.tbm-opt[aria-selected="true"]::before { content: ''; position: absolute; left: 0; top: 6px; bottom: 6px; width: 3px; background: var(--amber); }
.tbm-opt[aria-selected="true"] .tbm-mark { background: var(--amber); border-color: var(--amber); }
.tbm-opt[aria-disabled="true"] { color: var(--khaki); cursor: not-allowed; background: none; }
.tbm-opt[aria-disabled="true"] .tbm-mark { border-style: dashed; border-color: var(--khaki); background: none; }
.tbm-opt[aria-disabled="true"] .tbm-note { color: var(--khaki); font-size: 12px; letter-spacing: 1px; margin-left: auto; padding-left: 14px; }
.tbm-off { display: none !important; }
/* La recherche en tête d'une liste (option data-search du <select>) : collée en haut du panneau qui défile */
.tbm-list { margin: 0; padding: 0; list-style: none; outline: none; }
.tbm-search { position: sticky; top: 0; z-index: 2; padding: 6px 10px; background: var(--olive-dark); border-bottom: 1px solid rgba(168,154,114,.25); }
.tbm-q { display: block; width: 100%; min-height: 36px; box-sizing: border-box; padding: 6px 10px; font-family: var(--f-typewriter); font-size: 13px; letter-spacing: .2px; color: var(--mp-field-fg); background: var(--mp-field-bg); border: 1px solid var(--khaki); border-left: 3px solid var(--amber-dark); border-radius: 0; outline: none; }
.tbm-q:focus { border-left-color: var(--red-stamp); box-shadow: 0 0 0 1px var(--amber); }
.tbm-q::placeholder { color: var(--mp-field-hint); opacity: 1; }
/* La rangée de catégories (attribut data-tbm-cats du <select>) : collée sous la recherche, au haut du panneau qui défile ; son top est posé par le script (la hauteur de la recherche) */
.tbm-cats { position: sticky; z-index: 2; display: flex; flex-wrap: wrap; gap: 4px; padding: 6px 10px; background: var(--olive-dark); border-bottom: 1px solid rgba(168,154,114,.25); }
.tbm-cat { font-family: var(--f-ui); font-weight: 500; font-size: 12px; letter-spacing: 1px; min-height: 26px; padding: 3px 8px; border: 1px solid rgba(168,154,114,.45); border-radius: 0; background: transparent; color: var(--paper); white-space: nowrap; cursor: pointer; }
.tbm-cat .c { margin-left: 4px; color: var(--paper); }       /* --khaki-light ne tient pas 4,5 : 1 sur le fond de la rangée dans deux thèmes (2,6 et 3,2) ; --paper les tient tous */
.tbm-cat[aria-pressed="true"] { border-color: var(--amber); background: var(--olive); color: color-mix(in srgb, var(--amber) 55%, #fff); }
.tbm-cat[aria-pressed="true"] .c { color: inherit; }
.tbm-cat:focus-visible { outline: 1px solid var(--amber); }
@media (pointer: coarse) { .tbm-cat { min-height: 44px; min-width: 44px; } }
.tbm-none { margin: 0; padding: 0; list-style: none; cursor: default; }
.tbm-msg { font-family: var(--f-typewriter); font-size: 13px; color: var(--khaki-light); }
.tbm-msg:not(:empty) { padding: 12px 18px; }
@media (prefers-reduced-motion: reduce) { .tbm-panel { animation: none; } }
@media print { .tbm-panel { display: none; } }
.tbm-panel.tbm-p-field { max-width: calc(100vw - 16px); }
.tbm-panel.tbm-p-field .tbm-opt {
  font-family: var(--f-typewriter); font-weight: 400; font-size: 13px; letter-spacing: .2px; text-transform: none;
}
.tbm-panel.tbm-p-field .tbm-opt[aria-selected="true"] { font-weight: 400; }
.tbm-panel.tbm-up { border-top: 1px solid var(--amber-dark); border-bottom: 3px solid var(--amber); transform-origin: bottom left; }
"""

_TBM_JS = r"""
/* ============= LISTES AU THÈME DE L'INTERFACE (composant commun des six modules) =============
   Le <select> reste dans la page (id, options, écouteurs) : il garde la valeur, mais il est masqué.
   Un <button> de mêmes classes prend sa place et porte le libellé de l'option choisie ; la liste ouverte
   est un <ul role="listbox"> posé en fin de <body> (la barre défile et couperait ce qui déborde).
   Le libellé suit toujours le <select> : mutations du DOM (options reconstruites, traduites, désactivées,
   title) et affectations par le code (value, selectedIndex) interceptées sur l'instance.
   Ce que le <select> demande par ses attributs : data-search (une recherche en tête de la liste ; data-search-empty : le texte sans résultat), data-keep (une option qui reste malgré la recherche),
   data-right (le texte à droite d'une option), data-chip et data-chip-bg (un carré de 18 px avant le texte, dans la liste ouverte et sur le bouton fermé : la lettre, la couleur de fond ; sans eux, rien ne change), data-repick (un choix identique à la valeur envoie quand même « change »), data-tbm-cats="<toutes>" (une rangée de catégories en tête de la liste ouverte quand elle a au moins deux groupes et plus de 12 choix groupés : un choix ne garde que son groupe, et les choix hors groupe ; gardé tant que le <select> existe), des <optgroup> (leur titre dans la liste).
   Ce que le module règle, une fois, avant initToolbarMenus : TBM.cfg = { others, trig, short, fitTitle }
     others() : ferme ce qui doit l'être quand une liste s'ouvre (le menu, le panneau du module) ; trig : le sélecteur des boutons qui ouvrent une liste ou un menu (le clic hors de la liste sur l'un d'eux
     ne s'avale pas) ; short(select, option) : le libellé abrégé du bouton fermé, ou rien (le théâtre au téléphone) ; fitTitle : le bouton qui prend la largeur de l'option (fit) porte son nom entier en infobulle. */
const TBM = { cur: null, bound: false, swallow: false, n: 0, all: [], map: new WeakMap(), label: null, mo: null, ro: null, cfg: {} };

function initToolbarMenus(specs) {
  specs.forEach(sp => tbmAttach(document.getElementById(sp[0]), sp[1], sp[2], sp[3]));
  if (TBM.bound) return;
  TBM.bound = true;
  document.addEventListener('pointerdown', tbmOutside, true);
  window.addEventListener('click', tbmSwallowClick, true);
  window.addEventListener('resize', tbmResized);
  window.addEventListener('blur', () => tbmClose(false));
  window.addEventListener('scroll', tbmScrolled, true);
  if (window.visualViewport) { window.visualViewport.addEventListener('resize', tbmVvChanged); window.visualViewport.addEventListener('scroll', tbmVvChanged); }
}

/* ----- Listes des formulaires -----
   Tout <select> hors de la barre du haut passe par le même composant, présent au chargement ou inséré ensuite
   (formulaire reconstruit, rangée ajoutée, onglet ouvert) : un observateur le rattache dès son insertion, et
   détache le bouton d'un <select> qui quitte la page (la liste ouverte sur lui se ferme). labelFn(select) donne l'intitulé. */
function initFormMenus(labelFn) {
  TBM.label = labelFn;
  tbmScan(document.body);
  if (TBM.mo) return;
  TBM.mo = new MutationObserver(recs => {
    for (let i = TBM.all.length - 1; i >= 0; i--) if (!TBM.all[i].sel.isConnected) tbmForget(TBM.all[i]);
    recs.forEach(r => r.addedNodes.forEach(n => { if (n.nodeType === 1) tbmScan(n); }));
  });
  TBM.mo.observe(document.body, { childList: true, subtree: true });
}

function tbmScan(root) {
  if (!TBM.label || !root || root.nodeType !== 1 || root.classList.contains('tbm-panel')) return;
  if (root.tagName !== 'SELECT' && !root.firstElementChild) return;
  const list = root.tagName === 'SELECT' ? [root] : Array.prototype.slice.call(root.querySelectorAll('select'));
  list.forEach(s => {
    if (TBM.map.has(s) || (s.closest && s.closest('header.toolbar'))) return;
    tbmAttach(s, () => TBM.label(s), 'field');
  });
}

function tbmForget(m) {
  if (TBM.cur === m) tbmClose(false);
  if (m.mo) m.mo.disconnect();
  if (TBM.ro) TBM.ro.unobserve(m.btn);
  if (m.btn.parentNode) m.btn.parentNode.removeChild(m.btn);
  TBM.map.delete(m.sel);
  const i = TBM.all.indexOf(m);
  if (i >= 0) TBM.all.splice(i, 1);
}

/* Un champ de moins de 120 px de large : chevron à 8 px du bord (12 px sinon) */
function tbmNarrow(btn) {
  const w = btn.offsetWidth;
  if (w > 0) btn.classList.toggle('tbm-narrow', w < 120);
}

/* mode : rien (liste de la barre) · 'field' (liste de formulaire, bouton d'un champ) · 'sheet' (liste de formulaire,
   bouton fermé déjà habillé par le module) ; fit : le bouton prend la largeur de l'option choisie (comme au Route Planner) ;
   un <select data-search> reçoit une recherche en tête de sa liste */
function tbmAttach(sel, labelFn, mode, fit) {
  if (!sel || !sel.parentNode || TBM.map.has(sel)) return;
  const uid = sel.id || 'f' + (++TBM.n);
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = sel.className + ' tbm-trigger' + (mode === 'field' ? ' tbm-field' : '');
  btn.setAttribute('aria-haspopup', 'listbox');
  btn.setAttribute('aria-expanded', 'false');
  btn.setAttribute('aria-controls', 'tbm-list-' + uid);
  const lbl = document.createElement('span');
  lbl.className = 'tbm-lbl';
  btn.appendChild(lbl);
  const m = { sel: sel, btn: btn, lbl: lbl, labelFn: labelFn, panel: null, active: -1, type: '', typeTimer: 0, x0: 0, y0: 0, uid: uid, form: !!mode, fit: !!fit, search: sel.hasAttribute('data-search'), q: null, lis: [], list: null, none: null, noneLi: null, bar: null, empty: '', cat: '', cats: null, catBtns: null, grp: [], up: undefined, mo: null };
  sel.parentNode.insertBefore(btn, sel);
  sel.setAttribute('data-tbm-src', '');
  ['value', 'selectedIndex'].forEach(k => {
    const d = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, k);
    if (!d || !d.set) return;
    Object.defineProperty(sel, k, {
      configurable: true, enumerable: true,
      get() { return d.get.call(this); },
      set(v) { d.set.call(this, v); tbmSync(m); }
    });
  });
  m.mo = new MutationObserver(() => tbmSync(m));
  m.mo.observe(sel, {
    childList: true, subtree: true, characterData: true, attributes: true,
    attributeFilter: ['title', 'aria-label', 'disabled', 'label', 'selected', 'value']
  });
  TBM.map.set(sel, m);
  TBM.all.push(m);
  if (mode === 'field' && window.ResizeObserver) {
    if (!TBM.ro) TBM.ro = new ResizeObserver(es => es.forEach(e => tbmNarrow(e.target)));
    TBM.ro.observe(btn);
  }
  sel.addEventListener('change', () => tbmSync(m));
  ['focus', 'mouseover'].forEach(ev => btn.addEventListener(ev, () => tbmSync(m)));   /* filet : option.selected posé par le code */
  btn.addEventListener('click', () => { if (m.panel) tbmClose(true); else tbmOpen(m); });
  btn.addEventListener('keydown', e => {
    if (e.key === 'Enter' || e.key === ' ' || e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      if (!m.panel) tbmOpen(m);
    }
  });
  tbmSync(m);
}

/* Le libellé affiché = l'option choisie ; la largeur = l'option la plus large (comme le <select>) */
/* Le carré d'une option qui porte data-chip (la lettre) et data-chip-bg (le fond) ; rien sans data-chip */
function tbmChip(o) {
  const l = o ? o.getAttribute('data-chip') : null;
  if (!l) return null;
  const c = document.createElement('span'), bg = o.getAttribute('data-chip-bg') || '';
  c.className = 'tbm-chip' + (bg.toLowerCase() === '#1a1a1a' ? ' tbm-chip-ink' : '');
  c.setAttribute('aria-hidden', 'true');
  c.textContent = l;
  if (bg) c.style.background = bg;
  return c;
}
function tbmSync(m) {
  const sel = m.sel, o = sel.options, i = sel.selectedIndex;
  let txt = i >= 0 && o[i] ? o[i].label : '';
  if (txt && o[i].disabled && txt.indexOf(' — ') > 0) txt = txt.slice(0, txt.indexOf(' — '));       /* option grisée choisie : le libellé seul, la note reste à la liste ouverte */
  const full = txt;
  if (txt && TBM.cfg.short) txt = TBM.cfg.short(sel, o[i]) || txt;       /* le libellé abrégé du module (le théâtre au téléphone) */
  const chip = tbmChip(i >= 0 ? o[i] : null);
  if (chip) {
    const sig = chip.textContent + '|' + chip.style.background + '|' + txt;
    if (m.lbl.getAttribute('data-chip-sig') !== sig) {
      m.lbl.textContent = '';
      m.lbl.appendChild(chip);
      m.lbl.appendChild(document.createTextNode(txt));
      m.lbl.setAttribute('data-chip-sig', sig);
      m.lbl.classList.add('tbm-has-chip');
    }
  } else {
    if (m.lbl.hasAttribute('data-chip-sig')) { m.lbl.removeAttribute('data-chip-sig'); m.lbl.classList.remove('tbm-has-chip'); m.lbl.textContent = ''; }
    if (m.lbl.textContent !== txt) m.lbl.textContent = txt;
  }
  const all = [];
  for (let k = 0; k < o.length; k++) all.push(o[k].label);
  const w = m.fit ? txt : all.join(String.fromCharCode(10));       /* fit : le bouton prend la largeur de l'option choisie */
  if (m.lbl.getAttribute('data-w') !== w) m.lbl.setAttribute('data-w', w);
  let name = '';
  try { name = m.labelFn(); } catch (e) { name = ''; }
  m.btn.setAttribute('aria-label', name);
  if (sel.hasAttribute('title')) m.btn.title = sel.title; else if (TBM.cfg.fitTitle && m.fit && full) m.btn.title = full; else m.btn.removeAttribute('title');       /* fitTitle : nom entier en infobulle (le bouton peut le tronquer) */
  m.btn.disabled = sel.disabled;
}

function tbmOpen(m) {
  if (TBM.cur) tbmClose(false);
  if (typeof uiSwClose === 'function') uiSwClose(false);       /* la liste des outils ouverte se ferme */
  if (TBM.cfg.others) TBM.cfg.others();
  if (m.sel.disabled) return;
  tbmSync(m);
  const sel = m.sel, opts = sel.options, name = m.labelFn();
  const panel = document.createElement('div');
  panel.className = 'tbm-panel' + (m.form ? ' tbm-p-field' : '');
  panel.id = 'tbm-panel-' + m.uid;
  const head = document.createElement('div');
  head.className = 'tbm-head';
  head.setAttribute('aria-hidden', 'true');
  head.textContent = name;
  panel.appendChild(head);
  const ul = document.createElement('ul');
  ul.className = 'tbm-list';
  ul.id = 'tbm-list-' + m.uid;
  ul.setAttribute('role', 'listbox');
  ul.setAttribute('aria-label', name);
  ul.tabIndex = -1;
  let real = 0;
  for (let k = 0; k < opts.length; k++) if (opts[k].value !== '' && !opts[k].hasAttribute('data-keep')) real++;
  m.q = null; m.none = null; m.noneLi = null; m.bar = null; m.cats = null; m.catBtns = null; m.list = ul; m.lis = []; m.heads = []; m.grp = [];
  /* la rangée de catégories : au moins deux groupes (<optgroup> à titre) et plus de 12 options dans ces groupes ; sinon rien, et le choix courant revient à « toutes » */
  const cg = [];
  let cn = 0;
  if (sel.hasAttribute('data-tbm-cats')) Array.prototype.forEach.call(sel.children, c => {
    if (c.tagName !== 'OPTGROUP' || !c.label) return;
    const n = Array.prototype.filter.call(c.children, x => x.tagName === 'OPTION').length;
    cg.push({ label: c.label, n: n });
    cn += n;
  });
  const showCats = cg.length >= 2 && cn > 12;
  if (!showCats || !cg.some(g => g.label === m.cat)) m.cat = '';
  if (m.search) {
    /* le champ de recherche est un combobox hors de la listbox (modèle ARIA) ; sans aucune option à chercher, pas de champ : seule la ligne neutre le dit */
    if (real > 0) {
      const bar = document.createElement('div');
      bar.className = 'tbm-search';
      const q = document.createElement('input');
      q.type = 'text';
      q.className = 'tbm-q';
      q.setAttribute('role', 'combobox');
      q.setAttribute('aria-controls', ul.id);
      q.setAttribute('aria-expanded', 'true');
      q.setAttribute('aria-autocomplete', 'list');
      q.setAttribute('placeholder', t('f.search'));
      q.setAttribute('aria-label', t('f.search'));
      q.setAttribute('autocomplete', 'off');
      q.setAttribute('autocapitalize', 'off');
      q.setAttribute('spellcheck', 'false');
      q.setAttribute('enterkeyhint', 'search');
      q.addEventListener('input', () => tbmFilter(m));
      bar.appendChild(q);
      panel.appendChild(bar);
      m.q = q; m.bar = bar;
    }
    /* la ligne neutre (L4) : dans la liste, entre « Choisir… » ou les aérodromes et « Autre… » ; elle est transparente pour la listbox (role presentation) et son texte est dans une zone aria-live qui existe toujours, vide tant qu'il y a des résultats */
    const none = document.createElement('li');
    none.className = 'tbm-none';
    none.setAttribute('role', 'presentation');
    const msg = document.createElement('div');
    msg.className = 'tbm-msg';
    msg.setAttribute('aria-live', 'polite');
    m.empty = sel.getAttribute('data-search-empty') || '';
    if (real === 0) msg.textContent = m.empty;
    none.appendChild(msg);
    m.none = msg;
    m.noneLi = none;
  }
  let grp = null;
  for (let k = 0; k < opts.length; k++) {
    const o = opts[k], li = document.createElement('li');
    const og = o.parentNode && o.parentNode.tagName === 'OPTGROUP' ? o.parentNode : null;       /* un groupe d'options : son titre, une fois, avant la première */
    if (og !== grp) {
      grp = og;
      if (og) {
        const gh = document.createElement('li');
        gh.className = 'tbm-head tbm-group';
        gh.setAttribute('role', 'presentation');
        gh.textContent = og.label;
        ul.appendChild(gh);
        m.heads.push({ li: gh, from: k, to: k });       /* la recherche masque ce titre quand aucune option de son groupe ne reste */
      }
    }
    if (og) m.heads[m.heads.length - 1].to = k;
    m.grp.push(og && og.label ? og.label : null);       /* le groupe de l'option, pour la rangée de catégories */
    li.className = 'tbm-opt';
    if (o.hasAttribute('data-keep')) li.setAttribute('data-keep', '');
    li.id = 'tbm-' + m.uid + '-' + k;
    li.setAttribute('role', 'option');
    li.setAttribute('aria-selected', k === sel.selectedIndex ? 'true' : 'false');
    li.setAttribute('data-i', String(k));
    const mark = document.createElement('span');
    mark.className = 'tbm-mark';
    const txt = document.createElement('span');
    txt.className = 'tbm-txt';
    let label = o.label, note = '';
    if (o.disabled) {
      li.setAttribute('aria-disabled', 'true');
      const j = label.indexOf(' — ');
      if (j >= 0) { note = label.slice(j + 3); label = label.slice(0, j); }
    }
    if (o.hasAttribute('data-right')) note = o.getAttribute('data-right');      /* une option qui porte son texte de droite (le vol lié d'une route) */
    txt.textContent = label;
    li.appendChild(mark);
    const chip = tbmChip(o);
    if (chip) li.appendChild(chip);
    li.appendChild(txt);
    if (note) {
      const n = document.createElement('span');
      n.className = 'tbm-note';
      n.textContent = note;
      li.appendChild(n);
    }
    ul.appendChild(li);
    m.lis.push(li);
  }
  if (m.noneLi) ul.insertBefore(m.noneLi, m.lis.find(x => x.hasAttribute('data-keep')) || null);
  if (showCats) {
    const all = sel.getAttribute('data-tbm-cats');
    const row = document.createElement('div');
    row.className = 'tbm-cats';
    row.setAttribute('role', 'group');
    row.setAttribute('aria-label', all);
    m.catBtns = [];
    [{ label: '', n: 0 }].concat(cg).forEach(g => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'tbm-cat';
      b.tabIndex = -1;
      b.setAttribute('aria-pressed', g.label === m.cat ? 'true' : 'false');
      b.appendChild(document.createTextNode(g.label === '' ? all : g.label + ' '));
      if (g.label !== '') {
        const c = document.createElement('span');
        c.className = 'c';
        c.textContent = String(g.n);
        b.appendChild(c);
      }
      ['pointerdown', 'mousedown'].forEach(ev => b.addEventListener(ev, e => e.preventDefault()));       /* le bouton ne prend pas le focus : le champ de recherche garde le clavier de l'écran */
      b.addEventListener('click', () => tbmCat(m, g.label));
      row.appendChild(b);
      m.catBtns.push({ b: b, label: g.label });
    });
    panel.appendChild(row);
    m.cats = row;
  }
  panel.appendChild(ul);
  panel.addEventListener('keydown', e => tbmKey(m, e));
  panel.addEventListener('click', e => {
    const li = e.target.closest ? e.target.closest('.tbm-opt') : null;
    if (!li || li.getAttribute('aria-disabled') === 'true') return;
    tbmChoose(m, Number(li.getAttribute('data-i')));
  });
  panel.addEventListener('mousemove', e => {
    const li = e.target.closest ? e.target.closest('.tbm-opt') : null;
    if (!li || li.getAttribute('aria-disabled') === 'true') return;
    const k = Number(li.getAttribute('data-i'));
    if (k !== m.active) tbmSetActive(m, k, false);
  });
  if (m.cat !== '') tbmShow(m);       /* un choix gardé : le filtre s'applique avant la mise en place et le choix actif */
  document.body.appendChild(panel);
  m.panel = panel;
  TBM.cur = m;
  m.btn.classList.add('tbm-trigger-open');
  m.btn.setAttribute('aria-expanded', 'true');
  if (m.cats) m.cats.style.top = (m.bar ? m.bar.offsetHeight : 0) + 'px';       /* collée sous la recherche (0 sans barre) : posé une fois le panneau dans la page */
  m.up = undefined;
  tbmPlace(m);
  let k0 = sel.selectedIndex;
  if (k0 < 0 || (opts[k0] && opts[k0].disabled) || tbmOff(m, k0)) k0 = tbmFirst(m, 1);
  tbmSetActive(m, k0, 'center');
  if (m.q && uiFinePointer()) m.q.focus({ preventScroll: true });       /* la recherche a le focus sur ordinateur, pas au toucher (le clavier de l'écran ne s'ouvre pas seul) */
  else ul.focus({ preventScroll: true });
}

/* Sans casse ni accents */
function tbmNorm(x) { return String(x).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase(); }
/* Ce que montre la liste : une option reste quand elle répond à la recherche et que son groupe est celui de la catégorie choisie (une option hors groupe, ou data-keep, n'est jamais masquée par la catégorie ; data-keep ne l'est pas non plus par la recherche) ;
   un titre de groupe se masque, pendant une recherche ou sous une catégorie, quand aucune option de son groupe ne reste. Rend la recherche, le nombre de résultats et le premier. */
function tbmShow(m) {
  const q = m.q ? tbmNorm(m.q.value.trim()) : '', o = m.sel.options;
  let n = 0, first = -1;
  m.lis.forEach((li, k) => {
    const keep = li.hasAttribute('data-keep');
    const catOff = m.cat !== '' && m.grp[k] != null && m.grp[k] !== m.cat;
    const show = keep || (!catOff && (q === '' || (o[k].value !== '' && tbmNorm(o[k].label).indexOf(q) >= 0)));
    li.classList.toggle('tbm-off', !show);
    if (q !== '' && !keep && show) { n++; if (first < 0) first = k; }
  });
  m.heads.forEach(h => {       /* pendant une recherche ou sous une catégorie, le titre d'un groupe dont aucune option ne reste se masque ; il revient quand elles s'effacent */
    let any = false;
    for (let k = h.from; k <= h.to; k++) if (!m.lis[k].classList.contains('tbm-off')) { any = true; break; }
    h.li.classList.toggle('tbm-off', (q !== '' || m.cat !== '') && !any);
  });
  return { q: q, n: n, first: first };
}
/* La recherche : au fil de la frappe, une partie du nom ; « Autre… » (data-keep) reste ; sans résultat, une ligne neutre ; l'option active devient la première trouvée */
function tbmFilter(m) {
  const r = tbmShow(m), q = r.q;
  let first = r.first;
  const none = q !== '' && r.n === 0;
  if (m.none) m.none.textContent = none ? m.empty : '';       /* la ligne sans résultat est annoncée (aria-live) quand son texte apparaît */
  if (m.form) tbmPlace(m, true);       /* la liste a changé de hauteur : ouverte vers le haut, elle reste accrochée au bouton */
  if (q === '') { m.panel.scrollTop = 0; const si = m.sel.selectedIndex; tbmSetActive(m, si >= 0 && !tbmOff(m, si) ? si : tbmFirst(m, 1), true); return; }
  if (first < 0) first = m.lis.findIndex(li => li.hasAttribute('data-keep'));
  m.panel.scrollTop = 0;
  tbmSetActive(m, first, true);
}
/* Toucher un bouton de la rangée : la catégorie se pose (« » : toutes), les boutons suivent, la liste se filtre comme à une saisie */
function tbmCat(m, label) {
  if (!m.panel || !m.cats) return;
  m.cat = label;
  m.catBtns.forEach(x => x.b.setAttribute('aria-pressed', x.label === label ? 'true' : 'false'));
  tbmFilter(m);
}
function tbmOff(m, k) { return !!(m.lis[k] && m.lis[k].classList.contains('tbm-off')); }

/* Sous le bouton (4 px), bord gauche aligné, au moins aussi large, à 8 px au moins des bords de la fenêtre.
   Liste de formulaire : la place utile va du bas de la barre du haut au haut de la barre d'onglets fixée en bas (portrait),
   sinon au bas de la fenêtre ; dessous si elle y tient entière, sinon dessus si la place y est plus grande (classe tbm-up). Appelée à l'ouverture, après chaque filtrage (sens gardé : keepDir)
   et quand la fenêtre est redimensionnée ou défilée pendant que la recherche a le focus (le clavier de l'écran). */
/* La zone visible, en coordonnées de la fenêtre : le visualViewport quand il existe (sur Chrome Android et iOS, le clavier de l'écran ne réduit que lui), sinon la fenêtre ;
   dans un cadre (le shell), la fenêtre du cadre : le shell la fait suivre le clavier, et le visualViewport d'un cadre n'est pas fiable */
function tbmVis() {
  const v = window.visualViewport;
  if (v && v.height > 0 && v.width > 0 && window.parent === window) return { top: v.offsetTop, bottom: v.offsetTop + v.height, left: v.offsetLeft, right: v.offsetLeft + v.width };
  return { top: 0, bottom: window.innerHeight, left: 0, right: document.documentElement.clientWidth };
}
function tbmScroller(el) {
  for (let e = el.parentElement; e && e !== document.documentElement; e = e.parentElement) {
    const o = getComputedStyle(e).overflowY;
    if ((o === 'auto' || o === 'scroll') && e.scrollHeight > e.clientHeight + 1) return e;
  }
  return null;
}
/* Le haut de la zone utile : le bas de la barre du haut et, quand elle est affichée, celui de la ligne de la mission d'HQ (.mp-ml), le plus bas des deux ; sans ligne (HQ, BG, RS), le bas de la barre seul */
function tbmTop(vis) {
  const tb = document.querySelector('header.toolbar'), ml = document.querySelector('.mp-ml');
  const lo = Math.max(vis.top, tb ? tb.getBoundingClientRect().bottom : 0);
  return ml && !ml.hidden ? Math.max(lo, ml.getBoundingClientRect().bottom) : lo;
}
/* Pendant la recherche : le bouton sorti de la zone visible (clavier, défilement) est ramené au centre de celle-ci, puis la liste se replace */
function tbmReveal(m) {
  const r = m.btn.getBoundingClientRect(), vis = tbmVis();
  const lo = tbmTop(vis);
  if (r.bottom <= vis.bottom - 8 && r.top >= lo) return;
  const d = (r.top + r.height / 2) - (lo + (vis.bottom - lo) / 2), sc = tbmScroller(m.btn);
  if (sc) sc.scrollTop += d; else window.scrollBy(0, d);
}
function tbmPlace(m, keepDir) {
  const r = m.btn.getBoundingClientRect(), p = m.panel;
  const vis = tbmVis(), vw = vis.right, vh = vis.bottom;       /* la zone visible (visualViewport) : le clavier de l'écran ne réduit parfois que celle-ci */
  let top = r.bottom + 4;
  m.x0 = r.left; m.y0 = r.top;
  if (m.form) {
    const bar = document.querySelector('.ui-tabbar, .tab-bar');
    const lo = tbmTop(vis);
    let hi = vh;
    if (bar) {
      const bs = getComputedStyle(bar), br = bar.getBoundingClientRect();
      if (bs.position === 'fixed' && bs.display !== 'none' && br.height > 0 && br.top > lo) hi = Math.min(hi, br.top);
    }
    const cap = tbmKb(m) ? Math.max(60, vh - lo - 8) : Math.min(0.62 * (vh - vis.top), 440);       /* pendant la recherche au toucher (clavier de l'écran) : plus de plafond, toute la hauteur visible */
    const below = hi - (r.bottom + 4) - 12, above = (r.top - 4) - lo - 12;
    p.style.minWidth = Math.min(Math.max(180, r.width), vw - 16) + 'px';
    p.style.maxHeight = 'none';
    const up = keepDir && m.up !== undefined ? m.up : Math.min(p.offsetHeight, cap) > below && above > below;       /* keepDir : le sens choisi à l'ouverture ne change pas pendant la frappe */
    m.up = up;
    p.style.maxHeight = Math.max(60, Math.min(cap, up ? above : below, vh - lo - 8)) + 'px';
    p.classList.toggle('tbm-up', up);
    let ty = up ? r.top - 4 - p.offsetHeight : r.bottom + 4;
    ty = Math.max(lo, Math.min(ty, vh - 4 - p.offsetHeight));       /* le bouton hors de la zone visible et sans rien à défiler : la liste reste dans la zone visible */
    p.style.top = ty + 'px';
    p.style.left = r.left + 'px';
    const fw = p.getBoundingClientRect().width;
    let fl = r.left;
    if (fl + fw > vw - 8) fl = vw - 8 - fw;
    if (fl < vis.left + 8) fl = vis.left + 8;
    p.style.left = fl + 'px';
    if (m.cats) {       /* la rangée de catégories prend toute la place qu'on lui laisse : le panneau grandit quand on le recule ; mesuré au bord gauche le plus reculé, il garde ses 8 px à droite */
      p.style.left = (vis.left + 8) + 'px';
      fl = Math.max(vis.left + 8, Math.min(r.left, vis.right - 8 - p.getBoundingClientRect().width));
      p.style.left = fl + 'px';
    }
    return;
  }
  p.style.minWidth = Math.max(180, r.width) + 'px';
  p.style.top = top + 'px';
  p.style.left = r.left + 'px';
  p.style.maxHeight = Math.max(60, Math.min(0.62 * (vh - vis.top), 440, vh - top - 12)) + 'px';
  const w = p.getBoundingClientRect().width;
  let left = r.left;
  if (left + w > vw - 8) left = vw - 8 - w;
  if (left < vis.left + 8) left = vis.left + 8;
  p.style.left = left + 'px';
}

function tbmFirst(m, d) {
  const o = m.sel.options;
  let k = d > 0 ? 0 : o.length - 1;
  for (; k >= 0 && k < o.length; k += d) if (!o[k].disabled && !tbmOff(m, k)) return k;
  return -1;
}

function tbmSetActive(m, k, reveal) {
  const p = m.panel;
  if (!p) return;
  const prev = p.querySelector('.tbm-opt.active');
  if (prev) prev.classList.remove('active');
  m.active = k;
  const li = k >= 0 ? p.querySelector('.tbm-opt[data-i="' + k + '"]') : null;
  const holders = [m.list, m.q].filter(Boolean);       /* la listbox, et le champ de recherche quand il y en a un */
  if (!li) { holders.forEach(h => h.removeAttribute('aria-activedescendant')); return; }
  li.classList.add('active');
  holders.forEach(h => h.setAttribute('aria-activedescendant', li.id));
  if (!reveal) return;
  const t = li.offsetTop, h = li.offsetHeight, sh = (m.bar ? m.bar.offsetHeight : 0) + (m.cats ? m.cats.offsetHeight + (parseFloat(getComputedStyle(p).paddingTop) || 0) : 0);       /* la recherche et la rangée de catégories collées en haut cachent les sh premiers pixels (la rangée : le bord haut du panneau en plus, sous lequel les lignes collées se posent) */
  if (k === tbmFirst(m, 1)) p.scrollTop = 0;
  else if (t - sh < p.scrollTop) p.scrollTop = Math.max(0, t - sh);
  else if (t + h > p.scrollTop + p.clientHeight) p.scrollTop = reveal === 'center' ? Math.max(0, t - sh - (p.clientHeight - sh - h) / 2) : t + h - p.clientHeight;
}

function tbmStep(m, d) {
  const o = m.sel.options;
  for (let k = m.active + d; k >= 0 && k < o.length; k += d) {
    if (!o[k].disabled && !tbmOff(m, k)) { tbmSetActive(m, k, true); return; }
  }
}

/* Saisie de lettres : première option qui commence par elles, remise à zéro après 0,7 s */
function tbmType(m, ch) {
  clearTimeout(m.typeTimer);
  m.type += ch.toLowerCase();
  m.typeTimer = setTimeout(() => { m.type = ''; }, 700);
  const o = m.sel.options;
  for (let k = 0; k < o.length; k++) {
    if (!o[k].disabled && !tbmOff(m, k) && o[k].label.toLowerCase().indexOf(m.type) === 0) { tbmSetActive(m, k, true); return; }
  }
}

/* Les touches dans le champ de recherche : ↓ passe à la première option, Entrée choisit l'option active, Échap ferme ; le reste est de la frappe */
function tbmQKey(m, e) {
  const k = e.key;
  if (k === 'ArrowDown') { e.preventDefault(); tbmSetActive(m, tbmFirst(m, 1), true); m.list.focus({ preventScroll: true }); }
  else if (k === 'ArrowUp') e.preventDefault();
  else if (k === 'Enter') { e.preventDefault(); if (m.active >= 0 && !tbmOff(m, m.active)) tbmChoose(m, m.active); }
  else if (k === 'Escape') { e.preventDefault(); e.stopPropagation(); tbmClose(true); }
  else if (k === 'Tab') tbmClose(true);
}

function tbmKey(m, e) {
  const k = e.key;
  if (m.q && e.target === m.q) { tbmQKey(m, e); return; }
  if (m.q && k === 'ArrowUp' && m.active === tbmFirst(m, 1) && e.target !== m.q) { e.preventDefault(); m.q.focus({ preventScroll: true }); return; }       /* ↑ sur la première option : le focus revient au champ */
  if (m.q && k.length === 1 && k !== ' ' && !e.ctrlKey && !e.metaKey && !e.altKey) {       /* une lettre tapée sur la liste va à la recherche ; Espace, non : il choisit l'option active (dans le champ, il se tape) */
    e.preventDefault();
    m.q.focus({ preventScroll: true });
    m.q.value += k;
    tbmFilter(m);
    return;
  }
  if (k === 'ArrowDown' || k === 'ArrowUp') { e.preventDefault(); tbmStep(m, k === 'ArrowDown' ? 1 : -1); }
  else if (k === 'Home') { e.preventDefault(); tbmSetActive(m, tbmFirst(m, 1), true); }
  else if (k === 'End') { e.preventDefault(); tbmSetActive(m, tbmFirst(m, -1), true); }
  else if (k === 'Enter' || k === ' ') { e.preventDefault(); if (m.active >= 0) tbmChoose(m, m.active); }
  else if (k === 'Escape') { e.preventDefault(); e.stopPropagation(); tbmClose(true); }
  else if (k === 'Tab') { tbmClose(true); }   /* sans preventDefault : le focus part du bouton vers le contrôle suivant */
  else if (k.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); tbmType(m, k); }
}

/* Choisir : si la valeur change, le <select> la prend et reçoit un évènement change (qui bouillonne) ; un <select data-repick> (le champ Livrée) le reçoit aussi quand on re-choisit sa valeur : le nom affiché devient un choix */
function tbmChoose(m, k) {
  const sel = m.sel, o = sel.options[k];
  if (!o || o.disabled) return;
  const changed = k !== sel.selectedIndex;
  tbmClose(true);
  if (!changed && !sel.hasAttribute('data-repick')) return;
  sel.selectedIndex = k;
  if (m.form) sel.dispatchEvent(new Event('input', { bubbles: true }));   /* comme le contrôle natif : input puis change */
  sel.dispatchEvent(new Event('change', { bubbles: true }));
}

function tbmClose(refocus) {
  const m = TBM.cur;
  if (!m) return;
  TBM.cur = null;
  clearTimeout(m.typeTimer);
  m.type = '';
  if (m.panel) m.panel.remove();
  m.panel = null;
  m.q = null; m.bar = null; m.cats = null; m.catBtns = null; m.none = null; m.noneLi = null; m.list = null; m.lis = [];
  m.active = -1;
  m.btn.classList.remove('tbm-trigger-open');
  m.btn.setAttribute('aria-expanded', 'false');
  if (refocus) {
    const gone = m.btn.closest('[data-mp-off]');       /* le déclencheur d'origine est masqué (parti sous « ⋯ ») : le focus revient à « ⋯ » */
    const f = gone && typeof UIMORE !== 'undefined' && UIMORE.btn && !UIMORE.btn.hasAttribute('data-mp-off') ? UIMORE.btn : m.btn;
    f.focus({ preventScroll: true });
  }
}

/* Un toucher ou un clic hors de la liste et du bouton la ferme, sans agir ailleurs (le clic qui suit est avalé) ;
   le bouton d'une autre liste ferme celle-ci et s'ouvre ensuite par son propre clic. */
function tbmOutside(e) {
  const m = TBM.cur;
  if (!m) return;
  const t = e.target;
  if (m.panel.contains(t) || m.btn.contains(t)) return;
  const other = t && t.closest ? (t.closest((TBM.cfg.trig || '.tbm-trigger') + ', .tb-more-btn, .tb-switch') || (typeof uiDirectBtn === 'function' ? uiDirectBtn(t) : null)) : null;       /* « ⋯ » en est un : un toucher dessus, liste ouverte, ouvre le menu du premier coup */
  tbmClose(false);
  if (other) return;
  tbmSwallowNext();
}

/* Le clic qui suit le toucher hors de la liste est avalé (aussi pour les menus du module) */
function tbmSwallowNext() {
  TBM.swallow = true;
  const rel = () => { document.removeEventListener('pointerup', rel, true); document.removeEventListener('pointercancel', rel, true); setTimeout(() => { TBM.swallow = false; }, 350); };
  document.addEventListener('pointerup', rel, true);
  document.addEventListener('pointercancel', rel, true);
}

function tbmSwallowClick(e) {
  if (!TBM.swallow) return;
  TBM.swallow = false;
  if (e.target && e.target.closest && e.target.closest('.tb-more-btn, .tb-switch')) return;       /* « ⋯ » ou la marque touchés, un menu du module ouvert : le menu se ferme (le module), « ⋯ » s'ouvre du premier coup (le clic passe) */
  e.stopPropagation();
  e.preventDefault();
}

/* Le champ de recherche a le focus : le clavier de l'écran redimensionne la fenêtre ou fait défiler la page ; la liste ne se ferme pas, elle se replace */
function tbmSearching(m) { return !!(m && m.panel && m.q && document.activeElement === m.q); }

/* La recherche au toucher : le clavier de l'écran est ouvert (pas de souris : sur ordinateur la recherche a le focus dès l'ouverture, sans clavier) */
function tbmKb(m) { return tbmSearching(m) && !uiFinePointer(); }
/* La hauteur qu'il faut pour le champ et quatre options entières (ou toutes, s'il y en a moins) */
function tbmNeed(m) {
  const p = m.panel, h0 = p.style.maxHeight, sy = p.scrollTop;
  p.style.maxHeight = 'none';
  p.scrollTop = 0;
  const pr = p.getBoundingClientRect();
  const opts = m.lis.filter(li => !li.classList.contains('tbm-off'));
  let need = p.offsetHeight;
  if (opts.length) {
    const last = opts[Math.min(4, opts.length) - 1].getBoundingClientRect();
    need = Math.min(need, last.bottom - pr.top + 4);
  }
  p.style.maxHeight = h0;
  p.scrollTop = sy;
  return need;
}
/* Si la place sous le bouton ne suffit pas, le bouton remonte en haut de la zone visible (sous la barre, 8 px) : vrai quand la place sous lui suffit ensuite */
function tbmFit(m) {
  const vis = tbmVis(), bar = document.querySelector('.ui-tabbar, .tab-bar');
  const lo = tbmTop(vis);
  let hi = vis.bottom;
  if (bar) {
    const bs = getComputedStyle(bar), br = bar.getBoundingClientRect();
    if (bs.position === 'fixed' && bs.display !== 'none' && br.height > 0 && br.top > lo) hi = Math.min(hi, br.top);
  }
  const below = () => hi - (m.btn.getBoundingClientRect().bottom + 4) - 12;
  const need = tbmNeed(m);
  if (below() >= need) return false;
  const d = m.btn.getBoundingClientRect().top - (lo + 8);
  if (Math.abs(d) > 0.5) {
    const sc = tbmScroller(m.btn);
    if (sc) sc.scrollTop += d; else window.scrollBy(0, d);
    const rest = m.btn.getBoundingClientRect().top - (lo + 8);
    if (sc && Math.abs(rest) > 0.5) window.scrollBy(0, rest);
  }
  return below() >= need;
}

/* Le redimensionnement de la fenêtre ferme la liste, sauf pendant la recherche (elle se replace, le bouton ramené à l'écran) */
function tbmResized() {
  const m = TBM.cur;
  if (tbmSearching(m)) { tbmFollow(m); return; }
  tbmClose(false);
}
function tbmFollow(m) {
  if (!m.form) return;
  tbmReveal(m);
  if (tbmKb(m) && tbmFit(m)) { m.up = false; tbmPlace(m, true); return; }
  tbmPlace(m);
}
/* Le visualViewport (zone visible) change — clavier de l'écran, zoom : sans effet hors recherche ; pendant la recherche la liste se replace dans la zone visible */
function tbmVvChanged() {
  const m = TBM.cur;
  if (tbmSearching(m)) tbmFollow(m);
}

/* Le défilement de la barre (ou de la page) déplace le bouton : la liste se ferme, sauf pendant la recherche (le bouton sorti de la zone visible est ramené, la liste se replace) */
function tbmScrolled(e) {
  const m = TBM.cur;
  if (!m || !m.panel) return;
  if (e.target === m.panel || (e.target.nodeType && m.panel.contains(e.target))) return;
  const r = m.btn.getBoundingClientRect();
  if (Math.abs(r.left - m.x0) > 0.5 || Math.abs(r.top - m.y0) > 0.5) {
    if (tbmSearching(m)) { tbmFollow(m); return; }
    tbmClose(false);
  }
}
"""


# ---- Salle des cartes : deux thèmes (cartes-nuit, cartes-jour), une seule feuille en variables --c-* ----
# Les palettes : la nuit (marine) et le jour (blanc de carte). Les jetons du dist (papier, encre, olive, khaki, polices, --mp-*, accueil) en sont tirés : écrits ici une fois, lus par les huit builds
# (le shell et les six outils par build_css(), le Field Manual par build_tokens_css()). Sous ces deux thèmes, ni kraft, ni grain, ni balayage, ni rotation ; coins de 6 px.
CARTES_THEMES = ('cartes-nuit', 'cartes-jour')
CARTES_PALETTES = {
    'cartes-nuit': (
        ('--c-fond', '#0d1626'), ('--c-surf', '#132036'), ('--c-surf2', '#1a2a45'), ('--c-filet', '#2a3d5e'), ('--c-tx', '#e9e4d6'), ('--c-tx2', '#a9b4c6'),
        ('--c-or', '#d4af55'), ('--c-prim-bg', '#d4af55'), ('--c-prim-fg', '#0d1626'), ('--c-mag', '#f07cc4'), ('--c-bleu', '#79aef5'), ('--c-rouge', '#ff7a6b'), ('--c-ok', '#7fcf9a'),
        ('--c-grille', 'rgba(121,174,245,.075)'), ('--c-grille2', 'rgba(121,174,245,.16)'),
        ('--c-pg', '#0f192c'), ('--c-pg-ink', '#e9e4d6'), ('--c-pg-ink2', '#a9b4c6'), ('--c-pg-rule', '#2a3d5e'), ('--c-pg-head', '#16243d'), ('--c-pg-or', '#d4af55')),
    'cartes-jour': (
        ('--c-fond', '#e9e6dc'), ('--c-surf', '#f6f4ee'), ('--c-surf2', '#ece8de'), ('--c-filet', '#c9c4b5'), ('--c-tx', '#14213d'), ('--c-tx2', '#4a5670'),
        ('--c-or', '#7d5f0e'), ('--c-prim-bg', '#14213d'), ('--c-prim-fg', '#f6f4ee'), ('--c-mag', '#a3236f'), ('--c-bleu', '#1d5aa6'), ('--c-rouge', '#b3261e'), ('--c-ok', '#2a6b45'),
        ('--c-grille', 'rgba(20,33,61,.06)'), ('--c-grille2', 'rgba(20,33,61,.14)'),
        ('--c-pg', '#fbfaf6'), ('--c-pg-ink', '#14213d'), ('--c-pg-ink2', '#4a5670'), ('--c-pg-rule', '#cfcabb'), ('--c-pg-head', '#eef0f3'), ('--c-pg-or', '#7d5f0e')),
}
# les variables de la page de briefing : la page prend les couleurs de son mode (nuit : celles de la nuit, jour : celles du jour), pas celles de l'interface
CARTES_PAGE_KEYS = ('--c-pg', '--c-pg-ink', '--c-pg-ink2', '--c-pg-rule', '--c-pg-head', '--c-pg-or', '--c-rouge')
_CARTES_TOKENS = r"""  --paper: var(--c-tx); --paper-light: var(--c-tx); --paper-dark: var(--c-tx2); --paper-edge: var(--c-filet); --page-bg: var(--c-pg);
  --ink: var(--c-fond); --ink-faded: var(--c-surf2);
  --olive: var(--c-surf2); --olive-dark: var(--c-surf); --olive-deep: var(--c-fond);
  --khaki: var(--c-filet); --khaki-light: var(--c-tx2); --rust: var(--c-rouge); --red-stamp: var(--c-rouge); --red-faded: var(--c-rouge);
  --amber-dark: var(--c-filet); --green-radar: var(--c-bleu); --kraft-bg: none;
  --f-stencil: 'Barlow Condensed', 'Arial Narrow', sans-serif; --f-typewriter: 'B612', Arial, sans-serif; --f-field: 'B612', Arial, sans-serif;
  --f-condensed: 'Barlow Condensed', 'Arial Narrow', sans-serif; --f-ui: 'B612', Arial, sans-serif; --f-mono: 'B612 Mono', ui-monospace, monospace;
  --mp-action: var(--c-prim-bg); --mp-on-action: var(--c-prim-fg); --mp-text: var(--c-tx); --mp-text-2: var(--c-tx2); --mp-line: var(--c-filet);
  --mp-field-bg: var(--c-surf2); --mp-field-fg: var(--c-tx); --mp-field-hint: var(--c-tx2);
  --accent: var(--c-tx2); --stamp: var(--c-rouge); --amber: var(--c-or); --board: var(--c-fond); --board-2: var(--c-fond);
  --lamp: transparent; --line: var(--c-filet); --grain: 0; --scan: 0; --rot: 0deg; --rad: 6px;
  --f-disp: 'B612 Mono', monospace; --f-sten: 'Barlow Condensed', sans-serif; --f-body: 'B612', sans-serif; --ink-2: var(--c-tx2);
  color: var(--c-tx);
"""


# Les documents (datacard du DG, fiche du FC, page de RS, carte et fiche de navigation du RP, planches du FM) gardent la palette de document de Cold War OTAN sous les deux thèmes (pour l'instant) :
# ces jetons sont posés sur le conteneur du document, qui l'emporte sur ceux de l'interface hérités du corps de page.
_CARTES_DOC = ("--paper: #d8c9a5; --paper-light: #e3d6b5; --paper-dark: #b8a77c; --paper-edge: #8a7a52; --page-bg: #d6c7a3; --ink: #1f1c16; --ink-faded: #463f30; "
               "--olive: #4a5230; --olive-dark: #2c321e; --olive-deep: #1a1e10; --khaki: #807454; --khaki-light: #a89a72; --rust: #7a3a20; --red-stamp: #a83524; --red-faded: #c4574a; "
               "--amber: #c0892a; --amber-dark: #8a5e15; --green-radar: #4f6b3a; "
               "--f-stencil: 'Stardos Stencil', 'Impact', 'Arial Narrow Bold', sans-serif; --f-condensed: 'Oswald', 'Arial Narrow', sans-serif; --f-ui: 'Oswald', 'Arial Narrow', sans-serif; "
               "--f-typewriter: %s; --f-mono: 'Roboto Mono', 'Courier New', monospace;")


def cartes_doc_css(selectors, typewriter="'Roboto Mono', 'Courier New', 'Courier', monospace", herite='color: var(--paper); font-family: var(--f-typewriter);'):
    """Les jetons de document de Cold War OTAN posés, sous les thèmes Salle des cartes et Archives, sur les conteneurs de documents `selectors`."""
    return ('/* ---- Salle des cartes : les documents gardent la palette de document de Cold War OTAN ---- */\n'
            'body[data-theme^="cartes-"] :is(%s) { %s }\n' % (', '.join(selectors), _CARTES_DOC % typewriter)) + archives_doc_css(selectors, typewriter, herite)


# les champs et les gestes posés dans un document : les valeurs de Cold War OTAN (les jetons Archives de l'interface ne les atteignent pas)
_DOC_CHAMPS = '--mp-field-bg: #17140d; --mp-field-fg: #e6dcc4; --mp-field-hint: #b3a789; --mp-action: #d0a046; --mp-on-action: #17140d; --mp-text: #e6dcc4; --mp-text-2: #b3a789; --mp-line: var(--khaki);'


def archives_doc_css(selectors, typewriter="'Roboto Mono', 'Courier New', 'Courier', monospace", herite='color: var(--paper); font-family: var(--f-typewriter);'):
    """La même chose sous les deux thèmes Archives seuls. `herite` : ce que le document héritait du corps de page sous Cold War OTAN, posé sans spécificité."""
    z = 'body[data-theme^="archives-"] :is(%s)' % ', '.join(selectors)
    return '%s { %s %s }\n' % (z, _CARTES_DOC % typewriter, _DOC_CHAMPS) + (':where(%s) { %s }\n' % (z, herite) if herite else '')


def cartes_palette_css():
    """Les palettes des deux thèmes, une règle par thème (les variables --c-*)."""
    out = ''
    for th in CARTES_THEMES:
        v = dict(CARTES_PALETTES[th])
        rows = [('--c-fond', '--c-surf', '--c-surf2', '--c-filet', '--c-tx', '--c-tx2'),
                ('--c-or', '--c-prim-bg', '--c-prim-fg', '--c-mag', '--c-bleu', '--c-rouge', '--c-ok'),
                ('--c-grille', '--c-grille2'),
                ('--c-pg', '--c-pg-ink', '--c-pg-ink2', '--c-pg-rule', '--c-pg-head', '--c-pg-or')]
        out += 'body[data-theme="%s"] {\n%s\n}\n' % (th, '\n'.join('  ' + ' '.join('%s: %s;' % (k, v[k]) for k in r) for r in rows))
    return out


def cartes_page_vars(mode):
    """Les variables de la page de briefing dans le mode `mode` ('night' ou 'day') : les couleurs de la page de ce mode, quelle que soit l'interface."""
    v = dict(CARTES_PALETTES['cartes-nuit' if mode == 'night' else 'cartes-jour'])
    return ' '.join('%s: %s;' % (k, v[k]) for k in CARTES_PAGE_KEYS)


def cartes_tokens_css():
    """Les palettes puis les jetons du dist tirés d'elles : un seul texte, ajouté aux jetons de la charte v3."""
    return ('/* ---- Salle des cartes (cartes-nuit, cartes-jour) : les palettes, puis les jetons du dist tirés d\'elles ; ni kraft, ni grain, ni balayage, ni rotation ---- */\n'
            + cartes_palette_css()
            + ''.join('body[data-theme="%s"] {\n%s}\n' % (th, _CARTES_TOKENS) for th in CARTES_THEMES))


# ---- Archives : deux thèmes (archives-jour, archives-nuit), une seule feuille en variables --ar-* ----
ARCHIVES_THEMES = ('archives-jour', 'archives-nuit')
_ARCHIVES_JOUR = r"""  --ar-sous:#2b3226; --ar-bond:#efe9d8; --ar-champ:#f6f1e4; --ar-kraft:#dcc898; --ar-kraft2:#b9a676; --ar-encre:#1b1a17; --ar-encre2:#4f4a3e;
  --ar-rouge:#9a1e16; --ar-orange:#8a4503; --ar-bleu:#22407e; --ar-od:#4b5320; --ar-regle:#857c66; --ar-regle2:#c9c0a8; --ar-bas:#b9b39f; --ar-ombre:rgba(0,0,0,.42);
  --ar-type:'Courier Prime','Courier New',monospace; --ar-form:'Barlow Condensed','Arial Narrow',sans-serif; --ar-sten:'Big Shoulders Stencil Display','Impact',sans-serif;
  --a-hq: #275a42; --a-bg: #6e460b; --a-rs: #6b3263; --a-rp: #2a5561; --a-dg: #34475f; --a-fc: #7d3818;
"""
_ARCHIVES_NUIT = r"""  --ar-sous:#0b0e14; --ar-bond:#121722; --ar-champ:#171d2b; --ar-kraft:#1a2030; --ar-kraft2:#2b3550; --ar-encre:#dcd6c4; --ar-encre2:#a7a394;
  --ar-rouge:#ec7a6c; --ar-orange:#e0a43c; --ar-bleu:#9db3ea; --ar-od:#9aa86a; --ar-regle:#6d7387; --ar-regle2:#2f3750; --ar-bas:#a7a394; --ar-ombre:rgba(0,0,0,.7);
  --a-hq:#6fae8f; --a-bg:#d3a25a; --a-rs:#c08ab8; --a-rp:#7fb2c2; --a-dg:#93abc9; --a-fc:#dc8f6c;
"""
# les rôles de --paper, --ink et --olive-dark sont ceux de Salle des cartes : --paper est le texte posé sur --olive-dark (fenêtres, messages, menus), --ink le texte posé sur un fond plein
_ARCHIVES_TOKENS = r"""  --paper: var(--ar-encre); --paper-light: var(--ar-encre); --paper-dark: var(--ar-encre2); --paper-edge: var(--ar-regle); --page-bg: var(--ar-bond);
  --ink: var(--ar-bond); --ink-faded: var(--ar-kraft);
  --olive: var(--ar-kraft); --olive-dark: var(--ar-bond); --olive-deep: var(--ar-bond);
  --khaki: var(--ar-regle); --khaki-light: var(--ar-encre2); --rust: var(--ar-rouge); --red-stamp: var(--ar-rouge); --red-faded: var(--ar-rouge);
  --amber-dark: var(--ar-encre); --green-radar: var(--ar-od); --kraft-bg: none;
  --f-stencil: 'Big Shoulders Stencil Display', 'Impact', sans-serif; --f-typewriter: 'Courier Prime', 'Courier New', monospace; --f-field: 'Courier Prime', 'Courier New', monospace;
  --f-condensed: 'Barlow Condensed', 'Arial Narrow', sans-serif; --f-ui: 'Barlow Condensed', 'Arial Narrow', sans-serif; --f-mono: 'Courier Prime', 'Courier New', monospace;
  --mp-action: var(--ar-encre); --mp-on-action: var(--ar-bond); --mp-text: var(--ar-encre); --mp-text-2: var(--ar-encre2); --mp-line: var(--ar-regle);
  --mp-field-bg: var(--ar-champ); --mp-field-fg: var(--ar-bleu); --mp-field-hint: var(--ar-encre2);
  --accent: var(--ar-encre2); --stamp: var(--ar-rouge); --amber: var(--ar-encre); --board: var(--ar-sous); --board-2: var(--ar-sous);
  --lamp: rgba(255,250,235,.06); --line: rgba(27,26,23,.35); --grain: 0; --scan: 0; --rot: 0deg; --rad: 0;
  --f-disp: 'Courier Prime', 'Courier New', monospace; --f-sten: 'Big Shoulders Stencil Display', 'Impact', sans-serif; --f-body: 'Barlow Condensed', 'Arial Narrow', sans-serif; --ink-2: var(--ar-encre2);
  color: var(--ar-encre);
"""


def archives_tokens_css():
    """Les palettes puis les jetons du dist tirés d'elles."""
    return ('/* ---- Archives (archives-jour, archives-nuit) : les palettes, puis les jetons du dist ; ni kraft, ni grain, ni balayage, ni rotation ; coins droits ---- */\n'
            + 'body[data-theme^="archives-"] {\n%s}\nbody[data-theme="archives-nuit"] {\n%s}\n' % (_ARCHIVES_JOUR, _ARCHIVES_NUIT)
            + ''.join('body[data-theme="%s"] {\n%s}\n' % (th, _ARCHIVES_TOKENS) for th in ARCHIVES_THEMES))


def archives_barre_css(selecteur):
    """Une barre d'outils posée dans une zone de document reprend, sous Archives, les jetons de l'interface."""
    return 'body[data-theme^="archives-"] %s {\n%s}\n' % (selecteur, _ARCHIVES_TOKENS)


# ce qui, d'une règle Salle des cartes, change pour sa jumelle Archives (dans cet ordre)
_ARCHIVES_DE = (('data-theme^="cartes-"', 'data-theme^="archives-"'), ('data-theme="cartes-jour"', 'data-theme="archives-jour"'),
                ('var(--c-tx2)', 'var(--ar-encre2)'), ('var(--c-tx)', 'var(--ar-encre)'), ('var(--c-surf2)', 'var(--ar-champ)'), ('var(--c-surf)', 'var(--ar-bond)'), ('var(--c-filet)', 'var(--ar-regle)'),
                ('var(--c-fond)', 'var(--ar-bond)'), ('var(--c-or)', 'var(--ar-encre)'), ('var(--c-prim-bg)', 'var(--ar-encre)'), ('var(--c-prim-fg)', 'var(--ar-bond)'), ('var(--c-rouge)', 'var(--ar-rouge)'),
                ("'B612 Mono', monospace", 'var(--ar-type)'), ("'B612', sans-serif", 'var(--ar-form)'),
                ('border-radius: 4px 4px 0 0', 'border-radius: 0'), ('border-radius: 4px', 'border-radius: 0'), ('border-radius: 3px', 'border-radius: 0'), ('border-radius: 2px', 'border-radius: 0'),
                ('15px', '16px'), ('rgba(20, 33, 61, .05)', 'rgba(27, 26, 23, .05)'))


# ce qu'une jumelle Archives garde d'une règle : couleurs, polices, filets, coins. Le texte et la disposition (casse, contenu engendré, tailles, marges) restent ceux de Cold War OTAN.
_ARCHIVES_GARDE = re.compile(r'(?:--[\w-]+|color|background(?:-[a-z]+)?|border(?:-[a-z-]+)?|box-shadow|font|font-family|opacity|scrollbar-color|outline(?:-color)?)$')


def _archives_decls(m):
    gardes = []
    for d in m.group(1).split(';'):
        prop, deux, val = d.partition(':')
        prop = prop.strip()
        if not deux or not _ARCHIVES_GARDE.match(prop):
            continue
        if prop == 'font':       # le raccourci : la famille seule, qui suit la taille et l'interligne
            prop, val = 'font-family', re.sub(r'^.*?\d(?:px|em|rem|%)(?:\s*/\s*[\d.]+(?:px|em|%)?)?\s+', '', val.strip())
        gardes.append('%s: %s' % (prop, val.strip()))
    return '{ %s }' % '; '.join(gardes) if gardes else '{}'


def archives_de(css, tri=True):
    """La jumelle Archives de règles écrites pour Salle des cartes : mêmes sélecteurs, jetons Archives, coins droits. Aucune règle d'un autre thème n'en sort.
    tri : ne garder que couleurs, polices, filets et coins ; tri=False, pour le panneau du Briefing Generator, garde la règle entière."""
    for a, b in _ARCHIVES_DE:
        css = css.replace(a, b)
    if tri:
        css = re.sub(r'\{([^{}]*)\}', _archives_decls, re.sub(r'/\*.*?\*/', '', css, flags=re.S))
        css = re.sub(r'(?m)^[^{}\n]+\{\}[ \t]*\n?', '', css)
    return css


# Ce qu'Archives ajoute aux jumelles, dans les six outils : la barre au filet d'encre, les textes posés sur un aplat
_ARCHIVES_UI_PLUS = r"""
/* ---- Archives : ce que les jumelles ne disent pas ---- */
/* le contour de focus, 3 : 1 au moins contre le fond qu'il touche : sur les voiles sombres, sur la carte, sur un aplat */
body[data-theme^="archives-"] :is(.rp-info, .rp-search-btn, .leaflet-marker-icon):focus-visible { outline-color: #1b1a17 !important; }
body[data-theme^="archives-"] .cover-img-box:focus-visible { outline-color: #f6efdc !important; }       /* le contour est posé sur la photo, sombre : clair, jour et nuit */
body[data-theme^="archives-"] .wing-action-btn:not(:hover) { background: transparent; }       /* le voile sombre : le rouge y tombe sous 4,5 : 1 */
body[data-theme^="archives-"] .toolbar { border-bottom: 2px solid var(--ar-encre) !important; }
body[data-theme^="archives-"] .toolbar :is(.tb-brand-main, .tb-brand-short) { font-family: var(--ar-sten) !important; font-size: 18px !important; line-height: .95 !important; letter-spacing: .02em !important; }       /* une seule face, la 800 : le gras demandé la prend */
body[data-theme^="archives-"] .toolbar :is(.tb-brand-sub, .tb-classif) { font-family: var(--ar-type) !important; }
body[data-theme^="archives-"] .toolbar :is(.tb-btn, .mp-back-injected, .tbm-trigger, .tb-lang-btn) { border-color: var(--ar-encre) !important; }
body[data-theme^="archives-"] :is(.toolbar, .editor, .panel, .ui-panel, .ui-tabbar, .tab-bar, .toast, .tbm-panel, .editor *, .ui-panel *) { border-radius: 0 !important; }
body[data-theme^="archives-"] :is(.tbm-opt.active, .tbm-opt:hover, .tbm-opt:focus-visible, .tbm-cat[aria-pressed="true"]):not(.mn-danger) { color: var(--ar-encre) !important; }
body[data-theme^="archives-"] :is(.ui-btn.primary:hover) { background: var(--ar-encre); color: var(--ar-bond); }
body[data-theme^="archives-"] :is(.btn-remove-row:hover, .logo-thumb-del:hover, .wing-action-reset:hover, .dc-warn) { color: var(--ar-bond) !important; }
body[data-theme^="archives-"] ::placeholder { color: var(--ar-encre2) !important; opacity: 1 !important; }
/* un aplat d'encre (choix fait) ou de rouge (retrait survolé) porte le texte du papier */
body[data-theme^="archives-"] :is(.tb-btn.active, .tb-btn.on, .tb-btn.go, .dsp-seg .tb-btn.on, .ui-seg-btn[aria-pressed="true"], .ui-btn.primary:hover, .miz-btn.primary:hover, .rt-btn.go, .fi-tabs .rt-btn[aria-pressed="true"],
  .ed-phase-card .phase-num, .ed-btn-move:hover:not(:disabled), .pt-row.sel .pt-num, .dr-tool.on, .wing-restore-btn:hover, .wing-restore-btn:focus-visible, .dsx-badge, .tb-count) { background: var(--ar-encre) !important; color: var(--ar-bond) !important; }
body[data-theme^="archives-"] :is(.toolbar .tb-btn.danger:hover, .tb-btn.danger:focus-visible, .ed-img-zone .img-rm, .phase-bar button.danger:hover:not(:disabled), .ed-phase-card .phase-rm, .ed-ch-toggle.is-custom, .ed-img-card-rm, .pt-del:hover, .pt-del:focus-visible, .cf-del:hover, .cf-del:focus-visible) { background: var(--ar-rouge) !important; color: var(--ar-bond) !important; }
/* les textes que le dist écrit à la couleur des filets (--khaki) ou estompés */
body[data-theme^="archives-"] .toolbar .tb-brand.tb-switch::after,
body[data-theme^="archives-"] :is(.dsp-sub, .wing-hint, .wing-size-counter, .empty-placeholder, .ed-label-hint, .img-credit, .logo-thumb-none, .preview-placeholder, .snap-fingerprint, .fm-stub-placeholder small, .fm-section-title, .tb-more-chev) { color: var(--ar-encre2) !important; opacity: 1 !important; }
"""


# Le panneau des six outils sous Salle des cartes : écrit une fois, lu par les six builds (le Field Manual ne le prend pas). Posé après la feuille de la charte : un filet entre les sections, des titres en B612 gras sans numéro
# ni capitales, des champs à filet bas, des boutons au trait. Les règles propres à un outil (colonnes du FC, image du RS, liste du HQ) sont dans le build de l'outil.
_CARTES_PANEL_CSS = r"""/* ============ SALLE DES CARTES (cartes-nuit, cartes-jour) : le panneau sans cadres, le même dans les six outils ============ */
/* le panneau : un filet entre les sections, des champs à filet bas, une croix sans cadre */
body[data-theme^="cartes-"] :is(.editor, .panel) { background: var(--c-surf) !important; color: var(--c-tx) !important; }
/* « Affichage », le choix en cours : à l'aplat d'action et à son texte (l'ambre foncé et le crème de la base ne se lisent pas sous Salle des cartes · jour) */
body[data-theme^="cartes-"] .dsp-seg .tb-btn.on, body[data-theme^="cartes-"] .dsp-seg .tb-btn.on:hover { background: var(--mp-action); border-color: var(--mp-action); color: var(--mp-on-action); box-shadow: inset 0 -3px 0 var(--mp-action); }
body[data-theme^="cartes-"] :is(.editor, .panel) :is(details.ed-section, .ed-section) { background: transparent !important; border: 0 !important; border-bottom: 1px solid var(--c-filet) !important; border-radius: 0 !important; margin: 0 !important; box-shadow: none !important; }
body[data-theme^="cartes-"] :is(.editor, .panel) .ui-fold-head { background: transparent !important; border: 0 !important; min-height: 52px !important; padding: 0 18px !important; }
body[data-theme^="cartes-"] :is(.editor, .panel) .ui-fold-head::before { border-left-color: var(--c-tx2) !important; }
body[data-theme^="cartes-"] :is(.editor, .panel) .ui-fold-head > span:first-child { font: 700 16px/1 'B612', sans-serif !important; color: var(--c-tx) !important; letter-spacing: 0 !important; text-transform: none !important; }
body[data-theme^="cartes-"] :is(.editor, .panel) .ui-foldic { border-left: 0 !important; color: var(--c-tx2) !important; }
body[data-theme^="cartes-"] :is(.editor, .panel) :is(.ed-body, .ed-section-body, details > div) { padding-left: 18px !important; padding-right: 18px !important; }
body[data-theme^="cartes-"] :is(.editor, .panel) :is(input:not([type="checkbox"], [type="radio"], [type="color"], [type="range"], [type="file"]), textarea, .tbm-trigger)@Z@ { background: var(--c-surf2) !important; color: var(--c-tx) !important; border: 0 !important; border-bottom: 2px solid var(--c-filet) !important;
  border-radius: 4px 4px 0 0 !important; font-family: 'B612', sans-serif !important; font-variant-numeric: tabular-nums; }
body[data-theme^="cartes-"] :is(.editor, .panel) :is(input:not([type="checkbox"], [type="radio"], [type="color"], [type="range"], [type="file"]), textarea, .tbm-trigger):focus@Z@ { border-bottom-color: var(--c-or) !important; }
body[data-theme^="cartes-"] :is(.editor, .panel) .ed-btn-icon@Z@ { border: 0 !important; background: none !important; color: var(--c-tx2) !important; }
body[data-theme^="cartes-"] :is(.editor, .panel) :is(label, .ed-label, .ui-lbl, .ed-label-hint)@Z@ { font: 400 12px/1 'B612', sans-serif !important; color: var(--c-tx2) !important; text-transform: none !important; letter-spacing: 0 !important; }
body[data-theme^="cartes-"] :is(.editor, .panel) :is(button, .ed-btn):not(.ed-btn-icon):not(.ui-foldic)@Z@@B@ { color: var(--c-tx) !important; border-color: var(--c-filet) !important; background: transparent !important; border-radius: 4px !important;
  font-family: 'B612', sans-serif !important; text-transform: none !important; letter-spacing: 0 !important; }
body[data-theme^="cartes-"] :is(.editor, .panel) :is(.ed-drop, .ed-img-drop, .drop-zone, .ed-upload)@Z@ { background: var(--c-surf2) !important; color: var(--c-tx2) !important; border-color: var(--c-filet) !important; }
body[data-theme^="cartes-"] :is(.editor, .panel) :is(p, small, .ui-note, .ed-hint)@Z@ { color: var(--c-tx2) !important; }
"""

# Ce que le panneau des cinq autres outils (DG, FC, RS, RP, HQ) ajoute à la règle commune : le résumé d'une section et ses compteurs, la tête du Route Planner (.ui-fa-box, sans son numéro), les listes natives, les en-têtes
# de tableau, les boutons .miz-btn. Le BG ne la prend pas : sa règle d'aujourd'hui ne change d'aucune valeur calculée.
_CARTES_PANEL_PLUS_CSS = r"""/* ---- le panneau des cinq autres outils : ce que la règle commune ne dit pas ---- */
body[data-theme^="cartes-"] :is(.editor, .panel) :is(.ui-fold-head, .ui-fa-box) { background-image: none !important; }
body[data-theme^="cartes-"] :is(.editor, .panel) .ui-fold-head.ui-fa-on { padding-right: 56px !important; }       /* la place de l'icône « Tout replier » : le résumé à droite ne passe pas dessous */
body[data-theme^="cartes-"] :is(.editor, .panel) .ui-fa-box { background: transparent !important; border: 0 !important; }
body[data-theme^="cartes-"] :is(.editor, .panel) .ui-fa-box > .ui-fold-head > .ed-title { font: 700 16px/1 'B612', sans-serif !important; color: var(--c-tx) !important; letter-spacing: 0 !important; text-transform: none !important; }
body[data-theme^="cartes-"] :is(.editor, .panel) .ed-title::before { content: none !important; }       /* le numéro de section du Route Planner (compteur CSS) */
body[data-theme^="cartes-"] :is(.editor, .panel) .ui-fold-head { font: 700 16px/1.2 'B612', sans-serif !important; text-transform: none !important; letter-spacing: 0 !important; }       /* un titre écrit en texte nu dans la tête (Flight Configurator) */
body[data-theme^="cartes-"] :is(.editor, .panel) .ui-impbox > .ui-fold-head { min-height: 44px !important; padding: 0 !important; font: 700 13px/1.2 'B612', sans-serif !important; }       /* la tête de la boîte « Importer » : une sous-tête, pas un titre de section */
body[data-theme^="cartes-"] :is(.editor, .panel) .ui-impbox > .ui-fold-head > span:first-child { font: 700 13px/1.2 'B612', sans-serif !important; color: var(--c-tx2) !important; }
body[data-theme^="cartes-"] :is(.editor, .panel) :is(.ui-fold-head, .ui-fa-box) :is(.ui-sum, small, .fc-count, .fc-sum)@Z@ { font: 400 12px/1.2 'B612', sans-serif !important; color: var(--c-tx2) !important; text-transform: none !important; letter-spacing: 0 !important; }
body[data-theme^="cartes-"] :is(.editor, .panel) .ui-fold-head > :is(.ui-sum, small, .fc-count, .fc-sum):first-child { font: 400 12px/1.2 'B612', sans-serif !important; color: var(--c-tx2) !important; }       /* le résumé placé le premier : il n'est pas le titre */
body[data-theme^="cartes-"] :is(.editor, .panel) .ui-foldic { background: transparent !important; }
body[data-theme^="cartes-"] :is(.editor, .panel) select@Z@ { background: var(--c-surf2) !important; color: var(--c-tx) !important; border: 0 !important; border-bottom: 2px solid var(--c-filet) !important; border-radius: 4px 4px 0 0 !important; font-family: 'B612', sans-serif !important; text-transform: none !important; letter-spacing: 0 !important; }
body[data-theme^="cartes-"] :is(.editor, .panel) select:focus@Z@ { border-bottom-color: var(--c-or) !important; }
body[data-theme^="cartes-"] :is(.editor, .panel) :is(legend, th)@Z@ { font: 400 12px/1 'B612', sans-serif !important; color: var(--c-tx2) !important; text-transform: none !important; letter-spacing: 0 !important; }
/* un bouton choisi ou principal garde les couleurs que la charte lui donne (la règle commune ne le met pas au trait) ; il prend la forme des autres : coins, B612, sans capitales */
body[data-theme^="cartes-"] :is(.editor, .panel) :is(button, .ed-btn):where([aria-pressed="true"], .on, .active, .primary):not(.ed-btn-icon):not(.ui-foldic)@Z@ { border-radius: 4px !important; font-family: 'B612', sans-serif !important; text-transform: none !important; letter-spacing: 0 !important; }
"""


# Les zones qui gardent leur palette de document, sans que le panneau les atteigne : la fiche de navigation du Route Planner (dans son panneau) et les fiches, vignettes et comparaison du Flight Configurator (dans son éditeur).
# Exclues par :where() : aucune spécificité en plus.
CARTES_PANEL_ZONES = '.sheet, .rt-paper, .rt-mini, .rt-thumb, .kb-mini, .cmp-view, .cmp-credit, .cmp-strip, .cmp-st'
# Les états que la règle des boutons ne met pas au trait : le bouton choisi et le bouton principal gardent ce que la charte leur donne
CARTES_PANEL_ETATS = '[aria-pressed="true"], .on, .active, .primary'


def cartes_panel_css(plus=True):
    """La règle du panneau sous Salle des cartes : une seule écriture, lue par les six outils ; plus=True ajoute ce que les cinq autres outils lui ajoutent (le BG ne le prend pas) et laisse les zones de document
    (CARTES_PANEL_ZONES) et les boutons choisis ou principaux (CARTES_PANEL_ETATS) comme ils étaient ; plus=False rend au BG sa règle d'avant, au caractère près."""
    z = ':not(:where(%s), :where(%s) *)' % (CARTES_PANEL_ZONES, CARTES_PANEL_ZONES) if plus else ''
    b = ':not(:where(%s))' % CARTES_PANEL_ETATS if plus else ''
    css = (_CARTES_PANEL_CSS + (_CARTES_PANEL_PLUS_CSS if plus else '')).replace('@Z@', z).replace('@B@', b)
    return css + archives_de(css, tri=plus)


# Archives : le panneau en formulaire, écrit une fois. Ces règles-ci sont celles du Briefing Generator ; les cinq autres outils (DG, FC, RS, RP, HQ) y ajoutent _ARCHIVES_FORM_OUTILS_CSS. @E : le panneau.
_ARCHIVES_FORM_CSS = r"""/* ============ ARCHIVES : le panneau ============ */
.ar-form { display: none; }
@E { margin: 16px 0 16px 16px; padding: 18px 22px 60px !important; background: var(--ar-bond) !important; border: 0 !important; box-shadow: 0 2px 0 var(--ar-regle2), 0 12px 26px var(--ar-ombre) !important; }
@media screen { body[data-theme^="archives-"] :is(.app, .ui-vsplit, .preview-wrap) { background: var(--ar-sous) !important; } }
@E .ar-form { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 4px 12px; padding: 0 0 8px; border-bottom: 2px solid var(--ar-encre); font: 600 18px/1 var(--ar-form); letter-spacing: .12em; color: var(--ar-encre); text-transform: uppercase; }
@E .ar-form small { font: 400 13px/1 var(--ar-type); letter-spacing: 0; text-transform: none; color: var(--ar-encre2); }
@E details.ed-section { margin: 0 !important; border: 0 !important; border-bottom: 1px solid var(--ar-regle2) !important; }
@E .ed-section > .ui-fold-head { min-height: 46px !important; padding: 0 !important; }
@E .ed-section > .ui-fold-head > span:not(.ui-sum) { font: 600 18px/1 var(--ar-form) !important; letter-spacing: .06em !important; text-transform: uppercase !important; }
@E .ed-content { padding: 2px 0 18px !important; row-gap: 14px !important; }
@E label { font: 500 14px/1.2 var(--ar-form) !important; letter-spacing: .02em !important; text-transform: none !important; color: var(--ar-encre2) !important; }
@E label::before { content: none; }
/* les rangées : des cases jointes, numérotées d'une section à l'autre */
@E .ed-content > .ed-field-row { display: grid !important; grid-template-columns: 1fr 1fr !important; gap: 0 !important; margin: 0; border: 1px solid var(--ar-encre); }
@E .ed-content > .ed-field-row:has(+ .ed-field-row) { margin-bottom: -14px; border-bottom: 0; }
@E .ed-content > .ed-field-row > .ed-field { position: relative; margin: 0; min-width: 0; }
@E .ed-content > .ed-field-row > .ed-field + .ed-field { border-left: 1px solid var(--ar-encre); }
@E .ed-content > .ed-field-row > .ed-field > label { position: absolute; left: 10px; top: 7px; right: 6px; margin: 0; pointer-events: none; line-height: 1 !important; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
@E .ed-content > .ed-field-row > .ed-field > label[data-arn]::before { content: attr(data-arn) '. '; content: attr(data-arn) '. ' / ''; display: inline; position: static; width: auto; height: auto; margin: 0; background: none; }
@E :is(input:not([type="checkbox"], [type="radio"], [type="file"], [type="color"], [type="range"]), textarea, .tbm-trigger) { background: transparent !important; border: 0 !important; border-bottom: 1px solid var(--ar-regle) !important; box-shadow: none !important; color: var(--ar-bleu) !important; font: 400 14px/1.3 var(--ar-type) !important; letter-spacing: 0 !important; text-transform: none !important; }
@E :is(input, textarea)::placeholder { color: var(--ar-encre2) !important; opacity: 1 !important; }
/* un champ à état garde sa couleur, texte et filet (une case jointe, sans filet, en prend un) : rouge ou refusé, puis orange ; `:not(#_)` passe devant la règle des saisies et celle des cases */
@E :is(input, textarea, .tbm-trigger):is(.bad, .tm-redin, .red, .gs-err, [aria-invalid="true"]):not(#_) { color: var(--ar-rouge) !important; border-bottom: 1px solid var(--ar-rouge) !important; }
@E :is(input, textarea, .tbm-trigger):is(.amb, .tm-ambin, .gs-auto):not(#_) { color: var(--ar-orange) !important; border-bottom: 1px solid var(--ar-orange) !important; }
@E .tm-redw .tm-warn { color: var(--ar-rouge) !important; }       /* le ⚠, blanc sur l'aplat de Cold War OTAN : ici sur la feuille */
@E .ed-content > .ed-field-row > .ed-field > input { width: 100%; height: 60px !important; padding: 24px 10px 6px !important; border: 0 !important; font: 700 16px/1.2 var(--ar-type) !important; }
@E :is(input, textarea, select, button, .tbm-trigger, summary):focus-visible { outline: 2px solid var(--ar-encre) !important; outline-offset: -2px; }
@E button.ed-img-card-rm:focus-visible { outline-color: var(--ar-bond) !important; }       /* posé sur un aplat rouge */
body[data-theme^="archives-"] :is(.ui-vsplit, .bg-full-btn):focus-visible { outline-color: #efe9d8 !important; }       /* sur le voile sombre de l'aperçu */
/* les listes : a., b., c. sur pointillés */
@E .ed-list { display: block; counter-reset: pt; border-top: 1px solid var(--ar-regle2); }
@E .ed-list-item { display: grid !important; grid-template-columns: 24px minmax(0, 1fr) 44px; align-items: center; gap: 0 !important; margin: 0 !important; border-bottom: 1px dotted var(--ar-regle); counter-increment: pt; }
@E .ed-list-item::before { content: counter(pt, lower-alpha) '.'; align-self: start; padding-top: 12px; font: 400 14px/1.35 var(--ar-type); color: var(--ar-encre2); }
@E .ed-list-item textarea { box-sizing: border-box; min-height: 44px !important; padding: 12px 4px 8px !important; border: 0 !important; font: 400 14px/1.35 var(--ar-type) !important; resize: none; }
@E .ed-btn-icon { border: 0 !important; background: none !important; color: var(--ar-encre2) !important; }
@E .ed-list-item .ed-btn-icon { width: 44px; height: 44px; font-size: 18px !important; font-weight: 400 !important; }
/* le reste : ajouts sans cadre, cartes de groupe au trait */
@E button:is(.ed-btn-add, .ed-btn-subtask-add) { justify-content: flex-start; min-height: 44px; padding: 0 2px !important; background: none !important; border: 0 !important; font: 600 14px/1 var(--ar-form) !important; letter-spacing: .02em !important; text-transform: none !important; color: var(--ar-encre) !important; text-align: left; }
@E button.ui-impbtn { background: none !important; border: 1px solid var(--ar-encre) !important; font-family: var(--ar-form) !important; }
@E button.ui-impbtn, @E button.ui-impbtn * { color: var(--ar-encre) !important; text-transform: none !important; }
@E .ui-impbox { border-top: 1px solid var(--ar-regle2) !important; }
@E :is(.ed-phase-card, .ed-img-card, .ed-radio-block) { background: none !important; border: 1px solid var(--ar-encre) !important; box-shadow: none !important; }
@E .ed-img-card { padding: 10px 12px 12px !important; }
@E .ed-img-card-num { position: static !important; display: block; height: 0; line-height: 44px !important; transform: none !important; padding: 0 !important; background: none !important; border: 0 !important; color: var(--ar-encre) !important; font: 600 16px/1 var(--ar-form) !important; letter-spacing: .06em !important; }
@E .ed-img-zone { background: none !important; border: 1px dashed var(--ar-encre) !important; }
@E .ed-img-zone, @E .ed-img-zone .img-text { color: var(--ar-encre) !important; }
@E :is(.ed-radio-item-row, .ed-airfield-row) { background: none !important; border: 0 !important; border-bottom: 1px solid var(--ar-regle2) !important; }
@E :is(.metar-panel, .phase-empty) { background: none !important; border: 1px dashed var(--ar-regle) !important; color: var(--ar-encre2) !important; font: 400 13px/1.4 var(--ar-type) !important; }
@E .metar-panel > summary { background: none !important; color: var(--ar-encre) !important; font: 600 14px/1.2 var(--ar-form) !important; letter-spacing: 0 !important; text-transform: none !important; }
@E :is(.ui-note, .ui-note *, .ed-img-card-rm, .phase-rm, .phase-num, .ed-ch-toggle, .wing-ro-full, .wing-ro-meta) { font-size: 12px !important; }
body[data-theme^="archives-"] .tab-bar button { font-size: 12px !important; }
body[data-theme^="archives-"] .tab-bar button, body[data-theme^="archives-"] .tab-bar button * { color: var(--ar-encre) !important; }
body[data-theme^="archives-"] .tab-bar button:is(.active, [aria-selected="true"]) { background: var(--ar-kraft) !important; }
@media (max-width: 719.98px) { @E { margin: 8px 8px 84px; padding: 14px 14px 30px !important; } }
"""

# Ce que les cinq autres outils ajoutent au formulaire du Briefing Generator, et qu'ils ont en commun. Tailles de texte : 12, 13, 14, 16, 18, 24, 40 px (I3).
_ARCHIVES_FORM_OUTILS_CSS = r"""/* ============ ARCHIVES : ce que les cinq autres outils ajoutent au formulaire ============ */
/* la feuille descend jusqu'au bas du panneau : pas de bande sombre sous une feuille coupée */
@E { margin-bottom: 0; }
@media (max-width: 719.98px) { @E { margin: 8px 8px 0; } }
/* les sections : un filet entre elles, le titre au pochoir de formulaire ; la place de l'icône « Tout replier » reste libre */
@E .ed-section { margin: 0 !important; border: 0 !important; border-bottom: 1px solid var(--ar-regle2) !important; background: none !important; box-shadow: none !important; }
@E .ed-section > .ui-fold-head, @E .ed-head.ui-fold-head { min-height: 46px !important; padding: 0 !important; background: none !important; border: 0 !important; }
@E .ui-fold-head.ui-fa-on { padding-right: 56px !important; }
@E .ed-section > .ui-fold-head > span:first-of-type, @E .ed-head { font: 600 18px/1 var(--ar-form) !important; letter-spacing: .06em !important; text-transform: uppercase !important; color: var(--ar-encre) !important; }
@E :where(.ui-imp-h, .tbm-chip, .ui-avert:not(.ui-note)) { font-size: 12px !important; }       /* rien sous 12 px (I3) */
@E :is(.ui-seg-btn, .tb-btn)[aria-pressed="true"]:focus-visible, @E .pt-del:focus-visible, @E .pt-row.sel .pt-num:focus-visible { outline-color: var(--ar-bond) !important; }       /* posés sur un aplat d'encre ou de rouge */
@E .ed-head small { font: 400 13px/1.2 var(--ar-type) !important; letter-spacing: 0 !important; text-transform: none !important; color: var(--ar-encre2) !important; }
@E .ui-sum { font: 400 13px/1.2 var(--ar-type) !important; letter-spacing: 0 !important; text-transform: none !important; color: var(--ar-encre2) !important; }
/* une section repliée qui porte un résumé : 6 px au-dessus et au-dessous */
@E details.ed-section:not([open]) > .ui-fold-head:has(> .ui-sum), @E .ed-section[data-open="false"] .ed-head.ui-fold-head:has(> .ui-sum) { padding-top: 6px !important; padding-bottom: 6px !important; }
@E details.ed-section:not([open]) > .ui-fold-head > .ui-sum, @E .ed-section[data-open="false"] .ed-head.ui-fold-head > .ui-sum { margin: 0 !important; }       /* sans la remontée du style commun : le résumé ne mord pas sur le titre de 18 px */
@E .ed-body { padding: 2px 0 18px !important; background: none !important; }
@E .ui-note:not(.ui-avert), @E .ui-note:not(.ui-avert) * { font: 400 13px/1.4 var(--ar-type) !important; color: var(--ar-encre2) !important; }
@E .ui-note.ui-avert { font-size: 13px !important; }
@E .lbl { font: 500 14px/1.2 var(--ar-form) !important; color: var(--ar-encre2) !important; text-transform: none !important; letter-spacing: 0 !important; }
@E .lbl::before { content: none; }
@E .ui-seg-btn { font: 600 14px/1 var(--ar-form) !important; }
/* « Importer » : un repli de second rang */
@E .ui-impbox { border: 0 !important; margin: 0 !important; }
@E .ui-impbox > .ui-fold-head, @E .ui-impbox > .ui-fold-head > span { font: 600 14px/1.2 var(--ar-form) !important; letter-spacing: .02em !important; text-transform: none !important; }
/* les cases jointes d'une rangée de champs : la liste, le texte long et les boutons segmentés prennent la case ; le libellé finit par « … » avant le chevron */
@E .ed-content > .ed-field-row > .ed-field > .tbm-trigger { width: 100%; height: 60px !important; padding: 24px 10px 6px !important; border: 0 !important; font: 700 16px/1.2 var(--ar-type) !important; }
@E :is(.ed-content > .ed-field-row, .fc-row3, .fc-row4, .li-grid) > .ed-field:has(> .tbm-trigger) > label { right: 30px !important; }
@E :is(.ed-content > .ed-field-row, .fc-row3, .fc-row4, .li-grid) > .ed-field > textarea { padding-top: 24px !important; }
@E :is(.ed-content > .ed-field-row, .fc-row3, .fc-row4, .li-grid) > .ed-field > :is(.ui-seg, button.ed-btn-add) { margin-top: 24px; }
@E :is(.ed-content > .ed-field-row, .fc-row3, .fc-row4, .li-grid) > .ed-field > .ui-note { padding: 0 10px 6px; }
/* les cases jointes sur plusieurs rangées : une unité (et les grilles de champs d'une carte) */
@E :is(.fc-row3, .fc-row4, .li-grid) { gap: 0 !important; padding: 0 1px 1px 0; margin: 6px 0 0 !important; }
@E :is(.fc-row3, .fc-row4, .li-grid) + .li-grid { margin-top: -1px !important; }
@E :is(.fc-row3, .fc-row4, .li-grid) > .ed-field { position: relative; margin: 0 -1px -1px 0 !important; border: 1px solid var(--ar-encre); min-width: 0; }
@E :is(.fc-row3, .fc-row4, .li-grid) > .ed-field > label { position: absolute; left: 10px; top: 7px; right: 4px; margin: 0 !important; line-height: 1 !important; pointer-events: none; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
@E :is(.fc-row3, .fc-row4, .li-grid) > .ed-field > :is(input, .tbm-trigger) { width: 100% !important; height: 60px !important; padding: 24px 10px 6px !important; border: 0 !important; background-color: transparent !important; }
/* un champ d'une grille qui n'a pas de libellé (une heure et son nom) garde sa hauteur */
@E .li-grid > .ed-field.ed-field:not(:has(> label)) > input { height: 44px !important; padding: 6px 10px !important; }       /* la classe doublée : devant la case à 60 px */
/* la marque d'un champ repris du paquet : « (FC) » à côté du libellé */
@E .ed-field > label .sh, @E .sh { border: 0 !important; padding: 0 !important; background: none !important; color: var(--ar-encre2) !important; font: 400 12px/1 var(--ar-type) !important; letter-spacing: 0 !important; }
@E .sh::before { content: '('; } @E .sh::after { content: ')'; }
/* les lignes de points : un tableau au trait */
@E .pt-head span { font: 600 13px/1 var(--ar-form) !important; letter-spacing: .06em !important; color: var(--ar-encre2) !important; }
@E .pt-blk { background: none !important; border: 0 !important; border-top: 1px solid var(--ar-encre) !important; padding: 8px 0 !important; margin: 0 !important; }
@E .pt-blk > :last-child { border-bottom: 0 !important; }
@E .pt-num:not(:hover, :focus-visible) { background: none !important; border: 0 !important; color: var(--ar-encre) !important; }
@E .pt-num { font: 800 24px/1 var(--ar-sten) !important; }
@E .pt-row.sel .pt-num { background: var(--ar-encre) !important; color: var(--ar-bond) !important; }
@E :is(.pt-row, .pt-pos, .pt-tm) .in { background: transparent !important; border: 0 !important; border-bottom: 1px dotted var(--ar-regle) !important; font: 400 14px/1.3 var(--ar-type) !important; }
@E .pt-row .in:first-of-type { font-weight: 700 !important; }
@E :is(.pt-del, .pk-x):not(:hover, :focus-visible) { border: 0 !important; background: none !important; color: var(--ar-encre2) !important; }
@E :is(.pt-del, .pk-x) { font-size: 18px !important; }
@E :is(.pt-tm-w, .pt-tm-n, .gs-def-u) { font: 500 13px/1.1 var(--ar-form) !important; letter-spacing: 0 !important; text-transform: none !important; color: var(--ar-encre2) !important; }
/* les étiquettes au trait ; celles qui avertissent gardent leur couleur */
@E :is(.cr-tag, .snap-tag, .snap-flight-tag):not(.cr-flag, .gone) { background: none !important; border: 1px solid var(--ar-regle) !important; color: var(--ar-encre2) !important; }
@E :is(.cr-tag, .snap-tag, .snap-flight-tag) { font: 500 12px/1.4 var(--ar-form) !important; letter-spacing: .04em !important; text-transform: none !important; }
/* une valeur plus longue que sa case finit par « … » */
@E input:not([type="checkbox"], [type="radio"], [type="file"], [type="color"], [type="range"]) { text-overflow: ellipsis; }
/* au téléphone et au doigt, la saisie reste à 16 px (le téléphone ne zoome pas) */
@media (max-width: 719.98px), (pointer: coarse) { @E :is(input:not([type="checkbox"], [type="radio"], [type="file"], [type="color"], [type="range"]), textarea, .tbm-trigger) { font-size: 16px !important; } }
"""

# La feuille posée à gauche de la page (DG, RP, Recon Station) : empilée, la marge de droite comme celle de gauche
_ARCHIVES_FORM_EMPILEE_CSS = r"""@media (max-width: 1023.98px) { @E { margin-right: 16px; } }
@media (max-width: 719.98px) { @E { margin-right: 8px; } }
"""

# Deux feuilles côte à côte sur le fond sombre (Flight Configurator, HQ) : @S le fond sombre, @C les deux colonnes, @R leur rangée
_ARCHIVES_FORM_DEUX_CSS = r"""@S { background: var(--ar-sous) !important; box-shadow: none !important; margin: 0 !important; padding: 16px !important; }
@E @R { gap: 20px !important; }
@E :is(@C) { background: var(--ar-bond); padding: 18px 22px 28px; box-shadow: 0 2px 0 var(--ar-regle2), 0 12px 26px var(--ar-ombre); }
@media (max-width: 719.98px) { @S { padding: 8px !important; } @E :is(@C) { padding: 14px 14px 22px; } }
"""


def archives_form_css(panneau, outils=True, propre='', empilee=False, deux=None):
    """La feuille du formulaire d'Archives pour le panneau `panneau` ('#editor', '#panel'…). outils=False : celle du Briefing Generator, telle quelle ; sinon, en plus, ce que les cinq autres outils ont en commun.
    empilee : la marge de droite de la feuille quand la page passe dessous. deux=(fond, colonnes, rangée) : deux feuilles sur le fond sombre ; fond est le sélecteur qui le porte, à partir de @E.
    propre : les règles que l'outil ajoute, posées en dernier, où @E est aussi le panneau."""
    css = _ARCHIVES_FORM_CSS + (_ARCHIVES_FORM_OUTILS_CSS if outils else '')
    if empilee:
        css += _ARCHIVES_FORM_EMPILEE_CSS
    if deux:
        css += _ARCHIVES_FORM_DEUX_CSS.replace('@S', deux[0]).replace('@C', deux[1]).replace('@R', deux[2])
    css += propre
    return css.replace('@E', 'body[data-theme^="archives-"] ' + panneau)


_TOKENS_CSS = r"""/* L'ambre à l'action (charte v3) : cinq jetons, les mêmes dans les quatre thèmes, à côté de ceux des champs. --mp-action : l'action principale (Sauvegarder plein), l'onglet actif, l'état choisi, le focus,
   le triangle de repli ; --mp-on-action : le texte et l'icône posés sur l'action ; --mp-text, --mp-text-2 : le texte de l'interface (titres, boutons) et son texte secondaire (libellés, aides) ;
   --mp-line : le filet des boutons au trait et des « Ajouter », la bordure des champs du thème. Le reste de l'interface n'a plus d'ambre (voir build_charte_css). */
:where(:root), :where(body[data-theme="cw-nato"]), :where(body[data-theme="cw-soviet"]), :where(body[data-theme="modern-nato"]), :where(body[data-theme="modern-east"]) {
  --mp-action: #d0a046; --mp-on-action: #17140d; --mp-text: #e6dcc4; --mp-text-2: #b3a789; --mp-line: var(--khaki, #3a4a2e);
}
@@CARTES_TOKENS@@
"""

_CARTES_UI_CSS = r"""
/* ---- Salle des cartes : la barre, les panneaux, la barre d'onglets du bas, en couleurs, polices et matière (aucune structure ne bouge) ---- */
@media screen { body[data-theme^="cartes-"] { background: var(--c-fond) !important; } }       /* à l'écran seulement : l'impression garde son blanc */
/* l'ascenseur (voir la charte, plus haut) : la poignée prend le texte secondaire de la Salle des cartes (jour et nuit), à 75 % ; au survol, plein */
body[data-theme^="cartes-"] :is(.editor, .panel, .app, .preview-wrap, #fm-root, .hq-right, .hq-win-body, .ui-panel, .export-png-list, .kb-pick, .bnd-list, .fn-del, .rpmap-choices, .dr-sheet)::-webkit-scrollbar-thumb { background: color-mix(in srgb, var(--c-tx2) 75%, var(--c-fond)); }
body[data-theme^="cartes-"] :is(.editor, .panel, .app, .preview-wrap, #fm-root, .hq-right, .hq-win-body, .ui-panel, .export-png-list, .kb-pick, .bnd-list, .fn-del, .rpmap-choices, .dr-sheet)::-webkit-scrollbar-thumb:hover { background: var(--c-tx2); }
@supports not selector(::-webkit-scrollbar) { body[data-theme^="cartes-"] :is(.editor, .panel, .app, .preview-wrap, #fm-root, .hq-right, .hq-win-body, .ui-panel, .export-png-list, .kb-pick, .bnd-list, .fn-del, .rpmap-choices, .dr-sheet) { scrollbar-color: color-mix(in srgb, var(--c-tx2) 75%, var(--c-fond)) var(--olive-deep); } }
body[data-theme^="cartes-"] .toolbar { background: var(--c-surf) !important; border-bottom: 1px solid var(--c-filet) !important; box-shadow: none !important; }
body[data-theme^="cartes-"] .toolbar .tb-brand-main, body[data-theme^="cartes-"] .toolbar .tb-brand-short { color: var(--c-tx) !important; font-family: 'B612', sans-serif !important; font-weight: 700 !important; font-size: 16px !important; line-height: 1.1 !important; letter-spacing: 0 !important; text-transform: none !important; }
body[data-theme^="cartes-"] .toolbar .tb-brand-sub { color: var(--c-tx2) !important; font-family: 'B612', sans-serif !important; font-weight: 400 !important; font-size: 12px !important; line-height: 1.2 !important; letter-spacing: 0 !important; text-transform: none !important; }
body[data-theme^="cartes-"] .toolbar :is(.tb-btn, .mp-back-injected, .tbm-trigger, .tb-lang-btn) { color: var(--c-tx) !important; border-color: var(--c-filet) !important; background-color: transparent !important; border-radius: 4px !important; font-family: 'B612', sans-serif !important; text-transform: none !important; letter-spacing: 0 !important; }
body[data-theme^="cartes-"] .toolbar .tb-btn svg { color: var(--c-tx2) !important; }
body[data-theme^="cartes-"] .toolbar:not(.tb-st5) .tb-btn:not(#_) { padding-left: 8px; padding-right: 8px; }       /* B612 à 12 px : la marge des boutons rend les pixels, la barre se réduit à la même étape */
body[data-theme^="cartes-"] .toolbar :is(#btn-save, #btn-json-export) { background-color: var(--c-prim-bg) !important; color: var(--c-prim-fg) !important; border-color: var(--c-prim-bg) !important; font-weight: 700 !important; }
body[data-theme^="cartes-"] .toolbar :is(#btn-save, #btn-json-export) :is(svg, span, .mp-sv-word) { color: var(--c-prim-fg) !important; }
body[data-theme^="cartes-"] .toolbar .tb-classif { color: var(--c-rouge) !important; border-color: var(--c-rouge) !important; border-radius: 3px !important; font-family: 'B612 Mono', monospace !important; }
body[data-theme^="cartes-"] .toolbar .tb-sep { background: var(--c-filet) !important; opacity: 1 !important; }
body[data-theme^="cartes-"] :is(.ui-tabbar, .tab-bar) { background: var(--c-surf) !important; border-top: 1px solid var(--c-filet) !important; }
body[data-theme^="cartes-"] :is(.ui-tabbar, .tab-bar) > * { color: var(--c-tx2) !important; background: transparent !important; font-family: 'B612', sans-serif !important; text-transform: none !important; letter-spacing: 0 !important; }
body[data-theme^="cartes-"] :is(.ui-tabbar, .tab-bar) > :is(.current, .active, [aria-selected="true"]) { color: var(--c-tx) !important; box-shadow: inset 0 3px 0 var(--c-or) !important; background: transparent !important; }
:where(body[data-theme^="cartes-"]) :is(.ed-section, .fc-block, .pack-bar, .shape-row) { background-color: var(--c-surf); }      /* les cadres des panneaux : le fond de surface, au lieu du voile sombre des quatre thèmes (illisible sous le jour) */
:where(body[data-theme="cartes-jour"]) :is(.miz-btn, .ui-seg-btn) { background-color: transparent; }
:where(body[data-theme="cartes-jour"]) :is(.li, .nav-route, .rt-box, .lo-grp, .fc-flight, .fc-post, .fc-unit, .ed-img-zone, .ed-img-card) { background-color: rgba(20, 33, 61, .05); }
body[data-theme^="cartes-"] :is(.ui-fold-head, button.ed-head, summary.ed-head) { background-image: none; background-color: var(--c-surf2); }      /* l'entête de section : le fond de surface 2, au lieu du dégradé d'olive */
/* l'avertissement (C13, C13 bis) sous le jour : le texte prend une teinte plus sombre de la même couleur (#8a4503, 5,73 : 1 au plus bas sur --c-fond) ; une pastille, un trait ou un fond gardent --mp-warn */
body[data-theme="cartes-jour"] :is(.ui-avert, .rc-msg, .fc-msg, .fc-flag, .cmp-over, .cmp-oneof, .cmp-rule, .kb-s.warn, .pk-absent, .pk-stt.pk-why, .pk-why, .pk-chint.pk-why, .pk-rep .w, .cr-flag, .ed-field input.bad, .fc-ch input.bad, .tbm-opt.mn-danger:not(:hover, :focus-visible, .active), .mp-ml.warn > :is(.mp-ml-lbl, .mp-ml-right), .ed-coord.bad, .cr-tag.gone, .dr-tool.danger) { color: #8a4503 !important; }
/* les textes posés sur un fond écrit en dur (une voile sombre, une teinte) gardent, sous le jour, une couleur qui lit 4,5 : 1 sur lui : clair sur les voiles sombres, plus sombre sur les teintes claires */
body[data-theme="cartes-jour"] :is(.fallback, .eb-hint, .ed-img-zone .img-info) { color: var(--c-surf); }
body[data-theme="cartes-jour"].rp-mapfull-exp .eb-hint { color: var(--c-tx); }
body[data-theme="cartes-jour"] .logo-thumb-del { color: #ff7a6b; }
body[data-theme="cartes-jour"] .snap-unit-radio { color: var(--c-tx); }
body[data-theme="cartes-jour"] :is(.wing-restore-btn, .drop-zone.dragover) { color: #66490a; }
body[data-theme^="cartes-"] .ui-seg-btn[aria-pressed="true"] { background: var(--c-prim-bg); color: var(--c-prim-fg); border-color: var(--c-or); box-shadow: inset 0 -3px 0 var(--c-or); }
body[data-theme^="cartes-"] .mp-sv-line { background: var(--c-surf) !important; color: var(--c-tx2) !important; border-bottom: 1px solid var(--c-filet) !important; }
"""

_CHARTE_CSS = r"""
/* ---- la charte v3 : l'ambre à l'action, une police en moins, le nom de l'outil et son ▾ encadré ----
   Une feuille commune aux six outils (et au Field Manual pour la marque), posée EN DERNIER dans la feuille de chaque module : à poids égal, elle l'emporte sur les règles du module.
   Hors des documents (aperçu, pages, datacard, fiche, planches), l'ambre n'est plus une couleur d'usage : dans la barre, les panneaux, les fenêtres, les listes et les onglets, --amber vaut le texte
   de l'interface, et les règles du module qui s'en servent (libellés de titre, bordures, valeurs) s'en trouvent calmées d'un coup ; les états choisis, eux, reprennent l'ambre d'action (--mp-action).
   Ce que l'ambre garde : Sauvegarder (plein), l'onglet actif, l'état choisi (segment, case outil, rangée, liste), le focus, le triangle de repli ; restent comme ils sont les avertissements,
   le toast, les puces d'état et les marques posées sur un objet du document. Les polices : Special Elite sort de l'interface (elle reste aux documents), Stardos Stencil n'y garde que les textes de 22 px et plus. */
.toolbar, .ui-tabbar, .tab-bar, .ui-modal, .tbm-panel, .mp-sv-line, .mp-ml, .editor, .panel, .rt-modal, .fmnav-panel, .zm-bar {
  --amber: var(--mp-text); --f-stencil: var(--f-ui); --f-typewriter: var(--f-ui); font-family: var(--f-ui);
}
:is(.on, .active, .sel, .current, [aria-pressed="true"], [aria-checked="true"], [aria-selected="true"], [aria-expanded="true"]) :where(*) { --amber: var(--mp-text); }       /* ce que contient un état choisi (la carte d'une unité, une rangée) garde le texte de l'interface */
:is(.on, .active, .sel, .current, [aria-pressed="true"], [aria-checked="true"], [aria-selected="true"], [aria-expanded="true"]):not(summary, .ui-fold-head, .tb-brand, .tb-more-btn, .ui-modal, .ui-panel, .toolbar) { --amber: var(--mp-action); }
.toast { --f-stencil: var(--f-ui); --f-typewriter: var(--f-ui); font-family: var(--f-ui); }

/* ---- l'ascenseur : le même dans tous les outils ----
   Les zones qui défilent (le panneau de gauche de chaque outil, l'aperçu, la page du manuel, les fenêtres et leurs listes) ont toutes le même ascenseur : 10 px, piste --olive-deep, poignée --khaki (--khaki-light au survol), un liseré de la couleur de la piste
   qui la fait paraître plus fine. Les variables suivent le thème (Salle des cartes : ses couleurs, plus bas). Les listes déroulantes des menus (tbm-panel, sommaire du manuel) gardent leur ascenseur fin, posé par leur propre règle. Firefox, qui ne connaît pas ::-webkit-scrollbar, prend
   les couleurs par scrollbar-color. */
body[data-theme="cw-soviet"] { --sb-thumb: #6f8259; --sb-thumb-h: #869b6a; }                /* le kaki de ces deux thèmes ne ressort pas de la piste (1,8 et 2,2 : 3 exigé) : leur curseur est plus clair */
body[data-theme="modern-east"] { --sb-thumb: #7a8660; --sb-thumb-h: #8e9b72; }
@media (pointer: fine) {
:is(.editor, .panel, .app, .preview-wrap, #fm-root, .hq-right, .hq-win-body, .ui-panel, .export-png-list, .kb-pick, .bnd-list, .fn-del, .rpmap-choices, .dr-sheet)::-webkit-scrollbar { width: 10px; height: 10px; }
:is(.editor, .panel, .app, .preview-wrap, #fm-root, .hq-right, .hq-win-body, .ui-panel, .export-png-list, .kb-pick, .bnd-list, .fn-del, .rpmap-choices, .dr-sheet)::-webkit-scrollbar-track { background: var(--olive-deep); }
:is(.editor, .panel, .app, .preview-wrap, #fm-root, .hq-right, .hq-win-body, .ui-panel, .export-png-list, .kb-pick, .bnd-list, .fn-del, .rpmap-choices, .dr-sheet)::-webkit-scrollbar-thumb { background: var(--sb-thumb, var(--khaki)); border: 2px solid var(--olive-deep); }
:is(.editor, .panel, .app, .preview-wrap, #fm-root, .hq-right, .hq-win-body, .ui-panel, .export-png-list, .kb-pick, .bnd-list, .fn-del, .rpmap-choices, .dr-sheet)::-webkit-scrollbar-thumb:hover { background: var(--sb-thumb-h, var(--khaki-light)); }
:is(.editor, .panel, .app, .preview-wrap, #fm-root, .hq-right, .hq-win-body, .ui-panel, .export-png-list, .kb-pick, .bnd-list, .fn-del, .rpmap-choices, .dr-sheet)::-webkit-scrollbar-corner { background: var(--olive-deep); }
}
@media (pointer: coarse) { :is(.editor, .panel, .app, .preview-wrap, #fm-root, .hq-right, .hq-win-body, .ui-panel, .export-png-list, .kb-pick, .bnd-list, .fn-del, .rpmap-choices, .dr-sheet) { scrollbar-color: var(--sb-thumb, var(--khaki)) var(--olive-deep); } }       /* au toucher, l'ascenseur est celui du système, en surimpression : la couleur seule */
@supports not selector(::-webkit-scrollbar) { :is(.editor, .panel, .app, .preview-wrap, #fm-root, .hq-right, .hq-win-body, .ui-panel, .export-png-list, .kb-pick, .bnd-list, .fn-del, .rpmap-choices, .dr-sheet) { scrollbar-width: auto; scrollbar-color: var(--sb-thumb, var(--khaki)) var(--olive-deep); } }

/* ---- la barre ---- */
body .toolbar .tb-btn, body .toolbar .mp-back-injected, body .toolbar .tb-lang-btn, body .toolbar .tbm-trigger.tb-select, body .toolbar .tbm-trigger.tb-sel {
  color: var(--mp-text); border-color: var(--mp-line); background-color: transparent;
}
body .toolbar .tb-btn svg { color: var(--mp-text-2); }
body .toolbar .tb-btn:hover, body .toolbar .tb-btn:focus-visible, body .toolbar .tbm-trigger:hover, body .toolbar .tbm-trigger:focus-visible { background-color: var(--olive); border-color: var(--mp-text-2); color: var(--mp-text); }
body .toolbar .tb-btn:focus-visible, body .toolbar .tbm-trigger:focus-visible { border-color: var(--mp-action); }
body .toolbar .tb-btn[aria-expanded="true"], body .toolbar .tbm-trigger-open { border-color: var(--mp-action) !important; }
body .toolbar :is(#btn-save, #btn-json-export) { background-color: var(--mp-action); border-color: var(--mp-action); color: var(--mp-on-action); }
body .toolbar :is(#btn-save, #btn-json-export):hover:not(:disabled), body .toolbar :is(#btn-save, #btn-json-export):focus-visible:not(:disabled) { background-color: color-mix(in srgb, var(--mp-action) 86%, #fff); border-color: var(--mp-action); color: var(--mp-on-action); }
body .toolbar :is(#btn-save, #btn-json-export) :is(svg, span, .mp-sv-word) { color: var(--mp-on-action); }
body .toolbar .tb-btn.danger { color: var(--mp-text); }
body .toolbar .tb-btn.danger:hover { background-color: var(--rust); border-color: var(--red-faded); color: var(--paper-light); }
.toolbar .tb-sep { background: var(--mp-line); }
/* l'état de sauvegarde : sur le plein de l'action de Sauvegarder, au texte de l'action */
body .toolbar :is(#btn-save, #btn-json-export) .mp-sv-word { color: var(--mp-on-action); }
/* la marque : le nom de l'outil en Oswald, crème ; son sous-titre au texte secondaire ; le « ▾ » en case */
body .toolbar .tb-brand-main { font-family: var(--f-ui); font-weight: 500; font-size: 16px; letter-spacing: .06em; color: var(--mp-text); }
body .toolbar .tb-brand-short { font-family: var(--f-ui); font-weight: 500; font-size: 16px; letter-spacing: 3px; text-transform: none; color: var(--mp-text); margin-right: -3px; }       /* le sigle (B·G…) : l'espacement des lettres de la base ; celui qui suit son dernier signe est rendu à la case ▾ */
body .toolbar .tb-brand-sub { color: var(--mp-text-2); }
body .toolbar .tb-brand.tb-switch { padding-right: 32px; margin-right: 0; }
body .toolbar .tb-brand.tb-switch::after {
  right: 0; width: 24px; height: 24px; box-sizing: border-box; border: 1px solid var(--mp-line); border-radius: 3px; display: flex; align-items: center; justify-content: center;
  font-size: 12px; font-weight: 500; color: var(--mp-text);
}
body .toolbar .tb-brand.tb-switch:hover::after, body .toolbar .tb-brand.tb-switch[aria-expanded="true"]::after { border-color: var(--mp-action); color: var(--mp-action); }
body .toolbar .tb-brand.tb-switch:focus-visible { outline-color: var(--mp-action); }
/* à l'étape 9, la dernière, la marque se serre : la case ▾ à 1 px de l'espacement du sigle (qui garde sa taille), et les boutons à chevron reprennent leurs marges d'icône (les 44 px de cible restent) */
body .toolbar.tb-st9 .tb-brand.tb-switch .tb-brand-short { margin-right: 0; }       /* la marge négative du sigle ferait mordre l'espacement des lettres sur la case */
body .toolbar.tb-st9 .tb-brand.tb-switch { padding-right: 25px; }
body .toolbar.tb-st9 .tb-btn:has(.dsp-chev):not(#_) { padding-left: 4px; padding-right: 4px; }
body .toolbar .mp-back-injected { font-family: var(--f-ui); font-weight: 500; letter-spacing: .06em; text-transform: uppercase; }
.toolbar .tb-classif { font-family: var(--f-ui); }

/* ---- les titres et les libellés ---- */
/* le titre de section de premier niveau (BG, DG, RS : summary de .ed-section ; RP : button.ed-head ; FC : summary.fc-bh) : un seul style, sur le titre lui-même, quel que soit l'élément qui porte son texte
   (un <span>, le premier ou le second, ou un texte direct) : Oswald 500, 15 px, espacement .06em, capitales par la feuille ; le résumé et le compte qui le suivent gardent leur casse et leur style */
body :is(.ed-section > summary.ui-fold-head, button.ed-head.ui-fold-head, summary.fc-bh) { font-family: var(--f-ui); font-weight: 500; font-size: 16px; letter-spacing: .06em; text-transform: uppercase; color: var(--mp-text); }
body :is(.ed-section > summary.ui-fold-head, button.ed-head.ui-fold-head, summary.fc-bh) > :is(.ui-sum, small, .fc-count, .fc-sum) { text-transform: none; }
.ui-fold-head { font-family: var(--f-ui); font-weight: 500; font-size: 16px; letter-spacing: .06em; color: var(--mp-text); }
.ui-fold-head::before { border-left-color: var(--mp-action); }
:is(.ui-lbl, .ed-field label, .fc-set .ed-field label, .fc-ch label, label.lbl, div.lbl, .lbl, .ed-label, .logo-mode-label) { font-family: var(--f-ui); font-weight: 500; font-size: 13px; letter-spacing: .02em; text-transform: none; color: var(--mp-text-2); }
:is(.ed-field label, .lbl, .ed-label)::before { display: none; }
/* les champs : le filet du thème, sans liseré d'ambre à gauche ; l'ambre d'action au focus, bordure et ombre (le focus visible ne recule pas) */
body :is(input, textarea, select, .tbm-field, .in, .ui-in):not([type="checkbox"], [type="radio"], [type="range"], [type="file"], [type="color"], [type="button"], [type="submit"]):not(.leaflet-container *) { border-left: 1px solid var(--mp-line); }
body :is(input, textarea, select, .tbm-field, .in, .ui-in):not([type="checkbox"], [type="radio"], [type="range"], [type="file"], [type="color"], [type="button"], [type="submit"]):focus { border-color: var(--mp-action); box-shadow: 0 0 0 1px var(--mp-action); }

/* ---- les boutons « Ajouter » : un filet pointillé neutre, le texte crème ---- */
body .ed-btn-add, body .btn-add-row, body :is(#btn-add-arrow, #btn-add-bracket, #btn-add-ellipse, #btn-add-poly, #btn-add-rect, #btn-add-cartouche) { border-color: var(--mp-line); color: var(--mp-text); }

/* ---- la barre d'onglets du bas ---- */
.ui-tabbar > [role="tab"], .tab-bar .tab-btn { font-family: var(--f-ui); }

/* ---- les fenêtres ---- */
.ui-panel > h2, .ui-title { font-family: var(--f-ui); font-weight: 500; font-size: 18px; letter-spacing: .06em; text-transform: uppercase; color: var(--mp-text); }
.ui-btn.primary { border-color: var(--mp-action); color: var(--mp-action); }
@@CARTES_UI@@
"""


def build_bar_css():
    """La part « séquence » de la feuille (classes tb-st1 à tb-st7) : celle de la feuille du bloc, et celle du Field Manual, qui n'a pas le bloc."""
    return _BAR_CSS


def build_bar_js():
    """La part « séquence » du script (UISTEPS, uiBarStep, uiBarFit, uiBarFitInit et leur démarrage) : celle du script du bloc, et celle du Field Manual."""
    return _BAR_JS


def build_block():
    """Le script du bloc, délimité par ses deux commentaires, terminé par un saut de ligne."""
    return BLOCK_BEGIN + _JS.replace('@@BAR_JS@@\n', _BAR_JS) + BLOCK_END + '\n'


def build_css():
    """La feuille du bloc, délimitée par ses deux commentaires, terminée par un saut de ligne."""
    return CSS_BEGIN + _CSS.replace('@@BAR_CSS@@\n', _BAR_CSS).replace('@@TOKENS_CSS@@\n', build_tokens_css()) + CSS_END + '\n'


def build_tokens_css():
    """Les jetons de la charte v3 (--mp-action, --mp-on-action, --mp-text, --mp-text-2, --mp-line) : ceux de la feuille du bloc, pour le Field Manual, qui n'a pas la feuille."""
    return _TOKENS_CSS.replace('@@CARTES_TOKENS@@\n', cartes_tokens_css() + archives_tokens_css())


def build_charte_css():
    """La feuille de la charte v3 (l'ambre à l'action, une police en moins, la marque et son ▾ encadré), délimitée, terminée par un saut de ligne : posée en dernier dans la feuille de chaque module."""
    return CHARTE_BEGIN + _CHARTE_CSS.replace('@@CARTES_UI@@\n', _CARTES_UI_CSS + archives_de(_CARTES_UI_CSS) + _ARCHIVES_UI_PLUS) + CHARTE_END + '\n'


def build_tbm_css():
    """La feuille des listes au thème de l'interface, délimitée, terminée par un saut de ligne."""
    return TBM_CSS_BEGIN + _TBM_CSS + TBM_CSS_END + '\n'


def build_tbm_block():
    """Le script des listes au thème de l'interface (tbm*), délimité, terminé par un saut de ligne."""
    return TBM_BEGIN + _TBM_JS + TBM_END + '\n'


def fingerprint():
    """L'empreinte du bloc (feuille, script, puis les listes : feuille et script) : sha256, 16 premiers caractères."""
    return hashlib.sha256((build_css() + build_charte_css() + build_block() + build_tbm_css() + build_tbm_block()).encode('utf-8')).hexdigest()[:16]


def verify(html):
    """Garde-fou de build : le bloc (feuille et script) est dans le livrable, tel quel ; imprime l'empreinte."""
    if build_css() not in html or build_block() not in html:
        raise SystemExit("[ERREUR] bloc d'interface commun absent du livrable ou modifié")
    if html.count(build_charte_css()) != 1 or not html.rstrip().endswith('</html>') or html.rfind(build_charte_css()) < html.rfind(build_css()):
        raise SystemExit("[ERREUR] la feuille de la charte (build_charte_css) manque au livrable, n'y est pas en un seul exemplaire, ou ne vient pas après la feuille commune")
    if build_tbm_css() not in html or build_tbm_block() not in html:
        raise SystemExit("[ERREUR] listes au thème de l'interface (tbm*) absentes du livrable ou modifiées")
    if html.count('function tbmOpen(') != 1 or html.count('const TBM = ') != 1 or html.count('position: fixed; z-index: 10500; min-width: 180px') != 1:
        raise SystemExit("[ERREUR] les listes au thème de l'interface (tbm*) ne sont pas en un seul exemplaire dans le livrable")
    if '@@TBM_' in html:
        raise SystemExit("[ERREUR] un emplacement des listes (@@TBM_…) est resté dans le livrable")
    print("[OK] bloc d'interface commun inséré tel quel, empreinte %s" % fingerprint())


def verify_bar(html):
    """Garde-fou de build : l'ordre de la barre est celui du HTML, le même à toutes les largeurs (retour, sigle, boutons de fichier .tb-file,
    séparateur .tb-files-end, puis le reste) ; plus aucun déplacement selon la largeur."""
    import re
    m = re.search(r'<header class="toolbar".*?</header>', html, re.S)
    if not m:
        raise SystemExit("[ERREUR] barre introuvable dans le livrable")
    bar = m.group(0)
    tags = re.findall(r'<(button|select)\b([^>]*)>|<(?:div|span) class="([^"]*\btb-files-end\b[^"]*)"', bar)
    seq = []
    for tag, attrs, sep in tags:
        if sep:
            seq.append('|')
        elif tag == 'button':
            c = re.search(r'class="([^"]*)"', attrs)
            seq.append('F' if c and 'tb-file' in c.group(1).split() else 'B')
        else:
            seq.append('S')
    s = ''.join(seq)
    if not re.match(r'^F+\|', s):
        raise SystemExit("[ERREUR] barre : les boutons de fichier ne sont pas en tête, suivis du séparateur (%s)" % s)
    if 'F' in s[s.index('|'):]:
        raise SystemExit("[ERREUR] barre : un bouton de fichier après le séparateur (%s)" % s)
    for old_name in ('uiBarPlace', '_uiMark'):
        if old_name in html:
            raise SystemExit("[ERREUR] barre : le déplacement selon la largeur (%s) est encore dans le livrable" % old_name)
    print("[OK] barre : fichiers d'abord, séparateur, puis le reste, dans le HTML (%s)" % s)


if __name__ == '__main__':
    print(f"[OK] bloc d'interface : script {len(build_block())} caractères, feuille {len(build_css())}, listes {len(build_tbm_block())} + {len(build_tbm_css())}, empreinte {fingerprint()}")
