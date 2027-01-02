#!/usr/bin/env python3
"""Bloc « ZOOM DE L'APERÇU » : le plein écran de l'aperçu au téléphone (sous 720 px), écrit une fois et injecté tel quel dans le Briefing Generator et le Datacard Generator.

Deux textes, identiques à l'octet dans les deux dist/ :
  build_block() — le script : les textes (fr/en), ajoutés au dictionnaire I18N de l'outil, le niveau de zoom, l'endroit regardé, la barre du bas, les deux doigts et les deux touchers
  build_css()   — la feuille : la barre du bas, et ce qui lui cède la place
  verify(html)  — le garde-fou de build

La règle : en plein écran, sous 720 px, la page s'ouvre à la taille d'ouverture de l'outil, en haut à gauche de la page regardée, et se fait glisser ; le zoom va de « page entière » (la largeur de l'aperçu)
à 1,5. Le niveau voulu se garde, seule l'échelle posée se borne ; « page entière » choisie le reste jusqu'au prochain zoom. À partir de 720 px, et hors plein écran, le bloc ne change rien : azScale rend null, la règle de l'outil vaut. Rien n'est écrit.

Ce que l'outil apporte :
  azInit({ wrap, pages, pageW, open, full, apply, moved, exit, exitKey, icon, btn })
    wrap     la zone défilante de l'aperçu ; pages : le sélecteur d'une page dans wrap ; pageW : sa largeur à l'échelle 1 ; open : la taille d'ouverture
    full     () => le plein écran est-il ouvert ; apply : applyPreviewScale, la seule fonction qui pose l'échelle ; moved : () => reposer les repères de la saisie
    exit     () => quitter le plein écran ; exitKey, icon : le nom et l'icône du bouton de l'outil, repris par la sortie de la barre ; btn : ce bouton, posé sur la page (le focus passe de lui à la sortie, et retour)
  azScale(largeur utile)  appelée par applyPreviewScale AVANT de poser l'échelle : le niveau à poser, ou null
  azPlaced()              appelée par applyPreviewScale, l'échelle posée : rend l'endroit, met la barre à jour
  azKeep()                appelée AVANT de remplacer les pages : retient l'endroit
  azOn()                  le zoom est-il en service ; azBarHas(el) : el est-il dans la barre (un toucher sur la barre ne désélectionne rien)
Ce que le bloc attend de la page : const I18N = { fr, en } avant lui, t() et CURRENT_LANG.

Usage (par les builds) : from apercu_zoom_block import build_block, build_css, verify
"""

BLOCK_BEGIN = "/* ===== ZOOM DE L'APERÇU ===== */"
BLOCK_END = "/* ===== FIN DU ZOOM DE L'APERÇU ===== */"
CSS_BEGIN = "/* ===== ZOOM DE L'APERÇU : feuille ===== */"
CSS_END = "/* ===== FIN DE LA FEUILLE DU ZOOM DE L'APERÇU ===== */"

_CSS = r"""
/* le plein écran de l'aperçu au téléphone (apercu_zoom_block.py) : la barre du bas ; l'aperçu s'arrête au-dessus d'elle, le bouton posé sur la page cède la place ;
   touch-action : le doigt fait glisser, le navigateur ne zoome pas la page de l'outil */
.az-bar { display: none; }
@media screen and (max-width: 719.98px) {
  body.az-on { touch-action: pan-x pan-y; }
  body.az-on .app { bottom: calc(62px + env(safe-area-inset-bottom, 0px)); }
  body.az-on :is(.bg-full-btn, .dg-full-btn) { display: none; }
  body.az-on .toast { bottom: calc(74px + env(safe-area-inset-bottom, 0px)); }
  body.az-on .az-bar { display: flex; position: fixed; left: 0; right: 0; bottom: 0; z-index: 999; box-sizing: border-box; height: calc(62px + env(safe-area-inset-bottom, 0px));
    padding: 8px 8px calc(8px + env(safe-area-inset-bottom, 0px)); gap: 8px; align-items: center; background: var(--olive-dark); border-top: 2px solid var(--amber-dark); }
  .az-btn { flex: none; display: flex; align-items: center; justify-content: center; box-sizing: border-box; min-width: 44px; height: 44px; margin: 0; padding: 0 12px;
    background: transparent; color: var(--mp-text); border: 1px solid var(--mp-line); border-radius: 2px; font: 700 14px/1 var(--f-ui); letter-spacing: 1px; text-transform: uppercase; white-space: nowrap; cursor: pointer; }
  .az-btn:disabled { opacity: .4; cursor: default; }
  .az-btn:focus-visible { outline: 2px solid var(--mp-action); outline-offset: 2px; }
  .az-lvl { flex: 1 1 0; min-width: 0; color: var(--mp-text-2); font: 400 14px/1 var(--f-mono); white-space: nowrap; }
  .az-exit { width: 44px; padding: 0; background: var(--mp-action); border-color: var(--mp-action); color: var(--mp-on-action); }
  .az-exit svg { display: block; width: 18px; height: 18px; }
  body[data-theme^="archives-"] .az-btn { border-radius: 0; }
}
@media print { .az-bar { display: none !important; } }
"""

_JS = r"""
/* Le plein écran de l'aperçu au téléphone : voir l'en-tête de apercu_zoom_block.py */
const AZ_TEXTS = {
  fr: { 'az.in': 'Agrandir', 'az.out': 'Réduire', 'az.fit': 'Page entière', 'az.bar': 'Zoom de la page' },
  en: { 'az.in': 'Zoom in', 'az.out': 'Zoom out', 'az.fit': 'Whole page', 'az.bar': 'Page zoom' }
};
Object.assign(I18N.fr, AZ_TEXTS.fr); Object.assign(I18N.en, AZ_TEXTS.en);
const AZ_MQ = window.matchMedia('(max-width: 719.98px)');
const AZ_MAX = 1.5, AZ_STEP = 1.25, AZ_TAP_MS = 300, AZ_TAP_PX = 30, AZ_MOVE_PX = 10, AZ_PRESS_MS = 500;
/* z : le niveau voulu, jamais borné (null : pas en service, la taille d'ouverture à venir ; 0 : page entière) ; s, fit : l'échelle posée, bornée, et celle de la page entière ;
   keep : l'endroit à rendre une fois l'échelle posée ; last : le dernier endroit lu, pour un redessin pendant que l'outil est caché */
const AZ = { o: null, bar: null, z: null, s: 0, fit: 0, keep: null, last: null, was: false, pinch: null, down: null, tap: null };

function azOn() { return !!AZ.o && AZ.o.full() && AZ_MQ.matches; }
/* l'impression met la page à la largeur du papier le temps de sa mise en page (720 px passés) : ce n'est pas la fenêtre, le niveau et l'endroit restent */
function azPrinting() { return window.matchMedia('print').matches; }
function azBarHas(el) { return !!AZ.bar && AZ.bar.contains(el); }
function azPages() { return AZ.o.wrap.querySelectorAll(AZ.o.pages); }

/* Le point de page sous (cx, cy), en px de la page à l'échelle 1 : la page à cette hauteur, ou la plus proche ; dx, dy : la place de ce point dans la zone */
function azAt(cx, cy) {
  const wr = AZ.o.wrap.getBoundingClientRect();
  let best = null, bd = Infinity;
  azPages().forEach((p, i) => {
    const r = p.getBoundingClientRect(), s = r.width / AZ.o.pageW, d = Math.max(r.top - cy, cy - r.bottom, 0);
    if (s > 0 && d < bd) { bd = d; best = { i: i, x: (cx - r.left) / s, y: (cy - r.top) / s, dx: cx - wr.left, dy: cy - wr.top }; }
  });
  return best;
}
/* La page que l'on regarde : celle qui montre le plus de hauteur */
function azSeen() {
  const wr = AZ.o.wrap.getBoundingClientRect();
  let best = 0, bh = 0;
  azPages().forEach((p, i) => {
    const r = p.getBoundingClientRect(), h = Math.min(r.bottom, wr.bottom) - Math.max(r.top, wr.top);
    if (h > bh + 1) { bh = h; best = i; }
  });
  return best;
}
/* L'endroit : le point en haut à gauche de la zone */
function azHere() {
  const wr = AZ.o.wrap.getBoundingClientRect();
  return azAt(wr.left, wr.top);
}
function azShown() { return AZ.o.wrap.clientWidth > 0; }       /* faux : l'outil est masqué par le shell, rien n'y est mesurable */
function azSeeLast() { if (azOn() && AZ.z != null && !AZ.keep && azShown()) AZ.last = azHere(); }
function azKeep() {
  if (!azOn() || AZ.z == null || AZ.keep) return;
  AZ.keep = azShown() ? azHere() : AZ.last;
}
function azRestore(k) {
  const w = AZ.o.wrap, all = azPages(), p = all[Math.min(k.i, all.length - 1)];
  if (!p) return;
  const wr = w.getBoundingClientRect(), r = p.getBoundingClientRect(), s = r.width / AZ.o.pageW;
  if (k.open) { w.scrollLeft = 0; w.scrollTop += r.top - wr.top - parseFloat(getComputedStyle(w).paddingTop); return; }       /* à l'ouverture : le haut de la page en haut de la zone, à gauche */
  w.scrollLeft += r.left + k.x * s - wr.left - k.dx;
  w.scrollTop += r.top + k.y * s - wr.top - k.dy;
}

function azScale(width) {
  if (azPrinting()) return null;
  if (!azOn()) {
    AZ.was = AZ.z != null;
    AZ.z = AZ.keep = AZ.last = AZ.pinch = AZ.down = AZ.tap = null;
    return null;
  }
  if (AZ.z == null) { AZ.z = AZ.o.open; AZ.keep = { i: azSeen(), open: true }; }
  else azKeep();
  AZ.fit = width / AZ.o.pageW;
  AZ.s = Math.max(AZ.fit, Math.min(AZ_MAX, AZ.z));
  return AZ.s;
}
function azPlaced() {
  if (!AZ.o || azPrinting()) return;
  const on = AZ.z != null, focus = document.activeElement;
  document.body.classList.toggle('az-on', on);
  if (!on && !AZ.was) return;
  AZ.was = false;
  /* le focus ne se perd pas : de l'élément qui disparaît ou se désactive à celui qui le remplace, et seulement s'il l'avait */
  const give = el => el.focus({ preventScroll: true });
  if (!on && azBarHas(focus)) give(AZ.o.btn);
  if (on) {
    const out = AZ.bar.querySelector('[data-az="out"]'), inn = AZ.bar.querySelector('[data-az="in"]');
    if (focus === AZ.o.btn) give(AZ.bar.querySelector('[data-az="exit"]'));
    if (AZ.keep) azRestore(AZ.keep);
    AZ.keep = null;
    AZ.bar.querySelector('.az-lvl').textContent = Math.round(AZ.s * 100) + (CURRENT_LANG === 'en' ? '%' : '\u00a0%');
    out.disabled = AZ.s <= AZ.fit + 0.001;
    inn.disabled = AZ.s >= AZ_MAX - 0.001;
    if (focus === out && out.disabled) give(inn);
    if (focus === inn && inn.disabled) give(out);
    AZ.last = azHere();
  }
  AZ.o.moved();
}

/* Le niveau z (0 : page entière), le point (cx, cy) de l'écran restant en place (sans point : le centre de la zone) ; at : le point de page à y amener (deux doigts) ;
   tel : z se garde même sous la page entière (la taille d'ouverture) ; sinon, descendre jusqu'à la borne basse choisit « page entière » */
function azZoom(z, cx, cy, at, tel) {
  if (!azOn() || AZ.z == null) return;
  const w = AZ.o.wrap, wr = w.getBoundingClientRect();
  if (cx == null) { cx = wr.left + w.clientWidth / 2; cy = wr.top + w.clientHeight / 2; }
  const k = at || azAt(cx, cy);
  AZ.keep = k && { i: k.i, x: k.x, y: k.y, dx: cx - wr.left, dy: cy - wr.top };
  AZ.z = !tel && z <= AZ.fit + 0.001 ? 0 : Math.min(AZ_MAX, z);
  AZ.o.apply();
}

function azTouchStart(e) {
  if (!azOn()) return;
  const p = e.touches;
  if (p.length === 1) { AZ.down = { x: p[0].clientX, y: p[0].clientY, t: e.timeStamp }; return; }
  AZ.down = AZ.tap = AZ.pinch = null;
  if (p.length !== 2) return;
  const cx = (p[0].clientX + p[1].clientX) / 2, cy = (p[0].clientY + p[1].clientY) / 2;
  AZ.pinch = { d: Math.hypot(p[0].clientX - p[1].clientX, p[0].clientY - p[1].clientY) || 1, s: AZ.s, at: azAt(cx, cy) };
}
function azTouchMove(e) {
  const p = e.touches, g = AZ.pinch, d = AZ.down;
  if (g && p.length === 2) {
    if (e.cancelable) e.preventDefault();
    azZoom(g.s * Math.hypot(p[0].clientX - p[1].clientX, p[0].clientY - p[1].clientY) / g.d, (p[0].clientX + p[1].clientX) / 2, (p[0].clientY + p[1].clientY) / 2, g.at);
  } else if (d && Math.hypot(p[0].clientX - d.x, p[0].clientY - d.y) > AZ_MOVE_PX) AZ.down = AZ.tap = null;       /* un glissé */
}
/* Deux touchers : de la page entière à la taille d'ouverture, et l'inverse. Le premier toucher a déjà agi, sans attente ; le second ne donne aucun clic (preventDefault) */
function azTouchEnd(e) {
  if (e.touches.length < 2) AZ.pinch = null;
  const d = AZ.down;
  AZ.down = null;
  if (!d || e.type !== 'touchend' || e.touches.length || !azOn()) return;
  if (e.timeStamp - d.t > AZ_PRESS_MS) { AZ.tap = null; return; }
  const f = AZ.tap;
  if (f && d.t - f.t < AZ_TAP_MS && Math.hypot(d.x - f.x, d.y - f.y) < AZ_TAP_PX) {
    AZ.tap = null;
    if (e.cancelable) e.preventDefault();
    const plus = AZ.s <= AZ.fit + 0.001;
    azZoom(plus ? AZ.o.open : 0, d.x, d.y, null, plus);
  } else AZ.tap = { x: d.x, y: d.y, t: e.timeStamp };
}

function azInit(o) {
  AZ.o = o;
  const bar = AZ.bar = document.createElement('div');
  bar.className = 'az-bar';
  bar.setAttribute('role', 'group');
  const btn = (act, cls, key, inner) => '<button type="button" class="az-btn' + cls + '" data-az="' + act + '" data-i18n-title="' + key + '" data-i18n-aria-label="' + key + '">' + inner + '</button>';
  bar.innerHTML = btn('out', '', 'az.out', '−') + btn('in', '', 'az.in', '+') + '<span class="az-lvl" aria-live="polite"></span>'
    + '<button type="button" class="az-btn" data-az="fit" data-i18n="az.fit"></button>' + btn('exit', ' az-exit', o.exitKey, o.icon);
  bar.setAttribute('data-i18n-aria-label', 'az.bar');
  /* les textes d'aujourd'hui ; un changement de langue les refait par applyI18nStatic */
  bar.setAttribute('aria-label', t(bar.dataset.i18nAriaLabel));
  bar.querySelectorAll('button').forEach(b => {
    if (b.dataset.i18n) b.textContent = t(b.dataset.i18n);
    else { b.title = t(b.dataset.i18nTitle); b.setAttribute('aria-label', b.title); }
  });
  bar.addEventListener('click', e => {
    const b = e.target.closest('[data-az]');
    if (!b) return;
    const act = b.dataset.az;
    if (act === 'exit') o.exit(); else azZoom(act === 'fit' ? 0 : AZ.s * (act === 'in' ? AZ_STEP : 1 / AZ_STEP));
  });
  document.body.appendChild(bar);
  o.wrap.addEventListener('touchstart', azTouchStart, { passive: true });
  o.wrap.addEventListener('touchmove', azTouchMove, { passive: false });
  o.wrap.addEventListener('touchend', azTouchEnd, { passive: false });
  o.wrap.addEventListener('touchcancel', azTouchEnd, { passive: true });
  o.wrap.addEventListener('scroll', azSeeLast, { passive: true });
  AZ_MQ.addEventListener('change', () => o.apply());
  window.addEventListener('beforeprint', azKeep);
  window.addEventListener('afterprint', () => { if (AZ.z != null) o.apply(); });
}
"""


def build_css():
    """La feuille du zoom, entre ses deux marqueurs."""
    return CSS_BEGIN + _CSS + CSS_END + '\n'


def build_block():
    """Le script du zoom, entre ses deux marqueurs."""
    return BLOCK_BEGIN + _JS + BLOCK_END + '\n'


def verify(html):
    """Garde-fou de build, par page : le script et la feuille sont dans le livrable, tels quels et une fois (les deux outils portent le même texte) ; I18N est déclaré avant le bloc ; l'outil le met en service une fois."""
    blk, css = build_block(), build_css()
    if html.count(blk) != 1 or html.count(css) != 1:
        raise SystemExit("[ERREUR] zoom de l'aperçu : le bloc (script et feuille) n'est pas, tel quel et une fois, celui de apercu_zoom_block.py")
    if html.count('function azScale(') != 1 or html.count('const AZ = ') != 1:
        raise SystemExit("[ERREUR] zoom de l'aperçu : une autre copie de ses fonctions")
    if 'const I18N = {' not in html[:html.index(blk)]:
        raise SystemExit("[ERREUR] zoom de l'aperçu : I18N n'est pas déclaré avant le bloc")
    if html.count('azInit({') != 1:
        raise SystemExit("[ERREUR] zoom de l'aperçu : azInit n'est pas appelé une fois")
    print("[OK] zoom de l'aperçu : bloc inséré tel quel (script %d, feuille %d caractères)" % (len(blk), len(css)))
