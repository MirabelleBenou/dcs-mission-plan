#!/usr/bin/env python3
"""Build unifié — DCS Briefing Generator.
Produit dist/dcs_briefing_generator.html (fusion build_css.py + build_html.py).
Usage : python3 build_briefing_generator.py
"""
"""Build the v2 Cold War briefing generator with tablet support."""

import json
import os
import re

from aircraft_types_block import build_block as build_aircraft_types_block
from radio_bands_block import build_block as build_radio_bands_block
from radio_block import build_block as build_radio_block
from messages_block import build_block as build_messages_block, build_css as build_messages_css
from ui_block import build_tbm_css, build_tbm_block, build_block as build_ui_block, build_css as build_ui_css, build_charte_css, cartes_panel_css, archives_form_css, cartes_page_vars, verify as ui_verify, verify_bar as ui_verify_bar
from shell_only_block import build_block as build_shell_only_block
from cols_block import build_block as build_cols_block, build_css as build_cols_css, verify as cols_verify
from mission_line_block import build_block as build_mission_line_block, build_css as build_mission_line_css, verify as mission_line_verify
from public_host_block import build_block as build_public_host_block
from inscrits_block import build_block as build_inscrits_block, build_css as build_inscrits_css, verify as inscrits_verify
from work_part_block import build_block as build_work_part_block
from charts_pick_block import build_block as build_charts_pick_block, build_css as build_charts_pick_css, verify as charts_pick_verify
from metar_block import build_block as build_metar_block, build_css as build_metar_css, verify as metar_verify, I18N_FR as METAR_FR, I18N_EN as METAR_EN
from apercu_zoom_block import build_block as build_az_block, build_css as build_az_css, verify as az_verify
import magvar_block
from tab_icons_block import add_tab_bar_icons
from brand_block import add_tab_icons as brand_tab_icons, INSIGNE_RR, LEGACY_WG_LOGO_DATAURL
# La garde du module seul : premier élément du <body> (build_mission_plan.py la vérifie dans le dist/)
SHELL_ONLY_TAG = '<script data-lang-key="lang_v1">\n' + build_shell_only_block() + '</script>\n'

CONTRAST_CSS = r"""
/* MP-20 begin */
/* Contrastes (texte sous 18 px, 4,5 : 1 au moins) : couleur du texte seule, la palette commune ne bouge pas. */
:where(body[data-theme="cw-nato"]) .ed-phase-card .phase-num { color: #eee8d8; }
:where(body[data-theme="cw-nato"]) .phase-bar button.danger { color: #e6b7b1; }
:where(body[data-theme="cw-nato"]) .ed-btn-subtask-add { color: #898f78; }
:where(body[data-theme="cw-soviet"]) .ed-phase-card .phase-num { color: #f0e8cb; }
:where(body[data-theme="cw-soviet"]) .phase-bar button.danger { color: #cd9a9a; }
:where(body[data-theme="cw-soviet"]) .ed-btn-subtask-add { color: #7d879a; }
:where(body[data-theme="modern-nato"]) .ed-phase-card .phase-num { color: #ece8df; }
:where(body[data-theme="modern-nato"]) .phase-bar button.danger { color: #9a9a9a; }
:where(body[data-theme="modern-nato"]) .ed-btn-subtask-add { color: #81858a; }
:where(body[data-theme="modern-east"]) .ed-phase-card .phase-num { color: #ebe8e2; }
:where(body[data-theme="modern-east"]) .phase-bar button.danger { color: #c78e8e; }
:where(body[data-theme="modern-east"]) .ed-btn-subtask-add { color: #8d857e; }
/* MP-20 end */
"""

HERE = os.path.dirname(os.path.abspath(__file__))

ASSETS_PATH = os.path.join(HERE, 'assets.json')
if not os.path.isfile(ASSETS_PATH):
    raise SystemExit(f"[ERREUR] Entrée manquante : {ASSETS_PATH} (assets.json attendu à la racine du dépôt)")
with open(ASSETS_PATH) as f:
    A = json.load(f)

CSS = r"""
/* ============================================
   COLD WAR BRIEFING GENERATOR v2
   Tablet-ready, fonts embedded, offline-first
   ============================================ */

@font-face {
  font-family: 'Stardos Stencil';
  font-weight: 400;
  font-display: swap;
  src: url('data:font/woff2;base64,__STARDOS_400__') format('woff2');
}
@font-face {
  font-family: 'Stardos Stencil';
  font-weight: 700;
  font-display: swap;
  src: url('data:font/woff2;base64,__STARDOS_700__') format('woff2');
}
@font-face {
  font-family: 'Special Elite';
  font-weight: 400;
  font-display: swap;
  src: url('data:font/woff2;base64,__SPECIAL_ELITE__') format('woff2');
}
@font-face {
  /* Roboto Mono Regular pour les 2 thèmes modernes
     (subset latin, ~12 KB). Glyphes manquants du subset (▮ ★ etc.)
     resolvent via fallback sur 'Courier New' / 'Courier' / monospace. */
  font-family: 'Roboto Mono';
  font-weight: 400;
  font-display: swap;
  src: url('data:font/woff2;base64,__ROBOTO_MONO_400__') format('woff2');
}
@font-face {
  /* Partie B (2c) — Chrome éditeur : Oswald Medium latin subset (~13 Ko woff2).
     Rendu homogène PC ↔ tablette. Depuis v2.4.1, Oswald 700 est embarquée
     aussi : le chrome éditeur et les pages (--f-condensed) n'ont plus de faux gras. */
  font-family: 'Oswald';
  font-weight: 500;
  font-display: swap;
  src: url('data:font/woff2;base64,__OSWALD_500__') format('woff2');
}
@font-face {
  font-family: 'Oswald';
  font-weight: 700;
  font-display: swap;
  src: url('data:font/woff2;base64,__OSWALD_700__') format('woff2');
}
@font-face {
  font-family: 'B612';
  font-weight: 400;
  font-display: swap;
  src: url('data:font/woff2;base64,__B612_400__') format('woff2');
}
@font-face {
  font-family: 'B612';
  font-weight: 700;
  font-display: swap;
  src: url('data:font/woff2;base64,__B612_700__') format('woff2');
}
@font-face {
  font-family: 'B612 Mono';
  font-weight: 400;
  font-display: swap;
  src: url('data:font/woff2;base64,__B612_MONO_400__') format('woff2');
}
@font-face {
  font-family: 'Barlow Condensed';
  font-weight: 500;
  font-display: swap;
  src: url('data:font/woff2;base64,__BARLOW_COND_500__') format('woff2');
}
@font-face {
  font-family: 'Barlow Condensed';
  font-weight: 600;
  font-display: swap;
  src: url('data:font/woff2;base64,__BARLOW_COND_600__') format('woff2');
}

:root {
  --mp-accent: #c0892a;
  /* Typography stack — partagée par tous les thèmes (--f-typewriter est
     redéfini sur les thèmes modernes). */
  --f-stencil: 'Stardos Stencil', 'Impact', 'Arial Narrow Bold', sans-serif;
  --f-typewriter: 'Special Elite', 'Courier New', 'Courier', monospace;
  /* Les champs, listes et déclencheurs de liste de l'éditeur (panneau et fenêtres) : Roboto Mono dans les quatre thèmes ; la machine à écrire reste dans le document (l'aperçu) */
  --f-field: 'Roboto Mono', 'Courier New', 'Courier', monospace;
  --f-condensed: 'Oswald', 'Arial Narrow', sans-serif;
  --f-ui: 'Oswald', 'Arial Narrow', sans-serif; /* Chrome éditeur — 2c */
  --f-mono: ui-monospace, 'SF Mono', 'Menlo', 'Consolas', monospace;

  /* Variables sémantiques constantes sur tous les thèmes
     (cf. phase X § 1.5 et Q1/Q2 de validation utilisateur). */
  --amber:        #c0892a;  /* accent UI : onglets actifs, branding, warn */
  --amber-dark:   #8a5e15;
  --green-radar:  #4f6b3a;  /* threat chips et accents tactiques sémantiques */
}

/* ============================================
   THÈMES — phase X
   Bascule via <body data-theme="..."> :
     cw-nato (défaut) | cw-soviet | modern-nato | modern-east
   Le JS pose l'attribut au démarrage via loadTheme().
   ============================================ */

/* --- Thème : Cold War OTAN (défaut, valeurs originales préservées) --- */
body[data-theme="cw-nato"] {
  --paper:        #d8c9a5;
  --paper-light:  #e3d6b5;
  --paper-dark:   #b8a77c;
  --paper-edge:   #8a7a52;
  --page-bg:      #d6c7a3;  /* fond .page sous la texture kraft */
  --ink:          #1f1c16;
  --ink-faded:    #463f30;
  --olive:        #4a5230;
  --olive-dark:   #2c321e;
  --olive-deep:   #1a1e10;
  --khaki:        #807454;
  --khaki-light:  #a89a72;
  --rust:         #7a3a20;
  --red-stamp:    #a83524;
  --red-faded:    #c4574a;
  --kraft-bg: url('data:image/svg+xml;base64,__KRAFT_SVG_NATO__');
}

/* --- Thème : Cold War soviétique --- */
body[data-theme="cw-soviet"] {
  --paper:        #d9cfb0;  /* ocre chaud */
  --paper-light:  #e6ddc4;
  --paper-dark:   #b5aa88;
  --paper-edge:   #8a8060;
  --page-bg:      #d5cbab;
  --ink:          #1f1c16;
  --ink-faded:    #463f30;
  --olive:        #2f3a26;  /* bleu nuit (accent secondaire) */
  --olive-dark:   #222b1b;
  --olive-deep:   #151b10;
  --khaki:        #3a4a2e;  /* vert armée russe (accent principal) */
  --khaki-light:  #5a6a48;
  --rust:         #6b2a20;
  --red-stamp:    #841e1e;  /* rouge bordeaux */
  --red-faded:    #a04040;
  --kraft-bg: url('data:image/svg+xml;base64,__KRAFT_SVG_SOVIET__');
}
/* Soviet : le vert armée sombre est celui de l'interface ; dans les pages du document (aperçu, pages, clones d'export), la brique prend la place du bleu nuit d'avant, sur les seuls bandeaux (« MISSION … ») ;
   les bandeaux de section restent --khaki */
body[data-theme="cw-soviet"] #preview:not([data-mode="night"]), body[data-theme="cw-soviet"] .page:not([data-mode="night"]):not(#preview[data-mode="night"] .page) { --olive: #6b2a20; --olive-dark: #4e1d16; --olive-deep: #33130e; }

/* --- Thème : OTAN moderne --- */
body[data-theme="modern-nato"] {
  --paper:        #e8e3d8;  /* blanc cassé */
  --paper-light:  #f0ece2;
  --paper-dark:   #c8c0b0;
  --paper-edge:   #948c7c;
  --page-bg:      #e4dfd2;
  --ink:          #15181c;  /* gris-bleu froid */
  --ink-faded:    #3a4048;
  --olive:        #2a3038;  /* anthracite (accent secondaire) */
  --olive-dark:   #1c2026;
  --olive-deep:   #0e1014;
  --khaki:        #5c6b7a;  /* gris-bleu militaire (accent principal) */
  --khaki-light:  #7a8a98;
  --rust:         #2a2a2a;  /* moderne : pas de rouge, neutre */
  --red-stamp:    #1a1a1a;  /* tampons noirs */
  --red-faded:    #4a4a4a;
  --kraft-bg: url('data:image/svg+xml;base64,__KRAFT_SVG_MODERN_NATO__');
}

/* --- Thème : Bloc de l’Est moderne --- */
body[data-theme="modern-east"] {
  --paper:        #cdc6b8;  /* papier grisé */
  --paper-light:  #ddd6c8;
  --paper-dark:   #ada69a;
  --paper-edge:   #7a7466;
  --page-bg:      #c8c1b2;
  --ink:          #1a1610;  /* brun chaud */
  --ink-faded:    #3d3024;
  --olive:        #3d3024;  /* brun terre (accent secondaire) */
  --olive-dark:   #2a2018;
  --olive-deep:   #1a140e;
  --khaki:        #4a5238;  /* vert digital (accent principal) */
  --khaki-light:  #6a7256;
  --rust:         #5a1a1a;
  --red-stamp:    #7a2424;  /* rouge sombre */
  --red-faded:    #a04040;
  --kraft-bg: url('data:image/svg+xml;base64,__KRAFT_SVG_MODERN_EAST__');
}

/* Police de corps des thèmes modernes
   Roboto Mono remplace Special Elite (typewriter) sur les 2 thèmes modernes
   pour un rendu technique/digital. La stack de fallback couvre les glyphes
   absents du subset latin (▮ ★ etc. → fallback sur Courier/monospace). */
body[data-theme="modern-nato"],
body[data-theme="modern-east"] {
  --f-typewriter: 'Roboto Mono', 'Courier New', 'Courier', monospace;
}

* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { height: 100%; overscroll-behavior: none; }
button { font: inherit; cursor: pointer; }
input, select, textarea { font: inherit; font-family: var(--f-field); }
/* l'aperçu est un document : il garde la taille de texte d'origine (14 px), hors de l'échelle de l'interface */
#preview { font-size: 14px; }

body {
  font-family: var(--f-typewriter);
  background: var(--olive-deep);
  color: var(--ink);
  font-size: 13px;
  line-height: 1.5;
  overflow: hidden;
  -webkit-tap-highlight-color: transparent;
  -webkit-text-size-adjust: 100%;
}

/* ============ TOOLBAR ============ */
.toolbar {
  position: fixed;
  top: 0; left: 0; right: 0;
  height: 60px;
  background: linear-gradient(180deg, var(--olive-dark) 0%, var(--olive-deep) 100%);
  border-bottom: 2px solid var(--amber-dark);
  display: flex;
  align-items: center;
  padding: 0 14px;
  gap: 8px;
  z-index: 1000;
  box-shadow: 0 4px 12px rgba(0,0,0,.4);
  padding-left: max(14px, env(safe-area-inset-left));
  padding-right: max(14px, env(safe-area-inset-right));
}

/* v2.3.1 — barre du haut défilante : elle défile dès qu'elle déborde, un fondu signale le bord qui cache du contenu */
.toolbar {
  --fade-w: 22px;
  --fade-gap: 8px;
  overflow-x: auto;
  overflow-y: hidden;
  flex-wrap: nowrap;
  scrollbar-width: none;
  -webkit-overflow-scrolling: touch;
  overscroll-behavior-x: contain;
  touch-action: pan-x;
}
.toolbar::-webkit-scrollbar { display: none; }
.toolbar::before, .toolbar::after {
  content: '';
  position: sticky;
  flex: 0 0 var(--fade-w);
  width: var(--fade-w);
  align-self: stretch;
  pointer-events: none;
  opacity: 0;
  transition: opacity .15s;
  z-index: 2;
}
.toolbar::before {
  left: 0;
  margin-right: calc(-1 * (var(--fade-w) + var(--fade-gap)));
  background: inherit;
  mask-image: linear-gradient(90deg, #000, transparent);
  -webkit-mask-image: linear-gradient(90deg, #000, transparent);
}
.toolbar::after {
  right: 0;
  margin-left: calc(-1 * (var(--fade-w) + var(--fade-gap)));
  background: inherit;
  mask-image: linear-gradient(270deg, #000, transparent);
  -webkit-mask-image: linear-gradient(270deg, #000, transparent);
}
.toolbar.fade-l::before, .toolbar.fade-r::after { opacity: 1; }

/* Le tampon de l'escadre (« ● nom ») : le BG l'écrit lui-même, à la même place et au même aspect que celui que le shell ajoute aux autres outils */
.mp-wing-stamp {
  display: inline-flex; align-items: center; gap: 10px;
  margin-right: 12px; padding-right: 12px; border-right: 1px solid #807454;
  font-family: 'Stardos Stencil', 'Impact', 'Arial Narrow Bold', sans-serif;
  font-weight: 700; letter-spacing: 2px; font-size: 16px; color: var(--paper, #e8e3d8);
  white-space: nowrap; flex-shrink: 0;
}
.mp-wing-stamp[hidden] { display: none; }
.mp-wing-stamp::before {
  content: ''; display: inline-block; width: 8px; height: 8px;
  border-radius: 50%; background: #c0892a; box-shadow: 0 0 8px #c0892a;
  animation: mp-pulse 2s ease-in-out infinite; flex-shrink: 0;
}
@keyframes mp-pulse { 0%, 100% { opacity: 1; } 50% { opacity: .4; } }

.tb-brand { display: flex; flex-direction: column; line-height: 1.1; gap: 1px; flex-shrink: 0; }
.tb-brand-main {
  font-family: var(--f-stencil);
  font-size: 16px;
  font-weight: 700;
  letter-spacing: 3px;
  text-transform: uppercase;
  white-space: nowrap;
}
.tb-brand-sub {
  font-family: var(--f-ui);
  font-size: 12px;
  letter-spacing: 2px;
  color: var(--mp-text-2);
  text-transform: uppercase;
  white-space: nowrap;
}
.tb-sep { width: 1px; height: 28px; background: var(--khaki); opacity: .4; flex-shrink: 0; }
.toolbar > * { flex-shrink: 0; }

.tb-btn {
  font-family: var(--f-ui);
  font-weight: 700;
  letter-spacing: 1.5px;
  font-size: 12px;
  text-transform: uppercase;
  background: transparent;
  color: var(--paper);
  border: 1px solid var(--khaki);
  padding: 0 14px;
  height: 40px;
  min-width: 44px;
  cursor: pointer;
  transition: all .15s ease;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  white-space: nowrap;
}
.tb-btn:hover, .tb-btn:focus-visible {
  background: var(--olive);
  border-color: var(--amber);
  color: var(--amber);
}
.tb-btn:active { transform: translateY(1px); }
.tb-btn.active {
  background: var(--amber-dark);
  border-color: var(--amber);
  color: var(--paper-light);
}
.tb-btn.danger:hover {
  background: var(--rust);
  border-color: var(--red-faded);
  color: var(--paper-light);
}
.tb-btn svg { width: 16px; height: 16px; flex-shrink: 0; }

/* Sélecteur de thème graphique
   Utilise --olive-dark (thématisé) en background pour suivre l'identité
   visuelle de chaque thème, et --amber/--amber-dark (constants) en accent UI.
   Caret custom SVG inline (couleur amber #c0892a, hard-coded car les data:url
   ne supportent pas les variables CSS — mais l'amber étant constant, c'est
   cohérent avec tous les thèmes). */
.tb-select {
  font-family: var(--f-ui);
  font-weight: 700;
  letter-spacing: 1.5px;
  font-size: 12px;
  text-transform: uppercase;
  background-color: var(--olive-dark);
  color: var(--amber);
  border: 1px solid var(--amber-dark);
  padding: 0 32px 0 12px;
  height: 40px;
  cursor: pointer;
  transition: all .15s ease;
  white-space: nowrap;
  appearance: none;
  -webkit-appearance: none;
  -moz-appearance: none;
  background-image: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 12 8'><path d='M1 1l5 5 5-5' fill='none' stroke='%23c0892a' stroke-width='2'/></svg>");
  background-repeat: no-repeat;
  background-position: right 10px center;
  background-size: 10px 6px;
}
.tb-select:hover, .tb-select:focus-visible {
  background-color: var(--olive);
  border-color: var(--amber);
}
.tb-select:active { transform: translateY(1px); }
/* Le menu déroulant natif est rendu par l'OS — on force au moins un fond
   lisible et une couleur de texte exploitable sur tous les systèmes. */
.tb-select option {
  background-color: var(--olive-dark);
  color: var(--paper);
}

@@TBM_CSS@@

/* ---------- Listes des formulaires au thème de l'interface (lot mp-ui-listes-formulaires) ----------
   Le bouton fermé garde la boîte et le texte du <select> du champ ; seul le chevron est dessiné (12 × 8, trait 1,6 px, couleur du texte,
   à 12 px du bord droit, 8 px sur un champ de moins de 120 px). La liste ouverte garde la police, la casse et la graisse du champ. */
.tbm-trigger.tbm-field {
  display: block; position: relative; text-align: left; cursor: pointer; font-weight: 400; contain: inline-size;
  transition: all .15s; letter-spacing: normal; text-transform: none; border-radius: 0;
}
.tbm-trigger.tbm-field::after {
  content: ''; position: absolute; right: 12px; top: 50%; width: 12px; height: 8px; margin-top: -4px; pointer-events: none;
  background: var(--mp-field-hint); -webkit-mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8'%3E%3Cpath d='M1 1.5l5 5 5-5' fill='none' stroke='%23000' stroke-width='1.6'/%3E%3C/svg%3E") center / 12px 8px no-repeat; mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8'%3E%3Cpath d='M1 1.5l5 5 5-5' fill='none' stroke='%23000' stroke-width='1.6'/%3E%3C/svg%3E") center / 12px 8px no-repeat;
}
.tbm-trigger.tbm-field .tbm-lbl { margin: 0; padding: 0; line-height: 22px; }
.tbm-trigger.tbm-field .tbm-lbl::after { display: none; }
.ed-field .tbm-trigger.tbm-field {
  width: 100%; min-height: 44px;
  background: var(--mp-field-bg);
  border: 1px solid var(--khaki); border-left: 3px solid var(--amber-dark);
  font-family: var(--f-field); font-size: 13px; color: var(--mp-field-fg); padding: 10px 34px 10px 11px;
}
.ed-radio-item-row .tbm-trigger.tbm-field, .ed-channel-row .tbm-trigger.tbm-field { min-width: 0; }
.ed-field .tbm-trigger.tbm-field.tbm-narrow { padding-right: 26px; transition: none; }
.tbm-trigger.tbm-field.tbm-narrow::after { right: 8px; }
.ed-field .tbm-trigger.tbm-field:focus-visible,
.ed-field .tbm-trigger.tbm-field.tbm-trigger-open {
 border-left-color: var(--red-stamp); box-shadow: 0 0 0 1px var(--amber);
  border-top-color: var(--khaki) !important; border-right-color: var(--khaki) !important; border-bottom-color: var(--khaki) !important;
}

.tb-spacer { flex: 1; }


/* i18n — bouton drapeau langue (Phase 9 — v2.2.0)
   Bouton bascule FR↔EN, positionné entre le sélecteur de thème et le spacer.
   Affiche le drapeau de la langue CIBLE (celle vers laquelle on bascule). */
.tb-lang-btn {
  background: transparent;
  border: 1px solid var(--khaki);
  color: var(--paper);
  height: 40px;
  min-width: 44px;
  padding: 0 10px;
  cursor: pointer;
  transition: all .15s ease;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 18px;
  line-height: 1;
}
.tb-lang-btn:hover, .tb-lang-btn:focus-visible {
  background: var(--olive);
  border-color: var(--amber);
}
.tb-lang-btn:active { transform: translateY(1px); }

/* Le menu « Affichage » (lot mp-ui-disposition-b) : le format du brief, Standard ou Avancé, en un bouton de la barre et son panneau, au style des listes de la barre (tbm-*) ; même composant qu'au Route Planner et au Datacard Generator */
#btn-display { position: relative; color: var(--mp-text); border-color: var(--mp-line); padding-right: 12px; }
#btn-load { color: var(--mp-text); border-color: var(--mp-line); }
#btn-display:hover, #btn-display:focus-visible, #btn-load:hover, #btn-load:focus-visible { border-color: var(--mp-text-2); }
#btn-display.dsp-open { border-color: var(--mp-action); }
#btn-display .dsp-chev { width: 10px; height: 6px; }
#btn-display.dsp-open .dsp-chev { transform: rotate(180deg); }
.dsp-dot { position: absolute; top: -3px; right: -3px; width: 7px; height: 7px; border-radius: 50%; background: var(--amber); box-shadow: 0 0 0 2px var(--olive-deep); pointer-events: none; }
.dsp-dot[hidden] { display: none; }
.dsp-panel { max-height: min(80vh, 600px); min-width: 260px; padding-bottom: 6px; }
.dsp-panel.dsp-bg { width: 340px; max-width: calc(100vw - 16px); box-sizing: border-box; }
.dsp-block { padding: 6px 18px 8px; }
.dsp-note { padding: 0 18px 8px; }
.dsp-seg { display: flex; width: 100%; }
.dsp-seg .tb-btn { flex: 1 1 auto; min-width: 0; height: auto; min-height: 44px; padding: 0 8px; font-size: 12px; letter-spacing: .2px; white-space: nowrap; margin: 0 -1px 0 0; }
.dsp-seg .tb-btn.on, .dsp-seg .tb-btn.on:hover { background: var(--amber-dark); border-color: var(--amber); color: #f6efdc; box-shadow: inset 0 -3px 0 var(--amber); position: relative; }
.dsp-seg .tb-btn:last-child { margin-right: 0; }
.mn-hint { margin-left: auto; padding-left: 14px; flex: 0 1 auto; min-width: 0; text-align: right; }
.tbm-panel.mn-panel { max-width: min(560px, calc(100vw - 16px)); }
.mn-panel .tbm-opt .tbm-txt { flex: 0 0 auto; overflow: visible; text-overflow: clip; }
.mn-sep { height: 1px; margin: 4px 0; background: rgba(168,154,114,.35); }
.mn-opt + .mn-sep + .mn-opt { border-top: none; }
.mn-opt[aria-disabled="true"] { color: var(--khaki-light); cursor: not-allowed; opacity: .7; }
.mn-opt[aria-disabled="true"]:hover { background: none; color: var(--khaki-light); }
.dsp-opt { outline: none; color: var(--mp-text-2); }
.dsp-opt:focus-visible { background: var(--olive); color: color-mix(in srgb, var(--amber) 55%, #fff); }

/* ============ MAIN APP ============ */
.app {
  position: fixed;
  top: var(--mp-top, 60px); bottom: 0; left: 0; right: 0;
  display: grid;
  grid-template-columns: 460px 1fr;
  background: var(--olive-deep);
}

/* ============ EDITOR ============ */
.editor {
  background:
    repeating-linear-gradient(
      0deg,
      transparent 0,
      transparent 2px,
      rgba(0,0,0,.04) 2px,
      rgba(0,0,0,.04) 3px
    ),
    linear-gradient(180deg, var(--olive-dark) 0%, var(--olive-deep) 100%);
  border-right: 2px solid var(--amber-dark);
  overflow-y: auto;
  overscroll-behavior: contain;   /* isolation du scroll, prévention reflows en cascade */
  padding: 16px 16px 80px 16px;
  color: var(--paper);
}


/* SECTIONS */
.ed-section {
  contain: layout;   /* isolation layout, prévention reflows globaux sur input */
  margin-bottom: 14px;
  border: 1px solid var(--khaki);
  background: rgba(20, 24, 12, .5);
}

.ed-section > summary, .ed-section > .panel-header {
  cursor: pointer;
  padding: 12px 14px;
  background: linear-gradient(90deg, var(--olive) 0%, var(--olive-dark) 100%);
  font-family: var(--f-stencil);
  font-size: 13px;
  letter-spacing: 2px;
  color: var(--amber);
  list-style: none;
  display: flex; align-items: center;
  border-bottom: 1px solid var(--amber-dark);
  min-height: 48px;
}
.ed-section > summary:hover { color: var(--paper-light); }

/* Panneau assistant METAR — découplé du tab-system (correctif 2) */
.metar-panel {
  contain: layout;
  margin-bottom: 14px;
  border: 1px solid var(--khaki);
  background: rgba(20, 24, 12, .5);
}
.metar-panel > summary {
  cursor: pointer;
  padding: 12px 14px;
  background: linear-gradient(90deg, var(--olive) 0%, var(--olive-dark) 100%);
  font-family: var(--f-stencil);
  font-size: 13px;
  letter-spacing: 2px;
  color: var(--amber);
  list-style: none;
  display: flex; align-items: center;
  border-bottom: 1px solid var(--amber-dark);
  user-select: none;
  min-height: 48px;
}
.metar-panel > summary::-webkit-details-marker { display: none; }
.metar-panel > summary:hover { color: var(--paper-light); }
.metar-panel > .ed-content { padding: 14px; }

.ed-content {
  padding: 14px;
  display: flex; flex-direction: column; gap: 14px;
}

/* FIELDS */
.ed-field { display: flex; flex-direction: column; gap: 5px; }
.ed-field label {
  font-family: var(--f-ui);
  font-weight: 700;
  font-size: 12px;
  letter-spacing: 1.8px;
  text-transform: uppercase;
  color: var(--amber);
  display: flex; align-items: center; gap: 6px;
}
.ed-field label::before {
  content: '';
  flex: none;
  width: 6px;
  height: 2px;
  background: var(--rust);
}

.ed-field input[type=text],
.ed-field input[type=date],
.ed-field input[type=number],
.ed-field textarea,
.ed-field select {
  background: var(--mp-field-bg);
  border: 1px solid var(--khaki);
  border-left: 3px solid var(--amber-dark);
  font-family: var(--f-field);
  font-size: 13px;
  color: var(--mp-field-fg);
  padding: 10px 11px;
  min-height: 44px;
  transition: all .15s;
  resize: vertical;
  width: 100%;
}
.ed-field input:focus,
.ed-field textarea:focus,
.ed-field select:focus {
  border-left-color: var(--red-stamp);
  box-shadow: 0 0 0 1px var(--amber);
}
.ed-field textarea { min-height: 70px; line-height: 1.4; }

.ed-field-row { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }

/* DYNAMIC LISTS */
.ed-list { display: flex; flex-direction: column; gap: 8px; }
.ed-list-item { display: flex; gap: 8px; }
.ed-list-item input,
.ed-list-item textarea { flex: 1; }
/* Chaque élément de liste est une case de plusieurs lignes : autant de lignes que son texte (1 à 6, puis défilement, renderList/fitListBox) */
.ed-list-item textarea { min-height: 44px; resize: none; overflow-y: auto; }

.ed-btn-icon {
  background: transparent;
  border: 1px solid var(--khaki-light);
  color: var(--paper-light);
  font-family: var(--f-ui);
  font-weight: 700;
  cursor: pointer;
  padding: 0 12px;
  transition: background .15s;
  font-size: 16px;
  line-height: 1;
  min-width: 44px;
  min-height: 44px;
  display: flex;
  align-items: center;
  justify-content: center;
}
/* × en filet : la rouille ne vient qu'au survol (comme le × des points du Route Planner) ; le bouton neutre (monter, descendre) garde son fond */
.ed-btn-icon:not(.neutral):hover { background: var(--rust); border-color: var(--red-faded); }
.ed-btn-icon:active { transform: translateY(1px); }

.ed-btn-add {
  background: transparent;
  border: 1px dashed var(--amber);
  color: var(--amber);
  font-family: var(--f-ui);
  font-weight: 700;
  letter-spacing: 1.5px;
  padding: 12px;
  min-height: 44px;
  cursor: pointer;
  font-size: 12px;
  text-transform: uppercase;
  transition: all .15s;
}
.ed-btn-add:hover { background: var(--olive); color: var(--paper-light); }
.ed-btn-add:active { transform: translateY(1px); }
.ac-th { position: static; margin: 0 0 10px; border: 1px solid var(--olive); }
.ac-th .tbm-cat .c { color: var(--amber); }
.ac-th .tbm-cat[aria-pressed="true"] .c { color: var(--paper-dark); }       /* --amber sur le bouton choisi (--olive) : 2,7 : 1 en cw-nato ; --paper-dark tient 3,5 à 7,4 : 1 dans les quatre thèmes */

/* « + Ajouter une chart » et « + Charts… » côte à côte, sur deux lignes quand la place manque */
.chart-adds { display: flex; gap: 8px; flex-wrap: wrap; }
.chart-adds > .ed-btn-add { flex: 1 1 160px; }

/* IMAGE UPLOAD */
.ed-img-zone {
  border: 1px dashed var(--khaki);
  background: rgba(0,0,0,.2);
  padding: 14px;
  text-align: center;
  cursor: pointer;
  font-family: var(--f-ui);
  font-weight: 700;
  font-size: 12px;
  color: var(--mp-text-2);
  text-transform: uppercase;
  letter-spacing: 1.5px;
  transition: all .15s;
  position: relative;
  min-height: 60px;
  display: flex;
  align-items: center;
  justify-content: center;
}
.ed-img-zone:hover, .ed-img-zone:focus-within {
  border-color: var(--amber);
  color: var(--amber);
}
.ed-img-zone.has-img {
  border-style: solid;
  border-color: var(--green-radar);
  color: var(--paper);
  padding: 0;
  min-height: 0;
}
.ed-img-zone.has-img img {
  width: 100%;
  height: auto;
  display: block;
  max-height: 280px;
  object-fit: contain;
  background: rgba(0,0,0,.15);
}
.ed-img-zone .img-rm {
  position: absolute;
  top: 6px; right: 6px;
  background: var(--rust);
  color: var(--paper-light);
  border: 1px solid var(--red-faded);
  width: 32px; height: 32px;
  cursor: pointer;
  font-weight: 700;
  display: flex; align-items: center; justify-content: center;
  font-family: var(--f-ui);
  font-size: 16px;
  line-height: 1;
  padding: 0;
}
.ed-img-zone .img-info {
  position: absolute;
  bottom: 6px; left: 6px;
  background: rgba(0,0,0,.7);
  color: var(--paper);
  font-family: var(--f-mono);
  font-size: 12px;
  letter-spacing: 1px;
  padding: 2px 6px;
}
.ed-img-zone input[type=file] { display: none; }

/* PHASE SELECTOR */
.phase-bar {
  display: grid;
  grid-template-columns: 44px 1fr 44px 44px 44px 44px;
  gap: 6px;
  padding: 10px;
  background: rgba(192, 137, 42, .12);
  border: 1px solid var(--amber-dark);
  margin-bottom: 14px;
  align-items: center;
}
.phase-bar button {
  height: 44px;
  background: var(--olive);
  border: 1px solid var(--khaki);
  color: var(--paper);
  font-family: var(--f-ui);
  font-weight: 700;
  font-size: 16px;
  cursor: pointer;
  transition: all .15s;
  display: flex;
  align-items: center;
  justify-content: center;
}
.phase-bar button:hover:not(:disabled) {
  background: var(--amber-dark);
  border-color: var(--amber);
}
.phase-bar button:active:not(:disabled) { transform: translateY(1px); }
.phase-bar button:disabled {
  opacity: .35;
  cursor: not-allowed;
}
.phase-bar button.danger { color: var(--red-faded); }
.phase-bar button.danger:hover:not(:disabled) {
  background: var(--rust);
  color: var(--paper-light);
  border-color: var(--red-faded);
}
.phase-indicator {
  text-align: center;
  font-family: var(--f-stencil);
  letter-spacing: 2px;
  color: var(--amber);
  font-size: 13px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.phase-indicator strong {
  color: var(--paper-light);
  font-size: 16px;
  font-weight: 700;
}

.phase-empty {
  padding: 30px 14px;
  text-align: center;
  color: var(--mp-text-2);
  font-family: var(--f-typewriter);
  font-style: italic;
  border: 1px dashed var(--khaki);
}

/* Phase / comm-plan editor card (used inside list editors) */
.ed-phase-card {
  border: 1px solid var(--khaki);
  background: rgba(0,0,0,.2);
  padding: 14px 12px 12px 12px;
  margin-top: 12px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  position: relative;
}
.ed-phase-card .phase-num {
  position: absolute;
  top: -10px; left: 12px;
  background: var(--amber-dark);
  color: var(--paper);
  font-family: var(--f-stencil);
  font-size: 12px;
  letter-spacing: 1px;
  padding: 2px 8px;
  border: 1px solid var(--amber);
}
.ed-phase-card .phase-rm {
  position: absolute;
  top: -10px; right: 8px;
  background: var(--rust);
  color: var(--paper-light);
  border: 1px solid var(--red-faded);
  cursor: pointer;
  padding: 2px 10px;
  font-family: var(--f-ui);
  font-weight: 700;
  font-size: 12px;
  letter-spacing: 1px;
  text-transform: uppercase;
  height: 22px;
  min-width: 60px;
}
.ed-phase-card .phase-rm:hover { background: var(--red-stamp); }

.ed-section .ui-note { padding: 6px 0; margin-top: 4px; }

/* ============ WING EDITOR (Phase 4) ============ */
.wing-fieldset {
  border: 1px solid var(--khaki);
  border-radius: 4px;
  padding: 12px;
  margin: 0 0 14px 0;
}
.wing-legend {
  font-family: var(--f-stencil);
  font-size: 12px;
  letter-spacing: .08em;
  color: var(--mp-text-2);
  padding: 0 6px;
  text-transform: uppercase;
}
.wing-hint {
  font-family: var(--f-typewriter);
  font-size: 12px;
  color: var(--mp-text-2);
  font-weight: normal;
  font-style: italic;
}
.wing-logo-zone {
  min-height: 80px;
}
/* Aircraft tags */
.wing-aircraft-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  align-items: center;
}
.wing-ac-tag {
  background: var(--olive);
  color: var(--paper-light);
  font-family: var(--f-typewriter);
  font-size: 12px;
  padding: 2px 6px;
  border-radius: 3px;
  display: flex;
  align-items: center;
  gap: 4px;
}
.wing-ac-tag button {
  background: none;
  border: none;
  color: var(--paper-light);
  cursor: pointer;
  padding: 0;
  font-size: 12px;
  line-height: 1;
  opacity: .7;
}
.wing-ac-tag button:hover { opacity: 1; }
.wing-ac-add-row {
  display: flex;
  gap: 6px;
  margin-top: 4px;
}
.wing-ac-add-row input {
  flex: 1;
}
.wing-ac-add-row button {
  white-space: nowrap;
}
/* Size counter */
.wing-size-counter {
  font-family: var(--f-typewriter);
  font-size: 12px;
  color: var(--mp-text-2);
  text-align: right;
  padding: 4px 2px 0;
}
.wing-size-counter.warn { color: #e8b840; opacity: 1; }
.ed-field input.bad { border-color: var(--mp-warn); color: var(--mp-warn); }

/* id field invalid: spaces or slashes detected */
.wing-id-warning {
  border-color: #e8b840 !important;
  box-shadow: 0 0 0 2px rgba(232,184,64,.25) !important;
}
/* Logo zone busy during async compression */
.wing-logo-loading {
  opacity: .45;
  cursor: wait !important;
  pointer-events: none;
}

/* ── Wing read-only panel (P1.B) ── */
.wing-ro-info {
  margin-bottom: 12px;
}
.wing-ro-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  background: rgba(0,0,0,.2);
  border: 1px solid var(--khaki);
  border-radius: 4px;
}
.wing-ro-logo {
  width: 56px; height: 56px;
  object-fit: contain;
  flex-shrink: 0;
  background: rgba(0,0,0,.1);
  border-radius: 3px;
}
.wing-ro-text {
  flex: 1;
  min-width: 0;
}
.wing-ro-name {
  font-family: var(--f-stencil);
  font-size: 13px;
  letter-spacing: 2px;
  color: var(--amber);
  text-transform: uppercase;
}
.wing-ro-full {
  font-family: var(--f-typewriter);
  font-size: 12px;
  color: var(--paper-dark);
  margin-top: 2px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.wing-ro-meta {
  font-family: var(--f-ui);
  font-size: 12px;
  font-weight: 500;
  letter-spacing: 1px;
  color: var(--mp-text-2);
  margin-top: 3px;
  text-transform: uppercase;
}
.wing-hq-note { text-align: center; padding: 6px 0; border-top: 1px dotted var(--khaki); margin-top: 8px; }

/* ============ PREVIEW ============ */
.preview-wrap {
  overflow: auto;
  overscroll-behavior: contain;   /* isolation du scroll, prévention reflows en cascade */
  background: var(--olive-deep);
  padding: 30px 20px 60px 20px;
}
/* la zone défilante prend le focus au clavier (le navigateur la rend focalisable) : le même contour que le reste */
.preview-wrap:focus-visible { outline: 2px solid var(--amber); outline-offset: 2px; }
/* La saisie sur place (lot mp-bg-saisie) : rien n'entre dans #preview ; le contour, le ✎, les champs, l'infobulle et le bouton du téléphone sont posés dans .preview-wrap, au-dessus de l'aperçu, puis retirés */
.preview-wrap { position: relative; }
#preview [data-bgk="t"], #preview [data-bgk="m"] { cursor: text; }
#preview [data-bgk="ed"] { cursor: pointer; }
.bge-box { position: absolute; z-index: 5; border: 2px dashed #c0892a; pointer-events: none; box-sizing: border-box; border-radius: 2px; }
.bge-box.on { border-style: solid; border-radius: 0; }
.bge-box.follow { border-style: solid; background: rgba(192,137,42,.14); }
.bgv { position: absolute; z-index: 5; display: flex; flex-wrap: wrap; justify-content: center; gap: 4px; opacity: 0; pointer-events: none; }
#preview-wrap:hover .bgv, .bgv:focus-within { opacity: 1; }
.bgv button { min-height: 26px; padding: 0 7px; background: #fbf1d2; color: #5f430c; border: 1px dashed #c0892a; border-radius: 2px; font: 500 12px/1 var(--f-ui); letter-spacing: .3px; cursor: pointer; pointer-events: auto; }
.bgv button:hover, .bgv button:focus-visible { background: #c0892a; color: #14130f; border-style: solid; outline: none; }
.bge-pen { position: absolute; top: 3px; right: 6px; color: #c0892a; font: 700 16px/1 var(--f-ui); }
.bge-ed { position: absolute; z-index: 6; display: flex; gap: 6px; box-sizing: border-box; }
.bge-ed input, .bge-ed textarea { flex: 1 1 0; min-width: 0; height: 100%; box-sizing: border-box; margin: 0; padding: 0 4px; border: 0; border-radius: 0; outline: none; background: #fbf1d2; color: #14130f; text-transform: none; box-shadow: inset 0 -2px 0 #c0892a, 0 0 0 1px rgba(192,137,42,.55); }
.bge-ed textarea { resize: none; padding-top: 0; padding-bottom: 0; white-space: pre-wrap; overflow: hidden; }
.bge-tip { position: absolute; z-index: 6; background: #14130f; color: #f1ecdf; border: 1px solid #c0892a; font: 500 12px/1.2 var(--f-ui); letter-spacing: .5px; padding: 4px 7px; white-space: nowrap; pointer-events: none; }
.bge-go { position: absolute; z-index: 6; min-height: 48px; padding: 0 18px; background: #c0892a; color: #14130f; border: 0; border-radius: 0; font: 700 13px/1 var(--f-ui); letter-spacing: 1.5px; text-transform: uppercase; white-space: nowrap; box-shadow: 0 4px 14px rgba(0,0,0,.5); cursor: pointer; }
.bge-go:focus-visible { outline: 2px solid #f1ecdf; outline-offset: 2px; }
#editor .bge-flash { outline: 2px solid #c0892a !important; outline-offset: 1px; }
@media print { .bgv, .bge-box, .bge-ed, .bge-tip, .bge-go { display: none !important; } }
/* Le briefing sur toute la fenêtre (lot mp-bg-plein-ecran) : le bouton est un frère de .preview-wrap, hors de #preview (aucun export, aucune impression, aucun kneeboard ne le porte) ; il se pose sur la zone de l'aperçu dans la grille (hors flux : il ne prend aucune cellule),
   en haut à gauche à 12 px de ses bords, et ne défile pas avec les pages. Même dessin que celui du Datacard Generator (barre Leaflet : 34 px dehors tout, 44 au doigt) ; la bordure de focus est celle de la charte. */
.bg-full-btn { position: absolute; grid-column: 1; grid-row: 1; left: 12px; top: 12px; z-index: 30; box-sizing: border-box; width: 34px; height: 34px; padding: 0; margin: 0;
  display: flex; align-items: center; justify-content: center; background: #fff; background-clip: padding-box; color: #1f1c16; border: 2px solid rgba(0,0,0,.2); border-radius: 4px;
  box-shadow: 0 1px 5px rgba(0,0,0,.65); cursor: pointer; }
.bg-full-btn:hover { background: #f4f4f4; background-clip: padding-box; }
.bg-full-btn[aria-pressed="true"], .bg-full-btn[aria-pressed="true"]:hover { background: var(--amber); background-clip: padding-box; }
.bg-full-btn:focus-visible { outline: 2px solid var(--amber); outline-offset: 2px; }
.bg-full-btn svg { display: block; width: 18px; height: 18px; flex: none; }
@media (pointer: coarse) { .bg-full-btn { width: 44px; height: 44px; } }
@media (min-width: 1024px) {
  .bg-full-btn { grid-column: 3; }
  body.bg-full .app.ui-cols { grid-template-columns: 0 0 minmax(0, 1fr); }
  body.bg-full #editor, body.bg-full .ui-vsplit { display: none; }
}
@media (max-width: 1023.98px) {
  body:not([data-active-tab="preview"]) .bg-full-btn { display: none; }
  body.bg-full #tab-bar { display: none; }
  body.bg-full .app { bottom: 0; }
}
@media print { .bg-full-btn { display: none !important; } }
/* 4,5 : 1 sur le papier du thème principal (C14) : la classification et la modulation, un ton plus foncé ; les autres thèmes ont déjà leurs encres */
body[data-theme="cw-nato"] .page :is(.p-header .p-title .p-classif, .p-footer .p-classif-foot) { color: #8f2a1c; border-color: #8f2a1c; }
body[data-theme="cw-nato"] .page .radio-summary .radio-mod { color: #3d4427; }
/* la page commence sous le bouton (12 + le bouton + 8) là où il la couvrirait : applyPreviewScale pose .fb-clear */
@media screen { .preview-wrap.fb-clear { padding-top: 54px; } }
@media screen and (pointer: coarse) { .preview-wrap.fb-clear { padding-top: 64px; } }

/* PAGES */
/* Le document garde sa taille de base (14 px) : il ne suit pas celle de l'interface */
.page {
  font-size: 14px;
  width: 794px;
  height: 1123px;           /* A4 figée — plus de min-height */
  max-height: 1123px;
  margin: 0 auto 30px auto;
  background: var(--page-bg);
  background-image: var(--kraft-bg);
  background-size: 100% 100%;
  background-repeat: no-repeat;
  background-position: top left;
  color: var(--ink);
  position: relative;
  box-shadow: 0 8px 24px rgba(0,0,0,.5), 0 2px 4px rgba(0,0,0,.3);
  padding: 28px 36px 50px 36px;  /* bottom 60→50px pour mieux placer le footer */
  overflow: hidden;
  -webkit-print-color-adjust: exact;
  print-color-adjust: exact;
}

.page::before, .page::after {
  content: '';
  position: absolute;
  width: 22px; height: 22px;
  border: 2px solid var(--ink-faded);
  pointer-events: none;
}
.page::before { top: 8px; left: 8px; border-right: none; border-bottom: none; }
.page::after { bottom: 8px; right: 8px; border-left: none; border-top: none; }

/* PAGE HEADER */
.p-header {
  display: grid;
  grid-template-columns: 70px 1fr 70px;
  align-items: center;
  gap: 16px;
  padding-bottom: 12px;
  border-bottom: 3px double var(--ink-faded);
  margin-bottom: 18px;
}
.p-header .p-header-logo {
  width: 64px; height: 64px;
  /* FIX Bug B : <img> sans object-fit (html2canvas le rend mal), centré et
     contenu dans sa boîte par max-width/max-height. Pas de background-image :
     html2canvas peint une image de fond à sa taille CSS, puis l'échelle de l'export PNG
     (2 000 px de large, ≈ 2,52) l'agrandit — logo flou. Une <img> est dessinée depuis sa
     source pleine résolution. */
  display: flex;
  align-items: center;
  justify-content: center;
}
.p-header .p-header-logo img {
  max-width: 100%; max-height: 100%;
  width: auto; height: auto;
  filter: contrast(1.05);
}
.p-header .p-title { text-align: center; }
.p-header .p-title .p-classif {
  font-family: var(--f-stencil);
  letter-spacing: 6px;
  font-size: 11px;
  color: var(--red-stamp);
  border: 2px solid var(--red-stamp);
  padding: 2px 10px;
  display: inline-block;
  margin-bottom: 6px;
}
.p-header .p-title h1 {
  font-family: var(--f-stencil);
  font-size: 28px;
  letter-spacing: 4px;
  color: var(--ink);
  font-weight: 700;
}
.p-header .p-title .p-sub {
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 11px;
  letter-spacing: 3px;
  color: var(--ink-faded);
  margin-top: 2px;
  text-transform: uppercase;
}

/* SECTION BANNER */
.p-section {
  background: var(--olive-dark);
  color: var(--paper-light);
  font-family: var(--f-stencil);
  font-size: 16px;
  letter-spacing: 5px;
  text-align: center;
  padding: 8px 12px;
  border-top: 2px solid var(--amber-dark);
  border-bottom: 2px solid var(--amber-dark);
  margin-bottom: 14px;
}
.p-section::before, .p-section::after {
  content: '◆';
  color: var(--amber);
  margin: 0 12px;
  font-size: 10px;
  vertical-align: middle;
}

.p-subsection {
  background: var(--khaki);
  color: var(--paper-light);
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 13px;
  letter-spacing: 3px;
  text-align: center;
  padding: 5px 10px;
  margin: 14px 0 8px 0;
  border-left: 4px solid var(--amber-dark);
  border-right: 4px solid var(--amber-dark);
  text-transform: uppercase;
}
/* Cold War OTAN : les bandeaux de l'aperçu, crème sur olive foncé (le kaki d'origine ne tenait que 3,2 : 1) ; les trois autres thèmes passent déjà */
body[data-theme="cw-nato"] .p-subsection { background: #3a3a22; color: #f0e8d6; }

.p-body {
  font-family: var(--f-typewriter);
  font-size: 13px;
  line-height: 1.65;
  color: var(--ink);
}
.p-body p { margin-bottom: 10px; text-align: justify; }

/* Une valeur saisie dans une case de plusieurs lignes, ou un élément de liste : le retour à la ligne tapé se voit (aperçu, exports, impression) ; une valeur d'une ligne s'affiche comme avant */
.p-ml { white-space: pre-line; }

/* BULLETS */
.p-bullets { list-style: none; padding-left: 4px; }
.p-bullets li {
  padding: 4px 0 4px 24px;
  position: relative;
  border-bottom: 1px dotted var(--paper-edge);
}
.p-bullets li:last-child { border-bottom: none; }
.p-bullets li::before {
  content: '✓';
  position: absolute;
  left: 4px; top: 4px;
  color: var(--olive);
  font-weight: 700;
  font-size: 14px;
}

.p-bullets-num { list-style: none; padding: 0; counter-reset: stepcount; }
.p-bullets-num li {
  padding: 3px 0 3px 32px;
  position: relative;
  counter-increment: stepcount;
}
.p-bullets-num li::before {
  content: counter(stepcount, decimal-leading-zero);
  position: absolute;
  left: 4px; top: 3px;
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 11px;
  color: var(--rust);
  background: var(--paper-light);
  border: 1px solid var(--khaki);
  padding: 0 4px;
  letter-spacing: 1px;
}

/* IMAGE FRAME */
.p-imgframe {
  border: 2px solid var(--ink-faded);
  padding: 5px;
  background: rgba(0,0,0,.05);
  margin: 10px 0;
  position: relative;
}
.p-imgframe::before {
  content: attr(data-label);
  position: absolute;
  top: -10px; left: 10px;
  background: var(--paper);
  padding: 0 6px;
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 10px;
  letter-spacing: 2px;
  color: var(--ink-faded);
  text-transform: uppercase;
}
/* Le libellé d'un encadré en vrai nœud (le titre d'une photo du brief rapide, une valeur à saisir sur place) : le même dessin que ::before, que data-bgl éteint ; les exports le retirent (bgStripMarks) */
.p-imgframe[data-bgl]::before { content: none; }
.p-imglab {
  box-sizing: content-box;   /* comme un ::before : la boîte (largeur automatique = texte + rembourrage) est la même */
  position: absolute;
  top: -10px; left: 10px;
  background: var(--paper);
  padding: 0 6px;
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 10px;
  letter-spacing: 2px;
  color: var(--ink-faded);
  text-transform: uppercase;
}
.p-imgframe img {
  display: block;
  max-width: 100%;
  width: auto;
  height: auto;
  max-height: 200mm;   /* élargi vs original 190mm, marge de sécurité vs débordement A4 */
  margin: 0 auto;   /* centrage horizontal */
}
.p-imgframe.empty {
  background:
    linear-gradient(135deg, transparent 49%, var(--khaki) 49%, var(--khaki) 51%, transparent 51%),
    linear-gradient(45deg, transparent 49%, var(--khaki) 49%, var(--khaki) 51%, transparent 51%);
  background-size: 40px 40px;
  background-color: rgba(0,0,0,.04);
  min-height: 280px;
  display: flex; align-items: center; justify-content: center;
}
.p-imgframe.empty::after {
  content: attr(data-empty-label);
  font-family: var(--f-stencil);
  letter-spacing: 4px;
  color: var(--khaki);
  font-size: 14px;
  background: var(--paper);
  padding: 8px 16px;
}

/* FOOTER */
.p-footer {
  position: absolute;
  bottom: 16px; left: 36px; right: 36px;
  display: flex; justify-content: space-between;
  align-items: center;
  border-top: 1px solid var(--ink-faded);
  padding-top: 6px;
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 10px;
  letter-spacing: 2px;
  color: var(--ink-faded);
  text-transform: uppercase;
}
.p-footer .p-classif-foot {
  color: var(--red-stamp);
  letter-spacing: 4px;
  font-family: var(--f-stencil);
  font-weight: 700;
}

/* THREAT CHIPS */
.threat-chip {
  display: inline-block;
  font-family: var(--f-stencil);
  font-size: 11px;
  letter-spacing: 3px;
  padding: 4px 12px;
  border: 2px solid;
  text-transform: uppercase;
  vertical-align: middle;
}
/* Faible — vert */
.threat-chip.t-faible  { color: #1a4d1a; border-color: #2d6e2d; background: #c8e6c9; }
/* Modéré — orange vif */
.threat-chip.t-modere  { color: #7a3a00; border-color: #d06000; background: #ffe0b2; }
/* Élevé  — rouge */
.threat-chip.t-eleve   { color: #fff;    border-color: #7b0000; background: #b71c1c; }

/* PHASE TITLE BLOCK */
.phase-title {
  font-family: var(--f-stencil);
  font-size: 17px;
  letter-spacing: 3px;
  color: var(--olive-dark);
  border-bottom: 1px solid var(--ink-faded);
  padding-bottom: 4px;
  margin-bottom: 8px;
  display: flex; align-items: center; flex-wrap: wrap; gap: 10px;
}
.phase-num-tag {
  background: var(--olive-dark);
  color: var(--amber);
  padding: 2px 8px;
  font-size: 12px;
  letter-spacing: 2px;
}

.phase-block {
  margin-bottom: 14px;
  padding: 8px 10px;
  background: rgba(255,255,255,.18);
  border-left: 3px solid var(--olive);
}
.phase-block-label {
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 11px;
  letter-spacing: 2px;
  color: var(--rust);
  text-transform: uppercase;
  margin-bottom: 4px;
}

.p-2col { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
.p-2col > div { min-width: 0; }

/* METAR */
.metar-line {
  font-family: var(--f-mono);
  font-size: 14px;
  letter-spacing: 1px;
  background: var(--olive-deep);
  color: #b3d99b;
  padding: 10px 14px;
  border-left: 4px solid var(--green-radar);
  border-right: 4px solid var(--green-radar);
  margin: 4px 0;
  word-break: break-all;
}
.metar-line::before { content: '> '; color: var(--amber); }

/* RADIO */

.txt-small { font-size: 11px; color: var(--ink-faded); }

/* ============ SUB-TASKS in preview ============ */
.p-subtasks {
  list-style: none;
  padding-left: 20px;
  margin-top: 4px;
  counter-reset: subtask;
}
.p-subtasks li {
  padding: 2px 0 2px 22px;
  position: relative;
  border-bottom: none;
  font-size: 12px;
  color: var(--ink-faded);
  counter-increment: subtask;
}
.p-subtasks li::before {
  content: counter(subtask, lower-alpha) ')';
  position: absolute;
  left: 0;
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 11px;
  color: var(--olive);
  letter-spacing: 1px;
}

/* ============ REORDER buttons in editor lists ============ */
.ed-list-item { align-items: flex-start; }
.ed-list-move {
  display: flex;
  flex-direction: column;
  gap: 2px;
  flex-shrink: 0;
}
.ed-btn-move {
  background: var(--olive-dark);
  border: 1px solid var(--khaki);
  color: var(--mp-text-2);
  font-size: 16px;
  line-height: 1;
  cursor: pointer;
  padding: 0;
  width: 44px;
  height: 44px;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all .12s;
}
.ed-btn-move:hover:not(:disabled) {
  background: var(--amber-dark);
  color: var(--paper);
  border-color: var(--amber);
}
.ed-btn-move:disabled { opacity: .3; cursor: not-allowed; }
.ed-btn-move:active:not(:disabled) { transform: translateY(1px); }

/* Sub-task items in editor */
.ed-subtask-wrap {
  margin-top: 6px;
  padding-left: 12px;
  border-left: 2px solid var(--olive-dark);
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.ed-subtask-row {
  display: flex;
  gap: 6px;
}
.ed-subtask-row input { flex: 1; font-size: 12px; }
.ed-btn-subtask-add {
  font-family: var(--f-ui);
  font-weight: 700;
  font-size: 12px;
  letter-spacing: 1px;
  text-transform: uppercase;
  background: transparent;
  border: 1px dashed var(--olive);
  color: var(--olive);
  cursor: pointer;
  padding: 5px 10px;
  margin-top: 4px;
  transition: all .12s;
}
.ed-btn-subtask-add:hover { background: var(--olive-dark); color: var(--paper); }

/* Phase bar with reorder buttons */
.phase-bar {
  display: grid;
  grid-template-columns: 44px 1fr 44px 44px 44px 44px 44px 44px;
  gap: 6px;
}

.empty-placeholder {
  font-family: var(--f-typewriter);
  font-style: italic;
  color: var(--mp-text-2);
  padding: 10px 0;
  border: 1px dashed var(--khaki);
  text-align: center;
  margin: 6px 0;
  font-size: 12px;
}

/* ============ RADIO SUMMARY (page 3) ============ */
.radio-summary {
  width: 100%;
  border-collapse: collapse;
  font-family: var(--f-typewriter);
  font-size: 12px;
  margin: 4px 0;
}
.radio-summary tr { border-bottom: 1px dotted var(--paper-edge); }
.radio-summary tr:last-child { border-bottom: none; }
.radio-summary th {
  text-align: left;
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 11px;
  letter-spacing: 1.5px;
  color: var(--rust);
  text-transform: uppercase;
  padding: 4px 8px 4px 4px;
  white-space: nowrap;
  width: 1%;
}
.radio-summary td {
  padding: 4px 4px;
  text-align: right;
}
.radio-summary .radio-cr {
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 10px;
  letter-spacing: 1.2px;
  text-transform: uppercase;
  text-align: center;
  white-space: nowrap;
  color: var(--olive);
  padding: 4px 6px;
}
.radio-summary .radio-freq {
  font-family: var(--f-mono);
  font-weight: 700;
  letter-spacing: 1px;
  color: var(--ink);
}
.radio-summary .radio-mod {
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 10px;
  letter-spacing: 1.5px;
  color: var(--olive);
  margin-left: 6px;
  display: inline-block;
  padding: 1px 5px;
  background: rgba(74, 82, 48, .15);
  border: 1px solid var(--paper-edge);
}

/* ============ RADIO TABLE (annexe per aircraft) ============ */
.radio-block {
  margin-bottom: 12px;
}
.radio-block-name {
  font-family: var(--f-stencil);
  font-size: 14px;
  letter-spacing: 3px;
  color: var(--olive-dark);
  background: var(--paper-light);
  padding: 4px 10px;
  border-left: 3px solid var(--rust);
  border-bottom: 1px solid var(--paper-edge);
}
.radio-channel-table {
  width: 100%;
  border-collapse: collapse;
  font-family: var(--f-mono);
  font-size: 11px;
  margin-top: 2px;
}
.radio-channel-table tr { border-bottom: 1px dotted var(--paper-edge); }
.radio-channel-table tr:last-child { border-bottom: none; }
.radio-channel-table td {
  padding: 3px 6px;
  vertical-align: middle;
}
.radio-channel-table .ch-num {
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 10px;
  letter-spacing: 2px;
  color: var(--rust);
  background: var(--paper-light);
  width: 1%;
  white-space: nowrap;
  text-align: center;
}
.radio-channel-table .ch-freq {
  font-weight: 700;
  letter-spacing: 1px;
  color: var(--ink);
  width: 1%;
  white-space: nowrap;
}
.radio-channel-table .ch-mod {
  width: 1%;
  white-space: nowrap;
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 10px;
  color: var(--olive);
  letter-spacing: 1px;
}
.radio-channel-table .ch-label {
  font-family: var(--f-typewriter);
  font-size: 11px;
  color: var(--ink-faded);
  letter-spacing: 0.5px;
}

/* ============ GUEST SQUADRON badge (no logo) ============ */
.squadron-logo-guest {
  width: 38px; height: 38px;
  flex-shrink: 0;
  background: var(--olive-dark);
  border: 2px solid var(--khaki);
  display: flex; align-items: center; justify-content: center;
  font-family: var(--f-stencil);
  font-size: 10px;
  letter-spacing: 1px;
  color: var(--amber);
}
.squadron-grid .squadron-logo-guest {
  width: 32px; height: 32px;
  font-size: 8px;
}

/* Extended squadron chip with sub-group */
.squadron-chip .sq-sub {
  padding: 5px 10px;
  color: var(--olive-dark);
  font-style: italic;
  border-right: 1px solid var(--paper-edge);
  font-family: var(--f-typewriter);
  font-weight: 400;
  font-size: 11px;
  letter-spacing: 0.5px;
  text-transform: none;
}

/* ============ EDITOR — canal custom toggle ============ */
.ed-channel-row {
  display: grid;
  grid-template-columns: 44px 56px 1fr 44px;
  gap: 5px;
  align-items: start;
  margin-bottom: 4px;
}
.ed-channel-row.custom-mode {
  grid-template-columns: 44px 56px 1fr 1fr 58px 44px;
}
.ed-ch-toggle {
  font-family: var(--f-ui);
  font-weight: 700;
  font-size: 12px;
  letter-spacing: 1px;
  text-transform: uppercase;
  background: var(--olive);
  color: var(--paper-light);
  border: 1px solid var(--khaki);
  cursor: pointer;
  min-height: 44px;
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all .15s;
  line-height: 1.1;
  text-align: center;
  padding: 2px 3px;
}
.ed-ch-toggle:hover { background: var(--amber-dark); border-color: var(--amber); }
.ed-ch-toggle:active { transform: translateY(1px); }
.ed-ch-toggle.is-custom {
  background: var(--rust);
  color: var(--paper-light);
  border-color: var(--red-faded);
}
.ed-ch-toggle.is-custom:hover { background: var(--red-stamp); }

/* Radio table rows for custom freqs (dim the ch-label) */
.radio-channel-table .ch-custom-label {
  font-family: var(--f-typewriter);
  font-size: 11px;
  color: var(--ink-faded);
  font-style: italic;
}

/* Guest squadron fields in phase editor */
.ed-guest-fields {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 10px;
  background: rgba(122, 58, 32, .08);
  border: 1px dashed var(--rust);
  margin-top: 2px;
}

@@METAR_CSS@@


@media (max-width: 719.98px) {
  .ed-channel-row.custom-mode {
    grid-template-columns: 44px 52px 1fr 50px 44px;
  }
}
/* Ligne aérodrome structuré (Partie 1 — 10B-lite) */
.ed-airfield-row {
  display: grid;
  grid-template-columns: 56px auto 1fr 52px auto 44px;
  gap: 6px;
  margin-bottom: 6px;
  align-items: center;
}
/* Tablette portrait et + (720 px et plus) : on NE surcharge PAS .ed-airfield-row
   → la grille desktop "56px auto 1fr 52px auto 36px" s'applique = tout sur UNE ligne. */
@media (max-width: 719.98px) {
  .ed-airfield-row {
    grid-template-columns: 56px auto 1fr auto;
    grid-template-areas:
      "icao farp name rm"
      "rwy  atc  atc  atc";
    gap: 6px 8px;
  }
  .ed-airfield-row .af-icao       { grid-area: icao; }
  .ed-airfield-row .af-farp-check { grid-area: farp; }
  .ed-airfield-row .af-name       { grid-area: name; }
  .ed-airfield-row .af-rm         { grid-area: rm;  justify-self: end; }
  .ed-airfield-row .af-rwy        { grid-area: rwy; }
  .ed-airfield-row .af-atc-check  { grid-area: atc; justify-self: start; }
  .ed-airfield-row .af-icao,
  .ed-airfield-row .af-name,
  .ed-airfield-row .af-rwy        { min-width: 0; }
}
.af-farp-check, .af-atc-check {
  display: flex;
  align-items: center;
  gap: 4px;
  font-family: var(--f-ui);
  font-size: 12px;
  text-transform: uppercase;
  color: var(--amber);
  cursor: pointer;
  white-space: nowrap;
}

.ed-radio-item-row {
  display: grid;
  grid-template-columns: 28px 1.5fr 1fr 70px 44px; /* 2b : colonne checkbox overview */
  gap: 6px;
  margin-bottom: 6px;
  align-items: center;
}
.ed-radio-item-row input,
.ed-radio-item-row select {
  min-width: 0;
}
/* Case à cocher overview (2b) */
.ri-overview-check {
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.ed-radio-block {
  border: 1px dashed var(--khaki);
  padding: 8px;
  margin-bottom: 8px;
  background: rgba(0,0,0,.12);
}
.ed-radio-block-head {
  display: flex;
  gap: 6px;
  margin-bottom: 6px;
}
.ed-radio-block-head input {
  flex: 1;
  background: var(--mp-field-bg) !important;
  color: var(--mp-field-fg);
  border-left-color: var(--amber) !important;
  font-weight: 400;
  letter-spacing: 1px;
}
/* Le nom de la radio (liste ou champ de texte) à gauche, le × à droite, sur la même ligne */
.ed-radio-name { flex: 1; min-width: 0; }
.ed-radio-block-head .ed-btn-icon { flex: none; }
.ed-channels-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-bottom: 6px;
}
.ed-channel-row input,
.ed-channel-row select { min-width: 0; }

.ed-btn-add-sm {
  padding: 6px 10px;
  min-height: 36px;
  font-size: 12px;
}

/* Mobile: tighter rows */
@media (max-width: 719.98px) {
  .ed-radio-item-row {
    grid-template-columns: 1fr 80px 60px 44px;
  }
}
/* Au doigt, à partir de 720 px : la colonne de la case « aperçu » prend la zone de toucher de 44 px (la case garde ses 16 px) */
@media (pointer: coarse) and (min-width: 720px) {
  .ed-radio-item-row:not(.s-row) { grid-template-columns: 44px 1.5fr 1fr 70px 44px; }
}
.menace-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 6px;
  margin: 6px 0;
}
.menace-cell {
  background: rgba(122, 58, 32, .08);
  border: 1px solid var(--paper-edge);
  border-left: 3px solid var(--rust);
  padding: 5px 10px;
  font-size: 12px;
  /* v2.4.0 — une ligne par catégorie : le nom (colonne fixe) puis les menaces */
  display: flex;
  align-items: flex-start;
  gap: 8px;
}
.menace-cell strong {
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 11px;
  letter-spacing: 2px;
  color: var(--rust);
  text-transform: uppercase;
  flex: 0 0 var(--menace-name-w, 124px);
  white-space: nowrap;
}
.menace-cell .menace-val {
  flex: 1 1 0;
  min-width: 0;
  overflow-wrap: anywhere;
}

/* SQUADRON CHIP (on phase pages, just under section title) */
.squadron-chip {
  /* FIX Bug C : display flex + width fit-content au lieu de inline-flex
     pour contourner un bug html2canvas qui peint la bordure mais pas le contenu
     quand inline-flex + overflow:hidden sont combinés */
  display: flex;
  width: fit-content;
  align-items: center;
  gap: 0;
  border: 2px solid var(--olive-dark);
  background: var(--paper-light);
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 11px;
  letter-spacing: 2px;
  text-transform: uppercase;
  margin: 0 0 8px 0;
  overflow: hidden;
}
.squadron-chip .sq-id {
  background: var(--olive-dark);
  color: var(--amber);
  padding: 5px 10px;
  letter-spacing: 3px;
}
.squadron-chip .sq-cs {
  padding: 5px 10px;
  color: var(--rust);
  border-right: 1px solid var(--paper-edge);
}
.squadron-chip .sq-ac {
  padding: 5px 10px;
  color: var(--ink-faded);
  font-family: var(--f-mono);
  font-weight: 500;
  font-size: 11px;
  letter-spacing: 1px;
  text-transform: none;
}

/* SQUADRON GRID on Mission Overview page */
.squadron-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 6px 0;
}
/* All cells always the same width — 3 per row, regardless of total count.
   Formula: (100% - 2 gaps) / 3  →  (100% - 16px) / 3 */
.squadron-cell {
  flex: 0 0 calc(33.333% - 5.334px);
  min-width: 0;
}
.squadron-cell {
  display: flex;
  align-items: center;
  gap: 10px;
  background: rgba(74, 82, 48, .12);
  border: 1px solid var(--paper-edge);
  border-left: 3px solid var(--olive);
  padding: 6px 10px;
  font-size: 12px;
  min-width: 0;
}
.squadron-cell .squadron-logo-sm {
  width: 38px;
  height: 38px;
  /* FIX Bug B : <img> sans object-fit, centrée dans sa boîte (voir .p-header-logo) */
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.squadron-cell .squadron-logo-sm img {
  max-width: 100%; max-height: 100%;
  width: auto; height: auto;
}
.squadron-cell .squadron-info { flex: 1; min-width: 0; overflow: hidden; }
.squadron-cell .squadron-info strong {
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 11px;
  letter-spacing: 1.5px;
  color: var(--olive-dark);
  text-transform: uppercase;
  display: block;
  margin-bottom: 1px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.squadron-cell .squadron-aircraft {
  font-family: var(--f-mono);
  font-size: 10px;
  color: var(--ink-faded);
  letter-spacing: 0.5px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.squadron-cell .squadron-phases {
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 10px;
  letter-spacing: 1.5px;
  color: var(--rust);
  text-transform: uppercase;
  margin-top: 1px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
/* All cells are compact (always 3-col) */
.squadron-grid .squadron-cell {
  padding: 6px 8px;
  gap: 8px;
}
.squadron-grid .squadron-cell .squadron-logo-sm {
  width: 32px;
  height: 32px;
}

/* ============ IMAGE PAGES (dedicated) ============ */
.p-img-page-grid {
  display: flex;
  flex-direction: column;
  gap: 20px;
}
/* 2 images empilées — hauteur réduite pour tenir sur la page */
.p-img-page-grid.stacked-two .p-img-block img {
  max-height: 88mm;
}
.p-img-block {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.p-img-block-title {
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 12px;
  letter-spacing: 2px;
  text-transform: uppercase;
  color: var(--rust);
  border-bottom: 1px solid var(--paper-edge);
  padding-bottom: 4px;
}
.p-img-block img {
  /* Le cadre s'adapte à l'image (pas l'inverse) — centré horizontalement */
  display: block;
  max-width: 100%;
  width: auto;
  height: auto;
  max-height: 190mm;
  margin: 0 auto;
  border: 1px solid var(--paper-edge);
}
.p-img-block-caption {
  font-family: var(--f-typewriter);
  font-size: 11px;
  color: var(--ink-faded);
  font-style: italic;
  line-height: 1.3;
  border-top: 1px dotted var(--paper-edge);
  padding-top: 4px;
}
.p-annexe-caption {
  font-family: var(--f-typewriter);
  font-size: 12px;
  color: var(--ink);
  margin-top: 8px;
  padding: 0 4mm;
  line-height: 1.4;
}

/* ============ EDITOR — phase images list ============ */
/* padding-top = débord de l'étiquette numérotée (10 px) + 2 px : elle ne mord plus sur l'intitulé au-dessus */
.ed-img-list { display: flex; flex-direction: column; gap: 14px; padding-top: 12px; }
.ed-img-card {
  border: 1px solid var(--khaki);
  background: rgba(0,0,0,.15);
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  position: relative;
}
.ed-img-card-num {
  position: absolute;
  top: -10px; left: 10px;
  background: var(--olive);
  color: var(--paper);
  font-family: var(--f-stencil);
  font-size: 12px;
  letter-spacing: 1px;
  padding: 2px 8px;
  border: 1px solid var(--khaki);
}
.ed-img-card-rm {
  position: absolute;
  top: -10px; right: 8px;
  background: var(--rust);
  color: var(--paper-light);
  border: 1px solid var(--red-faded);
  cursor: pointer;
  padding: 2px 10px;
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 12px;
  text-transform: uppercase;
}
.ed-img-card-rm:hover { background: var(--red-stamp); }

/* STAMPS */
.stamp-classif {
  transform: rotate(-9deg);
  border: 4px solid var(--red-stamp);
  color: var(--red-stamp);
  font-family: var(--f-stencil);
  font-size: 18px;
  letter-spacing: 4px;
  padding: 6px 16px;
  opacity: .55;
  text-align: center;
  background: rgba(255,255,255,.05);
  order: 2;
}
.stamp-classif::before, .stamp-classif::after {
  content: '';
  display: block;
  height: 2px;
  background: var(--red-stamp);
  margin: 4px 0;
}

.stamp-receipt {
  transform: rotate(-4deg);
  border: 2px solid var(--ink-faded);
  color: var(--ink-faded);
  font-family: var(--f-typewriter);
  font-size: 10px;
  letter-spacing: 1.5px;
  padding: 6px 12px;
  opacity: .65;
  text-transform: uppercase;
  text-align: center;
  background: rgba(255,255,255,.18);
  line-height: 1.3;
  order: 1;
}

/* ============================================
   STAMPS — variantes thématiques
   Overrides CSS uniquement, le DOM .stamp-classif reste inchangé.
   Le texte (state.meta.classification) demeure dynamique.
   ============================================ */

/* --- cw-soviet : étoile à 5 branches en arrière-plan, texte ocre crème
       Plan B3 — sceau quasi-carré (width 180px) pour préserver l'aspect-ratio
       de l'étoile (1:1) et garantir les 5 pointes visibles quel que soit
       le texte. white-space normal autorise le wrap sur 2 lignes pour les
       classifications longues. paint-order + text-stroke pour la lisibilité
       quand le texte déborde marginalement de la zone rouge centrale.
       Variante A — sceau centré horizontalement (display: block + margin auto)
       pour une composition équilibrée au lieu d'aligné à gauche en flow normal. --- */
body[data-theme="cw-soviet"] .stamp-classif {
  display: block;
  margin: 24px auto 8px auto;
  border: 3px solid var(--red-stamp);
  width: 180px;
  color: #e6ddc4;
  -webkit-text-stroke: 1.5px #1a1610;
  paint-order: stroke fill;
  font-weight: 400;
  letter-spacing: 1px;
  font-size: 14px;
  line-height: 1.2;
  opacity: .9;
  transform: rotate(-6deg);
  padding: 70px 24px;
  white-space: normal;
  text-align: center;
  background-color: transparent;
  background-image: url('data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAxMDAgMTAwIj48cG9seWdvbiBwb2ludHM9IjUwLDIgNjEuNzYsMzMuODIgOTUuNjUsMzUuMTcgNjkuMDIsNTYuMTggNzguMjEsODguODMgNTAsNzAgMjEuNzksODguODMgMzAuOTgsNTYuMTggNC4zNSwzNS4xNyAzOC4yNCwzMy44MiIgZmlsbD0iIzg0MWUxZSIvPjwvc3ZnPg==');
  background-size: contain;
  background-position: center;
  background-repeat: no-repeat;
}
body[data-theme="cw-soviet"] .stamp-classif::before,
body[data-theme="cw-soviet"] .stamp-classif::after {
  display: none;
}

/* --- modern-nato + modern-east : carré digital plat, sans rotation, pas vintage --- */
body[data-theme="modern-nato"] .stamp-classif,
body[data-theme="modern-east"] .stamp-classif {
  border: 1.5px solid var(--red-stamp);
  border-radius: 4px;
  transform: rotate(0deg);
  opacity: 1;
  font-family: var(--f-typewriter);
  font-weight: 400;
  font-size: 13px;
  letter-spacing: 2px;
  padding: 8px 16px 8px 30px;
  background: rgba(255,255,255,.45);
  position: relative;
}
/* Pastille indicatrice ronde — réutilise le pseudo-élément ::before
   (qui faisait la barre horizontale en cw-nato). */
body[data-theme="modern-nato"] .stamp-classif::before,
body[data-theme="modern-east"] .stamp-classif::before {
  content: '';
  position: absolute;
  left: 12px;
  top: 50%;
  transform: translateY(-50%);
  display: block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--red-stamp);
  margin: 0;
}
/* Cacher la barre horizontale du bas en modern-nato. */
body[data-theme="modern-nato"] .stamp-classif::after {
  display: none;
}

/* --- modern-east : étiquette ID mini bleu-noir au coin inférieur droit
       Réutilise ::after (qui faisait la barre du bas en cw-nato). --- */
body[data-theme="modern-east"] .stamp-classif {
  padding-bottom: 14px;
}
body[data-theme="modern-east"] .stamp-classif::after {
  content: 'MZ-7';
  display: block;
  position: absolute;
  bottom: 1px;
  right: 6px;
  background: transparent;
  color: #1a2030;  /* bleu-noir hors palette de thème (accent dédié) */
  font-family: var(--f-typewriter);
  font-weight: 400;
  font-size: 7px;
  letter-spacing: 1px;
  margin: 0;
  height: auto;
}

.doc-meta {
  position: absolute;
  top: 12px; left: 50%;
  transform: translateX(-50%);
  font-family: var(--f-mono);
  font-size: 9px;
  letter-spacing: 2px;
  color: var(--ink-faded);
  text-transform: uppercase;
}

/* ============ ROSTER — single unified <table> per pair of groups ============
   Architecture: ONE <table> = ONE rendering pipeline = stable in both screen & PDF.
   Identical CSS for screen and print (no @media print overrides for roster). */
.roster-tables {
  margin-top: 12px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}
.roster-mega {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
  table-layout: fixed;
}
/* Column widths: always 4 columns, each pair gets 50% */
.rmt-col-name { width: 32%; }
.rmt-col-cs   { width: 18%; }

/* Group header row (colspan="2" for each group) */
.rmt-row-group .rmt-group-head {
  text-align: left;
  padding: 6px 10px 5px 12px;
  border-left: 4px solid var(--rust);
  border-bottom: 1px solid var(--paper-edge);
  vertical-align: top;
  /* No background — uses border-left + page kraft for distinction */
}
.rmt-row-group .rmt-group-head + .rmt-group-head {
  /* Visual gap between left and right group in the same row */
  padding-left: 22px;
}
.rmt-group-name {
  display: block;
  font-family: var(--f-stencil);
  font-weight: 400;
  font-size: 13px;
  letter-spacing: 2px;
  text-transform: uppercase;
  color: var(--olive-dark);
  margin-bottom: 4px;
}
.rmt-group-aircraft {
  display: inline-block;
  font-family: var(--f-mono);
  font-size: 10px;
  letter-spacing: 1.5px;
  color: var(--rust);
  font-weight: normal;
  padding: 1px 5px;
  border: 1px solid var(--rust);
}

/* Column header row */
.rmt-row-cols th {
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 10px;
  letter-spacing: 2px;
  text-transform: uppercase;
  color: var(--olive-dark);
  padding: 5px 10px;
  text-align: left;
  border-bottom: 2px solid var(--olive);
}

/* Data cells */
.roster-mega tbody td {
  font-family: var(--f-typewriter);
  font-size: 12px;
  padding: 5px 10px;
  border-bottom: 1px dotted var(--paper-edge);
  vertical-align: middle;
  overflow: hidden;
  text-overflow: ellipsis;
}
.roster-mega tbody tr:last-child td { border-bottom: none; }
.roster-mega .rmt-callsign {
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 11px;
  letter-spacing: 1.5px;
  color: var(--rust);
}

/* Vertical separator between left and right groups */
.rmt-sep {
  border-left: 1px dashed var(--paper-edge);
  padding-left: 22px;
}

.ed-label-hint {
  font-weight: 500;
  font-size: 12px;
  letter-spacing: 0.5px;
  color: var(--mp-text-2);
  text-transform: none;
}
.roster-aircraft-hint {
  font-family: var(--f-mono);
  font-size: 11px;
  color: var(--amber);
  letter-spacing: 1px;
}

.roster-pilot-row {
  display: grid;
  grid-template-columns: 2fr 1.5fr 44px;
  gap: 6px;
  margin-bottom: 5px;
}
.roster-pilot-row input { min-width: 0; }

/* ============ TAB BAR : la barre d'onglets du bas (sous 1 024 px) est celle du bloc d'interface commun (ui_block.py, .ui-tabbar) ============ */

@@MESSAGES_CSS@@

/* ============ BRIEF COMPLET / SIMPLIFIÉ (v2.3.0) ============ */
/* Un élément marqué data-fmt n'existe que dans le mode indiqué. */
body[data-format="simple"] [data-fmt="full"] { display: none !important; }
body[data-format="full"] [data-fmt="simple"] { display: none !important; }

.ed-card-bar { display: flex; justify-content: flex-end; gap: 6px; }
.ed-card-bar .ed-btn-icon { min-width: 40px; min-height: 36px; font-size: 16px; }
@media (pointer: coarse) { .ed-card-bar .ed-btn-icon { min-width: 44px; min-height: 44px; } }
.ed-btn-icon.neutral { background: var(--olive); border-color: var(--khaki); }
.ed-btn-icon.neutral:hover { background: var(--olive-dark); }
.ed-btn-icon:disabled { opacity: .35; cursor: not-allowed; }
.ed-radio-item-row.s-row { grid-template-columns: 1.5fr 1fr 70px 44px; row-gap: 6px; margin-bottom: 12px; }
@media (max-width: 719.98px) {
  .ed-radio-item-row.s-row { grid-template-columns: 1fr 80px 60px 44px; }
}
/* Sous-rang radio / canal : sur toute la largeur de la ligne, sous le ×. */
.ed-radio-item-row.s-row .s-sub {
  grid-column: 1 / -1;
  display: grid;
  grid-template-columns: 22px minmax(0, 1fr) 96px 44px;
  gap: 6px;
  align-items: center;
}
.ed-radio-item-row.s-row .s-sub-mark {
  color: var(--amber);
  font-size: 16px;
  line-height: 1;
  text-align: center;
}
.ed-radio-item-row.s-row .s-sub input { min-width: 0; width: 100%; }
/* au doigt, au téléphone : les champs étroits (nom de la tactique, modulation, code OACI) gardent leur valeur entière à 16 px, en prenant moins de marge de chaque côté */
@media (pointer: coarse) and (max-width: 719.98px) {
  .ed-radio-item-row.s-row input { padding-left: 8px; padding-right: 6px; }
  .ed-radio-item-row.s-row .tbm-trigger.tbm-field.tbm-narrow { padding-left: 8px; padding-right: 20px; }
  .ed-airfield-row input.af-icao { padding-left: 6px; padding-right: 4px; }
}

/* Pages du brief simplifié : tableau des vols, photos */
.p-flights {
  width: 100%;
  border-collapse: collapse;
  margin: 12px 0 6px 0;
  font-family: var(--f-typewriter);
  font-size: 12px;
}
.p-flights th {
  text-align: left;
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 11px;
  letter-spacing: 2px;
  color: var(--rust);
  text-transform: uppercase;
  padding: 4px 6px;
  border-bottom: 2px solid var(--ink);
}
.p-flights th.c-vol { width: 105px; }
.p-flights th.c-ac  { width: 100px; }
.p-flights th.c-dep { width: 90px; }   /* v2.4.0 : 80 → 90, « FARP DELTA » tient sur une ligne ; plus long, il passe à la ligne */
.p-flights td {
  padding: 6px 6px;
  vertical-align: top;
  border-bottom: 1px dotted var(--paper-edge);
}
.p-flights .fl-vol {
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 14px;
  letter-spacing: 1px;
  text-transform: uppercase;
  white-space: nowrap;
}
.p-flights .fl-ac,
.p-flights .fl-dep { font-family: var(--f-mono); white-space: normal; overflow-wrap: anywhere; }  /* v2.4.0 : passe à la ligne au lieu de sortir de la page */
.p-photo .p-imgframe img { max-height: 330px; }

/* v2.4.0 — page « carte, menaces, cibles » : carte plafonnée en hauteur */
.p-imgframe.p-map-cap img  { max-height: 430px; }
.p-imgframe.p-map-full img { max-height: 800px; }   /* carte seule : la page tient (≈ 820 px utiles sous le bandeau) */

/* v2.4.0 — tableau des cibles (au modèle du tableau des vols), brief simplifié et brief complet */
.p-targets {
  width: 100%;
  table-layout: fixed;
  border-collapse: collapse;
  margin: 12px 0 6px 0;
  font-family: var(--f-typewriter);
  font-size: 12px;
}
.p-targets th {
  text-align: left;
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 11px;
  letter-spacing: 2px;
  color: var(--rust);
  text-transform: uppercase;
  padding: 4px 6px;
  border-bottom: 2px solid var(--ink);
}
.p-targets th.c-num { width: 46px; }
.p-targets th.c-nat { width: 170px; }
.p-targets th.c-pos { width: 170px; }
.p-targets td {
  padding: 6px 6px;
  vertical-align: top;
  border-bottom: 1px dotted var(--paper-edge);
  white-space: normal;
  overflow-wrap: anywhere;
}
.p-targets .tg-num {
  font-family: var(--f-condensed);
  font-weight: 700;
  font-size: 14px;
  letter-spacing: 1px;
  text-transform: uppercase;
}
.p-targets .tg-nature { font-weight: 400; }
.p-targets .tg-pos { font-family: var(--f-mono); }

/* v2.4.0 — éditeur : liste des cibles (une rangée : N°, Nature, Position, Remarque, ×) */
.ed-targets { container-type: inline-size; }
.ed-target-row {
  display: grid;
  grid-template-columns: 56px minmax(0, 1fr) minmax(0, 1fr) minmax(0, 1.4fr) 44px;
  grid-template-areas: "num nature pos remark rm";
  gap: 6px;
  margin-bottom: 6px;
  align-items: center;
}
.ed-target-row input { min-width: 0; }
.ed-target-row [data-tg="num"]    { grid-area: num; }
.ed-target-row [data-tg="nature"] { grid-area: nature; }
.ed-target-row [data-tg="position"] { grid-area: pos; }
.ed-target-row [data-tg="remark"] { grid-area: remark; }
.ed-target-row [data-tg-rm]       { grid-area: rm; align-self: stretch; }
@container (max-width: 520px) {
  .ed-target-row {
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) 44px;
    grid-template-areas: "num nature rm" "pos remark rm";
  }
}
@media (max-width: 719.98px) {
  .ed-target-row {
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) 44px;
    grid-template-areas: "num nature rm" "pos remark rm";
  }
}
.p-photo-caption {
  font-family: var(--f-typewriter);
  font-style: italic;
  font-size: 12px;
  color: var(--ink);
  margin: 2px 0 10px 0;
  line-height: 1.4;
}


/* ---------- Barre du haut commune aux sept modules (lot mp-imports-suite) ----------
   La marque du Flight Configurator : le titre et son sous-titre à l'accent du module dès 1392 px, le sigle seul en dessous (à toutes les largeurs) ;
   la version avec le titre ; le tampon de décor dès 1984 px. Seuils mesurés dans le shell avec un tampon d'escadre « TEST WING », en français et en anglais. */
.tb-brand-main { color: #c88f2c; }
.tb-brand-short { color: #c0892a; }
.tb-brand-short { display: none; font-family: var(--f-stencil); font-size: 16px; font-weight: 700; letter-spacing: 3px; white-space: nowrap; }
.tb-classif { font-family: var(--f-stencil); font-weight: 400; font-size: 12px; letter-spacing: 2px; color: var(--red-faded); border: 1px solid var(--red-faded); padding: 4px 10px; white-space: nowrap; flex-shrink: 0; }
.tb-lang-btn svg { display: block; }
.tb-brand-sub { font-weight: 500; }
/* Seuils de la barre, mesurés dans le shell avec un tampon d'escadre « TEST WING », en français et en anglais, en paysage et en portrait (lot mp-ui-disposition-b : le format est passé dans « Affichage ») : la barre tient sans défiler dès 590 px, sauf de 720 à 823 px où le tampon
   du shell s'ajoute ; chaque seuil est la plus petite largeur où la barre tient sans défiler avec ce qui précède (le français, plus large, donne le seuil) : le titre, le sous-titre et la version dès 1081 px,
   le tampon de décor dès 1692 px ; en dessous, le sigle seul. Le texte des boutons s'affiche s'il tient, sinon l'icône seule : règle commune du bloc d'interface (classes tb-st5, tb-st6) ; ici seulement les marges resserrées */
@media (max-width: 1599.98px) { .tb-btn { padding: 0 10px; } }

/* Titres courts de section : visibles seulement en mode onglets (< 1 024 px) */
.ttl-short { display: none; }

/* ============ RESPONSIVE — TABLET / MOBILE ============ */
@media (max-width: 1023.98px) {
  .tb-btn { padding: 0 10px; }

  .app {
    grid-template-columns: 1fr;
    bottom: calc(68px + env(safe-area-inset-bottom, 0px));
  }
  .app .editor, .app .preview-wrap {
    display: none;
  }
  /* Show only the active panel zone */
  body[data-active-tab="preview"] .preview-wrap { display: block; }
  body:not([data-active-tab="preview"]) .editor { display: block; }

  /* Section titles: the short one (Opération, Config Wing) below 1,024 px */
  .ttl-long { display: none; }
  .ttl-short { display: inline; }

  /* Hide non-active editor sections ; each tab shows its own sections (BG_TABS of the build) */
  body:not([data-active-tab="preview"]) .ed-section { display: none; }
__TAB_SECTION_RULES__

  /* Preview adapts: scale to fit width */
  .preview-wrap { padding: 16px 8px 30px 8px; }
  .page {
    width: 794px; /* FIX kraft tablette : largeur fixe pour que applyPreviewScale() puisse scaler correctement */
    transform-origin: top center;
    /* JS will apply scale */
    padding: 22px 24px 50px 24px;
    min-height: auto;
  }
}
/* Mode desktop sur tablette paysage / petits écrans (Xiaomi Pad 6, iPad Pro, etc.)
   Comprime la toolbar pour qu'elle tienne sur les viewports 1024-1599px
   sans changer la bascule UX desktop ↔ tablette.
   Les boutons y sont en icône seule (seuil du texte plus haut). */
@media (min-width: 1024px) and (max-width: 1599.98px) {
  .tb-btn { padding: 0 10px; }

  /* Le sélecteur de thème garde son libellé entier */
  .tb-select {
    padding: 0 28px 0 10px;
  }
}

/* PHONE */
@media (max-width: 479.98px) { .ed-field-row { grid-template-columns: 1fr; } }
@media (max-width: 719.98px) {
  .tb-btn { padding: 0 8px; min-width: 40px; height: 38px; }
  .tb-btn svg { width: 14px; height: 14px; }
  .editor { padding: 12px 12px 24px 12px; }
  .phase-bar { grid-template-columns: 40px 1fr 40px 40px 40px 40px; }
}

/* au doigt : la barre de phases passe à des colonnes de 44 px */
@media (pointer: coarse) {
  .phase-bar { grid-template-columns: 44px 1fr 44px 44px 44px 44px; }
}

/* ============= EXPORT : la liste à cases des pages (« Choisir… ») ; la fenêtre est celle du bloc d'interface commun ============= */
.export-png-actions-top { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
.export-png-list { max-height: 280px; overflow-y: auto; border: 1px solid var(--khaki); padding: 2px 10px; background: rgba(0, 0, 0, 0.18); }
.export-png-page-row { display: flex; align-items: center; gap: 10px; min-height: 44px; font-size: 12px; cursor: pointer; }
.export-png-page-num { font-family: var(--f-stencil); letter-spacing: 1px; min-width: 60px; color: var(--paper); }
.export-png-page-hint { color: var(--mp-text-2); font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
/* « Ready Room » : la liste des missions où déposer le briefing */
.rr-list { display: flex; flex-direction: column; gap: 6px; margin: 0 0 8px; padding: 0; list-style: none; }
.rr-row { display: grid; grid-template-columns: 24px 1fr; gap: 2px 10px; align-items: start; box-sizing: border-box; min-height: 44px; padding: 9px 11px; border: 1px solid var(--khaki); cursor: pointer; color: var(--paper-light); font-family: var(--f-ui); font-size: 13px; letter-spacing: .02em; }
.rr-row[aria-checked="true"] { border-color: var(--amber); box-shadow: inset 3px 0 0 var(--amber); background: rgba(0, 0, 0, 0.18); }
.rr-row input { grid-row: 1 / span 2; }       /* la case de 24 px sur les deux premières lignes : la rangée ne grandit pas */
.rr-when { color: var(--mp-text-2); }
.rr-what { grid-column: 2; font-weight: 600; font-size: 14px; overflow-wrap: anywhere; }
.rr-what small { font-size: 12px; font-weight: 400; color: var(--mp-text-2); }
.rr-mine { grid-column: 2; font-size: 12px; color: var(--amber); }
.rr-att { grid-column: 2; font-size: 12px; color: #f0a35a; }
body[data-theme="cartes-jour"] .rr-att, body[data-theme="archives-jour"] .rr-att { color: #7a3c02; }
.rr-row.rr-off { cursor: default; }
.rr-row.rr-off .rr-what { opacity: .75; }

/* ============= CARTE DU ROUTE PLANNER (v2.5.0) : la fenêtre « Placer la carte » ============= */
.rpmap-thumb {
  display: flex;
  justify-content: center;
  margin: 0 0 14px;
  padding: 6px;
  background: rgba(0, 0, 0, 0.18);
  border: 1px solid var(--khaki);
}
.rpmap-thumb img { display: block; max-height: 160px; max-width: 100%; width: auto; height: auto; }
.rpmap-choices {
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-height: 240px;
  overflow-y: auto;
  margin: 0 0 12px;
}
.rpmap-choice {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 7px 10px;
  min-height: 44px;
  box-sizing: border-box;
  border: 1px solid var(--khaki);
  border-radius: 0;
  font-size: 12px;
  color: var(--paper);
  cursor: pointer;
}
.rpmap-choice:hover, .rpmap-choice.on { border-color: var(--amber); }
.rpmap-choice.on { background: rgba(200, 144, 31, 0.18); }
.rpmap-replace[hidden] { display: none; }

/* ===== FENÊTRE : GABARITS ===== */
#tpl-modal .ui-panel { width: min(560px, 100%); }
.tpl-sec { margin: 0 0 16px; padding: 0 0 14px; border-bottom: 1px solid var(--line, rgba(255,255,255,.12)); }
.tpl-sec:last-of-type { border-bottom: 0; }
.tpl-sec .ui-note { margin-top: 6px; }
.tpl-list { list-style: none; margin: 8px 0 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
.tpl-row { display: flex; align-items: center; gap: 8px; flex-wrap: nowrap; padding: 8px 10px; border: 1px solid var(--amber-dark, #6b5420); }
.tpl-txt { flex: 1 1 0; min-width: 0; }
.tpl-row .ui-btn { flex: none; }
.tpl-name { font-family: var(--f-ui); font-weight: 600; overflow-wrap: anywhere; }
.tpl-ic { min-width: 34px; padding-left: 8px; padding-right: 8px; }
.tpl-txt .ui-in { width: 100%; }
.tpl-txt .ui-in[aria-invalid="true"] { border-color: var(--mp-warn); border-left-color: var(--mp-warn); }
@media (max-width: 719.98px) { .tpl-row { flex-wrap: wrap; } .tpl-txt { flex-basis: 100%; } .tpl-row .ui-btn.primary { flex: 1 1 auto; } }

/* ===========================================================
   WARNING débordement — aperçu UNIQUEMENT
   Bandeau rouge transparent en bas des pages tronquées.
   Masqué en print (CSS only, jamais via JS conditionnel).
   =========================================================== */
.p-overflow-warning {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  background: rgba(180, 30, 30, 0.78);
  color: #fff;
  font-family: var(--f-condensed, 'Roboto Condensed', sans-serif);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 2px;
  text-transform: uppercase;
  padding: 5px 12px;
  text-align: center;
  z-index: 50;
  pointer-events: none;
  backdrop-filter: blur(1px);
}

/* Hide warning in print — CSS only, jamais conditionnel JS */
@media print {
  .p-overflow-warning { display: none !important; }
}

/* ===========================================================
   .page--for-png
   Réplique textuellement les règles @media print de .page,
   en CSS standard (sans @media print), pour application
   sur le clone hors-écran lors de l'export PNG.
   À MAINTENIR SYNCHRONISÉ avec @media print .page { ... }.
   =========================================================== */
.page--for-png {
  width: 794px !important;
  height: 1123px !important;
  min-height: 0 !important;
  max-height: 1123px !important;
  overflow: hidden !important;
  margin: 0 !important;
  padding: 28px 36px 50px 36px !important;
  box-shadow: none !important;
  transform: none !important;
}
/* Le bandeau warning est masqué sur le clone PNG — CSS only, jamais via JS */
.page--for-png .p-overflow-warning {
  display: none !important;
}

/* ============ NUIT : l'aperçu, l'impression, le PDF, le PNG et le kneeboard (state.meta.mode === 'night') ============
   Le mode se porte sur #preview (data-mode="night") ; l'export PNG et le kneeboard posent le même attribut sur leur clone de .page. Une seule palette pour les quatre thèmes, celle de la datacard de nuit.
   @N@ prend la spécificité de #preview : chaque règle passe devant les règles de thème (body[data-theme] .p-subsection) et celles de l'impression ; en jour, rien de ce bloc ne s'applique, et les images ne changent pas.
   Les variables de thème de la page se redéfinissent ici : l'encre, le texte secondaire, les traits, les textes rouges ou rouille (#e8806a) et kaki ou olive (#c9a45a). --olive-dark et --olive-deep ne bougent pas (des fonds de l'écran de jour). */
@N@ {
  --page-bg: #1c1912; --kraft-bg: none;
  --ink: #d9cfb4; --ink-faded: #b3a789; --paper-edge: #4a4a3e;
  --rust: #e8806a; --red-stamp: #e8806a; --red-faded: #e8806a;
  --khaki: #c9a45a; --olive: #c9a45a;
}
#preview[data-mode="night"] .page, .page[data-mode="night"] { background-color: #1c1912; background-image: none; color: #d9cfb4; }
#preview[data-mode="night"] .page::before, #preview[data-mode="night"] .page::after, .page[data-mode="night"]::before, .page[data-mode="night"]::after { border-color: #4a4a3e; }
@N@ .p-header { border-bottom-color: #4a4a3e; }
@N@ .radio-summary .radio-mod { color: var(--olive); }       /* la page de nuit garde la sienne */
@N@ .p-header .p-title h1 { color: #e6dcc4; }
@N@ .p-header .p-title .p-sub, @N@ .doc-meta { color: #b3a789; }
@N@ .p-header .p-title .p-classif, @N@ .p-footer .p-classif-foot { color: #e8806a; border-color: #e8806a; }
@N@ .p-section { background: #26271f; color: #c9a45a; border-top-color: #c9a45a; border-bottom-color: #c9a45a; }
@N@ .p-section::before, @N@ .p-section::after { color: #c9a45a; }
@N@ .p-subsection { background: #2a2b22; color: #e2d9bf; border-left-color: #c9a45a; border-right-color: #c9a45a; }
@N@ .p-footer { color: #9a9378; border-top-color: #4a4a3e; }
@N@ .p-bullets li { border-bottom-color: #3e3f33; }
@N@ .p-bullets li::before, @N@ .p-bullets-num li::before { background: #c9a45a; color: #14130f; border-color: #c9a45a; }
@N@ th { background: #2a2b22; color: #c9a45a; border-bottom-color: #4a4a3e; }
@N@ tr:nth-child(even) td { background: #202119; }
@N@ .radio-block-name { background: #2a2b22; color: #e2d9bf; }
@N@ .radio-channel-table .ch-num { background: #2a2b22; }
@N@ .p-imgframe { border-color: #4a4a3e; }
@N@ .p-imgframe::before, @N@ .p-imglab, @N@ .p-imgframe.empty::after { background: #1c1912; }
@N@ .phase-title { color: #c9a45a; border-bottom-color: #4a4a3e; }
@N@ .phase-num-tag { background: #26271f; color: #c9a45a; }
@N@ .phase-block { background: rgba(255,255,255,.04); }
@N@ .rmt-group-name { color: #c9a45a; }
@N@ .squadron-chip { background: #2a2b22; border-color: #c9a45a; }
@N@ .squadron-cell .squadron-info strong { color: #c9a45a; }
@N@ .stamp-receipt { background: rgba(255,255,255,.06); }
@N@ .stamp-classif { background: rgba(255,255,255,.05); }
@N@ .stamp-classif::after { color: #b3a789; }
/* la saisie sur place de l'aperçu, en nuit : les couleurs de nuit de la saisie sur place du Datacard Generator */
.bge-box.night { border-color: #c9a45a; }
.bge-box.night .bge-pen { color: #c9a45a; }
.bge-ed.night input, .bge-ed.night textarea { background: #2a2b22; color: #e2d9bf; box-shadow: inset 0 -2px 0 #c9a45a, 0 0 0 1px rgba(201,164,90,.6); }
.bgv.night button { background: #2a2b22; color: #e2d9bf; border-color: #c9a45a; }
.bgv.night button:hover, .bgv.night button:focus-visible { background: #c9a45a; color: #14130f; }
.bge-tip.night { background: #26271f; color: #e2d9bf; border-color: #c9a45a; }

/* ============ PRINT ============ */
@media print {
  body { background: white; overflow: visible; }
  .toolbar, .editor, .tab-bar, .ui-modal { display: none !important; }
  .app { position: static; display: block; bottom: auto; }
  .preview-wrap {
    position: static; padding: 0; overflow: visible;
    background: white; display: block !important;
  }
  .page {
    /* Exact A4 — no overflow onto next page */
    width: 210mm;
    height: 297mm;
    min-height: 0 !important;
    max-height: 297mm;
    overflow: hidden;
    margin: 0;
    padding: 7.4mm 9.5mm 13mm 9.5mm;  /* miroir mm du padding écran 28/36/50/36px */
    box-shadow: none;
    page-break-after: always;
    break-after: page;
    transform: none !important;
    /* SVG kraft texture — couvre exactement la page A4 (par thème via --kraft-bg) */
    background-color: var(--page-bg);
    background-image: var(--kraft-bg);
    background-size: 100% 100%;
    background-repeat: no-repeat;
    background-position: top left;
    background-attachment: scroll;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
    color-adjust: exact;
    position: relative;
    z-index: auto;
  }
  /* Contenu toujours au-dessus du fond raster */
  .page > * {
    position: relative;
    z-index: 1;
  }
  /* La ligne de référence reste posée en haut de la page, au-dessus du tampon, comme à l'écran */
  .page > .doc-meta { position: absolute; }
  .page:last-child, .page.ui-print-last { page-break-after: auto; break-after: auto; }

  /* Roster: identical layout in screen and print (same single <table>),
     so no print-specific overrides needed for roster anymore. */

  /* Keep footer anchored to bottom in print */
  .p-footer {
    position: absolute;
    bottom: 8mm; left: 14mm; right: 14mm;
    padding-top: 4px;
  }
  /* Simplify other CSS backgrounds that can cause artifacts */
  .p-bullets li::before,
  .p-bullets-num li::before { background: var(--paper); }
  .radio-block-name { background: var(--paper-light); }

  @page {
    size: A4 portrait;
    margin: 0;
  }
}
"""

# Les sept onglets de chaque format sous 1 024 px et les sections de chacun (l'ordre de l'éditeur) : une seule source, pour les règles d'affichage et pour le script (BG_TABS).
BG_TABS = {
    'simple': [('header', ['header']), ('s-situation', ['s-situation']), ('s-mission', ['s-mission']), ('s-coord', ['s-coord']), ('s-photos', ['s-photos', 'charts']), ('meta', ['meta'])],
    'full': [('header', ['header', 'cover']), ('sitac', ['sitac']), ('mission', ['mission', 'phases', 'roster']), ('radio', ['radio']), ('annexes', ['charts', 'annexes']), ('meta', ['wing', 'meta'])],
}
_tab_pairs = []
for _fmt in ('simple', 'full'):
    for _t, _ss in BG_TABS[_fmt]:
        for _x in _ss:
            if (_t, _x) not in _tab_pairs:
                _tab_pairs.append((_t, _x))
_tab_rules = ',\n'.join(f'  body[data-active-tab="{t}"] .ed-section[data-section="{x}"]' for t, x in _tab_pairs) + ' {\n    display: block;\n  }'
CSS = CSS.replace('__TAB_SECTION_RULES__', _tab_rules)
CSS = CSS.replace('@N@', ':is(#preview[data-mode="night"], .page[data-mode="night"])')
CSS = CSS.replace('__STARDOS_400__', A['STARDOS_400'])
CSS = CSS.replace('__STARDOS_700__', A['STARDOS_700'])
CSS = CSS.replace('__SPECIAL_ELITE__', A['SPECIAL_ELITE'])
CSS = CSS.replace('__ROBOTO_MONO_400__', A['ROBOTO_MONO_400'])
CSS = CSS.replace('__OSWALD_500__', A['OSWALD_500'])  # 2c
CSS = CSS.replace('__OSWALD_700__', A['OSWALD_700'])
CSS = CSS.replace('__B612_400__', A['B612_400'])
CSS = CSS.replace('__B612_700__', A['B612_700'])
CSS = CSS.replace('__B612_MONO_400__', A['B612_MONO_400'])
CSS = CSS.replace('__BARLOW_COND_500__', A['BARLOW_COND_500'])
CSS = CSS.replace('__BARLOW_COND_600__', A['BARLOW_COND_600'])

# ════════════════════════════════════════════════════════════════════
# Bloc HTML (ex-build_html.py) — CSS déjà en mémoire, pas de lecture fichier
# ════════════════════════════════════════════════════════════════════

import base64
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


ASSETS_PATH = os.path.join(HERE, 'assets.json')
if not os.path.isfile(ASSETS_PATH):
    raise SystemExit(f"[ERREUR] Entrée manquante : {ASSETS_PATH} (assets.json attendu à la racine du dépôt)")
with open(ASSETS_PATH) as f:
    A = json.load(f)

# CSS déjà en mémoire depuis le bloc CSS

HTML = r"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0, viewport-fit=cover">
<meta name="theme-color" content="#1a1e10">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<title>Briefing Generator — Mission Plan</title>
<style>
__CSS__
</style>
<!-- html2canvas v1.4.1 — embarqué pour export PNG kneeboard -->
<script>__LIB_HTML2CANVAS__</script>
<!-- JSZip v3.10.1 — embarqué pour export ZIP multi-pages -->
<script>__LIB_JSZIP__</script>
</head>
<body data-theme="cw-nato" data-format="simple">

<!-- ===== TOOLBAR ===== -->
<header class="toolbar" role="toolbar" aria-label="Actions principales">
  <span class="mp-wing-stamp" hidden><span class="mp-wing-stamp-label">MY WING</span></span>
  <div class="tb-brand">
    <span class="tb-brand-main">BRIEFING GENERATOR</span>
    <span class="tb-brand-short" data-i18n="app.short"></span>
    <span class="tb-brand-sub" data-i18n="toolbar.subtitle">BRIEFING DE MISSION</span>
  </div>
  <button type="button" class="tb-btn tb-file" id="btn-load" data-i18n-title="toolbar.load.tooltip" title="Ouvrir un travail de Mission Plan (JSON)" data-i18n-aria-label="toolbar.load.tooltip" aria-label="Ouvrir un travail de Mission Plan (JSON)">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v1H3z"/><path d="M3 10h19l-2 8a2 2 0 0 1-2 1.5H5a2 2 0 0 1-2-2z"/></svg>
    <span class="tb-btn-label" data-i18n="toolbar.load">Ouvrir…</span>
  </button>
  <input type="file" id="file-load" accept=".json,application/json" hidden>
  <button class="tb-btn tb-file" id="btn-save" data-i18n-title="work.save.tip" title="Sauvegarder tout le travail de Mission Plan (JSON)" data-i18n-aria-label="work.save.tip" aria-label="Sauvegarder tout le travail de Mission Plan (JSON)">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 3h11l4 4v13a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z"/><path d="M8 3v5h7V3"/><rect x="7" y="13" width="10" height="8"/></svg>
    <span class="tb-btn-label" data-i18n="toolbar.save">Sauvegarder</span>
  </button>
  <button class="tb-btn tb-file" id="btn-print" data-tb-direct data-i18n-title="toolbar.export.tooltip" title="Exporter en PDF, en PNG ou vers le kneeboard">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>
    <span class="tb-btn-label" data-i18n="toolbar.export">Exporter</span>
  </button>
  <div class="tb-sep tb-files-end" aria-hidden="true"></div>
  <button type="button" class="tb-btn" id="btn-display" aria-haspopup="menu" aria-expanded="false" data-i18n-title="toolbar.display.tip" title="Format du brief" data-i18n-aria-label="toolbar.display.tip" aria-label="Format du brief">
    <svg class="dsp-eye" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M1.5 12S5.5 5 12 5s10.5 7 10.5 7-4 7-10.5 7S1.5 12 1.5 12z"/><circle cx="12" cy="12" r="3"/></svg>
    <span data-i18n="toolbar.display">Affichage</span>
    <svg class="dsp-chev" viewBox="0 0 10 6" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M1 1l4 4 4-4"/></svg>
    <i class="dsp-dot" id="dsp-dot" hidden></i>
  </button>
  <div class="tb-sep"></div>
  <button class="tb-btn danger" id="btn-reset" data-i18n-title="toolbar.reset.tooltip" title="Effacer…">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg>
    <span class="tb-btn-label" data-i18n="toolbar.reset">Effacer</span>
  </button>
  <select class="tb-select" id="theme-select" data-i18n-title="toolbar.theme.tooltip" title="Thème graphique">
    <option value="cw-nato"     data-i18n="theme.cw-nato">Cold War OTAN</option>
    <option value="cw-soviet"   data-i18n="theme.cw-soviet">Cold War soviétique</option>
    <option value="modern-nato" data-i18n="theme.modern-nato">OTAN moderne</option>
    <option value="modern-east" data-i18n="theme.modern-east">Bloc de l’Est moderne</option>
    <option value="cartes-jour" data-i18n="theme.cartes-jour">Salle des cartes · jour</option>
    <option value="cartes-nuit" data-i18n="theme.cartes-nuit">Salle des cartes · nuit</option>
    <option value="archives-jour" data-i18n="theme.archives-jour">Archives · jour</option>
    <option value="archives-nuit" data-i18n="theme.archives-nuit">Archives · nuit</option>
  </select>
  <div class="tb-spacer"></div>
  <div class="tb-classif">CLASSIFIED // FOR EYES ONLY</div>
  <button class="tb-lang-btn" id="btn-lang" data-i18n-title="toolbar.lang.tooltip" title="Passer en anglais" data-i18n-aria-label="toolbar.lang.tooltip" aria-label="Passer en anglais"><svg viewBox="0 0 20 14" width="22" height="15" xmlns="http://www.w3.org/2000/svg"><rect width="20" height="14" fill="#012169"/><path d="M0,0 L20,14 M20,0 L0,14" stroke="#fff" stroke-width="2.8"/><path d="M0,0 L20,14 M20,0 L0,14" stroke="#C8102E" stroke-width="1.6"/><rect x="8" width="4" height="14" fill="#fff"/><rect y="5" width="20" height="4" fill="#fff"/><rect x="9" width="2" height="14" fill="#C8102E"/><rect y="6" width="20" height="2" fill="#C8102E"/></svg></button>
</header>

<!-- ===== EXPORT MODAL ===== -->
<div class="ui-modal" id="export-modal" hidden role="dialog" aria-labelledby="export-modal-title" aria-modal="true">
  <div class="ui-backdrop" id="export-modal-backdrop"></div>
  <div class="ui-panel" role="document">
    <button type="button" class="ui-close" id="export-modal-close" data-i18n-aria-label="modal.export.close" aria-label="Fermer">×</button>
    <h2 class="ui-title" id="export-modal-title" data-i18n="modal.export.title">Exporter le briefing</h2>
    <div class="ui-xbody"></div>
  </div>
</div>

<!-- ===== FENÊTRE : PLACER LA CARTE DU ROUTE PLANNER ===== -->
<div class="ui-modal" id="rpmap-modal" hidden role="dialog" aria-labelledby="rpmap-title" aria-modal="true">
  <div class="ui-backdrop" id="rpmap-backdrop"></div>
  <div class="ui-panel" role="document">
    <button type="button" class="ui-close" id="rpmap-close" data-i18n-aria-label="modal.export.close" aria-label="Fermer">×</button>
    <h2 class="ui-title" id="rpmap-title" data-i18n="rpmap.title">Placer la carte du Route Planner</h2>
    <div class="rpmap-thumb"><img id="rpmap-img" alt=""></div>
    <div class="rpmap-choices" id="rpmap-choices" role="radiogroup" aria-labelledby="rpmap-title"></div>
    <p class="ui-avert rpmap-replace" id="rpmap-replace" role="status" hidden data-i18n="rpmap.replace">Une carte est déjà en place : elle sera remplacée.</p>
    <div class="ui-actions">
      <button type="button" class="ui-btn" id="rpmap-cancel" data-i18n="rpmap.cancel">Annuler</button>
      <button type="button" class="ui-btn primary" id="rpmap-place" data-i18n="rpmap.place">Placer</button>
    </div>
  </div>
</div>

<!-- ===== FENÊTRE : GABARITS ===== -->
<div class="ui-modal" id="tpl-modal" hidden role="dialog" aria-labelledby="tpl-title" aria-modal="true">
  <div class="ui-backdrop" id="tpl-backdrop"></div>
  <div class="ui-panel" role="document">
    <button type="button" class="ui-close" id="tpl-close" data-i18n-aria-label="tpl.close" aria-label="Fermer">×</button>
    <h2 class="ui-title" id="tpl-title" data-i18n="tpl.title">Gabarits</h2>
    <div class="tpl-sec">
      <label class="ui-lbl" for="tpl-name" data-i18n="tpl.saveLbl">Enregistrer ce briefing comme gabarit</label>
      <div class="ui-row"><input class="ui-in" id="tpl-name" style="flex:1 1 auto" autocomplete="off" spellcheck="false" data-i18n-aria-label="tpl.name" aria-label="Nom">
        <button type="button" class="ui-btn primary" id="tpl-save" data-i18n="tpl.save">Enregistrer</button></div>
      <p class="ui-note" data-i18n="tpl.keeps">Garde : format, classification, terrains, plan radio, menaces, missions (titre, appareil, sous-groupe, déroulé, notes).</p>
      <p class="ui-note" data-i18n="tpl.drops">Vide : opération, n°, date, heure, référence, couverture, SITAC, METAR, objectifs, cibles, équipages, images.</p>
    </div>
    <div class="tpl-sec">
      <div class="ui-lbl" data-i18n="tpl.mine">Mes gabarits</div>
      <ul class="tpl-list" id="tpl-list"></ul>
      <p class="ui-note" style="margin-top:10px" data-i18n="tpl.travel">Les gabarits partent avec « Sauvegarder ». « Ouvrir… » ajoute ceux du fichier sans retirer les vôtres ; « Effacer » et « Exemple » n’y touchent pas.</p>
    </div>
  </div>
</div>

<!-- ===== FENÊTRE : « + CHARTS… » (les pages de DCS Airfield Charts ; le corps est le bloc commun charts_pick_block.py) ===== -->
<div class="ui-modal" id="ac-modal" hidden role="dialog" aria-modal="true" aria-labelledby="ac-title">
  <div class="ui-backdrop" id="ac-backdrop"></div>
  <div class="ui-panel kb-acp" role="document">
    <button type="button" class="ui-close" id="ac-close" data-i18n-aria-label="ac.close" aria-label="Fermer">&times;</button>
    <h2 class="ui-title" id="ac-title"></h2>
    <div id="ac-body"></div>
    <div class="ui-actions">
      <button type="button" class="ui-btn" id="ac-cancel" data-i18n="ac.cancel">Annuler</button>
      <button type="button" class="ui-btn primary" id="ac-go"></button>
    </div>
  </div>
</div>

<!-- ===== APP ===== -->
<div class="app" id="app">

  <!-- ============ EDITOR ============ -->
  <aside class="editor" id="editor">
    <div class="ar-form"><span data-i18n="ar.form">Formulaire BG-1</span><small data-i18n="ar.formSub">Rédaction du briefing</small></div>
    <!-- 01 EN-TÊTE (les deux formats) : le même qu'au Datacard Generator -->
    <details class="ed-section" data-section="header">
      <summary class="ui-fold-head"><span data-i18n="editor.header.summary">01 EN-TÊTE</span></summary>
      <div class="ed-content">
        <div class="ed-field-row">
          <div class="ed-field"><label data-i18n="editor.meta.operation">Opération</label><input data-bind="meta.operation" type="text" placeholder="Nom de l'opération" data-i18n-placeholder="placeholder.operation"></div>
          <div class="ed-field"><label data-i18n="editor.meta.missionCode">Mission</label><input data-bind="meta.mission" type="text" placeholder="Code mission" data-i18n-placeholder="placeholder.missionCode"></div>
        </div>
        <div class="ed-field-row">
          <div class="ed-field"><label data-i18n="editor.meta.date">Date</label><input data-bind="meta.date" type="text" autocomplete="off" spellcheck="false" placeholder="AAAA-MM-JJ" data-i18n-placeholder="placeholder.date"></div>
          <div class="ed-field"><label data-i18n="editor.meta.time">Heure (L)</label><input data-bind="meta.time" type="text" placeholder="hh:mm" data-i18n-placeholder="placeholder.time"></div>
        </div>
        <button type="button" class="ed-btn-add" id="bg-when-hq" hidden></button>
        <details class="ui-impbox" id="bg-imp"><summary class="ui-fold-head"><span data-i18n="fx.title">Importer</span></summary>
          <button type="button" class="tb-btn ui-impbtn" id="bg-imp-brief"><span class="ui-imp-t" data-i18n="fx.brief">Importer un briefing…</span><span class="ui-imp-h" data-i18n="fx.brief.n">Sauvegarde du travail (.json) : son briefing remplace celui en cours.</span></button>
        </details>
        <div class="ui-tplrow" id="bg-tpl-row"><div class="ui-impbox-t" data-i18n="tpl.head">Gabarits</div>
          <button type="button" class="tb-btn ui-impbtn" id="bg-tpl-new"><span class="ui-imp-t" data-i18n="tpl.newFrom">Nouveau depuis un gabarit…</span></button>
          <button type="button" class="tb-btn ui-impbtn" id="bg-tpl-save"><span class="ui-imp-t" data-i18n="tpl.saveAs">Enregistrer comme gabarit…</span></button>
        </div>
      </div>
    </details>

    <!-- S1 SITUATION (brief simplifié) -->
    <details class="ed-section" data-section="s-situation" data-fmt="simple">
      <summary class="ui-fold-head"><span data-i18n="editor.simple.situation.summary">02 SITUATION</span></summary>
      <div class="ed-content">
        <div class="ed-field">
          <label data-i18n="editor.sitac.points">Points de situation</label>
          <div class="ed-list" data-list="sitac.points"></div>
          <button type="button" class="ed-btn-add" data-add="sitac.points" data-i18n="editor.sitac.addPoint">+ Ajouter un point</button>
        </div>
        <div class="ed-field">
          <label data-i18n="editor.simple.map">Carte (image)</label>
          <label class="ed-img-zone" data-img-bind="sitac.mapImage">
            <input type="file" accept="image/*">
            <span class="img-text" data-i18n="editor.imgZone.tap">▲ TOUCHER POUR IMPORTER UNE CARTE ▲</span>
          </label>
          <div class="ui-note" data-i18n="editor.simple.mapHelp">ou du Route Planner : Exporter ▾ › Image pour le briefing…</div>
        </div>
        <div class="ed-field-row">
          <div class="ed-field"><label data-i18n="editor.mission.tanks">Menaces — Chars</label><input data-bind="mission.threats.tanks" type="text"></div>
          <div class="ed-field"><label data-i18n="editor.mission.apc">Menaces — APC</label><input data-bind="mission.threats.apc" type="text"></div>
        </div>
        <div class="ed-field-row">
          <div class="ed-field"><label data-i18n="editor.mission.aaa">Menaces — AAA</label><input data-bind="mission.threats.aaa" type="text"></div>
          <div class="ed-field"><label data-i18n="editor.mission.sam">Menaces — SAM</label><input data-bind="mission.threats.sam" type="text"></div>
        </div>
        <div class="ed-field"><label data-i18n="editor.mission.threatsNote">Note menaces (libre)</label><textarea data-bind="mission.threats.note" rows="2"></textarea></div>
      </div>
    </details>

    <!-- S2 MISSION (brief simplifié) : objectifs + vols -->
    <details class="ed-section" data-section="s-mission" data-fmt="simple">
      <summary class="ui-fold-head"><span data-i18n="editor.simple.mission.summary">03 MISSION</span></summary>
      <div class="ed-content">
        <div class="ed-field">
          <label data-i18n="editor.mission.objectives">Objectifs principaux</label>
          <div class="ed-list" data-list="mission.objectives"></div>
          <button type="button" class="ed-btn-add" data-add="mission.objectives" data-i18n="editor.mission.addObjective">+ Ajouter un objectif</button>
        </div>
        <div class="ed-field">
          <label data-i18n="editor.simple.flights">Groupes</label>
          <div class="ed-img-list" id="s-flights-list"></div>
          <button type="button" class="ed-btn-add" id="s-flight-add" data-i18n="editor.simple.addFlight">+ Ajouter un groupe</button>
        </div>
        <div class="ed-field">
          <label data-i18n="editor.targets.label">Cibles</label>
          <div class="ed-targets" id="s-targets-list"></div>
          <button type="button" class="ed-btn-add" id="s-target-add" data-i18n="editor.targets.add">+ Ajouter une cible</button>
        </div>
      </div>
    </details>

    <!-- S3 COORDINATION (brief simplifié) : fréquences, terrains, METAR -->
    <details class="ed-section" data-section="s-coord" data-fmt="simple">
      <summary class="ui-fold-head"><span data-i18n="editor.simple.coord.summary">04 COORDINATION</span></summary>
      <div class="ed-content">
        <div class="ed-field">
          <label data-i18n="simple.freq">Fréquences</label>
          <div id="s-radio-items-list"></div>
          <button type="button" class="ed-btn-add" id="s-radio-item-add" data-i18n="editor.radio.addItem">+ Ajouter un item</button>
        </div>
        <div class="ed-field">
          <label data-i18n="simple.airfields">Terrains</label>
          <div id="s-airfields-list"></div>
          <button type="button" class="ed-btn-add" id="s-airfield-add" data-i18n="editor.mission.addFarp">+ Ajouter une base</button>
        </div>
        <div class="ed-field">
          <label data-i18n="editor.sitac.metar">METAR</label>
          <div style="display:flex;gap:8px;align-items:center;">
            <input data-bind="sitac.metar" type="text" placeholder="METAR" data-i18n-placeholder="placeholder.metar" style="flex:1;">
            <button type="button" class="ed-btn-add" id="s-metar-assistant-btn" data-i18n="editor.sitac.metarAssistant">Assistant METAR</button>
          </div>
          <div id="s-metar-slot"></div>
        </div>
      </div>
    </details>

    <!-- S4 PHOTOS (brief simplifié) -->
    <details class="ed-section" data-section="s-photos" data-fmt="simple">
      <summary class="ui-fold-head"><span data-i18n="editor.simple.photos.summary">05 PHOTOS</span></summary>
      <div class="ed-content">
        <div class="ed-img-list" id="s-photos-list"></div>
        <button type="button" class="ed-btn-add" id="s-photo-add" data-i18n="editor.simple.addPhoto">+ Ajouter une photo</button>
        <div class="ui-note" data-i18n="editor.simple.photoHelp">ou de la Recon Station : Exporter ▾ › Vers le briefing</div>
      </div>
    </details>

    <!-- 01 COVER -->
    <details class="ed-section" data-section="cover" data-fmt="full">
      <summary class="ui-fold-head"><span class="ttl-long" data-i18n="editor.cover.summary">02 OPÉRATION (COUVERTURE)</span><span class="ttl-short" data-i18n="editor.cover.summaryShort">02 OPÉRATION</span></summary>
      <div class="ed-content">
        <div class="ed-field"><label data-i18n="editor.cover.title">Titre opération</label><input data-bind="cover.title" type="text" placeholder="Titre de l'opération" data-i18n-placeholder="placeholder.coverTitle"></div>
        <div class="ed-field"><label data-i18n="editor.cover.narrative">Récit / Contexte</label><textarea data-bind="cover.narrative" rows="6"></textarea></div>
        <div class="ed-field">
          <label data-i18n="editor.cover.map">Carte d'opération (image)</label>
          <label class="ed-img-zone" data-img-bind="cover.mapImage">
            <input type="file" accept="image/*">
            <span class="img-text" data-i18n="editor.imgZone.tap">▲ TOUCHER POUR IMPORTER UNE CARTE ▲</span>
          </label>
        </div>
      </div>
    </details>

    <!-- 02 SITAC -->
    <details class="ed-section" data-section="sitac" data-fmt="full">
      <summary class="ui-fold-head"><span data-i18n="editor.sitac.summary">03 SITAC</span></summary>
      <div class="ed-content">
        <div class="ed-field"><label data-i18n="editor.sitac.date">Date SITAC (affichée)</label><input data-bind="sitac.date" type="text" placeholder="Date affichée" data-i18n-placeholder="placeholder.sitacDate"></div>
        <div class="ed-field">
          <label data-i18n="editor.sitac.points">Points de situation</label>
          <div class="ed-list" data-list="sitac.points"></div>
          <button type="button" class="ed-btn-add" data-add="sitac.points" data-i18n="editor.sitac.addPoint">+ Ajouter un point</button>
        </div>
        <div class="ed-field">
          <label data-i18n="editor.sitac.metar">METAR</label>
          <div style="display:flex;gap:8px;align-items:center;">
            <input data-bind="sitac.metar" type="text" placeholder="METAR" data-i18n-placeholder="placeholder.metar" style="flex:1;">
            <button type="button" class="ed-btn-add" id="metar-assistant-btn" data-i18n="editor.sitac.metarAssistant">Assistant METAR</button>
          </div>
        </div>
        <!-- Panneau Assistant METAR (10A + 10C) -->
        <details class="metar-panel" id="metar-assistant-panel" style="display:none;">
          <summary data-i18n="editor.sitac.metarAssistant">Assistant METAR</summary>
          <div class="ed-content" id="metar-assistant-content">
            <!-- Rendu dynamique par renderMetarAssistant() -->
          </div>
        </details>
        <div class="ed-field">
          <label data-i18n="editor.sitac.map">Carte SITAC (image)</label>
          <label class="ed-img-zone" data-img-bind="sitac.mapImage">
            <input type="file" accept="image/*">
            <span class="img-text" data-i18n="editor.imgZone.tap">▲ TOUCHER POUR IMPORTER UNE CARTE ▲</span>
          </label>
        </div>
      </div>
    </details>

    <!-- 03 MISSION -->
    <details class="ed-section" data-section="mission" data-fmt="full">
      <summary class="ui-fold-head"><span data-i18n="editor.mission.summary">04 APERÇU MISSION</span></summary>
      <div class="ed-content">
        <div class="ed-field">
          <label data-i18n="editor.mission.objectives">Objectifs principaux</label>
          <div class="ed-list" data-list="mission.objectives"></div>
          <button type="button" class="ed-btn-add" data-add="mission.objectives" data-i18n="editor.mission.addObjective">+ Ajouter un objectif</button>
        </div>
        <div class="ed-field">
          <label data-i18n="editor.targets.label">Cibles</label>
          <div class="ed-targets" id="targets-list"></div>
          <button type="button" class="ed-btn-add" id="target-add" data-i18n="editor.targets.add">+ Ajouter une cible</button>
        </div>
        <div class="ed-field">
          <label data-i18n="editor.mission.farp">FARP &amp; Aéroports</label>
          <div id="airfields-list"></div>
          <button type="button" class="ed-btn-add" id="airfield-add" data-i18n="editor.mission.addFarp">+ Ajouter une base</button>
        </div>
        <div class="ed-field-row">
          <div class="ed-field"><label data-i18n="editor.mission.tanks">Menaces — Chars</label><input data-bind="mission.threats.tanks" type="text"></div>
          <div class="ed-field"><label data-i18n="editor.mission.apc">Menaces — APC</label><input data-bind="mission.threats.apc" type="text"></div>
        </div>
        <div class="ed-field-row">
          <div class="ed-field"><label data-i18n="editor.mission.aaa">Menaces — AAA</label><input data-bind="mission.threats.aaa" type="text"></div>
          <div class="ed-field"><label data-i18n="editor.mission.sam">Menaces — SAM</label><input data-bind="mission.threats.sam" type="text"></div>
        </div>
        <div class="ed-field"><label data-i18n="editor.mission.threatsNote">Note menaces (libre)</label><textarea data-bind="mission.threats.note" rows="2"></textarea></div>
      </div>
    </details>

    <!-- 04 RADIO PLAN -->
    <details class="ed-section" data-section="radio" data-fmt="full">
      <summary class="ui-fold-head"><span data-i18n="editor.radio.summary">05 PLAN RADIO</span></summary>
      <div class="ed-content">
        <div class="ed-field">
          <label data-i18n="editor.radio.items">Items radio (max 6) — affichés sur la page 3</label>
          <div id="radio-items-list"></div>
          <button type="button" class="ed-btn-add" id="radio-item-add" data-i18n="editor.radio.addItem">+ Ajouter un item</button>
        </div>
        <div class="ui-note" data-i18n="editor.radio.help">Définissez ici les fréquences communes (ATC, MISSION, Groupes...). Vous les assignerez ensuite aux canaux radio par appareil ci-dessous.</div>
        <div class="ed-field" style="margin-top:8px;">
          <label data-i18n="editor.radio.aircraft">Plans radio par appareil</label>
          <div id="radio-aircraft-list"></div>
          <button type="button" class="ed-btn-add" id="radio-aircraft-add" data-i18n="editor.radio.addAircraft">+ Ajouter un appareil</button>
        </div>
        <div class="ui-note" data-i18n="editor.radio.helpAircraft">Pour chaque appareil, configurez les radios et leurs canaux. Si une image est fournie, elle remplace la table générée.</div>
      </div>
    </details>

    <!-- 05 PHASES -->
    <details class="ed-section" data-section="phases" data-fmt="full">
      <summary class="ui-fold-head"><span data-i18n="editor.phases.summary">06 MISSIONS</span></summary>
      <div class="ed-content">
        <div class="phase-bar">
          <button type="button" id="phase-prev" data-i18n-title="editor.phases.prev" title="Mission précédente">◄</button>
          <div class="phase-indicator" id="phase-indicator">—</div>
          <button type="button" id="phase-next" data-i18n-title="editor.phases.next" title="Mission suivante">►</button>
          <button type="button" id="phase-add" data-i18n-title="editor.phases.add" title="Ajouter une mission">+</button>
          <button type="button" id="phase-dup" data-i18n-title="editor.phases.dup" title="Dupliquer cette mission">⎘</button>
          <button type="button" id="phase-up" data-i18n-title="editor.phases.up" title="Monter la mission">↑</button>
          <button type="button" id="phase-down" data-i18n-title="editor.phases.down" title="Descendre la mission">↓</button>
          <button type="button" class="danger" id="phase-rm" data-i18n-title="editor.phases.remove" title="Supprimer cette mission">×</button>
        </div>
        <div id="phase-editor"></div>
      </div>
    </details>

    <!-- 07 ÉQUIPAGE -->
    <details class="ed-section" data-section="roster" data-fmt="full">
      <summary class="ui-fold-head"><span data-i18n="editor.roster.summary">07 ÉQUIPAGE</span></summary>
      <div class="ed-content">
        <div class="ui-note" style="margin-bottom:10px;" data-i18n="editor.roster.help">
          Définissez les pilotes par groupe ou sous-groupe. Une page d'ordre de bataille sera générée après l'aperçu mission si au moins un pilote est renseigné.
        </div>
        <div id="roster-groups-list"></div>
        <button type="button" class="ed-btn-add" id="roster-group-add" data-i18n="editor.roster.addGroup">+ Ajouter un groupe</button>
      </div>
    </details>

    <!-- 08 CHARTS (06 au brief simplifié) -->
    <details class="ed-section" data-section="charts">
      <summary class="ui-fold-head"><span data-fmt="simple" data-i18n="editor.charts.summarySimple">06 CHARTS</span><span data-fmt="full" data-i18n="editor.charts.summary">08 CHARTS</span></summary>
      <div class="ed-content">
        <div id="charts-list"></div>
        <div class="chart-adds">
          <button type="button" class="ed-btn-add" id="chart-add" data-i18n="editor.charts.add">+ Ajouter une chart</button>
          <button type="button" class="ed-btn-add" id="chart-ac" data-i18n="editor.charts.addAc">+ Charts…</button>
        </div>
      </div>
    </details>

    <!-- 09 ANNEXES -->
    <details class="ed-section" data-section="annexes" data-fmt="full">
      <summary class="ui-fold-head"><span data-i18n="editor.annexes.summary">09 ANNEXES</span></summary>
      <div class="ed-content">
        <div id="annexes-list"></div>
        <button type="button" class="ed-btn-add" id="annexe-add" data-i18n="editor.annexes.add">+ Ajouter une annexe</button>
      </div>
    </details>

    <!-- 10 WING — read-only consumer (édition dans HQ) -->
    <details class="ed-section" data-section="wing" data-fmt="full">
      <summary class="ui-fold-head"><span class="ttl-long" data-i18n="editor.wing.summary">10 CONFIGURATION WING</span><span class="ttl-short" data-i18n="editor.wing.summaryShort">10 CONFIG WING</span></summary>
      <div class="ed-content">

        <!-- Informations wing courantes (read-only) -->
        <div id="wing-ro-info" class="wing-ro-info"></div>

        <p class="ui-note wing-hq-note" data-i18n="editor.wing.hqHint">✦ Édition complète disponible dans HQ</p>

      </div>
    </details>

    <!-- 11 META (dernière section ; 07 au brief simplifié) -->
    <details class="ed-section" data-section="meta">
      <summary class="ui-fold-head"><span data-fmt="simple" data-i18n="editor.meta.summarySimple">07 MÉTADONNÉES</span><span data-fmt="full" data-i18n="editor.meta.summary">11 MÉTADONNÉES</span></summary>
      <div class="ed-content">
        <div class="ed-field"><label data-i18n="editor.meta.classification">Classification</label>
            <select data-bind="meta.classification">
              <option value="confidential"    data-i18n="classif.confidential">CONFIDENTIEL DÉFENSE</option>
              <option value="secret"          data-i18n="classif.secret">SECRET DÉFENSE</option>
              <option value="top-secret"      data-i18n="classif.top-secret">TRÈS SECRET</option>
              <option value="unclassified"    data-i18n="classif.unclassified">NON CLASSIFIÉ</option>
              <option value="nato-restricted" data-i18n="classif.nato-restricted">NATO RESTRICTED</option>
              <option value="nato-secret"     data-i18n="classif.nato-secret">NATO SECRET</option>
            </select>
          </div>
        <div class="ed-field"><label data-i18n="editor.meta.docRef">Référence document</label><input data-bind="meta.docRef" type="text" placeholder="Référence du document" data-i18n-placeholder="placeholder.docRef"></div>
        <div class="ui-note" data-i18n="editor.meta.help">Métadonnées présentes dans tous les pieds de page.</div>
      </div>
    </details>

    <div class="ui-note" data-wing-label style="text-align:center; padding:6px 4px;">
      <span data-wing-line hidden>◆ MY WING ◆<br></span>
      <span data-i18n="editor.autoSave">Sauvegarde locale automatique</span><br>
      <span data-i18n="editor.exportTip">Sauvegardez le travail pour garder le briefing et vos gabarits</span>
    </div>
  </aside>

  <!-- ============ PREVIEW ============ -->
  <main class="preview-wrap" id="preview-wrap">
    <div id="preview"></div>
  </main>
  <button type="button" class="bg-full-btn" id="bg-full-btn" aria-pressed="false"></button>

</div>

<!-- ============ MOBILE TAB BAR ============ -->
<nav class="tab-bar ui-tabbar" id="tab-bar" role="tablist" data-i18n-aria-label="tab.bar.aria" aria-label="Sections du briefing">
  <button type="button" data-tab="header" role="tab" aria-selected="false"><span class="tab-ico">▤</span><span data-i18n="tab.header">En-tête</span></button>
  <button type="button" data-tab="s-situation" data-fmt="simple" role="tab" aria-selected="false"><span class="tab-ico">▣</span><span data-i18n="tab.sitac">Sitac</span></button>
  <button type="button" data-tab="sitac" data-fmt="full" role="tab" aria-selected="false"><span class="tab-ico">▣</span><span data-i18n="tab.sitac">Sitac</span></button>
  <button type="button" data-tab="s-mission" data-fmt="simple" role="tab" aria-selected="false"><span class="tab-ico">✈</span><span data-i18n="tab.mission">Mission</span></button>
  <button type="button" data-tab="mission" data-fmt="full" role="tab" aria-selected="false"><span class="tab-ico">✈</span><span data-i18n="tab.mission">Mission</span></button>
  <button type="button" data-tab="s-coord" data-fmt="simple" role="tab" aria-selected="false"><span class="tab-ico">📻</span><span data-i18n="tab.coord">Coord.</span></button>
  <button type="button" data-tab="radio" data-fmt="full" role="tab" aria-selected="false"><span class="tab-ico">📻</span><span data-i18n="tab.coord">Coord.</span></button>
  <button type="button" data-tab="s-photos" data-fmt="simple" role="tab" aria-selected="false"><span class="tab-ico">🖼</span><span data-i18n="tab.simple.photos">Photos</span></button>
  <button type="button" data-tab="annexes" data-fmt="full" role="tab" aria-selected="false"><span class="tab-ico">📎</span><span data-i18n="tab.annexes">Annexes</span></button>
  <button type="button" data-tab="meta" role="tab" aria-selected="false"><span class="tab-ico">⚙</span><span data-i18n="tab.meta">Méta</span></button>
  <button type="button" data-tab="preview" role="tab" aria-selected="false"><span class="tab-ico">◈</span><span data-i18n="tab.preview">Aperçu</span></button>
</nav>

<!-- ============ EMBEDDED WING CONFIG (generic default) ============ -->
<script>
/* DEFAULT_WING_CONFIG is generated by build_html.py.
   It contains the wing branding + squadrons + base64-encoded logos.
   A wing's own config is imported in HQ.
   See `wing_config.json` schema in DOCS for the full format. */
const DEFAULT_WING_CONFIG = JSON.parse(__DEFAULT_WING_CONFIG__);
/* The former default "WG" logo: a wing.logo equal to it, byte for byte, is read as the new default (in memory only; storage is rewritten by HQ, on a gesture). */
const LEGACY_WG_LOGO = __LEGACY_WG_LOGO__;
/* The former default cover stamp: a wing.hqStamp equal to it, byte for byte, is read as the new default (in memory only; a stamp the user typed keeps its text). */
const LEGACY_HQ_STAMP = 'HQ \u2591 MY WING';
function wingLegacyLogo(cfg) {
  if (cfg && typeof cfg === 'object' && cfg.wing && typeof cfg.wing === 'object') {
    if (cfg.wing.logo === LEGACY_WG_LOGO) cfg.wing.logo = DEFAULT_WING_CONFIG.wing.logo;
    if (cfg.wing.hqStamp === LEGACY_HQ_STAMP) cfg.wing.hqStamp = DEFAULT_WING_CONFIG.wing.hqStamp;
  }
  return cfg;
}
</script>

<!-- ============ APPLICATION ============ -->
<script>
'use strict';

/* =====================================================
   DCS WORLD BRIEFING GENERATOR v2
   Tablet-ready, offline-first
   ===================================================== */

const STORAGE_KEY = 'briefing_state_v2';
const KEY_WING     = 'wing_config_v1';
const KEY_THEME    = 'theme_v1';
const KEY_LANG     = 'lang_v1';  // Phase 9 — i18n FR/EN
const IMG_MAX_WIDTH = 1600;
const IMG_JPEG_QUALITY = 0.82;
const IMG_RECOMPRESS_THRESHOLD = 800 * 1024;  // 800 Ko base64 : seuil de déclenchement recompression auto

/* ============= i18n FR/EN (Phase 9 — v2.2.0) =============
   Architecture :
   - I18N : dictionnaires clés-valeurs par langue (notation pointée par domaine)
   - CURRENT_LANG : état courant ('fr' | 'en')
   - t(key) : résolution d'une clé avec fallback FR
   - initLang() : lecture localStorage + détection navigator.language
   - setLang(lang) : bascule + persistance + mise à jour DOM
   - applyI18nStatic() : peuple les éléments data-i18n* dans le DOM

   CLASSIF_LEGACY_MAP : migration des anciennes valeurs textuelles de
   meta.classification vers les clés canoniques. Les labels affichés
   sont désormais gérés par I18N (classif.*), pas stockés dans le state. */

const I18N = {
  fr: {
    'ui.cancel': 'Annuler',
    'f.search': 'Rechercher…',
    'ui.close': 'Fermer',
    'ui.restore': 'Restaurer',
    'ui.restore.refused': 'Restauration impossible : les données ont changé depuis.',
    'ui.split': 'Largeur des zones — glisser ; double-clic : largeur d’origine',
    'ui.full': 'Briefing sur toute la fenêtre',
    'ui.fullOff': 'Revenir à l’éditeur (Échap)',
    'bg.edit.tip': 'Entrée : valider · Échap : annuler',
    'bg.edit.tipm': 'Ctrl+Entrée : valider · Échap : annuler',
    'bg.edit.tipc': 'Entrée : valider · Tab : case suivante · Échap : annuler',
    'bg.edit.go': '✎ Modifier {bloc}',
    'bg.vide.objective': 'Objectif',
    'bg.vide.ref': 'Référence',
    'bg.edit.ed': 'Se change dans l’éditeur — un clic l’y ouvre',
    'ui.foldall': 'Tout replier',
    'ui.unfoldall': 'Tout déplier',
    'ui.more': 'Autres commandes',
    'ui.more.lang': 'Langue',
    'ui.fmt': 'Format',
    'ui.pages': 'Pages',
    'ui.fname': 'Nom du fichier',
    'ui.export': 'Exporter',
    'ui.all': 'Toutes',
    'modal.export.pick': 'Choisir…',
    'ui.verb.delete': 'Supprimer',
    'ui.verb.clear': 'Effacer',
    // ── Toolbar ──
    'toolbar.save':           'Sauvegarder',
    'toolbar.load':           'Ouvrir…',
    'toolbar.export':         'Exporter',
    'toolbar.reset':          'Effacer',
    'toolbar.load.tooltip':   'Ouvrir un travail de Mission Plan (JSON)',
    'fx.title': 'Importer',
    'fx.brief': 'Importer un briefing…',
    'fx.brief.n': 'Sauvegarde du travail (.json) : son briefing remplace celui en cours.',
    'work.save.tip':          'Sauvegarder tout le travail de Mission Plan (JSON)',
    'toolbar.export.tooltip': 'Exporter en PDF, en PNG ou vers le kneeboard',
    'toolbar.reset.tooltip':  'Effacer…',
    'toolbar.theme.tooltip':  'Thème graphique',
    'toolbar.lang.tooltip':   'Passer en anglais',
    'tab.bar.aria':           'Sections du briefing',
    'preview.overflowWarning': '⚠ Contenu tronqué',
    'toast.missingSquadrons': '⚠ Ce briefing référence {0} escadron(s) absent(s) du wing courant : {1}. Importez le wing correspondant.',
    // ── Document ──
    // ── Tab bar ──
    'tab.header':  'En-tête',
    'tab.meta':    'Méta',
    'tab.sitac':   'Sitac',
    'tab.mission': 'Mission',
    'tab.coord':   'Coord.',
    'tab.annexes': 'Annexes',
    'tab.preview': 'Aperçu',
    // ── Modale export ──
    'modal.export.close':          'Fermer',
    'modal.export.title':          'Exporter le briefing',
    'modal.export.pdf.desc':       'Impression système',
    'modal.export.png.desc':       'Impression haute définition · 2 000 × 2 828, A4',
    'modal.export.kb.desc':        'Page de kneeboard · JPEG 1 414 × 2 000, envoyée au Flight Configurator, dans le groupe choisi',
    'modal.export.kb.send':        'Envoyer',
    'modal.export.rr.desc':        'PDF déposé sur la fiche de la mission, dans la Ready Room',
    'modal.export.rr.mission':     'Mission',
    'modal.export.rr.sending':     'Envoi…',
    'toast.kb.sent.one':           '1 page envoyée au kneeboard de {g}',
    'toast.kb.sent.many':          '{n} pages envoyées au kneeboard de {g}',
    'toast.kb.nogroup':            'Créez d’abord un groupe dans le Flight Configurator.',
    'modal.export.png.checkAll':   'Tout cocher',
    'modal.export.png.uncheckAll': 'Tout décocher',
    // ── Section 00 META ──
    'editor.header.summary':      '01 EN-TÊTE',
    'editor.meta.summary':        '11 MÉTADONNÉES',
    'editor.meta.summarySimple':  '07 MÉTADONNÉES',
    'sum.pt.1': '{n} point', 'sum.pt.n': '{n} points',
    'sum.obj.1': '{n} objectif', 'sum.obj.n': '{n} objectifs',
    'sum.item.1': '{n} item', 'sum.item.n': '{n} items',
    'sum.photo.1': '{n} photo', 'sum.photo.n': '{n} photos',
    'sum.mission.1': '{n} mission', 'sum.mission.n': '{n} missions',
    'sum.group.1': '{n} groupe', 'sum.group.n': '{n} groupes',
    'sum.chart.1': '{n} chart', 'sum.chart.n': '{n} charts',
    'sum.annexe.1': '{n} annexe', 'sum.annexe.n': '{n} annexes',
    'sum.sq.1': '{n} escadron', 'sum.sq.n': '{n} escadrons',
    'editor.meta.operation':      'Opération',
    'editor.meta.missionCode':    'Mission',
    'editor.meta.date':           'Date',
    'meta.hqWhen': 'Reprendre de la mission d’HQ : {when}',
    'editor.meta.classification': 'Classification',
    'editor.meta.docRef':         'Référence document',
    'editor.meta.help':           'Métadonnées présentes dans tous les pieds de page.',
    // ── Section 01 COVER ──
    'editor.cover.summary':      '02 OPÉRATION (COUVERTURE)',
    'editor.cover.summaryShort': '02 OPÉRATION',
    'editor.cover.title':        'Titre opération',
    'editor.cover.narrative':    'Récit / Contexte',
    'editor.cover.map':          'Carte d\'opération (image)',
    // ── Section 02 SITAC ──
    'editor.sitac.summary':  '03 SITAC',
    'editor.sitac.date':     'Date SITAC (affichée)',
    'editor.sitac.points':   'Points de situation',
    'editor.sitac.addPoint': '+ Ajouter un point',
    'editor.sitac.metar':           'METAR',
    'editor.sitac.map':      'Carte SITAC (image)',
    // ── Section 03 MISSION ──
    'editor.mission.summary':      '04 APERÇU MISSION',
    'editor.mission.objectives':   'Objectifs principaux',
    'editor.mission.addObjective': '+ Ajouter un objectif',
    'editor.mission.farp':         'FARP & Aéroports',
    'editor.mission.addFarp':      '+ Ajouter une base',
    'editor.mission.icao':         'ICAO',
    'editor.mission.name':         'Nom',
    'editor.mission.farpCheck':    'FARP',
    'editor.mission.rwyAirport':   'Piste en service',
    'editor.mission.rwyFarp':      'Cap D/A',
    'editor.mission.atc':          'ATC',
    'editor.mission.tanks':        'Menaces — Chars',
    'editor.mission.apc':          'Menaces — APC',
    'editor.mission.aaa':          'Menaces — AAA',
    'editor.mission.sam':          'Menaces — SAM',
    'editor.mission.threatsNote':  'Note menaces (libre)',
    // ── Section 04 RADIO ──
    'editor.radio.summary':      '05 PLAN RADIO',
    'editor.radio.items':        'Items radio — cochez jusqu\'à 6 pour l\'aperçu',
    'editor.radio.addItem':      '+ Ajouter un item',
    'editor.radio.help':         'Définissez ici les fréquences communes (ATC, MISSION, Groupes...). Vous les assignerez ensuite aux canaux radio par appareil ci-dessous.',
    'editor.radio.aircraft':     'Plans radio par appareil',
    'editor.radio.addAircraft':  '+ Ajouter un appareil',
    'editor.radio.helpAircraft': 'Pour chaque appareil, configurez les radios et leurs canaux. Si une image est fournie, elle remplace la table générée.',
    'editor.radio.customName':   'Nom personnalisé',
    'editor.radio.radioName':    'Nom de la radio',
    'editor.radio.none':         '— Aucune —',
    'editor.radio.noRadio':      'Aucune radio',
    'editor.radio.other':        'Autre radio…',
    'editor.radio.labelEx':      'Libellé',
    'editor.radio.freqLabel':    'Fréq.',
    'editor.radio.chLabel':      'Ch.',
    'editor.radio.chanLabel':    'Libellé',
    'editor.radio.chanFreq':     'Fréq.',
    'editor.radio.imgNote':      '⚠ Image fournie : la table sera remplacée par l\'image dans le briefing.',
    'editor.radio.delAircraftConfirm': 'Supprimer la configuration radio de l\'appareil',
    'editor.radio.delChanAriaLabel':   'Supprimer canal',
    'editor.radio.delAircraftAriaLabel': 'Supprimer appareil',
    'editor.radio.freeFreqTooltip':   'Fréquence libre — tap pour passer en Item global',
    'editor.radio.globalItemTooltip': 'Item global — tap pour passer en Fréquence libre',
    // ── Section 05 PHASES ──
    'editor.phases.summary': '06 MISSIONS',
    'editor.phases.prev':    'Mission précédente',
    'editor.phases.next':    'Mission suivante',
    'editor.phases.add':     'Ajouter une mission',
    'editor.phases.dup':     'Dupliquer cette mission',
    'editor.phases.up':      'Monter la mission',
    'editor.phases.down':    'Descendre la mission',
    'editor.phases.remove':  'Supprimer cette mission',
    'editor.phases.dupSuffix':     ' (copie)',
    'editor.phases.deleteConfirm': 'Supprimer la mission',
    'editor.phases.objective':     'Objectif',
    'editor.phases.title':         'Titre de la mission',
    'editor.phases.flightPlan':    'Plan de vol',
    'editor.phases.threatLevel':   'Niveau de menace',
    'editor.phases.notes':         'Notes / repères tactiques',
    'editor.phases.images':        'Images de mission (pages dédiées, 2 par page)',
    'editor.phases.execSteps':     'Étapes d\'exécution',
    'editor.phases.addStep':       '+ Ajouter une étape',
    'editor.phases.addImage':      '+ Ajouter une image',
    'editor.phases.squadron':      'Escadron affecté',
    'editor.phases.subgroup':      'Sous-groupe',
    'editor.phases.subgroupHint':  '(optionnel)',
    'editor.phases.aircraft':      'Appareil utilisé',
    'editor.phases.guestName':     'Nom de l\'escadron',
    'editor.phases.guestSub':      'Nom du groupe',
    'editor.phases.guestAircraft': 'Appareil',
    'editor.phases.guestOption':   '— Escadron invité... —',
    'editor.phases.addSubtask':    '+ Sous-tâche',
    'editor.phases.noImage':          'Aucune image. Toucher « + Ajouter une image ».',
    'editor.phases.imgTitle':          'Titre / tâche associée',
    'editor.phases.imgCaption':        'Commentaire / légende',
    'editor.phases.imgCaptionPlaceholder': 'Commentaire optionnel affiché sous l\'image',
    'editor.phases.noMission':     'Aucune mission définie.',
    'editor.phases.addFirst':      'Touchez + pour ajouter une mission.',
    'editor.phases.indicatorLabel':'Mission',
    // ── Section 07 ROSTER ──
    'editor.roster.summary':  '07 ÉQUIPAGE',
    'editor.roster.help':     'Définissez les pilotes par groupe ou sous-groupe. Une page d\'ordre de bataille sera générée après l\'aperçu mission si au moins un pilote est renseigné.',
    'editor.roster.addGroup': '+ Ajouter un groupe',
    'editor.roster.noGroup':  'Aucun groupe. Toucher « + Ajouter un groupe ».',
    'editor.roster.noPilot':  'Aucun pilote.',
    'editor.roster.delGroupConfirm': 'Supprimer ce groupe ?',
    'editor.roster.pilotPlaceholder':    'Nom / indicatif pilote',
    'editor.roster.callsignPlaceholder': 'Indicatif',
    'editor.roster.pilotsLabel': 'Pilotes',
    // ── Section 08 CHARTS ──
    'editor.charts.summary':       '08 CHARTS',
    'editor.charts.add':           '+ Ajouter une chart',
    'editor.charts.addAc':         '+ Charts…',
    'editor.charts.summarySimple': '06 CHARTS',
    'ac.close':                    'Fermer',
    'ac.cancel':                   'Annuler',
    'ac.go.one':                   'Ajouter 1 chart',
    'ac.go.many':                  'Ajouter {0} charts',
    'ac.th':                       'Théâtre',
    'ac.th.mission':               'Théâtre de la mission',
    'editor.charts.noChart':       'Aucune chart. Toucher « + Ajouter une chart ».',
    'editor.charts.airportLabel':  'Nom de l\'aéroport / chart',
    // ── Section 09 ANNEXES ──
    'editor.annexes.summary':  '09 ANNEXES',
    'editor.annexes.add':      '+ Ajouter une annexe',
    'editor.annexes.noAnnex':      'Aucune annexe. Toucher « + Ajouter une annexe ».',
    'editor.annexes.titleLabel':    'Titre',
    'editor.annexes.captionLabel':  'Commentaire / légende',
    'editor.annexes.captionPlaceholder': 'Commentaire optionnel affiché sous l\'image',
    // ── Section 10 WING ──
    'editor.wing.summary':      '10 CONFIGURATION WING',
    'editor.wing.summaryShort': '10 CONFIG WING',
    'editor.wing.hqHint':        '✦ Édition complète disponible dans HQ',
    'editor.wing.roWing':        'Wing actif',
    'editor.wing.roSquadrons':   'Escadrons enregistrés',
    'msg.failed':                '⚠ L’opération a échoué.',
    'msg.notImage':              '⚠ Le fichier doit être une image.',
    'msg.imageUnreadable':       '⚠ Image illisible.',
    'msg.exportFailed':          '⚠ Export impossible.',
    // ── Shared editor strings ──
    'editor.imgZone.tap':     '▲ TOUCHER POUR IMPORTER UNE CARTE ▲',
    'editor.imgZone.tapLogo': '▲ TOUCHER POUR IMPORTER UN LOGO ▲',
    'editor.autoSave':        'Sauvegarde locale automatique',
    'editor.exportTip':       'Sauvegardez le travail pour garder le briefing et vos gabarits',
    // ── Strings résiduelles externalisées (Étape C) ──
    'select.noSquadron':           '— Aucun escadron —',
    'select.noAircraft':           '— Aucun —',
    'editor.wing.ac.helis':        'Hélicoptères',
    'editor.wing.ac.planes':       'Avions',
    'editor.wing.ac.mods':         'Hors jeu de base',
    'editor.wing.ac.other':        'Autre type (mod)…',
    'editor.wing.ac.modPh':        'Type tel qu\'il s\'écrit dans le .miz',
    'select.noGroup':              '— Sélectionner un groupe —',
    'select.customAircraft':       '— Autre (libre) —',
    'select.noItem':               '— Item —',
    'select.modulation':           'Modulation',
    'select.radioItem':            'Item radio',
    'phase.newTitle':              'Nouvelle mission',
    'placeholder.guestName':       'Indicatif',
    'placeholder.guestSub':        'Sous-groupe (optionnel)',
    'placeholder.guestAircraft':   'Type d\'appareil',
    'placeholder.subgroup':        'Sous-groupe',
    'placeholder.imgTitle':        'Titre de l\'image',
    'placeholder.chartName':       'Nom de la carte',
    'placeholder.annexeTitle':     'Titre de l\'annexe',
    'placeholder.metar':     'METAR',
    'placeholder.coverTitle': 'Titre de l\'opération',
    'placeholder.sitacDate': 'Date affichée',
    'placeholder.operation': 'Nom de l\'opération',
    'placeholder.missionCode': 'Code mission',
    'placeholder.date':      'AAAA-MM-JJ',
    'placeholder.time':      'hh:mm',
    'placeholder.docRef':    'Référence du document',
    'editor.image.label':         'Image',
    'editor.imgZone.tapShort':    '▲ TOUCHER POUR IMPORTER ▲',
    'editor.imgCard.remove':      'Suppr.',
    'editor.phases.moveUp':       'Monter',
    'editor.phases.moveDown':     'Descendre',
    'phase.defaultMapTitle':      'Carte phase',
    'preview.objectives':             'Objectifs',
    'preview.sitrepPoints':           'Points de Situation',
    'preview.metar':                  'METAR',
    'preview.sitacImgCaption':        'SITUATION TACTIQUE',
    'preview.noPoints':               'Aucun point renseigné',
    'preview.metarMissing':           '— METAR NON RENSEIGNÉ —',
    'preview.threatTanks':            '◣ Chars / MBT',
    'preview.threatApc':              '◣ APC / VBL',
    'preview.threatAaa':              '◣ AAA',
    'preview.threatSam':              '◣ SAM',
    'editor.phases.aircraftSigle':    'APPAREIL',
    'editor.roster.groupSigle':       'GROUPE',
    'editor.roster.groupSelectLabel': 'Groupe / sous-groupe (depuis les missions)',
    'editor.roster.addPilot':         '+ Ajouter un pilote',
    // Éditeur radio — strings oubliées
    'editor.radio.radiosChannelsLabel':  'Radios & canaux',
    'editor.radio.addRadio':             '+ Ajouter une radio',
    'editor.radio.addChannel':           '+ Canal',
    // Preview — strings oubliées
    'preview.theaterMap':                'CARTE THÉÂTRE',
    'preview.radioAnnexHeader':          'ANNEXE · PLAN RADIO',
    'preview.airportFallback':           'AÉROPORT',
    'preview.noMapProvided':             '◯ AUCUNE CARTE FOURNIE ◯',
    'preview.receivedOn':                'REÇU LE',
    'preview.atc':                       'ATC',
    'preview.autoinfo':                  'Auto-info',
    'preview.capLabel':                  'Cap D/A',
    'preview.noRadioItems':              'Aucun item radio défini',
    'preview.noRadioConfig':             'Aucune radio configurée pour cet appareil',
    'preview.guestFallback':             'INVITÉ',
    // Misc strings dynamiques
    'editor.phases.subtaskPlaceholder':  'Sous-tâche',
    'toast.exportSingle':                '1 page exportée ✓',
    'toast.exportMulti':                 'pages exportées ✓',
    'error.canvasToBlob':                'Conversion canvas → blob PNG échouée',
    'editor.imgZone.removeImageAria': 'Retirer l\'image',
    'editor.annexes.numSigle':        'ANNEXE',
    // ── Toasts ──
    'toast.briefingSaved':     'Briefing exporté ✓',
    'toast.briefingLoaded':    'Briefing chargé ✓',
    'toast.briefingReset':     'Briefing vidé ✓',
    'toast.briefingOptimized': 'Briefing optimisé — {n} image(s) recompressée(s) ✓',
    'toast.briefingOptimizedOnLoad': 'Briefing optimisé au chargement — {n} image(s) ✓',
    'toast.imageCompressing':  'Compression image...',
    'toast.imageLoaded':       'Image chargée ✓',
    'toast.logoInvalid':       '⚠ Logo invalide : ',
    'toast.fileUnreadable':    '⚠ Lecture impossible',
    'rej.json':                '⚠ Fichier illisible : ce n’est pas du JSON.',
    'rej.format':              '⚠ Format « {x} » non pris en charge ici (attendu : {list}).',
    'rej.unknown':             'inconnu',
    'rej.notBriefing':         '⚠ Ce fichier n\'est pas un briefing.',
    'rej.noBrief':             'Aucun briefing dans cette sauvegarde.',
    'fmt.briefing':            'briefing',
    'toast.exportGenProgress': 'Génération ',
    // ── Confirmations ──
    'confirm.resetBriefing.title': 'Effacer le briefing ?',
    'confirm.resetBriefing.text': 'Tout le briefing sera effacé. Cela ne se défait pas.',
    'confirm.deletePhase.title': 'Supprimer la mission {n} ?',
    'confirm.deletePhase.text': 'La mission et son contenu seront supprimés. Cela ne se défait pas.',
    'confirm.deleteRadioAc.title': 'Supprimer la configuration radio de l\'appareil {n} ?',
    'confirm.deleteRadioAc.text': 'Ses radios seront supprimées. Cela ne se défait pas.',
    'confirm.deleteGroup.title': 'Supprimer ce groupe ?',
    'confirm.deleteGroup.text': 'Ses pilotes seront supprimés. Cela ne se défait pas.',
    // ── Aperçu rendu (preview) ──
    'preview.missionOverview':   'APERÇU MISSION',
    'preview.squadronsEngaged':  'Escadrons Engagés',
    'preview.farpAirports':      'FARP & Aéroports',
    'preview.radioPlan':         'Plan Radio',
    'preview.threatsIdentified': 'Menaces Identifiées',
    'preview.rosterPage':        'ÉQUIPAGE · ORDRE DE BATAILLE',
    'preview.radioAnnex':        'ANNEXE · PLAN RADIO',
    'preview.chartPage':         'CHART · AÉROPORT',
    'preview.objective':         '◆ Objectif',
    'preview.execution':         '◆ Exécution',
    'preview.flightPlan':        '◆ Plan de Vol',
    'preview.tacticalNotes':     '◆ Notes Tactiques',
    'preview.noSteps':           'Aucune étape',
    'preview.missionSingular':   'Mission',
    'preview.missionPlural':     'Missions',
    'preview.rosterName':        'NOM / INDICATIF',
    'preview.rosterCallsign':    'CALLSIGN',
    // ── Niveaux de menace ──
    'threatLevel.low':      'Faible',
    'threatLevel.moderate': 'Modéré',
    'threatLevel.high':     'Élevé',
    // ── Classifications ──
    'classif.confidential':    'CONFIDENTIEL DÉFENSE',
    'classif.secret':          'SECRET DÉFENSE',
    'classif.top-secret':      'TRÈS SECRET',
    'classif.unclassified':    'NON CLASSIFIÉ',
    'classif.nato-restricted': 'NATO RESTRICTED',
    'classif.nato-secret':     'NATO SECRET',
    // ── Thèmes graphiques ──
    'theme.cw-nato':      'Cold War OTAN',
    'theme.cw-soviet':    'Cold War soviétique',
    'theme.modern-nato':  'OTAN moderne',
    'theme.modern-east':  "Bloc de l’Est moderne",
    'theme.cartes-nuit':  "Salle des cartes · nuit",
    'theme.cartes-jour':  "Salle des cartes · jour",
    'theme.archives-jour':  "Archives · jour",
    'theme.archives-nuit':  "Archives · nuit",
    'ar.form': 'Formulaire BG-1',
    'ar.formSub': 'Rédaction du briefing',
    'op.situation': 'Situation',
    'op.mission': 'Mission',
    'op.execution': 'Exécution',
    'op.signal': 'Transmissions',
    'op.support': 'Soutien',
    'op.general': 'Généralités',
    'op.enemy': 'Forces ennemies',
    'op.see': 'Voir annexe {x}.',
    'op.weather': 'Météo',
    'op.net': 'Réseau',
    'op.freq': 'Fréq.',
    'op.mod': 'Mod.',
    'op.icao': 'OACI',
    'op.field': 'Terrain',
    'op.rwy': 'Piste',
    'op.atc': 'ATC',
    'op.chart': "Plan d'aérodrome : annexe {x}.",
    'op.charts': "Plans d'aérodrome : annexes {x}.",
    'op.and': 'et',
    'op.annex': 'ANNEXE',
    'op.enemyTitle': 'FORCES ENNEMIES',
    'op.chartTitle': 'PLAN',
    // ── Affichage : le format du brief, Standard · Avancé ──
    'toolbar.display':            'Affichage',
    'toolbar.display.tip':        'Format du brief',
    'dsp.format':                 'Format du brief',
    'dsp.format.standard':        'Standard',
    'dsp.format.advanced':        'Avancé',
    'dsp.format.note':            'Standard : une page de mission et des pages de photos. Avancé : onze sections.',
    'dsp.mode':                   'Aperçu et export',
    'dsp.mode.day':               'Jour',
    'dsp.mode.night':             'Nuit',
    'toolbar.subtitle':           'BRIEFING DE MISSION',
    'app.short':                  'B·G',
    // ── Carte du Route Planner (v2.5.0) ──
    'rpmap.title':        'Placer la carte du Route Planner',
    'rpmap.titleRs':      'Placer la photo de la Recon Station',
    'rpmap.simpleMap':    'Carte — page carte · menaces · cibles',
    'rpmap.simplePhoto':  'Photo — pages de photos',
    'rpmap.fullSitac':    'Carte de SITAC',
    'rpmap.fullCover':    'Carte de couverture',
    'rpmap.fullPhase':    'Documents — mission {n}',
    'rpmap.fullAnnex':    'Annexe (nouvelle page)',
    'rpmap.replace':      'Une carte est déjà en place : elle sera remplacée.',
    'rpmap.cancel':       'Annuler',
    'rpmap.place':        'Placer',
    'toast.rpmapPlaced':  'Carte placée.',
    'toast.rsPhotoPlaced': 'Photo placée.',
    // ── Gabarits ──
    'tpl.head': 'Gabarits',
    'tpl.newFrom': 'Nouveau depuis un gabarit…',
    'tpl.saveAs': 'Enregistrer comme gabarit…',
    'tpl.title': 'Gabarits',
    'tpl.saveLbl': 'Enregistrer ce briefing comme gabarit',
    'tpl.name': 'Nom',
    'tpl.save': 'Enregistrer',
    'tpl.keeps': 'Garde : format, classification, terrains, plan radio, menaces, missions (titre, appareil, sous-groupe, déroulé, notes).',
    'tpl.drops': 'Vide : opération, n°, date, heure, référence, couverture, SITAC, METAR, objectifs, cibles, équipages, images.',
    'tpl.mine': 'Mes gabarits',
    'tpl.use': 'Utiliser',
    'tpl.ren': 'Renommer',
    'tpl.del': 'Supprimer',
    'tpl.empty': 'Aucun gabarit. Préparez un briefing type, puis « Enregistrer ».',
    'tpl.bad': 'Les gabarits de ce navigateur ne se lisent pas : ils ne sont ni affichés ni remplacés.',
    'tpl.travel': 'Les gabarits partent avec « Sauvegarder ». « Ouvrir… » ajoute ceux du fichier sans retirer les vôtres ; « Effacer » et « Exemple » n’y touchent pas.',
    'tpl.close': 'Fermer',
    'tpl.defaultName': 'Gabarit',
    'tpl.typeSuffix': 'type',
    'tpl.fmt.simple': 'Standard',
    'tpl.fmt.full': 'Avancé',
    'tpl.mission.one': '{n} mission',
    'tpl.mission.many': '{n} missions',
    'tpl.freq.one': '{n} fréquence',
    'tpl.freq.many': '{n} fréquences',
    'tpl.months': 'janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.',
    'tpl.replace.title': 'Remplacer le gabarit « {0} » ?',
    'tpl.replace.text': 'Sa trame devient celle du briefing en cours.',
    'tpl.replace.verb': 'Remplacer',
    'tpl.use.title': 'Nouveau briefing depuis « {0} » ?',
    'tpl.use.text': 'Le briefing en cours est remplacé. Sauvegardez le travail d’abord pour le garder.',
    'tpl.delete.title': 'Supprimer le gabarit « {0} » ?',
    'tpl.delete.text': 'Il disparaît de ce navigateur ; un fichier de travail sauvegardé le garde.',
    'toast.tplSaved': 'Gabarit « {0} » enregistré.',
    'toast.tplUsed': 'Nouveau briefing depuis « {0} ».',
    'toast.tplDeleted': 'Gabarit supprimé.',
    'toast.tplFull': 'Gabarit non enregistré : le stockage du navigateur est plein.',
    'toast.tplBad': 'Gabarit non enregistré : les gabarits de ce navigateur ne se lisent pas.',
    'toast.storageFull':  '⚠ Mémoire du navigateur pleine : le briefing n\'est plus enregistré.',
    'tab.simple.photos':          'Photos',
    'editor.meta.time':           'Heure (L)',
    'editor.simple.situation.summary': '02 SITUATION',
    'editor.simple.mission.summary':   '03 MISSION',
    'editor.simple.coord.summary':     '04 COORDINATION',
    'editor.simple.photos.summary':    '05 PHOTOS',
    'editor.simple.flights':      'Groupes',
    'editor.simple.flightNum':    'GROUPE',
    'editor.simple.photoNum':     'PHOTO',
    'editor.simple.count':        'Nombre',
    'editor.simple.addFlight':    '+ Ajouter un groupe',
    'editor.simple.addPhoto':     '+ Ajouter une photo',
    'editor.simple.noFlights':    'Aucun groupe. Toucher « + Ajouter un groupe ».',
    'editor.simple.noPhotos':     'Aucune photo. Toucher « + Ajouter une photo ».',
    'editor.simple.up':           'Monter',
    'editor.simple.down':         'Descendre',
    'editor.simple.map':          'Carte (image)',
    'editor.simple.mapHelp':      'ou du Route Planner : Exporter ▾ › Image pour le briefing…',
    'editor.simple.photoHelp':    'ou de la Recon Station : Exporter ▾ › Vers le briefing',
    'editor.targets.label':       'Cibles',
    'editor.targets.add':         '+ Ajouter une cible',
    'editor.targets.num':         'N°',
    'editor.targets.nature':      'Nature',
    'editor.targets.position':    'Position',
    'editor.targets.remark':      'Remarque',
    'editor.targets.empty':       'Aucune cible. Toucher « + Ajouter une cible ».',
    'editor.radio.overviewCheckTooltip': 'Afficher dans l’aperçu (6 au plus)',
    'preview.targets':            'Cibles',
    'preview.targetNum':          'N°',
    'preview.targetNature':       'Nature',
    'preview.targetPosition':     'Position',
    'preview.targetRemark':       'Remarque',
    'simple.threats':             'Menaces',
    'simple.hdr.map':             'CARTE',
    'simple.hdr.threats':         'MENACES',
    'simple.hdr.targets':         'CIBLES',
    'simple.hdr.cont':            'SUITE',
    'simple.hdr.operation':       'OPÉRATION',
    'simple.hdr.mission':         'MISSION',
    'simple.situation':           'Situation',
    'simple.mission':             'Mission',
    'simple.th.flight':           'Groupe',
    'simple.th.aircraft':         'Appareil',
    'simple.task':                'Tâche',
    'simple.departure':           'Départ',
    'simple.freq':                'Fréquences',
    'simple.airfields':           'Terrains',
    'simple.weather':             'Météo',
    /* Salle des cartes : la page de briefing (en-tête, groupes, aérodromes, pied) */
    'pg.time':                  'Heure',
    'pg.airfields':             'Aérodromes',
    'pg.page':                  'page {i} sur {n}',
    'pg.m1':                    'JAN',
    'pg.m2':                    'FÉV',
    'pg.m3':                    'MAR',
    'pg.m4':                    'AVR',
    'pg.m5':                    'MAI',
    'pg.m6':                    'JUIN',
    'pg.m7':                    'JUIL',
    'pg.m8':                    'AOÛT',
    'pg.m9':                    'SEPT',
    'pg.m10':                   'OCT',
    'pg.m11':                   'NOV',
    'pg.m12':                   'DÉC',
    'simple.photosBanner':        'PHOTOS · RECONNAISSANCE',
    'simple.photoLabel':          'PHOTO',
    'simple.noPhoto':             '◯ PHOTO MANQUANTE ◯',
    // ── Contrôle de la configuration d’escadre (validateWingConfig) ──
    'validate.schemaMissing':     'La configuration n’a pas de numéro de version valide.',
    'validate.wingMissing':       'La configuration n’a pas d’escadre.',
    'validate.shortNameMissing':  'L’escadre n’a pas de nom court.',
    'validate.logoInvalid':       'Le logo de l’escadre est absent ou n’est pas une image.',
    'validate.squadronsNotArray': 'La configuration n’a pas de liste d’escadrons.',
    'validate.sqIdMissing':       'escadron {n} : l’identifiant est manquant.',
    'validate.sqCallsignMissing': 'escadron {n} : l’indicatif est manquant.',
    'validate.sqAircraftNotArray':'escadron {n} : la liste des appareils est manquante.',
  },
  en: {
    'ui.cancel': 'Cancel',
    'f.search': 'Search…',
    'ui.close': 'Close',
    'ui.restore': 'Restore',
    'ui.restore.refused': 'Cannot restore: the data has changed since.',
    'ui.split': 'Pane widths — drag; double-click: original width',
    'ui.full': 'Briefing on the whole window',
    'ui.fullOff': 'Back to the editor (Esc)',
    'bg.edit.tip': 'Enter: confirm · Esc: cancel',
    'bg.edit.tipm': 'Ctrl+Enter: confirm · Esc: cancel',
    'bg.edit.tipc': 'Enter: confirm · Tab: next box · Esc: cancel',
    'bg.edit.go': '✎ Edit {block}',
    'bg.vide.objective': 'Objective',
    'bg.vide.ref': 'Reference',
    'bg.edit.ed': 'Changed in the editor — a click opens it there',
    'ui.foldall': 'Fold all',
    'ui.unfoldall': 'Unfold all',
    'ui.more': 'More commands',
    'ui.more.lang': 'Language',
    'ui.fmt': 'Format',
    'ui.pages': 'Pages',
    'ui.fname': 'File name',
    'ui.export': 'Export',
    'ui.all': 'All',
    'modal.export.pick': 'Choose…',
    'ui.verb.delete': 'Delete',
    'ui.verb.clear': 'Clear',
    // ── Toolbar ──
    'toolbar.save':           'Save',
    'toolbar.load':           'Open…',
    'toolbar.export':         'Export',
    'toolbar.reset':          'Clear',
    'toolbar.load.tooltip':   'Open a Mission Plan work file (JSON)',
    'fx.title': 'Import',
    'fx.brief': 'Import a briefing…',
    'fx.brief.n': 'A work file (.json): its briefing replaces the current one.',
    'work.save.tip':          'Save all the Mission Plan work (JSON)',
    'toolbar.export.tooltip': 'Export to PDF, PNG or the kneeboard',
    'toolbar.reset.tooltip':  'Clear…',
    'toolbar.theme.tooltip':  'Graphic theme',
    'toolbar.lang.tooltip':   'Switch to French',
    'tab.bar.aria':           'Briefing sections',
    'preview.overflowWarning': '⚠ Content cut off',
    'toast.missingSquadrons': '⚠ This briefing references {0} squadron(s) missing from the current wing: {1}. Import the matching wing.',
    // ── Document ──
    // ── Tab bar ──
    'tab.header':  'Header',
    'tab.meta':    'Meta',
    'tab.sitac':   'Sitac',
    'tab.mission': 'Mission',
    'tab.coord':   'Coord.',
    'tab.annexes': 'Annexes',
    'tab.preview': 'Preview',
    // ── Export modal ──
    'modal.export.close':          'Close',
    'modal.export.title':          'Export the briefing',
    'modal.export.pdf.desc':       'System print',
    'modal.export.png.desc':       'High-definition print · 2,000 × 2,828, A4',
    'modal.export.kb.desc':        'Kneeboard page · JPEG 1,414 × 2,000, sent to the Flight Configurator, into the selected group',
    'modal.export.kb.send':        'Send',
    'modal.export.rr.desc':        'PDF placed on the mission page, in the Ready Room',
    'modal.export.rr.mission':     'Mission',
    'modal.export.rr.sending':     'Sending…',
    'toast.kb.sent.one':           '1 page sent to the kneeboard of {g}',
    'toast.kb.sent.many':          '{n} pages sent to the kneeboard of {g}',
    'toast.kb.nogroup':            'Create a group in the Flight Configurator first.',
    'modal.export.png.checkAll':   'Check all',
    'modal.export.png.uncheckAll': 'Uncheck all',
    // ── Section 00 META ──
    'editor.header.summary':      '01 HEADER',
    'editor.meta.summary':        '11 METADATA',
    'editor.meta.summarySimple':  '07 METADATA',
    'sum.pt.1': '{n} point', 'sum.pt.n': '{n} points',
    'sum.obj.1': '{n} objective', 'sum.obj.n': '{n} objectives',
    'sum.item.1': '{n} item', 'sum.item.n': '{n} items',
    'sum.photo.1': '{n} photo', 'sum.photo.n': '{n} photos',
    'sum.mission.1': '{n} mission', 'sum.mission.n': '{n} missions',
    'sum.group.1': '{n} group', 'sum.group.n': '{n} groups',
    'sum.chart.1': '{n} chart', 'sum.chart.n': '{n} charts',
    'sum.annexe.1': '{n} annex', 'sum.annexe.n': '{n} annexes',
    'sum.sq.1': '{n} squadron', 'sum.sq.n': '{n} squadrons',
    'editor.meta.operation':      'Operation',
    'editor.meta.missionCode':    'Mission',
    'editor.meta.date':           'Date',
    'meta.hqWhen': 'Take from HQ mission: {when}',
    'editor.meta.classification': 'Classification',
    'editor.meta.docRef':         'Document reference',
    'editor.meta.help':           'Metadata shown in all page footers.',
    // ── Section 01 COVER ──
    'editor.cover.summary':      '02 OPERATION (COVER)',
    'editor.cover.summaryShort': '02 OPERATION',
    'editor.cover.title':        'Operation title',
    'editor.cover.narrative':    'Narrative / Context',
    'editor.cover.map':          'Operation map (image)',
    // ── Section 02 SITAC ──
    'editor.sitac.summary':  '03 SITAC',
    'editor.sitac.date':     'SITREP date (displayed)',
    'editor.sitac.points':   'SITREP points',
    'editor.sitac.addPoint': '+ Add point',
    'editor.sitac.metar':           'METAR',
    'editor.sitac.map':      'SITAC map (image)',
    // ── Section 03 MISSION ──
    'editor.mission.summary':      '04 MISSION OVERVIEW',
    'editor.mission.objectives':   'Main objectives',
    'editor.mission.addObjective': '+ Add objective',
    'editor.mission.farp':         'FARP & Airfields',
    'editor.mission.addFarp':      '+ Add airfield',
    'editor.mission.icao':         'ICAO',
    'editor.mission.name':         'Name',
    'editor.mission.farpCheck':    'FARP',
    'editor.mission.rwyAirport':   'Active runway',
    'editor.mission.rwyFarp':      'In/Out',
    'editor.mission.atc':          'ATC',
    'editor.mission.tanks':        'Threats — Armor (MBT)',
    'editor.mission.apc':          'Threats — APC',
    'editor.mission.aaa':          'Threats — AAA',
    'editor.mission.sam':          'Threats — SAM',
    'editor.mission.threatsNote':  'Threats note (free text)',
    // ── Section 04 RADIO ──
    'editor.radio.summary':      '05 RADIO PLAN',
    'editor.radio.items':        'Radio items — check up to 6 for the overview',
    'editor.radio.addItem':      '+ Add item',
    'editor.radio.help':         'Define shared frequencies here (ATC, MISSION, Groups...). Assign them to aircraft radio channels below.',
    'editor.radio.aircraft':     'Radio plans by aircraft',
    'editor.radio.addAircraft':  '+ Add aircraft',
    'editor.radio.helpAircraft': 'For each aircraft, configure radios and their channels. If an image is provided, it replaces the generated table.',
    'editor.radio.customName':   'Custom name',
    'editor.radio.radioName':    'Radio name',
    'editor.radio.none':         '— None —',
    'editor.radio.noRadio':      'No radio',
    'editor.radio.other':        'Other radio…',
    'editor.radio.labelEx':      'Label',
    'editor.radio.freqLabel':    'Freq.',
    'editor.radio.chLabel':      'Ch.',
    'editor.radio.chanLabel':    'Label',
    'editor.radio.chanFreq':     'Freq.',
    'editor.radio.imgNote':      '⚠ Image provided: the table will be replaced by the image in the briefing.',
    'editor.radio.delAircraftConfirm':   'Delete radio config for aircraft',
    'editor.radio.delChanAriaLabel':     'Delete channel',
    'editor.radio.delAircraftAriaLabel': 'Delete aircraft',
    'editor.radio.freeFreqTooltip':   'Custom frequency — tap to switch to global item',
    'editor.radio.globalItemTooltip': 'Global item — tap to switch to custom frequency',
    // ── Section 05 PHASES ──
    'editor.phases.summary': '06 MISSIONS',
    'editor.phases.prev':    'Previous mission',
    'editor.phases.next':    'Next mission',
    'editor.phases.add':     'Add mission',
    'editor.phases.dup':     'Duplicate this mission',
    'editor.phases.up':      'Move mission up',
    'editor.phases.down':    'Move mission down',
    'editor.phases.remove':  'Delete this mission',
    'editor.phases.dupSuffix':     ' (copy)',
    'editor.phases.deleteConfirm': 'Delete mission',
    'editor.phases.objective':     'Objective',
    'editor.phases.title':         'Mission title',
    'editor.phases.flightPlan':    'Flight Plan',
    'editor.phases.threatLevel':   'Threat Level',
    'editor.phases.notes':         'Tactical Notes / Cues',
    'editor.phases.images':        'Mission Images (dedicated pages, 2 per page)',
    'editor.phases.execSteps':     'Execution Steps',
    'editor.phases.addStep':       '+ Add step',
    'editor.phases.addImage':      '+ Add image',
    'editor.phases.squadron':      'Assigned squadron',
    'editor.phases.subgroup':      'Sub-group',
    'editor.phases.subgroupHint':  '(optional)',
    'editor.phases.aircraft':      'Aircraft type',
    'editor.phases.guestName':     'Squadron name',
    'editor.phases.guestSub':      'Group name',
    'editor.phases.guestAircraft': 'Aircraft',
    'editor.phases.guestOption':   '— Guest squadron... —',
    'editor.phases.addSubtask':    '+ Sub-task',
    'editor.phases.noImage':          'No image. Tap « + Add image ».',
    'editor.phases.imgTitle':          'Title / associated task',
    'editor.phases.imgCaption':        'Caption / legend',
    'editor.phases.imgCaptionPlaceholder': 'Optional caption shown below the image',
    'editor.phases.noMission':     'No mission defined.',
    'editor.phases.addFirst':      'Tap + to add a mission.',
    'editor.phases.indicatorLabel':'Mission',
    // ── Section 07 ROSTER ──
    'editor.roster.summary':  '07 CREW / ROSTER',
    'editor.roster.help':     'Define pilots by group or sub-group. A battle order page will be generated after the mission overview if at least one pilot is listed.',
    'editor.roster.addGroup': '+ Add group',
    'editor.roster.noGroup':  'No groups. Tap « + Add group ».',
    'editor.roster.noPilot':  'No pilots.',
    'editor.roster.delGroupConfirm': 'Delete this group?',
    'editor.roster.pilotPlaceholder':    'Name / pilot callsign',
    'editor.roster.callsignPlaceholder': 'Callsign',
    'editor.roster.pilotsLabel': 'Pilots',
    // ── Section 08 CHARTS ──
    'editor.charts.summary':      '08 CHARTS',
    'editor.charts.add':          '+ Add chart',
    'editor.charts.addAc':        '+ Charts…',
    'editor.charts.summarySimple': '06 CHARTS',
    'ac.close':                   'Close',
    'ac.cancel':                  'Cancel',
    'ac.go.one':                  'Add 1 chart',
    'ac.go.many':                 'Add {0} charts',
    'ac.th':                      'Theatre',
    'ac.th.mission':              'The mission\'s theatre',
    'editor.charts.noChart':      'No charts. Tap « + Add chart ».',
    'editor.charts.airportLabel': 'Airfield / chart name',
    // ── Section 09 ANNEXES ──
    'editor.annexes.summary':  '09 ANNEXES',
    'editor.annexes.add':      '+ Add annex',
    'editor.annexes.noAnnex':          'No annexes. Tap « + Add annex ».',
    'editor.annexes.titleLabel':        'Title',
    'editor.annexes.captionLabel':      'Caption / legend',
    'editor.annexes.captionPlaceholder': 'Optional caption shown below the image',
    // ── Section 10 WING ──
    'editor.wing.summary':      '10 WING CONFIGURATION',
    'editor.wing.summaryShort': '10 WING CONFIG',
    'editor.wing.hqHint':        '✦ Full editing available in HQ',
    'editor.wing.roWing':        'Active wing',
    'editor.wing.roSquadrons':   'Registered squadrons',
    'msg.failed':                '⚠ The operation failed.',
    'msg.notImage':              '⚠ The file must be an image.',
    'msg.imageUnreadable':       '⚠ Unreadable image.',
    'msg.exportFailed':          '⚠ Export failed.',
    // ── Shared editor strings ──
    'editor.imgZone.tap':     '▲ TAP TO IMPORT A MAP ▲',
    'editor.imgZone.tapLogo': '▲ TAP TO IMPORT A LOGO ▲',
    'editor.autoSave':        'Automatic local save',
    'editor.exportTip':       'Save the work to keep the briefing and your templates',
    // ── Residual strings externalized (Step C) ──
    'select.noSquadron':           '— No squadron —',
    'select.noAircraft':           '— None —',
    'editor.wing.ac.helis':        'Helicopters',
    'editor.wing.ac.planes':       'Airplanes',
    'editor.wing.ac.mods':         'Not in the base game',
    'editor.wing.ac.other':        'Other type (mod)…',
    'editor.wing.ac.modPh':        'Type as written in the .miz',
    'select.noGroup':              '— Select a group —',
    'select.customAircraft':       '— Other (custom) —',
    'select.noItem':               '— Item —',
    'select.modulation':           'Modulation',
    'select.radioItem':            'Radio item',
    'phase.newTitle':              'New mission',
    'placeholder.guestName':       'Callsign',
    'placeholder.guestSub':        'Subgroup (optional)',
    'placeholder.guestAircraft':   'Aircraft type',
    'placeholder.subgroup':        'Subgroup',
    'placeholder.imgTitle':        'Image title',
    'placeholder.chartName':       'Chart name',
    'placeholder.annexeTitle':     'Annex title',
    'placeholder.metar':     'METAR',
    'placeholder.coverTitle': 'Operation title',
    'placeholder.sitacDate': 'Displayed date',
    'placeholder.operation': 'Operation name',
    'placeholder.missionCode': 'Mission code',
    'placeholder.date':      'YYYY-MM-DD',
    'placeholder.time':      'hh:mm',
    'placeholder.docRef':    'Document reference',
    'editor.image.label':         'Image',
    'editor.imgZone.tapShort':    '▲ TAP TO IMPORT ▲',
    'editor.imgCard.remove':      'Remove',
    'editor.phases.moveUp':       'Move up',
    'editor.phases.moveDown':     'Move down',
    'phase.defaultMapTitle':      'Phase map',
    'preview.objectives':             'Objectives',
    'preview.sitrepPoints':           'Situation Points',
    'preview.metar':                  'METAR',
    'preview.sitacImgCaption':        'TACTICAL SITUATION',
    'preview.noPoints':               'No points provided',
    'preview.metarMissing':           '— METAR NOT PROVIDED —',
    'preview.threatTanks':            '◣ Tanks / MBT',
    'preview.threatApc':              '◣ APC / IFV',
    'preview.threatAaa':              '◣ AAA',
    'preview.threatSam':              '◣ SAM',
    'editor.phases.aircraftSigle':    'AIRCRAFT',
    'editor.roster.groupSigle':       'GROUP',
    'editor.roster.groupSelectLabel': 'Group / subgroup (from missions)',
    'editor.roster.addPilot':         '+ Add a pilot',
    // Editor radio
    'editor.radio.radiosChannelsLabel':  'Radios & channels',
    'editor.radio.addRadio':             '+ Add radio',
    'editor.radio.addChannel':           '+ Channel',
    // Preview
    'preview.theaterMap':                'THEATER MAP',
    'preview.radioAnnexHeader':          'ANNEX · RADIO PLAN',
    'preview.airportFallback':           'AIRFIELD',
    'preview.noMapProvided':             '◯ NO MAP PROVIDED ◯',
    'preview.receivedOn':                'RECEIVED ON',
    'preview.atc':           'ATC',
    'preview.autoinfo':      'Auto-info',
    'preview.capLabel':      'In/Out',
    'preview.noRadioItems':              'No radio items defined',
    'preview.noRadioConfig':             'No radio configured for this aircraft',
    'preview.guestFallback':             'GUEST',
    // Misc
    'editor.phases.subtaskPlaceholder':  'Subtask',
    'toast.exportSingle':                '1 page exported ✓',
    'toast.exportMulti':                 'pages exported ✓',
    'error.canvasToBlob':                'Canvas → PNG blob conversion failed',
    'editor.imgZone.removeImageAria': 'Remove image',
    'editor.annexes.numSigle':        'ANNEX',
    // ── Toasts ──
    'toast.briefingSaved':     'Briefing exported ✓',
    'toast.briefingLoaded':    'Briefing loaded ✓',
    'toast.briefingReset':     'Briefing cleared ✓',
    'toast.briefingOptimized': 'Briefing optimized — {n} image(s) recompressed ✓',
    'toast.briefingOptimizedOnLoad': 'Briefing optimized on opening — {n} image(s) ✓',
    'toast.imageCompressing':  'Compressing image…',
    'toast.imageLoaded':       'Image loaded ✓',
    'toast.logoInvalid':       '⚠ Invalid logo: ',
    'toast.fileUnreadable':    '⚠ Cannot read file',
    'rej.json':                '⚠ Unreadable file: this is not JSON.',
    'rej.format':              '⚠ Format “{x}” is not supported here (expected: {list}).',
    'rej.unknown':             'unknown',
    'rej.notBriefing':         '⚠ This file is not a briefing.',
    'rej.noBrief':             'No briefing in this work file.',
    'fmt.briefing':            'briefing',
    'toast.exportGenProgress': 'Generating ',
    // ── Confirmations ──
    'confirm.resetBriefing.title': 'Clear the briefing?',
    'confirm.resetBriefing.text': 'The whole briefing will be erased. This cannot be undone.',
    'confirm.deletePhase.title': 'Delete mission {n}?',
    'confirm.deletePhase.text': 'The mission and its content will be deleted. This cannot be undone.',
    'confirm.deleteRadioAc.title': 'Delete radio config for aircraft {n}?',
    'confirm.deleteRadioAc.text': 'Its radios will be deleted. This cannot be undone.',
    'confirm.deleteGroup.title': 'Delete this group?',
    'confirm.deleteGroup.text': 'Its pilots will be deleted. This cannot be undone.',
    // ── Preview (aperçu rendu) ──
    'preview.missionOverview':   'MISSION OVERVIEW',
    'preview.squadronsEngaged':  'Squadrons Engaged',
    'preview.farpAirports':      'FARP & Airfields',
    'preview.radioPlan':         'Radio Plan',
    'preview.threatsIdentified': 'Identified Threats',
    'preview.rosterPage':        'CREW · ORDER OF BATTLE',
    'preview.radioAnnex':        'ANNEX · RADIO PLAN',
    'preview.chartPage':         'CHART · AIRFIELD',
    'preview.objective':         '◆ OBJECTIVE',
    'preview.execution':         '◆ EXECUTION',
    'preview.flightPlan':        '◆ FLIGHT PLAN',
    'preview.tacticalNotes':     '◆ TACTICAL NOTES',
    'preview.noSteps':           'No steps',
    'preview.missionSingular':   'Mission',
    'preview.missionPlural':     'Missions',
    'preview.rosterName':        'NAME / CALLSIGN',
    'preview.rosterCallsign':    'CALLSIGN',
    // ── Threat levels ──
    'threatLevel.low':      'Low',
    'threatLevel.moderate': 'Moderate',
    'threatLevel.high':     'High',
    // ── Classifications ──
    'classif.confidential':    'CONFIDENTIAL',
    'classif.secret':          'SECRET',
    'classif.top-secret':      'TOP SECRET',
    'classif.unclassified':    'UNCLASSIFIED',
    'classif.nato-restricted': 'NATO RESTRICTED',
    'classif.nato-secret':     'NATO SECRET',
    // ── Graphic themes ──
    'theme.cw-nato':      'Cold War NATO',
    'theme.cw-soviet':    'Cold War Soviet',
    'theme.modern-nato':  'Modern NATO',
    'theme.modern-east':  'Modern Eastern Bloc',
    'theme.cartes-nuit':  'Chart room · night',
    'theme.cartes-jour':  'Chart room · day',
    'theme.archives-jour':  'Archives · day',
    'theme.archives-nuit':  'Archives · night',
    'ar.form': 'Form BG-1',
    'ar.formSub': 'Writing the briefing',
    'op.situation': 'Situation',
    'op.mission': 'Mission',
    'op.execution': 'Execution',
    'op.signal': 'Signal',
    'op.support': 'Support',
    'op.general': 'General',
    'op.enemy': 'Enemy forces',
    'op.see': 'See annex {x}.',
    'op.weather': 'Weather',
    'op.net': 'Net',
    'op.freq': 'Freq.',
    'op.mod': 'Mod.',
    'op.icao': 'ICAO',
    'op.field': 'Airfield',
    'op.rwy': 'Runway',
    'op.atc': 'ATC',
    'op.chart': 'Airfield chart: annex {x}.',
    'op.charts': 'Airfield charts: annexes {x}.',
    'op.and': 'and',
    'op.annex': 'ANNEX',
    'op.enemyTitle': 'ENEMY FORCES',
    'op.chartTitle': 'CHART',
    // ── Display: the briefing format, Standard · Advanced ──
    'toolbar.display':            'Display',
    'toolbar.display.tip':        'Briefing format',
    'dsp.format':                 'Briefing format',
    'dsp.format.standard':        'Standard',
    'dsp.format.advanced':        'Advanced',
    'dsp.format.note':            'Standard: one mission page plus photo pages. Advanced: eleven sections.',
    'dsp.mode':                   'Preview and export',
    'dsp.mode.day':               'Day',
    'dsp.mode.night':             'Night',
    'toolbar.subtitle':           'MISSION BRIEFING',
    'app.short':                  'B·G',
    // ── Route Planner map (v2.5.0) ──
    'rpmap.title':        'Place the Route Planner map',
    'rpmap.titleRs':      'Place the Recon Station photo',
    'rpmap.simpleMap':    'Map — map · threats · targets page',
    'rpmap.simplePhoto':  'Photo — photo pages',
    'rpmap.fullSitac':    'SITAC map',
    'rpmap.fullCover':    'Cover map',
    'rpmap.fullPhase':    'Documents — mission {n}',
    'rpmap.fullAnnex':    'Annex (new page)',
    'rpmap.replace':      'A map is already in place: it will be replaced.',
    'rpmap.cancel':       'Cancel',
    'rpmap.place':        'Place',
    'toast.rpmapPlaced':  'Map placed.',
    'toast.rsPhotoPlaced': 'Photo placed.',
    // ── Templates ──
    'tpl.head': 'Templates',
    'tpl.newFrom': 'New from a template…',
    'tpl.saveAs': 'Save as template…',
    'tpl.title': 'Templates',
    'tpl.saveLbl': 'Save this briefing as a template',
    'tpl.name': 'Name',
    'tpl.save': 'Save',
    'tpl.keeps': 'Keeps: format, classification, airfields, radio plan, threats, missions (title, aircraft, subgroup, execution, notes).',
    'tpl.drops': 'Empties: operation, no., date, time, reference, cover, SITAC, METAR, objectives, targets, crews, images.',
    'tpl.mine': 'My templates',
    'tpl.use': 'Use',
    'tpl.ren': 'Rename',
    'tpl.del': 'Delete',
    'tpl.empty': 'No template yet. Prepare a standard briefing, then “Save”.',
    'tpl.bad': 'This browser’s templates cannot be read: they are neither shown nor replaced.',
    'tpl.travel': 'Templates go with “Save”. “Open…” adds a file’s templates without removing yours; “Clear” and “Example” leave them alone.',
    'tpl.close': 'Close',
    'tpl.defaultName': 'Template',
    'tpl.typeSuffix': 'standard',
    'tpl.fmt.simple': 'Standard',
    'tpl.fmt.full': 'Advanced',
    'tpl.mission.one': '{n} mission',
    'tpl.mission.many': '{n} missions',
    'tpl.freq.one': '{n} frequency',
    'tpl.freq.many': '{n} frequencies',
    'tpl.months': 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec',
    'tpl.replace.title': 'Replace the template “{0}”?',
    'tpl.replace.text': 'Its frame becomes that of the current briefing.',
    'tpl.replace.verb': 'Replace',
    'tpl.use.title': 'New briefing from “{0}”?',
    'tpl.use.text': 'The current briefing is replaced. Save the work first to keep it.',
    'tpl.delete.title': 'Delete the template “{0}”?',
    'tpl.delete.text': 'It is removed from this browser; a saved work file keeps it.',
    'toast.tplSaved': 'Template “{0}” saved.',
    'toast.tplUsed': 'New briefing from “{0}”.',
    'toast.tplDeleted': 'Template deleted.',
    'toast.tplFull': 'Template not saved: the browser storage is full.',
    'toast.tplBad': 'Template not saved: this browser’s templates cannot be read.',
    'toast.storageFull':  '⚠ Browser storage full: the briefing is no longer being saved.',
    'tab.simple.photos':          'Photos',
    'editor.meta.time':           'Time (L)',
    'editor.simple.situation.summary': '02 SITUATION',
    'editor.simple.mission.summary':   '03 MISSION',
    'editor.simple.coord.summary':     '04 COORDINATION',
    'editor.simple.photos.summary':    '05 PHOTOS',
    'editor.simple.flights':      'Groups',
    'editor.simple.flightNum':    'GROUP',
    'editor.simple.photoNum':     'PHOTO',
    'editor.simple.count':        'Count',
    'editor.simple.addFlight':    '+ Add group',
    'editor.simple.addPhoto':     '+ Add photo',
    'editor.simple.noFlights':    'No groups. Tap « + Add group ».',
    'editor.simple.noPhotos':     'No photos. Tap « + Add photo ».',
    'editor.simple.up':           'Move up',
    'editor.simple.down':         'Move down',
    'editor.simple.map':          'Map (image)',
    'editor.simple.mapHelp':      'or from the Route Planner: Export ▾ › Image for the briefing…',
    'editor.simple.photoHelp':    'or from the Recon Station: Export ▾ › To the briefing',
    'editor.targets.label':       'Targets',
    'editor.targets.add':         '+ Add target',
    'editor.targets.num':         'No.',
    'editor.targets.nature':      'Type',
    'editor.targets.position':    'Position',
    'editor.targets.remark':      'Remarks',
    'editor.targets.empty':       'No target. Tap “+ Add target”.',
    'editor.radio.overviewCheckTooltip': 'Show in the overview (6 at most)',
    'preview.targets':            'Targets',
    'preview.targetNum':          'No.',
    'preview.targetNature':       'Type',
    'preview.targetPosition':     'Position',
    'preview.targetRemark':       'Remarks',
    'simple.threats':             'Threats',
    'simple.hdr.map':             'MAP',
    'simple.hdr.threats':         'THREATS',
    'simple.hdr.targets':         'TARGETS',
    'simple.hdr.cont':            'CONT.',
    'simple.hdr.operation':       'OPERATION',
    'simple.hdr.mission':         'MISSION',
    'simple.situation':           'Situation',
    'simple.mission':             'Mission',
    'simple.th.flight':           'Group',
    'simple.th.aircraft':         'Aircraft',
    'simple.task':                'Task',
    'simple.departure':           'Departure',
    'simple.freq':                'Frequencies',
    'simple.airfields':           'Airfields',
    'simple.weather':             'Weather',
    /* Salle des cartes : la page de briefing (en-tête, groupes, aérodromes, pied) */
    'pg.time':                  'Time',
    'pg.airfields':             'Airfields',
    'pg.page':                  'page {i} of {n}',
    'pg.m1':                    'JAN',
    'pg.m2':                    'FEB',
    'pg.m3':                    'MAR',
    'pg.m4':                    'APR',
    'pg.m5':                    'MAY',
    'pg.m6':                    'JUN',
    'pg.m7':                    'JUL',
    'pg.m8':                    'AUG',
    'pg.m9':                    'SEP',
    'pg.m10':                   'OCT',
    'pg.m11':                   'NOV',
    'pg.m12':                   'DEC',
    'simple.photosBanner':        'PHOTOS · RECONNAISSANCE',
    'simple.photoLabel':          'PHOTO',
    'simple.noPhoto':             '◯ NO PHOTO ◯',
    // ── Wing configuration check (validateWingConfig) ──
    'validate.schemaMissing':     'The configuration has no valid version number.',
    'validate.wingMissing':       'The configuration has no wing.',
    'validate.shortNameMissing':  'The wing has no short name.',
    'validate.logoInvalid':       'The wing logo is missing or is not an image.',
    'validate.squadronsNotArray': 'The configuration has no list of squadrons.',
    'validate.sqIdMissing':       'squadron {n}: the ID is missing.',
    'validate.sqCallsignMissing': 'squadron {n}: the callsign is missing.',
    'validate.sqAircraftNotArray':'squadron {n}: the list of aircraft is missing.',
  }
};

// Migration des anciennes valeurs textuelles de classification vers clés canoniques
const CLASSIF_LEGACY_MAP = {
  'CONFIDENTIEL DÉFENSE': 'confidential',
  'SECRET DÉFENSE':       'secret',
  'TRÈS SECRET':          'top-secret',
  'NON CLASSIFIÉ':        'unclassified',
  'NATO RESTRICTED':      'nato-restricted',
  'NATO SECRET':          'nato-secret'
};

// Migration des anciennes valeurs textuelles de threatLevel vers clés canoniques
// Couvre : FR (Faible/Modéré/Élevé), legacy (Danger/Important/Critique)
const THREAT_LEGACY_MAP = {
  'Faible':    'low',
  'Modéré':    'moderate',
  'Élevé':     'high',
  'eleve':     'high',
  'Danger':    'high',
  'Important': 'high',
  'Critique':  'high'
};

let CURRENT_LANG = 'fr'; // initialisé par initLang()

function t(key, fallback) {
  const dict = I18N[CURRENT_LANG] || I18N.fr;
  if (key in dict) return dict[key];
  if (fallback !== undefined) return fallback;
  if (key in I18N.fr) return I18N.fr[key]; // fallback FR si clé absente en EN
  console.warn('[i18n] missing key:', key);
  return key;
}

function initLang() {
  try {
    const stored = localStorage.getItem(KEY_LANG);
    if (stored === 'fr' || stored === 'en') {
      CURRENT_LANG = stored;
      document.documentElement.lang = CURRENT_LANG;
      return;
    }
  } catch(e) { /* localStorage indisponible */ }
  const nav = (navigator.language || 'fr').toLowerCase();
  CURRENT_LANG = nav.startsWith('fr') ? 'fr' : 'en';
  try { localStorage.setItem(KEY_LANG, CURRENT_LANG); } catch(e) { /* ignore */ }
  document.documentElement.lang = CURRENT_LANG;
}

// applyI18nStatic : peuple les attributs data-i18n* dans le DOM
// Appelée à l'init et à chaque bascule de langue.
// Support : elements classiques + <option data-i18n> (textContent seul, value= inchangée)
// Étape B ajoutera les attributs dans le HTML — dès maintenant la fonction
// est fonctionnelle, elle ne fait juste rien si aucun attribut n'est présent.
/* Salle des cartes : le titre d'une section du panneau, sans son numéro ni ses capitales (« 03 SITAC » → « SITAC », « 05 PLAN RADIO » → « Plan radio ») : le calcul est commun aux six outils (ui_block.py, uiPanelTitle) ; calculé à l'affichage, les dictionnaires ne changent pas */
function bgPanelTitle(s) { return uiPanelTitle(s); }
/* le panneau du Briefing Generator ne change pas : ses icônes « Tout replier » ne sont pas reposées au changement de thème (ui_block.py, uiFoldIconsPlace) */
window.UI_KEEP_FOLD_ICONS = true;
/* Archives : le panneau est un formulaire. Les sections sont lettrées au rang de la section affichée dans le format courant (« A. EN-TÊTE »), les cases des rangées numérotées d'une section à l'autre (le numéro
   n'entre pas dans le nom) ; calculé à l'affichage, les dictionnaires ne changent pas. Sous les autres thèmes : rien (applyI18nStatic a déjà remis les titres). */
function bgArPanel() {
  if (!bgArchives()) return;
  const fmt = document.body.dataset.format;
  let rank = 0, box = 0;
  document.querySelectorAll('#editor > details.ed-section').forEach(sec => {
    if (sec.dataset.fmt && sec.dataset.fmt !== fmt) return;
    const r = rank++;
    sec.querySelectorAll(':scope > summary [data-i18n]').forEach(el => { el.textContent = uiArTitle(r, t(el.dataset.i18n)); });
    box = uiArBoxes(sec, box);
  });
}
function applyI18nStatic() {
  // textContent (éléments courants + <option>)
  document.querySelectorAll('[data-i18n]').forEach(el => {
    el.textContent = t(el.dataset.i18n);
  });
  if (bgCartes()) document.querySelectorAll('summary.ui-fold-head [data-i18n]').forEach(el => { el.textContent = bgPanelTitle(el.textContent); });
  bgArPanel();
  // title attribute
  document.querySelectorAll('[data-i18n-title]').forEach(el => {
    el.title = t(el.dataset.i18nTitle);
  });
  // placeholder attribute
  document.querySelectorAll('[data-i18n-placeholder]').forEach(el => {
    el.placeholder = t(el.dataset.i18nPlaceholder);
  });
  // aria-label attribute
  document.querySelectorAll('[data-i18n-aria-label]').forEach(el => {
    el.setAttribute('aria-label', t(el.dataset.i18nAriaLabel));
  });
}

/* Drapeaux dessinés (ils ne s'affichent pas en lettres sous Windows) ; le bouton montre la langue vers laquelle il bascule */
const FLAG_FR = '<svg viewBox="0 0 20 14" width="22" height="15" xmlns="http://www.w3.org/2000/svg"><rect width="7" height="14" fill="#002395"/><rect x="7" width="6" height="14" fill="#fff"/><rect x="13" width="7" height="14" fill="#ED2939"/></svg>';
const FLAG_EN = '<svg viewBox="0 0 20 14" width="22" height="15" xmlns="http://www.w3.org/2000/svg"><rect width="20" height="14" fill="#012169"/><path d="M0,0 L20,14 M20,0 L0,14" stroke="#fff" stroke-width="2.8"/><path d="M0,0 L20,14 M20,0 L0,14" stroke="#C8102E" stroke-width="1.6"/><rect x="8" width="4" height="14" fill="#fff"/><rect y="5" width="20" height="4" fill="#fff"/><rect x="9" width="2" height="14" fill="#C8102E"/><rect y="6" width="20" height="2" fill="#C8102E"/></svg>';

function updateFlagButton() {
  const btn = document.getElementById('btn-lang');
  if (!btn) return;
  // Afficher le drapeau de la langue CIBLE (vers laquelle on basculerait)
  btn.innerHTML = CURRENT_LANG === 'fr' ? FLAG_EN : FLAG_FR;
}

function updateDocTitle() {
  document.title = 'Briefing Generator — Mission Plan';      // le nom de l'outil, sans traduction ; l'export PDF le remplace le temps de l'impression, puis il revient
}

function setLang(lang) {
  if (lang !== 'fr' && lang !== 'en') return;
  if (lang === CURRENT_LANG) return;
  bgeBeforeRedraw();       // une saisie sur place ouverte se valide avant la langue
  CURRENT_LANG = lang;
  try { localStorage.setItem(KEY_LANG, CURRENT_LANG); } catch(e) { /* ignore */ }
  document.documentElement.lang = CURRENT_LANG;
  applyI18nStatic();
  rerenderAllDynamic();     // rejoue les sections construites en JS
  updateFlagButton();
  updateDocTitle();
  bgFullSync();
  bgWhenSync();
  mlRefresh();              // la ligne de la mission d'HQ suit la langue
  tplRefresh();             // la fenêtre des gabarits ouverte se recompose
  acRefresh();              // la fenêtre « + Charts… » ouverte se recompose
  const op = MN.cur;
  schedulePreview();
}

/* rerenderAllDynamic — Phase 9 : rejoue toutes les fonctions de rendu dynamique
   qui utilisent t() à la construction. Appelée par setLang() pour que la bascule
   de langue mette à jour l'éditeur (les éléments avec data-i18n* sont déjà gérés
   par applyI18nStatic, mais le contenu construit en JS via innerHTML ne l'est pas). */
function rerenderAllDynamic() {
  // Éditeur — chaque fonction est idempotente (vide son conteneur et reconstruit)
  try { renderPhaseEditor(); }      catch(e) { console.warn('rerender phase failed:', e); }
  try { renderCharts(); }           catch(e) { console.warn('rerender charts failed:', e); }
  try { renderAnnexes(); }          catch(e) { console.warn('rerender annexes failed:', e); }
  try { renderAirfields(); }        catch(e) { console.warn('rerender airfields failed:', e); }
  try { renderRoster(); }           catch(e) { console.warn('rerender roster failed:', e); }
  try { renderRadioItems(); }       catch(e) { console.warn('rerender radio items failed:', e); }
  try { renderRadioAircrafts(); }   catch(e) { console.warn('rerender radio ac failed:', e); }
  // Brief simplifié (v2.3.2) : vols, fréquences et photos construisent leurs libellés par t()
  try { renderSimpleFlights(); }    catch(e) { console.warn('rerender simple groups failed:', e); }
  try { renderSimpleRadioItems(); } catch(e) { console.warn('rerender simple radio failed:', e); }
  try { renderPhotosEditor(); }     catch(e) { console.warn('rerender photos failed:', e); }
  // v2.4.0 : listes de cibles (les deux formats) et zones d'image liées à l'état (leur texte vient de t())
  try { renderTargets(); }          catch(e) { console.warn('rerender targets failed:', e); }
  try { if (rpMapPayload) renderRpMapChoices(); } catch(e) { console.warn('rerender rpmap failed:', e); }
  try { document.querySelectorAll('[data-img-bind]').forEach(refreshImgZone); } catch(e) { console.warn('rerender img zones failed:', e); }
  // P1.B: wing read-only panel re-rendered via renderWingReadOnly() depuis storage listener
  try { bgFoldRefresh(); }          catch(e) { console.warn('rerender folds failed:', e); }
  // l'assistant METAR, s'il est construit : mêmes valeurs, panneau ouvert ou fermé comme avant
  try { if (document.getElementById('ma-insert')) renderMetarAssistant(_metarParams); } catch(e) { console.warn('rerender metar assistant failed:', e); }
}

/* ============= WING CONFIG (runtime, mutable) =============
   wingConfig is the single source of truth for wing branding and
   squadron data. At startup it points to DEFAULT_WING_CONFIG (generic);
   the user can load any wing via JSON import or localStorage persistence.
   Helpers (getSquadron, getAllAircraft) ALWAYS read wingConfig.squadrons
   dynamically — never capture a frozen copy. */
let wingConfig = DEFAULT_WING_CONFIG;

function getSquadron(id) { return wingConfig.squadrons.find(s => s.id === id) || null; }

/* All distinct aircraft types across the current wing.
   Function (not constant) so it reflects wingConfig changes at runtime. */
function getAllAircraft() {
  const set = new Set();
  wingConfig.squadrons.forEach(s => s.aircraft.forEach(a => set.add(a)));
  return Array.from(set);
}

/* DEFAULTS = briefing VIDE (v2.3.0). Le contenu de démonstration est l'exemple de la suite (le bouton « Exemple » le charge par le shell). meta.format : 'simple' (brief simplifié) | 'full' (brief complet) ; meta.mode : 'night' seulement (absent = le jour). */
const DEFAULTS = {
  meta: {
    operation: '',
    mission: '',
    date: '',
    time: '',
    format: 'simple',
    classification: 'confidential',
    docRef: ''
  },
  cover: { title: '', narrative: '', mapImage: '' },
  sitac: { date: '', points: [], metar: '', mapImage: '' },
  mission: {
    objectives: [],
    farp: [],
    threats: { tanks: '', apc: '', aaa: '', sam: '', note: '' },
    targets: []   // v2.4.0 : { num, nature, position, remark } — partagée par les deux formats
  },
  radioPlan: { items: [], aircraftPlans: [] },
  phases: [],
  charts: [],
  annexes: [],
  roster: { groups: [] },
  photos: []   // brief simplifié : { title, img, caption }
};

let state;
let currentPhaseIdx = 0;
let activeTab = 'header';
/* Les sept onglets de chaque format (sous 1 024 px) et les sections que chacun montre, dans l'ordre de l'éditeur ; « preview » s'ajoute au bout. La même table que les règles d'affichage de la feuille (BG_TABS du build). */
const BG_TABS = @@BG_TABS@@;

/* ============= STATE / PERSISTENCE ============= */
/* Un briefing lu (stockage, gabarit) devient un état : fusionné aux défauts, puis passé par les normalisations de la lecture ; rend l'état, ne touche pas à `state`. loadState et les gabarits (tplUse) l'appellent. */
function stateFromParsed(parsed) {
  const s = mergeDeep(structuredClone(DEFAULTS), parsed);
  // Migration classification : legacy texte → clé canonique (v2.2.0)
  if (s.meta && s.meta.classification) {
    const migrated = Object.prototype.hasOwnProperty.call(CLASSIF_LEGACY_MAP, s.meta.classification) ? CLASSIF_LEGACY_MAP[s.meta.classification] : null;
    if (migrated) s.meta.classification = migrated;
  }
  if (Array.isArray(s.phases)) {
    s.phases.forEach(ph => {
      ph.execution = normalizeExecution(ph.execution);
      normalizePhaseImages(ph);
      ph.threatLevel = normalizeThreatLevel(ph.threatLevel);
    });
  }
  normalizeCharts(s);
  normalizeAnnexes(s);
  applyLoadedFormat(parsed, s);
  normalizePhotos(s);
  normalizeTargets(s);
  return s;
}

/* Le briefing tel que ce module l'a lu ou écrit en dernier (le texte stocké) : un texte différent vient d'un autre onglet */
const BGS = { raw: null, timer: 0 };
function loadState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    BGS.raw = raw;
    if (raw) {
      state = stateFromParsed(JSON.parse(raw));
      return;
    }
  } catch(e) { console.warn('Storage load failed:', e); }
  state = structuredClone(DEFAULTS);
}

/* v2.3.0 — le format se lit sur ce que CONTIENT le fichier / le stockage (pas sur le résultat
   de la fusion avec DEFAULTS, qui porte 'simple') : sans champ meta.format, c'est un brief complet. */
function applyLoadedFormat(parsed, s) {
  s = s || state;
  const fmt = parsed && parsed.meta ? parsed.meta.format : undefined;
  s.meta.format = (fmt === 'simple' || fmt === 'full') ? fmt : 'full';
  /* le mode de l'aperçu et de l'export : 'night' et 'day' sont lus tels quels, toute autre valeur (ou son absence) est le défaut du thème (nuit sous cartes-nuit, jour ailleurs), qui n'écrit pas de clé */
  if (parsed && parsed.meta && (parsed.meta.mode === 'night' || parsed.meta.mode === 'day')) s.meta.mode = parsed.meta.mode; else delete s.meta.mode;
}

/* v2.4.0 — cibles : toujours une liste d'objets à quatre chaînes { num, nature, position, remark } */
function normalizeTargets(s) {
  if (!s.mission || typeof s.mission !== 'object') s.mission = {};
  const str = v => (v == null ? '' : String(v));
  const list = Array.isArray(s.mission.targets) ? s.mission.targets : [];
  s.mission.targets = list.map(tg => ({
    num: str(tg && tg.num),
    nature: str(tg && tg.nature),
    position: str(tg && tg.position),
    remark: str(tg && tg.remark)
  }));
}

/* photos du brief simplifié : toujours une liste de { title, img, caption } */
function normalizePhotos(s) {
  if (!Array.isArray(s.photos)) s.photos = [];
  s.photos = s.photos.map(p => ({
    title: (p && p.title) || '',
    img: (p && p.img) || '',
    caption: (p && p.caption) || ''
  }));
}

function persistState() {
  bgImpFold();
  try { const raw = JSON.stringify(state); localStorage.setItem(STORAGE_KEY, raw); BGS.raw = raw; }       /* un stockage plein garde l'ancien texte, et BGS.raw avec lui : le briefing reste en mémoire */
  catch(e) {
    /* localStorage may be unavailable or full : seul le quota plein se dit (v2.5.0) */
    if (e && (e.name === 'QuotaExceededError' || e.name === 'NS_ERROR_DOM_QUOTA_REACHED')) showToast(t('toast.storageFull'), { type: 'err' });
  }
}

/* Un autre onglet a changé le briefing : il se relit à la place de celui-ci, comme au Route Planner et au Datacard Generator. Rien ne s'écrit. Une saisie sur place ouverte se ferme sans rien écrire. Vrai si le briefing a été relu */
function bgFollow() {
  clearTimeout(BGS.timer);
  let raw, next;
  try { raw = localStorage.getItem(STORAGE_KEY); } catch (e) { return false; }
  if (raw === BGS.raw) return false;
  try { next = raw === null ? structuredClone(DEFAULTS) : stateFromParsed(JSON.parse(raw)); } catch (e) { return false; }
  if (previewTimer) { cancelAnimationFrame(previewTimer); previewTimer = null; }
  bgeClose(false);
  BGS.raw = raw;
  state = next;
  currentPhaseIdx = Math.max(0, Math.min(currentPhaseIdx, (state.phases || []).length - 1));
  renderEditorBindings();
  renderPreview();
  return true;
}
function bgFollowBind() {
  window.addEventListener('storage', e => { if (e.key === STORAGE_KEY || e.key === null) { clearTimeout(BGS.timer); BGS.timer = setTimeout(bgFollow, 150); } });
  window.addEventListener('focus', bgFollow);
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') bgFollow(); else bgeFlush(false); });       /* l'onglet se cache : un dessin en attente ne viendrait qu'au retour, et son écriture avec lui */
}

/* ============= WING CONFIG PERSISTENCE ============= */

/* Validates a candidate wing config object.
   Returns { ok: true } or { ok: false, errors: string[] }.
   Called at localStorage load to guard against corruption. */
function validateWingConfig(obj) {
  const errors = [];
  if (!obj || typeof obj !== 'object') return { ok: false, errors: [t('validate.schemaMissing')] };
  if (obj.configSchemaVersion !== 1)
    errors.push(t('validate.schemaMissing'));
  if (!obj.wing || typeof obj.wing !== 'object') {
    errors.push(t('validate.wingMissing'));
  } else {
    if (!obj.wing.shortName)
      errors.push(t('validate.shortNameMissing'));
    if (!obj.wing.logo || !String(obj.wing.logo).startsWith('data:image/'))
      errors.push(t('validate.logoInvalid'));
  }
  if (!Array.isArray(obj.squadrons)) {
    errors.push(t('validate.squadronsNotArray'));
  } else {
    obj.squadrons.forEach((sq, i) => {
      if (!sq.id)                      errors.push(t('validate.sqIdMissing').replace('{n}', i + 1));
      if (!sq.callsign)                errors.push(t('validate.sqCallsignMissing').replace('{n}', i + 1));
      if (!Array.isArray(sq.aircraft)) errors.push(t('validate.sqAircraftNotArray').replace('{n}', i + 1));
    });
  }
  return errors.length === 0 ? { ok: true } : { ok: false, errors };
}

/* Reads wing config from localStorage.
   Returns DEFAULT_WING_CONFIG (deep-cloned) if absent or invalid. */
function loadWingConfig() {
  try {
    const raw = localStorage.getItem(KEY_WING);
    if (raw) {
      const parsed = JSON.parse(raw);
      const check = validateWingConfig(parsed);
      if (check.ok) return wingLegacyLogo(parsed);
      console.warn('[Wing] Config localStorage invalide — utilisation du défaut :', check.errors);
    }
  } catch(e) { console.warn('[Wing] Lecture localStorage échouée :', e); }
  return structuredClone(DEFAULT_WING_CONFIG);
}

/* La fusion d'un objet lu (fichier, stockage) dans les défauts : à tout niveau, les clés __proto__, constructor et prototype sont ignorées, jamais copiées ni fusionnées ;
   la fusion ne descend que dans une clé propre de la cible qui est un objet (une clé héritée, hasOwnProperty ou toString, repart d'un objet neuf). */
function mergeDeep(target, source) {
  for (const k of Object.keys(source || {})) {
    if (k === '__proto__' || k === 'constructor' || k === 'prototype') continue;
    if (source[k] && typeof source[k] === 'object' && !Array.isArray(source[k])) {
      const cur = (Object.prototype.hasOwnProperty.call(target, k) && target[k] && typeof target[k] === 'object' && !Array.isArray(target[k])) ? target[k] : {};
      target[k] = mergeDeep(cur, source[k]);
    } else {
      target[k] = source[k];
    }
  }
  return target;
}

function getByPath(obj, path) {
  return path.split('.').reduce((o, k) => o == null ? undefined : o[k], obj);
}
function setByPath(obj, path, val) {
  const keys = path.split('.');
  let o = obj;
  for (let i = 0; i < keys.length - 1; i++) {
    if (o[keys[i]] == null) o[keys[i]] = {};
    o = o[keys[i]];
  }
  o[keys[keys.length - 1]] = val;
}

/* ============= IMAGE COMPRESSION ============= */
/* Un échec d'image se dit par une phrase de la suite, jamais par le message de l'exception (le détail part en console) */
function imageFailToast(err) {
  console.warn('[BG] image :', err);
  showToast(t(err && err.message === 'notImage' ? 'msg.notImage' : 'msg.imageUnreadable'), { type: 'err' });
}

function compressImageFile(file) {
  return new Promise((resolve, reject) => {
    if (!file.type.startsWith('image/')) {
      reject(new Error('notImage'));
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      const img = new Image();
      img.onload = () => {
        try {
          let { width, height } = img;
          if (width > IMG_MAX_WIDTH) {
            height = Math.round(height * IMG_MAX_WIDTH / width);
            width = IMG_MAX_WIDTH;
          }
          const canvas = document.createElement('canvas');
          canvas.width = width;
          canvas.height = height;
          const ctx = canvas.getContext('2d');
          ctx.fillStyle = '#ffffff';
          ctx.fillRect(0, 0, width, height);
          ctx.drawImage(img, 0, 0, width, height);
          const dataUrl = canvas.toDataURL('image/jpeg', IMG_JPEG_QUALITY);
          resolve({ dataUrl, width, height });
        } catch (e) { reject(e); }
      };
      img.onerror = () => reject(new Error('imageUnreadable'));
      img.src = reader.result;
    };
    reader.onerror = () => reject(new Error('imageUnreadable'));
    reader.readAsDataURL(file);
  });
}

/* ============= AUTO-RECOMPRESSION (briefings importés / hérités) =============
   Parcourt toutes les images du state et recompresse silencieusement celles
   qui dépassent IMG_RECOMPRESS_THRESHOLD via un canvas (JPEG q82, max 1600 px).
   Retourne le nombre d'images recompressées. */
function recompressDataUrl(dataUrl) {
  return new Promise((resolve, reject) => {
    if (typeof dataUrl !== 'string' || !dataUrl.startsWith('data:image/')) {
      resolve(null);  // pas une image valide, on saute
      return;
    }
    if (dataUrl.length < IMG_RECOMPRESS_THRESHOLD) {
      resolve(null);  // déjà sous le seuil
      return;
    }
    const img = new Image();
    img.onload = () => {
      try {
        let { width, height } = img;
        if (width > IMG_MAX_WIDTH) {
          height = Math.round(height * IMG_MAX_WIDTH / width);
          width = IMG_MAX_WIDTH;
        }
        const canvas = document.createElement('canvas');
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext('2d');
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(0, 0, width, height);
        ctx.drawImage(img, 0, 0, width, height);
        resolve(canvas.toDataURL('image/jpeg', IMG_JPEG_QUALITY));
      } catch (e) { reject(e); }
    };
    img.onerror = () => resolve(null);  // image illisible : on laisse intacte
    img.src = dataUrl;
  });
}

async function recompressOversizedImagesInState(s) {
  if (!s || typeof s !== 'object') return 0;
  let count = 0;
  const tasks = [];

  // Cover map
  if (s.cover && typeof s.cover.mapImage === 'string') {
    tasks.push(['cover.mapImage', s.cover, 'mapImage']);
  }
  // SITAC map
  if (s.sitac && typeof s.sitac.mapImage === 'string') {
    tasks.push(['sitac.mapImage', s.sitac, 'mapImage']);
  }
  // Phases
  if (Array.isArray(s.phases)) {
    s.phases.forEach((ph, pi) => {
      if (typeof ph.mapImage === 'string') {
        tasks.push(['phases[' + pi + '].mapImage', ph, 'mapImage']);
      }
      if (Array.isArray(ph.images)) {
        ph.images.forEach((im, ii) => {
          if (im && typeof im.data === 'string') {
            tasks.push(['phases[' + pi + '].images[' + ii + '].data', im, 'data']);
          }
        });
      }
    });
  }
  // Charts
  if (Array.isArray(s.charts)) {
    s.charts.forEach((ch, ci) => {
      if (ch && typeof ch.img === 'string') {
        tasks.push(['charts[' + ci + '].img', ch, 'img']);
      }
    });
  }
  // Annexes
  if (Array.isArray(s.annexes)) {
    s.annexes.forEach((an, ai) => {
      if (an && typeof an.img === 'string') {
        tasks.push(['annexes[' + ai + '].img', an, 'img']);
      }
    });
  }
  // Photos (brief simplifié)
  if (Array.isArray(s.photos)) {
    s.photos.forEach((ph, pi) => {
      if (ph && typeof ph.img === 'string') {
        tasks.push(['photos[' + pi + '].img', ph, 'img']);
      }
    });
  }
  // Plan radio
  if (s.radioPlan && Array.isArray(s.radioPlan.aircraftPlans)) {
    s.radioPlan.aircraftPlans.forEach((ap, api) => {
      if (ap && typeof ap.image === 'string') {
        tasks.push(['radioPlan.aircraftPlans[' + api + '].image', ap, 'image']);
      }
    });
  }

  // Traitement séquentiel pour éviter de saturer la mémoire
  for (const [path, parent, key] of tasks) {
    try {
      const newUrl = await recompressDataUrl(parent[key]);
      if (newUrl) {
        parent[key] = newUrl;
        count++;
      }
    } catch (e) {
      // silencieux : on ne casse pas le chargement d'un briefing pour une image bizarre
      console.warn('Recompression échouée pour ' + path + ':', e);
    }
  }
  return count;
}

/* ============= EDITOR RENDERING ============= */
/* La date de l'en-tête est un champ texte, AAAA-MM-JJ : une saisie d'une autre forme est gardée telle quelle et le champ prend la couleur d'avertissement */
function bgDateWarn() {
  const el = document.querySelector('input[data-bind="meta.date"]');
  if (!el) return;
  const v = el.value.trim(), bad = v !== '' && !(/^\d{4}-\d{2}-\d{2}$/.test(v) && !isNaN(new Date(v + 'T00:00:00Z')) && new Date(v + 'T00:00:00Z').toISOString().slice(0, 10) === v);
  el.classList.toggle('bad', bad);
  if (bad) el.setAttribute('aria-invalid', 'true'); else el.removeAttribute('aria-invalid');
}
function bgImpFold() {   // la boîte « Importer » : dépliée quand le briefing est vide, repliée sinon ; l'état ne change qu'avec la vacuité
  const m = state.meta || {};
  const vide = !(m.operation || '').trim() && !(m.mission || '').trim() && !(m.date || '').trim() && !(state.phases || []).length && !((state.mission && state.mission.objectives) || []).length;
  uiImpApply('bg-imp', vide);
}
function renderEditorBindings() {
  bgImpFold();
  document.querySelectorAll('[data-bind]').forEach(input => {
    const v = getByPath(state, input.dataset.bind);
    if (v != null) input.value = v;
  });
  bgDateWarn();

  document.querySelectorAll('[data-img-bind]').forEach(zone => {
    refreshImgZone(zone);
  });

  document.querySelectorAll('[data-list]').forEach(container => {
    renderList(container);
  });

  renderPhaseEditor();
  renderRadioPlan();
  renderRoster();
  renderCharts();
  renderAnnexes();   // nouveau
  renderAirfields(); // aérodromes structurés (Partie 1)
  migrateAirfieldStrings(); // migration silencieuse strings→objets
  renderWingReadOnly();  // P1.B : afficher wing courant en read-only
  renderTargets();       // v2.4.0 : liste des cibles (éditeur simplifié et éditeur complet)
  renderSimpleEditor();  // v2.3.0 : éditeur du brief simplifié + mode courant
  bgFoldRefresh();       // les résumés des sections repliées suivent l'état chargé
}

/* Returns all unique squadron+subgroup+aircraft combos from missions */
function getMissionGroups() {
  const seen = new Map();
  (state.phases || []).forEach(ph => {
    const info = getPhaseSquadronInfo(ph);
    if (!info) return;
    const key = `${info.id}||${info.subgroup}||${info.aircraft}`;
    if (!seen.has(key)) {
      seen.set(key, {
        key,
        id: info.id,
        callsign: info.callsign,
        aircraft: info.aircraft,
        subgroup: info.subgroup,
        isGuest: info.isGuest
      });
    }
  });
  return Array.from(seen.values());
}

/* Compute human-readable label from a missionGroup object or missionKey string.
   - shortLabel : for callsign prefix   (e.g. "Anton", "Duff", "Wolf")
   - label      : group name            (e.g. "SQN-01 · ANTON", "WOLF · WOLF 1")
   - fullLabel  : with aircraft         (e.g. "SQN-01 · ANTON — Mi-8")
   
   Both standard and guest use the same logic:
     label = id [· subgroup_or_callsign]
   For guests, id = guest squadron name (e.g. "WOLF"), callsign = same.
   Subgroup optional for both types.
*/
function getRosterLabelParts(keyOrGroup) {
  const g = (typeof keyOrGroup === 'string')
    ? getMissionGroups().find(x => x.key === keyOrGroup)
    : keyOrGroup;
  if (!g) return { shortLabel: keyOrGroup || '—', label: keyOrGroup || '—', fullLabel: keyOrGroup || '—' };

  // Unified logic: id + optional (subgroup or callsign)
  // For guests:   id = guest_name, callsign = guest_name → show subgroup if distinct
  // For standard: id = squadron_id, callsign = group_name (FRANKEN), subgroup replaces callsign
  let identifier;
  if (g.isGuest) {
    // Guest: subgroup if different from id (e.g. "WOLF 1" when id = "WOLF")
    identifier = (g.subgroup && g.subgroup !== g.id) ? g.subgroup : null;
  } else {
    // Standard: subgroup replaces callsign
    identifier = g.subgroup || (g.callsign !== g.id ? g.callsign : null);
  }
  const label = g.id + (identifier ? ' · ' + identifier : '');

  // Short label for auto-callsign: subgroup if defined, else id
  const shortLabel = identifier || g.id;
  const fullLabel = label + (g.aircraft ? ' — ' + gameAircraftName(g.aircraft) : '');

  return { shortLabel, label, fullLabel };
}

/* ============= ROSTER (ÉQUIPAGE) EDITOR ============= */
function renderRoster() {
  const list = document.getElementById('roster-groups-list');
  const addBtn = document.getElementById('roster-group-add');
  if (!list) return;
  if (!state.roster) state.roster = { groups: [] };

  const missionGroups = getMissionGroups();
  const usedKeys = new Set(state.roster.groups.map(g => g.missionKey));
  const available = missionGroups.filter(g => !usedKeys.has(g.key));
  if (addBtn) addBtn.disabled = available.length === 0;

  list.innerHTML = '';

  if (missionGroups.length === 0) {
    const warn = document.createElement('div');
    warn.className = 'phase-empty';
    warn.textContent = '⚠ ' + t('editor.roster.help');
    list.appendChild(warn);
    return;
  }

  if (state.roster.groups.length === 0) {
    const empty = document.createElement('div');
    empty.className = 'phase-empty';
    empty.textContent = t('editor.roster.noGroup');
    list.appendChild(empty);
    return;
  }

  state.roster.groups.forEach((grp, gi) => {
    const parts = getRosterLabelParts(grp.missionKey);

    const card = document.createElement('div');
    card.className = 'ed-phase-card';

    // SELECT options — all mission groups, disable already-used ones (except self)
    const opts = getMissionGroups().map(g => {
      const isUsedElsewhere = usedKeys.has(g.key) && g.key !== grp.missionKey;
      const p = getRosterLabelParts(g);
      return `<option value="${escapeAttr(g.key)}" ${isUsedElsewhere ? 'disabled' : ''} ${g.key === grp.missionKey ? 'selected' : ''}>
        ${escapeHtml(p.fullLabel)}
      </option>`;
    }).join('');

    card.innerHTML = `
      <div class="phase-num">${t('editor.roster.groupSigle')} ${gi + 1}</div>
      <button type="button" class="phase-rm" data-grp-rm="${gi}">${t('editor.imgCard.remove')}</button>
      <div class="ed-field" style="margin-top:8px;">
        <label>${t('editor.roster.groupSelectLabel')}</label>
        <select class="roster-grp-select">
          <option value="">${t('select.noGroup')}</option>
          ${opts}
        </select>
      </div>
      <div class="ed-field">
        <label>${t('editor.roster.pilotsLabel')}</label>
        <div class="roster-pilots-list"></div>
        <button type="button" class="ed-btn-add" data-pilot-add="${gi}">${t('editor.roster.addPilot')}</button>
      </div>
    `;
    list.appendChild(card);

    card.querySelector('.roster-grp-select').addEventListener('change', e => {
      state.roster.groups[gi].missionKey = e.target.value;
      renderRoster(); schedulePreview();
    });

    card.querySelector(`[data-grp-rm="${gi}"]`).addEventListener('click', () => {
      askConfirm({ title: t('confirm.deleteGroup.title'), text: t('confirm.deleteGroup.text'), verb: t('ui.verb.delete'), danger: true }).then(ok => {
        if (!ok || !state.roster.groups[gi]) return;
        state.roster.groups.splice(gi, 1);
        renderRoster(); schedulePreview();
      });
    });

    renderPilots(card.querySelector('.roster-pilots-list'), gi);

    card.querySelector(`[data-pilot-add="${gi}"]`).addEventListener('click', () => {
      // Auto-generate callsign: shortLabel + " 1-" + (n+1)
      const n = state.roster.groups[gi].pilots.length;
      const prefix = parts.shortLabel;
      const autoCallsign = `${prefix} 1-${n + 1}`;
      state.roster.groups[gi].pilots.push({ name: '', callsign: autoCallsign });
      renderPilots(card.querySelector('.roster-pilots-list'), gi);
      schedulePreview();
    });
  });
}

function renderPilots(container, gi) {
  if (!container) return;
  const pilots = state.roster.groups[gi].pilots;
  container.innerHTML = '';

  if (pilots.length === 0) {
    const empty = document.createElement('div');
    empty.className = 'phase-empty';
    empty.style.fontSize = '12px';
    empty.textContent = t('editor.roster.noPilot');
    container.appendChild(empty);
    return;
  }

  pilots.forEach((pilot, pi) => {
    const row = document.createElement('div');
    row.className = 'roster-pilot-row';
    row.innerHTML = `
      <input type="text" class="rp-name"    placeholder="${t('editor.roster.pilotPlaceholder')}" value="${escapeAttr(pilot.name || '')}">
      <input type="text" class="rp-callsign" placeholder="${t('editor.roster.callsignPlaceholder')}" value="${escapeAttr(pilot.callsign || '')}">
      <button type="button" class="ed-btn-icon" data-pilot-rm="${pi}">×</button>
    `;
    container.appendChild(row);
    row.querySelector('.rp-name').dataset.bgf = 'roster.groups.' + gi + '.pilots.' + pi + '.name';       /* le chemin de la valeur : la saisie sur place retrouve ce champ */
    row.querySelector('.rp-callsign').dataset.bgf = 'roster.groups.' + gi + '.pilots.' + pi + '.callsign';

    row.querySelector('.rp-name').addEventListener('input', e => {
      state.roster.groups[gi].pilots[pi].name = e.target.value; schedulePreview();
    });
    row.querySelector('.rp-callsign').addEventListener('input', e => {
      state.roster.groups[gi].pilots[pi].callsign = e.target.value; schedulePreview();
    });
    row.querySelector(`[data-pilot-rm="${pi}"]`).addEventListener('click', () => {
      state.roster.groups[gi].pilots.splice(pi, 1);
      renderPilots(container, gi); schedulePreview();
    });
  });
}

/* Les inscrits de la mission (bloc commun inscrits_block.py) : le champ du nom de chaque ligne de « Équipage », une personne par ligne (aucun type d'appareil) ; un nom placé dit son groupe */
function bgInsFields() {
  return Array.from(document.querySelectorAll('#roster-groups-list .rp-name')).map(input => {
    const m = /\.groups\.(\d+)\.pilots\.(\d+)\./.exec(input.dataset.bgf || ''), gi = m ? +m[1] : 0, pi = m ? +m[2] : 0;
    const row = input.parentNode.querySelector('.rp-callsign'), callsign = row ? row.value.trim() : '';
    return { input: input, gi: gi, pi: pi, label: callsign || insT('group', gi + 1) + ' · ' + (pi + 1), place: insT('group', gi + 1), type: '' };
  });
}
function bgInsPlaces(f) {
  const out = [];
  state.roster.groups.forEach((g, gi) => g.pilots.forEach((p, pi) => { if (gi !== f.gi || pi !== f.pi) out.push({ value: p.name || '', place: insT('group', gi + 1) }); }));
  return out;
}
function mpOnShow() { insLoad(); }       // le shell l'appelle à chaque réaffichage du cadre : les inscrits sont relus, un évènement « storage » manqué se rattrape

/* ============= RADIO PLAN EDITOR ============= */
const RADIO_ITEMS_MAX = 6;
const RADIO_AIRCRAFT_MAX = 6;
const RADIO_RADIOS_MAX = 3;
const RADIO_CHANNELS_MAX = 12;

@@RADIO_BLOCK@@
@@RADIO_BANDS_BLOCK@@
/* Alias libellé BG (libre) → clé DCS de RADIO_POSTES (radio_block.py, la table du Comm Plan Editor, la même que celle du Flight Configurator et du Datacard Generator).
   La table est écrite au build (build_briefing_generator.py : les alias tapés, puis le nom affiché et l'identifiant de chacun des 60 types non WWII).
   Normalisation : toLowerCase().trim(), « / » supprimé, espaces/tirets/« _ » condensés en espace simple.
   Priorité : exact → alias (si la cible a des postes) → sous-chaîne → null. */
const AIRCRAFT_RADIO_ALIAS = @@AIRCRAFT_RADIO_ALIAS@@;

function _normalizeAcft(name) {
  return (name || '').toLowerCase().trim().replace(/\//g, '').replace(/[\s\-_]+/g, ' ');
}

const RADIO_FAMILY_DEFAULT = { 'Ka-50': 'Ka-50_3', 'MiG-29': 'MiG-29S', 'Su-25': 'Su-25T' };

function resolveAircraftRadioKey(name) {
  if (!name) return null;
  // 0. Le nom de famille garde son appareil par défaut, même quand il est aussi un type
  if (Object.prototype.hasOwnProperty.call(RADIO_FAMILY_DEFAULT, name) && Object.prototype.hasOwnProperty.call(RADIO_POSTES, RADIO_FAMILY_DEFAULT[name])) return RADIO_FAMILY_DEFAULT[name];
  // 1. Match exact
  if (Object.prototype.hasOwnProperty.call(RADIO_POSTES, name)) return name;
  const norm = _normalizeAcft(name);
  // « mirage » seul : un Mirage F1 ou un Mirage 2000C, on ne choisit pas
  if (norm === 'mirage') return null;
  // 2. Alias, si sa cible a des postes (sinon la sous-chaîne)
  if (Object.prototype.hasOwnProperty.call(AIRCRAFT_RADIO_ALIAS, norm)
      && Object.prototype.hasOwnProperty.call(RADIO_POSTES, AIRCRAFT_RADIO_ALIAS[norm])) return AIRCRAFT_RADIO_ALIAS[norm];
  // 3. Sous-chaîne heuristique (clé contient le nom ou inversement)
  const normLow = norm;
  for (const key of Object.keys(RADIO_POSTES)) {
    const keyNorm = _normalizeAcft(key);
    if (keyNorm.includes(normLow) || normLow.includes(keyNorm)) return key;
  }
  return null;
}

// Catalogue complet dédupliqué + trié (repli appareil non reconnu)
function getRadioCatalogue() {
  const set = new Set();
  for (const slots of Object.values(RADIO_POSTES)) {
    for (const name of Object.values(slots)) set.add(name);
  }
  // Les postes que la mission ne pré-règle pas (le HF des Mi-24P et Mi-8MT) : leurs noms, hors de la table commune
  for (const slots of Object.values(RADIO_FREE_NAMES)) {
    for (const name of Object.values(slots)) set.add(name);
  }
  return Array.from(set).sort();
}

// Radios pour un appareil donné, ou null si non résolu
function getRadiosForAircraft(name) {
  const key = resolveAircraftRadioKey(name);
  if (!key) return null;
  const list = Object.values(RADIO_POSTES[key]);
  // Après les postes de la table, les postes non pré-réglés du type, dans l'ordre des numéros
  if (Object.prototype.hasOwnProperty.call(RADIO_FREE_NAMES, key)) {
    Object.keys(RADIO_FREE_NAMES[key]).sort((a, b) => Number(a) - Number(b)).forEach(n => list.push(RADIO_FREE_NAMES[key][n]));
  }
  return list;
}

function genId(prefix) {
  return prefix + '_' + Math.random().toString(36).slice(2, 8);
}

function ensureRadioPlanShape() {
  if (!state.radioPlan) state.radioPlan = { items: [], aircraftPlans: [] };
  if (!Array.isArray(state.radioPlan.items)) state.radioPlan.items = [];
  if (!Array.isArray(state.radioPlan.aircraftPlans)) state.radioPlan.aircraftPlans = [];
  // Migration silencieuse (2b) : items sans showOnOverview → cocher les ≤6 premiers
  state.radioPlan.items.forEach((it, idx) => {
    if (!it.id) it.id = genId('it');
    if (it.showOnOverview === undefined) it.showOnOverview = idx < 6;
  });
}

function renderRadioPlan() {
  ensureRadioPlanShape();
  renderRadioItems();
  renderRadioAircrafts();
}

function renderRadioItems() {
  const list = document.getElementById('radio-items-list');
  if (!list) return;
  list.innerHTML = '';
  const items = state.radioPlan.items;
  const addBtn = document.getElementById('radio-item-add');
  if (addBtn) addBtn.disabled = false; // illimité — RADIO_ITEMS_MAX retiré (2b)

  // Compteur showOnOverview (2b)
  const checkedCount = items.filter(it => it.showOnOverview).length;

  // Mise à jour du compteur dans le label de section (2b)
  const sectionLabel = document.querySelector('[data-i18n="editor.radio.items"]');
  if (sectionLabel) {
    sectionLabel.textContent = t('editor.radio.items') + '  ' + checkedCount + '/6';
  }

  items.forEach((it, i) => {
    const row = document.createElement('div');
    row.className = 'ed-radio-item-row';
    const isChecked = it.showOnOverview;
    // Désactiver si déjà 6 cochés et celui-ci n'est pas coché (2b)
    const checkDisabled = !isChecked && checkedCount >= 6;
    row.innerHTML = `
      <label class="ri-overview-check" title="${t('editor.radio.overviewCheckTooltip') || 'Afficher dans l\'aperçu (max 6)'}">
        <input type="checkbox" data-ri-overview ${isChecked ? 'checked' : ''} ${checkDisabled ? 'disabled' : ''}>
      </label>
      <input type="text" data-ri-label placeholder="${t('editor.radio.labelEx')}">
      <input type="text" data-ri-freq placeholder="${t('editor.radio.freqLabel')}">
      <select data-ri-mod>
        <option value="AM">AM</option>
        <option value="FM">FM</option>
      </select>
      <button type="button" class="ed-btn-icon" data-ri-rm aria-label="${t('editor.phases.remove')}">×</button>
    `;
    row.querySelector('[data-ri-label]').value = it.label || '';
    row.querySelector('[data-ri-freq]').value = it.frequency || '';
    row.querySelector('[data-ri-mod]').value = it.modulation || 'AM';
    [['[data-ri-label]', 'label'], ['[data-ri-freq]', 'frequency'], ['[data-ri-mod]', 'modulation']].forEach(([q, k]) => { row.querySelector(q).dataset.bgf = 'radioPlan.items.' + i + '.' + k; });       /* le chemin de la valeur : la saisie sur place retrouve ce champ */

    row.querySelector('[data-ri-overview]').addEventListener('change', e => {
      items[i].showOnOverview = e.target.checked;
      renderRadioItems(); // re-render pour recalculer le compteur et les disabled (2b)
      schedulePreview();
    });
    // Debounce pour éviter le jank avec beaucoup d'appareils/canaux (2a)
    let _riDebounce = null;
    const scheduleAircraftRefresh = () => {
      clearTimeout(_riDebounce);
      _riDebounce = setTimeout(() => renderRadioAircrafts(), 150);
    };
    row.querySelector('[data-ri-label]').addEventListener('input', e => {
      items[i].label = e.target.value;
      scheduleAircraftRefresh(); // met à jour les dropdowns en temps réel (2a)
      schedulePreview();
    });
    row.querySelector('[data-ri-freq]').addEventListener('input', e => {
      items[i].frequency = e.target.value;
      scheduleAircraftRefresh(); // met à jour les dropdowns en temps réel (2a)
      schedulePreview();
    });
    row.querySelector('[data-ri-mod]').addEventListener('change', e => {
      items[i].modulation = e.target.value;
      schedulePreview();
    });
    row.querySelector('[data-ri-rm]').addEventListener('click', () => {
      const removedId = items[i].id;
      items.splice(i, 1);
      // Clean up references in aircraftPlans
      state.radioPlan.aircraftPlans.forEach(ap => {
        (ap.radios || []).forEach(r => {
          (r.channels || []).forEach(ch => {
            if (ch.itemId === removedId) ch.itemId = '';
          });
        });
      });
      renderRadioPlan();
      schedulePreview();
    });
    list.appendChild(row);
  });

  if (items.length === 0) {
    const empty = document.createElement('div');
    empty.className = 'phase-empty';
    empty.textContent = t('editor.radio.addItem');
    list.appendChild(empty);
  }
}

function renderRadioAircrafts() {
  const list = document.getElementById('radio-aircraft-list');
  if (!list) return;
  list.innerHTML = '';
  const plans = state.radioPlan.aircraftPlans;
  const addBtn = document.getElementById('radio-aircraft-add');
  if (addBtn) addBtn.disabled = false; // illimité — RADIO_AIRCRAFT_MAX retiré (2a)

  if (plans.length === 0) {
    const empty = document.createElement('div');
    empty.className = 'phase-empty';
    empty.textContent = t('editor.radio.addAircraft');
    list.appendChild(empty);
    return;
  }

  plans.forEach((ap, ai) => {
    const card = document.createElement('div');
    card.className = 'ed-phase-card';
    card.innerHTML = `
      <div class="phase-num">${t('editor.phases.aircraftSigle')} ${ai + 1}</div>
      <button type="button" class="phase-rm" data-ap-rm="${ai}">${t('editor.imgCard.remove')}</button>
      <div class="ed-field"><label>${t('editor.phases.aircraft')}</label>
        <select data-ap-aircraft="${ai}">
          ${getAllAircraft().map(a => `<option value="${escapeAttr(a)}">${escapeHtml(gameAircraftName(a))}</option>`).join('')}
          <option value="__custom__">${t('select.customAircraft')}</option>
        </select>
      </div>
      <div class="ed-field" data-ap-custom-wrap="${ai}" style="display:none;">
        <label>${t('editor.radio.customName')}</label>
        <input type="text" data-ap-custom="${ai}">
      </div>
      <div class="ed-field">
        <label>${t('editor.radio.helpAircraft').substring(0, 35)}...</label>
        <label class="ed-img-zone" data-img-bind="radioPlan.aircraftPlans.${ai}.image">
          <input type="file" accept="image/*">
          <span class="img-text" data-i18n="editor.imgZone.tap">▲ IMPORTER IMAGE ▲</span>
        </label>
      </div>
      <div class="ed-field" data-radios-wrap="${ai}">
        <label>${t('editor.radio.radiosChannelsLabel')}</label>
        <div data-radios-list="${ai}"></div>
        <button type="button" class="ed-btn-add" data-radio-add="${ai}">${t('editor.radio.addRadio')}</button>
      </div>
    `;
    list.appendChild(card);

    // Set aircraft selector
    const acSel = card.querySelector(`[data-ap-aircraft="${ai}"]`);
    const isCustom = !getAllAircraft().includes(ap.aircraft) && ap.aircraft;
    if (isCustom) {
      acSel.value = '__custom__';
      const wrap = card.querySelector(`[data-ap-custom-wrap="${ai}"]`);
      const cust = card.querySelector(`[data-ap-custom="${ai}"]`);
      wrap.style.display = '';
      cust.value = ap.aircraft;
    } else if (ap.aircraft) {
      acSel.value = ap.aircraft;
    }

    acSel.addEventListener('change', () => {
      const wrap = card.querySelector(`[data-ap-custom-wrap="${ai}"]`);
      if (acSel.value === '__custom__') {
        wrap.style.display = '';
        const cust = card.querySelector(`[data-ap-custom="${ai}"]`);
        plans[ai].aircraft = cust.value || '';
      } else {
        wrap.style.display = 'none';
        plans[ai].aircraft = acSel.value;
      }
      renderAircraftRadios(card.querySelector(`[data-radios-list="${ai}"]`), ai);       // les radios de cette carte seulement
      schedulePreview();
    });
    card.querySelector(`[data-ap-custom="${ai}"]`).addEventListener('input', e => {
      plans[ai].aircraft = e.target.value;
      renderAircraftRadios(card.querySelector(`[data-radios-list="${ai}"]`), ai);
      schedulePreview();
    });

    card.querySelector(`[data-ap-rm="${ai}"]`).addEventListener('click', () => {
      askConfirm({ title: t('confirm.deleteRadioAc.title').replace('{n}', ai + 1), text: t('confirm.deleteRadioAc.text'), verb: t('ui.verb.delete'), danger: true }).then(ok => {
        if (!ok || !plans[ai]) return;
        plans.splice(ai, 1);
        renderRadioAircrafts();
        schedulePreview();
      });
    });

    // If image set, dim radios area and add note
    const radiosWrap = card.querySelector(`[data-radios-wrap="${ai}"]`);
    if (ap.image) {
      radiosWrap.style.opacity = '0.5';
      const note = document.createElement('div');
      note.className = 'ui-avert';
      note.textContent = t('editor.radio.imgNote');
      radiosWrap.insertBefore(note, radiosWrap.firstChild);
    }

    // Render radios
    renderAircraftRadios(card.querySelector(`[data-radios-list="${ai}"]`), ai);

    card.querySelector(`[data-radio-add="${ai}"]`).addEventListener('click', () => {
      if (!plans[ai].radios) plans[ai].radios = [];
      if (plans[ai].radios.length >= RADIO_RADIOS_MAX) return;
      plans[ai].radios.push({ name: '', channels: [] }); // nom vide → « — Aucune — » dans la liste
      renderRadioAircrafts();
      schedulePreview();
    });

    refreshImgZone(card.querySelector(`[data-img-bind="radioPlan.aircraftPlans.${ai}.image"]`));
  });
}

/* Le nom d'une radio : la liste de la suite ; « Autre radio… » ouvre un champ de texte sur place. RADIO_NAME.r : la radio dont la saisie est ouverte (elle survit à un redessin). */
const RADIO_NAME = { r: null, prev: '' };
function radioNameField(ap, r) {
  const label = t('editor.radio.radioName');
  const get = () => typeof r.name === 'string' ? r.name : '';
  const wrap = document.createElement('div');
  wrap.className = 'ed-radio-name';
  const opt = (v, l, off) => { const o = document.createElement('option'); o.value = v; o.textContent = l; if (off) o.setAttribute('data-r-off', ''); return o; };
  const focusList = () => setTimeout(() => {
    const s = wrap.querySelector('select'), m = s && TBM.map.get(s);
    if (m && m.btn) m.btn.focus({ preventScroll: true }); else if (s) s.focus({ preventScroll: true });
  }, 0);
  const posts = () => Array.from(new Set(getRadiosForAircraft(ap.aircraft) || getRadioCatalogue()));
  const paintList = () => {
    wrap.innerHTML = '';
    const cur = get(), list = posts();
    const sel = document.createElement('select');
    sel.className = 'ed-radio-name-sel';
    sel.setAttribute('data-r-name', '');
    sel.setAttribute('data-search', '');
    sel.setAttribute('data-search-empty', t('editor.radio.noRadio'));
    sel.setAttribute('aria-label', label);
    sel.appendChild(opt('', t('editor.radio.none')));
    list.forEach(n => sel.appendChild(opt(n, n)));
    if (cur.trim() !== '' && list.indexOf(cur) < 0) sel.appendChild(opt(cur, cur, true));
    const other = opt('__other__', t('editor.radio.other'));
    other.setAttribute('data-keep', '');
    sel.appendChild(other);
    wrap.appendChild(sel);
    sel.value = cur.trim() === '' ? '' : cur;
    sel.addEventListener('change', () => {
      if (sel.value === '__other__') { RADIO_NAME.r = r; RADIO_NAME.prev = get(); paintInput(); return; }
      const stale = !!sel.querySelector('option[data-r-off]') && !sel.options[sel.selectedIndex].hasAttribute('data-r-off');
      r.name = sel.value;
      schedulePreview();
      if (stale) { paintList(); focusList(); }
    });
  };
  const paintInput = back => {
    wrap.innerHTML = '';
    const inp = document.createElement('input');
    inp.type = 'text'; inp.maxLength = 60; inp.autocomplete = 'off'; inp.spellcheck = false;
    inp.className = 'ed-radio-name-other';
    inp.setAttribute('aria-label', label);
    inp.placeholder = label;
    const cur = get();
    inp.value = back || (cur.trim() !== '' && posts().indexOf(cur) < 0) ? cur : '';
    wrap.appendChild(inp);
    let done = false;
    const leave = cancel => {
      if (done) return;
      done = true;
      RADIO_NAME.r = null;
      r.name = cancel ? RADIO_NAME.prev : inp.value.trim();
      schedulePreview();
      paintList();
    };
    inp.addEventListener('input', () => { r.name = inp.value; schedulePreview(); });
    inp.addEventListener('keydown', e => {
      if (e.key === 'Enter') { e.preventDefault(); leave(false); focusList(); }
      else if (e.key === 'Escape') { e.preventDefault(); leave(true); focusList(); }
    });
    inp.addEventListener('blur', () => setTimeout(() => { if (inp.isConnected) leave(false); }, 0));       // ôté par un redessin : rien ne se valide
    setTimeout(() => inp.focus({ preventScroll: true }), 0);
  };
  if (RADIO_NAME.r === r) paintInput(true); else paintList();
  return wrap;
}

function renderAircraftRadios(container, ai) {
  const ap = state.radioPlan.aircraftPlans[ai];
  container.innerHTML = '';
  (ap.radios || []).forEach((r, ri) => {
    const block = document.createElement('div');
    block.className = 'ed-radio-block';
    block.innerHTML = `
      <div class="ed-radio-block-head">
        <button type="button" class="ed-btn-icon" data-r-rm aria-label="${t('editor.radio.delChanAriaLabel')}">×</button>
      </div>
      <div data-channels-list class="ed-channels-list"></div>
      <button type="button" class="ed-btn-add ed-btn-add-sm" data-channel-add>${t('editor.radio.addChannel')}</button>
    `;
    const head = block.querySelector('.ed-radio-block-head');
    const nameBox = radioNameField(ap, r);
    nameBox.dataset.bgf = 'radioPlan.aircraftPlans.' + ai + '.radios.' + ri + '.name';       /* le champ du poste se redessine (liste ou texte) : son conteneur porte le chemin */
    head.insertBefore(nameBox, head.firstChild);
    block.querySelector('[data-r-rm]').addEventListener('click', () => {
      ap.radios.splice(ri, 1);
      renderRadioAircrafts();
      schedulePreview();
    });

    const chList = block.querySelector('[data-channels-list]');
    renderChannels(chList, ai, ri);

    block.querySelector('[data-channel-add]').addEventListener('click', () => {
      if (!r.channels) r.channels = [];
      if (r.channels.length >= RADIO_CHANNELS_MAX) return;
      r.channels.push({ channel: r.channels.length, itemId: '' });
      renderChannels(chList, ai, ri);
      schedulePreview();
    });
    container.appendChild(block);
  });
}

function renderChannels(container, ai, ri) {
  const r = state.radioPlan.aircraftPlans[ai].radios[ri];
  container.innerHTML = '';
  const items = state.radioPlan.items;

  (r.channels || []).forEach((ch, ci) => {
    // Normalize legacy channels without mode field
    if (!ch.mode) ch.mode = 'item';
    const isCustom = ch.mode === 'custom';

    const row = document.createElement('div');
    row.className = 'ed-channel-row' + (isCustom ? ' custom-mode' : '');

    // Toggle button (tablet-friendly, always first cell)
    const toggleBtn = document.createElement('button');
    toggleBtn.type = 'button';
    toggleBtn.className = 'ed-ch-toggle' + (isCustom ? ' is-custom' : '');
    toggleBtn.textContent = isCustom ? 'FR' : 'IT';
    toggleBtn.title = isCustom ? t('editor.radio.freeFreqTooltip') : t('editor.radio.globalItemTooltip');
    toggleBtn.addEventListener('click', () => {
      if (ch.mode === 'custom') {
        ch.mode = 'item';
        delete ch.label; delete ch.frequency; delete ch.modulation;
        if (!ch.itemId) ch.itemId = '';
      } else {
        ch.mode = 'custom';
        ch.label = ''; ch.frequency = ''; ch.modulation = 'AM';
        ch.itemId = '';
      }
      renderChannels(container, ai, ri);
      schedulePreview();
    });
    row.appendChild(toggleBtn);

    // Channel number input
    const chNumInput = document.createElement('input');
    chNumInput.type = 'number';
    chNumInput.placeholder = t('editor.radio.chLabel');
    chNumInput.min = '0';
    chNumInput.value = ch.channel ?? '';
    const cat = 'radioPlan.aircraftPlans.' + ai + '.radios.' + ri + '.channels.' + ci + '.';       /* le chemin de chaque valeur : la saisie sur place retrouve ce champ */
    chNumInput.dataset.bgf = cat + 'channel';
    chNumInput.addEventListener('input', e => {
      const v = e.target.value;
      ch.channel = v === '' ? '' : parseInt(v, 10);
      schedulePreview();
    });
    row.appendChild(chNumInput);

    if (isCustom) {
      // Label input
      const labelInput = document.createElement('input');
      labelInput.type = 'text';
      labelInput.placeholder = t('editor.radio.chanLabel');
      labelInput.value = ch.label || '';
      labelInput.dataset.bgf = cat + 'label';
      labelInput.addEventListener('input', e => { ch.label = e.target.value; schedulePreview(); });
      row.appendChild(labelInput);

      // Frequency input
      const freqInput = document.createElement('input');
      freqInput.type = 'text';
      freqInput.placeholder = t('editor.radio.chanFreq');
      freqInput.value = ch.frequency || '';
      freqInput.dataset.bgf = cat + 'frequency';
      freqInput.addEventListener('input', e => { ch.frequency = e.target.value; schedulePreview(); });
      row.appendChild(freqInput);

      // Modulation select
      const modSel = document.createElement('select');
      modSel.setAttribute('data-ch-mod', '');
      modSel.innerHTML = '<option value="AM">AM</option><option value="FM">FM</option>';
      modSel.value = ch.modulation || 'AM';
      modSel.dataset.bgf = cat + 'modulation';
      modSel.addEventListener('change', e => { ch.modulation = e.target.value; schedulePreview(); });
      row.appendChild(modSel);
    } else {
      // Item select
      const opts = [`<option value="">${t('select.noItem')}</option>`]
        .concat(items.map(it => `<option value="${escapeAttr(it.id)}">${escapeHtml(it.label || it.frequency || '\u2014')}</option>`))
        .join('');
      const itemSel = document.createElement('select');
      itemSel.setAttribute('data-ch-item', '');
      itemSel.innerHTML = opts;
      itemSel.value = ch.itemId || '';
      itemSel.dataset.bgf = cat + 'itemId';
      itemSel.addEventListener('change', e => { ch.itemId = e.target.value; schedulePreview(); });
      row.appendChild(itemSel);
    }

    // Delete button
    const rmBtn = document.createElement('button');
    rmBtn.type = 'button';
    rmBtn.className = 'ed-btn-icon';
    rmBtn.setAttribute('aria-label', t('editor.radio.delChanAriaLabel'));
    rmBtn.textContent = '×';
    rmBtn.addEventListener('click', () => {
      r.channels.splice(ci, 1);
      renderChannels(container, ai, ri);
      schedulePreview();
    });
    row.appendChild(rmBtn);

    container.appendChild(row);
  });
}

/* Cases des listes : chaque élément est une case de plusieurs lignes (Entrée y insère une ligne), d'autant de lignes que son texte (1 à 6, puis défilement).
   Mesurée au rendu quand la case est visible (scrollHeight : les lignes coupées par la largeur comptent) ; sinon comptée par les retours à la ligne, puis remesurée à l'ouverture de sa section et quand la largeur de l'éditeur change. */
const LIST_FIT = { on: false, w: 0 };
function fitListBox(ta) {
  let n = Math.min(6, (ta.value.match(/\n/g) || []).length + 1);
  ta.rows = 1;
  if (ta.clientWidth > 0) {
    const cs = getComputedStyle(ta), lh = parseFloat(cs.lineHeight) || parseFloat(cs.fontSize) * 1.4, pad = parseFloat(cs.paddingTop) + parseFloat(cs.paddingBottom);
    n = Math.max(1, Math.min(6, Math.round((ta.scrollHeight - pad) / lh)));
  }
  ta.rows = n;
}
function fitListBoxes(root) { root.querySelectorAll('.ed-list-item textarea').forEach(fitListBox); }

function renderList(container) {
  const path = container.dataset.list;
  const items = getByPath(state, path) || [];
  container.innerHTML = '';
  if (!LIST_FIT.on) {
    LIST_FIT.on = true;
    document.addEventListener('toggle', e => { if (e.target && e.target.tagName === 'DETAILS') fitListBoxes(e.target); }, true);
    const ed = document.getElementById('editor');
    if (ed && window.ResizeObserver) new ResizeObserver(() => { if (ed.clientWidth !== LIST_FIT.w) { LIST_FIT.w = ed.clientWidth; fitListBoxes(ed); } }).observe(ed);
  }
  items.forEach((val, i) => {
    const row = document.createElement('div');
    row.className = 'ed-list-item';
    row.innerHTML = `<textarea rows="1"></textarea><button type="button" class="ed-btn-icon" aria-label="Supprimer">×</button>`;
    const inp = row.querySelector('textarea');
    inp.value = val;
    inp.addEventListener('input', () => {
      const arr = getByPath(state, path);
      arr[i] = inp.value;
      fitListBox(inp);
      schedulePreview();
    });
    row.querySelector('button').addEventListener('click', () => {
      const arr = getByPath(state, path);
      arr.splice(i, 1);
      renderList(container);
      schedulePreview();
    });
    container.appendChild(row);
    fitListBox(inp);
  });
}

/* PHASE EDITOR (single-phase view with selector) */
function renderPhaseEditor() {
  const container = document.getElementById('phase-editor');
  const indicator = document.getElementById('phase-indicator');
  const total = state.phases.length;

  // clamp index
  if (currentPhaseIdx >= total) currentPhaseIdx = Math.max(0, total - 1);
  if (currentPhaseIdx < 0) currentPhaseIdx = 0;

  // disable nav buttons when applicable
  document.getElementById('phase-prev').disabled = currentPhaseIdx === 0 || total === 0;
  document.getElementById('phase-next').disabled = currentPhaseIdx >= total - 1 || total === 0;
  document.getElementById('phase-rm').disabled = total === 0;
  document.getElementById('phase-dup').disabled = total === 0;
  document.getElementById('phase-up').disabled = currentPhaseIdx === 0 || total === 0;
  document.getElementById('phase-down').disabled = currentPhaseIdx >= total - 1 || total === 0;

  if (total === 0) {
    indicator.innerHTML = `<strong>0</strong> / 0`;
    container.innerHTML = `<div class="phase-empty">${t('editor.phases.noMission')}<br>${t('editor.phases.addFirst')}</div>`;
    return;
  }

  indicator.innerHTML = `${t('editor.phases.indicatorLabel')} <strong>${currentPhaseIdx + 1}</strong> / ${total}`;

  const ph = state.phases[currentPhaseIdx];
  const i = currentPhaseIdx;

  // Build squadron options — known + guest option
  const sqOptions = [`<option value="">${t('select.noSquadron')}</option>`]
    .concat(wingConfig.squadrons.map(s => {
      const aircraftLabel = s.aircraft.map(gameAircraftName).join(' / ');
      return `<option value="${s.id}">${escapeHtml(s.id)} ${escapeHtml(s.callsign)} — ${escapeHtml(aircraftLabel)}</option>`;
    }))
    .concat([`<option value="__guest__">${t('editor.phases.guestOption')}</option>`])
    .join('');

  const isGuest = ph.squadron === '__guest__';
  const selectedSq = isGuest ? null : getSquadron(ph.squadron);
  const showAircraftSelector = !isGuest && selectedSq && selectedSq.aircraft.length > 1;

  let aircraftSelectorHtml = '';
  if (showAircraftSelector) {
    const acOpts = selectedSq.aircraft.map(a => `<option value="${escapeAttr(a)}">${escapeHtml(gameAircraftName(a))}</option>`).join('');
    aircraftSelectorHtml = `
      <div class="ed-field"><label>${t('editor.phases.aircraft')}</label>
        <select id="pf-aircraft">${acOpts}</select>
      </div>`;
  }

  // Guest fields
  const guestData = ph.guestSquadron || { name: '', subgroup: '', aircraft: '' };
  const guestFieldsHtml = isGuest ? `
    <div class="ed-guest-fields">
      <div class="ed-field"><label>${t('editor.phases.guestName')}</label>
        <input id="pf-guest-name" type="text" value="${escapeAttr(guestData.name)}" placeholder="${t('placeholder.guestName')}">
      </div>
      <div class="ed-field"><label>${t('editor.phases.guestSub')}</label>
        <input id="pf-guest-sub" type="text" value="${escapeAttr(guestData.subgroup)}" placeholder="${t('placeholder.guestSub')}">
      </div>
      <div class="ed-field"><label>${t('editor.phases.guestAircraft')}</label>
        <input id="pf-guest-aircraft" type="text" value="${escapeAttr(guestData.aircraft)}" placeholder="${t('placeholder.guestAircraft')}">
      </div>
    </div>` : '';

  container.innerHTML = `
    <div class="ed-field"><label>${t('editor.phases.title')}</label><input id="pf-title" type="text" value="${escapeAttr(ph.title || '')}"></div>
    <div class="ed-field"><label>${t('editor.phases.squadron')}</label>
      <select id="pf-squadron">${sqOptions}</select>
    </div>
    ${guestFieldsHtml}
    ${aircraftSelectorHtml}
    <div class="ed-field"><label>${t('editor.phases.subgroup')} <span class="ed-label-hint">${t('editor.phases.subgroupHint')}</span></label>
      <input id="pf-subgroup" type="text" value="${escapeAttr(ph.subgroup || '')}" placeholder="${t('placeholder.subgroup')}">
    </div>
    <div class="ed-field"><label>${t('editor.phases.objective')}</label><textarea id="pf-objective" rows="3">${escapeHtml(ph.objective || '')}</textarea></div>
    <div class="ed-field">
      <label>${t('editor.phases.execSteps')}</label>
      <div class="ed-list" id="phase-exec-list"></div>
      <button type="button" class="ed-btn-add" id="phase-exec-add">${t('editor.phases.addStep')}</button>
    </div>
    <div class="ed-field-row">
      <div class="ed-field"><label>${t('editor.phases.flightPlan')}</label><input id="pf-flightPlan" type="text" value="${escapeAttr(ph.flightPlan || '')}"></div>
      <div class="ed-field"><label>${t('editor.phases.threatLevel')}</label>
        <select id="pf-threatLevel">
          <option value="low" data-i18n="threatLevel.low">Faible</option>
          <option value="moderate" data-i18n="threatLevel.moderate">Modéré</option>
          <option value="high" data-i18n="threatLevel.high">Élevé</option>
        </select>
      </div>
    </div>
    <div class="ed-field"><label>${t('editor.phases.notes')}</label><textarea id="pf-notes" rows="3">${escapeHtml(ph.notes || '')}</textarea></div>
    <div class="ed-field">
      <label>${t('editor.phases.images')}</label>
      <div class="ed-img-list" id="phase-images-list"></div>
      <button type="button" class="ed-btn-add" id="phase-img-add">${t('editor.phases.addImage')}</button>
    </div>
  `;

  // Set select values
  container.querySelector('#pf-threatLevel').value = ph.threatLevel || 'low';
  container.querySelector('#pf-squadron').value = ph.squadron || '';
  if (showAircraftSelector) {
    container.querySelector('#pf-aircraft').value = ph.aircraft || selectedSq.aircraft[0];
  }

  // Bind text/textarea fields
  ['title', 'objective', 'flightPlan', 'threatLevel', 'notes'].forEach(field => {
    const el = container.querySelector(`#pf-${field}`);
    if (!el) return;
    el.addEventListener('input', () => { state.phases[i][field] = el.value; schedulePreview(); });
    if (el.tagName === 'SELECT') {
      el.addEventListener('change', () => { state.phases[i][field] = el.value; schedulePreview(); });
    }
  });

  // Subgroup
  const subgroupEl = container.querySelector('#pf-subgroup');
  subgroupEl.addEventListener('input', () => { state.phases[i].subgroup = subgroupEl.value; schedulePreview(); renderRoster(); });

  // Guest fields
  if (isGuest) {
    if (!state.phases[i].guestSquadron) state.phases[i].guestSquadron = { name: '', subgroup: '', aircraft: '' };
    container.querySelector('#pf-guest-name').addEventListener('input', e => {
      state.phases[i].guestSquadron.name = e.target.value; schedulePreview(); renderRoster();
    });
    container.querySelector('#pf-guest-sub').addEventListener('input', e => {
      state.phases[i].guestSquadron.subgroup = e.target.value; schedulePreview(); renderRoster();
    });
    container.querySelector('#pf-guest-aircraft').addEventListener('input', e => {
      state.phases[i].guestSquadron.aircraft = e.target.value; schedulePreview(); renderRoster();
    });
  }

  // Squadron selector re-render on change
  container.querySelector('#pf-squadron').addEventListener('change', e => {
    const newSqId = e.target.value;
    state.phases[i].squadron = newSqId;
    if (newSqId === '__guest__') {
      if (!state.phases[i].guestSquadron) state.phases[i].guestSquadron = { name: '', subgroup: '', aircraft: '' };
      state.phases[i].aircraft = '';
    } else {
      const newSq = getSquadron(newSqId);
      if (!newSq) state.phases[i].aircraft = '';
      else if (newSq.aircraft.length === 1) state.phases[i].aircraft = newSq.aircraft[0];
      else if (!newSq.aircraft.includes(state.phases[i].aircraft)) state.phases[i].aircraft = newSq.aircraft[0];
    }
    renderPhaseEditor(); schedulePreview(); renderRoster();
  });

  // Aircraft selector (multi-aircraft squadrons only)
  const acSel = container.querySelector('#pf-aircraft');
  if (acSel) {
    acSel.addEventListener('change', e => { state.phases[i].aircraft = e.target.value; schedulePreview(); renderRoster(); });
  }

  // Exec list
  const execList = container.querySelector('#phase-exec-list');
  renderPhaseExec(execList, i);
  container.querySelector('#phase-exec-add').addEventListener('click', () => {
    state.phases[i].execution = normalizeExecution(state.phases[i].execution);
    state.phases[i].execution.push({ text: '', subtasks: [] });
    renderPhaseExec(execList, i); schedulePreview();
  });

  // Images list
  normalizePhaseImages(state.phases[i]);
  renderPhaseImages(container.querySelector('#phase-images-list'), i);
  container.querySelector('#phase-img-add').addEventListener('click', () => {
    state.phases[i].images.push({ title: '', data: '', caption: '' });
    renderPhaseImages(container.querySelector('#phase-images-list'), i);
    schedulePreview();
  });

  // Traduire les options data-i18n injectées dynamiquement (threatLevel)
  applyI18nStatic();
}

/* ============= PHASE IMAGES EDITOR ============= */
function renderPhaseImages(listEl, phaseIdx) {
  if (!listEl) return;
  // Always read directly from state — never capture a reference that could be invalidated
  // by normalizePhaseImages or any other array replacement elsewhere
  const imgs = state.phases[phaseIdx].images;
  listEl.innerHTML = '';

  if (imgs.length === 0) {
    const empty = document.createElement('div');
    empty.className = 'phase-empty';
    empty.textContent = t('editor.phases.noImage');
    listEl.appendChild(empty);
    return;
  }

  imgs.forEach((img, k) => {
    const card = document.createElement('div');
    card.className = 'ed-img-card';
    // Use distinct class names instead of shared data-k attribute to avoid querySelector ambiguity
    card.innerHTML = `
      <div class="ed-img-card-num">IMAGE ${k + 1}</div>
      <button type="button" class="ed-img-card-rm" data-card-rm="${k}">${t('editor.imgCard.remove')}</button>
      <div class="ed-field" style="margin-top:8px;">
        <label>${t('editor.phases.imgTitle')}</label>
        <input type="text" class="img-title-inp" value="${escapeAttr(img.title)}" placeholder="${t('placeholder.imgTitle')}">
      </div>
      <div class="ed-field">
        <label>${t('editor.image.label')}</label>
        <label class="ed-img-zone ${img.data ? 'has-img' : ''}" data-phase-img-zone="${phaseIdx}-${k}">
          <input type="file" accept="image/*">
          ${img.data
            ? `<img src="${img.data}" alt="Image ${k + 1}">`
            : `<span class="img-text">${t('editor.imgZone.tapShort')}</span>`}
          ${img.data ? `<button type="button" class="img-rm">×</button>` : ''}
        </label>
      </div>
      <div class="ed-field">
        <label>${t('editor.phases.imgCaption')}</label>
        <textarea class="img-caption-inp" rows="2" placeholder="${t('editor.phases.imgCaptionPlaceholder')}">${escapeHtml(img.caption)}</textarea>
      </div>
    `;
    listEl.appendChild(card);

    // ALL event handlers reference state.phases[phaseIdx].images[k] directly.
    // Closing over `phaseIdx` and `k` (primitives) is safe — they don't get invalidated.
    // Closing over `imgs[k]` (object reference) would be unsafe.

    // Title — direct state access
    const titleInp = card.querySelector('.img-title-inp');
    titleInp.dataset.bgf = 'phases.' + phaseIdx + '.images.' + k + '.title';       /* le chemin de la valeur : la saisie sur place retrouve ce champ */
    titleInp.addEventListener('input', () => {
      state.phases[phaseIdx].images[k].title = titleInp.value;
      schedulePreview();
    });

    // Caption — direct state access
    const captionInp = card.querySelector('.img-caption-inp');
    captionInp.dataset.bgf = 'phases.' + phaseIdx + '.images.' + k + '.caption';
    captionInp.addEventListener('input', () => {
      state.phases[phaseIdx].images[k].caption = captionInp.value;
      schedulePreview();
    });

    // Remove entire card (Suppr. button)
    card.querySelector(`[data-card-rm="${k}"]`).addEventListener('click', () => {
      state.phases[phaseIdx].images.splice(k, 1);
      renderPhaseImages(listEl, phaseIdx);
      schedulePreview();
    });

    // Image upload
    const zone = card.querySelector(`[data-phase-img-zone="${phaseIdx}-${k}"]`);
    const fileInput = zone.querySelector('input[type=file]');
    fileInput.addEventListener('change', async e => {
      const f = e.target.files[0];
      if (!f) return;
      try {
        const { dataUrl } = await compressImageFile(f);
        state.phases[phaseIdx].images[k].data = dataUrl;
        renderPhaseImages(listEl, phaseIdx);
        schedulePreview();
      } catch (err) {
        imageFailToast(err);
      }
      e.target.value = '';
    });

    // Remove image data only (× button — keeps card)
    const rmImg = zone.querySelector('.img-rm');
    if (rmImg) {
      rmImg.addEventListener('click', e => {
        e.preventDefault();
        e.stopPropagation();
        state.phases[phaseIdx].images[k].data = '';
        renderPhaseImages(listEl, phaseIdx);
        schedulePreview();
      });
    }
  });
}

/* Normalize threatLevel to canonical keys: 'low' | 'moderate' | 'high'
   Migre les anciennes valeurs textuelles FR (Faible/Modéré/Élevé) et legacy
   (Danger, Important) vers les clés canoniques. */
function normalizeThreatLevel(lvl) {
  if (!lvl) return 'low';
  // Déjà canonique
  if (lvl === 'low' || lvl === 'moderate' || lvl === 'high') return lvl;
  // Migration exacte depuis la table
  if (Object.prototype.hasOwnProperty.call(THREAT_LEGACY_MAP, lvl)) return THREAT_LEGACY_MAP[lvl];
  // Correspondance floue (anciens briefings) — normalisation accentuée
  const k = lvl.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  if (k.includes('elev') || k.includes('danger') || k.includes('important') || k.includes('critiqu')) return 'high';
  if (k.includes('moder')) return 'moderate';
  return 'low';
}

/* Normalize phase images: migrate legacy mapImage → images[] */
function normalizePhaseImages(ph) {
  if (!Array.isArray(ph.images)) ph.images = [];
  // Migrate legacy single mapImage field
  if (ph.mapImage && ph.images.length === 0) {
    ph.images = [{ title: t('phase.defaultMapTitle'), data: ph.mapImage, caption: '' }];
  }
  // Ensure each entry has all fields — un objet déjà normal (exactement title, data, caption, trois chaînes, dans cet ordre) reste le même, et le tableau aussi quand tous le sont : la saisie sur place retient la ligne par son objet
  const isNormal = img => {
    const ks = img && typeof img === 'object' ? Object.keys(img) : [];
    return ks.length === 3 && ks[0] === 'title' && ks[1] === 'data' && ks[2] === 'caption' && typeof img.title === 'string' && typeof img.data === 'string' && typeof img.caption === 'string';
  };
  if (!ph.images.every(isNormal)) ph.images = ph.images.map(img => isNormal(img) ? img : ({
    title: img.title || '',
    data: img.data || img.mapImage || '',
    caption: img.caption || ''
  }));
  delete ph.mapImage; // clean up legacy field
}
/* Normalize charts: migrate legacy annexes.chart1Name/chart1Img/chart2Name/chart2Img to charts[] */
function normalizeCharts(state) {
  if (!Array.isArray(state.charts)) state.charts = [];
  // Migration legacy : ancien objet annexes avec chart1Name/chart1Img/chart2Name/chart2Img
  if (state.annexes && !Array.isArray(state.annexes)) {
    const legacy = state.annexes;
    if (legacy.chart1Name || legacy.chart1Img) {
      state.charts.push({ name: legacy.chart1Name || '', img: legacy.chart1Img || '' });
    }
    if (legacy.chart2Name || legacy.chart2Img) {
      state.charts.push({ name: legacy.chart2Name || '', img: legacy.chart2Img || '' });
    }
    state.annexes = []; // tableau vide pour Chat H2 à venir
  }
  // Si annexes n'existait pas du tout
  if (!Array.isArray(state.annexes)) state.annexes = [];
  // Normalisation des entrées
  state.charts = state.charts.map(c => ({ name: c.name || '', img: c.img || '' }));
}
// Normalize annexes: ensure shape {title, img, caption} for each entry
function normalizeAnnexes(state) {
  if (!Array.isArray(state.annexes)) state.annexes = [];
  state.annexes = state.annexes.map(a => ({
    title: a.title || '',
    img: a.img || '',
    caption: a.caption || ''
  }));
}
function normalizeExecution(exec) {
  if (!Array.isArray(exec)) return [];
  return exec.map(s => {
    if (typeof s === 'string') return { text: s, subtasks: [] };
    return { text: s.text || '', subtasks: Array.isArray(s.subtasks) ? s.subtasks : [] };
  });
}

function renderCharts() {
  const listEl = document.getElementById('charts-list');
  if (!listEl) return;
  const charts = state.charts;
  listEl.innerHTML = '';

  if (charts.length === 0) {
    const empty = document.createElement('div');
    empty.className = 'phase-empty';
    empty.textContent = t('editor.charts.noChart');
    listEl.appendChild(empty);
    return;
  }

  charts.forEach((chart, k) => {
    const card = document.createElement('div');
    card.className = 'ed-img-card';
    card.innerHTML = `
      <div class="ed-img-card-num">CHART ${k + 1}</div>
      <button type="button" class="ed-img-card-rm" data-chart-rm="${k}">${t('editor.imgCard.remove')}</button>
      <div class="ed-field" style="margin-top:8px;">
        <label>${t('editor.charts.airportLabel')}</label>
        <input type="text" class="chart-name-inp" value="${escapeAttr(chart.name)}" placeholder="${t('placeholder.chartName')}">
      </div>
      <div class="ed-field">
        <label>${t('editor.image.label')}</label>
        <label class="ed-img-zone ${chart.img ? 'has-img' : ''}" data-chart-img-zone="${k}">
          <input type="file" accept="image/*">
          ${chart.img
            ? `<img src="${chart.img}" alt="Chart ${k + 1}">`
            : `<span class="img-text">${t('editor.imgZone.tapShort')}</span>`}
          ${chart.img ? `<button type="button" class="img-rm">\u00d7</button>` : ''}
        </label>
      </div>
    `;
    listEl.appendChild(card);
  });

  // Bindings — calque sur renderPhaseImages
  listEl.querySelectorAll('.chart-name-inp').forEach((inp, k) => {
    inp.dataset.bgf = 'charts.' + k + '.name';       /* le chemin de la valeur : la saisie sur place retrouve ce champ */
    inp.addEventListener('input', () => {
      state.charts[k].name = inp.value;
      schedulePreview();
    });
  });

  listEl.querySelectorAll('[data-chart-rm]').forEach(btn => {
    btn.addEventListener('click', () => {
      const k = parseInt(btn.dataset.chartRm, 10);
      state.charts.splice(k, 1);
      renderCharts();
      schedulePreview();
    });
  });

  listEl.querySelectorAll('[data-chart-img-zone]').forEach(zone => {
    const k = parseInt(zone.dataset.chartImgZone, 10);
    const fileInp = zone.querySelector('input[type="file"]');
    fileInp.addEventListener('change', async e => {
      const f = e.target.files[0];
      if (!f) return;
      showToast(t('toast.imageCompressing'));
      try {
        const { dataUrl } = await compressImageFile(f);
        state.charts[k].img = dataUrl;
        renderCharts();
        schedulePreview();
        showToast(t('toast.imageLoaded'), { type: 'ok' });
      } catch (err) {
        imageFailToast(err);
      }
      e.target.value = '';
    });
    const rmImg = zone.querySelector('.img-rm');
    if (rmImg) {
      rmImg.addEventListener('click', (e) => {
        e.preventDefault();
        e.stopPropagation();
        state.charts[k].img = '';
        renderCharts();
        schedulePreview();
      });
    }
  });
}

/* ============= « + CHARTS… » : les pages de DCS Airfield Charts, en charts du briefing =============
   La fenêtre (l'index du théâtre, la recherche, les pages) est le bloc commun charts_pick_block.py (cp*), celle du Flight Configurator ; ici, son titre, son bouton « Ajouter »
   et ce qu'on fait des pages : une chart par page cochée, nommée « <terrain> · <page> », son image lue, compressée comme une image importée (compressImageFile), tout ou rien.
   Rien n'est demandé au réseau avant l'ouverture de la fenêtre.
   Une rangée des quatorze théâtres (acThRow, .tbm-cats du FC) tient la tête du corps, dans tous les états : un clic montre les terrains d'un autre théâtre (md.th ; la recherche md.q est gardée,
   la fiche et les pages cochées repartent à zéro). Le théâtre de la mission (AC.mission, lu à l'ouverture dans mp_theatre_v1, jamais écrit ici) y porte un point ● : la fenêtre s'ouvre toujours sur lui, rien n'est retenu.
   Le live() de chaque cpLoad est « AC.md === md && md.th === TH » : la réponse d'un théâtre quitté ne pose rien. */
const AC = { md: null, opener: null, at: 0, mission: '' };
function acTheatre() {
  try {
    const o = JSON.parse(localStorage.getItem('mp_theatre_v1'));
    return cpTheatreOf(o && typeof o === 'object' ? o.theatre : '');
  } catch (e) { return cpTheatreOf(''); }
}
function acSync() {
  const md = AC.md, go = document.getElementById('ac-go');
  if (!md || !go) return;
  const n = cpCount(md);
  go.textContent = n === 1 ? t('ac.go.one') : t('ac.go.many').replace('{0}', n);
  go.disabled = n === 0 || md.busy;
}
function acThRow(md) {
  return `<div class="tbm-cats ac-th" role="group" aria-label="${cpEsc(t('ac.th'))}">` + CP_THEATRES.map(id => {
    const mis = id === AC.mission;
    return `<button type="button" class="tbm-cat" data-acth="${cpEsc(id)}" aria-pressed="${id === md.th}"${mis ? ` title="${cpEsc(t('ac.th.mission'))}"` : ''}>${cpEsc(cpThName(id))}${mis ? '<span class="c" aria-hidden="true">●</span>' : ''}</button>`;
  }).join('') + '</div>';
}
function acRender() {
  if (!AC.md) return;
  const body = document.getElementById('ac-body');
  body.innerHTML = acThRow(AC.md) + cpBody(AC.md);
  cpThumbs(AC.md, body);
  acSync();
}
function acOpen() {
  const m = document.getElementById('ac-modal');
  if (!m || !m.hidden) return;
  AC.mission = acTheatre();
  const md = Object.assign(cpNew(AC.mission), { busy: false });
  AC.md = md; AC.opener = document.activeElement && document.activeElement !== document.body ? document.activeElement : document.getElementById('chart-ac'); AC.at = performance.now();
  document.getElementById('ac-title').textContent = cpT('kb.ac.title');
  acRender();
  m.hidden = false;
  document.getElementById('ac-cancel').focus({ preventScroll: true });
  cpLoad(md, () => AC.md === md && md.th === AC.mission, acRender);       // l'index se lit ici, à l'ouverture ; le focus va ensuite à la recherche
}
function acClose() {
  const m = document.getElementById('ac-modal');
  if (!m || m.hidden) return;
  m.hidden = true;
  const o = AC.opener;
  AC.md = null; AC.opener = null; AC.mission = '';
  document.getElementById('ac-body').textContent = '';
  if (o && o.isConnected && o.focus && !o.disabled) { try { o.focus({ preventScroll: true }); } catch (e) { /* le focus est facultatif */ } }
}
/* Le changement de langue : le titre et le corps de la fenêtre ouverte se recomposent */
function acRefresh() {
  if (!AC.md) return;
  document.getElementById('ac-title').textContent = cpT('kb.ac.title');
  const q = document.getElementById('kb-q'), had = q && document.activeElement === q;
  acRender();
  if (had) { const q2 = document.getElementById('kb-q'); if (q2) q2.focus({ preventScroll: true }); }
}
/* Le clic sur un théâtre de la rangée : l'index de ce théâtre ; la recherche reste, le reste repart */
function acPickTheatre(th) {
  const md = AC.md;
  if (!md || md.busy || th === md.th) return;
  md.th = th; md.idx = null; md.err = false; md.fiche = ''; md.sel = new Set();
  acRender();
  cpLoad(md, () => AC.md === md && md.th === th, acRender);
}
async function acGo() {
  const md = AC.md;
  if (!md || md.busy || cpCount(md) === 0) return;
  md.busy = true;
  acSync();
  const added = [];
  try {
    for (const x of cpSelected(md)) {
      const blob = await cpBlob(md.th, x.p);
      const base = x.p.fichier.split('/').pop();
      const { dataUrl } = await compressImageFile(new File([blob], base, { type: blob.type && blob.type.indexOf('image/') === 0 ? blob.type : 'image/png' }));
      added.push({ name: md.fiche + ' · ' + cpPageTitle(x.p, x.i), img: dataUrl });
    }
  } catch (e) {
    console.warn('[BG] charts : page illisible', e);
    md.busy = false;
    if (AC.md === md) acSync();
    showToast(cpT('kb.ac.fail'), { type: 'err', ms: 6000 });       // tout ou rien : rien n'est ajouté, la fenêtre reste ouverte
    return;
  }
  if (AC.md !== md) return;       // la fenêtre a été fermée pendant l'ajout : rien n'est ajouté
  added.forEach(c => state.charts.push(c));
  acClose();
  renderCharts();
  schedulePreview();
}

function renderAnnexes() {
  const listEl = document.getElementById('annexes-list');
  if (!listEl) return;
  const annexes = state.annexes;
  listEl.innerHTML = '';

  if (annexes.length === 0) {
    const empty = document.createElement('div');
    empty.className = 'phase-empty';
    empty.textContent = t('editor.annexes.noAnnex');
    listEl.appendChild(empty);
    return;
  }

  annexes.forEach((annexe, k) => {
    const card = document.createElement('div');
    card.className = 'ed-img-card';
    card.innerHTML = `
      <div class="ed-img-card-num">${t('editor.annexes.numSigle')} ${k + 1}</div>
      <button type="button" class="ed-img-card-rm" data-annexe-rm="${k}">${t('editor.imgCard.remove')}</button>
      <div class="ed-field" style="margin-top:8px;">
        <label>${t('editor.annexes.titleLabel')}</label>
        <input type="text" class="annexe-title-inp" value="${escapeAttr(annexe.title)}" placeholder="${t('placeholder.annexeTitle')}">
      </div>
      <div class="ed-field">
        <label>${t('editor.image.label')}</label>
        <label class="ed-img-zone ${annexe.img ? 'has-img' : ''}" data-annexe-img-zone="${k}">
          <input type="file" accept="image/*">
          ${annexe.img
            ? `<img src="${annexe.img}" alt="Annexe ${k + 1}">`
            : `<span class="img-text">${t('editor.imgZone.tapShort')}</span>`}
          ${annexe.img ? `<button type="button" class="img-rm">\u00d7</button>` : ''}
        </label>
      </div>
      <div class="ed-field">
        <label>${t('editor.annexes.captionLabel')}</label>
        <textarea class="annexe-caption-inp" rows="2" placeholder="${t('editor.annexes.captionPlaceholder')}">${escapeHtml(annexe.caption)}</textarea>
      </div>
    `;
    listEl.appendChild(card);
  });

  // Bindings — calque strict sur renderCharts avec ajout du caption
  listEl.querySelectorAll('.annexe-title-inp').forEach((inp, k) => {
    inp.dataset.bgf = 'annexes.' + k + '.title';       /* le chemin de la valeur : la saisie sur place retrouve ce champ */
    inp.addEventListener('input', () => {
      state.annexes[k].title = inp.value;
      schedulePreview();
    });
  });

  listEl.querySelectorAll('.annexe-caption-inp').forEach((ta, k) => {
    ta.dataset.bgf = 'annexes.' + k + '.caption';
    ta.addEventListener('input', () => {
      state.annexes[k].caption = ta.value;
      schedulePreview();
    });
  });

  listEl.querySelectorAll('[data-annexe-rm]').forEach(btn => {
    btn.addEventListener('click', () => {
      const k = parseInt(btn.dataset.annexeRm, 10);
      state.annexes.splice(k, 1);
      renderAnnexes();
      schedulePreview();
    });
  });

  listEl.querySelectorAll('[data-annexe-img-zone]').forEach(zone => {
    const k = parseInt(zone.dataset.annexeImgZone, 10);
    const fileInp = zone.querySelector('input[type="file"]');
    fileInp.addEventListener('change', async e => {
      const f = e.target.files[0];
      if (!f) return;
      showToast(t('toast.imageCompressing'));
      try {
        const { dataUrl } = await compressImageFile(f);
        state.annexes[k].img = dataUrl;
        renderAnnexes();
        schedulePreview();
        showToast(t('toast.imageLoaded'), { type: 'ok' });
      } catch (err) {
        imageFailToast(err);
      }
      e.target.value = '';
    });
    const rmImg = zone.querySelector('.img-rm');
    if (rmImg) {
      rmImg.addEventListener('click', (e) => {
        e.preventDefault();
        e.stopPropagation();
        state.annexes[k].img = '';
        renderAnnexes();
        schedulePreview();
      });
    }
  });
}


/* ============= CLOUD PRESETS TABLE (copie depuis Weather Editor — re-sync si WX évolue) ============= */
const CLOUD_PRESETS_BG = {
  'Preset1':'FEW',  'Preset2':'FEW',
  'Preset3':'SCT',  'Preset4':'SCT',  'Preset5':'SCT',  'Preset6':'SCT',
  'Preset7':'SCT',  'Preset8':'SCT',  'Preset9':'SCT',  'Preset10':'SCT',
  'Preset11':'SCT', 'Preset12':'SCT',
  'Preset13':'BKN', 'Preset14':'BKN', 'Preset15':'BKN', 'Preset16':'BKN',
  'Preset17':'BKN', 'Preset18':'BKN', 'Preset19':'BKN', 'Preset20':'BKN',
  'Preset21':'OVC', 'Preset22':'OVC', 'Preset23':'OVC', 'Preset24':'OVC',
  'Preset25':'OVC', 'Preset26':'OVC', 'Preset27':'OVC',
  'RainyPreset4':'SCT',  'NEWRAINPRESET4':'SCT',
  'RainyPreset5':'BKN',
  'RainyPreset1':'OVC',  'RainyPreset2':'OVC',  'RainyPreset3':'OVC', 'RainyPreset6':'OVC',
};

/* ============= ASSISTANT METAR — 10A (formulaire) + 10C (la météo de la mission ouverte dans HQ) ============= */

function _randomAirportIcao() {
  const airports = (state.mission.farp || []).filter(a => typeof a === 'object' && !a.isFarp && a.icao);
  if (!airports.length) return '';
  return airports[Math.floor(Math.random() * airports.length)].icao;
}

/* L'écriture et la lecture d'une ligne METAR, les valeurs d'origine, _metarParams, le formulaire et ses textes : le bloc commun metar_block.py (le Datacard Generator le prend aussi) */
@@METAR_BLOCK@@
function openMetarAssistant() {
  const panel = document.getElementById('metar-assistant-panel');
  if (!panel) return;
  panel.style.display = '';
  panel.open = true;
  // Initialiser les params depuis le champ METAR existant ou defaults
  const existing = state.sitac && state.sitac.metar;
  let params = existing ? parseMetarString(existing) : null;
  if (!params) {
    params = _metarDefaults();
    params.icao = _randomAirportIcao();
    if (existing) {
      // Avertir parsing échoué mais ne pas écraser le champ
      console.warn('METAR Assistant: parse failed, starting fresh');
    }
  }
  if (!params.icao) params.icao = _randomAirportIcao();
  _metarParams = params;
  renderMetarAssistant(params);
}

/* Le formulaire du bloc commun dans le panneau, avec ce que le BG ajoute : « Reprendre de la mission d'HQ » (et sa ligne d'aide), et ce que fait « Insérer dans METAR » */
function renderMetarAssistant(p) {
  const cont = document.getElementById('metar-assistant-content');
  if (!cont) return;
  maRender(cont, p, {
    take: `<button type="button" class="ed-btn-add" id="ma-take-hq" aria-describedby="ma-hq-help" data-i18n="metar.hq.btn">${escapeHtml(t('metar.hq.btn'))}</button>`,
    help: `<p class="ui-note" id="ma-hq-help" data-i18n="metar.hq.off" hidden>${escapeHtml(t('metar.hq.off'))}</p>`,
    rendered: bgHqSync,
    render: renderMetarAssistant,
    insert: bgMetarInsert
  });
  // La météo, la date et l'heure de la mission ouverte dans HQ (10C)
  document.getElementById('ma-take-hq').addEventListener('click', bgTakeFromHq);
}

/* « Insérer dans METAR » : écrit le METAR du briefing et referme le panneau */
function bgMetarInsert(newMetar) {
  const setMetar = v => {
    state.sitac.metar = v;
    // Mettre à jour le champ data-bind
    document.querySelectorAll('[data-bind="sitac.metar"]').forEach(inp => { inp.value = v; });
    schedulePreview();
  };
  const run = () => { setMetar(newMetar); persistState(); document.getElementById('metar-assistant-panel').open = false; };       /* écrit tout de suite : « Restaurer » compare le stockage à ce qu'il était à la fin du geste */
  if (state.sitac && state.sitac.metar && state.sitac.metar.trim() && state.sitac.metar.trim() !== newMetar) {
    /* « Remplacer » : le METAR d'avant est gardé, « Restaurer » le rend (le texte et l'aperçu) */
    replaceWithRestore({ keys: [STORAGE_KEY], mem: () => ({ metar: state.sitac.metar }), back: m => { setMetar(m.metar); persistState(); }, msg: t('toast.metarReplaced'), run });
    return;
  }
  run();
}

/* La mission ouverte dans HQ (mission_snapshot_v1), lue comme la ligne de la mission d'HQ la lit (mlSnap : présente et lisible, sinon rien) :
   { sn : la lecture de la ligne (date AAAA-MM-JJ lisible ou '', heure en secondes ou -1), sm : sourceMission, wx : weather.raw, le nœud « weather » du .miz en objet ({} s'il manque),
   hasWx : la mission porte une météo (un nœud « weather » non vide) ; sans elle, le geste ne remplit que la date et l'heure } */
function bgHqRead() {
  const sn = mlSnap();
  if (!sn) return null;
  let o = null;
  try { o = JSON.parse(localStorage.getItem(ML_KEY)); } catch (e) { o = null; }
  if (!o || typeof o !== 'object') return null;
  const wx = o.weather && typeof o.weather === 'object' && o.weather.raw && typeof o.weather.raw === 'object' ? o.weather.raw : {};
  return { sn: sn, sm: o.sourceMission, wx: wx, hasWx: Object.keys(wx).length > 0 };
}

/* Le bouton « Reprendre de la mission d'HQ » : grisé, avec sa raison (infobulle et ligne d'aide), tant qu'aucune mission n'est ouverte dans HQ, ou que la mission n'a ni météo, ni date, ni heure lisibles ;
   l'assistant est rendu à chaque ouverture et la ligne de la mission d'HQ rappelle cette fonction quand elle paraît ou disparaît */
function bgHqSync() {
  const btn = document.getElementById('ma-take-hq'), help = document.getElementById('ma-hq-help');
  if (!btn) return;
  const hq = bgHqRead();
  const on = !!hq && (hq.hasWx || hq.sn.date !== '' || hq.sn.time >= 0);
  const why = hq ? 'metar.hq.nowx' : 'metar.hq.off';
  btn.disabled = !on;
  btn.setAttribute('aria-disabled', on ? 'false' : 'true');
  if (on) { btn.removeAttribute('data-i18n-title'); btn.removeAttribute('title'); }
  else { btn.setAttribute('data-i18n-title', why); btn.title = t(why); }
  if (help) {       // la ligne d'aide ne porte son texte que si le bouton est grisé (aria-describedby lit même un élément caché)
    if (on) { help.removeAttribute('data-i18n'); help.textContent = ''; }
    else { help.setAttribute('data-i18n', why); help.textContent = t(why); }
    help.hidden = on;
  }
}

/* La météo d'une mission (weather.raw, le nœud « weather » du .miz en objet) en paramètres de l'assistant METAR : les conversions de l'ancien import du .miz, lues sur l'objet
   (vent au sol de m/s en kt et de « vers » en « de », QNH de mmHg en hPa, visibilité, température, nuages par preset ou par densité, brouillard, poussière) ; la date du jour et l'heure de départ
   donnent DDhhmm. icao : celui de l'assistant s'il en a un, sinon un aérodrome du briefing tiré au hasard. */
function bgHqToParams(hq, icao) {
  const wx = hq.wx;
  const obj = v => (v && typeof v === 'object') ? v : {};
  const num = (v, d) => (typeof v === 'number' && isFinite(v)) ? v : d;
  // Vent : direction (dir au sol → vient de = (dir+180)%360), vitesse m/s → kt
  const ground = obj(obj(wx.wind).atGround);
  const windDir = Math.round((num(ground.dir, 0) + 180) % 360);
  const windSpd = Math.round(num(ground.speed, 0) * 1.944);
  // QNH : mmHg → hPa
  const qnh = Math.round(num(wx.qnh, 760) * 1.333);
  // Visibilité : m ; ≥10000 → CAVOK
  const visM = num(obj(wx.visibility).distance, 9999);
  const cavok = visM >= 10000;
  // Température °C
  const temp = Math.round(num(obj(wx.season).temperature, 15));
  // Nuages : preset → FEW/SCT/BKN/OVC ; sans preset, la densité → couverture approximative
  const clouds = obj(wx.clouds);
  const presetId = typeof clouds.preset === 'string' ? clouds.preset : '';
  let cloudCover = 'SCT';
  // (la clé du preset doit être propre à la table : « constructor » ou « toString » ne sont pas des presets ; un preset que la table ne connaît pas laisse la densité décider)
  if (presetId && Object.prototype.hasOwnProperty.call(CLOUD_PRESETS_BG, presetId)) {
    cloudCover = CLOUD_PRESETS_BG[presetId].replace(/\+RA$/,'').replace(/\+R$/,'');
  } else {
    const density = Math.trunc(num(clouds.density, 0));
    if      (density === 0) cloudCover = 'NSC';
    else if (density <= 3)  cloudCover = 'FEW';
    else if (density <= 6)  cloudCover = 'SCT';
    else if (density <= 8)  cloudCover = 'BKN';
    else                    cloudCover = 'OVC';
  }
  // Base nuages : en mètres, comme l'assistant la range (le champ « Base ft » la montre en pieds, le METAR en centaines de pieds) ; 457,2 m (1500 ft) sans base
  const cloudBase = num(clouds.base, 457.2);
  // Brouillard/brume et poussière → phénomènes
  const phenomena = [];
  if (wx.enable_fog === true) {
    const fogVis = Math.trunc(num(obj(wx.fog).visibility, 9999));
    if (fogVis < 1000) phenomena.push('FG');
    else if (fogVis < 5000) phenomena.push('BR');
  }
  if (wx.enable_dust && num(wx.dust_density, 0) > 0) phenomena.push('DU');
  // Date/heure de la mission → DDhhmm
  const pad = n => String(n).padStart(2, '0');
  const sm = obj(hq.sm);
  const dm = /^\d{4}-\d{2}-(\d{2})$/.exec(typeof sm.missionDate === 'string' ? sm.missionDate : '');
  const day = dm ? +dm[1] : 1;
  const startSec = (typeof sm.startTime === 'number' && isFinite(sm.startTime) && sm.startTime >= 0) ? Math.floor(sm.startTime) : 0;
  const ddhhmm = pad(day) + pad(Math.floor(startSec / 3600) % 24) + pad(Math.floor((startSec % 3600) / 60));
  return {
    icao: icao || _randomAirportIcao() || '', ddhhmm,
    calm: windSpd === 0, vrb: false,
    windDir, windSpd, windGust: null,
    cavok, visibility: Math.min(visM, 9999),
    phenomena, cloudCover, cloudBase,
    temp, dew: Math.max(temp - 5, -30),
    qnh, qnhInHg: false
  };
}

/* Un champ de l'en-tête (date ou heure), dans l'état et dans son champ de saisie */
function bgSetMeta(k, v) {
  state.meta[k] = v;
  document.querySelectorAll('[data-bind="meta.' + k + '"]').forEach(inp => { inp.value = v; });
  if (k === 'date') bgDateWarn();
}

/* La date et l'heure de la mission d'HQ, au format de l'en-tête ('' : pas connue) */
function bgHqWhen(sn) {
  const st = !sn || sn.time < 0 ? -1 : Math.floor(sn.time), p2 = n => String(n).padStart(2, '0');
  return { date: sn ? sn.date : '', time: st < 0 ? '' : p2(Math.floor(st / 3600) % 24) + ':' + p2(Math.floor((st % 3600) / 60)) };
}
/* Le bouton sous Date et Heure : montré seulement quand la mission d'HQ connaît l'une ou l'autre et que l'en-tête dit autre chose */
function bgWhenSync() {
  const b = document.getElementById('bg-when-hq');
  if (!b) return;
  const w = bgHqWhen(mlSnap()), diff = k => w[k] !== '' && String(state.meta[k] || '').trim() !== w[k];
  const on = diff('date') || diff('time');
  b.hidden = !on;
  if (!on) return;
  const d = w.date === '' ? '' : w.date.slice(8, 10) + '.' + w.date.slice(5, 7) + '.' + w.date.slice(0, 4);
  b.textContent = t('meta.hqWhen').replace('{when}', [d, w.time === '' ? '' : w.time + 'L'].filter(Boolean).join('\u00a0·\u00a0'));
}
function bgTakeWhen() {
  const w = bgHqWhen(mlSnap()), what = [];
  ['date', 'time'].forEach(k => { const old = String(state.meta[k] || '').trim(); if (w[k] !== '' && old !== '' && old !== w[k]) what.push(k); });
  const run = () => { ['date', 'time'].forEach(k => { if (w[k] !== '') bgSetMeta(k, w[k]); }); persistState(); schedulePreview(); return true; };
  if (!what.length) run();
  else replaceWithRestore({
    keys: [STORAGE_KEY],
    mem: () => ({ date: state.meta.date, time: state.meta.time }),
    back: m => { bgSetMeta('date', m.date); bgSetMeta('time', m.time); persistState(); schedulePreview(); },
    msg: t('toast.hqReplaced').replace('{what}', what.map(k => t('toast.hqWhat.' + k)).join(', ')),
    run
  });
  const h = document.querySelector('details[data-section="header"] > summary');       /* le bouton s'en va : le focus au titre de la section, jamais à un champ (sur tablette, le clavier s'ouvrirait) */
  if (h) h.focus({ preventScroll: true });
}

/* « Reprendre de la mission d'HQ » : remplit l'assistant METAR et la date et l'heure de l'en-tête (au format du Datacard Generator : AAAA-MM-JJ, hh:mm) depuis la mission ouverte dans HQ.
   Une valeur vide se remplit sans rien dire (l'assistant à ses valeurs d'origine compte pour vide) ; une valeur différente passe par « Remplacer » : le toast dit ce qui change (météo, date, heure)
   et « Restaurer » rend l'assistant, la date et l'heure d'avant. Le champ METAR lui-même n'est écrit que par « Insérer dans METAR ».
   Une mission sans météo ne touche pas l'assistant : la date et l'heure seules se prennent, et le toast le dit. Une erreur donne le toast d'échec ; l'assistant, la date et l'heure sont rendus tels qu'avant. */
function bgTakeFromHq() {
  const hq = bgHqRead();
  if (!hq || !(hq.hasWx || hq.sn.date !== '' || hq.sn.time >= 0)) { bgHqSync(); return; }
  const was = { ref: _metarParams, date: state.meta.date, time: state.meta.time };
  try {
    const cur = _metarParams || _metarDefaults();
    const np = hq.hasWx ? bgHqToParams(hq, cur.icao) : null;
    const line = p => buildMetarString(Object.assign(uiCopy(p), { icao: '' }));       // ce que l'assistant écrit, sans l'OACI
    const st = hq.sn.time < 0 ? -1 : Math.floor(hq.sn.time);
    const newDate = hq.sn.date, newTime = st < 0 ? '' : String(Math.floor(st / 3600) % 24).padStart(2, '0') + ':' + String(Math.floor((st % 3600) / 60)).padStart(2, '0');
    const oldDate = String(state.meta.date || '').trim(), oldTime = String(state.meta.time || '').trim();
    const what = [];
    if (np && line(cur) !== line(np) && line(cur) !== line(_metarDefaults())) what.push('wx');
    if (newDate !== '' && oldDate !== '' && oldDate !== newDate) what.push('date');
    if (newTime !== '' && oldTime !== '' && oldTime !== newTime) what.push('time');
    const run = () => {
      if (np) _metarParams = np;
      if (newDate !== '') bgSetMeta('date', newDate);
      if (newTime !== '') bgSetMeta('time', newTime);
      if (np) renderMetarAssistant(_metarParams);
      persistState();       /* écrit tout de suite : « Restaurer » compare le stockage à ce qu'il était à la fin du geste */
      schedulePreview();
      return true;
    };
    const noWx = hq.hasWx ? '' : t('metar.hq.nowx');
    if (!what.length) { run(); if (noWx) showToast(noWx); return; }
    replaceWithRestore({
      keys: [STORAGE_KEY],
      mem: () => ({ p: JSON.parse(JSON.stringify(cur)), date: state.meta.date, time: state.meta.time }),
      back: m => { _metarParams = m.p; bgSetMeta('date', m.date); bgSetMeta('time', m.time); renderMetarAssistant(_metarParams); persistState(); schedulePreview(); },
      msg: t('toast.hqReplaced').replace('{what}', what.map(k => t('toast.hqWhat.' + k)).join(', ')) + (noWx ? ' · ' + noWx : ''),
      run
    });
  } catch (e) {
    console.warn('[BG] reprise de la mission d’HQ :', e);
    try {
      _metarParams = was.ref;
      bgSetMeta('date', was.date); bgSetMeta('time', was.time);
      if (document.getElementById('ma-take-hq')) renderMetarAssistant(_metarParams || _metarDefaults());
      persistState();
    } catch (e2) { console.warn('[BG] retour à l’état d’avant :', e2); }
    showToast(t('msg.failed'), { type: 'err' });
  }
}

/* ============= AÉRODROMES STRUCTURÉS (Partie 1 — 10B-lite) =============
   Copie de re-sync : si le modèle évolue, mettre à jour ici aussi.
   migration : string → objet (pattern annexes→charts). */

function migrateAirfieldStrings() {
  if (!state.mission) return;
  if (!Array.isArray(state.mission.farp)) return;
  /* les objets déjà normaux restent les mêmes, et le tableau aussi quand il n'y a rien à migrer (la saisie sur place retient la ligne par son objet) */
  if (state.mission.farp.every(f => typeof f === 'object' && f !== null)) return;
  state.mission.farp = state.mission.farp.map(f => {
    if (typeof f === 'object' && f !== null) return f; // déjà objet
    // Migration string → objet
    const str = String(f).trim();
    const obj = { icao: '', name: '', isFarp: /^(FARP|FOB)\b/i.test(str), rwy: '', atc: false };
    // Séparer sur ' – ' / ' - ' / ':'
    const sepMatch = str.match(/^(.+?)(?:\s*[–\-:]\s*(?:Piste en service\s*[:\-]?\s*|Cap D\/A\s*[:\-]?\s*)?)?(\d+)?(.*)$/i);
    if (sepMatch) {
      obj.name = (sepMatch[1] || str).trim();
      if (sepMatch[2]) obj.rwy = sepMatch[2].trim();
    } else {
      obj.name = str;
    }
    return obj;
  });
}

function renderAirfields() {
  migrateAirfieldStrings();
  // deux éditeurs : mode complet (#airfields-list) et brief simplifié (#s-airfields-list)
  ['airfields-list', 's-airfields-list'].forEach(id => renderAirfieldsInto(document.getElementById(id)));
}

function renderAirfieldsInto(list) {
  if (!list) return;
  list.innerHTML = '';
  const items = state.mission.farp || [];

  items.forEach((af, i) => {
    const row = document.createElement('div');
    row.className = 'ed-airfield-row';
    const isFarp = !!af.isFarp;
    const rwyLabel = isFarp ? t('editor.mission.rwyFarp') : t('editor.mission.rwyAirport');
    row.innerHTML = `
      <input type="text" class="af-icao" placeholder="${escapeAttr(t('placeholder.icao'))}" value="${escapeAttr(af.icao || '')}" ${isFarp ? 'disabled' : ''}>
      <label class="af-farp-check" title="${t('editor.mission.farpCheck')}">
        <input type="checkbox" class="af-farp" ${isFarp ? 'checked' : ''}> ${t('editor.mission.farpCheck')}
      </label>
      <input type="text" class="af-name" placeholder="${t('editor.mission.name')}" value="${escapeAttr(af.name || '')}">
      <input type="text" class="af-rwy" placeholder="${rwyLabel}" value="${escapeAttr(af.rwy || '')}">
      <label class="af-atc-check" title="${t('editor.mission.atc')}">
        <input type="checkbox" class="af-atc" ${af.atc ? 'checked' : ''}> ${t('editor.mission.atc')}
      </label>
      <button type="button" class="ed-btn-icon af-rm" aria-label="${t('editor.imgCard.remove')}">×</button>
    `;

    const icaoInp = row.querySelector('.af-icao');
    const farpChk = row.querySelector('.af-farp');
    const nameInp = row.querySelector('.af-name');
    const rwyInp  = row.querySelector('.af-rwy');
    const atcChk  = row.querySelector('.af-atc');
    const rmBtn   = row.querySelector('.af-rm');
    [[icaoInp, 'icao'], [farpChk, 'isFarp'], [nameInp, 'name'], [rwyInp, 'rwy'], [atcChk, 'atc']].forEach(([el, k]) => { el.dataset.bgf = 'mission.farp.' + i + '.' + k; });       /* le chemin de chaque valeur : la saisie sur place retrouve ce champ */

    farpChk.addEventListener('change', e => {
      items[i].isFarp = e.target.checked;
      if (e.target.checked) { items[i].icao = ''; }
      renderAirfields(); schedulePreview();
    });
    icaoInp.addEventListener('input', e => { items[i].icao = e.target.value; schedulePreview(); });
    nameInp.addEventListener('input', e => { items[i].name = e.target.value; schedulePreview(); });
    rwyInp.addEventListener('input',  e => { items[i].rwy  = e.target.value; schedulePreview(); });
    atcChk.addEventListener('change', e => { items[i].atc  = e.target.checked; schedulePreview(); });
    rmBtn.addEventListener('click', () => { items.splice(i, 1); renderAirfields(); schedulePreview(); });

    list.appendChild(row);
  });

  if (items.length === 0) {
    const empty = document.createElement('div');
    empty.className = 'phase-empty';
    empty.textContent = t('editor.mission.addFarp');
    list.appendChild(empty);
  }
}

function renderAirfieldPreviewItems() {
  const items = (state.mission.farp || []).filter(f => typeof f === 'object' && f !== null);
  if (!items.length) return '';
  return items.map(af => {
    const at = 'mission.farp.' + state.mission.farp.indexOf(af);       /* le rang réel du terrain ; chaque valeur a son repère, les préfixes (« RWY », le cap d'une FARP) et les séparateurs restent hors repère, la ligne garde le sien pour ce que rien d'autre ne porte (la nature FARP) */
    const parts = [];
    if (!af.isFarp && af.icao) parts.push(bgSpan(at + '.icao', 't', escapeHtml(af.icao)));
    parts.push(bgSpan(at + '.name', 't', escapeHtml(af.name || '—')));
    if (af.rwy) {
      const label = af.isFarp ? t('preview.capLabel') : 'RWY';
      parts.push(label + ' ' + bgSpan(at + '.rwy', 't', escapeHtml(af.rwy)));
    }
    parts.push(bgSpan(at + '.atc', 'ed', af.atc ? t('preview.atc') : t('preview.autoinfo')));
    return '<li' + bgMk(at, 'ed') + '>' + parts.join(' — ') + '</li>';
  }).join('');
}
/* Salle des cartes : les aérodromes en tableau à quatre colonnes (OACI, terrain, piste, ATC), sans ligne d'en-tête ; une FARP garde le mot de son cap devant la valeur */
function renderAirfieldPreviewTable(head) {
  const items = (state.mission.farp || []).filter(f => typeof f === 'object' && f !== null);
  if (!items.length) return '';
  return '<table class="p-airfields">' + (head || '') + items.map(af => {
    const at = 'mission.farp.' + state.mission.farp.indexOf(af);
    const icao = !af.isFarp && af.icao ? bgSpan(at + '.icao', 't', escapeHtml(af.icao)) : '';
    const rwy = af.rwy ? (af.isFarp ? escapeHtml(t('preview.capLabel')) + ' ' : '') + bgSpan(at + '.rwy', 't', escapeHtml(af.rwy)) : '';
    return '<tr' + bgMk(at, 'ed') + '><td class="pa-m">' + icao + '</td><td>' + bgSpan(at + '.name', 't', escapeHtml(af.name || '—')) + '</td><td class="pa-m">' + rwy + '</td><td>' + bgSpan(at + '.atc', 'ed', af.atc ? t('preview.atc') : t('preview.autoinfo')) + '</td></tr>';
  }).join('') + '</table>';
}

function renderPhaseExec(container, phaseIdx) {
  const ph = state.phases[phaseIdx];
  // Normalize on first encounter
  ph.execution = normalizeExecution(ph.execution);
  const steps = ph.execution;
  container.innerHTML = '';

  steps.forEach((step, j) => {
    const wrap = document.createElement('div');
    wrap.style.marginBottom = '8px';

    // Step row: [move up] [move down] [input] [remove]
    const row = document.createElement('div');
    row.className = 'ed-list-item';
    row.style.alignItems = 'center';

    // Move buttons
    const moveDiv = document.createElement('div');
    moveDiv.className = 'ed-list-move';

    const upBtn = document.createElement('button');
    upBtn.type = 'button'; upBtn.className = 'ed-btn-move';
    upBtn.textContent = '↑'; upBtn.disabled = j === 0;
    upBtn.addEventListener('click', () => {
      if (j === 0) return;
      [steps[j-1], steps[j]] = [steps[j], steps[j-1]];
      renderPhaseExec(container, phaseIdx); schedulePreview();
    });

    const dnBtn = document.createElement('button');
    dnBtn.type = 'button'; dnBtn.className = 'ed-btn-move';
    dnBtn.textContent = '↓'; dnBtn.disabled = j === steps.length - 1;
    dnBtn.addEventListener('click', () => {
      if (j === steps.length - 1) return;
      [steps[j], steps[j+1]] = [steps[j+1], steps[j]];
      renderPhaseExec(container, phaseIdx); schedulePreview();
    });
    moveDiv.append(upBtn, dnBtn);

    const inp = document.createElement('input');
    inp.type = 'text';
    inp.value = step.text || '';
    inp.addEventListener('input', () => { steps[j].text = inp.value; schedulePreview(); });

    const rmBtn = document.createElement('button');
    rmBtn.type = 'button'; rmBtn.className = 'ed-btn-icon';
    rmBtn.textContent = '×';
    rmBtn.addEventListener('click', () => {
      steps.splice(j, 1);
      renderPhaseExec(container, phaseIdx); schedulePreview();
    });

    row.append(moveDiv, inp, rmBtn);
    wrap.appendChild(row);

    // Sub-tasks section
    const subWrap = document.createElement('div');
    subWrap.className = 'ed-subtask-wrap';

    (step.subtasks || []).forEach((sub, k) => {
      const subRow = document.createElement('div');
      subRow.className = 'ed-subtask-row';
      const subInp = document.createElement('input');
      subInp.type = 'text'; subInp.value = sub;
      subInp.placeholder = `${t('editor.phases.subtaskPlaceholder')} ${String.fromCharCode(97 + k)}`;
      subInp.addEventListener('input', () => { steps[j].subtasks[k] = subInp.value; schedulePreview(); });
      const subRm = document.createElement('button');
      subRm.type = 'button'; subRm.className = 'ed-btn-icon'; subRm.textContent = '×';
      subRm.style.minWidth = '32px'; subRm.style.minHeight = '36px';
      subRm.addEventListener('click', () => {
        steps[j].subtasks.splice(k, 1);
        renderPhaseExec(container, phaseIdx); schedulePreview();
      });
      subRow.append(subInp, subRm);
      subWrap.appendChild(subRow);
    });

    const addSubBtn = document.createElement('button');
    addSubBtn.type = 'button'; addSubBtn.className = 'ed-btn-subtask-add';
    addSubBtn.textContent = t('editor.phases.addSubtask');
    addSubBtn.addEventListener('click', () => {
      steps[j].subtasks.push('');
      renderPhaseExec(container, phaseIdx); schedulePreview();
    });
    subWrap.appendChild(addSubBtn);
    wrap.appendChild(subWrap);
    container.appendChild(wrap);
  });
}

function refreshImgZone(zone) {
  if (!zone) return;
  const path = zone.dataset.imgBind;
  const url = getByPath(state, path);
  zone.classList.toggle('has-img', !!url);
  if (url) {
    zone.innerHTML = `<input type="file" accept="image/*"><img src="${url}" alt="Image chargée"><button type="button" class="img-rm" aria-label="${t('editor.imgZone.removeImageAria')}">×</button>`;
  } else {
    zone.innerHTML = `<input type="file" accept="image/*"><span class="img-text">${t('editor.imgZone.tapShort')}</span>`;
  }
  bindImgZoneEvents(zone);
}

function bindImgZoneEvents(zone) {
  const path = zone.dataset.imgBind;
  const fileInput = zone.querySelector('input[type=file]');
  fileInput.addEventListener('change', async e => {
    const f = e.target.files[0];
    if (!f) return;
    showToast(t('toast.imageCompressing'));
    try {
      const { dataUrl } = await compressImageFile(f);
      setByPath(state, path, dataUrl);
      refreshImgZone(zone);
      schedulePreview();
      showToast(t('toast.imageLoaded'), { type: 'ok' });
    } catch (err) {
      imageFailToast(err);
    }
    e.target.value = '';
  });
  const rm = zone.querySelector('.img-rm');
  if (rm) {
    rm.addEventListener('click', e => {
      e.preventDefault();
      e.stopPropagation();
      setByPath(state, path, '');
      refreshImgZone(zone);
      schedulePreview();
    });
  }
}

/* ============= EDITOR EVENTS ============= */
function bindEditorEvents() {
  // Simple bindings
  document.querySelectorAll('[data-bind]').forEach(input => {
    input.addEventListener('input', () => {
      setByPath(state, input.dataset.bind, input.value);
      if (input.dataset.bind === 'meta.date') bgDateWarn();
      schedulePreview();
    });
  });

  // List add buttons
  document.querySelectorAll('[data-add]').forEach(btn => {
    btn.addEventListener('click', () => {
      const path = btn.dataset.add;
      getByPath(state, path).push('');
      renderList(btn.parentElement.querySelector(`[data-list="${path}"]`));
      schedulePreview();
    });
  });

  // Phase nav
  document.getElementById('phase-prev').addEventListener('click', () => {
    if (currentPhaseIdx > 0) { currentPhaseIdx--; renderPhaseEditor(); }
  });
  document.getElementById('phase-next').addEventListener('click', () => {
    if (currentPhaseIdx < state.phases.length - 1) { currentPhaseIdx++; renderPhaseEditor(); }
  });
  document.getElementById('phase-add').addEventListener('click', () => {
    state.phases.push({
      title: t('phase.newTitle'), objective: '', execution: [],
      flightPlan: '', threatLevel: 'low', notes: '', images: [],
      squadron: '', aircraft: '', subgroup: '',
      guestSquadron: { name: '', subgroup: '', aircraft: '' }
    });
    currentPhaseIdx = state.phases.length - 1;
    renderPhaseEditor(); renderRoster(); schedulePreview();
  });
  document.getElementById('phase-dup').addEventListener('click', () => {
    if (state.phases.length === 0) return;
    const cloned = JSON.parse(JSON.stringify(state.phases[currentPhaseIdx]));
    cloned.title = cloned.title + t('editor.phases.dupSuffix');
    state.phases.splice(currentPhaseIdx + 1, 0, cloned);
    currentPhaseIdx++;
    renderPhaseEditor(); renderRoster(); schedulePreview();
  });

  document.getElementById('phase-up').addEventListener('click', () => {
    if (currentPhaseIdx === 0 || state.phases.length < 2) return;
    [state.phases[currentPhaseIdx-1], state.phases[currentPhaseIdx]] =
      [state.phases[currentPhaseIdx], state.phases[currentPhaseIdx-1]];
    currentPhaseIdx--;
    renderPhaseEditor(); renderRoster(); schedulePreview();
  });

  document.getElementById('phase-down').addEventListener('click', () => {
    if (currentPhaseIdx >= state.phases.length - 1) return;
    [state.phases[currentPhaseIdx], state.phases[currentPhaseIdx+1]] =
      [state.phases[currentPhaseIdx+1], state.phases[currentPhaseIdx]];
    currentPhaseIdx++;
    renderPhaseEditor(); renderRoster(); schedulePreview();
  });
  document.getElementById('phase-rm').addEventListener('click', () => {
    if (state.phases.length === 0) return;
    const k = currentPhaseIdx;
    askConfirm({ title: t('confirm.deletePhase.title').replace('{n}', k + 1), text: t('confirm.deletePhase.text'), verb: t('ui.verb.delete'), danger: true }).then(ok => {
      if (!ok || !state.phases[k]) return;
      state.phases.splice(k, 1);
      if (currentPhaseIdx >= state.phases.length) currentPhaseIdx = Math.max(0, state.phases.length - 1);
      renderPhaseEditor(); renderRoster();
      schedulePreview();
    });
  });

  // Roster: add group (picks first available mission group)
  document.getElementById('roster-group-add').addEventListener('click', () => {
    if (!state.roster) state.roster = { groups: [] };
    const usedKeys = new Set(state.roster.groups.map(g => g.missionKey));
    const available = getMissionGroups().filter(g => !usedKeys.has(g.key));
    if (available.length === 0) return;
    // Auto-select first available
    state.roster.groups.push({ missionKey: available[0].key, pilots: [] });
    renderRoster(); schedulePreview();
  });
  document.getElementById('radio-item-add').addEventListener('click', () => {
    ensureRadioPlanShape();
    // Plafond RADIO_ITEMS_MAX supprimé — items illimités (2b)
    // Initialiser showOnOverview selon qu'il reste de la place (2b)
    const checkedCount = state.radioPlan.items.filter(it => it.showOnOverview).length;
    state.radioPlan.items.push({
      id: genId('it'),
      label: '',
      frequency: '',
      modulation: 'AM',
      showOnOverview: checkedCount < 6
    });
    renderRadioPlan();
    schedulePreview();
  });

  // Radio plan: add aircraft button
  document.getElementById('radio-aircraft-add').addEventListener('click', () => {
    ensureRadioPlanShape();
    // Plafond RADIO_AIRCRAFT_MAX supprimé — nombre d'appareils illimité (2a)
    state.radioPlan.aircraftPlans.push({
      aircraft: getAllAircraft()[0] || '',
      radios: [],
      image: ''
    });
    renderRadioAircrafts();
    schedulePreview();
  });
  document.getElementById('metar-assistant-btn').addEventListener('click', () => {
    openMetarAssistant();
  });
  document.getElementById('airfield-add').addEventListener('click', () => {
    if (!state.mission.farp) state.mission.farp = [];
    state.mission.farp.push({ icao:'', name:'', isFarp:false, rwy:'', atc:false });
    renderAirfields(); schedulePreview();
  });
  document.getElementById('chart-add').addEventListener('click', () => {
    state.charts.push({ name: '', img: '' });
    renderCharts();
    schedulePreview();
  });
  document.getElementById('chart-ac').addEventListener('click', acOpen);
  document.getElementById('ac-close').addEventListener('click', acClose);
  document.getElementById('ac-cancel').addEventListener('click', acClose);
  document.getElementById('ac-backdrop').addEventListener('click', () => { if (AC.md && performance.now() - AC.at > 400) acClose(); });
  document.getElementById('ac-go').addEventListener('click', acGo);
  document.getElementById('ac-body').addEventListener('click', e => {
    const b = e.target.closest ? e.target.closest('[data-acth]') : null;
    if (b) acPickTheatre(b.getAttribute('data-acth'));
  });
  cpBind(document.getElementById('ac-body'), { md: () => AC.md, render: acRender, change: acSync });       // le terrain, une page, la recherche : les gestes du bloc commun
  document.getElementById('annexe-add').addEventListener('click', () => {
    state.annexes.push({ title: '', img: '', caption: '' });
    renderAnnexes();
    schedulePreview();
  });
  // P1.B: wing binding moved to bindWingStorageEvent() (called from init)
}

/* ============= PREVIEW ============= */
let previewTimer = null;
function schedulePreview() {
  if (previewTimer) cancelAnimationFrame(previewTimer);
  previewTimer = requestAnimationFrame(() => {
    previewTimer = null;
    renderPreview();
    persistState();
  });
}

/* ============= LES REPÈRES DE LA SAISIE SUR PLACE (lot mp-bg-saisie) =============
   Chaque valeur imprimée porte, invisibles, ses repères : data-bgp (le chemin dans state, l'index réel du tableau), data-bgk (t : texte court, m : texte long, ed : s'ouvre dans l'éditeur),
   data-bgz (la section de l'éditeur, data-section). Une case composée reçoit un <span> par valeur, sans classe ni style : le dessin ne change pas. Rien d'autre n'entre dans le HTML des pages. */
function bgSec(path) {
  const simple = state.meta.format === 'simple', p = String(path);
  if (/^meta\.(operation|mission|date|time)$/.test(p)) return 'header';
  if (/^meta\./.test(p)) return 'meta';
  if (/^cover\./.test(p)) return 'cover';
  if (/^sitac\.(points|mapImage)/.test(p)) return simple ? 's-situation' : 'sitac';
  if (/^sitac\.metar/.test(p)) return simple ? 's-coord' : 'sitac';
  if (/^sitac\./.test(p)) return 'sitac';
  if (/^mission\.threats/.test(p)) return simple ? 's-situation' : 'mission';
  if (/^mission\.(objectives|targets)/.test(p)) return simple ? 's-mission' : 'mission';
  if (/^mission\.farp/.test(p)) return simple ? 's-coord' : 'mission';
  if (/^radioPlan/.test(p)) return simple ? 's-coord' : 'radio';
  if (/^phases/.test(p)) return simple ? 's-mission' : 'phases';
  if (/^roster/.test(p)) return 'roster';
  if (/^charts/.test(p)) return 'charts';
  if (/^annexes/.test(p)) return 'annexes';
  if (/^photos/.test(p)) return 's-photos';
  if (p === 'wing') return simple ? '' : 'wing';
  return '';
}
/* Les attributs d'une valeur (avec leur espace de tête) ; sec : la section, à défaut celle du chemin ; une case ed sans section (le Wing au brief rapide) ne porte rien */
function bgMk(path, kind, sec) {
  const z = sec === undefined ? bgSec(path) : sec;
  if (kind === 'ed' && !z) return '';
  return (path ? ' data-bgp="' + path + '"' : '') + ' data-bgk="' + kind + '"' + (z ? ' data-bgz="' + z + '"' : '');
}
function bgSpan(path, kind, inner) { return inner === '' ? '' : '<span' + bgMk(path, kind) + '>' + inner + '</span>'; }       /* une valeur que la page n'imprime pas n'a pas de case */
/* Les exports ne portent jamais les repères : dans le clone d'une page, les <span> que bgSpan a ajoutés (sans classe ni style) sont dissous, leur texte rejoint celui d'à côté, et les attributs data-bg* sont retirés ;
   le clone est alors, à l'octet, celui qu'on rendait avant les repères (html2canvas dessine chaque nœud de texte à part : un texte coupé par un <span> ne donnerait pas les mêmes octets) */
function bgStripMarks(root) {
  root.querySelectorAll('.p-imglab').forEach(n => n.remove());       /* le libellé en vrai nœud : l'encadré redevient celui d'avant (data-label et son ::before) */
  root.querySelectorAll('span[data-bgk]:not([class]):not([style])').forEach(sp => sp.replaceWith.apply(sp, Array.prototype.slice.call(sp.childNodes)));
  root.normalize();
  root.querySelectorAll('[data-bgk], [data-bgp], [data-bgz], [data-bgl]').forEach(e => { e.removeAttribute('data-bgk'); e.removeAttribute('data-bgp'); e.removeAttribute('data-bgz'); e.removeAttribute('data-bgl'); });
}
/* Les lignes qui comptent d'une liste de chaînes, avec leur index réel (un trou sauté au rendu ne décale pas les suivantes) */
function bgLive(arr) { return (arr || []).map((v, i) => ({ v: v, i: i })).filter(x => x.v); }

/* ---- Salle des cartes : la page de briefing (sous cartes-nuit et cartes-jour seulement ; sous les quatre autres thèmes, rien de ce qui suit ne change la page d'un octet) ---- */
/* La casse de titre et celle d'une valeur saisie (opération, mission, titre de phase, de couverture ou d'annexe, libellé radio…) : le calcul est commun (ui_block.py, uiTitleCase et uiUserCase, avec la liste des sigles gardés en capitales UI_KEEP_CAPS).
   Une valeur toute en capitales passe en casse de titre ; avec une minuscule, elle s'écrit telle que tapée. Le nom court du wing ne passe jamais ici : il s'écrit toujours tel que tapé. Elle se calcule sur le texte brut, avant l'échappement. */
function bgTitleCase(s) { return uiTitleCase(s); }
function bgUserCase(v) { return uiUserCase(v); }
/* Un texte de la suite (dictionnaire, mot écrit en capitales dans le code) : en casse de titre sous Salle des cartes, tel quel ailleurs ; une valeur saisie : bgUserCase sous Salle des cartes, telle quelle ailleurs.
   La casse se pose valeur par valeur, jamais sur le HTML d'une section. */
function bgD(s) { return bgCartes() ? bgTitleCase(s) : s; }
/* Le titre d'une phase : en capitales aujourd'hui ; sous Salle des cartes, la casse de la valeur saisie */
function bgPhaseTitle(ph) { return bgCartes() ? bgUserCase(ph.title || '') : (ph.title || '').toUpperCase(); }
function bgV(v) { return bgCartes() ? bgUserCase(v) : v; }
/* Un bandeau de section : le grand bandeau qui porte le nom de la mission (ban : celui de l'en-tête du format simple) n'est pas rendu sous Salle des cartes, l'en-tête à trois colonnes le dit ; ailleurs, tel quel */
function pSection(mk, inner, ban) {
  if (bgCartes() && ban) return '';
  return `<div class="p-section"${mk}>${inner}</div>`;
}
/* La date de l'en-tête et du pied : « 22 MAR 1989 », « 22/03/1989 » */
function bgDateShort() {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String((state.meta && state.meta.date) || '').trim());
  return m && +m[2] >= 1 && +m[2] <= 12 ? (+m[3]) + ' ' + t('pg.m' + (+m[2])) + ' ' + m[1] : formatMissionDate(state.meta.date);
}

/* Sous-titre des pages : le document ne dit pas son format. Mode Avancé : opération et mission, tels quels ;
   mode Standard : éléments vides omis. « OPÉRATION » suit la langue de l'interface. */
/* Le champ commence-t-il déjà par ce mot (casse et accents ignorés, dans les deux langues : Opération, OPERATION, Operation) ? Alors l'aperçu ne le préfixe pas une seconde fois. */
function bgLeads(v, word) { return new RegExp('^' + word + '(?![a-z0-9])').test(String(v === undefined || v === null ? '' : v).normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLowerCase()); }
function bgPre(label, v, word) { return bgLeads(v, word) ? '' : label + ' '; }
function pageSubtitle() {
  const op = bgSpan('meta.operation', 't', escapeHtml(state.meta.operation)), mi = bgSpan('meta.mission', 't', escapeHtml(state.meta.mission));
  const preOp = escapeHtml(bgPre(t('simple.hdr.operation'), state.meta.operation, 'operation')), preMi = escapeHtml(bgPre(t('simple.hdr.mission'), state.meta.mission, 'mission'));
  if (state.meta.format === 'simple') {
    const parts = [];
    if (state.meta.operation) parts.push(preOp + op);
    if (state.meta.mission) parts.push(preMi + mi);
    return parts.join(' • ');
  }
  return `${preOp}${op} • ${escapeHtml(bgPre('MISSION', state.meta.mission, 'mission'))}${mi}`;
}

function pageHeader(opts) {
  opts = opts || {};
  // Default right logo to wing logo for consistency on pages without a squadron logo
  const rightLogo = opts.rightLogo || wingConfig.wing.logo;
  const rightAlt = opts.rightAlt || wingConfig.wing.shortName;
  // FIX Bug B : logos du header = <img> sans object-fit (mal rendu par html2canvas,
  // issues #1322, #2425), dans une boîte flex de taille fixe. Pas de background-image :
  // html2canvas le peint à sa taille CSS et l'échelle de l'export PNG (2 000 px de large, ≈ 2,52) le floute.
  const logoBox = (cls, src, alt) =>
    `<div class="${cls}"${bgMk('wing', 'ed')}>${src ? `<img src="${escapeAttr(src)}" alt="${escapeAttr(alt)}">` : ''}</div>`;
  if (bgArchives()) {
    /* Archives : un seul écusson, la référence au-dessus du titre, la classification en haut de page ; le cartouche est au corps de la première page (bgArCart) */
    return `
    <header class="p-header">
      ${logoBox('p-header-logo', wingConfig.wing.logo, wingConfig.wing.shortName)}
      <div class="p-title">
        <div class="p-classif"${bgMk('meta.classification', 'ed')}>${escapeHtml(t('classif.' + state.meta.classification, state.meta.classification))}</div>
        ${state.meta.docRef ? `<div class="op-doc">DOC ${bgSpan('meta.docRef', 't', escapeHtml(state.meta.docRef))}</div>` : ''}
        <h1${bgMk('wing', 'ed')}>${wingIsSet() ? escapeHtml(wingConfig.wing.shortName) + ' · BRIEFING' : 'BRIEFING'}</h1>
      </div>
    </header>
  `;
  }
  if (bgCartes()) {
    /* Salle des cartes : l'écusson (celui de gauche seul), le titre en casse de titre et son sous-titre, le bloc Opération · Mission · Date · Heure, la classification en étiquette */
    const op = state.meta.operation, mi = state.meta.mission, tz = fmtTimeL(state.meta.time), dt = bgDateShort();
    const word = k => escapeHtml(bgTitleCase(t(k)));
    const mval = (path, v) => v ? bgSpan(path, 't', escapeHtml(v)) : '';
    return `
    <header class="p-header">
      ${logoBox('p-header-logo', wingConfig.wing.logo, wingConfig.wing.shortName)}
      <div class="p-title">
        <div class="p-classif"${bgMk('meta.classification', 'ed')}>${escapeHtml(t('classif.' + state.meta.classification, state.meta.classification))}</div>
        <h1${bgMk('wing', 'ed')}>${escapeHtml((wingIsSet() ? wingConfig.wing.shortName + ' · ' : '') + 'Briefing')}</h1>
        <div class="p-sub">${[op ? escapeHtml(bgPre(bgTitleCase(t('simple.hdr.operation')), op, 'operation') + bgUserCase(op)) : '', mi ? escapeHtml(bgPre(t('simple.mission'), mi, 'mission') + bgUserCase(mi)) : ''].filter(Boolean).join(' · ')}</div>
      </div>
      <dl class="p-dmeta">
        <dt>${word('simple.hdr.operation')}</dt><dd>${mval('meta.operation', op)}</dd>
        <dt>${escapeHtml(t('simple.mission'))}</dt><dd>${mval('meta.mission', mi)}</dd>
        <dt>${escapeHtml(t('editor.meta.date'))}</dt><dd>${dt ? bgSpan('meta.date', 't', escapeHtml(dt)) : ''}</dd>
        <dt>${escapeHtml(t('pg.time'))}</dt><dd>${tz ? bgSpan('meta.time', 't', escapeHtml(tz)) : ''}</dd>
      </dl>
    </header>
  `;
  }
  return `
    <header class="p-header">
      ${logoBox('p-header-logo', wingConfig.wing.logo, wingConfig.wing.shortName)}
      <div class="p-title">
        <div class="p-classif"${bgMk('meta.classification', 'ed')}>${escapeHtml(t('classif.' + state.meta.classification, state.meta.classification))}</div>
        <h1${bgMk('wing', 'ed')}>${wingIsSet() ? escapeHtml(wingConfig.wing.shortName) + ' · BRIEFING' : 'BRIEFING'}</h1>
        <div class="p-sub">${pageSubtitle()}</div>
      </div>
      ${logoBox('p-header-logo', rightLogo, rightAlt)}
    </header>
  `;
}

function pageFooter(pageNum, totalPages) {
  if (bgCartes()) {
    /* Salle des cartes : le pied en une ligne, « DOC ‹réf› · ‹jj/mm/aaaa› · ‹hh:mm›L · page ‹i› sur ‹n› » */
    const d = formatMissionDate(state.meta.date), tz = fmtTimeL(state.meta.time);
    const parts = ['DOC' + (state.meta.docRef ? ' ' + bgSpan('meta.docRef', 't', escapeHtml(state.meta.docRef)) : ''), d ? bgSpan('meta.date', 't', escapeHtml(d)) : '', tz ? bgSpan('meta.time', 't', escapeHtml(tz)) : '',
      escapeHtml(t('pg.page').replace('{i}', pageNum).replace('{n}', totalPages))].filter(Boolean);
    return `
    <footer class="p-footer">
      <span class="p-foot1">${parts.join(' · ')}</span>
    </footer>
  `;
  }
  return `
    <footer class="p-footer">
      <span>${bgSpan('meta.docRef', 't', escapeHtml(state.meta.docRef))}</span>
      <span class="p-classif-foot"${bgMk('meta.classification', 'ed')}>${escapeHtml(t('classif.' + state.meta.classification, state.meta.classification))}</span>
      <span>PAGE ${pageNum.toString().padStart(2, '0')} / ${totalPages.toString().padStart(2, '0')}</span>
    </footer>
  `;
}

function imgFrame(label, url, extraClass, mk, lab) {
  mk = mk || '';
  lab = lab || '';       /* le libellé en vrai nœud, quand sa valeur porte un repère (simplePhotoBlock) */
  if (url) return `<div class="p-imgframe${extraClass ? ' ' + extraClass : ''}" data-label="${escapeAttr(label)}"${mk}>${lab}<img src="${url}" alt="${escapeAttr(label)}"></div>`;
  return `<div class="p-imgframe empty" data-label="${escapeAttr(label)}" data-empty-label="${escapeAttr(t('preview.noMapProvided'))}"${mk}>${lab}</div>`;
}

function pageMeta() {
  if (bgArchives()) return '';
  if (bgCartes()) return '';       /* Salle des cartes : la ligne « DOC ▸ … » n'existe plus, l'en-tête et le pied portent la référence, la date et l'heure */
  const d = formatMissionDate(state.meta.date);
  // v2.3.0 : un élément vide est omis avec son séparateur (briefing vierge)
  const tz = fmtTimeL(state.meta.time);
  const dt = [d ? bgSpan('meta.date', 't', escapeHtml(d)) : '', tz ? bgSpan('meta.time', 't', escapeHtml(tz)) : ''].filter(Boolean).join(' · ');
  const parts = [state.meta.docRef ? bgSpan('meta.docRef', 't', escapeHtml(state.meta.docRef)) : '', dt].filter(Boolean);       // la date et l'heure en un seul élément : « 22/03/1989 · 08:00L »
  return `<div class="doc-meta">DOC${parts.length ? ' ▸ ' + parts.join(' ▸ ') : ''}</div>`;
}

function formatMissionDate(d) {
  /* Une date AAAA-MM-JJ se lit à la main (sans objet Date : ni fuseau, ni lecture américaine) et s'imprime JJ/MM/AAAA ; toute autre valeur s'imprime telle quelle */
  if (!d) return '';
  const v = String(d).trim(), m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(v);
  if (!m) return d;
  const mo = parseInt(m[2], 10), dd = parseInt(m[3], 10);
  if (mo < 1 || mo > 12 || dd < 1 || dd > 31) return d;
  return m[3] + '/' + m[2] + '/' + m[1];
}

/* ============= RADIO RENDER HELPERS ============= */
/* Salle des cartes : les fréquences en tableau à trois colonnes (réseau en casse de titre, fréquence, modulation) ; le poste et le canal, s'il y en a, suivent le réseau */
function cartesRadioTable(items, head) {
  return '<table class="radio-summary">' + (head || '') + items.map(it => {
    const at = 'radioPlan.items.' + state.radioPlan.items.indexOf(it);
    const radio = String(it.radio == null ? '' : it.radio).trim(), ch = String(it.channel == null ? '' : it.channel).trim();
    const cr = [bgSpan(at + '.radio', 't', escapeHtml(radio)), (/^\d+$/.test(ch) ? 'CH ' : '') + bgSpan(at + '.channel', 't', escapeHtml(ch))].filter(Boolean).join(' \u00B7 ');
    return '<tr><td class="rs-net"><span' + bgMk(at + '.label', 't') + '>' + escapeHtml(head ? it.label || '—' : bgUserCase(it.label || '—')) + '</span>' + (cr ? ' <span class="radio-cr">' + cr + '</span>' : '') + '</td>'
      + '<td class="rs-m"><span class="radio-freq"' + bgMk(at + '.frequency', 't') + '>' + escapeHtml(it.frequency || '—') + '</span></td>'
      + '<td class="rs-m"><span class="radio-mod"' + (it.modulation ? bgMk(at + '.modulation', 'ed') : '') + '>' + escapeHtml(it.modulation || '') + '</span></td></tr>';
  }).join('') + '</table>';
}
function renderRadioSummary() {
  ensureRadioPlanShape();
  // Aperçu page 3 : uniquement les items showOnOverview (2b)
  const items = (state.radioPlan.items || []).filter(it => it.showOnOverview && (it.label || it.frequency));
  if (items.length === 0) {
    return '<div class="empty-placeholder">' + t('preview.noRadioItems') + '</div>';
  }
  if (bgCartes()) return cartesRadioTable(items);
  if (bgArchives()) return cartesRadioTable(items, bgArHead(['op.net', 'op.freq', 'op.mod']));
  return `<table class="radio-summary">
    ${items.map(it => { const at = 'radioPlan.items.' + state.radioPlan.items.indexOf(it); return `
      <tr>
        <th${bgMk(at + '.label', 't')}>${escapeHtml(it.label || '—')}</th>
        <td><span class="radio-freq"${bgMk(at + '.frequency', 't')}>${escapeHtml(it.frequency || '—')}</span><span class="radio-mod"${it.modulation ? bgMk(at + '.modulation', 'ed') : ''}>${escapeHtml(it.modulation || '')}</span></td>
      </tr>
    `; }).join('')}
  </table>`;
}

function renderRadioTable(ap) {
  ensureRadioPlanShape();
  const itemsById = new Map();
  state.radioPlan.items.forEach(it => { itemsById.set(String(it.id), it); });
  const radios = (ap.radios || []).filter(r => r.name || (r.channels && r.channels.length));
  if (radios.length === 0) {
    return '<div class="empty-placeholder">' + t('preview.noRadioConfig') + '</div>';
  }
  return radios.map(r => {
    const channels = (r.channels || []).filter(ch =>
      ch.channel !== '' && ch.channel !== null && ch.channel !== undefined &&
      (ch.mode === 'custom' ? (ch.frequency || ch.label) : ch.itemId)
    );
    const rat = 'radioPlan.aircraftPlans.' + state.radioPlan.aircraftPlans.indexOf(ap) + '.radios.' + (ap.radios || []).indexOf(r);       /* rangs réels : le poste, puis chaque canal et chaque item du plan */
    if (channels.length === 0) {
      return `<div class="radio-block"${bgMk(rat, 'ed')}>
        <div class="radio-block-name"${bgMk(rat + '.name', 'ed')}>${escapeHtml(r.name || '—')}</div>
        <div class="empty-placeholder" style="margin:4px 0;">Aucun canal</div>
      </div>`;
    }
    return `<div class="radio-block"${bgMk(rat, 'ed')}>
      <div class="radio-block-name"${bgMk(rat + '.name', 'ed')}>${escapeHtml(r.name || '—')}</div>
      <table class="radio-channel-table">
        ${channels.map(ch => {
          const cat = rat + '.channels.' + (r.channels || []).indexOf(ch);
          if (ch.mode === 'custom') {       /* un canal libre : son numéro, sa fréquence et son libellé se saisissent sur place, la modulation est un choix */
            return `<tr>
              <td class="ch-num">CH ${bgSpan(cat + '.channel', 't', escapeHtml(String(ch.channel ?? '')))}</td>
              <td class="ch-freq"${bgMk(cat + '.frequency', 't')}>${escapeHtml(ch.frequency || '—')}</td>
              <td class="ch-mod"${ch.modulation ? bgMk(cat + '.modulation', 'ed') : ''}>${escapeHtml(ch.modulation || '')}</td>
              <td class="ch-custom-label"${ch.label ? bgMk(cat + '.label', 't') : ''}>${escapeHtml(ch.label || '')}</td>
            </tr>`;
          }
          const it = itemsById.get(String(ch.itemId));
          if (it) {       /* un canal relié au plan radio : tout s'ouvre dans l'éditeur (les valeurs de l'item sont celles du plan radio) */
            const iat = 'radioPlan.items.' + state.radioPlan.items.indexOf(it);
            return `<tr>
              <td class="ch-num">CH ${bgSpan(cat + '.channel', 'ed', escapeHtml(String(ch.channel ?? '')))}</td>
              <td class="ch-freq"${bgMk(iat + '.frequency', 'ed')}>${escapeHtml(it.frequency || '—')}</td>
              <td class="ch-mod"${it.modulation ? bgMk(iat + '.modulation', 'ed') : ''}>${escapeHtml(it.modulation || '')}</td>
              <td class="ch-label"${it.label ? bgMk(iat + '.label', 'ed') : ''}>${escapeHtml(it.label || '')}</td>
            </tr>`;
          }
          return `<tr>
            <td class="ch-num">CH ${bgSpan(cat + '.channel', 'ed', escapeHtml(String(ch.channel ?? '')))}</td>
            <td class="ch-freq" colspan="3" style="font-style:italic; color:var(--khaki);"${bgMk(cat + '.itemId', 'ed')}>— non assigné —</td>
          </tr>`;
        }).join('')}
      </table>
    </div>`;
  }).join('');
}

/* Return a unified info object regardless of whether phase uses known or guest squadron */
/* Le sous-groupe d'une ligne qui n'a pas d'escadre lisible (getPhaseSquadronInfo rend null) : le sien, ou celui de sa fiche d'invité ; vide sinon */
function phaseBareSubgroup(ph) {
  if (getPhaseSquadronInfo(ph)) return '';
  const g = ph.squadron === '__guest__' ? (ph.guestSquadron || {}) : {};
  return String(ph.subgroup || g.subgroup || '').trim();
}
/* L'appareil imprimé d'une ligne sans escadre lisible : celui choisi (ph.aircraft) ; vide avec une escadre ou un invité, qui gardent le leur */
function phaseBareAircraft(ph) {
  if (getPhaseSquadronInfo(ph) || ph.squadron === '__guest__' || typeof ph.aircraft !== 'string') return '';
  return gameAircraftName(ph.aircraft.trim());
}
function getPhaseSquadronInfo(ph) {
  if (!ph.squadron) return null;
  if (ph.squadron === '__guest__') {
    const g = ph.guestSquadron || {};
    if (!g.name && !g.aircraft) return null;
    // The guest squadron name IS the squadron identifier (replaces "INVITÉ")
    const guestName = g.name || t('preview.guestFallback');
    return {
      id: guestName,          // guest name = squadron id (e.g. "WOLF")
      callsign: guestName,    // same — no separate callsign for guests
      aircraft: g.aircraft || '?',
      subgroup: ph.subgroup || g.subgroup || '',
      logo: null,
      isGuest: true
    };
  }
  const sq = getSquadron(ph.squadron);
  if (!sq) return null;
  return {
    id: sq.id,
    callsign: sq.callsign,
    aircraft: ph.aircraft || sq.aircraft[0],
    subgroup: ph.subgroup || '',
    logo: sq.logo,
    isGuest: false
  };
}

/* ============= BRIEF SIMPLIFIÉ — PAGES (v2.3.0) =============
   Une page de mission (Situation, Mission + tableau des vols, Fréquences, Terrains, Météo),
   puis des pages de photos (deux par page) s'il y en a. Un bloc sans contenu n'est pas rendu.
   Pas de bloc Menaces dans ce mode. */
/* Une heure imprimée : la valeur rognée ; « h:mm » ou « hh:mm » valide (heures 0 à 23, minutes 0 à 59) reçoit un L, l'heure locale du théâtre (08:00 → 08:00L) ; toute autre valeur (08:00Z, 10:00 L, 0800, 24:00, 99:99) s'imprime telle quelle ; vide : rien (ni séparateur) */
function fmtTimeL(v) { const s = String(v === undefined || v === null ? '' : v).trim(); return /^([01]?\d|2[0-3]):[0-5]\d$/.test(s) ? s + 'L' : s; }
function simpleBannerText() {
  const lead = !!state.meta.mission && bgLeads(state.meta.mission, 'mission');       /* un champ qui commence déjà par « mission » : pas de second « MISSION » */
  let s = lead ? '' : escapeHtml(t('simple.hdr.mission'));
  if (state.meta.mission) s += (lead ? '' : ' ') + bgSpan('meta.mission', 't', escapeHtml(state.meta.mission));
  const d = formatMissionDate(state.meta.date);
  if (d) s += ' · ' + bgSpan('meta.date', 't', escapeHtml(d));
  const tz = fmtTimeL(state.meta.time);
  if (tz) s += ' · ' + bgSpan('meta.time', 't', escapeHtml(tz));
  return s;
}

/* Une ligne par mission de l'état : [vol, appareil, tâche, départ] */
function simpleFlightRows() {
  return (state.phases || []).map(ph => {
    const info = getPhaseSquadronInfo(ph);
    /* une ligne sans escadre lisible (sans escadre, escadre invitée sans nom ni appareil, escadre absente de la configuration Wing) mais avec un sous-groupe imprime ce sous-groupe seul ; sans rien, « — » */
    const vol = info ? getRosterLabelParts(info).shortLabel : phaseBareSubgroup(ph);
    /* un groupe sans escadron imprime l'appareil choisi (ph.aircraft) ; un groupe d'escadron ou invité garde le sien */
    const acft = (info && info.aircraft && info.aircraft !== '?') ? gameAircraftName(info.aircraft) : phaseBareAircraft(ph);
    const n = parseInt(ph.count, 10);
    const app = (Number.isInteger(n) && n >= 1) ? (acft ? n + '× ' + acft : n + '×') : acft;
    return [vol, app, ph.title || '', ph.departure || ''];
  });
}

/* ============= v2.4.0 — menaces et cibles (partagés par les deux formats) ============= */
const THREAT_CATS = [
  ['tanks', 'preview.threatTanks'],
  ['apc',   'preview.threatApc'],
  ['aaa',   'preview.threatAaa'],
  ['sam',   'preview.threatSam']
];

/* Une cellule du bloc Menaces : le nom de la catégorie et les menaces sur la même ligne. */
function threatCellHtml(nameKey, value, k) {
  const p = 'mission.threats.' + k;
  return `<div class="menace-cell"${bgMk(p, 'ed')}><strong>${bgArchives() ? t(nameKey).replace(/^◣ */, '') : t(nameKey)}</strong><span class="menace-val"${bgMk(p, 't')}>${escapeHtml(value)}</span></div>`;
}

/* Les cibles qui comptent : une cible dont les quatre champs sont vides est ignorée. */
function nonEmptyTargets() {
  const list = (state.mission && Array.isArray(state.mission.targets)) ? state.mission.targets : [];
  const f = v => String(v == null ? '' : v).trim();
  return list.filter(tg => tg && (f(tg.num) || f(tg.nature) || f(tg.position) || f(tg.remark)));
}

function targetsTableHtml(list) {
  const cell = v => escapeHtml(String(v == null ? '' : v).trim() ? v : '—');
  const tk = (tg, f) => bgMk('mission.targets.' + state.mission.targets.indexOf(tg) + '.' + f, 't');       /* une valeur = un repère, au rang réel de la cible */
  return `<table class="p-targets">
        <thead><tr>
          <th class="c-num">${t('preview.targetNum')}</th>
          <th class="c-nat">${t('preview.targetNature')}</th>
          <th class="c-pos">${t('preview.targetPosition')}</th>
          <th>${t('preview.targetRemark')}</th>
        </tr></thead>
        <tbody>${list.map(tg => `<tr>
          <td class="tg-num"${tk(tg, 'num')}>${cell(tg.num)}</td>
          <td class="tg-nature"${tk(tg, 'nature')}>${cell(tg.nature)}</td>
          <td class="tg-pos"${tk(tg, 'position')}>${cell(tg.position)}</td>
          <td class="tg-remark"${tk(tg, 'remark')}>${cell(tg.remark)}</td>
        </tr>`).join('')}</tbody>
      </table>`;
}

function simplePhotoBlock(p, n, mk) {
  const label = t('simple.photoLabel') + ' ' + n + (p.title ? ' — ' + p.title : '');
  const at = 'photos.' + (state.photos || []).indexOf(p);
  /* Le titre est une valeur de la page : son repère demande un vrai nœud, et le libellé de l'encadré (« PHOTO n — titre », dessiné par ::before depuis data-label) devient ce nœud, au même endroit et au même dessin (.p-imglab) ;
     data-bgl éteint le ::before. Sans repère, ou sans titre, rien ne change : data-label et son ::before d'aujourd'hui. Les exports passent par bgStripMarks, qui ôte le nœud et rend le cadre tel qu'il était. */
  const titleMk = p.title ? bgMk(at + '.title', 't') : '';
  const lab = titleMk ? `<span class="p-imglab">${escapeHtml(t('simple.photoLabel') + ' ' + n + ' — ')}<span${titleMk}>${escapeHtml(p.title)}</span></span>` : '';
  const frame = p.img
    ? imgFrame(label, p.img, '', titleMk ? ' data-bgl="1"' : '', lab)
    : `<div class="p-imgframe empty" data-label="${escapeAttr(label)}" data-empty-label="${escapeAttr(t('simple.noPhoto'))}"${titleMk ? ' data-bgl="1"' : ''}>${lab}</div>`;
  return `<div class="p-photo"${mk || ''}>${frame}${p.caption ? `<div class="p-photo-caption p-ml"${bgMk(at + '.caption', 'm')}>${escapeHtml(p.caption)}</div>` : ''}</div>`;
}

/* ============= ARCHIVES : L'ORDRE D'OPÉRATION =============
   Format Standard : cinq paragraphes (un bloc chacun, Transmissions et Soutien côte à côte en un seul), numérotés sans trou, puis les annexes, une lettre par sujet dans l'ordre des pages ;
   les lettres sont posées avant la pagination, les renvois les citent. Les valeurs gardent leur casse et leur repère. */
function bgArHead(keys) { return '<thead><tr>' + keys.map(k => '<th>' + escapeHtml(t(k)) + '</th>').join('') + '</tr></thead>'; }
/* Le cartouche de la première page ; une valeur vide laisse sa case vide ; « 08:00 » s'écrit « 0800L » */
function bgArCart() {
  const raw = String(state.meta.time || '').trim(), tz = /^([01]?\d|2[0-3]):[0-5]\d$/.test(raw) ? raw.replace(':', '').padStart(4, '0') + 'L' : raw;
  const box = (key, v) => `<div><span>${escapeHtml(t(key))}</span><em>${v}</em></div>`;
  const val = (path, kind, v) => bgSpan(path, kind, escapeHtml(v || ''));
  return `<div class="op-cart">${box('editor.meta.operation', val('meta.operation', 't', state.meta.operation))}${box('editor.meta.missionCode', val('meta.mission', 't', state.meta.mission))}${box('editor.meta.date', val('meta.date', 't', state.meta.date ? bgDateShort() : ''))}${box('pg.time', val('meta.time', 't', tz))}</div>`;
}
function bgArAnnex(letter, title) { return `${escapeHtml(t('op.annex'))} ${letter} — ${escapeHtml(title)}.`; }

function bgArSimplePages() {
  const pages = [];
  const points = bgLive(state.sitac && state.sitac.points);
  const objectives = bgLive(state.mission && state.mission.objectives);
  const rows = simpleFlightRows();
  const radioItems = ((state.radioPlan && state.radioPlan.items) || []).filter(it => it && (it.label || it.frequency));
  const airfields = (state.mission && Array.isArray(state.mission.farp)) ? renderAirfieldPreviewTable(bgArHead(['op.icao', 'op.field', 'op.rwy', 'op.atc'])) : '';
  const metar = ((state.sitac && state.sitac.metar) || '').trim();
  const mapUrl = (state.sitac && state.sitac.mapImage) || '';
  const th = (state.mission && state.mission.threats) || {};
  const threatCells = THREAT_CATS.filter(([k]) => String(th[k] == null ? '' : th[k]).trim()).map(([k, key]) => threatCellHtml(key, th[k], k));
  const threatNote = String(th.note == null ? '' : th.note).trim() ? th.note : '';
  const hasThreats = threatCells.length > 0 || !!threatNote;
  const tgList = nonEmptyTargets();
  const photos = (state.photos || []).filter(p => p && (p.img || p.title || p.caption));
  let used = 0;
  const letter = () => String.fromCharCode(65 + used++);
  const serie = (mapUrl || hasThreats || tgList.length) ? letter() : '';
  const photoL = photos.length ? letter() : '';
  const chartL = state.charts.filter(c => c.img || c.name).map(letter);

  let num = 0;
  const para = (key, sec) => `<div class="op-para"${bgMk('', 'ed', sec)}>${++num}. ${escapeHtml(t('op.' + key))}.</div>`;
  const li = (x, path) => `<li class="p-ml"${bgMk(path + '.' + x.i, 'm')}>${escapeHtml(x.v)}</li>`;
  const list = (items, path, cls) => `<ul class="p-bullets${cls}">${items.map(x => li(x, path)).join('')}</ul>`;
  /* les morceaux d'un paragraphe trop long pour une page : ce qui précède (titre, sous-titre), puis un point ; le titre part avec le premier point */
  const atoms = (pre, items, path, cls) => items.map((x, n) => ({ pre: n ? '' : pre, cls, path, n, li: li(x, path) }));
  const join = chunks => chunks.map((c, i) => {
    if (!c.li) return c.html || c.pre;
    const prev = chunks[i - 1], next = chunks[i + 1];
    const open = c.pre || !prev || !prev.li || prev.path !== c.path;
    return (open ? c.pre + `<ul class="p-bullets${c.cls}"${c.n ? ` style="counter-reset: pb ${c.n}"` : ''}>` : '') + c.li + (!next || !next.li || next.pre || next.path !== c.path ? '</ul>' : '');
  }).join('');
  const blocks = [];
  if (points.length || hasThreats || metar) {
    const head = para('situation', 's-situation'), parts = [];
    let b = head, k = 0, pre = head;
    const titled = hasThreats || !!metar;
    const sous = (key, sec, after) => `<div class="op-sub"${bgMk('', 'ed', sec)}>${'abc'[k++]}. ${escapeHtml(t(key))}.${after ? ' <i>' + after + '</i>' : ''}</div>`;
    const add = html => { b += html; parts.push({ pre: pre + html }); pre = ''; };
    if (points.length) {
      const sub = titled ? sous('op.general', 's-situation') : '', cls = titled ? ' op-n' : '';
      b += sub + list(points, 'sitac.points', cls);
      parts.push(...atoms(pre + sub, points, 'sitac.points', cls));
      pre = '';
    }
    if (hasThreats) add(sous('op.enemy', 's-situation', escapeHtml(t('op.see').replace('{x}', serie))));
    if (metar) add(sous('op.weather', 's-coord', `<span${bgMk('sitac.metar', 't')}>${escapeHtml(metar)}</span>`));
    blocks.push({ html: b, parts });
  }
  if (objectives.length) {
    const head = para('mission', 's-mission');
    blocks.push({ html: head + list(objectives, 'mission.objectives', ''), parts: atoms(head, objectives, 'mission.objectives', '') });
  }
  if (rows.length) {
    const dash = v => escapeHtml(v || '—');
    blocks.push(para('execution', 's-mission') + `<table class="p-flights">${bgArHead(['simple.th.flight', 'simple.th.aircraft', 'simple.task', 'simple.departure'])}<tbody>${rows.map((r, k) => `<tr>
          <td class="fl-vol"${bgMk('phases.' + k, 'ed')}>${dash(r[0])}</td>
          <td class="fl-ac"${bgMk('phases.' + k, 'ed')}>${dash(r[1])}</td>
          <td class="fl-task"${bgMk('phases.' + k + '.title', 't')}>${dash(r[2])}</td>
          <td class="fl-dep"${bgMk('phases.' + k + '.departure', 't')}>${dash(r[3])}</td>
        </tr>`).join('')}</tbody></table>`);
  }
  const cols = [];
  if (radioItems.length) cols.push(para('signal', 's-coord') + cartesRadioTable(radioItems, bgArHead(['op.net', 'op.freq', 'op.mod'])));
  if (airfields || chartL.length) {
    const ref = chartL.length > 1 ? chartL.slice(0, -1).join(', ') + ' ' + t('op.and') + ' ' + chartL[chartL.length - 1] : chartL[0];
    cols.push(para('support', 's-coord') + airfields + (chartL.length ? `<div class="op-note"${bgMk('', 'ed', 'charts')}>${escapeHtml(t(chartL.length > 1 ? 'op.charts' : 'op.chart').replace('{x}', ref))}</div>` : ''));
  }
  if (cols.length) blocks.push(cols.length > 1 ? `<div class="p-2col"><div>${cols[0]}</div><div>${cols[1]}</div></div>` : cols[0]);

  /* un paragraphe reste d'un bloc s'il tient seul sur une page ; sinon il se découpe entre deux points et entre deux sous-parties */
  const cart = cont => cont ? '' : bgArCart();
  const flow = [];
  blocks.forEach(x => {
    if (x.parts && !pageFits(cart(flow.length > 0) + x.html)) flow.push(...x.parts);
    else flow.push({ html: x.html || x });
  });
  paginateBlocks(cart, flow, '', join).forEach(body => pages.push({ body }));

  if (serie) {
    const tb = [];
    if (mapUrl) tb.push({ tag: 'map', html: imgFrame(t('preview.sitacImgCaption'), mapUrl, hasThreats || tgList.length ? 'p-map-cap' : 'p-map-full', bgMk('sitac.mapImage', 'ed')) });
    if (hasThreats) tb.push({ tag: 'threats', html: (threatCells.length ? `<div class="menace-grid">${threatCells.join('')}</div>` : '') +
      (threatNote ? `<div class="txt-small p-ml">▲ ${bgSpan('mission.threats.note', 'm', escapeHtml(threatNote))}</div>` : '') });
    if (tgList.length) tb.push({ tag: 'targets', html: `<div class="p-subsection"${bgMk('', 'ed', 's-mission')}>${t('preview.targets')}</div>${targetsTableHtml(tgList)}` });
    paginateBlocks((cont, tags) => pSection(bgMk('', 'ed', tags.indexOf('threats') < 0 && tags.indexOf('targets') >= 0 ? 's-mission' : 's-situation'),
      bgArAnnex(serie, tags.map(g => t(g === 'threats' ? 'op.enemyTitle' : 'simple.hdr.' + g)).join(' · '))), tb).forEach(body => pages.push({ body }));
  }
  for (let k = 0; k < photos.length; k += 2) {
    pages.push({
      body: pSection(bgMk('', 'ed', 's-photos'), bgArAnnex(photoL, t('simple.photosBanner'))) +
        photos.slice(k, k + 2).map((p, j) => simplePhotoBlock(p, k + j + 1, bgMk('photos.' + (state.photos || []).indexOf(p), 'ed'))).join('')
    });
  }
  let c = 0;
  chartPages(idx => bgArAnnex(chartL[c++], t('op.chartTitle') + ', ' + t('preview.chartPage').replace(/^.*· */, '') + ' ' + (idx + 1))).forEach(pg => pages.push(pg));
  return pages;
}

function buildSimplePages() {
  if (bgArchives()) return bgArSimplePages();
  const pages = [];
  const points = bgLive(state.sitac && state.sitac.points);
  const objectives = bgLive(state.mission && state.mission.objectives);
  const rows = simpleFlightRows();
  const radioItems = ((state.radioPlan && state.radioPlan.items) || []).filter(it => it && (it.label || it.frequency));
  const radioIdx = it => (state.radioPlan.items || []).indexOf(it);
  const airfields = (state.mission && Array.isArray(state.mission.farp)) ? renderAirfieldPreviewItems() : '';
  const cartes = bgCartes();
  let metarDone = false;
  const metar = ((state.sitac && state.sitac.metar) || '').trim();
  const dash = v => escapeHtml(v || '—');
  const contLabel = () => ' · ' + escapeHtml(t('simple.hdr.cont'));

  // v2.4.0 — la page de mission est faite de blocs (rubrique + contenu) ; un bloc ne se coupe pas :
  // ceux qui ne tiennent plus passent sur une page « suite » (paginateBlocks).
  const blocks = [];

  if (points.length) {
    blocks.push(`<div class="p-subsection"${bgMk('', 'ed', 's-situation')}>${t('simple.situation')}</div>
      <ul class="p-bullets">${points.map(p => `<li class="p-ml"${bgMk('sitac.points.' + p.i, 'm')}>${escapeHtml(p.v)}</li>`).join('')}</ul>`);
  }

  if (objectives.length || rows.length) {
    let b = `<div class="p-subsection"${bgMk('', 'ed', 's-mission')}>${t('simple.mission')}</div>`;
    if (objectives.length) {
      b += `<ul class="p-bullets">${objectives.map(o => `<li class="p-ml"${bgMk('mission.objectives.' + o.i, 'm')}>${escapeHtml(o.v)}</li>`).join('')}</ul>`;
    }
    if (rows.length) {
      if (bgCartes()) b += `<div class="p-subsection">${escapeHtml(t('editor.simple.flights'))}</div>`;       /* Salle des cartes : « Groupes » titre le tableau des vols */
      b += `<table class="p-flights">
        <thead><tr>
          <th class="c-vol">${t('simple.th.flight')}</th>
          <th class="c-ac">${t('simple.th.aircraft')}</th>
          <th>${t('simple.task')}</th>
          <th class="c-dep">${t('simple.departure')}</th>
        </tr></thead>
        <tbody>${rows.map((r, k) => `<tr>
          <td class="fl-vol"${bgMk('phases.' + k, 'ed')}>${dash(r[0])}</td>
          <td class="fl-ac"${bgMk('phases.' + k, 'ed')}>${dash(r[1])}</td>
          <td class="fl-task"${bgMk('phases.' + k + '.title', 't')}>${dash(r[2])}</td>
          <td class="fl-dep"${bgMk('phases.' + k + '.departure', 't')}>${dash(r[3])}</td>
        </tr>`).join('')}</tbody>
      </table>`;
    }
    blocks.push(b);
  }

  if (radioItems.length || airfields) {
    // radio et canal facultatifs : une colonne entre le libellé et la fréquence,
    // seulement si au moins une ligne affichée en porte un.
    const crText = it => {
      const radio = String(it.radio == null ? '' : it.radio).trim();
      const ch = String(it.channel == null ? '' : it.channel).trim();
      return [radio, /^\d+$/.test(ch) ? 'CH ' + ch : ch].filter(Boolean).join(' \u00B7 ');
    };
    const hasCr = radioItems.some(it => crText(it));
    /* le poste et le canal, chacun son repère ; « CH » et « · » restent hors repère (le même texte que crText) */
    const crHtml = it => {
      const at = 'radioPlan.items.' + radioIdx(it);
      const radio = String(it.radio == null ? '' : it.radio).trim();
      const ch = String(it.channel == null ? '' : it.channel).trim();
      return [bgSpan(at + '.radio', 't', escapeHtml(radio)), (/^\d+$/.test(ch) ? 'CH ' : '') + bgSpan(at + '.channel', 't', escapeHtml(ch))].filter(Boolean).join(' \u00B7 ');
    };
    const crCell = it => hasCr ? `<td class="radio-cr">${crHtml(it)}</td>` : '';
    const freqHtml = radioItems.length
      ? `<div class="p-subsection"${bgMk('', 'ed', 's-coord')}>${t('simple.freq')}</div>
         ${cartes ? cartesRadioTable(radioItems) : `<table class="radio-summary">${radioItems.map(it => `
           <tr>
             <th${bgMk('radioPlan.items.' + radioIdx(it) + '.label', 't')}>${escapeHtml(it.label || '—')}</th>${crCell(it)}
             <td><span class="radio-freq"${bgMk('radioPlan.items.' + radioIdx(it) + '.frequency', 't')}>${escapeHtml(it.frequency || '—')}</span><span class="radio-mod"${it.modulation ? bgMk('radioPlan.items.' + radioIdx(it) + '.modulation', 'ed') : ''}>${escapeHtml(it.modulation || '')}</span></td>
           </tr>`).join('')}
         </table>`}`
      : '';
    /* Salle des cartes : « Aérodromes » en tableau, puis la météo dessous, dans la colonne de droite */
    const metarHtml = `<div class="p-subsection"${bgMk('', 'ed', 's-coord')}>${t('simple.weather')}</div>
      <div class="metar-line"${bgMk('sitac.metar', 't')}>${escapeHtml(metar)}</div>`;
    const fieldsHtml = cartes
      ? ((airfields ? `<div class="p-subsection"${bgMk('', 'ed', 's-coord')}>${escapeHtml(t('pg.airfields'))}</div>${renderAirfieldPreviewTable()}` : '') + (metar ? metarHtml : ''))
      : airfields
        ? `<div class="p-subsection"${bgMk('', 'ed', 's-coord')}>${t('simple.airfields')}</div><ul class="p-bullets">${airfields}</ul>`
        : '';
    blocks.push(`<div class="p-2col" style="margin-top:14px;"><div>${freqHtml}</div><div>${fieldsHtml}</div></div>`);
    metarDone = cartes && !!metar;
  }

  if (metar && !metarDone) {
    blocks.push(`<div class="p-subsection"${bgMk('', 'ed', 's-coord')}>${t('simple.weather')}</div>
      <div class="metar-line"${bgMk('sitac.metar', 't')}>${escapeHtml(metar)}</div>`);
  }

  const bannerText = simpleBannerText();
  paginateBlocks(cont => `${pSection(bgMk('', 'ed', 'header'), `${bannerText}${cont ? contLabel() : ''}`, true)}`, blocks)
    .forEach(body => pages.push({ body }));

  // v2.4.0 — page « carte, menaces, cibles » : seulement si l'un des trois est présent
  const mapUrl = (state.sitac && state.sitac.mapImage) || '';
  const th = (state.mission && state.mission.threats) || {};
  const threatCells = THREAT_CATS
    .filter(([k]) => String(th[k] == null ? '' : th[k]).trim())
    .map(([k, key]) => threatCellHtml(key, th[k], k));
  const threatNote = String(th.note == null ? '' : th.note).trim() ? th.note : '';
  const hasThreats = threatCells.length > 0 || !!threatNote;
  const tgList = nonEmptyTargets();
  if (mapUrl || hasThreats || tgList.length) {
    const crowded = hasThreats || tgList.length > 0;
    const tb = [];
    if (mapUrl) tb.push({ tag: 'map', html: imgFrame(t('preview.sitacImgCaption'), mapUrl, crowded ? 'p-map-cap' : 'p-map-full', bgMk('sitac.mapImage', 'ed')) });
    if (hasThreats) {
      tb.push({ tag: 'threats', html: `<div class="p-subsection"${bgMk('', 'ed', 's-situation')}>${t('simple.threats')}</div>` +
        (threatCells.length ? `<div class="menace-grid">${threatCells.join('')}</div>` : '') +
        (threatNote ? `<div class="txt-small p-ml" style="margin-top:6px;font-style:italic;">▲ ${bgSpan('mission.threats.note', 'm', escapeHtml(threatNote))}</div>` : '') });
    }
    if (tgList.length) {
      tb.push({ tag: 'targets', html: `<div class="p-subsection"${bgMk('', 'ed', 's-mission')}>${t('preview.targets')}</div>${targetsTableHtml(tgList)}` });
    }
    // chaque page de la série nomme ce qu'elle porte (CARTE, MENACES, CIBLES), sans « SUITE »
    paginateBlocks((cont, tags) => `${pSection(bgMk('', 'ed', tags.indexOf('threats') >= 0 ? 's-situation' : tags.indexOf('targets') >= 0 ? 's-mission' : 's-situation'), `${tags.map(g => escapeHtml(bgD(t('simple.hdr.' + g)))).join(' · ')}`)}`, tb)
      .forEach(body => pages.push({ body }));
  }

  const photos = (state.photos || []).filter(p => p && (p.img || p.title || p.caption));
  for (let k = 0; k < photos.length; k += 2) {
    pages.push({
      body: `${pSection(bgMk('', 'ed', 's-photos'), `${bgD(t('simple.photosBanner'))}`)}` +
        photos.slice(k, k + 2).map((p, j) => simplePhotoBlock(p, k + j + 1, bgMk('photos.' + (state.photos || []).indexOf(p), 'ed'))).join('')
    });
  }
  chartPages().forEach(pg => pages.push(pg));       // après les photos : une page par chart non vide, la même qu'au format Avancé
  return pages;
}

/* Les pages des charts, une par chart non vide : celles du format Avancé (après les radios) et du Standard (après les photos) */
function chartPages(titre) {
  const pages = [];
  state.charts.forEach((chart, idx) => {
    if (chart.img || chart.name) {
      pages.push({
        body: `
          ${pSection(bgMk('charts.' + idx, 'ed', 'charts'), titre ? titre(idx) : `${bgD(t('preview.chartPage'))} ${idx + 1}`)}
          <div class="p-subsection"${bgMk('charts.' + idx + '.name', 't')}>${escapeHtml(chart.name || t('preview.airportFallback'))}</div>
          ${imgFrame('CHART OPS', chart.img, '', bgMk('charts.' + idx + '.img', 'ed'))}
        `
      });
    }
  });
  return pages;
}

function buildPages() {
  const pages = [];

  // PAGE 1 — COVER
  // le titre de l'opération (section 02 de l'éditeur), rempli, s'imprime seul dans le bandeau, en capitales ; vide : le bandeau « OPÉRATION <code> »
  const coverTitle = String(state.cover.title == null ? '' : state.cover.title).trim();
  const coverBanner = coverTitle
    ? `${pSection(bgMk('cover.title', 't'), `${escapeHtml(bgCartes() ? bgUserCase(coverTitle) : coverTitle.toUpperCase())}`)}`
    : `${pSection(bgMk('', 'ed', 'cover'), `${escapeHtml(bgPre(bgD(t('simple.hdr.operation')), state.meta.operation, 'operation'))}${bgSpan('meta.operation', 't', escapeHtml(bgV(state.meta.operation)))}`)}`;
  const coverDate = formatMissionDate(state.meta.date);
  pages.push({
    body: `${bgArchives() ? bgArCart() : ''}
      ${coverBanner}
      ${imgFrame(t('preview.theaterMap'), state.cover.mapImage, '', bgMk('cover.mapImage', 'ed'))}
      <div class="p-body"${bgMk('cover.narrative', 'm')} style="margin-top:14px;">
        ${(state.cover.narrative || '').split('\n').map(p => p.trim() ? `<p>${escapeHtml(p)}</p>` : '').join('')}
      </div>
      <div class="stamp-classif"${bgMk('meta.classification', 'ed')}>${escapeHtml(t('classif.' + state.meta.classification, state.meta.classification))}</div>
      <div class="stamp-receipt">${t('preview.receivedOn')}<br>${coverDate ? bgSpan('meta.date', 't', escapeHtml(coverDate)) : ''}<br>${bgSpan('wing', 'ed', escapeHtml(wingIsSet() ? (wingConfig.wing.hqStamp || 'HQ · ' + wingConfig.wing.shortName) : 'HQ'))}</div>
    `
  });

  // PAGE 2 — SITAC
  pages.push({
    body: `
      ${pSection(bgMk('', 'ed', 'sitac'), `SITAC · ${bgSpan('sitac.date', 't', escapeHtml(state.sitac.date || '—'))}`)}
      ${imgFrame(t('preview.sitacImgCaption'), state.sitac.mapImage, '', bgMk('sitac.mapImage', 'ed'))}
      <div class="p-subsection"${bgMk('', 'ed', 'sitac')}>${t('preview.sitrepPoints')}</div>
      <ul class="p-bullets">
        ${bgLive(state.sitac.points).map(p => `<li class="p-ml"${bgMk('sitac.points.' + p.i, 'm')}>${escapeHtml(p.v)}</li>`).join('') || '<li class="empty-placeholder">' + t('preview.noPoints') + '</li>'}
      </ul>
      <div class="p-subsection"${bgMk('', 'ed', 'sitac')}>${t('preview.metar')}</div>
      <div class="metar-line"${bgMk('sitac.metar', 't')}>${escapeHtml(state.sitac.metar || t('preview.metarMissing'))}</div>
    `
  });

  // PAGE 3 — MISSION OVERVIEW (with engaged squadrons incl. guests)
  const engagedMap = new Map();
  state.phases.forEach((ph, idx) => {
    const info = getPhaseSquadronInfo(ph);
    if (!info) return;
    const key = `${info.id}|${info.aircraft}|${info.subgroup}`;
    if (!engagedMap.has(key)) engagedMap.set(key, { info, phases: [] });
    engagedMap.get(key).phases.push(idx + 1);
  });
  const engagedList = Array.from(engagedMap.values());

  // v2.4.0 — la page est découpée en blocs (Objectifs · Cibles · Escadrons engagés · Terrains et plan radio · Menaces) :
  // si elle déborde, les blocs qui ne tiennent plus passent sur une page « suite » (paginateBlocks).
  // Quand rien ne déborde, la concaténation redonne exactement le corps de page historique.
  const ovTargets = nonEmptyTargets();
  const ovBlocks = [
    `
      <div class="p-subsection"${bgMk('', 'ed', 'mission')}>${t('preview.objectives')}</div>
      <ul class="p-bullets">
        ${bgLive(state.mission.objectives).map(o => `<li class="p-ml"${bgMk('mission.objectives.' + o.i, 'm')}>${escapeHtml(o.v)}</li>`).join('')}
      </ul>
`,
    ovTargets.length ? `
      <div class="p-subsection"${bgMk('', 'ed', 'mission')}>${t('preview.targets')}</div>
      ${targetsTableHtml(ovTargets)}
` : '',
    `
      ${engagedList.length ? `
        <div class="p-subsection"${bgMk('', 'ed', 'phases')}>${t('preview.squadronsEngaged')}</div>
        <div class="squadron-grid">
          ${engagedList.map(e => {
            const info = e.info;
            // FIX Bug B : <img> sans object-fit (mal rendu par html2canvas, issues #1322,
            // #2425), dans une boîte flex de taille fixe ; pas de background-image (peint
            // à sa taille CSS par html2canvas, flou à l'échelle de l'export PNG : 2 000 px de large, ≈ 2,52).
            const logoHtml = info.logo
              ? `<div class="squadron-logo-sm"><img src="${escapeAttr(info.logo)}" alt="${escapeAttr(info.id)}"></div>`
              : `<div class="squadron-logo-guest">INV.</div>`;
            // If sub-group defined → show it as the primary name (replaces callsign)
            const primaryName = info.subgroup ? info.subgroup : info.callsign;
            return `
              <div class="squadron-cell"${bgMk('phases.' + (e.phases[0] - 1), 'ed')}>
                ${logoHtml}
                <div class="squadron-info">
                  <strong>${escapeHtml(info.id)} · ${escapeHtml(primaryName)}</strong>
                  <div class="squadron-aircraft">${escapeHtml(gameAircraftName(info.aircraft))}</div>
                  <div class="squadron-phases">${e.phases.length > 1 ? t('preview.missionPlural') : t('preview.missionSingular')} ${e.phases.join(', ')}</div>
                </div>
              </div>`;
          }).join('')}
        </div>
      ` : ''}
`,
    `
      <div class="p-2col" style="margin-top:14px;">
        <div>
          <div class="p-subsection"${bgMk('', 'ed', 'mission')}>${t('preview.farpAirports')}</div>
          ${bgCartes() ? renderAirfieldPreviewTable() : bgArchives() ? renderAirfieldPreviewTable(bgArHead(['op.icao', 'op.field', 'op.rwy', 'op.atc'])) : `<ul class="p-bullets">
            ${renderAirfieldPreviewItems()}
          </ul>`}
        </div>
        <div>
          <div class="p-subsection"${bgMk('', 'ed', 'radio')}>${t('preview.radioPlan')}</div>
          ${renderRadioSummary()}
        </div>
      </div>
`,
    `
      <div class="p-subsection"${bgMk('', 'ed', 'mission')}>${t('preview.threatsIdentified')}</div>
      <div class="menace-grid">
        ${THREAT_CATS.map(([k, key]) => threatCellHtml(key, state.mission.threats[k] || '—', k)).join('\n        ')}
      </div>
      ${state.mission.threats.note ? `<div class="txt-small p-ml" style="margin-top:6px;font-style:italic;">▲ ${bgSpan('mission.threats.note', 'm', escapeHtml(state.mission.threats.note))}</div>` : ''}
    `
  ];
  paginateBlocks(cont => `
      ${pSection(bgMk('', 'ed', 'mission'), `${bgD(t('preview.missionOverview'))}${cont ? ' · ' + escapeHtml(bgD(t('simple.hdr.cont'))) : ''}`)}
`, ovBlocks).forEach(body => pages.push({ body }));

  // PAGE ÉQUIPAGE — optionnelle, UN SEUL <table> par paire de groupes pour stabilité
  // Architecture choisie pour éviter le bug Skia/PDF où plusieurs <table> avec backgrounds
  // sur la même page créent des paint layers qui se réordonnent de façon non-déterministe.
  // Un seul <table> = un seul rendering pipeline = comportement déterministe en print.
  if (state.roster && state.roster.groups && state.roster.groups.length > 0) {
    const activeGroups = state.roster.groups.filter(g => g.pilots && g.pilots.some(p => p.name || p.callsign));
    if (activeGroups.length > 0) {
      // Render the colspan="2" cell for one group's header (name + aircraft badge)
      const renderGroupHead = g => {
        if (!g) return '<th colspan="2" class="rmt-empty"></th>';
        const parts = getRosterLabelParts(g.missionKey);
        const info = getMissionGroups().find(x => x.key === g.missionKey);
        return `<th colspan="2" class="rmt-group-head"${bgMk('roster.groups.' + state.roster.groups.indexOf(g), 'ed')}>
          <span class="rmt-group-name">${escapeHtml(parts.label)}</span>
          ${info && info.aircraft ? `<span class="rmt-group-aircraft">${escapeHtml(gameAircraftName(info.aircraft))}</span>` : ''}
        </th>`;
      };

      // Render one mega-table for a pair (or single group on left, empty right)
      // ALWAYS 4 columns to keep consistent layout regardless of group count
      const pm = (g, p, f) => bgMk('roster.groups.' + state.roster.groups.indexOf(g) + '.pilots.' + g.pilots.indexOf(p) + '.' + f, 't');       // le pilote : son rang réel dans son groupe ; la tête de groupe (calculée) reste ed
      const renderPair = (left, right) => {
        const lp = left.pilots.filter(p => p.name || p.callsign);
        const rp = right ? right.pilots.filter(p => p.name || p.callsign) : [];
        const rows = Math.max(lp.length, rp.length);

        const dataRows = [];
        for (let k = 0; k < rows; k++) {
          const a = lp[k];
          const b = rp[k];
          dataRows.push(`<tr>
            <td class="rmt-name"${a ? pm(left, a, 'name') : ''}>${a ? escapeHtml(a.name || '—') : ''}</td>
            <td class="rmt-callsign"${a ? pm(left, a, 'callsign') : ''}>${a ? escapeHtml(a.callsign || '—') : ''}</td>
            <td class="rmt-name rmt-sep"${b ? pm(right, b, 'name') : ''}>${b ? escapeHtml(b.name || '—') : ''}</td>
            <td class="rmt-callsign"${b ? pm(right, b, 'callsign') : ''}>${b ? escapeHtml(b.callsign || '—') : ''}</td>
          </tr>`);
        }

        return `
          <table class="roster-mega">
            <colgroup>
              <col class="rmt-col-name"><col class="rmt-col-cs">
              <col class="rmt-col-name"><col class="rmt-col-cs">
            </colgroup>
            <thead>
              <tr class="rmt-row-group">
                ${renderGroupHead(left)}
                ${renderGroupHead(right)}
              </tr>
              <tr class="rmt-row-cols">
                <th>${t('preview.rosterName')}</th><th>${t('preview.rosterCallsign')}</th>
                <th class="rmt-sep">${t('preview.rosterName')}</th><th>${t('preview.rosterCallsign')}</th>
              </tr>
            </thead>
            <tbody>
              ${dataRows.join('')}
            </tbody>
          </table>
        `;
      };

      // Build all mega-tables (one per pair)
      let body = pSection(bgMk('', 'ed', 'roster'), bgD(t('preview.rosterPage')));
      body += '<div class="roster-tables">';
      for (let i = 0; i < activeGroups.length; i += 2) {
        body += renderPair(activeGroups[i], activeGroups[i + 1]);
      }
      body += '</div>';
      pages.push({ body });
    }
  }

  // PHASES — with squadron logo and sub-group chip
  state.phases.forEach((ph, i) => {
    const tcls = threatClass(ph.threatLevel);
    const info = getPhaseSquadronInfo(ph);

    const phaseRightLogo = (info && info.logo) ? info.logo : wingConfig.wing.logo;
    const phaseRightAlt = (info && info.logo) ? info.id : wingConfig.wing.shortName;

    /* le sous-groupe imprimé vient de la fiche de la mission, ou de celle de l'escadre invitée quand la première est vide : le chemin du champ qui le porte */
    const subMk = (ph, i) => bgMk('phases.' + i + (ph.subgroup ? '.subgroup' : '.guestSquadron.subgroup'), 't');
    let squadronChip = '';
    if (info) {
      // If sub-group is defined, show it instead of the callsign (cleaner, less redundant)
      const nameToShow = info.subgroup ? info.subgroup : info.callsign;
      const subHtml = info.subgroup
        ? `<span class="sq-sub">${escapeHtml(info.subgroup)}</span>` : '';
      // Only show callsign in chip when there IS a subgroup (as context) — but per request,
      // when subgroup defined → replace callsign entirely
      squadronChip = `
        <div class="squadron-chip"${bgMk('phases.' + i + '.squadron', 'ed')}>
          <span class="sq-id">${escapeHtml(info.id)}</span>
          <span class="sq-cs"${info.subgroup ? subMk(ph, i) : ''}>${escapeHtml(nameToShow)}</span>
          <span class="sq-ac">${escapeHtml(gameAircraftName(info.aircraft))}</span>
        </div>`;
    } else {
      /* sans escadre lisible : la puce porte le sous-groupe et l'appareil choisi, comme la ligne du Standard ; sans l'un ni l'autre, pas de puce */
      const bare = phaseBareSubgroup(ph), ac = phaseBareAircraft(ph);
      if (bare || ac) squadronChip = `
        <div class="squadron-chip"${bgMk('phases.' + i + '.squadron', 'ed')}>
          ${bare ? `<span class="sq-cs"${subMk(ph, i)}>${escapeHtml(bare)}</span>` : ''}
          ${ac ? `<span class="sq-ac">${escapeHtml(ac)}</span>` : ''}
        </div>`;
    }

    pages.push({
      rightLogo: phaseRightLogo,
      rightAlt: phaseRightAlt,
      body: `
        ${pSection(bgMk('phases.' + i, 'ed', 'phases'), `${bgD('MISSION')} ${i + 1} · ${bgSpan('phases.' + i + '.title', 't', escapeHtml(bgPhaseTitle(ph)))}`)}

        ${squadronChip}

        <div class="phase-title">
          <span class="phase-num-tag"${bgMk('phases.' + i, 'ed', 'phases')}>M${i + 1}</span>
          <span style="flex:1;"${bgMk('phases.' + i + '.title', 't')}>${escapeHtml(ph.title || '—')}</span>
          <span class="threat-chip ${tcls}"${bgMk('phases.' + i + '.threatLevel', 'ed')}>⚠ ${escapeHtml(t('threatLevel.' + (ph.threatLevel || 'low'), ph.threatLevel || '—'))}</span>
        </div>

        <div class="phase-block">
          <div class="phase-block-label">${t('preview.objective')}</div>
          <div class="p-ml"${bgMk('phases.' + i + '.objective', 'm')}>${escapeHtml(ph.objective || '—')}</div>
        </div>

        <div class="phase-block">
          <div class="phase-block-label">${t('preview.execution')}</div>
          ${(() => {
            const steps = normalizeExecution(ph.execution);
            const nonEmpty = steps.filter(s => s.text);
            if (!nonEmpty.length) return '<div class="empty-placeholder">' + t('preview.noSteps') + '</div>';
            return `<ol class="p-bullets-num">${nonEmpty.map(s => {
              const j = steps.indexOf(s);       // le rang réel de l'étape : une étape vide sautée ne décale pas les suivantes
              const subs = bgLive(s.subtasks);
              const subsHtml = subs.length
                ? `<ul class="p-subtasks">${subs.map(st => `<li${bgMk('phases.' + i + '.execution.' + j + '.subtasks.' + st.i, 't')}>${escapeHtml(st.v)}</li>`).join('')}</ul>`
                : '';
              return `<li>${bgSpan('phases.' + i + '.execution.' + j + '.text', 't', escapeHtml(s.text))}${subsHtml}</li>`;
            }).join('')}</ol>`;
          })()}
        </div>

        <div class="phase-block">
          <div class="phase-block-label">${t('preview.flightPlan')}</div>
          <div style="font-family:var(--f-mono); letter-spacing:1px;"${bgMk('phases.' + i + '.flightPlan', 't')}>${escapeHtml(ph.flightPlan || '—')}</div>
        </div>

        ${ph.notes ? `
          <div class="phase-block">
            <div class="phase-block-label">${t('preview.tacticalNotes')}</div>
            <div class="p-ml"${bgMk('phases.' + i + '.notes', 'm')}>${escapeHtml(ph.notes)}</div>
          </div>` : ''}
      `
    });

    // Dedicated image pages for this phase (2 per page)
    // NOTE: do NOT call normalizePhaseImages here — it replaces ph.images with a new
    // array, breaking the closures captured by event listeners in renderPhaseImages.
    // Normalization is done once on load (loadState / loadJsonFile).
    const phImgs = (ph.images || []).filter(img => img.data);
    const phRightLogo = (info && info.logo) ? info.logo : wingConfig.wing.logo;
    const phRightAlt = (info && info.logo) ? info.id : wingConfig.wing.shortName;
    const phaseLabel = `MISSION ${i + 1}`;
    const imk = (im, f, kind) => bgMk('phases.' + i + '.images.' + ph.images.indexOf(im) + '.' + f, kind);       /* le titre et la légende d'une image : au rang réel de l'image dans sa mission */

    for (let j = 0; j < phImgs.length; j += 2) {
      const img1 = phImgs[j];
      const img2 = phImgs[j + 1];
      const hasTwo = !!img2;
      pages.push({
        rightLogo: phRightLogo,
        rightAlt: phRightAlt,
        body: `
          ${pSection(bgMk('phases.' + i, 'ed', 'phases'), `${escapeHtml(bgD(phaseLabel))} · ${bgSpan('phases.' + i + '.title', 't', escapeHtml(bgPhaseTitle(ph)))} · ${bgD('DOCUMENTS')}`)}
          <div class="p-img-page-grid ${hasTwo ? 'stacked-two' : 'stacked-one'}">
            <div class="p-img-block"${bgMk('phases.' + i + '.images.' + ph.images.indexOf(img1), 'ed')}>
              ${img1.title ? `<div class="p-img-block-title"${imk(img1, 'title', 't')}>${escapeHtml(img1.title)}</div>` : ''}
              <img src="${img1.data}" alt="${escapeAttr(img1.title || 'Image')}">
              ${img1.caption ? `<div class="p-img-block-caption p-ml"${imk(img1, 'caption', 'm')}>${escapeHtml(img1.caption)}</div>` : ''}
            </div>
            ${hasTwo ? `
              <div class="p-img-block"${bgMk('phases.' + i + '.images.' + ph.images.indexOf(img2), 'ed')}>
                ${img2.title ? `<div class="p-img-block-title"${imk(img2, 'title', 't')}>${escapeHtml(img2.title)}</div>` : ''}
                <img src="${img2.data}" alt="${escapeAttr(img2.title || 'Image')}">
                ${img2.caption ? `<div class="p-img-block-caption p-ml"${imk(img2, 'caption', 'm')}>${escapeHtml(img2.caption)}</div>` : ''}
              </div>
            ` : ''}
          </div>
        `
      });
    }
  });

  // ANNEXES — RADIO PLAN grouped by squadron (one page per squadron)
  ensureRadioPlanShape();
  const aircraftPlans = (state.radioPlan.aircraftPlans || []).filter(ap =>
    ap.aircraft && ((ap.radios && ap.radios.length) || ap.image)
  );

  if (aircraftPlans.length > 0) {
    // Helper: find which squadron operates a given aircraft type
    function findSquadronForAircraft(aircraftName) {
      if (!aircraftName) return null;
      const name = aircraftName.toLowerCase();
      return wingConfig.squadrons.find(sq =>
        sq.aircraft.some(a => {
          const al = a.toLowerCase();
          return al.includes(name) || name.includes(al);
        })
      ) || null;
    }

    // --- Priority 1: collect guest squadrons from phases ---
    // Build a map: aircraft (lowercase) → guest info { name, aircraft }
    // Deduplicated by guest name — last one wins per name (shouldn't matter).
    const guestAircraftMap = new Map(); // aircraft.toLowerCase() → { name }
    (state.phases || []).forEach(ph => {
      if (ph.squadron === '__guest__' && ph.guestSquadron && ph.guestSquadron.aircraft) {
        const key = ph.guestSquadron.aircraft.toLowerCase();
        if (!guestAircraftMap.has(key)) {
          guestAircraftMap.set(key, { name: ph.guestSquadron.name || gameAircraftName(ph.guestSquadron.aircraft) });
        }
      }
    });

    // Helper: find if an aircraft name matches a guest squadron
    function findGuestForAircraft(aircraftName) {
      if (!aircraftName || guestAircraftMap.size === 0) return null;
      const name = aircraftName.toLowerCase();
      // Exact match first, then substring (same logic as findSquadronForAircraft)
      for (const [key, guest] of guestAircraftMap) {
        if (key === name || key.includes(name) || name.includes(key)) return guest;
      }
      return null;
    }

    // Group aircraft plans by squadron (preserve order: first appearance)
    const guestGroupMap = new Map(); // guestName → { name, plans[] }
    const sqGroupMap = new Map();    // squadronId → { squadron, plans[] }
    const ungroupedPlans = [];

    aircraftPlans.forEach(ap => {
      // Priority 1 — guest squadron
      const guest = findGuestForAircraft(ap.aircraft);
      if (guest) {
        if (!guestGroupMap.has(guest.name)) guestGroupMap.set(guest.name, { name: guest.name, plans: [] });
        guestGroupMap.get(guest.name).plans.push(ap);
        return;
      }
      // Priority 2 — wing squadron
      const sq = findSquadronForAircraft(ap.aircraft);
      if (sq) {
        if (!sqGroupMap.has(sq.id)) sqGroupMap.set(sq.id, { squadron: sq, plans: [] });
        sqGroupMap.get(sq.id).plans.push(ap);
      } else {
        // Priority 3 — ungrouped
        ungroupedPlans.push(ap);
      }
    });

    // Helper: render one radio annexe page (shared by guest + wing groups)
    function renderRadioAnnexePage(titleLabel, logoSrc, logoAlt, plans) {
      const bodyContent = plans.length === 1
        ? `
          <div class="p-subsection"${bgMk('', 'ed', 'radio')}>${escapeHtml(gameAircraftName(plans[0].aircraft))}</div>
          ${plans[0].image ? imgFrame(gameAircraftName(plans[0].aircraft) + ' — RADIO', plans[0].image) : renderRadioTable(plans[0])}
        `
        : `
          <div class="p-2col">
            ${plans.map(ap => `
              <div>
                <div class="p-subsection"${bgMk('', 'ed', 'radio')}>${escapeHtml(gameAircraftName(ap.aircraft))}</div>
                ${ap.image ? imgFrame(gameAircraftName(ap.aircraft) + ' — RADIO', ap.image) : renderRadioTable(ap)}
              </div>
            `).join('')}
          </div>
        `;
      pages.push({
        rightLogo: logoSrc,
        rightAlt: logoAlt,
        body: `
          ${pSection(bgMk('', 'ed', 'radio'), `${bgD(t('preview.radioAnnexHeader'))} · ${escapeHtml(bgV(titleLabel))}`)}
          ${bodyContent}
        `
      });
    }

    // One page per guest squadron group (Priority 1)
    guestGroupMap.forEach(({ name, plans }) => {
      // No dedicated logo for guests — fall back to wing logo (consistent with other logo-less pages)
      renderRadioAnnexePage(name, wingConfig.wing.logo, name, plans);
    });

    // One page per wing squadron group (Priority 2)
    sqGroupMap.forEach(({ squadron, plans }) => {
      renderRadioAnnexePage(squadron.id, squadron.logo, squadron.id, plans);
    });

    // Ungrouped plans (custom aircraft not matching any squadron) → one extra page
    if (ungroupedPlans.length > 0) {
      for (let i = 0; i < ungroupedPlans.length; i += 2) {
        const ap1 = ungroupedPlans[i];
        const ap2 = ungroupedPlans[i + 1];
        pages.push({
          body: `
            ${pSection(bgMk('', 'ed', 'radio'), `${bgD(t('preview.radioAnnex'))}`)}
            <div class="p-2col">
              <div>
                <div class="p-subsection"${bgMk('', 'ed', 'radio')}>${escapeHtml(gameAircraftName(ap1.aircraft) || t('editor.phases.aircraftSigle'))}</div>
                ${ap1.image ? imgFrame(gameAircraftName(ap1.aircraft) + ' — RADIO', ap1.image) : renderRadioTable(ap1)}
              </div>
              <div>
                ${ap2 ? `
                  <div class="p-subsection"${bgMk('', 'ed', 'radio')}>${escapeHtml(gameAircraftName(ap2.aircraft) || t('editor.phases.aircraftSigle'))}</div>
                  ${ap2.image ? imgFrame(gameAircraftName(ap2.aircraft) + ' — RADIO', ap2.image) : renderRadioTable(ap2)}
                ` : ''}
              </div>
            </div>
          `
        });
      }
    }
  }

  // CHARTS — une page par chart non vide (les mêmes pages au format Standard : chartPages)
  chartPages().forEach(pg => pages.push(pg));

  // ANNEXES — une page par annexe non vide
  state.annexes.forEach((annexe, idx) => {
    if (annexe.img || annexe.title || annexe.caption) {
      pages.push({
        body: `
          ${pSection(bgMk('annexes.' + idx + '.title', 'ed'), `${bgD('ANNEXE')} · ${bgSpan('annexes.' + idx + '.title', 't', escapeHtml(annexe.title ? bgV(annexe.title) : bgD('DOCUMENT ' + (idx + 1))))}`)}
          ${imgFrame('ANNEXE', annexe.img, '', bgMk('annexes.' + idx + '.img', 'ed'))}
          ${annexe.caption ? `<div class="p-annexe-caption p-ml"${bgMk('annexes.' + idx + '.caption', 'm')}>${escapeHtml(annexe.caption)}</div>` : ''}
        `
      });
    }
  });

  return pages;
}

function threatClass(lvl) {
  // Opère sur les clés canoniques (low/moderate/high)
  if (lvl === 'high')     return 't-eleve';
  if (lvl === 'moderate') return 't-modere';
  return 't-faible';
}

/* ============= PAGES « SUITE » (v2.4.0) =============
   Quand le contenu d'une page de mission dépasse la hauteur utile de la page A4 figée, les blocs qui ne
   tiennent plus passent sur une page suivante (même bandeau + « · SUITE »), tant qu'il le faut. Un bloc ne se
   coupe pas ; un bloc plus haut qu'une page reste seul (la détection « Contenu tronqué » le signale).
   La mesure se fait AVANT l'écriture de #preview, dans un conteneur hors de #preview qui a les styles d'une page
   (.page--for-png : mêmes marges que l'export PNG et l'impression, quelle que soit la largeur de l'écran), une fois
   les polices chargées. Une page « tient » quand elle ne déclencherait pas le bandeau « Contenu tronqué ». */
/* Re-rendu de l'aperçu sans toucher au stockage (une mesure qui change n'est pas une saisie). */
let _reflowTimer = null;
function scheduleReflow() {
  if (_reflowTimer) cancelAnimationFrame(_reflowTimer);
  _reflowTimer = requestAnimationFrame(() => { _reflowTimer = null; renderPreview(); });
}

let _fontsOk = false;
let _fontsPromise = null;
function ensureFonts() {
  if (_fontsOk || _fontsPromise) return;
  if (!document.fonts || !document.fonts.ready) { _fontsOk = true; return; }
  const loads = Array.from(document.fonts).map(f => f.load().catch(() => null));
  _fontsPromise = Promise.all(loads)
    .then(() => document.fonts.ready)
    .catch(() => null)
    .then(() => { _fontsOk = true; scheduleReflow(); fitListBoxes(document); });   // la pagination est refaite avec les vraies polices, la hauteur des zones de texte aussi (celle des champs : Roboto Mono)
}

/* Dimensions naturelles des images (lues une fois) : la mesure ne dépend pas du moment où l'image est décodée. */
const _imgDims = new Map();
function noteImgDims(url) {
  if (_imgDims.has(url)) return;
  _imgDims.set(url, null);
  const im = new Image();
  im.onload = () => {
    if (im.naturalWidth > 0 && im.naturalHeight > 0) {
      _imgDims.set(url, { w: im.naturalWidth, h: im.naturalHeight });
      scheduleReflow();   // la pagination est refaite avec les vraies dimensions
    }
  };
  im.src = url;
}
/* Dans le conteneur de mesure, une image n'est jamais une image : c'est un bloc dont la taille est calculée ici,
   de façon synchrone, à partir des dimensions naturelles (_imgDims) et des limites CSS qui s'appliquent à cette
   image à cet endroit (largeur du cadre, max-width, max-height). Rien n'est chargé ni décodé : la hauteur mesurée
   est celle que prendra l'image chargée dans #preview (même règle que « width:auto; max-width; max-height »).
   Dimensions encore inconnues : l'image réelle est mesurée (provisoire) et un re-rendu suit dès qu'elles le sont. */
function withImgPlaceholders(html) {
  return html.replace(/<img src="(data:[^"]+)"[^>]*>/g, (m, url) => {
    const d = _imgDims.get(url);
    if (d === undefined) { noteImgDims(url); return m; }
    if (!d) return m;
    return `<div class="img-ph" data-w="${d.w}" data-h="${d.h}"></div>`;
  });
}
function sizeImgPlaceholders(root) {
  root.querySelectorAll('.img-ph').forEach(ph => {
    const parent = ph.parentNode;
    const probe = document.createElement('img');   // lit les limites CSS qu'aurait l'image à cet endroit
    parent.insertBefore(probe, ph);
    const cs = getComputedStyle(probe);
    const pcs = getComputedStyle(parent);
    const avail = parent.clientWidth - parseFloat(pcs.paddingLeft) - parseFloat(pcs.paddingRight);
    const lim = (v, base) => v === 'none' ? Infinity : v.endsWith('%') ? base * parseFloat(v) / 100 : parseFloat(v);
    const maxW = lim(cs.maxWidth, avail);
    const maxH = cs.maxHeight.endsWith('%') ? Infinity : lim(cs.maxHeight, 0);
    probe.remove();
    const W = parseFloat(ph.dataset.w), H = parseFloat(ph.dataset.h);
    const k = Math.min(1, maxW / W, maxH / H);
    ph.style.cssText = `display:block;margin:0 auto;width:${W * k}px;height:${H * k}px`;
  });
}

let _measureHost = null;
/* Met le corps de page dans le conteneur de mesure (hors de #preview) et rend la page mesurée. */
function layoutForMeasure(body) {
  if (!_measureHost) {
    _measureHost = document.createElement('div');
    _measureHost.id = 'page-measure';
    _measureHost.setAttribute('aria-hidden', 'true');
    _measureHost.style.cssText = 'position:fixed;left:-10000px;top:0;visibility:hidden;pointer-events:none;';
    document.body.appendChild(_measureHost);
  }
  _measureHost.innerHTML = `<article class="page page--for-png">${pageMeta()}${pageHeader({})}<div style="padding-bottom:28px;">${withImgPlaceholders(body)}</div>${pageFooter(1, 1)}</article>`;
  sizeImgPlaceholders(_measureHost);
  return _measureHost.firstElementChild;
}
function pageFits(body) {
  const pg = layoutForMeasure(body);
  const over = pg.scrollHeight - pg.clientHeight;
  _measureHost.innerHTML = '';
  return over <= OVERFLOW_THRESHOLD_PX;
}

/* headFn(cont, tags) → bandeau de la page (cont = vrai pour une page « suite » ; tags = les étiquettes des blocs
   qu'elle porte) ; blocks → blocs en HTML, ou { html, tag } ; tail → fin de page.
   Retourne les corps de page. Rien ne déborde : un seul corps, la concaténation telle quelle. */
function paginateBlocks(headFn, blocks, tail, join) {
  tail = tail || '';
  join = join || (list => list.map(i => i.html).join(''));
  const items = blocks.map(b => typeof b === 'string' ? { html: b } : b);
  const make = (cont, list) => headFn(cont, list.map(i => i.tag)) + join(list) + tail;
  const whole = make(false, items);
  if (pageFits(whole)) return [whole];
  const out = [];
  let cur = [];
  items.forEach(b => {
    if (cur.length === 0) { cur.push(b); return; }
    if (pageFits(make(out.length > 0, cur.concat([b])))) cur.push(b);
    else { out.push(make(out.length > 0, cur)); cur = [b]; }
  });
  if (cur.length) out.push(make(out.length > 0, cur));
  return out;
}

function renderPreview() {
  bgWhenSync();       /* tout changement de la date ou de l'heure passe par l'aperçu */
  bgeBeforeRedraw();       // une saisie sur place ouverte est validée d'abord
  ensureFonts();
  azKeep();       // au téléphone, en plein écran : l'endroit regardé, avant de remplacer les pages
  const pages = (state.meta && state.meta.format === 'simple') ? buildSimplePages() : buildPages();
  const total = pages.length;
  const html = pages.map((p, i) => `
    <article class="page">
      ${pageMeta()}
      ${pageHeader({ rightLogo: p.rightLogo, rightAlt: p.rightAlt })}
      <div style="padding-bottom:28px;">${p.body}</div>
      ${pageFooter(i + 1, total)}
    </article>
  `).join('');
  bgModeApply();
  document.getElementById('preview').innerHTML = html;
  applyPreviewScale();
  bgeRendered();
}

/* Le mode Jour | Nuit (state.meta.mode, 'night' seulement) se porte sur #preview : data-mode="night" en nuit, aucun attribut en jour ; les règles de nuit de la page sont sous #preview[data-mode="night"] et .page[data-mode="night"] (le clone de l'export PNG) */
/* Salle des cartes : deux thèmes. Le mode (state.meta.mode : 'night', 'day' ou rien) rien = le défaut du thème : la nuit sous cartes-nuit, le jour sous les cinq autres. */
const BG_CARTES = ['cartes-nuit', 'cartes-jour'];
function bgCartes() { return BG_CARTES.indexOf(document.body.getAttribute('data-theme')) !== -1; }
const BG_ARCHIVES = ['archives-jour', 'archives-nuit'];
function bgArchives() { return BG_ARCHIVES.indexOf(document.body.getAttribute('data-theme')) !== -1; }
function bgNightDefault() { return /^(cartes|archives)-nuit$/.test(document.body.getAttribute('data-theme')); }
function bgIsNight() {
  const m = state && state.meta && state.meta.mode;
  return m === 'night' || (m !== 'day' && bgNightDefault());
}
function bgModeApply() {
  const pv = document.getElementById('preview');
  if (!pv) return;
  if (bgIsNight()) pv.setAttribute('data-mode', 'night'); else pv.removeAttribute('data-mode');
}
function setMode(mode) {
  if (mode !== 'day' && mode !== 'night') return;
  /* le choix s'écrit seulement quand il diffère du défaut du thème ('day' sous cartes-nuit, 'night' ailleurs) et s'efface sinon */
  const want = mode === 'night', stored = want === bgNightDefault() ? undefined : mode;
  if (state.meta.mode === stored) return;
  bgeBeforeRedraw();         // une saisie sur place ouverte se valide avant le mode
  if (stored === undefined) delete state.meta.mode; else state.meta.mode = stored;
  persistState();
  bgModeApply();
  bgDispSync();
}

/* La page (794 px) se met à l'échelle de la place de l'aperçu, à toutes les largeurs : sous 1 024 px, l'aperçu a la largeur de l'écran ; au-delà, la poignée entre la saisie et l'aperçu (cols_block.py)
   le rétrécit. À l'échelle 1 (la page tient), ni transform ni marge. Ce que l'aperçu fait ne touche jamais l'export : PNG, PDF et impression refont leur page (.page--for-png, @media print : transform: none). */
function applyPreviewScale() {
  const wrap = document.getElementById('preview-wrap');
  const pages = document.querySelectorAll('.page');
  if (!pages.length || !(wrap.clientWidth > 0)) return;      // aperçu caché (onglet, outil masqué par le shell) : la place n'est pas lisible, l'échelle se refait à son retour
  const cs = getComputedStyle(wrap);
  const available = wrap.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
  const pageWidth = 794;
  /* au téléphone en plein écran : le niveau du zoom (apercu_zoom_block.py) ; sinon null, et la règle qui suit vaut :
     en plein écran la page grandit jusqu'à × 1,5 : s = max(0,2 ; min(1,5 ; place / 794)) ; hors plein écran, jamais au-dessus de 1 */
  const az = azScale(available);
  const grow = !az && BG_FULL && available > pageWidth;
  BG_SCALE = az || (grow ? Math.max(0.2, Math.min(BG_FULL_MAX, available / pageWidth)) : Math.min(1, available / pageWidth));
  const fb = document.getElementById('bg-full-btn');
  wrap.classList.toggle('fb-clear', !az && !!fb && parseFloat(cs.paddingLeft) + Math.max(0, (available - pageWidth * BG_SCALE) / 2) < 12 + fb.offsetWidth);      /* le bouton plein écran ne couvre jamais la page */
  if (az || grow) {
    const s = BG_SCALE;
    pages.forEach(p => {
      p.style.transform = `scale(${s})`;
      p.style.transformOrigin = az ? 'top left' : 'top center';      // au zoom, la page part du bord gauche et se fait glisser ; sinon elle grandit des deux côtés de son axe
      p.style.marginBottom = `${30 + p.offsetHeight * (s - 1)}px`;      // la page suivante ne passe pas dessous
    });
  } else if (available >= pageWidth) {
    pages.forEach(p => { p.style.transform = ''; p.style.marginBottom = ''; if (/center/.test(p.style.transformOrigin)) { p.style.removeProperty('transform-origin'); if (!p.getAttribute('style')) p.removeAttribute('style'); } });
  } else {
    const scale = available / pageWidth;
    pages.forEach(p => {
      p.style.transform = `scale(${scale})`;
      p.style.transformOrigin = 'top left';
      // reserve scaled height
      const naturalH = p.offsetHeight;
      p.style.marginBottom = `${30 - (naturalH * (1 - scale))}px`;
    });
  }
  azPlaced();
}

/* ============= LE BRIEFING SUR TOUTE LA FENÊTRE (lot mp-bg-plein-ecran) =============
   Le bouton (hors de #preview, frère de #preview-wrap) cache l'éditeur et la poignée (à partir de 1 024 px) ou la barre d'onglets (sous 1 024 px) : body.bg-full, en CSS ; la barre du haut reste.
   L'état est en mémoire (BG_FULL) : rien n'est écrit (ni bg_cols_v1, ni rien d'autre) ; un rechargement revient à l'éditeur ; un autre outil puis le retour gardent l'état (la page du BG reste en vie sous le shell). */
const BG_FULL_MAX = 1.5;
const BG_FULL_ICON = {
  on: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M2 7V2h5M11 2h5v5M16 11v5h-5M7 16H2v-5"/></svg>',
  off: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M7 2v5H2M16 7h-5V2M11 16v-5h5M2 11h5v5"/></svg>'
};
let BG_FULL = false, BG_SCALE = 1;
function bgFullSync() {
  const b = document.getElementById('bg-full-btn');
  if (!b) return;
  const lbl = t(BG_FULL ? 'ui.fullOff' : 'ui.full');
  if (b.getAttribute('aria-pressed') !== String(BG_FULL) || !b.firstChild) b.innerHTML = BG_FULL_ICON[BG_FULL ? 'off' : 'on'];
  b.setAttribute('aria-pressed', BG_FULL ? 'true' : 'false');
  b.title = lbl;
  b.setAttribute('aria-label', lbl);
}
function bgFullSet(on) {
  on = !!on;
  if (on === BG_FULL) return;
  bgeBeforeRedraw();       // une saisie ouverte se valide d'abord
  bgeRendered();           // la marque et le survol s'effacent
  const w = document.getElementById('preview-wrap'), s0 = BG_SCALE, top = w.scrollTop;
  BG_FULL = on;
  document.body.classList.toggle('bg-full', on);
  bgFullSync();
  applyPreviewScale();
  bgvPut();
  if (!azOn() && BG_SCALE !== s0 && s0 > 0) w.scrollTop = top * BG_SCALE / s0;       // l'aperçu garde la même partie de la page en vue (au zoom du téléphone, apercu_zoom_block.py la place)
}
/* L'aperçu redessiné pendant que l'outil est caché n'a pas d'échelle (la place ne se lit pas) : elle se repose quand la zone retrouve une taille, à toutes les largeurs */
function bgPreviewSizeWatch() {
  if (!window.ResizeObserver) return;
  let had = true;
  new ResizeObserver(es => {
    const r = es[es.length - 1].contentRect, has = r.width > 0 && r.height > 0;
    if (has && !had) { applyPreviewScale(); bgvPut(); }
    had = has;
  }).observe(document.getElementById('preview-wrap'));
}
function bgFullBind() {
  document.getElementById('bg-full-btn').addEventListener('click', () => bgFullSet(!BG_FULL));
  azInit({ wrap: document.getElementById('preview-wrap'), pages: '.page', pageW: 794, open: 0.8, full: () => BG_FULL, apply: applyPreviewScale, moved: bgeMarkPut,
    exit: () => bgFullSet(false), exitKey: 'ui.fullOff', icon: BG_FULL_ICON.off, btn: document.getElementById('bg-full-btn') });
  bgPreviewSizeWatch();
  /* Échap rend l'éditeur quand rien d'autre ne prend la touche : un menu, une liste au thème, une fenêtre gardent la leur */
  document.addEventListener('keydown', ev => {
    if (ev.key !== 'Escape' || ev.defaultPrevented || !BG_FULL || BGE.ed || MN.cur || TBM.cur || uiModalsOpen().length) return;
    ev.preventDefault();
    bgFullSet(false);
  });
  /* en onglets le plein écran n'a que l'aperçu : la barre d'onglets est cachée */
  window.matchMedia('(max-width: 1023.98px)').addEventListener('change', e => { if (BG_FULL && e.matches && document.body.dataset.activeTab !== 'preview') setActiveTab('preview'); });
  bgFullSync();
}

/* ============= LA SAISIE SUR LE BRIEFING (lot mp-bg-saisie) =============
   Recopié et adapté de la saisie sur place du Datacard Generator (dge*) : même mécanique, préfixe bge. Le lien entre un endroit cliqué et son champ n'est pas calculé ici : le rendu des pages l'a posé (bgMk : data-bgp le chemin dans state,
   data-bgk t | m | ed, data-bgz la section de l'éditeur) ; #preview ne porte rien d'autre. Le contour et le ✎ du survol, les champs de saisie, l'infobulle et le bouton du téléphone sont posés dans #preview-wrap, hors des .page, puis retirés ;
   l'export PNG, le PDF, l'impression et le kneeboard refont leurs pages depuis l'état et n'en portent jamais.
   Côte à côte (hors onglets), à la souris ou au pavé tactile (uiFinePointer) : un clic sur un texte court (t) ou long (m) l'ouvre sur place, à sa place, à la police et à l'échelle de la page ; la valeur s'écrit dans state (setByPath), l'éditeur se redessine et l'aperçu se refait (schedulePreview) ;
   rien ne se redessine pendant la saisie. Une case ed (image, tableau, date, valeur calculée, choix) ouvre l'éditeur sur sa section, le plein écran quitté d'abord.
   Côte à côte au doigt (sans pointeur précis qui survole) : toucher un texte ouvre l'éditeur sur le champ de même chemin (bgeGo), comme une case ed ; rien ne s'écrit dans l'aperçu.
   En onglets (< 1 024 px) : toucher une case marque son bloc et fait paraître « ✎ Modifier <bloc> » ; rien ne s'écrit sur place. */
const BGE = { hov: null, hovEl: null, mp: null, raf: 0, ed: null, mark: null, flash: null, flashBox: null, pend: null, skip: 0, tap: null, after: null };
const BGE_TABS = window.matchMedia('(max-width: 1023.98px)');
/* Le bloc qu'entoure la saisie (le cadre ambre) ou que marque le téléphone : le plus proche de ces contenants */
const BGE_BLOCK = '.op-cart, .op-doc, .op-para, .op-sub, .op-note, .phase-block, .p-body, ul.p-bullets, .menace-cell, .phase-title, .p-section, .metar-line, .squadron-cell, .squadron-chip, .p-imgframe, .roster-mega, .p-targets, .radio-summary, .p-flights, .p-photo, .p-img-block, .radio-block, .doc-meta, .p-sub, .p-footer, .p-classif, .txt-small, .p-annexe-caption, .stamp-classif, .stamp-receipt, .p-dmeta, table.p-airfields, .p-foot1, .p-subsection[data-bgp]';       /* .p-subsection[data-bgp] : le nom d'une chart (les autres titres de bloc n'ont pas de chemin) */
function bgeWrap() { return document.getElementById('preview-wrap'); }
/* Le rectangle d'un élément dans la zone défilante de l'aperçu (px de l'écran, défilement compris) */
function bgeRect(el) {
  const w = bgeWrap(), wr = w.getBoundingClientRect(), r = el.getBoundingClientRect();
  return { x: r.left - wr.left - w.clientLeft + w.scrollLeft, y: r.top - wr.top - w.clientTop + w.scrollTop, w: r.width, h: r.height };
}
function bgePut(el, x, y, w, h) {
  el.style.left = x + 'px'; el.style.top = y + 'px';
  if (w != null) el.style.width = w + 'px';
  if (h != null) el.style.height = h + 'px';
}
/* L'échelle d'une page à l'écran (le transform du BG, lu sur la page) */
function bgeScaleOf(el) { if (el.closest('.bgv')) return 1; const p = el.closest('.page'); return p && p.offsetWidth > 0 ? p.getBoundingClientRect().width / p.offsetWidth : 1; }
/* La case marquée sous un élément de l'aperçu ; null ailleurs (les calques sont hors de #preview) */
function bgeMarked(el) {
  if (!el || !el.closest) return null;
  const a = el.closest('[data-bgk]');
  return a && document.getElementById('preview').contains(a) ? a : null;
}
/* La case d'un point de l'aperçu, côte à côte : celle qu'il touche si elle s'écrit sur place ; sinon la valeur sur place la plus proche (dx + 3 dy, la règle du Datacard Generator) dans la ligne, puis dans le bloc.
   Une image, et une case ed qui ne contient aucune valeur sur place (titre de section, choix, valeur calculée), restent à l'éditeur ; hors d'un bloc, rien */
const BGE_ZONE = 'li, tr, table, .p-title, ' + BGE_BLOCK;       /* la ligne, puis les blocs (ceux du cadre ambre) */
const BGE_HERE = '[data-bgk="t"], [data-bgk="m"]';
function bgeNear(el, pt) {
  const prev = document.getElementById('preview'), own = bgeMarked(el);
  if (!el || !el.closest || !prev.contains(el)) return null;
  if (el.matches('img, .p-imgframe') || (own && (own.dataset.bgk !== 'ed' || !own.querySelector(BGE_HERE)))) return own;       /* une image, même dans un bloc à légende, reste à l'éditeur */
  for (let z = el.closest(BGE_ZONE); z && prev.contains(z); z = z.parentElement && z.parentElement.closest(BGE_ZONE)) {
    let best = null, bd = 0;
    z.querySelectorAll(BGE_HERE).forEach(a => {
      const r = a.getBoundingClientRect(), d = Math.max(r.left - pt.x, pt.x - r.right, 0) + 3 * Math.max(r.top - pt.y, pt.y - r.bottom, 0);
      if (!best || d < bd) { best = a; bd = d; }
    });
    if (best) return best;
  }
  return own;
}

/* ----- les valeurs vides : une page n'imprime pas une valeur vide, sa case n'existe pas ; une étiquette « + Opération » la propose, posée dans #preview-wrap, hors des pages : ni l'aperçu ni un export ne change -----
   [chemin, libellé, texte long ?] ; un chemin vide : la section de l'éditeur (↗). En tête : sous l'en-tête de la première page ; le reste, au format Standard : après le dernier bloc */
function bgvEmpty() {
  const m = state.meta, no = v => !String(v == null ? '' : v).trim(), none = a => !(a || []).some(v => !no(v)), head = [], body = [];
  [['operation', 'editor.meta.operation'], ['mission', 'editor.meta.missionCode'], ['date', 'editor.meta.date'], ['time', 'editor.meta.time'], ['docRef', 'bg.vide.ref']].forEach(x => { if (no(m[x[0]])) head.push(['meta.' + x[0], t(x[1]), false]); });
  if (m.format === 'simple') {
    if (none(state.sitac.points)) body.push(['sitac.points.0', t('simple.situation'), true]);
    if (none(state.mission.objectives)) body.push(['mission.objectives.0', t('bg.vide.objective'), true]);
    if (no(state.sitac.metar)) body.push(['sitac.metar', t('preview.metar'), true]);
    if (!(state.radioPlan.items || []).some(i => !no(i.frequency))) body.push(['', t('simple.freq'), false]);
    if (!(state.mission.farp || []).some(a => !no(a.name))) body.push(['', t('simple.airfields'), false]);
  }
  return [head, body];
}
function bgvPut() {
  if (BGE.ed && BGE.ed.a.closest('.bgv')) return;       /* une étiquette ouverte est l'ancre de sa saisie */
  document.querySelectorAll('.bgv').forEach(e => e.remove());
  const pages = document.querySelectorAll('#preview .page');
  if (!pages.length || BGE_TABS.matches || !uiFinePointer() || !(bgeWrap().clientWidth > 0)) return;
  const row = (list, box, top, side, high) => {       /* box : la largeur où la rangée se centre ; side : son bord ; high : la hauteur d'une étiquette, quand la place manque */
    if (!list.length) return;
    const d = document.createElement('div');
    d.className = 'bgv' + (bgIsNight() ? ' night' : '');
    list.forEach(x => {
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = x[0] ? '+ ' + x[1] : x[1] + ' ↗';
      b.dataset.bgv = x[0] || x[1];
      b.dataset.bgz = x[0] ? bgSec(x[0]) : 's-coord';
      if (x[0]) { b.dataset.bgp = x[0]; b.dataset.bgk = x[2] ? 'm' : 't'; b.setAttribute('aria-label', x[1]); }
      if (high) b.style.minHeight = high + 'px';
      d.appendChild(b);
    });
    bgeWrap().appendChild(d);
    if (side) d.style.justifyContent = side;
    bgePut(d, box.x, 0, box.w);
    d.style.top = top(d.offsetHeight, d) + 'px';
  };
  const inner = page => bgeContent(page);       /* la largeur du texte de la page */
  const v = bgvEmpty(), h = pages[0].querySelector('.p-header'), cart = pages[0].querySelector('.op-cart'), hr = h && bgeRect(h);
  if (h && cart) {       /* Archives : chaque étiquette dans sa case du cartouche, sous le nom de la case (la page réduite : l'étiquette l'est en hauteur) ; la référence à droite du titre */
    ['operation', 'mission', 'date', 'time'].forEach((k, i) => {
      const c = cart.children[i], r = c && bgeRect(c), n = c && bgeText(c.firstElementChild);
      if (r) row(v[0].filter(x => x[0] === 'meta.' + k), { x: r.x + 4, w: r.w - 8 }, hh => r.y + r.h - hh - 1, 'flex-start', Math.min(26, Math.floor(r.y + r.h - n.y - n.h - 1)));
    });
    row(v[0].filter(x => x[0] === 'meta.docRef'), inner(pages[0]), hh => hr.y + hr.h - hh - 8, 'flex-end');
  } else if (h) {       /* à cheval sur le bas de l'en-tête (Salle des cartes : dedans) ; la page réduite, l'étiquette ne l'est pas : elle descend sous un texte de l'en-tête, remonte au-dessus du premier texte du corps et, la place manquant, perd de la hauteur */
    const texts = el => {
      const out = [], it = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      for (let n = it.nextNode(); n; n = it.nextNode()) if (n.textContent.trim()) out.push(bgeText(n.parentElement));
      return out;
    };
    const head = texts(h), body = texts(h.nextElementSibling), end = body.length ? body[0].y : Infinity;
    const low = head.reduce((y, r) => Math.max(y, r.y + r.h), hr.y), pr = bgeRect(pages[0]);
    row(v[0], { x: pr.x + 8, w: pr.w - 16 }, (hh, d) => {
      const bs = Array.prototype.map.call(d.children, bgeRect);
      let y = hr.y + hr.h - (bgCartes() ? hh + 6 : 4);
      head.forEach(r => { if (r.y + r.h > y && bs.some(x => x.x < r.x + r.w && x.x + x.w > r.x)) y = r.y + r.h + 1; });
      return Math.min(y, end - hh - 1);
    }, '', Math.max(14, Math.min(26, Math.floor(end - low - 2))));
  }
  /* les pages du texte précèdent la première page qui porte un bandeau autre que celui de l'en-tête (Salle des cartes n'a pas ce dernier, Archives aucun) */
  const all = Array.prototype.slice.call(pages), after = all.findIndex(p => p.querySelector('.p-section:not([data-bgz="header"])'));
  const page = all[(after > 0 ? after : all.length) - 1], foot = page.querySelector('.p-footer');
  row(v[1], inner(page), hh => {
    let low = 0;
    page.querySelectorAll('.p-section, .p-subsection, .op-cart, .op-para, .op-sub, .op-note, li, tr, .metar-line, .p-imgframe').forEach(e => { const r = bgeRect(e); low = Math.max(low, r.y + r.h); });
    const pr = bgeRect(page), end = foot ? bgeRect(foot).y : pr.y + pr.h - 40;
    return low + 14 + hh <= end ? low + 14 : pr.y + pr.h + 2;       /* une page pleine : juste sous elle, jamais sur un texte */
  });
}
function bgvOpen(key) {
  const b = Array.prototype.filter.call(document.querySelectorAll('.bgv button'), x => x.dataset.bgv === key)[0];
  if (!b) return;
  if (b.dataset.bgp) bgeEdit(b); else bgeGo(b);
}
function bgeBlock(a) { const z = a.closest(BGE_BLOCK); return z && document.getElementById('preview').contains(z) ? z : a; }
/* Le premier ancêtre qui n'est pas en ligne : sa largeur est celle d'un texte long */
function bgeBoxEl(a) { let e = a; while (e && e.parentElement && getComputedStyle(e).display === 'inline') e = e.parentElement; return e; }
/* La place d'un élément de bloc : sa boîte de contenu (sans le rembourrage : la puce d'une liste n'est pas recouverte) ; en ligne : son rectangle */
function bgeContent(e) {
  const r = bgeRect(e), cs = getComputedStyle(e);
  if (cs.display === 'inline') return r;
  const s = bgeScaleOf(e), px = k => (parseFloat(cs[k]) || 0) * s;
  const l = px('paddingLeft') + px('borderLeftWidth'), tp = px('paddingTop') + px('borderTopWidth'), rt = px('paddingRight') + px('borderRightWidth'), bt = px('paddingBottom') + px('borderBottomWidth');
  return { x: r.x + l, y: r.y + tp, w: Math.max(0, r.w - l - rt), h: Math.max(0, r.h - tp - bt) };
}
/* La place du texte d'une valeur : l'union de ses lignes (sans le rembourrage ni les ornements) ; sans texte : sa place */
function bgeText(a) {
  const rg = document.createRange();
  rg.selectNodeContents(a);
  const r = rg.getBoundingClientRect();
  if (!(r.width > 0 && r.height > 0)) return bgeContent(a);
  const w = bgeWrap(), wr = w.getBoundingClientRect();
  return { x: r.left - wr.left - w.clientLeft + w.scrollLeft, y: r.top - wr.top - w.clientTop + w.scrollTop, w: r.width, h: r.height };
}
function bgeBoxAt(r, on, pad) {
  const b = document.createElement('div');
  b.className = 'bge-box' + (on ? ' on' : '') + (bgIsNight() ? ' night' : '');
  b.setAttribute('aria-hidden', 'true');
  bgePut(b, r.x - pad, r.y - pad, r.w + 2 * pad, r.h + 2 * pad);
  bgeWrap().appendChild(b);
  return b;
}
function bgeTipAt(text, r) {
  const tip = document.createElement('div');
  tip.className = 'bge-tip' + (bgIsNight() ? ' night' : '');
  tip.setAttribute('aria-hidden', 'true');
  tip.textContent = text;
  bgeWrap().appendChild(tip);
  bgePut(tip, 0, r.y + r.h + 4);
  tip.style.left = Math.max(4, r.x + r.w - tip.offsetWidth) + 'px';
  return tip;
}
function bgeRemove(list) { (list || []).forEach(x => { if (x && x.parentNode) x.parentNode.removeChild(x); }); }

/* ----- la cible : où la valeur s'écrit, et comment la retrouver ----- */
/* Le chemin d'une case dans state, retenu par les objets qu'il traverse : la mission, l'étape, la ligne d'un tableau (cible, terrain, item, pilote, radio, canal, image, chart, annexe, photo), dont le rang change si une ligne est retirée ou déplacée ;
   une liste de chaînes dit son tableau, son index et sa valeur d'origine ; null : une valeur qui ne s'écrit pas (ni chaîne ni, pour le numéro d'un canal libre, nombre). num : le numéro d'un canal libre, un nombre dans l'état */
const BGE_NUM = /^radioPlan\.aircraftPlans\.\d+\.radios\.\d+\.channels\.\d+\.channel$/;
function bgeResolve(path) {
  if (!path) return null;
  const seg = String(path).split('.'), key = seg.pop(), hops = [];
  let cur = state, ph = null;
  for (let i = 0; i < seg.length; i++) {
    const nx = cur[seg[i]];
    if (nx == null || typeof nx !== 'object') return null;
    hops.push({ key: seg[i], obj: nx });
    if (cur === state.phases) ph = nx;       /* une case d'une mission */
    cur = nx;
  }
  const v = cur[key], num = BGE_NUM.test(path);
  if (v != null && typeof v !== 'string' && !(num && typeof v === 'number')) return null;
  return { ph: ph, hops: hops, key: key, arr: Array.isArray(cur) ? cur : null, orig: v == null ? '' : String(v), num: num };
}
/* La cible d'aujourd'hui, au moment de valider : null si l'état a été remplacé (fichier ouvert, exemple, Effacer), si la mission, l'étape ou la ligne a disparu (chaque objet retenu est cherché dans son tableau d'aujourd'hui : un rang changé suit l'objet),
   si le tableau des chaînes n'est plus le même, ou si la valeur d'origine a changé ailleurs ; path : le chemin à ses rangs d'aujourd'hui ; idx : le rang de la mission */
function bgeCurrent(ed) {
  if (ed.st !== state) return null;
  let cur = state, idx = -1;
  const seg = [];
  for (let i = 0; i < ed.hops.length; i++) {
    const h = ed.hops[i];
    if (Array.isArray(cur)) {
      const j = cur.indexOf(h.obj);
      if (j < 0) return null;
      if (cur === state.phases) idx = j;
      seg.push(String(j));
      cur = h.obj;
    } else {
      const c = cur[h.key];
      if (c == null || typeof c !== 'object') return null;
      seg.push(h.key);
      cur = c;
    }
  }
  if (ed.arr && cur !== ed.arr) return null;
  const v = cur[ed.key];
  if ((v == null ? '' : String(v)) !== ed.orig) return null;
  return { par: cur, key: ed.key, idx: idx, path: seg.concat(ed.key).join('.') };
}
/* Les valeurs t voisines de la même case composée (le sous-titre : opération, mission) : Tab passe de l'une à l'autre */
/* Une ligne de tableau : ses valeurs sur place sont une case composée (cible, terrain, item du plan radio, pilote, canal libre, vol du brief rapide) : même chemin sauf le dernier segment, dans l'ordre de la page ; jamais d'une ligne à l'autre,
   ni d'un groupe de l'équipage à l'autre (les deux groupes d'un même <tr> ont des chemins différents), ni d'un texte court à un texte long */
const BGE_ROW = /^((?:mission\.targets|mission\.farp|radioPlan\.items|radioPlan\.aircraftPlans\.\d+\.radios\.\d+\.channels|roster\.groups\.\d+\.pilots)\.\d+|phases\.\d+)\.([A-Za-z]+)$/;
function bgeCell(a) {
  const p = a.parentElement;
  if (!p || a.dataset.bgk !== 't' || a.tagName === 'LI' || a.closest('.bgv')) return [];       /* un point, une étape, une sous-tâche : chacun sa ligne */
  const rm = BGE_ROW.exec(a.dataset.bgp || ''), flight = !!a.closest('.p-flights');
  if (rm && (flight || rm[1].indexOf('phases.') !== 0)) {       /* phases.k : seulement la ligne du tableau des vols (ailleurs, ce sont les cases d'une mission, chacune sa ligne) */
    const pre = rm[1] + '.', row = Array.prototype.filter.call(document.querySelectorAll('#preview [data-bgk="t"][data-bgp^="' + pre + '"]'), x => /^[A-Za-z]+$/.test(x.dataset.bgp.slice(pre.length)) && (!flight === !x.closest('.p-flights')));
    return row.length > 1 ? row : [];
  }
  const sib = Array.prototype.filter.call(p.children, x => x.dataset && x.dataset.bgk === 't' && x.dataset.bgp);
  return sib.length > 1 ? sib : [];
}
/* Une case qui survit au redessin : son chemin et son rang parmi les cases de même chemin (la ligne DOC et le pied sont sur chaque page) */
function bgeRef(a) {
  const all = Array.prototype.slice.call(document.querySelectorAll('#preview [data-bgp="' + a.dataset.bgp + '"]'));
  return { path: a.dataset.bgp, ord: Math.max(0, all.indexOf(a)), page: Array.prototype.indexOf.call(document.querySelectorAll('#preview .page'), a.closest('.page')) };
}
function bgeFind(ref) {
  const all = document.querySelectorAll('#preview [data-bgp="' + ref.path + '"]');
  return all[ref.ord] || all[0] || null;
}

/* ----- l'éditeur suit ----- */
function bgeFocusable(el) {
  if (!el) return null;
  if (el.tagName === 'SELECT') { const b = el.previousElementSibling; if (b && b.classList && b.classList.contains('tbm-trigger')) return b; if (!el.getClientRects().length) return null; }       /* une liste au thème est cachée : son bouton, qui la précède */
  return el;
}
/* La case de l'éditeur d'un chemin, dans la section sec : un champ lié (data-bind), la ligne d'une liste, un champ de la mission montrée ; null : pas de case (la section seule) */
function bgeField(path, sec) {
  const d = document.querySelector('#editor > details.ed-section[data-section="' + sec + '"]');
  if (!d || !path) return null;
  let m, x, el = d.querySelector('[data-bgf="' + path + '"]');       /* une valeur de tableau : son champ porte son chemin (data-bgf) */
  if (el) return bgeFocusable(el);
  if ((m = /^phases\.(\d+)\.(.+)$/.exec(path))) {
    if (+m[1] !== currentPhaseIdx) return null;
    const r = m[2];
    if (/^(title|objective|flightPlan|threatLevel|notes|subgroup|squadron|aircraft)$/.test(r)) el = d.querySelector('#pf-' + r);
    else if (r === 'guestSquadron.subgroup') el = d.querySelector('#pf-guest-sub');
    else if ((x = /^execution\.(\d+)\.text$/.exec(r))) { const wr = d.querySelectorAll('#phase-exec-list > div')[+x[1]]; el = wr && wr.querySelector('.ed-list-item input'); }
    else if ((x = /^execution\.(\d+)\.subtasks\.(\d+)$/.exec(r))) { const wr = d.querySelectorAll('#phase-exec-list > div')[+x[1]], rows = wr && wr.querySelectorAll('.ed-subtask-row input'); el = rows && rows[+x[2]]; }
  } else if ((m = /^(.+)\.(\d+)$/.exec(path)) && d.querySelector('[data-list="' + m[1] + '"]')) {
    const row = d.querySelector('[data-list="' + m[1] + '"]').children[+m[2]];
    el = row && row.querySelector('textarea');
  } else el = d.querySelector('[data-bind="' + path + '"]');
  return bgeFocusable(el);
}
/* La section s'ouvre, défile jusqu'à l'élément (ou à elle-même), qui porte un liseré ambre 1,6 s ; focus : il reçoit le focus */
function bgeFollow(sec, el, focus) {
  const d = document.querySelector('#editor > details.ed-section[data-section="' + sec + '"]');
  if (d && !d.open) d.open = true;
  const ed = document.getElementById('editor'), tgt = el || d;
  if (!tgt) return null;
  const er = ed.getBoundingClientRect(), r = tgt.getBoundingClientRect();
  if (ed.scrollHeight > ed.clientHeight + 1) { if (r.top < er.top + 8 || r.bottom > er.bottom - 8) ed.scrollTop += r.top - er.top - Math.max(16, (er.height - r.height) / 3); }
  else if (tgt.scrollIntoView) tgt.scrollIntoView({ block: 'nearest' });
  if (BGE.flash) { BGE.flash.el.classList.remove('bge-flash'); clearTimeout(BGE.flash.timer); }
  tgt.classList.add('bge-flash');
  BGE.flash = { el: tgt, timer: setTimeout(() => { tgt.classList.remove('bge-flash'); BGE.flash = null; }, 1600) };
  if (focus && el) {
    try { el.focus({ preventScroll: true }); } catch (e) { /* ignore */ }
    /* une liste au thème se pose un instant plus tard : le focus passe à son bouton */
    if (el.tagName === 'SELECT') requestAnimationFrame(() => requestAnimationFrame(() => { const b = bgeFocusable(el); if (b && b !== el && document.activeElement !== b) { try { b.focus({ preventScroll: true }); } catch (e) { /* ignore */ } } }));
  }
  return tgt;
}
/* Une case ed : le plein écran se quitte d'abord, puis la section s'ouvre (l'onglet qui la porte, en onglets), la mission de la case passe à l'éditeur, et le champ de même chemin prend le focus s'il existe (sinon la section est entourée) */
function bgeGo(a) {
  bgeUnmark();
  bgeClose(true);
  bgFullSet(false);
  const sec = a.dataset.bgz, path = a.dataset.bgp || '', m = /^phases\.(\d+)(\.|$)/.exec(path);
  if (m && state.phases[+m[1]] && currentPhaseIdx !== +m[1]) { currentPhaseIdx = +m[1]; renderPhaseEditor(); }
  if (BGE_TABS.matches) { const tab = BG_TABS[bgFmt()].filter(x => x[1].indexOf(sec) >= 0)[0]; if (tab) setActiveTab(tab[0]); }
  const sd = document.querySelector('#editor > details.ed-section[data-section="' + sec + '"]');
  if (sd && !sd.open) sd.open = true;
  bgeFollow(sec, bgeField(path, sec), true);
}

/* ----- le survol (côte à côte, à la souris) ----- */
function bgeHoverBox(a) {
  const k = a.dataset.bgk, r = bgeContent(a), out = [bgeBoxAt(r, false, 2)];
  if (k === 'ed') out.push(bgeTipAt(t('bg.edit.ed'), r));
  else { const p = document.createElement('span'); p.className = 'bge-pen'; p.textContent = '✎'; out[0].appendChild(p); }
  return out;
}
function bgeHoverAt() {
  BGE.raf = 0;
  const p = BGE.mp;
  if (!p || BGE.ed || BGE_TABS.matches || !uiFinePointer()) return;
  const a = bgeNear(document.elementFromPoint(p.x, p.y), p);
  if (BGE.hovEl === a) return;
  bgeRemove(BGE.hov);
  BGE.hov = null; BGE.hovEl = a;
  if (a) BGE.hov = bgeHoverBox(a);
}
function onBgeMove(e) {
  if (BGE_TABS.matches || !uiFinePointer() || (e.pointerType && e.pointerType !== 'mouse') || BGE.ed) return;
  if (BGE.mp && BGE.mp.x === e.clientX && BGE.mp.y === e.clientY) return;       /* le calcul ne se refait que si le point a bougé, au plus une fois par image */
  BGE.mp = { x: e.clientX, y: e.clientY };
  if (!BGE.raf) BGE.raf = requestAnimationFrame(bgeHoverAt);
}
function bgeUnhover() {
  bgeRemove(BGE.hov);
  BGE.hov = null; BGE.hovEl = null; BGE.mp = null;
  if (BGE.raf) { cancelAnimationFrame(BGE.raf); BGE.raf = 0; }
}

/* ----- la saisie sur place ----- */
function bgeEdit(a, selectAll) {
  const path = a.dataset.bgp;
  const pm = /^phases\.(\d+)\./.exec(path || '');
  if (pm && state.phases[+pm[1]] && currentPhaseIdx !== +pm[1]) { currentPhaseIdx = +pm[1]; renderPhaseEditor(); }       /* une case d'une mission : l'éditeur passe à cette mission (avant de retenir l'étape : l'éditeur recrée les étapes à chaque dessin) */
  const res = path ? bgeResolve(path) : null;
  if (!res) { bgeGo(a); return; }       /* une valeur qui ne s'écrit pas : l'éditeur */
  bgeUnhover();
  const multi = a.dataset.bgk === 'm' || /[\r\n]/.test(res.orig), cs = getComputedStyle(a), s = bgeScaleOf(a), zone = bgeBlock(a), cell = bgeCell(a), ref = bgeRef(a);
  const box = document.createElement('div');
  box.className = 'bge-ed' + (bgIsNight() ? ' night' : '');
  const input = document.createElement(multi ? 'textarea' : 'input');
  if (!multi) input.type = 'text';
  input.value = res.orig;
  input.setAttribute('autocomplete', 'off');
  input.setAttribute('spellcheck', 'false');
  const sec = a.dataset.bgz, fld = bgeField(path, sec), lab = fld && fld.closest && fld.closest('.ed-field') && fld.closest('.ed-field').querySelector('label');
  input.setAttribute('aria-label', lab ? lab.textContent.trim() : (fld && (fld.getAttribute('aria-label') || fld.getAttribute('placeholder'))) || a.getAttribute('aria-label') || path);
  box.appendChild(input);
  const frame = bgeBoxAt(bgeRect(zone), true, 3), tipKey = multi ? 'bg.edit.tipm' : cell.length ? 'bg.edit.tipc' : 'bg.edit.tip', tip = bgeTipAt(t(tipKey), bgeRect(zone));
  bgeWrap().appendChild(box);
  BGE.ed = { a: a, path: path, kind: a.dataset.bgk, sec: sec, st: state, ph: res.ph, hops: res.hops, key: res.key, arr: res.arr, num: res.num, orig: res.orig, dirty: false, input: input, box: box, frame: frame, tip: tip, zone: zone, multi: multi, cell: cell, ref: ref, w: window.innerWidth,
             align: cs.textAlign, font: { style: cs.fontStyle, weight: cs.fontWeight, size: parseFloat(cs.fontSize), lh: parseFloat(cs.lineHeight), ls: cs.letterSpacing, family: cs.fontFamily } };
  const ed = BGE.ed;
  bgePlace(ed);
  box.addEventListener('keydown', onBgeKey);
  box.addEventListener('focusout', onBgeOut);
  input.addEventListener('input', () => { if (BGE.ed === ed) { ed.dirty = true; bgePlace(ed); } });       /* le champ grandit avec le texte, par-dessus la page : la page ne se refait qu'à la validation */
  bgeFollow(sec, bgeField(path, sec), false);
  input.focus({ preventScroll: true });
  try { if (selectAll) input.select(); else input.setSelectionRange(input.value.length, input.value.length); } catch (e) { /* ignore */ }
}
/* Poser (ou replacer, quand le texte grandit ou que la fenêtre change de hauteur) le champ, le cadre et l'infobulle ; le champ prend la police et la taille de la case × l'échelle de la page */
function bgePlace(ed) {
  const a = ed.a;
  if (!a.isConnected || !ed.zone.isConnected) return;
  const s = bgeScaleOf(a), f = ed.font, vide = !!a.closest('.bgv'), page = a.closest('.page') || document.querySelector('#preview .page'), pg = bgeRect(page);
  const fs = f.size * s, lh = (f.lh || f.size * 1.25) * s, ls = f.ls === 'normal' ? 'normal' : (parseFloat(f.ls) * s) + 'px';
  const input = ed.input;
  input.style.font = f.style + ' ' + f.weight + ' ' + fs + 'px/' + lh + 'px ' + f.family;
  input.style.letterSpacing = ls;
  let x, y, wd, ht;
  if (ed.multi) {
    const c = bgeContent(bgeBoxEl(a)), tx = bgeText(a);
    const col = vide ? bgeContent(page) : c;       /* une étiquette : la largeur du texte de la page */
    x = col.x; wd = Math.max(col.w, 120 * s); y = tx.y;
    input.style.height = '0px';
    ht = Math.max(tx.h, lh * 2, input.scrollHeight + 4);       /* le champ grandit avec son texte */
    input.style.height = '100%';
  } else {
    const tx = bgeText(a);
    wd = Math.max(tx.w + 16 * s, 150 * s);
    x = ed.align === 'center' ? tx.x + (tx.w - wd) / 2 : tx.x - 4 * s;
    ht = Math.max(tx.h, lh); y = tx.y + (tx.h - ht) / 2;
  }
  x = Math.max(pg.x + 4, Math.min(x, pg.x + pg.w - wd - 4));       /* jamais hors de la page */
  if (vide) {       /* le champ d'une étiquette passe sous elle et sous toute étiquette qu'il couvrirait : chacune reste visible, et peut être cliquée pendant la saisie */
    const own = bgeRect(a.closest('.bgv'));
    y = own.y + own.h + 2;
    Array.from(document.querySelectorAll('.bgv button'), bgeRect).sort((p, q) => p.y - q.y)
      .forEach(r => { if (r.x < x + wd && r.x + r.w > x && r.y < y + ht && r.y + r.h > y) y = r.y + r.h + 2; });
  }
  bgePut(ed.box, x, y, wd, ht);
  const zr = bgeRect(ed.zone), bottom = Math.max(zr.y + zr.h, y + ht + 2);
  bgePut(ed.frame, zr.x - 3, zr.y - 3, zr.w + 6, bottom - zr.y + 6);
  bgePut(ed.tip, 0, bottom + 6);
  ed.tip.style.left = Math.max(4, zr.x + zr.w - ed.tip.offsetWidth) + 'px';
}
/* Fermer la saisie : le calque est retiré ; commit : la valeur part dans state (la cible d'aujourd'hui : bgeCurrent), les champs de l'éditeur qui la montrent la reçoivent sur place (aucun champ n'est recréé : celui qui a le focus le garde),
   l'éditeur suit et l'aperçu se refait ; une valeur qu'on n'a pas touchée, ou identique à l'origine, n'écrit rien ; une cible disparue : rien n'est écrit ; quiet : le focus passe à un champ de l'éditeur, qui ne bouge pas */
function bgeClose(commit, quiet, target) {
  const ed = BGE.ed;
  if (!ed) return;
  BGE.ed = null;
  ed.box.removeEventListener('focusout', onBgeOut);
  bgeRemove([ed.box, ed.frame, ed.tip]);
  if (!commit) return;
  let v = ed.input.value;
  if (!ed.dirty || v === ed.orig || v === ed.orig.replace(/\r\n?/g, '\n')) return;
  if (ed.num) {       /* le numéro d'un canal libre : un entier, écrit en nombre comme le champ de l'éditeur (parseInt) ; tout autre texte n'écrit rien, comme Échap */
    const n = /^\s*\d+\s*$/.test(v) ? parseInt(v, 10) : NaN;
    if (!Number.isInteger(n) || String(n) === ed.orig) return;
    v = n;
  }
  const cur = bgeCurrent(ed);
  if (!cur) return;
  cur.par[cur.key] = v;
  const before = currentPhaseIdx;
  if (ed.ph && !quiet) currentPhaseIdx = cur.idx;
  const path = cur.path;       /* la ligne visée est suivie par son objet : son chemin est celui d'aujourd'hui */
  if (currentPhaseIdx !== before) bgeKeepFocus(renderPhaseEditor, target);       /* la mission a changé de rang pendant la saisie : l'éditeur montre la bonne */
  if (ed.arr && !bgeFieldsAll(path).length) bgeKeepFocus(renderEditorBindings, target);       /* le premier point d'une liste vide : sa ligne n'existe pas encore dans l'éditeur */
  bgeSync(path, v, target);
  if (!quiet) bgeFollow(ed.sec, bgeField(path, ed.sec), false);
  BGE.after = { path: path, ord: ed.ref.ord, page: ed.ref.page };
  schedulePreview();
}
/* Les champs de l'éditeur qui montrent cette valeur (le brief complet et le rapide ont chacun les leurs) ; une valeur de tableau : ses champs portent son chemin (data-bgf), aux deux formats */
function bgeFieldsAll(path) {
  const out = bgeFieldsOf(path);
  document.querySelectorAll('[data-bgf="' + path + '"]').forEach(e => { if (out.indexOf(e) < 0) out.push(e); });
  return out;
}
function bgeFieldsOf(path) {
  const out = [];
  let m, x;
  if ((m = /^phases\.(\d+)\.(.+)$/.exec(path))) {
    if (+m[1] !== currentPhaseIdx) return out;
    const r = m[2], d = document.getElementById('phase-editor');
    if (!d) return out;
    let el = null;
    if (/^(title|objective|flightPlan|notes|subgroup)$/.test(r)) el = d.querySelector('#pf-' + r);
    else if (r === 'guestSquadron.subgroup') el = d.querySelector('#pf-guest-sub');
    else if ((x = /^execution\.(\d+)\.text$/.exec(r))) { const wr = d.querySelectorAll('#phase-exec-list > div')[+x[1]]; el = wr && wr.querySelector('.ed-list-item input'); }
    else if ((x = /^execution\.(\d+)\.subtasks\.(\d+)$/.exec(r))) { const wr = d.querySelectorAll('#phase-exec-list > div')[+x[1]], rows = wr && wr.querySelectorAll('.ed-subtask-row input'); el = rows && rows[+x[2]]; }
    if (el) out.push(el);
  } else if ((m = /^(.+)\.(\d+)$/.exec(path)) && document.querySelector('[data-list="' + m[1] + '"]')) {
    document.querySelectorAll('[data-list="' + m[1] + '"]').forEach(c => { const row = c.children[+m[2]], ta = row && row.querySelector('textarea'); if (ta) out.push(ta); });
  } else document.querySelectorAll('[data-bind="' + path + '"]').forEach(e => out.push(e));
  return out;
}
/* Ce que l'éditeur fait quand on tape dans son champ, sans recréer aucun champ : la valeur, la hauteur d'une ligne de liste, les résumés des sections repliées, le sous-groupe de l'effectif */
function bgeSync(path, v, target) {
  const sv = String(v);       /* le numéro d'un canal libre est un nombre dans l'état, un texte dans son champ */
  bgeFieldsAll(path).forEach(el => {
    if (el.value !== sv) el.value = sv;
    if (el.tagName === 'TEXTAREA' && el.closest('.ed-list-item')) fitListBox(el);
  });
  if (path === 'meta.date') bgDateWarn();
  if (/\.subgroup$/.test(path)) bgeKeepFocus(renderRoster, target);
  if (/^radioPlan\.items\.\d+\.(label|frequency)$/.test(path)) bgeKeepFocus(renderRadioAircrafts, target);       /* le libellé ou la fréquence d'un item : les canaux reliés des annexes et leurs listes (renderRadioAircrafts) le montrent aussi */
  bgFoldRefresh();
}
/* Un redessin de l'éditeur ne prend pas le focus : si le champ actif est recréé, le champ équivalent (même section, même balise, même rang) le reçoit, avec son curseur */
function bgeKeepFocus(fn, target) {
  const edr = document.getElementById('editor');
  let a = document.activeElement;
  if ((!a || a === document.body || !edr || !edr.contains(a)) && target && edr && edr.contains(target)) a = target;       /* le focus part d'un focusout : le champ cliqué n'est encore que la cible du focus */
  if (!a || a === document.body || !edr || !edr.contains(a)) { fn(); return; }
  const sec = a.closest('details.ed-section'), idx = sec ? Array.prototype.indexOf.call(sec.querySelectorAll(a.tagName), a) : -1;
  let s0 = null, s1 = null;
  try { s0 = a.selectionStart; s1 = a.selectionEnd; } catch (e) { /* ignore */ }
  const id = a.id;
  fn();
  if (a.isConnected) return;
  let n = id ? document.getElementById(id) : null;
  if (!n && sec && idx >= 0) n = sec.querySelectorAll(a.tagName)[idx] || null;
  if (n) { try { n.focus({ preventScroll: true }); if (s0 != null) n.setSelectionRange(s0, s1); } catch (e) { /* ignore */ } }
}
/* L'aperçu en attente (schedulePreview) se refait tout de suite : une case ouverte juste après une validation se retrouve dans la page refaite */
function bgeFlush(dropFollow) {
  if (!previewTimer) return;
  cancelAnimationFrame(previewTimer);
  previewTimer = null;
  if (dropFollow) BGE.after = null;
  renderPreview();
  persistState();
}
/* Avant tout redessin de l'aperçu venu d'ailleurs (format, langue, thème, export, fichier ouvert, sortie du plein écran) : une saisie ouverte est validée d'abord, son calque retiré */
function bgeBeforeRedraw() { if (BGE.ed) bgeClose(true); }
function bgeCommit() { bgeClose(true); }
function onBgeKey(e) {
  const ed = BGE.ed;
  if (!ed) return;
  if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); bgeClose(false); return; }
  if (e.key === 'Enter' && (!ed.multi || e.ctrlKey || e.metaKey)) { e.preventDefault(); e.stopPropagation(); bgeClose(true); return; }
  if (e.key === 'Tab' && ed.cell.length && !e.ctrlKey && !e.altKey && !e.metaKey) {       /* une case composée : la saisie se valide, puis s'ouvre la valeur voisine (retrouvée après le redessin) ; pas de voisine de ce côté : la saisie se ferme */
    e.preventDefault(); e.stopPropagation();
    const nx = ed.cell[ed.cell.indexOf(ed.a) + (e.shiftKey ? -1 : 1)], ref = nx ? bgeRef(nx) : null;
    bgeClose(true);
    if (ref) { bgeFlush(false); const t2 = bgeFind(ref); if (t2) bgeEdit(t2, true); }
  }
}
function onBgeOut(e) {
  const ed = BGE.ed;
  if (!ed || (e.relatedTarget && ed.box.contains(e.relatedTarget))) return;
  const edr = document.getElementById('editor');
  const to = e.relatedTarget && edr && edr.contains(e.relatedTarget) ? e.relatedTarget : null;
  bgeClose(true, !!to, to);       /* quitter le champ valide ; vers un champ de l'éditeur, rien ne bouge sous le pointeur */
}

/* ----- au téléphone et en fenêtre étroite (onglets) : la marque et le bouton ----- */
function bgeUnmark() {
  const m = BGE.mark;
  if (!m) return;
  BGE.mark = null;
  bgeRemove([m.frame, m.btn]);
}
/* Le nom de la section de l'éditeur, sans son numéro (« 03 SITAC » : « SITAC ») */
function bgeSecName(sec) {
  const d = document.querySelector('#editor > details.ed-section[data-section="' + sec + '"]');
  let el = null;
  if (d) Array.prototype.forEach.call(d.querySelectorAll(':scope > summary > span'), s => { if (!el && !s.classList.contains('ttl-long') && (!s.dataset.fmt || s.dataset.fmt === bgFmt())) el = s; });
  return el ? el.textContent.replace(/^\s*\d+\s+/, '').trim() : '';
}
/* Le cadre et le bouton à la place du bloc marqué : posés à la marque, reposés quand la page change d'échelle (apercu_zoom_block.py) ; le bouton reste dans la partie vue de la largeur */
function bgeMarkPut() {
  const m = BGE.mark;
  if (!m) return;
  const w = bgeWrap(), zr = bgeRect(bgeBlock(m.a)), left = w.scrollLeft;
  bgePut(m.frame, zr.x - 3, zr.y - 3, zr.w + 6, zr.h + 6);
  bgePut(m.btn, 0, zr.y + zr.h + 6);
  m.btn.style.left = Math.max(left + 4, Math.min(zr.x + zr.w - m.btn.offsetWidth, left + w.clientWidth - m.btn.offsetWidth - 4)) + 'px';
}
function bgeMark(a) {
  bgeUnmark();
  const w = bgeWrap(), frame = bgeBoxAt(bgeRect(bgeBlock(a)), true, 3), btn = document.createElement('button'), name = bgeSecName(a.dataset.bgz);
  btn.type = 'button';
  btn.className = 'bge-go';
  btn.textContent = t('bg.edit.go').replace('{bloc}', name).replace('{block}', name);
  w.appendChild(btn);
  btn.addEventListener('click', e => { e.stopPropagation(); bgeGo(a); });
  BGE.mark = { a: a, frame: frame, btn: btn };
  bgeMarkPut();
  const br = btn.getBoundingClientRect(), wr = w.getBoundingClientRect();
  if (br.bottom > wr.bottom - 8) w.scrollTop += br.bottom - wr.bottom + 16;
}

/* ----- après la validation : la vue suit la case (3a) ----- */
function bgeFollowView(af) {
  const all = document.querySelectorAll('#preview [data-bgp="' + af.path + '"]'), a = all[af.ord] || all[0];
  if (!a) return;
  const w = bgeWrap(), r = bgeRect(a), pages = document.querySelectorAll('#preview .page'), page = Array.prototype.indexOf.call(pages, a.closest('.page'));
  const inView = r.y >= w.scrollTop && r.y + r.h <= w.scrollTop + w.clientHeight;
  if (page === af.page && inView) return;       /* la case est restée où elle était, à l'écran : rien ne bouge */
  w.scrollTop = Math.max(0, r.y + r.h / 2 - w.clientHeight / 2);       /* sortie de la vue ou changée de page : ramenée au centre, entourée 1,6 s */
  bgeRemove([BGE.flashBox]);
  clearTimeout(BGE.flashTimer);
  const b = bgeBoxAt(bgeRect(a), true, 3);
  b.classList.add('follow');
  BGE.flashBox = b;
  BGE.flashTimer = setTimeout(() => { bgeRemove([b]); if (BGE.flashBox === b) BGE.flashBox = null; }, 1600);
}
/* L'aperçu est refait : les éléments marqués ou survolés n'existent plus ; la vue suit la case qu'une validation vient de changer */
function bgeRendered() {
  bgeUnhover();
  bgeUnmark();
  bgeRemove([BGE.flashBox]);
  BGE.flashBox = null;
  bgvPut();
  const af = BGE.after;
  BGE.after = null;
  if (af) bgeFollowView(af);
}

/* ----- le clic sur l'aperçu ----- */
function onBgeClick(e) {
  if (BGE.skip && performance.now() - BGE.skip < 1000) { BGE.skip = 0; return; }       /* ce clic a déjà agi (au relâcher, après la validation d'une saisie) */
  BGE.skip = 0;
  const v = e.target.closest && e.target.closest('.bgv button');
  if (v) { BGE.tap = null; bgvOpen(v.dataset.bgv); return; }
  let el = e.target, pt = { x: e.clientX, y: e.clientY };
  const tp = BGE.tap;
  BGE.tap = null;
  if (tp && performance.now() - tp.t < 1000 && (!el.isConnected || !document.getElementById('preview').contains(el))) { el = document.elementFromPoint(tp.x, tp.y); pt = { x: tp.x, y: tp.y }; }       /* au doigt, la sortie du champ vient après le relâcher : le clic retrouve sa case dans l'aperçu refait */
  bgeAct(el, pt, false);
}
function bgeAct(el, pt, viaTap) {
  if (previewTimer) {       /* un aperçu en attente (une validation vient d'avoir lieu) : la case visée se cherche dans la page refaite */
    bgeFlush(viaTap);
    if (el && !el.isConnected) el = document.elementFromPoint(pt.x, pt.y);
  }
  const prev = document.getElementById('preview');
  if (!el || !prev.contains(el)) { if (BGE.mark && !(el && BGE.mark.btn.contains(el))) bgeUnmark(); return; }
  const a = !BGE_TABS.matches && uiFinePointer() ? bgeNear(el, pt) : bgeMarked(el);
  if (BGE_TABS.matches) { if (a) bgeMark(a); else bgeUnmark(); return; }
  if (!a) return;
  if (a.dataset.bgk === 'ed' || !uiFinePointer()) bgeGo(a); else bgeEdit(a);       /* au doigt, sans pointeur précis qui survole : le champ de l'éditeur, comme une case ed */
}
/* Un seul clic suffit : pendant une saisie sur place, l'appui sur une autre case de l'aperçu fait sortir du champ (la saisie est validée, l'aperçu refait) ;
   au relâcher, la case sous le point est retrouvée dans l'aperçu refait, par la même règle que le clic, et le clic qui suit est ignoré */
function onBgeDown(e) {
  BGE.skip = 0; BGE.tap = null;       /* un geste neuf : rien d'un geste précédent ne reste */
  const v = e.target.closest && e.target.closest('.bgv button');
  BGE.pend = BGE.ed && !BGE.ed.box.contains(e.target) && (v || document.getElementById('preview').contains(e.target)) ? { id: e.pointerId, v: v ? v.dataset.bgv : null } : null;
}
function onBgeUp(e) {
  const p = BGE.pend;
  BGE.pend = null;
  if (p && p.id === e.pointerId && BGE.ed) BGE.tap = { x: e.clientX, y: e.clientY, t: performance.now() };
  if (!p || p.id !== e.pointerId || BGE.ed) return;
  BGE.skip = performance.now();
  if (p.v) { bgeFlush(true); bgvOpen(p.v); return; }       /* l'étiquette visée à l'appui : la validation l'a peut-être déplacée */
  bgeAct(document.elementFromPoint(e.clientX, e.clientY), { x: e.clientX, y: e.clientY }, true);
}
/* La poignée entre l'éditeur et l'aperçu change la place de l'aperçu : comme un changement de largeur de la fenêtre, une saisie ouverte est validée et le survol effacé, puis l'échelle se refait */
function bgColsWidth(w, changed) {
  if (changed === false) { applyPreviewScale(); bgvPut(); return; }       /* l'outil revient d'une absence, la largeur est la même : seule l'échelle se refait, une saisie ouverte reste ouverte */
  if (BGE.ed) bgeClose(true);
  bgeRendered();
  applyPreviewScale();
  bgvPut();
}
function bgeBind() {
  const w = bgeWrap();
  w.addEventListener('pointermove', onBgeMove);
  w.addEventListener('pointerenter', bgvPut);       /* une police ou une image arrivée après le rendu a pu déplacer les blocs */
  w.addEventListener('pointerleave', bgeUnhover);
  w.addEventListener('click', onBgeClick);
  w.addEventListener('pointerdown', onBgeDown, true);
  w.addEventListener('pointerup', onBgeUp);
  document.addEventListener('click', e => { if (BGE.mark && !w.contains(e.target) && !azBarHas(e.target)) bgeUnmark(); }, true);
  BGE_TABS.addEventListener('change', () => { bgeClose(true); bgeRendered(); });
  uiFineWatch(() => { if (!uiFinePointer()) { bgeBeforeRedraw(); bgeRendered(); } });       /* plus de pointeur précis qui survole : une saisie sur place ouverte est validée, son calque et le survol retirés */
  window.addEventListener('pagehide', () => { window.MP_FLUSH(); });       /* la page se ferme : la saisie ouverte est validée et écrite */
  window.addEventListener('beforeprint', () => { bgeCommit(); bgeFlush(false); });       /* l'impression du navigateur : la saisie ouverte est dans la page imprimée */
  /* seul un changement de largeur valide une saisie ouverte ; une hauteur qui change (le clavier d'un écran tactile) la replace */
  window.addEventListener('resize', () => { if (BGE.ed) { if (window.innerWidth !== BGE.ed.w) bgeClose(true); else bgePlace(BGE.ed); } bgeRendered(); });
}

/* ============= UTILITY ============= */
function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}
function escapeAttr(str) { return escapeHtml(str); }

@@AIRCRAFT_TYPES_BLOCK@@
@@WORK_PART_BLOCK@@
@@MESSAGES_BLOCK@@

/* ============= ACTIONS ============= */
/* Le nom d'un fichier choisi : sans « .json », accents ôtés, tout ce qui n'est pas lettre, chiffre, _ + - devient « _ » ; vide si rien ne reste */
function str(v) {
  if (typeof v === 'string') return v;
  if (typeof v === 'number' && isFinite(v)) return String(v);
  return '';
}
function cleanFname(v) {
  return str(v).trim().replace(/\.json$/i, '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^A-Za-z0-9_+-]+/g, '_').replace(/_{2,}/g, '_').replace(/^_+|_+$/g, '').slice(0, 100);
}
/* L'horodatage unique des noms par défaut : AAAAMMJJ-HHMMSS, heure locale */
function fnStamp() {
  const d = new Date(), p = n => String(n).padStart(2, '0');
  return d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + '-' + p(d.getHours()) + p(d.getMinutes()) + p(d.getSeconds());
}

/* Un nom par défaut : la partie variable est nettoyée et coupée à 40 caractères, puis l'horodatage s'ajoute en fin de nom (jamais coupé) */
function fnPart(v, fallback) { return cleanFname(v).slice(0, 40) || fallback; }
function fnDefault(base, stamp) {
  const b = cleanFname(base).slice(0, 84).replace(/_+$/, '');
  return (b ? b + '_' : '') + stamp;
}

/* Le nom par défaut d'un briefing : celui que propose la fenêtre d'export, pour le PDF comme pour le PNG ; stamp === '' : sans date ni heure (Ready Room) */
function defaultBriefingName(stamp) {
  const op = fnPart((state.meta.operation || 'op').toLowerCase().replace(/\s+/g, '_'), 'op');
  const ms = fnPart((state.meta.mission || 'm').toLowerCase().replace(/\s+/g, '_'), 'm');
  if (stamp === '') return cleanFname(`briefing_${op}_${ms}`).slice(0, 84).replace(/_+$/, '');
  return fnDefault(`briefing_${op}_${ms}`, stamp || fnStamp());
}
function fallbackDownload(blob, fname, toastMsg) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = fname;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  showToast(toastMsg || t('toast.briefingSaved'), { type: 'ok' });
}

/* Un briefing se reconnaît à sa forme : un objet « meta », une liste « phases », pas de clé « format » (le format des autres fichiers de la suite) */
function isBriefingObject(o) {
  return !!(o && typeof o === 'object' && !Array.isArray(o) && o.meta && typeof o.meta === 'object' && Array.isArray(o.phases) && !('format' in o));
}

/* « Charger » : un briefing seulement. Tout autre fichier est refusé avec sa raison (les mêmes textes que dans les autres outils de la suite) et le briefing
   en cours, en mémoire comme dans le navigateur, n'est pas touché. */
function rejectNotBriefing(parsed) {
  const f = (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) ? parsed.format : undefined;
  if ((typeof f === 'string' && f !== '') || typeof f === 'number') {
    showToast(t('rej.format').split('{x}').join(String(f)).split('{list}').join(t('fmt.briefing')), { type: 'err' });
  } else {
    showToast(t('rej.notBriefing'), { type: 'err' });
  }
}

/* Le fichier de travail de la suite : le shell l'écrit (Sauvegarder), l'ouvre (Ouvrir un travail…) et le restaure ; le module ne fait que le lui demander */
function workSave() { try { parent.MP_WORK_SAVE(); } catch (e) { console.warn('[BG] sauvegarde du travail indisponible', e); } }
function workOpen() { try { parent.MP_WORK_OPEN(); } catch (e) { console.warn('[BG] ouverture du travail indisponible', e); } }
/* Le shell écrit le travail de toute la suite : il demande d'abord à chaque module d'écrire ce qu'il garde en attente (ici, le briefing dont l'écriture suit le prochain dessin de l'aperçu) */
window.MP_FLUSH = function () { if (bgFollow()) return; const open = !!BGE.ed; bgeCommit(); if (previewTimer) { cancelAnimationFrame(previewTimer); previewTimer = null; persistState(); if (open) schedulePreview(); } };       /* une saisie sur place ouverte est validée d'abord */

function loadJsonFile(file) {
  const reader = new FileReader();
  reader.onload = async () => {
    let parsed;
    try { parsed = JSON.parse(reader.result); } catch (e) { console.warn('[BG] briefing : JSON illisible', e); showToast(t('rej.json'), { type: 'err' }); return; }
    /* une sauvegarde du travail donnée à « Importer un briefing… » ne s'ouvre pas : on y prend son briefing, qui suit le chemin d'un fichier de briefing (remplacement, « Restaurer ») ; rien d'autre du travail n'est touché */
    if (workIs(parsed)) {
      parsed = workBriefing(parsed);
      if (!parsed) { showToast('\u26a0 ' + t('rej.noBrief'), { type: 'err' }); return; }
    }
    if (!isBriefingObject(parsed)) { rejectNotBriefing(parsed); return; }
    /* « Remplacer » : le briefing d'avant est gardé, « Restaurer » le rend (12 s) ; un seul toast dit le chargement, les escadrons absents et les images recompressées */
    const tail = [];
    const run = async () => {
      const keepState = state, keepIdx = currentPhaseIdx;
      try {
        state = mergeDeep(structuredClone(DEFAULTS), parsed);
        // Migration classification : legacy texte → clé canonique (v2.2.0)
        if (state.meta && state.meta.classification) {
          const migrated = Object.prototype.hasOwnProperty.call(CLASSIF_LEGACY_MAP, state.meta.classification) ? CLASSIF_LEGACY_MAP[state.meta.classification] : null;
          if (migrated) state.meta.classification = migrated;
        }
        if (Array.isArray(state.phases)) {
          state.phases.forEach(ph => {
            ph.execution = normalizeExecution(ph.execution);
            normalizePhaseImages(ph);
            ph.threatLevel = normalizeThreatLevel(ph.threatLevel);
          });
        }
        applyLoadedFormat(parsed);
        normalizePhotos(state);
        normalizeTargets(state);
        currentPhaseIdx = 0;

        // v2.1.1 : recompresse silencieusement les images trop lourdes (briefings v2.1.0 et antérieurs)
        const recompressed = await recompressOversizedImagesInState(state);

        renderEditorBindings();
        schedulePreview();
        persistState();       /* écrit tout de suite : « Restaurer » compare le stockage à ce qu'il était à la fin du geste */
        // 5.2 — Warn about squadron IDs referenced by this briefing but absent from current wing
        if (Array.isArray(state.phases)) {
          const knownIds = new Set((wingConfig.squadrons || []).map(sq => sq.id));
          const missingIds = [...new Set(
            state.phases
              .map(ph => ph.squadron)
              .filter(id => id && id !== '__guest__' && !knownIds.has(id))
          )];
          if (missingIds.length > 0) {
            const MAX_SHOWN = 3;
            const shown = missingIds.slice(0, MAX_SHOWN).join(', ');
            const extra = missingIds.length > MAX_SHOWN ? ` (+${missingIds.length - MAX_SHOWN})` : '';
            tail.push(t('toast.missingSquadrons').replace('{0}', missingIds.length).replace('{1}', shown + extra));
          }
        }
        if (recompressed > 0) tail.push(t('toast.briefingOptimized').replace('{n}', recompressed));
        return true;
      } catch (e) {
        console.warn('[BG] chargement du briefing :', e);
        state = keepState; currentPhaseIdx = keepIdx;       /* une erreur au milieu : le briefing d'avant revient, le stockage n'a pas été écrit */
        try { renderEditorBindings(); schedulePreview(); } catch (e2) { console.warn('[BG] redessin après un échec :', e2); }
        setTimeout(() => showToast(t('msg.failed'), { type: 'err' }), 0);       /* en dernier : il ne reste pas sous le toast « Restaurer » d'un geste précédent */
        return false;
      }
    };
    const idx = currentPhaseIdx;
    replaceWithRestore({
      keys: [STORAGE_KEY],
      mem: () => { window.MP_FLUSH(); return { state: structuredClone(state), idx: idx }; },
      back: m => { state = m.state; currentPhaseIdx = m.idx; renderEditorBindings(); schedulePreview(); persistState(); },
      msg: () => [t('toast.briefingLoaded')].concat(tail).join(' · '),
      run: run
    });
  };
  reader.onerror = () => showToast(t('toast.fileUnreadable'), { type: 'err' });
  reader.readAsText(file);
}

async function resetAll() {
  if (!(await askConfirm({ title: t('confirm.resetBriefing.title'), text: t('confirm.resetBriefing.text'), verb: t('ui.verb.clear'), danger: true }))) return;
  state = structuredClone(DEFAULTS);
  currentPhaseIdx = 0;
  renderEditorBindings();
  schedulePreview();
  persistState();
  showToast(t('toast.briefingReset'), { type: 'ok' });
}

/* ============= GABARITS ============= */
/* La clé bg_templates_v1 : { v: 1, items: [ { id, name, at, data } ] }, le plus récent d'abord ; sans gabarit, la clé n'existe pas. Elle voyage dans le fichier de travail (le shell : SUITE_LIBS, suiteLibMerge).
   Lue à chaque besoin, jamais gardée en mémoire (le shell peut l'avoir changée à l'ouverture d'un fichier) ; écrite à chaque geste. */
const TPL_KEY = 'bg_templates_v1';
const TPL = { opener: null };

/* Ce que garde un gabarit : on part des valeurs par défaut et l'on recopie ce qui revient d'une mission à l'autre ; ce qui date la mission (et toute image) reste vide. */
function bgTemplateFrom(s) {
  const g = structuredClone(DEFAULTS);
  g.meta.format = s.meta.format;
  if (s.meta.mode === 'night' || s.meta.mode === 'day') g.meta.mode = s.meta.mode;
  g.meta.classification = s.meta.classification;
  g.mission.farp = structuredClone((s.mission && s.mission.farp) || g.mission.farp);
  g.mission.threats = structuredClone((s.mission && s.mission.threats) || g.mission.threats);
  g.radioPlan = structuredClone(s.radioPlan || g.radioPlan);
  (g.radioPlan.aircraftPlans || []).forEach(p => { if (p && typeof p === 'object') p.image = ''; });
  g.phases = structuredClone(s.phases || []).map(ph => {
    ph.objective = '';
    ph.flightPlan = '';
    ph.images = [];
    delete ph.mapImage;
    return ph;
  });
  return g;
}

/* La clé absente est une liste vide ; la clé présente qui ne se lit pas (JSON, ou pas { v: 1, items: [...] }) est « illisible » : tplBad() est vrai, tplList() rend [], et rien ne la remplace (tplStore, tplSave). */
function tplBad() {
  let raw = null;
  try { raw = localStorage.getItem(TPL_KEY); } catch (e) { return false; }
  if (raw === null) return false;
  let o = null;
  try { o = JSON.parse(raw); } catch (e) { return true; }
  return !o || typeof o !== 'object' || o.v !== 1 || !Array.isArray(o.items);
}
function tplList() {
  let o = null;
  try { o = JSON.parse(localStorage.getItem(TPL_KEY)); } catch (e) { return []; }
  if (!o || typeof o !== 'object' || o.v !== 1 || !Array.isArray(o.items)) return [];
  return o.items.filter(g => g && typeof g === 'object' && typeof g.id === 'string' && g.id !== '' && typeof g.name === 'string' && typeof g.at === 'number' && g.data && typeof g.data === 'object' && !Array.isArray(g.data))
    .map(g => ({ id: g.id, name: g.name, at: g.at, data: g.data }));
}
/* Écrit la liste (la clé est retirée quand elle est vide) ; faux, avec le toast d'erreur, si le stockage refuse ou si la clé ne se lit pas : la clé reste alors telle qu'elle était */
function tplStore(list) {
  if (tplBad()) { showToast(t('toast.tplBad'), { type: 'err' }); return false; }
  try {
    if (list.length) localStorage.setItem(TPL_KEY, JSON.stringify({ v: 1, items: list }));
    else localStorage.removeItem(TPL_KEY);
    return true;
  } catch (e) {
    showToast(t('toast.tplFull'), { type: 'err' });
    return false;
  }
}
function tplNameKey(n) { return String(n).trim().toLowerCase(); }
function tplNewId(list) {
  const c = '0123456789abcdefghijklmnopqrstuvwxyz';
  for (;;) {
    let id = '';
    try { const a = new Uint8Array(10); crypto.getRandomValues(a); id = Array.prototype.map.call(a, x => c[x % 36]).join(''); }
    catch (e) { for (let i = 0; i < 10; i++) id += c[Math.floor(Math.random() * 36)]; }
    if (!list.some(g => g.id === id)) return id;
  }
}
/* La date d'une ligne : 7 déc. / Dec 7 ; une autre année l'ajoute (7 déc. 2025 / Dec 7, 2025) */
function tplDate(at) {
  const d = new Date(at), mon = t('tpl.months').split(' ')[d.getMonth()], y = d.getFullYear() !== new Date().getFullYear();
  return CURRENT_LANG === 'en' ? mon + ' ' + d.getDate() + (y ? ', ' + d.getFullYear() : '') : d.getDate() + ' ' + mon + (y ? ' ' + d.getFullYear() : '');
}
function tplSummary(g) {
  const n = (g.data.phases || []).length, f = ((g.data.radioPlan && g.data.radioPlan.items) || []).length;
  const cnt = (k, v) => t(k + ((CURRENT_LANG === 'en' ? v === 1 : v <= 1) ? '.one' : '.many')).replace('{n}', v);
  return [t(g.data.meta && g.data.meta.format === 'simple' ? 'tpl.fmt.simple' : 'tpl.fmt.full'), cnt('tpl.mission', n), cnt('tpl.freq', f), tplDate(g.at)].join(' · ');
}

function tplRender() {
  const ul = document.getElementById('tpl-list');
  ul.textContent = '';
  const list = tplList();
  if (!list.length) {
    const li = document.createElement('li');
    li.className = 'ui-note';
    li.textContent = t(tplBad() ? 'tpl.bad' : 'tpl.empty');
    ul.appendChild(li);
    return;
  }
  list.forEach(g => {
    const li = document.createElement('li');
    li.className = 'tpl-row';
    li.setAttribute('data-id', g.id);
    const txt = document.createElement('span');
    txt.className = 'tpl-txt';
    const nm = document.createElement('span');
    nm.className = 'tpl-name';
    nm.textContent = g.name;
    const sm = document.createElement('span');
    sm.className = 'ui-note';
    sm.textContent = tplSummary(g);
    txt.appendChild(nm); txt.appendChild(document.createElement('br')); txt.appendChild(sm);
    li.appendChild(txt);
    [['use', t('tpl.use'), 'ui-btn primary', t('tpl.use')], ['ren', '✎', 'ui-btn tpl-ic', t('tpl.ren')], ['del', '🗑', 'ui-btn tpl-ic', t('tpl.del')]].forEach(b => {
      const bt = document.createElement('button');
      bt.type = 'button';
      bt.className = b[2];
      bt.setAttribute('data-a', b[0]);
      bt.textContent = b[1];
      if (b[0] !== 'use') { bt.title = b[3]; bt.setAttribute('aria-label', b[3]); }
      li.appendChild(bt);
    });
    ul.appendChild(li);
  });
}

function tplOpen(focusSave) {
  const m = document.getElementById('tpl-modal');
  if (!m.hidden) return;
  TPL.opener = document.activeElement;
  const op = ((state.meta && state.meta.operation) || '').trim();
  document.getElementById('tpl-name').value = (op ? op + ' — ' : '') + t('tpl.typeSuffix');
  tplRender();
  m.hidden = false;
  (focusSave ? document.getElementById('tpl-name') : (m.querySelector('[data-a="use"]') || m.querySelector('.ui-close'))).focus({ preventScroll: true });
}
function tplClose() {
  const m = document.getElementById('tpl-modal');
  if (m.hidden) return;
  m.hidden = true;
  const o = TPL.opener;
  TPL.opener = null;
  if (o && o.focus && o.isConnected && !o.disabled) { try { o.focus({ preventScroll: true }); } catch (e) { /* ignore */ } }
}
/* Le changement de langue : la liste et le texte de la fenêtre ouverte se recomposent */
function tplRefresh() {
  if (!document.getElementById('tpl-modal').hidden) { tplRename.stop(); tplRender(); }
}

/* Enregistrer : un nom déjà présent (sans casse, espaces de bord retirés) se remplace après confirmation (même id, nouveaux at et data, la ligne remonte) ; sinon un gabarit neuf en tête */
async function tplSave() {
  window.MP_FLUSH();       // une saisie sur place ouverte est validée d'abord
  if (tplBad()) { showToast(t('toast.tplBad'), { type: 'err' }); return; }
  const name = document.getElementById('tpl-name').value.trim() || t('tpl.defaultName');
  let list = tplList();
  const dup = list.find(g => tplNameKey(g.name) === tplNameKey(name));
  if (dup && !(await askConfirm({ title: t('tpl.replace.title').replace('{0}', () => dup.name), text: t('tpl.replace.text'), verb: t('tpl.replace.verb') }))) return;
  list = tplList();
  const data = bgTemplateFrom(state);
  const cur = dup ? list.find(g => g.id === dup.id) : null;
  const item = cur ? { id: cur.id, name: cur.name, at: Date.now(), data: data } : { id: tplNewId(list), name: name, at: Date.now(), data: data };
  if (!tplStore([item].concat(list.filter(g => !cur || g.id !== cur.id)))) return;
  tplRender();
  showToast(t('toast.tplSaved').replace('{0}', () => item.name), { type: 'ok' });
}

/* Utiliser : le briefing en cours est remplacé par la trame du gabarit, passée par les normalisations de la lecture (stateFromParsed) */
async function tplUse(id) {
  const g = tplList().find(x => x.id === id);
  if (!g) return;
  if (!(await askConfirm({ title: t('tpl.use.title').replace('{0}', () => g.name), text: t('tpl.use.text'), verb: t('tpl.use') }))) return;
  try {
    bgeBeforeRedraw();
    const next = stateFromParsed(g.data);
    state = next;
    currentPhaseIdx = 0;
    renderEditorBindings();
    schedulePreview();
    persistState();
    bgDispSync();
  } catch (e) {
    console.warn('[BG] gabarit : ', e);
    showToast(t('msg.failed'), { type: 'err' });
    return;
  }
  tplClose();
  showToast(t('toast.tplUsed').replace('{0}', () => g.name), { type: 'ok' });
}

async function tplDelete(id) {
  const g = tplList().find(x => x.id === id);
  if (!g) return;
  if (!(await askConfirm({ title: t('tpl.delete.title').replace('{0}', () => g.name), text: t('tpl.delete.text'), verb: t('ui.verb.delete'), danger: true }))) return;
  if (!tplStore(tplList().filter(x => x.id !== id))) return;
  tplRender();
  showToast(t('toast.tplDeleted'), { type: 'ok' });
}

/* Renommer : le nom devient un champ en place, sélectionné. Entrée ou perte du focus valide (vide ou inchangé : rien), Échap annule ; un nom pris par un autre gabarit est refusé (le champ reste ouvert, aria-invalid). `at` ne change pas.
   La fin du renommage remet l'élément du nom en place (texte neuf s'il est validé) sans redessiner la liste : le clic qui a ôté le focus au champ (Utiliser, ✎, 🗑 d'une ligne) fait son geste au premier clic. */
const tplRename = {
  inp: null,
  kill: null,
  stop() { if (this.kill) this.kill(); this.kill = null; this.inp = null; },
  start(li) {
    const id = li.getAttribute('data-id'), g = tplList().find(x => x.id === id);
    if (!g) return;
    if (this.inp) { this.stop(); tplRender(); li = document.querySelector('#tpl-list [data-id="' + CSS.escape(id) + '"]'); }       /* un champ resté ouvert (nom refusé) est abandonné */
    else if (!li.isConnected) li = document.querySelector('#tpl-list [data-id="' + CSS.escape(id) + '"]');
    if (!li) return;
    const nm = li.querySelector('.tpl-name'), inp = document.createElement('input');
    inp.className = 'ui-in';
    inp.type = 'text';
    inp.value = g.name;
    inp.autocomplete = 'off';
    inp.spellcheck = false;
    inp.setAttribute('aria-label', t('tpl.ren'));
    nm.replaceWith(inp);
    this.inp = inp;
    let done = false;
    this.kill = () => { done = true; };
    const back = text => { nm.textContent = text; if (inp.isConnected) inp.replaceWith(nm); };
    const finish = (commit) => {
      if (done) return;
      const v = inp.value.trim();
      if (commit && v !== '' && v !== g.name) {
        const list = tplList();
        if (list.some(x => x.id !== id && tplNameKey(x.name) === tplNameKey(v))) { inp.setAttribute('aria-invalid', 'true'); return false; }
        done = true;
        this.inp = null;
        const cur = list.find(x => x.id === id);
        let shown = g.name;
        if (cur) { cur.name = v; if (tplStore(list)) shown = v; }
        back(shown);
        return true;
      }
      done = true;
      this.inp = null;
      back(g.name);
      return true;
    };
    inp.addEventListener('input', () => inp.removeAttribute('aria-invalid'));
    inp.addEventListener('keydown', e => {
      if (e.key === 'Enter') { e.preventDefault(); e.stopPropagation(); if (finish(true) !== false) { const b = document.querySelector('#tpl-list [data-id="' + CSS.escape(id) + '"] [data-a="ren"]'); if (b) b.focus({ preventScroll: true }); } }
      else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); finish(false); const b = document.querySelector('#tpl-list [data-id="' + CSS.escape(id) + '"] [data-a="ren"]'); if (b) b.focus({ preventScroll: true }); }
    });
    inp.addEventListener('blur', () => { if (!done && inp.isConnected) finish(true); });
    inp.focus({ preventScroll: true });
    inp.select();
  }
};

document.addEventListener('DOMContentLoaded', function bindTplModal() {
  document.getElementById('tpl-backdrop').addEventListener('click', tplClose);
  document.getElementById('tpl-close').addEventListener('click', tplClose);
  document.getElementById('tpl-save').addEventListener('click', tplSave);
  document.getElementById('tpl-name').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); if (!e.repeat) tplSave(); } });
  document.getElementById('tpl-list').addEventListener('click', e => {
    const b = e.target.closest ? e.target.closest('[data-a]') : null;
    if (!b) return;
    const li = b.closest('[data-id]'), id = li.getAttribute('data-id'), a = b.getAttribute('data-a');
    if (a === 'use') tplUse(id);
    else if (a === 'ren') tplRename.start(li);
    else if (a === 'del') tplDelete(id);
  });
  /* Échap et le piège du focus : le bloc d'interface commun (la fenêtre est une .ui-modal) */
});

/* ============= WING EDITOR ============= */

/* --- Logo compression: 256×256 max, JPEG 0.85 ---
   Separate from compressImageFile (1600px/0.82) — logos need smaller footprint. */
const LOGO_MAX_SIZE = 256;

/* compressLogoFile — supprimé P1.B, édition wing déléguée à HQ */

/* updateWingSizeCounter — supprimé P1.B */

/* refreshWingLogoZone — supprimé P1.B */

/* refreshSqLogoZone — supprimé P1.B */

/* renderSqAircraftTags — supprimé P1.B */

/* renderWingSquadronCard — supprimé P1.B */
/* _saveWingOpenState + renderWingSquadrons — supprimé P1.B */
/* renderWingSquadrons (résidu) — supprimé P1.B */

/* renderWingEditor — supprimé P1.B */
/* bindWingEditorEvents — supprimé P1.B */

/* ============= REPLI DES SECTIONS (bg_folds_v1) =============
   L'état se garde : { section: true (ouverte) | false (repliée) }. Défauts du profil neuf : l'En-tête (première section) ouvert, Métadonnées (dernière section) repliée ; les autres comme avant.
   Sous 1 024 px (onglets), le repli a son propre état (bg_folds_tabs_v1, plus bas). */
const BG_FOLDS = 'bg_folds_v1';
const BG_FOLD_DEF = { header: true, 's-situation': true, 's-mission': true, 's-coord': true, 's-photos': true, cover: false, sitac: false, mission: false, radio: true, phases: true, roster: false, charts: false, annexes: false, wing: false, meta: false };
function bgTabMode() { return window.matchMedia('(max-width: 1023.98px)').matches; }
function bgFmt() { return document.body.dataset.format === 'simple' ? 'simple' : 'full'; }
function bgTabIds(fmt) { return BG_TABS[fmt].map(x => x[0]).concat(['preview']); }
function bgTabOf(tab) { const e = BG_TABS[bgFmt()].filter(x => x[0] === tab)[0]; return e ? e[1] : []; }       /* les sections d'un onglet, au format affiché */
function bgSoloIds() { return [].concat.apply([], BG_TABS[bgFmt()].map(x => x[1].length === 1 ? x[1] : [])); }       /* les sections seules dans leur onglet */
/* En mode onglets le repli a son propre état, bg_folds_tabs_v1 (préférence d'écran, hors du fichier de travail, comme bg_folds_v1), tout ouvert par défaut sauf Méta : un geste de l'un ne touche pas l'autre ;
   une section seule dans son onglet est toujours ouverte, sans rien écrire ; ouvrir un onglet n'écrit rien. */
const BG_FOLDS_TABS = 'bg_folds_tabs_v1';
const BG_TAB_DEF = { meta: false };
function bgFoldKey() { return bgTabMode() ? BG_FOLDS_TABS : BG_FOLDS; }
function bgFoldWant(id) {
  if (!bgTabMode()) return uiFoldOpen(BG_FOLDS, id, BG_FOLD_DEF[id]);
  return bgSoloIds().indexOf(id) >= 0 || uiFoldOpen(BG_FOLDS_TABS, id, BG_TAB_DEF[id] !== false);
}
function bgSections() { return Array.prototype.slice.call(document.querySelectorAll('#editor > details.ed-section')); }
function bgFmtSections() { const f = document.body.dataset.format; return bgSections().filter(d => !d.dataset.fmt || d.dataset.fmt === f); }

/* La ligne de résumé d'une section repliée : son premier champ rempli, puis le nombre d'éléments de sa liste principale ; rien si la section est vide */
function bgSectionSum(id) {
  const v = x => (typeof x === 'string' ? x.trim() : '');
  const first = (l, f) => { if (!Array.isArray(l)) return ''; for (const x of l) { const r = v(f ? (x && x[f]) : x); if (r) return r; } return ''; };
  const cnt = (l, k) => (Array.isArray(l) && l.length) ? t('sum.' + k + (l.length === 1 ? '.1' : '.n')).replace('{n}', l.length) : '';
  const m = state.meta || {}, sit = state.sitac || {}, mis = state.mission || {}, rp = state.radioPlan || {};
  switch (id) {
    case 'header': return uiJoin([v(m.operation), v(m.mission), v(m.date), v(m.time)]);
    case 'meta': return uiJoin([v(m.classification) ? t('classif.' + m.classification) : '', v(m.docRef)]);
    case 's-situation': case 'sitac': return uiJoin([first(sit.points), cnt(sit.points, 'pt')]);
    case 's-mission': case 'mission': return uiJoin([first(mis.objectives), cnt(mis.objectives, 'obj')]);
    case 's-coord': case 'radio': return uiJoin([first(rp.items, 'label'), cnt(rp.items, 'item')]);
    case 's-photos': return uiJoin([first(state.photos, 'title'), cnt(state.photos, 'photo')]);
    case 'cover': return v((state.cover || {}).title) || v((state.cover || {}).narrative);
    case 'phases': return uiJoin([first(state.phases, 'title'), cnt(state.phases, 'mission')]);
    case 'roster': return cnt((state.roster || {}).groups, 'group');
    case 'charts': return uiJoin([first(state.charts, 'name'), cnt(state.charts, 'chart')]);
    case 'annexes': return uiJoin([first(state.annexes, 'title'), cnt(state.annexes, 'annexe')]);
    case 'wing': return (wingConfig && wingConfig.wing && JSON.stringify(wingConfig) !== JSON.stringify(DEFAULT_WING_CONFIG)) ? uiJoin([v(wingConfig.wing.name) || v(wingConfig.wing.shortName), cnt(wingConfig.squadrons, 'sq')]) : '';
  }
  return '';
}
/* Les sections que « Tout replier » ordonne : celles du format affiché ; en mode onglets, celles de l'onglet ouvert */
function bgFoldSet() {
  const on = bgFmtSections();
  if (!bgTabMode()) return on;
  const ids = bgTabOf(activeTab);
  return on.filter(d => ids.indexOf(d.dataset.section) >= 0);
}
/* L'icône « Tout replier » à droite de l'en-tête de chaque section ordonnée (une section seule n'en porte pas) */
function bgFoldLabel() {
  const on = bgFoldSet();
  uiFoldAllOff(bgSections().filter(d => on.indexOf(d) < 0).map(d => d.querySelector(':scope > summary')));
  uiFoldAll(on.map(d => d.querySelector(':scope > summary')), { any: on.some(d => d.open), label: uiFoldAllLabel, go: bgFoldAll });
}
function bgFoldAll() {
  const ds = bgFoldSet(), open = !ds.some(d => d.open), map = {};
  ds.forEach(d => { map[d.dataset.section] = open; });
  uiFoldSaveAll(bgFoldKey(), map);
  ds.forEach(d => { if (d.open !== open) d.open = open; });
  bgFoldLabel();
}
/* Les en-têtes : aria-expanded et résumé (replié seulement) ; appelé à l'ouverture, après un chargement, un changement de langue */
function bgFoldRefresh() {
  bgSections().forEach(d => {
    const h = d.querySelector(':scope > summary');
    h.setAttribute('aria-expanded', String(d.open));
    uiSum(h, d.open ? '' : bgSectionSum(d.dataset.section));
  });
  bgFoldLabel();
}
/* Pose l'état de repli du mode en cours (grand écran ou onglets) et les sections seules de leur onglet ; au chargement, au changement de format, au passage de 1 024 px */
function bgFoldApply() {
  bgSections().forEach(d => {
    const o = bgFoldWant(d.dataset.section);
    d.dataset.fold = String(o);
    if (d.open !== o) d.open = o;
  });
  const solo = bgSoloIds();
  uiTabsSolo(bgSections(), bgSections().filter(d => solo.indexOf(d.dataset.section) >= 0));
  bgFoldRefresh();
}
function bgFoldInit() {
  bgFoldApply();
  window.matchMedia('(max-width: 1023.98px)').addEventListener('change', bgFoldApply);
  document.getElementById('editor').addEventListener('toggle', e => {
    const d = e.target;
    if (!d || !d.matches || !d.matches('details.ed-section')) return;
    const id = d.dataset.section;
    if (d.dataset.fold !== String(d.open)) uiFoldSave(bgFoldKey(), id, d.open);       /* un geste, écrit dans l'état du mode en cours */
    d.dataset.fold = String(d.open);
    const h = d.querySelector(':scope > summary');
    h.setAttribute('aria-expanded', String(d.open));
    uiSum(h, d.open ? '' : bgSectionSum(id));
    bgFoldLabel();
  }, true);
}

function setActiveTab(tab) {
  activeTab = tab;
  document.body.dataset.activeTab = tab;
  uiTabsMark(tab);
  bgFoldLabel();       // « Tout replier » suit les sections de l'onglet
  // Reset scroll on tab change
  if (tab === 'preview') {
    document.getElementById('preview-wrap').scrollTop = 0;
    applyPreviewScale();
  } else {
    document.getElementById('editor').scrollTop = 0;
    fitListBoxes(document.getElementById('editor'));       // les cases des listes de la section qui paraît se remesurent
  }
}

function bindTabBar() {
  document.querySelectorAll('.tab-bar button').forEach(b => {
    b.addEventListener('click', () => setActiveTab(b.dataset.tab));
  });
  bgTabsWire();
}
/* les onglets et leurs sections (WAI-ARIA « Tabs »), selon le format affiché : BG_TABS dit ce que montre chaque onglet ; l'aperçu est le sien */
function bgTabsWire() {
  const m = {};
  BG_TABS[bgFmt()].forEach(x => { m[x[0]] = x[1].map(id => document.querySelector('#editor > details.ed-section[data-section="' + id + '"]')); });
  m.preview = [document.getElementById('preview-wrap')];
  uiTabsWire(m);
}

/* ============= WING READ-ONLY PANEL (P1.B) ============= */
/* Renders current wingConfig as read-only info in #wing-ro-info.
   Called on init and on storage event. */
function renderWingReadOnly() {
  const el = document.getElementById('wing-ro-info');
  if (!el) return;
  const w = wingConfig.wing;
  const sqCount = Array.isArray(wingConfig.squadrons) ? wingConfig.squadrons.length : 0;
  const logoHtml = (w.logo && w.logo.startsWith('data:image/'))
    ? '<img src="' + escapeAttr(w.logo) + '" alt="Logo" class="wing-ro-logo">'
    : '';
  el.innerHTML =
    '<div class="wing-ro-row">' + logoHtml +
    '<div class="wing-ro-text">' +
      '<div class="wing-ro-name">' + escapeHtml(w.shortName || '') + '</div>' +
      '<div class="wing-ro-full">' + escapeHtml(w.fullName || '') + '</div>' +
      '<div class="wing-ro-meta">' + escapeHtml(w.id || '') +
        (sqCount ? ' · ' + sqCount + ' ' + t('editor.wing.roSquadrons') : '') +
      '</div>' +
    '</div></div>';
}

/* Storage listener (called once from init()): refresh the wing when HQ writes wing_config_v1. The Wing tab only displays: HQ is where it is set. */
function bindWingStorageEvent() {
  window.addEventListener('storage', function(e) {
    if (e.key === 'wing_config_v1') {
      wingConfig = loadWingConfig();
      applyWingBranding();
      renderWingReadOnly();
    }
  });
}

/* ============= WING BRANDING ============= */
/* Apply wing identity to all dynamic HTML entry-points.
   Must be called:
     - once in init() after loadWingConfig()
     - again after any change to wingConfig (the storage event, when HQ writes it)
   XSS safety: all values from wingConfig pass through escapeHtml / escapeAttr.
   The static HTML contains 'MY WING' placeholders; this function overwrites
   them at DOMContentLoaded so they never appear if wingConfig is loaded. */
/* Le Wing est-il réglé (différent du Wing par défaut) ? Sinon, ni « MY WING » ni son tampon nulle part : le titre de l'aperçu dit « BRIEFING » seul, le tampon de la barre et la ligne de l'aide sont cachés, le tampon de réception dit « HQ ». */
function wingIsSet() { return !!(wingConfig && wingConfig.wing) && JSON.stringify(wingConfig) !== JSON.stringify(DEFAULT_WING_CONFIG); }
function applyWingBranding() {
  const w = wingConfig.wing, set = wingIsSet();
  // <title> — délégué à updateDocTitle() pour intégrer l'i18n (Phase 9)
  updateDocTitle();
  // Tampon de l'escadre dans la barre (le BG l'écrit lui-même ; le titre de la barre est fixe)
  const stampEl = document.querySelector('.mp-wing-stamp-label');
  if (stampEl) { stampEl.textContent = w.shortName; if (stampEl.parentNode) stampEl.parentNode.hidden = !set; }
  // Lateral help block (◆ MY WING ◆)
  const helpLn = document.querySelector('.ui-note[data-wing-label] [data-wing-line]');
  if (helpLn) { helpLn.firstChild.textContent = '◆ ' + w.shortName + ' ◆'; helpLn.hidden = !set; }
}

/* ============= THEME ============= */
/* Le thème graphique est une préférence utilisateur indépendante du wing
   et du briefing. Stocké en localStorage[KEY_THEME] sous forme d'identifiant
   string. 4 valeurs valides : 'cw-nato' (défaut), 'cw-soviet', 'modern-nato',
   'modern-east'. Toute valeur inconnue ou absente → fallback 'cw-nato'. */
const THEME_IDS = ['cw-nato', 'cw-soviet', 'modern-nato', 'modern-east', 'cartes-jour', 'cartes-nuit', 'archives-jour', 'archives-nuit'];

function loadTheme() {
  try {
    const raw = localStorage.getItem(KEY_THEME);
    if (raw && THEME_IDS.indexOf(raw) !== -1) return raw;
  } catch(e) { /* localStorage may be unavailable */ }
  return 'cw-nato';
}

/* Salle des cartes : un changement de thème qui touche l'un des deux thèmes refait la page (structure et mode par défaut) et les titres du panneau. Le shell pose l'attribut lui-même, sans passer par applyTheme. */
let _bgThemeSeen = null;
function bgThemeWatch() {
  _bgThemeSeen = document.body.getAttribute('data-theme');
  new MutationObserver(() => {
    const now = document.body.getAttribute('data-theme'), was = _bgThemeSeen;
    if (now === was) return;
    _bgThemeSeen = now;
    const skins = BG_CARTES.concat(BG_ARCHIVES);
    if (skins.indexOf(was) === -1 && skins.indexOf(now) === -1) return;
    bgeBeforeRedraw();
    applyI18nStatic();
    scheduleReflow();
    bgDispSync();
    bgArRefit();
  }).observe(document.body, { attributes: true, attributeFilter: ['data-theme'] });
  if (document.fonts && document.fonts.addEventListener) document.fonts.addEventListener('loadingdone', () => { if (bgArchives()) { scheduleReflow(); fitListBoxes(document); } });
  bgArRefit();
}

/* Archives : ses polices arrivent avec le thème (le shell les pose dans le cadre de l'outil). La page et les zones de texte sont remesurées quand elles sont prêtes, et les exports les attendent. */
const BG_AR_FONTS = ["400 14px 'Courier Prime'", "700 14px 'Courier Prime'", "800 18px 'Big Shoulders Stencil Display'", "500 14px 'Barlow Condensed'", "600 14px 'Barlow Condensed'"];
function bgArFontsReady() {
  if (!document.fonts || !document.fonts.load) return Promise.resolve();
  return Promise.all(BG_AR_FONTS.map(f => document.fonts.load(f).catch(() => null))).then(() => document.fonts.ready);
}
function bgArRefit() { if (bgArchives()) bgArFontsReady().then(() => { if (bgArchives()) { scheduleReflow(); fitListBoxes(document); } }); }

function applyTheme(themeId) {
  if (THEME_IDS.indexOf(themeId) === -1) themeId = 'cw-nato';
  document.body.dataset.theme = themeId;
  try { localStorage.setItem(KEY_THEME, themeId); }
  catch(e) { /* ignore */ }
  const sel = document.getElementById('theme-select');
  if (sel) sel.value = themeId;
}

/* ============= OVERFLOW DETECTION =============
   Détecte les pages dont le contenu déborde de la hauteur A4 figée (1123px).
   Un bandeau rouge "⚠ Contenu tronqué" est injecté en aperçu uniquement.
   Il disparaît dynamiquement si l'utilisateur supprime du contenu.
   Le MutationObserver surveille #preview — aucun re-check disséminé ailleurs.
   ================================================================ */
/* Seuil de dépassement toléré (px). Doit rester < 28, le padding-bottom du corps de page (renderPreview) :
   scrollHeight − clientHeight compte ce padding, donc tant que le dépassement reste sous 28 px le contenu ne touche pas le pied.
   Partagé par pageFits (pagination) et par le bandeau « Contenu tronqué ». */
const OVERFLOW_THRESHOLD_PX = 16;
let overflowObserver = null;

function detectPageOverflows() {
  const pages = document.querySelectorAll('#preview .page');
  pages.forEach(function(page) {
    let warn = page.querySelector('.p-overflow-warning');
    // scrollHeight mesure le contenu réel même avec overflow:hidden — c'est volontaire
    const overflowsBy = page.scrollHeight - page.clientHeight;
    if (overflowsBy > OVERFLOW_THRESHOLD_PX) {
      if (!warn) {
        warn = document.createElement('div');
        warn.className = 'p-overflow-warning';
        warn.textContent = t('preview.overflowWarning');
        page.appendChild(warn);
      }
    } else {
      if (warn) warn.remove();
    }
  });
}

function initOverflowObserver() {
  const previewEl = document.getElementById('preview');
  if (!previewEl) return;
  if (overflowObserver) overflowObserver.disconnect();
  overflowObserver = new MutationObserver(function() {
    // Debounce 50ms pour éviter le spam sur les mutations en cascade
    clearTimeout(overflowObserver._timer);
    overflowObserver._timer = setTimeout(detectPageOverflows, 50);
  });
  overflowObserver.observe(previewEl, {
    childList: true,
    subtree: true,
    characterData: true,
    attributes: true,
  });
  // Une image qui finit de charger change la hauteur du contenu sans muter le DOM : on re-vérifie
  previewEl.addEventListener('load', function(e) {
    if (!e.target || e.target.tagName !== 'IMG') return;
    clearTimeout(overflowObserver._timer);
    overflowObserver._timer = setTimeout(detectPageOverflows, 50);
  }, true);
  // Première passe immédiate à l'initialisation
  detectPageOverflows();
}

/* ============= BRIEF COMPLET / SIMPLIFIÉ — ÉDITEUR (v2.3.0) ============= */
/* Le mode vit dans l'état (meta.format) ; <body data-format> pilote l'affichage (CSS data-fmt). */
const _metarHome = { parent: null, next: null };

/* Le panneau de l'assistant METAR n'existe qu'une fois (ids fixes) : il est déplacé dans la
   section Coordination en mode simplifié, et remis à sa place d'origine en mode complet. */
function placeMetarPanel(fmt) {
  const panel = document.getElementById('metar-assistant-panel');
  const slot = document.getElementById('s-metar-slot');
  if (!panel || !slot) return;
  if (!_metarHome.parent) { _metarHome.parent = panel.parentNode; _metarHome.next = panel.nextSibling; }
  if (fmt === 'simple') {
    if (panel.parentNode !== slot) slot.appendChild(panel);
  } else if (panel.parentNode !== _metarHome.parent) {
    _metarHome.parent.insertBefore(panel, _metarHome.next);
  }
}

function applyFormatUi() {
  const fmt = (state && state.meta && state.meta.format === 'simple') ? 'simple' : 'full';
  document.body.dataset.format = fmt;
  bgFoldApply();       // l'état de repli, les sections seules de leur onglet et les icônes « Tout replier » suivent le format affiché
  bgTabsWire();
  bgDispSync();
  placeMetarPanel(fmt);
  bgArPanel();
  // l'onglet courant doit exister dans ce format : sinon l'onglet de même place dans l'autre (la 4e : Coord. ↔ Coord. ; la 5e : Photos ↔ Annexes)
  const ids = bgTabIds(fmt);
  if (ids.indexOf(activeTab) < 0) {
    const k = bgTabIds(fmt === 'simple' ? 'full' : 'simple').indexOf(activeTab);
    setActiveTab(ids[k >= 0 ? k : 0]);
  }
}

function renderSimpleEditor() {
  applyFormatUi();
  renderSimpleFlights();
  renderSimpleRadioItems();
  renderPhotosEditor();
}

function setFormat(fmt) {
  if (fmt !== 'full' && fmt !== 'simple') return;
  if (state.meta.format === fmt) return;
  bgeBeforeRedraw();         // une saisie sur place ouverte se valide avant le format
  state.meta.format = fmt;   // seul changement d'état : aucune donnée n'est perdue ni modifiée
  applyFormatUi();
  // rafraîchit l'éditeur du mode qui devient visible (les données ont pu changer dans l'autre)
  document.querySelectorAll('[data-bind]').forEach(input => {
    const v = getByPath(state, input.dataset.bind);
    if (v != null) input.value = v;
  });
  bgDateWarn();
  document.querySelectorAll('[data-list]').forEach(renderList);
  document.querySelectorAll('[data-img-bind]').forEach(refreshImgZone);   // v2.4.0 : la carte est partagée
  renderTargets();                                                       // v2.4.0 : les cibles aussi
  renderAirfields();
  if (fmt === 'simple') {
    renderSimpleFlights();
    renderSimpleRadioItems();
    renderPhotosEditor();
  } else {
    renderPhaseEditor();
    renderRadioPlan();
    renderRoster();
  }
  schedulePreview();
}

function newBlankFlight() {
  return {
    title: '', objective: '', execution: [],
    flightPlan: '', threatLevel: 'low', notes: '', images: [],
    squadron: '', aircraft: '', subgroup: '',
    guestSquadron: { name: '', subgroup: '', aircraft: '' },
    count: '', departure: ''
  };
}

/* Vols = missions de l'état (state.phases) ; les champs propres au mode complet sont conservés. */
/* L'appareil d'un groupe du Standard qui n'a pas d'escadron (phase.aircraft) et celui d'un escadron invité (guestSquadron.aircraft) : la liste des types du jeu, celle de HQ
   (« — Aucun — », Hélicoptères et Avions de GAME_AIRCRAFT_TYPES, puis « Hors jeu de base » : « Autre type (mod)… » ouvre la saisie libre, et une valeur hors table déjà écrite s'y trouve, choisie).
   Rien n'est bloqué : le type reste un texte. SIMPLE_AC.key : la liste dont la saisie libre est ouverte ('p' ou 'g' et le rang du vol). */
const SIMPLE_AC = { key: '', prev: '' };
function simpleAcField(i, isGuest) {
  const key = (isGuest ? 'g' : 'p') + i, labelKey = isGuest ? 'editor.phases.guestAircraft' : 'editor.phases.aircraft';
  const ph = () => state.phases[i];
  const get = () => { const v = isGuest ? (ph().guestSquadron && ph().guestSquadron.aircraft) : ph().aircraft; return typeof v === 'string' ? v : ''; };
  const set = v => {
    if (isGuest) { if (!ph().guestSquadron) ph().guestSquadron = { name: '', subgroup: '', aircraft: '' }; ph().guestSquadron.aircraft = v; }
    else ph().aircraft = v;
  };
  const wrap = document.createElement('div');
  wrap.className = 'ed-field';
  const lab = document.createElement('label');
  lab.textContent = t(labelKey);
  const opt = (v, l, mod) => { const o = document.createElement('option'); o.value = v; o.textContent = l; if (mod) o.setAttribute('data-ac-mod', ''); return o; };
  const focusList = () => setTimeout(() => {
    const s = wrap.querySelector('select'), m = s && TBM.map.get(s);
    if (m && m.btn) m.btn.focus({ preventScroll: true }); else if (s) s.focus({ preventScroll: true });
  }, 0);
  const paintList = () => {
    wrap.innerHTML = '';
    wrap.appendChild(lab);
    const cur = get(), off = cur.trim() !== '' && !gameAircraftIsType(cur);
    const sel = document.createElement('select');
    sel.className = 'fl-ac-sel';
    sel.setAttribute('data-search', '');
    sel.setAttribute('aria-label', t(labelKey));
    sel.appendChild(opt('', t('select.noAircraft')));
    [['editor.wing.ac.helis', GAME_AIRCRAFT_TYPES.helicopters], ['editor.wing.ac.planes', GAME_AIRCRAFT_TYPES.planes]].forEach(g => {
      const og = document.createElement('optgroup');
      og.label = t(g[0]);
      g[1].forEach(ty => og.appendChild(opt(ty, gameAircraftName(ty))));
      sel.appendChild(og);
    });
    const ogMod = document.createElement('optgroup');
    ogMod.label = t('editor.wing.ac.mods');
    if (off) ogMod.appendChild(opt(cur, cur, true));
    const other = opt('__other__', t('editor.wing.ac.other'));
    other.setAttribute('data-keep', '');
    ogMod.appendChild(other);
    sel.appendChild(ogMod);
    wrap.appendChild(sel);
    sel.value = cur.trim() === '' ? '' : cur;
    sel.addEventListener('change', () => {
      if (sel.value === '__other__') { SIMPLE_AC.key = key; SIMPLE_AC.prev = get(); paintInput(); return; }
      const stale = !!sel.querySelector('option[data-ac-mod]') && !sel.options[sel.selectedIndex].hasAttribute('data-ac-mod');       // la valeur hors jeu de base qu'on quitte ne reste pas dans la liste
      set(sel.value);
      schedulePreview();
      if (stale) { paintList(); focusList(); }
    });
  };
  const paintInput = () => {
    wrap.innerHTML = '';
    wrap.appendChild(lab);
    const inp = document.createElement('input');
    inp.type = 'text'; inp.maxLength = 60; inp.autocomplete = 'off'; inp.spellcheck = false;
    inp.className = 'fl-ac-other';
    inp.setAttribute('aria-label', t(labelKey));
    inp.placeholder = t('editor.wing.ac.modPh');
    const cur = get();
    inp.value = cur.trim() !== '' && !gameAircraftIsType(cur) ? cur : '';
    wrap.appendChild(inp);
    let done = false;
    const leave = cancel => {       // un texte saisi vaut Entrée, un champ vide ou Échap rend la liste telle qu'elle était ; la liste reprend la place du champ sur place
      if (done) return;
      done = true;
      SIMPLE_AC.key = '';
      if (cancel) set(SIMPLE_AC.prev); else set(inp.value.trim());
      schedulePreview();
      paintList();
    };
    inp.addEventListener('input', () => { set(inp.value); schedulePreview(); });
    inp.addEventListener('keydown', e => {
      if (e.key === 'Enter') { e.preventDefault(); leave(false); focusList(); }
      else if (e.key === 'Escape') { e.preventDefault(); leave(true); focusList(); }
    });
    inp.addEventListener('blur', () => leave(false));
    setTimeout(() => inp.focus({ preventScroll: true }), 0);
  };
  if (SIMPLE_AC.key === key) paintInput(); else paintList();
  return wrap;
}

function renderSimpleFlights() {
  const list = document.getElementById('s-flights-list');
  if (!list) return;
  list.innerHTML = '';
  const phases = Array.isArray(state.phases) ? state.phases : [];
  if (phases.length === 0) {
    const empty = document.createElement('div');
    empty.className = 'phase-empty';
    empty.textContent = t('editor.simple.noFlights');
    list.appendChild(empty);
    return;
  }

  const sqOptions = [`<option value="">${t('select.noSquadron')}</option>`]
    .concat(wingConfig.squadrons.map(s => {
      const aircraftLabel = s.aircraft.map(gameAircraftName).join(' / ');
      return `<option value="${escapeAttr(s.id)}">${escapeHtml(s.id)} ${escapeHtml(s.callsign)} — ${escapeHtml(aircraftLabel)}</option>`;
    }))
    .concat([`<option value="__guest__">${t('editor.phases.guestOption')}</option>`])
    .join('');

  phases.forEach((ph, i) => {
    const isGuest = ph.squadron === '__guest__';
    const selectedSq = isGuest ? null : getSquadron(ph.squadron);
    const showAircraft = !isGuest && selectedSq && selectedSq.aircraft.length > 1;
    const g = ph.guestSquadron || { name: '', subgroup: '', aircraft: '' };
    const n = parseInt(ph.count, 10);

    const noSq = !isGuest && !selectedSq;       // un groupe sans escadron choisit son appareil dans la liste du jeu
    const aircraftHtml = showAircraft ? `
      <div class="ed-field"><label>${t('editor.phases.aircraft')}</label>
        <select class="fl-aircraft">${selectedSq.aircraft.map(a => `<option value="${escapeAttr(a)}">${escapeHtml(gameAircraftName(a))}</option>`).join('')}</select>
      </div>` : (noSq ? '<div data-ac-slot="p"></div>' : '');
    const guestHtml = isGuest ? `
      <div class="ed-guest-fields">
        <div class="ed-field"><label>${t('editor.phases.guestName')}</label>
          <input class="fl-g-name" type="text" value="${escapeAttr(g.name)}" placeholder="${escapeAttr(t('placeholder.guestName'))}"></div>
        <div class="ed-field"><label>${t('editor.phases.guestSub')}</label>
          <input class="fl-g-sub" type="text" value="${escapeAttr(g.subgroup)}" placeholder="${escapeAttr(t('placeholder.guestSub'))}"></div>
        <div data-ac-slot="g"></div>
      </div>` : '';

    const card = document.createElement('div');
    card.className = 'ed-img-card';
    card.innerHTML = `
      <div class="ed-img-card-num">${t('editor.simple.flightNum')} ${i + 1}</div>
      <div class="ed-card-bar">
        <button type="button" class="ed-btn-icon neutral" data-fl="up" title="${escapeAttr(t('editor.simple.up'))}" aria-label="${escapeAttr(t('editor.simple.up'))}" ${i === 0 ? 'disabled' : ''}>↑</button>
        <button type="button" class="ed-btn-icon neutral" data-fl="down" title="${escapeAttr(t('editor.simple.down'))}" aria-label="${escapeAttr(t('editor.simple.down'))}" ${i === phases.length - 1 ? 'disabled' : ''}>↓</button>
        <button type="button" class="ed-btn-icon" data-fl="rm" title="${escapeAttr(t('editor.imgCard.remove'))}" aria-label="${escapeAttr(t('editor.imgCard.remove'))}">×</button>
      </div>
      <div class="ed-field"><label>${t('simple.task')}</label>
        <input class="fl-title" type="text" value="${escapeAttr(ph.title || '')}"></div>
      <div class="ed-field"><label>${t('editor.phases.squadron')}</label>
        <select class="fl-squadron">${sqOptions}</select></div>
      ${guestHtml}
      ${aircraftHtml}
      <div class="ed-field"><label>${t('editor.phases.subgroup')} <span class="ed-label-hint">${t('editor.phases.subgroupHint')}</span></label>
        <input class="fl-subgroup" type="text" value="${escapeAttr(ph.subgroup || '')}" placeholder="${escapeAttr(t('placeholder.subgroup'))}"></div>
      <div class="ed-field-row">
        <div class="ed-field"><label>${t('editor.simple.count')}</label>
          <input class="fl-count" type="number" min="1" step="1" value="${(Number.isInteger(n) && n >= 1) ? n : ''}"></div>
        <div class="ed-field"><label>${t('simple.departure')}</label>
          <input class="fl-departure" type="text" value="${escapeAttr(ph.departure || '')}"></div>
      </div>
    `;
    const acSlot = card.querySelector('[data-ac-slot]');
    if (acSlot) acSlot.replaceWith(simpleAcField(i, isGuest));
    list.appendChild(card);

    card.querySelector('.fl-squadron').value = ph.squadron || '';
    const acSel = card.querySelector('.fl-aircraft');
    if (acSel) acSel.value = ph.aircraft || selectedSq.aircraft[0];

    const bindText = (sel, fn) => {
      const el = card.querySelector(sel);
      if (el) el.addEventListener('input', () => { fn(el.value); schedulePreview(); });
    };
    card.querySelector('.fl-title').dataset.bgf = 'phases.' + i + '.title';       /* le chemin de la valeur : la saisie sur place retrouve ce champ */
    card.querySelector('.fl-departure').dataset.bgf = 'phases.' + i + '.departure';
    bindText('.fl-title', v => { state.phases[i].title = v; });
    bindText('.fl-subgroup', v => { state.phases[i].subgroup = v; });
    bindText('.fl-departure', v => { state.phases[i].departure = v; });
    const guest = () => state.phases[i].guestSquadron ||
      (state.phases[i].guestSquadron = { name: '', subgroup: '', aircraft: '' });
    bindText('.fl-g-name', v => { guest().name = v; });
    bindText('.fl-g-sub', v => { guest().subgroup = v; });

    const countEl = card.querySelector('.fl-count');
    countEl.addEventListener('input', () => {
      const c = parseInt(countEl.value, 10);
      state.phases[i].count = (Number.isInteger(c) && c >= 1) ? c : '';
      schedulePreview();
    });
    countEl.addEventListener('change', () => { countEl.value = state.phases[i].count === '' ? '' : state.phases[i].count; });

    card.querySelector('.fl-squadron').addEventListener('change', e => {
      const p = state.phases[i];
      const newSqId = e.target.value;
      p.squadron = newSqId;
      SIMPLE_AC.key = '';
      if (newSqId === '__guest__') {
        if (!p.guestSquadron) p.guestSquadron = { name: '', subgroup: '', aircraft: '' };
        p.aircraft = '';
      } else {
        const newSq = getSquadron(newSqId);
        if (!newSq) p.aircraft = '';
        else if (newSq.aircraft.length === 1) p.aircraft = newSq.aircraft[0];
        else if (!newSq.aircraft.includes(p.aircraft)) p.aircraft = newSq.aircraft[0];
      }
      renderSimpleFlights(); schedulePreview();
    });
    if (acSel) acSel.addEventListener('change', e => { state.phases[i].aircraft = e.target.value; schedulePreview(); });

    card.querySelector('[data-fl="up"]').addEventListener('click', () => {
      if (i === 0) return;
      [state.phases[i - 1], state.phases[i]] = [state.phases[i], state.phases[i - 1]];
      renderSimpleFlights(); schedulePreview();
    });
    card.querySelector('[data-fl="down"]').addEventListener('click', () => {
      if (i >= state.phases.length - 1) return;
      [state.phases[i + 1], state.phases[i]] = [state.phases[i], state.phases[i + 1]];
      renderSimpleFlights(); schedulePreview();
    });
    card.querySelector('[data-fl="rm"]').addEventListener('click', () => {
      askConfirm({ title: t('confirm.deletePhase.title').replace('{n}', i + 1), text: t('confirm.deletePhase.text'), verb: t('ui.verb.delete'), danger: true }).then(ok => {
        if (!ok || !state.phases[i]) return;
        state.phases.splice(i, 1);
        renderSimpleFlights(); schedulePreview();
      });
    });
  });
}

/* Fréquences globales (radioPlan.items), sans la case « afficher à l'aperçu ». */
function renderSimpleRadioItems() {
  const list = document.getElementById('s-radio-items-list');
  if (!list) return;
  list.innerHTML = '';
  ensureRadioPlanShape();
  const items = state.radioPlan.items;
  items.forEach((it, i) => {
    const row = document.createElement('div');
    row.className = 'ed-radio-item-row s-row';
    row.innerHTML = `
      <input type="text" data-ri-label placeholder="${escapeAttr(t('editor.radio.labelEx'))}">
      <input type="text" data-ri-freq placeholder="${escapeAttr(t('editor.radio.freqLabel'))}">
      <select data-ri-mod>
        <option value="AM">AM</option>
        <option value="FM">FM</option>
      </select>
      <button type="button" class="ed-btn-icon" data-ri-rm aria-label="${escapeAttr(t('editor.imgCard.remove'))}">×</button>
      <div class="s-sub">
        <span class="s-sub-mark" aria-hidden="true">↳</span>
        <input type="text" data-ri-radio placeholder="${escapeAttr(t('editor.radio.radioName'))}" aria-label="${escapeAttr(t('editor.radio.radioName'))}">
        <input type="text" data-ri-ch placeholder="${escapeAttr(t('editor.radio.chLabel'))}" aria-label="${escapeAttr(t('editor.radio.chLabel'))}">
      </div>
    `;
    row.querySelector('[data-ri-label]').value = it.label || '';
    row.querySelector('[data-ri-freq]').value = it.frequency || '';
    row.querySelector('[data-ri-mod]').value = it.modulation || 'AM';
    row.querySelector('[data-ri-radio]').value = it.radio || '';
    row.querySelector('[data-ri-ch]').value = it.channel || '';
    [['[data-ri-label]', 'label'], ['[data-ri-freq]', 'frequency'], ['[data-ri-mod]', 'modulation'], ['[data-ri-radio]', 'radio'], ['[data-ri-ch]', 'channel']].forEach(([q, k]) => { row.querySelector(q).dataset.bgf = 'radioPlan.items.' + i + '.' + k; });
    row.querySelector('[data-ri-radio]').addEventListener('input', e => { items[i].radio = e.target.value; schedulePreview(); });
    row.querySelector('[data-ri-ch]').addEventListener('input', e => { items[i].channel = e.target.value; schedulePreview(); });
    row.querySelector('[data-ri-label]').addEventListener('input', e => { items[i].label = e.target.value; schedulePreview(); });
    row.querySelector('[data-ri-freq]').addEventListener('input', e => { items[i].frequency = e.target.value; schedulePreview(); });
    row.querySelector('[data-ri-mod]').addEventListener('change', e => { items[i].modulation = e.target.value; schedulePreview(); });
    row.querySelector('[data-ri-rm]').addEventListener('click', () => {
      const removedId = items[i].id;
      items.splice(i, 1);
      // même nettoyage que l'éditeur du mode complet : plus de référence vers l'item supprimé
      state.radioPlan.aircraftPlans.forEach(ap => {
        (ap.radios || []).forEach(r => {
          (r.channels || []).forEach(ch => { if (ch.itemId === removedId) ch.itemId = ''; });
        });
      });
      renderSimpleRadioItems(); schedulePreview();
    });
    list.appendChild(row);
  });
  if (items.length === 0) {
    const empty = document.createElement('div');
    empty.className = 'phase-empty';
    empty.textContent = t('editor.radio.addItem');
    list.appendChild(empty);
  }
}

/* Photos du brief simplifié : state.photos = [{ title, img, caption }] */
function renderPhotosEditor() {
  const listEl = document.getElementById('s-photos-list');
  if (!listEl) return;
  listEl.innerHTML = '';
  const photos = Array.isArray(state.photos) ? state.photos : [];
  if (photos.length === 0) {
    const empty = document.createElement('div');
    empty.className = 'phase-empty';
    empty.textContent = t('editor.simple.noPhotos');
    listEl.appendChild(empty);
    return;
  }

  photos.forEach((ph, k) => {
    const card = document.createElement('div');
    card.className = 'ed-img-card';
    card.innerHTML = `
      <div class="ed-img-card-num">${t('editor.simple.photoNum')} ${k + 1}</div>
      <div class="ed-card-bar">
        <button type="button" class="ed-btn-icon neutral" data-ph="up" title="${escapeAttr(t('editor.simple.up'))}" aria-label="${escapeAttr(t('editor.simple.up'))}" ${k === 0 ? 'disabled' : ''}>↑</button>
        <button type="button" class="ed-btn-icon neutral" data-ph="down" title="${escapeAttr(t('editor.simple.down'))}" aria-label="${escapeAttr(t('editor.simple.down'))}" ${k === photos.length - 1 ? 'disabled' : ''}>↓</button>
        <button type="button" class="ed-btn-icon" data-ph="rm" title="${escapeAttr(t('editor.imgCard.remove'))}" aria-label="${escapeAttr(t('editor.imgCard.remove'))}">×</button>
      </div>
      <div class="ed-field"><label>${t('editor.annexes.titleLabel')}</label>
        <input type="text" class="ph-title" value="${escapeAttr(ph.title)}"></div>
      <div class="ed-field">
        <label>${t('editor.image.label')}</label>
        <label class="ed-img-zone ${ph.img ? 'has-img' : ''}" data-photo-zone="${k}">
          <input type="file" accept="image/*">
          ${ph.img
            ? `<img src="${ph.img}" alt="Photo ${k + 1}">`
            : `<span class="img-text">${t('editor.imgZone.tapShort')}</span>`}
          ${ph.img ? `<button type="button" class="img-rm">×</button>` : ''}
        </label>
      </div>
      <div class="ed-field"><label>${t('editor.annexes.captionLabel')}</label>
        <textarea class="ph-caption" rows="2">${escapeHtml(ph.caption)}</textarea></div>
    `;
    listEl.appendChild(card);

    card.querySelector('.ph-title').dataset.bgf = 'photos.' + k + '.title';       /* le chemin de la valeur : la saisie sur place retrouve ce champ */
    card.querySelector('.ph-caption').dataset.bgf = 'photos.' + k + '.caption';
    card.querySelector('.ph-title').addEventListener('input', e => { state.photos[k].title = e.target.value; schedulePreview(); });
    card.querySelector('.ph-caption').addEventListener('input', e => { state.photos[k].caption = e.target.value; schedulePreview(); });

    card.querySelector('[data-ph="up"]').addEventListener('click', () => {
      if (k === 0) return;
      [state.photos[k - 1], state.photos[k]] = [state.photos[k], state.photos[k - 1]];
      renderPhotosEditor(); schedulePreview();
    });
    card.querySelector('[data-ph="down"]').addEventListener('click', () => {
      if (k >= state.photos.length - 1) return;
      [state.photos[k + 1], state.photos[k]] = [state.photos[k], state.photos[k + 1]];
      renderPhotosEditor(); schedulePreview();
    });
    card.querySelector('[data-ph="rm"]').addEventListener('click', () => {
      state.photos.splice(k, 1);
      renderPhotosEditor(); schedulePreview();
    });

    const zone = card.querySelector('[data-photo-zone]');
    zone.querySelector('input[type="file"]').addEventListener('change', async e => {
      const f = e.target.files[0];
      if (!f) return;
      showToast(t('toast.imageCompressing'));
      try {
        const { dataUrl } = await compressImageFile(f);
        state.photos[k].img = dataUrl;
        renderPhotosEditor();
        schedulePreview();
        showToast(t('toast.imageLoaded'), { type: 'ok' });
      } catch (err) {
        imageFailToast(err);
      }
      e.target.value = '';
    });
    const rmImg = zone.querySelector('.img-rm');
    if (rmImg) {
      rmImg.addEventListener('click', e => {
        e.preventDefault();
        e.stopPropagation();
        state.photos[k].img = '';
        renderPhotosEditor();
        schedulePreview();
      });
    }
  });
}

/* v2.4.0 — Cibles : state.mission.targets = [{ num, nature, position, remark }].
   Un composant, deux conteneurs (#s-targets-list du brief simplifié, #targets-list du brief complet) :
   chacun rejoue le même rendu, et la liste est la même dans les deux formats. */
const TARGET_FIELDS = [
  ['num', 'editor.targets.num'],
  ['nature', 'editor.targets.nature'],
  ['position', 'editor.targets.position'],
  ['remark', 'editor.targets.remark']
];

function renderTargets() {
  const containers = ['s-targets-list', 'targets-list']
    .map(id => document.getElementById(id)).filter(Boolean);
  if (!containers.length) return;
  if (!state.mission) state.mission = {};
  if (!Array.isArray(state.mission.targets)) state.mission.targets = [];
  const targets = state.mission.targets;
  containers.forEach(list => {
    list.innerHTML = '';
    if (targets.length === 0) {
      const empty = document.createElement('div');
      empty.className = 'phase-empty';
      empty.textContent = t('editor.targets.empty');
      list.appendChild(empty);
      return;
    }
    targets.forEach((tg, i) => {
      const row = document.createElement('div');
      row.className = 'ed-target-row';
      row.innerHTML = TARGET_FIELDS.map(([k, key]) =>
        `<input type="text" data-tg="${k}" placeholder="${escapeAttr(t(key))}" aria-label="${escapeAttr(t(key))}">`
      ).join('') +
        `<button type="button" class="ed-btn-icon" data-tg-rm aria-label="${escapeAttr(t('editor.imgCard.remove'))}">×</button>`;
      TARGET_FIELDS.forEach(([k]) => {
        const inp = row.querySelector(`[data-tg="${k}"]`);
        inp.value = tg[k] || '';
        inp.dataset.bgf = 'mission.targets.' + i + '.' + k;       /* le chemin de la valeur : la saisie sur place retrouve ce champ */
        inp.addEventListener('input', () => { targets[i][k] = inp.value; schedulePreview(); });
      });
      row.querySelector('[data-tg-rm]').addEventListener('click', () => {
        targets.splice(i, 1);
        renderTargets(); schedulePreview();
      });
      list.appendChild(row);
    });
  });
}

function addTarget() {
  if (!state.mission) state.mission = {};
  if (!Array.isArray(state.mission.targets)) state.mission.targets = [];
  state.mission.targets.push({
    num: 'T' + (state.mission.targets.length + 1),
    nature: '', position: '', remark: ''
  });
  renderTargets(); schedulePreview();
}

function bindSimpleEvents() {
  document.getElementById('s-flight-add').addEventListener('click', () => {
    if (!Array.isArray(state.phases)) state.phases = [];
    state.phases.push(newBlankFlight());
    renderSimpleFlights(); schedulePreview();
  });
  document.getElementById('s-photo-add').addEventListener('click', () => {
    if (!Array.isArray(state.photos)) state.photos = [];
    state.photos.push({ title: '', img: '', caption: '' });
    renderPhotosEditor(); schedulePreview();
  });
  document.getElementById('s-radio-item-add').addEventListener('click', () => {
    ensureRadioPlanShape();
    const checkedCount = state.radioPlan.items.filter(it => it.showOnOverview).length;
    state.radioPlan.items.push({
      id: genId('it'), label: '', frequency: '', modulation: 'AM',
      showOnOverview: checkedCount < 6
    });
    renderSimpleRadioItems(); schedulePreview();
  });
  document.getElementById('s-airfield-add').addEventListener('click', () => {
    if (!state.mission.farp) state.mission.farp = [];
    state.mission.farp.push({ icao: '', name: '', isFarp: false, rwy: '', atc: false });
    renderAirfields(); schedulePreview();
  });
  document.getElementById('s-metar-assistant-btn').addEventListener('click', () => { openMetarAssistant(); });
  document.getElementById('s-target-add').addEventListener('click', addTarget);
  document.getElementById('target-add').addEventListener('click', addTarget);
}

/* ============= INIT ============= */
function revealInToolbar(bar, el) {
  if (!bar || !el || bar.scrollWidth <= bar.clientWidth) return;
  const b = bar.getBoundingClientRect();
  const r = el.getBoundingClientRect();
  if (r.left < b.left) bar.scrollLeft += r.left - b.left - 8;
  else if (r.right > b.right) bar.scrollLeft += r.right - b.right + 8;
}

function initToolbarScroll() {
  const bar = document.querySelector('.toolbar');
  if (!bar) return;
  const update = () => {
    const max = bar.scrollWidth - bar.clientWidth;
    bar.classList.toggle('fade-l', bar.scrollLeft > 1);
    bar.classList.toggle('fade-r', bar.scrollLeft < max - 1);
  };
  const child = t => { while (t && t.parentNode !== bar) t = t.parentNode; return t; };
  bar.addEventListener('scroll', update, { passive: true });
  // Un appui sur un contrôle partiellement visible le ramène entier dans la vue, puis l'active
  bar.addEventListener('click', e => revealInToolbar(bar, child(e.target)), true);
  bar.addEventListener('focusin', e => revealInToolbar(bar, child(e.target)));
  // Molette verticale → défilement horizontal
  bar.addEventListener('wheel', e => {
    if (bar.scrollWidth <= bar.clientWidth) return;
    if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) { bar.scrollLeft += e.deltaY; e.preventDefault(); }
  }, { passive: false });
  window.addEventListener('resize', update);
  if (window.ResizeObserver) new ResizeObserver(update).observe(bar);
  // Le shell ajoute son bouton de retour et son tampon après le chargement ; les étapes de la barre (tb-st1…6) passent par des classes : le fondu suit aussi les attributs
  new MutationObserver(update).observe(bar, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['hidden', 'class', 'style', 'disabled'] });
  update();
}

/* ============= LE MENU « AFFICHAGE » (lot mp-ui-disposition-b) =============
   Même composant et même aspect que les listes de la barre (tbm-panel dsp-panel) et que le menu du Route Planner et du Datacard Generator :
   un seul menu ouvert à la fois, avec les listes de la barre. Le panneau reste ouvert quand on choisit un format. */
const MENU_TRIG = '.tbm-trigger, #btn-display';
const MN = { cur: null, bound: false };

function mnClose(refocus) {
  const m = MN.cur;
  if (!m) return;
  MN.cur = null;
  if (m.panel) m.panel.remove();
  m.btn.classList.remove('dsp-open');
  m.btn.setAttribute('aria-expanded', 'false');
  if (refocus) m.btn.focus({ preventScroll: true });
}

function mnPlace(m) {
  const r = m.btn.getBoundingClientRect(), p = m.panel;
  const vw = document.documentElement.clientWidth, vh = window.innerHeight;
  const top = r.bottom + 4;
  m.x0 = r.left; m.y0 = r.top;
  p.style.minWidth = Math.min(240, vw - 16) + 'px';
  p.style.top = top + 'px';
  p.style.maxHeight = Math.max(60, Math.min(0.8 * vh, 600, vh - top - 8)) + 'px';
  const w = p.getBoundingClientRect().width;
  let left = r.left;
  if (left + w > vw - 8) left = vw - 8 - w;
  if (left < 8) left = 8;
  p.style.left = left + 'px';
}

/* o : { items, choose } (une ligne par geste ; le menu se ferme avant choose) ou { build(ul), click(e), rows, cls } (un panneau qui reste ouvert) ;
   items : { k, label, hint? } (comme au Datacard Generator) */
function mnOpen(btn, id, label, o) {
  if (MN.cur) mnClose(false);
  if (TBM.cur) tbmClose(false);
  const ul = document.createElement('div');
  ul.className = 'tbm-panel dsp-panel mn-panel' + (o.cls ? ' ' + o.cls : '');
  ul.id = id;
  ul.setAttribute('role', 'menu');
  ul.setAttribute('aria-label', label);
  ul.tabIndex = -1;
  if (o.build) o.build(ul);
  else o.items.forEach(it => {
    const row = document.createElement('div');
    row.className = 'tbm-opt dsp-opt mn-opt';
    row.setAttribute('role', 'menuitem');
    row.tabIndex = -1;
    row.setAttribute('data-k', it.k);
    const txt = document.createElement('span');
    txt.className = 'tbm-txt';
    txt.textContent = it.label;
    row.appendChild(txt);
    if (it.hint) { const h = document.createElement('span'); h.className = 'ui-note mn-hint'; h.textContent = it.hint; row.appendChild(h); }
    ul.appendChild(row);
  });
  document.body.appendChild(ul);
  const m = { btn: btn, panel: ul, x0: 0, y0: 0, rows: o.rows || '.mn-opt:not([aria-disabled="true"])' };
  MN.cur = m;
  ul.addEventListener('click', o.click || (e => {
    const row = e.target.closest ? e.target.closest('.mn-opt') : null;
    if (!row) return;
    const k = row.getAttribute('data-k');
    mnClose(false);
    btn.focus({ preventScroll: true });
    o.choose(k, btn);
  }));
  ul.addEventListener('keydown', mnKey);
  btn.classList.add('dsp-open');
  btn.setAttribute('aria-expanded', 'true');
  btn.setAttribute('aria-controls', id);
  mnPlace(m);
  const cur = ul.querySelector('[aria-checked="true"]');
  (cur || ul).focus({ preventScroll: true });
}

function mnKey(e) {
  const m = MN.cur;
  if (!m) return;
  const rows = Array.prototype.slice.call(m.panel.querySelectorAll(m.rows));
  const cur = rows.indexOf(document.activeElement);
  const go = k => { if (rows[k]) rows[k].focus({ preventScroll: true }); };
  const k = e.key;
  if (k === 'ArrowDown' || k === 'ArrowRight') { e.preventDefault(); go(cur < 0 ? 0 : Math.min(rows.length - 1, cur + 1)); }
  else if (k === 'ArrowUp' || k === 'ArrowLeft') { e.preventDefault(); go(cur < 0 ? rows.length - 1 : Math.max(0, cur - 1)); }
  else if (k === 'Home') { e.preventDefault(); go(0); }
  else if (k === 'End') { e.preventDefault(); go(rows.length - 1); }
  else if ((k === 'Enter' || k === ' ') && cur >= 0) { e.preventDefault(); rows[cur].click(); }
  else if (k === 'Escape') { e.preventDefault(); e.stopPropagation(); mnClose(true); }
  else if (k === 'Tab') mnClose(true);
}

/* Un toucher ou un clic hors du menu et de son bouton le ferme, sans agir ailleurs (le clic qui suit est avalé) */
function mnOutside(e) {
  const m = MN.cur;
  if (!m) return;
  const t = e.target;
  if (m.panel.contains(t) || m.btn.contains(t)) return;
  const other = t && t.closest ? (t.closest(MENU_TRIG) || uiDirectBtn(t)) : null;
  mnClose(false);
  if (other) return;
  tbmSwallowNext();
}

function mnBind() {
  if (MN.bound) return;
  MN.bound = true;
  document.addEventListener('pointerdown', mnOutside, true);
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && MN.cur) { e.preventDefault(); mnClose(true); } });
  window.addEventListener('resize', () => mnClose(false));
  window.addEventListener('blur', () => mnClose(false));
  window.addEventListener('scroll', e => {
    const m = MN.cur;
    if (!m || (e.target && e.target.nodeType && m.panel.contains(e.target))) return;
    const r = m.btn.getBoundingClientRect();
    if (Math.abs(r.left - m.x0) > 0.5 || Math.abs(r.top - m.y0) > 0.5) mnClose(false);
  }, true);
  const dsp = document.getElementById('btn-display');
  dsp.addEventListener('click', () => { if (MN.cur && MN.cur.btn === dsp) mnClose(false); else bgDisplayOpen(dsp); });
  dsp.addEventListener('keydown', e => { if (e.key === 'ArrowDown' && !MN.cur) { e.preventDefault(); bgDisplayOpen(dsp); } });
}

/* « Ouvrir… » (lot mp-lde-fichiers) : le travail entier, comme l'accueil ; un briefing seul et les gabarits se prennent dans la section 01 EN-TÊTE */

/* « Affichage ▾ » : le format du brief, Standard · Avancé (state.meta.format : 'simple' · 'full'), et sa note */
function bgFmtMark(b, on) { b.classList.toggle('on', on); b.setAttribute('aria-checked', on ? 'true' : 'false'); b.setAttribute('aria-pressed', on ? 'true' : 'false'); }

/* Le point ambre : format Avancé ; le panneau ouvert suit */
function bgDispSync() {
  const fmt = (state && state.meta && state.meta.format === 'simple') ? 'simple' : 'full';
  const dot = document.getElementById('dsp-dot');
  if (dot) dot.hidden = fmt === 'simple';
  const m = MN.cur;
  if (!m || m.btn.id !== 'btn-display') return;
  m.panel.querySelectorAll('[data-format]').forEach(b => bgFmtMark(b, b.getAttribute('data-format') === fmt));
  const md = bgIsNight() ? 'night' : 'day';
  m.panel.querySelectorAll('[data-mode]').forEach(b => bgFmtMark(b, b.getAttribute('data-mode') === md));
}

function bgDisplayBuild(ul) {
  const h = document.createElement('div');
  h.className = 'tbm-head';
  h.setAttribute('role', 'presentation');
  h.textContent = t('dsp.format');
  ul.appendChild(h);
  const blk = document.createElement('div');
  blk.className = 'dsp-block';
  const sg = document.createElement('span');
  sg.className = 'dsp-seg';
  sg.setAttribute('role', 'radiogroup');
  sg.setAttribute('aria-label', t('dsp.format'));
  [['simple', 'dsp.format.standard'], ['full', 'dsp.format.advanced']].forEach(o => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'tb-btn';
    b.setAttribute('role', 'radio');
    b.setAttribute('data-format', o[0]);
    b.tabIndex = -1;
    b.textContent = t(o[1]);
    sg.appendChild(b);
  });
  blk.appendChild(sg);
  ul.appendChild(blk);
  const n = document.createElement('p');
  n.className = 'ui-note dsp-note';
  n.textContent = t('dsp.format.note');
  ul.appendChild(n);
  /* l'aperçu et l'export : Jour | Nuit (state.meta.mode), le même segment que le format */
  const mh = document.createElement('div');
  mh.className = 'tbm-head';
  mh.setAttribute('role', 'presentation');
  mh.textContent = t('dsp.mode');
  ul.appendChild(mh);
  const mb = document.createElement('div');
  mb.className = 'dsp-block';
  const ms = document.createElement('span');
  ms.className = 'dsp-seg';
  ms.setAttribute('role', 'radiogroup');
  ms.setAttribute('aria-label', t('dsp.mode'));
  [['day', 'dsp.mode.day'], ['night', 'dsp.mode.night']].forEach(o => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'tb-btn';
    b.setAttribute('role', 'radio');
    b.setAttribute('data-mode', o[0]);
    b.tabIndex = -1;
    b.textContent = t(o[1]);
    ms.appendChild(b);
  });
  mb.appendChild(ms);
  ul.appendChild(mb);
}

function bgDisplayOpen(btn) {
  mnOpen(btn, 'dsp-panel', t('toolbar.display'), {
    build: bgDisplayBuild,
    rows: '.dsp-seg .tb-btn',
    cls: 'dsp-bg',
    click: e => {
      const md = e.target.closest ? e.target.closest('button[data-mode]') : null;      // avant le format : le body porte lui-même data-format, que closest('[data-format]') trouverait en dernier recours
      if (md) { setMode(md.getAttribute('data-mode')); return; }
      const b = e.target.closest ? e.target.closest('[data-format]') : null;
      if (b) setFormat(b.getAttribute('data-format'));
    }
  });
  bgDispSync();
}

@@TBM_JS@@
@@INSCRITS_BLOCK@@

function formListLabel(sel) {
  if (sel.hasAttribute('data-ri-mod') || sel.hasAttribute('data-ch-mod')) return t('select.modulation');
  if (sel.hasAttribute('data-ch-item')) return t('select.radioItem');
  if (sel.hasAttribute('data-r-name')) return t('editor.radio.radioName');
  const f = sel.closest('.ed-field, .metar-field'), l = f && f.querySelector('label');
  return l ? l.textContent.trim() : '';
}

/* Le toast se pose au-dessus de la barre d'onglets du bas : toastPlace() et initToastPlace(), dans le bloc d'interface commun (ui_block.py) */

function init() {
  initLang();                          // Phase 9 — lire la langue avant tout
  applyTheme(loadTheme());             // poser le thème AVANT le branding (cf. brief E)
  bgThemeWatch();                      // le shell pose data-theme sur le body sans passer par applyTheme : la page et les titres suivent
  wingConfig = loadWingConfig();
  loadState();
  applyWingBranding();
  renderWingReadOnly();  // P1.B — panneau wing read-only
  applyI18nStatic();                   // Phase 9 — peupler les data-i18n (Étape B)
  updateFlagButton();                  // Phase 9 — afficher le bon drapeau
  TBM.cfg = { others: () => mnClose(false), trig: MENU_TRIG };       // ce que ce module ajoute à la liste commune : le menu d'affichage se ferme avec elle
  initToolbarMenus([['theme-select', () => t('toolbar.theme.tooltip')]]);   // les listes de la barre au thème de l'interface
  mnBind();   // le menu « Affichage »
  initFormMenus(formListLabel);   // les listes des formulaires
  insSetup({ lang: () => CURRENT_LANG, root: document.getElementById('roster-groups-list'), fields: bgInsFields, places: bgInsPlaces });   // les inscrits de la mission de la Ready Room, au champ du pilote
  renderEditorBindings();
  bindEditorEvents();
  bindSimpleEvents();    // v2.3.0 : sélecteur de mode, Exemple, éditeur simplifié
  bindTabBar();
  initToastPlace();
  bgFoldInit();
  initToolbarScroll();
  bindWingStorageEvent();  // l'onglet Wing n'affiche que ; HQ écrit wing_config_v1 (évènement storage)
  mlSetup({ lang: () => CURRENT_LANG, takes: true, onLayout: () => { bgHqSync(); bgWhenSync(); } });       // la ligne de la mission d'HQ (bloc commun) : le BG en prend la météo, la date et l'heure ; le bouton de l'assistant METAR suit sa présence (la hauteur du contenu suit --mp-top)
  document.getElementById('bg-when-hq').addEventListener('click', bgTakeWhen);
  window.addEventListener('storage', e => { if (e.key === ML_KEY || e.key === null) bgWhenSync(); });
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') bgWhenSync(); });
  colsInit({ app: document.getElementById('app'), left: document.getElementById('editor'), right: document.getElementById('preview-wrap'), key: 'bg_cols_v1', def: 460, onWidth: bgColsWidth });       // la poignée entre l'éditeur et l'aperçu (bloc commun cols_block.py), avant le premier rendu : l'échelle de la page part de la bonne largeur
  bgFullBind();
  bgeBind();       // la saisie sur place de l'aperçu
  bgFollowBind();       // le briefing changé par un autre onglet
  setActiveTab('header');
  renderPreview();
  initOverflowObserver();  // détection débordement via MutationObserver
  window.MP_RECEIVE_MAP = receiveRpMap;   // v2.5.0 : la carte du Route Planner, BG déjà ouvert
  takeRpMapAtStart();                      // v2.5.0 : ou envoyée avant l'ouverture du BG

  // v2.1.1 : recompresse silencieusement les images héritées (briefings localStorage v2.1.0 et antérieurs)
  recompressOversizedImagesInState(state).then(recompressed => {
    if (recompressed > 0) {
      persistState();
      schedulePreview();
      showToast(t('toast.briefingOptimizedOnLoad').replace('{n}', recompressed), { type: 'ok' });
    }
  });
  document.getElementById('btn-save').addEventListener('click', workSave);
  document.getElementById('btn-load').addEventListener('click', workOpen);
  document.getElementById('bg-imp-brief').addEventListener('click', () => document.getElementById('file-load').click());
  document.getElementById('bg-tpl-new').addEventListener('click', () => tplOpen(false));
  document.getElementById('bg-tpl-save').addEventListener('click', () => tplOpen(true));
  document.getElementById('file-load').addEventListener('change', e => {
    if (e.target.files[0]) loadJsonFile(e.target.files[0]);
    e.target.value = '';
  });
  document.getElementById('btn-print').addEventListener('click', function() { openExportModal(); });
  document.getElementById('btn-reset').addEventListener('click', resetAll);
  document.getElementById('theme-select').addEventListener('change', e => { bgeBeforeRedraw(); applyTheme(e.target.value); scheduleReflow(); });   // v2.4.0 : la pagination suit les polices du thème
  document.getElementById('btn-lang').addEventListener('click', () => {
    setLang(CURRENT_LANG === 'fr' ? 'en' : 'fr');
  });

  window.addEventListener('resize', () => {
    applyPreviewScale();
    bgvPut();       // les étiquettes des valeurs vides suivent l'échelle
  });

  // Keyboard shortcuts (desktop)
  document.addEventListener('keydown', e => {
    /* Ctrl+S (Cmd+S) : le geste du bouton « Sauvegarder », sauf fenêtre ou menu ouvert */
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
      e.preventDefault();
      if (!document.querySelector('.ui-modal:not([hidden])') && !MN.cur && !TBM.cur) workSave();
    }
    if (e.ctrlKey && e.key === 'p') { /* let browser handle */ }
  });
}

document.addEventListener('DOMContentLoaded', init);

/* ============= EXPORT : UNE FENÊTRE (format, pages, nom du fichier ; le bloc d'interface commun) ============= */

/* Extrait un hint lisible depuis un élément .page du DOM.
   Lit le premier .p-section trouvé dans la page — c'est le titre de section
   qui figure sur chaque page (OPÉRATION, SITAC, MISSION 1…, etc.).
   escapeHtml obligatoire : le contenu vient de données utilisateur. */
function pngPageHint(pageEl) {
  if (!pageEl) return '—';
  const sec = pageEl.querySelector('.p-section');
  if (sec && sec.textContent.trim()) return escapeHtml(sec.textContent.trim());
  return '—';
}

/* Les pages de l'aperçu au moment de l'ouverture ; le nom par défaut suit le format et les pages choisies tant qu'il n'est pas changé à la main */
const EXPT = { stamp: '', pageEls: [] };
function exportPickedIdx() {
  return Array.from(document.querySelectorAll('.export-png-page-cb:checked')).map(function(cb) { return parseInt(cb.dataset.idx, 10); });
}
function exportIdx(page) { return page === 'all' ? EXPT.pageEls.map(function(_, i) { return i; }) : exportPickedIdx(); }
/* Un document, un nom : le champ « Nom du fichier » sert au PDF (<nom>.pdf) comme au PNG (<nom>.zip, ou <nom>.png pour une seule page) ; son nom par défaut ne dépend ni du format ni des pages,
   sauf pour « Ready Room », dont le nom n'a ni date ni heure (un second envoi remplace le premier) */
function exportDefName(fmt) {
  return defaultBriefingName(fmt === 'rr' ? '' : EXPT.stamp);
}
function openExportModal() {
  // S'assurer que l'aperçu est rendu (les .page doivent exister dans le DOM) ; on ne force PAS le mode
  renderPreview();
  EXPT.stamp = fnStamp();
  EXPT.pageEls = Array.from(document.querySelectorAll('#preview .page'));
  const pick = document.createElement('div');
  const top = document.createElement('div');
  top.className = 'export-png-actions-top';
  const mkb = function(id, key) { const b = document.createElement('button'); b.type = 'button'; b.className = 'ui-btn'; b.id = id; b.textContent = t(key); return b; };
  const bAll = mkb('export-png-all', 'modal.export.png.checkAll'), bNone = mkb('export-png-none', 'modal.export.png.uncheckAll');
  top.appendChild(bAll); top.appendChild(bNone);
  const list = document.createElement('div');
  list.className = 'export-png-list';
  list.id = 'export-png-list';
  // Une checkbox par page — data-idx = index réel dans #preview
  EXPT.pageEls.forEach(function(pageEl, i) {
    const row = document.createElement('label');
    row.className = 'export-png-page-row';
    const numStr = String(i + 1).padStart(2, '0');
    row.innerHTML =
      '<input type="checkbox" class="export-png-page-cb" data-idx="' + i + '" checked>' +
      '<span class="export-png-page-num">Page ' + numStr + '</span>' +
      '<span class="export-png-page-hint">' + pngPageHint(pageEl) + '</span>';
    list.appendChild(row);
  });
  pick.appendChild(top); pick.appendChild(list);
  const refresh = function() { uiExportRefresh(true); };
  bAll.addEventListener('click', function() { list.querySelectorAll('.export-png-page-cb').forEach(function(cb) { cb.checked = true; }); refresh(); });
  bNone.addEventListener('click', function() { list.querySelectorAll('.export-png-page-cb').forEach(function(cb) { cb.checked = false; }); refresh(); });
  list.addEventListener('change', function(e) { if (e.target.classList.contains('export-png-page-cb')) refresh(); });
  const note = { pdf: t('modal.export.pdf.desc'), png: t('modal.export.png.desc') };
  if (kbShell()) note.kb = t('modal.export.kb.desc');       // « Kneeboard » : dans le shell seulement, les pages vont au Flight Configurator
  const br = bgRrBridge();                                  // « Ready Room » : dans le shell d'une Ready Room seulement
  EXPT.rr = br ? bgRrNew(br) : null;
  if (br) note.rr = t('modal.export.rr.desc');
  uiExportOpen({
    modal: 'export-modal', title: t('modal.export.title'), send: t('modal.export.kb.send'),
    note: note,
    pages: [{ id: 'all', label: t('ui.all') }, { id: 'pick', label: t('modal.export.pick') }], page: 'all', pick: pick,
    defName: exportDefName,
    ext: function(fmt, page) { return fmt === 'pdf' || fmt === 'rr' ? '.pdf' : (exportIdx(page).length > 1 ? '.zip' : '.png'); },
    count: function(page) { return exportIdx(page).length; },
    clean: cleanFname, go: exportGo,
    rrEl: EXPT.rr ? EXPT.rr.el : null, rrReady: function() { return !!EXPT.rr && EXPT.rr.sel >= 0; }
  });
  if (br) document.getElementById('export-fmt-rr').addEventListener('click', bgRrLoad);
}
function exportGo(o) {
  bgeCommit();       // une saisie en cours se valide avant un export ou une impression
  if (bgArchives() && !o.fonts) {       // les polices du thème, puis la page remesurée, avant tout export
    bgArFontsReady().then(() => { renderPreview(); if (EXPT.pageEls) EXPT.pageEls = Array.from(document.querySelectorAll('#preview .page')); exportGo(Object.assign({}, o, { fonts: true })); });
    return;
  }
  const idx = exportIdx(o.page);
  if (o.fmt === 'kb') { exportKbSend(idx); return; }
  if (o.fmt === 'rr') { exportRrSend(idx, o.name); return; }
  if (o.fmt === 'pdf') {
    // PDF : le nom devient le titre du document le temps de l'impression ; les pages non choisies sont masquées
    const hide = o.page === 'all' ? [] : EXPT.pageEls.filter(function(_, i) { return idx.indexOf(i) < 0; });
    uiExportClose();
    const vis = EXPT.pageEls.filter(function(_, i) { return idx.indexOf(i) >= 0; });
    uiPrintAs(o.name, hide, vis[vis.length - 1]);
    return;
  }
  executePngExport(idx, o.name);
}

/* ---- Rendu d'une page en PNG A4 : 2 000 × 2 828 px, comme le Datacard Generator ---- */
const PNG_PAGE_CSS_W = 794;        // la largeur de la page A4 à 96 dpi (.page--for-png)
const PNG_OUT_W = 2000;            // largeur du PNG ; la hauteur, 1123 px de page à la même échelle, tombe à 2 828 px

/* renderPageToPng
   La classe .page--for-png réplique les règles @media print en CSS standard.
   html2canvas capture le clone avec une échelle explicite (PNG_OUT_W / 794, une seule échelle pour les deux axes : la mise en page ne change pas) → PNG 2000×2828 px,
   indépendamment du devicePixelRatio de l'appareil (FIX Bug A).
   Plus de second canvas, plus de drawImage, plus de scale 900/794, plus de
   fillRect, plus de cssText bricolé. Le bug de footer disparaît par construction
   (le footer est en position absolute dans la zone figée du clone). */
/* Logos SVG sans width/height (seulement un viewBox) : html2canvas 1.4.1 ne les
   peint pas quand ils sont des <img> (ils étaient peints en image de fond).
   On leur donne, sur le clone seulement, une taille issue du viewBox. */
function sizeSvgLogosForPng(root) {
  const pending = [];
  root.querySelectorAll('.p-header-logo img, .squadron-logo-sm img').forEach(function(img) {
    const src = img.getAttribute('src') || '';
    const m = /^data:image\/svg\+xml(;base64|;charset=[^;,]+)?,(.*)$/s.exec(src);
    if (!m) return;
    try {
      const txt = m[1] === ';base64'
        ? decodeURIComponent(escape(atob(m[2])))
        : decodeURIComponent(m[2]);
      const doc = new DOMParser().parseFromString(txt, 'image/svg+xml');
      const svg = doc.documentElement;
      if (!svg || svg.nodeName.toLowerCase() !== 'svg' || svg.querySelector('parsererror')) return;
      if (svg.getAttribute('width') && svg.getAttribute('height')) return;
      const vb = (svg.getAttribute('viewBox') || '').trim().split(/[\s,]+/).map(Number);
      if (vb.length !== 4 || !(vb[2] > 0) || !(vb[3] > 0)) return;
      svg.setAttribute('width', String(vb[2]));
      svg.setAttribute('height', String(vb[3]));
      const out = new XMLSerializer().serializeToString(svg);
      img.setAttribute('src', 'data:image/svg+xml;base64,' + btoa(unescape(encodeURIComponent(out))));
      // currentSrc doit suivre la nouvelle source avant la capture
      if (img.decode) pending.push(img.decode().catch(function() {}));
    } catch (e) { /* source laissée telle quelle */ }
  });
  return Promise.all(pending);
}

async function renderPageToPng(pageEl) {
  // Attendre que les polices custom soient chargées (Stardos Stencil, Special Elite…)
  // Évite le FOUT (Flash of Unstyled Text) dans les premiers PNG générés juste après
  // l'ouverture de la page.
  if (document.fonts && document.fonts.ready) {
    await document.fonts.ready;
  }

  const clone = pageEl.cloneNode(true);
  bgStripMarks(clone);   // ni repère ni <span> de saisie dans ce qu'on exporte
  clone.classList.add('page--for-png');   // hérite de toutes les règles @media print via CSS
  if (bgIsNight()) clone.setAttribute('data-mode', 'night');   // la nuit choisie sort en nuit ; en jour, le clone ne porte rien
  // Positionné hors-écran — sans bricoler le layout interne du clone
  clone.style.position = 'fixed';
  clone.style.left = '-9999px';
  clone.style.top = '0';
  clone.style.zIndex = '-1';
  clone.style.pointerEvents = 'none';
  document.body.appendChild(clone);

  try {
    await sizeSvgLogosForPng(clone);
    const canvas = await html2canvas(clone, {
      backgroundColor: null,   // la couleur de fond vient de la règle .page (--page-bg)
      logging: false,
      useCORS: true,
      allowTaint: false,
      scale: (PNG_OUT_W + 0.01) / PNG_PAGE_CSS_W,   // FIX Bug A : échelle fixe (ignore devicePixelRatio) → 2000×2828 px (A4 794×1123 × 2,5189 ; le canvas arrondit vers le bas, d'où les 0,01 px)
    });

    return new Promise(function(resolve, reject) {
      canvas.toBlob(function(blob) {
        if (blob) resolve(blob);
        else reject(new Error(t('error.canvasToBlob')));
      }, 'image/png');
    });

  } finally {
    // Cleanup systématique même en cas d'erreur
    if (clone.parentNode) clone.parentNode.removeChild(clone);
  }
}

/* ---- Export effectif (lancé par le bouton "Exporter (N)") ---- */
async function executePngExport(checkedIdx, name) {
  // Les index de pages choisies (index réels dans #preview) et le nom du fichier viennent de la fenêtre d'export
  if (!checkedIdx.length) return;
  const fileName = cleanFname(name);
  if (fileName === '') return;

  // Les .page sont toujours dans le DOM (mode édition ou aperçu),
  // querySelectorAll fonctionne indépendamment de la classe preview-only.
  // Aucun forçage de mode nécessaire.

  const allPageEls = document.querySelectorAll('#preview .page');
  const toExport = checkedIdx.map(function(i) { return allPageEls[i]; }).filter(Boolean);
  const total = toExport.length;

  // FIX R4 : feedback de progression (option 4)
  // La modale reste ouverte, le bouton devient "Génération X/N..." et le toast s'actualise
  const goBtn = document.getElementById('export-png-go');
  const originalBtnHtml = goBtn.innerHTML;
  goBtn.disabled = true;
  goBtn.setAttribute('aria-busy', 'true');
  uiExportBusy(true);

  function updateProgress(current) {
    const msg = t('toast.exportGenProgress') + current + '/' + total + '…';
    goBtn.innerHTML = msg;
    showToast(msg);
  }

  try {
    if (total === 1) {
      // Une seule page : téléchargement PNG direct
      updateProgress(1);
      const blob = await renderPageToPng(toExport[0]);
      uiExportClose();
      fallbackDownload(blob, fileName + '.png', t('toast.exportSingle'));

    } else {
      // Plusieurs pages : ZIP
      const zip = new JSZip();
      for (let i = 0; i < toExport.length; i++) {
        updateProgress(i + 1);
        const realIdx = checkedIdx[i];
        const fname = 'kb_' + String(realIdx + 1).padStart(2, '0') + '.png';
        const blob = await renderPageToPng(toExport[i]);
        zip.file(fname, blob);
      }
      const zipBlob = await zip.generateAsync({ type: 'blob' });
      uiExportClose();
      fallbackDownload(zipBlob, fileName + '.zip',
        total + ' ' + t('toast.exportMulti'));
    }
  } catch (err) {
    console.error('[Export PNG]', err);
    showToast(t('msg.exportFailed'), { type: 'err' });
  } finally {
    // Restauration systématique du bouton, même en cas d'erreur
    goBtn.innerHTML = originalBtnHtml;
    goBtn.disabled = false;
    goBtn.removeAttribute('aria-busy');
    uiExportBusy(false);
  }
}

/* ============= LE KNEEBOARD DU FLIGHT CONFIGURATOR (lot mp-kneeboard) ============= */
/* Dans le shell : la fenêtre d'export offre « Kneeboard » (shell : MP_KB_TARGET, MP_KB_SEND) */
function kbShell() { try { return window.parent !== window && typeof window.parent.MP_KB_SEND === 'function'; } catch (e) { return false; } }
/* Le titre d'une page envoyée : celui de sa section, sinon « Briefing <opération> — page <i> » */
function kbPageTitle(pageEl, i) {
  const sec = pageEl ? pageEl.querySelector('.p-section') : null, s = sec ? sec.textContent.trim() : '';
  return s || ('Briefing ' + ((state.meta.operation || '').trim() || (CURRENT_LANG === 'en' ? 'untitled' : 'sans nom')) + ' — page ' + i);
}
/* « Vers le kneeboard » : le Flight Configurator dit d'abord son groupe choisi (sans groupe, rien n'est envoyé) ; les pages choisies, rendues comme à l'export PNG, partent au groupe choisi */
async function exportKbSend(idx) {
  if (!idx.length || !kbShell()) return;
  const goBtn = document.getElementById('export-png-go');
  const originalBtnHtml = goBtn.innerHTML;
  goBtn.disabled = true;
  goBtn.setAttribute('aria-busy', 'true');
  uiExportBusy(true);
  try {
    const tg = await window.parent.MP_KB_TARGET();
    if (!tg || tg.err) { showToast(t(tg && tg.err === 'nogroup' ? 'toast.kb.nogroup' : 'msg.exportFailed'), { type: 'err' }); return; }
    const pages = [];
    for (let k = 0; k < idx.length; k++) {
      goBtn.innerHTML = t('toast.exportGenProgress') + (k + 1) + '/' + idx.length + '…';
      pages.push({ title: kbPageTitle(EXPT.pageEls[idx[k]], idx[k] + 1), png: await renderPageToPng(EXPT.pageEls[idx[k]]) });
    }
    const r = await window.parent.MP_KB_SEND('bg', pages);
    if (!r || r.err) { showToast(t(r && r.err === 'nogroup' ? 'toast.kb.nogroup' : 'msg.exportFailed'), { type: 'err' }); return; }
    uiExportClose();
    showToast(t(r.n === 1 ? 'toast.kb.sent.one' : 'toast.kb.sent.many').replace('{n}', r.n).replace('{g}', r.group), { type: 'ok' });
  } catch (err) {
    console.error('[Kneeboard]', err);
    showToast(t('msg.exportFailed'), { type: 'err' });
  } finally {
    goBtn.innerHTML = originalBtnHtml;
    goBtn.disabled = false;
    goBtn.removeAttribute('aria-busy');
    uiExportBusy(false);
  }
}
/* ============= « READY ROOM » : LE BRIEFING PART EN PDF SUR LA FICHE D'UNE MISSION ============= */
/* Le pont du shell (window.parent.MP_RR_BRIEF) : on(), missions(), send() ; ses textes sont dans la langue du shell, posés tels quels, et ce qui vient du serveur ne passe que par textContent */
function bgRrBridge() { try { const b = window.parent !== window && window.parent.MP_RR_BRIEF; return b && b.on() ? b : null; } catch (e) { return null; } }
function bgEl(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
/* L'état d'une ouverture de la fenêtre : le champ « Mission », les missions reçues, la choisie (-1 : aucune) */
function bgRrNew(br) {
  const el = bgEl('div'), lbl = bgEl('span', 'ui-lbl', t('modal.export.rr.mission')), body = bgEl('div');
  lbl.id = 'export-rr-lbl'; body.id = 'export-rr-body';
  el.appendChild(lbl); el.appendChild(body);
  return { br: br, el: el, body: body, rows: [], sel: -1, asked: false };
}
function bgRrSay(rr, text) {
  const p = bgEl('p', 'ui-note', text);
  p.setAttribute('role', 'status');
  rr.body.textContent = '';
  rr.body.appendChild(p);
}
/* Au premier choix de « Ready Room » d'une ouverture : les missions sont demandées une fois ; une réponse qui arrive après la fermeture de cette fenêtre est ignorée */
async function bgRrLoad() {
  const rr = EXPT.rr, win = UIK.ex;
  if (!rr || rr.asked || !win) return;
  rr.asked = true;
  bgRrSay(rr, rr.br.loadText);
  let res = null;
  try { res = await rr.br.missions(); } catch (e) { console.error('[Ready Room]', e); }
  if (UIK.ex !== win) return;
  if (!res || res.msg) { bgRrSay(rr, res ? res.msg : t('msg.exportFailed')); return; }
  if (!res.rows.length) { bgRrSay(rr, res.none); return; }
  bgRrRows(rr, res);
}
function bgRrRows(rr, res) {
  const ul = bgEl('ul', 'rr-list');
  ul.setAttribute('role', 'radiogroup');
  ul.setAttribute('aria-labelledby', 'export-rr-lbl');
  rr.rows = Array.from(res.rows);
  const sync = () => {
    ul.querySelectorAll('.rr-row').forEach((li, i) => { const c = li.querySelector('input').checked; li.setAttribute('aria-checked', String(c)); if (c) rr.sel = i; });
    uiExportRefresh(false);
  };
  rr.rows.forEach((o, i) => {
    const li = bgEl('li', 'rr-row'), rd = bgEl('input'), when = bgEl('span', 'rr-when', o.when), what = bgEl('span', 'rr-what'), title = bgEl('span', '', o.title);
    li.setAttribute('role', 'radio');
    rd.type = 'radio'; rd.name = 'export-rr-occ'; rd.checked = i === 0 && !o.off;
    what.appendChild(title);
    if (o.map !== '') { what.appendChild(document.createTextNode(' ')); what.appendChild(bgEl('small', '', '· ' + o.map)); }
    rd.setAttribute('aria-label', when.textContent + ' — ' + what.textContent + (o.attText ? ' — ' + o.attText : ''));
    li.appendChild(rd); li.appendChild(when); li.appendChild(what);
    if (o.attText) li.appendChild(bgEl('span', 'rr-att', o.attText));       /* la mission préparée : le texte vient du shell */
    if (o.mine) li.appendChild(bgEl('span', 'rr-mine', res.mineText));
    if (o.off) { rd.disabled = true; li.setAttribute('aria-disabled', 'true'); li.classList.add('rr-off'); }       /* la ligne se lit, elle ne se choisit pas */
    else li.addEventListener('click', e => { if (e.target !== rd) rd.checked = true; sync(); rd.focus({ preventScroll: true }); });
    rd.addEventListener('change', sync);
    ul.appendChild(li);
  });
  rr.body.textContent = '';
  rr.body.appendChild(ul);
  rr.body.appendChild(bgEl('p', 'ui-note', res.note));
  sync();
}

/* ---- le PDF, écrit ici, sans bibliothèque ---- */
/* bgPdf(pages, title) : pages = [{ jpeg: Uint8Array, w, h }] ; rend le Uint8Array d'un PDF 1.4, une page A4 portrait par image, l'image sur toute la page.
   Objets : 1 le catalogue, 2 les pages, 3 les informations, puis par page : la page, son contenu, son image. */
function bgPdf(pages, title) {
  const bytes = s => Uint8Array.from(s, c => c.charCodeAt(0));       // le texte du PDF : un octet par caractère
  const chunks = [], offsets = [];
  let len = 0;
  const put = d => { const u = typeof d === 'string' ? bytes(d) : d; chunks.push(u); len += u.length; };
  const obj = (n, dict, stream) => {
    offsets[n] = len;
    put(n + ' 0 obj\n<< ' + dict + (stream ? ' /Length ' + stream.length : '') + ' >>\n');
    if (stream) { put('stream\n'); put(stream); put('\nendstream\n'); }
    put('endobj\n');
  };
  const pageId = i => 4 + 3 * i;
  let hex = 'FEFF';       // le titre en UTF-16BE, avec sa marque d'ordre
  for (let i = 0; i < title.length; i++) hex += title.charCodeAt(i).toString(16).padStart(4, '0').toUpperCase();
  put('%PDF-1.4\n%\xE2\xE3\xCF\xD3\n');
  obj(1, '/Type /Catalog /Pages 2 0 R');
  obj(2, '/Type /Pages /Kids [' + pages.map((p, i) => pageId(i) + ' 0 R').join(' ') + '] /Count ' + pages.length);
  obj(3, '/Title <' + hex + '> /Producer (DCS Mission Plan)');
  pages.forEach((p, i) => {
    const id = pageId(i);
    obj(id, '/Type /Page /Parent 2 0 R /MediaBox [0 0 595.28 841.89] /Resources << /XObject << /Im0 ' + (id + 2) + ' 0 R >> >> /Contents ' + (id + 1) + ' 0 R');
    obj(id + 1, '', bytes('q 595.28 0 0 841.89 0 0 cm /Im0 Do Q'));
    obj(id + 2, '/Type /XObject /Subtype /Image /Width ' + p.w + ' /Height ' + p.h + ' /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode', p.jpeg);
  });
  const xref = len, size = pageId(pages.length);
  put('xref\n0 ' + size + '\n0000000000 65535 f \n');
  for (let n = 1; n < size; n++) put(String(offsets[n]).padStart(10, '0') + ' 00000 n \n');
  put('trailer\n<< /Size ' + size + ' /Root 1 0 R /Info 3 0 R >>\nstartxref\n' + xref + '\n%%EOF\n');
  const out = new Uint8Array(len);
  chunks.reduce((at, c) => { out.set(c, at); return at + c.length; }, 0);
  return out;
}
/* Les pages rendues (les PNG de renderPageToPng) en JPEG de w × h, sur fond blanc */
async function bgPdfPages(pngs, w, h) {
  const pages = [];
  for (const png of pngs) {
    const img = await createImageBitmap(png), canvas = document.createElement('canvas');
    canvas.width = w; canvas.height = h;
    const g = canvas.getContext('2d');
    g.fillStyle = '#fff'; g.fillRect(0, 0, w, h);
    g.imageSmoothingQuality = 'high';
    g.drawImage(img, 0, 0, w, h);
    img.close();
    const jpeg = await new Promise((resolve, reject) => canvas.toBlob(b => b ? resolve(b) : reject(new Error(t('error.canvasToBlob'))), 'image/jpeg', 0.85));
    pages.push({ jpeg: new Uint8Array(await jpeg.arrayBuffer()), w: w, h: h });
  }
  return pages;
}
/* La règle du poids : 200 points par pouce, et 150 si le PDF dépasse `max` octets ; encode(w, h) rend les pages à cette taille. Rend le dernier essai, même trop lourd : le shell ne l'envoie pas et le dit. */
const BG_PDF_SIZES = [[1654, 2339], [1240, 1754]];
async function bgPdfFit(encode, title, max) {
  let pdf = null;
  for (const [w, h] of BG_PDF_SIZES) {
    pdf = bgPdf(await encode(w, h), title);
    if (pdf.length <= max) break;
  }
  return pdf;
}
/* « Envoyer » : les pages choisies, rendues comme à l'export PNG, partent en un PDF. Fenêtre fermée pendant la génération : rien n'est envoyé ; pendant l'envoi : le résultat est dit quand même. */
async function exportRrSend(idx, name) {
  const rr = EXPT.rr, win = UIK.ex, o = rr && rr.rows[rr.sel];
  if (!o || !idx.length) return;
  const goBtn = document.getElementById('export-png-go'), label = document.getElementById('export-go-label'), count = document.getElementById('export-png-count');
  const say = msg => { label.textContent = msg; count.textContent = ''; };
  goBtn.setAttribute('aria-busy', 'true');
  uiExportBusy(true);
  try {
    const all = document.querySelectorAll('#preview .page'), els = idx.map(i => all[i]).filter(Boolean), pngs = [];
    for (let k = 0; k < els.length; k++) {
      say(t('toast.exportGenProgress') + (k + 1) + '/' + els.length + '…');
      pngs.push(await renderPageToPng(els[k]));
      if (UIK.ex !== win) return;
    }
    const pdf = await bgPdfFit((w, h) => bgPdfPages(pngs, w, h), name, rr.br.max);
    if (UIK.ex !== win) return;
    say(t('modal.export.rr.sending'));
    const r = await rr.br.send({ id: o.id, date: o.date, title: o.title, name: name, pdf: new Blob([pdf], { type: 'application/pdf' }) });
    if (r.ok) { if (UIK.ex === win) uiExportClose(); showToast(r.msg, { type: 'ok' }); }
    else showToast(r.msg, { type: 'err' });
  } catch (err) {
    console.error('[Ready Room]', err);
    showToast(t('msg.exportFailed'), { type: 'err' });
  } finally {
    if (UIK.ex === win) { goBtn.removeAttribute('aria-busy'); uiExportBusy(false); }
  }
}
/* La seule fonction que le shell appelle (MP_KB_TOOL) : elle liste les pages de l'aperçu ou les rend en PNG par le code de l'export (renderPreview, renderPageToPng), telles que l'export PNG les donne.
   req : { op: 'ready' } → vrai quand l'aperçu a ses pages ; { op: 'list' } → { name, pages: [{ hint }] } ; { op: 'render', pages: [i, …] (de 1 à n) } → { n, pngs: [Blob | null] } (null : la page n'existe plus).
   Le shell pose l'outil hors de l'écran le temps de l'appel. */
window.MP_KB_PAGES = async function (req) {
  const op = req && req.op;
  if (op === 'ready') return document.readyState === 'complete' && !!document.querySelector('#preview .page');
  if (bgArchives()) await bgArFontsReady();
  renderPreview();
  const els = Array.from(document.querySelectorAll('#preview .page'));
  if (op === 'list') return { name: (state.meta.operation || '').trim(), pages: els.map(el => { const sec = el.querySelector('.p-section'); return { hint: sec ? sec.textContent.trim() : '' }; }) };
  if (op === 'render') {
    const pngs = [];
    for (const i of (Array.isArray(req.pages) ? req.pages : [])) pngs.push(Number.isInteger(i) && i >= 1 && i <= els.length ? await renderPageToPng(els[i - 1]) : null);
    return { n: els.length, pngs: pngs };
  }
  return null;
};

// Bindings modale — câblés ici en global (pas dans init) pour rester cohérent
// avec le pattern "fonctions globales, pas de closures" du projet (cf. DOCS §2.4)
document.addEventListener('DOMContentLoaded', function bindExportModal() {
  uiExportBind('export-modal');
});

/* ============= CARTE DU ROUTE PLANNER (v2.5.0) =============
   Le Route Planner envoie sa vue cadrée par le shell (MP_SEND_MAP) : { dataUrl, name, theatre, width, height }.
   Le BG la prend à son démarrage (parent.MP_TAKE_MAP) ou, déjà ouvert, par window.MP_RECEIVE_MAP ;
   une fenêtre demande où la poser. Rien n'est écrit tant que « Placer » n'est pas touché. */
const RPMAP_PREFIX = 'data:image/jpeg;base64,';
const RPMAP_MAX_LEN = 4000000;
let rpMapPayload = null;

function receiveRpMap(payload) {
  if (!payload || typeof payload !== 'object') return;
  const url = payload.dataUrl;
  if (typeof url !== 'string' || url.indexOf(RPMAP_PREFIX) !== 0 || url.length >= RPMAP_MAX_LEN) return;
  rpMapPayload = { dataUrl: url, name: payload.name == null ? '' : String(payload.name), from: payload.from === 'rs' ? 'rs' : 'rp' };
  openRpMapModal();
}

function takeRpMapAtStart() {
  try {
    if (window.parent && window.parent !== window && typeof window.parent.MP_TAKE_MAP === 'function') {
      const p = window.parent.MP_TAKE_MAP();
      if (p) receiveRpMap(p);
    }
  } catch(e) { /* hors du shell, ou parent illisible : rien à prendre */ }
}

/* Les places offertes selon le format du brief ; la première est celle par défaut */
function rpMapChoices() {
  if (state.meta.format === 'simple') {
    return [
      { value: 'sitac', label: t('rpmap.simpleMap') },
      { value: 'photo', label: t('rpmap.simplePhoto') }
    ];
  }
  const list = [
    { value: 'sitac', label: t('rpmap.fullSitac') },
    { value: 'cover', label: t('rpmap.fullCover') }
  ];
  state.phases.forEach((ph, i) => {
    list.push({ value: 'phase:' + i, label: t('rpmap.fullPhase').replace('{n}', i + 1) });
  });
  list.push({ value: 'annex', label: t('rpmap.fullAnnex') });
  return list;
}

function renderRpMapChoices() {
  const box = document.getElementById('rpmap-choices');
  const prev = document.querySelector('input[name="rpmap-dest"]:checked');
  const choices = rpMapChoices();
  let cur = prev ? prev.value : choices[0].value;
  if (!choices.some(c => c.value === cur)) cur = choices[0].value;
  box.innerHTML = '';
  choices.forEach(c => {
    const row = document.createElement('label');
    row.className = 'rpmap-choice';
    const inp = document.createElement('input');
    inp.type = 'radio';
    inp.name = 'rpmap-dest';
    inp.value = c.value;
    inp.checked = c.value === cur;
    const span = document.createElement('span');
    span.textContent = c.label;
    row.appendChild(inp);
    row.appendChild(span);
    box.appendChild(row);
  });
  syncRpMapChoice();
}

/* La ligne « une carte est déjà en place » ne vaut que pour une place à image unique déjà remplie */
function syncRpMapChoice() {
  const sel = document.querySelector('input[name="rpmap-dest"]:checked');
  const v = sel ? sel.value : '';
  document.querySelectorAll('.rpmap-choice').forEach(r => {
    r.classList.toggle('on', r.contains(sel));
  });
  const filled = (v === 'sitac' && !!state.sitac.mapImage) || (v === 'cover' && !!state.cover.mapImage);
  document.getElementById('rpmap-replace').hidden = !filled;
}

let rpMapOpener = null;
function openRpMapModal() {
  if (!rpMapPayload) return;
  rpMapOpener = document.activeElement;
  document.getElementById('rpmap-img').src = rpMapPayload.dataUrl;
  document.querySelectorAll('input[name="rpmap-dest"]').forEach(i => { i.checked = false; });
  /* le titre suit l'origine ; data-i18n suit la même clé, pour qu'un changement de langue fenêtre ouverte le garde */
  const ttl = document.getElementById('rpmap-title');
  const ttlKey = rpMapPayload.from === 'rs' ? 'rpmap.titleRs' : 'rpmap.title';
  ttl.setAttribute('data-i18n', ttlKey);
  ttl.textContent = t(ttlKey);
  renderRpMapChoices();
  if (rpMapPayload.from === 'rs') {
    /* une photo : la page de photos (simplifié), la mission 1 (complet), sinon une annexe */
    const def = state.meta.format === 'simple' ? 'photo' : (state.phases.length ? 'phase:0' : 'annex');
    const inp = document.querySelector('input[name="rpmap-dest"][value="' + def + '"]');
    if (inp) { inp.checked = true; syncRpMapChoice(); }
  }
  document.getElementById('rpmap-modal').hidden = false;
  document.getElementById('rpmap-place').focus();
}

function closeRpMapModal() {
  document.getElementById('rpmap-modal').hidden = true;
  rpMapPayload = null;
  document.getElementById('rpmap-img').removeAttribute('src');
  const o = rpMapOpener;
  rpMapOpener = null;
  if (o && o.focus && o.isConnected && !o.disabled) { try { o.focus({ preventScroll: true }); } catch (e) { /* ignore */ } }
}

function placeRpMap() {
  const p = rpMapPayload;
  const sel = document.querySelector('input[name="rpmap-dest"]:checked');
  if (!p || !sel) { closeRpMapModal(); return; }
  const dest = sel.value;
  const img = p.dataUrl;
  const fromRs = p.from === 'rs';
  if (dest === 'sitac') state.sitac.mapImage = img;
  else if (dest === 'cover') state.cover.mapImage = img;
  else if (dest === 'photo') state.photos.push({ title: p.name, img: img, caption: '' });
  else if (dest === 'annex') state.annexes.push({ title: p.name, img: img, caption: '' });
  else if (dest.indexOf('phase:') === 0) {
    const ph = state.phases[parseInt(dest.slice(6), 10)];
    if (ph) ph.images.push({ title: p.name, data: img, caption: '' });
  }
  closeRpMapModal();
  try { document.querySelectorAll('[data-img-bind]').forEach(refreshImgZone); } catch(e) { console.warn('rpmap img zones failed:', e); }
  try { renderPhaseEditor(); }   catch(e) { console.warn('rpmap phase failed:', e); }
  try { renderAnnexes(); }       catch(e) { console.warn('rpmap annexes failed:', e); }
  try { renderPhotosEditor(); }  catch(e) { console.warn('rpmap photos failed:', e); }
  schedulePreview();
  showToast(t(fromRs ? 'toast.rsPhotoPlaced' : 'toast.rpmapPlaced'));
}

document.addEventListener('DOMContentLoaded', function bindRpMapModal() {
  document.getElementById('rpmap-backdrop').addEventListener('click', closeRpMapModal);
  document.getElementById('rpmap-close').addEventListener('click', closeRpMapModal);
  document.getElementById('rpmap-cancel').addEventListener('click', closeRpMapModal);
  document.getElementById('rpmap-place').addEventListener('click', placeRpMap);
  document.getElementById('rpmap-choices').addEventListener('change', syncRpMapChoice);
  /* Échap : le bloc d'interface commun (la fenêtre est une .ui-modal) */
});

/* ============= CONSOLE API ============= */
/* All functions below are globally accessible from the browser console.
   No IIFE wrapping — window scope is intentional (cf. DOCS §2.4).

   Wing config, read only here (editing is in the HQ module):
     wingConfig                          // current wing object (mutable)
     loadWingConfig()                    // → parsed localStorage or DEFAULT_WING_CONFIG

   Branding refresh (always call after mutating wingConfig directly):
     applyWingBranding()
*/
</script>

</body>
</html>
"""

# ── Generic SVG logos (hardcoded, option C) ──────────────────────────────────
# The default wing logo is the family's generic insignia (brand_block.py); the squadron logo is the "01" disc below.
# These are the default wing/squadron logos for the generic "MY WING" config.
# They are embedded as base64 data URLs so the app has no external dependencies.
# Colors: #a8945e (kaki accent) · #2a3038 (anthracite) · #d4c598 (kraft beige)

_GENERIC_SQN_LOGO_SVG = '''\
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">
  <circle cx="128" cy="128" r="115" fill="#d4c598"/>
  <circle cx="128" cy="128" r="115" fill="none" stroke="#a8945e" stroke-width="14"/>
  <circle cx="128" cy="128" r="90" fill="none" stroke="#a8945e" stroke-width="5"/>
  <circle cx="128" cy="128" r="70" fill="none" stroke="#a8945e" stroke-width="2"/>
  <text x="128" y="158" text-anchor="middle"
        font-family="Arial Black, Arial, sans-serif"
        font-weight="900" font-size="86" fill="#2a3038" letter-spacing="-3">01</text>
</svg>'''

_GENERIC_WING_LOGO_DATAURL = INSIGNE_RR       # the default wing logo: the family's generic insignia (brand_block.py)
_GENERIC_SQN_LOGO_DATAURL = (
    'data:image/svg+xml;base64,' +
    base64.b64encode(_GENERIC_SQN_LOGO_SVG.encode('utf-8')).decode('ascii')
)
# ─────────────────────────────────────────────────────────────────────────────


def build_default_wing_config(A):
    """Build the embedded default wing config (generic placeholder).

    This is the single source of truth for the default wing.  At runtime,
    the JS reads `wingConfig.wing.*` and `wingConfig.squadrons[*].logo`
    instead of hardcoded constants.

    A wing's own config is imported in HQ.

    Returns a dict matching the wing_config.json schema (configSchemaVersion 1).
    """
    return {
        "configSchemaVersion": 1,
        "wing": {
            "id": "MY-WING",
            "shortName": "MY WING",
            "fullName": "Mon Wing Virtuel",
            "appTitle": "GÉNÉRATEUR DE BRIEFING",
            "logo": _GENERIC_WING_LOGO_DATAURL,
            "hqStamp": "HQ · MY WING",
        },
        "squadrons": [
            {
                "id": "SQN-01",
                "name": "1st Squadron",
                "nickname": "Demo",
                "callsign": "ALPHA",
                "aircraft": ["F-16C Viper"],
                "logo": _GENERIC_SQN_LOGO_DATAURL,
            },
        ],
    }


# Serialise the default config as a JS string literal.
# json.dumps(json.dumps(...)) double-encodes:
#   * inner dump  → produces a valid JSON document
#   * outer dump  → wraps it in a valid JS-quoted string with proper escaping
# At runtime, JS unquotes the string then JSON.parse turns it into an object.
# Faster than parsing as a JS object literal and safer w.r.t. embedded quotes.
_default_wing_config = build_default_wing_config(A)
_default_wing_config_js = json.dumps(
    json.dumps(_default_wing_config, ensure_ascii=False)
)

def build_hq_date_block():
    """La lecture d'une date de mission que la ligne de la mission d'HQ emploie (magRouteDate) : les deux fonctions du bloc de la déclinaison, prises telles quelles (une seule écriture), sans ses tables."""
    out = []
    for name in ('magDecYear', 'magRouteDate'):
        i = magvar_block._JS.find('function %s(' % name)
        j = magvar_block._JS.find('\n}\n', i)
        if i < 0 or j < 0:
            raise SystemExit("[ERREUR] %s introuvable dans magvar_block.py (la ligne de la mission d'HQ lit les dates par lui)" % name)
        out.append(magvar_block._JS[i:j + 3])
    return '/* La date d\'une mission d\'HQ (magvar_block.py : magDecYear, magRouteDate, tels quels) */\n' + '\n'.join(out) + '\n'

HTML = HTML.replace('<body data-theme="cw-nato" data-format="simple">\n', '<body data-theme="cw-nato" data-format="simple">\n' + SHELL_ONLY_TAG, 1)
CARTES_BG_CSS = r"""
/* ============ SALLE DES CARTES (cartes-nuit, cartes-jour) : le panneau sans cadres, puis la page de briefing ============ */
/* le panneau : la règle commune aux six outils (ui_block.py, cartes_panel_css) ; ici, ce que seul le BG porte : le filet à droite et la place sous la dernière section */
body[data-theme^="cartes-"] .editor { border-right: 1px solid var(--c-filet) !important; padding-bottom: 80px !important; }
@media screen { body[data-theme^="cartes-"] :is(.preview-wrap, .preview, .app, .preview-pane, main) { background-color: var(--c-fond) !important; } }       /* à l'écran seulement : l'impression garde son blanc */

/* la page prend les couleurs de son mode (nuit : marine, jour : blanc de carte), pas celles de l'interface */
body[data-theme^="cartes-"] #preview:not([data-mode="night"]) .page, body[data-theme^="cartes-"] .page:not([data-mode="night"]) { @@PAGE_DAY@@
  --paper: var(--c-pg); --paper-light: var(--c-pg); --paper-dark: var(--c-pg-head); --paper-edge: var(--c-pg-rule); --page-bg: var(--c-pg); --ink: var(--c-pg-ink); --ink-faded: var(--c-pg-ink2);
  --rust: var(--c-rouge); --red-stamp: var(--c-rouge); --red-faded: var(--c-rouge); --olive: var(--c-pg-or); --olive-dark: var(--c-pg-ink); --amber: var(--c-pg-or); --amber-dark: var(--c-pg-or); --khaki: var(--c-pg-rule); --khaki-light: var(--c-pg-ink2); }
body[data-theme^="cartes-"] #preview[data-mode="night"] .page, body[data-theme^="cartes-"] .page[data-mode="night"] { @@PAGE_NIGHT@@
  --paper: var(--c-pg); --paper-light: var(--c-pg); --paper-dark: var(--c-pg-head); --paper-edge: var(--c-pg-rule); --page-bg: var(--c-pg); --ink: var(--c-pg-ink); --ink-faded: var(--c-pg-ink2);
  --rust: var(--c-rouge); --red-stamp: var(--c-rouge); --red-faded: var(--c-rouge); --olive: var(--c-pg-or); --olive-dark: var(--c-pg-ink); --amber: var(--c-pg-or); --amber-dark: var(--c-pg-or); --khaki: var(--c-pg-rule); --khaki-light: var(--c-pg-ink2); }
body[data-theme^="cartes-"] .page { background: var(--c-pg) !important; background-image: none !important; color: var(--c-pg-ink) !important; border: 1px solid var(--c-pg-rule) !important; box-shadow: 0 16px 40px rgba(0,0,0,.35) !important; font-family: 'B612', sans-serif !important; }
body[data-theme^="cartes-"] .page--for-png { border: 0 !important; box-shadow: none !important; }
body[data-theme^="cartes-"] .page::before, body[data-theme^="cartes-"] .page::after { display: none !important; }
body[data-theme^="cartes-"] .page .p-header { display: grid !important; grid-template-columns: 64px 1fr auto; gap: 18px !important; align-items: center !important; margin: 0 -36px 0 !important; padding: 18px 36px 22px !important;
  border-bottom: 3px double var(--c-pg-rule) !important; text-align: left !important; background: transparent !important; }
body[data-theme^="cartes-"] .page .p-header .p-header-logo { width: 64px !important; height: 64px !important; }
body[data-theme^="cartes-"] .page .p-title { text-align: left !important; position: static !important; }
body[data-theme^="cartes-"] .page .p-title h1 { margin: 0 !important; font: 600 38px/1 'Barlow Condensed', sans-serif !important; letter-spacing: 0 !important; text-transform: none !important; color: var(--c-pg-ink) !important; }
body[data-theme^="cartes-"] .page .p-title .p-sub { margin-top: 6px !important; font: 400 13px/1 'B612', sans-serif !important; letter-spacing: 0 !important; text-transform: none !important; color: var(--c-pg-ink2) !important; }
body[data-theme^="cartes-"] .page .p-title .p-classif { position: absolute !important; top: 12px; right: 36px; margin: 0 !important; font: 700 11px/1 'B612', sans-serif !important; letter-spacing: .08em !important;
  color: var(--c-rouge) !important; border: 1px solid var(--c-rouge) !important; background: transparent !important; padding: 4px 8px !important; border-radius: 2px; }
body[data-theme^="cartes-"] .page { position: relative; }
body[data-theme^="cartes-"] .page .p-dmeta { display: grid; grid-template-columns: auto auto; gap: 4px 14px; margin: 0; font: 400 12px/1.3 'B612', sans-serif; color: var(--c-pg-ink2); text-align: right; }
body[data-theme^="cartes-"] .page .p-dmeta dt, body[data-theme^="cartes-"] .page .p-dmeta dd { margin: 0; text-align: right; }
body[data-theme^="cartes-"] .page .p-dmeta dd { color: var(--c-pg-ink); font-weight: 700; }
body[data-theme^="cartes-"] .page .p-section { background: transparent !important; color: var(--c-pg-ink) !important; border: 0 !important; text-align: left !important; font: 600 24px/1 'Barlow Condensed', sans-serif !important; letter-spacing: 0 !important; padding: 18px 0 2px !important; margin: 0 !important; }
body[data-theme^="cartes-"] .page .p-section::before, body[data-theme^="cartes-"] .page .p-section::after { display: none !important; }
body[data-theme^="cartes-"] .page .p-subsection { display: flex !important; align-items: center; gap: 12px; background: transparent !important; color: var(--c-pg-ink) !important; border: 0 !important; text-align: left !important;
  padding: 0 !important; margin: 20px 0 6px !important; font: 700 13px/1 'B612', sans-serif !important; letter-spacing: 0 !important; text-transform: none !important; }
body[data-theme^="cartes-"] .page .p-subsection::before { content: ''; flex: none; width: 10px; height: 10px; border: 2px solid var(--c-pg-or); border-radius: 50%; }
body[data-theme^="cartes-"] .page .p-subsection::after { content: ''; flex: 1; height: 1px; background: var(--c-pg-rule); }
body[data-theme^="cartes-"] .page .p-bullets { padding: 0 !important; margin: 0 !important; }
body[data-theme^="cartes-"] .page .p-bullets li { font: 400 14px/1.45 'B612', sans-serif !important; color: var(--c-pg-ink) !important; padding: 6px 0 6px 22px !important; border-bottom: 1px solid var(--c-pg-rule) !important; }
body[data-theme^="cartes-"] .page .p-bullets li::before { content: '' !important; left: 4px !important; top: 14px !important; width: 6px; height: 6px; background: var(--c-pg-ink2) !important; border: 0 !important; border-radius: 50%; }
body[data-theme^="cartes-"] .page table { width: 100% !important; border-collapse: collapse !important; }
body[data-theme^="cartes-"] .page :is(th, td) { font: 400 14px/1.3 'B612', sans-serif !important; letter-spacing: 0 !important; text-transform: none !important; color: var(--c-pg-ink) !important;
  background: transparent !important; padding: 8px 6px !important; border: 0 !important; border-bottom: 1px solid var(--c-pg-rule) !important; text-align: left !important; }
body[data-theme^="cartes-"] .page thead th { font-size: 12px !important; color: var(--c-pg-ink2) !important; padding: 8px 6px 6px !important; border-bottom: 1px solid var(--c-pg-ink2) !important; }
body[data-theme^="cartes-"] .page .fl-vol { font-weight: 700 !important; }
body[data-theme^="cartes-"] .page :is(.rs-m, .pa-m) { font-variant-numeric: tabular-nums; font-weight: 700 !important; }
body[data-theme^="cartes-"] .page .radio-summary :is(.radio-freq, .radio-mod, .radio-cr) { font: inherit !important; letter-spacing: 0 !important; color: inherit !important; background: none !important; border: 0 !important; padding: 0 !important; margin: 0 !important; display: inline !important; text-transform: none !important; }
body[data-theme^="cartes-"] .page .radio-summary .radio-cr { font-weight: 400 !important; color: var(--c-pg-ink2) !important; }
body[data-theme^="cartes-"] .page .p-2col { display: grid !important; grid-template-columns: 1fr 1fr; gap: 28px !important; }
body[data-theme^="cartes-"] .page .metar-line { font: 400 13px/1.4 'B612 Mono', monospace !important; padding: 10px 12px !important; background: var(--c-pg-head) !important; color: var(--c-pg-ink) !important; border: 0 !important; border-radius: 3px; margin-top: 6px; }
body[data-theme^="cartes-"] .page .metar-line::before { content: none !important; }
body[data-theme^="cartes-"] .page .p-footer { display: flex !important; justify-content: flex-start !important; border-top: 0 !important; font: 400 11px/1 'B612 Mono', monospace !important; letter-spacing: 0 !important; text-transform: none !important; color: var(--c-pg-ink2) !important; }

/* les autres blocs de la page (format complet, annexes, équipage) : les couleurs de la page de leur mode, jamais celles d'avant (la nuit des autres thèmes, le papier de Cold War OTAN) */
body[data-theme^="cartes-"] .page .phase-title { font: 600 20px/1.1 'Barlow Condensed', sans-serif !important; letter-spacing: 0 !important; color: var(--c-pg-ink) !important; border-bottom: 1px solid var(--c-pg-rule) !important; }
body[data-theme^="cartes-"] .page :is(.phase-num-tag, .squadron-chip .sq-id) { background: var(--c-pg-head) !important; color: var(--c-pg-or) !important; }
body[data-theme^="cartes-"] .page .phase-block { background: transparent !important; border-left: 3px solid var(--c-pg-or) !important; }
body[data-theme^="cartes-"] .page .phase-block-label { color: var(--c-rouge) !important; }
body[data-theme^="cartes-"] .page .radio-block-name { background: var(--c-pg-head) !important; color: var(--c-pg-ink) !important; border-left: 3px solid var(--c-rouge) !important; border-bottom: 1px solid var(--c-pg-rule) !important; }
body[data-theme^="cartes-"] .page .radio-channel-table .ch-num { background: var(--c-pg-head) !important; }
body[data-theme^="cartes-"] .page .p-imgframe { border-color: var(--c-pg-rule) !important; }
body[data-theme^="cartes-"] .page .p-imgframe::before, body[data-theme^="cartes-"] .page .p-imglab, body[data-theme^="cartes-"] .page .p-imgframe.empty::after { background: var(--c-pg) !important; color: var(--c-pg-ink2) !important; }
body[data-theme^="cartes-"] .page :is(.rmt-group-name, .squadron-cell .squadron-info strong) { color: var(--c-pg-or) !important; }
body[data-theme^="cartes-"] .page :is(.rmt-group-name, .squadron-chip .sq-id) { text-transform: none !important; letter-spacing: 0 !important; }       /* le nom d'un groupe et l'identifiant d'une escadrille de l'annexe radio : tels que tapés */
body[data-theme^="cartes-"] .page .squadron-chip { background: var(--c-pg) !important; border-color: var(--c-pg-rule) !important; }
body[data-theme^="cartes-"] .page .squadron-chip .sq-cs { color: var(--c-rouge) !important; border-right-color: var(--c-pg-rule) !important; }
body[data-theme^="cartes-"] .page .squadron-chip .sq-ac { color: var(--c-pg-ink2) !important; }
body[data-theme^="cartes-"] .page .menace-cell { background: var(--c-pg-head) !important; border-color: var(--c-pg-rule) !important; border-left-color: var(--c-rouge) !important; }
body[data-theme^="cartes-"] .page .menace-cell strong { color: var(--c-rouge) !important; }
body[data-theme^="cartes-"] .page .stamp-receipt { background: var(--c-pg-head) !important; color: var(--c-pg-ink2) !important; border-color: var(--c-pg-ink2) !important; }
body[data-theme^="cartes-"] .page .stamp-classif { background: transparent !important; color: var(--c-rouge) !important; border-color: var(--c-rouge) !important; }
body[data-theme^="cartes-"] .page .stamp-classif::before, body[data-theme^="cartes-"] .page .stamp-classif::after { color: var(--c-pg-ink2) !important; }
@media print { body[data-theme^="cartes-"] .page { box-shadow: none !important; } }       /* l'ombre de l'aperçu ne s'imprime pas */
"""

# Archives : le panneau en formulaire, la page en ordre d'opération. @E : le panneau ; @P : la page (aperçu, clone de l'export, mesure), avec la spécificité de #preview pour passer devant les règles de nuit ;
# la page prend les couleurs de son mode (--pg, --pi…), pas celles de l'interface.
ARCHIVES_BG_CSS = archives_form_css('#editor', outils=False) + r"""
/* ============ ARCHIVES : la page ============ */
@P { --pg: #efe9d8; --pi: #1b1a17; --pi2: #4f4a3e; --pr: #9a1e16; --pl: #c9c0a8; }
body[data-theme^="archives-"] :is(#preview[data-mode="night"] .page, .page[data-mode="night"]) { --pg: #121722; --pi: #dcd6c4; --pi2: #a7a394; --pr: #ec7a6c; --pl: #353e57; }
@P { --paper: var(--pg); --paper-light: var(--pg); --paper-dark: var(--pl); --paper-edge: var(--pl); --page-bg: var(--pg); --ink: var(--pi); --ink-faded: var(--pi2); --olive: var(--pi); --olive-dark: var(--pi); --amber: var(--pi); --amber-dark: var(--pi); --khaki: var(--pl); --khaki-light: var(--pi2); --rust: var(--pr); --red-stamp: var(--pr); --red-faded: var(--pr); --kraft-bg: none;
  border: 0 !important; background: var(--pg) !important; color: var(--pi) !important; counter-reset: partie; padding: 40px 44px 50px 52px !important; }
@P::before, @P::after, @P .doc-meta { display: none !important; }
@P .p-header { grid-template-columns: 78px minmax(0, 1fr); gap: 18px; align-items: center; margin: 0; padding: 0 0 12px; border: 0; border-bottom: 2px solid var(--pi); }
@P .p-header::after { display: none; }
@P .p-header .p-header-logo, @P .p-header .p-header-logo img { width: 78px; height: 78px; }
@P .p-header .p-title { position: static; text-align: left; }
@P .p-header .p-title h1 { margin: 3px 0 0; font: 40px/1 var(--ar-sten); letter-spacing: .03em; color: var(--pi); text-shadow: none; }
@P .p-header .p-title .p-classif { position: absolute; left: 0; right: 0; top: 14px; margin: 0; padding: 0; border: 0; background: none; transform: none; text-align: center; font: 600 14px/1 var(--ar-form); letter-spacing: .4em; color: var(--pr); }
@P .op-doc { font: 400 13px/1.3 var(--ar-type); color: var(--pi2); }
@P .op-cart { display: grid; grid-template-columns: 1.5fr 1fr 1fr 1fr; margin: 0 0 14px; border: 1px solid var(--pi); border-top: 0; }
@P .op-cart div { min-width: 0; padding: 6px 9px 7px; border-left: 1px solid var(--pi); }
@P .op-cart div:first-child { border-left: 0; }
@P .op-cart div > span { display: block; font: 500 13px/1 var(--ar-form); color: var(--pi2); }
@P .op-cart em { display: block; min-height: 1.15em; margin-top: 4px; overflow-wrap: anywhere; font: 700 16px/1.15 var(--ar-type); font-style: normal; color: var(--pi); }
@P .op-para { margin: 13px 0 4px; font: 700 16px/1.1 var(--ar-type); color: var(--pi); text-transform: uppercase; }
@P .op-sub { margin: 5px 0 1px 27px; font: 700 14px/1.4 var(--ar-type); color: var(--pi); }
@P .op-sub i { font-style: normal; font-weight: 400; }
@P .op-note { margin-top: 5px; font: 400 14px/1.45 var(--ar-type); color: var(--pi); }
@P :is(.p-bullets, .p-bullets-num) { margin: 0 0 0 27px; padding: 0; counter-reset: pb; }
@P .p-bullets.op-n { margin-left: 54px; }
@P :is(.p-bullets, .p-bullets-num) > li { position: relative; counter-increment: pb; padding: 1px 0 1px 44px; border: 0; background: none; font: 400 14px/1.45 var(--ar-type); color: var(--pi); }
@P :is(.p-bullets, .p-bullets-num) > li::before { content: '(' counter(pb) ')'; position: absolute; left: 0; top: 1px; width: auto; height: auto; margin: 0; padding: 0; transform: none; background: none; border: 0; border-radius: 0; font: inherit; color: var(--pi); }
@P .p-bullets:not(.op-n) > li::before { content: counter(pb, lower-alpha) '.'; }
@P .p-subsection + .p-bullets > li::before { content: '(' counter(pb) ')'; }
@P .p-subtasks li::before { background: none; color: var(--pi); border-color: var(--pi2); }
@P table { width: 100%; margin: 2px 0 0; border-collapse: collapse; border: 0; }
@P :is(th, td), @P :is(th, td) * { background: none !important; color: var(--pi) !important; letter-spacing: 0 !important; }
@P td, @P td * { font: 400 14px/1.3 var(--ar-type) !important; }
@P td { padding: 5px 6px !important; border: 0 !important; border-bottom: 1px solid var(--pl) !important; text-align: left !important; }
@P td.fl-vol { font-weight: 700 !important; }
@P th { padding: 6px !important; font: 600 13px/1 var(--ar-form) !important; letter-spacing: .08em !important; text-align: left !important; text-transform: uppercase; border: 0 !important; border-top: 1px solid var(--pi) !important; border-bottom: 1px solid var(--pi) !important; }
@P td .radio-cr { color: var(--pi2) !important; }
@P td :is(.radio-freq, .radio-mod) { display: inline; margin: 0 8px 0 0 !important; padding: 0 !important; border: 0 !important; }
@P .p-2col { gap: 28px; }
@P .p-section { display: block; margin: 14px 0 8px; padding: 0; background: none; border: 0; text-align: left; font: 700 18px/1.1 var(--ar-type); letter-spacing: 0; text-transform: uppercase; color: var(--pi); }
@P .p-section::before, @P .p-section::after, @P .p-subsection::after { content: none; display: none; }
@P .p-subsection { display: block; counter-increment: partie; margin: 12px 0 3px; padding: 0; background: none; border: 0; text-align: left; font: 700 14px/1.3 var(--ar-type); letter-spacing: 0; text-transform: none; color: var(--pi); }
@P .p-subsection::before { content: counter(partie, lower-alpha) '. '; display: inline; position: static; width: auto; height: auto; margin: 0; background: none; border: 0; font: inherit; color: inherit; }
@P .p-body, @P .p-body p { font: 400 14px/1.5 var(--ar-type); color: var(--pi); }
@P .metar-line { padding: 0 0 0 27px; background: none; border: 0; font: 400 14px/1.4 var(--ar-type); color: var(--pi); }
@P .metar-line::before { content: none; }
@P .p-footer { left: 52px; right: 44px; border: 0; font: 400 12px/1 var(--ar-type); color: var(--pi2); }
@P .p-footer * { color: inherit; font: inherit; letter-spacing: 0; }
@P .p-footer .p-classif-foot { padding: 0; border: 0; background: none; font: 600 14px/1 var(--ar-form); letter-spacing: .4em; color: var(--pr); }
@P .p-imgframe { border: 1px solid var(--pi); background: none; box-shadow: none; }
@P .p-imgframe::before, @P .p-imglab { background: var(--pg); color: var(--pi); border: 1px solid var(--pi); font: 500 13px/1.2 var(--ar-form); letter-spacing: 0; text-transform: none; }
@P .p-imglab span { color: inherit; font: inherit; }
@P .p-imgframe.empty::after { background: var(--pg); color: var(--pi2); }
@P :is(.p-photo-caption, .p-img-block-title, .p-img-block-caption, .p-annexe-caption) { background: none; font: 400 14px/1.4 var(--ar-type); color: var(--pi); }
@P .menace-grid { display: block; border-top: 1px solid var(--pi); }
@P .menace-cell { display: grid; grid-template-columns: 150px minmax(0, 1fr); align-items: baseline; margin: 0; padding: 7px 6px; background: none; border: 0; border-bottom: 1px solid var(--pl); }
@P .menace-cell strong { font: 600 14px/1.2 var(--ar-form); letter-spacing: .06em; color: var(--pi); }
@P .menace-cell .menace-val { font: 400 14px/1.35 var(--ar-type); color: var(--pi); }
@P .txt-small { margin-top: 8px; font: 400 14px/1.4 var(--ar-type); color: var(--pi); }
@P :is(.squadron-cell, .squadron-chip) { background: none; border: 1px solid var(--pi); border-radius: 0; box-shadow: none; color: var(--pi); }
@P :is(.squadron-cell, .squadron-chip) * { color: var(--pi); }
@P .squadron-cell .squadron-info strong { font: 600 16px/1.2 var(--ar-form); color: var(--pi); }
@P :is(.squadron-aircraft, .squadron-phases) { font: 400 13px/1.3 var(--ar-type); }
@P .phase-title { border-color: var(--pi); font: 700 16px/1.2 var(--ar-type); letter-spacing: 0; color: var(--pi); }
@P .phase-num-tag { background: none; border: 1.5px solid var(--pi); border-radius: 0; color: var(--pi); font: 18px/1 var(--ar-sten); }
@P .phase-block { background: none; border: 0; border-top: 1px solid var(--pi); border-radius: 0; padding: 8px 0 0; }
@P .phase-block * { font-family: var(--ar-type); }
@P .phase-block .phase-block-label { font: 500 14px/1.2 var(--ar-form); letter-spacing: .04em; color: var(--pi2); }
@P .radio-block-name { background: none; border: 0; border-bottom: 1px solid var(--pi); color: var(--pi); font: 600 14px/1.2 var(--ar-form); letter-spacing: .06em; }
@P .rmt-group-name { color: var(--pi); }
@P .stamp-classif { display: none; }
@P :is(.sq-cs, .sq-ac, .threat-chip) { font-size: 12px; }
@P .stamp-receipt { display: block; position: absolute; right: 60px; bottom: 84px; width: max-content; margin: 0; padding: 8px 16px; background: none; border: 3px solid var(--pr); border-radius: 0; transform: rotate(-6deg); opacity: .82; text-align: center; font: 16px/1.25 var(--ar-sten); letter-spacing: .08em; color: var(--pr); }
@media screen { @P { box-shadow: 0 2px 0 rgba(0,0,0,.15), 0 14px 30px var(--ar-ombre); } }
@media print { @P { box-shadow: none; } @P .p-header { position: static; } }       /* la classification reste en haut de la page, comme à l'écran */
""".replace('@E', 'body[data-theme^="archives-"] #editor').replace('@P', 'body[data-theme^="archives-"] :is(#preview .page, .page)')

CARTES_BG_CSS = CARTES_BG_CSS.replace('@@PAGE_DAY@@', cartes_page_vars('day')).replace('@@PAGE_NIGHT@@', cartes_page_vars('night'))

HTML = HTML.replace('__CSS__', CSS.replace('@@MESSAGES_CSS@@\n', build_messages_css() + build_ui_css()).replace('@@TBM_CSS@@\n', build_tbm_css()).replace('@@METAR_CSS@@\n', build_metar_css()) + build_mission_line_css() + build_cols_css() + build_charts_pick_css() + CONTRAST_CSS + build_charte_css() + cartes_panel_css(plus=False) + CARTES_BG_CSS + ARCHIVES_BG_CSS + build_inscrits_css() + build_az_css())
HTML = HTML.replace('@@BG_TABS@@', json.dumps({k: [[t, ss] for t, ss in v] for k, v in BG_TABS.items()}, separators=(',', ':')))
# ── ALIAS DES APPAREILS DU PLAN RADIO ──────────────────────
# Les alias tapés (les surnoms) priment ; s'y ajoutent, pour chacun des 60 types non WWII, le nom que la suite affiche (data/aircraft_names.json)
# et l'identifiant DCS, normalisés comme _normalizeAcft (une seule règle, ici ; le test tests/test_bg_alias_appareils.py la recoupe avec le JS).
AIRCRAFT_RADIO_ALIAS_TYPED = {
    'mi 24p': 'Mi-24P',
    'mi24p': 'Mi-24P',
    'mi-24p': 'Mi-24P',
    'mi 24': 'Mi-24P',
    'mi24': 'Mi-24P',
    'hind': 'Mi-24P',
    'mi 8mt': 'Mi-8MT',
    'mi8mt': 'Mi-8MT',
    'mi-8mt': 'Mi-8MT',
    'mi 8': 'Mi-8MT',
    'mi8': 'Mi-8MT',
    'hip': 'Mi-8MT',
    'ka 50': 'Ka-50_3',
    'ka50': 'Ka-50_3',
    'ka-50': 'Ka-50_3',
    'hokum': 'Ka-50_3',
    'f 16': 'F-16C_50',
    'f16': 'F-16C_50',
    'f-16': 'F-16C_50',
    'viper': 'F-16C_50',
    'f 16c': 'F-16C_50',
    'f16c': 'F-16C_50',
    'f 4': 'F-4E-45MC',
    'f4': 'F-4E-45MC',
    'f-4': 'F-4E-45MC',
    'phantom': 'F-4E-45MC',
    'f 4e': 'F-4E-45MC',
    'f4e': 'F-4E-45MC',
    'f 4e phantom ii': 'F-4E-45MC',
    'f-4e phantom ii': 'F-4E-45MC',
    'f 5': 'F-5E-3',
    'f5': 'F-5E-3',
    'f-5': 'F-5E-3',
    'f 5e': 'F-5E-3',
    'f5e': 'F-5E-3',
    'tiger ii': 'F-5E-3',
    'f 15e': 'F-15ESE',
    'f15e': 'F-15ESE',
    'f-15e': 'F-15ESE',
    'strike eagle': 'F-15ESE',
    'f 15e strike eagle': 'F-15ESE',
    'f 15': 'F-15C',
    'f15': 'F-15C',
    'f-15': 'F-15C',
    'eagle': 'F-15C',
    'f 14': 'F-14B',
    'f14': 'F-14B',
    'f-14': 'F-14B',
    'tomcat': 'F-14B',
    'f 14b': 'F-14B',
    'f14b': 'F-14B',
    'fa 18': 'FA-18C_hornet',
    'fa18': 'FA-18C_hornet',
    'fa-18': 'FA-18C_hornet',
    'f 18': 'FA-18C_hornet',
    'f18': 'FA-18C_hornet',
    'hornet': 'FA-18C_hornet',
    'f/a 18': 'FA-18C_hornet',
    'f/a18': 'FA-18C_hornet',
    'mirage f1': 'Mirage-F1CE',
    'miragem f1': 'Mirage-F1CE',
    'f1': 'Mirage-F1CE',
    'mirage f1ce': 'Mirage-F1CE',
    'm 2000': 'M-2000C',
    'm2000': 'M-2000C',
    'm-2000': 'M-2000C',
    'mirage 2000': 'M-2000C',
    'mirage2000': 'M-2000C',
    'a 10': 'A-10C_2',
    'a10': 'A-10C_2',
    'a-10': 'A-10C_2',
    'warthog': 'A-10C_2',
    'hog': 'A-10C_2',
    'ah 64': 'AH-64D_BLK_II',
    'ah64': 'AH-64D_BLK_II',
    'ah-64': 'AH-64D_BLK_II',
    'apache': 'AH-64D_BLK_II',
    'apache ah 64d': 'AH-64D_BLK_II',
    'ah 64d': 'AH-64D_BLK_II',
    'ah-64d': 'AH-64D_BLK_II',
    'uh 1': 'UH-1H',
    'uh1': 'UH-1H',
    'uh-1': 'UH-1H',
    'huey': 'UH-1H',
    'iroquois': 'UH-1H',
    'gazelle': 'SA342M',
    'sa342': 'SA342M',
    'sa 342': 'SA342M',
    'sa342m': 'SA342M',
    'sa 342m': 'SA342M',
    'mig 29': 'MiG-29S',
    'mig29': 'MiG-29S',
    'mig-29': 'MiG-29S',
    'fulcrum': 'MiG-29S',
    'mig 21': 'MiG-21Bis',
    'mig21': 'MiG-21Bis',
    'mig-21': 'MiG-21Bis',
    'fishbed': 'MiG-21Bis',
    'su 25': 'Su-25T',
    'su25': 'Su-25T',
    'su-25': 'Su-25T',
    'frogfoot': 'Su-25T',
    'su 27': 'Su-27',
    'su27': 'Su-27',
    'su-27': 'Su-27',
    'flanker': 'Su-27',
}

AIRCRAFT_WWII = {'FW-190D9', 'FW-190A8', 'Bf-109K-4', 'SpitfireLFMkIX', 'SpitfireLFMkIXCW', 'P-51D', 'P-51D-30-NA', 'P-47D-30', 'P-47D-30bl1',
                 'P-47D-40', 'MosquitoFBMkVI', 'F4U-1D', 'I-16', 'La-7', 'TF-51D'}


def normalize_acft(name):
    return re.sub(r'[\s\-_]+', ' ', (name or '').lower().strip().replace('/', ''))


def build_aircraft_radio_alias():
    _dir = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(_dir, 'data', 'aircraft_types.json'), encoding='utf-8') as f:
        _types = json.load(f)
    with open(os.path.join(_dir, 'data', 'aircraft_names.json'), encoding='utf-8') as f:
        _names = json.load(f)['names']
    _ids = [t for t in _types['helicopters'] + _types['planes'] if t not in AIRCRAFT_WWII]
    _manquants = [t for t in _ids if not _names.get(t)]
    if _manquants:
        print("  [FAIL] alias des appareils : pas de nom dans data/aircraft_names.json pour " + ", ".join(_manquants))
        raise SystemExit(1)
    _alias = dict(AIRCRAFT_RADIO_ALIAS_TYPED)
    _ecartees = []
    for _t in _ids:
        for _k in (normalize_acft(_names[_t]), normalize_acft(_t)):
            if _k in _alias:
                if _alias[_k] != _t:
                    _ecartees.append((_k, _t, _alias[_k]))
            else:
                _alias[_k] = _t
    for _k, _t, _c in _ecartees:
        print("  [INFO] alias des appareils : la clé générée '%s' (%s) est écartée par l'alias tapé -> %s" % (_k, _t, _c))
    _inatteignables = [k for k in AIRCRAFT_RADIO_ALIAS_TYPED if normalize_acft(k) != k]
    print("  [OK] alias des appareils : %d tapés (dont %d inatteignables), %d en tout, %d types" % (len(AIRCRAFT_RADIO_ALIAS_TYPED), len(_inatteignables), len(_alias), len(_ids)))
    return '{\n' + ',\n'.join('  %s: %s' % (json.dumps(k, ensure_ascii=False), json.dumps(v, ensure_ascii=False)) for k, v in _alias.items()) + '\n}'


HTML = HTML.replace('@@AIRCRAFT_RADIO_ALIAS@@', build_aircraft_radio_alias(), 1)
HTML = HTML.replace('@@AIRCRAFT_TYPES_BLOCK@@\n', build_aircraft_types_block()).replace('@@WORK_PART_BLOCK@@\n', build_work_part_block()).replace('@@RADIO_BLOCK@@\n', build_radio_block()).replace('@@RADIO_BANDS_BLOCK@@\n', build_radio_bands_block()).replace('@@MESSAGES_BLOCK@@\n', build_messages_block() + build_ui_block() + build_hq_date_block() + build_mission_line_block() + build_cols_block() + build_public_host_block() + build_charts_pick_block() + build_az_block()).replace('@@TBM_JS@@\n', build_tbm_block()).replace('@@INSCRITS_BLOCK@@\n', build_inscrits_block()).replace('@@METAR_BLOCK@@\n', build_metar_block())
HTML = HTML.replace('__LIB_HTML2CANVAS__', A['lib_html2canvas'])
HTML = HTML.replace('__LIB_JSZIP__', A['lib_jszip'])

# ── KRAFT TEXTURES ─────────────────────────────────────────
# Le SVG kraft d'origine ne contient que 2 couleurs hex : #d6c7a3 (fond, 1×) et
# #ccbe99 (grain, 139×). On génère 4 variantes thématiques par str.replace pur,
# encodées en base64 et embarquées via 4 placeholders distincts dans le CSS
# (un par bloc body[data-theme="..."]).
#
# Le grain est dérivé du fond avec le même décalage que l'original
# (delta R=-10, G=-9, B=-10 décimaux), pour conserver l'effet "papier" sur
# tous les thèmes.

def modulate_kraft(svg_str, fond_hex, grain_hex):
    """Substitue les 2 couleurs principales du SVG kraft.
    Le SVG original utilise #d6c7a3 (fond) et #ccbe99 (grain horizontal)."""
    return svg_str.replace('#d6c7a3', fond_hex).replace('#ccbe99', grain_hex)

_kraft_svg_str = base64.b64decode(A['KRAFT_SVG']).decode('utf-8')

_kraft_themes = {
    'NATO':         ('#d6c7a3', '#ccbe99'),  # cw-nato (original — preservé)
    'SOVIET':       ('#d5cbab', '#cbc29c'),  # cw-soviet — ocre chaud
    'MODERN_NATO':  ('#e4dfd2', '#dad6c8'),  # modern-nato — blanc cassé
    'MODERN_EAST':  ('#c8c1b2', '#beb8a8'),  # modern-east — papier grisé
}

for _key, (_fond, _grain) in _kraft_themes.items():
    _modulated_svg = modulate_kraft(_kraft_svg_str, _fond, _grain)
    _b64 = base64.b64encode(_modulated_svg.encode('utf-8')).decode('ascii')
    HTML = HTML.replace(f'__KRAFT_SVG_{_key}__', _b64)

HTML = HTML.replace('__DEFAULT_WING_CONFIG__', _default_wing_config_js)
HTML = HTML.replace('__LEGACY_WG_LOGO__', json.dumps(LEGACY_WG_LOGO_DATAURL))

# Les messages : toute clé t('…') écrite en toutes lettres existe dans les deux dictionnaires (FR et EN)
def i18n_verify(html):
    import re
    i = html.index('const I18N = {')
    j = html.index('\n};', i)
    blk = html[i:j]
    k = blk.index('\n  en: {')
    kre = re.compile(r"""^\s*(?:'([^'\n]+)'|"([^"\n]+)")\s*:""", re.M)
    # les textes de l'assistant METAR entrent dans I18N par son bloc (metar_block.py)
    dicts = {'FR': {a or b for a, b in kre.findall(blk[:k])} | set(METAR_FR), 'EN': {a or b for a, b in kre.findall(blk[k:])} | set(METAR_EN)}
    # Seul le script de l'application est lu (celui du dictionnaire) : html2canvas et JSZip, injectés dans leurs propres balises, restent hors du contrôle
    app = html[html.rfind('<script>', 0, i):html.index('</script>', i)]
    used = {m.group(2) for m in re.finditer(r"""(?<![\w.$])t\(\s*(['"])([A-Za-z0-9_.\-]+)\1\s*[,)]""", app)}
    bad = False
    for lang, keys in dicts.items():
        for key in sorted(used - keys):
            print("  [FAIL] clé t('%s') absente du dictionnaire %s" % (key, lang))
            bad = True
    if bad:
        raise SystemExit(1)
    print("  [OK] %d clés t('…') littérales, présentes en FR et en EN" % len(used))

# Write the final file
i18n_verify(HTML)
# Les postes radio : le bloc de radio_block.py, tel quel (comme au Flight Configurator et au Datacard Generator), sans copie à la main
if build_radio_block() not in HTML or 'ACFT_RADIO_MAP' in HTML:
    print("  [FAIL] les postes radio ne sont pas ceux de radio_block.py (bloc absent ou copie à la main restante)")
    raise SystemExit(1)
print("  [OK] postes radio : bloc de radio_block.py inséré tel quel, pas de copie à la main")
ui_verify(HTML)
ui_verify_bar(HTML)
cols_verify(HTML)
mission_line_verify(HTML, None, None, 1)
# « + Charts… » : la fenêtre est le bloc commun (charts_pick_block.py) ; deux fetch dans la page, ceux du bloc (l'index, une page), et l'index ne se lit qu'à l'ouverture de la fenêtre
charts_pick_verify(HTML)
metar_verify(HTML)
inscrits_verify(HTML)
az_verify(HTML)
_own = HTML.replace(A['lib_html2canvas'], '').replace(A['lib_jszip'], '')
_nf = len(re.findall(r'\bfetch\(', _own))
_app = _own[_own.index('/* ============= « + CHARTS… »'):_own.index('function renderAnnexes()')]
for _ok, _lab in [
    (_nf == 2 and _nf == len(re.findall(r'\bfetch\(', build_charts_pick_block())) and not re.search(r'XMLHttpRequest|WebSocket|sendBeacon|EventSource|<script[^>]*\bsrc=|<link[^>]*href=["\']http', _own),
     "accès au réseau : deux fetch dans la page, ceux du bloc des charts (cpIndex, cpBlob), sous PUBLIC_TILES + « fiches/ »"),
    (_own.count('cpIndex(') == 2 and _own.count('cpLoad(') == 3 and _app.count('cpLoad(') == 2 and 'function acOpen()' in _app and 'function acPickTheatre(' in _app
     and _app.index('function acOpen()') < _app.index('cpLoad(') < _app.index('function acClose()') and _app.index('function acPickTheatre(') < _app.rindex('cpLoad(') < _app.index('async function acGo()'),
     "l'index ne se lit qu'à l'ouverture de « + Charts… » ou au clic d'un théâtre de la rangée (cpLoad dans acOpen et acPickTheatre seules, rien au chargement)"),
    ("cpBlob(md.th, x.p)" in _app and 'compressImageFile(new File([blob]' in _app and 'added.forEach(c => state.charts.push(c));' in _app and _app.index('added.forEach') > _app.index('if (AC.md !== md) return;'),
     "« Ajouter » : chaque page lue et compressée comme une image importée, tout ou rien, rien d'ajouté si la fenêtre est fermée"),
    (('s-photos', ['s-photos', 'charts']) in BG_TABS['simple'] and 'data-section="charts" data-fmt' not in _own,
     "les charts dans les deux formats : la section sans data-fmt, avec son onglet Photos au Standard"),
]:
    if not _ok:
        print("  [FAIL] " + _lab)
        raise SystemExit(1)
    print("  [OK] " + _lab)
# Le geste « Reprendre de la mission d'HQ » : la base des nuages en mètres, la clé du preset propre à la table, un chemin d'erreur, la mission sans météo
for _pat, _lab in [
    ("const cloudBase = num(clouds.base, 457.2);", "la base des nuages est rangée en mètres, comme le formulaire la lit"),
    ("Object.prototype.hasOwnProperty.call(CLOUD_PRESETS_BG, presetId)", "le preset se lit seulement si sa clé est propre à la table"),
    ("showToast(t('msg.failed'), { type: 'err' });\n  }\n}\n\n/* ============= AÉRODROMES", "bgTakeFromHq a son chemin d'erreur (le toast d'échec)"),
    ("hasWx: Object.keys(wx).length > 0", "la mission sans météo se reconnaît (hasWx)"),
    ("'metar.hq.nowx': 'Pas de météo dans la mission d’HQ'", "le message « pas de météo » en français"),
    ("'metar.hq.nowx': 'No weather in the HQ mission'", "le message « pas de météo » en anglais"),
    ("<option value=\"${escapeAttr(a)}\">${escapeHtml(gameAircraftName(a))}</option>`).join('')}\n          <option value=\"__custom__\">", "la liste « Appareil » d'un plan radio montre le nom du type (la valeur reste l'id)"),
    ("label + (g.aircraft ? ' — ' + gameAircraftName(g.aircraft) : '')", "le libellé d'un groupe porte le nom du type"),
    ("const aircraftLabel = s.aircraft.map(gameAircraftName).join(' / ');", "les appareils d'une escadrille se lisent sous leur nom"),
    ('<span class="sq-ac">${escapeHtml(gameAircraftName(info.aircraft))}</span>', "la puce d'escadre de l'imprimé porte le nom du type"),
    ("sel.setAttribute('data-search-empty', t('editor.radio.noRadio'));", "le nom d'une radio d'un plan radio est une liste de la suite avec recherche (texte sans résultat)"),
    ("other.setAttribute('data-keep', '');\n    sel.appendChild(other);\n    wrap.appendChild(sel);", "« Autre radio… » du nom d'une radio reste malgré la recherche (data-keep)"),
    ("Object.prototype.hasOwnProperty.call(AIRCRAFT_RADIO_ALIAS, norm)", "l'alias d'appareil se lit seulement si sa clé est propre à la table (« constructor », « __proto__ »)"),
    ("renderAircraftRadios(card.querySelector(`[data-radios-list=\"${ai}\"]`), ai);       // les radios de cette carte seulement", "changer l'appareil d'un plan redessine les radios de sa carte seulement"),
]:
    if _pat not in HTML:
        print("  [FAIL] " + _lab)
        raise SystemExit(1)
    print("  [OK] " + _lab)
if '<datalist' in HTML or 'createElement(\'datalist\')' in HTML:
    print("  [FAIL] une <datalist> (la liste blanche du navigateur) est revenue dans le Briefing Generator")
    raise SystemExit(1)
print("  [OK] aucune <datalist> dans le Briefing Generator")
if "Math.round(num(clouds.base, 457.2) / 0.3048)" in HTML:
    print("  [FAIL] la base des nuages ne se range plus en pieds")
    raise SystemExit(1)
HTML = brand_tab_icons(HTML)
HTML = add_tab_bar_icons(HTML, 'bg')
os.makedirs(os.path.join(HERE, 'dist'), exist_ok=True)
output_path = os.path.join(HERE, 'dist', 'dcs_briefing_generator.html')
with open(output_path, 'w', encoding='utf-8') as f:
    f.write(HTML)

print(f"File written: {len(HTML):,} bytes ({len(HTML)/1024:.1f} KB)")
print(f"Path: {output_path}")
