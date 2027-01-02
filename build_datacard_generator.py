#!/usr/bin/env python3
"""Build — DCS Datacard Generator.

Produit dist/dcs_datacard_generator.html : un fichier unique, hors ligne, sans
serveur et sans ressource externe. Les polices et les bibliothèques (html2canvas,
JSZip) viennent d'assets.json, à la racine du dépôt ; la déclinaison magnétique (coefficients IGRF 1900–1985 et WMM 1985–2025, comme DCS)
vient des dossiers igrf/ et wmm/ via magvar_block.py ; les projections des théâtres de DCS viennent de projection_block.py ; les faits du jeu sur les aérodromes
(pistes, radios de tour ; pydcs, LGPL-3.0) viennent d'airfield_facts.json, que export_airfield_facts.py écrit (le build n'a jamais besoin de pydcs).

Usage : python3 build_datacard_generator.py
"""

import json
import os
import re
import shutil
import subprocess
import sys

from version_block import SUITE_VERSION
from magvar_block import build_block as build_magvar_block
from radio_bands_block import build_block as build_radio_bands_block
from radio_block import build_block as build_radio_block
from projection_block import build_block as build_projection_block
from diss_block import build_block as build_diss_block, verify as diss_verify
from group_store_block import build_block as build_group_store_block
from inscrits_block import build_block as build_inscrits_block, build_css as build_inscrits_css, verify as inscrits_verify
from airfields_block import build_block as build_airfields_block
from route_pack_block import build_block as build_route_pack_block
from route_theatre_block import build_block as build_route_theatre_block
from route_write_block import build_block as build_route_write_block
from route_timing_block import build_block as build_route_timing_block
from payload_block import build_block as build_payload_block
from aircraft_types_block import build_block as build_aircraft_types_block
from import_block import build_block as build_import_block, build_css as build_import_css, build_html as build_import_html
from work_part_block import build_block as build_work_part_block
from messages_block import build_block as build_messages_block, build_css as build_messages_css
from mission_line_block import build_block as build_mission_line_block, build_css as build_mission_line_css, verify as mission_line_verify
from metar_block import build_block as build_metar_block, build_css as build_metar_css, verify as metar_verify
from ui_block import build_tbm_css, build_tbm_block, build_block as build_ui_block, build_css as build_ui_css, build_charte_css, cartes_panel_css, archives_form_css, verify as ui_verify, verify_bar as ui_verify_bar
from cols_block import build_block as build_cols_block, build_css as build_cols_css, verify as cols_verify
from point_entry_block import build_block as build_pe_block, build_css as build_pe_css, verify as pe_verify
from shell_only_block import build_block as build_shell_only_block
from apercu_zoom_block import build_block as build_az_block, build_css as build_az_css, verify as az_verify
from brand_block import add_tab_icons as brand_tab_icons
from airfield_tables import airfield_facts, airfield_icao
from tab_icons_block import add_tab_bar_icons
# La garde du module seul : premier élément du <body> (build_mission_plan.py la vérifie dans le dist/)
SHELL_ONLY_TAG = '<script data-lang-key="lang_v1">\n' + build_shell_only_block() + '</script>\n'

CONTRAST_CSS = r"""
/* MP-20 begin */
/* Contrastes (texte sous 18 px, 4,5 : 1 au moins) : couleur du texte seule, la palette commune ne bouge pas. */
:where(body[data-theme="cw-nato"]) .cr-tag.linked { color: #c49037; }
/* MP-20 end */
"""

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_PATH = os.path.join(HERE, 'dist', 'dcs_datacard_generator.html')
ASSETS_PATH = os.path.join(HERE, 'assets.json')


BEACONS_PATH = os.path.join(HERE, 'airfield_beacons.json')
# Les types de balise que le bloc « Balises — terrains » sait écrire (tools/gen_airfield_beacons.py, même liste)
BEACON_TYPES = ['HOMER', 'AIRPORT_HOMER', 'AIRPORT_HOMER_WITH_MARKER', 'ILS_FAR_HOMER', 'ILS_NEAR_HOMER', 'RSBN', 'PRMG_LOCALIZER', 'PRMG_GLIDESLOPE',
                'TACAN', 'AIRPORT_TACAN', 'VOR', 'VOR_DME', 'DME', 'VORTAC', 'ILS_LOCALIZER', 'ILS_GLIDESLOPE']


def airfield_beacons(facts):
    """Les balises radio des aérodromes (airfield_beacons.json, format dcs-airfield-beacons-v1, tools/gen_airfield_beacons.py, d'après DCS Airfield Charts) :
    { théâtre: { nom: [ [type, indicatif, fréquence Hz | null, canal | null, piste | null], … ] } }, vérifiées contre les faits du jeu (facts = airfield_facts()) :
    chaque théâtre et chaque nom sont dans airfield_facts.json, chaque type est connu, chaque valeur a son type."""
    if not os.path.isfile(BEACONS_PATH):
        raise SystemExit(f"[ERREUR] Entrée manquante : {BEACONS_PATH} (airfield_beacons.json attendu à la racine du dépôt)")
    with open(BEACONS_PATH, encoding='utf-8') as f:
        d = json.load(f)
    if (not isinstance(d, dict) or d.get('format') != 'dcs-airfield-beacons-v1' or not isinstance(d.get('theatres'), dict)
            or not isinstance(d.get('source'), dict) or not isinstance(d['source'].get('repo'), str) or not re.fullmatch(r'[0-9a-f]{40}', str(d['source'].get('commit')))):
        raise SystemExit("[ERREUR] airfield_beacons.json : le format doit être « dcs-airfield-beacons-v1 » avec une source (repo, commit) et une table « theatres »")

    def is_int(v):
        return isinstance(v, int) and not isinstance(v, bool)
    for th, table in d['theatres'].items():
        if th not in facts:
            raise SystemExit(f"[ERREUR] airfield_beacons.json : le théâtre « {th} » n'est pas dans airfield_facts.json")
        if not isinstance(table, dict):
            raise SystemExit(f"[ERREUR] airfield_beacons.json : la table de {th} est illisible")
        names = {a[0] for a in facts[th]}
        for name, rows in table.items():
            if name not in names:
                raise SystemExit(f"[ERREUR] airfield_beacons.json : {th} : « {name} » n'est pas un aérodrome de ce théâtre dans airfield_facts.json")
            if not isinstance(rows, list) or not rows:
                raise SystemExit(f"[ERREUR] airfield_beacons.json : {th} : « {name} » : la liste des balises est illisible")
            for b in rows:
                ok = (isinstance(b, list) and len(b) == 5 and b[0] in BEACON_TYPES and isinstance(b[1], str)
                      and (b[2] is None or (is_int(b[2]) and b[2] > 0)) and (b[3] is None or (is_int(b[3]) and b[3] >= 0)) and (b[4] is None or isinstance(b[4], str)))
                if not ok:
                    raise SystemExit(f"[ERREUR] airfield_beacons.json : {th} : « {name} » : balise illisible : {b!r}")
    return d['theatres']


# Le seul type volable sans pylône dans data/aircraft_pylons.json (un avion d'entraînement sans emport) : sa table de pylônes n'a pas d'entrée.
NO_PYLON_TYPES = ['TF-51D']


def dg_tables():
    """Les tables que payload_block.py lit (WEAPON_NAMES, AIRCRAFT_PYLONS, AIRCRAFT_LIMITS) et celle des masses à vide (AIRCRAFT_MASSES, pour le poids au décollage), tirées de data/*.json, les mêmes fichiers que ceux du
    Flight Configurator, et réduites aux types du Flight Configurator (PAYLOAD_TYPES de payload_block.py), sauf les masses de toutes les armes du fichier des pylônes : rien n'est recopié à la main. Les index de
    pylônes sont renumérotés sur les seuls CLSID gardés ; le nom d'une arme est celui du fichier. Un CLSID d'un type du
    Flight Configurator sans nom est noté au build ([NOTE]) et s'affiche par son CLSID."""
    types = json.loads(re.search(r"const PAYLOAD_TYPES = (\[.*?\]);", build_payload_block()).group(1).replace("'", '"'))
    with open(os.path.join(HERE, 'data', 'aircraft_pylons.json'), encoding='utf-8') as f:
        pyl = json.load(f)
    with open(os.path.join(HERE, 'data', 'weapon_names.json'), encoding='utf-8') as f:
        names = json.load(f)
    with open(os.path.join(HERE, 'data', 'aircraft_limits.json'), encoding='utf-8') as f:
        lim = json.load(f)
    with open(os.path.join(HERE, 'data', 'aircraft_masses.json'), encoding='utf-8') as f:
        masses = json.load(f)
    orig = {c: i for i, c in enumerate(pyl['clsids'])}
    idx = {}
    kept_types = {}
    for ty in types:
        if (ty not in pyl['types'] and ty not in NO_PYLON_TYPES) or ty not in lim or ty not in masses:
            raise SystemExit("[ERREUR] Type du Flight Configurator absent des tables de data/ : " + ty)
        if ty in NO_PYLON_TYPES and ty in pyl['types']:
            raise SystemExit("[ERREUR] Le type " + ty + " est dans NO_PYLON_TYPES (sans pylône) mais data/aircraft_pylons.json lui en donne")
        if ty in NO_PYLON_TYPES:
            continue       # sans pylône : aucune entrée (payloadPylons rend null), ni emport ni arme ; la masse et le carburant restent
        kept_types[ty] = {}
        for n, lst in pyl['types'][ty].items():
            kept_types[ty][n] = [idx.setdefault(pyl['clsids'][i], len(idx)) for i in lst]
    clsids = [c for c, _ in sorted(idx.items(), key=lambda kv: kv[1])]
    nameless = [c for c in clsids if c not in names]
    if nameless:
        # Comme Mission Tools : une arme sans nom s'affiche par son CLSID ; le build le note et continue
        print("  [NOTE] %d CLSID sans nom dans data/weapon_names.json, affichés par leur CLSID : %s" % (len(set(nameless)), ", ".join(sorted(set(nameless)))))
    # Les CLSID gardés d'abord (leurs index sont ceux des listes de pylônes), puis tous les autres du fichier : seule leur masse sert (payloadWeaponMass), pour qu'une arme pèse au Datacard Generator comme au Flight Configurator
    all_clsids = clsids + [c for c in pyl['clsids'] if c not in idx]
    # Les noms de station (stationLabel) des types gardés ; `offMenu` ne sert pas ici (les listes de pylônes l'ont déjà écarté)
    labels = {ty: pyl['labels'][ty] for ty in kept_types if ty in pyl.get('labels', {})}
    pylons = {'clsids': all_clsids, 'weights': [pyl['weights'][orig[c]] for c in all_clsids], 'labels': labels, 'types': kept_types}
    dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(',', ':'))
    out = (dump({c: names[c] for c in sorted(clsids) if c in names}), dump(pylons), dump({ty: lim[ty] for ty in types}), dump({ty: masses[ty] for ty in types}))
    assert all('</script' not in x.lower() for x in out)
    return out

REQUIRED_ASSETS = ['STARDOS_400', 'STARDOS_700', 'OSWALD_500', 'OSWALD_700', 'ROBOTO_MONO_400', 'lib_html2canvas', 'lib_jszip', 'B612_400', 'B612_700', 'B612_MONO_400', 'BARLOW_COND_500', 'BARLOW_COND_600']

if not os.path.isfile(ASSETS_PATH):
    raise SystemExit(f"[ERREUR] Entrée manquante : {ASSETS_PATH} (assets.json attendu à la racine du dépôt)")
with open(ASSETS_PATH, encoding='utf-8') as f:
    A = json.load(f)
for _k in REQUIRED_ASSETS:
    if _k not in A or not A[_k]:
        raise SystemExit(f"[ERREUR] Entrée manquante dans assets.json : {_k}")

CSS = r"""
/* ============================================
   DATACARD GENERATOR — chrome de l'éditeur + datacard
   Monofichier, hors ligne, polices embarquées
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
  --mp-accent: #a3a0e0;
  --f-stencil: 'Stardos Stencil', 'Impact', 'Arial Narrow Bold', sans-serif;
  --f-condensed: 'Oswald', 'Arial Narrow', sans-serif;
  --f-ui: 'Oswald', 'Arial Narrow', sans-serif;
  --f-typewriter: 'Roboto Mono', 'Courier New', 'Courier', monospace;
  --f-mono: 'Roboto Mono', 'Courier New', 'Courier', monospace;
  --amber:        #c0892a;
  --amber-dark:   #8a5e15;
  --green-radar:  #4f6b3a;
}

/* ---- Thèmes de la chrome (body[data-theme]) : ils ne touchent jamais la datacard ---- */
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

* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { height: 100%; overscroll-behavior: none; }
button { font: inherit; cursor: pointer; }
input, select, textarea { font: inherit; }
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
  flex-shrink: 0;
}
.tb-btn:hover, .tb-btn:focus-visible {
  background: var(--olive);
  border-color: var(--amber);
  color: var(--amber);
}
.tb-btn:active { transform: translateY(1px); }
.tb-btn.danger:hover {
  background: var(--rust);
  border-color: var(--red-faded);
  color: var(--paper-light);
}
.tb-btn svg { width: 16px; height: 16px; flex-shrink: 0; }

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
  flex-shrink: 0;
  background-image: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 12 8'><path d='M1 1l5 5 5-5' fill='none' stroke='%23c0892a' stroke-width='2'/></svg>");
  background-repeat: no-repeat;
  background-position: right 10px center;
  background-size: 10px 6px;
}
.tb-select:hover, .tb-select:focus-visible {
  background-color: var(--olive);
  border-color: var(--amber);
}
.tb-select option {
  background-color: var(--olive-dark);
  color: var(--paper);
}

/* Le théâtre dans la barre : le libellé et la liste, mêmes règles qu'au Route Planner (.tb-label, .tb-sel) */
.tb-label { font-family: var(--f-ui); font-size: 12px; font-weight: 500; letter-spacing: 0; color: var(--mp-text-2); text-transform: uppercase; flex: none; margin-left: 4px; white-space: nowrap; }
.tb-sel {
  font-family: var(--f-ui); font-weight: 700; letter-spacing: 1.5px; font-size: 12px; text-transform: uppercase;
  color: var(--amber); border: 1px solid var(--amber-dark); height: 40px; min-width: 44px;
  padding: 0 30px 0 12px; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 6px; flex: none; appearance: none; -webkit-appearance: none;
  background: var(--olive-dark) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%23c0892a' stroke-width='1.5'/%3E%3C/svg%3E") no-repeat right 11px center;
}
.tb-sel:hover, .tb-sel:focus-visible { border-color: var(--amber); }
.tb-sel option { background: var(--olive-dark); color: var(--paper); font-weight: 500; }

/* ---------- le menu « Affichage » (lot mp-ui-disposition ; le menu « Unités » du lot mp-theatre-unique y est entré) : le bouton de la barre et son panneau, au style des listes de la barre (tbm-*) ---------- */
#btn-display { position: relative; color: var(--mp-text); border-color: var(--mp-line); padding-right: 12px; }
#btn-json-import { color: var(--mp-text); border-color: var(--mp-line); }
#btn-display:hover, #btn-display:focus-visible, #btn-json-import:hover, #btn-json-import:focus-visible { border-color: var(--mp-text-2); }
#btn-display.dsp-open { border-color: var(--mp-action); }
#btn-display .dsp-chev { width: 10px; height: 6px; }
#btn-display.dsp-open .dsp-chev { transform: rotate(180deg); }
.dsp-dot { position: absolute; top: -3px; right: -3px; width: 7px; height: 7px; border-radius: 50%; background: var(--amber); box-shadow: 0 0 0 2px var(--olive-deep); pointer-events: none; }
.dsp-dot[hidden] { display: none; }
.dsp-panel { max-height: min(80vh, 600px); min-width: 260px; padding-bottom: 6px; }
.dsp-block { padding: 6px 18px 8px; }
.dsp-seg { display: flex; width: 100%; }
.dsp-seg .tb-btn { flex: 1 1 auto; min-width: 0; height: auto; min-height: 44px; padding: 0 8px; font-size: 12px; letter-spacing: .2px; white-space: nowrap; margin: 0 -1px 0 0; }
.dsp-seg .tb-btn.on, .dsp-seg .tb-btn.on:hover { background: var(--amber-dark); border-color: var(--amber); color: #f6efdc; box-shadow: inset 0 -3px 0 var(--amber); position: relative; }
.dsp-urow { display: flex; align-items: center; gap: 10px; padding: 4px 18px 6px; }
.dsp-seg .tb-btn:last-child { margin-right: 0; }
.dsp-urow .ui-lbl { flex: 0 0 74px; margin: 0; }
.dsp-urow .dsp-seg { flex: 1 1 auto; width: auto; }
.mn-hint { margin-left: auto; padding-left: 14px; flex: 0 1 auto; min-width: 0; text-align: right; }
/* rien de coupé : le menu s'élargit à son contenu, dans la largeur de la vue ; au-delà, l'indice passe à la ligne */
.tbm-panel.mn-panel { max-width: min(560px, calc(100vw - 16px)); }
.mn-panel .tbm-opt .tbm-txt { flex: 0 0 auto; overflow: visible; text-overflow: clip; }
.mn-sep { height: 1px; margin: 4px 0; background: rgba(168,154,114,.35); }
.mn-opt + .mn-sep + .mn-opt { border-top: none; }
.mn-opt[aria-disabled="true"] { color: var(--khaki-light); cursor: not-allowed; opacity: .7; }
.mn-opt[aria-disabled="true"]:hover { background: none; color: var(--khaki-light); }
.tbm-opt.mn-danger { color: var(--mp-warn); }
/* « Supprimer » survolée, au clavier ou active : fond d'avertissement, texte sombre (comme .ui-btn.danger), 6,93 : 1 dans les quatre thèmes */
.tbm-opt.mn-danger:hover, .tbm-opt.mn-danger:focus-visible, .tbm-opt.mn-danger.active { background: var(--mp-warn); color: #14110a; }
.tbm-opt.mn-danger:hover .tbm-mark, .tbm-opt.mn-danger:focus-visible .tbm-mark, .tbm-opt.mn-danger.active .tbm-mark { border-color: #14110a; }
.tbm-panel.mn-list { max-width: min(560px, calc(100vw - 16px)); }
.mn-list .tbm-opt .cr-tag { flex: none; }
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

.dsp-opt { outline: none; color: var(--mp-text-2); }
.dsp-opt[aria-checked="true"] { color: var(--paper); }
.dsp-opt:focus-visible { background: var(--olive); color: color-mix(in srgb, var(--amber) 55%, #fff); }
.dsp-box { position: relative; width: 15px; height: 15px; flex: none; box-sizing: border-box; border: 1.5px solid var(--khaki); }
.dsp-opt[aria-checked="true"] .dsp-box { background: var(--amber); border-color: var(--amber); }
.dsp-opt[aria-checked="true"] .dsp-box::after { content: ''; position: absolute; left: 3.5px; top: 0.5px; width: 4px; height: 8px; box-sizing: border-box;
  border-right: 2px solid var(--olive-deep); border-bottom: 2px solid var(--olive-deep); transform: rotate(45deg); }
.dsp-opt:hover .dsp-box { border-color: var(--amber); }
.dsp-opt[role="menuitemradio"] .dsp-box { border-radius: 50%; }

@@TBM_CSS@@

/* ---------- Listes des formulaires au thème de l'interface (lot mp-ui-listes-formulaires) ----------
   Le bouton fermé garde la boîte et le texte du <select> du champ ; seul le chevron est dessiné (12 × 8, trait 1,6 px, couleur du texte,
   à 12 px du bord droit, 8 px sur un champ de moins de 120 px). La liste ouverte garde la police, la casse et la graisse du champ. */
.ed-field .tbm-trigger.tbm-field {
  display: block; width: 100%; min-width: 0; min-height: 44px; text-align: left; cursor: pointer; contain: inline-size;
  background: var(--mp-field-bg) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8'%3E%3Cpath d='M1 1.5l5 5 5-5' fill='none' stroke='%23b3a789' stroke-width='1.6'/%3E%3C/svg%3E") no-repeat right 12px center;
  border: 1px solid var(--khaki); border-left: 3px solid var(--amber-dark);
  font-family: var(--f-typewriter); font-weight: 400; font-size: 13px; color: var(--mp-field-fg); padding: 10px 34px 10px 11px;
  transition: all .15s; letter-spacing: normal; text-transform: none; border-radius: 0;
}
.ed-field .tbm-trigger.tbm-field.tbm-narrow { padding-right: 26px; background-position: right 8px center; transition: none; }
.ed-field .tbm-trigger.tbm-field .tbm-lbl { margin: 0; padding: 0; line-height: 22px; }
.ed-field .tbm-trigger.tbm-field .tbm-lbl::after { display: none; }
/* l'avertissement vent arrière sous la rangée d'un terrain : la couleur d'alerte du thème, que la note du thème (même poids, plus loin dans la feuille) ne reprend pas */
.ui-note.ui-avert { color: var(--mp-warn); }
.ed-field .tbm-trigger.tbm-field:focus-visible,
.ed-field .tbm-trigger.tbm-field.tbm-trigger-open {
 border-left-color: var(--red-stamp); box-shadow: 0 0 0 1px var(--amber);
  border-top-color: var(--khaki) !important; border-right-color: var(--khaki) !important; border-bottom-color: var(--khaki) !important;
}

.tb-spacer { flex: 1; min-width: 0; }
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
  flex-shrink: 0;
}
.tb-lang-btn:hover, .tb-lang-btn:focus-visible {
  background: var(--olive);
  border-color: var(--amber);
}
.tb-lang-btn:active { transform: translateY(1px); }

/* ============ MAIN APP ============ */
.app {
  position: fixed;
  top: var(--mp-top, 60px); bottom: 0; left: 0; right: 0;
  display: grid;
  grid-template-columns: 460px 1fr;
  background: var(--olive-deep);
}
.editor {
  background:
    repeating-linear-gradient(0deg, transparent 0, transparent 2px, rgba(0,0,0,.04) 2px, rgba(0,0,0,.04) 3px),
    linear-gradient(180deg, var(--olive-dark) 0%, var(--olive-deep) 100%);
  border-right: 2px solid var(--amber-dark);
  overflow-y: auto;
  overflow-x: hidden;
  overscroll-behavior: contain;
  padding: 16px 16px 80px 16px;
  color: var(--paper);
  min-width: 0;
}

/* La ligne de sélection des cartes : « NOM ▾ » pleine largeur (avec la pastille de la carte), « + » et « … » (44 × 44), puis le résumé et le rang */
.pack-bar {
  margin-bottom: 14px;
  border: 1px solid var(--amber-dark);
  background: rgba(20, 24, 12, .6);
  padding: 10px 12px;
  display: flex; flex-direction: column; gap: 8px;
}
.pk-pick { display: flex; align-items: stretch; gap: 8px; }
.pk-trig {
  flex: 1 1 auto; min-width: 0; position: relative; display: flex; align-items: center; gap: 10px; box-sizing: border-box; min-height: 44px; margin: 0; padding: 0 38px 0 14px; text-align: left; cursor: pointer;
  font-family: var(--f-stencil); font-weight: 700; font-size: 13px; letter-spacing: 1.5px; text-transform: none; color: var(--amber);
  background: var(--olive-dark); border: 1px solid var(--amber-dark); border-left: 3px solid var(--amber); border-radius: 0;
}
.pk-trig:hover, .pk-trig.dsp-open { border-color: var(--amber); background: var(--olive); }
.pk-name { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pk-trig::after {
  content: ''; position: absolute; right: 15px; top: 50%; width: 7px; height: 7px; margin-top: -6px;
  border-right: 1.5px solid currentColor; border-bottom: 1.5px solid currentColor; transform: rotate(45deg); transition: transform .15s;
}
.pk-trig.dsp-open::after { transform: rotate(-135deg); margin-top: -2px; }
.pk-sq {
  flex: none; width: 44px; height: 44px; padding: 0; box-sizing: border-box; display: inline-flex; align-items: center; justify-content: center;
  font-family: var(--f-ui); font-weight: 700; font-size: 16px; line-height: 1; color: var(--paper); background: transparent; border: 1px solid var(--khaki); border-radius: 0; cursor: pointer;
}
.pk-sq:hover, .pk-sq:focus-visible, .pk-sq.dsp-open { background: var(--olive); border-color: var(--amber); color: var(--amber); }
.pk-sum { margin: 0; font-size: 12px; }
@media (max-width: 719.98px) { .pack-bar .ui-impbox > .ui-impbtn { padding-top: 6px; padding-bottom: 6px; }}       /* la mention d’un bouton d’import passe à la ligne : sa marge se resserre d’autant */
@media (max-width: 479.98px) { #tab-bar > [role="tab"] { letter-spacing: 0; padding-left: 0; padding-right: 0; } }       /* « Weather » et « Preview » tiennent dans leur onglet */

/* Sections */
.ed-section {
  contain: layout;
  margin-bottom: 14px;
  border: 1px solid var(--khaki);
  background: rgba(20, 24, 12, .5);
  min-width: 0;
}
.ed-section > summary {
  cursor: pointer;
  padding: 12px 14px;
  background: linear-gradient(90deg, var(--olive) 0%, var(--olive-dark) 100%);
  font-family: var(--f-stencil);
  font-weight: 700;
  font-size: 13px;
  letter-spacing: 2px;
  color: var(--amber);
  list-style: none;
  border-bottom: 1px solid var(--amber-dark);
  min-height: 48px;
}
.ed-section > summary:hover { color: var(--paper-light); }
.ed-content {
  padding: 14px;
  display: flex; flex-direction: column; gap: 14px;
  min-width: 0;
}
.ed-field { display: flex; flex-direction: column; gap: 5px; min-width: 0; }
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
.ed-field input[type=number],
.ed-field textarea,
.ed-field select {
  background: var(--mp-field-bg);
  border: 1px solid var(--khaki);
  border-left: 3px solid var(--amber-dark);
  font-family: var(--f-typewriter);
  font-size: 13px;
  color: var(--mp-field-fg);
  padding: 10px 11px;
  min-height: 44px;
  transition: all .15s;
  resize: vertical;
  width: 100%;
  min-width: 0;
}
.ed-field input:focus,
.ed-field textarea:focus,
.ed-field select:focus {
  border-left-color: var(--red-stamp);
  box-shadow: 0 0 0 1px var(--amber);
}
.ed-field textarea { min-height: 70px; line-height: 1.4; }
.ed-field-row { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.ed-field-row.three { grid-template-columns: 1fr 1fr 1fr; }
.ed-navset { margin-bottom: 6px; }
.ed-field-row.ed-navset-one { grid-template-columns: 1fr; }
/* le Cap : les deux boutons côte à côte dans leur colonne, sans déborder (le segmenté commun ne change pas ailleurs) */
.ed-navset .ui-seg { flex-wrap: nowrap; }
.ed-navset .ui-seg-btn { flex: 1 1 auto; min-width: 0; padding: 0 6px; }
.ed-navset .ui-seg-btn:last-child { margin-right: 0; }
#ed-sections .ui-bandeau { margin: 6px 0 8px; }
.ed-coord { font-family: var(--f-typewriter); font-size: 12px; line-height: 1.35; overflow-wrap: anywhere; }
.ed-coord:empty { display: none; }
.ed-coord.ok { color: var(--mp-text-2); }
.ed-coord.bad { color: #e8806a; }
.ed-field input[readonly] { background: var(--mp-field-bg); color: var(--mp-field-hint); cursor: not-allowed; }
.ed-field .af-free { margin-top: 6px; }


/* Listes */
.ed-list { display: flex; flex-direction: column; gap: 8px; }
/* Une ligne de liste : ↑ ↓ × en rangée, à droite, sur la rangée du premier champ ; les autres rangées de la ligne prennent toute la largeur
   (.li-main n'est qu'un regroupement : ses enfants sont les cases de la grille de la ligne) */
.li {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 8px;
  align-items: start;
  padding: 8px;
  border: 1px dashed var(--khaki);
  background: rgba(0,0,0,.14);
  min-width: 0;
}
.li:has(> .li-main > :only-child) { padding-block: 3px; }
.li-main { display: contents; }
.li-main > * { grid-column: 1 / -1; min-width: 0; }
.li-main > :first-child { grid-column: 1; }
.li-ctl { grid-column: 2; grid-row: 1; display: flex; flex-direction: row; gap: 4px; }
.li-grid { display: grid; gap: 8px; min-width: 0; }
.li-grid.g2 { grid-template-columns: 1fr 1fr; }
.li-grid.g3 { grid-template-columns: 1fr 1fr 1fr; }
.li-grid.g4 { grid-template-columns: 1fr 1fr 1fr 1fr; }
.li-grid.g5 { grid-template-columns: 1fr 1fr 1fr 1fr 1fr; }
.li-grid.gs { grid-template-columns: minmax(0, 1fr); }
.li-sub {
  margin-left: 6px;
  padding-left: 8px;
  border-left: 2px solid var(--amber-dark);
  display: flex; flex-direction: column; gap: 8px;
}
.ed-btn-icon {
  background: transparent;
  border: 1px solid var(--khaki-light);
  color: var(--paper-light);
  font-family: var(--f-ui);
  font-weight: 700;
  cursor: pointer;
  padding: 0;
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
.ed-btn-icon.neutral { background: var(--olive); border-color: var(--khaki); }
.ed-btn-icon.neutral:hover { background: var(--olive-dark); }
.ed-btn-icon:disabled { opacity: .35; cursor: not-allowed; }
.ed-btn-icon.unit-x { min-width: 44px; min-height: 44px; }
.rc-msg { font-family: var(--f-ui); font-size: 12px; letter-spacing: .6px; color: var(--mp-warn); margin-left: 56px; }
.rc-freq input.bad { border-color: var(--mp-warn); }
.ed-field input.bad { border-color: var(--mp-warn); color: var(--mp-warn); }
.rc-row.nc .rc-msg { margin-left: 0; }
.rc-row.frz .rc-top { gap: 4px 12px; }
.frz-v { font-family: var(--f-typewriter); font-size: 13px; color: var(--paper); }
.frz-on { font-family: var(--f-ui); font-size: 12px; font-weight: 700; letter-spacing: 1.2px; text-transform: uppercase; color: var(--amber); overflow-wrap: anywhere; }
.ed-btn-add {
  background: transparent;
  border: 1px dashed var(--amber);
  color: var(--amber);
  font-family: var(--f-ui);
  font-weight: 700;
  letter-spacing: 1.5px;
  padding: 10px;
  min-height: 44px;
  cursor: pointer;
  font-size: 12px;
  text-transform: uppercase;
  transition: all .15s;
}
.ed-btn-add:hover { background: var(--olive); color: var(--paper-light); }
.ed-btn-add:active { transform: translateY(1px); }
.ed-btn-add:disabled { opacity: .35; cursor: not-allowed; }
.ed-btn-add.sm { min-height: 44px; padding: 6px 10px; font-size: 12px; }
.ed-btn-add.on { background: var(--olive); color: var(--paper-light); }
/* Météo : l'assistant METAR (bloc commun metar_block.py) et « Reprendre de la mission d'HQ » sous le champ METAR, à la charte de l'éditeur */
@@METAR_CSS@@
.dg-ma { display: flex; flex-direction: column; gap: 8px; min-width: 0; }
.dg-ma [hidden] { display: none; }
.dg-ma-btns { display: flex; flex-wrap: wrap; gap: 8px; }
.dg-ma .ed-btn-add:disabled:hover { background: transparent; color: var(--amber); }
.dg-ma .ed-btn-add:disabled:active { transform: none; }
.dg-ma .metar-form { min-width: 0; padding: 10px; border: 1px solid var(--olive); }
.dg-ma .metar-row { align-items: flex-end; }
.dg-ma .metar-field { min-width: 0; }
.dg-ma .metar-field label { font-weight: 700; }
.dg-ma .metar-field input[type="text"], .dg-ma .metar-field input[type="number"], .dg-ma .metar-field .tbm-trigger.tbm-field {
  box-sizing: border-box; min-height: 44px; margin: 0; padding: 8px 9px; font-family: var(--f-typewriter); font-size: 13px;
  color: var(--mp-field-fg); background-color: var(--mp-field-bg); border: 1px solid var(--khaki); border-left: 3px solid var(--amber-dark); border-radius: 0;
}
.dg-ma .metar-field input[type="text"] { width: 104px; }
.dg-ma .metar-field input[type="number"], .dg-ma #ma-wspd { width: 76px; }
.dg-ma #ma-gust { width: 104px; }
.dg-ma .metar-field input:disabled { color: var(--mp-field-hint); cursor: not-allowed; }
.dg-ma .metar-field .tbm-trigger.tbm-field {
  display: block; width: 96px; text-align: left; cursor: pointer; padding-right: 28px; letter-spacing: normal; text-transform: none;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8'%3E%3Cpath d='M1 1.5l5 5 5-5' fill='none' stroke='%23b3a789' stroke-width='1.6'/%3E%3C/svg%3E");
  background-repeat: no-repeat; background-position: right 8px center;
}
.dg-ma .metar-check-label { min-width: 44px; min-height: 44px; font-weight: 700; }
.dg-ma .metar-preview-line { background: var(--mp-field-bg); font-family: var(--f-mono); color: var(--paper); overflow-wrap: anywhere; }
.dg-ma .metar-more > summary { min-height: 44px; margin: 0; line-height: 44px; color: var(--mp-text-2); }
/* Cap : le segmenté commun (.ui-seg, 44 px) */
/* La route d'une datacard (lot mp-dg-nav-route) : le bandeau de la section Navigation, la pastille « Pour toute la mission » des réglages (Cap et Déclinaison) */
.nav-route { border-left: 3px solid var(--amber); background: rgba(0,0,0,.18); padding: 8px 10px; margin: 0 0 10px; display: grid; gap: 6px; }
.nav-route.none { border-left-style: dashed; border-left-color: var(--khaki); }
.nav-route.full { border-left-color: var(--red-stamp); }
.nav-route .nr-top { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.nav-route .nr-k { font: 500 12px/1 var(--f-ui); letter-spacing: 2px; color: var(--mp-text-2); text-transform: uppercase; }
.nav-route .nr-name { font: 700 16px/1.1 var(--f-stencil); letter-spacing: 1px; color: var(--paper-light); }
.nav-route .nr-sub { font: 500 12px/1.35 var(--f-ui); letter-spacing: 1px; color: var(--mp-text-2); }
.nav-route .nr-link { margin: 0; }
.nav-route .nr-link > label { display: none; }
.nav-route .nr-link .tbm-trigger { background: transparent; border: 1px dashed var(--amber); color: var(--amber); font-family: var(--f-ui); font-weight: 700; letter-spacing: 1.5px; font-size: 12px; text-transform: uppercase; min-height: 44px; justify-self: start; width: auto; max-width: 100%; }
.ed-navset-tag { display: flex; align-items: center; gap: 8px; margin: 0 0 6px; }
/* une référence décochée : seul le reste de la ligne est atténué (la case et son libellé restent à pleine opacité, lisibles) */
.ref-off > .li-grid { opacity: .55; }
.dv-file { font-weight: 700; }

/* Aperçu */
.preview-wrap {
  overflow: auto;
  overscroll-behavior: contain;
  background: var(--olive-deep);
  padding: 20px 20px 60px 20px;
  min-width: 0;
}
/* la zone défilante prend le focus au clavier (le navigateur la rend focalisable) : le contour commun */
.preview-wrap:focus-visible { outline: 2px solid var(--amber); outline-offset: 2px; }
/* Saisie sur la datacard (lot mp-dg) : rien n'entre dans #preview ; le contour, le ✎, les champs, l'infobulle et le bouton du téléphone sont posés dans .preview-wrap, au-dessus de l'aperçu, puis retirés */
.preview-wrap { position: relative; }
/* La datacard sur toute la fenêtre (lot mp-dg-saisie-listes) : le bouton est un frère de .preview-wrap, hors de #preview (aucun export, aucune impression ne le porte) ; il se pose sur la zone de l'aperçu dans la grille (hors flux : il ne prend aucune cellule),
   en haut à gauche à 12 px de ses bords, et ne défile pas avec la page. Dessin du bouton « Carte sur toute la fenêtre » du Route Planner (barre Leaflet : 34 px dehors tout, 44 au doigt) ; la bordure de focus est celle de la charte. */
.dg-full-btn { position: absolute; grid-column: 1; grid-row: 1; left: 12px; top: 12px; z-index: 30; box-sizing: border-box; width: 34px; height: 34px; padding: 0; margin: 0;
  display: flex; align-items: center; justify-content: center; background: #fff; background-clip: padding-box; color: #1f1c16; border: 2px solid rgba(0,0,0,.2); border-radius: 4px;
  box-shadow: 0 1px 5px rgba(0,0,0,.65); cursor: pointer; }
.dg-full-btn:hover { background: #f4f4f4; background-clip: padding-box; }
.dg-full-btn[aria-pressed="true"], .dg-full-btn[aria-pressed="true"]:hover { background: var(--amber); background-clip: padding-box; }
.dg-full-btn svg { display: block; width: 18px; height: 18px; flex: none; }
@media (pointer: coarse) { .dg-full-btn { width: 44px; height: 44px; } }
@media (min-width: 1024px) {
  #preview .dc-block, #preview .dc-head, #preview .dc-top { cursor: pointer; }
  .dg-full-btn { grid-column: 3; }
  body.dg-full .app.ui-cols { grid-template-columns: 0 0 minmax(0, 1fr); }
  body.dg-full #editor, body.dg-full .ui-vsplit { display: none; }
}
@media (max-width: 1023.98px) {
  body:not([data-active-tab="preview"]) .dg-full-btn { display: none; }
  body.dg-full #tab-bar { display: none; }
  body.dg-full .app { bottom: 0; }
}
@media print { .dg-full-btn { display: none !important; } }
/* la page commence sous le bouton (12 + le bouton + 8) là où il la couvrirait : applyPreviewScale pose .fb-clear */
@media screen { .preview-wrap.fb-clear { padding-top: 54px; } }
@media screen and (pointer: coarse) { .preview-wrap.fb-clear { padding-top: 64px; } }
.dge-box { position: absolute; z-index: 5; border: 2px dashed #c0892a; pointer-events: none; box-sizing: border-box; }
.dge-box.on { border-style: solid; }
.dge-pen { position: absolute; top: 3px; right: 6px; color: #c0892a; font: 700 16px/1 var(--f-ui); }
.dge-ed { position: absolute; z-index: 6; display: flex; gap: 6px; box-sizing: border-box; }
.dge-ed input, .dge-ed textarea { flex: 1 1 0; min-width: 0; height: 100%; box-sizing: border-box; margin: 0; padding: 0 4px; border: 0; border-radius: 0; outline: none; background: #fbf1d2; color: #14130f; box-shadow: inset 0 -2px 0 #c0892a, 0 0 0 1px rgba(192,137,42,.55); }
.dge-ed textarea { resize: none; padding-top: 2px; white-space: pre-wrap; }
.dge-tip { position: absolute; z-index: 6; background: #14130f; color: #f1ecdf; border: 1px solid #c0892a; font: 500 12px/1.2 var(--f-ui); letter-spacing: .5px; padding: 4px 7px; white-space: nowrap; pointer-events: none; }
.dge-box.night { border-color: #c9a45a; }
.dge-box.night .dge-pen { color: #c9a45a; }
.dge-ed.night input, .dge-ed.night textarea { background: #2a2b22; color: #e2d9bf; box-shadow: inset 0 -2px 0 #c9a45a, 0 0 0 1px rgba(201,164,90,.6); }
.dge-tip.night { background: #26271f; color: #e2d9bf; border-color: #c9a45a; }
.dge-title { border-style: solid; }
.dge-lab { position: absolute; right: 6px; top: 50%; transform: translateY(-50%); background: #c0892a; color: #1a1208; font: 600 12px/1 var(--f-ui); letter-spacing: .04em; padding: 3px 6px; border-radius: 2px; text-transform: none; white-space: nowrap; }
.dge-box.night .dge-lab { background: #c9a45a; }
.dge-warn { position: absolute; right: 6px; top: 50%; transform: translateY(-50%); display: none; color: #fff; font: 700 13px/1 var(--f-ui); pointer-events: none; }
.dge-ed.bad .dge-warn { display: block; }
.dge-ed.bad input { color: #fff; background: var(--mp-sig-red); box-shadow: inset 0 -2px 0 var(--mp-sig-red), 0 0 0 1px var(--mp-sig-red); padding-right: 24px; }
.dge-ed .tbm-trigger { flex: 1 1 0; min-width: 0; height: 100%; box-sizing: border-box; margin: 0; padding: 0 4px; border: 0; border-radius: 0; outline: none; background: #fbf1d2; color: #14130f; text-align: left; text-transform: none; letter-spacing: inherit; cursor: pointer; display: block; min-height: 0; box-shadow: inset 0 -2px 0 #c0892a, 0 0 0 1px rgba(192,137,42,.55); }
.dge-ed .tbm-trigger .tbm-lbl { margin: 0; padding: 0; line-height: inherit; }
.dge-ed .tbm-trigger .tbm-lbl::after { display: none; }
.dge-ed.night .tbm-trigger { background: #2a2b22; color: #e2d9bf; box-shadow: inset 0 -2px 0 #c9a45a, 0 0 0 1px rgba(201,164,90,.6); }
.tbm-panel.dge-list { background: #fbf1d2; color: #14130f; border: 1px solid #c0892a; border-top: 3px solid #c0892a; }
.tbm-panel.dge-list .tbm-head, .tbm-panel.dge-list .tbm-search { background: #fbf1d2; color: #14130f; }
.tbm-panel.dge-list .tbm-opt, .tbm-panel.dge-list .tbm-opt[aria-selected="true"] { color: #14130f; }
.tbm-panel.dge-list .tbm-opt.active, .tbm-panel.dge-list .tbm-opt:hover { background: #c0892a; color: #14130f; }
.tbm-panel.dge-list .tbm-opt .tbm-mark { border-color: #14130f; }
.tbm-panel.dge-list .tbm-opt[aria-selected="true"] .tbm-mark { background: #14130f; }
.tbm-panel.dge-list.night { background: #2a2b22; color: #e2d9bf; border-color: #c9a45a; }
.tbm-panel.dge-list.night .tbm-head, .tbm-panel.dge-list.night .tbm-search { background: #2a2b22; color: #e2d9bf; }
.tbm-panel.dge-list.night .tbm-opt, .tbm-panel.dge-list.night .tbm-opt[aria-selected="true"] { color: #e2d9bf; }
.tbm-panel.dge-list.night .tbm-opt.active, .tbm-panel.dge-list.night .tbm-opt:hover { background: #c9a45a; color: #14130f; }
.tbm-panel.dge-list.night .tbm-opt .tbm-mark { border-color: #e2d9bf; }
.dge-go { position: absolute; z-index: 6; min-height: 48px; padding: 0 18px; background: #c0892a; color: #14130f; border: 0; border-radius: 0; font: 700 13px/1 var(--f-ui); letter-spacing: 1.5px; text-transform: uppercase; white-space: nowrap; box-shadow: 0 4px 14px rgba(0,0,0,.5); cursor: pointer; }
.dge-go:focus-visible { outline: 2px solid #f1ecdf; outline-offset: 2px; }
#editor .dge-flash { outline: 2px solid #c0892a !important; outline-offset: 1px; }
.dc-warn {
  margin: 0 auto 14px auto;
  max-width: 1000px;
  background: var(--red-stamp);
  color: #f6efdc;
  border: 1px solid var(--red-faded);
  font-family: var(--f-ui);
  font-weight: 700;
  letter-spacing: 1.2px;
  font-size: 12px;
  text-transform: uppercase;
  padding: 10px 14px;
}
.dc-warn[hidden] { display: none; }

/* ============ ONGLETS (téléphone, tablette) : la barre du bas est celle du bloc d'interface commun (ui_block.py, .ui-tabbar) ============ */

@@MESSAGES_CSS@@

/* ============ FENÊTRES : l'export, « Sauvegarder » et les groupes sont des .ui-modal (bloc d'interface commun) ; ici ce qui reste au module ============ */
.imp-block h3 {
  font-family: var(--f-stencil);
  font-weight: 700;
  font-size: 13px;
  letter-spacing: 2px;
  margin: 0 0 10px;
  text-transform: uppercase;
}
.bi-block h3 { margin: 0 0 8px; font-family: var(--f-ui); font-weight: 500; font-size: 12px; letter-spacing: 1.8px; text-transform: uppercase; color: var(--amber); }
.export-png-actions-top { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
.export-png-list { max-height: 280px; overflow-y: auto; border: 1px solid var(--khaki); padding: 2px 10px; margin-bottom: 14px; background: rgba(0, 0, 0, 0.18); }
.export-png-page-row { display: flex; align-items: center; gap: 10px; min-height: 44px; font-size: 12px; cursor: pointer; }
.export-png-page-num { font-family: var(--f-stencil); font-weight: 700; letter-spacing: 1px; min-width: 60px; color: var(--paper); }
.export-png-page-hint { color: var(--mp-text-2); font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.bi-note { margin: 0 0 6px 34px; }
.bi-block { margin-bottom: 14px; }
.bi-src {
  display: flex; align-items: center; gap: 10px;
  min-height: 44px; padding: 0;
  font-size: 13px;
  cursor: pointer;
}
.bi-src.off { opacity: .5; cursor: not-allowed; }
.bi-file { display: flex; align-items: center; gap: 10px; margin: 2px 0 6px 34px; font-size: 12px; }
.bi-file[hidden] { display: none; }
.bi-part { margin: 0 0 6px 34px; }
.bi-part[hidden] { display: none; }
.bi-filebtn { min-height: 44px; font-size: 12px; }
.bi-filename { opacity: .75; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bi-src[hidden] { display: none; }
.bi-groups { border-top: 1px dashed var(--khaki); padding-top: 10px; }
.bi-groups-note { margin-left: 0; margin-bottom: 8px; }

/* ============ DATACARD ============ */
.dc-sheet {
  font-size: 14px;       /* le document garde sa taille de base : il ne suit pas celle de l'interface */
  width: calc(1000px * var(--s, 1));
  height: calc(1414px * var(--s, 1));
  margin: 0 auto 28px auto;
  position: relative;
  overflow: hidden;
  box-shadow: 0 8px 24px rgba(0,0,0,.5), 0 2px 4px rgba(0,0,0,.3);
  flex-shrink: 0;
}
.dc-sheet > .dc-page {
  transform: scale(var(--s, 1));
  transform-origin: 0 0;
}

.dc-page[data-mode="day"] {
  --dc-pg: #f1ecdf;  --dc-ink: #14130f;  --dc-blk: #fbf8f0;  --dc-bd: #14130f;
  --dc-bh-bg: #14130f;  --dc-bh-fg: #f1ecdf;
  --dc-band-bg: #14130f;  --dc-band-fg: #f1ecdf;
  --dc-alt: #ece6d6;  --dc-acc: #3d4a22;
  --dc-hi: #a3261a;  --dc-mod: #9a6b16;  --dc-lo: #4a5a2a;
  --dc-dot: #9a9480;  --dc-metar: #e2dccb;  --dc-muted: #5a5646;
  --dc-pill-fg: #f1ecdf;  --dc-rule: #14130f;
  --dc-sep: rgba(20,19,15,.16);
}
.dc-page[data-mode="night"] {
  --dc-pg: #121310;  --dc-ink: #d6cfb8;  --dc-blk: #1a1b16;  --dc-bd: #3e3f33;
  --dc-bh-bg: #2a2b22;  --dc-bh-fg: #e2d9bf;
  --dc-band-bg: #26271f;  --dc-band-fg: #c9a45a;
  --dc-alt: #202119;  --dc-acc: #c9a45a;
  --dc-hi: #d0604c;  --dc-mod: #c08a2a;  --dc-lo: #7d8f52;
  --dc-dot: #4a4a3e;  --dc-metar: #24251d;  --dc-muted: #9a9378;
  --dc-pill-fg: #f1ecdf;  --dc-rule: #d6cfb8;
  --dc-sep: rgba(214,207,184,.18);
}

.dc-page {
  font-size: 14px;   /* le document garde sa taille de base (l'export PNG le pose hors de #preview) */
  position: relative;
  width: 1000px;
  height: 1414px;
  overflow: hidden;
  background: var(--dc-pg);
  color: var(--dc-ink);
  font-family: 'Oswald', 'Arial Narrow', sans-serif;
  font-weight: 500;
  font-size: 20px;
  line-height: 1.25;
  display: flex;
  flex-direction: column;
  -webkit-print-color-adjust: exact;
  print-color-adjust: exact;
  font-synthesis: none;
}
.dc-page * { box-sizing: border-box; margin: 0; padding: 0; }
.dc-page { --dc-fo: 'Oswald', 'Arial Narrow', sans-serif; --dc-fm: 'Roboto Mono', 'Courier New', monospace; --dc-fs: 'Stardos Stencil', 'Impact', sans-serif; }

/* Échelle typographique, graisses, interlettrages, marges et filets : ceux de la maquette validée (lot mp-dg-v1.0.2). */

/* Bandeaux haut et bas */
.dc-top, .dc-foot {
  flex: 0 0 32px;
  height: 32px;
  background: var(--dc-band-bg);
  color: var(--dc-band-fg);
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 26px;
  font: 500 15px/32px var(--dc-fo);
  letter-spacing: .14em;
  text-transform: uppercase;
  white-space: nowrap;
}
.dc-top span, .dc-foot span { color: var(--dc-band-fg); }

/* En-tête de la page 1 : 136 px, rangée de tête calée sur le filet */
.dc-head {
  flex: 0 0 136px;
  height: 136px;
  margin-top: 10px;
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  padding: 0 30px 8px 30px;
  border-bottom: 4px solid var(--dc-rule);
  overflow: hidden;
}
.dc-hl { display: flex; flex-direction: column; min-width: 0; flex: 1 1 auto; }
.dc-cs {
  font: 700 76px/.9 var(--dc-fs);
  letter-spacing: .04em;
  color: var(--dc-ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  padding: 6px 0 10px 0;
  margin: -6px 0 -10px 0;
}
.dc-sub {
  margin-top: 4px;
  font: 500 20px/1.2 var(--dc-fo);
  letter-spacing: .1em;
  color: var(--dc-ink);
  white-space: nowrap;
  overflow: hidden;
}
.dc-hr {
  display: flex; flex-direction: column; align-items: flex-end; align-self: flex-start;
  flex: 0 0 auto;
  max-width: 470px;
}
.dc-ttl {
  font: 700 34px/1 var(--dc-fs);
  letter-spacing: .16em;
  color: var(--dc-acc);
}
.dc-op {
  margin-top: 4px;
  font: 500 20px/1.25 var(--dc-fo);
  letter-spacing: .08em;
  color: var(--dc-ink);
  white-space: nowrap; overflow: hidden; max-width: 470px;
}
.dc-dt {
  font: 400 22px/1.3 var(--dc-fm);
  color: var(--dc-ink);
  white-space: nowrap; overflow: hidden; max-width: 470px;
}
.dc-pill {
  margin-top: 6px;
  padding: 3px 10px;
  font: 500 17px/1.2 var(--dc-fo);
  letter-spacing: .12em;
  color: var(--dc-pill-fg);
  white-space: nowrap;
}
.dc-pill.thr-high { background: var(--dc-hi); }
.dc-pill.thr-moderate { background: var(--dc-mod); }
.dc-pill.thr-low { background: var(--dc-lo); }
/* En-tête réduit de la page 2 : règles de l'addendum 1 de mp-dg-v1.0.0 (C17), inchangées */
.dc-head.dc-head2 { flex: 0 0 62px; height: 62px; padding: 4px 30px 0 30px; align-items: center; }
.dc-head2 .dc-hl { flex: 1 1 0; min-width: 0; margin-right: 24px; }
.dc-head2 .dc-hr { flex: 0 0 auto; align-self: center; max-width: none; }
.dc-head2 .dc-cs { font-size: 44px; line-height: 54px; height: 54px; letter-spacing: 1px; padding: 0; margin: 0; text-overflow: ellipsis; }
.dc-head2 .dc-ttl { font-size: 32px; line-height: 40px; letter-spacing: 6px; margin-right: -6px; white-space: nowrap; }

/* Grille des rangées */
.dc-body {
  flex: 1 1 auto;
  min-height: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 10px 0 0 0;
}
.dc-row { flex: 0 0 auto; padding: 0 30px; }
.dc-row.dc-two { display: grid; gap: 12px; }
.dc-r1.dc-two { grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr); }
.dc-r4.dc-two { grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr); }
.dc-row > .dc-block, .dc-row > .dc-col { min-width: 0; }
.dc-col { display: flex; flex-direction: column; gap: 12px; }
.dc-col > .dc-block:last-child { flex: 1 1 auto; }

/* Blocs */
.dc-block {
  border: 2px solid var(--dc-bd);
  background: var(--dc-blk);
  padding: 0 12px 10px 12px;
  min-width: 0;
}
.dc-bh {
  display: block;
  background: var(--dc-bh-bg);
  color: var(--dc-bh-fg);
  margin: 0 -12px 8px -12px;
  padding: 6px 12px;
  font: 500 16px/1 var(--dc-fo);
  letter-spacing: .16em;
  text-transform: uppercase;
  white-space: nowrap;
  overflow: hidden;
}
.dc-bb, .dc-bbt { min-width: 0; }

/* Mission */
.dc-obj { font: 500 19px/1.35 var(--dc-fo); letter-spacing: .02em; margin-bottom: 6px; white-space: pre-line; overflow-wrap: anywhere; }
.dc-steps { list-style: none; }
.dc-steps li { display: flex; font: 500 19px/1.4 var(--dc-fo); letter-spacing: .03em; }
.dc-steps .n { flex: 0 0 26px; text-align: right; padding-right: 4px; }
.dc-steps .x { flex: 1 1 auto; min-width: 0; overflow-wrap: anywhere; }

/* heures de la route : la pastille rouge de l'aperçu (C13 bis) et le champ de la Mise en route en rouge */
.tm-red { display: inline-block; padding: 0 .18em; color: #fff; background: var(--mp-sig-red); }
.tm-amb { display: inline-block; padding: 0 .18em; color: var(--ink); background: var(--mp-sig-orange); }
.ui-bandeau.amb { border-left-color: var(--mp-sig-orange); }
.ed-field input.tm-ambin, .ed-field input.tm-ambin:focus { color: var(--ink); background: var(--mp-sig-orange); border-color: var(--mp-sig-orange); border-left-color: var(--mp-sig-orange); }
.tm-warn { margin-left: .2em; font-size: .7em; vertical-align: .1em; }
.tm-redw { position: relative; }
.ed-field input.tm-redin { color: #fff; background: var(--mp-sig-red); border-color: var(--mp-sig-red); border-left-color: var(--mp-sig-red); }
.ed-field input[type=text].tm-redin, .li-grid .ed-field input[type=text].tm-redin { padding-right: 30px; }       /* la place du ⚠ : plus fort que le serrage des champs au doigt */
.ed-field input.tm-redin:focus { background: var(--mp-sig-red); }
.tm-redw .tm-warn { position: absolute; right: 10px; top: 50%; transform: translateY(-50%); margin: 0; font-size: 13px; line-height: 1; color: #fff; pointer-events: none; }
/* la Navigation et ses horaires : la Mise en route en tête, la ligne Position et la ligne d'heure du bloc commun (point_entry_block.py) sous chaque point de la route, « Autres horaires » en bas */
.nav-su { display: grid; grid-template-columns: max-content 140px; gap: 14px; align-items: center; margin: 14px 0 10px; }
.nav-su .ed-field { margin: 0; }
.nav-su-k { font-family: var(--f-ui); font-weight: 700; font-size: 13px; color: var(--paper-light); }
.nav-oth-h { margin: 14px 0 6px; font-family: var(--f-ui); font-weight: 700; font-size: 12px; letter-spacing: 1.8px; text-transform: uppercase; color: var(--amber); }
/* Les points de la Navigation : la rangée, son en-tête, la ligne Position et la ligne d'heure du Route Planner (point_entry_block.py). Ni cadre ni marge autour d'un point ; le filet du bloc commun les sépare.
   Les champs d'un point prennent la boîte des champs du Route Planner (.in), à sa force (:where) : les paliers du bloc commun s'appliquent tels quels */
.ed-list.nav-pts { gap: 0; }
.li.pt-blk { display: block; padding: 0; border: 0; background: none; }
:where(.pt-blk) .in { font-family: var(--f-typewriter); font-weight: 400; font-size: 13px; color: var(--mp-field-fg); background: var(--mp-field-bg); border: 1px solid var(--khaki); border-left: 3px solid var(--amber-dark); border-radius: 0; padding: 8px 9px; min-height: 40px; width: 100%; min-width: 0; }
:where(.pt-blk) .in::placeholder { color: var(--mp-field-hint); }
:where(.pt-blk) .in:focus { border-left-color: var(--red-stamp); box-shadow: 0 0 0 1px var(--amber); outline: none; }
:where(.pt-blk) .in[readonly] { color: var(--mp-field-hint); cursor: not-allowed; }
:where(.pt-blk) .in:disabled { background: transparent; border: 1px dashed var(--amber-dark); color: var(--mp-text-2); -webkit-text-fill-color: var(--mp-text-2); text-align: center; cursor: not-allowed; opacity: 1; padding-left: 5px; }
:where(.pt-blk) .in.tbm-trigger {
  display: block; text-align: left; cursor: pointer; contain: inline-size; letter-spacing: normal; text-transform: none; padding-right: 22px;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%23b3a789' stroke-width='1.5'/%3E%3C/svg%3E"); background-repeat: no-repeat; background-position: right 7px center;
}
:where(.pt-blk) .in.tbm-trigger:disabled { cursor: not-allowed; opacity: .6; }
:where(.pt-blk) .in.tbm-trigger .tbm-lbl { margin: 0; padding: 0; line-height: 22px; }
:where(.pt-blk) .in.tbm-trigger .tbm-lbl::after { display: none; }
:where(.pt-blk) .in.tbm-trigger.tbm-trigger-open { outline: none; border-left-color: var(--red-stamp); box-shadow: 0 0 0 1px var(--amber); }
@media (pointer: coarse) { :where(.pt-blk) .in { min-height: 44px; } }
.pt-blk span.pt-num { cursor: default; }
.pt-blk .pt-del:disabled { opacity: .4; cursor: not-allowed; }
.ed-field.gs-def-row { flex-direction: row; flex-wrap: wrap; align-items: center; column-gap: 6px; row-gap: 8px; margin: 14px 0 10px; }
.ed-field.gs-def-row label { margin: 0; white-space: nowrap; }
.ed-field.gs-def-row input[type=text] { width: 72px; flex: none; }
.ed-field.gs-def-row .gs-def-u { margin-right: 10px; }
.gs-mg { display: flex; align-items: center; gap: 6px; }       /* la marge, à droite de la vitesse par défaut ; dessous, au bord gauche, quand la place manque */
.ed-field.gs-def-row .gs-mg input[type=text] { width: 52px; }
.ui-bandeau.amb .amb-t { display: block; }
.ui-bandeau.amb .amb-t b { font-weight: 700; }
.ui-bandeau.amb .amb-apply { display: block; margin-top: 10px; }
[data-nav-amb] .ui-bandeau + .ui-bandeau { margin-top: 8px; }
.tm-redmsg b { font-weight: 700; }
.tm-redmsg div + div { margin-top: 4px; }

/* Horaires */
.dc-times { display: grid; gap: 4px; }
.dc-trow {
  display: flex; justify-content: space-between; align-items: baseline; gap: 8px;
  border-bottom: 1px dotted var(--dc-dot);
  padding: 2px;
}
.dc-tl {
  font: 500 15px/1 var(--dc-fo); letter-spacing: .12em; text-transform: uppercase;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; flex: 1 1 auto; min-width: 0;
}
.dc-tv { font: 400 28px/1.05 var(--dc-fm); white-space: nowrap; flex: 0 0 auto; }

/* Tableaux */
.dc-tab { width: 100%; border-collapse: collapse; table-layout: fixed; }
.dc-tab th {
  font: 500 13px/1 var(--dc-fo); letter-spacing: .1em;
  text-align: left; padding: 4px 6px; opacity: .75;
  white-space: nowrap; overflow: hidden;
}
.dc-tab td {
  font: 400 22px/1.2 var(--dc-fm); padding: 3px 6px;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.dc-tab .r { text-align: right; }
.dc-tab tbody tr:nth-child(even) td { background: var(--dc-alt); }

/* Équipages */
.dc-crew td.nm { font-family: var(--dc-fo); font-weight: 500; letter-spacing: .05em; }
.dc-tab td.dc-names { white-space: normal; overflow-wrap: anywhere; }

/* Navigation */
.dc-navc td.cc { font-size: 20px; letter-spacing: .02em; text-align: left; text-overflow: clip; }
.dc-navc th.cc { text-align: left; }
.dc-refs th:nth-child(5), .dc-refs td:nth-child(5) { padding-left: 18px; }
.dc-nav td.nm { font-family: var(--dc-fo); font-weight: 500; font-size: 21px; letter-spacing: .04em; }
.dc-nav td.nt { font-family: var(--dc-fo); font-weight: 500; font-size: 17px; opacity: .85; }
.dc-nav td .alr { font-size: .6em; letter-spacing: .04em; opacity: .85; white-space: nowrap; }

/* Radio : rangées alternées recommencées à chaque poste, filet plein entre deux postes */
.dc-radio td.us { font-family: var(--dc-fo); font-weight: 500; font-size: 18px; letter-spacing: .05em; text-transform: uppercase; }
.dc-radio td.fq { font-size: 24px; }
.dc-radio td.md { font-size: 14px; opacity: .7; }
.dc-radio tr.rsep td { font: 500 15px/1 var(--dc-fo); letter-spacing: .12em; color: var(--dc-acc); padding-top: 8px; background: none !important; }
.dc-radio tbody tr:nth-child(even) td { background: none; }
.dc-radio tbody tr.z td { background: var(--dc-alt); }
.dc-radio tr.rsep-n td, .dc-radio tr.pn td { border-top: 1px solid var(--dc-dot); padding-top: 10px; }

/* Page Radios : chaque poste, ses canaux sur 3 colonnes */
.dc-rposte-n { margin-top: 12px; padding-top: 4px; border-top: 1px solid var(--dc-dot); }
.dc-rname { font: 500 15px/1 var(--dc-fo); letter-spacing: .12em; color: var(--dc-acc); padding: 8px 0 4px 0; }
.dc-rcols { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0 14px; align-items: start; }
.dc-rcols > div { min-width: 0; }
.dc-radio3 th, .dc-radio3 td { padding-left: 4px; padding-right: 4px; }
.dc-radio3 td { padding-top: 2px; padding-bottom: 2px; }
.dc-rheads { margin-bottom: 2px; }
.dc-radio3 td.fq { text-overflow: clip; }

/* Terrains : aucun texte coupé (lot mp-dg-terrains-liste). Les colonnes suivent leur contenu (tableau en largeur automatique, aucune largeur fixée : les largeurs de <col> du balisage sont des repères, celles-ci priment) :
   le rôle ne se coupe jamais ; le nom passe à la ligne aux espaces et aux tirets et, en dernier recours seulement, se coupe entre deux lettres ; l'OACI prend sa largeur minimale (quatre caractères au moins) et se coupe entre deux lettres quand la place manque ; la piste se coupe après les virgules seulement
   (« 23L/05R » reste sur une ligne) ; la fréquence se coupe aux espaces seulement, jamais dans un nombre ; la rangée grandit. Le tableau des lignes à remplir (classe dc-blank, posée au rendu) garde ses colonnes fixes et ses marges. */
.dc-fields td.ro { font-family: var(--dc-fo); font-weight: 500; color: var(--dc-acc); text-transform: uppercase; }
.dc-fields td.nm { font-family: var(--dc-fo); font-weight: 500; font-size: 18px; }
.dc-tab.dc-fields:not(.dc-blank) { table-layout: auto; }
.dc-fields:not(.dc-blank) col { width: auto !important; }
.dc-fields:not(.dc-blank) col:nth-child(1), .dc-fields:not(.dc-blank) col:nth-child(2), .dc-fields:not(.dc-blank) col:nth-child(4), .dc-fields:not(.dc-blank) col:nth-child(5) { width: 1px !important; }       /* la largeur de leur plus long élément insécable (l'OACI : au moins quatre caractères) ; le nom prend le reste */
.dc-fields:not(.dc-blank) th, .dc-fields:not(.dc-blank) td { padding-left: 6px; padding-right: 6px; padding-top: 2px; padding-bottom: 2px; }       /* trois pistes sur trois lignes ne font pas déborder la page */
.dc-fields:not(.dc-blank) td { white-space: normal; overflow: visible; text-overflow: clip; overflow-wrap: anywhere; }
.dc-fields:not(.dc-blank) td.ro { white-space: nowrap; overflow-wrap: normal; }
.dc-fields:not(.dc-blank) td:nth-child(4), .dc-fields:not(.dc-blank) td:last-child { overflow-wrap: normal; word-break: normal; }
.dc-fields:not(.dc-blank) td:nth-child(4) { line-height: 1; }
.dc-fields:not(.dc-blank) td:nth-child(2) { min-width: calc(4ch + 14px); }       /* un code OACI de quatre lettres ne se coupe jamais */
.dc-fields:not(.dc-blank) td { font-size: 18px; }       /* une seule taille pour toutes les cellules, l'étiquette comprise */
/* Balises — terrains (lot mp-dg) : le rôle comme à la boîte Terrains, le nom du terrain comme les noms des tableaux, l'indicatif en gras */
.dc-bcn td.ro { font-family: var(--dc-fo); font-weight: 500; color: var(--dc-acc); text-transform: uppercase; }
.dc-bcn td.nm { font-family: var(--dc-fo); font-weight: 500; letter-spacing: .04em; }
.dc-bcn td.bc { font-family: var(--dc-fo); font-weight: 700; letter-spacing: .06em; }
.dc-fields:not(.dc-blank) th:nth-child(n+3), .dc-fields:not(.dc-blank) td:nth-child(n+3) { border-left: 1px solid var(--dc-sep); }       /* un filet léger entre le nom, la piste et la fréquence ; aucun entre l'étiquette et l'OACI */

/* Météo : quatre paires sur deux colonnes, valeur calée à droite, filet pointillé dessous */
.dc-metar {
  background: var(--dc-metar);
  font: 400 14px/1.3 var(--dc-fm);
  padding: 4px 6px; margin-bottom: 4px;
  overflow-wrap: anywhere;
}
.dc-wgrid { display: grid; grid-template-columns: 1fr 1fr; column-gap: 0; }
.dc-wgrid .wp:nth-child(odd) { margin-right: 8px; }
.dc-wgrid .wp:nth-child(even) { border-left: 1px solid var(--dc-sep); padding-left: 9px; }
.dc-wgrid .wp {
  display: flex; justify-content: space-between; align-items: baseline;
  border-bottom: 1px dotted var(--dc-dot); padding: 2px; min-width: 0;
}
.dc-wgrid .wp.wp0 { border-bottom: 0; }
.dc-wgrid .wl { font: 500 13px/1 var(--dc-fo); letter-spacing: .12em; text-transform: uppercase; white-space: nowrap; margin-right: calc(8px - .12em); }
.dc-wgrid .wv { font: 400 19px/1.1 var(--dc-fm); white-space: nowrap; }

/* Carburant · Emport : le carburant sur une ligne en haut (JOKER et BINGO côte à côte, une seule valeur reste dans sa moitié), l'emport en dessous sur toute la largeur de la boîte */
.dc-fuelwrap { min-width: 0; }
.dc-fuel { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); column-gap: 14px; align-items: start; }
.dc-fuelwrap > .dc-fuel + * { margin-top: 8px; }
.dc-fp {
  display: flex; justify-content: space-between; align-items: baseline;
  border-bottom: 1px dotted var(--dc-dot); padding: 2px;
}
.dc-fp .fl { font: 500 15px/1 var(--dc-fo); letter-spacing: .12em; text-transform: uppercase; }
.dc-fp .fv { font: 400 21px/1.1 var(--dc-fm); white-space: nowrap; }
.dc-load { list-style: none; min-width: 0; }
.dc-load li { font: 400 19px/1.4 var(--dc-fm); display: flex; }
.dc-load .bl { flex: 0 0 2ch; color: var(--dc-acc); }
.dc-load .lx { flex: 1 1 auto; min-width: 0; overflow-wrap: anywhere; }

/* Menaces · Notes */
.dc-chips { display: flex; flex-wrap: wrap; gap: 6px; }
.dc-chip {
  display: block;
  border: 2px solid var(--dc-hi); color: var(--dc-hi);
  font: 500 18px/1 var(--dc-fo); letter-spacing: .06em;
  padding: 5px 8px; text-transform: uppercase; white-space: nowrap;
}
.dc-notes { margin-top: 9px; font: 500 17px/1.35 var(--dc-fo); letter-spacing: .02em; white-space: pre-line; overflow-wrap: anywhere; }

/* Boîtes vides : titres et lignes à compléter à la main. Toute ligne ou rangée vide mesure 24 px de haut, filet pointillé de 1 px compris ; le filet
   est de l'encre de la page, en mode jour comme en mode nuit ; les rangées alternées des tableaux gardent leur fond. */
tr.dc-bl td.nt, tr.dc-bl td.md { opacity: 1; }
tr.dc-bl td { height: 24px; padding-top: 0; padding-bottom: 0; line-height: 22px; border-bottom: 1px dotted var(--dc-ink); }
div.dc-bl, li.dc-bl, p.dc-bl { height: 24px; border-bottom: 1px dotted var(--dc-ink); margin: 0; overflow: hidden; }
.dc-wgrid .wp.dc-bl { border-bottom-color: var(--dc-ink); }


/* ---------- Barre du haut commune aux sept modules (lot mp-imports-suite) ----------
   La marque du Flight Configurator : le titre et son sous-titre à l'accent du module dès 1274 px, le sigle seul en dessous (à toutes les largeurs) ;
   la version avec le titre ; le tampon de décor dès 1910 px. Seuils mesurés dans le shell avec un tampon d'escadre « TEST WING », en français et en anglais,
   en paysage et en portrait (lot mp-ui-disposition : Jour | Nuit et les unités sont passés dans « Affichage », « Ouvrir » ouvre une datacard ou importe, le bouton « Briefing » a disparu de la barre,
   la barre ne défile plus dès 1005 px ; chaque seuil est la plus petite largeur à partir de laquelle la barre tient avec ce qui précède : le français, plus large, donne le seuil).
   Avec « TEST WING », en français, la barre pleine faisait 1 930 px (1 926 avec les marges à 8) : elle en fait 1 912 depuis l'interlettrage de .tb-classif à 2,5 px, donc aucune étape à 1 920 px, avec 8 px de marge */
.tb-brand-main, .tb-brand-short { color: #a3a0e0; }
.tb-brand-short { display: none; font-family: var(--f-stencil); font-size: 16px; font-weight: 700; letter-spacing: 3px; white-space: nowrap; }
.tb-classif { font-family: var(--f-stencil); font-weight: 400; font-size: 12px; letter-spacing: 1.5px; color: var(--red-faded); border: 1px solid var(--red-faded); padding: 4px 8px; white-space: nowrap; flex-shrink: 0; }   /* interlettrage 1,5 px et non 2, marges 8 et non 10 : la barre pleine en français, avec le tampon « TEST WING », tient à 1 920 px (voir le commentaire des seuils) */
.tb-lang-btn svg { display: block; }
.tb-brand-sub { font-weight: 500; }
/* Le texte des boutons s'affiche s'il tient, sinon l'icône seule : règle commune du bloc d'interface (classes tb-st5, tb-st6) ; ici seulement les marges resserrées */
@media (max-width: 1599.98px) { .tb-btn { padding: 0 10px; } }
@media (max-width: 1599.98px) {
  /* le sélecteur de thème se resserre */
  .tb-select { max-width: 124px; padding: 0 26px 0 8px; text-overflow: ellipsis; overflow: hidden; }
}

/* ============ GROUPES PARTAGÉS (maquette) : liste des cartes, groupe, équipage, radios par type, emport ============ */
.cr-tag { font-family: var(--f-ui); font-size: 12px; font-weight: 500; letter-spacing: 1.5px; text-transform: uppercase; padding: 2px 7px; border: 1px solid; white-space: nowrap; }
.cr-tag.linked { color: var(--amber); border-color: var(--amber-dark); }
.cr-tag.free { color: var(--mp-text-2); border-color: var(--khaki); border-style: dashed; }
.cr-tag.gone { color: #e8806a; border-color: var(--red-faded); }

/* La boîte « Groupe et équipage » : champs partagés avec le Flight Configurator (pastille FC) sur une carte liée */
.sh {
  display: inline-block; padding: 0 4px; margin-left: 2px; font-size: 12px; line-height: 15px; letter-spacing: 1px;
  color: var(--olive-deep); background: var(--amber); border-radius: 2px;
}
.ed-field label .sh { align-self: center; }
.li-u { padding: 6px 8px; row-gap: 6px; }
.li-u > .li-ctl { grid-row: 1 / span 2; }
.li-u > .li-main > :nth-child(2) { grid-column: 1; }
.li-u .ed-btn-icon { min-width: 44px; min-height: 44px; }
.li-u .li-grid { gap: 6px; }
.cr-flag { color: var(--mp-warn); border-color: var(--red-faded); }
.li-u .ed-field { gap: 3px; }
.li-uh { display: flex; align-items: center; gap: 8px; }
.li-ut { font-family: var(--f-stencil); font-weight: 700; font-size: 12px; letter-spacing: 2px; color: var(--amber); }
.snap-tag { font-family: var(--f-ui); font-size: 12px; letter-spacing: 1.2px; text-transform: uppercase; padding: 1px 6px; border: 1px solid var(--khaki); color: var(--mp-text-2); }

/* Radios : un encadré par type */
.rt-box { border: 1px solid var(--khaki); background: rgba(0, 0, 0, .14); padding: 10px; display: flex; flex-direction: column; gap: 10px; min-width: 0; }
.rt-h { display: flex; flex-direction: column; gap: 2px; font-weight: 400; }
.rt-t { font-family: var(--f-stencil); font-weight: 700; font-size: 13px; letter-spacing: 2px; color: var(--amber); }
.rt-u { font-family: var(--f-ui); font-size: 12px; letter-spacing: .8px; color: var(--mp-text-2); }
.rt-post { display: flex; flex-direction: column; gap: 6px; padding-top: 8px; border-top: 1px dashed var(--khaki); }
.rt-ph { font-family: var(--f-ui); font-weight: 700; font-size: 12px; letter-spacing: 1.8px; text-transform: uppercase; color: var(--paper); }
.rc-row { display: flex; flex-direction: column; gap: 4px; padding: 6px 8px; border: 1px solid transparent; border-left: 3px solid var(--khaki); background: rgba(0, 0, 0, .12); min-width: 0; }
.rc-row.on { border-color: var(--amber-dark); border-left-color: var(--amber); background: rgba(192, 137, 42, .10); }
.rc-top { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; }
.rc-ch { flex: 0 0 auto; min-width: 46px; font-family: var(--f-stencil); font-weight: 700; font-size: 13px; letter-spacing: 1.5px; color: var(--amber); }
.rc-freq { flex: 1 1 110px; min-width: 96px; }
.rc-freq input[type=text] { min-height: 44px; }
.rc-on { flex: 0 0 auto; display: inline-flex; align-items: center; gap: 6px; min-height: 44px; padding: 0 4px; cursor: pointer; font-family: var(--f-ui); font-size: 12px; font-weight: 700; letter-spacing: .8px; text-transform: uppercase; color: var(--paper); }
.rc-var { font-family: var(--f-ui); font-size: 12px; letter-spacing: 1px; color: var(--amber); margin-left: 56px; }
.rc-var::before { content: '⚠ '; }
.rc-extra { display: none; grid-template-columns: 1fr 1fr; gap: 8px; }
.rc-row.on .rc-extra { display: grid; }

/* Emport du Flight Configurator : tableaux sans dessin */
.ed-chk { display: flex; align-items: center; gap: 10px; min-height: 44px; cursor: pointer; font-family: var(--f-ui); font-weight: 700; font-size: 12px; letter-spacing: 1.5px; text-transform: uppercase; color: var(--amber); }
.lo-grp { border: 1px solid var(--khaki); background: rgba(0, 0, 0, .14); padding: 8px 10px; min-width: 0; }
.lo-t { font-family: var(--f-stencil); font-weight: 700; font-size: 13px; letter-spacing: 2px; color: var(--amber); margin-bottom: 6px; overflow-wrap: anywhere; }
.lo-tab { width: 100%; border-collapse: collapse; table-layout: fixed; font-family: var(--f-typewriter); font-size: 12px; color: var(--paper); }
.lo-tab th { font-family: var(--f-ui); font-size: 12px; letter-spacing: 1.5px; text-align: left; color: var(--mp-text-2); padding: 3px 6px; border-bottom: 1px solid var(--khaki); }
.lo-tab td { padding: 4px 6px; vertical-align: top; overflow-wrap: anywhere; border-bottom: 1px dotted rgba(168, 154, 114, .35); }
.lo-tab td.n, .lo-tab th:first-child { text-align: center; }

/* Fenêtres (nouvelle datacard, rattacher, supprimer) */
.grp-p { font-size: 13px; line-height: 1.45; margin: 0 0 12px; }
.grp-p.grp-empty { font-weight: 700; }
.grp-opt { display: flex; align-items: center; gap: 10px; min-height: 44px; padding: 6px 8px; border: 1px solid var(--khaki); margin-bottom: 6px; cursor: pointer; font-size: 13px; }
.grp-nm { font-weight: 700; overflow-wrap: anywhere; min-width: 0; }
.grp-sub { margin-left: auto; font-size: 12px; opacity: .75; }

/* La carte : emport en tableaux */
.dc-lo { min-width: 0; }
.dc-lo + .dc-lo { margin-top: 10px; }
.dc-lo-t { font: 500 15px/1 var(--dc-fo); letter-spacing: .12em; color: var(--dc-acc); padding: 2px 0 6px 0; overflow-wrap: anywhere; }
.dc-lot td { font: 400 17px/1.25 var(--dc-fm); white-space: normal; overflow-wrap: anywhere; vertical-align: top; text-overflow: clip; }
.dc-lot td.n, .dc-lot th:first-child { text-align: left; }
/* l'impression : la colonne N° prend la largeur de son plus long texte, sans retour à la ligne ; CHARGE prend le reste */
.dc-lot { table-layout: auto; }
.dc-lot th:first-child, .dc-lot td.n { width: 1%; white-space: nowrap; overflow-wrap: normal; }
.dc-lo-n { font: 400 15px/1.3 var(--dc-fm); color: var(--dc-hi); margin-top: 6px; }

/* ============ TABLETTE < 1 024 px ============ */
@media (max-width: 1023.98px) {
  .tb-btn { padding: 0 8px; }
  .tb-select { max-width: 120px; padding: 0 26px 0 8px; text-overflow: ellipsis; overflow: hidden; }

  .app { grid-template-columns: 1fr; bottom: calc(68px + env(safe-area-inset-bottom, 0px)); }
  .app .editor, .app .preview-wrap { display: none; }
  body[data-active-tab="preview"] .preview-wrap { display: block; }
  body:not([data-active-tab="preview"]) .editor { display: block; }
  body:not([data-active-tab="preview"]) .ed-section { display: none; }
__TAB_SECTION_RULES__
  .preview-wrap { padding: 16px 8px 30px 8px; }

  /* Barre du haut : une seule ligne, qui défile au doigt ; un fondu signale le bord qui déborde */
  .toolbar {
    --fade-w: 22px;
    overflow-x: auto;
    overflow-y: hidden;
    flex-wrap: nowrap;
    scrollbar-width: none;
    -webkit-overflow-scrolling: touch;
    overscroll-behavior-x: contain;
    touch-action: pan-x;
  }
  .toolbar { --fade-gap: 8px; }
  .toolbar::-webkit-scrollbar { display: none; }
  .toolbar > * { flex-shrink: 0; }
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
  .toolbar.fade-l::before,
  .toolbar.fade-r::after { opacity: 1; }
}
/* un horaire « autre », sous 480 px : deux rangées (libellé et ↑ ↓ × ; l'heure sur toute la largeur) */
@media (max-width: 479.98px) {
  .tm-top { display: contents; }
  .tm-top > :first-child { grid-column: 1; grid-row: 1; }
  .tm-top > :nth-child(2) { grid-column: 1 / -1; grid-row: 2; }
  .tm-top > :nth-child(2) input { min-width: 0; }
}
@media (max-width: 719.98px) {
  .tb-btn { padding: 0 6px; min-width: 38px; height: 38px; }
  .ed-field-row, .ed-field-row.three, .li-grid.g2, .li-grid.g3, .li-grid.g4, .li-grid.g5 { grid-template-columns: 1fr 1fr; }
  .editor { padding: 12px 12px 24px 12px; }
  .rc-extra { grid-template-columns: 1fr; }
}

/* au doigt, au téléphone : les champs étroits des grilles de lignes (horaires…) gardent leur valeur entière à 16 px, en prenant moins de marge de chaque côté */
@media (pointer: coarse) and (max-width: 719.98px) {
  .li-grid .ed-field input[type=text], .li-grid .ed-field input[type=number] { padding-left: 8px; padding-right: 6px; }
}

/* ============ IMPRESSION : une feuille A4 portrait par page de datacard ============ */
#print-root { display: none; }
#measure-root {
  position: fixed;
  left: -12000px;
  top: 0;
  width: 1000px;
  visibility: hidden;
  pointer-events: none;
  z-index: -1;
}
@page { size: A4 portrait; margin: 0; }
@media print {
  html, body { height: auto; overflow: visible; background: #ffffff; }
  .toolbar, .app, .tab-bar, .ui-modal, #measure-root { display: none !important; }
  #print-root { display: block; }
  .dc-psheet {
    width: 210mm;
    height: 297mm;
    overflow: hidden;
    position: relative;
    break-after: page;
    page-break-after: always;
    background: var(--dc-pg);
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }
  .dc-psheet:last-child { break-after: auto; page-break-after: auto; }
  .dc-psheet[data-mode="day"] { --dc-pg: #f1ecdf; }
  .dc-psheet[data-mode="night"] { --dc-pg: #121310; }
  .dc-psheet > .dc-page {
    transform: scale(0.793701, 0.793853);
    transform-origin: 0 0;
  }
}
"""

# Salle des cartes : la datacard (.dc-page, l'aperçu et les pages d'export) dans la structure de la page du BG, sous cartes-nuit et cartes-jour seulement ; sous les quatre autres thèmes, rien de ce qui suit ne s'applique.
# Les deux palettes de page (nuit : marine, jour : blanc de carte) sont posées sur les jetons --dc-* de chaque mode ; blocs sans cadre, titre sur une bande, étiquettes au trait, tableaux à filets.
CARTES_DG_CSS = r"""
/* ============ SALLE DES CARTES : l'éditeur ============ */
body[data-theme^="cartes-"] .editor .sh { background: transparent !important; color: var(--c-tx2) !important; border: 1px solid var(--c-filet) !important; border-radius: 2px !important; }       /* la pastille « FC » d'un champ repris du paquet : une étiquette au trait */
/* ============ SALLE DES CARTES : la datacard ============ */
body[data-theme^="cartes-"] .dc-page[data-mode="night"], body[data-theme^="cartes-"] .dc-psheet[data-mode="night"] {
  --dc-pg: #0f192c; --dc-ink: #e9e4d6; --dc-blk: transparent; --dc-bd: #2a3d5e; --dc-bh-bg: transparent; --dc-bh-fg: #e9e4d6;
  --dc-band-bg: transparent; --dc-band-fg: #a9b4c6; --dc-alt: #16243d; --dc-acc: #d4af55; --dc-hi: #ff7a6b; --dc-mod: #e0a43c; --dc-lo: #7fcf9a;
  --dc-dot: #2a3d5e; --dc-metar: #16243d; --dc-muted: #a9b4c6; --dc-pill-fg: #0d1626; --dc-rule: #2a3d5e; --dc-sep: rgba(169,180,198,.22); }
body[data-theme^="cartes-"] .dc-page:not([data-mode="night"]), body[data-theme^="cartes-"] .dc-psheet:not([data-mode="night"]) {
  --dc-pg: #fbfaf6; --dc-ink: #14213d; --dc-blk: transparent; --dc-bd: #cfcabb; --dc-bh-bg: transparent; --dc-bh-fg: #14213d;
  --dc-band-bg: transparent; --dc-band-fg: #4a5670; --dc-alt: #eef0f3; --dc-acc: #7d5f0e; --dc-hi: #b3261e; --dc-mod: #8a4503; --dc-lo: #2a6b45;
  --dc-dot: #cfcabb; --dc-metar: #eef0f3; --dc-muted: #4a5670; --dc-pill-fg: #fbfaf6; --dc-rule: #cfcabb; --dc-sep: rgba(20,33,61,.14); }
body[data-theme^="cartes-"] .dc-page { --dc-fo: 'Barlow Condensed', 'Arial Narrow', sans-serif; --dc-fm: 'B612', Arial, sans-serif; --dc-fs: 'Barlow Condensed', 'Arial Narrow', sans-serif; font-variant-numeric: tabular-nums; }
/* le haut et le pied : la classification en étiquette au trait rouge, la référence et la page au texte secondaire ; le pied en une ligne sur un filet */
body[data-theme^="cartes-"] .dc-page :is(.dc-top, .dc-foot) { background: transparent; font: 400 13px/32px 'B612 Mono', monospace; letter-spacing: 0; text-transform: none; }
body[data-theme^="cartes-"] .dc-page .dc-top > span:first-child { color: var(--dc-hi); border: 1px solid var(--dc-hi); border-radius: 2px; padding: 0 8px; font: 700 12px/22px 'B612', sans-serif; letter-spacing: .08em; text-transform: uppercase; }
body[data-theme^="cartes-"] .dc-page .dc-foot { justify-content: flex-start; gap: 0; border-top: 1px solid var(--dc-rule); }
body[data-theme^="cartes-"] .dc-page .dc-foot > span + span::before { content: '·'; margin: 0 10px; color: var(--dc-muted); }
/* l'en-tête : un double filet, l'indicatif et « Datacard » en Barlow Condensed, la menace en étiquette au trait */
body[data-theme^="cartes-"] .dc-page .dc-head { border-bottom: 3px double var(--dc-rule); }
body[data-theme^="cartes-"] .dc-page .dc-cs { font: 600 84px/.9 'Barlow Condensed', sans-serif; letter-spacing: 0; }
body[data-theme^="cartes-"] .dc-page .dc-head2 .dc-cs { font-size: 48px; }
body[data-theme^="cartes-"] .dc-page :is(.dc-sub, .dc-op) { font: 400 18px/1.3 'B612', sans-serif; letter-spacing: 0; text-transform: none; color: var(--dc-muted); }
body[data-theme^="cartes-"] .dc-page .dc-ttl { font: 600 34px/1 'Barlow Condensed', sans-serif; letter-spacing: 0; text-transform: none; }
body[data-theme^="cartes-"] .dc-page .dc-dt { font: 700 20px/1.3 'B612', sans-serif; }
body[data-theme^="cartes-"] .dc-page .dc-pill { background: transparent; border: 1.5px solid currentColor; border-radius: 2px; font: 700 14px/1.2 'B612', sans-serif; letter-spacing: .06em; padding: 4px 10px; }
body[data-theme^="cartes-"] .dc-page .dc-pill.thr-high { color: var(--dc-hi); }
body[data-theme^="cartes-"] .dc-page .dc-pill.thr-moderate { color: var(--dc-mod); }
body[data-theme^="cartes-"] .dc-page .dc-pill.thr-low { color: var(--dc-lo); }
/* les blocs : ni cadre ni fond ; le titre sur une bande, une pastille or à gauche */
body[data-theme^="cartes-"] .dc-page .dc-block { border: 0; background: transparent; padding: 0; }
body[data-theme^="cartes-"] .dc-page .dc-bh { display: flex; align-items: center; gap: 10px; background: var(--dc-alt); color: var(--dc-ink); margin: 4px 0 6px 0; padding: 6px 10px; border-radius: 2px;
  font: 700 15px/1.2 'B612', sans-serif; letter-spacing: 0; text-transform: none; }
body[data-theme^="cartes-"] .dc-page .dc-bh::before { content: ''; flex: none; width: 10px; height: 10px; border: 2px solid var(--dc-acc); border-radius: 50%; }
/* les tableaux : des filets, plus de rangées alternées ; les libellés au texte secondaire, les valeurs en gras */
body[data-theme^="cartes-"] .dc-page .dc-tab th { font: 400 13px/1 'B612', sans-serif; letter-spacing: 0; text-transform: none; opacity: 1; color: var(--dc-muted); border-bottom: 1px solid var(--dc-muted); }
body[data-theme^="cartes-"] .dc-page .dc-tab td { border-bottom: 1px solid var(--dc-rule); }
body[data-theme^="cartes-"] .dc-page .dc-tab tbody tr td { background: transparent; }
body[data-theme^="cartes-"] .dc-page :is(.dc-tl, .dc-wgrid .wl, .dc-fp .fl, .dc-radio tr.rsep td, .dc-rname) { font-family: 'B612', sans-serif; font-weight: 400; letter-spacing: 0; text-transform: none; color: var(--dc-muted); }
body[data-theme^="cartes-"] .dc-page :is(.dc-trow, .dc-wgrid .wp, .dc-fp) { border-bottom: 1px solid var(--dc-rule); }
body[data-theme^="cartes-"] .dc-page :is(.dc-tv, .dc-wgrid .wv, .dc-fp .fv) { font-weight: 700; }
body[data-theme^="cartes-"] .dc-page :is(.dc-radio td.us, .dc-fields td.ro, .dc-bcn td.ro) { text-transform: none; letter-spacing: 0; }
body[data-theme^="cartes-"] .dc-page .dc-metar { font-family: 'B612 Mono', monospace; border-radius: 3px; }
body[data-theme^="cartes-"] .dc-page :is(.dc-obj, .dc-steps li) { font-family: 'B612', sans-serif; font-size: 17px; letter-spacing: 0; }
body[data-theme^="cartes-"] .dc-page .dc-chip { border-width: 1.5px; border-radius: 2px; }
@media screen { body[data-theme^="cartes-"] :is(.preview-wrap, #preview) { background-color: var(--c-fond) !important; } }       /* à l'écran seulement : l'impression garde son blanc */
body[data-theme^="cartes-"] .dc-sheet { box-shadow: 0 16px 40px rgba(0,0,0,.35); outline: 1px solid var(--c-filet); }
"""

# Archives : la datacard au trait (mêmes blocs, mêmes tailles, même disposition ; blocs numérotés), posée sur le sous-main. Le mode de la page (jour, nuit) décide de ses couleurs, jamais le thème de l'interface.
# Tailles : seuls l'objectif, les étapes (18 px, en Courier) et le titre (30 px) descendent.
ARCHIVES_DG_CSS = r"""
body[data-theme^="archives-"] .editor :is(.rc-top, .rc-extra) .ed-field > input { border-bottom-color: var(--ar-encre2) !important; }
@media screen { body[data-theme^="archives-"] :is(.preview-wrap, #preview) { background-color: var(--ar-sous) !important; } }
/* ============ ARCHIVES : la datacard ============ */
body[data-theme^="archives-"] :is(.dc-page, .dc-psheet):not([data-mode="night"]) {
  --dc-pg: #efe9d8; --dc-ink: #1b1a17; --dc-blk: transparent; --dc-bd: #1b1a17; --dc-bh-bg: transparent; --dc-bh-fg: #1b1a17;
  --dc-band-bg: transparent; --dc-band-fg: #4f4a3e; --dc-alt: transparent; --dc-acc: #1b1a17; --dc-hi: #9a1e16; --dc-mod: #8a4503; --dc-lo: #2a6b45;
  --dc-dot: #c9c0a8; --dc-metar: transparent; --dc-muted: #4f4a3e; --dc-pill-fg: #efe9d8; --dc-rule: #1b1a17; --dc-sep: #c9c0a8; }
body[data-theme^="archives-"] :is(.dc-page, .dc-psheet)[data-mode="night"] {
  --dc-pg: #121722; --dc-ink: #dcd6c4; --dc-blk: transparent; --dc-bd: #6d7387; --dc-bh-bg: transparent; --dc-bh-fg: #dcd6c4;
  --dc-band-bg: transparent; --dc-band-fg: #a7a394; --dc-alt: transparent; --dc-acc: #dcd6c4; --dc-hi: #ec7a6c; --dc-mod: #e0a43c; --dc-lo: #7fcf9a;
  --dc-dot: #353e57; --dc-metar: transparent; --dc-muted: #a7a394; --dc-pill-fg: #121722; --dc-rule: #6d7387; --dc-sep: #353e57; }
body[data-theme^="archives-"] .dc-page { --dc-fo: 'Barlow Condensed', 'Arial Narrow', sans-serif; --dc-fm: 'Courier Prime', 'Courier New', monospace; --dc-fs: 'Big Shoulders Stencil Display', 'Impact', sans-serif; }
body[data-theme^="archives-"] .dc-psheet { color: var(--dc-ink); }
body[data-theme^="archives-"] .dc-page .dc-top > span:first-child { color: var(--dc-hi); letter-spacing: .3em; }
body[data-theme^="archives-"] .dc-page .dc-head { border-bottom: 2px solid var(--dc-ink); }
body[data-theme^="archives-"] .dc-page .dc-cs { font-family: var(--dc-fs); font-weight: 800; letter-spacing: .02em; }
body[data-theme^="archives-"] .dc-page .dc-ttl { font: 600 30px/1 var(--dc-fo); letter-spacing: .16em; color: var(--dc-ink); }
body[data-theme^="archives-"] .dc-page .dc-pill { background: none; border: 3px solid currentColor; font-family: var(--dc-fs); letter-spacing: .08em; transform: rotate(-4deg); }
body[data-theme^="archives-"] .dc-page .dc-pill.thr-high { color: var(--dc-hi); }
body[data-theme^="archives-"] .dc-page .dc-pill.thr-moderate { color: var(--dc-mod); }
body[data-theme^="archives-"] .dc-page .dc-pill.thr-low { color: var(--dc-lo); }
body[data-theme^="archives-"] .dc-page .dc-body { counter-reset: bloc; }       /* le compte de départ d'une page suivante est écrit par le rendu (dgArNumber) */
body[data-theme^="archives-"] .dc-page .dc-block { border: 1px solid var(--dc-bd); counter-increment: bloc; }
body[data-theme^="archives-"] .dc-page .dc-bh { font: 600 17px/1.2 var(--dc-fo); letter-spacing: .06em; border-bottom: 1px solid var(--dc-bd); padding-top: 3.3px; padding-bottom: 3.3px; }       /* 28 px filet compris, comme sous Cold War OTAN */
body[data-theme^="archives-"] .dc-page .dc-bh::before { content: counter(bloc) '. '; }
body[data-theme^="archives-"] .dc-page .dc-tab th { border-bottom: 1px solid var(--dc-bd); }
body[data-theme^="archives-"] .dc-page .dc-tab td, body[data-theme^="archives-"] .dc-page .dc-trow { border-bottom: 1px solid var(--dc-sep); }
/* la hauteur de Cold War OTAN : le filet d'une rangée se paie sur le retrait du bas (un par famille de tableau), le cadre d'un bloc, plus fin, est rendu au retrait du bas du bloc */
body[data-theme^="archives-"] .dc-page .dc-block { padding-bottom: 11px; }
body[data-theme^="archives-"] .dc-page .dc-tab th { padding-bottom: 3px; }
body[data-theme^="archives-"] .dc-page .dc-tab td { padding-bottom: 2px; }
body[data-theme^="archives-"] .dc-page .dc-radio3 th { padding-bottom: 3px; }
body[data-theme^="archives-"] .dc-page .dc-radio3 td { padding-bottom: 1px; }
body[data-theme^="archives-"] .dc-page .dc-tab.dc-fields:not(.dc-blank) th, body[data-theme^="archives-"] .dc-page .dc-tab.dc-fields:not(.dc-blank) td { padding-bottom: 1px; }
body[data-theme^="archives-"] .dc-page tr.dc-bl td { padding-bottom: 0; }
body[data-theme^="archives-"] .dc-page .dc-trow.dc-bl, body[data-theme^="archives-"] .dc-page .dc-tab tr.dc-bl td { border-bottom: 1px dotted var(--dc-ink); }       /* les lignes à remplir : le pointillé à l'encre, pas le filet des rangées */
body[data-theme^="archives-"] .dc-page :is(.dc-tv, .dc-tab td.fq, .dc-crew td.nm, .dc-nav td.nm) { font-weight: 700; }
body[data-theme^="archives-"] .dc-page :is(.dc-obj, .dc-steps li) { font-family: var(--dc-fm); font-weight: 400; letter-spacing: 0; font-size: 18px; }
body[data-theme^="archives-"] .dc-page .dc-rname { color: var(--dc-ink) !important; font-weight: 600; }
body[data-theme^="archives-"] .dc-page .tm-amb { color: #1b1a17; }       /* la pastille orange d'une heure : l'encre sombre de jour comme de nuit */
"""

# Archives : le panneau en formulaire (ui_block.archives_form_css) ; ici ce qui est propre au Datacard Generator (@E : l'éditeur)
ARCHIVES_DG_FORM_CSS = r"""/* ============ ARCHIVES : le Datacard Generator ============ */
@E .pack-bar { background: none !important; border: 0 !important; border-bottom: 1px solid var(--ar-regle2) !important; padding: 12px 0 8px !important; margin: 0 !important; }
@E .pk-trig { border: 1px solid var(--ar-encre) !important; background: transparent !important; font: 700 16px/1.2 var(--ar-type) !important; color: var(--ar-bleu) !important; }
@E .pk-name { font: 700 16px/1.2 var(--ar-type) !important; color: var(--ar-bleu) !important; }
@E .ed-list:not(.nav-pts) { counter-reset: none; border-top: 0; }
@E :is(.li-u, .rt-box, .nav-route) { background: none !important; border: 1px solid var(--ar-encre) !important; padding: 10px 12px !important; margin: 0 0 -1px !important; }
@E :is(.li-ut, .rt-t, .rt-ph, .nr-name, .nav-oth-h, .rc-ch) { font: 600 16px/1.2 var(--ar-form) !important; letter-spacing: .04em !important; color: var(--ar-encre) !important; }
@E .rc-row { background: none !important; border: 0 !important; border-bottom: 1px dotted var(--ar-regle) !important; }
/* une unité : sa tête et sa croix sur une ligne, puis ses deux rangées, de même largeur, au même bord droit */
@E .li-u > .li-ctl { grid-row: 1; }
@E .li-u > .li-main > .li-grid { grid-column: 1 / -1; }
@E :where(.ed-coord, .rc-msg, .frz-on, .metar-check-label, .metar-more > summary, .nav-route .nr-k, .nav-route .nr-sub, .rt-u, .rc-var, .lo-tab th, .grp-sub) { font-size: 12px !important; }       /* rien sous 12 px (I3) ; :where : une règle du formulaire qui donne une taille garde la main */
"""


# Les sept onglets de la barre du bas sous 1 024 px, et les sections que chacun montre (l'ordre de l'éditeur : en-tête, groupe et équipage, mission, navigation et horaires, références, radio, terrains, météo, carburant et emport, menaces et notes, méta).
# Une seule source : les règles d'affichage ci-dessous et le script (DG_TAB_SECTIONS) en sont tirés.
SECTION_IDS = ['header', 'group', 'mission', 'nav', 'refs', 'radio', 'fields', 'weather', 'fuel', 'threats', 'meta']
TAB_SECTIONS = [('mission', ['header', 'mission']), ('group', ['group']), ('nav', ['nav', 'refs', 'fields']), ('radio', ['radio']), ('weather', ['weather', 'fuel', 'threats']), ('meta', ['meta'])]
assert sorted(x for _t, ss in TAB_SECTIONS for x in ss) == sorted(SECTION_IDS)
_tab_rules = '\n'.join(
    ',\n'.join(f'  body[data-active-tab="{t}"] .ed-section[data-section="{x}"]' for x in ss) + ' {\n    display: block;\n  }'
    for t, ss in TAB_SECTIONS
)
CSS = CSS.replace('__TAB_SECTION_RULES__', _tab_rules)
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

HTML = r"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0, viewport-fit=cover">
<meta name="theme-color" content="#1a1e10">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<title>Datacard Generator — Mission Plan</title>
<style>
__CSS__
</style>
<!-- html2canvas v1.4.1 — embarqué pour l'export PNG -->
<script>__LIB_HTML2CANVAS__</script>
<!-- JSZip v3.10.1 — embarqué pour l'export ZIP multi-pages -->
<script>__LIB_JSZIP__</script>
</head>
<body data-theme="cw-nato">

<!-- ===== TOOLBAR ===== -->
<header class="toolbar" role="toolbar" aria-label="Datacard Generator" data-i18n-aria-label="app.title">
  <div class="tb-brand">
    <span class="tb-brand-main">DATACARD GENERATOR</span>
    <span class="tb-brand-short" data-i18n="app.short"></span>
    <span class="tb-brand-sub" data-i18n="tb.subtitle">CARTES DE BORD</span>
  </div>
  <button type="button" class="tb-btn tb-file" id="btn-json-import" data-i18n-title="tb.json.import.tip" title="Ouvrir un travail de Mission Plan (JSON)" data-i18n-aria-label="tb.json.import.tip" aria-label="Ouvrir un travail de Mission Plan (JSON)">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v1H3z"/><path d="M3 10h19l-2 8a2 2 0 0 1-2 1.5H5a2 2 0 0 1-2-2z"/></svg>
    <span class="tb-btn-label" data-i18n="tb.json.import">Ouvrir…</span>
  </button>
  <input type="file" id="file-load" accept=".json,.zip,application/json,application/zip" hidden>
  <button class="tb-btn tb-file" id="btn-json-export" data-i18n-title="work.save.tip" title="Sauvegarder tout le travail de Mission Plan (JSON)" data-i18n-aria-label="work.save.tip" aria-label="Sauvegarder tout le travail de Mission Plan (JSON)">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 3h11l4 4v13a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z"/><path d="M8 3v5h7V3"/><rect x="7" y="13" width="10" height="8"/></svg>
    <span class="tb-btn-label" data-i18n="tb.json.export">Sauvegarder</span>
  </button>
  <button class="tb-btn tb-file" id="btn-print" data-tb-direct data-i18n-title="tb.export.tip" title="Exporter en PDF, en PNG ou vers le kneeboard">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>
    <span class="tb-btn-label" data-i18n="tb.export">Exporter</span>
  </button>
  <div class="tb-sep tb-files-end" aria-hidden="true"></div>
  <button type="button" class="tb-btn" id="btn-display" aria-haspopup="menu" aria-expanded="false" data-i18n-title="tb.display.tip" title="Version de la datacard et unités" data-i18n-aria-label="tb.display.tip" aria-label="Version de la datacard et unités">
    <svg class="dsp-eye" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M1.5 12S5.5 5 12 5s10.5 7 10.5 7-4 7-10.5 7S1.5 12 1.5 12z"/><circle cx="12" cy="12" r="3"/></svg>
    <span data-i18n="tb.display">Affichage</span>
    <svg class="dsp-chev" viewBox="0 0 10 6" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M1 1l4 4 4-4"/></svg>
    <i class="dsp-dot" id="dsp-dot" hidden></i>
  </button>
  <div class="tb-sep"></div>
  <span class="tb-label" data-i18n="tb.theatre">Théâtre</span>
  <select class="tb-sel" id="theatre" data-i18n-aria-label="tb.theatre" aria-label="Théâtre"></select>
  <div class="tb-sep"></div>
  <button class="tb-btn danger" id="btn-reset" data-i18n-title="tb.reset.tip" data-i18n-aria-label="tb.reset.tip" title="Tout effacer…" aria-label="Tout effacer…">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg>
    <span class="tb-btn-label" data-i18n="tb.reset">Effacer</span>
  </button>
  <select class="tb-select" id="theme-select" data-i18n-title="tb.theme.tip" title="Thème graphique" data-i18n-aria-label="tb.theme.tip" aria-label="Thème graphique">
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
  <div class="tb-classif">COCKPIT COPY // DO NOT REMOVE</div>
  <button class="tb-lang-btn" id="btn-lang" data-i18n-title="tb.lang.tip" title="Passer en anglais" data-i18n-aria-label="tb.lang.tip" aria-label="Passer en anglais"><svg viewBox="0 0 20 14" width="22" height="15" xmlns="http://www.w3.org/2000/svg"><rect width="20" height="14" fill="#012169"/><path d="M0,0 L20,14 M20,0 L0,14" stroke="#fff" stroke-width="2.8"/><path d="M0,0 L20,14 M20,0 L0,14" stroke="#C8102E" stroke-width="1.6"/><rect x="8" width="4" height="14" fill="#fff"/><rect y="5" width="20" height="4" fill="#fff"/><rect x="9" width="2" height="14" fill="#C8102E"/><rect y="6" width="20" height="2" fill="#C8102E"/></svg></button>
</header>

<!-- ===== FENÊTRE D'EXPORT (une fenêtre : format, pages, nom du fichier ; le contenu vient du bloc d'interface commun) ===== -->
<div class="ui-modal" id="export-modal" hidden role="dialog" aria-labelledby="export-modal-title" aria-modal="true">
  <div class="ui-backdrop" id="export-modal-backdrop"></div>
  <div class="ui-panel" role="document">
    <button type="button" class="ui-close" id="export-modal-close" data-i18n-aria-label="modal.close" aria-label="Fermer">×</button>
    <h2 class="ui-title" id="export-modal-title" data-i18n="ex.title">Exporter la datacard</h2>
    <div class="ui-xbody"></div>
  </div>
</div>

<!-- ===== FENÊTRE D'IMPORT (briefing ou fichier de route) ===== -->
<div class="ui-modal" id="import-modal" hidden role="dialog" aria-labelledby="import-modal-title" aria-modal="true">
  <div class="ui-backdrop" id="import-modal-backdrop"></div>
  <div class="ui-panel" role="document">
    <button type="button" class="ui-close" id="import-modal-close" data-i18n-aria-label="modal.close" aria-label="Fermer">×</button>
    <h2 class="ui-title" id="import-modal-title" data-i18n="imp.title">Importer dans la datacard</h2>
    <div class="bi-block">
      <label class="bi-src" id="bi-src-current-row"><input type="radio" name="bi-src" id="bi-src-current" value="current"><span data-i18n="imp.src.current">Briefing en cours</span></label>
      <div class="ui-note bi-note" id="bi-current-note" hidden></div>
      <label class="bi-src" id="bi-src-file-row"><input type="radio" name="bi-src" id="bi-src-file" value="file"><span data-i18n="imp.src.file">Sauvegarde du travail ou paquet de vol (.json, .zip)</span></label>
      <div class="bi-file" id="bi-file-zone" hidden>
        <button type="button" class="ui-btn bi-filebtn" id="bi-file-btn" data-i18n="imp.choose">Choisir un fichier…</button>
        <span class="bi-filename" id="bi-file-name"></span>
        <input type="file" id="file-briefing" accept=".json,.zip,application/json,application/zip" hidden>
      </div>
      <div class="ui-seg bi-part" id="bi-part" role="group" data-i18n-aria-label="bi.part" aria-label="Contenu à importer" hidden>
        <button type="button" class="ui-seg-btn" data-bi-part="brief" aria-pressed="true" data-i18n="bi.part.brief">Briefing</button>
        <button type="button" class="ui-seg-btn" data-bi-part="routes" aria-pressed="false" data-i18n="bi.part.routes">Routes</button>
      </div>
    </div>
    <div class="bi-block" id="bi-flights-block">
      <h3 data-i18n="imp.flights">Groupes à importer</h3>
      <div class="export-png-list" id="bi-list"></div>
    </div>
    <div class="bi-block" id="bi-route-block" hidden>
      <h3 data-i18n="imp.route.title">Route à importer</h3>
      <div class="ui-note bi-note bi-route-line" id="bi-route-line"></div>
      <label class="bi-src"><input type="radio" name="bi-route-mode" id="bi-route-fill" value="fill" checked><span data-i18n="imp.route.fill">Lier la carte à cette route</span></label>
      <div class="ui-note bi-note" data-i18n="imp.route.fillNote">La navigation de la carte devient cette route ; ses heures et notes déjà saisies ne suivent pas.</div>
      <label class="bi-src"><input type="radio" name="bi-route-mode" id="bi-route-new" value="new"><span data-i18n="imp.route.new">Nouvelle datacard</span></label>
      <label class="bi-src" id="bi-route-all-row" hidden><input type="radio" name="bi-route-mode" id="bi-route-all" value="all"><span id="bi-route-all-lbl"></span></label>
    </div>
    <div class="bi-block bi-groups">
      <div class="ui-note bi-note bi-groups-note" data-i18n="bi.groups.note">Les groupes (mission d'HQ, briefing, paquet de vol) s'importent par la fenêtre d'import commune : ils entrent dans la fiche des groupes, chacun avec sa datacard.</div>
      <button type="button" class="ui-btn bi-filebtn" id="bi-groups" data-i18n="pack.impgroups">Importer des groupes</button>
    </div>
    <div class="ui-actions">
      <button type="button" class="ui-btn" id="bi-cancel" data-i18n="imp.cancel">Annuler</button>
      <button type="button" class="ui-btn primary" id="bi-go" data-i18n="imp.go">Importer</button>
    </div>
  </div>
</div>

<!-- ===== FENÊTRE D'IMPORT COMMUNE (groupes) ===== -->
@@IMPORT_HTML@@

<!-- ===== APP ===== -->
<div class="app" id="app">
  <aside class="editor" id="editor">
    <div class="ar-form"><span data-i18n="ar.form">Formulaire DG-1</span><small data-i18n="ar.formSub">Datacard</small></div>
    <div class="pack-bar" id="pack-bar"></div>
    <div id="ed-sections"></div>
    <datalist id="tl-sugg"><option value="IP"></option><option value="TGT"></option></datalist>
  </aside>
  <main class="preview-wrap" id="preview-wrap">
    <div class="dc-warn" id="dc-warn" role="alert" hidden></div>
    <div id="preview"></div>
  </main>
  <button type="button" class="dg-full-btn" id="dg-full-btn" aria-pressed="false"></button>
</div>

<!-- ===== ONGLETS (tablette) ===== -->
<nav class="tab-bar ui-tabbar" id="tab-bar" role="tablist" aria-label="Datacard Generator" data-i18n-aria-label="app.title">
  <button type="button" data-tab="mission" role="tab" aria-selected="false"><span class="tab-ico">▣</span><span data-i18n="tab.mission">Mission</span></button>
  <button type="button" data-tab="group" role="tab" aria-selected="false"><span class="tab-ico">✈</span><span data-i18n="tab.group">Groupe</span></button>
  <button type="button" data-tab="nav" role="tab" aria-selected="false"><span class="tab-ico">🧭</span><span data-i18n="tab.nav">Nav.</span></button>
  <button type="button" data-tab="radio" role="tab" aria-selected="false"><span class="tab-ico">📻</span><span data-i18n="tab.radio">Radio</span></button>
  <button type="button" data-tab="weather" role="tab" aria-selected="false"><span class="tab-ico">☁</span><span data-i18n="tab.weather">Météo</span></button>
  <button type="button" data-tab="meta" role="tab" aria-selected="false"><span class="tab-ico">⚙</span><span data-i18n="tab.meta">Méta</span></button>
  <button type="button" data-tab="preview" role="tab" aria-selected="false"><span class="tab-ico">◈</span><span data-i18n="tab.preview">Aperçu</span></button>
</nav>

<!-- ===== FENÊTRE : GROUPES (nouvelle datacard, rattacher, supprimer) ===== -->
<div class="ui-modal" id="grp-modal" hidden role="dialog" aria-labelledby="grp-title" aria-modal="true">
  <div class="ui-backdrop" id="grp-backdrop"></div>
  <div class="ui-panel" role="document">
    <button type="button" class="ui-close" id="grp-close" data-i18n-aria-label="modal.close" aria-label="Fermer">×</button>
    <h2 class="ui-title" id="grp-title"></h2>
    <div id="grp-body"></div>
    <div class="ui-actions" id="grp-actions"></div>
  </div>
</div>

<div id="print-root" aria-hidden="true"></div>
<div id="measure-root" aria-hidden="true"></div>

<script>
__APP_JS__
</script>

</body>
</html>
"""

JS = r"""
'use strict';

/* =====================================================
   DATACARD GENERATOR v1.0.0
   Une datacard d'une page par vol, pour le kneeboard.
   Monofichier, hors ligne : aucune dépendance externe.
   ===================================================== */

const KEY_STATE = 'datacard_state_v1';
const KEY_THEME = 'theme_v1';
const KEY_LANG = 'lang_v1';
/* Clé de stockage écrite par le Briefing Generator (identifiant déjà public) ; ici en lecture seule. */
const KEY_BRIEFING = 'briefing_state_v2';
const KEY_WING = 'wing_config_v1';                // lecture seule : indicatifs des escadrons
const FORMAT_ID = 'dcs-datacard-v1';
/* Route Planner : clé de l'état de la route (lecture seule), format du fichier */
const KEY_ROUTE = 'route_state_v1';
const ROUTE_FORMAT = 'dcs-route-v1';
const FT_M = 0.3048;
const THEME_IDS = ['cw-nato', 'cw-soviet', 'modern-nato', 'modern-east', 'cartes-jour', 'cartes-nuit', 'archives-jour', 'archives-nuit'];
const PAGE_W = 1000;
const PAGE_H = 1414;

const LIMITS = { steps: 8, times: 8, crew: 6, nav: 30, refs: 12, radios: 4, channels: 20, fields: 5, loadout: 8, threats: 12 };
/* Une carte porte au plus 12 références du Route Planner (la liste commune) et, en plus, ses références propres d'avant le lot (12 au plus) : aucune n'est perdue en silence */
const REFS_CARD_MAX = LIMITS.refs * 2;

const CLASSIF_KEYS = ['confidential', 'secret', 'top-secret', 'unclassified', 'nato-restricted', 'nato-secret'];
const CLASSIF_LEGACY_MAP = {
  'CONFIDENTIEL DÉFENSE': 'confidential',
  'SECRET DÉFENSE':       'secret',
  'TRÈS SECRET':          'top-secret',
  'NON CLASSIFIÉ':        'unclassified',
  'NATO RESTRICTED':      'nato-restricted',
  'NATO SECRET':          'nato-secret'
};
const THREAT_LEGACY_MAP = {
  'Faible':    'low',
  'Modéré':    'moderate',
  'Élevé':     'high',
  'eleve':     'high',
  'Danger':    'high',
  'Important': 'high',
  'Critique':  'high'
};
const THREAT_KEYS = ['', 'low', 'moderate', 'high'];
const UNIT_CHOICES = { mass: ['kg', 'lb'], distance: ['km', 'nm'], altitude: ['m', 'ft'] };
const SECTION_IDS = ['header', 'group', 'mission', 'nav', 'refs', 'radio', 'fields', 'weather', 'fuel', 'threats', 'meta'];
/* Les sept onglets de la barre du bas (sous 1 024 px) et les sections de chacun : la même table que les règles d'affichage de la feuille (TAB_SECTIONS du build) */
const DG_TAB_SECTIONS = @@DG_TAB_SECTIONS@@;
const TAB_IDS = Object.keys(DG_TAB_SECTIONS).concat(['preview']);

/* ============= i18n FR / EN ============= */
const I18N = {
  fr: {
    'ui.cancel': 'Annuler',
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
    'ui.all': 'Toutes',
    'ui.verb.remove': 'Retirer',
    'ui.verb.link': 'Lier',
    'ui.verb.change': 'Changer',
    'ui.verb.write': 'Écrire',
    'ui.verb.delete': 'Supprimer',
    'app.title': 'Datacard Generator',
    'tb.subtitle': 'CARTES DE BORD',
    'tb.mode.day': 'Jour',
    'tb.mode.night': 'Nuit',
    'tb.display': 'Affichage',
    'tb.display.tip': 'Version de la datacard et unités',
    'dsp.g.card': 'Datacard',
    'app.short': 'D·G',
    'tb.json.import': 'Ouvrir…',
    'tb.json.import.tip': 'Ouvrir un travail de Mission Plan (JSON)',
    'work.save.tip': 'Sauvegarder tout le travail de Mission Plan (JSON)',
    'fx.title': 'Importer',
    'fx.window': 'Importer d’un briefing, d’une route, de HQ ou d’un paquet…',
    'fx.window.n': 'Mission, terrains et météo d’un briefing ; navigation d’une route ; groupes de HQ ou d’un paquet.',
    'fx.card': 'Importer des datacards…',
    'fx.card.n': 'Sauvegarde du travail (.json) : les datacards choisies s’ajoutent.',
    'pick.cards.title': 'Importer des datacards',
    'pick.file.work': 'Sauvegarde du travail : {name}',
    'pick.count.cards': '{n} datacards',
    'pick.note.cards': 'Les datacards cochées s’ajoutent, sans lien avec un groupe.',
    'rej.noCard': 'Aucune datacard dans cette sauvegarde.',
    'rej.noBriefRoute': 'Aucun briefing ni route dans cette sauvegarde.',
    'rej.otherTheatre': 'Les routes de cette sauvegarde sont sur un autre théâtre.',
    'bi.part': 'Contenu à importer',
    'bi.part.brief': 'Briefing',
    'bi.part.routes': 'Routes',
    'tb.json.export': 'Sauvegarder',
    'tb.export': 'Exporter',
    'tb.export.tip': 'Exporter en PDF, en PNG ou vers le kneeboard',
    'tb.reset': 'Effacer',
    'tb.reset.tip': 'Tout effacer…',
    'tb.theme.tip': 'Thème graphique',
    'tb.theatre': 'Théâtre',
    'tb.units': 'Unités',
    'f.search': 'Rechercher…',
    'f.noaf': 'Aucun aérodrome',
    'f.norwy': 'Aucun sens',
    'f.rwy.rec': 'recommandée',
    'f.rwy.tail': 'vent arrière',
    'f.rwy.warn': '⚠ Vent arrière de {n} kt sur la {rwy} — face au vent : {best}.',
    'f.rwy.warn1': '⚠ Vent arrière de {n} kt sur la {rwy}.',
    'tb.lang.tip': 'Passer en anglais',
    'theme.cw-nato': 'Cold War OTAN',
    'theme.cw-soviet': 'Cold War soviétique',
    'theme.modern-nato': 'OTAN moderne',
    'theme.modern-east': "Bloc de l’Est moderne",
    'theme.cartes-nuit': "Salle des cartes · nuit",
    'theme.cartes-jour': "Salle des cartes · jour",
    'theme.archives-jour': "Archives · jour",
    'theme.archives-nuit': "Archives · nuit",
    'modal.close': 'Fermer',
    'ex.title': 'Exporter la datacard',
    'ex.note.pdf': 'Impression système',
    'ex.note.png': 'Impression haute définition · 2 000 × 2 828, A4',
    'ex.note.kb': 'Page de kneeboard · JPEG 1 414 × 2 000, envoyée au Flight Configurator, dans le groupe choisi',
    'ex.kb.send': 'Envoyer',
    'toast.kb.one': '1 page envoyée au kneeboard de {g}',
    'toast.kb.many': '{n} pages envoyées au kneeboard de {g}',
    'toast.kb.nogroup': 'Créez d’abord un groupe dans le Flight Configurator.',
    'ex.pick': 'Choisir…',
    'ex.checkAll': 'Tout cocher',
    'ex.uncheckAll': 'Tout décocher',
    'ex.page': 'page',
    'ex.progress': 'Génération {i}/{n}…',
    'msg.exportFailed': '⚠ Export impossible.',
    'toast.noMeasure': '⚠ Mise en page non mesurée (le module n\'est pas affiché) : rien n\'est exporté.',
    'toast.pngOne': 'PNG exporté ✓',
    'toast.pngMany': '{n} PNG exportés ✓',
    'imp.title': 'Importer dans la datacard',
    'imp.src.current': 'Briefing en cours',
    'imp.src.currentOff': 'Aucun briefing enregistré dans ce navigateur.',
    'imp.src.file': 'Sauvegarde du travail ou paquet de vol (.json, .zip)',
    'imp.route.title': 'Route à importer',
    'imp.route.line': '« {name} » — {n} points',
    'imp.route.noname': 'Route sans nom',
    'imp.route.fill': 'Lier la carte à cette route',
    'imp.route.fillNote': 'La navigation de la carte devient cette route ; ses heures et notes déjà saisies ne suivent pas.',
    'imp.route.refs': ' · {k} réf.',
    'imp.route.new': 'Nouvelle datacard',
    'toast.routeImported': 'Route importée\u202f: {n} points ✓',
    'imp.choose': 'Choisir un fichier…',
    'imp.flights': 'Groupes à importer',
    'imp.route.all': 'Toutes les routes ({n}), une datacard par route',
    'rej.json': '⚠ Fichier illisible : ce n’est pas du JSON.',
    'rej.zip': '⚠ Archive illisible : pas de package.json à la racine.',
    'rej.format': '⚠ Format « {x} » non pris en charge ici (attendu : {list}).',
    'rej.unknown': 'inconnu',
    'rej.incomplete': '⚠ Fichier « {x} » incomplet : aucune route à points.',
    'rej.isDatacard': '⚠ C\'est une datacard : importez-la par « Importer des datacards… ».',
    'fmt.briefing': 'briefing',
    'fmt.route': 'route',
    'fmt.set': 'jeu de routes',
    'fmt.pkg': 'paquet de vol',
    'fmt.datacard': 'datacard',
    'imp.general': 'Données générales (sans groupe)',
    'imp.go': 'Importer',
    'imp.cancel': 'Annuler',
    'toast.imported': '{n} datacard(s) importée(s) ✓',
    'toast.jsonLoaded': 'Datacards chargées ✓',
    'frz.note': 'Copie de ce que le groupe donnait à cette carte avant qu\'elle devienne libre : lecture seule.',
    'u.type.pick': '— à choisir —',
    'u.type.none': 'Aucun appareil',
    'ac.helis': 'Hélicoptères',
    'ac.planes': 'Avions',
    'ac.mods': 'Hors jeu de base',
    'ac.other': 'Autre type (mod)\u2026',
    'ac.flag': 'hors jeu de base',
    'sum.type.pick': 'type à choisir',
    'rad.err.nan': 'Canal {0} : « {1} » n’est pas une fréquence.',
    'rad.none': 'Aucun poste radio n’est programmable dans l’éditeur de mission pour ce type : pas de radios à régler ici.',
    'rad.err.range': 'Canal {0} : {1} MHz hors de la bande du poste ({2}).',
    'rad.err.nan.f': 'Fréquence {0} : « {1} » n’est pas une fréquence.',
    'rad.err.range.f': 'Fréquence {0} : {1} MHz hors de la bande du poste ({2}).',
    'toast.briefFilled': 'Carte « {n} » remplie depuis le briefing (mission, date et heure, terrains, météo)',
    'toast.hqFilled': 'date, heure et météo de la mission reprises',
    'ft.clear.title': 'Tout effacer ?',
    'ft.clear.text': 'Les groupes, les routes de tous les théâtres, les points de référence, dessins, symboles et calques, et toutes les datacards seront effacés du Flight Configurator, du Route Planner et du Datacard Generator. HQ, le Briefing Generator et Recon Station ne changent pas ; vos presets d’emport, le théâtre, les unités et les réglages restent. Cela ne se défait pas.',
    'ft.clear.verb': 'Tout effacer',
    'ft.clear.toast': 'Tout est effacé : Flight Configurator, Route Planner, Datacard Generator.',
    'confirm.delete.title': 'Supprimer cette datacard ?',
    'confirm.delete.text': 'Elle sera supprimée du document. Cela ne se défait pas.',
    'pack.dup': 'Dupliquer',
    'pack.del': 'Supprimer',
    'pack.list': 'Datacards ({n})',
    'pack.more': 'Autres actions',
    'pack.group.linked': 'Liées aux groupes du FC',
    'pack.group.free': 'Libres',
    'pack.newlinked': 'Nouvelle datacard',
    'pack.newfree': 'Carte libre',
    'pack.attach': 'Rattacher à un groupe',
    'pack.impgroups': 'Importer des groupes',
    'pack.allroutes': 'Une datacard par route',
    'pack.allroutes.off': 'Il faut au moins deux routes au Route Planner',
    'bi.groups.note': 'Les groupes (mission d\'HQ, briefing, paquet de vol) s\'importent par la fenêtre d\'import commune : ils entrent dans la fiche des groupes, chacun avec sa datacard.',
    'pack.dup.linked': 'Une carte liée ne se duplique pas',
    'pack.tag.linked': 'liée',
    'pack.tag.free': 'libre',
    'pack.tag.gone': 'groupe supprimé',
    'pack.unnamed': 'Datacard {n}',
    'sum.chan.1': '{n} canal',
    'sum.chan.n': '{n} canaux',
    'sum.threat.1': '{n} menace',
    'sum.threat.n': '{n} menaces',
    'sum.unit': '{n} unités',
    'sum.unit.1': '{n} unité',
    'sum.free': 'Carte libre, hors des groupes',
    'sum.gone': 'Le groupe n\'existe plus : carte libre',
    'fl.untitled': 'Groupe {n}',
    'fl.name.ph': 'Nom du groupe',
    'grp.gone': 'Le groupe de cette carte n\'existe plus ailleurs : la carte est libre et garde la dernière copie de ses champs de groupe.',
    'sh.tip': 'Champ partagé avec le Flight Configurator et le Route Planner',
    'f.group.name': 'Nom du groupe',
    'f.coalition': 'Coalition',
    'coal.none': '— non renseignée —',
    'coal.blue': 'Bleue (OTAN)',
    'coal.red': 'Rouge',
    'f.crew.type': 'Type',
    'cr.unit': 'Unité {n}',
    'cr.legend': 'Indicatif, type et n° de bord sont ceux du groupe (partagés). Le pilote est propre à cette carte.',
    'cr.add': '+ Ajouter une unité ({n}/{max})',
    'cr.remove': 'Retirer cette unité',
    'cr.rm.confirm.title': 'Retirer {n} ?',
    'cr.rm.confirm.text': 'Ses fréquences et son emport seront retirés du groupe.',
    'u.type.confirm.title': 'Changer le type de {n} ?',
    'u.type.confirm.text': 'Ses radios et son emport seront effacés.',
    'rt.title': 'RADIO — {type}',
    'rt.units': '{n} unités : {names}',
    'rt.units.1': '{n} unité : {names}',
    'rt.ch': 'CH {n}',
    'rt.on': 'sur la carte',
    'rt.varies': 'varie selon l\'unité',
    'rt.name': 'Nom du canal',
    'rt.mod': 'Modulation',
    'rt.free': 'Canaux libres ({n})',
    'rt.free.hide': 'Masquer les canaux libres',
    'rt.free.f': 'Fréquences libres ({n})',
    'rt.free.f.hide': 'Masquer les fréquences libres',
    'rt.freq': 'Fréquence {n}',
    'rt.nofreq': 'Aucune fréquence dans la fiche pour ce poste.',
    'rt.align.confirm.title': 'Écrire « {freq} » dans les {n} unités {type} ?',
    'rt.align.confirm.text': 'Ce canal diffère selon l\'unité : {list}.',
    'rt.align.confirm.f.text': 'Cette fréquence diffère selon l\'unité : {list}.',
    'rt.none': 'Ce groupe n\'a pas d\'unité : aucune radio à montrer.',
    'rt.legend': 'Les fréquences sont celles de la fiche. Cochez les canaux à porter sur la carte ; le choix, leur nom et leur modulation sont ceux du groupe : le Flight Configurator montre les mêmes cases.',
    'lo.fc': 'Emport du Flight Configurator',
    'lo.fc.hint': 'Lecture seule : l\'emport se modifie au Flight Configurator.',
    'lo.h.n': 'N°',
    'lo.h.load': 'CHARGE',
    'lo.none': 'Sans emport : {names}',
    'lo.empty': 'Aucun emport dans ce groupe.',
    'lo.raw': '{names} : emport à ouvrir au Flight Configurator',
    'w.left': '(gauche)',
    'w.right': '(droite)',
    'cmp.offTable': '(hors table)',
    'toast.gsFull': '⚠ Stockage du navigateur plein : vos groupes ne sont pas enregistrés. Sauvegardez un fichier de travail.',
    'm.cancel': 'Annuler',
    'm.new.title': 'Nouvelle datacard',
    'm.new.go': 'Créer',
    'm.att.title': 'Rattacher à un groupe',
    'm.att.text': 'Les champs de groupe de cette carte (indicatif, unités, types, n° de bord) seront remplacés par ceux du groupe choisi ; ses pilotes sont gardés, par rang d\'unité. La carte que ce groupe avait devient libre.',
    'm.att.empty': 'Aucun groupe dans la fiche. Créez-en un avec « Nouvelle datacard ».',
    'm.att.go': 'Rattacher',
    'm.att.hascard': 'carte « {n} » : elle deviendra libre',
    'm.del.title': 'Supprimer la datacard « {n} »',
    'm.del.text': 'Cette datacard est celle du groupe « {n} », partagé avec le Flight Configurator et le Route Planner. La supprimer supprime le groupe pour tous les modules.',
    'm.del.both': 'Supprimer la datacard et le groupe',
    'li.up': 'Monter',
    'li.down': 'Descendre',
    'li.del': 'Supprimer',
    'warn.overflow': 'Contenu tronqué : la page 1 déborde même sans la navigation.',
    'warn.overflow2': 'Contenu tronqué\u202f: la page 2 déborde.',
    'warn.overflowR': 'Contenu tronqué\u202f: la page Radios déborde.',
    'warn.overflowB': 'Contenu tronqué\u202f: la page des balises déborde.',
    'dg.edit.tip': 'Entrée : valider · Échap : annuler',
    'dg.edit.tipm': 'Ctrl+Entrée : valider · Échap : annuler',
    'dg.edit.go': '✎ Modifier {boîte}',
    'dg.edit.tipc': 'Entrée : valider · Tab : case suivante · Échap : annuler',
    'dg.edit.calc': 'Valeur calculée — elle se change dans l’éditeur, par le titre de la boîte',
    'dg.edit.toEditor': '↗ ouvrir dans l’éditeur',
    'dg.edit.tipl': '↑ ↓ : choisir · Entrée : valider · Échap : annuler',
    'dg.edit.tipg': 'Champ du groupe, partagé avec le Flight Configurator · Entrée : valider · Échap : annuler',
    'dg.edit.tipgc': 'Champ du groupe, partagé avec le Flight Configurator · Entrée : valider · Tab : case suivante · Échap : annuler',
    'dg.full': 'Datacard sur toute la fenêtre',
    'dg.fullOff': 'Revenir à l’éditeur (Échap)',
    'ar.form': 'Formulaire DG-1',
    'ar.formSub': 'Datacard',
    'sec.header': 'En-tête',
    'sec.meta': 'Méta',
    'sec.group': 'Groupe et équipage',
    'sec.mission': 'Mission',
    'sec.nav': 'Navigation et horaires',
    'sec.refs': 'Points de référence',
    'sec.radio': 'Radio',
    'sec.fields': 'Terrains',
    'sec.weather': 'Météo',
    'sec.fuel': 'Carburant et emport',
    'sec.threats': 'Menaces et notes',
    'sec.preview': 'Aperçu',
    'tab.group': 'Groupe',
    'tab.mission': 'Mission',
    'tab.nav': 'Nav.',
    'tab.radio': 'Radio',
    'tab.weather': 'Météo',
    'tab.meta': 'Méta',
    'tab.preview': 'Aperçu',
    'ph.meta.docRef': 'Référence du document',
    'ph.meta.operation': 'Nom de l\'opération',
    'ph.meta.mission': 'Code mission',
    'ph.meta.date': 'AAAA-MM-JJ',
    'ph.meta.time': 'hh:mm',
    'ph.flight.callsign': 'Indicatif',
    'ph.flight.aircraft': 'Type d\'appareil',
    'ph.flight.count': 'Nombre',
    'ph.flight.task': 'Type de mission',
    'ph.mission.objective': 'Objectif',
    'ph.mission.execution.*': 'Étape d\'exécution',
    'ph.times.*.label': 'Événement',
    'ph.times.*.value': 'hh:mm',
    'ph.crew.*.callsign': 'Indicatif',
    'ph.crew.*.pilot': 'Pilote',
    'ph.crew.*.type': 'Type d\'appareil',
    'ph.crew.*.board': 'N° de bord',
    'ph.nav.*.name': 'Nom du point',
    'ph.refs.*.name': 'Nom du repère',
    'ph.refs.*.coord': 'MGRS ou DMS',
    'ph.refs.*.altitude': 'Altitude',
    'ph.refs.*.note': 'Remarque',
    'ph.radios.*.name': 'Nom de la radio',
    'ph.radios.*.channels.*.channel': 'N°',
    'ph.radios.*.channels.*.label': 'Libellé',
    'ph.radios.*.channels.*.frequency': 'MHz',
    'ph.radios.*.channels.*.modulation': 'AM / FM',
    'ph.fields.*.icao': 'OACI',
    'ph.fields.*.name': 'Nom',
    'ph.fields.*.runway': 'Piste',
    'ph.fields.*.frequency': 'MHz',
    'ph.weather.metar': 'METAR',
    'ph.weather.wind': 'dir/vit',
    'ph.weather.visibility': 'Visibilité',
    'ph.weather.qnh': 'QNH',
    'ph.weather.clouds': 'Nuages',
    'ph.fuel.amount': 'Quantité',
    'ph.fuel.weight': 'Quantité',
    'ph.fuel.joker': 'Quantité',
    'ph.fuel.bingo': 'Quantité',
    'ph.loadout.*': 'Emport',
    'ph.threats.*': 'Menace',
    'ph.notes': 'Remarques',
    'f.classification': 'Classification',
    'f.docRef': 'Référence',
    'f.operation': 'Opération',
    'f.mission': 'Mission',
    'f.date': 'Date',
    'f.time': 'Heure (L)',
    'f.aircraft': 'Appareil',
    'f.group.deduced': 'Déduit des équipages',
    'f.count': 'Nombre',
    'f.task': 'Tâche',
    'f.threat': 'Menace',
    'f.mass': 'Masse',
    'f.distance': 'Distance',
    'f.altitude': 'Altitude',
    'thr.none': '—',
    'thr.low': 'Faible',
    'thr.moderate': 'Modérée',
    'thr.high': 'Élevée',
    'f.objective': 'Objectif',
    'f.steps': 'Étapes',
    'hint.default': 'par défaut : {v}',
    'hint.freq': 'fréquence',
    'f.crew.callsign': 'Indicatif',
    'f.crew.pilot': 'Pilote',
    'f.crew.board': 'N° de bord',
    'f.nav.name': 'Point',
    'f.nav.course': 'Cap',
    'f.nav.distance': 'Distance',
    'f.nav.altitude': 'Altitude',
    't.of': 'Heure de {p}',
    'u.kmh': 'km/h',
    'u.kt': 'kt',
    't.lock': 'Verrouiller l\u2019heure',
    't.unlock': 'D\u00e9verrouiller l\u2019heure',
    't.ph': 'hh:mm:ss',
    'tm.h': 'Heure',
    'tm.lbl': 'Libellé horaire',
    'tm.lblw': 'Libellé',
    'tl.none': 'facultatif',
    'tip.tl': 'Le rôle du point (IP, TGT…)\u202f; l’heure d’un TGT se lit TOT, et le Datacard Generator la reprend dans ses Horaires.',
    'tl.to': 'Décollage',
    'tl.rtb': 'RTB',
    'tip.tl.to': 'Le premier point de la route\u202f: Décollage, posé d’office.',
    'tip.tl.rtb': 'Le dernier point de la route\u202f: RTB, posé d’office.',
    't.amb': 'Heures verrouillées {a} {ha} → {b} {hb} : tenues à {n} ({v}) sur les {k} branches, dans la marge ±{m} %.',
    't.amb.1': 'Heures verrouillées {a} {ha} → {b} {hb} : tenues à {n} ({v}) sur la branche, dans la marge ±{m} %.',
    't.apply': 'Appliquer',
    'pos.cap': 'Cap',
    'pos.dist': 'Dist.',
    'times.other': 'Autres horaires',
    't.red.m': '{p} à {h} intenable : il faudrait {n} ({v}) de {a} à {b}, au-delà de la marge de ±{m} %. Aux vitesses de la route : {r}.',
    't.red.lk': '{p} à {h} intenable : toutes les vitesses de {a} à {b} sont verrouillées. Aux vitesses de la route : {r}.',
    't.red.lt': '{p} à {h} intenable : les branches verrouillées de {a} à {b} prennent déjà {d}. Aux vitesses de la route : {r}.',
    't.red.0': '{p} \u00e0 {h} intenable\u202f: m\u00eame heure que {a}. Aux vitesses de la route\u202f: {r}.',
    't.red.gap': 'Branche {a} → {b} sans vitesse\u202f: un de ses points n’a pas d’heure. Saisissez une vitesse ou une heure.',
    't.red.gaps': '{n} branches sans vitesse ont un point sans heure. Saisissez une vitesse ou une heure.',
    't.nopt': 'point sans heure',
    't.nopt.tip': 'Ce point n’a pas d’heure : une branche sans vitesse le sépare des heures de la route.',
    't.red.v0': '{p} à {h} intenable\u202f: les branches qui ont une vitesse de {a} à {b} prennent déjà {d}.',
    't.red.vx': '{p} à {h} intenable\u202f: il faudrait {v} de {a} à {b}, hors des vitesses possibles.',
    't.red.ord': '{p} à {h} intenable\u202f: heure antérieure à celle de {a}.',
    't.su.late': 'La mise en route doit précéder le décollage.',
    'exp.red.q': 'Une heure verrouill\u00e9e n\u2019est pas tenue ({p}). Exporter quand m\u00eame\u202f?',
    'exp.red.go': 'Exporter',
    'f.nav.note': 'Note',
    'f.nav.display': 'Affichage',
    'nav.mode.course': 'Cap / distance',
    'nav.mode.diss': 'Cap / distance + DISS',
    'nav.mode.diss.type': 'Mi-24P et Mi-8MTV2 seulement',
    'nav.mode.diss.theatre': 'pas de grille DCS sur ce théâtre',
    'nav.mode.mgrs': 'MGRS',
    'nav.mode.dms': 'DMS',
    'f.nav.ref': 'Cap',
    'nav.ref.true': 'Vrai',
    'nav.ref.mag': 'Magnétique',
    'f.nav.decl': 'Déclinaison (°)',
    'ph.navDisplay.decl': '+ Est',
    'ph.navDisplay.year': 'AAAA',
    'nav.decl.help': 'en degrés, + vers l\'Est ; lue au CDU de l\'A-10C (POSINFO), au DED du F-16 (MVAR) ou à l\'HSI du F/A-18',
    'nav.decl.warn': 'Déclinaison manquante : cap vrai affiché',
    'f.nav.vmode': 'Déclinaison',
    'nav.vmode.calc': 'Calculée',
    'nav.vmode.manual': 'Saisie',
    'dv.force': 'Forcer',
    'dv.tag.mission': 'MISSION',
    'dv.tag.forced': 'FORCÉE',
    'dv.tag.typed': 'SAISIE',
    'dv.tag.default': 'PAR DÉFAUT',
    'dv.tag.route': 'PAQUET',
    'dv.tag.routeForced': 'FORCÉE',
    'dv.tag.card': 'CARTE',
    'dv.tag.cardForced': 'FORCÉE',
    'dv.src.card': 'date de la datacard · {date}',
    'dv.src.cardForced': 'la date de la datacard ({date}) est ignorée',
    'dv.src.route': 'date reçue avec la route · {date}',
    'dv.src.routeForced': 'la date reçue avec la route ({date}) est ignorée',
    'dv.src.mission': '{file} · {date}',
    'dv.src.forced': 'la mission chargée ({file}) est ignorée',
    'dv.src.typed': 'année tapée, aucune mission de ce théâtre',
    'dv.src.default': '1985, aucune mission de ce théâtre ni année saisie',
    'dv.src.model': 'Modèle de DCS ({e}) · par branche, au point de départ',
    'f.nav.year': 'Année',
    'f.nav.altref': 'Réf.',
    'th.no': 'N°',
    'th.name': 'Nom',
    'th.alt': 'Alt. ({u})',
    'th.ref': 'Réf.',
    'th.spd.kmh': 'Vit. km/h',
    'th.spd.kt': 'Vit. kt',
    'spd.none': '—',
    'ref.AGL': 'SOL',
    'ref.MSL': 'MER',
    'f.gs.def': 'Vitesse par défaut',
    'nav.margin': 'Marge (± %)',
    'tip.gs.default': 'Vitesse par défaut : {v} {u}',
    'tip.gs.none': 'Aucune vitesse par défaut\u202f: une branche sans vitesse prend celle qui tient les heures de ses deux points.',
    'tip.gs.auto': 'Vitesse calculée pour tenir les heures des deux points.',
    'v.lock': 'Verrouiller la vitesse',
    'v.unlock': 'Déverrouiller la vitesse',
    'f.ref.on': 'Sur cette datacard',
    'nav.common': 'Pour toute la mission',
    'nav.rule': 'Cap ou distance saisis : le point se déplace depuis le précédent. Coordonnée saisie : cap et distance recalculés. Tout s’écrit dans la route ; l’heure reste à la datacard.',
    'nr.k': 'Route',
    'nr.tag': 'Route Planner',
    'nr.pt.1': '1 point',
    'nr.pt.n': '{n} points',
    'nr.ref': '{m} réf.',
    'nr.sub': '{p} · {m} — toute modification ici s’écrit dans cette route, et inversement',
    'nr.tag.none': 'Aucune',
    'nr.grp': 'Les points du groupe deviennent la route « {r} » au Route Planner à la première modification.',
    'nr.over': 'Cette carte compte {n} lignes (30 au plus à l’ajout) : aucune n’est retirée.',
    'toast.rwRefs': '⚠ Le Route Planner a déjà 12 références : celle-ci n’est pas ajoutée.',
    'toast.typeLost': '⚠ Le point a été retiré pendant la saisie : elle est abandonnée.',
    'nr.none': 'La première coordonnée saisie crée la route « {name} » au Route Planner.',
    'nr.tag.full': 'Non créée',
    'nr.full': 'Le Route Planner a déjà 12 routes : cette carte garde sa navigation à elle. Libère une route au Route Planner, ou lie la carte à une route existante.',
    'nr.tag.gone': 'Supprimée',
    'nr.gone': 'La route « {name} » a été supprimée au Route Planner : la carte garde sa dernière copie. Une position saisie crée une route neuve.',
    'nr.tag.other': 'Autre théâtre',
    'nr.other': 'La route « {name} » est sur {th} : la carte garde sa dernière copie, en lecture seule tant que le théâtre diffère.',
    'nr.link.k': 'Route',
    'nr.link.other': 'Lier à une autre route',
    'nr.link.exist': 'Lier à une route existante',
    'nr.unnamed': 'Route sans nom',
    'nr.opt': '{name} ({n} pts)',
    'nav.rm.confirm.title': 'Retirer {n} de la route « {r} » ?',
    'nav.rm.confirm.text': 'Il sera aussi retiré au Route Planner.',
    'nav.rm.point': 'le point {k}',
    'nav.rm.route': 'cette route',
    'nav.link.confirm.title': 'Lier cette carte à la route « {r} » ?',
    'nav.link.confirm.text': 'Les heures et notes déjà saisies ne suivent pas : elles sont attachées aux points de la route actuelle.',
    'ref.rm.confirm.title': 'Retirer la référence {n} ?',
    'ref.rm.confirm.text': 'Elle sera retirée au Route Planner et sur toutes les datacards.',
    'refs.note': 'Les points de référence sont ceux du Route Planner, communs à la mission ; coche ceux que cette carte affiche.',
    'refs.own.full': 'Le Route Planner a déjà 12 références : celles de cette carte qui n’y sont pas restent à elle.',
    'toast.rwMax': '⚠ Le Route Planner a déjà 12 routes : la route n’est pas créée.',
    'toast.rwPts': '⚠ Une route compte 30 points au plus : rien n’est écrit.',
    'toast.rwFull': '⚠ Stockage du navigateur plein : la route n’est pas écrite.',
    'f.nav.coord': 'Coordonnées',
    'ph.nav.*.coord': 'MGRS ou DMS',
    'nav.coord.bad': '✗ Format non reconnu',
    'nav.calc.tip': 'Calculé depuis les coordonnées',
    'nav.coord.help': 'MGRS, ou N35°02\'11" E032°25\'29", ou N35°02.183\' E032°25.483\', ou 35.0365, 32.4248, ou 36.49.30N/34.44.29E',
    'nav.est.prev': 'Estimé depuis le point précédent (cap, distance) :',
    'nav.est.next': 'Estimé depuis le point suivant (cap, distance) :',
    'dc.h.course.t': 'CAP V °',
    'dc.h.course.m': 'CAP M °',
    'dc.h.mgrs': 'MGRS',
    'dc.h.coord': 'COORDONNÉES',
    'dc.b.nav.true': 'NAVIGATION · CAP VRAI',
    'dc.b.nav.mag': 'NAVIGATION · CAP MAGNÉTIQUE · DÉCL. {d}° {h}',
    'dc.b.nav.calc': 'NAVIGATION · CAP MAGNÉTIQUE · VAR {a} ({min} à {max}°)',
    'dc.b.nav.calc1': 'NAVIGATION · CAP MAGNÉTIQUE · VAR {a} ({v}°)',
    'dc.h.diss.fwd': 'DISS AV/AR',
    'dc.h.diss.side': 'DISS G/D',
    'dc.b.nav.diss.grid': 'DISS-15 000 · NORD GRILLE · KM-2 {d}°',
    'dc.b.nav.diss.grid0': 'DISS-15 000 · NORD GRILLE',
    'dc.b.nav.diss.mag': 'DISS-15 000 · NORD MAGNÉTIQUE {d}°',
    'dc.b.nav.diss.mag0': 'DISS-15 000 · NORD MAGNÉTIQUE',
    'f.radio.name': 'Poste',
    'f.radio.channel': 'Canal',
    'f.radio.label': 'Usage',
    'f.radio.frequency': 'Fréquence',
    'f.radio.modulation': 'Modulation',
    'f.field.role': 'Rôle',
    'f.field.icao': 'OACI',
    'f.field.name': 'Nom',
    'f.field.pick': 'Choisir…',
    'f.field.other': 'Autre…',
    'th.Afghanistan': 'Afghanistan',
    'th.Caucasus': 'Caucase',
    'th.Falklands': 'Atlantique Sud',
    'th.GermanyCW': 'Allemagne (guerre froide)',
    'th.Iraq': 'Irak',
    'th.Kola': 'Kola',
    'th.MarianaIslands': 'Mariannes',
    'th.MarianaIslandsWWII': 'Mariannes 1944',
    'th.Nevada': 'Nevada',
    'th.Normandy': 'Normandie',
    'th.PersianGulf': 'Golfe Persique',
    'th.SinaiMap': 'Sinaï',
    'th.Syria': 'Syrie',
    'th.TheChannel': 'Manche',
    'f.field.runway': 'Piste',
    'f.field.frequency': 'Fréquence',
    'role.none': '—',
    'f.metar': 'METAR',
    'f.wind': 'Vent',
    'f.visibility': 'Visibilité',
    'f.qnh': 'QNH',
    'f.clouds': 'Nuages',
    'f.fuelqty': 'Carburant',
    'f.weight': 'Poids',
    'f.joker': 'Joker',
    'f.bingo': 'Bingo',
    'f.loadout': 'Emport',
    'f.threats': 'Menaces',
    'f.notes': 'Notes',
    'add.step': '+ Ajouter une étape',
    'add.time': '+ Ajouter un horaire',
    'add.point': '+ Ajouter un point',
    'add.ref': '+ Point de référence',
    'add.radio': '+ Ajouter un poste',
    'add.channel': '+ Ajouter un canal',
    'add.field': '+ Ajouter un terrain',
    'add.line': '+ Ajouter une ligne',
    'add.threat': '+ Ajouter une menace',
    'times.d1': 'Mise en route',
    'times.d2': 'Décollage',
    'times.d3': 'IP',
    'times.d4': 'TOT',
    'times.d5': 'RTB',
    'radio.default': 'Fréquences',
    'classif.confidential': 'CONFIDENTIEL DÉFENSE',
    'classif.secret': 'SECRET DÉFENSE',
    'classif.top-secret': 'TRÈS SECRET',
    'classif.unclassified': 'NON CLASSIFIÉ',
    'classif.nato-restricted': 'NATO RESTRICTED',
    'classif.nato-secret': 'NATO SECRET',
    'u.kg': 'kg',
    'u.lb': 'lb',
    'u.km': 'km',
    'u.nm': 'NM',
    'u.m': 'm',
    'u.ft': 'ft',
    'dc.title': 'DATACARD',
    'dc.b.mission': 'MISSION',
    'dc.b.times': 'HORAIRES',
    'dc.b.crew': 'ÉQUIPAGES',
    'dc.b.nav': 'NAVIGATION',
    'dc.b.refs': 'POINTS DE RÉFÉRENCE',
    'dc.b.radio': 'RADIO',
    'dc.b.fields': 'TERRAINS',
    'dc.b.weather': 'MÉTÉO',
    'dc.b.fuel': 'CARBURANT',
    'dc.b.loadout': 'EMPORT',
    'dc.b.threats': 'MENACES',
    'dc.b.notes': 'NOTES',
    'dc.page2': 'DATACARD · NAVIGATION',
    'dc.pageR': 'DATACARD · RADIOS',
    'dc.flightOf': 'GROUPE DE {n}',
    'dc.operation': 'OPÉRATION {op}',
    'dc.thr.low': 'MENACE FAIBLE',
    'dc.thr.moderate': 'MENACE MODÉRÉE',
    'dc.thr.high': 'MENACE ÉLEVÉE',
    'dc.h.callsign': 'INDICATIF',
    'dc.h.pilot': 'PILOTE',
    'dc.h.crew': 'APPAREIL',
    'dc.h.board': 'N°',
    'dc.h.point': 'POINT',
    'dc.h.course': 'CAP °',
    'dc.h.dist': 'DIST {u}',
    'dc.h.alt': 'ALT {u}',
    'dc.h.spd': 'VIT {u}',
    'dc.h.tos': 'TOS',
    'dc.h.note': 'NOTE',
    'dc.h.ch': 'CH',
    'dc.h.use': 'USAGE',
    'dc.h.freq': 'FRÉQ',
    'dc.h.icao': 'OACI',
    'dc.h.name': 'NOM',
    'dc.h.rwy': 'PISTE',
    'dc.role.dep': 'DEP',
    'dc.role.arr': 'ARR',
    'dc.role.alt': 'ALT',
    'dc.b.beacons': 'BALISES — TERRAINS',
    'dc.h.bfield': 'TERRAIN',
    'dc.h.btype': 'TYPE',
    'dc.h.bcs': 'INDICATIF',
    'dc.h.bfreq': 'FRÉQ · CANAL',
    'dc.h.brwy': 'PISTE',
    'dc.bt.ndb': 'NDB',
    'dc.bt.far': 'NDB extérieur',
    'dc.bt.near': 'NDB intérieur',
    'dc.w.wind': 'VENT',
    'dc.w.vis': 'VIS',
    'dc.w.qnh': 'QNH',
    'dc.w.clouds': 'NUAGES',
    'dc.w.calm': 'CALME',
    'dc.fuelqty': 'CARBURANT',
    'dc.weight': 'POIDS',
    'dc.joker': 'JOKER',
    'dc.bingo': 'BINGO',
    'm01': 'JAN', 'm02': 'FÉV', 'm03': 'MAR', 'm04': 'AVR', 'm05': 'MAI', 'm06': 'JUN',
    'm07': 'JUL', 'm08': 'AOÛ', 'm09': 'SEP', 'm10': 'OCT', 'm11': 'NOV', 'm12': 'DÉC'
  },
  en: {
    'ui.cancel': 'Cancel',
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
    'ui.all': 'All',
    'ui.verb.remove': 'Remove',
    'ui.verb.link': 'Link',
    'ui.verb.change': 'Change',
    'ui.verb.write': 'Write',
    'ui.verb.delete': 'Delete',
    'app.title': 'Datacard Generator',
    'tb.subtitle': 'DATACARDS',
    'tb.mode.day': 'Day',
    'tb.mode.night': 'Night',
    'tb.display': 'Display',
    'tb.display.tip': 'Datacard version and units',
    'dsp.g.card': 'Datacard',
    'app.short': 'D·G',
    'tb.json.import': 'Open…',
    'tb.json.import.tip': 'Open a Mission Plan work file (JSON)',
    'work.save.tip': 'Save all the Mission Plan work (JSON)',
    'fx.title': 'Import',
    'fx.window': 'Import from a briefing, a route, HQ or a package…',
    'fx.window.n': 'Mission, airfields and weather of a briefing; navigation of a route; groups of HQ or of a package.',
    'fx.card': 'Import datacards…',
    'fx.card.n': 'A work file (.json): the chosen datacards are added.',
    'pick.cards.title': 'Import datacards',
    'pick.file.work': 'Work file: {name}',
    'pick.count.cards': '{n} datacards',
    'pick.note.cards': 'Checked datacards are added, not linked to a group.',
    'rej.noCard': 'No datacard in this work file.',
    'rej.noBriefRoute': 'No briefing or route in this work file.',
    'rej.otherTheatre': 'The routes of this work file are on another theatre.',
    'bi.part': 'What to import',
    'bi.part.brief': 'Briefing',
    'bi.part.routes': 'Routes',
    'tb.json.export': 'Save',
    'tb.export': 'Export',
    'tb.export.tip': 'Export to PDF, PNG or the kneeboard',
    'tb.reset': 'Clear',
    'tb.reset.tip': 'Clear everything…',
    'tb.theme.tip': 'Graphic theme',
    'tb.theatre': 'Theatre',
    'tb.units': 'Units',
    'f.search': 'Search…',
    'f.noaf': 'No airfield',
    'f.norwy': 'No runway end',
    'f.rwy.rec': 'recommended',
    'f.rwy.tail': 'tailwind',
    'f.rwy.warn': '⚠ {n} kt tailwind on runway {rwy} — into the wind: {best}.',
    'f.rwy.warn1': '⚠ {n} kt tailwind on runway {rwy}.',
    'tb.lang.tip': 'Switch to French',
    'theme.cw-nato': 'Cold War NATO',
    'theme.cw-soviet': 'Cold War Soviet',
    'theme.modern-nato': 'Modern NATO',
    'theme.modern-east': 'Modern Eastern Bloc',
    'theme.cartes-nuit': 'Chart room · night',
    'theme.cartes-jour': 'Chart room · day',
    'theme.archives-jour': 'Archives · day',
    'theme.archives-nuit': 'Archives · night',
    'modal.close': 'Close',
    'ex.title': 'Export the datacard',
    'ex.note.pdf': 'System print',
    'ex.note.png': 'High-definition print · 2,000 × 2,828, A4',
    'ex.note.kb': 'Kneeboard page · JPEG 1,414 × 2,000, sent to the Flight Configurator, into the selected group',
    'ex.kb.send': 'Send',
    'toast.kb.one': '1 page sent to the kneeboard of {g}',
    'toast.kb.many': '{n} pages sent to the kneeboard of {g}',
    'toast.kb.nogroup': 'Create a group in the Flight Configurator first.',
    'ex.pick': 'Choose…',
    'ex.checkAll': 'Check all',
    'ex.uncheckAll': 'Uncheck all',
    'ex.page': 'page',
    'ex.progress': 'Generating {i}/{n}…',
    'msg.exportFailed': '⚠ Export failed.',
    'toast.noMeasure': '⚠ Layout not measured (the module is not displayed): nothing was exported.',
    'toast.pngOne': 'PNG exported ✓',
    'toast.pngMany': '{n} PNGs exported ✓',
    'imp.title': 'Import into the datacard',
    'imp.src.current': 'Current briefing',
    'imp.src.currentOff': 'No briefing saved in this browser.',
    'imp.src.file': 'Work file or flight package (.json, .zip)',
    'imp.route.title': 'Route to import',
    'imp.route.line': '“{name}” — {n} waypoints',
    'imp.route.noname': 'Untitled route',
    'imp.route.fill': 'Link the card to this route',
    'imp.route.fillNote': 'The card\'s navigation becomes this route; the times and notes already entered do not follow.',
    'imp.route.refs': ' · {k} ref.',
    'imp.route.new': 'New datacard',
    'toast.routeImported': 'Route imported: {n} waypoints ✓',
    'imp.choose': 'Choose a file…',
    'imp.flights': 'Groups to import',
    'imp.route.all': 'All routes ({n}), one datacard per route',
    'rej.json': '⚠ Unreadable file: this is not JSON.',
    'rej.zip': '⚠ Unreadable archive: no package.json at the root.',
    'rej.format': '⚠ Format “{x}” is not supported here (expected: {list}).',
    'rej.unknown': 'unknown',
    'rej.incomplete': '⚠ Incomplete "{x}" file: no route with points.',
    'rej.isDatacard': '⚠ This is a datacard: import it with “Import datacards…”.',
    'fmt.briefing': 'briefing',
    'fmt.route': 'route',
    'fmt.set': 'route set',
    'fmt.pkg': 'flight package',
    'fmt.datacard': 'datacard',
    'imp.general': 'General data (no group)',
    'imp.go': 'Import',
    'imp.cancel': 'Cancel',
    'toast.imported': '{n} datacard(s) imported ✓',
    'toast.jsonLoaded': 'Datacards loaded ✓',
    'frz.note': 'A copy of what the group gave this card before it became free: read only.',
    'u.type.pick': '— to pick —',
    'u.type.none': 'No aircraft',
    'ac.helis': 'Helicopters',
    'ac.planes': 'Airplanes',
    'ac.mods': 'Not in the base game',
    'ac.other': 'Other type (mod)\u2026',
    'ac.flag': 'not in the base game',
    'sum.type.pick': 'type to pick',
    'rad.err.nan': 'Channel {0}: “{1}” is not a frequency.',
    'rad.none': 'No radio is programmable in the mission editor for this type: no radios to set here.',
    'rad.err.range': 'Channel {0}: {1} MHz is outside the radio’s band ({2}).',
    'rad.err.nan.f': 'Frequency {0}: “{1}” is not a frequency.',
    'rad.err.range.f': 'Frequency {0}: {1} MHz is outside the radio’s band ({2}).',
    'toast.briefFilled': 'Card “{n}” filled from the briefing (mission, date and time, airfields, weather)',
    'toast.hqFilled': 'mission date, time and weather applied',
    'ft.clear.title': 'Clear everything?',
    'ft.clear.text': 'The groups, the routes of every theatre, the reference points, drawings, symbols and layers, and all the datacards will be cleared from the Flight Configurator, the Route Planner and the Datacard Generator. HQ, the Briefing Generator and Recon Station do not change; your loadout presets, the theatre, the units and the settings stay. This cannot be undone.',
    'ft.clear.verb': 'Clear everything',
    'ft.clear.toast': 'Everything cleared: Flight Configurator, Route Planner, Datacard Generator.',
    'confirm.delete.title': 'Delete this datacard?',
    'confirm.delete.text': 'It will be deleted from the document. This cannot be undone.',
    'pack.dup': 'Duplicate',
    'pack.del': 'Delete',
    'pack.list': 'Datacards ({n})',
    'pack.more': 'More actions',
    'pack.group.linked': 'Linked to FC groups',
    'pack.group.free': 'Unlinked',
    'pack.newlinked': 'New datacard',
    'pack.newfree': 'Free card',
    'pack.attach': 'Attach to a group',
    'pack.impgroups': 'Import groups',
    'pack.allroutes': 'One datacard per route',
    'pack.allroutes.off': 'The Route Planner needs at least two routes',
    'bi.groups.note': 'Groups (HQ mission, briefing, flight package) are imported through the common import window: they enter the group sheet, each with its datacard.',
    'pack.dup.linked': 'A linked card cannot be duplicated',
    'pack.tag.linked': 'linked',
    'pack.tag.free': 'unlinked',
    'pack.tag.gone': 'group deleted',
    'pack.unnamed': 'Datacard {n}',
    'sum.chan.1': '{n} channel',
    'sum.chan.n': '{n} channels',
    'sum.threat.1': '{n} threat',
    'sum.threat.n': '{n} threats',
    'sum.unit': '{n} units',
    'sum.unit.1': '{n} unit',
    'sum.free': 'Free card, outside the groups',
    'sum.gone': 'The group no longer exists: free card',
    'fl.untitled': 'Group {n}',
    'fl.name.ph': 'Group name',
    'grp.gone': 'This card\'s group no longer exists elsewhere: the card is free and keeps the last copy of its group fields.',
    'sh.tip': 'Field shared with the Flight Configurator and the Route Planner',
    'f.group.name': 'Group name',
    'f.coalition': 'Coalition',
    'coal.none': '— not set —',
    'coal.blue': 'Blue (NATO)',
    'coal.red': 'Red',
    'f.crew.type': 'Type',
    'cr.unit': 'Unit {n}',
    'cr.legend': 'Callsign, type and onboard no. belong to the group (shared). The pilot belongs to this card only.',
    'cr.add': '+ Add a unit ({n}/{max})',
    'cr.remove': 'Remove this unit',
    'cr.rm.confirm.title': 'Remove {n}?',
    'cr.rm.confirm.text': 'Its frequencies and loadout will be removed from the group.',
    'u.type.confirm.title': 'Change {n}’s type?',
    'u.type.confirm.text': 'Its radios and loadout will be cleared.',
    'rt.title': 'RADIO — {type}',
    'rt.units': '{n} units: {names}',
    'rt.units.1': '{n} unit: {names}',
    'rt.ch': 'CH {n}',
    'rt.on': 'on the card',
    'rt.varies': 'varies by unit',
    'rt.name': 'Channel name',
    'rt.mod': 'Modulation',
    'rt.free': 'Empty channels ({n})',
    'rt.free.hide': 'Hide empty channels',
    'rt.free.f': 'Empty frequencies ({n})',
    'rt.free.f.hide': 'Hide empty frequencies',
    'rt.freq': 'Frequency {n}',
    'rt.nofreq': 'No frequency in the group sheet for this radio.',
    'rt.align.confirm.title': 'Write “{freq}” to all {n} {type} units?',
    'rt.align.confirm.text': 'This channel differs between units: {list}.',
    'rt.align.confirm.f.text': 'This frequency differs between units: {list}.',
    'rt.none': 'This group has no unit: no radio to show.',
    'rt.legend': 'Frequencies are those of the group sheet. Tick the channels to print on the card; the choice, their name and modulation belong to the group: the Flight Configurator shows the same boxes.',
    'lo.fc': 'Loadout from the Flight Configurator',
    'lo.fc.hint': 'Read only: the loadout is edited in the Flight Configurator.',
    'lo.h.n': 'NO.',
    'lo.h.load': 'STORE',
    'lo.none': 'No loadout: {names}',
    'lo.empty': 'No loadout in this group.',
    'lo.raw': '{names}: loadout to open in the Flight Configurator',
    'w.left': '(left)',
    'w.right': '(right)',
    'cmp.offTable': '(not in table)',
    'toast.gsFull': '⚠ Browser storage full: your groups are not saved. Save a work file.',
    'm.cancel': 'Cancel',
    'm.new.title': 'New datacard',
    'm.new.go': 'Create',
    'm.att.title': 'Attach to a group',
    'm.att.text': 'This card\'s group fields (callsign, units, types, board numbers) will be replaced by those of the chosen group; its pilots are kept, by unit rank. The card this group had becomes free.',
    'm.att.empty': 'No group in the sheet. Create one with “New datacard”.',
    'm.att.go': 'Attach',
    'm.att.hascard': 'card “{n}”: it will become free',
    'm.del.title': 'Delete the datacard "{n}"',
    'm.del.text': 'This datacard is the one of the group “{n}”, shared with the Flight Configurator and the Route Planner. Deleting it deletes the group for all modules.',
    'm.del.both': 'Delete the datacard and the group',
    'li.up': 'Move up',
    'li.down': 'Move down',
    'li.del': 'Delete',
    'warn.overflow': 'Content truncated: page 1 overflows even without navigation.',
    'warn.overflow2': 'Content truncated: page 2 overflows.',
    'warn.overflowR': 'Content truncated: the Radios page overflows.',
    'warn.overflowB': 'Content truncated: the beacons page overflows.',
    'dg.edit.tip': 'Enter: confirm · Esc: cancel',
    'dg.edit.tipm': 'Ctrl+Enter: confirm · Esc: cancel',
    'dg.edit.go': '✎ Edit {box}',
    'dg.edit.tipc': 'Enter: confirm · Tab: next cell · Esc: cancel',
    'dg.edit.calc': 'Calculated value — change it in the editor, from the box title',
    'dg.edit.toEditor': '↗ open in the editor',
    'dg.edit.tipl': '↑ ↓: choose · Enter: confirm · Esc: cancel',
    'dg.edit.tipg': 'Group field, shared with the Flight Configurator · Enter: confirm · Esc: cancel',
    'dg.edit.tipgc': 'Group field, shared with the Flight Configurator · Enter: confirm · Tab: next cell · Esc: cancel',
    'dg.full': 'Datacard on the whole window',
    'dg.fullOff': 'Back to the editor (Esc)',
    'ar.form': 'Form DG-1',
    'ar.formSub': 'Datacard',
    'sec.header': 'Header',
    'sec.meta': 'Meta',
    'sec.group': 'Group and crew',
    'sec.mission': 'Mission',
    'sec.nav': 'Navigation and times',
    'sec.refs': 'Reference points',
    'sec.radio': 'Radio',
    'sec.fields': 'Airfields',
    'sec.weather': 'Weather',
    'sec.fuel': 'Fuel and loadout',
    'sec.threats': 'Threats and notes',
    'sec.preview': 'Preview',
    'tab.group': 'Group',
    'tab.mission': 'Mission',
    'tab.nav': 'Nav.',
    'tab.radio': 'Radio',
    'tab.weather': 'Weather',
    'tab.meta': 'Meta',
    'tab.preview': 'Preview',
    'ph.meta.docRef': 'Document reference',
    'ph.meta.operation': 'Operation name',
    'ph.meta.mission': 'Mission code',
    'ph.meta.date': 'YYYY-MM-DD',
    'ph.meta.time': 'hh:mm',
    'ph.flight.callsign': 'Callsign',
    'ph.flight.aircraft': 'Aircraft type',
    'ph.flight.count': 'Count',
    'ph.flight.task': 'Mission type',
    'ph.mission.objective': 'Objective',
    'ph.mission.execution.*': 'Execution step',
    'ph.times.*.label': 'Event',
    'ph.times.*.value': 'hh:mm',
    'ph.crew.*.callsign': 'Callsign',
    'ph.crew.*.pilot': 'Pilot',
    'ph.crew.*.type': 'Aircraft type',
    'ph.crew.*.board': 'Board no.',
    'ph.nav.*.name': 'Point name',
    'ph.refs.*.name': 'Landmark name',
    'ph.refs.*.coord': 'MGRS or DMS',
    'ph.refs.*.altitude': 'Altitude',
    'ph.refs.*.note': 'Note',
    'ph.radios.*.name': 'Radio name',
    'ph.radios.*.channels.*.channel': 'No.',
    'ph.radios.*.channels.*.label': 'Label',
    'ph.radios.*.channels.*.frequency': 'MHz',
    'ph.radios.*.channels.*.modulation': 'AM / FM',
    'ph.fields.*.icao': 'ICAO',
    'ph.fields.*.name': 'Name',
    'ph.fields.*.runway': 'Runway',
    'ph.fields.*.frequency': 'MHz',
    'ph.weather.metar': 'METAR',
    'ph.weather.wind': 'dir/spd',
    'ph.weather.visibility': 'Visibility',
    'ph.weather.qnh': 'QNH',
    'ph.weather.clouds': 'Clouds',
    'ph.fuel.amount': 'Amount',
    'ph.fuel.weight': 'Amount',
    'ph.fuel.joker': 'Amount',
    'ph.fuel.bingo': 'Amount',
    'ph.loadout.*': 'Loadout',
    'ph.threats.*': 'Threat',
    'ph.notes': 'Notes',
    'f.classification': 'Classification',
    'f.docRef': 'Reference',
    'f.operation': 'Operation',
    'f.mission': 'Mission',
    'f.date': 'Date',
    'f.time': 'Time (L)',
    'f.aircraft': 'Aircraft',
    'f.group.deduced': 'Deduced from the crew list',
    'f.count': 'Count',
    'f.task': 'Task',
    'f.threat': 'Threat',
    'f.mass': 'Mass',
    'f.distance': 'Distance',
    'f.altitude': 'Altitude',
    'thr.none': '—',
    'thr.low': 'Low',
    'thr.moderate': 'Moderate',
    'thr.high': 'High',
    'f.objective': 'Objective',
    'f.steps': 'Steps',
    'hint.default': 'default: {v}',
    'hint.freq': 'frequency',
    'f.crew.callsign': 'Callsign',
    'f.crew.pilot': 'Pilot',
    'f.crew.board': 'Board no.',
    'f.nav.name': 'Point',
    'f.nav.course': 'Heading',
    'f.nav.distance': 'Distance',
    'f.nav.altitude': 'Altitude',
    't.of': 'Time of {p}',
    'u.kmh': 'km/h',
    'u.kt': 'kt',
    't.lock': 'Lock time',
    't.unlock': 'Unlock time',
    't.ph': 'hh:mm:ss',
    'tm.h': 'Time',
    'tm.lbl': 'Time label',
    'tm.lblw': 'Label',
    'tl.none': 'optional',
    'tip.tl': 'The waypoint’s role (IP, TGT…); a TGT’s time reads TOT, and the Datacard Generator picks it up in its Times.',
    'tl.to': 'Take-off',
    'tl.rtb': 'RTB',
    'tip.tl.to': 'The route’s first waypoint: Take-off, set automatically.',
    'tip.tl.rtb': 'The route’s last waypoint: RTB, set automatically.',
    't.amb': 'Locked times {a} {ha} → {b} {hb}: met at {n} ({v}) on the {k} legs, within the ±{m}% margin.',
    't.amb.1': 'Locked times {a} {ha} → {b} {hb}: met at {n} ({v}) on the leg, within the ±{m}% margin.',
    't.apply': 'Apply',
    'pos.cap': 'Hdg',
    'pos.dist': 'Dist.',
    'times.other': 'Other times',
    't.red.m': '{p} at {h} cannot be met: it would take {n} ({v}) from {a} to {b}, beyond the ±{m}% margin. At the route’s speeds: {r}.',
    't.red.lk': '{p} at {h} cannot be met: every speed from {a} to {b} is locked. At the route’s speeds: {r}.',
    't.red.lt': '{p} at {h} cannot be met: the locked legs from {a} to {b} already take {d}. At the route’s speeds: {r}.',
    't.red.0': '{p} at {h} cannot be met: same time as {a}. At the route\u2019s speeds: {r}.',
    't.red.gap': 'Leg {a} → {b} has no speed: one of its waypoints has no time. Enter a speed or a time.',
    't.red.gaps': '{n} legs without a speed have a waypoint with no time. Enter a speed or a time.',
    't.nopt': 'waypoint has no time',
    't.nopt.tip': 'This waypoint has no time: a leg without a speed cuts it off from the route’s times.',
    't.red.v0': '{p} at {h} cannot be met: the legs with a speed from {a} to {b} already take {d}.',
    't.red.vx': '{p} at {h} cannot be met: it would take {v} from {a} to {b}, outside possible speeds.',
    't.red.ord': '{p} at {h} cannot be met: earlier than the time at {a}.',
    't.su.late': 'Start-up must come before take-off.',
    'exp.red.q': 'A locked time is not met ({p}). Export anyway?',
    'exp.red.go': 'Export',
    'f.nav.note': 'Note',
    'f.nav.display': 'Display',
    'nav.mode.course': 'Heading / distance',
    'nav.mode.diss': 'Heading / distance + DISS',
    'nav.mode.diss.type': 'Mi-24P and Mi-8MTV2 only',
    'nav.mode.diss.theatre': 'no DCS grid on this theatre',
    'nav.mode.mgrs': 'MGRS',
    'nav.mode.dms': 'DMS',
    'f.nav.ref': 'Heading',
    'nav.ref.true': 'True',
    'nav.ref.mag': 'Magnetic',
    'f.nav.decl': 'Variation (°)',
    'ph.navDisplay.decl': '+ East',
    'ph.navDisplay.year': 'YYYY',
    'nav.decl.help': 'in degrees, + East; read on the A-10C CDU (POSINFO), the F-16 DED (MVAR) or the F/A-18 HSI',
    'nav.decl.warn': 'Variation missing: true heading shown',
    'f.nav.vmode': 'Variation',
    'nav.vmode.calc': 'Computed',
    'nav.vmode.manual': 'Entered',
    'dv.force': 'Override',
    'dv.tag.mission': 'MISSION',
    'dv.tag.forced': 'OVERRIDDEN',
    'dv.tag.typed': 'ENTERED',
    'dv.tag.default': 'DEFAULT',
    'dv.tag.route': 'PACKAGE',
    'dv.tag.routeForced': 'OVERRIDDEN',
    'dv.tag.card': 'CARD',
    'dv.tag.cardForced': 'OVERRIDDEN',
    'dv.src.card': 'datacard date · {date}',
    'dv.src.cardForced': 'the datacard date ({date}) is ignored',
    'dv.src.route': 'date received with the route · {date}',
    'dv.src.routeForced': 'the date received with the route ({date}) is ignored',
    'dv.src.mission': '{file} · {date}',
    'dv.src.forced': 'the loaded mission ({file}) is ignored',
    'dv.src.typed': 'typed year, no mission for this theatre',
    'dv.src.default': '1985, no mission for this theatre nor typed year',
    'dv.src.model': 'DCS model ({e}) · per leg, at its start point',
    'f.nav.year': 'Year',
    'f.nav.altref': 'Ref.',
    'th.no': 'No.',
    'th.name': 'Name',
    'th.alt': 'Alt. ({u})',
    'th.ref': 'Ref.',
    'th.spd.kmh': 'Spd km/h',
    'th.spd.kt': 'Spd kt',
    'spd.none': '—',
    'ref.AGL': 'AGL',
    'ref.MSL': 'MSL',
    'f.gs.def': 'Default speed',
    'nav.margin': 'Margin (± %)',
    'tip.gs.default': 'Default speed: {v} {u}',
    'tip.gs.none': 'No default speed: a leg without a speed takes the one that meets the times at both its ends.',
    'tip.gs.auto': 'Speed computed to meet the times at both ends.',
    'v.lock': 'Lock speed',
    'v.unlock': 'Unlock speed',
    'f.ref.on': 'On this datacard',
    'nav.common': 'For the whole mission',
    'nav.rule': 'Heading or distance typed: the waypoint moves from the previous one. Coordinate typed: heading and distance are recomputed. Everything is written to the route; time stays with the datacard.',
    'nr.k': 'Route',
    'nr.tag': 'Route Planner',
    'nr.pt.1': '1 waypoint',
    'nr.pt.n': '{n} waypoints',
    'nr.ref': '{m} ref.',
    'nr.sub': '{p} · {m} — every change here is written to this route, and the other way round',
    'nr.tag.none': 'None',
    'nr.grp': 'The group\'s waypoints become route "{r}" in the Route Planner at the first change.',
    'nr.over': 'This card has {n} lines (30 at most when adding): none is removed.',
    'toast.rwRefs': '⚠ The Route Planner already has 12 reference points: this one is not added.',
    'toast.typeLost': '⚠ The waypoint was removed while you were typing: your entry is dropped.',
    'nr.none': 'The first coordinate entered creates the route “{name}” in the Route Planner.',
    'nr.tag.full': 'Not created',
    'nr.full': 'The Route Planner already has 12 routes: this card keeps its own navigation. Free a route in the Route Planner, or link the card to an existing route.',
    'nr.tag.gone': 'Deleted',
    'nr.gone': 'The route “{name}” was deleted in the Route Planner: the card keeps its last copy. A position entered creates a new route.',
    'nr.tag.other': 'Other theatre',
    'nr.other': 'The route “{name}” is on {th}: the card keeps its last copy, read-only while the theatre differs.',
    'nr.link.k': 'Route',
    'nr.link.other': 'Link to another route',
    'nr.link.exist': 'Link to an existing route',
    'nr.unnamed': 'Untitled route',
    'nr.opt': '{name} ({n} pts)',
    'nav.rm.confirm.title': 'Remove {n} from route "{r}"?',
    'nav.rm.confirm.text': 'It will also be removed in the Route Planner.',
    'nav.rm.point': 'point {k}',
    'nav.rm.route': 'this route',
    'nav.link.confirm.title': 'Link this card to route "{r}"?',
    'nav.link.confirm.text': 'The times and notes already entered do not follow: they are attached to the waypoints of the current route.',
    'ref.rm.confirm.title': 'Remove reference {n}?',
    'ref.rm.confirm.text': 'It will be removed in the Route Planner and on every datacard.',
    'refs.note': 'Reference points are the Route Planner’s, shared by the whole mission; tick the ones this card shows.',
    'refs.own.full': 'The Route Planner already has 12 references: this card’s other references stay its own.',
    'toast.rwMax': '⚠ The Route Planner already has 12 routes: the route is not created.',
    'toast.rwPts': '⚠ A route has 30 waypoints at most: nothing is written.',
    'toast.rwFull': '⚠ Browser storage full: the route is not written.',
    'f.nav.coord': 'Coordinates',
    'ph.nav.*.coord': 'MGRS or DMS',
    'nav.coord.bad': '✗ Format not recognized',
    'nav.calc.tip': 'Computed from coordinates',
    'nav.coord.help': 'MGRS, or N35°02\'11" E032°25\'29", or N35°02.183\' E032°25.483\', or 35.0365, 32.4248, or 36.49.30N/34.44.29E',
    'nav.est.prev': 'Estimated from the previous point (heading, distance):',
    'nav.est.next': 'Estimated from the next point (heading, distance):',
    'dc.h.course.t': 'HDG T °',
    'dc.h.course.m': 'HDG M °',
    'dc.h.mgrs': 'MGRS',
    'dc.h.coord': 'COORDINATES',
    'dc.b.nav.true': 'NAVIGATION · TRUE HEADING',
    'dc.b.nav.mag': 'NAVIGATION · MAGNETIC HEADING · VAR {d}° {h}',
    'dc.b.nav.calc': 'NAVIGATION · MAGNETIC HEADING · VAR {a} ({min} to {max}°)',
    'dc.b.nav.calc1': 'NAVIGATION · MAGNETIC HEADING · VAR {a} ({v}°)',
    'dc.h.diss.fwd': 'DISS FWD/AFT',
    'dc.h.diss.side': 'DISS L/R',
    'dc.b.nav.diss.grid': 'DISS-15 000 · GRID NORTH · KM-2 {d}°',
    'dc.b.nav.diss.grid0': 'DISS-15 000 · GRID NORTH',
    'dc.b.nav.diss.mag': 'DISS-15 000 · MAGNETIC NORTH {d}°',
    'dc.b.nav.diss.mag0': 'DISS-15 000 · MAGNETIC NORTH',
    'f.radio.name': 'Radio',
    'f.radio.channel': 'Channel',
    'f.radio.label': 'Use',
    'f.radio.frequency': 'Frequency',
    'f.radio.modulation': 'Modulation',
    'f.field.role': 'Role',
    'f.field.icao': 'ICAO',
    'f.field.name': 'Name',
    'f.field.pick': 'Pick…',
    'f.field.other': 'Other…',
    'th.Afghanistan': 'Afghanistan',
    'th.Caucasus': 'Caucasus',
    'th.Falklands': 'South Atlantic',
    'th.GermanyCW': 'Cold War Germany',
    'th.Iraq': 'Iraq',
    'th.Kola': 'Kola',
    'th.MarianaIslands': 'Mariana Islands',
    'th.MarianaIslandsWWII': 'Mariana Islands WWII',
    'th.Nevada': 'Nevada',
    'th.Normandy': 'Normandy',
    'th.PersianGulf': 'Persian Gulf',
    'th.SinaiMap': 'Sinai',
    'th.Syria': 'Syria',
    'th.TheChannel': 'The Channel',
    'f.field.runway': 'Runway',
    'f.field.frequency': 'Frequency',
    'role.none': '—',
    'f.metar': 'METAR',
    'f.wind': 'Wind',
    'f.visibility': 'Visibility',
    'f.qnh': 'QNH',
    'f.clouds': 'Clouds',
    'f.fuelqty': 'Fuel',
    'f.weight': 'Weight',
    'f.joker': 'Joker',
    'f.bingo': 'Bingo',
    'f.loadout': 'Loadout',
    'f.threats': 'Threats',
    'f.notes': 'Notes',
    'add.step': '+ Add step',
    'add.time': '+ Add time',
    'add.point': '+ Add point',
    'add.ref': '+ Reference point',
    'add.radio': '+ Add radio',
    'add.channel': '+ Add channel',
    'add.field': '+ Add airfield',
    'add.line': '+ Add line',
    'add.threat': '+ Add threat',
    'times.d1': 'Start-up',
    'times.d2': 'Take-off',
    'times.d3': 'IP',
    'times.d4': 'TOT',
    'times.d5': 'RTB',
    'radio.default': 'Frequencies',
    'classif.confidential': 'CONFIDENTIAL',
    'classif.secret': 'SECRET',
    'classif.top-secret': 'TOP SECRET',
    'classif.unclassified': 'UNCLASSIFIED',
    'classif.nato-restricted': 'NATO RESTRICTED',
    'classif.nato-secret': 'NATO SECRET',
    'u.kg': 'kg',
    'u.lb': 'lb',
    'u.km': 'km',
    'u.nm': 'NM',
    'u.m': 'm',
    'u.ft': 'ft',
    'dc.title': 'DATACARD',
    'dc.b.mission': 'MISSION',
    'dc.b.times': 'TIMES',
    'dc.b.crew': 'CREW',
    'dc.b.nav': 'NAVIGATION',
    'dc.b.refs': 'REFERENCE POINTS',
    'dc.b.radio': 'RADIO',
    'dc.b.fields': 'AIRFIELDS',
    'dc.b.weather': 'WEATHER',
    'dc.b.fuel': 'FUEL',
    'dc.b.loadout': 'LOADOUT',
    'dc.b.threats': 'THREATS',
    'dc.b.notes': 'NOTES',
    'dc.page2': 'DATACARD · NAVIGATION',
    'dc.pageR': 'DATACARD · RADIOS',
    'dc.flightOf': 'GROUP OF {n}',
    'dc.operation': 'OPERATION {op}',
    'dc.thr.low': 'THREAT LOW',
    'dc.thr.moderate': 'THREAT MODERATE',
    'dc.thr.high': 'THREAT HIGH',
    'dc.h.callsign': 'CALLSIGN',
    'dc.h.pilot': 'PILOT',
    'dc.h.crew': 'AIRCRAFT',
    'dc.h.board': 'NO.',
    'dc.h.point': 'POINT',
    'dc.h.course': 'HDG °',
    'dc.h.dist': 'DIST {u}',
    'dc.h.alt': 'ALT {u}',
    'dc.h.spd': 'SPD {u}',
    'dc.h.tos': 'TOS',
    'dc.h.note': 'NOTE',
    'dc.h.ch': 'CH',
    'dc.h.use': 'USE',
    'dc.h.freq': 'FREQ',
    'dc.h.icao': 'ICAO',
    'dc.h.name': 'NAME',
    'dc.h.rwy': 'RWY',
    'dc.role.dep': 'DEP',
    'dc.role.arr': 'ARR',
    'dc.role.alt': 'ALT',
    'dc.b.beacons': 'BEACONS — AIRFIELDS',
    'dc.h.bfield': 'AIRFIELD',
    'dc.h.btype': 'TYPE',
    'dc.h.bcs': 'IDENT',
    'dc.h.bfreq': 'FREQ · CHANNEL',
    'dc.h.brwy': 'RWY',
    'dc.bt.ndb': 'NDB',
    'dc.bt.far': 'Outer NDB',
    'dc.bt.near': 'Inner NDB',
    'dc.w.wind': 'WIND',
    'dc.w.vis': 'VIS',
    'dc.w.qnh': 'QNH',
    'dc.w.clouds': 'CLOUDS',
    'dc.w.calm': 'CALM',
    'dc.fuelqty': 'FUEL',
    'dc.weight': 'WEIGHT',
    'dc.joker': 'JOKER',
    'dc.bingo': 'BINGO',
    'm01': 'JAN', 'm02': 'FEB', 'm03': 'MAR', 'm04': 'APR', 'm05': 'MAY', 'm06': 'JUN',
    'm07': 'JUL', 'm08': 'AUG', 'm09': 'SEP', 'm10': 'OCT', 'm11': 'NOV', 'm12': 'DEC'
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
  document.querySelectorAll('[data-i18n]').forEach(el => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll('[data-i18n-title]').forEach(el => { el.title = t(el.dataset.i18nTitle); });
  document.querySelectorAll('[data-i18n-aria-label]').forEach(el => { el.setAttribute('aria-label', t(el.dataset.i18nAriaLabel)); });
  document.title = 'Datacard Generator — Mission Plan';       // le nom de l'outil, sans traduction
  barPhoneSync();
}

/* Drapeaux dessinés (ils ne s'affichent pas en lettres sous Windows) ; le bouton montre la langue vers laquelle il bascule */
const FLAG_FR = '<svg viewBox="0 0 20 14" width="22" height="15" xmlns="http://www.w3.org/2000/svg"><rect width="7" height="14" fill="#002395"/><rect x="7" width="6" height="14" fill="#fff"/><rect x="13" width="7" height="14" fill="#ED2939"/></svg>';
const FLAG_EN = '<svg viewBox="0 0 20 14" width="22" height="15" xmlns="http://www.w3.org/2000/svg"><rect width="20" height="14" fill="#012169"/><path d="M0,0 L20,14 M20,0 L0,14" stroke="#fff" stroke-width="2.8"/><path d="M0,0 L20,14 M20,0 L0,14" stroke="#C8102E" stroke-width="1.6"/><rect x="8" width="4" height="14" fill="#fff"/><rect y="5" width="20" height="4" fill="#fff"/><rect x="9" width="2" height="14" fill="#C8102E"/><rect y="6" width="20" height="2" fill="#C8102E"/></svg>';

function updateFlagButton() {
  const btn = document.getElementById('btn-lang');
  if (!btn) return;
  btn.innerHTML = CURRENT_LANG === 'fr' ? FLAG_EN : FLAG_FR;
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
function clone(o) { return JSON.parse(JSON.stringify(o)); }
function pad2(n) { return String(n).padStart(2, '0'); }

@@MESSAGES_BLOCK@@
/* L'assistant METAR : le bloc commun metar_block.py (le Briefing Generator le prend aussi) */
@@METAR_BLOCK@@

/* ============= COORDONNÉES DE NAVIGATION ============= */
/* Datum WGS84. Lecture : MGRS, degrés-minutes-secondes, degrés-minutes décimales, degrés décimaux.
   Conversions : série de Krüger (ordre 4) ; cap initial du grand cercle et distance haversine (R = 6 371,0088 km). */
const NAV_MODES = ['course', 'diss', 'mgrs', 'dms'];
const NAV_REFS = ['true', 'mag'];
const NAV_R_KM = 6371.0088;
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
const NAV_KEYS = ['name', 'coord', 'course', 'distance', 'altitude', 'tos', 'speed', 'note'];
const NAV_PRINT_KEYS = NAV_KEYS.filter(k => k !== 'note');       /* ce qui fait une ligne au tableau : la note reste au document, elle ne s'imprime plus */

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

/* Nombre lisible d'un champ Cap / Distance (virgule ou point décimal), sinon null */
function readNum(s) {
  if (typeof s !== 'string') return null;
  const m = /^\s*(\d+(?:[.,]\d+)?)\s*$/.exec(s);
  return m ? parseFloat(m[1].replace(',', '.')) : null;
}

@@MAGVAR_BLOCK@@
@@RADIO_BLOCK@@
@@RADIO_BANDS_BLOCK@@
@@PROJECTION_BLOCK@@
@@DISS_BLOCK@@
/* La déclinaison des caps d'une datacard : null (cap vrai, ou saisie illisible) ; { decl } saisie ; { calc: true, y } calculée,
   y étant l'année décimale de magYearSource (la mission d'HQ, la date de la route, la date de la datacard, l'année saisie, sinon 1985, le 1er juillet) */
function navVar(c) {
  if (dgN.ref !== 'mag') return null;       /* les réglages de cap sont ceux de la mission (mp_nav_v1), l'année celle de la mission (magYearSource), comme au Route Planner */
  if (dgN.mode === 'manual') { const d = parseDecl(dgN.decl); return d == null ? null : { decl: d }; }
  const ys = dgNavYear(c);
  return { calc: true, y: ys.y, ys: ys };
}
/* La déclinaison (°, + vers l'Est) au point pt */
function varAt(nv, pt) { return nv.calc ? magVar(pt.lat, pt.lon, nv.y) : nv.decl; }
/* Une déclinaison au dixième : signe − (U+2212) ou +, virgule en FR, aucun signe pour 0,0 */
function fmtVar(v) {
  const r = Math.round(v * 10) / 10;
  const x = Math.abs(r).toFixed(1);
  const d = CURRENT_LANG === 'fr' ? x.replace('.', ',') : x;
  return r === 0 ? d : (r < 0 ? '\u2212' : '+') + d;
}

/* Pour chaque point de c.nav (même indice) : { pt, est, estDir, calc, blank } — pt : coordonnée saisie lue (ou null) ;
   est : coordonnées estimées par le cap et la distance saisis (ou null), estDir 'prev' (vers l'avant) ou 'next' (à rebours) ;
   calc : { cap, dist, distE } (chaînes) quand la branche (point précédent non vide → ce point) est calculable, sinon null. */
function navLegs(c) {
  const nv = navVar(c);
  const nm = dgU.distance === 'nm';
  const out = [];
  let prev = null;
  c.nav.forEach(r => {
    const blank = !NAV_KEYS.some(k => hasText(r[k]));
    const pt = parseCoord(r.coord);
    let calc = null;
    if (!blank) {
      if (prev && prev.pt && pt) {
        const L = legCalc(prev.pt, pt);
        let brg = gridBrg(dgTheatre(), prev.pt, pt), dv = null;      /* cap grille : depuis le nord de la grille du théâtre */
        if (nv) { dv = varAt(nv, prev.pt); brg = ((brg - dv) % 360 + 360) % 360; }    /* la déclinaison du point de départ de la branche */
        const d = nm ? L.km / NAV_NM_KM : L.km;
        calc = { cap: fmtHdg(brg), dist: String(Math.round(d)), distE: peDistText(L.km, nm, CURRENT_LANG), v: dv };       /* distE : l'éditeur, au format du Route Planner ; l'imprimé garde son arrondi */
      }
    }
    const o = { pt: pt, est: null, estDir: '', calc: calc, blank: blank };
    out.push(o);
    if (!blank && pt) prev = o;       /* le cap et la distance se calculent depuis la ligne positionnée qui précède */
  });
  /* Cap et distance saisis d'un point, lus : { brg (vrai, cap grille), km } ou null ; le cap saisi est magnétique : cap grille = cap + la déclinaison
     de base, le point connu dont on part (le précédent, ou à rebours le suivant) */
  const leg = (i, base) => {
    const r = c.nav[i];
    const cap = readNum(r.course), dist = readNum(r.distance);
    if (cap == null || dist == null || cap > 360 || !(dist > 0)) return null;
    let brg = cap;
    if (nv) brg = (cap + varAt(nv, base)) % 360;
    return { brg: brg, km: nm ? dist * NAV_NM_KM : dist };
  };
  const live = out.map((o, i) => i).filter(i => !out[i].blank);
  /* vers l'avant : le point précédent est placé (saisi ou estimé) */
  live.forEach((i, k) => {
    const o = out[i];
    if (o.pt || k === 0) return;
    const p = out[live[k - 1]], base = p.pt || p.est, L = base ? leg(i, base) : null;
    if (base && L) { o.est = gridDest(dgTheatre(), base, L.brg, L.km); o.estDir = 'prev'; }
  });
  /* à rebours : le point suivant est placé et la branche saisie sur lui est lisible */
  for (let k = live.length - 2; k >= 0; k--) {
    const o = out[live[k]], n = out[live[k + 1]];
    if (o.pt || o.est) continue;
    const base = n.pt || n.est, L = base ? leg(live[k + 1], base) : null;
    if (base && L) {
      const x = gridOrigin(dgTheatre(), base, L.brg, L.km);
      if (x) { o.est = x; o.estDir = 'next'; }
    }
  }
  return out;
}

/* ============= MODÈLE ============= */
/* Les rôles des Horaires : « su » (Mise en route : une heure saisie, antérieure au décollage), « to » (Décollage : suit toujours le premier point de la route liée), « rtb » (le dernier) ; le rôle ne suit pas le libellé */
const TIME_ROLES = { d1: 'su', d2: 'to', d5: 'rtb' };
function defaultTimes() {
  return ['d1', 'd2', 'd3', 'd4', 'd5'].map(k => { const o = { label: t('times.' + k), value: '' }; if (TIME_ROLES[k]) o.role = TIME_ROLES[k]; return o; });
}

function newCard() {
  return {
    meta: { classification: 'confidential', docRef: '', operation: '', mission: '', date: '', time: '' },
    flight: { callsign: '', aircraft: '', count: null, task: '', threat: '' },
    units: { mass: dgU.mass, distance: dgU.distance, altitude: dgU.altitude },       /* toujours égal à la clé mp_units_v1 (dgUnitsSet) */
    mission: { objective: '', execution: [] },
    times: defaultTimes(),
    crew: [],
    nav: [],
    navDisplay: { mode: 'course', ref: 'true', decl: '', vmode: 'calc' },
    refs: [],
    radios: [],
    fields: [],
    weather: { metar: '', wind: '', visibility: '', qnh: '', clouds: '' },
    fuel: { amount: '', weight: '', joker: '', bingo: '' },       /* amount (Carburant) et weight (Poids) : saisis sur une carte libre ou à emport décoché ; sinon calculés d'après l'emport du Flight Configurator (dgFuelView), jamais stockés ici */
    loadout: [],
    threats: [],
    notes: ''
  };
}

/* Le mode de la datacard (Jour | Nuit) : doc.mode vaut 'night', 'day' ou rien ; rien = le défaut du thème (la nuit sous Salle des cartes · nuit et Archives · nuit, le jour sous les six autres). Un document neuf n'en a pas. */
function newDoc() { return { format: FORMAT_ID, cards: [newCard()] }; }
function dgThemeMode() { return /^(cartes|archives)-nuit$/.test(document.body.getAttribute('data-theme')) ? 'night' : 'day'; }
function dgMode() { return doc.mode === 'night' || doc.mode === 'day' ? doc.mode : dgThemeMode(); }

function normClassif(v, fallback) {
  const s = str(v);
  if (CLASSIF_KEYS.indexOf(s) !== -1) return s;
  const m = CLASSIF_LEGACY_MAP[s];
  return m || fallback;
}

function normCount(v) {
  if (typeof v === 'number' || typeof v === 'string') {
    const n = parseInt(v, 10);
    if (Number.isInteger(n) && n >= 1) return n;
  }
  return null;
}

function normStrList(arr, max) {
  return arr.slice(0, max).map(str);
}

/* Le mode de la déclinaison lu : gardé s'il est connu ; sinon « Saisie » quand une valeur saisie se lit (une carte d'avant ce mode
   ne change pas), « Calculée » sinon */
function readVMode(v, decl) {
  return (v === 'calc' || v === 'manual') ? v : (parseDecl(decl) != null ? 'manual' : 'calc');
}

/* La copie figée (c.frz) lue : radios [{ type, posts: [{ r, name, rows: [[canal, canal du cockpit, fréquence]] }] }], emports [{ names, type, lo, rows: [[point, CLSID]] }], bruts [noms], lots de carburant et de poids [{ ranks, fuel, weight, unc }] (en kg) ; ce qui n'a pas la forme est écarté */
function normFrz(o) {
  const arr = v => Array.isArray(v) ? v : [];
  const radios = arr(o.radios).filter(m => gsIsObj(m) && typeof m.type === 'string' && Array.isArray(m.posts)).map(m => ({ type: m.type, posts: m.posts.filter(p => gsIsObj(p) && Array.isArray(p.rows)).map(p => ({ r: Number(p.r) || 0, name: str(p.name), rows: p.rows.filter(r => Array.isArray(r)).map(r => [Number(r[0]) || 0, str(r[1]), str(r[2])]) })) }));
  const loads = arr(o.loads).filter(x => gsIsObj(x) && typeof x.type === 'string' && gsIsObj(x.lo) && Array.isArray(x.rows)).map(x => ({ names: arr(x.names).map(str), type: x.type, lo: { key: str(x.lo.key), label: str(x.lo.label), from: str(x.lo.from), modified: x.lo.modified === true }, rows: x.rows.filter(r => Array.isArray(r)).map(r => [str(r[0]), str(r[1])]) }));
  const out = { radios: radios, loads: loads, raw: arr(o.raw).map(str) };
  const nn = v => (typeof v === 'number' && isFinite(v) ? v : null);
  const fuel = arr(o.fuel).filter(x => gsIsObj(x) && Array.isArray(x.ranks)).map(x => ({ ranks: x.ranks.map(Number).filter(n => Number.isInteger(n) && n > 0), fuel: nn(x.fuel), weight: nn(x.weight), unc: x.unc === true }));
  if (fuel.length) out.fuel = fuel;       /* les lots de carburant et de poids, en kg : la clé n'existe que s'il y en a (une copie d'avant ne change pas) */
  return out;
}

/* Fusion d'une carte lue sur une carte neuve : champ absent → valeur neuve ; champ inconnu → ignoré. */
function normalizeCard(src) {
  const c = newCard();
  if (!src || typeof src !== 'object') return c;
  const meta = src.meta;
  if (meta && typeof meta === 'object') {
    ['docRef', 'operation', 'mission', 'date', 'time'].forEach(k => { if (k in meta) c.meta[k] = str(meta[k]); });
    if ('classification' in meta) c.meta.classification = normClassif(meta.classification, c.meta.classification);
  }
  const fl = src.flight;
  if (fl && typeof fl === 'object') {
    ['callsign', 'aircraft', 'task'].forEach(k => { if (k in fl) c.flight[k] = str(fl[k]); });
    if ('count' in fl) c.flight.count = normCount(fl.count);
    if ('threat' in fl) c.flight.threat = THREAT_KEYS.indexOf(fl.threat) !== -1 ? fl.threat : '';
  }
  c.units = { mass: UNITS_DEFAULT.mass, distance: UNITS_DEFAULT.distance, altitude: UNITS_DEFAULT.altitude };       /* une carte source sans unités est en kg, km, m : setDoc convertit alors ses masses saisies vers la clé */
  const un = src.units;
  if (!(un && typeof un === 'object')) Object.defineProperty(c, '_noUnits', { value: true, enumerable: false });       /* le fichier ne disait pas ses unités : elles ne deviennent pas la clé à l'ouverture */
  if (un && typeof un === 'object') {
    Object.keys(UNIT_CHOICES).forEach(k => { if (k in un && UNIT_CHOICES[k].indexOf(un[k]) !== -1) c.units[k] = un[k]; });
  }
  const mi = src.mission;
  if (mi && typeof mi === 'object') {
    if ('objective' in mi) c.mission.objective = str(mi.objective);
    if (Array.isArray(mi.execution)) c.mission.execution = normStrList(mi.execution, LIMITS.steps);
  }
  if (Array.isArray(src.times)) {
    c.times = src.times.slice(0, LIMITS.times).map(o => {
      const q = { label: str(o && o.label), value: str(o && o.value) };
      if (o && typeof o.pid === 'string' && (o.pid === '' || rwPidValid(o.pid))) q.pid = o.pid;       /* le point de la route liée que la ligne suit ('' : « — aucun — ») ; la clé n'existe que si la ligne en a un */
      if (o && (o.role === 'su' || o.role === 'to' || o.role === 'rtb')) q.role = o.role;       /* le rôle de la ligne : la clé n'existe que si la ligne en a un */
      return q;
    });
    const seenRole = {};
    c.times.forEach(q => { if (q.role !== undefined) { if (seenRole[q.role]) delete q.role; else seenRole[q.role] = true; } });       /* un rôle par carte au plus : le premier l'emporte */
    if (!c.times.some(q => q.role !== undefined)) {
      /* une carte ancienne, sans aucun rôle : il va à la première ligne dont le libellé est celui de la Mise en route, du Décollage ou de RTB (en français ou en anglais) */
      Object.keys(TIME_ROLES).forEach(k => {
        const names = [I18N.fr['times.' + k], I18N.en['times.' + k]], x = c.times.find(q => q.role === undefined && names.indexOf(q.label) >= 0);
        if (x) x.role = TIME_ROLES[k];
      });
    }
    c.times.forEach(q => { if (q.role === 'su' && q.pid !== undefined) delete q.pid; });       /* la Mise en route est un T0 : une carte qui lui donnait un point le perd (son heure reste) */
  }
  if (Array.isArray(src.crew)) {
    /* une ligne d'une carte ancienne porte « crew » (l'équipier) : il est gardé après le pilote, « VIPER / HUSKER », et la clé disparaît */
    c.crew = src.crew.slice(0, LIMITS.crew).map(o => {
      let pilot = str(o && o.pilot);
      const old = str(o && o.crew).trim();
      if (old !== '') { pilot = pilot.trim(); pilot = pilot !== '' ? pilot + ' / ' + old : old; }
      const row = { callsign: str(o && o.callsign), pilot: pilot, type: str(o && o.type), board: str(o && o.board) };
      if (o && typeof o.dflt === 'string' && o.dflt !== '') row.dflt = o.dflt;       /* l'étiquette par défaut d'une unité d'une carte liée (le FC : groupe-rang) */
      return row;
    });
  }
  if (Array.isArray(src.nav)) {
    c.nav = src.nav.slice(0, LIMITS.nav * 2).map(o => {       /* 30 points de route et leurs lignes propres : une fusion ne retire jamais une ligne */
      const l = { name: str(o && o.name), course: str(o && o.course), distance: str(o && o.distance),
        altitude: str(o && o.altitude), tos: str(o && o.tos), note: str(o && o.note), coord: str(o && o.coord) };
      if (str(o && o.speed) !== '') l.speed = str(o.speed);       /* facultative : la vitesse d'une ligne qui n'est pas un point de la route (un point de la route a celle de la route) */
      if (o && rwPidValid(o.pid)) l.pid = o.pid;       /* un point de la route du Route Planner ; sans pid, une ligne propre */
      if (o && typeof o.after === 'string' && (o.after === '' || rwPidValid(o.after))) l.after = o.after;       /* l'ancre d'une ligne propre : le pid du point de route qui la précède */
      return l;
    });
  }
  const nd = src.navDisplay;
  if (nd && typeof nd === 'object') {
    if (NAV_MODES.indexOf(nd.mode) !== -1) c.navDisplay.mode = nd.mode;
    if (NAV_REFS.indexOf(nd.ref) !== -1) c.navDisplay.ref = nd.ref;
    if ('decl' in nd) c.navDisplay.decl = str(nd.decl);
    c.navDisplay.vmode = readVMode(nd.vmode, c.navDisplay.decl);
  }
  if (Array.isArray(src.refs)) {
    let nc = 0, no = 0;
    c.refs = src.refs.filter(o => { const rt = !!(o && rwPidValid(o.pid)); if (rt ? nc >= LIMITS.refs : no >= LIMITS.refs) return false; if (rt) nc++; else no++; return true; }).map(o => {
      const l = { name: str(o && o.name), coord: str(o && o.coord), altitude: str(o && o.altitude), note: str(o && o.note) };
      if (o && rwPidValid(o.pid)) l.pid = o.pid;       /* une référence du Route Planner ; sans pid, une référence propre à la carte */
      return l;
    });
  }
  if (Array.isArray(src.refsOff)) { const off = src.refsOff.filter(p => rwPidValid(p)); if (off.length) c.refsOff = off; }       /* les références du Route Planner que cette carte ne montre pas */
  if (Array.isArray(src.radios)) {
    c.radios = src.radios.slice(0, LIMITS.radios).map(r => ({
      name: str(r && r.name),
      channels: Array.isArray(r && r.channels)
        ? r.channels.slice(0, LIMITS.channels).map(ch => ({
            channel: str(ch && ch.channel), label: str(ch && ch.label),
            frequency: str(ch && ch.frequency), modulation: str(ch && ch.modulation)
          }))
        : []
    }));
  }
  if (Array.isArray(src.fields)) {
    c.fields = src.fields.slice(0, LIMITS.fields).map(f => ({
      role: (f && ['', 'dep', 'arr', 'alt'].indexOf(f.role) !== -1) ? f.role : '',
      icao: str(f && f.icao), name: str(f && f.name), runway: str(f && f.runway), frequency: str(f && f.frequency)
    }));
  }
  const we = src.weather;
  if (we && typeof we === 'object') {
    ['metar', 'wind', 'visibility', 'qnh', 'clouds'].forEach(k => { if (k in we) c.weather[k] = str(we[k]); });
  }
  const fu = src.fuel;
  if (fu && typeof fu === 'object') {
    ['amount', 'weight', 'joker', 'bingo'].forEach(k => { if (k in fu) c.fuel[k] = str(fu[k]); });
  }
  if (Array.isArray(src.loadout)) c.loadout = normStrList(src.loadout, LIMITS.loadout);
  if (Array.isArray(src.threats)) c.threats = normStrList(src.threats, LIMITS.threats);
  if ('notes' in src) c.notes = str(src.notes);
  if (typeof src.gsId === 'string' && src.gsId !== '') {       /* carte liée à un groupe de la fiche (flight_set_v1) : son fcId, les canaux affichés, le choix de l'emport */
    c.gsId = src.gsId;
    c.gsSide = gsSide(src.gsSide);
    c.radioSel = {};
  }
  if (rwRidValid(src.rid)) c.rid = src.rid;       /* la route d'une carte libre ; celle d'une carte liée est celle de son groupe, gardée ici : si le groupe disparaît, la carte garde sa route */
  if ('loadoutFc' in src) c.loadoutFc = src.loadoutFc === true;       /* une carte devenue libre garde ses canaux affichés et le choix de l'emport (rien ne se perd) */
  if (src.radioSel && typeof src.radioSel === 'object' && !Array.isArray(src.radioSel)) {
    c.radioSel = {};
    Object.keys(src.radioSel).forEach(k => {
      const o = src.radioSel[k];
      if (uiKeyOk(k) && o && typeof o === 'object') c.radioSel[k] = { on: o.on === true, label: str(o.label), mod: str(o.mod) };
    });
  }
  if (src.gsGone === true) { c.gsGone = true; if ('gsSide' in src) c.gsSide = gsSide(src.gsSide); }       /* une carte dont le groupe a disparu garde son camp : relue, elle ne le perd plus (le document relu est celui qui a été écrit) */
  const fz = src.frz;
  if (gsIsObj(fz)) c.frz = normFrz(fz);
  if (!c.gsId) syncGroup(c);
  const out = dgCanonCard(c);
  if (c._noUnits) Object.defineProperty(out, '_noUnits', { value: true, enumerable: false });       /* le drapeau suit la carte rangée */
  return out;
}

/* L'ordre des clés d'une carte : celui de newCard(), puis les clés facultatives, chacune à sa place (une clé qui manque et que le module pose plus tard, loadoutFc, ne se range pas en fin d'objet) ; une clé inconnue suit.
   Le même contenu s'écrit donc au même texte, quel que soit le chemin qui l'a construit : un chargement qui ne change rien ne réécrit pas datacard_state_v1. */
const DG_CARD_OPTIONAL = ['refsOff', 'gsId', 'gsSide', 'radioSel', 'rid', 'loadoutFc', 'gsGone', 'frz'];
function dgCanonCard(c) {
  const o = {}, has = k => Object.prototype.hasOwnProperty.call(c, k);
  Object.keys(newCard()).concat(DG_CARD_OPTIONAL).forEach(k => { if (has(k)) o[k] = c[k]; });
  Object.keys(c).forEach(k => { if (uiKeyOk(k) && !Object.prototype.hasOwnProperty.call(o, k)) o[k] = c[k]; });
  return o;
}
function dgCanonDoc(d) { return Object.assign(uiCopy(d), { cards: d.cards.map(dgCanonCard) }); }

function normalizeDoc(src) {
  const d = { format: FORMAT_ID, cards: [] };
  if (src && typeof src === 'object') {
    if (src.mode === 'night' || src.mode === 'day') d.mode = src.mode;
    if (Array.isArray(src.cards)) d.cards = src.cards.map(normalizeCard);
    if (dgTheatreOk(src.theatre)) d.theatre = src.theatre;       /* le théâtre du document ; absent tant qu'aucun n'a été choisi ou pris */
  }
  if (!d.cards.length) d.cards = [newCard()];
  return d;
}

/* Une carte « neuve et intacte » : aucune valeur saisie (les libellés d'horaires par défaut ne comptent pas). */
function isBlankCard(c) {
  const n = newCard();
  const a = clone(c), b = clone(n);
  a.times = a.times.map(x => ({ label: '', value: x.value }));
  b.times = b.times.map(x => ({ label: '', value: x.value }));
  return JSON.stringify(a) === JSON.stringify(b);
}
function isBlankDoc(d) { return d.cards.length === 1 && isBlankCard(d.cards[0]); }

/* ============= LE THÉÂTRE DU DOCUMENT (lot mp-dg-terrains-liste) =============
   Une clé de plus dans datacard_state_v1 : theatre, un des quatorze théâtres de DG_THEATRES (la liste de la barre, comme au Route Planner) ; absente tant qu'aucun théâtre n'a été choisi ou pris :
   le document est alors au théâtre par défaut du Route Planner. Le théâtre est partagé avec le Route Planner par la clé mp_theatre_v1 = { theatre } (sans horodatage : réécrire la même valeur ne déclenche aucun
   évènement « storage »), dans les deux sens : le dernier changement gagne. À vide, le document prend celui de la fiche des groupes, puis celui de la route enregistrée. */
const DG_THEATRES = ['Caucasus', 'GermanyCW', 'Syria', 'PersianGulf', 'Normandy', 'TheChannel', 'Nevada', 'MarianaIslands', 'MarianaIslandsWWII', 'Kola', 'SinaiMap', 'Iraq', 'Afghanistan', 'Falklands'];       /* les quatorze théâtres du Route Planner, dans son ordre ; les faits du jeu n'existent que pour onze d'entre eux */
const DG_THEATRE_DEFAULT = 'Caucasus';       /* le théâtre d'un profil neuf au Route Planner */
const KEY_THEATRE = 'mp_theatre_v1';
function dgTheatreOk(id) { return typeof id === 'string' && DG_THEATRES.indexOf(id) !== -1; }
function dgTheatre() { return dgTheatreOk(doc.theatre) ? doc.theatre : DG_THEATRE_DEFAULT; }
function dgReadTheatreKey() {
  try {
    const o = JSON.parse(localStorage.getItem(KEY_THEATRE));
    return o && typeof o === 'object' && dgTheatreOk(o.theatre) ? o.theatre : '';
  } catch (e) { return ''; }
}
function dgWriteTheatreKey(id) {
  if (dgReadTheatreKey() === id) return;       /* déjà là : aucune écriture */
  try { localStorage.setItem(KEY_THEATRE, JSON.stringify({ theatre: id })); } catch (e) { /* stockage indisponible : comme les autres écritures du module */ }
}
/* La liste de la barre : les quatorze théâtres, dans la langue de l'interface, au théâtre du document */
function dgFillTheatre() {
  const s = document.getElementById('theatre');
  if (!s) return;
  s.innerHTML = DG_THEATRES.map(id => '<option value="' + id + '">' + esc(t('th.' + id)) + '</option>').join('');
  s.value = dgTheatre();
}
/* Un théâtre choisi dans la liste de la barre, ou venu de l'autre module (fromKey) : le document le prend, la liste des terrains suit ; un choix de l'utilisateur est écrit dans mp_theatre_v1 */
function dgSetTheatre(id, fromKey) {
  if (!dgTheatreOk(id)) return;
  doc.theatre = id;
  if (!fromKey) dgWriteTheatreKey(id);
  const s = document.getElementById('theatre');
  if (s && s.value !== id) s.value = id;
  doc.cards.forEach(c => { const f = dgFlightOf(c); if (f) afRouteFill(c, f); });       /* DEP et ARR de la route, si la fiche est de ce théâtre */
  if (fromKey) persistStateIfChanged(); else persistState();       /* un théâtre venu de l'autre module ne réécrit le document que s'il en change le contenu */
  renderEditor(true);
  renderPreview();
}
/* L'autre module a écrit mp_theatre_v1 */
function dgFollowTheatre() {
  const k = dgReadTheatreKey();
  if (k && k !== doc.theatre) dgSetTheatre(k, true);
}
/* À vide, le théâtre du document est celui de la fiche des groupes, sinon celui de la route enregistrée ; rend vrai s'il en a pris un */
function dgAdoptTheatre() {
  if (doc.theatre) return false;
  let th = dgTheatreOk(DGG.theatre) ? DGG.theatre : '';
  if (!th) { const r = readJsonKey(KEY_ROUTE), rt = r && !Array.isArray(r) ? str(r.theatre) : ''; if (dgTheatreOk(rt)) th = rt; }
  if (!th) return false;
  doc.theatre = th;
  const s = document.getElementById('theatre');
  if (s && s.value !== th) s.value = th;
  return true;
}

/* ============= LES UNITÉS PARTAGÉES (lot mp-theatre-unique) =============
   Une clé de stockage, mp_units_v1 = { mass, distance, altitude } (kg|lb, km|nm, m|ft), que le Route Planner (distance, altitude) et ce module lisent et écrivent ; sans horodatage,
   écrite seulement si un champ diffère de ce qu'elle porte (réécrire la même valeur ne déclenche aucun évènement « storage » : c'est ce qui coupe la boucle), et jamais réécrite quand elle
   vient de l'autre module. Un champ absent ou invalide vaut kg, km, m. dgU est la valeur en cours : toute carte porte la même dans c.units (datacard_state_v1 et les fichiers écrits
   gardent leur format), et tout rendu lit dgU. Un document ouvert, importé ou lu d'une route donne sa première carte à la clé (dgUnitsAdopt) ; l'exemple suit la clé. */
const KEY_UNITS = 'mp_units_v1';
const UNITS_DEFAULT = { mass: 'kg', distance: 'km', altitude: 'm' };
const dgU = { mass: 'kg', distance: 'km', altitude: 'm' };
function dgUnitsNorm(o) {
  const r = {};
  Object.keys(UNITS_DEFAULT).forEach(k => { r[k] = o && typeof o === 'object' && UNIT_CHOICES[k].indexOf(o[k]) !== -1 ? o[k] : UNITS_DEFAULT[k]; });
  return r;
}
/* La clé lue et normalisée ; null si elle est absente ou n'est pas un objet */
function dgReadUnitsKey() {
  try {
    const o = JSON.parse(localStorage.getItem(KEY_UNITS));
    return o && typeof o === 'object' && !Array.isArray(o) ? dgUnitsNorm(o) : null;
  } catch (e) { return null; }
}
function dgWriteUnitsKey(u) {
  let raw = null;
  try { raw = JSON.parse(localStorage.getItem(KEY_UNITS)); } catch (e) { raw = null; }
  if (raw && typeof raw === 'object' && Object.keys(UNITS_DEFAULT).every(k => raw[k] === u[k])) return;       /* déjà là : aucune écriture */
  try { localStorage.setItem(KEY_UNITS, JSON.stringify({ mass: u.mass, distance: u.distance, altitude: u.altitude })); } catch (e) { /* stockage indisponible : comme les autres écritures du module */ }
}
/* Poser les unités : dgU, chaque carte, le menu ; la clé s'écrit sauf si elles viennent de la clé (fromKey). Rend vrai si elles ont changé. */
function dgUnitsSet(u, fromKey) {
  const n = dgUnitsNorm(u);
  const changed = Object.keys(UNITS_DEFAULT).some(k => dgU[k] !== n[k]);
  Object.assign(dgU, n);
  const stale = doc.cards.some(c => !c.units || Object.keys(UNITS_DEFAULT).some(k => c.units[k] !== n[k]));       /* une carte stockée qui diffère de la clé : elle est remise à la clé et la persistance a lieu */
  doc.cards.forEach(c => { dgMassConv(c, n.mass); c.units = { mass: n.mass, distance: n.distance, altitude: n.altitude }; });       /* les masses saisies passent de l'unité de la carte à la nouvelle */
  if (!fromKey) dgWriteUnitsKey(n);
  dgUnitsSync();
  if (changed || stale) { persistState(); renderEditor(true); renderPreview(); }
  return changed;
}
/* Un document ouvert, importé ou lu d'une route : les unités valides de sa première carte deviennent la clé */
function dgUnitsAdopt(units) { return dgUnitsSet(units); }
/* L'autre module a écrit mp_units_v1 */
function dgFollowUnits() {
  const k = dgReadUnitsKey();
  if (k && Object.keys(UNITS_DEFAULT).some(f => dgU[f] !== k[f])) dgUnitsSet(k, true);
}

/* ============= ÉTAT ============= */
let doc = newDoc();
let curIdx = 0;

function curCard() { return doc.cards[curIdx]; }

const DG_DOC = { raw: '', timer: 0 };       /* le texte de datacard_state_v1 que cet onglet a écrit ou lu en dernier */
function persistState() {
  try { const s = JSON.stringify(dgCanonDoc(doc)); localStorage.setItem(KEY_STATE, s); DG_DOC.raw = s; } catch (e) { /* quota ou stockage indisponible */ }
}

/* Écrit le document seulement si son contenu diffère de celui qui est stocké : le même contenu aux clés dans un autre ordre ne réécrit rien (le stockage que « Restaurer » vient de rendre reste, à l'octet, celui d'avant le geste) */
function persistStateIfChanged() {
  try {
    const raw = localStorage.getItem(KEY_STATE);
    if (raw !== null && gsStable(JSON.parse(raw)) === gsStable(doc)) { DG_DOC.raw = raw; return; }
  } catch (e) { /* illisible : il s'écrit */ }
  persistState();
}

function loadState() {
  try {
    const raw = localStorage.getItem(KEY_STATE);
    if (raw) { doc = normalizeDoc(JSON.parse(raw)); curIdx = 0; DG_DOC.raw = raw; return; }
  } catch (e) { /* état illisible : document neuf */ }
  doc = newDoc();
  curIdx = 0;
}

function setDoc(next) {
  if (doc.theatre) next.theatre = doc.theatre;       /* ouvrir un fichier, l'exemple ou une carte blanche ne change pas le théâtre choisi ; un fichier n'en pose un que si le document n'en a pas */
  doc = next;
  doc.cards.forEach(c => { dgMassConv(c, dgU.mass); c.units = { mass: dgU.mass, distance: dgU.distance, altitude: dgU.altitude }; });       /* « Exemple », une carte blanche, un fichier : les cartes suivent la clé, et leurs masses saisies passent de l'unité de la carte à celle de la clé */
  curIdx = 0;
  const ts = document.getElementById('theatre');
  if (ts && ts.value !== dgTheatre()) ts.value = dgTheatre();       /* un fichier a pu poser le théâtre d'un document qui n'en avait pas */
  doc.cards.forEach(c => { c.navDisplay.ref = dgN.ref; c.navDisplay.decl = dgN.decl; c.navDisplay.vmode = dgN.mode; });       /* les cartes suivent les réglages de cap de la mission (mp_nav_v1) */
  gsApplyAll(true);
  dgSyncRoutes();
  persistState();
  renderAll();
}

@@ROUTE_PACK_BLOCK@@
@@ROUTE_THEATRE_BLOCK@@
@@GROUP_STORE_BLOCK@@
@@AIRFIELDS_BLOCK@@
@@ROUTE_WRITE_BLOCK@@
@@ROUTE_TIMING_BLOCK@@
@@IMPORT_BLOCK@@
const WEAPON_NAMES = @@WEAPON_NAMES@@;
const AIRCRAFT_PYLONS = @@AIRCRAFT_PYLONS@@;
const AIRCRAFT_LIMITS = @@AIRCRAFT_LIMITS@@;
const AIRCRAFT_MASSES = @@AIRCRAFT_MASSES@@;       /* les masses à vide, maximales et des obus des types du Flight Configurator, et leurs options d'équipement (data/aircraft_masses.json) : le poids au décollage, payloadTakeoff */
@@PAYLOAD_BLOCK@@
@@AIRCRAFT_TYPES_BLOCK@@
/* ============= LA NAVIGATION EST LA ROUTE (lot mp-dg-nav-route) =============
   La navigation d'une datacard est une route de route_set_v1 : ce qu'on y saisit s'écrit dans la route (bloc d'écriture, route_write_block.py), ce que le Route Planner change s'y voit.
   Une ligne de nav est un point de la route (elle porte pid) ou une ligne propre (pas de position : « Décollage », une heure seule) ; une ligne propre s'ancre après le point de route qui la précède
   (after : son pid, ou '' en tête) et garde sa place quand la route change. À la route : nom, coordonnée, altitude, altRef. À la carte, par pid : heure (tos) et note ; chaque ligne de route garde la dernière
   copie du nom, de la coordonnée et de l'altitude. La route d'une carte liée est routeLink.rid de son groupe ; celle d'une carte libre, sa clé rid.
   Les références sont celles du Route Planner (route_state_v1.refs, communes à la mission) : chaque datacard les lit, en montre ou non chacune (refsOff : les pid masqués sur cette carte), et en écrit par le bloc.
   Les réglages de cap (vrai ou magnétique, déclinaison, année) sont ceux de la mission : mp_nav_v1, la règle de mp_units_v1. */
const KEY_NAV = 'mp_nav_v1';
const dgN = { ref: 'true', mode: 'calc', decl: '', year: '', force: false };       /* la valeur en cours : tout rendu la lit */
const DG_ALTREF = {};       /* « rid:pid » → 'AGL' | 'MSL' : ce que la route dit de ses points ; jamais enregistré */
const DG_ALTREFR = {};      /* pid → 'AGL' | 'MSL' : ce que le Route Planner dit de ses références */
function dgAltKey(c, pid) { return dgRidOf(c) + ':' + pid; }
const DG_RT = { timer: 0 };

function dgNavNorm(o) {
  const nd = isPlainObject(o) ? o : {};
  const decl = str(nd.decl);
  return { ref: nd.ref === 'mag' ? 'mag' : 'true', decl: decl, mode: (nd.mode === 'calc' || nd.mode === 'manual') ? nd.mode : (parseDecl(decl) != null ? 'manual' : 'calc'),
    year: (typeof nd.year === 'string' && /^\d{1,4}$/.test(nd.year)) ? nd.year : '', force: nd.force === true };
}
function dgNavSame(a, b) { return a.ref === b.ref && a.mode === b.mode && a.decl === b.decl && a.year === b.year && a.force === b.force; }
function dgReadNavKey() {
  try { const o = JSON.parse(localStorage.getItem(KEY_NAV)); return isPlainObject(o) ? dgNavNorm(o) : null; } catch (e) { return null; }
}
function dgWriteNavKey(n) {
  const cur = dgReadNavKey();
  if (cur && dgNavSame(cur, n)) return;       /* déjà là : aucune écriture */
  try { localStorage.setItem(KEY_NAV, JSON.stringify({ ref: n.ref, mode: n.mode, decl: n.decl, year: n.year, force: n.force })); } catch (e) { /* stockage indisponible : comme les autres écritures du module */ }
}
function dgNavOfCard(c) { return dgNavNorm({ ref: c.navDisplay.ref, decl: c.navDisplay.decl, mode: c.navDisplay.vmode }); }
/* Poser les réglages : dgN, chaque carte (c.navDisplay garde ses réglages de cap égaux à la clé), l'éditeur ; la clé s'écrit sauf s'ils viennent de la clé (fromKey) ; route_state_v1.navDisplay lui reste égal */
function dgNavSet(n, fromKey) {
  const nn = dgNavNorm(n);
  const changed = !dgNavSame(dgN, nn);
  Object.assign(dgN, nn);
  const stale = doc.cards.some(c => c.navDisplay.ref !== dgN.ref || c.navDisplay.decl !== dgN.decl || c.navDisplay.vmode !== dgN.mode);
  doc.cards.forEach(c => { c.navDisplay.ref = dgN.ref; c.navDisplay.decl = dgN.decl; c.navDisplay.vmode = dgN.mode; });
  if (!fromKey) { rwSetNavDisplay(dgN); dgWriteNavKey(dgN); }
  if (changed || stale) { if (!fromKey) persistState(); renderEditor(true); renderPreview(); }
  return changed;
}
/* Un document ouvert ou importé : les réglages de sa première carte deviennent la clé */
function dgNavAdopt(c) { return dgNavSet(Object.assign(dgNavOfCard(c), { year: dgN.year, force: dgN.force })); }       /* le format de carte ne porte ni l'année ni « Forcer » : ils restent ceux de la clé */
/* Sans clé, le Route Planner fait foi : les cinq champs de route_state_v1.navDisplay s'il existe */
function dgStateNav() { const st = rwReadState(); return st && isPlainObject(st.navDisplay) ? dgNavNorm(st.navDisplay) : null; }
function dgFollowNav() {
  const k = dgReadNavKey();
  if (k && !dgNavSame(dgN, k)) dgNavSet(k, true);
}
/* L'année des caps : celle de la mission (magYearSource, comme au Route Planner), sinon la date reçue avec la route de la carte c (paquet, mission de HQ), sinon la saisie, sinon 1985 */
function dgNavYear(c) { return magYearSource(dgTheatre(), dgN.year, dgN.force, dgRouteDate(c), c.meta.date); }       /* la date de la datacard passe après celle de la route (elle seule en passe une : le Route Planner et le Flight Configurator n'ont pas de date de carte) */
/* La ligne de la mission d'HQ (mission_line_block.py) : le théâtre du document, la src de dgNavYear (de la carte courante : la mission d'HQ ne dépend d'aucune date de carte ni de route) et si la déclinaison est employée (cap magnétique, mode calculé) ; sans elle, la src n'est pas lue */
function dgMissionLine() { const calc = dgN.ref === 'mag' && dgN.mode === 'calc', c = curCard(); return { theatre: dgTheatre(), src: calc && c ? dgNavYear(c).src : '', calc: calc }; }
/* La date reçue avec la route que suit la carte : celle de la route du jeu (liée, du théâtre commun) ; sans route du jeu, celle de la copie de route du groupe (importée, pas encore reprise par le Route Planner) ; '' sans date lisible */
function dgRouteDate(c) {
  if (!c) return '';
  const info = dgRouteInfo(c);
  if (info.state === 'linked') return magRouteDate(info.route.missionDate);
  if (info.state === 'other') return '';
  const f = c.gsId ? dgFlightOf(c) : null;
  return f && gsIsObj(f.route) ? magRouteDate(f.route.missionDate) : '';
}

/* ----- La route d'une carte ----- */
function dgRidOf(c) {
  if (c.gsId) { const f = dgFlightOf(c); return f && gsIsObj(f.routeLink) && typeof f.routeLink.rid === 'string' ? f.routeLink.rid : ''; }
  return typeof c.rid === 'string' ? c.rid : '';
}
function dgRouteSet() { const set = rwReadSet(), st = rwReadState(); if (set) rwFresh(set, st); return { set: set, st: st }; }
/* L'état de la route d'une carte : linked (une route du théâtre commun), other (une route d'un autre théâtre), gone (le lien reste, la route n'est plus), none (aucune), full (aucune, et 12 routes sur le théâtre commun) */
function dgRouteInfo(c, rs) {
  rs = rs || dgRouteSet();
  const C = dgCommonTheatre(), rid = dgRidOf(c), f = dgFlightOf(c);
  const route = rid && rs.set ? rs.set.routes.find(r => r.rid === rid) : null;
  if (route) {
    const th = routeTheatre(route, rwRefTheatre(rs.st));
    return th === C ? { state: 'linked', rid: rid, route: route, name: str(route.name) } : { state: 'other', rid: rid, route: route, name: str(route.name), th: th };
  }
  if (rid) return { state: 'gone', rid: rid, name: f && gsIsObj(f.routeLink) ? str(f.routeLink.name) : '' };
  return { state: rs.set && rwRoutesOf(rs.set, C, rs.st).length >= RW_MAX_ROUTES ? 'full' : 'none', rid: '' };
}
/* Le nom de la route que la première position d'une carte crée : le groupe (carte liée), sinon l'indicatif, sinon le nom de la carte dans la liste */
function dgNewRouteName(c) {
  const f = dgFlightOf(c);
  const n = f ? dgFlightLabel(f, dgFlightPos(f.fcId)) : (c.flight.callsign.trim() || dgCardName(c, Math.max(0, doc.cards.indexOf(c))));
  return n.slice(0, 60);
}
function dgRoutesOfC(rs) {
  rs = rs || dgRouteSet();
  return rs.set ? rwRoutesOf(rs.set, dgCommonTheatre(), rs.st) : [];
}
function dgAltMeters(s) {
  const v = parseFloat(String(s).replace(',', '.'));
  if (!isFinite(v)) return 0;
  return Math.round((dgU.altitude === 'ft' ? v * FT_M : v) * 10) / 10;
}
function dgAltRead(s) { const v = parseFloat(String(s).replace(',', '.')); return isFinite(v) && /^\s*[+-]?\d+(?:[.,]\d+)?\s*$/.test(String(s)) ? v : null; }
function dgRound7(v) { return Math.round(v * 1e7) / 1e7; }

/* La ligne d'un point de route : la dernière copie du nom, de la coordonnée et de l'altitude ; le texte déjà saisi est gardé quand il dit la même chose (le format de la coordonnée, « 150 » pour 150) ; l'heure et la note, par pid */
function dgRouteLine(o, p) {
  const mg = toMGRS(p.lat, p.lon) || '';
  let coord = mg;
  if (o && hasText(o.coord)) { const q = parseCoord(o.coord); if (q && (toMGRS(q.lat, q.lon) || '') === mg) coord = o.coord; }
  const alt = routeAltStr(typeof p.alt === 'number' ? p.alt : 0, dgU.altitude);
  let altitude = alt;
  if (o && hasText(o.altitude)) { const v = dgAltRead(o.altitude); if (v != null && String(Math.round(v)) === alt) altitude = o.altitude; }
  return { pid: p.pid, name: str(p.name), course: '', distance: '', altitude: altitude, tos: o ? o.tos : '', note: o ? o.note : '', coord: coord };
}
/* La nav d'une carte relue de sa route : un point neuf apparaît (sans heure ni note), un point retiré disparaît avec les siennes, un point déplacé garde les siennes ; les lignes propres gardent leur ancre
   (ancre disparue : après le point de route précédent encore là, sinon en tête) */
function dgMergeNav(c, route) {
  const pts = route.points.filter(p => rwObj(p) && rwValidCoord(p.lat, p.lon) && rwPidValid(p.pid));
  const ids = new Set(pts.map(p => p.pid));
  const byPid = new Map();
  c.nav.forEach(l => { if (l.pid) byPid.set(l.pid, l); });
  /* Un document d'avant le lot : une ligne sans pid qui a une position est un point de la route copié une fois ; elle est rapprochée d'un point libre de la route, par le nom (casse et espaces ignorés, premier point libre),
     sinon par la coordonnée (moins de 50 m) ; rapprochée, son heure et sa note passent au pid ; sinon elle reste une ligne propre sans sa coordonnée */
  const matched = new Map(), legacy = c.nav.filter(l => !l.pid && parseCoord(l.coord));
  if (legacy.length) {
    const taken = new Set(c.nav.filter(l => l.pid && ids.has(l.pid)).map(l => l.pid));
    const norm = s => String(s || '').replace(/\s+/g, '').toLowerCase();
    legacy.forEach(l => {
      let p = norm(l.name) !== '' ? pts.find(q => !taken.has(q.pid) && norm(q.name) === norm(l.name)) : null;
      if (!p) { const q0 = parseCoord(l.coord); p = pts.find(q => !taken.has(q.pid) && legCalc(q0, q).km < 0.05); }
      if (p) { taken.add(p.pid); matched.set(l, p.pid); byPid.set(p.pid, l); }
    });
  }
  const own = {};
  let last = '';
  c.nav.forEach(l => {
    if (l.pid) { if (ids.has(l.pid)) last = l.pid; return; }
    if (matched.has(l)) { last = matched.get(l); return; }
    let a = typeof l.after === 'string' ? l.after : last;
    if (a !== '' && !ids.has(a)) a = last;
    const o = Object.assign(uiCopy(l), { after: a });
    if (parseCoord(o.coord)) o.coord = '';
    (own[a] = own[a] || []).push(o);
  });
  const out = [];
  (own[''] || []).forEach(l => out.push(l));
  pts.forEach(p => { out.push(dgRouteLine(byPid.get(p.pid), p)); (own[p.pid] || []).forEach(l => out.push(l)); });
  return out;       /* aucune ligne n'est retirée : au-delà de 30 le bandeau le dit */
}
/* Les références du Route Planner relues dans la carte : celles de route_state_v1.refs (pid) d'abord, dans l'ordre du Route Planner, puis les références propres de la carte (sans pid) */
function dgRefLine(o, p) {
  const mg = toMGRS(p.lat, p.lon) || '';
  let coord = mg;
  if (o && hasText(o.coord)) { const q = parseCoord(o.coord); if (q && (toMGRS(q.lat, q.lon) || '') === mg) coord = o.coord; }
  const alt = routeAltStr(typeof p.alt === 'number' ? p.alt : 0, dgU.altitude);
  let altitude = alt;
  if (o && hasText(o.altitude)) { const v = dgAltRead(o.altitude); if (v != null && String(Math.round(v)) === alt) altitude = o.altitude; }
  return { pid: p.pid, name: str(p.name), coord: coord, altitude: altitude, note: o ? o.note : '' };
}
function dgSyncCardRefs(c, st) {
  const R = st && Array.isArray(st.refs) ? st.refs.filter(p => rwObj(p) && rwValidCoord(p.lat, p.lon) && rwPidValid(p.pid)).slice(0, LIMITS.refs) : [];
  const had = c.refs.some(x => x.pid);
  if (!R.length && !had) return;
  const by = new Map();
  c.refs.forEach(x => { if (x.pid) by.set(x.pid, x); });
  c.refs = R.map(p => dgRefLine(by.get(p.pid), p)).concat(c.refs.filter(x => !x.pid).slice(0, LIMITS.refs));
  if (Array.isArray(c.refsOff)) {
    const ids = new Set(R.map(p => p.pid));
    c.refsOff = c.refsOff.filter(id => ids.has(id));
    if (!c.refsOff.length) delete c.refsOff;
  }
}
/* Les points de la copie de route d'un groupe qui n'a pas de routeLink (lus de la mission par le Flight Configurator) : { name, lat, lon, alt, altRef } ; vide sans théâtre commun ou sans projection */
function dgGroupPoints(c) {
  const f = dgFlightOf(c), th = DGG.theatre;
  if (!f || gsIsObj(f.routeLink) || !gsIsObj(f.route) || th !== dgCommonTheatre() || !Object.prototype.hasOwnProperty.call(TM_PARAMS, th)) return [];
  const src = f.route.points, keys = gsIsObj(src) && !Array.isArray(src) ? Object.keys(src).filter(k => /^\d+$/.test(k)).sort((a, b) => a - b) : [];
  const list = Array.isArray(src) ? src : keys.map(k => src[k]);
  const out = [];
  list.forEach((p, i) => {
    if (!gsIsObj(p) || typeof p.x !== 'number' || typeof p.y !== 'number' || !isFinite(p.x) || !isFinite(p.y) || out.length >= RW_MAX_POINTS) return;
    const ll = dcsToLl(th, p.x, p.y);
    if (!rwValidCoord(ll.lat, ll.lon)) return;
    out.push({ name: hasText(p.name) ? String(p.name).trim() : 'WP' + (out.length + 1), lat: ll.lat, lon: ll.lon, alt: typeof p.alt === 'number' && isFinite(p.alt) ? p.alt : 0, altRef: p.alt_type === 'BARO' ? 'MSL' : 'AGL', key: keys[i], kmh: typeof p.speed === 'number' && p.speed > 0 ? Math.round(p.speed * 36000) / 10000 : 0 });
  });
  return out;
}
function dgSyncCardNav(c, rs) {
  const info = dgRouteInfo(c, rs);
  if (c.gsId) { const r = dgRidOf(c); if (r) c.rid = r; else delete c.rid; }       /* la route d'une carte liée est gardée à la carte : si le groupe disparaît, la carte la garde */
  if (info.state === 'none' && c.gsId && !c.nav.some(l => anyText(l, NAV_KEYS))) {
    /* le groupe porte des points sans routeLink : la carte les montre, la première modification en fait la route */
    const g = dgGroupPoints(c);
    if (g.length) c.nav = g.map(p => ({ name: p.name, course: '', distance: '', altitude: routeAltStr(p.alt, dgU.altitude), tos: '', note: '', coord: toMGRS(p.lat, p.lon) || '' }));
  }
  if (info.state === 'linked') c.nav = dgMergeNav(c, info.route);
  else if (info.state !== 'other') c.nav.forEach(l => { delete l.pid; delete l.after; });       /* plus de route : la dernière copie reste en nav propre */
  return info;
}
/* Chaque carte relit sa route et les références ; rend vrai si une carte a changé. Les points (et références) sans pid d'une route que le Route Planner n'a pas encore migrée en reçoivent un (écrit ici, une fois). */
function dgSyncRoutes() {
  let rs = dgRouteSet();
  const need = new Set();
  doc.cards.forEach(c => { const i = dgRouteInfo(c, rs); if (i.state === 'linked' && i.route.points.some(p => rwObj(p) && !rwPidValid(p.pid))) need.add(i.rid); });
  need.forEach(rid => rwUpdateRoute(rid, null));
  if (rs.st && Array.isArray(rs.st.refs) && rs.st.refs.some(p => rwObj(p) && !rwPidValid(p.pid))) rwUpdateRefs(null);
  if (need.size || (rs.st && Array.isArray(rs.st.refs) && rs.st.refs.some(p => rwObj(p) && !rwPidValid(p.pid)))) rs = dgRouteSet();
  DG_RT.moved = false;
  if (dgLabelMigrate(rs)) rs = dgRouteSet();       /* le libellé d'une ligne d'Horaires liée passe au point, une écriture par route ; la route est relue */
  Object.keys(DG_ALTREF).forEach(k => { delete DG_ALTREF[k]; });
  Object.keys(DG_ALTREFR).forEach(k => { delete DG_ALTREFR[k]; });
  if (rs.set) rs.set.routes.forEach(r => r.points.forEach(p => { if (rwObj(p) && rwPidValid(p.pid)) DG_ALTREF[r.rid + ':' + p.pid] = p.altRef === 'MSL' ? 'MSL' : 'AGL'; }));
  if (rs.st && Array.isArray(rs.st.refs)) rs.st.refs.forEach(p => { if (rwObj(p) && rwPidValid(p.pid)) DG_ALTREFR[p.pid] = p.altRef === 'AGL' ? 'AGL' : 'MSL'; });
  let changed = DG_RT.moved === true;
  doc.cards.forEach(c => {
    const before = JSON.stringify([c.nav, c.refs, c.refsOff, c.times]);
    dgSyncCardNav(c, rs);
    dgSyncCardRefs(c, rs.st);
    dgRoleTimes(c, rs);
    dgLabelTimes(c, rs);
    if (JSON.stringify([c.nav, c.refs, c.refsOff, c.times]) !== before) changed = true;
  });
  return changed;
}
/* La datacard stockée garde à jour les seuls champs qui viennent de la route : la dernière copie des lignes de route (nom, coordonnée, altitude par pid), les références du Route Planner et le rid d'une carte liée.
   Elle est relue à l'instant : rien d'autre d'aucune carte n'est touché (heures, notes, lignes propres, réglages), un autre onglet a pu les changer. Les cartes se retrouvent par gsId, les cartes libres par leur rang. */
function dgPatchStored() {
  let raw = null;
  try { raw = localStorage.getItem(KEY_STATE); } catch (e) { return; }
  if (raw === null) return;
  let s;
  try { s = JSON.parse(raw); } catch (e) { return; }
  if (!s || !Array.isArray(s.cards)) return;
  const rs = dgRouteSet();
  const sf = s.cards.filter(x => x && !x.gsId), mf = doc.cards.filter(c => !c.gsId);
  const stored = c => c.gsId ? s.cards.find(x => x && x.gsId === c.gsId) : (sf.length === mf.length ? sf[mf.indexOf(c)] : null);
  doc.cards.forEach(c => {
    const x = stored(c);
    if (!x || !Array.isArray(x.nav)) return;
    const info = dgRouteInfo(c, rs);
    if (info.state === 'linked') {
      const tmp = { nav: x.nav.filter(l => l && typeof l === 'object') };
      x.nav = dgMergeNav(tmp, info.route);
      if (c.rid) x.rid = c.rid;
    }
    if (Array.isArray(x.refs)) { const t2 = { refs: x.refs, refsOff: x.refsOff }; dgSyncCardRefs(t2, rs.st); x.refs = t2.refs; if (t2.refsOff) x.refsOff = t2.refsOff; else delete x.refsOff; }
  });
  const out = JSON.stringify(s);
  if (out === raw) return;
  const inSync = raw === DG_DOC.raw;
  try { localStorage.setItem(KEY_STATE, out); if (inSync) DG_DOC.raw = out; } catch (e) { /* quota */ }
}
/* Un évènement « storage » de route_set_v1, route_state_v1 ou mp_nav_v1 : une seule relecture après un court calme (le bloc écrit le jeu, puis l'état, puis le groupe) ; la saisie en cours est gardée (renderAll(true)) */
function dgRoutesChanged() {
  clearTimeout(DG_RT.timer);
  DG_RT.timer = setTimeout(() => { DG_RT.timer = 0; const ch = dgSyncRoutes(); dgPatchStored(); if (ch) renderAll(true); else renderEditor(true); }, 120);       /* une relecture n'écrit jamais datacard_state_v1 : seul l'onglet qui a modifié écrit */
}
/* Un autre onglet du DG a écrit datacard_state_v1 (ou « Restaurer » l'a rendu) : celui-ci prend le document, la saisie en cours gardée (renderAll(true)) ; il n'écrit rien.
   dgFollowDocNow le fait à l'instant : un évènement d'une autre clé qui fait écrire le document (théâtre, unités, réglages de cap) le relit d'abord, sinon il écrirait l'ancien par-dessus. */
function dgFollowDocNow(force) {
  let raw = null;
  try { raw = localStorage.getItem(KEY_STATE); } catch (e) { return false; }
  if (raw === null || (raw === DG_DOC.raw && force !== true)) return false;
  let nd;
  try { nd = normalizeDoc(JSON.parse(raw)); } catch (e) { return false; }
  clearTimeout(DG_DOC.timer);
  const cur = curCard(), id = cur ? (cur.gsId || '') : '', th = doc.theatre, at = curIdx, maOpen = dgMaOpen(cur), maWas = maOpen ? dgMaContent(cur) : '';
  DG_DOC.raw = raw;
  if (th) nd.theatre = th;
  doc = nd;
  const U = dgReadUnitsKey() || dgU, N = dgReadNavKey() || dgN;       /* les clés d'unités et de cap telles qu'elles sont maintenant : leurs évènements n'ont pas tous été traités */
  doc.cards.forEach(c => { dgMassConv(c, U.mass); c.units = { mass: U.mass, distance: U.distance, altitude: U.altitude }; c.navDisplay.ref = N.ref; c.navDisplay.decl = N.decl; c.navDisplay.vmode = N.mode; });
  const k = id ? doc.cards.findIndex(c => c.gsId === id) : -1;
  curIdx = k >= 0 ? k : Math.min(curIdx, doc.cards.length - 1);
  gsApplyAll(); dgSyncRoutes();
  /* l'assistant METAR ne suit que la même carte : son groupe ; pour une carte libre, le même contenu au même rang. Sinon il se referme (renderEditor) */
  if (maOpen) { const n = curCard(); if (id ? n.gsId === id : !n.gsId && curIdx === at && dgMaContent(n) === maWas) DG_MA.card = n; }
  renderAll(true);
  return true;
}
function dgFollowDoc() {
  clearTimeout(DG_DOC.timer);
  DG_DOC.timer = setTimeout(dgFollowDocNow, 150);
}

/* ============= LES HEURES DE LA ROUTE LIÉE (lot mp-rp-heures-tot) =============
   Une ligne d'Horaires peut suivre un point de la route liée de la carte (c.times[i].pid) : son heure est celle du point, calculée (bloc route_timing_block.py, le même qu'au Route Planner) ; elle se saisit et se verrouille
   comme au Route Planner, et la saisie va au point (route_write_block.py), jamais dans « value ». Quand la route a des heures, la colonne TOS des points de route se calcule de même ; leur saisie `tos` reste gardée. */
const DGT = { c: null, rt: null, plain: false };       /* c, rt : la carte dont on dessine les pages et ses temps (un seul calcul par rendu) ; plain : l'export (PNG, PDF, impression) : jamais de pastille ni de ⚠ */
/* Les temps de la route liée de la carte (ses points valides à pid, le bloc commun, la vitesse par défaut de route_state_v1) ; null sans route liée */
function dgRTcalc(c, rs) {
  rs = rs || dgRouteSet();
  const info = dgRouteInfo(c, rs);
  if (info.state !== 'linked') return null;
  const pts = info.route.points.filter(p => rwObj(p) && rwValidCoord(p.lat, p.lon) && rwPidValid(p.pid));
  return { info: info, pts: pts, idx: new Map(pts.map((p, i) => [p.pid, i])), gs: rwGs(rs.st), margin: rtmMargin(rwObj(rs.st) ? rs.st.speedMargin : null), tm: rtmCompute(pts, rwGs(rs.st), rtmMargin(rwObj(rs.st) ? rs.st.speedMargin : null)) };       /* la marge de route_state_v1 (15 sans elle) : les heures égalent celles du Route Planner */
}
function dgRTget(c) { return DGT.c === c ? DGT.rt : dgRTcalc(c); }
/* Le rang, dans la route liée, du point d'une ligne d'Horaires (pid) ou d'une ligne de nav (pid) ; -1 si la ligne est libre */
function dgPtOf(rt, x) { return rt && typeof x.pid === 'string' && rt.idx.has(x.pid) ? rt.idx.get(x.pid) : -1; }
/* Ce qu'une ligne d'Horaires montre : l'heure calculée de son point quand la route a des heures, sinon sa valeur */
function dgTimeVal(x, rt) { const k = dgPtOf(rt, x); return k >= 0 && rt.tm.has ? (rt.tm.t[k] === null ? '\u2014' : rtmClock(rt.tm.t[k])) : x.value; }       /* null : le point n'est pas atteint (une branche sans vitesse en amont) */
/* Le point k de la route liée n'a pas d'heure (la route en a, le point n'est pas atteint) : l'éditeur montre un champ vide qui dit pourquoi, l'aperçu et l'export gardent « — » */
function dgNoPt(rt, k) { return !!rt && k >= 0 && rt.tm.has && rt.tm.t[k] === null; }
function dgTimeRed(rt, k) { return !!rt && k >= 0 && rt.tm.has && !!rt.tm.red[k] && !DGT.plain; }
function dgTimeAmb(rt, k) { return !!rt && k >= 0 && rt.tm.has && !!rt.tm.amb[k] && !DGT.plain; }       /* orange : à reprendre aux vitesses du Route Planner */
/* La valeur en pastille rouge (C13 bis) avec ⚠, dans l'aperçu seulement */
function dgAmbCell(v) { return '<span class="tm-amb">' + esc(v) + '</span>'; }
function dgRedCell(v) { return '<span class="tm-red">' + esc(v) + '<span class="tm-warn" aria-hidden="true">⚠</span></span>'; }
/* La cellule TOS d'une ligne de nav : l'heure calculée de son point (hh:mm) quand la route a des heures, sinon ce qui a été saisi */
function dgTos(c, r) {
  const rt = dgRTget(c), k = dgPtOf(rt, r);
  if (k < 0 || !rt.tm.has) return dash(r.tos);
  if (rt.tm.t[k] === null) return '\u2014';
  const v = rtmClockMin(rt.tm.t[k]);
  return dgTimeRed(rt, k) ? dgRedCell(v) : dgTimeAmb(rt, k) ? dgAmbCell(v) : esc(v);
}
function dgSpeedText(kmh) { const nm = dgU.distance === 'nm'; return Math.round(nm ? kmh / NAV_NM_KM : kmh) + ' ' + t(nm ? 'u.kt' : 'u.kmh'); }
/* Les messages des tronçons intenables de la route liée (le bloc commun les écrit : le même texte qu'au Route Planner) */
function dgRedMsgs(rt) {
  const out = [];
  if (!rt) return out;
  const o = { t: t, speedText: dgSpeedText, fr: CURRENT_LANG === 'fr', name: k => str(rt.pts[k].name), margin: rt.margin };
  if (rt.tm.has) rt.tm.red.forEach((r, i) => { if (r) out.push(rtmRedMsg(rt.pts, rt.tm, i, o)); });
  rtmGapList(rt.pts, rt.tm, o).forEach(m => out.push(m));       /* puis les branches sans vitesse dont un point n'a pas d'heure : une ligne, ou une seule ligne regroupée à partir de deux */
  return out;
}
/* Les bandeaux orange de la section Navigation, un par tronçon à reprendre : le message du Route Planner (rtmAmbMsg), puis « Appliquer » (les vitesses se posent dans la route, d'ici) */
function dgAmbBanner(rt) {
  if (!rt || !rt.tm.has) return '';
  const o = { t: t, speedText: dgSpeedText, fr: CURRENT_LANG === 'fr', name: k => str(rt.pts[k].name), margin: rt.margin }, out = [];
  rt.tm.amb.forEach((r, i) => { if (r) out.push('<div class="ui-bandeau amb" data-amb="' + i + '"><span class="amb-t">' + rtmRedHtml(rtmAmbMsg(rt.pts, rt.tm, i, o), esc) + '</span> <button type="button" class="ui-btn amb-apply" data-apply="' + i + '">' + esc(t('t.apply')) + '</button></div>'); });
  return out.length ? '<div data-nav-amb role="status">' + out.join('') + '</div>' : '';
}
function dgRedBanner(rt) {
  const m = dgRedMsgs(rt);
  return m.length ? '<div class="ui-bandeau err tm-redmsg" data-nav-red role="status">' + m.map(x => '<div>' + rtmRedHtml(x, esc) + '</div>').join('') + '</div>' : '';
}
/* Les noms des points dont l'heure verrouillée n'est pas tenue, sur les cartes des pages choisies (la confirmation avant l'export) */
function dgRedNames(sel) {
  const out = [], seen = new Set(), rids = new Set();
  sel.forEach(p => {
    const c = doc.cards[p.card];
    if (!c || seen.has(c)) return;
    seen.add(c);
    const rt = dgRTcalc(c);
    if (!rt || !rt.tm.has || rids.has(rt.info.rid)) return;       /* deux cartes sur la même route : ses noms une fois */
    rids.add(rt.info.rid);
    rt.tm.red.forEach((r, i) => { if (r) { const n = str(rt.pts[i].name).trim(), nm = n !== '' ? n : String(i); if (out.indexOf(nm) < 0) out.push(nm); } });       /* puis un nom une fois */
  });
  return out;
}
/* Un cadenas, dessiné (sans texte) */
function dgLockSvg(closed) {
  return '<svg class="tm-ico" viewBox="0 0 16 16" aria-hidden="true" focusable="false"><rect x="3" y="7" width="10" height="7" rx="1" fill="currentColor"/>' +
    '<path d="' + (closed ? 'M5 7V5a3 3 0 0 1 6 0v2' : 'M5 7V5a3 3 0 0 1 5.8-1') + '" fill="none" stroke="currentColor" stroke-width="1.7"/></svg>';
}
/* Le champ de la Mise en route quand elle ne précède pas le Décollage : le gabarit d'une heure rouge (⚠), l'infobulle dit pourquoi */
function dgSuInput(path, value, late) {
  if (!late) return fInputBare(path, value);
  return '<div class="ed-field tm-redw"><input type="text" data-path="' + path + '" value="' + esc(value) + '"' + phAttr(path) + ' class="tm-redin" aria-invalid="true" title="' + esc(t('t.su.late')) + '"><span class="tm-warn" aria-hidden="true">⚠</span></div>';
}
/* La saisie de la Mise en route (ou d'une heure du Décollage) change : le champ de la Mise en route prend ou perd le rouge sans redessiner l'éditeur */
function dgSuSync(c) {
  const k = c.times.findIndex(x => x.role === 'su');
  if (k < 0) return;
  const el = document.querySelector('#editor [data-path="times.' + k + '.value"]');
  if (!el) return;
  const late = dgSuLate(c, dgRTcalc(c)), w = el.closest('.ed-field');
  el.classList.toggle('tm-redin', late);
  if (late) { el.setAttribute('aria-invalid', 'true'); el.title = t('t.su.late'); } else { el.removeAttribute('aria-invalid'); el.removeAttribute('title'); }
  if (w) {
    w.classList.toggle('tm-redw', late);
    const warn = w.querySelector('.tm-warn');
    if (late && !warn) { const sp = document.createElement('span'); sp.className = 'tm-warn'; sp.setAttribute('aria-hidden', 'true'); sp.textContent = '⚠'; w.appendChild(sp); }
    else if (!late && warn) warn.remove();
  }
}
/* Ce que le champ Heure d'un point de la route liée montre : l'heure du point à la seconde quand la route a des heures ('' quand le point n'est pas atteint), sinon la valeur propre de la ligne */
function dgTosShown(rt, k, x) { return rt.tm.has ? (rt.tm.t[k] === null ? '' : rtmClock(rt.tm.t[k])) : str(x.tos); }
/* La ligne d'heure sous un point de la route (le gabarit du bloc commun, point_entry_block.py) : Heure, cadenas (grisé sans heure), puis le rôle (Décollage sur le premier point, RTB sur le dernier) ou le libellé horaire ;
   un point que la route ne calcule pas (route d'un autre théâtre, coordonnées illisibles) garde sa valeur propre, sans cadenas actif ni libellé */
function dgPtTimeHtml(x, i, rt) {
  const k = dgPtOf(rt, x), calc = k >= 0, no = calc && dgNoPt(rt, k), lk = calc && rt.tm.has && rt.tm.lock[k] === true, off = !calc || !rt.tm.has || no;
  const cls = (calc && rtmValid(rt.pts[k].t) ? ' typed' : '') + (dgTimeRed(rt, k) ? ' red' : dgTimeAmb(rt, k) ? ' amb' : '');
  const lbl = esc(t(lk ? 't.unlock' : 't.lock')), role = calc ? (k === 0 ? 'to' : k === rt.pts.length - 1 ? 'rtb' : '') : '';
  return peTimeHtml({ word: t('tm.h'),
    time: { value: calc ? dgTosShown(rt, k, x) : str(x.tos), cls: cls, ph: no ? t('t.nopt') : t('t.ph'), title: no ? t('t.nopt.tip') : '', label: t('t.of', { p: hasText(x.name) ? x.name.trim() : 'WP' + (i + 1) }), attr: 'data-path="nav.' + i + '.tos"' },
    lockHtml: '<button type="button" class="tm-lock" data-tnl="' + i + '"' + (off ? ' disabled' : '') + ' aria-pressed="' + (lk ? 'true' : 'false') + '" aria-label="' + lbl + '" title="' + lbl + '">' + dgLockSvg(lk) + '</button>',
    lblWord: t('tm.lblw'),
    role: role !== '' ? { text: t('tl.' + role), title: t('tip.tl.' + role) } : null,
    label: { value: calc && rtmTlValid(rt.pts[k].tl) ? rt.pts[k].tl.trim() : '', ph: t('tl.none'), title: t('tip.tl'), label: t('tm.lbl'), attr: 'data-ntl="' + i + '"', max: RTM_TL_MAX, ro: !calc } });
}
/* ----- La vitesse d'un point et sa rangée : celles du Route Planner (point_entry_block.py) ----- */
const DG_GS_MAX = 2000;       /* saisie d'une vitesse : entier de 1 à 2 000, dans l'unité affichée (comme au Route Planner) */
const DG_GS_CLS = ['gs-dflt', 'gs-own', 'gs-auto', 'gs-err'];
function dgSpeedDisp(kmh) { return Math.round(dgU.distance === 'nm' ? kmh / NAV_NM_KM : kmh); }
/* Une saisie (unité affichée) → km/h ; null si elle est hors règle */
function dgSpeedRead(s) {
  const v = readNum(s), n = v == null ? 0 : Math.round(v);
  if (n < 1 || n > DG_GS_MAX) return null;
  return dgU.distance === 'nm' ? Math.round(n * NAV_NM_KM * 1e4) / 1e4 : n;
}
/* Le message d'une branche en erreur (l'infobulle de son champ) */
function dgGsErrTip(rt, k) {
  const o = { t: t, speedText: dgSpeedText, fr: CURRENT_LANG === 'fr', name: j => str(rt.pts[j].name), margin: rt.margin }, lg = rt.tm.legs[k];
  if (rt.tm.err[k]) return rtmGapMsg(rt.pts, rt.tm, k, o).text;
  return lg && lg.v0 !== undefined && rt.tm.red[lg.v0] ? rtmRedMsg(rt.pts, rt.tm, lg.v0, o).text : '';
}
/* Ce que le champ VIT. de la branche qui arrive au point k (rang dans la route, 1 au moins) montre */
function dgGsInfo(rt, k) {
  const tip = rt.gs > 0 ? t('tip.gs.default', { v: dgSpeedDisp(rt.gs), u: t(dgU.distance === 'nm' ? 'u.kt' : 'u.kmh') }) : t('tip.gs.none');
  return peGsInfo(rt.pts[k], rt.tm.legs[k], { gsDef: rt.gs, disp: dgSpeedDisp, defTip: tip, autoTip: t('tip.gs.auto'), errTip: () => dgGsErrTip(rt, k) });
}
/* L'état du cadenas de vitesse : { lock, none (rien à verrouiller), label } */
function dgGsLock(rt, k) {
  const p = rt.pts[k], lock = p.gsLock === true, none = peGsLockNone(p, rt.gs);
  return { lock: lock, none: none, label: t(none ? 'tip.gs.none' : lock ? 'v.unlock' : 'v.lock') };
}
/* La vitesse par défaut (route_state_v1), telle que son champ la montre ('' : aucune) */
function dgGsDefText() { const v = rwGs(dgRouteSet().st); return v > 0 ? String(dgSpeedDisp(v)) : ''; }
function dgGsDefHtml() {
  return '<div class="ed-field gs-def-row"><label for="dg-gs-def">' + esc(t('f.gs.def')) + '</label><input id="dg-gs-def" type="text" data-gsdef="1" inputmode="numeric" autocomplete="off" spellcheck="false" value="' + esc(dgGsDefText()) + '">' +
    '<span class="gs-def-u">' + esc(t(dgU.distance === 'nm' ? 'u.kt' : 'u.kmh')) + '</span>' +
    '<span class="gs-mg"><label for="dg-mg-def">' + esc(t('nav.margin')) + '</label><input id="dg-mg-def" type="text" data-mgdef="1" inputmode="numeric" autocomplete="off" spellcheck="false" value="' + dgMgNow() + '"></span></div>';
}
/* Les points de la Navigation, un bloc par ligne de la carte : l'en-tête des colonnes, la rangée, la ligne Position, la ligne d'heure. Une ligne qui n'est pas un point de la route calculée (ligne propre,
   route d'un autre théâtre) a la même rangée, RÉF. grisé. Sur une ligne propre, VIT. est un texte libre de la ligne (speed), comme l'altitude, sans cadenas ; un point d'une route qu'on ne calcule pas garde VIT. grisé
   (sa vitesse est celle de sa route) ; une route d'un autre théâtre fige les champs */
function dgNavListHtml(c, rtT) {
  const legs = navLegs(c), frozen = dgRouteInfo(c).state === 'other', spd = t(dgU.distance === 'nm' ? 'th.spd.kt' : 'th.spd.kmh');
  const head = peHeadHtml({ no: t('th.no'), name: t('th.name'), alt: t('th.alt', { u: t('u.' + dgU.altitude) }), spd: spd, ref: t('th.ref') });
  return listHtml('nav', c.nav, (x, i) => {
    const g = legs[i], rt = !!x.pid, k = dgPtOf(rtT, x);
    const first = rt && !legs.slice(0, i).some(q => q.pt);       /* la première ligne positionnée : rien d'où partir */
    const path = f => 'data-path="nav.' + i + '.' + f + '"', ro = frozen ? ' readonly' : '';
    let field = null;
    if (k >= 1) {       /* jamais au point 0 : aucune branche n'y arrive */
      const v = dgGsInfo(rtT, k), lk = dgGsLock(rtT, k);
      field = { cls: v.cls, value: v.value, ph: v.ph, title: v.title, attr: path('gs'), lockHtml: peGsLockHtml({ lock: lk.lock, none: lk.none, label: lk.label, svg: dgLockSvg(lk.lock) }) };
    }
    else if (!rt) field = { free: true, value: x.speed || '', attr: path('speed') + ro };
    const al = rt && !frozen ? (DG_ALTREF[dgAltKey(c, x.pid)] || 'AGL') : '';
    const row = peRowHtml({ i: i, sel: false, num: {},
      name: { value: x.name, attr: path('name') + phAttr('nav.' + i + '.name') + ' aria-label="' + esc(t('f.nav.name')) + '"' + (rt ? ro : '') },
      alt: { value: x.altitude, attr: path('altitude') + ' aria-label="' + esc(t('f.nav.altitude')) + '"' + ro },
      gs: { label: spd, none: t('spd.none'), field: field },
      ref: al ? { value: al, agl: t('ref.AGL'), msl: t('ref.MSL'), attr: 'data-nref="' + i + '" aria-label="' + esc(t('f.nav.altref')) + '"' }
        : { label: t('f.nav.altref'), none: '\u2014' },
      del: { attr: 'data-act="remove" data-list="nav" data-i="' + i + '"', label: t('li.del'), off: frozen } });
    const pos = pePosHtml({ first: first, ro: frozen, capWord: t('pos.cap'), distWord: t('pos.dist'), attr: f => path(f === 'coord' ? 'coord' : f === 'cap' ? 'course' : 'distance'),
      coord: { value: x.coord, title: t('nav.coord.help'), label: t('f.nav.coord'), ph: t('ph.nav.*.coord') },
      cap: { value: g.calc ? g.calc.cap : x.course, label: t('f.nav.course') }, dist: { value: g.calc ? g.calc.distE : x.distance, label: t('f.nav.distance') } });
    let state = '';
    if (!rt) { const st = coordState(x.coord, g.pt, g); state = '<div class="ed-coord ' + st.cls + '" data-coord-state>' + esc(st.text) + '</div>'; }
    return head + row + pos + state + dgPtTimeHtml(x, i, rtT);
  }, 'add.point', frozen, 'pt-blk');
}
/* Sans refaire l'éditeur (le curseur et le prochain clic restent en place) : les vitesses, les cadenas, les heures et les bandeaux suivent la route ; wrote : le champ de vitesse qu'on quitte, qui prend la valeur gardée */
function dgSyncLock(btn, was, on, label, off) {
  if (btn.getAttribute('aria-label') !== label) { btn.setAttribute('aria-label', label); btn.title = label; }
  btn.disabled = off;
  if (was !== on) btn.innerHTML = dgLockSvg(on);       /* le dessin n'est refait que s'il change : un clic en cours sur le cadenas n'est pas perdu */
}
function dgSyncPoint(li, rt, i, x, act, wrote) {
  const k = dgPtOf(rt, x);
  if (k < 0) return;
  const gs = li.querySelector('[data-path="nav.' + i + '.gs"]');
  if (gs && k >= 1) {
    const v = dgGsInfo(rt, k), lk = dgGsLock(rt, k), lb = li.querySelector('.gs-lock');
    DG_GS_CLS.forEach(n => gs.classList.toggle(n, v.cls === ' ' + n));
    if ((gs !== act || gs === wrote) && gs.value !== v.value) gs.value = v.value;
    gs.placeholder = v.ph;
    gs.title = v.title;
    if (lb) { const was = lb.classList.contains('on'); lb.classList.toggle('on', lk.lock); dgSyncLock(lb, was, lk.lock, lk.label, lk.none); }
  }
  const tos = li.querySelector('[data-path="nav.' + i + '.tos"]');
  if (tos) {
    const no = dgNoPt(rt, k), on = rt.tm.has && rt.tm.lock[k] === true, v = dgTosShown(rt, k, x), lb = li.querySelector('[data-tnl]');
    tos.classList.toggle('typed', rtmValid(rt.pts[k].t));
    tos.classList.toggle('red', dgTimeRed(rt, k));
    tos.classList.toggle('amb', !dgTimeRed(rt, k) && dgTimeAmb(rt, k));
    if (tos !== act && tos.value !== v) tos.value = v;
    tos.placeholder = no ? t('t.nopt') : t('t.ph');
    tos.title = no ? t('t.nopt.tip') : '';
    if (lb) { const was = lb.getAttribute('aria-pressed') === 'true'; lb.setAttribute('aria-pressed', on ? 'true' : 'false'); dgSyncLock(lb, was, on, t(on ? 't.unlock' : 't.lock'), !rt.tm.has || no); }
  }
}
function dgSyncBanners(rt) {
  const head = document.querySelector('#editor details[data-section="nav"] .gs-def-row');       /* les bandeaux suivent la vitesse par défaut */
  if (!head) return;
  const box = document.createElement('div');
  box.innerHTML = dgRedBanner(rt) + dgAmbBanner(rt);
  const old = head.parentNode.querySelectorAll(':scope > [data-nav-red], :scope > [data-nav-amb]');
  if (Array.prototype.map.call(old, e => e.outerHTML).join('') === box.innerHTML) return;
  old.forEach(e => e.remove());
  head.after.apply(head, Array.from(box.children));
}
/* La saisie d'une vitesse, avec les règles du Route Planner : elle s'écrit à la frappe ; vide, la vitesse par défaut revient (et plus de verrou) ; une saisie hors règle n'écrit rien, le champ reprend la valeur en quittant */
function dgNavSpeed(c, i, el, done) {
  if (done) { syncNavEditor(false, el); return; }
  const x = c.nav[i], raw = el.value.trim(), v = raw === '' ? null : dgSpeedRead(raw);
  if (!x || !x.pid || (raw !== '' && v == null)) return;
  if (dgWritePoint(c, x.pid, p => { if (v == null) { delete p.gs; delete p.gsLock; delete p.gsAuto; } else { p.gs = v; delete p.gsAuto; } })) dgAfterRouteWrite(false);       /* une vitesse verrouillée se saisit encore ; une vitesse déduite devient une saisie */
}
/* La vitesse par défaut : la même qu'au Route Planner, mêmes règles (vide : aucune) */
function dgGsDef(el, done) {
  if (done) { el.value = dgGsDefText(); return; }
  const v = el.value.trim() === '' ? 0 : dgSpeedRead(el.value);
  if (v == null) return;
  const r = rwSetSpeedSetting('groundSpeed', v);
  if (!r.ok) { dgRouteFail(r.why); return; }
  dgAfterRouteWrite(false);
}
/* La marge des vitesses (± %), la même qu'au Route Planner (route_state_v1.speedMargin), avec ses règles : un entier de 1 à 50. À la frappe, elle s'écrit quand la saisie est dans les bornes et n'est pas le début d'une
   saisie plus longue (un chiffre de 1 à 5 peut devenir 10 à 50) ; en quittant le champ, une saisie hors bornes (ou vide) rend la valeur qu'il avait à l'entrée, une saisie valide s'écrit. */
function dgMgNow() { const st = dgRouteSet().st; return rtmMargin(rwObj(st) ? st.speedMargin : null); }
function dgMgRead(s) { const m = /^\s*(\d{1,2})\s*$/.exec(s), v = m ? parseInt(m[1], 10) : 0; return v >= 1 && v <= 50 ? v : 0; }
function dgMgDef(el, done) {
  let v = dgMgRead(el.value);
  if (!done) { if (!v || (v < 10 && !/^\s*0/.test(el.value) && v <= 5)) return; }
  else if (!v) { const before = parseInt(el.dataset.before, 10); v = before >= 1 && before <= 50 ? before : dgMgNow(); }
  if (v !== dgMgNow()) {
    const r = rwSetSpeedSetting('speedMargin', v);
    if (!r.ok) { dgRouteFail(r.why); return; }
    dgAfterRouteWrite(false);
  }
  if (done) el.value = String(dgMgNow());
}
/* Le cadenas d'une vitesse : verrouiller (sans vitesse propre, la vitesse par défaut s'écrit d'abord) ou libérer */
function dgGsLockClick(c, i) {
  const x = c.nav[i], info = dgRouteInfo(c);
  if (!x || !x.pid || info.state !== 'linked') return;
  const gs = rwGs(rwReadState());
  const r = rwUpdateRoute(info.rid, route => {
    const pts = route.points.filter(q => rwObj(q) && rwValidCoord(q.lat, q.lon)), k = pts.findIndex(q => q.pid === x.pid);
    if (k < 1) return false;
    if (pts[k].gsLock === true) rtmUnlockGs(pts, k); else if (!rtmLockGs(pts, k, gs)) return false;
  });
  if (!r.ok) { if (r.why !== 'abort' && r.why !== 'gone') dgRouteFail(r.why); return; }
  dgAfterRouteWrite(false);
}
/* La Mise en route, seule, en tête de la Navigation : le mot et son champ (rouge quand elle ne précède pas le Décollage) ; rien sans ligne « su » */
function dgSuHtml(c, rt) {
  const k = c.times.findIndex(x => x.role === 'su');
  return k < 0 ? '' : '<div class="nav-su"><span class="nav-su-k">' + esc(t('times.d1')) + '</span>' + dgSuInput('times.' + k + '.value', c.times[k].value, dgSuLate(c, rt)) + '</div>';
}
/* Les rangs (dans c.times) des horaires « autres » : ni la Mise en route ni liés à un point de la route */
function dgOtherTimes(c, rt) { const out = []; c.times.forEach((x, i) => { if (x.role !== 'su' && dgPtOf(rt, x) < 0) out.push(i); }); return out; }
/* « Autres horaires », au pied de la Navigation : le titre, les horaires sans point (libellé, heure, ↑ ↓ ×), puis « + Ajouter un horaire » */
function dgOtherHtml(c, rt) {
  const oth = dgOtherTimes(c, rt), spec = listSpec('times');
  const rows = oth.map((i, n) => {
    const x = c.times[i], btn = (act, glyph, key, dis) => '<button type="button" class="ed-btn-icon' + (act === 'remove' ? '' : ' neutral') + '" data-act="' + act + '" data-list="times" data-i="' + i + '"' + (dis ? ' disabled' : '') + ' title="' + esc(t(key)) + '" aria-label="' + esc(t(key)) + '">' + glyph + '</button>';
    return '<div class="li" data-list="times" data-i="' + i + '"><div class="li-main"><div class="li-grid g2 tm-top">' + fInputBare('times.' + i + '.label', x.label) + fInputBare('times.' + i + '.value', x.value) + '</div></div><div class="li-ctl">' +
      btn('up', '↑', 'li.up', n === 0) + btn('down', '↓', 'li.down', n === oth.length - 1) + btn('remove', '×', 'li.del', false) + '</div></div>';
  }).join('');
  return '<div class="nav-oth-h">' + esc(t('times.other')) + '</div><div class="ed-list">' + rows + '</div>' +
    '<button type="button" class="ed-btn-add" data-act="add" data-list="times"' + (c.times.length >= spec.max ? ' disabled' : '') + '>' + esc(t('add.time')) + '</button>';
}
/* ↑ ↓ × d'un horaire « autre » : ↑ ↓ échangent avec l'horaire autre précédent ou suivant (jamais avec une ligne liée à un point) ; vrai si le geste est le sien */
function dgTimesAct(c, act, i) {
  if (act === 'add') return false;
  const oth = dgOtherTimes(c, dgRTcalc(c)), n = oth.indexOf(i);
  if (n < 0) return true;
  if (act === 'remove') c.times.splice(i, 1);
  else if (act === 'up' || act === 'down') {
    const j = oth[n + (act === 'up' ? -1 : 1)];
    if (j === undefined) return true;
    const tmp = c.times[i]; c.times[i] = c.times[j]; c.times[j] = tmp;
  } else return true;
  renderEditor(); touch();
  return true;
}
/* Le libellé horaire d'un point de la route (sortie du champ) : inchangé ou illisible, le champ reprend celui du point ; vide, il est retiré ; sinon il se pose (un libellé pris ailleurs quitte l'autre point, rtmSetTl), dans la route */
function dgPtLabel(c, i, el) {
  const x = c.nav[i], rt = dgRTcalc(c), k = dgPtOf(rt, x || {});
  if (k < 0) { el.value = ''; return; }
  const cur = rtmTlValid(rt.pts[k].tl) ? rt.pts[k].tl.trim() : '', v = el.value.trim(), info = dgRouteInfo(c);
  if (v === cur || (v !== '' && !rtmTlValid(v))) { el.value = cur; return; }
  const pid = x.pid, key = v === '' ? '' : rtmTlTagKey(v), curKey = cur === '' ? '' : rtmTlTagKey(cur), shown = dgPtShown(rt, k);
  const from = key === '' ? -1 : rt.pts.findIndex(q => q.pid !== pid && rtmTlValid(q.tl) && rtmTlTagKey(q.tl) === key);       /* le point qui perd ce libellé (le transfert de rtmSetTl) */
  const r = rwUpdateRoute(info.rid, route => { const q = route.points.findIndex(p => rwObj(p) && p.pid === pid); if (q < 0 || !rtmSetTl(route.points, q, v)) return false; });
  if (!r.ok) { if (r.why === 'abort') el.value = cur; else if (r.why !== 'gone') dgRouteFail(r.why); return; }
  /* un horaire suit son libellé : la carte est écrite avec la route (même geste, avant la synchro) */
  const here = c.times.filter(t => t.role === undefined && t.pid === pid);
  if (v === '') here.forEach(t => dgDetachTime(t, shown));
  else {
    let moved = null;
    if (from >= 0) { moved = c.times.find(t => t.role === undefined && t.pid === rt.pts[from].pid && rtmTlTagKey(t.label) === key) || null; if (moved) moved.pid = pid; }
    here.filter(t => t !== moved && curKey !== '' && rtmTlTagKey(t.label) === curKey).forEach(t => { if (moved) dgDetachTime(t, shown); else t.label = rtmTlTag(v); });
  }
  dgAfterRouteWrite(true);
}
/* L'heure affichée d'un point de la route (rtmClock), vide si la route n'a pas d'heure ou si le point n'est pas atteint */
function dgPtShown(rt, k) { return rt && k >= 0 && rt.tm.has && rt.tm.t[k] !== null && rt.tm.t[k] !== undefined ? rtmClock(rt.tm.t[k]) : ''; }
/* Une ligne d'horaire qui quitte son point : elle garde son libellé, prend l'heure affichée du point et passe sous « Autres horaires » */
function dgDetachTime(t, shown) { delete t.pid; t.value = shown; }
/* « Appliquer » d'un bandeau orange : les vitesses recommandées du tronçon qui arrive au point b, écrites (entier de l'unité affichée) dans les branches libres de la route */
function dgApplyAmb(c, b) {
  const info = dgRouteInfo(c);
  if (info.state !== 'linked') return;
  const gs = rwGs(rwReadState()), mg = rtmMargin((rwReadState() || {}).speedMargin), nm = dgU.distance === 'nm';
  const round = kmh => { const n = Math.min(2000, Math.max(1, Math.round(nm ? kmh / NAV_NM_KM : kmh))); return nm ? Math.round(n * NAV_NM_KM * 1e4) / 1e4 : n; };
  const r = rwUpdateRoute(info.rid, route => {
    const pts = route.points.filter(q => rwObj(q) && rwValidCoord(q.lat, q.lon));
    if (!rtmApply(pts, rtmCompute(pts, gs, mg), b, round)) return false;
  });
  if (!r.ok) { if (r.why !== 'abort' && r.why !== 'gone') dgRouteFail(r.why); return; }
  dgAfterRouteWrite(true);
  const left = [...document.querySelectorAll('#editor [data-apply]')].filter(x => x.offsetParent !== null);       /* le focus va à « Appliquer » du bandeau suivant, sinon au champ de la marge, comme au Route Planner */
  const nxt = left.find(x => parseInt(x.dataset.apply, 10) > b) || left[0] || document.querySelector('#editor [data-mgdef]');
  if (nxt) nxt.focus();
}
/* Au Décollage (rôle « to ») le premier point de la route liée, à RTB (rôle « rtb ») le dernier, toujours, avec ou sans heure dans la route ; sans route liée (ou sans point), elles restent libres (leur valeur) */
function dgRoleTimes(c, rs) {
  const rt = dgRTcalc(c, rs);
  if (!rt || !rt.pts.length) return;
  c.times.forEach(x => {
    if (x.role === 'to') x.pid = rt.pts[0].pid;
    else if (x.role === 'rtb') x.pid = rt.pts[rt.pts.length - 1].pid;
  });
}
/* ----- Les libellés d'heure (le tl d'un point de la route) et les lignes d'Horaires ----- */
/* La migration : une ligne d'Horaires sans rôle, reliée par pid à un point sans libellé, dont le libellé est valide et qu'aucun autre point de la route ne porte, donne son libellé au point (une écriture par route). Vrai si une route a été écrite. */
function dgLabelMigrate(rs) {
  const jobs = new Map();
  let moved = false;
  doc.cards.forEach(c => {
    const rt = dgRTcalc(c, rs);
    if (!rt) return;
    let job = jobs.get(rt.info.rid);
    if (!job) { job = { keys: new Set(rt.pts.filter(p => rtmTlValid(p.tl)).map(p => rtmTlTagKey(p.tl))), pids: new Set(), w: [] }; jobs.set(rt.info.rid, job); }
    const labelled = rt.pts.some(p => rtmTlValid(p.tl));
    c.times.forEach(x => {
      const k = x.role === undefined ? dgPtOf(rt, x) : -1;
      if (k >= 0 && labelled) {       /* une route qui porte des libellés : un horaire suit son libellé (il passe au point qui le porte, sinon il se détache) */
        const xk = rtmTlValid(x.label) ? rtmTlTagKey(x.label) : '';
        if (xk !== '' && rtmTlValid(rt.pts[k].tl) && rtmTlTagKey(rt.pts[k].tl) === xk) return;
        const m = xk === '' ? null : rt.pts.find(q => rtmTlValid(q.tl) && rtmTlTagKey(q.tl) === xk);
        if (m) x.pid = m.pid; else dgDetachTime(x, dgPtShown(rt, k));
        moved = true;
        return;
      }
      if (k < 0 || !rtmTlValid(x.label) || rtmTlValid(rt.pts[k].tl) || job.pids.has(x.pid)) return;
      const lab = rtmTlFromTag(x.label), kk = rtmTlTagKey(lab);       /* la ligne « TOT » donne le libellé TGT */
      if (job.keys.has(kk)) return;
      job.pids.add(x.pid); job.keys.add(kk); job.w.push({ pid: x.pid, label: lab });
    });
  });
  let wrote = false;
  jobs.forEach((job, rid) => {
    if (!job.w.length) return;
    const r = rwUpdateRoute(rid, route => {
      let any = false;
      job.w.forEach(w => { const k = route.points.findIndex(q => rwObj(q) && q.pid === w.pid); if (k >= 0 && !rtmTlValid(route.points[k].tl) && rtmSetTl(route.points, k, w.label)) any = true; });
      return any ? undefined : false;
    });
    if (r.ok) wrote = true;
  });
  if (moved) DG_RT.moved = true;       /* des lignes de cartes ont changé de point : dgSyncRoutes le sait */
  return wrote;
}
/* Une carte liée à une route qui a des points : une ligne d'Horaires sans rôle (et sans point de cette route) dont le libellé est celui d'un point de la route se relie à ce point ; un point libellé qu'aucune ligne ne suit
   reçoit une ligne neuve, placée avant la ligne RTB si elle existe, sinon à la fin (dans la limite des lignes d'une carte) */
function dgLabelTimes(c, rs) {
  const rt = dgRTcalc(c, rs);
  if (!rt || !rt.pts.length) return;
  c.times.forEach(x => {
    if (x.role !== undefined || dgPtOf(rt, x) >= 0 || !rtmTlValid(x.label)) return;
    const key = rtmTlKey(x.label), p = rt.pts.find(q => rtmTlValid(q.tl) && rtmTlTagKey(q.tl) === key);       /* la ligne « TOT » suit le point TGT */
    if (p) x.pid = p.pid;
  });
  rt.pts.forEach(p => {
    if (!rtmTlValid(p.tl) || c.times.some(x => x.pid === p.pid) || c.times.length >= LIMITS.times) return;
    const line = { label: rtmTlTag(p.tl), value: '', pid: p.pid }, at = c.times.findIndex(x => x.role === 'rtb');
    if (at >= 0) c.times.splice(at, 0, line); else c.times.push(line);
  });
}
/* Une ligne « su » (la Mise en route : un T0, sans point), ou « to » ou « rtb » d'une carte dont la route liée a des points : sa liste « Point » est grisée, sur « — aucun — » pour la Mise en route, sur son point pour les deux autres */
function dgRoleLocked(rt, x) { return x.role === 'su' || (!!rt && rt.pts.length > 0 && (x.role === 'to' || x.role === 'rtb')); }
/* La Mise en route est juste quand elle précède le Décollage de plus de 0 s et d'au plus 12 h, modulo 24 h ; faux (rouge) sinon, et seulement quand les deux heures sont lisibles */
function dgSuLate(c, rt) {
  const su = c.times.find(x => x.role === 'su'), to = c.times.find(x => x.role === 'to');
  if (!su || !to) return false;
  const a = rtmParse(su.value), b = rtmParse(dgTimeVal(to, rt));
  if (a === null || b === null) return false;
  const d = (((b - a) % RTM_DAY) + RTM_DAY) % RTM_DAY;
  return d === 0 || d > RTM_DAY / 2;
}
/* Une heure saisie (le champ Heure d'un point de la route) : elle va au point, par le bloc d'écriture et les règles du bloc commun ; illisible ou inchangée, le champ reprend l'heure affichée */
function dgPointTime(c, pid, el, shown, edited) {
  const raw = el.value;
  if (raw === shown && !edited) return;       /* une saisie éditée s'écrit toujours (R3), même égale à l'heure affichée */
  let sec = null;
  if (raw.trim() !== '') { sec = rtmParse(raw); if (sec === null) { el.value = shown; return; } }
  const info = dgRouteInfo(c);
  if (info.state !== 'linked') { el.value = shown; return; }
  const r = rwUpdateRoute(info.rid, route => {
    const k = route.points.findIndex(q => rwObj(q) && q.pid === pid);
    if (k < 0) return false;
    if (sec === null && !rtmValid(route.points[k].t)) return false;       /* rien à vider */
    rtmType(route.points, k, sec);
  });
  if (!r.ok) { if (r.why === 'abort') el.value = shown; else if (r.why !== 'gone') dgRouteFail(r.why); return; }
  dgAfterRouteWrite(true);
}
/* Le cadenas d'un point de la route (ligne d'heure de la Navigation) : verrouille l'heure affichée du point, ou la libère */
function dgLockClick(btn) {
  const c = curCard(), i = parseInt(btn.dataset.tnl, 10), x = c.nav[i], pid = x ? x.pid : '';
  const info = dgRouteInfo(c);
  if (!pid || info.state !== 'linked') return;
  const gs = rwGs(rwReadState()), mg = rtmMargin((rwReadState() || {}).speedMargin);
  const r = rwUpdateRoute(info.rid, route => {
    const pts = route.points.filter(q => rwObj(q) && rwValidCoord(q.lat, q.lon)), k = pts.findIndex(q => q.pid === pid);
    if (k < 0) return false;
    if (pts[k].tLock === true) { rtmUnlock(pts, k); return; }
    if (!rtmLock(pts, k, rtmCompute(pts, gs, mg))) return false;
  });
  if (!r.ok) { if (r.why !== 'abort' && r.why !== 'gone') dgRouteFail(r.why); return; }
  dgAfterRouteWrite(true);
}
/* La confirmation avant l'export : une heure verrouillée qui n'est pas tenue ; faux si on renonce */
async function dgExportRedOk(o) {
  const names = dgRedNames(dgExportSel(o.page));
  return !names.length || await askConfirm({ title: t('exp.red.q', { p: names.join(', ') }), verb: t('exp.red.go') });
}

/* ----- Ce que le DG écrit dans la route ----- */
function dgRouteFail(why) {
  if (why === 'max') showToast(t('toast.rwMax'), { type: 'err', ms: 6000 });
  else if (why === 'pts') showToast(t('toast.rwPts'), { type: 'err', ms: 6000 });
  else if (why === 'refs') showToast(t('toast.rwRefs'), { type: 'err', ms: 6000 });
  else if (why === 'full') showToast(t('toast.rwFull'), { type: 'err', ms: 6000 });
}
/* Après une écriture : la fiche des groupes (la copie de route du groupe a pu changer), les cartes, l'enregistrement */
/* Un point qui arrive au rang 0 n'a pas de branche qui l'atteint : ni vitesse ni verrou de vitesse, comme au Route Planner */
function dgNoGs0(route) { const p0 = route.points[0]; if (rwObj(p0)) { delete p0.gs; delete p0.gsLock; delete p0.gsAuto; } }
function dgAfterRouteWrite(full) {
  gsApplyAll();
  dgSyncRoutes();
  persistState();
  if (!DGG.pend) DGG.shown = DGG.stable;
  if (full) { renderEditor(true); renderPack(); }
  else syncNavEditor(true);
  renderPreview();
}
function dgPointFromLine(l, pt, k, prev) {
  const p = { name: hasText(l.name) ? l.name.trim() : 'WP' + k, lat: dgRound7(pt.lat), lon: dgRound7(pt.lon), alt: hasText(l.altitude) ? dgAltMeters(l.altitude) : (prev ? prev.alt : 0), altRef: prev && prev.altRef === 'MSL' ? 'MSL' : 'AGL' };
  const v = k > 0 ? dgSpeedRead(l.speed) : null;       /* la vitesse de la ligne passe au point (jamais au premier : aucune branche n'y arrive) ; illisible : laissée ; égale à la vitesse par défaut affichée : non écrite, le point la suit */
  if (v != null && String(dgSpeedDisp(v)) !== dgGsDefText()) p.gs = v;
  return p;
}
/* Une carte sans route : la première position saisie crée la route (nom du groupe, de l'indicatif ou de la carte) ; ses points sont les lignes positionnées de la carte, dans l'ordre. Rend vrai si la route est née. */
function dgCreateFromLines(c) {
  const legs = navLegs(c), pts = [], idx = [];
  const gp = c.gsId ? dgGroupPoints(c) : [];       /* les points du groupe : leur référence AGL ou MSL passe à la route */
  c.nav.forEach((l, i) => { if (legs[i].pt && pts.length < RW_MAX_POINTS) { const p = dgPointFromLine(l, legs[i].pt, pts.length, null), g = gp[pts.length]; if (g && g.altRef === 'MSL') p.altRef = 'MSL'; pts.push(p); idx.push(i); } });
  if (!pts.length) return false;
  [0, pts.length - 1].forEach(k => { if (!hasText(c.nav[idx[k]].name)) afNameEnd(dgCommonTheatre(), pts, k, null); });       /* la route naît : ses extrémités sans nom prennent celui de leur aérodrome */
  const gf = c.gsId ? dgFlightOf(c) : null;
  /* la carte a autant de points que la copie du groupe : ses heures, verrous, libellés et états de vitesse passent à la route au même rang ; une vitesse verrouillée ou déduite vient avec la sienne, si la ligne n'en saisit pas */
  const times = gp.length === pts.length && gf && gsIsObj(gf.route) && pts.length === Object.keys(gf.route.points).length ? gsTimesClean(gf.route.times, gf.route.points) : null;
  if (times) pts.forEach((p, k) => {
    const e = times[gp[k].key];
    if (e && (e.speed === 'locked' || e.speed === 'auto') && p.gs === undefined && gp[k].kmh) p.gs = gp[k].kmh;
    gsTimeApply(p, e);
  });
  const r = rwCreateRoute({ name: dgNewRouteName(c), theatre: dgCommonTheatre(), points: pts, fcId: c.gsId || '', missionDate: gp.length && gf && gsIsObj(gf.route) ? gf.route.missionDate : undefined });       /* la route née des points importés d'un groupe garde la date reçue avec eux ; tracée de rien : aucune */
  if (!r.ok) { dgRouteFail(r.why); return false; }
  idx.forEach((i, k) => { c.nav[i].pid = r.route.points[k].pid; });
  if (!c.gsId) c.rid = r.rid;
  dgReanchor(c);
  return true;
}
function dgReanchor(c) {
  let last = '';
  c.nav.forEach(l => { if (l.pid) last = l.pid; else l.after = last; });
}
/* Les points lisibles d'une route brute : le premier et le dernier sont ses extrémités */
function dgEndPoints(route) { return route.points.filter(q => rwObj(q) && rwValidCoord(q.lat, q.lon)); }
/* L'écriture d'un champ de route d'une ligne : pt + champ → mut(point brut, route) ; rend vrai si la route a été écrite */
function dgWritePoint(c, pid, mut) {
  const info = dgRouteInfo(c);
  if (info.state !== 'linked') return false;
  const r = rwUpdateRoute(info.rid, route => { const p = route.points.find(q => rwObj(q) && q.pid === pid); if (!p) return false; mut(p, route); });
  if (!r.ok) { if (r.why !== 'abort' && r.why !== 'gone') dgRouteFail(r.why); return false; }
  return true;
}
/* Une ligne propre qui reçoit une position devient un point de la route, inséré à son rang (après le point de route qui la précède dans la carte) */
function dgPromote(c, i, pt) {
  const info = dgRouteInfo(c);
  if (info.state !== 'linked') return false;
  const l = c.nav[i];
  let prevPid = '';
  for (let k = i - 1; k >= 0; k--) if (c.nav[k].pid) { prevPid = c.nav[k].pid; break; }
  let np = null;
  const r = rwUpdateRoute(info.rid, route => {
    const at = prevPid ? route.points.findIndex(q => rwObj(q) && q.pid === prevPid) : -1;
    const prev = at >= 0 ? route.points[at] : null;
    np = dgPointFromLine(l, pt, at + 1, prev);
    np.pid = rwNewPid(new Set(route.points.map(q => q && q.pid)));
    route.points.splice(at + 1, 0, np);
    const pts = dgEndPoints(route), k = pts.indexOf(np);
    if (k === pts.length - 1) afNamePass(dgCommonTheatre(), pts, k - 1);       /* posée à la fin, la route continue */
    if (!hasText(l.name)) afNameEnd(dgCommonTheatre(), pts, k, null);
  });
  if (!r.ok) { dgRouteFail(r.why); return false; }
  l.pid = np.pid; delete l.after;
  dgReanchor(c);
  return true;
}
/* Cap (grille) et distance d'une ligne depuis la ligne positionnée qui la précède : { base, brg (vrai), km } courants (positions), ou null */
function dgLegNow(c, i, legs) {
  let k = i - 1;
  while (k >= 0 && !legs[k].pt) k--;
  if (k < 0 || !legs[i].pt) return null;
  const L = legCalc(legs[k].pt, legs[i].pt);
  return { base: legs[k].pt, brg: gridBrg(dgTheatre(), legs[k].pt, legs[i].pt), km: L.km };
}
function dgPosByLeg(c, i, field, value) {
  const legs = navLegs(c), x = c.nav[i], nv = navVar(c);
  let k = i - 1;
  while (k >= 0 && !legs[k].pt) k--;
  if (k < 0) return null;
  const base = legs[k].pt, cur = dgLegNow(c, i, legs);
  /* la règle de saisie d'un cap ou d'une distance est celle du bloc commun (point_entry_block.py), la même qu'au Route Planner */
  return peLegPos(dgTheatre(), base, cur, field, field === 'course' ? value : x.course, field === 'distance' ? value : x.distance, nv ? varAt(nv, base) : null, dgU.distance === 'nm');
}
/* Un champ de route d'une ligne de nav a changé (sortie du champ) : l'écriture dans la route (ou, sans route, dans la ligne) ; el : le champ */
/* Une carte de groupe dont les points n'ont pas de route : le premier geste de la carte (champ, croix) crée la route à partir des lignes, puis s'applique à la ligne devenue point ; vrai si la route est née */
function dgGrpRoute(c) {
  if (!c.gsId || dgRouteInfo(c).state !== 'none' || !dgGroupPoints(c).length || !c.nav.some(l => !l.pid && parseCoord(l.coord))) return false;
  if (!dgCreateFromLines(c)) return false;
  gsApplyAll(); dgSyncRoutes(); persistState();
  return true;
}
function dgNavField(c, i, k, el, typed) {
  if (!c.nav[i]) return;
  const born = dgGrpRoute(c);
  dgNavFieldWrite(c, i, k, el);
  if (!born) return;
  /* la route vient de naître de cette saisie (même refusée) : les lignes deviennent des points, l'éditeur est refait en entier. Après une saisie au clavier ou à la souris (typed), une fois le focus arrivé sur le
     champ suivant, qui est alors gardé ; la saisie sur la datacard, elle, attend son redessin avant d'ouvrir la case voisine */
  if (typed) setTimeout(dgBornRedraw, 0); else dgBornRedraw();
}
function dgBornRedraw() {
  const a = document.activeElement, sp = a && a.dataset ? /^nav\.(\d+)\.speed$/.exec(a.dataset.path || '') : null;
  dgAfterRouteWrite(true);
  const f = sp ? document.querySelector('#editor [data-path="nav.' + sp[1] + '.gs"]') : null;       /* le focus était sur la VIT. libre de la ligne : il va à la VIT. du point qui la remplace */
  if (f) { f.focus(); f.select(); }
}
function dgNavFieldWrite(c, i, k, el) {
  const x = c.nav[i];
  if (!x) return;
  const v = el.value;
  const info = dgRouteInfo(c);
  const own = !x.pid;
  if (info.state === 'other' && !(k === 'name' && own)) { syncNavEditor(true); return; }       /* une route d'un autre théâtre : rien de ce qui écrirait une position, ni le nom d'un point de route */
  if (k === 'name') { x.name = v; if (!own) dgWritePoint(c, x.pid, p => { p.name = v; }); dgAfterRouteWrite(false); return; }
  if (k === 'altitude') {
    x.altitude = v;
    if (!own) { const n = hasText(v) ? dgAltRead(v) : 0; if (n != null) dgWritePoint(c, x.pid, p => { p.alt = dgAltMeters(String(n)); }); }
    dgAfterRouteWrite(false); return;
  }
  if (k === 'altRef') { if (!own) dgWritePoint(c, x.pid, p => { p.altRef = v === 'MSL' ? 'MSL' : 'AGL'; }); dgAfterRouteWrite(false); return; }
  let pt = null;
  if (k === 'coord') {
    x.coord = v;
    pt = parseCoord(v);
    if (!pt) { syncNavEditor(true); return; }       /* une saisie illisible n'écrit rien et le dit (nav.coord.bad) */
  } else if (k === 'course' || k === 'distance') {
    x[k] = v;
    const d = dgPosByLeg(c, i, k, v);
    if (!d) { syncNavEditor(true); renderPreview(); persistState(); return; }
    pt = d;
    x.coord = toMGRS(d.lat, d.lon) || '';
    x.course = ''; x.distance = '';
  } else return;
  if (!own && info.state === 'linked') {
    dgWritePoint(c, x.pid, (p, route) => {
      const was = { lat: p.lat, lon: p.lon }, pts = dgEndPoints(route);
      p.lat = dgRound7(pt.lat); p.lon = dgRound7(pt.lon);
      afNameEnd(dgCommonTheatre(), pts, pts.indexOf(p), was);
    });
    dgAfterRouteWrite(false); return;
  }
  if (own && info.state === 'linked') { if (dgPromote(c, i, pt)) dgAfterRouteWrite(true); else syncNavEditor(true); return; }
  if (info.state === 'none' || info.state === 'gone') { if (dgCreateFromLines(c)) dgAfterRouteWrite(true); else { persistState(); syncNavEditor(true); renderPreview(); } return; }
  persistState(); syncNavEditor(true); renderPreview();       /* full ou autre théâtre : la nav reste propre */
}
/* Ajouter, supprimer une ligne de nav ; vrai si le geste est le sien */
function dgNavAct(c, act, i) {
  const arr = c.nav, x = arr[i];
  const info = dgRouteInfo(c);
  if (info.state === 'other') return true;       /* une route d'un autre théâtre : aucun geste (la carte garde sa dernière copie) */
  if (act !== 'add' && c.nav[i] && dgGrpRoute(c)) {       /* les points d'un groupe sans route : la route naît d'abord, l'éditeur est refait en entier, puis le geste s'applique (une confirmation refusée laisse les rangées en points de route) */
    dgBornRedraw();
    return dgNavAct(c, act, i);
  }
  if (act === 'add') {
    if (arr.length >= LIMITS.nav) return true;
    const line = { name: '', course: '', distance: '', altitude: '', tos: '', note: '', coord: '' };
    if (info.state === 'linked') { let last = ''; arr.forEach(l => { if (l.pid) last = l.pid; }); line.after = last; }
    arr.push(line);
    renderEditor(true); touch();
    const f = document.querySelector('#editor .li[data-list="nav"][data-i="' + (arr.length - 1) + '"] input');
    if (f) f.focus();
    return true;
  }
  if (!x) return true;
  if (act === 'remove') {
    if (x.pid && info.state === 'linked') {
      const pid = x.pid, rid = info.rid, vars = { n: hasText(x.name) ? x.name.trim() : t('nav.rm.point', { k: i }), r: info.name || t('nav.rm.route') };
      askConfirm({ title: t('nav.rm.confirm.title', vars), text: t('nav.rm.confirm.text', vars), verb: t('ui.verb.remove'), danger: true }).then(ok => {
        if (!ok || doc.cards.indexOf(c) < 0) return;
        const r = rwUpdateRoute(rid, route => { const k = route.points.findIndex(q => rwObj(q) && q.pid === pid); if (k < 0) return false; route.points.splice(k, 1); dgNoGs0(route); });
        if (!r.ok && r.why !== 'abort') { dgRouteFail(r.why); return; }
        const j = c.nav.findIndex(q => q && q.pid === pid);
        if (j >= 0) c.nav.splice(j, 1);
        dgAfterRouteWrite(true);
      });
      return true;
    }
    arr.splice(i, 1);
    renderEditor(true); touch();
    return true;
  }
  return true;
}

/* ----- Les références ----- */
/* À la première modification des références d'une carte, ses références propres qui ont une position rejoignent la liste commune (montrées sur cette carte seulement), 12 au plus ; le reste reste propre */
function dgMigrateOwnRefs(c) {
  const own = c.refs.map((x, i) => ({ x: x, i: i })).filter(o => !o.x.pid && parseCoord(o.x.coord));
  if (!own.length) return false;
  const added = [];
  const r = rwUpdateRefs(refs => {
    own.forEach(o => {
      if (refs.length >= RW_MAX_REFS) return;
      const p = parseCoord(o.x.coord);
      const nr = { name: hasText(o.x.name) ? o.x.name.trim() : 'REF' + (refs.length + 1), lat: dgRound7(p.lat), lon: dgRound7(p.lon), alt: hasText(o.x.altitude) ? dgAltMeters(o.x.altitude) : 0, altRef: 'MSL' };
      nr.pid = rwNewPid(new Set(refs.map(q => q && q.pid)));
      refs.push(nr); added.push({ o: o, pid: nr.pid });
    });
    if (!added.length) return false;
  });
  if (!r.ok) { if (r.why !== 'abort') dgRouteFail(r.why); return false; }
  added.forEach(a => { a.o.x.pid = a.pid; });
  dgHideElsewhere(c, added.map(a => a.pid));
  return true;
}
/* Une référence née d'une datacard n'est montrée que sur elle : son pid entre dans refsOff des autres cartes du document */
function dgHideElsewhere(c, pids) {
  doc.cards.forEach(o => { if (o === c) return; const off = Array.isArray(o.refsOff) ? o.refsOff : []; pids.forEach(p => { if (off.indexOf(p) < 0) off.push(p); }); if (off.length) o.refsOff = off; });
}
function dgRefsHidden(c) { return Array.isArray(c.refsOff) ? c.refsOff : []; }
function dgRefField(c, i, k, el) {
  const x = c.refs[i];
  if (!x) return;
  const v = el.value;
  const mig = dgMigrateOwnRefs(c);       /* vrai : des références propres viennent de rejoindre la liste commune, la section se redessine */
  if (k === 'note') { x.note = v; persistState(); renderPreview(); if (mig) renderEditor(true); return; }
  if (k === 'name') x.name = v; else if (k === 'altitude') x.altitude = v; else if (k === 'coord') x.coord = v;
  const pid = x.pid;
  if (!pid) {
    if (k === 'coord' && parseCoord(v)) {
      /* la première position d'une référence propre : elle rejoint la liste commune, montrée sur cette carte seulement */
      const p = parseCoord(v);
      let np = null;
      const r = rwUpdateRefs(refs => { np = { name: hasText(x.name) ? x.name.trim() : 'REF' + (refs.length + 1), lat: dgRound7(p.lat), lon: dgRound7(p.lon), alt: hasText(x.altitude) ? dgAltMeters(x.altitude) : 0, altRef: 'MSL', pid: rwNewPid(new Set(refs.map(q => q && q.pid))) }; refs.push(np); });
      if (!r.ok) { dgRouteFail(r.why); persistState(); renderPreview(); return; }
      x.pid = np.pid;
      dgHideElsewhere(c, [np.pid]);
      dgAfterRouteWrite(true);
      return;
    }
    persistState(); renderPreview(); syncRefsEditor(); return;
  }
  if (k === 'coord' && !parseCoord(v)) { syncRefsEditor(); return; }
  const r = rwUpdateRefs(refs => {
    const p = refs.find(q => rwObj(q) && q.pid === pid);
    if (!p) return false;
    if (k === 'name') p.name = v;
    else if (k === 'altitude') { const n = hasText(v) ? dgAltRead(v) : 0; if (n == null) return false; p.alt = dgAltMeters(String(n)); }
    else if (k === 'altRef') p.altRef = v === 'AGL' ? 'AGL' : 'MSL';
    else if (k === 'coord') { const q = parseCoord(v); p.lat = dgRound7(q.lat); p.lon = dgRound7(q.lon); }
  });
  if (!r.ok && r.why !== 'abort') dgRouteFail(r.why);
  dgAfterRouteWrite(mig);
}
function dgRefAct(c, act, i) {
  const arr = c.refs, x = arr[i];
  if (act === 'add') {
    if (arr.length >= REFS_CARD_MAX || arr.filter(q => q.pid).length >= LIMITS.refs) return true;
    arr.push({ name: '', coord: '', altitude: '', note: '' });
    renderEditor(true); touch();
    const f = document.querySelector('#editor .li[data-list="refs"][data-i="' + (arr.length - 1) + '"] input');
    if (f) f.focus();
    return true;
  }
  if (!x) return true;
  dgMigrateOwnRefs(c);
  if (act === 'remove') {
    if (x.pid) {
      const pid = x.pid, vars = { n: hasText(x.name) ? x.name.trim() : String.fromCharCode(65 + i) };
      askConfirm({ title: t('ref.rm.confirm.title', vars), text: t('ref.rm.confirm.text', vars), verb: t('ui.verb.remove'), danger: true }).then(ok => {
        if (!ok || doc.cards.indexOf(c) < 0) return;
        const r = rwUpdateRefs(refs => { const k = refs.findIndex(q => rwObj(q) && q.pid === pid); if (k < 0) return false; refs.splice(k, 1); });
        if (!r.ok && r.why !== 'abort') { dgRouteFail(r.why); return; }
        const j = c.refs.findIndex(q => q && q.pid === pid);
        if (j >= 0) c.refs.splice(j, 1);
        dgAfterRouteWrite(true);
      });
      return true;
    }
    arr.splice(i, 1);
    renderEditor(true); touch();
    return true;
  }
  if (act !== 'up' && act !== 'down') return true;
  const dir = act === 'up' ? -1 : 1, j = i + dir;
  if (j < 0 || j >= arr.length || !!arr[j].pid !== !!x.pid) return true;       /* l'ordre se change dans la liste du Route Planner, ou dans les références propres ; jamais de l'une à l'autre */
  if (x.pid) {
    const pid = x.pid, np = arr[j].pid;
    const r = rwUpdateRefs(refs => {
      const a = refs.findIndex(q => rwObj(q) && q.pid === pid), b = refs.findIndex(q => rwObj(q) && q.pid === np);
      if (a < 0 || b < 0) return false;
      const p = refs.splice(a, 1)[0];
      const b2 = refs.findIndex(q => rwObj(q) && q.pid === np);
      refs.splice(dir < 0 ? b2 : b2 + 1, 0, p);
    });
    if (!r.ok) { if (r.why !== 'abort') dgRouteFail(r.why); return true; }
    dgAfterRouteWrite(true);
    return true;
  }
  arr[i] = arr[j]; arr[j] = x;
  renderEditor(true); touch();
  return true;
}
/* La case « Sur cette datacard » d'une référence : seule la carte change */
function dgRefShow(c, pid, on) {
  const off = dgRefsHidden(c).filter(p => p !== pid);
  if (!on) off.push(pid);
  if (off.length) c.refsOff = off; else delete c.refsOff;
  persistState(); renderEditor(true); renderPreview();
}

/* ----- Lier une carte à une route ----- */
function dgCardHasTimes(c) { return c.nav.some(l => (l.pid || parseCoord(l.coord)) && (hasText(l.tos) || hasText(l.note))); }
/* La carte suit la route rid : un groupe change son routeLink (une route par groupe), une carte libre prend rid ; les lignes de l'ancienne route s'en vont avec leurs heures et notes, les lignes propres sans position restent */
function dgLinkCard(c, rid) {
  if (c.gsId) {
    const r = rwLinkRoute(c.gsId, rid);
    if (!r.ok) { dgRouteFail(r.why); return false; }
  } else c.rid = rid;
  c.nav = c.nav.filter(l => !l.pid && !parseCoord(l.coord));       /* les points de l'ancienne route et les lignes positionnées sont remplacés par ceux de la nouvelle ; reste ce qui n'a pas de position */
  c.nav.forEach(l => { delete l.after; });
  return true;
}
/* Une route lue (d'un fichier ou du Route Planner) entre dans le jeu de routes si elle n'y est pas : { ok, rid } */
function dgEnterRoute(r) {
  const rs = dgRouteSet();
  if (r.rid && rs.set && rs.set.routes.some(x => x.rid === r.rid && routeTheatre(x, rwRefTheatre(rs.st)) === dgCommonTheatre())) return { ok: true, rid: r.rid };
  const pts = rtmOnePivot(r.points.slice(0, RW_MAX_POINTS).map((p, k) => { const o = { name: p.name, lat: dgRound7(p.lat), lon: dgRound7(p.lon), alt: p.alt, altRef: p.altRef }; rtmReadGs(p, o, k); if (rwPidValid(p.pid)) o.pid = p.pid; rtmRead(p, o); return o; }));
  const x = rwCreateRoute({ name: hasText(r.name) ? r.name.trim().slice(0, 60) : '', theatre: dgCommonTheatre(), points: pts, missionDate: r.missionDate });
  return x.ok ? { ok: true, rid: x.rid } : { ok: false, why: x.why };
}
/* Remplir la nav d'une carte de la route r quand le jeu de routes est plein : la copie du Route Planner, en lignes propres (comme avant) */
function dgLinkToRouteObj(c, r) {
  const e = dgEnterRoute(r);
  if (!e.ok) { dgRouteFail(e.why); applyRouteToCard(c, r); return false; }
  return dgLinkCard(c, e.rid);
}
async function dgLinkSelect(c, rid) {
  const rs = dgRouteSet(), route = rs.set ? rs.set.routes.find(r => r.rid === rid) : null;
  if (!route) return;
  if (dgCardHasTimes(c)) {
    const vars = { r: str(route.name) || t('nav.rm.route') };
    if (!(await askConfirm({ title: t('nav.link.confirm.title', vars), text: t('nav.link.confirm.text', vars), verb: t('ui.verb.link') }))) { renderEditor(true); return; }
    if (doc.cards.indexOf(c) < 0) return;
  }
  if (!dgLinkCard(c, rid)) { renderEditor(true); return; }
  dgAfterRouteWrite(true);
}

/* ============= GROUPES PARTAGÉS (lot mp-dg-groupes) =============
   La fiche des groupes (flight_set_v1, bloc partagé) : une carte liée porte gsId (le fcId de son groupe). Ses champs de groupe (nom, camp, unités : indicatif,
   type, n° de bord ; fréquences ; emport) sont ceux de la fiche : ils se lisent à l'ouverture et à chaque évènement « storage », et chaque modification d'un
   de ces champs s'écrit dans la fiche par dgPut (gsPutFlight : le seul groupe touché, les clés inconnues gardées). Restent à la carte : le pilote (rangé par
   le rang de l'unité dans le groupe, la fiche n'ayant pas d'identifiant d'unité), les temps, la météo, le carburant, les notes, la navigation, la copie
   des canaux affichés (radioSel : « type|poste|canal » → { on, label, mod } ; le choix, le nom et la modulation sont ceux du groupe, radioPrint, et la fusion de gsApplyAll y ajoute ce que la carte a de plus) et le choix de l'emport (loadoutFc). */
const DG_UNIT_TYPES = PAYLOAD_TYPES;
const DG_MAX_UNITS = IMP_MAX_UNITS;
const DG_UI = { free: {}, other: null };       /* état d'écran : les canaux libres montrés, par « type|poste » ; other : l'unité d'une carte libre dont le type se saisit (« Autre type (mod)… ») */
let DGG = { flights: [], theatre: '', stable: '', shown: '', pend: false };       /* stable : la fiche lue ; shown : la fiche que l'écran montre ; pend : un évènement « storage » attend sa relecture */

function dgStr(v) { return typeof v === 'string' ? v : (typeof v === 'number' ? String(v) : ''); }
function dgCs(v) { return csText(v); }
function dgFlightLabel(f, fi) { return dgStr(f.name).trim() || t('fl.untitled', { n: fi + 1 }); }
function dgUnits(f) { return (Array.isArray(f.units) ? f.units : []).filter(gsIsObj); }
function dgUnitDefault(f, fi, ui) { return dgFlightLabel(f, fi) + '-' + (ui + 1); }
function dgUnitLabel(f, fi, ui) { const u = dgUnits(f)[ui]; return dgCs(u.callsign).trim() || dgStr(u.name).trim() || dgUnitDefault(f, fi, ui); }
function dgTypeLabel(ty) { return ty === '' ? t('sum.type.pick') : gameAircraftName(ty); }
function dgFlightPos(id) { return DGG.flights.findIndex(f => f.fcId === id); }
function dgFlightOf(c) { return c && c.gsId ? (DGG.flights.find(f => f.fcId === c.gsId) || null) : null; }
/* Le nom d'une carte dans la liste : l'indicatif ; sans lui, une carte liée prend le nom que le groupe a dans la fiche (« Groupe 4 », comme au Flight Configurator) */
function dgCardName(x, i) {
  const f = dgFlightOf(x);
  return x.flight.callsign.trim() || (f ? dgFlightLabel(f, dgFlightPos(f.fcId)) : t('pack.unnamed', { n: i + 1 }));
}
function dgPackFn(r, th) {
  let gs = 220;
  try { const st = JSON.parse(localStorage.getItem(KEY_ROUTE)); if (gsIsObj(st) && typeof st.groundSpeed === 'number' && st.groundSpeed > 0) gs = st.groundSpeed; } catch (e) { /* vitesse par défaut */ }
  return gsPackRoute(r, th, gs);
}
/* Un échec d'écriture de la fiche (stockage plein), dit une fois par série d'échecs */
function gsOnSaveFail() { showToast(t('toast.gsFull'), { type: 'err', ms: 6000 }); }

/* Les champs de groupe d'une carte liée, lus dans le groupe de la fiche ; le pilote reste à la carte (rang de l'unité) */
function dgApplyGroup(c, f, fi) {
  const units = dgUnits(f), old = Array.isArray(c.crew) ? c.crew : [];
  c.gsId = f.fcId;
  delete c.gsGone;
  c.gsSide = gsSide(f.coalition);
  c.flight.callsign = dgStr(f.name);
  c.crew = units.map((u, i) => ({ callsign: dgCs(u.callsign).trim(), dflt: dgUnitLabel(f, fi, i), pilot: old[i] ? str(old[i].pilot) : '', type: dgStr(u.type), board: dgStr(u.onboard) }));
  const types = [];
  units.forEach(u => { const ty = dgStr(u.type); if (ty && types.indexOf(ty) < 0) types.push(ty); });
  c.flight.count = units.length || null;
  c.flight.aircraft = types.join(' + ');
  if (gsIsObj(f.radioPrint)) c.radioSel = gsPrintNorm(f.radioPrint);       /* la copie de la carte suit le groupe : devenue libre, elle garde ses canaux */
  else if (!gsIsObj(c.radioSel)) c.radioSel = {};
  if (typeof c.loadoutFc !== 'boolean') c.loadoutFc = false;
  const z = dgFreeze(f, c);
  if (z) c.frz = z; else delete c.frz;
  afRouteFill(c, f);       /* DEP et ARR pris de la route du groupe */
}

/* La liste des cartes suit la fiche : les cartes liées dans l'ordre de la fiche, puis les cartes libres ; un groupe sans carte reçoit la sienne ;
   une carte dont le groupe a disparu devient libre (elle garde sa dernière copie des champs de groupe et le dit) */
function gsApplyAll(first) {
  let g = gsRead();
  if (g === null) return false;
  if (gsPrintMerge(doc.cards, g)) { g = gsRead(); if (g === null) return false; }       /* la fusion des canaux de chaque carte liée et de son groupe (le groupe gagne, une entrée que seule la carte a s'ajoute) : au chargement, à « Rattacher à un groupe », à l'ouverture d'un fichier, à chaque relecture de la fiche */
  DGG.flights = g.flights; DGG.theatre = g.theatre; DGG.stable = gsStable(g);
  dgAdoptTheatre();
  const cur = doc.cards[curIdx] || null;
  const pos = new Map(g.flights.map((f, i) => [f.fcId, i]));
  const linked = [], free = [], seen = new Set();
  doc.cards.forEach(c => {
    if (c.gsId && pos.has(c.gsId) && !seen.has(c.gsId)) { seen.add(c.gsId); dgApplyGroup(c, g.flights[pos.get(c.gsId)], pos.get(c.gsId)); linked.push(c); }
    else if (c.gsId) { delete c.gsId; c.gsGone = true; free.push(c); }
    else free.push(c);
  });
  g.flights.forEach((f, i) => { if (!seen.has(f.fcId)) { const c = newCard(); c.loadoutFc = true; c.navDisplay.ref = dgN.ref; c.navDisplay.decl = dgN.decl; c.navDisplay.vmode = dgN.mode; dgApplyGroup(c, f, i); linked.push(c); } });       /* une carte née liée montre l'emport du Flight Configurator ; une carte existante garde son choix */
  linked.sort((a, b) => pos.get(a.gsId) - pos.get(b.gsId));
  doc.cards = linked.concat(linked.length && first ? free.filter(c => !isBlankCard(c)) : free);       /* une carte vierge intacte n'est écartée qu'au premier passage de la fiche (chargement, « Ouvrir ») : jamais sur un évènement « storage » ni après une écriture */
  if (!doc.cards.length) doc.cards = [newCard()];
  const k = cur ? doc.cards.indexOf(cur) : -1;
  curIdx = k >= 0 ? k : 0;
  dgSyncRoutes();       /* la route de chaque carte (celle de son groupe, ou sa clé rid) se relit */
  return true;
}
/* Un autre onglet écrit la fiche en plusieurs temps : on relit après 300 ms de calme ; l'écran ne change que si la fiche a changé par rapport à ce qu'il montre
   (DGG.shown, pas DGG.stable : une écriture du DG dans ces 300 ms relit aussi ce que l'autre a écrit, l'écran n'en saurait rien) */
function dgStorage(e) {
  if (e.key !== null && e.key !== KEY_FLIGHT_SET) return;
  DGG.pend = true;
  clearTimeout(dgStorage._h);
  dgStorage._h = setTimeout(() => {
    DGG.pend = false;
    const g = gsRead();
    if (g === null || gsStable(g) === DGG.shown) return;
    if (dgFollowDocNow(true)) { dgPatchStored(); return; }       /* la fiche a changé : les cartes sont relues de ce qui est stocké avant d'être rapprochées des groupes (ce que la lecture précédente avait détaché sans l'écrire, un groupe que « Restaurer » remet, ne reste pas à part) */
    const ch = gsApplyAll(); dgSyncRoutes(); dgPatchStored();       /* relire la fiche n'écrit pas la datacard (sauf les champs de route de la carte stockée) */
    if (ch) renderAll(true);
  }, 300);
}
/* L'écran n'est plus à jour de la fiche (un autre module a écrit pendant une saisie) : il se redessine, la saisie en cours gardée */
function dgRefreshIfStale() {
  if (DGG.pend || DGG.shown === DGG.stable) return;
  renderAll(true);
}

/* ----- Écriture dans la fiche : relire, changer le seul groupe touché (une copie), gsPutFlight ; la carte suit la fiche ----- */
/* mut(copie du groupe) peut rendre faux pour ne rien écrire. Rend vrai si la fiche porte le groupe changé. */
function dgPut(id, mut) {
  const g = gsRead(), f = g && g.flights.find(x => x.fcId === id);
  if (!f) return false;
  const nf = clone(f);
  if (mut(nf) === false) return false;
  const ok = gsPutFlight(nf);
  gsApplyAll();
  persistState();
  if (!DGG.pend) DGG.shown = DGG.stable;       /* sans évènement en attente, l'écran (mis à jour champ par champ) suit la fiche ; sinon la relecture prévue le redessinera */
  return ok;
}
function dgUnitsOf(nf) { return (Array.isArray(nf.units) ? nf.units : []).filter(gsIsObj); }
/* Une unité qui porte des fréquences ou un emport (règle du Flight Configurator : changer son type ou la retirer les perd, avec confirmation) */
function dgUnitHasData(u) { return impRadioCount(u) > 0 || gsIsObj(u.loadout) || gsIsObj(u.payloadIn) || (gsIsObj(u.props) && Object.keys(u.props).length > 0); }

/* Les champs Appareil et Nombre du groupe et les indicatifs par défaut suivent la fiche, sans refaire l'éditeur (le curseur reste en place) */
function dgSyncFields(c) {
  [['aircraft', dgAircraftShown(c)], ['count', c.flight.count == null ? '' : String(c.flight.count)]].forEach(p => {
    const el = document.querySelector('#editor [data-path="flight.' + p[0] + '"]');
    if (el && el.value !== p[1]) el.value = p[1];
  });
  const f = dgFlightOf(c), fi = f ? dgFlightPos(f.fcId) : -1;
  if (f) document.querySelectorAll('#editor [data-gs$=".callsign"]').forEach((el, i) => { el.placeholder = t('hint.default', { v: dgUnitDefault(f, fi, i) }); });
}
function dgAfterEdit(c) { dgSyncFields(c); renderPack(); renderPreview(); }

/* Un champ de groupe de l'éditeur : name, coalition, u.<rang>.callsign|type|onboard, f.<type|poste|canal> (fréquence) */
function onGsField(el, e) {
  const c = curCard();
  if (!c.gsId || !dgFlightOf(c)) return;
  const key = el.dataset.gs, isSel = el.tagName === 'SELECT';
  if (isSel && e.type !== 'change') return;
  if (key.indexOf('f.') === 0) {
    if (e.type === 'change') { el._dgPend = false; dgSetFreq(c, key.slice(2), el); }
    else { el._dgPend = true; dgFreqMsg(el, ''); }       /* saisie non validée : si un redessin fait perdre au navigateur son « change », la sortie du champ l'écrit (focusout) */
    return;
  }
  let m;
  if (key === 'name') { dgPut(c.gsId, nf => { nf.name = el.value; }); dgAfterEdit(c); return; }
  if (key === 'coalition') { dgPut(c.gsId, nf => { nf.coalition = gsSide(el.value); }); dgAfterEdit(c); return; }
  if ((m = /^u\.(\d+)\.(callsign|onboard)$/.exec(key))) {
    const i = parseInt(m[1], 10), k = m[2];
    dgPut(c.gsId, nf => { const u = dgUnitsOf(nf)[i]; if (!u) return false; u[k] = el.value; });
    dgAfterEdit(c);
    return;
  }
  if ((m = /^u\.(\d+)\.type$/.exec(key))) dgChangeType(c, parseInt(m[1], 10), el);
}
/* Le type d'une unité change : ses radios et son emport ne valent plus (ils suivent le type) ; s'il y en a à perdre, une confirmation, refusée la liste revient à l'ancien type */
async function dgChangeType(c, i, el) {
  const f = dgFlightOf(c), u = f ? dgUnits(f)[i] : null, nt = el.value;
  if (!u || nt === u.type || DG_UNIT_TYPES.indexOf(nt) < 0) return;
  if (dgUnitHasData(u)) {
    const vars = { n: dgUnitLabel(f, dgFlightPos(f.fcId), i) };
    if (!(await askConfirm({ title: t('u.type.confirm.title', vars), text: t('u.type.confirm.text', vars), verb: t('ui.verb.change'), danger: true }))) { renderEditor(); return; }
    if (doc.cards.indexOf(c) < 0) return;
  }
  dgPut(c.gsId, nf => { const x = dgUnitsOf(nf)[i]; if (!x) return false; x.type = nt; x.radios = {}; x.loadout = null; delete x.payloadIn; delete x.props; delete x.addPropIn; });
  renderEditor(); renderPack(); renderPreview();
}
/* Une unité de plus (du type de la dernière, comme au Flight Configurator) */
function dgAddUnit(c) {
  const f = dgFlightOf(c);
  if (!f || dgUnits(f).length >= DG_MAX_UNITS) return;
  dgPut(c.gsId, nf => { const us = dgUnitsOf(nf); nf.units.push(newUnit(us.length ? us[us.length - 1].type : IMP_DEFAULT_TYPE)); });
  renderEditor(); renderPack(); renderPreview();
  const el = document.querySelector('#editor [data-gs="u.' + (dgUnits(dgFlightOf(c) || { units: [] }).length - 1) + '.callsign"]');
  if (el) el.focus();
}
/* Une unité de moins (jamais la dernière) ; avec confirmation si elle porte des fréquences ou un emport (D3.1) ; son pilote part avec elle, les suivants remontent d'un rang */
function dgRemoveUnit(c, i) {
  const g = gsRead(), f = g ? g.flights.find(x => x.fcId === c.gsId) : null;
  if (!f) return;
  if (gsStable(g) !== DGG.shown) { if (gsApplyAll()) { persistState(); renderAll(true); } return; }       /* l'écran n'était plus à jour de la fiche : il l'est maintenant, rien n'est retiré sur une rangée périmée */
  const us = dgUnits(f);
  if (us.length < 2 || !us[i]) return;
  if (dgUnitHasData(us[i])) {
    const vars = { n: dgUnitLabel(f, dgFlightPos(f.fcId), i) };
    askConfirm({ title: t('cr.rm.confirm.title', vars), text: t('cr.rm.confirm.text', vars), verb: t('ui.verb.remove'), danger: true }).then(ok => { if (ok) dgRemoveUnitDo(c, i); });
    return;
  }
  dgRemoveUnitDo(c, i);
}
function dgRemoveUnitDo(c, i) {
  const g = gsRead(), f = g ? g.flights.find(x => x.fcId === c.gsId) : null;
  if (!f || doc.cards.indexOf(c) < 0 || gsStable(g) !== DGG.shown) return;       /* la fiche a changé pendant la question : rien n'est retiré sur une rangée périmée */
  const us = dgUnits(f);
  if (us.length < 2 || !us[i]) return;
  const pilots = c.crew.map(x => x.pilot);
  c.crew.splice(i, 1);
  const ok = dgPut(c.gsId, nf => { const u = dgUnitsOf(nf)[i], k = u ? nf.units.indexOf(u) : -1; if (k < 0) return false; nf.units.splice(k, 1); });
  if (!ok) c.crew.forEach((x, k) => { x.pilot = pilots[k] !== undefined ? pilots[k] : x.pilot; });
  renderEditor(); renderPack(); renderPreview();
}
/* La bande de chaque poste, en MHz, [bas, haut] bornes comprises, sans contrôle de pas : celle de radio_bands_block.py (RADIO_BANDS, radioBand, radioInBand), le bloc que le Flight Configurator
   partage : c'est la règle des fréquences du groupe. Un poste que la mission ne pré-règle pas (RADIO_FREE : le poste HF des deux hélicoptères) n'a pas de numéro de canal. */
function dgPostFree(ty, r) { return radioFreeCount(ty, Number(r)) > 0; }
function dgFmtMHz(v) { return String(v).replace('.', CURRENT_LANG === 'fr' ? ',' : '.'); }
function dgBandText(ty, r) { const b = radioBand(ty, Number(r)); return b.length ? b.map(x => dgFmtMHz(x[0]) + '–' + dgFmtMHz(x[1])).join(' · ') + ' MHz' : ''; }       /* une bande vide n'est jamais « hors bande » (radioInBand) : le message de bande n'est pas montré pour elle */
/* Le message d'une fréquence déjà dans la fiche qui n'est pas dans la bande de son poste (ou n'est pas un nombre) ; '' si elle est bonne ou vide. Elle reste dans la fiche : le champ la signale seulement. */
function dgFreqIssue(ty, r, c, raw) {
  const p = dgParseFreq(raw), free = dgPostFree(ty, r), n = free ? c : radioCockpitChannel(ty, Number(r), c);
  if (p.nan) return t(free ? 'rad.err.nan.f' : 'rad.err.nan', { 0: n, 1: String(raw).trim() });
  if (p.v !== undefined && !radioInBand(radioBand(ty, Number(r)), p.v)) return t(free ? 'rad.err.range.f' : 'rad.err.range', { 0: n, 1: dgFmtMHz(p.v), 2: dgBandText(ty, r) });
  return '';
}
/* parseFreq du Flight Configurator : la virgule devient un point ; vide, nombre, ou pas une fréquence */
function dgParseFreq(s) {
  const x = String(s).trim().replace(',', '.');
  if (x === '') return { empty: true };
  return /^\d+(\.\d+)?$/.test(x) ? { v: Number(x), x: x } : { nan: true };
}
/* Une fréquence (MHz) écrite dans une case : trois décimales, comme la boîte Radio et la liste des terrains */
function dgFreqStr(v) { return v.toFixed(3); }
/* ============= TERRAINS : LISTE DES AÉRODROMES (lot mp-dg-terrains-liste) =============
   Les faits du jeu (airfield_facts.json, pydcs, LGPL-3.0) : { théâtre: [ [nom, lat, lon, pistes, radios], … ] } ; radios = [VHF haute, UHF, VHF basse, HF] en Hz, ou null.
   La liste des noms est celle du théâtre du document (la liste de la barre, comme au Route Planner).
   Rien n'est ajouté à l'état de la carte. Choisir un aérodrome dans la liste remplace toujours l'OACI, la piste et la fréquence (même saisies à la main) ; « Autre… » les vide ;
   DEP et ARR pris de la route et les rangées remplies après l'import d'un briefing ne remplissent que des cases vides.
   La piste est un seul sens (lot mp-dg-terrains-lisibilite) : les sens de l'aérodrome sont ses pistes du jeu éclatées (« 04R/22L » → 04R, 22L), sans doublon ; le sens proposé est celui face au vent de la Météo.
   AF_UI (état d'écran, jamais écrit) : other = les rangées dont le champ libre du nom est ouvert ; otherR = celles dont le champ libre de la piste est ouvert ; sig = les aérodromes de la route déjà posés, par carte. */
const AIRFIELD_FACTS = __AIRFIELD_FACTS__;
/* Les codes OACI d'aujourd'hui (airfield_icao.json, OurAirports, domaine public) : { théâtre: { nom: OACI } } ; un aérodrome absent a un code inconnu */
const AIRFIELD_ICAO = __AIRFIELD_ICAO__;
const AF_UI = { other: new WeakSet(), otherR: new WeakSet(), sig: new WeakMap() };
const AF_ROUTE_M = 5000;       /* l'aérodrome pris de la route : à 5 km au plus du premier (DEP) ou du dernier (ARR) point */

function afRows(th) { return Object.prototype.hasOwnProperty.call(AIRFIELD_FACTS, th) ? AIRFIELD_FACTS[th] : []; }
/* L'aérodrome de ce nom (rogné, casse exacte) dans le théâtre du document : la rangée des faits, ou null */
function afFind(name) {
  const n = str(name).trim();
  if (n === '') return null;
  return afRows(dgTheatre()).find(r => r[0] === n) || null;
}
/* Le type du groupe d'une carte liée (celui de sa première unité) ; '' pour une carte libre */
function afCardType(c) { const f = dgFlightOf(c), us = f ? dgUnits(f) : []; return us.length ? dgStr(us[0].type) : ''; }
/* La fréquence de tour (Hz) qui tombe dans la radio du groupe : postes du type dans l'ordre, dans chacun la première de VHF haute, UHF, VHF basse, HF qui est dans sa bande ;
   à défaut (carte libre, type ou bande inconnus, aucune fréquence dans aucune bande) la VHF haute */
function afTowerHz(radios, c) {
  const ty = afCardType(c);
  if (ty) {
    const posts = radioPostsOf(ty);
    for (let i = 0; i < posts.length; i++) {
      const band = radioBand(ty, posts[i]);
      if (!band.length) continue;
      for (let k = 0; k < radios.length; k++) if (radioInBand(band, radios[k] / 1e6)) return radios[k];
    }
  }
  return radios[0];
}
/* Le code OACI connu de l'aérodrome de ce nom dans ce théâtre, ou '' */
function afIcao(th, name) {
  const t = Object.prototype.hasOwnProperty.call(AIRFIELD_ICAO, th) ? AIRFIELD_ICAO[th] : null;
  return t && Object.prototype.hasOwnProperty.call(t, name) ? t[name] : '';
}

/* ============= BALISES DES TERRAINS (lot mp-dg) =============
   Les balises que le jeu rattache à chaque aérodrome (airfield_beacons.json, tools/gen_airfield_beacons.py, d'après DCS Airfield Charts) : { théâtre: { nom: [ [type, indicatif, fréquence Hz | null, canal | null, piste | null], … ] } },
   pour les seuls théâtres où elles sont connues. Le bloc « Balises — terrains » en tire ses lignes ; rien n'est écrit dans l'état. */
const AIRFIELD_BEACONS = __AIRFIELD_BEACONS__;
/* L'ordre d'affichage des types (l'ILS et le PRMG assemblés y ont leur rang) */
const BCN_ORDER = ['HOMER', 'AIRPORT_HOMER', 'AIRPORT_HOMER_WITH_MARKER', 'ILS_FAR_HOMER', 'ILS_NEAR_HOMER', 'RSBN', 'PRMG', 'TACAN', 'AIRPORT_TACAN', 'VOR', 'VOR_DME', 'DME', 'VORTAC', 'ILS'];
/* Une descente et le type de l'alignement qu'elle rejoint, et la valeur qui doit être la même (ILS : la fréquence ; PRMG : le canal) */
const BCN_GS = { ILS_GLIDESLOPE: ['ILS_LOCALIZER', 'fq', 'ILS'], PRMG_GLIDESLOPE: ['PRMG_LOCALIZER', 'ch', 'PRMG'] };
const BCN_LOC = { ILS_LOCALIZER: 'ILS', PRMG_LOCALIZER: 'PRMG' };
/* Les lignes des balises d'un aérodrome (la liste brute de la pièce) : { t (clé d'ordre), cs, fq, ch, rwy }, vides rendus '' ou null (un canal 0 est un canal absent).
   Chaque descente rejoint un alignement libre du même terrain (même fréquence pour l'ILS, même canal pour le PRMG) : celui de même piste, sinon de même indicatif, sinon le premier, dans l'ordre des données ;
   la ligne prend les valeurs de l'alignement, complétées de celles de la descente là où il est vide. Une descente sans alignement fait sa ligne. Puis le tri : type, piste (sans piste en dernier), indicatif, fréquence, canal. */
function bcnLinesOf(list) {
  const rows = list.map(b => ({ t: b[0], cs: typeof b[1] === 'string' ? b[1] : '', fq: typeof b[2] === 'number' && b[2] > 0 ? b[2] : null, ch: typeof b[3] === 'number' && b[3] > 0 ? b[3] : null, rwy: typeof b[4] === 'string' ? b[4] : '' }));
  const used = new Set(), join = new Map(), orphan = new Set();
  rows.forEach((g, gi) => {
    const spec = BCN_GS[g.t];
    if (!spec) return;
    const cand = [];
    rows.forEach((r, i) => { if (r.t === spec[0] && !used.has(i) && r[spec[1]] !== null && r[spec[1]] === g[spec[1]]) cand.push(i); });
    let pick = g.rwy !== '' ? cand.find(i => rows[i].rwy === g.rwy) : undefined;
    if (pick === undefined && g.cs !== '') pick = cand.find(i => rows[i].cs === g.cs);
    if (pick === undefined) pick = cand[0];
    if (pick === undefined) orphan.add(gi);
    else { used.add(pick); join.set(pick, gi); }
  });
  const out = [];
  rows.forEach((r, i) => {
    if (BCN_GS[r.t]) { if (orphan.has(i)) out.push({ t: BCN_GS[r.t][2], cs: r.cs, fq: r.fq, ch: r.ch, rwy: r.rwy }); return; }
    if (BCN_LOC[r.t]) {
      const g = join.has(i) ? rows[join.get(i)] : null, fill = (a, b, empty) => a === empty && g ? b : a;
      out.push({ t: BCN_LOC[r.t], cs: fill(r.cs, g && g.cs, ''), fq: fill(r.fq, g && g.fq, null), ch: fill(r.ch, g && g.ch, null), rwy: fill(r.rwy, g && g.rwy, '') });
      return;
    }
    out.push({ t: r.t, cs: r.cs, fq: r.fq, ch: r.ch, rwy: r.rwy });
  });
  const cmpS = (a, b, last) => a === b ? 0 : (last && a === '' ? 1 : (last && b === '' ? -1 : (a < b ? -1 : 1)));
  const cmpN = (a, b) => a === b ? 0 : (a === null ? 1 : (b === null ? -1 : a - b));
  return out.sort((a, b) => (BCN_ORDER.indexOf(a.t) - BCN_ORDER.indexOf(b.t)) || cmpS(a.rwy, b.rwy, true) || cmpS(a.cs, b.cs, false) || cmpN(a.fq, b.fq) || cmpN(a.ch, b.ch));
}
/* Une fréquence de balise (Hz) : sous 3 MHz en kHz, sans zéro inutile (« 365 kHz », « 346.5 kHz ») ; au-dessus en MHz, deux décimales (« 109.70 ») ; le point décimal dans les deux langues */
function bcnFreq(hz) { return hz < 3e6 ? String(+(hz / 1000).toFixed(3)) + ' kHz' : (hz / 1e6).toFixed(2); }
/* La valeur d'une ligne : TACAN, RSBN, PRMG le canal seul (à défaut la fréquence) ; NDB et ILS la fréquence seule ; VOR, VOR/DME, DME, VORTAC la fréquence et le canal s'il y en a un ; « — » sans rien */
function bcnValue(l) {
  const f = l.fq !== null ? bcnFreq(l.fq) : '', c = l.ch !== null ? String(l.ch) : '';
  if (['TACAN', 'AIRPORT_TACAN', 'RSBN', 'PRMG'].indexOf(l.t) >= 0) return c || f || '—';
  if (['VOR', 'VOR_DME', 'DME', 'VORTAC'].indexOf(l.t) >= 0) return f && c ? f + ' · ' + c : (f || c || '—');
  return f || '—';
}
/* Le type affiché */
function bcnType(k) {
  if (k === 'HOMER' || k === 'AIRPORT_HOMER' || k === 'AIRPORT_HOMER_WITH_MARKER') return t('dc.bt.ndb');
  if (k === 'ILS_FAR_HOMER') return t('dc.bt.far');
  if (k === 'ILS_NEAR_HOMER') return t('dc.bt.near');
  if (k === 'AIRPORT_TACAN') return 'TACAN';
  if (k === 'VOR_DME') return 'VOR/DME';
  return k;
}
/* Les lignes du bloc d'une carte : les rangées Terrains dans leur ordre dont le nom est un aérodrome du théâtre qui a des balises, chacun une fois, sous son premier rôle ;
   chaque ligne : fi (la rangée Terrains), role (texte), name, type, cs, value, rwy (textes), puis la ligne brute. Aucune sur un théâtre sans balises connues. */
function dgBeaconLines(c) {
  const th = dgTheatre(), table = Object.prototype.hasOwnProperty.call(AIRFIELD_BEACONS, th) ? AIRFIELD_BEACONS[th] : null;
  const out = [], seen = [];
  if (!table) return out;
  c.fields.forEach((f, fi) => {
    const row = f ? afFind(f.name) : null;
    if (!row || !Object.prototype.hasOwnProperty.call(table, row[0]) || seen.indexOf(row[0]) >= 0) return;
    seen.push(row[0]);
    const role = ['dep', 'arr', 'alt'].indexOf(f.role) >= 0 ? t('dc.role.' + f.role) : '';
    bcnLinesOf(table[row[0]]).forEach(l => out.push({ fi: fi, role: role, name: row[0], type: bcnType(l.t), cs: l.cs, value: bcnValue(l), rwy: l.rwy, raw: l }));
  });
  return out;
}
/* Les sens d'un aérodrome : ses pistes du jeu, dans l'ordre, éclatées en sens (« 04R/22L » → 04R, 22L), sans doublon ; aucun pour un aérodrome sans piste */
function afEnds(row) {
  const out = [];
  row[3].forEach(p => String(p).split('/').forEach(x => { x = x.trim(); if (x !== '' && out.indexOf(x) === -1) out.push(x); }));
  return out;
}
/* La direction du vent (degrés) de la boîte Météo, ou -1 : trois chiffres, une barre et une vitesse non nulle (« 180/10 », « 250/12G20 ») ; vitesse nulle, VRB/…, calme, vide ou autre : pas de vent lisible */
function afWindDir(w) {
  const m = /^(\d{3})\/(\d+)/.exec(str(w).trim());
  return m && parseInt(m[2], 10) > 0 ? parseInt(m[1], 10) : -1;
}
/* Le vent de la boîte Météo comme { dir, spd } (degrés, nœuds, sans rafales), ou null : mêmes règles qu'afWindDir (vitesse nulle, VRB/…, calme, vide ou autre : pas de vent lisible) */
function afWindVec(w) {
  const m = /^(\d{3})\/(\d+)/.exec(str(w).trim()), spd = m ? parseInt(m[2], 10) : 0;
  return m && spd > 0 ? { dir: parseInt(m[1], 10), spd: spd } : null;
}
/* La règle de la piste et du vent, une seule fois : pour chaque sens de l'aérodrome (rangée des faits row) qui a un numéro, la composante de face du vent moyen (kt) sur son cap vrai
   (numéro × 10° + déclinaison du DG à l'aérodrome, pour l'année des caps de la carte c) et sa composante arrière arrondie au kt ; rec est le sens à la plus forte composante de face, le premier à égalité.
   Rend null sans vent lisible ou sans sens à numéro : ni repère ni avertissement. Tout se calcule à l'affichage, rien n'est écrit dans l'état. */
function afRwyModel(row, c) {
  const w = afWindVec(c.weather.wind), ends = row ? afEnds(row) : [];
  if (!w || !ends.length) return null;
  const decl = magVar(row[1], row[2], dgNavYear(c).y), list = [];
  ends.forEach(e => {
    const n = /^\d+/.exec(e);
    if (!n) return;
    const head = w.spd * Math.cos((w.dir - (parseInt(n[0], 10) * 10 + decl)) * Math.PI / 180);
    list.push({ end: e, head: head, tail: Math.round(-head) });
  });
  if (!list.length) return null;
  let rec = list[0];
  list.forEach(x => { if (x.head > rec.head) rec = x; });
  return { ends: list, rec: rec.end, get: e => list.find(x => x.end === e) || null };
}
/* Le sens proposé : la « recommandée » de la règle ; sans vent lisible, le premier sens ; '' sans sens */
function afPickEnd(row, c) {
  const ends = afEnds(row);
  if (!ends.length) return '';
  const m = afRwyModel(row, c);
  return m ? m.rec : ends[0];
}
/* Le texte d'une option de sens : le sens et son repère (« recommandée », « vent arrière »), le sens seul sinon ; la valeur de l'option reste le sens */
function afRwyLabel(e, m) {
  const x = m ? m.get(e) : null;
  if (!x) return e;
  if (e === m.rec) return e + ' · ' + t('f.rwy.rec');
  return x.tail >= 1 ? e + ' · ' + t('f.rwy.tail') : e;
}
/* L'avertissement sous la rangée : le sens choisi (liste, ou champ libre s'il est un sens de l'aérodrome) a une composante arrière arrondie d'au moins 1 kt ; '' sinon (nom libre, aérodrome sans sens, valeur qui n'est pas un sens) */
function afWarnText(f, c) {
  const hit = AF_UI.other.has(f) ? null : afFind(f.name);
  if (!hit) return '';
  const m = afRwyModel(hit, c), x = m ? m.get(str(f.runway).trim()) : null;       /* le sens saisi se reconnaît sans espaces de tête ni de fin ; la valeur gardée ne change pas */
  if (!x || x.tail < 1) return '';
  return t(x.end === m.rec ? 'f.rwy.warn1' : 'f.rwy.warn', { n: x.tail, rwy: x.end, best: m.rec });
}
function afWarnHtml(f, i) { const w = afWarnText(f, curCard()); return w ? '<div class="ui-note ui-avert" role="status" data-afwarn="' + i + '">' + esc(w) + '</div>' : ''; }
/* Repères et avertissement des rangées suivent le vent, la date, le théâtre, le nom et le sens, sur place (sans refaire l'éditeur : le curseur reste) ; seul l'affichage change, jamais fields[i].runway */
function afRwySync() {
  const c = curCard(), ed = document.getElementById('editor');
  if (!c || !ed) return;
  ed.querySelectorAll('[data-rwcell]').forEach(cell => {
    const sel = cell.querySelector('select[data-afr]'), inp = cell.querySelector('[data-path$=".runway"]');
    const key = sel ? sel.dataset.afr : (inp && /^fields\.(\d+)\.runway$/.exec(inp.dataset.path) ? /^fields\.(\d+)\.runway$/.exec(inp.dataset.path)[1] : '');
    const i = parseInt(key, 10), f = c.fields[i], li = cell.closest('.li');
    if (!f || !li) return;
    if (sel) {
      const hit = AF_UI.other.has(f) ? null : afFind(f.name), m = hit ? afRwyModel(hit, c) : null;
      let ch = false;
      Array.prototype.forEach.call(sel.options, o => {
        if (o.value === '' || o.value === '@other') return;
        const lab = afRwyLabel(o.value, m);
        if (o.textContent !== lab) { o.textContent = lab; ch = true; }
      });
      if (ch) { const tb = TBM.map.get(sel); if (tb) tbmSync(tb); }
    }
    const w = afWarnText(f, c), old = li.querySelector('[data-afwarn]');       /* une rangée sans liste des sens (nom libre, vide, aérodrome sans sens) n'a aucune note */
    if (old && (!w || old.textContent !== w)) old.remove();
    if (w && !li.querySelector('[data-afwarn]')) {
      const grid = cell.closest('.li-grid');
      if (grid) grid.insertAdjacentHTML('afterend', afWarnHtml(f, i));
    }
  });
}
/* Ce que le jeu donne pour un aérodrome (rangée des faits du théâtre du document) : l'OACI, la piste (le sens proposé face au vent de la carte) et la fréquence (MHz, comme la boîte Radio) ; '' quand le jeu n'a rien */
function afGame(row, c) { return { icao: afIcao(dgTheatre(), row[0]), rwy: afPickEnd(row, c), freq: row[4] ? dgFreqStr(afTowerHz(row[4], c) / 1e6) : '' }; }
/* Le nom se vide ou passe en champ libre : l'OACI, la piste et la fréquence se vident, saisies à la main comprises */
function afClearGame(f) { f.icao = ''; f.runway = ''; f.frequency = ''; }
/* Pose le nom de la rangée. Par défaut (un choix dans la liste) l'OACI, la piste et la fréquence prennent les valeurs du jeu et remplacent les précédentes, saisies à la main comprises ;
   avec only, seules les cases vides se remplissent (DEP et ARR de la route). Rend vrai si le nom est dans la liste. */
function afSetName(c, f, name, only) {
  f.name = name;
  const row = afFind(name);
  if (!row) return false;
  const g = afGame(row, c);
  if (!only || !hasText(f.icao)) f.icao = g.icao;
  if (!only || !hasText(f.runway)) f.runway = g.rwy;
  if (!only || !hasText(f.frequency)) f.frequency = g.freq;
  return true;
}
/* Distance (m) entre deux points lat/lon (haversine, rayon moyen de la Terre) */
function afDist(a, b, c, d) {
  const r = Math.PI / 180, p = (c - a) * r, q = (d - b) * r;
  const x = Math.sin(p / 2) * Math.sin(p / 2) + Math.cos(a * r) * Math.cos(c * r) * Math.sin(q / 2) * Math.sin(q / 2);
  return 12742000 * Math.asin(Math.min(1, Math.sqrt(x)));
}
/* L'aérodrome le plus proche d'un point dans un théâtre, à AF_ROUTE_M au plus : sa rangée des faits, ou null */
function afNearest(th, lat, lon) {
  let best = null, bd = Infinity;
  afRows(th).forEach(r => { const d = afDist(lat, lon, r[1], r[2]); if (d < bd) { bd = d; best = r; } });
  return best && bd <= AF_ROUTE_M ? best : null;
}
/* DEP et ARR pris de la route du groupe (les points en coordonnées DCS dans la fiche partagée). Appelée à chaque lecture de la fiche (gsApplyAll, par dgApplyGroup) : elle ne change que la carte,
   jamais la fiche, donc l'écriture d'une carte ne relance rien. Elle agit à l'ouverture et quand les aérodromes de la route changent (la signature, par carte), pas à chaque lecture :
   une rangée que l'utilisateur retire pendant la séance ne revient pas à la lecture suivante. Elle n'agit que si la fiche est du théâtre du document (les points sont dans ses coordonnées). */
function afRouteFill(c, f) {
  const th = DGG.theatre;
  if (th !== dgTheatre() || !afRows(th).length || !Object.prototype.hasOwnProperty.call(TM_PARAMS, th) || !gsIsObj(f.route)) return;
  const src = f.route.points, list = Array.isArray(src) ? src : (gsIsObj(src) ? Object.keys(src).filter(k => /^\d+$/.test(k)).sort((a, b) => a - b).map(k => src[k]) : []);
  const pts = list.filter(p => gsIsObj(p) && typeof p.x === 'number' && typeof p.y === 'number' && isFinite(p.x) && isFinite(p.y));
  if (!pts.length) return;
  const ends = [pts[0], pts[pts.length - 1]].map(p => { const ll = dcsToLl(th, p.x, p.y); return afNearest(th, ll.lat, ll.lon); });
  const sig = th + '|' + ends.map(r => r ? r[0] : '').join('|');
  if (AF_UI.sig.get(c) === sig) return;
  AF_UI.sig.set(c, sig);
  [['dep', ends[0]], ['arr', ends[1]]].forEach(e => {
    const role = e[0], r = e[1];
    if (!r) return;
    let row = c.fields.find(x => x.role === role);
    if (row) { if (hasText(row.name)) return; }
    else {
      if (c.fields.length >= LIMITS.fields) return;
      row = { role: role, icao: '', name: '', runway: '', frequency: '' };
      c.fields.splice(role === 'arr' ? c.fields.map(x => x.role).lastIndexOf('dep') + 1 : 0, 0, row);       /* DEP en tête, ARR juste après DEP */
    }
    afSetName(c, row, r[0], true);
  });
}

/* Après l'import d'un briefing : les rangées dont le nom est dans la liste du théâtre prennent l'OACI, la piste (le sens proposé) et la fréquence du jeu si leur case est vide ; une piste venue du briefing reste */
function afFillRows(c) {
  c.fields.forEach(f => {
    const row = afFind(f.name);
    if (!row) return;
    const g = afGame(row, c);
    if (!hasText(f.icao)) f.icao = g.icao;
    if (!hasText(f.runway)) f.runway = g.rwy;
    if (!hasText(f.frequency)) f.frequency = g.freq;
  });
}

/* Le champ Nom d'une rangée : la liste du thème (les aérodromes du théâtre du document, avec une recherche) et « Autre… » qui ouvre un champ libre ; un nom hors liste s'affiche dans le champ libre */
function afFreeInput(i, f) {
  return '<input type="text" class="af-free" data-path="fields.' + i + '.name" value="' + esc(f.name) + '"' + phAttr('fields.' + i + '.name') + ' autocomplete="off">';
}
function afNameHtml(f, i) {
  const hit = afFind(f.name);
  const other = AF_UI.other.has(f) || (hasText(f.name) && !hit);
  const cur = other ? '@other' : (hit ? hit[0] : '');
  const opt = (v, l, x) => '<option value="' + esc(v) + '"' + (v === cur ? ' selected' : '') + (x || '') + '>' + esc(l) + '</option>';
  let o = opt('', t('f.field.pick'));
  afRows(dgTheatre()).forEach(r => { o += opt(r[0], r[0]); });
  o += opt('@other', t('f.field.other'), ' data-keep');
  return '<div class="ed-field"><label>' + esc(t('f.field.name')) + '</label><select data-af="' + i + '" data-search data-search-empty="' + esc(t('f.noaf')) + '">' + o + '</select>' + (other ? afFreeInput(i, f) : '') + '</div>';
}
/* La case Piste d'une rangée : quand le nom est un aérodrome de la liste (champ libre du nom fermé) qui a au moins un sens, une liste (la liste du thème, comme le nom) de ses sens puis « Autre… » qui ouvre un champ libre ;
   une valeur qui n'est pas un sens de l'aérodrome (ancien document, saisie) s'affiche, intacte, dans le champ libre. Nom libre ou aérodrome sans piste : un champ texte. La valeur reste du texte dans fields[i].runway. */
function afRwyFreeInput(i, f) {
  return '<input type="text" class="af-free" data-path="fields.' + i + '.runway" value="' + esc(f.runway) + '"' + phAttr('fields.' + i + '.runway') + ' autocomplete="off">';
}
function afRwyHtml(f, i) {
  const hit = AF_UI.other.has(f) ? null : afFind(f.name), ends = hit ? afEnds(hit) : [];
  if (!ends.length) return fInput('f.field.runway', 'fields.' + i + '.runway', f.runway).replace('class="ed-field"', 'class="ed-field" data-rwcell');
  const cur = AF_UI.otherR.has(f) ? '@other' : (ends.indexOf(f.runway) !== -1 ? f.runway : (hasText(f.runway) ? '@other' : ''));       /* le champ libre ouvert le reste au redessin, comme pour le nom */
  const other = cur === '@other';
  const opt = (v, l, x) => '<option value="' + esc(v) + '"' + (v === cur ? ' selected' : '') + (x || '') + '>' + esc(l) + '</option>';
  let o = cur === '' ? opt('', t('f.field.pick')) : '';
  const m = afRwyModel(hit, curCard());
  ends.forEach(e => { o += opt(e, afRwyLabel(e, m)); });
  o += opt('@other', t('f.field.other'), ' data-keep');
  return '<div class="ed-field" data-rwcell><label>' + esc(t('f.field.runway')) + '</label><select data-afr="' + i + '" data-search data-search-empty="' + esc(t('f.norwy')) + '">' + o + '</select>' + (other ? afRwyFreeInput(i, f) : '') + '</div>';
}
/* Redessine la case Piste de la rangée (le nom ou la liste des sens a changé) */
function afRwyRefresh(li, f, i) {
  const cell = li && li.querySelector('[data-rwcell]');
  if (cell) cell.outerHTML = afRwyHtml(f, i);
}
/* Un choix dans la liste (le <select> reçoit input puis change : le second ne change plus rien) */
function onAfName(el) {
  const c = curCard(), i = parseInt(el.dataset.af, 10), f = c.fields[i];
  if (!f) return;
  const li = el.closest('.li'), v = el.value;
  const sync = () => { if (li) ['icao', 'frequency'].forEach(key => { const x = li.querySelector('[data-path="fields.' + i + '.' + key + '"]'); if (x && x.value !== f[key]) x.value = f[key]; }); };
  AF_UI.otherR.delete(f);
  if (v === '@other') {
    AF_UI.other.add(f);
    afClearGame(f);       /* « Autre… » vide l'OACI, la piste et la fréquence, saisies à la main comprises */
    afRwyRefresh(li, f, i);
    sync();
    if (li && !li.querySelector('.af-free[data-path$=".name"]')) {
      el.parentNode.insertAdjacentHTML('beforeend', afFreeInput(i, f));
      const fr = li.querySelector('.af-free[data-path$=".name"]');
      if (fr) fr.focus();
    }
    touch();
    return;
  }
  AF_UI.other.delete(f);
  if (v === '') { afClearGame(f); f.name = ''; }
  else afSetName(c, f, v);
  if (li) {
    const fr = li.querySelector('.af-free[data-path$=".name"]');
    if (fr) fr.remove();
    afRwyRefresh(li, f, i);
    sync();
  }
  touch();
}
/* Un choix dans la liste des sens : un sens remplace la piste ; « Autre… » ouvre le champ libre, la valeur présente y reste */
function onAfRwy(el) {
  const c = curCard(), i = parseInt(el.dataset.afr, 10), f = c.fields[i];
  if (!f) return;
  const li = el.closest('.li'), v = el.value;
  if (v === '@other') {
    AF_UI.otherR.add(f);
    if (li && !li.querySelector('.af-free[data-path$=".runway"]')) {
      el.parentNode.insertAdjacentHTML('beforeend', afRwyFreeInput(i, f));
      const fr = li.querySelector('.af-free[data-path$=".runway"]');
      if (fr) fr.focus();
    }
    touch();
    return;
  }
  AF_UI.otherR.delete(f);
  f.runway = v;
  if (li) { const fr = li.querySelector('.af-free[data-path$=".runway"]'); if (fr) fr.remove(); }
  touch();
}

/* Le message d'une fréquence refusée, sous la ligne du canal (et le champ marqué) ; '' l'efface */
function dgFreqMsg(el, msg) {
  const row = el.closest('.rc-row');
  el.classList.toggle('bad', !!msg);
  if (!row) return;
  let m = row.querySelector('.rc-msg');
  if (!msg) { if (m) m.remove(); return; }
  if (!m) { m = document.createElement('div'); m.className = 'rc-msg'; m.setAttribute('role', 'alert'); row.querySelector('.rc-top').after(m); }
  m.textContent = msg;
}
/* Une fréquence saisie s'écrit dans toutes les unités de ce type, selon la règle du Flight Configurator : la virgule vaut un point, une valeur non numérique ou hors de la bande
   du poste n'est pas écrite (le champ le dit et revient à la fiche), un champ vidé efface la fréquence. Si elle efface une différence entre les unités, une confirmation le dit avant (D9).
   La fiche est relue ici : ni les unités ni les valeurs comparées ne viennent d'un état périmé. */
function dgSameFreq(a, b) {
  const x = dgParseFreq(a), y = dgParseFreq(b);
  if (x.empty || y.empty) return !!x.empty && !!y.empty;
  return x.v !== undefined && y.v !== undefined && Math.abs(x.v - y.v) < 1e-9;
}
function dgSetFreq(c, key, el) {
  const g = gsRead(), f = g ? g.flights.find(x => x.fcId === c.gsId) : null, parts = key.split('|');
  if (!f || parts.length !== 3) return;
  const ty = parts[0], r = parts[1], ch = parts[2], us = dgUnits(f), idx = [];
  us.forEach((u, i) => { if (u.type === ty) idx.push(i); });
  if (!idx.length) return;
  const olds = idx.map(i => dgFreq(us[i], r, ch)), free = dgPostFree(ty, r), cock = free ? Number(ch) : radioCockpitChannel(ty, Number(r), Number(ch));
  /* la valeur est revenue à celle qu'avait le champ à l'entrée : rien ne s'écrit, aucune confirmation (que le canal diffère ou non) ; le champ montre ce que la fiche porte à cet instant (changée entre-temps ailleurs comprise) et sa base suit */
  if (el._dgBase !== undefined && dgSameFreq(el.value, el._dgBase)) { el.value = olds[0]; el._dgBase = olds[0]; dgFreqMsg(el, ''); return; }
  const p = dgParseFreq(el.value);
  let msg = '';
  if (p.nan) msg = t(free ? 'rad.err.nan.f' : 'rad.err.nan', { 0: cock, 1: el.value.trim() });
  else if (p.v !== undefined && !radioInBand(radioBand(ty, Number(r)), p.v)) msg = t(free ? 'rad.err.range.f' : 'rad.err.range', { 0: cock, 1: dgFmtMHz(p.v), 2: dgBandText(ty, r) });
  if (msg) { el.value = olds[0]; el._dgBase = olds[0]; dgFreqMsg(el, msg); return; }       /* refusée : rien n'est écrit, le champ revient à la fiche */
  const val = p.empty ? '' : (/\.\d{4,}$/.test(p.x) ? p.x : dgFreqStr(p.v));
  dgFreqMsg(el, '');
  if (olds.some(v => v !== olds[0])) {
    const fi = dgFlightPos(f.fcId);
    const list = idx.map((i, k) => dgUnitLabel(f, fi, i) + ' : ' + (olds[k] || '—')).join(' · ');
    const vars = { list: list, freq: val || '—', n: idx.length, type: dgTypeLabel(ty) }, k = free ? 'rt.align.confirm.f' : 'rt.align.confirm';
    askConfirm({ title: t('rt.align.confirm.title', vars), text: t(k + '.text', vars), verb: t('ui.verb.write') }).then(ok => {
      if (!ok) { el.value = olds[0]; el._dgBase = olds[0]; return; }       /* refusé : le champ revient à ce que la fiche porte, rien n'est écrit */
      dgFreqWrite(c, key, el, idx, r, ch, val);
    });
    return;
  }
  dgFreqWrite(c, key, el, idx, r, ch, val);
}
function dgFreqWrite(c, key, el, idx, r, ch, val) {
  el.value = val; el._dgBase = val;
  dgPut(c.gsId, nf => { const nus = dgUnitsOf(nf); idx.forEach(i => { const u = nus[i]; if (!u) return; if (!gsIsObj(u.radios)) u.radios = {}; if (!gsIsObj(u.radios[r])) u.radios[r] = {}; u.radios[r][ch] = val; }); });
  const row = document.querySelector('#editor [data-rc="' + key.replace(/"/g, '') + '"]'), v = row ? row.querySelector('.rc-var') : null;
  if (v) v.remove();
  renderPreview();
  dgRefreshIfStale();
}

/* ----- Radios : un encadré par type d'appareil du groupe ----- */
function dgFreq(u, r, c) { return gsIsObj(u.radios) && gsIsObj(u.radios[r]) && u.radios[r][c] !== undefined ? dgStr(u.radios[r][c]).trim() : ''; }
/* [{ type, units: [rang], posts: [{ r, name, rows: [{ c, cock, freq, varies, vals }] }] }] ; la fréquence d'un canal est celle de la première unité du type ; un poste non pré-réglé (le poste HF des
   hélicoptères) a des fréquences, sans numéro de canal : cock vaut '' */
function dgRadioModel(f) {
  const us = dgUnits(f), types = [];
  us.forEach(u => { const ty = dgStr(u.type); if (ty && types.indexOf(ty) < 0) types.push(ty); });
  return types.map(ty => {
    const idx = [];
    us.forEach((u, i) => { if (u.type === ty) idx.push(i); });
    const posts = radioPostsOf(ty).map(r => {
      const rows = [], free = dgPostFree(ty, r);
      for (let c = 1; c <= radioSlotsOf(ty, r); c++) {
        const vals = idx.map(i => dgFreq(us[i], r, c)), first = vals[0] || '';
        rows.push({ c: c, cock: free ? '' : radioCockpitChannel(ty, r, c), freq: first, varies: vals.some(v => v !== first), vals: vals });
      }
      return { r: r, name: radioPostLabel(ty, r) || 'R' + r, rows: rows };
    });
    return { type: ty, units: idx, posts: posts };
  });
}
function dgRsKey(ty, r, c) { return ty + '|' + r + '|' + c; }
/* Les canaux à imprimer d'une carte : ceux du groupe de la fiche (radioPrint) quand la carte est liée ; sinon la copie de la carte (radioSel : une carte libre, une carte devenue libre, ou le groupe qui n'a pas encore radioPrint) */
const DG_TYP = new WeakMap();       /* la saisie en cours (pas encore écrite) du nom ou de la modulation d'un canal d'une carte liée : { key, k, v } ; l'aperçu la montre, la fiche l'a au « change » */
const DG_TYPP = { c: null, key: '', k: '', v: '', timer: 0 };       /* la saisie en attente d'écriture : une seule à la fois (un autre champ la fait écrire d’abord) */
/* Une saisie montrée est une saisie écrite : le nom ou la modulation d'un canal d'une carte liée s'écrit dans la fiche 400 ms après la dernière frappe (une écriture par rafale), et tout de suite au « change », à la sortie du champ,
   avant tout redessin, à pagehide, quand la page est cachée et quand le shell masque le module (la page n'a plus de taille). Rend vrai si la fiche a été écrite. */
function dgTypFlush() {
  clearTimeout(DG_TYPP.timer); DG_TYPP.timer = 0;
  const c = DG_TYPP.c;
  if (!c) return false;
  const key = DG_TYPP.key, k = DG_TYPP.k, v = DG_TYPP.v, id = c.gsId;
  DG_TYPP.c = null;
  DG_TYP.delete(c);
  if (!id) return false;
  const ok = dgPut(id, nf => { const o = gsIsObj(nf.radioPrint) ? nf.radioPrint : gsPrintNorm(c.radioSel); const cur = gsIsObj(o[key]) ? o[key] : { on: false, label: '', mod: '' }; cur[k] = v; o[key] = cur; nf.radioPrint = o; });
  if (ok) touch();
  return ok;
}
function dgTypNote(c, key, k, v) {
  if (DG_TYPP.c && (DG_TYPP.c !== c || DG_TYPP.key !== key || DG_TYPP.k !== k)) dgTypFlush();
  DG_TYP.set(c, { key: key, k: k, v: v });
  DG_TYPP.c = c; DG_TYPP.key = key; DG_TYPP.k = k; DG_TYPP.v = v;
  clearTimeout(DG_TYPP.timer);
  DG_TYPP.timer = setTimeout(dgTypFlush, 400);
}
function dgPrintOf(c) {
  const f = dgFlightOf(c), base = f && gsIsObj(f.radioPrint) ? f.radioPrint : (gsIsObj(c.radioSel) ? c.radioSel : {}), ty = DG_TYP.get(c);
  if (!ty || !f) return base;
  const o = gsPrintNorm(base), e = o[ty.key] || { on: false, label: '', mod: '' };
  e[ty.k] = ty.v; o[ty.key] = e;
  return o;
}
function dgRs(c, key) { const src = dgPrintOf(c), o = gsIsObj(src[key]) ? src[key] : null; return { on: !!(o && o.on), label: o ? str(o.label) : '', mod: o ? str(o.mod) : '' }; }
function dgRowShown(row) { return row.vals.some(v => v !== ''); }
/* Les encadrés de la carte : les types qui ont au moins un canal coché ; [{ title, posts: [{ name, ch: [{ channel, label, frequency, modulation }] }] }] */
function dgRadioBoxes(c) {
  const f = dgFlightOf(c);
  return dgBoxesOf(c, f ? dgRadioModel(f) : dgFrozenModel(c));
}
function dgBoxesOf(c, model) {
  const out = [];
  model.forEach(m => {
    const posts = [];
    m.posts.forEach(p => {
      const ch = [];
      p.rows.forEach(row => {
        const key = dgRsKey(m.type, p.r, row.c), s = dgRs(c, key);
        if (s.on) ch.push(dgPostFree(m.type, p.r) ? { channel: '', nochan: true, label: s.label, frequency: row.freq, modulation: s.mod, key: key } : { channel: row.cock, label: s.label, frequency: row.freq, modulation: s.mod, key: key });       /* key : la clé du canal (dgRsKey), pour la saisie sur la datacard */
      });
      if (ch.length) posts.push({ name: p.name, ch: ch });
    });
    if (posts.length) out.push({ title: uiCartes() ? dgBt('rt.title', { type: dgTypeLabel(m.type) }) : t('rt.title', { type: dgTypeLabel(m.type).toUpperCase() }), posts: posts });       /* Salle des cartes : le type d'appareil tel que l'outil le nomme */
  });
  return out;
}

/* ----- Emport : un tableau par emport distinct, sans dessin ; les intitulés sont ceux du Flight Configurator ----- */
/* L'intitulé d'un point comme le Flight Configurator l'affiche (weaponLabel, puis « (hors table) » si l'arme n'est pas permise à ce pylône) : payload_block.py est le même bloc */
function dgPylonLabel(type, n, clsid) {
  const nm = payloadWeaponName(clsid), side = nm ? payloadWeaponSide(type, clsid) : '';
  const lab = (nm ? (side ? nm + ' ' + t(side === 'L' ? 'w.left' : 'w.right') : nm) : '') || clsid;
  const p = (payloadPylons(type) || []).find(x => String(x.n) === String(n));
  return (p && p.allowed.indexOf(clsid) >= 0) ? lab : lab + ' ' + t('cmp.offTable');
}
function dgLoadRows(type, lo) {
  const py = gsIsObj(lo.pylons) ? lo.pylons : {};
  return Object.keys(py).filter(k => /^\d+$/.test(k) && gsIsObj(py[k]) && typeof py[k].CLSID === 'string' && py[k].CLSID !== '').sort((a, b) => Number(a) - Number(b)).map(k => ({ n: k, lab: stationLabel(type, k), name: dgPylonLabel(type, k, py[k].CLSID), clsid: py[k].CLSID }));
}
/* { groups: [{ names, rows, type, lo }], none: [noms], raw: [noms] } : les unités au même emport (même type, mêmes points chargés) partagent un tableau */
function dgLoadGroups(f) {
  const us = dgUnits(f), groups = [], none = [], raw = [];
  us.forEach((u, i) => {
    const lo = gsIsObj(u.loadout) && gsIsObj(u.loadout.pylons) ? u.loadout : null;
    const rows = lo ? dgLoadRows(dgStr(u.type), lo) : [];
    if (!rows.length) { (gsIsObj(u.payloadIn) && !lo ? raw : none).push(i); return; }
    const key = dgStr(u.type) + '\u0001' + JSON.stringify(rows.map(r => [r.n, r.name]));
    const g = groups.find(x => x.key === key);
    if (g) g.idx.push(i); else groups.push({ key: key, idx: [i], rows: rows, type: dgStr(u.type), lo: lo });
  });
  groups.forEach(g => { g.names = dgNames(f, g.idx); });
  return { groups: groups, none: dgNames(f, none), raw: dgNames(f, raw) };
}
function dgNames(f, idx) { const fi = dgFlightPos(f.fcId); return idx.map(i => dgUnitLabel(f, fi, i)); }
/* Ce que l'aperçu tire de la fiche pour les radios et l'emport, gardé dans la carte (c.frz) à chaque lecture de la fiche : quand le groupe disparaît ou que la carte
   est détachée, la carte libre qui en naît montre la même chose, en lecture seule. Rien qui dépende de la langue n'y est écrit : les libellés se refont à l'affichage. */
function dgFreeze(f, c) {
  /* un poste non pré-réglé (le poste HF des hélicoptères) n'entre dans la copie que s'il porte une fréquence ou un canal coché : une carte qui n'en a pas garde la même copie qu'avant */
  const radios = dgRadioModel(f).map(m => ({ type: m.type, posts: m.posts.filter(p => !dgPostFree(m.type, p.r) || p.rows.some(r => r.freq !== '' || dgRs(c, dgRsKey(m.type, p.r, r.c)).on)).map(p => ({ r: p.r, name: p.name, rows: p.rows.map(r => [r.c, r.cock, r.freq]) })) }));
  const g = dgLoadGroups(f);
  const loads = g.groups.map(x => ({ names: x.names, type: x.type, lo: { key: dgStr(x.lo.key), label: dgStr(x.lo.label), from: dgStr(x.lo.from), modified: !!x.lo.modified }, rows: x.rows.map(r => [r.n, r.clsid]) }));
  const hasFreq = radios.some(m => m.posts.some(p => p.rows.some(r => r[2] !== '')));
  const fuel = dgFuelLots(f);       /* en kg, sans texte : la langue et l'unité de masse ne s'y écrivent pas */
  if (!(hasFreq || loads.length || g.raw.length || fuel.length)) return null;
  const z = { radios: hasFreq ? radios : [], loads: loads, raw: g.raw };
  if (fuel.length) z.fuel = fuel;
  return z;
}
/* ----- Carburant et poids : une valeur par lot d'appareils identiques -----
   Le carburant emporté et le poids au décollage de chaque unité d'un groupe : payloadTakeoff (payload_block.py), la même règle qu'au Flight Configurator, en kg ; les unités dont le couple (carburant, poids, incertain)
   est le même forment un lot, dans l'ordre des unités. Une unité sans type connu des tables n'en a pas ; un emport brut (payloadIn, pas encore lu par le Flight Configurator) non plus. Rien de cela ne se stocke dans c.fuel :
   une carte liée le calcule, une carte libre née d'une carte liée en garde les lots en kg (c.frz.fuel). L'unité de masse choisie et la langue ne changent que l'affichage.
   La règle est celle de l'éditeur de DCS : les obus du canon (au pourcentage de l'emport) et les options d'équipement de l'unité (props, ou addPropIn pas encore rangé par le Flight Configurator) comptent ; les leurres ne pèsent rien. */
function dgLoFuel(v) { const x = String(v == null ? '' : v).trim().replace(',', '.'); return /^-?\d+(\.\d+)?$/.test(x) ? Number(x) : undefined; }       /* le carburant de l'emport, lu comme le Flight Configurator (loNumber) */
function dgFuelLots(f) {
  const lots = [];
  dgUnits(f).forEach((u, i) => {
    const lo = gsIsObj(u.loadout) ? u.loadout : null;
    if (!lo && gsIsObj(u.payloadIn)) return;
    const w = payloadTakeoff(dgStr(u.type), lo ? dgLoFuel(lo.fuel) : undefined, lo && gsIsObj(lo.pylons) ? lo.pylons : {}, AIRCRAFT_MASSES, { gun: lo ? dgLoFuel(lo.gun) : undefined, props: gsIsObj(u.addPropIn) ? u.addPropIn : u.props });
    if (w.fuel === null && w.takeoff === null) return;
    const l = lots.find(x => x.fuel === w.fuel && x.weight === w.takeoff && x.unc === w.unknown);
    if (l) l.ranks.push(i + 1); else lots.push({ ranks: [i + 1], fuel: w.fuel, weight: w.takeoff, unc: w.unknown });
  });
  return lots;
}
/* Les rangs d'un lot : « 1-2 », « 1-2, 4 », « 1, 3 », « 3 » (une suite contiguë en plage, sinon des virgules) */
function dgRanks(r) {
  const out = [];
  let i = 0;
  while (i < r.length) {
    let j = i;
    while (j + 1 < r.length && r[j + 1] === r[j] + 1) j++;
    out.push(j > i ? r[i] + '-' + r[j] : String(r[i]));
    i = j + 1;
  }
  return out.join(', ');
}
/* Les lots d'une carte dont la case « Emport du Flight Configurator » est cochée : ceux de son groupe (carte liée) ou la copie figée (carte libre née d'une carte liée) ; null sinon : Carburant et Poids sont alors saisis (c.fuel) */
function dgFuelView(c) {
  if (!((c.gsId || dgFrozen(c)) && c.loadoutFc)) return null;
  const f = dgFlightOf(c);
  if (f) return dgFuelLots(f);
  const z = !c.gsId && gsIsObj(c.frz) ? c.frz : null;
  return z && Array.isArray(z.fuel) ? z.fuel : null;       /* une copie figée avant ce lot n'a pas de lots : la saisie manuelle */
}
const dgGroup = ds => ds.replace(/\B(?=(\d{3})+(?!\d))/g, CURRENT_LANG === 'fr' ? ' ' : ',');       /* le séparateur de milliers de la langue, comme cmpNum au Flight Configurator */
function dgMassCalc(kg) { return dgGroup(String(Math.round(payloadMassIn(kg, dgU.mass)))); }       /* une valeur calculée, en kg, affichée dans l'unité choisie : l'entier arrondi */
/* Une masse saisie qui est un nombre : sa valeur ; sinon null (un texte comme « plein » ne se convertit pas). La même lecture dans les deux langues : un séparateur (virgule, point, espace, espace fine)
   suivi d'exactement trois chiffres, en groupes, sépare des milliers (« 1,200 », « 1 200 », « 1.200 » valent 1200) ; sinon une seule virgule ou un seul point est la décimale (« 1,5 », « 12,25 »). */
function dgMassParse(v) {
  const s = String(v == null ? '' : v).trim();
  const g = s.match(/^([1-9]\d{0,2}(?:[,. \u00a0\u202f]\d{3})+)(?:[.,](\d+))?$/);
  if (g) return Number(g[1].replace(/\D/g, '') + (g[2] ? '.' + g[2] : ''));
  const d = s.match(/^(\d+)(?:[.,](\d+))?$/);
  return d ? Number(d[1] + (d[2] ? '.' + d[2] : '')) : null;
}
/* Une masse saisie, affichée à l'aperçu : un nombre arrondi à l'entier, au format de la langue (« 1 323 », « 1,323 »), un texte tel quel */
function dgMassShow(v) {
  const n = dgMassParse(v);
  return n === null ? String(v).trim() : dgGroup(String(Math.round(n)));
}
/* La conversion des masses saisies d'une carte (Carburant, Poids, JOKER, BINGO) de l'unité de la carte (c.units.mass) vers `to` : les nombres s'écrivent au dixième (sans « .0 » final), en chiffres et point décimal, pour que l'aller-retour ne dérive pas ; un texte reste tel quel.
   Une seule fonction pour tous les chemins : dgUnitsSet (le menu Affichage, la clé écrite ailleurs, l'ouverture), setDoc (l'exemple, une carte blanche, un fichier ouvert ou importé), dgFollowDocNow (le document relu). Rend vrai si une valeur a bougé. */
function dgMassConv(c, to) {
  const from = c.units && UNIT_CHOICES.mass.indexOf(c.units.mass) !== -1 ? c.units.mass : 'kg';
  if (from === to || !c.fuel) return false;
  let moved = false;
  ['amount', 'weight', 'joker', 'bingo'].forEach(k => {
    const n = dgMassParse(c.fuel[k]);
    if (n === null) return;
    c.fuel[k] = String(Math.round((from === 'kg' ? n / PAYLOAD_KG_PER_LB : n * PAYLOAD_KG_PER_LB) * 10) / 10);
    moved = true;
  });
  return moved;
}
/* c.frz relu (carte libre née d'une carte liée) : les encadrés radio, comme dgRadioModel les donne */
function dgFrozenModel(c) {
  const z = !c.gsId && gsIsObj(c.frz) ? c.frz : null;
  if (!z) return [];
  return (Array.isArray(z.radios) ? z.radios : []).map(m => ({ type: m.type, posts: m.posts.map(p => ({ r: p.r, name: p.name, rows: p.rows.map(r => ({ c: r[0], cock: r[1], freq: r[2], vals: [r[2]], varies: false })) })) }));
}
/* La vue de l'emport d'une carte : celle de la fiche (carte liée) ou la copie figée (carte libre née d'une carte liée) */
function dgLoadView(c) {
  const f = dgFlightOf(c);
  if (f) return dgLoadGroups(f);
  const z = !c.gsId && gsIsObj(c.frz) ? c.frz : null;
  if (!z) return { groups: [], none: [], raw: [] };
  return {
    groups: (Array.isArray(z.loads) ? z.loads : []).map(x => ({ names: x.names, rows: x.rows.map(r => ({ n: r[0], lab: stationLabel(x.type, r[0]), name: dgPylonLabel(x.type, r[0], r[1]) })), type: x.type })),
    none: [], raw: Array.isArray(z.raw) ? z.raw : []
  };
}
/* Une carte libre née d'une carte liée porte-t-elle une copie figée à montrer ? */
function dgFrozen(c) { return !c.gsId && gsIsObj(c.frz) && ((Array.isArray(c.frz.radios) && c.frz.radios.length) || (Array.isArray(c.frz.loads) && c.frz.loads.length) || (Array.isArray(c.frz.fuel) && c.frz.fuel.length) || (Array.isArray(c.frz.raw) && c.frz.raw.length)); }
/* le tableau de l'éditeur : une ligne par station (seule l'impression regroupe, dgLoadPrintTable) */
function dgLoadTable(rows, cls) {
  const sn = Math.max.apply(null, [0].concat(rows.map(r => r.lab.length)));       /* la colonne s'élargit au nom de station le plus long (un nom d'éditeur : « Left Inner », « Colour ») */
  return '<table class="' + cls + '"><colgroup><col style="width:' + Math.max(40, sn * 8 + 14) + 'px"><col></colgroup><thead><tr><th>' + esc(t('lo.h.n')) + '</th><th>' + esc(t('lo.h.load')) + '</th></tr></thead><tbody>' +
    rows.map(r => '<tr><td class="n">' + esc(r.lab) + '</td><td class="w">' + esc(r.name) + '</td></tr>').join('') + '</tbody></table>';
}
/* L'impression regroupe les stations d'un même groupe qui portent le même libellé en une ligne (le libellé reste celui du jeu) : la colonne N° dit les stations dans
   l'ordre croissant des numéros, par leur nom dans l'éditeur de DCS (stationLabel, sinon le numéro), séparées par « / », sans plage, un nom qui se répète une seule fois ; la ligne prend la place de sa plus petite station */
function dgStationText(ns) {
  return ns.slice().sort((x, y) => Number(x.n) - Number(y.n)).map(x => x.lab).filter((l, i, a) => a.indexOf(l) === i).join('/');
}
function dgLoadPrintRows(rows) {
  const by = new Map();
  rows.forEach(r => { const k = String(r.name); if (!by.has(k)) by.set(k, { name: r.name, ns: [] }); by.get(k).ns.push({ n: String(r.n), lab: r.lab }); });
  return Array.from(by.values()).map(x => ({ n: dgStationText(x.ns), name: x.name, min: Math.min.apply(null, x.ns.map(x => Number(x.n))) })).sort((a, b) => a.min - b.min);
}
function dgLoadPrintTable(rows) {
  return '<table class="dc-tab dc-lot"><thead><tr><th>' + esc(t('lo.h.n')) + '</th><th>' + esc(t('lo.h.load')) + '</th></tr></thead><tbody>' +
    dgLoadPrintRows(rows).map(r => '<tr><td class="n">' + esc(r.n) + '</td><td class="w">' + esc(r.name) + '</td></tr>').join('') + '</tbody></table>';
}
function dgLoadEditorHtml(c) {
  const g = dgLoadView(c);
  let h = '';
  g.groups.forEach(x => { h += '<div class="lo-grp"><div class="lo-t">' + esc(x.names.join(' · ')) + '</div>' + dgLoadTable(x.rows, 'lo-tab') + '</div>'; });
  if (!g.groups.length) h += '<div class="ui-note">' + esc(t('lo.empty')) + '</div>';
  if (g.groups.length && g.none.length) h += '<div class="ui-note">' + esc(t('lo.none', { names: g.none.join(', ') })) + '</div>';
  if (g.raw.length) h += '<div class="ui-bandeau err">' + esc(t('lo.raw', { names: g.raw.join(', ') })) + '</div>';
  return (c.gsId ? '' : '<div class="ui-note">' + esc(t('frz.note')) + '</div>') + h + (c.gsId ? '<div class="ui-note">' + esc(t('lo.fc.hint')) + '</div>' : '');
}
function dgLoadCardHtml(c) {
  const g = dgLoadView(c);
  const titled = g.groups.length > 1;       /* un seul tableau : aucun titre ; plusieurs : les noms des unités seuls */
  let h = g.groups.map(x => '<div class="dc-lo">' + (titled ? '<div class="dc-lo-t">' + esc(x.names.join(' · ').toUpperCase()) + '</div>' : '') + dgLoadPrintTable(x.rows) + '</div>').join('');
  if (g.raw.length) h += '<div class="dc-lo-n">' + esc(t('lo.raw', { names: g.raw.join(', ') })) + '</div>';
  return h;
}

/* ----- Éditeur d'une carte liée ----- */
function shLabel(key) { return esc(t(key)) + ' <span class="sh" title="' + esc(t('sh.tip')) + '">FC</span>'; }
function fShared(labelKey, inner) { return '<div class="ed-field"><label>' + shLabel(labelKey) + '</label>' + inner + '</div>'; }
/* La liste du type d'une unité de carte liée : « à choisir » en tête pour une unité sans type (que l'import commun produit pour un type inconnu, comme au Flight Configurator), puis deux groupes (Hélicoptères, Avions : l'ordre de DG_UNIT_TYPES)
   et une recherche ; chaque option porte le nom du type (gameAircraftName), sa valeur est le nom du .miz. */
function dgTypeSelect(gsKey, value) {
  const heli = GAME_AIRCRAFT_TYPES.helicopters, grp = (label, test) => '<optgroup label="' + esc(label) + '">' + DG_UNIT_TYPES.filter(test).map(ty => '<option value="' + esc(ty) + '"' + (ty === value ? ' selected' : '') + '>' + esc(dgTypeLabel(ty)) + '</option>').join('') + '</optgroup>';
  return '<select data-gs="' + gsKey + '" data-search data-search-empty="' + esc(t('u.type.none')) + '">' + (value === '' ? '<option value="" selected>' + esc(t('u.type.pick')) + '</option>' : '') +
    grp(t('ac.helis'), ty => heli.indexOf(ty) >= 0) + grp(t('ac.planes'), ty => heli.indexOf(ty) < 0) + '</select>';
}
function selShared(gsKey, value, options) {
  return '<select data-gs="' + gsKey + '">' + options.map(o => '<option value="' + esc(o[0]) + '"' + (o[0] === value ? ' selected' : '') + '>' + esc(o[1]) + '</option>').join('') + '</select>';
}
/* Le type d'une unité de carte libre : la liste des types du jeu, celle de la configuration Wing de HQ (GAME_AIRCRAFT_TYPES, groupes Hélicoptères et Avions,
   puis « Hors jeu de base » : « Autre type (mod)… » ouvre la saisie libre, et une valeur déjà saisie hors table s'y trouve, marquée). Rien n'est bloqué : le type reste un texte. */
function dgTypeOff(v) { return hasText(v) && !gameAircraftIsType(v); }
function dgFreeTypeField(c, i, x) {
  const cur = hasText(x.type) ? x.type : '', path = 'crew.' + i + '.type';
  if (DG_UI.other && DG_UI.other.c === c && DG_UI.other.i === i) {
    return '<div class="ed-field"><label>' + esc(t('f.crew.type')) + '</label><input type="text" data-path="' + path + '" data-dg-other="' + i + '" value="' + esc(dgTypeOff(cur) ? cur : '') + '"' + phAttr(path) + ' autocomplete="off" spellcheck="false" maxlength="60"></div>';
  }
  const grp = (label, names) => '<optgroup label="' + esc(label) + '">' + names.map(n => '<option value="' + esc(n) + '"' + (n === cur ? ' selected' : '') + '>' + esc(gameAircraftName(n)) + '</option>').join('') + '</optgroup>';
  const off = dgTypeOff(cur);
  return '<div class="ed-field"><label>' + esc(t('f.crew.type')) + '</label><select data-path="' + path + '" data-dg-type="' + i + '" data-search data-search-empty="' + esc(t('u.type.none')) + '">' +
    '<option value=""' + (cur === '' ? ' selected' : '') + '>' + esc(t('u.type.pick')) + '</option>' +
    grp(t('ac.helis'), GAME_AIRCRAFT_TYPES.helicopters) + grp(t('ac.planes'), GAME_AIRCRAFT_TYPES.planes) +
    '<optgroup label="' + esc(t('ac.mods')) + '">' + (off ? '<option value="' + esc(cur) + '" data-dg-mod selected>' + esc(cur) + '</option>' : '') +
    '<option value="__other__" data-keep>' + esc(t('ac.other')) + '</option></optgroup></select></div>';
}

/* La boîte « Groupe et équipage », la même pour une carte liée et une carte libre : le groupe (nom, coalition, appareil, nombre, tâche, menace), puis une ligne par unité
   (indicatif, type, n° de bord, pilote). Carte liée : nom, coalition, indicatif, type et n° de bord sont écrits dans le groupe de la fiche (pastille FC), appareil et nombre sont déduits ;
   carte libre : tout est saisi sur la carte, et la coalition n'existe pas (l'état d'une carte libre n'en porte pas). */
function groupBoxHtml(c) {
  const lk = !!c.gsId, f = lk ? dgFlightOf(c) : null;
  if (lk && !f) return '';
  const ro = (lk || deduceGroup(c) || partialGroup(c)) ? ' readonly title="' + esc(t('f.group.deduced')) + '"' : '';
  const coal = [['', t('coal.none')], ['blue', t('coal.blue')], ['red', t('coal.red')]];
  const thr = fSelect('f.threat', 'flight.threat', c.flight.threat, [['', t('thr.none')], ['low', t('thr.low')], ['moderate', t('thr.moderate')], ['high', t('thr.high')]]);
  const head = (!lk && c.gsGone ? '<div class="ui-bandeau err">' + esc(t('grp.gone')) + '</div>' : '') +
    '<div class="ed-field-row">' +
    (lk ? fShared('f.group.name', '<input type="text" data-gs="name" value="' + esc(dgStr(f.name)) + '" placeholder="' + esc(t('fl.name.ph')) + '" autocomplete="off" spellcheck="false">') + fShared('f.coalition', selShared('coalition', gsSide(f.coalition), coal))
      : fInput('f.group.name', 'flight.callsign', c.flight.callsign) + (c.gsGone && c.gsSide ? '<div class="ed-field"><label>' + esc(t('f.coalition')) + '</label><input type="text" value="' + esc(t('coal.' + c.gsSide)) + '" readonly tabindex="-1"></div>' : '<div class="ed-field"></div>')) + '</div>' +
    '<div class="ed-field-row">' + fInput('f.aircraft', 'flight.aircraft', dgAircraftShown(c), ro) +
    fInput('f.count', 'flight.count', c.flight.count == null ? '' : String(c.flight.count), ' inputmode="numeric"' + ro) + '</div>' +
    '<div class="ed-field-row">' + fInput('f.task', 'flight.task', c.flight.task) + thr + '</div>';
  if (!lk) {
    /* même ligne que celle d'une carte liée : Type · Indicatif, puis N° de bord · Pilote (l'ordre du Flight Configurator, sans nom ni livrée) ; ↑ ↓ × à droite, sur la rangée du premier champ */
    const frows = c.crew.map((x, i) =>
      '<div class="li li-u" data-list="crew" data-i="' + i + '"><div class="li-main">' +
      '<div class="li-uh"><span class="li-ut">' + esc(t('cr.unit', { n: i + 1 })) + '</span><span class="snap-tag cr-flag" data-dg-flag="' + i + '"' + (dgTypeOff(x.type) ? '' : ' hidden') + '>' + esc(t('ac.flag')) + '</span></div>' +
      '<div class="li-grid g2">' + dgFreeTypeField(c, i, x) + fInput('f.crew.callsign', 'crew.' + i + '.callsign', x.callsign) + '</div>' +
      '<div class="li-grid g2">' + fInput('f.crew.board', 'crew.' + i + '.board', x.board) + fInput('f.crew.pilot', 'crew.' + i + '.pilot', x.pilot) + '</div></div>' +
      '<div class="li-ctl">' +
      '<button type="button" class="ed-btn-icon neutral" data-act="up" data-list="crew" data-i="' + i + '"' + (i === 0 ? ' disabled' : '') + ' title="' + esc(t('li.up')) + '" aria-label="' + esc(t('li.up')) + '">↑</button>' +
      '<button type="button" class="ed-btn-icon neutral" data-act="down" data-list="crew" data-i="' + i + '"' + (i === c.crew.length - 1 ? ' disabled' : '') + ' title="' + esc(t('li.down')) + '" aria-label="' + esc(t('li.down')) + '">↓</button>' +
      '<button type="button" class="ed-btn-icon unit-x" data-act="remove" data-list="crew" data-i="' + i + '" title="' + esc(t('cr.remove')) + '" aria-label="' + esc(t('cr.remove')) + '">×</button></div></div>').join('');
    return head + '<div class="ed-list">' + frows + '</div>' +
      '<button type="button" class="ed-btn-add" data-act="add" data-list="crew"' + (c.crew.length >= LIMITS.crew ? ' disabled' : '') + '>' + esc(t('cr.add', { n: c.crew.length, max: LIMITS.crew })) + '</button>';
  }
  const units = dgUnits(f), fi = dgFlightPos(f.fcId);
  const rows = c.crew.map((x, i) => {
    const u = units[i] || {};
    return '<div class="li li-u" data-unit="' + i + '"><div class="li-main">' +
      '<div class="li-uh"><span class="li-ut">' + esc(t('cr.unit', { n: i + 1 })) + '</span><span class="snap-tag">' + esc(dgTypeLabel(dgStr(u.type))) + '</span></div>' +
      '<div class="li-grid g2">' +
      fShared('f.crew.type', dgTypeSelect('u.' + i + '.type', dgStr(u.type))) +
      fShared('f.crew.callsign', '<input type="text" data-gs="u.' + i + '.callsign" value="' + esc(dgCs(u.callsign)) + '" placeholder="' + esc(t('hint.default', { v: dgUnitDefault(f, fi, i) })) + '" autocomplete="off" spellcheck="false">') + '</div>' +
      '<div class="li-grid g2">' +
      fShared('f.crew.board', '<input type="text" data-gs="u.' + i + '.onboard" value="' + esc(dgStr(u.onboard)) + '" autocomplete="off" spellcheck="false">') +
      fInput('f.crew.pilot', 'crew.' + i + '.pilot', x.pilot) + '</div></div>' +
      '<div class="li-ctl"><button type="button" class="ed-btn-icon unit-x" data-gs-act="rm-unit" data-i="' + i + '"' + (units.length > 1 ? '' : ' disabled') + ' title="' + esc(t('cr.remove')) + '" aria-label="' + esc(t('cr.remove')) + '">×</button></div></div>';
  }).join('');
  return head + '<div class="ed-list">' + rows + '</div>' +
    '<button type="button" class="ed-btn-add" data-gs-act="add-unit"' + (units.length >= DG_MAX_UNITS ? ' disabled' : '') + '>' + esc(t('cr.add', { n: units.length, max: DG_MAX_UNITS })) + '</button>' +
    '<div class="ui-note">' + esc(t('cr.legend')) + '</div>';
}
function radioLinkedHtml(c) {
  const f = dgFlightOf(c);
  if (!f) return '';
  const model = dgRadioModel(f), fi = dgFlightPos(f.fcId);
  if (!model.length) return '<div class="ui-note">' + esc(t('rt.none')) + '</div>';
  return '<div class="ui-note">' + esc(t('rt.legend')) + '</div>' + model.map(m => {
    const names = m.units.map(i => dgUnitLabel(f, fi, i)).join(', ');
    const posts = m.posts.map(p => {
      const fk = m.type + '|' + p.r, all = !!DG_UI.free[fk];
      const nFree = p.rows.filter(r => !dgRowShown(r)).length;
      const rows = p.rows.filter(r => all || dgRowShown(r)).map(row => {
        const key = dgRsKey(m.type, p.r, row.c), s = dgRs(c, key);
        const tip = row.varies ? row.vals.map((v, k) => dgUnitLabel(f, fi, m.units[k]) + ' : ' + (v || '—')).join(' · ') : '';
        const nc = dgPostFree(m.type, p.r), bad = dgFreqIssue(m.type, p.r, row.c, row.freq);       /* une fréquence hors bande déjà dans la fiche est gardée et signalée */
        return '<div class="rc-row' + (nc ? ' nc' : '') + (s.on ? ' on' : '') + '" data-rc="' + esc(key) + '"><div class="rc-top">' + (nc ? '' : '<span class="rc-ch">' + esc(t('rt.ch', { n: row.cock })) + '</span>') +
          '<div class="ed-field rc-freq"><input type="text" inputmode="decimal" data-gs="f.' + esc(key) + '" value="' + esc(row.freq) + '"' + (bad ? ' class="bad"' : '') + ' placeholder="' + esc(t('hint.freq')) + '" autocomplete="off" spellcheck="false" aria-label="' + esc(nc ? t('rt.freq', { n: row.c }) : t('f.radio.frequency') + ' — ' + t('rt.ch', { n: row.cock })) + '"></div>' +
          '<label class="rc-on"><input type="checkbox" data-rs="' + esc(key) + '" data-rk="on"' + (s.on ? ' checked' : '') + '><span>' + esc(t('rt.on')) + '</span></label></div>' +
          (bad ? '<div class="rc-msg" role="alert">' + esc(bad) + '</div>' : '') +
          (row.varies ? '<div class="rc-var" title="' + esc(tip) + '">' + esc(t('rt.varies')) + '</div>' : '') +
          '<div class="rc-extra">' +
          '<div class="ed-field"><label>' + esc(t('rt.name')) + '</label><input type="text" data-rs="' + esc(key) + '" data-rk="label" value="' + esc(s.label) + '" placeholder="' + esc(t('ph.radios.*.channels.*.label')) + '" autocomplete="off"></div>' +
          '<div class="ed-field"><label>' + esc(t('rt.mod')) + '</label><input type="text" data-rs="' + esc(key) + '" data-rk="mod" value="' + esc(s.mod) + '" placeholder="' + esc(t('ph.radios.*.channels.*.modulation')) + '" autocomplete="off"></div></div></div>';
      }).join('');
      const fr = dgPostFree(m.type, p.r), more = nFree ? '<button type="button" class="ed-btn-add sm" data-rsfree="' + esc(fk) + '">' + esc(all ? t(fr ? 'rt.free.f.hide' : 'rt.free.hide') : t(fr ? 'rt.free.f' : 'rt.free', { n: nFree })) + '</button>' : '';
      return '<div class="rt-post"><div class="rt-ph">' + esc(p.name) + '</div>' + (rows || '<div class="ui-note">' + esc(t('rt.nofreq')) + '</div>') + more + '</div>';
    }).join('');
    return '<section class="rt-box" data-rtype="' + esc(m.type) + '"><h4 class="rt-h"><span class="rt-t">' + esc(t('rt.title', { type: dgTypeLabel(m.type).toUpperCase() })) + '</span>' +
      '<span class="rt-u">' + esc(t(m.units.length < 2 ? 'rt.units.1' : 'rt.units', { n: m.units.length, names: names })) + '</span></h4>' + (m.posts.length ? posts : '<div class="ui-note">' + esc(t('rad.none')) + '</div>') + '</section>';
  }).join('');
}
function cardSummary(x) {
  if (x.gsId) {
    const types = [];
    x.crew.forEach(r => { if (r.type && types.indexOf(r.type) < 0) types.push(r.type); });
    return [t(x.crew.length < 2 ? 'sum.unit.1' : 'sum.unit', { n: x.crew.length }), types.map(dgTypeLabel).join(', '), x.gsSide ? t('coal.' + x.gsSide) : ''].filter(hasText).join(' · ');
  }
  return x.gsGone ? t('sum.gone') : (x.meta.operation.trim() || x.meta.mission.trim() || t('sum.free'));
}

/* ----- Fenêtres : nouvelle datacard, rattacher, supprimer ----- */
function grpModal(title, bodyHtml, buttons, kind) {
  const m = document.getElementById('grp-modal');
  if (m.hidden) DG_UI.grpOpener = document.activeElement;
  DG_UI.grpKind = kind || '';
  m.querySelector('#grp-title').textContent = title;
  m.querySelector('#grp-body').innerHTML = bodyHtml;
  m.querySelector('#grp-actions').innerHTML = buttons.map(b => '<button type="button" class="' + b.cls + '" data-grp-act="' + b.act + '">' + esc(b.label) + '</button>').join('');
  m.hidden = false;
  const first = m.querySelector('#grp-body input:not([disabled]), #grp-actions button');
  if (first) first.focus();
}
function grpClose() {
  document.getElementById('grp-modal').hidden = true; DG_UI.grpKind = '';
  const o = DG_UI.grpOpener; DG_UI.grpOpener = null;
  if (o && o.focus && o.isConnected && !o.disabled) { try { o.focus({ preventScroll: true }); } catch (e) { /* ignore */ } }
}
/* La langue change pendant que la fenêtre des groupes est ouverte : elle se refait dans la nouvelle langue, le nom saisi ou le groupe choisi gardés */
function grpRetranslate() {
  const m = document.getElementById('grp-modal'), k = DG_UI.grpKind;
  if (m.hidden || !k) return;
  const nm = document.getElementById('grp-name'), pick = m.querySelector('input[name="grp-pick"]:checked');
  const v = nm ? nm.value : '', pv = pick ? pick.value : '';
  if (k === 'new') { grpAskNew(); document.getElementById('grp-name').value = v; }
  else if (k === 'attach') {
    grpAskAttach();
    const r = pv ? Array.prototype.find.call(m.querySelectorAll('input[name="grp-pick"]'), x => x.value === pv) : null;
    if (r) { r.checked = true; document.querySelector('#grp-actions [data-grp-act="attach"]').disabled = false; }
  } else if (k === 'del') grpAskDelete();
}
function grpAskNew() {
  grpModal(t('m.new.title'), '<div class="ui-field"><label class="ui-lbl" for="grp-name">' + esc(t('f.group.name')) + '</label><div class="ui-row"><input class="ui-in" id="grp-name" type="text" autocomplete="off" spellcheck="false" placeholder="' + esc(t('fl.name.ph')) + '"></div></div>',
    [{ cls: 'ui-btn', act: 'cancel', label: t('m.cancel') }, { cls: 'ui-btn primary', act: 'new', label: t('m.new.go') }], 'new');
}
/* « Rattacher à un groupe » (carte libre) : tous les groupes de la fiche ; la carte que le groupe avait devient libre (intacte) */
function grpAskAttach() {
  const cardOf = new Map();
  doc.cards.forEach(x => { if (x.gsId) cardOf.set(x.gsId, x); });
  const rows = DGG.flights.map((f, i) => {
    const k = cardOf.get(f.fcId), sub = t(dgUnits(f).length < 2 ? 'sum.unit.1' : 'sum.unit', { n: dgUnits(f).length }) + (k ? ' · ' + t('m.att.hascard', { n: dgCardName(k, doc.cards.indexOf(k)) }) : '');
    return '<label class="grp-opt"><input type="radio" name="grp-pick" value="' + esc(f.fcId) + '"><span class="grp-nm">' + esc(dgFlightLabel(f, i)) + '</span><span class="grp-sub">' + esc(sub) + '</span></label>';
  }).join('');
  grpModal(t('m.att.title'), '<p class="grp-p">' + esc(t('m.att.text')) + '</p>' + rows + (DGG.flights.length ? '' : '<p class="grp-p grp-empty">' + esc(t('m.att.empty')) + '</p>'),
    [{ cls: 'ui-btn', act: 'cancel', label: t('m.cancel') }, { cls: 'ui-btn primary', act: 'attach', label: t('m.att.go') }], 'attach');
  document.querySelector('#grp-actions [data-grp-act="attach"]').disabled = true;
}
/* Supprimer une carte liée supprime le groupe pour tous les modules : une seule voie, après confirmation */
function grpAskDelete() {
  const c = curCard();
  const nm = dgCardName(c, curIdx);
  grpModal(t('m.del.title', { n: nm }), '<p class="grp-p">' + esc(t('m.del.text', { n: nm })) + '</p>',
    [{ cls: 'ui-btn', act: 'cancel', label: t('m.cancel') }, { cls: 'ui-btn primary danger', act: 'del-both', label: t('m.del.both') }], 'del');
}
function grpAct(act) {
  const c = curCard();
  if (act === 'cancel') { grpClose(); return; }
  if (act === 'new') {
    const name = (document.getElementById('grp-name').value || '').trim(), before = new Set(DGG.flights.map(f => f.fcId));
    grpClose();
    if (!gsPutFlight({ fcId: gsNewId(), name: name, coalition: '', route: null, units: [newUnit()] })) return;
    gsApplyAll();
    curIdx = Math.max(0, doc.cards.findIndex(x => x.gsId && !before.has(x.gsId)));
  } else if (act === 'attach') {
    const pick = document.querySelector('#grp-body input[name="grp-pick"]:checked');
    grpClose();
    const f = pick ? DGG.flights.find(x => x.fcId === pick.value) : null;
    if (!f || c.gsId) return;
    const prev = doc.cards.find(x => x.gsId === f.fcId);
    if (prev) delete prev.gsId;       /* la carte qu'avait ce groupe devient libre, intacte : rien ne se perd */
    c.gsId = f.fcId;
    gsApplyAll();
  } else if (act === 'del-both') {
    const id = c.gsId;
    grpClose();
    if (!id || !gsRemoveFlight(id)) return;
    doc.cards.splice(curIdx, 1);
    if (!doc.cards.length) doc.cards = [newCard()];
    gsApplyAll();
    curIdx = Math.min(curIdx, doc.cards.length - 1);
  }
  persistState();
  renderAll();
}

/* ============= DATE, METAR ============= */
/* « AAAA-MM-JJ » → « JJ MMM AAAA » ; toute autre forme s'affiche telle quelle. */
function fmtDate(s) {
  const v = str(s);
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(v.trim());
  if (!m) return v;
  const mo = parseInt(m[2], 10), d = parseInt(m[3], 10);
  if (mo < 1 || mo > 12 || d < 1 || d > 31) return v;
  return m[3] + ' ' + t('m' + m[2]) + ' ' + m[1];
}

/* Décodage d'un METAR : vent, visibilité, QNH, première couche de nuages. */
function decodeMetar(raw) {
  const out = { wind: '', visibility: '', qnh: '', clouds: '', any: false };
  const parts = str(raw).trim().toUpperCase().split(/\s+/).filter(Boolean);
  let sawVis = false;
  for (let i = 0; i < parts.length; i++) {
    const p = parts[i];
    let m;
    if (!out.wind && (m = /^(\d{3}|VRB)(\d{2,3})(?:G(\d{2,3}))?KT$/.exec(p))) {
      if (parseInt(m[2], 10) === 0) out.wind = t('dc.w.calm');
      else out.wind = m[1] === 'VRB' ? 'VRB/' + m[2] : m[1] + '/' + m[2] + (m[3] ? 'G' + m[3] : '');
    } else if (p === 'CAVOK') {
      if (!out.visibility) out.visibility = 'CAVOK';
      if (!out.clouds) out.clouds = 'CAVOK';
      sawVis = true;
    } else if (!sawVis && /^\d{3,4}$/.test(p)) {
      const n = parseInt(p, 10);
      out.visibility = n >= 9999 ? '≥ 10 km' : (n < 5000 ? n + ' m' : (n / 1000) + ' km');
      sawVis = true;
    } else if (!out.clouds && (m = /^(FEW|SCT|BKN|OVC)(\d{3})/.exec(p))) {
      out.clouds = m[1] + ' ' + (parseInt(m[2], 10) * 100) + ' ft';
    } else if (!out.qnh && (m = /^Q(\d{3,4})$/.exec(p))) {
      out.qnh = m[1].padStart(4, '0') + ' hPa';
    } else if (!out.qnh && (m = /^A(\d{2})(\d{2})$/.exec(p))) {
      out.qnh = m[1] + '.' + m[2] + ' inHg';
    }
  }
  out.any = !!(out.wind || out.visibility || out.qnh || out.clouds);
  return out;
}

/* ============= IMPORT DEPUIS UN BRIEFING ============= */
function normalizeThreatLevel(lvl) {
  if (!lvl) return '';
  if (lvl === 'low' || lvl === 'moderate' || lvl === 'high') return lvl;
  if (THREAT_LEGACY_MAP[lvl]) return THREAT_LEGACY_MAP[lvl];
  const k = String(lvl).toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
  if (k.includes('elev') || k.includes('danger') || k.includes('important') || k.includes('critiqu')) return 'high';
  if (k.includes('moder')) return 'moderate';
  return 'low';
}

function readJsonKey(key) {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return null;
    const v = JSON.parse(raw);
    return (v && typeof v === 'object') ? v : null;
  } catch (e) { return null; }
}

/* Le briefing enregistré par le Briefing Generator, en lecture seule. */
function readCurrentBriefing() {
  const b = readJsonKey(KEY_BRIEFING);
  return (b && Array.isArray(b.phases)) ? b : null;
}

function isBriefingObject(o) {
  return !!(o && typeof o === 'object' && !Array.isArray(o) && o.meta && typeof o.meta === 'object' && Array.isArray(o.phases) && !('format' in o));
}

function wingSquadron(id) {
  const w = readJsonKey(KEY_WING);
  if (!w || !Array.isArray(w.squadrons)) return null;
  return w.squadrons.find(s => s && s.id === id) || null;
}

function sameText(a, b) {
  return str(a).replace(/\s+/g, '').toLowerCase() === str(b).replace(/\s+/g, '').toLowerCase();
}

/* Indicatif, appareil et clé de groupe d'équipage d'un vol du briefing. */
function phaseIdentity(ph) {
  const guest = ph.squadron === '__guest__';
  const g = (guest && ph.guestSquadron && typeof ph.guestSquadron === 'object') ? ph.guestSquadron : {};
  const sq = (!guest && ph.squadron) ? wingSquadron(ph.squadron) : null;
  let callsign = '';
  if (hasText(ph.subgroup)) callsign = ph.subgroup.trim();
  else if (guest && hasText(g.subgroup)) callsign = g.subgroup.trim();
  else if (guest && hasText(g.name)) callsign = g.name.trim();
  else if (sq && hasText(sq.callsign)) callsign = sq.callsign.trim();
  else callsign = str(ph.squadron).trim();
  /* Le type : celui du vol (ph.aircraft, que le Standard écrit pour un groupe sans escadron), sinon pour un escadron son premier type, sinon celui de l'escadron invité (la règle de l'import commun) */
  const aircraft = hasText(ph.aircraft) ? ph.aircraft.trim() : (guest ? str(g.aircraft).trim() : ((sq && Array.isArray(sq.aircraft) && sq.aircraft.length) ? str(sq.aircraft[0]).trim() : ''));
  /* Clé de groupe : escadron || sous-groupe || appareil, comme les groupes de mission du briefing */
  let id, sub, ac;
  if (guest) {
    id = hasText(g.name) ? g.name : '?';
    sub = hasText(ph.subgroup) ? ph.subgroup : str(g.subgroup);
    ac = hasText(g.aircraft) ? g.aircraft : '?';
  } else {
    id = str(ph.squadron);
    sub = str(ph.subgroup);
    ac = hasText(ph.aircraft) ? ph.aircraft : ((sq && Array.isArray(sq.aircraft) && sq.aircraft.length) ? str(sq.aircraft[0]) : '');
  }
  return { callsign, aircraft, key: id + '||' + sub + '||' + ac };
}

function crewGroupFor(b, key) {
  const groups = (b.roster && Array.isArray(b.roster.groups)) ? b.roster.groups : [];
  const g = groups.find(x => x && x.missionKey === key);
  return (g && Array.isArray(g.pilots)) ? g.pilots : [];
}

function radiosFromBriefing(b, aircraft) {
  const rp = (b.radioPlan && typeof b.radioPlan === 'object') ? b.radioPlan : {};
  const items = Array.isArray(rp.items) ? rp.items.filter(x => x && typeof x === 'object') : [];
  const plans = Array.isArray(rp.aircraftPlans) ? rp.aircraftPlans : [];
  const plan = hasText(aircraft) ? plans.find(p => p && sameText(p.aircraft, aircraft)) : null;
  if (plan) {
    const byId = {};
    items.forEach(it => { byId[it.id] = it; });
    const radios = [];
    (Array.isArray(plan.radios) ? plan.radios : []).forEach(r => {
      if (!r || typeof r !== 'object') return;
      const channels = [];
      (Array.isArray(r.channels) ? r.channels : []).forEach(ch => {
        if (!ch || typeof ch !== 'object') return;
        if (ch.channel === '' || ch.channel == null) return;
        if (ch.mode === 'custom') {
          if (!(hasText(ch.frequency) || hasText(ch.label))) return;
          channels.push({ channel: str(ch.channel), label: str(ch.label), frequency: str(ch.frequency), modulation: str(ch.modulation) });
        } else {
          const it = byId[ch.itemId];
          if (!it) return;
          channels.push({ channel: str(ch.channel), label: str(it.label), frequency: str(it.frequency), modulation: str(it.modulation) });
        }
      });
      if (hasText(r.name) || channels.length) radios.push({ name: str(r.name), channels: channels.slice(0, LIMITS.channels) });
    });
    return radios.slice(0, LIMITS.radios);
  }
  const all = items.filter(it => hasText(it.label) || hasText(it.frequency))
    .map(it => ({ channel: '', label: str(it.label), frequency: str(it.frequency), modulation: str(it.modulation) }));
  return all.length ? [{ name: t('radio.default'), channels: all.slice(0, LIMITS.channels) }] : [];
}

function splitThreats(s) {
  return str(s).split(/[,;]/).map(x => x.trim()).filter(Boolean);
}

/* La datacard d'un vol (phase) d'un briefing. Elle vit ensuite seule : aucun lien avec le briefing. */
function cardFromPhase(b, ph) {
  const c = newCard();
  const meta = (b.meta && typeof b.meta === 'object') ? b.meta : {};
  c.meta.classification = normClassif(meta.classification, 'confidential');
  ['docRef', 'operation', 'mission', 'date', 'time'].forEach(k => { c.meta[k] = str(meta[k]); });

  const idn = phaseIdentity(ph);
  c.flight.callsign = idn.callsign;
  c.flight.aircraft = idn.aircraft;
  let count = normCount(ph.count);
  const pilots = crewGroupFor(b, idn.key);
  if (count == null && pilots.length) count = pilots.length;
  c.flight.count = count;
  c.flight.task = str(ph.title);
  c.flight.threat = ph.threatLevel ? normalizeThreatLevel(ph.threatLevel) : '';

  c.mission.objective = str(ph.objective);
  c.mission.execution = (Array.isArray(ph.execution) ? ph.execution : []).map(s => {
    if (typeof s === 'string') return s;
    const text = str(s && s.text);
    const subs = (s && Array.isArray(s.subtasks)) ? s.subtasks.map(str).filter(x => x !== '') : [];
    return subs.length ? text + ' — ' + subs.join(' · ') : text;
  }).filter(hasText).slice(0, LIMITS.steps);

  c.crew = pilots.slice(0, LIMITS.crew).map(p => ({ callsign: str(p && p.callsign), pilot: str(p && p.name), type: '', board: '' }));
  c.radios = radiosFromBriefing(b, idn.aircraft);

  const mi = (b.mission && typeof b.mission === 'object') ? b.mission : {};
  const farp = Array.isArray(mi.farp) ? mi.farp : [];
  const dep = str(ph.departure).trim();
  let depFound = false;
  let fields = farp.filter(f => f && typeof f === 'object').map(f => {
    let role = '';
    if (dep && !depFound && (sameText(f.icao, dep) || sameText(f.name, dep))) { role = 'dep'; depFound = true; }
    return { role, icao: str(f.icao), name: str(f.name), runway: str(f.rwy), frequency: '' };
  });
  if (dep && !depFound) fields.unshift({ role: 'dep', icao: dep, name: '', runway: '', frequency: '' });
  c.fields = fields.slice(0, LIMITS.fields);

  const si = (b.sitac && typeof b.sitac === 'object') ? b.sitac : {};
  c.weather.metar = str(si.metar);
  const dm = decodeMetar(c.weather.metar);
  c.weather.wind = dm.wind; c.weather.visibility = dm.visibility; c.weather.qnh = dm.qnh; c.weather.clouds = dm.clouds;

  const th = (mi.threats && typeof mi.threats === 'object') ? mi.threats : {};
  c.threats = splitThreats(th.sam).concat(splitThreats(th.aaa)).slice(0, LIMITS.threats);
  c.notes = str(ph.notes);
  return c;
}

/* La datacard des données générales d'un briefing (celles qui ne dépendent d'aucun vol). */
function cardFromGeneral(b) {
  const c = newCard();
  const meta = (b.meta && typeof b.meta === 'object') ? b.meta : {};
  c.meta.classification = normClassif(meta.classification, 'confidential');
  ['docRef', 'operation', 'mission', 'date', 'time'].forEach(k => { c.meta[k] = str(meta[k]); });
  const mi = (b.mission && typeof b.mission === 'object') ? b.mission : {};
  c.mission.execution = (Array.isArray(mi.objectives) ? mi.objectives : []).map(str).filter(hasText).slice(0, LIMITS.steps);
  c.radios = radiosFromBriefing(b, '');
  c.fields = (Array.isArray(mi.farp) ? mi.farp : []).filter(f => f && typeof f === 'object').slice(0, LIMITS.fields)
    .map(f => ({ role: '', icao: str(f.icao), name: str(f.name), runway: str(f.rwy), frequency: '' }));
  const si = (b.sitac && typeof b.sitac === 'object') ? b.sitac : {};
  c.weather.metar = str(si.metar);
  const dm = decodeMetar(c.weather.metar);
  c.weather.wind = dm.wind; c.weather.visibility = dm.visibility; c.weather.qnh = dm.qnh; c.weather.clouds = dm.clouds;
  const th = (mi.threats && typeof mi.threats === 'object') ? mi.threats : {};
  c.threats = splitThreats(th.sam).concat(splitThreats(th.aaa)).slice(0, LIMITS.threats);
  c.notes = str(th.note);
  return c;
}

/* Libellé d'un vol dans la liste d'import : « indicatif · appareil · tâche » */
function phaseLabel(ph) {
  const idn = phaseIdentity(ph);
  return [idn.callsign, idn.aircraft, str(ph.title).trim()].filter(hasText).join(' · ');
}

/* ============= RENDU DE LA DATACARD ============= */
function dash(v) { return hasText(v) ? esc(v) : '—'; }
function classifLabel(c) { return t('classif.' + c.meta.classification); }
function unitLabel(c, kind) { return t('u.' + dgU[kind]); }       /* tout rendu lit la clé partagée */

function anyText(o, keys) { return keys.some(k => hasText(o[k])); }
const CREW_KEYS = ['callsign', 'pilot', 'type', 'board'];
/* Le groupe déduit des lignes d'équipage : au moins une ligne non vide et un type sur chacune ; sinon null.
   types : [[type, nombre]] dans l'ordre des lignes ; aircraft : les types joints par « + » ; count : le nombre de lignes */
function deduceGroup(c) {
  const rows = c.crew.filter(r => anyText(r, CREW_KEYS));
  if (!rows.length || rows.some(r => !hasText(r.type))) return null;
  const types = [];
  rows.forEach(r => {
    const ty = r.type.trim();
    const e = types.find(x => x[0] === ty);
    if (e) e[1]++; else types.push([ty, 1]);
  });
  return { types: types, aircraft: types.map(x => x[0]).join(' + '), count: rows.length };
}
/* Des lignes remplies dont certaines seulement ont un type : les types connus avec leur nombre, dans l'ordre des lignes, et le nombre de lignes sans type ; sinon null
   (aucune ligne n'a de type, ou toutes en ont : deduceGroup ou l'ancien texte) */
function partialGroup(c) {
  const rows = c.crew.filter(r => anyText(r, CREW_KEYS));
  const typed = rows.filter(r => hasText(r.type)), unknown = rows.length - typed.length;
  if (!typed.length || !unknown) return null;
  const types = [];
  typed.forEach(r => {
    const ty = r.type.trim();
    const e = types.find(x => x[0] === ty);
    if (e) e[1]++; else types.push([ty, 1]);
  });
  return { types: types, unknown: unknown };
}
/* Le texte de l'appareil montré, au champ Appareil comme à l'imprimé : chaque partie séparée par « + » qui est un des types du jeu (un id du .miz) s'affiche sous son nom ; un texte libre reste tel qu'il est tapé
   (les espaces et les « + » aussi). La valeur enregistrée ne change pas : les ids, ou le texte tapé. */
function dgNameParts(a) {
  return String(a).replace(/[^+]+/g, part => { const m = /^(\s*)([\s\S]*?)(\s*)$/.exec(part); return m[1] + gameAircraftName(m[2]) + m[3]; });
}
function dgAircraftShown(c) { return dgNameParts(c.flight.aircraft); }
/* Quand le groupe se déduit, la carte enregistre l'appareil et le nombre déduits */
function syncGroup(c) {
  const d = deduceGroup(c);
  if (d) { c.flight.aircraft = d.aircraft; c.flight.count = d.count; }
  return !!d;
}
/* Une carte libre dont les lignes d'équipage donnaient un groupe (déduit ou partiel) et n'en donnent plus (tous les types remis à « à choisir », ou les lignes vidées) perd l'appareil et le nombre déduits :
   groupWas(c) se lit avant le changement des lignes, groupDrop(c, was) après ; un appareil tapé à la main sur une carte qui n'a jamais été déduite ne change pas. Rend vrai si les champs ont été vidés. */
function groupWas(c) { return !c.gsId && !!(deduceGroup(c) || partialGroup(c)); }
function groupDrop(c, was) {
  if (!was || c.gsId || deduceGroup(c) || partialGroup(c)) return false;
  c.flight.aircraft = ''; c.flight.count = null;
  return true;
}
function navRows(c) { return c.nav.filter(r => anyText(r, NAV_PRINT_KEYS)); }
/* Points de référence : une rangée dont aucun champ n'est rempli n'existe pas pour le bloc. */
const REF_KEYS = ['name', 'coord', 'altitude', 'note'];
function refRows(c) { const off = dgRefsHidden(c); return c.refs.filter(r => anyText(r, REF_KEYS) && !(r.pid && off.indexOf(r.pid) >= 0)); }       /* une référence décochée (refsOff) n'est ni sur l'aperçu, ni sur la fiche, ni sur le PNG */
/* La cellule d'une altitude : un point (ou une référence) AGL du Route Planner montre AGL après son altitude, dans la même cellule */
function altCell(r, c, isRef) {
  if (!hasText(r.altitude)) return '—';
  return esc(r.altitude) + (r.pid && (isRef ? DG_ALTREFR[r.pid] : DG_ALTREF[dgAltKey(c, r.pid)]) === 'AGL' ? ' <span class="alr">AGL</span>' : '');
}

/* Le titre d'un bloc de la datacard : sous Salle des cartes, en casse de phrase par segment (« Navigation · Cap vrai », « Radio — Mi-24P »), calculée sur le texte du dictionnaire avant que les valeurs n'y entrent
   (« DÉCL. {d}° {h} » : le E ou le W d'une déclinaison reste en capitale) ; sous les quatre autres thèmes, le texte du dictionnaire tel qu'il est */
const DG_KEEP_CAPS = ['DISS', 'VAR', 'KM', 'MGRS', 'UHF', 'VHF', 'FM', 'AM', 'ATC', 'DCS', 'METAR', 'HQ', 'SITAC'];
function dgSentence(s) {
  return String(s).split(/(\s[·—]\s)/).map((seg, k) => k % 2 ? seg : seg.toLowerCase().replace(/[^\s()\/-]+/g, w => /\d/.test(w) || DG_KEEP_CAPS.indexOf(w.replace(/[^A-Za-zÀ-ÿ]/g, '').toUpperCase()) !== -1 ? w.toUpperCase() : w).replace(/^(\s*)([^\s{])/, (m, sp, c) => sp + c.toUpperCase())).join('');
}
function dgBt(key, vars) {
  if (!uiCartes()) return t(key, vars);
  const dict = I18N[CURRENT_LANG] || I18N.fr;
  let s = dgSentence(key in dict ? dict[key] : (key in I18N.fr ? I18N.fr[key] : key));
  if (vars) Object.keys(vars).forEach(k => { s = s.split('{' + k + '}').join(String(vars[k])); });
  return s;
}
function blockHtml(name, title, bodyHtml, bodyClass) {
  return '<section class="dc-block" data-block="' + name + '"><h3 class="dc-bh">' + esc(title) + '</h3>' +
    '<div class="' + (bodyClass || 'dc-bb') + '">' + bodyHtml + '</div></section>';
}

function blkMission(c) {
  const obj = c.mission.objective.trim();
  const steps = c.mission.execution.filter(hasText);
  if (!obj && !steps.length) return '';
  let b = '';
  if (obj) b += '<p class="dc-obj">' + esc(obj) + '</p>';
  if (steps.length) {
    b += '<ol class="dc-steps">' + steps.map((s, i) =>
      '<li><span class="n">' + (i + 1) + '.</span><span class="x">' + esc(s) + '</span></li>').join('') + '</ol>';
  }
  return blockHtml('mission', dgBt('dc.b.mission'), b);
}

function blkTimes(c) {
  const rt = dgRTget(c);
  const rows = c.times.map(x => ({ x: x, k: dgPtOf(rt, x), v: dgTimeVal(x, rt) })).filter(r => hasText(r.v));       /* une ligne liée s'imprime dès que la route a des heures, même sans valeur */
  if (!rows.length) return '';
  const late = !DGT.plain && dgSuLate(c, rt);       /* la Mise en route qui ne précède pas le Décollage : en rouge à l'aperçu, jamais à l'export */
  const b = '<div class="dc-times">' + rows.map(r =>
    '<div class="dc-trow"><span class="dc-tl">' + esc(r.x.label) + '</span><span class="dc-tv">' + (dgTimeRed(rt, r.k) || (late && r.x.role === 'su') ? dgRedCell(r.v) : dgTimeAmb(rt, r.k) ? dgAmbCell(r.v) : esc(r.v)) + '</span></div>').join('') + '</div>';
  return blockHtml('times', dgBt('dc.b.times'), b);
}

function crewHead(withCrew) {
  const cols = withCrew
    ? '<col style="width:36%"><col style="width:26%"><col style="width:26%"><col>'
    : '<col style="width:42%"><col style="width:42%"><col>';
  let h = '<th>' + esc(t('dc.h.callsign')) + '</th><th>' + esc(t('dc.h.pilot')) + '</th>';
  if (withCrew) h += '<th>' + esc(t('dc.h.crew')) + '</th>';
  h += '<th>' + esc(t('dc.h.board')) + '</th>';
  return { cols: cols, h: h };
}
function blkCrew(c) {
  const rows = c.crew.filter(r => anyText(r, CREW_KEYS));
  if (!rows.length) return '';
  const withCrew = rows.some(r => hasText(r.type));
  const hd = crewHead(withCrew), cols = hd.cols, h = hd.h;
  /* plusieurs noms dans un champ : la cellule passe à la ligne, la barre au bout de la ligne ; l'espace insécable est à l'affichage seulement, jamais dans la valeur */
  const pilot = v => str(v).indexOf(' / ') < 0 ? '<td class="m">' + esc(v) + '</td>' : '<td class="m dc-names">' + esc(v.split(' / ').join('\u00a0/ ')) + '</td>';
  const body = rows.map(r =>
    '<tr><td class="nm">' + esc(r.callsign || r.dflt || '') + '</td>' + pilot(r.pilot) +
    (withCrew ? '<td class="m">' + esc(gameAircraftName(r.type)) + '</td>' : '') +
    '<td class="m">' + esc(r.board) + '</td></tr>').join('');
  return blockHtml('crew', dgBt('dc.b.crew'),
    '<table class="dc-tab dc-crew"><colgroup>' + cols + '</colgroup><thead><tr>' + h + '</tr></thead><tbody>' + body + '</tbody></table>', 'dc-bbt');
}

/* Décimale de la déclinaison pour le titre : 3 → « 3 », 2.5 → « 2,5 » en français, « 2.5 » en anglais */
function fmtDecl(v) {
  const x = String(+Math.abs(v).toFixed(2));
  return CURRENT_LANG === 'fr' ? x.replace('.', ',') : x;
}

/* Colonnes du bloc Navigation selon l'affichage (largeurs en px ; 0 : le nom du point, qui prend le reste) */
const NAV_COLS = {
  course: [50, 0, 90, 108, 89, 100, 136],
  diss:   [50, 0, 72, 80, 136, 120, 84, 90, 100],
  mgrs:   [50, 0, 236, 84, 100, 100],
  dms:    [50, 0, 290, 84, 100, 100]
};

/* Le DISS-15 d'une carte (bloc partagé diss_block.py) : le type de la carte (carte liée : la première unité du groupe ; carte libre : la première ligne d'équipage qui porte un type ; sinon vide, règle du Mi-24P),
   puis { ok: true, kind: 'grid' | 'mag' } ou { ok: false, why: 'type' | 'theatre' } (le type est regardé d'abord) */
function dgDissType(c) {
  if (c.gsId && dgFlightOf(c)) return afCardType(c);
  const r = c.crew.find(x => hasText(x.type));
  return r ? r.type : '';
}
function dgDiss(c) {
  const kind = dissKind(dgDissType(c));
  if (kind === null) return { ok: false, why: 'type' };
  if (!dissTheatreOk(dgTheatre())) return { ok: false, why: 'theatre' };
  return { ok: true, kind: kind };
}
/* L'affichage imprimé : une carte en « diss » qui n'a plus le DISS-15 (type ou théâtre changé) garde son choix mais s'imprime en « Cap / distance » ; elle y revient dès que le type ou le théâtre le permet */
function dgNavMode(c) { const m = c.navDisplay.mode; return m === 'diss' && !dgDiss(c).ok ? 'course' : m; }
/* D0 au premier point o : la saisie lisible du cap magnétique, sinon le modèle à l'année de la mission (magYearSource, comme le reste de la navigation) */
function dgDissD0(c, o) {
  const nv = navVar(c);
  return dissD0(o.lat, o.lon, nv && !nv.calc ? nv.decl : null, nv && nv.calc ? nv.y : dgNavYear(c).y);
}

/* L'en-tête du tableau de navigation selon l'affichage ; hc : l'intitulé de la colonne du cap (mode « course ») */
function navHead(c, mode, hc) {
  const du = unitLabel(c, 'distance'), au = unitLabel(c, 'altitude');
  const spd = '<th class="r">' + esc(t('dc.h.spd', { u: t(dgU.distance === 'nm' ? 'u.kt' : 'u.kmh') })) + '</th>';
  if (mode === 'course' || mode === 'diss') {
    return '<th>#</th><th>' + esc(t('dc.h.point')) + '</th>' +
      '<th class="r">' + esc(hc) + '</th>' +
      '<th class="r">' + esc(t('dc.h.dist', { u: du })) + '</th>' +
      (mode === 'diss' ? '<th class="r">' + esc(t('dc.h.diss.fwd')) + '</th><th class="r">' + esc(t('dc.h.diss.side')) + '</th>' : '') +
      '<th class="r">' + esc(t('dc.h.alt', { u: au })) + '</th>' + spd +
      '<th class="r">' + esc(t('dc.h.tos')) + '</th>';
  }
  return '<th>#</th><th>' + esc(t('dc.h.point')) + '</th>' +
    '<th class="cc">' + esc(t(mode === 'mgrs' ? 'dc.h.mgrs' : 'dc.h.coord')) + '</th>' +
    '<th class="r">' + esc(t('dc.h.alt', { u: au })) + '</th>' + spd +
    '<th class="r">' + esc(t('dc.h.tos')) + '</th>';
}
/* La cellule VIT. d'une ligne de nav : la vitesse que montre l'éditeur (celle de la route, ou le texte de la ligne qui n'en est pas un point) ; « — » au premier point et sans vitesse (aucune couleur ni style à l'imprimé) */
function dgGsCell(c, r) {
  const rt = dgRTget(c), k = dgPtOf(rt, r);
  return k < 0 ? dash(r.speed) : k === 0 ? '—' : dash(dgGsInfo(rt, k).value);
}
/* La colonne d'altitude s'élargit quand une cellule porte « AGL » (une altitude à 5 chiffres en pieds, suivie de AGL, tient sans déborder) ; le reste de la rangée garde ses largeurs */
const ALR_EXTRA = 40;
function colsHtml(widths, altIdx, body) {
  const wide = body.indexOf('class="alr"') >= 0;
  return '<colgroup>' + widths.map((w, i) => w ? '<col style="width:' + (wide && i === altIdx ? w + ALR_EXTRA : w) + 'px">' : '<col>').join('') + (widths.indexOf(0) < 0 ? '<col>' : '') + '</colgroup>';       /* la colonne sans largeur prend le reste : la sienne (0), sinon une dernière */
}
function navTable(mode, head, body) {
  const cols = colsHtml(NAV_COLS[mode], mode === 'diss' ? 6 : (mode === 'course' ? 4 : 3), body);
  return '<table class="dc-tab dc-nav' + (mode === 'course' || mode === 'diss' ? '' : ' dc-navc') + '">' + cols +
    '<thead><tr>' + head + '</tr></thead><tbody>' + body + '</tbody></table>';
}

function blkNav(c) {
  const rows = navRows(c);
  if (!rows.length) return '';
  const mode = dgNavMode(c);
  const legs = navLegs(c);
  const shown = [];
  c.nav.forEach((r, i) => { if (anyText(r, NAV_PRINT_KEYS)) shown.push({ r: r, g: legs[i] }); });
  let title = dgBt('dc.b.nav'), head, body;
  if (mode === 'course' || mode === 'diss') {
    const calcAny = shown.some(x => x.g.calc);
    const nv = navVar(c);
    if (calcAny) {
      if (!nv) title = dgBt('dc.b.nav.true');
      else if (!nv.calc) title = dgBt('dc.b.nav.mag', { d: fmtDecl(nv.decl), h: nv.decl >= 0 ? 'E' : 'W' });
      else {
        const vs = shown.filter(x => x.g.calc).map(x => x.g.calc.v);
        const a = fmtVar(Math.min.apply(null, vs)), b = fmtVar(Math.max.apply(null, vs)), yr = String(Math.floor(nv.y));
        title = a === b ? dgBt('dc.b.nav.calc1', { a: yr, v: a }) : dgBt('dc.b.nav.calc', { a: yr, min: a, max: b });
      }
    }
    const hc = calcAny ? t(nv ? 'dc.h.course.m' : 'dc.h.course.t') : t('dc.h.course');
    head = navHead(c, mode, hc);
    let dv = null;       /* le DISS-15 : les textes de chaque ligne montrée (null : pas de position) ; l'origine est la première ligne montrée */
    if (mode === 'diss') {
      const pos = shown.map(x => x.g.pt || x.g.est), kind = dgDiss(c).kind, d0 = pos[0] ? dgDissD0(c, pos[0]) : null;
      dv = dissRows(dgTheatre(), pos, dissRot(kind, d0), CURRENT_LANG);
      title += ' · ' + dgBt('dc.b.nav.diss.' + kind + (d0 == null ? '0' : ''), { d: d0 == null ? '' : fmtVar(d0) });
    }
    body = shown.map((x, i) => {
      const r = x.r, k = x.g.calc;
      return '<tr><td class="m ix">' + i + '</td><td class="nm">' + esc(r.name) + '</td>' +
        '<td class="m r">' + (k ? esc(k.cap) : dash(r.course)) + '</td><td class="m r">' + (k ? esc(k.dist) : dash(r.distance)) + '</td>' +
        (dv ? '<td class="m r">' + (dv[i] ? esc(dv[i].fwd) : '—') + '</td><td class="m r">' + (dv[i] ? esc(dv[i].right) : '—') + '</td>' : '') +
        '<td class="m r">' + altCell(r, c) + '</td><td class="m r">' + dgGsCell(c, r) + '</td><td class="m r">' + dgTos(c, r) + '</td></tr>';
    }).join('');
  } else {
    head = navHead(c, mode, '');
    body = shown.map((x, i) => {
      const r = x.r, p = x.g.pt || x.g.est;
      const cc = p ? esc(mode === 'mgrs' ? (toMGRS(p.lat, p.lon) || '—') : toDMS(p.lat, p.lon)) : esc('—');
      return '<tr><td class="m ix">' + i + '</td><td class="nm">' + esc(r.name) + '</td>' +
        '<td class="m cc">' + cc + '</td>' +
        '<td class="m r">' + altCell(r, c) + '</td><td class="m r">' + dgGsCell(c, r) + '</td><td class="m r">' + dgTos(c, r) + '</td></tr>';
    }).join('');
  }
  return blockHtml('nav', title, navTable(mode, head, body), 'dc-bbt');
}

/* Largeurs du bloc Points de référence (px ; la note, dernière colonne, prend le reste) */
const REF_COLS = {
  mgrs: [50, 262, 236, 84],
  dms:  [50, 224, 290, 84]
};

/* Bloc « Points de référence » : le tableau de la navigation en mode coordonnées (mêmes classes), sans heure */
function refsHead(c, mode) {
  const au = unitLabel(c, 'altitude');
  return '<th>#</th><th>' + esc(t('dc.h.point')) + '</th>' +
    '<th class="cc">' + esc(t(mode === 'mgrs' ? 'dc.h.mgrs' : 'dc.h.coord')) + '</th>' +
    '<th class="r">' + esc(t('dc.h.alt', { u: au })) + '</th>' +
    '<th>' + esc(t('dc.h.note')) + '</th>';
}
function refsTable(mode, head, body) {
  const cols = colsHtml(REF_COLS[mode], 3, body);
  return '<table class="dc-tab dc-nav dc-navc dc-refs">' + cols +
    '<thead><tr>' + head + '</tr></thead><tbody>' + body + '</tbody></table>';
}
function blkRefs(c) {
  const rows = refRows(c);
  if (!rows.length) return '';
  const mode = c.navDisplay.mode === 'dms' ? 'dms' : 'mgrs';
  const head = refsHead(c, mode);
  const body = rows.map((r, i) => {
    const p = parseCoord(r.coord);
    const cc = p ? esc(mode === 'mgrs' ? (toMGRS(p.lat, p.lon) || '—') : toDMS(p.lat, p.lon)) : esc('—');
    return '<tr><td class="m ix">' + String.fromCharCode(65 + i) + '</td><td class="nm">' + esc(r.name) + '</td>' +
      '<td class="m cc">' + cc + '</td>' +
      '<td class="m r">' + altCell(r, c, true) + '</td>' +
      '<td class="nt">' + esc(r.note) + '</td></tr>';
  }).join('');
  return blockHtml('refs', dgBt('dc.b.refs'), refsTable(mode, head, body), 'dc-bbt');
}

/* Bloc « Balises — terrains » (lot mp-dg) : calculé, pleine largeur, après les points de référence ; il n'existe que si un terrain de la carte a des balises connues, sans lignes à compléter */
function blkBeacons(c) {
  const ls = dgBeaconLines(c);
  if (!ls.length) return '';
  const body = ls.map(l =>
    '<tr><td class="ro">' + esc(l.role) + '</td><td class="nm">' + esc(l.name) + '</td><td class="m">' + esc(l.type) + '</td>' +
    '<td class="bc">' + (hasText(l.cs) ? esc(l.cs) : '—') + '</td><td class="m">' + esc(l.value) + '</td><td class="m">' + (hasText(l.rwy) ? esc(l.rwy) : '—') + '</td></tr>').join('');
  return blockHtml('beacons', dgBt('dc.b.beacons'),
    '<table class="dc-tab dc-bcn"><colgroup><col style="width:62px"><col style="width:214px"><col style="width:200px"><col style="width:140px"><col style="width:196px"><col></colgroup>' +
    '<thead><tr><th></th><th>' + esc(t('dc.h.bfield')) + '</th><th>' + esc(t('dc.h.btype')) + '</th><th>' + esc(t('dc.h.bcs')) + '</th><th>' + esc(t('dc.h.bfreq')) + '</th><th>' + esc(t('dc.h.brwy')) + '</th></tr></thead>' +
    '<tbody>' + body + '</tbody></table>', 'dc-bbt');
}

/* Le tableau d'un encadré Radio : une ligne de nom par poste ; rangées alternées recommencées à chaque poste (la 1re surlignée) ;
   filet plein au-dessus du nom de chaque poste sauf le premier (ou de sa 1re rangée s'il n'a pas de nom). */
function radioTable(radios) {
  const rows = radios.map((r, ri) => {
    let s = '';
    if (hasText(r.name)) s += '<tr class="rsep' + (ri ? ' rsep-n' : '') + '"><td class="dc-rname" colspan="4">' + esc(r.name) + '</td></tr>';
    s += r.ch.map((x, k) => {
      const cl = [k % 2 === 0 ? 'z' : '', (k === 0 && ri && !hasText(r.name)) ? 'pn' : '', x.blank ? 'dc-bl' : ''].filter(Boolean).join(' ');
      return '<tr' + (cl ? ' class="' + cl + '"' : '') + '><td>' + (x.nochan || x.blank ? '' : dash(x.channel)) + '</td><td class="us">' + esc(x.label) + '</td>' +
        '<td class="fq">' + (x.blank ? '' : dash(x.frequency)) + '</td><td class="md">' + esc(x.modulation) + '</td></tr>';
    }).join('');
    return s;
  }).join('');
  return '<table class="dc-tab dc-radio"><colgroup><col style="width:58px"><col style="width:178px"><col style="width:195px"><col></colgroup>' +
    '<thead><tr><th>' + esc(t('dc.h.ch')) + '</th><th>' + esc(t('dc.h.use')) + '</th><th>' + esc(t('dc.h.freq')) + '</th><th></th></tr></thead>' +
    '<tbody>' + rows + '</tbody></table>';
}
/* Les postes propres à une carte libre (jamais ceux d'une carte liée : ses canaux viennent du groupe, dgRadioBoxes), avec les seules rangées qui portent un texte : la source commune de l'aperçu et du résumé de la boîte Radio repliée */
function dgRadioOwn(c) {
  return c.gsId ? [] : c.radios.map(r => ({
    name: r.name,
    ch: r.channels.filter(x => anyText(x, ['channel', 'label', 'frequency', 'modulation']))
  })).filter(r => hasText(r.name) || r.ch.length);
}
/* Le nombre de canaux que l'aperçu imprime pour la carte (le bloc Radio : les encadrés du groupe, puis les postes propres) */
function dgRadioCount(c) {
  return dgRadioBoxes(c).reduce((n, b) => n + b.posts.reduce((m, p) => m + p.ch.length, 0), 0) + dgRadioOwn(c).reduce((n, r) => n + r.ch.length, 0);
}
function blkRadio(c) {
  /* carte liée (ou carte libre née d'une carte liée : sa copie figée) : un encadré « RADIO — <TYPE> » par type qui a au moins un canal coché */
  const boxes = dgRadioBoxes(c).map(b => blockHtml('radio', b.title, radioTable(b.posts), 'dc-bbt'));
  const boxHtml = boxes.length > 1 ? '<div class="dc-col">' + boxes.join('') + '</div>' : (boxes[0] || '');
  if (c.gsId) return boxHtml;
  const radios = dgRadioOwn(c);
  if (!radios.length) return boxHtml;
  return boxHtml + blockHtml('radio', dgBt('dc.b.radio'), radioTable(radios), 'dc-bbt');
}

/* Les postes de la page Radios : chacun avec son en-tête, ses canaux sur 3 colonnes (lecture colonne par colonne : 1-7, 8-14, 15-20) */
function blkRadioPage(c) {
  const own = dgRadioOwn(c);
  const radios = dgRadioBoxes(c).reduce((a, b) => a.concat(b.posts.map(p => ({ name: b.title + ' · ' + p.name, ch: p.ch }))), []).concat(own).filter(r => hasText(r.name) || r.ch.length);
  if (!radios.length) return '';
  const head = '<thead><tr><th>' + esc(t('dc.h.ch')) + '</th><th>' + esc(t('dc.h.use')) + '</th><th>' + esc(t('dc.h.freq')) + '</th><th></th></tr></thead>';
  const colg = '<colgroup><col style="width:46px"><col><col style="width:118px"><col style="width:40px"></colgroup>';
  const body = radios.map((r, ri) => {
    const per = Math.max(1, Math.ceil(r.ch.length / 3));
    let cols = '';
    for (let k = 0; k < 3; k++) {
      const part = r.ch.slice(k * per, (k + 1) * per);
      if (!part.length) { cols += '<div></div>'; continue; }
      cols += '<table class="dc-tab dc-radio dc-radio3">' + colg + '<tbody>' + part.map((x, j) =>
        '<tr' + (j % 2 === 0 ? ' class="z"' : '') + '><td>' + (x.nochan ? '' : dash(x.channel)) + '</td><td class="us">' + esc(x.label) + '</td>' +
        '<td class="fq">' + dash(x.frequency) + '</td><td class="md">' + esc(x.modulation) + '</td></tr>').join('') + '</tbody></table>';
    }
    return '<div class="dc-rposte' + (ri ? ' dc-rposte-n' : '') + '">' + (hasText(r.name) ? '<div class="dc-rname">' + esc(r.name) + '</div>' : '') +
      '<div class="dc-rcols">' + cols + '</div></div>';
  }).join('');
  /* une seule ligne d'en-têtes pour toute la page, au-dessus des trois colonnes */
  const heads = '<div class="dc-rcols dc-rheads">' + [0, 1, 2].map(() => '<table class="dc-tab dc-radio dc-radio3">' + colg + head + '</table>').join('') + '</div>';
  return blockHtml('radio', dgBt('dc.b.radio'), heads + body, 'dc-bbt');
}

/* La piste au rendu : une coupure possible après chaque virgule (<wbr>, jamais dans la valeur gardée), jamais dans « 23L/05R » */
function rwyHtml(v) { return hasText(v) ? esc(v).replace(/,/g, ',<wbr>') : '\u2014'; }
/* La fréquence au rendu : l'espace qui précède un « / » est insécable (jamais dans la valeur gardée), la barre reste au bout de la première fréquence */
function freqHtml(v) { return hasText(v) ? esc(v).replace(/ +\//g, '&nbsp;/') : '\u2014'; }
function blkFields(c) {
  const rows = c.fields.filter(f => anyText(f, ['icao', 'name', 'runway', 'frequency']));
  if (!rows.length) return '';
  const body = rows.map(f =>
    '<tr><td class="ro">' + (f.role ? esc(t('dc.role.' + f.role)) : '') + '</td><td class="m">' + dash(f.icao) + '</td>' +
    '<td class="nm">' + esc(f.name) + '</td><td class="m">' + rwyHtml(f.runway) + '</td><td class="m">' + freqHtml(f.frequency) + '</td></tr>').join('');
  return blockHtml('fields', dgBt('dc.b.fields'),
    '<table class="dc-tab dc-fields"><colgroup><col style="width:56px"><col style="width:76px"><col><col style="width:54px"><col style="width:104px"></colgroup>' +
    '<thead><tr><th></th><th>' + esc(t('dc.h.icao')) + '</th><th>' + esc(t('dc.h.name')) + '</th><th>' + esc(t('dc.h.rwy')) + '</th><th>' + esc(t('dc.h.freq')) + '</th></tr></thead>' +
    '<tbody>' + body + '</tbody></table>', 'dc-bbt');
}

function blkWeather(c) {
  const w = c.weather;
  const vals = [['dc.w.wind', w.wind], ['dc.w.vis', w.visibility], ['dc.w.qnh', w.qnh], ['dc.w.clouds', w.clouds]];
  const hasV = vals.some(v => hasText(v[1]));
  if (!hasText(w.metar) && !hasV) return '';
  const pair = v => hasText(v[1])
    ? '<div class="wp"><span class="wl">' + esc(t(v[0])) + '</span><span class="wv">' + esc(v[1]) + '</span></div>'
    : '<div class="wp wp0"></div>';
  let b = '';
  if (hasText(w.metar)) b += '<div class="dc-metar">' + esc(w.metar) + '</div>';
  if (hasV) {
    let cells = '';
    if (hasText(w.wind) || hasText(w.visibility)) cells += pair(vals[0]) + pair(vals[1]);
    if (hasText(w.qnh) || hasText(w.clouds)) cells += pair(vals[2]) + pair(vals[3]);
    b += '<div class="dc-wgrid">' + cells + '</div>';
  }
  return blockHtml('weather', dgBt('dc.b.weather'), b);
}

function blkFuel(c) {
  const mu = unitLabel(c, 'mass');
  const typed = v => hasText(v) ? dgMassShow(v) + ' ' + mu : '';
  const calc = (kg, unc) => kg === null ? '' : dgMassCalc(kg) + ' ' + mu + (unc ? ' + ?' : '');
  const lots = dgFuelView(c);
  /* une rangée CARBURANT | POIDS par lot (ou celle de la saisie), puis JOKER | BINGO ; une valeur absente laisse sa moitié vide, une rangée sans valeur ne s'imprime pas */
  const rows = (lots === null
    ? [{ k: ['dc.fuelqty', 'dc.weight'], sfx: '', v: [typed(c.fuel.amount), typed(c.fuel.weight)] }]
    : lots.map(l => ({ k: ['dc.fuelqty', 'dc.weight'], sfx: lots.length > 1 ? ' \u00b7 ' + dgRanks(l.ranks) : '', v: [calc(l.fuel, false), calc(l.weight, l.unc)] }))
  ).concat([{ k: ['dc.joker', 'dc.bingo'], sfx: '', v: [typed(c.fuel.joker), typed(c.fuel.bingo)] }]).filter(r => r.v[0] !== '' || r.v[1] !== '');
  const fcLoad = (c.gsId || dgFrozen(c)) && c.loadoutFc ? dgLoadCardHtml(c) : '';
  const linked = !!((c.gsId || dgFrozen(c)) && c.loadoutFc);       /* case cochée d'une carte liée ou figée : l'aperçu suit l'éditeur, les lignes saisies ne s'impriment pas */
  const load = linked ? (fcLoad ? [''] : []) : c.loadout.filter(hasText);
  if (!rows.length && !load.length) return '';
  let b = '<div class="dc-fuelwrap">';
  if (rows.length) {
    b += '<div class="dc-fuel">' + rows.map(r => r.v.map((v, i) => v === '' ? '<div></div>' :
      '<div class="dc-fp"><span class="fl">' + esc(t(r.k[i]) + r.sfx) + '</span><span class="fv">' + esc(v) + '</span></div>').join('')).join('') + '</div>';
  }
  if (load.length) {
    b += fcLoad || '<ul class="dc-load">' + load.map(l => '<li><span class="bl">▪</span><span class="lx">' + esc(l) + '</span></li>').join('') + '</ul>';
  }
  b += '</div>';
  const title = [rows.length ? dgBt('dc.b.fuel') : '', load.length ? dgBt('dc.b.loadout') : ''].filter(Boolean).join(' · ');
  return blockHtml('fuel', title, b);
}

function blkThreats(c) {
  const th = c.threats.filter(hasText);
  const notes = c.notes.trim();
  if (!th.length && !notes) return '';
  let b = '';
  if (th.length) b += '<div class="dc-chips">' + th.map(x => '<span class="dc-chip">' + esc(x) + '</span>').join('') + '</div>';
  if (notes) b += '<div class="dc-notes">' + esc(notes) + '</div>';
  const title = [th.length ? dgBt('dc.b.threats') : '', notes ? dgBt('dc.b.notes') : ''].filter(Boolean).join(' · ');
  return blockHtml('threats', title, b);
}

/* ----- Boîtes vides (lot mp-dg-cases-vides) : une boîte que le rendu ci-dessus ne montre pas (aucune donnée) garde ses titres et quelques
   lignes vides, à compléter à la main ; elle n'est jamais retirée. Une boîte qui a une donnée garde le rendu ci-dessus. ----- */
const BLANK_ROWS = { steps: 3, crew: 4, nav: 5, refs: 2, radio: 4, loadout: 2, notes: 2 };
function blankRows(n, cells) {
  let s = '';
  for (let i = 0; i < n; i++) s += '<tr class="dc-bl">' + cells.map(cl => '<td' + (cl ? ' class="' + cl + '"' : '') + '></td>').join('') + '</tr>';
  return s;
}

function blkMissionBlank(c) {
  let b = '<p class="dc-obj dc-bl"></p><ol class="dc-steps">';
  for (let i = 1; i <= BLANK_ROWS.steps; i++) b += '<li class="dc-bl"><span class="n">' + i + '.</span><span class="x"></span></li>';
  return blockHtml('mission', dgBt('dc.b.mission'), b + '</ol>');
}

function blkTimesBlank(c) {
  const rows = c.times.filter(x => hasText(x.label));
  const b = '<div class="dc-times">' + rows.map(x =>
    '<div class="dc-trow dc-bl"><span class="dc-tl">' + esc(x.label) + '</span><span class="dc-tv"></span></div>').join('') + '</div>';
  return blockHtml('times', dgBt('dc.b.times'), b);
}

function blkCrewBlank(c) {
  const hd = crewHead(true);
  return blockHtml('crew', dgBt('dc.b.crew'),
    '<table class="dc-tab dc-crew"><colgroup>' + hd.cols + '</colgroup><thead><tr>' + hd.h + '</tr></thead><tbody>' +
    blankRows(BLANK_ROWS.crew, ['nm', 'm', 'm', 'm']) + '</tbody></table>', 'dc-bbt');
}

function blkNavBlank(c) {
  const mode = dgNavMode(c);
  const head = navHead(c, mode, t('dc.h.course'));
  const cells = mode === 'course' ? ['m ix', 'nm', 'm r', 'm r', 'm r', 'm r', 'm r'] : mode === 'diss' ? ['m ix', 'nm', 'm r', 'm r', 'm r', 'm r', 'm r', 'm r', 'm r'] : ['m ix', 'nm', 'm cc', 'm r', 'm r', 'm r'];
  return blockHtml('nav', dgBt('dc.b.nav'), navTable(mode, head, blankRows(BLANK_ROWS.nav, cells)), 'dc-bbt');
}

function blkRefsBlank(c) {
  const mode = c.navDisplay.mode === 'dms' ? 'dms' : 'mgrs';
  return blockHtml('refs', dgBt('dc.b.refs'), refsTable(mode, refsHead(c, mode), blankRows(BLANK_ROWS.refs, ['m ix', 'nm', 'm cc', 'm r', 'nt'])), 'dc-bbt');
}

function blkRadioBlank(c) {
  const ch = [];
  for (let i = 0; i < BLANK_ROWS.radio; i++) ch.push({ blank: true, channel: '', label: '', frequency: '', modulation: '' });
  return blockHtml('radio', dgBt('dc.b.radio'), radioTable([{ name: '', ch: ch }]), 'dc-bbt');
}

function blkFieldsBlank(c) {
  const body = ['dep', 'arr', 'alt'].map(r =>
    '<tr class="dc-bl"><td class="ro">' + esc(t('dc.role.' + r)) + '</td><td class="m"></td><td class="nm"></td><td class="m"></td><td class="m"></td></tr>').join('');
  return blockHtml('fields', dgBt('dc.b.fields'),
    '<table class="dc-tab dc-fields dc-blank"><colgroup><col style="width:56px"><col style="width:76px"><col><col style="width:54px"><col style="width:104px"></colgroup>' +
    '<thead><tr><th></th><th>' + esc(t('dc.h.icao')) + '</th><th>' + esc(t('dc.h.name')) + '</th><th>' + esc(t('dc.h.rwy')) + '</th><th>' + esc(t('dc.h.freq')) + '</th></tr></thead>' +
    '<tbody>' + body + '</tbody></table>', 'dc-bbt');
}

function blkWeatherBlank(c) {
  const b = '<div class="dc-wgrid">' + ['dc.w.wind', 'dc.w.vis', 'dc.w.qnh', 'dc.w.clouds'].map(k =>
    '<div class="wp dc-bl"><span class="wl">' + esc(t(k)) + '</span><span class="wv"></span></div>').join('') + '</div>';
  return blockHtml('weather', dgBt('dc.b.weather'), b);
}

function blkFuelBlank(c) {
  let b = '<div class="dc-fuelwrap dc-fblank"><div class="dc-fuel">' + ['dc.fuelqty', 'dc.weight', 'dc.joker', 'dc.bingo'].map(k =>
    '<div class="dc-fp dc-bl"><span class="fl">' + esc(t(k)) + '</span><span class="fv"></span></div>').join('') + '</div><ul class="dc-load">';
  for (let i = 0; i < BLANK_ROWS.loadout; i++) b += '<li class="dc-bl"><span class="lx"></span></li>';
  return blockHtml('fuel', dgBt('dc.b.fuel') + ' · ' + dgBt('dc.b.loadout'), b + '</ul></div>');
}

function blkThreatsBlank(c) {
  let b = '';
  for (let i = 0; i < BLANK_ROWS.notes; i++) b += '<div class="dc-notes dc-bl"></div>';
  return blockHtml('threats', dgBt('dc.b.threats') + ' · ' + dgBt('dc.b.notes'), b);
}

function rowHtml(cls, cells) {
  const live = cells.filter(Boolean);
  if (!live.length) return '';
  return '<div class="dc-row ' + cls + (live.length > 1 ? ' dc-two' : '') + '">' + live.join('') + '</div>';
}

/* Le groupe de l'en-tête : déduit des lignes, chaque type avec son nombre (« 1 × Mi-24P + 1 × Mi-8MT ») ; sinon « n × A », « A » seul, « GROUPE DE n », ou rien */
function groupText(c) {
  const d = deduceGroup(c);
  if (d) return d.types.map(x => x[1] + ' \u00d7 ' + gameAircraftName(x[0])).join(' + ');
  const p = partialGroup(c);
  if (p) return p.types.map(x => x[1] + ' \u00d7 ' + gameAircraftName(x[0])).join(' + ') + ' + ' + p.unknown + ' \u00d7 ?';
  const a = dgAircraftShown(c).trim(), n = c.flight.count;
  if (hasText(a)) return (n != null && a.indexOf('+') < 0) ? n + ' \u00d7 ' + a : a;
  return n != null ? t('dc.flightOf', { n: n }) : '';
}

/* Une heure imprimée : la valeur rognée ; « h:mm » ou « hh:mm » valide (heures 0 à 23, minutes 0 à 59) reçoit un L, l'heure locale du théâtre (08:00 → 08:00L) ; toute autre valeur (08:00Z, 10:00 L, 0800, 24:00, 99:99) s'imprime telle quelle ; vide : rien (ni séparateur) */
function fmtTimeL(v) { const s = String(v === undefined || v === null ? '' : v).trim(); return /^([01]?\d|2[0-3]):[0-5]\d$/.test(s) ? s + 'L' : s; }
function headMain(c) {
  const f = c.flight, m = c.meta;
  const cartes = uiCartes();       /* Salle des cartes : la tâche telle que le dictionnaire la donne, l'opération et la mission en casse de titre si elles sont saisies toutes en capitales, sinon telles que tapées */
  const sub = [
    groupText(c),
    cartes ? f.task.trim() : f.task.trim().toUpperCase()
  ].filter(hasText).join(' · ');
  let opTxt = '';
  if (hasText(m.operation)) {
    if (cartes) { const tp = t('dc.operation', { op: '\u0001' }).split('\u0001'); opTxt = uiTitleCase(tp[0]) + uiUserCase(m.operation.trim()) + tp.slice(1).join(''); }
    else opTxt = t('dc.operation', { op: m.operation.trim() });
  }
  const op = [opTxt, cartes ? uiUserCase(m.mission.trim()) : m.mission.trim()].filter(hasText).join(' · ');
  const dt = [fmtDate(m.date).trim(), fmtTimeL(m.time)].filter(hasText).join(' · ');
  let r = '<div class="dc-ttl">' + esc(t('dc.title')) + '</div>';
  if (op) r += '<div class="dc-op">' + esc(op) + '</div>';
  if (dt) r += '<div class="dc-dt">' + esc(dt) + '</div>';
  if (f.threat) r += '<div class="dc-pill thr-' + f.threat + '">' + esc(t('dc.thr.' + f.threat)) + '</div>';
  return '<div class="dc-head"><div class="dc-hl"><div class="dc-cs">' + esc(f.callsign.trim()) + '</div><div class="dc-sub">' + esc(sub) +
    '</div></div><div class="dc-hr">' + r + '</div></div>';
}

function headNav(c) {
  return '<div class="dc-head dc-head2"><div class="dc-hl"><div class="dc-cs">' + esc(c.flight.callsign.trim()) + '</div></div>' +
    '<div class="dc-hr"><div class="dc-ttl">' + esc(t('dc.page2')) + '</div></div></div>';
}

function headRadios(c) {
  return '<div class="dc-head dc-head2"><div class="dc-hl"><div class="dc-cs">' + esc(c.flight.callsign.trim()) + '</div></div>' +
    '<div class="dc-hr"><div class="dc-ttl">' + esc(t('dc.pageR')) + '</div></div></div>';
}

/* Une page de datacard. kind : 'main' (page 1), 'nav' (page de navigation), 'bcn' (page des seules balises, en-tête réduit) ou 'radios' (page Radios, la dernière) ; noRadio : la page 1 sans le bloc Radio.
   withNav : la navigation est sur cette page ; withRefs : les points de référence aussi (après la navigation) ; withBcn : le bloc des balises aussi (après les références). */
function pageHtml(c, mode, p, N, kind, withNav, withRefs, noRadio, withBcn) {
  const cls = esc(classifLabel(c));
  const pg = p + ' / ' + N;
  const top = '<div class="dc-top"><span>' + cls + '</span><span>' + esc(c.meta.docRef.trim()) + '</span><span>' + pg + '</span></div>';
  const opm = [c.meta.operation.trim(), c.meta.mission.trim()].filter(hasText).join(' ');
  const footL = [t('dc.title'), c.flight.callsign.trim(), opm].filter(hasText).join(' · ');
  const foot = '<div class="dc-foot"><span>' + esc(footL) + '</span><span>' + cls + '</span><span>' + pg + '</span></div>';
  let head, body;
  if (kind === 'radios') {
    head = headRadios(c);
    body = rowHtml('dc-r3', [blkRadioPage(c)]);
  } else if (kind === 'bcn') {
    head = headNav(c);
    body = rowHtml('dc-r3', [blkBeacons(c)]);
  } else if (kind === 'nav') {
    head = headNav(c);
    body = (withNav ? rowHtml('dc-r3', [blkNav(c) || blkNavBlank(c)]) : '') + (withRefs ? rowHtml('dc-r3', [blkRefs(c) || blkRefsBlank(c)]) : '') + (withBcn ? rowHtml('dc-r3', [blkBeacons(c)]) : '');
  } else {
    head = headMain(c);
    const fields = blkFields(c) || blkFieldsBlank(c), weather = blkWeather(c) || blkWeatherBlank(c);
    const col = '<div class="dc-col">' + fields + weather + '</div>';
    body = rowHtml('dc-r1', [blkMission(c) || blkMissionBlank(c), blkTimes(c) || blkTimesBlank(c)]) +
      rowHtml('dc-r2', [blkCrew(c) || blkCrewBlank(c)]) +
      (withNav ? rowHtml('dc-r3', [blkNav(c) || blkNavBlank(c)]) : '') +
      (withRefs ? rowHtml('dc-r3', [blkRefs(c) || blkRefsBlank(c)]) : '') +
      (withBcn ? rowHtml('dc-r3', [blkBeacons(c)]) : '') +
      rowHtml('dc-r4', [noRadio ? '' : (blkRadio(c) || blkRadioBlank(c)), col]) +
      rowHtml('dc-r5', [blkFuel(c) || blkFuelBlank(c)]) +
      rowHtml('dc-r6', [blkThreats(c) || blkThreatsBlank(c)]);
  }
  return '<article class="dc-page" data-mode="' + mode + '">' + top + head + '<div class="dc-body">' + body + '</div>' + foot + '</article>';
}

/* ----- Découpage en pages : décidé à la mesure du rendu, jamais à un compte de lignes ----- */
const layoutCache = new Map();

function overflowsHtml(html) {
  const m = document.getElementById('measure-root');
  m.innerHTML = html;
  let over = false;
  const b = m.querySelector('.dc-body');
  if (b) {
    const rows = b.querySelectorAll(':scope > .dc-row');
    const last = rows.length ? rows[rows.length - 1] : null;
    if (b.scrollHeight > b.clientHeight + 1) over = true;
    if (last && last.getBoundingClientRect().bottom > b.getBoundingClientRect().bottom - 8) over = true;
  }
  m.innerHTML = '';
  return over;
}

/* Découpage d'une carte, toujours décidé à la mesure du rendu. plan.split : deux pages ; plan.p2 : ce que porte la page 2
   (« refs » : les seules références ; « navrefs » : la navigation puis les références, ou la navigation seule sans référence) ;
   plan.noRefs : une seule page, sans le bloc des références, qui sont vides et ne tiennent pas en page 1.
   nr : la page 1 sans le bloc Radio. */
function planBase(c, nr) {
  const plan = { split: false, overflow: false, overflow2: false, p2: 'navrefs' };
  /* La navigation et les points de référence sont toujours présents (vides : leurs titres et leurs lignes à remplir). Une navigation qui a une donnée
     ne part jamais en page 2 à cause de références ; des références vides, elles, ne font pas de page 2 à elles seules (cas 2 sans donnée : elles s'effacent). */
  const dataNav = navRows(c).length > 0;
  /* 1 · tout tient en page 1 (navigation puis références) ; 2 · (navigation avec une donnée) la page 1 avec la navigation seule tient : les références,
     passent seules en page 2 si elles ont une donnée, sinon elles s'effacent (une seule page) ; 3 · page 1 sans navigation ni références, page 2 avec la navigation puis les références */
  if (overflowsHtml(pageHtml(c, 'day', 1, 1, 'main', true, true, nr))) {
    plan.split = true;
    if (dataNav && !overflowsHtml(pageHtml(c, 'day', 1, 2, 'main', true, false, nr))) {
      /* des références vides ne font jamais une page à elles seules : une page, la navigation sans leur bloc (plan.noRefs) */
      if (refRows(c).length) plan.p2 = 'refs';
      else { plan.split = false; plan.noRefs = true; }
    } else {
      plan.overflow = overflowsHtml(pageHtml(c, 'day', 1, 2, 'main', false, false, nr));
      plan.overflow2 = overflowsHtml(pageHtml(c, 'day', 2, 2, 'nav', true, true));   /* page 2 : la navigation puis les références */
    }
  }
  return plan;
}

/* Tant que le bloc Radio tient en page 1, rien ne change. Sinon (la page 1 déborde même sans la navigation, et elle ne déborde plus sans le bloc Radio),
   le bloc Radio forme une page à lui, la dernière : plan.radioPage ; plan.overflowR : cette page déborde. */
/* La zone de mesure a-t-elle une taille ? Dans un cadre caché (module du shell passé au second plan) elle n'en a pas : rien n'y est mesuré, rien n'est mis en cache */
function dgMeasurable() { return document.getElementById('measure-root').getBoundingClientRect().width > 0; }
function planCard(c) {
  if (!dgMeasurable()) return { split: false, overflow: false, overflow2: false, p2: 'navrefs', radioPage: false, overflowR: false, unmeasured: true };       /* plan provisoire : ni alerte ni cache ; l'aperçu se refait quand le cadre redevient visible */
  const bcn = dgBeaconLines(c).length > 0;       /* les balises dépendent du théâtre, qui n'est pas dans la carte : il entre dans la clé d'une carte qui en a (sans balises, la clé d'avant) */
  const key = CURRENT_LANG + '|' + JSON.stringify(c) + (bcn ? '|' + dgTheatre() : '') + (uiCartes() ? '|cartes' : uiArchives() ? '|archives' : '');
  if (layoutCache.has(key)) return layoutCache.get(key);
  let plan = planBase(c, false);
  plan.radioPage = false; plan.overflowR = false;
  if (plan.overflow && blkRadio(c) !== '') {
    const alt = planBase(c, true);
    if (!alt.overflow) {
      plan = alt;
      plan.radioPage = true;
      plan.overflowR = overflowsHtml(pageHtml(c, 'day', plan.split ? 3 : 2, plan.split ? 3 : 2, 'radios', false, false));
    }
  }
  if (bcn) planBeacons(c, plan);
  if (layoutCache.size > 80) layoutCache.clear();
  layoutCache.set(key, plan);
  return plan;
}

/* La place du bloc des balises (lot mp-dg), quand la carte en a un : il suit les points de référence. Sur le plan d'avant (plan.radioPage : la page 1 sans le bloc Radio) :
   une page (la page 1 porte navigation et références) : la page 1 avec les balises tient → plan.bcn = 'p1' ; sinon une page 2 ne porte que les balises → 'own' ;
   deux pages : la page 2 (celle des références) avec les balises tient → 'p2' ; sinon, si elle tient sans elles, les balises forment une page à elles, juste après → 'own' ; sinon elles y restent → 'p2'.
   plan.overflowB : la page des seules balises déborde. Sans bloc des balises, le plan reste celui d'avant, sans ces clés. */
function planBeacons(c, plan) {
  const nr = plan.radioPage;
  if (!plan.split) plan.bcn = overflowsHtml(pageHtml(c, 'day', 1, 1, 'main', true, !plan.noRefs, nr, true)) ? 'own' : 'p1';
  else {
    const nav = plan.p2 !== 'refs';
    plan.bcn = overflowsHtml(pageHtml(c, 'day', 2, 2, 'nav', nav, true, false, true)) && !overflowsHtml(pageHtml(c, 'day', 2, 2, 'nav', nav, true, false, false)) ? 'own' : 'p2';
  }
  plan.overflowB = plan.bcn === 'own' && overflowsHtml(pageHtml(c, 'day', 2, 2, 'bcn', false, false, false, false));
  return plan;
}

/* Les pages d'une carte, dans un mode donné */
/* Les pages d'une carte : ses temps de route se calculent une fois pour tout le rendu */
function cardPages(c, mode) {
  const keep = [DGT.c, DGT.rt];
  DGT.c = c; DGT.rt = dgRTcalc(c);
  try { return cardPagesOf(c, mode); } finally { DGT.c = keep[0]; DGT.rt = keep[1]; }
}
function cardPagesOf(c, mode) {
  const plan = planCard(c);
  const rp = plan.radioPage, nr = rp;
  const b1 = plan.bcn === 'p1', b2 = plan.bcn === 'p2', bo = plan.bcn === 'own';       /* les balises : en page 1, sur la page des références, ou sur une page à elles juste après */
  const N = (plan.split ? 2 : 1) + (bo ? 1 : 0) + (rp ? 1 : 0);
  const pages = plan.split
    ? (plan.p2 === 'refs'
      ? [pageHtml(c, mode, 1, N, 'main', true, false, nr), pageHtml(c, mode, 2, N, 'nav', false, true, false, b2)]
      : [pageHtml(c, mode, 1, N, 'main', false, false, nr), pageHtml(c, mode, 2, N, 'nav', true, true, false, b2)])
    : [pageHtml(c, mode, 1, N, 'main', true, !plan.noRefs, nr, b1)];
  if (bo) pages.push(pageHtml(c, mode, pages.length + 1, N, 'bcn', false, false));
  if (rp) pages.push(pageHtml(c, mode, N, N, 'radios', false, false));
  return { plan, pages: uiArchives() ? dgArNumber(pages) : pages };
}

/* Archives : les blocs se numérotent d'une page à l'autre. Le compte de départ d'une page suivante est écrit dans son HTML : exportée seule ou imprimée, elle le garde */
function dgArNumber(pages) {
  let n = 0;
  return pages.map(h => {
    const out = n ? h.replace('<div class="dc-body">', '<div class="dc-body" style="counter-reset: bloc ' + n + '">') : h;
    n += h.split('<section class="dc-block"').length - 1;
    return out;
  });
}

/* Archives : ses polices arrivent avec le thème (le shell les pose dans le cadre de l'outil) et leur chasse change le découpage. Elles sont demandées au changement de thème et avant tout export ; le découpage se refait alors */
const DG_AR_FONTS = ["400 14px 'Courier Prime'", "700 14px 'Courier Prime'", "800 18px 'Big Shoulders Stencil Display'", "500 14px 'Barlow Condensed'", "600 14px 'Barlow Condensed'"];
async function dgArReady() {
  if (!uiArchives() || !document.fonts || !document.fonts.load) return false;
  await Promise.all(DG_AR_FONTS.map(f => document.fonts.load(f).catch(() => null)));
  await document.fonts.ready;
  layoutCache.clear();
  return true;
}

/* ============= APERÇU ============= */
function renderPreview() {
  dgeBeforeRedraw();
  azKeep();       /* au téléphone, en plein écran : l'endroit regardé, avant de remplacer les pages */
  const c = curCard();
  const res = cardPages(c, dgMode());
  DG_UI.needLayout = !!res.plan.unmeasured;
  document.getElementById('preview').innerHTML = res.pages.map(h => '<div class="dc-sheet">' + h + '</div>').join('');
  const warn = document.getElementById('dc-warn');
  if (res.plan.overflow) { warn.textContent = t('warn.overflow'); warn.hidden = false; }
  else if (res.plan.overflow2) { warn.textContent = t('warn.overflow2'); warn.hidden = false; }
  else if (res.plan.overflowB) { warn.textContent = t('warn.overflowB'); warn.hidden = false; }
  else if (res.plan.overflowR) { warn.textContent = t('warn.overflowR'); warn.hidden = false; }
  else { warn.textContent = ''; warn.hidden = true; }
  applyPreviewScale();
  dgeRendered();
}

function dgRelayout() { if (DG_UI.needLayout && dgMeasurable()) renderPreview(); }

/* La poignée entre l'éditeur et l'aperçu (cols_block.py) change la place de l'aperçu : comme un changement de largeur de la fenêtre, une saisie ouverte sur la page est validée et le survol effacé, puis l'échelle se refait */
function dgColsWidth(w, changed) {
  if (changed === false) { applyPreviewScale(); return; }      /* l'outil revient d'une absence, la largeur est la même : seule l'échelle se refait, une saisie ouverte reste ouverte */
  if (DGE.ed) dgeClose(true);
  dgeRendered();
  applyPreviewScale();
}

function applyPreviewScale() {
  const wrap = document.getElementById('preview-wrap');
  const prev = document.getElementById('preview');
  const cs = getComputedStyle(wrap);
  const avail = wrap.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
  if (!(avail > 0)) return;
  const az = azScale(avail);       /* au téléphone en plein écran : le niveau du zoom (apercu_zoom_block.py) ; sinon null, et la règle de l'outil vaut */
  const s = az || Math.max(0.2, Math.min(DG_FULL ? DG_FULL_MAX : 1, avail / PAGE_W));       /* en plein écran la page grandit jusqu'à × 1,5 */
  prev.style.setProperty('--s', s.toFixed(4));
  const fb = document.getElementById('dg-full-btn');
  wrap.classList.toggle('fb-clear', !az && !!fb && parseFloat(cs.paddingLeft) + Math.max(0, (avail - PAGE_W * s) / 2) < 12 + fb.offsetWidth);      /* le bouton plein écran ne couvre jamais la page */
  azPlaced();
}

/* ============= LA DATACARD SUR TOUTE LA FENÊTRE (lot mp-dg-saisie-listes) =============
   Le bouton (hors de #preview, frère de #preview-wrap) cache l'éditeur et la poignée (à partir de 1 024 px) ou la barre d'onglets (sous 1 024 px) : body.dg-full, en CSS ; la barre du haut reste.
   L'état est en mémoire (DG_FULL) : rien n'est écrit (ni dg_cols_v1, ni rien d'autre) ; un rechargement revient à l'éditeur ; un autre outil puis le retour gardent l'état (la page du DG reste en vie sous le shell).
   Ce qui demande l'éditeur (une cible qui n'est pas une case simple, « ✎ Modifier … ») quitte d'abord le plein écran (dgFullSet(false)), puis ouvre la section. */
const DG_FULL_MAX = 1.5;
const DG_FULL_ICON = {
  on: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M2 7V2h5M11 2h5v5M16 11v5h-5M7 16H2v-5"/></svg>',
  off: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M7 2v5H2M16 7h-5V2M11 16v-5h5M2 11h5v5"/></svg>'
};
let DG_FULL = false;
function dgFullSync() {
  const b = document.getElementById('dg-full-btn');
  if (!b) return;
  const lbl = t(DG_FULL ? 'dg.fullOff' : 'dg.full');
  if (b.getAttribute('aria-pressed') !== String(DG_FULL) || !b.firstChild) b.innerHTML = DG_FULL_ICON[DG_FULL ? 'off' : 'on'];
  b.setAttribute('aria-pressed', DG_FULL ? 'true' : 'false');
  b.title = lbl;
  b.setAttribute('aria-label', lbl);
}
function dgFullSet(on) {
  on = !!on;
  if (on === DG_FULL) return;
  dgeBeforeRedraw();       /* une saisie ouverte se valide d'abord */
  dgeRendered();           /* la marque et le survol s'effacent */
  const w = dgeWrap(), s0 = dgeScale(), top = w.scrollTop;
  DG_FULL = on;
  document.body.classList.toggle('dg-full', on);
  dgFullSync();
  applyPreviewScale();
  const s1 = dgeScale();
  if (!azOn() && s1 !== s0) w.scrollTop = top * s1 / s0;       /* l'aperçu garde la même partie de la page en vue (au zoom du téléphone, apercu_zoom_block.py la place) */
}
function dgFullBind() {
  document.getElementById('dg-full-btn').addEventListener('click', () => dgFullSet(!DG_FULL));
  azInit({ wrap: dgeWrap(), pages: '.dc-sheet', pageW: PAGE_W, open: 0.62, full: () => DG_FULL, apply: applyPreviewScale, moved: dgeMarkPut,
    exit: () => dgFullSet(false), exitKey: 'dg.fullOff', icon: DG_FULL_ICON.off, btn: document.getElementById('dg-full-btn') });
  /* Échap rend l'éditeur quand rien d'autre ne prend la touche : une case ouverte (elle l'annule), un menu, une liste au thème, une fenêtre gardent la leur */
  document.addEventListener('keydown', ev => {
    if (ev.key !== 'Escape' || ev.defaultPrevented || !DG_FULL || DGE.ed || MN.cur || TBM.cur || uiModalsOpen().length) return;
    ev.preventDefault();
    dgFullSet(false);
  });
  dgFullSync();
}

/* ============= SAISIE SUR LA DATACARD (lot mp-dg) =============
   Le HTML de l'aperçu (#preview) ne porte rien de plus : le lien entre un endroit cliqué et son champ se calcule ici (la boîte data-block, le rang de la ligne, l'élément cliqué).
   Le contour et le ✎ du survol, les champs de saisie, l'infobulle et le bouton du téléphone sont posés dans .preview-wrap, au-dessus de l'aperçu, et retirés ensuite ;
   l'export PNG et l'impression refont leurs pages depuis l'état (cardPages) et n'en portent jamais.
   Côte à côte (DG_TABS ne correspond pas), à la souris ou au pavé tactile (uiFinePointer) : un clic n'importe où dans une boîte ouvre sur place la valeur la plus proche (dgeValues, dgeNearest), la valeur s'écrit dans le champ de l'éditeur (input puis change, comme au clavier) ; le titre ouvre la section ; une valeur calculée ne s'ouvre pas.
   Côte à côte au doigt (sans pointeur précis qui survole) : un appui sur une valeur ouvre la section de l'éditeur et met le focus sur le champ du même chemin (dgeOpen), rien ne s'écrit dans l'aperçu, rien ne survole.
   En onglets : toucher une boîte la marque et fait paraître « ✎ Modifier <boîte> », qui ouvre l'onglet, la section et le champ ; rien ne s'écrit sur place. */
const DGE = { hov: null, hovEl: null, hovA: null, ed: null, mark: null, flash: null, pend: null, skip: 0, tap: null, mp: null, raf: 0, calc: null };
const DGE_AMBER = '#c0892a';
function dgeWrap() { return document.getElementById('preview-wrap'); }
/* Le rectangle d'un élément dans la zone défilante de l'aperçu (px de l'écran, défilement compris) */
function dgeRect(el) {
  const w = dgeWrap(), wr = w.getBoundingClientRect(), r = el.getBoundingClientRect();
  return { x: r.left - wr.left - w.clientLeft + w.scrollLeft, y: r.top - wr.top - w.clientTop + w.scrollTop, w: r.width, h: r.height };
}
function dgeScale() { const v = parseFloat(document.getElementById('preview').style.getPropertyValue('--s')); return v > 0 ? v : 1; }
function dgePut(el, x, y, w, h) {
  el.style.left = x + 'px'; el.style.top = y + 'px';
  if (w != null) el.style.width = w + 'px';
  if (h != null) el.style.height = h + 'px';
}
/* La boîte sous un élément de l'aperçu : un bloc, l'en-tête ou le bandeau du haut d'une page ; null ailleurs (pied, marges) */
function dgeZone(el) {
  const prev = document.getElementById('preview');
  if (!el || !el.closest || !prev.contains(el)) return null;
  const z = el.closest('.dc-block, .dc-head, .dc-top');
  return z && prev.contains(z) ? z : null;
}
/* Le titre imprimé d'une boîte (le bouton du téléphone) */
function dgeTitle(z) {
  if (z.classList.contains('dc-top')) return t('sec.meta').toUpperCase();       /* sans titre imprimé : le nom de la section, en capitales comme les titres des boîtes */
  if (z.classList.contains('dc-head')) return t(z.classList.contains('dc-head2') ? 'sec.group' : 'sec.header').toUpperCase();
  const h = z.querySelector(':scope > .dc-bh');
  return h ? h.textContent : '';
}
function dgeIdx(el, sel) { return Array.prototype.indexOf.call(el.parentNode.querySelectorAll(':scope > ' + sel), el); }
/* Les champs de l'éditeur (Navigation) d'une ligne d'Horaires de l'aperçu : la valeur (l'heure du point pour une ligne liée, « times.i.value » pour la Mise en route et les horaires autres) et le libellé (les horaires autres seulement) ; null : pas de champ propre */
function dgTimeEdPaths(c, i, rt) {
  const x = c.times[i];
  if (dgPtOf(rt, x) >= 0) { const j = c.nav.findIndex(l => l.pid === x.pid); return { value: j >= 0 ? 'nav.' + j + '.tos' : null, label: null }; }
  return { value: 'times.' + i + '.value', label: x.role === 'su' ? null : 'times.' + i + '.label' };
}
/* Le rang dans la liste de l'état de la k-ième rangée montrée (le rendu saute les rangées vides : elles sont comptées ici) */
function dgeNth(arr, keep, k) {
  let n = -1;
  for (let i = 0; i < arr.length; i++) if (keep(arr[i]) && ++n === k) return i;
  return -1;
}
/* Les chemins des cases de la boîte Carburant, dans l'ordre du rendu (blkFuel) : deux par rangée montrée, null pour une valeur calculée d'après le FC */
function dgeFuelPaths(c) {
  const lots = dgFuelView(c), f = c.fuel;
  const rows = (lots === null ? [{ p: ['fuel.amount', 'fuel.weight'], v: [f.amount, f.weight] }]
    : lots.map(l => ({ p: [null, null], v: [l.fuel === null ? '' : 'x', l.weight === null ? '' : 'x'] })))
    .concat([{ p: ['fuel.joker', 'fuel.bingo'], v: [f.joker, f.bingo] }]).filter(r => hasText(r.v[0]) || hasText(r.v[1]));
  return [].concat.apply([], rows.map(r => r.p));
}
/* Les clés des cases de la boîte Météo, dans l'ordre du rendu (blkWeather) */
function dgeWeatherKeys(c) {
  const w = c.weather, out = [];
  if (hasText(w.wind) || hasText(w.visibility)) out.push('wind', 'visibility');
  if (hasText(w.qnh) || hasText(w.clouds)) out.push('qnh', 'clouds');
  return out;
}
/* Le lien d'un endroit cliqué : { sec, title, zone } et, pour une case simple, paths (les chemins de l'éditeur, dans l'ordre affiché), anchor (l'élément recouvert), align, minW, multi ;
   sinon sel : le champ de l'éditeur à focaliser (le rang d'une liste : sa ligne .li), ou rien (la section seule) */
function dgeTargetBase(el, z) {
  const c = curCard(), base = { zone: z, title: dgeTitle(z) };
  const simple = (sec, paths, anchor, align, minW, multi) => Object.assign(base, { sec: sec, paths: paths, anchor: anchor, align: align, minW: minW, multi: !!multi });
  const sect = (sec, sel) => Object.assign(base, { sec: sec, sel: sel || '' });
  const li = (list, i) => i < 0 ? '' : '.li[data-list="' + list + '"][data-i="' + i + '"]';
  const inn = sel => el.closest(sel);
  if (z.classList.contains('dc-top')) {
    const sp = inn('.dc-top > span');
    if (sp && sp !== z.children[1]) return sect('meta', '[data-path="meta.classification"]');
    return simple('meta', ['meta.docRef'], z.children[1].getBoundingClientRect().width > 0 ? z.children[1] : z, 'c', 260);
  }
  if (z.classList.contains('dc-head')) {
    const gsel = c.gsId ? '[data-gs="name"]' : '[data-path="flight.callsign"]';
    if (z.classList.contains('dc-head2')) return sect('group', gsel);
    if (inn('.dc-op')) return simple('header', ['meta.operation', 'meta.mission'], inn('.dc-op'), 'r', 380);
    if (inn('.dc-dt')) return simple('header', ['meta.date', 'meta.time'], inn('.dc-dt'), 'r', 320);
    if (inn('.dc-cs')) return sect('group', gsel);
    if (inn('.dc-sub')) return sect('group', '[data-path="flight.task"]');
    if (inn('.dc-pill')) return sect('group', '[data-path="flight.threat"]');
    return sect('header');
  }
  const b = z.dataset.block;
  if (b === 'mission') {
    if (blkMission(c) === '') return sect('mission');
    if (inn('.dc-obj')) return simple('mission', ['mission.objective'], inn('.dc-obj'), 'l', 300, true);
    const st = inn('.dc-steps > li');
    if (st) return sect('mission', li('mission.execution', dgeNth(c.mission.execution, hasText, dgeIdx(st, 'li'))));
    return sect('mission');
  }
  if (b === 'times') {       /* le bloc Horaires de la datacard s'édite dans la Navigation : l'heure d'une ligne liée est celle de son point, la Mise en route et les horaires « autres » sont les leurs */
    if (blkTimes(c) === '') return sect('nav');
    const tr = inn('.dc-trow');
    if (!tr) return sect('nav');
    const rtT = dgRTget(c), i = dgeNth(c.times, x => hasText(dgTimeVal(x, rtT)), dgeIdx(tr, '.dc-trow'));
    if (i < 0) return sect('nav');
    const pp = dgTimeEdPaths(c, i, rtT);
    if (inn('.dc-tl')) return pp.label ? simple('nav', [pp.label], inn('.dc-tl'), 'l', 150) : sect('nav');
    return pp.value ? simple('nav', [pp.value], tr.querySelector('.dc-tv'), 'r', 130) : sect('nav');
  }
  if (b === 'crew') {
    const tr = blkCrew(c) === '' ? null : inn('tbody > tr');
    const i = tr ? dgeNth(c.crew, r => anyText(r, CREW_KEYS), dgeIdx(tr, 'tr')) : -1;
    return sect('group', i < 0 ? '' : (c.gsId ? '.li[data-unit="' + i + '"]' : li('crew', i)));
  }
  if (b === 'nav') {
    const tr = blkNav(c) === '' ? null : inn('tbody > tr');
    return sect('nav', tr ? li('nav', dgeNth(c.nav, r => anyText(r, NAV_PRINT_KEYS), dgeIdx(tr, 'tr'))) : '');
  }
  if (b === 'refs') {
    const tr = blkRefs(c) === '' ? null : inn('tbody > tr');
    const r = tr ? refRows(c)[dgeIdx(tr, 'tr')] : null;
    return sect('refs', r ? li('refs', c.refs.indexOf(r)) : '');
  }
  if (b === 'radio') return sect('radio', c.gsId ? '' : dgeRadioSel(c, el, z));
  if (b === 'fields') {
    const tr = blkFields(c) === '' ? null : inn('tbody > tr');
    return sect('fields', tr ? li('fields', dgeNth(c.fields, f => anyText(f, ['icao', 'name', 'runway', 'frequency']), dgeIdx(tr, 'tr'))) : '');
  }
  if (b === 'beacons') {
    const tr = inn('tbody > tr'), l = tr ? dgBeaconLines(c)[dgeIdx(tr, 'tr')] : null;
    return sect('fields', l ? li('fields', l.fi) : '');
  }
  if (b === 'weather') {
    if (blkWeather(c) === '') return sect('weather');
    if (inn('.dc-metar')) return simple('weather', ['weather.metar'], inn('.dc-metar'), 'l', 300);
    const wp = inn('.dc-wgrid > .wp');
    if (wp) {
      const k = dgeWeatherKeys(c)[dgeIdx(wp, '.wp')];
      if (k) return simple('weather', ['weather.' + k], wp.querySelector('.wv') || wp, 'r', 120);
    }
    return sect('weather');
  }
  if (b === 'fuel') {
    if (blkFuel(c) === '') return sect('fuel');
    const cell = inn('.dc-fuel > *');
    if (cell) {
      const p = dgeFuelPaths(c)[dgeIdx(cell, '*')];
      if (p) return simple('fuel', [p], cell.querySelector('.fv') || cell, 'r', 130);
      return sect('fuel');
    }
    const ld = inn('.dc-load > li');
    if (ld) return sect('fuel', li('loadout', dgeNth(c.loadout, hasText, dgeIdx(ld, 'li'))));
    return sect('fuel');
  }
  if (b === 'threats') {
    if (blkThreats(c) === '') return sect('threats');
    const ch = inn('.dc-chips > .dc-chip');
    if (ch) return sect('threats', li('threats', dgeNth(c.threats, hasText, dgeIdx(ch, '.dc-chip'))));
    if (inn('.dc-notes')) return simple('threats', ['notes'], inn('.dc-notes'), 'l', 300, true);
    return sect('threats');
  }
  return null;
}
/* ----- LA table unique des valeurs -----
   Côte à côte, un clic n'importe où dans une boîte (hors de son titre) ouvre sur place la VALEUR la plus proche du point cliqué. Une valeur est un élément affiché de l'aperçu qui a une case à l'éditeur, écrivable
   (input, textarea ou select) ; une valeur calculée (kind 'calc') n'en a pas, ou ne s'écrit pas : rien ne s'ouvre, une bulle dit où la changer.
   UNE table (dgeColKeys : boîte, affichage → la clé de chaque colonne ; dgeCellRows : les lignes d'une boîte ; dgeValues : toutes les valeurs d'une boîte, ancre, case, align, minW) sert le clic, le survol et Tab : aucun autre endroit ne refait ce calcul.
   Un chemin de case est un data-path tel quel, ou « gs:<clé> » (data-gs : champ du groupe), « rs:label:<clé> » / « rs:mod:<clé> » (data-rs, data-rk : nom et modulation d'un canal), « af:<i> », « afr:<i> » (la liste du nom et de la piste d'un terrain),
   « nref:<i> », « rref:<i> » (AGL ou MSL d'un point de route, d'une référence). Ajouter, retirer, déplacer une ligne : le titre de la boîte, qui ouvre l'éditeur. */
/* Les clés de chaque colonne d'une ligne de tableau ('' : pas une valeur : le rang, la lettre, le DISS-15) */
function dgeColKeys(c, b, tr) {
  if (b === 'crew') return tr.children.length === 4 ? ['callsign', 'pilot', 'type', 'board'] : ['callsign', 'pilot', 'board'];
  if (b === 'nav') {
    const m = dgNavMode(c);
    return m === 'course' ? ['', 'name', 'course', 'distance', 'altitude', 'gs', 'tos']
      : m === 'diss' ? ['', 'name', 'course', 'distance', '', '', 'altitude', 'gs', 'tos']
      : ['', 'name', 'coord', 'altitude', 'gs', 'tos'];
  }
  if (b === 'refs') return ['', 'name', 'coord', 'altitude', 'note'];
  if (b === 'fields') return ['role', 'icao', 'name', 'runway', 'frequency'];
  if (b === 'radio') return ['channel', 'label', 'frequency', 'modulation'];
  return [];
}
/* La largeur minimale (px de page) du champ d'une case : 300 une étape ; 200 un nom, une note, un usage radio, une menace, une ligne d'emport, une coordonnée ; 110 les autres */
function dgeCellMinW(key) { return key === 'step' ? 300 : (key === 'name' || key === 'note' || key === 'label' || key === 'item' || key === 'coord') ? 200 : 110; }
/* La case de l'éditeur d'une cellule : { path, kind } ; kind 'txt' (champ texte), 'list' (liste à choix) ou 'calc' (pas de case écrivable) */
function dgeCellVal(c, b, rid, key, path) {
  const m = /^(crew|nav|refs|fields)\.(\d+)$/.exec(rid), i = m ? m[2] : '', tries = [];
  if (b === 'crew' && c.gsId && i !== '') { const g = { callsign: 'callsign', type: 'type', board: 'onboard' }[key]; if (g) tries.push('gs:u.' + i + '.' + g); }
  tries.push(path || rid + '.' + key);
  if (b === 'nav' && key === 'gs') tries.push(rid + '.speed');       /* une ligne qui n'est pas un point de la route : sa vitesse est son texte */
  if (b === 'fields' && i !== '') { if (key === 'name') tries.push('af:' + i); if (key === 'runway') tries.push('afr:' + i); }
  for (const p of tries) { const f = dgeFieldAny(p); if (f) return { path: p, kind: f.tagName === 'SELECT' ? 'list' : 'txt' }; }
  return { path: '', kind: 'calc' };
}
/* Les lignes d'une boîte de l'aperçu : { rid (le chemin de la ligne dans l'état : « nav.3 »), el (la ligne), cells: [{ key, path, kind, host, anchor, minW }] } ; toutes les cases affichées qui ont une clé (kind 'calc' : sans case écrivable).
   Une rangée vide à compléter (dc-bl) n'est pas une ligne. Le rang est celui de l'état (le rendu saute les lignes vides : dgeNth les compte). */
function dgeCellRows(c, z) {
  const b = z.dataset.block, rows = [];
  const q = sel => Array.prototype.filter.call(z.querySelectorAll(sel), x => !x.classList.contains('dc-bl'));
  const one = (rid, key, el, host, anchor) => {
    const p = key === 'step' || key === 'item' ? rid : rid + '.' + key, v = dgeCellVal(c, b, rid, key, p);
    rows.push({ rid: rid, el: el, cells: [{ key: key, path: v.path, kind: v.kind, host: host || el, anchor: anchor || el, minW: dgeCellMinW(key) }] });
  };
  const tdRow = (rid, tr, keys, calc) => {
    const cells = [], m = /^(nav|refs)\.(\d+)$/.exec(rid);
    keys.forEach((k, n) => {
      const td = tr.children[n];
      if (!k || !td) return;
      const v = calc && calc(k) ? { path: '', kind: 'calc' } : dgeCellVal(c, b, rid, k);
      cells.push({ key: k, path: v.path, kind: v.kind, host: td, anchor: td, minW: dgeCellMinW(k) });
      const al = k === 'altitude' && m ? td.querySelector('.alr') : null;       /* AGL ou MSL, imprimé dans la case de l'altitude : une valeur emboîtée, la liste de la ligne (sinon calculée) */
      if (al) { const p = (m[1] === 'nav' ? 'nref:' : 'rref:') + m[2], f = dgeFieldAny(p); cells.push({ key: 'altref', path: f ? p : '', kind: f ? 'list' : 'calc', host: al, anchor: al, minW: 110 }); }
    });
    rows.push({ rid: rid, el: tr, cells: cells });
  };
  if (b === 'mission') {
    q('.dc-steps > li').forEach((li, k) => { const i = dgeNth(c.mission.execution, hasText, k); if (i >= 0) one('mission.execution.' + i, 'step', li, li, li.querySelector('.x') || li); });
  } else if (b === 'crew') {
    q('tbody > tr').forEach((tr, k) => { const i = dgeNth(c.crew, r => anyText(r, CREW_KEYS), k); if (i >= 0) tdRow('crew.' + i, tr, dgeColKeys(c, b, tr)); });
  } else if (b === 'nav') {
    let legs = null;       /* cap et distance d'une ligne de route liée : calculés, même si la case de l'éditeur s'écrit */
    const calc = i => { if (!legs) legs = navLegs(c); return !!(legs[i] && legs[i].calc); };
    q('tbody > tr').forEach((tr, k) => {
      const i = dgeNth(c.nav, r => anyText(r, NAV_PRINT_KEYS), k);
      if (i >= 0) tdRow('nav.' + i, tr, dgeColKeys(c, b, tr), key => (key === 'course' || key === 'distance') && calc(i));
    });
  } else if (b === 'refs') {
    const rr = refRows(c);
    q('tbody > tr').forEach((tr, k) => { const i = rr[k] ? c.refs.indexOf(rr[k]) : -1; if (i >= 0) tdRow('refs.' + i, tr, dgeColKeys(c, b, tr)); });
  } else if (b === 'fields') {
    q('tbody > tr').forEach((tr, k) => { const i = dgeNth(c.fields, f => anyText(f, ['icao', 'name', 'runway', 'frequency']), k); if (i >= 0) tdRow('fields.' + i, tr, dgeColKeys(c, b, tr)); });
  } else if (b === 'radio') {
    const own = [], lk = !!(c.gsId && dgFlightOf(c));
    if (!c.gsId) c.radios.forEach((r, i) => {
      const ch = [];
      r.channels.forEach((x, j) => { if (anyText(x, ['channel', 'label', 'frequency', 'modulation'])) ch.push(j); });
      if (hasText(r.name) || ch.length) own.push({ i: i, name: hasText(r.name), ch: ch });
    });
    const bx = dgRadioBoxes(c), grp = bx.map(x => x.posts.reduce((a, p) => a.concat(p.ch), []));       /* les canaux de chaque encadré du groupe, avec leur clé (dgRsKey) : le modèle du rendu, jamais l'ordre des champs de l'éditeur */
    const nf = bx.reduce((n, x) => n + x.posts.length, 0), keys = dgeColKeys(c, b);
    const grow = (tr, ch) => {       /* un canal du groupe : le canal est calculé ; l'usage, la fréquence, la modulation ont leur case quand la carte est liée (sans case : pas une valeur) ; une copie figée : tout est calculé */
      const k = ch.key, defs = [['channel', ''], ['label', 'rs:label:' + k], ['frequency', 'gs:f.' + k], ['modulation', 'rs:mod:' + k]], cells = [];
      defs.forEach((d, n) => {
        const td = tr.children[n];
        if (!td) return;
        if (d[0] === 'channel' || !lk) { cells.push({ key: d[0], path: '', kind: 'calc', host: td, anchor: td, minW: dgeCellMinW(d[0]) }); return; }
        const f = dgeFieldAny(d[1]);
        if (f) cells.push({ key: d[0], path: d[1], kind: 'txt', host: td, anchor: td, minW: dgeCellMinW(d[0]) });
      });
      rows.push({ rid: 'rk:' + k, el: tr, cells: cells });
    };
    const flat = [].concat.apply([], bx.map(x => x.posts.map(p => p.ch)));       /* les postes du groupe, à plat : un poste = ses canaux */
    if (z.querySelector('.dc-rposte')) {       /* la page Radios : les postes du groupe d'abord, puis les propres ; trois colonnes de canaux, lues colonne par colonne */
      Array.prototype.forEach.call(z.querySelectorAll('.dc-rposte'), (rp, k) => {
        if (k < nf) {
          const chs = flat[k], per = Math.max(1, Math.ceil(chs.length / 3));
          Array.prototype.forEach.call(rp.querySelectorAll('.dc-radio3'), (tab, col) => {
            Array.prototype.forEach.call(tab.querySelectorAll('tbody > tr'), (tr, n) => { const ch = chs[col * per + n]; if (ch) grow(tr, ch); });
          });
          return;
        }
        const o = own[k - nf];
        if (!o) return;
        const nm = rp.querySelector(':scope > .dc-rname');
        if (nm && o.name) one('radios.' + o.i, 'name', nm);
        const per = Math.max(1, Math.ceil(o.ch.length / 3));
        Array.prototype.forEach.call(rp.querySelectorAll('.dc-radio3'), (tab, col) => {
          Array.prototype.forEach.call(tab.querySelectorAll('tbody > tr'), (tr, n) => { const j = o.ch[col * per + n]; if (j != null) tdRow('radios.' + o.i + '.channels.' + j, tr, keys); });
        });
      });
    } else {       /* la page 1 : un encadré par type du groupe, puis (carte libre) la dernière boîte Radio, une ligne de nom par poste qui en a un, puis ses canaux */
      const boxes = Array.prototype.slice.call(z.ownerDocument.querySelectorAll('#preview .dc-page section.dc-block[data-block="radio"]')), bi = boxes.indexOf(z);
      if (bi >= 0 && bi < grp.length) {
        const trs = q('tbody > tr').filter(tr => !tr.classList.contains('rsep'));
        trs.forEach((tr, n) => { if (grp[bi][n]) grow(tr, grp[bi][n]); });
      } else if (!c.gsId && boxes[boxes.length - 1] === z && dgRadioOwn(c).length) {
        const trs = q('tbody > tr');
        let n = 0;
        own.forEach(o => {
          if (o.name) { const tr = trs[n++]; if (tr && tr.firstElementChild) one('radios.' + o.i, 'name', tr, tr.firstElementChild); }
          o.ch.forEach(j => { const tr = trs[n++]; if (tr) tdRow('radios.' + o.i + '.channels.' + j, tr, keys); });
        });
      }
    }
  } else if (b === 'fuel') {
    if (!((c.gsId || dgFrozen(c)) && c.loadoutFc)) q('.dc-load > li').forEach((li, k) => { const i = dgeNth(c.loadout, hasText, k); if (i >= 0) one('loadout.' + i, 'item', li, li, li.querySelector('.lx') || li); });
  } else if (b === 'threats') {
    q('.dc-chips > .dc-chip').forEach((ch, k) => { const i = dgeNth(c.threats, hasText, k); if (i >= 0) one('threats.' + i, 'item', ch); });
  }
  return rows;
}
/* La référence d'une case qui survit à une relecture de l'état : (boîte, ligne, clé) et, pour une ligne de route (navigation, références), son pid et sa liste : la validation retrouve la ligne par son pid */
function dgeCellRef(k) {
  const m = /^(nav|refs)\.(\d+)$/.exec(k.rid), l = m ? curCard()[m[1]][+m[2]] : null;
  return { box: k.box, rid: k.rid, key: k.key, list: l && l.pid ? m[1] : '', pid: l && l.pid ? l.pid : '' };
}
/* Un élément de l'aperçu est-il affiché (une taille) ? */
function dgeShown(a) {
  if (!a || !a.getClientRects().length) return false;
  const r = a.getBoundingClientRect();
  return r.width > 0 && r.height > 0;
}
/* Toutes les valeurs d'une boîte (bandeau, en-tête, bloc), dans l'ordre du rendu : { kind: 'txt' | 'list' | 'calc', paths, anchor, align, minW, multi, cell, rect? } ;
   cell : la référence d'une case de ligne (Tab) ; rect : un rectangle propre (une valeur vide sans élément) */
function dgeValues(c, z) {
  const out = [], b = z.dataset.block, lk = !!c.gsId;
  const add = (kind, paths, anchor, align, minW, multi, extra) => {
    if (dgeShown(anchor)) out.push(Object.assign({ kind: kind, paths: paths, anchor: anchor, align: align || (anchor.classList.contains('r') ? 'r' : 'l'), minW: minW || 120, multi: !!multi, cell: null }, extra));
  };
  const val = (paths, anchor, align, minW, multi, extra) => {
    const f = paths.map(dgeFieldAny);
    if (f.some(x => !x)) return;
    add(f[0].tagName === 'SELECT' ? 'list' : 'txt', paths, anchor, align, minW, multi, extra);
  };
  if (z.classList.contains('dc-top')) {
    const sp = z.querySelector(':scope > span'), d = z.children[1];
    if (sp && sp !== d) val(['meta.classification'], sp, 'l', 200);
    if (dgeShown(d)) val(['meta.docRef'], d, 'c', 260);
    else val(['meta.docRef'], z, 'c', 260, false, { rect: () => { const r = z.getBoundingClientRect(), x = r.left + r.width / 2; return { left: x, right: x, top: r.top, bottom: r.bottom }; } });       /* une référence vide : le point du milieu du bandeau */
  } else if (z.classList.contains('dc-head')) {
    val([lk ? 'gs:name' : 'flight.callsign'], z.querySelector('.dc-cs'), 'l', 260);
    if (!z.classList.contains('dc-head2')) {
      val(['flight.task'], z.querySelector('.dc-sub'), 'l', 300);       /* la ligne « groupe · tâche » est un seul élément : elle est l'ancre de la tâche (appareil et nombre n'ont pas d'élément propre) */
      val(['meta.operation', 'meta.mission'], z.querySelector('.dc-op'), 'r', 380);
      val(['meta.date', 'meta.time'], z.querySelector('.dc-dt'), 'r', 320);
      val(['flight.threat'], z.querySelector('.dc-pill'), 'r', 180);
    }
  } else {
    dgeCellRows(c, z).forEach(r => r.cells.forEach(x => add(x.kind, x.kind === 'calc' ? [] : [x.path], x.anchor, x.anchor.classList.contains('r') ? 'r' : 'l', x.minW, false, { cell: dgeCellRef({ box: b, rid: r.rid, key: x.key }) })));
    if (b === 'mission') { const o = z.querySelector('.dc-obj'); if (o) val(['mission.objective'], o, 'l', 300, true); }
    if (b === 'times') Array.prototype.forEach.call(z.querySelectorAll('.dc-trow'), (tr, k) => {
      const i = dgeNth(c.times, x => hasText(dgTimeVal(x, dgRTget(c))), k);
      if (i < 0) return;
      const pp = dgTimeEdPaths(c, i, dgRTget(c));
      if (pp.label) val([pp.label], tr.querySelector('.dc-tl'), 'l', 150);
      if (pp.value) val([pp.value], tr.querySelector('.dc-tv'), 'r', 130);
    });
    if (b === 'weather') {
      val(['weather.metar'], z.querySelector('.dc-metar'), 'l', 300);
      const ks = dgeWeatherKeys(c);
      Array.prototype.forEach.call(z.querySelectorAll('.dc-wgrid > .wp'), (wp, k) => { if (ks[k]) val(['weather.' + ks[k]], wp.querySelector('.wv') || wp, 'r', 120); });
    }
    if (b === 'fuel') {
      const ps = dgeFuelPaths(c);
      Array.prototype.forEach.call(z.querySelectorAll('.dc-fuel > *'), (cell, k) => {
        const a = cell.querySelector('.fv') || cell;
        if (ps[k]) val([ps[k]], a, 'r', 130); else if (cell.querySelector('.fv')) add('calc', [], a, 'r', 130);       /* carburant et poids d'une carte liée : calculés d'après le FC */
      });
      Array.prototype.forEach.call(z.querySelectorAll('.dc-lo'), e => add('calc', [], e, 'l', 110));       /* l'emport du FC */
    }
    if (b === 'threats') { const n = z.querySelector('.dc-notes'); if (n) val(['notes'], n, 'l', 300, true); }
    if (b === 'beacons') Array.prototype.forEach.call(z.querySelectorAll('tbody td'), td => add('calc', [], td, 'l', 110));       /* les balises sont tirées des terrains */
  }
  out.sort((p, q) => (p.anchor === q.anchor ? 0 : (p.anchor.compareDocumentPosition(q.anchor) & 4) ? -1 : 1));       /* l'ordre du rendu (un contenant avant ce qu'il contient) */
  return out;
}
/* La plus proche : la distance du point (px de l'écran) au rectangle de l'ancre, dx + 3 × dy (nulle dedans) ; la plus petite l'emporte ; deux ancres emboîtées qui contiennent le point : la plus petite ;
   puis une valeur écrivable avant une calculée, puis l'ordre du rendu */
function dgeNearest(vals, p) {
  let best = null, bd = 0, ba = 0, bw = false;
  vals.forEach(o => {
    const r = o.rect ? o.rect() : o.anchor.getBoundingClientRect();
    const dx = p.x < r.left ? r.left - p.x : p.x > r.right ? p.x - r.right : 0, dy = p.y < r.top ? r.top - p.y : p.y > r.bottom ? p.y - r.bottom : 0;
    const d = dx + 3 * dy, a = d === 0 ? (r.right - r.left) * (r.bottom - r.top) : 0, w = o.kind !== 'calc';
    let cmp = d - bd;
    if (best && Math.abs(cmp) < 1e-6) cmp = a - ba;
    if (best && Math.abs(cmp) < 1e-6) cmp = (w ? 0 : 1) - (bw ? 0 : 1);
    if (!best || cmp < 0) { best = o; bd = d; ba = a; bw = w; }
  });
  return best;
}
/* La cible d'une valeur : celle que dgeEdit, dgeCalc et dgeOpen lisent */
function dgeValueTarget(z, o) {
  return Object.assign({ zone: z, title: dgeTitle(z), sec: dgeSecOf(z) }, o, { list: o.kind === 'list', calc: o.kind === 'calc' });
}
const DGE_SEC = { mission: 'mission', times: 'nav', crew: 'group', radio: 'radio', fields: 'fields', beacons: 'fields', weather: 'weather', fuel: 'fuel', threats: 'threats', nav: 'nav', refs: 'refs' };
/* La section de l'éditeur d'une boîte */
function dgeSecOf(z) {
  if (z.classList.contains('dc-top')) return 'meta';
  if (z.classList.contains('dc-head')) return z.classList.contains('dc-head2') ? 'group' : 'header';
  return DGE_SEC[z.dataset.block] || '';
}
/* La cible d'un clic côte à côte : le titre (.dc-bh) ouvre la section de la boîte, sans rang ; ailleurs, la valeur la plus proche du point ; une boîte sans aucune valeur : sa section, comme son titre.
   En onglets (téléphone, tablette) : dgeTargetBase, inchangée. */
function dgeTarget(el, z, pt) {
  if (DG_TABS.matches) return dgeTargetBase(el, z);
  const base = { zone: z, title: dgeTitle(z), sec: dgeSecOf(z) };
  if (el && el.closest && el.closest('.dc-bh')) return base;
  const r = el && el.getBoundingClientRect ? el.getBoundingClientRect() : { left: 0, top: 0, width: 0, height: 0 };
  const o = dgeNearest(dgeValues(curCard(), z), pt || { x: r.left + r.width / 2, y: r.top + r.height / 2 });
  return o ? dgeValueTarget(z, o) : base;
}
/* Retrouver une case après le redessin : par (boîte, ligne de l'état, clé), jamais par sa position d'avant ; rend sa cible */
function dgeCellFind(cell) {
  const c = curCard(), zones = document.querySelectorAll('#preview section.dc-block[data-block="' + cell.box + '"]');
  for (const z of zones) { const o = dgeValues(c, z).find(v => v.cell && v.cell.rid === cell.rid && v.cell.key === cell.key); if (o) return dgeValueTarget(z, o); }
  return null;
}
/* La case voisine de la même ligne (dir : 1 ou -1), dans l'ordre des colonnes, seules les cases texte (une liste se saute, le calculé aussi) ; null : pas de case de ce côté */
function dgeCellNeighbour(g, dir) {
  const c = curCard(), cell = g.cell;
  for (const r of dgeCellRows(c, g.zone)) {
    if (r.rid !== cell.rid) continue;
    const k = r.cells.findIndex(x => x.key === cell.key);
    for (let n = k + dir; k >= 0 && n >= 0 && n < r.cells.length; n += dir) if (r.cells[n].kind === 'txt') return { box: cell.box, rid: r.rid, key: r.cells[n].key };
  }
  return null;
}
/* Le rang d'une ligne de la boîte Radio d'une carte libre (ses postes propres : la dernière boîte Radio de la page 1, ou la page Radios) : le nom du poste ou la ligne du canal */
function dgeRadioSel(c, el, z) {
  const own = [];
  c.radios.forEach((r, i) => {
    const ch = [];
    r.channels.forEach((x, j) => { if (anyText(x, ['channel', 'label', 'frequency', 'modulation'])) ch.push(j); });
    if (hasText(r.name) || ch.length) own.push({ i: i, name: hasText(r.name), ch: ch });
  });
  if (!own.length) return '';
  const nf = dgRadioBoxes(c).reduce((n, b) => n + b.posts.length, 0);
  const post = (i, j) => j == null ? '[data-path="radios.' + i + '.name"]' : '.li[data-list="radios.' + i + '.channels"][data-i="' + j + '"]';
  const page = z.querySelector('.dc-rposte');
  if (page) {       /* la page Radios : les postes du groupe d'abord (figés), puis les propres ; trois colonnes, lues colonne par colonne */
    const rp = el.closest('.dc-rposte');
    if (!rp) return '';
    const k = dgeIdx(rp, '.dc-rposte') - nf, o = own[k];
    if (!o) return '';
    const tab = el.closest('.dc-radio3'), tr = el.closest('tbody > tr');
    if (!tab || !tr) return post(o.i);
    const col = Array.prototype.indexOf.call(tab.parentNode.children, tab), per = Math.max(1, Math.ceil(o.ch.length / 3));
    const j = o.ch[col * per + dgeIdx(tr, 'tr')];
    return post(o.i, j == null ? null : j);
  }
  const boxes = z.ownerDocument.querySelectorAll('#preview .dc-page section.dc-block[data-block="radio"]');
  if (boxes[boxes.length - 1] !== z || blkRadio(c) === '' || !dgRadioOwn(c).length) return '';
  const tr = el.closest('tbody > tr');
  if (!tr) return '';
  const rows = [];       /* les rangées du tableau (radioTable) : le nom de chaque poste qui en a un, puis ses canaux */
  own.forEach(o => { if (o.name) rows.push(post(o.i)); o.ch.forEach(j => rows.push(post(o.i, j))); });
  return rows[dgeIdx(tr, 'tr')] || '';
}
/* Le sélecteur de la case de l'éditeur d'un chemin (voir dgeCellRows) */
function dgeSel(p) {
  const q = v => String(v).replace(/\\/g, '\\\\').replace(/"/g, '\\"');
  let m;
  if (p.indexOf('gs:') === 0) return '[data-gs="' + q(p.slice(3)) + '"]';
  if ((m = /^rs:(label|mod):([\s\S]*)$/.exec(p))) return '[data-rs="' + q(m[2]) + '"][data-rk="' + m[1] + '"]';
  if ((m = /^(af|afr|nref|rref):(\d+)$/.exec(p))) return '[data-' + m[1] + '="' + m[2] + '"]';
  return '[data-path="' + q(p) + '"]';
}
/* Une case de l'éditeur, si elle s'écrit : présente, champ texte, zone de texte ou liste, ni en lecture seule ni désactivée */
function dgeFieldAny(path) {
  const el = document.querySelector('#editor ' + dgeSel(path));
  return el && /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) && el.type !== 'checkbox' && !el.readOnly && !el.disabled ? el : null;
}
/* Une case texte seulement */
/* Ce qui reçoit le focus pour un champ : une liste au thème a son bouton (tbm-trigger) devant la liste cachée */
function dgeFocusable(el) {
  if (!el) return null;
  if (el.tagName === 'SELECT' && !el.getClientRects().length) { const b = el.previousElementSibling; return b && b.classList && b.classList.contains('tbm-trigger') ? b : null; }
  return el.getClientRects().length && !el.disabled ? el : null;
}
/* La première saisie d'une ligne ou d'une section */
function dgeFirstInput(root) {
  if (!root) return null;
  const all = root.querySelectorAll('input:not([type="hidden"]), textarea, select, .tbm-trigger');
  for (const x of all) { if (x.getClientRects().length && !x.disabled) return x; }       /* une liste au thème est cachée : son bouton, qui la précède, est pris */
  const add = root.querySelector('.ed-btn-add:not([disabled])');       /* une liste vide : son bouton « Ajouter » */
  return add && add.getClientRects().length ? add : null;
}
/* L'éditeur suit : la section s'ouvre, défile jusqu'à l'élément, qui porte un liseré ambre 1,6 s ; focus : il reçoit le focus */
function dgeFollow(sec, el, focus) {
  const d = document.querySelector('#ed-sections > details.ed-section[data-section="' + sec + '"]');
  if (d && !d.open) d.open = true;
  const ed = document.getElementById('editor');
  const tgt = el || (d ? dgeFirstInput(d.querySelector('.ed-content')) : null) || d;
  if (!tgt) return null;
  const er = ed.getBoundingClientRect(), r = tgt.getBoundingClientRect();
  if (ed.scrollHeight > ed.clientHeight + 1) { if (r.top < er.top + 8 || r.bottom > er.bottom - 8) ed.scrollTop += r.top - er.top - Math.max(16, (er.height - r.height) / 3); }
  else if (tgt.scrollIntoView) tgt.scrollIntoView({ block: 'nearest' });
  if (DGE.flash) { DGE.flash.el.classList.remove('dge-flash'); clearTimeout(DGE.flash.timer); }
  if (tgt !== d) {
    tgt.classList.add('dge-flash');
    DGE.flash = { el: tgt, timer: setTimeout(() => { tgt.classList.remove('dge-flash'); DGE.flash = null; }, 1600) };
  }
  if (focus && tgt !== d) { try { tgt.focus({ preventScroll: true }); } catch (e) { /* ignore */ } }
  return tgt;
}
/* Ouvrir la section d'une cible, au rang ou au champ (sa première saisie focalisée) */
function dgeOpen(g, focus) {
  const d = document.querySelector('#ed-sections > details.ed-section[data-section="' + g.sec + '"]');
  let el = null;
  if (g.paths) el = dgeFocusable(document.querySelector('#editor ' + dgeSel(g.paths[0])));
  else if (g.sel && d) {
    const x = d.querySelector(g.sel);
    el = x ? (x.classList.contains('li') ? dgeFirstInput(x) : dgeFocusable(x) || dgeFirstInput(x.closest('.ed-field') || x)) : null;
  }
  if (d && !d.open) d.open = true;
  return dgeFollow(g.sec, el, focus);
}
/* ----- le survol (côte à côte, à la souris) ----- */
function dgeBox(z, on, night) {
  const w = dgeWrap(), r = dgeRect(z), b = document.createElement('div');
  b.className = 'dge-box' + (on ? ' on' : '') + (night ? ' night' : '');
  b.setAttribute('aria-hidden', 'true');
  dgePut(b, r.x - 3, r.y - 3, r.w + 6, r.h + 6);
  if (!on) { const p = document.createElement('span'); p.className = 'dge-pen'; p.textContent = '✎'; b.appendChild(p); }
  w.appendChild(b);
  return b;
}
function dgeHover(z) {
  if (DGE.hovEl === z) return;
  if (DGE.hov) { DGE.hov.remove(); DGE.hov = null; }
  DGE.hovEl = z;
  DGE.hovA = null; DGE.mp = null;
  if (DGE.raf) { cancelAnimationFrame(DGE.raf); DGE.raf = 0; }
  if (z && !DGE.ed) DGE.hov = dgeBox(z, false);
}
/* Le contour d'une valeur : le rectangle de son ancre, 2 px de marge horizontale et 1 px verticale, rayon 2 px, avec son ✎ ; une valeur calculée (plain) : le même contour, pointillé, sans ✎ ;
   les couleurs de nuit comme celles du contour de la boîte */
function dgeCellBox(a, night, plain) {
  const r = dgeRect(a), b = document.createElement('div');
  b.className = 'dge-box' + (night ? ' night' : '');
  b.setAttribute('aria-hidden', 'true');
  b.style.borderRadius = '2px';
  dgePut(b, r.x - 2, r.y - 1, r.w + 4, r.h + 2);
  if (!plain) { const p = document.createElement('span'); p.className = 'dge-pen'; p.textContent = '✎'; b.appendChild(p); }
  dgeWrap().appendChild(b);
  return b;
}
/* Le titre d'une boîte au survol : son contour et, à sa droite, « ↗ ouvrir dans l'éditeur » */
function dgeTitleBox(bh, night) {
  const b = dgeCellBox(bh, night, true), l = document.createElement('span');
  b.classList.add('dge-title');
  l.className = 'dge-lab';
  l.textContent = t('dg.edit.toEditor');
  b.appendChild(l);
  return b;
}
/* Le calcul du survol : une fois par image, pour le dernier point du pointeur ; le contour entoure la valeur qui s'ouvrirait à ce point (le titre : le titre ; une boîte sans valeur : la boîte) */
function dgeHoverAt() {
  DGE.raf = 0;
  const p = DGE.mp;
  if (!p || DGE.ed || DG_TABS.matches || !uiFinePointer()) return;
  const el = document.elementFromPoint(p.x, p.y), z = dgeZone(el);
  let key = null, make = null;
  if (z) {
    const pg = z.closest('.dc-page'), night = !!(pg && pg.dataset.mode === 'night'), bh = el.closest('.dc-bh');
    if (bh) { key = bh; make = () => dgeTitleBox(bh, night); }
    else {
      const o = dgeNearest(dgeValues(curCard(), z), p);
      if (o) { key = o.anchor; make = () => dgeCellBox(o.anchor, night, o.kind === 'calc'); }
      else { key = z; make = () => dgeBox(z, false, night); }
    }
  }
  if (DGE.hov && DGE.hovA === key && DGE.hovEl === z) return;
  if (DGE.hov) { DGE.hov.remove(); DGE.hov = null; }
  DGE.hovEl = z; DGE.hovA = key;
  if (key) DGE.hov = make();
}
function onDgeMove(e) {
  if (DG_TABS.matches || !uiFinePointer() || (e.pointerType && e.pointerType !== 'mouse')) return;
  if (DGE.ed) return;
  if (DGE.mp && DGE.mp.x === e.clientX && DGE.mp.y === e.clientY) return;       /* le calcul ne se refait que si le point a bougé, au plus une fois par image */
  DGE.mp = { x: e.clientX, y: e.clientY };
  if (!DGE.raf) DGE.raf = requestAnimationFrame(dgeHoverAt);
}
/* ----- une valeur calculée : rien ne s'ouvre ----- */
function dgeUncalc() {
  const k = DGE.calc;
  if (!k) return;
  DGE.calc = null;
  [k.frame, k.tip].forEach(x => { if (x.parentNode) x.parentNode.removeChild(x); });
}
/* Le contour pointillé de la valeur et une infobulle sous elle, jusqu'au prochain clic, à Échap ou au redessin */
function dgeCalc(g) {
  dgeClose(true);
  dgeUncalc();
  if (DGE.hov) { DGE.hov.remove(); DGE.hov = null; }
  DGE.hovEl = null; DGE.hovA = null;
  const pg = g.zone.closest('.dc-page'), night = !!(pg && pg.dataset.mode === 'night'), w = dgeWrap(), r = dgeRect(g.anchor);
  const frame = dgeCellBox(g.anchor, night, true), tip = document.createElement('div');
  frame.classList.add('on');
  frame.style.borderStyle = 'dashed';
  tip.className = 'dge-tip' + (night ? ' night' : '');
  tip.setAttribute('aria-hidden', 'true');
  tip.textContent = t('dg.edit.calc');
  w.appendChild(tip);
  dgePut(tip, Math.max(4, Math.min(r.x, w.scrollWidth - tip.offsetWidth - 4)), r.y + r.h + 4);
  DGE.calc = { frame: frame, tip: tip };
}
/* ----- la saisie sur place ----- */
/* selectAll : la case est ouverte par Tab ou Maj+Tab : tout son texte est sélectionné (la frappe le remplace, comme le Tab natif de l'éditeur) ; ouverte par un clic, le curseur est au bout du texte */
function dgeEdit(g, selectAll) {
  const fields = g.paths.map(dgeFieldAny);
  if (fields.some(f => !f)) { dgFullSet(false); dgeOpen(g, true); return; }       /* un champ que l'éditeur ne permet pas d'écrire : la section et le champ focalisé (le plein écran se quitte d'abord) */
  dgeClose(true);
  dgeUncalc();
  if (DGE.hov) { DGE.hov.remove(); DGE.hov = null; }
  DGE.hovEl = null; DGE.hovA = null;
  const w = dgeWrap(), cs = getComputedStyle(g.anchor), pg = g.zone.closest('.dc-page');
  const night = !!(pg && pg.dataset.mode === 'night');       /* la nuit : le champ, l'infobulle et le contour prennent les couleurs de nuit de l'aperçu */
  const box = document.createElement('div');
  box.className = 'dge-ed' + (night ? ' night' : '');
  const grp = /^(gs|rs):/.test(g.paths[0]), coord = /\.coord$/.test(g.paths[0]);
  const lab0 = fields[0].closest('.ed-field') && fields[0].closest('.ed-field').querySelector('label');
  let inputs;
  if (g.list) {       /* une liste à choix : le composant de la suite, sur la case (le <select> copie les options et la valeur de la case de l'éditeur, une recherche si elle en a une) */
    const src = fields[0], s = document.createElement('select');
    Array.prototype.forEach.call(src.children, ch => s.appendChild(ch.cloneNode(true)));
    s.value = src.value;
    ['data-search', 'data-search-empty'].forEach(a => { if (src.hasAttribute(a)) s.setAttribute(a, src.getAttribute(a)); });
    s.setAttribute('data-repick', '');       /* re-choisir l'option déjà choisie ferme aussi la saisie (sans rien écrire) */
    s.setAttribute('aria-label', lab0 ? lab0.textContent.trim() : (src.getAttribute('aria-label') || g.paths[0]));
    box.appendChild(s);
    inputs = [s];
  } else {
    inputs = g.paths.map((p, k) => {
      const el = document.createElement(g.multi ? 'textarea' : 'input');
      if (!g.multi) el.type = 'text';
      el.value = fields[k].value;
      el.setAttribute('autocomplete', 'off');
      el.setAttribute('spellcheck', 'false');
      const lab = fields[k].closest('.ed-field') && fields[k].closest('.ed-field').querySelector('label');
      el.setAttribute('aria-label', lab ? lab.textContent : (fields[k].getAttribute('aria-label') || p));
      el.style.textAlign = g.align === 'r' && !g.multi ? 'right' : 'left';
      el.addEventListener('input', () => { if (DGE.ed && DGE.ed.inputs) { const n = DGE.ed.inputs.indexOf(el); if (n >= 0) DGE.ed.dirty[n] = true; if (coord) dgeCoordCheck(DGE.ed); } });       /* une frappe : la saisie est éditée */
      box.appendChild(el);
      return el;
    });
    if (coord) { const wn = document.createElement('span'); wn.className = 'dge-warn'; wn.setAttribute('aria-hidden', 'true'); wn.textContent = '⚠'; box.appendChild(wn); }
  }
  const frame = dgeBox(g.zone, true, night), tip = document.createElement('div');
  tip.className = 'dge-tip' + (night ? ' night' : '');
  tip.setAttribute('aria-hidden', 'true');
  const tipKey = g.list ? 'dg.edit.tipl' : grp ? (g.cell ? 'dg.edit.tipgc' : 'dg.edit.tipg') : g.cell ? 'dg.edit.tipc' : g.multi ? 'dg.edit.tipm' : 'dg.edit.tip';
  tip.textContent = t(tipKey);
  w.appendChild(box);
  w.appendChild(tip);
  /* la carte de la saisie : l'objet, son groupe et son rang (pour la retrouver si le document est relu pendant la frappe) ; la largeur du cadre (seul un changement de largeur valide) */
  DGE.ed = { g: g, paths: g.paths, orig: fields.map(f => f.value), dirty: g.paths.map(() => false), fields: fields, inputs: inputs, box: box, frame: frame, tip: tip, tipText: t(tipKey), coord: coord, m: null, other: false, styled: null, card: curCard(), gsId: curCard().gsId || '', idx: curIdx, w: window.innerWidth,
             font: { style: cs.fontStyle, weight: cs.fontWeight, size: parseFloat(cs.fontSize), lh: parseFloat(cs.lineHeight), ls: cs.letterSpacing, family: cs.fontFamily } };
  const ed = DGE.ed;
  dgePlace(ed);
  box.addEventListener('keydown', onDgeKey);
  box.addEventListener('focusout', onDgeOut);
  const f0 = g.list ? dgeFocusable(fields[0]) || fields[0] : fields[0];
  const sec = fields[0].closest('details.ed-section');
  dgeFollow(sec ? sec.dataset.section : g.sec, f0, false);
  if (g.list) {
    const s = inputs[0];
    tbmScan(box);
    const m = TBM.map.get(s);
    if (!m) { dgeClose(false); return; }
    ed.m = m; ed.styled = [m.btn];
    dgePlace(ed);
    s.addEventListener('change', () => {       /* un choix valide la saisie : la valeur part dans la case de l'éditeur ; « Autre… » ouvre ensuite l'éditeur sur le champ libre */
      if (DGE.ed !== ed) return;
      const o = s.options[s.selectedIndex];
      ed.other = !!(o && o.hasAttribute('data-keep'));
      dgeClose(true);
    });
    tbmOpen(m);
    if (m.panel) { m.panel.classList.add('dge-list'); if (night) m.panel.classList.add('night'); tbmPlace(m); }
    return;
  }
  inputs[0].focus({ preventScroll: true });
  try { if (selectAll) inputs[0].select(); else inputs[0].setSelectionRange(inputs[0].value.length, inputs[0].value.length); } catch (e) { /* ignore */ }
  if (coord) dgeCoordCheck(ed);
}
/* Une coordonnée que parseCoord ne lit pas : le champ en rouge (le style des heures, ⚠ compris) et l'infobulle le dit ; Entrée écrit quand même, l'éditeur la signale ensuite */
function dgeCoordCheck(ed) {
  const v = ed.inputs[0].value, bad = hasText(v) && !parseCoord(v);
  ed.box.classList.toggle('bad', bad);
  if (bad) ed.inputs[0].setAttribute('aria-invalid', 'true'); else ed.inputs[0].removeAttribute('aria-invalid');
  ed.tip.textContent = bad ? t('nav.coord.bad') : ed.tipText;
  ed.tip.style.left = Math.max(4, dgeRect(ed.g.zone).x + dgeRect(ed.g.zone).w - ed.tip.offsetWidth) + 'px';
}
/* Poser (ou replacer, après un redimensionnement qui garde la largeur : le clavier d'un écran tactile) les champs, l'infobulle et le contour sur la valeur et sa boîte */
function dgePlace(ed) {
  const g = ed.g, w = dgeWrap(), s = dgeScale(), f = ed.font;
  if (!g.anchor.isConnected || !g.zone.isConnected) return;
  const a = dgeRect(g.anchor), zr = dgeRect(g.zone);
  const fs = f.size * s, lh = (f.lh || f.size * 1.25) * s, ls = f.ls === 'normal' ? 'normal' : (parseFloat(f.ls) * s) + 'px';
  let wd = Math.max(a.w, g.minW * s);
  const ht = g.multi ? Math.max(a.h, lh * 3) : Math.max(a.h, lh);
  if (g.cell) wd = Math.min(wd, zr.w);       /* une case de liste : jamais plus large que sa boîte */
  let x = g.align === 'r' ? a.x + a.w - wd : (g.align === 'c' ? a.x + (a.w - wd) / 2 : a.x);
  x = g.cell ? Math.max(zr.x, Math.min(x, zr.x + zr.w - wd))       /* ... et calé dans sa boîte : la case alignée à droite garde son bord droit, à gauche son bord gauche, tant que la borne le permet */
    : Math.max(4, Math.min(x, w.scrollWidth - wd - 4));
  dgePut(ed.box, x, a.y + (a.h - Math.max(a.h, ht)) / 2 * (g.multi ? 0 : 1), wd, ht);
  (ed.styled || ed.inputs).forEach(el => { el.style.font = f.style + ' ' + f.weight + ' ' + fs + 'px/' + lh + 'px ' + f.family; el.style.letterSpacing = ls; });
  dgePut(ed.frame, zr.x - 3, zr.y - 3, zr.w + 6, zr.h + 6);
  dgePut(ed.tip, 0, zr.y + zr.h + 4);
  ed.tip.style.left = Math.max(4, zr.x + zr.w - ed.tip.offsetWidth) + 'px';
}
/* Le rang, dans le document d'aujourd'hui, de la carte où la saisie a été ouverte : le même objet ; sinon (document relu) la carte du même groupe, ou la carte libre au même rang ; -1 si elle n'existe plus */
function dgeCardIdx(ed) {
  let k = doc.cards.indexOf(ed.card);
  if (k < 0 && ed.gsId) k = doc.cards.findIndex(c => c.gsId === ed.gsId);
  if (k < 0 && !ed.gsId && doc.cards[ed.idx] && !doc.cards[ed.idx].gsId) k = ed.idx;
  return k;
}
/* Fermer la saisie sur place : le calque est retiré ; commit : la valeur part dans le champ de l'éditeur de même chemin (input puis change, comme une saisie au clavier), sur la carte où la saisie a été ouverte
   (le champ d'aujourd'hui s'il a été remplacé) ; rien n'est émis pour une valeur inchangée ; une carte qui n'existe plus : la saisie est abandonnée */
/* Le champ de l'éditeur de ce chemin (nav .tos ou .gs) suit-il un point de la route liée ? Son heure et sa vitesse sont celles du point, avec ou sans heures dans la route */
function dgLinkedPath(c, path) {
  const m = /^nav\.(\d+)\.(?:tos|gs)$/.exec(path);
  if (!m) return false;
  const ln = c.nav[parseInt(m[1], 10)], rt = ln ? dgRTcalc(c) : null;
  return !!rt && dgPtOf(rt, ln) >= 0;
}
function dgeClose(commit) {
  const ed = DGE.ed;
  if (!ed) return;
  DGE.ed = null;
  ed.box.removeEventListener('focusout', onDgeOut);
  if (ed.m && TBM.cur === ed.m) tbmClose(false);       /* la liste ouverte sur la case se ferme avec elle */
  [ed.box, ed.frame, ed.tip].forEach(x => { if (x.parentNode) x.parentNode.removeChild(x); });
  if (!commit) return;
  const k = dgeCardIdx(ed);
  if (k < 0) return;
  let paths = ed.paths;
  const cell = ed.g && ed.g.cell;
  if (cell && cell.pid) {       /* une ligne de route : le rang d'aujourd'hui est celui de son pid (la route a pu être relue pendant la saisie, comme DG_UI.fk pour le champ de l'éditeur) ; le point disparu : la saisie est abandonnée */
    const ni = doc.cards[k][cell.list].findIndex(l => l.pid === cell.pid);
    if (ni < 0) return;
    paths = [cell.key === 'altref' ? (cell.list === 'nav' ? 'nref:' : 'rref:') + ni : cell.list + '.' + ni + '.' + cell.key];
  }
  const keep = curIdx;
  curIdx = k;       /* l'écriture va à la carte de la saisie, même si une autre est montrée (le redessin qui suit remet tout en place) */
  try {
    paths.forEach((p, n) => {
      const v = ed.inputs[n].value;
      const lk = dgLinkedPath(curCard(), p);       /* l'heure d'une ligne liée est celle du point, calculée : la valeur de la ligne ne compte pas, seule la valeur ouverte */
      const dp = p.indexOf(':') < 0;       /* un data-path : l'état dit la valeur ; un champ du groupe, une liste de terrain : la valeur de la case à l'ouverture */
      const now = dp ? getPath(curCard(), p) : undefined;       /* une clé absente du document (la vitesse jamais saisie d'une ligne) vaut '' */
      if (lk ? (ed.orig[n] === v && !ed.dirty[n]) : dp ? (now === undefined ? '' : now) === v : ed.orig[n] === v) return;       /* inchangée et pas éditée : rien n'est émis */
      const f = p === ed.paths[n] && ed.fields[n].isConnected ? ed.fields[n] : document.querySelector('#editor ' + dgeSel(p));
      if (!f) return;
      f.value = v;
      f.dispatchEvent(new Event('input', { bubbles: true }));
      f.dispatchEvent(new Event('change', { bubbles: true }));
    });
  } finally { if (doc.cards[keep]) curIdx = keep; }
  if (ed.other) dgeGoOther(ed);
}
/* « Autre … » : la saisie s'est fermée, l'éditeur s'ouvre sur le champ libre (le type d'une carte libre, le nom ou la piste d'un terrain) */
function dgeGoOther(ed) {
  const p = ed.paths[0];
  let m, f = null;
  if ((m = /^(af|afr):(\d+)$/.exec(p))) f = document.querySelector('#editor .li[data-list="fields"][data-i="' + m[2] + '"] .af-free[data-path$=".' + (m[1] === 'af' ? 'name' : 'runway') + '"]');
  else if ((m = /^crew\.(\d+)\.type$/.exec(p))) f = document.querySelector('#editor [data-dg-other="' + m[1] + '"]');
  if (!f) return;
  const d = f.closest('details.ed-section');
  dgFullSet(false);
  dgeFollow(d ? d.dataset.section : ed.g.sec, f, true);
}
/* Avant tout redessin de l'aperçu ou de l'éditeur (théâtre, langue, carte changée, données d'un autre outil ou onglet) : une saisie sur place ouverte est validée d'abord, son calque retiré */
function dgeBeforeRedraw() { if (DGE.ed) dgeClose(true); }
/* Une saisie en cours se valide avant un export ou une impression */
function dgeCommit() { dgeClose(true); }
function onDgeKey(e) {
  if (!DGE.ed) return;
  if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); dgeClose(false); return; }
  if (DGE.ed.g.list) return;       /* une liste : ses touches sont celles du composant (↑ ↓, Entrée, recherche) */
  if (e.key === 'Enter' && (!DGE.ed.g.multi || e.ctrlKey || e.metaKey)) { e.preventDefault(); e.stopPropagation(); dgeClose(true); return; }
  if (e.key === 'Tab' && DGE.ed.g.cell && !e.ctrlKey && !e.altKey && !e.metaKey) {       /* une case de liste : la saisie se valide, puis s'ouvre la case texte voisine de la même ligne (retrouvée après le redessin) ; pas de case de ce côté : la saisie se ferme */
    e.preventDefault(); e.stopPropagation();
    const g = DGE.ed.g, nx = dgeCellNeighbour(g, e.shiftKey ? -1 : 1);
    dgeClose(true);
    const t2 = nx ? dgeCellFind(nx) : null;
    if (t2 && t2.paths.length) dgeEdit(t2, true);
  }
}
function onDgeOut(e) {
  const ed = DGE.ed;
  if (!ed || (e.relatedTarget && ed.box.contains(e.relatedTarget))) return;
  if (ed.m && TBM.cur === ed.m) return;       /* la liste est ouverte : la sortie du champ ne ferme pas la saisie */
  dgeClose(true);       /* quitter le champ valide */
}
/* La liste ouverte sur la case : Échap annule la saisie (avant le composant, qui ne ferait que fermer sa liste), Tab ferme sans changer */
function onDgeListKey(e) {
  const ed = DGE.ed;
  if (ed && ed.m && TBM.cur === ed.m && e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); dgeClose(false); return; }
  if (ed && ed.m && TBM.cur === ed.m && e.key === 'Tab') { dgeClose(true); return; }
  if (e.key === 'Escape' && DGE.calc) { e.preventDefault(); dgeUncalc(); }       /* Échap retire l'infobulle d'une valeur calculée (et ne quitte pas le plein écran du même geste) */
}
/* Un appui hors du panneau de la liste (le composant la ferme et avale le clic) : la saisie est validée, sans changement */
function onDgeListDown(e) {
  const ed = DGE.ed;
  if (!ed || !ed.m) return;
  if (e.target && e.target.closest && (e.target.closest('.tbm-panel') || ed.box.contains(e.target))) return;       /* hors du panneau et du champ */
  dgeClose(true);
}
/* ----- au téléphone et en fenêtre étroite (onglets) : la marque et le bouton ----- */
function dgeUnmark() {
  const m = DGE.mark;
  if (!m) return;
  DGE.mark = null;
  [m.frame, m.btn].forEach(x => { if (x.parentNode) x.parentNode.removeChild(x); });
}
/* Le cadre et le bouton à la place de la boîte marquée : posés à la marque, reposés quand la page change d'échelle (apercu_zoom_block.py) ; le bouton reste dans la partie vue de la largeur */
function dgeMarkPut() {
  const m = DGE.mark;
  if (!m) return;
  const w = dgeWrap(), zr = dgeRect(m.g.zone), left = w.scrollLeft;
  dgePut(m.frame, zr.x - 3, zr.y - 3, zr.w + 6, zr.h + 6);
  dgePut(m.btn, 0, zr.y + zr.h + 6);
  m.btn.style.left = Math.max(left + 4, Math.min(zr.x + zr.w - m.btn.offsetWidth, left + w.clientWidth - m.btn.offsetWidth - 4)) + 'px';
}
function dgeMark(g) {
  dgeUnmark();
  const w = dgeWrap(), frame = dgeBox(g.zone, true), btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'dge-go';
  btn.textContent = t('dg.edit.go', { 'boîte': g.title, box: g.title });
  w.appendChild(btn);
  btn.addEventListener('click', e => { e.stopPropagation(); dgeGo(g); });
  DGE.mark = { g: g, frame: frame, btn: btn };
  dgeMarkPut();
  const br = btn.getBoundingClientRect(), wr = w.getBoundingClientRect();
  if (br.bottom > wr.bottom - 8) w.scrollTop += br.bottom - wr.bottom + 16;
}
function dgeGo(g) {
  dgeUnmark();
  dgFullSet(false);       /* « ✎ Modifier … » quitte le plein écran d'abord */
  const tab = Object.keys(DG_TAB_SECTIONS).find(k => DG_TAB_SECTIONS[k].indexOf(g.sec) >= 0);
  if (tab) setActiveTab(tab);
  dgeOpen(g, true);
}
/* ----- le clic sur l'aperçu ----- */
function onDgeClick(e) {
  if (DGE.skip && performance.now() - DGE.skip < 1000) { DGE.skip = 0; return; }       /* ce clic a déjà agi (au relâcher, après la validation d'une saisie) */
  DGE.skip = 0;
  let el = e.target, pt = { x: e.clientX, y: e.clientY };
  const tp = DGE.tap;
  DGE.tap = null;
  if (tp && performance.now() - tp.t < 1000 && (!el.isConnected || !document.getElementById('preview').contains(el))) { el = document.elementFromPoint(tp.x, tp.y); pt = { x: tp.x, y: tp.y }; }       /* au doigt, la sortie du champ vient après le relâcher : le clic retrouve sa case dans l'aperçu refait */
  dgeAct(el, pt);
}
function dgeAct(el, pt) {
  dgeUncalc();
  const prev = document.getElementById('preview');
  if (!el || !prev.contains(el)) { if (DGE.mark && !(el && DGE.mark.btn.contains(el))) dgeUnmark(); return; }
  const z = dgeZone(el);
  if (DG_TABS.matches) { const g = z ? dgeTargetBase(el, z) : null; if (g) dgeMark(g); else dgeUnmark(); return; }
  if (!z) return;
  const g = dgeTarget(el, z, pt);
  if (g.calc) dgeCalc(g);
  else if (g.paths && g.paths.length && uiFinePointer()) dgeEdit(g);
  else if (g.sec) { dgFullSet(false); dgeOpen(g, true); }       /* le titre, une boîte sans valeur, ou (au doigt, sans souris) une valeur : la section s'ouvre dans l'éditeur, le champ de même chemin prend le focus (le plein écran se quitte d'abord) */
}
/* Un seul clic suffit : pendant une saisie sur place, l'appui sur une autre case de l'aperçu fait sortir du champ (la saisie est validée, l'aperçu refait) ;
   au relâcher, la case sous le point est retrouvée dans l'aperçu refait, par la même règle que le clic, et le clic qui suit est ignoré */
function onDgeDown(e) {
  DGE.skip = 0; DGE.tap = null;       /* un geste neuf : rien d'un geste précédent ne reste */
  DGE.pend = DGE.ed && !DGE.ed.box.contains(e.target) && document.getElementById('preview').contains(e.target) ? { id: e.pointerId } : null;
}
function onDgeUp(e) {
  const p = DGE.pend;
  DGE.pend = null;
  if (p && p.id === e.pointerId && DGE.ed) DGE.tap = { x: e.clientX, y: e.clientY, t: performance.now() };
  if (!p || p.id !== e.pointerId || DGE.ed) return;
  DGE.skip = performance.now();
  dgeAct(document.elementFromPoint(e.clientX, e.clientY), { x: e.clientX, y: e.clientY });
}
/* L'aperçu est refait : les éléments marqués ou survolés n'existent plus */
function dgeRendered() {
  if (DGE.hov) { DGE.hov.remove(); DGE.hov = null; }
  DGE.hovEl = null; DGE.hovA = null;
  dgeUnmark();
  dgeUncalc();
}
function dgeBind() {
  const w = dgeWrap();
  w.addEventListener('pointermove', onDgeMove);
  w.addEventListener('pointerleave', () => dgeHover(null));
  w.addEventListener('click', onDgeClick);
  w.addEventListener('pointerdown', onDgeDown, true);
  w.addEventListener('pointerup', onDgeUp);
  document.addEventListener('click', e => { if (DGE.mark && !w.contains(e.target) && !azBarHas(e.target)) dgeUnmark(); if (DGE.calc && !(DGE.skip && performance.now() - DGE.skip < 1000)) dgeUncalc(); }, true);       /* le prochain clic retire l'infobulle d'une valeur calculée (celui qui l'a posée, au relâcher, non) */
  document.addEventListener('keydown', onDgeListKey, true);
  document.addEventListener('pointerdown', onDgeListDown, true);
  window.addEventListener('scroll', () => { if (DGE.ed && DGE.ed.m && TBM.cur !== DGE.ed.m) dgeClose(true); }, true);       /* le composant a fermé sa liste (défilement) : la saisie se valide, sans changement */
  uiFineWatch(() => { if (!uiFinePointer()) { dgeBeforeRedraw(); dgeRendered(); } });       /* plus de pointeur précis qui survole : une saisie sur place ouverte est validée, son calque et le survol retirés */
  DG_TABS.addEventListener('change', () => { dgeClose(true); dgeRendered(); if (DG_FULL && DG_TABS.matches && document.body.dataset.activeTab !== 'preview') setActiveTab('preview'); });       /* en onglets le plein écran n'a que l'aperçu : la barre d'onglets est cachée */
  /* seul un changement de largeur valide une saisie ouverte ; une hauteur qui change (le clavier d'un écran tactile) la replace */
  window.addEventListener('resize', () => { if (DGE.ed) { if (window.innerWidth !== DGE.ed.w) dgeClose(true); else dgePlace(DGE.ed); } dgeRendered(); });
}

/* ============= ÉDITEUR ============= */
function getPath(obj, path) {
  return path.split('.').reduce((o, k) => (o == null ? undefined : o[k]), obj);
}
function setPath(obj, path, val) {
  const keys = path.split('.');
  let o = obj;
  for (let i = 0; i < keys.length - 1; i++) o = o[keys[i]];
  o[keys[keys.length - 1]] = val;
}

const LIST_SPECS = {
  'mission.execution': { max: LIMITS.steps, make: () => '' },
  'times': { max: LIMITS.times, make: () => ({ label: '', value: '' }) },
  'crew': { max: LIMITS.crew, make: () => ({ callsign: '', pilot: '', type: '', board: '' }) },
  'nav': { max: LIMITS.nav, make: () => ({ name: '', course: '', distance: '', altitude: '', tos: '', note: '', coord: '' }) },
  'refs': { max: REFS_CARD_MAX, full: items => items.filter(x => x.pid).length >= LIMITS.refs, make: () => ({ name: '', coord: '', altitude: '', note: '' }) },
  'radios': { max: LIMITS.radios, make: () => ({ name: '', channels: [] }) },
  'radios.*.channels': { max: LIMITS.channels, make: () => ({ channel: '', label: '', frequency: '', modulation: '' }) },
  'fields': { max: LIMITS.fields, make: () => ({ role: '', icao: '', name: '', runway: '', frequency: '' }) },
  'loadout': { max: LIMITS.loadout, make: () => '' },
  'threats': { max: LIMITS.threats, make: () => '' }
};
function listSpec(path) { return LIST_SPECS[path.replace(/\.\d+\./g, '.*.')]; }

/* Exemple grisé d'un champ : clé ph.<chemin> (indices de liste → *) ; jamais écrit dans l'état */
function phAttr(path) {
  const key = 'ph.' + path.replace(/\.\d+(?=\.|$)/g, '.*');
  return ' placeholder="' + esc(t(key)) + '"';
}
/* La date de l'en-tête est un champ texte, AAAA-MM-JJ : une saisie d'une autre forme est gardée telle quelle et le champ prend la couleur d'avertissement */
function dgDateBad(v) {
  v = String(v == null ? '' : v).trim();
  return v !== '' && !(/^\d{4}-\d{2}-\d{2}$/.test(v) && !isNaN(new Date(v + 'T00:00:00Z')) && new Date(v + 'T00:00:00Z').toISOString().slice(0, 10) === v);
}
function dgDateAttr(v) { return dgDateBad(v) ? ' class="bad" aria-invalid="true"' : ''; }
function fInput(labelKey, path, value, extra) {
  return '<div class="ed-field"><label>' + esc(t(labelKey)) + '</label><input type="text" data-path="' + path + '" value="' + esc(value) + '"' + phAttr(path) + (extra || '') + '></div>';
}
function fInputBare(path, value, extra) {
  return '<div class="ed-field"><input type="text" data-path="' + path + '" value="' + esc(value) + '"' + phAttr(path) + (extra || '') + '></div>';
}
function fArea(labelKey, path, value) {
  return '<div class="ed-field"><label>' + esc(t(labelKey)) + '</label><textarea data-path="' + path + '"' + phAttr(path) + '>' + esc(value) + '</textarea></div>';
}
function fSelect(labelKey, path, value, options) {
  return '<div class="ed-field"><label>' + esc(t(labelKey)) + '</label><select data-path="' + path + '">' +
    options.map(o => '<option value="' + esc(o[0]) + '"' + (o[0] === value ? ' selected' : '') + (o[2] ? ' disabled' : '') + '>' + esc(o[1]) + '</option>').join('') +
    '</select></div>';
}

/* bare : la classe d'un élément qui porte ses propres gestes (un point de la Navigation) : ni colonne ↑ ↓ ×, ni cadre */
function listHtml(path, items, renderItem, addKey, locked, bare) {
  const spec = listSpec(path), dis = locked ? ' disabled' : '';
  const rows = items.map((it, i) => bare ? '<div class="li ' + bare + '" data-list="' + path + '" data-i="' + i + '">' + renderItem(it, i) + '</div>' :
    '<div class="li" data-list="' + path + '" data-i="' + i + '"><div class="li-main">' + renderItem(it, i) + '</div><div class="li-ctl">' +
    '<button type="button" class="ed-btn-icon neutral" data-act="up" data-list="' + path + '" data-i="' + i + '"' + (i === 0 || locked ? ' disabled' : '') + ' title="' + esc(t('li.up')) + '" aria-label="' + esc(t('li.up')) + '">↑</button>' +
    '<button type="button" class="ed-btn-icon neutral" data-act="down" data-list="' + path + '" data-i="' + i + '"' + (i === items.length - 1 || locked ? ' disabled' : '') + ' title="' + esc(t('li.down')) + '" aria-label="' + esc(t('li.down')) + '">↓</button>' +
    '<button type="button" class="ed-btn-icon" data-act="remove" data-list="' + path + '" data-i="' + i + '"' + dis + ' title="' + esc(t('li.del')) + '" aria-label="' + esc(t('li.del')) + '">×</button>' +
    '</div></div>').join('');
  return '<div class="ed-list' + (bare ? ' nav-pts' : '') + '">' + rows + '</div>' +
    '<button type="button" class="ed-btn-add" data-act="add" data-list="' + path + '"' + (items.length >= spec.max || locked || (spec.full && spec.full(items)) ? ' disabled' : '') + '>' + esc(Array.isArray(addKey) ? t(addKey[0], addKey[1]) : t(addKey)) + '</button>';
}


/* Réglages de la navigation (en tête de la section) : « Affichage » reste à la carte ; la référence de cap, la déclinaison et l'année sont ceux de la mission (mp_nav_v1), les mêmes qu'au Route Planner */
function navDeclMissing(c) { return dgN.ref === 'mag' && dgN.mode === 'manual' && parseDecl(dgN.decl) == null; }

/* La ligne de source de l'année et le modèle de DCS : celles du Route Planner (dvSrcHtml) */
function dgFill(key, file, date) {
  return esc(t(key)).split('{date}').join(esc(date)).split('{file}').join('<span class="dv-file">' + esc(file) + '</span>');
}
/* Le champ Année (verrouillé quand la mission, la date de la route ou celle de la datacard la donne, sauf « Forcer »), son bouton Forcer et la ligne de source */
function dgYearHtml(c) {
  const ys = dgNavYear(c), lock = (ys.src === 'mission' || ys.src === 'route' || ys.src === 'card') && !dgN.force, forceOk = ys.src === 'mission' || ys.src === 'forced' || ys.src === 'route' || ys.src === 'routeForced' || ys.src === 'card' || ys.src === 'cardForced';
  return '<div class="ed-field-row"><div class="ed-field"><label>' + esc(t('f.nav.year')) + '</label><input type="text" data-navset="year" value="' + esc(lock ? ys.year : dgN.year) + '" inputmode="numeric" maxlength="4" autocomplete="off" spellcheck="false" placeholder="' + esc(t('ph.navDisplay.year')) + '"' + (lock ? ' disabled' : '') + '></div>' +
    (forceOk ? '<div class="ed-field"><label>&nbsp;</label><button type="button" class="ed-btn-add sm' + (dgN.force ? ' on' : '') + '" data-navforce="1" aria-pressed="' + (dgN.force ? 'true' : 'false') + '">' + esc(t('dv.force')) + '</button></div>' : '<div class="ed-field"></div>') + '</div>' +
    '<div class="ui-note" data-nav-vhelp>' + navVarHelp(c) + '</div>';
}
/* La date de la datacard change : le champ Année, son bouton et sa ligne de source suivent, sans refaire l'éditeur (le curseur reste dans la date) */
function dgYearSync(c) {
  const inp = document.querySelector('#editor [data-navset="year"]');
  const row = inp && inp.closest('.ed-field-row'), help = row && row.nextElementSibling;
  if (!row || !help || !help.hasAttribute('data-nav-vhelp')) return;
  row.insertAdjacentHTML('beforebegin', dgYearHtml(c));
  row.remove(); help.remove();
}
function navVarHelp(c) {
  const ys = dgNavYear(c);
  return '<b>' + esc(t('dv.tag.' + ys.src)) + '</b> ' + dgFill('dv.src.' + ys.src, ys.file, ys.date) + '<br>' + esc(t('dv.src.model', { e: magModel(ys.y) }));
}
function fSelectD(labelKey, attr, value, options) {
  return '<div class="ed-field"><label>' + esc(t(labelKey)) + '</label><select data-navset="' + attr + '">' +
    options.map(o => '<option value="' + esc(o[0]) + '"' + (o[0] === value ? ' selected' : '') + '>' + esc(o[1]) + '</option>').join('') +
    '</select></div>';
}

/* « Cap » : deux boutons segmentés (comme au Route Planner), la valeur est celle de la mission (mp_nav_v1) */
function fSegD(labelKey, attr, value, options) {
  return '<div class="ed-field"><label>' + esc(t(labelKey)) + '</label><span class="ui-seg" role="group" aria-label="' + esc(t(labelKey)) + '">' +
    options.map(o => '<button type="button" class="ui-seg-btn" data-navseg="' + attr + '" data-v="' + esc(o[0]) + '" aria-pressed="' + (o[0] === value ? 'true' : 'false') + '">' + esc(o[1]) + '</button>').join('') +
    '</span></div>';
}

function navSettingsHtml(c) {
  const nd = c.navDisplay, mag = dgN.ref === 'mag', calc = dgN.mode === 'calc', di = dgDiss(c);
  /* L'ordre de la rangée : Affichage (propre à la datacard), puis la pastille « pour toute la mission », qui ne marque que Cap et Déclinaison (mp_nav_v1) et leurs champs */
  let h = '<div class="ed-field-row ed-navset ed-navset-one">' +
    fSelect('f.nav.display', 'navDisplay.mode', nd.mode, [['course', t('nav.mode.course')], ['diss', t('nav.mode.diss') + (di.ok ? '' : ' — ' + t('nav.mode.diss.' + di.why)), !di.ok], ['mgrs', t('nav.mode.mgrs')], ['dms', t('nav.mode.dms')]]) + '</div>' +
    '<div class="ed-navset-tag"><span class="cr-tag linked">' + esc(t('nav.common')) + '</span></div>' +
    '<div class="ed-field-row ed-navset">' +
    fSegD('f.nav.ref', 'ref', dgN.ref, [['true', t('nav.ref.true')], ['mag', t('nav.ref.mag')]]) +
    (mag ? fSelectD('f.nav.vmode', 'mode', dgN.mode, [['calc', t('nav.vmode.calc')], ['manual', t('nav.vmode.manual')]]) : '<div class="ed-field"></div>') + '</div>';
  if (mag && !calc) {
    h += '<div class="ed-field-row"><div class="ed-field"><label>' + esc(t('f.nav.decl')) + '</label><input type="text" data-navset="decl" value="' + esc(dgN.decl) + '" inputmode="decimal" autocomplete="off" placeholder="' + esc(t('ph.navDisplay.decl')) + '"></div></div>' +
      '<div class="ui-note">' + esc(t('nav.decl.help')) + '</div>';
  }
  if (mag && calc) {
    h += dgYearHtml(c);
  }
  return h +
    '<div class="ui-note">' + esc(t('f.nav.coord')) + (CURRENT_LANG === 'fr' ? ' : ' : ': ') + esc(t('nav.coord.help')) + '</div>' +
    '<div class="ui-note">' + esc(t('nav.rule')) + '</div>' +
    '<div class="ui-bandeau err" data-nav-warn' + (navDeclMissing(c) ? '' : ' hidden') + '>' + esc(t('nav.decl.warn')) + '</div>';
}

/* Le bandeau de la route, en tête de la section Navigation : liée, aucune, non créée, supprimée, d'un autre théâtre */
function navPts(n) { return t(n === 1 ? 'nr.pt.1' : 'nr.pt.n', { n: n }); }
function navBannerHtml(c) {
  const rs = dgRouteSet(), info = dgRouteInfo(c, rs), routes = dgRoutesOfC(rs).filter(r => r.rid !== info.rid);
  const cName = dgNewRouteName(c);
  let cls = '', top, sub;
  if (info.state === 'linked') {
    const m = c.refs.filter(x => x.pid && dgRefsHidden(c).indexOf(x.pid) < 0).length;
    top = '<span class="nr-name">' + esc(hasText(info.name) ? info.name : t('nr.unnamed')) + '</span><span class="cr-tag linked">' + esc(t('nr.tag')) + '</span>';
    sub = t('nr.sub', { p: navPts(info.route.points.length), m: t('nr.ref', { m: m }) }) + (c.nav.length > LIMITS.nav ? ' ' + t('nr.over', { n: c.nav.length }) : '');
  } else {
    cls = info.state === 'none' ? ' none' : ' full';
    top = '<span class="cr-tag ' + (info.state === 'none' ? 'free' : 'gone') + '">' + esc(t('nr.tag.' + info.state)) + '</span>';
    sub = info.state === 'none' && dgGroupPoints(c).length ? t('nr.grp', { r: cName }) : t('nr.' + info.state, { name: hasText(info.name) ? info.name : cName, th: info.th ? t('th.' + info.th) : '' });
  }
  const link = routes.length ? '<div class="ed-field nr-link"><label>' + esc(t('nr.link.k')) + '</label><select data-nr-link="1"><option value="">' + esc(t(info.state === 'linked' ? 'nr.link.other' : 'nr.link.exist')) + ' ▾</option>' +
    routes.map(r => '<option value="' + esc(r.rid) + '">' + esc(t('nr.opt', { name: hasText(r.name) ? r.name : t('nr.unnamed'), n: r.points.length })) + '</option>').join('') + '</select></div>' : '';
  return '<div class="nav-route' + cls + '"><div class="nr-top"><span class="nr-k">' + esc(t('nr.k')) + '</span>' + top + '</div><div class="nr-sub">' + esc(sub) + '</div>' + link + '</div>';
}

function coordState(raw, pt, g) {
  if (!pt && g && g.est && !hasText(raw)) return { cls: 'ok', text: t(g.estDir === 'next' ? 'nav.est.next' : 'nav.est.prev') + ' ' + (toMGRS(g.est.lat, g.est.lon) || '—') + ' · ' + toDMS(g.est.lat, g.est.lon) };
  if (!hasText(raw)) return { cls: '', text: '' };
  if (!pt) return { cls: 'bad', text: t('nav.coord.bad') };
  return { cls: 'ok', text: '✓ ' + (toMGRS(pt.lat, pt.lon) || '—') + ' · ' + toDMS(pt.lat, pt.lon) };
}

/* Remet à jour, sans refaire l'éditeur (le curseur reste en place) : lignes d'état, Cap et Distance calculés, avertissement */
function syncNavEditor(force, wrote) {
  const c = curCard();
  const legs = navLegs(c);
  const act = document.activeElement;
  const rt = dgRTcalc(c);
  document.querySelectorAll('#editor .li[data-list="nav"]').forEach(li => {
    const i = parseInt(li.dataset.i, 10);
    const x = c.nav[i], g = legs[i];
    if (!x || !g) return;
    const st = li.querySelector('[data-coord-state]');
    if (st) { const o = coordState(x.coord, g.pt, g); st.textContent = o.text; st.className = 'ed-coord ' + o.cls; }
    [['course', g.calc ? g.calc.cap : x.course], ['distance', g.calc ? g.calc.distE : x.distance]].forEach(p => {
      const el = li.querySelector('[data-path="nav.' + i + '.' + p[0] + '"]');
      if (!el) return;
      if ((force || el !== act) && el.value !== p[1]) el.value = p[1];       /* le champ en cours de saisie n'est pas écrasé */
    });
    const co = li.querySelector('[data-path="nav.' + i + '.coord"]');
    if (co && force && x.pid && co.value !== x.coord) co.value = x.coord;
    const nm = li.querySelector('[data-path="nav.' + i + '.name"]');
    if (nm && x.pid && nm !== act && nm.value !== x.name) nm.value = x.name;       /* une extrémité de la route renommée */
    dgSyncPoint(li, rt, i, x, act, wrote);
  });
  const def = document.querySelector('#editor [data-gsdef]');
  if (def && def !== act) def.value = dgGsDefText();
  const mg = document.querySelector('#editor [data-mgdef]');
  if (mg && mg !== act) mg.value = String(dgMgNow());
  dgSyncBanners(rt);
  dgSuSync(c);
  const w = document.querySelector('#editor [data-nav-warn]');
  if (w) w.hidden = !navDeclMissing(c);
}

/* Points de référence : la ligne d'état de chaque coordonnée, sans refaire l'éditeur */
function syncRefsEditor() {
  const c = curCard();
  document.querySelectorAll('#editor .li[data-list="refs"]').forEach(li => {
    const x = c.refs[parseInt(li.dataset.i, 10)];
    const st = li.querySelector('[data-coord-state]');
    if (!x || !st) return;
    const o = coordState(x.coord, parseCoord(x.coord), null);
    st.textContent = o.text; st.className = 'ed-coord ' + o.cls;
  });
}

/* La rangée Carburant | Poids de la section « Carburant et emport », puis JOKER | BINGO : saisis (carte libre, ou emport du Flight Configurator décoché), ou calculés d'après l'emport du Flight Configurator, en lecture seule avec la pastille FC,
   une rangée par lot d'appareils identiques (les rangs suivent le libellé quand il y en a plusieurs) */
function dgFuelFieldsHtml(c) {
  const jb = '<div class="ed-field-row">' + fInput('f.joker', 'fuel.joker', c.fuel.joker) + fInput('f.bingo', 'fuel.bingo', c.fuel.bingo) + '</div>';
  const lots = dgFuelView(c);
  if (lots === null) return '<div class="ed-field-row">' + fInput('f.fuelqty', 'fuel.amount', c.fuel.amount) + fInput('f.weight', 'fuel.weight', c.fuel.weight) + '</div>' + jb;
  const mu = t('u.' + dgU.mass);
  const ro = (key, sfx, v) => '<div class="ed-field"><label>' + esc(t(key) + sfx) + ' <span class="sh" title="' + esc(t('sh.tip')) + '">FC</span></label><input type="text" value="' + esc(v) + '" readonly></div>';
  return lots.map(l => {
    const sfx = lots.length > 1 ? ' \u00b7 ' + dgRanks(l.ranks) : '';
    return '<div class="ed-field-row">' + ro('f.fuelqty', sfx, l.fuel === null ? '' : dgMassCalc(l.fuel) + ' ' + mu) + ro('f.weight', sfx, l.weight === null ? '' : dgMassCalc(l.weight) + ' ' + mu + (l.unc ? ' + ?' : '')) + '</div>';
  }).join('') + jb;
}

/* ============= MÉTÉO : L'ASSISTANT METAR ET « REPRENDRE DE LA MISSION D'HQ » ============= */
/* Sous le champ METAR : le formulaire du bloc commun (metar_block.py), et la météo, la date et l'heure de la mission ouverte dans HQ pour la carte affichée seule.
   DG_MA.card : la carte dont l'assistant est ouvert. Rien ne s'enregistre ; un changement de carte le referme (renderEditor). */
const DG_MA = { card: null };
function dgMaOpen(c) { return !!c && DG_MA.card === c; }
/* Le contenu d'une carte tel qu'il se relit (normalizeCard), l'ordre des clés mis à part */
function dgMaContent(c) {
  return JSON.stringify(normalizeCard(clone(c)), (k, v) => gsIsObj(v) ? Object.keys(v).sort().reduce((o, x) => { o[x] = v[x]; return o; }, {}) : v);
}
/* L'OACI par défaut : celui du terrain de départ de la carte, sinon rien (jamais au hasard) */
function dgMaIcao(c) {
  const f = c.fields.find(x => x && x.role === 'dep'), v = f ? str(f.icao).trim().toUpperCase() : '';
  return /^[A-Z]{4}$/.test(v) ? v : '';
}
/* Les paramètres d'où part l'assistant : le METAR de la carte s'il se lit (decodeMetar y trouve quelque chose), sinon les valeurs d'origine */
function dgMaParams(c) {
  const m = str(c.weather.metar).trim().toUpperCase();
  const p = (decodeMetar(m).any && parseMetarString(m)) || _metarDefaults();
  if (!p.icao) p.icao = dgMaIcao(c);
  return p;
}
function dgMaHtml(c) {
  const open = dgMaOpen(c);
  return '<div class="dg-ma"><div class="dg-ma-btns">' +
    '<button type="button" class="ed-btn-add" data-ma="toggle" aria-expanded="' + open + '" aria-controls="dg-ma-box">' + esc(t('editor.sitac.metarAssistant')) + '</button>' +
    '<button type="button" class="ed-btn-add" id="dg-ma-hq" data-ma="hq" aria-describedby="dg-ma-hq-help">' + esc(t('metar.hq.btn')) + '</button></div>' +
    '<p class="ui-note" id="dg-ma-hq-help" hidden></p>' +
    '<div id="dg-ma-box"' + (open ? '' : ' hidden') + '></div></div>';
}
/* Le formulaire, posé sous les boutons (à l'ouverture, à un redessin de la section, à Calme, VRB, CAVOK et Nuages) */
function dgMaDraw() {
  const box = document.getElementById('dg-ma-box');
  if (!box || !dgMaOpen(curCard())) return;
  maRender(box, _metarParams, { render: dgMaRedraw, insert: dgMaInsert });
  tbmScan(box);       /* le bouton de la liste Nuages est posé tout de suite : le focus peut lui revenir */
}
/* Ce qu'un redessin ferait perdre : le contrôle qui a le focus (rien s'il est ailleurs) et « Plus » ouvert */
function dgMaKeep() {
  const w = document.querySelector('#editor .dg-ma'), a = document.activeElement;
  if (!w) return null;
  const more = w.querySelector('details.metar-more');
  let sel = '';
  if (a && w.contains(a)) {
    if (a.id) sel = '#' + a.id;
    else if (a.dataset.ma) sel = '[data-ma="' + a.dataset.ma + '"]';
    else if (a.classList.contains('ma-phenom')) sel = '.ma-phenom[value="' + a.value + '"]';
    else if (a.tagName === 'SUMMARY') sel = 'details.metar-more > summary';
    else if (a.classList.contains('tbm-trigger')) sel = '.tbm-trigger[aria-controls="' + a.getAttribute('aria-controls') + '"]';
  }
  return { more: !!more && more.open, sel: sel, caret: sel && a.type === 'text' ? [a.selectionStart, a.selectionEnd] : null };
}
function dgMaKept(k) {
  const w = document.querySelector('#editor .dg-ma');
  if (!w || !k) return;
  const more = w.querySelector('details.metar-more'), el = k.sel ? w.querySelector(k.sel) : null;
  if (more && k.more) more.open = true;
  if (!el) return;
  el.focus({ preventScroll: true });
  if (k.caret) el.setSelectionRange(k.caret[0], k.caret[1]);
}
/* Le formulaire refait par un de ses gestes (Calme, VRB, CAVOK, Nuages) */
function dgMaRedraw() {
  const k = dgMaKeep();
  dgMaDraw();
  dgMaKept(k);
}
function dgMaToggle(btn) {
  const c = curCard(), open = !dgMaOpen(c), box = document.getElementById('dg-ma-box');
  DG_MA.card = open ? c : null;
  if (open) _metarParams = dgMaParams(c);
  btn.setAttribute('aria-expanded', String(open));
  box.hidden = !open;
  box.textContent = '';
  dgMaDraw();
}
/* « Restaurer » après un geste de la météo : le document d'avant ; l'assistant ouvert sur la carte qui reste affichée la suit */
function dgMaBack(m) {
  const open = dgMaOpen(curCard()) && curIdx === m.curIdx;
  doc = m.doc; curIdx = m.curIdx;
  try { DG_DOC.raw = localStorage.getItem(KEY_STATE) || ''; } catch (e) { /* ignore */ }
  if (open) { DG_MA.card = curCard(); _metarParams = dgMaParams(curCard()); }
  renderAll();
}
/* « Insérer dans METAR » : le METAR de la carte, décodé ; l'assistant se referme */
function dgMaInsert(metar) {
  const c = curCard();
  if (!dgMaOpen(c)) return;
  dgeCommit(); dgTypFlush();       /* une saisie en attente s'écrit avant la copie que « Restaurer » rend */
  /* la météo telle que le geste la laissera (comme syncMetar), pour savoir si un champ rempli va changer */
  const d = decodeMetar(metar), next = Object.assign({}, c.weather, { metar: metar }, d.any ? { wind: d.wind, visibility: d.visibility, qnh: d.qnh, clouds: d.clouds } : {});
  const lost = ['metar', 'wind', 'visibility', 'qnh', 'clouds'].some(k => hasText(c.weather[k]) && c.weather[k] !== next[k]);
  const run = () => {
    DG_MA.card = null;
    c.weather.metar = metar;
    syncMetar(c);
    renderEditor();
    touch();
    const b = document.querySelector('#editor [data-ma="toggle"]');
    if (b) b.focus({ preventScroll: true });
  };
  if (lost) replaceWithRestore({ keys: [KEY_STATE], mem: dgMem, back: dgMaBack, msg: t('toast.metarReplaced'), run });
  else run();
}
/* La mission d'HQ pour le bouton : { wx : sa date, son heure et son METAR (ou null sans mission lisible), on : elle a au moins l'un des trois, why : la raison du bouton grisé } */
function dgMaHq() {
  const o = mlSnap() ? impReadHqObject() : null, wx = o ? dgHqWx(o) : null;
  return { wx: wx, on: !!wx && !!(wx.date || wx.time || wx.metar), why: o ? 'metar.hq.nowx' : 'metar.hq.off' };
}
/* « Reprendre de la mission d'HQ » : grisé, avec sa raison (infobulle et ligne d'aide) ; il suit la mission ouverte ou retirée */
function dgMaHqSync() {
  const btn = document.getElementById('dg-ma-hq'), help = document.getElementById('dg-ma-hq-help');
  if (!btn || !help) return;
  const hq = dgMaHq();
  btn.disabled = !hq.on;
  btn.setAttribute('aria-disabled', String(!hq.on));
  if (hq.on) btn.removeAttribute('title'); else btn.title = t(hq.why);
  help.textContent = hq.on ? '' : t(hq.why);
  help.hidden = hq.on;
}
/* La carte affichée seule prend la météo, la date et l'heure de la mission, comme à l'import (dgHqFillCard). Un champ vide se remplit sans rien dire ; une valeur différente passe par « Remplacer » */
function dgMaTake() {
  const hq = dgMaHq();
  if (!hq.on) { dgMaHqSync(); return; }
  dgeCommit(); dgTypFlush();
  const c = curCard(), next = clone(c), what = [];
  dgHqFillCard(next, hq.wx);
  if (['metar', 'wind', 'visibility', 'qnh', 'clouds'].some(k => hasText(c.weather[k]) && c.weather[k] !== next.weather[k])) what.push('wx');
  ['date', 'time'].forEach(k => { if (hasText(c.meta[k]) && c.meta[k].trim() !== next.meta[k]) what.push(k); });
  const noWx = hq.wx.metar ? '' : t('metar.hq.nowx');
  const run = () => {
    dgHqFillCard(c, hq.wx);
    if (hq.wx.metar && dgMaOpen(c)) _metarParams = dgMaParams(c);
    persistState();
    renderAll();
    const b = document.getElementById('dg-ma-hq');
    if (b) b.focus({ preventScroll: true });
  };
  if (!what.length) { run(); if (noWx) showToast(noWx); return; }
  replaceWithRestore({ keys: [KEY_STATE], mem: dgMem, back: dgMaBack, msg: t('toast.hqReplaced', { what: what.map(k => t('toast.hqWhat.' + k)).join(', ') }) + (noWx ? ' · ' + noWx : ''), run });
}

const SECTION_BUILDERS = {
  /* L'en-tête : le même qu'au Briefing Generator (Opération · Mission, puis Date · Heure (L)) */
  header: c =>
    '<div class="ed-field-row">' + fInput('f.operation', 'meta.operation', c.meta.operation) + fInput('f.mission', 'meta.mission', c.meta.mission) + '</div>' +
    '<div class="ed-field-row">' + fInput('f.date', 'meta.date', c.meta.date, dgDateAttr(c.meta.date)) + fInput('f.time', 'meta.time', c.meta.time) + '</div>',

  /* Méta : la classification et la référence du document, en dernière section */
  meta: c =>
    fSelect('f.classification', 'meta.classification', c.meta.classification, CLASSIF_KEYS.map(k => [k, t('classif.' + k)])) +
    fInput('f.docRef', 'meta.docRef', c.meta.docRef),

  mission: c =>
    fArea('f.objective', 'mission.objective', c.mission.objective) +
    '<div class="ed-field"><label>' + esc(t('f.steps')) + '</label></div>' +
    listHtml('mission.execution', c.mission.execution, (s, i) => fInputBare('mission.execution.' + i, s), 'add.step'),

  group: c => groupBoxHtml(c),

  /* La Navigation et ses horaires : l'en-tête de la route, la Mise en route seule, les réglages, la vitesse par défaut, les bandeaux et les points (comme au Route Planner), puis « Autres horaires » */
  nav: c => {
    const rtT = dgRTcalc(c);
    return navBannerHtml(c) + dgSuHtml(c, rtT) + navSettingsHtml(c) + dgGsDefHtml() + dgRedBanner(rtT) + dgAmbBanner(rtT) + dgNavListHtml(c, rtT) + dgOtherHtml(c, rtT);
  },

  refs: c => {
    const own = c.refs.some(x => !x.pid && parseCoord(x.coord)), full = c.refs.filter(x => x.pid).length >= LIMITS.refs;
    return '<div class="nav-route"><div class="nr-top"><span class="nr-k">' + esc(t('nr.k')) + '</span><span class="cr-tag linked">' + esc(t('nr.tag')) + '</span></div><div class="nr-sub">' + esc(t('refs.note')) + '</div>' +
      (own && full ? '<div class="nr-sub">' + esc(t('refs.own.full')) + '</div>' : '') + '</div>' +
    '<div class="ui-note">' + esc(t('f.nav.coord')) + (CURRENT_LANG === 'fr' ? ' : ' : ': ') + esc(t('nav.coord.help')) + '</div>' +
    listHtml('refs', c.refs, (x, i) => {
      const st = coordState(x.coord, parseCoord(x.coord), null), rt = !!x.pid, off = rt && dgRefsHidden(c).indexOf(x.pid) >= 0;
      const al = rt ? (DG_ALTREFR[x.pid] || 'MSL') : '';
      return '<div class="' + (off ? 'ref-off' : 'ref-on') + '">' +
        (rt ? '<label class="ed-chk"><input type="checkbox" data-rshow="' + esc(x.pid) + '"' + (off ? '' : ' checked') + '><span>' + esc(t('f.ref.on')) + '</span></label>' : '') +
        '<div class="li-grid gs">' + fInput('f.nav.name', 'refs.' + i + '.name', x.name) + '</div>' +
        '<div class="li-grid gs"><div class="ed-field"><label>' + esc(t('f.nav.coord')) + '</label>' +
        '<input type="text" data-path="refs.' + i + '.coord" value="' + esc(x.coord) + '"' + phAttr('refs.' + i + '.coord') + ' autocomplete="off" spellcheck="false">' +
        '<div class="ed-coord ' + st.cls + '" data-coord-state>' + esc(st.text) + '</div></div></div>' +
        (rt ? '<div class="li-grid g3">' + fInput('f.nav.altitude', 'refs.' + i + '.altitude', x.altitude) +
          '<div class="ed-field"><label>' + esc(t('f.nav.altref')) + '</label><select data-rref="' + i + '"><option value="AGL"' + (al === 'AGL' ? ' selected' : '') + '>AGL</option><option value="MSL"' + (al === 'MSL' ? ' selected' : '') + '>MSL</option></select></div>' +
          fInput('f.nav.note', 'refs.' + i + '.note', x.note) + '</div>'
        : '<div class="li-grid g2">' + fInput('f.nav.altitude', 'refs.' + i + '.altitude', x.altitude) + fInput('f.nav.note', 'refs.' + i + '.note', x.note) + '</div>') + '</div>';
    }, 'add.ref');
  },

  radio: c => listHtml('radios', c.radios, (r, i) =>
    '<div class="li-grid gs">' + fInput('f.radio.name', 'radios.' + i + '.name', r.name) + '</div>' +
    '<div class="li-sub">' + listHtml('radios.' + i + '.channels', r.channels, (ch, j) => {
      const p = 'radios.' + i + '.channels.' + j;
      return '<div class="li-grid g2">' + fInput('f.radio.channel', p + '.channel', ch.channel) + fInput('f.radio.label', p + '.label', ch.label) + '</div>' +
        '<div class="li-grid g2">' + fInput('f.radio.frequency', p + '.frequency', ch.frequency) + fInput('f.radio.modulation', p + '.modulation', ch.modulation) + '</div>';
    }, 'add.channel') + '</div>', 'add.radio'),

  fields: c => listHtml('fields', c.fields, (f, i) =>
    '<div class="li-grid g2">' +
    fSelect('f.field.role', 'fields.' + i + '.role', f.role, [['', t('role.none')], ['dep', t('dc.role.dep')], ['arr', t('dc.role.arr')], ['alt', t('dc.role.alt')]]) +
    fInput('f.field.icao', 'fields.' + i + '.icao', f.icao) + '</div>' +
    '<div class="li-grid gs">' + afNameHtml(f, i) + '</div>' +
    '<div class="li-grid g2">' + afRwyHtml(f, i) + fInput('f.field.frequency', 'fields.' + i + '.frequency', f.frequency) + '</div>' + afWarnHtml(f, i), 'add.field'),

  weather: c =>
    fInput('f.metar', 'weather.metar', c.weather.metar) +
    dgMaHtml(c) +
    '<div class="ed-field-row">' + fInput('f.wind', 'weather.wind', c.weather.wind) + fInput('f.visibility', 'weather.visibility', c.weather.visibility) + '</div>' +
    '<div class="ed-field-row">' + fInput('f.qnh', 'weather.qnh', c.weather.qnh) + fInput('f.clouds', 'weather.clouds', c.weather.clouds) + '</div>',

  fuel: c =>
    dgFuelFieldsHtml(c) +
    '<div class="ed-field"><label>' + esc(t('f.loadout')) + '</label></div>' +
    listHtml('loadout', c.loadout, (s, i) => fInputBare('loadout.' + i, s), 'add.line'),

  threats: c =>
    '<div class="ed-field"><label>' + esc(t('f.threats')) + '</label></div>' +
    listHtml('threats', c.threats, (s, i) => fInputBare('threats.' + i, s), 'add.threat') +
    fArea('f.notes', 'notes', c.notes)
};

/* Une carte liée : le groupe, l'équipage = les unités, les radios par type, l'emport du FC */
const LINKED_BUILDERS = {
  radio: radioLinkedHtml,
  fuel: c =>
    dgFuelFieldsHtml(c) +
    '<label class="ed-chk"><input type="checkbox" data-lofc="1"' + (c.loadoutFc ? ' checked' : '') + '><span>' + esc(t('lo.fc')) + '</span></label>' +
    (c.loadoutFc ? dgLoadEditorHtml(c) :
      '<div class="ed-field"><label>' + esc(t('f.loadout')) + '</label></div>' + listHtml('loadout', c.loadout, (s, i) => fInputBare('loadout.' + i, s), 'add.line'))
};
/* Une carte libre née d'une carte liée montre, en lecture seule, ce que le groupe lui donnait : les canaux affichés (radios) et les tableaux d'emport (carburant et emport) */
function dgFrozenRadioHtml(c) {
  let h = '';
  dgFrozenModel(c).forEach(m => {
    const posts = m.posts.map(p => {
      const rows = p.rows.filter(r => r.freq !== '' || dgRs(c, dgRsKey(m.type, p.r, r.c)).on);
      if (!rows.length) return '';
      return '<div class="rt-post"><div class="rt-ph">' + esc(p.name) + '</div>' + rows.map(r => {
        const s = dgRs(c, dgRsKey(m.type, p.r, r.c)), extra = [s.label, s.mod].filter(hasText).join(' · ');
        return '<div class="rc-row frz' + (s.on ? ' on' : '') + '"><div class="rc-top">' + (dgPostFree(m.type, p.r) ? '' : '<span class="rc-ch">' + esc(t('rt.ch', { n: r.cock })) + '</span>') + '<span class="frz-v">' + esc(r.freq || '—') + '</span>' +
          (s.on ? '<span class="frz-on">' + esc(t('rt.on') + (extra ? ' · ' + extra : '')) + '</span>' : '') + '</div></div>';
      }).join('') + '</div>';
    }).join('');
    if (posts) h += '<section class="rt-box" data-rtype="' + esc(m.type) + '"><h4 class="rt-h"><span class="rt-t">' + esc(t('rt.title', { type: dgTypeLabel(m.type).toUpperCase() })) + '</span></h4>' + posts + '</section>';
  });
  return h ? '<div class="ui-note">' + esc(t('frz.note')) + '</div>' + h : '';
}
function dgFrozenSection(id, c) {
  if (!dgFrozen(c)) return '';
  if (id === 'radio') return dgFrozenRadioHtml(c);
  return '';
}
/* Une carte libre née d'une carte liée qui portait un emport du FC : la section Carburant et emport garde la case « Emport du Flight Configurator » : cochée, le tableau figé (la liste manuelle est masquée) ; décochée, la saisie à la main, qui s'imprime */
function dgFrozenLoad(c) { return !c.gsId && gsIsObj(c.frz) && ((Array.isArray(c.frz.loads) && c.frz.loads.length) || (Array.isArray(c.frz.fuel) && c.frz.fuel.length) || (Array.isArray(c.frz.raw) && c.frz.raw.length)); }
Object.keys(LINKED_BUILDERS).forEach(id => {
  const base = SECTION_BUILDERS[id];
  SECTION_BUILDERS[id] = c => c.gsId ? LINKED_BUILDERS[id](c) : (id === 'fuel' && dgFrozenLoad(c) ? LINKED_BUILDERS.fuel(c) : dgFrozenSection(id, c) + base(c));
});

/* L'éditeur suit l'ordre de SECTION_IDS (En-tête, Groupe, Mission, …), pour une carte liée comme pour une carte libre ; ce n'est plus l'ordre des blocs de l'aperçu imprimé, que l'impression garde */
/* Le repli : l'état se garde (dg_folds_v1 : { section: true (ouverte) | false (repliée) }) ; le profil neuf replie Méta, Terrains, Carburant et emport, Menaces et notes.
   En mode onglets (< 1 024 px) le repli a son propre état, dg_folds_tabs_v1 (préférence d'écran, hors du fichier de travail comme dg_folds_v1), tout ouvert par défaut : un geste de l'un ne touche pas l'autre ;
   une section seule dans son onglet est toujours ouverte, sans rien écrire ; ouvrir un onglet n'écrit rien. */
const DG_FOLDS = 'dg_folds_v1';
const DG_FOLDS_TABS = 'dg_folds_tabs_v1';
const DG_FOLD_DEF = { header: true, meta: false, mission: true, group: true, nav: true, refs: true, radio: true, fields: false, weather: true, fuel: false, threats: false };
const DG_TABS = window.matchMedia('(max-width: 1023.98px)');
const DG_SOLO = [].concat.apply([], Object.keys(DG_TAB_SECTIONS).map(k => DG_TAB_SECTIONS[k].length === 1 ? DG_TAB_SECTIONS[k] : []));       /* les sections seules dans leur onglet */
function dgFoldKey() { return DG_TABS.matches ? DG_FOLDS_TABS : DG_FOLDS; }
function dgFoldOpen(id) {
  if (!DG_TABS.matches) return uiFoldOpen(DG_FOLDS, id, DG_FOLD_DEF[id] !== false);
  return DG_SOLO.indexOf(id) >= 0 || uiFoldOpen(DG_FOLDS_TABS, id, true);
}

/* La ligne de résumé d'une section repliée : les valeurs saisies, séparées par « · » ; rien si la section est vide */
function dgSectionSum(id, c) {
  const v = x => (typeof x === 'string' ? x.trim() : (typeof x === 'number' ? String(x) : ''));
  const cnt = (l, one, many) => l.length ? t(l.length === 1 ? one : many, { n: l.length }) : '';
  if (id === 'header') return uiJoin([v(c.meta.operation), v(c.meta.mission), v(c.meta.date), v(c.meta.time)]);
  if (id === 'meta') return uiJoin([CLASSIF_KEYS.indexOf(c.meta.classification) >= 0 ? t('classif.' + c.meta.classification) : '', v(c.meta.docRef)]);
  if (id === 'mission') return uiJoin([v(c.flight.task), v(c.mission.objective)]);
  if (id === 'group') return uiJoin([v(c.flight.callsign), partialGroup(c) ? groupText(c) : (c.flight.count ? c.flight.count + ' × ' : '') + v(dgAircraftShown(c))]);
  if (id === 'nav') {
    const info = dgRouteInfo(c, dgRouteSet());
    return uiJoin([c.nav.length ? navPts(c.nav.length) : '', info.state === 'linked' && hasText(info.name) ? info.name.trim() : '']);
  }
  if (id === 'refs') return c.refs.length ? t('nr.ref', { m: c.refs.length }) : '';
  if (id === 'radio') { const n = dgRadioCount(c); return n ? t(n === 1 ? 'sum.chan.1' : 'sum.chan.n', { n: n }) : ''; }
  if (id === 'fields') {
    const f = role => { const x = c.fields.find(y => y && y.role === role); return x ? (v(x.icao) || v(x.name)) : ''; };
    const d = f('dep'), a = f('arr');
    return d && a ? d + ' → ' + a : (d || a);
  }
  if (id === 'weather') return uiJoin([v(c.weather.qnh), v(c.weather.wind)]);
  if (id === 'fuel') {
    const fu = [['f.fuelqty', c.fuel.amount], ['f.weight', c.fuel.weight], ['f.joker', c.fuel.joker], ['f.bingo', c.fuel.bingo]].filter(x => v(x[1])).map(x => t(x[0]) + ' ' + v(x[1])).join(' / ');
    const lo = c.loadout.map(v).filter(Boolean);
    return uiJoin([fu, lo.length ? lo[0] + (lo.length > 1 ? ' +' + (lo.length - 1) : '') : '']);
  }
  if (id === 'threats') return cnt(c.threats.map(v).filter(Boolean), 'sum.threat.1', 'sum.threat.n');
  return '';
}
/* Le titre d'une section de l'éditeur : « 03 Mission » ; sous Salle des cartes, sans le numéro, en casse de phrase ; sous Archives, lettré au rang de l'éditeur, quel que soit l'onglet (« C. Mission ») ; calculé à l'affichage : les dictionnaires ne changent pas */
function dgSecTitle(id, idx) { return uiCartes() ? uiPanelTitle(t('sec.' + id)) : uiArchives() ? uiArTitle(idx, t('sec.' + id)) : pad2(idx + 1) + ' ' + t('sec.' + id); }
/* Archives : les cases des rangées, numérotées d'une section à l'autre dans l'ordre de l'éditeur ; refaites après chaque redessin, même partiel (dgArWatch) */
function dgArBoxes() {
  if (!uiArchives()) return;
  let n = 0;
  document.querySelectorAll('#ed-sections > details.ed-section').forEach(s => { n = uiArBoxes(s, n); });
}
function dgArWatch() { new MutationObserver(dgArBoxes).observe(document.getElementById('ed-sections'), { childList: true, subtree: true }); }
/* Au changement de thème : les titres déjà posés prennent leur forme du nouveau thème, sans redessiner l'éditeur */
function dgTitlesSync() {
  document.querySelectorAll('#ed-sections > details.ed-section').forEach(d => {
    const id = d.dataset.section, sp = d.querySelector(':scope > summary > span:first-child'), i = SECTION_IDS.indexOf(id);
    if (sp && i >= 0) sp.textContent = dgSecTitle(id, i);
  });
}
function sectionHtml(id, idx, c) {
  const title = dgSecTitle(id, idx);
  const sum = dgSectionSum(id, c);
  return '<details class="ed-section" data-section="' + id + '" data-fold="' + dgFoldOpen(id) + '"' + (dgFoldOpen(id) ? ' open' : '') + '>' +
    '<summary class="ui-fold-head" aria-expanded="' + dgFoldOpen(id) + '"><span>' + esc(title) + '</span>' + (sum ? '<span class="ui-sum">' + esc(sum) + '</span>' : '') + '</summary><div class="ed-content">' +
    SECTION_BUILDERS[id](c) + '</div></details>';
}
/* Les sections que « Tout replier » ordonne : toutes au grand écran ; en mode onglets, celles de l'onglet ouvert */
function dgFoldSet() {
  const all = Array.prototype.slice.call(document.querySelectorAll('#ed-sections details.ed-section'));
  if (!DG_TABS.matches) return all;
  const ids = DG_TAB_SECTIONS[document.body.dataset.activeTab] || [];
  return all.filter(d => ids.indexOf(d.dataset.section) >= 0);
}
/* L'icône « Tout replier » à droite de l'en-tête de chaque section (une section seule n'en porte pas) */
function dgFoldIcons() {
  const ds = dgFoldSet(), all = Array.prototype.slice.call(document.querySelectorAll('#ed-sections details.ed-section'));
  uiFoldAllOff(all.filter(d => ds.indexOf(d) < 0).map(d => d.querySelector(':scope > summary')));
  uiFoldAll(ds.map(d => d.querySelector(':scope > summary')), { any: ds.some(d => d.open), label: uiFoldAllLabel, go: dgFoldAll });
}
/* Après un geste de repli : la clé, le résumé de la section, le libellé de « Tout replier » */
function dgFoldSync(d) {
  if (d) {
    const id = d.dataset.section;
    if (d.dataset.fold !== String(d.open)) { uiFoldSave(dgFoldKey(), id, d.open); d.dataset.fold = String(d.open); }       /* un geste, écrit dans l'état du mode en cours (le rendu, lui, pose l'état qu'il lit : rien à écrire) */
    const h = d.querySelector(':scope > summary');
    h.setAttribute('aria-expanded', String(d.open));
    if (!d.open) uiSum(h, dgSectionSum(id, curCard()));
  }
  dgFoldIcons();
}
function dgFoldAll() {
  const ds = dgFoldSet();
  const open = !ds.some(x => x.open), map = {};
  ds.forEach(x => { map[x.dataset.section] = open; });
  uiFoldSaveAll(dgFoldKey(), map);
  ds.forEach(x => { if (x.open !== open) x.open = open; });
  dgFoldSync(null);
}

/* Le champ en cours de saisie, retrouvé dans l'éditeur refait */
function dgFocusSel(el) {
  const d = el.dataset || {}, q = v => String(v).replace(/\\/g, '\\\\').replace(/"/g, '\\"');
  if (d.gs) return '[data-gs="' + q(d.gs) + '"]';
  if (d.rs) return '[data-rs="' + q(d.rs) + '"][data-rk="' + q(d.rk) + '"]';
  if (d.path) return '[data-path="' + q(d.path) + '"]';
  if (d.navset) return '[data-navset="' + q(d.navset) + '"]';
  if (d.ntl !== undefined) return '[data-ntl="' + q(d.ntl) + '"]';
  if (d.gsdef !== undefined) return '[data-gsdef]';
  if (d.mgdef !== undefined) return '[data-mgdef]';
  return '';
}
/* keep : le redessin vient d'un autre module ; le champ qu'on est en train de saisir est gardé tel quel (même nœud : sa valeur, son focus, son curseur et sa saisie
   non validée), le reste est refait. Le « change » que le retrait du champ peut déclencher est ignoré (DG_UI.rendering). */
function renderEditor(keep) {
  dgeBeforeRedraw();       /* une saisie sur la datacard ouverte est validée avant que l'éditeur soit refait */
  dgTypFlush();       /* idem : ce qui remplace l'éditeur n'emporte jamais une saisie non écrite */
  const ed = document.getElementById('editor');
  const top = ed.scrollTop;
  const c = curCard();
  if (DG_UI.other && DG_UI.other.c !== c) DG_UI.other = null;       /* la saisie libre d'un type ne survit pas à un changement de carte */
  if (DG_MA.card !== c) DG_MA.card = null;       /* l'assistant METAR non plus */
  const act = document.activeElement;
  const maKeep = dgMaKeep();       /* le focus et « Plus » de l'assistant METAR (ni data-path ni data-gs : la suite ne les retrouverait pas) */
  const cand = keep && act && ed.contains(act) && (act.tagName === 'TEXTAREA' || (act.tagName === 'INPUT' && /^(text|search|tel|url|number)$/.test(act.type))) ? act : null;
  /* Un champ de fréquence n'est gardé que si une saisie y est en cours (non validée, ou une valeur différente de celle de l'entrée) ; sinon le champ neuf prend sa place, avec la valeur à jour, et reçoit le focus */
  const isFreq = !!(cand && cand.dataset && cand.dataset.gs && cand.dataset.gs.indexOf('f.') === 0);
  const isGs = !!(cand && cand.dataset && cand.dataset.gs);
  const pending = !isGs || !!cand._dgPend || (cand._dgBase !== undefined && !(isFreq ? dgSameFreq(cand.value, cand._dgBase) : cand.value === cand._dgBase));
  let kept = cand && pending ? cand : null;
  let refocus = cand && !pending ? cand : null;
  let sel = cand ? dgFocusSel(cand) : '', movedTo = '', lost = false;
  { const fk = cand && DG_UI.fk && DG_UI.fk.el === cand ? DG_UI.fk : null;
    if (fk) {
      const ni = c[fk.list].findIndex(l => l.pid === fk.pid);
      if (ni < 0) { lost = true; kept = null; refocus = null; sel = ''; }
      else { const np = fk.list + '.' + ni + '.' + fk.field; if (np !== cand.dataset.path) { movedTo = np; sel = '[data-path="' + np + '"]'; } }
    } }
  const caret = cand ? [cand.selectionStart, cand.selectionEnd, cand.selectionDirection] : null;
  DG_UI.rendering = true;
  try {
    document.getElementById('ed-sections').innerHTML = SECTION_IDS.map((id, i) => sectionHtml(id, i, c)).join('');
    dgArBoxes();
    uiTabsSolo(Array.prototype.slice.call(document.querySelectorAll('#ed-sections details.ed-section')), Array.prototype.slice.call(document.querySelectorAll('#ed-sections details.ed-section')).filter(d => DG_SOLO.indexOf(d.dataset.section) >= 0));       /* les sections seules dans leur onglet : le bloc commun les marque, comme au BG */
    dgTabsWire();
    dgFoldIcons();
    dgMaHqSync();
    dgMaDraw();
    dgMaKept(maKeep);
    const nw = kept && sel ? ed.querySelector(sel) : null;
    if (nw && nw !== kept && nw.tagName === kept.tagName) {
      nw.replaceWith(kept);
      if (movedTo) kept.dataset.path = movedTo;       /* la saisie en cours suit son point : sa sortie écrit sur ce pid */
      if (kept._dgLost) { kept._dgLost = false; kept._dgCommit = true; }
      kept.focus({ preventScroll: true });
      try { kept.setSelectionRange(caret[0], caret[1], caret[2] || 'none'); } catch (err) { /* un champ sans curseur */ }
    } else if (refocus && sel) {
      const fresh = ed.querySelector(sel);
      if (fresh) {
        fresh._dgBase = fresh.value;
        fresh.focus({ preventScroll: true });
        try { fresh.setSelectionRange(caret[0], caret[1], caret[2] || 'none'); } catch (err) { /* un champ sans curseur */ }
      }
    }
  } finally { DG_UI.rendering = false; }
  ed.scrollTop = top;
  if (lost) { DG_UI.fk = null; showToast(t('toast.typeLost'), { type: 'err' }); }       /* le point a disparu : la saisie est abandonnée, et on le dit */
  mlRefresh();       /* la ligne de la mission d'HQ : théâtre, cap magnétique, mode, année, Forcer, langue */
}

function packTitle() {
  return t('pack.list', { n: doc.cards.length });
}
function updatePackTitle() { renderPack(); }

/* La ligne de sélection : « NOM ▾ » (avec la pastille de la carte), « + » (nouvelle datacard), « … » (les autres gestes), puis « résumé — n / N » ;
   la liste qui s'ouvre groupe les cartes liées, puis les cartes libres */
function renderPack() {
  const impF = uiImpFocus();
  const ae = document.activeElement, keepId = ae && ae.closest && ae.closest('#pack-bar') ? ae.id : '';      /* le focus reste sur le bouton qui a ouvert le menu */
  mnClose(false);
  const c = curCard(), n = doc.cards.length, tag = dgCardTag(c), label = dgCardLabels()[curIdx];
  document.getElementById('pack-bar').innerHTML =
    '<div class="pk-pick">' +
    '<button type="button" class="pk-trig" id="pk-pick" aria-haspopup="listbox" aria-expanded="false" aria-label="' + esc(label + ', ' + t(tag[1]) + ' — ' + packTitle()) + '"><span class="pk-name">' + esc(label) + '</span>' +
    '<span class="cr-tag ' + tag[0] + '">' + esc(t(tag[1])) + '</span></button>' +
    '<button type="button" class="pk-sq" id="pk-new" data-pack="newlinked" title="' + esc(t('pack.newlinked')) + '" aria-label="' + esc(t('pack.newlinked')) + '">+</button>' +
    '<button type="button" class="pk-sq" id="pk-more" aria-haspopup="menu" aria-expanded="false" title="' + esc(t('pack.more')) + '" aria-label="' + esc(t('pack.more')) + '">…</button>' +
    '</div>' +
    '<p class="ui-note pk-sum" id="pk-sum">' + esc(cardSummary(c) + ' — ' + (curIdx + 1) + ' / ' + n) + '</p>' +
    '<details class="ui-impbox" id="pk-imp"' + (uiImpState('pk-imp', isBlankDoc(doc)) ? ' open' : '') + '><summary class="ui-fold-head"><span>' + esc(t('fx.title')) + '</span></summary>' +
    '<button type="button" class="tb-btn ui-impbtn" id="pk-imp-window" data-pack="imp-window"><span class="ui-imp-t">' + esc(t('fx.window')) + '</span><span class="ui-imp-h">' + esc(t('fx.window.n')) + '</span></button>' +
    '<button type="button" class="tb-btn ui-impbtn" id="pk-imp-file" data-pack="imp-file"><span class="ui-imp-t">' + esc(t('fx.card')) + '</span><span class="ui-imp-h">' + esc(t('fx.card.n')) + '</span></button></details>';
  if (keepId) { const f = document.getElementById(keepId); if (f) f.focus({ preventScroll: true }); }
  uiImpRefocus(impF);
}

function updateModeSeg() { dgDispSync(); }

function renderAll(keep) {
  dgTypFlush();       /* la saisie en attente s'écrit avant tout redessin */
  renderPack();
  renderEditor(keep);
  renderPreview();
  updateModeSeg();
  DGG.shown = DGG.stable;
}

/* Toute modification : enregistrement puis aperçu */
function touch() {
  persistState();
  renderPreview();
  dgDissSync(curCard());
  afRwySync();
}
/* Le choix « Cap / distance + DISS » de l'éditeur suit le type de la carte (une ligne d'équipage change) : son option se grise ou se dégrise sur place, sans refaire l'éditeur ; le théâtre refait l'éditeur lui-même */
function dgDissSync(c) {
  const sel = document.querySelector('#editor select[data-path="navDisplay.mode"]');
  const o = sel && c ? Array.prototype.find.call(sel.options, x => x.value === 'diss') : null;
  if (!o) return;
  const di = dgDiss(c), lab = t('nav.mode.diss') + (di.ok ? '' : ' — ' + t('nav.mode.diss.' + di.why));
  if (o.disabled === !di.ok && o.textContent === lab) return;
  o.disabled = !di.ok;
  o.textContent = lab;
  const m = TBM.map.get(sel);
  if (m) tbmSync(m);
}

function syncMetar(c) {
  const d = decodeMetar(c.weather.metar);
  if (!d.any) return;
  c.weather.wind = d.wind; c.weather.visibility = d.visibility; c.weather.qnh = d.qnh; c.weather.clouds = d.clouds;
  [['wind', d.wind], ['visibility', d.visibility], ['qnh', d.qnh], ['clouds', d.clouds]].forEach(p => {
    const el = document.querySelector('#editor [data-path="weather.' + p[0] + '"]');
    if (el) el.value = p[1];
  });
}

/* Les champs Appareil et Nombre du groupe suivent les lignes d'équipage, sans refaire l'éditeur (le curseur reste en place) */
function syncGroupEditor(c, cleared) {
  const ded = !!deduceGroup(c), lock = ded || !!partialGroup(c);       /* partiel : les champs restent en lecture seule, l'aperçu imprimé dit déjà « n × ? » */
  [['aircraft', dgAircraftShown(c)], ['count', c.flight.count == null ? '' : String(c.flight.count)]].forEach(p => {
    const el = document.querySelector('#editor [data-path="flight.' + p[0] + '"]');
    if (!el) return;
    if ((ded || cleared || (p[0] === 'aircraft' && el !== document.activeElement)) && el.value !== p[1]) el.value = p[1];       /* aussi quand les types sont remis à « à choisir » : le champ dit ce que dit l'imprimé */
    el.readOnly = lock;
    if (lock) el.title = t('f.group.deduced'); else el.removeAttribute('title');
  });
}

/* La marque « hors jeu de base » d'une unité : posée ou levée au fil de la saisie, sans refaire l'éditeur */
function dgFlagSync(i, v) {
  const f = document.querySelector('#editor [data-dg-flag="' + i + '"]');
  if (f) f.hidden = !dgTypeOff(v);
}
/* Le focus revient au bouton de la liste (ou au champ) du type de l'unité i, après un redessin */
function dgTypeFocus(i, tries) {
  const n = document.querySelector('#editor [data-path="crew.' + i + '.type"]');
  if (!n) return;
  if (n.tagName !== 'SELECT') { n.focus({ preventScroll: true }); return; }
  const b = n.previousElementSibling;
  if (b && b.classList && b.classList.contains('tbm-trigger')) { b.focus({ preventScroll: true }); return; }
  /* le bouton de la liste est posé après le redessin (tbmScan) : on l'attend, sans cibler l'étiquette qui le précède */
  const k = tries || 0, a = document.activeElement;
  if (k >= 40 || (a && a !== document.body && a.closest && a.closest('#editor') && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName))) return;
  setTimeout(() => dgTypeFocus(i, k + 1), 25);
}
/* Le choix dans la liste du type : « Autre type (mod)… » ouvre la saisie libre ; un type du jeu s'écrit sur l'unité */
function dgTypePick(c, el) {
  const i = parseInt(el.dataset.dgType, 10);
  if (el.value === '__other__') {
    DG_UI.other = { c: c, i: i };
    renderEditor();
    const f = document.querySelector('#editor [data-dg-other="' + i + '"]');
    if (f) f.focus();
    return;
  }
  const stale = !!el.querySelector('option[data-dg-mod]') && !el.options[el.selectedIndex].hasAttribute('data-dg-mod');       /* la valeur hors jeu de base qu'on quitte ne reste pas dans la liste */
  const was = groupWas(c);
  setPath(c, 'crew.' + i + '.type', el.value);
  syncGroup(c); syncGroupEditor(c, groupDrop(c, was));
  dgFlagSync(i, el.value);
  touch();
  if (stale) { renderEditor(); dgTypeFocus(i); }
}
/* Quitter la saisie libre sans Entrée (clic ailleurs, autre champ, autre carte, autre onglet) : un texte saisi vaut Entrée, un champ vide vaut Échap ;
   la liste reprend la place du champ sur place (le reste de l'éditeur ne bouge pas : le clic en cours aboutit) et le focus reste où l'utilisateur l'a mis */
function dgOtherLeave(el) {
  const o = DG_UI.other;
  if (!o || DG_UI.rendering) return;
  DG_UI.other = null;
  const c = curCard(), fld = el && el.closest ? el.closest('.ed-field') : null;
  if (!fld || o.c !== c || !c.crew[o.i]) return;
  const tmp = document.createElement('div');
  tmp.innerHTML = dgFreeTypeField(c, o.i, c.crew[o.i]);
  fld.replaceWith(tmp.firstChild);
}
/* La fin de la saisie libre du type (Entrée ou Échap) : la valeur déjà écrite est gardée telle quelle, la liste revient avec le focus */
function dgOtherDone() {
  if (!DG_UI.other) return;
  const i = DG_UI.other.i;
  DG_UI.other = null;
  renderEditor();
  dgTypeFocus(i);
}
function onEditorKeyDown(e) {
  const el = e.target;
  if (el && el._dgEd === true && e.key === 'Enter' && el.tagName === 'INPUT') { e.preventDefault(); onEditorInput({ target: el, type: 'commit' }); return; }
  if (el && el.dataset && el.dataset.ntl !== undefined && e.key === 'Escape') {       /* Échap rend au libellé horaire sa valeur, sans écrire (comme au Route Planner) */
    e.preventDefault(); e.stopPropagation();
    const c = curCard(), x = c.nav[parseInt(el.dataset.ntl, 10)], rt = dgRTcalc(c), k = x ? dgPtOf(rt, x) : -1;
    el.value = k >= 0 && rtmTlValid(rt.pts[k].tl) ? rt.pts[k].tl.trim() : '';
    return;
  }
  if (!el || !el.dataset || el.dataset.dgOther === undefined || (e.key !== 'Enter' && e.key !== 'Escape')) return;
  e.preventDefault();
  dgOtherDone();
}

function onEditorInput(e) {
  if (DG_UI.rendering) { if (e.type === 'change' && e.target) e.target._dgLost = true; return; }        /* un redessin peut faire partir un « change » sur le champ qu'il retire : il n'ouvre ni confirmation ni écriture ; la saisie sera validée à la sortie du champ */
  const el = e.target;
  if (e.type === 'change' && el) el._dgCommit = false;
  if (el && el.dataset && el.dataset.rs) {        /* un canal affiché : la case, le nom, la modulation (propres à la carte) */
    const c = curCard(), key = el.dataset.rs, k = el.dataset.rk, linked = !!(c.gsId && dgFlightOf(c));
    if (linked && k !== 'on' && e.type !== 'change') { dgTypNote(c, key, k, el.value); renderPreview(); return; }       /* une carte liée : le nom et la modulation s'écrivent dans la fiche au « change », pas à chaque frappe ; l'aperçu suit la frappe */
    if (k !== 'on' && e.type === 'change') { if (!linked) return; clearTimeout(DG_TYPP.timer); DG_TYPP.c = null; DG_TYP.delete(c); }
    const put = o => {
      const cur = gsIsObj(o[key]) ? o[key] : { on: false, label: '', mod: '' };
      if (k === 'on') cur.on = el.checked; else cur[k] = el.value;
      o[key] = cur;
    };
    if (c.gsId && dgFlightOf(c)) dgPut(c.gsId, nf => { const o = gsIsObj(nf.radioPrint) ? nf.radioPrint : gsPrintNorm(c.radioSel); put(o); nf.radioPrint = o; });       /* une carte liée écrit dans le groupe (le seul groupe touché) ; la copie de la carte suit */
    else { if (!gsIsObj(c.radioSel)) c.radioSel = {}; put(c.radioSel); }
    if (k === 'on') { const row = el.closest('.rc-row'); if (row) row.classList.toggle('on', el.checked); }
    touch();
    return;
  }
  if (el && el.dataset && el.dataset.afr !== undefined) { onAfRwy(el); return; }        /* la liste des sens d'une rangée de la boîte Terrains */
  if (el && el.dataset && el.dataset.af !== undefined) { onAfName(el); return; }        /* la liste des aérodromes d'une rangée de la boîte Terrains */
  if (el && el.dataset && el.dataset.lofc) { curCard().loadoutFc = el.checked; renderEditor(); touch(); return; }
  if (el && el.dataset && el.dataset.gs) { onGsField(el, e); return; }        /* champ partagé avec la fiche : écrit dans le groupe */
  if (el && el.dataset && el.dataset.navset !== undefined) { onNavSet(el, e); return; }        /* un réglage de cap de la mission : écrit dans mp_nav_v1 */
  if (el && el.dataset && el.dataset.nrLink !== undefined) { if (e.type === 'change' && el.value) dgLinkSelect(curCard(), el.value); return; }        /* « Lier à une autre route » */
  if (el && el.dataset && el.dataset.nref !== undefined) { if (e.type === 'change') dgNavField(curCard(), parseInt(el.dataset.nref, 10), 'altRef', el); return; }        /* AGL ou MSL d'un point de route */
  if (el && el.dataset && el.dataset.rref !== undefined) { if (e.type === 'change') dgRefField(curCard(), parseInt(el.dataset.rref, 10), 'altRef', el); return; }        /* AGL ou MSL d'une référence */
  if (el && el.dataset && el.dataset.rshow !== undefined) { dgRefShow(curCard(), el.dataset.rshow, el.checked); return; }        /* la case « Sur cette datacard » */
  if (el && el.dataset && el.dataset.ntl !== undefined) { if (e.type === 'change') dgPtLabel(curCard(), parseInt(el.dataset.ntl, 10), el); return; }        /* le libellé horaire d'un point de la route */
  if (el && el.dataset && el.dataset.gsdef !== undefined) { dgGsDef(el, e.type !== 'input'); return; }        /* la vitesse par défaut */
  if (el && el.dataset && el.dataset.mgdef !== undefined) { dgMgDef(el, e.type !== 'input'); return; }        /* la marge des vitesses */
  const path = el && el.dataset ? el.dataset.path : '';
  if (!path) return;
  { const sp = /^nav\.(\d+)\.gs$/.exec(path); if (sp) { dgNavSpeed(curCard(), parseInt(sp[1], 10), el, e.type !== 'input'); return; } }       /* la vitesse d'un point : dans la route, jamais dans la ligne */
  { /* le champ Heure d'un point de la route liée : elle va au point (au « change »), avec ou sans heures dans la route, jamais dans la valeur de la ligne */
    const tm = /^nav\.(\d+)\.tos$/.exec(path), cc = tm ? curCard() : null, ln = cc ? cc.nav[parseInt(tm[1], 10)] : null, rtx = ln ? dgRTcalc(cc) : null, kx = dgPtOf(rtx, ln || {});
    if (tm && kx >= 0) {
      if (e.type === 'input') { el._dgEd = true; return; }       /* un drapeau posé à la frappe : retaper l'heure affichée écrit quand même */
      if ((e.type === 'change' || e.type === 'commit') && el.tagName === 'INPUT') { const ed = el._dgEd === true; el._dgEd = false; dgPointTime(cc, ln.pid, el, dgTosShown(rtx, kx, ln), ed); }
      return;
    }
  }
  const rf = /^(nav|refs)\.(\d+)\.(name|coord|altitude|course|distance)$/.exec(path);
  if (rf && e.type === 'change' && el.tagName === 'INPUT') {        /* un champ de la route : écrit à la sortie du champ, pas à chaque frappe */
    if (rf[1] === 'nav') dgNavField(curCard(), parseInt(rf[2], 10), rf[3], el, e.isTrusted);
    else if (rf[3] !== 'course' && rf[3] !== 'distance') dgRefField(curCard(), parseInt(rf[2], 10), rf[3], el);
    return;
  }
  if (e.type === 'change' && el.tagName !== 'SELECT') return;
  const c = curCard();
  if (el.tagName === 'SELECT' && el.dataset.dgType !== undefined) { dgTypePick(c, el); return; }        /* le type d'une unité de carte libre : la liste des types du jeu */
  const was = /^crew\./.test(path) ? groupWas(c) : false;
  if (path === 'flight.count') setPath(c, path, normCount(el.value));
  else setPath(c, path, el.value);
  if (path === 'weather.metar') syncMetar(c);
  if (path === 'flight.callsign') updatePackTitle();
  if (path === 'meta.date') dgYearSync(c);
  if (path === 'meta.date') { const b = dgDateBad(el.value); el.classList.toggle('bad', b); if (b) el.setAttribute('aria-invalid', 'true'); else el.removeAttribute('aria-invalid'); }
  if (/^crew\./.test(path) && !c.gsId) { syncGroup(c); syncGroupEditor(c, groupDrop(c, was)); }
  if (el.dataset.dgOther !== undefined) dgFlagSync(el.dataset.dgOther, el.value);
  if (/^nav(Display)?\./.test(path)) syncNavEditor();
  if (/^refs\./.test(path)) syncRefsEditor();
  if (/^times\.\d+\.(value|label)$/.test(path)) dgSuSync(c);       /* la Mise en route rouge ou non, dès la frappe */
  touch();
}

/* Un réglage de cap de la mission : la liste Cap ou Déclinaison (change), la déclinaison ou l'année saisies (input) */
function onNavSet(el, e) {
  const k = el.dataset.navset;
  if (el.tagName === 'SELECT' && e.type !== 'change') return;
  if (el.tagName !== 'SELECT' && e.type === 'change') return;
  let v = el.value;
  if (k === 'year') { v = v.replace(/\D/g, '').slice(0, 4); if (el.value !== v) el.value = v; }
  const n = Object.assign({}, dgN); n[k] = v;
  dgNavSet(n);
}

/* La sortie d'un champ de fréquence dont la saisie n'a pas été validée par un « change » (le champ a été gardé à travers un redessin) l'écrit maintenant */
function onEditorFocusIn(e) {
  const el = e.target;
  if (DG_UI.rendering) return;
  DG_UI.fk = null;       /* le champ d'une ligne de route se repère par (pid, champ), pas par l'index : la route peut changer pendant la saisie */
  if (el && el.dataset && el.dataset.mgdef !== undefined) el.dataset.before = String(dgMgNow());       /* la marge à l'entrée : celle qu'une saisie hors bornes rend */
  { const m = el && el.dataset && el.dataset.path ? /^(nav|refs)\.(\d+)\.(\w+)$/.exec(el.dataset.path) : null, l = m ? curCard()[m[1]][+m[2]] : null;
    if (l && l.pid) DG_UI.fk = { el: el, list: m[1], pid: l.pid, field: m[3] }; }       /* le focus rendu par un redessin ne change pas la référence */
  if (el && el.dataset && el.dataset.gs && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA')) el._dgBase = el.value;       /* la valeur du champ à l'entrée : la référence de « rien n'a changé » */
}
function onEditorFocusOut(e) {
  const el = e.target;
  if (el && el.dataset && el.dataset.rs !== undefined && !DG_UI.rendering) dgTypFlush();       /* la sortie du champ d'un canal écrit sa saisie */
  if (el && el.dataset && el.dataset.dgOther !== undefined) { dgOtherLeave(el); return; }
  if (el && el._dgEd === true && !DG_UI.rendering) { onEditorInput({ target: el, type: 'commit' }); return; }       /* l'heure d'une ligne liée retapée à l'identique : pas de « change » du navigateur, la sortie du champ l'écrit */
  if (el && el._dgCommit && !DG_UI.rendering) { el._dgCommit = false; onEditorInput({ target: el, type: 'change' }); return; }       /* la saisie gardée à travers un redessin : le « change » du navigateur est parti avec l'ancien champ, on la valide ici */
  if (DG_UI.rendering || !el || !el._dgPend || !el.dataset || !el.dataset.gs) return;
  el._dgPend = false;
  const c = curCard();
  if (c.gsId && dgFlightOf(c) && el.dataset.gs.indexOf('f.') === 0) dgSetFreq(c, el.dataset.gs.slice(2), el);
}
function onEditorClick(e) {
  const ma = e.target.closest('[data-ma]');
  if (ma) { if (!ma.disabled) { if (ma.dataset.ma === 'hq') dgMaTake(); else dgMaToggle(ma); } return; }
  const tl = e.target.closest('[data-tnl]');
  if (tl) {
    if (tl.disabled) return;
    const act = document.activeElement, tos = '[data-path="nav.' + tl.dataset.tnl + '.tos"]';
    if (act && act !== tl && act._dgEd === true && act.matches && act.matches(tos)) onEditorInput({ target: act, type: 'commit' });       /* l'heure tapée s'écrit d'abord (le chemin du « change »), puis le cadenas bascule ; le cadenas n'a pas pris le focus (peLockGuard) */
    dgLockClick(tl);
    const f = document.activeElement && document.activeElement.matches && document.activeElement.matches(tos) ? document.activeElement : null, c = curCard(), x = c.nav[parseInt(tl.dataset.tnl, 10)], rtx = x ? dgRTcalc(c) : null, kx = dgPtOf(rtx, x || {});
    if (f && kx >= 0) f.value = dgTosShown(rtx, kx, x);       /* le champ gardé à travers le redessin montre l'heure écrite (à la seconde) */
    return;
  }
  const gl = e.target.closest('.gs-lock');
  if (gl) { if (!gl.disabled) dgGsLockClick(curCard(), parseInt(gl.closest('.li').dataset.i, 10)); return; }
  const ap = e.target.closest('[data-apply]');
  if (ap) { if (!ap.disabled) dgApplyAmb(curCard(), parseInt(ap.dataset.apply, 10)); return; }
  const ga = e.target.closest('[data-gs-act]');
  if (ga) {
    if (!ga.disabled) { const c = curCard(); if (ga.dataset.gsAct === 'add-unit') dgAddUnit(c); else if (ga.dataset.gsAct === 'rm-unit') dgRemoveUnit(c, parseInt(ga.dataset.i, 10)); }
    return;
  }
  const fr = e.target.closest('[data-rsfree]');
  if (fr) { DG_UI.free[fr.dataset.rsfree] = !DG_UI.free[fr.dataset.rsfree]; renderEditor(); return; }
  const ns = e.target.closest('[data-navseg]');
  if (ns) {
    const k = ns.dataset.navseg, v = ns.dataset.v;
    dgNavSet(Object.assign({}, dgN, { [k]: v }));
    const nb = document.querySelector('#editor [data-navseg="' + k + '"][data-v="' + v + '"]');
    if (nb) nb.focus();
    return;
  }
  const nf = e.target.closest('[data-navforce]');
  if (nf) { dgNavSet(Object.assign({}, dgN, { force: !dgN.force })); return; }
  const btn = e.target.closest('[data-act]');
  if (!btn || btn.disabled) return;
  const act = btn.dataset.act, path = btn.dataset.list, i = parseInt(btn.dataset.i, 10);
  const c = curCard();
  if (path === 'times' && dgTimesAct(c, act, i)) return;        /* les horaires autres : ↑ ↓ × entre eux seuls */
  if (path === 'nav' && dgNavAct(c, act, i)) return;        /* la nav est la route : ajouter, supprimer s'écrivent dans la route */
  if (path === 'refs' && dgRefAct(c, act, i)) return;       /* les références sont celles du Route Planner */
  const arr = getPath(c, path);
  const spec = listSpec(path);
  if (!Array.isArray(arr) || !spec) return;
  let focusIdx = -1;
  const was = path === 'crew' ? groupWas(c) : false;
  if (path === 'crew') DG_UI.other = null;
  if (act === 'add') {
    if (arr.length >= spec.max) return;
    const nu = spec.make();
    if (path === 'crew' && arr.length && hasText(arr[arr.length - 1].type)) nu.type = arr[arr.length - 1].type;       /* une unité ajoutée prend le type de celle du dessus ; la première, aucun */
    arr.push(nu);
    focusIdx = arr.length - 1;
  } else if (act === 'remove') {
    arr.splice(i, 1);
  } else if (act === 'up' && i > 0) {
    const tmp = arr[i - 1]; arr[i - 1] = arr[i]; arr[i] = tmp;
  } else if (act === 'down' && i < arr.length - 1) {
    const tmp = arr[i + 1]; arr[i + 1] = arr[i]; arr[i] = tmp;
  } else return;
  if (path === 'crew') { syncGroup(c); groupDrop(c, was); }
  renderEditor();
  touch();
  if (focusIdx >= 0) {
    const f = document.querySelector('#editor .li[data-list="' + path + '"][data-i="' + focusIdx + '"] input, #editor .li[data-list="' + path + '"][data-i="' + focusIdx + '"] textarea');
    if (f) f.focus();
  }
}

/* ----- Liste des cartes ----- */
function onPackClick(e) {
  const pick = e.target.closest('#pk-pick'), more = e.target.closest('#pk-more');
  if (pick) { mnToggle(pick, () => dgCardListOpen(pick)); return; }
  if (more) { mnToggle(more, () => dgCardMoreOpen(more)); return; }
  const btn = e.target.closest('[data-pack]');
  if (!btn || btn.disabled) return;
  packAct(btn.dataset.pack, btn);
}
/* Un geste de la liste des cartes : « + » (newlinked) et les lignes du menu « … » (newfree, attach, impgroups, dup, del) */
function packAct(act, btn) {
  if (act === 'newlinked') { grpAskNew(); return; }
  if (act === 'attach') { grpAskAttach(); return; }
  if (act === 'impgroups') { impOpen({ opener: btn }); return; }
  if (act === 'imp-window') { openImportModal(null); return; }
  if (act === 'imp-file') { const f = document.getElementById('file-load'); f.value = ''; f.click(); return; }
  if (act === 'allroutes') { runAllRoutesImport(biReadRouteSet(), false); return; }
  if (act === 'newfree') { doc.cards.push(newCard()); curIdx = doc.cards.length - 1; }
  else if (act === 'dup') { doc.cards.splice(curIdx + 1, 0, clone(curCard())); curIdx++; }
  else if (act === 'del') {
    if (curCard().gsId) { grpAskDelete(); return; }
    const card = curCard();
    askConfirm({ title: t('confirm.delete.title'), text: t('confirm.delete.text'), verb: t('ui.verb.delete'), danger: true }).then(ok => {
      const k = ok ? doc.cards.indexOf(card) : -1;
      if (k < 0) return;
      doc.cards.splice(k, 1);
      if (!doc.cards.length) doc.cards = [newCard()];
      if (curIdx >= doc.cards.length) curIdx = doc.cards.length - 1;
      persistState();
      renderAll();
    });
    return;
  } else return;
  persistState();
  renderAll();
}

/* ----- Onglets (tablette) ----- */
/* les onglets et leurs sections (WAI-ARIA « Tabs ») : DG_TAB_SECTIONS dit ce que montre chaque onglet ; les sections sont refaites à chaque rendu de l'éditeur, l'aperçu est le sien */
function dgTabsWire() {
  const m = {};
  Object.keys(DG_TAB_SECTIONS).forEach(k => { m[k] = DG_TAB_SECTIONS[k].map(id => document.querySelector('#ed-sections > details.ed-section[data-section="' + id + '"]')); });
  m.preview = [document.getElementById('preview-wrap')];
  uiTabsWire(m);
}
function setActiveTab(id) {
  if (TAB_IDS.indexOf(id) === -1) id = TAB_IDS[0];
  document.body.dataset.activeTab = id;
  uiTabsMark(id);
  if (id === 'preview') applyPreviewScale();
  dgFoldIcons();       /* « Tout replier » suit les sections de l'onglet */
  const ed = document.getElementById('editor');
  if (ed) ed.scrollTop = 0;
}

/* ----- Barre du haut défilante (sous 1 024 px) ----- */
function revealInScroller(bar, el) {
  if (!bar || !el || bar.scrollWidth <= bar.clientWidth) return;
  const b = bar.getBoundingClientRect();
  const r = el.getBoundingClientRect();
  if (r.left < b.left) bar.scrollLeft += r.left - b.left - 8;
  else if (r.right > b.right) bar.scrollLeft += r.right - b.right + 8;
}

function initScrollBar(bar) {
  if (!bar) return;
  const mq = window.matchMedia('(max-width: 1023.98px)');
  const update = () => {
    const max = bar.scrollWidth - bar.clientWidth;
    bar.classList.toggle('fade-l', mq.matches && bar.scrollLeft > 1);
    bar.classList.toggle('fade-r', mq.matches && bar.scrollLeft < max - 1);
  };
  const child = t => { while (t && t.parentNode !== bar) t = t.parentNode; return t; };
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
  /* Le shell ajoute son bouton de retour et son tampon après le chargement ; les étapes tb-st1…6 passent par des classes : le fondu suit aussi les attributs */
  new MutationObserver(update).observe(bar, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['hidden', 'class', 'style', 'disabled'] });
  update();
}

/* ----- Thème de la chrome : n'écrit la clé partagée que sur un choix explicite ----- */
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
  const sel = document.getElementById('theme-select');
  if (sel) sel.value = id;
  if (persist) { try { localStorage.setItem(KEY_THEME, id); } catch (e) { /* ignore */ } }
}

function setLang(lang) {
  if (lang !== 'fr' && lang !== 'en') return;
  if (lang === CURRENT_LANG) return;
  CURRENT_LANG = lang;
  try { localStorage.setItem(KEY_LANG, lang); } catch (e) { /* ignore */ }
  document.documentElement.lang = lang;
  layoutCache.clear();
  applyI18nStatic();
  dgFillTheatre();
  dgUnitsSync();
  updateFlagButton();
  dgFullSync();
  renderAll();
  if (!document.getElementById('import-modal').hidden) biRefresh(true);
  if (impIsOpen()) impRender();       /* la fenêtre d'import commune ouverte se traduit, comme au Flight Configurator et au Route Planner */
  grpRetranslate();
}

function setMode(m) {
  if (m !== 'day' && m !== 'night') return;
  if (m === dgThemeMode()) delete doc.mode; else doc.mode = m;       /* le choix s'écrit seulement quand il diffère du défaut du thème : sinon le document n'a pas de mode */
  persistState();
  updateModeSeg();
  renderPreview();
}

/* ============= TÉLÉCHARGEMENT ============= */
function stamp() {
  const d = new Date();
  return d.getFullYear() + pad2(d.getMonth() + 1) + pad2(d.getDate()) + '-' + pad2(d.getHours()) + pad2(d.getMinutes()) + pad2(d.getSeconds());
}
function slug(s) {
  const k = str(s).trim().toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '');
  return k;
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
  if (toastMsg) showToast(toastMsg, { type: 'ok' });
}

/* Le nom d'un fichier choisi : sans « .json », accents ôtés, tout ce qui n'est pas lettre, chiffre, _ + - devient « _ » ; vide si rien ne reste */
function cleanFname(v) {
  return str(v).trim().replace(/\.json$/i, '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^A-Za-z0-9_+-]+/g, '_').replace(/_{2,}/g, '_').replace(/^_+|_+$/g, '').slice(0, 100);
}

/* Un nom par défaut : la partie variable est nettoyée et coupée à 40 caractères, puis l'horodatage s'ajoute en fin de nom (jamais coupé) */
function fnPart(v, fallback) { return cleanFname(v).slice(0, 40) || fallback; }
function fnDefault(base, stamp) {
  const b = cleanFname(base).slice(0, 84).replace(/_+$/, '');
  return (b ? b + '_' : '') + stamp;
}


/* Le fichier de travail de la suite : le shell l'écrit (Sauvegarder), l'ouvre (Ouvrir un travail…) et le restaure ; le module ne fait que le lui demander */
function workSave() { try { parent.MP_WORK_SAVE(); } catch (e) { console.warn('[DG] sauvegarde du travail indisponible', e); } }
function workOpen() { try { parent.MP_WORK_OPEN(); } catch (e) { console.warn('[DG] ouverture du travail indisponible', e); } }
/* Le shell écrit le travail de toute la suite : il demande d'abord à chaque module d'écrire ce qu'il garde en attente (ici, la saisie d'un canal d'une carte liée) */
window.MP_FLUSH = function () { dgeCommit(); dgTypFlush(); };       /* une saisie sur la datacard ouverte est validée d'abord */

/* « Importer des datacards… » : les cartes des groupes de la fiche sont gardées, comme à « Exemple » ; une carte du fichier qui porte un groupe de la fiche (son gsId) remplace la carte de ce
   groupe (ses champs propres viennent du fichier, ses champs de groupe de la fiche) ; les autres cartes du fichier (libres, ou liées à un groupe que la fiche n'a pas) entrent comme cartes libres,
   et remplacent les cartes libres d'avant. Le mode est celui du fichier. */
function openDatacards(next) {
  const u0 = next.cards.length && !next.cards[0]._noUnits ? next.cards[0].units : null;       /* les unités de la première carte du fichier */
  const g = gsRead(), ids = new Set(g ? g.flights.map(f => f.fcId) : []);
  const mine = new Map(next.cards.filter(c => c.gsId && ids.has(c.gsId)).map(c => [c.gsId, c]));
  const kept = doc.cards.filter(x => x.gsId).map(x => mine.get(x.gsId) || x);
  mine.forEach((c, id) => { if (!doc.cards.some(x => x.gsId === id)) kept.push(c); });       /* un groupe qui n'avait pas de carte reçoit celle du fichier */
  const fresh = next.cards.filter(c => !(c.gsId && ids.has(c.gsId))).map(c => {
    if (c.gsId) { delete c.gsId; delete c.gsSide; }
    return c;
  });
  next.cards = kept.concat(fresh);
  if (!next.cards.length) next.cards = [newCard()];
  if (u0) dgUnitsAdopt(u0);
  if (next.cards.length) dgNavAdopt(next.cards[0]);       /* un document ouvert : les réglages de cap de sa première carte deviennent la clé */
  setDoc(next);
  curIdx = Math.min(kept.length, next.cards.length - 1);
  renderAll();
}

/* ============= IMPORT JSON ============= */
/* « Importer des datacards… » (boîte Datacards) : une sauvegarde du travail donne ses datacards à cocher, qui s'ajoutent (dgPickCards) ; un ancien fichier de datacards remplace le document (avec confirmation s'il n'est pas vide) ; un briefing, une route ou un jeu de routes ouvrent la fenêtre d'import
   (briefing ou route) sur la bonne source ; un paquet de vol ouvre la fenêtre d'import commune (import_block.py), qui écrit dans la fiche des groupes ;
   le reste est refusé avec sa raison, sans rien ouvrir. */
function loadJsonFile(file) {
  readImportFile(file, r => {
    if (r.reject) { rejectMsg(r.reject); return; }
    if (!r.zip && workIs(r.parsed)) { dgPickCards(r.parsed, file.name); return; }       /* une sauvegarde du travail : on y prend les datacards qu'on coche, rien d'autre */
    const k = biRecognise(r.parsed, file.name, true, r.zip);
    if (!k) return;
    if (k.kind === 'datacard') {
      replaceWithRestore({ keys: GS_CONTENT_KEYS, mem: dgMem, back: dgBack, msg: t('toast.jsonLoaded'), run: () => gsSettled(openDatacards(normalizeDoc(r.parsed))) });
      return;
    }
    if (k.kind === 'pkg') { impOpen({ opener: document.getElementById('pk-imp-file'), parsed: r.parsed, name: file.name }); return; }
    openImportModal(null);
    biUseFile(k, file.name);
  });
}

/* ============= IMPORT DEPUIS UN BRIEFING OU UNE ROUTE ============= */
/* Les groupes (mission d'HQ, briefing, paquet de vol) passent par la fenêtre d'import commune (import_block.py) : ils s'écrivent dans la fiche et chaque groupe a sa carte.
   Cette fenêtre-ci ne garde que ce qui n'est pas un groupe : le briefing (mission, temps, terrains, météo) et la route (navigation), dans des cartes libres ou la carte affichée. */
const bi = { src: 'current', fileBriefing: null, fileRoute: null, fileSet: [], fileName: '', current: null, work: null, part: 'brief' };       /* work : { brief, set } d'une sauvegarde du travail lue ; part : celle des deux qui est montrée ('brief' | 'routes') */

function biBriefing() {
  if (bi.src === 'file') return bi.fileBriefing;
  return bi.src === 'current' ? bi.current : null;
}
function biRoute() {
  return bi.src === 'file' ? bi.fileRoute : null;
}
/* Les routes que « Toutes les routes » importerait : celles du jeu de routes d'un fichier */
function biSetList() {
  return bi.src === 'file' ? bi.fileSet : [];
}

/* ----- Route du Route Planner ----- */
function isRouteObject(o) {
  return !!(o && typeof o === 'object' && !Array.isArray(o) && o.format === ROUTE_FORMAT && Array.isArray(o.points));
}

/* Route lue : { name, theatre, units, navDisplay { ref, decl, mode, year, force }, points, refs } (points valides, 30 au plus ; références valides, 12 au plus),
   ou null si ce n'est pas une route */
function routeFromObject(o) {
  if (!isRouteObject(o)) return null;
  const un = (o.units && typeof o.units === 'object') ? o.units : {};
  const nd = (o.navDisplay && typeof o.navDisplay === 'object') ? o.navDisplay : {};
  const readPts = (list, withT) => {
    const out = [];
    list.forEach(p => {
      if (!p || typeof p !== 'object') return;
      if (typeof p.lat !== 'number' || typeof p.lon !== 'number' || !isFinite(p.lat) || !isFinite(p.lon)) return;
      if (Math.abs(p.lat) > 90 || Math.abs(p.lon) > 180) return;
      const q = {
        name: str(p.name), lat: p.lat, lon: p.lon,
        alt: (typeof p.alt === 'number' && isFinite(p.alt)) ? p.alt : 0,
        altRef: p.altRef === 'MSL' ? 'MSL' : 'AGL'
      };
      if (rwPidValid(p.pid)) q.pid = p.pid;
      if (withT) {
        rtmRead(p, q);       /* l'heure réelle du point et son verrou, s'ils sont valides */
        rtmReadGs(p, q, out.length);       /* la vitesse de la branche et son verrou, comme readPoints au Route Planner */
      }
      out.push(q);
    });
    return withT ? rtmOnePivot(out) : out;
  };
  const points = readPts(o.points, true);
  const refs = Array.isArray(o.refs) ? readPts(o.refs, false) : [];
  return {
    name: str(o.name),
    units: { distance: un.distance === 'nm' ? 'nm' : 'km', altitude: un.altitude === 'ft' ? 'ft' : 'm' },
    theatre: str(o.theatre),
    navDisplay: {
      ref: nd.ref === 'mag' ? 'mag' : 'true', decl: str(nd.decl), mode: readVMode(nd.mode, str(nd.decl)),
      year: (typeof nd.year === 'string' && /^\d{1,4}$/.test(nd.year)) ? nd.year : '', force: nd.force === true
    },
    points: points.slice(0, LIMITS.nav),
    refs: refs.slice(0, LIMITS.refs),
    missionDate: magRouteDate(o.missionDate)       /* la date reçue avec la route ('' : aucune) */
  };
}

/* La route enregistrée par le Route Planner, en lecture seule ; null s'il n'y a aucun point. */
function dgCommonTheatre() { return dgReadTheatreKey() || dgTheatre(); }       /* le théâtre commun C : mp_theatre_v1 s'il est valide, sinon celui du document */
/* Le théâtre de référence des routes d'avant le lot : celui de route_state_v1 s'il est valide, sinon mp_theatre_v1, sinon Caucasus (la même règle que le Route Planner et le Flight Configurator) */
function dgStateTheatre(st) { return isPlainObject(st) && dgTheatreOk(st.theatre) ? st.theatre : (dgReadTheatreKey() || DG_THEATRE_DEFAULT); }
/* Altitude d'un point (mètres) → chaîne entière dans l'unité de la route */
function routeAltStr(m, unit) {
  return String(Math.round(unit === 'ft' ? m / FT_M : m));
}

/* Remplace la navigation et les points de référence d'une datacard par ceux de la route ; unités et cap de la route ;
   le mode d'affichage ne change pas. Une route sans référence vide les références de la carte. */
function applyRouteToCard(c, r) {
  /* Le repli (le Route Planner a déjà 12 routes) : la copie de la route en lignes propres, la carte garde sa navigation à elle ; les références sont celles du Route Planner, les réglages de cap ceux de la mission */
  c.nav = r.points.slice(0, LIMITS.nav).map(p => ({
    name: p.name, course: '', distance: '', altitude: routeAltStr(p.alt, r.units.altitude), tos: '',
    note: p.altRef === 'AGL' ? 'AGL' : '', coord: toMGRS(p.lat, p.lon)
  }));
  c.units.distance = r.units.distance;
  c.units.altitude = r.units.altitude;
}

const KEY_ROUTESET = 'route_set_v1';                  /* écrit par le Route Planner ; ici en lecture seule */
const SET_FORMAT = 'dcs-route-set-v1';
const PACKAGE_FORMATS = ['dcs-flight-package-v1', 'dcs-flight-package-v2'];     /* la suite écrit la v2 ; la v1 ne reste qu'en lecture : un paquet passe à la fenêtre commune */

function isPlainObject(o) { return !!o && typeof o === 'object' && !Array.isArray(o); }

/* Les refus d'un fichier, communs à la suite (mêmes textes au Route Planner, au Datacard Generator, à HQ et au Briefing Generator) :
   la valeur de « format » du fichier (« inconnu » sans format), puis la liste de ce que l'entrée lit */
function rejectFormat(parsed, kinds) {
  const f = isPlainObject(parsed) ? parsed.format : undefined;
  const x = ((typeof f === 'string' && f !== '') || typeof f === 'number') ? String(f) : t('rej.unknown');
  showToast(t('rej.format', { x: x, list: kinds.map(k => t('fmt.' + k)).join(', ') }), { type: 'err' });
}
function rejectMsg(key) { showToast(t(key), { type: 'err' }); }
/* un format reconnu dont le contenu est inutilisable : une route sans liste de points, un jeu sans liste de routes ou sans aucune route à points */
function rejectIncomplete(fmt) { showToast(t('rej.incomplete', { x: fmt }), { type: 'err' }); }

/* Un fichier d'import lu : { parsed, zip } (le JSON d'un .json, ou le package.json à la racine d'un .zip, « PK » en tête ; zip dit d'où il vient) ou { reject } (la clé du message).
   Le texte se décode comme readAsText : une marque UTF-16 (LE ou BE) en tête, UTF-16 ; sinon UTF-8 (la marque UTF-8 est ôtée). */
function readImportFile(file, done) {
  const reader = new FileReader();
  reader.onload = () => {
    const bytes = new Uint8Array(reader.result);
    const parse = (text, zip) => {
      if (text.charCodeAt(0) === 0xFEFF) text = text.slice(1);
      let parsed;
      try { parsed = JSON.parse(text); } catch (e) { console.warn('[DG] import : JSON illisible', e); done({ reject: 'rej.json' }); return; }
      done({ parsed: parsed, zip: zip });
    };
    if (!(bytes.length >= 2 && bytes[0] === 0x50 && bytes[1] === 0x4B)) {
      const enc = (bytes[0] === 0xFF && bytes[1] === 0xFE) ? 'utf-16le' : ((bytes[0] === 0xFE && bytes[1] === 0xFF) ? 'utf-16be' : 'utf-8');
      parse(new TextDecoder(enc).decode(bytes), false);
      return;
    }
    if (typeof JSZip === 'undefined') { done({ reject: 'rej.zip' }); return; }
    JSZip.loadAsync(bytes).then(z => { const e = z.file('package.json'); return e ? e.async('string') : null; })
      .then(txt => { if (txt === null) done({ reject: 'rej.zip' }); else parse(txt, true); }, () => done({ reject: 'rej.zip' }));
  };
  reader.onerror = () => done({ reject: 'rej.json' });
  reader.readAsArrayBuffer(file);
}

/* Un jeu de routes (dcs-route-set-v1) lu d'un fichier → { routes, route } : routes, celles qui portent au moins un point, dans l'ordre, chacune lue comme une route du Route Planner
   avec les réglages que porte le fichier ; route, la route active (à défaut la première qui a des points) ; null s'il n'y a pas de liste de routes */
function biSetFromFile(o) {
  if (!Array.isArray(o.routes)) return null;
  const list = o.routes.filter(r => isPlainObject(r) && Array.isArray(r.points));
  if (!list.length) return null;
  /* seulement les routes de C, chacune classée par son theatre, sinon par le theatre de tête du fichier, sinon par la règle H2 (comme le stockage et l'ouverture au Route Planner) */
  const C = dgCommonTheatre(), ref = dgTheatreOk(o.theatre) ? o.theatre : dgStateTheatre(readJsonKey(KEY_ROUTE));
  const active = (Number.isInteger(o.active) && o.active >= 0 && o.active < o.routes.length) ? o.routes[o.active] : null;
  const shared = Object.assign(uiCopy(o), { format: ROUTE_FORMAT, theatre: C });
  const all = list.filter(r => routeTheatre(r, ref) === C).map(r => {
    const f = r.flight;
    return { src: r, route: routeFromObject(Object.assign(uiCopy(shared), { name: r.name, points: r.points, missionDate: r.missionDate })),
      flight: (isPlainObject(f) && typeof f.groupName === 'string') ? f : null };
  });
  const routes = all.filter(e => e.route && e.route.points.length);
  if (!routes.length) return null;      /* aucune route à points sur C */
  const chosen = routes.filter(e => e.src === active)[0] || routes[0];
  return { routes: routes.map(e => ({ route: e.route, flight: e.flight })), route: chosen.route };
}

/* Un fichier lu → ce qu'il est : { kind: 'datacard' | 'briefing' | 'route' | 'set' | 'pkg', … } ; null après avoir dit pourquoi il est refusé.
   withDatacard : l'entrée lit aussi la datacard (« Importer des datacards… ») ; la fenêtre d'import renvoie vers la barre. Un paquet de vol (« pkg ») n'est pas lu ici : il va à la fenêtre commune. */
function biRecognise(parsed, fname, withDatacard, fromZip) {
  const fmt = isPlainObject(parsed) ? parsed.format : undefined;
  if (fromZip && PACKAGE_FORMATS.indexOf(fmt) < 0) { rejectFormat(parsed, ['pkg']); return null; }      /* un .zip ne porte qu'un paquet de vol */
  if (fmt === FORMAT_ID) {
    if (!withDatacard) { rejectMsg('rej.isDatacard'); return null; }
    return { kind: 'datacard' };
  }
  if (isBriefingObject(parsed)) return { kind: 'briefing', briefing: parsed };
  if (fmt === ROUTE_FORMAT) {
    if (!isRouteObject(parsed)) { rejectIncomplete(ROUTE_FORMAT); return null; }
    return { kind: 'route', route: routeFromObject(parsed) };
  }
  if (fmt === SET_FORMAT) {
    const set = biSetFromFile(parsed);
    if (!set) { rejectIncomplete(SET_FORMAT); return null; }
    return { kind: 'set', routes: set.routes, route: set.route };
  }
  if (PACKAGE_FORMATS.indexOf(fmt) >= 0) return { kind: 'pkg' };
  rejectFormat(parsed, ['briefing', 'route', 'set', 'pkg'].concat(withDatacard ? ['datacard'] : []));
  return null;
}

/* Un fichier reconnu, mis dans la fenêtre d'import ouverte */
function biUseFile(k, fname) {
  bi.fileBriefing = null; bi.fileRoute = null; bi.fileSet = []; bi.fileName = ''; bi.work = null;
  if (k.kind === 'briefing') bi.fileBriefing = k.briefing;
  else { bi.fileRoute = k.route; if (k.kind === 'set') bi.fileSet = k.routes; }
  bi.fileName = fname; bi.src = 'file';
  biRefresh();
}

/* Une sauvegarde du travail donnée à la fenêtre : son briefing (workBriefing) et ses routes (workRoutes, lues par biSetFromFile : celles du théâtre commun). Les deux : un segmenté « Briefing | Routes » sous le nom du fichier ;
   un seul : pas de segmenté ; aucun : « Aucun briefing ni route dans cette sauvegarde. », ou « Les routes de cette sauvegarde sont sur un autre théâtre. » quand ses routes ne sont pas du théâtre commun. Le reste de la fenêtre est celui d'un fichier de briefing, ou d'un jeu de routes. */
function biUseWork(parsed, fname) {
  const brief = workBriefing(parsed), ro = workRoutes(parsed), set = ro ? biSetFromFile(ro) : null;
  if (!brief && !set) { showToast('\u26a0 ' + t(ro ? 'rej.otherTheatre' : 'rej.noBriefRoute'), { type: 'err' }); return; }       /* des routes à points, aucune sur le théâtre commun : « un autre théâtre » */
  bi.work = { brief: brief, set: set };
  bi.part = brief ? 'brief' : 'routes';
  bi.fileName = fname; bi.src = 'file';
  biApplyPart();
}
/* La partie montrée de la sauvegarde lue : le briefing, ou les routes (la route active et, au moins deux, « Toutes les routes ») */
function biApplyPart() {
  const w = bi.work;
  if (!w) return;
  bi.fileBriefing = null; bi.fileRoute = null; bi.fileSet = [];
  if (bi.part === 'routes' && w.set) { bi.fileRoute = w.set.route; bi.fileSet = w.set.routes; }
  else { bi.part = 'brief'; bi.fileBriefing = w.brief; }
  biRefresh();
}
/* « Importer des datacards… » donné à une sauvegarde du travail : les cartes de datacard_state_v1 (normalizeDoc), sauf les cartes vides ; rien n'est coché ; ce qui est coché s'ajoute (biAddCards) comme carte libre, sans groupe ni route.
   Une seule carte s'ajoute sans liste. Une carte importée montre ce qu'elle montrait dans la sauvegarde (dgFreezeCard) : elle ne suit ni un groupe, ni une route, ni les références d'ici ; les unités communes ne changent pas :
   ce que la carte avait saisi dans l'autre unité est converti (dgCardUnits) ; les réglages de cap sont ceux de la mission. */
function dgPickCards(parsed, fname) {
  const list = normalizeDoc(workPart(parsed, KEY_STATE)).cards.map((c, i) => ({ c: c, name: dgCardName(c, i) })).filter(x => !isBlankCard(x.c));
  if (!list.length) { showToast('\u26a0 ' + t('rej.noCard'), { type: 'err' }); return; }
  const rs = dgWorkRoutes(parsed);
  if (list.length === 1) { dgAddCards([list[0].c], rs); return; }
  impPick({
    title: t('pick.cards.title'), file: t('pick.file.work', { name: fname }), count: t('pick.count.cards', { n: list.length }), note: t('pick.note.cards'), opener: document.getElementById('pk-imp-file'),
    rows: list.map(x => ({ name: x.name, tag: str(x.c.flight.aircraft).trim(), state: [x.c.meta.operation, x.c.meta.mission].filter(hasText).map(v => v.trim()).join(' ') })),
    go: ranks => dgAddCards(ranks.map(i => list[i].c), rs)
  });
}
/* Les routes de la sauvegarde, lues comme dgRouteSet() lit les clés d'ici (rwReadSet, rwReadState, rwFresh) : { set, st }, null pour une clé absente ou illisible. Rien n'est écrit. */
function dgWorkRoutes(parsed) {
  let set = workPart(parsed, KEY_ROUTESET), st = workPart(parsed, KEY_ROUTE);
  st = rwObj(st) && st.format === RW_ROUTE_FORMAT && Array.isArray(st.points) ? st : null;
  if (rwObj(set) && set.format === RW_SET_FORMAT && Array.isArray(set.routes)) {
    set.routes = set.routes.filter(r => rwObj(r) && Array.isArray(r.points));
    if (!set.routes.length) set = null;
    else if (!(Number.isInteger(set.active) && set.active >= 0 && set.active < set.routes.length)) set.active = 0;
  } else set = null;
  if (set) rwFresh(set, st);
  return { set: set, st: st };
}
/* La carte sans sa route : les horaires, le TOS et la vitesse que la route lui donnait (les routes de la sauvegarde, la carte lue avant de perdre son rid) deviennent du texte ; un horaire que la route ne calcule pas garde sa valeur écrite.
   Les lignes de navigation restent, avec leur coordonnée, sans pid ni ancre (l'altitude d'un point AGL garde « AGL » dans son texte) ; les références du Route Planner que la carte masquait (refsOff) partent, les autres perdent leur pid. */
function dgFreezeCard(c, rs) {
  dgRoleTimes(c, rs); dgLabelTimes(c, rs);       /* ce que la carte montrait : le Décollage, le RTB et les libellés suivent les points de leur route */
  const rt = dgRTcalc(c, rs), calc = !!rt && rt.tm.has;
  c.times.forEach(x => { const k = dgPtOf(rt, x); if (calc && k >= 0) dgDetachTime(x, dgTimeVal(x, rt)); else delete x.pid; });
  c.nav.forEach(l => { const k = dgPtOf(rt, l); if (calc && k >= 0) l.tos = rt.tm.t[k] === null ? '' : rtmClockMin(rt.tm.t[k]); });
  c.nav.forEach(l => { const k = dgPtOf(rt, l), v = k >= 1 ? dgGsInfo(rt, k).value : ''; if (v !== '') l.speed = v; });       /* la vitesse que la carte montrait, avec ou sans heures (déjà dans l'unité d'ici) */
  /* « AGL » : la cellule d'altitude d'un point (ou d'une référence) AGL de la route le montrait après le nombre (altCell) ; le texte le garde, après la conversion des unités */
  const rte = rs && rs.set && c.rid ? rs.set.routes.find(x => x.rid === c.rid) : null;
  const agl = (l, ref) => {
    if (!l.pid || !hasText(l.altitude)) return false;
    if (ref) { const p = rs && rs.st && Array.isArray(rs.st.refs) ? rs.st.refs.find(q => rwObj(q) && q.pid === l.pid) : null; return !!p && p.altRef === 'AGL'; }
    const p = rte ? rte.points.find(q => rwObj(q) && q.pid === l.pid) : null;
    return !!p && p.altRef !== 'MSL';
  };
  c.nav.forEach(l => { if (agl(l, false)) l.altitude = String(l.altitude).trim() + ' AGL'; delete l.pid; delete l.after; });
  const off = dgRefsHidden(c);
  c.refs = c.refs.filter(r => !(r.pid && off.indexOf(r.pid) >= 0));
  c.refs.forEach(r => { if (agl(r, true)) r.altitude = String(r.altitude).trim() + ' AGL'; delete r.pid; });
  delete c.rid;
  delete c.refsOff;
}
/* Les valeurs que la carte a saisies dans ses unités (c.units) passent à celles de la clé : les masses (dgMassConv, le chemin de tout changement d'unité), et, quand elles sont purement numériques, l'altitude, la distance et la vitesse de la navigation
   et l'altitude des références (ft ↔ m à l'unité, NM ↔ km au dixième) ; un texte (« FL120 », « 1500 AGL ») ne change pas. Une carte dont le fichier ne disait pas ses unités (_noUnits) n'est pas convertie. */
function dgCardUnits(c) {
  if (!c._noUnits) {
    dgMassConv(c, dgU.mass);
    const num = v => { const w = String(v).trim(); return /^\d+([.,]\d+)?$/.test(w) ? parseFloat(w.replace(',', '.')) : null; };
    const conv = (v, f, dec) => { const n = num(v); return n === null ? v : String(Math.round(f(n) * dec) / dec); };
    if (c.units.altitude !== dgU.altitude) {
      const f = dgU.altitude === 'ft' ? n => n / FT_M : n => n * FT_M;
      c.nav.forEach(l => { l.altitude = conv(l.altitude, f, 1); });
      c.refs.forEach(r => { r.altitude = conv(r.altitude, f, 1); });
    }
    if (c.units.distance !== dgU.distance) {
      const f = dgU.distance === 'nm' ? n => n / NAV_NM_KM : n => n * NAV_NM_KM;
      c.nav.forEach(l => { l.distance = conv(l.distance, f, 10); if (l.speed !== undefined) l.speed = conv(l.speed, f, 1); });       /* la vitesse suit la distance (km/h ↔ kt), à l'entier */
    }
  }
  c.units = { mass: dgU.mass, distance: dgU.distance, altitude: dgU.altitude };
}
/* Une référence d'une carte importée qui est le même point qu'une référence du Route Planner d'ici (même nom sans les espaces du bord, même coordonnée MGRS) en prend le pid : la carte n'en montre qu'une ligne, avec sa note.
   Une référence d'ici ne sert qu'une fois par carte ; une coordonnée illisible ou vide ne correspond à rien. */
function dgMatchRefs(c, st) {
  const R = st && Array.isArray(st.refs) ? st.refs.filter(p => rwObj(p) && rwValidCoord(p.lat, p.lon) && rwPidValid(p.pid)).slice(0, LIMITS.refs) : [];
  if (!R.length) return;
  const used = new Set();
  c.refs.forEach(x => {
    if (x.pid) return;
    const q = parseCoord(x.coord), mg = q ? (toMGRS(q.lat, q.lon) || '') : '';
    if (mg === '') return;
    const name = str(x.name).trim();
    const p = R.find(r => !used.has(r.pid) && str(r.name).trim() === name && (toMGRS(r.lat, r.lon) || '') === mg);
    if (p) { used.add(p.pid); x.pid = p.pid; }
  });
}
function dgAddCards(cards, rs) {
  const here = dgRouteSet().st;       /* le Route Planner d'ici (rs est celui de la sauvegarde) */
  cards.forEach(c => {
    delete c.gsId; delete c.gsSide;       /* sans lien avec un groupe, ni route : avant dgFreezeCard, pour que dgRidOf lise le rid de la carte */
    dgCardUnits(c);       /* les unités d'abord : « AGL » s'ajoute ensuite au nombre converti */
    dgFreezeCard(c, rs);
    dgMatchRefs(c, here);       /* après dgFreezeCard (qui retire les pid) et avant biAddCards : dgSyncCardRefs n'en fait alors qu'une ligne */
    c.navDisplay.ref = dgN.ref; c.navDisplay.decl = dgN.decl; c.navDisplay.vmode = dgN.mode;
  });
  biAddCards(cards);
  dgSyncRoutes();
  persistState();
  renderAll();
  showToast(t('toast.imported', { n: cards.length }), { type: 'ok' });
}

/* Les cartes neuves s'ajoutent à la suite (ou prennent la place d'un document vide) et la première est affichée */
function biAddCards(cards) {
  if (isBlankDoc(doc)) { doc.cards = cards; curIdx = 0; }
  else { const first = doc.cards.length; doc.cards = doc.cards.concat(cards); curIdx = first; }
}

/* Les routes du Route Planner qui portent au moins un point : [{ route (lue comme une route du Route Planner, avec les réglages partagés), flight }],
   dans l'ordre des routes ; la route active est celle de route_state_v1 (qui fait foi pour elle, comme au Route Planner) */
function biReadRouteSet() {
  const st = readJsonKey(KEY_ROUTE), set = readJsonKey(KEY_ROUTESET), C = dgCommonTheatre();
  if (!isPlainObject(set) || set.format !== SET_FORMAT || !Array.isArray(set.routes)) return [];
  const stOk = isPlainObject(st) && dgStateTheatre(st) === C;       /* route_state_v1 d'un autre théâtre que C : ignoré (ni la route active, ni ses réglages) */
  const ref = dgStateTheatre(st);       /* le théâtre des routes d'avant le lot (H2) */
  const base = stOk ? Object.assign(uiCopy(st), { theatre: C }) : { format: ROUTE_FORMAT, theatre: C };
  const out = [];
  set.routes.forEach((r, i) => {
    if (!isPlainObject(r) || !Array.isArray(r.points) || routeTheatre(r, ref) !== C) return;       /* seulement les routes de C (bloc partagé : une route sans theatre est lue comme le Route Planner l'écrira) */
    const o = (stOk && i === set.active) ? { name: st.name, points: st.points, missionDate: magRouteDate(st.missionDate) || r.missionDate } : { name: r.name, points: r.points, missionDate: r.missionDate };
    const route = routeFromObject(Object.assign(uiCopy(base), uiCopy(o)));
    if (!route || !route.points.length) return;
    route.rid = typeof r.rid === 'string' ? r.rid : '';
    const f = r.flight;
    out.push({ route: route, flight: (isPlainObject(f) && typeof f.groupName === 'string') ? f : null });
  });
  return out;
}

/* list : les routes à importer (celles d'un fichier, ou celles du Route Planner pour « Une datacard par route ») ; fromFile : un jeu de routes ouvert d'un fichier */
function runAllRoutesImport(list, fromFile) {
  if (!list || list.length < 2) return;
  dgUnitsAdopt({ mass: dgU.mass, distance: list[0].route.units.distance, altitude: list[0].route.units.altitude });       /* la première route donne ses unités à la clé, toutes les cartes les prennent */
  if (fromFile) dgNavSet(list[0].route.navDisplay);       /* un jeu de routes ouvert impose ses réglages de cap, qui deviennent ceux de la mission */
  const cards = list.map(e => {
    const c = newCard();
    dgLinkToRouteObj(c, e.route);       /* chaque carte neuve suit sa route (entrée dans le jeu de routes si elle vient d'un fichier) */
    c.flight.callsign = e.flight ? e.flight.groupName : e.route.name;
    c.flight.aircraft = (e.flight && typeof e.flight.aircraftType === 'string') ? e.flight.aircraftType : '';      /* un lien sans type laisse l'appareil vide ; un lien ancien garde le sien */
    return c;
  });
  biAddCards(cards);
  dgSyncRoutes();
  persistState();
  renderAll();
  closeImportModal();
  showToast(t('toast.imported', { n: cards.length }), { type: 'ok' });
}


/* lang : la liste se refait pour un changement de langue : les choix de l'utilisateur sont relevés avant et remis ; à toute autre appel (ouverture, source, fichier) elle repart de la présélection */
function biRefresh(lang) {
  const curRow = document.getElementById('bi-src-current-row');
  const curRadio = document.getElementById('bi-src-current');
  const note = document.getElementById('bi-current-note');
  const off = !bi.current;
  curRow.classList.toggle('off', off);
  curRadio.disabled = off;
  note.hidden = !off;
  note.textContent = off ? t('imp.src.currentOff') : '';
  document.getElementById('bi-src-current').checked = bi.src === 'current';
  document.getElementById('bi-src-file').checked = bi.src === 'file';
  document.getElementById('bi-file-zone').hidden = bi.src !== 'file';
  document.getElementById('bi-file-name').textContent = bi.fileName;
  const sg = document.getElementById('bi-part');
  sg.hidden = !(bi.src === 'file' && bi.work && bi.work.brief && bi.work.set);       /* le segmenté n'existe que pour une sauvegarde qui porte un briefing et des routes */
  Array.prototype.forEach.call(sg.querySelectorAll('[data-bi-part]'), b => b.setAttribute('aria-pressed', b.getAttribute('data-bi-part') === bi.part ? 'true' : 'false'));
  const r = biRoute();
  document.getElementById('bi-flights-block').hidden = !!r;
  document.getElementById('bi-route-block').hidden = !r;
  if (r) {
    const nm = hasText(r.name) ? r.name.trim() : t('imp.route.noname');
    document.getElementById('bi-route-line').textContent = t('imp.route.line', { name: nm, n: r.points.length }) +
      (r.refs.length ? t('imp.route.refs', { k: r.refs.length }) : '');
    /* « Toutes les routes » : sur un jeu de routes d'un fichier qui en porte au moins deux */
    const nAll = biSetList().length;
    const allRow = document.getElementById('bi-route-all-row');
    allRow.hidden = nAll < 2;
    document.getElementById('bi-route-all-lbl').textContent = t('imp.route.all', { n: nAll });
    if (nAll < 2 && document.getElementById('bi-route-all').checked) document.getElementById('bi-route-fill').checked = true;
  }
  const b = biBriefing();
  const list = document.getElementById('bi-list');
  const phases = b ? b.phases.filter(p => p && typeof p === 'object') : [];
  if (!b) {
    list.innerHTML = '';
  } else {
    /* Après les vols, toujours la ligne des données générales : cochée d'office quand le briefing n'a aucun vol. */
    const cur = curCard(), one = !!(cur.gsId && dgFlightOf(cur));
    if (one) {
      /* Une carte liée est affichée : un seul choix (une phase, ou les données générales) ; la phase dont l'indicatif est le nom du groupe est présélectionnée, sinon aucune */
      const gn = dgStr(dgFlightOf(cur).name).trim().toLowerCase();
      /* La phase déjà choisie (la fenêtre est ouverte, la langue change) est relevée avant de refaire la liste ; la présélection ne joue que s'il n'y en avait pas */
      const picked = lang ? list.querySelector('input[name="bi-pick"]:checked') : null, pv = picked ? picked.dataset.i : '';
      const keepIdx = pv === 'general' ? -2 : (pv !== '' && phases[parseInt(pv, 10)] ? parseInt(pv, 10) : -1);
      const pre0 = gn === '' ? -1 : phases.findIndex(ph => phaseIdentity(ph).callsign.trim().toLowerCase() === gn);
      const pre = keepIdx === -1 ? pre0 : keepIdx;
      list.innerHTML = phases.map((ph, i) =>
        '<label class="export-png-page-row"><input type="radio" name="bi-pick" class="export-png-page-cb bi-cb" data-i="' + i + '"' + (i === pre ? ' checked' : '') + '>' +
        '<span class="export-png-page-num">' + pad2(i + 1) + '</span><span>' + esc(phaseLabel(ph) || '—') + '</span></label>').join('') +
        '<label class="export-png-page-row"><input type="radio" name="bi-pick" class="export-png-page-cb bi-cb" data-i="general"' + (pre === -2 ? ' checked' : '') + '>' +
        '<span class="export-png-page-num"></span><span>' + esc(t('imp.general')) + '</span></label>';
    } else {
      /* changement de langue : les phases cochées et décochées restent comme l'utilisateur les a laissées */
      const old = lang ? Array.prototype.slice.call(list.querySelectorAll('input[type="checkbox"].bi-cb')) : [];
      const was = old.length ? new Set(old.filter(x => x.checked).map(x => x.dataset.i)) : null;
      const on = k => was ? was.has(String(k)) : (k === 'general' ? !phases.length : true);
      list.innerHTML = phases.map((ph, i) =>
      '<label class="export-png-page-row"><input type="checkbox" class="export-png-page-cb bi-cb" data-i="' + i + '"' + (on(i) ? ' checked' : '') + '>' +
      '<span class="export-png-page-num">' + pad2(i + 1) + '</span><span>' + esc(phaseLabel(ph) || '—') + '</span></label>').join('') +
      '<label class="export-png-page-row"><input type="checkbox" class="export-png-page-cb bi-cb" data-i="general"' + (on('general') ? ' checked' : '') + '>' +
      '<span class="export-png-page-num"></span><span>' + esc(t('imp.general')) + '</span></label>';
    }
  }
  biUpdateGo();
}

function biUpdateGo() {
  const r = biRoute(), go = document.getElementById('bi-go');
  go.textContent = t('imp.go');
  go.disabled = r ? !r.points.length : !document.querySelector('#bi-list .bi-cb:checked');
}

/* fileBriefing / fileRoute : un fichier déjà lu */
const IMPO = { opener: null };
function openImportModal(fileBriefing, fileName, fileRoute) {
  bi.current = readCurrentBriefing();
  bi.fileBriefing = null; bi.fileRoute = null; bi.fileSet = []; bi.fileName = ''; bi.work = null;      /* rouvrir la fenêtre oublie le fichier */
  if (fileBriefing) { bi.fileBriefing = fileBriefing; bi.fileName = fileName || ''; bi.src = 'file'; }
  else if (fileRoute) { bi.fileRoute = fileRoute; bi.fileName = fileName || ''; bi.src = 'file'; }
  else bi.src = bi.current ? 'current' : 'file';
  document.getElementById('bi-route-fill').checked = true;
  biRefresh();
  const im = document.getElementById('import-modal');
  if (im.hidden) IMPO.opener = document.activeElement;
  im.hidden = false;
  const go = document.getElementById('bi-go');
  const fo = go.disabled ? im.querySelector('input[name="bi-src"]:checked') : go;
  if (fo) fo.focus({ preventScroll: true });
}
function closeImportModal() {
  if (TBM.cur) tbmClose(false);      /* la liste ouverte se ferme avec la fenêtre */
  document.getElementById('import-modal').hidden = true;
  const o = uiImpReturn(IMPO.opener); IMPO.opener = null;
  if (o && o.focus && o.isConnected && !o.disabled) { try { o.focus({ preventScroll: true }); } catch (e) { /* ignore */ } }
}

async function runRouteImport() {
  const r = biRoute();
  if (!r || !r.points.length) return;
  if (biSetList().length >= 2 && document.getElementById('bi-route-all').checked) { runAllRoutesImport(biSetList(), true); return; }
  const fresh = document.getElementById('bi-route-new').checked, c = fresh ? newCard() : curCard();
  if (!fresh && dgCardHasTimes(c)) {       /* les heures et notes déjà saisies ne suivent pas */
    const vars = { r: hasText(r.name) ? r.name.trim() : t('nav.rm.route') };
    if (!(await askConfirm({ title: t('nav.link.confirm.title', vars), text: t('nav.link.confirm.text', vars), verb: t('ui.verb.link') }))) return;
  }
  dgUnitsAdopt({ mass: dgU.mass, distance: r.units.distance, altitude: r.units.altitude });       /* la route lue donne ses unités à la clé */
  if (bi.src === 'file') dgNavSet(r.navDisplay);       /* une route ouverte d'un fichier impose ses réglages de cap, qui deviennent ceux de la mission */
  if (fresh) {
    if (isBlankDoc(doc)) { doc.cards = [c]; curIdx = 0; }
    else { doc.cards.push(c); curIdx = doc.cards.length - 1; }
  }
  dgLinkToRouteObj(c, r);       /* la carte suit la route : celle du Route Planner, ou celle du fichier, entrée dans le jeu de routes */
  gsApplyAll();
  dgSyncRoutes();
  persistState();
  renderAll();
  closeImportModal();
  showToast(t('toast.routeImported', { n: r.points.length }), { type: 'ok' });
}

function runImport() {
  if (biRoute()) { runRouteImport(); return; }
  const b = biBriefing();
  if (!b) return;
  const phases = b.phases.filter(p => p && typeof p === 'object');
  const boxes = Array.from(document.querySelectorAll('#bi-list .bi-cb:checked'));
  const cur = curCard();
  if (cur.gsId && boxes.length) {
    /* Une carte liée est affichée : le briefing la remplit pour ce qui n'est pas un groupe (mission, date et heure, terrains, météo), jamais l'indicatif, l'équipage ni les radios ;
       la tâche, le niveau de menace, les menaces et les notes de la ligne choisie la rejoignent, mais pour ces quatre seulement une source vide n'efface rien */
    const cb = boxes[0], src = cb.dataset.i === 'general' ? cardFromGeneral(b) : (phases[parseInt(cb.dataset.i, 10)] ? cardFromPhase(b, phases[parseInt(cb.dataset.i, 10)]) : null);
    if (!src) return;
    ['classification', 'docRef', 'operation', 'mission', 'date', 'time'].forEach(k => { cur.meta[k] = src.meta[k]; });
    cur.mission = clone(src.mission);
    cur.fields = clone(src.fields);
    cur.weather = clone(src.weather);       /* avant les rangées : le sens proposé suit le vent du briefing */
    if (hasText(src.flight.task)) cur.flight.task = src.flight.task;
    if (hasText(src.flight.threat)) cur.flight.threat = src.flight.threat;
    if (src.threats.length) cur.threats = clone(src.threats);
    if (hasText(src.notes)) cur.notes = src.notes;
    afFillRows(cur);
    persistState();
    renderAll();
    closeImportModal();
    showToast(t('toast.briefFilled', { n: dgCardName(cur, curIdx) }), { type: 'ok' });
    return;
  }
  const cards = [];
  boxes.forEach(cb => {
    if (cb.dataset.i === 'general') return;
    const ph = phases[parseInt(cb.dataset.i, 10)];
    if (ph) cards.push(cardFromPhase(b, ph));
  });
  if (boxes.some(cb => cb.dataset.i === 'general')) cards.push(cardFromGeneral(b));
  if (!cards.length) return;
  cards.forEach(afFillRows);
  biAddCards(cards);
  persistState();
  renderAll();
  closeImportModal();
  showToast(t('toast.imported', { n: cards.length }), { type: 'ok' });
}

/* « Choisir un fichier… » de la source « Fichier JSON » : un briefing, une route ou un jeu de routes ; un paquet de vol passe à la fenêtre d'import commune ; une datacard renvoie vers « Importer des datacards… » */
function loadBriefingFile(file) {
  readImportFile(file, r => {
    if (r.reject) { rejectMsg(r.reject); return; }
    if (!r.zip && workIs(r.parsed)) { biUseWork(r.parsed, file.name); return; }       /* une sauvegarde du travail : son briefing et ses routes, au choix */
    const k = biRecognise(r.parsed, file.name, false, r.zip);
    if (!k) return;
    if (k.kind === 'pkg') { closeImportModal(); impOpen({ opener: document.getElementById('pk-imp-file'), parsed: r.parsed, name: file.name }); return; }
    biUseFile(k, file.name);
  });
}

/* La fenêtre d'import commune (import_block.py) écrit dans la fiche des groupes ; la liste des cartes la suit : chaque groupe importé a sa carte, la première est affichée */
/* La date, l'heure et le METAR d'une mission d'HQ (date lue par magRouteDate ; startTime, en secondes, en HH:MM), '' pour ce qu'elle n'a pas */
function dgHqWx(o) {
  const sm = o.sourceMission, wx = gsIsObj(o.weather) ? o.weather : {};
  const st = typeof sm.startTime === 'number' && isFinite(sm.startTime) && sm.startTime >= 0 ? Math.floor(sm.startTime) : -1;
  return {
    date: magRouteDate(sm.missionDate),
    time: st < 0 ? '' : String(Math.floor(st / 3600) % 24).padStart(2, '0') + ':' + String(Math.floor((st % 3600) / 60)).padStart(2, '0'),
    metar: hasText(wx.metar) ? str(wx.metar) : ''
  };
}
/* Une carte prend la date, l'heure et la météo (le METAR, décodé comme à l'import d'un briefing), puis les rangées de ses terrains */
function dgHqFillCard(c, w) {
  if (w.date) c.meta.date = w.date;
  if (w.time) c.meta.time = w.time;
  if (w.metar) {
    c.weather.metar = w.metar;
    const dm = decodeMetar(w.metar);
    c.weather.wind = dm.wind; c.weather.visibility = dm.visibility; c.weather.qnh = dm.qnh; c.weather.clouds = dm.clouds;
  }
  afFillRows(c);
}
/* Une mission d'HQ importée : les cartes des groupes importés la prennent (dgHqFillCard) ; les autres cartes ne changent pas. Rend vrai si une carte a été remplie. */
function dgHqFill(res) {
  const o = impReadHqObject();
  if (!o) return false;
  const w = dgHqWx(o);
  let any = false;
  doc.cards.forEach(c => {
    if (!c.gsId || res.fcIds.indexOf(c.gsId) < 0) return;
    dgHqFillCard(c, w);
    any = true;
  });
  return any && !!(w.date || w.time || w.metar);
}
function dgImported(res) {
  gsApplyAll();
  const k = doc.cards.findIndex(x => x.gsId && res.fcIds.indexOf(x.gsId) >= 0);
  if (k >= 0) curIdx = k;
  const hq = res.kind === 'hq' && dgHqFill(res);
  persistState();
  renderAll();
  const text = hq ? res.text + ' · ' + t('toast.hqFilled') : res.text;
  showToast(res.failed ? '⚠ ' + text + ' · ' + t('toast.gsFull').replace(/^⚠\s*/, '') : text, { type: res.failed ? 'err' : 'ok', ms: res.failed ? 6000 : res.ms });
}

/* ============= EXPORT : fenêtre ============= */
function allExportPages() {
  /* Toutes les pages de toutes les cartes, dans le mode affiché. Rien ne part d'un plan non mesuré : cadre caché, aucune page. L'export ne porte jamais de pastille rouge ni de ⚠ (DGT.plain). */
  const out = [];
  if (!dgMeasurable()) return out;
  DGT.plain = true;
  try {
    doc.cards.forEach((c, ci) => {
      const res = cardPages(c, dgMode());
      const cs = slug(c.flight.callsign) || ('carte' + (ci + 1));
      res.pages.forEach((html, pi) => out.push({ html, card: ci, page: pi + 1, pages: res.pages.length, cs }));
    });
  } finally { DGT.plain = false; }
  return out;
}

/* La fenêtre : « Toutes | Choisir… » = toutes les pages, ou celles cochées dans la liste (une ligne par page de chaque carte) ; le nom suit le format et les pages tant qu'il n'est pas changé à la main */
const DGX = { stamp: '', print: null };
function dgPickedIdx() { return Array.from(document.querySelectorAll('.export-png-page-cb.exp-cb:checked')).map(cb => parseInt(cb.dataset.idx, 10)); }
function dgExportSel(page) {
  const all = allExportPages();
  return page === 'all' ? all : dgPickedIdx().map(i => all[i]).filter(Boolean);
}
/* Un document, un nom : le champ « Nom du fichier » sert au PDF (<nom>.pdf) comme au PNG (<nom>.zip, ou <nom>.png pour une seule page) ; son nom par défaut ne dépend ni du format ni des pages */
function dgExportDefName() {
  return fnDefault('datacard_' + fnPart(slug(curCard().flight.callsign), 'doc'), DGX.stamp);
}
function openExportModal() {
  dgeCommit();       /* une saisie sur la datacard en cours se valide avant l'export */
  DGX.stamp = stamp();
  const pick = document.createElement('div');
  const top = document.createElement('div');
  top.className = 'export-png-actions-top';
  const mkb = (id, key) => { const b = document.createElement('button'); b.type = 'button'; b.className = 'ui-btn'; b.id = id; b.textContent = t(key); return b; };
  const bAll = mkb('export-png-all', 'ex.checkAll'), bNone = mkb('export-png-none', 'ex.uncheckAll');
  top.appendChild(bAll); top.appendChild(bNone);
  const list = document.createElement('div');
  list.className = 'export-png-list'; list.id = 'export-png-list';
  list.innerHTML = allExportPages().map((p, i) =>
    '<label class="export-png-page-row"><input type="checkbox" class="export-png-page-cb exp-cb" data-idx="' + i + '" checked>' +
    '<span class="export-png-page-num">' + pad2(i + 1) + '</span><span>' + esc(p.cs.toUpperCase() + ' — ' + t('ex.page') + ' ' + p.page + '/' + p.pages) + '</span></label>').join('');
  pick.appendChild(top); pick.appendChild(list);
  const refresh = () => uiExportRefresh(true);
  bAll.addEventListener('click', () => { list.querySelectorAll('.exp-cb').forEach(cb => { cb.checked = true; }); refresh(); });
  bNone.addEventListener('click', () => { list.querySelectorAll('.exp-cb').forEach(cb => { cb.checked = false; }); refresh(); });
  list.addEventListener('change', e => { if (e.target.classList.contains('exp-cb')) refresh(); });
  const note = { pdf: t('ex.note.pdf'), png: t('ex.note.png') };
  if (kbShell()) note.kb = t('ex.note.kb');       /* « Kneeboard » : dans le shell seulement, les pages vont au Flight Configurator */
  uiExportOpen({
    modal: 'export-modal', title: t('ex.title'), send: t('ex.kb.send'),
    note: note,
    pages: [{ id: 'all', label: t('ui.all') }, { id: 'pick', label: t('ex.pick') }], page: 'all', pick: pick,
    defName: dgExportDefName,
    ext: (fmt, page) => fmt === 'pdf' ? '.pdf' : (dgExportSel(page).length > 1 ? '.zip' : '.png'),
    count: page => dgExportSel(page).length,
    clean: cleanFname, go: dgExportGo
  });
}
function closeExportModal() { uiExportClose(); }
/* La trame de l'accueil de la suite : une datacard exportée (PNG ou PDF) fait l'étape 3 du Flight Leader ; hors de la suite, rien */
function dgTrameDone() { try { if (window.parent !== window && typeof window.parent.MP_TRAME_MARK === 'function') window.parent.MP_TRAME_MARK('fl', 3); } catch (e) { /* hors de la suite : rien à dire */ } }
async function dgExportGo(o) {
  if (!(await dgExportRedOk(o))) return;       /* une heure verrouillée qui n'est pas tenue : on demande avant d'exporter ; « Annuler » n'exporte pas */
  if (await dgArReady()) renderPreview();       /* Archives : les polices, puis le découpage, avant tout export */
  if (o.fmt === 'kb') { executeKbSend(o.page); return; }
  if (o.fmt === 'pdf') {
    /* le PDF : le nom devient le titre du document le temps de l'impression ; seules les pages choisies sont posées dans la feuille d'impression */
    DGX.print = o.page === 'all' ? null : dgPickedIdx();       /* la liste des pages choisies (index dans allExportPages), lue avant que la fenêtre ne se ferme */
    uiExportClose();
    uiPrintAs(o.name, []);
    dgTrameDone();
    return;
  }
  executePngExport(o.page, o.name);
}

/* ============= EXPORT PNG : 2 000 × 2 828 px (×2) ============= */
async function renderPageToPng(html) {
  if (document.fonts && document.fonts.ready) {
    /* Toutes les polices embarquées, chargées d'avance : une police que l'écran n'utilise pas (le Stencil 400, par exemple) ne l'est qu'au premier emploi, et la première page rendue prenait alors la police de repli */
    if (document.fonts.load) await Promise.all(Array.from(document.fonts).map(f => f.load().catch(() => null)));
    await document.fonts.ready;
  }
  const holder = document.createElement('div');
  holder.style.cssText = 'position:fixed;left:-12000px;top:0;width:1000px;height:1414px;z-index:-1;pointer-events:none;';
  holder.innerHTML = html;
  document.body.appendChild(holder);
  try {
    const el = holder.firstElementChild;
    const canvas = await html2canvas(el, {
      backgroundColor: null,
      logging: false,
      useCORS: true,
      allowTaint: false,
      scale: 2,   // échelle fixe (ignore devicePixelRatio) → 2 000 × 2 828 px
      width: PAGE_W,
      height: PAGE_H,
      windowWidth: PAGE_W,
      windowHeight: PAGE_H
    });
    return await new Promise((resolve, reject) => {
      canvas.toBlob(b => (b ? resolve(b) : reject(new Error('canvas'))), 'image/png');
    });
  } finally {
    if (holder.parentNode) holder.parentNode.removeChild(holder);
  }
}

async function executePngExport(page, name) {
  if (!dgMeasurable()) { showToast(t('toast.noMeasure'), { type: 'err' }); return; }       /* jamais d'image d'un plan non mesuré */
  const sel = dgExportSel(page);
  if (!sel.length) return;
  const fileName = cleanFname(name);
  if (fileName === '') return;
  const goBtn = document.getElementById('export-png-go');
  const original = goBtn.innerHTML;
  goBtn.disabled = true;
  goBtn.setAttribute('aria-busy', 'true');
  uiExportBusy(true);
  /* Deux cartes de même indicatif ne doivent pas écraser leurs noms de fichier (les pages d'un zip) */
  const used = {};
  const names = sel.map(p => {
    let base = 'dc_' + p.cs + '_p' + p.page;
    if (used[base]) { used[base]++; base = 'dc_' + p.cs + '_' + used[base] + '_p' + p.page; } else used[base] = 1;
    return base + '.png';
  });
  try {
    if (sel.length === 1) {
      goBtn.textContent = t('ex.progress', { i: 1, n: 1 });
      const blob = await renderPageToPng(sel[0].html);
      closeExportModal();
      fallbackDownload(blob, fileName + '.png', t('toast.pngOne'));
      dgTrameDone();
    } else {
      const zip = new JSZip();
      for (let i = 0; i < sel.length; i++) {
        const msg = t('ex.progress', { i: i + 1, n: sel.length });
        goBtn.textContent = msg;
        showToast(msg);
        zip.file(names[i], await renderPageToPng(sel[i].html));
      }
      const zipBlob = await zip.generateAsync({ type: 'blob' });
      closeExportModal();
      fallbackDownload(zipBlob, fileName + '.zip', t('toast.pngMany', { n: sel.length }));
      dgTrameDone();
    }
  } catch (err) {
    console.error('[Export PNG]', err);
    showToast(t('msg.exportFailed'), { type: 'err' });
  } finally {
    goBtn.innerHTML = original;
    goBtn.removeAttribute('aria-busy');
    uiExportBusy(false);
  }
}

/* ============= LE KNEEBOARD DU FLIGHT CONFIGURATOR (lot mp-kneeboard) ============= */
/* Dans le shell : la fenêtre d'export offre « Kneeboard » (shell : MP_KB_TARGET, MP_KB_SEND) */
function kbShell() { try { return window.parent !== window && typeof window.parent.MP_KB_SEND === 'function'; } catch (e) { return false; } }
/* « Vers le kneeboard » : le Flight Configurator dit d'abord son groupe choisi (sans groupe, rien n'est envoyé) ; les pages choisies, rendues comme à l'export PNG, partent au groupe choisi */
async function executeKbSend(page) {
  if (!dgMeasurable()) { showToast(t('toast.noMeasure'), { type: 'err' }); return; }
  const sel = dgExportSel(page);
  if (!sel.length || !kbShell()) return;
  const goBtn = document.getElementById('export-png-go');
  const original = goBtn.innerHTML;
  goBtn.disabled = true;
  goBtn.setAttribute('aria-busy', 'true');
  uiExportBusy(true);
  try {
    const tg = await window.parent.MP_KB_TARGET();
    if (!tg || tg.err) { showToast(t(tg && tg.err === 'nogroup' ? 'toast.kb.nogroup' : 'msg.exportFailed'), { type: 'err' }); return; }
    const pages = [];
    for (let i = 0; i < sel.length; i++) {
      goBtn.textContent = t('ex.progress', { i: i + 1, n: sel.length });
      pages.push({ title: sel[i].cs.toUpperCase() + ' — ' + t('ex.page') + ' ' + sel[i].page + '/' + sel[i].pages, png: await renderPageToPng(sel[i].html) });
    }
    const r = await window.parent.MP_KB_SEND('dg', pages);
    if (!r || r.err) { showToast(t(r && r.err === 'nogroup' ? 'toast.kb.nogroup' : 'msg.exportFailed'), { type: 'err' }); return; }
    closeExportModal();
    showToast(t(r.n === 1 ? 'toast.kb.one' : 'toast.kb.many', { n: r.n, g: r.group }), { type: 'ok' });
  } catch (err) {
    console.error('[Kneeboard]', err);
    showToast(t('msg.exportFailed'), { type: 'err' });
  } finally {
    goBtn.innerHTML = original;
    goBtn.removeAttribute('aria-busy');
    uiExportBusy(false);
  }
}
/* La seule fonction que le shell appelle (MP_KB_TOOL) : elle liste les datacards ou rend leurs pages en PNG par le code de l'export (allExportPages, renderPageToPng), dans le mode affiché,
   sans marque de saisie ni signal d'heure (DGT.plain) ; une saisie ouverte se valide d'abord, comme à l'ouverture de l'export (dgeCommit). Une carte se retrouve par son gsId, ou par son rang (carte libre).
   req : { op: 'ready' } → vrai quand le plan se mesure ; { op: 'list' } → { mode, cards: [{ ref, gsId, cs, label, n }] } ;
   { op: 'red', items: [{ card, cs }] } → { red: [[noms]] } (dgRedNames, la question de l'export) ; { op: 'render', items: [{ card, cs, page }] } → { pngs: [Blob | null], res: [null | 'card' | 'page'] }.
   Le shell pose l'outil hors de l'écran le temps de l'appel. */
window.MP_KB_PAGES = async function (req) {
  const op = req && req.op;
  if (op === 'ready') return document.readyState === 'complete' && dgMeasurable();
  if (!dgMeasurable()) return { err: 'nothing' };
  dgeCommit();
  await dgArReady();
  const all = allExportPages(), items = req && Array.isArray(req.items) ? req.items : [];
  const csOf = c => str(c.flight.callsign).trim();
  const idxOf = it => (typeof it.card === 'string' ? doc.cards.findIndex(c => c.gsId === it.card) : (Number.isInteger(it.card) && doc.cards[it.card] ? it.card : -1));
  if (op === 'list') return { mode: dgMode(), cards: doc.cards.map((c, ci) => ({ ref: c.gsId ? c.gsId : ci, gsId: c.gsId || '', cs: csOf(c), label: csOf(c) || '#' + (ci + 1), n: all.filter(p => p.card === ci).length })) };
  if (op === 'red') return { red: items.map(it => { const ci = idxOf(it); return ci >= 0 ? dgRedNames([{ card: ci }]) : []; }) };
  if (op === 'render') {
    const pngs = [], res = [];
    for (const it of items) {
      const ci = idxOf(it), c = ci >= 0 ? doc.cards[ci] : null;
      if (!c || csOf(c) !== str(it.cs).trim()) { pngs.push(null); res.push('card'); continue; }
      const p = all.filter(x => x.card === ci)[Number(it.page) - 1];
      if (!p) { pngs.push(null); res.push('page'); continue; }
      pngs.push(await renderPageToPng(p.html));
      res.push(null);
    }
    return { pngs: pngs, res: res };
  }
  return null;
};

/* ============= EXPORT PDF : impression, une feuille A4 par page ============= */
function fillPrintRoot() {
  const root = document.getElementById('print-root'), only = DGX.print;
  root.innerHTML = allExportPages().filter((p, i) => !only || only.indexOf(i) >= 0).map(p => '<div class="dc-psheet" data-mode="' + dgMode() + '">' + p.html + '</div>').join('');
}
function clearPrintRoot() { document.getElementById('print-root').innerHTML = ''; DGX.print = null; }

/* ============= EXEMPLE ET RESET ============= */
/* Ce que « Remplacer » garde pour « Restaurer » : toutes les clés de contenu des outils du Flight Leader (GS_CONTENT_KEYS, bloc des groupes partagés) et l'état en mémoire */
function dgMem() { return { doc: clone(doc), curIdx: curIdx, u: Object.assign({}, dgU), n: Object.assign({}, dgN) }; }
function dgBack(m) {
  doc = m.doc; curIdx = m.curIdx;
  Object.assign(dgU, m.u); Object.assign(dgN, m.n);
  try { DG_DOC.raw = localStorage.getItem(KEY_STATE) || ''; } catch (e) { /* ignore */ }
  const ts = document.getElementById('theatre');
  if (ts && ts.value !== dgTheatre()) ts.value = dgTheatre();
  dgUnitsSync();
  gsApplyAll(true);
  renderAll();
}
/* « Tout effacer » : le même pour le Flight Configurator, le Route Planner et le Datacard Generator (gsClearAll, bloc des groupes partagés) ; toutes les datacards, libres et liées, partent ; le mode et le théâtre du document restent */
async function resetDoc() {
  if (!(await askConfirm({ title: t('ft.clear.title'), text: t('ft.clear.text'), verb: t('ft.clear.verb'), danger: true }))) return;
  clearTimeout(DG_DOC.timer); clearTimeout(dgStorage._h); clearTimeout(DG_RT.timer); DG_RT.timer = 0; DGG.pend = false;       /* une relecture en attente rendrait l'ancien état */
  const ok = gsClearAll();
  loadState();       /* le document sans carte : une carte vierge */
  setDoc(doc);
  if (ok) showToast(t('ft.clear.toast'), { type: 'ok' });
}

/* ============= CÂBLAGE ============= */
function bindEvents() {
  const ed = document.getElementById('editor');
  window.addEventListener('pagehide', () => { dgeCommit(); dgTypFlush(); });
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') dgTypFlush(); });
  if (typeof ResizeObserver === 'function') new ResizeObserver(es => { const r = es[es.length - 1].contentRect; if (!r.width || !r.height) dgTypFlush(); }).observe(document.documentElement);       /* le shell masque le module (display: none) : le document n'a plus de taille (la mesure de l'observateur, pas clientWidth, qui garde l'ancienne) */
  ed.addEventListener('input', onEditorInput);
  ed.addEventListener('keydown', onEditorKeyDown);
  ed.addEventListener('change', onEditorInput);
  ed.addEventListener('focusin', onEditorFocusIn);
  ed.addEventListener('focusout', onEditorFocusOut);
  ed.addEventListener('click', onEditorClick);
  /* « Reprendre de la mission d'HQ » suit la mission ouverte, remplacée ou retirée pendant que le module est affiché */
  window.addEventListener('storage', e => { if (e.key === ML_KEY || e.key === null) dgMaHqSync(); });
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') dgMaHqSync(); });
  peLockGuard(ed, el => el.matches('input[data-path$=".tos"]'));       /* le cadenas ne prend pas le focus du champ d'heure ouvert : sa saisie s'écrit à son geste (bloc commun, point_entry_block.py) */
  ed.addEventListener('toggle', e => {
    const d = e.target;
    if (d && d.matches && d.matches('details.ed-section')) dgFoldSync(d);
  }, true);
  DG_TABS.addEventListener('change', () => renderEditor());
  document.getElementById('pack-bar').addEventListener('click', onPackClick);
  document.getElementById('grp-backdrop').addEventListener('click', grpClose);
  document.getElementById('grp-modal').addEventListener('click', e => { const b = e.target.closest('[data-grp-act]'); if (b && !b.disabled) grpAct(b.dataset.grpAct); });
  document.getElementById('grp-modal').addEventListener('change', e => { const b = document.querySelector('#grp-actions [data-grp-act="attach"]'); if (b && e.target.name === 'grp-pick') b.disabled = false; });

  const fileLoad = document.getElementById('file-load');
  fileLoad.addEventListener('change', () => { if (fileLoad.files && fileLoad.files[0]) loadJsonFile(fileLoad.files[0]); });
  document.getElementById('btn-json-import').addEventListener('click', workOpen);
  document.getElementById('btn-json-export').addEventListener('click', workSave);
  /* Ctrl+S (Cmd+S) : le geste du bouton « Sauvegarder », sauf fenêtre ou menu ouvert */
  document.addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
      e.preventDefault();
      if (!uiModalsOpen().length && !MN.cur && !TBM.cur) workSave();
    }
  });
  document.getElementById('btn-print').addEventListener('click', () => openExportModal());
  document.getElementById('btn-reset').addEventListener('click', resetDoc);
  document.getElementById('theme-select').addEventListener('change', e => applyTheme(e.target.value, true));
  document.getElementById('theatre').addEventListener('change', e => dgSetTheatre(e.target.value));
  mnBind();
  document.getElementById('pack-bar').addEventListener('keydown', e => {
    const b = e.target.closest ? e.target.closest('#pk-pick, #pk-more') : null;
    if (b && e.key === 'ArrowDown' && !MN.cur) { e.preventDefault(); if (b.id === 'pk-pick') dgCardListOpen(b); else dgCardMoreOpen(b); }
  });
  document.getElementById('btn-lang').addEventListener('click', () => setLang(CURRENT_LANG === 'fr' ? 'en' : 'fr'));

  /* Export : la fenêtre est celle du bloc d'interface commun */
  uiExportBind('export-modal');

  /* Import depuis un briefing ou une route ; les groupes passent par la fenêtre d'import commune */
  document.getElementById('import-modal-backdrop').addEventListener('click', closeImportModal);
  document.getElementById('import-modal-close').addEventListener('click', closeImportModal);
  document.getElementById('bi-cancel').addEventListener('click', closeImportModal);
  document.getElementById('bi-go').addEventListener('click', runImport);
  document.getElementById('bi-list').addEventListener('change', biUpdateGo);
  document.getElementById('bi-src-current').addEventListener('change', () => { bi.src = 'current'; biRefresh(); });
  document.getElementById('bi-src-file').addEventListener('change', () => { bi.src = 'file'; biRefresh(); });
  document.getElementById('bi-part').addEventListener('click', e => { const b = e.target.closest ? e.target.closest('[data-bi-part]') : null; if (b && bi.work) { bi.part = b.getAttribute('data-bi-part'); biApplyPart(); } });
  const fb = document.getElementById('file-briefing');
  document.getElementById('bi-file-btn').addEventListener('click', () => { fb.value = ''; fb.click(); });
  fb.addEventListener('change', () => { if (fb.files && fb.files[0]) loadBriefingFile(fb.files[0]); });
  document.getElementById('bi-groups').addEventListener('click', () => { closeImportModal(); impOpen({ opener: document.getElementById('pk-imp-window') }); });

  /* Échap, croix et le piège du focus : le bloc d'interface commun (chaque fenêtre est une .ui-modal) */
  document.getElementById('grp-close').addEventListener('click', grpClose);

  document.querySelectorAll('#tab-bar button').forEach(b => b.addEventListener('click', () => setActiveTab(b.dataset.tab)));
  initScrollBar(document.querySelector('.toolbar'));

  /* Passage depuis le Route Planner (même origine : l'évènement vient d'un autre document) */
  window.addEventListener('storage', e => { if (e.key === KEY_THEATRE || e.key === KEY_UNITS || e.key === KEY_NAV) dgFollowDocNow(); if (e.key === KEY_THEATRE) dgFollowTheatre(); if (e.key === KEY_UNITS) dgFollowUnits(); if (e.key === KEY_NAV) dgFollowNav(); if (e.key === KEY_STATE) dgFollowDoc(); if (e.key === KEY_THEATRE || e.key === KEY_ROUTE || e.key === KEY_ROUTESET || e.key === KEY_NAV || e.key === null) dgRoutesChanged(); if (e.key === 'mission_snapshot_v1') { renderEditor(true); renderPreview(); } dgStorage(e); dcuMark(e.key); });
  window.addEventListener('focus', dgCatchUp);

  window.addEventListener('beforeprint', () => { dgeCommit(); fillPrintRoot(); });       /* une saisie sur la datacard en cours se valide avant l'impression */
  dgeBind();
  dgFullBind();       /* le bouton « Datacard sur toute la fenêtre » et Échap */
  window.addEventListener('afterprint', clearPrintRoot);
  let rz = null;
  window.addEventListener('resize', () => { clearTimeout(rz); rz = setTimeout(applyPreviewScale, 60); dgRelayout(); });
  if (window.ResizeObserver) new ResizeObserver(dgRelayout).observe(document.getElementById('measure-root'));       /* le cadre redevient visible dans le shell : l'aperçu se refait avec un plan mesuré */

  /* Le shell règle le thème en posant body[data-theme] : suivre sans réécrire la clé */
  new MutationObserver(() => {
    const sel = document.getElementById('theme-select');
    const cur = document.body.dataset.theme;
    if (sel && cur && sel.value !== cur && THEME_IDS.indexOf(cur) !== -1) sel.value = cur;
  }).observe(document.body, { attributes: true, attributeFilter: ['data-theme'] });
}

/* ============= LES MENUS : « Affichage », la liste des cartes et « … » (lot mp-ui-disposition) =============
   Même composant et même aspect que les listes de la barre (tbm-panel dsp-panel, dsp-opt) : un seul menu ouvert à la fois, avec les listes de la barre.
   Les unités viennent du menu « Unités » du lot mp-theatre-unique : trois rangées segmentées (Masse, Distance, Altitude) du menu « Affichage ». */
const MENU_TRIG = '.tbm-trigger, #btn-display, #pk-pick, #pk-more';
const MN = { cur: null, bound: false };
const DG_UN_SEGS = [
  { g: 'mass', l: 'f.mass', opts: [['kg', 'u.kg'], ['lb', 'u.lb']] },
  { g: 'distance', l: 'f.distance', opts: [['km', 'u.km'], ['nm', 'u.nm']] },
  { g: 'altitude', l: 'f.altitude', opts: [['m', 'u.m'], ['ft', 'u.ft']] }
];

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
  p.style.minWidth = Math.min(Math.max(m.list ? r.width : 240, 0), vw - 16) + 'px';
  p.style.top = top + 'px';
  p.style.maxHeight = Math.max(60, Math.min(0.8 * vh, 600, vh - top - 8)) + 'px';
  const w = p.getBoundingClientRect().width;
  let left = r.left;
  if (left + w > vw - 8) left = vw - 8 - w;
  if (left < 8) left = 8;
  p.style.left = left + 'px';
}

/* o : { items, choose } (une ligne par geste ; le menu se ferme avant choose) ou { build(ul), click(e), rows } (un panneau qui reste ouvert) ;
   items : { k, label, hint?, tag?, danger?, disabled?, title?, pack?, selected? } · { head } · { sep } ; o.list : une liste à choix unique (role listbox) */
function mnOpen(btn, id, label, o) {
  if (MN.cur) mnClose(false);
  if (TBM.cur) tbmClose(false);
  const ul = document.createElement('div');
  ul.className = 'tbm-panel dsp-panel mn-panel' + (o.list ? ' mn-list' : '');
  ul.id = id;
  ul.setAttribute('role', o.list ? 'listbox' : 'menu');
  ul.setAttribute('aria-label', label);
  ul.tabIndex = -1;
  if (o.build) o.build(ul);
  else o.items.forEach(it => {
    if (it.sep) { const sp = document.createElement('div'); sp.className = 'mn-sep'; sp.setAttribute('role', 'separator'); ul.appendChild(sp); return; }
    if (it.head) { const h = document.createElement('div'); h.className = 'tbm-head'; h.setAttribute('role', 'presentation'); h.textContent = it.head; ul.appendChild(h); return; }
    const row = document.createElement('div');
    row.className = 'tbm-opt dsp-opt mn-opt' + (it.danger ? ' mn-danger' : '');
    row.setAttribute('role', o.list ? 'option' : 'menuitem');
    if (o.list) row.setAttribute('aria-selected', it.selected ? 'true' : 'false');
    row.tabIndex = -1;
    row.setAttribute('data-k', it.k);
    if (it.pack) row.setAttribute('data-pack', it.k);
    if (it.disabled) row.setAttribute('aria-disabled', 'true');
    if (it.title) row.title = it.title;
    const txt = document.createElement('span');
    txt.className = 'tbm-txt';
    txt.textContent = it.label;
    row.appendChild(txt);
    if (it.tag) { const tg = document.createElement('span'); tg.className = 'cr-tag ' + it.tag[0]; tg.textContent = it.tag[1]; row.appendChild(tg); }
    if (it.hint) { const h = document.createElement('span'); h.className = 'ui-note mn-hint'; h.textContent = it.hint; row.appendChild(h); }
    ul.appendChild(row);
  });
  document.body.appendChild(ul);
  const m = { btn: btn, panel: ul, x0: 0, y0: 0, list: !!o.list, rows: o.rows || '.mn-opt:not([aria-disabled="true"])' };
  MN.cur = m;
  ul.addEventListener('click', e => {
    if (o.click) { o.click(e); return; }
    const row = e.target.closest ? e.target.closest('.mn-opt') : null;
    if (!row || row.getAttribute('aria-disabled') === 'true') return;
    const k = row.getAttribute('data-k');
    mnClose(false);
    btn.focus({ preventScroll: true });      /* la fenêtre ou la question qui s'ouvre rend le focus au bouton du menu */
    o.choose(k, btn);
  });
  ul.addEventListener('keydown', mnKey);
  btn.classList.add('dsp-open');
  btn.setAttribute('aria-expanded', 'true');
  btn.setAttribute('aria-controls', id);
  mnPlace(m);
  const cur = ul.querySelector('[aria-selected="true"]');
  (cur || ul).focus({ preventScroll: true });
  if (cur) cur.scrollIntoView({ block: 'nearest' });
}

function mnKey(e) {
  const m = MN.cur;
  if (!m) return;
  const rows = Array.prototype.slice.call(m.panel.querySelectorAll(m.rows));
  const cur = rows.indexOf(document.activeElement);
  const go = k => { if (rows[k]) { rows[k].focus({ preventScroll: true }); rows[k].scrollIntoView({ block: 'nearest' }); } };
  const k = e.key;
  if (k === 'ArrowDown' || (k === 'ArrowRight' && cur >= 0 && !rows[cur].classList.contains('mn-opt'))) { e.preventDefault(); go(cur < 0 ? 0 : Math.min(rows.length - 1, cur + 1)); }
  else if (k === 'ArrowUp' || (k === 'ArrowLeft' && cur >= 0 && !rows[cur].classList.contains('mn-opt'))) { e.preventDefault(); go(cur < 0 ? rows.length - 1 : Math.max(0, cur - 1)); }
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

function mnToggle(btn, open) {
  if (MN.cur && MN.cur.btn === btn) { mnClose(false); return; }
  open();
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
  const arrow = (id, fn) => document.getElementById(id).addEventListener('keydown', e => { if (e.key === 'ArrowDown' && !MN.cur) { e.preventDefault(); fn(e.currentTarget); } });
  const dsp = document.getElementById('btn-display');
  dsp.addEventListener('click', () => mnToggle(dsp, () => dgDisplayOpen(dsp)));
  arrow('btn-display', dgDisplayOpen);
}

/* ----- « Affichage ▾ » : Datacard Jour · Nuit, puis les unités ----- */
function dgDispMark(b, on) { b.classList.toggle('on', on); b.setAttribute('aria-checked', on ? 'true' : 'false'); b.setAttribute('aria-pressed', on ? 'true' : 'false'); }

/* Le point ambre : Nuit, ou des unités autres que kg, km et m ; le panneau ouvert suit */
function dgDispSync() {
  const dot = document.getElementById('dsp-dot');
  if (dot) dot.hidden = !(dgMode() !== dgThemeMode() || Object.keys(UNITS_DEFAULT).some(k => dgU[k] !== UNITS_DEFAULT[k]));
  const m = MN.cur;
  if (!m || m.btn.id !== 'btn-display') return;
  m.panel.querySelectorAll('[data-mode]').forEach(b => dgDispMark(b, b.getAttribute('data-mode') === dgMode()));
  m.panel.querySelectorAll('[data-un]').forEach(b => dgDispMark(b, dgU[b.getAttribute('data-g')] === b.getAttribute('data-un')));
}

function dgDisplayBuild(ul) {
  const head = txt => { const h = document.createElement('div'); h.className = 'tbm-head'; h.setAttribute('role', 'presentation'); h.textContent = txt; ul.appendChild(h); };
  const seg = (label, btns) => {
    const sg = document.createElement('span');
    sg.className = 'dsp-seg';
    sg.setAttribute('role', 'radiogroup');
    sg.setAttribute('aria-label', label);
    btns.forEach(o => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'tb-btn';
      b.setAttribute('role', 'radio');
      Object.keys(o.attrs).forEach(k => b.setAttribute(k, o.attrs[k]));
      b.tabIndex = -1;
      b.textContent = o.text;
      sg.appendChild(b);
    });
    return sg;
  };
  head(t('dsp.g.card'));
  const cd = document.createElement('div');
  cd.className = 'dsp-block';
  cd.appendChild(seg(t('dsp.g.card'), [{ text: t('tb.mode.day'), attrs: { 'data-mode': 'day' } }, { text: t('tb.mode.night'), attrs: { 'data-mode': 'night' } }]));
  ul.appendChild(cd);
  head(t('tb.units'));
  DG_UN_SEGS.forEach(u => {
    const row = document.createElement('div');
    row.className = 'dsp-urow';
    const lb = document.createElement('span');
    lb.className = 'ui-lbl';
    lb.textContent = t(u.l);
    row.appendChild(lb);
    row.appendChild(seg(t(u.l), u.opts.map(o => ({ text: t(o[1]), attrs: { 'data-un': o[0], 'data-g': u.g } }))));
    ul.appendChild(row);
  });
}

function dgDisplayOpen(btn) {
  mnOpen(btn, 'dsp-panel', t('tb.display'), {
    build: dgDisplayBuild,
    rows: '.dsp-seg .tb-btn',
    click: e => {
      const md = e.target.closest ? e.target.closest('[data-mode]') : null;
      if (md) { setMode(md.getAttribute('data-mode')); return; }
      const us = e.target.closest ? e.target.closest('[data-un]') : null;
      if (us) unChoose(us.getAttribute('data-g'), us.getAttribute('data-un'));
    }
  });
  dgDispSync();
}

/* Une rangée règle l'unité de son groupe (le panneau reste ouvert) */
function unChoose(g, k) {
  const u = { mass: dgU.mass, distance: dgU.distance, altitude: dgU.altitude };
  if (!(g in u)) return;
  u[g] = k;
  dgUnitsSet(u);
}
/* Les unités ont changé (ou sont posées) : le point ambre et le panneau ouvert */
function dgUnitsSync() { dgDispSync(); }

/* ----- Les imports (lot mp-lde-fichiers) : « Ouvrir… » de la barre ne fait plus que le travail entier ; des datacards d'un fichier (le sélecteur), un briefing, une route, HQ ou un paquet (la fenêtre d'import),
   dans la boîte « Importer » sous la ligne de sélection des cartes ----- */

/* ----- La ligne de sélection des cartes : « NOM ▾ », « + », « … » ----- */
/* Le nom de chaque carte tel qu'on le lit : deux cartes de même nom s'affichent « CAESAR » puis « CAESAR · 2 » (l'affichage seul : la carte garde son nom) */
function dgCardLabels() {
  /* le premier de chaque nom garde son nom ; les suivants prennent le premier suffixe « · k » libre, quel que soit leur rang (noms enregistrés inchangés) */
  const names = doc.cards.map((x, i) => dgCardName(x, i)), used = {}, first = [];
  names.forEach((n, i) => { if (!used[n]) { used[n] = true; first[i] = true; } });
  return names.map((n, i) => {
    if (first[i]) return n;
    let k = 2, out = n + ' · ' + k;
    while (used[out]) { k++; out = n + ' · ' + k; }
    used[out] = true;
    return out;
  });
}
function dgCardTag(x) { return x.gsId ? ['linked', 'pack.tag.linked'] : (x.gsGone ? ['gone', 'pack.tag.gone'] : ['free', 'pack.tag.free']); }

function dgCardListOpen(btn) {
  const names = dgCardLabels(), items = [];
  const grp = (head, pick) => {
    const cs = doc.cards.map((x, i) => i).filter(i => pick(doc.cards[i]));
    if (!cs.length) return;
    items.push({ head: head });
    cs.forEach(i => { const x = doc.cards[i]; items.push({ k: String(i), label: names[i], hint: cardSummary(x), selected: i === curIdx, tag: x.gsGone ? [dgCardTag(x)[0], t(dgCardTag(x)[1])] : null }); });
  };
  grp(t('pack.group.linked'), x => !!x.gsId);
  grp(t('pack.group.free'), x => !x.gsId);
  mnOpen(btn, 'pk-list', packTitle(), { items: items, list: true, choose: k => { curIdx = parseInt(k, 10); renderAll(); } });
}

function dgCardMoreOpen(btn) {
  const linked = !!curCard().gsId;
  const items = [{ k: 'newfree', label: t('pack.newfree'), pack: true }];
  if (!linked) items.push({ k: 'attach', label: t('pack.attach'), pack: true });
  items.push({ k: 'impgroups', label: t('pack.impgroups'), pack: true });
  const nRoutes = biReadRouteSet().length;       /* les routes du Route Planner au théâtre commun, qui portent un point au moins */
  items.push({ k: 'allroutes', label: t('pack.allroutes'), pack: true, disabled: nRoutes < 2, title: nRoutes < 2 ? t('pack.allroutes.off') : '' });
  items.push({ k: 'dup', label: t('pack.dup'), pack: true, disabled: linked, title: linked ? t('pack.dup.linked') : '' });
  items.push({ sep: true });
  items.push({ k: 'del', label: t('pack.del'), pack: true, danger: true });
  mnOpen(btn, 'pk-more-list', t('pack.more'), { items: items, choose: (k, b) => packAct(k, b) });
}

/* Les inscrits de la mission (bloc commun inscrits_block.py) : le champ du pilote de chaque unité de la carte à l'écran ; un nom placé ailleurs dit son unité, ou le nom du groupe de l'autre carte */
function dgInsFields() {
  const c = curCard();
  if (!c) return [];
  return Array.from(document.querySelectorAll('#ed-sections input[data-path^="crew."][data-path$=".pilot"]')).map(input => {
    const i = parseInt(input.dataset.path.split('.')[1], 10);
    return { input: input, index: i, label: t('cr.unit', { n: i + 1 }), place: insT('unit', i + 1), type: c.crew[i] ? str(c.crew[i].type) : '' };
  });
}
function dgInsPlaces(f) {
  const out = [];
  curCard().crew.forEach((r, i) => { if (i !== f.index) out.push({ value: str(r.pilot), place: insT('unit', i + 1) }); });
  doc.cards.forEach((x, k) => { if (k !== curIdx) x.crew.forEach(r => out.push({ value: str(r.pilot), place: dgCardName(x, k) })); });
  return out;
}

/* ============= DÉMARRAGE ============= */
@@TBM_JS@@
@@INSCRITS_BLOCK@@

/* Le toast se pose au-dessus de la barre d'onglets du bas : toastPlace() et initToastPlace(), dans le bloc d'interface commun (ui_block.py) */

/* Ce que l'outil a vu la dernière fois de chaque clé que les autres outils changent (le texte stocké) : sans lui, un évènement « storage » qui n'arrive pas (le navigateur ne le livre pas toujours à un cadre du shell) ne laisserait pas voir qu'elle a changé */
const DCU = { ready: false, routes: null, snap: null, set: null };
function dcuGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
function dcuRoutes() { return [KEY_THEATRE, KEY_ROUTE, KEY_ROUTESET, KEY_NAV].map(dcuGet).join('\u0000'); }
function dcuMark(key) {
  if (key === null || key === KEY_THEATRE || key === KEY_ROUTE || key === KEY_ROUTESET || key === KEY_NAV) DCU.routes = dcuRoutes();
  if (key === null || key === 'mission_snapshot_v1') DCU.snap = dcuGet('mission_snapshot_v1');
  if (key === null || key === KEY_FLIGHT_SET) DCU.set = dcuGet(KEY_FLIGHT_SET);
}
/* Retour dans l'outil (le shell le réaffiche, ou sa fenêtre reçoit le focus) : il rejoue, dans l'ordre de l'écouteur « storage », ce qu'un évènement perdu aurait fait ; sans changement, rien n'est écrit */
function dgCatchUp() {
  if (!DCU.ready) return;
  dgFollowDocNow();
  dgFollowTheatre();
  dgFollowUnits();
  dgFollowNav();
  const r = dcuRoutes(), sn = dcuGet('mission_snapshot_v1'), fs = dcuGet(KEY_FLIGHT_SET);
  const rc = r !== DCU.routes, sc = sn !== DCU.snap, fc = fs !== DCU.set;
  DCU.routes = r; DCU.snap = sn; DCU.set = fs;
  if (rc) dgRoutesChanged();
  if (sc) { renderEditor(true); renderPreview(); }
  if (fc) dgStorage({ key: KEY_FLIGHT_SET });
}
function mpOnShow() { dgCatchUp(); insLoad(); }       /* le shell l'appelle à chaque réaffichage du cadre ; les inscrits sont relus : un évènement « storage » manqué se rattrape */

function init() {
  initLang();
  applyTheme(loadTheme(), false);
  applyI18nStatic();
  updateFlagButton();
  TBM.cfg = { others: () => mnClose(false), trig: MENU_TRIG, short: (sel, o) => sel.id === 'theatre' && uiBarCompact() ? (TH_SHORT[CURRENT_LANG] || {})[o.value] : '' };       /* ce que ce module ajoute à la liste commune */
  initToolbarMenus([['theme-select', () => t('tb.theme.tip')]]);   /* les listes de la barre au thème de l'interface */
  initFormMenus(sel => { const f = sel.closest('.ed-field, .metar-field'), l = f && f.querySelector('label'); return l ? l.textContent.trim() : (sel.getAttribute('aria-label') || ''); });   /* les listes des formulaires */
  impSetup({ lang: () => CURRENT_LANG, onImported: dgImported, toast: msg => showToast('\u26a0 ' + msg, { type: 'err' }) });      /* la fenêtre d'import commune : elle écrit dans la fiche, les cartes suivent */
  gsMigrate(dgPackFn);
  loadState();
  { const k = dgReadUnitsKey(); dgUnitsSet(k || doc.cards[0].units, !!k); }       /* la clé fait foi ; absente, la première carte du document la pose */
  { const k = dgReadNavKey(); dgNavSet(k || dgStateNav() || dgNavOfCard(doc.cards[0]), !!k); }       /* les réglages de cap de la mission : la clé fait foi ; absente, la première carte du document la pose */
  const th0 = doc.theatre;
  { const k = dgReadTheatreKey(); if (k) doc.theatre = k; }       /* le théâtre que le Route Planner a écrit : le dernier changement gagne */
  dgFillTheatre();
  initToolbarMenus([['theatre', () => t('tb.theatre'), undefined, true]]);       /* la liste du théâtre, comme au Route Planner */
  gsApplyAll(true);
  const synced = dgSyncRoutes();
  if (doc.theatre !== th0 || synced) persistState(); else persistStateIfChanged();       /* le document tel qu'il se lit maintenant (migration d'une carte d'avant le lot comprise) est gardé, une fois */       /* un théâtre pris (clé partagée, fiche ou route) est gardé */
  bindEvents();
  initToastPlace();
  dgArWatch();
  colsInit({ app: document.getElementById('app'), left: document.getElementById('editor'), right: document.getElementById('preview-wrap'), key: 'dg_cols_v1', def: 460, onWidth: dgColsWidth });       /* la poignée entre l'éditeur et l'aperçu (bloc commun cols_block.py) : l'échelle de l'aperçu suit la place */
  setActiveTab(TAB_IDS[0]);
  renderAll();
  /* Salle des cartes et Archives : un changement de thème qui touche l'un de ces quatre thèmes refait les titres du panneau, le mode par défaut de la page et sa structure. Le shell pose l'attribut lui-même, sans passer par applyTheme. */
  uiThemeWatch((now, was) => {
    if (!/^(cartes|archives)-/.test(now) && !/^(cartes|archives)-/.test(was)) return;
    dgTitlesSync();
    dgArBoxes();
    renderPreview();
    dgDispSync();
    dgArReady().then(ok => { if (ok) renderPreview(); });
  });
  /* Une police d'Archives arrivée après coup (le shell la pose après le démarrage de l'outil) : le découpage se refait */
  if (document.fonts && document.fonts.addEventListener) document.fonts.addEventListener('loadingdone', e => {
    if (uiArchives() && Array.from(e.fontfaces || []).some(f => /Courier Prime|Big Shoulders/.test(f.family))) { layoutCache.clear(); renderPreview(); }
  });
  insSetup({ lang: () => CURRENT_LANG, root: document.getElementById('ed-sections'), fields: dgInsFields, places: dgInsPlaces });       /* les inscrits de la mission de la Ready Room, au champ du pilote */
  dcuMark(null); DCU.ready = true;
  mlSetup({ lang: () => CURRENT_LANG, read: dgMissionLine, theatreName: id => DG_THEATRES.indexOf(id) >= 0 ? t('th.' + id) : String(id), importDetail: true });       /* la ligne de la mission d'HQ (bloc commun) : ce que le module en prend */
  /* Les polices embarquées mesurent autrement que les polices de repli : refaire le découpage une fois chargées. */
  if (document.fonts && document.fonts.load) {
    Promise.all([
      document.fonts.load("500 20px 'Oswald'"),
      document.fonts.load("700 20px 'Stardos Stencil'"),
      document.fonts.load("400 20px 'Roboto Mono'"),
      document.fonts.load("600 20px 'Barlow Condensed'"),       /* Salle des cartes : la datacard et son panneau */
      document.fonts.load("400 20px 'B612'"),
      document.fonts.load("700 20px 'B612'"),
      document.fonts.load("400 20px 'B612 Mono'")
    ]).then(() => document.fonts.ready).then(() => { layoutCache.clear(); renderPreview(); }).catch(() => {});
  }
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
else init();

"""


# ============================================================
# ASSEMBLAGE
# ============================================================
def build():
    _wn, _pyl, _lim, _mas = dg_tables()
    js = JS.replace('@@DG_TAB_SECTIONS@@', json.dumps(dict(TAB_SECTIONS), separators=(',', ':'))).replace('@@WEAPON_NAMES@@', _wn).replace('@@AIRCRAFT_PYLONS@@', _pyl).replace('@@AIRCRAFT_LIMITS@@', _lim).replace('@@AIRCRAFT_MASSES@@', _mas)
    js = js.replace('@@PAYLOAD_BLOCK@@\n', build_payload_block()).replace('@@AIRCRAFT_TYPES_BLOCK@@\n', build_aircraft_types_block()).replace('@@IMPORT_BLOCK@@\n', build_work_part_block() + build_import_block() + build_mission_line_block()).replace('@@MESSAGES_BLOCK@@\n', build_messages_block() + build_ui_block() + build_cols_block() + build_pe_block() + build_az_block()).replace('@@TBM_JS@@\n', build_tbm_block()).replace('@@INSCRITS_BLOCK@@\n', build_inscrits_block()).replace('@@METAR_BLOCK@@\n', build_metar_block())
    _facts = airfield_facts()
    facts_js = json.dumps(_facts, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    js = js.replace('__AIRFIELD_FACTS__', facts_js)
    icao_js = json.dumps(airfield_icao(_facts), ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    js = js.replace('__AIRFIELD_ICAO__', icao_js)
    beacons_js = json.dumps(airfield_beacons(_facts), ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    js = js.replace('__AIRFIELD_BEACONS__', beacons_js)
    js = js.replace('@@ROUTE_PACK_BLOCK@@\n', build_route_pack_block()).replace('@@ROUTE_THEATRE_BLOCK@@\n', build_route_theatre_block()).replace('@@GROUP_STORE_BLOCK@@\n', build_group_store_block()).replace('@@AIRFIELDS_BLOCK@@\n', build_airfields_block()).replace('@@ROUTE_WRITE_BLOCK@@\n', build_route_write_block()).replace('@@ROUTE_TIMING_BLOCK@@\n', build_route_timing_block())
    js = js.replace('@@MAGVAR_BLOCK@@\n', build_magvar_block()).replace('@@RADIO_BLOCK@@\n', build_radio_block()).replace('@@RADIO_BANDS_BLOCK@@\n', build_radio_bands_block()).replace('@@PROJECTION_BLOCK@@\n', build_projection_block()).replace('@@DISS_BLOCK@@\n', build_diss_block())
    html = HTML.replace('<body data-theme="cw-nato">\n', '<body data-theme="cw-nato">\n' + SHELL_ONLY_TAG, 1)
    html = brand_tab_icons(html)
    html = add_tab_bar_icons(html, 'dg')
    html = html.replace('__CSS__', CSS.replace('@@MESSAGES_CSS@@\n', build_messages_css() + build_ui_css()).replace('@@TBM_CSS@@\n', build_tbm_css()).replace('@@METAR_CSS@@\n', build_metar_css()) + build_import_css() + build_mission_line_css() + build_cols_css() + build_pe_css() + CONTRAST_CSS + build_charte_css() + cartes_panel_css() + CARTES_DG_CSS + ARCHIVES_DG_CSS + archives_form_css('#editor', propre=ARCHIVES_DG_FORM_CSS, empilee=True) + build_inscrits_css() + build_az_css())
    html = html.replace('@@IMPORT_HTML@@\n', build_import_html())
    html = html.replace('__LIB_HTML2CANVAS__', A['lib_html2canvas'])
    html = html.replace('__LIB_JSZIP__', A['lib_jszip'])
    html = html.replace('__APP_JS__', js)

    ui_verify(html)
    ui_verify_bar(html)
    cols_verify(html)
    pe_verify(html)
    metar_verify(html)
    diss_verify(js, 'Datacard Generator')
    if not re.search(r"const NAV_MODES = \['course', 'diss', ", js) or len(re.findall(r"'nav\.mode\.diss': '", js)) != 2 or len(re.findall(r"'dc\.b\.nav\.diss\.mag0': '", js)) != 2 or not re.search(r"diss:   \[50, 0, 72, 80, 136, 120, 84, 90, 100\]", js):
        raise SystemExit("[ERREUR] Datacard Generator : l'affichage « Cap / distance + DISS » (mode, libellés FR et EN, colonnes) n'est pas complet")
    print("[OK] Datacard Generator : affichage « Cap / distance + DISS » (mode 'diss', libellés FR et EN, colonnes 50·nom (le reste)·72·80·136·120·84·90·100)")
    mission_line_verify(html, 'dgMissionLine', 'dgNavYear(', 1)
    inscrits_verify(html)
    az_verify(html)
    # Contrôles de construction
    pt, it = re.search(r"const PAYLOAD_TYPES = \[(.*?)\];", build_payload_block()), re.search(r"const IMP_TYPES = \[(.*?)\];", build_import_block())
    if not (pt and it and pt.group(1) == it.group(1)):
        raise SystemExit("[ERREUR] Les types du bloc d'import ne sont pas ceux de PAYLOAD_TYPES")
    if build_work_part_block() + build_import_block() not in js:
        raise SystemExit("[ERREUR] Datacard Generator : le bloc de lecture d'une sauvegarde et le bloc d'import ne sont pas embarqués tels quels")
    if build_aircraft_types_block() not in js or 'const GAME_AIRCRAFT_TYPES' not in js:
        raise SystemExit("[ERREUR] Le bloc des types d'appareils du jeu n'est pas embarqué tel quel")
    if 'data-dg-type="\' + i + \'" data-search data-search-empty="\' + esc(t(\'u.type.none\'))' not in js or '<option value="__other__" data-keep>' not in js:
        raise SystemExit("[ERREUR] Le type d'une ligne d'équipage de la carte libre n'a pas sa recherche (data-search, data-search-empty) ou son « Autre type (mod)… » n'est pas en data-keep")
    print("[OK] Datacard Generator : le type d'une ligne d'équipage de la carte libre se cherche (« Autre type (mod)… » reste)")
    left = re.findall(r'__[A-Z0-9_]{4,}__', re.sub(r'<script>.*?</script>', '', html, flags=re.S)[:])
    left = [x for x in left if x not in ('__proto__',)]
    if left:
        raise SystemExit(f"[ERREUR] Marqueurs non remplacés : {sorted(set(left))}")
    if re.search(r'<script[^>]+src=', html, re.I):
        raise SystemExit("[ERREUR] Une balise <script src> subsiste : le fichier doit rester autonome")
    if re.search(r'<link[^>]+rel=["\']?stylesheet', html, re.I):
        raise SystemExit("[ERREUR] Une feuille de style externe subsiste")

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, 'w', encoding='utf-8', newline='\n') as f:
        f.write(html)

    # Syntaxe du script applicatif, si node est disponible
    node = shutil.which('node')
    if node:
        tmp = OUT_PATH + '.check.js'
        try:
            with open(tmp, 'w', encoding='utf-8') as f:
                f.write(js)
            r = subprocess.run([node, '--check', tmp], capture_output=True, text=True)
            if r.returncode != 0:
                raise SystemExit("[ERREUR] Syntaxe JS invalide :\n" + r.stderr)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
    size = os.path.getsize(OUT_PATH)
    print(f"[OK] {os.path.relpath(OUT_PATH, HERE)} — {size / 1024:.0f} Ko — v{SUITE_VERSION}")


if __name__ == '__main__':
    build()
