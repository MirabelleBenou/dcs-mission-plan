#!/usr/bin/env python3
"""Bloc « CRÉDITS » : une seule copie des crédits, pour l'accueil (build_mission_plan.py) et le Flight Configurator (build_flight_configurator.py).

Rend le texte JavaScript du bloc : le petit « i » qui ouvre les crédits dans une bulle, repris de celui de Mission Tools (même auteur, même licence). Le bloc porte ses
textes FR et EN, lus d'après document.documentElement.lang. La ligne « Based on Mission Plan… » est imposée par la licence (LICENSE, dernier paragraphe) : en anglais dans
les deux langues, entière.
À son exécution, le bloc pose une seule fois : une feuille de style à lui (<style data-mpc>) et le « i » à la fin de la ligne de signature de l'accueil.
La bulle (role="dialog", non modale) n'existe qu'ouverte : elle suit son « i » dans le document, dans la couche du dessus du navigateur (popover). Elle se ferme par le
« i », Échap (le focus revient au « i »), un clic ou le focus ailleurs, un redimensionnement, un défilement de la page et un changement de langue.
Un seul point d'entrée public : window.mpcButton(kind) rend la chaîne HTML d'un « i » ; kind vaut 'art' (la ligne du dessin seule, au-dessous d'abord, aux couleurs du
dessin) ou toute autre valeur (les cinq lignes, au-dessus d'abord, aux couleurs de l'accueil).
Aucune exception ne sort du bloc. verify(html) garde le build : le bloc une fois, tel quel.

Usage (par le build) : from credits_block import build_block, verify
"""
import re

BLOCK_BEGIN = '/* ===== CRÉDITS ===== */'
BLOCK_END = '/* ===== FIN DES CRÉDITS ===== */'
LICENSE_LINE = 'Based on Mission Plan by MirabelleBenou and the 4th VEAW virtual wing'

_JS = r"""
/* Crédits : un « i » qui ouvre une bulle. */
(function () {
  if (window.mpcButton) return;
  const REPO = 'https://github.com/MirabelleBenou/dcs-mission-plan';
  const link = (href, text) => '<a href="' + href + '" target="_blank" rel="noopener">' + text + '</a>';
  const key = text => '<span class="mpc-k">' + text + '</span>';
  const SOURCE = link(REPO, 'github.com/MirabelleBenou/dcs-mission-plan') + ' · ' + link(REPO + '/blob/main/LICENSE', 'AGPL-3.0-or-later');
  const PYDCS = link('https://github.com/pydcs/dcs', 'pydcs') + ' (LGPL-3.0-or-later)';
  const FONTS = 'Oswald, Stardos Stencil, Caveat, Roboto Mono, B612, B612 Mono, Barlow Condensed, Courier Prime, Big Shoulders Stencil Display (SIL OFL 1.1), Special Elite (Apache 2.0)';
  const LICENSES = link(REPO + '/blob/main/fonts/LICENSES.md', 'fonts/LICENSES.md');
  const TEXTS = {
    fr: {
      title: 'Crédits',
      all: [
        'Based on Mission Plan by MirabelleBenou and the 4th VEAW virtual wing — ' + SOURCE,
        key('Appareils et terrains : ') + PYDCS,
        key('Vues de face : ') + 'Goldwolf, DCS Reference Guide, avec son accord',
        key('Menaces : ') + 'DCS World et pydcs ; plafond du Flak 38 : Goldwolf, DCS Threats Guide ; comparées au DCS SAM Threat Guide de [107th] Whiskey 188 et au DCS Threats Guide de Goldwolf',
        key('Polices et bibliothèques : ') + FONTS + ' ; html2canvas, JSZip (MIT) ; ' + LICENSES
      ],
      art: [key('Illustration : ') + 'Goldwolf, DCS Reference Guide, avec son accord']
    },
    en: {
      title: 'Credits',
      all: [
        'Based on Mission Plan by MirabelleBenou and the 4th VEAW virtual wing — ' + SOURCE,
        key('Aircraft and airfields: ') + PYDCS,
        key('Front views: ') + 'Goldwolf, DCS Reference Guide, used with permission',
        key('Threats: ') + "DCS World and pydcs; Flak 38 ceiling: Goldwolf, DCS Threats Guide; compared with [107th] Whiskey 188's DCS SAM Threat Guide and Goldwolf's DCS Threats Guide",
        key('Fonts and libraries: ') + FONTS + '; html2canvas, JSZip (MIT); ' + LICENSES
      ],
      art: [key('Illustration: ') + 'Goldwolf, DCS Reference Guide, used with permission']
    }
  };
  const CSS = `
.mpc-i { box-sizing: border-box; flex: 0 0 auto; display: inline-flex; align-items: center; justify-content: center;
  width: 32px; height: 32px; margin: 0; padding: 0; border: 0; border-radius: 4px; background: transparent; color: inherit; cursor: pointer; }
.mpc-i:focus-visible { outline: 2px solid currentColor; outline-offset: -2px; }
.mpc-i svg { width: 18px; height: 18px; }
.mpc-pop { position: fixed; inset: auto; z-index: 2000; box-sizing: border-box; width: 460px; height: auto; margin: 0; padding: 14px 16px;
  overflow: auto; overscroll-behavior: contain; background: var(--c-surf, #1b1f16); color: var(--c-tx, #e9e2cf); border: 1px solid var(--c-or, #C9A64A);
  border-radius: 6px; box-shadow: 0 6px 18px rgba(0,0,0,.5); font: 400 14px/1.45 var(--f-ui);
  letter-spacing: normal; text-transform: none; text-align: left; overflow-wrap: anywhere; cursor: auto; }
.mpc-t { margin: 0 0 8px; font: 700 16px/1.45 var(--f-ui); color: var(--c-or, #C9A64A); }
.mpc-pop p { margin: 0; }
.mpc-pop p + p { margin-top: 8px; }
.mpc-k { color: var(--mp-text-2, #b3a789); }
.mpc-pop a { color: inherit; text-decoration: underline; }
/* le dessin de l'emport est toujours sombre : les mêmes couleurs dans tous les thèmes */
.mpc-pop.mpc-art { width: max-content; background: var(--cmp-frame); color: #e9e2cf; border-color: #C9A64A; }
.mpc-art .mpc-t { color: #C9A64A; }
.mpc-art .mpc-k { color: #b3a789; }
body[data-theme^="cartes-"] .mpc-pop, body[data-theme^="cartes-"] .mpc-t { font-family: 'B612', sans-serif; }
body[data-theme^="archives-"] .mpc-pop:not(.mpc-art) { background: var(--ar-bond); color: var(--ar-encre); border-color: var(--ar-encre); border-radius: 0; }
body[data-theme^="archives-"] .mpc-pop:not(.mpc-art) .mpc-t { color: var(--ar-encre); }
@media (pointer: coarse) {
  .mpc-i { width: 44px; height: 44px; }
  .mpc-pop a { display: inline-block; min-width: 44px; min-height: 44px; line-height: 44px; text-align: center; }
}
`;
  const ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/></svg>';
  const texts = () => TEXTS[document.documentElement.lang === 'en' ? 'en' : 'fr'];
  let pop = null, opener = null, at = null;  /* at : la place du « i » à l'ouverture */

  window.mpcButton = function (kind) {
    try {
      const title = texts().title;
      return '<button type="button" class="mpc-i" data-mpc-kind="' + (kind === 'art' ? 'art' : 'all') + '" aria-expanded="false" title="' +
        title + '" aria-label="' + title + '">' + ICON + '</button>';
    } catch (e) { return ''; }
  };

  function close(refocus) {
    if (!pop) return;
    const p = pop, b = opener;
    pop = opener = null;
    p.remove();
    b.setAttribute('aria-expanded', 'false');
    if (refocus && b.isConnected) b.focus({ preventScroll: true });
  }

  /* Centrée sur le « i », à 6 px, à 8 px au moins des bords ; trop haute, elle défile en elle-même. */
  function place(b, art) {
    const vw = document.documentElement.clientWidth, vh = document.documentElement.clientHeight;
    pop.style.maxWidth = Math.min(440, vw - 16) + 'px';
    pop.style.maxHeight = (vh - 16) + 'px';
    const r = b.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight;
    const above = r.top - 6 - h, below = r.bottom + 6;
    const fitsAbove = above >= 8, fitsBelow = below + h <= vh - 8;
    const top = art ? (fitsBelow || !fitsAbove ? below : above) : (fitsAbove ? above : below);
    pop.style.left = Math.max(8, Math.min(r.left + r.width / 2 - w / 2, vw - 8 - w)) + 'px';
    pop.style.top = Math.max(8, Math.min(top, vh - 8 - h)) + 'px';
  }

  function open(b) {
    close(false);
    const art = b.getAttribute('data-mpc-kind') === 'art';
    const x = texts();
    const el = document.createElement('div');
    el.className = 'mpc-pop' + (art ? ' mpc-art' : '');
    el.setAttribute('role', 'dialog');
    el.setAttribute('aria-labelledby', 'mpc-title');
    el.setAttribute('popover', 'manual');
    el.tabIndex = -1;  /* un clic dans la bulle y laisse le focus, sans le rendre à une fenêtre autour (le composeur) */
    el.innerHTML = '<div class="mpc-t" id="mpc-title">' + x.title + '</div>' + x[art ? 'art' : 'all'].map(l => '<p>' + l + '</p>').join('');
    b.after(el);
    pop = el;
    opener = b;
    b.setAttribute('aria-expanded', 'true');
    if (el.showPopover) el.showPopover();
    place(b, art);
    at = b.getBoundingClientRect();
  }

  function listen() {
    document.addEventListener('click', e => {
      const t = e.target;
      const b = t && t.closest ? t.closest('.mpc-i') : null;
      if (b) { if (opener === b) close(false); else open(b); return; }
      if (pop && !pop.contains(t)) close(false);
    }, true);
    document.addEventListener('pointerdown', e => {
      if (pop && !pop.contains(e.target) && !opener.contains(e.target)) close(false);
    }, true);
    /* Avant les écoutes d'Échap de l'outil (le composeur) : la bulle se ferme seule. */
    window.addEventListener('keydown', e => {
      if (e.key !== 'Escape' || !pop) return;
      if (!opener.isConnected || !opener.getClientRects().length) { close(false); return; }
      e.preventDefault();
      e.stopImmediatePropagation();
      close(true);
    }, true);
    /* Le focus part ailleurs : la bulle se ferme, sans le reprendre. */
    document.addEventListener('focusin', e => { if (pop && !pop.contains(e.target) && e.target !== opener) close(false); }, true);
    window.addEventListener('resize', () => close(false));
    /* Seul un défilement qui déplace le « i » ferme la bulle : ni le sien, ni celui d'avant le clic, dont l'évènement arrive après. */
    document.addEventListener('scroll', () => {
      if (!pop) return;
      const r = opener.getBoundingClientRect();
      if (Math.abs(r.top - at.top) > 1 || Math.abs(r.left - at.left) > 1) close(false);
    }, true);
    new MutationObserver(() => {
      close(false);
      const title = texts().title;
      document.querySelectorAll('.mpc-i').forEach(b => { b.title = title; b.setAttribute('aria-label', title); });
    }).observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] });
  }

  function mark() {
    if (!document.querySelector('style[data-mpc]')) {
      const st = document.createElement('style');
      st.setAttribute('data-mpc', '');
      st.textContent = CSS;
      document.head.appendChild(st);
    }
    document.querySelectorAll('#credits .mp-signature').forEach(host => {
      if (!host.querySelector(':scope > .mpc-i')) host.insertAdjacentHTML('beforeend', window.mpcButton('all'));
    });
  }
  function safe() { try { mark(); } catch (e) {} }
  try { listen(); } catch (e) {}
  if (document.body) safe(); else document.addEventListener('DOMContentLoaded', safe);
})();
"""


def build_block():
    """Le texte du bloc, délimité par ses deux commentaires, avec un saut de ligne final."""
    return BLOCK_BEGIN + _JS + BLOCK_END + '\n'


def keys(block, lang):
    """Les clés des textes d'une langue, telles qu'écrites dans le bloc."""
    m = re.search(r'^    %s: \{\n(.*?)^    \}' % lang, block, re.S | re.M)
    return re.findall(r'^      (\w+):', m.group(1), re.M) if m else []


def verify(html):
    """Arrête le build (code 1) si le bloc n'est pas dans la page une fois, tel quel, avec la ligne de la licence et les mêmes clés FR et EN."""
    block = build_block()
    if html.count(block) != 1:
        raise SystemExit('[ERREUR] le bloc des crédits (credits_block.py) ne figure pas une fois, tel quel, dans la page — build arrêté')
    if LICENSE_LINE not in block:
        raise SystemExit('[ERREUR] la ligne imposée par la licence manque aux crédits — build arrêté')
    if not keys(block, 'fr') or keys(block, 'fr') != keys(block, 'en'):
        raise SystemExit('[ERREUR] crédits : les clés FR et EN diffèrent — build arrêté')
    print('  [OK] crédits : le bloc une fois, tel quel ; la ligne de la licence ; mêmes clés FR et EN')


if __name__ == '__main__':
    print(build_block(), end='')
