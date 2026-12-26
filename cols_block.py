#!/usr/bin/env python3
"""Bloc « COLONNES » : la poignée entre la saisie et l'aperçu (ou la carte), écrite une fois et injectée telle quelle dans les trois outils qui ont
une saisie à gauche et un aperçu à droite (Briefing Generator, Datacard Generator, Route Planner).

Deux textes, identiques à l'octet dans les trois dist/ :
  build_css()   — la feuille : la grille à trois colonnes (la saisie, la poignée de 12 px, l'aperçu) et le dessin de la poignée, à partir de 1 024 px seulement
  build_block() — le script : colsInit({ app, left, right, key, def, onWidth })

Le bloc ne dépend que des variables de thème communes (--olive-deep, --olive-dark, --amber, --amber-dark, --khaki, --khaki-light) et de t() de l'outil (clé ui.split).

colsInit({ app, left, right, key, def, onWidth }) :
  app      le conteneur en grille (.app) ; left la zone de saisie (#editor, #panel) ; right l'aperçu ou la carte (#preview-wrap, .mapwrap)
  key      la clé de localStorage (bg_cols_v1, dg_cols_v1, rp_cols_v1) : la largeur voulue de la saisie, en pixels entiers ; préférence d'affichage, hors du fichier de travail
  def      la largeur d'aujourd'hui (460, 460, 440) : la plus étroite que la saisie prenne, et celle du double-clic
  onWidth  onWidth(largeur, changé) : appelée après chaque changement de la largeur affichée (à partir de 1 024 px seulement), et au premier passage visible après que l'outil a été caché par le shell
           (changé = faux : la largeur n'a pas bougé, l'outil revient d'une absence, ce qui laisse à un aperçu rendu pendant ce temps de se remettre à l'échelle)
Bornes : la saisie va de def à (largeur de app − 12 − 480). Glisser : la largeur suit en direct, elle est écrite au lâcher. Clavier (poignée focalisée) : ← et → de 40 px, Début = def,
Fin = la borne haute, chaque touche écrit. Double-clic : def, la clé est retirée. Un glissé annulé (pointercancel, capture perdue, fenêtre qui perd le focus) n'écrit rien et rend la largeur d'avant. Tout autre changement (fenêtre redimensionnée, rotation, outil caché) ne fait que borner l'affichage : rien n'est écrit.
Sous 1 024 px la poignée n'existe pas (display: none) et aucune règle de la disposition ne change.

Usage (par les builds) : from cols_block import build_block, build_css, verify
"""
import hashlib

BLOCK_BEGIN = '/* ===== COLONNES REDIMENSIONNABLES (colsInit) ===== */'
BLOCK_END = '/* ===== FIN DES COLONNES REDIMENSIONNABLES ===== */'
CSS_BEGIN = '/* ===== COLONNES REDIMENSIONNABLES : feuille ===== */'
CSS_END = '/* ===== FIN DE LA FEUILLE DES COLONNES REDIMENSIONNABLES ===== */'

_CSS = r"""
/* la poignée entre la saisie et l'aperçu (cols_block.py) : à partir de 1 024 px seulement ; en dessous elle n'existe pas, et aucune règle de la disposition ne change.
   La largeur de la saisie passe par --cols-l, posée sur .app par colsInit (toujours, avec la classe ui-cols : la grille d'avant reste celle de l'outil tant que colsInit n'a pas tourné) */
.ui-vsplit { display: none; }
@media (min-width: 1024px) {
  .app.ui-cols { grid-template-columns: var(--cols-l) 12px minmax(0, 1fr); }
  .app.ui-cols > .ui-cols-l { grid-column: 1; grid-row: 1; }
  .app.ui-cols > .ui-cols-r { grid-column: 3; grid-row: 1; }
  .ui-vsplit { grid-column: 2; grid-row: 1; display: flex; align-items: center; justify-content: center; position: relative; z-index: 5;
    background: var(--olive-deep); border-left: 2px solid var(--amber-dark); border-right: 1px solid var(--khaki);
    cursor: col-resize; touch-action: none; user-select: none; -webkit-user-select: none; }
  .ui-vsplit .grip { width: 10px; height: 64px; box-sizing: border-box; border-left: 2px solid var(--khaki-light); border-right: 2px solid var(--khaki-light); position: relative; }
  .ui-vsplit .grip::after { content: ''; position: absolute; top: 0; bottom: 0; left: 2px; border-left: 2px solid var(--khaki-light); }
  .ui-vsplit:hover, .ui-vsplit.on { background: var(--olive-dark); }
  .ui-vsplit:hover .grip, .ui-vsplit:hover .grip::after, .ui-vsplit.on .grip, .ui-vsplit.on .grip::after { border-color: var(--amber); }
  .ui-vsplit:focus-visible { outline: 2px solid var(--amber); outline-offset: -2px; }
}
@media (pointer: coarse) and (min-width: 1024px) { .ui-vsplit::before { content: ''; position: absolute; left: 50%; margin-left: -22px; width: 44px; top: 50%; height: 132px; margin-top: -66px; } }       /* au doigt : 44 px de large autour de la poignée seulement */
"""

_JS = r"""
/* La poignée entre la saisie (left) et l'aperçu ou la carte (right) de .app, à partir de 1 024 px : voir l'en-tête de cols_block.py.
   La largeur voulue (C.want) est celle de la mémoire ; la largeur affichée (C.shown) est la voulue bornée entre def et (largeur de .app − 12 − 480). */
const COLS_MQ = '(min-width: 1024px)', COLS_GRIP = 12, COLS_MIN_RIGHT = 480, COLS_STEP = 40, COLS_DBL_MS = 350;

/* La mémoire : un entier positif en texte décimal ; autre chose, la clé est retirée et def vaut */
function colsRead(key) {
  try {
    const raw = localStorage.getItem(key);
    if (raw === null) return null;
    if (/^\d+$/.test(raw) && Number(raw) > 0) return Number(raw);
    localStorage.removeItem(key);
  } catch (e) { /* stockage indisponible */ }
  return null;
}
function colsWrite(key, px) { try { localStorage.setItem(key, String(Math.round(px))); } catch (e) { /* stockage indisponible */ } }
function colsForget(key) { try { localStorage.removeItem(key); } catch (e) { /* stockage indisponible */ } }

/* La largeur de .app et les bornes de la saisie ; une largeur à 0 : l'outil est caché par le shell, rien ne change */
function colsLimits(C) {
  const W = C.app.getBoundingClientRect().width;
  return { W: W, lo: C.def, hi: Math.max(C.def, Math.floor(W - COLS_GRIP - COLS_MIN_RIGHT)) };
}
function colsClamp(L, w) { return Math.round(Math.max(L.lo, Math.min(L.hi, w))); }

/* Pose la largeur affichée (la voulue bornée, ou celle du glissé en cours) : la variable de la grille, les aria-value*, puis onWidth si la largeur affichée a changé à partir de 1 024 px
   (ou si l'outil était caché au passage d'avant). N'écrit rien. */
function colsApply(C) {
  const L = colsLimits(C);
  if (!(L.W > 0)) { C.hidden = true; return; }      /* l'outil est caché par le shell : on le note, le premier passage visible rappelle onWidth même si la largeur n'a pas changé (un aperçu rendu pendant l'absence) */
  const wide = C.mq.matches, w = colsClamp(L, C.drag ? C.drag.want : C.want), was = C.shown, wasWide = C.wide, wasHidden = C.hidden;
  C.shown = w; C.wide = wide; C.hidden = false;
  C.app.style.setProperty('--cols-l', w + 'px');
  C.h.setAttribute('aria-valuemin', String(L.lo));
  C.h.setAttribute('aria-valuemax', String(L.hi));
  C.h.setAttribute('aria-valuenow', String(w));
  const changed = w !== was || !wasWide;
  if (wide && (changed || wasHidden) && C.onWidth) C.onWidth(w, changed);      /* changed = faux : la largeur est celle d'avant, l'outil revient seulement d'une absence */
}

/* Le double-clic : la largeur d'origine, la clé retirée */
function colsReset(C) {
  C.want = C.def;
  colsForget(C.key);
  colsApply(C);
}

function colsInit(o) {
  const app = o && o.app, left = o && o.left, right = o && o.right;
  if (!app || !left || !right || !window.matchMedia) return null;
  const h = document.createElement('div');
  h.className = 'ui-vsplit';
  h.setAttribute('role', 'separator');
  h.setAttribute('aria-orientation', 'vertical');
  h.tabIndex = 0;
  h.setAttribute('data-i18n-title', 'ui.split');
  h.setAttribute('data-i18n-aria-label', 'ui.split');
  h.title = t('ui.split');
  h.setAttribute('aria-label', t('ui.split'));
  h.innerHTML = '<span class="grip"></span>';
  const C = { app: app, left: left, right: right, h: h, key: o.key, def: o.def, onWidth: o.onWidth, mq: window.matchMedia(COLS_MQ),
    want: colsRead(o.key) || o.def, shown: -1, wide: false, hidden: false, drag: null, raf: 0, last: 0 };
  /* la poignée se met avant celle des deux zones qui vient la dernière dans le document : l'ordre de tabulation va de la zone de gauche à la poignée, puis à celle de droite */
  app.insertBefore(h, (left.compareDocumentPosition(right) & Node.DOCUMENT_POSITION_FOLLOWING) ? right : left);
  app.style.setProperty('--cols-l', C.def + 'px');
  app.classList.add('ui-cols');
  left.classList.add('ui-cols-l');
  right.classList.add('ui-cols-r');

  h.addEventListener('pointerdown', e => {
    if (e.pointerType === 'mouse' && e.button !== 0) return;
    if (!(colsLimits(C).W > 0)) return;
    C.drag = { id: e.pointerId, x0: e.clientX, w0: C.shown, want: C.shown, moved: false };
    try { h.setPointerCapture(e.pointerId); } catch (x) { /* ignore */ }
    h.classList.add('on');
  });
  h.addEventListener('pointermove', e => {
    const d = C.drag;
    if (!d || e.pointerId !== d.id) return;
    const dx = e.clientX - d.x0;
    if (!d.moved && Math.abs(dx) < 3) return;
    d.moved = true;
    d.want = d.w0 + dx;
    if (!C.raf) C.raf = requestAnimationFrame(() => { C.raf = 0; if (C.drag) colsApply(C); });      /* au plus une fois par image */
  });
  const up = e => {      /* pointerup seulement : le lâcher écrit */
    const d = C.drag;
    if (!d || e.pointerId !== d.id) return;
    if (C.raf) { cancelAnimationFrame(C.raf); C.raf = 0; }
    C.drag = null;
    h.classList.remove('on');
    try { h.releasePointerCapture(e.pointerId); } catch (x) { /* ignore */ }
    if (d.moved) {      /* le lâcher : la largeur est gardée et écrite, une fois */
      C.want = colsClamp(colsLimits(C), d.want);
      colsWrite(C.key, C.want);
      colsApply(C);
      C.last = 0;
      return;
    }
    const now = performance.now();
    if (C.last && now - C.last <= COLS_DBL_MS) { C.last = 0; colsReset(C); }      /* deux touchers sans glisser */
    else C.last = now;
  };
  /* Un glissé annulé (pointercancel, capture perdue sans pointerup avant, fenêtre qui perd le focus) : rien n'est écrit, la largeur affichée revient à la voulue, la poignée est lâchée */
  const cancel = e => {
    const d = C.drag;
    if (!d || (e && e.pointerId !== undefined && e.pointerId !== d.id)) return;
    if (C.raf) { cancelAnimationFrame(C.raf); C.raf = 0; }
    C.drag = null;
    C.last = 0;
    h.classList.remove('on');
    try { h.releasePointerCapture(d.id); } catch (x) { /* ignore */ }
    colsApply(C);
  };
  h.addEventListener('pointerup', up);
  h.addEventListener('pointercancel', cancel);
  h.addEventListener('lostpointercapture', cancel);
  window.addEventListener('blur', () => cancel());
  h.addEventListener('dblclick', () => colsReset(C));
  h.addEventListener('keydown', e => {
    if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    const L = colsLimits(C), cur = C.shown >= 0 ? C.shown : C.want;
    let w;
    if (e.key === 'ArrowLeft') w = cur - COLS_STEP;
    else if (e.key === 'ArrowRight') w = cur + COLS_STEP;
    else if (e.key === 'Home') w = L.lo;
    else if (e.key === 'End') w = L.hi;
    else return;
    e.preventDefault();
    e.stopPropagation();
    if (!(L.W > 0)) return;
    C.want = colsClamp(L, w);
    colsWrite(C.key, C.want);
    colsApply(C);
  });
  /* Tout autre changement (fenêtre redimensionnée, rotation, outil caché puis montré par le shell, passage de 1 024 px) ne fait que borner l'affichage : rien n'est écrit */
  const again = () => colsApply(C);
  if (C.mq.addEventListener) C.mq.addEventListener('change', again); else if (C.mq.addListener) C.mq.addListener(again);
  window.addEventListener('resize', again);
  if (window.ResizeObserver) new ResizeObserver(again).observe(app);
  colsApply(C);
  return C;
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
        raise SystemExit("[ERREUR] bloc des colonnes redimensionnables absent du livrable ou modifié")
    if html.count('function colsInit(') != 1 or html.count(BLOCK_BEGIN) != 1 or html.count(CSS_BEGIN) != 1:
        raise SystemExit("[ERREUR] le bloc des colonnes redimensionnables n'est pas en un seul exemplaire dans le livrable")
    if '@@COLS_' in html:
        raise SystemExit("[ERREUR] un emplacement des colonnes (@@COLS_…) est resté dans le livrable")
    print("[OK] bloc des colonnes redimensionnables inséré tel quel, empreinte %s" % fingerprint())


if __name__ == '__main__':
    print(f"[OK] bloc des colonnes : script {len(build_block())} caractères, feuille {len(build_css())}, empreinte {fingerprint()}")
