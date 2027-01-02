#!/usr/bin/env python3
"""Build — DCS Route Planner.

Produit dist/dcs_route_planner.html : un fichier unique, hors ligne, sans serveur ;
seules les tuiles de carte (DCS Olympus, OpenTopoMap, Esri) viennent du réseau, et le
module retombe de lui-même sur la grille seule quand elles sont injoignables.
Les polices et les bibliothèques (Leaflet 1.9.4, BSD-2 ; milsymbol 3.0.5, MIT, construction réduite) viennent d'assets.json, à la
racine du dépôt ; les aérodromes DCS (noms et positions, pydcs, LGPL-3.0) viennent d'airfields.json (airfields_block.py) ;
les villes DCS (noms et positions) viennent de towns.json ; la déclinaison magnétique (coefficients IGRF 1900–1985 et WMM 1985–2025, comme DCS) vient des dossiers igrf/ et wmm/
via magvar_block.py.

Usage : python3 build_route_planner.py
"""

import argparse
import hashlib
import html as html_lib
import json
import os
import re
import shutil
import subprocess
import sys

from version_block import SUITE_VERSION, DEV_BUILD
from magvar_block import build_block as build_magvar_block
from diss_block import build_block as build_diss_block, verify as diss_verify
from projection_block import build_block as build_projection_block
from route_pack_block import build_block as build_route_pack_block
from route_theatre_block import build_block as build_route_theatre_block
from route_timing_block import build_block as build_route_timing_block
from route_freehand_block import build_block as build_route_freehand_block
from route_turns_block import build_block as build_route_turns_block
from route_write_block import build_block as build_route_write_block
from symbol_silhouettes_block import build_block as build_symbol_silhouettes_block
from group_store_block import build_block as build_group_store_block
from airfields_block import build_block as build_airfields_block
from public_host_block import build_block as build_public_host_block
from radio_bands_block import build_block as build_radio_bands_block
from radio_block import build_block as build_radio_block
from aircraft_types_block import build_block as build_aircraft_types_block
from import_block import build_block as build_import_block, build_css as build_import_css, build_html as build_import_html
from work_part_block import build_block as build_work_part_block
from messages_block import build_block as build_messages_block, build_css as build_messages_css
from mission_line_block import build_block as build_mission_line_block, build_css as build_mission_line_css, verify as mission_line_verify
from ui_block import build_tbm_css, build_tbm_block, build_block as build_ui_block, build_css as build_ui_css, build_charte_css, cartes_panel_css, cartes_doc_css, archives_form_css, verify as ui_verify, verify_bar as ui_verify_bar
from cols_block import build_block as build_cols_block, build_css as build_cols_css, verify as cols_verify
from point_entry_block import build_block as build_pe_block, build_css as build_pe_css, verify as pe_verify
from shell_only_block import build_block as build_shell_only_block
import threats_block
from relief_png_block import build_block as build_relief_png_block
from coast_block import build_block as build_coast_block
from brand_block import add_tab_icons as brand_tab_icons
from tab_icons_block import add_tab_bar_icons
# La garde du module seul : premier élément du <body> (build_mission_plan.py la vérifie dans le dist/)
SHELL_ONLY_TAG = '<script data-lang-key="lang_v1">\n' + build_shell_only_block() + '</script>\n'

CONTRAST_CSS = r"""
/* MP-20 begin */
/* Contrastes (texte sous 18 px, 4,5 : 1 au moins) : couleur du texte seule, la palette commune ne bouge pas. */
:where(body[data-theme="cw-nato"]) .tb-btn.on { color: #efe8d5; }
:where(body[data-theme="cw-soviet"]) .tb-btn.on { color: #f2e8c0; }
:where(body[data-theme="modern-east"]) .tb-btn.on { color: #ece8e0; }
/* MP-20 end */
"""

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_PATH = os.path.join(HERE, 'dist', 'dcs_route_planner.html')

# ============================================================
# PROFILS DE PAGE (jamais dans la page normale : rien de ceci n'entre dans dist/dcs_route_planner.html)
# « mission-map » : la page du Route Planner en lecture seule, sans la garde du module seul, avec l'interface window.RPMM.
# « mission-generator » : la même page et la même interface, avec son propre stockage (« mg. ») et le choix OTAN ou silhouettes.
# Ils se construisent par `python3 -B build_route_planner.py --profile <profil> --out <fichier>` (voir main()).
# ============================================================
PROFILES = ('mission-map', 'mission-generator')
PROFILE_PREFIX = {'mission-map': 'mm.', 'mission-generator': 'mg.'}      # les clés de localStorage de chacun : les réglages de deux applis ne se mélangent pas
PROFILE_MM_CSS = """/* Profil « Mission Map » : l'édition des routes disparaît (masqué, jamais retiré : le script du Route Planner lit ces éléments) */
#btn-save, #btn-export-menu, #btn-clear, .tb-files-end, .tb-classif { display: none !important; }
#tapmode .tb-btn[data-tap="wp"], #tapmode .tb-btn[data-tap="ref"] { display: none !important; }
#panel .ed-section[data-section="route"], #panel .ed-section[data-section="refs"], #panel .ed-section[data-section="nav"], #panel #sec-layers { display: none !important; }
#tab-bar { display: none !important; }
"""
# Le stockage du profil est à lui : chaque clé de localStorage que le Route Planner lit ou écrit est préfixée « mm. », sauf la langue (partagée telle quelle).
# Le script de l'App appelle `localStorage` partout (aucun point d'accès unique) : ce bloc, posé avant lui dans le seul profil, remplace l'accesseur de window.localStorage par un objet
# à la même interface (getItem, setItem, removeItem, key, length, clear), et traduit les évènements « storage » (la clé « mm.x » arrive à l'écouteur sous le nom « x », les clés d'autrui sont ignorées).
PROFILE_MM_STORAGE_JS = r"""
(function () {
  const PFX = 'mm.', SHARED = ['lang_v1'];
  const d = Object.getOwnPropertyDescriptor(window, 'localStorage') || Object.getOwnPropertyDescriptor(Window.prototype, 'localStorage');
  if (!d || !d.get) return;
  const real = () => d.get.call(window);
  const own = k => (SHARED.indexOf(String(k)) !== -1 ? String(k) : PFX + String(k));
  const mine = k => SHARED.indexOf(k) !== -1 || k.indexOf(PFX) === 0;
  const plain = k => (k.indexOf(PFX) === 0 ? k.slice(PFX.length) : k);
  const keys = () => { const r = real(), a = []; for (let i = 0; i < r.length; i++) { const k = r.key(i); if (mine(k)) a.push(k); } return a; };
  const ls = {
    getItem: k => real().getItem(own(k)),
    setItem: (k, v) => real().setItem(own(k), v),
    removeItem: k => real().removeItem(own(k)),
    key: i => { const a = keys(); return i >= 0 && i < a.length ? plain(a[i]) : null; },
    clear: () => { const r = real(); keys().forEach(k => { if (k.indexOf(PFX) === 0) r.removeItem(k); }); },
    get length() { return keys().length; }
  };
  Object.defineProperty(window, 'localStorage', { configurable: true, enumerable: true, get() { return ls; } });
  const wrapped = new WeakMap(), add = window.addEventListener, rem = window.removeEventListener;
  const tr = l => {
    let w = wrapped.get(l);
    if (!w) {
      w = function (e) {
        const k = e.key;
        if (k !== null && !mine(k)) return undefined;
        const v = k !== null && k.indexOf(PFX) === 0 ? new Proxy(e, { get(t, p) { if (p === 'key') return plain(k); const x = t[p]; return typeof x === 'function' ? x.bind(t) : x; } }) : e;
        return typeof l === 'function' ? l.call(this, v) : l.handleEvent(v);
      };
      wrapped.set(l, w);
    }
    return w;
  };
  window.addEventListener = function (type, l, o) { return add.call(this, type, type === 'storage' && l ? tr(l) : l, o); };
  window.removeEventListener = function (type, l, o) { return rem.call(this, type, type === 'storage' && l && wrapped.has(l) ? wrapped.get(l) : l, o); };
})();
"""
# L'interface window.RPMM (contrat 2), posée à la fin du script de l'App : les fonctions du Route Planner telles quelles (même fonction, pas une copie), la carte et l'état en lecture.
# Le contrat 2 ajoute au contrat 1, pour Mission Map : quatorze fonctions du Route Planner (dcsToLl ... setLang) et trois lectures (layers, lang, theatres), valeur courante à chaque appel.
# `ready` et l'évènement rpmm:ready partent au moment où init() pose window.__RP (la carte est alors créée) : l'écouteur est un accesseur posé avant, sans toucher au code de l'App.
PROFILE_MM_JS = r"""
/* ===== PROFIL MISSION MAP : window.RPMM (contrat 2) ===== */
(function () {
  let resolveReady;
  const ready = new Promise(r => { resolveReady = r; });
  const fire = () => {
    resolveReady(); document.dispatchEvent(new CustomEvent('rpmm:ready'));
  };
  window.RPMM = Object.freeze({
    contract: 2,
    version: @@VERSION@@,
    setTheatre, toMGRS, toDMS, legInfo, declAt, navYear, rpDissD0, dissCells, dissKind, fmtDist, fmtVar,
    dcsToLl, rtmCompute, dissTheatreOk, dissRot, impZipText, zipFindEntry, cfRead, cfLayer, cfMerge, persistLayers, layersChanged, drawLayers, showToast, setLang,
    map: () => map,
    state: () => S,
    layers: () => CF_LAYERS,
    lang: () => CURRENT_LANG,
    theatres: () => THEATRES,
    ready
  });
  /* RPMM est posé avant que ready se résolve et que rpmm:ready parte, que la page ait démarré ou non */
  if (window.__RP) fire();
  else Object.defineProperty(window, '__RP', {
    configurable: true, enumerable: true,
    get() { return undefined; },
    set(v) { Object.defineProperty(window, '__RP', { value: v, writable: true, configurable: true, enumerable: true }); fire(); }
  });
})();
"""
ASSETS_PATH = os.path.join(HERE, 'assets.json')
TOWNS_PATH = os.path.join(HERE, 'towns.json')

REQUIRED_ASSETS = ['STARDOS_400', 'STARDOS_700', 'OSWALD_500', 'OSWALD_700', 'ROBOTO_MONO_400', 'B612_400', 'B612_700', 'B612_MONO_400', 'BARLOW_COND_500', 'BARLOW_COND_600', 'lib_leaflet', 'lib_leaflet_css', 'lib_milsymbol', 'lib_html2canvas', 'lib_jszip',
                   'lib_maplibre_gl', 'lib_maplibre_gl_worker', 'lib_maplibre_gl_css', 'lib_pmtiles', 'lib_maplibre_gl_leaflet']
# Le fond papier (tools/gen_map_libs.py) : la clé d'assets.json, le marqueur de la page et le sha256 du fichier npm ; le texte embarqué en est l'octet
MAP_LIBS = [('lib_maplibre_gl_css', '__LIB_MAPLIBRE_GL_CSS__', 'a90798a1953017790e590f7e1bd35ff103a8a4263972cb47290b78adf86f8c20'),       # maplibre-gl 6.17.0 dist/maplibre-gl.css
            ('lib_maplibre_gl', '__LIB_MAPLIBRE_GL__', 'e02cb08c572fd0950a75343cd558099c2a1dbbaf67f26b0c96f115431962d1ae'),               # maplibre-gl 6.17.0 dist/maplibre-gl.mjs (BSD-3-Clause)
            ('lib_maplibre_gl_worker', '__LIB_MAPLIBRE_GL_WORKER__', '73d7a024a4efe1a46e49db193e18cfe33271e3ecc652ec7542c281a4ef5f0f04'), # maplibre-gl 6.17.0 dist/maplibre-gl-worker.mjs
            ('lib_pmtiles', '__LIB_PMTILES__', 'caf981bc46f6327ee7e65d5dc964d89d38a69f60edca2bd4c5c890c21b554c6c'),                         # pmtiles 4.5.0 dist/pmtiles.js (BSD-3-Clause)
            ('lib_maplibre_gl_leaflet', '__LIB_MAPLIBRE_GL_LEAFLET__', '1e6cf8cb3eb5fd909879aa1bf36a383fb506c9a5b2dbbfababce65a294dd1fcb')]  # @maplibre/maplibre-gl-leaflet 0.1.4 (ISC)
MILSYMBOL_SHA256 = '5af6b52f8660baa432ef406e6cf7341dde26053848c6f71c52adabccf4cea9cc'   # milsymbol_rp.min.js (milsymbol 3.0.5, MIT), embarquée telle quelle

if not os.path.isfile(ASSETS_PATH):
    raise SystemExit(f"[ERREUR] Entrée manquante : {ASSETS_PATH} (assets.json attendu à la racine du dépôt)")
with open(ASSETS_PATH, encoding='utf-8') as f:
    A = json.load(f)
for _k in REQUIRED_ASSETS:
    if _k not in A or not A[_k]:
        raise SystemExit(f"[ERREUR] Entrée manquante dans assets.json : {_k}")

# Les aérodromes sans place (data/parkings.json, les places du Flight Configurator), par théâtre : le FC n'en fait pas une base de départ, le Route Planner ne les annonce pas
with open(os.path.join(HERE, 'data', 'parkings.json'), encoding='utf-8') as f:
    AF_NO_STANDS = {_th: [_b[1] for _b in _list if not _b[4]] for _th, _list in json.load(f)['theatres'].items() if any(not _b[4] for _b in _list)}

# Villes DCS : { "format": "dcs-towns-v1", "theatres": { "<théâtre>": [ ["Nom", lat, lon], … ] } }
def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)

if not os.path.isfile(TOWNS_PATH):
    raise SystemExit(f"[ERREUR] Entrée manquante : {TOWNS_PATH} (towns.json attendu à la racine du dépôt)")
with open(TOWNS_PATH, encoding='utf-8') as f:
    TW = json.load(f)
if not isinstance(TW, dict) or TW.get('format') != 'dcs-towns-v1' or not isinstance(TW.get('theatres'), dict):
    raise SystemExit("[ERREUR] towns.json : le format doit être « dcs-towns-v1 » avec une table « theatres »")
for _th, _list in TW['theatres'].items():
    if not isinstance(_list, list):
        raise SystemExit(f"[ERREUR] towns.json : la liste de {_th} est illisible")
    for _a in _list:
        if not (isinstance(_a, list) and len(_a) == 3 and isinstance(_a[0], str) and _is_num(_a[1]) and _is_num(_a[2])):
            raise SystemExit(f"[ERREUR] towns.json : entrée illisible dans {_th} : {_a!r}")

# ============================================================
# CSS
# ============================================================
CSS = r"""
/* ============================================
   ROUTE PLANNER — chrome de l'éditeur + carte
   Monofichier ; polices embarquées ; Leaflet 1.9.4 (BSD-2)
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
  font-family: 'Roboto Mono';
  font-weight: 400;
  font-display: swap;
  src: url('data:font/woff2;base64,__ROBOTO_MONO_400__') format('woff2');
}
@font-face {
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
  --mp-accent: #3fb0c6;
  --f-stencil: 'Stardos Stencil', 'Impact', 'Arial Narrow Bold', sans-serif;
  --f-condensed: 'Oswald', 'Arial Narrow', sans-serif;
  --f-ui: 'Oswald', 'Arial Narrow', sans-serif;
  --f-typewriter: 'Roboto Mono', 'Courier New', 'Courier', monospace;
  --f-mono: 'Roboto Mono', 'Courier New', 'Courier', monospace;
  --amber:        #c0892a;
  --amber-dark:   #8a5e15;
  --green-radar:  #4f6b3a;
}

/* ---- Thèmes de la chrome (body[data-theme]) ---- */
body, body[data-theme="cw-nato"] {
  --paper:        #d8c9a5;
  --paper-light:  #e3d6b5;
  --paper-dark:   #b8a77c;
  --paper-edge:   #8a7a52;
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
}
body[data-theme="cw-soviet"] {
  --paper:        #d9cfb0;
  --paper-light:  #e6ddc4;
  --paper-dark:   #b5aa88;
  --paper-edge:   #8a8060;
  --ink:          #1f1c16;
  --ink-faded:    #463f30;
  --olive:        #2f3a26;
  --olive-dark:   #222b1b;
  --olive-deep:   #151b10;
  --khaki:        #3a4a2e;
  --khaki-light:  #5a6a48;
  --rust:         #6b2a20;
  --red-stamp:    #841e1e;
  --red-faded:    #a04040;
}
body[data-theme="modern-nato"] {
  --paper:        #e8e3d8;
  --paper-light:  #f0ece2;
  --paper-dark:   #c8c0b0;
  --paper-edge:   #948c7c;
  --ink:          #15181c;
  --ink-faded:    #3a4048;
  --olive:        #2a3038;
  --olive-dark:   #1c2026;
  --olive-deep:   #0e1014;
  --khaki:        #5c6b7a;
  --khaki-light:  #7a8a98;
  --rust:         #2a2a2a;
  --red-stamp:    #1a1a1a;
  --red-faded:    #4a4a4a;
}
body[data-theme="modern-east"] {
  --paper:        #cdc6b8;
  --paper-light:  #ddd6c8;
  --paper-dark:   #ada69a;
  --paper-edge:   #7a7466;
  --ink:          #1a1610;
  --ink-faded:    #3d3024;
  --olive:        #3d3024;
  --olive-dark:   #2a2018;
  --olive-deep:   #1a140e;
  --khaki:        #4a5238;
  --khaki-light:  #6a7256;
  --rust:         #5a1a1a;
  --red-stamp:    #7a2424;
  --red-faded:    #a04040;
}

*, *::before, *::after { box-sizing: border-box; }
html, body { height: 100%; margin: 0; overscroll-behavior: none; }
html { -webkit-text-size-adjust: 100%; }
body {
  background: var(--olive-deep); color: var(--paper);
  font-family: var(--f-ui); font-weight: 500;
  -webkit-font-smoothing: antialiased; -webkit-tap-highlight-color: transparent;
}
button, input, select { font: inherit; }

/* ---------- barre ---------- */
.toolbar {
  position: fixed; top: 0; left: 0; right: 0; height: 60px; z-index: 1000;
  background: linear-gradient(180deg, var(--olive-dark) 0%, var(--olive-deep) 100%);
  border-bottom: 2px solid var(--amber-dark); box-shadow: 0 4px 12px rgba(0,0,0,.4);
  display: flex; align-items: center; gap: 8px; padding: 0 14px;
  padding-left: max(14px, env(safe-area-inset-left)); padding-right: max(14px, env(safe-area-inset-right));
  overflow-x: auto; overflow-y: hidden; scrollbar-width: none; white-space: nowrap;
}
.toolbar::-webkit-scrollbar { display: none; }
.tb-brand { display: flex; flex-direction: column; line-height: 1.1; gap: 1px; flex: none; }
.tb-brand-main {
  font-family: var(--f-stencil); font-size: 16px; font-weight: 700; letter-spacing: 3px;
  text-transform: uppercase; white-space: nowrap;
}
.tb-brand-sub {
  font-family: var(--f-ui); font-size: 12px; letter-spacing: 2px; color: var(--mp-text-2);
  text-transform: uppercase; white-space: nowrap;
}
.tb-spacer { flex: 1 0 0; min-width: 0; margin-left: -10px; }   /* le ressort ne coûte rien à la barre qui défile : entre le thème et le drapeau, l'écart est de 6 px au lieu de 8 */
.tb-group { display: inline-flex; flex: none; }
.tb-btn, .tb-sel {
  font-family: var(--f-ui); font-weight: 700; letter-spacing: 1.5px; font-size: 12px; text-transform: uppercase;
  background: transparent; color: var(--paper); border: 1px solid var(--khaki); height: 40px; min-width: 44px;
  padding: 0 12px; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 6px; flex: none;
}
.tb-group .tb-btn + .tb-btn { border-left: none; }
.tb-btn.on { background: var(--amber-dark); color: var(--paper-light); border-color: var(--amber); box-shadow: inset 0 -3px 0 var(--amber); }
.tb-btn:hover, .tb-btn:focus-visible { border-color: var(--amber); }
.tb-btn:not(.on):hover, .tb-btn:not(.on):focus-visible { background: var(--olive); color: var(--amber); }
.tb-btn:active { transform: translateY(1px); }
.tb-btn:disabled { opacity: .35; cursor: not-allowed; pointer-events: none; }
.tb-btn.danger:hover { background: var(--rust); border-color: var(--red-faded); color: var(--paper-light); }
.tb-btn svg { width: 16px; height: 16px; flex-shrink: 0; }
.tb-sel { color: var(--amber); border-color: var(--amber-dark); padding-right: 30px; appearance: none; -webkit-appearance: none;
  background: var(--olive-dark) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%23c0892a' stroke-width='1.5'/%3E%3C/svg%3E") no-repeat right 11px center; }
.tb-sel:hover, .tb-sel:focus-visible { border-color: var(--amber); }
.tb-sel option { background: var(--olive-dark); color: var(--paper); font-weight: 500; }

@@TBM_CSS@@

/* ---------- Listes des formulaires au thème de l'interface (lot mp-ui-listes-formulaires) ----------
   Le bouton d'une référence d'altitude garde la boîte, le texte et le chevron du <select.in> ; la liste ouverte garde la police,
   la casse et la graisse du champ (celles de la fiche Dessin et de la fenêtre Route Tool aussi). */
.in.tbm-trigger {
  display: block; text-align: left; cursor: pointer; contain: inline-size; letter-spacing: normal; text-transform: none; padding-right: 22px;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%23b3a789' stroke-width='1.5'/%3E%3C/svg%3E"); background-repeat: no-repeat; background-position: right 7px center;
}
.in.tbm-trigger .tbm-lbl { margin: 0; padding: 0; line-height: 22px; }
.in.tbm-trigger .tbm-lbl::after { display: none; }
.in.tbm-trigger.tbm-trigger-open {
  outline: none; border-left-color: var(--red-stamp); box-shadow: 0 0 0 1px var(--amber);
  border-top-color: var(--khaki) !important; border-right-color: var(--khaki) !important; border-bottom-color: var(--khaki) !important;
}
.leaflet-bar a, .leaflet-bar a:hover { font-family: var(--f-ui); font-weight: 700; }
.tb-label { font-family: var(--f-ui); font-size: 12px; font-weight: 500; letter-spacing: 0; color: var(--mp-text-2); text-transform: uppercase; flex: none; margin-left: 4px; }
.tb-sep { width: 1px; height: 28px; background: var(--khaki); opacity: .6; flex: none; margin: 0 2px; }
.tb-btn.primary { border-color: var(--amber); color: var(--amber); }
.tb-lang-btn {
  background: transparent; border: 1px solid var(--khaki); color: var(--paper); height: 40px; min-width: 44px; padding: 0 10px;
  cursor: pointer; display: inline-flex; align-items: center; justify-content: center; font-size: 18px; line-height: 1; flex: none;
}
.tb-lang-btn:hover, .tb-lang-btn:focus-visible { background: var(--olive); border-color: var(--amber); }
.tb-lang-btn:active { transform: translateY(1px); }

/* ---------- application ---------- */
.app { position: fixed; top: var(--mp-top, 60px); bottom: 0; left: 0; right: 0; display: grid; grid-template-columns: 440px 1fr; }
.app > .panel { order: -1; }
.mapwrap { position: relative; z-index: 0; min-width: 0; border-left: 2px solid var(--amber-dark); }
#map { position: absolute; inset: 0 0 var(--prof-h, 0px) 0; background: #e8dfc6; }       /* --prof-h : la hauteur du profil du sol, posée sur .mapwrap quand il est ouvert (0 sinon) */
/* le profil du sol (lot mp-route-profil) : sous la carte, dans .mapwrap ; la carte rétrécit d'autant (--prof-h), jamais recouverte */
#rp-prof { position: absolute; left: 0; right: 0; bottom: 0; z-index: 3; box-sizing: border-box; background: #1a1c14; border-top: 2px solid var(--amber-dark); font-family: var(--f-ui); color: #e8dcb8; overflow: visible; }
#rp-prof .prof-h { display: flex; align-items: center; gap: 12px; box-sizing: border-box; height: calc(var(--prof-head, 26px) - 2px); padding: 0 48px 0 10px; }
#rp-prof .prof-t { flex: none; color: var(--amber); font: 700 12px/1 var(--f-ui); letter-spacing: .16em; white-space: nowrap; }
#rp-prof .prof-leg { flex: 1 1 auto; min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; font: 500 12px/1 var(--f-ui); letter-spacing: .03em; }
#rp-prof .prof-leg[hidden] { display: none; }
/* la légende à droite du titre quand elle y tient ; sinon (.prof-leg2) sur une seconde ligne, sous le titre, et l'en-tête grandit de PROF_LEG_LINE ; replié, pas de légende */
#rp-prof.prof-leg2 .prof-h { flex-wrap: wrap; align-content: flex-start; row-gap: 0; }
#rp-prof.prof-leg2 .prof-t { display: flex; align-items: center; height: calc(var(--prof-head, 42px) - 18px); }
#rp-prof.prof-leg2 .prof-leg { flex: 0 0 100%; height: 16px; line-height: 14px; }
#rp-prof.prof-leg2 .prof-fb { height: calc(var(--prof-head, 42px) - 16px); }
#rp-prof .prof-fb { position: absolute; right: 0; top: -2px; z-index: 5; box-sizing: border-box; width: 44px; height: var(--prof-head, 26px); margin: 0; padding: 0; display: flex; align-items: center; justify-content: center; border: 0; border-radius: 0; background: transparent; color: #c8923a; font: 700 18px/1 var(--f-ui); cursor: pointer; touch-action: manipulation; }
#rp-prof .prof-fb:focus-visible { outline: 2px solid var(--amber); outline-offset: -4px; }
#rp-prof .prof-g { position: relative; }
#rp-prof .prof-g[hidden] { display: none; }
#rp-prof .prof-svg { display: block; touch-action: none; user-select: none; -webkit-user-select: none; cursor: crosshair; }
#rp-prof svg text { font-family: var(--f-ui); font-size: 11px; letter-spacing: .02em; fill: #e8dcb8; }
#rp-prof svg text.prof-ax { font-size: 10px; fill: #bdb290; }
#rp-prof svg text.prof-pn { font-weight: 600; }
#rp-prof svg text.prof-sv { fill: #8fe08f; font-weight: 700; stroke: #1a1c14; stroke-width: 3px; paint-order: stroke; }
#rp-prof svg text.prof-zname { fill: #ffffff; font-weight: 700; stroke: #1a1c14; stroke-width: 3px; paint-order: stroke; }
#rp-prof svg text.prof-empty { font-size: 13px; fill: #bdb290; }
#rp-prof .prof-grid { stroke: rgba(232,220,184,.14); stroke-width: 1; }
#rp-prof .prof-axis { stroke: rgba(232,220,184,.6); stroke-width: 1; }
#rp-prof .prof-fill { fill: #6d5c3f; }
#rp-prof .prof-edge { fill: none; stroke: #c9b48a; stroke-width: 1.2; stroke-linejoin: round; }
#rp-prof .prof-line { fill: none; stroke: #f08a6c; stroke-width: 2; stroke-linejoin: round; }
#rp-prof .prof-pt { fill: #f08a6c; stroke: #1a1c14; stroke-width: 1; }
#rp-prof .prof-high { stroke: #ffd400; stroke-width: 1.6; }
#rp-prof .prof-hdot { fill: #ffd400; stroke: #1a1c14; stroke-width: 1; }
#rp-prof .prof-safe { stroke: #8fe08f; stroke-width: 1.6; stroke-dasharray: 6 4; }
#rp-prof .prof-seen { fill: #ffd400; }
#rp-prof .prof-vert { stroke: rgba(232,220,184,.5); stroke-width: 1; stroke-dasharray: 2 3; }
#rp-prof .prof-cl { stroke: #ffd400; stroke-width: 1.5; }
#rp-prof .prof-cd { fill: #ffd400; stroke: #1a1c14; stroke-width: 1.5; }
#rp-prof .prof-bub { position: absolute; top: 3px; left: 2px; z-index: 4; max-width: calc(100% - 4px); box-sizing: border-box; padding: 3px 8px; pointer-events: none; background: #1a1c14; border: 1px solid #ffd400; color: #f4ecd0; font: 600 12px/1.3 var(--f-ui); letter-spacing: .02em; }
#rp-prof .prof-bub[hidden] { display: none; }
#rp-prof .prof-sl { position: absolute; right: 0; z-index: 5; box-sizing: border-box; width: 48px; margin: 0; padding: 0; display: flex; flex-direction: column; align-items: stretch; overflow: hidden; touch-action: none; user-select: none; -webkit-user-select: none; }
#rp-prof .prof-sl[hidden] { display: none; }
#rp-prof .prof-slv { flex: none; box-sizing: border-box; width: 48px; height: 16px; overflow: hidden; text-align: center; white-space: nowrap; color: #c8923a; font: 700 12px/16px var(--f-ui); letter-spacing: 0; }
#rp-prof .prof-slt { position: relative; flex: 1 1 0; min-height: 0; width: 48px; }
#rp-prof .prof-sli { -webkit-appearance: none; appearance: none; position: absolute; left: 50%; top: 50%; box-sizing: border-box; width: var(--prof-sll, 40px); height: 44px; margin: -22px 0 0 calc(var(--prof-sll, 40px) / -2); padding: 0; transform: rotate(-90deg); background: transparent; accent-color: #c8923a; cursor: pointer; touch-action: none; }
#rp-prof .prof-sli::-webkit-slider-runnable-track { height: 4px; border-radius: 2px; background: rgba(200,146,58,.45); }
#rp-prof .prof-sli::-moz-range-track { height: 4px; border-radius: 2px; background: rgba(200,146,58,.45); }
#rp-prof .prof-sli::-webkit-slider-thumb { -webkit-appearance: none; appearance: none; box-sizing: border-box; width: 16px; height: 16px; margin-top: -6px; border: 0; border-radius: 50%; background: #c8923a; }
#rp-prof .prof-sli::-moz-range-thumb { -moz-appearance: none; appearance: none; box-sizing: border-box; width: 16px; height: 16px; border: 0; border-radius: 50%; background: #c8923a; }
#rp-prof .prof-sli:focus-visible { outline: 2px solid var(--amber); outline-offset: -2px; }
#rp-prof .prof-sla { flex: none; box-sizing: border-box; width: 48px; height: 24px; margin: 0; padding: 0; border: 1px solid #c8923a; border-radius: 0; background: transparent; color: #c8923a; font: 700 12px/1 var(--f-ui); letter-spacing: .08em; cursor: pointer; touch-action: manipulation; }
#rp-prof .prof-sla[aria-pressed="true"] { background: #c8923a; color: #1a1c14; }
#rp-prof .prof-sla:focus-visible { outline: 2px solid var(--amber); outline-offset: -4px; }
@media (pointer: coarse) {
  #rp-prof .prof-sla { height: 44px; }
  #rp-prof .prof-sli::-webkit-slider-thumb { width: 22px; height: 22px; margin-top: -9px; }
  #rp-prof .prof-sli::-moz-range-thumb { width: 22px; height: 22px; }
}
.rp-prof-dot { box-sizing: border-box; width: 14px; height: 14px; border-radius: 50%; background: #ffd400; border: 2px solid #1a1c14; }
table.nav tr.prof td { background: rgba(192,137,42,.16); color: #1f1c16; font-family: var(--f-ui); font-weight: 500; font-size: 12px; letter-spacing: .3px; white-space: normal; overflow-wrap: anywhere; }
table.nav tr.prof b { font-weight: 700; }
/* les virages à l'inclinaison choisie : la ligne sous le point, la pastille orange (C13 bis : par les variables communes), la note du panneau */
table.nav tr.nav-turn td { background: rgba(192,137,42,.16); color: #1f1c16; font-family: var(--f-ui); font-weight: 500; font-size: 11.5px; letter-spacing: .3px; white-space: normal; overflow-wrap: anywhere; }
.trn-bad { display: inline-block; padding: 1px 6px; color: var(--ink); background: var(--mp-sig-orange); }
#trn-note { margin: 8px 0 12px; }
.trn-warn { display: block; margin-top: 4px; }
.trn-warn[hidden] { display: none; }
path.rp-turn-bad { stroke: var(--mp-sig-orange-line); }
#map.grid-only { background:
  radial-gradient(ellipse at 30% 20%, rgba(255,255,255,.35), transparent 60%),
  repeating-linear-gradient(0deg, rgba(120,100,60,.035) 0 2px, transparent 2px 5px), #e6dcc2; }
#map.grid-only .leaflet-tile-pane { visibility: hidden; }
/* le fond papier : la carte MapLibre dans le panneau des tuiles, posée comme une couche de Leaflet ; elle ne reçoit aucun geste */
#map .leaflet-gl-layer { position: absolute; left: 0; top: 0; pointer-events: none; }
/* l'altitude du sol au pointeur (lot mp-relief-rp) : au-dessus des panneaux de Leaflet (400), sous ses contrôles (800) ; ne touche rien */
#rp-alt { position: absolute; left: 0; top: 0; z-index: 500; pointer-events: none; font: 500 12px var(--f-ui); letter-spacing: .03em; padding: 4px 8px; background: rgba(26,28,20,.88); color: #e8dcb8; border: 1px solid var(--amber); border-radius: 2px; white-space: nowrap; }
#rp-alt[hidden], #rp-alt-x[hidden] { display: none; }
#rp-alt .rp-alt-l { opacity: .75; }
#rp-alt b { font-weight: 700; }
/* Coordonnées d'un point : le bandeau du pointeur (souris seulement, en bas à droite : le bas gauche est aux Menaces et à la Règle) et la bulle du clic droit ou de l'appui long */
.co-bar { font: 500 12px var(--f-ui); letter-spacing: .03em; padding: 4px 8px; background: rgba(26,28,20,.88); color: #e8dcb8; border: 1px solid var(--amber); border-radius: 2px; white-space: nowrap; pointer-events: none; font-variant-numeric: tabular-nums; }
.co-bar[hidden] { display: none; }
.co-bar .co-bk { opacity: .75; margin-right: 6px; }
@media (hover: none) { .co-bar { display: none; } }
@media print { .co-bar { display: none !important; } }
.co-popup .leaflet-popup-content { min-width: 230px; }
.co-h { font: 700 12px var(--f-ui); letter-spacing: .12em; text-transform: uppercase; margin: 0 34px 8px 0; color: var(--ink); }
.co-row { display: grid; grid-template-columns: 44px 1fr auto; align-items: center; gap: 4px 8px; padding: 5px 0; border-top: 1px dashed rgba(0,0,0,.25); }
.co-k { font: 700 12px var(--f-ui); letter-spacing: .08em; opacity: .7; }
.co-v { font-family: var(--f-typewriter); font-size: 13px; white-space: nowrap; user-select: all; -webkit-user-select: all; font-variant-numeric: tabular-nums; }
.co-cp { font: 600 12px var(--f-ui); min-height: 32px; min-width: 64px; padding: 0 10px; border: 1px solid var(--ink); background: transparent; color: var(--ink); border-radius: 2px; cursor: pointer; }
.co-cp:hover, .co-cp:focus-visible { background: var(--ink); color: var(--paper-light); }
.co-cp.ok { background: var(--amber); border-color: var(--amber-dark); color: var(--ink); }
@media (pointer: coarse) { .co-cp { min-height: 40px; } }
@media (max-width: 719.98px) { .co-row { padding: 2px 0; gap: 2px 6px; } .co-h { margin-bottom: 4px; } .co-popup .leaflet-popup-content { margin: 8px 10px 8px; } }
/* La bulle compacte : la carte est plus étroite que la bulle large ; valeur sur deux lignes */
.co-compact .co-p { display: block; }
#rp-alt-x { position: absolute; left: 0; top: 0; z-index: 500; pointer-events: none; width: 14px; height: 14px; box-sizing: border-box; border: 2px solid var(--amber); border-radius: 50%; }
.panel { overflow-y: auto; padding: 16px; background: var(--olive-deep); counter-reset: sec; }

/* la pastille de repli : neutre, jamais de rouge */
.fallback { position: absolute; z-index: 600; left: 56px; top: 12px; max-width: calc(100% - 56px - 180px); box-sizing: border-box;
  background: rgba(26,28,20,.84); color: #e8dcb8; border: 1px solid rgba(232,220,184,.32); border-radius: 14px;
  font: 500 12px var(--f-ui); letter-spacing: .03em; padding: 5px 12px 5px 9px; display: none; overflow-wrap: anywhere; }
.fallback.show { display: flex; align-items: center; gap: 7px; }
.fallback .fb-dot { flex: 0 0 8px; width: 8px; height: 8px; border-radius: 50%; background: #b5ab94; }
.fallback.short:not(.open) .fb-r { display: none; }
.fallback.short { cursor: pointer; }
body[data-theme] #fallback { color: #e8dcb8; }      /* la pastille garde son texte sous tous les thèmes (la Salle des cartes · jour colorait l'ancien bandeau) */

/* ---------- panneau ---------- */
.ed-section { border: 1px solid var(--khaki); background: rgba(20,24,12,.5); margin-bottom: 14px; min-width: 0; }
.ed-head { font-family: var(--f-stencil); font-weight: 700; color: var(--amber); letter-spacing: 1.5px; font-size: 13px;
  padding: 12px 14px; border-bottom: 1px solid var(--khaki); background: linear-gradient(90deg, rgba(74,82,48,.55), transparent);
  display: flex; justify-content: space-between; align-items: center; }
button.ed-head { width: 100%; box-sizing: border-box; margin: 0; border: 0; border-bottom: 1px solid var(--khaki); text-align: left; }
.ed-head.ui-fold-head { flex-wrap: wrap; justify-content: flex-start; min-height: 44px; }
.ed-head.ui-fold-head small { margin-left: auto; }
.ed-section[data-open="false"] > .ed-body { display: none; }
.ed-title::before { counter-increment: sec; content: counter(sec, decimal-leading-zero) ' '; }
.ed-head small { font-family: var(--f-ui); font-weight: 500; color: var(--mp-text-2); font-size: 12px; letter-spacing: 1px; }
.ed-body { padding: 12px 14px; }
.lbl { display: block; font-size: 12px; letter-spacing: 1.5px; color: var(--amber); text-transform: uppercase; font-weight: 700; margin: 0 0 6px; }
.lbl::before { content: ''; display: inline-block; width: 6px; height: 2px; margin-right: 6px; vertical-align: middle; background: var(--rust); }
.in { background: var(--mp-field-bg); border: 1px solid var(--khaki); border-left: 3px solid var(--amber-dark);
  font-family: var(--f-typewriter); font-weight: 400; font-size: 13px; color: var(--mp-field-fg); padding: 8px 9px; min-height: 40px; width: 100%; min-width: 0; border-radius: 0; }
.in::placeholder { color: var(--mp-field-hint); }
.in:focus { border-left-color: var(--red-stamp); box-shadow: 0 0 0 1px var(--amber); }
select.in { appearance: none; -webkit-appearance: none; padding-right: 22px;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%23b3a789' stroke-width='1.5'/%3E%3C/svg%3E");
  background-repeat: no-repeat; background-position: right 7px center; }
.rn { margin-bottom: 14px; }

/* la rangée d'un point et son en-tête (.pt-head, .pt-row, .pt-num, .pt-del, .gs-*, .pt-blk) et leurs paliers : point_entry_block.py */
.pts-bans { margin: 10px 0 12px; }
.pts-bans:empty { display: none; }
.pts-bans .ui-bandeau, .ed-section .pts-bans .ui-bandeau { margin: 0; }
.pts-bans > * + * { margin-top: 8px; }
.in:disabled { background: transparent; border: 1px dashed var(--amber-dark); color: var(--mp-text-2); -webkit-text-fill-color: var(--mp-text-2);
  text-align: center; cursor: not-allowed; opacity: 1; padding-left: 5px; }
.ed-section .ui-note { margin: 8px 0 0; }
.ed-section .ui-bandeau { margin: 6px 0 12px; }

.hdg { display: flex; gap: 8px; align-items: end; margin-bottom: 12px; flex-wrap: wrap; }
.hdg .tb-group .tb-btn { height: 40px; }
.hdg .decl { width: 110px; }
.hdg + .ui-note { margin: -4px 0 12px; }
.nav-set { gap: 12px 16px; }
.nav-set .gs { width: 132px; }
.nav-set .gs .lbl { white-space: nowrap; }
.nav-set .lbl { margin-bottom: 6px; }
/* lot mp-rp-declinaison : maquette_declinaison.css (valeur pour valeur) — la déclinaison calculée */
.hdg.dv-row { margin-bottom: 8px; }
.dv-year { width: 92px; }
body[data-theme^="archives-"] .dv-year { width: 112px; }       /* sa police est plus large */
.dv-year .in:disabled { opacity: .55; }
.dv-nolbl::before { content: none; }          /* le libellé vide au-dessus de « Forcer » : sans son ► */
.dv-src { font-size: 12px; letter-spacing: .3px; color: var(--mp-text-2); line-height: 1.45; margin: 0 0 12px; }
.dv-src b { color: var(--amber); font-weight: 700; letter-spacing: 1px; text-transform: uppercase; font-size: 12px; margin-right: 6px; }
.dv-src .dv-file { color: #f0e8d6; }
#nav-body .dv-leg { color: var(--red-stamp); letter-spacing: .5px; }   /* la ligne « VAR −2,1° » d'un point : .co.alt.dv-leg */

/* fiche papier */
.sheet { background: var(--paper-light); color: #1f1c16; box-shadow: 0 2px 0 var(--paper-edge), 0 8px 18px rgba(0,0,0,.35); }
.sheet-top { background: #1f1c16; color: #f0e8d6; font-weight: 700; letter-spacing: 2px; font-size: 11px; padding: 6px 12px;
  display: flex; justify-content: space-between; }
table.nav { width: 100%; border-collapse: collapse; font-family: var(--f-mono); font-weight: 400; font-size: 12px; }
table.nav th { font-family: var(--f-ui); font-weight: 700; font-size: 10px; letter-spacing: 1.2px; text-align: left; padding: 6px 6px;
  border-bottom: 2px solid #1f1c16; text-transform: uppercase; }
table.nav td { padding: 5px 6px; border-bottom: 1px solid rgba(31,28,22,.18); vertical-align: top; }
table.nav tr.leg td { background: rgba(31,28,22,.06); color: #463f30; font-size: 12px; white-space: nowrap; }
table.nav td.n { font-family: var(--f-stencil); font-weight: 700; width: 26px; }
table.nav td.nm { font-family: var(--f-ui); font-weight: 700; letter-spacing: .5px; font-size: 12px; overflow-wrap: anywhere; }
table.nav .co { display: block; font-size: 12px; }
table.nav .co.alt { font-family: var(--f-mono); font-weight: 400; letter-spacing: 0; color: #463f30; }
table.nav .co.dms { color: #463f30; }
table.nav td.r { text-align: right; white-space: nowrap; }
table.nav .co.diss { font-weight: 700; color: #1f1c16; }      /* la ligne DISS-15 d'un point : deux valeurs, jamais coupées à l'intérieur (.dv) */
table.nav .co.diss .dv { white-space: nowrap; }
.sheet-diss { border-top: 1px solid rgba(240,232,214,.35); }
.sheet-diss[hidden] { display: none; }
.total { display: flex; justify-content: space-between; padding: 8px 12px; font-weight: 700; letter-spacing: 1.5px; font-size: 12px;
  border-top: 2px solid #1f1c16; }
.total b { font-family: var(--f-mono); font-weight: 400; font-size: 13px; letter-spacing: 0; }

.sheet-top.sub { border-top: 2px solid #f0e8d6; }
#nav-refs-wrap[hidden] { display: none; }


/* ref-blk : une référence, son en-tête de colonnes, sa rangée et sa ligne Position (la ligne Position et le pied des listes : point_entry_block.py) */
.ref-blk { margin-bottom: 10px; padding-bottom: 8px; border-bottom: 1px solid color-mix(in srgb, var(--amber) 22%, transparent); }
.ref-blk:last-child { border-bottom: 0; }
.ref-blk > .pt-row { margin-bottom: 6px; }
.ref-blk.sel .pt-tm-n { background: var(--amber-dark); }
/* La position refusée : un filet --mp-warn au champ (plus fort que les filets des thèmes ; sous Salle des cartes · jour, la teinte du texte de la raison, 3 : 1 sur le fond clair ; sous Archives, la règle des champs refusés du formulaire vaut, ui_block.py), la raison sous la ligne, de la colonne 2 à la dernière ; la cellule du n° descend jusqu'à elle (une rangée de plus par raison ; sous 519,98 px les champs en prennent deux) */
body:not([data-theme^="archives-"]) .pt-pos input.in[aria-invalid="true"]:not(#_):not(#_) { border-color: var(--mp-warn) !important; }
body[data-theme="cartes-jour"] .pt-pos input.in[aria-invalid="true"]:not(#_):not(#_) { border-color: #8a4503 !important; }
.pt-pos .pt-err { grid-column: 2 / -1; margin: 0; font-family: var(--f-ui); font-weight: 500; font-size: 12px; line-height: 16px; }
.pt-pos:has(> .pt-err) > .pt-tm-n { grid-column: 1; grid-row: 1 / span 2; }
.pt-pos:has(> .pt-err ~ .pt-err) > .pt-tm-n { grid-row: 1 / span 3; }
.pt-pos:has(> .pt-err ~ .pt-err ~ .pt-err) > .pt-tm-n { grid-row: 1 / span 4; }
@media (max-width: 479.98px) {
  .pt-pos:has(> .pt-err) > .pt-tm-n { grid-row: 1 / span 3; }
  .pt-pos:has(> .pt-err ~ .pt-err) > .pt-tm-n { grid-row: 1 / span 4; }
  .pt-pos:has(> .pt-err ~ .pt-err ~ .pt-err) > .pt-tm-n { grid-row: 1 / span 5; }
}
/* l'onglet Calques est court : ses mentions passent à la ligne à 12 px, ses marges se resserrent d'autant, à toutes les largeurs */
#sec-layers .ed-body { padding-top: 6px; padding-bottom: 6px; }
#sec-layers .ui-note { margin-top: 4px; line-height: 1.25; }
#sec-layers .ui-impbox { margin-top: 6px; }
#sec-layers .ui-impbtn { padding-top: 4px; padding-bottom: 4px; }

/* ---------- carte : marqueurs et étiquettes ---------- */
/* temps écoulé sous le nom de chaque point ; chiffres des minutes ; boîtes de branche */
.wp-time { position: absolute; left: 34px; top: 22px; white-space: nowrap; font-family: var(--f-mono); font-weight: 400; font-size: 11px;
  line-height: 16px; color: #f0e8d6; background: var(--route); padding: 0 5px; }
.rp-tick-icon, .rp-tickn-icon { width: 0; height: 0; }
.rp-tick { position: absolute; top: -2.25px; height: 4.5px; transform-origin: 50% 50%; background: #f4ecd8; }      /* le liseré crème */
.rp-tick > i { position: absolute; left: 0; right: 0; top: 1px; height: 2.5px; background: var(--route); }
.rp-tickn { display: inline-block; white-space: nowrap; transform: translate(-50%, -50%); font-family: var(--f-condensed); font-weight: 700; font-size: 12.5px; line-height: 1;
  color: var(--route); background: transparent;
  text-shadow: 0 0 2px rgba(240,232,214,.95), 0 0 2px rgba(240,232,214,.95), 0 0 3px rgba(240,232,214,.8); }
.lb-icon { width: 0; height: 0; }
.lb-pos { position: absolute; left: 0; top: 0; width: 0; height: 0; }
.lb { position: absolute; transform-origin: 50% 50%; box-sizing: border-box; user-select: none; -webkit-user-select: none; touch-action: none;
  filter: drop-shadow(0 1px 2px rgba(31,28,22,.55)); font-family: var(--f-mono); font-weight: 400; font-size: 12px; color: #1f1c16; }
.lb .lb-shape { position: absolute; left: 0; top: 0; display: block; overflow: visible; pointer-events: none; z-index: 0; }   /* « .leaflet-map-pane svg » lui donnerait z-index 200 */
.lb-bg { fill: rgba(240,232,214,.94); stroke: var(--route); stroke-width: 1.6; stroke-linejoin: miter; }
.lb-ln { fill: none; stroke: var(--route); stroke-width: 1.6; }
.lb-r { position: absolute; z-index: 1; left: 0; width: 100%; height: 19px; line-height: 19px; text-align: center; white-space: nowrap; }
.lb-r.lb-ete { color: var(--route); }
.lb-r.lb-auto { font-style: italic; color: var(--mp-sig-orange); }
.lb-r.lb-auto.lb-plain { color: inherit; }
.lb-r.lb-err { color: var(--mp-sig-red); }
.lb-nm { position: absolute; z-index: 1; left: 0; width: 100%; height: 16px; line-height: 16px; padding: 0 4px; text-align: center; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  font-family: var(--f-condensed); font-weight: 700; font-size: 12px; letter-spacing: 1px; color: var(--route); }
.wp-icon { width: 30px; height: 30px; }
.wp-dot { width: 30px; height: 30px; border-radius: 50%; border: 3px solid var(--route); background: rgba(240,232,214,.92);
  font-family: var(--f-stencil); font-weight: 700; color: var(--route); display: flex; align-items: center; justify-content: center;
  font-size: 13px; box-shadow: 0 0 0 2px rgba(31,28,22,.55); }
.wp-dot.sel { background: var(--route); color: #f0e8d6; }
.wp-lbl { position: absolute; left: 34px; top: 2px; display: flex; flex-direction: column; align-items: flex-start; gap: 2px; }      /* le nom et l'heure d'un seul tenant, posés par placeNoneLabels */
.wp-lbl .wp-name, .wp-lbl .wp-time { position: static; }
.wp-name { position: absolute; left: 34px; top: 2px; white-space: nowrap; font-family: var(--f-ui); font-weight: 700; font-size: 12px;
  letter-spacing: 1px; color: #1f1c16; background: rgba(240,232,214,.88); padding: 1px 6px; border-left: 3px solid var(--route); }
.leg-label { white-space: nowrap; font-family: var(--f-mono); font-size: 11.5px; font-weight: 400; color: #f0e8d6; background: rgba(31,28,22,.86);
  padding: 2px 6px; transform: translate(-50%, -50%); display: inline-block; border: 1px solid var(--route); }
.leg-label-icon { width: 0; height: 0; }
.ins-icon { width: 18px; height: 18px; }
.ins { width: 18px; height: 18px; border-radius: 50%; background: #f0e8d6; border: 2px solid var(--route); color: var(--route); box-shadow: 0 0 0 1px rgba(31,28,22,.6);
  font-weight: 700; font-size: 13px; line-height: 13px; text-align: center; }
.mgrs-canvas { position: absolute; left: 0; top: 0; pointer-events: none; }
/* points de référence : un losange de 24 px, sa lettre, le nom sur l'étiquette papier des points */
.rf-icon { width: 24px; height: 24px; }
.rf-dot { width: 24px; height: 24px; box-sizing: border-box; transform: rotate(45deg); background: #1f1c16; border: 2px solid #f0e8d6;
  display: flex; align-items: center; justify-content: center; box-shadow: 0 0 0 1.5px rgba(31,28,22,.55); }
.rf-dot span { transform: rotate(-45deg); font-family: var(--f-ui); font-weight: 700; font-size: 13px; line-height: 1; color: #f0e8d6; }
.rf-dot.sel { background: var(--route); }
.rf-icon .wp-name { left: 34px; top: 2px; }
/* au doigt : le point de route (30 px) et le point de référence (24 px) répondent sur 44 × 44 px centrés, par une zone invisible (le toucher et le glisser y prennent le repère) ; le dessin ne change pas.
   Les repères d'aérodrome (12 px) n'en ont pas : ils se recouvriraient et prendraient les touchers destinés à la carte */
@media (pointer: coarse) {
  .wp-icon::before, .rf-icon::before { content: ''; position: absolute; left: 50%; top: 50%; width: 44px; height: 44px; margin: -22px 0 0 -22px; z-index: -1; clip-path: var(--zone-clip, none); }      /* la zone passe sous le point, le nom et l'heure de son propre repère (et, en dessous, sous ceux des autres) */
}
/* aérodromes : un rond (terrain à piste) ou un carré à « H » (hélistation), dessinés selon le zoom (classes de la couche) */
.af-icon { display: none; box-sizing: border-box; background: #f0e8d6; border: 2.5px solid #1f1c16; }
.af-icon::before { content: ''; position: absolute; left: -9px; top: -9px; right: -9px; bottom: -9px; }
.af-a { width: 12px; height: 12px; border-radius: 50%; }
.af-a::after { content: ''; position: absolute; left: 50%; top: 50%; width: 4px; height: 4px; margin: -2px 0 0 -2px; border-radius: 50%; background: #1f1c16; }
.af-h { width: 10px; height: 10px; border-width: 2px; align-items: center; justify-content: center; }
.af-h b { font-family: var(--f-ui); font-weight: 700; font-size: 8px; line-height: 1; color: #1f1c16; }
.af-name { display: none; position: absolute; left: 14px; top: 50%; transform: translateY(-50%); white-space: nowrap;
  font-family: var(--f-ui); font-weight: 500; font-size: 11px; line-height: 1.3; color: #1f1c16; background: rgba(240,232,214,.8); padding: 0 4px; }
.af-h .af-name { left: 12px; }
.leaflet-airfields-pane.afz7 .af-a { display: block; }
.leaflet-airfields-pane.afz10 .af-h { display: flex; }
.leaflet-airfields-pane.afz9 .af-a .af-name { display: block; }
.leaflet-airfields-pane.afz12 .af-h .af-name { display: block; }
/* ce que pose un toucher sur la carte : Point · Réf. */
.tapmode { background: var(--olive-deep); border: 2px solid var(--amber-dark); box-shadow: 0 2px 8px rgba(0,0,0,.4); }
.tapmode .tb-btn { height: 36px; min-width: 0; padding: 0 10px; font-size: 12px; letter-spacing: 1px; }
/* villes DCS (lot rp-v1.5.0) : un point de 5 px et le nom à côté, posés sans chevauchement (pane « towns », z-index 370) ;
   le rectangle de l'étiquette est celui du bloc .tw, calculé en pixels (voir syncTowns) */
.tw-icon { width: 0; height: 0; }
.tw { position: absolute; display: block; cursor: pointer; }
.tw-dot { position: absolute; display: block; box-sizing: border-box; width: 5px; height: 5px; border-radius: 50%; background: #2e2a22; border: 1px solid #f0e8d6; }
.tw-nm { position: absolute; display: block; white-space: nowrap; font-family: var(--f-condensed); font-weight: 500; font-size: 11px; line-height: 13px; color: #2e2a22;
  text-shadow: 0 0 2px rgba(240,232,214,.95), 0 0 2px rgba(240,232,214,.95), 0 0 3px rgba(240,232,214,.8); }
.tw-nm.tw-cap { font-weight: 700; }     /* un nom entièrement en capitales (une grande ville) : Oswald 700, déjà embarquée */
/* recherche sur la carte : la loupe en tête de la colonne du haut à gauche, son panneau à sa droite, l'anneau qui signale le résultat */
.rp-search .rp-search-btn { display: flex; align-items: center; justify-content: center; color: #1f1c16; }
.rp-search .rp-search-btn svg { display: block; width: 16px; height: 16px; flex: none; }
.rp-full .rp-full-btn { display: flex; align-items: center; justify-content: center; color: #1f1c16; }
.rp-full .rp-full-btn svg { display: block; width: 18px; height: 18px; flex: none; }
/* enfoncé : le fond est l'ambre d'action du thème (--amber, qui sous Salle des cartes devient --mp-action : l'or de la nuit, le marine du jour) et l'icône la couleur « sur l'action » du thème (--mp-on-action : toujours lisible sur ce fond) ; le repli (#1f1c16) est celui d'avant */
.leaflet-bar .rp-full-btn[aria-pressed="true"], .leaflet-bar .rp-full-btn[aria-pressed="true"]:hover { background: var(--amber); color: var(--mp-on-action, #1f1c16); }
.rp-full .rp-full-btn:focus-visible { outline: 2px solid currentColor; outline-offset: -3px; }       /* l'anneau suit la couleur de l'icône : lisible sur le fond clair du repos comme sur le fond d'action (l'ambre-sombre d'avant : 2,4 : 1 sur l'ambre, un filet clair sous Salle des cartes · jour) */
.sr-panel { position: absolute; top: 0; left: calc(100% + 6px); pointer-events: auto; box-sizing: border-box;
  background: var(--olive-deep); border: 2px solid var(--amber-dark); box-shadow: 0 2px 8px rgba(0,0,0,.4); cursor: default; }
.sr-panel[hidden] { display: none; }
.sr-head { display: flex; align-items: stretch; height: 44px; }
.sr-in { flex: 1 1 auto; min-width: 0; height: 44px; box-sizing: border-box; margin: 0; padding: 0 12px; border: 0; border-radius: 0; outline: none; -webkit-appearance: none; appearance: none;
  background: var(--mp-field-bg); color: var(--mp-field-fg); font-family: var(--f-ui); font-weight: 500; font-size: 16px; }
.sr-in::placeholder { color: var(--mp-field-hint); opacity: 1; }
.sr-in::-webkit-search-cancel-button, .sr-in::-webkit-search-decoration { -webkit-appearance: none; display: none; }
.sr-in:focus { box-shadow: inset 0 -3px 0 var(--amber); }
.sr-x { flex: none; width: 44px; height: 44px; margin: 0; padding: 0; border: 0; border-left: 1px solid var(--khaki); background: transparent; color: var(--paper);
  font-family: var(--f-ui); font-weight: 500; font-size: 24px; line-height: 1; cursor: pointer; }
.sr-x:hover, .sr-x:focus-visible { background: var(--olive); color: var(--amber); }
.sr-list { overflow-y: auto; overscroll-behavior: contain; scrollbar-width: thin; scrollbar-color: var(--amber-dark) transparent; }
.sr-list[hidden] { display: none; }
.sr-row { display: flex; align-items: center; gap: 10px; min-height: 44px; box-sizing: border-box; padding: 0 12px; border-top: 1px solid rgba(168,154,114,.25); cursor: pointer; user-select: none; -webkit-user-select: none; }
.sr-row.active { background: var(--olive); }
.sr-row.none { cursor: default; }
.sr-nm { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-family: var(--f-ui); font-weight: 500; font-size: 13px; color: var(--paper-light); }
.sr-kd { flex: 0 1 auto; min-width: 0; max-width: 50%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-family: var(--f-ui); font-weight: 500; font-size: 12px; letter-spacing: 1px; color: var(--amber); }
.sr-ring-icon { width: 0; height: 0; }
.sr-ring { position: absolute; left: 0; top: 0; display: block; box-sizing: border-box; width: 12px; height: 12px; margin: -6px 0 0 -6px; border: 3px solid #ff6a00; border-radius: 50%;
  background: transparent; pointer-events: none; animation: sr-pulse 1s ease-out 3 both; }
@keyframes sr-pulse {
  from { width: 12px; height: 12px; margin: -6px 0 0 -6px; opacity: 1; }
  to { width: 44px; height: 44px; margin: -22px 0 0 -22px; opacity: 0; }
}
@media (prefers-reduced-motion: reduce) { .sr-ring { animation: none; width: 32px; height: 32px; margin: -16px 0 0 -16px; } }
.leaflet-control-attribution { font-family: var(--f-ui); font-weight: 500; font-size: 12px !important; background: rgba(240,232,214,.8) !important; }
/* les crédits de la carte : repliés sous un petit « i » (bas à droite) tant que la carte n'a pas la classe rp-attr-open */
.leaflet-container:not(.rp-attr-open) .leaflet-control-attribution { display: none; }
.rp-info { position: relative; display: block; box-sizing: border-box; width: 28px; height: 28px; margin: 0; padding: 0; border-radius: 50%; background: rgba(26,28,20,.85); border: 1px solid rgba(232,220,184,.45);
  color: #e8dcb8; font: italic 700 14px/26px Georgia, serif; text-align: center; cursor: pointer; }
.rp-info:hover, .rp-info[aria-expanded="true"] { border-color: #e8dcb8; }
.rp-info:focus-visible { outline: 2px solid #e8dcb8; outline-offset: 2px; }
@media (pointer: coarse) { .rp-info::after { content: ''; position: absolute; inset: -9px; } }       /* 28 px visibles, 44 px de zone de toucher */
/* les lettres des routes : un carré de 20 px au départ de chaque route (le fond est posé par le code : la couleur de la route) */
.rp-letter { box-sizing: border-box; width: 20px; height: 20px; display: flex; align-items: center; justify-content: center; border: 2px solid #f4ecd8; border-radius: 3px; box-shadow: 0 0 0 1px rgba(31,28,22,.55);
  font: 700 12px/1 var(--f-ui); color: #f4ecd8; pointer-events: none; }
/* la légende des routes (bas à gauche) : un filtre, une case par route */
.rp-leg { display: flex; flex-direction: column; box-sizing: border-box; max-width: calc(100% - 20px); background: rgba(26,28,20,.92); color: #e8dcb8; border: 1px solid var(--amber); border-radius: 2px; font: 500 12px/1.3 var(--f-ui); }
.rp-leg[hidden] { display: none; }
.rp-leg-h { flex: none; display: flex; align-items: center; justify-content: space-between; gap: 10px; padding-left: 10px; }
.rp-leg-t { font-weight: 700; font-size: 12px; letter-spacing: .14em; text-transform: uppercase; color: #c8923a; }
.rp-leg-fold, .rp-leg-tab { box-sizing: border-box; margin: 0; padding: 0; border: 0; background: transparent; color: #e8dcb8; font: 500 12px var(--f-ui); cursor: pointer; }
.rp-leg-fold { width: 44px; height: 44px; font-size: 14px; }
.rp-leg-tab { display: flex; align-items: center; gap: 8px; height: 44px; padding: 0 10px; }
.rp-leg-fold:hover, .rp-leg-tab:hover { color: #fff; }
.rp-leg-fold:focus-visible, .rp-leg-tab:focus-visible, .rp-leg-row input:focus-visible { outline: 2px solid #e8dcb8; outline-offset: -3px; }
.rp-leg-folded { height: 44px; }
.rp-leg-folded .rp-leg-tab { margin: -1px 0; }
.rp-gridpad .rp-leg { margin-left: 36px; }       /* la grille affichée : la légende à droite de la colonne des chiffres, au-dessus de la rangée du bas */
.rp-gridpad #rp-thr:not(.thr-pill) { left: 36px; max-width: calc(100% - 46px); }
.rp-leg-sq { display: inline-block; flex: none; width: 10px; height: 10px; box-sizing: border-box; }
.rp-leg-sq.mine { box-shadow: 0 0 0 1px #f4ecd8; margin: 0 1px; }
.rp-leg-rows { flex: 1 1 auto; min-height: 0; overflow-y: auto; overscroll-behavior: contain; scrollbar-width: thin; }
.rp-leg-row { display: flex; align-items: center; gap: 8px; min-height: 28px; box-sizing: border-box; padding: 0 10px; cursor: pointer; }
.rp-leg-row.mine { cursor: default; }
.rp-leg-row input:focus-visible:not(#_):not(#_):not(#_) { outline-offset: 0; }       /* la liste défile : l'anneau tient dans la rangée de 28 px, il n'est pas coupé */
.rp-leg-sw { flex: none; display: block; }
.rp-leg .tbm-chip { margin-right: 0; }
.rp-leg-nm { max-width: 150px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.rp-leg-act { flex: none; color: #c8923a; white-space: nowrap; }
@media (pointer: coarse) { .rp-leg-row { min-height: 44px; } }
.leaflet-container { font-family: var(--f-ui); }
body, body[data-theme] { --route: #1a1a1a; }      /* ma route est toujours à l'encre noire (ROUTE_INK), sur tous les thèmes */

/* ---------- fenêtres du Route Tool (au style de la fenêtre d'import du Datacard Generator) ---------- */
.rt-modal[hidden] { display: none !important; }
.rt-modal { position: fixed; inset: 0; z-index: 10000; display: flex; align-items: center; justify-content: center; padding: 16px; }
.rt-backdrop { position: absolute; inset: 0; background: rgba(0,0,0,.55); backdrop-filter: blur(2px); }
.rt-panel { position: relative; background: var(--paper); color: var(--ink); border: 2px solid var(--ink); border-radius: 4px;
  padding: 24px 28px; max-width: 520px; width: 100%; max-height: 92vh; max-height: 92dvh; overflow-y: auto; box-shadow: 0 8px 40px rgba(0,0,0,.5);
  font-family: var(--f-typewriter); font-weight: 400; }
.rt-close { position: absolute; top: 4px; right: 6px; width: 44px; height: 44px; background: none; border: none; color: var(--ink);
  font-size: 24px; line-height: 1; cursor: pointer; padding: 0; font-family: inherit; }
.rt-close:hover, .rt-close:focus-visible { color: var(--amber-dark); }
.rt-panel h2 { font-family: var(--f-stencil); font-weight: 700; font-size: 24px; letter-spacing: 2px; margin: 0 40px 14px 0; text-transform: uppercase; overflow-wrap: anywhere; }
.rt-file { font-size: 12px; margin: 0 0 14px; overflow-wrap: anywhere; opacity: .85; }
.rt-block { margin-bottom: 14px; }
.rt-lbl { display: block; font-family: var(--f-stencil); font-weight: 700; font-size: 13px; letter-spacing: 2px; text-transform: uppercase; margin: 0 0 6px; }
.rt-in { display: block; width: 100%; min-width: 0; min-height: 44px; padding: 8px 10px; background: rgba(255,255,255,.35); color: var(--ink);
  border: 1px solid var(--ink); border-radius: 2px; font-family: var(--f-typewriter); font-weight: 400; font-size: 13px; }
.rt-in:focus { outline: 2px solid var(--amber); outline-offset: 2px; }
/* la liste Théâtre prend le composant des listes de la barre (le <select> reste, masqué) ; même aspect fermé que le <select> */
.rt-in.tbm-trigger { display: block; text-align: start; cursor: pointer; padding-right: 28px;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%231f1c16' stroke-width='1.5'/%3E%3C/svg%3E");
  background-repeat: no-repeat; background-position: right 10px center; }
.rt-in.tbm-trigger .tbm-lbl { margin: 0; padding: 0; }
select.rt-in { appearance: none; -webkit-appearance: none; padding-right: 28px; cursor: pointer;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%231f1c16' stroke-width='1.5'/%3E%3C/svg%3E");
  background-repeat: no-repeat; background-position: right 10px center; }
.rt-note { font-size: 12px; line-height: 1.45; margin: 6px 0 0; opacity: .8; overflow-wrap: anywhere; }
.rt-warn { opacity: 1; border-left: 3px solid var(--amber-dark); padding-left: 8px; }
.rt-warn[hidden] { display: none; }
.rt-list { max-height: 280px; overflow-y: auto; border: 1px solid rgba(0,0,0,.25); border-radius: 2px; padding: 4px 10px; margin-bottom: 14px; background: rgba(255,255,255,.25); }
.rt-row { display: flex; align-items: center; gap: 10px; min-height: 44px; padding: 6px 0; font-size: 13px; cursor: pointer; }
.rt-row + .rt-row { border-top: 1px dashed rgba(0,0,0,.2); }
.rt-nm { flex: 1 1 auto; min-width: 0; overflow-wrap: anywhere; }
.rt-n { flex: none; font-size: 12px; opacity: .75; white-space: nowrap; }
.rt-btn { min-height: 44px; min-width: 44px; padding: 8px 18px; background: transparent; color: var(--ink); border: 2px solid var(--ink); border-radius: 2px;
  font-family: var(--f-stencil); font-weight: 700; font-size: 13px; letter-spacing: 2px; line-height: 1.25; text-transform: uppercase; text-align: center;
  cursor: pointer; flex: 1 1 auto; overflow-wrap: anywhere; }
.rt-btn:hover, .rt-btn:focus-visible { background: rgba(0,0,0,.06); border-color: var(--amber-dark); }
.rt-fn { text-transform: none; letter-spacing: 1px; }
.rt-btn.go { background: var(--amber); color: #f6efdc; border-color: var(--amber); }
.rt-btn.go:hover, .rt-btn.go:focus-visible { background: var(--ink); border-color: var(--ink); color: #f6efdc; }
.rt-btn:disabled { opacity: .4; cursor: not-allowed; pointer-events: none; }
@media (max-width: 719.98px) {
  .rt-panel { padding: 18px 16px; }
  .rt-panel h2 { font-size: 16px; letter-spacing: 1.5px; }
  .rt-btn { padding: 8px 12px; letter-spacing: 1.5px; }
}
@media print { .rt-modal { display: none; } }

/* ---------- la fiche d'un aérodrome (lot rp-fiche-aerodrome) : une visionneuse, ouverte en mode Lire sur un terrain ---------- */
#fiche { touch-action: none; }
#fiche .rt-panel { display: flex; flex-direction: column; height: 94vh; height: 94dvh; max-height: none; overflow: hidden; padding: 14px 14px 8px; }
#fiche .rt-panel h2 { flex: none; margin: 0 40px 2px 0; }
/* à partir de 720 px, la largeur suit la page affichée (--fi-w, posée par ficheSize) : 520 px au moins, 96vw au plus */
@media (min-width: 720px) { #fiche .rt-panel { max-width: min(var(--fi-w, 520px), 96vw); } }
/* la fiche et la carte sont des documents : leurs textes gardent les tailles d'origine (hors de l'échelle de l'interface) */
#fiche .rt-panel h2 { font-size: 18px; }
@media (max-width: 719.98px) { #fiche .rt-panel h2 { font-size: 18px; } }
.fi-type { flex: none; margin: 0 0 12px; font-family: var(--f-stencil); font-weight: 700; font-size: 12px; letter-spacing: 2px; line-height: 1.3; text-transform: uppercase; opacity: .7; }
.fi-tabs { flex: none; display: flex; flex-wrap: wrap; gap: 8px; margin: 0 0 10px; }
.fi-tabs:empty { display: none; }
.fi-tabs .rt-btn { flex: 1 1 auto; height: 40px; min-height: 40px; padding: 0 12px; font-size: 12px; }
.fi-tabs .rt-btn[aria-pressed="true"], .fi-tabs .rt-btn[aria-pressed="true"]:hover, .fi-tabs .rt-btn[aria-pressed="true"]:focus,
.fi-tabs .rt-btn[aria-pressed="true"]:focus-visible { background: var(--amber); color: #f6efdc; border-color: var(--amber); }
.fi-scene { position: relative; flex: 1 1 auto; min-height: 0; overflow: hidden; background: #2a261d; border: 2px solid var(--ink); border-radius: 0;
  touch-action: none; user-select: none; -webkit-user-select: none; -webkit-touch-callout: none; cursor: grab; }
.fi-scene img { position: absolute; left: 0; top: 0; max-width: none; max-height: none; transform-origin: 0 0; pointer-events: none;
  user-select: none; -webkit-user-select: none; -webkit-user-drag: none; }
.fi-msg { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 12px; padding: 20px; text-align: center; color: #e9dfc4; cursor: default; }
.fi-msg[hidden] { display: none; }
.fi-msg b { font-family: var(--f-stencil); font-weight: 700; font-size: 24px; letter-spacing: 3px; line-height: 1.2; text-transform: uppercase; color: #e9dfc4; }
.fi-msg span { max-width: 360px; font-size: 13px; line-height: 1.5; color: #e9dfc4; }
.fi-foot { flex: none; display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px 16px; margin-top: 8px; font-size: 12px; opacity: .8; }
.fi-foot p { margin: 0; line-height: 1.5; overflow-wrap: anywhere; }
@media (max-width: 719.98px) {
  #fiche.rt-modal { padding: 0; }
  #fiche .rt-panel { width: 100%; max-width: none; height: 100vh; height: 100dvh; border: 0; border-radius: 0; box-shadow: none; padding: 12px 12px 8px; }
}

/* ---------- calques CombatFlite (lot rp-v1.4.0) ---------- */
.ed-section[hidden] { display: none; }
/* le pane des calques (z-index 390) : le tracé vectoriel dessous, les symboles et les noms (marqueurs) dessus ;
   « .leaflet-map-pane svg » donnerait z-index 200 à son SVG, au-dessus de tout marqueur de petite ordonnée */
.leaflet-map-pane .leaflet-layers-pane > svg { z-index: 0; max-width: none !important; max-height: none !important; }
.cf-pt-icon { width: 18px; height: 18px; }
.cf-pt-icon::before { content: ''; position: absolute; left: -9px; top: -9px; right: -9px; bottom: -9px; }   /* toucher de 36 px */
.cf-pt-icon svg { position: absolute; left: 0; top: 0; z-index: 0; display: block; overflow: visible; pointer-events: none; }
.cf-pt-nm { position: absolute; z-index: 1; left: 22px; top: 50%; transform: translateY(-50%); white-space: nowrap; pointer-events: none;
  font-family: var(--f-condensed); font-weight: 500; font-size: 10.5px; line-height: 1.2; color: #1f1c16;
  text-shadow: 0 0 2px rgba(240,232,214,.95), 0 0 2px rgba(240,232,214,.95), 0 0 3px rgba(240,232,214,.8); }
.cf-name-icon, .cf-tx-icon { width: 0; height: 0; }
.cf-name { position: absolute; z-index: 1; display: inline-block; transform: translate(-50%, -50%); white-space: nowrap; pointer-events: none;
  font-family: var(--f-condensed); font-weight: 700; font-size: 11px; line-height: 1;
  text-shadow: 0 0 2px rgba(240,232,214,.95), 0 0 2px rgba(240,232,214,.95), 0 0 3px rgba(240,232,214,.8); }
.cf-name-halo { text-shadow: 0 0 2px rgba(27,27,27,.95), 0 0 2px rgba(27,27,27,.95), 0 0 3px rgba(27,27,27,.85); }       /* le nom d'un objet clair d'un calque Battleground : une ombre sombre */
.cf-tx { position: absolute; z-index: 1; display: block; transform: translate(-50%, -50%); box-sizing: border-box; white-space: pre; text-align: center;
  font-family: var(--f-condensed); line-height: 1.15; padding: 2px 6px; user-select: none; -webkit-user-select: none; }
.cf-popup .leaflet-popup-content-wrapper { background: var(--paper-light); color: var(--ink); border: 2px solid var(--ink); border-radius: 2px; box-shadow: 0 4px 16px rgba(0,0,0,.45); }
.cf-popup .leaflet-popup-tip { background: var(--paper-light); box-shadow: none; }
.cf-popup .leaflet-popup-content { margin: 10px 14px 12px; min-width: 150px; font-family: var(--f-typewriter); font-weight: 400; font-size: 12px; line-height: 1.45; }
.cf-popup a.leaflet-popup-close-button { top: 0; right: 0; width: 44px; height: 44px; padding: 0; font: 400 24px/44px var(--f-typewriter); color: var(--ink); text-align: center; }
.cf-popup a.leaflet-popup-close-button:hover, .cf-popup a.leaflet-popup-close-button:focus-visible { color: var(--amber-dark); }
.cf-f-nm { font-family: var(--f-condensed); font-weight: 700; font-size: 13px; letter-spacing: .5px; line-height: 1.25; margin: 0 0 4px; padding-right: 30px; overflow-wrap: anywhere; }
.cf-f-l { overflow-wrap: anywhere; }
.cf-f-mgrs { font-family: var(--f-mono); font-weight: 400; margin-top: 2px; }
.cf-f-note { white-space: normal; margin-top: 4px; overflow-wrap: anywhere; }
.cf-f-tasks { margin-top: 6px; border-top: 1px solid var(--khaki); padding-top: 4px; }
.cf-f-th { font-size: 12px; text-transform: uppercase; letter-spacing: .06em; color: var(--ink-faded); }
.cf-f-task { display: grid; grid-template-columns: auto 1fr; column-gap: 8px; margin-top: 3px; font-size: 12px; overflow-wrap: anywhere; }
.cf-f-task span { text-align: right; color: var(--ink-faded); }
.cf-f-task i { grid-column: 1 / 3; font-style: normal; font-size: 12px; color: var(--ink-faded); }
.cf-f-links { display: flex; flex-wrap: wrap; gap: 4px 10px; margin-top: 5px; font-size: 12px; }
.cf-f-links a { color: inherit; text-decoration: underline; }
.cf-f-by { margin-top: 6px; font-size: 12px; color: var(--ink-faded); overflow-wrap: anywhere; }
/* les images d'un objet : la vignette de la fiche (une boîte de hauteur fixe : la fiche ne bouge pas quand l'image arrive), puis la vue en grand */
.cf-f-img { position: relative; display: block; width: 100%; height: 120px; margin: 6px 0 0; padding: 0; overflow: hidden; background: rgba(31,28,22,.1); border: 1px solid var(--khaki); border-radius: 0; cursor: zoom-in; color: inherit; font: inherit; }
.cf-fiche.cf-has-img { width: 252px; max-width: 100%; }
.cf-f-img:disabled { cursor: default; }
.cf-f-img:focus-visible { outline: 2px solid var(--amber-dark); outline-offset: 2px; }
.cf-f-img img { display: block; width: 100%; height: 100%; object-fit: cover; }
.cf-f-img-n { position: absolute; right: 4px; bottom: 4px; padding: 3px 6px; background: rgba(20,17,10,.82); color: #f0e8d6; font: 500 12px/1 var(--f-mono); letter-spacing: .5px; }
.cf-img-off { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px; width: 100%; height: 100%; padding: 8px; text-align: center; font-family: var(--f-typewriter); font-size: 12px; line-height: 1.3; color: var(--ink-faded); }
.cf-img-off svg { width: 28px; height: 28px; flex: none; }
@media (max-width: 719.98px) { .cf-f-img { height: 84px; } }       /* au téléphone la carte est basse : la fiche doit y tenir */
.cf-view { z-index: 10100; padding: 0; }
.cf-view .ui-backdrop { background: rgba(8,8,6,.93); }
.cf-view, .cf-view-stage { touch-action: none; overscroll-behavior: contain; }       /* le doigt est à nous (pincer, déplacer, glisser) : le navigateur ne zoome ni ne fait défiler la page */
.cf-view-stage { position: absolute; inset: 52px 12px 12px; display: flex; align-items: center; justify-content: center; overflow: hidden; cursor: zoom-in; }
.cf-view-stage.cf-z { cursor: grab; }
.cf-view-stage.cf-z.cf-drag { cursor: grabbing; }
.cf-view-img { display: block; max-width: 100%; max-height: 100%; object-fit: contain; background: #000; box-shadow: 0 8px 40px rgba(0,0,0,.6); -webkit-user-drag: none; user-select: none; transform-origin: 50% 50%; will-change: transform; }
.cf-view .cf-img-off { width: min(360px, 100%); height: 220px; color: #e3d8bd; border: 1px dashed #807454; }
.cf-view .ui-close { z-index: 2; color: #f0e8d6; background: rgba(20,17,10,.7); }
.cf-view-nav { position: absolute; z-index: 2; top: 50%; margin-top: -22px; width: 44px; height: 44px; padding: 0; background: rgba(20,17,10,.72); color: #f0e8d6; border: 1px solid #807454; border-radius: 0; font: 400 24px/1 var(--f-ui); cursor: pointer; }
.cf-view-nav[hidden] { display: none; }
.cf-view-prev { left: 6px; }
.cf-view-next { right: 6px; }
.cf-view-nav:hover, .cf-view-nav:focus-visible, .cf-view .ui-close:hover, .cf-view .ui-close:focus-visible, .cf-view-fit:hover, .cf-view-fit:focus-visible { border-color: #c0892a; color: #e0a84a; }
/* le repère du niveau (« ×2 ») et le retour à la taille ajustée : en bas de la vue, seulement quand l'image est agrandie */
.cf-view-z { position: absolute; z-index: 1; left: 108px; bottom: 12px; min-height: 44px; display: flex; align-items: center; padding: 0 10px; background: rgba(20,17,10,.82); color: #f0e8d6; border: 1px solid #807454; font: 500 13px/1 var(--f-mono); letter-spacing: 0; pointer-events: none; }
.cf-view-fit { position: absolute; z-index: 2; right: 12px; bottom: 12px; min-width: 44px; min-height: 44px; padding: 0 14px; background: rgba(20,17,10,.82); color: #f0e8d6; border: 1px solid #807454; border-radius: 0; font: 500 13px/1 var(--f-ui); letter-spacing: .5px; cursor: pointer; }
.cf-view-z[hidden], .cf-view-fit[hidden], .cf-view-zb[hidden] { display: none; }
.cf-view-zb { position: absolute; z-index: 2; bottom: 12px; width: 44px; height: 44px; padding: 0; background: rgba(20,17,10,.82); color: #f0e8d6; border: 1px solid #807454; border-radius: 0; font: 500 24px/1 var(--f-ui); cursor: pointer; }
.cf-view-zout { left: 12px; }
.cf-view-zin { left: 60px; }
.cf-view-zb:hover:not(:disabled), .cf-view-zb:focus-visible { border-color: #c0892a; color: #e0a84a; }
.cf-view-zb:disabled { opacity: .4; cursor: default; }
.cf-view.cf-zoomed .cf-view-nav { opacity: .3; }                                   /* agrandie : les flèches s'estompent (toujours cliquables et focusables), pleines au survol et au focus */
.cf-view.cf-zoomed .cf-view-nav:hover, .cf-view.cf-zoomed .cf-view-nav:focus-visible { opacity: 1; }
.cf-view-n { position: absolute; z-index: 1; top: 0; right: 52px; min-height: 44px; display: flex; align-items: center; padding: 0 8px; font: 500 12px/1 var(--f-mono); letter-spacing: 1px; color: #f0e8d6; }
.cf-view-t { position: absolute; top: 0; left: 0; right: 112px; min-height: 44px; display: flex; align-items: center; padding: 0 16px; font-family: var(--f-condensed); font-weight: 700; font-size: 13px; letter-spacing: .5px; color: #f0e8d6; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
@media print { .cf-view { display: none !important; } }
.cf-fiche .rt-btn { display: block; width: 100%; margin-top: 10px; min-height: 44px; padding: 8px 12px; letter-spacing: 1.5px; font-size: 12px; text-transform: none; }
/* section « Calques » du panneau */
.cf-row { display: flex; align-items: center; gap: 4px; min-height: 44px; }
.cf-vis { display: flex; align-items: center; justify-content: center; width: 44px; height: 44px; flex: none; cursor: pointer; }
.cf-main { flex: 1 1 auto; min-width: 0; display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 0 10px; padding: 4px 0; }
.cf-nm { font-family: var(--f-ui); font-weight: 500; font-size: 13px; color: var(--paper); overflow-wrap: anywhere; }
.cf-n { margin-left: auto; font-family: var(--f-ui); font-weight: 500; font-size: 12px; color: var(--mp-text-2); text-align: right; }
.cf-del { width: 44px; height: 44px; flex: none; padding: 0; border: 1px solid var(--khaki); background: transparent; color: var(--mp-text-2); font-size: 24px; line-height: 1; cursor: pointer; }
.cf-del:hover, .cf-del:focus-visible { border-color: var(--red-faded); color: var(--paper-light); background: var(--rust); }
.cf-meta { display: flex; align-items: center; gap: 4px; flex-basis: 100%; font-family: var(--f-ui); font-weight: 500; font-size: 12px; color: var(--mp-text-2); }
.cf-lock { display: inline-flex; flex: none; }
.cf-lock svg { width: 11px; height: 11px; display: block; }
.cf-ref { border-color: transparent; font-size: 18px; }
.cf-ref:hover, .cf-ref:focus-visible { border-color: var(--amber); background: transparent; color: var(--paper-light); }
.cf-ref:disabled { opacity: .45; cursor: default; }
.cf-clear { width: 100%; height: 44px; margin-top: 8px; }
/* fenêtres « Calques CombatFlite » et « Exporter » : la structure des fenêtres du Route Tool, la livrée de la maquette */
/* le contenu des fenêtres de suite (la fenêtre est une .ui-modal du bloc d'interface commun) */
.ui-modal .rt-block { margin-bottom: 12px; }
.ui-modal .rt-lbl { display: block; margin: 0 0 6px; font-family: var(--f-ui); font-weight: 500; font-size: 12px; letter-spacing: 1.8px; text-transform: uppercase; color: var(--amber); }
.ui-modal .rt-in { background: var(--mp-field-bg); border: 1px solid var(--khaki); border-left: 3px solid var(--amber-dark); border-radius: 0; color: var(--mp-field-fg); }
.ui-modal .rt-in:focus { box-shadow: 0 0 0 1px var(--amber); }
.ui-actions.col { flex-direction: column; flex-wrap: nowrap; align-items: stretch; }
.ui-modal .rt-file { font-size: 12px; margin: 0 0 2px; opacity: 1; color: var(--mp-text-2); }
.ui-modal .rt-note { font-size: 12px; opacity: 1; color: var(--mp-text-2); margin: 0 0 8px; }
.ui-modal .rt-list { max-height: none; overflow: visible; border: none; background: none; padding: 0; margin: 0 0 12px; }
.ui-modal .rt-row { gap: 12px; padding: 0; font-size: 13px; }
.ui-modal .rt-row + .rt-row { border-top: 1px solid rgba(168,154,114,.25); }
.ui-modal .rt-nm { font-weight: 500; }
.ui-modal .rt-n { white-space: normal; text-align: right; max-width: 55%; font-size: 12px; opacity: 1; color: var(--mp-text-2); }
/* la fenêtre « Bandes de carte » (lot bande-carte) : le panneau en colonne ; la liste des branches prend la place qui reste et défile seule */
#bnd-modal .ui-panel { display: flex; flex-direction: column; overflow: hidden; max-height: calc(100dvh - 16px); }
#bnd-modal .ui-panel > * { flex: none; }
#bnd-modal .ui-panel > .bnd-list { flex: 1 1 auto; min-height: 0; max-height: none; overflow: auto; overscroll-behavior: contain; margin: 0; }
#bnd-modal .ui-title { margin-bottom: 8px; }
#bnd-modal .rt-note { margin: 0 0 8px; line-height: 1.4; }
#bnd-modal .rt-lbl { margin: 0; }
.bnd-block { margin: 0 0 8px; }
.bnd-block .rt-lbl { margin: 0 0 6px; }
.bnd-seg { flex-wrap: nowrap; margin: 0; }
.bnd-seg .ui-seg-btn { flex: 1 1 0; min-width: 0; padding: 0 6px; white-space: nowrap; letter-spacing: 1px; }
.bnd-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin: 0 0 4px; }
.bnd-two { display: flex; gap: 6px; }
.bnd-two .ui-btn { padding: 0 12px; }
.bnd-total { margin: 8px 0 6px; font-family: var(--f-ui); font-weight: 700; font-size: 13px; letter-spacing: .5px; color: var(--amber); }
#bnd-modal .ui-actions { margin-top: 4px; }
#bnd-modal .ui-actions .ui-btn[hidden] { display: none; }

/* ---------- plusieurs routes (lot rp-route-du-vol) : la liste, la fenêtre des groupes, la ligne « Routes » du menu Affichage ---------- */
.rs-head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }
.rs-head small { font-family: var(--f-ui); font-weight: 500; font-size: 12px; letter-spacing: 1px; color: var(--mp-text-2); }
.rs-btns { display: flex; gap: 6px; margin-top: 8px; }
.rs-btns .tb-btn { flex: 1 1 0; min-width: 0; padding: 0 6px; font-size: 12px; letter-spacing: 1px; white-space: nowrap; }
.rs-btns .tb-btn[hidden] { display: none; }
#rs-assign { height: 44px; }
.rs-set { margin-bottom: 14px; padding-bottom: 14px; border-bottom: 1px dashed var(--khaki); }
.rs-groups { margin: 8px 0 0; font-size: 12px; letter-spacing: .3px; line-height: 1.45; color: var(--mp-text-2); overflow-wrap: anywhere; }
.rs-groups b { font-family: var(--f-ui); font-weight: 700; font-size: 12px; letter-spacing: 1.5px; text-transform: uppercase; color: var(--amber); margin-right: 6px; }
.rs-groups em { font-style: normal; color: var(--paper); }
.rs-groups.none { opacity: .8; }
/* la fenêtre « Groupes de la route » : la liste des groupes de la fiche, puis « + Ajouter un groupe » */
.ga-new { margin: 0 0 12px; padding-top: 10px; border-top: 1px dashed rgba(168,154,114,.45); }
.ga-new .lbl { margin-bottom: 6px; }
.ga-new-row { display: flex; flex-wrap: wrap; gap: 8px; }
.ga-new-row .in { min-height: 44px; box-sizing: border-box; font-size: 13px; }
.ga-new-row #ga-new-name { flex: 2 1 160px; min-width: 0; width: auto; }
.ga-new-row .ga-side { flex: 1 1 120px; min-width: 0; }
.ga-new-row .ga-side .in { width: 100%; }
.ga-new .rt-note { margin: 6px 0 0; }
.ga-row.rep .rt-two small { color: var(--amber); }
/* une option de liste qui porte un texte à droite (le vol lié d'une route) */
.tbm-opt .tbm-txt { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
.tbm-opt .tbm-note { margin-left: auto; padding-left: 14px; flex: 0 1 auto; min-width: 0; max-width: 48%; overflow: hidden; text-overflow: ellipsis;
  font-family: var(--f-mono); font-weight: 400; font-size: 12px; letter-spacing: 0; text-transform: none; color: var(--mp-text-2); }
.rt-filters { display: flex; gap: 8px; margin: 0 0 10px; flex-wrap: wrap; }
.rt-filters > div { flex: 1 1 100px; min-width: 0; }
.rt-filters > div.nm { flex: 2 1 140px; }
.rt-filters .lbl { margin-bottom: 4px; }
.rt-tools { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 8px; margin: 0 0 8px; }
.rt-tools .rt-cnt { margin-left: auto; font-size: 12px; letter-spacing: .3px; color: var(--mp-text-2); }
.rt-tools[hidden] { display: none; }
.rt-row .rt-two { display: flex; flex-direction: column; min-width: 0; flex: 1 1 auto; }
.rt-row .rt-two small { font-size: 12px; color: var(--mp-text-2); overflow-wrap: anywhere; }
.rt-row.off { opacity: .45; cursor: not-allowed; }
.rt-row.off input { cursor: not-allowed; }
.rt-row .rt-n { display: flex; flex-direction: column; align-items: flex-end; }
.rt-row .rt-n .rt-dup { color: var(--amber); }
.ui-modal .rt-warn { color: var(--paper); border-left: 3px solid var(--amber); padding: 4px 0 4px 10px; background: rgba(0,0,0,.18); }
.ui-modal .rt-filters .in { font-size: 13px; }
.ui-modal .rt-empty { font-size: 12px; color: var(--mp-text-2); margin: 4px 0 12px; }
/* la ligne « Routes » du menu Affichage : le titre et son compte, puis un sélecteur à trois positions */
.dsp-routes { padding: 8px 18px 10px; border-top: 1px solid rgba(168,154,114,.14); }
.dsp-routes-h { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; margin-bottom: 6px; font-family: var(--f-ui); font-weight: 500; font-size: 13px;
  letter-spacing: 1.3px; text-transform: uppercase; color: var(--paper); }
.dsp-seg { display: flex; width: 100%; }
.dsp-seg .tb-btn { flex: 1 1 auto; min-width: 0; height: 36px; padding: 0 4px; font-size: 12px; letter-spacing: .2px; white-space: nowrap; }
.dsp-seg .tb-btn + .tb-btn { border-left: none; }

/* ---------- le menu « Affichage » (lot rp-v1.12.1) : le bouton de la barre et son panneau, au style des listes de la barre (tbm-*) ---------- */
#btn-display, #btn-export-menu { position: relative; color: var(--mp-text); border-color: var(--mp-line); padding-right: 12px; }
#btn-open { color: var(--mp-text); border-color: var(--mp-line); }
/* au doigt, à l'étape 8 (tout ce qui peut partir est parti) : la marque de la barre a 44 px, les boutons à chevron lui rendent leur espacement (2 px à gauche, 3 px à droite) ; aucune cible sous 44 px */
@media (pointer: coarse) {
  .toolbar.tb-st9 .tb-btn { padding-left: 8px; }
  .toolbar.tb-st9 #btn-display, .toolbar.tb-st9 #btn-export-menu { padding-right: 9px; }
}
#btn-display:hover, #btn-display:focus-visible, #btn-open:hover, #btn-open:focus-visible, #btn-export-menu:hover, #btn-export-menu:focus-visible { border-color: var(--mp-text-2); }
#btn-display.dsp-open, #btn-export-menu.dsp-open { border-color: var(--mp-action); }
#btn-display .dsp-chev, #btn-export-menu .dsp-chev { width: 10px; height: 6px; }
#btn-display.dsp-open .dsp-chev, #btn-export-menu.dsp-open .dsp-chev { transform: rotate(180deg); }
.dsp-dot { position: absolute; top: -3px; right: -3px; width: 7px; height: 7px; border-radius: 50%; background: var(--amber); box-shadow: 0 0 0 2px var(--olive-deep); pointer-events: none; }
.dsp-dot[hidden] { display: none; }
.dsp-panel { max-height: min(80vh, 600px); min-width: 240px; padding-bottom: 6px; }
.dsp-sub { font-family: var(--f-ui); font-weight: 500; font-size: 12px; letter-spacing: 1.8px; text-transform: uppercase; color: var(--mp-text-2); padding: 10px 18px 4px; }
.dsp-sub:not(:first-of-type) { border-top: 1px solid rgba(168,154,114,.25); margin-top: 4px; }
.dsp-opt { outline: none; color: var(--mp-text-2); }
.dsp-opt[aria-checked="true"] { color: var(--paper); }
.dsp-opt:focus-visible { background: var(--olive); color: color-mix(in srgb, var(--amber) 55%, #fff); }
.dsp-box { position: relative; width: 15px; height: 15px; flex: none; box-sizing: border-box; border: 1.5px solid var(--khaki); }
.dsp-opt[aria-checked="true"] .dsp-box { background: var(--amber); border-color: var(--amber); }
.dsp-opt[aria-checked="true"] .dsp-box::after { content: ''; position: absolute; left: 3.5px; top: 0.5px; width: 4px; height: 8px; box-sizing: border-box;
  border-right: 2px solid var(--olive-deep); border-bottom: 2px solid var(--olive-deep); transform: rotate(45deg); }
.dsp-opt:hover .dsp-box { border-color: var(--amber); }
.dsp-opt[role="menuitemradio"] .dsp-box { border-radius: 50%; }
.dsp-opt[aria-disabled="true"] .dsp-box { border-style: dashed; border-color: var(--khaki); background: none; }
.dsp-opt[aria-disabled="true"] .dsp-box::after { display: none; }
.dsp-n { margin-left: auto; padding-left: 14px; font-family: var(--f-mono); font-weight: 400; font-size: 12px; letter-spacing: 0; text-transform: none; color: var(--mp-text-2); }

/* ---------- le menu Affichage : le fond et les unités en tête (lot mp-ui-disposition), le menu « … » ---------- */
.dsp-panel { min-width: 260px; }
.dsp-base.dsp-routes { padding-top: 6px; border-top: none; }
/* les fonds : quatre sur la première ligne, trois sur la seconde, chacune de bord à bord ; un fond de plus (ourLayerIds) garde la rangée souple */
.dsp-base .dsp-seg { flex-wrap: wrap; padding-right: 1px; box-sizing: border-box; }
.dsp-base .dsp-seg:has(> .tb-btn:nth-child(7):last-child) { display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); }
.dsp-base .dsp-seg:has(> .tb-btn:nth-child(7):last-child) > .tb-btn { grid-column: span 3; padding: 0 2px; }
.dsp-base .dsp-seg:has(> .tb-btn:nth-child(7):last-child) > .tb-btn:nth-child(n+5) { grid-column: span 4; }
/* sous Salle des cartes (B612, plus large), « Papier sombre » ne tient pas dans un tiers au téléphone : sur la seconde ligne, il prend aux deux autres */
body[data-theme^="cartes-"] .dsp-base .dsp-seg:has(> .tb-btn:nth-child(7):last-child) { grid-template-columns: repeat(24, minmax(0, 1fr)); }
body[data-theme^="cartes-"] .dsp-base .dsp-seg:has(> .tb-btn:nth-child(7):last-child) > .tb-btn { grid-column: span 6; }
body[data-theme^="cartes-"] .dsp-base .dsp-seg:has(> .tb-btn:nth-child(7):last-child) > .tb-btn:nth-child(n+5) { grid-column: span 7; }
body[data-theme^="cartes-"] .dsp-base .dsp-seg:has(> .tb-btn:nth-child(7):last-child) > .tb-btn:nth-child(6) { grid-column: span 10; }
.dsp-seg .tb-btn { min-height: 44px; }
.dsp-seg .tb-btn:last-child { margin-right: 0; }
.dsp-base .dsp-seg .tb-btn { margin: 0 -1px -1px 0; border-left: 1px solid var(--khaki); }
.dsp-seg .tb-btn[aria-disabled="true"] { opacity: .45; cursor: not-allowed; }
.dsp-urow { display: flex; align-items: center; gap: 10px; padding: 4px 18px 6px; }
.dsp-urow .ui-lbl { flex: 0 0 74px; margin: 0; }
.dsp-urow .dsp-seg { flex: 1 1 auto; width: auto; }
.dsp-urow input[type=range] { flex: 1 1 auto; min-width: 0; min-height: 28px; margin: 0; accent-color: var(--amber); }
.dsp-urow output { flex: 0 0 48px; text-align: right; font: 500 12px var(--f-ui); color: var(--mp-text-2); }
@media (pointer: coarse) { .dsp-urow input[type=range] { min-height: 44px; } .dsp-seg .tb-btn { min-width: 44px; } }
.mn-hint { margin-left: auto; padding-left: 14px; flex: 0 1 auto; min-width: 0; text-align: right; }
/* rien de coupé : le menu s'élargit à son contenu, dans la largeur de la vue ; au-delà, l'indice passe à la ligne */
.tbm-panel.mn-panel { max-width: min(560px, calc(100vw - 16px)); }
.mn-panel .tbm-opt .tbm-txt { flex: 0 0 auto; overflow: visible; text-overflow: clip; }
/* une ligne trop étroite pour le libellé et son indice : l'indice passe sous le libellé, à droite, sans rien déborder de la ligne */
.mn-panel .mn-opt { flex-wrap: wrap; align-content: center; row-gap: 0; padding-top: 4px; padding-bottom: 4px; }
.mn-panel .mn-hint { white-space: normal; overflow-wrap: anywhere; max-width: 100%; box-sizing: border-box; }
.mn-sep { height: 1px; margin: 4px 0; background: rgba(168,154,114,.35); }
.mn-opt + .mn-sep + .mn-opt { border-top: none; }
.mn-opt { color: var(--paper); }   /* comme au Datacard Generator : les lignes actives des menus sont à l'encre du papier, la ligne grisée seule s'efface */
.mn-opt[aria-disabled="true"] { color: var(--khaki); cursor: not-allowed; opacity: .7; }
.mn-opt[aria-disabled="true"]:hover { background: none; color: var(--khaki); }
.tbm-opt.mn-danger { color: var(--mp-warn); }
/* « Supprimer » survolée, au clavier ou active : fond d'avertissement, texte sombre (comme .ui-btn.danger), 6,93 : 1 dans les quatre thèmes */
.tbm-opt.mn-danger:hover, .tbm-opt.mn-danger:focus-visible, .tbm-opt.mn-danger.active { background: var(--mp-warn); color: #14110a; }
.tbm-opt.mn-danger:hover .tbm-mark, .tbm-opt.mn-danger:focus-visible .tbm-mark, .tbm-opt.mn-danger.active .tbm-mark { border-color: #14110a; }

/* ---------- plusieurs objets au même endroit : la liste près du doigt (le panneau des menus), sa pointe, ses lignes, l'anneau sur la carte ---------- */
.tbm-panel.lq-panel { display: flex; flex-direction: column; box-sizing: border-box; max-width: calc(100vw - 8px); max-height: none; overflow: visible; padding: 0; animation: none; }
.lq-head { display: flex; align-items: center; gap: 8px; min-height: 44px; padding-left: 14px; border-bottom: 1px solid rgba(168,154,114,.35);
  font-family: var(--f-ui); font-weight: 700; font-size: 13px; letter-spacing: .5px; line-height: 1.3; color: var(--paper); }
.lq-title { flex: 1 1 auto; min-width: 0; padding: 4px 0; }
.lq-x { flex: none; width: 44px; height: 44px; padding: 0; border: 0; background: none; color: var(--paper); font: 400 24px/44px var(--f-ui); cursor: pointer; }
.lq-x:hover, .lq-x:focus-visible { background: var(--olive); color: color-mix(in srgb, var(--amber) 55%, #fff); }
.lq-rows { overflow-y: auto; overscroll-behavior: contain; outline: none; scrollbar-width: thin; scrollbar-color: var(--amber-dark) transparent; }
.tbm-opt.lq-opt { flex: none; box-sizing: border-box; min-height: 48px; padding: 0 12px; outline: none; }
.lq-ico { flex: none; display: flex; align-items: center; justify-content: center; width: 34px; height: 34px; }
.lq-ico > svg { display: block; max-width: 34px; max-height: 34px; }
.lq-ico > .af-icon { position: relative; display: block; }
.lq-ico > .af-icon.af-h { display: flex; }
.lq-ico > .af-icon::before { content: none; }
.lq-nm { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.lq-r { flex: none; display: flex; align-items: center; gap: 4px; font-size: 12px; letter-spacing: .4px; text-transform: none; color: var(--mp-text-2); }
.lq-r.lq-kind { display: block; flex: 0 1 auto; min-width: 0; max-width: 45%; overflow: hidden; text-overflow: ellipsis; }
.lq-r.lq-time { font-family: var(--f-mono); font-weight: 400; }
.lq-r.lq-time .tm-ico { flex: none; width: 11px; height: 11px; }
.lq-r.lq-time.red { padding: 1px 4px; background: var(--mp-sig-red); color: #fff; }
.lq-r.lq-time.amb { padding: 1px 4px; background: var(--mp-sig-orange); color: var(--ink); }
.lq-panel.lq-below::before, .lq-panel.lq-above::before { content: ''; position: absolute; left: var(--lq-tip); width: 16px; height: 8px; margin-left: -8px; }
.lq-panel.lq-below::before { top: -11px; background: var(--amber); clip-path: polygon(50% 0, 100% 100%, 0 100%); }
.lq-panel.lq-above::before { bottom: -9px; background: var(--amber-dark); clip-path: polygon(0 0, 100% 0, 50% 100%); }
.lq-ring { position: absolute; z-index: 900; box-sizing: border-box; border: 3px solid var(--amber); border-radius: 50%; box-shadow: 0 0 0 1px rgba(31,28,22,.6), inset 0 0 0 1px rgba(31,28,22,.6); pointer-events: none; }
body[data-theme="archives-nuit"] .lq-ring { border-color: #1b1a17; }       /* la carte reste claire : l'encre de la carte, comme en « archives-jour » */
@media print { .lq-ring { display: none; } }

/* ---------- la ligne de sélection des routes : « 1 · NOM ▾ » pleine largeur, « + » et « … » (44 × 44), puis le rang et le total ---------- */
.rs-pick { display: flex; align-items: stretch; gap: 8px; }
.rs-pick .tbm-trigger {
  flex: 1 1 auto; min-width: 0; display: block; position: relative; contain: inline-size; box-sizing: border-box; min-height: 44px; margin: 0; padding: 0 38px 0 14px; text-align: left; cursor: pointer;
  font-family: var(--f-stencil); font-weight: 700; font-size: 13px; letter-spacing: 1.5px; text-transform: none; color: var(--amber);
  background: var(--olive-dark); border: 1px solid var(--amber-dark); border-left: 3px solid var(--amber); border-radius: 0;
}
.rs-pick .tbm-trigger:hover, .rs-pick .tbm-trigger.tbm-trigger-open { border-color: var(--amber); background: var(--olive); }
.rs-pick .tbm-trigger .tbm-lbl { margin: 0; padding: 0; line-height: 42px; }
.rs-pick .tbm-trigger .tbm-lbl.tbm-has-chip { padding-left: 27px; }       /* le carré (18 px, anneau compris dans le libellé) puis 8 px avant le texte */
.rs-pick .tbm-trigger .tbm-lbl::after { display: none; }
.rs-pick .tbm-trigger::after {
  content: ''; position: absolute; right: 15px; top: 50%; width: 7px; height: 7px; margin-top: -6px;
  border-right: 1.5px solid currentColor; border-bottom: 1.5px solid currentColor; transform: rotate(45deg); transition: transform .15s;
}
.rs-pick .tbm-trigger.tbm-trigger-open::after { transform: rotate(-135deg); margin-top: -2px; }
.rs-sq {
  flex: none; width: 44px; height: 44px; padding: 0; box-sizing: border-box; display: inline-flex; align-items: center; justify-content: center;
  font-family: var(--f-ui); font-weight: 700; font-size: 16px; line-height: 1; color: var(--paper); background: transparent; border: 1px solid var(--khaki); border-radius: 0; cursor: pointer;
}
.rs-sq:hover, .rs-sq:focus-visible, .rs-sq.dsp-open { background: var(--olive); border-color: var(--amber); color: var(--amber); }
.rs-sq:disabled { opacity: .35; cursor: not-allowed; background: transparent; border-color: var(--khaki); color: var(--paper); }
.rs-count { margin: 8px 0 0; font-size: 12px; }

/* ---------- export de la vue vers le briefing (lot rp-v1.12.0) : le cadre 3:2 / 2:3 posé sur la carte et sa barre ---------- */
.export-layer { position: absolute; inset: 0 0 var(--prof-h, 0px) 0; z-index: 800; overflow: hidden; pointer-events: none; }
.export-layer[hidden] { display: none; }
.export-layer.busy { pointer-events: auto; cursor: progress; }
.export-frame { position: absolute; box-sizing: border-box; border: 2px solid #f2c14e; box-shadow: 0 0 0 9999px rgba(0,0,0,.42); pointer-events: none; }
.ef-label { position: absolute; left: 0; top: 0; background: #f2c14e; color: #1b1d12; font-family: var(--f-ui); font-weight: 700; font-size: 12px;
  letter-spacing: .08em; line-height: 1.3; padding: 1px 6px; white-space: nowrap; }
.export-bar { position: absolute; left: 50%; bottom: 26px; transform: translateX(-50%); width: max-content; max-width: calc(100% - 16px); pointer-events: auto;
  display: flex; flex-direction: column; align-items: center; gap: 6px; }
.eb-row { display: flex; flex-wrap: wrap; justify-content: center; gap: 6px; max-width: 100%; background: var(--olive-deep); border: 2px solid var(--amber-dark);
  box-shadow: 0 2px 8px rgba(0,0,0,.4); padding: 4px; }
.eb-row .tb-btn { height: 36px; min-width: 0; padding: 0 10px; font-size: 12px; letter-spacing: 1px; }
.eb-hint { max-width: 100%; background: rgba(31,28,22,.88); color: var(--paper-light); font-size: 12px; letter-spacing: .5px; line-height: 1.3; padding: 4px 8px; text-align: center; }

@@MESSAGES_CSS@@

/* ---------- le mode Dessin et la séparation carte / panneau (lot rp-v1.6.0) : les valeurs de la maquette, une pour une ---------- */
.rp-drawing .leaflet-overlay-pane, .rp-drawing .leaflet-marker-pane, .rp-drawing .leaflet-refs-pane,
.rp-drawing .leaflet-legticks-pane, .rp-drawing .leaflet-legnums-pane, .rp-drawing .leaflet-legboxes-pane, .rp-drawing .leaflet-threats-pane, .rp-drawing .leaflet-thrroute-pane {
  opacity: .32; pointer-events: none !important; }
.rp-drawing .leaflet-overlay-pane *, .rp-drawing .leaflet-marker-pane *, .rp-drawing .leaflet-refs-pane *,
.rp-drawing .leaflet-legnums-pane *, .rp-drawing .leaflet-legboxes-pane *, .rp-drawing .leaflet-threats-pane *, .rp-drawing .leaflet-thrroute-pane *,
.rp-drawing .leaflet-airfields-pane *, .rp-drawing .leaflet-towns-pane * { pointer-events: none !important; }
.leaflet-drawedit-pane { z-index: 640; }

.tapmode .tb-btn[data-tap="draw"], .tapmode .tb-btn[data-tap="ruler"] { gap: 5px; }
.tapmode .tb-btn[data-tap="draw"] svg, .tapmode .tb-btn[data-tap="ruler"] svg { width: 13px; height: 13px; flex: none; }

/* ---------- le mode Règle (lot rp-regle-distance) : tracé jaune dans son volet, étiquettes, bandeau ---------- */
/* Les points de la route, les références, les boîtes de branche, les « + », les aérodromes, les villes et les calques laissent passer le toucher :
   il arrive à la carte, qui l'aimante (rlSnap) ; rien ne se glisse en mode Règle */
.rp-ruling .leaflet-marker-pane, .rp-ruling .leaflet-refs-pane, .rp-ruling .leaflet-legticks-pane, .rp-ruling .leaflet-legnums-pane,
.rp-ruling .leaflet-legboxes-pane, .rp-ruling .leaflet-airfields-pane, .rp-ruling .leaflet-towns-pane, .rp-ruling .leaflet-layers-pane,
.rp-ruling .leaflet-threats-pane, .rp-ruling .leaflet-thrroute-pane, .rp-ruling .leaflet-overlay-pane { pointer-events: none !important; }
.rp-ruling .leaflet-marker-pane *, .rp-ruling .leaflet-refs-pane *, .rp-ruling .leaflet-legticks-pane *, .rp-ruling .leaflet-legnums-pane *,
.rp-ruling .leaflet-legboxes-pane *, .rp-ruling .leaflet-airfields-pane *, .rp-ruling .leaflet-towns-pane *, .rp-ruling .leaflet-layers-pane *,
.rp-ruling .leaflet-threats-pane *, .rp-ruling .leaflet-thrroute-pane *, .rp-ruling .leaflet-overlay-pane * { pointer-events: none !important; }
.rp-ruling .ins-icon { visibility: hidden; }
#map.rp-ruling, #map.rp-ruling.leaflet-grab, #map.rp-ruling.leaflet-dragging.leaflet-grab { cursor: crosshair; }
.leaflet-ruler-pane { z-index: 660; }
.rl-dot-icon { width: 0; height: 0; }
.rl-dot { position: absolute; left: -6px; top: -6px; box-sizing: border-box; width: 12px; height: 12px; border-radius: 50%; background: #f2c14e; border: 2.5px solid #1f1c16; }
.rl-label-icon { width: 0; height: 0; }
.rl-label { position: absolute; display: block; transform: translate(-50%, -50%); white-space: nowrap; box-sizing: border-box; pointer-events: auto; cursor: crosshair;
  background: #f2c14e; color: #1f1c16; border: 1px solid #1f1c16; padding: 2px 7px; font-family: var(--f-ui); font-weight: 700; font-size: 12px; line-height: 16px;
  box-shadow: 0 1px 3px rgba(0,0,0,.45); user-select: none; -webkit-user-select: none; }
.rl-bar.leaflet-control { box-sizing: border-box; display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; padding: 6px 10px; min-height: 44px;
  background: linear-gradient(180deg, var(--olive-dark) 0%, var(--olive-deep) 100%); border: 2px solid var(--amber-dark); border-top: 3px solid var(--amber);
  box-shadow: 0 2px 8px rgba(0,0,0,.4); color: var(--paper); cursor: default;
  font-family: var(--f-ui); font-weight: 500; font-size: 12px; letter-spacing: 1.5px; text-transform: uppercase; }
.rl-bar.leaflet-control[hidden] { display: none; }
.rl-txt { flex: 1 1 auto; min-width: 0; line-height: 1.35; }
.rl-txt b { color: var(--amber); font-weight: 700; }
.rl-acts { display: inline-flex; flex: none; gap: 6px; margin-left: auto; }
.rl-bar .tb-btn { height: 32px; min-width: 0; padding: 0 10px; font-size: 12px; letter-spacing: 1px; border: 1px solid var(--khaki); }
@media print { .rl-bar, .leaflet-ruler-pane { display: none !important; } }

/* la barre du bas */
.dr-ui { position: absolute; left: 10px; right: 10px; bottom: calc(26px + var(--prof-h, 0px)); z-index: 1000; display: flex; flex-direction: column; gap: 6px;
  pointer-events: none; font-family: var(--f-ui); }
.dr-ui > * { pointer-events: auto; }
.dr-ui[hidden] { display: none; }
.dr-hint { align-self: center; max-width: 100%; box-sizing: border-box; display: flex; align-items: center; gap: 8px;
  background: var(--olive-deep); border: 2px solid var(--amber-dark); box-shadow: 0 2px 8px rgba(0,0,0,.4);
  color: var(--paper-light); padding: 4px 4px 4px 12px; min-height: 44px; }
.dr-hint[hidden] { display: none; }
.dr-hint .dr-msg { font-family: var(--f-ui); font-weight: 500; font-size: 13px; letter-spacing: .3px; line-height: 1.25; }
.dr-hint .dr-msg b { font-weight: 700; color: var(--amber); letter-spacing: 1.2px; text-transform: uppercase; margin-right: 6px; }
.dr-hint .tb-btn { height: 36px; font-size: 12px; padding: 0 10px; border-color: var(--khaki); }
.dr-hint .tb-btn.go { background: var(--amber-dark); color: var(--paper-light); border-color: var(--amber); }
.dr-hint .dr-acts { display: flex; gap: 4px; flex: none; }

.dr-bar { display: flex; align-items: stretch; gap: 8px; background: var(--olive-deep); border: 2px solid var(--amber-dark);
  box-shadow: 0 2px 8px rgba(0,0,0,.45); padding: 6px; box-sizing: border-box; }
.dr-chip { display: flex; flex-direction: column; justify-content: center; align-items: flex-start; gap: 1px; min-width: 0; flex: 0 1 150px;
  background: transparent; border: 1px solid var(--khaki); color: var(--paper-light); padding: 4px 26px 4px 10px; position: relative; cursor: pointer;
  text-align: left; min-height: 52px; font-family: var(--f-ui); }
.dr-chip small { font-weight: 700; font-size: 12px; letter-spacing: 1.5px; color: var(--amber); text-transform: uppercase; }
.dr-chip span { font-weight: 500; font-size: 13px; letter-spacing: .3px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
.dr-chip::after { content: ''; position: absolute; right: 9px; top: 50%; width: 7px; height: 7px; margin-top: -6px;
  border-right: 2px solid var(--amber); border-bottom: 2px solid var(--amber); transform: rotate(45deg); }
.dr-chip.open::after { transform: rotate(-135deg); margin-top: -2px; }
.dr-tools { display: flex; flex: 1 1 auto; justify-content: flex-end; gap: 0; min-width: 0; }
.dr-tool { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 3px; flex: 1 1 0; min-width: 44px; max-width: 72px;
  min-height: 52px; background: transparent; color: var(--paper); border: 1px solid var(--khaki); border-left: none; cursor: pointer; padding: 4px 2px; }
.dr-tool:first-child { border-left: 1px solid var(--khaki); }
.dr-tool svg { width: 22px; height: 22px; display: block; }
.dr-tool i { font-style: normal; font-weight: 700; font-size: 12px; letter-spacing: 1px; text-transform: uppercase; line-height: 1; }
.dr-tool.on { background: var(--amber-dark); color: var(--paper-light); border-color: var(--amber); box-shadow: inset 0 -3px 0 var(--amber); }
.dr-tool.danger { color: #f0a090; }
.dr-sel { flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; justify-content: center; padding: 0 6px; color: var(--paper-light); }
.dr-sel small { font-weight: 500; font-size: 13px; letter-spacing: .02em; color: var(--mp-text-2); }
.dr-sel span { font-family: var(--f-mono); font-size: 13px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.dr-bar.selmode .dr-tools { flex: 0 0 auto; }
.dr-bar.selmode .dr-tool { width: 60px; flex: none; }

/* le menu des calques */
.dr-pop { position: absolute; left: 0; bottom: calc(100% + 6px); width: 280px; max-width: 100%; box-sizing: border-box;
  background: var(--olive-deep); border: 2px solid var(--amber-dark); box-shadow: 0 4px 14px rgba(0,0,0,.5); color: var(--paper-light); padding: 6px; }
.dr-pop[hidden] { display: none; }
.dr-pop h4 { margin: 4px 6px 6px; font-weight: 700; font-size: 12px; letter-spacing: 1.5px; color: var(--amber); text-transform: uppercase; }
.dr-ly { display: flex; align-items: center; gap: 10px; min-height: 44px; padding: 0 8px; border: 1px solid transparent; cursor: pointer; }
.dr-ly.on { border-color: var(--amber); background: rgba(192,137,42,.16); }
.dr-ly .nm { flex: 1; font-weight: 500; font-size: 13px; }
.dr-ly .n { font-family: var(--f-mono); font-size: 12px; color: var(--mp-text-2); }
.dr-ly.ro { cursor: default; opacity: .7; }
.dr-ly .lock { width: 14px; height: 14px; color: var(--mp-text-2); flex: none; }
.dr-ly .dot { width: 14px; height: 14px; border-radius: 50%; border: 2px solid var(--khaki-light); flex: none; box-sizing: border-box; }
.dr-ly.on .dot { border-color: var(--amber); background: radial-gradient(circle, var(--amber) 0 3px, transparent 4px); }
.dr-new { display: flex; gap: 4px; margin-top: 6px; border-top: 1px dashed var(--khaki); padding-top: 6px; }
.dr-new input { flex: 1; min-width: 0; height: 40px; box-sizing: border-box; font-family: var(--f-mono); font-size: 13px; padding: 0 8px;
  background: var(--paper-light); color: var(--ink); border: 1px solid var(--khaki); border-left: 3px solid var(--amber-dark); }
.dr-new .tb-btn { height: 40px; }

/* la fiche de propriétés (feuille du bas) */
.dr-sheet { position: absolute; right: 10px; bottom: calc(100px + var(--prof-h, 0px)); width: 340px; max-width: calc(100% - 20px); box-sizing: border-box; z-index: 1001;
  background: var(--olive-deep); border: 2px solid var(--amber-dark); box-shadow: 0 4px 14px rgba(0,0,0,.5); color: var(--paper-light);
  padding: 10px 12px 12px; font-family: var(--f-ui); max-height: calc(100% - 130px); overflow: auto; }
.dr-sheet[hidden] { display: none; }
.dr-sheet .sh-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 6px; }
.dr-sheet .sh-head b { font-weight: 700; font-size: 12px; letter-spacing: 1.5px; color: var(--amber); text-transform: uppercase; }
.dr-sheet .sh-x { width: 40px; height: 40px; background: transparent; border: 1px solid var(--khaki); color: var(--paper); font-size: 16px; cursor: pointer; }
.dr-f { margin-top: 8px; }
.dr-f > label { display: block; font-weight: 500; font-size: 13px; letter-spacing: .02em; color: var(--mp-text-2); margin-bottom: 4px; }
.dr-f input[type=text], .dr-f input[type=number], .dr-f select { width: 100%; height: 40px; box-sizing: border-box; font-family: var(--f-mono); font-size: 13px;
  padding: 0 8px; background: var(--paper-light); color: var(--ink); border: 1px solid var(--khaki); border-left: 3px solid var(--amber-dark); }
.dr-row2 { display: flex; gap: 8px; } .dr-row2 > .dr-f { flex: 1; min-width: 0; }
.dr-sw { display: flex; gap: 6px; flex-wrap: wrap; }
.dr-sw button { width: 36px; height: 36px; border: 2px solid var(--khaki); cursor: pointer; padding: 0; position: relative; }
.dr-sw button.on { border-color: var(--amber); box-shadow: 0 0 0 2px var(--olive-deep), 0 0 0 4px var(--amber); }
.dr-seg { display: flex; } .dr-seg .tb-btn { flex: 1; height: 40px; min-width: 0; padding: 0 6px; }
.dr-seg .tb-btn svg { width: 28px; height: 10px; }
.dr-f-in { flex: 0 0 132px !important; }

/* symboles OTAN (lot rp-v1.11.0) : la grille du catalogue dans la fiche et l'icône posée sur la carte */
.ms-cat { display: grid; grid-template-columns: repeat(4, 1fr); gap: 4px; }
.ms-cat button { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 3px; min-height: 60px; padding: 4px 2px;
  background: var(--olive-deep); border: 1px solid var(--khaki); color: var(--paper); font-size: 12px; letter-spacing: .5px; text-transform: uppercase; cursor: pointer; }
.ms-cat button.on { border-color: var(--amber); box-shadow: inset 0 0 0 1px var(--amber); color: var(--amber); }
.ms-cat button svg { height: 28px; width: auto; }
/* L'icône posée sur la carte */
.ms-ic { background: none; border: none; }
.ms-ic svg { display: block; overflow: visible; }
/* les textes d'une silhouette : l'étiquette papier des aérodromes ; elle ne prend pas le toucher (mesures reprises sur les bandes : bndSymLabels) */
.ms-ic .sil-t { position: absolute; white-space: nowrap; pointer-events: none; padding: 0 4px; font: 600 12px/15px var(--f-condensed); color: #1f1c16; background: rgba(240,232,214,.86); }
.ms-ic .sil-n { right: calc(100% + 3px); top: 50%; margin-top: -7.5px; }
.ms-ic .sil-f { left: calc(100% + 3px); top: 50%; margin-top: -7.5px; }
.ms-ic .sil-e { left: 50%; bottom: calc(100% + 1px); transform: translateX(-50%); }
/* ce que la maquette ne dit pas : la fiche d'une unité (la plus haute) tient sans défiler en 1 280 × 800 et en 800 × 1 280, même « à venir » */
.ms-sh .dr-f { margin-top: 4px; }
.ms-sh .sh-x { width: 34px; height: 34px; }

/* poignées : 44 px de cible, 16 px visibles */
.dr-h { background: none; border: none; }
.dr-h i { position: absolute; left: 50%; top: 50%; width: 16px; height: 16px; margin: -8px 0 0 -8px; box-sizing: border-box;
  background: var(--paper-light); border: 2px solid var(--amber-dark); box-shadow: 0 1px 3px rgba(0,0,0,.6); }
.dr-h.v i { border-radius: 2px; }
.dr-h.v.on i { background: var(--amber); border-color: var(--ink); width: 20px; height: 20px; margin: -10px 0 0 -10px; }
.dr-h.r i { border-radius: 50%; background: var(--amber); border-color: var(--ink); }
.dr-h.mid i { width: 14px; height: 14px; margin: -7px 0 0 -7px; border-radius: 50%; background: rgba(227,214,181,.75); border: 1.5px solid var(--amber-dark);
  font-style: normal; font-weight: 700; font-size: 12px; line-height: 10px; text-align: center; color: var(--amber-dark); }
.dr-h.mv i { width: 26px; height: 26px; margin: -13px 0 0 -13px; border-radius: 50%; background: var(--olive-deep); border-color: var(--amber); color: var(--amber); }
.dr-h.mv i svg { width: 16px; height: 16px; margin: 3px; display: block; }
.dr-h.first i { width: 22px; height: 22px; margin: -11px 0 0 -11px; background: var(--amber); }
.dr-rlab { background: var(--olive-deep); color: var(--amber); font-family: var(--f-mono); font-size: 12px; padding: 2px 6px; border: 1px solid var(--amber-dark);
  white-space: nowrap; transform: translate(calc(-100% - 16px), -11px); display: inline-block; }

@media (max-width: 719.98px) {
  .dr-ui { left: 6px; right: 6px; }
  .dr-bar { flex-wrap: wrap; gap: 6px; }
  .dr-chip { flex: 1 1 100%; min-height: 40px; flex-direction: row; align-items: center; gap: 8px; }
  .dr-chip small { font-size: 12px; }
  .dr-tool { min-height: 50px; }
  .dr-bar.selmode .dr-chip { display: none; }
  .dr-bar.selmode .dr-tool { width: 52px; }
  .dr-sheet { left: 6px; right: 6px; width: auto; max-width: none; bottom: calc(94px + var(--prof-h, 0px)); }
  .dr-hint .dr-msg { font-size: 12px; }
  .dr-sheet { padding: 8px 10px 10px; bottom: calc(90px + var(--prof-h, 0px)); max-height: calc(100% - 100px); }
  .dr-f { margin-top: 6px; }
  .dr-sw { gap: 5px; } .dr-sw button { width: 34px; height: 34px; }
  .dr-f-in { flex: 0 0 120px !important; }
  .dr-sheet .sh-x { width: 36px; height: 36px; }
}
@media (pointer: coarse) and (max-width: 719.98px) { .dr-chip { min-height: 44px; } }
.rp-drawing .leaflet-layers-pane, .rp-drawing .leaflet-layers-pane * { pointer-events: none !important; }

/* la carte sur toute la fenêtre (le bouton sous la loupe, spFull('user')), à partir de 1 024 px : la grille que cols_block.py pose à la saisie et à l'aperçu se réduit à la carte, sans filet à gauche ;
   sous 1 024 px, ce sont les règles de body.rp-mapfull plus bas (le panneau, la poignée et la barre d'onglets se cachent) */
@media (min-width: 1024px) {
  body.rp-mapfull .app.ui-cols { grid-template-columns: 0 0 minmax(0, 1fr); }
  body.rp-mapfull #panel, body.rp-mapfull .ui-vsplit { display: none; }
  body.rp-mapfull .mapwrap { border-left: 0; }
}
/* la séparation carte / panneau : sous 1 024 px de large, dans toutes les orientations (la carte reste fixe, seul le panneau défile) */
.rp-split { display: none; }
@media (max-width: 1023.98px) {
  .app { grid-template-rows: auto 26px minmax(0, 1fr) !important; }
  .mapwrap { border-bottom: none !important; }
  .rp-split { display: flex; align-items: center; justify-content: center; height: 26px; cursor: row-resize; touch-action: none; user-select: none;
    background: var(--olive-deep); border-top: 2px solid var(--amber-dark); border-bottom: 1px solid var(--khaki); position: relative; z-index: 2; }
  .rp-split .grip { width: 64px; height: 10px; box-sizing: border-box; border-top: 2px solid var(--khaki-light); border-bottom: 2px solid var(--khaki-light);
    position: relative; }
  .rp-split .grip::after { content: ''; position: absolute; left: 0; right: 0; top: 2px; border-top: 2px solid var(--khaki-light); }
  .rp-split.on, .rp-split:hover { background: var(--olive-dark); }
  .rp-split.on .grip, .rp-split.on .grip::after { border-color: var(--amber); }
}

/* lot rp-v1.7.0 : maquette_dessin_17.css (R297, valeur pour valeur) — orbites, boîtes, courbes, FLOT, couloirs ; les réglages pendant la création.
   .dr-h.v.rot (losange) n'est plus utilisé : la boîte a des barrettes de bord (.dr-h.v.edge) et une poignée de rotation (.dr-h.r.rot) ; la règle reste, sans élément. */
.dr-h.v.rot i { background: var(--amber); border-color: var(--ink); transform: rotate(45deg); }
.mq-step { display: flex; align-items: stretch; height: 40px; }
.mq-step .tb-btn { height: 40px; min-width: 40px; padding: 0; font-size: 16px; }
.mq-step span { flex: 1; display: flex; align-items: center; justify-content: center; min-width: 30px; font-family: var(--f-mono); font-size: 16px;
  background: var(--paper-light); color: var(--ink); border-top: 1px solid var(--khaki); border-bottom: 1px solid var(--khaki); }
.mq-gshow { flex: 0 0 132px !important; }
.mq-turn { flex: 0 0 150px !important; }
.mq-cw { flex: 0 0 110px !important; }
.mq-flip { width: 100%; height: 40px; }
@media (max-width: 719.98px) {
  .dr-tool { min-width: 0; padding: 4px 0; }
  .dr-tool i { font-size: 12px; letter-spacing: .4px; }
  .dr-tool svg { width: 21px; height: 21px; }
  .mq-gshow { flex: 0 0 104px !important; }
  .mq-turn { flex: 0 0 132px !important; }
  .mq-cw { flex: 0 0 96px !important; }
  .dr-sheet .dr-row2 { gap: 6px; }
}
.dr-h.v.edge i { width: 22px; height: 10px; margin: -5px 0 0 -11px; border-radius: 2px; background: var(--paper-light); }
.dr-h.v.corner i { width: 14px; height: 14px; margin: -7px 0 0 -7px; border-radius: 2px; background: var(--paper-light); border: 2px solid var(--amber-dark); }
.dr-h.r.rot i { width: 22px; height: 22px; margin: -11px 0 0 -11px; }
.dr-h.r.rot i::after { content: '⟳'; position: absolute; inset: 0; font: 700 16px/20px var(--f-ui); color: var(--ink); text-align: center; }
.dr-hint .tb-btn.mq-props svg { width: 18px; height: 18px; }
.dr-hint .tb-btn.mq-props.on { background: var(--amber-dark); border-color: var(--amber); }

/* la main levée de l'outil Ligne : la bascule du bandeau (l'icône, puis le libellé), et la carte en vigueur : le doigt dessine (touch-action: none, que Leaflet retire avec le déplacement), la souris ne sélectionne rien */
.dr-hint .tb-btn.dr-free { display: inline-flex; align-items: center; gap: 6px; }
.dr-hint .tb-btn.dr-free svg { width: 18px; height: 18px; flex: none; }
.dr-hint .tb-btn.dr-free.on { background: var(--amber-dark); border-color: var(--amber); color: var(--paper-light); box-shadow: inset 0 -3px 0 var(--amber); }
#map.rp-freehand { touch-action: none; cursor: crosshair; -webkit-user-select: none; user-select: none; }
@media (pointer: coarse) {
  .dr-hint .tb-btn { min-height: 44px; }
}
/* au doigt sous 480 px : la barre des outils sur deux rangées de cinq (20 % chacun, les bords communs à 1 px), l'ordre de DR_TOOLS ; à partir de 480 px, ou à la souris, celle de la base */
@media (pointer: coarse) and (max-width: 479.98px) {
  .dr-bar:not(.selmode) .dr-tools { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); flex: 1 1 100%; }
  .dr-bar:not(.selmode) .dr-tool { min-width: 0; max-width: none; min-height: 50px; }
  .dr-bar:not(.selmode) .dr-tool:nth-child(5n + 1) { border-left: 1px solid var(--khaki); }
  .dr-bar:not(.selmode) .dr-tool:nth-child(n + 6) { margin-top: -1px; }
}
/* au doigt sous 480 px : la bascule n'a que son icône ; la barre des modes se resserre pour ne plus recouvrir le zoom */
@media (pointer: coarse) and (max-width: 479.98px) {
  .dr-hint .tb-btn.dr-free span { display: none; }
  .tapmode .tb-btn { padding: 0 5px; letter-spacing: .4px; }
  .tapmode .tb-btn[data-tap="draw"], .tapmode .tb-btn[data-tap="ruler"] { gap: 3px; }
}

/* ce que la maquette ne dit pas (lot rp-v1.7.0) : « À gauche » et « Afficher / Masquer » tiennent sur une ligne dans les 150 / 132 px (104 sous 720 px) de la maquette */
.mq-turn .dr-seg .tb-btn, .mq-gshow .dr-seg .tb-btn { font-size: 12px; letter-spacing: .6px; padding: 0 3px; white-space: nowrap; }
@media (max-width: 719.98px) { .mq-turn .dr-seg .tb-btn, .mq-gshow .dr-seg .tb-btn { letter-spacing: 0; padding: 0 1px; } }
/* ce que la maquette ne dit pas : le svg du pane d'édition sous ses poignées, leurs gestes, le cadenas, les rangées du menu, le message sans boutons */
.leaflet-map-pane .leaflet-drawedit-pane > svg { z-index: 0; max-width: none !important; max-height: none !important; }
.dr-h { touch-action: none; -webkit-user-select: none; user-select: none; cursor: grab; }
.dr-rlab-icon { width: 0; height: 0; }
.dr-hint .dr-acts[hidden] { display: none; }
.dr-tool:hover, .dr-tool:focus-visible, .dr-chip:hover, .dr-chip:focus-visible { border-color: var(--amber); }
.dr-ly .lock svg { display: block; width: 14px; height: 14px; }
.dr-ly .nm { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dr-ly .tb-btn { flex: none; align-self: stretch; height: auto; min-height: 40px; padding: 0 8px; font-size: 12px; letter-spacing: 1px; }
.dr-seg .tb-btn + .tb-btn { border-left: none; }
.dr-sheet .sh-x:hover, .dr-sheet .sh-x:focus-visible { border-color: var(--amber); }
.dr-f input:focus, .dr-f select:focus, .dr-new input:focus { border-left-color: var(--red-stamp); box-shadow: 0 0 0 1px var(--amber); }
.rp-split:focus-visible { outline: 2px solid var(--amber); outline-offset: -2px; }
/* la liste « Type » de la fiche prend la liste du module (le <select> reste, masqué) ; le bouton garde l'aspect d'un champ de la fiche
   (les valeurs de « .dr-f select ») et un chevron de la puce « Calque » ; rien de .tb-sel ni de .tbm-trigger n'en change l'aspect fermé */
.dr-f .tbm-trigger { display: block; position: relative; width: 100%; height: 40px; box-sizing: border-box; margin: 0; text-align: left; cursor: pointer;
  font-family: var(--f-mono); font-size: 13px; font-weight: 400; line-height: normal; letter-spacing: normal; text-transform: none; white-space: nowrap;
  padding: 0 8px; background: var(--paper-light); color: var(--ink); border: 1px solid var(--khaki); border-left: 3px solid var(--amber-dark); border-radius: 0; }
.dr-f .tbm-trigger .tbm-lbl { margin: 0; padding: 0; }
.dr-f .tbm-trigger::after { content: ''; position: absolute; right: 9px; top: 50%; width: 7px; height: 7px; margin-top: -6px;
  border-right: 2px solid var(--amber); border-bottom: 2px solid var(--amber); transform: rotate(45deg); pointer-events: none; }
.dr-f .tbm-trigger.tbm-trigger-open::after { transform: rotate(-135deg); margin-top: -2px; }
.dr-f .tbm-trigger:focus-visible { border-left-color: var(--red-stamp); box-shadow: 0 0 0 1px var(--amber); }


/* ---------- Barre du haut commune aux sept modules (lot mp-imports-suite) ----------
   La marque du Flight Configurator : le titre et son sous-titre à l'accent du module dès 1246 px, le sigle seul en dessous (à toutes les largeurs) ;
   la version avec le titre ; le tampon de décor dès 1790 px. Seuils mesurés dans le shell avec un tampon d'escadre « TEST WING », en français et en anglais,
   en paysage et en portrait (lot mp-ui-disposition : la base et les unités sont passées dans « Affichage », « Ouvrir » ouvre une route ou importe ; lot mp-ui-disposition-b : « Exporter ▾ » est dans la barre, qui ne défile plus dès 1038 px ;
   chaque seuil est la plus petite largeur à partir de laquelle la barre tient avec ce qui précède : le français, plus large, donne le seuil). */
.tb-brand-main, .tb-brand-short { color: #3fb0c6; }
.tb-brand-short { display: none; font-family: var(--f-stencil); font-size: 16px; font-weight: 700; letter-spacing: 3px; white-space: nowrap; }
.tb-classif { font-family: var(--f-stencil); font-weight: 400; font-size: 12px; letter-spacing: 2px; color: var(--red-faded); border: 1px solid var(--red-faded); padding: 4px 10px; white-space: nowrap; flex-shrink: 0; }
.tb-lang-btn svg { display: block; }
.tb-brand-sub { font-weight: 500; }

/* ---------- barre du haut : une seule ligne qui défile quand elle déborde (à tout écran : avec « Lieux » et « Aérodromes », elle
   ne tient plus sur un portable) ; un fondu signale le bord qui déborde ---------- */
.toolbar {
  --fade-w: 22px; --fade-gap: 8px;
  flex-wrap: nowrap; -webkit-overflow-scrolling: touch; overscroll-behavior-x: contain; touch-action: pan-x;
}
.toolbar > * { flex-shrink: 0; }
.toolbar::before, .toolbar::after {
  content: ''; position: sticky; flex: 0 0 var(--fade-w); width: var(--fade-w); align-self: stretch;
  pointer-events: none; opacity: 0; transition: opacity .15s; z-index: 2;
}
.toolbar::before { left: 0; margin-right: calc(-1 * (var(--fade-w) + var(--fade-gap))); background: inherit; mask-image: linear-gradient(90deg, #000, transparent); -webkit-mask-image: linear-gradient(90deg, #000, transparent); }
.toolbar::after { right: 0; margin-left: calc(-1 * (var(--fade-w) + var(--fade-gap))); background: inherit; mask-image: linear-gradient(270deg, #000, transparent); -webkit-mask-image: linear-gradient(270deg, #000, transparent); }
.toolbar.fade-l::before, .toolbar.fade-r::after { opacity: 1; }

/* ---------- tablette, téléphone : sous 1 024 px de large (le seuil de la barre d'onglets commune), dans toutes les orientations, la page ne défile jamais :
   de haut en bas la carte (toujours visible), la poignée, le panneau, la barre d'onglets du bas (68 px, .ui-tabbar du bloc commun). La hauteur de la carte est posée par spSync (52 % de la place
   entre le haut du contenu et la barre, moins la poignée, bornée) ; seul le panneau défile, et il montre la section de l'onglet ouvert, seule (data-active-tab sur le body) ---------- */
@media (max-width: 1023.98px) {
  .app { position: fixed; top: var(--mp-top, 60px); bottom: calc(68px + env(safe-area-inset-bottom, 0px)); left: 0; right: 0; padding-top: 0; display: grid; grid-template-columns: minmax(0, 1fr); grid-template-rows: auto minmax(0, 1fr); }
  .mapwrap { height: 40vh; min-height: 0; min-width: 0; border-left: none; border-bottom: 2px solid var(--amber-dark); }
  .app > .panel { order: 0; }
  .panel { overflow-y: auto; overscroll-behavior: contain; -webkit-overflow-scrolling: touch; min-height: 0; }
  /* un onglet montre sa section, seule : ni en-tête, ni icône « Tout replier », le contenu toujours visible (même replié au grand écran : rp_folds_v1 n'est ni lu ni écrit ici) ;
     la boîte reste en place, ses filets invisibles, pour que les largeurs des lignes soient celles d'aujourd'hui */
  #panel > .ed-section { display: none; border-color: transparent; background: none; margin-bottom: 0; }
  body[data-active-tab="route"] #panel > .ed-section[data-section="route"],
  body[data-active-tab="refs"] #panel > .ed-section[data-section="refs"],
  body[data-active-tab="layers"] #panel > .ed-section[data-section="layers"],
  body[data-active-tab="nav"] #panel > .ed-section[data-section="nav"] { display: block; }
  #panel > .ed-section > .ui-fa-box { display: none; }
  #panel > .ed-section > .ed-body { display: block; }
  body.rp-kbmap #panel { display: none; }
  /* la carte en grand, pendant le cadre d'export et le dessin (spFull) : toute la hauteur sous la barre du haut ; le panneau, la poignée et la barre d'onglets sont cachés, rien n'est écrit en mémoire */
  body.rp-mapfull .app { grid-template-rows: auto !important; }
  html:not(.ui-kb) body.rp-mapfull .app { bottom: 0; }
  body.rp-mapfull #panel, body.rp-mapfull #rp-split { display: none; }
  body.rp-mapfull #tab-bar { display: none !important; }
  /* l'export : la barre des modes s'efface ; la barre d'export prend la largeur, en bas de la carte au-dessus de la mention Leaflet (--exp-bot, mesuré par expLayout), la consigne au-dessus des boutons (à côté d'eux dès 720 px) */
  body.rp-mapfull-exp #tapmode { display: none; }
  body.rp-mapfull-exp .export-bar { left: 0; right: 0; bottom: var(--exp-bot, 0px); transform: none; width: auto; max-width: none; gap: 0; align-items: stretch;
    background: var(--olive-deep); border-top: 2px solid var(--amber-dark); box-shadow: 0 -2px 8px rgba(0,0,0,.4); }
  body.rp-mapfull-exp .eb-row { flex-wrap: nowrap; border: 0; box-shadow: none; background: none; padding: 4px; }
  body.rp-mapfull-exp .eb-hint { order: -1; background: none; padding: 5px 8px 0; }
}
@media (max-width: 1023.98px) and (min-width: 720px) {
  body.rp-mapfull-exp .export-bar { flex-direction: row; align-items: center; justify-content: center; }
  body.rp-mapfull-exp .eb-hint { order: 0; padding: 0 8px; flex: 0 1 auto; }
  body.rp-mapfull-exp .eb-row { flex: 0 0 auto; }
}
/* ---------- téléphone (sous 720 px), les onglets une fois posés (data-active-tab) : la carte ou le panneau, jamais les deux, et pas de poignée. « Carte » n'existe qu'ici ;
   la hauteur de la carte est toute la place (spSync), la carte cachée garde sa vue (SP.away, SP.hold, pendingView). Les pages de profil, sans barre d'onglets, gardent le partage ---------- */
@media (max-width: 719.98px) {
  body:not([data-profile])[data-active-tab] .app { grid-template-rows: minmax(0, 1fr) !important; }       /* une seule rangée : le partage (auto, poignée, reste) ne vaut pas ici */
  body:not([data-profile])[data-active-tab] #rp-split { display: none; }
  body:not([data-profile])[data-active-tab="map"] #panel { display: none; }
  body:not([data-profile])[data-active-tab]:not([data-active-tab="map"]) .mapwrap { display: none; }
}
@media (min-width: 720px) { #tab-bar > [data-tab="map"] { display: none; } }
/* « Calques » sans calque : la note qui dit comment en avoir, et pas de « Retirer tous les calques » */
#layers-empty[hidden], #btn-layers-clear[hidden] { display: none; }
@media (max-width: 719.98px) {
  .panel { padding: 10px; }
  table.nav { font-size: 11px; }
}
@media (max-width: 479.98px) { .tb-btn { padding: 0 8px; min-width: 40px; } }
/* heures réelles : sous un point de la carte (cadenas, pastille rouge C13 bis), au tableau de Navigation (le temps, son champ, son cadenas) et le bandeau des tronçons intenables */
.wp-time { display: inline-flex; align-items: center; gap: 4px; }
.wp-time .tm-ico { flex: none; width: 11px; height: 11px; }
.wp-time.red { background: var(--mp-sig-red); color: #fff; }
.wp-time.amb { background: var(--mp-sig-orange); color: var(--ink); }
.tm-warn { margin-left: 2px; }
.tm-wrap { display: flex; align-items: center; gap: 8px; margin-top: 2px; }
.tm-t { box-sizing: border-box; display: inline-flex; align-items: center; gap: 4px; min-height: 28px; padding: 0 6px; margin: 0 0 0 -6px; font: inherit; letter-spacing: 0; color: inherit; background: transparent; border: 1px solid transparent; border-radius: 0; cursor: pointer; }
.tm-t:hover { border-color: #463f30; }
.tm-t:focus-visible { outline: 2px solid var(--amber); outline-offset: 1px; }
.tm-t.red { margin-left: 0; color: #fff; background: var(--mp-sig-red); border-color: var(--mp-sig-red); }
.tm-t.amb { margin-left: 0; color: var(--ink); background: var(--mp-sig-orange); border-color: var(--mp-sig-orange); }
.tl-chip { display: inline-block; box-sizing: border-box; margin-right: 6px; padding: 0 4px; font-size: 10px; line-height: 15px; font-weight: 700; letter-spacing: .8px; text-transform: uppercase; color: inherit; border: 1px solid currentColor; }
.v-auto { font-style: italic; color: var(--mp-sig-orange); }
.v-err { color: var(--mp-sig-red); }
.v-auto.v-plain { color: inherit; }
.v-err.v-plain { color: inherit; }
/* l'orange : le contour des boîtes du tronçon, l'étiquette en pastille sous chacune, le bandeau et son bouton */
.lb-amb .lb-bg { stroke: var(--mp-sig-orange-line); stroke-width: 2.4; }
.amb-lab { white-space: nowrap; font-family: var(--f-mono); font-size: 11.5px; font-weight: 400; line-height: 1.3; color: var(--ink); background: var(--mp-sig-orange); padding: 1px 6px; }
.amb-lab.amb-box { position: absolute; left: 50%; transform: translateX(-50%); }
.amb-lab.amb-solo { display: inline-block; transform: translate(-50%, 14px); }
.ui-bandeau.amb { border-left-color: var(--mp-sig-orange); }
.ui-bandeau.amb .amb-t { margin-right: 6px; }
.ui-bandeau.amb .amb-t b { font-weight: 700; }
.ui-bandeau.amb .amb-apply { margin-top: 4px; }
.nav-red { margin: 0; }
.ed-section .ed-body > #nav-red { margin: 0 0 12px; }
.ed-section .ed-body > #nav-amb .ui-bandeau { margin: 0; }
#nav-amb .ui-bandeau + .ui-bandeau { margin-top: 8px; }
#nav-amb:not(:empty) { margin-bottom: 12px; }
#nav-red:not([hidden]) + #nav-amb:not(:empty) { margin-top: -4px; }
.tl-chip.tl-role { border-style: dashed; }
.nav-red[hidden] { display: none; }
.nav-red div + div { margin-top: 4px; }
.nav-red b { font-weight: 700; }
@media (pointer: coarse) {
  .tm-t { min-height: 44px; }
}

/* la ligne d'heure sous chaque point (.pt-tm) et le cadenas (.tm-lock) : point_entry_block.py */

/* ---------- au doigt : 44 px (le bloc d'interface commun pose min-height et min-width à spécificité zéro ; ce que ce module disait plus bas l'emporte et se corrige ici, sous la même condition) ---------- */
@media (pointer: coarse) {
  .in { min-height: 44px; }                                         /* les champs du panneau, ceux des lignes de point comprises (la hauteur seule : leurs largeurs sont celles de la base) */
  .tb-btn, .tapmode .tb-btn { min-width: 44px; }                    /* la barre des modes (Point · Réf. · Lire · Dessin · Règle) */
  /* les commandes de la carte (dans .leaflet-container, que la règle commune n'atteint pas) : le bouton de recherche (son champ et sa croix sont déjà à 44 px) et la barre des modes */
  .rp-search-btn, .rp-full-btn, .tapmode .tb-btn { min-width: 44px; min-height: 44px; }
}
/* la poignée entre la carte et le panneau : 44 px de haut, son trait au centre (flex), inchangé */
@media (pointer: coarse) and (max-width: 1023.98px) {
  .app { grid-template-rows: auto 44px minmax(0, 1fr) !important; }
  .rp-split { height: 44px; }
}
@media (pointer: coarse) and (max-width: 719.98px) {
  /* la liste des routes : à 16 px le nom de la route est coupé de 4 px à 390 ; un peu moins de marge, sans changer la disposition */
  .rs-pick .tbm-trigger { padding: 0 32px 0 10px; }
}
"""
CSS = CSS.replace('__STARDOS_400__', A['STARDOS_400'])
CSS = CSS.replace('__STARDOS_700__', A['STARDOS_700'])
CSS = CSS.replace('__OSWALD_500__', A['OSWALD_500'])
CSS = CSS.replace('__OSWALD_700__', A['OSWALD_700'])
CSS = CSS.replace('__ROBOTO_MONO_400__', A['ROBOTO_MONO_400'])
CSS = CSS.replace('__B612_400__', A['B612_400'])
CSS = CSS.replace('__B612_700__', A['B612_700'])
CSS = CSS.replace('__B612_MONO_400__', A['B612_MONO_400'])
CSS = CSS.replace('__BARLOW_COND_500__', A['BARLOW_COND_500'])
CSS = CSS.replace('__BARLOW_COND_600__', A['BARLOW_COND_600'])

# ============================================================
# HTML
# ============================================================
HTML = r"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0, viewport-fit=cover">
<meta name="theme-color" content="#1a1e10">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<title>Route Planner — Mission Plan</title>
<!-- Leaflet 1.9.4 (BSD-2-Clause) — embarqué -->
<style>__LIB_LEAFLET_CSS__</style>
<style>
__CSS__
</style>
<script>__LIB_LEAFLET__</script>
<script>__LIB_MILSYMBOL__</script>
<script>__LIB_HTML2CANVAS__</script>
<!-- JSZip v3.10.1 — embarqué pour le .zip des bandes de carte -->
<script>__LIB_JSZIP__</script>
</head>
<body data-theme="cw-nato">

<!-- ===== BARRE ===== -->
<header class="toolbar" role="toolbar" aria-label="Route Planner" data-i18n-aria-label="app.title">
  <div class="tb-brand">
    <span class="tb-brand-main">ROUTE PLANNER</span>
    <span class="tb-brand-short" data-i18n="app.short"></span>
    <span class="tb-brand-sub" data-i18n="tb.subtitle">NAVIGATION</span>
  </div>
  <button type="button" class="tb-btn tb-file" id="btn-open" data-i18n-title="tb.open.tip" title="Ouvrir un travail de Mission Plan (JSON)" data-i18n-aria-label="tb.open.tip" aria-label="Ouvrir un travail de Mission Plan (JSON)">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v1H3z"/><path d="M3 10h19l-2 8a2 2 0 0 1-2 1.5H5a2 2 0 0 1-2-2z"/></svg>
    <span class="tb-btn-label solo" data-i18n="tb.open">Ouvrir…</span></button>
  <input type="file" id="file-open" hidden>
  <button type="button" class="tb-btn tb-file" id="btn-save" data-i18n-title="work.save.tip" title="Sauvegarder tout le travail de Mission Plan (JSON)" data-i18n-aria-label="work.save.tip" aria-label="Sauvegarder tout le travail de Mission Plan (JSON)">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 3h11l4 4v13a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z"/><path d="M8 3v5h7V3"/><rect x="7" y="13" width="10" height="8"/></svg>
    <span class="tb-btn-label solo" data-i18n="tb.save">Sauvegarder</span>
  </button>
  <button type="button" class="tb-btn tb-file" id="btn-export-menu" aria-haspopup="menu" aria-expanded="false" data-i18n-title="tb.export.tip" title="Exporter l'image pour le briefing ou le fichier du Route Tool" data-i18n-aria-label="tb.export.tip" aria-label="Exporter l'image pour le briefing ou le fichier du Route Tool">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>
    <span class="tb-btn-label solo" data-i18n="tb.export">Exporter</span>
    <svg class="dsp-chev" viewBox="0 0 10 6" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M1 1l4 4 4-4"/></svg></button>
  <span class="tb-sep tb-files-end" aria-hidden="true"></span>
  <button type="button" class="tb-btn" id="btn-display" aria-haspopup="menu" aria-expanded="false" data-i18n-title="tb.display.tip" title="Fond, unités et ce que montre la carte">
    <svg class="dsp-eye" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M1.5 12S5.5 5 12 5s10.5 7 10.5 7-4 7-10.5 7S1.5 12 1.5 12z"/><circle cx="12" cy="12" r="3"/></svg>
    <span data-i18n="tb.display">Affichage</span>
    <svg class="dsp-chev" viewBox="0 0 10 6" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M1 1l4 4 4-4"/></svg>
    <i class="dsp-dot" id="dsp-dot" hidden></i>
  </button>
  <span class="tb-sep"></span>
  <span class="tb-label" data-i18n="tb.theatre">Théâtre</span>
  <select class="tb-sel" id="theatre" data-i18n-aria-label="tb.theatre" aria-label="Théâtre"></select>
  <span class="tb-sep"></span>
  <button type="button" class="tb-btn danger" id="btn-clear" data-i18n-title="tb.clear.tip" title="Effacer…" data-i18n-aria-label="tb.clear.tip" aria-label="Effacer…">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg>
    <span class="tb-btn-label solo" data-i18n="tb.clear">Effacer</span></button>
  <select class="tb-sel" id="theme" data-i18n-title="tb.theme.tip" title="Thème graphique" data-i18n-aria-label="tb.theme.tip" aria-label="Thème graphique">
    <option value="cw-nato" data-i18n="theme.cw-nato">Cold War OTAN</option>
    <option value="cw-soviet" data-i18n="theme.cw-soviet">Cold War soviétique</option>
    <option value="modern-nato" data-i18n="theme.modern-nato">OTAN moderne</option>
    <option value="modern-east" data-i18n="theme.modern-east">Bloc de l’Est moderne</option>
    <option value="cartes-jour" data-i18n="theme.cartes-jour">Salle des cartes · jour</option>
    <option value="cartes-nuit" data-i18n="theme.cartes-nuit">Salle des cartes · nuit</option>
    <option value="archives-jour" data-i18n="theme.archives-jour">Archives · jour</option>
    <option value="archives-nuit" data-i18n="theme.archives-nuit">Archives · nuit</option>
  </select>
  <div class="tb-spacer"></div>
  <div class="tb-classif">NAV LOG // RESTRICTED</div>
  <button type="button" class="tb-lang-btn" id="btn-lang" data-i18n-title="tb.lang.tip" title="Passer en anglais" data-i18n-aria-label="tb.lang.tip" aria-label="Passer en anglais"><svg viewBox="0 0 20 14" width="22" height="15" xmlns="http://www.w3.org/2000/svg"><rect width="20" height="14" fill="#012169"/><path d="M0,0 L20,14 M20,0 L0,14" stroke="#fff" stroke-width="2.8"/><path d="M0,0 L20,14 M20,0 L0,14" stroke="#C8102E" stroke-width="1.6"/><rect x="8" width="4" height="14" fill="#fff"/><rect y="5" width="20" height="4" fill="#fff"/><rect x="9" width="2" height="14" fill="#C8102E"/><rect y="6" width="20" height="2" fill="#C8102E"/></svg></button>
</header>

<!-- ===== APP ===== -->
<main class="app" id="app">
  <section class="mapwrap">
    <div id="map"></div>
    <div class="fallback" id="fallback" role="status" title="Le fond revient de lui-même dès qu’il répond. Affichage › Fond pour en choisir un autre. Sous Chrome, depuis un réseau local : autorisez l’accès au réseau local pour cette page."><i class="fb-dot"></i><span class="fb-t"><span class="fb-m">Fond indisponible : grille seule</span><span class="fb-r"></span></span></div>
    <div class="dr-ui" id="dr-ui" hidden>
      <div class="dr-hint" id="dr-hint" role="status" hidden><span class="dr-msg" id="dr-msg"></span><span class="dr-acts" id="dr-acts"></span></div>
      <div class="dr-bar" id="dr-bar" role="toolbar"></div>
      <div class="dr-pop" id="dr-pop" hidden>
        <h4 data-i18n="dr.menu.title">Dessiner dans</h4>
        <div id="dr-ly-list"></div>
        <div class="dr-new"><input type="text" id="dr-ly-name" maxlength="40" autocomplete="off" spellcheck="false" data-i18n-placeholder="dr.menu.name" data-i18n-aria-label="dr.menu.name" placeholder="Nom du calque" aria-label="Nom du calque"><button type="button" class="tb-btn" data-dr="newlayer" data-i18n="dr.menu.add">+ Calque</button></div>
      </div>
    </div>
    <div class="dr-sheet" id="dr-sheet" role="group" hidden></div>
    <div class="export-layer" id="export-layer" hidden>
      <div class="export-frame" id="export-frame"><span class="ef-label" id="ef-label"></span></div>
      <div class="export-bar" id="export-bar" role="toolbar" data-i18n-aria-label="frame.hint" aria-label="Déplacez et zoomez la carte sous le cadre.">
        <div class="eb-row">
          <span class="tb-group" role="group">
            <button type="button" class="tb-btn on" data-exo="landscape" aria-pressed="true" data-i18n="frame.landscape">Paysage</button>
            <button type="button" class="tb-btn" data-exo="portrait" aria-pressed="false" data-i18n="frame.portrait">Portrait</button>
          </span>
          <button type="button" class="tb-btn" id="exp-cancel" data-i18n="frame.cancel">Annuler</button>
          <button type="button" class="tb-btn primary" id="exp-go" data-i18n="frame.export">Exporter</button>
        </div>
        <div class="eb-hint" data-i18n="frame.hint">Déplacez et zoomez la carte sous le cadre.</div>
      </div>
    </div>
  </section>
  <div class="rp-split" id="rp-split" role="separator" aria-orientation="horizontal" tabindex="0" data-i18n-title="sp.title" data-i18n-aria-label="sp.title" title="Glissez pour agrandir ou réduire la carte ; touchez deux fois pour revenir à la taille d'origine" aria-label="Glissez pour agrandir ou réduire la carte ; touchez deux fois pour revenir à la taille d'origine"><div class="grip"></div></div>
  <aside class="panel" id="panel">
    <div class="ar-form"><span data-i18n="ar.form">Formulaire RP-1</span><small data-i18n="ar.formSub">Route</small></div>
    <div class="ed-section" data-section="route" data-open="true">
      <div class="ui-fa-box"><button type="button" class="ed-head ui-fold-head" aria-expanded="true"><span class="ed-title" data-i18n="sec.route">Route</span><small id="pt-count"></small></button></div>
      <div class="ed-body">
        <div class="rs-set">
          <div class="rs-pick">
            <select class="rs-pick-sel" id="route-list" data-lbl="rs.list"></select>
            <button type="button" class="rs-sq" id="rs-add" data-i18n-title="rs.new" title="Nouvelle route" data-i18n-aria-label="rs.new" aria-label="Nouvelle route">+</button>
            <button type="button" class="rs-sq" id="rs-more" aria-haspopup="menu" aria-expanded="false" data-i18n-title="rs.more" title="Autres actions" data-i18n-aria-label="rs.more" aria-label="Autres actions">…</button>
          </div>
          <p class="ui-note rs-count" id="rs-count" role="status"></p>
          <details class="ui-impbox" id="imp-route" open>
            <summary class="ui-fold-head"><span data-i18n="fx.title">Importer</span></summary>
            <button type="button" class="tb-btn ui-impbtn" id="imp-route-file"><span class="ui-imp-t" data-i18n="fx.route">Importer une route…</span><span class="ui-imp-h" data-i18n="fx.route.n">Sauvegarde du travail (.json) ou route du Route Tool de DCS (.lua).</span></button>
            <button type="button" class="tb-btn ui-impbtn" id="imp-route-multi"><span class="ui-imp-t" data-i18n="fx.multi">Importer des routes du briefing, de HQ ou d’un paquet…</span><span class="ui-imp-h" data-i18n="fx.multi.n">Chaque groupe choisi entre avec sa route.</span></button>
          </details>
        </div>
        <div class="rn">
          <label class="lbl" for="route-name" data-i18n="f.name">Nom de la route</label>
          <input class="in" id="route-name" type="text" maxlength="60" autocomplete="off" spellcheck="false">
          <p class="rs-groups" id="rs-groups"></p>
          <div class="rs-btns"><button type="button" class="tb-btn" id="rs-assign" data-i18n="rs.assign">Groupes…</button></div>
        </div>
        <div class="gs-def-row"><label class="lbl" for="gs-def" id="gs-lbl" data-i18n="f.gs.def">Vitesse par défaut</label><input class="in" id="gs-def" type="text" inputmode="numeric" autocomplete="off" spellcheck="false"><span class="gs-def-u" id="gs-unit"></span></div>
        <div id="pts-bans" class="pts-bans" role="status"></div>
        <div id="pts"></div>
        <div class="pts-add"><button type="button" class="tb-btn primary" id="btn-add-wp" data-i18n="add.wp">+ Point</button></div>
        <datalist id="tl-sugg"><option value="IP"></option><option value="TGT"></option></datalist>
        <p class="ui-note" data-i18n="help.route">Touchez la carte pour ajouter un point, ou « + Point » puis tapez sa position ; glissez un point pour le déplacer, sauf en mode Lire ; le « + » d'une branche insère un point.</p>
      </div>
    </div>
    <div class="ed-section" data-section="refs" data-open="false">
      <div class="ui-fa-box"><button type="button" class="ed-head ui-fold-head" aria-expanded="false"><span class="ed-title" data-i18n="sec.refs">Points de référence</span><small id="ref-count"></small></button></div>
      <div class="ed-body">
        <div id="refs"></div>
        <div class="pts-add"><button type="button" class="tb-btn primary" id="btn-add-ref" data-i18n="add.ref">+ Réf.</button></div>
        <p class="ui-note" data-i18n="help.refs">Choisissez « Réf. » en haut de la carte, puis touchez la carte, ou « + Réf. » puis tapez sa position ; glissez une référence pour la déplacer.</p>
      </div>
    </div>
    <div class="ed-section" data-section="layers" id="sec-layers" data-open="false" hidden>
      <div class="ui-fa-box"><button type="button" class="ed-head ui-fold-head" aria-expanded="false"><span class="ed-title" data-i18n="sec.layers">Calques</span><small id="layers-count"></small></button></div>
      <div class="ed-body">
        <p class="ui-note" id="layers-empty" data-i18n="layers.empty" hidden>Aucun calque. Importez un fichier CombatFlite, ou créez les vôtres en mode Dessin.</p>
        <div class="ui-impbox" id="imp-layers">
          <button type="button" class="tb-btn ui-impbtn" id="imp-layers-file"><span class="ui-imp-t" data-i18n="fx.layers">Importer des calques…</span><span class="ui-imp-h" data-i18n="fx.layers.n">Fichier CombatFlite (.cf) ou sauvegarde du travail (.json) : ils s’ajoutent à ceux de la carte.</span></button>
        </div>
        <div id="layers-list"></div>
        <button type="button" class="tb-btn cf-clear" id="btn-layers-clear" data-i18n="layers.removeAll">Retirer tous les calques</button>
        <p class="ui-note" data-i18n="layers.help">En mode Lire, touchez un objet pour lire sa fiche. En mode Point ou Réf., une cible touchée devient un point de la route ou une référence. En mode Dessin, vous créez et modifiez vos propres calques.</p>
      </div>
    </div>
    <div class="ed-section" data-section="nav" data-open="false">
      <div class="ui-fa-box"><button type="button" class="ed-head ui-fold-head" aria-expanded="false"><span class="ed-title" data-i18n="sec.nav">Navigation</span></button></div>
      <div class="ed-body">
        <div class="ui-bandeau err nav-red" id="nav-red" role="status" hidden></div>
        <div id="nav-amb" role="status"></div>
        <div class="hdg nav-set">
          <div><div class="lbl" data-i18n="f.lbx">Boîtes de branche</div><span class="tb-group" role="group" data-i18n-aria-label="f.lbx" aria-label="Boîtes de branche"><button type="button" class="tb-btn" data-lbx="none" aria-pressed="false" data-i18n="lbx.none">Aucune</button><button type="button" class="tb-btn" data-lbx="min" aria-pressed="false" data-i18n="lbx.min">Minimale</button><button type="button" class="tb-btn" data-lbx="full" aria-pressed="true" data-i18n="lbx.full">Complète</button></span></div>
          <div class="gs"><label class="lbl" for="mg-def" id="mg-lbl" data-i18n="nav.margin">Marge (± %)</label><input class="in" id="mg-def" type="text" inputmode="numeric" autocomplete="off" spellcheck="false"></div>
          <div><div class="lbl" data-i18n="f.turns">Virages (inclinaison)</div><span class="tb-group" role="group" data-i18n-aria-label="f.turns" aria-label="Virages (inclinaison)"><button type="button" class="tb-btn" data-trn="0" aria-pressed="true" data-i18n="trn.none">Aucun</button><button type="button" class="tb-btn" data-trn="15" aria-pressed="false">15°</button><button type="button" class="tb-btn" data-trn="30" aria-pressed="false">30°</button><button type="button" class="tb-btn" data-trn="45" aria-pressed="false">45°</button></span></div>
        </div>
        <p class="ui-note" id="mg-note" data-i18n="nav.margin.n">Marge : variation permise des vitesses pour tenir les heures verrouillées.</p>
        <p class="ui-note" id="trn-note" hidden><span id="trn-help" data-i18n="trn.help"></span><span class="trn-warn" id="trn-warn" hidden></span></p>
        <div class="hdg">
          <div><div class="lbl" data-i18n="f.ref">Cap</div><span class="tb-group" role="group"><button type="button" class="tb-btn" data-ref="true" aria-pressed="true" data-i18n="ref.true">Vrai</button><button type="button" class="tb-btn" data-ref="mag" aria-pressed="false" data-i18n="ref.mag">Magnétique</button></span></div>
          <div><div class="lbl" data-i18n="f.diss">DISS-15</div><span class="tb-group" role="group" data-i18n-aria-label="f.diss" aria-label="DISS-15"><button type="button" class="tb-btn" data-diss="off" aria-pressed="true" data-i18n="diss.off">Masquer</button><button type="button" class="tb-btn" data-diss="on" aria-pressed="false" data-i18n="diss.on">Afficher</button></span></div>
        </div>
        <div id="dv-wrap" hidden>
          <div class="hdg dv-row">
            <div><div class="lbl" data-i18n="f.dv">Déclinaison</div><span class="tb-group" role="group" data-i18n-aria-label="f.dv" aria-label="Déclinaison"><button type="button" class="tb-btn" data-dvm="calc" aria-pressed="true" data-i18n="dv.calc">Calculée</button><button type="button" class="tb-btn" data-dvm="manual" aria-pressed="false" data-i18n="dv.manual">Saisie</button></span></div>
            <div class="dv-year" id="dv-year-w"><label class="lbl" for="dv-year" data-i18n="f.dvy">Année</label><input class="in" id="dv-year" type="text" inputmode="numeric" maxlength="4" autocomplete="off" spellcheck="false" data-i18n-placeholder="dv.year.ph" placeholder="défaut"></div>
            <div id="dv-force-w"><div class="lbl dv-nolbl" aria-hidden="true"></div><button type="button" class="tb-btn" id="dv-force" aria-pressed="false" data-i18n="dv.force">Forcer</button></div>
            <div class="decl" id="dv-decl-w"><label class="lbl" for="decl" data-i18n="f.decl">Déclinaison (°)</label><input class="in" id="decl" type="text" inputmode="decimal" autocomplete="off" spellcheck="false" data-i18n-placeholder="f.decl.ph" placeholder="+4,5"></div>
          </div>
          <p class="ui-note" id="dv-help" data-i18n="nav.decl.help"></p>
          <div class="ui-bandeau err" id="decl-warn" role="alert" hidden data-i18n="nav.decl.warn"></div>
          <p class="dv-src" id="dv-src"></p>
        </div>
        <div class="sheet">
          <div class="sheet-top"><span id="nav-title"></span></div>
          <div class="sheet-top sheet-diss" id="nav-diss" hidden><span id="nav-diss-t"></span></div>
          <table class="nav">
            <thead><tr><th scope="col" data-i18n="nav.th.no">N°</th><th scope="col" data-i18n="nav.th.pt">Point · alt.</th><th scope="col" colspan="2" data-i18n="nav.th.co">MGRS · DMS / cap · distance</th></tr></thead>
            <tbody id="nav-body"></tbody>
          </table>
          <div class="total"><span data-i18n="nav.total">TOTAL</span><b id="nav-total"></b></div>
          <div id="nav-refs-wrap" hidden>
            <div class="sheet-top sub"><span data-i18n="nav.refs">POINTS DE RÉFÉRENCE</span></div>
            <table class="nav"><tbody id="nav-refs"></tbody></table>
          </div>
        </div>
      </div>
    </div>
  </aside>
</main>

<!-- ===== ONGLETS DU PANNEAU (sous 1 024 px) : la barre du bas est celle du bloc d'interface commun (ui_block.py, .ui-tabbar) ===== -->
<nav class="ui-tabbar" id="tab-bar" role="tablist" data-i18n-aria-label="tab.bar.aria" aria-label="Panneau du Route Planner">
  <button type="button" data-tab="map" role="tab" aria-selected="false"><span class="tab-ico">▦</span><span data-i18n="tab.map">Carte</span></button>
  <button type="button" data-tab="route" role="tab" aria-selected="false"><span class="tab-ico">⟿</span><span data-i18n="tab.route">Route</span></button>
  <button type="button" data-tab="refs" role="tab" aria-selected="false"><span class="tab-ico">◆</span><span data-i18n="tab.refs">Réf.</span></button>
  <button type="button" data-tab="layers" role="tab" aria-selected="false"><span class="tab-ico">▧</span><span data-i18n="tab.layers">Calques</span></button>
  <button type="button" data-tab="nav" role="tab" aria-selected="false"><span class="tab-ico">🧭</span><span data-i18n="tab.nav">Nav.</span></button>
</nav>

<!-- ===== FENÊTRE : OUVRIR UNE ROUTE DU ROUTE TOOL ===== -->
<div class="ui-modal" id="rt-open-modal" hidden role="dialog" aria-modal="true" aria-labelledby="rt-open-title">
  <div class="ui-backdrop" id="rt-open-backdrop"></div>
  <div class="ui-panel ui-wide" role="document">
    <button type="button" class="ui-close" id="rt-open-close" data-i18n-aria-label="modal.close" aria-label="Fermer">&times;</button>
    <h2 class="ui-title" id="rt-open-title" data-i18n="rt.open.title">Importer une route du Route Tool</h2>
    <p class="rt-file" id="rt-open-file"></p>
    <div class="rt-block">
      <label class="rt-lbl" for="rt-theatre" data-i18n="tb.theatre">Théâtre</label>
      <select class="rt-in" id="rt-theatre"></select>
      <p class="rt-note" data-i18n="rt.open.theatreNote">Le théâtre décide de la conversion des coordonnées.</p>
    </div>
    <div class="rt-list" id="rt-routes" role="radiogroup"></div>
    <p class="rt-note rt-warn" id="rt-replace-note" hidden data-i18n="rt.open.replace">La route en cours est remplacée.</p>
    <div class="ui-actions">
      <button type="button" class="ui-btn" id="rt-open-cancel" data-i18n="rt.cancel">Annuler</button>
      <button type="button" class="ui-btn primary" id="rt-open-go" data-i18n="rt.open.go">Importer la route</button>
    </div>
  </div>
</div>

<!-- ===== FENÊTRE : EXPORTER VERS LE ROUTE TOOL ===== -->
<div class="ui-modal" id="rt-export-modal" hidden role="dialog" aria-modal="true" aria-labelledby="rt-export-title">
  <div class="ui-backdrop" id="rt-export-backdrop"></div>
  <div class="ui-panel" role="document">
    <button type="button" class="ui-close" id="rt-export-close" data-i18n-aria-label="modal.close" aria-label="Fermer">&times;</button>
    <h2 class="ui-title" id="rt-export-title" data-i18n="rt.exp.title">Exporter vers le Route Tool</h2>
    <div class="rt-block">
      <label class="rt-lbl" for="rt-name" data-i18n="rt.exp.name">Nom de la route dans le Route Tool</label>
      <input class="rt-in" id="rt-name" type="text" autocomplete="off" spellcheck="false">
    </div>
    <p class="rt-note" id="rt-help"></p>
    <p class="rt-note rt-warn" id="rt-refs-note" hidden data-i18n="rt.exp.refs">Les points de référence ne passent pas au Route Tool.</p>
    <div class="ui-actions col">
      <button type="button" class="ui-btn primary" id="rt-add"></button>
      <button type="button" class="ui-btn" id="rt-new" data-i18n="rt.exp.new">Créer un fichier neuf</button>
      <button type="button" class="ui-btn" id="rt-export-cancel" data-i18n="rt.cancel">Annuler</button>
    </div>
    <input type="file" id="file-rt" hidden>
  </div>
</div>

<!-- ===== FENÊTRE : BANDES DE CARTE (une planche A4 par branche) ===== -->
<div class="ui-modal" id="bnd-modal" hidden role="dialog" aria-modal="true" aria-labelledby="bnd-title">
  <div class="ui-backdrop" id="bnd-backdrop"></div>
  <div class="ui-panel" role="document">
    <button type="button" class="ui-close" id="bnd-close" data-i18n-aria-label="modal.close" aria-label="Fermer">&times;</button>
    <h2 class="ui-title" id="bnd-title" data-i18n="bnd.title">Bandes de carte</h2>
    <p class="rt-note bnd-lead" data-i18n="bnd.lead">Une planche A4 par branche, cap en haut, à l’échelle ; une branche trop longue continue sur la planche suivante.</p>
    <div class="bnd-block">
      <span class="rt-lbl" id="bnd-scale-lbl" data-i18n="bnd.scale">Échelle</span>
      <div class="ui-seg bnd-seg" id="bnd-scales" role="group" aria-labelledby="bnd-scale-lbl"></div>
    </div>
    <div class="bnd-head">
      <span class="rt-lbl" id="bnd-legs-lbl" data-i18n="bnd.legs">Branches</span>
      <div class="bnd-two">
        <button type="button" class="ui-btn" id="bnd-all" data-i18n="bnd.all">Toutes</button>
        <button type="button" class="ui-btn" id="bnd-none" data-i18n="bnd.none">Aucune</button>
      </div>
    </div>
    <div class="rt-list bnd-list" id="bnd-list" role="group" aria-labelledby="bnd-legs-lbl"></div>
    <p class="bnd-total" id="bnd-total"></p>
    <p class="rt-note bnd-note" data-i18n="bnd.note">Le fond, la grille et les calques sont ceux de la carte. Les noms imprimés dans le fond tournent avec lui.</p>
    <div class="ui-actions col">
      <button type="button" class="ui-btn primary" id="bnd-kb" data-i18n="bnd.kb">Vers le kneeboard</button>
      <button type="button" class="ui-btn" id="bnd-zip" data-i18n="bnd.zip">Télécharger (.zip)</button>
      <button type="button" class="ui-btn" id="bnd-cancel" data-i18n="rt.cancel">Annuler</button>
    </div>
  </div>
</div>

<!-- ===== FENÊTRE : CALQUES D'UN FICHIER COMBATFLITE ===== -->
<div class="ui-modal" id="cf-import-modal" hidden role="dialog" aria-modal="true" aria-labelledby="cf-import-title">
  <div class="ui-backdrop" id="cf-import-backdrop"></div>
  <div class="ui-panel" role="document">
    <button type="button" class="ui-close" id="cf-import-close" data-i18n-aria-label="modal.close" aria-label="Fermer">&times;</button>
    <h2 class="ui-title" id="cf-import-title" data-i18n="cf.import.title">Calques CombatFlite</h2>
    <p class="rt-file" id="cf-import-file"></p>
    <p class="rt-note" data-i18n="cf.import.note">Cochez les calques à afficher. Ils restent en lecture seule.</p>
    <div class="rt-list" id="cf-import-list"></div>
    <div class="ui-actions">
      <button type="button" class="ui-btn" id="cf-import-cancel" data-i18n="rt.cancel">Annuler</button>
      <button type="button" class="ui-btn primary" id="cf-import-go" data-i18n="cf.import.go">Afficher</button>
    </div>
  </div>
</div>

<!-- ===== FENÊTRE : EFFACER — CHOISIR CE QUI S'EFFACE ===== -->
<div class="ui-modal" id="clr-modal" hidden role="dialog" aria-modal="true" aria-labelledby="clr-title">
  <div class="ui-backdrop" id="clr-backdrop"></div>
  <div class="ui-panel" role="document">
    <button type="button" class="ui-close" id="clr-close" data-i18n-aria-label="modal.close" aria-label="Fermer">&times;</button>
    <h2 class="ui-title" id="clr-title" data-i18n="clr.title">Effacer</h2>
    <div class="rt-list" id="clr-list"></div>
    <div class="ui-actions">
      <button type="button" class="ui-btn" id="clr-cancel" data-i18n="rt.cancel">Annuler</button>
      <button type="button" class="ui-btn" id="clr-all" data-i18n="clr.all">Tout effacer</button>
      <button type="button" class="ui-btn primary" id="clr-go" data-i18n="clr.go">Effacer la sélection</button>
    </div>
  </div>
</div>

<!-- ===== FENÊTRE : GROUPES DE LA ROUTE (la fiche partagée flight_set_v1) ===== -->
<div class="ui-modal" id="ga-modal" hidden role="dialog" aria-modal="true" aria-labelledby="ga-title">
  <div class="ui-backdrop" id="ga-backdrop"></div>
  <div class="ui-panel ui-wide" role="document">
    <button type="button" class="ui-close" id="ga-close" data-i18n-aria-label="modal.close" aria-label="Fermer">&times;</button>
    <h2 class="ui-title" id="ga-title" data-i18n="ga.title">Groupes de la route</h2>
    <p class="rt-file" id="ga-route"></p>
    <p class="rt-note rt-warn" id="ga-warn" hidden></p>
    <div class="rt-list" id="ga-list"></div>
    <div class="ga-new">
      <div class="lbl" data-i18n="ga.new">Ajouter un groupe</div>
      <div class="ga-new-row">
        <input class="in" id="ga-new-name" type="text" maxlength="60" autocomplete="off" autocapitalize="off" spellcheck="false" data-i18n-aria-label="ga.new.name" data-i18n-placeholder="ga.new.ph" aria-label="Nom du nouveau groupe" placeholder="Indicatif">
        <div class="ga-side"><select class="in" id="ga-new-side" data-lbl="hq.side"></select></div>
      </div>
      <p class="rt-note rt-warn" id="ga-new-msg" hidden></p>
    </div>
    <div class="ui-actions">
      <button type="button" class="ui-btn" id="ga-cancel" data-i18n="rt.cancel">Annuler</button>
      <button type="button" class="ui-btn primary" id="ga-go" data-i18n="ga.go">Appliquer</button>
    </div>
  </div>
</div>

__IMPORT_HTML__

<!-- ===== FENÊTRE : LA FICHE D'UN AÉRODROME ===== -->
<div class="rt-modal" id="fiche" hidden role="dialog" aria-modal="true" aria-labelledby="fiche-titre">
  <div class="rt-backdrop" id="fiche-fond"></div>
  <div class="rt-panel" role="document">
    <button type="button" class="rt-close" id="fiche-fermer" data-i18n-aria-label="modal.close" aria-label="Fermer">&times;</button>
    <h2 id="fiche-titre"></h2>
    <p class="fi-type" id="fiche-type"></p>
    <div class="fi-tabs" id="fiche-pages"></div>
    <div class="fi-scene" id="fiche-scene">
      <div class="fi-msg" id="fiche-msg" hidden><b></b><span></span></div>
    </div>
    <div class="fi-foot"><p id="fiche-credit" hidden></p><p id="fiche-aide" hidden></p></div>
  </div>
</div>

<script>
__APP_JS__
</script>
<!-- Fond papier : bibliothèques embarquées inertes (type text/plain) ; elles ne se lisent qu'au premier choix d'un fond papier.
     MapLibre GL JS 6.17.0 (BSD-3-Clause) — Copyright (c) 2023, MapLibre contributors — https://github.com/maplibre/maplibre-gl-js/blob/v6.17.0/LICENSE.txt
     PMTiles 4.5.0 (BSD-3-Clause) — Copyright (c) Protomaps LLC — https://github.com/protomaps/PMTiles/blob/main/LICENSE
     maplibre-gl-leaflet 0.1.4 (ISC) — Copyright (c) 2021 MapLibre contributors, Copyright (c) 2014, Mapbox — https://github.com/maplibre/maplibre-gl-leaflet/blob/main/LICENSE -->
<script type="text/plain" id="lib-maplibre-gl-css">__LIB_MAPLIBRE_GL_CSS__</script>
<script type="text/plain" id="lib-maplibre-gl">__LIB_MAPLIBRE_GL__</script>
<script type="text/plain" id="lib-maplibre-gl-worker">__LIB_MAPLIBRE_GL_WORKER__</script>
<script type="text/plain" id="lib-pmtiles">__LIB_PMTILES__</script>
<script type="text/plain" id="lib-maplibre-gl-leaflet">__LIB_MAPLIBRE_GL_LEAFLET__</script>

</body>
</html>
"""

# ============================================================
# JS
# ============================================================
# Bloc de coordonnées et de branche du Datacard Generator, recopié OCTET POUR OCTET
# (de « const NAV_R_KM » à « /* Nombre lisible d'un champ Cap » exclu), puis sa fonction readNum.
GEO_BLOCK = r"""const NAV_R_KM = 6371.0088;
const NAV_NM_KM = 1.852;

const WGS_A = 6378137;
const WGS_F = 1 / 298.257223563;
const UTM_K0 = 0.9996;
const UTM_N = WGS_F / (2 - WGS_F);
const UTM_A = WGS_A / (1 + UTM_N) * (1 + UTM_N * UTM_N / 4 + Math.pow(UTM_N, 4) / 64);
const UTM_ALPHA = (function (n) {
  const n2 = n * n, n3 = n2 * n, n4 = n3 * n;
  return [
    n / 2 - 2 * n2 / 3 + 5 * n3 / 16 + 41 * n4 / 180,
    13 * n2 / 48 - 3 * n3 / 5 + 557 * n4 / 1440,
    61 * n3 / 240 - 103 * n4 / 140,
    49561 * n4 / 161280
  ];
})(UTM_N);
const UTM_BETA = (function (n) {
  const n2 = n * n, n3 = n2 * n, n4 = n3 * n;
  return [
    n / 2 - 2 * n2 / 3 + 37 * n3 / 96 - n4 / 360,
    n2 / 48 + n3 / 15 - 437 * n4 / 1440,
    17 * n3 / 480 - 37 * n4 / 840,
    4397 * n4 / 161280
  ];
})(UTM_N);
const UTM_DELTA = (function (n) {
  const n2 = n * n, n3 = n2 * n, n4 = n3 * n;
  return [
    2 * n - 2 * n2 / 3 - 2 * n3 + 116 * n4 / 45,
    7 * n2 / 3 - 8 * n3 / 5 - 227 * n4 / 45,
    56 * n3 / 15 - 136 * n4 / 35,
    4279 * n4 / 630
  ];
})(UTM_N);

const MGRS_BANDS = 'CDEFGHJKLMNPQRSTUVWX';
const MGRS_BAND_MIN_N = [1100000, 2000000, 2800000, 3700000, 4600000, 5500000, 6400000, 7300000, 8200000, 9100000,
  0, 800000, 1700000, 2600000, 3500000, 4400000, 5300000, 6200000, 7000000, 7900000];
const MGRS_COLS = 'ABCDEFGHJKLMNPQRSTUVWXYZ';   /* 24 lettres, sans I ni O */
const MGRS_ROWS = 'ABCDEFGHJKLMNPQRSTUV';       /* 20 lettres, sans I ni O */

function utmZoneFor(lat, lon) {
  let z = Math.floor((lon + 180) / 6) + 1;
  if (z < 1) z = 1;
  if (z > 60) z = 60;
  if (lat >= 56 && lat < 64 && lon >= 3 && lon < 12) z = 32;
  if (lat >= 72 && lat < 84) {
    if (lon >= 0 && lon < 9) z = 31;
    else if (lon >= 9 && lon < 21) z = 33;
    else if (lon >= 21 && lon < 33) z = 35;
    else if (lon >= 33 && lon < 42) z = 37;
  }
  return z;
}

/* lat/lon (degrés) → { zone, north, e, n } ; zone imposée facultative */
function llToUtm(lat, lon, zone) {
  const z = zone || utmZoneFor(lat, lon);
  const lon0 = ((z - 1) * 6 - 180 + 3) * Math.PI / 180;
  const phi = lat * Math.PI / 180;
  const dl = lon * Math.PI / 180 - lon0;
  const n = UTM_N, s = Math.sin(phi);
  const q = 2 * Math.sqrt(n) / (1 + n);
  const tt = Math.sinh(Math.atanh(s) - q * Math.atanh(q * s));
  const xi0 = Math.atan2(tt, Math.cos(dl));
  const eta0 = Math.atanh(Math.sin(dl) / Math.sqrt(1 + tt * tt));
  let xi = xi0, eta = eta0;
  for (let j = 1; j <= 4; j++) {
    xi += UTM_ALPHA[j - 1] * Math.sin(2 * j * xi0) * Math.cosh(2 * j * eta0);
    eta += UTM_ALPHA[j - 1] * Math.cos(2 * j * xi0) * Math.sinh(2 * j * eta0);
  }
  const north = lat >= 0;
  return { zone: z, north: north, e: 500000 + UTM_K0 * UTM_A * eta, n: (north ? 0 : 10000000) + UTM_K0 * UTM_A * xi };
}

/* UTM → { lat, lon } */
function utmToLl(zone, north, e, nn) {
  const lon0 = ((zone - 1) * 6 - 180 + 3) * Math.PI / 180;
  const xi = (nn - (north ? 0 : 10000000)) / (UTM_K0 * UTM_A);
  const eta = (e - 500000) / (UTM_K0 * UTM_A);
  let xi1 = xi, eta1 = eta;
  for (let j = 1; j <= 4; j++) {
    xi1 -= UTM_BETA[j - 1] * Math.sin(2 * j * xi) * Math.cosh(2 * j * eta);
    eta1 -= UTM_BETA[j - 1] * Math.cos(2 * j * xi) * Math.sinh(2 * j * eta);
  }
  const chi = Math.asin(Math.sin(xi1) / Math.cosh(eta1));
  let phi = chi;
  for (let j = 1; j <= 4; j++) phi += UTM_DELTA[j - 1] * Math.sin(2 * j * chi);
  const lam = lon0 + Math.atan2(Math.sinh(eta1), Math.cos(xi1));
  return { lat: phi * 180 / Math.PI, lon: lam * 180 / Math.PI };
}

function mgrsBandFor(lat) {
  if (lat < -80 || lat > 84) return '';
  let i = Math.floor((lat + 80) / 8);
  if (i > 19) i = 19;
  return MGRS_BANDS.charAt(i);
}

function mgrsSet(zone) { const s = zone % 6; return s === 0 ? 6 : s; }
function mgrsColOrigin(zone) { return 'AJSAJS'.charAt(mgrsSet(zone) - 1); }
function mgrsRowOrigin(zone) { return 'AFAFAF'.charAt(mgrsSet(zone) - 1); }

/* lat/lon → « 36S VD 47535 77241 » (10 chiffres, troncature au mètre ; 10 µm de tolérance pour les mètres entiers) ;
   '' hors de la zone UTM (80°S – 84°N) */
function toMGRS(lat, lon) {
  const band = mgrsBandFor(lat);
  if (!band) return '';
  const u = llToUtm(lat, lon);
  const e = Math.floor(u.e + 1e-5), nn = Math.floor(u.n + 1e-5);
  const col = MGRS_COLS.charAt((MGRS_COLS.indexOf(mgrsColOrigin(u.zone)) + Math.floor(e / 100000) - 1) % 24);
  const row = MGRS_ROWS.charAt((MGRS_ROWS.indexOf(mgrsRowOrigin(u.zone)) + Math.floor(nn / 100000)) % 20);
  const p5 = v => String(v % 100000).padStart(5, '0');
  return pad2(u.zone) + band + ' ' + col + row + ' ' + p5(e) + ' ' + p5(nn);
}

/* Chaîne MGRS → { lat, lon } (centre de la case, y compris celle de 1 m à 10 chiffres) ou null */
function parseMGRS(s) {
  const m = /^\s*(\d{1,2})\s*([C-HJ-NP-X])\s*([A-HJ-NP-Z])\s*([A-HJ-NP-V])\s*((?:\d\s*)*)$/i.exec(s);
  if (!m) return null;
  const zone = parseInt(m[1], 10);
  if (zone < 1 || zone > 60) return null;
  const band = m[2].toUpperCase(), colL = m[3].toUpperCase(), rowL = m[4].toUpperCase();
  if (band === 'X' && (zone === 32 || zone === 34 || zone === 36)) return null;
  const groups = m[5].trim() ? m[5].trim().split(/\s+/) : [];
  if (groups.length > 2 || (groups.length === 2 && groups[0].length !== groups[1].length)) return null;
  const digits = groups.join('');
  const k = digits.length;
  if (k < 2 || k > 10 || k % 2 !== 0) return null;
  const half = k / 2;
  const cell = Math.pow(10, 5 - half);
  const de = parseInt(digits.slice(0, half), 10) * cell + cell / 2;   /* centre de la case (1 m : demi-mètre) */
  const dn = parseInt(digits.slice(half), 10) * cell + cell / 2;
  const ci = (MGRS_COLS.indexOf(colL) - MGRS_COLS.indexOf(mgrsColOrigin(zone)) + 24) % 24;
  if (ci > 7) return null;                         /* colonne absente de cette zone */
  const e100 = (ci + 1) * 100000;
  const ri = (MGRS_ROWS.indexOf(rowL) - MGRS_ROWS.indexOf(mgrsRowOrigin(zone)) + 20) % 20;
  let n100 = ri * 100000;
  const bi = MGRS_BANDS.indexOf(band);
  while (n100 < MGRS_BAND_MIN_N[bi]) n100 += 2000000;
  const ll = utmToLl(zone, band >= 'N', e100 + de, n100 + dn);
  const south = -80 + bi * 8, north = bi === 19 ? 84 : south + 8;
  if (ll.lat < south - 0.15 || ll.lat > north + 0.15) return null;   /* la case n'est pas dans la bande annoncée */
  return ll;
}

/* Un nombre de lat/lon : degrés [minutes [secondes]] → valeur absolue en degrés, ou null */
function parseDegPart(s, maxDeg) {
  const m = /^\s*(\d+(?:\.\d+)?)\s*°?\s*(?:(\d+(?:\.\d+)?)\s*'?\s*(?:(\d+(?:\.\d+)?)\s*"?)?)?\s*$/.exec(s);
  if (!m) return null;
  const d = parseFloat(m[1]);
  const mi = m[2] != null ? parseFloat(m[2]) : null;
  const se = m[3] != null ? parseFloat(m[3]) : null;
  if (mi != null && m[1].indexOf('.') !== -1) return null;          /* degrés décimaux : ni minutes ni secondes */
  if (se != null && m[2].indexOf('.') !== -1) return null;          /* minutes décimales : pas de secondes */
  if (mi != null && mi >= 60) return null;
  if (se != null && se >= 60) return null;
  const v = d + (mi || 0) / 60 + (se || 0) / 3600;
  if (v > maxDeg) return null;
  return v;
}

/* DMS pointé : « 36.49.30N/34.44.29E », « 36.49.30N 34.44.29E », « N36.49.30/E034.44.29 » (x en majuscules) */
function parseDottedDms(x) {
  const C = '(?:([NSEW])\\s*)?(\\d{1,3})\\.(\\d{2})\\.(\\d{2})(?:\\s*([NSEW]))?';
  const m = new RegExp('^' + C + '(?:\\s*[\\/,;]\\s*|\\s+)' + C + '$').exec(x);
  if (!m) return null;
  const one = (a, b, c, d, e, maxDeg, pos, neg) => {
    if ((a ? 1 : 0) + (e ? 1 : 0) !== 1) return null;
    const h = a || e;
    if (h !== pos && h !== neg) return null;
    const dg = parseInt(b, 10), mi = parseInt(c, 10), se = parseInt(d, 10);
    if (mi >= 60 || se >= 60) return null;
    const v = dg + mi / 60 + se / 3600;
    if (v > maxDeg) return null;
    return h === neg ? -v : v;
  };
  const lat = one(m[1], m[2], m[3], m[4], m[5], 90, 'N', 'S');
  const lon = one(m[6], m[7], m[8], m[9], m[10], 180, 'E', 'W');
  return (lat == null || lon == null) ? null : { lat: lat, lon: lon };
}

function parseLatLon(s) {
  let x = s.toUpperCase().replace(/[′’´‘]/g, "'").replace(/[″”“]/g, '"').replace(/''/g, '"').replace(/[º˚]/g, '°');
  x = x.trim();
  if (!x) return null;
  const dm = parseDottedDms(x);
  if (dm) return dm;
  const letters = [];
  const re = /[NSEW]/g;
  let mm;
  while ((mm = re.exec(x)) !== null) letters.push({ ch: mm[0], i: mm.index });
  if (letters.length === 0) {
    const m = /^([+-]?\d+(?:\.\d+)?)\s*°?\s*[,;\/\s]\s*([+-]?\d+(?:\.\d+)?)\s*°?$/.exec(x);
    if (!m) return null;
    const lat = parseFloat(m[1]), lon = parseFloat(m[2]);
    if (Math.abs(lat) > 90 || Math.abs(lon) > 180) return null;
    return { lat: lat, lon: lon };
  }
  if (letters.length !== 2) return null;
  const a = letters[0], b = letters[1];
  if ('NS'.indexOf(a.ch) === -1 || 'EW'.indexOf(b.ch) === -1) return null;
  let latS, lonS;
  if (a.i === 0 && b.i < x.length - 1) { latS = x.slice(1, b.i); lonS = x.slice(b.i + 1); }          /* N35… E032… */
  else if (a.i > 0 && b.i === x.length - 1) { latS = x.slice(0, a.i); lonS = x.slice(a.i + 1, b.i); } /* 35…N 032…E */
  else return null;
  latS = latS.replace(/^[\s,;\/]+|[\s,;\/]+$/g, '');
  lonS = lonS.replace(/^[\s,;\/]+|[\s,;\/]+$/g, '');
  const la = parseDegPart(latS, 90), lo = parseDegPart(lonS, 180);
  if (la == null || lo == null) return null;
  return { lat: a.ch === 'S' ? -la : la, lon: b.ch === 'W' ? -lo : lo };
}

/* Chaîne saisie → { lat, lon } ou null (MGRS d'abord, puis latitude / longitude) */
function parseCoord(s) {
  if (typeof s !== 'string' || !s.trim()) return null;
  const g = parseMGRS(s);
  if (g) return g;
  return parseLatLon(s);
}

function fmtDms(v, pos, neg, w) {
  const h = v < 0 ? neg : pos;
  const tot = Math.round(Math.abs(v) * 3600);
  const d = Math.floor(tot / 3600), mi = Math.floor((tot % 3600) / 60), se = tot % 60;
  return h + String(d).padStart(w, '0') + '°' + pad2(mi) + "'" + pad2(se) + '"';
}
/* « N35°02'11" E032°25'29" » */
function toDMS(lat, lon) { return fmtDms(lat, 'N', 'S', 2) + ' ' + fmtDms(lon, 'E', 'W', 3); }

/* Cap initial du grand cercle (vrai, 0–360) et distance (km) entre deux points */
function legCalc(a, b) {
  const r = Math.PI / 180;
  const p1 = a.lat * r, p2 = b.lat * r, dl = (b.lon - a.lon) * r;
  const y = Math.sin(dl) * Math.cos(p2);
  const x = Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl);
  const brg = (Math.atan2(y, x) / r + 360) % 360;
  const h = Math.sin((p2 - p1) / 2) * Math.sin((p2 - p1) / 2) + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) * Math.sin(dl / 2);
  const km = 2 * NAV_R_KM * Math.asin(Math.min(1, Math.sqrt(h)));
  return { brg: brg, km: km };
}

function fmtHdg(deg) {
  const n = Math.round(deg) % 360;
  return n === 0 ? '360' : String(n).padStart(3, '0');
}

/* Déclinaison saisie (« 3,5 », « -2.5 », « 3° ») → nombre, ou null si illisible */
function parseDecl(s) {
  if (typeof s !== 'string') return null;
  const m = /^\s*([+-]?\d+(?:[.,]\d+)?)\s*°?\s*$/.exec(s);
  if (!m) return null;
  const v = parseFloat(m[1].replace(',', '.'));
  return (isFinite(v) && Math.abs(v) <= 90) ? v : null;
}

/* Les lignes de la datacard qui comptent : une rangée dont aucun champ n'est rempli n'existe pas pour la navigation. */
const NAV_KEYS = ['name', 'coord', 'course', 'distance', 'altitude', 'tos', 'note'];

/* Point d'arrivée du grand cercle depuis a, au cap initial brg (vrai, °) sur km kilomètres */
function legDest(a, brg, km) {
  const r = Math.PI / 180;
  const d = km / NAV_R_KM, th = brg * r, p1 = a.lat * r, l1 = a.lon * r;
  const p2 = Math.asin(Math.sin(p1) * Math.cos(d) + Math.cos(p1) * Math.sin(d) * Math.cos(th));
  const l2 = l1 + Math.atan2(Math.sin(th) * Math.sin(d) * Math.cos(p1), Math.cos(d) - Math.sin(p1) * Math.sin(p2));
  return { lat: p2 / r, lon: ((l2 / r + 540) % 360) - 180 };
}

/* Point X tel que le cap initial de X vers b vaut brg (vrai) et la distance de X à b vaut km ; null si non convergent */
function legOrigin(b, brg, km) {
  let th = (brg + 180) % 360;
  for (let it = 0; it < 200; it++) {
    const x = legDest(b, th, km);
    const L = legCalc(x, b);
    let e = brg - L.brg;
    e = ((e + 540) % 360) - 180;
    if (Math.abs(e) < 0.00001) return x;
    th = ((th + e) % 360 + 360) % 360;
  }
  return null;
}

"""
READNUM_BLOCK = r"""/* Nombre lisible d'un champ Cap / Distance (virgule ou point décimal), sinon null */
function readNum(s) {
  if (typeof s !== 'string') return null;
  const m = /^\s*(\d+(?:[.,]\d+)?)\s*$/.exec(s);
  return m ? parseFloat(m[1].replace(',', '.')) : null;
}

"""

JS = r"""
'use strict';

/* =====================================================
   ROUTE PLANNER v__APP_VERSION__
   Une route sur une carte (points posés, saisis par coordonnées
   ou par cap et distance), des points de référence, les noms de lieux,
   les villes et les aérodromes DCS, une recherche sur la carte : caps, distances, vitesse sol et minutage,
   MGRS et DMS, envoyés dans la navigation d'une datacard ; les calques
   d'un fichier CombatFlite (.cf), en lecture seule, à part de la route ; le dessin tactile de calques propres
   (cercles, zones, lignes, points, textes). Monofichier ; seules les tuiles de carte viennent du réseau.
   ===================================================== */

const KEY_STATE = 'route_state_v1';
const KEY_SET = 'route_set_v1';
const KEY_THEME = 'theme_v1';
const KEY_LANG = 'lang_v1';
const FORMAT_ID = 'dcs-route-v1';
const SET_FORMAT = 'dcs-route-set-v1';
const PACKAGE_FORMATS = ['dcs-flight-package-v1', 'dcs-flight-package-v2'];     /* la v1 ne reste qu'en lecture */
const THEME_IDS = ['cw-nato', 'cw-soviet', 'modern-nato', 'modern-east', 'cartes-jour', 'cartes-nuit', 'archives-jour', 'archives-nuit'];
const LAYER_IDS = ['dcs', 'flappie', 'topo', 'sat', 'sat-reel', 'grid', 'papier', 'papier-sombre'];
const MAX_POINTS = 30;
const MAX_REFS = 12;
const MAX_ROUTES = 12;
const DCS_MAX_JSON = 20480;     /* la source d'un point venu d'une mission (p.dcs) : 20 Kio de JSON au plus, sinon elle est retirée */
const NM_KM = 1.852;
const FT_M = 0.3048;
const FALLBACK_MS = 5000;      /* délai avant le repli en grille seule */
const LEG_LABEL_MIN_PX = 120;  /* étiquette « cap · distance » : branche d'au moins 120 px */
const INSERT_MIN_PX = 60;      /* « + » d'insertion : branche d'au moins 60 px */
const INSERT_AT = 0.28;        /* position du « + » sur la branche */
const NULL_LEG_KM = 0.001;     /* une branche de moins d'un mètre est nulle : la ligne Position n'a ni cap ni distance à montrer */
const GS_DEFAULT = 220;        /* vitesse sol par défaut d'une route neuve, km/h (0 : champ vide, une branche sans vitesse prend celle qui tient les heures de ses deux points) */
const GS_MAX_IN = 2000;        /* saisie d'une vitesse : entier de 1 à 2 000, dans l'unité affichée */
const LEGBOX_IDS = ['none', 'min', 'full'];
const BOX_MIN_PX = 60;         /* une branche de moins de 60 px à l'écran n'a pas de boîte */
const BOX_ROW_H = 19;          /* hauteur d'une ligne de la boîte */
const BOX_GAP = 16;            /* écart par défaut entre la branche et le bord de la boîte */
const BOX_LIMIT = 20000;       /* garde-fou : une place plus lointaine (en pixels) se lit comme absente */
const BOX_DIMS = { full: { w: 104, roof: 24, rows: 5 }, min: { w: 92, roof: 12, rows: 2 } };
const TICK_DENSE_PX = 7;       /* pixels par minute à partir desquels on trace un trait par minute */
const TICK_NUM_GAP = 24;       /* écart minimal entre deux chiffres, en pixels */
const TICK_NUM_OFF = 20;       /* chiffre à 20 px à gauche du tracé */
const TICK_END_MIN = 0.05;     /* pas de trait à moins de 3 s du point d'arrivée (minutes) */
const TICK_CULL_ABOVE = 300;   /* au-delà de ce nombre de traits sur une branche, seuls ceux de l'écran sont dessinés */
const KEY_LAYERS = 'route_layers_v1';
const LAYERS_FORMAT = 'dcs-layers-v1';
const LAYERS_Z = 390;          /* le pane des calques : au-dessus du fond, de la grille et des villes, sous les aérodromes, la route, les références et les boîtes */
const CF_NAMES_ZOOM = 11;      /* le nom d'un point de calque : à partir du zoom 11 */
const CF_LABELS_ZOOM = 9;      /* le nom d'un sommet nommé (labels d'une zone) : à partir du zoom 9 */
const CF_FILL_K = 0.4;         /* remplissages atténués à 40 % de l'opacité du fichier */
const NM_M = 1852;
const CF_ITEM_TYPES = ['zone', 'circle', 'orbit', 'box', 'point', 'text', 'symbol'];
const CF_ZONE_KINDS = ['lines', 'curve', 'flot', 'corridor'];
const CF_POINT_KINDS = ['target', 'dmpi', 'exit', 'lz', 'other'];     /* la liste du Dessin */
const CF_POINT_KINDS_READ = ['recon', 'mission'];     /* les genres que le modèle lit en plus (calque Battleground) : jamais proposés au Dessin pour un objet neuf */
const CF_LINKS_MAX = 10, CF_TASKS_MAX = 20, CF_AUTHOR_MAX = 80;
const CF_IMAGES_MAX = 10, CF_IMG_TYPES = ['image/png', 'image/jpeg', 'image/webp', 'image/gif'], CF_IMG_PATH = '/api/calques/battleground/images/';     /* les images d'un objet : le contrat de la Ready Room */
const CF_DASHES = ['solid', 'dot', 'dash'];
const CF_COUNT_ORDER = ['zone', 'circle', 'point', 'symbol', 'orbit', 'box', 'text'];

/* ---- Symboles OTAN (APP-6, bibliothèque milsymbol) : le catalogue, le SIDC et les options de dessin (lot rp-v1.11.0) ----
   Un SIDC de 15 caractères : préfixe « S » (« G » pour un code qui commence par « C », un point tactique), le camp, le code du symbole (8 caractères),
   complété de « - » ; l'échelon est le 12e caractère (index 11), pour les seules unités. */
const CF_SIDC_RE = /^[SG][FHNU][A-Z\-]{13}$/;
const SYM = {
  camps: [
    {"v": "F", "fr": "Ami", "en": "Friend", "trait": "#1f4fa8"},
    {"v": "H", "fr": "Ennemi", "en": "Hostile", "trait": "#c8102e"},
    {"v": "N", "fr": "Neutre", "en": "Neutral", "trait": "#2e7d32"},
    {"v": "U", "fr": "Inconnu", "en": "Unknown", "trait": "#a07800"}
  ],
  styles: [
    {"v": "fill", "fr": "Rempli", "en": "Filled"},
    {"v": "line", "fr": "Trait", "en": "Outline"}
  ],
  tailles: [
    {"v": "s", "fr": "P", "en": "S", "px": 26},
    {"v": "m", "fr": "M", "en": "M", "px": 34},
    {"v": "l", "fr": "G", "en": "L", "px": 44}
  ],
  echelons: [
    {"v": "-", "fr": "—", "en": "—", "nom_fr": "", "nom_en": ""},
    {"v": "D", "fr": "Pel", "en": "Plt", "nom_fr": "Peloton", "nom_en": "Platoon"},
    {"v": "E", "fr": "Cie", "en": "Coy", "nom_fr": "Compagnie", "nom_en": "Company"},
    {"v": "F", "fr": "Bn", "en": "Bn", "nom_fr": "Bataillon", "nom_en": "Battalion"},
    {"v": "G", "fr": "Rgt", "en": "Rgt", "nom_fr": "Régiment", "nom_en": "Regiment"},
    {"v": "H", "fr": "Bde", "en": "Bde", "nom_fr": "Brigade", "nom_en": "Brigade"},
    {"v": "I", "fr": "Div", "en": "Div", "nom_fr": "Division", "nom_en": "Division"}
  ],
  categories: [
    { "v": "unit", "fr": "Unités", "en": "Units", "echelon": true, "formation": true, symboles: [
      {"code": "GPUCI---", "fr": "Infanterie", "en": "Infantry"},
      {"code": "GPUCIZ--", "fr": "Inf. méca", "en": "Mech. inf."},
      {"code": "GPUCA---", "fr": "Blindés", "en": "Armour"},
      {"code": "GPUCR---", "fr": "Reco", "en": "Recon"},
      {"code": "GPUCF---", "fr": "Artillerie", "en": "Artillery"},
      {"code": "GPUCD---", "fr": "DCA", "en": "Air defence"},
      {"code": "GPUCVR--", "fr": "Hélicos", "en": "Helicopters"},
      {"code": "GPUCE---", "fr": "Génie", "en": "Engineers"},
      {"code": "GPUSS---", "fr": "Logistique", "en": "Logistics"}
    ] },
    { "v": "equip", "fr": "Équip.", "en": "Equip.", "echelon": false, "formation": false, symboles: [
      {"code": "GPEVATH-", "fr": "Char", "en": "Tank"},
      {"code": "GPEVAI--", "fr": "VCI", "en": "IFV"},
      {"code": "GPEWMS--", "fr": "SAM", "en": "SAM"},
      {"code": "GPEWAH--", "fr": "AAA", "en": "AAA"},
      {"code": "GPESR---", "fr": "Radar", "en": "Radar"}
    ] },
    { "v": "air", "fr": "Aéronefs", "en": "Aircraft", "echelon": false, "formation": false, symboles: [
      {"code": "APMF----", "fr": "Avion", "en": "Aircraft"},
      {"code": "APMFF---", "fr": "Chasseur", "en": "Fighter"},
      {"code": "APMFA---", "fr": "Attaque", "en": "Attack"},
      {"code": "APMFB---", "fr": "Bombardier", "en": "Bomber"},
      {"code": "APMFC---", "fr": "Transport", "en": "Transport"},
      {"code": "APMH----", "fr": "Hélico", "en": "Helicopter"},
      {"code": "APMHA---", "fr": "Hélico att.", "en": "Attack helo"}
    ] },
    { "v": "point", "fr": "Points", "en": "Points", "echelon": false, "formation": false, symboles: [
      {"code": "CPSPR---", "fr": "FARP", "en": "FARP"}
    ] }
  ]
};
function symFind(list, v) { for (let i = 0; i < list.length; i++) if (list[i].v === v) return list[i]; return null; }
function symCode(sidc) { return sidc.slice(2, 10); }
function symCatOf(code) {
  for (let i = 0; i < SYM.categories.length; i++) if (SYM.categories[i].symboles.some(x => x.code === code)) return SYM.categories[i];
  return null;
}
function symIsUnit(sidc) { const c = symCatOf(symCode(sidc)); return c ? c.v === 'unit' : (sidc[0] === 'S' && sidc[2] === 'G' && sidc[4] === 'U'); }
function symLabel(sidc) {
  const code = symCode(sidc);
  for (let i = 0; i < SYM.categories.length; i++) {
    const x = SYM.categories[i].symboles.find(y => y.code === code);
    if (x) return x[CURRENT_LANG];
  }
  return '';
}
function symSidc(side, code, ech) {
  const a = ((code[0] === 'C' ? 'G' : 'S') + side + code + '---------------').slice(0, 15).split('');
  if (ech && ech !== '-') a[11] = ech;
  return a.join('');
}
/* Les options de milsymbol : P, M, G en pixels ; au trait, le cadre sans remplissage à la couleur du camp ; aucun halo */
function symOpts(sidc, style, px, name, formation) {
  const o = { size: px, uniqueDesignation: name };
  if (symIsUnit(sidc)) o.higherFormation = formation;
  o.colorMode = 'Medium';
  o.infoColor = '#1a1a1a';
  if (style === 'line') {
    const c = symFind(SYM.camps, sidc[1]);
    o.fill = false;
    o.strokeWidth = 4;
    o.monoColor = c ? c.trait : '#000000';
  }
  return o;
}
function symPx(size) { const x = symFind(SYM.tailles, size); return x ? x.px : 34; }
@@SYMBOL_SILHOUETTES_BLOCK@@
/* « Affichage » › Symboles › Dessin : une préférence d'affichage (DISP.symSet, 'nato' ou 'sil'), sans effet dans le profil Mission Map */
function symSilOn() { return DISP.symSet === 'sil' && rpSymChoice(); }
/* Une silhouette n'existe que pour un code du catalogue et un camp F, H, N ou U ; tout autre symbole (calque importé, calque du serveur) reste en OTAN */
function symHasSil(sidc) { return /^[FHNU]$/.test(sidc[1]) && !!symCatOf(symCode(sidc)); }
/* Les textes d'une silhouette : le nom (à gauche), la formation (à droite) et l'échelon en toutes lettres (au-dessus), les deux derniers pour les seules unités ; '' : pas d'étiquette */
function symLabels(it) {
  const unit = symIsUnit(it.sidc), ech = unit ? symFind(SYM.echelons, it.sidc[11]) : null;
  return { n: hasText(it.name) ? it.name : '', f: unit && hasText(it.formation) ? it.formation : '', e: ech && ech.v !== '-' ? ech[CURRENT_LANG] : '' };
}
/* Le dessin d'un symbole, pour la carte, la grille du catalogue et les bandes : { svg, w, h (sa taille), ax, ay (son ancre : le point), labels, canvas }.
   En silhouette, l'ancre est le centre de la pastille et les textes sont à part (labels) ; en OTAN, le SVG est celui de milsymbol, textes compris (labels null),
   et canvas(s), quand milsymbol sait dessiner sur un canevas, le rend à l'échelle s. null : un symbole que milsymbol ne sait pas lire */
function symRender(it, px) {
  if (symSilOn() && symHasSil(it.sidc)) {
    const k = SIL.icon(it.sidc, it.style, px);
    return { svg: k.svg, w: k.w, h: k.h, ax: k.w / 2, ay: k.h / 2, labels: symLabels(it), canvas: null };
  }
  let sy;
  try { sy = new ms.Symbol(it.sidc, symOpts(it.sidc, it.style, px, it.name, it.formation)); } catch (e) { return null; }
  const z = sy.getSize(), a = sy.getAnchor();
  return { get svg() { return sy.asSVG(); }, w: z.width, h: z.height, ax: a.x, ay: a.y, labels: null, canvas: typeof sy.asCanvas === 'function' ? s => sy.asCanvas(s) : null };
}
/* Un réglage posé sur un symbole : le SIDC se refait en place (camp : 2e caractère ; symbole : préfixe et caractères 3 à 10 ; échelon : 12e) ;
   d'une unité à un autre genre, l'échelon revient à « - » et la formation se vide ; false si le réglage ne le concerne pas */
function symSet(it, f, v) {
  const a = it.sidc.split('');
  if (f === 'style') { if (v !== 'fill' && v !== 'line') return false; it.style = v; return true; }
  if (f === 'size') { if (!symFind(SYM.tailles, v)) return false; it.size = v; return true; }
  if (f === 'formation') { if (!symIsUnit(it.sidc)) return false; it.formation = v; return true; }
  if (f === 'side') { if (!symFind(SYM.camps, v)) return false; a[1] = v; it.sidc = a.join(''); if (v !== 'H') delete it.threat; return true; }
  if (f === 'echelon') {
    if (!symIsUnit(it.sidc) || !symFind(SYM.echelons, v)) return false;
    a[11] = v;
    it.sidc = a.join('');
    return true;
  }
  if (f === 'sym') {
    const cat = symCatOf(v);
    if (!cat) return false;
    const was = symIsUnit(it.sidc), now = cat.v === 'unit';
    a[0] = v[0] === 'C' ? 'G' : 'S';
    for (let i = 0; i < 8; i++) a[2 + i] = v[i];
    if (!(was && now)) a[11] = '-';
    if (!now) it.formation = '';
    it.sidc = a.join('');
    if (it.threat !== undefined) { const nat = thrNature(it.sidc), sys = THR_BY_ID[it.threat]; if (!nat || (sys && sys.kind !== nat)) delete it.threat; }       /* le système suit la nature du symbole */
    return true;
  }
  return false;
}

/* Théâtres : cadrage (centre, zoom) et clé de la couche Olympus ('' : aucune) */
const THEATRES = [
  { id: 'Caucasus',           c: [43.0, 41.6],     z: 7, dcs: 'alt-caucasus' },
  { id: 'GermanyCW',          c: [51.2, 10.4],     z: 7, dcs: 'alt-GermanyCW' },
  { id: 'Syria',              c: [34.8, 35.8],     z: 7, dcs: 'alt-syria' },
  { id: 'PersianGulf',        c: [26.3, 55.6],     z: 7, dcs: 'alt-persiangulf' },
  { id: 'Normandy',           c: [49.6, 0.0],      z: 7, dcs: 'alt-Normandy' },
  { id: 'TheChannel',         c: [50.9, 1.6],      z: 8, dcs: '' },
  { id: 'Nevada',             c: [36.6, -115.5],   z: 7, dcs: 'alt-nevada' },
  { id: 'MarianaIslands',     c: [14.8, 145.4],    z: 8, dcs: 'alt-marianaislands-modern' },
  { id: 'MarianaIslandsWWII', c: [14.8, 145.4],    z: 8, dcs: 'alt-MarianaIslandsWWII' },
  { id: 'Kola',               c: [68.3, 28.5],     z: 6, dcs: '' },
  { id: 'SinaiMap',           c: [30.4, 33.2],     z: 7, dcs: '' },
  { id: 'Iraq',               c: [34.4, 42.6],     z: 7, dcs: '' },
  { id: 'Afghanistan',        c: [33.4, 66.3],     z: 7, dcs: '' },
  { id: 'Falklands',          c: [-51.7, -59.0],   z: 7, dcs: '' }
];
const THEATRE_IDS = THEATRES.map(x => x.id);

@@PROJECTION_BLOCK@@

/* Aérodromes DCS par théâtre : [ nom, lat, lon, « a » (terrain à piste) ou « h » (hélistation) ] — pydcs, LGPL-3.0 */
@@AIRFIELDS_BLOCK@@
const AF_NO_STANDS = __AF_NO_STANDS__;       /* par théâtre, les noms des aérodromes sans place */

/* Villes DCS par théâtre : [ nom, lat, lon ] — les noms tels qu'ils sont écrits dans les cartes de DCS */
const TOWNS = __TOWNS__;

/* Couches Olympus : [minNativeZoom, maxNativeZoom, minZoom], empilées dans cet ordre (config.json d'Olympus du 24 octobre) */
const DCS_LEVELS = {
  'alt-caucasus':              [[1, 13, 1], [13, 16, 13], [16, 18, 16]],
  'alt-nevada':                [[1, 13, 1], [13, 16, 13], [16, 17, 16]],
  'alt-marianaislands-modern': [[1, 13, 1], [13, 18, 13]],
  'alt-MarianaIslandsWWII':    [[1, 13, 1], [13, 14, 13], [14, 15, 14], [15, 18, 15]],
  'alt-syria':                 [[1, 15, 1], [16, 16, 16], [17, 17, 17]],
  'alt-persiangulf':           [[1, 12, 1], [13, 14, 13], [15, 16, 15], [17, 17, 17]],
  'alt-GermanyCW':             [[1, 11, 1], [13, 13, 11], [15, 15, 13]],
  'alt-Normandy':              [[1, 11, 1], [12, 13, 12], [13, 14, 13], [14, 15, 14], [15, 17, 15]]
};
const DCS_URL = 'https://maps.dcsolympus.com/maps/{key}/{z}/{x}/{y}.png';
@@PUBLIC_HOST_BLOCK@@
/* Nos couches, proposées en plus de « Carte DCS » sur le théâtre qu'elles couvrent : identifiant du fond, théâtre, chemin sous l'adresse
   publique, niveau natif, emprise [[sud, ouest], [nord, est]] (aucune tuile demandée hors de l'emprise). Couche ordinaire : ni miroir ni Olympus. */
const OUR_LAYERS = {
  flappie: { theatre: 'Caucasus', path: 'flappie-caucasus/{z}/{x}/{y}.webp', maxNativeZoom: 12, maxZoom: 18,
             bounds: [[40.6442, 36.2470], [45.6131, 45.4817]] }
};
/* Nos captures de la carte F10 de DCS, par théâtre : « Carte DCS » (alt) et « Sat DCS » (sat) se posent à la place des fonds habituels (miroir, Olympus) ; « Sat réel » (sat-reel) reste l'imagerie d'Esri, partout. Pour chaque capture,
   la couche d'aujourd'hui : chemin sous l'adresse publique, zooms natifs, emprise [[sud, ouest], [nord, est]] (aucune tuile demandée hors de l'emprise). C'est celle que le RP pose avant la lecture du fichier
   tuiles.json de la couche, ou quand ce fichier manque ou n'est pas valide ; le fichier (ownTilesRead) donne ensuite l'édition et les passages. Un autre théâtre s'y ajoute par une ligne. */
const THEATRE_TILES = {
  Syria: {
    alt: { path: 'alt-syria/{z}/{x}/{y}.png',  minNativeZoom: 8, maxNativeZoom: 15, maxZoom: 18, bounds: [[31.00, 32.10], [38.25, 41.15]] },
    sat: { path: 'sat-syria/{z}/{x}/{y}.webp', minNativeZoom: 8, maxNativeZoom: 15, maxZoom: 18, bounds: [[31.00, 32.10], [38.25, 41.15]] }
  },
  GermanyCW: { alt: { path: 'alt-germanycoldwar/{z}/{x}/{y}.png', minNativeZoom: 8, maxNativeZoom: 15, maxZoom: 18, bounds: [[47.5742, 4.6260], [56.3497, 17.5297]] } }
};
/* Couches en plus, par le miroir seul : [minNativeZoom, maxNativeZoom, minZoom]. Chacune se pose à la place de son niveau natif parmi les couches de
   DCS_LEVELS : juste au-dessus de la dernière dont le niveau natif le plus fin (maxNativeZoom) est inférieur ou égal au sien, sous celles qui sont plus
   fines ; une couche plus fine que toutes est donc au-dessus de tout. GermanyCW : le niveau 14 entre la couche 13 et la 15 (là où la 15 manque, le 14
   se voit au lieu du 13 agrandi ; là où elle existe, elle le couvre), le 16 au-dessus de tout. Le miroir de la page hôte porte ces niveaux, qu'Olympus
   ne sert pas : pas de repli sur Olympus pour elles. Celui de la page hôte n'est jamais coupé ; quand la copie publique l'est, elles ne sont pas posées. */
const DCS_EXTRA = {
  'alt-GermanyCW': [[14, 14, 14], [16, 16, 16]]
};
const TOPO_URL = 'https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png';
const SAT_URL = 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}';
const PLACES_URL = 'https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}';

/* ============= i18n FR / EN ============= */
const I18N = {
  fr: {
    'ui.cancel': 'Annuler',
    'f.search': 'Rechercher…',
    'ui.close': 'Fermer',
    'ui.restore': 'Restaurer',
    'ui.restore.refused': 'Restauration impossible : les données ont changé depuis.',
    'ui.split': 'Largeur des zones — glisser ; double-clic : largeur d’origine',
    'ui.foldall': 'Tout replier',
    'ui.unfoldall': 'Tout déplier',
    'ui.more': 'Autres commandes',
    'ui.more.lang': 'Langue',
    'ui.fmt': 'Format',
    'ui.pages': 'Pages',
    'ui.fname': 'Nom du fichier',
    'ui.export': 'Exporter',
    'ui.verb.delete': 'Supprimer',
    'ui.verb.remove': 'Retirer',
    'ui.verb.removeall': 'Tout retirer',
    'app.title': 'Route Planner',
    'app.short': 'R·P',
    'tb.subtitle': 'NAVIGATION',
    'layer.dcs': 'Carte DCS',
    'bm.dcs': 'Carte DCS',
    'bm.topo': 'Topo',
    'bm.sat': 'Sat DCS',
    'bm.sat-reel': 'Sat réel',
    'bm.sat.off': 'Sat DCS — absent de ce théâtre',
    'bm.grid': 'Grille',
    'bm.papier': 'Papier',
    'bm.papierSombre': 'Papier sombre',
    'bm.papier.off': 'Papier — absent de ce théâtre',
    'bm.papier.nogl': 'Papier — ce navigateur n’affiche pas la carte vectorielle',
    'layer.dcsOff': 'Carte DCS — absente de ce théâtre',
    'layer.flappie': 'Carte de navigation (Flappie)',
    'tb.display': 'Affichage',
    'tb.display.tip': 'Fond, unités et ce que montre la carte',
    'dsp.head': 'Afficher sur la carte',
    'tb.units': 'Unités',
    'un.g.dist': 'Distance',
    'un.g.alt': 'Altitude',
    'dsp.g.mission': 'Mission',
    'dsp.g.layers': 'Calques',
    'dsp.g.base': 'Repères',
    'dsp.g.fond': 'Fond',
    'dsp.int': 'Intensité',
    'dsp.int.aria': 'Intensité du fond',
    'dsp.routes': 'Routes',
    'dsp.routes.none': 'Aucune',
    'dsp.routes.active': 'Sélectionnée',
    'dsp.routes.all': 'Toutes',
    'dsp.refs': 'Points de réf.',
    'dsp.draw': 'Dessins',
    'dsp.sym': 'Symboles',
    'dsp.symset': 'Dessin',
    'dsp.symset.nato': 'OTAN',
    'dsp.symset.sil': 'Silhouettes',
    'dsp.cf': 'Calques importés',
    'dsp.pts': '{n} pts',
    'tb.grid': 'Grille MGRS',
    'tb.places': 'Lieux (Esri)',
    'tb.places.tip': 'Noms de lieux (Esri)',
    'tb.airfields': 'Aérodromes',
    'tb.airfields.tip': 'Aérodromes et hélistations DCS',
    'tb.airfields.off': 'Aérodromes — absents de ce théâtre',
    'tb.towns': 'Villes',
    'tb.towns.tip': 'Villes DCS (à partir du zoom 10)',
    'tb.towns.off': 'Villes — absentes de ce théâtre',
    'tb.towns.offChart': 'Villes — déjà écrites sur cette carte',
    'sr.title': 'Rechercher sur la carte',
    'sr.ph': 'Ville, aérodrome, point…',
    'sr.close': 'Fermer',
    'sr.none': 'Aucun résultat',
    'sr.k.wp': 'Point {n}',
    'sr.k.ref': 'Réf. {n}',
    'sr.k.af': 'Aérodrome',
    'sr.k.hp': 'Hélistation',
    'sr.k.town': 'Ville',
    'tb.theatre': 'Théâtre',
    'u.km': 'km',
    'u.nm': 'NM',
    'u.m': 'm',
    'u.ft': 'ft',
    'tb.open': 'Ouvrir…',
    'tb.open.tip': 'Ouvrir un travail de Mission Plan (JSON)',
    'tb.open.mm': 'Ouvrir',
    'tb.open.mm.tip': 'Ouvrir une route, des routes, un paquet de vol (JSON ou ZIP), un fichier du Route Tool ou des calques CombatFlite (.cf)',
    'fx.title': 'Importer',
    'fx.route': 'Importer une route…',
    'fx.route.n': 'Sauvegarde du travail (.json) ou route du Route Tool de DCS (.lua).',
    'fx.multi': 'Importer des routes du briefing, de HQ ou d’un paquet…',
    'fx.multi.n': 'Chaque groupe choisi entre avec sa route.',
    'fx.layers': 'Importer des calques…',
    'fx.layers.n': 'Fichier CombatFlite (.cf) ou sauvegarde du travail (.json) : ils s’ajoutent à ceux de la carte.',
    'pick.routes.title': 'Importer des routes',
    'pick.layers.title': 'Importer des calques',
    'pick.file.work': 'Sauvegarde du travail : {name}',
    'pick.file.set': 'Fichier : {name}',
    'pick.count.routes': '{n} routes',
    'pick.count.layers': '{n} calques',
    'pick.note.routes': 'Les routes cochées s’ajoutent à celles du Route Planner.',
    'pick.note.layers': 'Les calques cochés s’ajoutent à ceux de la carte ; un calque déjà présent est mis à jour.',
    'pick.state.theatre': 'visible sur ce théâtre',
    'pick.state.there': 'déjà présent',
    'pick.pts': '{n} points',
    'pick.pts.1': '{n} point',
    'pick.obj': '{n} objets',
    'pick.obj.1': '{n} objet',
    'pick.src.draw': 'Dessin',
    'pick.src.cf': 'CombatFlite',
    'rej.noRoute': 'Aucune route dans cette sauvegarde.',
    'rej.noLayer': 'Aucun calque dans cette sauvegarde.',
    'toast.routesPicked.1': '{n} route importée ✓',
    'toast.routesPicked.n': '{n} routes importées ✓',
    'toast.layersPicked.1': '{n} calque ajouté ✓',
    'toast.layersPicked.n': '{n} calques ajoutés ✓',
    'work.save.tip': 'Sauvegarder tout le travail de Mission Plan (JSON)',
    'tb.save': 'Sauvegarder',
    'tb.export': 'Exporter',
    'tb.export.tip': 'Exporter l’image pour le briefing, les bandes de carte ou le fichier du Route Tool',
    'ex.bg': 'Image pour le briefing…',
    'ex.bg.h': 'JPEG',
    'ex.band': 'Bandes de carte…',
    'ex.band.h': 'kneeboard · .zip',
    'ex.band.off': 'Il faut au moins deux points.',
    'bnd.title': 'Bandes de carte',
    'bnd.lead': 'Une planche A4 par branche, cap en haut, à l’échelle ; une branche trop longue continue sur la planche suivante.',
    'bnd.scale': 'Échelle',
    'bnd.legs': 'Branches',
    'bnd.all': 'Toutes',
    'bnd.none': 'Aucune',
    'bnd.sheet.1': '{n} planche',
    'bnd.sheet.n': '{n} planches',
    'bnd.total': '{n} · 1 414 × 2 000 px · JPEG',
    'bnd.note': 'Le fond, la grille et les calques sont ceux de la carte. Les noms imprimés dans le fond tournent avec lui.',
    'bnd.kb': 'Vers le kneeboard',
    'bnd.zip': 'Télécharger (.zip)',
    'bnd.busy': 'Planche {k} sur {n}…',
    'bnd.head': 'BRANCHE {i}',
    'bnd.foot': 'cap en haut · nord grille',
    'bnd.north': 'N grille',
    'bnd.page': 'Bande {i} {a}→{b}',
    'toast.bnd.sent.1': '1 planche envoyée au kneeboard de {g}.',
    'toast.bnd.sent.n': '{n} planches envoyées au kneeboard de {g}.',
    'toast.bnd.zip.1': '1 planche téléchargée.',
    'toast.bnd.zip.n': '{n} planches téléchargées.',
    'toast.bnd.part.1': 'Une partie du fond n’a pas pu être lue ({h}) : 1 planche incomplète.',
    'toast.bnd.part.n': 'Une partie du fond n’a pas pu être lue ({h}) : {n} planches incomplètes.',
    'toast.bnd.fail': 'Les bandes n’ont pas pu être faites.',
    'toast.bnd.nogroup': 'Créez d’abord un groupe dans le Flight Configurator.',
    'ex.rt': 'Route Tool…',
    'ex.rt.h': '.lua',
    'tb.clear': 'Effacer',
    'tb.clear.tip': 'Effacer…',
    'clr.title': 'Effacer',
    'clr.one': 'La route sélectionnée',
    'clr.routes': 'Toutes les routes',
    'clr.refs': 'Les points de référence',
    'clr.draw': 'Les dessins',
    'clr.sym': 'Les symboles',
    'clr.layers': 'Les calques importés',
    'clr.routes.1': '{n} route',
    'clr.routes.n': '{n} routes',
    'clr.all': 'Tout effacer',
    'clr.go': 'Effacer la sélection',
    'toast.cleared': 'Effacé : {list}',
    'toast.groupsDetached': '{n} groupe(s) n’ont plus de route.',
    'tb.theme.tip': 'Thème graphique',
    'tb.lang.tip': 'Passer en anglais',
    'theme.cw-nato': 'Cold War OTAN',
    'theme.cw-soviet': 'Cold War soviétique',
    'theme.modern-nato': 'OTAN moderne',
    'theme.modern-east': "Bloc de l’Est moderne",
    'theme.cartes-nuit': "Salle des cartes · nuit",
    'theme.cartes-jour': "Salle des cartes · jour",
    'theme.archives-jour': "Archives · jour",
    'theme.archives-nuit': "Archives · nuit",
    'th.Caucasus': 'Caucase',
    'th.GermanyCW': 'Allemagne (guerre froide)',
    'th.Syria': 'Syrie',
    'th.PersianGulf': 'Golfe Persique',
    'th.Normandy': 'Normandie',
    'th.TheChannel': 'Manche',
    'th.Nevada': 'Nevada',
    'th.MarianaIslands': 'Mariannes',
    'th.MarianaIslandsWWII': 'Mariannes 1944',
    'th.Kola': 'Kola',
    'th.SinaiMap': 'Sinaï',
    'th.Iraq': 'Irak',
    'th.Afghanistan': 'Afghanistan',
    'th.Falklands': 'Atlantique Sud',
    'attr.dcs': 'Carte DCS © <a href="https://github.com/Pax1601/DCSOlympus">DCS Olympus</a>',
    'attr.dcs.ed': 'Carte DCS © <a href="https://www.digitalcombatsimulator.com/">Eagle Dynamics</a>',
    'attr.flappie': 'Carte © <a href="https://digitalcombatsimulator.com/en/files/3305623/">Flappie</a>',
    'attr.topo': 'Données © <a href="https://www.openstreetmap.org/copyright">contributeurs OpenStreetMap</a>, SRTM · style © <a href="https://opentopomap.org">OpenTopoMap</a> (CC-BY-SA)',
    'attr.sat-reel': 'Esri, Maxar, Earthstar Geographics, and the GIS User Community',
    'attr.places': 'Lieux © Esri, HERE, Garmin, OpenStreetMap contributors',
    'attr.relief': 'Relief : DCS World, Eagle Dynamics SA (usage non commercial)',
    'attr.papier': 'Papier {m}',
    'dsp.relief': 'Relief',
    'dsp.relief.tip': 'Relief du terrain, relevé dans DCS',
    'dsp.relief.off': 'Relief — absent de ce théâtre',
    'relief.err.net': '⚠ Relief indisponible : le serveur des tuiles ne répond pas.',
    'relief.err.fmt': '⚠ Relief indisponible : la description reçue du serveur est illisible.',
    'relief.alt': 'Alt. sol',
    'co.title': 'Coordonnées',
    'co.copy': 'Copier',
    'co.copied': 'Copié',
    'co.copyx': 'Copier {k}',
    'co.fail': '⚠ Copie impossible : sélectionnez la valeur et copiez-la à la main.',
    'dsp.threats': 'Menaces',
    'dsp.threats.tip': 'Zones de tir et de détection des symboles ennemis SAM, AAA et Radar qui ont un système',
    'dsp.profile': 'Profil du sol',
    'dsp.profile.tip': 'Le sol sous la route, relevé dans DCS',
    'dsp.profile.off': 'Profil du sol — absent de ce théâtre',
    'prof.title': 'PROFIL DU SOL',
    'prof.empty': 'Tracez au moins deux points.',
    'prof.err': '⚠ Profil indisponible : relief illisible ou absent du réseau.',
    'prof.ground': 'sol',
    'prof.seen': 'vu dès {v} ({n})',
    'prof.leg': '▲ Point le plus haut **{h}** · sécurité **{s}**',
    'prof.fold': 'Replier le profil',
    'prof.unfold': 'Déplier le profil',
    'prof.top': 'Haut du graphique',
    'prof.legend': '▇ vu et à portée de tir des menaces (jusqu\'au plafond) · ▬ route vue (sous l\'axe) · ━ point le plus haut · ╍╍ sécurité',
    'prof.legend.base': '━ point le plus haut · ╍╍ sécurité',
    'dr.f.threat': 'Système',
    'thr.none': 'Aucun',
    'thr.unknown': '{id} (inconnu)',
    'thr.p.fire': 'Tir {v}',
    'thr.p.det': 'détection {v}',
    'thr.p.tail': '{ceil}{floor} · capteur : {sensor}',
    'thr.other': '{n} (autre nature)',
    'thr.ceil': 'plafond {v}',
    'thr.ceil.none': 'plafond non connu',
    'thr.floor': 'plancher {v}',
    'thr.sensor.search': 'radar de veille',
    'thr.sensor.fire-control': 'radar de conduite de tir',
    'thr.sensor.shooter': 'le tireur lui-même',
    'cf.threat': 'Système : {n}',
    'thr.title': 'MENACES',
    'thr.src.relief': 'relief DCS',
    'thr.src.none': 'sans relief : portées seules',
    'thr.src.err': 'relief indisponible : portées seules',
    'thr.h': 'Hauteur vérifiée',
    'thr.h.v': '{v} {u} sol',
    'thr.leg.zone': 'vu à {h} du sol, à portée de tir',
    'thr.leg.fire': 'portée de tir',
    'thr.leg.det': 'détection',
    'thr.leg.route': 'route vue, à son altitude prévue',
    'thr.lower': 'Plus bas',
    'thr.higher': 'Plus haut',
    'thr.set': 'Régler la hauteur',
    'thr.fold': 'Replier',
    'nav.thr': '⚠ Vu par {l}',
    'nav.thr.item': '{n} sur {d}',
    'fallback': 'Fond indisponible : grille seule',
    'fallback.offline': 'hors connexion',
    'fallback.timeout': '{m} sans réponse après {s} s',
    'fallback.error': '{m} injoignable',
    'fallback.back': 'Le fond revient de lui-même dès qu’il répond. Affichage › Fond pour en choisir un autre.',
    'fallback.tip': 'Sous Chrome, depuis un réseau local : autorisez l’accès au réseau local pour cette page.',
    'ar.form': 'Formulaire RP-1',
    'ar.formSub': 'Route',
    'sec.route': 'Route',
    'sec.points': '{n} points',
    'sum.refs.1': '{n} point',
    'sum.refs.n': '{n} points',
    'f.name': 'Nom de la route',
    'th.no': 'N°',
    'th.name': 'Nom',
    'th.alt': 'Alt. ({u})',
    'th.ref': 'Réf.',
    'th.spd.kmh': 'Vit. km/h',
    'tip.gs.default': 'Vitesse par défaut : {v} {u}',
    'tip.gs.none': 'Aucune vitesse par défaut\u202f: une branche sans vitesse prend celle qui tient les heures de ses deux points.',
    'tip.gs.auto': 'Vitesse calculée pour tenir les heures des deux points.',
    'th.spd.kt': 'Vit. kt',
    'spd.none': '—',
    'u.kmh': 'km/h',
    'u.kt': 'kt',
    'f.lbx': 'Boîtes de branche',
    'lbx.none': 'Aucune',
    'lbx.min': 'Minimale',
    'lbx.full': 'Complète',
    'f.gs.def': 'Vitesse par défaut',
    'tm.h': 'Heure',
    'tm.lbl': 'Libellé horaire',
    'tm.lblw': 'Libellé',
    'tl.none': 'facultatif',
    'tip.tl': 'Le rôle du point (IP, TGT…)\u202f; l’heure d’un TGT se lit TOT, et le Datacard Generator la reprend dans ses Horaires.',
    'tl.to': 'Décollage',
    'tl.rtb': 'RTB',
    'tip.tl.to': 'Le premier point de la route\u202f: Décollage, posé d’office.',
    'tip.tl.rtb': 'Le dernier point de la route\u202f: RTB, posé d’office.',
    't.nopt': 'sans heure',
    'lb.true': '°V',
    'lb.mag': '°M',
    'lb.ete': 'ETE',
    'lb.tip': 'Glissez la boîte pour la déplacer',
    'tick.fmt': '{k}\u2032',
    'nav.leg': '↓ {cap}° · {spd} · ETE {ete}',
    'nav.t': 'T {t}',
    'nav.total.v': '{d} · {t}',
    't.lock': 'Verrouiller l\u2019heure',
    't.unlock': 'D\u00e9verrouiller l\u2019heure',
    't.ph': 'hh:mm:ss',
    't.of': 'Heure de {p}',
    'nav.total.arr': '\u00b7 arriv\u00e9e {a}',
    'nav.margin': 'Marge (± %)',
    'nav.margin.n': 'Marge : variation permise des vitesses pour tenir les heures verrouillées.',
    't.amb': 'Heures verrouillées {a} {ha} → {b} {hb} : tenues à {n} ({v}) sur les {k} branches, dans la marge ±{m} %.',
    't.amb.1': 'Heures verrouillées {a} {ha} → {b} {hb} : tenues à {n} ({v}) sur la branche, dans la marge ±{m} %.',
    't.apply': 'Appliquer',
    't.leg': '→ {v} ({n})',
    'f.turns': 'Virages (inclinaison)',
    'trn.none': 'Aucun',
    'trn.help': 'Rayon d\u2019après la vitesse sol de la branche qui arrive et l\u2019inclinaison\u202f; le minutage reste de point à point.',
    'trn.warn.1': '\u26a0 1 virage trop large pour sa branche, cerclé en orange.',
    'trn.warn.n': '\u26a0 {n} virages trop larges pour leur branche, cerclés en orange.',
    'trn.row': '\u21b1 virage de {a}° à droite · rayon {r} · commencer {d} avant {name}',
    'trn.row.l': '\u21b0 virage de {a}° à gauche · rayon {r} · commencer {d} avant {name}',
    'trn.row.bad': '\u26a0 virage de {a}° à droite\u202f: {d} d\u2019anticipation, la branche ne suffit pas',
    'trn.row.bad.l': '\u26a0 virage de {a}° à gauche\u202f: {d} d\u2019anticipation, la branche ne suffit pas',
    'trn.row.u': '\u26a0 demi-tour\u202f: aucun arc dessiné',
    't.red.m': '{p} à {h} intenable : il faudrait {n} ({v}) de {a} à {b}, au-delà de la marge de ±{m} %. Aux vitesses de la route : {r}.',
    't.red.lk': '{p} à {h} intenable : toutes les vitesses de {a} à {b} sont verrouillées. Aux vitesses de la route : {r}.',
    't.red.lt': '{p} à {h} intenable : les branches verrouillées de {a} à {b} prennent déjà {d}. Aux vitesses de la route : {r}.',
    'v.lock': 'Verrouiller la vitesse',
    'v.unlock': 'Déverrouiller la vitesse',
    't.red.0': '{p} \u00e0 {h} intenable\u202f: m\u00eame heure que {a}. Aux vitesses de la route\u202f: {r}.',
    't.red.gap': 'Branche {a} → {b} sans vitesse\u202f: un de ses points n’a pas d’heure. Saisissez une vitesse ou une heure.',
    't.red.gaps': '{n} branches sans vitesse ont un point sans heure. Saisissez une vitesse ou une heure.',
    't.red.v0': '{p} à {h} intenable\u202f: les branches qui ont une vitesse de {a} à {b} prennent déjà {d}.',
    't.red.vx': '{p} à {h} intenable\u202f: il faudrait {v} de {a} à {b}, hors des vitesses possibles.',
    't.red.ord': '{p} à {h} intenable\u202f: heure antérieure à celle de {a}.',
    'exp.red.q': 'Une heure verrouill\u00e9e n\u2019est pas tenue ({p}). Exporter quand m\u00eame\u202f?',
    'exp.red.go': 'Exporter',
    'ref.AGL': 'SOL',
    'ref.MSL': 'MER',
    'refl.AGL': 'sol',
    'refl.MSL': 'mer',
    'help.route': 'Touchez la carte pour ajouter un point, ou « + Point » puis tapez sa position\u202f; glissez un point pour le déplacer, sauf en mode Lire\u202f; le « + » d\'une branche insère un point.',
    'tip.insert': 'Insérer un point',
    'tip.delete': 'Supprimer',
    'tap.wp': 'Point',
    'tap.ref': 'Réf.',
    'tap.read': 'Lire',
    'tap.title': 'Ce que fait un toucher sur la carte',
    'add.coord': 'Coordonnées',
    'add.coord.ph': 'MGRS, DMS, DDM ou décimal',
    'add.hdg': 'Cap (°)',
    'add.dist': 'Distance ({u})',
    'pos.cap': 'Cap',
    'pos.dist': 'Dist.',
    'add.wp': '+ Point',
    'add.ref': '+ Réf.',
    'sec.refs': 'Points de référence',
    'help.refs': 'Choisissez « Réf. » en haut de la carte, puis touchez la carte, ou « + Réf. » puis tapez sa position\u202f; glissez une référence pour la déplacer.',
    'nav.refs': 'POINTS DE RÉFÉRENCE',
    'sec.nav': 'Navigation',
    'f.ref': 'Cap',
    'ref.true': 'Vrai',
    'ref.mag': 'Magnétique',
    'f.decl': 'Déclinaison (°)',
    'f.decl.ph': '+4,5',
    'nav.decl.help': 'en degrés, + vers l\'Est\u202f; lue au CDU de l\'A-10C (POSINFO), au DED du F-16 (MVAR) ou à l\'HSI du F/A-18',
    'nav.decl.warn': 'Déclinaison manquante\u202f: cap vrai affiché',
    'f.diss': 'DISS-15',
    'diss.off': 'Masquer',
    'diss.on': 'Afficher',
    'nav.diss.grid': 'DISS-15 000 · NORD GRILLE · KM-2 {d}°',
    'nav.diss.grid0': 'DISS-15 000 · NORD GRILLE',
    'nav.diss.mag': 'DISS-15 000 · NORD MAGNÉTIQUE {d}°',
    'nav.diss.mag0': 'DISS-15 000 · NORD MAGNÉTIQUE',
    'nav.diss.type': 'DISS-15\u202f: Mi-24P et Mi-8MTV2 seulement',
    'nav.diss.theatre': 'DISS-15\u202f: pas de grille DCS sur ce théâtre',
    'nav.title.true': 'NAVIGATION — CAP VRAI',
    'nav.title.mag': 'NAVIGATION — CAP MAGNÉTIQUE (DÉCL. {d}°)',
    'nav.title.calc': 'NAVIGATION — CAP MAGNÉTIQUE · VAR {a} ({min} à {max}°)',
    'nav.title.calc1': 'NAVIGATION — CAP MAGNÉTIQUE · VAR {a} ({v}°)',
    'nav.title.calc0': 'NAVIGATION — CAP MAGNÉTIQUE · VAR {a}',
    'nav.var': 'VAR {v}°',
    'f.dv': 'Déclinaison',
    'f.dvy': 'Année',
    'dv.calc': 'Calculée',
    'dv.manual': 'Saisie',
    'dv.force': 'Forcer',
    'dv.tag.mission': 'MISSION',
    'dv.tag.forced': 'FORCÉE',
    'dv.tag.typed': 'SAISIE',
    'dv.tag.default': 'PAR DÉFAUT',
    'dv.tag.route': 'PAQUET',
    'dv.tag.routeForced': 'FORCÉE',
    'dv.src.route': 'date reçue avec la route · {date}',
    'dv.src.routeForced': 'la date reçue avec la route ({date}) est ignorée',
    'dv.src.mission': '{file} · {date}',
    'dv.src.forced': 'la mission chargée ({file}) est ignorée',
    'dv.src.typed': 'année tapée, aucune mission de ce théâtre',
    'dv.src.default': '1985, aucune mission de ce théâtre ni année saisie',
    'dv.year.ph': 'défaut',
    'dv.src.model': 'Modèle de DCS ({e}) · par branche, au point de départ',
    'nav.th.no': 'N°',
    'nav.th.pt': 'Point · alt.',
    'nav.th.co': 'MGRS · DMS / cap · distance',
    'nav.total': 'TOTAL',
    'frame.label': 'CADRE D\'EXPORT · {r}',
    'frame.landscape': 'Paysage',
    'frame.portrait': 'Portrait',
    'frame.cancel': 'Annuler',
    'frame.export': 'Exporter',
    'frame.hint': 'Déplacez et zoomez la carte sous le cadre.',
    'cart.unnamed': 'ROUTE SANS NOM',
    'cart.attr': 'Fond :',
    'toast.mapSent': 'Carte envoyée au Briefing Generator.',
    'toast.mapPartial': 'Le fond vient d\'un autre site : il peut manquer dans l\'image.',
    'toast.mapFail': '⚠ L\'image n\'a pas pu être produite.',
    'tb.rt.off': 'Route Tool indisponible pour ce théâtre',
    'err.rt': '⚠ Fichier du Route Tool non reconnu.',
    'modal.close': 'Fermer',
    'rs.list': 'Routes',
    'rs.new': 'Nouvelle route',
    'rs.more': 'Autres actions',
    'rs.max': '12 routes au plus',
    'rs.count': '{a} / {n} routes',
    'rs.dup': 'Dupliquer',
    'rs.del': 'Supprimer',
    'rs.assign': 'Groupes…',
    'rs.groups': 'Groupes',
    'rs.nogroup': 'Aucun groupe',
    'ga.title': 'Groupes de la route',
    'ga.route': '{name} · {pts}',
    'ga.empty': 'Aucun groupe — créez-en un ci-dessous.',
    'ga.noroute': 'sans route',
    'ga.route.of': 'route : {name}',
    'ga.route.imported': 'route : importée',
    'ga.replace': 'remplace {name}',
    'ga.replace.imported': 'remplace la route importée',
    'ga.nocamp': 'sans coalition',
    'ga.unnamed': 'Groupe {n}',
    'ga.new': 'Ajouter un groupe',
    'ga.new.name': 'Nom du nouveau groupe',
    'ga.new.ph': 'Indicatif',
    'ga.side.none': 'Aucun',
    'ga.dup': 'Un groupe porte déjà ce nom dans cette coalition.',
    'ga.go': 'Appliquer',
    'ga.warn.theatre': 'Les groupes sont sur {th}. Pour travailler sur {cur}, supprimez-les au Flight Configurator.',
    'ga.warn.proj': 'Le théâtre {th} n\'a pas de projection : les groupes ne peuvent pas suivre cette route.',
    'rs.unnamed': 'Sans nom',
    'rs.copy': '{name} (copie)',
    'hq.side': 'Coalition',
    'hq.red': 'Rouge',
    'hq.blue': 'Bleue (OTAN)',
    'hq.neutral': 'Neutre',
    'hq.pts': '{n} pts',
    'hq.pts.1': '{n} pt',
    'rej.json': '⚠ Fichier illisible : ce n’est pas du JSON.',
    'rej.zip': '⚠ Archive illisible : pas de package.json à la racine.',
    'rej.format': '⚠ Format « {x} » non pris en charge ici (attendu : {list}).',
    'rej.unknown': 'inconnu',
    'rej.incomplete': '⚠ Fichier « {x} » incomplet : aucune route à points.',
    'fmt.route': 'route',
    'fmt.set': 'jeu de routes',
    'fmt.pkg': 'paquet de vol',
    'fmt.cf': 'CombatFlite',
    'fmt.rt': 'Route Tool',
    'confirm.routeDel.title': 'Supprimer la route « {name} » ?',
    'confirm.routeDel.text': 'Ses points seront supprimés. Cela ne se défait pas.',
    'confirm.routeDel.groups': 'Elle sera retirée des groupes qui la suivent : {list}.',
    'ft.clear.title': 'Tout effacer ?',
    'ft.clear.text': 'Les groupes, les routes de tous les théâtres, les points de référence, dessins, symboles et calques, et toutes les datacards seront effacés du Flight Configurator, du Route Planner et du Datacard Generator. HQ, le Briefing Generator et Recon Station ne changent pas ; vos presets d’emport, le théâtre, les unités et les réglages restent. Cela ne se défait pas.',
    'ft.clear.verb': 'Tout effacer',
    'ft.clear.toast': 'Tout est effacé : Flight Configurator, Route Planner, Datacard Generator.',
    'confirm.theatre': 'Passer au théâtre {th} ? Les {n} routes existantes seront supprimées.',
    'confirm.theatre.1': 'Passer au théâtre {th} ? La route existante sera supprimée.',
    'toast.routesMax': '⚠ 12 routes au plus.',
    'toast.groupsDone': 'Groupes de la route mis à jour ✓',
    'toast.dep.base': 'Base de départ : {a} ({g})',
    'toast.dep.none': 'Plus de base de départ ({g}) : la route part loin d’un aérodrome',
    'toast.groupsOther': 'groupes non rattachés : ils sont sur {th}',
    'open.theatre.set': 'Théâtre de Mission Plan : {0}',
    'toast.routesMade.1': '{n} route créée',
    'toast.routesMade.n': '{n} routes créées',
    'toast.routesSkip.1': '{n} route non reprise : 12 routes au plus',
    'toast.routesSkip.n': '{n} routes non reprises : 12 routes au plus',
    'toast.hqTrunc': '{name} : tronquée à 30 points',
    'toast.dcsKept': 'source DCS non gardée : {n} point(s)',
    'toast.saveFail': '⚠ Enregistrement local impossible (espace plein)',
    'fiche.type.a': 'Aérodrome',
    'fiche.type.h': 'Hélistation',
    'fiche.dir': 'Répertoire · p. {n}',
    'fiche.none.t': 'Pas de fiche',
    'fiche.none.x': 'Ce terrain n’a pas encore de fiche.',
    'fiche.down.t': 'Fiches indisponibles',
    'fiche.down.x': 'Le serveur des fiches ne répond pas. Vérifiez la connexion, puis réessayez.',
    'fiche.page.t': 'Page indisponible',
    'fiche.page.x': 'Cette page de la fiche ne se charge pas.',
    'fiche.load.t': 'Chargement…',
    'fiche.load.x': 'La fiche arrive du serveur.',
    'fiche.aide': 'Pincez pour zoomer · deux touchers pour recadrer',
    'rt.cancel': 'Annuler',
    'rt.open.title': 'Importer une route du Route Tool',
    'rt.open.file': 'Fichier\u202f: {name}',
    'rt.open.theatreNote': 'Le théâtre décide de la conversion des coordonnées.',
    'rt.open.untitled': 'Route sans nom',
    'rt.open.n': '{n} points',
    'rt.open.n1': '{n} point',
    'rt.open.replace': 'La route en cours est remplacée.',
    'rt.open.go': 'Importer la route',
    'rt.exp.title': 'Exporter vers le Route Tool',
    'rt.exp.name': 'Nom de la route dans le Route Tool',
    'rt.exp.help': 'Le Route Tool range toutes les routes d\'une carte dans un seul fichier, {t}.lua, dans Saved Games\\DCS\\Config\\RouteToolPresets. Pour garder vos routes, ouvrez d\'abord ce fichier\u202f: la route y est ajoutée. Sans fichier, un fichier neuf ne contient que cette route.',
    'rt.exp.add': 'Ajouter à mon fichier {t}.lua…',
    'rt.exp.new': 'Créer un fichier neuf',
    'rt.exp.refs': 'Les points de référence ne passent pas au Route Tool.',
    'toast.rtOpened': 'Route importée depuis le Route Tool ✓',
    'toast.dropped': '{n} points écartés (30 au plus)',
    'toast.rtOther': '⚠ Ce fichier est celui de {theatre}\u202f: choisissez {t}.lua.',
    'toast.rtTaken': 'Nom déjà pris\u202f: route enregistrée sous « {name} ».',
    'toast.rtReady': '{t}.lua prêt\u202f: copiez-le dans Saved Games\\DCS\\Config\\RouteToolPresets (il remplace l\'ancien).',
    'toast.max': '⚠ 30 points au plus.',
    'toast.maxRefs': '⚠ 12 points de référence au plus.',
    'toast.refsDropped': '{n} points de référence écartés (12 au plus)',
    'toast.pointAdded': 'Point ajouté\u202f: {name}',
    'toast.refAdded': 'Référence ajoutée\u202f: {name}',
    'lq.title': '{n} au même endroit. Lequel\u202f?',
    'lq.pt': 'Point {n}',
    'lq.ref': 'Référence',
    'err.coord': '⚠ Coordonnées non reconnues. Exemple : {ex}',
    'err.cap': '⚠ Cap de 0 à 360.',
    'err.dist': '⚠ Distance supérieure à 0.',
    'toast.opened': 'Route importée ✓',
    'toast.openedDropped': 'Route importée ✓ · {n} points écartés (30 au plus)',
    'leg.title': 'Routes',
    'leg.active': 'active',
    'leg.fold': 'Replier la légende',
    'leg.open': 'Ouvrir la légende des routes',
    'leg.show': 'Montrer {n} sur la carte',
    'info.credits': 'Sources et crédits',
    'err.cf': '⚠ Fichier CombatFlite non reconnu.',
    'err.cfBrowser': '⚠ Ce navigateur ne sait pas lire les fichiers CombatFlite.',
    'err.layersQuota': '⚠ Calques trop lourds pour le navigateur : ils ne seront pas gardés après rechargement.',
    'cf.import.title': 'Calques CombatFlite',
    'cf.file': 'Fichier : {name} · théâtre {t}',
    'cf.import.note': 'Cochez les calques à afficher. Ils restent en lecture seule.',
    'cf.import.go': 'Afficher',
    'cf.n.zone.1': '{n} zone',
    'cf.n.zone.n': '{n} zones',
    'cf.n.circle.1': '{n} cercle',
    'cf.n.circle.n': '{n} cercles',
    'cf.n.point.1': '{n} point',
    'cf.n.point.n': '{n} points',
    'cf.n.orbit.1': '{n} orbite',
    'cf.n.orbit.n': '{n} orbites',
    'cf.n.box.1': '{n} boîte',
    'cf.n.box.n': '{n} boîtes',
    'cf.n.text.1': '{n} texte',
    'cf.n.text.n': '{n} textes',
    'cf.n.symbol.1': '{n} symbole',
    'cf.n.symbol.n': '{n} symboles',
    'cf.empty': 'vide',
    'toast.cfShown.1': '{n} calque affiché ✓',
    'toast.cfShown.n': '{n} calques affichés ✓',
    'toast.cfTheatre': 'théâtre inconnu ({t}), gardé : {theatre}',
    'sec.layers': 'Calques',
    'layers.count.1': '{n} calque',
    'layers.count.n': '{n} calques',
    'layers.remove': 'Retirer ce calque',
    'layers.removeAll': 'Retirer tous les calques',
    'layers.empty': 'Aucun calque. Importez un fichier CombatFlite, ou créez les vôtres en mode Dessin.',
    'tab.bar.aria': 'Panneau du Route Planner',
    'tab.map': 'Carte',
    'tab.route': 'Route',
    'tab.refs': 'Réf.',
    'tab.layers': 'Calques',
    'tab.nav': 'Nav.',
    'layers.help': 'En mode Lire, touchez un objet pour lire sa fiche. En mode Point ou Réf., une cible touchée devient un point de la route ou une référence. En mode Dessin, vous créez et modifiez vos propres calques.',
    'confirm.layer.title': 'Retirer le calque « {name} » ?',
    'confirm.layer.text': 'Ses éléments seront retirés de la carte. Cela ne se défait pas.',
    'confirm.layers.title': 'Retirer tous les calques ?',
    'confirm.layers.text': 'Tous les calques seront retirés de la carte. Cela ne se défait pas.',
    'cf.k.lines': 'Zone',
    'cf.k.curve': 'Courbe',
    'cf.k.flot': 'FLOT',
    'cf.k.corridor': 'Couloir',
    'cf.nm': '{w} NM',
    'cf.p.target': 'Cible',
    'cf.p.dmpi': 'DMPI',
    'cf.p.exit': 'Point de sortie',
    'cf.p.lz': 'LZ',
    'cf.p.other': 'Point',
    'cf.p.recon': 'Repérage',
    'cf.p.mission': 'Mission',
    'bg.k.route': 'Route · {n} points',
    'bg.k.border': 'Frontière',
    'bg.k.line': 'Ligne',
    'bg.tasks': 'Tâches',
    'bg.slots.1': '{n} appareil',
    'bg.slots.n': '{n} appareils',
    'bg.st.open': 'ouverte',
    'bg.st.closed': 'fermée',
    'bg.photo': 'Photo {n} ↗',
    'bg.img.alt': 'Image {n} sur {total}',
    'bg.img.open': 'Agrandir l’image {n} sur {total}',
    'bg.img.none': 'Image indisponible',
    'bg.img.prev': 'Image précédente',
    'bg.img.next': 'Image suivante',
    'bg.img.fit': 'Taille ajustée',
    'bg.img.zout': 'Zoom arrière',
    'bg.img.zin': 'Zoom avant',
    'bg.by': 'par',
    'bg.ro': 'Lecture seule',
    'bg.ro.at': 'Lecture seule · à jour à {h}',
    'bg.reload': 'Recharger depuis la Ready Room',
    'bg.updated': 'Calque Battleground à jour ✓',
    'bg.err': 'Calque Battleground indisponible\u202f: le dernier reçu reste affiché',
    'dr.bg': 'BG',
    'dr.menu.robg': 'Calque Battleground\u202f: lecture seule',
    'cf.mhz': '{f} MHz',
    'cf.toRef': '→ Point de référence',
    'cf.formation': 'Formation {f}',
    'toast.layersAdded.1': '{n} calque ajouté ✓ (fichier sans route : la route n\'est pas touchée)',
    'toast.layersAdded.n': '{n} calques ajoutés ✓ (fichier sans route : la route n\'est pas touchée)',
    'tap.draw': 'Dessin',
    'tap.ruler': 'Règle',
    'rl.help': 'Touchez la carte : chaque toucher ajoute un segment',
    'rl.stat': 'Règle · {n} seg. · Total {d}',
    'rl.undo': 'Retirer le dernier',
    'rl.clear': 'Effacer',
    'rl.aria': 'Règle de distance',
    'dr.tool.select': 'Choisir',
    'dr.tool.circle': 'Cercle',
    'dr.tool.zone': 'Zone',
    'dr.tool.line': 'Ligne',
    'dr.tool.point': 'Point',
    'dr.tool.text': 'Texte',
    'dr.g.circle': 'Cercle',
    'dr.g.zone': 'Zone',
    'dr.g.line': 'Ligne',
    'dr.g.point': 'Point',
    'dr.g.text': 'Texte',
    'dr.g.orbit': 'Orbite',
    'dr.g.box': 'Boîte',
    'dr.chip': 'Calque',
    'dr.chip.new': 'Nouveau calque',
    'dr.msg.select': 'Touchez un objet du calque pour le modifier.',
    'dr.msg.circle': 'Touchez la carte\u202f: le centre. Le rayon s\'ajuste ensuite à la poignée.',
    'dr.msg.zone': 'Touchez la carte pour poser les sommets.',
    'dr.msg.point': 'Touchez la carte pour poser le point.',
    'dr.msg.text': 'Touchez la carte pour poser le texte.',
    'dr.nv.1': '{n} sommet',
    'dr.nv.n': '{n} sommets',
    'dr.build.add': '— touchez pour en ajouter',
    'dr.build.close': '— touchez le premier pour fermer',
    'dr.free': 'Main levée',
    'dr.msg.free.touch': 'Dessinez du doigt. Deux doigts déplacent la carte.',
    'dr.msg.free.mouse': 'Glissez pour dessiner. La molette zoome.',
    'dr.finish': 'Terminer',
    'dr.undo': 'Retirer le dernier sommet',
    'dr.cancel': 'Abandonner',
    'dr.b.vtx': 'Sommet',
    'dr.b.props': 'Réglages',
    'dr.b.copy': 'Copier',
    'dr.b.del': 'Suppr.',
    'dr.b.ok': 'OK',
    'dr.vtx.n': 'sommet {n}',
    'dr.sheet': '{g} · réglages',
    'dr.f.name': 'Nom',
    'dr.f.unnamed': 'sans nom',
    'dr.f.text': 'Texte',
    'dr.f.color': 'Couleur',
    'dr.f.radius': 'Rayon (NM)',
    'dr.f.alt': 'Alt. max',
    'dr.f.alt.ph': 'FL120',
    'dr.f.line': 'Trait',
    'dr.dash.solid': 'Plein',
    'dr.dash.dash': 'Tirets',
    'dr.dash.dot': 'Pointillés',
    'dr.f.fill': 'Intérieur',
    'dr.f.none': 'Vide',
    'dr.f.filled': 'Plein',
    'dr.f.type': 'Type',
    'dr.f.frame': 'Cadre',
    'dr.f.noBg': 'Sans fond',
    'dr.f.whiteBg': 'Fond blanc',
    'dr.f.close': 'Fermer',
    'dr.p.lz': 'Zone de poser',
    'dr.p.other': 'Autre',
    'dr.new.text': 'TEXTE',
    'dr.new.pt': 'PT {n}',
    'dr.new.layer': 'Tracés',
    'dr.new.layerN': 'Tracés {n}',
    'dr.menu.title': 'Dessiner dans',
    'dr.menu.name': 'Nom du calque',
    'dr.menu.add': '+ Calque',
    'dr.menu.copy': 'Copier pour dessiner',
    'dr.menu.copyName': '{name} (copie)',
    'dr.menu.ro': 'Calque CombatFlite\u202f: lecture seule',
    'dr.cf': 'CF',
    'dr.t.created': 'Calque « {name} » créé',
    'dr.t.zone': '⚠ Une zone a au moins trois sommets.',
    'dr.t.line': '⚠ Une ligne a au moins deux sommets.',
    'dr.t.min': '⚠ Il faut au moins {n} sommets.',
    'dr.confirmDel.title': 'Supprimer « {name} » ?',
    'dr.confirmDel.text': 'Cela ne se défait pas.',
    'dr.tool.orbit': 'Orbite',
    'dr.tool.box': 'Boîte',
    'dr.msg.orbit': 'Touchez l\'entrée de l\'orbite, puis sa sortie.',
    'dr.msg.orbit2': 'Touchez la sortie de l\'orbite.',
    'dr.msg.box': 'Touchez le début de l\'axe de la boîte, puis sa fin.',
    'dr.msg.box2': 'Touchez la fin de l\'axe.',
    'dr.lab.box': '{l} × {w} NM',
    'dr.sheet.draft': '{g} · réglages · à venir',
    'dr.f.width': 'Largeur (NM)',
    'dr.f.length': 'Longueur (NM)',
    'dr.f.turn': 'Virage',
    'dr.turn.r': 'À droite',
    'dr.turn.l': 'À gauche',
    'dr.f.mission': 'Mission',
    'dr.f.mission.ph': 'AAR, CAP, AWACS…',
    'dr.f.frq': 'Fréquence',
    'dr.f.frq.ph': '251.000',
    'dr.f.minAlt': 'Alt. min',
    'dr.f.minAlt.ph': 'FL150',
    'dr.f.maxAlt.ph': 'FL250',
    'dr.f.gridH': 'Grille · lignes',
    'dr.f.gridV': 'Grille · colonnes',
    'dr.f.grid': 'Grille',
    'dr.grid.show': 'Afficher',
    'dr.grid.hide': 'Masquer',
    'dr.f.shape': 'Tracé',
    'dr.shape.lines': 'Droit',
    'dr.shape.curve': 'Courbe',
    'dr.lt.line': 'Ligne',
    'dr.lt.flot': 'FLOT',
    'dr.lt.corridor': 'Couloir',
    'dr.f.enemy': 'Côté ennemi',
    'dr.f.flip': 'Inverser',
    'dr.tool.symbol': 'Symbole',
    'dr.g.symbol': 'Symbole',
    'dr.msg.symbol': 'Touchez la carte pour poser le symbole.',
    'dr.f.side': 'Camp',
    'dr.f.style': 'Style',
    'dr.f.size': 'Taille',
    'dr.f.symbol': 'Symbole',
    'dr.f.echelon': 'Échelon',
    'dr.f.designation': 'Désignation',
    'dr.f.formation': 'Formation',
    'dr.f.sym.ph': 'Sans',
    'dr.d.corr': 'Couloir {w} NM',
    'dr.step.dec': 'Moins',
    'dr.step.inc': 'Plus',
    'map.full': 'Carte sur toute la fenêtre',
    'map.fullOff': 'Revenir au panneau (Échap)',
    'sp.title': 'Glissez pour agrandir ou réduire la carte\u202f; touchez deux fois pour revenir à la taille d\'origine'
  },
  en: {
    'ui.cancel': 'Cancel',
    'f.search': 'Search…',
    'ui.close': 'Close',
    'ui.restore': 'Restore',
    'ui.restore.refused': 'Cannot restore: the data has changed since.',
    'ui.split': 'Pane widths — drag; double-click: original width',
    'ui.foldall': 'Fold all',
    'ui.unfoldall': 'Unfold all',
    'ui.more': 'More commands',
    'ui.more.lang': 'Language',
    'ui.fmt': 'Format',
    'ui.pages': 'Pages',
    'ui.fname': 'File name',
    'ui.export': 'Export',
    'ui.verb.delete': 'Delete',
    'ui.verb.remove': 'Remove',
    'ui.verb.removeall': 'Remove all',
    'app.title': 'Route Planner',
    'app.short': 'R·P',
    'tb.subtitle': 'NAVIGATION',
    'layer.dcs': 'DCS map',
    'bm.dcs': 'DCS map',
    'bm.topo': 'Topo',
    'bm.sat': 'DCS sat',
    'bm.sat-reel': 'Real sat',
    'bm.sat.off': 'DCS sat — not available for this theatre',
    'bm.grid': 'Grid',
    'bm.papier': 'Paper',
    'bm.papierSombre': 'Dark paper',
    'bm.papier.off': 'Paper — not available for this theatre',
    'bm.papier.nogl': 'Paper — this browser cannot draw the vector map',
    'layer.dcsOff': 'DCS map — not available for this theatre',
    'layer.flappie': 'Navigation chart (Flappie)',
    'tb.display': 'Display',
    'tb.display.tip': 'Base map, units and what the map shows',
    'dsp.head': 'Show on the map',
    'tb.units': 'Units',
    'un.g.dist': 'Distance',
    'un.g.alt': 'Altitude',
    'dsp.g.mission': 'Mission',
    'dsp.g.layers': 'Layers',
    'dsp.g.base': 'Overlays',
    'dsp.g.fond': 'Base map',
    'dsp.int': 'Intensity',
    'dsp.int.aria': 'Base map intensity',
    'dsp.routes': 'Routes',
    'dsp.routes.none': 'None',
    'dsp.routes.active': 'Selected',
    'dsp.routes.all': 'All',
    'dsp.refs': 'Ref. points',
    'dsp.draw': 'Drawings',
    'dsp.sym': 'Symbols',
    'dsp.symset': 'Style',
    'dsp.symset.nato': 'NATO',
    'dsp.symset.sil': 'Silhouettes',
    'dsp.cf': 'Imported layers',
    'dsp.pts': '{n} pts',
    'tb.grid': 'MGRS grid',
    'tb.places': 'Places (Esri)',
    'tb.places.tip': 'Place names (Esri)',
    'tb.airfields': 'Airfields',
    'tb.airfields.tip': 'DCS airfields and helipads',
    'tb.airfields.off': 'Airfields — not available for this theatre',
    'tb.towns': 'Towns',
    'tb.towns.tip': 'DCS towns (from zoom 10)',
    'tb.towns.off': 'Towns — not available for this theatre',
    'tb.towns.offChart': 'Towns — already printed on this chart',
    'sr.title': 'Search the map',
    'sr.ph': 'Town, airfield, waypoint…',
    'sr.close': 'Close',
    'sr.none': 'No results',
    'sr.k.wp': 'Waypoint {n}',
    'sr.k.ref': 'Ref. {n}',
    'sr.k.af': 'Airfield',
    'sr.k.hp': 'Helipad',
    'sr.k.town': 'Town',
    'tb.theatre': 'Theatre',
    'u.km': 'km',
    'u.nm': 'NM',
    'u.m': 'm',
    'u.ft': 'ft',
    'tb.open': 'Open…',
    'tb.open.tip': 'Open a Mission Plan work file (JSON)',
    'tb.open.mm': 'Open',
    'tb.open.mm.tip': 'Open a route, routes, a flight package (JSON or ZIP), a Route Tool file or CombatFlite layers (.cf)',
    'fx.title': 'Import',
    'fx.route': 'Import a route…',
    'fx.route.n': 'A work file (.json) or a DCS Route Tool route (.lua).',
    'fx.multi': 'Import routes from the briefing, HQ or a package…',
    'fx.multi.n': 'Each chosen group comes in with its route.',
    'fx.layers': 'Import layers…',
    'fx.layers.n': 'A CombatFlite file (.cf) or a work file (.json): they are added to those of the map.',
    'pick.routes.title': 'Import routes',
    'pick.layers.title': 'Import layers',
    'pick.file.work': 'Work file: {name}',
    'pick.file.set': 'File: {name}',
    'pick.count.routes': '{n} routes',
    'pick.count.layers': '{n} layers',
    'pick.note.routes': 'Checked routes are added to those of the Route Planner.',
    'pick.note.layers': 'Checked layers are added to those of the map; a layer already there is updated.',
    'pick.state.theatre': 'shown on that theatre',
    'pick.state.there': 'already there',
    'pick.pts': '{n} points',
    'pick.pts.1': '{n} point',
    'pick.obj': '{n} objects',
    'pick.obj.1': '{n} object',
    'pick.src.draw': 'Drawing',
    'pick.src.cf': 'CombatFlite',
    'rej.noRoute': 'No route in this work file.',
    'rej.noLayer': 'No layer in this work file.',
    'toast.routesPicked.1': '{n} route imported ✓',
    'toast.routesPicked.n': '{n} routes imported ✓',
    'toast.layersPicked.1': '{n} layer added ✓',
    'toast.layersPicked.n': '{n} layers added ✓',
    'work.save.tip': 'Save all the Mission Plan work (JSON)',
    'tb.save': 'Save',
    'tb.export': 'Export',
    'tb.export.tip': 'Export the image for the briefing, the map strips or the Route Tool file',
    'ex.bg': 'Image for the briefing…',
    'ex.bg.h': 'JPEG',
    'ex.band': 'Map strips…',
    'ex.band.h': 'kneeboard · .zip',
    'ex.band.off': 'At least two points are needed.',
    'bnd.title': 'Map strips',
    'bnd.lead': 'One A4 sheet per leg, track up, to scale; a leg too long continues on the next sheet.',
    'bnd.scale': 'Scale',
    'bnd.legs': 'Legs',
    'bnd.all': 'All',
    'bnd.none': 'None',
    'bnd.sheet.1': '{n} sheet',
    'bnd.sheet.n': '{n} sheets',
    'bnd.total': '{n} · 1,414 × 2,000 px · JPEG',
    'bnd.note': 'The base map, grid and layers are those of the map. Names printed in the base map turn with it.',
    'bnd.kb': 'To the kneeboard',
    'bnd.zip': 'Download (.zip)',
    'bnd.busy': 'Sheet {k} of {n}…',
    'bnd.head': 'LEG {i}',
    'bnd.foot': 'track up · grid north',
    'bnd.north': 'Grid N',
    'bnd.page': 'Strip {i} {a}→{b}',
    'toast.bnd.sent.1': '1 sheet sent to the kneeboard of {g}.',
    'toast.bnd.sent.n': '{n} sheets sent to the kneeboard of {g}.',
    'toast.bnd.zip.1': '1 sheet downloaded.',
    'toast.bnd.zip.n': '{n} sheets downloaded.',
    'toast.bnd.part.1': 'Part of the base map could not be read ({h}): 1 incomplete sheet.',
    'toast.bnd.part.n': 'Part of the base map could not be read ({h}): {n} incomplete sheets.',
    'toast.bnd.fail': 'The map strips could not be made.',
    'toast.bnd.nogroup': 'Create a group in the Flight Configurator first.',
    'ex.rt': 'Route Tool…',
    'ex.rt.h': '.lua',
    'tb.clear': 'Clear',
    'tb.clear.tip': 'Clear…',
    'clr.title': 'Clear',
    'clr.one': 'The selected route',
    'clr.routes': 'All routes',
    'clr.refs': 'Reference points',
    'clr.draw': 'Drawings',
    'clr.sym': 'Symbols',
    'clr.layers': 'Imported layers',
    'clr.routes.1': '{n} route',
    'clr.routes.n': '{n} routes',
    'clr.all': 'Clear everything',
    'clr.go': 'Clear selected',
    'toast.cleared': 'Cleared: {list}',
    'toast.groupsDetached': '{n} group(s) no longer have a route.',
    'tb.theme.tip': 'Graphic theme',
    'tb.lang.tip': 'Switch to French',
    'theme.cw-nato': 'Cold War NATO',
    'theme.cw-soviet': 'Cold War Soviet',
    'theme.modern-nato': 'Modern NATO',
    'theme.modern-east': 'Modern Eastern Bloc',
    'theme.cartes-nuit': 'Chart room · night',
    'theme.cartes-jour': 'Chart room · day',
    'theme.archives-jour': 'Archives · day',
    'theme.archives-nuit': 'Archives · night',
    'th.Caucasus': 'Caucasus',
    'th.GermanyCW': 'Cold War Germany',
    'th.Syria': 'Syria',
    'th.PersianGulf': 'Persian Gulf',
    'th.Normandy': 'Normandy',
    'th.TheChannel': 'The Channel',
    'th.Nevada': 'Nevada',
    'th.MarianaIslands': 'Mariana Islands',
    'th.MarianaIslandsWWII': 'Mariana Islands WWII',
    'th.Kola': 'Kola',
    'th.SinaiMap': 'Sinai',
    'th.Iraq': 'Iraq',
    'th.Afghanistan': 'Afghanistan',
    'th.Falklands': 'South Atlantic',
    'attr.dcs': 'DCS map © <a href="https://github.com/Pax1601/DCSOlympus">DCS Olympus</a>',
    'attr.dcs.ed': 'DCS map © <a href="https://www.digitalcombatsimulator.com/">Eagle Dynamics</a>',
    'attr.flappie': 'Map © <a href="https://digitalcombatsimulator.com/en/files/3305623/">Flappie</a>',
    'attr.topo': 'Map data © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>, SRTM · style © <a href="https://opentopomap.org">OpenTopoMap</a> (CC-BY-SA)',
    'attr.sat-reel': 'Esri, Maxar, Earthstar Geographics, and the GIS User Community',
    'attr.places': 'Places © Esri, HERE, Garmin, OpenStreetMap contributors',
    'attr.relief': 'Relief: DCS World, Eagle Dynamics SA (non-commercial use)',
    'attr.papier': 'Paper {m}',
    'dsp.relief': 'Relief',
    'dsp.relief.tip': 'Terrain relief, read in DCS',
    'dsp.relief.off': 'Relief — not available for this theatre',
    'relief.err.net': '⚠ Relief unavailable: the tile server does not answer.',
    'relief.err.fmt': '⚠ Relief unavailable: the description received from the server cannot be read.',
    'relief.alt': 'Ground',
    'co.title': 'Coordinates',
    'co.copy': 'Copy',
    'co.copied': 'Copied',
    'co.copyx': 'Copy {k}',
    'co.fail': '⚠ Copy failed: select the value and copy it by hand.',
    'dsp.threats': 'Threats',
    'dsp.threats.tip': 'Firing and detection zones of hostile SAM, AAA and Radar symbols that have a system',
    'dsp.profile': 'Ground profile',
    'dsp.profile.tip': 'The ground under the route, read in DCS',
    'dsp.profile.off': 'Ground profile — not available for this theatre',
    'prof.title': 'GROUND PROFILE',
    'prof.empty': 'Draw at least two waypoints.',
    'prof.err': '⚠ Profile unavailable: relief unreadable or not reachable.',
    'prof.ground': 'ground',
    'prof.seen': 'seen from {v} ({n})',
    'prof.leg': '▲ Highest point **{h}** · safety **{s}**',
    'prof.fold': 'Fold the profile',
    'prof.unfold': 'Unfold the profile',
    'prof.top': 'Top of the graph',
    'prof.legend': '▇ seen and within firing range of threats (up to ceiling) · ▬ route seen (below the axis) · ━ highest point · ╍╍ safety',
    'prof.legend.base': '━ highest point · ╍╍ safety',
    'dr.f.threat': 'System',
    'thr.none': 'None',
    'thr.unknown': '{id} (unknown)',
    'thr.p.fire': 'Fire {v}',
    'thr.p.det': 'detection {v}',
    'thr.p.tail': '{ceil}{floor} · sensor: {sensor}',
    'thr.other': '{n} (other kind)',
    'thr.ceil': 'ceiling {v}',
    'thr.ceil.none': 'ceiling not known',
    'thr.floor': 'floor {v}',
    'thr.sensor.search': 'search radar',
    'thr.sensor.fire-control': 'fire-control radar',
    'thr.sensor.shooter': 'the launcher itself',
    'cf.threat': 'System: {n}',
    'thr.title': 'THREATS',
    'thr.src.relief': 'DCS relief',
    'thr.src.none': 'no relief: ranges only',
    'thr.src.err': 'relief unavailable: ranges only',
    'thr.h': 'Checked height',
    'thr.h.v': '{v} {u} AGL',
    'thr.leg.zone': 'seen at {h} above ground, within firing range',
    'thr.leg.fire': 'firing range',
    'thr.leg.det': 'detection',
    'thr.leg.route': 'route seen, at its planned altitude',
    'thr.lower': 'Lower',
    'thr.higher': 'Higher',
    'thr.set': 'Set the height',
    'thr.fold': 'Fold',
    'nav.thr': '⚠ Seen by {l}',
    'nav.thr.item': '{n} over {d}',
    'fallback': 'Base map unavailable: grid only',
    'fallback.offline': 'offline',
    'fallback.timeout': '{m}: no answer after {s} s',
    'fallback.error': '{m} unreachable',
    'fallback.back': 'The base map comes back by itself as soon as it answers. Display › Base map to pick another.',
    'fallback.tip': 'In Chrome, on a local network: allow local network access for this page.',
    'ar.form': 'Form RP-1',
    'ar.formSub': 'Route',
    'sec.route': 'Route',
    'sec.points': '{n} waypoints',
    'sum.refs.1': '{n} point',
    'sum.refs.n': '{n} points',
    'f.name': 'Route name',
    'th.no': 'No.',
    'th.name': 'Name',
    'th.alt': 'Alt. ({u})',
    'th.ref': 'Ref.',
    'th.spd.kmh': 'Spd km/h',
    'tip.gs.default': 'Default speed: {v} {u}',
    'tip.gs.none': 'No default speed: a leg without a speed takes the one that meets the times at both its ends.',
    'tip.gs.auto': 'Speed computed to meet the times at both ends.',
    'th.spd.kt': 'Spd kt',
    'spd.none': '—',
    'u.kmh': 'km/h',
    'u.kt': 'kt',
    'f.lbx': 'Leg boxes',
    'lbx.none': 'None',
    'lbx.min': 'Minimal',
    'lbx.full': 'Full',
    'f.gs.def': 'Default speed',
    'tm.h': 'Time',
    'tm.lbl': 'Time label',
    'tm.lblw': 'Label',
    'tl.none': 'optional',
    'tip.tl': 'The waypoint’s role (IP, TGT…); a TGT’s time reads TOT, and the Datacard Generator picks it up in its Times.',
    'tl.to': 'Take-off',
    'tl.rtb': 'RTB',
    'tip.tl.to': 'The route’s first waypoint: Take-off, set automatically.',
    'tip.tl.rtb': 'The route’s last waypoint: RTB, set automatically.',
    't.nopt': 'no time',
    'lb.true': '°T',
    'lb.mag': '°M',
    'lb.ete': 'ETE',
    'lb.tip': 'Drag the box to move it',
    'tick.fmt': '{k}\u2032',
    'nav.leg': '↓ {cap}° · {spd} · ETE {ete}',
    'nav.t': 'T {t}',
    'nav.total.v': '{d} · {t}',
    't.lock': 'Lock time',
    't.unlock': 'Unlock time',
    't.ph': 'hh:mm:ss',
    't.of': 'Time of {p}',
    'nav.total.arr': '\u00b7 arrival {a}',
    'nav.margin': 'Margin (± %)',
    'nav.margin.n': 'Margin: allowed change of speeds to meet locked times.',
    't.amb': 'Locked times {a} {ha} → {b} {hb}: met at {n} ({v}) on the {k} legs, within the ±{m}% margin.',
    't.amb.1': 'Locked times {a} {ha} → {b} {hb}: met at {n} ({v}) on the leg, within the ±{m}% margin.',
    't.apply': 'Apply',
    't.leg': '→ {v} ({n})',
    'f.turns': 'Turns (bank)',
    'trn.none': 'None',
    'trn.help': 'Radius from the incoming leg\u2019s ground speed and the bank angle; timings stay point to point.',
    'trn.warn.1': '\u26a0 1 turn too wide for the leg, circled in orange.',
    'trn.warn.n': '\u26a0 {n} turns too wide for their legs, circled in orange.',
    'trn.row': '\u21b1 {a}° right turn · radius {r} · start {d} before {name}',
    'trn.row.l': '\u21b0 {a}° left turn · radius {r} · start {d} before {name}',
    'trn.row.bad': '\u26a0 {a}° right turn: needs {d} lead, the leg is too short',
    'trn.row.bad.l': '\u26a0 {a}° left turn: needs {d} lead, the leg is too short',
    'trn.row.u': '\u26a0 U-turn: no arc drawn',
    't.red.m': '{p} at {h} cannot be met: it would take {n} ({v}) from {a} to {b}, beyond the ±{m}% margin. At the route’s speeds: {r}.',
    't.red.lk': '{p} at {h} cannot be met: every speed from {a} to {b} is locked. At the route’s speeds: {r}.',
    't.red.lt': '{p} at {h} cannot be met: the locked legs from {a} to {b} already take {d}. At the route’s speeds: {r}.',
    'v.lock': 'Lock speed',
    'v.unlock': 'Unlock speed',
    't.red.0': '{p} at {h} cannot be met: same time as {a}. At the route\u2019s speeds: {r}.',
    't.red.gap': 'Leg {a} → {b} has no speed: one of its waypoints has no time. Enter a speed or a time.',
    't.red.gaps': '{n} legs without a speed have a waypoint with no time. Enter a speed or a time.',
    't.red.v0': '{p} at {h} cannot be met: the legs with a speed from {a} to {b} already take {d}.',
    't.red.vx': '{p} at {h} cannot be met: it would take {v} from {a} to {b}, outside possible speeds.',
    't.red.ord': '{p} at {h} cannot be met: earlier than the time at {a}.',
    'exp.red.q': 'A locked time is not met ({p}). Export anyway?',
    'exp.red.go': 'Export',
    'ref.AGL': 'AGL',
    'ref.MSL': 'MSL',
    'refl.AGL': 'AGL',
    'refl.MSL': 'MSL',
    'help.route': 'Tap the map to add a waypoint, or “+ Waypoint” then type its position; drag a waypoint to move it, except in Read mode; a leg\'s “+” inserts a waypoint.',
    'tip.insert': 'Insert a waypoint',
    'tip.delete': 'Delete',
    'tap.wp': 'Waypoint',
    'tap.ref': 'Ref.',
    'tap.read': 'Read',
    'tap.title': 'What a tap on the map does',
    'add.coord': 'Coordinates',
    'add.coord.ph': 'MGRS, DMS, DDM or decimal',
    'add.hdg': 'Heading (°)',
    'add.dist': 'Distance ({u})',
    'pos.cap': 'Hdg',
    'pos.dist': 'Dist.',
    'add.wp': '+ Waypoint',
    'add.ref': '+ Ref.',
    'sec.refs': 'Reference points',
    'help.refs': 'Choose “Ref.” at the top of the map, then tap the map, or “+ Ref.” then type its position; drag a reference to move it.',
    'nav.refs': 'REFERENCE POINTS',
    'sec.nav': 'Navigation',
    'f.ref': 'Heading',
    'ref.true': 'True',
    'ref.mag': 'Magnetic',
    'f.decl': 'Variation (°)',
    'f.decl.ph': '+4.5',
    'nav.decl.help': 'in degrees, + East; read on the A-10C CDU (POSINFO), the F-16 DED (MVAR) or the F/A-18 HSI',
    'nav.decl.warn': 'Variation missing: true heading shown',
    'f.diss': 'DISS-15',
    'diss.off': 'Hide',
    'diss.on': 'Show',
    'nav.diss.grid': 'DISS-15 000 · GRID NORTH · KM-2 {d}°',
    'nav.diss.grid0': 'DISS-15 000 · GRID NORTH',
    'nav.diss.mag': 'DISS-15 000 · MAGNETIC NORTH {d}°',
    'nav.diss.mag0': 'DISS-15 000 · MAGNETIC NORTH',
    'nav.diss.type': 'DISS-15: Mi-24P and Mi-8MTV2 only',
    'nav.diss.theatre': 'DISS-15: no DCS grid on this theatre',
    'nav.title.true': 'NAVIGATION — TRUE HEADING',
    'nav.title.mag': 'NAVIGATION — MAGNETIC HEADING (VAR {d}°)',
    'nav.title.calc': 'NAVIGATION — MAGNETIC HEADING · VAR {a} ({min} to {max}°)',
    'nav.title.calc1': 'NAVIGATION — MAGNETIC HEADING · VAR {a} ({v}°)',
    'nav.title.calc0': 'NAVIGATION — MAGNETIC HEADING · VAR {a}',
    'nav.var': 'VAR {v}°',
    'f.dv': 'Variation',
    'f.dvy': 'Year',
    'dv.calc': 'Computed',
    'dv.manual': 'Entered',
    'dv.force': 'Override',
    'dv.tag.mission': 'MISSION',
    'dv.tag.forced': 'OVERRIDDEN',
    'dv.tag.typed': 'ENTERED',
    'dv.tag.default': 'DEFAULT',
    'dv.tag.route': 'PACKAGE',
    'dv.tag.routeForced': 'OVERRIDDEN',
    'dv.src.route': 'date received with the route · {date}',
    'dv.src.routeForced': 'the date received with the route ({date}) is ignored',
    'dv.src.mission': '{file} · {date}',
    'dv.src.forced': 'the loaded mission ({file}) is ignored',
    'dv.src.typed': 'typed year, no mission for this theatre',
    'dv.src.default': '1985, no mission for this theatre nor typed year',
    'dv.year.ph': 'default',
    'dv.src.model': 'DCS model ({e}) · per leg, at its start point',
    'nav.th.no': 'No.',
    'nav.th.pt': 'Waypoint · alt.',
    'nav.th.co': 'MGRS · DMS / heading · distance',
    'nav.total': 'TOTAL',
    'frame.label': 'EXPORT FRAME · {r}',
    'frame.landscape': 'Landscape',
    'frame.portrait': 'Portrait',
    'frame.cancel': 'Cancel',
    'frame.export': 'Export',
    'frame.hint': 'Pan and zoom the map under the frame.',
    'cart.unnamed': 'UNNAMED ROUTE',
    'cart.attr': 'Background:',
    'toast.mapSent': 'Map sent to the Briefing Generator.',
    'toast.mapPartial': 'The background comes from another site: it may be missing from the image.',
    'toast.mapFail': '⚠ The image could not be produced.',
    'tb.rt.off': 'Route Tool not available for this theatre',
    'err.rt': '⚠ Unrecognised Route Tool file.',
    'modal.close': 'Close',
    'rs.list': 'Routes',
    'rs.new': 'New route',
    'rs.more': 'More actions',
    'rs.max': '12 routes at most',
    'rs.count': '{a} / {n} routes',
    'rs.dup': 'Duplicate',
    'rs.del': 'Delete',
    'rs.assign': 'Groups…',
    'rs.groups': 'Groups',
    'rs.nogroup': 'No group',
    'ga.title': 'Route groups',
    'ga.route': '{name} · {pts}',
    'ga.empty': 'No group — create one below.',
    'ga.noroute': 'no route',
    'ga.route.of': 'route: {name}',
    'ga.route.imported': 'route: imported',
    'ga.replace': 'replaces {name}',
    'ga.replace.imported': 'replaces the imported route',
    'ga.nocamp': 'no coalition',
    'ga.unnamed': 'Group {n}',
    'ga.new': 'Add a group',
    'ga.new.name': 'Name of the new group',
    'ga.new.ph': 'Callsign',
    'ga.side.none': 'None',
    'ga.dup': 'A group with this name already exists in this coalition.',
    'ga.go': 'Apply',
    'ga.warn.theatre': 'The groups are on {th}. To work on {cur}, delete them in the Flight Configurator.',
    'ga.warn.proj': 'The {th} theatre has no projection: groups cannot follow this route.',
    'rs.unnamed': 'Unnamed',
    'rs.copy': '{name} (copy)',
    'hq.side': 'Coalition',
    'hq.red': 'Red',
    'hq.blue': 'Blue (NATO)',
    'hq.neutral': 'Neutral',
    'hq.pts': '{n} pts',
    'hq.pts.1': '{n} pt',
    'rej.json': '⚠ Unreadable file: this is not JSON.',
    'rej.zip': '⚠ Unreadable archive: no package.json at the root.',
    'rej.format': '⚠ Format “{x}” is not supported here (expected: {list}).',
    'rej.unknown': 'unknown',
    'rej.incomplete': '⚠ Incomplete "{x}" file: no route with points.',
    'fmt.route': 'route',
    'fmt.set': 'route set',
    'fmt.pkg': 'flight package',
    'fmt.cf': 'CombatFlite',
    'fmt.rt': 'Route Tool',
    'confirm.routeDel.title': 'Delete the route "{name}"?',
    'confirm.routeDel.text': 'Its waypoints will be deleted. This cannot be undone.',
    'confirm.routeDel.groups': 'It will be removed from the groups that follow it: {list}.',
    'ft.clear.title': 'Clear everything?',
    'ft.clear.text': 'The groups, the routes of every theatre, the reference points, drawings, symbols and layers, and all the datacards will be cleared from the Flight Configurator, the Route Planner and the Datacard Generator. HQ, the Briefing Generator and Recon Station do not change; your loadout presets, the theatre, the units and the settings stay. This cannot be undone.',
    'ft.clear.verb': 'Clear everything',
    'ft.clear.toast': 'Everything cleared: Flight Configurator, Route Planner, Datacard Generator.',
    'confirm.theatre': 'Switch to the {th} theatre? The {n} existing routes will be deleted.',
    'confirm.theatre.1': 'Switch to the {th} theatre? The existing route will be deleted.',
    'toast.routesMax': '⚠ At most 12 routes.',
    'toast.groupsDone': 'Route groups updated ✓',
    'toast.dep.base': 'Departure base: {a} ({g})',
    'toast.dep.none': 'No departure base ({g}): the route starts far from an airfield',
    'toast.groupsOther': 'groups not attached: they are on {th}',
    'open.theatre.set': 'Mission Plan theatre: {0}',
    'toast.routesMade.1': '{n} route created',
    'toast.routesMade.n': '{n} routes created',
    'toast.routesSkip.1': '{n} route not taken: 12 routes at most',
    'toast.routesSkip.n': '{n} routes not taken: 12 routes at most',
    'toast.hqTrunc': '{name}: cut to 30 points',
    'toast.dcsKept': 'DCS source not kept: {n} point(s)',
    'toast.saveFail': '⚠ Cannot save locally (storage full)',
    'fiche.type.a': 'Airfield',
    'fiche.type.h': 'Heliport',
    'fiche.dir': 'Directory · p. {n}',
    'fiche.none.t': 'No sheet',
    'fiche.none.x': 'This airfield has no sheet yet.',
    'fiche.down.t': 'Sheets unavailable',
    'fiche.down.x': 'The sheet server does not answer. Check the connection, then try again.',
    'fiche.page.t': 'Page unavailable',
    'fiche.page.x': 'This page of the sheet does not load.',
    'fiche.load.t': 'Loading…',
    'fiche.load.x': 'The sheet is on its way from the server.',
    'fiche.aide': 'Pinch to zoom · double-tap to reframe',
    'rt.cancel': 'Cancel',
    'rt.open.title': 'Import a Route Tool route',
    'rt.open.file': 'File: {name}',
    'rt.open.theatreNote': 'The theatre sets how coordinates are converted.',
    'rt.open.untitled': 'Untitled route',
    'rt.open.n': '{n} waypoints',
    'rt.open.n1': '{n} waypoint',
    'rt.open.replace': 'The current route is replaced.',
    'rt.open.go': 'Import route',
    'rt.exp.title': 'Export to the Route Tool',
    'rt.exp.name': 'Route name in the Route Tool',
    'rt.exp.help': 'The Route Tool keeps all routes of a map in one file, {t}.lua, in Saved Games\\DCS\\Config\\RouteToolPresets. To keep your routes, open that file first: the route is added to it. Without it, a new file holds only this route.',
    'rt.exp.add': 'Add to my {t}.lua file…',
    'rt.exp.new': 'Create a new file',
    'rt.exp.refs': 'Reference points are not exported to the Route Tool.',
    'toast.rtOpened': 'Route imported from the Route Tool ✓',
    'toast.dropped': '{n} waypoints dropped (30 at most)',
    'toast.rtOther': '⚠ This file belongs to {theatre}: choose {t}.lua.',
    'toast.rtTaken': 'Name already taken: route saved as “{name}”.',
    'toast.rtReady': '{t}.lua ready: copy it into Saved Games\\DCS\\Config\\RouteToolPresets (it replaces the old one).',
    'toast.max': '⚠ 30 waypoints at most.',
    'toast.maxRefs': '⚠ 12 reference points at most.',
    'toast.refsDropped': '{n} reference points dropped (12 at most)',
    'toast.pointAdded': 'Waypoint added: {name}',
    'toast.refAdded': 'Reference added: {name}',
    'lq.title': '{n} in the same place. Which one?',
    'lq.pt': 'Waypoint {n}',
    'lq.ref': 'Reference',
    'err.coord': '⚠ Coordinates not recognised. Example: {ex}',
    'err.cap': '⚠ Heading from 0 to 360.',
    'err.dist': '⚠ Distance above 0.',
    'toast.opened': 'Route imported ✓',
    'toast.openedDropped': 'Route imported ✓ · {n} waypoints dropped (30 at most)',
    'leg.title': 'Routes',
    'leg.active': 'active',
    'leg.fold': 'Fold the legend',
    'leg.open': 'Open the route legend',
    'leg.show': 'Show {n} on the map',
    'info.credits': 'Sources and credits',
    'err.cf': '⚠ Unrecognised CombatFlite file.',
    'err.cfBrowser': '⚠ This browser cannot read CombatFlite files.',
    'err.layersQuota': '⚠ Layers too large for the browser: they will not be kept after reload.',
    'cf.import.title': 'CombatFlite layers',
    'cf.file': 'File: {name} · theatre {t}',
    'cf.import.note': 'Tick the layers to show. They are read-only.',
    'cf.import.go': 'Show',
    'cf.n.zone.1': '{n} zone',
    'cf.n.zone.n': '{n} zones',
    'cf.n.circle.1': '{n} ring',
    'cf.n.circle.n': '{n} rings',
    'cf.n.point.1': '{n} point',
    'cf.n.point.n': '{n} points',
    'cf.n.orbit.1': '{n} orbit',
    'cf.n.orbit.n': '{n} orbits',
    'cf.n.box.1': '{n} box',
    'cf.n.box.n': '{n} boxes',
    'cf.n.text.1': '{n} text',
    'cf.n.text.n': '{n} texts',
    'cf.n.symbol.1': '{n} symbol',
    'cf.n.symbol.n': '{n} symbols',
    'cf.empty': 'empty',
    'toast.cfShown.1': '{n} layer shown ✓',
    'toast.cfShown.n': '{n} layers shown ✓',
    'toast.cfTheatre': 'unknown theatre ({t}), kept: {theatre}',
    'sec.layers': 'Layers',
    'layers.count.1': '{n} layer',
    'layers.count.n': '{n} layers',
    'layers.remove': 'Remove this layer',
    'layers.removeAll': 'Remove all layers',
    'layers.empty': 'No layers. Import a CombatFlite file, or create your own in Draw mode.',
    'tab.bar.aria': 'Route Planner panel',
    'tab.map': 'Map',
    'tab.route': 'Route',
    'tab.refs': 'Ref.',
    'tab.layers': 'Layers',
    'tab.nav': 'Nav.',
    'layers.help': 'In Read mode, tap an item to read it. In Waypoint or Ref. mode, a tapped target becomes a waypoint or a reference point. In Draw mode, you create and edit your own layers.',
    'confirm.layer.title': 'Remove layer “{name}”?',
    'confirm.layer.text': 'Its items will be removed from the map. This cannot be undone.',
    'confirm.layers.title': 'Remove all layers?',
    'confirm.layers.text': 'All layers will be removed from the map. This cannot be undone.',
    'cf.k.lines': 'Zone',
    'cf.k.curve': 'Curve',
    'cf.k.flot': 'FLOT',
    'cf.k.corridor': 'Corridor',
    'cf.nm': '{w} NM',
    'cf.p.target': 'Target',
    'cf.p.dmpi': 'DMPI',
    'cf.p.exit': 'Exit point',
    'cf.p.lz': 'LZ',
    'cf.p.other': 'Point',
    'cf.p.recon': 'Recon',
    'cf.p.mission': 'Mission',
    'bg.k.route': 'Route · {n} points',
    'bg.k.border': 'Border',
    'bg.k.line': 'Line',
    'bg.tasks': 'Tasks',
    'bg.slots.1': '{n} aircraft',
    'bg.slots.n': '{n} aircraft',
    'bg.st.open': 'open',
    'bg.st.closed': 'closed',
    'bg.photo': 'Photo {n} ↗',
    'bg.img.alt': 'Image {n} of {total}',
    'bg.img.open': 'Enlarge image {n} of {total}',
    'bg.img.none': 'Image unavailable',
    'bg.img.prev': 'Previous image',
    'bg.img.next': 'Next image',
    'bg.img.fit': 'Fit to screen',
    'bg.img.zout': 'Zoom out',
    'bg.img.zin': 'Zoom in',
    'bg.by': 'by',
    'bg.ro': 'Read-only',
    'bg.ro.at': 'Read-only · updated {h}',
    'bg.reload': 'Reload from the Ready Room',
    'bg.updated': 'Battleground layer updated ✓',
    'bg.err': 'Battleground layer unavailable: the last one received stays on the map',
    'dr.bg': 'BG',
    'dr.menu.robg': 'Battleground layer: read-only',
    'cf.mhz': '{f} MHz',
    'cf.toRef': '→ Reference point',
    'cf.formation': 'Higher formation {f}',
    'toast.layersAdded.1': '{n} layer added ✓ (no route in the file: the route is unchanged)',
    'toast.layersAdded.n': '{n} layers added ✓ (no route in the file: the route is unchanged)',
    'tap.draw': 'Draw',
    'tap.ruler': 'Ruler',
    'rl.help': 'Tap the map: each tap adds a segment',
    'rl.stat': 'Ruler · {n} seg. · Total {d}',
    'rl.undo': 'Remove last',
    'rl.clear': 'Clear',
    'rl.aria': 'Distance ruler',
    'dr.tool.select': 'Select',
    'dr.tool.circle': 'Circle',
    'dr.tool.zone': 'Zone',
    'dr.tool.line': 'Line',
    'dr.tool.point': 'Point',
    'dr.tool.text': 'Text',
    'dr.g.circle': 'Circle',
    'dr.g.zone': 'Zone',
    'dr.g.line': 'Line',
    'dr.g.point': 'Point',
    'dr.g.text': 'Text',
    'dr.g.orbit': 'Orbit',
    'dr.g.box': 'Box',
    'dr.chip': 'Layer',
    'dr.chip.new': 'New layer',
    'dr.msg.select': 'Tap an object in the layer to edit it.',
    'dr.msg.circle': 'Tap the map: the centre. Then set the radius with the handle.',
    'dr.msg.zone': 'Tap the map to place the vertices.',
    'dr.msg.point': 'Tap the map to place the point.',
    'dr.msg.text': 'Tap the map to place the text.',
    'dr.nv.1': '{n} vertex',
    'dr.nv.n': '{n} vertices',
    'dr.build.add': '— tap to add more',
    'dr.build.close': '— tap the first one to close',
    'dr.free': 'Freehand',
    'dr.msg.free.touch': 'Draw with one finger. Two fingers move the map.',
    'dr.msg.free.mouse': 'Drag to draw. The wheel zooms.',
    'dr.finish': 'Finish',
    'dr.undo': 'Remove the last vertex',
    'dr.cancel': 'Cancel',
    'dr.b.vtx': 'Vertex',
    'dr.b.props': 'Settings',
    'dr.b.copy': 'Copy',
    'dr.b.del': 'Delete',
    'dr.b.ok': 'OK',
    'dr.vtx.n': 'vertex {n}',
    'dr.sheet': '{g} · settings',
    'dr.f.name': 'Name',
    'dr.f.unnamed': 'unnamed',
    'dr.f.text': 'Text',
    'dr.f.color': 'Colour',
    'dr.f.radius': 'Radius (NM)',
    'dr.f.alt': 'Max alt.',
    'dr.f.alt.ph': 'FL120',
    'dr.f.line': 'Line',
    'dr.dash.solid': 'Solid',
    'dr.dash.dash': 'Dashed',
    'dr.dash.dot': 'Dotted',
    'dr.f.fill': 'Fill',
    'dr.f.none': 'None',
    'dr.f.filled': 'Filled',
    'dr.f.type': 'Type',
    'dr.f.frame': 'Frame',
    'dr.f.noBg': 'No background',
    'dr.f.whiteBg': 'White background',
    'dr.f.close': 'Close',
    'dr.p.lz': 'LZ',
    'dr.p.other': 'Point',
    'dr.new.text': 'TEXT',
    'dr.new.pt': 'PT {n}',
    'dr.new.layer': 'Drawings',
    'dr.new.layerN': 'Drawings {n}',
    'dr.menu.title': 'Draw in',
    'dr.menu.name': 'Layer name',
    'dr.menu.add': '+ Layer',
    'dr.menu.copy': 'Copy to draw',
    'dr.menu.copyName': '{name} (copy)',
    'dr.menu.ro': 'CombatFlite layer: read-only',
    'dr.cf': 'CF',
    'dr.t.created': 'Layer “{name}” created',
    'dr.t.zone': '⚠ A zone needs at least three vertices.',
    'dr.t.line': '⚠ A line needs at least two vertices.',
    'dr.t.min': '⚠ At least {n} vertices are needed.',
    'dr.confirmDel.title': 'Delete “{name}”?',
    'dr.confirmDel.text': 'This cannot be undone.',
    'dr.tool.orbit': 'Orbit',
    'dr.tool.box': 'Box',
    'dr.msg.orbit': 'Tap the orbit\'s entry point, then its exit.',
    'dr.msg.orbit2': 'Tap the orbit\'s exit point.',
    'dr.msg.box': 'Tap the start of the box axis, then its end.',
    'dr.msg.box2': 'Tap the end of the axis.',
    'dr.lab.box': '{l} × {w} NM',
    'dr.sheet.draft': '{g} · settings · upcoming',
    'dr.f.width': 'Width (NM)',
    'dr.f.length': 'Length (NM)',
    'dr.f.turn': 'Turn',
    'dr.turn.r': 'Right',
    'dr.turn.l': 'Left',
    'dr.f.mission': 'Mission',
    'dr.f.mission.ph': 'AAR, CAP, AWACS…',
    'dr.f.frq': 'Frequency',
    'dr.f.frq.ph': '251.000',
    'dr.f.minAlt': 'Min alt.',
    'dr.f.minAlt.ph': 'FL150',
    'dr.f.maxAlt.ph': 'FL250',
    'dr.f.gridH': 'Grid · rows',
    'dr.f.gridV': 'Grid · columns',
    'dr.f.grid': 'Grid',
    'dr.grid.show': 'Show',
    'dr.grid.hide': 'Hide',
    'dr.f.shape': 'Shape',
    'dr.shape.lines': 'Straight',
    'dr.shape.curve': 'Curve',
    'dr.lt.line': 'Line',
    'dr.lt.flot': 'FLOT',
    'dr.lt.corridor': 'Corridor',
    'dr.f.enemy': 'Enemy side',
    'dr.f.flip': 'Flip',
    'dr.tool.symbol': 'Symbol',
    'dr.g.symbol': 'Symbol',
    'dr.msg.symbol': 'Tap the map to place the symbol.',
    'dr.f.side': 'Side',
    'dr.f.style': 'Style',
    'dr.f.size': 'Size',
    'dr.f.symbol': 'Symbol',
    'dr.f.echelon': 'Echelon',
    'dr.f.designation': 'Designation',
    'dr.f.formation': 'Higher formation',
    'dr.f.sym.ph': 'None',
    'dr.d.corr': 'Corridor {w} NM',
    'dr.step.dec': 'Less',
    'dr.step.inc': 'More',
    'map.full': 'Map on the whole window',
    'map.fullOff': 'Back to the panel (Esc)',
    'sp.title': 'Drag to resize the map; double-tap to restore its size'
  }
};

let CURRENT_LANG = 'fr';

function t(key, vars) {
  const dict = I18N[CURRENT_LANG] || I18N.fr;
  let s;
  if (key in dict) s = dict[key];
  else if (key in I18N.fr) s = I18N.fr[key];
  else { console.warn('[i18n] missing key:', key); s = key; }
  if (vars) Object.keys(vars).forEach(k => { s = s.split('{' + k + '}').join(String(vars[k])); });
  return s;
}

function initLang() {
  /* Lecture seule : la clé de langue n'est écrite que quand la personne change de langue. */
  try {
    const stored = localStorage.getItem(KEY_LANG);
    if (stored === 'fr' || stored === 'en') { CURRENT_LANG = stored; document.documentElement.lang = CURRENT_LANG; return; }
  } catch (e) { /* localStorage indisponible */ }
  const nav = (navigator.language || 'fr').toLowerCase();
  CURRENT_LANG = nav.startsWith('fr') ? 'fr' : 'en';
  document.documentElement.lang = CURRENT_LANG;
}

/* Au téléphone, dans la suite (sous 720 px) : le théâtre s'abrège dans le bouton de sa liste (la liste ouverte garde les noms entiers) ; Affichage se réduit à l'icône dans le bloc d'interface commun */
const TH_SHORT = {
  fr: { GermanyCW: 'All. GF', PersianGulf: 'Golfe', MarianaIslandsWWII: 'Mar. 1944', Falklands: 'Atl. Sud', Afghanistan: 'Afgh.' },
  en: { GermanyCW: 'CW Germany', PersianGulf: 'Gulf', TheChannel: 'Channel', MarianaIslands: 'Marianas', MarianaIslandsWWII: 'Marianas 44', Falklands: 'S. Atlantic', Afghanistan: 'Afgh.' }
};
function barPhoneSync() {
  const sel = document.getElementById('theatre'), m = sel && TBM.map.get(sel);
  if (m) tbmSync(m);
}
function uiBarChanged() { barPhoneSync(); }

function applyI18nStatic() {
  const bo = document.getElementById('btn-open');
  if (bo && rpProfileMM()) { bo.querySelector('.tb-btn-label').dataset.i18n = 'tb.open.mm'; bo.dataset.i18nTitle = 'tb.open.mm.tip'; bo.dataset.i18nAriaLabel = 'tb.open.mm.tip'; }       // sans shell : le libellé et l'infobulle d'avant le lot
  document.querySelectorAll('[data-i18n]').forEach(el => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll('[data-i18n-title]').forEach(el => { el.title = t(el.dataset.i18nTitle); });
  document.querySelectorAll('[data-i18n-placeholder]').forEach(el => { el.placeholder = t(el.dataset.i18nPlaceholder); });
  document.querySelectorAll('[data-i18n-aria-label]').forEach(el => { el.setAttribute('aria-label', t(el.dataset.i18nAriaLabel)); });
  document.title = 'Route Planner — Mission Plan';       // le nom de l'outil, sans traduction
  fallbackRender();
  barPhoneSync();
  rpTitlesSync();
}

/* Archives : les sections lettrées au rang de l'outil (« A. Route »), calculées à l'affichage ; sous les autres thèmes, le titre du dictionnaire (son numéro est engendré par la feuille) */
function rpTitlesSync() {
  document.querySelectorAll('#panel > .ed-section .ed-title').forEach((el, i) => {
    const s = uiArchives() ? uiArTitle(i, t(el.dataset.i18n)) : t(el.dataset.i18n);
    if (el.textContent !== s) el.textContent = s;
  });
}

/* Drapeaux dessinés (ils ne s'affichent pas en lettres sous Windows) ; le bouton montre la langue vers laquelle il bascule */
const FLAG_FR = '<svg viewBox="0 0 20 14" width="22" height="15" xmlns="http://www.w3.org/2000/svg"><rect width="7" height="14" fill="#002395"/><rect x="7" width="6" height="14" fill="#fff"/><rect x="13" width="7" height="14" fill="#ED2939"/></svg>';
const FLAG_EN = '<svg viewBox="0 0 20 14" width="22" height="15" xmlns="http://www.w3.org/2000/svg"><rect width="20" height="14" fill="#012169"/><path d="M0,0 L20,14 M20,0 L0,14" stroke="#fff" stroke-width="2.8"/><path d="M0,0 L20,14 M20,0 L0,14" stroke="#C8102E" stroke-width="1.6"/><rect x="8" width="4" height="14" fill="#fff"/><rect y="5" width="20" height="4" fill="#fff"/><rect x="9" width="2" height="14" fill="#C8102E"/><rect y="6" width="20" height="2" fill="#C8102E"/></svg>';

function updateFlagButton() {
  const btn = document.getElementById('btn-lang');
  if (btn) btn.innerHTML = CURRENT_LANG === 'fr' ? FLAG_EN : FLAG_FR;
}

/* ============= UTILITAIRES ============= */
function escapeHtml(str) {
  return String(str == null ? '' : str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}
const esc = escapeHtml;

function hasText(v) { return typeof v === 'string' && v.trim() !== ''; }
function str(v) {
  if (typeof v === 'string') return v;
  if (typeof v === 'number' && isFinite(v)) return String(v);
  return '';
}
function pad2(n) { return String(n).padStart(2, '0'); }
const $ = id => document.getElementById(id);

@@MESSAGES_BLOCK@@

/* ============= COORDONNÉES DE NAVIGATION ============= */
/* Recopié à l'identique du Datacard Generator : constantes WGS84, UTM, MGRS, lectures, DMS, cap et distance. */
@@GEO_BLOCK@@
@@ROUTE_TIMING_BLOCK@@
@@ROUTE_TURNS_BLOCK@@
@@ROUTE_FREEHAND_BLOCK@@
@@READNUM_BLOCK@@

@@MAGVAR_BLOCK@@
@@DISS_BLOCK@@
/* ============= MODÈLE ============= */
function defaultState() {
  return {
    format: FORMAT_ID, name: '', theatre: 'Caucasus',
    units: { distance: 'km', altitude: 'm' },
    navDisplay: { ref: 'true', decl: '', mode: 'calc', year: '', force: false },
    groundSpeed: GS_DEFAULT, speedMargin: RTM_MARGIN_DEFAULT, legBoxes: 'min', turnBank: 0,
    points: [],
    refs: [],
    ui: { layer: 'dcs', grid: true, places: false, towns: true, airfields: true }
  };
}

let S = defaultState();
let sel = -1;                 /* point sélectionné (non enregistré) */
let selR = -1;                /* point de référence sélectionné (non enregistré) */
const KEY_DISPLAY = 'rp_display_v1';
const DISP = { routes: 'all', refs: true, draw: true, sym: true, symSet: 'nato', cf: true, diss: false, relief: false, threats: true, profile: false, profFold: false, legFold: false, thrStep: 2, bandScale: 100000, bgInt: 100 };     /* ce que le menu « Affichage » montre ; gardé dans rp_display_v1, jamais dans route_state_v1 ; routes : 'none' | 'active' | 'all' */
const ROUTES_SHOW = ['none', 'active', 'all'];
function routeShown() { return DISP.routes !== 'none'; }
let tapMode = 'read';         /* ce que fait un toucher sur la carte : 'read' (ouvre les fiches des calques, ne pose rien : le mode de chaque ouverture), 'wp' (pose un point), 'ref' (pose une référence), 'draw' (dessine dans un calque) ou 'ruler' (mesure sur la carte, ne pose rien) — non enregistré */

function r7(v) { return Math.round(v * 1e7) / 1e7; }

function validCoord(lat, lon) {
  return typeof lat === 'number' && typeof lon === 'number' && isFinite(lat) && isFinite(lon) && Math.abs(lat) <= 90 && Math.abs(lon) <= 180;
}

/* REF<k> : k le plus petit entier ≥ (rang + 1) qu'aucune référence ne porte déjà sous la forme REF<k> */
function nextRefName(refs, rank) {
  const used = {};
  refs.forEach(p => { used[p.name] = true; });
  let k = rank + 1;
  while (used['REF' + k]) k++;
  return 'REF' + k;
}

/* La lettre d'une référence : A, B, C… selon son rang */
function refLetter(i) { return String.fromCharCode(65 + i); }

/* La place d'une boîte lue : { along, side } en entiers, sinon null (la place par défaut s'applique) */
function readBox(b) {
  if (!b || typeof b !== 'object' || Array.isArray(b)) return null;
  if (!Number.isInteger(b.along) || !Number.isInteger(b.side)) return null;
  if (Math.abs(b.along) > BOX_LIMIT || Math.abs(b.side) > BOX_LIMIT) return null;
  return { along: b.along, side: b.side };
}

/* Les réglages de cap lus : le mode de déclinaison est gardé s'il est connu ; sinon « Saisie » quand une valeur saisie se lit
   (une route d'avant ce mode ne change pas), « Calculée » sinon. L'année : les chiffres tapés (quatre au plus) ; Forcer : true seulement si true. */
function readNavDisplay(nd) {
  const decl = str(nd.decl);
  return {
    ref: nd.ref === 'mag' ? 'mag' : 'true',
    decl: decl,
    mode: (nd.mode === 'calc' || nd.mode === 'manual') ? nd.mode : (parseDecl(decl) != null ? 'manual' : 'calc'),
    year: (typeof nd.year === 'string' && /^\d{1,4}$/.test(nd.year)) ? nd.year : '',
    force: nd.force === true
  };
}

/* La source d'un point venu d'une mission (p.dcs = { raw, orig }) : gardée si c'est un objet d'au plus 20 Kio (octets UTF-8) de JSON, sinon retirée */
function readDcs(d) {
  if (!d || typeof d !== 'object' || Array.isArray(d)) return null;
  try {
    const j = JSON.stringify(d);
    const n = typeof TextEncoder === 'function' ? new TextEncoder().encode(j).length : j.length;      /* des octets UTF-8, pas des caractères */
    return n <= DCS_MAX_JSON ? JSON.parse(j) : null;
  } catch (e) { return null; }
}

/* Les points d'une liste lue : un point dont lat ou lon n'est pas un nombre dans les bornes est écarté ; au-delà de 30, le reste est écarté (dropped) */
function readPoints(list) {
  const pts = [];
  let dropped = 0;
  list.forEach(p => {
    if (!p || typeof p !== 'object' || !validCoord(p.lat, p.lon)) return;
    if (pts.length >= MAX_POINTS) { dropped++; return; }
    const q = {
      name: typeof p.name === 'string' ? p.name : nextName(pts, pts.length),
      lat: r7(p.lat), lon: r7(p.lon),
      alt: (typeof p.alt === 'number' && isFinite(p.alt)) ? p.alt : 0,
      altRef: p.altRef === 'MSL' ? 'MSL' : 'AGL'
    };
    /* gs : la vitesse de la branche qui arrive au point, jamais sur le point 0 ; box : la place de sa boîte */
    rtmReadGs(p, q, pts.length);       /* la vitesse de la branche (p.gs) et son verrou (p.gsLock), s'ils sont valides */
    if (pts.length > 0) { const bx = readBox(p.box); if (bx) q.box = bx; }
    const dc = readDcs(p.dcs);
    if (dc) q.dcs = dc;
    if (pidValid(p.pid)) q.pid = p.pid;
    rtmRead(p, q);       /* l'heure réelle du point (p.t) et son verrou (p.tLock), s'ils sont valides */
    pts.push(q);
  });
  rtmOnePivot(pts);       /* plusieurs heures sans verrou : le pivot du plus petit rang seul reste */
  assignPids(pts);       /* un point sans pid valide, ou en doublon, en reçoit un neuf (migration silencieuse, écrite au prochain enregistrement) */
  return { points: pts, dropped: dropped };
}

/* Un objet lu (fichier ou stockage) → { route, dropped, droppedRefs } ; null si ce n'est pas une route dcs-route-v1.
   Un point (ou une référence) dont lat ou lon n'est pas un nombre dans les bornes est écarté ; au-delà de 30 points
   (12 références), le reste est écarté (dropped, droppedRefs les comptent) ; les champs absents prennent leurs défauts. */
function parseRoute(src) {
  if (!src || typeof src !== 'object' || Array.isArray(src) || src.format !== FORMAT_ID || !Array.isArray(src.points)) return null;
  const d = defaultState();
  const un = (src.units && typeof src.units === 'object') ? src.units : {};
  const nd = (src.navDisplay && typeof src.navDisplay === 'object') ? src.navDisplay : {};
  const route = {
    format: FORMAT_ID,
    name: str(src.name),
    theatre: THEATRE_IDS.indexOf(src.theatre) !== -1 ? src.theatre : d.theatre,
    units: { distance: un.distance === 'nm' ? 'nm' : 'km', altitude: un.altitude === 'ft' ? 'ft' : 'm' },
    navDisplay: readNavDisplay(nd),
    groundSpeed: (typeof src.groundSpeed === 'number' && isFinite(src.groundSpeed) && src.groundSpeed >= 0) ? src.groundSpeed : GS_DEFAULT,       /* 0 : la vitesse par défaut est vide */
    speedMargin: rtmMargin(src.speedMargin),
    legBoxes: LEGBOX_IDS.indexOf(src.legBoxes) !== -1 ? src.legBoxes : 'full',
    turnBank: rtnBank(src.turnBank),
    points: [],
    refs: []
  };
  const md = magRouteDate(src.missionDate);       /* la date de la mission d'où vient la route (facultative, AAAA-MM-JJ lisible, sinon ignorée) */
  if (md !== '') route.missionDate = md;
  let droppedRefs = 0;
  const rp = readPoints(src.points);
  route.points = rp.points;
  const dropped = rp.dropped;
  if (Array.isArray(src.refs)) src.refs.forEach(p => {
    if (!p || typeof p !== 'object' || !validCoord(p.lat, p.lon)) return;
    if (route.refs.length >= MAX_REFS) { droppedRefs++; return; }
    const q = {
      name: typeof p.name === 'string' ? p.name : nextRefName(route.refs, route.refs.length),
      lat: r7(p.lat), lon: r7(p.lon),
      alt: (typeof p.alt === 'number' && isFinite(p.alt)) ? p.alt : 0,
      altRef: p.altRef === 'MSL' ? 'MSL' : 'AGL'
    };
    if (pidValid(p.pid)) q.pid = p.pid;
    route.refs.push(q);
  });
  assignPids(route.refs);
  return { route: route, dropped: dropped, droppedRefs: droppedRefs };
}

let SAVE_FAILED = false;
function persistState() {
  if (RLD.stale || (RLD.base && rpStoredDiffers())) rpMergeStale();       /* une relecture attend (le DG a écrit pendant une saisie) : on relit avant d'écrire, puis on rejoue ce que cet écran a changé */
  syncActive();
  if (S) { rtmSettle(S.points, S.groundSpeed, S.speedMargin); rtmTlEnds(S.points); }       /* une branche sans vitesse dont les deux points ont une heure reçoit sa vitesse (p.gs et p.gsAuto) ; une marque qui ne sert plus part */
  let ok = true;
  /* route_set_v1 d'abord, route_state_v1 (lu par le DG) ensuite ; un échec (quota ou stockage indisponible) est dit une fois par série */
  try { localStorage.setItem(KEY_SET, JSON.stringify(setObject())); } catch (e) { ok = false; }
  try { localStorage.setItem(KEY_STATE, JSON.stringify(S)); } catch (e) { ok = false; }
  if (!ok && !SAVE_FAILED) { try { showToast(t('toast.saveFail'), { type: 'err' }); } catch (e) { /* page pas encore prête */ } }
  SAVE_FAILED = !ok;
  try { gsSyncRoutes(); } catch (e) { /* la fiche des groupes est facultative */ }
  mpNavWrite();
  rpMark();
}

function loadState() {
  let ok = false;
  try {
    const raw = localStorage.getItem(KEY_STATE);
    if (raw) {
      const o = JSON.parse(raw);
      const res = parseRoute(o);
      if (res) {
        const ui = (o.ui && typeof o.ui === 'object') ? o.ui : {};
        S = Object.assign(res.route, { ui: {
          layer: LAYER_IDS.indexOf(ui.layer) !== -1 ? ui.layer : 'dcs', grid: typeof ui.grid === 'boolean' ? ui.grid : true,
          places: typeof ui.places === 'boolean' ? ui.places : false, towns: typeof ui.towns === 'boolean' ? ui.towns : true,
          airfields: typeof ui.airfields === 'boolean' ? ui.airfields : true } });
        ok = true;
      }
    }
  } catch (e) { /* état illisible : route neuve */ }
  if (!ok) S = defaultState();
  loadSet(ok);
  rpMark();
}

/* ============= PLUSIEURS ROUTES =============
   S reste la route active avec les réglages partagés (route_state_v1 garde sa forme, le Datacard Generator le lit tel quel). Toutes les routes,
   la route active comprise, vivent dans RSET (route_set_v1) : { name, points, flight } ; flight : { groupName, coalition } ou null (un lien ancien porte aussi aircraftType : il se lit, la clé n'est plus écrite).
   Le nom et les points de la route active sont ceux de S ; syncActive() les recopie dans RSET avant toute écriture ou lecture de l'ensemble. */
/* L'identifiant stable d'une route (rid) : 12 caractères [a-z0-9] tirés par crypto.getRandomValues (repli Math.random), unique dans l'ensemble. Il suit la route
   quand on la renomme, la déplace ou la modifie ; les autres modules (le Flight Configurator) s'en servent pour la retrouver. Il vit dans route_set_v1 et dans « Enregistrer tout ». */
const RID_CHARS = 'abcdefghijklmnopqrstuvwxyz0123456789';
function ridValid(s) { return typeof s === 'string' && /^[a-z0-9]{6,32}$/.test(s); }
function ridsInUse() { return new Set(RSET.routes.concat(RSET.hidden || []).map(r => r.rid)); }
function newRid(taken) {
  const used = taken || ridsInUse();
  for (;;) {
    let out = '';
    try {
      const a = new Uint8Array(48);
      crypto.getRandomValues(a);
      for (let i = 0; i < a.length && out.length < 12; i++) if (a[i] < 252) out += RID_CHARS[a[i] % 36];      /* 252 = 7 × 36 : pas de biais */
    } catch (e) { out = ''; }
    while (out.length < 12) out += RID_CHARS[Math.floor(Math.random() * 36)];
    if (!used.has(out)) return out;
  }
}
/* L'identifiant stable d'un point ou d'une référence (pid) : 12 caractères [a-z0-9] (le même tirage que le rid), unique dans sa liste. Il naît avec le point et le suit : déplacé, renommé,
   altitude, ordre changé. Il vit dans route_state_v1, route_set_v1 et les fichiers du Route Planner ; jamais dans le paquet de vol, la copie de route d'un groupe ni l'export du Route Tool. */
function pidValid(s) { return rwPidValid(s); }       /* le tirage, la validité et l'attribution sont ceux du bloc d'écriture d'une route (route_write_block.py), le même au Datacard Generator */
function newPid(taken) { return rwNewPid(taken); }
function assignPids(list) { return rwAssignPids(list); }
function pidsOf(list) { return new Set(list.map(p => p.pid)); }
/* Les routes, la route active et les références : tout point en porte un (filet pour une naissance qui n'en a pas tiré) */
function ensurePids() {
  let d = false;
  RSET.routes.concat(RSET.hidden || []).forEach(r => { if (assignPids(r.points)) d = true; });
  if (S && Array.isArray(S.refs) && assignPids(S.refs)) d = true;
  return d;
}

/* Une route neuve : vide, sans lien, avec son rid */
function blankRoute(taken) { return { rid: newRid(taken), name: '', points: [], flight: null, theatre: S && S.theatre ? S.theatre : 'Caucasus' }; }
/* RSET.routes : les routes du théâtre courant (seules celles-là se voient, se listent, se dessinent, s'enregistrent) ; RSET.hidden : celles des autres théâtres, masquées et gardées telles quelles.
   Chaque route porte son théâtre (theatre, un des quatorze) ; active est un index de RSET.routes. route_set_v1 écrit les routes visibles puis les masquées, chacune avec son théâtre. */
let RSET = { active: 0, routes: [blankRoute(new Set())], hidden: [] };

/* La source d'un lien (la mission d'où vient le vol) : { filename, fingerprint } si les deux se lisent, sinon null */
function readSource(o) {
  if (!o || typeof o !== 'object' || Array.isArray(o)) return null;
  if (typeof o.filename !== 'string' || o.filename === '' || typeof o.fingerprint !== 'string' || o.fingerprint === '') return null;
  return { filename: o.filename, fingerprint: o.fingerprint };
}
/* Le lien d'une route avec son vol : { groupName, coalition, source? } ; le type n'en fait plus partie */
function makeLink(f, source) {
  const o = { groupName: f.groupName, coalition: f.coalition };
  const sc = readSource(source);
  if (sc) o.source = sc;
  return o;
}
function readFlight(f) {
  if (!f || typeof f !== 'object' || Array.isArray(f) || typeof f.groupName !== 'string') return null;
  return makeLink({ groupName: f.groupName, coalition: typeof f.coalition === 'string' ? f.coalition : '' }, f.source);
}
/* Le type d'une unité d'un vol lu (mission de HQ ou paquet, v1 ou v2) : le sien, sinon, en v1, celui du vol (aircraftType) ; '' si aucun */
function unitTypeOf(f, u) { return u && typeof u === 'object' && typeof u.type === 'string' && u.type !== '' ? u.type : (f && typeof f.aircraftType === 'string' ? f.aircraftType : ''); }
/* Les types d'un vol lu : distincts, dans l'ordre de ses unités ; un vol v1 sans unité garde son aircraftType. Leur texte : « Mi-24P + Mi-8MT » (vide sans type) */
function flightTypes(f) {
  const out = [], us = (f && Array.isArray(f.units) ? f.units : []).filter(u => u && typeof u === 'object');
  us.forEach(u => { const x = unitTypeOf(f, u); if (x !== '' && out.indexOf(x) < 0) out.push(x); });
  if (!us.length && f && typeof f.aircraftType === 'string' && f.aircraftType !== '') out.push(f.aircraftType);
  return out;
}
function flightTypesLabel(f) { return flightTypes(f).map(gameAircraftName).join(' + '); }
/* « 1 pt », « n pts » */
function ptsText(n) { return t((CURRENT_LANG === 'fr' ? n <= 1 : n === 1) ? 'hq.pts.1' : 'hq.pts', { n: n }); }
/* Le même vol : le même nom (rogné des deux côtés, la casse compte) et le même camp */
function sameFlight(a, b) { return !!a && !!b && String(a.groupName).trim() === String(b.groupName).trim() && a.coalition === b.coalition; }

function syncActive() {
  const r = RSET.routes[RSET.active];
  if (r && S) { r.name = S.name; r.points = S.points; }
  ensureRids();
  ensurePids();
  ensureDates();
}
/* La date reçue avec une route (route.missionDate) : la route la porte, partout où elle vit. Elle la garde tant que la route garde son rid, même vidée de ses points (une route sans point n'a pas de navigation : la date ne s'affiche nulle part) ; elle tombe quand la route disparaît, qu'une route neuve naît ou qu'un nouvel import la remplace ; une date illisible s'en va.
   S (route_state_v1) en est le miroir pour la route active : c'est la route de RSET qui fait foi. */
function ensureDates() {
  RSET.routes.concat(RSET.hidden || []).forEach(r => { if (r.missionDate !== undefined && magRouteDate(r.missionDate) === '') delete r.missionDate; });
  const a = RSET.routes[RSET.active];
  if (S) { if (a && a.missionDate !== undefined) S.missionDate = a.missionDate; else delete S.missionDate; }
}
function activeRouteDate() { const a = RSET.routes[RSET.active]; return a ? magRouteDate(a.missionDate) : ''; }

/* Toute route de l'ensemble porte un rid valide et distinct (filet : une route entrée par un chemin qui n'en a pas tiré reçoit le sien) */
function ensureRids() {
  const seen = new Set(), all = RSET.routes.concat(RSET.hidden || []);
  all.forEach(r => { if (ridValid(r.rid) && !seen.has(r.rid)) seen.add(r.rid); else r.rid = null; });
  all.forEach(r => { if (!r.rid) { r.rid = newRid(seen); seen.add(r.rid); } });
}

function setObject() {
  syncActive();
  const vis = RSET.routes.map(r => ({ rid: r.rid, name: r.name, points: r.points, flight: r.flight, theatre: S.theatre, missionDate: r.missionDate }));       /* missionDate absent : la clé n'est pas écrite */
  const hid = (RSET.hidden || []).map(r => ({ rid: r.rid, name: r.name, points: r.points, flight: r.flight, theatre: r.theatre, missionDate: r.missionDate }));
  return { format: SET_FORMAT, active: RSET.active, routes: vis.concat(hid) };
}

@@ROUTE_THEATRE_BLOCK@@
@@ROUTE_WRITE_BLOCK@@

/* Le théâtre courant change : les routes de l'ancien passent à RSET.hidden (gardées), celles du nouveau reviennent, la route active est la première (ou une route vide neuve) ; S prend son nom et ses points.
   Aucune route n'est supprimée. S.theatre est changé par l'appelant. */
function rsetSwitch(th) {
  syncActive();
  const all = RSET.routes.concat(RSET.hidden || []);
  const vis = all.filter(r => r.theatre === th), hid = all.filter(r => r.theatre !== th);
  if (!vis.length) { const b = blankRoute(); b.theatre = th; vis.push(b); }
  RSET.routes = vis; RSET.hidden = hid; RSET.active = 0;
  S.name = vis[0].name; S.points = vis[0].points;
  sel = -1; selR = -1;
}

/* Une liste de routes lue (stockage ou fichier) : { rid, name, points, flight } au plus 12 ; null si ce n'est pas une liste.
   Un rid valide ([a-z0-9]{6,32}) et pas encore pris dans la liste est gardé ; sinon un neuf est tiré (drawn le dit). */
function readRoutes(list, dflt) {
  if (!Array.isArray(list)) return null;
  const out = [], seen = new Set(), per = {};
  let dropped = 0, droppedRoutes = 0, drawn = false;
  list.forEach(r => {
    if (!r || typeof r !== 'object' || Array.isArray(r) || !Array.isArray(r.points)) return;
    const th = THEATRE_IDS.indexOf(r.theatre) !== -1 ? r.theatre : (dflt || '');
    if ((per[th] || 0) >= MAX_ROUTES) { droppedRoutes++; return; }       /* 12 routes au plus par théâtre */
    per[th] = (per[th] || 0) + 1;
    const rp = readPoints(r.points);
    dropped += rp.dropped;
    let rid = null;
    if (ridValid(r.rid) && !seen.has(r.rid)) { rid = r.rid; seen.add(rid); }
    const o = { rid: rid, name: str(r.name).slice(0, 60), points: rp.points, flight: readFlight(r.flight), theatre: th };
    const md = magRouteDate(r.missionDate);
    if (md !== '') o.missionDate = md;
    out.push(o);
  });
  out.forEach(r => { if (!r.rid) { r.rid = newRid(seen); seen.add(r.rid); drawn = true; } });
  return out.length ? { routes: out, dropped: dropped, droppedRoutes: droppedRoutes, drawn: drawn } : null;
}

function readActiveIndex(a, n) { return (Number.isInteger(a) && a >= 0 && a < n) ? a : 0; }

/* Au chargement : les routes de route_set_v1 ; la route active est celle de route_state_v1 (qui fait foi pour elle) ; sans route_set_v1, la route de
   route_state_v1 devient la route 1 */
function loadSet(stateOk) {
  let set = null, drawn = false;
  try {
    const raw = localStorage.getItem(KEY_SET);
    const o = raw ? JSON.parse(raw) : null;
    if (o && o.format === SET_FORMAT) {
      const rr = readRoutes(o.routes);
      if (rr) { set = { active: readActiveIndex(o.active, rr.routes.length), routes: rr.routes }; drawn = rr.drawn; }
    }
  } catch (e) { set = null; }
  if (!set) {
    RSET = { active: 0, routes: [{ rid: newRid(new Set()), name: S.name, points: S.points, flight: null, theatre: S.theatre }], hidden: [] };
    if (magRouteDate(S.missionDate) !== '') RSET.routes[0].missionDate = S.missionDate;       /* la route de route_state_v1 devenue la route 1 garde sa date */
    try { localStorage.setItem(KEY_SET, JSON.stringify(setObject())); } catch (e) { /* le stockage manque : le rid se tire à chaque ouverture */ }
    return;
  }
  /* Le théâtre d'une route est celui où elle a été créée (son champ theatre), jamais déduit de ses points. Une route d'avant le lot (sans theatre), la route active comprise, prend le théâtre de référence : celui de route_state_v1 s'il est valide (le théâtre du Route Planner quand elle a été enregistrée), sinon mp_theatre_v1, sinon Caucasus ; écrit une fois. */
  const flat = set.routes, act = flat[set.active], mpTh = mpTheatreRead(), ref = stateOk ? S.theatre : (mpTh || 'Caucasus');
  flat.forEach(r => { if (THEATRE_IDS.indexOf(r.theatre) === -1) { r.theatre = routeTheatre(r, ref); drawn = true; } });
  if (!stateOk) S.theatre = mpTh || act.theatre;
  if (stateOk) { act.name = S.name; act.points = S.points; if (magRouteDate(S.missionDate) !== '') act.missionDate = S.missionDate; }       /* route_state_v1 fait foi pour la route active : son nom, ses points, sa date (un état sans date lisible laisse celle du jeu) */
  const vis = flat.filter(r => r.theatre === S.theatre);
  RSET = { active: vis.indexOf(act), routes: vis, hidden: flat.filter(r => r.theatre !== S.theatre) };
  if (RSET.active === -1) {       /* la route active de route_state_v1 n'est pas du théâtre courant : la première route du théâtre, sinon une route vide neuve */
    if (!vis.length) { const b = blankRoute(); b.theatre = S.theatre; vis.push(b); }
    RSET.active = 0; drawn = true;
    S.name = vis[0].name; S.points = vis[0].points;
  } else if (!stateOk) { S.name = act.name; S.points = act.points; }
  /* mp_theatre_v1 valide l'emporte sur le théâtre de route_state_v1 : le Route Planner s'ouvre sur lui par la bascule d'un changement de théâtre en direct (rsetSwitch : routes des autres théâtres masquées, route active = la première, sinon une route vide neuve) ; route_state_v1 est réécrit pour cette route par persistState */
  if (stateOk && mpTh && mpTh !== S.theatre) { rsetSwitch(mpTh); S.theatre = mpTh; drawn = true; }
  ensureDates();       /* la date de la route active et son miroir dans S */
  /* un rid tiré, un théâtre posé : écrits aussitôt (les autres modules voient le même identifiant que le Route Planner) */
  if (drawn) { try { localStorage.setItem(KEY_SET, JSON.stringify(setObject())); } catch (e) { /* idem */ } }
}

function theatreOf(id) { return THEATRES.find(x => x.id === id) || THEATRES[0]; }
function dcsKey() { return theatreOf(S.theatre).dcs; }

/* Nos couches (OUR_LAYERS) : la couche d'un fond, ou null ; les fonds qu'un théâtre propose en plus de « Carte DCS » */
function ourLayer(id) { return Object.prototype.hasOwnProperty.call(OUR_LAYERS, id) ? OUR_LAYERS[id] : null; }
function ourLayerIds(theatre) { return Object.keys(OUR_LAYERS).filter(id => OUR_LAYERS[id].theatre === theatre); }

/* « Carte DCS » choisie sur un théâtre qui n'en a pas : la couche passe en Topographique. Un de nos fonds sur un théâtre qui ne
   l'a pas : « Carte DCS » si le théâtre en a une, sinon Topographique. « Sat DCS » sur un théâtre sans capture : « Sat réel ». */
function resolveLayer() {
  const o = ourLayer(S.ui.layer);
  if (o && o.theatre !== S.theatre) S.ui.layer = dcsKey() ? 'dcs' : 'topo';
  else if (isPaper(S.ui.layer) && (!paperOn(S.theatre) || !paperGl2())) S.ui.layer = dcsKey() ? 'dcs' : 'topo';       /* le fond papier : sur ses trois théâtres, avec WebGL 2 */
  else if (S.ui.layer === 'dcs' && !dcsKey()) S.ui.layer = 'topo';
  else if (S.ui.layer === 'sat' && !theatreTiles('sat')) S.ui.layer = 'sat-reel';
}

/* Le théâtre partagé avec le Datacard Generator : mp_theatre_v1 = { theatre }, sans horodatage (réécrire la même valeur ne déclenche aucun évènement « storage » : c'est ce qui coupe la boucle).
   Le Route Planner l'écrit à chaque changement de son théâtre, l'écoute, et la lit à l'ouverture (clé absente : il y écrit le sien). */
const KEY_THEATRE = 'mp_theatre_v1';
function mpTheatreRead() {
  try {
    const o = JSON.parse(localStorage.getItem(KEY_THEATRE));
    return o && typeof o === 'object' && typeof o.theatre === 'string' && THEATRE_IDS.indexOf(o.theatre) !== -1 ? o.theatre : '';
  } catch (e) { return ''; }
}
function mpTheatreWrite(id) {
  if (mpTheatreRead() === id) return;       /* déjà là : aucune écriture */
  try { localStorage.setItem(KEY_THEATRE, JSON.stringify({ theatre: id })); } catch (e) { if (!SAVE_FAILED) { try { showToast(t('toast.saveFail'), { type: 'err' }); } catch (e2) { /* page pas encore prête */ } } SAVE_FAILED = true; }
}
/* Un autre module a changé le théâtre : il s'applique comme un choix dans la liste de la barre */
function mpTheatreFollow() {
  const id = mpTheatreRead();
  if (id && S && id !== S.theatre) setTheatre(id);
}

/* Les unités partagées avec le Datacard Generator : mp_units_v1 = { mass, distance, altitude } (kg|lb, km|nm, m|ft), sans horodatage ; même règle que le théâtre (rien n'est réécrit si la valeur est déjà là).
   Le Route Planner règle distance et altitude, et garde la masse telle qu'il la trouve (kg si la clé est absente). */
const KEY_UNITS = 'mp_units_v1';
function mpUnitsRead() {
  try {
    const o = JSON.parse(localStorage.getItem(KEY_UNITS));
    if (!o || typeof o !== 'object' || Array.isArray(o)) return null;
    /* champ par champ, comme au Datacard Generator : un champ absent ou invalide prend sa valeur par défaut (kg, km, m), les autres sont gardés */
    return { mass: o.mass === 'lb' ? 'lb' : 'kg', distance: o.distance === 'nm' ? 'nm' : 'km', altitude: o.altitude === 'ft' ? 'ft' : 'm' };
  } catch (e) { return null; }
}
function mpUnitsWrite() {
  const cur = mpUnitsRead();
  const u = { mass: cur ? cur.mass : 'kg', distance: S.units.distance, altitude: S.units.altitude };
  if (cur && cur.mass === u.mass && cur.distance === u.distance && cur.altitude === u.altitude) return;   /* déjà là : aucune écriture */
  try { localStorage.setItem(KEY_UNITS, JSON.stringify(u)); } catch (e) { if (!SAVE_FAILED) { try { showToast(t('toast.saveFail'), { type: 'err' }); } catch (e2) { /* page pas encore prête */ } } SAVE_FAILED = true; }
}
/* Le Datacard Generator a changé les unités : elles s'appliquent comme un choix du menu, sans réécrire la clé */
function mpUnitsFollow() {
  const u = mpUnitsRead();
  if (!u || !S || (u.distance === S.units.distance && u.altitude === S.units.altitude)) return;
  S.units.distance = u.distance; S.units.altitude = u.altitude;
  persistState(); renderPts(); renderRefs(); renderNav(); drawRoute(); drawDecor(); syncControls();
}

/* Les réglages de cap communs à la mission : mp_nav_v1 = { ref, mode, decl, year, force } (les champs et valeurs de S.navDisplay), partagés avec le Datacard Generator ; sans horodatage, écrite seulement
   si un champ diffère de ce qu'elle porte (réécrire la même valeur ne déclenche aucun évènement « storage » : c'est ce qui coupe la boucle), jamais réécrite quand elle vient de l'autre module.
   Absente ou invalide : les défauts du Route Planner. route_state_v1 garde navDisplay, toujours égal à la clé ; une route ouverte (fichier) impose ses réglages, qui deviennent la clé. */
const KEY_NAV = 'mp_nav_v1';
function mpNavRead() {
  try {
    const o = JSON.parse(localStorage.getItem(KEY_NAV));
    return o && typeof o === 'object' && !Array.isArray(o) ? readNavDisplay(o) : null;
  } catch (e) { return null; }
}
function mpNavSame(a, b) { return a.ref === b.ref && a.mode === b.mode && a.decl === b.decl && a.year === b.year && a.force === b.force; }
function mpNavWrite() {
  if (!S) return;
  const cur = mpNavRead();
  if (cur && mpNavSame(cur, S.navDisplay)) return;       /* déjà là : aucune écriture */
  const n = S.navDisplay;
  try { localStorage.setItem(KEY_NAV, JSON.stringify({ ref: n.ref, mode: n.mode, decl: n.decl, year: n.year, force: n.force })); } catch (e) { if (!SAVE_FAILED) { try { showToast(t('toast.saveFail'), { type: 'err' }); } catch (e2) { /* page pas encore prête */ } } SAVE_FAILED = true; }
}
/* Le Datacard Generator a changé les réglages : ils s'appliquent comme un choix des commandes, sans réécrire la clé */
function mpNavFollow() {
  const k = mpNavRead();
  if (!k || !S || mpNavSame(k, S.navDisplay)) return;
  S.navDisplay = k;
  let sv = null;
  try { sv = JSON.parse(localStorage.getItem(KEY_STATE)); } catch (e) { /* illisible : on réécrit */ }
  if (!(sv && sv.navDisplay && mpNavSame(sv.navDisplay, k))) persistState();       /* le Datacard Generator a déjà mis la clé dans route_state_v1 : rien à réécrire */
  renderNav(); drawRoute(); syncControls();
  if (document.activeElement !== $('decl')) $('decl').value = S.navDisplay.decl;
}

/* Le Datacard Generator écrit route_set_v1 et route_state_v1 (son bloc d'écriture de route) : le Route Planner se relit, sans rien réécrire, sans perdre le point sélectionné s'il existe encore (son pid),
   et jamais sous un champ en cours de saisie (la relecture attend la sortie du champ). Il ne réécrit pas ce qu'il vient de lire : aucune boucle (l'évènement « storage » ne revient pas à l'onglet qui écrit). */
const RLD = { timer: 0, wait: false, stale: false, base: null, raw: null };       /* stale : une route a changé dans le stockage depuis la dernière lecture ; base : l'état lu ou écrit en dernier (pour rejouer la seule saisie en cours) */
/* Ce que le stockage portait la dernière fois que cet écran l'a lu ou écrit : sans lui, un évènement « storage » qui n'arrive pas (le navigateur ne le livre pas toujours à un cadre du shell) laisserait cet écran
   écraser, à sa prochaine écriture, ce que le Datacard Generator a écrit, ou ne pas le montrer au retour */
function rpRawNow() { try { return localStorage.getItem(KEY_STATE) + '\u0000' + localStorage.getItem(KEY_SET); } catch (e) { return null; } }       /* les deux clés : une route non active, changée par un autre outil, n'écrit que route_set_v1 */
function rpMark() { RLD.base = rpSnap(); RLD.raw = rpRawNow(); }
function rpStoredDiffers() { return rpRawNow() !== RLD.raw; }
/* L'outil redevient visible, ou reçoit le focus : si la route du stockage n'est plus celle qu'il a lue, il se relit (sans rien écrire) */
function rpFollowStore() { if (!RLD.stale && RLD.base && rpStoredDiffers()) rpReloadAfter(); }
function rpReloadAfter() { RLD.stale = true; clearTimeout(RLD.timer); RLD.timer = setTimeout(rpReload, 150); }
function rpReloadSoon() { rpReloadAfter(); }       /* l'évènement « storage » d'une route */
function rpBusy() {
  const a = document.activeElement;
  return !!a && document.hasFocus() && /^(INPUT|TEXTAREA)$/.test(a.tagName) && !a.readOnly && !a.disabled && a.type !== 'checkbox' && a.type !== 'radio' && a.type !== 'file';       /* un champ d'une fenêtre qui n'a pas le focus ne compte pas */
}
function rpSnap() { try { const o = JSON.parse(JSON.stringify(S)); delete o.ui; return o; } catch (e) { return null; } }
/* Ce que cet écran a changé depuis sa dernière lecture : réglages, et points et références (par pid : champs changés, ajoutés avec leur voisin, retirés) ; l'ordre n'est pas rejoué */
function rpDiff(base, mine) {
  const d = { set: {}, lists: {} };
  Object.keys(mine).forEach(k => { if (uiKeyOk(k) && k !== 'points' && k !== 'refs' && JSON.stringify(mine[k]) !== JSON.stringify(base[k])) d.set[k] = mine[k]; });
  ['points', 'refs'].forEach(k => {
    const b = Array.isArray(base[k]) ? base[k] : [], m = Array.isArray(mine[k]) ? mine[k] : [], bp = new Map(b.map(p => [p.pid, p])), mp = new Set(m.map(p => p.pid));
    const L = { changed: [], added: [], removed: [] };
    m.forEach((p, i) => {
      const o = bp.get(p.pid);
      if (!o) { L.added.push({ obj: p, after: i ? m[i - 1].pid : '' }); return; }
      const ch = {};
      new Set(Object.keys(p).concat(Object.keys(o))).forEach(f => { if (uiKeyOk(f) && JSON.stringify(p[f]) !== JSON.stringify(o[f])) ch[f] = p[f]; });
      if (Object.keys(ch).length) L.changed.push({ pid: p.pid, ch: ch });
    });
    b.forEach(p => { if (!mp.has(p.pid)) L.removed.push(p.pid); });
    d.lists[k] = L;
  });
  return d;
}
function rpApply(d) {
  Object.keys(d.set).forEach(k => { if (uiKeyOk(k)) S[k] = d.set[k]; });
  ['points', 'refs'].forEach(k => {
    const L = d.lists[k], list = S[k];
    L.removed.forEach(pid => { const i = list.findIndex(p => p.pid === pid); if (i >= 0) list.splice(i, 1); });
    L.changed.forEach(c => { const p = list.find(q => q.pid === c.pid); if (p) Object.keys(c.ch).forEach(f => { if (!uiKeyOk(f)) return; if (c.ch[f] === undefined) delete p[f]; else p[f] = c.ch[f]; }); });
    L.added.forEach(a => { const i = a.after ? list.findIndex(p => p.pid === a.after) : -1; list.splice(i + 1, 0, a.obj); });
  });
}
function rpMergeStale() {
  RLD.stale = false; clearTimeout(RLD.timer);
  DEP.said = '';
  const base = RLD.base, mine = rpSnap(), d = base && mine ? rpDiff(base, mine) : null;
  const kp = sel >= 0 && S.points[sel] ? S.points[sel].pid : null, kr = selR >= 0 && S.refs[selR] ? S.refs[selR].pid : null, ui = S.ui;
  loadState();
  S.ui = ui;
  const k = mpNavRead();
  if (k) S.navDisplay = k;
  if (d) rpApply(d);
  sel = kp ? S.points.findIndex(p => p.pid === kp) : -1;
  selR = kr ? S.refs.findIndex(p => p.pid === kr) : -1;
  RLD.wait = true;       /* le redessin (qui refait les champs) attend la sortie du champ, comme une relecture */
  setTimeout(() => { if (RLD.wait && !rpBusy()) rpReload(); }, 0);
}
function rpReload() {
  if (rpBusy()) { RLD.wait = true; return; }
  RLD.wait = false;
  RLD.stale = false;
  lqClose();       /* ses lignes disent des objets d'avant la relecture */
  DEP.said = '';
  const kp = sel >= 0 && S.points[sel] ? S.points[sel].pid : null, kr = selR >= 0 && S.refs[selR] ? S.refs[selR].pid : null, ui = S.ui;
  loadState();
  S.ui = ui;
  const k = mpNavRead();
  if (k) S.navDisplay = k;
  sel = kp ? S.points.findIndex(p => p.pid === kp) : -1;
  selR = kr ? S.refs.findIndex(p => p.pid === kr) : -1;
  renderAll();
}

/* Le théâtre change (les routes des autres théâtres sont masquées et gardées) : la liste de la barre, ou un fichier CombatFlite qui nomme le sien */
function setTheatre(id) {
  const wasDcs = S.ui.layer === 'dcs' || S.ui.layer === 'sat' || !!ourLayer(S.ui.layer) || isPaper(S.ui.layer);
  const changed = S.theatre !== theatreOf(id).id;
  if (changed) { coClose(); RL.pts.length = 0; rsetSwitch(theatreOf(id).id); }      /* la règle mesure sur la carte d'un théâtre : elle ne passe pas à l'autre ; les routes de l'ancien se masquent, celles du nouveau reviennent */
  S.theatre = theatreOf(id).id;
  mpTheatreWrite(S.theatre);
  persistState();
  if (changed) renderAll();
  setTheatreView();
  if (wasDcs) setBase();        /* la couche DCS ou la nôtre change avec le théâtre (ou passe en Carte DCS, ou en Topographique) */
  coastSync();
  syncAirfields();
  syncControls();
}

/* ============= UNITÉS, DISTANCES, CAPS ============= */
/* La déclinaison : calculée (le modèle de DCS, à l'année de la route) ou saisie ; seul le cap magnétique en a besoin */
function navIsMag() { return S.navDisplay.ref === 'mag' && (S.navDisplay.mode === 'calc' || parseDecl(S.navDisplay.decl) != null); }
function navIsCalc() { return S.navDisplay.ref === 'mag' && S.navDisplay.mode === 'calc'; }
/* L'année de la route et sa source : la mission de HQ (même théâtre), la date reçue avec la route active (paquet, mission de HQ), la saisie, ou 1985 */
function navYear() { return magYearSource(S.theatre, S.navDisplay.year, S.navDisplay.force, activeRouteDate()); }
/* La ligne de la mission d'HQ (mission_line_block.py) : le théâtre courant, la src de navYear() et si la déclinaison est employée (cap magnétique, mode calculé) ; sans elle, la src n'est pas lue */
function rpMissionLine() { const calc = navIsCalc(); return { theatre: S.theatre, src: calc ? navYear().src : '', calc: calc }; }
/* La déclinaison (°, + vers l'Est) au point p, ou null en cap vrai ; ys : l'année déjà lue, sinon elle se lit ici */
function declAt(p, ys) {
  if (S.navDisplay.ref !== 'mag') return null;
  if (S.navDisplay.mode === 'calc') return magVar(p.lat, p.lon, (ys || navYear()).y);
  return parseDecl(S.navDisplay.decl);
}
/* Une déclinaison au dixième : signe − (U+2212) ou +, virgule en FR, aucun signe pour 0,0 */
function fmtVar(v) {
  const r = Math.round(v * 10) / 10;
  if (r === 0) return decimal('0.0');
  return (r < 0 ? '\u2212' : '+') + decimal(Math.abs(r).toFixed(1));
}

function decimal(s) { return CURRENT_LANG === 'fr' ? s.replace('.', ',') : s; }

/* Une décimale sous 100, entier au-delà ; virgule en FR ; suffixe km ou NM */
function fmtDist(km) {
  const nm = S.units.distance === 'nm';
  const v = nm ? km / NM_KM : km;
  const r = Math.round(v * 10) / 10;
  const txt = r < 100 ? r.toFixed(1) : String(Math.round(v));
  return decimal(txt) + ' ' + t(nm ? 'u.nm' : 'u.km');
}

/* Altitude (mètres) → entier dans l'unité choisie */
function altValue(m) { return Math.round(S.units.altitude === 'ft' ? m / FT_M : m); }
function altText(p) { return altValue(p.alt) + ' ' + t(S.units.altitude === 'ft' ? 'u.ft' : 'u.m') + ' ' + t('refl.' + p.altRef); }

/* Cap (vrai = cap grille, depuis le nord de la grille du théâtre ; ou magnétique = cap grille − déclinaison du point de départ) et distance (grand cercle) d'une branche */
function legInfo(a, b, ys) {
  const L = legCalc(a, b);
  const g = gridBrg(S.theatre, a, b);
  const d = declAt(a, ys);
  const brg = d == null ? g : (((g - d) % 360) + 360) % 360;
  return { cap: fmtHdg(brg), km: L.km };
}

/* ============= VITESSE SOL ET TEMPS ============= */
function r4(v) { return Math.round(v * 1e4) / 1e4; }

/* À la seconde la plus proche (0,5 s vers le haut) */
function secRound(s) { return Math.floor(s + 0.5); }
/* Temps de branche : MM:SS (minutes sur deux chiffres au moins) */
function fmtEte(s) { const n = secRound(s); return pad2(Math.floor(n / 60)) + ':' + pad2(n % 60); }
/* Temps écoulé : HH+MM+SS */
function fmtElapsed(s) { const n = secRound(s); return pad2(Math.floor(n / 3600)) + '+' + pad2(Math.floor(n / 60) % 60) + '+' + pad2(n % 60); }

/* km/h → entier dans l'unité affichée (km/h, ou kt quand la distance est en NM) */
function speedDisp(kmh) { return Math.round(S.units.distance === 'nm' ? kmh / NM_KM : kmh); }
function speedText(kmh) { return kmh === null ? '\u2014' : speedDisp(kmh) + ' ' + t(S.units.distance === 'nm' ? 'u.kt' : 'u.kmh'); }       /* null : une branche en erreur, sans vitesse */
/* Une heure ou un temps écoulé absent (null : le point n'est pas atteint) se lit « — » */
function clockText(sec) { return sec === null ? '\u2014' : rtmClock(sec); }
function elapsedText(sec) { return sec === null ? '\u2014' : fmtElapsed(sec); }
function eteText(lg) { return lg.err ? '\u2014' : fmtEte(lg.sec); }
/* Une saisie de vitesse (unité affichée) → km/h ; null si elle est hors règle (entier de 1 à 2 000) */
function readSpeed(s) {
  const v = readNum(s);
  if (v == null) return null;
  const n = Math.round(v);
  if (n < 1 || n > GS_MAX_IN) return null;
  return S.units.distance === 'nm' ? r4(n * NM_KM) : n;
}

/* plain : l'export (l'heure seule, sans cadenas ni couleur) ; la saisie d'une heure vit dans l'onglet Route (PTT) */
const TMX = { plain: false };
/* La saisie d'une heure sous un point (onglet Route) : i, le point dont le champ est en cours de frappe (-1 : aucun) ; dirty : une frappe a eu lieu depuis la dernière validation */
const PTT = { i: -1, dirty: false };

/* Le minutage de la route : par branche (cap, distance, vitesse, durée non arrondie en secondes) et temps écoulé à chaque point
   (somme non arrondie des durées qui précèdent) */
function timing() {
  const pts = S.points, legs = [null];
  const ys = navIsCalc() ? navYear() : null;
  const T = rtmCompute(pts, S.groundSpeed, S.speedMargin);       /* les temps viennent du bloc commun (route_timing_block.py), les mêmes qu'au Datacard Generator */
  for (let i = 1; i < pts.length; i++) {
    const l = legInfo(pts[i - 1], pts[i], ys);
    legs.push({ cap: l.cap, km: T.legs[i].km, v: T.legs[i].v, sec: T.legs[i].sec, err: T.legs[i].err === true, auto: T.legs[i].auto === true, v0: T.legs[i].v0 });
  }
  return { legs: legs, el: T.el, km: T.km, sec: T.sec, h: T };
}

/* ============= CALQUES COMBATFLITE : MODÈLE dcs-layers-v1, LECTURE DU .cf, STOCKAGE ============= */
/* Les calques vivent à part de la route : sous route_layers_v1, jamais dans route_state_v1. Un calque :
   { id, name, visible, source: { kind: 'combatflite' | 'drawn', file }, items: [ … ] } ; six types d'objets (longueurs en NM, angles en degrés
   vrais, opacités de 0 à 1) — le dessin du lot suivant édite ce même modèle. */
let CF_LAYERS = [];

function cfRandId() {
  try { if (window.crypto && typeof window.crypto.randomUUID === 'function') return window.crypto.randomUUID(); } catch (e) { /* repli ci-dessous */ }
  return 'cf-' + Math.random().toString(36).slice(2, 12) + Date.now().toString(36);
}

function cfNum(v) { return (typeof v === 'number' && isFinite(v)) ? v : null; }
function cfLat(v) { const n = cfNum(v); return (n != null && Math.abs(n) <= 90) ? n : null; }
function cfLon(v) { const n = cfNum(v); return (n != null && Math.abs(n) <= 180) ? n : null; }
function cfColor(v, d) { return (typeof v === 'string' && /^#[0-9a-fA-F]{6}$/.test(v)) ? v.toLowerCase() : d; }
function cfOpa(v, d) { const n = cfNum(v); return n == null ? d : Math.max(0, Math.min(1, n)); }
function cfPos(v, d, max) { const n = cfNum(v); return (n != null && n > 0) ? Math.min(n, max) : d; }
function cfInt(v, d, max) { const n = cfNum(v); return n == null ? d : Math.max(1, Math.min(max, Math.round(n))); }
function cfPick(v, list, d) { return list.indexOf(v) !== -1 ? v : d; }

/* Un objet lu (fichier JSON, stockage, ou objet brut du .cf) → l'objet du modèle, dans l'ordre des champs du cadrage ; null s'il est
   illisible : type inconnu, une coordonnée qui n'est pas un nombre dans les bornes, une zone de moins de 2 points, une taille absente.
   Les champs facultatifs (author, note, time, links, images, tasks, labels : cfItemExtra) s'écrivent après les champs ci-dessous, et seulement s'ils sont lus : un objet qui n'en porte pas
   s'enregistre à l'octet comme avant. */
function cfItem(src) {
  const o = cfItemCore(src);
  if (o) cfItemExtra(o, src);
  return o;
}

/* La date lisible d'un texte (Date.parse fini) : le texte tel quel, sinon '' */
function cfDateText(v) { return (typeof v === 'string' && isFinite(Date.parse(v))) ? v : ''; }

/* Les champs facultatifs d'un objet (calque Battleground), posés sur l'objet du modèle dans cet ordre : author, note, time, links, images, tasks, labels ; tout autre champ est ignoré.
   Le point a déjà sa note (toujours) : elle garde sa place. */
function cfItemExtra(o, src) {
  if (typeof src.author === 'string' && src.author.trim() !== '') o.author = src.author.trim().slice(0, CF_AUTHOR_MAX);
  if (o.type !== 'point' && typeof src.note === 'string' && src.note.trim() !== '') o.note = src.note;
  const tm = cfDateText(src.time);
  if (tm !== '') o.time = tm;
  if (Array.isArray(src.links)) {
    const ln = src.links.filter(u => typeof u === 'string' && u.indexOf('https://') === 0).slice(0, CF_LINKS_MAX);
    if (ln.length) o.links = ln;
  }
  if (Array.isArray(src.images)) {                 /* { sha256, type, url } : on filtre (sha256 de 64 hex lu sans casse et gardé en minuscules, type d'image de la liste, url égale au chemin exact de la Ready Room pour ce sha256 ; la première entrée d'un sha256 seule), puis on coupe à 10, l'ordre gardé */
    const im = [], seen = {};
    src.images.forEach(x => {
      if (im.length >= CF_IMAGES_MAX || !x || typeof x !== 'object' || Array.isArray(x) || typeof x.sha256 !== 'string' || !/^[0-9a-f]{64}$/i.test(x.sha256)) return;
      const sha = x.sha256.toLowerCase();
      if (CF_IMG_TYPES.indexOf(x.type) === -1 || x.url !== CF_IMG_PATH + sha || seen[sha]) return;
      seen[sha] = true;
      im.push({ sha256: sha, type: x.type, url: x.url });
    });
    if (im.length) o.images = im;
  }
  if (o.type === 'point' && Array.isArray(src.tasks)) {
    const tk = [];
    src.tasks.forEach(k => {
      if (tk.length >= CF_TASKS_MAX || !k || typeof k !== 'object' || Array.isArray(k) || typeof k.title !== 'string' || k.title.trim() === '') return;
      const n = cfNum(k.slots);
      tk.push({ title: k.title, slots: n == null ? 0 : Math.max(0, Math.round(n)), note: str(k.note), status: str(k.status) });
    });
    if (tk.length) o.tasks = tk;
  }
  if (o.type === 'zone' && Array.isArray(src.labels)) {
    const lb = src.labels.slice(0, o.points.length).map(x => (typeof x === 'string' ? x : ''));
    if (lb.some(x => x.trim() !== '')) o.labels = lb;
  }
}

function cfItemCore(src) {
  if (!src || typeof src !== 'object' || Array.isArray(src) || CF_ITEM_TYPES.indexOf(src.type) === -1) return null;
  const type = src.type;
  const id = (typeof src.id === 'string' && src.id !== '') ? src.id : cfRandId();
  const name = str(src.name);
  if (type === 'zone') {
    if (!Array.isArray(src.points)) return null;
    const pts = [];
    for (let i = 0; i < src.points.length; i++) {
      const p = src.points[i];
      if (!Array.isArray(p)) return null;
      const la = cfLat(p[0]), lo = cfLon(p[1]);
      if (la == null || lo == null) return null;
      pts.push([la, lo]);
    }
    if (pts.length < 2) return null;
    return { id: id, type: type, name: name, kind: cfPick(src.kind, CF_ZONE_KINDS, 'lines'), points: pts, closed: src.closed === true, filled: src.filled === true,
      widthNm: cfPos(src.widthNm, 5, 1000), color: cfColor(src.color, '#000000'), lineOpacity: cfOpa(src.lineOpacity, 1), fillOpacity: cfOpa(src.fillOpacity, 0.5),
      lineWidth: cfPos(src.lineWidth, 2, 30), dash: cfPick(src.dash, CF_DASHES, 'solid') };
  }
  const lat = cfLat(src.lat), lon = cfLon(src.lon);
  if (lat == null || lon == null) return null;
  if (type === 'circle') {
    const r = cfPos(src.radiusNm, 0, 100000);
    if (!(r > 0)) return null;
    return { id: id, type: type, name: name, lat: lat, lon: lon, radiusNm: r, filled: src.filled === true, color: cfColor(src.color, '#000000'),
      lineOpacity: cfOpa(src.lineOpacity, 1), fillOpacity: cfOpa(src.fillOpacity, 0.5), lineWidth: cfPos(src.lineWidth, 2, 30), dash: cfPick(src.dash, CF_DASHES, 'solid'),
      maxAlt: str(src.maxAlt), showName: src.showName === true };
  }
  if (type === 'orbit') {
    const lat2 = cfLat(src.lat2), lon2 = cfLon(src.lon2);
    if (lat2 == null || lon2 == null) return null;
    let brg = cfNum(src.brg);
    if (brg == null) brg = legCalc({ lat: lat2, lon: lon2 }, { lat: lat, lon: lon }).brg;
    return { id: id, type: type, name: name, lat: lat, lon: lon, lat2: lat2, lon2: lon2, brg: brg, widthNm: cfPos(src.widthNm, 10, 1000), clockwise: src.clockwise === true,
      kind: str(src.kind), minAlt: str(src.minAlt), maxAlt: str(src.maxAlt), frq: str(src.frq), color: cfColor(src.color, '#000000') };
  }
  if (type === 'box') {
    const brg = cfNum(src.brg), len = cfPos(src.lengthNm, 0, 100000), wid = cfPos(src.widthNm, 0, 100000);
    if (brg == null || !(len > 0) || !(wid > 0)) return null;
    return { id: id, type: type, name: name, lat: lat, lon: lon, brg: brg, lengthNm: len, widthNm: wid, gridH: cfInt(src.gridH, 1, 100), gridV: cfInt(src.gridV, 1, 100),
      showGrid: src.showGrid === true, kind: str(src.kind), minAlt: str(src.minAlt), maxAlt: str(src.maxAlt), color: cfColor(src.color, '#000000'),
      lineWidth: cfPos(src.lineWidth, 2, 30), filled: src.filled === true, fillOpacity: cfOpa(src.fillOpacity, 0.5) };
  }
  if (type === 'point') {
    return { id: id, type: type, name: name, lat: lat, lon: lon, kind: cfPick(src.kind, CF_POINT_KINDS.concat(CF_POINT_KINDS_READ), 'other'), note: str(src.note), color: cfColor(src.color, '#000000') };
  }
  if (type === 'symbol') {
    if (typeof src.sidc !== 'string' || !CF_SIDC_RE.test(src.sidc)) return null;
    return Object.assign({ id: id, type: type, name: name, lat: lat, lon: lon, sidc: src.sidc, style: cfPick(src.style, ['fill', 'line'], 'fill'), size: cfPick(src.size, ['s', 'm', 'l'], 'm'),
      formation: str(src.formation) }, (typeof src.threat === 'string' && THR_ID_RE.test(src.threat)) ? { threat: src.threat } : {});       /* « threat » : le système d'un symbole ennemi SAM, AAA ou Radar, s'il est lisible */
  }
  return { id: id, type: type, name: name, lat: lat, lon: lon, text: typeof src.text === 'string' ? src.text : '', bg: cfColor(src.bg, '#ffffff'), fg: cfColor(src.fg, '#000000'),
    size: cfPos(src.size, 40, 400), bold: src.bold === true, border: src.border === true, filled: src.filled === true };
}

/* Un calque lu → le calque du modèle ; null s'il est illisible (pas un objet, pas de tableau d'objets) ; ses objets illisibles sont écartés */
function cfLayer(src) {
  if (!src || typeof src !== 'object' || Array.isArray(src) || !Array.isArray(src.items)) return null;
  const items = [];
  const so = (src.source && typeof src.source === 'object' && !Array.isArray(src.source)) ? src.source : {};
  src.items.forEach(it => { const o = cfItem(it); if (o) { if (so.kind !== 'battleground') delete o.images; items.push(o); } });       /* les images ne vont qu'avec un calque Battleground : jamais dans un calque dessiné */
  return { id: (typeof src.id === 'string' && src.id !== '') ? src.id : cfRandId(), name: str(src.name), visible: src.visible !== false,
    source: so.kind === 'drawn' ? { kind: 'drawn', file: '' } : (so.kind === 'battleground' ? { kind: 'battleground', file: '', server: str(so.server), updated: cfDateText(so.updated) }
      : { kind: 'combatflite', file: str(so.file) }), items: items };
}

/* Des calques s'ajoutent aux calques présents ; un calque de même id remplace le sien, à sa place */
function cfMerge(list) {
  list.forEach(l => {
    const k = CF_LAYERS.findIndex(x => x.id === l.id);
    if (k >= 0) CF_LAYERS[k] = l; else CF_LAYERS.push(l);
  });
}

/* Le calque Battleground vit en mémoire seulement : jamais écrit, relu de nulle part que du serveur (ou d'un fichier ouvert) */
function cfIsBg(l) { return l.source.kind === 'battleground'; }

function persistLayers() {
  try { const raw = JSON.stringify({ format: LAYERS_FORMAT, layers: CF_LAYERS.filter(l => !cfIsBg(l)) }); localStorage.setItem(KEY_LAYERS, raw); RCU.layers = raw; return true; }
  catch (e) { showToast(t('err.layersQuota'), { type: 'err' }); return false; }     /* les calques restent en mémoire */
}

/* Les calques se relisent du stockage ; ceux du Battleground, qui n'y sont jamais, restent en mémoire, à leur place */
function loadLayers() {
  const kept = [];
  CF_LAYERS.forEach((l, i) => { if (cfIsBg(l)) kept.push([i, l]); });
  CF_LAYERS = [];
  try {
    const raw = localStorage.getItem(KEY_LAYERS);
    if (raw) {
      const o = JSON.parse(raw);
      if (o && typeof o === 'object' && o.format === LAYERS_FORMAT && Array.isArray(o.layers)) cfMerge(o.layers.map(cfLayer).filter(l => l && !cfIsBg(l)));
    }
  } catch (e) { CF_LAYERS = []; }
  kept.forEach(k => CF_LAYERS.splice(Math.min(k[0], CF_LAYERS.length), 0, k[1]));
}

/* ---- Le zip d'un .cf : répertoire central, entrée « mission.xml » (sans casse), méthode 0 (stockée) ou 8 (deflate) ---- */
function zipIsZip(bytes) { return bytes.length >= 2 && bytes[0] === 0x50 && bytes[1] === 0x4B; }

/* → { method, data, size } ; null si le zip est tronqué, chiffré, sans l'entrée voulue : « mission.xml » (sans casse) par défaut, ou le nom exact donné (« package.json » à la racine) */
function zipFindEntry(b, want) {
  const n = b.length;
  if (n < 22) return null;
  const dv = new DataView(b.buffer, b.byteOffset, b.byteLength);
  let e = -1;
  for (let i = n - 22; i >= 0 && i >= n - 22 - 65535; i--) if (dv.getUint32(i, true) === 0x06054b50) { e = i; break; }
  if (e < 0) return null;
  const count = dv.getUint16(e + 10, true), cdSize = dv.getUint32(e + 12, true), cdOff = dv.getUint32(e + 16, true);
  if (cdOff + cdSize > e) return null;
  let p = cdOff;
  for (let k = 0; k < count; k++) {
    if (p + 46 > n || dv.getUint32(p, true) !== 0x02014b50) return null;
    const flags = dv.getUint16(p + 8, true), method = dv.getUint16(p + 10, true), csz = dv.getUint32(p + 20, true), usz = dv.getUint32(p + 24, true);
    const nl = dv.getUint16(p + 28, true), xl = dv.getUint16(p + 30, true), cl = dv.getUint16(p + 32, true), lho = dv.getUint32(p + 42, true);
    if (p + 46 + nl > n) return null;
    const name = new TextDecoder('utf-8').decode(b.subarray(p + 46, p + 46 + nl));
    if (want ? name === want : name.toLowerCase() === 'mission.xml') {
      if ((flags & 1) || lho + 30 > n || dv.getUint32(lho, true) !== 0x04034b50) return null;
      const start = lho + 30 + dv.getUint16(lho + 26, true) + dv.getUint16(lho + 28, true);
      if (start + csz > n || usz > 64 * 1048576) return null;
      return { method: method, data: b.subarray(start, start + csz), size: usz };
    }
    p += 46 + nl + xl + cl;
  }
  return null;
}

async function zipInflate(ent) {
  if (ent.method === 0) return ent.data;
  if (ent.method !== 8) throw new Error('cf');
  const buf = await new Response(new Blob([ent.data]).stream().pipeThrough(new DecompressionStream('deflate-raw'))).arrayBuffer();
  return new Uint8Array(buf);
}

/* ---- Le XML de CombatFlite ---- */
function cfKid(el, name) { for (let c = el.firstElementChild; c; c = c.nextElementSibling) if (c.nodeName === name) return c; return null; }
function cfKids(el, name) { const out = []; for (let c = el.firstElementChild; c; c = c.nextElementSibling) if (c.nodeName === name) out.push(c); return out; }
function cfS(el, name) { const k = cfKid(el, name); return k ? k.textContent.trim() : ''; }
function cfN(el, name) { const s = cfS(el, name); if (s === '') return null; const n = Number(s); return isFinite(n) ? n : null; }
function cfB(el, name) { return cfS(el, name).toLowerCase() === 'true'; }
/* un entier ARGB signé (-16776961) → #rrggbb des 24 bits bas, en minuscules ; l'alpha est ignoré */
function cfArgb(el, name) { const n = cfN(el, name); return n == null ? null : '#' + ((n & 0xFFFFFF) >>> 0).toString(16).padStart(6, '0'); }
/* une opacité de 0 à 255 → 0 à 1 */
function cfOp(el, name) { const n = cfN(el, name); return n == null ? null : n / 255; }
function cfDashOf(s) { const l = s.toLowerCase(); return l === 'dot' ? 'dot' : (l === 'dash' ? 'dash' : 'solid'); }

function cfRawZone(el) {
  const pts = [];
  const pp = cfKid(el, 'Polypoints');
  if (pp) cfKids(pp, 'Polypoint').forEach(q => { pts.push([cfN(q, 'Lat'), cfN(q, 'Lon')]); });
  return { id: cfS(el, 'Tag'), type: 'zone', name: cfS(el, 'Name'), kind: cfS(el, 'Type').toLowerCase(), points: pts, closed: cfB(el, 'Closed'), filled: cfB(el, 'Filled'),
    widthNm: cfN(el, 'CorridorWidth'), color: cfArgb(el, 'Color'), lineOpacity: cfOp(el, 'LineOpacity'), fillOpacity: cfOp(el, 'FillOpacity'),
    lineWidth: cfN(el, 'LineThickness'), dash: cfDashOf(cfS(el, 'LineStyle')) };
}
function cfRawCircle(el) {
  return { id: cfS(el, 'Tag'), type: 'circle', name: cfS(el, 'Name'), lat: cfN(el, 'Lat'), lon: cfN(el, 'Lon'), radiusNm: cfN(el, 'Radius'), filled: cfB(el, 'Filled'),
    color: cfArgb(el, 'Color'), lineOpacity: cfOp(el, 'LineOpacity'), fillOpacity: cfOp(el, 'FillOpacity'), lineWidth: cfN(el, 'LineThickness'), dash: cfDashOf(cfS(el, 'LineStyle')),
    maxAlt: cfS(el, 'MaxAlt'), showName: cfB(el, 'ShowCenterLabel') };
}
function cfRawOrbit(el) {
  return { id: cfS(el, 'Tag'), type: 'orbit', name: cfS(el, 'Name'), lat: cfN(el, 'Lat'), lon: cfN(el, 'Lon'), lat2: cfN(el, 'Lat2'), lon2: cfN(el, 'Lon2'), brg: cfN(el, 'Brg'),
    widthNm: cfN(el, 'Width'), clockwise: cfB(el, 'Clockwise'), kind: cfS(el, 'Type'), minAlt: cfS(el, 'MinAlt'), maxAlt: cfS(el, 'MaxAlt'), frq: cfS(el, 'Frq'), color: cfArgb(el, 'Color') };
}
function cfRawBox(el) {
  return { id: cfS(el, 'Tag'), type: 'box', name: cfS(el, 'Name'), lat: cfN(el, 'Lat'), lon: cfN(el, 'Lon'), brg: cfN(el, 'Brg'), lengthNm: cfN(el, 'Length'), widthNm: cfN(el, 'Width'),
    gridH: cfN(el, 'GRGHorizontalSegments'), gridV: cfN(el, 'GRGVerticalSegments'), showGrid: cfB(el, 'ShowGRGLines'), kind: cfS(el, 'Type'), minAlt: cfS(el, 'MinAlt'), maxAlt: cfS(el, 'MaxAlt'),
    color: cfArgb(el, 'Color'), lineWidth: cfN(el, 'LineThickness'), filled: cfB(el, 'Filled'), fillOpacity: cfOp(el, 'FillOpacity') };
}
function cfRawPoint(el) {
  const k = cfS(el, 'Type').toLowerCase();
  return { id: cfS(el, 'Tag'), type: 'point', name: cfS(el, 'Name'), lat: cfN(el, 'Lat'), lon: cfN(el, 'Lon'),
    kind: k === 'target' ? 'target' : (k === 'dmpi' ? 'dmpi' : (k === 'exit pt' ? 'exit' : (k === 'lz' ? 'lz' : 'other'))),
    note: cfS(el, 'Comment'), color: cfArgb(el, 'Color') };
}
function cfRawText(el) {
  const k = cfKid(el, 'Text');
  return { id: cfS(el, 'Tag'), type: 'text', name: cfS(el, 'Name'), lat: cfN(el, 'Lat'), lon: cfN(el, 'Lon'), text: k ? k.textContent : '', bg: cfArgb(el, 'BackColor'), fg: cfArgb(el, 'ForeColor'),
    size: cfN(el, 'FontSize'), bold: cfB(el, 'Bold'), border: cfB(el, 'Border'), filled: cfB(el, 'Filled') };
}

const CF_GROUPS = [['Polygons', 'Polygon', cfRawZone], ['Circles', 'Circle', cfRawCircle], ['Orbits', 'Orbit', cfRawOrbit],
  ['AORs', 'AOR', cfRawBox], ['RefPoints', 'RefPoint', cfRawPoint], ['ITBs', 'ITB', cfRawText]];

/* La racine « Mission » → { theatre, layers, pre } : un calque par « Airspace », dans l'ordre du fichier ; pre[k] : le calque k est pré-coché
   (au moins un de ses objets porte Enabled à True) */
function cfParseMission(root, fileName) {
  const layers = [], pre = [];
  cfKids(root, 'Airspace').forEach(a => {
    const raw = [];
    let enabled = false;
    CF_GROUPS.forEach(g => {
      const box = cfKid(a, g[0]);
      if (!box) return;
      cfKids(box, g[1]).forEach(el => { if (cfB(el, 'Enabled')) enabled = true; raw.push(g[2](el)); });
    });
    const l = cfLayer({ id: cfS(a, 'Tag'), name: cfS(a, 'Name'), visible: true, source: { kind: 'combatflite', file: fileName }, items: raw });
    if (l) { layers.push(l); pre.push(enabled); }
  });
  return { theatre: cfS(root, 'Theater'), layers: layers, pre: pre };
}

/* Les octets d'un .cf → { theatre, layers, pre } ; lève 'nods' sans DecompressionStream, 'cf' pour un fichier non reconnu */
async function cfRead(bytes, fileName) {
  const ent = zipFindEntry(bytes);
  if (!ent) throw new Error('cf');
  if (ent.method === 8 && typeof DecompressionStream !== 'function') throw new Error('nods');
  const xml = await zipInflate(ent);
  const doc = new DOMParser().parseFromString(new TextDecoder('utf-8').decode(xml), 'application/xml');
  const root = doc.documentElement;
  if (!root || root.nodeName !== 'Mission' || doc.getElementsByTagName('parsererror').length) throw new Error('cf');
  return cfParseMission(root, fileName);
}

/* Le théâtre que nomme un .cf : son identifiant dans le Route Planner (sans casse), sinon '' */
function cfTheatreId(raw) {
  const low = String(raw == null ? '' : raw).trim().toLowerCase();
  for (let i = 0; i < THEATRES.length; i++) if (THEATRES[i].id.toLowerCase() === low) return THEATRES[i].id;
  return '';
}

/* « 8 zones · 3 points · 1 boîte · 1 texte » ; « vide » sans objet */
function cfCounts(items) {
  const c = {};
  items.forEach(i => { c[i.type] = (c[i.type] || 0) + 1; });
  const parts = CF_COUNT_ORDER.filter(k => c[k]).map(k => t('cf.n.' + k + (c[k] === 1 ? '.1' : '.n'), { n: c[k] }));
  return parts.length ? parts.join(' · ') : t('cf.empty');
}

/* ============= CARTE ============= */
let map = null;
let routeGroup = null;
let othersGroup = null;        /* les autres routes, en gris, sous la route active */
let decorGroup = null;        /* traits des minutes, chiffres, boîtes de branche, étiquettes « cap · distance » */
let ptMarkers = [];           /* les marqueurs des points de la route, dans l'ordre */
let refGroup = null;
let placesLayer = null;
let afLayer = null;
let afKey = '';
let tapCtl = null;
let linePair = null;
let gridCanvas = null;
let gridQueued = false;
let pendingView = null;
let mapCreated = false;

let baseLayers = [];
let baseGen = 0;
let tileOk = 0, tileErr = 0, tileTimer = null, timerElapsed = false;
let inFallback = false;
let fbReason = '';           /* pourquoi le fond est replié : 'offline', 'timeout' ou 'error' (rien hors du repli) */

function displayLayer() { return inFallback ? 'grid' : S.ui.layer; }

function mapSized() { const s = map.getSize(); return s.x > 0 && s.y > 0; }

/* Une vue à appliquer ; différée tant que le conteneur n'a pas de taille (module caché par le shell, ou, au téléphone, un onglet du panneau ouvert) ; at : le centre qu'elle donnera (rpCentre) */
function applyView(fn, at) {
  if (rpPhone() ? spSized() : mapSized()) { pendingView = null; fn(); }
  else { fn.at = at; pendingView = fn; }
}
/* Le centre de la carte ; carte cachée par un onglet du panneau, celui qu'elle montrera à son retour */
function rpCentre() {
  if (!rpPhone() || spSized()) return map.getCenter();
  const c = pendingView ? pendingView.at : (SP.hold || SP.view || {}).c;
  return c ? L.latLng(c) : map.getCenter();
}

function setTheatreView() {
  const th = theatreOf(S.theatre);
  applyView(() => map.setView(th.c, th.z, { animate: false }), th.c);
}

function frameRoute() {
  const pts = S.points.concat(S.refs);
  if (!pts.length) { setTheatreView(); return; }
  applyView(() => {
    if (pts.length === 1) { map.setView([pts[0].lat, pts[0].lon], 11, { animate: false }); return; }
    map.fitBounds(L.latLngBounds(pts.map(p => [p.lat, p.lon])).pad(0.25), { animate: false, maxZoom: 15 });
  }, L.latLngBounds(pts.map(p => [p.lat, p.lon])).getCenter());
}

function ownTilesOf(id) { const o = Object.prototype.hasOwnProperty.call(THEATRE_TILES, S.theatre) ? THEATRE_TILES[S.theatre] : null; return o && (id === 'dcs' || id === 'sat') ? o[id === 'dcs' ? 'alt' : 'sat'] : null; }
/* Le fond d'un théâtre à nous ; « Carte DCS » : rien tant que notre serveur est muet (OWN.down), ce sont alors les couches d'Olympus (tileLayersFor) */
function theatreTiles(id) { return id === 'dcs' && OWN.down ? null : ownTilesOf(id); }
function attrText(id) { if (isPaper(id)) return t('attr.papier', { m: paperMention(id) }); if (theatreTiles(id)) return t('attr.dcs.ed'); return id === 'grid' ? '' : t('attr.' + id); }

/* Nos tuiles, leur édition et leurs passages (contrat dcs-tiles-layer-v1 : PUBLIC_TILES + « <couche>-<théâtre>/tuiles.json »). Pour un fond de THEATRE_TILES, le fichier est lu une fois par ouverture et par couche, au premier
   setBase() qui la demande (fetch, cache: 'no-cache' : l'ETag est revalidé) ; un échec ne se garde pas (le fond suivant relit), et peut faire dire notre serveur muet (OWN). Il donne l'édition (?e=<édition> dans l'adresse des tuiles : le cache saute quand elles changent) et
   les passages, du plus large au plus fin : une couche Leaflet par passage. Avant la lecture, ou si elle échoue ou que le fichier n'est pas valide, la couche d'aujourd'hui (THEATRE_TILES) reste, sans ?e= et sans rien dire.
   Quand le fichier arrive et que ce fond est toujours posé, les couches sont refaites (setBase) ; la vue ne bouge pas. C'est le seul accès au réseau ajouté : une requête par couche et par session, tant que le serveur répond et que ses tuiles arrivent. */
const OT_FORMAT = 'dcs-tiles-layer-v1';
const OT = { got: new Map(), asked: new Map(), late: '' };        /* dossier de la couche → le fichier lu et valide ; dossier → la demande en cours (son heure, son abandon) ; late : le dossier dont les couches attendent la fin d'un export */
function ownTilesDir(own) { return own.path.split('/')[0]; }
function ownTilesExt(own) { const m = /\.([a-z0-9]+)$/.exec(own.path); return m ? m[1] : ''; }
function ownTilesInt(v) { return typeof v === 'number' && Number.isInteger(v) && v >= 0 && v <= 22; }
function ownTilesNum(v, lo, hi) { return typeof v === 'number' && isFinite(v) && v >= lo && v <= hi; }
/* Un rectangle [[sud, ouest], [nord, est]] (celui de bounds, ou une zone) : sa copie, ou null s'il n'est pas valide (deux coins de deux nombres, latitudes -90…90, longitudes -180…180, sud < nord, ouest < est) */
function ownTilesRect(b) {
  if (!Array.isArray(b) || b.length !== 2 || !Array.isArray(b[0]) || !Array.isArray(b[1]) || b[0].length !== 2 || b[1].length !== 2) return null;
  if (!ownTilesNum(b[0][0], -90, 90) || !ownTilesNum(b[1][0], -90, 90) || !ownTilesNum(b[0][1], -180, 180) || !ownTilesNum(b[1][1], -180, 180)) return null;
  if (!(b[0][0] < b[1][0]) || !(b[0][1] < b[1][1])) return null;
  return [[b[0][0], b[0][1]], [b[1][0], b[1][1]]];
}
/* Le fichier lu, nettoyé ({ edition, passages: [{ minNativeZoom, maxNativeZoom, bounds, zones? }] }), ou null s'il n'est pas valide ; un champ inconnu s'ignore.
   zones (facultatif, d'un passage) : les rectangles réellement capturés, un tableau non vide de rectangles écrits comme bounds ; un seul défaut rend tout le fichier non valide ; absent, l'objet nettoyé n'a pas de clé zones */
function ownTilesClean(j, own) {
  if (!j || typeof j !== 'object' || Array.isArray(j) || j.format !== OT_FORMAT) return null;
  if (typeof j.edition !== 'string' || !/^\d{8}(-[a-z])?$/.test(j.edition)) return null;
  if (j.ext !== ownTilesExt(own)) return null;
  if (!Array.isArray(j.passages) || !j.passages.length) return null;
  const out = [];
  for (let i = 0; i < j.passages.length; i++) {
    const ps = j.passages[i];
    if (!ps || typeof ps !== 'object' || Array.isArray(ps)) return null;
    if (!ownTilesInt(ps.minNativeZoom) || !ownTilesInt(ps.maxNativeZoom) || ps.minNativeZoom > ps.maxNativeZoom) return null;
    const bounds = ownTilesRect(ps.bounds);
    if (!bounds) return null;
    let zones = null;
    if (Object.prototype.hasOwnProperty.call(ps, 'zones')) {
      if (!Array.isArray(ps.zones) || !ps.zones.length) return null;
      zones = [];
      for (let k = 0; k < ps.zones.length; k++) { const z = ownTilesRect(ps.zones[k]); if (!z) return null; zones.push(z); }
    }
    if (out.length && ps.minNativeZoom <= out[out.length - 1].maxNativeZoom) return null;       /* du plus large au plus fin, sans niveaux natifs qui se chevauchent */
    const o = { minNativeZoom: ps.minNativeZoom, maxNativeZoom: ps.maxNativeZoom, bounds: bounds };
    if (zones) o.zones = zones;
    out.push(o);
  }
  return { edition: j.edition, passages: out };
}
/* Notre serveur répond-il ? Il est dit muet quand tuiles.json échoue (réseau, ou statut 500 et plus) et qu'une tuile a échoué aussi, ou quand rien n'arrive en OWN_WAIT_MS ; jamais si quelque chose est arrivé de lui depuis la
   demande (une de nos tuiles, ou une réponse sous 500 : un 404 ou un 429 disent qu'il vit, un trou de la couche reste un trou). Muet : « Carte DCS » d'un théâtre à nous prend les couches d'Olympus (tileLayersFor) ;
   tuiles.json est redemandé au fond choisi à nouveau, à un changement de théâtre et toutes les cinq minutes, et toute réponse rend nos tuiles. */
const OWN_WAIT_MS = 4000, OWN_FAIL_MAX = 8, OWN_RETRY_MS = 300000;       /* OWN_WAIT_MS sous FALLBACK_MS : Olympus se pose avant la pastille de grille */
/* down : muet ; spec : la couche demandée en dernier ; failed : l'heure de la demande qui vient d'échouer (-1 : aucune) ; err : tuiles en erreur depuis la dernière demande ; run : tuiles en erreur de suite ;
   heard : dernière fois que notre serveur a donné quelque chose ; wait : l'attente d'une tuile ; retry : la redemande toutes les cinq minutes */
const OWN = { down: false, spec: null, failed: -1, err: 0, run: 0, heard: -1, wait: 0, retry: 0 };
/* Notre serveur devient muet, ou répond de nouveau : la « Carte DCS » posée d'un théâtre à nous change de couches */
function ownTilesSwitch() {
  const cur = S.ui.layer === 'dcs' ? ownTilesOf('dcs') : null;
  if (cur) ownTilesRelay(ownTilesDir(cur));
}
function ownUp() {
  OWN.heard = performance.now(); OWN.failed = -1; OWN.run = 0;
  if (!OWN.down) return;
  OWN.down = false; clearInterval(OWN.retry);
  ownTilesSwitch();
}
/* asked : l'heure de la demande jugée ; late : son délai est passé (sinon elle a échoué, et il faut aussi une tuile en erreur) */
function ownJudge(asked, late) {
  if (OWN.down || OWN.heard > asked || (!late && !OWN.err)) return;
  OWN.down = true;
  OWN.retry = setInterval(() => ownTilesAsk(OWN.spec), OWN_RETRY_MS);
  ownTilesSwitch();
}
/* Les couches sont refaites (setBase) si le fond de ce dossier est toujours posé ; la vue ne bouge pas */
function ownTilesRelay(dir) {
  const cur = ownTilesOf(S.ui.layer);
  if (!cur || ownTilesDir(cur) !== dir || !baseLayers.length) return;
  if (BND.busy || EXP.busy) OT.late = dir;       /* pas pendant une bande de carte ou une image : la planche garde son fond, les couches sont refaites à la fin (ownTilesLate) */
  else setBase();
}
/* Demande le tuiles.json d'une couche. Une demande récente court seule ; muet, ou passé OWN_WAIT_MS, la nouvelle remplace celle restée sans réponse */
function ownTilesAsk(own) {
  const dir = ownTilesDir(own), asked = performance.now(), prev = OT.asked.get(dir);
  if (prev) {
    if (!OWN.down && asked - prev.at < OWN_WAIT_MS) return;
    OT.asked.delete(dir);
    prev.ctl.abort();
  }
  const ctl = new AbortController(), req = { at: asked, ctl: ctl };
  let p;
  try {
    p = fetch(PUBLIC_TILES + dir + '/tuiles.json', { cache: 'no-cache', signal: ctl.signal })
      .then(r => {
        if (r.status >= 500) throw new Error('HTTP ' + r.status);
        req.at = performance.now();       /* la réponse est là : le setBase() d'ownUp ne l'abandonne pas */
        ownUp();
        return r.status === 200 ? r.json().then(j => ownTilesClean(j, own), () => null) : null;       /* illisible ou non valide : la couche de base reste */
      });
  } catch (e) { return; }
  OT.asked.set(dir, req);
  OWN.spec = own; OWN.failed = -1; OWN.err = 0;
  setTimeout(() => {
    if (OWN.heard > asked) return;
    if (OT.asked.get(dir) === req) { OT.asked.delete(dir); ctl.abort(); }
    ownJudge(asked, true);
  }, OWN_WAIT_MS);
  p.then(f => {
    if (OT.asked.get(dir) === req) OT.asked.delete(dir);
    if (!f || (OT.got.has(dir) && OT.got.get(dir).edition === f.edition)) return;
    OT.got.set(dir, f);
    ownTilesRelay(dir);
  }, () => {       /* un échec ne se garde pas */
    if (OT.asked.get(dir) !== req) return;
    OT.asked.delete(dir);
    OWN.failed = asked;
    ownJudge(asked, false);
  });
}
/* Au setBase() : le fichier n'est lu qu'une fois par couche, sauf serveur muet (chaque fond choisi le redemande) */
function ownTilesRead(id) {
  const own = ownTilesOf(id);
  if (own && (OWN.down || !OT.got.has(ownTilesDir(own)))) ownTilesAsk(own);
}
/* Une couche à nous, posée : ce que ses tuiles disent du serveur. Huit erreurs de suite, ou aucune tuile rendue en OWN_WAIT_MS, redemandent tuiles.json, qui juge ; muet, rien n'est redemandé d'ici */
function ownWatch(l, id) {
  const own = ownTilesOf(id);
  const probe = () => { if (!OWN.down) ownTilesAsk(own); };
  const stop = () => { clearTimeout(OWN.wait); OWN.wait = 0; };
  l.on('tileloadstart', () => { if (!OWN.wait) OWN.wait = setTimeout(() => { OWN.wait = 0; probe(); }, OWN_WAIT_MS); });
  l.on('tileload', () => { stop(); OWN.heard = performance.now(); OWN.run = 0; });
  l.on('tileerror', () => {
    stop();
    OWN.err++;
    if (++OWN.run >= OWN_FAIL_MAX) { OWN.run = 0; probe(); OWN.err = OWN_FAIL_MAX; }       /* ces erreurs comptent pour la demande qu'elles relancent */
    if (OWN.failed >= 0) ownJudge(OWN.failed, false);
  });
}
/* À la fin d'une bande de carte ou d'un export en image : les couches que l'arrivée du fichier a fait attendre, si ce fond est toujours posé */
function ownTilesLate() {
  const dir = OT.late;
  if (!dir) return;
  OT.late = '';
  const cur = ownTilesOf(S.ui.layer);
  if (cur && ownTilesDir(cur) === dir && baseLayers.length && !BND.busy && !EXP.busy) setBase();
}

/* Le miroir des tuiles DCS. La page hôte peut écrire localStorage['map_layers_v1'] (même origine que ce module ; le module ne
   l'écrit jamais) : {"configSchemaVersion":1,"dcs":{"url":"/chemin/{key}/{z}/{x}/{y}.png"}}. Deux cas : avec cette clé valide,
   chaque tuile vient du seul miroir de la page hôte (il demande lui-même à Olympus ce qui lui manque : jamais Olympus en direct) ;
   sans cette clé, ou si elle n'est pas valide, chaque tuile vient d'abord de la copie publique (PUBLIC_TILES +
   « {key}/{z}/{x}/{y}.png »), puis d'Olympus. Lu à chaque setBase(). */
const KEY_MAP_LAYERS = 'map_layers_v1';
const MIRROR_FAIL_MAX = 8;
const OLYMPUS_WAIT_MS = 5000;          /* délai d'une tuile demandée à Olympus (jamais au miroir) */
const OLYMPUS_FAIL_MAX = 8;            /* tuiles abandonnées de suite avant de laisser Olympus */
const OLYMPUS_PAUSE_MS = 300000;       /* durée pendant laquelle Olympus n'est plus demandé */
function readMirrorUrl() {
  try {
    const raw = localStorage.getItem(KEY_MAP_LAYERS);
    if (!raw) return null;
    const c = JSON.parse(raw);
    if (!c || typeof c !== 'object' || Array.isArray(c) || c.configSchemaVersion !== 1) return null;
    const d = c.dcs;
    if (!d || typeof d !== 'object') return null;
    const u = d.url;
    if (typeof u !== 'string' || u.length > 300 || u.charAt(0) !== '/' || u.charAt(1) === '/' || u.indexOf('\\') >= 0) return null;
    if (['{key}', '{z}', '{x}', '{y}'].some(p => u.indexOf(p) < 0)) return null;
    return u;
  } catch (e) { return null; }
}

/* Disjoncteur de la copie publique, pour la vie de la page : coupée dès 8 échecs sans une seule réussite, puis jusqu'au rechargement
   (le miroir de la page hôte n'est jamais coupé : ses échecs ne sont pas comptés) */
let mirrorOk = 0, mirrorFail = 0, mirrorCut = false;
function mirrorNote(ok) {
  if (ok) { mirrorOk++; return; }
  mirrorFail++;
  if (mirrorOk === 0 && mirrorFail >= MIRROR_FAIL_MAX) mirrorCut = true;
}

/* Disjoncteur d'Olympus. Seuls comptent les abandons au délai : une erreur rapide (404 hors de sa couverture) n'est pas une panne. */
let olympusFail = 0, olympusUntil = 0, olympusGot = -1;       /* abandons de suite ; fin de la pause ; heure de la dernière tuile reçue (performance.now()) */
function olympusPaused() { return performance.now() < olympusUntil; }
function olympusReceived() { olympusGot = performance.now(); olympusFail = 0; }
/* L'échéance d'une tuile partie à l'heure `asked` (sa demande à Olympus, ou sa dernière relance) : 'again' (une tuile est arrivée depuis, le serveur répond : elle repart),
   'drop' (abandonnée) ou 'cut' (abandonnée, et c'est la huitième de suite : la pause commence). Pendant la pause, rien ne se compte. */
function olympusDeadline(asked) {
  if (olympusGot > asked) return 'again';
  if (olympusPaused() || ++olympusFail < OLYMPUS_FAIL_MAX) return 'drop';
  olympusFail = 0;
  olympusUntil = performance.now() + OLYMPUS_PAUSE_MS;
  return 'cut';
}

/* Couche de tuiles DCS : chaque tuile est d'abord demandée au miroir ; si son image échoue, elle est redemandée une fois à
   Olympus (sauf couche « mirrorOnly », et jamais avec le miroir de la page hôte, option « host »). La tuile n'est en erreur que si
   le dernier essai échoue. Copie publique coupée : Olympus direct. Olympus a un délai (olympusDeadline) ; pendant sa pause, il
   n'est plus demandé, et la copie publique l'est même coupée : il ne reste qu'elle. */
function fillTile(tpl, z, x, y) { return tpl.split('{z}').join(z).split('{x}').join(x).split('{y}').join(y); }
const DcsTileLayer = L.TileLayer.extend({
  createTile: function (coords, done) {
    const img = document.createElement('img');
    img.alt = '';
    const z = this._getZoomForUrl(), o = this.options;
    const mirrorUrl = fillTile(o.mirrorUrl, z, coords.x, coords.y);
    const olympusUrl = o.mirrorOnly || o.host ? null : fillTile(o.olympusUrl, z, coords.x, coords.y);
    const cut = (mirrorCut || o.noMirror) && !o.host;       /* noMirror : notre serveur, qui porte aussi la copie publique, est muet */
    let stage = cut && !(olympusUrl && olympusPaused()) ? 'olympus' : 'mirror';
    if (stage === 'olympus' && !olympusUrl) {
      setTimeout(() => done(new Error('mirror cut'), img), 0);
      return img;
    }
    /* Une tuile abandonnée par Leaflet (changement de zoom) voit son src remplacé par l'image vide de Leaflet : cette image
       se charge, mais ne compte ni comme réussite ni comme échec, n'est pas redemandée à Olympus, n'a plus de délai et
       n'appelle pas done */
    let cur = '', timer = 0, asked = 0;
    const aborted = () => img.getAttribute('src') !== cur;
    const late = () => {
      if (aborted()) return;
      if (olympusDeadline(asked) === 'again') {       /* elle repart : son heure est remise à maintenant, seule une réception à venir la fera repartir encore */
        asked = performance.now();
        timer = setTimeout(late, OLYMPUS_WAIT_MS);
        return;
      }
      done(new Error('olympus timeout'), img);       /* avant de vider l'image : Leaflet ignore le done d'une image déjà vide */
      img.src = L.Util.emptyImageUrl;                /* la demande s'arrête ; aborted() écarte ce qui suit */
    };
    const ask = url => {
      cur = url;
      img.src = url;
      if (stage === 'olympus') { asked = performance.now(); timer = setTimeout(late, OLYMPUS_WAIT_MS); }
    };
    img.addEventListener('load', () => {
      clearTimeout(timer);
      if (aborted()) return;
      if (stage === 'mirror') mirrorNote(true); else olympusReceived();
      done(null, img);
    });
    img.addEventListener('error', e => {
      clearTimeout(timer);
      if (aborted()) return;
      if (stage === 'mirror') {
        if (!o.mirrorOnly && !o.host && !o.noMirror) mirrorNote(false);       /* une couche du miroir seul : un 404 y veut dire « pas de tuile ici », pas une panne du miroir */
        if (olympusUrl && !olympusPaused()) { stage = 'olympus'; ask(olympusUrl); return; }
      }
      done(e, img);
    });
    ask(stage === 'mirror' ? mirrorUrl : olympusUrl);
    return img;
  }
});

/* Couche d'un passage fin de nos tuiles : une tuile n'est demandée que si son emprise touche (bords compris) une des zones réellement capturées (option zones), en plus de bounds */
const ZonedTileLayer = L.TileLayer.extend({
  initialize: function (url, options) {
    L.TileLayer.prototype.initialize.call(this, url, options);
    this._zones = (this.options.zones || []).map(z => L.latLngBounds(z));
  },
  _isValidTile: function (coords) {
    if (!L.TileLayer.prototype._isValidTile.call(this, coords)) return false;
    const tb = this._tileCoordsToBounds(coords);
    return this._zones.some(z => z.intersects(tb));
  }
});

function tileLayersFor(id) {
  const attribution = attrText(id);
  if (id === 'topo') return [L.tileLayer(TOPO_URL, { subdomains: 'abc', maxNativeZoom: 17, maxZoom: 18, attribution: attribution })];
  const own = theatreTiles(id);
  if (own) {
    const file = OT.got.get(ownTilesDir(own));
    if (file) {        /* le fichier tuiles.json lu et valide : une couche par passage, du plus large au plus fin, avec l'édition (?e=) */
      const base = PUBLIC_TILES + ownTilesDir(own) + '/{z}/{x}/{y}.' + ownTilesExt(own) + '?e=' + file.edition;
      return file.passages.map((ps, i) => {
        const opts = Object.assign(
          { minNativeZoom: ps.minNativeZoom, maxNativeZoom: ps.maxNativeZoom, maxZoom: 18, bounds: [[ps.bounds[0][0], ps.bounds[0][1]], [ps.bounds[1][0], ps.bounds[1][1]]], attribution: attribution },
          i > 0 ? { minZoom: ps.minNativeZoom } : {});
        if (ps.zones) { opts.zones = ps.zones.map(z => [[z[0][0], z[0][1]], [z[1][0], z[1][1]]]); return new ZonedTileLayer(base, opts); }
        return L.tileLayer(base, opts);
      });
    }
    return [L.tileLayer(PUBLIC_TILES + own.path, { minNativeZoom: own.minNativeZoom, maxNativeZoom: own.maxNativeZoom, maxZoom: own.maxZoom, bounds: own.bounds, attribution: attribution })];
  }
  if (id === 'sat-reel') return [L.tileLayer(SAT_URL, { maxNativeZoom: 19, maxZoom: 18, attribution: attribution })];
  const ours = ourLayer(id);
  if (ours) {
    return [L.tileLayer(PUBLIC_TILES + ours.path,
      { maxNativeZoom: ours.maxNativeZoom, maxZoom: ours.maxZoom, bounds: ours.bounds, attribution: attribution })];
  }
  if (id === 'dcs') {
    const key = dcsKey();
    const levels = DCS_LEVELS[key] || [];
    const host = readMirrorUrl();
    const mirror = host || PUBLIC_TILES + '{key}/{z}/{x}/{y}.png';
    const mirrorUrl = mirror.split('{key}').join(key), olympusUrl = DCS_URL.replace('{key}', key);
    const noMirror = OWN.down && !!ownTilesOf(id);       /* le secours d'un théâtre à nous : comme une copie publique coupée */
    const mk = (lv, mirrorOnly) => new DcsTileLayer(mirrorUrl,
      { minNativeZoom: lv[0], maxNativeZoom: lv[1], minZoom: lv[2], maxZoom: 18, attribution: attribution,
        mirrorUrl: mirrorUrl, olympusUrl: olympusUrl, mirrorOnly: mirrorOnly, host: !!host, noMirror: noMirror });
    const order = levels.map(lv => ({ lv: lv, mirrorOnly: false }));
    if (host || !(mirrorCut || noMirror)) (DCS_EXTRA[key] || []).forEach(lv => {       /* à la place de son niveau natif (voir DCS_EXTRA) */
      let i = order.length;
      while (i > 0 && order[i - 1].lv[1] > lv[1]) i--;
      order.splice(i, 0, { lv: lv, mirrorOnly: true });
    });
    return order.map(o => mk(o.lv, o.mirrorOnly));
  }
  return [];
}

/* ============= LE FOND PAPIER : une carte vectorielle (MapLibre GL JS, sous Leaflet par maplibre-gl-leaflet) =============
   « Papier » et « Papier sombre », sur chaque théâtre de PAPER_DIRS dont l'hôte sert le style : le style que sert l'hôte (PUBLIC_TILES + « fonds/<théâtre>/style-clair.json », ou
   « style-sombre.json »), ses données par le protocole pmtiles://. Les bibliothèques sont dans la page, inertes (<script type="text/plain">, en fin de page) :
   rien ne s'en lit ni ne s'exécute avant le premier choix d'un fond papier, puis une fois par ouverture du module. La carte MapLibre n'est jamais
   interactive : Leaflet seul reçoit gestes et clics. Le style est lu une fois par théâtre, par variante et par ouverture (un échec se relit au choix suivant). */
const PAPER_DIRS = { Caucasus: 'caucasus', GermanyCW: 'germanycw', Syria: 'syria', PersianGulf: 'persiangulf', Normandy: 'normandy', TheChannel: 'thechannel', Nevada: 'nevada', MarianaIslands: 'marianaislands', MarianaIslandsWWII: 'marianaislands', Kola: 'kola', SinaiMap: 'sinai', Afghanistan: 'afghanistan', Falklands: 'southatlantic' };
const PAPER_ATTR_SYRIA = ['© OpenStreetMap contributors (ODbL)', 'Copernicus WorldDEM-30 © DLR e.V., © Airbus DS'];       /* les mentions tant que le style n'est pas lu */
const PAPER_IDLE_MS = 3000;    /* l'export attend la carte au plus 3 s */
const PP = {
  libs: null,                  /* la promesse des bibliothèques (gardée si elle aboutit ; un échec se retente au choix suivant) */
  styles: new Map(),           /* adresse du style → promesse du style lu */
  read: new Map(),             /* adresse du style → style lu (pour les mentions) */
  absent: new Set(),           /* les dossiers dont le style a répondu 404 pendant cette ouverture */
  gl2: null,                   /* WebGL 2 : testé une fois */
  proto: null,                 /* le protocole pmtiles (ses archives ouvertes, par adresse) ; ajouté une fois par ouverture */
  css: null, mod: null, scripts: false,       /* ce qui est déjà posé : un nouvel essai ne le repose pas */
  Layer: null                  /* la couche, une sous-classe de L.MaplibreGL */
};
function isPaper(id) { return id === 'papier' || id === 'papier-sombre'; }
function paperOn(theatre) { return Object.prototype.hasOwnProperty.call(PAPER_DIRS, theatre) && !PP.absent.has(PAPER_DIRS[theatre]); }
function paperGl2() {
  if (PP.gl2 === null) {
    let ok = false;
    try {
      const g = document.createElement('canvas').getContext('webgl2');
      ok = !!g;
      const x = g && g.getExtension('WEBGL_lose_context');
      if (x) x.loseContext();
    } catch (e) { ok = false; }
    PP.gl2 = ok;
  }
  return PP.gl2;
}
function paperStyleUrl(id, theatre) { return PUBLIC_TILES + 'fonds/' + PAPER_DIRS[theatre] + '/' + (id === 'papier-sombre' ? 'style-sombre.json' : 'style-clair.json'); }

/* La mention : l'attribution des sources « fond » puis « relief » du style lu, jointes par « · » ; sinon celles de Syria */
function paperMention(id) {
  const st = PP.read.get(paperStyleUrl(id, S.theatre));
  const m = [];
  if (st) ['fond', 'relief'].forEach(k => { const a = st.sources[k] && st.sources[k].attribution; if (typeof a === 'string' && a.trim()) m.push(a.trim()); });
  return esc((m.length ? m : PAPER_ATTR_SYRIA).join(' · '));
}

/* Les bibliothèques, au premier choix d'un fond papier : la feuille de MapLibre, le module importé d'une URL blob:, maplibregl sur globalThis, le worker
   sur une URL blob:, puis pmtiles.js et le pont exécutés, dans cet ordre ; le protocole pmtiles ajouté une fois */
function paperLibText(id) {
  const el = document.getElementById(id);
  if (!el) throw new Error('bibliothèque absente : ' + id);
  return el.textContent;
}
function paperLibs() {
  if (PP.libs) return PP.libs;
  const p = (async () => {
    if (!PP.css) {
      const css = document.createElement('style');
      css.textContent = paperLibText('lib-maplibre-gl-css');
      document.head.appendChild(css);
      PP.css = css;
    }
    if (!PP.mod) {
      const url = URL.createObjectURL(new Blob([paperLibText('lib-maplibre-gl')], { type: 'text/javascript' }));
      let mod;
      try { mod = await import(url); } finally { URL.revokeObjectURL(url); }       /* l'URL du module ne sert qu'à l'import ; celle du worker reste */
      globalThis.maplibregl = mod;
      mod.setWorkerUrl(URL.createObjectURL(new Blob([paperLibText('lib-maplibre-gl-worker')], { type: 'text/javascript' })));
      PP.mod = mod;
    }
    if (!PP.scripts) {
      PP.scripts = true;
      ['lib-pmtiles', 'lib-maplibre-gl-leaflet'].forEach(id => {
        const sc = document.createElement('script');
        sc.textContent = paperLibText(id);
        document.head.appendChild(sc);
      });
    }
    if (!globalThis.pmtiles || typeof globalThis.pmtiles.Protocol !== 'function' || typeof L.MaplibreGL !== 'function') throw new Error('pmtiles ou le pont absent');
    if (!PP.proto) {
      PP.proto = new globalThis.pmtiles.Protocol();
      PP.mod.addProtocol('pmtiles', PP.proto.tile);
    }
    /* la mention est celle des autres fonds (options.attribution) ; un retrait ne lève jamais, même si la carte n'a pas pu se créer ;
       l'image demandée par _transitionEnd (et _resize) ne fait rien si la couche a été retirée entre-temps */
    if (!PP.Layer) PP.Layer = L.MaplibreGL.extend({
      getAttribution: function () { return this.options.attribution; },
      onRemove: function (m) {
        try { L.MaplibreGL.prototype.onRemove.call(this, m); }
        catch (e) {
          const c = this._container;
          if (c && c.parentNode) c.parentNode.removeChild(c);
          try { if (this._glMap) this._glMap.remove(); } catch (e2) { /* ignore */ }
          this._glMap = null;
        }
      },
      _transitionEnd: function () {
        L.Util.requestAnimFrame(function () {
          if (!this._map || !this._glMap) return;
          const zoom = this._map.getZoom(), center = this._map.getCenter();
          const offset = this._map.latLngToContainerPoint(this._map.getBounds().getNorthWest());
          this._resizeContainer();
          L.DomUtil.setTransform(this._glMap._actualCanvas, offset, 1);
          this._glMap.once('moveend', L.Util.bind(function () { if (this._map && this._glMap) this._zoomEnd(); }, this));
          this._glMap.jumpTo({ center: center, zoom: zoom - 1 });
        }, this);
      }
    });
    return PP.mod;
  })();
  PP.libs = p;
  p.catch(() => { if (PP.libs === p) PP.libs = null; });       /* un échec ne se garde pas : le choix suivant retente */
  return p;
}

/* Le style : lu une fois par adresse et par ouverture ; un échec (réseau, HTTP ≠ 200, JSON illisible, sans sources ni layers) ne se garde pas */
function paperStyle(url) {
  let p = PP.styles.get(url);
  if (p) return p;
  p = fetch(url, { cache: 'no-cache', mode: 'cors' })
    .then(r => { if (r.status !== 200) { const er = new Error('HTTP ' + r.status); if (r.status === 404) er.absent = true; throw er; } return r.json(); })
    .then(j => {
      if (!j || typeof j !== 'object' || !j.sources || typeof j.sources !== 'object' || Array.isArray(j.sources) || !Array.isArray(j.layers)) throw new Error('style illisible');
      PP.read.set(url, j);
      return j;
    });
  PP.styles.set(url, p);
  p.catch(() => { if (PP.styles.get(url) === p) PP.styles.delete(url); });
  return p;
}

/* Une adresse relative du style, résolue contre l'adresse du style ; d'un gabarit ({fontstack}, {z}…), la partie fixe seule */
function paperAbs(u, base) {
  if (typeof u !== 'string') return u;
  const i = u.indexOf('{');
  try { return i < 0 ? new URL(u, base).href : new URL(u.slice(0, i), base).href + u.slice(i); } catch (e) { return u; }
}
/* Le style que pose le RP, sur une copie : adresses absolues (pmtiles:// + l'adresse absolue), la grille du style retirée (le RP a la sienne),
   la couche « relief » cachée quand le Relief de DCS est actif ; rien d'autre ne change */
function paperPrepare(style, url) {
  const s = JSON.parse(JSON.stringify(style));
  Object.keys(s.sources).forEach(k => {
    const src = s.sources[k];
    if (!src || typeof src !== 'object') return;
    if (typeof src.url === 'string') src.url = src.url.indexOf('pmtiles://') === 0 ? 'pmtiles://' + paperAbs(src.url.slice(10), url) : paperAbs(src.url, url);
    if (Array.isArray(src.tiles)) src.tiles = src.tiles.map(u => paperAbs(u, url));
  });
  if (typeof s.sprite === 'string') s.sprite = paperAbs(s.sprite, url);
  else if (Array.isArray(s.sprite)) s.sprite = s.sprite.map(x => (x && typeof x.url === 'string') ? Object.assign({}, x, { url: paperAbs(x.url, url) }) : x);
  if (typeof s.glyphs === 'string') s.glyphs = paperAbs(s.glyphs, url);
  s.layers = s.layers.filter(l => !(l && typeof l.id === 'string' && (l.id === 'grille' || l.id.indexOf('grille-') === 0)));
  s.layers.forEach(l => { if (l && l.id === 'relief') l.layout = Object.assign({}, l.layout, { visibility: reliefLive() ? 'none' : 'visible' }); });
  return s;
}

/* Une source en erreur : son archive est oubliée du protocole (pmtiles garderait l'en-tête en échec pour toute l'ouverture) ; le prochain choix la relit */
function paperForget(style, sourceId) {
  const src = style.sources[sourceId], u = src && typeof src.url === 'string' && src.url.indexOf('pmtiles://') === 0 ? src.url.slice(10) : '';
  if (u && PP.proto && PP.proto.tiles && typeof PP.proto.tiles.delete === 'function') PP.proto.tiles.delete(u);
}

/* La carte MapLibre du fond posé, ou null */
function paperGl() {
  const l = PP.Layer && baseLayers.length === 1 && baseLayers[0] instanceof PP.Layer ? baseLayers[0] : null;
  return (l && l.getMaplibreMap()) || null;
}
/* Le relief du style suit le Relief de DCS, sans relire le style */
function paperReliefSync() {
  const gl = paperGl();
  if (!gl) return;
  try { if (gl.getLayer('relief')) gl.setLayoutProperty('relief', 'visibility', reliefLive() ? 'none' : 'visible'); } catch (e) { /* style pas encore chargé : style.load le refait */ }
}

/* Pose le fond papier (appelée par setBase, après clearBase) : le repli si le style ne se lit pas, si les bibliothèques ou la carte échouent, ou si la
   source « fond » est en échec (l'archive, pas une tuile) : FALLBACK_MS passé, checkFallback() replie, comme pour les tuiles. Le premier « idle » d'un fond
   qui se lit vaut une tuile chargée ; le relief en échec ne replie pas (la carte reste utilisable) */
function paperBase(id, gen) {
  fallbackArm(gen);
  const url = paperStyleUrl(id, S.theatre);
  Promise.all([paperLibs(), paperStyle(url)]).then(res => {
    if (gen !== baseGen) return;
    const prep = paperPrepare(res[1], url);
    const lay = new PP.Layer({ style: prep, interactive: false, attributionControl: false,
      canvasContextAttributes: { preserveDrawingBuffer: true }, attribution: attrText(id) });
    baseLayers = [lay];
    try { lay.addTo(map); } catch (e) { baseLayers = []; try { map.removeLayer(lay); } catch (e2) { /* ignore */ } throw e; }
    const gl = lay.getMaplibreMap();
    if (!gl) { baseLayers = []; try { map.removeLayer(lay); } catch (e2) { /* ignore */ } throw new Error('carte MapLibre absente'); }
    let idled = false, fondBad = false;
    gl.on('error', e => {
      if (!e || (e.sourceId !== 'fond' && e.sourceId !== 'relief')) return;
      paperForget(prep, e.sourceId);
      /* le fond sans tuile en cause (l'archive, son en-tête, son répertoire) : le fond est en échec, l'idle qui suit ne compte pas ; le relief seul ne replie pas */
      if (gen !== baseGen || e.sourceId !== 'fond' || e.tile || fondBad || idled) return;
      fondBad = true;
      tileErr++;
      checkFallback();
    });
    gl.on('idle', () => { if (gen !== baseGen || fondBad || idled) return; idled = true; tileOk++; if (inFallback) setFallback(false); });
    gl.on('style.load', () => { if (gen === baseGen) paperReliefSync(); });
  }).catch(e => {
    if (gen !== baseGen) return;
    if (e && e.absent) {       /* le style en 404 : l'hôte n'a pas ce fond ; pas de bandeau, le fond revient à Carte DCS ou Topographique */
      PP.absent.add(PAPER_DIRS[S.theatre]);
      setBase();
      if (DSP.open && DSP.panel) { dspBuild(); dspSync(); }
      return;
    }
    console.warn('[fond papier]', e);
    setFallback(true, 'error');
  });
}

/* L'export : la carte MapLibre rendue à la résolution de l'image, puis rendue à devicePixelRatio, même si la prise échoue */
function paperIdle(gl, ms) {
  return new Promise(res => {
    let done = false, tm = null;
    const end = () => { if (done) return; done = true; clearTimeout(tm); gl.off('idle', end); res(); };
    tm = setTimeout(end, ms);
    gl.once('idle', end);
    gl.triggerRepaint();
  });
}
async function paperShoot(gl, ratio, shoot) {
  try {
    gl.setPixelRatio(Math.max(window.devicePixelRatio || 1, ratio));
    await paperIdle(gl, PAPER_IDLE_MS);
    return await shoot();
  } finally {
    try { gl.setPixelRatio(null); } catch (e) { /* ignore */ }       /* sans valeur propre, MapLibre reprend devicePixelRatio */
  }
}

function updateMapClass() {
  $('map').classList.toggle('grid-only', displayLayer() === 'grid');
  coastSync();
}

/* Le trait de côte (COAST, embarqué : il sert justement quand le réseau manque) : dans son panneau « coast » (au-dessus du relief et des noms, sous la grille),
   seulement quand la carte montre la grille seule (le fond Grille, ou le repli) ; un fond montré la cache (il a sa côte). MarianaIslandsWWII lit les Mariannes. */
let coastLine = null, coastKey = '';
function coastSync() {
  if (!mapCreated) return;
  const th = S.theatre === 'MarianaIslandsWWII' ? 'MarianaIslands' : S.theatre;
  const key = displayLayer() === 'grid' && COAST[th] ? th : '';
  if (key === coastKey) return;
  if (coastLine) { map.removeLayer(coastLine); coastLine = null; }
  coastKey = key;
  if (key) coastLine = L.polyline(COAST[key], { pane: 'coast', color: '#3b3326', weight: 1.3, opacity: .85, interactive: false }).addTo(map);
}

/* L'intensité du fond (Affichage › Fond) : l'opacité du panneau des tuiles (les tuiles et la carte MapLibre du Papier) et du relief ; le conteneur prend la couleur du papier
   dessous pour que le fond s'adoucisse vers le papier. Rien d'autre ne change d'opacité (grille, côte, noms, villes, aérodromes, menaces, routes, étiquettes, calques) */
function bgIntApply() {
  if (!mapCreated) return;
  const o = String(DISP.bgInt / 100);
  map.getPane('tilePane').style.opacity = o;
  map.getPane('relief').style.opacity = o;
  $('map').style.backgroundColor = displayLayer() === 'grid' ? '' : S.ui.layer === 'papier-sombre' ? '#28221a' : '#e6dabb';
}
function bgIntText(v) { return v + (CURRENT_LANG === 'fr' ? '\u00a0%' : '%'); }

/* La pastille de repli : son bord gauche à 8 px de la colonne des commandes du haut à gauche (la loupe) ; elle ne passe jamais sous le contrôle #tapmode (8 px d'écart au moins) ;
   si la place à gauche de #tapmode est sous 150 px, elle se pose sous lui. Carte de moins de 500 px : la raison se tait (elle reste au title),
   un toucher la déplie (classe open), un second la replie */
const FB_GAP = 8, FB_MIN = 150, FB_NARROW = 500;
function fallbackName() {
  const r = baseRows().find(x => x.id === S.ui.layer);
  return t(r ? r.l : 'bm.' + S.ui.layer);
}
function fallbackText() {
  if (!fbReason) return '';
  const m = fallbackName();
  const why = fbReason === 'offline' ? t('fallback.offline') : fbReason === 'timeout' ? t('fallback.timeout', { m: m, s: FALLBACK_MS / 1000 })
    : fbReason === 'error' ? t('fallback.error', { m: m }) : '';
  return why;
}
function fallbackRender() {
  const f = $('fallback');
  if (!f) return;
  const why = fallbackText();
  f.querySelector('.fb-m').textContent = t('fallback');
  f.querySelector('.fb-r').textContent = why ? ' \u00b7 ' + why : '';
  f.title = [why, t('fallback.back'), t('fallback.tip')].filter(Boolean).join(' ');
}
function fallbackLayout() {
  const f = $('fallback'), tm = $('tapmode');
  if (!f || !tm || !f.offsetParent) return;
  const host = f.offsetParent.getBoundingClientRect(), tr = tm.getBoundingClientRect();
  const zc = document.querySelector('#map .rp-search');
  const zr = zc ? zc.getBoundingClientRect() : null;
  const left = zr && zr.width ? Math.ceil(zr.right - host.left + FB_GAP) : 56;
  f.style.left = left + 'px';
  const narrow = mapCreated && map.getSize().x < FB_NARROW;
  f.classList.toggle('short', narrow);
  if (!narrow) f.classList.remove('open');
  if (!tr.width) return;
  const avail = Math.floor(tr.left - host.left - FB_GAP - left);
  if (avail >= FB_MIN) {
    f.style.top = '';
    f.style.maxWidth = avail + 'px';
  } else {
    f.style.top = Math.ceil(tr.bottom - host.top + FB_GAP) + 'px';
    f.style.maxWidth = Math.max(120, Math.floor(host.width - left - 10)) + 'px';
  }
}

function setFallback(on, why) {
  inFallback = on;
  fbReason = on ? (why || fbReason || 'error') : '';
  if (!on) $('fallback').classList.remove('open');
  $('fallback').classList.toggle('show', on);
  if (on) { fallbackRender(); fallbackLayout(); }
  updateMapClass();
  bgIntApply();
  syncPlaces();
  syncTowns();
  dspSync();
  scheduleGrid();
}

/* La surcouche des noms de lieux : dans son panneau (au-dessus du fond, sous la grille), sur tous les fonds ; hors du repli :
   ses échecs ne comptent pas et, en repli, elle n'est pas affichée */
function syncPlaces() {
  if (!mapCreated) return;
  const want = !!S.ui.places && !inFallback;
  if (want && !placesLayer) {
    if (document.readyState !== 'complete') { waitLoad(); return; }
    placesLayer = L.tileLayer(PLACES_URL, { pane: 'places', maxNativeZoom: 19, maxZoom: 18, attribution: t('attr.places') });
    placesLayer.addTo(map);
  } else if (!want && placesLayer) {
    map.removeLayer(placesLayer);
    placesLayer = null;
  }
}

/* ============= LE RELIEF DE DCS (lot mp-relief-rp) =============
   La case « Relief » du menu Affichage (DISP.relief, dans rp_display_v1) pose, sur Caucasus, GermanyCW et Syria, l'ombrage du terrain relevé dans DCS au-dessus du
   fond choisi (panneau « relief », 250 : au-dessus des fonds, sous les noms de lieux et la grille), et fait lire l'altitude du sol au pointeur (souris), ou au toucher
   en mode Lire. Contrat du serveur (dcs-relief-tiles-v1) : PUBLIC_TILES + « relief/<théâtre>/relief.json », puis les tuiles d'ombrage et d'altitude (Terrain-RGB) que
   le document nomme ; les bornes se relisent dans le document, jamais en dur. Rien n'est embarqué ni gardé : la description et les tuiles d'altitude vivent en mémoire.
   Les tuiles du relief ne sont pas celles du fond : les compteurs du repli (baseLayers) ne les voient pas. */
const RELIEF_THEATRES = ['Caucasus', 'GermanyCW', 'Syria'];
const RELIEF_FORMAT = 'dcs-relief-tiles-v1';
const RELIEF_BASE = PUBLIC_TILES + 'relief/';
const RELIEF_CACHE = 64;       /* tuiles d'altitude gardées au plus ; la plus ancienne sort la première */
const RELIEF_GAP = 14;         /* le cartouche : à 14 px du point */
const RELIEF_EDGE = 4;         /* et à 4 px au moins du bord de la carte, sinon il passe de l'autre côté */
const RE = {
  descs: new Map(),            /* théâtre → promesse de la description valide (ou de son échec) ; une fois par théâtre et par ouverture du module */
  toasted: new Set(),          /* les théâtres dont l'échec a déjà eu son toast */
  tiles: new Map(),            /* adresse de la tuile d'altitude → promesse de ses octets RGBA (ou null) */
  layer: null, meta: null, id: '', key: '', seq: 0,
  raf: 0, ev: null, stamp: 0, pend: '', shown: null,
  touch: false,                /* le type du dernier pointerdown sur la carte : vrai pour un doigt ou un stylet, faux pour la souris */
  live: false,       /* la dernière valeur de reliefLive() vue par reliefLiveSync */
  dwell: 0, dwellX: 0, dwellY: 0       /* l'attente du pointeur sur un pixel avant de demander une tuile absente du cache */
};
const RELIEF_DWELL = 150;      /* ms : le pointeur reste sur le même pixel avant qu'une tuile d'altitude absente du cache se demande */
const RELIEF_LAT = 85.05;      /* les latitudes de bounds restent dans le Web Mercator */

function reliefTheatre(id) { return RELIEF_THEATRES.indexOf(id) !== -1; }

/* La description lue du serveur, ou null si elle est illisible */
function reliefClean(j) {
  const isObj = v => !!v && typeof v === 'object' && !Array.isArray(v);
  const num = v => typeof v === 'number' && isFinite(v);
  const pathOk = v => typeof v === 'string' && ['{z}', '{x}', '{y}'].every(k => v.indexOf(k) >= 0) && v.indexOf('..') < 0 && v.indexOf(':') < 0;
  if (!isObj(j) || j.format !== RELIEF_FORMAT) return null;
  if (j.tileSize !== 256) return null;
  if (!Number.isInteger(j.minZoom) || !Number.isInteger(j.maxNativeZoom) || j.minZoom < 0 || j.minZoom > j.maxNativeZoom || j.maxNativeZoom > 22) return null;
  const b = j.bounds;
  if (!Array.isArray(b) || b.length !== 2 || !b.every(c => Array.isArray(c) && c.length === 2 && c.every(num))) return null;
  if (!(b[0][0] < b[1][0] && b[0][1] < b[1][1])) return null;
  if (b[0][0] < -RELIEF_LAT || b[1][0] > RELIEF_LAT) return null;
  const ls = j.layers;
  if (!isObj(ls) || !isObj(ls.hillshade) || !isObj(ls.elevation)) return null;
  const hs = ls.hillshade, el = ls.elevation;
  if (!pathOk(hs.path) || !pathOk(el.path) || el.encoding !== 'terrain-rgb' || !num(el.base_m) || !num(el.step_m) || !(el.step_m > 0)) return null;
  return { minZoom: j.minZoom, maxNativeZoom: j.maxNativeZoom, bounds: [[b[0][0], b[0][1]], [b[1][0], b[1][1]]], hill: hs.path, elev: el.path, base: el.base_m, step: el.step_m };
}

/* La description d'un théâtre : une seule lecture par théâtre et par ouverture ; l'échec est gardé, avec sa nature ('net' ou 'fmt') */
function reliefDesc(id) {
  if (RE.descs.has(id)) return RE.descs.get(id);
  let p;
  try {
    p = fetch(RELIEF_BASE + encodeURIComponent(id) + '/relief.json', { cache: 'no-cache' })
      .then(r => (r.status === 200 ? r.text() : Promise.reject({ kind: 'net' })), () => Promise.reject({ kind: 'net' }))
      .then(txt => {
        let j = null;
        try { j = JSON.parse(txt); } catch (e) { j = null; }
        const m = reliefClean(j);
        if (!m) throw { kind: 'fmt' };
        return m;
      });
  } catch (e) { p = Promise.reject({ kind: 'net' }); }
  RE.descs.set(id, p);
  return p;
}

/* La couche d'ombrage suit la case et le théâtre : posée au premier besoin, retirée quand on décoche ou qu'on passe sur un théâtre sans relief ;
   un échec n'est annoncé qu'une fois par théâtre et par ouverture (la case reste cochée, rien ne s'affiche) */
function syncRelief() {
  if (!mapCreated) return;
  const want = DISP.relief && reliefTheatre(S.theatre) ? S.theatre : '';
  if (want === RE.key) return;
  RE.key = want;
  const seq = ++RE.seq;
  reliefDrop();
  if (!want) return;
  reliefDesc(want).then(m => { if (seq === RE.seq) reliefAdd(want, m); }, e => {
    if (seq !== RE.seq || RE.toasted.has(want)) return;
    RE.toasted.add(want);
    showToast(t(e && e.kind === 'fmt' ? 'relief.err.fmt' : 'relief.err.net'), { type: 'err' });
  });
}

function reliefAdd(id, m) {
  RE.meta = m; RE.id = id;
  RE.layer = L.tileLayer(RELIEF_BASE + id + '/' + m.hill, {
    pane: 'relief', minZoom: m.minZoom, minNativeZoom: m.minZoom, maxNativeZoom: m.maxNativeZoom, maxZoom: 18,
    bounds: m.bounds, crossOrigin: 'anonymous', attribution: t('attr.relief')
  });
  RE.layer.addTo(map);
  reliefLiveSync();
}

function reliefDrop() {
  if (RE.layer) map.removeLayer(RE.layer);
  RE.layer = null; RE.meta = null; RE.id = '';
  RE.stamp++; RE.pend = ''; RE.shown = null;
  reliefDwellStop();
  reliefAltRender();
  reliefLiveSync();
}

/* Une tuile d'altitude : une seule demande par tuile, même pour des appels simultanés ; en échec (absente, erreur, CORS, fichier illisible), elle est gardée comme vide.
   Lue par fetch (CORS) puis décodée à l'octet (reliefPng) : les octets R, G, B sont ceux du fichier, quoi que le navigateur fasse des images lues. */
function reliefTile(url) {
  if (RE.tiles.has(url)) return RE.tiles.get(url);
  const p = fetch(url, { mode: 'cors' })
    .then(r => (r.ok ? r.arrayBuffer() : null))
    .then(buf => (buf ? reliefPng(buf) : null))
    .catch(() => null);
  RE.tiles.set(url, p);
  while (RE.tiles.size > RELIEF_CACHE) RE.tiles.delete(RE.tiles.keys().next().value);
  return p;
}

/* La tuile et le pixel du point, au niveau natif le plus fin ; null hors des bornes ou sans relief posé */
function reliefLoc(lat, lon) {
  const m = RE.meta;
  if (!m || !RE.layer || typeof lat !== 'number' || typeof lon !== 'number' || !isFinite(lat) || !isFinite(lon)) return null;
  const b = m.bounds;
  if (lat < b[0][0] || lat > b[1][0] || lon < b[0][1] || lon > b[1][1]) return null;
  const z = m.maxNativeZoom, n = Math.pow(2, z), sn = Math.sin(lat * Math.PI / 180);
  const x = (lon + 180) / 360 * n, y = (0.5 - Math.log((1 + sn) / (1 - sn)) / (4 * Math.PI)) * n;
  const tx = Math.floor(x), ty = Math.floor(y);
  return { url: RELIEF_BASE + RE.id + '/' + fillTile(m.elev, z, tx, ty), px: Math.min(255, Math.floor((x - tx) * 256)), py: Math.min(255, Math.floor((y - ty) * 256)) };
}

/* L'altitude du sol (mètres, non arrondie) au point, ou null : hors des bornes, hors carte (alpha 0), tuile vide, relief non posé.
   Terrain-RGB (reliefM : jamais sous 0 m) ; la tuile est celle du niveau natif le plus fin qui contient le point ; sans délai */
function reliefAltAt(lat, lon) {
  const loc = reliefLoc(lat, lon), m = RE.meta;
  if (!loc) return Promise.resolve(null);
  return reliefTile(loc.url).then(d => {
    if (!d) return null;
    const v = reliefM(d, (loc.py * 256 + loc.px) * 4, m);
    return v === v ? v : null;       /* NaN : hors carte (alpha 0) */
  });
}

/* Le cartouche « Alt. sol » (#rp-alt) et l'anneau du toucher (#rp-alt-x), dans le conteneur de la carte */
function reliefBox() {
  let b = $('rp-alt');
  if (!b) {
    const host = map.getContainer();
    b = document.createElement('div');
    b.id = 'rp-alt'; b.hidden = true;
    host.appendChild(b);
    const x = document.createElement('div');
    x.id = 'rp-alt-x'; x.hidden = true;
    host.appendChild(x);
  }
  return b;
}

/* RE.shown : { kind: 'mouse' | 'touch', h, pt } ; réécrit au changement de langue et d'unité, replacé à chaque fois : 14 px à droite et sous le point,
   de l'autre côté (14 px) s'il dépasse de 4 px le bord droit ou le bord bas, et jamais hors de la carte */
function reliefAltRender() {
  if (!mapCreated) return;
  const s = RE.shown;
  if (!s) {
    const b0 = $('rp-alt');
    if (b0) { b0.hidden = true; $('rp-alt-x').hidden = true; }
    return;
  }
  const b = reliefBox(), x = $('rp-alt-x');
  b.textContent = '';
  const l = document.createElement('span');
  l.className = 'rp-alt-l';
  l.textContent = t('relief.alt');
  const v = document.createElement('b');
  v.textContent = altValue(s.h) + ' ' + t(S.units.altitude === 'ft' ? 'u.ft' : 'u.m');
  b.appendChild(l);
  b.appendChild(document.createTextNode(' '));
  b.appendChild(v);
  b.hidden = false;
  const host = map.getContainer(), W = host.clientWidth, H = host.clientHeight, w = b.offsetWidth, h = b.offsetHeight;
  let left = s.pt.x + RELIEF_GAP, top = s.pt.y + RELIEF_GAP;
  if (left + w > W - RELIEF_EDGE) left = s.pt.x - RELIEF_GAP - w;
  if (top + h > H - RELIEF_EDGE) top = s.pt.y - RELIEF_GAP - h;
  left = Math.max(0, Math.min(left, W - w));
  top = Math.max(0, Math.min(top, H - h));
  b.style.left = Math.round(left) + 'px';
  b.style.top = Math.round(top) + 'px';
  x.hidden = s.kind !== 'touch';
  if (!x.hidden) { x.style.left = Math.round(s.pt.x - 7) + 'px'; x.style.top = Math.round(s.pt.y - 7) + 'px'; }
}

/* ============= COORDONNÉES D'UN POINT ============= */
/* Un clic droit (un appui long au toucher : le navigateur ou Leaflet donne « contextmenu ») ouvre une bulle au point de la carte sous le pointeur : MGRS, DDM, DMS et, avec le relief, l'altitude
   du sol, chaque ligne avec son bouton « Copier » ; à la souris, un bandeau en bas à droite donne le MGRS sous le pointeur. Rien de cela n'est un réglage : rien n'est écrit dans le fichier de travail. */
const CO = { pop: null, ll: null, box: null, altM: null, altV: null, eat: false, ll0: null, raf: 0, bar: null };

/* « N33°39.072' E036°06.229' » : degrés (2 ou 3 chiffres), minutes décimales sur 6 signes (3 décimales), comme la carte F10 ; arrondi au total, jamais 60,000 minutes */
function fmtDdm(v, pos, neg, w) {
  const h = v < 0 ? neg : pos;
  const tot = Math.round(Math.abs(v) * 60000);
  const d = Math.floor(tot / 60000), mm = (tot % 60000) / 1000;
  return h + String(d).padStart(w, '0') + '°' + mm.toFixed(3).padStart(6, '0') + "'";
}
function toDDM(lat, lon) { return fmtDdm(lat, 'N', 'S', 2) + ' ' + fmtDdm(lon, 'E', 'W', 3); }

/* Copie le texte : le presse-papiers de l'API, à défaut un champ caché et execCommand ; réussi, le bouton dit « Copié » 1,2 s */
function coCopy(btn, text) {
  const done = () => {
    btn.textContent = t('co.copied');
    btn.classList.add('ok'); btn.removeAttribute('aria-label');
    clearTimeout(btn._coT);
    btn._coT = setTimeout(() => { coBtnFace(btn); btn.classList.remove('ok'); btn.setAttribute('aria-label', btn._coName()); }, 1200);
  };
  const old = () => {
    const ta = document.createElement('textarea');
    ta.value = text; ta.setAttribute('readonly', ''); ta.style.position = 'fixed'; ta.style.opacity = '0';
    document.body.appendChild(ta); ta.select();
    let ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
    ta.remove();
    if (ok) done(); else showToast(t('co.fail'), { type: 'err' });
  };
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, old); else old();
}

/* Une ligne : libellé, valeur, bouton ; le bouton copie la valeur telle qu'elle est affichée à ce moment */
function coBtnFace(c) { c.textContent = t('co.copy'); }
function coRow(box, k, v, cut) {
  const r = document.createElement('div'); r.className = 'co-row';
  const a = document.createElement('span'); a.className = 'co-k'; a.textContent = k;
  const b = document.createElement('span'); b.className = 'co-v';
  const i = cut && box.classList.contains('co-compact') ? cut(v) : -1;
  if (i > 0) {   /* deux moitiés et l'espace entre elles : textContent reste la valeur d'une ligne */
    const p1 = document.createElement('span'); p1.className = 'co-p'; p1.textContent = v.slice(0, i);
    const p2 = document.createElement('span'); p2.className = 'co-p'; p2.textContent = v.slice(i + 1);
    b.appendChild(p1); b.appendChild(document.createTextNode(' ')); b.appendChild(p2);
  } else b.textContent = v;
  const c = document.createElement('button'); c.type = 'button'; c.className = 'co-cp';
  c.textContent = t('co.copy');
  c._coName = () => t('co.copyx', { k: k });
  c.setAttribute('aria-label', c._coName());
  c.addEventListener('click', ev => { ev.stopPropagation(); coCopy(c, b.textContent); });
  r.appendChild(a); r.appendChild(b); r.appendChild(c); box.appendChild(r);
  return b;
}
function coAltText(m) { return altValue(m) + ' ' + t(S.units.altitude === 'ft' ? 'u.ft' : 'u.m'); }

function coClose() { if (CO.pop) { const p = CO.pop; CO.pop = null; if (map) map.closePopup(p); } }

function coOpen(ll) {
  coClose();
  const W = map.getSize().x, compact = W < 460;
  const box = document.createElement('div'); if (compact) box.className = 'co-compact';
  const h = document.createElement('div'); h.className = 'co-h'; h.textContent = t('co.title'); box.appendChild(h);
  const sp2 = v => { const j = v.indexOf(' '); return j < 0 ? -1 : v.indexOf(' ', j + 1); };
  const sp1 = v => v.indexOf(' ');
  coRow(box, 'MGRS', toMGRS(ll.lat, ll.lng), sp2);
  coRow(box, 'DDM', toDDM(ll.lat, ll.lng), sp1);
  coRow(box, 'DMS', toDMS(ll.lat, ll.lng), sp1);
  const pop = L.popup({ className: 'cf-popup co-popup', maxWidth: compact ? Math.max(160, W - 96) : 340, minWidth: compact ? Math.min(230, W - 96) : 230, closeOnClick: false, autoPanPaddingTopLeft: [64, 72], autoPanPaddingBottomRight: [16, 16] }).setLatLng(ll).setContent(box);
  CO.pop = pop; CO.ll = ll; CO.box = box; CO.compact = compact; CO.altM = null; CO.altV = null;
  pop.openOn(map);
  if (reliefReadable()) reliefAltAt(ll.lat, ll.lng).then(m => {
    if (m === null || CO.pop !== pop || !pop.isOpen()) return;       /* la bulle s'est fermée ou déplacée pendant la lecture */
    CO.altM = m;
    CO.altV = coRow(box, t('relief.alt'), coAltText(m));
    pop.update();
  });
}

/* L'unité d'altitude change bulle ouverte : la valeur du sol se réécrit (la langue ferme la bulle, voir setLang) */
function coAltSync() { if (CO.pop && CO.altV && CO.altM !== null) CO.altV.textContent = coAltText(CO.altM); }

/* Le bandeau : au plus une mise à jour par image */
function coBarDraw() {
  CO.raf = 0;
  const bar = CO.bar, ll = CO.ll0;
  if (!bar || !ll) return;
  const m = toMGRS(ll.lat, ll.lng);
  if (!m) { bar.hidden = true; return; }
  bar.textContent = '';
  const k = document.createElement('span'); k.className = 'co-bk'; k.textContent = 'MGRS';
  bar.appendChild(k); bar.appendChild(document.createTextNode(m));
  bar.hidden = false;
}
function coBarHide() { CO.ll0 = null; if (CO.bar) CO.bar.hidden = true; }

/* La carte est touchée en dehors de ses contrôles, de la bulle et des cartouches posés sur elle : un point de la carte (fond, marqueur, symbole, route) */
function coOnMap(ev) {
  const tg = ev.target;
  if (!tg || !tg.closest) return false;
  const c = map.getContainer();
  return (tg === c || !!tg.closest('.leaflet-map-pane')) && !tg.closest('.leaflet-popup, .leaflet-control-container');
}

function coBind() {
  const Ctl = L.Control.extend({
    options: { position: 'bottomright' },
    onAdd: function () { const d = L.DomUtil.create('div', 'co-bar'); d.hidden = true; d.setAttribute('aria-hidden', 'true'); return d; }
  });
  const ctl = new Ctl().addTo(map);
  CO.bar = ctl.getContainer();
  CO.bar.id = 'co-bar';
  const mc = map.getContainer();
  mc.addEventListener('mousemove', ev => {
    if (ev.pointerType && ev.pointerType !== 'mouse') return;
    if (!coOnMap(ev)) { coBarHide(); return; }
    CO.ll0 = map.mouseEventToLatLng(ev);
    if (!CO.raf) CO.raf = requestAnimationFrame(coBarDraw);
  });
  mc.addEventListener('mouseleave', coBarHide);
  /* Le geste : « contextmenu », sauf en mode Dessin ; le menu du navigateur ne s'ouvre pas sur la carte (il reste aux champs de texte, aux contrôles et à la bulle) */
  mc.addEventListener('contextmenu', ev => {
    if (!coOnMap(ev)) return;
    ev.preventDefault();
    if (tapMode === 'draw') return;
    coOpen(map.mouseEventToLatLng(ev));
  });
  /* Un clic sur la carte ferme la bulle et ne fait rien d'autre (onMapClick le sait par CO.eat) */
  map.on('preclick', () => {
    if (!CO.pop) return;
    CO.eat = true;
    setTimeout(() => { CO.eat = false; }, 0);
    coClose();
  });
  map.on('popupclose', ev => { if (ev.popup === CO.pop) CO.pop = null; });
  /* La carte change de taille, bulle ouverte : si elle passe de l'autre côté du seuil des 460 px, la bulle se rouvre au même point, dans la bonne forme */
  map.on('resize', () => { if (CO.pop && CO.ll && (map.getSize().x < 460) !== CO.compact) coOpen(CO.ll); });
  /* Échap ferme la bulle avant les autres : elle prend la touche (en capture), les autres lisent defaultPrevented */
  document.addEventListener('keydown', ev => {
    if (ev.key !== 'Escape' || !CO.pop) return;
    ev.preventDefault();
    coClose();
  }, true);
}

function reliefLive() { return !!RE.layer && !!RE.meta && RE.key === S.theatre && !!DISP.relief; }
/* Quand reliefLive() change de valeur (case, relief.json arrivé ou en échec, théâtre), les calques se redessinent : ils ne se touchent plus avec Relief actif ;
   une fiche de calque ouverte se ferme quand Relief devient actif. En dehors du mode Lire, les calques se dessinent pareil : rien à refaire. */
function reliefLiveSync() {
  const now = reliefLive();
  if (now === RE.live) return;
  RE.live = now;
  paperReliefSync();       /* le relief du fond papier : caché quand le Relief de DCS est actif */
  if (now && map && map._popup && map._popup.options && map._popup.options.className === 'cf-popup') map.closePopup();
  if (tapMode === 'read') drawLayers();
}
/* Sous le minZoom de relief.json (zoom de la carte strictement inférieur), rien ne se lit */
function reliefReadable() { return reliefLive() && map.getZoom() >= RE.meta.minZoom; }

/* Une lecture au point ; sa valeur ne s'affiche que si aucune autre lecture ne l'a remplacée entre-temps */
function reliefQuery(kind, ll, pt) {
  const stamp = ++RE.stamp;
  RE.pend = kind;
  reliefAltAt(ll.lat, ll.lng).then(h => {
    if (stamp !== RE.stamp) return;
    RE.pend = '';
    RE.shown = h === null || !reliefLive() ? null : { kind: kind, h: h, pt: { x: pt.x, y: pt.y } };
    reliefAltRender();
  });
}

/* Le cartouche de la souris part (et l'attente d'une tuile avec lui) */
function reliefMouseHide() {
  reliefDwellStop();
  if (RE.pend === 'mouse') { RE.stamp++; RE.pend = ''; }
  if (RE.shown && RE.shown.kind === 'mouse') { RE.shown = null; reliefAltRender(); }
}
function reliefDwellStop() { if (RE.dwell) { clearTimeout(RE.dwell); RE.dwell = 0; } }

/* La souris : au plus une lecture par image, dans tous les modes. Une tuile d'altitude déjà en cache (ou déjà demandée) répond tout de suite ;
   une tuile absente du cache ne se demande que lorsque le pointeur est resté RELIEF_DWELL ms au même pixel : un mouvement avant annule l'attente,
   une requête déjà partie n'est pas annulée */
function reliefFlush() {
  RE.raf = 0;
  const ev = RE.ev;
  if (!ev) return;
  if (!reliefReadable()) { reliefMouseHide(); return; }
  const ll = map.mouseEventToLatLng(ev), pt = map.mouseEventToContainerPoint(ev), loc = reliefLoc(ll.lat, ll.lng);
  if (!loc || RE.tiles.has(loc.url)) { reliefDwellStop(); reliefQuery('mouse', ll, pt); return; }
  reliefMouseHide();       /* ce qui était montré n'est plus la valeur du pointeur */
  RE.dwellX = Math.round(ev.clientX); RE.dwellY = Math.round(ev.clientY);
  RE.dwell = setTimeout(() => {
    RE.dwell = 0;
    if (RE.ev === ev && reliefReadable()) reliefQuery('mouse', ll, pt);
  }, RELIEF_DWELL);
}
function reliefSchedule() { if (!RE.raf) RE.raf = requestAnimationFrame(reliefFlush); }

/* Le toucher, en mode Lire seulement (appelé par onMapClick pour un toucher qui n'ouvre rien) : le type est celui du dernier pointerdown de la carte
   (l'événement click ne compte pas : sous Safari macOS il ne porte pas de pointerType) ; la lecture est immédiate */
function reliefTap(ev) {
  if (!RE.touch) return;
  if (!reliefReadable()) return;
  reliefQuery('touch', ev.latlng, ev.containerPoint);
}

/* Le cartouche du toucher part au début d'un déplacement ou d'un zoom, et au changement de mode */
function reliefTouchHide() {
  if (RE.pend === 'touch') { RE.stamp++; RE.pend = ''; }
  if (RE.shown && RE.shown.kind === 'touch') { RE.shown = null; reliefAltRender(); }
}

function reliefBind() {
  const host = map.getContainer();
  /* tout pointerdown qui n'est pas une souris masque d'abord le cartouche et l'anneau du toucher (en capture : avant les marqueurs, les calques, les routes) */
  host.addEventListener('pointerdown', ev => {
    RE.touch = ev.pointerType !== 'mouse';
    if (RE.touch) reliefTouchHide();
  }, true);
  host.addEventListener('pointermove', ev => {
    if (ev.pointerType !== 'mouse') return;
    if (ev.target && ev.target.closest && ev.target.closest('.leaflet-control-container')) { RE.ev = null; reliefMouseHide(); return; }       /* sur un contrôle de la carte : rien */
    if (!reliefLive()) return;
    RE.ev = ev;
    if (RE.dwell && (RE.dwellX !== Math.round(ev.clientX) || RE.dwellY !== Math.round(ev.clientY))) reliefDwellStop();
    if (!RE.dwell) reliefSchedule();
  });
  host.addEventListener('pointerleave', ev => {
    if (ev.pointerType !== 'mouse') return;       /* un toucher finit aussi par un pointerleave : il ne masque pas le cartouche du toucher */
    RE.ev = null;
    reliefMouseHide();
  });
  map.on('movestart zoomstart', reliefTouchHide);
  map.on('moveend', () => { if (RE.ev) { reliefDwellStop(); reliefSchedule(); } });       /* la carte a bougé sous un pointeur immobile (molette, boutons), ou le zoom passe sous minZoom : la valeur se relit */
}

@@RELIEF_PNG_BLOCK@@
@@THREATS_BLOCK@@
@@COAST_BLOCK@@

/* ============= LE PROFIL DU SOL (lot mp-route-profil) =============
   La case « Profil du sol » du menu Affichage (DISP.profile, dans rp_display_v1) ouvre #rp-prof sous la carte, dans .mapwrap : la carte (#mapbox) rétrécit d'autant (--prof-h) et n'est jamais recouverte.
   Le sol est lu le long de chaque branche (grand cercle), d'un échantillon tous les demi-pixels du niveau natif, dans les tuiles d'altitude du relief de DCS, sans dépendre de la case Relief ;
   le cache de ce profil est à lui (PROF.tiles) : il garde l'inconnu (hors des bornes, tuile absente, alpha 0), que les menaces et le pointeur lisent comme 0 m.
   La ligne de vol est une droite d'un point à l'autre, chaque point à son altitude prévue : une indication, jamais une alerte. Par branche : le point le plus haut (les échantillons connus) et la sécurité
   (le plus haut pixel du niveau natif à 9 260 m au plus du segment, plus 300 m, arrondi au-dessus). Avec « Menaces » : la zone vue et la barre « route vue » (celle du halo de la carte). */
const PROF_HEAD = 26;          /* le bandeau replié, à la souris : le bord supérieur de 2 px et l'en-tête */
const PROF_LEG_LINE = 16;      /* la seconde ligne de l'en-tête, la légende, quand elle ne tient pas à droite du titre */
/* La légende tient-elle à droite du titre, sur la ligne de l'en-tête ? (mesurée : polices et espacements de .prof-t et .prof-leg) */
function profLegFits(W, on) {
  const cx = (profLegFits.cx = profLegFits.cx || document.createElement('canvas').getContext('2d')), host = document.getElementById('rp-prof') || PROF.wrap || document.body, fam = getComputedStyle(host).fontFamily;
  const tt = t('prof.title'), lt = t(on ? 'prof.legend' : 'prof.legend.base');
  cx.font = '700 12px ' + fam; const tw = cx.measureText(tt).width + tt.length * 12 * .16;
  cx.font = '500 12px ' + fam; const lw = cx.measureText(lt).width + lt.length * 12 * .03;
  if (!profLegFits.fw && document.fonts && document.fonts.load) {      /* la police embarquée peut ne pas être là au premier rendu : une fois chargée, l'en-tête se mesure de nouveau */
    profLegFits.fw = true;
    Promise.all([document.fonts.load('700 12px ' + fam), document.fonts.load('500 12px ' + fam)]).then(() => { PROF.rsig = ''; profRender(true); }).catch(() => {});
  }
  return 10 + tw + 12 + lw + 48 <= W;
}
const PROF_HEAD_TOUCH = 44;    /* et au doigt (pointer: coarse) : l'en-tête tient le bouton de 44 px */
const PROF_GH_MIN = 60;        /* le graphique d'un petit écran ne descend pas sous 60 px */
const PROF_MAP_MIN = 140;      /* la carte garde 140 px s'il reste de la place */
const PROF_GH = 190;           /* la hauteur du graphique, carte large (au moins THR_NARROW) */
const PROF_GH_NARROW = 130;    /* et en dessous */
const PROF_CORR_M = 9260;      /* le couloir de sécurité : 5 NM de chaque côté */
const PROF_PLUS_M = 300;       /* ajoutés au plus haut du couloir */
const PROF_TILES = 96;         /* tuiles d'altitude gardées au plus, dans un cache qui n'est ni celui du relief ni celui des menaces */
const PROF_BLOCK = 16;         /* le couloir se parcourt par blocs de 16 × 16 pixels */
const PROF_FT = 3.28084;
const PROF_SL_W = 48;          /* la colonne du curseur du haut, collée au bord droit du graphique */
const PROF_SL_MR = 56;         /* la marge droite du graphique quand la colonne est là : la colonne et 8 px */
const PROF_SL_MIN_GH = 100;    /* la colonne n'est là que si le graphique fait au moins 100 px de haut */
const PROF_SL_VAL = 16;        /* la valeur du haut, en tête de la colonne */
const PROF_SL_AUTO = 24;       /* le bouton AUTO, à la souris (44 px au doigt) */
const PROF_TOP_FT = 20000;     /* le haut du curseur : 20 000 ft ... */
const PROF_TOP_M = 6100;       /* ... ou 6 100 m */
const PROF_TXT_UP = 13;        /* un texte de l'échelle (11 px) tient dans le cadre quand sa boîte, 13 px au-dessus de sa ligne de base... */
const PROF_TXT_DN = 3;         /* ... et 3 px dessous, reste dans le graphique */
const PROF_YEL = '#ffd400', PROF_GREEN = '#8fe08f', PROF_LINE = '#f08a6c', PROF_RED = '#c8102e';
const PROF = {
  tiles: new Map(),            /* adresse de la tuile d'altitude → promesse de ses mètres (Float32Array de 65 536, NaN là où l'alpha est 0) ou de null */
  el: null, wrap: null, svg: null, bub: null,
  data: null,                  /* le dernier relevé fini : { key, th, legs, flat, pts, total } */
  key: '', seq: 0, timer: 0, rsig: '', nsig: 'off', shown: false, h: 0, desc: null,
  view: null,                  /* l'échelle du dernier dessin (pour les mesures et le curseur) */
  zones: [],                   /* la zone de chaque menace, au dernier dessin : { id, name, top, runs: [{ d0, d1, s: [{ d, lo }] }] } */
  bars: [],                    /* la barre « route vue » au dernier dessin : [{ d0, d1 }] en mètres depuis le départ */
  cur: null, mark: null, drag: null, failed: '',
  topM: null,                  /* le haut réglé de l'échelle, en mètres ; null : Auto. Un état d'écran : jamais écrit (ni stockage du navigateur, ni fichier de travail) */
  rkey: '', sl: null, sli: null, slv: null, sla: null
};

function profWanted() { return !!DISP.profile && reliefTheatre(S.theatre); }
function profKey() { return JSON.stringify([S.theatre, S.points.map(p => [p.lat, p.lon])]); }
function profUnit() { return t(S.units.altitude === 'ft' ? 'u.ft' : 'u.m'); }
function profGeom() {
  const W = PROF.wrap ? PROF.wrap.clientWidth : 0, WH = PROF.wrap ? PROF.wrap.clientHeight : 0, narrow = W < THR_NARROW, fold = !!DISP.profFold;
  const coarse = !!(window.matchMedia && window.matchMedia('(pointer: coarse)').matches), thrOn = DISP.threats && THR.state === 'ok' && THR.act.length > 0, leg2 = !fold && !profLegFits(W, thrOn), head = (coarse ? PROF_HEAD_TOUCH : PROF_HEAD) + (leg2 ? PROF_LEG_LINE : 0);
  /* sous 760 px, le graphique s'adapte à la place pour que la carte garde 140 px, sans descendre sous 60 px (sous ce plancher, la carte rétrécit) */
  /* (le même calcul, 190 px au plus, pour une carte large dont .mapwrap est très basse : un téléphone en paysage ; à un écran de bureau, rien ne change) */
  const gh = Math.max(PROF_GH_MIN, Math.min(narrow ? PROF_GH_NARROW : PROF_GH, WH - head - PROF_MAP_MIN));
  /* la colonne du curseur du haut : elle tient dans un graphique d'au moins 100 px ; AUTO y fait 44 px au doigt */
  const touch = coarse;
  return { W: W, WH: WH, narrow: narrow, leg2: leg2, gh: gh, head: head, fold: fold, H: Math.round(head + (fold ? 0 : gh)), slOk: gh >= PROF_SL_MIN_GH, btn: touch ? 44 : PROF_SL_AUTO };
}
/* Le haut réglé revient à Auto à chaque changement de route choisie (une autre, une neuve, la choisie supprimée) et de théâtre : la clé est le théâtre et le rid de la route active */
function profGuard() {
  const a = RSET && RSET.routes ? RSET.routes[RSET.active] : null, k = (S ? S.theatre : '') + '|' + (a && a.rid ? a.rid : '');
  if (k !== PROF.rkey) { PROF.rkey = k; PROF.topM = null; }
}

/* ---- le sol : les tuiles d'altitude, l'inconnu gardé ---- */
function profTile(url, meta) {
  const hit = PROF.tiles.get(url);
  if (hit) return hit;
  /* 200 : la tuile ; 404 ou 410 : absente (inconnu, gardé) ; toute autre réponse ou un réseau en échec : une erreur, qui ne se garde pas (le prochain relevé relit) */
  const p = fetch(url, { mode: 'cors' })
    .then(r => { if (r.ok) return r.arrayBuffer(); if (r.status === 404 || r.status === 410) return null; throw new Error('tile ' + r.status); })
    .then(buf => (buf ? reliefPng(buf) : null))
    .then(d => {
      if (!d) return null;
      const out = new Float32Array(RELIEF_N);
      for (let i = 0; i < RELIEF_N; i++) out[i] = reliefM(d, i * 4, meta);       /* NaN : hors carte (alpha 0), inconnu gardé ; sous 0 m : 0 */
      return out;
    });
  p.catch(() => { if (PROF.tiles.get(url) === p) PROF.tiles.delete(url); });
  PROF.tiles.set(url, p);
  while (PROF.tiles.size > PROF_TILES) PROF.tiles.delete(PROF.tiles.keys().next().value);
  return p;
}

/* Une branche : n intervalles égaux de moins d'un demi-pixel du niveau natif (à la plus haute latitude des deux bouts), les bouts exacts ; le sol de chaque échantillon (NaN : inconnu) et le plus haut des connus */
async function profLegRead(a, b, th, meta) {
  const z = meta.maxNativeZoom, n = 256 * Math.pow(2, z), lim = Math.pow(2, z), bb = meta.bounds;
  const L0 = legCalc(a, b), m = L0.km * 1000;
  const phi = Math.max(Math.abs(a.lat), Math.abs(b.lat));
  const cnt = m > 0 ? Math.max(1, Math.ceil(m / (thrMpp(phi, z) / 2))) : 1;
  const lat = new Float64Array(cnt + 1), lon = new Float64Array(cnt + 1), g = new Float32Array(cnt + 1);
  let url = '', tile = null, hi = -1;
  for (let j = 0; j <= cnt; j++) {
    const p = j === 0 ? a : (j === cnt ? b : legDest(a, L0.brg, m * j / cnt / 1000));
    lat[j] = p.lat; lon[j] = p.lon;
    if (p.lat < bb[0][0] || p.lat > bb[1][0] || p.lon < bb[0][1] || p.lon > bb[1][1]) { g[j] = NaN; continue; }
    const X = (p.lon + 180) / 360 * n, Y = thrMercV(p.lat) * n, tx = Math.floor(X / 256), ty = Math.floor(Y / 256);
    if (tx < 0 || ty < 0 || tx >= lim || ty >= lim) { g[j] = NaN; continue; }
    const u = thrTileUrl(th, meta, z, tx, ty);
    if (u !== url) { url = u; tile = await profTile(u, meta); }
    g[j] = tile ? tile[Math.min(255, Math.floor(Y - ty * 256)) * 256 + Math.min(255, Math.floor(X - tx * 256))] : NaN;
    if (g[j] === g[j] && (hi < 0 || g[j] > g[hi])) hi = j;
  }
  return { m: m, brg: L0.brg, n: cnt, lat: lat, lon: lon, g: g, hi: hi, cum: 0, safe: null };
}

/* Le couloir de sécurité d'une branche : le plus haut des pixels du niveau natif dont le centre est à 9 260 m au plus du segment (le grand cercle de a à b), et si l'un d'eux est inconnu
   (hors des bornes, tuile absente ou illisible, alpha 0). Le segment est jugé en 3 D (distance exacte) ; le couloir se parcourt par blocs, une tuile à la fois. */
async function profCorridor(a, b, lg, th, meta) {
  const z = meta.maxNativeZoom, n = 256 * Math.pow(2, z), lim = Math.pow(2, z), bb = meta.bounds, RAD = Math.PI / 180;
  const Re = NAV_R_KM * 1000, ang = PROF_CORR_M / Re, sinT = Math.sin(ang), cosT = Math.cos(ang);
  const vec = (la, lo) => { const p = la * RAD, l = lo * RAD, c = Math.cos(p); return [c * Math.cos(l), c * Math.sin(l), Math.sin(p)]; };
  const dot = (u, v) => u[0] * v[0] + u[1] * v[1] + u[2] * v[2];
  const cross = (u, v) => [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
  const va = vec(a.lat, a.lon), vb = vec(b.lat, b.lon), cr = cross(va, vb), cl = Math.sqrt(dot(cr, cr)), deg = !(cl > 1e-12);
  const nr = deg ? [0, 0, 1] : [cr[0] / cl, cr[1] / cl, cr[2] / cl], w1 = cross(nr, va), w2 = cross(vb, nr), vs = [va[0] + vb[0], va[1] + vb[1], va[2] + vb[2]];
  const acos = x => Math.acos(Math.max(-1, Math.min(1, x)));
  const distM = p => {
    if (deg) return acos(dot(p, va)) * Re;
    if (dot(p, w1) >= 0 && dot(p, w2) >= 0 && dot(p, vs) > 0) return Math.asin(Math.min(1, Math.abs(dot(p, nr)))) * Re;
    return Math.min(acos(dot(p, va)), acos(dot(p, vb))) * Re;
  };
  let la0 = Infinity, la1 = -Infinity, lo0 = Infinity, lo1 = -Infinity;
  for (let j = 0; j <= lg.n; j++) {
    if (lg.lat[j] < la0) la0 = lg.lat[j];
    if (lg.lat[j] > la1) la1 = lg.lat[j];
    if (lg.lon[j] < lo0) lo0 = lg.lon[j];
    if (lg.lon[j] > lo1) lo1 = lg.lon[j];
  }
  const dd = PROF_CORR_M / 111195 * 1.05 + 0.0005, dl = dd / Math.cos(Math.min(89, Math.max(Math.abs(la0), Math.abs(la1)) + dd) * RAD);
  const xa = Math.max(0, Math.floor((lo0 - dl + 180) / 360 * n)), xb = Math.min(n - 1, Math.floor((lo1 + dl + 180) / 360 * n));
  const ya = Math.max(0, Math.floor(thrMercV(Math.min(85, la1 + dd)) * n)), yb = Math.min(n - 1, Math.floor(thrMercV(Math.max(-85, la0 - dd)) * n));
  const out = { h: null, unk: false };
  if (xb < xa || yb < ya) { out.unk = true; return out; }
  const W = xb - xa + 1, H = yb - ya + 1, cL = new Float64Array(W), sL = new Float64Array(W), cP = new Float64Array(H), sP = new Float64Array(H);
  for (let i = 0; i < W; i++) { const l = ((xa + i + 0.5) / n * 360 - 180) * RAD; cL[i] = Math.cos(l); sL[i] = Math.sin(l); }
  for (let j = 0; j < H; j++) { const p = Math.atan(Math.sinh(Math.PI * (1 - 2 * (ya + j + 0.5) / n))); cP[j] = Math.cos(p); sP[j] = Math.sin(p); }
  /* les blocs que le couloir touche, rangés par tuile */
  const groups = new Map();
  for (let by = Math.floor(ya / PROF_BLOCK); by <= Math.floor(yb / PROF_BLOCK); by++) {
    for (let bx = Math.floor(xa / PROF_BLOCK); bx <= Math.floor(xb / PROF_BLOCK); bx++) {
      const X = bx * PROF_BLOCK + PROF_BLOCK / 2, Y = by * PROF_BLOCK + PROF_BLOCK / 2;
      const lon = X / n * 360 - 180, lat = Math.atan(Math.sinh(Math.PI * (1 - 2 * Y / n))) / RAD;
      const rB = (PROF_BLOCK * 0.7072 + 1) * thrMpp(lat, z) * 1.02;
      if (distM(vec(lat, lon)) > PROF_CORR_M + rB) continue;
      const k = (bx >> 4) + '|' + (by >> 4);
      if (!groups.has(k)) groups.set(k, { tx: bx >> 4, ty: by >> 4, blocks: [] });
      groups.get(k).blocks.push([bx, by]);
    }
  }
  const xmin = (bb[0][1] + 180) / 360 * n, xmax = (bb[1][1] + 180) / 360 * n, ymin = thrMercV(bb[1][0]) * n, ymax = thrMercV(bb[0][0]) * n;
  let hmax = -Infinity, known = 0;
  for (const gr of groups.values()) {
    const tx = gr.tx, ty = gr.ty;
    const outside = tx < 0 || ty < 0 || tx >= lim || ty >= lim || (tx + 1) * 256 <= xmin || tx * 256 >= xmax || (ty + 1) * 256 <= ymin || ty * 256 >= ymax;
    const data = outside ? null : await profTile(thrTileUrl(th, meta, z, tx, ty), meta);
    scan: for (const bk of gr.blocks) {
      const px0 = Math.max(xa, bk[0] * PROF_BLOCK), px1 = Math.min(xb, bk[0] * PROF_BLOCK + PROF_BLOCK - 1), py0 = Math.max(ya, bk[1] * PROF_BLOCK), py1 = Math.min(yb, bk[1] * PROF_BLOCK + PROF_BLOCK - 1);
      for (let py = py0; py <= py1; py++) {
        const cp = cP[py - ya], sp = sP[py - ya];
        for (let px = px0; px <= px1; px++) {
          const cx = cL[px - xa] * cp, sx = sL[px - xa] * cp;       /* le point : (cx, sx, sp) */
          let inside;
          if (deg) inside = cx * va[0] + sx * va[1] + sp * va[2] >= cosT;
          else {
            if (Math.abs(cx * nr[0] + sx * nr[1] + sp * nr[2]) > sinT) continue;
            if (cx * w1[0] + sx * w1[1] + sp * w1[2] >= 0 && cx * w2[0] + sx * w2[1] + sp * w2[2] >= 0 && cx * vs[0] + sx * vs[1] + sp * vs[2] > 0) inside = true;
            else inside = cx * va[0] + sx * va[1] + sp * va[2] >= cosT || cx * vb[0] + sx * vb[1] + sp * vb[2] >= cosT;
          }
          if (!inside) continue;
          const xc = px + 0.5, yc = py + 0.5;
          if (!data || xc < xmin || xc > xmax || yc < ymin || yc > ymax) { out.unk = true; if (!data) break scan; continue; }
          const v = data[(py - ty * 256) * 256 + (px - tx * 256)];
          if (v === v) { known++; if (v > hmax) hmax = v; } else out.unk = true;
        }
      }
    }
  }
  if (known) out.h = hmax;
  return out;
}

/* La description du relief : celle des menaces et du Relief (une lecture par théâtre, l'échec gardé) ; si elle a échoué, le profil relit relief.json lui-même, sans rien changer à ce cache */
async function profMeta(th) {
  try { return await reliefDesc(th); } catch (e0) {
    if (PROF.desc && PROF.desc.th === th) return PROF.desc.meta;
    let r;
    try { r = await fetch(RELIEF_BASE + encodeURIComponent(th) + '/relief.json', { cache: 'no-cache' }); } catch (e) { throw { kind: 'net' }; }
    if (r.status !== 200) throw { kind: 'net' };
    let j = null;
    try { j = JSON.parse(await r.text()); } catch (e) { j = null; }
    const m = reliefClean(j);
    if (!m) throw { kind: 'fmt' };
    PROF.desc = { th: th, meta: m };
    return m;
  }
}
/* Un relevé en échec : le bandeau le dit ; la clé est remise à zéro pour que le prochain profSync (la case, un redessin, la route) relance le calcul */
function profFailed(key) {
  PROF.data = { key: key, th: S.theatre, fail: true, legs: [null], flat: null, pts: [], total: 0 };
  PROF.key = '';
  profAfterData();
}

/* Le relevé de la route : le sol de chaque branche, son point le plus haut, son couloir ; un relevé périmé (seq) ne se pose pas */
async function profCompute(seq, key) {
  const th = S.theatre, pts = S.points.map(p => ({ lat: p.lat, lon: p.lon }));
  let meta = null;
  try { meta = await profMeta(th); } catch (e) {
    if (seq !== PROF.seq) return;
    if (!RE.toasted.has(th)) { RE.toasted.add(th); showToast(t(e && e.kind === 'fmt' ? 'relief.err.fmt' : 'relief.err.net'), { type: 'err' }); }
    profFailed(key);
    return;
  }
  const legs = [null];
  let cum = 0;
  try {
    for (let i = 1; i < pts.length; i++) {
      if (seq !== PROF.seq) return;
      const lg = await profLegRead(pts[i - 1], pts[i], th, meta);
      lg.safe = await profCorridor(pts[i - 1], pts[i], lg, th, meta);
      lg.cum = cum; cum += lg.m;
      legs.push(lg);
    }
  } catch (e) {
    if (seq !== PROF.seq) return;
    profFailed(key);
    return;
  }
  if (seq !== PROF.seq) return;
  /* tous les échantillons de la route, bout à bout (le premier d'une branche est le dernier de la précédente) */
  let N = 0;
  legs.forEach((lg, i) => { if (lg) N += lg.n + (i === 1 ? 1 : 0); });
  const flat = { N: N, d: new Float64Array(N), lat: new Float64Array(N), lon: new Float64Array(N), g: new Float32Array(N), leg: new Uint16Array(N) };
  let k = 0;
  legs.forEach((lg, i) => {
    if (!lg) return;
    for (let j = i === 1 ? 0 : 1; j <= lg.n; j++, k++) {
      flat.d[k] = lg.cum + lg.m * j / lg.n; flat.lat[k] = lg.lat[j]; flat.lon[k] = lg.lon[j]; flat.g[k] = lg.g[j]; flat.leg[k] = i;
    }
  });
  const gp = pts.map((p, i) => (i === 0 ? (legs[1] ? legs[1].g[0] : NaN) : (legs[i] ? legs[i].g[legs[i].n] : NaN)));
  PROF.data = { key: key, th: th, fail: false, legs: legs, flat: flat, gp: gp, total: cum };
  profAfterData();
}

/* ---- ce que le relevé dit d'une branche ---- */
function profSafeVal(sf) {
  if (!sf || sf.h == null) return null;
  const h = sf.h + PROF_PLUS_M;
  return S.units.altitude === 'ft' ? Math.ceil(h * PROF_FT / 100 - 1e-9) * 100 : Math.ceil(h / 50 - 1e-9) * 50;
}
function profSafeText(sf) { const v = profSafeVal(sf); return v == null ? '—' : (sf.unk ? '≥ ' : '') + thrNum(v) + ' ' + profUnit(); }
function profHighText(lg) { return !lg || lg.hi < 0 ? '—' : thrAlt(lg.g[lg.hi]); }
function profBold(s) { return esc(s).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>'); }
function profFresh() { return profWanted() && !!PROF.data && !PROF.data.fail && PROF.data.key === profKey(); }
/* La ligne sous la ligne d'une branche, à la feuille de navigation (avant celle des menaces) */
function profNavRow(i) {
  if (!profFresh()) return '';
  const lg = PROF.data.legs[i];
  if (!lg) return '';
  const txt = t('prof.leg', { h: profHighText(lg), s: profSafeText(lg.safe) });
  return '<tr class="prof"><td></td><td colspan="3">' + profBold(txt) + '</td></tr>';
}
function profNavSig() {
  if (!profFresh()) return 'off';
  return JSON.stringify([CURRENT_LANG, S.units.altitude, PROF.data.legs.map(lg => (lg ? [profHighText(lg), profSafeText(lg.safe)] : null))]);
}
function profAfterData() {
  const s = profNavSig();
  if (s !== PROF.nsig) { PROF.nsig = s; renderNav(); }
  profRender();
}

/* ---- la synchronisation : un seul point d'entrée, peu coûteux quand rien n'a changé ---- */
function profSync() {
  profGuard();
  if (!mapCreated || !PROF.el) return;
  if (!profWanted()) {
    if (PROF.shown) profHide();
    PROF.key = ''; PROF.rsig = '';
    clearTimeout(PROF.timer); PROF.seq++;
    if (PROF.nsig !== 'off') { PROF.nsig = 'off'; renderNav(); }
    return;
  }
  const key = profKey();
  if (key !== PROF.key) {
    PROF.key = key;
    clearTimeout(PROF.timer);
    const seq = ++PROF.seq;
    profClearCursor();
    if (S.points.length > 1) PROF.timer = setTimeout(() => { profCompute(seq, key); }, 60);
    else { PROF.data = { key: key, th: S.theatre, fail: false, legs: [null], flat: null, gp: [], total: 0 }; profAfterData(); return; }
  }
  profRender();
}

/* ---- le dessin ---- */
function profNice(x) {
  if (!(x > 0)) return 1;
  const e = Math.pow(10, Math.floor(Math.log10(x))), f = x / e;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * e;
}
function profFmt(v) { return decimal(String(Math.round(v * 100) / 100)); }
function profLegendHtml(on) {
  const col = { '▇': PROF_RED, '▬': PROF_YEL, '━': PROF_YEL, '╍╍': PROF_GREEN };
  return t(on ? 'prof.legend' : 'prof.legend.base').split(' · ').map(s => esc(s).replace(/^(▇|▬|━|╍╍)/, g => '<span style="color:' + col[g] + '">' + g + '</span>')).join(' · ');
}
/* Les menaces qui jugent la route et dont la grille est prête */
function profGrids() {
  const out = [];
  if (!DISP.threats || THR.state !== 'ok') return out;
  thrRouteActs().forEach(a => { const g = THR.grids.get(a.key); if (g) out.push({ a: a, g: g }); });
  return out;
}
/* Où le sol et la grille d'une menace se rencontrent à l'échantillon k : { lo, hi } en mètres, ou null */
function profCell(F, k, a, gr) {
  const nn = 256 * Math.pow(2, gr.g.z), gx = Math.floor((F.lon[k] + 180) / 360 * nn) - gr.g.px0, gy = Math.floor(thrMercV(F.lat[k]) * nn) - gr.g.py0;
  if (gx < 0 || gy < 0 || gx >= gr.g.side || gy >= gr.g.side) return null;
  const idx = gy * gr.g.side + gx, hv = gr.g.hv[idx];
  if (!isFinite(hv)) return null;
  const g = F.g[k];
  let lo = Math.max(g === g ? g : -Infinity, gr.g.g[idx] + hv);
  const hi = gr.g.ceil == null ? Infinity : gr.g.gs + gr.g.ceil;
  if (gr.g.floor != null) lo = Math.max(lo, (g === g ? g : gr.g.g[idx]) + gr.g.floor);          /* le plancher : au moins floor_m au-dessus du sol de l'échantillon */
  return hi < lo ? null : { lo: lo, hi: hi };
}

/* Le bandeau n'est dans la page que s'il est voulu : décoché, .mapwrap est celle de la base */
function profHide() {
  PROF.shown = false;
  profClearCursor();
  if (PROF.el && PROF.el.parentNode) PROF.el.remove();
  profSetH(0);
}
function profSetH(h) {
  if (!PROF.wrap || h === PROF.h) return;
  PROF.h = h;
  if (h) PROF.wrap.style.setProperty('--prof-h', h + 'px');
  else { PROF.wrap.style.removeProperty('--prof-h'); if (!PROF.wrap.getAttribute('style')) PROF.wrap.removeAttribute('style'); }
  if (map && mapCreated) map.invalidateSize({ animate: false });
}

function profRender(keepCursor) {
  if (!mapCreated || !PROF.el || !profWanted()) return;
  profGuard();
  const G = profGeom(), el = PROF.el;
  if (!G.W) return;
  el.setAttribute('aria-label', t('prof.title'));
  el.style.setProperty('--prof-head', G.head + 'px');
  const grids = profGrids(), thrOn = DISP.threats && THR.state === 'ok' && THR.act.length > 0, d = PROF.data, fresh = !!d && d.key === profKey() && !d.fail;
  /* la colonne du curseur du haut : le bandeau déplié, le graphique dessiné, au moins 100 px de haut ; absente, l'échelle est en Auto */
  G.col = fresh && !G.fold && S.points.length >= 2 && G.slOk;
  const sig = JSON.stringify([fresh ? d.key : '', S.points.map(p => [p.name, p.alt, p.altRef]), CURRENT_LANG, S.units.altitude, S.units.distance, G.W, G.gh, G.head, G.fold, !!d && d.fail && d.key === profKey(), THR.ver, grids.map(x => x.a.key + '|' + x.a.name),
    DISP.threats, THR.state, THR.spans, S.points.length].concat(G.col ? [1, PROF.topM] : []));
  PROF.shown = true;
  if (!el.parentNode) PROF.wrap.appendChild(el);
  profSetH(G.H);
  if (PROF.sl && PROF.sl.hidden === G.col) PROF.sl.hidden = !G.col;
  if (sig === PROF.rsig) return;
  PROF.rsig = sig;
  const keep = keepCursor && PROF.cur !== null ? PROF.cur : null;       /* le curseur du haut ne déplace pas le curseur du profil : il se redessine au même échantillon */
  profClearCursor();
  /* l'en-tête */
  el.classList.toggle('prof-fold', G.fold);
  el.classList.toggle('prof-narrow', G.narrow);
  el.style.height = G.H + 'px';
  el.querySelector('.prof-t').textContent = t('prof.title');
  const lg = el.querySelector('.prof-leg');
  el.classList.toggle('prof-leg2', G.leg2);
  lg.hidden = G.fold;
  if (!G.fold) lg.innerHTML = profLegendHtml(thrOn);
  const fb = el.querySelector('.prof-fb');
  fb.textContent = G.fold ? '▴' : '▾';
  fb.setAttribute('aria-label', t(G.fold ? 'prof.unfold' : 'prof.fold'));
  fb.title = t(G.fold ? 'prof.unfold' : 'prof.fold');
  fb.setAttribute('aria-expanded', G.fold ? 'false' : 'true');
  const gbox = el.querySelector('.prof-g');
  gbox.hidden = G.fold;
  PROF.view = null; PROF.zones = []; PROF.bars = [];
  if (G.fold) return;
  const svg = PROF.svg;
  svg.setAttribute('aria-label', t('prof.title'));
  svg.setAttribute('width', G.W); svg.setAttribute('height', G.gh); svg.setAttribute('viewBox', '0 0 ' + G.W + ' ' + G.gh);
  if (S.points.length < 2) {
    svg.innerHTML = '<text x="' + (G.W / 2) + '" y="' + (G.gh / 2) + '" text-anchor="middle" class="prof-empty">' + esc(t('prof.empty')) + '</text>';
    return;
  }
  if (!fresh) {
    if (d && d.fail && d.key === profKey()) {
      const parts = t('prof.err').split(/([:：]) /), l1 = parts.length > 2 ? parts[0] + parts[1] : parts[0], l2 = parts.length > 2 ? parts.slice(2).join('') : '';
      svg.innerHTML = '<text x="' + (G.W / 2) + '" y="' + (G.gh / 2 - (l2 ? 4 : -4)) + '" text-anchor="middle" class="prof-empty prof-err">' + esc(l1) + '</text>' + (l2 ? '<text x="' + (G.W / 2) + '" y="' + (G.gh / 2 + 14) + '" text-anchor="middle" class="prof-empty prof-err">' + esc(l2) + '</text>' : '');
    } else svg.innerHTML = '';
    return;
  }
  svg.innerHTML = profSvg(G, d, grids);
  profSlSync(G);
  if (keep !== null && PROF.view && d.flat && keep < d.flat.N) profCursorShow(keep);
}
/* La colonne du curseur : ses bornes, sa valeur et son état suivent l'échelle qui vient d'être dessinée */
function profSlSync(G) {
  const v = PROF.view, sl = PROF.sl;
  if (!sl || !v || !G.col) return;
  const txt = thrNum(v.top) + ' ' + profUnit();
  sl.style.top = (G.head - 2) + 'px';
  sl.style.height = G.gh + 'px';
  sl.style.setProperty('--prof-sll', Math.max(20, G.gh - PROF_SL_VAL - G.btn) + 'px');
  PROF.sla.style.height = G.btn + 'px';
  PROF.slv.textContent = txt;
  const i = PROF.sli;
  i.min = String(v.sMin); i.max = String(v.sMax); i.step = String(v.sStep);
  const val = v.set ? v.top : Math.min(v.sMax, Math.max(v.sMin, Math.ceil(v.top / v.sStep - 1e-9) * v.sStep));       /* en Auto, la poignée se tient au haut automatique (arrondi au pas), bornes comprises */
  if (parseFloat(i.value) !== val) i.value = String(val);
  i.setAttribute('aria-label', t('prof.top'));
  i.setAttribute('aria-valuetext', txt);
  PROF.sla.setAttribute('aria-pressed', v.set ? 'false' : 'true');
}

function profSvg(G, d, grids) {
  const F = d.flat, N = F.N, D = Math.max(d.total, 1), pts = S.points, ft = S.units.altitude === 'ft', uf = ft ? 1 / FT_M : 1, nm = S.units.distance === 'nm';
  let ml = G.narrow ? 36 : 42, pw;
  const mr = G.col ? PROF_SL_MR : 8, mt = G.narrow ? 16 : 18, axisY = G.gh - 18;
  /* l'élévation de la ligne de vol à chaque point : l'altitude en MER, ou le sol au point (inconnu : 0) plus l'altitude en SOL */
  const el = pts.map((p, i) => (p.altRef === 'AGL' ? p.alt + (d.gp[i] === d.gp[i] ? d.gp[i] : 0) : p.alt));
  const pd = []; { let c = 0; pts.forEach((p, i) => { if (i > 0) c += d.legs[i].m; pd.push(c); }); }
  /* l'échelle verticale : le sol connu, la ligne, les deux chiffres de chaque branche ; jamais les plafonds */
  let vlo = Infinity, vhi = -Infinity;
  const see = v => { if (v === v && isFinite(v)) { if (v < vlo) vlo = v; if (v > vhi) vhi = v; } };
  for (let k = 0; k < N; k++) see(F.g[k]);
  el.forEach(see);
  d.legs.forEach(lg => { if (!lg) return; if (lg.hi >= 0) see(lg.g[lg.hi]); const sv = profSafeVal(lg.safe); if (sv != null) see(ft ? sv * FT_M : sv); });
  if (!isFinite(vlo)) { vlo = 0; vhi = 1000; }
  const span0 = Math.max(vhi - vlo, 50), pad = span0 * 0.1;
  const nt = Math.max(axisY - mt < 60 ? 1 : 3, Math.min(6, Math.floor((axisY - mt) / 34)));       /* un graphique de 60 px : peu de graduations, lisibles */
  /* le bas de l'échelle : le plus bas de ce qui est dessiné moins une petite marge (20 m ou 4 % de l'étendue), jamais sous 0 (aucun sol sous le niveau de la mer) ; il n'est pas arrondi au pas */
  const vb = Math.max(0, vlo - Math.max(20, (vhi - vlo) * 0.04));
  let step = profNice(((vhi + pad) - vb) * uf / nt);
  let ulo = vb * uf;
  let uhi = Math.ceil((vhi + pad) * uf / step) * step;
  if (uhi <= ulo) uhi = ulo + step;
  /* le haut réglé (le curseur) : de 300 m au-dessus du bas (arrondi au pas du curseur) à 20 000 ft, ou au haut automatique arrondi s'il est plus haut ; le bas reste celui d'au-dessus, le pas et les graduations suivent ce haut.
     Sans colonne (graphique trop bas, bandeau replié), l'échelle est en Auto. */
  const sStep = ft ? 500 : 100, sMin = Math.ceil((vb + PROF_PLUS_M) * uf / sStep - 1e-9) * sStep;
  const sMax = Math.max(sMin, ft ? PROF_TOP_FT : PROF_TOP_M, Math.ceil(uhi / sStep - 1e-9) * sStep);
  const set = !!G.col && PROF.topM !== null;
  if (set) {
    uhi = Math.min(sMax, Math.max(sMin, Math.round(PROF.topM * uf / sStep) * sStep));
    step = profNice((uhi - vb * uf) / nt);
    ulo = vb * uf;
  }
  /* la marge de gauche tient l'étiquette la plus longue : la graduation du haut, qui porte l'unité */
  const nTop = Math.floor(uhi / step + 1e-6);
  { const cx = (profSvg.cx = profSvg.cx || document.createElement('canvas').getContext('2d')); cx.font = '10px ' + getComputedStyle(PROF.svg).fontFamily;
    ml = Math.max(ml, Math.ceil(cx.measureText(thrNum(nTop * step) + ' ' + profUnit()).width) + 8); }
  pw = G.W - ml - mr;
  const X = dm => ml + dm / D * pw, Y = vm => mt + (1 - (vm * uf - ulo) / (uhi - ulo)) * (axisY - mt);
  const topM = uhi / uf;
  PROF.view = { W: G.W, gh: G.gh, ml: ml, mr: mr, mt: mt, axisY: axisY, pw: pw, D: D, ulo: ulo, uhi: uhi, uf: uf, X: X, Y: Y, col: !!G.col, set: set, top: uhi, sMin: sMin, sMax: sMax, sStep: sStep };
  let s = '<defs><clipPath id="prof-clip"><rect x="' + ml + '" y="' + mt + '" width="' + pw + '" height="' + (axisY - mt) + '"/></clipPath>' +
    (set ? '<clipPath id="prof-clip-top"><rect x="0" y="' + mt + '" width="' + G.W + '" height="' + (G.gh - mt) + '"/></clipPath>' : '') + '</defs>';
  /* réglé, ce qui dépasse le haut est coupé (le sol, la ligne de vol, les deux chiffres) ; un texte qui ne tient pas dans le cadre ne se dessine pas */
  const cg = set ? '<g clip-path="url(#prof-clip-top)">' : '', ce = set ? '</g>' : '';
  /* la grille et les axes : les multiples du pas au-dessus du bas, étiquetés par leur valeur (ASL) */
  for (let n = Math.ceil(ulo / step - 1e-9); n * step <= uhi + step * 1e-6; n++) {
    const v = n * step, y = mt + (1 - (v - ulo) / (uhi - ulo)) * (axisY - mt);
    s += '<line x1="' + ml + '" x2="' + (G.W - mr) + '" y1="' + y.toFixed(2) + '" y2="' + y.toFixed(2) + '" class="prof-grid"/><text x="' + (ml - 4) + '" y="' + (y + 3.5).toFixed(2) + '" text-anchor="end" class="prof-ax">' + esc(thrNum(v) + (n === nTop ? ' ' + profUnit() : '')) + '</text>';
  }
  const dtot = D / 1000 / (nm ? NM_KM : 1), dstep = profNice(dtot / Math.max(2, Math.floor(pw / 90)));
  for (let v = 0; v <= dtot + dstep * 1e-6; v += dstep) {
    const x = ml + v / dtot * pw;
    s += '<line x1="' + x.toFixed(2) + '" x2="' + x.toFixed(2) + '" y1="' + axisY + '" y2="' + (axisY + 3) + '" class="prof-axis"/><text x="' + x.toFixed(2) + '" y="' + (G.gh - 3) + '" text-anchor="' + (v === 0 ? 'start' : (x > G.W - 24 ? 'end' : 'middle')) + '" class="prof-ax">' + esc(profFmt(v) + (v === 0 ? ' ' + t(nm ? 'u.nm' : 'u.km') : '')) + '</text>';
  }
  s += '<line x1="' + ml + '" x2="' + (G.W - mr) + '" y1="' + axisY + '" y2="' + axisY + '" class="prof-axis"/>';
  /* le sol : un remplissage par suite d'échantillons connus, le bord par-dessus ; un trou là où le sol est inconnu */
  let fill = '', edge = '', run = [];
  const flush = () => {
    if (run.length) {
      let p = 'M' + run[0][0].toFixed(1) + ',' + axisY;
      run.forEach(q => { p += 'L' + q[0].toFixed(1) + ',' + q[1].toFixed(1); });
      fill += p + 'L' + run[run.length - 1][0].toFixed(1) + ',' + axisY + 'Z';
      edge += 'M' + run.map(q => q[0].toFixed(1) + ',' + q[1].toFixed(1)).join('L');
    }
    run = [];
  };
  for (let k = 0; k < N; k++) {
    const g = F.g[k];
    if (g !== g) { flush(); continue; }
    const x = X(F.d[k]), y = Y(g), last = run[run.length - 1];
    if (last && x - last[0] < 0.5) { if (y < last[1]) last[1] = y; continue; }
    run.push([x, y]);
  }
  flush();
  s += cg + '<path d="' + fill + '" class="prof-fill"/><path d="' + edge + '" class="prof-edge"/>' + ce;
  /* les menaces : la zone, une seule teinte (l'union), puis le nom de chacune */
  const zones = [];
  let zs = '', names = '';
  grids.forEach(x => {
    const runs = [];
    let cur = null;
    const top = x.g.ceil == null ? Infinity : x.g.gs + x.g.ceil;
    for (let k = 0; k < N; k++) {
      const c = profCell(F, k, x.a, x);
      if (c) { if (!cur) { cur = { d0: 0, d1: 0, s: [] }; runs.push(cur); } cur.s.push({ k: k, d: F.d[k], lo: c.lo }); } else cur = null;
    }
    runs.forEach(r => {
      const k0 = r.s[0].k, k1 = r.s[r.s.length - 1].k;
      r.d0 = k0 > 0 ? (F.d[k0 - 1] + F.d[k0]) / 2 : F.d[k0];
      r.d1 = k1 < N - 1 ? (F.d[k1] + F.d[k1 + 1]) / 2 : F.d[k1];
      r.s.forEach(q => { const k = q.k; q.xl = k > 0 ? (F.d[k - 1] + F.d[k]) / 2 : F.d[k]; q.xr = k < N - 1 ? (F.d[k] + F.d[k + 1]) / 2 : F.d[k]; });
    });
    zones.push({ id: x.a.sys.id, name: x.a.name, top: top, runs: runs });
    const yT = top === Infinity ? mt : Math.max(mt, Y(Math.min(top, topM)));
    let big = null;
    runs.forEach(r => {
      /* un seul tracé par suite : le haut d'un trait, le bas en marches ; en pixels de 0,5 pour que le tracé reste court */
      const bins = [];
      r.s.forEach(q => {
        const xl = X(q.xl), xr = X(q.xr), yb = Math.min(axisY, Math.max(mt, Y(Math.min(q.lo, topM))));
        const last = bins[bins.length - 1];
        if (last && xl - last.xl < 0.5) { last.xr = xr; if (yb > last.yb) last.yb = yb; } else bins.push({ xl: xl, xr: xr, yb: yb });
      });
      let p = 'M' + bins[0].xl.toFixed(2) + ',' + yT.toFixed(2) + 'L' + bins[bins.length - 1].xr.toFixed(2) + ',' + yT.toFixed(2);
      for (let i = bins.length - 1; i >= 0; i--) p += 'L' + bins[i].xr.toFixed(2) + ',' + bins[i].yb.toFixed(2) + 'L' + bins[i].xl.toFixed(2) + ',' + bins[i].yb.toFixed(2);
      zs += '<path d="' + p + 'Z" class="prof-zone" data-th="' + esc(x.a.sys.id) + '" data-d0="' + (r.d0 / 1000).toFixed(3) + '" data-d1="' + (r.d1 / 1000).toFixed(3) + '"/>';
      if (!big || r.d1 - r.d0 > big.d1 - big.d0) big = r;
    });
    if (big && X(big.d1) - X(big.d0) >= 14) {
      const lows = big.s.map(q => Math.min(q.lo, topM)), lo = lows.reduce((u, v) => u + v, 0) / lows.length;
      const ym = (yT + Math.min(axisY, Math.max(mt, Y(lo)))) / 2;
      if (!set || (ym + 4 - PROF_TXT_UP >= mt && ym + 4 + PROF_TXT_DN <= axisY)) names += '<text x="' + ((X(big.d0) + X(big.d1)) / 2).toFixed(1) + '" y="' + (ym + 4).toFixed(1) + '" text-anchor="middle" class="prof-zname">' + esc(x.a.name) + '</text>';
    }
  });
  PROF.zones = zones;
  if (zs) s += '<g clip-path="url(#prof-clip)" opacity="0.55" fill="' + PROF_RED + '">' + zs + '</g>' + names;
  /* les deux chiffres de chaque branche : le point le plus haut (trait jaune, point) et la sécurité (tirets verts) */
  s += cg;
  d.legs.forEach((lg, i) => {
    if (!lg) return;
    const x0 = X(lg.cum), x1 = X(lg.cum + lg.m);
    const sv = profSafeVal(lg.safe);
    if (sv != null) {
      const y = Y(ft ? sv * FT_M : sv);
      s += '<line x1="' + x0.toFixed(2) + '" x2="' + x1.toFixed(2) + '" y1="' + y.toFixed(2) + '" y2="' + y.toFixed(2) + '" class="prof-safe" data-leg="' + i + '"/>' +
        (!set || (y - 3 - PROF_TXT_UP >= mt && y - 3 + PROF_TXT_DN <= axisY) ? '<text x="' + (x0 + 4).toFixed(1) + '" y="' + (y - 3).toFixed(1) + '" class="prof-sv" data-leg="' + i + '">' + esc((lg.safe.unk ? '≥ ' : '') + thrNum(sv)) + '</text>' : '');
    }
    if (lg.hi >= 0) {
      const hv = lg.g[lg.hi], y = Y(hv), xm = X(lg.cum + lg.m * lg.hi / lg.n);
      s += '<line x1="' + x0.toFixed(2) + '" x2="' + x1.toFixed(2) + '" y1="' + y.toFixed(2) + '" y2="' + y.toFixed(2) + '" class="prof-high" data-leg="' + i + '"/><circle cx="' + xm.toFixed(2) + '" cy="' + y.toFixed(2) + '" r="3" class="prof-hdot" data-leg="' + i + '"/>';
    }
  });
  s += ce;
  /* la route vue : un trait de 5 px sous l'axe, sur les suites que la carte souligne (le halo) ; celles de la route d'aujourd'hui seulement */
  if (DISP.threats && THR.state === 'ok' && grids.length && THR.spans && THR.spans.pk === JSON.stringify(pts.map(p => [p.lat, p.lon, p.alt, p.altRef]))) THR.spans.list.forEach(b => {
    s += '<rect x="' + X(b.d0).toFixed(2) + '" y="' + (axisY + 1) + '" width="' + Math.max(1, X(b.d1) - X(b.d0)).toFixed(2) + '" height="5" class="prof-seen" data-d0="' + (b.d0 / 1000).toFixed(3) + '" data-d1="' + (b.d1 / 1000).toFixed(3) + '"/>';
    PROF.bars.push({ d0: b.d0, d1: b.d1 });
  });
  /* la ligne de vol : une droite d'un point à l'autre, chaque point à son altitude prévue ; aucune marque quand elle passe sous le sol */
  s += cg + '<polyline points="' + pts.map((p, i) => X(pd[i]).toFixed(2) + ',' + Y(el[i]).toFixed(2)).join(' ') + '" class="prof-line"/>';
  pts.forEach((p, i) => { s += '<circle cx="' + X(pd[i]).toFixed(2) + '" cy="' + Y(el[i]).toFixed(2) + '" r="3.5" class="prof-pt"/>'; });
  s += ce;
  /* chaque point : un trait pointillé et, en tête, « n NOM » (coupé à 4 lettres sous 760 px, sauf le premier et le dernier) ; un nom qui en recouvre un autre s'efface, jamais le premier ni le dernier */
  const lbls = pts.map((p, i) => {
    const nm0 = typeof p.name === 'string' ? p.name.trim() : '', nm1 = G.narrow && i > 0 && i < pts.length - 1 ? nm0.slice(0, 4) : nm0, txt = i + (nm1 ? ' ' + nm1 : ''), w = txt.length * 6.2, x = X(pd[i]);
    const l = Math.max(2, Math.min(G.W - 46 - w, x - w / 2));
    return { i: i, txt: txt, l: l, r: l + w, x: x };
  });
  s += lbls.map(q => '<line x1="' + q.x.toFixed(2) + '" x2="' + q.x.toFixed(2) + '" y1="' + (mt - 2) + '" y2="' + axisY + '" class="prof-vert"/>').join('');
  const shown = [];
  lbls.forEach((q, n) => {
    const hit = () => shown.length && q.l < shown[shown.length - 1].r + 3;
    if (n === lbls.length - 1) { while (shown.length > 1 && hit()) shown.pop(); }       /* la dernière reste toujours, revérifiée contre la dernière étiquette gardée */
    else if (hit()) return;
    shown.push(q);
  });
  shown.forEach(q => { s += '<text x="' + q.l.toFixed(1) + '" y="' + (mt - 6) + '" class="prof-pn" data-i="' + q.i + '">' + esc(q.txt) + '</text>'; });
  s += '<g id="prof-cur"></g>';
  return s;
}

/* ---- le curseur : un trait jaune, un rond sur le sol, une bulle, et un rond jaune sur la carte au même point de la route ---- */
function profClearCursor() {
  PROF.cur = null;
  const g = PROF.svg ? PROF.svg.querySelector('#prof-cur') : null;
  if (g) g.innerHTML = '';
  if (PROF.bub) PROF.bub.hidden = true;
  if (PROF.mark) { if (map) map.removeLayer(PROF.mark); PROF.mark = null; }
}
function profCursorAt(clientX) {
  const d = PROF.data, v = PROF.view;
  if (!d || d.fail || !d.flat || !v || d.key !== profKey()) return;
  const F = d.flat, r = PROF.svg.getBoundingClientRect();
  const dm = (Math.max(v.ml, Math.min(v.W - v.mr, clientX - r.left)) - v.ml) / v.pw * v.D;
  let lo = 0, hi = F.N - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (F.d[mid] <= dm) lo = mid; else hi = mid; }
  profCursorShow(Math.abs(F.d[lo] - dm) <= Math.abs(F.d[hi] - dm) ? lo : hi);
}
function profCursorShow(k) {
  const d = PROF.data, v = PROF.view, F = d.flat;
  PROF.cur = k;
  const xs = v.X(F.d[k]), g = F.g[k], known = g === g;
  let txt = fmtDist(F.d[k] / 1000) + ' · ' + t('prof.ground') + ' ' + (known ? thrNum(altValue(g)) + ' ' + profUnit() : '—');
  const seen = [];
  profGrids().forEach(x => { const c = profCell(F, k, x.a, x); if (c) seen.push({ lo: c.lo, n: x.a.name }); });
  if (seen.length) {
    seen.sort((a, b) => a.lo - b.lo);
    txt += ' · ' + t('prof.seen', { v: thrAlt(seen[0].lo), n: seen.map(q => q.n).join(', ') });
  }
  PROF.svg.querySelector('#prof-cur').innerHTML = '<line x1="' + xs.toFixed(2) + '" x2="' + xs.toFixed(2) + '" y1="' + v.mt + '" y2="' + v.axisY + '" class="prof-cl"/>' +
    (known && v.Y(g) >= v.mt ? '<circle cx="' + xs.toFixed(2) + '" cy="' + v.Y(g).toFixed(2) + '" r="4" class="prof-cd"/>' : '');       /* un sol au-dessus du haut réglé : pas de rond hors du cadre */
  const b = PROF.bub;
  b.textContent = txt;
  b.style.maxWidth = v.col ? (v.W - PROF_SL_W - 4) + 'px' : '';       /* avec la colonne, la bulle s'arrête à son bord gauche et passe à la ligne */
  b.hidden = false;
  const bw = b.offsetWidth;
  const rl = v.col ? v.W - PROF_SL_W - 2 : v.W - 2;       /* la bulle ne recouvre pas la colonne du curseur du haut */
  let left = xs + 8;
  if (left + bw > rl) left = xs - 8 - bw;
  b.style.left = Math.max(2, Math.min(rl - bw, left)) + 'px';
  const ll = L.latLng(F.lat[k], F.lon[k]);
  if (!PROF.mark) PROF.mark = L.marker(ll, { icon: L.divIcon({ className: 'rp-prof-dot', iconSize: [14, 14], iconAnchor: [7, 7] }), interactive: false, keyboard: false, zIndexOffset: 1000 }).addTo(map);
  else PROF.mark.setLatLng(ll);
}

function profInit() {
  PROF.wrap = document.querySelector('.mapwrap');
  if (!PROF.wrap) return;
  const el = document.createElement('div');
  el.id = 'rp-prof';
  el.setAttribute('role', 'region');
  el.innerHTML = '<div class="prof-h"><b class="prof-t"></b><span class="prof-leg"></span><button type="button" class="prof-fb" aria-expanded="true"></button></div>' +
    '<div class="prof-g"><svg class="prof-svg" xmlns="http://www.w3.org/2000/svg" role="img" focusable="false" width="0" height="0"></svg><div class="prof-bub" role="status" hidden></div></div>' +
    '<div class="prof-sl" hidden><div class="prof-slv" aria-hidden="true"></div><div class="prof-slt"><input type="range" class="prof-sli" aria-orientation="vertical" min="0" max="1" step="1" value="0"></div><button type="button" class="prof-sla" aria-pressed="true">AUTO</button></div>';
  PROF.el = el;
  PROF.sl = el.querySelector('.prof-sl'); PROF.slv = el.querySelector('.prof-slv'); PROF.sli = el.querySelector('.prof-sli'); PROF.sla = el.querySelector('.prof-sla');
  PROF.svg = el.querySelector('.prof-svg'); PROF.bub = el.querySelector('.prof-bub');
  PROF.el.querySelector('.prof-fb').addEventListener('click', () => { DISP.profFold = !DISP.profFold; saveDisplay(); profRender(); });
  const gb = PROF.el.querySelector('.prof-g');
  gb.addEventListener('pointerdown', e => {
    if (e.pointerType !== 'mouse') { try { gb.setPointerCapture(e.pointerId); } catch (x) { /* ignore */ } PROF.drag = e.pointerId; }
    profCursorAt(e.clientX);
  });
  gb.addEventListener('pointermove', e => { if (e.pointerType === 'mouse' || PROF.drag === e.pointerId) profCursorAt(e.clientX); });
  const up = e => { if (PROF.drag === e.pointerId) PROF.drag = null; };
  gb.addEventListener('pointerup', up);
  gb.addEventListener('pointercancel', up);
  /* la colonne du curseur du haut est hors du graphique : la toucher, la glisser ou y passer la souris ne déplace pas le curseur du profil, n'ouvre pas sa bulle et ne touche pas à la carte */
  const sl = PROF.sl;
  gb.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse' && !(e.relatedTarget && sl.contains(e.relatedTarget))) profClearCursor(); });
  sl.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse' && !(e.relatedTarget && gb.contains(e.relatedTarget))) profClearCursor(); });
  document.addEventListener('pointerdown', e => { if (PROF.cur !== null && e.pointerType !== 'mouse' && !gb.contains(e.target) && !sl.contains(e.target)) profClearCursor(); }, true);
  PROF.sli.addEventListener('input', () => {
    profGuard();
    const x = parseFloat(PROF.sli.value);
    if (!isFinite(x)) return;
    PROF.topM = x / (S.units.altitude === 'ft' ? 1 / FT_M : 1);
    profRender(true);
  });
  PROF.sla.addEventListener('click', () => { PROF.topM = null; profRender(true); });
  if (window.ResizeObserver) new ResizeObserver(() => profSync()).observe(PROF.wrap);
}

/* Les aérodromes du théâtre choisi, dans leur panneau (au-dessus de la grille, sous les références et la route).
   Tous les marqueurs sont portés par la couche ; le zoom décide de ce qui se dessine (classes du panneau, CSS). */
function syncAfZoom() {
  const pane = map.getPane('airfields');
  const z = map.getZoom();
  [['afz7', 7], ['afz9', 9], ['afz10', 10], ['afz12', 12]].forEach(c => pane.classList.toggle(c[0], z >= c[1]));
}

function syncAirfieldsNow() {
  if (!mapCreated) return;
  const list = airfieldsOf(S.theatre);
  const key = list && S.ui.airfields ? S.theatre : '';
  if (key === afKey) return;
  afKey = key;
  if (afLayer) { map.removeLayer(afLayer); afLayer = null; }
  if (!key) return;
  afLayer = L.layerGroup();
  list.forEach(a => {
    const heli = a[3] === 'h';
    const mk = L.marker([a[1], a[2]], {
      pane: 'airfields', keyboard: false, title: a[0],
      icon: L.divIcon({
        className: 'af-icon ' + (heli ? 'af-h' : 'af-a'), iconSize: heli ? [10, 10] : [12, 12], iconAnchor: heli ? [5, 5] : [6, 6],
        html: (heli ? '<b>H</b>' : '') + '<span class="af-name">' + esc(a[0]) + '</span>'
      })
    });
    mk.lqObj = { kind: 'af', ref: a };
    mk.on('click', ev => {
      L.DomEvent.stop(ev);
      if (tapMode === 'read') ficheOpen(a[0], heli);      /* en mode Lire, le terrain ouvre sa fiche et ne pose rien */
      else addFromAirfield(a[1], a[2], a[0].toUpperCase());
    });
    mk.addTo(afLayer);
  });
  afLayer.addTo(map);
}

/* Les aérodromes sont des obstacles pour les villes : elles se recalculent quand ils changent */
function syncAirfields() {
  syncAirfieldsNow();
  syncTowns();
}

/* ============= VILLES DCS ============= */
/* Les villes du théâtre, dans leur panneau « towns » (z-index 370 : au-dessus de la grille, sous les calques et les aérodromes).
   À partir du zoom 10, posées sans chevauchement : les villes proches de la route d'abord, puis un ordre stable ; elles évitent aussi
   les points de la route, les références, les boîtes de branche et les aérodromes affichés. Le résultat ne dépend que de la vue,
   de la route et des obstacles. */
const TOWNS_ZOOM = 10;         /* les villes se dessinent à partir de ce zoom */
const TW_NEAR_NM = 10;         /* groupe A : les villes à 10 NM ou moins de la route */
const TW_DOT = 5;              /* le point : 5 px */
const TW_GAP = 4;              /* du point au nom : 4 px */
const TW_H = 13;               /* hauteur de la ligne du nom */
const TW_MARGIN = 2;           /* marge de l'étiquette, tout autour, pour la pose : 2 px à partir du zoom 11 */
const TW_MARGIN_Z10 = 8;       /* ... et 8 px au zoom 10 (zoom < 11) */
const TW_PAD = 0.1;            /* emprise des candidates : la vue agrandie de 10 % de chaque côté */
const TW_FONT = '500 11px Oswald, "Arial Narrow", sans-serif';
const TW_FONT_CAP = '700 11px Oswald, "Arial Narrow", sans-serif';   /* le nom d'une ville « capitales » : Oswald 700 */
function twMargin(z) { return z < 11 ? TW_MARGIN_Z10 : TW_MARGIN; }

let twLayer = null;            /* le groupe des étiquettes posées, dans l'ordre de priorité */
let twSig = '';                /* ce qui est posé (théâtre, villes, côtés) : inchangé, le DOM n'est pas refait */
let twHold = false;            /* vrai pendant un glisser (un point, une référence, une boîte) : rien n'est recalculé */
let twInfo = null;             /* le dernier calcul (candidates, obstacles), pour les contrôles */
let twCtx = null;
const twWidths = new Map();    /* largeur du nom, à la police réelle, par nom */
const twLists = {};            /* par théâtre : les villes dans l'ordre stable (capitales d'abord, puis FNV-1a, puis nom) */

let twHoldT = 0;
function twDragStart() { twHold = true; clearTimeout(twHoldT); twHoldT = setTimeout(() => { twHold = false; }, 60000); }
/* Le clic qui suit le lâcher d'un glisser n'agit sur rien : armé ici, remis à faux à la tâche suivante (un clic venu plus tard, ou du clavier, passe) ; lqBind le lit */
let twDropClick = false;
function twDragEnd() {
  twHold = false; clearTimeout(twHoldT);
  twDropClick = true;
  setTimeout(() => { twDropClick = false; }, 0);
}

function townsOf(theatre) { return Object.prototype.hasOwnProperty.call(TOWNS, theatre) ? TOWNS[theatre] : null; }

/* FNV-1a 32 bits du nom en UTF-8 (base 0x811c9dc5, multiplicateur 0x01000193), non signé */
function fnv1a(s) {
  const b = new TextEncoder().encode(s);
  let h = 0x811c9dc5;
  for (let i = 0; i < b.length; i++) h = Math.imul(h ^ b[i], 0x01000193) >>> 0;
  return h >>> 0;
}

/* Un nom entièrement en capitales : au moins une lettre, aucune minuscule */
function twIsCaps(n) { return /\p{L}/u.test(n) && !/\p{Ll}/u.test(n); }

function twList(theatre) {
  if (twLists[theatre]) return twLists[theatre];
  const raw = townsOf(theatre);
  if (!raw) return null;
  const list = raw.map((a, i) => ({ i: i, n: a[0], lat: a[1], lon: a[2], caps: twIsCaps(a[0]), h: fnv1a(a[0]) }));
  list.sort((a, b) => (a.caps === b.caps ? 0 : a.caps ? -1 : 1) || (a.h - b.h) || (a.n < b.n ? -1 : a.n > b.n ? 1 : 0));
  twLists[theatre] = list;
  return list;
}

/* La largeur du nom (sans ses espaces de bout, que la page ne dessine pas), à la police réelle (graisse comprise : 700 pour un nom
   entièrement en capitales, 500 sinon), mise en cache par nom */
function twWidth(name) {
  let w = twWidths.get(name);
  if (w !== undefined) return w;
  const k = name.trim();
  try {
    if (!twCtx) twCtx = document.createElement('canvas').getContext('2d');
    twCtx.font = twIsCaps(name) ? TW_FONT_CAP : TW_FONT;
    w = twCtx.measureText(k).width;
  } catch (e) { w = k.length * 6; }
  twWidths.set(name, w);
  return w;
}

/* Distance de la ville à la route : au segment le plus proche entre deux points consécutifs (sur la sphère du bloc de coordonnées) ;
   un seul point : la distance à ce point */
function twVec(lat, lon) {
  const la = lat * Math.PI / 180, lo = lon * Math.PI / 180, c = Math.cos(la);
  return [c * Math.cos(lo), c * Math.sin(lo), Math.sin(la)];
}
function twCross(a, b) { return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]; }
function twDot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
function twAngle(a, b) { const c = twCross(a, b); return Math.atan2(Math.hypot(c[0], c[1], c[2]), twDot(a, b)); }

function twRoutePrep() {
  const v = S.points.map(p => twVec(p.lat, p.lon));
  const segs = [];
  for (let i = 1; i < v.length; i++) {
    const n = twCross(v[i - 1], v[i]), l = Math.hypot(n[0], n[1], n[2]);
    segs.push({ a: v[i - 1], b: v[i], n: l > 1e-12 ? [n[0] / l, n[1] / l, n[2] / l] : null });
  }
  return { v: v, segs: segs };
}

/* → km ; Infinity sans point */
function twRouteDistKm(P, rt) {
  if (!rt.v.length) return Infinity;
  if (rt.v.length === 1) return twAngle(P, rt.v[0]) * NAV_R_KM;
  let best = Infinity;
  rt.segs.forEach(sg => {
    let ang = Math.min(twAngle(P, sg.a), twAngle(P, sg.b));
    if (sg.n) {
      const pd = twDot(P, sg.n);
      const c = [P[0] - pd * sg.n[0], P[1] - pd * sg.n[1], P[2] - pd * sg.n[2]], cl = Math.hypot(c[0], c[1], c[2]);
      if (cl > 1e-12) {
        const u = [c[0] / cl, c[1] / cl, c[2] / cl];
        if (twDot(twCross(sg.a, u), sg.n) >= 0 && twDot(twCross(u, sg.b), sg.n) >= 0) ang = Math.min(ang, Math.asin(Math.min(1, Math.abs(pd))));
      }
    }
    if (ang < best) best = ang;
  });
  return best * NAV_R_KM;
}

/* Les obstacles, en pixels de la carte (lus dans le DOM de la carte) : les marqueurs des points de la route et des références avec leur nom,
   les boîtes de branche, les chiffres des minutes, et les aérodromes affichés au zoom courant avec leur nom s'il est visible. Le contrôle
   Point · Réf. · Lire, la loupe, les traits des minutes et le tracé n'en sont pas. */
function twObstacles() {
  /* « moveend » précède « viewreset » : après un grand déplacement, les marqueurs ne sont pas encore replacés ; on les replace avant de les lire */
  const fresh = m => { if (m && m.update && m._icon) m.update(); };
  ptMarkers.forEach(fresh);
  if (refGroup) refGroup.eachLayer(fresh);
  if (decorGroup) decorGroup.eachLayer(m => { if (m.options && (m.options.pane === 'legboxes' || m.options.pane === 'legnums')) fresh(m); });
  if (afLayer) afLayer.eachLayer(fresh);
  const base = map.getContainer().getBoundingClientRect();
  const out = [];
  const push = (kind, el) => {
    const r = el.getBoundingClientRect();
    if (!(r.width > 0 && r.height > 0)) return;
    out.push({ kind: kind, l: r.left - base.left, t: r.top - base.top, r: r.right - base.left, b: r.bottom - base.top });
  };
  ptMarkers.forEach(m => {
    const el = m.getElement && m.getElement();
    if (el) el.querySelectorAll('.wp-dot, .wp-name, .wp-time').forEach(e => push('wp', e));
  });
  if (refGroup) refGroup.eachLayer(m => {
    const el = m.getElement && m.getElement();
    if (el) el.querySelectorAll('.rf-dot, .wp-name').forEach(e => push('ref', e));
  });
  const boxes = map.getPane('legboxes');
  if (boxes) boxes.querySelectorAll('.lb').forEach(e => push('box', e));
  const nums = map.getPane('legnums');          /* les chiffres des minutes (les traits et le tracé n'en sont pas) */
  if (nums) nums.querySelectorAll('.rp-tickn').forEach(e => push('tickn', e));
  const lts = map.getPane('letters');          /* les carrés de lettre des routes */
  if (lts) lts.querySelectorAll('.rp-letter').forEach(e => push('letter', e));
  if (afLayer) afLayer.eachLayer(m => {
    const el = m.getElement && m.getElement();
    if (!el) return;
    push('af', el);
    const nm = el.querySelector('.af-name');
    if (nm) push('af', nm);
  });
  return out;
}

function twHits(r, rects) {
  for (let i = 0; i < rects.length; i++) {
    const o = rects[i];
    if (r.l < o.r && r.r > o.l && r.t < o.b && r.b > o.t) return true;
  }
  return false;
}

/* Le rectangle de l'étiquette (le point et le nom, sans marge) autour de l'ancre (x, y) ; side : « r » (nom à droite) ou « l » */
function twRect(x, y, w, side) {
  const half = TW_DOT / 2, hh = TW_H / 2;
  if (w === 0) return { l: x - half, t: y - half, r: x + half, b: y + half };      /* sans nom (fond Papier) : la place est celle du point seul */
  return side === 'r' ? { l: x - half, t: y - hh, r: x + half + TW_GAP + w, b: y + hh }
                      : { l: x - half - TW_GAP - w, t: y - hh, r: x + half, b: y + hh };
}
function twGrow(r, m) { return { l: r.l - m, t: r.t - m, r: r.r + m, b: r.b + m }; }

function twIcon(e, side, w) {
  const half = TW_DOT / 2, hh = TW_H / 2, tot = w === 0 ? TW_DOT : TW_DOT + TW_GAP + w;
  const dotTop = (TW_H - TW_DOT) / 2;
  if (w === 0) return L.divIcon({      /* le point seul, sans nom : la couche des villes sur un fond Papier */
    className: 'tw-icon', iconSize: [0, 0], iconAnchor: [0, 0],
    html: '<div class="tw tw-r" style="left:' + (-half) + 'px;top:' + (-hh) + 'px;width:' + tot + 'px;height:' + TW_H + 'px"><i class="tw-dot" style="left:0;top:' + dotTop + 'px"></i></div>'
  });
  const nm = '<span class="tw-nm' + (e.caps ? ' tw-cap' : '') + '" style="left:' + (side === 'r' ? TW_DOT + TW_GAP : 0) + 'px;top:0;width:' + w + 'px;height:' + TW_H + 'px">' + esc(e.n) + '</span>';
  const dot = '<i class="tw-dot" style="left:' + (side === 'r' ? 0 : w + TW_GAP) + 'px;top:' + dotTop + 'px"></i>';
  return L.divIcon({
    className: 'tw-icon', iconSize: [0, 0], iconAnchor: [0, 0],
    html: '<div class="tw tw-' + side + '" style="left:' + (side === 'r' ? -half : -(half + TW_GAP + w)) + 'px;top:' + (-hh) + 'px;width:' + tot + 'px;height:' + TW_H + 'px">' +
      (side === 'r' ? dot + nm : nm + dot) + '</div>'
  });
}

/* Sous le fond « Carte de navigation (Flappie) » affiché (pas en repli), la carte porte déjà les noms de villes : la surcouche ne se
   dessine pas et le bouton « Villes » est grisé ; S.ui.towns ne change pas */
function townsOnChart() { return displayLayer() === 'flappie'; }
/* Sous un fond Papier ou Topo affiché (pas en repli), la carte porte déjà les noms de villes : la couche des villes ne dessine que le point, sur la carte comme dans l'export de la bande */
function townsNameless() { return isPaper(displayLayer()) || displayLayer() === 'topo'; }

/* Recalculé au zoom et au déplacement, à toute modification de la route, des références ou d'une boîte de branche, au changement
   de théâtre et à l'interrupteur — jamais pendant un glisser */
function syncTowns() {
  placeNoneLabels();       /* mon vol d'abord : les blocs des points sont posés avant les villes, qui les lisent comme obstacles */
  if (!mapCreated || !twLayer || twHold) return;
  const list = S.ui.towns && !townsOnChart() ? twList(S.theatre) : null;
  if (!list || map.getZoom() < TOWNS_ZOOM || !mapSized()) {
    if (twSig !== '') { twLayer.clearLayers(); twSig = ''; }
    twInfo = null;
    return;
  }
  /* 1 · les candidates : la vue agrandie de 10 % de chaque côté */
  const bd = map.getBounds().pad(TW_PAD), s = bd.getSouth(), n = bd.getNorth(), w = bd.getWest(), e = bd.getEast();
  const cand = list.filter(c => c.lat >= s && c.lat <= n && c.lon >= w && c.lon <= e);
  /* 2 · la priorité : A (à 10 NM ou moins de la route, par distance), puis B (capitales) et C (les autres), dans l'ordre stable de la liste */
  const rt = twRoutePrep();
  const near = [], rest = [];
  cand.forEach(c => {
    const d = rt.v.length ? twRouteDistKm(twVec(c.lat, c.lon), rt) / NM_KM : Infinity;
    if (d <= TW_NEAR_NM) near.push({ c: c, d: d }); else rest.push(c);
  });
  near.sort((a, b) => (a.d - b.d) || (a.c.n < b.c.n ? -1 : a.c.n > b.c.n ? 1 : 0));
  const order = near.map(x => x.c).concat(rest);
  /* 3 · les obstacles, 4 · le glouton : à droite, sinon à gauche, sinon rien */
  const obs = twObstacles();
  const mg = twMargin(map.getZoom());
  const placed = [], res = [], bare = townsNameless();
  order.forEach(c => {
    const a = map.layerPointToContainerPoint(map.latLngToLayerPoint([c.lat, c.lon]).round());
    const wd = bare ? 0 : twWidth(c.n);
    const rr = twRect(a.x, a.y, wd, 'r'), rl = twRect(a.x, a.y, wd, 'l');
    let side = null, rect = null;
    if (!twHits(twGrow(rr, mg), obs) && !twHits(twGrow(rr, mg), placed)) { side = 'r'; rect = rr; }
    else if (!twHits(twGrow(rl, mg), obs) && !twHits(twGrow(rl, mg), placed)) { side = 'l'; rect = rl; }
    if (side) placed.push(rect);
    res.push({ c: c, w: wd, side: side, rect: rect, right: rr, left: rl });
  });
  twInfo = { zoom: map.getZoom(), margin: mg, obstacles: obs, candidates: res };
  const shown = res.filter(x => x.side);
  const sig = S.theatre + '|' + (bare ? 'p' : 'n') + '|' + shown.map(x => x.c.i + x.side + x.w).join(',');
  if (sig === twSig) return;
  twSig = sig;
  twLayer.clearLayers();
  shown.forEach(x => {
    const c = x.c;
    const mk = L.marker([c.lat, c.lon], { pane: 'towns', keyboard: false, title: c.n, icon: twIcon(c, x.side, x.w) });
    /* une ville agit comme un aérodrome : un point de route (mode Point), une référence (mode Réf.), rien en mode Lire */
    mk.on('click', ev => { L.DomEvent.stop(ev); addFromAirfield(c.lat, c.lon, c.n.toUpperCase()); });
    twLayer.addLayer(mk);
  });
}

/* Pour les contrôles : les étiquettes posées (nom, côté, rectangle), les candidates non posées (leurs deux places) et les obstacles */
function townsReport() {
  if (!twInfo) return null;
  const rd = r => r ? { l: r.l, t: r.t, r: r.r, b: r.b } : null;
  return {
    zoom: twInfo.zoom, margin: twInfo.margin, obstacles: twInfo.obstacles.map(o => ({ kind: o.kind, l: o.l, t: o.t, r: o.r, b: o.b })),
    candidates: twInfo.candidates.map(x => ({ name: x.c.n, side: x.side, width: x.w, rect: rd(x.rect), right: rd(x.right), left: rd(x.left) }))
  };
}

function clearBase() {
  baseGen++;
  clearTimeout(tileTimer);
  tileTimer = null;
  baseLayers.forEach(l => map.removeLayer(l));
  baseLayers = [];
  clearTimeout(OWN.wait); OWN.wait = 0;
}

/* Le délai de repli ne court qu'à partir de la première demande d'une tuile (ou du style du papier) du fond en cours : un module caché n'en demande aucune, sans pastille de délai */
function fallbackArm(gen) {
  if (gen !== baseGen || tileTimer !== null) return;
  tileTimer = setTimeout(() => { if (gen !== baseGen) return; timerElapsed = true; checkFallback(); }, FALLBACK_MS);
}

function checkFallback() {
  if (!(timerElapsed && tileOk === 0 && S.ui.layer !== 'grid')) return;
  const why = tileErr > 0 ? 'error' : 'timeout';
  if (!inFallback || fbReason !== why) setFallback(true, why);
}

/* Les images de tuiles demandées avant le « load » de la page le retardent (et la page hôte attend ce « load » pour montrer l'outil) :
   d'ici là, ni fond ni noms de lieux ne sont posés ; les deux sont rejoués au « load », une seule fois. */
let loadWait = false;
function waitLoad() {
  if (loadWait) return;
  loadWait = true;
  window.addEventListener('load', () => { setBase(); syncPlaces(); }, { once: true });
}

/* (Re)crée le fond de ui.layer. Le repli en grille seule ne change pas ui.layer ; choisir à nouveau le fond retente. */
function setBase() {
  clearBase();
  const before = S.ui.layer;
  resolveLayer();
  if (S.ui.layer !== before) persistState();
  dspSync();
  tileOk = 0; tileErr = 0; timerElapsed = false;
  const id = S.ui.layer;
  if (id === 'grid') { setFallback(false); return; }
  if (navigator.onLine === false) { setFallback(true, 'offline'); return; }
  const gen = baseGen;
  if (document.readyState !== 'complete') waitLoad();       /* aucune couche avant le « load » */
  else if (isPaper(id)) paperBase(id, gen);       /* le fond papier : sa couche se pose quand ses bibliothèques et son style sont là */
  else { baseLayers = tileLayersFor(id); ownTilesRead(id); }
  if (theatreTiles(id)) baseLayers.forEach(l => ownWatch(l, id));
  baseLayers.forEach(l => {
    l.on('tileload', () => { if (gen !== baseGen) return; tileOk++; if (inFallback) setFallback(false); });
    l.on('tileloadstart', () => fallbackArm(gen));
    l.on('tileerror', () => { if (gen !== baseGen) return; tileErr++; checkFallback(); });
    l.addTo(map);
  });
  updateMapClass();
  bgIntApply();
  syncTowns();
  dspSync();
  scheduleGrid();
}

/* Langue : les attributions changent sans refaire les couches */
function refreshAttribution() {
  infoTexts();
  const ctl = map.attributionControl;
  if (placesLayer) {
    ctl.removeAttribution(placesLayer.options.attribution);
    placesLayer.options.attribution = t('attr.places');
    ctl.addAttribution(placesLayer.options.attribution);
  }
  if (RE.layer) {
    ctl.removeAttribution(RE.layer.options.attribution);
    RE.layer.options.attribution = t('attr.relief');
    ctl.addAttribution(RE.layer.options.attribution);
  }
  if (THR.zone) {       /* la zone des menaces est faite du relief de DCS : le même crédit, une seule fois quand le Relief est posé aussi */
    ctl.removeAttribution(THR.zone.options.attribution);
    THR.zone.options.attribution = t('attr.relief');
    ctl.addAttribution(THR.zone.options.attribution);
  }
  baseLayers.forEach(l => {
    ctl.removeAttribution(l.options.attribution);
    l.options.attribution = attrText(S.ui.layer);
    ctl.addAttribution(l.options.attribution);
  });
  reliefAltRender();
}

/* Les crédits sous un « i » : le contrôle d'attribution de Leaflet reste (texte, liens, export) mais n'est vu que lorsque la carte porte la classe rp-attr-open */
function infoTexts() {
  const b = document.querySelector('#map .rp-info');
  if (b) { b.title = t('info.credits'); b.setAttribute('aria-label', t('info.credits')); }
}
function creditsOpen(on) {
  if (!map) return;
  map.getContainer().classList.toggle('rp-attr-open', on);
  const b = map.getContainer().querySelector('.rp-info');
  if (b) b.setAttribute('aria-expanded', on ? 'true' : 'false');
  thrBoxRender();
}
function createInfoControl() {
  const at = map.attributionControl.getContainer();
  at.id = 'rp-credits';
  const Ctl = L.Control.extend({
    options: { position: 'bottomright' },
    onAdd: function () {
      const d = L.DomUtil.create('div', 'leaflet-control rp-infoctl');
      d.innerHTML = '<button type="button" class="rp-info" aria-expanded="false" aria-controls="rp-credits">i</button>';
      L.DomEvent.disableClickPropagation(d);
      L.DomEvent.disableScrollPropagation(d);
      d.querySelector('.rp-info').addEventListener('click', ev => { ev.preventDefault(); creditsOpen(!map.getContainer().classList.contains('rp-attr-open')); });
      return d;
    }
  });
  new Ctl().addTo(map);
  infoTexts();
  map.on('click', () => { if (map.getContainer().classList.contains('rp-attr-open')) creditsOpen(false); });
  /* Échap ferme les crédits, quand rien d'autre ne prend la touche (la même garde que la carte en grand) */
  document.addEventListener('keydown', ev => {
    if (ev.key !== 'Escape' || ev.defaultPrevented || !map.getContainer().classList.contains('rp-attr-open') || drOn() || EXP.on || SR.open || DSP.open || MN.cur || RT_MODALS.some(rtVisible) || uiModalsOpen().length) return;
    ev.preventDefault();
    creditsOpen(false);
  });
}

/* La place des crédits en bas à droite : le « i » seul quand les crédits sont repliés, le « i » et la mention ouverte sinon (le visible des deux) */
function creditsRect() {
  let r = null;
  [map.getContainer().querySelector('.rp-info'), map.attributionControl.getContainer()].forEach(e => {
    if (!e) return;
    const q = e.getBoundingClientRect();
    if (!(q.width > 0 && q.height > 0)) return;
    r = r ? { left: Math.min(r.left, q.left), top: Math.min(r.top, q.top), right: Math.max(r.right, q.right), bottom: Math.max(r.bottom, q.bottom) } : { left: q.left, top: q.top, right: q.right, bottom: q.bottom };
  });
  if (r) { r.width = r.right - r.left; r.height = r.bottom - r.top; }
  return r || { left: 0, top: 0, right: 0, bottom: 0, width: 0, height: 0 };
}

function createMap() {
  map = L.map('map', {
    zoomControl: false, attributionControl: true, worldCopyJump: false,
    zoomSnap: 1, minZoom: 3, maxZoom: 18,
    zoomAnimation: false, markerZoomAnimation: false, fadeAnimation: false,
    doubleClickZoom: false       /* le double clic zoome en mode Lire seulement : setTapMode l'allume et l'éteint */
  });
  mapCreated = true;
  if (tapMode === 'read') map.doubleClickZoom.enable();
  map.attributionControl.setPrefix('<a href="https://leafletjs.com" target="_blank" rel="noopener" title="Leaflet">Leaflet</a>');
  createInfoControl();
  /* Une vue d'abord (le cadrage du théâtre), même si le conteneur n'a pas encore de taille */
  const th0 = theatreOf(S.theatre);
  map.setView(th0.c, th0.z, { animate: false });
  /* Un clic sur un lien d'attribution ne doit pas faire quitter le module (iframe) */
  map.attributionControl.getContainer().addEventListener('click', e => {
    const a = e.target.closest && e.target.closest('a');
    if (!a) return;
    e.preventDefault();
    window.open(a.href, '_blank', 'noopener');
  });
  /* Les noms de lieux : au-dessus du fond, sous le canevas de la grille */
  const placesPane = map.createPane('places');
  placesPane.style.zIndex = 300;
  placesPane.style.pointerEvents = 'none';
  /* Le relief de DCS : au-dessus des fonds, sous les noms de lieux (300) et la grille ; ne touche rien */
  const reliefPane = map.createPane('relief');
  reliefPane.style.zIndex = 250;
  reliefPane.style.pointerEvents = 'none';
  /* Les menaces (lot mp-rp-menaces-couche) : les cercles et la zone vue au-dessus du relief (250), sous les noms de lieux (300) ; la route vue (le halo) au-dessus des aérodromes (395), sous les tracés (400) ; rien ne se touche */
  const thrPane = map.createPane('threats');
  thrPane.style.zIndex = 260;
  thrPane.style.pointerEvents = 'none';
  const thrRoutePane = map.createPane('thrroute');
  thrRoutePane.style.zIndex = 398;
  thrRoutePane.style.pointerEvents = 'none';
  /* Le trait de côte (grille seule) : au-dessus du relief (250) et des noms (300), sous la grille (350) ; ne touche rien */
  const coastPane = map.createPane('coast');
  coastPane.style.zIndex = 345;
  coastPane.style.pointerEvents = 'none';
  /* Le canevas de la grille : au-dessus des tuiles, sous la route */
  const pane = map.createPane('mgrs');
  pane.style.zIndex = 350;
  pane.style.pointerEvents = 'none';
  /* Les aérodromes : au-dessus de la grille, des villes et des calques CombatFlite (390), sous la route et les références ; les références : sous les points */
  map.createPane('airfields').style.zIndex = 395;
  /* Les villes DCS : au-dessus de la grille, sous les calques (390) et les aérodromes (395) */
  map.createPane('towns').style.zIndex = 370;
  /* L'anneau de la recherche : au-dessus de tout, sans toucher */
  const ringPane = map.createPane('ring');
  ringPane.style.zIndex = 650;
  ringPane.style.pointerEvents = 'none';
  map.createPane('refs').style.zIndex = 450;
  map.createPane('letters').style.zIndex = 450;       /* les carrés de lettre des routes : au départ de chaque route, au niveau des références, sous les points */
  /* Les autres routes : le liseré clair (355) et la zone de toucher (360) entre la grille (350) et les villes (370), donc sous les aérodromes, les calques et les points ;
     le tracé gris lui-même est dans le volet des tracés (400), sous la route active */
  map.createPane('otherhalo').style.zIndex = 355;
  map.createPane('otherhit').style.zIndex = 360;
  /* Les chiffres des minutes : au-dessus des références, sous les points ; les boîtes de branche : au-dessus des points */
  map.createPane('legticks').style.zIndex = 420;        /* les traits des minutes : au-dessus de la route, sous les références */
  map.createPane('legnums').style.zIndex = 455;
  map.createPane('legboxes').style.zIndex = 620;
  const leadPane = map.createPane('wpleads');       /* les traits de rappel des étiquettes de points (« Aucune ») : sous les points et leurs blocs */
  leadPane.style.zIndex = 590;
  leadPane.style.pointerEvents = 'none';
  /* Les calques CombatFlite : au-dessus du fond, de la grille et des villes, sous les aérodromes, la route, les références et les boîtes de branche */
  map.createPane('layers').style.zIndex = LAYERS_Z;
  /* Le mode Dessin : poignées, contour de sélection et tracé en cours, au-dessus des boîtes de branche (620) et sous l'anneau de la recherche (650) */
  map.createPane('drawedit').style.zIndex = 640;
  /* Le mode Règle : le tracé, ses points et ses étiquettes, au-dessus des marqueurs (600), des boîtes de branche (620), des calques et du mode Dessin (640), sous les fenêtres (700) */
  map.createPane('ruler').style.zIndex = RL_Z;
  gridCanvas = document.createElement('canvas');
  gridCanvas.className = 'mgrs-canvas';
  pane.appendChild(gridCanvas);
  twLayer = L.layerGroup().addTo(map);
  cfGroup = L.layerGroup().addTo(map);
  refGroup = L.layerGroup().addTo(map);
  othersGroup = L.layerGroup().addTo(map);
  routeGroup = L.layerGroup().addTo(map);
  decorGroup = L.layerGroup().addTo(map);
  RL.group = L.layerGroup().addTo(map);
  thrInit();
  profInit();
  map.on('move zoom viewreset resize', scheduleGrid);
  map.on('zoomend', drawRoute);
  map.on('zoomend', syncAfZoom);
  map.on('zoomend', cfSyncPointNames);
  syncAfZoom();
  map.on('moveend', zoneTrimSoon);
  map.on('moveend', syncTowns);          /* après zoomend : les classes des aérodromes et la route sont à jour */
  createTapControl();
  createRulerBar();
  createSearchControl();
  createFullControl();
  createLegend();
  map.on('click', onMapClick);
  coBind();
  reliefBind();
  lqBind();
  /* Le conteneur change de taille (fenêtre, rotation, iframe rendue visible par le shell) */
  const wrap = $('map');
  map.on('moveend', () => { if (spSized()) SP.view = { c: map.getCenter(), z: map.getZoom() }; });       /* la dernière vue vue : rafraîchie tant que la carte a une taille */
  const onSize = () => {
    if (!wrap.clientWidth || !wrap.clientHeight) return;
    const seen = SP.hold || SP.view, hid = SP.away;       /* avant invalidateSize, dont le moveend déplace la vue */
    SP.away = false; SP.hold = null;
    if (hid) spSync();       /* l'outil revient : la hauteur du partage d'abord (la carte réapparaît au plancher posé pendant l'absence), avant que la vue ne soit rendue */
    map.invalidateSize({ animate: false });
    if (pendingView) { const f = pendingView; pendingView = null; f(); }       /* une vue demandée pendant que l'outil était caché est plus récente : elle gagne */
    else if (hid && seen) spView(seen.c, seen.z);     /* sinon, la carte a changé caché (départ vers un autre outil, carte en grand, onglet du panneau) : la dernière vue vue revient */
    scheduleGrid();
    syncTowns();
    expLayout();
    if (SP.stale) { SP.stale = false; drawLayers(); drawRoute(); drawRefs(); }       /* redessiné caché : les étiquettes se mesurent et se placent sur la carte revenue */
  };
  SP.onSize = onSize;
  if (window.ResizeObserver) new ResizeObserver(onSize).observe(wrap);
  window.addEventListener('resize', onSize);
}

/* Sous 1 024 px (la page ne défile jamais), un champ du panneau qui prend le focus est amené en vue dans le panneau, y compris
   après le redimensionnement du viewport visuel (clavier virtuel) ; la hauteur de la carte pendant le clavier : voir spSync */
function revealPanelField(el) {
  if (!window.matchMedia || !window.matchMedia('(max-width: 1023.98px)').matches) return;
  const go = () => { try { el.scrollIntoView({ block: 'center', inline: 'nearest' }); } catch (e) { /* ignore */ } };
  go();
  const vv = window.visualViewport;
  if (!vv) return;
  const again = () => { vv.removeEventListener('resize', again); if (document.activeElement === el) go(); };
  vv.addEventListener('resize', again);
  setTimeout(() => vv.removeEventListener('resize', again), 1000);
}

/* ============= GRILLE MGRS ============= */
function scheduleGrid() {
  if (gridQueued || !mapCreated) return;
  gridQueued = true;
  requestAnimationFrame(drawGrid);
}

function gridLabel(g, text, x, y, dark) {
  g.font = '700 11px Oswald, sans-serif';
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  const wdt = g.measureText(text).width + 8;
  g.fillStyle = dark ? 'rgba(20,20,16,.7)' : 'rgba(240,232,214,.85)';
  g.fillRect(x - wdt / 2, y - 8, wdt, 16);
  g.fillStyle = dark ? '#f0e8d6' : '#1f1c16';
  g.fillText(text, x, y + 0.5);
  g.textAlign = 'start';
}

/* Cherche par dichotomie, sur une ligne de la grille (paramètre p entre lo et hi), le point dont la coordonnée écran vaut target.
   at(p) → point écran ; axis 'x' ou 'y' ; la coordonnée est croissante (inc) ou décroissante avec p. Renvoie le point écran ou null. */
function crossAt(at, axis, lo, hi, target, inc) {
  let a = lo, b = hi;
  const fa = at(a)[axis] - target, fb = at(b)[axis] - target;
  if (inc ? (fa > 0 || fb < 0) : (fa < 0 || fb > 0)) return null;
  for (let i = 0; i < 40; i++) {
    const m = (a + b) / 2, pm = at(m);
    if ((pm[axis] < target) === inc) a = m; else b = m;
  }
  return at((a + b) / 2);
}

function drawGrid() {
  gridQueued = false;
  if (!map || !gridCanvas) return;
  const size = map.getSize();
  if (!size.x || !size.y) return;
  const dpr = window.devicePixelRatio || 1;
  const cw = Math.round(size.x * dpr), ch = Math.round(size.y * dpr);
  if (gridCanvas.width !== cw) gridCanvas.width = cw;
  if (gridCanvas.height !== ch) gridCanvas.height = ch;
  gridCanvas.style.width = size.x + 'px';
  gridCanvas.style.height = size.y + 'px';
  L.DomUtil.setPosition(gridCanvas, map.containerPointToLayerPoint([0, 0]).round());
  const g = gridCanvas.getContext('2d');
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, size.x, size.y);
  const gc = map.getContainer();
  if (gc.classList.contains('rp-gridpad') !== !!S.ui.grid) { gc.classList.toggle('rp-gridpad', !!S.ui.grid); legSync(); }       /* la légende et le cartouche font place aux chiffres de la grille */
  if (!S.ui.grid) return;

  const z = map.getZoom();
  const b = map.getBounds();
  const s = Math.max(-80, b.getSouth()), n = Math.min(84, b.getNorth());
  const w = Math.max(-180, b.getWest()), e = Math.min(179.999999, b.getEast());
  if (!(s < n) || !(w < e)) return;
  const P = (lat, lon) => map.latLngToContainerPoint([lat, lon]);
  const dark = displayLayer() === 'sat' || displayLayer() === 'sat-reel' || displayLayer() === 'dcs';
  const ink = dark ? 'rgba(240,232,214,.85)' : 'rgba(31,28,22,.62)';
  const halo = dark ? 'rgba(20,20,16,.45)' : 'rgba(240,232,214,.55)';
  /* Niveaux : < 6 limites de zones seules ; 6–8 : 100 km ; 9–11 : 100 km et 10 km ; ≥ 12 : 100 km, 10 km et 1 km */
  const levels = z >= 12 ? [100000, 10000, 1000] : z >= 9 ? [100000, 10000] : z >= 6 ? [100000] : [];
  const widths = [1.4, 1, 0.7];
  const north = (s + n) / 2 >= 0;
  const z0 = Math.floor((w + 180) / 6) + 1, z1 = Math.floor((e + 180) / 6) + 1;

  if (levels.length) for (let zn = Math.max(1, z0); zn <= Math.min(60, z1); zn++) {
    const lo = -180 + (zn - 1) * 6, hi = lo + 6;
    const a = Math.max(w, lo), c = Math.min(e, hi);
    if (a >= c) continue;
    const x0 = P(n, lo).x, x1 = P(n, hi).x;
    g.save();
    g.beginPath(); g.rect(x0, 0, x1 - x0, size.y); g.clip();
    let eMin = Infinity, eMax = -Infinity, nMin = Infinity, nMax = -Infinity;
    for (let i = 0; i <= 6; i++) for (let j = 0; j <= 6; j++) {
      const u = llToUtm(s + (n - s) * i / 6, a + (c - a) * j / 6, zn);
      eMin = Math.min(eMin, u.e); eMax = Math.max(eMax, u.e); nMin = Math.min(nMin, u.n); nMax = Math.max(nMax, u.n);
    }
    const NSEG = 24;
    const drawn = [];
    levels.forEach((sp, li) => {
      const ea = Math.floor(eMin / sp) * sp, eb = Math.ceil(eMax / sp) * sp, na = Math.floor(nMin / sp) * sp, nb = Math.ceil(nMax / sp) * sp;
      if ((eb - ea) / sp > 220 || (nb - na) / sp > 220) return;     /* trop de lignes : niveau non dessiné */
      const lines = [];
      for (let E = ea; E <= eb; E += sp) {
        if (li > 0 && E % levels[li - 1] === 0) continue;
        const pts = [];
        for (let k = 0; k <= NSEG; k++) { const ll = utmToLl(zn, north, E, na + (nb - na) * k / NSEG); pts.push(P(ll.lat, ll.lon)); }
        lines.push(pts);
      }
      for (let N = na; N <= nb; N += sp) {
        if (li > 0 && N % levels[li - 1] === 0) continue;
        const pts = [];
        for (let k = 0; k <= NSEG; k++) { const ll = utmToLl(zn, north, ea + (eb - ea) * k / NSEG, N); pts.push(P(ll.lat, ll.lon)); }
        lines.push(pts);
      }
      drawn.push({ sp: sp, width: widths[li], lines: lines, ea: ea, eb: eb, na: na, nb: nb });
    });
    /* les halos d'abord, puis les traits : l'encre reste au-dessus aux croisements */
    [[halo, 2], [ink, 0]].forEach(pass => {
      drawn.forEach(d => {
        g.beginPath();
        d.lines.forEach(pts => { pts.forEach((p, k) => { if (k) g.lineTo(p.x, p.y); else g.moveTo(p.x, p.y); }); });
        g.strokeStyle = pass[0]; g.lineWidth = d.width + pass[1]; g.lineJoin = 'round'; g.stroke();
      });
    });
    /* les deux chiffres des kilomètres sur les lignes du niveau le plus fin : abscisses au bord bas, ordonnées au bord gauche */
    const fin = drawn.length ? drawn[drawn.length - 1] : null;
    if (fin && fin.sp < 100000) {
      const yl = size.y - 12, xl = Math.max(x0, 0) + 16;
      const posOf = (zE, zN) => { const ll = utmToLl(zn, north, zE, zN); return P(ll.lat, ll.lon); };
      for (let E = fin.ea; E <= fin.eb; E += fin.sp) {
        const p = crossAt(nn => posOf(E, nn), 'y', fin.na, fin.nb, yl, false);
        if (p && p.x >= x0 && p.x <= x1) gridLabel(g, pad2(Math.floor((E % 100000) / 1000)), p.x, yl, dark);
      }
      for (let N = fin.na; N <= fin.nb; N += fin.sp) {
        const p = crossAt(ee => posOf(ee, N), 'x', fin.ea, fin.eb, xl, true);
        if (p) gridLabel(g, pad2(Math.floor((N % 100000) / 1000)), xl, p.y, dark);
      }
    }
    /* les lettres des carrés de 100 km (zoom 6 à 12) : deux lettres, puis la zone et la bande */
    if (z >= 6 && z <= 12) {
      g.textAlign = 'center'; g.textBaseline = 'middle';
      for (let E = Math.floor(eMin / 1e5) * 1e5; E < eMax; E += 1e5) for (let N = Math.floor(nMin / 1e5) * 1e5; N < nMax; N += 1e5) {
        const ll = utmToLl(zn, north, E + 50000, N + 50000);
        if (ll.lon < lo || ll.lon > hi) continue;
        const col = MGRS_COLS.charAt((MGRS_COLS.indexOf(mgrsColOrigin(zn)) + Math.floor(E / 1e5) - 1 + 24) % 24);
        const row = MGRS_ROWS.charAt((MGRS_ROWS.indexOf(mgrsRowOrigin(zn)) + Math.floor(N / 1e5)) % 20);
        const p = P(ll.lat, ll.lon);
        g.fillStyle = dark ? 'rgba(240,232,214,.55)' : 'rgba(31,28,22,.30)';
        g.font = '700 ' + (z >= 9 ? 20 : 15) + 'px "Stardos Stencil", sans-serif';
        g.fillText(col + row, p.x, p.y);
        g.font = '700 10px Oswald, sans-serif';
        g.fillText(pad2(zn) + mgrsBandFor(ll.lat), p.x, p.y + (z >= 9 ? 16 : 13));
      }
      g.textAlign = 'start';
    }
    g.restore();
  }

  /* limites des zones (6° de longitude) et des bandes (8° de latitude) */
  g.save();
  g.setLineDash([8, 5]); g.strokeStyle = 'rgba(168,53,36,.75)'; g.lineWidth = 1.6;
  for (let lon = Math.ceil((w + 180) / 6) * 6 - 180; lon <= e; lon += 6) {
    const p = P(n, lon); g.beginPath(); g.moveTo(p.x, 0); g.lineTo(p.x, size.y); g.stroke();
  }
  for (let lat = Math.ceil((s + 80) / 8) * 8 - 80; lat <= n && lat <= 72; lat += 8) {
    const p = P(lat, w); g.beginPath(); g.moveTo(0, p.y); g.lineTo(size.x, p.y); g.stroke();
  }
  g.restore();
}

/* ============= ROUTE SUR LA CARTE ============= */
const ROUTE_INK = '#1a1a1a';          /* ma route : l'encre noire, sur tous les fonds et tous les thèmes */
const ROUTE_CASING = '#f4ecd8';       /* son liseré crème */
function routeColor() { return ROUTE_INK; }

/* Un cadenas, dessiné (sans texte) : fermé ou ouvert */
function lockSvg(closed) {
  return '<svg class="tm-ico" viewBox="0 0 16 16" aria-hidden="true" focusable="false"><rect x="3" y="7" width="10" height="7" rx="1" fill="currentColor"/>' +
    '<path d="' + (closed ? 'M5 7V5a3 3 0 0 1 6 0v2' : 'M5 7V5a3 3 0 0 1 5.8-1') + '" fill="none" stroke="currentColor" stroke-width="1.7"/></svg>';
}
/* L'heure d'un point (la route a des heures) ou son temps écoulé ; l'export prend l'heure seule (TMX.plain) */
function timeText(tm, i) { return tm.h.has ? clockText(tm.h.t[i]) : elapsedText(tm.el[i]); }
function timeRed(tm, i) { return tm.h.has && !!tm.h.red[i] && !TMX.plain; }
function timeAmb(tm, i) { return tm.h.has && !!tm.h.amb[i] && !TMX.plain; }       /* orange : à reprendre (la pastille orange, sans ⚠) */
/* Sous un point de la carte : un cadenas fermé devant une heure verrouillée, ⚠ derrière une heure rouge */
function tlText(i) { const p = S.points[i]; return p && rtmTlValid(p.tl) ? p.tl.trim() : ''; }       /* le libellé d'un point, tel que stocké ('' sans) */
function tlTag(i) { const l = tlText(i); return l !== '' ? rtmTlTag(l) : ''; }       /* le nom de son heure (carte, Navigation) : un point TGT se lit « TOT » */
function wpTimeInner(tm, i) {
  const lk = tm.h.has && tm.h.lock[i] && !TMX.plain, tl = tlTag(i);
  return (lk ? lockSvg(true) : '') + esc((tl !== '' ? tl + ' ' : '') + timeText(tm, i)) + (timeRed(tm, i) ? '<span class="tm-warn" aria-hidden="true">\u26a0</span>' : '');
}
function wpTimeCls(tm, i) { return 'wp-time' + (timeRed(tm, i) ? ' red' : timeAmb(tm, i) ? ' amb' : ''); }

/* ---- Les étiquettes de la carte ----
   Le nom (16 caractères au plus) et l'heure d'un point forment un bloc (.wp-lbl), posé hors du tracé et sans chevauchement ; le nom d'une référence se pose de même.
   Un bloc ne doit pas non plus se lire comme celui d'un autre repère (nlAmbiguities). Chaque bloc se pose après les précédents, donc l'ordre compte : la pose est
   essayée à trois sévérités et dans les deux ordres (points puis références, et l'inverse), celle de la note la plus basse est gardée (nlBest). Les boîtes de branche que personne
   n'a déplacées choisissent leur place avant les noms (boxPose) ; en « Aucune », les « cap · distance » des branches s'écartent aussi. Tout est calculé en pixels
   de la carte, sans hasard, sans les bords ni les boutons de la carte : mêmes points, même zoom, même pose. */
const LBL_MAX_CHARS = 16;
const NL_GAPS = [4, 20, 34, 52, 70, 100];    /* l'écart du bloc au bord du point, anneau par anneau ; dès le deuxième, un trait de rappel */
const NL_MARGIN = 2;            /* la marge autour d'un bloc ; le tracé compte pour 8 px d'épaisseur */
const NL_FREE = 0.01;           /* en dessous (px²), la place est libre : les décimales d'une même vue ne départagent pas deux places */
const NL_MARK_R = 15;           /* le rayon d'un repère (point ou référence) quand on cherche auquel un texte paraît appartenir */
const NL_SAME = 16;             /* deux repères à moins de cette distance sont au même endroit : la liste « Lequel ? » les départage */
const NL_NEAR = 14;             /* un autre repère à moins de cette distance du bloc, */
const NL_TIE = 2;               /* et aussi près que le sien (à cette tolérance) : le texte est ambigu */
const NL_LEAD_NEAR = 17;        /* de même pour un trait de rappel qui passe à moins de cette distance du centre d'un autre repère */
/* Le coût d'une place : l'aire qu'elle recouvre (px²), plus covered si elle couvre un texte, un repère ou une boîte (une fois), plus amb par ambiguïté.
   Trois sévérités pour poser les blocs : l'ambiguïté sans supplément pour la couverture, avec supplément, l'aire seule. NL_NOTE pèse les poses entre elles */
const NL_SEVERITIES = [{ covered: 0, amb: 200 }, { covered: 1000, amb: 200 }, { covered: 0, amb: 0 }];
const NL_NOTE = { covered: 500, amb: 200 };
let nlLeads = null;             /* les traits de rappel des blocs du deuxième anneau et au-delà */
let nlChoice = {};              /* la place retenue pour chaque bloc, reprise telle quelle pour l'image du briefing */
let boxAuto = {};               /* la place choisie par le calcul pour la boîte de la branche i ({along, side}) : jamais écrite dans la route */
let boxFeet = [];               /* l'emprise des boîtes dessinées, obstacles pour les noms */

function nlRectsCover(g, rects, out) {       /* ajoute à out ce que g recouvre des rectangles : leur nombre (n) et l'aire */
  rects.forEach(o => {
    const w = Math.min(g.r, o.r) - Math.max(g.l, o.l), h = Math.min(g.b, o.b) - Math.max(g.t, o.t);
    if (w > 0 && h > 0) { out.area += w * h; if (w * h > NL_FREE) out.n++; }
  });
  return out;
}
/* Ce que recouvre le rectangle c (marge comprise) : n, le nombre de textes, de repères et de boîtes ; area, l'aire de tous les obstacles, tracé et cercles compris */
function nlCover(c, O) {
  const g = twGrow(c, NL_MARGIN), gs = twGrow(c, NL_MARGIN + 4);
  const out = nlRectsCover(g, O.rects, { n: 0, area: 0 });
  O.segs.forEach(s => {       /* le tracé : le segment coupé par le rectangle agrandi de la moitié de son épaisseur */
    const dx = s.bx - s.ax, dy = s.by - s.ay;
    let t0 = 0, t1 = 1;
    const cl = (p, q) => { if (p === 0) return q >= 0; const r = q / p; if (p < 0) { if (r > t1) return false; if (r > t0) t0 = r; } else { if (r < t0) return false; if (r < t1) t1 = r; } return true; };
    if (cl(-dx, s.ax - gs.l) && cl(dx, gs.r - s.ax) && cl(-dy, s.ay - gs.t) && cl(dy, gs.b - s.ay) && t1 > t0) out.area += (t1 - t0) * Math.hypot(dx, dy) * 8;
  });
  O.rings.forEach(o => {        /* le cercle d'une menace : le rectangle le coupe */
    const near = Math.hypot(Math.max(g.l - o.x, 0, o.x - g.r), Math.max(g.t - o.y, 0, o.y - g.b));
    const far = Math.hypot(Math.max(Math.abs(g.l - o.x), Math.abs(g.r - o.x)), Math.max(Math.abs(g.t - o.y), Math.abs(g.b - o.y)));
    if (near <= o.r + 1 && far >= o.r - 1) out.area += 3 * Math.min(g.r - g.l, g.b - g.t);
  });
  if (O.polys && O.polys.length) {       /* les boîtes de branche : des rectangles tournés ; les lointaines sont écartées par leur cercle */
    const q = nlRectPoly(g);
    O.polys.forEach(o => {
      if (Math.hypot(o.x - q.x, o.y - q.y) >= o.rad + q.rad) return;
      const a = nlClipArea(q.p, o.p);
      out.area += a; if (a > NL_FREE) out.n++;
    });
  }
  return out;
}
function nlArea(c, O) { return nlCover(c, O).area; }       /* 0 = libre */

/* Un polygone convexe : ses sommets (p, dans le sens de nlRectPoly), son centre et le rayon du cercle qui le contient */
function nlRectPoly(r) {
  return { p: [[r.l, r.t], [r.r, r.t], [r.r, r.b], [r.l, r.b]], x: (r.l + r.r) / 2, y: (r.t + r.b) / 2, rad: Math.hypot(r.r - r.l, r.b - r.t) / 2 };
}
/* Le rectangle tourné d'une boîte : centre (cx, cy), demi-largeur en travers de la branche, demi-hauteur le long de (ux, uy), marge m */
function boxPoly(cx, cy, ux, uy, hw, hh, m) {
  const w = hw + m, h = hh + m, ax = -uy, ay = ux;
  const at = (i, j) => [cx + ax * w * i + ux * h * j, cy + ay * w * i + uy * h * j];
  return { p: [at(-1, -1), at(-1, 1), at(1, 1), at(1, -1)], x: cx, y: cy, rad: Math.hypot(w, h) };
}
const nlSide = (a, b, q) => (b[0] - a[0]) * (q[1] - a[1]) - (b[1] - a[1]) * (q[0] - a[0]);       /* positif : q est du côté intérieur de l'arête a → b */
/* L'aire commune à deux polygones convexes (le premier découpé par les arêtes du second) */
function nlClipArea(subject, clip) {
  let out = subject;
  for (let i = 0; i < clip.length && out.length; i++) {
    const a = clip[i], b = clip[(i + 1) % clip.length], inp = out;
    out = [];
    for (let j = 0; j < inp.length; j++) {
      const u = inp[j], v = inp[(j + 1) % inp.length], su = nlSide(a, b, u), sv = nlSide(a, b, v);
      if (su >= 0) out.push(u);
      if ((su >= 0) !== (sv >= 0)) { const t = su / (su - sv); out.push([u[0] + (v[0] - u[0]) * t, u[1] + (v[1] - u[1]) * t]); }
    }
  }
  let s = 0;
  for (let i = 0; i < out.length; i++) { const a = out[i], b = out[(i + 1) % out.length]; s += a[0] * b[1] - b[0] * a[1]; }
  return Math.abs(s) / 2;
}
/* La longueur du segment s prise dans un polygone convexe */
function nlSegLen(s, poly) {
  const a = [s.ax, s.ay], b = [s.bx, s.by];
  let t0 = 0, t1 = 1;
  for (let i = 0; i < poly.length; i++) {
    const p = poly[i], q = poly[(i + 1) % poly.length], sa = nlSide(p, q, a), sb = nlSide(p, q, b);
    if (sa < 0 && sb < 0) return 0;
    if (sa < 0) t0 = Math.max(t0, sa / (sa - sb));
    else if (sb < 0) t1 = Math.min(t1, sa / (sa - sb));
  }
  return t1 > t0 ? (t1 - t0) * Math.hypot(s.bx - s.ax, s.by - s.ay) : 0;
}

/* Les obstacles : mon tracé (en segments), les points de ma route, les références (losange et nom), les boîtes de branche, les menaces (leurs cercles) ; avec les étiquettes « cap · distance » déjà posées si legs.
   names : le nom des références tel qu'il est posé (absent), à sa place d'origine ('home', pour les « cap · distance », posées avant lui), ou pas du tout ('none', avant sa pose) */
function nlObstacles(legs, names) {
  /* « moveend » précède « viewreset » : les marqueurs sont replacés avant d'être lus */
  const fresh = m => { if (m.update && m._icon) m.update(); };
  [routeGroup, othersGroup, decorGroup].forEach(g => { if (g) g.eachLayer(fresh); });
  const base = map.getContainer().getBoundingClientRect();
  const O = { rects: [], segs: [], rings: [], polys: [] };
  const px = routeShown() ? S.points.map(p => map.latLngToContainerPoint([p.lat, p.lon])) : [];       /* route masquée : ni points ni tracé */
  px.forEach((q, i) => {
    O.rects.push({ l: q.x - 15, t: q.y - 15, r: q.x + 15, b: q.y + 15 });
    if (i) O.segs.push({ ax: px[i - 1].x, ay: px[i - 1].y, bx: q.x, by: q.y });
  });
  const push = e => { const r = e.getBoundingClientRect(); if (r.width > 0 && r.height > 0) O.rects.push({ l: r.left - base.left, t: r.top - base.top, r: r.right - base.left, b: r.bottom - base.top }); };
  if (refGroup) refGroup.eachLayer(m => {
    fresh(m);
    const el = m.getElement && m.getElement();
    if (!el) return;
    el.querySelectorAll(names ? '.rf-dot' : '.rf-dot, .wp-name').forEach(push);
    const n = names === 'home' && el.querySelector('.wp-name');
    if (n && n.offsetWidth) { const c = map.latLngToContainerPoint(m.getLatLng()); O.rects.push({ l: c.x + 22, t: c.y - 10, r: c.x + 22 + n.offsetWidth, b: c.y - 10 + n.offsetHeight }); }       /* la place de la feuille de style : left 34, top 2 dans le repère de 24 px */
  });
  boxFeet.forEach(f => { const c = map.latLngToContainerPoint(f.ll); O.polys.push(boxPoly(c.x, c.y, f.ux, f.uy, f.hw, f.hh, 0)); });
  if (THR.circ) THR.circ.eachLayer(l => {
    if (!l.getLatLng) return;
    const c = l.getLatLng(), p = map.latLngToContainerPoint(c);
    O.rings.push({ x: p.x, y: p.y, r: Math.abs(map.latLngToContainerPoint([c.lat, c.lng + l.getRadius() / (111194.93 * Math.cos(c.lat * Math.PI / 180))]).x - p.x) });
  });
  if (legs) map.getContainer().querySelectorAll('.leg-label, .amb-solo').forEach(push);
  const lts = map.getPane('letters');          /* les carrés de lettre des routes */
  if (lts) lts.querySelectorAll('.rp-letter').forEach(push);
  return O;
}

/* La première candidate libre ; sinon celle qui recouvre la plus petite aire (la première à égalité). cands : une liste de listes de rectangles */
function nlPick(cands, O) {
  let best = 0, ba = Infinity;
  for (let k = 0; k < cands.length; k++) {
    let a = 0;
    cands[k].forEach(r => { a += nlArea(r, O); });
    if (a < NL_FREE) return k;
    if (a < ba - NL_FREE) { ba = a; best = k; }
  }
  return best;
}

/* Les huit places autour d'un point (cx, cy), à l'écart g du bord du point : droite, gauche, haut droite, haut gauche, bas droite, bas gauche, au-dessus, au-dessous */
function nlSpots(cx, cy, w, h, g) {
  const d = 15 + g, tp = cy - 13;
  return [[cx + d, tp], [cx - d - w, tp], [cx + 2, cy - d - h], [cx - 2 - w, cy - d - h], [cx + 2, cy + d], [cx - 2 - w, cy + d], [cx - w / 2, cy - d - h], [cx - w / 2, cy + d]]
    .map(q => ({ l: q[0], t: q[1], r: q[0] + w, b: q[1] + h }));
}

/* Le trait de rappel d'un bloc posé en r : du bord du repère en c (le disque d'un point, anchor 15, ou le losange) au bord du bloc */
function nlLeadEnds(c, r, anchor) {
  const q = { x: Math.min(Math.max(c.x, r.l), r.r), y: Math.min(Math.max(c.y, r.t), r.b) }, d = Math.hypot(q.x - c.x, q.y - c.y) || 1;
  const ux = (q.x - c.x) / d, uy = (q.y - c.y) / d, edge = anchor === 15 ? 15 : 17 / (Math.abs(ux) + Math.abs(uy) || 1);
  return [{ x: c.x + ux * edge, y: c.y + uy * edge }, q];
}
/* Ce qui fait lire un bloc posé en r comme celui d'un autre repère que le sien, en c : le nombre d'autres repères trop près de lui, plus le nombre de ceux sous son
   trait de rappel. others : les centres des autres, sans ceux au même endroit ; ends : le trait de rappel, ou null */
function nlAmbiguities(c, r, ends, others) {
  const edge = p => Math.hypot(Math.max(r.l - p.x, 0, p.x - r.r), Math.max(r.t - p.y, 0, p.y - r.b)) - NL_MARK_R;
  const own = edge(c);
  let count = others.filter(p => { const d = edge(p); return d < NL_NEAR && d <= own + NL_TIE; }).length;
  if (!ends) return count;
  const a = ends[0], dx = ends[1].x - a.x, dy = ends[1].y - a.y, l = dx * dx + dy * dy;
  count += others.filter(p => {
    const t = l ? Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / l)) : 0;
    return Math.hypot(p.x - a.x - t * dx, p.y - a.y - t * dy) < NL_LEAD_NEAR;
  }).length;
  return count;
}

/* Une pose des blocs : un à un dans l'ordre donné, chacun à sa première place qui ne coûte rien, sinon à la moins coûteuse (la première à égalité).
   spot(k, n) : la place n du bloc k. note : la somme de ce que valent les places prises, selon NL_NOTE quelle que soit la sévérité */
function nlLayout(items, spot, order, sev) {
  const placed = [], out = { places: [], note: 0 };
  order.forEach(k => {
    let best = null, ba = Infinity;
    for (let n = 0; n < items[k].rects.length; n++) {
      const s = spot(k, n), on = nlRectsCover(s.g, placed, { n: s.n, area: s.area });
      const cost = on.area + (on.n ? sev.covered : 0) + sev.amb * s.amb;
      if (cost < ba - NL_FREE) { ba = cost; best = { n: n, note: on.area + (on.n ? NL_NOTE.covered : 0) + NL_NOTE.amb * s.amb }; }
      if (cost < NL_FREE) break;
    }
    out.places[k] = best.n;
    out.note += best.note;
    placed.push(items[k].rects[best.n]);
  });
  return out;
}

/* La place de chaque bloc (son rang dans rects) : la pose de la note la plus basse, la première à égalité ; une note nulle arrête la recherche.
   Ce qu'une place doit aux obstacles fixes et aux autres repères ne se calcule qu'une fois */
function nlBest(items, O) {
  items.forEach(o => {
    o.others = items.filter(p => p !== o && Math.hypot(p.c.x - o.c.x, p.c.y - o.c.y) >= NL_SAME).map(p => p.c);
    o.spots = [];
  });
  const spot = (k, n) => {
    const o = items[k];
    if (!o.spots[n]) {
      const r = o.rects[n], cv = nlCover(r, O);
      o.spots[n] = { g: twGrow(r, NL_MARGIN), n: cv.n, area: cv.area, amb: nlAmbiguities(o.c, r, n >= 8 ? nlLeadEnds(o.c, r, o.anchor) : null, o.others) };
    }
    return o.spots[n];
  };
  const forward = items.map((o, k) => k), orders = [forward, forward.slice().reverse()];
  let best = null;
  NL_SEVERITIES.some(sev => orders.some(order => {
    const got = nlLayout(items, spot, order, sev);
    if (!best || got.note < best.note - NL_FREE) best = got;
    return best.note < NL_FREE;
  }));
  return best.places;
}

/* Les noms en place pour la vue : les lectures, le calcul (nlBest), puis les écritures. Pendant l'image du briefing (TMX.plain), chaque bloc reprend la place retenue à l'écran. */
function placeNoneLabels() {
  if (twHold || !mapCreated) return;
  if (nlLeads) nlLeads.clearLayers();
  const refs = [];
  if (refGroup) refGroup.eachLayer(m => refs.push(m));
  const route = routeShown();       /* Routes sur « Aucune » : les références restent affichées, leurs noms se posent entre eux */
  if (route && ptMarkers.length !== S.points.length) {       /* marqueurs pas encore refaits : aucun calcul, les références à leur place d'origine */
    refs.forEach(m => { const e = m.getElement && m.getElement(), n = e && e.querySelector('.wp-name'); if (n) n.style.left = n.style.top = ''; });
    return;
  }
  if (!mapSized()) return;
  const items = [];
  const add = (key, mk, sel, ll, anchor) => { const e = mk.getElement && mk.getElement(), el = e && e.querySelector(sel); if (el) items.push({ key: key, mk: mk, el: el, ll: ll, anchor: anchor }); };
  if (route) ptMarkers.forEach((m, k) => add('wp' + k, m, '.wp-lbl', [S.points[k].lat, S.points[k].lon], 15));
  refs.forEach((m, k) => add('rf' + k, m, '.wp-name', m.getLatLng(), 12));
  if (!items.length) return;
  items.forEach(o => { o.w = o.el.offsetWidth; o.h = o.el.offsetHeight; });
  const O = TMX.plain ? null : nlObstacles(true, 'none');
  if (!nlLeads) nlLeads = L.layerGroup().addTo(map);
  items.forEach(o => {
    o.c = map.latLngToContainerPoint(o.ll);
    o.rects = NL_GAPS.reduce((all, g) => all.concat(nlSpots(o.c.x, o.c.y, o.w, o.h, g)), []);
  });
  const places = O ? nlBest(items, O) : items.map(o => nlChoice[o.key] || 0);
  if (O) nlChoice = {};
  items.forEach((o, k) => {
    const n = places[k], r = o.rects[n];
    if (O) nlChoice[o.key] = n;
    o.left = r.l - (o.c.x - o.anchor); o.top = r.t - (o.c.y - o.anchor);
    o.mk._nlLead = null;
    if (n >= 8) {       /* au-delà du premier anneau : un trait fin du bord du repère au bord du bloc */
      const ends = nlLeadEnds(o.c, r, o.anchor).map(q => map.containerPointToLatLng([q.x, q.y]));
      o.mk._nlLead = L.polyline(ends, { pane: 'wpleads', color: ROUTE_INK, weight: 1, opacity: 0.7, interactive: false, className: 'rp-lead' }).addTo(nlLeads);
    }
  });
  items.forEach(o => { o.el.style.left = o.left + 'px'; o.el.style.top = o.top + 'px'; });
}

/* Le trait de rappel d'un repère qu'on glisse se cache ; la pose refaite au lâcher le rend */
function nlHideLead(mk) { if (mk._nlLead && nlLeads) nlLeads.removeLayer(mk._nlLead); }

/* L'étiquette « cap · distance » (lab, ou null) et l'étiquette orange (amb, ou vide), au milieu de la branche puis à ses tiers, de chaque côté du tracé, d'abord à droite dans le sens de la route */
function nlLegLabels(a, b, pa, pb, len, lab, amb, O) {
  const mk = (cls, html) => {
    const m = L.marker([(a.lat + b.lat) / 2, (a.lon + b.lon) / 2], { interactive: false, keyboard: false,
      icon: L.divIcon({ className: 'leg-label-icon', iconSize: [0, 0], html: '<span class="' + cls + '">' + html + '</span>' }) }).addTo(decorGroup);
    const e = m.getElement() && m.getElement().firstChild;
    return { m: m, w: e && e.offsetWidth || html.length * 7 + 14, h: e && e.offsetHeight || 20 };
  };
  const items = [];
  if (lab !== null) items.push(Object.assign(mk('leg-label', lab), { dy: 0 }));
  if (amb) items.push(Object.assign(mk('amb-lab amb-solo', esc(amb)), { dy: 14 }));
  if (!items.length || !O) return;
  const ux = len > 0 ? (pb.x - pa.x) / len : 1, uy = len > 0 ? (pb.y - pa.y) / len : 0;
  const bw = Math.max.apply(null, items.map(x => x.w)) / 2, bt = Math.min.apply(null, items.map(x => x.dy === 0 ? -x.h / 2 : x.dy)), bb = Math.max.apply(null, items.map(x => x.dy === 0 ? x.h / 2 : x.dy + x.h));
  const rectsAt = q => items.map(x => { const t = q.y + (x.dy === 0 ? -x.h / 2 : x.dy); return { l: q.x - x.w / 2, t: t, r: q.x + x.w / 2, b: t + x.h }; });
  const cands = [];
  [0.5, 1 / 3, 2 / 3].forEach(f => [1, -1].forEach(sd => {
    const sx = -uy * sd, sy = ux * sd, s = 14 - Math.min(-bw * sx + bt * sy, bw * sx + bt * sy, -bw * sx + bb * sy, bw * sx + bb * sy);
    cands.push({ x: pa.x + (pb.x - pa.x) * f + sx * s, y: pa.y + (pb.y - pa.y) * f + sy * s });
  }));
  const q = cands[nlPick(cands.map(rectsAt), O)];
  rectsAt(q).forEach(r => O.rects.push(r));
  const ll = map.containerPointToLatLng([q.x, q.y]);
  items.forEach(x => x.m.setLatLng(ll));
}

/* Le nom sur la carte : 16 caractères au plus, « … » compris ; le nom entier se lit en infobulle */
function nlName(name) {
  const cs = Array.from(String(name == null ? '' : name)), cut = cs.length > LBL_MAX_CHARS;
  return { title: cut ? ' title="' + esc(name) + '"' : '', html: esc(cut ? cs.slice(0, LBL_MAX_CHARS - 1).join('') + '\u2026' : cs.join('')) };
}

function wpIcon(p, i, tm) {       /* le nom et l'heure forment un bloc, posé par placeNoneLabels */
  const nm = nlName(p.name);
  return L.divIcon({
    className: 'wp-icon', iconSize: [30, 30], iconAnchor: [15, 15],
    html: '<div class="wp-dot' + (i === sel ? ' sel' : '') + '">' + i + '</div><div class="wp-lbl"' + nm.title + '><div class="wp-name">' + nm.html +
      '</div><div class="' + wpTimeCls(tm, i) + '">' + wpTimeInner(tm, i) + '</div></div>'
  });
}

/* L'heure (ou le temps écoulé) sous chaque point, remise à jour pendant qu'un point se déplace (les marqueurs ne sont pas refaits) */
function updateTimes() {
  const tm = timing();
  ptMarkers.forEach((m, k) => {
    const el = m.getElement && m.getElement();
    const n = el && el.querySelector('.wp-time');
    if (n) { n.className = wpTimeCls(tm, k); n.innerHTML = wpTimeInner(tm, k); }
  });
  placeNoneLabels();       /* la largeur d'une heure change : le bloc est reposé (jamais pendant un glisser) */
  zoneTrimSoon();
}

/* Au doigt, la zone invisible de 44 × 44 d'un repère (.wp-icon, .rf-icon ::before) passe SOUS l'heure, le nom et le point d'un autre repère : là où elle les rencontre, elle cède (clip-path sur son pseudo-élément,
   --zone-clip), du côté qui lui garde le plus de surface sans jamais toucher le dessin du repère ; partout ailleurs elle reste de 44 × 44. Recalculée (une fois par image) quand les repères ou leurs heures changent. */
let zoneTrimRaf = 0;
function zoneTrimSoon() {
  if (zoneTrimRaf || !window.matchMedia || !window.matchMedia('(pointer: coarse)').matches) return;
  zoneTrimRaf = requestAnimationFrame(() => { zoneTrimRaf = 0; zoneTrim(); });
}
function zoneTrim() {
  const marks = Array.prototype.slice.call(document.querySelectorAll('.wp-icon, .rf-icon')).filter(m => m.getClientRects().length);
  const info = marks.map(m => {
    const r = m.getBoundingClientRect(), cx = (r.left + r.right) / 2, cy = (r.top + r.bottom) / 2;
    return { m: m, own: r, z: { l: cx - 22, t: cy - 22, r: cx + 22, b: cy + 22 },
      obs: Array.prototype.slice.call(m.querySelectorAll('.wp-time, .wp-name, .wp-dot, .rf-dot')).map(e => e.getBoundingClientRect()).filter(b => b.width > 0 && b.height > 0) };
  });
  info.forEach(a => {
    let il = 0, it = 0, ir = 0, ib = 0;
    info.forEach(o => {
      if (o === a) return;
      o.obs.forEach(b => {
        const zl = a.z.l + il, zt = a.z.t + it, zr = a.z.r - ir, zb = a.z.b - ib;
        if (!(zl < b.right && b.left < zr && zt < b.bottom && b.top < zb)) return;
        const c = [[b.right - a.z.l, it, ir, ib, 'l'], [il, b.bottom - a.z.t, ir, ib, 't'], [il, it, a.z.r - b.left, ib, 'r'], [il, it, ir, a.z.b - b.top, 'b']].filter(x => {
          const nl = x[4] === 'l' ? x[0] : il, nt = x[4] === 't' ? x[1] : it, nr = x[4] === 'r' ? x[2] : ir, nb = x[4] === 'b' ? x[3] : ib;
          return a.z.l + nl <= a.own.left && a.z.t + nt <= a.own.top && a.z.r - nr >= a.own.right && a.z.b - nb >= a.own.bottom;      /* la zone garde le repère entier */
        });
        let best = null, bestArea = -1;
        c.forEach(x => {
          const nl = x[4] === 'l' ? x[0] : il, nt = x[4] === 't' ? x[1] : it, nr = x[4] === 'r' ? x[2] : ir, nb = x[4] === 'b' ? x[3] : ib;
          const area = (44 - nl - nr) * (44 - nt - nb);
          if (area > bestArea) { bestArea = area; best = [nl, nt, nr, nb]; }
        });
        if (best) { il = best[0]; it = best[1]; ir = best[2]; ib = best[3]; }
      });
    });
    const v = (il || it || ir || ib) ? 'inset(' + [it, ir, ib, il].map(x => Math.max(0, Math.round(x * 10) / 10) + 'px').join(' ') + ')' : '';
    if (v) a.m.style.setProperty('--zone-clip', v); else a.m.style.removeProperty('--zone-clip');
  });
}

/* Les virages à l'inclinaison choisie (route active seulement, jamais les autres routes) : un virage qui tient a son arc (un liseré papier, puis un pointillé de la couleur de la route) et un point là où commencer à tourner ;
   un virage trop large est cerclé d'orange autour de son marqueur (le cercle n'est jamais exporté : TMX.plain). Au-dessus du tracé, sous les marqueurs ; refaits pendant le glisser d'un point. */
let turnLayers = [];
function drawTurns() {
  turnLayers.forEach(l => { if (routeGroup) routeGroup.removeLayer(l); });
  turnLayers = [];
  if (!routeGroup || S.turnBank === 0 || !routeShown() || S.points.length < 3) return;
  const tn = turnsOf(timing());
  const col = ROUTE_INK;
  const add = l => { l.addTo(routeGroup); turnLayers.push(l); };
  tn.forEach(o => {
    if (!o || !o.turn) return;
    if (o.wide) {
      if (!TMX.plain) add(L.circleMarker([S.points[o.i].lat, S.points[o.i].lon], { radius: 19, weight: 3, color: 'var(--mp-sig-orange-line)', opacity: 1, fill: false, dashArray: '6 4', interactive: false, className: 'rp-turn-bad' }));
      return;
    }
    const arc = rtnArc(o);
    add(L.polyline(arc, { color: ROUTE_CASING, weight: 5, opacity: 0.8, lineCap: 'round', lineJoin: 'round', interactive: false, className: 'rp-turn-halo' }));
    add(L.polyline(arc, { color: col, weight: 2.4, opacity: 1, dashArray: '5 4', lineCap: 'butt', lineJoin: 'round', interactive: false, className: 'rp-turn-arc' }));
    add(L.circleMarker(o.t1, { radius: 4, weight: 2, color: ROUTE_CASING, opacity: 1, fillColor: col, fillOpacity: 1, interactive: false, className: 'rp-turn-dot' }));
  });
}

function drawRoute() {
  if (!routeGroup) return;
  routeGroup.clearLayers();
  drawOthers();
  legSync();
  linePair = null;
  ptMarkers = [];
  if (!routeShown()) { drawDecor(); return; }      /* Routes sur « Aucune » : ni tracé, ni points, ni « + », ni traits, boîtes et étiquettes */
  const pts = S.points;
  const tm = timing();
  const ll = pts.map(p => [p.lat, p.lon]);
  if (ll.length > 1) {
    /* Le tracé : un trait d'encre de 4 px sur un liseré crème de 8 px, sur tous les fonds */
    linePair = [
      L.polyline(ll, { color: ROUTE_CASING, weight: 8, opacity: 1, lineCap: 'round', lineJoin: 'round', interactive: false }).addTo(routeGroup),
      L.polyline(ll, { color: ROUTE_INK, weight: 4, opacity: 1, lineCap: 'round', lineJoin: 'round', interactive: false }).addTo(routeGroup)
    ];
  }
  rpLetter(pts, RSET.active, ROUTE_INK, 30, routeGroup);       /* sa lettre : hors de son disque de point */
  turnLayers = [];
  drawTurns();
  for (let i = 1; i < pts.length; i++) {
    const a = pts[i - 1], b = pts[i];
    const pa = map.latLngToContainerPoint([a.lat, a.lon]), pb = map.latLngToContainerPoint([b.lat, b.lon]);
    const px = pa.distanceTo(pb);
    if (px >= INSERT_MIN_PX && tapMode !== 'read' && tapMode !== 'draw') {      /* en mode Lire ou Dessin, pas de « + » d'insertion */
      const q = [a.lat + (b.lat - a.lat) * INSERT_AT, a.lon + (b.lon - a.lon) * INSERT_AT];
      const ins = L.marker(q, {
        zIndexOffset: 400, keyboard: false, title: t('tip.insert'),
        icon: L.divIcon({ className: 'ins-icon', iconSize: [18, 18], iconAnchor: [9, 9], html: '<div class="ins">+</div>' })
      }).addTo(routeGroup);
      ins.on('click', ev => { L.DomEvent.stop(ev); if (tapMode !== 'read' && tapMode !== 'draw') insertPoint(i, q[0], q[1]); });
    }
  }
  pts.forEach((p, i) => {
    const mk = L.marker([p.lat, p.lon], { draggable: tapMode !== 'read', autoPan: true, zIndexOffset: i === sel ? 2000 : 1000, icon: wpIcon(p, i, tm), title: p.name });
    mk.lqObj = { kind: 'wp', ref: p };
    ptMarkers.push(mk);
    let was = null;       /* la position au début du glisser : le nom d'une extrémité se décide au lâcher */
    mk.on('dragstart', () => { twDragStart(); nlHideLead(mk); was = { lat: p.lat, lon: p.lon }; });
    mk.on('drag', ev => {
      const q = ev.target.getLatLng();
      p.lat = r7(q.lat); p.lon = r7(q.lng);
      if (linePair) { const l2 = S.points.map(x => [x.lat, x.lon]); linePair.forEach(pl => pl.setLatLngs(l2)); }
      drawTurns();
      renderNav();
      drawDecor();
      updateTimes();
    });
    mk.on('dragend', () => {
      twDragEnd();
      sel = i; selR = -1;
      if (was && S.points[i] === p) afNameEnd(S.theatre, S.points, i, was);
      persistState();
      setTimeout(() => { drawRoute(); drawRefs(); syncRows(); syncNames(); renderNav(); }, 0);
    });
    mk.on('click', ev => {
      L.DomEvent.stop(ev);
      const tg = ev.originalEvent && ev.originalEvent.target, onTime = !!(tg && tg.closest && tg.closest('.wp-time'));
      selectPoint(i);
      if (onTime) openTimeEdit(i);       /* toucher l'heure sous un point ouvre son champ au tableau de Navigation */
    });
    mk.addTo(routeGroup);
  });
  drawDecor();
  thrSync();       /* la route vue suit la route */
}

/* ============= TRAITS DES MINUTES, CHIFFRES ET BOÎTES DE BRANCHE ============= */
/* Les traits d'une branche : un trait coupe le tracé à angle droit à chaque minute entière (recomptée depuis le début de la branche),
   ou toutes les 5 minutes quand la branche est trop serrée ; pa : départ à l'écran, (ux, uy) : vecteur unitaire du sens du vol, len : longueur en px */
function drawTicks(i, pa, ux, uy, len, leg) {
  const T = leg.sec / 60;                       /* durée de la branche en minutes */
  if (!(T > 0) || !(len > 0)) return;
  const p = len / T;                            /* pixels par minute */
  let step;
  if (p >= TICK_DENSE_PX) step = 1;
  else if (5 * p >= TICK_DENSE_PX) step = 5;
  else return;
  const rx = -uy, ry = ux;                      /* à droite du sens du vol */
  const nEvery = Math.max(1, Math.ceil(TICK_NUM_GAP / (step * p)));   /* un chiffre sur n traits */
  const size = map.getSize();
  const cull = T / step > TICK_CULL_ABOVE;
  let j = 0;
  for (let k = step; k < T && T - k >= TICK_END_MIN; k += step) {
    j++;
    const f = k / T;
    const cx = pa.x + ux * len * f, cy = pa.y + uy * len * f;
    if (cull && (cx < -60 || cy < -60 || cx > size.x + 60 || cy > size.y + 60)) continue;
    /* le trait : 12 px de long (6 de chaque côté), 18 px aux multiples de 5 ; épaisseur 2,5 px sur un liseré de 4,5 px.
       Un bloc tourné, posé au pixel près (le marqueur Leaflet est arrondi : le reste sous-pixel passe par .lb-pos) */
    const tl = k % 5 === 0 ? 18 : 12;
    const tll = map.containerPointToLatLng([cx, cy]);
    const ab = map.project(tll);
    const fx = Math.round((ab.x - Math.round(ab.x)) * 100) / 100, fy = Math.round((ab.y - Math.round(ab.y)) * 100) / 100;
    const ang = Math.round(Math.atan2(ry, rx) * 180 / Math.PI * 1000) / 1000;
    L.marker(tll, {
      pane: 'legticks', interactive: false, keyboard: false,
      icon: L.divIcon({ className: 'rp-tick-icon', iconSize: [0, 0],
        html: '<div class="lb-pos" style="transform:translate(' + fx + 'px,' + fy + 'px)"><div class="rp-tick rp-leg' + i + (tl === 18 ? ' rp-tick5' : '') +
          '" data-leg="' + i + '" data-k="' + k + '" style="width:' + tl + 'px;left:' + (-tl / 2) + 'px;transform:rotate(' + ang + 'deg)"><i></i></div></div>' })
    }).addTo(decorGroup);
    if (j % nEvery === 0) {
      /* le chiffre : 20 px à gauche du tracé dans le sens du vol, côté opposé aux boîtes */
      const nl = map.containerPointToLatLng([cx - rx * TICK_NUM_OFF, cy - ry * TICK_NUM_OFF]);
      L.marker(nl, {
        pane: 'legnums', interactive: false, keyboard: false,
        icon: L.divIcon({ className: 'rp-tickn-icon', iconSize: [0, 0], html: '<span class="rp-tickn">' + esc(t('tick.fmt', { k: k })) + '</span>' })
      }).addTo(decorGroup);
    }
  }
}

/* Le contenu d'une boîte : [cap, distance, vitesse, altitude d'arrivée, ETE] ; la minimale ne garde que les deux premières */
function boxLines(i, leg, mode) {
  const p = S.points[i];
  const lines = [leg.cap + t(navIsMag() ? 'lb.mag' : 'lb.true'), fmtDist(leg.km)];
  if (mode === 'full') { lines.push(speedText(leg.v)); lines.push(altText(p)); lines.push(t('lb.ete') + ' ' + eteText(leg)); }
  return lines;
}

/* La classe de la ligne de vitesse d'une boîte : italique ambre (branche déduite), texte rouge (branche en erreur) ; à l'export, italique seul et normal */
function boxSpeedCls(leg) {
  if (leg.err) return TMX.plain ? '' : ' lb-err';
  if (leg.auto) return TMX.plain ? ' lb-auto lb-plain' : ' lb-auto';
  return '';
}

/* La boîte en maison : toit (le nom du point d'arrivée) puis les lignes. Toit en haut (up), ou toit en bas avec le nom au-dessus du toit
   et les lignes au-dessus du nom, dans le même ordre ; rot : l'angle appliqué ; (fx, fy) : le reste sous-pixel du centre */
function boxHtml(i, leg, mode, up, rot, fx, fy, amb) {
  const D = BOX_DIMS[mode], w = D.w, roof = D.roof, rows = D.rows, H = roof + rows * BOX_ROW_H, e = 0.8, m = w / 2;
  const lines = boxLines(i, leg, mode);
  let d, ys = [];
  if (up) {
    d = 'M' + e + ',' + roof + ' L' + m + ',' + e + ' L' + (w - e) + ',' + roof + ' L' + (w - e) + ',' + (H - e) + ' L' + e + ',' + (H - e) + ' Z';
    for (let k = 0; k < rows; k++) ys.push(roof + k * BOX_ROW_H);
  } else {
    const base = rows * BOX_ROW_H;
    d = 'M' + e + ',' + e + ' L' + (w - e) + ',' + e + ' L' + (w - e) + ',' + base + ' L' + m + ',' + (H - e) + ' L' + e + ',' + base + ' Z';
    for (let k = 1; k <= rows; k++) ys.push(k * BOX_ROW_H);
  }
  const ln = ys.map(y => 'M' + e + ',' + y + ' H' + (w - e)).join(' ');
  const nm = '<div class="lb-nm" style="top:' + (up ? roof - 17 : rows * BOX_ROW_H + 1) + 'px">' + (mode === 'full' ? esc(S.points[i].name.toUpperCase()) : '') + '</div>';
  const rowsHtml = lines.map((tx, k) =>
    '<div class="lb-r' + (mode === 'full' && k === 4 ? ' lb-ete' : '') + (mode === 'full' && k === 2 ? boxSpeedCls(leg) : '') + '" style="top:' + ((up ? roof : 0) + k * BOX_ROW_H) + 'px">' + esc(tx) + '</div>').join('');
  return '<div class="lb-pos" style="transform:translate(' + fx + 'px,' + fy + 'px)">' +
    '<div class="lb lb-' + mode + (up ? ' lb-up' : ' lb-down') + (amb ? ' lb-amb' : '') + '" data-leg="' + i + '" data-rot="' + rot + '" style="width:' + w + 'px;height:' + H + 'px;left:' + (-w / 2) + 'px;top:' + (-H / 2) + 'px;transform:rotate(' + rot + 'deg)">' +
    '<svg class="lb-shape" width="' + w + '" height="' + H + '" viewBox="0 0 ' + w + ' ' + H + '" aria-hidden="true"><path class="lb-bg" d="' + d + '"/><path class="lb-ln" d="' + ln + '"/></svg>' +
    (up ? nm + rowsHtml : rowsHtml + nm) + (amb ? '<div class="amb-lab amb-box" style="top:' + (H + 3) + 'px">' + esc(amb) + '</div>' : '') + '</div></div>';
}

/* Les textes de l'orange (le bloc commun les écrit) : l'étiquette d'une branche, le message d'un tronçon */
function ambOpts() { return { t: t, speedText: speedText, fr: CURRENT_LANG === 'fr', name: k => S.points[k] ? S.points[k].name : '', margin: S.speedMargin }; }
function ambLabel(tm, i) { return rtmLegLabel(tm.h, i, ambOpts()); }

/* L'emprise d'une boîte : la boîte, et sous son bas l'étiquette orange quand elle en porte une, à sa taille mesurée. Chaque partie : ses demi-dimensions et le décalage
   de son centre le long de la branche (le bas va vers l'arrière de la branche quand le toit est en haut, vers l'avant sinon) */
function ambSize(text) {
  const e = document.createElement('div');
  e.className = 'amb-lab';
  e.style.cssText = 'position:absolute;left:0;top:0;visibility:hidden';
  e.textContent = text;
  map.getContainer().appendChild(e);
  const size = { w: e.offsetWidth, h: e.offsetHeight };
  e.remove();
  return size;
}
function boxParts(mode, ux, uy, amb) {
  const D = BOX_DIMS[mode], H = D.roof + D.rows * BOX_ROW_H, parts = [{ off: 0, hw: D.w / 2, hh: H / 2 }];
  if (amb) {
    const s = ambSize(amb), up = Math.abs(Math.atan2(ux, -uy) * 180 / Math.PI) <= 90;
    parts.push({ off: (up ? -1 : 1) * (H / 2 + 3 + s.h / 2), hw: s.w / 2, hh: s.h / 2 });       /* .amb-box : à 3 px sous la boîte */
  }
  return parts;
}

/* Les places des boîtes que personne n'a déplacées : d'abord les boîtes déplacées à la main (obstacles dès le départ), puis les autres dans l'ordre de la route.
   Pour chacune, la première place libre, à partir du milieu de la branche : à droite puis à gauche, à la distance d'origine, puis plus loin (+34 puis +80 px) ;
   puis de même en glissant le long de la branche (±18 %, ±34 % de sa longueur). Aucune libre : celle qui couvre le moins. Les cercles de menace ne comptent pas. */
const BOX_ALONG = [0, 0.18, -0.18, 0.34, -0.34];
const BOX_FAR = [0, 34, 80];
const BOX_FREE = 0.5;
/* Les obstacles d'une boîte, en polygones, aux formes dessinées : le disque d'un point (rayon 15), le losange d'une référence (17 du centre à ses pointes),
   les carrés de lettre des routes ; et le tracé. Aucun texte, aucun cercle de menace */
function boxObstacles(px) {
  const round = (q, r, n) => ({ p: Array.from({ length: n }, (x, k) => [q.x + r * Math.cos(2 * Math.PI * k / n), q.y + r * Math.sin(2 * Math.PI * k / n)]), x: q.x, y: q.y, rad: r });
  const O = { polys: px.map(q => round(q, 15, 16)), segs: [] };
  if (DISP.refs) S.refs.forEach(p => O.polys.push(round(map.latLngToContainerPoint([p.lat, p.lon]), 17, 4)));
  const base = map.getContainer().getBoundingClientRect(), lts = map.getPane('letters');
  if (lts) lts.querySelectorAll('.rp-letter').forEach(e => { const r = e.getBoundingClientRect(); if (r.width > 0) O.polys.push(nlRectPoly({ l: r.left - base.left, t: r.top - base.top, r: r.right - base.left, b: r.bottom - base.top })); });
  for (let i = 1; i < px.length; i++) O.segs.push({ ax: px[i - 1].x, ay: px[i - 1].y, bx: px[i].x, by: px[i].y });
  return O;
}
/* Ce que couvre une boîte candidate : polys, avec la marge des noms, pour les repères et les boîtes ; segPolys, plus larges, pour le tracé */
function boxOverlap(polys, segPolys, O) {
  let a = 0;
  polys.forEach(poly => O.polys.forEach(o => { if (Math.hypot(o.x - poly.x, o.y - poly.y) < o.rad + poly.rad) a += nlClipArea(o.p, poly.p); }));
  segPolys.forEach(poly => O.segs.forEach(s => { a += nlSegLen(s, poly.p) * 8; }));
  return a;
}
function boxPose(px, tm) {
  boxAuto = {};
  const mode = S.legBoxes, D = BOX_DIMS[mode], O = boxObstacles(px), legs = [];
  for (let i = 1; i < px.length; i++) {
    const pa = px[i - 1], pb = px[i], len = pa.distanceTo(pb);
    if (len < BOX_MIN_PX) continue;
    const ux = (pb.x - pa.x) / len, uy = (pb.y - pa.y) / len;
    legs.push({ i: i, len: len, ux: ux, uy: uy, mx: (pa.x + pb.x) / 2, my: (pa.y + pb.y) / 2, parts: boxParts(mode, ux, uy, ambLabel(tm, i)) });
  }
  const at = (g, along, side, m) => g.parts.map(c => boxPoly(g.mx + (along + c.off) * g.ux - side * g.uy, g.my + (along + c.off) * g.uy + side * g.ux, g.ux, g.uy, c.hw, c.hh, m));
  legs.forEach(g => { const b = S.points[g.i].box; if (b) O.polys.push(...at(g, b.along, b.side, 0)); });
  legs.forEach(g => {
    if (S.points[g.i].box) return;
    let best = null, ba = Infinity;
    BOX_ALONG.some(k => BOX_FAR.some(far => [1, -1].some(sd => {
      const along = Math.round(k * g.len), side = sd * (D.w / 2 + BOX_GAP + far);
      const a = boxOverlap(at(g, along, side, NL_MARGIN), at(g, along, side, NL_MARGIN + 4), O);
      if (a < ba - NL_FREE) { ba = a; best = { along: along, side: side }; }
      return ba < BOX_FREE;
    })));
    boxAuto[g.i] = best;
    O.polys.push(...at(g, best.along, best.side, 0));
  });
}

/* La boîte de la branche (i-1 → i) : parallèle à sa branche, la pointe du toit dans le sens du tracé ; sa place est gardée en pixels
   (along le long du tracé, side à sa droite) depuis le milieu de la branche à l'écran */
function drawBox(i, pa, pb, len, leg, amb) {
  const mode = S.legBoxes, D = BOX_DIMS[mode];
  const p = S.points[i];
  const ux = (pb.x - pa.x) / len, uy = (pb.y - pa.y) / len;
  const rx = -uy, ry = ux;
  const mx = (pa.x + pb.x) / 2, my = (pa.y + pb.y) / 2;
  const place = p.box || boxAuto[i];       /* déplacée à la main, sinon choisie par le calcul */
  const along = place ? place.along : 0, side = place ? place.side : D.w / 2 + BOX_GAP;
  const cx = mx + along * ux + side * rx, cy = my + along * uy + side * ry;
  const h = Math.atan2(pb.x - pa.x, -(pb.y - pa.y)) * 180 / Math.PI;      /* cap à l'écran : 0 vers le haut, sens horaire */
  const up = Math.abs(h) <= 90;
  const rot = Math.round((up ? h : (h > 0 ? h - 180 : h + 180)) * 1000) / 1000;
  const ll = map.containerPointToLatLng([cx, cy]);
  const ab = map.project(ll);
  const fx = Math.round((ab.x - Math.round(ab.x)) * 100) / 100, fy = Math.round((ab.y - Math.round(ab.y)) * 100) / 100;
  boxParts(mode, ux, uy, amb).forEach(c => boxFeet.push({ ll: map.containerPointToLatLng([cx + c.off * ux, cy + c.off * uy]), ux: ux, uy: uy, hw: c.hw, hh: c.hh }));
  /* le trait de rappel : sous la boîte, du milieu de la branche à son centre */
  let recall = null;
  if (Math.abs(along) > 40 || Math.abs(side) > D.w / 2 + 36) {
    recall = L.polyline([map.containerPointToLatLng([mx, my]), ll], { color: routeColor(), weight: 1.4, opacity: 1, dashArray: '4 4', lineCap: 'butt', interactive: false, className: 'rp-recall rp-leg' + i }).addTo(decorGroup);
  }
  const mk = L.marker(ll, {
    pane: 'legboxes', draggable: true, autoPan: false, keyboard: false, title: t('lb.tip'),
    icon: L.divIcon({ className: 'lb-icon', iconSize: [0, 0], html: boxHtml(i, leg, mode, up, rot, fx, fy, amb) })
  }).addTo(decorGroup);
  const sp = map.latLngToContainerPoint(ll);
  mk.on('click', ev => { L.DomEvent.stop(ev); });
  mk.on('dragstart', () => { twDragStart(); if (recall) decorGroup.removeLayer(recall); });
  mk.on('dragend', () => {
    twDragEnd();
    const q = map.latLngToContainerPoint(mk.getLatLng());
    const dx = cx + (q.x - sp.x) - mx, dy = cy + (q.y - sp.y) - my;
    const clamp = v => Math.max(-BOX_LIMIT, Math.min(BOX_LIMIT, Math.round(v)));
    if (S.points[i]) S.points[i].box = { along: clamp(dx * ux + dy * uy), side: clamp(dx * rx + dy * ry) };
    persistState();
    setTimeout(drawDecor, 0);
  });
}

/* Tout ce qui se dessine le long des branches ; redessiné au zoom, à chaque changement de la route ou des réglages */
function drawDecorNow() {
  if (!decorGroup) return;
  decorGroup.clearLayers();
  boxFeet = [];
  if (!routeShown()) return;
  const pts = S.points;
  if (pts.length < 2) return;
  const tm = timing();
  const px = pts.map(p => map.latLngToContainerPoint([p.lat, p.lon]));
  const none = S.legBoxes === 'none', O = none && mapSized() ? nlObstacles(false, 'home') : null;
  if (!none && !twHold && !TMX.plain) boxPose(px, tm);       /* pendant un glisser, et pour l'image du briefing, les places choisies restent */
  for (let i = 1; i < pts.length; i++) {
    const pa = px[i - 1], pb = px[i];
    const len = pa.distanceTo(pb);
    const leg = tm.legs[i];
    if (len > 0) drawTicks(i, pa, (pb.x - pa.x) / len, (pb.y - pa.y) / len, len, leg);
    const amb = TMX.plain ? '' : ambLabel(tm, i);       /* « → 240 km/h (+9 %) » sous la boîte d'une branche libre d'un tronçon orange ; jamais à l'export */
    const solo = () => {                  /* l'étiquette orange seule, au milieu de la branche : chaque branche orange a la sienne, sans condition de longueur */
      const a = pts[i - 1], b = pts[i];
      L.marker([(a.lat + b.lat) / 2, (a.lon + b.lon) / 2], {
        interactive: false, keyboard: false,
        icon: L.divIcon({ className: 'leg-label-icon', iconSize: [0, 0], html: '<span class="amb-lab amb-solo">' + esc(amb) + '</span>' })
      }).addTo(decorGroup);
    };
    if (none) {
      /* « Aucune » : l'étiquette « cap · distance » de toujours (branche d'au moins 120 px), et l'orange seule ; posées à côté du tracé */
      nlLegLabels(pts[i - 1], pts[i], pa, pb, len, len >= LEG_LABEL_MIN_PX ? leg.cap + '° · ' + esc(fmtDist(leg.km)) : null, amb, O);
    } else if (len >= BOX_MIN_PX) {
      drawBox(i, pa, pb, len, leg, amb);
    } else if (amb) solo();
  }
}

function drawDecor() {
  spStale();
  drawDecorNow();
  syncTowns();       /* les boîtes de branche sont des obstacles pour les villes */
  zoneTrimSoon();
}

/* Les points de référence : un losange et sa lettre, sans ligne qui les relie ; sous les points de la route */
function rfIcon(p, i) {
  const nm = nlName(p.name);
  return L.divIcon({
    className: 'rf-icon', iconSize: [24, 24], iconAnchor: [12, 12],
    html: '<div class="rf-dot' + (i === selR ? ' sel' : '') + '"><span>' + refLetter(i) + '</span></div><div class="wp-name"' + nm.title + '>' + nm.html + '</div>'
  });
}

function drawRefs() {
  spStale();
  if (!refGroup) return;
  refGroup.clearLayers();
  (DISP.refs ? S.refs : []).forEach((p, i) => {
    /* la référence choisie passe devant les points (leur volet, au-dessus du point choisi) : c'est elle que le glisser prend ; les autres restent sous les points */
    const mk = L.marker([p.lat, p.lon], { pane: i === selR ? 'markerPane' : 'refs', draggable: tapMode !== 'read', autoPan: true, zIndexOffset: i === selR ? 3000 : 0, icon: rfIcon(p, i), title: p.name });
    mk.on('dragstart', () => { twDragStart(); nlHideLead(mk); });
    mk.on('drag', ev => {
      const q = ev.target.getLatLng();
      p.lat = r7(q.lat); p.lon = r7(q.lng);
      renderNav();
    });
    mk.on('dragend', () => {
      twDragEnd();
      selR = i; sel = -1;
      persistState();
      setTimeout(() => { drawRoute(); drawRefs(); syncRows(); renderNav(); }, 0);
    });
    mk.lqObj = { kind: 'rf', ref: p };
    mk.on('click', ev => { L.DomEvent.stop(ev); selectRef(i); });
    mk.addTo(refGroup);
  });
  drawDecor();       /* les références sont des obstacles pour les boîtes et les noms ; drawDecor repose les villes et les zones de toucher */
}

function selectPoint(i) {
  sel = i; selR = -1;
  drawRoute();
  drawRefs();
  syncRows();
}

function selectRef(i) {
  selR = i; sel = -1;
  drawRoute();
  drawRefs();
  syncRows();
}

function newPointFrom(src, lat, lon, rank) {
  return { name: nextName(S.points, rank), lat: r7(lat), lon: r7(lon), alt: src ? src.alt : 0, altRef: src ? src.altRef : 'AGL', pid: newPid(pidsOf(S.points)) };
}

/* Un point d'une référence neuve : altitude et référence de la référence précédente, sinon 0 et MSL */
function newRefFrom(src, lat, lon, rank) {
  return { name: nextRefName(S.refs, rank), lat: r7(lat), lon: r7(lon), alt: src ? src.alt : 0, altRef: src ? src.altRef : 'MSL', pid: newPid(pidsOf(S.refs)) };
}

/* Ajoute un point à la fin de la route (null au plafond) ; name : le nom imposé (un aérodrome), sinon WP<k>, ou celui de l'aérodrome où il est posé ; wait : la position reste à donner, il reste WP<k> */
function addPoint(lat, lon, name, wait) {
  if (S.points.length >= MAX_POINTS) { showToast(t('toast.max'), { type: 'err' }); return null; }
  const last = S.points.length ? S.points[S.points.length - 1] : null;
  const p = newPointFrom(last, lat, lon, S.points.length);
  if (name) p.name = name;
  S.points.push(p);
  sel = S.points.length - 1; selR = -1;
  afNamePass(S.theatre, S.points, sel - 1);       /* la route continue : l'ancien dernier */
  if (!name && !wait) afNameEnd(S.theatre, S.points, sel, null);
  afterEdit(true);
  return p;
}

/* Ajoute un point de référence à la fin de la liste (null au plafond) */
function addRef(lat, lon, name) {
  if (S.refs.length >= MAX_REFS) { showToast(t('toast.maxRefs'), { type: 'err' }); return null; }
  const last = S.refs.length ? S.refs[S.refs.length - 1] : null;
  const p = newRefFrom(last, lat, lon, S.refs.length);
  if (name) p.name = name;
  S.refs.push(p);
  selR = S.refs.length - 1; sel = -1;
  afterEdit(true);
  return p;
}

/* Selon le mode du contrôle de la carte : un point de route ou une référence */
function addAt(lat, lon, name) {
  if (SR.open) { srClose(); return null; }       /* un toucher sur la carte, la recherche ouverte : il ferme le panneau et ne pose rien */
  if (tapMode === 'read' || tapMode === 'draw' || tapMode === 'ruler') return null;
  return tapMode === 'ref' ? addRef(lat, lon, name) : addPoint(lat, lon, name);
}

function onMapClick(ev) {
  if (CO.eat) { CO.eat = false; return; }       /* ce clic a fermé la bulle des coordonnées : il ne fait rien d'autre */
  if (tapMode === 'draw') { drMapClick(ev); return; }
  if (tapMode === 'ruler') { rlTap(ev.latlng); return; }
  if (tapMode === 'read' && !SR.open) reliefTap(ev);       /* un toucher qui n'ouvre rien (et qui ne ferme pas la recherche) : l'altitude du sol (relief) ; la souris l'a déjà au pointeur */
  addAt(ev.latlng.lat, ev.latlng.lng);
}

/* Aérodrome touché : le point ou la référence porte son nom en majuscules, et un toast le dit */
function addFromAirfield(lat, lon, name) {
  const p = addAt(lat, lon, name);
  if (p) showToast(t(tapMode === 'ref' ? 'toast.refAdded' : 'toast.pointAdded', { name: p.name }));
}

/* Insère un point dans la branche (i-1 → i), à son rang ; altitude et référence du point suivant */
function insertPoint(i, lat, lon) {
  if (S.points.length >= MAX_POINTS) { showToast(t('toast.max'), { type: 'err' }); return; }
  S.points.splice(i, 0, newPointFrom(S.points[i], lat, lon, i));
  sel = i;
  afterEdit(true);
}

function deletePoint(i) {
  S.points.splice(i, 1);
  if (S.points.length) { delete S.points[0].gs; delete S.points[0].gsLock; delete S.points[0].gsAuto; delete S.points[0].box; }   /* le point 0 n'a ni vitesse ni boîte */
  if (sel > i) sel--;
  else if (sel === i) sel = Math.min(i, S.points.length - 1);
  afterEdit(true);
}

function deleteRef(i) {
  S.refs.splice(i, 1);
  if (selR > i) selR--;
  else if (selR === i) selR = Math.min(i, S.refs.length - 1);
  afterEdit(true);
}

/* Après une modification des listes : enregistrer, redessiner la carte, la fiche et (si rebuild) les rangées */
function afterEdit(rebuildRows) {
  persistState();
  drawRoute();
  drawRefs();
  if (rebuildRows) { renderPts(); renderRefs(); } else syncRows();
  renderNav();
  syncControls();
}

/* ============= PLUSIEURS OBJETS AU MÊME ENDROIT : LEQUEL ? =============
   Un toucher ou un clic sur un point de la route, une référence, un aérodrome ou un symbole (calques et dessins), et au moins deux de ces objets au même endroit : une liste près du doigt.
   « Au même endroit » : au doigt ou au stylet, le centre du symbole à LQ_NEAR px au plus du point touché ; à la souris, le pointeur dans le symbole lui-même. Un nom, une heure, Entrée au clavier et
   un glisser agissent tout de suite. Modes Point, Réf. et Lire. Le clic est pris en capture sur la carte, avant Leaflet ; choisir une ligne rejoue le clic du marqueur de l'objet : ses propres écouteurs.
   La liste garde l'objet, jamais le marqueur (les marqueurs sont refaits à chaque choix). Rien n'est écrit. */
const LQ_NEAR = 22;        /* au doigt : la distance du point touché au centre d'un symbole, en px */
const LQ_SLOP = 10;        /* au-delà, le geste est un glissé */
const LQ_ROWS = 6;         /* les lignes montrées sans défiler */
const LQ_RING = 28;        /* le rayon de l'anneau autour du point touché */
const LQ_FAR = 100;        /* un symbole dont le point est plus loin n'est pas mesuré */
const LQ_TIP = 8;          /* la hauteur de la pointe */
const LQ_GEST = { type: '', x: 0, y: 0, multi: false, moved: false, fresh: false };       /* le dernier geste de la carte */
const LQ = { cur: null };  /* la liste ouverte : { panel, head, rows, ring, objs, x, y, at } */

/* Les marqueurs des objets, dans l'ordre de la liste : les points par numéro, les références par lettre, les aérodromes, les symboles */
function lqMarkers() {
  const out = ptMarkers.slice();
  [refGroup, afLayer, cfGroup].forEach(g => { if (g) g.eachLayer(m => { if (m.lqObj) out.push(m); }); });
  return out;
}

/* Un symbole seul : sans les textes que son icône porte à côté de lui (désignation, formation) */
function lqBare(it) { return symRender(Object.assign({}, it, { name: '', formation: '' }), symPx(it.size)); }

/* Le rectangle (px de la fenêtre) du dessin d'un symbole, sans les textes de son icône */
function lqSymRect(m) {
  const q = map.latLngToContainerPoint(m.getLatLng()), c = map.getContainer().getBoundingClientRect(), b = lqBare(m.lqObj.ref);
  return { left: c.left + q.x - b.ax, top: c.top + q.y - b.ay, width: b.w, height: b.h };
}

/* Le point (px de la fenêtre) est-il sur le symbole du marqueur : au doigt, près de son centre ; à la souris, dans sa forme (disque, losange, icône) */
function lqHit(m, x, y, finger) {
  const el = m.getElement && m.getElement();
  if (!el) return false;
  const o = m.lqObj, sym = o.kind === 'wp' ? el.querySelector('.wp-dot') : o.kind === 'rf' ? el.querySelector('.rf-dot') : el;
  if (!sym || !sym.getClientRects().length) return false;       /* non dessiné (un aérodrome à ce zoom) */
  let r = sym.getBoundingClientRect();
  if (o.kind === 'cf' && o.ref.type === 'symbol') {
    const q = map.latLngToContainerPoint(m.getLatLng()), c = map.getContainer().getBoundingClientRect();
    if (Math.hypot(x - c.left - q.x, y - c.top - q.y) > LQ_FAR) return false;
    r = lqSymRect(m);
  }
  const hw = r.width / 2, hh = r.height / 2;
  const dx = Math.abs(x - (r.left + hw)), dy = Math.abs(y - (r.top + hh));
  if (finger) return Math.hypot(dx, dy) <= LQ_NEAR;
  if (o.kind === 'rf') return dx / hw + dy / hh <= 1;
  const square = (o.kind === 'af' && o.ref[3] === 'h') || (o.kind === 'cf' && o.ref.type === 'symbol');
  return square ? dx <= hw && dy <= hh : Math.hypot(dx, dy) <= hw;
}

/* Le clic de la carte, en capture : il n'ouvre la liste que s'il tombe sur un objet et qu'un autre est au même endroit ; sinon il suit son chemin */
function lqClick(ev) {
  const fresh = LQ_GEST.fresh;
  LQ_GEST.fresh = false;
  if (!ev.detail || (tapMode !== 'wp' && tapMode !== 'ref' && tapMode !== 'read') || EXP.on || !coOnMap(ev)) return;       /* detail 0 : le clavier, ou un clic posé par le code */
  if (ev.target.closest('.wp-lbl, .wp-name, .af-name')) return;       /* un nom ou une heure : sans ambiguïté */
  if (fresh && (LQ_GEST.multi || LQ_GEST.moved)) return;
  const all = lqMarkers();
  const own = all.find(m => m.getElement() && m.getElement().contains(ev.target));
  if (!own) return;
  const drag = own.dragging && own.dragging.enabled() ? own.dragging : map.dragging;
  if (drag && drag.moved()) return;       /* la fin d'un glisser : Leaflet n'en fait pas un clic non plus */
  const type = ev.pointerType || (fresh ? LQ_GEST.type : ''), finger = type === 'touch' || type === 'pen';
  const x = fresh ? LQ_GEST.x : ev.clientX, y = fresh ? LQ_GEST.y : ev.clientY;
  if (own.lqObj.kind === 'cf' && own.lqObj.ref.type === 'symbol') {       /* touché hors de son dessin, dans son icône : sa désignation ou sa formation, c'est son nom */
    const r = lqSymRect(own);
    if (x < r.left || x > r.left + r.width || y < r.top || y > r.top + r.height) return;
  }
  const here = all.filter(m => m === own || lqHit(m, x, y, finger));       /* l'objet touché en est toujours (au doigt, sa zone de 44 px dépasse les LQ_NEAR px) */
  if (here.length < 2) return;
  ev.stopPropagation();
  ev.preventDefault();
  lqOpen(here, x, y);
}

/* Le contenu d'une ligne : le symbole tel qu'à la carte, le nom, et à droite l'heure (un point) ou la nature */
function lqFill(row, m, tm) {
  const o = m.lqObj, p = o.ref;
  const el = (tag, cls, text) => { const e = document.createElement(tag); e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  const ico = el('span', 'lq-ico'), nm = el('span', 'lq-nm'), right = el('span', 'lq-r');
  if (o.kind === 'wp') {
    const i = S.points.indexOf(p);
    ico.appendChild(el('span', 'wp-dot' + (i === sel ? ' sel' : ''), i));
    nm.textContent = hasText(p.name) ? p.name : t('lq.pt', { n: i });
    right.className = 'lq-r lq-time' + (timeRed(tm, i) ? ' red' : timeAmb(tm, i) ? ' amb' : '');
    right.innerHTML = wpTimeInner(tm, i);
  } else if (o.kind === 'rf') {
    const i = S.refs.indexOf(p), dot = el('span', 'rf-dot' + (i === selR ? ' sel' : ''));
    dot.appendChild(el('span', '', refLetter(i)));
    ico.appendChild(dot);
    nm.textContent = hasText(p.name) ? p.name : t('lq.ref') + ' ' + refLetter(i);
    right.textContent = t('lq.ref');
  } else if (o.kind === 'af') {
    const heli = p[3] === 'h', dot = el('span', 'af-icon ' + (heli ? 'af-h' : 'af-a'));
    if (heli) dot.appendChild(el('b', '', 'H'));
    ico.appendChild(dot);
    nm.textContent = p[0];
    right.textContent = t(heli ? 'fiche.type.h' : 'fiche.type.a');
  } else {
    const kind = p.type === 'symbol' ? symLabel(p.sidc) : drKindLabel(p.kind);
    if (p.type === 'symbol') ico.innerHTML = lqBare(p).svg;
    else ico.appendChild(m.getElement().querySelector('svg').cloneNode(true));
    nm.textContent = hasText(p.name) ? p.name : kind;
    right.className = 'lq-r lq-kind';
    right.textContent = hasText(p.name) ? kind : '';
  }
  row.appendChild(ico); row.appendChild(nm); row.appendChild(right);
}

function lqOpen(markers, x, y) {
  lqClose();
  /* une seule chose à la fois : la bulle, la fiche d'un objet, la recherche, les crédits et les menus se ferment */
  coClose(); map.closePopup(); srClose(); creditsOpen(false); mnClose(false); dspClose(false); if (TBM.cur) tbmClose(false);
  const tm = timing(), title = t('lq.title', { n: markers.length });
  const panel = document.createElement('div');
  panel.className = 'tbm-panel lq-panel';
  panel.id = 'lq-panel';
  const head = document.createElement('div');
  head.className = 'lq-head';
  const h = document.createElement('span');
  h.className = 'lq-title';
  h.textContent = title;
  const close = document.createElement('button');
  close.type = 'button';
  close.className = 'lq-x';
  close.setAttribute('aria-label', t('ui.close'));
  close.title = t('ui.close');
  close.textContent = '\u00d7';
  head.appendChild(h); head.appendChild(close);
  const rows = document.createElement('div');
  rows.className = 'lq-rows';
  rows.setAttribute('role', 'menu');
  rows.setAttribute('aria-label', title);
  rows.tabIndex = -1;
  markers.forEach((m, k) => {
    const row = document.createElement('div');
    row.className = 'tbm-opt lq-opt';
    row.setAttribute('role', 'menuitem');
    row.tabIndex = -1;
    row.setAttribute('data-k', k);
    lqFill(row, m, tm);
    rows.appendChild(row);
  });
  panel.appendChild(head); panel.appendChild(rows);
  const ring = document.createElement('div');
  ring.className = 'lq-ring';
  map.getContainer().appendChild(ring);
  document.body.appendChild(panel);       /* en fin de <body>, comme les menus : le geste retour du téléphone la ferme par son Échap */
  const at = map.getContainer().getBoundingClientRect();
  LQ.cur = { panel: panel, head: head, rows: rows, ring: ring, objs: markers.map(m => m.lqObj), x: x, y: y, at: [at.left, at.top] };
  close.addEventListener('click', () => lqClose());
  rows.addEventListener('click', e => { const row = e.target.closest('.lq-opt'); if (row) lqPick(+row.getAttribute('data-k')); });
  panel.addEventListener('keydown', lqKey);
  lqPlace();
  rows.focus({ preventScroll: true });
}

/* Sous le point touché, sinon au-dessus (sous les boutons de mode d'abord) ; toujours entière dans la carte. Six lignes au plus sans défiler ; une carte trop basse : elle couvre le point et défile */
function lqPlace() {
  const c = LQ.cur, p = c.panel, mr = map.getContainer().getBoundingClientRect(), bar = $('tapmode');
  const left0 = Math.max(0, mr.left) + 4, right0 = Math.min(document.documentElement.clientWidth, mr.right) - 4;
  const top0 = Math.max(0, mr.top) + 4, bot = Math.min(window.innerHeight, mr.bottom) - 4;
  const topBar = bar && bar.getClientRects().length ? Math.max(top0, bar.getBoundingClientRect().bottom + 4) : top0;
  const w = Math.min(300, right0 - left0);
  p.style.width = w + 'px';
  const list = c.rows.children, frame = p.offsetHeight - c.rows.offsetHeight;
  const cap = list.length > LQ_ROWS ? list[LQ_ROWS].offsetTop - list[0].offsetTop : c.rows.offsetHeight;
  let h = frame + cap, top, side = '';
  const gap = LQ_RING + LQ_TIP;
  if (c.y + gap + h <= bot) { top = c.y + gap; side = 'lq-below'; }
  else if (c.y - gap - h >= topBar) { top = c.y - gap - h; side = 'lq-above'; }
  else if (c.y - gap - h >= top0) { top = c.y - gap - h; side = 'lq-above'; }
  else {
    h = Math.min(h, bot - top0);
    top = Math.max(bot - h >= topBar ? topBar : top0, Math.min(c.y + gap, bot - h));
  }
  c.rows.style.maxHeight = (h - frame) + 'px';
  const left = Math.max(left0, Math.min(c.x - w / 2, right0 - w));
  p.style.left = left + 'px';
  p.style.top = top + 'px';
  if (side) p.classList.add(side);
  p.style.setProperty('--lq-tip', Math.max(14, Math.min(w - 14, c.x - left)) + 'px');
  Object.assign(c.ring.style, { left: (c.x - mr.left - LQ_RING) + 'px', top: (c.y - mr.top - LQ_RING) + 'px', width: 2 * LQ_RING + 'px', height: 2 * LQ_RING + 'px' });
}

function lqClose() {
  const c = LQ.cur;
  if (!c) return;
  LQ.cur = null;
  const had = c.panel.contains(document.activeElement);
  c.panel.remove();
  c.ring.remove();
  if (had) map.getContainer().focus({ preventScroll: true });       /* le focus revient à la carte */
}

/* Choisir une ligne : le toucher de l'objet seul, par les écouteurs de son marqueur d'aujourd'hui (un objet disparu entre-temps : rien) */
function lqPick(k) {
  const o = LQ.cur.objs[k];
  lqClose();
  const m = lqMarkers().find(x => x.lqObj.ref === o.ref);
  if (m) m.fire('click', { latlng: m.getLatLng() });
}

function lqKey(e) {
  const c = LQ.cur;
  if (!c) return;
  const rows = Array.prototype.slice.call(c.rows.children), cur = rows.indexOf(document.activeElement);
  const go = k => { rows[k].focus({ preventScroll: true }); rows[k].scrollIntoView({ block: 'nearest' }); };
  const k = e.key;
  if (k === 'ArrowDown') { e.preventDefault(); go(cur < 0 ? 0 : Math.min(rows.length - 1, cur + 1)); }
  else if (k === 'ArrowUp') { e.preventDefault(); go(cur < 0 ? rows.length - 1 : Math.max(0, cur - 1)); }
  else if (k === 'Home') { e.preventDefault(); go(0); }
  else if (k === 'End') { e.preventDefault(); go(rows.length - 1); }
  else if ((k === 'Enter' || k === ' ') && cur >= 0) { e.preventDefault(); lqPick(cur); }
  else if (k === 'Tab') lqClose();
}

/* Un toucher ou un clic hors de la liste la ferme. Sur la carte, il ne fait rien d'autre (comme la bulle des coordonnées) ; un mode, un onglet ou un bouton touché agit */
function lqOutside(e) {
  const c = LQ.cur;
  if (!c || c.panel.contains(e.target)) return;
  const onMap = map.getContainer().contains(e.target) && coOnMap(e);
  lqClose();
  if (onMap) tbmSwallowNext();
}

function lqBind() {
  const mc = map.getContainer();
  mc.addEventListener('pointerdown', ev => {
    if (ev.isPrimary) Object.assign(LQ_GEST, { type: ev.pointerType, x: ev.clientX, y: ev.clientY, multi: false, moved: false, fresh: true });
    else LQ_GEST.multi = true;       /* un second doigt : un pincement */
  }, true);
  mc.addEventListener('pointerup', ev => { if (ev.isPrimary && Math.hypot(ev.clientX - LQ_GEST.x, ev.clientY - LQ_GEST.y) > LQ_SLOP) LQ_GEST.moved = true; }, true);
  /* Lâché sur un autre élément que celui pressé, le bouton donne un clic à leur parent commun : Leaflet n'y voit pas la fin d'un glisser et y poserait un point */
  mc.addEventListener('click', ev => {
    if (!twDropClick) return;
    twDropClick = false;
    ev.stopImmediatePropagation();
    ev.preventDefault();
  }, true);
  mc.addEventListener('click', lqClick, true);
  document.addEventListener('pointerdown', lqOutside, true);
  /* Échap ferme la liste avant tout le reste : elle prend la touche (en capture) */
  document.addEventListener('keydown', ev => {
    if (ev.key !== 'Escape' || !LQ.cur) return;
    ev.preventDefault();
    ev.stopPropagation();
    lqClose();
  }, true);
  map.on('movestart zoomstart resize', lqClose);
  window.addEventListener('resize', lqClose);
  window.addEventListener('blur', lqClose);
  window.addEventListener('scroll', () => {       /* la page défile et emporte la carte (un autre défilement ne la déplace pas) */
    if (!LQ.cur) return;
    const r = mc.getBoundingClientRect();
    if (Math.abs(r.left - LQ.cur.at[0]) > 0.5 || Math.abs(r.top - LQ.cur.at[1]) > 0.5) lqClose();
  }, true);
}

/* ============= CALQUES : GÉOMÉTRIE ET DESSIN ============= */
let cfGroup = null;           /* les objets des calques visibles, dans le pane « layers » (z-index 390) */
let cfPointMarks = [];        /* les symboles de points : { mk, name } — le nom ne se dessine qu'à partir du zoom 11 ; un sommet nommé : { mk, name, zoom, cls, color, halo } */

const CF_RAD = Math.PI / 180;

/* La destination sur la sphère (rayon 6 371 008,8 m) : [lat, lon], un cap (degrés vrais) et une distance en NM */
function cfDest(p, brg, nm) { const d = legDest({ lat: p[0], lon: p[1] }, brg, nm * NM_KM); return [d.lat, d.lon]; }

/* La boîte de CombatFlite : ses quatre coins (NO, NE, SE, SO), les traits de sa grille, le milieu du côté NO–NE */
function cfBoxGeom(b) {
  const no = cfDest([b.lat, b.lon], b.brg - 90, b.widthNm / 2);
  const ne = cfDest(no, b.brg, b.lengthNm);
  const se = cfDest(ne, b.brg + 90, b.widthNm);
  const so = cfDest(se, b.brg + 180, b.lengthNm);
  const grid = [];
  for (let k = 1; k < b.gridH; k++) { const a = cfDest(no, b.brg, b.lengthNm * k / b.gridH); grid.push([a, cfDest(a, b.brg + 90, b.widthNm)]); }
  for (let k = 1; k < b.gridV; k++) { const a = cfDest(no, b.brg + 90, b.widthNm * k / b.gridV); grid.push([a, cfDest(a, b.brg, b.lengthNm)]); }
  return { corners: [no, ne, se, so], grid: grid, nameAt: [(no[0] + ne[0]) / 2, (no[1] + ne[1]) / 2] };
}

/* L'hippodrome : la branche d'arrivée va de (lat2, lon2) à (lat, lon) au cap brg ; le virage est à la gauche de brg (clockwise faux) ou à sa
   droite ; deux branches écartées de widthNm, reliées par deux demi-cercles de diamètre widthNm. Repère métrique local autour de (lat, lon). */
function cfOrbitGeom(o) {
  const kx = Math.cos(o.lat * CF_RAD) * 111320, ky = 110540;
  const xy = (la, lo) => [(lo - o.lon) * kx, (la - o.lat) * ky];
  const ll = p => [o.lat + p[1] / ky, o.lon + p[0] / kx];
  const th = o.brg * CF_RAD, ux = Math.sin(th), uy = Math.cos(th);
  const nx = o.clockwise ? uy : -uy, ny = o.clockwise ? -ux : ux;          /* le côté du virage : la gauche de brg, ou sa droite */
  const w = o.widthNm * NM_M, r = w / 2;
  const a0 = xy(o.lat2, o.lon2), a1 = [0, 0];
  const pts = [a0, a1];
  const cx1 = a1[0] + nx * r, cy1 = a1[1] + ny * r;                        /* centre du demi-cercle d'arrivée */
  for (let k = 1; k <= 12; k++) { const a = Math.PI * k / 12; pts.push([cx1 + r * (-Math.cos(a) * nx + Math.sin(a) * ux), cy1 + r * (-Math.cos(a) * ny + Math.sin(a) * uy)]); }
  const cx0 = a0[0] + nx * r, cy0 = a0[1] + ny * r;                        /* centre du demi-cercle de départ */
  for (let k = 0; k <= 12; k++) { const a = Math.PI * k / 12; pts.push([cx0 + r * (Math.cos(a) * nx - Math.sin(a) * ux), cy0 + r * (Math.cos(a) * ny - Math.sin(a) * uy)]); }
  const outer = [(a0[0] + a1[0]) / 2 + nx * w, (a0[1] + a1[1]) / 2 + ny * w];
  return { path: pts.map(ll), nameAt: ll(outer) };
}

/* Une bande de widthNm centrée sur la ligne : les côtés décalés de widthNm / 2, la direction en un point étant celle de ses deux voisins */
function cfBand(pts, widthNm) {
  const half = widthNm * NM_M / 2, left = [], right = [];
  for (let i = 0; i < pts.length; i++) {
    const a = pts[Math.max(0, i - 1)], b = pts[Math.min(pts.length - 1, i + 1)], p = pts[i];
    const kx = Math.cos(p[0] * CF_RAD) * 111320, ky = 110540;
    let dx = (b[1] - a[1]) * kx, dy = (b[0] - a[0]) * ky;
    const m = Math.hypot(dx, dy) || 1;
    dx /= m; dy /= m;
    const nx = -dy, ny = dx;
    left.push([p[0] + ny * half / ky, p[1] + nx * half / kx]);
    right.push([p[0] - ny * half / ky, p[1] - nx * half / kx]);
  }
  return left.concat(right.reverse());
}

/* La courbe de Catmull-Rom qui passe par les points, fermée : 8 segments par côté */
function cfSpline(pts) {
  const n = pts.length, out = [];
  const g = i => pts[((i % n) + n) % n];
  for (let i = 0; i < n; i++) {
    const p0 = g(i - 1), p1 = g(i), p2 = g(i + 1), p3 = g(i + 2);
    for (let k = 0; k < 8; k++) {
      const u = k / 8, u2 = u * u, u3 = u2 * u;
      out.push([0, 1].map(c => 0.5 * (2 * p1[c] + (-p0[c] + p2[c]) * u + (2 * p0[c] - 5 * p1[c] + 4 * p2[c] - p3[c]) * u2 + (-p0[c] + 3 * p1[c] - 3 * p2[c] + p3[c]) * u3)));
    }
  }
  return out;
}

/* Les demi-cercles d'un FLOT : rayon 1,1 NM, un tous les 3 NM le long de chaque segment, du côté gauche du sens des points ;
   chacun est une suite de points (de derrière, par la gauche, à devant) */
function cfFlotBumps(pts) {
  const out = [];
  for (let i = 0; i + 1 < pts.length; i++) {
    const a = pts[i], b = pts[i + 1];
    const kx = Math.cos((a[0] + b[0]) / 2 * CF_RAD) * 111320, ky = 110540;
    const dx = (b[1] - a[1]) * kx, dy = (b[0] - a[0]) * ky;
    const len = Math.hypot(dx, dy);
    if (!(len > 0)) continue;
    const ux = dx / len, uy = dy / len, nx = -uy, ny = ux;
    const nm = len / NM_M, n = Math.floor(nm / 3);
    if (n < 1) continue;
    const first = (nm - 3 * (n - 1)) / 2, r = 1.1 * NM_M;
    for (let j = 0; j < n; j++) {
      const c = (first + 3 * j) * NM_M, cx = ux * c, cy = uy * c, arc = [];
      for (let s = 0; s <= 12; s++) {
        const th = Math.PI - Math.PI * s / 12;
        arc.push([a[0] + (cy + r * (Math.cos(th) * uy + Math.sin(th) * ny)) / ky, a[1] + (cx + r * (Math.cos(th) * ux + Math.sin(th) * nx)) / kx]);
      }
      out.push(arc);
    }
  }
  return out;
}

function cfMean(pts) {
  let la = 0, lo = 0;
  pts.forEach(p => { la += p[0]; lo += p[1]; });
  return [la / pts.length, lo / pts.length];
}

/* Le style commun : contour à la couleur, à lineOpacity, d'au moins 1,5 px ; tirets selon dash ; remplissage (cfFill) à 0,4 × fillOpacity */
/* Un calque importé ne se touche qu'en mode Lire et sans Relief actif : avec Relief actif (reliefLive), il se dessine comme dans les autres modes, sans fiche
   ni trait de touche, et le toucher passe à la carte (l'altitude du sol). Ce prédicat ne sert qu'à rendre les calques touchables. */
function cfReading() { return tapMode === 'read' && !reliefLive(); }

function cfPathStyle(it, extra) {
  const o = { pane: 'layers', interactive: cfReading(), color: it.color, opacity: typeof it.lineOpacity === 'number' ? it.lineOpacity : 1, weight: Math.max(1.5, it.lineWidth || 2), fill: false,
    lineJoin: 'round', bubblingMouseEvents: false, className: 'cf-obj cf-' + it.type, cfId: it.id, cfType: it.type, cfName: it.name };
  if (it.dash === 'dot') o.dashArray = '2 6'; else if (it.dash === 'dash') o.dashArray = '8 6';
  return Object.assign(o, extra || {});
}
function cfFill(it) { return { fill: true, fillColor: it.color, fillOpacity: CF_FILL_K * it.fillOpacity }; }

function cfTagEl(layer, it) {
  const el = layer.getElement && layer.getElement();
  if (!el) return;
  el.setAttribute('data-cf-id', it.id);
  el.setAttribute('data-cf-type', it.type);
  el.setAttribute('data-cf-name', it.name);
}

function cfBindPopup(layer, it, marker) {
  if (!(marker ? tapMode === 'read' : cfReading())) return;       /* un point se lit en mode Lire, avec ou sans Relief ; un tracé, sans Relief seulement */
  const bg = cfBgDraw;       /* l'objet est-il d'un calque Battleground : fixé par drawLayers pendant le dessin de l'objet */
  layer.bindPopup(() => cfFiche(it, bg), { className: 'cf-popup', maxWidth: 280, minWidth: 150, autoPanPadding: [16, 16] });
  /* la fiche se recadre sous les boutons de mode (en haut de la carte) : la marge du haut et la hauteur permise se lisent à l'ouverture, la carte pouvant changer de taille */
  const po = layer.getPopup().options;
  Object.defineProperty(po, 'autoPanPaddingTopLeft', { configurable: true, get: () => [16, cfPopupTop()] });
  Object.defineProperty(po, 'maxHeight', { configurable: true, get: () => cfPopupMaxH() });
}

/* la place prise en haut de la carte par les boutons de mode, plus 8 px */
function cfPopupTop() {
  const c = $('tapmode'), m = $('map');
  if (!c || !m || !c.getClientRects().length) return 16;
  return Math.max(16, Math.ceil(c.getBoundingClientRect().bottom - m.getBoundingClientRect().top) + 8);
}

/* la hauteur du contenu d'une fiche, pour qu'elle tienne entre les boutons de mode et le bas de la carte (la pointe, le cadre et les marges : 50 px) ; trop haute, elle défile en elle-même.
   Une carte très basse garde au moins 96 px de contenu. */
function cfPopupMaxH() {
  const m = $('map');
  if (!m) return null;
  return Math.max(96, Math.floor(m.getBoundingClientRect().height - cfPopupTop() - 16 - 50));
}

/* Un objet vectoriel : touchable (fiche) seulement en mode Lire ; sinon il laisse passer le toucher */
function cfAddObj(layer, it) {
  cfBindPopup(layer, it);
  layer.addTo(cfGroup);
  cfTagEl(layer, it);
}

/* Un trait épais et invisible sous un contour mince : le doigt le trouve (un contour sans remplissage ne se touche qu'à sa ligne) */
function cfAddHit(geo, it, circle) {
  if (!cfReading()) return;
  const o = { pane: 'layers', color: '#000000', opacity: 0, weight: 18, fill: false, bubblingMouseEvents: false, className: 'cf-hit', cfHit: true };
  const h = circle ? L.circle(geo.c, Object.assign({ radius: geo.r }, o)) : L.polyline(geo, o);
  cfBindPopup(h, it);
  h.addTo(cfGroup);
}

/* Calque Battleground : l'objet qu'on dessine est-il de ce calque (posé par drawLayers) ; sa couleur est-elle claire (luminance relative WCAG ≥ 0,5) : un liseré sombre la soutient */
let cfBgDraw = false;
function cfLum(hex) {
  const c = [1, 3, 5].map(i => { const v = parseInt(hex.slice(i, i + 2), 16) / 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); });
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
}
function cfHalo(it) { return cfBgDraw && /^#[0-9a-f]{6}$/i.test(it.color) && cfLum(it.color) >= 0.5; }

/* Le liseré : sous un trait clair d'un calque Battleground, le même tracé en sombre, plus épais de 3 px, qui ne se touche pas */
function cfAddHalo(geo, it, circle, closed) {
  if (!cfHalo(it)) return;
  const ps = cfPathStyle(it);
  const o = { pane: 'layers', color: '#1b1b1b', opacity: 0.55, weight: ps.weight + 3, fill: false, lineJoin: 'round', interactive: false, className: 'cf-halo' };
  if (ps.dashArray) o.dashArray = ps.dashArray;       /* un trait en tirets garde ses tirets sous lui */
  const h = circle ? L.circle(geo.c, Object.assign({ radius: geo.r }, o)) : (closed ? L.polygon(geo, o) : L.polyline(geo, o));
  h.addTo(cfGroup);
  const el = h.getElement && h.getElement();
  if (el) el.setAttribute('data-cf-halo', it.id);
}

function cfNameMarker(at, text, color, halo) {
  if (!text) return;
  L.marker(at, { pane: 'layers', interactive: false, keyboard: false, zIndexOffset: 200000,
    icon: L.divIcon({ className: 'cf-name-icon', iconSize: [0, 0], html: '<span class="cf-name' + (halo ? ' cf-name-halo' : '') + '" style="color:' + color + '">' + esc(text) + '</span>' }) }).addTo(cfGroup);
}

/* Les sommets nommés d'une zone (labels) : un rond à chaque sommet, son nom dès le zoom CF_LABELS_ZOOM ; ni l'un ni l'autre ne se touche */
function cfDrawLabels(it) {
  it.points.forEach((p, i) => {
    const nm = it.labels[i];
    if (typeof nm !== 'string' || nm.trim() === '') return;
    L.circleMarker(p, { pane: 'layers', radius: 3.5, weight: 2, color: it.color, fillColor: '#f0e8d6', fillOpacity: 1, interactive: false, className: 'cf-vtx' }).addTo(cfGroup);
    const mk = L.marker(p, { pane: 'layers', interactive: false, keyboard: false, zIndexOffset: 200000, icon: L.divIcon({ className: 'cf-name-icon', iconSize: [0, 0], html: '' }) });
    mk.addTo(cfGroup);
    cfPointMarks.push({ mk: mk, name: nm, zoom: CF_LABELS_ZOOM, cls: 'cf-name', color: it.color, halo: cfHalo(it) });
  });
}

function cfDrawZone(it) {
  const pts = it.points, mid = pts[Math.floor(pts.length / 2)];
  let nameAt = mid;
  if (it.kind === 'corridor') {
    const band = cfBand(pts, it.widthNm);
    cfAddHalo(band, it, false, true);
    const poly = L.polygon(band, cfPathStyle(it, Object.assign({ weight: 1.5 }, cfFill(it))));
    cfAddObj(poly, it);
    L.polyline(pts, { pane: 'layers', color: it.color, opacity: it.lineOpacity, weight: 1.5, dashArray: '6 6', fill: false, interactive: false, className: 'cf-center' }).addTo(cfGroup);
  } else if (it.kind === 'flot') {
    cfAddHit(pts, it, false);
    cfAddHalo(pts, it, false, false);
    cfAddObj(L.polyline(pts, cfPathStyle(it)), it);
    L.polyline(cfFlotBumps(pts), { pane: 'layers', color: it.color, opacity: it.lineOpacity, weight: 2.5, fill: false, interactive: false, className: 'cf-bumps' }).addTo(cfGroup);
  } else {
    let ring = pts, closed = it.closed;
    if (it.kind === 'curve' && pts.length >= 3) { ring = cfSpline(pts); closed = true; }
    nameAt = cfMean(pts);
    if (closed) {
      if (!it.filled) cfAddHit(ring.concat([ring[0]]), it, false);
      cfAddHalo(ring, it, false, true);
      cfAddObj(L.polygon(ring, cfPathStyle(it, it.filled ? cfFill(it) : {})), it);
    } else {
      cfAddHit(ring, it, false);
      cfAddHalo(ring, it, false, false);
      cfAddObj(L.polyline(ring, cfPathStyle(it)), it);
    }
  }
  cfNameMarker(nameAt, it.name, it.color, cfHalo(it));
  if (Array.isArray(it.labels)) cfDrawLabels(it);
}

function cfDrawCircle(it) {
  const c = [it.lat, it.lon], r = it.radiusNm * NM_M;
  if (!it.filled) cfAddHit({ c: c, r: r }, it, true);
  cfAddHalo({ c: c, r: r }, it, true, false);
  cfAddObj(L.circle(c, cfPathStyle(it, Object.assign({ radius: r }, it.filled ? cfFill(it) : {}))), it);
  if (it.showName) cfNameMarker(c, it.name, it.color, cfHalo(it));
}

function cfDrawOrbit(it) {
  const g = cfOrbitGeom(it);
  cfAddHit(g.path, it, false);
  cfAddObj(L.polyline(g.path, cfPathStyle(it, { weight: 2.5, dashArray: '10 6' })), it);
  cfNameMarker(g.nameAt, it.name, it.color);
}

function cfDrawBox(it) {
  const g = cfBoxGeom(it);
  cfAddHit(g.corners.concat([g.corners[0]]), it, false);
  cfAddObj(L.polygon(g.corners, cfPathStyle(it, it.filled ? cfFill(it) : {})), it);
  if (it.showGrid && g.grid.length) {
    L.polyline(g.grid, { pane: 'layers', color: it.color, opacity: 1, weight: 1.2, dashArray: '4 4', fill: false, interactive: false, className: 'cf-grid' }).addTo(cfGroup);
  }
  cfNameMarker(g.nameAt, it.name, it.color);
}

/* Le symbole d'un point : 18 px, à la couleur, sur un fond papier */
function cfSymbolSvg(kind, color) {
  let g, join = 'miter';
  if (kind === 'recon') { g = '<path d="M2.5 9C4.5 5.5 6.6 4.2 9 4.2S13.5 5.5 15.5 9C13.5 12.5 11.4 13.8 9 13.8S4.5 12.5 2.5 9Z"/><circle cx="9" cy="9" r="2.2"/>'; join = 'round'; }      /* un œil */
  else if (kind === 'mission') { g = '<path d="M5 15.5V2.8M5 3.2H14L12 6.2L14 9.2H5"/>'; join = 'round'; }      /* un fanion */
  else if (kind === 'target') g = '<circle cx="9" cy="9" r="6"/><path d="M9 1.5V16.5M1.5 9H16.5"/>';
  else if (kind === 'dmpi') g = '<path d="M4 4L14 14M14 4L4 14"/>';
  else if (kind === 'exit') g = '<path d="M9 3L15.5 14.5H2.5Z"/>';
  else if (kind === 'lz') g = '<circle cx="9" cy="9" r="6.5"/><path d="M6.7 5.8V12.2M11.3 5.8V12.2M6.7 9H11.3"/>';
  else g = '<rect x="4.5" y="4.5" width="9" height="9"/>';
  return '<svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><circle cx="9" cy="9" r="9" fill="rgba(240,232,214,.85)"/>' +
    '<g stroke="' + color + '" stroke-width="2" fill="none" stroke-linejoin="' + join + '">' + g + '</g></svg>';
}

function cfDrawPoint(it) {
  const mk = L.marker([it.lat, it.lon], { pane: 'layers', interactive: true, zIndexOffset: 100000, keyboard: false, title: it.name,
    icon: L.divIcon({ className: 'cf-pt-icon', iconSize: [18, 18], iconAnchor: [9, 9], popupAnchor: [0, -11], html: cfSymbolSvg(it.kind, it.color) }) });
  if (tapMode === 'read') cfBindPopup(mk, it, true);   /* un point garde sa fiche en mode Lire, avec ou sans Relief */
  else mk.on('click', ev => { L.DomEvent.stop(ev); addFromAirfield(it.lat, it.lon, it.name); });   /* une cible agit comme un aérodrome */
  mk.lqObj = { kind: 'cf', ref: it };
  mk.addTo(cfGroup);
  cfTagEl(mk, it);
  cfPointMarks.push({ mk: mk, name: it.name });
}

/* Un symbole : un marqueur dont l'icône est son dessin (symRender : OTAN ou silhouette ; désignation à gauche, formation à droite, échelon au-dessus) ; il agit comme un point */
function symLabelsHtml(l) {
  if (!l) return '';
  return ['e', 'n', 'f'].map(k => (l[k] ? '<span class="sil-t sil-' + k + '">' + esc(l[k]) + '</span>' : '')).join('');
}
function cfDrawSymbol(it) {
  const r = symRender(it, symPx(it.size));
  if (!r) return;
  const mk = L.marker([it.lat, it.lon], { pane: 'layers', interactive: true, zIndexOffset: 100000, keyboard: false, title: it.name,
    icon: L.divIcon({ className: r.labels ? 'ms-ic sil-ic' : 'ms-ic', iconSize: [r.w, r.h], iconAnchor: [r.ax, r.ay], popupAnchor: [0, -Math.round(r.ay)], html: r.svg + symLabelsHtml(r.labels) }) });
  if (tapMode === 'read') cfBindPopup(mk, it, true);   /* un point garde sa fiche en mode Lire, avec ou sans Relief */
  else mk.on('click', ev => { L.DomEvent.stop(ev); addFromAirfield(it.lat, it.lon, hasText(it.name) ? it.name : symLabel(it.sidc)); });   /* comme un aérodrome */
  mk.lqObj = { kind: 'cf', ref: it };
  mk.addTo(cfGroup);
  cfTagEl(mk, it);
}

/* Un cadre de texte centré sur son point : il ne s'ouvre pas et laisse passer le toucher */
function cfDrawText(it) {
  const fs = Math.max(6, Math.round(it.size / 4));
  const lines = it.text.split(/\r\n|\r|\n/).map(s => s.trim()).join('\n');
  const style = 'background:' + (it.filled ? it.bg : 'transparent') + ';color:' + it.fg + ';border:' + (it.border ? '2px solid ' + it.fg : '0 none') +
    ';font-weight:' + (it.bold ? 700 : 500) + ';font-size:' + fs + 'px';
  const mk = L.marker([it.lat, it.lon], { pane: 'layers', interactive: false, zIndexOffset: 100000, keyboard: false,
    icon: L.divIcon({ className: 'cf-tx-icon', iconSize: [0, 0], html: '<div class="cf-tx" style="' + style + '">' + esc(lines) + '</div>' }) });
  mk.addTo(cfGroup);
  cfTagEl(mk, it);
}

function cfDrawItem(it) {
  if (it.type === 'zone') cfDrawZone(it);
  else if (it.type === 'circle') cfDrawCircle(it);
  else if (it.type === 'orbit') cfDrawOrbit(it);
  else if (it.type === 'box') cfDrawBox(it);
  else if (it.type === 'point') cfDrawPoint(it);
  else if (it.type === 'text') cfDrawText(it);
  else if (it.type === 'symbol') cfDrawSymbol(it);
}

/* Le nom d'un point : dans le DOM du symbole à partir du zoom 11, absent en dessous */
function cfSyncPointNames() {
  if (!map) return;
  const z = map.getZoom();
  cfPointMarks.forEach(m => {
    const el = m.mk.getElement && m.mk.getElement();
    if (!el) return;
    const cls = m.cls || 'cf-pt-nm', on = z >= (m.zoom || CF_NAMES_ZOOM);       /* le nom d'un point : zoom 11 ; celui d'un sommet nommé (cls « cf-name ») : zoom 9 */
    const has = el.querySelector('.' + cls);
    if (on && m.name && !has) {
      const s = document.createElement('span');
      s.className = cls + (m.halo ? ' cf-name-halo' : '');
      if (m.color) s.style.color = m.color;
      s.textContent = m.name;
      el.appendChild(s);
    } else if ((!on || !m.name) && has) has.remove();
  });
}

/* Le menu « Affichage » : un symbole OTAN (quel que soit son calque), un objet d'un calque dessiné, un objet d'un calque importé ; un objet masqué n'est pas dessiné :
   ni vu, ni touchable, sans rien changer à la visibilité du calque */
function cfItemShown(l, it) {
  if (it.type === 'symbol') return DISP.sym;
  return l.source.kind === 'drawn' ? DISP.draw : DISP.cf;
}

/* Les calques visibles, dans l'ordre de la section (le premier dessous) */
function drawLayers() {
  spStale();
  if (!cfGroup) return;
  cfGroup.clearLayers();
  cfPointMarks = [];
  CF_LAYERS.forEach(l => { if (l.visible) { cfBgDraw = cfIsBg(l); l.items.forEach(it => { if (cfItemShown(l, it)) cfDrawItem(it); }); } });
  cfBgDraw = false;
  cfSyncPointNames();
  thrSync();       /* les menaces suivent les symboles (système, position, calque, affichage) */
}

/* La fiche d'un objet (popup) : son nom, puis ce que dit son type ; un point offre « → Point de référence » */
function cfFmtNm(v) { return decimal(Number.isInteger(v) ? String(v) : (Math.round(v * 10) / 10).toFixed(1)); }

/* L'altitude d'un cercle ne s'affiche pas quand elle est vide ou vaut le nombre 0 (« 0 », « 0.0 »), espaces mis de côté */
function cfAltShown(v) {
  const s = String(v == null ? '' : v).replace(/\s+/g, '');
  if (s === '') return false;
  return !(/^[+-]?(\d+([.,]\d*)?|[.,]\d+)$/.test(s) && Number(s.replace(',', '.')) === 0);
}

/* L'heure d'un calque Battleground (ligne du calque, fiche) : HH:MM en heure locale du navigateur, 24 h, précédée de la date courte quand ce n'est pas aujourd'hui
   (« 12 déc. 20:30 » / « 12 Dec 20:30 ») ; '' si le texte ne se lit pas comme une date */
function bgHour(v) {
  const ms = typeof v === 'string' ? Date.parse(v) : NaN;
  if (!isFinite(ms)) return '';
  const d = new Date(ms), n = new Date(), p2 = x => (x < 10 ? '0' : '') + x;
  const hm = p2(d.getHours()) + ':' + p2(d.getMinutes());
  if (d.getFullYear() === n.getFullYear() && d.getMonth() === n.getMonth() && d.getDate() === n.getDate()) return hm;
  return d.toLocaleDateString(CURRENT_LANG === 'fr' ? 'fr-FR' : 'en-GB', { day: 'numeric', month: 'short' }) + ' ' + hm;
}

/* La ligne de type d'une zone d'un calque Battleground, quand elle est ouverte : une route (sommets nommés), une frontière (tirets), une ligne */
function bgZoneKind(it) {
  if (Array.isArray(it.labels) && it.labels.length) return t('bg.k.route', { n: it.points.length });
  return t(it.dash === 'dash' ? 'bg.k.border' : 'bg.k.line');
}

/* ---- Les images d'un objet d'un calque Battleground : la vignette de la fiche et la vue en grand. Une image se lit à l'adresse de la Ready Room (même origine que la page, même cookie) ; sinon, ou si elle ne se lit pas, une case « image indisponible ». ---- */
const CF_IMG_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4.5" width="18" height="15"/><path d="M3 16l5-5 4 4 3-3 6 6"/><circle cx="8.5" cy="9" r="1.4"/><path d="M3 21L21 3" stroke-width="2.2"/></svg>';

/* les images qui s'affichent : celles dont le chemin est valide */
function cfImgList(it) { return Array.isArray(it.images) ? it.images.filter(x => x && typeof x.url === 'string' && x.url !== '') : []; }

function cfImgOff() {
  const e = document.createElement('div');
  e.className = 'cf-img-off';
  e.setAttribute('role', 'img');
  e.setAttribute('aria-label', t('bg.img.none'));
  e.innerHTML = CF_IMG_ICON;
  const s = document.createElement('span'); s.textContent = t('bg.img.none'); e.appendChild(s);
  return e;
}

/* Une image à son adresse ; cb : appelée si elle ne se lit pas (404, réseau, fichier illisible) */
function cfImgEl(url, alt, cls, off) {
  const im = document.createElement('img');
  im.className = cls || '';
  im.alt = alt;
  im.decoding = 'async';
  im.draggable = false;
  im.referrerPolicy = 'no-referrer';
  im.addEventListener('error', () => off(im), { once: true });
  im.src = url;
  return im;
}

/* La vignette (première image) : un bouton de hauteur fixe ; « 1 / N » s'il y a plusieurs images ; un toucher ouvre la vue en grand */
function cfFicheImages(d, it) {
  const list = cfImgList(it);
  if (!list.length) return;
  const b = document.createElement('button');
  b.type = 'button';
  b.className = 'cf-f-img';
  b.setAttribute('aria-label', t('bg.img.open', { n: 1, total: list.length }));
  const off = im => { im.replaceWith(cfImgOff()); if (list.length === 1) { b.disabled = true; b.removeAttribute('aria-label'); } };
  b.appendChild(cfImgEl(list[0].url, t('bg.img.alt', { n: 1, total: list.length }), '', off));
  if (list.length > 1) { const n = document.createElement('span'); n.className = 'cf-f-img-n'; n.textContent = '1 / ' + list.length; b.appendChild(n); }
  b.addEventListener('click', ev => { L.DomEvent.stop(ev); cfView(it, 0, b); });
  d.appendChild(b);
}

const CFV = { el: null, list: [], i: 0, name: '', opener: null, z: 1, tx: 0, ty: 0, ptr: new Map(), g: null, tap: null, type: '' };

/* ---- Le zoom de la vue en grand. z : le niveau (1 = ajusté, jamais moins ; au plus ×4, ou la taille réelle si elle est plus grande) ; tx, ty : le décalage de l'image (px, depuis le centre du cadre).
   Un seul état, une seule fonction qui l'applique (cfZApply : bornes, transform, repère, bouton) : le doigt, la souris, la molette et le clavier ne font que le changer. ---- */
function cfZImg() { return CFV.el ? CFV.el.querySelector('.cf-view-img') : null; }
function cfZMax(im) { return Math.max(4, im.naturalWidth / (im.offsetWidth || 1)); }
/* le repère : « ×2 », « ×1,5 » (une décimale au plus) */
function cfZLabel(z) { return '×' + decimal(String(Math.round(z * 10) / 10)); }
function cfZApply(anim) {
  const m = CFV.el, im = cfZImg(), st = m.querySelector('.cf-view-stage'), a = document.activeElement;       /* le focus lu d'abord : un bouton caché le perd dès la mise en page suivante */
  if (!im || !im.naturalWidth) { CFV.z = 1; CFV.tx = CFV.ty = 0; } else {
    CFV.z = Math.min(cfZMax(im), Math.max(1, CFV.z));
    if (CFV.z < 1.001) CFV.z = 1;
    const mx = Math.max(0, (im.offsetWidth * CFV.z - st.clientWidth) / 2), my = Math.max(0, (im.offsetHeight * CFV.z - st.clientHeight) / 2);
    CFV.tx = CFV.z === 1 ? 0 : Math.max(-mx, Math.min(mx, CFV.tx));
    CFV.ty = CFV.z === 1 ? 0 : Math.max(-my, Math.min(my, CFV.ty));
  }
  if (im) {
    im.style.transition = anim && !(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches) ? 'transform .15s ease-out' : 'none';
    im.style.transform = CFV.z > 1 ? 'translate(' + CFV.tx.toFixed(2) + 'px,' + CFV.ty.toFixed(2) + 'px) scale(' + CFV.z.toFixed(4) + ')' : '';
  }
  const on = CFV.z > 1, zl = m.querySelector('.cf-view-z'), fit = m.querySelector('.cf-view-fit'), zo = m.querySelector('.cf-view-zout'), zi = m.querySelector('.cf-view-zin');
  const ok = !!im && im.naturalWidth > 0;                                               /* une image lue : sinon (en cours, ou la case « indisponible ») ni − ni + */
  st.classList.toggle('cf-z', on);
  m.classList.toggle('cf-zoomed', on);
  zl.hidden = !on; fit.hidden = !on; zo.hidden = !ok; zi.hidden = !ok;
  zo.disabled = !on;                                                                    /* − grisé à l'ajusté, + grisé à la borne */
  zi.disabled = !ok || CFV.z >= cfZMax(im) - 0.001;
  if (on) zl.textContent = cfZLabel(CFV.z);
  if (m.contains(a) && (a.hidden || a.disabled)) {                                      /* le bouton qui avait le focus vient de partir ou de se griser : le focus ne se perd pas */
    const alt = a === zi && !zo.disabled && !zo.hidden ? zo : (a === zo && !zi.disabled && !zi.hidden ? zi : m.querySelector('.ui-close'));
    alt.focus({ preventScroll: true });
  }
}
/* le point (cx, cy) (px, depuis le centre du cadre) reste sous le doigt ou le curseur */
function cfZTo(z2, cx, cy, anim) {
  const im = cfZImg();
  if (!im || !im.naturalWidth) return;
  z2 = Math.min(cfZMax(im), Math.max(1, z2));
  const k = z2 / CFV.z;
  CFV.tx = cx - (cx - CFV.tx) * k;
  CFV.ty = cy - (cy - CFV.ty) * k;
  CFV.z = z2;
  cfZApply(anim);
}
/* + et - : le palier suivant ou précédent (×1,5 ×2 ×3 ×4 ×6 ×8…), au centre du cadre ; le dernier palier est la borne (taille réelle comprise) */
const CF_ZSTEPS = [1, 1.5, 2, 3, 4, 6, 8, 12, 16, 24, 32];
function cfZStep(dir) {
  const im = cfZImg();
  if (!im || !im.naturalWidth) return;
  const mx = cfZMax(im);
  let z2;
  if (dir > 0) z2 = CF_ZSTEPS.find(v => v > CFV.z * 1.01 && v <= mx) || mx;
  else z2 = CF_ZSTEPS.slice().reverse().find(v => v < CFV.z / 1.01) || 1;
  cfZTo(z2, 0, 0, true);
}
function cfZFit() { CFV.z = 1; CFV.tx = CFV.ty = 0; if (CFV.el) cfZApply(true); }
/* un double toucher / double clic : ×2 à l'endroit touché, ou retour à l'ajusté */
function cfZToggle(ev) {
  if (CFV.z > 1) { cfZFit(); return; }
  const r = CFV.el.querySelector('.cf-view-stage').getBoundingClientRect();
  cfZTo(2, ev.clientX - (r.left + r.width / 2), ev.clientY - (r.top + r.height / 2), true);
}
function cfZCentre(ev) {
  const r = CFV.el.querySelector('.cf-view-stage').getBoundingClientRect();
  return [ev.clientX - (r.left + r.width / 2), ev.clientY - (r.top + r.height / 2)];
}

function cfViewEl() {
  if (CFV.el) return CFV.el;
  const mk = (tag, cls) => { const e = document.createElement(tag); e.className = cls; return e; };
  const m = mk('div', 'ui-modal cf-view');
  m.hidden = true;
  m.setAttribute('role', 'dialog'); m.setAttribute('aria-modal', 'true');
  const bd = mk('div', 'ui-backdrop');
  const x = mk('button', 'ui-close'); x.type = 'button'; x.textContent = '×';
  const tt = mk('div', 'cf-view-t');
  const st = mk('div', 'cf-view-stage');
  const pv = mk('button', 'cf-view-nav cf-view-prev'); pv.type = 'button'; pv.textContent = '‹';
  const nx = mk('button', 'cf-view-nav cf-view-next'); nx.type = 'button'; nx.textContent = '›';
  const n = mk('div', 'cf-view-n'); n.setAttribute('aria-live', 'polite');
  const zl = mk('div', 'cf-view-z'); zl.hidden = true;
  const fit = mk('button', 'cf-view-fit'); fit.type = 'button'; fit.hidden = true;
  const zo = mk('button', 'cf-view-zb cf-view-zout'); zo.type = 'button'; zo.textContent = '−'; zo.hidden = true;
  const zi = mk('button', 'cf-view-zb cf-view-zin'); zi.type = 'button'; zi.textContent = '+'; zi.hidden = true;
  [bd, st, tt, pv, nx, n, zo, zi, zl, fit, x].forEach(e => m.appendChild(e));
  (document.body || document.documentElement).appendChild(m);
  bd.addEventListener('click', cfViewClose);
  x.addEventListener('click', cfViewClose);
  pv.addEventListener('click', () => cfViewGo(-1));
  nx.addEventListener('click', () => cfViewGo(1));
  fit.addEventListener('click', cfZFit);
  zo.addEventListener('click', () => cfZStep(-1));
  zi.addEventListener('click', () => cfZStep(1));
  /* le doigt et la souris (Pointer Events). Un doigt : à l'ajusté un glissé horizontal change d'image, agrandie il déplace l'image ; deux doigts : pincer, centré entre eux ; double toucher : ×2 ou l'ajusté.
     La souris : glisser déplace l'image agrandie (à l'ajusté elle ne change pas d'image : il y a les flèches), double clic comme le double toucher. */
  const pos = id => CFV.ptr.get(id);
  st.addEventListener('pointerdown', ev => {
    if (ev.pointerType === 'mouse' && ev.button !== 0) return;
    CFV.type = ev.pointerType;
    try { st.setPointerCapture(ev.pointerId); } catch (e) { /* ignore */ }
    CFV.ptr.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
    const g = CFV.g;
    if (CFV.ptr.size === 1) CFV.g = { mode: 'one', x0: ev.clientX, y0: ev.clientY, t0: Date.now(), moved: 0, multi: false };
    else if (CFV.ptr.size === 2 && cfZImg()) {
      const [a, b] = Array.from(CFV.ptr.values()), c = cfZCentre({ clientX: (a.x + b.x) / 2, clientY: (a.y + b.y) / 2 });
      CFV.g = { mode: 'pinch', multi: true, d0: Math.max(1, Math.hypot(a.x - b.x, a.y - b.y)), z0: CFV.z, ux: (c[0] - CFV.tx) / CFV.z, uy: (c[1] - CFV.ty) / CFV.z };
    } else if (g) g.multi = true;
    if (CFV.g && CFV.g.mode === 'one' && CFV.z > 1 && ev.pointerType === 'mouse') st.classList.add('cf-drag');
  });
  st.addEventListener('pointermove', ev => {
    const p = pos(ev.pointerId), g = CFV.g;
    if (!p || !g) return;
    const dx = ev.clientX - p.x, dy = ev.clientY - p.y;
    p.x = ev.clientX; p.y = ev.clientY;
    if (g.mode === 'pinch' && CFV.ptr.size === 2) {
      const [a, b] = Array.from(CFV.ptr.values()), c = cfZCentre({ clientX: (a.x + b.x) / 2, clientY: (a.y + b.y) / 2 });
      const im = cfZImg(), z = Math.min(cfZMax(im), Math.max(1, g.z0 * Math.hypot(a.x - b.x, a.y - b.y) / g.d0));
      CFV.z = z; CFV.tx = c[0] - g.ux * z; CFV.ty = c[1] - g.uy * z;
      cfZApply(false);
    } else if (g.mode === 'one') {
      g.moved = Math.max(g.moved, Math.hypot(ev.clientX - g.x0, ev.clientY - g.y0));
      if (CFV.z > 1) { CFV.tx += dx; CFV.ty += dy; cfZApply(false); }
    }
  });
  const fin = (ev, cancel) => {
    const g = CFV.g;
    if (!CFV.ptr.has(ev.pointerId)) return;
    CFV.ptr.delete(ev.pointerId);
    st.classList.remove('cf-drag');
    if (!g) return;
    if (g.mode === 'pinch') {                                    /* un doigt levé : celui qui reste déplace l'image, sans changer d'image ni compter pour un toucher */
      if (CFV.ptr.size === 1) CFV.g = { mode: 'one', x0: 0, y0: 0, t0: 0, moved: 1e3, multi: true };
      else CFV.g = null;
      if (CFV.z < 1.05) cfZFit();
      return;
    }
    if (CFV.ptr.size) return;
    CFV.g = null;
    if (cancel || g.multi) return;
    const dx = ev.clientX - g.x0, dy = ev.clientY - g.y0;
    if (CFV.z === 1 && ev.pointerType !== 'mouse' && Math.abs(dx) > 40 && Math.abs(dx) > 1.5 * Math.abs(dy)) { CFV.tap = null; cfViewGo(dx < 0 ? 1 : -1); return; }
    if (ev.pointerType === 'touch' && g.moved < 12 && Date.now() - g.t0 < 400) {       /* un toucher : le second, tout près et tout de suite, est un double toucher */
      const now = Date.now(), t = CFV.tap;
      if (t && now - t.t < 320 && Math.hypot(ev.clientX - t.x, ev.clientY - t.y) < 40) { CFV.tap = null; cfZToggle(ev); } else CFV.tap = { t: now, x: ev.clientX, y: ev.clientY };
    }
  };
  st.addEventListener('pointerup', ev => fin(ev, false));
  st.addEventListener('pointercancel', ev => fin(ev, true));
  st.addEventListener('dblclick', ev => { if (CFV.type !== 'touch') { ev.preventDefault(); cfZToggle(ev); } });
  /* la molette : centrée sur le curseur (le pincement du pavé tactile arrive ici avec Ctrl) */
  st.addEventListener('wheel', ev => {
    if (!cfZImg()) return;
    ev.preventDefault();
    const dy = ev.deltaY * (ev.deltaMode === 1 ? 16 : (ev.deltaMode === 2 ? 400 : 1)), c = cfZCentre(ev);
    cfZTo(CFV.z * Math.exp(-dy * (ev.ctrlKey ? 0.01 : 0.002)), c[0], c[1], false);
  }, { passive: false });
  /* Safari (iPad, iPhone) : pas de zoom de la page par-dessus le nôtre */
  ['gesturestart', 'gesturechange'].forEach(k => st.addEventListener(k, ev => ev.preventDefault()));
  window.addEventListener('resize', () => { if (!m.hidden) cfZApply(false); });
  /* au clavier : les flèches changent d'image ; + et - zooment, 0 remet l'ajusté (Échap et Tab sont ceux de la fenêtre de suite) */
  window.addEventListener('keydown', ev => {
    if (m.hidden || ev.defaultPrevented || ev.ctrlKey || ev.metaKey || ev.altKey) return;
    const k = ev.key === 'ArrowLeft' ? -1 : (ev.key === 'ArrowRight' ? 1 : 0);
    if (ev.shiftKey && (k || ev.key === 'ArrowUp' || ev.key === 'ArrowDown')) {          /* Maj + flèches : l'image agrandie se parcourt (10 % du cadre par pas, comme le défilement : → montre la suite à droite) */
      ev.preventDefault();
      if (CFV.z > 1) {
        const st = m.querySelector('.cf-view-stage');
        CFV.tx -= k * st.clientWidth * 0.1; CFV.ty -= (ev.key === 'ArrowDown' ? 1 : (ev.key === 'ArrowUp' ? -1 : 0)) * st.clientHeight * 0.1;
        cfZApply(true);
      }
      return;
    }
    if (k) { ev.preventDefault(); cfViewGo(k); return; }
    if (!cfZImg()) return;
    if (ev.key === '+' || ev.key === '=') { ev.preventDefault(); cfZStep(1); }
    else if (ev.key === '-' || ev.key === '_') { ev.preventDefault(); cfZStep(-1); }
    else if (ev.key === '0') { ev.preventDefault(); cfZFit(); }
  });
  CFV.el = m;
  return m;
}

function cfViewShow() {
  const m = cfViewEl(), n = CFV.list.length, im = CFV.list[CFV.i];
  const st = m.querySelector('.cf-view-stage');
  st.textContent = '';
  const el = cfImgEl(im.url, t('bg.img.alt', { n: CFV.i + 1, total: n }) + (CFV.name ? ' · ' + CFV.name : ''), 'cf-view-img', e => { e.replaceWith(cfImgOff()); cfZApply(false); });
  el.addEventListener('load', () => cfZApply(false));
  st.appendChild(el);
  m.querySelector('.cf-view-t').textContent = CFV.name;
  m.querySelector('.cf-view-n').textContent = n > 1 ? (CFV.i + 1) + ' / ' + n : '';
  m.setAttribute('aria-label', (CFV.name ? CFV.name + ' · ' : '') + t('bg.img.alt', { n: CFV.i + 1, total: n }));
  m.querySelectorAll('.cf-view-nav').forEach(b => { b.hidden = n < 2; });
  m.querySelector('.cf-view-prev').setAttribute('aria-label', t('bg.img.prev'));
  m.querySelector('.cf-view-next').setAttribute('aria-label', t('bg.img.next'));
  m.querySelector('.ui-close').setAttribute('aria-label', t('ui.close'));
  const fit = m.querySelector('.cf-view-fit');
  fit.textContent = t('bg.img.fit'); fit.setAttribute('aria-label', t('bg.img.fit'));
  [['.cf-view-zout', 'bg.img.zout'], ['.cf-view-zin', 'bg.img.zin']].forEach(([q, k]) => { const b = m.querySelector(q); b.setAttribute('aria-label', t(k)); b.title = t(k); });
  CFV.z = 1; CFV.tx = CFV.ty = 0; CFV.ptr.clear(); CFV.g = null; CFV.tap = null;       /* changer d'image, ouvrir, fermer : retour à l'ajusté */
  cfZApply(false);
}

function cfViewGo(k) {
  const n = CFV.list.length;
  if (!CFV.el || CFV.el.hidden || n < 2) return;
  CFV.i = (CFV.i + k + n) % n;
  cfViewShow();
}

function cfView(it, i, opener) {
  CFV.list = cfImgList(it);
  if (!CFV.list.length) return;
  CFV.i = Math.max(0, Math.min(i, CFV.list.length - 1));
  CFV.name = it.name || '';
  CFV.opener = opener || null;
  const m = cfViewEl();
  cfViewShow();
  m.hidden = false;
  m.querySelector('.ui-close').focus({ preventScroll: true });
}

function cfViewClose() {
  const m = CFV.el;
  if (!m || m.hidden) return;
  m.hidden = true;
  m.querySelector('.cf-view-stage').textContent = '';          /* l'image part : plus aucun chargement */
  CFV.z = 1; CFV.tx = CFV.ty = 0; CFV.ptr.clear(); CFV.g = null; CFV.tap = null;
  cfZApply(false);
  const o = CFV.opener; CFV.opener = null;
  if (o && o.isConnected && !o.disabled) { try { o.focus({ preventScroll: true }); } catch (e) { /* ignore */ } }
}

/* La fiche d'un objet ; bg : l'objet est d'un calque Battleground. Tout texte du calque par textContent, jamais par innerHTML. */
function cfFiche(it, bg) {
  const d = document.createElement('div');
  d.className = 'cf-fiche' + (bg && cfImgList(it).length ? ' cf-has-img' : '');
  const line = (cls, txt) => { const e = document.createElement('div'); e.className = cls; e.textContent = txt; d.appendChild(e); return e; };
  const alts = [it.minAlt, it.maxAlt].filter(Boolean).join(' – ');
  if (it.name) line('cf-f-nm', it.name);
  if (it.type === 'circle') {
    line('cf-f-l', t('cf.nm', { w: decimal((Math.round(it.radiusNm * 10) / 10).toFixed(1)) }));
    if (cfAltShown(it.maxAlt)) line('cf-f-l', it.maxAlt);
  } else if (it.type === 'zone') {
    line('cf-f-l', bg && it.kind === 'lines' && !it.closed ? bgZoneKind(it) : t('cf.k.' + it.kind));
    if (it.kind === 'corridor') line('cf-f-l', t('cf.nm', { w: cfFmtNm(it.widthNm) }));
  } else if (it.type === 'orbit') {
    if (it.kind) line('cf-f-l', it.kind);
    if (alts) line('cf-f-l', alts);
    if (it.frq) line('cf-f-l', t('cf.mhz', { f: it.frq }));
  } else if (it.type === 'box') {
    if (it.kind) line('cf-f-l', it.kind);
    if (alts) line('cf-f-l', alts);
  } else if (it.type === 'point' || it.type === 'symbol') {
    if (it.type === 'symbol') {
      const camp = symFind(SYM.camps, it.sidc[1]), ech = symIsUnit(it.sidc) ? symFind(SYM.echelons, it.sidc[11]) : null;
      line('cf-f-l', [symLabel(it.sidc), ech ? ech['nom_' + CURRENT_LANG] : '', camp ? camp[CURRENT_LANG] : ''].filter(Boolean).join(' · '));
      if (hasText(it.formation)) line('cf-f-l', t('cf.formation', { f: it.formation }));
      if (it.type === 'symbol' && typeof it.threat === 'string' && THR_BY_ID[it.threat]) line('cf-f-l', t('cf.threat', { n: thrSysName(THR_BY_ID[it.threat]) }));
    } else line('cf-f-l', t('cf.p.' + it.kind));
    line('cf-f-mgrs', toMGRS(it.lat, it.lon));
  }
  if (bg) cfFicheImages(d, it);       /* la première image en vignette, avant la note */
  /* la note (une ligne par saut de ligne), les tâches, les liens, l'auteur : des champs facultatifs de l'objet, avant le bouton */
  if (typeof it.note === 'string' && it.note.trim() !== '') {
    const n = line('cf-f-note', '');
    it.note.split(/\r\n|\r|\n/).forEach(x => { if (x.trim() !== '') { const e = document.createElement('div'); e.textContent = x; n.appendChild(e); } });
  }
  if (Array.isArray(it.tasks) && it.tasks.length) {
    const box = line('cf-f-tasks', '');
    const h = document.createElement('div'); h.className = 'cf-f-th'; h.textContent = t('bg.tasks'); box.appendChild(h);
    it.tasks.forEach(k => {
      const r = document.createElement('div'); r.className = 'cf-f-task';
      const b = document.createElement('b'); b.textContent = k.title; r.appendChild(b);
      const st = k.status === 'Open' ? t('bg.st.open') : (k.status === 'Closed' ? t('bg.st.closed') : k.status);
      const sp = document.createElement('span');
      sp.textContent = t(cfOne(k.slots) ? 'bg.slots.1' : 'bg.slots.n', { n: k.slots }) + (st ? ' · ' + st : '');
      r.appendChild(sp);
      if (k.note) { const nt = document.createElement('i'); nt.textContent = k.note; r.appendChild(nt); }
      box.appendChild(r);
    });
  }
  if (Array.isArray(it.links) && it.links.length) {
    const box = line('cf-f-links', '');
    it.links.forEach((u, i) => {
      const a = document.createElement('a');
      a.href = u;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      a.textContent = t('bg.photo', { n: i + 1 });
      box.appendChild(a);
    });
  }
  if (typeof it.author === 'string' && it.author !== '') {
    const e = line('cf-f-by', t('bg.by') + ' ');
    const b = document.createElement('b'); b.textContent = it.author; e.appendChild(b);
    const h = bgHour(it.time);
    if (h) e.appendChild(document.createTextNode(' · ' + h));
  }
  if (it.type === 'point' || it.type === 'symbol') {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'rt-btn go';
    b.textContent = t('cf.toRef');
    b.addEventListener('click', ev => {
      L.DomEvent.stop(ev);
      const p = addRef(it.lat, it.lon, it.name);       /* le chemin d'aujourd'hui : le refus au-delà de 12 est le sien */
      map.closePopup();
      if (p) showToast(t('toast.refAdded', { name: p.name }));
    });
    d.appendChild(b);
  }
  return d;
}

/* ============= DESSIN : LE QUATRIÈME MODE DU CONTRÔLE (lot rp-v1.6.0) ============= */
/* Un toucher pose, une poignée ajuste. Le mode édite les calques de source.kind « drawn » : les mêmes objets que le modèle dcs-layers-v1, aucun champ
   de plus ; seuls les calques s'enregistrent (route_layers_v1), jamais le mode, le calque actif, l'outil, la sélection ni la couleur. */
const DR_ICONS = {
  pen: "<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.2\" stroke-linejoin=\"round\"><path d=\"M4 20l1.2-4.6L16.5 4.1a2 2 0 0 1 2.8 0l.6.6a2 2 0 0 1 0 2.8L8.6 18.8z\"/><path d=\"M14.5 6l3.5 3.5\"/></svg>",
  select: "<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linejoin=\"round\"><path d=\"M6 3l12 9-5.2 1.1L15.6 20l-2.6 1.1-2.8-6.9L6 18z\"/></svg>",
  circle: "<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\"><circle cx=\"12\" cy=\"12\" r=\"8.5\"/><circle cx=\"12\" cy=\"12\" r=\"1.6\" fill=\"currentColor\"/><path d=\"M12 12h8.5\" stroke-dasharray=\"2 2\"/></svg>",
  zone: "<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linejoin=\"round\"><path d=\"M4 8l8-5 8 6-3 11H7z\" fill=\"currentColor\" fill-opacity=\".22\"/><rect x=\"2.5\" y=\"6.5\" width=\"3\" height=\"3\" fill=\"currentColor\"/><rect x=\"18.5\" y=\"7.5\" width=\"3\" height=\"3\" fill=\"currentColor\"/></svg>",
  line: "<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linejoin=\"round\"><path d=\"M3 18l6-9 6 5 6-9\"/><rect x=\"7.5\" y=\"7.5\" width=\"3\" height=\"3\" fill=\"currentColor\"/><rect x=\"13.5\" y=\"12.5\" width=\"3\" height=\"3\" fill=\"currentColor\"/></svg>",
  point: "<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\"><circle cx=\"12\" cy=\"12\" r=\"6\"/><path d=\"M12 2v5M12 17v5M2 12h5M17 12h5\"/></svg>",
  text: "<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.2\"><path d=\"M5 6V4h14v2M12 4v16M9 20h6\"/></svg>",
  props: "<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\"><path d=\"M4 7h10M18 7h2M4 17h4M12 17h8\"/><circle cx=\"16\" cy=\"7\" r=\"2\"/><circle cx=\"10\" cy=\"17\" r=\"2\"/></svg>",
  dup: "<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\"><rect x=\"8\" y=\"8\" width=\"12\" height=\"12\"/><path d=\"M4 16V4h12\"/></svg>",
  del: "<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\"><path d=\"M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v6M14 11v6\"/></svg>",
  ok: "<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.6\"><path d=\"M4 12.5l5 5L20 6.5\"/></svg>",
  move: "<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.2\"><path d=\"M12 2v20M2 12h20M12 2l-3 3M12 2l3 3M12 22l-3-3M12 22l3-3M2 12l3-3M2 12l3 3M22 12l-3-3M22 12l-3 3\"/></svg>",
  lock: "<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\"><rect x=\"5\" y=\"11\" width=\"14\" height=\"10\"/><path d=\"M8 11V7a4 4 0 0 1 8 0v4\"/></svg>",
  vtx: "<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\"><rect x=\"8\" y=\"8\" width=\"8\" height=\"8\"/><path d=\"M3 3l18 18\"/></svg>",
  orbit: "<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\"><path d=\"M7 7h10a5 5 0 0 1 0 10H7A5 5 0 0 1 7 7z\" stroke-dasharray=\"3.2 2.2\"/><path d=\"M15 4.5l2.5 2.5L15 9.5\" stroke-dasharray=\"none\"/></svg>",
  box: "<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\"><rect x=\"3.5\" y=\"4.5\" width=\"17\" height=\"15\"/><path d=\"M9.2 4.5v15M14.8 4.5v15M3.5 9.5h17M3.5 14.5h17\" stroke-width=\"1\" stroke-dasharray=\"2 1.6\"/></svg>",
  symbol: "<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\"><rect x=\"3\" y=\"6\" width=\"18\" height=\"12\"/><path d=\"M3 6l18 12M21 6L3 18\"/></svg>",
  ruler: "<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linejoin=\"round\"><rect x=\"2.5\" y=\"7.5\" width=\"19\" height=\"9\"/><path d=\"M6.5 7.5v4M10.5 7.5v3M14.5 7.5v4M18.5 7.5v3\" stroke-width=\"1.8\"/></svg>",
  libre: "<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.2\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M3 17c2.5-4 4.5-6 6.5-4.5S11 18 14 15s2-8 4.5-9S21 8 21 8\"/></svg>"
};

const DR_COLORS = ['#000000', '#c8102e', '#1f4fa8', '#2e7d32', '#e07b00', '#7b2d8e', '#ffffff'];
const DR_COLOR0 = '#c8102e';   /* la couleur d'un objet neuf, au départ de la session */
const DR_TOOLS = ['select', 'circle', 'zone', 'line', 'point', 'text', 'orbit', 'box', 'symbol'];
const DR_HIT = { circle: 22, path: 22, point: 26, text: 34, symbol: 30 };   /* rayons de toucher, en pixels */
const DR_COPY_PX = 24;         /* une copie : 24 px à droite, 24 px en bas, au zoom courant */
const DR_MOVE_TOL = 4;         /* un glisser de poignée commence au-delà de 4 px */
const DR_MIN_NM = 0.5;         /* la largeur d'une orbite, les dimensions d'une boîte : au moins 0,5 NM */
const DR_ROT_PX = 40;          /* la poignée de rotation d'une boîte : 40 px au-delà du milieu du bord avant */
const DR_GRID_MAX = 10;        /* la grille d'une boîte : de 1 à 10 */
const DR_DASH_SVG = {
  solid: '<svg viewBox="0 0 28 10" aria-hidden="true"><path d="M1 5H27" fill="none" stroke="currentColor" stroke-width="2"/></svg>',
  dash: '<svg viewBox="0 0 28 10" aria-hidden="true"><path d="M1 5H27" fill="none" stroke="currentColor" stroke-width="2" stroke-dasharray="5 4"/></svg>',
  dot: '<svg viewBox="0 0 28 10" aria-hidden="true"><path d="M1 5H27" fill="none" stroke="currentColor" stroke-width="2" stroke-dasharray="1.5 3"/></svg>'
};

/* L'état du dessin : en mémoire seulement (ni le mode, ni le calque actif, ni la sélection, ni l'outil, ni la couleur ne s'enregistrent) */
const DR = {
  layerId: null,        /* le calque actif (où l'on dessine) */
  tool: 'select',       /* select · circle · zone · line · point · text · orbit · box · symbol */
  build: null,          /* une zone, une ligne, une orbite ou une boîte en cours : { kind, pts: [[lat, lon], …] } */
  draft: null,          /* le brouillon des réglages de l'objet à venir : { n, tool, it, vals, flip } (jamais enregistré) */
  lab: null,            /* l'étiquette d'une poignée de boîte en cours de glisser : { at, text } */
  draftN: 0,
  sel: null,            /* l'objet choisi : { lid, id } */
  vtx: -1,              /* le sommet choisi de l'objet choisi */
  sheet: false,         /* la fiche « Réglages » est ouverte */
  menu: false,          /* le menu des calques est ouvert */
  color: DR_COLOR0,     /* la dernière couleur choisie dans une fiche */
  free: false,          /* la main levée de l'outil Ligne : en mémoire seulement (ni enregistrée ni relue), elle garde son dernier état tant que le Route Planner reste ouvert */
  stroke: null,         /* le trait en cours : { id, pts: [[x, y] en coordonnées de calque], poly } */
  hs: [],               /* les poignées : { mk, pos, tap, start, move, end } */
  sym: { side: 'F', style: 'fill', size: 'm', code: 'GPUCI---', ech: '-' },   /* le dernier symbole créé : camp, style, taille, symbole, échelon (en mémoire seulement) */
  symId: null,          /* l'id de ce symbole : ses réglages suivent la fiche tant que c'est lui qu'on règle */
  symCat: null,         /* la catégorie affichée dans la fiche d'un symbole (null : celle du symbole) */
  contour: null, preview: [], rlab: null, raf: 0, sheetKey: ''
};

function drOn() { return tapMode === 'draw'; }
function drDrawn() { return CF_LAYERS.filter(l => l.source.kind === 'drawn'); }
function drLayer() { return CF_LAYERS.find(l => l.id === DR.layerId && l.source.kind === 'drawn') || null; }

/* L'objet choisi : { l, it }, sinon null (le calque retiré, masqué ou devenu de lecture seule le défait) */
function drSel() {
  if (!DR.sel) return null;
  const l = CF_LAYERS.find(x => x.id === DR.sel.lid);
  if (!l || l.source.kind !== 'drawn' || !l.visible) return null;
  const it = l.items.find(x => x.id === DR.sel.id);
  return it ? { l: l, it: it } : null;
}

/* Une zone fermée (ou une courbe) est une surface ; les autres zones sont des lignes */
function drIsArea(it) { return it.type === 'zone' && ((it.kind === 'lines' && it.closed === true) || (it.kind === 'curve' && it.points.length >= 3)); }
function drGenre(it) { return it.type === 'zone' ? (drIsArea(it) ? 'zone' : 'line') : it.type; }
function drKindLabel(k) { return k === 'lz' ? t('dr.p.lz') : (k === 'other' ? t('dr.p.other') : t('cf.p.' + k)); }

/* Le tracé d'un objet à contour : { pts, closed } (zone, orbite, boîte) */
function drPath(it) {
  if (it.type === 'zone') {
    if (it.kind === 'corridor') return { pts: cfBand(it.points, it.widthNm), closed: true };          /* un couloir se choisit dans sa bande */
    if (it.kind === 'curve' && it.points.length >= 3) return { pts: cfSpline(it.points), closed: true };
    return { pts: it.points, closed: it.kind === 'lines' && it.closed === true };
  }
  if (it.type === 'orbit') return { pts: cfOrbitGeom(it).path, closed: true };
  if (it.type === 'box') return { pts: cfBoxGeom(it).corners, closed: true };
  return null;
}

/* ---- Toucher : l'objet du calque actif le plus proche ---- */
function drSegDist(p, a, b) {
  const dx = b.x - a.x, dy = b.y - a.y, l2 = dx * dx + dy * dy;
  let u = l2 ? ((p.x - a.x) * dx + (p.y - a.y) * dy) / l2 : 0;
  u = Math.max(0, Math.min(1, u));
  return Math.hypot(p.x - (a.x + u * dx), p.y - (a.y + u * dy));
}

function drInside(p, q) {
  let on = false;
  for (let i = 0, j = q.length - 1; i < q.length; j = i++) {
    if ((q[i].y > p.y) !== (q[j].y > p.y) && p.x < (q[j].x - q[i].x) * (p.y - q[i].y) / (q[j].y - q[i].y) + q[i].x) on = !on;
  }
  return on;
}

/* La distance (px) de p à l'objet s'il est touché, sinon -1 */
function drHit(it, p) {
  if (it.type === 'circle') {
    const c = map.latLngToContainerPoint([it.lat, it.lon]);
    const r = c.distanceTo(map.latLngToContainerPoint(cfDest([it.lat, it.lon], 90, it.radiusNm)));
    const dc = p.distanceTo(c), d = Math.abs(dc - r);
    return (d <= DR_HIT.circle || (it.filled && dc <= r)) ? d : -1;
  }
  if (it.type === 'point' || it.type === 'text' || it.type === 'symbol') {
    const d = p.distanceTo(map.latLngToContainerPoint([it.lat, it.lon]));
    return d <= DR_HIT[it.type] ? d : -1;
  }
  const g = drPath(it);
  if (!g) return -1;
  const q = g.pts.map(x => map.latLngToContainerPoint(x)), n = q.length;
  let d = Infinity;
  for (let i = 0; i + 1 < n; i++) d = Math.min(d, drSegDist(p, q[i], q[i + 1]));
  if (g.closed && n > 2) d = Math.min(d, drSegDist(p, q[n - 1], q[0]));
  const area = g.closed && (it.type !== 'zone' || it.filled === true || it.kind === 'corridor');
  return (d <= DR_HIT.path || (area && drInside(p, q))) ? d : -1;
}

function drPickAt(p) {
  const l = drLayer();
  let best = null, bd = Infinity;
  if (l && l.visible) l.items.forEach(it => { const d = drHit(it, p); if (d >= 0 && d <= bd) { best = it; bd = d; } });   /* à égalité, le dernier */
  if (best) drSelect(l.id, best.id); else drDeselect();
}

/* ---- Le calque actif ---- */
function drFreeName() {
  const used = {};
  CF_LAYERS.forEach(l => { used[l.name] = true; });
  const base = t('dr.new.layer');
  if (!used[base]) return base;
  let n = 2;
  while (used[t('dr.new.layerN', { n: n })]) n++;
  return t('dr.new.layerN', { n: n });
}

function drMakeLayer(name) {
  const l = { id: cfRandId(), name: name, visible: true, source: { kind: 'drawn', file: '' }, items: [] };
  CF_LAYERS.push(l);
  DR.layerId = l.id;
  showToast(t('dr.t.created', { name: name }));
  return l;
}

/* Le calque où l'on crée : l'actif, sinon un calque « Tracés » neuf ; créer rend le calque visible */
function drEnsureLayer() {
  let l = drLayer();
  if (!l) l = drMakeLayer(drFreeName());
  l.visible = true;
  return l;
}

/* ---- Créer ---- */
function drAdd(it, stay) {
  const l = drEnsureLayer();
  drApplyDraft(it);       /* seuls les réglages changés dans la fiche « à venir » passent à l'objet */
  if (it.type === 'symbol') drSymRemember(it);
  l.items.push(it);
  persistLayers();
  renderLayers();
  drawLayers();
  if (stay) {             /* un trait à main levée : l'outil reste Ligne, rien n'est choisi, le brouillon (et sa fiche, si elle est ouverte) reste pour le trait suivant */
    drClearPreview();
    drBuildHandles();
    drContour();
    drSyncUi();
    return;
  }
  DR.tool = 'select';
  DR.build = null;
  DR.draft = null;        /* la fiche, si elle est ouverte, reste ouverte sur l'objet créé */
  drClearPreview();
  drSelect(l.id, it.id);
}

function drLL(ll) { return [r7(ll.lat), r7(ll.lng)]; }

function drNewCircle(ll) {
  return { id: cfRandId(), type: 'circle', name: '', lat: r7(ll.lat), lon: r7(ll.lng), radiusNm: 5, filled: false, color: DR.color, lineOpacity: 1, fillOpacity: 0.5,
    lineWidth: 2, dash: 'solid', maxAlt: '', showName: true };
}

function drNewPoint(ll) {
  const l = drLayer();
  const n = (l ? l.items.filter(i => i.type === 'point').length : 0) + 1;
  return { id: cfRandId(), type: 'point', name: t('dr.new.pt', { n: n }), lat: r7(ll.lat), lon: r7(ll.lng), kind: 'target', note: '', color: DR.color };
}

/* Un symbole neuf : les réglages du dernier symbole créé (au départ : Ami, Rempli, M, Infanterie, sans échelon) ; désignation et formation vides */
function drNewSymbol(ll) {
  const m = DR.sym;
  return { id: cfRandId(), type: 'symbol', name: '', lat: r7(ll.lat), lon: r7(ll.lng), sidc: symSidc(m.side, m.code, m.ech), style: m.style, size: m.size, formation: '' };
}

function drSymRemember(it) {
  DR.sym = { side: it.sidc[1], style: it.style, size: it.size, code: symCode(it.sidc), ech: symIsUnit(it.sidc) ? it.sidc[11] : '-' };
  DR.symId = it.id;
}

function drNewText(ll) {
  return { id: cfRandId(), type: 'text', name: '', lat: r7(ll.lat), lon: r7(ll.lng), text: t('dr.new.text'), bg: '#ffffff', fg: '#000000', size: 48, bold: true, border: true, filled: true };
}

function drNewZone(pts, area) {
  return { id: cfRandId(), type: 'zone', name: '', kind: 'lines', points: pts.map(p => [p[0], p[1]]), closed: area, filled: area, widthNm: 5, color: DR.color,
    lineOpacity: 1, fillOpacity: 0.5, lineWidth: 2, dash: 'solid' };
}

function dr1(v) { return Math.round(v * 10) / 10; }
/* Un cap vrai au dixième, dans [0 ; 360[ */
function drBrg(v) { const n = Math.round(v * 10) % 3600; return (n < 0 ? n + 3600 : n) / 10; }

/* L'orbite : le premier toucher est l'entrée (lat2, lon2), le second la sortie (lat, lon) ; brg = cap vrai de l'entrée vers la sortie */
function drNewOrbit(a, b) {
  const brg = legCalc({ lat: a[0], lon: a[1] }, { lat: b[0], lon: b[1] }).brg;
  return { id: cfRandId(), type: 'orbit', name: '', lat: b[0], lon: b[1], lat2: a[0], lon2: a[1], brg: Math.round(brg * 100) / 100, widthNm: 10, clockwise: true,
    kind: '', minAlt: '', maxAlt: '', frq: '', color: DR.color };
}

/* La boîte : le premier toucher est le début de l'axe (milieu du bord arrière), le second sa fin ; widthNm = lengthNm */
function drNewBox(a, b) {
  const v = legCalc({ lat: a[0], lon: a[1] }, { lat: b[0], lon: b[1] });
  const len = Math.max(DR_MIN_NM, dr1(v.km / NM_KM));
  return { id: cfRandId(), type: 'box', name: '', lat: a[0], lon: a[1], brg: drBrg(v.brg), lengthNm: len, widthNm: len, gridH: 3, gridV: 3, showGrid: true,
    kind: '', minAlt: '', maxAlt: '', color: DR.color, lineWidth: 2, filled: false, fillOpacity: 0.5 };
}

/* Terminer la zone ou la ligne en cours (quiet : sans toast) ; false si elle n'a pas assez de sommets (une orbite ou une boîte ne se termine pas : deux touchers) */
function drFinish(quiet) {
  const b = DR.build;
  if (!b || b.kind === 'orbit' || b.kind === 'box') return false;
  const area = b.kind === 'zone';
  if (b.pts.length < (area ? 3 : 2)) { if (!quiet) showToast(t(area ? 'dr.t.zone' : 'dr.t.line'), { type: 'err' }); return false; }
  drAdd(drNewZone(b.pts, area));
  return true;
}

/* Abandonner la création en cours, ou quitter un outil de pose : retour à Choisir, rien n'est écrit */
function drCancel() {
  DR.build = null;
  DR.tool = 'select';
  DR.draft = null;        /* ✕, Échap et le retour à Choisir ferment la fiche et oublient le brouillon */
  DR.sheet = false;
  drClearPreview();
  drBuildHandles();
  drSyncUi();
}

function drSetTool(x) {
  if (DR_TOOLS.indexOf(x) === -1 || x === DR.tool) return;
  const sheet = DR.sheet;
  if (DR.build) {
    if (drFinish(true)) { DR.sel = null; DR.vtx = -1; DR.sheet = false; }   /* assez de sommets : la zone se termine, rien n'est choisi */
    DR.build = null;
  }
  DR.tool = x;
  DR.menu = false;
  DR.draft = x === 'select' ? null : drNewDraft(x);                         /* un outil de création : le brouillon de l'objet à venir */
  DR.sheet = x === 'select' ? false : sheet;                                /* changer d'outil, fiche ouverte : elle se rouvre sur le brouillon du nouvel outil */
  DR.sheetKey = '';
  DR.build = (x === 'zone' || x === 'line' || x === 'orbit' || x === 'box') ? { kind: x, pts: [] } : null;
  drClearPreview();
  drBuildHandles();
  drContour();
  drSyncUi();
}

/* Un toucher sur la carte, en mode Dessin */
function drMapClick(ev) {
  if (SR.open) { srClose(); return; }
  if (DR.menu) { DR.menu = false; drSyncUi(); return; }
  const ll = ev.latlng;
  const tool = DR.tool;
  if (tool === 'line' && drFreeActive()) return;       /* la main levée en vigueur : le clic qui suit un glisser à la souris, ou un toucher, ne pose ni sommet ni objet */
  if (tool === 'select') { drPickAt(ev.containerPoint); return; }
  if (tool === 'circle') { drAdd(drNewCircle(ll)); return; }
  if (tool === 'point') { drAdd(drNewPoint(ll)); return; }
  if (tool === 'symbol') { drAdd(drNewSymbol(ll)); return; }
  if (tool === 'text') {
    drAdd(drNewText(ll));
    DR.sheet = true;
    drSyncUi();
    const f = $('dr-f-text');
    if (f) { f.focus(); f.select(); }
    return;
  }
  if (DR.build) {
    DR.build.pts.push(drLL(ll));
    const b = DR.build;
    if (b.kind === 'orbit' && b.pts.length === 2) { drAdd(drNewOrbit(b.pts[0], b.pts[1])); return; }     /* l'entrée, puis la sortie */
    if (b.kind === 'box' && b.pts.length === 2) { drAdd(drNewBox(b.pts[0], b.pts[1])); return; }       /* le début de l'axe, puis sa fin */
    drBuildRefresh();
  }
}

function drBuildRefresh() {
  drBuildPreview();
  drBuildHandles();
  drSyncUi();
}

/* ---- Le tracé en cours ---- */
function drClearPreview() {
  DR.preview.forEach(x => { if (map) map.removeLayer(x); });
  DR.preview = [];
}

/* Le style de l'aperçu d'une zone ou d'une ligne : la couleur et le trait du brouillon (celui d'un trait à main levée aussi) */
function drPreviewStyle() {
  const dash = DR.draft ? DR.draft.it.dash : 'solid';
  const st = { pane: 'drawedit', color: DR.color, weight: 2.5, opacity: 1, interactive: false, lineJoin: 'round', lineCap: 'round' };
  if (dash === 'dot') st.dashArray = '2 6'; else if (dash === 'dash') st.dashArray = '8 6';
  return st;
}

function drBuildPreview() {
  drClearPreview();
  const b = DR.build;
  if (!b || !drOn()) return;
  if (b.kind !== 'zone' && b.kind !== 'line') return;
  const st = drPreviewStyle();
  if (b.pts.length >= 2) DR.preview.push(L.polyline(b.pts, st).addTo(map));
  if (b.kind === 'zone' && b.pts.length >= 3) {
    DR.preview.push(L.polyline([b.pts[b.pts.length - 1], b.pts[0]], Object.assign({}, st, { dashArray: '6 6', opacity: 0.7 })).addTo(map));
  }
}

/* ---- Sélection ---- */
function drSelect(lid, id) {
  DR.sel = { lid: lid, id: id };
  DR.vtx = -1;
  DR.menu = false;
  drBuildHandles();
  drContour();
  drSyncUi();
}

function drDeselect() {
  DR.sel = null;
  DR.vtx = -1;
  DR.sheet = false;
  drBuildHandles();
  drContour();
  drSyncUi();
}

/* Le contour de la sélection : la forme de l'objet, #c0892a, 7 px, 0,45, non touchable */
function drContour() {
  if (DR.contour) { map.removeLayer(DR.contour); DR.contour = null; }
  const s = drSel();
  if (!s || !drOn() || DR.build) return;
  const it = s.it, st = { pane: 'drawedit', color: '#c0892a', weight: 7, opacity: 0.45, fill: false, interactive: false, lineJoin: 'round', lineCap: 'round' };
  if (it.type === 'circle') DR.contour = L.circle([it.lat, it.lon], Object.assign({ radius: it.radiusNm * NM_M }, st));
  else {
    const g = drPath(it);
    if (g) DR.contour = g.closed ? L.polygon(g.pts, st) : L.polyline(g.pts, st);
  }
  if (DR.contour) DR.contour.addTo(map);
}

/* L'étiquette d'une poignée de mesure, à gauche d'elle : le rayon d'un cercle, la largeur d'une orbite (dès que l'orbite est choisie), la mesure
   de la poignée de boîte tirée (DR.lab) */
function drLabInfo(it) {
  if (it.type === 'circle') return { at: cfDest([it.lat, it.lon], 90, it.radiusNm), text: t('cf.nm', { w: cfFmtNm(it.radiusNm) }) };
  if (it.type === 'orbit') return { at: cfOrbitGeom(it).nameAt, text: t('cf.nm', { w: cfFmtNm(it.widthNm) }) };
  if (it.type === 'box' && DR.lab) return { at: DR.lab.at(), text: DR.lab.text() };
  return null;
}

function drRlab() {
  const s = drSel(), info = (s && drOn() && !DR.build) ? drLabInfo(s.it) : null;
  if (!info) {
    if (DR.rlab) { map.removeLayer(DR.rlab); DR.rlab = null; }
    return;
  }
  if (!DR.rlab) {
    DR.rlab = L.marker(info.at, { pane: 'drawedit', interactive: false, keyboard: false, zIndexOffset: 300,
      icon: L.divIcon({ className: 'dr-rlab-icon', iconSize: [0, 0], html: '<span class="dr-rlab"></span>' }) }).addTo(map);
  }
  DR.rlab.setLatLng(info.at);
  const el = DR.rlab.getElement();
  if (el && el.firstChild) el.firstChild.textContent = info.text;
}

/* ---- Les poignées : 44 px de cible, 16 px visibles ---- */
function drMk(cls, pos, cb) {
  const mid = cls.indexOf('mid') !== -1;
  const inner = mid ? '+' : (cls.indexOf('mv') !== -1 ? DR_ICONS.move : '');
  const mk = L.marker(pos(), { pane: 'drawedit', keyboard: false, bubblingMouseEvents: false, zIndexOffset: mid ? 0 : 100,
    icon: L.divIcon({ className: 'dr-h ' + cls, iconSize: [44, 44], iconAnchor: [22, 22], html: '<i>' + inner + '</i>' }) }).addTo(map);
  const h = Object.assign({ mk: mk, pos: pos }, cb || {});
  drBind(h);
  DR.hs.push(h);
  return h;
}

/* Un toucher (sans glisser) appelle h.tap ; un glisser appelle h.start, h.move(delta en px, évènement) puis h.end ; la carte ne bouge pas */
function drBind(h) {
  const el = h.mk.getElement();
  if (!el) return;
  el.style.touchAction = 'none';
  L.DomEvent.disableClickPropagation(el);       /* ni mousedown ni touchstart n'atteignent la carte ; un clic sur la poignée n'est pas un clic de carte */
  let st = null;
  el.addEventListener('pointerdown', e => {
    if (e.pointerType === 'mouse' && e.button !== 0) return;
    st = { id: e.pointerId, p0: map.mouseEventToContainerPoint(e), moved: false };
    try { el.setPointerCapture(e.pointerId); } catch (x) { /* ignore */ }
  });
  el.addEventListener('pointermove', e => {
    if (!st || e.pointerId !== st.id) return;
    const d = map.mouseEventToContainerPoint(e).subtract(st.p0);
    if (!st.moved) {
      if (Math.hypot(d.x, d.y) < DR_MOVE_TOL) return;
      st.moved = true;
      if (h.start) h.start();
    }
    if (h.move) h.move(d, e);
  });
  const stop = e => {
    if (!st || e.pointerId !== st.id) return;
    const was = st;
    st = null;
    try { el.releasePointerCapture(e.pointerId); } catch (x) { /* ignore */ }
    if (was.moved) { if (h.end) h.end(); }
    else if (e.type === 'pointerup' && h.tap) h.tap();
  };
  el.addEventListener('pointerup', stop);
  el.addEventListener('pointercancel', stop);
}

/* Déplacer des couples (lat, lon) d'un objet du même vecteur, en pixels du zoom courant */
function drMoveCb(it, pairs, post) {
  let base = null;
  return {
    start: () => { const z = map.getZoom(); base = pairs.map(f => map.project(L.latLng(it[f[0]], it[f[1]]), z)); },
    move: d => {
      const z = map.getZoom();
      pairs.forEach((f, i) => { const ll = map.unproject(base[i].add(d), z); it[f[0]] = r7(ll.lat); it[f[1]] = r7(ll.lng); });
      if (post) post();
      drLive();
    },
    end: () => drCommit()
  };
}

/* Déplacer tous les sommets d'une zone ou d'une ligne */
function drMovePts(it) {
  let base = null;
  return {
    start: () => { const z = map.getZoom(); base = it.points.map(p => map.project(L.latLng(p[0], p[1]), z)); },
    move: d => {
      const z = map.getZoom();
      it.points = base.map(b => drLL(map.unproject(b.add(d), z)));
      drLive();
    },
    end: () => drCommit()
  };
}

/* Déplacer un seul sommet (zone ou ligne de l'objet choisi, ou tracé en cours) */
function drVertexCb(pts, k, live, done) {
  let base = null;
  return {
    start: () => { base = map.project(L.latLng(pts()[k][0], pts()[k][1]), map.getZoom()); },
    move: d => { pts()[k] = drLL(map.unproject(base.add(d), map.getZoom())); live(); },
    end: done
  };
}

function drMid(it, a, b) {
  const z = map.getZoom();
  return map.unproject(map.project(L.latLng(it.points[a][0], it.points[a][1]), z).add(map.project(L.latLng(it.points[b][0], it.points[b][1]), z)).divideBy(2), z);
}

/* Le cap grille de l'axe d'une boîte (affichage seulement) : du centre au point à 1 km au cap géodésique it.brg ; sans projection du théâtre, it.brg */
function drGridBrg(it) {
  if (!hasGrid(S.theatre)) return it.brg;
  const c = { lat: it.lat, lon: it.lon };
  return gridBrg(S.theatre, c, legDest(c, it.brg, 1));
}

/* ---- Les poignées de l'orbite ---- */
/* Le cap d'une orbite : de l'entrée (lat2, lon2) vers la sortie (lat, lon) */
function drOrbitBrg(it) {
  it.brg = Math.round(legCalc({ lat: it.lat2, lon: it.lon2 }, { lat: it.lat, lon: it.lon }).brg * 100) / 100;
}

function drOrbitHandles(it) {
  drMk('v', () => L.latLng(it.lat2, it.lon2), drMoveCb(it, [['lat2', 'lon2']], () => drOrbitBrg(it)));       /* l'entrée : seule, brg se recalcule */
  drMk('v', () => L.latLng(it.lat, it.lon), drMoveCb(it, [['lat', 'lon']], () => drOrbitBrg(it)));           /* la sortie */
  drMk('r', () => { const a = cfOrbitGeom(it).nameAt; return L.latLng(a[0], a[1]); }, {
    move: (d, e) => {
      /* la largeur : la distance du doigt à la droite entrée → sortie ; le côté du doigt décide du virage (à droite de l'axe : clockwise) */
      const F = map.mouseEventToLatLng(e), en = { lat: it.lat2, lon: it.lon2 };
      const ax = legCalc(en, { lat: it.lat, lon: it.lon }), fg = legCalc(en, { lat: F.lat, lon: F.lng });
      const xt = fg.km * Math.sin((fg.brg - ax.brg) * CF_RAD) / NM_KM;
      if (xt > 0) it.clockwise = true; else if (xt < 0) it.clockwise = false;
      it.widthNm = Math.max(DR_MIN_NM, dr1(Math.abs(xt)));
      drLive();
    },
    end: () => drCommit()
  });
  drMk('mv', () => L.latLng((it.lat + it.lat2) / 2, (it.lon + it.lon2) / 2), drMoveCb(it, [['lat', 'lon'], ['lat2', 'lon2']]));   /* les deux extrémités ensemble */
  drRlab();
}

/* ---- Les poignées de la boîte ---- */
function drBoxMid(a, b) { return L.latLng((a[0] + b[0]) / 2, (a[1] + b[1]) / 2); }
const DR_BOX_EDGE = {      /* le milieu de chaque bord, des coins [NO, NE, SE, SO] */
  left: g => drBoxMid(g.corners[0], g.corners[1]),
  front: g => drBoxMid(g.corners[1], g.corners[2]),
  right: g => drBoxMid(g.corners[2], g.corners[3]),
  back: g => drBoxMid(g.corners[3], g.corners[0])
};

/* Un bord se tire seul, le long de sa normale ; le bord opposé reste en place. Tout se mesure contre l'état du début du glisser, sur la boîte telle
   que cfBoxGeom la dessine (ses coins se calculent de proche en proche : mesurer au doigt par un grand cercle ferait dériver une boîte de 30 NM de
   ~0,1 NM). Deux inconnues, la dimension p et un décalage s du début de l'axe ; deux équations : le milieu du bord tiré suit le doigt (déplacement
   en pixels de la poignée), le milieu du bord opposé reste où il était. Un doigt immobile ou parallèle au bord ne change donc rien. */
function drBoxEdgeCb(it, side, h) {
  const opp = { front: 'back', back: 'front', left: 'right', right: 'left' }[side];
  const isLen = side === 'front' || side === 'back';
  /* [∂(bord tiré)/∂p, ∂(bord tiré)/∂s], [∂(bord opposé)/∂p, ∂(bord opposé)/∂s], dans la coordonnée du bord (le long de l'axe, ou en travers) */
  const J = { front: [1, 1, 0, 1], back: [0, 1, 1, 1], right: [0.5, 1, -0.5, 1], left: [-0.5, -1, 0.5, -1] }[side];
  const det = J[0] * J[3] - J[1] * J[2];
  const dir = { front: 0, back: 0, right: 90, left: -90 }[side];       /* le sens du décalage s, relativement à brg */
  let B = null, M0 = null, coord = null, o0 = 0;
  const build = (p, s) => {
    const st = cfDest([B.lat, B.lon], B.brg + dir, s);
    return { lat: st[0], lon: st[1], brg: B.brg, lengthNm: isLen ? p : B.len, widthNm: isLen ? B.wid : p, gridH: 1, gridV: 1 };
  };
  const mid = (box, sd) => DR_BOX_EDGE[sd](cfBoxGeom(box));
  return {
    start: () => {
      B = { lat: it.lat, lon: it.lon, brg: it.brg, len: it.lengthNm, wid: it.widthNm };
      const kd = NAV_R_KM * 1000 * CF_RAD, kx = Math.cos(B.lat * CF_RAD) * kd, sb = Math.sin(B.brg * CF_RAD), cb = Math.cos(B.brg * CF_RAD);
      coord = ll => {       /* le repère plan local, en mètres : le long de l'axe, ou en travers (à droite) */
        const x = (ll.lng - B.lon) * kx, y = (ll.lat - B.lat) * kd;
        return isLen ? x * sb + y * cb : x * cb - y * sb;
      };
      const base = build(isLen ? B.len : B.wid, 0);
      M0 = mid(base, side);
      o0 = coord(mid(base, opp));
      DR.lab = { at: () => h.pos(), text: () => t('cf.nm', { w: cfFmtNm(isLen ? it.lengthNm : it.widthNm) }) };
    },
    move: d => {
      const z = map.getZoom();
      const tc = coord(map.unproject(map.project(M0, z).add(d), z));
      let p = isLen ? B.len : B.wid, s = 0;
      for (let k = 0; k < 6; k++) {
        const box = build(p, s);
        const rd = (coord(mid(box, side)) - tc) / NM_M, ro = (coord(mid(box, opp)) - o0) / NM_M;
        p = Math.max(DR_MIN_NM, p + (-rd * J[3] + ro * J[1]) / det);
        s += (-ro * J[0] + rd * J[2]) / det;
      }
      p = Math.max(DR_MIN_NM, dr1(p));
      for (let k = 0; k < 3; k++) s -= (coord(mid(build(p, s), opp)) - o0) / NM_M / J[3];     /* le bord opposé, remis où il était */
      const nb = build(p, s);
      if (p === (isLen ? B.len : B.wid) && Math.abs(s) < 1e-6) { it.lat = B.lat; it.lon = B.lon; }
      else { it.lat = r7(nb.lat); it.lon = r7(nb.lon); }
      if (isLen) it.lengthNm = p; else it.widthNm = p;
      drLive();
    },
    end: () => drCommit()
  };
}

/* Un angle se tire avec le coin opposé immobile, brg inchangé. Même méthode que les bords : tout se mesure contre l'état du début du glisser, dans le repère
   plan local de la boîte (le long de l'axe a, en travers c), puis le coin opposé est remis exactement où il était sur la boîte telle que cfBoxGeom la dessine. */
function drBoxCornerCb(it, k, h) {
  const sa = (k === 1 || k === 2) ? 1 : -1, sc = (k === 2 || k === 3) ? 1 : -1, opp = (k + 2) % 4;      /* sa : coin avant (+) ou arrière ; sc : côté droit (+) ou gauche */
  let B = null, kd = 0, kx = 0, sb = 0, cb = 0, C0 = null, O0 = null, oa = 0, oc = 0;
  const xy = ll => { const a = Array.isArray(ll) ? ll : [ll.lat, ll.lng]; return [(a[1] - B.lon) * kx, (a[0] - B.lat) * kd]; };
  const ac = p => [p[0] * sb + p[1] * cb, p[0] * cb - p[1] * sb];
  return {
    start: () => {
      B = { lat: it.lat, lon: it.lon, brg: it.brg, len: it.lengthNm, wid: it.widthNm };
      kd = NAV_R_KM * 1000 * CF_RAD; kx = Math.cos(B.lat * CF_RAD) * kd; sb = Math.sin(B.brg * CF_RAD); cb = Math.cos(B.brg * CF_RAD);
      const g = cfBoxGeom(it).corners;
      C0 = L.latLng(g[k]); O0 = xy(g[opp]); [oa, oc] = ac(O0);
      DR.lab = { at: () => h.pos(), text: () => t('dr.lab.box', { l: cfFmtNm(it.lengthNm), w: cfFmtNm(it.widthNm) }) };
    },
    move: d => {
      const z = map.getZoom(), T = map.project(C0, z).add(d);
      /* le coin opposé remis où il était : le début de l'axe se déduit des dimensions (le milieu du bord arrière) */
      const place = (len, wid) => {
        const a = sa > 0 ? oa : oa - len * NM_M, c = oc + sc * wid * NM_M / 2;
        let lat = B.lat + (a * cb - c * sb) / kd, lon = B.lon + (a * sb + c * cb) / kx;
        for (let n = 0; n < 3; n++) {
          const o = xy(cfBoxGeom({ lat: lat, lon: lon, brg: B.brg, lengthNm: len, widthNm: wid, gridH: 1, gridV: 1 }).corners[opp]);
          lat -= (o[1] - O0[1]) / kd; lon -= (o[0] - O0[0]) / kx;
        }
        return { lat: lat, lon: lon, brg: B.brg, lengthNm: len, widthNm: wid, gridH: 1, gridV: 1 };
      };
      /* les dimensions qui posent le coin tiré sous le doigt, sur la boîte telle que cfBoxGeom la dessine (la largeur d'une boîte n'est pas la même en
         degrés au nord et au sud : un repère plan unique se tromperait de ~0,4 % sur 20 NM) */
      const f = ac(xy(map.unproject(T, z)));
      let len = Math.max(DR_MIN_NM, sa * (f[0] - oa) / NM_M), wid = Math.max(DR_MIN_NM, sc * (f[1] - oc) / NM_M);
      for (let n = 0; n < 5; n++) {
        const q = cfBoxGeom(place(len, wid)).corners.map(c => map.project(L.latLng(c), z));
        const e = T.subtract(q[k]);
        const ua = q[1].subtract(q[0]), uc = q[2].subtract(q[1]), la = Math.hypot(ua.x, ua.y) || 1, lc = Math.hypot(uc.x, uc.y) || 1;
        len = Math.max(DR_MIN_NM, len + sa * (e.x * ua.x + e.y * ua.y) / la / (la / len));
        wid = Math.max(DR_MIN_NM, wid + sc * (e.x * uc.x + e.y * uc.y) / lc / (lc / wid));
      }
      len = Math.max(DR_MIN_NM, dr1(len)); wid = Math.max(DR_MIN_NM, dr1(wid));
      if (len === B.len && wid === B.wid) { it.lat = B.lat; it.lon = B.lon; }
      else { const nb = place(len, wid); it.lat = r7(nb.lat); it.lon = r7(nb.lon); }
      it.lengthNm = len; it.widthNm = wid;
      drLive();
    },
    end: () => drCommit()
  };
}

/* La poignée de rotation : 40 px au-delà du milieu du bord avant, dans l'axe (à l'écran) */
function drBoxRotPos(it) {
  const g = cfBoxGeom(it), c = cfMean(g.corners), f = DR_BOX_EDGE.front(g);
  const pc = map.latLngToContainerPoint(c), pf = map.latLngToContainerPoint(L.latLng(f));
  let dx = pf.x - pc.x, dy = pf.y - pc.y;
  const m = Math.hypot(dx, dy);
  if (m < 0.5) { dx = Math.sin(it.brg * CF_RAD); dy = -Math.cos(it.brg * CF_RAD); } else { dx /= m; dy /= m; }
  return map.containerPointToLatLng(L.point(pf.x + dx * DR_ROT_PX, pf.y + dy * DR_ROT_PX));
}

/* La boîte tourne autour de son centre (la moyenne de ses quatre coins) : le début de l'axe se replace pour que le centre ne bouge pas */
function drBoxPivot(it, brg, c0) {
  it.brg = brg;
  const st = cfDest(c0, brg + 180, it.lengthNm / 2);
  it.lat = st[0]; it.lon = st[1];
  for (let k = 0; k < 3; k++) {
    const m = cfMean(cfBoxGeom(it).corners);
    it.lat += c0[0] - m[0]; it.lon += c0[1] - m[1];
  }
  it.lat = r7(it.lat); it.lon = r7(it.lon);
}

function drBoxHandles(it) {
  ['left', 'front', 'right', 'back'].forEach(side => {
    const along = side === 'front' || side === 'back';
    const h = drMk('v edge', () => DR_BOX_EDGE[side](cfBoxGeom(it)), {});
    const cb = drBoxEdgeCb(it, side, h);
    h.start = cb.start; h.move = cb.move; h.end = cb.end;
    h.upd = () => {                     /* la barrette suit le sens de son bord, et le garde pendant une rotation */
      const el = h.mk.getElement(), i = el && el.querySelector('i');
      if (i) i.style.transform = 'rotate(' + (along ? it.brg : it.brg + 90) + 'deg)';
    };
    h.upd();
  });
  for (let k = 0; k < 4; k++) {
    const h = drMk('v corner', () => L.latLng(cfBoxGeom(it).corners[k]), {});
    const cb = drBoxCornerCb(it, k, h);
    h.start = cb.start; h.move = cb.move; h.end = cb.end;
    h.upd = () => {       /* au-dessus des bords ; en dessous de 88 px de côté à l'écran, le bord l'emporte */
      const q = cfBoxGeom(it).corners.map(c => map.latLngToContainerPoint(L.latLng(c)));
      h.mk.setZIndexOffset(Math.min(q[0].distanceTo(q[1]), q[1].distanceTo(q[2])) > 88 ? 3000 : -3000);
    };
    h.upd();
  }
  let c0 = null;
  const rot = drMk('r rot', () => drBoxRotPos(it), {
    start: () => {
      c0 = cfMean(cfBoxGeom(it).corners);
      DR.lab = { at: () => rot.pos(), text: () => fmtHdg(drGridBrg(it)) + '°' };
    },
    move: (d, e) => {
      const F = map.mouseEventToLatLng(e);
      drBoxPivot(it, drBrg(legCalc({ lat: c0[0], lon: c0[1] }, { lat: F.lat, lon: F.lng }).brg), c0);
      drLive();
    },
    end: () => drCommit()
  });
  rot.mk.setZIndexOffset(6000);
  drMk('mv', () => { const m = cfMean(cfBoxGeom(it).corners); return L.latLng(m[0], m[1]); }, drMoveCb(it, [['lat', 'lon']])).mk.setZIndexOffset(9000);
}

/* Refaire les poignées de ce qu'on édite : le tracé en cours, ou l'objet choisi ; keep : la poignée en cours de glisser, qui devient le sommet keepIdx */
function drBuildHandles(keep, keepIdx) {
  DR.hs.forEach(h => { if (h !== keep) map.removeLayer(h.mk); });
  DR.hs = keep ? [keep] : [];
  if (DR.rlab && !keep) { map.removeLayer(DR.rlab); DR.rlab = null; }
  if (!drOn()) return;
  const b = DR.build;
  if (b) {
    b.pts.forEach((p, k) => {
      const first = k === 0 && b.kind === 'zone' && b.pts.length >= 3;
      const h = drMk('v' + (first ? ' first' : ''), () => L.latLng(b.pts[k][0], b.pts[k][1]),
        drVertexCb(() => b.pts, k, () => { drBuildPreview(); drPlaceHandles(); }, () => { drBuildPreview(); drBuildHandles(); }));
      if (first) h.tap = () => drFinish(false);
    });
    return;
  }
  const s = drSel();
  if (!s) return;
  const it = s.it;
  if (it.type === 'circle') {
    drMk('v', () => L.latLng(it.lat, it.lon), drMoveCb(it, [['lat', 'lon']]));
    drMk('r', () => { const a = cfDest([it.lat, it.lon], 90, it.radiusNm); return L.latLng(a[0], a[1]); }, {
      move: (d, e) => {
        const ll = map.mouseEventToLatLng(e);
        const nm = legCalc({ lat: it.lat, lon: it.lon }, { lat: ll.lat, lon: ll.lng }).km / NM_KM;
        it.radiusNm = Math.max(0.1, Math.round(nm * 10) / 10);
        drLive();
      },
      end: () => drCommit()
    });
    drRlab();
  } else if (it.type === 'zone') {
    const n = it.points.length, area = drIsArea(it);
    for (let k = 0; k < n; k++) {
      if (keep && k === keepIdx) continue;
      const h = drMk('v' + (DR.vtx === k ? ' on' : ''), () => L.latLng(it.points[k][0], it.points[k][1]), drVertexCb(() => it.points, k, drLive, drCommit));
      h.tap = () => { DR.vtx = DR.vtx === k ? -1 : k; drBuildHandles(); drSyncUi(); };
    }
    const segs = area ? n : n - 1;
    for (let k = 0; k < segs; k++) {
      const ia = k, ib = (k + 1) % n, at = k + 1;
      const h = drMk('mid', () => drMid(it, ia, ib), {});
      h.tap = () => {
        const ll = h.pos();
        it.points.splice(at, 0, drLL(ll));
        delete it.labels;       /* le nombre de sommets change : les noms des sommets (copie d'un calque Battleground) ne suivraient plus */
        DR.vtx = at;
        drChanged();
      };
      h.start = () => {
        const ll = h.pos();
        it.points.splice(at, 0, drLL(ll));
        delete it.labels;
        if (DR.vtx >= at) DR.vtx++;
        const el = h.mk.getElement();
        el.classList.remove('mid');
        el.classList.add('v');
        const i = el.querySelector('i');
        if (i) i.textContent = '';
        h.pos = () => L.latLng(it.points[at][0], it.points[at][1]);
        h.tap = null;
        const cb = drVertexCb(() => it.points, at, drLive, drCommit);
        h.start = cb.start; h.move = cb.move; h.end = cb.end;
        cb.start();
        drBuildHandles(h, at);
      };
    }
    drMk('mv', () => { const m = cfMean(it.points); return L.latLng(m[0], m[1]); }, drMovePts(it));
  } else if (it.type === 'orbit') {
    drOrbitHandles(it);
  } else if (it.type === 'box') {
    drBoxHandles(it);
  } else {
    drMk('v', () => L.latLng(it.lat, it.lon), drMoveCb(it, [['lat', 'lon']]));     /* point, texte */
  }
}

function drPlaceHandles() {
  DR.hs.forEach(h => { if (h.pos) h.mk.setLatLng(h.pos()); if (h.upd) h.upd(); });
}

/* Pendant un glisser : l'objet, le contour, les poignées et l'étiquette suivent (une fois par image) ; rien ne s'enregistre */
function drLive() {
  if (DR.raf) return;
  DR.raf = requestAnimationFrame(() => { DR.raf = 0; drLiveNow(); });
}

function drLiveNow() {
  if (DR.raf) { cancelAnimationFrame(DR.raf); DR.raf = 0; }
  drawLayers();
  drContour();
  drPlaceHandles();
  drRlab();
  drUpdateDesc();
}

/* La fin d'un glisser : la seule écriture de route_layers_v1 */
function drCommit() {
  DR.lab = null;
  drLiveNow();
  persistLayers();
  drBuildHandles();
  if (DR.sheet) drRenderSheet(true);      /* la fiche suit ce que le glisser a changé (virage…) */
  drSyncUi();
}

/* Un changement discret (insertion d'un sommet, réglage) : écrire, redessiner, refaire les poignées */
function drChanged() {
  persistLayers();
  drawLayers();
  drContour();
  drBuildHandles();
  drSyncUi();
}

/* ---- La barre, le message, le menu ---- */
function drDesc(it) {
  const nm = hasText(it.name) ? it.name : '';
  const join = x => nm ? nm + ' · ' + x : x;
  if (it.type === 'circle') return join(t('cf.nm', { w: cfFmtNm(it.radiusNm) }));
  if (it.type === 'zone') {
    if (it.kind === 'flot') return join(t('cf.k.flot'));
    if (it.kind === 'corridor') return join(t('dr.d.corr', { w: cfFmtNm(it.widthNm) }));
    return join(t(cfOne(it.points.length) ? 'dr.nv.1' : 'dr.nv.n', { n: it.points.length }));
  }
  if (it.type === 'orbit') return join(t('cf.nm', { w: cfFmtNm(it.widthNm) }) + ' · ' + t(it.clockwise ? 'dr.turn.r' : 'dr.turn.l'));
  if (it.type === 'box') return join(cfFmtNm(it.lengthNm) + ' × ' + t('cf.nm', { w: cfFmtNm(it.widthNm) }) + ' · ' + it.gridH + ' × ' + it.gridV);
  if (it.type === 'point') return join(drKindLabel(it.kind));
  if (it.type === 'text') return it.text.replace(/\s*[\r\n]+\s*/g, ' ').trim();
  if (it.type === 'symbol') { const lb = symLabel(it.sidc) || t('dr.g.symbol'); return nm ? lb + ' · ' + nm : lb; }
  return nm || t('dr.g.' + drGenre(it));
}

function drUpdateDesc() {
  const s = drSel(), el = document.querySelector('#dr-bar .dr-sel span');
  if (s && el) el.textContent = drDesc(s.it);
  /* la fiche ouverte suit le rayon, la largeur, la longueur, sauf si on y écrit */
  if (s) [['dr-f-radius', 'radiusNm'], ['dr-f-width', 'widthNm'], ['dr-f-length', 'lengthNm']].forEach(f => {
    const r = $(f[0]);
    if (r && s.it[f[1]] != null && document.activeElement !== r) r.value = decimal(String(s.it[f[1]]));
  });
}

function drToolBtn(attrs, icon, label, cls) {
  return '<button type="button" class="dr-tool' + (cls ? ' ' + cls : '') + '" ' + attrs + ' title="' + esc(label) + '" aria-label="' + esc(label) + '">' +
    DR_ICONS[icon] + '<i>' + esc(label) + '</i></button>';
}

function drRenderBar() {
  const bar = $('dr-bar'), s = drSel();
  bar.className = 'dr-bar' + (s ? ' selmode' : '');
  bar.setAttribute('aria-label', t('tap.draw'));
  let h = '';
  if (!s) {
    const l = drLayer();
    h += '<button type="button" class="dr-chip' + (DR.menu ? ' open' : '') + '" data-dr="chip" aria-haspopup="true" aria-expanded="' + (DR.menu ? 'true' : 'false') + '">' +
      '<small>' + esc(t('dr.chip')) + '</small><span>' + esc(l ? l.name : t('dr.chip.new')) + '</span></button>';
    h += '<div class="dr-tools" role="group">' + DR_TOOLS.map(k =>
      drToolBtn('data-dr="tool" data-tool="' + k + '" aria-pressed="' + (DR.tool === k ? 'true' : 'false') + '"', k, t('dr.tool.' + k), DR.tool === k ? 'on' : '')).join('') + '</div>';
  } else {
    const it = s.it;
    h += '<div class="dr-sel"><small>' + esc(t('dr.g.' + drGenre(it)) + (DR.vtx >= 0 ? ' · ' + t('dr.vtx.n', { n: DR.vtx + 1 }) : '')) + '</small><span>' + esc(drDesc(it)) + '</span></div>';
    h += '<div class="dr-tools" role="group">' +
      (DR.vtx >= 0 ? drToolBtn('data-dr="vtx"', 'vtx', t('dr.b.vtx')) : '') +
      drToolBtn('data-dr="props" aria-pressed="' + (DR.sheet ? 'true' : 'false') + '"', 'props', t('dr.b.props'), DR.sheet ? 'on' : '') +
      drToolBtn('data-dr="dup"', 'dup', t('dr.b.copy')) +
      drToolBtn('data-dr="del"', 'del', t('dr.b.del'), 'danger') +
      drToolBtn('data-dr="ok"', 'ok', t('dr.b.ok')) + '</div>';
  }
  bar.innerHTML = h;
}

function drRenderHint() {
  const hint = $('dr-hint'), msg = $('dr-msg'), acts = $('dr-acts');
  if (drSel() || DR.menu) { hint.hidden = true; return; }
  hint.hidden = false;
  const tool = DR.tool, b = DR.build;
  let m = '', a = '';
  if (tool === 'select') m = esc(t('dr.msg.select'));
  else if (tool === 'circle') m = esc(t('dr.msg.circle'));
  else if (tool === 'point') m = esc(t('dr.msg.point'));
  else if (tool === 'text') m = esc(t('dr.msg.text'));
  else if (tool === 'symbol') m = esc(t('dr.msg.symbol'));
  else if (tool === 'orbit' || tool === 'box') m = esc(t('dr.msg.' + tool + (b && b.pts.length ? '2' : '')));
  else {
    const n = b ? b.pts.length : 0;
    if (!n) m = esc(t(tool === 'line' && DR.free ? (window.matchMedia('(pointer: coarse)').matches ? 'dr.msg.free.touch' : 'dr.msg.free.mouse') : 'dr.msg.zone'));
    else m = '<b>' + esc(t(cfOne(n) ? 'dr.nv.1' : 'dr.nv.n', { n: n })) + '</b> ' + esc(t('dr.build.add')) + (tool === 'zone' && n >= 3 ? ' ' + esc(t('dr.build.close')) : '');
    if (n) {         /* ↶ et Terminer ne font rien sans sommet : ils viennent avec le premier */
      a += '<button type="button" class="tb-btn" data-dr="undo" title="' + esc(t('dr.undo')) + '" aria-label="' + esc(t('dr.undo')) + '">↶</button>' +
        '<button type="button" class="tb-btn go" data-dr="finish">' + esc(t('dr.finish')) + '</button>';
    }
  }
  if (tool !== 'select') {
    /* les réglages de l'objet à venir : le bouton avant ↶ / Terminer / ✕ */
    a = '<button type="button" class="tb-btn mq-props' + (DR.sheet ? ' on' : '') + '" data-dr="props" aria-pressed="' + (DR.sheet ? 'true' : 'false') + '" title="' + esc(t('dr.b.props')) +
      '" aria-label="' + esc(t('dr.b.props')) + '">' + DR_ICONS.props + '</button>' + a;
  }
  if (tool === 'line' && !(b && b.pts.length)) {
    /* la main levée : la bascule de l'outil Ligne tant qu'aucun sommet n'est posé, en tête des actions */
    a = '<button type="button" class="tb-btn dr-free' + (DR.free ? ' on' : '') + '" data-dr="free" aria-pressed="' + (DR.free ? 'true' : 'false') + '" title="' + esc(t('dr.free')) +
      '" aria-label="' + esc(t('dr.free')) + '">' + DR_ICONS.libre + '<span>' + esc(t('dr.free')) + '</span></button>' + a;
  }
  if (tool !== 'select') a += '<button type="button" class="tb-btn" data-dr="cancel" title="' + esc(t('dr.cancel')) + '" aria-label="' + esc(t('dr.cancel')) + '">✕</button>';
  msg.innerHTML = m;
  acts.innerHTML = a;
  acts.hidden = !a;
}

function drRenderPop() {
  const pop = $('dr-pop');
  if (!DR.menu || !drOn()) { pop.hidden = true; return; }
  pop.hidden = false;
  $('dr-ly-list').innerHTML = CF_LAYERS.map(l => {
    if (l.source.kind === 'drawn') {
      return '<div class="dr-ly' + (l.id === DR.layerId ? ' on' : '') + '" data-dr="layer" data-id="' + esc(l.id) + '" role="button" tabindex="0">' +
        '<span class="dot"></span><span class="nm">' + esc(l.name) + '</span><span class="n">' + l.items.length + '</span></div>';
    }
    const bg = cfIsBg(l);
    return '<div class="dr-ly ro" data-id="' + esc(l.id) + '" title="' + esc(t(bg ? 'dr.menu.robg' : 'dr.menu.ro')) + '"><span class="lock">' + DR_ICONS.lock + '</span>' +
      '<span class="nm">' + esc(l.name) + '</span><span class="n">' + esc(t(bg ? 'dr.bg' : 'dr.cf')) + '</span>' +
      '<button type="button" class="tb-btn" data-dr="copylayer" data-id="' + esc(l.id) + '">' + esc(t('dr.menu.copy')) + '</button></div>';
  }).join('');
}

/* ---- La fiche « Réglages » : celle de l'objet choisi, ou (draft) celle de l'objet à venir, aux mêmes champs ---- */
/* La fiche d'un symbole (choisi ou à venir) : camp, style et taille, catégorie et grille du catalogue, échelon (unités), désignation et formation (unités) */
function drSymSheetHtml(it, draft) {
  const lg = CURRENT_LANG;
  const f = (label, id, body) => '<div class="dr-f"><label' + (id ? ' for="' + id + '"' : '') + '>' + esc(label) + '</label>' + body + '</div>';
  const seg = (field, items) => '<div class="dr-seg" role="group">' + items.map(x =>
    '<button type="button" class="tb-btn' + (x.on ? ' on' : '') + '" data-f="' + field + '" data-v="' + esc(x.v) + '" aria-pressed="' + (x.on ? 'true' : 'false') + '">' + esc(x.label) + '</button>').join('') + '</div>';
  const txt = (id, fld, v) => '<input type="text" id="' + id + '" data-f="' + fld + '" autocomplete="off" spellcheck="false" placeholder="' + esc(t('dr.f.sym.ph')) + '" value="' + esc(v) + '">';
  const side = it.sidc[1], code = symCode(it.sidc), unit = symIsUnit(it.sidc), cur = symCatOf(code);
  const cat = symFind(SYM.categories, DR.symCat || (cur ? cur.v : 'unit')) || SYM.categories[0];
  let h = '<div class="ms-sh"><div class="sh-head"><b>' + esc(t(draft ? 'dr.sheet.draft' : 'dr.sheet', { g: t('dr.g.symbol') })) + '</b><button type="button" class="sh-x" data-dr="props" title="' + esc(t('dr.f.close')) +
    '" aria-label="' + esc(t('dr.f.close')) + '">×</button></div>';
  h += '<div class="dr-row2">' + f(t('dr.f.side'), '', seg('side', SYM.camps.map(c => ({ v: c.v, on: side === c.v, label: c[lg] })))) + '</div>';
  h += '<div class="dr-row2">' + f(t('dr.f.style'), '', seg('style', SYM.styles.map(x => ({ v: x.v, on: it.style === x.v, label: x[lg] })))) +
    f(t('dr.f.size'), '', seg('size', SYM.tailles.map(x => ({ v: x.v, on: it.size === x.v, label: x[lg] })))) + '</div>';
  const grid = '<div class="ms-cat">' + cat.symboles.map(x => {
    const sd = symSidc(side, x.code, '-');
    let svg = '';
    try { svg = symRender({ sidc: sd, style: it.style, name: '', formation: '' }, symSilOn() ? 30 : 26).svg; } catch (e) { svg = ''; }
    return '<button type="button" data-f="sym" data-v="' + x.code + '"' + (x.code === code ? ' class="on"' : '') + ' aria-pressed="' + (x.code === code ? 'true' : 'false') +
      '" title="' + esc(x[lg]) + '">' + svg + '<span>' + esc(x[lg]) + '</span></button>';
  }).join('') + '</div>';
  h += f(t('dr.f.symbol'), '', seg('cat', SYM.categories.map(c => ({ v: c.v, on: c.v === cat.v, label: c[lg] }))) + '<div style="height:6px"></div>' + grid);
  if (unit) h += f(t('dr.f.echelon'), '', seg('echelon', SYM.echelons.map(e => ({ v: e.v, on: it.sidc[11] === e.v, label: e[lg] }))));
  if (!draft && side === 'H' && thrNature(it.sidc)) h += f(t('dr.f.threat'), 'dr-f-threat', thrFieldHtml(it));       /* le système : un symbole existant, ennemi, SAM, AAA ou Radar */
  h += '<div class="dr-row2">' + f(t('dr.f.designation'), 'dr-f-name', txt('dr-f-name', 'name', it.name)) +
    (unit ? f(t('dr.f.formation'), 'dr-f-formation', txt('dr-f-formation', 'formation', it.formation)) : '') + '</div></div>';
  return h;
}

function drSheetHtml(it, draft) {
  if (it.type === 'symbol') return drSymSheetHtml(it, draft);
  const g = drGenre(it);
  const f = (label, id, body, cls) => '<div class="dr-f' + (cls ? ' ' + cls : '') + '"><label' + (id ? ' for="' + id + '"' : '') + '>' + esc(label) + '</label>' + body + '</div>';
  const col = it.type === 'text' ? it.fg : it.color;
  const seg = (field, items) => '<div class="dr-seg" role="group">' + items.map(x =>
    '<button type="button" class="tb-btn' + (x.on ? ' on' : '') + '" data-f="' + field + '" data-v="' + x.v + '" aria-pressed="' + (x.on ? 'true' : 'false') + '"' +
    (x.label ? ' title="' + esc(x.label) + '" aria-label="' + esc(x.label) + '"' : '') + '>' + x.html + '</button>').join('') + '</div>';
  const num = (id, fld, v) => '<input type="text" id="' + id + '" data-f="' + fld + '" inputmode="decimal" autocomplete="off" value="' + esc(decimal(String(v))) + '">';
  const txt = (id, fld, v, ph) => '<input type="text" id="' + id + '" data-f="' + fld + '" autocomplete="off" spellcheck="false" placeholder="' + esc(t(ph)) + '" value="' + esc(v) + '">';
  const step = (fld, v) => '<div class="mq-step" role="group">' +
    '<button type="button" class="tb-btn" data-f="' + fld + '" data-v="' + Math.max(1, v - 1) + '" title="' + esc(t('dr.step.dec')) + '" aria-label="' + esc(t('dr.step.dec')) + '">−</button>' +
    '<span>' + v + '</span>' +
    '<button type="button" class="tb-btn" data-f="' + fld + '" data-v="' + Math.min(DR_GRID_MAX, v + 1) + '" title="' + esc(t('dr.step.inc')) + '" aria-label="' + esc(t('dr.step.inc')) + '">+</button></div>';
  const yn = (field, on, yes, no) => seg(field, [{ v: '1', on: !!on, html: esc(t(yes)) }, { v: '0', on: !on, html: esc(t(no)) }]);   /* le « oui » d'abord */
  const alts = () => '<div class="dr-row2">' + f(t('dr.f.minAlt'), 'dr-f-minalt', txt('dr-f-minalt', 'minAlt', it.minAlt, 'dr.f.minAlt.ph')) +
    f(t('dr.f.alt'), 'dr-f-alt', txt('dr-f-alt', 'maxAlt', it.maxAlt, 'dr.f.maxAlt.ph')) + '</div>';
  let h = '<div class="sh-head"><b>' + esc(t(draft ? 'dr.sheet.draft' : 'dr.sheet', { g: t('dr.g.' + g) })) + '</b><button type="button" class="sh-x" data-dr="props" title="' + esc(t('dr.f.close')) +
    '" aria-label="' + esc(t('dr.f.close')) + '">×</button></div>';
  if (it.type === 'text') h += f(t('dr.f.text'), 'dr-f-text', '<input type="text" id="dr-f-text" data-f="text" autocomplete="off" spellcheck="false" value="' + esc(it.text) + '">');
  else h += f(t('dr.f.name'), 'dr-f-name', '<input type="text" id="dr-f-name" data-f="name" autocomplete="off" spellcheck="false" placeholder="' + esc(t('dr.f.unnamed')) + '" value="' + esc(it.name) + '">');
  h += f(t('dr.f.color'), '', '<div class="dr-sw" role="group">' + DR_COLORS.map(c =>
    '<button type="button" data-f="color" data-v="' + c + '" style="background:' + c + '" aria-label="' + c + '" aria-pressed="' + (col === c ? 'true' : 'false') + '"' + (col === c ? ' class="on"' : '') + '></button>').join('') + '</div>');
  if (it.type === 'circle') {
    h += '<div class="dr-row2">' + f(t('dr.f.radius'), 'dr-f-radius', num('dr-f-radius', 'radius', it.radiusNm)) +
      f(t('dr.f.alt'), 'dr-f-alt', '<input type="text" id="dr-f-alt" data-f="maxAlt" autocomplete="off" spellcheck="false" placeholder="' + esc(t('dr.f.alt.ph')) + '" value="' + esc(it.maxAlt) + '">') + '</div>';
  }
  if (it.type === 'orbit') {
    h += '<div class="dr-row2">' + f(t('dr.f.width'), 'dr-f-width', num('dr-f-width', 'width', it.widthNm)) +
      f(t('dr.f.turn'), '', yn('turn', it.clockwise, 'dr.turn.r', 'dr.turn.l'), 'mq-turn') + '</div>';
    h += '<div class="dr-row2">' + f(t('dr.f.mission'), 'dr-f-mission', txt('dr-f-mission', 'mission', it.kind, 'dr.f.mission.ph')) +
      f(t('dr.f.frq'), 'dr-f-frq', txt('dr-f-frq', 'frq', it.frq, 'dr.f.frq.ph')) + '</div>';
    h += alts();
  }
  if (it.type === 'box') {
    h += '<div class="dr-row2">' + f(t('dr.f.length'), 'dr-f-length', num('dr-f-length', 'length', it.lengthNm)) +
      f(t('dr.f.width'), 'dr-f-width', num('dr-f-width', 'width', it.widthNm)) + '</div>';
    h += '<div class="dr-row2">' + f(t('dr.f.gridH'), '', step('gridH', it.gridH)) + f(t('dr.f.gridV'), '', step('gridV', it.gridV)) + '</div>';
    h += '<div class="dr-row2">' + f(t('dr.f.grid'), '', yn('showGrid', it.showGrid, 'dr.grid.show', 'dr.grid.hide'), 'mq-gshow') +
      f(t('dr.f.fill'), '', seg('fill', [{ v: '0', on: !it.filled, html: esc(t('dr.f.none')) }, { v: '1', on: !!it.filled, html: esc(t('dr.f.filled')) }])) + '</div>';
    h += alts();
  }
  if (it.type === 'circle' || it.type === 'zone') {
    const dash = ['solid', 'dash', 'dot'].map(v => ({ v: v, on: it.dash === v, html: DR_DASH_SVG[v], label: t('dr.dash.' + v) }));
    let row = f(t('dr.f.line'), '', seg('dash', dash));
    if (g !== 'line') row += f(t('dr.f.fill'), '', seg('fill', [{ v: '0', on: !it.filled, html: esc(t('dr.f.none')) }, { v: '1', on: !!it.filled, html: esc(t('dr.f.filled')) }]), 'dr-f-in');
    h += '<div class="dr-row2">' + row + '</div>';
  }
  if (it.type === 'zone' && g === 'zone') {
    h += f(t('dr.f.shape'), '', seg('shape', [{ v: 'lines', on: it.kind !== 'curve', html: esc(t('dr.shape.lines')) }, { v: 'curve', on: it.kind === 'curve', html: esc(t('dr.shape.curve')) }]));
  }
  if (it.type === 'zone' && g === 'line') {
    const lt = it.kind === 'flot' ? 'flot' : (it.kind === 'corridor' ? 'corridor' : 'lines');
    let row = f(t('dr.f.type'), '', seg('ltype', [{ v: 'lines', on: lt === 'lines', html: esc(t('dr.lt.line')) }, { v: 'flot', on: lt === 'flot', html: esc(t('dr.lt.flot')) },
      { v: 'corridor', on: lt === 'corridor', html: esc(t('dr.lt.corridor')) }]));
    if (lt === 'corridor') row += f(t('dr.f.width'), 'dr-f-width', num('dr-f-width', 'width', it.widthNm), 'mq-cw');
    if (lt === 'flot') {
      const on = draft && DR.draft && DR.draft.flip;
      row += f(t('dr.f.enemy'), '', '<button type="button" class="tb-btn mq-flip' + (on ? ' on' : '') + '" data-f="flip" data-v="1"' + (draft ? ' aria-pressed="' + (on ? 'true' : 'false') + '"' : '') +
        '><span aria-hidden="true">⇄</span> ' + esc(t('dr.f.flip')) + '</button>', 'mq-cw');
    }
    h += '<div class="dr-row2">' + row + '</div>';
  }
  if (it.type === 'point') {
    h += f(t('dr.f.type'), 'dr-f-kind', '<select id="dr-f-kind" data-f="kind">' + CF_POINT_KINDS.concat(CF_POINT_KINDS_READ.indexOf(it.kind) !== -1 ? [it.kind] : []).map(k =>
      '<option value="' + k + '"' + (it.kind === k ? ' selected' : '') + '>' + esc(drKindLabel(k)) + '</option>').join('') + '</select>');
  }
  if (it.type === 'text') {
    h += f(t('dr.f.frame'), '', seg('frame', [{ v: '0', on: !it.filled, html: esc(t('dr.f.noBg')) }, { v: '1', on: !!it.filled, html: esc(t('dr.f.whiteBg')) }]));
  }
  return h;
}

/* Les listes de la fiche passent par la liste du module (tbmAttach) : le <select> reste, masqué ; la fiche se reconstruit, le
   rattachement se refait sur le <select> neuf, et une liste ouverte sur l'ancien se ferme avant qu'il ne disparaisse */
const DR_LIST_LABELS = { kind: 'dr.f.type', threat: 'dr.f.threat' };
function drSheetListClose() {
  const sh = $('dr-sheet');
  if (TBM.cur && sh && sh.contains(TBM.cur.sel)) tbmClose(false);
}
function drSheetLists() {
  $('dr-sheet').querySelectorAll('select[data-f]').forEach(sel => tbmAttach(sel, () => t(DR_LIST_LABELS[sel.dataset.f] || 'dr.f.type'), 'sheet'));
}

/* La fiche s'ouvre sur l'objet choisi (outil Choisir), ou, avec un outil de création, sur le brouillon de l'objet à venir : { it, draft } ou null */
function drSheetTarget() {
  const s = drSel();
  if (DR.tool === 'select') return s ? { it: s.it, draft: false } : null;
  return DR.draft ? { it: DR.draft.it, draft: true } : null;
}

/* La fiche « à venir » se pose d'après le message, mesuré : son bas à 6 px au-dessus du message, sa hauteur bornée à la place qui reste (carte + 10 px),
   160 px au moins (elle couvre alors le haut de la carte, jamais le message). La fiche d'un objet choisi garde sa place de feuille du bas. */
const DR_SHEET_GAP = 6, DR_SHEET_TOP = 10, DR_SHEET_MIN = 160;
function drPlaceSheet() {
  const sh = $('dr-sheet'), hint = $('dr-hint'), wrap = sh && sh.offsetParent;
  if (!sh || !hint) return;
  if (sh.hidden || !sh.classList.contains('mq-draft') || hint.hidden || !wrap) { sh.style.bottom = ''; sh.style.maxHeight = ''; return; }
  const w = wrap.getBoundingClientRect(), h = hint.getBoundingClientRect();
  const top = w.top + wrap.clientTop, base = h.top - DR_SHEET_GAP;
  sh.style.bottom = Math.round((top + wrap.clientHeight) - base) + 'px';
  sh.style.maxHeight = Math.max(DR_SHEET_MIN, Math.floor(base - (top + DR_SHEET_TOP))) + 'px';
}
let drSheetRo = null;
function drWatchSheet() {
  if (drSheetRo || !window.ResizeObserver) return;
  drSheetRo = new ResizeObserver(() => drPlaceSheet());
  drSheetRo.observe($('dr-hint')); drSheetRo.observe($('dr-sheet')); drSheetRo.observe($('dr-sheet').parentNode);
}

function drRenderSheet(force) {
  const sh = $('dr-sheet'), tg = drSheetTarget();
  if (!DR.sheet || !tg) { drSheetListClose(); sh.hidden = true; sh.classList.remove('mq-draft'); DR.sheetKey = ''; drPlaceSheet(); return; }
  const key = (tg.draft ? 'draft/' + DR.draft.n : DR.sel.lid + '/' + DR.sel.id) + '/' + CURRENT_LANG;
  sh.hidden = false;
  sh.classList.toggle('mq-draft', tg.draft);
  if (key !== DR.sheetKey) DR.symCat = null;                                  /* une autre fiche : la catégorie affichée redevient celle du symbole */
  if (key !== DR.sheetKey || force) { drSheetListClose(); DR.sheetKey = key; sh.innerHTML = drSheetHtml(tg.it, tg.draft); drSheetLists(); }
  drWatchSheet();
  drPlaceSheet();
}

/* Tout ce que montre le mode, remis d'aplomb */
function drSyncUi() {
  if (!drOn() || !$('dr-ui')) return;
  const s = drSel();
  if (DR.sel && !s) { DR.sel = null; DR.vtx = -1; DR.sheet = false; }
  if (DR.sheet && !drSheetTarget()) DR.sheet = false;
  if (DR.vtx >= 0 && (!s || !s.it.points || DR.vtx >= s.it.points.length)) DR.vtx = -1;
  drRenderBar();
  drRenderHint();
  drRenderPop();
  drRenderSheet(false);
  drPlaceSheet();
  drFreeApply();
}

/* Les champs numériques de la fiche : leur champ de l'objet */
const DR_NUM_F = { radius: 'radiusNm', length: 'lengthNm', width: 'widthNm' };

/* Un réglage posé sur un objet (le choisi, un neuf, ou le brouillon) ; false s'il ne le concerne pas ou s'il est illisible */
function drSetField(it, f, v) {
  const ty = it.type, ob = ty === 'orbit' || ty === 'box';
  if (f === 'name') { if (ty === 'text') return false; it.name = v; }
  else if (f === 'text') { if (ty !== 'text') return false; it.text = v; }
  else if (f === 'maxAlt') { if (ty !== 'circle' && !ob) return false; it.maxAlt = v; }
  else if (f === 'minAlt') { if (!ob) return false; it.minAlt = v; }
  else if (f === 'frq') { if (ty !== 'orbit') return false; it.frq = v; }
  else if (f === 'mission') { if (!ob) return false; it.kind = v; }
  else if (f === 'radius' || f === 'length' || f === 'width') {
    const n = readNum(v);
    if (n == null || !(n > 0)) return false;
    if (f === 'radius' && ty === 'circle') it.radiusNm = Math.min(n, 100000);
    else if (f === 'length' && ty === 'box') it.lengthNm = Math.min(n, 100000);
    else if (f === 'width' && (ty === 'box' || ty === 'orbit' || ty === 'zone')) it.widthNm = Math.min(n, ty === 'box' ? 100000 : 1000);
    else return false;
  } else if (f === 'color') { if (ty === 'text') it.fg = v; else it.color = v; DR.color = v; }
  else if (f === 'dash') it.dash = v;
  else if (f === 'fill' || f === 'frame') it.filled = v === '1';
  else if (f === 'kind') { if (CF_POINT_KINDS.indexOf(v) !== -1) it.kind = v; }
  else if (f === 'turn') { if (ty !== 'orbit') return false; it.clockwise = v === '1'; }
  else if (f === 'showGrid') { if (ty !== 'box') return false; it.showGrid = v === '1'; }
  else if (f === 'gridH' || f === 'gridV') {
    if (ty !== 'box') return false;
    it[f] = Math.max(1, Math.min(DR_GRID_MAX, Math.round(Number(v)) || 1));
  } else if (f === 'shape') {
    if (ty !== 'zone') return false;
    it.kind = v === 'curve' ? 'curve' : 'lines';
    if (it.kind === 'lines') it.closed = true;
  } else if (f === 'ltype') {
    if (ty !== 'zone') return false;
    it.kind = v === 'flot' ? 'flot' : (v === 'corridor' ? 'corridor' : 'lines');
    it.closed = false;
    it.filled = it.kind === 'corridor';
    if (it.kind === 'corridor' && !(it.widthNm > 0)) it.widthNm = 5;
  } else if (f === 'threat') {
    if (ty !== 'symbol') return false;
    if (v === '') delete it.threat;
    else if (typeof v === 'string' && THR_ID_RE.test(v)) it.threat = v;
    else return false;
  } else if (f === 'side' || f === 'style' || f === 'size' || f === 'sym' || f === 'echelon' || f === 'formation') {
    if (ty !== 'symbol') return false;
    return symSet(it, f, v);
  } else return false;
  return true;
}

/* Un réglage de la fiche : sur un objet il s'applique et s'enregistre aussitôt ; sur le brouillon il se retient (rien ne s'enregistre) */
function drApply(tg, f, v) {
  const it = tg.it;
  if (f === 'flip') { drFlip(tg); return; }
  if (f === 'cat') { DR.symCat = v; return; }                    /* la catégorie affichée dans la fiche d'un symbole : rien ne change au symbole */
  if (!drSetField(it, f, v)) return;
  if (tg.draft) {
    DR.draft.vals[f] = v;
    drBuildPreview();
    return;
  }
  if (it.type === 'symbol' && it.id === DR.symId) drSymRemember(it);
  if (f === 'threat') thrInfoRefresh(it);
  persistLayers();
  drawLayers();
  drContour();
  drPlaceHandles();
  drRlab();
  drRenderBar();
}

/* ⇄ Inverser : l'ordre des sommets d'un FLOT se renverse (les festons changent de côté) ; sur le brouillon, au moment de la création */
function drFlip(tg) {
  if (tg.draft) { DR.draft.flip = !DR.draft.flip; return; }
  if (tg.it.type !== 'zone') return;
  tg.it.points = tg.it.points.slice().reverse();
  if (Array.isArray(tg.it.labels)) tg.it.labels = tg.it.labels.slice().reverse();       /* les noms suivent leurs sommets */
  DR.vtx = -1;
  drChanged();
}

/* À la création : seuls les réglages changés dans la fiche « à venir » passent à l'objet ; la géométrie vient des touchers */
function drNewDraft(tool) {
  const z = { lat: 0, lng: 0 }, p = [[0, 0], [0, 0], [0, 0]];
  let it;
  if (tool === 'circle') it = drNewCircle(z);
  else if (tool === 'zone') it = drNewZone(p, true);
  else if (tool === 'line') it = drNewZone(p, false);
  else if (tool === 'point') { it = drNewPoint(z); it.name = ''; }
  else if (tool === 'text') it = drNewText(z);
  else if (tool === 'orbit') it = drNewOrbit([0, 0], [0, 0.1]);
  else if (tool === 'symbol') it = drNewSymbol(z);
  else it = drNewBox([0, 0], [0, 0.1]);
  return { n: ++DR.draftN, tool: tool, it: it, vals: {}, flip: false };
}

function drApplyDraft(it) {
  const d = DR.draft;
  if (!d) return;
  if (it.type === 'symbol') {                                            /* les réglages d'un symbole se tiennent : le brouillon fait foi */
    ['sidc', 'style', 'size', 'name', 'formation'].forEach(k => { it[k] = d.it[k]; });
    return;
  }
  Object.keys(d.vals).forEach(f => {
    if (f === 'length') return;                                          /* la longueur d'une boîte vient des touchers */
    if (f === 'name' && it.type === 'point' && !hasText(d.vals[f])) return;      /* un point garde « PT {n} » sauf nom saisi */
    drSetField(it, f, d.vals[f]);
  });
  if (d.flip && it.type === 'zone') it.points = it.points.slice().reverse();
}

function drCopy() {
  const s = drSel();
  if (!s) return;
  const z = map.getZoom(), c = JSON.parse(JSON.stringify(s.it));
  const sh = (la, lo) => drLL(map.unproject(map.project(L.latLng(la, lo), z).add([DR_COPY_PX, DR_COPY_PX]), z));
  c.id = cfRandId();
  if (c.type === 'zone') c.points = c.points.map(p => sh(p[0], p[1]));
  else {
    const a = sh(c.lat, c.lon);
    c.lat = a[0]; c.lon = a[1];
    if (c.type === 'orbit') { const b = sh(c.lat2, c.lon2); c.lat2 = b[0]; c.lon2 = b[1]; }
  }
  s.l.items.push(c);
  persistLayers();
  renderLayers();
  drawLayers();
  drSelect(s.l.id, c.id);
}

async function drDelete() {
  const s0 = drSel();
  if (!s0) return;
  const name = hasText(s0.it.name) ? s0.it.name : t('dr.g.' + drGenre(s0.it));
  if (!(await askConfirm({ title: t('dr.confirmDel.title', { name: name }), text: t('dr.confirmDel.text'), verb: t('ui.verb.delete'), danger: true }))) return;
  const s = drSel();
  if (!s || s.it !== s0.it) return;
  s.l.items = s.l.items.filter(x => x !== s.it);
  persistLayers();
  renderLayers();
  drawLayers();
  drDeselect();
}

/* « Sommet » : retire le sommet choisi, sauf sous 3 sommets (zone) ou 2 (ligne) */
function drRemoveVertex() {
  const s = drSel();
  if (!s || s.it.type !== 'zone' || DR.vtx < 0) return;
  const min = drIsArea(s.it) ? 3 : 2;
  if (s.it.points.length <= min) { showToast(t('dr.t.min', { n: min }), { type: 'err' }); return; }
  s.it.points.splice(DR.vtx, 1);
  delete s.it.labels;
  DR.vtx = -1;
  drChanged();
}

/* Les calques : « + Calque » et « Copier pour dessiner » */
function drNewLayer() {
  const inp = $('dr-ly-name');
  const name = inp.value.trim().slice(0, 40) || drFreeName();
  drMakeLayer(name);
  inp.value = '';
  DR.menu = false;
  persistLayers();
  renderLayers();
  drawLayers();
  drSyncUi();
}

function drCopyLayer(src) {
  if (!src) return;
  const name = t('dr.menu.copyName', { name: src.name });
  const l = { id: cfRandId(), name: name, visible: true, source: { kind: 'drawn', file: '' },
    items: src.items.map(it => Object.assign(JSON.parse(JSON.stringify(it)), { id: cfRandId() })) };
  CF_LAYERS.push(l);
  DR.layerId = l.id;
  DR.menu = false;
  persistLayers();
  renderLayers();
  drawLayers();
  showToast(t('dr.t.created', { name: name }));
  drSyncUi();
}

/* Les calques ont changé (visibilité, retrait, import) : le calque actif et la sélection se revalident */
function drAfterLayers() {
  if (!drOn()) return;
  if (DR.layerId && !drLayer()) DR.layerId = null;
  if (DR.sel && !drSel()) { DR.sel = null; DR.vtx = -1; DR.sheet = false; }
  drBuildHandles();
  drContour();
  drSyncUi();
}

function drEnter() {
  DR.draft = null; DR.lab = null;
  DR.tool = 'select'; DR.build = null; DR.sel = null; DR.vtx = -1; DR.sheet = false; DR.menu = false;
  if (!drLayer()) { const l = drDrawn()[0]; DR.layerId = l ? l.id : null; }
  map.getContainer().classList.add('rp-drawing');
  $('dr-ui').hidden = false;
  spFull('dr', true);       /* la carte en grand : le panneau, la poignée et la barre d'onglets se cachent jusqu'à la sortie du dessin */
  drSyncUi();
}

function drExit() {
  drFreeAbort();
  if (DR.build) { drFinish(true); DR.build = null; }       /* assez de sommets : elle se termine ; sinon elle s'abandonne sans rien écrire */
  DR.tool = 'select'; DR.sel = null; DR.vtx = -1; DR.sheet = false; DR.menu = false; DR.draft = null; DR.lab = null;
  drClearPreview();
  drBuildHandles();
  drContour();
  drRlab();
  map.getContainer().classList.remove('rp-drawing');
  drFreeApply();          /* le déplacement de la carte revient */
  drSheetListClose();
  $('dr-ui').hidden = true;
  $('dr-sheet').hidden = true;
  $('dr-pop').hidden = true;
  spFull('dr', false);
}

function drOnZoom() {
  if (!drOn()) return;
  drBuildPreview();
  drBuildHandles();
  drContour();
}

/* ---- La main levée : un trait glissé sur la carte devient une ligne ordinaire ---- */
/* Elle est en vigueur : mode Dessin, outil Ligne, la bascule allumée, aucun objet choisi, aucun sommet posé, aucune fenêtre ni menu des calques ouverts (la recherche comprise) */
function drFreeActive() {
  return drOn() && DR.tool === 'line' && DR.free && !drSel() && !(DR.build && DR.build.pts.length) && !DR.menu && !SR.open && !RT_MODALS.some(rtVisible) && !uiModalsOpen().length;
}

/* Pose l'état : en vigueur, la carte ne se déplace plus d'un doigt (touch-action: none, que Leaflet retire avec le déplacement) ; sinon le déplacement revient */
function drFreeApply() {
  if (!map) return;
  const on = drFreeActive();
  map.getContainer().classList.toggle('rp-freehand', on);
  if (on && map.dragging.enabled()) map.dragging.disable();
  else if (!on && !map.dragging.enabled()) map.dragging.enable();
  if (!on) drFreeAbort();
}

/* Le trait en cours s'abandonne : rien n'est créé */
function drFreeAbort() {
  const s = DR.stroke;
  if (!s) return;
  DR.stroke = null;
  if (s.poly) map.removeLayer(s.poly);
  try { map.getContainer().releasePointerCapture(s.id); } catch (x) { /* ignore */ }
}

function drFreeDown(e) {
  if (!map || !drOn()) return;
  if (DR.stroke) {
    if (e.pointerId !== DR.stroke.id) { drFreeAbort(); return; }       /* un autre pointeur pendant le trait l'annule : le pincement et le déplacement à deux doigts sont ceux de Leaflet */
    drFreeAbort();                                                      /* le même pointeur : le trait précédent est resté ouvert (un pointerup perdu) ; il s'abandonne, le nouveau commence */
  }
  drFreeApply();           /* l'état à jour : une fenêtre a pu s'ouvrir ou se fermer sans passer par le dessin */
  if (!drFreeActive() || !e.isPrimary || (e.pointerType === 'mouse' && e.button !== 0)) return;
  if (e.target && e.target.closest && e.target.closest('.leaflet-control, .dr-ui, .dr-sheet, .leaflet-marker-icon, .leaflet-popup')) return;
  const p = map.mouseEventToLayerPoint(e);
  DR.stroke = { id: e.pointerId, pts: [[p.x, p.y]], poly: null };
  try { map.getContainer().setPointerCapture(e.pointerId); } catch (x) { /* ignore */ }
}

function drFreeMove(e) {
  const s = DR.stroke;
  if (!s || e.pointerId !== s.id) return;
  if (e.pointerType === 'mouse' && !(e.buttons & 1)) { drFreeAbort(); return; }       /* le bouton gauche est relâché sans que le pointerup soit arrivé : le trait s'abandonne */
  const p = map.mouseEventToLayerPoint(e), ll = map.layerPointToLatLng(p);
  s.pts.push([p.x, p.y]);
  if (!s.poly) s.poly = L.polyline([map.layerPointToLatLng(L.point(s.pts[0][0], s.pts[0][1]))], drPreviewStyle()).addTo(map);
  s.poly.addLatLng(ll);
}

function drFreeUp(e) {
  const s = DR.stroke;
  if (!s || e.pointerId !== s.id) return;
  const p = map.mouseEventToLayerPoint(e);
  s.pts.push([p.x, p.y]);
  const pts = s.pts;
  drFreeAbort();
  if (rfhReach(pts) < RFH_TAP_PX) return;           /* sous 8 px de son départ : un toucher, rien ne se crée */
  const keep = rfhStroke(pts).idx.map(i => drLL(map.layerPointToLatLng(L.point(pts[i][0], pts[i][1]))));
  if (keep.length < 2 || keep.every(q => q[0] === keep[0][0] && q[1] === keep[0][1])) return;
  drAdd(drNewZone(keep, false), true);
}

/* La capture du pointeur perdue (un menu contextuel, une autre fenêtre) : le trait s'abandonne, sauf si le pointeur est de nouveau capturé (un trait neuf du même pointeur) */
function drFreeLost(e) {
  if (DR.stroke && e.pointerId === DR.stroke.id && !map.getContainer().hasPointerCapture(e.pointerId)) drFreeAbort();
}

function drFreeCancel(e) {
  if (DR.stroke && e.pointerId === DR.stroke.id) drFreeAbort();
}

function drOnClick(ev) {
  const b = ev.target.closest ? ev.target.closest('[data-dr]') : null;
  if (!b) return;
  const a = b.dataset.dr;
  if (a === 'chip') { DR.menu = !DR.menu; drSyncUi(); }
  else if (a === 'tool') drSetTool(b.dataset.tool);
  else if (a === 'layer') { DR.layerId = b.dataset.id; DR.menu = false; drSyncUi(); }
  else if (a === 'copylayer') drCopyLayer(CF_LAYERS.find(l => l.id === b.dataset.id));
  else if (a === 'newlayer') drNewLayer();
  else if (a === 'undo') { if (DR.build) { DR.build.pts.pop(); drBuildRefresh(); } }
  else if (a === 'finish') drFinish(false);
  else if (a === 'cancel') drCancel();
  else if (a === 'free') { DR.free = !DR.free; drSyncUi(); }
  else if (a === 'vtx') drRemoveVertex();
  else if (a === 'props') { if (drSheetTarget()) { DR.sheet = !DR.sheet; DR.sheetKey = ''; drSyncUi(); } }
  else if (a === 'dup') drCopy();
  else if (a === 'del') drDelete();
  else if (a === 'ok') drDeselect();
}

function drOnSheet(ev) {
  const tg = drSheetTarget();
  if (!tg) return;
  if (ev.type === 'click') {
    const b = ev.target.closest ? ev.target.closest('button[data-f]') : null;
    if (!b) return;
    drApply(tg, b.dataset.f, b.dataset.v);
    drRenderSheet(true);
  } else {
    const el = ev.target;
    if (!el || !el.dataset || !el.dataset.f) return;
    if (ev.type === 'change' && DR_NUM_F[el.dataset.f]) { el.value = decimal(String(tg.it[DR_NUM_F[el.dataset.f]])); return; }
    if (ev.type === 'input' && el.tagName === 'SELECT') return;
    if (ev.type === 'change' && el.tagName !== 'SELECT') return;
    drApply(tg, el.dataset.f, el.value);
  }
}

function drInit() {
  const ui = $('dr-ui'), sh = $('dr-sheet');
  /* Rien de ce qui est touché dans la barre, le message, le menu ou la fiche n'atteint la carte */
  [ui, sh].forEach(el => {
    ['click', 'dblclick', 'mousedown', 'mouseup', 'touchstart', 'pointerdown', 'contextmenu', 'wheel'].forEach(n =>
      el.addEventListener(n, e => { e.stopPropagation(); }, { passive: n === 'wheel' || n === 'touchstart' }));
  });
  ui.addEventListener('click', drOnClick);
  sh.addEventListener('click', ev => { if (ev.target.closest && ev.target.closest('[data-dr]')) drOnClick(ev); else drOnSheet(ev); });
  sh.addEventListener('input', drOnSheet);
  sh.addEventListener('change', drOnSheet);
  $('dr-ly-name').addEventListener('keydown', ev => {
    ev.stopPropagation();
    if (ev.key === 'Enter') { ev.preventDefault(); drNewLayer(); }
  });
  $('dr-pop').addEventListener('keydown', ev => {
    const row = ev.target.closest ? ev.target.closest('.dr-ly[data-dr="layer"]') : null;
    if (row && (ev.key === 'Enter' || ev.key === ' ')) { ev.preventDefault(); DR.layerId = row.dataset.id; DR.menu = false; drSyncUi(); }
  });
  map.on('zoomend', drOnZoom);
  map.on('zoomstart', drFreeAbort);       /* la molette pendant un trait : les points ne sont plus à l'échelle du trait, il s'annule */
  const mc = map.getContainer();
  mc.addEventListener('pointerdown', drFreeDown, true);
  mc.addEventListener('pointermove', drFreeMove);
  mc.addEventListener('pointerup', drFreeUp);
  mc.addEventListener('pointercancel', drFreeCancel);
  mc.addEventListener('lostpointercapture', drFreeLost);
  document.addEventListener('keydown', ev => {
    if (ev.key !== 'Escape' || ev.defaultPrevented || !drOn() || SR.open || RT_MODALS.some(rtVisible) || uiModalsOpen().length) return;       /* une fenêtre de suite ouverte (la question de « Supprimer » comprise) : Échap ne regarde qu'elle */
    if (DR.stroke) drFreeAbort();                          /* Échap pendant un trait : il s'annule, rien ne se crée */
    else if (DR.menu) { DR.menu = false; drSyncUi(); }
    else if (DR.build || DR.tool !== 'select') drCancel();
    else if (DR.sheet && drSel()) { DR.sheet = false; drSyncUi(); }
    else if (drSel()) drDeselect();
  });
}

/* ============= LA SÉPARATION CARTE / PANNEAU (sous 1 024 px de large) =============
   La carte reste fixe dans toutes les orientations (la page ne défile jamais, le panneau défile seul) ; de haut en bas : la carte, la poignée, le panneau, la barre d'onglets du bas.
   H est la place entre le haut du contenu (#app : sous la barre du haut et la ligne de la mission d'HQ) et le haut de la barre d'onglets, moins la poignée. Départ : la carte prend 52 % de H ;
   les bornes se comptent sur ce même H : au moins le plus grand de 220 px (140 en paysage) et de 25 % de H, au plus 85 % de H ; le départ est borné de même. Deux mémoires : en portrait (sous 1 024 px
   de large, à partir de 600 px de haut ou toute fenêtre plus haute que large : le clavier virtuel ne la fait pas changer de mémoire) la clé rp_split_v1 ; en paysage bas la clé rp_split_land_v1.
   Pendant le clavier de l'écran (un champ de saisie a le focus et la fenêtre visible a perdu plus de 120 px : la détection est celle du bloc commun, UIKB ; la barre d'onglets se cache), rien n'est écrit en mémoire ;
   H' est la place entre le haut de #app et le bas de la fenêtre visible, poignée déduite : sur un champ du panneau, la carte prend min(sa borne basse, H' − 100), jamais moins de 60 px (le panneau garde 100 px
   si la fenêtre le permet) ; sur un champ de la carte (la recherche de la loupe), toute la hauteur H', le panneau à 0 ; quand le clavier se ferme, la hauteur gardée revient.
   Glisser la poignée ou la toucher deux fois pendant le clavier ne change pas la hauteur gardée (la carte bouge à l'écran, rien n'est écrit). */
const KEY_SPLIT = 'rp_split_v1';
const KEY_SPLIT_LAND = 'rp_split_land_v1';
const SP_MIN = 220, SP_MIN_LAND = 140, SP_MIN_F = 0.25, SP_MAX_F = 0.85, SP_DEF_F = 0.52, SP_STEP = 40, SP_DBL_MS = 350, SP_KB_PANEL = 100, SP_KB_MIN = 60;
function spTopbar() { const a = document.getElementById('app'); return (a && a.getBoundingClientRect().top) || 60; }   /* le haut du contenu, lu sur le contenu : la barre (60 px) et, quand elle est là, la ligne de la mission d'HQ (--mp-top) */
const SP_PORTRAIT_MQ = '(max-width: 1023.98px) and ((min-height: 600px) or (orientation: portrait))';
const SP = { view: null, hold: null, away: false, el: null, wrap: null, mq: null, port: null, h: null, hl: null, drag: null, raf: 0, want: 0, last: 0, full: {}, in: false, iw: 0, ph: null, tab: 'route', stale: false, onSize: null };
const RP_PHONE_MQ = '(max-width: 719.98px)';
/* Au téléphone, les onglets une fois posés : la carte ou le panneau, jamais les deux */
function rpPhone() { return !!SP.ph && SP.ph.matches && !!document.body.dataset.activeTab; }
function spStale() { if (rpPhone() && !$('map').clientWidth) SP.stale = true; }
/* La vue rendue ; au téléphone, à 0,5 px près : sans reset, Leaflet tronque le décalage au pixel */
function spView(c, z) {
  map.setView(c, z, { animate: false });
  if (rpPhone() && map.project(map.getCenter(), z).distanceTo(map.project(c, z)) > 0.5) map.setView(c, z, { animate: false, reset: true });
}

function spLand() { return !SP.port.matches; }
function spGet() { return spLand() ? SP.hl : SP.h; }
function spPut(h) { if (spLand()) SP.hl = h; else SP.h = h; }
function spPlace() {      /* H : #app va du haut du contenu au haut de la barre d'onglets ; on retire la poignée */
  const a = document.getElementById('app');
  return Math.max(0, (a ? a.getBoundingClientRect().height : window.innerHeight - spTopbar()) - (SP.el ? SP.el.getBoundingClientRect().height : 0));
}
function spBounds() {
  const H = spPlace();
  return [Math.max(spLand() ? SP_MIN_LAND : SP_MIN, SP_MIN_F * H), SP_MAX_F * H];
}
function spClamp(h) { const b = spBounds(); return Math.max(b[0], Math.min(b[1], h)); }
function spHeight() { return SP.wrap.getBoundingClientRect().height; }

function spResize() { if (map && mapCreated) map.invalidateSize({ animate: false, pan: false }); }

function spApply(h) {
  SP.wrap.style.height = h + 'px';
  SP.wrap.style.minHeight = '0';
  spResize();
}

function spClear() {
  if (!SP.wrap.style.height && !SP.wrap.style.minHeight) return;
  SP.wrap.style.height = '';
  SP.wrap.style.minHeight = '';
  spResize();
}

function spKey() { return spLand() ? KEY_SPLIT_LAND : KEY_SPLIT; }
function spSave() { try { localStorage.setItem(spKey(), String(Math.round(spGet()))); } catch (e) { /* stockage indisponible */ } }
function spForget() { try { localStorage.removeItem(spKey()); } catch (e) { /* stockage indisponible */ } }
function spLoad(key) {
  try {
    const raw = localStorage.getItem(key);
    const n = raw == null ? NaN : Number(raw);
    if (isFinite(n) && n > 0) return n;
  } catch (e) { /* stockage indisponible */ }
  return null;
}

/* Le clavier de l'écran est ouvert (bloc commun) et le champ qui a le focus est dans le panneau ('panel') ou dans la carte ('map') ; sinon '' (une fenêtre, par exemple : la mise en page ne change pas) */
function spKbKind() {
  if (!UIKB.on) return '';
  const a = document.activeElement;
  if (!a || !a.closest) return '';
  return a.closest('.mapwrap') ? 'map' : a.closest('#panel') ? 'panel' : '';
}

/* Sous 1 024 px : la hauteur retenue de la mise en page courante, bornée, ou le partage de départ (52 % de H, borné) ; clavier ouvert : voir plus haut, rien en mémoire ; au-dessus : celle de la base */
function spSync() {
  if (!SP.el) return;
  if (SP.mq.matches) spAway();       /* la carte est cachée par le shell : sa vue est mise de côté avant que spApply ne l'invalide à 0 × 0 */
  /* Le partage commence ou finit, ou la tablette tourne sans le quitter (la largeur de la fenêtre change ; le RP visible ou caché), ou la fenêtre passe 1 024 px : la carte prend sa nouvelle taille par le haut gauche, et son centre glisserait ; la vue d'avant (centre et zoom) revient, à 1 px près.
     Sans rotation, ni la poignée, ni les flèches, ni le clavier de l'écran ne passent par là : ils gardent le coin haut gauche. */
  const iw = window.innerWidth, into = SP.mq.matches !== SP.in || (SP.mq.matches && iw !== SP.iw);       /* dans le partage, une rotation change la largeur de la fenêtre (1 024 × 768 ↔ 768 × 1 024 reste dans la même disposition) ; le clavier de l'écran ne change que la hauteur */
  SP.in = SP.mq.matches; SP.iw = iw;
  const keep = into && map && mapCreated && spSized() ? { c: map.getCenter(), z: map.getZoom() } : null;
  const h = spGet(), kb = SP.mq.matches ? spKbKind() : '';
  const full = (SP.mq.matches && !!(SP.full.exp || SP.full.dr)) || !!SP.full.user;     /* la carte en grand : le cadre d'export ou le dessin est ouvert (sous 1 024 px seulement), ou le bouton sous la loupe (toutes les largeurs) */
  document.body.classList.toggle('rp-mapfull', full);
  document.body.classList.toggle('rp-mapfull-exp', full && SP.mq.matches && !!SP.full.exp);       /* sous 1 024 px seulement : au-delà, l'export ouvert pendant la carte pleine se place comme sans elle */
  document.body.classList.toggle('rp-kbmap', kb === 'map');         /* champ de la carte : le panneau est à 0 (sa marge intérieure ne le laisserait pas à moins de 20 px) */
  if (rpPhone()) { if (document.body.dataset.activeTab === 'map' && spPlace() > 0) spApply(spPlace()); }       /* toute la place sur la Carte ; cachée, Leaflet n'est pas touché */
  else if (kb === 'map') spApply(spPlace());
  else if (kb === 'panel') spApply(Math.max(SP_KB_MIN, Math.min(spBounds()[0], spPlace() - SP_KB_PANEL)));
  else if (full && SP.mq.matches) spApply(spPlace());                /* toute la hauteur : la poignée et la barre d'onglets sont cachées, rien n'est écrit (ni rp_split_v1 ni rp_split_land_v1) ; à la fermeture, la hauteur gardée revient */
  else if (SP.mq.matches) spApply(spClamp(h != null ? h : SP_DEF_F * spPlace()));
  else spClear();
  if (keep && !pendingView && spSized() && map.getZoom() === keep.z && map.project(map.getCenter(), keep.z).distanceTo(map.project(keep.c, keep.z)) > 0.5) map.setView(keep.c, keep.z, { animate: false });       /* une vue demandée pendant l'absence (pendingView) gagne */
}

/* La poignée entre le panneau et la carte (cols_block.py), à partir de 1 024 px : la carte change de largeur, elle garde son centre et son zoom. Pendant un glissé, les vues d'une même rafale partent de la vue
   du début (elle est reprise après 300 ms sans changement) : l'arrondi de Leaflet ne dérive pas. Sous 1 024 px la poignée n'existe pas : rien à faire. */
const RPC = { view: null, timer: 0 };
function rpColsWidth(w, changed) {
  if (changed === false || !map || !mapCreated || (SP.mq && SP.mq.matches)) return;      /* retour d'une absence à la même largeur : la carte n'a rien à refaire (le shell et onSize rendent la vue) */
  if (!RPC.view && spSized()) RPC.view = { c: map.getCenter(), z: map.getZoom() };
  clearTimeout(RPC.timer);
  RPC.timer = setTimeout(() => { RPC.view = null; }, 300);
  const v = RPC.view;
  spResize();
  if (v && spSized() && !pendingView) map.setView(v.c, v.z, { animate: false });
}

/* Le champ du panneau qui a le focus pendant le clavier est amené dans la partie visible du panneau */
/* La carte en grand pendant le cadre d'export (why = 'exp') et le dessin (why = 'dr') : un drapeau en mémoire, jamais écrit ; spSync fait le reste */
function spSized() { const w = $('map'); return mapSized() && !!w && w.clientWidth > 0 && w.clientHeight > 0; }
/* Un autre outil passe au premier plan du shell : la carte tombe à 0 × 0 et le plancher de spBounds se pose sur une carte que Leaflet ne peut plus lire. La dernière vue vue (SP.view, rafraîchie à chaque moveend
   tant que la carte a une taille) est mise de côté, et onSize la rend au retour, la hauteur du partage refaite d'abord ; une vue demandée entre-temps (pendingView) gagne. Rien n'est écrit. */
function spAway() { const w = $('map'); if (map && mapCreated && w && !(w.clientWidth > 0 && w.clientHeight > 0)) { SP.away = true; if (!SP.hold) SP.hold = SP.view; } }       /* la taille lue sur le conteneur : celle que Leaflet garde en mémoire est encore 0 × 0 au retour, avant invalidateSize */
function spFull(why, on) {
  const ok = !!(map && mapCreated), sized = ok && spSized();
  const v = sized ? { c: map.getCenter(), z: map.getZoom() } : null, s0 = sized ? map.getSize() : null;      /* lu juste avant spSync, sur une carte qui a une taille */
  if (ok && !sized) { SP.away = true; if (!SP.hold) SP.hold = SP.view; }       /* carte cachée : la dernière vue vue est mise de côté avant spSync, dont le moveend (carte revenue à sa taille) la déplacerait */
  if (on) SP.full[why] = true; else delete SP.full[why];
  spSync();
  rpFullSync();
  if (sized && !SP.mq.matches) spResize();       /* à partir de 1 024 px, spSync ne rend pas sa taille à la carte (la grille seule a changé) : Leaflet la relit ici, et le centre et le zoom d'avant reviennent plus bas */
  if (!ok) return;
  if (!sized || !spSized()) { SP.away = true; if (!SP.hold) SP.hold = SP.view; return; }       /* carte cachée par le shell : rien lu, rien en attente ; on note seulement le changement (onSize en tient compte au retour de la taille) */
  const s1 = map.getSize();
  if (s1.x !== s0.x || s1.y !== s0.y) map.setView(v.c, v.z, { animate: false });       /* la carte change de hauteur : le centre et le zoom d'avant reviennent tout de suite */
}

function spKbReveal() {
  if (spKbKind() !== 'panel') return;
  const a = document.activeElement, go = () => { try { a.scrollIntoView({ block: 'center', inline: 'nearest' }); } catch (e) { /* ignore */ } };
  go(); setTimeout(go, 60);
}
function spKbSync() { uiKbCheck(); spSync(); spKbReveal(); }

function spSet(h) {
  spPut(Math.round(spClamp(h)));
  spApply(spGet());
  spSave();
}

function spReset() {      /* le partage de départ, la mémoire de cette orientation effacée */
  spPut(null);
  spForget();
  spSync();
}

function spInit() {
  SP.el = $('rp-split');
  SP.wrap = document.querySelector('.mapwrap');
  if (!SP.el || !SP.wrap) return;
  SP.mq = window.matchMedia('(max-width: 1023.98px)');
  SP.in = SP.mq.matches;
  SP.port = window.matchMedia(SP_PORTRAIT_MQ);
  SP.ph = rpProfileMM() ? null : window.matchMedia(RP_PHONE_MQ);       /* une page de profil n'a pas de barre d'onglets : pas de Carte */
  SP.iw = window.innerWidth;
  SP.h = spLoad(KEY_SPLIT);
  SP.hl = spLoad(KEY_SPLIT_LAND);
  const flush = () => {
    if (SP.raf) { cancelAnimationFrame(SP.raf); SP.raf = 0; }
    if (SP.drag) spApply(SP.want);
  };
  SP.el.addEventListener('pointerdown', e => {
    if (e.pointerType === 'mouse' && e.button !== 0) return;
    SP.drag = { id: e.pointerId, y0: e.clientY, h0: spHeight(), moved: false, kb: UIKB.on };
    SP.want = SP.drag.h0;
    try { SP.el.setPointerCapture(e.pointerId); } catch (x) { /* ignore */ }
    SP.el.classList.add('on');
  });
  SP.el.addEventListener('pointermove', e => {
    const d = SP.drag;
    if (!d || e.pointerId !== d.id) return;
    const dy = e.clientY - d.y0;
    if (!d.moved && Math.abs(dy) < 3) return;
    d.moved = true;
    SP.want = Math.round(spClamp(d.h0 + dy));
    if (!SP.raf) SP.raf = requestAnimationFrame(() => { SP.raf = 0; if (SP.drag) spApply(SP.want); });      /* au plus une fois par image */
  });
  const up = e => {
    const d = SP.drag;
    if (!d || e.pointerId !== d.id) return;
    flush();
    SP.drag = null;
    SP.el.classList.remove('on');
    try { SP.el.releasePointerCapture(e.pointerId); } catch (x) { /* ignore */ }
    if (d.kb || UIKB.on) { SP.last = 0; return; }      /* clavier de l'écran ouvert : la hauteur vue est celle du clavier, jamais la hauteur gardée ; rien n'est écrit (la carte bouge à l'écran, la hauteur gardée revient à la fermeture du clavier) */
    if (d.moved) { spPut(SP.want); spSave(); SP.last = 0; return; }
    if (e.type !== 'pointerup') return;
    const now = performance.now();
    if (SP.last && now - SP.last <= SP_DBL_MS) { SP.last = 0; spReset(); }      /* deux touchers sans glisser : la hauteur d'origine */
    else SP.last = now;
  };
  SP.el.addEventListener('pointerup', up);
  SP.el.addEventListener('pointercancel', up);
  SP.el.addEventListener('keydown', e => {
    if (e.key !== 'ArrowUp' && e.key !== 'ArrowDown') return;
    e.preventDefault();
    spSet(spHeight() + (e.key === 'ArrowDown' ? SP_STEP : -SP_STEP));
  });
  const onChange = () => { uiKbCheck(); spSync(); };
  [SP.mq, SP.port].forEach(m => { if (m.addEventListener) m.addEventListener('change', onChange); else if (m.addListener) m.addListener(onChange); });
  window.addEventListener('resize', onChange);
  const app = document.getElementById('app');
  document.addEventListener('focusin', spKbSync);          /* le focus passe d'un champ du panneau à la carte (ou l'inverse) : la mise en page suit ; le bloc commun a déjà regardé si le clavier est ouvert */
  document.addEventListener('focusout', () => setTimeout(spKbSync, 0));
  uiKbOnChange(() => { spSync(); spKbReveal(); });
  if (app && window.ResizeObserver) new ResizeObserver(() => { spSync(); rpFollowStore(); }).observe(app);      /* l'outil redevient visible dans le shell, la ligne de la mission d'HQ paraît : le partage se refait */
  spSync();
}

/* ============= LES ONGLETS DU PANNEAU (sous 1 024 px) =============
   La barre du bas est celle du bloc commun (ui_block.py) ; un onglet montre sa section, seule (les règles sont dans le CSS, sur body[data-active-tab]). Sous 720 px, un onglet de plus, « Carte » :
   la carte ou le panneau, et l'outil s'ouvre sur la Carte ; à partir de 720 px il n'existe pas et l'outil s'ouvre sur Route. La fenêtre passe 720 px : vers l'étroit, Carte ; vers le large,
   depuis la Carte, le dernier onglet du panneau (SP.tab). L'onglet ouvert vit en mémoire, rien n'est écrit : l'outil reste chargé dans le shell, on le retrouve au retour.
   Un mode de toucher de la carte ne change jamais l'onglet, et l'inverse. */
const RP_TABS = ['map', 'route', 'refs', 'layers', 'nav'];
function rpSetTab(id) {
  if (RP_TABS.indexOf(id) < 0) id = 'route';
  const phone = !!SP.ph && SP.ph.matches;
  if (id === 'map' && !phone) id = SP.tab;
  const was = document.body.dataset.activeTab, changed = was !== id;
  if (changed && phone && was === 'map' && spSized() && !pendingView) SP.view = { c: map.getCenter(), z: map.getZoom() };       /* la vue qu'on quitte */
  if (changed) lqClose();
  document.body.dataset.activeTab = id;
  if (id !== 'map') SP.tab = id;
  uiTabsMark(id);
  if (changed && phone) { spSync(); if (SP.onSize) SP.onSize(); }       /* tout de suite : la vue est mise de côté, ou rendue */
  const p = document.getElementById('panel');
  if (changed && p) p.scrollTop = 0;
}
function rpTabsInit() {
  document.querySelectorAll('#tab-bar [role="tab"]').forEach(b => b.addEventListener('click', () => rpSetTab(b.dataset.tab)));
  const pn = { map: [document.querySelector('.mapwrap')] };
  RP_TABS.forEach(id => { if (id !== 'map') pn[id] = [document.querySelector('#panel > .ed-section[data-section="' + id + '"]')]; });
  uiTabsWire(pn);
  rpSetTab(SP.ph && SP.ph.matches ? 'map' : 'route');
  const cross = () => { if (SP.ph.matches) rpSetTab('map'); else if (document.body.dataset.activeTab === 'map') rpSetTab(SP.tab); };
  if (SP.ph && SP.ph.addEventListener) SP.ph.addEventListener('change', cross); else if (SP.ph && SP.ph.addListener) SP.ph.addListener(cross);
  initToastPlace();      /* le toast se pose 12 px au-dessus de la barre (C6) */
  uiSvHold(true);        /* clavier de l'écran levé : la ligne d'état de la sauvegarde se cache (la recherche de la carte et les champs du panneau ont besoin de toute la hauteur), elle revient avec la fermeture du clavier */
}

/* ============= PANNEAU ============= */
/* Le cadenas de vitesse, à l'intérieur du champ VIT. (à droite) : ouvert ou fermé, son nom change (v.lock / v.unlock), sans aria-pressed */
function gsLockNone(p) { return peGsLockNone(p, S.groundSpeed); }
function gsLockHtml(p, i) {
  const lk = p.gsLock === true, none = gsLockNone(p);
  return peGsLockHtml({ lock: lk, none: none, label: t(none ? 'tip.gs.none' : lk ? 'v.unlock' : 'v.lock'), svg: lockSvg(lk) });
}
/* Le cadenas d'une rangée déjà dessinée : état, nom (ou la raison du blocage), blocage */
function gsLockSync(lb, p) {
  const lk = p.gsLock === true, none = gsLockNone(p), lbl = t(none ? 'tip.gs.none' : lk ? 'v.unlock' : 'v.lock');
  lb.classList.toggle('on', lk); lb.setAttribute('aria-label', lbl); lb.title = lbl; lb.disabled = none; lb.innerHTML = lockSvg(lk);
}
/* L'en-tête des colonnes, en tête de chaque point (les unités en texte : l'altitude et la vitesse suivent les unités de la route) */
function ptHeadHtml() {
  return peHeadHtml({ no: t('th.no'), name: t('th.name'), alt: t('th.alt', { u: t(S.units.altitude === 'ft' ? 'u.ft' : 'u.m') }), spd: t(S.units.distance === 'nm' ? 'th.spd.kt' : 'th.spd.kmh'), ref: t('th.ref') });
}
function refHeadHtml() {
  return '<div class="pt-head"><span>#</span><span>' + esc(t('th.name')) + '</span><span>' + esc(t('th.alt', { u: t(S.units.altitude === 'ft' ? 'u.ft' : 'u.m') })) + '</span><span>' + esc(t('th.ref')) + '</span><span></span></div>';
}
/* La ligne Position d'un point (kind 'wp') ou d'une référence ('ref') : ses coordonnées (MGRS), puis Cap et Dist. depuis le point d'avant ; grisés au point 0 et sur une référence */
function posLineHtml(kind, p, i) {
  const prev = kind === 'wp' && i > 0 ? S.points[i - 1] : null, nmU = S.units.distance === 'nm';
  const li = prev ? legInfo(prev, p) : null, nul = !!li && li.km < NULL_LEG_KM;       /* une branche nulle : Cap et Dist. vides, actifs, avec un tiret en exemple */
  return pePosHtml({ i: i, first: !li, nul: nul, capWord: t('pos.cap'), distWord: t('pos.dist'), attr: k => 'data-pk="' + k + '"',
    coord: { value: toMGRS(p.lat, p.lon), title: t('add.coord.ph'), label: t('add.coord') },
    cap: { value: li ? li.cap : '', label: t('add.hdg') },
    dist: { value: li ? peDistText(li.km, nmU, CURRENT_LANG) : '', label: t('add.dist', { u: t(nmU ? 'u.nm' : 'u.km') }) } });
}
function renderPts() {
  const tm = timing();
  $('pts').innerHTML = S.points.map((p, i) => {
    const gf = i > 0 ? gsFieldInfo(p, i, tm) : null;
    return '<div class="pt-blk' + (i === sel ? ' sel' : '') + '" data-i="' + i + '">' + ptHeadHtml() +
      peRowHtml({ i: i, sel: i === sel, num: { attr: 'data-act="select"' }, name: { value: p.name }, alt: { value: altValue(p.alt) },
        gs: { label: t(S.units.distance === 'nm' ? 'th.spd.kt' : 'th.spd.kmh'), none: t('spd.none'), field: gf ? { cls: gf.cls, value: gf.value, ph: gf.ph, title: gf.title, lockHtml: gsLockHtml(p, i) } : null },
        ref: { value: p.altRef, agl: t('ref.AGL'), msl: t('ref.MSL') }, del: { attr: 'data-act="delete"', label: t('tip.delete') } }) +
      posLineHtml('wp', p, i) + ptTmHtml(p, i, tm) + '</div>';
  }).join('');
  $('pt-count').textContent = t('sec.points', { n: S.points.length });
  dspSync();
}

/* Les rangées des points de référence : le gabarit des rangées de points, la lettre à la place du numéro */
function renderRefs() {
  $('refs').innerHTML = S.refs.map((p, i) =>
    '<div class="ref-blk' + (i === selR ? ' sel' : '') + '" data-i="' + i + '">' + refHeadHtml() +
    '<div class="pt-row' + (i === selR ? ' sel' : '') + '" data-i="' + i + '"><button type="button" class="pt-num" data-act="select">' + refLetter(i) + '</button>' +
    '<input class="in" data-k="name" type="text" autocomplete="off" spellcheck="false" value="' + esc(p.name) + '">' +
    '<input class="in" data-k="alt" type="text" inputmode="numeric" autocomplete="off" value="' + altValue(p.alt) + '">' +
    '<select class="in" data-k="altRef"><option value="AGL"' + (p.altRef === 'AGL' ? ' selected' : '') + '>' + esc(t('ref.AGL')) + '</option>' +
    '<option value="MSL"' + (p.altRef === 'MSL' ? ' selected' : '') + '>' + esc(t('ref.MSL')) + '</option></select>' +
    '<button type="button" class="pt-del" data-act="delete" title="' + esc(t('tip.delete')) + '" aria-label="' + esc(t('tip.delete')) + '">×</button></div>' + posLineHtml('ref', p, i) + '</div>').join('');
  $('ref-count').textContent = String(S.refs.length);
  dspSync();
  rpFoldRefresh();
}

/* La vitesse par défaut : le nombre seul en exemple grisé dans les champs vides de la colonne (le champ est étroit : le cadenas en prend une bonne part), et la phrase dans l'infobulle du champ ;
   vide (0), aucun exemple, et l'infobulle dit ce que prend une branche sans vitesse */
function gsDefaultTip() { return S.groundSpeed > 0 ? t('tip.gs.default', { v: speedDisp(S.groundSpeed), u: t(S.units.distance === 'nm' ? 'u.kt' : 'u.kmh') }) : t('tip.gs.none'); }
function gsDefaultText() { return S.groundSpeed > 0 ? String(speedDisp(S.groundSpeed)) : ''; }
/* Le message d'une branche en erreur (l'infobulle de son champ) : faute d'heure à l'un de ses points, ou un tronçon qui n'a plus de temps pour elle */
function gsErrTip(tm, i) {
  const o = ambOpts(), lg = tm.legs[i];
  if (tm.h.err[i]) return rtmGapMsg(S.points, tm.h, i, o).text;
  if (lg && lg.v0 !== undefined && tm.h.red[lg.v0]) return rtmRedMsg(S.points, tm.h, lg.v0, o).text;
  return '';
}
/* Ce que le champ VIT. de la branche qui arrive au point i montre (peGsInfo, point_entry_block.py) */
function gsFieldInfo(p, i, tm) {
  return peGsInfo(p, tm.legs[i], { gsDef: S.groundSpeed, disp: speedDisp, defTip: gsDefaultTip(), autoTip: t('tip.gs.auto'), errTip: () => gsErrTip(tm, i) });
}
const GS_CLS = ['gs-dflt', 'gs-own', 'gs-auto', 'gs-err'];
/* Les champs VIT. suivent le calcul sans refaire les rangées : valeur (sauf dans le champ qui a le focus), classe, exemple, infobulle */
function syncSpeedFields(tm) {
  tm = tm || timing();
  document.querySelectorAll('#pts .pt-row').forEach(row => {
    const i = parseInt(row.dataset.i, 10), el = row.querySelector('input[data-k="gs"]:not(:disabled)'), p = S.points[i];
    if (!el || !p || i < 1) return;
    const g = gsFieldInfo(p, i, tm);
    GS_CLS.forEach(c => el.classList.toggle(c, g.cls === ' ' + c));
    if (document.activeElement !== el && el.value !== g.value) el.value = g.value;
    el.placeholder = g.ph;
    el.title = g.title;
    const lb = row.querySelector('.gs-lock');
    if (lb) gsLockSync(lb, p);
  });
  syncTimeFields(tm);
}

/* ---- La ligne d'heure sous chaque point (onglet Route) : Heure + cadenas + Libellé ---- */
/* Ce que le champ d'heure du point i montre : sa valeur (vide sans heures, ou point non atteint), son exemple, son infobulle, sa classe (typed : le point porte une heure ; red, amb : comme le temps de la Navigation) */
function ptTimeInfo(tm, i) {
  const p = S.points[i], has = tm.h.has, tv = has ? tm.h.t[i] : null;
  const r = { value: has && tv !== null ? rtmClock(tv) : '', ph: t('t.ph'), title: '', cls: '', lock: has && tm.h.lock[i], off: !has || tv === null };
  if (has && tv === null) {
    r.ph = t('t.nopt');
    const o = ambOpts();
    let j = tm.h.err[i] ? i : (i + 1 < S.points.length && tm.h.err[i + 1]) ? i + 1 : -1;
    for (let k = i - 1; j < 0 && k >= 1; k--) if (tm.h.err[k]) j = k;
    if (j > 0) r.title = rtmGapMsg(S.points, tm.h, j, o).text;
  }
  if (p && rtmValid(p.t)) r.cls += ' typed';
  if (timeRed(tm, i)) r.cls += ' red'; else if (timeAmb(tm, i)) r.cls += ' amb';
  return r;
}
/* Le rôle posé d'office : 'to' (Décollage) sur le premier point, 'rtb' sur le dernier (un point seul : Décollage), '' au milieu */
function tlRole(i) { return i === 0 ? 'to' : i === S.points.length - 1 ? 'rtb' : ''; }
function ptTmHtml(p, i, tm) {
  const f = ptTimeInfo(tm, i), nm = typeof p.name === 'string' && p.name.trim() !== '' ? p.name.trim() : String(i), lbl = esc(t(f.lock ? 't.unlock' : 't.lock')), role = tlRole(i);
  return peTimeHtml({ i: i, word: t('tm.h'),
    time: { value: f.value, cls: f.cls, ph: f.ph, title: f.title, label: t('t.of', { p: nm }), attr: 'data-tmi="' + i + '" data-init="' + esc(f.value) + '"' },
    lockHtml: '<button type="button" class="tm-lock" data-tl="' + i + '"' + (f.off ? ' disabled' : '') + ' aria-pressed="' + (f.lock ? 'true' : 'false') + '" aria-label="' + lbl + '" title="' + lbl + '">' + lockSvg(f.lock) + '</button>',
    lblWord: t('tm.lblw'),
    role: role !== '' ? { text: t('tl.' + role), title: t('tip.tl.' + role) } : null,
    label: { value: tlText(i), ph: t('tl.none'), title: t('tip.tl'), label: t('tm.lbl'), attr: 'data-tli="' + i + '"', max: RTM_TL_MAX } });
}
/* Les champs d'heure et de libellé suivent le calcul sans refaire les rangées : valeur (sauf dans le champ en cours de frappe), classes, exemple, infobulle, cadenas */
function syncTimeFields(tm) {
  tm = tm || timing();
  document.querySelectorAll('#pts .pt-tm').forEach(row => {
    const i = parseInt(row.dataset.i, 10), p = S.points[i];
    if (!p) return;
    const f = ptTimeInfo(tm, i), inp = row.querySelector('input.pt-t'), tl = row.querySelector('input.pt-tl'), lb = row.querySelector('.tm-lock');
    if (inp) {
      ['typed', 'red', 'amb'].forEach(c => inp.classList.toggle(c, (' ' + f.cls + ' ').indexOf(' ' + c + ' ') >= 0));
      if (!(PTT.i === i && document.activeElement === inp)) { inp.value = f.value; inp.dataset.init = f.value; }
      inp.placeholder = f.ph; inp.title = f.title;
    }
    if (tl && document.activeElement !== tl) tl.value = tlText(i);
    if (lb) {
      const l = t(f.lock ? 't.unlock' : 't.lock');
      lb.disabled = f.off; lb.setAttribute('aria-pressed', f.lock ? 'true' : 'false'); lb.setAttribute('aria-label', l); lb.title = l; lb.innerHTML = lockSvg(f.lock);
    }
  });
}
/* Valider (ou, cancel, abandonner) le champ d'heure du point : vide, l'heure du point est retirée ; illisible ou inchangé sans frappe, rien ne s'écrit et le champ reprend l'heure affichée */
function commitPtTime(inp, cancel) {
  const i = parseInt(inp.dataset.tmi, 10), val = inp.value;
  const edited = (PTT.i === i && PTT.dirty) || val !== (inp.dataset.init || '');       /* une saisie éditée s'écrit toujours (R3), même égale à l'heure affichée */
  PTT.i = -1; PTT.dirty = false;
  let changed = false;
  if (!cancel && S.points[i] && edited) {
    if (val.trim() === '') { if (rtmValid(S.points[i].t)) changed = rtmType(S.points, i, null); }
    else { const sec = rtmParse(val); if (sec !== null) changed = rtmType(S.points, i, sec); }
  }
  if (changed) timesChanged(); else syncTimeFields();
}
/* Valider le libellé du point : vide, il est retiré ; inchangé, rien ; Échap (cancel) rend celui du point */
function commitPtLabel(inp, cancel) {
  const i = parseInt(inp.dataset.tli, 10), p = S.points[i];
  if (!p) return;
  const cur = tlText(i), v = inp.value.trim();
  if (cancel || v === cur || (v !== '' && !rtmTlValid(v))) { inp.value = cur; return; }
  if (rtmSetTl(S.points, i, v)) timesChanged(); else inp.value = tlText(i);
}
function syncSpeedPlaceholders() { syncSpeedFields(); }

/* Les champs Nom des points suivent la route (une extrémité renommée), sans refaire les rangées */
function syncNames() {
  document.querySelectorAll('#pts .pt-row').forEach(row => {
    const p = S.points[parseInt(row.dataset.i, 10)], el = row.querySelector('input[data-k="name"]');
    if (p && el && el.value !== p.name) el.value = p.name;
  });
}
function syncRows() {
  document.querySelectorAll('#pts .pt-row, #pts .pt-blk').forEach(r => r.classList.toggle('sel', parseInt(r.dataset.i, 10) === sel));
  document.querySelectorAll('#refs .pt-row, #refs .ref-blk').forEach(r => r.classList.toggle('sel', parseInt(r.dataset.i, 10) === selR));
  syncPos();
}

function navTitle() {
  if (!navIsMag()) return t('nav.title.true');
  if (!navIsCalc()) return t('nav.title.mag', { d: decimal(String(parseDecl(S.navDisplay.decl))) });
  const ys = navYear(), n = S.points.length;
  if (n < 2) return t('nav.title.calc0', { a: ys.year });
  let lo = Infinity, hi = -Infinity;
  for (let i = 0; i < n - 1; i++) { const v = declAt(S.points[i], ys); if (v < lo) lo = v; if (v > hi) hi = v; }
  const a = fmtVar(lo), b = fmtVar(hi);
  return a === b ? t('nav.title.calc1', { a: ys.year, v: a }) : t('nav.title.calc', { a: ys.year, min: a, max: b });
}

/* La ligne de source de l'année (deux lignes) : le mot en gras, le nom du fichier en .dv-file */
function dvFill(key, file, date) {
  return esc(t(key)).split('{date}').join(esc(date)).split('{file}').join('<span class="dv-file">' + esc(file) + '</span>');
}
function dvSrcHtml(ys) {
  let h = '<b>' + esc(t('dv.tag.' + ys.src)) + '</b> ' + dvFill('dv.src.' + ys.src, ys.file, ys.date);
  return h + '<br>' + esc(t('dv.src.model', { e: magModel(ys.y) }));
}

/* Le DISS-15 de la route active (bloc partagé diss_block.py). Le type : celui de la première unité du premier groupe qui suit la route active (groupsOfRoute) ; sans groupe, sans unité ou sans type, vide (règle du Mi-24P).
   Rend { ok: true, kind: 'grid' | 'mag' } ou { ok: false, why: 'type' | 'theatre' } (le type est regardé d'abord) */
function rpDissType() {
  const r = RSET && RSET.routes[RSET.active], g = r ? groupsOfRoute(r.rid)[0] : null;
  const u = g && Array.isArray(g.units) ? g.units.filter(gsIsObj)[0] : null;
  return u && typeof u.type === 'string' ? u.type : '';
}
function rpDiss() {
  const kind = dissKind(rpDissType());
  if (kind === null) return { ok: false, why: 'type' };
  if (!dissTheatreOk(S.theatre)) return { ok: false, why: 'theatre' };
  return { ok: true, kind: kind };
}
/* D0 au premier point o : la saisie lisible du cap magnétique, sinon le modèle à l'année de la route (navYear, comme le reste de la navigation) */
function rpDissD0(o) {
  const man = S.navDisplay.ref === 'mag' && S.navDisplay.mode === 'manual' ? parseDecl(S.navDisplay.decl) : null;
  return dissD0(o.lat, o.lon, man, man == null ? navYear().y : 0);
}
/* Ce que la feuille montre du DISS-15 : une signature, pour la redessiner quand le type d'une unité, le groupe ou le théâtre change sans que rien d'autre ne bouge */
const NAVD = { sig: '' };
function rpDissSig() { if (!DISP.diss) return 'off'; const d = rpDiss(); return d.ok ? d.kind : d.why; }

/* ============= HEURES RÉELLES AU TABLEAU DE NAVIGATION ============= */
/* La ligne de temps d'un point : sans heures, le temps écoulé ; avec heures, l'heure seule, et un cadenas ; devant le temps, l'étiquette du libellé du point. Au toucher du temps, le champ d'heure du point s'ouvre dans l'onglet Route. */
function navTimeHtml(tm, i) {
  const has = tm.h.has, lk = has && tm.h.lock[i];
  const lbl = esc(t(lk ? 't.unlock' : 't.lock'));
  const btn = () => '<button type="button" class="tm-lock" data-tl="' + i + '" aria-label="' + lbl + '" title="' + lbl + '">' + lockSvg(lk) + '</button>';
  const red = timeRed(tm, i), amb = timeAmb(tm, i), tl = tlTag(i);
  const ro = tlRole(i);
  return '<span class="tm-wrap">' + (ro !== '' ? '<span class="tl-chip tl-role">' + esc(t('tl.' + ro)) + '</span>' : tl !== '' ? '<span class="tl-chip">' + esc(tl) + '</span>' : '') +
    '<button type="button" class="tm-t' + (red ? ' red' : amb ? ' amb' : '') + '" data-tm="' + i + '">' + esc(has ? clockText(tm.h.t[i]) : t('nav.t', { t: elapsedText(tm.el[i]) })) +
    (red ? '<span class="tm-warn" aria-hidden="true">⚠</span>' : '') + '</button>' + (has ? btn() : '') + '</span>';
}
/* La ligne d'une branche au tableau Navigation, en HTML échappé pièce par pièce : la vitesse d'une branche déduite en italique ambre, d'une branche en erreur en rouge */
function navLegHtml(lg) {
  const K = ['\ue000', '\ue001', '\ue002'];
  const raw = esc(t('nav.leg', { cap: K[0], spd: K[1], ete: K[2] }));
  const cls = lg.err ? 'v-err' : lg.auto ? 'v-auto' : '';
  const spd = cls === '' ? esc(speedText(lg.v)) : '<span class="' + cls + (TMX.plain ? ' v-plain' : '') + '">' + esc(speedText(lg.v)) + '</span>';
  return raw.split(K[0]).join(esc(lg.cap)).split(K[1]).join(spd).split(K[2]).join(esc(eteText(lg)));
}
/* Les messages des tronçons intenables (le bloc commun les écrit), en tête du panneau Navigation ; rien sans tronçon rouge */
function redMsgs(tm) {
  const o = ambOpts(), out = [];
  tm.h.red.forEach((r, i) => { if (r) out.push(rtmRedMsg(S.points, tm.h, i, o)); });
  rtmGapList(S.points, tm.h, o).forEach(m => out.push(m));       /* puis les branches sans vitesse dont un point n'a pas d'heure : une ligne, ou une seule ligne regroupée à partir de deux */
  return out;
}
/* Les bandeaux de l'onglet Route : le HTML du rouge et celui des orange, tenus par les deux rendus de la Navigation */
const PTSB = { red: '', amb: '' };
/* Un bandeau orange par tronçon à reprendre : le message, puis « Appliquer » */
function navAmbRender(tm) {
  const o = ambOpts(), out = [];
  tm.h.amb.forEach((r, i) => {
    if (r) out.push('<div class="ui-bandeau amb" data-amb="' + i + '"><span class="amb-t">' + rtmRedHtml(rtmAmbMsg(S.points, tm.h, i, o), esc) + '</span> <button type="button" class="ui-btn amb-apply" data-apply="' + i + '">' + esc(t('t.apply')) + '</button></div>');
  });
  $('nav-amb').innerHTML = out.join('');
  PTSB.amb = out.join('');
  ptsBansRender();
}
function navRedRender(tm) {
  const box = $('nav-red'), m = redMsgs(tm);
  box.hidden = !m.length;
  box.innerHTML = m.map(x => '<div>' + rtmRedHtml(x, esc) + '</div>').join('');
  PTSB.red = m.length ? box.innerHTML : '';
  ptsBansRender();
}
/* En tête de l'onglet Route : le bandeau rouge puis les bandeaux orange, les mêmes que ceux de la Navigation */
function ptsBansRender() {
  $('pts-bans').innerHTML = (PTSB.red !== '' ? '<div class="ui-bandeau err nav-red">' + PTSB.red + '</div>' : '') + PTSB.amb;
}
/* Les noms des points dont l'heure verrouillée n'est pas tenue */
function redNames(tm) { const out = []; tm.h.red.forEach((r, i) => { if (r) out.push(S.points[i].name.trim() !== '' ? S.points[i].name.trim() : String(i)); }); return out; }

/* Ouvrir le champ d'heure du point i (au toucher du temps, au tableau ou sous le point de la carte) : l'onglet Route, la section dépliée, le bloc du point en vue, le champ sélectionné */
function openTimeEdit(i) {
  if (!S.points[i] || (rpPhone() && document.body.classList.contains('rp-mapfull'))) return;       /* au téléphone, carte en grand : on reste sur la Carte */
  const sec = document.querySelector('#panel > .ed-section[data-section="route"]');
  if (sec && sec.dataset.open !== 'true') sec.dataset.open = 'true';
  rpSetTab('route');
  const blk = document.querySelector('#pts .pt-blk[data-i="' + i + '"]'), inp = document.querySelector('#pts input.pt-t[data-tmi="' + i + '"]');
  if (blk) blk.scrollIntoView({ block: 'nearest' });
  if (inp) { inp.focus({ preventScroll: true }); inp.select(); }
}
/* Les points ont changé d'heure ou de libellé : enregistrer et redessiner (les champs de l'onglet Route suivent par renderNav) */
function timesChanged() { persistState(); drawRoute(); renderNav(); }
function toggleTimeLock(i) {
  const p = S.points[i];
  if (!p) return;
  const tm = timing();
  if (tm.h.lock[i]) rtmUnlock(S.points, i); else if (!rtmLock(S.points, i, tm.h)) return;
  timesChanged();
}
function bindNavTimes() {
  ['nav-amb', 'pts-bans'].forEach(id => $(id).addEventListener('click', ev => { const b = ev.target.closest && ev.target.closest('[data-apply]'); if (b) applyAmb(parseInt(b.dataset.apply, 10)); }));
  const nb = $('nav-body');
  nb.addEventListener('click', ev => {
    const lk = ev.target.closest('[data-tl]'), tb = ev.target.closest('[data-tm]');
    if (lk && !lk.disabled) toggleTimeLock(parseInt(lk.dataset.tl, 10));
    else if (tb) openTimeEdit(parseInt(tb.dataset.tm, 10));
  });
  /* Sous les points (onglet Route) : l'heure et le libellé ne s'écrivent qu'à la validation (Entrée, sortie du champ), jamais à la frappe ; Échap les abandonne */
  const pts = $('pts');
  const isT = ev => ev.target.classList && ev.target.classList.contains('pt-t'), isL = ev => ev.target.classList && ev.target.classList.contains('pt-tl');
  pts.addEventListener('input', ev => { if (isT(ev)) { PTT.i = parseInt(ev.target.dataset.tmi, 10); PTT.dirty = true; } });
  pts.addEventListener('keydown', ev => {
    if (!isT(ev) && !isL(ev)) return;
    const f = isT(ev) ? commitPtTime : commitPtLabel;
    if (ev.key === 'Enter') { ev.preventDefault(); f(ev.target, false); }
    else if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); f(ev.target, true); }
  });
  pts.addEventListener('focusout', ev => { if (isT(ev)) commitPtTime(ev.target, false); else if (isL(ev)) commitPtLabel(ev.target, false); });
  peLockGuard(pts, el => el.classList.contains('pt-t'));       /* le cadenas ne prend pas le focus du champ ouvert : sa saisie se valide à son geste */
  pts.addEventListener('click', ev => {
    const lk = ev.target.closest && ev.target.closest('.pt-tm [data-tl]');
    if (!lk || lk.disabled) return;
    const act = document.activeElement;
    if (act && act.classList && act.classList.contains('pt-t')) commitPtTime(act, false);       /* l'heure tapée d'abord, puis le cadenas */
    toggleTimeLock(parseInt(lk.dataset.tl, 10));
  });
}

/* ============= VIRAGES (INCLINAISON) ============= */
/* Les virages de la route : le calcul est celui du bloc route_turns_block.py, sur la vitesse sol de la branche qui arrive à chaque point (timing().legs[i].v) ; rien sans inclinaison */
function turnsOf(tm) {
  const sp = [null];
  for (let i = 1; i < S.points.length; i++) sp.push(tm.legs[i].v);
  return rtnCompute(S.points, sp, S.turnBank);
}
/* Une distance au sol (mètres) d'un virage : en mètres arrondis à 10 m (milliers séparés par une espace fine insécable en français, une virgule en anglais), ou en NM à deux décimales quand la route est en NM */
function fmtTurnDist(m) {
  if (S.units.distance === 'nm') return decimal((m / 1852).toFixed(2)) + ' ' + t('u.nm');
  const r = Math.round(m / 10) * 10;
  return String(r).replace(/\B(?=(\d{3})+(?!\d))/g, CURRENT_LANG === 'fr' ? ' ' : ',') + ' ' + t('u.m');
}
/* La ligne du tableau sous un point dont le virage est de 10° ou plus : le virage qui tient, ou le trop large dans sa pastille orange */
function turnNavRow(o) {
  if (!o || !o.turn || Math.abs(o.delta) < 10) return '';
  if (o.uturn) return '<tr class="nav-turn bad"><td></td><td colspan="3"><span class="trn-bad">' + esc(t('trn.row.u')) + '</span></td></tr>';
  const nm = S.points[o.i].name.trim() !== '' ? S.points[o.i].name.trim() : String(o.i);
  const txt = t((o.wide ? 'trn.row.bad' : 'trn.row') + (o.side === 'left' ? '.l' : ''), { a: Math.round(Math.abs(o.delta)), r: fmtTurnDist(o.R), d: fmtTurnDist(o.d), name: nm });
  return '<tr class="nav-turn' + (o.wide ? ' bad' : '') + '"><td></td><td colspan="3">' + (o.wide ? '<span class="trn-bad">' + esc(txt) + '</span>' : esc(txt)) + '</td></tr>';
}
/* La note du panneau : l'aide quand il y a une inclinaison, puis, s'il y a des virages trop larges, leur nombre sur la ligne suivante */
function trnNoteRender(tn) {
  const on = S.turnBank !== 0, w = on ? tn.filter(o => o && o.wide).length : 0;
  $('trn-note').hidden = !on;
  const el = $('trn-warn');
  el.hidden = w === 0;
  el.innerHTML = w ? '<span class="trn-bad">' + esc(t(w === 1 ? 'trn.warn.1' : 'trn.warn.n', { n: w })) + '</span>' : '';
}

function renderNav() {
  $('nav-title').textContent = navTitle();
  /* DISS-15 : sous le titre, la ligne du nord et de la valeur à régler (ou la raison du refus) ; sous chaque point, ses deux valeurs */
  const dsd = DISP.diss ? rpDiss() : null;
  let dv = null;
  const band = $('nav-diss');
  NAVD.sig = rpDissSig();
  if (!dsd) band.hidden = true;
  else if (!dsd.ok) { band.hidden = false; $('nav-diss-t').textContent = t('nav.diss.' + dsd.why); }
  else {
    const o = S.points[0], d0 = o ? rpDissD0(o) : null;
    dv = dissRows(S.theatre, S.points, dissRot(dsd.kind, d0), CURRENT_LANG);
    band.hidden = false;
    $('nav-diss-t').textContent = t('nav.diss.' + dsd.kind + (d0 == null ? '0' : ''), { d: d0 == null ? '' : fmtVar(d0) });
  }
  const tm = timing();
  const tn = turnsOf(tm);
  trnNoteRender(tn);
  const calc = navIsCalc(), ys = calc ? navYear() : null;
  let rows = '';
  S.points.forEach((p, i) => {
    if (i > 0) {
      const lg = tm.legs[i];
      rows += '<tr class="leg"><td></td><td colspan="2">' + navLegHtml(lg) + '</td><td class="r">' + esc(fmtDist(lg.km)) + '</td></tr>' + profNavRow(i) + thrNavRow(i);
    }
    rows += '<tr><td class="n">' + i + '</td><td class="nm">' + esc(p.name) + '<span class="co alt">' + esc(altText(p)) + '</span><span class="co alt tm">' + navTimeHtml(tm, i) + '</span>' +
      (calc ? '<span class="co alt dv-leg">' + esc(t('nav.var', { v: fmtVar(declAt(p, ys)) })) + '</span>' : '') + '</td>' +
      '<td colspan="2"><span class="co">' + esc(toMGRS(p.lat, p.lon)) + '</span><span class="co dms">' + esc(toDMS(p.lat, p.lon)) + '</span>' +
      (dv && dv[i] ? '<span class="co diss"><span class="dv">' + esc(dv[i].fwd) + '</span> · <span class="dv">' + esc(dv[i].right) + '</span></span>' : '') + '</td></tr>' + turnNavRow(tn[i]);
  });
  $('nav-body').innerHTML = rows;
  navRedRender(tm);
  navAmbRender(tm);
  syncSpeedFields(tm);       /* les vitesses déduites et les branches en erreur suivent les heures */
  PROF.nsig = profNavSig();       /* la signature tenue est celle de ce que le tableau montre : un relevé qui rend les mêmes chiffres après un relevé périmé redessine quand même la ligne */
  $('nav-total').textContent = t('nav.total.v', { d: fmtDist(tm.km), t: fmtElapsed(tm.sec) }) + (tm.h.has && S.points.length && tm.h.t[S.points.length - 1] !== null ? ' ' + t('nav.total.arr', { a: rtmClock(tm.h.t[S.points.length - 1]) }) : '');
  /* Les points de référence : après le total ; ni dans les branches ni dans le total */
  let rr = '';
  S.refs.forEach((p, i) => {
    rr += '<tr><td class="n">' + refLetter(i) + '</td><td class="nm">' + esc(p.name) + '<span class="co alt">' + esc(altText(p)) + '</span></td>' +
      '<td colspan="2"><span class="co">' + esc(toMGRS(p.lat, p.lon)) + '</span><span class="co dms">' + esc(toDMS(p.lat, p.lon)) + '</span></td></tr>';
  });
  $('nav-refs').innerHTML = rr;
  $('nav-refs-wrap').hidden = !S.refs.length;
  rpFoldRefresh();
  thrSync();       /* la route vue se juge sur la route d'aujourd'hui (une altitude saisie ne passe que par ici) */
  profSync();      /* le profil du sol se relève sur la route d'aujourd'hui */
}

function renderTheatreOptions() {
  $('theatre').innerHTML = THEATRES.map(x => '<option value="' + x.id + '">' + esc(t('th.' + x.id)) + '</option>').join('');
}

/* Les fonds du sélecteur « Fond » du menu Affichage : « Carte DCS », nos couches du théâtre (juste après), Papier et Papier sombre, puis Topo, Sat DCS, Sat réel, Grille ;
   « Carte DCS » et « Sat DCS » sont grisées quand le théâtre n'en a pas, les deux fonds papier hors de leurs théâtres ou sans WebGL 2 */
function baseRows() {
  const rows = [{ id: 'dcs', l: 'bm.dcs', off: !dcsKey() }];
  ourLayerIds(S.theatre).forEach(id => rows.push({ id: id, l: 'layer.' + id }));
  const pOff = !paperOn(S.theatre) ? 'bm.papier.off' : (!paperGl2() ? 'bm.papier.nogl' : '');       /* le fond papier : grisé hors de ses théâtres, ou sans WebGL 2 */
  const sOff = !theatreTiles('sat');
  rows.push({ id: 'topo', l: 'bm.topo' }, { id: 'sat', l: 'bm.sat', off: sOff, tip: sOff ? 'bm.sat.off' : '' }, { id: 'sat-reel', l: 'bm.sat-reel' });
  rows.push({ id: 'papier', l: 'bm.papier', off: !!pOff, tip: pOff }, { id: 'papier-sombre', l: 'bm.papierSombre', off: !!pOff, tip: pOff }, { id: 'grid', l: 'bm.grid' });
  return rows;
}

/* Les contrôles de la barre et du panneau reflètent l'état */
function syncControls() {
  $('theatre').value = S.theatre;
  syncRelief();
  thrSync();      /* le théâtre, la langue et les unités : les menaces */
  profSync();     /* et le profil du sol */
  reliefAltRender();      /* la langue et l'unité d'altitude se relisent au cartouche */
  const mark = (attr, val) => document.querySelectorAll('[' + attr + ']').forEach(b => {
    const on = b.getAttribute(attr) === val;
    b.classList.toggle('on', on);
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
  });
  mark('data-ref', S.navDisplay.ref);
  mark('data-diss', DISP.diss ? 'on' : 'off');
  mark('data-lbx', S.legBoxes);
  mark('data-trn', String(S.turnBank));
  $('gs-unit').textContent = t(S.units.distance === 'nm' ? 'u.kt' : 'u.kmh');
  const gsIn = $('gs-def');
  if (document.activeElement !== gsIn) gsIn.value = gsDefaultText();
  const mgIn = $('mg-def');
  if (document.activeElement !== mgIn) mgIn.value = String(S.speedMargin);
  syncSpeedPlaceholders();
  syncDecl();
  $('theme').value = document.body.dataset.theme;
  dspSync();
  syncPos();
  routesRender();
  rlRender();       /* unités, référence de cap, déclinaison, langue : les étiquettes et le bandeau de la règle suivent */
  mlRefresh();       /* la ligne de la mission d'HQ : théâtre, cap magnétique, mode, année, Forcer */
}

/* La rangée Déclinaison (en cap magnétique seulement) : Calculée ou Saisie ; en Calculée l'année, Forcer et la ligne de source */
function syncDecl() {
  const mag = S.navDisplay.ref === 'mag', calc = S.navDisplay.mode === 'calc';
  $('dv-wrap').hidden = !mag;
  const bar = $('dv-wrap').querySelectorAll('[data-dvm]');
  bar.forEach(b => {
    const on = b.dataset.dvm === S.navDisplay.mode;
    b.classList.toggle('on', on);
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
  });
  $('dv-year-w').hidden = !calc;
  $('dv-force-w').hidden = !calc;
  $('dv-decl-w').hidden = calc;
  $('dv-help').hidden = calc;
  $('dv-src').hidden = !calc;
  $('decl-warn').hidden = calc || !(mag && parseDecl(S.navDisplay.decl) == null);
  if (!mag || !calc) return;
  const ys = navYear(), mis = ys.src === 'mission' || ys.src === 'forced' || ys.src === 'route' || ys.src === 'routeForced';       /* « Forcer » : une mission de HQ, ou une date reçue avec la route */
  const yin = $('dv-year'), fb = $('dv-force');
  const lock = (ys.src === 'mission' || ys.src === 'route') && !S.navDisplay.force;     /* la mission (ou la date de la route) fait foi : le champ montre son année, sans la laisser modifier */
  yin.disabled = lock;
  if (document.activeElement !== yin) yin.value = lock ? ys.year : S.navDisplay.year;
  fb.parentNode.style.visibility = mis ? '' : 'hidden';
  fb.disabled = !mis;
  fb.classList.toggle('on', !!S.navDisplay.force);
  fb.setAttribute('aria-pressed', S.navDisplay.force ? 'true' : 'false');
  $('dv-src').innerHTML = dvSrcHtml(ys);
}

/* ============= REPLI DES SECTIONS (rp_folds_v1) =============
   { section: true (ouverte) | false (repliée) } ; Route (ouverte d'abord), Points de référence, Calques et Navigation se replient (les trois derniers repliés d'abord).
   L'en-tête est un bouton (toute sa largeur) ; replié, une ligne de résumé. */
const RP_FOLDS = 'rp_folds_v1';
function rpFoldSecs() { return Array.prototype.slice.call(document.querySelectorAll('#panel > .ed-section[data-open]')); }
function rpSectionSum(id) {
  if (id === 'route') {
    const nm = S.name !== '' ? S.name : (S.points.length ? t('rs.unnamed') : '');
    return uiJoin([nm, S.points.length ? t(S.points.length === 1 ? 'sum.refs.1' : 'sum.refs.n', { n: S.points.length }) : '']);
  }
  if (id === 'refs') return S.refs.length ? t(S.refs.length === 1 ? 'sum.refs.1' : 'sum.refs.n', { n: S.refs.length }) : '';
  if (id === 'layers') return CF_LAYERS.length ? t(CF_LAYERS.length === 1 ? 'layers.count.1' : 'layers.count.n', { n: CF_LAYERS.length }) : '';
  if (id === 'nav') return !S.points.length ? '' : uiJoin([navTitle().replace(/^[^—]*—\s*/, ''), S.points.length > 1 ? fmtDist(timing().km) : '']);
  return '';
}
function rpFoldRefresh() {
  rpFoldSecs().forEach(d => {
    const h = d.querySelector('.ed-head'), open = d.dataset.open === 'true';
    h.setAttribute('aria-expanded', String(open));
    uiSum(h, open ? '' : rpSectionSum(d.dataset.section));
  });
  const vis = rpFoldSecs().filter(d => !d.hidden);       // « Calques » ne se montre qu'avec des calques : son icône est posée, elle se voit avec lui
  uiFoldAll(rpFoldSecs().map(d => d.querySelector('.ed-head')), { any: vis.some(d => d.dataset.open === 'true'), label: uiFoldAllLabel, go: rpFoldAll });
}
/* L'icône « Tout replier » : les quatre sections du panneau, d'un geste */
function rpFoldAll() {
  const open = !rpFoldSecs().filter(d => !d.hidden).some(d => d.dataset.open === 'true'), map = {};
  rpFoldSecs().forEach(d => { map[d.dataset.section] = open; d.dataset.open = String(open); });
  uiFoldSaveAll(RP_FOLDS, map);
  rpFoldRefresh();
}
function rpFoldInit() {
  rpFoldSecs().forEach(d => { d.dataset.open = String(uiFoldOpen(RP_FOLDS, d.dataset.section, d.dataset.section === 'route')); });
  rpFoldRefresh();
  document.getElementById('panel').addEventListener('click', e => {
    const h = e.target.closest('.ed-head.ui-fold-head');
    if (!h) return;
    const d = h.closest('.ed-section'), open = d.dataset.open !== 'true';
    d.dataset.open = String(open);
    uiFoldSave(RP_FOLDS, d.dataset.section, open);
    rpFoldRefresh();
  });
}

function renderAll() {
  uiImpApply('imp-route', !S.points.length);       /* les imports : ouverts tant que la route est vide, repliés ensuite ; l'état ne change qu'avec la vacuité */
  renderTheatreOptions();
  $('theatre').value = S.theatre;
  $('route-name').value = S.name;
  $('decl').value = S.navDisplay.decl;
  renderPts();
  renderRefs();
  renderLayers();
  renderNav();
  drawRoute();
  drawRefs();
  syncTapControl();
  srSyncTexts();
  rpFullSync();
  syncAirfields();
  syncControls();
}

/* ============= LA POSITION D'UN POINT : COORDONNÉES, CAP ET DISTANCE, SUR SA LIGNE ============= */
/* Les valeurs des lignes Position (coordonnées, Cap et Dist. de chaque point et de chaque référence) suivent l'état, sauf le champ qui a le focus (force : un champ validé, qui reprend sa valeur) */
function syncPos(force) {
  const nmU = S.units.distance === 'nm';
  document.querySelectorAll('#pts .pt-pos, #refs .pt-pos').forEach(row => {
    const kind = row.closest('#refs') ? 'ref' : 'wp', i = parseInt(row.dataset.i, 10), p = (kind === 'ref' ? S.refs : S.points)[i];
    if (!p) return;
    const li = kind === 'wp' && i > 0 ? legInfo(S.points[i - 1], p) : null, nul = !!li && li.km < NULL_LEG_KM, at = p.lat + ',' + p.lon;
    const set = (pk, v) => {
      const el = row.querySelector('[data-pk="' + pk + '"]');
      if (!el || el.disabled) return;
      const moved = el.dataset.bad !== undefined;
      if (moved) { if (el.dataset.badAt === at) return; posClearBad(el); }       /* une saisie refusée reste, tant que le point n'a pas bougé ; il a bougé : sa valeur, champ actif compris */
      if (el.dataset.pend) { if (el.dataset.pendAt === at) return; delete el.dataset.pend; delete el.dataset.pendAt; }       /* une valeur en attente de l'autre champ reste, tant que le point n'a pas bougé */
      if (pk !== 'coord') el.placeholder = nul ? '\u2014' : '';
      if ((document.activeElement !== el || el === force || moved) && el.value !== v) el.value = v;
    };
    set('coord', toMGRS(p.lat, p.lon));
    if (li) { set('cap', nul ? '' : li.cap); set('dist', nul ? '' : peDistText(li.km, nmU, CURRENT_LANG)); }
  });
}

/* Une saisie refusée reste dans son champ (data-bad, au point data-bad-at) : marquée (aria-invalid), sa raison sous la ligne (role="alert", dans .pt-pos, dans l'ordre des champs) ;
   posUnmark ôte la marque et la raison (à la première frappe : la saisie reste retenue comme refusée), posClearBad oublie aussi le refus */
function posUnmark(el) {
  const why = el.getAttribute('aria-describedby'), box = why ? document.getElementById(why) : null;
  if (box) box.remove();
  el.removeAttribute('aria-invalid'); el.removeAttribute('aria-describedby');
}
function posClearBad(el) { posUnmark(el); delete el.dataset.bad; delete el.dataset.badAt; }
function posMark(el, kind, p) {
  const row = el.closest('.pt-pos'), pk = el.dataset.pk, id = 'pt-err-' + kind + '-' + row.dataset.i + '-' + pk;
  posUnmark(el);
  el.dataset.bad = el.value; el.dataset.badAt = p.lat + ',' + p.lon;
  el.setAttribute('aria-invalid', 'true'); el.setAttribute('aria-describedby', id);
  const box = document.createElement('div');
  box.className = 'ui-avert pt-err'; box.id = id; box.setAttribute('role', 'alert'); box.dataset.for = pk;
  box.textContent = pk === 'coord' ? t('err.coord', { ex: toMGRS(p.lat, p.lon) }) : t(pk === 'cap' ? 'err.cap' : 'err.dist');
  const order = ['coord', 'cap', 'dist'], next = [...row.querySelectorAll('.pt-err')].find(e => order.indexOf(e.dataset.for) > order.indexOf(pk));
  row.insertBefore(box, next || null);
}
/* Le champ de la ligne Position d'un évènement, avec son point */
function posField(ev, kind) {
  const el = ev.target, row = el.closest ? el.closest('.pt-pos') : null;
  if (!row || !el.dataset || !el.dataset.pk) return null;
  const i = parseInt(row.dataset.i, 10), p = (kind === 'ref' ? S.refs : S.points)[i];
  return p ? { el: el, row: row, i: i, p: p } : null;
}
function bindPosRefusals(box, kind) {
  box.addEventListener('input', ev => { const f = posField(ev, kind); if (f) posUnmark(f.el); });
  /* le champ quitté avec la même saisie refusée (retapée à l'identique, le navigateur n'émet pas change) : la marque revient ; Entrée de même */
  const again = ev => { const f = posField(ev, kind); if (f && f.el.isConnected && f.el.dataset.bad === f.el.value && !f.el.hasAttribute('aria-invalid')) posMark(f.el, kind, f.p); };
  box.addEventListener('focusout', again);
  box.addEventListener('keydown', ev => {
    if (ev.key === 'Enter') { again(ev); return; }
    const f = ev.key === 'Escape' ? posField(ev, kind) : null;
    if (!f || f.el.dataset.bad === undefined) return;
    ev.preventDefault(); ev.stopPropagation();       /* la touche ne fait rien d'autre : ni le dessin quitté, ni le plein écran */
    posClearBad(f.el);
    syncPos(f.el);
  });
}

/* Une saisie sur la ligne Position, validée par Entrée ou en quittant le champ : les coordonnées (MGRS, DMS, DDM, décimal), un Cap ou une Dist. depuis le point d'avant (le point bouge, le suivant non) ;
   illisible, la saisie reste dans son champ, marqué, la raison sous la ligne (posMark), et le point ne bouge pas ; un champ vidé reprend la valeur du point. Une saisie acceptée suit le chemin du glisser, et la carte se recentre sur le point sans changer de zoom.
   Une branche nulle (moins d'un mètre) n'a ni cap ni distance actuels : le Cap prend la Dist. du champ voisin et inversement (la règle du DG pour une ligne sans position) ; une seule valeur lisible et l'autre champ vide :
   ni raison ni retour, la valeur reste (data-pend) jusqu'à ce que le point bouge ou que les rangées se refassent ; un champ voisin refusé compte comme vide. */
function onPosChange(ev, kind) {
  const el = ev.target, pk = el.dataset ? el.dataset.pk : null, row = el.closest ? el.closest('.pt-pos') : null;
  if (!pk || !row) return;
  const i = parseInt(row.dataset.i, 10), p = (kind === 'ref' ? S.refs : S.points)[i];
  if (!p) return;
  posClearBad(el);       /* la saisie est jugée à nouveau */
  if (el.value.trim() === '') { delete el.dataset.pend; delete el.dataset.pendAt; syncPos(el); return; }       /* vidé : la valeur du point, sans message */
  let pos = null;
  if (pk === 'coord') {
    const g = parseCoord(el.value);
    if (g) pos = { lat: g.lat, lon: g.lon }; else posMark(el, kind, p);
  } else if (kind !== 'ref' && i > 0 && (pk === 'cap' || pk === 'dist')) {
    const a = S.points[i - 1], L = legCalc(a, p), capEl = row.querySelector('[data-pk="cap"]'), distEl = row.querySelector('[data-pk="dist"]');
    pos = peLegPos(S.theatre, a, L.km < NULL_LEG_KM ? null : { brg: gridBrg(S.theatre, a, p), km: L.km }, pk === 'cap' ? 'course' : 'distance', capEl.value, distEl.value, declAt(a), S.units.distance === 'nm');
    if (!pos) {
      const v = readNum(el.value), other = pk === 'cap' ? distEl : capEl;
      if (v != null && (pk === 'cap' ? v <= 360 : v > 0) && (other.value.trim() === '' || other.dataset.bad !== undefined)) { el.dataset.pend = '1'; el.dataset.pendAt = p.lat + ',' + p.lon; return; }
      delete el.dataset.pend; delete el.dataset.pendAt;
      posMark(el, kind, p);
    }
  } else return;
  if (pos) {
    row.querySelectorAll('[data-pend]').forEach(e => { delete e.dataset.pend; delete e.dataset.pendAt; });
    row.querySelectorAll('[data-pk]').forEach(posClearBad);       /* une saisie acceptée : les refus de la ligne tombent */
    const was = { lat: p.lat, lon: p.lon };
    p.lat = r7(pos.lat); p.lon = r7(pos.lon);
    if (kind === 'ref') { selR = i; sel = -1; } else { sel = i; selR = -1; afNameEnd(S.theatre, S.points, i, was); }
    persistState();
    drawRoute();
    drawRefs();
    syncRows();
    syncNames();
    renderNav();
    applyView(() => spView([p.lat, p.lon], map.getZoom()), [p.lat, p.lon]);
    syncPos(el);       /* le champ validé montre la valeur du point */
  }
}

/* Le focus va dans le champ Coordonnées du point ou de la référence i, son texte choisi */
function focusPosCoord(kind, i) {
  const el = document.querySelector((kind === 'ref' ? '#refs' : '#pts') + ' .pt-pos[data-i="' + i + '"] [data-pk="coord"]');
  if (el) { el.focus(); el.select(); }
}

/* « + Point » : après le point choisi, là où le « + » de sa branche l'aurait posé ; à la fin sans point choisi ou avec le dernier choisi : exactement aux coordonnées du dernier point (une branche nulle, que la ligne Position montre
   sans cap ni distance : on tape alors l'un puis l'autre, ou les coordonnées), au centre de la carte seulement quand la route est vide (le centre relu d'une carte déplacée est arrondi au pixel : il n'est pas le point) */
function addPointFromButton() {
  const n = S.points.length;
  let at = -1;
  if (sel >= 0 && sel < n - 1) {
    const a = S.points[sel], b = S.points[sel + 1];
    at = sel + 1;
    insertPoint(at, a.lat + (b.lat - a.lat) * INSERT_AT, a.lon + (b.lon - a.lon) * INSERT_AT);
  } else {
    const last = n ? S.points[n - 1] : null, c = last ? null : rpCentre();
    if (addPoint(last ? last.lat : c.lat, last ? last.lon : c.lng, '', true)) at = S.points.length - 1;
  }
  if (S.points.length > n && at >= 0) focusPosCoord('wp', at);
}

/* « + Réf. » : au centre de la carte, à la fin des références */
function addRefFromButton() {
  const c = rpCentre();
  if (addRef(c.lat, c.lng)) focusPosCoord('ref', S.refs.length - 1);
}

/* ============= LA RÈGLE : MESURER SUR LA CARTE (lot rp-regle-distance) ============= */
/* En mode Règle, chaque toucher ajoute un point à la règle ; deux points font un segment (cap et distance, comme les boîtes de branche).
   Rien n'est enregistré ni exporté : la règle vit ici, dans RL, et s'efface en quittant le mode. */
const RL_Z = 660;              /* le volet de la règle : au-dessus des marqueurs (600), des boîtes (620), des calques et du mode Dessin (640), sous les fenêtres (700) */
const RL_SNAP_PX = 20;         /* l'aimant : un toucher à 20 px à l'écran ou moins d'un point de la route, d'une référence ou d'un aérodrome en prend la position */
const RL_DOUBLE_PX = 3;        /* un toucher à 3 px ou moins du dernier point de la règle est ignoré */
const RL_TIE_PX = 1;           /* à égalité (à 1 px près), la route passe avant les références, puis les aérodromes */
const RL_COLOR = '#f2c14e', RL_DARK = '#1f1c16';
const RL = { pts: [], group: null, bar: null };     /* pts : [{ lat, lon }] */

function rlOn() { return tapMode === 'ruler' && !EXP.on; }

/* Le point aimanté sous un toucher (ll) : { lat, lon, d } ou null ; le plus proche à 20 px ou moins du point, ou sur son nom affiché (compté à 20 px : un point touché de plus près passe avant) ;
   la route d'abord, puis les références, puis les aérodromes affichés */
function rlSnap(ll) {
  const c = map.latLngToContainerPoint(ll);
  const mr = map.getContainer().getBoundingClientRect();
  const sx = c.x + mr.left, sy = c.y + mr.top;
  let best = null;
  const take = (q, el) => {
    let d = c.distanceTo(map.latLngToContainerPoint(q));
    if (el) {        /* le nom affiché du marqueur : son rectangle à l'écran, comme les villes */
      const r = el.getBoundingClientRect();
      if (r.width > 0 && r.height > 0 && sx >= r.left && sx <= r.right && sy >= r.top && sy <= r.bottom) d = Math.min(d, RL_SNAP_PX);
    }
    if (d <= RL_SNAP_PX && (!best || d < best.d - RL_TIE_PX)) best = { lat: q.lat, lon: q.lng, d: d };
  };
  const nameOf = mk => { const e = mk.getElement && mk.getElement(); return e ? e.querySelector('.wp-name') : null; };
  if (routeShown()) ptMarkers.forEach(mk => take(mk.getLatLng(), nameOf(mk)));
  if (DISP.refs && refGroup) refGroup.eachLayer(mk => take(mk.getLatLng(), nameOf(mk)));
  if (afLayer) {
    const pane = map.getPane('airfields');
    afLayer.eachLayer(m => {
      const heli = (m.options.icon && m.options.icon.options.className || '').indexOf('af-h') !== -1;
      if (!pane.classList.contains(heli ? 'afz10' : 'afz7')) return;       /* le zoom décide de ce qui s'affiche (voir syncAfZoom) */
      const e = m.getElement();
      take(m.getLatLng(), e ? e.querySelector('.af-name') : null);
    });
  }
  return best;
}

function rlTap(ll) {
  if (SR.open) { srClose(); return; }       /* la recherche ouverte : le toucher ferme le panneau et ne pose rien */
  const s = rlSnap(ll);
  const p = s ? { lat: s.lat, lon: s.lon } : { lat: ll.lat, lon: ll.lng };
  if (RL.pts.length) {          /* à 3 px ou moins du dernier point : un double toucher, ignoré (pas de segment nul) */
    const l = RL.pts[RL.pts.length - 1];
    if (map.latLngToContainerPoint([p.lat, p.lon]).distanceTo(map.latLngToContainerPoint([l.lat, l.lon])) <= RL_DOUBLE_PX) return;
  }
  RL.pts.push(p);
  rlRender();
}

/* Le milieu d'un segment tel qu'il est tracé (la projection est linéaire : le milieu des positions projetées) */
function rlMid(a, b) {
  const z = map.getZoom();
  const pa = map.project([a.lat, a.lon], z), pb = map.project([b.lat, b.lon], z);
  return map.unproject(L.point((pa.x + pb.x) / 2, (pa.y + pb.y) / 2), z);
}

/* Les segments : cap (vrai ou magnétique comme la navigation), distance non arrondie */
function rlSegs() {
  const ys = navIsCalc() ? navYear() : null;
  const segs = [];
  for (let i = 1; i < RL.pts.length; i++) {
    const a = RL.pts[i - 1], b = RL.pts[i];
    const l = legInfo(a, b, ys);
    segs.push({ a: a, b: b, km: l.km, text: l.cap + t(navIsMag() ? 'lb.mag' : 'lb.true') + ' · ' + fmtDist(l.km) });
  }
  return segs;
}

function rlRender() {
  if (!RL.group) return;
  RL.group.clearLayers();
  const on = rlOn();
  if (!on || !RL.pts.length) { rlSyncBar(on, []); return; }
  const segs = rlSegs();
  const ll = RL.pts.map(p => [p.lat, p.lon]);
  if (ll.length > 1) {
    L.polyline(ll, { pane: 'ruler', color: RL_DARK, weight: 5.5, opacity: 0.7, lineCap: 'round', lineJoin: 'round', interactive: false, className: 'rl-halo' }).addTo(RL.group);
    L.polyline(ll, { pane: 'ruler', color: RL_COLOR, weight: 2.5, opacity: 1, dashArray: '8 6', lineCap: 'butt', lineJoin: 'round', interactive: false, className: 'rl-line' }).addTo(RL.group);
  }
  RL.pts.forEach((p, i) => {
    L.marker([p.lat, p.lon], { pane: 'ruler', interactive: false, keyboard: false,
      icon: L.divIcon({ className: 'rl-dot-icon', iconSize: [0, 0], html: '<span class="rl-dot" data-i="' + i + '" data-lat="' + p.lat + '" data-lon="' + p.lon + '"></span>' }) }).addTo(RL.group);
  });
  segs.forEach((g, i) => {
    L.marker(rlMid(g.a, g.b), { pane: 'ruler', interactive: false, keyboard: false,
      icon: L.divIcon({ className: 'rl-label-icon', iconSize: [0, 0], html: '<span class="rl-label" data-seg="' + (i + 1) + '">' + esc(g.text) + '</span>' }) }).addTo(RL.group);
  });
  rlSyncBar(on, segs);
}

/* Le bandeau : en bas à gauche de la carte, en mode Règle seulement */
function createRulerBar() {
  const Ctl = L.Control.extend({
    options: { position: 'bottomleft' },
    onAdd: function () {
      const d = L.DomUtil.create('div', 'rl-bar');
      d.id = 'rl-bar';
      d.hidden = true;
      d.setAttribute('role', 'group');
      L.DomEvent.disableClickPropagation(d);
      L.DomEvent.disableScrollPropagation(d);
      d.addEventListener('click', e => {
        const b = e.target.closest('[data-rl]');
        if (!b) return;
        e.stopPropagation();       /* le bandeau est refait : le clic ne doit pas remonter à la carte et poser un point */
        if (b.dataset.rl === 'undo') RL.pts.pop(); else RL.pts.length = 0;
        rlRender();
      });
      return d;
    }
  });
  RL.bar = new Ctl();
  RL.bar.addTo(map);
  map.on('resize', rlFit);
  if (window.ResizeObserver) {
    const ro = new ResizeObserver(() => rlFit());
    ro.observe(map.attributionControl.getContainer());
  }
}

function rlSyncBar(on, segs) {
  const d = $('rl-bar');
  if (!d) return;
  d.hidden = !on;
  if (!on) return;
  d.setAttribute('aria-label', t('rl.aria'));
  let txt;
  if (segs.length) {
    const tot = segs.reduce((s, g) => s + g.km, 0);
    const parts = t('rl.stat', { n: segs.length }).split('{d}');
    txt = esc(parts[0]) + '<b>' + esc(fmtDist(tot)) + '</b>' + esc(parts.slice(1).join(''));
  } else txt = esc(t('rl.help'));
  let acts = '';
  if (RL.pts.length) acts += '<button type="button" class="tb-btn" data-rl="undo">' + esc(t('rl.undo')) + '</button>';
  if (segs.length) acts += '<button type="button" class="tb-btn danger" data-rl="clear">' + esc(t('rl.clear')) + '</button>';
  d.innerHTML = '<span class="rl-txt" aria-live="polite">' + txt + '</span>' + (acts ? '<span class="rl-acts">' + acts + '</span>' : '');
  rlFit();
}

/* Le bandeau tient dans la carte et ne masque pas les crédits (le « i », ou la mention ouverte) : à droite de la carte, en bas ; s'ils se touchent, il monte au-dessus */
function rlFit() {
  const d = $('rl-bar');
  if (!d || d.hidden || !map) return;
  const sz = map.getSize();
  d.style.maxWidth = Math.max(120, sz.x - 20) + 'px';
  d.style.marginBottom = '';
  const r = d.getBoundingClientRect(), ar = creditsRect();
  if (ar.width && r.right + 8 > ar.left) d.style.marginBottom = Math.round(map.getContainer().getBoundingClientRect().bottom - ar.top + 10) + 'px';
}

/* ============= CONTRÔLE DE LA CARTE : CE QUE POSE UN TOUCHER ============= */
function createTapControl() {
  const Ctl = L.Control.extend({
    options: { position: 'topright' },
    onAdd: function () {
      const d = L.DomUtil.create('div', 'tapmode tb-group');
      d.setAttribute('role', 'group');
      d.id = 'tapmode';
      d.innerHTML = '<button type="button" class="tb-btn" data-tap="wp"></button><button type="button" class="tb-btn" data-tap="ref"></button><button type="button" class="tb-btn" data-tap="read"></button><button type="button" class="tb-btn" data-tap="draw"></button><button type="button" class="tb-btn" data-tap="ruler"></button>';
      L.DomEvent.disableClickPropagation(d);
      L.DomEvent.disableScrollPropagation(d);
      d.addEventListener('click', e => {
        const b = e.target.closest('[data-tap]');
        if (b) setTapMode(b.dataset.tap);
      });
      return d;
    }
  });
  tapCtl = new Ctl();
  tapCtl.addTo(map);
  syncTapControl();
  if (window.ResizeObserver) {
    const ro = new ResizeObserver(() => fallbackLayout());
    ro.observe($('tapmode')); ro.observe($('map'));
  }
  window.addEventListener('resize', fallbackLayout);
}

/* keep : le mode revient sans rendre ce que le menu « Affichage » masque (la fin du mode cadre) */
function setTapMode(m, keep) {
  if (EXP.on && m !== 'read') return;      /* le mode cadre garde la carte en lecture : un toucher ne pose rien */
  lqClose();
  const was = tapMode;
  tapMode = m === 'ref' ? 'ref' : m === 'read' ? 'read' : m === 'draw' ? 'draw' : m === 'ruler' ? 'ruler' : 'wp';
  if (map) { if (tapMode === 'read') map.doubleClickZoom.enable(); else map.doubleClickZoom.disable(); }       /* en mode Point, un double clic pose un point, comme aujourd'hui */
  syncTapControl();
  const shown = keep ? [] : dspReveal(tapMode);   /* le mode qui édite rend ce qu'il édite */
  if (tapMode !== was || shown.length) {
    if (map) map.closePopup();
    if (tapMode !== was) {
      reliefTouchHide();
      if (was === 'draw') drExit();
      if (tapMode === 'draw') drEnter();
      if (was === 'ruler' && !EXP.on) RL.pts.length = 0;       /* quitter la règle l'efface ; le cadre de l'export la masque seulement (rlOn), elle revient avec lui */
    }
    drawLayers();   /* les objets ne sont touchables qu'en mode Lire ; une cible agit comme un aérodrome dans les deux autres */
    drawRoute();    /* les « + » d'insertion ne s'affichent pas en mode Lire */
    if (shown.indexOf('refs') !== -1 || tapMode !== was) drawRefs();   /* les références ne se glissent pas en mode Lire : refaites à chaque changement de mode, affichées ou non */
  }
  $('map').classList.toggle('rp-ruling', tapMode === 'ruler');
  rlRender();
  thrBoxRender();       /* le cartouche des menaces se cache en mode Dessin et en mode Règle */
}

function syncTapControl() {
  const d = $('tapmode');
  if (!d) return;
  d.title = t('tap.title');
  d.setAttribute('aria-label', t('tap.title'));
  d.querySelectorAll('[data-tap]').forEach(b => {
    const on = b.dataset.tap === tapMode;
    /* un bouton à icône n'est refait que si son contenu change : un toucher sur l'icône ne doit pas la détacher pendant que le clic remonte à la carte */
    const html = b.dataset.tap === 'draw' ? DR_ICONS.pen + esc(t('tap.draw')) : b.dataset.tap === 'ruler' ? DR_ICONS.ruler + esc(t('tap.ruler')) : null;
    if (html === null) b.textContent = t('tap.' + b.dataset.tap);
    else if (b.dataset.sig !== html) { b.innerHTML = html; b.dataset.sig = html; }
    b.classList.toggle('on', on);
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
  });
  fallbackLayout();
}

/* Saisie dans une rangée : l'état change, la rangée n'est pas reconstruite (le focus reste) */
function onRowInput(ev, kind) {
  const row = ev.target.closest('.pt-row');
  if (!row) return;
  const p = (kind === 'ref' ? S.refs : S.points)[parseInt(row.dataset.i, 10)];
  if (!p) return;
  const k = ev.target.dataset.k;
  if (k === 'name') p.name = ev.target.value;
  else if (k === 'alt') {
    const v = readNum(ev.target.value);
    if (v == null) return;
    const n = Math.min(99999, Math.round(v));
    p.alt = S.units.altitude === 'ft' ? n * FT_M : n;
  } else if (k === 'gs') {
    if (kind === 'ref' || parseInt(row.dataset.i, 10) === 0) return;
    if (ev.target.value.trim() === '') { delete p.gs; delete p.gsLock; delete p.gsAuto; }           /* vide : la vitesse de la route s'applique (et plus de verrou : il demande une vitesse) */
    else { const v = readSpeed(ev.target.value); if (v == null) return; p.gs = v; delete p.gsAuto; }       /* une vitesse verrouillée se saisit encore : le verrou reste ; une vitesse déduite devient une saisie */
    const lb = row.querySelector('.gs-lock');
    if (lb) gsLockSync(lb, p);
  } else if (k === 'altRef') p.altRef = ev.target.value === 'MSL' ? 'MSL' : 'AGL';
  else return;
  persistState();
  if (k === 'name') { if (kind === 'ref') drawRefs(); else drawRoute(); }
  else if (kind !== 'ref') { drawDecor(); drawTurns(); updateTimes(); }       /* altitude, référence, vitesse : boîtes, traits, virages et temps écoulés */
  renderNav();
}

/* Verrouiller la vitesse de la branche qui arrive au point i (sans p.gs : la vitesse par défaut s'écrit d'abord), ou la libérer (p.gs reste) */
function toggleSpeedLock(i) {
  const p = S.points[i];
  if (!p || i < 1) return;
  if (p.gsLock === true) rtmUnlockGs(S.points, i); else if (!rtmLockGs(S.points, i, S.groundSpeed)) return;       /* sans vitesse ni vitesse par défaut, rien à verrouiller */
  afterEdit(true);
  const again = document.querySelector('#pts .pt-row[data-i="' + i + '"] .gs-lock');      /* les lignes sont refaites : le focus revient au cadenas de la même ligne */
  if (again) again.focus();
}
/* Appliquer : les vitesses recommandées du tronçon orange qui arrive au point b, écrites (entier de l'unité affichée) dans ses branches libres */
function roundSpeed(kmh) { const n = Math.min(GS_MAX_IN, Math.max(1, speedDisp(kmh))); return S.units.distance === 'nm' ? r4(n * NM_KM) : n; }
function applyAmb(b) {
  if (!rtmApply(S.points, timing().h, b, roundSpeed)) return;
  afterEdit(true);
  const left = [...document.querySelectorAll('#pts-bans [data-apply], #nav-amb [data-apply]')].filter(x => x.offsetParent !== null);       /* seul le bandeau visible (onglet Route ou Navigation) reçoit le focus */                  /* le focus va à « Appliquer » du bandeau suivant, sinon au champ de la marge */
  const nxt = left.find(x => parseInt(x.dataset.apply, 10) > b) || left[0];
  if (nxt) nxt.focus(); else $('mg-def').focus();
}
function onRowChange(ev, kind) {
  const row = ev.target.closest('.pt-row');
  const k = ev.target.dataset.k;
  if (!row || (k !== 'alt' && k !== 'gs')) return;
  const p = (kind === 'ref' ? S.refs : S.points)[parseInt(row.dataset.i, 10)];
  if (!p) return;
  if (k === 'alt') ev.target.value = altValue(p.alt);
  else if (kind !== 'ref' && parseInt(row.dataset.i, 10) > 0) ev.target.value = gsFieldInfo(p, parseInt(row.dataset.i, 10), timing()).value;
}

function onRowClick(ev, kind) {
  const row = ev.target.closest('.pt-row');
  if (!row) return;
  const i = parseInt(row.dataset.i, 10);
  const btn = ev.target.closest('button');
  if (!btn) return;
  const list = kind === 'ref' ? S.refs : S.points;
  if (btn.dataset.act === 'delete') { if (kind === 'ref') deleteRef(i); else deletePoint(i); }
  else if (btn.dataset.act === 'gslock' && kind !== 'ref') toggleSpeedLock(i);
  else if (btn.dataset.act === 'select' && list[i]) {
    if (rpPhone()) rpSetTab('map');       /* au téléphone, le numéro ou la lettre touché mène à la carte */
    applyView(() => spView([list[i].lat, list[i].lon], map.getZoom()), [list[i].lat, list[i].lon]);
    if (kind === 'ref') selectRef(i); else selectPoint(i);
  }
}

/* ============= RECHERCHE SUR LA CARTE ============= */
/* Une loupe sous le zoom ; son panneau à droite : un champ, une croix, au plus 8 résultats. Choisir centre la carte (zoom 11 au moins)
   et signale la position par un anneau qui pulse 3 s ; cela n'ajoute jamais rien à la route. */
const SR_MIN = 2;              /* caractères avant la liste */
const SR_ROWS = 8;             /* rangées au plus */
const SR_ZOOM = 11;            /* zoom de la carte après le choix : celui-ci au moins */
const SR_RING_MS = 3000;       /* l'anneau reste 3 s */
const SR = { open: false, q: '', rows: [], active: 0, ring: null, ringTimer: 0, norms: {} };

/* Sans accents ni majuscules : décomposition NFD, marques retirées, minuscules */
function srNorm(s) { return String(s).normalize('NFD').replace(/\p{M}/gu, '').toLowerCase(); }

/* La position du nom d'un objet de calque : celle de son nom (zone, orbite, boîte), son centre (cercle), sa position (point) */
function cfNameAt(it) {
  if (it.type === 'zone') {
    const pts = it.points;
    return (it.kind === 'corridor' || it.kind === 'flot') ? pts[Math.floor(pts.length / 2)] : cfMean(pts);
  }
  if (it.type === 'orbit') return cfOrbitGeom(it).nameAt;
  if (it.type === 'box') return cfBoxGeom(it).nameAt;
  return [it.lat, it.lon];
}

/* Tout ce qui se cherche, sur le théâtre en cours : points de la route, références, objets nommés des calques visibles, aérodromes
   et hélistations, villes. kind : l'ordre des genres (0 point · 1 référence · 2 objet de calque · 3 aérodrome ou hélistation · 4 ville) */
function srItems() {
  const out = [];
  const add = (kind, name, lat, lon, genre) => { if (typeof name === 'string' && name !== '') out.push({ kind: kind, name: name, nn: srNorm(name), lat: lat, lon: lon, genre: genre }); };
  S.points.forEach((p, i) => add(0, p.name, p.lat, p.lon, t('sr.k.wp', { n: i + 1 })));
  S.refs.forEach((p, i) => add(1, p.name, p.lat, p.lon, t('sr.k.ref', { n: i + 1 })));
  CF_LAYERS.forEach(l => {
    if (!l.visible) return;
    l.items.forEach(it => {
      if (it.type === 'text' || typeof it.name !== 'string' || it.name.trim() === '') return;
      const at = cfNameAt(it);
      add(2, it.name, at[0], at[1], l.name);
    });
  });
  const af = airfieldsOf(S.theatre);
  if (af) af.forEach(a => add(3, a[0], a[1], a[2], t(a[3] === 'h' ? 'sr.k.hp' : 'sr.k.af')));
  const tw = townsOf(S.theatre);
  if (tw) {
    if (!SR.norms[S.theatre]) SR.norms[S.theatre] = tw.map(a => srNorm(a[0]));
    const nn = SR.norms[S.theatre], g = t('sr.k.town');
    tw.forEach((a, i) => { if (a[0] !== '') out.push({ kind: 4, name: a[0], nn: nn[i], lat: a[1], lon: a[2], genre: g }); });
  }
  return out;
}

/* La requête passe par norm puis trim ; rang 0 : le nom commence par elle ; rang 1 : un de ses mots (suites de lettres et de chiffres)
   commence par elle ; rang 2 : il la contient. Tri : rang, genre, nom normalisé (unités de code), nom ; les 8 premiers. */
function srSearch(q) {
  const k = srNorm(q).trim();
  if (k.length < SR_MIN) return null;
  const hits = [];
  srItems().forEach(it => {
    let rank = -1;
    if (it.nn.startsWith(k)) rank = 0;
    else if (it.nn.split(/[^\p{L}\p{N}]+/u).some(w => w !== '' && w.startsWith(k))) rank = 1;
    else if (it.nn.indexOf(k) !== -1) rank = 2;
    if (rank >= 0) { it.rank = rank; hits.push(it); }
  });
  hits.sort((a, b) => (a.rank - b.rank) || (a.kind - b.kind) || (a.nn < b.nn ? -1 : a.nn > b.nn ? 1 : 0) || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
  return hits.slice(0, SR_ROWS);
}

function srPlace() {
  const p = $('sr-panel');
  if (!p || !map) return;
  const sz = map.getSize();
  p.style.width = Math.max(120, Math.min(340, sz.x - 70)) + 'px';
  /* le haut du panneau est aligné sur celui de la loupe */
  const btn = document.querySelector('.rp-search-btn');
  p.style.top = '0px';
  p.style.top = (btn.getBoundingClientRect().top - p.getBoundingClientRect().top) + 'px';
  /* écran étroit : le panneau ainsi posé croise la barre des modes ; il s'ouvre alors 6 px sous elle */
  const tm = document.querySelector('.tapmode'), bar = tm && tm.getClientRects().length ? tm.getBoundingClientRect() : null;
  if (bar) {
    const r = p.getBoundingClientRect();
    if (r.left < bar.right && r.right > bar.left && r.top < bar.bottom && r.bottom > bar.top) p.style.top = (parseFloat(p.style.top) + bar.bottom + 6 - r.top) + 'px';
  }
  /* la liste défile plutôt que de déborder de la carte */
  const top = p.getBoundingClientRect().top - map.getContainer().getBoundingClientRect().top;
  const list = $('sr-list');
  list.style.maxHeight = Math.max(44, sz.y - top - 44 - 4 - 12) + 'px';
  /* clavier de l'écran ouvert, la carte n'a que la place qui reste : si la liste n'y montre pas quatre lignes, le panneau remonte sous la barre des modes (sans plus s'aligner sur la loupe) */
  if (UIKB.on && bar && sz.y - top - 44 - 4 - 12 < 4 * 44) {
    const mt = map.getContainer().getBoundingClientRect().top, cb = (p.offsetParent || map.getContainer()).getBoundingClientRect().top;
    const want = tm.getBoundingClientRect().bottom + 6;                          /* le haut voulu, dans l'écran */
    if (want < p.getBoundingClientRect().top) { p.style.top = (want - cb) + 'px'; list.style.maxHeight = Math.max(44, sz.y - (want - mt) - 44 - 4 - 12) + 'px'; }
  }
}

function srRender() {
  const list = $('sr-list'), input = $('sr-in');
  const rows = srSearch(SR.q);
  SR.rows = rows || [];
  if (SR.active >= SR.rows.length) SR.active = Math.max(0, SR.rows.length - 1);
  if (!rows) {
    list.hidden = true;
    list.innerHTML = '';
    input.removeAttribute('aria-activedescendant');
    input.setAttribute('aria-expanded', 'false');
    return;
  }
  list.hidden = false;
  input.setAttribute('aria-expanded', 'true');
  if (!rows.length) {
    list.innerHTML = '<div class="sr-row none" role="presentation"><span class="sr-nm">' + esc(t('sr.none')) + '</span></div>';
    input.removeAttribute('aria-activedescendant');
  } else {
    list.innerHTML = rows.map((r, i) =>
      '<div class="sr-row' + (i === SR.active ? ' active' : '') + '" role="option" id="sr-opt-' + i + '" data-i="' + i + '" aria-selected="' + (i === SR.active ? 'true' : 'false') + '">' +
      '<span class="sr-nm">' + esc(r.name) + '</span><span class="sr-kd">' + esc(r.genre) + '</span></div>').join('');
    input.setAttribute('aria-activedescendant', 'sr-opt-' + SR.active);
  }
  srPlace();
}

function srSetActive(i, scroll) {
  if (!SR.rows.length) return;
  SR.active = Math.max(0, Math.min(SR.rows.length - 1, i));
  const list = $('sr-list');
  list.querySelectorAll('.sr-row[data-i]').forEach(r => {
    const on = parseInt(r.dataset.i, 10) === SR.active;
    r.classList.toggle('active', on);
    r.setAttribute('aria-selected', on ? 'true' : 'false');
    if (on && scroll) r.scrollIntoView({ block: 'nearest' });
  });
  $('sr-in').setAttribute('aria-activedescendant', 'sr-opt-' + SR.active);
}

function srOpen() {
  if (!map || SR.open) return;
  SR.open = true;
  document.querySelector('.rp-search-btn').setAttribute('aria-expanded', 'true');
  const p = $('sr-panel'), input = $('sr-in');
  p.hidden = false;
  input.value = SR.q;
  SR.active = 0;
  srRender();
  srPlace();
  input.focus();
  input.select();
}

function srClose() {
  if (!SR.open) return;
  SR.open = false;
  document.querySelector('.rp-search-btn').setAttribute('aria-expanded', 'false');
  $('sr-panel').hidden = true;
  const input = $('sr-in');
  if (document.activeElement === input) input.blur();
}

/* L'anneau : sur la position, un cercle de 3 px de trait qui passe de 12 à 44 px en s'effaçant, trois fois 1 s, puis retiré ;
   un nouveau choix remplace celui qui est en cours */
function srRing(lat, lon) {
  srClearRing();
  SR.ring = L.marker([lat, lon], { pane: 'ring', interactive: false, keyboard: false,
    icon: L.divIcon({ className: 'sr-ring-icon', iconSize: [0, 0], iconAnchor: [0, 0], html: '<span class="sr-ring"></span>' }) }).addTo(map);
  SR.ringTimer = setTimeout(srClearRing, SR_RING_MS);
}
function srClearRing() {
  clearTimeout(SR.ringTimer);
  SR.ringTimer = 0;
  if (SR.ring) { map.removeLayer(SR.ring); SR.ring = null; }
}

/* Choisir : le panneau se ferme, la carte se centre sur le résultat (zoom courant, 11 au moins, sans animation), l'anneau pulse ;
   rien n'est ajouté à la route */
function srChoose(i) {
  const r = SR.rows[i];
  if (!r) return;
  srClose();
  map.setView([r.lat, r.lon], Math.max(map.getZoom(), SR_ZOOM), { animate: false });
  srRing(r.lat, r.lon);
}

function srSyncTexts() {
  const b = document.querySelector('.rp-search-btn');
  if (!b) return;
  b.title = t('sr.title');
  b.setAttribute('aria-label', t('sr.title'));
  const input = $('sr-in');
  input.placeholder = t('sr.ph');
  input.setAttribute('aria-label', t('sr.title'));
  const x = $('sr-x');
  x.title = t('sr.close');
  x.setAttribute('aria-label', t('sr.close'));
  if (SR.open) srRender();
}

function createSearchControl() {
  const Ctl = L.Control.extend({
    options: { position: 'topleft' },
    onAdd: function () {
      const d = L.DomUtil.create('div', 'leaflet-control rp-search');
      d.innerHTML =
        '<div class="leaflet-bar"><a class="rp-search-btn" href="#" role="button" aria-haspopup="dialog" aria-expanded="false" aria-controls="sr-panel">' +
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><circle cx="10" cy="10" r="6.5"/><path d="M15 15l6 6"/></svg></a></div>' +
        '<div class="sr-panel" id="sr-panel" role="search" hidden>' +
        '<div class="sr-head"><input class="sr-in" id="sr-in" type="search" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="search" role="combobox" aria-autocomplete="list" aria-controls="sr-list" aria-expanded="false">' +
        '<button type="button" class="sr-x" id="sr-x">&times;</button></div>' +
        '<div class="sr-list" id="sr-list" role="listbox" hidden></div></div>';
      L.DomEvent.disableClickPropagation(d);
      L.DomEvent.disableScrollPropagation(d);
      d.querySelector('.rp-search-btn').addEventListener('click', ev => { ev.preventDefault(); if (SR.open) srClose(); else srOpen(); });
      const input = d.querySelector('#sr-in');
      input.addEventListener('input', () => { SR.q = input.value; SR.active = 0; srRender(); });
      input.addEventListener('keydown', ev => {
        ev.stopPropagation();           /* ni la carte ni la page ne lisent les touches du champ */
        if (ev.key === 'ArrowDown') { ev.preventDefault(); srSetActive(SR.active + 1, true); }
        else if (ev.key === 'ArrowUp') { ev.preventDefault(); srSetActive(SR.active - 1, true); }
        else if (ev.key === 'Enter') { ev.preventDefault(); if (SR.rows.length) srChoose(SR.active); }
        else if (ev.key === 'Escape') { ev.preventDefault(); srClose(); }
      });
      d.querySelector('#sr-x').addEventListener('click', () => srClose());
      const list = d.querySelector('#sr-list');
      list.addEventListener('click', ev => {
        const row = ev.target.closest ? ev.target.closest('.sr-row[data-i]') : null;
        if (row) srChoose(parseInt(row.dataset.i, 10));
      });
      list.addEventListener('mousemove', ev => {
        const row = ev.target.closest ? ev.target.closest('.sr-row[data-i]') : null;
        if (row && parseInt(row.dataset.i, 10) !== SR.active) srSetActive(parseInt(row.dataset.i, 10), false);
      });
      return d;
    }
  });
  new Ctl().addTo(map);
  document.addEventListener('keydown', ev => { if (ev.key === 'Escape' && SR.open) { ev.preventDefault(); srClose(); } });
  map.on('resize', () => { if (SR.open) srPlace(); });
  srSyncTexts();
}

/* ============= LA CARTE SUR TOUTE LA FENÊTRE (le bouton sous la loupe) =============
   Un contrôle Leaflet en haut à gauche, sous la loupe, du dessin de la loupe (une barre Leaflet, 34 px dehors tout ; 44 px au doigt, dans la règle des commandes de la carte).
   Il pose ou retire SP.full.user (spFull) : la carte prend toute la fenêtre, sous la barre du haut, à toutes les largeurs (le CSS de body.rp-mapfull : sous 1 024 px la carte au-dessus du panneau passe en grand,
   au-delà la grille de cols_block.py se réduit à la carte). Rien n'est écrit : ni rp_cols_v1, ni rp_split_v1, ni rp_split_land_v1 ; un rechargement revient au panneau. */
const RP_FULL_ICON = {
  on: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M2 7V2h5M11 2h5v5M16 11v5h-5M7 16H2v-5"/></svg>',
  off: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M7 2v5H2M16 7h-5V2M11 16v-5h5M2 11h5v5"/></svg>'
};
function rpFullSync() {
  const b = document.querySelector('.rp-full-btn');
  if (!b) return;
  const on = !!SP.full.user, lbl = t(on ? 'map.fullOff' : 'map.full');
  if (b.getAttribute('aria-pressed') !== String(on) || !b.firstChild) b.innerHTML = RP_FULL_ICON[on ? 'off' : 'on'];
  b.setAttribute('aria-pressed', on ? 'true' : 'false');
  b.title = lbl;
  b.setAttribute('aria-label', lbl);
}
function createFullControl() {
  const Ctl = L.Control.extend({
    options: { position: 'topleft' },
    onAdd: function () {
      const d = L.DomUtil.create('div', 'leaflet-bar leaflet-control rp-full');
      d.innerHTML = '<a class="rp-full-btn" href="#" role="button" aria-pressed="false"></a>';
      L.DomEvent.disableClickPropagation(d);
      L.DomEvent.disableScrollPropagation(d);
      d.querySelector('.rp-full-btn').addEventListener('click', ev => { ev.preventDefault(); spFull('user', !SP.full.user); });
      return d;
    }
  });
  new Ctl().addTo(map);
  rpFullSync();
  /* Échap rend le panneau, quand rien d'autre ne prend la touche : le dessin, l'export, la recherche, les menus et les fenêtres la gardent (elle ferme d'abord ce qui est ouvert) */
  document.addEventListener('keydown', ev => {
    if (ev.key !== 'Escape' || ev.defaultPrevented || !SP.full.user || drOn() || EXP.on || SR.open || DSP.open || MN.cur || RT_MODALS.some(rtVisible) || uiModalsOpen().length) return;
    ev.preventDefault();
    spFull('user', false);
  });
}

/* ============= FICHIERS ============= */
function fallbackDownload(blob, fname, toastMsg) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = fname;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  if (toastMsg) showToast(toastMsg, { type: 'ok' });
}

/* Met une route lue à la place de la route en cours (unités, théâtre, cap et déclinaison compris ; la couche et la grille restent) */
function setRoute(route, noKey) {
  PROF.topM = null;      /* une route lue prend la place de la route active, son rid reste : le haut du profil revient à Auto */
  if (S.theatre !== route.theatre) RL.pts.length = 0;      /* arriver sur un autre théâtre vide la règle (le mode Règle reste) */
  S.name = route.name;
  S.theatre = route.theatre;
  mpTheatreWrite(S.theatre);
  S.units = route.units;
  if (!noKey) mpUnitsWrite();
  S.navDisplay = route.navDisplay;
  S.groundSpeed = route.groundSpeed;
  S.speedMargin = route.speedMargin;
  S.legBoxes = route.legBoxes;
  S.turnBank = route.turnBank;
  S.points = route.points;
  S.refs = route.refs;
  const ar = RSET.routes[RSET.active];       /* la date de la route lue (fichier) passe à la route active ; sans date : aucune (une route remplacée ne garde pas celle de la précédente) */
  if (ar) { if (magRouteDate(route.missionDate) !== '') ar.missionDate = route.missionDate; else delete ar.missionDate; }
  sel = -1; selR = -1;
  resolveLayer();
  persistState();
  renderAll();
  setBase();
  frameRoute();
}

/* Les refus d'un fichier, communs à la suite (mêmes textes au Route Planner, au Datacard Generator, à HQ et au Briefing Generator) :
   la valeur de « format » du fichier (« inconnu » sans format), puis la liste de ce que l'entrée lit */
function rejectFormat(parsed, kinds) {
  const f = (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) ? parsed.format : undefined;
  const x = ((typeof f === 'string' && f !== '') || typeof f === 'number') ? String(f) : t('rej.unknown');
  showToast(t('rej.format', { x: x, list: kinds.map(k => t('fmt.' + k)).join(', ') }), { type: 'err' });
}
function rejectMsg(key) { showToast(t(key), { type: 'err' }); }
/* un format reconnu dont le contenu est inutilisable : une route sans liste de points, un jeu sans liste de routes ou sans aucune route à points */
function rejectIncomplete(fmt) { showToast(t('rej.incomplete', { x: fmt }), { type: 'err' }); }
function isPlainObj(o) { return !!o && typeof o === 'object' && !Array.isArray(o); }

/* « Ouvrir » : le contenu décide — un zip qui porte package.json est un paquet de vol, sinon un .cf (zip de CombatFlite) ; un texte qui commence par « presets »
   est un fichier du Route Tool (fenêtre de choix), sinon un JSON : jeu de routes, paquet de vol ou route dcs-route-v1 */
function openRouteFile(file, what) {
  readFileBytes(file, async bytes => {
    if (zipIsZip(bytes)) {          /* un .cf (zip de CombatFlite) se reconnaît à ses deux premiers octets, « PK » ; un paquet en .zip, à son package.json (lu par le lecteur de la fenêtre d'import) */
      let ptext = null;
      try { ptext = await impZipText(bytes); } catch (e) { console.warn('[RP] archive illisible', e); rejectMsg('rej.zip'); return; }
      if (ptext === null) {
        if (/\.cf$/i.test(file.name || '') || zipFindEntry(bytes)) {      /* un .cf (par son nom ou son mission.xml) garde les messages de CombatFlite */
          cfRead(bytes, file.name).then(res => openCfImport(file.name, res))
            .catch(e => { console.warn('[RP] CombatFlite :', e); showToast(t(e && e.message === 'nods' ? 'err.cfBrowser' : 'err.cf'), { type: 'err' }); });
          return;
        }
        rejectMsg('rej.zip');
        return;
      }
      let pparsed;
      try { pparsed = JSON.parse(ptext.charCodeAt(0) === 0xFEFF ? ptext.slice(1) : ptext); } catch (e) { console.warn('[RP] paquet : JSON illisible', e); rejectMsg('rej.json'); return; }
      if (!isPlainObj(pparsed) || PACKAGE_FORMATS.indexOf(pparsed.format) < 0) { rejectFormat(pparsed, ['pkg']); return; }      /* un zip ne porte qu'un paquet (ou un .cf) */
      impOpen({ opener: impOpener(), parsed: pparsed, name: file.name });
      return;
    }
    const text = bytesToText(bytes);
    if (/^\s*presets/.test(text)) {
      const data = parseRouteTool(text);
      if (!data || !data.routes.length) { showToast(t('err.rt'), { type: 'err' }); return; }
      openRouteToolModal(file.name, data);
      return;
    }
    let parsed;
    try { parsed = JSON.parse(text); } catch (e) { console.warn('[RP] JSON illisible', e); rejectMsg('rej.json'); return; }
    /* what : le bouton qui a fait choisir le fichier (« route », « layers »). Une sauvegarde du travail donnée à l'un de ces boutons ne s'ouvre pas : on y prend ce que dit le bouton (une liste à cocher).
       Sans what (« Ouvrir » du profil Mission Map), elle s'ouvre tout entière, par le shell. Un jeu de routes donné au bouton des routes suit la même liste ; tout autre fichier garde son effet, quel que soit le bouton. */
    if (isPlainObj(parsed) && parsed.format === WORK_FORMAT) {
      if (what === 'route') { rpPickRoutes(workRoutes(parsed), file.name, 'pick.file.work'); return; }
      if (what === 'layers') { rpPickLayers(parsed, file.name); return; }
      workHand(text, file.name);       /* un travail de Mission Plan : le shell l'ouvre */
      return;
    }
    if (isPlainObj(parsed) && parsed.format === SET_FORMAT) {
      if (what === 'route') { rpPickRoutes(parsed, file.name, 'pick.file.set'); return; }
      openRouteSet(parsed);
      return;
    }
    if (isPlainObj(parsed) && PACKAGE_FORMATS.indexOf(parsed.format) >= 0) { impOpen({ opener: impOpener(), parsed: parsed, name: file.name }); return; }
    if (isPlainObj(parsed) && parsed.format === LAYERS_FORMAT) { openLayersFile(parsed); return; }       /* un fichier de calques seul : tous ses calques s'ajoutent, la route n'est pas touchée */
    const res = parseRoute(parsed);
    if (!res) {
      if (isPlainObj(parsed) && parsed.format === FORMAT_ID) rejectIncomplete(FORMAT_ID);      /* une route dcs-route-v1 sans liste de points */
      else rejectFormat(parsed, ['route', 'set', 'pkg', 'cf', 'rt']);
      return;
    }
    /* « layers » : des calques qui s'ajoutent aux calques présents (un même id remplace le sien) ; sans route dans le fichier, la route n'est pas touchée */
    const lays = Array.isArray(parsed.layers) ? parsed.layers.map(cfLayer).filter(Boolean) : [];
    if (!res.route.points.length && lays.length) {
      cfMerge(lays);
      if (layersChanged()) showToast(t(cfOne(lays.length) ? 'toast.layersAdded.1' : 'toast.layersAdded.n', { n: lays.length }), { type: 'ok', ms: 4500 });
      return;
    }
    openAsRoute(res.route, () => {
      let msg = (res.dropped ? t('toast.openedDropped', { n: res.dropped }) : t('toast.opened')) +
        (res.droppedRefs ? ' · ' + t('toast.refsDropped', { n: res.droppedRefs }) : '');
      if (lays.length) { cfMerge(lays); if (layersChanged()) msg += ' · ' + t(cfOne(lays.length) ? 'toast.cfShown.1' : 'toast.cfShown.n', { n: lays.length }); }
      return msg;
    });
  }, () => rejectMsg('rej.json'));
}

/* Un fichier { format: 'dcs-layers-v1', layers: [ … ] } : ses calques (quelle que soit leur source) s'ajoutent par cfMerge ; un calque Battleground ainsi ouvert reste en mémoire */
function openLayersFile(parsed) {
  const lays = Array.isArray(parsed.layers) ? parsed.layers.map(cfLayer).filter(Boolean) : [];
  if (!lays.length) { rejectIncomplete(LAYERS_FORMAT); return; }
  cfMerge(lays);
  if (layersChanged()) showToast(t(cfOne(lays.length) ? 'toast.layersAdded.1' : 'toast.layersAdded.n', { n: lays.length }), { type: 'ok', ms: 4500 });
}

/* ---------- « Importer une route… » et « Importer des calques… » donnés à une sauvegarde du travail : une liste à cocher (impPick, import_block.py) ---------- */
/* Les routes (celles qui ont au moins un point) d'une sauvegarde (workRoutes) ou d'un jeu de routes ; la fenêtre : une ligne par route (nom, théâtre, points, « visible sur ce théâtre » pour un autre théâtre que le courant),
   rien de coché. Une seule route s'importe sans liste. Sans route à points : « Aucune route dans cette sauvegarde. » (un jeu de routes : son refus d'avant, « incomplet »). */
function rpPickRoutes(set, fname, fileKey) {
  const rr = isPlainObj(set) ? readRoutes(set.routes, THEATRE_IDS.indexOf(set.theatre) !== -1 ? set.theatre : S.theatre) : null;
  const list = rr ? rr.routes.filter(r => r.points.length) : [];
  if (!list.length) { if (fileKey === 'pick.file.set') rejectIncomplete(SET_FORMAT); else showToast('\u26a0 ' + t('rej.noRoute'), { type: 'err' }); return; }
  if (list.length === 1) { rpAddRoutes(list); return; }
  syncActive();
  impPick({
    title: t('pick.routes.title'), file: t(fileKey, { name: fname }), count: t('pick.count.routes', { n: list.length }), note: t('pick.note.routes'), opener: impOpener(),
    rows: list.map(r => ({ name: r.name !== '' ? r.name : t('rs.unnamed'), tag: r.theatre, state: [rpPtsText(r.points.length)].concat(r.theatre !== S.theatre ? [t('pick.state.theatre')] : []).join(' \u00b7 ') })),
    go: ranks => rpAddRoutes(ranks.map(i => list[i]))
  });
}
function rpPtsText(n) { return t((CURRENT_LANG === 'fr' ? n <= 1 : n === 1) ? 'pick.pts.1' : 'pick.pts', { n: n }); }
/* Ajoute des routes lues (readRoutes) au jeu : chacune avec un rid neuf, sans lien de groupe ; celles du théâtre courant rejoignent RSET.routes (la route active vide, sans nom ni groupe, est remplacée), les autres RSET.hidden, sur leur théâtre.
   Une route de trop sur un théâtre (12 au plus) : rien n'entre. La première route ajoutée du théâtre courant devient la route active et se cadre. Références, unités et réglages ne bougent pas. Rend vrai si des routes sont entrées. */
function rpAddRoutes(list) {
  syncActive();
  const C = S.theatre, cur = RSET.routes[RSET.active];
  const hasHere = list.some(r => r.theatre === C), swap = hasHere && !!cur && routeIsEmpty(cur);
  const per = {};
  list.forEach(r => { per[r.theatre] = (per[r.theatre] || 0) + 1; });
  const have = th => th === C ? RSET.routes.length - (swap ? 1 : 0) : (RSET.hidden || []).filter(x => x.theatre === th).length;
  if (Object.keys(per).some(th => have(th) + per[th] > MAX_ROUTES)) { showToast(t('toast.routesMax'), { type: 'err' }); return false; }
  const taken = ridsInUse();
  const made = list.map(r => {
    const rid = newRid(taken);
    taken.add(rid);
    const o = { rid: rid, name: r.name, points: r.points, flight: null, theatre: r.theatre };
    if (magRouteDate(r.missionDate) !== '') o.missionDate = r.missionDate;
    return o;
  });
  const here = made.filter(r => r.theatre === C);
  if (swap) RSET.routes.splice(RSET.active, 1);
  RSET.hidden = (RSET.hidden || []).concat(made.filter(r => r.theatre !== C));
  const first = RSET.routes.length;
  RSET.routes = RSET.routes.concat(here);
  if (here.length) { RSET.active = first; S.name = here[0].name; S.points = here[0].points; }
  sel = -1; selR = -1;
  persistState();
  renderAll();
  if (here.length) frameRoute();
  showToast(t(made.length === 1 ? 'toast.routesPicked.1' : 'toast.routesPicked.n', { n: made.length }), { type: 'ok' });
  return true;
}
/* Les calques de route_layers_v1 d'une sauvegarde (ceux du Battleground n'y sont jamais) ; ligne : nom, Dessin ou CombatFlite, n objets, « déjà présent » si son id est sur la carte. Un seul calque s'ajoute sans liste.
   Ils s'ajoutent par cfMerge : un calque de même id est mis à jour ; la route n'est pas touchée. */
function rpPickLayers(parsed, fname) {
  const doc = workPart(parsed, KEY_LAYERS);
  const list = isPlainObj(doc) && doc.format === LAYERS_FORMAT && Array.isArray(doc.layers) ? doc.layers.map(cfLayer).filter(l => l && !cfIsBg(l)) : [];
  if (!list.length) { showToast('\u26a0 ' + t('rej.noLayer'), { type: 'err' }); return; }
  const add = ls => { cfMerge(ls); if (layersChanged()) showToast(t(cfOne(ls.length) ? 'toast.layersPicked.1' : 'toast.layersPicked.n', { n: ls.length }), { type: 'ok', ms: 4500 }); };
  if (list.length === 1) { add(list); return; }
  impPick({
    title: t('pick.layers.title'), file: t('pick.file.work', { name: fname }), count: t('pick.count.layers', { n: list.length }), note: t('pick.note.layers'), opener: impOpener(),
    rows: list.map(l => ({ name: l.name !== '' ? l.name : t('rs.unnamed'), tag: t(l.source.kind === 'drawn' ? 'pick.src.draw' : 'pick.src.cf'),
      state: [t((CURRENT_LANG === 'fr' ? l.items.length <= 1 : l.items.length === 1) ? 'pick.obj.1' : 'pick.obj', { n: l.items.length })].concat(CF_LAYERS.some(x => x.id === l.id) ? [t('pick.state.there')] : []).join(' \u00b7 ') })),
    go: ranks => add(ranks.map(i => list[i]))
  });
}

/* Ce que « Remplacer » garde pour « Restaurer » : toutes les clés de contenu des outils du Flight Leader (GS_CONTENT_KEYS, bloc des groupes partagés)
   et l'état en mémoire (la route, le jeu de routes, les calques) */
function rpMem() { syncActive(); return { S: JSON.parse(JSON.stringify(S)), RSET: JSON.parse(JSON.stringify(RSET)), layers: JSON.parse(JSON.stringify(CF_LAYERS)) }; }
function rpBack(m) {
  S = m.S; RSET = m.RSET; CF_LAYERS = m.layers;
  PROF.topM = null;      /* « Restaurer » : le jeu d'avant revient, le haut du profil repart de Auto */
  const r = RSET.routes[RSET.active];
  if (r) { S.name = r.name; S.points = r.points; }       /* la route active et S partagent leurs points, comme avant */
  sel = -1; selR = -1;
  resolveLayer();
  renderAll();
  renderLayers(); drawLayers(); drAfterLayers();
  setBase();
  frameRoute();
  rpMark();
}
/* ============= « EFFACER » : CHOISIR CE QUI S'EFFACE ============= */
/* Six ensembles, dans cet ordre. Les dessins et les symboles OTAN sont les objets des calques dessinés (source « drawn ») ; les calques importés sont ceux d'un
   fichier CombatFlite. Les routes : la sélectionnée (nom et points ; les groupes qui la suivaient ne la suivent plus) ou toutes (il reste une route vide, sans lien, active ; les groupes qui les suivaient ne les suivent plus). */
const CLR_SETS = ['one', 'routes', 'refs', 'draw', 'sym', 'layers'];
const CLR = { checked: new Set() };

function clrItems(sym) {
  let n = 0;
  drDrawn().forEach(l => l.items.forEach(it => { if ((it.type === 'symbol') === sym) n++; }));
  return n;
}

function clrCounts() {
  syncActive();
  return {
    one: S.points.length,
    routes: (RSET.routes.length === 1 && routeIsEmpty(RSET.routes[0]) && !RSET.routes[0].name) ? 0 : RSET.routes.length,
    refs: S.refs.length,
    draw: clrItems(false),
    sym: clrItems(true),
    layers: CF_LAYERS.filter(l => l.source.kind !== 'drawn').length
  };
}

/* Un ensemble a de quoi s'effacer : la route sélectionnée, si elle a des points ou un nom */
function clrHas(c, k) { return k === 'one' ? (c.one > 0 || S.name !== '') : c[k] > 0; }

function clrRender() {
  const c = clrCounts();
  CLR_SETS.forEach(k => { if (!clrHas(c, k)) CLR.checked.delete(k); });
  $('clr-list').innerHTML = CLR_SETS.map(k => {
    /* « Toutes les routes » cochée : la route sélectionnée reste cochée, mais inactive (elle part avec les autres) */
    const off = !clrHas(c, k) || (k === 'one' && CLR.checked.has('routes'));
    const right = k === 'one' ? (S.name !== '' ? S.name : t('rs.unnamed')) + ' · ' + ptsText(c.one) : k === 'routes' ? t(c.routes === 1 ? 'clr.routes.1' : 'clr.routes.n', { n: c.routes }) : String(c[k]);
    return '<label class="rt-row' + (off ? ' off' : '') + '"><input type="checkbox" data-k="' + k + '"' + (CLR.checked.has(k) ? ' checked' : '') + (off ? ' disabled' : '') + '>' +
      '<span class="rt-nm">' + esc(t('clr.' + k)) + '</span><span class="rt-n">' + esc(right) + '</span></label>';
  }).join('');
  $('clr-go').disabled = !CLR_SETS.some(k => CLR.checked.has(k) && clrHas(c, k));
  $('clr-all').disabled = false;       /* « Tout effacer » efface aussi les groupes et les datacards : il reste possible quand le Route Planner est vide */
}

function openClearModal(opener) {
  const c = clrCounts();
  CLR.checked = new Set(clrHas(c, 'one') ? ['one'] : []);
  clrRender();
  rtShow('clr-modal', opener, 'clr-cancel');
  /* le focus va à la première case active, sinon à « Annuler » */
  const first = $('clr-list').querySelector('input:not(:disabled)');
  if (first) first.focus({ preventScroll: true });
}

/* Efface ces ensembles (liste de clés) ; le théâtre, les unités, les réglages et le fond ne bougent pas */
function clrRun(keys) {
  const c = clrCounts();
  const what = CLR_SETS.filter(k => keys.indexOf(k) !== -1 && clrHas(c, k));
  if (!what.length) return;
  const has = k => what.indexOf(k) !== -1;
  if (has('one') || has('routes')) PROF.topM = null;      /* « Effacer » une route ou toutes : les points partent, le rid reste ; le haut du profil revient à Auto */
  const before = rpRids(), activeRid = RSET.routes[RSET.active].rid;
  if (has('routes')) {
    RSET.routes = [blankRoute()]; RSET.active = 0;       /* les routes du théâtre courant seulement : celles des autres théâtres restent */
    S.name = ''; S.points = RSET.routes[0].points;
  } else if (has('one')) {
    S.name = '';
    S.points = [];
  }
  if (has('refs')) S.refs = [];
  if (has('one') || has('routes')) sel = -1;
  if (has('refs')) selR = -1;
  let layers = false;
  if (has('draw') || has('sym')) {
    drDrawn().forEach(l => {
      const before = l.items.length;
      l.items = l.items.filter(it => it.type === 'symbol' ? !has('sym') : !has('draw'));
      if (l.items.length !== before) layers = true;
    });
    /* les calques dessinés restent, même vides, avec leur nom */
  }
  if (has('layers')) { CF_LAYERS = CF_LAYERS.filter(l => l.source.kind === 'drawn'); layers = true; }
  if (has('one') || has('routes')) RPD.n = rpDetachGone(before, has('one') ? [activeRid] : []);       /* une route qui se vide ou qui part n'est plus suivie par aucun groupe */
  persistState();
  if (layers) { drDeselect(); layersChanged(); }
  renderAll();
  if (has('one') || has('routes')) setTheatreView();
  showToast(t('toast.cleared', { list: what.filter(k => !(k === 'one' && has('routes'))).map(k => t('clr.' + k)).join(' · ') }) + rpDetachedText(), { type: 'ok', ms: 4000 });
}

/* « Tout effacer » : le même pour le Flight Configurator, le Route Planner et le Datacard Generator (gsClearAll, bloc des groupes partagés) ; le Route Planner se relit vide, ses réglages gardés */
function rpAfterWipe() {
  RL.pts.length = 0;
  loadState();
  { const k = mpNavRead(); if (k) S.navDisplay = k; }
  CF_LAYERS = CF_LAYERS.filter(l => !cfIsBg(l));       /* « Tout effacer » retire aussi le calque Battleground : il revient au prochain affichage ou par ⟳ */
  loadLayers();
  drDeselect();
  sel = -1; selR = -1;
  resolveLayer();
  renderAll();
  renderLayers(); drawLayers(); drAfterLayers();
  persistState();
  setTheatreView();
}
async function clearEverything() {
  if (!await askConfirm({ title: t('ft.clear.title'), text: t('ft.clear.text'), verb: t('ft.clear.verb'), danger: true })) return false;
  clearTimeout(RLD.timer); RLD.stale = false; RLD.wait = false;
  if (ADOPT.timer) { clearTimeout(ADOPT.timer); ADOPT.timer = 0; }
  ADOPT.skipped = 0;
  const ok = gsClearAll();
  rpAfterWipe();
  if (ok) showToast(t('ft.clear.toast'), { type: 'ok', ms: 4000 });
  return true;
}
/* Les calques changés par un autre onglet se relisent à la place de ceux-ci ; rien ne s'écrit ; la sélection reste si son objet existe encore. Retirés (son « Tout effacer ») : ceux du Battleground partent aussi */
function rpLayersFollow() {
  const lay = rcuRead(KEY_LAYERS);
  if (lay === RCU.layers) return;
  if (lay !== null) {       /* un texte illisible ne se prend pas : les calques à l'écran restent */
    let o = null;
    try { o = JSON.parse(lay); } catch (e) { return; }
    if (!(o && typeof o === 'object' && o.format === LAYERS_FORMAT && Array.isArray(o.layers))) return;
  }
  RCU.layers = lay;
  lqClose();       /* ses lignes disent des objets d'avant la relecture */
  if (lay === null) { rpLayersWiped(); return; }
  loadLayers(); renderLayers(); drawLayers(); drAfterLayers();
  if (DR.sheet) drRenderSheet(true);       /* la fiche ouverte montre l'objet relu */
}
function rpLayersWiped() { CF_LAYERS = CF_LAYERS.filter(l => !cfIsBg(l)); lqClose(); loadLayers(); drDeselect(); renderLayers(); drawLayers(); drAfterLayers(); }

function clrBind() {
  ['clr-backdrop', 'clr-close', 'clr-cancel'].forEach(id => $(id).addEventListener('click', () => rtHide('clr-modal')));
  $('clr-list').addEventListener('change', e => {
    const k = e.target.dataset.k;
    if (!k) return;
    if (e.target.checked) CLR.checked.add(k); else CLR.checked.delete(k);
    clrRender();
  });
  $('clr-go').addEventListener('click', () => { const keys = CLR_SETS.filter(k => CLR.checked.has(k)); rtHide('clr-modal'); clrRun(keys); });
  $('clr-all').addEventListener('click', async () => {
    const keep = new Set(CLR.checked);
    rtHide('clr-modal');
    if (await clearEverything()) return;
    CLR.checked = keep;       /* un renoncement à la confirmation rend la fenêtre telle qu'elle était */
    clrRender();
    rtShow('clr-modal', $('btn-clear'), 'clr-cancel');
  });
}

/* ============= PLUSIEURS ROUTES : LA LISTE, LES AUTRES ROUTES, LES FICHIERS ============= */
/* Une route de plus (la route active : celle de S) ; null au plafond de 12 routes */
function routeIsEmpty(r) { return !r.points.length && !r.flight && String(r.name || '').trim() === '' && !groupsOfRoute(r.rid).length; }       /* une route que des groupes suivent, ou qui porte un nom, n'est jamais remplacée par un import */

function cut60(s) { return String(s).slice(0, 60); }

/* La route i devient la route active : S prend son nom et ses points, la sélection se vide, route_state_v1 est réécrit */
function activateRoute(i, frame) {
  if (!(i >= 0 && i < RSET.routes.length)) return;
  syncActive();
  if (i === RSET.active) return;
  RSET.active = i;
  const r = RSET.routes[i];
  S.name = r.name;
  S.points = r.points;
  sel = -1; selR = -1;
  persistState();
  renderAll();
  if (frame && S.points.length) frameRoute();
}

function addRoute() {
  syncActive();
  if (RSET.routes.length >= MAX_ROUTES) { showToast(t('toast.routesMax'), { type: 'err' }); return; }
  RSET.routes.push(blankRoute());
  activateRoute(RSET.routes.length - 1);
}

/* « Dupliquer » : « ‹nom› (copie) », les points (p.dcs compris), pas le lien ; la copie devient la route active */
function duplicateRoute() {
  syncActive();
  if (RSET.routes.length >= MAX_ROUTES) { showToast(t('toast.routesMax'), { type: 'err' }); return; }
  const src = RSET.routes[RSET.active];
  RSET.routes.push({
    rid: newRid(),
    name: cut60(t('rs.copy', { name: src.name !== '' ? src.name : t('rs.unnamed') })),
    points: JSON.parse(JSON.stringify(src.points)),
    flight: null,
    theatre: S.theatre
  });
  if (magRouteDate(src.missionDate) !== '') RSET.routes[RSET.routes.length - 1].missionDate = src.missionDate;       /* une copie de route garde sa date */
  activateRoute(RSET.routes.length - 1);
}

/* « Supprimer » : une confirmation s'il y a des points ; la dernière route ne se supprime pas, elle se vide */
async function deleteRoute() {
  syncActive();
  const r = RSET.routes[RSET.active];
  const gl = groupLabels(r.rid);       /* les groupes qui suivent la route : elle leur est retirée (route, lien et nom de route) */
  if ((r.points.length || gl.length) && !(await askConfirm({ title: t('confirm.routeDel.title', { name: r.name !== '' ? r.name : t('rs.unnamed') }), text: t('confirm.routeDel.text') + (gl.length ? ' ' + t('confirm.routeDel.groups', { list: gl.join(', ') }) : ''), verb: t('ui.verb.delete'), danger: true }))) return;
  if (RSET.routes[RSET.active] !== r) return;       /* le jeu a changé pendant la question */
  groupsOfRoute(r.rid).forEach(f => { gsPutFlight(groupDrops(f)); });       /* avant que la dernière route vidée prenne un rid neuf */
  if (RSET.routes.length === 1) {
    r.rid = newRid(); r.name = ''; r.points = []; r.flight = null; delete r.missionDate;      /* la dernière route vidée est une route neuve : un rid neuf, aucune date */
    S.name = ''; S.points = [];
    sel = -1; selR = -1;
    persistState();
    renderAll();
    return;
  }
  RSET.routes.splice(RSET.active, 1);
  RSET.active = Math.min(RSET.active, RSET.routes.length - 1);
  const a = RSET.routes[RSET.active];
  S.name = a.name; S.points = a.points;
  sel = -1; selR = -1;
  persistState();
  renderAll();
}

/* La liste, ses boutons et les groupes de la route reflètent les routes */
function routesRender() {
  if (!S) return;
  syncActive();
  const n = RSET.routes.length, r = RSET.routes[RSET.active];
  const list = $('route-list');
  const html = RSET.routes.map((x, i) =>
    '<option value="' + i + '" data-chip="' + routeMark(i).letter + '" data-chip-bg="' + (i === RSET.active ? ROUTE_INK : routeMark(i).color) + '"' + (groupLabels(x.rid).length ? ' data-right="' + esc(groupLabels(x.rid).join(' · ')) + '"' : '') + '>' + esc((i + 1) + ' · ' + (x.name !== '' ? x.name : t('rs.unnamed'))) + '</option>').join('');
  if (list.getAttribute('data-sig') !== html) { list.innerHTML = html; list.setAttribute('data-sig', html); }
  list.value = String(RSET.active);
  legSync();       /* la légende suit les noms et le rang de la route active */
  $('rs-count').textContent = t('rs.count', { a: RSET.active + 1, n: n });      /* le rang de la route choisie, le total ; la limite se dit sur « + » grisé */
  $('rs-add').disabled = n >= MAX_ROUTES;
  $('rs-add').title = t(n >= MAX_ROUTES ? 'rs.max' : 'rs.new');
  const fl = $('rs-groups'), names = groupLabels(r.rid);
  fl.className = 'rs-groups' + (names.length ? '' : ' none');
  fl.innerHTML = names.length ? '<b>' + esc(t('rs.groups')) + '</b><em>' + esc(names.join(' · ')) + '</em>' : esc(t('rs.nogroup'));
  if (NAVD.sig && rpDissSig() !== NAVD.sig) renderNav();       /* le groupe de la route, ou le type de sa première unité, a changé dans la fiche partagée : la feuille DISS-15 suit */
  dspSync();
}

function sideText(c) { return c === 'red' ? t('hq.red') : c === 'blue' ? t('hq.blue') : c === 'neutrals' ? t('hq.neutral') : String(c || ''); }
function theatreText(id) { return THEATRE_IDS.indexOf(id) !== -1 ? t('th.' + id) : String(id); }

/* ---------- les autres routes, sur la carte ---------- */
/* Sous la route active : chaque autre route a son trait (sa couleur et son motif, routeMark), un tracé par route dans le volet des tracés, sur un liseré crème (volet « otherhalo », sous les villes),
   ses points (de petits ronds de sa couleur) et son carré de lettre au départ ; un toucher en mode Point la rend active (une zone de toucher invisible, plus large que le trait, volet « otherhit », sous les villes aussi).
   « Sélectionnée » et « Aucune » ne les montrent pas ; la légende peut en décocher (LEG.off, pour la séance). */
function drawOthers() {
  if (!othersGroup) return;
  othersGroup.clearLayers();
  legPrune();
  if (DISP.routes !== 'all') return;
  RSET.routes.forEach((r, i) => {
    if (i === RSET.active || r.points.length < 2 || LEG.off.has(r.rid)) return;
    const mk = routeMark(i), ll = r.points.map(p => [p.lat, p.lon]);
    L.polyline(ll, { pane: 'otherhalo', color: '#f4ecd8', weight: 6.5, opacity: 0.85, lineCap: 'butt', lineJoin: 'round', interactive: false, className: 'rp-other-halo' }).addTo(othersGroup);
    L.polyline(ll, { color: mk.color, weight: 2.5, opacity: 1, dashArray: mk.dash, lineCap: 'butt', lineJoin: 'round', interactive: false, className: 'rp-other' }).addTo(othersGroup);
    ll.forEach(q => L.circleMarker(q, { radius: 3.5, color: '#f4ecd8', weight: 1.5, opacity: 1, fillColor: mk.color, fillOpacity: 1, interactive: false, className: 'rp-other-pt' }).addTo(othersGroup));
    rpLetter(r.points, i, mk.color, 17, othersGroup);
    if (tapMode === 'wp') {
      const hit = L.polyline(ll, { pane: 'otherhit', color: '#000', weight: 18, opacity: 0, lineCap: 'round', lineJoin: 'round', interactive: true, className: 'rp-other-hit' }).addTo(othersGroup);
      hit.on('click', ev => { L.DomEvent.stop(ev); if (tapMode === 'wp') activateRoute(i); });
    }
  });
}

/* Le carré de lettre d'une route (au moins deux points), en arrière de son premier point, dans l'axe de la première branche : à d px du point à l'écran (17 pour une autre route, 30 pour la mienne,
   hors de son disque de point). Le décalage se calcule en pixels au dessin (la projection garde les angles) et se porte par l'ancre de l'icône ; le fond est la couleur de la route */
function rpLetter(pts, k, color, d, group) {
  if (pts.length < 2 || !map) return;
  const p0 = map.latLngToContainerPoint([pts[0].lat, pts[0].lon]);
  let ux = -1, uy = 0;
  for (let j = 1; j < pts.length; j++) {
    const q = map.latLngToContainerPoint([pts[j].lat, pts[j].lon]), len = Math.hypot(q.x - p0.x, q.y - p0.y);
    if (len >= 1) { ux = (p0.x - q.x) / len; uy = (p0.y - q.y) / len; break; }
  }
  const ic = L.divIcon({ className: 'rp-letter', html: routeMark(k).letter, iconSize: [20, 20], iconAnchor: [Math.round(10 - ux * d), Math.round(10 - uy * d)] });
  const make = ic.createIcon;
  ic.createIcon = function (old) { const el = make.call(this, old); el.style.background = color; return el; };
  L.marker([pts[0].lat, pts[0].lon], { pane: 'letters', icon: ic, interactive: false, keyboard: false }).addTo(group);
}

/* ---------- la légende des routes : le filtre ---------- */
/* Un contrôle en bas à gauche : une case par route (ma route cochée, inactive) ; décocher une autre route la retire de la carte jusqu'à ce qu'on la recoche ou qu'on recharge (LEG.off, en mémoire, jamais enregistré).
   Visible quand Routes est sur « Toutes » et qu'une autre route a deux points. Ouverte ou repliée (DISP.legFold) ; une carte de moins de 500 px de large ou de 420 px de haut la montre repliée, sans écrire legFold. */
const LEG = { off: new Set(), el: null, sig: '', small: true, forced: false, ro: null };
const LEG_NARROW = 500, LEG_SHORT = 420;
function legPrune() {
  const ids = new Set(RSET.routes.map(r => r.rid));
  LEG.off.forEach(id => { if (!ids.has(id)) LEG.off.delete(id); });
  const a = RSET.routes[RSET.active];
  if (a) LEG.off.delete(a.rid);       /* une route décochée qui devient active sort de l'ensemble */
}
function legVisible() { return DISP.routes === 'all' && RSET.routes.some((r, i) => i !== RSET.active && r.points.length >= 2); }
function legFolded() { return LEG.small ? !LEG.forced : !!DISP.legFold; }
function legName(r) { return r.name !== '' ? r.name : t('rs.unnamed'); }
function legSample(i, mine) {
  const m = routeMark(i);
  return '<svg class="rp-leg-sw" width="34" height="14" viewBox="0 0 34 14" aria-hidden="true" focusable="false">' + (mine
    ? '<line x1="4" y1="7" x2="30" y2="7" stroke="#f4ecd8" stroke-width="8" stroke-linecap="round"/><line x1="4" y1="7" x2="30" y2="7" stroke="' + ROUTE_INK + '" stroke-width="4" stroke-linecap="round"/>'
    : '<line x1="0" y1="7" x2="34" y2="7" stroke="#f4ecd8" stroke-width="4.5"/><line x1="0" y1="7" x2="34" y2="7" stroke="' + m.color + '" stroke-width="2.5" stroke-dasharray="' + m.dash + '"/>') + '</svg>';
}
function legHtml(fold) {
  const t0 = esc(t('leg.title'));
  if (fold) {
    return '<button type="button" class="rp-leg-tab" aria-expanded="false" title="' + esc(t('leg.open')) + '" aria-label="' + esc(t('leg.open')) + '"><span class="rp-leg-t">' + t0 + '</span>'
      + RSET.routes.map((r, i) => '<span class="rp-leg-sq' + (i === RSET.active ? ' mine' : '') + '" style="background:' + (i === RSET.active ? ROUTE_INK : routeMark(i).color) + '"></span>').join('') + '<span aria-hidden="true">\u25b4</span></button>';
  }
  return '<div class="rp-leg-h"><span class="rp-leg-t">' + t0 + '</span><button type="button" class="rp-leg-fold" aria-expanded="true" title="' + esc(t('leg.fold')) + '" aria-label="' + esc(t('leg.fold')) + '">\u25be</button></div><div class="rp-leg-rows">'
    + RSET.routes.map((r, i) => {
      const mine = i === RSET.active, mk = routeMark(i), nm = legName(r);
      return '<label class="rp-leg-row' + (mine ? ' mine' : '') + '"><input type="checkbox" data-rid="' + esc(r.rid) + '"' + (mine ? ' disabled' : '') + ' title="' + esc(t('leg.show', { n: nm })) + '">'
        + legSample(i, mine) + '<span class="tbm-chip' + (mine ? ' tbm-chip-ink' : '') + '" style="background:' + (mine ? ROUTE_INK : mk.color) + '" aria-hidden="true">' + mk.letter + '</span>'
        + '<span class="rp-leg-nm" title="' + esc(nm) + '">' + esc(nm) + '</span>' + (mine ? '<span class="rp-leg-act">\u00b7 ' + esc(t('leg.active')) + '</span>' : '') + '</label>';
    }).join('') + '</div>';
}
function legSync() {
  const el = LEG.el;
  if (!el || !map) return;
  const z = map.getSize(), sm = z.x < LEG_NARROW || z.y < LEG_SHORT;
  if (sm && !LEG.small) LEG.forced = false;       /* à chaque passage sous le seuil, la légende revient repliée */
  LEG.small = sm;
  const vis = legVisible();
  const was = !el.hidden;
  el.hidden = !vis;
  if (!vis) { if (was && typeof thrBoxPlace === 'function') thrBoxPlace(); return; }
  const fold = legFolded();
  const sig = [CURRENT_LANG, fold ? 1 : 0, RSET.active, RSET.routes.map(r => r.rid + '\u0001' + r.name + '\u0001' + (r.points.length >= 2 ? 1 : 0)).join('\u0002')].join('\u0003');
  if (sig !== LEG.sig) {
    const had = el.contains(document.activeElement) && document.activeElement.tagName === 'BUTTON';
    LEG.sig = sig;
    el.innerHTML = legHtml(fold);
    el.classList.toggle('rp-leg-folded', fold);
    if (had) { const b = el.querySelector('button'); if (b) b.focus(); }
  }
  el.querySelectorAll('input[data-rid]').forEach(c => { c.checked = c.disabled || !LEG.off.has(c.getAttribute('data-rid')); });
  legPlace();
  if (typeof thrBoxPlace === 'function') thrBoxPlace();       /* la légende paraît, se replie ou change de largeur : la pastille des menaces est rejugée */
}
/* Sa place : à 10 px du bord, au-dessus du cartouche des menaces (8 px d'écart) quand il est ouvert en cartouche ; sa hauteur ne dépasse pas la carte moins la colonne du haut à gauche moins 16 px */
function legPlace() {
  const el = LEG.el;
  if (!el || el.hidden || !map) return;
  const c = map.getContainer(), cr = c.getBoundingClientRect(), thr = THR.box;
  let mb = S.ui.grid ? 26 : 10;
  if (thr && !thr.hidden && !thr.classList.contains('thr-pill') && thr.offsetHeight > 0) mb = (parseFloat(getComputedStyle(thr).bottom) || 28) + thr.offsetHeight + 8;
  el.style.marginBottom = mb === 10 ? '' : mb + 'px';
  const full = c.querySelector('.rp-full'), top = full ? full.getBoundingClientRect().bottom - cr.top : 0;
  const maxH = Math.floor(c.clientHeight - top - 16 - mb);
  el.style.maxHeight = maxH > 0 ? Math.max(maxH, 44) + 'px' : '';
}
function legToggle() {
  if (LEG.small) LEG.forced = legFolded(); else { DISP.legFold = !legFolded(); saveDisplay(); }
  legSync();
  if (typeof thrBoxPlace === 'function') thrBoxPlace();
}
function createLegend() {
  const Ctl = L.Control.extend({
    options: { position: 'bottomleft' },
    onAdd: function () {
      const d = L.DomUtil.create('div', 'rp-leg');
      d.hidden = true;
      d.setAttribute('role', 'group');
      d.setAttribute('aria-label', t('leg.title'));
      L.DomEvent.disableClickPropagation(d);
      L.DomEvent.disableScrollPropagation(d);
      d.addEventListener('click', ev => {
        if (ev.target.closest && ev.target.closest('.rp-leg-fold, .rp-leg-tab')) legToggle();
      });
      d.addEventListener('change', ev => {
        const c = ev.target;
        if (!c || !c.matches || !c.matches('input[data-rid]') || c.disabled) return;
        const rid = c.getAttribute('data-rid');
        if (c.checked) LEG.off.delete(rid); else LEG.off.add(rid);
        drawRoute();
      });
      return d;
    }
  });
  const ctl = new Ctl();
  ctl.addTo(map);
  LEG.el = ctl.getContainer();
  if (window.ResizeObserver) { LEG.ro = new ResizeObserver(() => legPlace()); LEG.ro.observe(thrBoxEl()); }       /* le cartouche des menaces (posé, caché, dès maintenant) paraît, disparaît ou change de taille : la légende suit */
  map.on('resize', legSync);
  legSync();
}

/* ---------- l'ensemble de routes : lecture, enregistrement ---------- */
/* Ouvrir une route (dcs-route-v1) : sur une route active vide, elle y entre ; sinon elle s'ajoute comme route neuve ; au plafond de 12, rien */
function openAsRoute(route, msgFn) {
  syncActive();
  const cross = route.theatre !== S.theatre;
  /* un autre théâtre : ses routes (masquées) reviennent, celles du théâtre courant se masquent, rien n'est supprimé, aucune confirmation */
  const land = cross ? RSET.hidden.filter(r => r.theatre === route.theatre) : RSET.routes;
  const named = r => String(r.name || '').trim() !== '';       /* une route nommée n'est jamais remplacée : celle du fichier s'ajoute à côté */
  const empty = cross ? (!land.length || (!land[0].points.length && !named(land[0]))) : (!S.points.length && !named(S));
  if (!empty && land.length >= MAX_ROUTES) { showToast(t('toast.routesMax'), { type: 'err' }); return false; }
  /* les références du RP que le fichier ne redonne pas seraient perdues : « Remplacer » (sans question), le RP d'avant se rend par « Restaurer » ; msgFn dit le résultat, une fois fait */
  const replacing = S.refs.length && JSON.stringify(S.refs) !== JSON.stringify(route.refs);
  const go = () => {
    if (cross) rsetSwitch(route.theatre);
    if (!empty) {
      const nb = blankRoute(); nb.theatre = route.theatre;
      RSET.routes.push(nb);
      RSET.active = RSET.routes.length - 1;
      S.name = ''; S.points = nb.points;
    }
    /* route de plus : son nom, ses points et ses références viennent du fichier, les unités et les réglages restent ceux du RP ; route active vide remplacée : tout le fichier, comme avant */
    setRoute(empty ? route : Object.assign(uiCopy(route), { units: S.units, navDisplay: S.navDisplay, groundSpeed: S.groundSpeed, speedMargin: S.speedMargin, legBoxes: S.legBoxes, turnBank: S.turnBank }));
    return true;
  };
  if (!replacing) { go(); if (msgFn) showToast(msgFn(), { type: 'ok' }); return true; }
  replaceWithRestore({ keys: GS_CONTENT_KEYS, mem: rpMem, back: rpBack, msg: msgFn || (() => ''), run: () => gsSettled(go()) });
  return true;
}

/* Ouvrir un dcs-route-set-v1 : toutes les routes sont remplacées (confirmation s'il y a des points) ; les réglages partagés et les références, comme une route */
function openRouteSet(parsed) {
  const sh = parseRoute(Object.assign(uiCopy(parsed), { format: FORMAT_ID, points: [], name: '' }));
  const rr = readRoutes(parsed.routes, THEATRE_IDS.indexOf(parsed.theatre) !== -1 ? parsed.theatre : S.theatre);       /* une route sans theatre prend celui de tête du fichier, sinon le courant */
  const lays = Array.isArray(parsed.layers) ? parsed.layers.map(cfLayer).filter(Boolean) : [];
  /* sans liste de routes, ou sans aucun point (et sans calque à ajouter) : rien ne s'ouvre, rien ne change */
  if (!rr || !sh || (!rr.routes.some(r => r.points.length) && !lays.length)) { rejectIncomplete(SET_FORMAT); return; }
  /* sans point dans aucune route et avec des calques (« Enregistrer tout », route décochée) : comme un fichier de calques seuls, les routes ne sont pas touchées */
  if (!rr.routes.some(r => r.points.length) && lays.length) {
    cfMerge(lays);
    if (layersChanged()) showToast(t(cfOne(lays.length) ? 'toast.layersAdded.1' : 'toast.layersAdded.n', { n: lays.length }), { type: 'ok', ms: 4500 });
    return;
  }
  syncActive();
  /* ouvrir un jeu remplace tout le jeu de routes, de tous les théâtres (« Remplacer » s'il y a des points) ; chaque route rejoint son théâtre (son champ, sinon celui de tête du fichier, sinon le courant) ; le Route Planner reste sur son théâtre */
  /* « Remplacer » (sans question) quand des routes ont des points : le jeu d'avant se rend par « Restaurer » */
  const replacing = RSET.routes.concat(RSET.hidden || []).some(r => r.points.length || String(r.name || '').trim() !== '');       /* une route nommée, même sans point, n'est jamais remplacée en silence */
  let msg = '';
  const go = () => {
    const C = S.theatre, before = rpRids();
    const vis = rr.routes.filter(r => r.theatre === C), hid = rr.routes.filter(r => r.theatre !== C);
    const a0 = rr.routes[readActiveIndex(parsed.active, rr.routes.length)];
    RSET.routes = vis; RSET.hidden = hid; RSET.active = 0;
    PROF.topM = null;      /* un jeu de routes ouvert : les rid du fichier sont gardés, le haut du profil revient à Auto */
    if (!vis.length) { const b = blankRoute(); b.theatre = C; vis.push(b); }
    const act = Math.max(0, vis.indexOf(a0));
    RSET.active = act;
    const a = vis[act];
    const route = sh.route;
    route.theatre = C;
    route.name = a.name;
    route.points = a.points;
    if (a.missionDate !== undefined) route.missionDate = a.missionDate; else delete route.missionDate;       /* la date de la route active du jeu ; celle des autres routes est dans leur objet */
    setRoute(route);
    RPD.n = rpDetachGone(before);       /* les routes que le jeu ouvert n'a pas gardées ne sont plus suivies */
    msg = rr.dropped ? t('toast.openedDropped', { n: rr.dropped }) : t('toast.opened');
    msg += rpDetachedText();
    if (rr.droppedRoutes) msg += ' · ' + t('toast.routesMax').replace(/^\u26a0\s*/, '');
    if (sh.droppedRefs) msg += ' · ' + t('toast.refsDropped', { n: sh.droppedRefs });
    if (lays.length) { cfMerge(lays); if (layersChanged()) msg += ' · ' + t(cfOne(lays.length) ? 'toast.cfShown.1' : 'toast.cfShown.n', { n: lays.length }); }
    return true;
  };
  if (!replacing) { go(); showToast(msg, { type: 'ok' }); return; }
  replaceWithRestore({ keys: GS_CONTENT_KEYS, mem: rpMem, back: rpBack, msg: () => msg, run: () => gsSettled(go()) });
}

/* ============= LECTURE DES VOLS (snapshot de HQ, fiche des groupes) ============= */
/* Les clés numériques de la table des points d'un vol, dans l'ordre */
function snapKeys(points) {
  return points ? Object.keys(points).filter(k => /^\d+$/.test(k)).sort((a, b) => Number(a) - Number(b)) : [];
}

/* Le point d'une table brute du .miz → un point du RP (avec sa source p.dcs) ; null si x, y ne se lisent pas */
function pointFromRaw(raw, k, idx, theatre) {
  if (!raw || typeof raw !== 'object' || typeof raw.x !== 'number' || typeof raw.y !== 'number' || !isFinite(raw.x) || !isFinite(raw.y)) return null;
  const ll = dcsToLl(theatre, raw.x, raw.y);
  if (!validCoord(ll.lat, ll.lon)) return null;
  const p = {
    name: (typeof raw.name === 'string' && raw.name !== '') ? raw.name : 'WP' + k,
    lat: r7(ll.lat), lon: r7(ll.lon),
    alt: (typeof raw.alt === 'number' && isFinite(raw.alt)) ? raw.alt : 0,
    altRef: raw.alt_type === 'RADIO' ? 'AGL' : 'MSL',
    pid: newPid()
  };
  if (idx >= 1 && typeof raw.speed === 'number' && isFinite(raw.speed) && Math.round(raw.speed * 3.6) > 0) p.gs = Math.round(raw.speed * 3.6);
  const orig = { lat: p.lat, lon: p.lon, alt: p.alt, altRef: p.altRef, name: p.name };
  if (p.gs !== undefined) orig.gs = p.gs;
  const dc = readDcs({ raw: raw, orig: orig });
  if (dc) p.dcs = dc;
  return p;
}

/* Un vol du snapshot ou d'un paquet → une route neuve (nommée d'après le groupe, liée au vol et à sa source) ; trunc : le nombre de points au-delà de 30 */
function routeFromFlight(fl, theatre, source) {
  const pts = [], times = gsTimesClean(fl.times, fl.points);
  let trunc = 0;
  snapKeys(fl.points).forEach(k => {
    const p = pointFromRaw(fl.points[k], k, pts.length, theatre);
    if (!p) return;
    if (pts.length >= MAX_POINTS) { trunc++; return; }
    if (times) gsTimeApply(p, times[k]);       /* les heures, verrous, libellés et états de vitesse que le vol porte ; après p.dcs, pour qu'une vitesse retirée suive la vitesse par défaut d'ici */
    pts.push(p);
  });
  const nodcs = pts.filter(p => !p.dcs).length;      /* sources de mission retirées (plus de 20 Kio) */
  const route = { rid: newRid(), name: cut60(fl.groupName), points: pts, flight: makeLink(fl, source), theatre: theatre };
  if (pts.length && magRouteDate(fl.missionDate) !== '') route.missionDate = fl.missionDate;       /* la route d'un groupe importé garde la date que la copie du groupe portait */
  return { route: route, trunc: trunc, nodcs: nodcs };
}

/* Le théâtre change comme aujourd'hui (setTheatre : références, calques et réglages partagés suivent) ; les routes de l'ancien théâtre se masquent et sont gardées (rien n'est supprimé) */
function resetRoutesForTheatre(th) {
  setTheatre(th);
  persistState();
  renderAll();
}

function frameRoutes(list) {
  const pts = [];
  list.forEach(r => r.points.forEach(p => pts.push(p)));
  if (!pts.length) { if (map) setTheatreView(); return; }
  applyView(() => {
    if (pts.length === 1) { map.setView([pts[0].lat, pts[0].lon], 11, { animate: false }); return; }
    map.fitBounds(L.latLngBounds(pts.map(p => [p.lat, p.lon])).pad(0.25), { animate: false, maxZoom: 15 });
  }, L.latLngBounds(pts.map(p => [p.lat, p.lon])).getCenter());
}

/* ============= IMPORT COMMUN : ce que le Route Planner donne à la fenêtre (import_block.py) =============
   La fenêtre écrit dans la fiche des groupes ; le Route Planner reprend ensuite les routes que des groupes y portent (gsAdoptRoutes). */
function rpImportBefore() { syncActive(); }
/* Le texte de la reprise : « n route(s) créée(s) », « n route(s) non reprise(s) : 12 routes au plus », puis, à l'import, les groupes d'un autre théâtre, les routes tronquées, les sources non gardées */
function adoptText(a, say, skip) {
  const parts = [];
  if (a.made) parts.push(t(a.made === 1 ? 'toast.routesMade.1' : 'toast.routesMade.n', { n: a.made }));
  if (a.skipped && skip !== false) parts.push(t(a.skipped === 1 ? 'toast.routesSkip.1' : 'toast.routesSkip.n', { n: a.skipped }));
  if (a.theatre) parts.push(t('open.theatre.set', { 0: theatreText(a.theatre) }));
  if (say && a.other) parts.push(t('toast.groupsOther', { th: theatreText(a.other) }));
  if (a.trunc.length) parts.push(t('toast.hqTrunc', { name: a.trunc.join(', ') }));
  if (a.nodcs) parts.push(t('toast.dcsKept', { n: a.nodcs }));
  return parts.join(' · ');
}
/* ADOPT.skipped : le nombre de groupes laissés de côté au dernier passage. Hors import, « route(s) non reprise(s) » ne paraît que si ce nombre augmente : jamais à chaque retour sur l'onglet ni à chaque écriture de la fiche. */
const ADOPT = { skipped: 0, timer: 0 };
function adoptNotice(a) {
  const more = a.skipped > ADOPT.skipped;
  ADOPT.skipped = a.skipped;
  const txt = adoptText(a, false, more);
  if (txt !== '') showToast(txt, ((more && a.skipped) || a.trunc.length || a.nodcs) ? 6000 : 3500);
}
/* Après l'import : les routes des groupes importés, cadrées, la première active ; le toast du bloc, puis celui de la reprise */
function rpImported(res) {
  if (ADOPT.timer) { clearTimeout(ADOPT.timer); ADOPT.timer = 0; }
  const a = gsAdoptRoutes({ activate: true });
  ADOPT.skipped = a.skipped;
  if (a.routes.length) frameRoutes(a.routes);
  const extra = adoptText(a, true);
  const failed = !!(res && res.failed);      /* un stockage qui n'écrit pas : le texte d'échec du module, pas « 0 groupe importé » */
  const msg = [res && res.text && (!failed || res.fcIds.length) ? res.text : '', failed ? t('toast.saveFail').replace(/^\u26a0\s*/, '') : '', extra].filter(x => x !== '').join(' · ');
  const long = failed || !!(a.skipped || a.other || a.trunc.length || a.nodcs);
  showToast((failed ? '\u26a0 ' : '') + msg, { type: failed ? 'err' : 'ok', ms: Math.max(res && res.ms ? res.ms : 3000, long ? 6000 : 0) });
  routesRender();
}

@@ROUTE_PACK_BLOCK@@

@@GROUP_STORE_BLOCK@@

@@RADIO_BLOCK@@

@@RADIO_BANDS_BLOCK@@

@@AIRCRAFT_TYPES_BLOCK@@

@@IMPORT_BLOCK@@

/* ============= GROUPES DE LA ROUTE (la fiche partagée flight_set_v1) =============
   Un groupe suit une route (routeLink: { rid, name }, route: { points }) ; l'affectation se fait ici ou au Flight Configurator, c'est la même donnée.
   Le groupe tient une copie des points de la route au format du paquet (packRoutePoints) : elle est remise à jour à chaque enregistrement des routes (gsSyncRoutes). */
/* Les points d'une route au format du paquet, à la vitesse sol courante : le même texte que ceux du paquet de vol */
function packRoutePoints(r) {
  return gsPackRoute(r, S.theatre, S.groundSpeed) || {};
}
/* Un échec d'écriture de la fiche (stockage plein), dit une fois par série d'échecs : le toast d'enregistrement du module */
function gsOnSaveFail() { showToast(t('toast.saveFail'), { type: 'err' }); }
function groupLabel(f, i) { return gsNameKey(f.name) !== '' ? f.name.trim() : t('ga.unnamed', { n: i + 1 }); }
/* Les noms des groupes de la fiche qui suivent la route rid, dans l'ordre de la fiche */
function groupLabels(rid) {
  const g = gsRead(), out = [];
  if (g) g.flights.forEach((f, i) => { if (gsIsObj(f.routeLink) && f.routeLink.rid === rid) out.push(groupLabel(f, i)); });
  return out;
}
function groupsOfRoute(rid) {
  const g = gsRead();
  return g ? g.flights.filter(f => gsIsObj(f.routeLink) && f.routeLink.rid === rid) : [];
}
/* Le groupe f qui prend la route r (ses points sont pts) / qui n'en a plus : des copies, f n'est pas touché */
function groupTakes(f, r, pts) {
  const nf = JSON.parse(JSON.stringify(f));
  gsDepMark(nf, f, pts);       /* un départ qui bouge est marqué sur le groupe : le Flight Configurator en tire la base de départ */
  nf.route = gsRouteCopy(JSON.parse(JSON.stringify(pts)), r.missionDate, gsRouteTimes(r.points, S.groundSpeed));       /* la date et les heures de la route suivent sa copie */
  nf.routeLink = { rid: r.rid, name: r.name };
  return nf;
}
function groupDrops(f) {
  const nf = JSON.parse(JSON.stringify(f));
  nf.route = null;
  delete nf.routeLink;
  delete nf.depFrom;       /* la marque part avec la route qui la portait */
  return nf;
}
/* Une route qui quitte le jeu n'est plus suivie. Les rid du jeu, de tous les théâtres, avant un geste (rpRids) ; après lui, rpDetachGone retire des groupes qui les suivaient
   chaque route absente du jeu (plus extra : des routes qui restent mais se vident) : copie, lien et nom de route. Rend le nombre de groupes détachés. */
const RPD = { n: 0 };
function rpRids() {
  const s = new Set();
  RSET.routes.concat(RSET.hidden || []).forEach(r => s.add(r.rid));
  return s;
}
function rpDetachGone(before, extra) {
  const now = rpRids(), gone = new Set(extra || []);
  before.forEach(rid => { if (!now.has(rid)) gone.add(rid); });
  if (!gone.size) return 0;
  const g = gsRead();
  if (!g) return 0;
  let n = 0;
  g.flights.filter(f => gsIsObj(f.routeLink) && gone.has(f.routeLink.rid)).forEach(f => { gsPutFlight(groupDrops(f)); n++; });
  return n;
}
/* La phrase du toast d'un geste qui a détaché des groupes (une fois) ; vide s'il n'y en a pas */
function rpDetachedText() {
  const n = RPD.n;
  RPD.n = 0;
  return n ? ' · ' + t('toast.groupsDetached', { n: n }) : '';
}

/* La copie à jour : chaque groupe lié à une route qui existe prend ses points (paquet, vitesse sol courante) et son nom s'ils diffèrent ; une route supprimée : le groupe garde sa copie et son lien.
   Un théâtre qui change : les copies attendent le retour au théâtre de la fiche ; la fiche suit le théâtre seulement si elle n'a aucun groupe. */
function gsSyncRoutes() {
  if (!RSET || !S) return;
  const g = gsRead();
  const th = S.theatre;
  if (!g) return;
  if (!g.flights.length) { if (g.theatre !== th) gsSetTheatre(th); return; }
  if ((g.theatre !== '' && g.theatre !== th) || !hasRouteTool(th)) return;
  g.flights.forEach((f, i) => {
    const l = f.routeLink;
    if (!gsIsObj(l)) return;
    const r = RSET.routes.filter(x => x.rid === l.rid)[0];
    if (!r || r.points.length < 2) return;       /* une route réduite à moins de deux points : le groupe garde sa dernière copie, son lien et son nom ; une route qui a quitté le jeu n'est plus suivie, les gestes qui la retirent la détachent des groupes (rpDetachGone) */
    const pts = packRoutePoints(r);
    if (gsStable(f.route && f.route.points !== undefined ? f.route.points : null) === gsStable(pts) && l.name === r.name && (gsIsObj(f.route) ? magRouteDate(f.route.missionDate) : '') === magRouteDate(r.missionDate) && gsStable((f.route && f.route.times) || null) === gsStable(gsRouteTimes(r.points, S.groundSpeed))) return;
    if (g.theatre === '') { gsSetTheatre(th); g.theatre = th; }       /* une fiche sans théâtre prend celui de la route qu'on lui recopie */
    if (gsPutFlight(groupTakes(f, r, pts))) depNote(f, i, pts);
  });
}

/* Le message d'un geste qui a déplacé le départ de groupes (au Flight Configurator, leur base de départ le suit). Les déplacements d'un même geste s'ajoutent (le premier « d'où », le dernier « où ») et se disent une fois, à sa fin ;
   le même message ne se redit pas tant que cet écran n'a pas relu une route changée ailleurs. */
const DEP = { list: new Map(), timer: 0, toast: 0, said: '', on: false };       /* on : après l'ouverture, qui n'est pas un geste */
function depNote(f, i, pts) {
  if (typeof f.ship === 'string' && f.ship !== '') return;       /* un départ d'un navire ne suit pas la route : rien à en dire */
  const m = DEP.on ? gsDepMoved(f, pts) : null;
  if (!m) return;
  const was = DEP.list.get(f.fcId);
  if (!DEP.list.size) DEP.toast = showToast._n || 0;
  DEP.list.set(f.fcId, { from: was ? was.from : m.from, to: m.to, name: groupLabel(f, i), base: Number.isInteger(f.base) && f.base >= 0 && (!f.baseTh || f.baseTh === S.theatre) });
  clearTimeout(DEP.timer);
  DEP.timer = setTimeout(depSay, 0);
}
/* Les aérodromes à places du théâtre, aux coordonnées du jeu */
function depFields() {
  const bare = AF_NO_STANDS[S.theatre] || [];
  return (airfieldsOf(S.theatre) || []).filter(a => bare.indexOf(a[0]) < 0).map(a => { const c = llToDcs(S.theatre, a[1], a[2]); return { name: a[0], x: c.x, y: c.y }; });
}
function depSay() {
  /* jamais pendant un glisser, ni pendant un remplacement qui posera son « Restaurer » (replaceWithRestore, 30 s au plus) : à leur fin */
  if (twHold || (UIK.busy && performance.now() - UIK.busy.t0 < 30000)) { DEP.timer = setTimeout(depSay, 100); return; }
  const at = new Map(), none = [], list = depFields();
  DEP.list.forEach(m => {
    const o = gsAirfield(list, m.from), to = gsDepField(list, m.to, o);       /* la base n'est pas lue ici : l'aérodrome d'avant est le plus proche du départ d'avant */
    if (to === o) return;       /* le même aérodrome, ou loin avant comme après */
    if (to) at.set(to.name, (at.get(to.name) || []).concat(m.name)); else if (m.base) none.push(m.name);
  });
  DEP.list.clear();
  const msg = Array.from(at, e => t('toast.dep.base', { a: e[0], g: e[1].join(', ') })).concat(none.length ? [t('toast.dep.none', { g: none.join(', ') })] : []).join(' · ');
  if (!msg || msg === DEP.said) return;
  DEP.said = msg;
  const el = mpToastEl(), other = (showToast._n || 0) > DEP.toast && el.classList.contains('show') ? el.firstChild : null;       /* un toast venu du même geste reste : les deux se lisent */
  if (other && el.classList.contains('act')) other.textContent = msg + ' · ' + other.textContent;       /* son bouton reste */
  else showToast((other ? other.textContent + ' · ' : '') + msg, { type: other && el.classList.contains('err') ? 'err' : '', ms: 4500 });
}

/* La reprise des routes. Chaque groupe de la fiche (dans son ordre) qui porte des points (route.points, un point lisible au moins) et n'a pas de routeLink devient une route neuve du Route Planner :
   nommée comme le groupe, ses points comme à l'import (30 au plus), flight { groupName, coalition } de provenance ; le groupe la suit ensuite (groupTakes, la copie au format du paquet).
   Le théâtre de la fiche doit être celui du Route Planner et avoir une projection ; sinon, sans aucune route à points, le Route Planner passe au théâtre de la fiche puis reprend ; sinon rien (other).
   La route active vide et sans groupe prend la première. 12 routes au plus : au-delà le groupe garde sa copie (skipped). Un groupe dont la route a été retirée du jeu n'a plus de routeLink ni de copie : il n'est pas repris.
   Juste avant d'écrire un groupe, la fiche est relue : un groupe qui a entre-temps reçu un routeLink (une autre fenêtre l'a repris), ou qu'un passage de celui-ci a déjà repris, ne l'est pas deux fois ;
   la copie écrite est celle de la fiche relue, jamais celle du début du passage (le Flight Configurator a pu convertir l'emport de ses unités entre-temps). Le groupe s'écrit avant que la route entre dans la liste.
   opts.activate : la première route créée devient active. Rend { made, skipped, other, trunc, nodcs, routes }. */
function gsAdoptRoutes(opts) {
  opts = opts || {};
  const out = { made: 0, skipped: 0, other: '', theatre: '', trunc: [], nodcs: 0, routes: [] };
  try {
    if (!RSET || !S) return out;
    const g = gsRead();
    if (!g || !g.flights.length || g.theatre === '') return out;
    const th = g.theatre;
    const carries = f => gsIsObj(f.route) && gsIsObj(f.route.points) && !gsIsObj(f.routeLink);
    if (!hasRouteTool(th)) { if (g.flights.some(f => carries(f) && Object.keys(f.route.points).length)) out.other = th; return out; }
    const cand = g.flights.filter(f => carries(f) && snapKeys(f.route.points).some(k => pointFromRaw(f.route.points[k], k, 0, th)));
    if (!cand.length) return out;
    syncActive();
    if (th !== S.theatre) {
      if (RSET.routes.some(r => r.points.length)) { out.other = th; return out; }
      resetRoutesForTheatre(th);
      out.theatre = th;       /* le théâtre commun a changé : le message de reprise le dit */
    }
    const replace = routeIsEmpty(RSET.routes[RSET.active]);
    let count = RSET.routes.length - (replace ? 1 : 0);
    const mk = [], done = new Set();
    cand.forEach(f => {
      if (count >= MAX_ROUTES) { out.skipped++; return; }
      const cur0 = gsRead(), cur = cur0 ? cur0.flights.filter(x => x.fcId === f.fcId)[0] : null;
      if (!cur || !carries(cur) || done.has(cur.fcId)) return;       /* relu à l'instant : repris ailleurs, ou disparu, ou plus de route */
      const r = routeFromFlight({ groupName: cur.name, coalition: gsSide(cur.coalition), points: cur.route.points, missionDate: cur.route.missionDate, times: cur.route.times }, th, null);
      done.add(cur.fcId);
      if (!gsPutFlight(groupTakes(cur, r.route, packRoutePoints(r.route)))) return;       /* le groupe qui suit la route s'écrit d'abord, de la copie relue à l'instant ; pas d'écriture, pas de route */
      out.nodcs += r.nodcs;
      if (r.trunc) out.trunc.push(r.route.name);
      mk.push({ f: cur, r: r.route });
      count++;
    });
    if (!mk.length) return out;
    const list = RSET.routes.slice();
    let act = RSET.active;
    if (replace) { list[act] = mk[0].r; list.push.apply(list, mk.slice(1).map(x => x.r)); }
    else { if (opts.activate) act = list.length; list.push.apply(list, mk.map(x => x.r)); }
    RSET.routes = list;
    RSET.active = act;
    S.name = list[act].name; S.points = list[act].points;
    sel = -1; selR = -1;
    persistState();
    out.made = mk.length;
    out.routes = mk.map(x => x.r);
    renderAll();
  } catch (e) { /* la fiche des groupes est facultative */ }
  return out;
}

/* La fenêtre « Groupes de la route » : une case par groupe de la fiche, « Nouveau groupe » en bas. GA.checked : les fcId cochés ; rien n'est écrit avant « Appliquer ».
   GA.base : pour chaque groupe, s'il suivait la route à la dernière lecture de la fiche ; GA.touched : les cases que l'utilisateur a changées. Un changement de la fiche (storage) redessine les lignes non touchées ;
   Appliquer relit la fiche et n'applique que les cases qui diffèrent de GA.base. */
const GA = { rid: '', checked: new Set(), base: {}, touched: new Set(), name: '', side: '' };
function gaRoute() { return RSET.routes.filter(x => x.rid === GA.rid)[0] || null; }
function gaRouteName(rid, fallback) {
  const r = RSET.routes.filter(x => x.rid === rid)[0], n = r ? r.name : (typeof fallback === 'string' ? fallback : '');
  return n.trim() !== '' ? n : t('rs.unnamed');
}
/* Ce qui empêche d'appliquer : un message, ou '' */
function gaWarn(g) {
  const th = S.theatre;
  if (!hasRouteTool(th)) return t('ga.warn.proj', { th: theatreText(th) });
  if (g.flights.length && g.theatre !== '' && g.theatre !== th) return t('ga.warn.theatre', { th: theatreText(g.theatre), cur: theatreText(th) });
  return '';
}
/* La fiche a changé sous la fenêtre ouverte : une ligne que l'utilisateur n'a pas touchée prend l'état relu ; les groupes disparus quittent les cases, les nouveaux arrivent non cochés (ou cochés s'ils suivent la route) */
function gaSync() {
  const g = gsRead() || { theatre: '', flights: [] }, ids = new Set(g.flights.map(f => f.fcId));
  const base = {};
  g.flights.forEach(f => {
    const follows = gsIsObj(f.routeLink) && f.routeLink.rid === GA.rid;
    base[f.fcId] = follows;
    if (GA.touched.has(f.fcId)) { base[f.fcId] = has0(GA.base, f.fcId) ? GA.base[f.fcId] : follows; return; }
    if (follows) GA.checked.add(f.fcId); else GA.checked.delete(f.fcId);
  });
  GA.base = base;
  Array.from(GA.checked).forEach(id => { if (!ids.has(id)) GA.checked.delete(id); });
  Array.from(GA.touched).forEach(id => { if (!ids.has(id)) GA.touched.delete(id); });
}
function has0(o, k) { return Object.prototype.hasOwnProperty.call(o, k); }
function gaRender() {
  const r = gaRoute();
  if (!r) { rtHide('ga-modal'); return; }
  const g = gsRead() || { theatre: '', flights: [] }, warn = gaWarn(g), blocked = warn !== '';
  $('ga-route').textContent = t('ga.route', { name: gaRouteName(r.rid), pts: ptsText(r.points.length) });
  $('ga-warn').hidden = !blocked;
  $('ga-warn').textContent = warn;
  const active = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.fc : '';
  $('ga-list').innerHTML = g.flights.length ? g.flights.map((f, i) => {
    const l = gsIsObj(f.routeLink) ? f.routeLink : null, here = !!l && l.rid === GA.rid, on = GA.checked.has(f.fcId);
    const other = !here && (!!l || !!f.route), replaces = other && on;
    const camp = f.coalition === 'red' ? t('hq.red') : f.coalition === 'blue' ? t('hq.blue') : t('ga.nocamp');
    let route;
    if (here) route = t('ga.route.of', { name: gaRouteName(GA.rid) });
    else if (other) route = l ? t(replaces ? 'ga.replace' : 'ga.route.of', { name: gaRouteName(l.rid, l.name) }) : t(replaces ? 'ga.replace.imported' : 'ga.route.imported');
    else route = t('ga.noroute');
    return '<label class="rt-row ga-row' + (replaces ? ' rep' : '') + '"><input type="checkbox" data-fc="' + esc(f.fcId) + '"' + (on ? ' checked' : '') + (blocked ? ' disabled' : '') + '>' +
      '<span class="rt-two"><span class="rt-nm">' + esc(groupLabel(f, i)) + '</span><small>' + esc(camp + ' · ' + route) + '</small></span></label>';
  }).join('') : '<p class="rt-empty">' + esc(t('ga.empty')) + '</p>';
  if (active) { const el = $('ga-list').querySelector('input[data-fc="' + (window.CSS && CSS.escape ? CSS.escape(active) : active) + '"]'); if (el) el.focus({ preventScroll: true }); }
  const nm = GA.name.trim(), dup = nm !== '' && g.flights.some(f => gsNameKey(f.name) === nm && gsSide(f.coalition) === GA.side);
  $('ga-new-msg').hidden = !dup;
  $('ga-new-msg').textContent = dup ? t('ga.dup') : '';
  $('ga-new-name').disabled = blocked;
  $('ga-go').disabled = blocked || dup;
}
function gaOpen(opener) {
  syncActive();
  const r = RSET.routes[RSET.active];
  GA.rid = r.rid;
  GA.checked = new Set(groupsOfRoute(r.rid).map(f => f.fcId));
  GA.base = {};
  GA.checked.forEach(id => { GA.base[id] = true; });
  GA.touched = new Set();
  GA.name = '';
  GA.side = '';
  $('ga-new-name').value = '';
  const sd = $('ga-new-side');
  sd.innerHTML = [['blue', t('hq.blue')], ['red', t('hq.red')], ['', t('ga.side.none')]].map(x => '<option value="' + x[0] + '">' + esc(x[1]) + '</option>').join('');
  sd.value = GA.side;
  gaRender();
  rtShow('ga-modal', opener, 'ga-go');
  const first = $('ga-list').querySelector('input:not(:disabled)') || ($('ga-new-name').disabled ? null : $('ga-new-name'));
  if (first) first.focus({ preventScroll: true });
}
/* Appliquer : chaque groupe coché qui ne suivait pas la route la prend, chaque groupe décoché qui la suivait n'en a plus ; un nom saisi crée un groupe sans unité qui la suit */
function gaApply() {
  const r = gaRoute();
  if (!r || $('ga-go').disabled) return;
  if (!gsEnsure()) { showToast(t('toast.saveFail'), { type: 'err' }); gaRender(); return; }       /* pas de fiche et la migration ne peut pas écrire : rien n'est appliqué (le toast d'échec est déjà montré) */
  const g = gsRead();
  /* la fiche est relue : le doublon du nom et le théâtre se recontrôlent, et seules les cases changées par l'utilisateur s'appliquent */
  if (gaWarn(g) !== '' || (GA.name.trim() !== '' && g.flights.some(f => gsNameKey(f.name) === GA.name.trim() && gsSide(f.coalition) === GA.side))) { gaRender(); return; }
  if (g.theatre !== S.theatre && !gsSetTheatre(S.theatre)) { showToast(t('toast.saveFail'), { type: 'err' }); gaRender(); return; }      /* une fiche sans groupe, ou sans théâtre, prend celui du Route Planner */
  const pts = packRoutePoints(r);
  g.flights.forEach(f => {
    const follows = gsIsObj(f.routeLink) && f.routeLink.rid === r.rid, want = GA.checked.has(f.fcId);
    if (want === !!GA.base[f.fcId]) return;       /* case non changée : la fiche garde ce qu'elle porte */
    if (want && !follows) { if (gsPutFlight(groupTakes(f, r, pts))) depNote(f, g.flights.indexOf(f), pts); }
    else if (!want && follows) gsPutFlight(groupDrops(f));
  });
  const nm = GA.name.trim().slice(0, 60);
  if (nm !== '') {       /* le groupe créé prend la route comme un groupe coché : son départ est marqué */
    const born = { fcId: gsNewId(), name: nm, coalition: GA.side, route: null, units: [] };
    if (gsPutFlight(groupTakes(born, r, pts))) depNote(born, g.flights.length, pts);
  }
  rtHide('ga-modal');
  routesRender();
  if (!GS_FAILED) showToast(t('toast.groupsDone'), { type: 'ok' });      /* une écriture qui a échoué a déjà montré son toast : pas de succès par-dessus */
}

/* ---------- le câblage ---------- */
function routesBind() {
  $('route-list').addEventListener('change', e => activateRoute(parseInt(e.target.value, 10), true));
  $('rs-add').addEventListener('click', addRoute);
  $('rs-more').addEventListener('click', ev => moreMenuToggle(ev.currentTarget));
  $('rs-more').addEventListener('keydown', e => { if (e.key === 'ArrowDown' && !MN.cur) { e.preventDefault(); moreMenuToggle(e.currentTarget); } });
  $('rs-assign').addEventListener('click', ev => gaOpen(ev.currentTarget));
  ['ga-backdrop', 'ga-close', 'ga-cancel'].forEach(id => $(id).addEventListener('click', () => rtHide('ga-modal')));
  $('ga-go').addEventListener('click', gaApply);
  $('ga-list').addEventListener('change', e => {
    const id = e.target.dataset ? e.target.dataset.fc : '';
    if (!id) return;
    if (e.target.checked) GA.checked.add(id); else GA.checked.delete(id);
    GA.touched.add(id);
    gaRender();
  });
  $('ga-new-name').addEventListener('input', e => { GA.name = e.target.value; gaRender(); });
  $('ga-new-side').addEventListener('change', e => { GA.side = e.target.value; gaRender(); });
  /* le Flight Configurator écrit la fiche des groupes (ou HQ une autre mission) : les routes que ses groupes portent sont reprises, les groupes de la route et la fenêtre ouverte se redessinent */
  window.addEventListener('storage', e => {
    if (e.key === null || e.key === KEY_FLIGHT_SET) {
      /* le Flight Configurator écrit en plusieurs temps (un groupe après l'autre, puis la conversion de l'emport brut) : la reprise attend 400 ms de calme, la minuterie repart à chaque événement */
      if (ADOPT.timer) clearTimeout(ADOPT.timer);
      ADOPT.timer = setTimeout(() => { ADOPT.timer = 0; adoptNotice(gsAdoptRoutes({})); routesRender(); if (rtVisible('ga-modal')) { gaSync(); gaRender(); } }, 400);
      routesRender();
      if (rtVisible('ga-modal')) { gaSync(); gaRender(); }
    }
  });
}

/* ============= LE ROUTE TOOL DE DCS : PROJECTIONS, LECTURE, ÉCRITURE ============= */
function hasRouteTool(id) { return Object.prototype.hasOwnProperty.call(TM_PARAMS, id); }
function routeToolTheatres() { return THEATRES.filter(x => hasRouteTool(x.id)); }

/* Le théâtre que nomme un fichier : son nom sans extension, ou ce nom suivi d'un espace ou d'une parenthèse
   (« Syria (1).lua »), sans casse ; '' si aucun */
function theatreOfFileName(name) {
  const low = String(name == null ? '' : name).replace(/\.[^.\\/]*$/, '').toLowerCase();
  for (let i = 0; i < THEATRES.length; i++) {
    const id = THEATRES[i].id.toLowerCase();
    if (low === id || (low.indexOf(id) === 0 && /^[ (]/.test(low.charAt(id.length)))) return THEATRES[i].id;
  }
  return '';
}

/* ---- Lecteur Lua minimal : tables, chaînes, nombres, true / false / nil, commentaires « -- ». Ni eval, ni motif de lignes.
   Une table lue : { items: [ { k, v } ] } (k : chaîne ou nombre) ; lève une erreur si le texte sort de ce sous-ensemble. ---- */
function luaParse(src) {
  const n = src.length;
  let i = 0;
  const bad = () => { throw new Error('lua'); };
  const isSpace = c => c === 32 || c === 9 || c === 10 || c === 13 || c === 12 || c === 11;
  const isIdStart = c => (c >= 65 && c <= 90) || (c >= 97 && c <= 122) || c === 95;
  const isDigit = c => c >= 48 && c <= 57;

  function skip() {
    for (;;) {
      while (i < n && isSpace(src.charCodeAt(i))) i++;
      if (src.charAt(i) === '-' && src.charAt(i + 1) === '-') {
        i += 2;
        const lm = /^\[(=*)\[/.exec(src.slice(i, i + 40));
        if (lm) {
          const close = ']' + lm[1] + ']';
          const e = src.indexOf(close, i + lm[0].length);
          if (e < 0) bad();
          i = e + close.length;
        } else {
          while (i < n && src.charAt(i) !== '\n') i++;
        }
        continue;
      }
      return;
    }
  }

  function readString() {
    const q = src.charAt(i++);
    let out = '';
    for (;;) {
      if (i >= n) bad();
      const ch = src.charAt(i++);
      if (ch === q) return out;
      if (ch === '\n' || ch === '\r') bad();
      if (ch !== '\\') { out += ch; continue; }
      const e = src.charAt(i++);
      const map = { n: '\n', t: '\t', r: '\r', a: '\x07', b: '\b', f: '\f', v: '\v', '\\': '\\', '"': '"', "'": "'" };
      if (Object.prototype.hasOwnProperty.call(map, e)) out += map[e];
      else if (e === '\n') out += '\n';
      else if (isDigit(e.charCodeAt(0))) {
        let d = e;
        while (d.length < 3 && isDigit(src.charCodeAt(i))) d += src.charAt(i++);
        const v = parseInt(d, 10);
        if (v > 255) bad();
        out += String.fromCharCode(v);
      } else bad();
    }
  }

  const NUM = /-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?/y;
  function readNumber() {
    NUM.lastIndex = i;
    const m = NUM.exec(src);
    if (!m) bad();
    i += m[0].length;
    const v = parseFloat(m[0]);
    if (!isFinite(v)) bad();
    return v;
  }

  function readIdent() {
    const s = i;
    while (i < n && (isIdStart(src.charCodeAt(i)) || isDigit(src.charCodeAt(i)))) i++;
    return src.slice(s, i);
  }

  function keyword(id) {
    if (id === 'true') return true;
    if (id === 'false') return false;
    if (id === 'nil') return null;
    return bad();
  }

  function readValue(depth) {
    if (depth > 64) bad();
    skip();
    const c = src.charAt(i);
    if (c === '{') return readTable(depth + 1);
    if (c === '"' || c === "'") return readString();
    if (c === '-' || c === '.' || isDigit(src.charCodeAt(i))) return readNumber();
    if (isIdStart(src.charCodeAt(i))) return keyword(readIdent());
    return bad();
  }

  function readTable(depth) {
    i++;                                  /* « { » */
    const items = [];
    let auto = 1;
    for (;;) {
      skip();
      const c = src.charAt(i);
      if (c === '}') { i++; return { items: items }; }
      if (i >= n) bad();
      let k, v;
      if (c === '[') {
        i++;
        k = readValue(depth);
        if (typeof k !== 'string' && typeof k !== 'number') bad();
        skip();
        if (src.charAt(i++) !== ']') bad();
        skip();
        if (src.charAt(i++) !== '=') bad();
        v = readValue(depth);
      } else if (isIdStart(src.charCodeAt(i))) {
        const id = readIdent();
        skip();
        if (src.charAt(i) === '=' && src.charAt(i + 1) !== '=') { i++; k = id; v = readValue(depth); }
        else { k = auto++; v = keyword(id); }
      } else {
        k = auto++;
        v = readValue(depth);
      }
      items.push({ k: k, v: v });
      skip();
      const s = src.charAt(i);
      if (s === ',' || s === ';') i++;
      else if (s !== '}') bad();
    }
  }

  skip();
  if (src.substr(i, 7) !== 'presets') bad();
  i += 7;
  skip();
  if (src.charAt(i++) !== '=') bad();
  const v = readValue(0);
  skip();
  if (src.charAt(i) === ';') { i++; skip(); }
  if (i < n) bad();
  return v;
}

function luaIsTable(v) { return !!v && typeof v === 'object' && Array.isArray(v.items); }
function luaGet(tbl, key) {
  let r;
  tbl.items.forEach(it => { if (it.k === key) r = it.v; });
  return r;
}

/* Le texte d'un fichier du Route Tool → { routes: [ { name, points: [ { x, y, alt, altRef, name } ] } ] } ; null s'il ne se lit pas.
   Les routes gardent l'ordre du fichier, les points celui de leurs indices ; un point sans x ni y numériques est écarté. */
function parseRouteTool(text) {
  let tbl;
  try { tbl = luaParse(text); } catch (e) { return null; }
  if (!luaIsTable(tbl)) return null;
  const routes = [];
  for (let a = 0; a < tbl.items.length; a++) {
    const it = tbl.items[a];
    if (!luaIsTable(it.v)) return null;
    const idx = it.v.items.filter(p => typeof p.k === 'number' && Math.floor(p.k) === p.k && luaIsTable(p.v));
    idx.sort((p, q) => p.k - q.k);
    const points = [];
    idx.forEach(p => {
      const x = luaGet(p.v, 'x'), y = luaGet(p.v, 'y'), alt = luaGet(p.v, 'alt'), nm = luaGet(p.v, 'name');
      if (typeof x !== 'number' || typeof y !== 'number') return;
      points.push({ x: x, y: y, alt: typeof alt === 'number' ? alt : 0,
        altRef: luaGet(p.v, 'alt_type') === 'RADIO' ? 'AGL' : 'MSL', name: typeof nm === 'string' ? nm : '' });
    });
    routes.push({ name: String(it.k), points: points });
  }
  return { routes: routes };
}

/* Un nombre à la façon de Lua (%.14g) : 14 chiffres significatifs, sans zéros de fin ; sous 1e-4, 0 */
function luaNum(v) {
  if (typeof v !== 'number' || !isFinite(v) || Math.abs(v) < 1e-4) return '0';
  return String(Number(v.toPrecision(14)));
}
function luaStr(s) {
  return '"' + String(s == null ? '' : s).replace(/\\/g, '\\\\').replace(/"/g, '\\"').replace(/\r\n|\r|\n/g, '\\n') + '"';
}

/* Le bloc d'une route, à la forme de DCS (LF, tabulations ; ETA 0 et non verrouillé : DCS recalcule les heures) */
function routeToolBlock(name, points, theatre) {
  let s = '\t[' + luaStr(name) + '] = \n\t{\n';
  points.forEach((p, k) => {
    const c = llToDcs(theatre, p.lat, p.lon);
    s += '\t\t[' + (k + 1) + '] = \n\t\t{\n' +
      '\t\t\t["alt"] = ' + luaNum(p.alt) + ',\n' +
      '\t\t\t["type"] = "Turning Point",\n' +
      '\t\t\t["ETA"] = 0,\n' +
      '\t\t\t["ETA_locked"] = false,\n' +
      '\t\t\t["y"] = ' + luaNum(c.y) + ',\n' +
      '\t\t\t["x"] = ' + luaNum(c.x) + ',\n' +
      '\t\t\t["name"] = ' + luaStr(p.name) + ',\n' +
      '\t\t\t["action"] = "Turning Point",\n' +
      '\t\t\t["alt_type"] = "' + (p.altRef === 'AGL' ? 'RADIO' : 'BARO') + '",\n' +
      '\t\t\t["speed_locked"] = false,\n' +
      '\t\t}, -- end of [' + (k + 1) + ']\n';
  });
  return s + '\t}, -- end of [' + luaStr(name) + ']\n';
}

const RT_END = '} -- end of presets';

/* Le plus petit nom libre : « nom », puis « nom (2) », « nom (3) »… */
function freeRouteName(name, taken) {
  if (taken.indexOf(name) === -1) return name;
  let k = 2;
  while (taken.indexOf(name + ' (' + k + ')') !== -1) k++;
  return name + ' (' + k + ')';
}

/* Les octets d'un fichier existant + le bloc → les trois morceaux du fichier neuf, ou null sans ligne « } -- end of presets » :
   tout ce qui précède la dernière de ces lignes reste tel quel, octet pour octet */
function appendRouteBlock(bytes, block) {
  const pat = new TextEncoder().encode(RT_END);
  for (let p = bytes.length - pat.length; p >= 0; p--) {
    if (p > 0 && bytes[p - 1] !== 10) continue;
    let ok = true;
    for (let j = 0; j < pat.length; j++) if (bytes[p + j] !== pat[j]) { ok = false; break; }
    if (ok) return [bytes.subarray(0, p), new TextEncoder().encode(block), bytes.subarray(p)];
  }
  return null;
}

function readFileBytes(file, done, fail) {
  const reader = new FileReader();
  reader.onload = () => done(new Uint8Array(reader.result));
  reader.onerror = fail;
  reader.readAsArrayBuffer(file);
}
function bytesToText(bytes) {
  try { return new TextDecoder('utf-8').decode(bytes); } catch (e) { return ''; }
}

/* ---- Fenêtres : « Ouvrir une route du Route Tool » et « Exporter vers le Route Tool » ---- */
const RT = { fileName: '', routes: [], theatre: 'Caucasus', sel: 0, opener: null };

const RT_MODALS = ['rt-open-modal', 'rt-export-modal', 'bnd-modal', 'cf-import-modal', 'clr-modal', 'ga-modal', 'imp-modal', 'pick-modal', 'fiche'];
function rtVisible(id) { return !$(id).hidden; }
function rtShow(id, opener, focusId) {
  RT.opener = opener || null;
  $(id).hidden = false;
  let f = $(focusId);
  if (f && f.hasAttribute('data-tbm-src')) f = f.previousElementSibling;   /* le <select> est masqué : le focus va à son bouton */
  if (f) f.focus({ preventScroll: true });
}
function rtHide(id) {
  if (id === 'bnd-modal' && BND.busy) { BND.stop = true; return; }      /* les bandes en cours : fermer, c'est Annuler (la carte revient après la planche en cours) */
  if (TBM.cur) tbmClose(false);      /* la liste ouverte se ferme avec la fenêtre */
  if (id === 'imp-modal') { impClose(); return; }      /* la fenêtre d'import (import_block.py) se ferme elle-même et rend le focus */
  if (id === 'pick-modal') { impPickClose(); return; }      /* la liste à cocher du même bloc, idem */
  if (id === 'fiche') ficheReset();
  $(id).hidden = true;
  const o = RT.opener;
  RT.opener = null;
  if (o && o.focus && !o.disabled) { try { o.focus({ preventScroll: true }); } catch (e) { /* ignore */ } }
}
function rtCloseAll() {
  RT_MODALS.forEach(id => { if (rtVisible(id)) rtHide(id); });
}
/* Tab reste dans la fenêtre ouverte */
function rtTrap(ev) {
  if (ev.key !== 'Tab') return;
  const id = RT_MODALS.filter(rtVisible)[0];
  const m = id ? $(id) : null;
  if (!m) return;
  const els = Array.prototype.filter.call(m.querySelectorAll('button, input, select'), e => !e.disabled && !e.hidden && e.type !== 'hidden' && e.offsetParent !== null);
  if (!els.length) return;
  const first = els[0], last = els[els.length - 1];
  if (ev.shiftKey && (document.activeElement === first || !m.contains(document.activeElement))) { ev.preventDefault(); last.focus(); }
  else if (!ev.shiftKey && (document.activeElement === last || !m.contains(document.activeElement))) { ev.preventDefault(); first.focus(); }
}

/* ============= LA FICHE D'UN AÉRODROME (lot rp-fiche-aerodrome) =============
   En mode Lire, un aérodrome ou une hélistation ouvre sa fiche : les pages d'une chart de DCS Airfield Charts, en image, servies par l'hôte
   de la suite (contrat dcs-fiches-v1 : PUBLIC_TILES + « fiches/<théâtre>/index.json » et les pages à côté). Rien n'est embarqué ; rien n'est
   demandé avant un toucher en mode Lire. L'index d'un théâtre se lit une fois par session (un échec n'est pas retenu).
   Une fois la première page affichée, les autres pages de la fiche ouverte sont demandées une à une, en arrière-plan, et gardées en mémoire
   (URL → image) tant que la fiche reste ouverte ; la mémoire est vidée à la fermeture ou à l'ouverture d'une autre fiche. */
const FICHES_FORMAT = 'dcs-fiches-v1';
const FI_BASE = PUBLIC_TILES + 'fiches/';
const FI_MARGIN = 10;          /* page entière : marge d'ouverture, en px */
const FI_MARGIN_CADRE = 6;     /* page cadrée (hélistation) : marge d'ouverture, en px */
const FI_ZMAX = 8;             /* grossissement maximal : 8 px d'écran par px d'image */
const FI_WHEEL = 1.15;         /* un cran de molette */
const FI_KEEP = 48;            /* la page garde au moins 48 px visibles dans la scène */
const FI_LARGEUR = 520;        /* largeur de la fenêtre au moins, pendant le chargement et sans fiche, en px */
const FI_INDEX = new Map();    /* théâtre → promesse de l'index valide ; retirée en cas d'échec */
const FI = {
  seq: 0, imgSeq: 0, name: '', heli: false, theatre: '', phase: '', edition: '', pages: [], cur: 0, pageErr: false,
  imgLoading: false, mem: new Map(), bg: false, pw: FI_LARGEUR,
  img: null, iw: 0, ih: 0, s: 1, x: 0, y: 0, dirty: false, ptrs: new Map(), g: null, tap: null, lastTap: null, bound: false
};

function ficheIndexOf(theatre) {
  if (FI_INDEX.has(theatre)) return FI_INDEX.get(theatre);
  let p;
  try {
    p = fetch(FI_BASE + encodeURIComponent(theatre) + '/index.json', { cache: 'no-cache' })
      .then(r => { if (r.status === 404) return { format: FICHES_FORMAT, edition: '', fiches: {} }; if (!r.ok) throw new Error('http'); return r.json(); })
      .then(j => {
        const isObj = v => v && typeof v === 'object' && !Array.isArray(v);
        if (!isObj(j) || j.format !== FICHES_FORMAT || !isObj(j.fiches)) throw new Error('format');
        return j;
      });
  } catch (e) { p = Promise.reject(e); }
  FI_INDEX.set(theatre, p);
  p.catch(() => { if (FI_INDEX.get(theatre) === p) FI_INDEX.delete(theatre); });
  return p;
}

/* Les pages utilisables d'une entrée de l'index : titre et fichier en texte ; cadre = quatre fractions, largeur et hauteur positives */
function ficheCleanPages(entry) {
  if (!entry || typeof entry !== 'object' || !Array.isArray(entry.pages)) return [];
  const out = [];
  entry.pages.forEach(p => {
    if (!p || typeof p !== 'object' || typeof p.fichier !== 'string' || !p.fichier.trim()) return;
    const cd = p.cadre;
    const ok = Array.isArray(cd) && cd.length === 4 && cd.every(v => typeof v === 'number' && isFinite(v)) && cd[2] > 0 && cd[3] > 0;
    out.push({ titre: str(p.titre), fichier: p.fichier.trim(), cadre: ok ? cd.slice() : null });
  });
  return out;
}

function ficheOpen(name, heli) {
  const seq = ++FI.seq;
  const th = S.theatre;
  FI.name = name; FI.heli = !!heli; FI.theatre = th; FI.phase = 'load'; FI.edition = ''; FI.pages = []; FI.cur = 0; FI.pageErr = false;
  FI.mem = new Map(); FI.bg = false;
  ficheDropImg();
  ficheSizeReset();
  ficheRender();
  rtShow('fiche', null, 'fiche-fermer');
  ficheIndexOf(th).then(idx => {
    if (seq !== FI.seq) return;
    FI.edition = typeof idx.edition === 'string' ? idx.edition.trim() : '';
    FI.pages = ficheCleanPages(Object.prototype.hasOwnProperty.call(idx.fiches, name) ? idx.fiches[name] : null);
    FI.phase = FI.pages.length ? 'ok' : 'none';
    FI.imgLoading = FI.phase === 'ok';
    ficheRender();
    if (FI.phase === 'ok') ficheShowPage(0);
  }, () => {
    if (seq !== FI.seq) return;
    FI.phase = 'down';
    ficheRender();
  });
}

function ficheReset() {
  FI.seq++;
  FI.phase = '';
  FI.mem = new Map(); FI.bg = false;
  ficheDropImg();
  ficheSizeReset();
  $('fiche-msg').hidden = true;
  FI.ptrs.clear(); FI.g = null; FI.tap = null; FI.lastTap = null;
}

function ficheDropImg() {
  FI.imgSeq++;
  if (FI.img && FI.img.parentNode) FI.img.parentNode.removeChild(FI.img);
  FI.img = null; FI.iw = 0; FI.ih = 0; FI.dirty = false; FI.imgLoading = false;
}

/* Les textes et ce qui se montre selon l'état : chargement, fiche, pas de fiche, serveur muet, page muette */
function ficheRender() {
  $('fiche-titre').textContent = FI.name;
  $('fiche-type').textContent = t(FI.heli ? 'fiche.type.h' : 'fiche.type.a');
  /* les onglets ne se refont que si leurs libellés changent : le focus d'un onglet touché reste en place */
  const tabs = $('fiche-pages');
  const labels = FI.phase === 'ok' ? FI.pages.map(p => FI.heli ? t('fiche.dir', { n: p.titre }) : p.titre) : [];
  const sig = JSON.stringify(labels);
  if (tabs.getAttribute('data-sig') !== sig) {
    tabs.setAttribute('data-sig', sig);
    tabs.innerHTML = labels.map((l, i) => '<button type="button" class="rt-btn" data-i="' + i + '">' + esc(l) + '</button>').join('');
  }
  ficheMarkTabs();
  const msg = $('fiche-msg');
  const kind = FI.phase === 'none' ? 'none' : FI.phase === 'down' ? 'down' : (FI.phase === 'ok' && FI.pageErr) ? 'page'
    : (FI.phase === 'load' || (FI.phase === 'ok' && FI.imgLoading)) ? 'load' : '';
  msg.hidden = !kind;
  if (kind) {
    msg.querySelector('b').textContent = t('fiche.' + kind + '.t');
    msg.querySelector('span').textContent = t('fiche.' + kind + '.x');
  }
  const credit = $('fiche-credit');
  const hasCredit = FI.phase === 'none' || FI.phase === 'ok';
  credit.hidden = !hasCredit;
  credit.textContent = hasCredit ? 'Airfield Charts' + (FI.edition ? ' · ' + FI.edition : '') : '';
  const aide = $('fiche-aide');
  aide.hidden = !(FI.phase === 'ok' && !FI.pageErr && !FI.imgLoading);
  aide.textContent = t('fiche.aide');
}

function ficheMarkTabs() {
  Array.prototype.forEach.call($('fiche-pages').children, (b, i) => b.setAttribute('aria-pressed', i === FI.cur ? 'true' : 'false'));
}

function ficheUrl(page) { return FI_BASE + encodeURIComponent(FI.theatre) + '/' + encodeURI(page.fichier); }

/* La mémoire de la fiche ouverte : URL → image. Une page n'est demandée qu'une fois ; un échec n'est pas retenu.
   cb(ok, img) est appelé tout de suite si l'image est déjà là, sinon à son arrivée (ou à son échec). */
function ficheMemLoad(url, cb) {
  const mem = FI.mem;
  let e = mem.get(url);
  if (e && e.st === 'ok') { cb(true, e.img); return; }
  if (!e) {
    e = { st: 'load', img: new Image(), cbs: [] };
    mem.set(url, e);
    const done = ok => {
      e.img.onload = null; e.img.onerror = null;
      e.st = ok ? 'ok' : 'err';
      if (!ok && mem.get(url) === e) mem.delete(url);
      const list = e.cbs; e.cbs = [];
      list.forEach(f => f(ok, e.img));
    };
    e.img.onload = () => done(true);
    e.img.onerror = () => done(false);
    e.img.src = url;
  }
  e.cbs.push(cb);
}

/* Une fois la première page affichée : les autres pages, une à une, dans l'ordre des onglets ; un échec ne montre rien */
function ficheBgStart(seq) {
  if (FI.bg || seq !== FI.seq) return;
  FI.bg = true;
  const urls = FI.pages.map(ficheUrl);
  let k = 0;
  const next = () => {
    if (seq !== FI.seq || k >= urls.length) return;
    ficheMemLoad(urls[k++], () => next());
  };
  next();
}

/* Affiche la page i : l'image de la mémoire si elle y est, sinon demandée ; cachée jusqu'à son chargement, puis ajustée */
function ficheShowPage(i) {
  const page = FI.pages[i];
  if (!page) return;
  ficheDropImg();
  FI.cur = i; FI.pageErr = false; FI.ptrs.clear(); FI.g = null; FI.tap = null; FI.lastTap = null;
  const token = FI.imgSeq, seq = FI.seq;
  const url = ficheUrl(page);
  const have = FI.mem.get(url);
  FI.imgLoading = !(have && have.st === 'ok');
  ficheRender();
  ficheMemLoad(url, (ok, img) => {
    if (token !== FI.imgSeq || seq !== FI.seq) return;
    if (!ok) {
      ficheDropImg();
      FI.pageErr = true;
      ficheRender();
      return;
    }
    img.alt = (FI.name + ' · ' + page.titre);
    img.draggable = false;
    img.style.visibility = 'hidden';
    FI.img = img;
    $('fiche-scene').insertBefore(img, $('fiche-msg'));
    FI.imgLoading = false;
    FI.iw = img.naturalWidth; FI.ih = img.naturalHeight;
    ficheRender();             /* d'abord les textes : le pied prend sa hauteur avant la mesure de la scène */
    ficheSize();
    ficheFit();
    img.style.visibility = '';
    ficheBgStart(seq);
  });
}

/* Ce que l'ouverture montre, en px d'image, et sa marge : la page entière ou son cadre */
function ficheOpenRect() {
  const pg = FI.pages[FI.cur];
  if (pg && pg.cadre) return { rx: pg.cadre[0] * FI.iw, ry: pg.cadre[1] * FI.ih, rw: pg.cadre[2] * FI.iw, rh: pg.cadre[3] * FI.ih, m: FI_MARGIN_CADRE };
  return { rx: 0, ry: 0, rw: FI.iw, rh: FI.ih, m: FI_MARGIN };
}

/* La largeur de la fenêtre : celle qui laisse la page (ou son cadre) remplir la hauteur de la scène avec sa marge. Elle ne fait que croître jusqu'à
   ficheSizeReset (fermeture, autre fiche, écran redimensionné). Deux passes au plus : élargie, la fenêtre peut mettre les onglets sur moins de rangées,
   et la scène gagne en hauteur. */
function ficheSize() {
  if (!FI.img || !FI.iw || !FI.ih) return;
  const sc = $('fiche-scene'), panel = sc.parentNode;
  for (let k = 0; k < 2; k++) {
    if (!sc.clientWidth || !sc.clientHeight) return;
    const { rw, rh, m } = ficheOpenRect();
    const need = Math.ceil(rw * (sc.clientHeight - 2 * m) / rh + 2 * m) + panel.offsetWidth - sc.clientWidth;
    if (need <= FI.pw) return;
    FI.pw = need;
    panel.style.setProperty('--fi-w', need + 'px');
  }
}

function ficheSizeReset() {
  FI.pw = FI_LARGEUR;
  $('fiche-scene').parentNode.style.removeProperty('--fi-w');
}

/* L'ajustement d'ouverture : la page entière (10 px de marge) ou son cadre (6 px), centré dans la scène */
function ficheOpenView() {
  const sc = $('fiche-scene');
  const w = sc.clientWidth, h = sc.clientHeight;
  const { rx, ry, rw, rh, m } = ficheOpenRect();
  const s = Math.max(0.01, Math.min((w - 2 * m) / rw, (h - 2 * m) / rh));
  const whole = Math.max(0.01, Math.min((w - 2 * FI_MARGIN) / FI.iw, (h - 2 * FI_MARGIN) / FI.ih));
  return { s: s, x: w / 2 - (rx + rw / 2) * s, y: h / 2 - (ry + rh / 2) * s, smin: Math.min(s, whole) * 0.5, smax: Math.max(FI_ZMAX, s * 4) };
}

function ficheApply() {
  if (!FI.img) return;
  const sc = $('fiche-scene'), w = sc.clientWidth, h = sc.clientHeight;
  FI.x = Math.min(w - FI_KEEP, Math.max(FI_KEEP - FI.iw * FI.s, FI.x));
  FI.y = Math.min(h - FI_KEEP, Math.max(FI_KEEP - FI.ih * FI.s, FI.y));
  FI.img.style.width = FI.iw + 'px';
  FI.img.style.height = FI.ih + 'px';
  FI.img.style.transform = 'translate(' + FI.x + 'px,' + FI.y + 'px) scale(' + FI.s + ')';
}

function ficheFit() {
  if (!FI.img || !FI.iw || !FI.ih) return;
  const sc = $('fiche-scene');
  if (!sc.clientWidth || !sc.clientHeight) return;
  const v = ficheOpenView();
  FI.s = v.s; FI.x = v.x; FI.y = v.y; FI.dirty = false;
  ficheApply();
}

/* Le grossissement autour d'un point de la scène (px de la scène, bord intérieur) */
function ficheZoomAt(s2, cx, cy) {
  const v = ficheOpenView();
  s2 = Math.min(v.smax, Math.max(v.smin, s2));
  const k = s2 / FI.s;
  FI.x = cx - (cx - FI.x) * k;
  FI.y = cy - (cy - FI.y) * k;
  FI.s = s2;
  FI.dirty = true;
  ficheApply();
}

function ficheScenePt(ev) {
  const sc = $('fiche-scene'), r = sc.getBoundingClientRect();
  return { x: ev.clientX - r.left - sc.clientLeft, y: ev.clientY - r.top - sc.clientTop };
}

/* Le geste en cours se rebase à chaque doigt posé ou levé : un doigt déplace, deux doigts déplacent et zooment autour du point médian */
function ficheGestStart() {
  const pts = Array.from(FI.ptrs.values());
  if (!pts.length) { FI.g = null; return; }
  const c = pts.length > 1 ? { x: (pts[0].x + pts[1].x) / 2, y: (pts[0].y + pts[1].y) / 2 } : { x: pts[0].x, y: pts[0].y };
  FI.g = { n: Math.min(2, pts.length), s0: FI.s, x0: FI.x, y0: FI.y, cx: c.x, cy: c.y, d: pts.length > 1 ? Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y) : 0 };
}

function ficheGestMove() {
  const g = FI.g;
  if (!g || !FI.img || !FI.iw) return;
  const pts = Array.from(FI.ptrs.values());
  const sc = $('fiche-scene'), r = sc.getBoundingClientRect();
  let c, s = g.s0;
  if (g.n > 1 && pts.length > 1) {
    c = { x: (pts[0].x + pts[1].x) / 2, y: (pts[0].y + pts[1].y) / 2 };
    const d = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
    if (g.d > 0) { const v = ficheOpenView(); s = Math.min(v.smax, Math.max(v.smin, g.s0 * d / g.d)); }
  } else c = { x: pts[0].x, y: pts[0].y };
  const ox = r.left + sc.clientLeft, oy = r.top + sc.clientTop;
  /* le point de la page qui était sous le point médian de départ suit le point médian actuel */
  const ux = (g.cx - ox - g.x0) / g.s0, uy = (g.cy - oy - g.y0) / g.s0;
  FI.s = s;
  FI.x = (c.x - ox) - ux * s;
  FI.y = (c.y - oy) - uy * s;
  FI.dirty = true;
  ficheApply();
}

function ficheBind() {
  if (FI.bound) return;
  FI.bound = true;
  const sc = $('fiche-scene');
  ['fiche-fond', 'fiche-fermer'].forEach(id => $(id).addEventListener('click', () => rtHide('fiche')));
  $('fiche-pages').addEventListener('click', ev => {
    const b = ev.target.closest('button[data-i]');
    if (!b) return;
    const i = parseInt(b.dataset.i, 10);
    if (i === FI.cur && !FI.pageErr) return;
    FI.cur = i;
    ficheMarkTabs();
    ficheShowPage(i);
  });
  sc.addEventListener('pointerdown', ev => {
    if (!FI.img || (ev.pointerType === 'mouse' && ev.button !== 0)) return;
    ev.preventDefault();
    try { sc.setPointerCapture(ev.pointerId); } catch (e) { /* ignore */ }
    FI.ptrs.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
    if (FI.ptrs.size === 1) FI.tap = { t: ev.timeStamp, x: ev.clientX, y: ev.clientY, ok: true };
    else if (FI.tap) FI.tap.ok = false;       /* un second doigt : ce n'est plus un toucher */
    ficheGestStart();
  });
  sc.addEventListener('pointermove', ev => {
    if (!FI.ptrs.has(ev.pointerId)) return;
    FI.ptrs.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
    if (FI.tap && FI.tap.ok && Math.hypot(ev.clientX - FI.tap.x, ev.clientY - FI.tap.y) > 10) FI.tap.ok = false;
    ficheGestMove();
  });
  const up = ev => {
    if (!FI.ptrs.has(ev.pointerId)) return;
    const alone = FI.ptrs.size === 1;
    FI.ptrs.delete(ev.pointerId);
    try { sc.releasePointerCapture(ev.pointerId); } catch (e) { /* ignore */ }
    if (ev.type === 'pointerup' && alone && FI.tap && FI.tap.ok && ev.timeStamp - FI.tap.t < 500) {
      /* deux touchers rapprochés : l'ajustement d'ouverture */
      const lt = FI.lastTap;
      if (lt && ev.timeStamp - lt.t < 400 && Math.hypot(ev.clientX - lt.x, ev.clientY - lt.y) < 40) { FI.lastTap = null; ficheFit(); }
      else FI.lastTap = { t: ev.timeStamp, x: ev.clientX, y: ev.clientY };
    }
    if (alone) FI.tap = null;
    ficheGestStart();
  };
  sc.addEventListener('pointerup', up);
  sc.addEventListener('pointercancel', up);
  sc.addEventListener('dblclick', ev => { ev.preventDefault(); ficheFit(); });
  sc.addEventListener('wheel', ev => {
    ev.preventDefault();
    if (!FI.img || !FI.iw) return;
    let n = -ev.deltaY / (ev.deltaMode === 1 ? 3 : 100);      /* un cran = 100 px (ou 3 lignes) */
    n = Math.max(-3, Math.min(3, n));
    if (!n) return;
    const p = ficheScenePt(ev);
    ficheZoomAt(FI.s * Math.pow(FI_WHEEL, n), p.x, p.y);
  }, { passive: false });
  const refit = () => { if (!FI.img || !FI.iw) return; if (FI.dirty) ficheApply(); else ficheFit(); };
  if (typeof ResizeObserver === 'function') new ResizeObserver(refit).observe(sc);
  else window.addEventListener('resize', refit);
  /* l'écran redimensionné : la largeur se recalcule sur la page affichée (un zoom en cours reste, par refit) */
  window.addEventListener('resize', () => { if ($('fiche').hidden) return; ficheSizeReset(); ficheSize(); if (typeof ResizeObserver !== 'function') refit(); });
}

function rtPointsLabel(n) { return t(n === 1 ? 'rt.open.n1' : 'rt.open.n', { n: n }); }

function rtOpenRender() {
  $('rt-open-file').textContent = t('rt.open.file', { name: RT.fileName });
  $('rt-theatre').innerHTML = routeToolTheatres().map(x => '<option value="' + x.id + '">' + esc(t('th.' + x.id)) + '</option>').join('');
  $('rt-theatre').value = RT.theatre;
  $('rt-routes').innerHTML = RT.routes.map((r, i) =>
    '<label class="rt-row"><input type="radio" name="rt-route" value="' + i + '"' + (i === RT.sel ? ' checked' : '') + '>' +
    '<span class="rt-nm">' + esc(r.name === '' ? t('rt.open.untitled') : r.name) + '</span>' +
    '<span class="rt-n">' + esc(rtPointsLabel(r.points.length)) + '</span></label>').join('');
  $('rt-replace-note').hidden = !S.points.length;
}

/* Un fichier du Route Tool lu : la fenêtre s'ouvre, le théâtre préchoisi */
function openRouteToolModal(fileName, data) {
  const named = theatreOfFileName(fileName);
  RT.fileName = fileName;
  RT.routes = data.routes;
  RT.sel = 0;
  RT.theatre = hasRouteTool(named) ? named : (hasRouteTool(S.theatre) ? S.theatre : routeToolTheatres()[0].id);
  rtOpenRender();
  rtShow('rt-open-modal', impOpener(), 'rt-theatre');
}

function rtOpenGo() {
  const r = RT.routes[RT.sel];
  if (!r) return;
  const th = RT.theatre;
  const pts = [];
  let dropped = 0;
  r.points.forEach(p => {
    const ll = dcsToLl(th, p.x, p.y);
    if (!validCoord(ll.lat, ll.lon)) return;
    if (pts.length >= MAX_POINTS) { dropped++; return; }
    pts.push({ name: p.name !== '' ? p.name : nextName(pts, pts.length), lat: r7(ll.lat), lon: r7(ll.lon), alt: p.alt, altRef: p.altRef });
  });
  rtHide('rt-open-modal');
  openAsRoute({ name: r.name, theatre: th, units: S.units, navDisplay: S.navDisplay, groundSpeed: S.groundSpeed, speedMargin: S.speedMargin, legBoxes: S.legBoxes, turnBank: S.turnBank, points: pts, refs: [] },
    () => t('toast.rtOpened') + (dropped ? ' · ' + t('toast.dropped', { n: dropped }) : ''));
}

function rtExportName() {
  const v = $('rt-name').value.trim();
  return v !== '' ? v : t('app.title');
}

function rtExportRender() {
  /* le nom du fichier garde sa casse (le bouton est en capitales) */
  $('rt-add').innerHTML = esc(t('rt.exp.add', { t: '\u0001' })).replace('\u0001.lua', '<span class="rt-fn">' + esc(S.theatre) + '.lua</span>');
  $('rt-help').textContent = t('rt.exp.help', { t: S.theatre });
  $('rt-refs-note').hidden = !S.refs.length;
}

function openExportRouteTool() {
  if (!S.points.length || !hasRouteTool(S.theatre)) return;
  $('rt-name').value = S.name.trim() !== '' ? S.name.trim() : t('app.title');
  rtExportRender();
  rtShow('rt-export-modal', $('btn-export-menu'), 'rt-name');
}

/* Remet le fichier au navigateur : partage (tablette) ou téléchargement, sous le nom exact <théâtre>.lua, UTF-8 sans BOM */
function deliverLua(parts, fname, msg, type) {
  const blob = new Blob(parts, { type: type || 'application/octet-stream' });
  if (navigator.share && navigator.canShare) {
    try {
      const file = new File(parts, fname, { type: type || 'text/plain' });
      if (navigator.canShare({ files: [file] })) {
        navigator.share({ files: [file], title: t('app.title'), text: fname }).catch(() => {
          fallbackDownload(blob, fname, msg);
        });
        return;
      }
    } catch (e) { /* repli ci-dessous */ }
  }
  fallbackDownload(blob, fname, msg);
}

function rtFinish(parts, name, finalName) {
  const fname = S.theatre + '.lua';
  rtHide('rt-export-modal');
  let msg = t('toast.rtReady', { t: S.theatre });
  if (finalName !== name) msg = t('toast.rtTaken', { name: finalName }) + ' ' + msg;
  deliverLua(parts, fname, '');
  showToast(msg, { type: 'ok', ms: 6500 });
}

/* « Créer un fichier neuf » */
function rtExportNew() {
  const name = rtExportName();
  const block = routeToolBlock(name, S.points, S.theatre);
  rtFinish([new TextEncoder().encode('presets = \n{\n' + block + RT_END + '\n')], name, name);
}

/* « Ajouter à mon fichier… » : le fichier choisi est lu, contrôlé, puis reçoit la route avant sa dernière ligne de fin */
function rtExportAdd(file) {
  const th = S.theatre;
  readFileBytes(file, bytes => {
    const data = parseRouteTool(bytesToText(bytes));
    if (!data) { showToast(t('err.rt'), { type: 'err' }); return; }
    const named = theatreOfFileName(file.name);
    if (named && named !== th) { showToast(t('toast.rtOther', { theatre: t('th.' + named), t: th }), { type: 'err' }); return; }
    const name = rtExportName();
    const finalName = freeRouteName(name, data.routes.map(r => r.name));
    const parts = appendRouteBlock(bytes, routeToolBlock(finalName, S.points, th));
    if (!parts) { showToast(t('err.rt'), { type: 'err' }); return; }
    rtFinish(parts, name, finalName);
  }, () => showToast(t('err.rt'), { type: 'err' }));
}

/* ============= CALQUES : SECTION DU PANNEAU, FENÊTRES D'IMPORT ET D'EXPORT ============= */
/* FR : le singulier jusqu'à 1 (0 compris) ; EN : le singulier pour 1 seulement */
function cfOne(n) { return CURRENT_LANG === 'fr' ? n < 2 : n === 1; }

/* Les calques ont changé : enregistrer (false si le stockage refuse), refaire la section et la carte */
function layersChanged() {
  const ok = persistLayers();
  renderLayers();
  drawLayers();
  drAfterLayers();
  return ok;
}

function renderLayers() {
  const n = CF_LAYERS.length;
  $('sec-layers').hidden = false;                    /* la section porte l'import des calques : elle est toujours là */
  $('layers-empty').hidden = n > 0;                     /* sous 1 024 px l'onglet Calques est toujours là : sans calque, la note dit comment en avoir */
  $('btn-layers-clear').hidden = n === 0;
  $('layers-count').textContent = t(n === 1 ? 'layers.count.1' : 'layers.count.n', { n: n });
  rpFoldRefresh();
  $('layers-list').innerHTML = CF_LAYERS.map(l => {
    const bg = cfIsBg(l);
    /* un calque Battleground : sous le nom et les comptes, le cadenas et « Lecture seule · à jour à {h} » ; à droite ⟳ (recharger) quand le pont de la Ready Room répond, sinon le × des calques d'un fichier */
    const ro = bg ? '<span class="cf-meta"><span class="cf-lock">' + DR_ICONS.lock + '</span>' + esc(bgReadOnly(l)) + '</span>' : '';
    const end = bg && BG.bridge
      ? '<button type="button" class="cf-del cf-ref" data-act="reload" title="' + esc(t('bg.reload')) + '" aria-label="' + esc(t('bg.reload')) + '"' + (BG.busy ? ' disabled' : '') + '>⟳</button>'
      : '<button type="button" class="cf-del" data-act="del" title="' + esc(t('layers.remove')) + '" aria-label="' + esc(t('layers.remove')) + '">×</button>';
    return '<div class="cf-row' + (bg ? ' cf-row-bg' : '') + '" data-id="' + esc(l.id) + '" title="' + esc(l.source.file) + '">' +
      '<label class="cf-vis"><input type="checkbox" data-act="vis"' + (l.visible ? ' checked' : '') + ' aria-label="' + esc(l.name) + '"></label>' +
      '<div class="cf-main"><span class="cf-nm">' + esc(l.name) + '</span><span class="cf-n">' + esc(cfCounts(l.items)) + '</span>' + ro + '</div>' + end + '</div>';
  }).join('');
}

/* ---- Le calque DCS Battleground du serveur : en mémoire seulement, en lecture seule, par le pont de la Ready Room (window.parent.MP_RR_CALQUE) ou d'un fichier dcs-layers-v1 ---- */
const BG = { bridge: false, busy: false, n: 0 };      /* bridge : le dernier appel du pont n'a pas rendu null ; busy : un chargement est en cours ; n : le nombre de chargements finis (ouverture, réaffichage, ⟳) */

/* « Lecture seule · à jour à {h} », ou « Lecture seule » seul quand l'heure manque ou ne se lit pas */
function bgReadOnly(l) {
  const h = bgHour(l.source.updated);
  return h ? t('bg.ro.at', { h: h }) : t('bg.ro');
}

/* Le pont du shell, ou null (hors d'un shell, le Route Planner ne le voit pas) */
function bgBridge() {
  try { return (window.parent && window.parent !== window && typeof window.parent.MP_RR_CALQUE === 'function') ? window.parent.MP_RR_CALQUE : null; } catch (e) { return null; }
}

/* L'appel du pont : rend null (pas de pont, ou hors Ready Room), { none: true } (le serveur n'a pas de calque), { err: true }, ou l'objet reçu, recopié ici */
async function bgCall() {
  const f = bgBridge();
  if (!f) return null;
  try {
    const r = await f.call(window.parent);
    return (r === null || r === undefined) ? null : JSON.parse(JSON.stringify(r));
  } catch (e) { return { err: true }; }
}

/* Les calques Battleground d'une réponse : la liste (vide si le serveur n'en a plus : { none: true }, ou un objet dcs-layers-v1 valide sans calque de source « battleground »,
   les autres sources étant ignorées) ; null s'il n'y a rien d'utile (rien, { err }, une réponse qui n'est pas un objet dcs-layers-v1) */
function bgTake(r) {
  if (!isPlainObj(r)) return null;
  if (r.none === true) return [];
  if (r.format !== LAYERS_FORMAT || !Array.isArray(r.layers)) return null;
  return r.layers.map(cfLayer).filter(l => l && cfIsBg(l));
}

/* Ils remplacent tous les calques Battleground présents (à la place du premier, sinon en tête) ; un calque de même id garde sa case cochée ou décochée ; une liste vide les retire tous ; rien ne s'enregistre */
function bgApply(lays) {
  const old = CF_LAYERS.filter(cfIsBg);
  const at = Math.max(0, CF_LAYERS.findIndex(cfIsBg));
  lays.forEach(l => { const o = old.find(x => x.id === l.id); if (o) l.visible = o.visible; });
  CF_LAYERS = CF_LAYERS.filter(l => !cfIsBg(l));
  CF_LAYERS.splice(Math.min(at, CF_LAYERS.length), 0, ...lays);
  renderLayers();
  drawLayers();
  drAfterLayers();
}

/* Un chargement : l'appel du pont, puis le calque reçu remplace ceux présents ; rend vrai si le serveur a répondu (même sans calque), faux sinon (le dernier reçu reste affiché).
   Sans pont, rien ne se passe. Un seul chargement à la fois. */
async function bgLoad() {
  if (BG.busy) return false;
  if (!bgBridge()) { BG.bridge = false; BG.n++; return false; }
  BG.busy = true;
  renderLayers();
  let lays = null;
  try {
    const r = await bgCall();
    BG.bridge = r !== null;
    lays = bgTake(r);
  } finally { BG.busy = false; }
  if (lays) bgApply(lays); else renderLayers();
  BG.n++;
  return lays !== null;
}

/* ⟳ : le même chargement, avec ses toasts ; un calque reçu remplace, sinon le dernier reçu reste et un toast le dit */
async function bgReload() {
  if (BG.busy) return;
  const ok = await bgLoad();
  showToast(t(ok ? 'bg.updated' : 'bg.err'), { type: ok ? 'ok' : 'err' });
}

function cfLayerOfRow(el) {
  const row = el.closest('.cf-row');
  return row ? CF_LAYERS.find(x => x.id === row.dataset.id) : null;
}

async function removeLayer(l) {
  if (!(await askConfirm({ title: t('confirm.layer.title', { name: l.name }), text: t('confirm.layer.text'), verb: t('ui.verb.remove'), danger: true }))) return;
  if (CF_LAYERS.indexOf(l) < 0) return;
  CF_LAYERS = CF_LAYERS.filter(x => x !== l);
  layersChanged();
}

async function removeAllLayers() {
  if (!CF_LAYERS.length || !(await askConfirm({ title: t('confirm.layers.title'), text: t('confirm.layers.text'), verb: t('ui.verb.removeall'), danger: true }))) return;
  CF_LAYERS = [];
  layersChanged();
}

/* ---- Fenêtre « Calques CombatFlite » : un .cf lu, les calques à cocher ---- */
const CFI = { fileName: '', theatre: '', known: true, layers: [], checked: [] };

function cfTheatreMsg() { return t('toast.cfTheatre', { t: CFI.theatre, theatre: t('th.' + S.theatre) }); }

function cfImportRender() {
  const tid = cfTheatreId(CFI.theatre);
  $('cf-import-file').textContent = t('cf.file', { name: CFI.fileName, t: tid ? t('th.' + tid) : CFI.theatre });
  $('cf-import-list').innerHTML = CFI.layers.map((l, i) =>
    '<label class="rt-row"><input type="checkbox" data-i="' + i + '"' + (CFI.checked[i] ? ' checked' : '') + '>' +
    '<span class="rt-nm">' + esc(l.name) + '</span><span class="rt-n">' + esc(cfCounts(l.items)) + '</span></label>').join('');
}

/* Le théâtre du fichier, s'il est connu, devient celui du Route Planner (comme un choix à la liste : la route reste) ; sinon il reste et un toast le dit */
function openCfImport(fileName, res) {
  CFI.fileName = fileName;
  CFI.theatre = res.theatre;
  CFI.layers = res.layers;
  CFI.checked = res.pre.slice();
  const id = cfTheatreId(res.theatre);
  CFI.known = !!id;
  if (id) { if (id !== S.theatre) setTheatre(id); }
  else showToast(cfTheatreMsg(), 5000);
  cfImportRender();
  rtShow('cf-import-modal', impOpener(), 'cf-import-go');
  const first = $('cf-import-list').querySelector('input');
  if (first) first.focus({ preventScroll: true });
}

/* « Afficher » : les calques cochés s'ajoutent aux calques présents (un même id remplace le sien) ; la carte ne bouge pas */
function cfImportGo() {
  const picked = CFI.layers.filter((l, i) => CFI.checked[i]).map(l => Object.assign(uiCopy(l), { visible: true }));
  cfMerge(picked);
  rtHide('cf-import-modal');
  if (!layersChanged()) return;
  let msg = t(cfOne(picked.length) ? 'toast.cfShown.1' : 'toast.cfShown.n', { n: picked.length });
  if (!CFI.known) msg += ' · ' + cfTheatreMsg();
  showToast(msg, { type: 'ok', ms: CFI.known ? 2600 : 5000 });
}

/* ============= LE MENU « AFFICHAGE » (lot rp-v1.12.1) ============= */
/* Ce qu'on masque ou montre sur la carte : la route, les points de référence, les dessins, les symboles OTAN, les calques importés, puis les quatre
   lignes de fond (grille, villes, aérodromes, lieux) qui reprennent le rôle des anciennes bascules de la barre. Masqué = non dessiné (ni vu ni touchable) ;
   les cinq premières lignes vivent dans rp_display_v1, les quatre autres dans S.ui (route_state_v1, comme avant). */
const DSP = { open: false, panel: null, x0: 0, y0: 0 };
const DSP_ROWS = [
  { g: '', k: 'relief', l: 'dsp.relief' },       /* la première ligne sous le titre, sans sous-titre à elle */
  { g: '', k: 'threats', l: 'dsp.threats' },     /* les menaces : juste sous « Relief », même groupe */
  { g: '', k: 'profile', l: 'dsp.profile' },     /* le profil du sol : juste sous « Menaces », même groupe */
  { g: 'mission', k: 'routes', l: 'dsp.routes', seg: true, n: () => String(RSET.routes.length) },
  { g: 'mission', k: 'refs', l: 'dsp.refs', n: () => String(S.refs.length) },
  { g: 'layers', k: 'draw', l: 'dsp.draw' },
  { g: 'layers', k: 'sym', l: 'dsp.sym' },
  { g: 'layers', k: 'cf', l: 'dsp.cf' },
  { g: 'base', k: 'grid', l: 'tb.grid' },
  { g: 'base', k: 'towns', l: 'tb.towns' },
  { g: 'base', k: 'airfields', l: 'tb.airfields' },
  { g: 'base', k: 'places', l: 'tb.places' }
];

function loadDisplay() {
  try {
    const raw = localStorage.getItem(KEY_DISPLAY);
    const o = raw ? JSON.parse(raw) : null;
    if (o && typeof o === 'object' && !Array.isArray(o)) {
      Object.keys(DISP).forEach(k => { if (k !== 'routes' && typeof o[k] === 'boolean') DISP[k] = o[k]; });
      /* « routes » remplace « route » : un profil d'avant (route: false) s'ouvre sur « Aucune », (route: true) sur « Toutes » */
      if (Number.isInteger(o.thrStep) && o.thrStep >= 0 && o.thrStep <= 99) DISP.thrStep = o.thrStep;      /* le rang de la hauteur vérifiée (menaces) */
      DISP.bgInt = Number.isInteger(o.bgInt) && o.bgInt >= 20 && o.bgInt <= 100 && o.bgInt % 5 === 0 ? o.bgInt : 100;      /* l'intensité du fond : 20 à 100, de 5 en 5, sinon 100 */
      if (BND_SCALES.indexOf(o.bandScale) !== -1) DISP.bandScale = o.bandScale;      /* l'échelle des bandes de carte */
      DISP.symSet = o.symSet === 'sil' ? 'sil' : 'nato';      /* le dessin des symboles : « nato » (OTAN) sauf « sil » */
      if (ROUTES_SHOW.indexOf(o.routes) !== -1) DISP.routes = o.routes;
      else if (o.route === false) DISP.routes = 'none';
      else if (o.route === true) DISP.routes = 'all';
    }
  } catch (e) { /* valeurs par défaut */ }
}
function saveDisplay() {
  try { localStorage.setItem(KEY_DISPLAY, JSON.stringify({ routes: DISP.routes, refs: DISP.refs, draw: DISP.draw, sym: DISP.sym, symSet: DISP.symSet, cf: DISP.cf, diss: DISP.diss, relief: DISP.relief, threats: DISP.threats, profile: DISP.profile, profFold: DISP.profFold, legFold: DISP.legFold, thrStep: DISP.thrStep, bandScale: DISP.bandScale, bgInt: DISP.bgInt })); } catch (e) { /* stockage indisponible */ }
}

/* L'état d'une ligne : cochée, grisée, info-bulle */
function dspState(k) {
  if (k === 'relief') {
    const has = reliefTheatre(S.theatre);
    return { on: has && !!DISP.relief, off: !has, tip: t(has ? 'dsp.relief.tip' : 'dsp.relief.off') };
  }
  if (k === 'threats') return { on: !!DISP.threats, off: false, tip: t('dsp.threats.tip') };
  if (k === 'profile') {
    const has = reliefTheatre(S.theatre);
    return { on: has && !!DISP.profile, off: !has, tip: t(has ? 'dsp.profile.tip' : 'dsp.profile.off') };
  }
  if (k === 'grid') return { on: !!S.ui.grid, off: false, tip: t('tb.grid') };
  if (k === 'places') return { on: !!S.ui.places, off: false, tip: t('tb.places.tip') };
  if (k === 'towns') {
    const has = !!townsOf(S.theatre), chart = townsOnChart();
    return { on: has && !chart && !!S.ui.towns, off: !has || chart, tip: t(chart ? 'tb.towns.offChart' : has ? 'tb.towns.tip' : 'tb.towns.off') };
  }
  if (k === 'airfields') {
    const has = !!airfieldsOf(S.theatre);
    return { on: has && !!S.ui.airfields, off: !has, tip: t(has ? 'tb.airfields.tip' : 'tb.airfields.off') };
  }
  return { on: !!DISP[k], off: false, tip: '' };
}

/* Le point ambre : au moins un réglage du panneau n'est pas à sa valeur par défaut (fond Carte DCS, intensité 100, km et m, tout affiché, sauf Lieux masqué) */
function dspChanged() {
  return !(DISP.routes === 'all' && DISP.refs && DISP.draw && DISP.sym && DISP.cf && S.ui.grid && S.ui.towns && S.ui.airfields) || !!S.ui.places
    || S.ui.layer !== (dcsKey() ? 'dcs' : 'topo') || DISP.bgInt !== 100 || S.units.distance !== 'km' || S.units.altitude !== 'm' || symSilOn() || !!DISP.relief || !DISP.threats || !!DISP.profile;
}

function dspSync() {
  if (!S) return;
  const dot = $('dsp-dot');
  if (dot) dot.hidden = !dspChanged();
  if (!DSP.open || !DSP.panel) return;
  const mark = (b, on) => { b.classList.toggle('on', on); b.setAttribute('aria-checked', on ? 'true' : 'false'); b.setAttribute('aria-pressed', on ? 'true' : 'false'); };
  DSP.panel.querySelectorAll('[data-base]').forEach(b => mark(b, b.getAttribute('data-base') === S.ui.layer));
  const bi = DSP.panel.querySelector('#dsp-int');
  if (bi) {
    bi.disabled = displayLayer() === 'grid';
    if (parseInt(bi.value, 10) !== DISP.bgInt) bi.value = String(DISP.bgInt);
    const bo = DSP.panel.querySelector('#dsp-int-v');
    if (bo) bo.textContent = bgIntText(DISP.bgInt);
  }
  DSP.panel.querySelectorAll('[data-un]').forEach(b => mark(b, S.units[b.getAttribute('data-g')] === b.getAttribute('data-un')));
  DSP.panel.querySelectorAll('[data-ss]').forEach(b => mark(b, b.getAttribute('data-ss') === DISP.symSet));
  DSP_ROWS.forEach(r => {
    const row = DSP.panel.querySelector('[data-k="' + r.k + '"]');
    if (!row) return;
    if (r.seg) {
      row.querySelectorAll('[data-routes]').forEach(b => {
        const on = b.getAttribute('data-routes') === DISP.routes;
        b.classList.toggle('on', on);
        b.setAttribute('aria-checked', on ? 'true' : 'false');
        b.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
      if (r.n) row.querySelector('.dsp-n').textContent = r.n();
      return;
    }
    const st = dspState(r.k);
    row.setAttribute('aria-checked', st.on ? 'true' : 'false');
    if (st.off) row.setAttribute('aria-disabled', 'true'); else row.removeAttribute('aria-disabled');
    if (st.tip) row.title = st.tip;
    if (r.n) row.querySelector('.dsp-n').textContent = r.n();
  });
}

function dspBuild() {
  const ul = DSP.panel;
  ul.textContent = '';
  const mkHead = txt => {
    const h = document.createElement('div');
    h.className = 'tbm-head';
    h.setAttribute('role', 'presentation');
    h.textContent = txt;
    ul.appendChild(h);
  };
  const mkSeg = (label, build) => {
    const seg = document.createElement('span');
    seg.className = 'tb-group dsp-seg';
    seg.setAttribute('role', 'radiogroup');
    seg.setAttribute('aria-label', label);
    build(seg);
    return seg;
  };
  const mkBtn = (txt, attrs, off, tip) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'tb-btn';
    b.setAttribute('role', 'radio');
    Object.keys(attrs).forEach(k => b.setAttribute(k, attrs[k]));
    b.tabIndex = -1;
    b.textContent = txt;
    if (off) { b.setAttribute('aria-disabled', 'true'); if (tip) b.title = tip; }
    return b;
  };
  /* « Fond » : une rangée à choix unique, la valeur de l'ancien sélecteur de la barre */
  mkHead(t('dsp.g.fond'));
  const bm = document.createElement('div');
  bm.className = 'dsp-routes dsp-base';
  bm.appendChild(mkSeg(t('dsp.g.fond'), seg => baseRows().forEach(r => seg.appendChild(mkBtn(t(r.l), { 'data-base': r.id }, r.off, r.off ? t(r.tip || 'layer.dcsOff') : '')))));
  ul.appendChild(bm);
  /* l'intensité du fond, juste sous les boutons de Fond */
  const ir = document.createElement('div');
  ir.className = 'dsp-urow';
  const il = document.createElement('label');
  il.className = 'ui-lbl';
  il.setAttribute('for', 'dsp-int');
  il.textContent = t('dsp.int');
  const ii = document.createElement('input');
  ii.type = 'range'; ii.id = 'dsp-int'; ii.min = '20'; ii.max = '100'; ii.step = '5'; ii.value = String(DISP.bgInt);
  ii.setAttribute('aria-label', t('dsp.int.aria'));
  ii.disabled = displayLayer() === 'grid';
  const io = document.createElement('output');
  io.id = 'dsp-int-v'; io.setAttribute('for', 'dsp-int'); io.textContent = bgIntText(DISP.bgInt);
  ii.addEventListener('input', () => {
    const v = parseInt(ii.value, 10);
    if (!(v >= 20 && v <= 100)) return;
    DISP.bgInt = v; io.textContent = bgIntText(v);
    saveDisplay(); bgIntApply(); dspSync();
  });
  ir.appendChild(il); ir.appendChild(ii); ir.appendChild(io);
  ul.appendChild(ir);
  /* « Unités » : Distance km · NM, Altitude m · ft */
  mkHead(t('tb.units'));
  UN_SEGS.forEach(u => {
    const row = document.createElement('div');
    row.className = 'dsp-urow';
    const lb = document.createElement('span');
    lb.className = 'ui-lbl';
    lb.textContent = t(u.l);
    row.appendChild(lb);
    row.appendChild(mkSeg(t(u.l), seg => u.opts.forEach(o => seg.appendChild(mkBtn(t(o[1]), { 'data-un': o[0], 'data-g': u.g }, false)))));
    ul.appendChild(row);
  });
  /* « Dessin » : le dessin des symboles, juste sous leur case (elle reste active case décochée) ; absent du profil Mission Map */
  const mkSymSet = () => {
    const row = document.createElement('div');
    row.className = 'dsp-urow';
    const lb = document.createElement('span');
    lb.className = 'ui-lbl';
    lb.textContent = t('dsp.symset');
    row.appendChild(lb);
    row.appendChild(mkSeg(t('dsp.symset'), seg => ['nato', 'sil'].forEach(v => seg.appendChild(mkBtn(t('dsp.symset.' + v), { 'data-ss': v }, false)))));
    return row;
  };
  /* puis ce que la carte montre */
  mkHead(t('dsp.head'));
  let g = '';
  DSP_ROWS.forEach(r => {
    if (r.g !== g) {
      g = r.g;
      const sub = document.createElement('div');
      sub.className = 'dsp-sub';
      sub.setAttribute('role', 'presentation');
      sub.textContent = t('dsp.g.' + g);
      ul.appendChild(sub);
    }
    if (r.seg) {
      /* « Routes » : le titre et son compte, puis un sélecteur à trois positions (Aucune · Sélectionnée · Toutes) */
      const box = document.createElement('div');
      box.className = 'dsp-routes';
      box.setAttribute('role', 'group');
      box.setAttribute('aria-label', t(r.l));
      box.setAttribute('data-k', r.k);
      const h = document.createElement('div');
      h.className = 'dsp-routes-h';
      const hl = document.createElement('span');
      hl.textContent = t(r.l);
      const hn = document.createElement('span');
      hn.className = 'dsp-n';
      h.appendChild(hl);
      h.appendChild(hn);
      box.appendChild(h);
      const seg = document.createElement('span');
      seg.className = 'tb-group dsp-seg';
      seg.setAttribute('role', 'radiogroup');
      ROUTES_SHOW.forEach(v => {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'tb-btn';
        b.setAttribute('role', 'radio');
        b.setAttribute('data-routes', v);
        b.tabIndex = -1;
        b.textContent = t('dsp.routes.' + v);
        seg.appendChild(b);
      });
      box.appendChild(seg);
      ul.appendChild(box);
      return;
    }
    const row = document.createElement('div');
    row.className = 'tbm-opt dsp-opt';
    row.setAttribute('role', 'menuitemcheckbox');
    row.setAttribute('aria-checked', 'false');
    row.tabIndex = -1;
    row.setAttribute('data-k', r.k);
    const box = document.createElement('span');
    box.className = 'dsp-box';
    box.setAttribute('aria-hidden', 'true');
    const txt = document.createElement('span');
    txt.className = 'tbm-txt';
    txt.textContent = t(r.l);
    row.appendChild(box);
    row.appendChild(txt);
    if (r.n) {
      const n = document.createElement('span');
      n.className = 'dsp-n';
      row.appendChild(n);
    }
    ul.appendChild(row);
    if (r.k === 'sym' && rpSymChoice()) ul.appendChild(mkSymSet());
  });
  dspSync();
}

function dspPlace() {
  const btn = $('btn-display'), p = DSP.panel;
  const r = btn.getBoundingClientRect();
  const vw = document.documentElement.clientWidth, vh = window.innerHeight;
  const top = r.bottom + 4;
  DSP.x0 = r.left; DSP.y0 = r.top;
  p.style.minWidth = Math.max(240, r.width) + 'px';
  p.style.top = top + 'px';
  p.style.maxHeight = Math.max(60, Math.min(0.8 * vh, 600, vh - top - 8)) + 'px';
  const w = p.getBoundingClientRect().width;
  let left = r.left;
  if (left + w > vw - 8) left = vw - 8 - w;
  if (left < 8) left = 8;
  p.style.left = left + 'px';
}

function dspOpen() {
  if (DSP.open) return;
  if (TBM.cur) tbmClose(false);
  mnClose(false);
  const ul = document.createElement('div');
  ul.className = 'tbm-panel dsp-panel';
  ul.id = 'dsp-panel';
  ul.setAttribute('role', 'menu');
  ul.setAttribute('aria-label', t('tb.display'));
  ul.tabIndex = -1;
  document.body.appendChild(ul);
  DSP.panel = ul;
  DSP.open = true;
  dspBuild();
  ul.addEventListener('click', e => {
    const sg = e.target.closest ? e.target.closest('[data-routes]') : null;
    if (sg) { dspSetRoutes(sg.getAttribute('data-routes')); return; }
    const bs = e.target.closest ? e.target.closest('[data-base]') : null;
    if (bs) { if (bs.getAttribute('aria-disabled') !== 'true') dspSetBase(bs.getAttribute('data-base')); return; }
    const us = e.target.closest ? e.target.closest('[data-un]') : null;
    if (us) { unChoose(us.getAttribute('data-un')); return; }
    const ss = e.target.closest ? e.target.closest('[data-ss]') : null;
    if (ss) { dspSetSymSet(ss.getAttribute('data-ss')); return; }
    const row = e.target.closest ? e.target.closest('.dsp-opt') : null;
    if (!row || row.getAttribute('aria-disabled') === 'true') return;
    dspToggle(row.getAttribute('data-k'));
  });
  ul.addEventListener('keydown', dspKey);
  $('btn-display').classList.add('dsp-open');
  $('btn-display').setAttribute('aria-expanded', 'true');
  $('btn-display').setAttribute('aria-controls', 'dsp-panel');
  dspPlace();
  ul.focus({ preventScroll: true });
}

function dspClose(refocus) {
  if (!DSP.open) return;
  DSP.open = false;
  if (DSP.panel) DSP.panel.remove();
  DSP.panel = null;
  const b = $('btn-display');
  b.classList.remove('dsp-open');
  b.setAttribute('aria-expanded', 'false');
  if (refocus) b.focus({ preventScroll: true });
}

function dspKey(e) {
  const rows = Array.prototype.slice.call(DSP.panel.querySelectorAll('.dsp-opt:not([aria-disabled="true"]), [data-routes], [data-base]:not([aria-disabled="true"]), #dsp-int:not(:disabled), [data-un], [data-ss]'));
  const isSeg = el => el.hasAttribute('data-routes') || el.hasAttribute('data-base') || el.hasAttribute('data-un') || el.hasAttribute('data-ss');
  const pick = el => { if (el.hasAttribute('data-routes')) dspSetRoutes(el.getAttribute('data-routes')); else if (el.hasAttribute('data-base')) dspSetBase(el.getAttribute('data-base')); else if (el.hasAttribute('data-un')) unChoose(el.getAttribute('data-un')); else if (el.hasAttribute('data-ss')) dspSetSymSet(el.getAttribute('data-ss')); else dspToggle(el.getAttribute('data-k')); };
  const cur = rows.indexOf(document.activeElement);
  const go = k => { if (rows[k]) { rows[k].focus({ preventScroll: true }); rows[k].scrollIntoView({ block: 'nearest' }); } };
  const k = e.key;
  if (k === 'ArrowDown') { e.preventDefault(); go(cur < 0 ? 0 : Math.min(rows.length - 1, cur + 1)); }
  else if (k === 'ArrowUp') { e.preventDefault(); go(cur < 0 ? rows.length - 1 : Math.max(0, cur - 1)); }
  else if (k === 'Home') { e.preventDefault(); go(0); }
  else if (k === 'End') { e.preventDefault(); go(rows.length - 1); }
  else if ((k === 'Enter' || k === ' ') && cur >= 0 && rows[cur].id !== 'dsp-int') {
    e.preventDefault();
    pick(rows[cur]);
  }
  else if ((k === 'ArrowRight' || k === 'ArrowLeft') && cur >= 0 && isSeg(rows[cur])) { e.preventDefault(); go(Math.max(0, Math.min(rows.length - 1, cur + (k === 'ArrowRight' ? 1 : -1)))); }
  else if (k === 'Escape') { e.preventDefault(); e.stopPropagation(); dspClose(true); }
  else if (k === 'Tab') dspClose(true);
}

/* Un toucher ou un clic hors du panneau et du bouton le ferme, sans agir ailleurs (le clic qui suit est avalé) */
function dspOutside(e) {
  if (!DSP.open) return;
  const t = e.target;
  if (DSP.panel.contains(t) || $('btn-display').contains(t)) return;
  const other = t && t.closest ? (t.closest(MENU_TRIG) || uiDirectBtn(t)) : null;
  dspClose(false);
  if (other) return;
  tbmSwallowNext();
}

/* Une ligne bascule ; le panneau reste ouvert */
function dspSetRoutes(v) {
  if (ROUTES_SHOW.indexOf(v) === -1 || DISP.routes === v) return;
  DISP.routes = v;
  saveDisplay();
  drawRoute();
  thrSync();       /* des routes masquées : ni halo, ni ligne de navigation */
  dspSync();
}

/* Le dessin des symboles : la carte et, si elle est ouverte, la grille de la fiche se refont ; le panneau reste ouvert */
function dspSetSymSet(v) {
  if ((v !== 'nato' && v !== 'sil') || DISP.symSet === v) return;
  DISP.symSet = v;
  saveDisplay();
  drawLayers();
  if (drOn()) drRenderSheet(true);
  dspSync();
}

function dspToggle(k) {
  if (k === 'refs' || k === 'draw' || k === 'sym' || k === 'cf') {
    DISP[k] = !DISP[k];
    saveDisplay();
    if (k === 'refs') drawRefs();
    else drawLayers();
  } else if (k === 'relief') {
    if (!reliefTheatre(S.theatre)) return;
    DISP.relief = !DISP.relief;
    saveDisplay();
    syncRelief();
  } else if (k === 'threats') {
    DISP.threats = !DISP.threats;
    saveDisplay();
    thrSync();
  } else if (k === 'profile') {
    if (!reliefTheatre(S.theatre)) return;
    DISP.profile = !DISP.profile;
    saveDisplay();
    profSync();
  } else if (k === 'grid') {
    S.ui.grid = !S.ui.grid;
    persistState();
    scheduleGrid();
  } else if (k === 'places') {
    S.ui.places = !S.ui.places;
    persistState();
    syncPlaces();
  } else if (k === 'towns') {
    if (!townsOf(S.theatre) || townsOnChart()) return;
    S.ui.towns = !S.ui.towns;
    persistState();
    syncTowns();
  } else if (k === 'airfields') {
    if (!airfieldsOf(S.theatre)) return;
    S.ui.airfields = !S.ui.airfields;
    persistState();
    syncAirfields();
  } else return;
  dspSync();
}

/* Le mode qui édite rend ce qu'il édite : Point la route, Réf. les points de référence, Dessin les dessins et les symboles ; rend la liste des lignes rendues */
function dspReveal(mode) {
  const need = mode === 'wp' ? ['route'] : mode === 'ref' ? ['refs'] : mode === 'draw' ? ['draw', 'sym'] : [];
  const shown = need.filter(k => k === 'route' ? DISP.routes === 'none' : !DISP[k]);
  if (!shown.length) return shown;
  shown.forEach(k => { if (k === 'route') DISP.routes = 'all'; else DISP[k] = true; });
  saveDisplay();
  thrSync();
  dspSync();
  return shown;
}

function dspBind() {
  $('btn-display').addEventListener('click', () => { if (DSP.open) dspClose(false); else dspOpen(); });
  $('btn-display').addEventListener('keydown', e => {
    if (e.key === 'ArrowDown' && !DSP.open) { e.preventDefault(); dspOpen(); }
  });
  document.addEventListener('pointerdown', dspOutside, true);
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && DSP.open) { e.preventDefault(); dspClose(true); } });
  window.addEventListener('resize', () => dspClose(false));
  window.addEventListener('blur', () => dspClose(false));
  window.addEventListener('scroll', e => {
    if (!DSP.open || (e.target && e.target.nodeType && DSP.panel.contains(e.target))) return;
    const r = $('btn-display').getBoundingClientRect();
    if (Math.abs(r.left - DSP.x0) > 0.5 || Math.abs(r.top - DSP.y0) > 0.5) dspClose(false);
  }, true);
}

/* ============= LES MENUS « OUVRIR » ET « … » (lot mp-ui-disposition) =============
   Même composant et même aspect que « Sauvegarder » et « Affichage » (tbm-panel dsp-panel, dsp-opt) : une ligne par geste, son indice à droite ;
   un trait sépare ; un geste qui détruit est en --mp-warn. Un seul menu ouvert à la fois, avec les listes et les autres menus de la barre. */
const MENU_TRIG = '.tbm-trigger, #btn-display, #btn-export-menu, #rs-more';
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
  p.style.minWidth = Math.max(240, r.width) + 'px';
  p.style.top = top + 'px';
  p.style.maxHeight = Math.max(60, Math.min(0.8 * vh, 600, vh - top - 8)) + 'px';
  const w = p.getBoundingClientRect().width;
  let left = r.left;
  if (left + w > vw - 8) left = vw - 8 - w;
  if (left < 8) left = 8;
  p.style.left = left + 'px';
}

/* items : { k, label, hint?, danger?, disabled?, title? } ou { sep: true } ; choose(k) quand une ligne est choisie (le menu est déjà fermé) */
function mnOpen(btn, id, label, items, choose) {
  if (MN.cur) mnClose(false);
  if (TBM.cur) tbmClose(false);
  dspClose(false);
  const ul = document.createElement('div');
  ul.className = 'tbm-panel dsp-panel mn-panel';
  ul.id = id;
  ul.setAttribute('role', 'menu');
  ul.setAttribute('aria-label', label);
  ul.tabIndex = -1;
  items.forEach(it => {
    if (it.sep) {
      const sp = document.createElement('div');
      sp.className = 'mn-sep';
      sp.setAttribute('role', 'separator');
      ul.appendChild(sp);
      return;
    }
    const row = document.createElement('div');
    row.className = 'tbm-opt dsp-opt mn-opt' + (it.danger ? ' mn-danger' : '');
    row.setAttribute('role', 'menuitem');
    row.tabIndex = -1;
    row.setAttribute('data-k', it.k);
    if (it.disabled) row.setAttribute('aria-disabled', 'true');
    if (it.title) row.title = it.title;
    const txt = document.createElement('span');
    txt.className = 'tbm-txt';
    txt.textContent = it.label;
    row.appendChild(txt);
    if (it.hint) {
      const h = document.createElement('span');
      h.className = 'ui-note mn-hint';
      h.textContent = it.hint;
      row.appendChild(h);
    }
    ul.appendChild(row);
  });
  document.body.appendChild(ul);
  const m = { btn: btn, panel: ul, x0: 0, y0: 0, choose: choose };
  MN.cur = m;
  ul.addEventListener('click', e => {
    const row = e.target.closest ? e.target.closest('.mn-opt') : null;
    if (!row || row.getAttribute('aria-disabled') === 'true') return;
    const k = row.getAttribute('data-k');
    mnClose(false);
    btn.focus({ preventScroll: true });      /* la fenêtre ou la question qui s'ouvre rend le focus au bouton du menu */
    choose(k);
  });
  ul.addEventListener('keydown', mnKey);
  btn.classList.add('dsp-open');
  btn.setAttribute('aria-expanded', 'true');
  btn.setAttribute('aria-controls', id);
  mnPlace(m);
  ul.focus({ preventScroll: true });
}

function mnKey(e) {
  const m = MN.cur;
  if (!m) return;
  const rows = Array.prototype.slice.call(m.panel.querySelectorAll('.mn-opt:not([aria-disabled="true"])'));
  const cur = rows.indexOf(document.activeElement);
  const go = k => { if (rows[k]) rows[k].focus({ preventScroll: true }); };
  const k = e.key;
  if (k === 'ArrowDown') { e.preventDefault(); go(cur < 0 ? 0 : Math.min(rows.length - 1, cur + 1)); }
  else if (k === 'ArrowUp') { e.preventDefault(); go(cur < 0 ? rows.length - 1 : Math.max(0, cur - 1)); }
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
}

/* Les imports (lot mp-lde-fichiers) : « Ouvrir… » de la barre ne fait plus que le travail entier ; une route ou des calques d'un fichier (le sélecteur : le contenu décide),
   des routes du briefing, de HQ ou d'un paquet (la fenêtre d'import commune) se prennent dans la section qui s'en sert */
/* le bouton d'import qui a ouvert le sélecteur (ou « Ouvrir… » du profil Mission Map) : les fenêtres qui suivent lui rendent le focus */
let impOpenerBtn = null;
/* what : 'route' (« Importer une route… »), 'layers' (« Importer des calques… ») ou rien (« Ouvrir » du profil Mission Map) ; il ne vaut que pour le fichier que ce clic fait choisir. Sans what, rien ne change : une sauvegarde du travail s'ouvre tout entière */
let impPickWhat = '';
function impPickFile(btn, what) { impOpenerBtn = btn && btn.nodeType === 1 ? btn : $('btn-open'); impPickWhat = what === 'route' || what === 'layers' ? what : ''; const f = $('file-open'); f.value = ''; f.click(); }
function impOpener() { const o = impOpenerBtn ? uiImpReturn(impOpenerBtn) : null; return o && o.isConnected ? o : $('btn-open'); }
function rpProfileMM() { return document.body.hasAttribute('data-profile'); }       /* une page de profil (Mission Map, Mission Generator) : sans shell */
function rpSymChoice() { return document.body.getAttribute('data-profile') !== 'mission-map'; }       /* Mission Map ne dessine que les symboles OTAN */

/* « … » de la ligne de sélection : Dupliquer, un trait, Supprimer */
function moreMenuToggle(btn) {
  if (MN.cur && MN.cur.btn === btn) { mnClose(false); return; }
  const full = RSET.routes.length >= MAX_ROUTES;
  mnOpen(btn, 'mr-panel', t('rs.more'), [
    { k: 'dup', label: t('rs.dup'), disabled: full, title: full ? t('rs.max') : '' },
    { sep: true },
    { k: 'del', label: t('rs.del'), danger: true }
  ], k => { if (k === 'dup') duplicateRoute(); else if (k === 'del') deleteRoute(); });
}

/* « Exporter ▾ » (lot mp-ui-disposition-b) : l'image pour le briefing (le geste de l'ancien « → Vers le briefing »), les bandes de carte (lot bande-carte, deux points au moins),
   le fichier du Route Tool (celui de l'ancien « Exporter vers le Route Tool », même état désactivé et même infobulle) */
function exportRtState() {
  const hasRt = hasRouteTool(S.theatre);
  return { disabled: !S.points.length || !hasRt, title: hasRt ? '' : t('tb.rt.off') };
}
function exportMenuToggle(btn) {
  if (MN.cur && MN.cur.btn === btn) { mnClose(false); return; }
  const rt = exportRtState();
  const two = S.points.length >= 2;
  mnOpen(btn, 'ex-panel', t('tb.export'), [
    { k: 'bg', label: t('ex.bg'), hint: t('ex.bg.h') },
    { k: 'band', label: t('ex.band'), hint: t('ex.band.h'), disabled: !two, title: two ? '' : t('ex.band.off') },
    { k: 'rt', label: t('ex.rt'), hint: t('ex.rt.h'), disabled: rt.disabled, title: rt.title }
  ], k => { if (k === 'bg') expOpen(); else if (k === 'band') bndOpen(btn); else openExportRouteTool(); });
}

/* ============= LES UNITÉS (lot mp-rp-unites-menu, puis mp-ui-disposition) =============
   « Distance » et « Altitude » sont deux rangées segmentées du menu Affichage (mêmes valeurs, même clé mp_units_v1, mêmes effets qu'avant). */
const UN_SEGS = [
  { g: 'distance', l: 'un.g.dist', opts: [['km', 'u.km'], ['nm', 'u.nm']] },
  { g: 'altitude', l: 'un.g.alt', opts: [['m', 'u.m'], ['ft', 'u.ft']] }
];

/* Une rangée choisit l'unité de son groupe, avec les effets des anciens boutons de la barre ; le panneau reste ouvert */
function unChoose(k) {
  if (k === 'km' || k === 'nm') {
    S.units.distance = k;
    mpUnitsWrite();
    persistState(); renderPts(); renderNav(); drawRoute(); syncControls();
  } else if (k === 'm' || k === 'ft') {
    S.units.altitude = k;
    mpUnitsWrite();
    persistState(); renderPts(); renderRefs(); renderNav(); drawDecor(); syncControls(); coAltSync();
  }
}

/* Le fond : même effet que l'ancien sélecteur de la barre ; choisir à nouveau le fond retente */
function dspSetBase(id) {
  if (LAYER_IDS.indexOf(id) === -1) return;
  if (S.ui.layer === id) return;                 /* le fond déjà actif : rien à faire */
  S.ui.layer = id;
  persistState();
  setBase();
}

/* ============= LE FICHIER DE TRAVAIL DE LA SUITE =============
   Le shell écrit le travail (Sauvegarder), l'ouvre (Ouvrir un travail…) et le restaure ; le module ne fait que le lui demander.
   Il ne diffère aucune écriture : persistState écrit route_set_v1, route_state_v1 et mp_nav_v1 tout de suite, la fin d'un glisser écrit route_layers_v1 (drCommit) : pas de MP_FLUSH. */
const WORK_FORMAT = 'dcs-mission-plan-work-v1';
function workSave() { try { parent.MP_WORK_SAVE(); } catch (e) { console.warn('[RP] sauvegarde du travail indisponible', e); } }
function workOpen() { try { parent.MP_WORK_OPEN(); } catch (e) { console.warn('[RP] ouverture du travail indisponible', e); } }
function workHand(text, name) { try { parent.MP_WORK_OPEN_TEXT(text, name); } catch (e) { console.warn('[RP] ouverture du travail indisponible', e); } }

/* ============= VERS LE BRIEFING : LA VUE DE LA CARTE, CADRÉE (lot rp-v1.12.0) ============= */
/* Le mode cadre pose un cadre 3:2 (ou 2:3) sur la carte ; « Exporter » compose une image JPEG : la zone du cadre rendue par html2canvas
   (les tracés passent en canevas le temps du rendu, html2canvas rend faux les tracés SVG de Leaflet), puis le cartouche (nom, théâtre,
   échelle, nord, attribution) sur un canevas neuf. L'image part au Briefing Generator par le shell (MP_SEND_MAP), ou se télécharge. */
const EXP_LONG = 1600;          /* le grand côté de la carte dans l'image, en px */
const EXP_BAND = 64;            /* la hauteur du bandeau sous la carte */
const EXP_SCALE_STEPS = [0.5, 1, 2, 2.5, 5, 10, 15, 20, 25, 50, 100];
const EXP_SKIP_PANES = ['drawedit', 'ring'];
const EXP = { on: false, busy: false, orient: 'landscape', prevTap: 'wp', rect: null, ro: null };

function expRatioText() { return EXP.orient === 'portrait' ? '2:3' : '3:2'; }

function expSyncTexts() {
  const l = $('ef-label');
  if (l) l.textContent = t('frame.label', { r: expRatioText() });
  document.querySelectorAll('#export-bar [data-exo]').forEach(b => {
    const on = b.dataset.exo === EXP.orient;
    b.classList.toggle('on', on);
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
  });
  const bar = $('export-bar');
  if (bar) bar.setAttribute('aria-label', t('frame.hint'));
}

/* Le cadre : au plus grand qui tient dans 92 % de la largeur et 86 % de la hauteur de la carte, centré */
function expLayout() {
  if (!EXP.on) return;
  const wrap = $('map'), fr = $('export-frame');
  const W = wrap.clientWidth, H = wrap.clientHeight;
  if (!W || !H) { EXP.rect = null; return; }
  const r = EXP.orient === 'portrait' ? 2 / 3 : 3 / 2;
  let fw, fh, x, y;
  if (document.body.classList.contains('rp-mapfull-exp')) {
    /* la carte en grand (sous 1 024 px) : la barre d'export est en bas de la carte, sur toute la largeur, au-dessus de la mention Leaflet ; le cadre se calcule dans la place au-dessus d'elle, jamais dessous */
    const bar = $('export-bar'), host = $('export-layer').getBoundingClientRect(), at = creditsRect();
    bar.style.setProperty('--exp-bot', Math.max(0, at.width ? Math.round(host.bottom - at.top) : 0) + 'px');
    const room = Math.max(0, Math.floor(bar.getBoundingClientRect().top - host.top) - 6);
    fw = Math.floor(Math.min(W * 0.92, room * 0.92 * r));
    fh = Math.floor(fw / r);
    x = Math.round((W - fw) / 2); y = Math.max(0, Math.round((room - fh) / 2));
  } else {
    $('export-bar').style.removeProperty('--exp-bot');
    fw = Math.floor(Math.min(W * 0.92, H * 0.86 * r));
    fh = Math.floor(fw / r);
    x = Math.round((W - fw) / 2); y = Math.round((H - fh) / 2);
  }
  fr.style.left = x + 'px'; fr.style.top = y + 'px'; fr.style.width = fw + 'px'; fr.style.height = fh + 'px';
  EXP.rect = { x: x, y: y, w: fw, h: fh };
}

function expOpen() {
  if (EXP.on) return;
  if (rpPhone()) rpSetTab('map');       /* le cadre se pose sur la carte */
  EXP.on = true;
  EXP.prevTap = tapMode;
  reliefMouseHide(); reliefTouchHide();       /* le cartouche d'altitude et l'anneau n'entrent jamais dans l'image */
  map.closePopup();
  setTapMode('read', true);
  $('export-layer').hidden = false;
  if (!EXP.ro && window.ResizeObserver) { EXP.ro = new ResizeObserver(() => expLayout()); EXP.ro.observe($('export-bar')); EXP.ro.observe(map.attributionControl.getContainer()); }       /* la barre ou la mention change de hauteur (langue, fond) : le cadre se recalcule */
  spFull('exp', true);       /* la carte en grand (sous 1 024 px) : le panneau, la poignée, la barre d'onglets et la barre des modes se cachent jusqu'à la fermeture */
  expSyncTexts();
  expLayout();
  thrBoxRender();
}

function expClose() {
  if (!EXP.on) return;
  EXP.on = false;
  EXP.busy = false;
  $('export-layer').hidden = true;
  $('export-layer').classList.remove('busy');
  $('exp-go').disabled = false;
  $('export-bar').style.removeProperty('--exp-bot');
  spFull('exp', false);
  setTapMode(EXP.prevTap, true);
  thrBoxRender();
}

function expSetOrient(o) {
  if (!EXP.on || EXP.busy) return;
  EXP.orient = o === 'portrait' ? 'portrait' : 'landscape';
  expSyncTexts();
  expLayout();
}

/* Les groupes qui possèdent des tracés : après le rendu, un tracé que son groupe a détruit entre-temps ne revient pas */
function expOwners() { return [routeGroup, decorGroup, cfGroup, refGroup, twLayer, othersGroup, nlLeads, THR.circ, THR.halo].filter(g => !!g); }

/* Chaque tracé de la carte (hors panes d'édition et de recherche) passe au rendu canevas, un rendu par pane, par retrait puis ajout ;
   l'ordre de création est gardé, donc l'ordre de superposition aussi */
function expCanvasPaths() {
  const owners = expOwners();
  const list = [];
  map.eachLayer(l => { if (l instanceof L.Path && EXP_SKIP_PANES.indexOf(l.options.pane) === -1) list.push(l); });
  list.sort((a, b) => L.stamp(a) - L.stamp(b));
  const sw = { list: [], renderers: {} };
  list.forEach(l => {
    sw.list.push({ layer: l, had: Object.prototype.hasOwnProperty.call(l.options, 'renderer'), prev: l.options.renderer, owner: owners.find(g => g.hasLayer(l)) || null });
  });
  sw.list.forEach(s => { map.removeLayer(s.layer); });
  sw.list.forEach(s => {
    const pane = s.layer.options.pane || 'overlayPane';
    if (!sw.renderers[pane]) sw.renderers[pane] = new L.Canvas({ pane: pane, padding: 0.1 });
    s.layer.options.renderer = sw.renderers[pane];
  });
  sw.list.forEach(s => { map.addLayer(s.layer); });
  return sw;
}

/* Le retour au rendu SVG d'avant, réussi ou non ; les repères des objets des calques (data-cf-*) sont reposés sur les nouveaux éléments */
function expRestorePaths(sw) {
  sw.list.forEach(s => { try { map.removeLayer(s.layer); } catch (e) { /* ignore */ } });
  sw.list.forEach(s => { if (s.had) s.layer.options.renderer = s.prev; else delete s.layer.options.renderer; });
  sw.list.forEach(s => {
    if (s.owner && !s.owner.hasLayer(s.layer)) return;
    try { map.addLayer(s.layer); } catch (e) { return; }
    const o = s.layer.options;
    if (o.cfId != null && !o.cfHit) cfTagEl(s.layer, { id: o.cfId, type: o.cfType, name: o.cfName });
  });
  Object.keys(sw.renderers).forEach(k => { try { map.removeLayer(sw.renderers[k]); } catch (e) { /* ignore */ } });
}

/* Un canevas Leaflet ne se dessine qu'à l'image suivante : on laisse passer deux images (au plus 400 ms) */
function expSettle() {
  return new Promise(res => {
    let done = false;
    const end = () => { if (!done) { done = true; res(); } };
    setTimeout(end, 400);
    requestAnimationFrame(() => requestAnimationFrame(end));
  });
}

/* Une tuile visible du fond actif, d'une autre origine que la page : html2canvas ne peut pas la lire */
function expForeignTiles(rect) {
  if (displayLayer() === 'grid') return false;
  const here = window.origin || location.origin;
  const mr = map.getContainer().getBoundingClientRect();
  const fx = mr.left + rect.x, fy = mr.top + rect.y;
  const tiles = map.getPane('tilePane').querySelectorAll('img.leaflet-tile');
  for (let i = 0; i < tiles.length; i++) {
    const im = tiles[i];
    const r = im.getBoundingClientRect();
    if (r.right <= fx || r.left >= fx + rect.w || r.bottom <= fy || r.top >= fy + rect.h) continue;
    let u;
    try { u = new URL(im.currentSrc || im.src, document.baseURI); } catch (e) { continue; }
    if (u.protocol === 'data:' || u.protocol === 'blob:') continue;
    if (u.origin !== here) return true;
  }
  return false;
}

/* Le texte que montre le contrôle d'attribution de Leaflet, sans balises ni « Leaflet » */
function expAttribution() {
  const c = map.attributionControl && map.attributionControl.getContainer();
  if (!c) return '';
  const cl = c.cloneNode(true);
  cl.querySelectorAll('a[title="Leaflet"], [aria-hidden="true"]').forEach(n => n.remove());
  return cl.textContent.replace(/\s+/g, ' ').trim();
}

/* La plus grande longueur de la suite 0,5 · 1 · 2 · 2,5 · 5 · 10 · 15 · 20 · 25 · 50 · 100 qui tient dans maxU unités (la suite se prolonge par décades hors de cet intervalle) */
function expScaleLength(maxU) {
  let best = 0;
  for (let k = -4; k <= 5; k++) {
    EXP_SCALE_STEPS.forEach(s => { const v = s * Math.pow(10, k); if (v <= maxU * 1.0000001 && v > best) best = v; });
  }
  return best;
}
function expNum(v) { return decimal(String(parseFloat(v.toPrecision(6)))); }

function expPrepFonts() {
  if (!document.fonts || !document.fonts.load) return Promise.resolve();
  return Promise.all([
    document.fonts.load("700 30px 'Oswald'"), document.fonts.load("500 20px 'Oswald'"),
    document.fonts.load("400 15px 'Roboto Mono'"), document.fonts.load("700 24px 'Stardos Stencil'")
  ]).catch(() => {});
}

/* html2canvas : la zone du cadre, à l'échelle qui donne 1 600 px au grand côté */
function expShoot(rect) {
  const scale = EXP_LONG / Math.max(rect.w, rect.h);
  const gl = paperGl();
  if (gl) return paperShoot(gl, scale, () => expShot(rect, scale));       /* le fond papier : rendu à l'échelle de l'image le temps de la prise */
  return expShot(rect, scale);
}
function expShot(rect, scale) {
  return html2canvas(map.getContainer(), {
    x: rect.x, y: rect.y, width: rect.w, height: rect.h, scale: scale,
    useCORS: true, allowTaint: false, backgroundColor: '#e6dcc2', logging: false,
    ignoreElements: el => {
      if (!el || el.nodeType !== 1) return false;
      const c = el.classList;
      return c.contains('leaflet-control-container') || c.contains('leaflet-drawedit-pane') || c.contains('leaflet-ring-pane') ||
        c.contains('leaflet-popup-pane') || c.contains('ins-icon') || c.contains('sr-panel') ||
        el.id === 'export-layer' || el.id === 'export-frame' || el.id === 'export-bar' || el.id === 'rp-alt' || el.id === 'rp-alt-x' || el.id === 'rp-thr';
    }
  });
}

/* Le cartouche, sur un canevas neuf (html2canvas laisse son échelle et son décalage sur le contexte du sien) : tailles fixes, en px de l'image */
function expCompose(shot, rect) {
  const portrait = EXP.orient === 'portrait';
  const W = portrait ? Math.round(EXP_LONG * 2 / 3) : EXP_LONG;
  const H = portrait ? EXP_LONG : Math.round(EXP_LONG * 2 / 3);
  const cv = document.createElement('canvas');
  cv.width = W; cv.height = H + EXP_BAND;
  const g = cv.getContext('2d');
  g.imageSmoothingEnabled = true; g.imageSmoothingQuality = 'high';
  g.fillStyle = '#11120c'; g.fillRect(0, 0, W, H + EXP_BAND);
  g.drawImage(shot, 0, 0, shot.width, shot.height, 0, 0, W, H);
  const scale = W / rect.w;                     /* px de l'image par px CSS */

  /* l'échelle : mesurée au centre du cadre */
  const cx = rect.x + rect.w / 2, cy = rect.y + rect.h / 2;
  const mPerCss = map.distance(map.containerPointToLatLng([cx - 50, cy]), map.containerPointToLatLng([cx + 50, cy])) / 100;
  const mPerPx = mPerCss / scale;
  const nm = S.units.distance === 'nm';
  const unitM = nm ? NM_M : 1000;
  const unitTxt = t(nm ? 'u.nm' : 'u.km');
  const len = mPerPx > 0 ? expScaleLength(W * 0.22 * mPerPx / unitM) : 0;
  const barW = len > 0 ? Math.round(len * unitM / mPerPx) : 0;
  const barR = W - 40, barL = barR - barW;

  /* le bandeau */
  const top = H;
  g.fillStyle = '#11120c'; g.fillRect(0, top, W, EXP_BAND);
  g.fillStyle = '#f2c14e'; g.fillRect(0, top, W, 3);
  g.textBaseline = 'alphabetic';
  const nameRaw = String(S.name || '').trim();
  let name = (nameRaw ? nameRaw.toUpperCase() : t('cart.unnamed'));
  const th = '·  ' + t('th.' + S.theatre).toUpperCase();
  const room = (barW ? barL - 24 : W - 24) - 24;
  g.font = "700 30px 'Oswald', 'Arial Narrow', sans-serif";
  const fitName = () => {
    g.font = "700 30px 'Oswald', 'Arial Narrow', sans-serif";
    const w1 = g.measureText(name).width;
    g.font = "500 20px 'Oswald', 'Arial Narrow', sans-serif";
    return w1 + 14 + g.measureText(th).width;
  };
  while (name.length > 3 && fitName() > room) name = name.replace(/…$/, '').slice(0, -1).replace(/\s+$/, '') + '…';
  g.font = "700 30px 'Oswald', 'Arial Narrow', sans-serif";
  g.fillStyle = '#f4f1e4';
  g.fillText(name, 24, top + 41);
  const nameW = g.measureText(name).width;
  g.font = "500 20px 'Oswald', 'Arial Narrow', sans-serif";
  g.fillStyle = '#c9c3a3';
  g.fillText(th, 24 + nameW + 14, top + 41);

  if (barW) {
    const by = top + 26, seg = barW / 4;
    for (let i = 0; i < 4; i++) { g.fillStyle = i % 2 ? '#f4f1e4' : '#11120c'; g.fillRect(barL + i * seg, by, seg, 9); }
    g.strokeStyle = '#f4f1e4'; g.lineWidth = 1.5; g.strokeRect(barL + 0.75, by + 0.75, barW - 1.5, 9 - 1.5);
    g.font = "400 15px 'Roboto Mono', 'Courier New', monospace"; g.fillStyle = '#f4f1e4';
    g.textAlign = 'left'; g.fillText('0', barL, top + 54);
    g.textAlign = 'center'; g.fillText(expNum(len / 2), barL + barW / 2, top + 54);
    g.textAlign = 'right'; g.fillText(expNum(len) + ' ' + unitTxt, barR, top + 54);
    g.textAlign = 'left';
  }

  /* la flèche du nord : en haut à droite de la carte */
  const nx = W - 64, ny = 64;
  g.beginPath(); g.arc(nx, ny, 40, 0, Math.PI * 2);
  g.fillStyle = 'rgba(17,18,12,.78)'; g.fill();
  g.lineWidth = 2; g.strokeStyle = '#f2c14e'; g.stroke();
  g.beginPath(); g.moveTo(nx, ny - 31); g.lineTo(nx - 11, ny + 1); g.lineTo(nx, ny - 6); g.closePath();
  g.fillStyle = '#f2c14e'; g.fill();
  g.beginPath(); g.moveTo(nx, ny - 31); g.lineTo(nx, ny - 6); g.lineTo(nx + 11, ny + 1); g.closePath();
  g.fillStyle = '#8a7a3c'; g.fill();
  g.font = "700 24px 'Stardos Stencil', 'Oswald', sans-serif"; g.fillStyle = '#f4f1e4';
  g.textAlign = 'center'; g.fillText('N', nx, ny + 28);
  g.textAlign = 'left';

  /* l'attribution : juste au-dessus du bandeau, alignée à droite ; trop longue pour une ligne, elle passe sur deux, coupée à un séparateur
     (« · », « , » ou « ; »), et la boîte grandit d'une ligne ; la seconde ne finit par « … » que si deux lignes ne suffisent pas */
  const at = expAttribution();
  if (at) {
    g.font = "400 12px 'Roboto Mono', 'Courier New', monospace";
    const fits = s => g.measureText(s).width + 18 <= W;
    const cut = s => { while (s.length > 4 && !fits(s)) s = s.replace(/…$/, '').slice(0, -1).replace(/\s+$/, '') + '…'; return s; };
    const txt = t('cart.attr') + ' ' + at;
    let lines = [txt];
    if (!fits(txt)) {
      lines = null;
      for (let i = txt.length - 1; i > 0 && !lines; i--) {
        if ('·,;'.indexOf(txt.charAt(i)) === -1) continue;
        const a = txt.slice(0, i + (txt.charAt(i) === '·' ? 0 : 1)).replace(/\s+$/, ''), b = txt.slice(i + (txt.charAt(i) === '·' ? 0 : 1)).replace(/^\s+/, '');
        if (a && b && fits(a)) lines = [a, cut(b)];
      }
      if (!lines) lines = [cut(txt)];
    }
    const LH = 16, bh = 22 + LH * (lines.length - 1);
    const bw = Math.ceil(Math.max.apply(null, lines.map(l => g.measureText(l).width))) + 18;
    g.fillStyle = 'rgba(244,241,228,.82)'; g.fillRect(W - bw, H - bh, bw, bh);
    g.fillStyle = '#11120c'; g.textBaseline = 'middle';
    lines.forEach((l, k) => g.fillText(l, W - bw + 9, H - 11 - LH * (lines.length - 1 - k) + 0.5));
    g.textBaseline = 'alphabetic';
  }
  return { canvas: cv, width: W, height: H + EXP_BAND };
}

/* Le shell qui prend l'image (window.parent.MP_SEND_MAP), ou nul */
function expShellSend() {
  let send = null;
  try { if (window.parent && typeof window.parent.MP_SEND_MAP === 'function') send = window.parent.MP_SEND_MAP; } catch (e) { send = null; }
  return send;
}

/* L'envoi : par le shell, qui prend l'image (l'outil seul n'exporte pas la carte) */
function expDeliver(dataUrl, W, H, partial) {
  const send = expShellSend();
  const name = S.name, theatre = S.theatre;
  expClose();
  if (!send) { showToast(t('toast.mapFail'), { type: 'err' }); return; }
  send.call(window.parent, { dataUrl: dataUrl, name: name, theatre: theatre, width: W, height: H });
  let msg = t('toast.mapSent');
  if (partial) msg += ' ' + t('toast.mapPartial');
  showToast(msg, { type: 'ok', ms: partial ? 4500 : 2200 });
}

/* « Exporter » du cadre : le rendu part tout de suite, vers le shell */
async function expGo() {
  if (!EXP.on || EXP.busy || !expShellSend()) return;
  const red = redNames(timing());
  if (red.length && !(await askConfirm({ title: t('exp.red.q', { p: red.join(', ') }), verb: t('exp.red.go') }))) return;       /* une heure verrouillée qui n'est pas tenue : on demande avant d'exporter */
  if (!EXP.on || EXP.busy) return;
  expRun();
}

async function expRun() {
  if (!EXP.on || EXP.busy) return;
  expLayout();
  const rect = EXP.rect;
  if (!rect) { showToast(t('toast.mapFail'), { type: 'err' }); return; }
  EXP.busy = true;
  $('export-layer').classList.add('busy');
  $('exp-go').disabled = true;
  let sw = null, out = null, partial = false;
  try {
    if (typeof html2canvas !== 'function') throw new Error('html2canvas absent');
    TMX.plain = true; updateTimes(); drawDecorNow(); drawTurns();       /* l'image porte l'heure seule : ni cadenas, ni couleur, ni ⚠, ni orange (contour, étiquette, pastille) */
    map.closePopup();
    partial = expForeignTiles(rect);
    await expPrepFonts();
    sw = expCanvasPaths();
    await expSettle();
    const shot = await expShoot(rect);
    const cp = expCompose(shot, rect);
    out = { dataUrl: cp.canvas.toDataURL('image/jpeg', 0.82), width: cp.width, height: cp.height };
    if (out.dataUrl.indexOf('data:image/jpeg') !== 0) out = null;
  } catch (e) {
    console.warn('[export carte]', e);
    out = null;
  } finally {
    if (sw) { try { expRestorePaths(sw); } catch (e) { console.warn('[export carte] retour au SVG', e); } }
    TMX.plain = false; drawDecorNow(); updateTimes(); drawTurns();       /* les boîtes d'abord : les noms les évitent */
    EXP.busy = false;
    $('export-layer').classList.remove('busy');
    $('exp-go').disabled = false;
    ownTilesLate();
  }
  if (!out) { showToast(t('toast.mapFail'), { type: 'err' }); return; }
  expDeliver(out.dataUrl, out.width, out.height, partial);
}

function expBind() {
  $('exp-cancel').addEventListener('click', () => { if (!EXP.busy) expClose(); });
  $('exp-go').addEventListener('click', expGo);
  $('export-bar').addEventListener('click', e => {
    const b = e.target.closest && e.target.closest('[data-exo]');
    if (b) expSetOrient(b.dataset.exo);
  });
  document.addEventListener('keydown', ev => { if (ev.key === 'Escape' && EXP.on && !EXP.busy && !SR.open && !ev.defaultPrevented && !RT_MODALS.some(rtVisible) && !uiModalsOpen().length) { ev.preventDefault(); expClose(); } });
}

/* ============= LES BANDES DE CARTE (lot bande-carte) =============
   « Exporter ▾ › Bandes de carte… » : chaque branche cochée devient une planche A4 portrait de 1 414 × 2 000 px (JPEG 0,9, le format du kneeboard),
   ou plusieurs quand elle ne tient pas (n morceaux égaux, « k/n ») : un en-tête (la branche et ses chiffres du tableau Navigation), la bande, cap en
   haut, à l'échelle choisie, et un pied. La bande : la carte agrandie hors de l'écran au rectangle qui contient la bande une fois tournée (plus une
   marge), rendue par html2canvas sans ce que le module redessine (la route, ses repères et ses boîtes, les références, les villes, les aérodromes, les
   lieux, les marqueurs des calques), tournée pour que la branche monte au milieu ; puis, droits par-dessus : les marqueurs des calques, les villes et
   les aérodromes, la route, ses virages, ses minutes, les références, les points, le nord de la grille et l'échelle. Le temps du rendu, la grille et
   les tracés en canevas se dessinent à devicePixelRatio 1 ; la carte revient ensuite exactement à son état d'avant (vue, zoom, taille, couches, tracés
   en SVG, dpr). Une tuile d'un hôte qui refuse la lecture (CORS, vérifié hôte par hôte avant le rendu) est écartée : la planche est partielle et le
   message le dit. Les planches partent au kneeboard du groupe choisi du Flight Configurator (par le shell), ou se téléchargent en .zip. */
const BND_W = 1414, BND_H = 2000, BND_HEAD = 170, BND_FOOT = 46, BND_MM_W = 210, BND_Q = 0.9;
const BND_SCALES = [50000, 100000, 250000];
const BND_END_M = 1500;          /* la marge, en mètres, avant le premier point et après le dernier d'un morceau */
const BND_FACTOR = 1.25;         /* le zoom du rendu : le plus petit zoom entier dont le facteur (px de planche par px de carte) ne dépasse pas 1,25 */
const BND_PAD = 32;              /* la marge, en px de carte, de chaque côté du rectangle tourné */
const BND_MAX_PX = 4000;         /* le plus grand côté admis de la carte agrandie */
const BND_BAR_PX = 150;          /* la barre d'échelle : la plus grande longueur ronde qui tient dans 150 px de planche */
const BND_WAIT_MS = 15000;       /* l'attente la plus longue des tuiles d'une bande */
const BND_PROBE_MS = 8000;       /* la lecture d'essai d'une tuile (CORS) */
const BND_BG = '#e6dcc2';        /* sous la carte : le fond de l'export en image */
const BND_INK = '#1f1c16', BND_PAPER = '#f0e8d6', BND_LIGHT = '#f4f1e4', BND_DARK = '#11120c', BND_GOLD = '#f2c14e';
/* ce que le rendu n'emporte pas : les volets que le module redessine ou qui ne vont pas sur une planche, les marqueurs des calques, les commandes */
const BND_SKIP_PANES = ['towns', 'airfields', 'refs', 'places', 'legticks', 'legnums', 'legboxes', 'drawedit', 'ring', 'ruler', 'popup'];
const BND_SKIP_CLS = ['leaflet-control-container', 'ins-icon', 'sr-panel', 'ms-ic', 'cf-pt-icon', 'cf-name-icon', 'cf-tx-icon', 'rf-icon'].concat(BND_SKIP_PANES.map(p => 'leaflet-' + p + '-pane'));
const BND = { busy: false, stop: false, den: 100000, checked: [], act: '', prog: null, info: [] };

/* px de planche par mètre au sol, à l'échelle 1:den (l'A4 : 1 414 px pour 210 mm) */
function bndPxPerM(den) { return BND_W / BND_MM_W * 1000 / den; }
/* mètres au sol par px de carte, à la latitude lat et au zoom z (Web Mercator) */
function bndMPerPx(lat, z) { return 40075016.686 * Math.cos(lat * Math.PI / 180) / (256 * Math.pow(2, z)); }
/* Le zoom du rendu : le plus petit zoom entier (3 à 18) dont le facteur ne dépasse pas BND_FACTOR */
function bndZoom(lat, den) {
  for (let z = 3; z <= 18; z++) if (bndMPerPx(lat, z) * bndPxPerM(den) <= BND_FACTOR) return z;
  return 18;
}
/* Le découpage d'une branche de m mètres : une longueur utile par planche (la hauteur de la bande moins 1,5 km à chaque bout) ; plus longue, la branche
   se coupe en n morceaux égaux ; [{ s0, s1, k, n }], en mètres depuis le premier point */
function bndCut(m, den) {
  const room = (BND_H - BND_HEAD - BND_FOOT) / bndPxPerM(den) - 2 * BND_END_M;
  const n = Math.max(1, Math.ceil(m / room)), out = [];
  for (let k = 0; k < n; k++) out.push({ s0: m * k / n, s1: m * (k + 1) / n, k: k + 1, n: n });
  return out;
}
/* La règle ASCII des pages du kneeboard (kbAscii du Flight Configurator) : accents retirés, tout autre caractère qu'une lettre, un chiffre, - ou _ devient _ */
function bndAscii(s) { return String(s).normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^A-Za-z0-9_-]/gu, '_'); }
/* Le nom d'une planche : <route>_<nn>_<de>-<à>[_<k>-<n>].jpg */
function bndFileName(route, i, a, b, k, n) {
  return bndAscii(route) + '_' + String(i).padStart(2, '0') + '_' + bndAscii(a) + '-' + bndAscii(b) + (n > 1 ? '_' + k + '-' + n : '') + '.jpg';
}
/* Le nom de l'archive : bandes_<route>_<AAAAMMJJ-HHMMSS>.zip */
function bndZipName(route, d) {
  const p = x => String(x).padStart(2, '0');
  return 'bandes_' + bndAscii(route) + '_' + d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + '-' + p(d.getHours()) + p(d.getMinutes()) + p(d.getSeconds()) + '.zip';
}
/* « 1:100 000 » (en français), « 1:100,000 » (en anglais) */
function bndScaleText(den) { return '1:' + String(den).replace(/\B(?=(\d{3})+(?!\d))/g, CURRENT_LANG === 'fr' ? ' ' : ','); }
function bndSheets(n) { return t(n === 1 || (n === 0 && CURRENT_LANG === 'fr') ? 'bnd.sheet.1' : 'bnd.sheet.n', { n: n }); }
function bndPtName(i) { const p = S.points[i]; return p && String(p.name).trim() !== '' ? String(p.name).trim() : String(i); }
function bndRouteName() { return String(S.name || '').trim() !== '' ? String(S.name).trim() : t('cart.unnamed'); }
/* Le shell qui porte le kneeboard du Flight Configurator */
function bndShell() { try { return window.parent !== window && typeof window.parent.MP_KB_SEND === 'function' && typeof window.parent.MP_KB_TARGET === 'function'; } catch (e) { return false; } }

/* Les morceaux des branches cochées, dans l'ordre : { i, m, s0, s1, k, n } */
function bndPieces(den) {
  const out = [];
  for (let i = 1; i < S.points.length; i++) {
    if (!BND.checked[i]) continue;
    const m = legCalc(S.points[i - 1], S.points[i]).km * 1000;
    bndCut(m, den).forEach(p => out.push(Object.assign({ i: i, m: m }, p)));
  }
  return out;
}

/* ---------- la fenêtre ---------- */
function bndOpen(opener) {
  if (S.points.length < 2 || BND.busy) return;
  if (rpPhone()) rpSetTab('map');       /* les bandes se rendent sur la carte : elle doit être affichée */
  BND.den = BND_SCALES.indexOf(DISP.bandScale) !== -1 ? DISP.bandScale : 100000;
  BND.checked = S.points.map((p, i) => i > 0);       /* toutes les branches cochées à chaque ouverture */
  BND.stop = false;
  bndRender();
  rtShow('bnd-modal', opener, 'bnd-s-' + BND.den);
}
function bndRender() {
  const tm = timing();
  $('bnd-scales').innerHTML = BND_SCALES.map(d => '<button type="button" class="ui-seg-btn" id="bnd-s-' + d + '" data-den="' + d + '" aria-pressed="false">' + esc(bndScaleText(d)) + '</button>').join('');
  let rows = '';
  for (let i = 1; i < S.points.length; i++) {
    rows += '<label class="rt-row"><input type="checkbox" data-i="' + i + '"' + (BND.checked[i] ? ' checked' : '') + '>' +
      '<span class="rt-nm">' + esc(i + ' · ' + bndPtName(i - 1) + ' → ' + bndPtName(i)) + '</span><span class="rt-n" data-n="' + i + '"></span></label>';
  }
  $('bnd-list').innerHTML = rows;
  bndSync(tm);
}
/* Ce qui suit l'échelle, les cases et le rendu en cours : le nombre de planches de chaque ligne, le total, les boutons */
function bndSync(tm) {
  tm = tm || timing();
  const den = BND.den, busy = BND.busy, shell = bndShell();
  document.querySelectorAll('#bnd-scales [data-den]').forEach(b => { b.setAttribute('aria-pressed', +b.dataset.den === den ? 'true' : 'false'); b.disabled = busy; });
  let n = 0;
  for (let i = 1; i < S.points.length; i++) {
    const k = bndCut(legCalc(S.points[i - 1], S.points[i]).km * 1000, den).length;
    if (BND.checked[i]) n += k;
    const r = document.querySelector('#bnd-list [data-n="' + i + '"]');
    if (r) r.textContent = fmtDist(tm.legs[i] ? tm.legs[i].km : legCalc(S.points[i - 1], S.points[i]).km) + ' · ' + bndSheets(k);
    const c = document.querySelector('#bnd-list input[data-i="' + i + '"]');
    if (c) { c.disabled = busy; c.checked = !!BND.checked[i]; }
  }
  $('bnd-total').textContent = t('bnd.total', { n: bndSheets(n) });
  $('bnd-all').disabled = busy;
  $('bnd-none').disabled = busy;
  const kb = $('bnd-kb'), zip = $('bnd-zip');
  kb.hidden = !shell;
  kb.classList.toggle('primary', shell);
  zip.classList.toggle('primary', !shell);       /* hors du shell, « Télécharger » est l'action principale */
  kb.disabled = busy || n === 0;
  zip.disabled = busy || n === 0;
  kb.textContent = busy && BND.act === 'kb' && BND.prog ? t('bnd.busy', BND.prog) : t('bnd.kb');
  zip.textContent = busy && BND.act === 'zip' && BND.prog ? t('bnd.busy', BND.prog) : t('bnd.zip');
}
/* Pendant le rendu, le bouton de l'action en cours dit où on en est (bndSync le refait, dans la langue choisie) */
function bndProgress(k, n) {
  BND.prog = { k: k, n: n };
  const b = $(BND.act === 'kb' ? 'bnd-kb' : 'bnd-zip');
  if (b) b.textContent = t('bnd.busy', BND.prog);
}
/* Annuler (et la croix, le fond, Échap) : pendant le rendu, la suite s'arrête après la planche en cours ; sinon la fenêtre se ferme */
function bndCancel() {
  if (BND.busy) { BND.stop = true; return; }
  rtHide('bnd-modal');
}
function bndBind() {
  ['bnd-backdrop', 'bnd-close', 'bnd-cancel'].forEach(id => $(id).addEventListener('click', bndCancel));
  $('bnd-scales').addEventListener('click', e => {
    const b = e.target.closest && e.target.closest('[data-den]');
    if (!b || BND.busy) return;
    const d = +b.dataset.den;
    if (BND_SCALES.indexOf(d) === -1) return;
    BND.den = d;
    DISP.bandScale = d;
    saveDisplay();
    bndSync();
  });
  $('bnd-list').addEventListener('change', e => {
    const i = parseInt(e.target.dataset.i, 10);
    if (!(i > 0) || BND.busy) return;
    BND.checked[i] = e.target.checked;
    bndSync();
  });
  $('bnd-all').addEventListener('click', () => { if (BND.busy) return; BND.checked = S.points.map((p, i) => i > 0); bndSync(); });
  $('bnd-none').addEventListener('click', () => { if (BND.busy) return; BND.checked = S.points.map(() => false); bndSync(); });
  $('bnd-kb').addEventListener('click', () => bndRun('kb'));
  $('bnd-zip').addEventListener('click', () => bndRun('zip'));
}

/* ---------- le rendu d'une bande ---------- */
/* La carte telle qu'elle est, relevée sans rien changer : la vue, l'attribut style du conteneur, le dpr, la fenêtre ouverte (son contenu et sa place) */
function bndSave() {
  let pop = null;
  map.eachLayer(l => { if (!pop && l instanceof L.Popup) pop = l; });
  return { style: map.getContainer().getAttribute('style'), center: map.getCenter(), zoom: map.getZoom(), dpr: Object.getOwnPropertyDescriptor(window, 'devicePixelRatio'),
    retina: L.Browser.retina, popup: pop, popupAt: pop ? pop.getLatLng() : null, hidden: [], hosts: new Map(), bad: new Set(), set: {} };
}
/* Le mode du rendu : la fenêtre ouverte fermée, dpr 1 (la grille, les canevas des tracés), la route, ses repères et les autres routes retirés (le module redessine
   la route) ; chaque changement est noté dans st.set, après qu'il a eu lieu */
function bndEnter(st) {
  if (st.popup) { map.closePopup(st.popup); st.set.popup = true; }
  Object.defineProperty(window, 'devicePixelRatio', { configurable: true, get: () => 1 });
  st.set.dpr = true;
  L.Browser.retina = false;
  st.set.retina = true;
  [routeGroup, decorGroup, othersGroup].forEach(gr => { if (gr && map.hasLayer(gr)) { map.removeLayer(gr); st.hidden.push(gr); } });
}
/* La carte revient exactement à son état d'avant, réussi, annulé ou non ; rien n'est remis qui n'a pas été changé */
function bndLeave(st) {
  const box = map.getContainer();
  st.hidden.forEach(gr => { try { if (!map.hasLayer(gr)) gr.addTo(map); } catch (e) { /* ignore */ } });
  if (st.set.dpr) { try { if (st.dpr) Object.defineProperty(window, 'devicePixelRatio', st.dpr); else delete window.devicePixelRatio; } catch (e) { /* ignore */ } }
  if (st.set.retina) L.Browser.retina = st.retina;
  if (st.set.view) {
    if (st.style == null) box.removeAttribute('style'); else box.setAttribute('style', st.style);
    map.invalidateSize({ animate: false, pan: false });
    map.setView(st.center, st.zoom, { animate: false });
    scheduleGrid();
    syncTowns();
  }
  if (st.set.popup && st.popup) {       /* la fenêtre rouverte à sa place, sans déplacer la carte */
    const p = st.popup, ap = p.options.autoPan;
    p.options.autoPan = false;
    try { p.setLatLng(st.popupAt); map.openPopup(p); } catch (e) { /* ignore */ } finally { p.options.autoPan = ap; }
  }
}
/* La fin du chargement des tuiles de la carte (15 s au plus), puis deux images */
async function bndTiles() {
  const t0 = performance.now();
  await new Promise(r => setTimeout(r, 30));
  while (performance.now() - t0 < BND_WAIT_MS) {
    let loading = false;
    map.eachLayer(l => { if (l instanceof L.GridLayer && typeof l.isLoading === 'function' && l.isLoading()) loading = true; });
    if (!loading) break;
    await new Promise(r => setTimeout(r, 25));
  }
  await expSettle();
}
/* L'hôte d'une tuile d'une autre origine que la page (http ou https), sinon '' */
function bndHost(img) {
  try {
    const u = new URL(img.currentSrc || img.src, document.baseURI);
    return (u.protocol === 'http:' || u.protocol === 'https:') && u.origin !== (window.origin || location.origin) ? u.host : '';
  } catch (e) { return ''; }
}
/* Une lecture d'essai d'une tuile, comme html2canvas la refera (crossOrigin anonymous) : 'ok', 'no' (refusée) ou 'late' (pas de réponse en 8 s) */
function bndProbeOnce(url) {
  return new Promise(res => {
    const im = new Image();
    let done = false;
    const end = v => { if (done) return; done = true; clearTimeout(tm); im.onload = im.onerror = null; res(v); };
    const tm = setTimeout(() => end('late'), BND_PROBE_MS);
    im.crossOrigin = 'anonymous';
    im.onload = () => end('ok');
    im.onerror = () => end('no');
    im.src = url;
  });
}
/* L'hôte : 'ok', 'no' (refusé : ses tuiles sont écartées) ou 'unknown' (deux essais sans réponse : ses tuiles restent, la planche n'est pas dite partielle) */
async function bndProbe(url) {
  let r = await bndProbeOnce(url);
  if (r === 'late') r = await bndProbeOnce(url);
  return r === 'late' ? 'unknown' : r;
}
/* CORS, hôte par hôte, avant le rendu : une tuile de chaque hôte nouveau est lue ; les tuiles d'un hôte qui refuse sont écartées du rendu.
   Rend les hôtes refusés dont une tuile tombe dans la zone rendue (la planche est alors partielle) */
async function bndCors(st, rect) {
  const mr = map.getContainer().getBoundingClientRect(), fx = mr.left + rect.x, fy = mr.top + rect.y;
  const imgs = Array.prototype.slice.call(map.getPane('tilePane').querySelectorAll('img.leaflet-tile'));
  const hit = new Set();
  for (const im of imgs) {
    if (im.hasAttribute('crossorigin') || !im.complete || !im.naturalWidth) continue;       /* une couche déjà lue avec CORS (le relief), une tuile vide */
    const h = bndHost(im);
    if (!h) continue;
    if (!st.hosts.has(h)) st.hosts.set(h, bndProbe(im.currentSrc || im.src));
    if ((await st.hosts.get(h)) === 'no') {
      st.bad.add(h);
      const r = im.getBoundingClientRect();
      if (!(r.right <= fx || r.left >= fx + rect.w || r.bottom <= fy || r.top >= fy + rect.h)) hit.add(h);
    }
  }
  return hit;
}
function bndSkip(el, st) {
  if (!el || el.nodeType !== 1) return false;
  const c = el.classList;
  for (let i = 0; i < BND_SKIP_CLS.length; i++) if (c.contains(BND_SKIP_CLS[i])) return true;
  if (el.id === 'export-layer' || el.id === 'rp-alt' || el.id === 'rp-alt-x' || el.id === 'rp-thr') return true;
  if (el.tagName === 'IMG' && c.contains('leaflet-tile')) {
    if (el.complete && !el.naturalWidth) return true;       /* une tuile en échec : rien à lire, aucune requête de plus */
    if (st.bad.size) { const h = bndHost(el); if (h && st.bad.has(h)) return true; }
  }
  return false;
}
/* Un point (lat, lon) sur la bande : autour du milieu du morceau, à l'échelle s, tourné de −ang ; ne dépend pas de la vue de la carte */
function bndP(geo, lat, lon) {
  const q = map.project([lat, lon], geo.z), dx = (q.x - geo.c.x) * geo.s, dy = (q.y - geo.c.y) * geo.s;
  const c = Math.cos(-geo.ang), sn = Math.sin(-geo.ang);
  return { x: geo.w / 2 + dx * c - dy * sn, y: geo.h / 2 + dx * sn + dy * c };
}
/* Une bande : la carte agrandie hors de l'écran (le rectangle tourné et sa marge), centrée sur le milieu du morceau, au zoom du rendu ; rendue, puis tournée
   pour que a → b monte ; rend { cv, geo, hit } */
async function bndShoot(sp, den, st) {
  const a = S.points[sp.i - 1], b = S.points[sp.i];
  const A = map.project([a.lat, a.lon], 18), B = map.project([b.lat, b.lon], 18);
  const f = sp.m > 0 ? (sp.s0 + sp.s1) / 2 / sp.m : 0;
  const mid = map.unproject(A.add(B.subtract(A).multiplyBy(f)), 18);
  const z = bndZoom(mid.lat, den);
  const ang = B.x === A.x && B.y === A.y ? 0 : Math.atan2(B.x - A.x, -(B.y - A.y));       /* le cap de la branche à l'écran, 0 vers le haut */
  const k = bndPxPerM(den), w = BND_W, h = BND_H - BND_HEAD - BND_FOOT;
  const ca = Math.abs(Math.cos(ang)), sa = Math.abs(Math.sin(ang)), s0 = bndMPerPx(mid.lat, z) * k;
  const W = Math.ceil(w / s0 * ca + h / s0 * sa) + 2 * BND_PAD, H = Math.ceil(w / s0 * sa + h / s0 * ca) + 2 * BND_PAD;
  if (W > BND_MAX_PX || H > BND_MAX_PX) throw new Error('carte agrandie de ' + W + ' × ' + H + ' px');
  const box = map.getContainer();
  st.set.view = true;       /* le conteneur, sa taille et la vue reviendront */
  box.setAttribute('style', (st.style ? st.style + ';' : '') + 'position:fixed !important;left:' + (-(W + 200)) + 'px;top:0;width:' + W + 'px;height:' + H + 'px;z-index:0');       /* par l'attribut : il revient tel quel */
  map.invalidateSize({ animate: false, pan: false });
  map.setView(mid, z, { animate: false });
  if (map.getZoom() !== z) throw new Error('zoom ' + map.getZoom() + ' au lieu de ' + z);       /* un zoom borné : la bande ne serait pas à l'échelle */
  await bndTiles();
  const pm = map.latLngToContainerPoint(mid);
  const s = map.distance(map.containerPointToLatLng([pm.x - 50, pm.y]), map.containerPointToLatLng([pm.x + 50, pm.y])) / 100 * k;       /* px de planche par px de carte, mesuré au milieu */
  const bw = w / s * ca + h / s * sa, bh = w / s * sa + h / s * ca;
  const rx = Math.floor(pm.x - bw / 2), ry = Math.floor(pm.y - bh / 2), rw = Math.ceil(pm.x + bw / 2) - rx, rh = Math.ceil(pm.y + bh / 2) - ry;
  const hit = await bndCors(st, { x: rx, y: ry, w: rw, h: rh });
  let sw = null, shot = null;
  try {
    sw = expCanvasPaths();
    await expSettle();
    const go = () => html2canvas(box, {
      x: rx, y: ry, width: rw, height: rh, scale: s, useCORS: true, allowTaint: false, backgroundColor: BND_BG, logging: false,
      windowWidth: W + 400, windowHeight: H, scrollX: 0, scrollY: 0, ignoreElements: el => bndSkip(el, st)
    });
    const gl = paperGl();
    shot = gl ? await paperShoot(gl, s, go) : await go();       /* le fond papier : rendu à l'échelle de la planche le temps de la prise */
  } finally {
    if (sw) expRestorePaths(sw);
  }
  const cv = document.createElement('canvas');
  cv.width = w; cv.height = h;
  const g = cv.getContext('2d');
  g.fillStyle = BND_BG; g.fillRect(0, 0, w, h);
  g.save(); g.translate(w / 2, h / 2); g.rotate(-ang);
  g.drawImage(shot, (rx - pm.x) * s, (ry - pm.y) * s, rw * s, rh * s);
  g.restore();
  shot.width = 0; shot.height = 0;       /* la mémoire du canevas de html2canvas, rendue tout de suite */
  return { cv: cv, geo: { z: map.getZoom(), mid: mid, ang: ang, s: s, c: map.project(mid, z), w: w, h: h, W: W, H: H }, hit: hit };
}

/* ---------- ce qui est redessiné droit ---------- */
function bndHalo(g, txt, x, y, fill, halo, lw) {
  g.lineJoin = 'round'; g.miterLimit = 2;
  g.lineWidth = lw; g.strokeStyle = halo; g.strokeText(txt, x, y);
  g.fillStyle = fill; g.fillText(txt, x, y);
}
function bndInside(q, w, h, m) { return q.x > -m && q.y > -m && q.x < w + m && q.y < h + m; }
function bndHits(r, list) { return list.some(o => r.l < o.r && r.r > o.l && r.t < o.b && r.b > o.t); }
/* Les objets des calques affichés, dans l'ordre de la section (le premier dessous) */
function bndItems() {
  const out = [];
  CF_LAYERS.forEach(l => { if (l.visible) l.items.forEach(it => { if (cfItemShown(l, it)) out.push(it); }); });
  return out;
}
function bndSvgImg(svg) {
  return new Promise(res => {
    const im = new Image();
    if (svg.indexOf('xmlns=') < 0) svg = svg.replace('<svg ', '<svg xmlns="http://www.w3.org/2000/svg" ');       /* une image SVG exige son espace de noms (cfSymbolSvg ne le pose pas) */
    im.onload = () => res(im);
    im.onerror = () => res(null);
    im.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
  });
}
/* Les images des points des calques (et des symboles en silhouettes, ou si milsymbol ne sait pas dessiner sur un canevas), chargées avant le rendu : le dessin reste dans l'ordre */
async function bndPrepLayers() {
  const cache = new Map();
  for (const it of bndItems()) {
    let svg = '';
    if (it.type === 'point') svg = cfSymbolSvg(it.kind, it.color);
    else if (it.type === 'symbol') {
      try { const r = symRender(it, symPx(it.size)); if (r && !r.canvas) svg = r.svg; } catch (e) { /* symbole illisible : rien */ }
    }
    if (svg && !cache.has(svg)) cache.set(svg, await bndSvgImg(svg));
  }
  return cache;
}
/* Les étiquettes d'une silhouette sur une bande : les places et les mesures de la carte (.sil-t), à l'échelle s de la bande ; (x, y) : le coin haut gauche de la pastille */
function bndSymLabels(g, r, x, y, s) {
  const l = r.labels, th = 15 * s;
  g.font = '600 ' + (12 * s) + "px 'Oswald', 'Arial Narrow', sans-serif"; g.textBaseline = 'middle'; g.textAlign = 'left';
  const tag = (txt, left, top) => {
    const tw = g.measureText(txt).width + 8 * s;
    g.fillStyle = 'rgba(240,232,214,.86)'; g.fillRect(left(tw), top, tw, th);
    g.fillStyle = BND_INK; g.fillText(txt, left(tw) + 4 * s, top + th / 2);
  };
  const mid = y + r.ay * s - th / 2;
  if (l.e) tag(l.e, tw => x + r.ax * s - tw / 2, y - s - th);
  if (l.n) tag(l.n, tw => x - 3 * s - tw, mid);
  if (l.f) tag(l.f, () => x + (r.w + 3) * s, mid);
}
/* Les marqueurs des calques, droits, à leur place et à l'échelle de la bande : symboles (milsymbol ou silhouettes), points (leur SVG), textes, noms des tracés */
function bndDrawLayers(g, geo, cache) {
  const s = geo.s, w = geo.w, h = geo.h;
  const name = (txt, x, y, col, al, size, weight) => {
    g.font = weight + ' ' + (size * s) + "px 'Oswald', 'Arial Narrow', sans-serif"; g.textBaseline = 'middle'; g.textAlign = al;
    bndHalo(g, txt, x, y, col, 'rgba(240,232,214,.95)', 4 * s);
    g.textAlign = 'left';
  };
  bndItems().forEach(it => {
    if (it.type === 'symbol') {
      const q = bndP(geo, it.lat, it.lon);
      if (!bndInside(q, w, h, 300)) return;
      const r = symRender(it, symPx(it.size));
      if (!r) return;
      const x = q.x - r.ax * s, y = q.y - r.ay * s;
      if (r.canvas) g.drawImage(r.canvas(s), x, y);
      else { const im = cache.get(r.svg); if (im) g.drawImage(im, x, y, r.w * s, r.h * s); }
      if (r.labels) bndSymLabels(g, r, x, y, s);
    } else if (it.type === 'point') {
      const q = bndP(geo, it.lat, it.lon);
      if (!bndInside(q, w, h, 300)) return;
      const im = cache.get(cfSymbolSvg(it.kind, it.color));
      if (im) g.drawImage(im, q.x - 9 * s, q.y - 9 * s, 18 * s, 18 * s);
      if (it.name && geo.z >= CF_NAMES_ZOOM) name(it.name, q.x + 22 * s, q.y, BND_INK, 'left', 10.5, 500);
    } else if (it.type === 'text') {
      const q = bndP(geo, it.lat, it.lon);
      if (!bndInside(q, w, h, 300)) return;
      const fs = Math.max(6, Math.round(it.size / 4)) * s, lines = String(it.text).split(/\r\n|\r|\n/).map(x => x.trim());
      g.font = (it.bold ? 700 : 500) + ' ' + fs + "px 'Oswald', 'Arial Narrow', sans-serif"; g.textBaseline = 'middle'; g.textAlign = 'center';
      const tw = Math.max.apply(null, lines.map(l => g.measureText(l).width)) + 12 * s, th = lines.length * fs * 1.15 + 4 * s;
      if (it.filled) { g.fillStyle = it.bg; g.fillRect(q.x - tw / 2, q.y - th / 2, tw, th); }
      if (it.border) { g.strokeStyle = it.fg; g.lineWidth = 2 * s; g.strokeRect(q.x - tw / 2, q.y - th / 2, tw, th); }
      g.fillStyle = it.fg;
      lines.forEach((l, k) => g.fillText(l, q.x, q.y - th / 2 + 2 * s + fs * 1.15 * (k + 0.5)));
      g.textAlign = 'left';
    } else if (it.name && (it.type === 'zone' || it.type === 'orbit' || it.type === 'box' || (it.type === 'circle' && it.showName))) {
      /* le nom d'un tracé, à la place que lui donne la carte (cfDrawZone, cfDrawCircle, cfDrawOrbit, cfDrawBox) */
      const at = it.type === 'zone' ? (it.kind === 'corridor' || it.kind === 'flot' ? it.points[Math.floor(it.points.length / 2)] : cfMean(it.points))
        : it.type === 'orbit' ? cfOrbitGeom(it).nameAt : it.type === 'box' ? cfBoxGeom(it).nameAt : [it.lat, it.lon];
      const q = bndP(geo, at[0], at[1]);
      if (!bndInside(q, w, h, 300)) return;
      name(it.name, q.x, q.y, it.color, 'center', 11, 700);
    }
  });
}
/* Les villes et les aérodromes que la carte afficherait au zoom du rendu : un point et le nom, sur un liseré papier.
   Les aérodromes comme leur volet (syncAfZoom) : un terrain dès le zoom 7, son nom dès 9 ; une hélistation dès 10, son nom dès 12 ; un nom qui tombe sur un obstacle ou un
   autre nom n'est pas posé. Les villes par la règle de syncTowns : dès le zoom 10, celles à 10 NM ou moins de la route d'abord (par distance), puis l'ordre stable de la
   liste ; le nom à droite, sinon à gauche, sinon la ville n'est pas dessinée. Les obstacles : les points, leurs noms, les minutes, le nord et l'échelle (bndObstacles). */
const BND_PLACE_FONT = "500 22px 'Oswald', 'Arial Narrow', sans-serif", BND_PLACE_CAP = "700 22px 'Oswald', 'Arial Narrow', sans-serif", BND_AF_FONT = "600 22px 'Oswald', 'Arial Narrow', sans-serif";
function bndDrawPlaces(g, geo, obs) {
  const w = geo.w, h = geo.h, z = geo.z, placed = [];
  const rect = (q, txt, font, side) => {
    g.font = font;
    const tw = g.measureText(txt).width;
    return side === 'r' ? { l: q.x - 7, t: q.y - 15, r: q.x + 18 + tw, b: q.y + 15 } : { l: q.x - 18 - tw, t: q.y - 15, r: q.x + 7, b: q.y + 15 };
  };
  const free = r => r.l >= 2 && r.r <= w - 2 && r.t >= 0 && r.b <= h && !bndHits(r, obs) && !bndHits(r, placed);
  const name = (q, txt, font, side) => {
    g.font = font; g.textBaseline = 'middle'; g.textAlign = side === 'r' ? 'left' : 'right';
    bndHalo(g, txt, q.x + (side === 'r' ? 14 : -14), q.y, BND_INK, 'rgba(240,232,214,.92)', 5);
    g.textAlign = 'left';
  };
  const af = S.ui.airfields ? airfieldsOf(S.theatre) : null;
  (af || []).forEach(a => {
    const heli = a[3] === 'h';
    if (z < (heli ? 10 : 7)) return;
    const q = bndP(geo, a[1], a[2]);
    if (!bndInside(q, w, h, -8)) return;
    g.fillStyle = BND_PAPER; g.strokeStyle = BND_INK; g.lineWidth = 3.5;
    if (heli) { g.fillRect(q.x - 8, q.y - 8, 16, 16); g.strokeRect(q.x - 8, q.y - 8, 16, 16); g.fillStyle = BND_INK; g.font = "700 12px 'Oswald', sans-serif"; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText('H', q.x, q.y + 1); g.textAlign = 'left'; }
    else { g.beginPath(); g.arc(q.x, q.y, 9, 0, Math.PI * 2); g.fill(); g.stroke(); g.fillStyle = BND_INK; g.beginPath(); g.arc(q.x, q.y, 3, 0, Math.PI * 2); g.fill(); }
    placed.push({ l: q.x - 10, t: q.y - 10, r: q.x + 10, b: q.y + 10 });
    if (z < (heli ? 12 : 9)) return;
    const r = rect(q, a[0], BND_AF_FONT, 'r');
    if (!free(r)) return;
    name(q, a[0], BND_AF_FONT, 'r');
    placed.push(r);
  });
  const list = S.ui.towns && !townsOnChart() && z >= TOWNS_ZOOM ? twList(S.theatre) : null;
  if (!list) return;
  const rt = twRoutePrep(), near = [], rest = [];
  list.forEach(c => {
    const q = bndP(geo, c.lat, c.lon);
    if (!bndInside(q, w, h, 0)) return;
    const d = rt.v.length ? twRouteDistKm(twVec(c.lat, c.lon), rt) / NM_KM : Infinity;
    if (d <= TW_NEAR_NM) near.push({ c: c, q: q, d: d }); else rest.push({ c: c, q: q });
  });
  near.sort((a, b) => (a.d - b.d) || (a.c.n < b.c.n ? -1 : a.c.n > b.c.n ? 1 : 0));
  const bare = townsNameless();      /* sous un fond Papier : le point seul, sans nom, et la place est celle du point */
  near.concat(rest).forEach(x => {
    if (bare) {
      const rd = { l: x.q.x - 7, t: x.q.y - 7, r: x.q.x + 7, b: x.q.y + 7 };
      if (!free(rd)) return;
      g.fillStyle = BND_INK; g.strokeStyle = BND_PAPER; g.lineWidth = 2;
      g.beginPath(); g.arc(x.q.x, x.q.y, 5, 0, Math.PI * 2); g.fill(); g.stroke();
      placed.push(rd);
      return;
    }
    const font = x.c.caps ? BND_PLACE_CAP : BND_PLACE_FONT, rr = rect(x.q, x.c.n, font, 'r'), rl = rect(x.q, x.c.n, font, 'l');
    const side = free(rr) ? 'r' : free(rl) ? 'l' : '';
    if (!side) return;
    g.fillStyle = BND_INK; g.strokeStyle = BND_PAPER; g.lineWidth = 2;
    g.beginPath(); g.arc(x.q.x, x.q.y, 5, 0, Math.PI * 2); g.fill(); g.stroke();
    name(x.q, x.c.n, font, side);
    placed.push(side === 'r' ? rr : rl);
  });
}
/* La route entière (et ses virages), les traits des minutes de la branche, les références, les points ; rend les points et les traits (px de la bande) */
function bndDrawRoute(g, geo, sp, tm, placed) {
  const w = geo.w, h = geo.h, pts = S.points.map(p => bndP(geo, p.lat, p.lon));
  const col = ROUTE_INK, tcol = ROUTE_INK;
  const line = (list, lw, c, dash) => {
    g.lineWidth = lw; g.strokeStyle = c; g.setLineDash(dash || []);
    g.beginPath(); list.forEach((q, k) => k ? g.lineTo(q.x, q.y) : g.moveTo(q.x, q.y)); g.stroke(); g.setLineDash([]);
  };
  g.lineCap = 'round'; g.lineJoin = 'round';
  if (pts.length > 1) {
    line(pts, 14, ROUTE_CASING); line(pts, 7, ROUTE_INK);
  }
  /* les virages, si le réglage est actif : l'arc (un liseré papier puis un pointillé de la couleur du tracé) et le point où commencer à tourner */
  if (S.turnBank !== 0 && pts.length > 2) {
    turnsOf(tm).forEach(o => {
      if (!o || !o.turn || o.wide) return;
      const arc = rtnArc(o).map(p => bndP(geo, p[0], p[1]));
      g.lineCap = 'round'; line(arc, 9, 'rgba(240,232,214,.85)');
      g.lineCap = 'butt'; line(arc, 4.5, col, [10, 8]);
      g.lineCap = 'round';
      const q = bndP(geo, o.t1[0], o.t1[1]);
      g.fillStyle = col; g.strokeStyle = BND_PAPER; g.lineWidth = 3;
      g.beginPath(); g.arc(q.x, q.y, 7, 0, Math.PI * 2); g.fill(); g.stroke();
    });
  }
  /* les traits des minutes de la branche : horizontaux, plus longs toutes les 5 minutes ; le chiffre à gauche */
  const ticks = bndTicks(geo, sp, tm, pts);
  ticks.forEach(tk => {
    g.lineCap = 'butt';
    g.strokeStyle = BND_PAPER; g.lineWidth = 10; g.beginPath(); g.moveTo(tk.x - tk.tl / 2 - 2, tk.y); g.lineTo(tk.x + tk.tl / 2 + 2, tk.y); g.stroke();
    g.strokeStyle = tcol; g.lineWidth = 5; g.beginPath(); g.moveTo(tk.x - tk.tl / 2, tk.y); g.lineTo(tk.x + tk.tl / 2, tk.y); g.stroke();
    g.lineCap = 'round';
    if (tk.num) {
      g.font = BND_TICK_FONT; g.textBaseline = 'middle'; g.textAlign = 'right';
      bndHalo(g, t('tick.fmt', { k: tk.m }), tk.x - tk.tl / 2 - 8, tk.y, tcol, BND_PAPER, 6);
      g.textAlign = 'left';
    }
  });
  /* les points de référence : le losange et sa lettre, le nom sur l'étiquette papier */
  if (DISP.refs) S.refs.forEach((p, i) => {
    const q = bndP(geo, p.lat, p.lon);
    if (!bndInside(q, w, h, 40)) return;
    g.save(); g.translate(q.x, q.y); g.rotate(Math.PI / 4);
    g.fillStyle = BND_INK; g.fillRect(-14, -14, 28, 28); g.strokeStyle = BND_PAPER; g.lineWidth = 3; g.strokeRect(-14, -14, 28, 28);
    g.restore();
    g.font = "700 18px 'Oswald', sans-serif"; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = BND_PAPER; g.fillText(refLetter(i), q.x, q.y + 1); g.textAlign = 'left';
    const nm = String(p.name || '').trim();
    if (nm) {
      g.font = "700 22px 'Oswald', sans-serif";
      const tw = g.measureText(nm).width, r = bndPlace({ l: q.x + 26, t: q.y - 17, r: q.x + 26 + tw + 18, b: q.y + 17 }, placed);
      g.fillStyle = 'rgba(240,232,214,.9)'; g.fillRect(r.l, r.t, r.r - r.l, r.b - r.t);
      g.fillStyle = col; g.fillRect(r.l, r.t, 4, r.b - r.t);
      g.fillStyle = BND_INK; g.fillText(nm, r.l + 11, (r.t + r.b) / 2 + 1);
      placed.push(r);
    }
  });
  /* les points : le cercle numéroté, le nom en capitales sur un cartouche sombre ; un nom qui chevauche un nom déjà posé se décale */
  S.points.forEach((p, i) => {
    const q = pts[i];
    if (!bndInside(q, w, h, 40)) return;
    g.fillStyle = BND_PAPER; g.strokeStyle = col; g.lineWidth = 5;
    g.beginPath(); g.arc(q.x, q.y, 22, 0, Math.PI * 2); g.fill(); g.stroke();
    g.fillStyle = col; g.font = "700 24px 'Stardos Stencil', 'Oswald', sans-serif"; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(String(i), q.x, q.y + 1);
    g.textAlign = 'left';
    const nm = String(p.name || '').trim().toUpperCase();
    if (!nm) return;
    g.font = "700 28px 'Oswald', 'Arial Narrow', sans-serif";
    const tw = g.measureText(nm).width, r = bndPlace({ l: q.x + 30, t: q.y - 20, r: q.x + 30 + tw + 16, b: q.y + 20 }, placed);
    g.fillStyle = 'rgba(31,28,22,.88)'; g.fillRect(r.l, r.t, r.r - r.l, r.b - r.t);
    g.fillStyle = BND_LIGHT; g.fillText(nm, r.l + 8, (r.t + r.b) / 2 + 1);
    placed.push(r);
  });
  return { pts: pts, ticks: ticks };
}
/* Les traits des minutes de la branche, en px de la bande : un trait par minute entière depuis le premier point dès 7 px par minute, sinon toutes les 5,
   aucun à moins de 3 s de l'arrivée (la règle de drawTicks et des constantes TICK_*) ; un chiffre sur nEvery traits ; la durée est celle du minutage */
const BND_TICK_FONT = "700 26px 'Roboto Mono', 'Courier New', monospace";
function bndTicks(geo, sp, tm, pts) {
  const leg = tm.legs[sp.i], pa = pts[sp.i - 1], pb = pts[sp.i], len = Math.hypot(pb.x - pa.x, pb.y - pa.y), T = leg ? leg.sec / 60 : 0, out = [];
  if (!(T > 0) || !(len > 0)) return out;
  const p = len / T, step = p >= TICK_DENSE_PX ? 1 : 5 * p >= TICK_DENSE_PX ? 5 : 0;
  if (!step) return out;
  const nEvery = Math.max(1, Math.ceil(TICK_NUM_GAP / (step * p)));
  let j = 0;
  for (let m = step; m < T && T - m >= TICK_END_MIN; m += step) {
    j++;
    const f = m / T, x = pa.x + (pb.x - pa.x) * f, y = pa.y + (pb.y - pa.y) * f;
    if (y < -40 || y > geo.h + 40) continue;
    out.push({ m: m, x: x, y: y, tl: m % 5 === 0 ? 46 : 30, num: j % nEvery === 0 });
  }
  return out;
}
/* Ce que les noms des villes et des aérodromes évitent : les points, leurs noms, les traits des minutes et leurs chiffres */
function bndObstacles(g, geo, sp, tm, bndDen) {
  const pts = S.points.map(p => bndP(geo, p.lat, p.lon)), out = [];
  pts.forEach((q, i) => {
    out.push({ l: q.x - 26, t: q.y - 26, r: q.x + 26, b: q.y + 26 });
    const nm = String(S.points[i].name || '').trim().toUpperCase();
    if (nm) { g.font = "700 28px 'Oswald', 'Arial Narrow', sans-serif"; out.push({ l: q.x + 30, t: q.y - 20, r: q.x + 46 + g.measureText(nm).width, b: q.y + 20 }); }
  });
  g.font = BND_TICK_FONT;
  bndTicks(geo, sp, tm, pts).forEach(tk => {
    out.push({ l: tk.x - tk.tl / 2 - 4, t: tk.y - 7, r: tk.x + tk.tl / 2 + 4, b: tk.y + 7 });
    if (tk.num) { const w = g.measureText(t('tick.fmt', { k: tk.m })).width; out.push({ l: tk.x - tk.tl / 2 - 14 - w, t: tk.y - 16, r: tk.x - tk.tl / 2 - 4, b: tk.y + 16 }); }
  });
  out.push(bndNorthBox(g, geo), bndBarBox(g, geo, bndDen).box);       /* le cadran du nord et son étiquette, le cartouche de l'échelle */
  return out;
}
/* Une étiquette qui chevauche une étiquette déjà posée se décale : dessous, dessus, puis plus loin (la première place libre) */
function bndPlace(r, placed) {
  const hh = r.b - r.t + 4;
  for (const d of [0, hh, -hh, 2 * hh, -2 * hh, 3 * hh, -3 * hh]) {
    const c = { l: r.l, t: r.t + d, r: r.r, b: r.b + d };
    if (!bndHits(c, placed)) return c;
  }
  return r;
}
/* La place du cadran du nord (en haut à droite) et de son étiquette « N grille » */
const BND_NORTH_X = 66, BND_NORTH_Y = 66;
function bndNorthBox(g, geo) {
  g.font = "600 18px 'Oswald', 'Arial Narrow', sans-serif";
  const nx = geo.w - BND_NORTH_X, ny = BND_NORTH_Y, half = Math.max(44, (g.measureText(t('bnd.north')).width + 16) / 2 + 2);
  return { l: nx - half, t: ny - 44, r: nx + half, b: ny + 76 };
}
/* Le nord de la grille au milieu de la planche (l'axe x de llToDcs, celui du jeu et des caps du tableau), tourné ; rend son angle (degrés, horaire depuis le haut de la planche) */
function bndNorth(g, geo) {
  const th = S.theatre, c = geo.mid;
  let n;
  if (hasGrid(th)) { const d = llToDcs(th, c.lat, c.lng); n = dcsToLl(th, d.x + 1000, d.y); }
  else n = { lat: c.lat + 1000 / 111320, lon: c.lng };
  const pc = map.project([c.lat, c.lng], geo.z), pn = map.project([n.lat, n.lon], geo.z);
  const a = Math.atan2(pn.x - pc.x, -(pn.y - pc.y)) - geo.ang;
  const nx = geo.w - BND_NORTH_X, ny = BND_NORTH_Y;
  g.save(); g.translate(nx, ny);
  g.beginPath(); g.arc(0, 0, 42, 0, Math.PI * 2); g.fillStyle = 'rgba(17,18,12,.82)'; g.fill(); g.lineWidth = 2; g.strokeStyle = BND_GOLD; g.stroke();
  g.rotate(a);
  g.beginPath(); g.moveTo(0, -33); g.lineTo(-12, 2); g.lineTo(0, -7); g.closePath(); g.fillStyle = BND_GOLD; g.fill();
  g.beginPath(); g.moveTo(0, -33); g.lineTo(0, -7); g.lineTo(12, 2); g.closePath(); g.fillStyle = '#8a7a3c'; g.fill();
  g.font = "700 22px 'Stardos Stencil', 'Oswald', sans-serif"; g.fillStyle = BND_LIGHT; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText('N', 0, 22);
  g.restore();
  /* « N grille », droit, sous le cercle */
  g.font = "600 18px 'Oswald', 'Arial Narrow', sans-serif"; g.textAlign = 'center'; g.textBaseline = 'middle';
  const lab = t('bnd.north'), lw = g.measureText(lab).width + 16;
  g.fillStyle = 'rgba(17,18,12,.82)'; g.fillRect(nx - lw / 2, ny + 48, lw, 26);
  g.fillStyle = BND_LIGHT; g.fillText(lab, nx, ny + 61);
  g.textAlign = 'left';
  const deg = ((a * 180 / Math.PI) % 360 + 360) % 360;
  return { x: nx, y: ny, deg: deg, tip: { x: nx + 26 * Math.sin(a), y: ny - 26 * Math.cos(a) } };
}
/* La barre d'échelle et « 1:<échelle> », en bas à gauche, sur un cartouche papier ; la longueur dans l'unité de distance de la route */
function bndBarBox(g, geo, den) {
  const nm = S.units.distance === 'nm', unitM = nm ? NM_M : 1000, pxU = bndPxPerM(den) * unitM;
  const len = expScaleLength(BND_BAR_PX / pxU), bw = len * pxU, bx = 30, by = geo.h - 40, lab = bndScaleText(den);
  g.font = "700 20px 'Roboto Mono', 'Courier New', monospace";
  const lw = g.measureText(lab).width;
  return { nm: nm, len: len, bw: bw, bx: bx, by: by, lab: lab, lw: lw, box: { l: bx - 14, t: by - 36, r: bx - 14 + bw + lw + 48, b: by + 28 } };
}
function bndScaleBar(g, geo, den) {
  const B = bndBarBox(g, geo, den), nm = B.nm, len = B.len, bw = B.bw, bx = B.bx, by = B.by, lab = B.lab;
  g.fillStyle = 'rgba(244,241,228,.92)'; g.fillRect(B.box.l, B.box.t, B.box.r - B.box.l, B.box.b - B.box.t);
  for (let j = 0; j < 4; j++) { g.fillStyle = j % 2 ? BND_LIGHT : BND_INK; g.fillRect(bx + j * bw / 4, by, bw / 4, 12); }
  g.strokeStyle = BND_INK; g.lineWidth = 2; g.strokeRect(bx, by, bw, 12);
  g.fillStyle = BND_INK; g.textBaseline = 'alphabetic';
  g.font = "400 20px 'Roboto Mono', 'Courier New', monospace";
  g.textAlign = 'left'; g.fillText('0', bx - 5, by - 10);
  g.textAlign = 'right'; g.fillText(expNum(len) + ' ' + t(nm ? 'u.nm' : 'u.km'), bx + bw + 8, by - 10);
  g.textAlign = 'left'; g.font = "700 20px 'Roboto Mono', 'Courier New', monospace"; g.fillText(lab, bx + bw + 18, by + 12);
  return { x: bx, y: by, w: bw, len: len };
}
/* Tout ce qui est redessiné droit, sur le canevas de la bande */
function bndDraw(res, sp, den, tm, cache) {
  const g = res.cv.getContext('2d'), geo = res.geo, placed = [];
  g.save();
  bndDrawLayers(g, geo, cache);       /* sous la route */
  bndDrawPlaces(g, geo, bndObstacles(g, geo, sp, tm, den));
  const rt = bndDrawRoute(g, geo, sp, tm, placed);
  const north = bndNorth(g, geo);
  const bar = bndScaleBar(g, geo, den);
  g.restore();
  return { pts: rt.pts, ticks: rt.ticks, north: north, bar: bar };
}

/* ---------- la planche ---------- */
/* La police la plus grande (de size à min) qui tient dans maxW ; sinon le texte coupé par « … » */
function bndFit(g, txt, weight, size, min, family, maxW) {
  let z = size;
  for (; z > min; z--) { g.font = weight + ' ' + z + 'px ' + family; if (g.measureText(txt).width <= maxW) return txt; }
  g.font = weight + ' ' + min + 'px ' + family;
  while (txt.length > 2 && g.measureText(txt).width > maxW) txt = txt.replace(/…$/, '').slice(0, -1).replace(/\s+$/, '') + '…';
  return txt;
}
/* Les chiffres de la ligne de la branche au tableau Navigation, dans son ordre, avec ses unités et ses textes : cap · vitesse · ETE, la distance, puis
   l'altitude et le temps du point d'arrivée (l'heure réelle quand la route a des heures, sinon le temps écoulé) */
function bndNumbers(i, tm) {
  const lg = tm.legs[i];
  const cells = t('nav.leg', { cap: lg.cap, spd: speedText(lg.v), ete: eteText(lg) }).replace(/^↓\s*/, '');
  return [cells, fmtDist(lg.km), altText(S.points[i]), tm.h.has ? timeText(tm, i) : t('nav.t', { t: timeText(tm, i) })].join(' · ');
}
function bndSheet(res, sp, den, tm) {
  const cv = document.createElement('canvas');
  cv.width = BND_W; cv.height = BND_H;
  const g = cv.getContext('2d');
  g.fillStyle = BND_LIGHT; g.fillRect(0, 0, BND_W, BND_H);
  g.drawImage(res.cv, 0, BND_HEAD);
  const OSW = "'Oswald', 'Arial Narrow', sans-serif", MONO = "'Roboto Mono', 'Courier New', monospace", room = BND_W - 44;
  /* l'en-tête : la branche [· k/n], « DE → À », les chiffres du tableau */
  g.fillStyle = BND_DARK; g.fillRect(0, 0, BND_W, BND_HEAD);
  g.fillStyle = BND_GOLD; g.fillRect(0, BND_HEAD - 4, BND_W, 4);
  g.textBaseline = 'alphabetic'; g.textAlign = 'left';
  let l1 = t('bnd.head', { i: sp.i }) + (sp.n > 1 ? ' · ' + sp.k + '/' + sp.n : '');
  l1 = bndFit(g, l1, 700, 28, 18, OSW, room);
  g.fillStyle = BND_GOLD; g.fillText(l1, 22, 40);
  const l2 = bndFit(g, bndPtName(sp.i - 1).toUpperCase() + ' → ' + bndPtName(sp.i).toUpperCase(), 700, 44, 24, OSW, room);
  g.fillStyle = BND_LIGHT; g.fillText(l2, 22, 96);
  const l3 = bndFit(g, bndNumbers(sp.i, tm), 400, 28, 16, MONO, room);
  g.fillStyle = '#e8dcb8'; g.fillText(l3, 22, 142);
  /* le pied : la route, le théâtre, cap en haut, nord grille, l'échelle */
  g.fillStyle = BND_DARK; g.fillRect(0, BND_H - BND_FOOT, BND_W, BND_FOOT);
  g.textBaseline = 'middle';
  const foot = bndFit(g, [bndRouteName().toUpperCase(), t('th.' + S.theatre).toUpperCase(), t('bnd.foot'), bndScaleText(den)].join(' · '), 500, 20, 14, OSW, room);
  g.fillStyle = '#c9c3a3'; g.fillText(foot, 22, BND_H - BND_FOOT / 2);
  return { cv: cv, head: [l1, l2, l3], foot: foot };
}
function bndBlob(cv) { return new Promise((res, rej) => cv.toBlob(b => (b ? res(b) : rej(new Error('toBlob'))), 'image/jpeg', BND_Q)); }

/* ---------- le déroulé ---------- */
async function bndRun(act) {
  if (BND.busy || !rtVisible('bnd-modal')) return;
  const den = BND.den, pieces = bndPieces(den);
  if (!pieces.length) return;
  const kb = act === 'kb';
  if (kb && !bndShell()) return;
  BND.busy = true; BND.stop = false; BND.act = act; BND.info = []; BND.prog = null;
  bndSync();
  let msg = null, close = false;       /* à la sortie, quelle qu'elle soit : busy rendu, la fenêtre et ses boutons refaits (bndSync), puis fermée ou le message */
  try {
    if (kb) {
      let tg = null;
      try { tg = await window.parent.MP_KB_TARGET(); } catch (e) { tg = null; }
      if (BND.stop) { close = true; return; }
      if (!tg || tg.err) { msg = { text: t(tg && tg.err === 'nogroup' ? 'toast.bnd.nogroup' : 'toast.bnd.fail'), type: 'err' }; return; }       /* sans groupe, rien n'est rendu */
    }
    const out = [], hosts = new Set();
    let st = null, failed = false, partial = 0, route = '';
    try {
      const tm = timing();
      route = bndRouteName();
      if (typeof html2canvas !== 'function') throw new Error('html2canvas absent');
      await expPrepFonts();
      const cache = await bndPrepLayers();
      st = bndSave();       /* rendu avant toute mutation : bndLeave remet ce qui a changé, même après un échec en route */
      bndEnter(st);
      for (let j = 0; j < pieces.length; j++) {
        bndProgress(j + 1, pieces.length);
        const sp = pieces[j];
        const res = await bndShoot(sp, den, st);
        const dr = bndDraw(res, sp, den, tm, cache);
        const sh = bndSheet(res, sp, den, tm);
        res.cv.width = 0; res.cv.height = 0;
        const blob = await bndBlob(sh.cv);
        sh.cv.width = 0; sh.cv.height = 0;
        if (res.hit.size) { partial++; res.hit.forEach(h => hosts.add(h)); }
        const a = bndPtName(sp.i - 1), b = bndPtName(sp.i);
        out.push({ name: bndFileName(route, sp.i, a, b, sp.k, sp.n), title: t('bnd.page', { i: sp.i, a: a, b: b }) + (sp.n > 1 ? ' ' + sp.k + '/' + sp.n : ''), blob: blob });
        BND.info.push({ i: sp.i, k: sp.k, n: sp.n, z: res.geo.z, s: res.geo.s, ang: res.geo.ang * 180 / Math.PI, map: [res.geo.W, res.geo.H], head: BND_HEAD,
          pts: dr.pts.map(q => [q.x, q.y + BND_HEAD]), ticks: dr.ticks.map(x => [x.m, x.x, x.y + BND_HEAD, x.num]), north: { deg: dr.north.deg, x: dr.north.x, y: dr.north.y + BND_HEAD, tip: [dr.north.tip.x, dr.north.tip.y + BND_HEAD] },
          bar: dr.bar, partial: res.hit.size > 0, headText: sh.head, foot: sh.foot });
        if (BND.stop) break;
      }
    } catch (e) {
      console.warn('[bandes de carte]', e);
      failed = true;
    } finally {
      if (st) { try { bndLeave(st); } catch (e) { console.warn('[bandes de carte] retour de la carte', e); } }
    }
    if (BND.stop) { close = true; return; }       /* Annuler : rien n'est envoyé ni téléchargé */
    if (failed || out.length !== pieces.length) { msg = { text: t('toast.bnd.fail'), type: 'err' }; return; }
    const tail = partial ? ' ' + t(partial === 1 ? 'toast.bnd.part.1' : 'toast.bnd.part.n', { h: Array.from(hosts).join(', '), n: partial }) : '';
    if (kb) {
      let r = null;
      try { r = await window.parent.MP_KB_SEND('rp', out.map(o => ({ title: o.title, png: o.blob }))); } catch (e) { r = null; }
      if (!r || r.err) { msg = { text: t(r && r.err === 'nogroup' ? 'toast.bnd.nogroup' : 'toast.bnd.fail'), type: 'err' }; return; }
      close = true;
      msg = { text: t(r.n === 1 ? 'toast.bnd.sent.1' : 'toast.bnd.sent.n', { n: r.n, g: r.group }) + tail, type: 'ok', ms: partial ? 6500 : 3000 };
      return;
    }
    let zipBlob = null;
    try {
      if (typeof JSZip !== 'function') throw new Error('JSZip absent');
      const zip = new JSZip();
      out.forEach(o => zip.file(o.name, o.blob));
      zipBlob = await zip.generateAsync({ type: 'blob', compression: 'STORE', mimeType: 'application/zip' });
    } catch (e) { console.warn('[bandes de carte] .zip', e); zipBlob = null; }
    if (BND.stop) { close = true; return; }
    if (!zipBlob) { msg = { text: t('toast.bnd.fail'), type: 'err' }; return; }
    BND.zip = { name: bndZipName(route, new Date()), size: zipBlob.size };
    deliverLua([zipBlob], BND.zip.name, '', 'application/zip');
    close = true;
    msg = { text: t(out.length === 1 ? 'toast.bnd.zip.1' : 'toast.bnd.zip.n', { n: out.length }) + tail, type: 'ok', ms: partial ? 6500 : 3000 };
  } finally {
    BND.busy = false; BND.stop = false; BND.prog = null;
    ownTilesLate();
    if (rtVisible('bnd-modal')) bndSync();
    if (close) rtHide('bnd-modal');
    if (msg) showToast(msg.text, msg.ms ? { type: msg.type, ms: msg.ms } : { type: msg.type });
  }
}

/* ============= BARRE ET THÈME ============= */
function revealInScroller(bar, el) {
  if (!bar || !el || bar.scrollWidth <= bar.clientWidth) return;
  const b = bar.getBoundingClientRect();
  const r = el.getBoundingClientRect();
  if (r.left < b.left) bar.scrollLeft += r.left - b.left - 8;
  else if (r.right > b.right) bar.scrollLeft += r.right - b.right + 8;
}

function initScrollBar(bar) {
  if (!bar) return;
  const mq = { matches: true };   /* à tout écran : la barre défile dès qu'elle déborde */
  const update = () => {
    const max = bar.scrollWidth - bar.clientWidth;
    bar.classList.toggle('fade-l', mq.matches && max > 6 && bar.scrollLeft > 1);          /* un débord de quelques pixels n'appelle pas de fondu */
    bar.classList.toggle('fade-r', mq.matches && max > 6 && bar.scrollLeft < max - 1);
  };
  const child = x => { while (x && x.parentNode !== bar) x = x.parentNode; return x; };
  bar.addEventListener('scroll', update, { passive: true });
  /* Un appui sur un contrôle partiellement visible le ramène entier dans la vue, puis l'active */
  bar.addEventListener('click', e => { if (mq.matches) revealInScroller(bar, child(e.target)); }, true);
  bar.addEventListener('focusin', e => { if (mq.matches) revealInScroller(bar, child(e.target)); });
  /* Molette verticale → défilement horizontal */
  bar.addEventListener('wheel', e => {
    if (!mq.matches || bar.scrollWidth <= bar.clientWidth) return;
    if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) { bar.scrollLeft += e.deltaY; e.preventDefault(); }
  }, { passive: false });
  window.addEventListener('resize', update);
  if (window.ResizeObserver) new ResizeObserver(update).observe(bar);
  /* Le shell ajoute son bouton de retour après le chargement ; les étapes tb-st1…6 passent par des classes : le fondu suit aussi les attributs */
  new MutationObserver(update).observe(bar, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['hidden', 'class', 'style', 'disabled'] });
  update();
  /* Les polices embarquées changent la largeur des libellés sans évènement de taille */
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(update).catch(() => {});
}

/* Thème de la chrome : n'écrit la clé partagée que sur un choix explicite */
function loadTheme() {
  try {
    const raw = localStorage.getItem(KEY_THEME);
    if (raw && THEME_IDS.indexOf(raw) !== -1) return raw;
  } catch (e) { /* ignore */ }
  return 'cw-nato';
}
function applyTheme(id, persist) {
  if (THEME_IDS.indexOf(id) === -1) id = 'cw-nato';
  document.body.dataset.theme = id;
  const sl = $('theme');
  if (sl) sl.value = id;
  if (persist) { try { localStorage.setItem(KEY_THEME, id); } catch (e) { /* ignore */ } }
}

/* Le shell réaffiche le Route Planner (retour de l'accueil) : le mode de toucher revient à Lire, sauf pendant le cadre d'export, qui garde la carte en lecture et rend le mode d'avant à sa fermeture */
function mpOnShow() { if (!EXP.on) setTapMode('read'); thrFoldReset(); rpCatchUp(); bgLoad(); }       /* chaque ouverture du RP : la pastille des menaces repliée, puis ce que les autres outils ont changé */
/* Ce que l'outil a vu la dernière fois du cliché de mission et des calques (le texte stocké) : sans lui, un évènement « storage » qui n'arrive pas ne laisserait pas voir qu'ils ont changé */
const RCU = { snap: null, layers: null };
function rcuRead(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
function rcuMark() { RCU.snap = rcuRead('mission_snapshot_v1'); RCU.layers = rcuRead(KEY_LAYERS); }
/* Retour dans l'outil (il redevient visible, ou sa fenêtre reçoit le focus) : il rejoue, dans l'ordre de l'écouteur « storage », ce qu'un évènement perdu aurait fait ; sans changement, rien n'est écrit */
function rpCatchUp() {
  if (!S) return;
  const snap = rcuRead('mission_snapshot_v1');
  if (snap !== RCU.snap) { RCU.snap = snap; if (navIsCalc()) { renderNav(); drawRoute(); syncControls(); } }
  mpTheatreFollow();
  mpUnitsFollow();
  mpNavFollow();
  rpFollowStore();
  rpLayersFollow();
  adoptNotice(gsAdoptRoutes({})); routesRender();
}
function setLang(lang) {
  if (lang !== 'fr' && lang !== 'en') return;
  if (lang === CURRENT_LANG) return;
  CURRENT_LANG = lang;
  try { localStorage.setItem(KEY_LANG, lang); } catch (e) { /* ignore */ }
  document.documentElement.lang = lang;
  applyI18nStatic();
  updateFlagButton();
  renderAll();
  if (symSilOn()) drawLayers();      /* l'échelon d'une silhouette est dans la langue */
  refreshAttribution();
  if (rtVisible('rt-open-modal')) rtOpenRender();
  if (rtVisible('rt-export-modal')) rtExportRender();
  if (rtVisible('bnd-modal')) { if (BND.busy) bndSync(); else bndRender(); }
  if (rtVisible('cf-import-modal')) cfImportRender();
  if (rtVisible('clr-modal')) clrRender();
  if (impIsOpen()) impRender();
  if (rtVisible('fiche')) ficheRender();
  mlRefresh();
  expSyncTexts();
  if (DSP.open) dspBuild();
  mnClose(false);
  lqClose();
  map.closePopup();
  if (drOn()) { DR.sheetKey = ''; drRlab(); drSyncUi(); }
}

/* ============= CÂBLAGE ============= */
function bindEvents() {
  dspBind();
  $('fallback').addEventListener('click', () => { if ($('fallback').classList.contains('short')) $('fallback').classList.toggle('open'); });
  $('theatre').addEventListener('change', e => setTheatre(e.target.value));
  document.querySelectorAll('[data-ref]').forEach(b => b.addEventListener('click', () => {
    S.navDisplay.ref = b.dataset.ref === 'mag' ? 'mag' : 'true';
    persistState(); renderNav(); drawRoute(); syncControls();
  }));
  document.querySelectorAll('[data-diss]').forEach(b => b.addEventListener('click', () => {
    DISP.diss = b.dataset.diss === 'on';
    saveDisplay(); renderNav(); syncControls();
  }));
  document.querySelectorAll('[data-lbx]').forEach(b => b.addEventListener('click', () => {
    S.legBoxes = LEGBOX_IDS.indexOf(b.dataset.lbx) !== -1 ? b.dataset.lbx : 'full';
    persistState(); drawDecor(); syncControls();
  }));
  document.querySelectorAll('[data-trn]').forEach(b => b.addEventListener('click', () => {
    S.turnBank = rtnBank(parseInt(b.dataset.trn, 10));
    persistState(); drawRoute(); renderNav(); syncControls();
  }));
  /* La vitesse sol de la route : mêmes règles que la colonne ; une saisie hors règle (ou vide) ne change rien, le champ reprend sa valeur en quittant */
  $('gs-def').addEventListener('input', e => {
    const v = e.target.value.trim() === '' ? 0 : readSpeed(e.target.value);       /* vide : aucune vitesse par défaut (0) */
    if (v == null) return;
    S.groundSpeed = v;
    persistState(); renderNav(); drawDecor(); drawTurns(); updateTimes(); syncSpeedPlaceholders();
  });
  $('gs-def').addEventListener('change', e => { e.target.value = gsDefaultText(); });
  /* La marge des vitesses (± %) : un entier de 1 à 50. À la frappe, elle s'écrit quand la saisie est dans les bornes et n'est pas le début d'une saisie plus longue (un chiffre de 1 à 5 peut devenir 10 à 50) ;
     en quittant le champ, une saisie hors bornes rend la valeur qu'il avait à l'entrée (taper « 60 » depuis 15 rend 15), une saisie valide s'écrit. */
  const marginRead = str => { const m = /^\s*(\d{1,2})\s*$/.exec(str), v = m ? parseInt(m[1], 10) : 0; return v >= 1 && v <= 50 ? v : 0; };
  const marginSet = v => { if (v === S.speedMargin) return; S.speedMargin = v; persistState(); renderNav(); drawDecor(); updateTimes(); };
  $('mg-def').addEventListener('focus', e => { e.target.dataset.before = String(S.speedMargin); });
  $('mg-def').addEventListener('input', e => {
    const v = marginRead(e.target.value);
    if (!v || (v < 10 && !/^\s*0/.test(e.target.value) && v <= 5)) return;
    marginSet(v);
  });
  $('mg-def').addEventListener('change', e => {
    const v = marginRead(e.target.value), before = parseInt(e.target.dataset.before, 10);
    marginSet(v || (before >= 1 && before <= 50 ? before : S.speedMargin));
    e.target.value = String(S.speedMargin);
  });
  $('decl').addEventListener('input', e => {
    S.navDisplay.decl = e.target.value;
    persistState(); renderNav(); drawRoute(); syncControls();
  });
  document.querySelectorAll('[data-dvm]').forEach(b => b.addEventListener('click', () => {
    S.navDisplay.mode = b.dataset.dvm === 'manual' ? 'manual' : 'calc';
    persistState(); renderNav(); drawRoute(); syncControls();
  }));
  $('dv-force').addEventListener('click', () => {
    S.navDisplay.force = !S.navDisplay.force;
    persistState(); renderNav(); drawRoute(); syncControls();
  });
  $('dv-year').addEventListener('input', e => {
    const v = e.target.value.replace(/\D/g, '').slice(0, 4);
    if (e.target.value !== v) e.target.value = v;
    S.navDisplay.year = v;
    persistState(); renderNav(); drawRoute(); syncControls();
  });
  /* HQ charge une autre mission pendant que le Route Planner est ouvert : l'année se relit */
  window.addEventListener('storage', e => {
    if (e.key === 'mission_snapshot_v1' || e.key === null) RCU.snap = rcuRead('mission_snapshot_v1');
    if (e.key === 'mission_snapshot_v1' && navIsCalc()) { renderNav(); drawRoute(); syncControls(); }
    if (e.key === KEY_THEATRE) mpTheatreFollow();       /* le Datacard Generator a changé le théâtre */
    if (e.key === KEY_UNITS) mpUnitsFollow();           /* ... ou les unités */
    if (e.key === KEY_NAV) mpNavFollow();               /* ... ou les réglages de cap */
    if (e.key === KEY_SET || e.key === KEY_STATE || e.key === null) rpReloadSoon();       /* ... ou une route (son bloc d'écriture) */
    if (e.key === KEY_LAYERS || e.key === null) rpLayersFollow();       /* ... ou les calques */
  });
  window.addEventListener('focus', rpCatchUp);
  document.addEventListener('focusout', () => { if (RLD.wait) setTimeout(() => { if (RLD.wait && !rpBusy()) rpReload(); }, 60); });
  $('route-name').addEventListener('input', e => { S.name = e.target.value; persistState(); routesRender(); });
  routesBind();
  $('panel').addEventListener('focusin', ev => {
    const el = ev.target;
    if (el && /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName)) revealPanelField(el);
  });
  bindNavTimes();
  const pts = $('pts');
  pts.addEventListener('input', ev => onRowInput(ev, 'wp'));
  pts.addEventListener('change', ev => onRowChange(ev, 'wp'));
  pts.addEventListener('click', ev => onRowClick(ev, 'wp'));
  const refs = $('refs');
  refs.addEventListener('input', ev => onRowInput(ev, 'ref'));
  refs.addEventListener('change', ev => onRowChange(ev, 'ref'));
  refs.addEventListener('click', ev => onRowClick(ev, 'ref'));
  pts.addEventListener('change', ev => onPosChange(ev, 'wp'));
  refs.addEventListener('change', ev => onPosChange(ev, 'ref'));
  bindPosRefusals(pts, 'wp');
  bindPosRefusals(refs, 'ref');
  $('btn-add-wp').addEventListener('click', addPointFromButton);
  $('btn-add-ref').addEventListener('click', addRefFromButton);

  const fileOpen = $('file-open');
  mnBind();
  $('btn-open').addEventListener('click', ev => { if (rpProfileMM()) impPickFile(ev.currentTarget); else workOpen(); });       // le profil Mission Map n'a pas de shell : « Ouvrir » reste le sélecteur d'une route ou de calques
  $('imp-route-file').addEventListener('click', ev => impPickFile(ev.currentTarget, 'route'));
  $('imp-layers-file').addEventListener('click', ev => impPickFile(ev.currentTarget, 'layers'));
  $('imp-route-multi').addEventListener('click', ev => impOpen({ opener: ev.currentTarget }));
  /* la sélection est remise à zéro après lecture : choisir deux fois le même fichier le relit */
  fileOpen.addEventListener('change', () => { const f = fileOpen.files && fileOpen.files[0], what = impPickWhat; impPickWhat = ''; if (f) openRouteFile(f, what); fileOpen.value = ''; });
  $('btn-save').addEventListener('click', workSave);
  $('btn-export-menu').addEventListener('click', ev => exportMenuToggle(ev.currentTarget));
  $('btn-export-menu').addEventListener('keydown', e => { if (e.key === 'ArrowDown' && !MN.cur) { e.preventDefault(); exportMenuToggle(e.currentTarget); } });
  /* Ctrl+S (Cmd+S) : le geste du bouton « Sauvegarder », sauf fenêtre ou menu ouvert */
  document.addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
      e.preventDefault();
      if (uiModalsOpen().length || RT_MODALS.some(rtVisible) || MN.cur || DSP.open || TBM.cur) return;
      lqClose();       /* une fenêtre s'ouvre */
      workSave();
    }
  });
  ['rt-open-backdrop', 'rt-open-close', 'rt-open-cancel'].forEach(id => $(id).addEventListener('click', () => rtHide('rt-open-modal')));
  ['rt-export-backdrop', 'rt-export-close', 'rt-export-cancel'].forEach(id => $(id).addEventListener('click', () => rtHide('rt-export-modal')));
  $('rt-theatre').addEventListener('change', e => { if (hasRouteTool(e.target.value)) RT.theatre = e.target.value; });
  $('rt-routes').addEventListener('change', e => { const k = parseInt(e.target.value, 10); if (k >= 0 && k < RT.routes.length) RT.sel = k; });
  $('rt-open-go').addEventListener('click', rtOpenGo);
  /* les calques CombatFlite : la section du panneau, les fenêtres d'import et d'export */
  $('layers-list').addEventListener('change', ev => {
    const l = ev.target.dataset.act === 'vis' ? cfLayerOfRow(ev.target) : null;
    if (!l) return;
    l.visible = ev.target.checked;
    persistLayers();
    drawLayers();
    drAfterLayers();
  });
  $('layers-list').addEventListener('click', ev => {
    const r = ev.target.closest('button[data-act="reload"]');
    if (r) { bgReload(); return; }
    const b = ev.target.closest('button[data-act="del"]');
    const l = b ? cfLayerOfRow(b) : null;
    if (l) removeLayer(l);
  });
  $('btn-layers-clear').addEventListener('click', removeAllLayers);
  ['cf-import-backdrop', 'cf-import-close', 'cf-import-cancel'].forEach(id => $(id).addEventListener('click', () => rtHide('cf-import-modal')));
  $('cf-import-go').addEventListener('click', cfImportGo);
  $('cf-import-list').addEventListener('change', ev => {
    const i = parseInt(ev.target.dataset.i, 10);
    if (i >= 0 && i < CFI.checked.length) CFI.checked[i] = ev.target.checked;
  });
  ficheBind();
  const fileRt = $('file-rt');
  $('rt-add').addEventListener('click', () => { fileRt.value = ''; fileRt.click(); });
  fileRt.addEventListener('change', () => { if (fileRt.files && fileRt.files[0]) rtExportAdd(fileRt.files[0]); });
  $('rt-new').addEventListener('click', rtExportNew);
  document.addEventListener('keydown', ev => {
    if (ev.key === 'Escape' && RT_MODALS.some(rtVisible)) { ev.preventDefault(); rtCloseAll(); }
    else rtTrap(ev);
  });
  $('btn-clear').addEventListener('click', ev => openClearModal(ev.currentTarget));
  clrBind();
  expBind();
  bndBind();
  $('theme').addEventListener('change', e => { applyTheme(e.target.value, true); drawRoute(); });
  $('btn-lang').addEventListener('click', () => setLang(CURRENT_LANG === 'fr' ? 'en' : 'fr'));
  initScrollBar(document.querySelector('.toolbar'));

  /* Le shell règle le thème en posant body[data-theme] : suivre sans réécrire la clé, et recolorer la route */
  new MutationObserver(() => {
    const sl = $('theme');
    const cur = document.body.dataset.theme;
    if (sl && cur && sl.value !== cur && THEME_IDS.indexOf(cur) !== -1) sl.value = cur;
    rpTitlesSync();
    drawRoute();
    drawRefs();
  }).observe(document.body, { attributes: true, attributeFilter: ['data-theme'] });

  /* De retour en ligne : retenter le fond choisi */
  window.addEventListener('online', () => { if (inFallback) setBase(); });
}

/* ============= DÉMARRAGE ============= */
@@TBM_JS@@

function init() {
  initLang();
  applyTheme(loadTheme(), false);
  applyI18nStatic();
  updateFlagButton();
  TBM.cfg = { others: () => { mnClose(false); }, trig: MENU_TRIG, short: (sel, o) => sel.id === 'theatre' && uiBarCompact() ? (TH_SHORT[CURRENT_LANG] || {})[o.value] : '' };       /* ce que ce module ajoute à la liste commune */
  initToolbarMenus([['theatre', () => t('tb.theatre'), undefined, true], ['theme', () => t('tb.theme.tip')], ['rt-theatre', () => t('tb.theatre'), 'sheet'], ['route-list', () => t('rs.list'), 'sheet']]);   /* les listes de la barre au thème de l'interface ; la liste des routes, de la ligne de sélection */
  initFormMenus(sel => (sel.dataset.k === 'altRef' ? t('th.ref') : sel.dataset.lbl ? t(sel.dataset.lbl) : (sel.getAttribute('aria-label') || '')));   /* les listes des formulaires */
  impSetup({ lang: () => CURRENT_LANG, before: rpImportBefore, onImported: rpImported, toast: msg => showToast('\u26a0 ' + msg, { type: 'err' }) });      /* la fenêtre d'import commune */
  loadState();
  { const k = mpNavRead(); if (k) S.navDisplay = k; }       /* les réglages de cap communs : pris s'ils existent, écrits sinon (persistState, plus bas) */
  try { gsMigrate((r, th) => gsPackRoute(r, th, S.groundSpeed)); } catch (e) { /* la fiche des groupes est facultative */ }      /* la fiche naît ici si le Flight Configurator ne l'a pas fait avant */
  loadLayers();
  loadDisplay();
  createMap();
  bindEvents();
  rpFoldInit();
  drInit();
  spInit();
  colsInit({ app: $('app'), left: $('panel'), right: document.querySelector('.mapwrap'), key: 'rp_cols_v1', def: 440, onWidth: rpColsWidth });       /* la poignée entre le panneau et la carte (bloc commun cols_block.py) */
  rpTabsInit();
  renderAll();
  adoptNotice(gsAdoptRoutes({}));      /* les routes que des groupes de la fiche portent déjà, avant le cadrage */
  drawLayers();
  frameRoute();
  setBase();
  syncPlaces();
  syncAirfields();
  syncRelief();
  syncTowns();
  { const k = mpTheatreRead(); if (k) mpTheatreFollow(); else mpTheatreWrite(S.theatre); }       /* le théâtre partagé : pris s'il diffère, sinon écrit */
  { const u = mpUnitsRead(); if (u) mpUnitsFollow(); else mpUnitsWrite(); }       /* les unités partagées : prises si elles diffèrent, sinon écrites */
  mlSetup({ lang: () => CURRENT_LANG, read: rpMissionLine, theatreName: id => THEATRES.some(x => x.id === id) ? t('th.' + id) : String(id), onLayout: () => { spSync(); spResize(); } });       /* la ligne de la mission d'HQ (bloc commun) : ce que le module en prend ; le contenu change de hauteur quand elle paraît */
  persistState();
  rcuMark();
  DEP.on = true;       /* à partir d'ici, un départ déplacé est le fait d'un geste, et se dit */
  bgLoad();       /* le calque Battleground du serveur, s'il est offert par le shell (sans toast) ; il se recharge, de même, à chaque réaffichage du Route Planner (mpOnShow) */
  /* Les polices embarquées servent au canevas : redessiner la grille une fois chargées */
  if (document.fonts && document.fonts.load) {
    Promise.all([
      document.fonts.load("700 15px 'Stardos Stencil'"),
      document.fonts.load("700 11px 'Oswald'"),
      document.fonts.load("500 11px 'Oswald'"),
      document.fonts.load("400 11px 'Roboto Mono'")       /* l'heure sous un point : la pose des noms la mesure */
    ]).then(() => document.fonts.ready).then(() => { scheduleGrid(); twWidths.clear(); syncTowns(); }).catch(() => {});
  }
  window.__RP = { map: map, get decorGroup() { return decorGroup; }, timing: timing, get S() { return S; }, drawGrid: drawGrid, setBase: setBase, get baseLayers() { return baseLayers; }, get inFallback() { return inFallback; },
    get placesLayer() { return placesLayer; }, get reliefLayer() { return RE.layer; }, reliefAltAt: reliefAltAt, get airfieldLayer() { return afLayer; }, get tapMode() { return tapMode; },
    get townsLayer() { return twLayer; }, townsReport: townsReport, get search() { return SR; },
    get layers() { return CF_LAYERS; }, get layersGroup() { return cfGroup; }, get thr() { return THR; }, get prof() { return PROF; }, thrCalc: thrCalc, thrProbe: thrProbe, thrRank: thrRank, thrTop: thrTop, thrH: thrH, get routes() { syncActive(); return RSET; }, get othersGroup() { return othersGroup; }, get draw() { return DR; }, get split() { return SP; }, get ruler() { return RL; } };
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
else init();

"""

# ============================================================
# ASSEMBLAGE
# ============================================================
def _profile_inputs(profile, out_path, add_css, add_js, title):
    """Les options du profil, contrôlées avant tout calcul et tout fichier : (css, js) = les textes des fichiers --add-css et --add-js, dans l'ordre donné."""
    if profile is None:
        for _o, _v in (('--out', out_path), ('--add-css', add_css), ('--add-js', add_js), ('--title', title)):
            if _v is not None and _v != []:
                raise SystemExit(f"[ERREUR] {_o} ne s'emploie qu'avec --profile — rien d'écrit")
        return [], []
    if profile not in PROFILES:
        raise SystemExit(f"[ERREUR] profil inconnu : « {profile} » (profils : {', '.join(PROFILES)}) — rien d'écrit")
    if out_path is None or out_path == '':
        raise SystemExit("[ERREUR] --profile exige --out <fichier> : le profil ne s'écrit jamais à la place de dist/dcs_route_planner.html — rien d'écrit")
    for _o, _v in (('--title', title), ('--add-css', add_css), ('--add-js', add_js)):
        if _v == '' or (isinstance(_v, list) and '' in _v):
            raise SystemExit(f"[ERREUR] {_o} : valeur vide — rien d'écrit")
    if title is not None and ('<' in title or '>' in title):
        raise SystemExit("[ERREUR] --title ne peut contenir ni « < » ni « > » — rien d'écrit")
    _dist = os.path.realpath(os.path.join(HERE, 'dist'))
    _out = os.path.realpath(out_path)
    if _out == _dist or _out.startswith(_dist + os.sep):
        raise SystemExit(f"[ERREUR] --out ne peut pas désigner un fichier sous dist/ ({out_path}) : le shell embarque le Route Planner de dist/ à l'octet — rien d'écrit")
    if os.path.isdir(_out):
        raise SystemExit(f"[ERREUR] --out désigne un dossier ({out_path}), pas un fichier — rien d'écrit")
    texts = {'css': [], 'js': []}
    for kind, files, closings in (('css', add_css, ('</style', '<!--')), ('js', add_js, ('<!--', '<script', '</script'))):
        for f in files:
            try:
                with open(f, encoding='utf-8-sig', newline='') as fh:       # utf-8-sig : un BOM ne reste pas dans la feuille (il rendrait invalide sa première règle)
                    txt = fh.read()
            except (OSError, UnicodeDecodeError) as e:
                raise SystemExit(f"[ERREUR] --add-{kind} {f} : illisible ({e}) — rien d'écrit")
            for closing in closings:
                if closing in txt.lower():
                    raise SystemExit(f"[ERREUR] --add-{kind} {f} : contient « {closing} », impossible à embarquer en ligne — rien d'écrit")
            texts[kind].append(txt)
    return texts['css'], texts['js']


# Archives : le panneau en formulaire (ui_block.archives_form_css) ; ici ce qui est propre au Route Planner (@E : le panneau). La carte, ses commandes et la largeur du panneau ne bougent pas.
ARCHIVES_RP_FORM_CSS = r"""/* ============ ARCHIVES : le Route Planner ============ */
@E .rs-pick-sel { border: 1px solid var(--ar-encre) !important; font: 700 16px/1.2 var(--ar-type) !important; }
@E :is(.rs-sq, .rs-btns .tb-btn):not(:hover, :focus-visible) { background: none !important; }
@E :is(.rs-sq, .rs-btns .tb-btn) { border: 1px solid var(--ar-encre) !important; }
@E :is(.rs-groups b, .rs-groups em) { font: 400 13px/1.3 var(--ar-type) !important; letter-spacing: 0 !important; text-transform: none !important; }
@E .pt-row.pts input.in[data-k="name"] { padding-left: 3px !important; padding-right: 3px !important; }       /* un nom de onze caractères tient dans sa case */
/* le numéro engendré s'efface devant la lettre ; le résumé d'une section ne passe pas sous l'icône « Tout replier » */
@E .ed-title::before { content: none !important; }
@E .ed-head.ui-fold-head.ui-fa-on { padding-right: 60px !important; }
@E :where(.wp-time, .rs-head small, .rs-btns .tb-btn, .rt-row .rt-two small) { font-size: 12px !important; }       /* rien sous 12 px (I3) ; :where : une règle du formulaire qui donne une taille garde la main */
@E .sheet :is(button, input, textarea, select, .tbm-trigger, summary):focus-visible { outline-color: #1b1a17 !important; }       /* le nav log est un document, sur papier clair dans les deux thèmes */
"""


def build(profile=None, out_path=None, add_css=(), add_js=(), title=None):
    """Sans argument : la page normale, dist/dcs_route_planner.html (garde du module seul en tête du <body>), exactement comme avant.
    profile (l'un de PROFILES) : la page du profil dans out_path (jamais sous dist/), sans la garde, avec window.RPMM ; add_css / add_js (listes de fichiers) et title ne s'emploient qu'avec un profil."""
    add_css, add_js = list(add_css or []), list(add_js or [])
    css_texts, js_texts = _profile_inputs(profile, out_path, add_css, add_js, title)
    out_path = OUT_PATH if profile is None else out_path
    towns_js = json.dumps(TW['theatres'], ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    js = JS.replace('__AF_NO_STANDS__', json.dumps(AF_NO_STANDS, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')).replace('__TOWNS__', towns_js)
    js = js.replace('@@PROJECTION_BLOCK@@\n', build_projection_block()).replace('@@GEO_BLOCK@@\n', GEO_BLOCK).replace('@@ROUTE_TIMING_BLOCK@@\n', build_route_timing_block()).replace('@@ROUTE_TURNS_BLOCK@@\n', build_route_turns_block()).replace('@@ROUTE_FREEHAND_BLOCK@@\n', build_route_freehand_block()).replace('@@READNUM_BLOCK@@\n', READNUM_BLOCK).replace('@@MAGVAR_BLOCK@@\n', build_magvar_block()).replace('@@DISS_BLOCK@@\n', build_diss_block()).replace('@@PUBLIC_HOST_BLOCK@@\n', build_public_host_block()).replace('@@ROUTE_PACK_BLOCK@@\n', build_route_pack_block()).replace('@@ROUTE_THEATRE_BLOCK@@\n', build_route_theatre_block()).replace('@@ROUTE_WRITE_BLOCK@@\n', build_route_write_block()).replace('@@GROUP_STORE_BLOCK@@\n', build_group_store_block()).replace('@@AIRFIELDS_BLOCK@@\n', build_airfields_block()).replace('@@RADIO_BLOCK@@\n', build_radio_block()).replace('@@RADIO_BANDS_BLOCK@@\n', build_radio_bands_block()).replace('@@AIRCRAFT_TYPES_BLOCK@@\n', build_aircraft_types_block()).replace('@@IMPORT_BLOCK@@\n', build_work_part_block() + build_import_block() + build_mission_line_block()).replace('@@MESSAGES_BLOCK@@\n', build_messages_block() + build_ui_block() + build_cols_block() + build_pe_block())
    js = js.replace('@@TBM_JS@@\n', build_tbm_block()).replace('@@SYMBOL_SILHOUETTES_BLOCK@@\n', build_symbol_silhouettes_block())
    js = js.replace('@@RELIEF_PNG_BLOCK@@\n', build_relief_png_block()).replace('@@THREATS_BLOCK@@\n', threats_block.build_block()).replace('@@COAST_BLOCK@@\n', build_coast_block())
    if '@@' in js:
        raise SystemExit("[ERREUR] Marqueur @@ non remplacé dans le script")
    if build_work_part_block() + build_import_block() not in js:
        raise SystemExit("[ERREUR] Route Planner : le bloc de lecture d'une sauvegarde et le bloc d'import ne sont pas embarqués tels quels")
    if profile is not None:
        _mm_version = f'MP-V{SUITE_VERSION}+{DEV_BUILD}' if DEV_BUILD > 0 else f'MP-V{SUITE_VERSION}'
        js += PROFILE_MM_JS.replace('@@VERSION@@', json.dumps(_mm_version))
    lib = A['lib_leaflet']
    if '</script' in lib.lower():
        raise SystemExit("[ERREUR] Leaflet contient </script : impossible de l'embarquer en ligne")
    lib_ms = A['lib_milsymbol']
    if hashlib.sha256(lib_ms.encode('utf-8')).hexdigest() != MILSYMBOL_SHA256:
        raise SystemExit("[ERREUR] lib_milsymbol : le sha256 ne correspond pas à milsymbol_rp.min.js")
    if '</script' in lib_ms.lower():
        raise SystemExit("[ERREUR] milsymbol contient </script : impossible de l'embarquer en ligne")
    if not lib_ms.startswith('/*! milsymbol 3.0.5'):
        raise SystemExit("[ERREUR] lib_milsymbol : la mention de licence MIT n'est plus en tête")

    if profile is None:
        html = HTML.replace('<body data-theme="cw-nato">\n', '<body data-theme="cw-nato">\n' + SHELL_ONLY_TAG, 1)
    else:      # le profil s'ouvre seul : pas de garde du module seul
        html = HTML.replace('<body data-theme="cw-nato">\n', f'<body data-theme="cw-nato" data-profile="{profile}">\n', 1)
    html = brand_tab_icons(html)
    html = add_tab_bar_icons(html, 'rp')
    html = html.replace('__CSS__', CSS.replace('@@MESSAGES_CSS@@\n', build_messages_css() + build_ui_css()).replace('@@TBM_CSS@@\n', build_tbm_css()) + build_import_css() + build_mission_line_css() + build_cols_css() + build_pe_css() + threats_block.CSS + CONTRAST_CSS + build_charte_css() + cartes_panel_css() + cartes_doc_css(['.leaflet-pane', '.sheet', '.rt-panel', '.cf-popup .leaflet-popup-content-wrapper', '.cf-popup .leaflet-popup-tip'], herite='color: var(--paper); font-family: var(--f-ui);') + archives_form_css('#panel', propre=ARCHIVES_RP_FORM_CSS, empilee=True))
    html = html.replace('__IMPORT_HTML__\n', build_import_html())
    html = html.replace('__LIB_LEAFLET_CSS__', A['lib_leaflet_css'])
    html = html.replace('__LIB_LEAFLET__', lib)
    html = html.replace('__LIB_MILSYMBOL__', lib_ms)
    lib_h2c = A['lib_html2canvas']
    if '</script' in lib_h2c.lower():
        raise SystemExit("[ERREUR] html2canvas contient </script : impossible de l'embarquer en ligne")
    html = html.replace('__LIB_HTML2CANVAS__', lib_h2c)
    lib_zip = A['lib_jszip']
    if '</script' in lib_zip.lower() or not lib_zip.startswith('/*!\n\nJSZip v3.10.1'):
        raise SystemExit("[ERREUR] JSZip : la bibliothèque attendue (v3.10.1, sans </script) n'est pas celle d'assets.json")
    html = html.replace('__LIB_JSZIP__', lib_zip)
    html = html.replace('__APP_JS__', js)
    html = html.replace('__APP_VERSION__', SUITE_VERSION)
    _head_end = '</script>\n</head>\n<body data-theme="cw-nato"'
    if profile is not None:
        if html.count(_head_end) != 1:
            raise SystemExit("[ERREUR] profil : la fin du <head> n'est pas où le profil l'attend")
        html = html.replace(_head_end, f'</script>\n<script data-profile="{profile}">' + PROFILE_MM_STORAGE_JS.replace("const PFX = 'mm.'", f"const PFX = '{PROFILE_PREFIX[profile]}'") + f'</script>\n<style data-profile="{profile}">\n' + PROFILE_MM_CSS + '</style>\n</head>\n<body data-theme="cw-nato"', 1)
    # Le fond papier : les cinq textes, inertes, posés en dernier (aucun remplacement ne passe plus sur eux)
    for _k, _mark, _sha in MAP_LIBS:
        _txt = A[_k]
        if hashlib.sha256(_txt.encode('utf-8')).hexdigest() != _sha:
            raise SystemExit(f"[ERREUR] {_k} : le sha256 ne correspond pas au fichier npm (tools/gen_map_libs.py)")
        if '</script' in _txt.lower() or '<!--' in _txt or '\r' in _txt or '\0' in _txt:
            raise SystemExit(f"[ERREUR] {_k} : texte impossible à embarquer à l'octet dans un <script type=\"text/plain\">")
        if html.count(_mark) != 1:
            raise SystemExit(f"[ERREUR] marqueur {_mark} absent ou en double")
        html = html.replace(_mark, _txt)

    # Contrôles de construction
    ui_verify(html)
    ui_verify_bar(html)
    cols_verify(html)
    pe_verify(html)
    diss_verify(js, 'Route Planner')
    if len(re.findall(r'data-diss="(?:on|off)"', html)) != 2 or len(re.findall(r"'nav\.diss\.theatre': '", js)) != 2 or 'diss: DISP.diss' not in js or 'diss: false' not in js:
        raise SystemExit("[ERREUR] Route Planner : le réglage DISS-15 (boutons Masquer / Afficher, libellés FR et EN, rp_display_v1.diss) n'est pas complet")
    print("[OK] Route Planner : réglage DISS-15 (Masquer / Afficher, libellés FR et EN, gardé dans rp_display_v1)")
    # Le relief de DCS : la table des théâtres, le panneau, la ligne du menu (la première, sans sous-titre) et ses textes FR et EN, le réglage d'écran
    if ("const RELIEF_THEATRES = ['Caucasus', 'GermanyCW', 'Syria'];" not in js or "reliefPane.style.zIndex = 250;" not in js
            or "{ g: '', k: 'relief', l: 'dsp.relief' }," not in js or "relief: DISP.relief, threats: DISP.threats, profile: DISP.profile, profFold: DISP.profFold, legFold: DISP.legFold, thrStep: DISP.thrStep, bandScale: DISP.bandScale, bgInt: DISP.bgInt })" not in js or '|| !!DISP.relief || !DISP.threats || !!DISP.profile;' not in js
            or len(re.findall(r"'attr\.relief': '", js)) != 2 or len(re.findall(r"'relief\.err\.(?:net|fmt)': '\u26a0 ", js)) != 4
            or js.index("{ g: '', k: 'relief'") > js.index("{ g: '', k: 'threats'") or js.index("{ g: '', k: 'threats'") > js.index("{ g: '', k: 'profile'") or js.index("{ g: '', k: 'profile'") > js.index("{ g: 'mission', k: 'routes'")
            or "async function reliefPng(buf) {" not in js or "createImageBitmap" in js or "getImageData" in js or "j.tileSize !== 256" not in js
            or "el.id === 'rp-alt' || el.id === 'rp-alt-x'" not in js or "const RELIEF_DWELL = 150;" not in js
            or "function cfReading() { return tapMode === 'read' && !reliefLive(); }" not in js or "function reliefLiveSync() {" not in js or js.count('reliefLiveSync();') != 2):
        raise SystemExit("[ERREUR] Route Planner : la case Relief (théâtres, panneau, ligne du menu, textes FR et EN, rp_display_v1) n'est pas complète")
    print("[OK] Route Planner : case Relief (trois théâtres, panneau 250, première ligne du menu, textes FR et EN, gardée dans rp_display_v1)")
    mission_line_verify(html, 'rpMissionLine', 'navYear(', 2)
    # Le pane des aérodromes est au-dessus de celui des calques CombatFlite (en mode Lire, un aérodrome dans une zone ouvre sa fiche) et sous la route (overlayPane, 400)
    _zl = re.search(r'const LAYERS_Z = (\d+);', html)
    _za = re.search(r"map\.createPane\('airfields'\)\.style\.zIndex = (\d+);", html)
    if not (_zl and _za and int(_zl.group(1)) < int(_za.group(1)) < 400):
        raise SystemExit("[ERREUR] le pane « airfields » doit être au-dessus de « layers » (LAYERS_Z) et sous la route (400)")
    # Les imports de la section Route et de la section Calques (FR et EN) : une route d'un fichier, des routes d'un autre outil, des calques CombatFlite
    for _k in ("'fx.route': 'Importer une route…'", "'fx.route': 'Import a route…'", "'fx.layers': 'Importer des calques…'", "'fx.layers': 'Import layers…'"):
        if _k not in html:
            raise SystemExit("[ERREUR] libellé d'import absent : " + _k)
    left = re.findall(r'__[A-Z0-9_]{4,}__', re.sub(r'<script(?: type="text/plain" id="lib-[a-z-]+")?>.*?</script>', '', html, flags=re.S)[:])
    left = [x for x in left if x not in ('__proto__',)]
    if left:
        raise SystemExit(f"[ERREUR] Marqueurs non remplacés : {sorted(set(left))}")
    if re.search(r'<script[^>]+src=', html, re.I):
        raise SystemExit("[ERREUR] Une balise <script src> subsiste : le fichier doit rester autonome")
    if re.search(r'<link[^>]+rel=["\']?stylesheet', html, re.I):
        raise SystemExit("[ERREUR] Une feuille de style externe subsiste")

    if profile is not None:
        # ce que le profil reçoit de l'appelant, après les contrôles (ce sont des textes à lui) : titre, CSS à la fin du <head>, JS juste avant </body>
        if title is not None:
            _tt = '<title>Route Planner — Mission Plan</title>'
            if html.count(_tt) != 1:
                raise SystemExit("[ERREUR] --title : le <title> n'est plus où le profil l'attend")
            html = html.replace(_tt, '<title>' + html_lib.escape(title) + '</title>', 1)
            # le script de l'App remet le titre à chaque application des textes (applyI18nStatic) : sans ceci, --title ne durerait pas jusqu'à l'ouverture.
            # Posé ici, après tous les remplacements : le même titre dans <title> et dans document.title
            _t = "document.title = 'Route Planner — Mission Plan';"
            _t2 = 'document.title = ' + json.dumps(title, ensure_ascii=False).replace('<', '\\u003c') + ';'
            if html.count(_t) != 1 or js.count(_t) != 1:
                raise SystemExit("[ERREUR] --title : l'affectation de document.title n'est plus là où le profil l'attend")
            html = html.replace(_t, _t2, 1)
            js = js.replace(_t, _t2, 1)
        if css_texts:
            _own_end = '</style>\n</head>\n<body data-theme="cw-nato"'       # la fin du <head> après la feuille du profil : le CSS ajouté vient après elle
            if html.count(_own_end) != 1:
                raise SystemExit("[ERREUR] --add-css : la fin du <head> n'est pas où le profil l'attend")
            html = html.replace(_own_end, '</style>\n<style data-profile-add="css">\n' + '\n'.join(css_texts) + '\n</style>\n</head>\n<body data-theme="cw-nato"', 1)
        if js_texts:
            if not html.endswith('</body>\n</html>\n'):
                raise SystemExit("[ERREUR] profil : la fin du <body> n'est pas où le profil l'attend")
            html = html[:-len('</body>\n</html>\n')] + '<script data-profile-add="js">\n' + '\n'.join(js_texts) + '\n</script>\n</body>\n</html>\n'

    if os.path.dirname(out_path):
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
    node = shutil.which('node')      # syntaxe du script applicatif (et du JS ajouté), si node est disponible

    def node_check(tmp, pieces):
        for _label, _txt in pieces:
            with open(tmp, 'w', encoding='utf-8', newline='') as f:
                f.write(_txt)
            r = subprocess.run([node, '--check', tmp], capture_output=True, text=True)
            if r.returncode != 0:
                raise SystemExit(f"[ERREUR] Syntaxe JS invalide ({_label}) :\n" + r.stderr)

    if profile is None:
        with open(out_path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(html)
        if node:
            tmp = out_path + '.check.js'
            try:
                node_check(tmp, [('script de la page', js)])
            finally:
                if os.path.exists(tmp):
                    os.remove(tmp)
    else:
        # le profil : rien n'est écrit sous le nom de --out tant qu'un contrôle peut échouer ; la page va dans un temporaire à côté, renommé une fois node --check passé, effacé sinon
        part, tmp = out_path + '.part', out_path + '.check.js'
        try:
            with open(part, 'w', encoding='utf-8', newline='\n') as f:
                f.write(html)
            if node:
                node_check(tmp, [('script de la page', js)] + [(f'--add-js {_f}', _t) for _f, _t in zip(add_js, js_texts)])
            os.replace(part, out_path)
        finally:
            for _f in (part, tmp):
                if os.path.exists(_f):
                    os.remove(_f)
    size = os.path.getsize(out_path)
    if profile is None:
        print(f"[OK] {os.path.relpath(out_path, HERE)} — {size / 1024:.0f} Ko — v{SUITE_VERSION}")
    else:
        print(f"[OK] {out_path} — {size / 1024:.0f} Ko — v{SUITE_VERSION} — profil {profile}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Construit le Route Planner : sans option, dist/dcs_route_planner.html ; avec --profile, la page d'un profil dans --out.")
    ap.add_argument('--profile', help="le profil de page (seul : %s) ; exige --out" % ', '.join(PROFILES))
    ap.add_argument('--out', help="le fichier du profil (jamais sous dist/ du dépôt) ; obligatoire avec --profile")
    ap.add_argument('--add-css', action='append', default=[], metavar='FICHIER', help="CSS ajouté à la fin du <head> du profil (répétable, dans l'ordre donné)")
    ap.add_argument('--add-js', action='append', default=[], metavar='FICHIER', help="JS ajouté juste avant </body> du profil, après le script de l'App (répétable, dans l'ordre donné)")
    ap.add_argument('--title', help="remplace le <title> du profil")
    a = ap.parse_args(argv)
    build(profile=a.profile, out_path=a.out, add_css=a.add_css, add_js=a.add_js, title=a.title)


if __name__ == '__main__':
    main()
