#!/usr/bin/env python3
"""Build the Flight Configurator HTML module : un vol (identité, radios, emport, livrée, route choisie au Route Planner ; un type par unité) exporté en paquet `dcs-flight-package-v2`.

Produit dist/dcs_flight_configurator.html (fichier autonome, hors-ligne, aucune requête réseau).
Usage : python3 -B build_flight_configurator.py

Blocs partagés insérés tels quels (identiques à l'octet dans les modules qui les utilisent) :
  radio_block.py    — noms des postes radio et numéros de canal du cockpit
  radio_bands_block.py — la bande de chaque poste (règle de Mission Tools) et les postes que la mission ne pré-règle pas (le poste HF des deux hélicoptères) ; le Datacard Generator, HQ et le Route Planner l'emploient aussi
  payload_block.py  — lecture d'un .lua de presets, pylônes et armes permis, `payload` d'un .miz ; il lit les constantes WEAPON_NAMES,
                      AIRCRAFT_PYLONS et AIRCRAFT_LIMITS, qui sont celles du Loadout Editor de Mission Tools
  payload_rules_block.py — les règles d'emport du Loadout Editor, recopiées au caractère (portes, incompatibilités, exigences, plafond de leurres et de paillettes) ;
                      il lit AIRCRAFT_PYLONS et PAYLOAD_GAME_RULES. Le Flight Configurator seul le reçoit.
  group_store_block.py — la fiche des groupes partagée avec le Route Planner (flight_set_v1) : lecture, écriture groupe par groupe, migration
  route_write_block.py — l'écriture d'une route, celle du Route Planner et du Datacard Generator : choisir une base y pose le départ de la route du groupe
  route_timing_block.py — les heures d'une route : à cette écriture, les vitesses déduites de deux heures sont refaites (rtmSettle), comme au Route Planner
  import_block.py   — la fenêtre d'import commune au Route Planner (HQ, briefing en cours, fichier) : lit les sources et écrit dans la fiche ; le module en reçoit un rappel
  magvar_block.py, projection_block.py, route_pack_block.py — la déclinaison magnétique, les projections des théâtres de DCS (llToDcs, dcsToLl) et
                      packPoint (le point d'un paquet, le même texte qu'au Route Planner) : le bloc Route en tire les caps magnétiques, le croquis et les points
  bloc de coordonnées de navigation (COORD_BLOCK ci-dessous) — recopié octet pour octet du Route Planner et du Datacard Generator (empreinte COORD_SHA16) : legCalc, fmtHdg, parseDecl

Tables (data/, copiées à l'octet de Mission Tools ; pydcs 1.0.0, LGPL-3.0 ; les dessins de views/ sont de Goldwolf, hors licence du dépôt) :
elles sont recopiées dans la page entre des marqueurs `/* NOM:BEGIN */` et `/* NOM:END */`, et le build s'arrête si une copie diffère de son fichier.
"""

import hashlib
import json
import os
import re
import subprocess
import sys

from group_store_block import build_block as build_group_store_block
from route_write_block import build_block as build_route_write_block
from route_timing_block import build_block as build_route_timing_block
from public_host_block import build_block as build_public_host_block
from import_block import build_block as build_import_block, build_css as build_import_css, build_html as build_import_html
from work_part_block import build_block as build_work_part_block
from credits_block import build_block as build_credits_block, verify as credits_verify
from messages_block import build_block as build_messages_block, build_css as build_messages_css
from mission_line_block import build_block as build_mission_line_block, build_css as build_mission_line_css, verify as mission_line_verify
from charts_pick_block import build_block as build_charts_pick_block, build_css as build_charts_pick_css, verify as charts_pick_verify
from ui_block import build_tbm_css, build_tbm_block, build_block as build_ui_block, build_css as build_ui_css, build_charte_css, cartes_panel_css, cartes_doc_css, archives_de, archives_form_css, verify as ui_verify, verify_bar as ui_verify_bar, fingerprint as ui_fingerprint
from shell_only_block import build_block as build_shell_only_block
from brand_block import add_tab_icons as brand_tab_icons
from suite_file_block import build_presets_merge
# La garde du module seul : premier élément du <body> (build_mission_plan.py la vérifie dans le dist/)
SHELL_ONLY_TAG = '<script data-lang-key="lang_v1">\n' + build_shell_only_block() + '</script>\n'

CONTRAST_CSS = r"""
/* MP-20 begin */
/* Contrastes (texte sous 18 px, 4,5 : 1 au moins) : couleur du texte seule, la palette commune ne bouge pas. */
:where(body[data-theme="cw-soviet"]) .cmp-credit { color: #808c72; }
:where(body[data-theme="modern-east"]) .cmp-credit { color: #858b74; }
/* MP-20 end */
"""
from magvar_block import build_block as build_magvar_block
from payload_block import build_block as build_payload_block
from aircraft_types_block import build_block as build_aircraft_types_block
from payload_rules_block import build_block as build_payload_rules_block, NAMES as PAYLOAD_RULES_NAMES
from projection_block import build_block as build_projection_block
from radio_bands_block import build_block as build_radio_bands_block
from radio_block import build_block as build_radio_block
from route_pack_block import build_block as build_route_pack_block
from route_theatre_block import build_block as build_route_theatre_block

HERE = os.path.dirname(os.path.abspath(__file__))

with open(os.path.join(HERE, 'assets.json')) as _f:
    A = json.load(_f)

# Le bloc de coordonnées de navigation, recopié OCTET POUR OCTET du Route Planner (qui le tient du Datacard Generator) : de « const NAV_R_KM » à « /* Nombre lisible d'un champ Cap » exclu,
# puis la fonction readNum. Le module n'en emploie que legCalc, fmtHdg et parseDecl ; l'empreinte (sha256, 16) est celle des trois pages, vérifiée par check().
# Il lit pad2, qui n'est pas dans le bloc : la page la pose avant lui, au même texte que le Route Planner et le Datacard Generator.
COORD_SHA16 = 'd7a32324179cee24'
PAD2_JS = "function pad2(n) { return String(n).padStart(2, '0'); }\n"
COORD_BLOCK = r"""const NAV_R_KM = 6371.0088;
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

# Les tables : (nom de la constante, fichier de data/)
TABLES = [('WEAPON_NAMES', 'weapon_names.json'), ('AIRCRAFT_LIMITS', 'aircraft_limits.json'),
          ('AIRCRAFT_PYLONS', 'aircraft_pylons.json'), ('AIRCRAFT_VIEWS', 'aircraft_views.json'), ('LIVERIES_DEFAULT', 'liveries_default.json'),
          ('AIRCRAFT_MASSES', 'aircraft_masses.json'), ('PAYLOAD_GAME_RULES', 'loadout_rules.json'), ('PARKINGS', 'parkings.json'), ('SHIPS', 'ships.json'),
          ('WEAPON_CATEGORIES', 'weapon_categories.json')]

# ---------- Textes (FR et EN : le build vérifie la parité et que chaque clé sert) ----------
I18N_FR = {
    'ui.cancel': 'Annuler',
    'f.search': 'Rechercher…',
    'ui.close': 'Fermer',
    'ui.restore': 'Restaurer',
    'ui.restore.refused': 'Restauration impossible : les données ont changé depuis.',
    'ui.foldall': 'Tout replier',
    'ui.unfoldall': 'Tout déplier',
    'ui.more': 'Autres commandes',
    'ui.more.lang': 'Langue',
    'ui.fmt': 'Format',
    'ui.pages': 'Pages',
    'ui.fname': 'Nom du fichier',
    'ui.export': 'Exporter',
    'toolbar.subtitle': 'PAQUET DE VOL',
    'app.short': 'F·C',
    'toolbar.theme.tooltip': 'Thème graphique',
    'toolbar.lang.tooltip': 'Passer en anglais',

    'theme.cw-nato': 'Cold War OTAN',
    'theme.cw-soviet': 'Cold War soviétique',
    'theme.modern-nato': 'OTAN moderne',
    'theme.modern-east': "Bloc de l’Est moderne",
    'theme.cartes-nuit': "Salle des cartes · nuit",
    'theme.cartes-jour': "Salle des cartes · jour",
    'theme.archives-jour': "Archives · jour",
    'theme.archives-nuit': "Archives · nuit",

    'tb.display': 'Affichage',
    'tb.display.tip': 'Unités d\'affichage',
    'tb.units': 'Unités',
    'f.mass': 'Masse',
    'f.distance': 'Distance',
    'u.kg': 'kg',
    'u.lb': 'lb',
    'u.km': 'km',
    'u.nm': 'NM',
    'tb.open': 'Ouvrir…',
    'tb.open.tip': 'Ouvrir un travail de Mission Plan (JSON)',
    'work.save.tip': 'Sauvegarder tout le travail de Mission Plan (JSON)',
    'tb.save': 'Sauvegarder',
    'hint.default': 'par défaut : {0}',
    'hint.freq': 'fréquence',
    'fx.title': 'Importer',
    'fx.groups': 'Importer des groupes…',
    'fx.groups.n': 'De HQ, du briefing, d’un paquet de vol ou d’une sauvegarde du travail. Chaque groupe choisi s’ajoute ou met à jour le sien.',
    'tb.export': 'Remettre',
    'tb.export.tip': 'Remettre le vol au Mission Commander',
    'tb.clear': 'Effacer',
    'tb.clear.tip': 'Tout effacer…',

    'bar.ok': 'Prêt à exporter : {0}',
    'bar.clamped': '{0} réglage(s) d’emport ramené(s) à la limite ou aux valeurs par défaut de l’appareil.',
    'bar.noroute': '{0} : sans route, HQ ne pourra pas créer ce vol s’il manque à la mission',
    'bar.nostand': '{0} : {1} sans place, HQ prendra une place libre',
    'fp.base': 'Base de départ',
    'fp.base.none': 'Aucune (1er point)',
    'fp.base.fields': 'Aérodromes',
    'fp.base.helos': 'Porte-hélicoptères',
    'fp.base.carriers': 'Porte-avions',
    'fp.base.pads': 'Plateformes',
    'fp.base.opt': '{0} · {1} km',
    'fp.base.nores': 'Aucune base de ce nom',
    'fp.follow.base': '{0} : base de départ {1}, comme sa route',
    'fp.follow.none': '{0} : plus de base, départ au sol ; sa route part loin d’un aérodrome',
    'fp.gap': 'La route part de {0}, à {1} de la base.',
    'fp.gap.go': 'Poser le départ sur {0}',
    'fp.start': 'Départ',
    'fp.start.parking': 'Sur la place, à froid',
    'fp.start.hot': 'Sur la place, moteurs en route',
    'fp.start.air': 'En vol, au 1er point',
    'fp.start.ground': 'Au sol, au 1er point',
    'fp.start.deck': 'Sur le pont, à froid',
    'fp.start.deckHot': 'Sur le pont, moteurs en route',
    'fp.places': 'Places',
    'fp.deck': 'Pont',
    'fp.deckBtn': 'Plan du pont ▸',
    'fp.back': 'Retour sur le navire : la route finit par un appontage',
    'fp.mis.kept': 'Départ repris de la mission d’HQ. Tant que vous n’y touchez pas, HQ le garde tel quel.',
    'fp.mis.other': '{0} : départ de la mission non repris ({1})\u202f; HQ le garde',
    'fp.mis.own': '{0} : départ de la mission non repris ({1})\u202f; le groupe garde le sien, et HQ l’appliquera',
    'fp.mis.runway': 'piste, {0}',
    'fp.mis.pad': 'FARP ou navire hors de la table',
    'fp.mis.field': 'aérodrome hors de la table',
    'fp.deck.title': 'Plan du pont : {0}',
    'fp.deck.order': 'DCS place les appareils dans l’ordre : {0}, si personne d’autre ne part de ce navire avant ce groupe.',
    'fp.deck.at': 'unité {0} en {1}',
    'fp.deck.noSpot': 'unité {0} sans place connue',
    'fp.deck.dcs': 'DCS choisit la place.',
    'fp.deck.wp1': 'Le 1er point de la route devient ce navire quand HQ met le vol dans la mission.',
    'fp.deck.mi24.none': 'Pendant nos essais, DCS n’y a posé aucun Mi-24P.',
    'fp.deck.mi24.one': 'Pendant nos essais, DCS n’y a posé qu’un Mi-24P.',
    'fp.deck.notake': 'Ce pont ne prend pas le {0}.',
    'fp.bow.right': 'ÉTRAVE →',
    'fp.bow.up': 'ÉTRAVE ↑',
    'fp.lg.next': 'place suivante',
    'fp.lg.units': 'unité de ce groupe',
    'fp.lg.plane': 'place d’avion',
    'fp.lg.heli': 'place d’hélicoptère',
    'fp.deck.hint': 'Places prévues : DCS remplit le pont dans cet ordre. Si d’autres appareils de la mission partent de ce navire avant les vôtres, vos places se décalent ; HQ donne celles de la mission.',
    'fp.deck.credit': 'Plan et places : DCS Airfield Charts, relevés en jeu avec le {0}. Un autre appareil peut être posé un peu ailleurs.',
    'fp.deck.dots': 'Petits points : là où DCS met les suivants.',
    'fp.planBtn': 'Plan {0}{1} ▸',
    'fp.of.v': 'd’',
    'fp.of.c': 'de ',
    'fp.art.a': 'un ',
    'fp.art.an': 'un ',
    'fp.sum.one': '{0} place {1}{2} prend {3}',
    'fp.sum.many': '{0} places {1}{2} prennent {3}',
    'fp.sum.all.one': '{0} place {1}{2} prend tous les types du groupe',
    'fp.sum.all.many': '{0} places {1}{2} prennent tous les types du groupe',
    'fp.sum.none': ' · aucune choisie',
    'fp.sum.chosen.one': ' · {0} choisie : {1}',
    'fp.sum.chosen.many': ' · {0} choisies : {1}',
    'fp.place': 'Place',
    'fp.place.pick': 'À choisir',
    'fp.place.free': 'Libres et compatibles',
    'fp.place.mine': 'Prises par le vol',
    'fp.place.other': 'Prises par un autre groupe',
    'fp.place.by': '{0} · unité {1}',
    'fp.place.byg': '{0} · {1}, unité {2}',
    'fp.place.opt': '{0} · {1} · {2} m',
    'fp.kind.heli': 'hélico',
    'fp.kind.plane': 'avion',
    'fp.kind.both': 'avion/hélico',
    'fp.plan': 'Plan',
    'fp.plan.title': '{0} — place de l’unité {1} ({2})',
    'fp.plan.head': '{0} · {1} places',
    'fp.plan.out': 'Dézoomer',
    'fp.plan.in': 'Zoomer',
    'fp.plan.all': 'Tout',
    'fp.plan.mine': 'Ma place',
    'fp.lg.free': 'libre, compatible',
    'fp.lg.cur': 'cette unité',
    'fp.lg.other': 'autre unité du vol',
    'fp.lg.no': 'trop petite ou avions seuls',
    'fp.lg.no.p': 'trop petite ou hélicoptères seuls',
    'fp.lg.taken': 'prise par un autre groupe',
    'fp.plan.hint': 'Touchez une place compatible. Si la place est prise dans la mission du MC, HQ proposera une place libre et compatible.',
    'fp.plan.credit': 'Plan : DCS Airfield Charts',
    'fp.plan.nochart': 'Plan de Charts indisponible : les places seules.',
    'fp.take': 'Prendre {0}',
    'fp.take.none': 'Prendre',
    'bar.bad.freq': 'Export impossible : {0} fréquence(s) à corriger dans les radios.',
    'bar.theatre.conflict': "Export impossible : les groupes sont sur {0}, Mission Plan sur {1} (voir le bandeau).",
    'bar.route.theatre': "Export impossible : la route du groupe {0} est sur {1}, Mission Plan sur {2}.",
    'bar.no.flight': 'Export impossible : ajoutez au moins un groupe.',
    'bar.no.name': 'Export impossible : le groupe {0} n’a pas de nom.',
    'bar.dup': 'Noms en double : {0}',

    'tb.theatre': 'Théâtre',
    'tc.banner': "Les groupes sont sur {0} ; le théâtre de Mission Plan est {1}.",
    'tc.back': "Repasser sur {0}",
    'tc.keep': "Garder {0}, retirer les routes des groupes",

    'ar.form1': 'Formulaire FC-1',
    'ar.formSub1': 'Paquet de vol',
    'ar.form2': 'Formulaire FC-2',
    'ar.formSub2': 'Route, emport',
    'sec.flights': 'GROUPES',
    'sec.cmp': 'EMPORT',
    'sec.presets': 'MES PRESETS',

    'fl.title': 'Groupe {0}',
    'fl.add': '+ Ajouter un groupe',
    'fl.fold': 'Replier le groupe',
    'fl.unfold': 'Déplier le groupe',
    'fl.foldall': 'Tout replier',
    'fl.unfoldall': 'Tout déplier',
    'fl.remove': 'Retirer ce groupe',
    'fl.empty': 'Aucun groupe. Ajoutez-en un, ou importez-en ci-dessous.',
    'fl.nounit': 'Aucune unité',
    'cmp.nounit': 'Ajoutez une unité à ce groupe : ses radios, son emport et sa route se règlent ici.',
    'fl.name': 'Nom du groupe',
    'fl.name.ph': 'Indicatif',
    'u.type': 'Type',
    'fl.coalition': 'Coalition',
    'fl.coalition.any': '— non renseignée —',
    'fl.coalition.blue': 'Bleue (OTAN)',
    'fl.coalition.red': 'Rouge',
    'fl.units.one': '{0} unité',
    'fl.units.many': '{0} unités',

    'sec.route': 'ROUTE',
    'route.none': 'Aucune route.',
    'route.line': 'Route : {0} — {1}, {2}',
    'route.line.nod': 'Route : {0} — {1}',
    'route.pts.one': '{0} point',
    'route.pts.many': '{0} points',
    'route.imported': 'Route importée',
    'route.unnamed': 'Route sans nom',
    'route.from.rp': 'du Route Planner',
    'route.from.pkg': 'importée avec le groupe',
    'route.change': 'Changer de route',
    'route.remove': 'Retirer',
    'route.see': 'Voir la route ↓',
    'route.pick': 'Choisir la route ↓',
    'route.choose.none': 'Aucune route pour ce groupe. Touche une route du Route Planner pour la donner au groupe.',
    'route.choose.other': 'Choisir une autre route pour ce groupe.',
    'route.keep': 'Garder la route actuelle',
    'route.list.linked': 'Liées à ce groupe',
    'route.list.other': 'Autres routes',
    'route.tag.linked': 'liée à {0}',
    'route.tag.free': 'sans groupe',
    'route.empty': 'Le Route Planner n’a aucune route : trace-la d’abord là-bas.',
    'route.th.nosupport': 'Les routes du Route Planner sont sur {0}, un théâtre que ce module ne gère pas.',
    'route.nosketch': 'Choisissez un théâtre pour voir la route.',
    'route.sketch': 'Croquis de la route {0}',
    'route.col.leg': 'Branche',
    'route.col.hdg': 'Cap M',
    'route.col.dist': 'Distance',
    'route.total': 'Total',
    'route.note': 'Cap magnétique : déclinaison {0} ({1}) — le même calcul que le Route Planner et le Datacard Generator. Le croquis n’est qu’un rappel : la route se trace au Route Planner.',
    'route.decl.to': ' à ',
    'route.src.mission': 'date de la mission',
    'route.src.route': 'date du paquet',
    'route.src.rp': 'année du Route Planner',
    'route.src.default': 'année par défaut',
    'route.src.manual': 'saisie au Route Planner',
    'route.gone': 'Cette route n’est plus au Route Planner : la dernière copie est gardée.',
    'route.few': 'Cette route n’a plus de points au Route Planner : la dernière copie est gardée.',
    'route.theatre.other': 'La route liée est sur {0}, Mission Plan sur {1} : la route n’est pas reprise.',
    'route.norp': 'Le Route Planner n’a pas encore été ouvert ici : la route n’est pas reprise.',
    'route.noid': 'Ouvre le Route Planner une fois pour pouvoir choisir ces routes (il leur donne un identifiant).',
    'route.toast.one': 'Route « {0} » reprise du Route Planner pour {1}.',
    'toast.saveFail': '⚠ Enregistrement local impossible (espace plein)',
    'toast.gsFull': '⚠ Stockage du navigateur plein : vos groupes ne sont pas enregistrés. Sauvegardez un fichier de travail.',
    'route.toast.many': 'Routes reprises du Route Planner : {0}.',

    'u.title': 'Unité {0}',
    'u.fold': 'Replier l’unité',
    'u.unfold': 'Déplier l’unité',
    'u.foldall': 'Replier toutes les unités',
    'u.unfoldall': 'Déplier toutes les unités',
    'u.add': '+ Ajouter une unité ({0}/4)',
    'u.type.confirm.title': 'Changer le type de {0} ?',
    'u.type.confirm.text': 'Ses radios et son emport seront effacés.',
    'u.remove': 'Retirer cette unité',
    'u.name': 'Nom',
    'u.callsign': 'Indicatif',
    'u.onboard': 'N° de bord',
    'u.livery': 'Livrée',
    'u.livery.keep': 'Inchangée (celle de la mission)',
    'u.opt': 'facultatif',
    'u.radios': 'Radios',
    'u.radios.sum': '{0} postes',
    'u.radios.sum.one': '{0} poste',
    'u.radios.set': '{0} canaux réglés',
    'u.radios.set.one': '{0} canal réglé',
    'u.loadout': 'Emport',
    'u.loadout.none': 'non renseigné — HQ n’y touchera pas',
    'u.see': 'Voir l’emport ↓',

    'rad.chans': '{0} canaux',
    'rad.chans.one': '{0} canal',
    'rad.ch': 'CH {0}',
    'rad.hint': 'Fréquences en MHz, dans la bande de chaque poste (virgule ou point). Les modulations ne sont pas écrites. Un canal vide n’est pas écrit.',
    'rad.free.note': 'Poste non réglé par la mission : il se règle dans le cockpit.',
    'rad.print': "Imprimer ce canal sur la datacard du groupe",
    'rad.print.note': "Un canal coché s’imprime sur la datacard du groupe ; le Datacard Generator suit, et l’inverse.",
    'rad.err.nan': 'Canal {0} : « {1} » n’est pas une fréquence.',
    'rad.err.range': 'Canal {0} : {1} MHz hors de la bande du poste ({2}).',
    'rad.freq': 'Fréquence {0}',
    'rad.err.nan.f': 'Fréquence {0} : « {1} » n’est pas une fréquence.',
    'rad.err.range.f': 'Fréquence {0} : {1} MHz hors de la bande du poste ({2}).',
    'rad.bad.n': '{0} hors bande',
    'rad.err.more': ' (+ {0} autre(s))',
    'rad.copy': 'Recopier sur les autres unités du groupe',

    'cmp.for': '{0} · {1}',
    'cmp.from': 'Partir de',
    'cmp.from.none': '— non renseigné —',
    'cmp.from.empty': 'Vide (poser des armes)',
    'cmp.from.imp': 'Emport importé',
    'cmp.from.units': 'Unités du module',
    'cmp.from.copy': 'Copier : {0} · {1}',
    'cmp.copied': 'copié de {0}',
    'cmp.emptyNote': 'Emport vide créé : HQ posera ces réglages sans arme',
    'cmp.none': '— vide —',
    'cmp.offTable': '(hors table)',
    'cmp.offMenu': '(hors menu de DCS)',
    'cmp.cat.all': 'ALL',
    'cmp.cat.other': 'OTHER',
    'cmp.search.none': 'Aucune arme',
    'cmp.sym': 'Symétrique',
    'cmp.mass': 'Masse des emports :',
    'cmp.takeoff': ' · Au décollage : {y} (max {max} {u})',
    'cmp.d.empty': 'à vide',
    'cmp.d.eq': ' (équipement compris)',
    'cmp.d.fuel': 'carburant',
    'cmp.d.stores': 'emports',
    'cmp.d.rounds': 'obus',
    'cmp.d.tank': 'cuve',
    'cmp.d.tail': ' — comme l’éditeur de DCS ; les leurres ne pèsent rien',
    'cmp.oneOf': 'Une seule porte : retiré de la station {0}',
    'cmp.clash': 'incompatible avec {0}',
    'cmp.rule': 'Incompatible avec la station {0} : {1}',
    'cmp.need': 'Exige en station {0} : {1}',
    'cmp.or': ' ou ',
    'cmp.others': '{0} autres',
    'cmp.blocked': 'Corrigez les stations signalées pour garder cet emport dans vos presets',
    'rule.game': "l'éditeur de mission de DCS refuse ce mélange",
    'rule.oneof': 'une seule porte porte le Kord',
    'rule.ajs37-mix': "une seule arme air-sol à la fois sur l'AJS37, sauf l'AKAN avec la RB 75 ou la RB 05",
    'rule.mig21-ecm': "le SPS-141 ou l'ASO-2, pas les deux",
    'rule.mi24-guv': 'seul le GUV resterait utilisable',
    'rule.mi24-kmgu': 'seul le KMGU-2 resterait utilisable',
    'rule.mi24-s24': 'seule la S-24B resterait utilisable',
    'rule.mi24-s8': 'seules les S-8 resteraient utilisables',
    'rule.mi24-s13': 'seules les S-13 resteraient utilisables',
    'rule.mi24-r60': 'seules les R-60 resteraient utilisables',
    'rule.mi24-atgm': 'seuls les missiles des stations 1 et 4 resteraient utilisables',
    'rule.mi24-r60-asym': 'emport asymétrique : seules les R-60 resteraient utilisables (Symétrique pose les deux côtés)',
    'rule.mi24-atgm-asym': 'emport asymétrique : seuls les missiles des stations 1 et 4 resteraient utilisables (Symétrique pose les deux côtés)',
    'rule.mi24-bombs': 'les bombes des stations 2 et 3 ne se largueraient pas',

    'lo.pylon': 'Station {0}',

    'cmp.mirror': '↔ station jumelle : {0}',
    'cmp.noMirror': '↔ pas d\'équivalent sur la station jumelle {0}',
    'cmp.back': '↑ Retour à l’unité',
    'cmp.note': 'Un réglage d’arme (code laser, fusée…) suit sa station tant que l’arme n’est pas changée. Une valeur hors limites est refusée : la valeur d’avant revient.',
    'cmp.noview': 'Pas de vue de face pour ce type : la liste des stations.',
    'cmp.pick': 'Choisissez un groupe et une unité : l’emport se compose ici.',
    'cmp.mod': 'modifié',
    'cmp.custom': 'Emport composé',
    'cmp.settings': 'réglages',
    'cmp.save': 'Garder dans mes presets…',
    'cmp.save.name': 'Nom du preset',
    'cmp.save.go': 'Enregistrer',
    'cmp.save.cancel': 'Annuler',
    'cmp.save.ph': 'Patrouille AT',
    'cmp.save.err.name': 'Donnez un nom au preset.',
    'cmp.save.err.dup': 'Un preset de ce nom existe déjà pour le {0}.',
    'cmp.save.err.none': 'Aucune arme posée : rien à enregistrer.',
    'cmp.save.ok': 'Preset « {0} » gardé dans « mes presets ».',
    'fc.preset.unsaved': 'Preset non enregistré : le stockage du navigateur est plein.',
    'cmp.clear': 'Vider l’emport',
    'cmp.copy': 'Recopier sur les autres unités du groupe',
    'cmp.copy.tip': 'Emport, carburant, leurres, paillettes, canon et options, sur les unités du même type',
    'cmp.copy.done.one': 'Emport recopié sur {0} unité',
    'cmp.copy.done.many': 'Emport recopié sur {0} unités',
    'cmp.save.keeps': 'Le preset garde l’emport, le carburant, les leurres, les paillettes, le canon et les options d’équipement.',

    'lo.fuel': 'Carburant ({u})',
    'lo.flare': 'Leurres',
    'lo.chaff': 'Paillettes',
    'lo.gun': 'Canon (%)',
    'lo.gunfull': 'Canon (%) · plein {0} {u}',
    'eq.title': 'Équipement · options de l’éditeur de DCS',
    'eq.full': 'au plein',
    'lo.max': 'max {0}',
    'lo.notcarried': 'non emportées',
    'lo.none.cm': 'Pas de leurres ni de paillettes connus pour ce type.',
    'lo.none.one': 'Pas de limite connue pour : {0}.',
    'lo.pct': '{0} %',
    'lo.fuelbar': 'Carburant (%)',
    'set.charge': 'leurres{fs} + paillettes{cs} ≤ {n}',
    'set.charge.fl': 'leurres × {k} ≤ {n}',
    'set.charge.ch': 'paillettes × {k} ≤ {n}',
    'lo.refused.fuel': '⚠ Au-delà du maximum : carburant {0} {u}, limite {1} {u}',
    'lo.refused.charge': '⚠ Au-delà du maximum : {0} ({1} demandé)',
    'lo.refused.bad': '⚠ Valeur invalide : {0}',
    'lo.imported': 'emport importé',
    'lo.src.mine': 'mes presets',
    'lo.src.imp': 'import',
    'lo.src.copy': 'copie',

    'w.left': '(gauche)',
    'w.right': '(droite)',

    'pr.err': '{0} : illisible — ligne {1} ({2})',
    'pr.mine': 'Mes presets ({0})',
    'pr.load': 'Charger des presets (.lua)',
    'pr.none': 'Aucun preset. Composez un emport et gardez-le sous un nom, ou chargez un fichier .lua.',
    'pr.unsup': '{0} : appareil « {1} » non géré.',
    'pr.added': '{0} preset(s) ajouté(s) à mes presets.',
    'pr.report': '{0} preset(s) ajouté(s)',
    'pr.skipped': '{0} ignoré(s) : nom déjà pris',
    'pr.delete': 'Retirer',

    'err.code.unterminated-comment': 'commentaire non fermé',
    'err.code.unterminated-string': 'chaîne non fermée',
    'err.code.unexpected-character': 'caractère inattendu',
    'err.code.unexpected-eof': 'fin de fichier inattendue',
    'err.code.unexpected-token': 'élément inattendu',
    'err.code.bad-structure': 'structure inattendue',

    'sum.route': 'route {0} pts',
    'sum.presets.one': '{0} preset',
    'sum.presets.many': '{0} presets',
    'sum.radios': 'radios {0} canaux',
    'sum.radios.one': 'radios {0} canal',
    'sum.radios.var': 'radios variées',
    'sum.loadout': 'emport {0}',
    'sum.loadout.custom': 'emport composé',
    'sum.loadout.var': 'emports variés',
    'sum.livery': 'livrée {0}',
    'sum.livery.var': 'livrées variées',
    'sum.type.pick': 'type à choisir',
    'u.type.pick': '— à choisir —',
    'u.type.none': 'Aucun appareil',
    'ac.helis': 'Hélicoptères',
    'ac.planes': 'Avions',
    'u.livery.none': 'Pas de livrée du jeu pour ce type : la liste ne porte que les livrées déclarées dans la fenêtre Wing de HQ.',
    'rad.none': 'Aucun poste radio n’est programmable dans l’éditeur de mission pour ce type : pas de radios à régler ici.',
    'rad.band.none': 'bande non contrôlée pour ce type',
    'cmp.nopylon': 'Ce type n’a pas d’emport : ni station, ni arme. Le carburant, les leurres et la masse restent réglés ici.',
    'u.notype': 'Choisissez le type de l’appareil pour régler ses radios, son emport et sa livrée.',
    'bar.no.type': 'Export impossible : choisissez le type de chaque appareil ({0}, unité {1}).',

    'bar.start': 'Pour commencer : ajoutez un groupe.',
    'open.theatre.unknown': "Ce fichier est sur un théâtre que Mission Plan ne connaît pas ({0}) : il n’est pas ouvert.",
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

    'ft.clear.title': 'Tout effacer ?',
    'ft.clear.text': 'Les groupes, les routes de tous les théâtres, les points de référence, dessins, symboles et calques, et toutes les datacards seront effacés du Flight Configurator, du Route Planner et du Datacard Generator. HQ, le Briefing Generator et Recon Station ne changent pas ; vos presets d’emport, le théâtre, les unités et les réglages restent. Cela ne se défait pas.',
    'ft.clear.verb': 'Tout effacer',
    'ft.clear.toast': 'Tout est effacé : Flight Configurator, Route Planner, Datacard Generator.',
    'fl.remove.confirm.title': 'Retirer le groupe « {0} » ?',
    'fl.remove.confirm.text': 'Ce groupe est partagé avec le Route Planner et le Datacard Generator : il sera retiré de tous les modules, sa datacard comprise.',
    'ui.verb.change': 'Changer',
    'ui.verb.remove': 'Retirer',

    'fn.label': 'Nom du fichier',
    'fn.cancel': 'Annuler',
    'fn.close': 'Fermer',
    'fn.export.title': 'Remettre mon vol',
    'fn.export.go': 'Exporter',
    'rv.to': 'À envoyer au Mission Commander, pour HQ. S’ouvre aussi dans {0}, la carte en vol.',
    'rv.route': 'route',
    'rv.noroute': 'sans route',
    'rv.radios': 'radios',
    'rv.loadouts': 'emports',
    'rv.kb.one': '1 page de kneeboard',
    'rv.kb.many': '{0} pages de kneeboard',
    'rv.mission': 'À la mission',
    'rv.file': 'Ou par fichier',
    'rv.go': 'Remettre',
    'rv.busy': 'Remise…',
    'rv.mine': 'votre vol {0} y est déjà : il sera remplacé',
    'rv.also': 'vous y avez aussi remis : {0}',

    'export.done': 'Paquet exporté : {0}',

    'sum.groups.many': '{0} groupes',

    'sec.kb': 'KNEEBOARD',
    'kb.pages.one': '1 page',
    'kb.pages.many': '{0} pages',
    'kb.dest.none': 'Aucune page.',
    'kb.dest.one': 'Dans le kneeboard des {0} de la mission, rangée sous « {1}_01 » : chaque pilote de {0} la voit.',
    'kb.dest.many': 'Dans le kneeboard des {0} de la mission, rangées sous « {1}_01 » à « {1}_{2} » : chaque pilote de {0} les voit.',
    'kb.s.export': '{0} · fait à l’export',
    'kb.s.kept': '{0} · gardé dans ce navigateur',
    'kb.s.kept.f': '{0} · gardée dans ce navigateur',
    'kb.s.sent': 'Envoyée du {0} · perdue au rechargement',
    'kb.s.lost': 'Envoyée du {0} · perdue : à renvoyer',
    'kb.s.absent': '{0} · absente de ce navigateur',
    'kb.src.ac': 'DCS Airfield Charts',
    'kb.src.pdf': 'PDF, mis en image',
    'kb.src.img': 'Image',
    'kb.up': 'Monter',
    'kb.down': 'Descendre',
    'kb.rm': 'Retirer cette page',
    'kb.add.bg': '+ Briefing',
    'kb.add.dg': '+ Datacard',
    'kb.add.ac': '+ Charts…',
    'kb.add.file': '+ Fichier…',
    'kb.note': 'Les pages du Briefing et du Datacard Generator sont faites à l’export, telles qu’ils sont à ce moment ; celles de Charts et des fichiers (image ou PDF) sont gardées dans ce navigateur. DCS ne lit que des images : chaque page d’un PDF devient une image, et tout part en JPEG.',
    'kb.line.many': 'Kneeboard : {0} pages',
    'kb.line.one': 'Kneeboard : 1 page',
    'kb.line.none': 'Kneeboard : aucune page',
    'kb.see': 'Voir le kneeboard ↓',
    'kb.t.bg': 'Briefing {0} — page {1}',
    'kb.untitled': 'sans nom',
    'kb.t.dg': 'Datacard {0} — page {1} sur {2}',
    'kb.t.pdf': '{0} — page {1} sur {2}',
    'kb.stop': 'Kneeboard de {0}, page {1} : {2} ne se rend plus ({3}). Rien n’a été exporté.',
    'kb.why.nothing': 'l’outil ne rend rien',
    'kb.why.page': 'la page n’existe plus',
    'kb.why.card': 'la carte n’existe plus',
    'kb.v.pkg': ' · telle qu’elle partira dans le paquet (JPEG 1 414 × 2 000)',
    'kb.v.prev': '← Précédente',
    'kb.v.next': 'Suivante →',
    'kb.v.render': 'Rendu de la page…',
    'kb.v.fail': 'Cette page ne se rend plus ({0}).',
    'kb.v.shell': 'Cette page se fait à l’export, dans la suite.',
    'kb.v.absent': 'Cette page n’est pas dans ce navigateur.',
    'kb.v.lost': 'Page perdue au rechargement : à renvoyer.',
    'kb.red.q': 'Kneeboard de {0}, page {1} : une heure verrouillée n’est pas tenue ({2}). Exporter quand même ?',
    'kb.red.go': 'Exporter',
    'bar.ok.kb.many': 'Prêt à exporter : {0} — {1} pages de kneeboard',
    'bar.ok.kb.one': 'Prêt à exporter : {0} — 1 page de kneeboard',
    'kb.missing': ' ({0} absentes, exportées sans elles)',
    'kb.missing.one': ' (1 absente, exportée sans elle)',
    'kb.busy': 'Pages du kneeboard {0}/{1}…',
    'kb.file.bad': '{0} ne se lit pas : ni une image ni un PDF lisible.',
    'kb.pdf.max': '{0} : 40 premières pages ajoutées sur {1}.',
    'kb.go.many': 'Ajouter {0} pages',
    'kb.go.one': 'Ajouter 1 page',
    'kb.bg.title': 'Pages du Briefing Generator',
    'kb.dg.title': 'Une datacard du Datacard Generator',
    'kb.dg.card': 'Datacard',
    'kb.dg.opt': '{0} — {1} pages',
    'kb.dg.opt.one': '{0} — 1 page',
    'kb.dg.page': 'p. {0}',
    'kb.pages': 'Pages',
    'kb.all': 'Toutes',
    'kb.pick': 'Choisir…',
    'kb.list.none': '{0} : aucune page.',
    'kb.fail': '⚠ L’ajout ou l’export du kneeboard a échoué.',
    'bar.kb.dup': 'Deux groupes donnent le même nom aux pages du kneeboard : « {0} » et « {1} » ({2}). Renommez l’un des deux.',
    'kb.put.fail': '{0} : la page n’a pas pu être gardée dans ce navigateur (stockage plein ou refusé).',
}

I18N_EN = {
    'ui.cancel': 'Cancel',
    'f.search': 'Search…',
    'ui.close': 'Close',
    'ui.restore': 'Restore',
    'ui.restore.refused': 'Cannot restore: the data has changed since.',
    'ui.foldall': 'Fold all',
    'ui.unfoldall': 'Unfold all',
    'ui.more': 'More commands',
    'ui.more.lang': 'Language',
    'ui.fmt': 'Format',
    'ui.pages': 'Pages',
    'ui.fname': 'File name',
    'ui.export': 'Export',
    'toolbar.subtitle': 'FLIGHT PACKAGE',
    'app.short': 'F·C',
    'toolbar.theme.tooltip': 'Graphic theme',
    'toolbar.lang.tooltip': 'Switch to French',

    'theme.cw-nato': 'Cold War NATO',
    'theme.cw-soviet': 'Cold War Soviet',
    'theme.modern-nato': 'Modern NATO',
    'theme.modern-east': 'Modern Eastern Bloc',
    'theme.cartes-nuit': 'Chart room · night',
    'theme.cartes-jour': 'Chart room · day',
    'theme.archives-jour': 'Archives · day',
    'theme.archives-nuit': 'Archives · night',

    'tb.display': 'Display',
    'tb.display.tip': 'Display units',
    'tb.units': 'Units',
    'f.mass': 'Mass',
    'f.distance': 'Distance',
    'u.kg': 'kg',
    'u.lb': 'lb',
    'u.km': 'km',
    'u.nm': 'NM',
    'tb.open': 'Open…',
    'tb.open.tip': 'Open a Mission Plan work file (JSON)',
    'work.save.tip': 'Save all the Mission Plan work (JSON)',
    'tb.save': 'Save',
    'hint.default': 'default: {0}',
    'hint.freq': 'frequency',
    'fx.title': 'Import',
    'fx.groups': 'Import groups…',
    'fx.groups.n': 'From HQ, the briefing, a flight package or a work file. Each chosen group is added, or updates its own.',
    'tb.export': 'Hand over',
    'tb.export.tip': 'Hand the flight to the Mission Commander',
    'tb.clear': 'Clear',
    'tb.clear.tip': 'Clear everything…',

    'bar.ok': 'Ready to export: {0}',
    'bar.clamped': '{0} loadout setting(s) brought back to the aircraft limit or default values.',
    'bar.noroute': '{0}: no route, HQ will not be able to create this flight if the mission lacks it',
    'bar.nostand': '{0}: {1} has no stand, HQ will take a free one',
    'fp.base': 'Departure base',
    'fp.base.none': 'None (waypoint 1)',
    'fp.base.fields': 'Airfields',
    'fp.base.helos': 'Helicopter carriers',
    'fp.base.carriers': 'Aircraft carriers',
    'fp.base.pads': 'Pads',
    'fp.base.opt': '{0} · {1} km',
    'fp.base.nores': 'No base of that name',
    'fp.follow.base': '{0}: departure base {1}, as its route',
    'fp.follow.none': '{0}: no base, start on the ground; its route starts far from an airfield',
    'fp.gap': 'The route starts at {0}, {1} from the base.',
    'fp.gap.go': 'Move the start to {0}',
    'fp.start': 'Start',
    'fp.start.parking': 'On the stand, cold',
    'fp.start.hot': 'On the stand, engines running',
    'fp.start.air': 'In the air, at waypoint 1',
    'fp.start.ground': 'On the ground, at waypoint 1',
    'fp.start.deck': 'On deck, cold',
    'fp.start.deckHot': 'On deck, engines running',
    'fp.places': 'Stands',
    'fp.deck': 'Deck',
    'fp.deckBtn': 'Deck plan ▸',
    'fp.back': 'Back to the ship: the route ends with a deck landing',
    'fp.mis.kept': 'Departure taken from HQ’s mission. As long as you leave it alone, HQ keeps it as it is.',
    'fp.mis.other': '{0}: mission departure not taken over ({1}); HQ keeps it',
    'fp.mis.own': '{0}: mission departure not taken over ({1}); the group keeps its own, and HQ will apply it',
    'fp.mis.runway': 'runway, {0}',
    'fp.mis.pad': 'FARP or ship not in the table',
    'fp.mis.field': 'airfield not in the table',
    'fp.deck.title': 'Deck plan: {0}',
    'fp.deck.order': 'DCS places the aircraft in order: {0}, if nobody else starts from this ship before this group.',
    'fp.deck.at': 'unit {0} on {1}',
    'fp.deck.noSpot': 'unit {0} with no known spot',
    'fp.deck.dcs': 'DCS chooses the spot.',
    'fp.deck.wp1': 'Waypoint 1 becomes this ship when HQ puts the flight in the mission.',
    'fp.deck.mi24.none': 'In our tests, DCS put no Mi-24P on it.',
    'fp.deck.mi24.one': 'In our tests, DCS put only one Mi-24P on it.',
    'fp.deck.notake': 'This deck does not take the {0}.',
    'fp.bow.right': 'BOW →',
    'fp.bow.up': 'BOW ↑',
    'fp.lg.next': 'next spot',
    'fp.lg.units': 'unit of this group',
    'fp.lg.plane': 'plane spot',
    'fp.lg.heli': 'helicopter spot',
    'fp.deck.hint': 'Expected spots: DCS fills the deck in this order. If other aircraft of the mission start from this ship before yours, your spots move along; HQ gives those of the mission.',
    'fp.deck.credit': 'Deck and spots: DCS Airfield Charts, read in the game with the {0}. Another aircraft may be placed slightly elsewhere.',
    'fp.deck.dots': 'Small dots: where DCS puts the next ones.',
    'fp.planBtn': 'Map of {1} ▸',
    'fp.of.v': '',
    'fp.of.c': '',
    'fp.art.a': 'a ',
    'fp.art.an': 'an ',
    'fp.sum.one': '{0} {2} stand takes {3}',
    'fp.sum.many': '{0} {2} stands take {3}',
    'fp.sum.all.one': '{0} {2} stand takes every type of the group',
    'fp.sum.all.many': '{0} {2} stands take every type of the group',
    'fp.sum.none': ' · none chosen',
    'fp.sum.chosen.one': ' · {0} chosen: {1}',
    'fp.sum.chosen.many': ' · {0} chosen: {1}',
    'fp.place': 'Stand',
    'fp.place.pick': 'To choose',
    'fp.place.free': 'Free and compatible',
    'fp.place.mine': 'Taken by the flight',
    'fp.place.other': 'Taken by another group',
    'fp.place.by': '{0} · unit {1}',
    'fp.place.byg': '{0} · {1}, unit {2}',
    'fp.place.opt': '{0} · {1} · {2} m',
    'fp.kind.heli': 'heli',
    'fp.kind.plane': 'plane',
    'fp.kind.both': 'plane/heli',
    'fp.plan': 'Map',
    'fp.plan.title': '{0} — stand for unit {1} ({2})',
    'fp.plan.head': '{0} · {1} stands',
    'fp.plan.out': 'Zoom out',
    'fp.plan.in': 'Zoom in',
    'fp.plan.all': 'All',
    'fp.plan.mine': 'My stand',
    'fp.lg.free': 'free, compatible',
    'fp.lg.cur': 'this unit',
    'fp.lg.other': 'other unit of the flight',
    'fp.lg.no': 'too small or planes only',
    'fp.lg.no.p': 'too small or helicopters only',
    'fp.lg.taken': 'taken by another group',
    'fp.plan.hint': 'Tap a compatible stand. If the stand is taken in the MC’s mission, HQ will offer a free compatible stand.',
    'fp.plan.credit': 'Map: DCS Airfield Charts',
    'fp.plan.nochart': 'Charts map unavailable: stands only.',
    'fp.take': 'Take {0}',
    'fp.take.none': 'Take',
    'bar.bad.freq': 'Cannot export: {0} frequency(ies) to fix in the radios.',
    'bar.theatre.conflict': "Cannot export: the groups are on {0}, Mission Plan on {1} (see the banner).",
    'bar.route.theatre': "Cannot export: group {0}'s route is on {1}, Mission Plan on {2}.",
    'bar.no.flight': 'Cannot export: add at least one group.',
    'bar.no.name': 'Cannot export: group {0} has no name.',
    'bar.dup': 'Duplicate names: {0}',

    'tb.theatre': 'Theatre',
    'tc.banner': "The groups are on {0}; Mission Plan's theatre is {1}.",
    'tc.back': "Back to {0}",
    'tc.keep': "Keep {0}, remove the groups' routes",

    'ar.form1': 'Form FC-1',
    'ar.formSub1': 'Flight package',
    'ar.form2': 'Form FC-2',
    'ar.formSub2': 'Route, loadout',
    'sec.flights': 'GROUPS',
    'sec.cmp': 'LOADOUT',
    'sec.presets': 'MY PRESETS',

    'fl.title': 'Group {0}',
    'fl.add': '+ Add a group',
    'fl.fold': 'Fold the group',
    'fl.unfold': 'Unfold the group',
    'fl.foldall': 'Fold all',
    'fl.unfoldall': 'Unfold all',
    'fl.remove': 'Remove this group',
    'fl.empty': 'No group. Add one, or import some below.',
    'fl.nounit': 'No unit',
    'cmp.nounit': 'Add a unit to this group: its radios, loadout and route are set here.',
    'fl.name': 'Group name',
    'fl.name.ph': 'Callsign',
    'u.type': 'Type',
    'fl.coalition': 'Coalition',
    'fl.coalition.any': '— not set —',
    'fl.coalition.blue': 'Blue (NATO)',
    'fl.coalition.red': 'Red',
    'fl.units.one': '{0} unit',
    'fl.units.many': '{0} units',

    'sec.route': 'ROUTE',
    'route.none': 'No route.',
    'route.line': 'Route: {0} — {1}, {2}',
    'route.line.nod': 'Route: {0} — {1}',
    'route.pts.one': '{0} point',
    'route.pts.many': '{0} points',
    'route.imported': 'Imported route',
    'route.unnamed': 'Unnamed route',
    'route.from.rp': 'from the Route Planner',
    'route.from.pkg': 'imported with the group',
    'route.change': 'Change route',
    'route.remove': 'Remove',
    'route.see': 'See the route ↓',
    'route.pick': 'Choose the route ↓',
    'route.choose.none': 'No route for this group. Tap a Route Planner route to give it to the group.',
    'route.choose.other': 'Choose another route for this group.',
    'route.keep': 'Keep the current route',
    'route.list.linked': 'Linked to this group',
    'route.list.other': 'Other routes',
    'route.tag.linked': 'linked to {0}',
    'route.tag.free': 'no group',
    'route.empty': 'The Route Planner has no route: draw it there first.',
    'route.th.nosupport': 'The Route Planner routes are on {0}, a theatre this module does not handle.',
    'route.nosketch': 'Choose a theatre to see the route.',
    'route.sketch': 'Sketch of route {0}',
    'route.col.leg': 'Leg',
    'route.col.hdg': 'Mag hdg',
    'route.col.dist': 'Distance',
    'route.total': 'Total',
    'route.note': 'Magnetic heading: variation {0} ({1}) — the same calculation as the Route Planner and the Datacard Generator. The sketch is only a reminder: the route is drawn in the Route Planner.',
    'route.decl.to': ' to ',
    'route.src.mission': 'mission date',
    'route.src.route': 'package date',
    'route.src.rp': 'Route Planner year',
    'route.src.default': 'default year',
    'route.src.manual': 'typed in the Route Planner',
    'route.gone': 'This route is no longer in the Route Planner: the last copy is kept.',
    'route.few': 'This route no longer has points in the Route Planner: the last copy is kept.',
    'route.theatre.other': 'The linked route is on {0}, Mission Plan on {1}: the route is not followed.',
    'route.norp': 'The Route Planner has not been opened here yet: the route is not followed.',
    'route.noid': 'Open the Route Planner once to be able to pick these routes (it gives them an identifier).',
    'route.toast.one': 'Route “{0}” updated from the Route Planner for {1}.',
    'toast.saveFail': '⚠ Cannot save locally (storage full)',
    'toast.gsFull': '⚠ Browser storage full: your groups are not saved. Save a work file.',
    'route.toast.many': 'Routes updated from the Route Planner: {0}.',

    'u.title': 'Unit {0}',
    'u.fold': 'Fold the unit',
    'u.unfold': 'Unfold the unit',
    'u.foldall': 'Fold all units',
    'u.unfoldall': 'Unfold all units',
    'u.add': '+ Add a unit ({0}/4)',
    'u.type.confirm.title': 'Change the type of {0}?',
    'u.type.confirm.text': 'Its radios and loadout will be erased.',
    'u.remove': 'Remove this unit',
    'u.name': 'Name',
    'u.callsign': 'Callsign',
    'u.onboard': 'Onboard no.',
    'u.livery': 'Livery',
    'u.livery.keep': 'Unchanged (the mission’s)',
    'u.opt': 'optional',
    'u.radios': 'Radios',
    'u.radios.sum': '{0} radios',
    'u.radios.sum.one': '{0} radio',
    'u.radios.set': '{0} channels set',
    'u.radios.set.one': '{0} channel set',
    'u.loadout': 'Loadout',
    'u.loadout.none': 'not set — HQ will not touch it',
    'u.see': 'See the loadout ↓',

    'rad.chans': '{0} channels',
    'rad.chans.one': '{0} channel',
    'rad.ch': 'CH {0}',
    'rad.hint': 'Frequencies in MHz, within each radio’s band (comma or dot). Modulations are not written. An empty channel is not written.',
    'rad.free.note': 'Radio not set by the mission: it is set in the cockpit.',
    'rad.print': "Print this channel on the group's datacard",
    'rad.print.note': "A ticked channel is printed on the group's datacard; the Datacard Generator follows, and the other way round.",
    'rad.err.nan': 'Channel {0}: “{1}” is not a frequency.',
    'rad.err.range': 'Channel {0}: {1} MHz is outside the radio’s band ({2}).',
    'rad.freq': 'Frequency {0}',
    'rad.err.nan.f': 'Frequency {0}: “{1}” is not a frequency.',
    'rad.err.range.f': 'Frequency {0}: {1} MHz is outside the radio’s band ({2}).',
    'rad.bad.n': '{0} out of band',
    'rad.err.more': ' (+ {0} more)',
    'rad.copy': 'Copy to the other units of the group',

    'cmp.for': '{0} · {1}',
    'cmp.from': 'Start from',
    'cmp.from.none': '— not set —',
    'cmp.from.empty': 'Empty (place weapons)',
    'cmp.from.imp': 'Imported loadout',
    'cmp.from.units': 'Module units',
    'cmp.from.copy': 'Copy: {0} · {1}',
    'cmp.copied': 'copied from {0}',
    'cmp.emptyNote': 'Empty loadout created: HQ will set these values with no weapon',
    'cmp.none': '— empty —',
    'cmp.offTable': '(not in table)',
    'cmp.offMenu': '(not offered by DCS)',
    'cmp.cat.all': 'ALL',
    'cmp.cat.other': 'OTHER',
    'cmp.search.none': 'No weapon',
    'cmp.sym': 'Symmetric',
    'cmp.mass': 'Loadout mass:',
    'cmp.takeoff': ' · Take-off: {y} (max {max} {u})',
    'cmp.d.empty': 'empty',
    'cmp.d.eq': ' (equipment incl.)',
    'cmp.d.fuel': 'fuel',
    'cmp.d.stores': 'stores',
    'cmp.d.rounds': 'rounds',
    'cmp.d.tank': 'tank',
    'cmp.d.tail': ' — as the DCS editor; countermeasures weigh nothing',
    'cmp.oneOf': 'One door only: removed from station {0}',
    'cmp.clash': 'clashes with {0}',
    'cmp.rule': 'Clashes with station {0}: {1}',
    'cmp.need': 'Needs at station {0}: {1}',
    'cmp.or': ' or ',
    'cmp.others': '{0} others',
    'cmp.blocked': 'Fix the flagged stations to keep this loadout in your presets',
    'rule.game': 'the DCS mission editor does not allow this combination',
    'rule.oneof': 'only one door carries the Kord',
    'rule.ajs37-mix': 'one air-to-ground weapon at a time on the AJS37, except the AKAN with the RB 75 or the RB 05',
    'rule.mig21-ecm': 'the SPS-141 or the ASO-2, not both',
    'rule.mi24-guv': 'only the GUV pod would remain usable',
    'rule.mi24-kmgu': 'only the KMGU-2 would remain usable',
    'rule.mi24-s24': 'only the S-24B would remain usable',
    'rule.mi24-s8': 'only the S-8 rockets would remain usable',
    'rule.mi24-s13': 'only the S-13 rockets would remain usable',
    'rule.mi24-r60': 'only the R-60 missiles would remain usable',
    'rule.mi24-atgm': 'only the missiles on stations 1 and 4 would remain usable',
    'rule.mi24-r60-asym': 'asymmetric loadout: only the R-60 missiles would remain usable (Symmetric fits both sides)',
    'rule.mi24-atgm-asym': 'asymmetric loadout: only the missiles on stations 1 and 4 would remain usable (Symmetric fits both sides)',
    'rule.mi24-bombs': 'the bombs on stations 2 and 3 would not release',

    'lo.pylon': 'Station {0}',

    'cmp.mirror': '↔ twin station: {0}',
    'cmp.noMirror': '↔ no equivalent on twin station {0}',
    'cmp.back': '↑ Back to the unit',
    'cmp.note': 'A weapon setting (laser code, fuze…) follows its station as long as the weapon is not changed. A loadout setting out of range is refused: the previous value comes back.',
    'cmp.noview': 'No front view for this type: the station list.',
    'cmp.pick': 'Pick a group and a unit: the loadout is composed here.',
    'cmp.mod': 'modified',
    'cmp.custom': 'Composed loadout',
    'cmp.settings': 'settings',
    'cmp.save': 'Keep in my presets…',
    'cmp.save.name': 'Preset name',
    'cmp.save.go': 'Save',
    'cmp.save.cancel': 'Cancel',
    'cmp.save.ph': 'AT patrol',
    'cmp.save.err.name': 'Give the preset a name.',
    'cmp.save.err.dup': 'A preset with this name already exists for the {0}.',
    'cmp.save.err.none': 'No weapon placed: nothing to save.',
    'cmp.save.ok': 'Preset “{0}” kept in “my presets”.',
    'fc.preset.unsaved': 'Preset not saved: the browser storage is full.',
    'cmp.clear': 'Empty the loadout',
    'cmp.copy': 'Copy to the other units of the group',
    'cmp.copy.tip': 'Loadout, fuel, flares, chaff, gun and options, to the units of the same type',
    'cmp.copy.done.one': 'Loadout copied to {0} unit',
    'cmp.copy.done.many': 'Loadout copied to {0} units',
    'cmp.save.keeps': 'The preset keeps the loadout, fuel, flares, chaff, gun and equipment options.',

    'lo.fuel': 'Fuel ({u})',
    'lo.flare': 'Flares',
    'lo.chaff': 'Chaff',
    'lo.gun': 'Gun (%)',
    'lo.gunfull': 'Gun (%) · full {0} {u}',
    'eq.title': 'Equipment · DCS editor options',
    'eq.full': 'when full',
    'lo.max': 'max {0}',
    'lo.notcarried': 'not carried',
    'lo.none.cm': 'No flares or chaff known for this type.',
    'lo.none.one': 'No known limit for: {0}.',
    'lo.pct': '{0}%',
    'lo.fuelbar': 'Fuel (%)',
    'set.charge': 'flares{fs} + chaff{cs} ≤ {n}',
    'set.charge.fl': 'flares × {k} ≤ {n}',
    'set.charge.ch': 'chaff × {k} ≤ {n}',
    'lo.refused.fuel': '⚠ Above the maximum: fuel {0} {u}, limit {1} {u}',
    'lo.refused.charge': '⚠ Above the maximum: {0} ({1} requested)',
    'lo.refused.bad': '⚠ Invalid value: {0}',
    'lo.imported': 'imported loadout',
    'lo.src.mine': 'my presets',
    'lo.src.imp': 'import',
    'lo.src.copy': 'copy',

    'w.left': '(left)',
    'w.right': '(right)',

    'pr.err': '{0}: unreadable — line {1} ({2})',
    'pr.mine': 'My presets ({0})',
    'pr.load': 'Load presets (.lua)',
    'pr.none': 'No preset. Compose a loadout and keep it under a name, or load a .lua file.',
    'pr.unsup': '{0}: aircraft “{1}” not handled.',
    'pr.added': '{0} preset(s) added to my presets.',
    'pr.report': '{0} preset(s) added',
    'pr.skipped': '{0} skipped: name already taken',
    'pr.delete': 'Remove',

    'err.code.unterminated-comment': 'unclosed comment',
    'err.code.unterminated-string': 'unclosed string',
    'err.code.unexpected-character': 'unexpected character',
    'err.code.unexpected-eof': 'unexpected end of file',
    'err.code.unexpected-token': 'unexpected token',
    'err.code.bad-structure': 'unexpected structure',

    'sum.route': 'route {0} pts',
    'sum.presets.one': '{0} preset',
    'sum.presets.many': '{0} presets',
    'sum.radios': 'radios {0} channels',
    'sum.radios.one': 'radios {0} channel',
    'sum.radios.var': 'radios vary',
    'sum.loadout': 'loadout {0}',
    'sum.loadout.custom': 'composed loadout',
    'sum.loadout.var': 'loadouts vary',
    'sum.livery': 'livery {0}',
    'sum.livery.var': 'liveries vary',
    'sum.type.pick': 'type to pick',
    'u.type.pick': '— to pick —',
    'u.type.none': 'No aircraft',
    'ac.helis': 'Helicopters',
    'ac.planes': 'Airplanes',
    'u.livery.none': 'No game livery for this type: the list only holds the liveries declared in the Wing window of HQ.',
    'rad.none': 'No radio is programmable in the mission editor for this type: no radios to set here.',
    'rad.band.none': 'band not checked for this type',
    'cmp.nopylon': 'This type has no loadout: no station, no weapon. Fuel, countermeasures and weight are still set here.',
    'u.notype': 'Pick the aircraft type to set its radios, loadout and livery.',
    'bar.no.type': 'Cannot export: pick each aircraft’s type ({0}, unit {1}).',

    'bar.start': 'To start: add a group.',
    'open.theatre.unknown': "This file is on a theatre Mission Plan does not know ({0}): it is not opened.",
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

    'ft.clear.title': 'Clear everything?',
    'ft.clear.text': 'The groups, the routes of every theatre, the reference points, drawings, symbols and layers, and all the datacards will be cleared from the Flight Configurator, the Route Planner and the Datacard Generator. HQ, the Briefing Generator and Recon Station do not change; your loadout presets, the theatre, the units and the settings stay. This cannot be undone.',
    'ft.clear.verb': 'Clear everything',
    'ft.clear.toast': 'Everything cleared: Flight Configurator, Route Planner, Datacard Generator.',
    'fl.remove.confirm.title': 'Remove the group “{0}”?',
    'fl.remove.confirm.text': 'This group is shared with the Route Planner and the Datacard Generator: it will be removed from all tools, its datacard included.',
    'ui.verb.change': 'Change',
    'ui.verb.remove': 'Remove',

    'fn.label': 'File name',
    'fn.cancel': 'Cancel',
    'fn.close': 'Close',
    'fn.export.title': 'Hand over my flight',
    'fn.export.go': 'Export',
    'rv.to': 'Send it to the Mission Commander, for HQ. It also opens in {0}, the in-flight map.',
    'rv.route': 'route',
    'rv.noroute': 'no route',
    'rv.radios': 'radios',
    'rv.loadouts': 'loadouts',
    'rv.kb.one': '1 kneeboard page',
    'rv.kb.many': '{0} kneeboard pages',
    'rv.mission': 'To the mission',
    'rv.file': 'Or as a file',
    'rv.go': 'Hand over',
    'rv.busy': 'Handing over…',
    'rv.mine': 'your flight {0} is already there: it will be replaced',
    'rv.also': 'you also handed over: {0}',

    'export.done': 'Package exported: {0}',

    'sum.groups.many': '{0} groups',

    'sec.kb': 'KNEEBOARD',
    'kb.pages.one': '1 page',
    'kb.pages.many': '{0} pages',
    'kb.dest.none': 'No page.',
    'kb.dest.one': 'In the kneeboard of the mission’s {0}, filed as “{1}_01”: every {0} pilot sees it.',
    'kb.dest.many': 'In the kneeboard of the mission’s {0}, filed as “{1}_01” to “{1}_{2}”: every {0} pilot sees them.',
    'kb.s.export': '{0} · made at export',
    'kb.s.kept': '{0} · kept in this browser',
    'kb.s.kept.f': '{0} · kept in this browser',
    'kb.s.sent': 'Sent from the {0} · lost on reload',
    'kb.s.lost': 'Sent from the {0} · lost: send it again',
    'kb.s.absent': '{0} · not in this browser',
    'kb.src.ac': 'DCS Airfield Charts',
    'kb.src.pdf': 'PDF, turned into an image',
    'kb.src.img': 'Image',
    'kb.up': 'Move up',
    'kb.down': 'Move down',
    'kb.rm': 'Remove this page',
    'kb.add.bg': '+ Briefing',
    'kb.add.dg': '+ Datacard',
    'kb.add.ac': '+ Charts…',
    'kb.add.file': '+ File…',
    'kb.note': 'Briefing and Datacard Generator pages are made at export, as they are at that moment; Charts and file pages (image or PDF) are kept in this browser. DCS reads images only: each PDF page becomes an image, and everything goes as JPEG.',
    'kb.line.many': 'Kneeboard: {0} pages',
    'kb.line.one': 'Kneeboard: 1 page',
    'kb.line.none': 'Kneeboard: no page',
    'kb.see': 'See the kneeboard ↓',
    'kb.t.bg': 'Briefing {0} — page {1}',
    'kb.untitled': 'untitled',
    'kb.t.dg': 'Datacard {0} — page {1} of {2}',
    'kb.t.pdf': '{0} — page {1} of {2}',
    'kb.stop': 'Kneeboard of {0}, page {1}: {2} can no longer be rendered ({3}). Nothing was exported.',
    'kb.why.nothing': 'the tool renders nothing',
    'kb.why.page': 'the page no longer exists',
    'kb.why.card': 'the card no longer exists',
    'kb.v.pkg': ' · as it will go in the package (JPEG 1,414 × 2,000)',
    'kb.v.prev': '← Previous',
    'kb.v.next': 'Next →',
    'kb.v.render': 'Rendering the page…',
    'kb.v.fail': 'This page can no longer be rendered ({0}).',
    'kb.v.shell': 'This page is made at export, in the suite.',
    'kb.v.absent': 'This page is not in this browser.',
    'kb.v.lost': 'Page lost on reload: send it again.',
    'kb.red.q': 'Kneeboard of {0}, page {1}: a locked time is not met ({2}). Export anyway?',
    'kb.red.go': 'Export',
    'bar.ok.kb.many': 'Ready to export: {0} — {1} kneeboard pages',
    'bar.ok.kb.one': 'Ready to export: {0} — 1 kneeboard page',
    'kb.missing': ' ({0} missing, exported without them)',
    'kb.missing.one': ' (1 missing, exported without it)',
    'kb.busy': 'Kneeboard pages {0}/{1}…',
    'kb.file.bad': '{0} cannot be read: neither an image nor a readable PDF.',
    'kb.pdf.max': '{0}: first 40 pages added out of {1}.',
    'kb.go.many': 'Add {0} pages',
    'kb.go.one': 'Add 1 page',
    'kb.bg.title': 'Briefing Generator pages',
    'kb.dg.title': 'A datacard from the Datacard Generator',
    'kb.dg.card': 'Datacard',
    'kb.dg.opt': '{0} — {1} pages',
    'kb.dg.opt.one': '{0} — 1 page',
    'kb.dg.page': 'p. {0}',
    'kb.pages': 'Pages',
    'kb.all': 'All',
    'kb.pick': 'Choose…',
    'kb.list.none': '{0}: no page.',
    'kb.fail': '⚠ Adding or exporting the kneeboard failed.',
    'bar.kb.dup': 'Two groups give the same name to their kneeboard pages: “{0}” and “{1}” ({2}). Rename one of them.',
    'kb.put.fail': '{0}: the page could not be kept in this browser (storage full or refused).',
}

CSS_COMMON = """
:root {
  --f-stencil:    'Stardos Stencil', 'Impact', 'Arial Narrow Bold', sans-serif;
  --f-typewriter: 'Roboto Mono', 'Courier New', monospace;
  --f-ui:         'Oswald', 'Arial Narrow', sans-serif;
  --amber:        #c0892a;
  --amber-dark:   #8a5e15;
  --green-radar:  #4f6b3a;
}

/* THÈMES — 4 identiques à Mission Plan */
body[data-theme="cw-nato"] {
  --paper: #d8c9a5; --paper-light: #e3d6b5; --paper-dark: #b8a77c;
  --ink: #1f1c16; --ink-faded: #463f30;
  --olive: #4a5230; --olive-dark: #2c321e; --olive-deep: #1a1e10;
  --khaki: #807454; --khaki-light: #a89a72;
  --rust: #7a3a20;
  --red-stamp: #a83524; --red-faded: #c4574a;
}
body[data-theme="cw-soviet"] {
  --paper: #d9cfb0; --paper-light: #e6ddc4; --paper-dark: #b5aa88;
  --ink: #1f1c16; --ink-faded: #463f30;
  --olive: #2f3a26; --olive-dark: #222b1b; --olive-deep: #151b10;
  --khaki: #3a4a2e; --khaki-light: #5a6a48;
  --rust: #6b2a20;
  --red-stamp: #841e1e; --red-faded: #a04040;
}
body[data-theme="modern-nato"] {
  --paper: #e8e3d8; --paper-light: #f0ece2; --paper-dark: #c8c0b0;
  --ink: #15181c; --ink-faded: #3a4048;
  --olive: #2a3038; --olive-dark: #1c2026; --olive-deep: #0e1014;
  --khaki: #5c6b7a; --khaki-light: #7a8a98;
  --rust: #2a2a2a;
  --red-stamp: #1a1a1a; --red-faded: #4a4a4a;
}
body[data-theme="modern-east"] {
  --paper: #cdc6b8; --paper-light: #ddd6c8; --paper-dark: #ada69a;
  --ink: #1a1610; --ink-faded: #3d3024;
  --olive: #3d3024; --olive-dark: #2a2018; --olive-deep: #1a140e;
  --khaki: #4a5238; --khaki-light: #6a7256;
  --rust: #5a1a1a;
  --red-stamp: #7a2424; --red-faded: #a04040;
}

* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { height: 100%; overscroll-behavior: none; }
button, input, select, textarea { font: inherit; cursor: pointer; }

body {
  font-family: var(--f-typewriter);
  background: var(--olive-deep);
  color: var(--paper);
  font-size: 13px;
  line-height: 1.5;
  -webkit-tap-highlight-color: transparent;
  -webkit-text-size-adjust: 100%;
}

/* ======== TOOLBAR ======== */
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
  color: var(--amber);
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
.tb-select {
  font-family: var(--f-ui);
  font-weight: 500;
  letter-spacing: 1px;
  font-size: 12px;
  text-transform: uppercase;
  background-color: var(--olive-dark);
  color: var(--amber);
  border: 1px solid var(--amber-dark);
  padding: 0 28px 0 10px;
  height: 36px;
  cursor: pointer;
  appearance: none;
  background-image: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 12 8'><path d='M1 1l5 5 5-5' fill='none' stroke='%23c0892a' stroke-width='2'/></svg>");
  background-repeat: no-repeat;
  background-position: right 8px center;
  background-size: 10px 6px;
  transition: all .15s;
  white-space: nowrap;
}
.tb-select:hover, .tb-select:focus-visible {
  background-color: var(--olive);
  border-color: var(--amber);
}
.tb-select option { background-color: var(--olive-dark); color: var(--paper); }
/* Le théâtre dans la barre : le libellé et la liste, mêmes règles qu'au Route Planner et au Datacard Generator (.tb-label, .tb-sel) */
.tb-label { font-family: var(--f-ui); font-size: 12px; font-weight: 500; letter-spacing: 0; color: var(--mp-text-2); text-transform: uppercase; flex: none; margin-left: 4px; white-space: nowrap; }
.tb-sel {
  font-family: var(--f-ui); font-weight: 700; letter-spacing: 1.5px; font-size: 12px; text-transform: uppercase;
  color: var(--amber); border: 1px solid var(--amber-dark); height: 40px; min-width: 44px;
  padding: 0 30px 0 12px; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 6px; flex: none; appearance: none; -webkit-appearance: none;
  background: var(--olive-dark) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%23c0892a' stroke-width='1.5'/%3E%3C/svg%3E") no-repeat right 11px center;
}
.tb-sel:hover, .tb-sel:focus-visible { border-color: var(--amber); }
.tb-sel option { background: var(--olive-dark); color: var(--paper); font-weight: 500; }

@@TBM_CSS@@

/* ---------- Filtres de la liste des vols au thème de l'interface (lot mp-listes-filtres-themees) ----------
   Le bouton fermé garde la boîte et le texte du <select> du filtre ; seul le chevron est dessiné (12 × 8, trait 1,6 px, couleur du texte,
   à 12 px du bord droit, 8 px sur un champ de moins de 120 px). La liste ouverte garde la police du champ. */
.fc-lo-line:empty { display: none; }

/* ---------- le menu « Affichage » : le bouton de la barre et son panneau, au style des listes de la barre (tbm-*) ; « Affichage » règle les unités, comme au Datacard Generator ---------- */
#btn-display { position: relative; color: var(--mp-text); border-color: var(--mp-line); padding-right: 12px; }
#btn-open { color: var(--mp-text); border-color: var(--mp-line); }
#btn-display:hover, #btn-display:focus-visible, #btn-open:hover, #btn-open:focus-visible { border-color: var(--mp-text-2); }
#btn-display.dsp-open { border-color: var(--mp-action); }
#btn-display .dsp-chev { width: 10px; height: 6px; }
#btn-display.dsp-open .dsp-chev { transform: rotate(180deg); }
.dsp-dot { position: absolute; top: -3px; right: -3px; width: 7px; height: 7px; border-radius: 50%; background: var(--amber); box-shadow: 0 0 0 2px var(--olive-deep); pointer-events: none; }
.dsp-dot[hidden] { display: none; }
.dsp-panel { max-height: min(80vh, 600px); min-width: 260px; padding-bottom: 6px; }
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
.mn-opt[aria-disabled="true"] { color: var(--khaki-light); cursor: not-allowed; opacity: .7; }
.mn-opt[aria-disabled="true"]:hover { background: none; color: var(--khaki-light); }
.dsp-opt { outline: none; color: var(--mp-text-2); }
.dsp-opt:focus-visible { background: var(--olive); color: color-mix(in srgb, var(--amber) 55%, #fff); }
.tb-lang-btn {
  background: transparent;
  border: 1px solid var(--khaki);
  color: var(--paper);
  height: 36px;
  min-width: 40px;
  padding: 0 8px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 18px;
  transition: all .15s;
}
.tb-lang-btn:hover, .tb-lang-btn:focus-visible {
  background: var(--olive);
  border-color: var(--amber);
}
/* bouton de la barre : icône seule (le module y ajoute le libellé) */
.tb-btn {
  background: transparent;
  border: 1px solid var(--khaki);
  color: var(--paper);
  height: 36px;
  width: 40px;
  padding: 0;
  cursor: pointer;
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: all .15s;
}
.tb-btn:hover, .tb-btn:focus-visible {
  background: var(--olive);
  border-color: var(--amber);
  color: var(--amber);
}
.tb-btn:active { transform: translateY(1px); }
.tb-btn svg { width: 16px; height: 16px; flex-shrink: 0; }
.tb-spacer { flex: 1; }
@media (max-width: 479.98px) {
  .toolbar { gap: 6px; padding-left: max(8px, env(safe-area-inset-left)); padding-right: max(8px, env(safe-area-inset-right)); }
  .tb-brand { min-width: 0; }
  .tb-brand-sub, .tb-sep { display: none; }
  .tb-brand-main { font-size: 13px; letter-spacing: 2px; }
  .tb-btn { width: 36px; }
  .tb-select { font-size: 12px; letter-spacing: .5px; padding: 0 22px 0 8px; background-position: right 6px center; }
  .tb-select.tbm-trigger { min-width: 0; flex: 0 1 auto; }
  .tb-lang-btn { min-width: 36px; padding: 0 4px; }
}

/* ======== MAIN LAYOUT ======== */
.app {
  position: fixed;
  top: var(--mp-top, 60px); bottom: 0; left: 0; right: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  background: var(--olive-deep);
}

/* ======== EDITOR ======== */
.editor {
  max-width: 800px;
  margin: 0 auto;
  padding: 20px 16px 80px 16px;
  color: var(--paper);
}

/* FIELDS */
.ed-field { display: flex; flex-direction: column; gap: 5px; }
.ed-field label {
  font-family: var(--f-ui);
  font-weight: 500;
  font-size: 12px;
  letter-spacing: 1.8px;
  text-transform: uppercase;
  color: var(--amber);
  display: flex; align-items: center; gap: 6px;
}
.ed-field label::before { content: ''; flex: none; width: 6px; height: 2px; background: var(--rust); }
.ed-field input[type=text] {
  background: var(--mp-field-bg);
  border: 1px solid var(--khaki);
  border-left: 3px solid var(--amber-dark);
  font-family: var(--f-typewriter);
  font-size: 13px;
  color: var(--mp-field-fg);
  padding: 10px 11px;
  min-height: 44px;
  transition: all .15s;
  width: 100%;
}
.ed-field input:focus {
  border-left-color: var(--red-stamp);
  box-shadow: 0 0 0 1px var(--amber);
}
.miz-btn {
  display: inline-flex; align-items: center; gap: 6px;
  font-family: var(--f-stencil); font-size: 12px;
  letter-spacing: .05em; padding: 9px 14px;
  border: 1px solid var(--khaki); border-radius: 3px;
  background: rgba(0,0,0,.2); color: var(--paper-light);
  cursor: pointer; transition: background .15s;
  text-transform: uppercase;
}
.miz-btn:hover { background: var(--olive); border-color: var(--amber); color: var(--amber); }
.miz-btn.primary { border-color: var(--amber); color: var(--amber); }
.miz-btn.primary:hover { background: var(--amber-dark); color: var(--paper-light); }
.miz-btn-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
.miz-btn:disabled { opacity: .4; cursor: default; }
.miz-btn:disabled:hover { background: rgba(0,0,0,.2); border-color: var(--khaki); color: var(--paper-light); }
.miz-btn.primary:disabled:hover { border-color: var(--amber); color: var(--amber); }
"""

# ---------- CSS propre au module ----------
CSS_FC = r"""
/* ======== FENÊTRE « NOM DU FICHIER » ======== */

/* ======== FLIGHT CONFIGURATOR ======== */
/* L'accent du module : UNE variable, --fc (au shell, --a-fc). Il colore le bandeau, le bouton principal, le focus, les puces actives et le logo F·C. */
:root { --fc: #D0784A; --mp-accent: #D0784A; }
body[data-theme] {
  --fc-dark: color-mix(in srgb, var(--fc) 62%, #000);
  --fc-dim: color-mix(in srgb, var(--fc) 26%, transparent);
  --pk-ok: var(--fc);
  --cmp-frame: #1f1f1f; --cmp-strip: #151a1f;
}

/* ---------- Barre du haut : même méthode que HQ et le Datacard Generator ---------- */
.toolbar { border-bottom-color: var(--fc); }
.tb-brand-main { color: #d5865c; }
.tb-brand-short { color: var(--fc); }
.tb-brand-short { display: none; font-family: var(--f-stencil); font-size: 16px; font-weight: 700; letter-spacing: 3px; }
.tb-btn { width: auto; height: 38px; min-width: 38px; padding: 0 12px; gap: 6px; font-family: var(--f-ui); font-weight: 500; letter-spacing: 1.5px; font-size: 12px; text-transform: uppercase; white-space: nowrap; }
.tb-btn:hover, .tb-btn:focus-visible, .tb-lang-btn:hover, .tb-lang-btn:focus-visible { border-color: var(--fc); }
.tb-btn:hover, .tb-btn:focus-visible { color: var(--fc); }
.tb-btn:disabled { opacity: .4; cursor: default; }
.tb-btn:disabled:hover { background: transparent; border-color: var(--khaki); color: var(--paper); }
.tb-btn.danger:hover { background: var(--rust); border-color: var(--red-faded); color: var(--paper-light); }
/* Seuils mesurés dans le shell (il ajoute à la barre un bouton de retour de 40 ou 119 px, et le tampon de l'escadre « TEST WING »), en français et en anglais, en paysage et en portrait (lot mp-ui-disposition-b : « Ouvrir ▾ » remplace « Ouvrir » et « Importer » ;
   la barre tient sans défiler dès 553 px, sauf de 720 à 792 px où le tampon du shell s'ajoute ; chaque seuil est la plus petite largeur où elle tient avec ce qui précède) : libellés entiers dès 1179 px (le français est le plus large),
   les mêmes libellés aux marges resserrées dès 1133 px (plus de libellé court ; les marges le restent sous 1 600 px, le grand écran), icône seule en dessous ; le titre et la version dès 1468 px, le tampon de décor dès 1677 px ; le sigle reste visible à toutes les largeurs.
   La liste du théâtre (lot mp-theatre-unique) a déplacé de 179 px les seuils du titre et du tampon de décor, de 290 px ceux des libellés entiers et resserrés (théâtre « Caucase », mesuré dans le shell, en français et en anglais, sans dépassement de 900 à 1900 px). */
@media (max-width: 1599.98px) { .tb-btn { padding: 0 9px; letter-spacing: 1px; } }
@media (max-width: 479.98px) { .toolbar { gap: 3px; } .tb-btn { width: 34px; min-width: 34px; } .tb-select { max-width: 64px; padding: 0 18px 0 6px; } .tb-lang-btn { min-width: 34px; padding: 0 2px; } }
.toolbar.tb-st5 #btn-display { width: auto; min-width: 44px; padding-left: 12px; padding-right: 12px; }
@media (max-width: 479.98px) { .toolbar.tb-st5 #btn-display { padding-left: 8px; } }
/* « Affichage » à l'icône seule (étape 4 de la réduction de la barre, règle commune) perd aussi son chevron, comme sous 720 px dans la suite ; les écarts se resserrent à l'étape 6 (règle commune) */
/* La liste du théâtre : le libellé « Théâtre » cède la place sous 720 px (règle commune, bloc d'interface commun ; la liste garde son nom accessible) ; sous 480 px la liste se resserre (texte entier jusqu'à 96 px, puis coupé)
   et la liste du thème de l'interface quitte la barre (le thème se règle au tableau du shell, qui le propage) : sans cela la barre défile de 21 à 28 px à 412 px */
@media (max-width: 479.98px) { .tb-sel { padding: 0 20px 0 6px; font-size: 12px; letter-spacing: .5px; background-position: right 6px center; flex: none; max-width: 79px; } .tb-select.tbm-trigger { display: none; } }

/* Tampon de décor : le style de celui du Briefing Generator, en anglais dans les deux langues ; il ne s'affiche que quand la barre a la place. */
.tb-brand-sub { font-weight: 500; }
.tb-classif { font-family: var(--f-stencil); font-weight: 400; font-size: 12px; letter-spacing: 2px; color: var(--red-faded); border: 1px solid var(--red-faded); padding: 4px 10px; white-space: nowrap; flex-shrink: 0; }

/* ---------- Page : état de l'export, deux colonnes, blocs ---------- */
.editor { max-width: 1840px; }
#fc-status { position: sticky; top: 0; z-index: 5; }       /* le bandeau est .ui-bandeau (neutre, .ok, .err) ; ici seulement sa place */
/* Le bandeau « les groupes sont sur un autre théâtre » (lot mp-theatre-unique) : le style des avertissements de la fiche (.rt-warn), deux boutons de la suite */
.fc-tc { margin: 0 0 12px; padding: 10px 12px; background: var(--olive-dark); border: 1px solid var(--khaki); border-left: 3px solid var(--amber); }
.fc-tc[hidden] { display: none; }
.fc-tc .rt-note { margin: 0; }
.fc-tc .miz-btn-row { margin-top: 10px; }
.fc-cols { display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; align-items: start; }
.fc-cols > * { min-width: 0; }
@media (min-width: 1024px) { .fc-cols { grid-template-columns: minmax(0, 1fr) minmax(0, 1.12fr); } }
.fc-block { border: 1px solid var(--khaki); background: rgba(20,24,12,.5); }
details.fc-block:not([open]) > .fc-bh { border-bottom: 0; }
#col-presets > .fc-block, #col-kb > .fc-block { margin-top: 16px; }
.fc-bh { padding: 11px 14px; background: linear-gradient(90deg, var(--olive) 0%, var(--olive-dark) 100%); font-family: var(--f-stencil); font-size: 13px; letter-spacing: 2px; color: var(--amber); border-bottom: 1px solid var(--fc); min-height: 44px; display: flex; align-items: center; gap: 6px; }
.fc-bh .fc-count { font-family: var(--f-typewriter); font-size: 12px; letter-spacing: 0; color: var(--paper); }
.fc-bc { padding: 14px; display: flex; flex-direction: column; gap: 12px; }
.fc-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 10px; align-items: end; }
.fc-row3 { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px; }
.fc-row4 { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; }
.fc-row > *, .fc-row3 > *, .fc-row4 > *, .fc-set > * { min-width: 0; }
.snap-flight-tag { font-family: var(--f-ui); font-weight: 500; font-size: 12px; padding: 2px 6px; border-radius: 2px; background: var(--olive); color: var(--paper-light); text-transform: uppercase; letter-spacing: 1px; white-space: nowrap; }
.pk-x { flex: none; min-width: 36px; min-height: 36px; background: none; border: 0; color: var(--mp-text-2); font-size: 16px; cursor: pointer; }
.pk-x:hover, .pk-x:focus-visible { color: var(--amber); }
.pk-chk { display: inline-flex; align-items: center; gap: 8px; min-height: 36px; cursor: pointer; font-family: var(--f-typewriter); font-size: 12px; }
.pk-chk.off { opacity: .4; cursor: default; }
.miz-btn { min-height: 44px; }
.miz-btn.primary { background: transparent; border-color: var(--mp-action); color: var(--mp-action); }       /* l'action hors de la barre : l'ambre d'action, au trait */
.miz-btn.primary:hover { background: var(--fc-dark); color: var(--paper-light); }
.miz-btn.primary:disabled:hover { background: transparent; border-color: var(--mp-action); color: var(--mp-action); }
.miz-btn.fc-small { min-height: 36px; }
.fc-small { padding: 6px 12px; font-size: 12px; }
.fc-msg { font-family: var(--f-typewriter); font-size: 12px; color: var(--mp-warn); margin-top: 6px; word-break: break-word; }
.fc-msg:empty { display: none; }

/* ---------- Champs : listes au thème de l'interface (même composant que la barre), nombres ---------- */
.fc-sel.tbm-trigger.tbm-field {
  display: block; position: relative; contain: inline-size; text-align: left; letter-spacing: normal; text-transform: none; font-weight: 400;
  box-sizing: border-box; width: 100%; min-width: 0; min-height: 44px; padding: 0 34px 0 11px; margin: 0; cursor: pointer;
  font-family: var(--f-typewriter); font-size: 13px; line-height: 42px;
  background: var(--mp-field-bg); color: var(--mp-field-fg);
  border: 1px solid var(--khaki); border-left: 3px solid var(--amber-dark); border-radius: 0;
}
.fc-sel.tbm-trigger.tbm-field::after {
  content: ''; position: absolute; right: 12px; top: 50%; width: 12px; height: 8px; margin-top: -4px; pointer-events: none;
  background: var(--mp-field-hint);
  -webkit-mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8'%3E%3Cpath d='M1 1.5l5 5 5-5' fill='none' stroke='%23000' stroke-width='1.6'/%3E%3C/svg%3E") center / 12px 8px no-repeat;
  mask: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8'%3E%3Cpath d='M1 1.5l5 5 5-5' fill='none' stroke='%23000' stroke-width='1.6'/%3E%3C/svg%3E") center / 12px 8px no-repeat;
}
.fc-sel.tbm-trigger.tbm-field .tbm-lbl { margin: 0; padding: 0; line-height: 42px; }
.fc-sel.tbm-trigger.tbm-field .tbm-lbl::after { display: none; }
.fc-sel.tbm-trigger.tbm-field:focus { border-left-color: var(--red-stamp); box-shadow: 0 0 0 1px var(--fc); }
.fc-sel.tbm-trigger.tbm-field:disabled { opacity: .5; cursor: default; }
.tbm-panel.tbm-p-field .tbm-opt { white-space: normal; line-height: 1.3; padding-top: 8px; padding-bottom: 8px; word-break: break-word; }
.ed-field input[type=text] { min-width: 0; }
.ed-field input.bad, .fc-ch input.bad { border-color: var(--mp-warn); border-left-color: var(--mp-warn); }
.fc-ch input:not([type=checkbox]), .fc-set input[type=number] {
  background: var(--mp-field-bg); border: 1px solid var(--khaki); border-left: 3px solid var(--amber-dark);
  font-family: var(--f-typewriter); font-size: 13px; color: var(--mp-field-fg); padding: 6px 8px; width: 100%; min-width: 0; border-radius: 0;
  -moz-appearance: textfield; appearance: textfield;
}
.fc-ch input:not([type=checkbox]) { min-height: 44px; }
.fc-set input[type=number] { min-height: 44px; }
.fc-ch input:not([type=checkbox]):focus, .fc-set input[type=number]:focus { border-left-color: var(--red-stamp); box-shadow: 0 0 0 1px var(--fc); }
.fc-ch input::-webkit-outer-spin-button, .fc-ch input::-webkit-inner-spin-button, .fc-set input::-webkit-outer-spin-button, .fc-set input::-webkit-inner-spin-button { -webkit-appearance: none; margin: 0; }
.fc-set input:disabled { opacity: .5; }
/* la barre du carburant : piste et curseur aux couleurs du thème (--khaki, --paper-light), la part pleine à l'accent du module (--fc) ; l'élément fait 34 px de haut pour se prendre au doigt */
.fc-bar { display: flex; align-items: center; gap: 8px; margin-top: 4px; }
.fc-pct { flex: none; min-width: 3.6em; text-align: right; font-family: var(--f-typewriter); font-size: 12px; color: var(--paper-light); font-variant-numeric: tabular-nums; }
.fc-range { -webkit-appearance: none; appearance: none; flex: 1 1 auto; min-width: 0; width: 100%; height: 34px; margin: 0; padding: 0; background: transparent; cursor: pointer; touch-action: pan-y; }
.fc-range:focus-visible { outline: 2px solid var(--amber); outline-offset: 2px; }
.fc-range::-webkit-slider-runnable-track { height: 8px; border: 1px solid var(--khaki); border-radius: 0; background: linear-gradient(to right, var(--fc) 0, var(--fc) var(--p, 100%), var(--olive-dark) var(--p, 100%), var(--olive-dark) 100%); }
.fc-range::-webkit-slider-thumb { -webkit-appearance: none; appearance: none; width: 24px; height: 24px; margin-top: -9px; border-radius: 50%; background: var(--paper-light); border: 3px solid var(--fc); box-shadow: 0 1px 3px rgba(0,0,0,.6); }
.fc-range::-moz-range-track { height: 8px; border: 1px solid var(--khaki); border-radius: 0; background: var(--olive-dark); }
.fc-range::-moz-range-progress { height: 8px; background: var(--fc); }
.fc-range::-moz-range-thumb { width: 18px; height: 18px; border-radius: 50%; background: var(--paper-light); border: 3px solid var(--fc); box-shadow: 0 1px 3px rgba(0,0,0,.6); }
.fc-range:disabled { opacity: .4; }

/* ---------- Un vol ---------- */
.fc-list { display: flex; flex-direction: column; gap: 12px; }
.fc-flight { border: 1px solid var(--khaki); border-radius: 3px; padding: 10px 12px 12px; background: rgba(0,0,0,.15); }
.fc-fhead, .fc-uhead { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 8px; }
.fc-fhead .pk-x, .fc-uhead .pk-x { margin-left: auto; margin-right: -8px; }
.fc-fhead .pk-x { min-width: 44px; min-height: 44px; }
.fc-flight.folded .fc-fhead { margin-bottom: 0; }
.fc-fold { display: flex; align-items: center; gap: 8px; min-height: 44px; min-width: 0; flex: 0 1 auto; padding: 0 4px 0 0; background: none; border: 0; cursor: pointer; text-align: left; color: inherit; }
.fc-fold:focus-visible { outline: 2px solid var(--amber); outline-offset: 2px; }
.fc-chev { flex: none; width: 0; height: 0; border-left: 7px solid var(--mp-action); border-top: 5px solid transparent; border-bottom: 5px solid transparent; transition: transform .2s; margin: 0 4px; }
.fc-fold[aria-expanded="true"] .fc-chev { transform: rotate(90deg); }
.fc-ftitle { font-family: var(--f-stencil); font-size: 13px; letter-spacing: 1.5px; color: var(--amber); text-transform: uppercase; word-break: break-word; min-width: 0; }
/* replié, l'en-tête garde le titre et le résumé du vol sur une ligne (les pastilles de l'appareil et du nombre d'unités passent dans le résumé) */
.fc-fsum { display: none; flex: 1 1 calc(100% - 24px); min-width: 0; order: 9; margin: -2px 0 2px 24px; font-family: var(--f-typewriter); font-size: 12px; line-height: 1.4; color: var(--mp-text-2); overflow-wrap: anywhere; }
.fc-flight.folded .fc-fsum { display: block; }
.fc-flight.folded .fc-fhead .snap-flight-tag { display: none; }
.fc-fbody[hidden] { display: none; }
.fc-route { display: flex; align-items: center; gap: 8px 12px; flex-wrap: wrap; margin-top: 10px; padding: 6px 10px; border: 1px dashed rgba(128,116,84,.6); font-family: var(--f-typewriter); font-size: 12px; color: var(--paper); }
.fc-route.none { color: var(--mp-text-2); border-color: rgba(128,116,84,.35); }
.fc-route-t { min-width: 0; word-break: break-word; flex: 1 1 200px; }
.fc-units { display: grid; grid-template-columns: minmax(0, 1fr); gap: 10px; margin-top: 12px; }
.fc-unit { border: 1px solid rgba(128,116,84,.55); border-left: 3px solid var(--amber-dark); padding: 8px 10px 10px; background: rgba(0,0,0,.12); }
.fc-unit.sel { border-left-color: var(--fc); background: var(--fc-dim); box-shadow: 0 0 0 1px var(--fc); }
.fc-nounit { display: flex; align-items: center; min-height: 44px; box-sizing: border-box; border: 1px dashed rgba(128,116,84,.6); border-left: 3px solid var(--amber-dark); padding: 6px 10px; font-family: var(--f-typewriter); font-size: 12px; color: var(--mp-text-2); cursor: pointer; }
.fc-nounit.sel { border-left-color: var(--fc); background: var(--fc-dim); box-shadow: 0 0 0 1px var(--fc); color: var(--paper); }
.fc-uhead { margin-bottom: 6px; }
.fc-uhead.ui-fa-on.ui-fa-on { padding-right: 0; }
/* L'icône des unités se pose avant le ✕, qui reste le dernier élément à droite de l'en-tête ; l'en-tête fait 36 px, l'icône commune 44 : elle déborde de 4 px de chaque côté, comme la flèche de repli */
.fc-uhead > .ui-foldic { position: static; order: 1; flex: none; margin: -4px 0 -4px auto; }
.fc-uhead.ui-fa-on .pk-x { order: 2; margin-left: 0; }
/* la flèche de l'unité : le dessin de celle du groupe (.fc-chev), une cible de 44 px ; repliée, la carte garde son en-tête et une ligne de résumé */
.fc-ufold { display: flex; align-items: center; justify-content: center; flex: none; min-width: 44px; min-height: 44px; margin: -8px 0 -8px -12px; padding: 0; background: none; border: 0; cursor: pointer; color: inherit; }
.fc-ufold:focus-visible { outline: 2px solid var(--amber); outline-offset: 2px; }
.fc-ufold[aria-expanded="true"] .fc-chev { transform: rotate(90deg); }
.fc-usum { display: none; margin: 0 0 2px 26px; font-family: var(--f-typewriter); font-size: 12px; line-height: 1.4; color: var(--mp-text-2); overflow-wrap: anywhere; min-width: 0; }
.fc-unit.folded .fc-usum { display: block; }
.fc-unit.folded .fc-uhead { margin-bottom: 2px; }
.fc-ubody[hidden] { display: none; }
.fc-utitle { font-family: var(--f-stencil); font-size: 12px; letter-spacing: 1px; color: var(--paper); text-transform: uppercase; }
.fc-sub { margin-top: 10px; border-top: 1px solid rgba(128,116,84,.45); }
.fc-sub > summary { cursor: pointer; list-style: none; display: flex; align-items: center; gap: 8px; min-height: 44px; user-select: none; font-family: var(--f-stencil); font-size: 12px; letter-spacing: 1.5px; color: var(--amber); text-transform: uppercase; }
.fc-sub > summary::-webkit-details-marker, .fc-post > summary::-webkit-details-marker { display: none; }
.fc-sub > summary.ui-fold-head::before, .fc-post > summary.ui-fold-head::before { margin: 0 4px; }
.fc-sub .fc-sum, .fc-post .fc-sum { font-family: var(--f-typewriter); font-weight: 400; font-size: 12px; letter-spacing: 0; text-transform: none; color: var(--mp-text-2); min-width: 0; word-break: break-word; }
.fc-sub > .fc-subc { padding: 2px 0 6px; display: flex; flex-direction: column; gap: 10px; }
.fc-posts { display: grid; grid-template-columns: minmax(0, 1fr); gap: 8px; }
.fc-post { border: 1px solid rgba(128,116,84,.4); background: rgba(0,0,0,.12); }
.fc-post > summary { cursor: pointer; list-style: none; display: grid; grid-template-columns: auto minmax(0, 1fr); align-items: center; column-gap: 8px; min-height: 44px; padding: 3px 10px; user-select: none; font-family: var(--f-ui); font-weight: 500; font-size: 12px; letter-spacing: 1px; color: var(--paper); text-transform: uppercase; }
.fc-post > summary.ui-fold-head::before { grid-column: 1; grid-row: 1 / span 2; }
.fc-ptop { grid-column: 2; display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 8px; min-width: 0; word-break: break-word; }
.fc-band { grid-column: 2; font-family: var(--f-typewriter); font-weight: 400; font-size: 12px; letter-spacing: 0; text-transform: none; color: var(--mp-text-2); min-width: 0; word-break: break-word; }
.fc-flag { color: var(--mp-warn) !important; }
.fc-flag:empty { display: none; }
.fc-post > .fc-postc { padding: 4px 10px 10px; }
.fc-chans { display: grid; grid-template-columns: repeat(auto-fill, minmax(104px, 1fr)); gap: 6px 8px; }
.fc-ch { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.fc-ch label { font-family: var(--f-ui); font-weight: 500; font-size: 12px; letter-spacing: 1.2px; text-transform: uppercase; color: var(--mp-text-2); }
.fc-lo-sum { display: flex; align-items: center; gap: 8px 12px; flex-wrap: wrap; margin-top: 10px; padding-top: 8px; border-top: 1px solid rgba(128,116,84,.45); }
.fc-see { background: none; border: 0; padding: 6px 2px; min-height: 34px; font-family: var(--f-typewriter); font-size: 12px; color: var(--fc); text-decoration: underline; cursor: pointer; }
@media (min-width: 1024px) { .fc-see { display: none; } }
.fc-lo-k { font-family: var(--f-stencil); font-size: 12px; letter-spacing: 1.5px; color: var(--amber); text-transform: uppercase; }
.fc-lo-v { font-family: var(--f-typewriter); font-size: 12px; color: var(--paper); flex: 1 1 160px; min-width: 0; word-break: break-word; }

/* ---------- Le bloc ROUTE : choisir une route du Route Planner, la voir en croquis sur papier, caps magnétiques et distances ----------
   La feuille garde ses variables de thème (--paper-light, --ink, --red-stamp…) ; rien en dur hors des rgba du quadrillage et de l'ombre. */
#blk-route { margin-bottom: 16px; }
#blk-route[hidden] { display: none; }
#blk-route .miz-btn.fc-small { min-height: 44px; }
.rt-note { margin: 0; font-family: var(--f-typewriter); font-size: 13px; line-height: 1.5; color: var(--paper); }
.rt-note.rt-warn { color: var(--amber); }
.rt-h { margin: 4px 0 -2px; font-family: var(--f-ui); font-weight: 500; font-size: 12px; letter-spacing: 2px; text-transform: uppercase; color: var(--amber); }
.rt-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 12px; }
.rt-grid > * { min-width: 0; }
.rt-card { display: flex; flex-direction: column; align-items: stretch; gap: 6px; min-height: 44px; padding: 6px; text-align: left; background: rgba(0,0,0,.25); border: 1px solid var(--khaki); border-radius: 0; color: var(--paper); cursor: pointer; }
.rt-card:hover, .rt-card:focus-visible { border-color: var(--amber); }
.rt-card.on { border-color: var(--fc); box-shadow: 0 0 0 1px var(--fc); }
.rt-card:disabled { opacity: .5; cursor: default; }
.rt-card:disabled:hover { border-color: var(--khaki); }
.rt-cn { font-family: var(--f-ui); font-weight: 500; font-size: 16px; letter-spacing: 1px; line-height: 1.25; text-transform: uppercase; color: var(--paper-light); overflow-wrap: anywhere; }
.rt-cm { font-family: var(--f-typewriter); font-size: 12px; color: var(--mp-text-2); }
.rt-card .rt-tag { align-self: flex-start; max-width: 100%; overflow-wrap: anywhere; white-space: normal; }
.rt-tag.full { background: var(--olive); border-color: var(--olive); color: var(--paper-light); }
.rt-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 14px; }
.rt-hl { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 12px; min-width: 0; flex: 1 1 240px; }
.rt-chip { display: inline-block; box-sizing: border-box; width: 18px; height: 18px; margin: 0 8px 2px 0; border-radius: 3px; vertical-align: middle; text-align: center; font: 700 12px/18px var(--f-ui); letter-spacing: 0; text-transform: none; color: #f4ecd8; }
.rt-name { font-family: var(--f-ui); font-weight: 500; font-size: 24px; letter-spacing: 1px; line-height: 1.2; text-transform: uppercase; color: var(--paper-light); overflow-wrap: anywhere; }
.rt-sub { font-family: var(--f-typewriter); font-size: 12px; color: var(--mp-text-2); }
.rt-hb { display: flex; flex-wrap: wrap; gap: 8px; }
.rt-mini, .rt-thumb { display: block; background-color: var(--paper-light); background-image: linear-gradient(rgba(70,63,48,.09) 1px, transparent 1px), linear-gradient(90deg, rgba(70,63,48,.09) 1px, transparent 1px); background-size: 12px 12px; border: 1px solid var(--paper-dark); }
.rt-mini > svg, .rt-thumb > svg { display: block; width: 100%; height: auto; }
.rt-thumb { flex: none; width: 64px; height: 40px; background-size: 8px 8px; overflow: hidden; }
.fc-route .fc-see { min-height: 44px; }
.rt-paper { position: relative; background-color: var(--paper-light); background-image: linear-gradient(rgba(70,63,48,.09) 1px, transparent 1px), linear-gradient(90deg, rgba(70,63,48,.09) 1px, transparent 1px); background-size: 22px 22px; border: 1px solid var(--paper-dark); box-shadow: 2px 3px 0 rgba(0,0,0,.45); transform: rotate(-0.4deg); margin: 4px 0 6px; }
.rt-paper > svg { display: block; max-width: 100%; }
.rt-svg text { font-family: var(--f-typewriter); }
.rt-leg { fill: none; stroke: var(--ink); stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
.rt-leg2 { fill: none; stroke: var(--ink-faded); stroke-width: 1; stroke-linecap: round; opacity: .45; }
.rt-arr { fill: none; stroke: var(--ink); stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
.rt-pt { fill: none; stroke: var(--ink); stroke-width: 1.8; }
.rt-start { fill: var(--red-stamp); }
.rt-m .rt-leg { stroke-width: 1.5; }
.rt-m .rt-leg2 { stroke-width: .8; }
.rt-m .rt-arr { stroke-width: 1.2; }
.rt-m .rt-pt { stroke-width: 1.2; }
.rt-lbl { font-size: 12px; fill: var(--ink); stroke: var(--paper-light); stroke-width: 4px; stroke-linejoin: round; paint-order: stroke; }
.rt-con { fill: none; stroke: var(--ink-faded); stroke-width: 1; }
.rt-hd { font-size: 11px; fill: var(--red-stamp); stroke: var(--paper-light); stroke-width: 3px; stroke-linejoin: round; paint-order: stroke; text-anchor: middle; }
.rt-num circle { fill: var(--paper-light); stroke: var(--red-stamp); stroke-width: 1.2; }
.rt-num text { font-size: 10px; fill: var(--red-stamp); text-anchor: middle; }
.rt-svg .rt-gn { font-family: var(--f-stencil); font-weight: 400; font-size: 13px; letter-spacing: 2px; text-transform: uppercase; fill: var(--ink-faded); }
.rt-north line, .rt-north path, .rt-scale path { fill: none; stroke: var(--ink); stroke-width: 1.6; stroke-linecap: round; stroke-linejoin: round; }
.rt-svg .rt-nn { font-family: var(--f-stencil); font-weight: 400; font-size: 16px; fill: var(--ink); text-anchor: middle; }
.rt-scale text { font-size: 12px; fill: var(--ink); }
.rt-tab { width: 100%; border-collapse: collapse; font-family: var(--f-typewriter); font-size: 13px; color: var(--paper); }
.rt-tab th { padding: 8px 6px; text-align: left; font-family: var(--f-ui); font-weight: 500; font-size: 12px; letter-spacing: 2px; text-transform: uppercase; color: var(--amber); border-bottom: 1px solid var(--khaki-light); }
.rt-tab td { padding: 7px 6px; border-bottom: 1px dashed rgba(128,116,84,.55); overflow-wrap: anywhere; }
.rt-tab .rt-n { width: 2.2em; color: var(--mp-text-2); }
.rt-tab .rt-r { text-align: right; white-space: nowrap; }
.rt-tab .rt-tot td { border-bottom: 0; }
@media (max-width: 719.98px) { .rt-name { font-size: 24px; } .rt-tab { font-size: 12px; } }

/* ---------- L'emport : la vue de face de Mission Tools (Loadout Editor), reprise ---------- */
.fc-back { display: none; align-self: flex-start; min-height: 40px; padding: 0 4px; background: none; border: 0; font-family: var(--f-typewriter); font-size: 13px; color: var(--fc); text-decoration: underline; cursor: pointer; }
.fc-back:focus-visible { outline: 2px solid var(--amber); outline-offset: 2px; }
@media (max-width: 1023.98px) { .fc-back { display: inline-flex; align-items: center; } }
.cmp-top { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; align-items: end; }
.cmp-top > * { min-width: 0; }
.cmp-acts { align-items: flex-end; }
.cmp-acts > .ed-field { flex: 1 1 220px; min-width: 0; }
.cmp-for { font-family: var(--f-typewriter); font-size: 13px; color: var(--paper-light); word-break: break-word; display: flex; flex-wrap: wrap; gap: 4px 8px; align-items: center; }
.fc-lo-line { display: flex; flex-wrap: wrap; gap: 6px 10px; align-items: center; font-family: var(--f-typewriter); font-size: 12px; color: var(--mp-text-2); }
#cmp-wrap { position: relative; }
.cmp-view { position: relative; background: var(--cmp-frame); padding: 26px 14px 30px; border-radius: 4px; }
.cmp-wrap-strip .cmp-view { border-radius: 4px 4px 0 0; }
.cmp-svgbox { position: relative; margin: 0 auto; width: min(100%, calc(52vh * var(--r))); }
.cmp-svgbox > svg { display: block; width: 100%; height: auto; }
.cmp-svgbox svg [stroke]:not([stroke="none"]) { stroke: var(--paper); }
.cmp-svgbox svg [fill="#ffffff"] { fill: var(--cmp-frame); }
/* le « i » du crédit (credits_block.py) est en haut à droite de la vue, comme au Loadout Editor de Mission Tools : la vue lui laisse sa marge haute, aucun trait ne passe dessous */
.cmp-credit { position: absolute; right: 4px; top: 4px; z-index: 4; display: flex; font-family: var(--f-typewriter); font-size: 12px; line-height: 1.3; color: var(--khaki-light); background: var(--cmp-frame); padding: 0; }
#cmp-leads { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; z-index: 2; overflow: visible; }
#cmp-leads path { fill: none; stroke: var(--fc); stroke-width: 1.4; stroke-dasharray: 5 4; opacity: .9; }
#cmp-leads path.on { stroke-width: 2.4; opacity: 1; }
#cmp-leads circle { fill: #1b2228; stroke: var(--fc); stroke-width: 2; }
.cmp-strip { position: relative; height: 58px; background: var(--cmp-strip); border-top: 1px solid var(--khaki); border-radius: 0 0 4px 4px; }
.cmp-st { position: absolute; top: 6px; transform: translateX(-50%); width: calc(100% / var(--n) - 6px); min-width: 0; text-align: center; padding: 3px 2px; background: var(--cmp-frame); border: 1px solid var(--khaki); border-radius: 3px; cursor: pointer; z-index: 3; }
.cmp-st .n { display: block; font-family: var(--f-typewriter); font-size: 12px; color: var(--mp-text-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cmp-st .w { display: block; font-family: var(--f-typewriter); font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: var(--paper-light); }
.cmp-st.has { border-color: var(--khaki-light); }
.cmp-st.sel, .cmp-st.sel.has { border-color: var(--fc); box-shadow: 0 0 0 2px var(--fc-dim); }
.cmp-st.sel .n { color: var(--fc); }
.cmp-st:focus-visible { outline: 2px solid var(--amber); outline-offset: 2px; }
/* étroit : la rangée ne porte que les numéros (les armes sont dans la liste), régulièrement espacés */
.cmp-wrap-flat .cmp-view { padding: 34px 10px 12px; border-radius: 4px 4px 0 0; }
@media (pointer: coarse) { .cmp-wrap-flat .cmp-view { padding-top: 44px; } }       /* au doigt : la marge haute du « i » */
.cmp-wrap-flat .cmp-strip { height: 34px; }
.cmp-wrap-flat .cmp-st { top: 6px; width: calc(100% / var(--n) - 2px); max-width: 30px; padding: 1px 0; cursor: default; }
.cmp-wrap-flat .cmp-st .w { display: none; }
.cmp-wrap-flat .cmp-st .n { font-size: 12px; line-height: 20px; }
.cmp-wrap-flat .cmp-st.has .n { color: var(--paper-light); }
.cmp-list { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 4px 20px; }
.cmp-row { display: grid; grid-template-columns: max(26px, calc(var(--sn, 2) * 8px + 2px)) minmax(0, 1fr) 74px; align-items: center; gap: 2px 8px; padding: 3px 6px; border-radius: 4px; }
.cmp-row.sel { background: var(--fc-dim); }
.cmp-row > .sn { grid-column: 1; grid-row: 1; font-family: var(--f-typewriter); font-size: 13px; color: var(--mp-text-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cmp-row.sel > .sn { color: var(--fc); }
.cmp-row > .fc-sel { grid-column: 2; grid-row: 1; min-width: 0; width: 100%; }
.cmp-row > .cmp-kg { grid-column: 3; grid-row: 1; text-align: right; font-family: var(--f-typewriter); font-size: 12px; color: var(--paper); white-space: nowrap; font-variant-numeric: tabular-nums; }
.cmp-row > .cmp-sub { grid-column: 2 / 4; grid-row: 2; }
.cmp-sub { display: flex; align-items: center; flex-wrap: wrap; gap: 2px 10px; font-family: var(--f-typewriter); font-size: 12px; color: var(--mp-text-2); }
.cmp-sub[hidden], .cmp-mirror[hidden], .cmp-nomirror[hidden], .cmp-oneof[hidden] { display: none; }
.cmp-row > .cmp-oneof, .cmp-row > .cmp-rule { grid-column: 2 / 4; font-family: var(--f-typewriter); font-size: 12px; line-height: 1.35; color: var(--mp-warn); overflow-wrap: anywhere; }
/* une arme au nom long passe sur deux lignes au lieu d'être coupée */
.cmp-row .fc-sel.tbm-trigger.tbm-field { display: flex; align-items: center; line-height: 1.25; padding-top: 5px; padding-bottom: 5px; min-height: 40px; }
.cmp-row .fc-sel.tbm-trigger.tbm-field .tbm-lbl { line-height: 1.25; white-space: normal; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; text-overflow: clip; }
/* au doigt : 44 px (la disposition ne change pas) */
@media (pointer: coarse) {
  .pk-x { min-width: 44px; min-height: 44px; }
  .fc-see { min-height: 44px; }
  .fc-back { min-height: 44px; }
  .cmp-row .fc-sel.tbm-trigger.tbm-field { min-height: 44px; }
}
.cmp-foot { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 18px; padding-top: 4px; }
.cmp-tot { font-family: var(--f-typewriter); font-size: 12px; color: var(--mp-text-2); }
.cmp-tot b { color: var(--paper-light); white-space: nowrap; }
.cmp-tot .cmp-over { color: var(--mp-warn); }
.fc-chip { font-family: var(--f-ui); font-size: 12px; letter-spacing: 1px; text-transform: uppercase; padding: 1px 6px; border: 1px solid var(--khaki); color: var(--mp-text-2); white-space: nowrap; }
.fc-set { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 8px; }
/* Les réglages alignés : chaque champ passe sur les trois lignes de sa rangée (libellé, champ, barre), partagées par tous les champs de la rangée (sous-grille) ; le libellé prend la hauteur libre et pousse son champ en bas,
   la barre (carburant, canon) suit son champ : à la même hauteur, quelle que soit la longueur des libellés. Sans sous-grille (@supports), la disposition reste celle d'avant. */
@supports (grid-template-rows: subgrid) {
  .fc-set > .ed-field { display: grid; grid-row: span 3; grid-template-rows: subgrid; row-gap: 5px; }
  .fc-set > .ed-field > label { align-self: start; }
}
.fc-eq { margin-top: 14px; }
.fc-eq .pk-chk { font-family: var(--f-typewriter); font-weight: 400; font-size: 12px; letter-spacing: 0; text-transform: none; color: var(--paper-light); gap: 8px; }
.fc-eq .pk-chk::before { content: none; }
.fc-eq-list { display: flex; flex-wrap: wrap; align-items: flex-end; gap: 6px 22px; margin-top: 2px; }
.fc-eq-list > .ed-field { flex: 0 1 280px; min-width: 0; }
.cmp-detail { opacity: .85; margin: 2px 0 8px; }
@media (max-width: 719.98px) { .fc-eq-list { flex-direction: column; align-items: stretch; } .fc-eq-list > * { flex: 0 0 auto; width: 100%; } }
.fc-set .ed-field label { font-size: 12px; letter-spacing: 1.2px; }
.fc-actions .miz-btn { min-height: 44px; width: 100%; justify-content: center; }
.fc-editor { border: 1px solid var(--fc); border-top: 3px solid var(--fc); background: var(--olive-dark); padding: 12px; display: flex; flex-direction: column; gap: 10px; }

/* ---------- La boîte Kneeboard (lot mp-kneeboard) : sous « Groupes », à l'écart des boîtes de droite ; une ligne par page, ↑ ↓ ✕ à 44 px ---------- */
.kb-dest { margin: 2px 0 0; font-family: var(--f-typewriter); font-size: 13px; line-height: 1.45; color: var(--mp-text-2); overflow-wrap: anywhere; }
.kb-list { list-style: none; margin: 0; padding: 0; border-top: 1px solid var(--olive); }
.kb-row { display: grid; grid-template-columns: 30px 40px minmax(0, 1fr) auto; gap: 4px 12px; align-items: center; padding: 8px 0; border-bottom: 1px solid var(--olive); }
.kb-n { font-family: var(--f-stencil); font-size: 16px; color: var(--amber); text-align: right; }
.kb-th { position: relative; box-sizing: border-box; width: 34px; height: 48px; display: flex; align-items: center; justify-content: center; border: 1px solid var(--khaki); background: var(--paper-light); color: var(--ink); font-family: var(--f-ui); font-weight: 700; font-size: 12px; letter-spacing: .04em; }
.kb-th.mem { border-style: dashed; }
/* la zone de toucher de la vignette : 44 px de large au moins (son dessin reste de 34 × 48) */
.kb-th::after { content: ""; position: absolute; top: 0; bottom: 0; left: -6px; right: -6px; }
.kb-th img { display: block; width: 100%; height: 100%; object-fit: contain; background: #fff; }
.kb-tx { min-width: 0; }
.kb-t { font-family: var(--f-ui); font-size: 13px; color: var(--paper-light); overflow-wrap: anywhere; }
.kb-s { margin-top: 2px; font-family: var(--f-typewriter); font-size: 12px; color: var(--mp-text-2); overflow-wrap: anywhere; }
.kb-s.warn { color: var(--mp-warn); }
.kb-ctl { display: flex; align-items: center; gap: 6px; }
.kb-th, .kb-tx { cursor: zoom-in; }
.kb-th[aria-disabled="true"], .kb-tx[aria-disabled="true"] { cursor: default; }
.kb-tx { min-height: 44px; display: flex; flex-direction: column; justify-content: center; }
.kb-tx:focus-visible, .kb-th:focus-visible { outline: 2px solid var(--amber); outline-offset: 2px; }
/* l'aperçu d'une page (kbvOpen) : une fenêtre de suite, la page entière sur un fond sombre, Précédente | k / n | Suivante dessous */
.ui-panel.kbv-panel { width: min(720px, calc(100vw - 24px)); height: calc(100vh - 24px); height: calc(100dvh - 24px); max-height: none; overflow: hidden; display: flex; flex-direction: column; gap: 10px; }
.kbv-head { display: flex; align-items: baseline; gap: 4px 12px; flex-wrap: wrap; margin-right: 44px; }
.kbv-n { font-family: var(--f-stencil); color: var(--amber); font-size: 18px; }
:where(body[data-theme="cw-nato"]) .kbv-n { color: #c49037; }       /* comme le titre d'une fenêtre (ui_block) : l'ambre de ce thème tient 4,5 : 1 sur le fond de la fenêtre */
.kbv-t { font-family: var(--f-ui); font-size: 16px; color: var(--paper-light); overflow-wrap: anywhere; min-width: 0; }
.kbv-s { font-family: var(--f-typewriter); font-size: 12px; line-height: 1.45; color: var(--mp-text-2); width: 100%; overflow-wrap: anywhere; }
.kbv-stage { flex: 1 1 0; min-height: 0; display: flex; justify-content: center; align-items: center; background: #0c0d08; border: 1px solid var(--olive); padding: 8px; overflow: hidden; }
.kbv-stage img { display: block; max-width: 100%; max-height: 100%; object-fit: contain; background: #fff; box-shadow: 0 2px 10px rgba(0,0,0,.6); }
.kbv-msg { margin: 0; text-align: center; font-family: var(--f-typewriter); font-size: 13px; line-height: 1.45; color: var(--paper); }
.kbv-nav { flex: none; display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.kbv-nav .ui-btn { min-width: 44px; min-height: 44px; }
.kbv-pos { font-family: var(--f-typewriter); font-size: 13px; color: var(--paper); }
.kb-b { box-sizing: border-box; min-width: 44px; min-height: 44px; padding: 0; background: transparent; border: 1px solid var(--khaki); border-radius: 0; color: var(--paper-light); font-size: 16px; cursor: pointer; }
.kb-b:hover { border-color: var(--amber); color: var(--amber); }
.kb-b:disabled { opacity: .35; cursor: default; }
.kb-b:disabled:hover { border-color: var(--khaki); color: var(--paper-light); }
.kb-add { display: flex; flex-wrap: wrap; gap: 8px; }
.kb-add .miz-btn { min-height: 44px; }
.kb-note { margin: 0; font-family: var(--f-typewriter); font-size: 12px; line-height: 1.45; color: var(--mp-text-2); }
@media (max-width: 719.98px) { .kb-row { grid-template-columns: 26px 40px minmax(0, 1fr); } .kb-ctl { grid-column: 1 / -1; justify-content: flex-end; } }
.kb-mini { flex: none; box-sizing: border-box; width: 34px; height: 48px; border: 1px solid var(--khaki); background: var(--paper-light); }
/* la fenêtre du kneeboard : les pages du BG, la carte du DG, les pages de Charts */
.kb-pick { margin: 6px 0 0; max-height: 280px; overflow-y: auto; padding: 2px 10px; border: 1px solid var(--khaki); background: rgba(0,0,0,.18); }
.kb-pick[hidden] { display: none; }
.kb-cards { display: flex; flex-direction: column; }
.kb-pk { display: flex; align-items: center; gap: 10px; min-height: 44px; font-family: var(--f-typewriter); font-size: 12px; color: var(--paper-light); cursor: pointer; }
.kb-pk-n { color: var(--amber); }
.kb-acp-l.kb-dgp { margin: 2px 0 8px 34px; }
.kb-dgp .kb-acpg { cursor: default; }
@@CP_CSS@@
/* ---------- « Remettre mon vol » : le résumé du paquet, et dans une Ready Room les missions puis le fichier ---------- */
.rv-pk { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 10px; margin: 0 0 14px; padding: 9px 11px; border-left: 3px solid var(--amber); background: rgba(0,0,0,.12); font-family: var(--f-ui); font-size: 13px; color: var(--paper-light); }
.rv-pk b { font-size: 16px; letter-spacing: .04em; overflow-wrap: anywhere; }
.rv-pk .w { flex-basis: 100%; color: var(--mp-text-2); }
.rv-h { font-family: var(--f-ui); text-transform: uppercase; letter-spacing: .1em; font-size: 13px; font-weight: 700; margin: 0 0 8px; color: var(--paper-light); }
.rv-h.rv-f { margin-top: 16px; padding-top: 14px; border-top: 1px solid var(--khaki); }
.rv-note { font-family: var(--f-ui); font-size: 12px; color: var(--mp-text-2); margin: 0 0 10px; }
.rv-note a { color: inherit; text-decoration: underline; }
.rr-list { display: flex; flex-direction: column; gap: 6px; margin: 0 0 8px; padding: 0; list-style: none; }
.rr-row { display: grid; grid-template-columns: 24px 1fr; gap: 2px 10px; align-items: start; box-sizing: border-box; min-height: 44px; padding: 9px 11px; border: 1px solid var(--khaki); cursor: pointer; color: var(--paper-light); font-family: var(--f-ui); font-size: 13px; letter-spacing: .02em; }
.rr-row[aria-checked="true"] { border-color: var(--amber); box-shadow: inset 3px 0 0 var(--amber); background: rgba(0,0,0,.12); }
.rr-row input { grid-row: 1 / span 2; }
.rr-when { color: var(--mp-text-2); }
.rr-what { grid-column: 2; font-weight: 700; font-size: 14px; overflow-wrap: anywhere; }
.rr-what small { font-size: 12px; font-weight: 400; color: var(--mp-text-2); }
.rr-mine, .rr-also { grid-column: 2; font-size: 12px; overflow-wrap: anywhere; }
.rr-also { color: var(--mp-text-2); }
.rr-att { grid-column: 2; font-size: 12px; color: #f0a35a; }
body[data-theme="cartes-jour"] .rr-att, body[data-theme="archives-jour"] .rr-att { color: #7a3c02; }
.rr-row.rr-off { cursor: default; }
.rr-row.rr-off .rr-what { opacity: .75; }
.rr-mine::before { content: ''; display: inline-block; width: 8px; height: 8px; margin-right: 6px; border-radius: 50%; background: var(--mp-sig-orange); }
/* « Remise… » posé sur le bouton de la barre : la largeur ne change pas ; réduit à l'icône (tb-st5), l'icône reste */
#btn-export.tb-over-on { position: relative; }
#btn-export .tb-over { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; white-space: nowrap; overflow: hidden; }
.toolbar:not(.tb-st5) #btn-export.tb-over-on > :not(.tb-over) { visibility: hidden; }
.toolbar.tb-st5 #btn-export .tb-over { display: none; }

/* ---------- Mes presets ---------- */
.fc-lib { display: flex; flex-direction: column; gap: 6px; }
.fc-file { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; border: 1px solid rgba(128,116,84,.45); padding: 4px 4px 4px 10px; background: rgba(0,0,0,.12); min-height: 44px; }
.fc-file-n { font-family: var(--f-typewriter); font-size: 12px; color: var(--paper); word-break: break-all; min-width: 0; }
.fc-file .pk-x { margin-left: auto; }
.fc-h { font-family: var(--f-stencil); font-size: 12px; letter-spacing: 2px; text-transform: uppercase; color: var(--amber); padding: 8px 0 2px; border-bottom: 1px solid var(--khaki); margin-bottom: 4px; }

/* ---------- Téléphone ---------- */
@media (max-width: 719.98px) {
  .editor { padding: 10px 8px 80px 8px; }
  .fc-bc { padding: 10px; }
  .fc-flight { padding: 8px 8px 10px; }
  .fc-unit { padding: 6px 8px 8px; }
  .fc-chans { grid-template-columns: repeat(auto-fill, minmax(92px, 1fr)); }
  .cmp-list { grid-template-columns: minmax(0, 1fr); }
  .cmp-row { grid-template-columns: max(24px, calc(var(--sn, 2) * 8px + 2px)) minmax(0, 1fr) 70px; gap: 2px 6px; padding: 3px 0; }
  .miz-btn-row .miz-btn { flex: 1 1 100%; justify-content: center; }
  .cmp-acts > .ed-field { flex-basis: 100%; }
}

/* ---------- Base de départ et places (lot mp-hq-vol-parking) ---------- */
.ed-field[hidden] { display: none; }
.fp-row { margin-top: 10px; }
.fp-sum, .fp-mis { margin: 6px 0 0; }
.fp-btn { min-height: 44px; margin: 0; flex: none; justify-content: center; }
.fp-places .fp-btn { width: 100%; text-align: center; }
.fp-gap { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; margin: 6px 0 0; }
.fp-gap[hidden] { display: none; }
.fp-gap .ui-note { flex: 1 1 220px; min-width: 0; }
.fp-gap .fp-btn { max-width: 100%; white-space: normal; text-align: center; }
.fp-unit { grid-column: 1 / -1; }
.fp-btn[hidden] { display: none; }
.fp-back { display: flex; align-items: center; gap: 10px; min-height: 44px; margin: 6px 0 0; cursor: pointer; }
.fp-back[hidden] { display: none; }
.fp-back input { flex: none; }
.fp-pl { display: flex; gap: 6px; align-items: stretch; }
.fp-pl-sel { flex: 1; min-width: 0; }
.fp-zoom { display: flex; flex-wrap: wrap; gap: 4px; justify-content: flex-end; margin-bottom: 6px; }
.fp-zoom .ui-btn { min-width: 44px; padding: 0 12px; background: rgba(231,220,193,.92); color: #2b2a22; border-color: #2b2a22; border-radius: 2px; }
.fp-zoom .ui-btn:hover:not(:disabled) { background: #fff4d6; color: #2b2a22; border-color: #2b2a22; }
.fp-zoom .ui-btn[aria-pressed="true"] { background: #2b2a22; color: #e7dcc1; }
.fp-zoom .ui-btn:disabled { opacity: .45; }
.fp-map { background: #e7dcc1; border: 1px solid #6f6955; }
.fp-svg { display: block; touch-action: none; cursor: grab; user-select: none; -webkit-user-select: none; background: #e7dcc1; }
.fp-legend { display: flex; flex-wrap: wrap; gap: 6px 18px; margin-top: 10px; font-size: 12px; color: var(--paper); }
.fp-legend svg { vertical-align: middle; margin-right: 6px; }
.fp-help, .fp-credit { margin-top: 8px; }
@media (max-width: 479.98px) { .fp-row > .ed-field { grid-column: 1 / -1; } }

/* R295 : une seule graisse par police embarquée (Oswald 500, Roboto Mono 400, Stardos Stencil 700) */
b, strong { font-weight: 400; }
"""

# ---------- Corps de la page ----------
def _icon(d):
    return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + d + '</svg>'


def _btn(bid, key, icon, extra='', tip=None, attrs=''):
    return ('<button type="button" class="tb-btn%s" id="btn-%s"%s data-i18n-title="%s" title="">%s'
            '<span class="tb-btn-label" data-i18n="tb.%s">.</span></button>'
            % (extra, bid, attrs, tip or 'tb.%s.tip' % key, _icon(icon), key))


BODY = r"""
<body data-theme="cw-nato">

<!-- TOOLBAR -->
<header class="toolbar" role="toolbar" aria-label="Flight Configurator">
  <div class="tb-brand">
    <span class="tb-brand-main">FLIGHT CONFIGURATOR</span>
    <span class="tb-brand-short" data-i18n="app.short"></span>
    <span class="tb-brand-sub" data-i18n="toolbar.subtitle">PAQUET DE VOL</span>
  </div>
  @@FILES@@
  <div class="tb-sep tb-files-end" aria-hidden="true"></div>
  @@DISPLAY@@
  <div class="tb-sep"></div>
  <span class="tb-label" data-i18n="tb.theatre">Théâtre</span>
  <select class="tb-sel" id="theatre" aria-label="Théâtre"></select>
  <div class="tb-sep"></div>
  @@OTHERS@@
  <div class="tb-sep"></div>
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
  <div class="tb-classif">FLIGHT LEAD // COPY 1</div>
  <button class="tb-lang-btn" id="btn-lang" title="Passer en anglais" aria-label="Passer en anglais"><svg viewBox="0 0 20 14" width="22" height="15" xmlns="http://www.w3.org/2000/svg"><rect width="20" height="14" fill="#012169"/><path d="M0,0 L20,14 M20,0 L0,14" stroke="#fff" stroke-width="2.8"/><path d="M0,0 L20,14 M20,0 L0,14" stroke="#C8102E" stroke-width="1.6"/><rect x="8" width="4" height="14" fill="#fff"/><rect y="5" width="20" height="4" fill="#fff"/><rect x="9" width="2" height="14" fill="#C8102E"/><rect y="6" width="20" height="2" fill="#C8102E"/></svg></button>
</header>

<!-- MAIN APP -->
<div class="app" id="app">
  <div class="editor" id="editor-panel">
    <div class="fc-tc" id="fc-tc" role="alert" hidden></div>
    <div class="ui-bandeau" id="fc-status" role="status" aria-live="polite"></div>
    <div class="fc-cols">
      <div id="col-left"><div class="ar-form"><span data-i18n="ar.form1">Formulaire FC-1</span><small data-i18n="ar.formSub1">Paquet de vol</small></div><div id="col-flights"></div></div>
      <div id="col-right"></div>
    </div>
  </div>
</div>

@@IMPORT_HTML@@
<input type="file" id="fc-in-lua" accept=".lua,text/plain" multiple hidden>
<input type="file" id="fc-in-kb" accept="image/*,.pdf,application/pdf" multiple hidden>
<!-- FENÊTRE : LES PAGES DU KNEEBOARD (+ Briefing, + Datacard, + Charts…) -->
<div class="ui-modal" id="kb-modal" hidden role="dialog" aria-modal="true" aria-labelledby="kb-title">
  <div class="ui-backdrop" id="kb-backdrop"></div>
  <div class="ui-panel" role="document">
    <button type="button" class="ui-close" id="kb-close" aria-label="Fermer">&times;</button>
    <h2 id="kb-title" class="ui-title"></h2>
    <div id="kb-body"></div>
    <div class="ui-actions">
      <button type="button" class="ui-btn" id="kb-cancel">Annuler</button>
      <button type="button" class="ui-btn primary" id="kb-go"></button>
    </div>
  </div>
</div>
<!-- FENÊTRE : NOM DU FICHIER (enregistrement, paquet) -->
<div class="ui-modal" id="fn-modal" hidden role="dialog" aria-modal="true" aria-labelledby="fn-title">
  <div class="ui-backdrop" id="fn-backdrop"></div>
  <div class="ui-panel" role="document">
    <button type="button" class="ui-close" id="fn-close" aria-label="Fermer">&times;</button>
    <h2 id="fn-title" class="ui-title"></h2>
    <div class="ui-field"><label class="ui-lbl" for="fn-name" data-i18n="fn.label">Nom du fichier</label><div class="ui-row"><input class="ui-in" id="fn-name" type="text" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="100"><span class="ui-ext" id="fn-ext">.json</span></div></div>
    <div class="ui-actions">
      <button type="button" class="ui-btn" id="fn-cancel" data-i18n="fn.cancel">Annuler</button>
      <button type="button" class="ui-btn primary" id="fn-go"></button>
    </div>
  </div>
</div>
"""

OPEN_BTN = '''  <button type="button" class="tb-btn tb-file" id="btn-open" data-i18n-title="tb.open.tip" title="">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v1H3z"/><path d="M3 10h19l-2 8a2 2 0 0 1-2 1.5H5a2 2 0 0 1-2-2z"/></svg>
    <span class="tb-btn-label" data-i18n="tb.open">.</span>
  </button>'''.strip()
FILES = '\n  '.join([
    OPEN_BTN,
    _btn('save', 'save', '<path d="M5 3h11l4 4v13a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z"/><path d="M8 3v5h7V3"/><rect x="7" y="13" width="10" height="8"/>', ' tb-file', 'work.save.tip'),
    _btn('export', 'export', '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/>', ' tb-file', None, ' data-tb-direct'),
])
DISPLAY_BTN = '''<button type="button" class="tb-btn" id="btn-display" aria-haspopup="menu" aria-expanded="false" data-i18n-title="tb.display.tip" title="Unités d'affichage" data-i18n-aria-label="tb.display.tip" aria-label="Unités d'affichage">
    <svg class="dsp-eye" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M1.5 12S5.5 5 12 5s10.5 7 10.5 7-4 7-10.5 7S1.5 12 1.5 12z"/><circle cx="12" cy="12" r="3"/></svg>
    <span class="tb-btn-label" data-i18n="tb.display">Affichage</span>
    <svg class="dsp-chev" viewBox="0 0 10 6" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M1 1l4 4 4-4"/></svg>
    <i class="dsp-dot" id="dsp-dot" hidden></i>
  </button>'''.strip()
OTHERS = '\n  '.join([
    _btn('clear', 'clear', '<polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>', ' danger'),
])
BODY = BODY.replace('@@FILES@@', FILES).replace('@@DISPLAY@@', DISPLAY_BTN).replace('@@OTHERS@@', OTHERS).replace('@@IMPORT_HTML@@\n', build_import_html())

# ---------- Listes au thème de l'interface (copie du composant de HQ) ----------
JS_TBM = """
/* ============= LE MENU « OUVRIR » (lot mp-ui-disposition-b) =============
   Même composant et même aspect que les listes de la barre (tbm-panel dsp-panel, dsp-opt) et que les menus du Route Planner et du Datacard Generator :
   un seul menu ouvert à la fois, avec les listes de la barre. Une ligne par geste, son indice à droite. */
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

/* o : { items, choose } : une ligne par geste ; le menu se ferme avant choose.
   items : { k, label, hint?, title?, disabled? } ; ou { build(ul), click(e), rows } : un panneau qui reste ouvert (« Affichage ») */
function mnOpen(btn, id, label, o) {
  if (MN.cur) mnClose(false);
  if (TBM.cur) tbmClose(false);
  const ul = document.createElement('div');
  ul.className = 'tbm-panel dsp-panel mn-panel';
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
    if (it.disabled) row.setAttribute('aria-disabled', 'true');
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
  ul.addEventListener('click', e => {
    if (o.click) { o.click(e); return; }
    const row = e.target.closest ? e.target.closest('.mn-opt') : null;
    if (!row || row.getAttribute('aria-disabled') === 'true') return;
    const k = row.getAttribute('data-k');
    mnClose(false);
    btn.focus({ preventScroll: true });      /* la fenêtre qui s'ouvre rend le focus au bouton du menu */
    o.choose(k, btn);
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

/* « Affichage ▾ » : les unités, deux rangées segmentées (Masse, Distance), comme au Datacard Generator ; le panneau reste ouvert, le point ambre dit qu'une unité n'est pas celle par défaut */
const FC_UN_SEGS = [
  { g: 'mass', l: 'f.mass', opts: [['kg', 'u.kg'], ['lb', 'u.lb']] },
  { g: 'distance', l: 'f.distance', opts: [['km', 'u.km'], ['nm', 'u.nm']] }
];
function dspMark(b, on) { b.classList.toggle('on', on); b.setAttribute('aria-checked', on ? 'true' : 'false'); b.setAttribute('aria-pressed', on ? 'true' : 'false'); }
function dspSync() {
  const dot = document.getElementById('dsp-dot');
  if (dot) dot.hidden = !(UMASS !== 'kg' || UDIST !== 'km');
  const m = MN.cur;
  if (!m || m.btn.id !== 'btn-display') return;
  m.panel.querySelectorAll('[data-un]').forEach(b => dspMark(b, (b.getAttribute('data-g') === 'mass' ? UMASS : UDIST) === b.getAttribute('data-un')));
}
function dspBuild(ul) {
  const head = document.createElement('div');
  head.className = 'tbm-head'; head.setAttribute('role', 'presentation'); head.textContent = t('tb.units');
  ul.appendChild(head);
  FC_UN_SEGS.forEach(u => {
    const row = document.createElement('div');
    row.className = 'dsp-urow';
    const lb = document.createElement('span');
    lb.className = 'ui-lbl';
    lb.textContent = t(u.l);
    row.appendChild(lb);
    const sg = document.createElement('span');
    sg.className = 'dsp-seg'; sg.setAttribute('role', 'radiogroup'); sg.setAttribute('aria-label', t(u.l));
    u.opts.forEach(o => {
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'tb-btn'; b.setAttribute('role', 'radio');
      b.setAttribute('data-un', o[0]); b.setAttribute('data-g', u.g);
      b.tabIndex = -1; b.textContent = t(o[1]);
      sg.appendChild(b);
    });
    row.appendChild(sg);
    ul.appendChild(row);
  });
}
function fcDisplayMenu(btn) {
  mnOpen(btn, 'dsp-panel', t('tb.display'), {
    build: dspBuild,
    rows: '.dsp-seg .tb-btn',
    click: e => {
      const us = e.target.closest ? e.target.closest('[data-un]') : null;
      if (us) ukChoose(us.getAttribute('data-g'), us.getAttribute('data-un'));
    }
  });
  dspSync();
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
  dsp.addEventListener('click', () => { if (MN.cur && MN.cur.btn === dsp) mnClose(false); else fcDisplayMenu(dsp); });
  dsp.addEventListener('keydown', e => { if (e.key === 'ArrowDown' && !MN.cur) { e.preventDefault(); fcDisplayMenu(dsp); } });
}

@@TBM_JS@@
"""

# ---------- Script du module ----------

# ---------- Script du module ----------
JS_APP = r"""
// =============================================================
//  FLIGHT CONFIGURATOR — un vol (identité, radios, emport, livrée ; un type par unité) exporté en paquet `dcs-flight-package-v2`
//  1. Socle · 2. Modèle · 3. Colonne des vols · 4. Emport et presets · 5. Fenêtre d'import · 6. Fichiers · 7. Événements
// =============================================================

// ---------- 1. Socle : textes, utilitaires, constantes, état ----------
const I18N = @@I18N@@;
let CURRENT_LANG = 'fr';

function t(key) {
  const own = I18N[CURRENT_LANG];
  if (key in own) return own[key];
  return key in I18N.fr ? I18N.fr[key] : key;
}
function tf(key, ...args) {
  return t(key).replace(/\{(\d+)\}/g, (m, i) => (Number(i) < args.length ? String(args[i]) : m));
}
function esc(s) {
  return String(s === undefined || s === null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
const isObj = o => !!o && typeof o === 'object' && !Array.isArray(o);
const isNum = v => typeof v === 'number' && isFinite(v);
const str = v => (typeof v === 'string' ? v : '');
const clone = o => JSON.parse(JSON.stringify(o));
const has = (o, k) => Object.prototype.hasOwnProperty.call(o, k);

// Le nom d'un type à l'écran est gameAircraftName (aircraft_types_block.py : la désignation, « F/A-18C » pour FA-18C_hornet) ; la valeur écrite reste le nom du .miz.
// Canaux par poste (sonde des .miz) : RADIO_CHANNELS est défini par le bloc d'import commun, qui donne aussi radioPostsOf et radioSlotsOf (les postes pré-réglés, puis le poste HF des deux hélicoptères,
// que la mission ne pré-règle pas : cinq fréquences, sans numéro de canal). Les bandes de chaque poste (RADIO_BANDS) et ces postes non pré-réglés (RADIO_FREE) sont ceux de radio_bands_block.py,
// que le Datacard Generator partage ; les noms des postes sont ceux de radio_block.py.
const THEATRES = ['Caucasus', 'GermanyCW', 'Syria', 'PersianGulf', 'Normandy', 'TheChannel', 'Nevada', 'MarianaIslands', 'MarianaIslandsWWII', 'Kola', 'SinaiMap', 'Iraq', 'Afghanistan', 'Falklands'];       // les quatorze théâtres du Route Planner et du Datacard Generator (DG_THEATRES), dans leur ordre
// Le nom lisible d'un théâtre, le même qu'au Route Planner (clés th.*) ; un théâtre hors liste garde son identifiant. La valeur enregistrée reste l'identifiant.
function theatreName(id) { return THEATRES.indexOf(id) >= 0 ? t('th.' + id) : String(id); }
const PARTS = ['route', 'radios', 'loadout', 'livery'];
const LO_FIELDS = ['fuel', 'flare', 'chaff', 'gun'];
const MAX_UNITS = 4;
const SUMMARY_LIVERY_MAX = 24;
const KEY_THEME = 'theme_v1', KEY_LANG = 'lang_v1', KEY_STATE = 'fc_state_v1', KEY_HQ_MISSION = 'mission_snapshot_v1', KEY_PRESETS = 'fc_presets_v1';
const PACKAGE_FORMAT = 'dcs-flight-package-v2';

// L'état. S est le travail en cours : les groupes et le théâtre vivent dans flight_set_v1 (partagée avec le Route Planner, bloc group_store_block.py), le fichier de travail
// les garde en entier ; une clé de plus sur un groupe ou une unité y survit (le bloc « Départ » du lot suivant). fc_state_v1 ne garde que { v: 2, sel }.
// LIB.mine : mes presets par type, gardés à part dans fc_presets_v1 = { v: 1, mine } (voir « Mes presets » plus bas). UI : ce qui ne se garde pas.
const S = { theatre: 'Caucasus', flights: [], sel: { f: 0, u: 0 } };       // theatre : le théâtre commun de Mission Plan (mp_theatre_v1), toujours un des quatorze ; celui de la fiche des groupes est GS.theatre
const LIB = { mine: {}, report: null };
const UI = {
  open: new Set(),          // volets <details> ouverts ou fermés à la main
  fold: new WeakMap(),      // vol → 'open' | 'closed'
  clamped: 0,               // réglages d'emport ramenés à la limite (ligne d'état)
  exportTried: false,       // un clic sur Exporter avec des manques : le bandeau passe en rouge, jusqu'à ce que les manques soient levés (jamais enregistré)
  cmp: { sym: true, st: null, saving: false, name: '', err: '', oneOf: null },
  loPrev: null,       // la valeur d'avant du champ de réglage en cours de saisie (loRemember)
  rtChoose: null            // le fcId du groupe dont on choisit la route (« Changer de route ») ; un groupe sans route est toujours au choix
};

// ----- Le théâtre commun (lot mp-theatre-unique) -----
// Un seul théâtre pour Mission Plan : celui que le Route Planner, le Datacard Generator et ce module partagent par mp_theatre_v1 = { theatre } (sans horodatage : réécrire la même valeur
// ne déclenche aucun évènement « storage », et un théâtre venu de la clé n'est jamais réécrit : c'est ce qui coupe la boucle). S.theatre est ce théâtre, toujours un des quatorze.
// Le théâtre de la fiche des groupes (flight_set_v1, GS.theatre) reste le sien : la fiche prend le théâtre commun sans rien dire tant que rien n'y est perdu (tcAdopt) ;
// si un groupe porte une route sur un autre théâtre, un bandeau demande (tcConflict, tcPaint) et l'export attend.
const KEY_THEATRE = 'mp_theatre_v1', TH_DEFAULT = 'Caucasus';
function thOk(id) { return typeof id === 'string' && THEATRES.indexOf(id) !== -1; }
function thReadKey() {
  try {
    const o = JSON.parse(localStorage.getItem(KEY_THEATRE));
    return isObj(o) && thOk(o.theatre) ? o.theatre : '';
  } catch (e) { return ''; }
}
function thWriteKey(id) {
  if (thReadKey() === id) return;       // déjà là : aucune écriture
  try { localStorage.setItem(KEY_THEATRE, JSON.stringify({ theatre: id })); } catch (e) { if (!TH_SAVE_FAILED) { TH_SAVE_FAILED = true; try { showToast(t('toast.saveFail'), { type: 'err', ms: 6000 }); } catch (e2) { /* page pas encore prête */ } } }
}
let TH_SAVE_FAILED = false;
// Au chargement : la clé partagée, sinon le théâtre de la fiche des groupes, sinon celui de la route enregistrée, sinon le Caucase (le défaut du Route Planner)
function thInitial() {
  const k = thReadKey();
  if (k) return k;
  const g = gsRead();
  if (g && thOk(g.theatre)) return g.theatre;
  const rt = rpRead().state.theatre;
  return thOk(rt) ? rt : TH_DEFAULT;
}
// La liste de la barre : les quatorze théâtres, dans la langue de l'interface, au théâtre commun
function thFill() {
  const s = document.getElementById('theatre');
  if (!s) return;
  s.setAttribute('aria-label', t('tb.theatre'));
  s.innerHTML = THEATRES.map(id => '<option value="' + id + '">' + esc(t('th.' + id)) + '</option>').join('');
  s.value = S.theatre;
}
// Un théâtre choisi dans la barre, ou venu de l'autre module (fromKey : il n'est pas réécrit) : la fiche le prend ou le bandeau se pose
function thSet(id, fromKey) {
  if (!thOk(id)) return;
  const sel = document.getElementById('theatre');
  if (sel && sel.value !== id) sel.value = id;
  const changed = id !== S.theatre;
  fpStampBases();       // une base d'avant le lot est celle du théâtre où l'on lisait les bases jusqu'ici
  fpDropStale();        // une base choisie ailleurs que là où les bases se lisent maintenant ne revient pas avec le retour sur son théâtre
  S.theatre = id;
  if (!fromKey) thWriteKey(id);
  if (!changed) return;
  fpDropStale();        // base et places d'un théâtre ne valent pas pour un autre : elles tombent quand le théâtre où se lisent les bases change (routeChanged les redessine) ; le bandeau les garde tant que la fiche reste sur le sien
  UI.rtChoose = null;
  tcAdopt();
  routeChanged();
  mlRefresh();
  fpSay([], fpFollowNow());       // le bandeau levé : les départs marqués qui attendaient sont suivis
}
// L'autre module a écrit mp_theatre_v1
function thFollow() {
  const k = thReadKey();
  if (k && k !== S.theatre) thSet(k, true);
}
// Le bandeau : la fiche (F) est sur un autre théâtre que l'écran (C) et au moins un groupe porte une route (des points lisibles, ou un lien avec le Route Planner). Rend { F, C } ou null.
function tcConflict() {
  const F = GS.live ? GS.theatre : '', C = S.theatre;
  if (F === '' || F === C || !S.flights.length) return null;
  return S.flights.some(f => hasRoute(f)) ? { F: F, C: C } : null;
}
// Rien à perdre : la fiche prend le théâtre commun, sans rien dire
function tcAdopt() {
  if (!GS.live || GS.theatre === S.theatre || tcConflict()) return;
  if (gsSetTheatre(S.theatre)) GS.theatre = S.theatre;
}
function tcPaint() {
  const box = document.getElementById('fc-tc'), tc = tcConflict();
  if (!box) return;
  if (!tc) { if (!box.hidden) { box.hidden = true; box.textContent = ''; box.removeAttribute('data-k'); } return; }
  const html = `<p class="rt-note rt-warn">${esc(tf('tc.banner', theatreName(tc.F), theatreName(tc.C)))}</p>
    <div class="miz-btn-row"><button type="button" class="miz-btn fc-small" data-act="tc-back">${esc(tf('tc.back', theatreName(tc.F)))}</button><button type="button" class="miz-btn fc-small" data-act="tc-keep">${esc(tf('tc.keep', theatreName(tc.C)))}</button></div>`;
  if (box.getAttribute('data-k') !== html) { box.innerHTML = html; box.setAttribute('data-k', html); }
  box.hidden = false;
}
// Bouton 1 : on repasse sur le théâtre de la fiche (le Route Planner et le Datacard Generator suivent)
function tcBack() {
  const tc = tcConflict();
  if (tc) thSet(tc.F);
}
// Bouton 2 : on garde le théâtre commun ; chaque groupe de la fiche perd sa route et son lien (le reste du groupe ne bouge pas), la fiche prend le théâtre commun, en une seule écriture
function tcKeep() {
  const tc = tcConflict(), g = gsRead();
  if (!tc || !g) return;
  fpStampBases();       // avant que la fiche change de théâtre : une base d'avant le lot est celle de la fiche
  g.flights.forEach(raw => { delete raw.route; delete raw.routeLink; delete raw.depFrom; });
  if (!gsWrite(S.theatre, g.flights)) return;
  S.flights.forEach(f => { f.route = null; delete f.routeLink; delete f.depFrom; GS.seen[f.fcId] = gsStable(f); });
  GS.theatre = S.theatre;
  fpDropStale();        // la fiche prend le théâtre de l'écran : les bases choisies dans l'autre tombent (écrites par commitNow)
  UI.rtChoose = null;
  renderAll();
  commitNow();
}

// ---------- Stockage : jamais requis, tout accès en try/catch ----------
function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* l'écran marche sans */ } }

// La frappe est regroupée (400 ms) ; mais l'état part aussi sans attendre dès que la page se masque ou se ferme (flushWork, branché dans init).
let _saveTimer = 0;
function writeState() {
  _saveTimer = 0;
  let ok = false;
  try { ok = gsPush(); } catch (e) { ok = false; }
  try { tcAdopt(); } catch (e) { /* l'écran marche sans */ }
  // fc_state_v1 ne perd ses groupes qu'une fois la fiche écrite avec eux : sinon il reste à l'état d'avant (v1, state.flights) et la fiche est retentée à la prochaine écriture
  try { lsSet(KEY_STATE, JSON.stringify(ok ? fcStateDoc() : fcV1Doc())); } catch (e) { /* l'écran marche sans */ }
}

// ----- Mes presets : une bibliothèque personnelle, qui voyage dans le fichier de travail -----
// fc_presets_v1 = { v: 1, mine: { <type>: [ { id, name, pylons, set?, props? } ] } } (set : les textes fuel, flare, chaff, gun ; props : les options d'équipement de l'unité, absent pour un type sans option ; un preset d'avant et un .lua n'ont ni l'un ni l'autre), écrite par ce module seul, à chaque changement de la bibliothèque (enregistrer, charger des .lua, supprimer un preset). Le fichier de travail la porte
// (le shell : SUITE_LIBS) et « Ouvrir » y ajoute celle du fichier sans rien remplacer (suitePresetsMerge) ; l'exemple, « Tout effacer » et « Effacer » n'y touchent pas, et « Restaurer » défait l'ajout de l'ouverture. PR.text : le texte que la clé porte, tel que ce module l'a lu ou écrit (rien ne s'écrit s'il n'a pas changé).
const PR = { text: null, failed: null, loud: false };
function presetsText() { return JSON.stringify({ v: 1, mine: LIB.mine }); }
// Rend vrai si fc_presets_v1 porte la bibliothèque courante (écrite, puis relue juste). Un refus du stockage ne perd rien : le preset reste en mémoire, fc_state_v1 garde alors mine (fcStateDoc, fcV1Doc), l'écriture est retentée
// au prochain changement, et l'utilisateur est prévenu une fois par bibliothèque refusée (une fois l'écran démarré).
function presetsWrite() {
  const text = presetsText();
  if (text === PR.text) return true;
  try { localStorage.setItem(KEY_PRESETS, text); if (localStorage.getItem(KEY_PRESETS) === text) { PR.text = text; PR.failed = null; return true; } } catch (e) { /* refusé : voir plus bas */ }
  if (PR.loud && PR.failed !== text) { PR.failed = text; showToast(t('fc.preset.unsaved'), { type: 'err' }); }
  return false;
}
// Le fc_state_v1 d'aujourd'hui : { v: 2, sel } ; la bibliothèque est écrite avant, et fc_state_v1 ne perd mine qu'une fois fc_presets_v1 écrite et relue juste
function fcStateDoc() {
  const d = { v: 2, sel: S.sel };
  if (!presetsWrite()) d.mine = LIB.mine;
  return d;
}
// Au démarrage : la bibliothèque est celle de fc_presets_v1 ; les presets que fc_state_v1 porte encore (un état d'avant, un fichier de travail d'avant ouvert) s'y ajoutent sans rien remplacer (mergeMine), et la clé s'écrit si elle a changé.
function presetsLoad(saved) {
  let o = null;
  try { o = JSON.parse(lsGet(KEY_PRESETS) || 'null'); } catch (e) { o = null; }
  if (isObj(o)) mergeMine(o.mine);
  PR.text = presetsText();
  if (isObj(saved)) mergeMine(saved.mine);
  presetsWrite();       // écrite d'abord ; le premier refus ne dit rien tant que l'écran n'est pas démarré (PR.loud)
}
// Un autre onglet ou une autre copie du module a écrit fc_presets_v1 : la bibliothèque la suit, sans rien réécrire. Une saisie en attente ici garde ses presets (ajoutés, pas remplacés).
function presetsFollow() {
  let o = null;
  try { o = JSON.parse(lsGet(KEY_PRESETS) || 'null'); } catch (e) { o = null; }
  if (!isObj(o) || !isObj(o.mine)) return;
  if (!_saveTimer) LIB.mine = {};
  mergeMine(o.mine);
  if (!_saveTimer) PR.text = presetsText();
  try { renderRight(); } catch (e) { /* l'écran marche sans */ }
}
// L'état d'avant (v1, groupes compris) ; gsMigrateFailed (une migration a déjà échoué) est gardé : la migration retentée ne refait que l'étape 1
function fcV1Doc() {
  const d = { v: 1, state: S };
  if (!presetsWrite()) d.mine = LIB.mine;
  if (GS.mf) d.gsMigrateFailed = true;
  return d;
}
function saveWork() {
  clearTimeout(_saveTimer);
  _saveTimer = setTimeout(writeState, 400);
}
function flushWork() {
  if (!_saveTimer) return;       // rien en attente : un onglet resté inactif n'écrase pas le travail d'un autre
  clearTimeout(_saveTimer);
  writeState();
}
// Un geste qui compte pour l'autre module (route choisie ou retirée, groupe ajouté ou retiré) s'écrit sans attendre.
function commitNow() {
  clearTimeout(_saveTimer);
  writeState();
}

// ----- La fiche partagée (flight_set_v1) -----
// GS.seen : fcId → texte stable (gsStable) du groupe tel qu'on l'a lu ou écrit la dernière fois. writeState n'écrit que les groupes qui diffèrent (gsPutFlight relit la clé, ne remplace que ce groupe),
// retire ceux que le module a supprimés (gsRemoveFlight) et pose le théâtre s'il a changé. Un groupe que le module ne montre pas (une unité d'un type hors de PAYLOAD_TYPES) n'y figure jamais : il n'est jamais touché.
const GS = { seen: {}, theatre: '', live: false, removed: [], mf: false, base: {} };       // base : sans fiche, chaque groupe tel que le module l'a lu sur le disque à son chargement       // live : la fiche existe et le module la suit (sinon fc_state_v1 v1 porte les groupes)
function gsMarkAll() {
  GS.seen = {};
  S.flights.forEach(f => { GS.seen[f.fcId] = gsStable(f); });
  const g = gsRead();
  GS.theatre = g ? g.theatre : '';       // le théâtre de la fiche, tel qu'on vient de la lire : il n'est plus celui de l'écran
  GS.live = true;
}
// Une unité de la fiche qui porte encore un emport brut (payloadIn, écrit par le Route Planner à son import) : restoreFlight l'a converti ; GS.seen garde alors le texte lu tel quel.
// Rend vrai s'il y a un groupe à réécrire : gsFixRaw le fait.
function gsHasRawLoadout(raw) { return isObj(raw) && Array.isArray(raw.units) && raw.units.some(u => isObj(u) && (isObj(u.payloadIn) || isObj(u.addPropIn))); }
function gsMarkRaw() {
  const g = gsRead();
  let any = false;
  if (g) g.flights.forEach(raw => { if (gsHasRawLoadout(raw) && has(GS.seen, raw.fcId)) { GS.seen[raw.fcId] = gsStable(raw); any = true; } });
  return any;
}
// Écrit la conversion : la fiche est relue à l'instant, et dans chaque groupe qui porte un emport brut seuls les champs loadout, payloadIn, props et addPropIn des unités concernées changent
// (jamais route, routeLink ni un autre champ, qu'une copie plus ancienne du module aurait périmés). Un groupe que la fiche a changé depuis la lecture est laissé : son événement storage
// ramènera le module. Rend faux si une écriture a échoué (GS.seen garde alors le texte brut : la prochaine écriture du module reprend la conversion).
function gsFixRaw() {
  const g = gsRead();
  let ok = true;
  if (!g) return false;
  g.flights.forEach(raw => {
    if (!gsHasRawLoadout(raw) || GS.seen[raw.fcId] !== gsStable(raw)) return;
    const f = S.flights.filter(x => x.fcId === raw.fcId)[0];
    if (!f) return;
    const out = clone(raw);
    let i = 0;
    out.units.forEach(u => {
      if (!isObj(u)) return;
      const mu = f.units[i++];
      if (isObj(u.addPropIn)) { u.props = mu && isObj(mu.props) ? clone(mu.props) : {}; delete u.addPropIn; }       // l'AddPropAircraft brut devient les props de l'unité
      if (!isObj(u.payloadIn)) return;
      u.loadout = mu && mu.loadout ? clone(mu.loadout) : null;
      delete u.payloadIn;
    });
    if (gsPutFlight(out)) GS.seen[raw.fcId] = gsStable(f); else ok = false;
  });
  return ok;
}
// Un groupe de la fiche que le module a changé : fusion à trois. base = ce qu'on a lu ou écrit la dernière fois (GS.seen), mien = la copie du module, leur = la fiche relue ;
// pour chaque clé de premier niveau, mien si elle a changé depuis base, sinon leur ; route et routeLink vont ensemble. Rien n'a changé : on n'écrit pas.
function gsMerge(f) {       // GS.seen[fcId] doit porter la base
  const mine = clone(f), g = gsRead();
  const theirs = g ? g.flights.filter(x => x.fcId === f.fcId)[0] : null;
  if (!theirs || !has(GS.seen, f.fcId)) return gsPutFlight(mine);
  const base = JSON.parse(GS.seen[f.fcId]), out = clone(theirs);
  const changed = k => gsStable(has(mine, k) ? mine[k] : undefined) !== gsStable(has(base, k) ? base[k] : undefined);
  const routeSide = changed('route') || changed('routeLink');
  Object.keys(mine).concat(Object.keys(base)).forEach(k => {
    if (!(k === 'route' || k === 'routeLink' ? routeSide : changed(k))) return;
    if (has(mine, k)) out[k] = mine[k]; else delete out[k];
  });
  return gsPutFlight(out);
}
// La fiche n'existe pas (le stockage l'a refusée, ou le Route Planner ne l'a pas encore créée) : l'état d'avant (v1) est remis à jour, la migration retentée ; si la fiche est là, le module la reprend telle quelle.
// Rend vrai si le module suit la fiche.
function gsAdopt(quiet) {
  if (gsRead() === null) {
    try { lsSet(KEY_STATE, JSON.stringify(fcV1Doc())); } catch (e) { /* l'écran marche sans */ }
    gsMigrate(gsPackFn);
  }
  let gs = gsRead();
  if (!gs) { GS.mf = true; return false; }
  // le module n'adopte une fiche qu'avec ses groupes : ceux de l'état d'avant (v1) qui n'y sont pas y sont versés d'abord ; sinon l'adoption est retentée
  if (!GS.live) {
    let all = true;
    S.flights.forEach(f => {
      if (!gs.flights.some(x => x.fcId === f.fcId)) { if (!gsPutFlight(clone(f))) all = false; return; }
      if (!has(GS.base, f.fcId)) return;       // groupe présent des deux côtés : fusion à trois, ce que le module a changé depuis sa lecture l'emporte
      GS.seen[f.fcId] = GS.base[f.fcId];
      if (!gsMerge(f)) all = false;
    });
    if (!all) return false;
    gs = gsRead();
    if (!gs) return false;
  }
  const folds = {};
  S.flights.forEach(f => { if (UI.fold.has(f)) folds[f.fcId] = UI.fold.get(f); });
  restoreState({ theatre: gs.theatre, flights: gs.flights, sel: S.sel });
  S.flights.forEach(f => { if (has(folds, f.fcId)) UI.fold.set(f, folds[f.fcId]); });
  gsMarkAll();
  if (gsMarkRaw()) gsFixRaw();       // l'emport brut que la fiche portait est converti et écrit dès l'adoption
  GS.base = {};
  try { lsSet(KEY_STATE, JSON.stringify(fcStateDoc())); } catch (e) { /* l'écran marche sans */ }
  if (!quiet) renderAll();
  return true;
}
// Rend vrai si tout ce que le module a changé est dans la fiche.
function gsPush() {
  if (!GS.live) return gsAdopt();
  let ok = true;
  S.flights.forEach(f => {
    const j = gsStable(f);
    if (GS.seen[f.fcId] === j) return;
    if (gsMerge(f)) GS.seen[f.fcId] = j; else ok = false;
  });
  // seuls les groupes que l'utilisateur a supprimés (removeFlight) sont retirés de la fiche
  GS.removed = GS.removed.filter(id => {
    if (S.flights.some(f => f.fcId === id)) return false;
    if (gsRemoveFlight(id)) { delete GS.seen[id]; return false; }
    ok = false;
    return true;
  });
  return ok;
}
// Ce que les autres ont écrit : les groupes changés sont remplacés, les nouveaux ajoutés (à leur place dans la fiche), ceux qui ont disparu retirés ; la sélection reste sur le même groupe (sinon le premier).
// Un groupe en cours d'écriture locale s'écrit d'abord. Rend vrai si l'écran a changé (il est redessiné).
// Les départs marqués sont suivis après la relecture (un onglet en arrière-plan attend son retour). o.held : { routes, bases }, ce qu'un appelant dit lui-même en un message (fpSay) ;
// o.own : la route que ce module vient d'écrire, sa reprise ne se dit pas.
function gsPull(o) {
  const held = (o && o.held) || { routes: [], bases: [] };
  const done = changed => {
    if (document.visibilityState === 'visible') held.bases.push(...fpFollowNow());
    if (!(o && o.held)) fpSay(held.routes, held.bases);
    return changed;
  };
  flushWork();
  gsPrintMerge();       // un groupe apparu ou remplacé depuis : les canaux de sa datacard qu'il n'a pas passent à lui avant la relecture
  if (!GS.live) return done(gsRead() !== null && gsAdopt());
  const gs = gsRead();
  if (!gs) return false;
  const selId = S.flights[S.sel.f] ? S.flights[S.sel.f].fcId : null, byId = {}, inSet = {}, out = [], taken = [];
  S.flights.forEach(f => { byId[f.fcId] = f; });
  let changed = false, rewrite = false;
  gs.flights.forEach(raw => {
    inSet[raw.fcId] = true;
    const nf = restoreFlight(raw);
    if (!nf) { if (has(GS.seen, raw.fcId)) { delete GS.seen[raw.fcId]; changed = true; } return; }       // un groupe que le module ne sait pas lire : ni montré ni touché
    const cur = byId[raw.fcId], j = gsStable(nf);
    if (cur && (GS.seen[raw.fcId] === j || gsStable(cur) !== GS.seen[raw.fcId])) { out.push(cur); return; }
    if (cur && UI.fold.has(cur)) UI.fold.set(nf, UI.fold.get(cur));
    if (cur) refusedCarry(cur, nf);
    if (cur && cur.routeLink && nf.routeLink && cur.routeLink.rid === nf.routeLink.rid && !(o && o.own === nf.routeLink.rid) && (cur.routeLink.name !== nf.routeLink.name || JSON.stringify(cur.route ? cur.route.points : null) !== JSON.stringify(nf.route ? nf.route.points : null))) taken.push({ nf: nf, name: nf.routeLink.name });      // le Route Planner a repris la route de ce groupe
    GS.seen[raw.fcId] = j;
    if (gsHasRawLoadout(raw)) { GS.seen[raw.fcId] = gsStable(raw); rewrite = true; }       // l'emport brut est converti : gsFixRaw l'écrit, sans payloadIn
    out.push(nf);
    changed = true;
  });
  S.flights.forEach(f => {
    if (out.indexOf(f) >= 0 || inSet[f.fcId]) return;         // gardé, ou remplacé par sa version de la fiche : son état lu reste
    if (!has(GS.seen, f.fcId)) { out.push(f); return; }       // jamais écrit (le stockage a refusé) : gardé
    delete GS.seen[f.fcId];
    changed = true;
  });
  if (out.some((f, i) => f !== S.flights[i]) || out.length !== S.flights.length) changed = true;
  if (GS.theatre !== gs.theatre) changed = true;       // la fiche a changé de théâtre : le bandeau se réévalue
  GS.theatre = gs.theatre;
  if (!changed) return done(false);
  S.flights = out;
  const k = selId === null ? -1 : out.findIndex(f => f.fcId === selId);
  S.sel = k >= 0 ? { f: k, u: S.sel.u } : { f: 0, u: 0 };
  if (!S.flights[S.sel.f] || !S.flights[S.sel.f].units[S.sel.u]) S.sel.u = 0;
  if (UI.rtChoose !== null && !S.flights.some(f => f.fcId === UI.rtChoose)) UI.rtChoose = null;
  if (k < 0) Object.assign(UI.cmp, { saving: false, err: '', st: null });       // une saisie en cours (nom de preset) ne se perd que si le groupe choisi a disparu
  renderAll();
  if (rewrite) gsFixRaw();
  tcAdopt();
  if (taken.length && document.visibilityState === 'visible') {
    held.routes.push(...taken.map(x => fpTaken(x.nf, S.flights.indexOf(x.nf), x.name)));
  }
  return done(true);
}
// Un autre onglet écrit la fiche en plusieurs temps (un groupe, puis le lien de sa route) et le stockage met un instant à arriver d'un onglet à l'autre : le module relit après 300 ms de calme
// (la minuterie repart à chaque événement), pour ne pas convertir ni réécrire sur un état à moitié écrit.
function gsStorage(e) {
  if (e.key !== null && e.key !== KEY_FLIGHT_SET) return;
  clearTimeout(gsStorage._h);
  gsStorage._h = setTimeout(gsPull, 300);
}
// La migration prend les points d'une route lue brute au format du paquet (gsPackRoute du bloc partagé), à la vitesse sol du Route Planner
function gsPackFn(r, th) { return gsPackRoute(r, th, rpRead().state.gs); }
// Un échec d'écriture de la fiche (stockage plein), dit une fois par série d'échecs
function gsOnSaveFail() { showToast(tf('toast.gsFull'), { type: 'err', ms: 6000 }); }
const UNIT_KEYS = ['type', 'name', 'callsign', 'csRaw', 'onboard', 'livery', 'folded', 'radios', 'loadout', 'payloadIn', 'stand', 'props', 'addPropIn', 'spot'];       // payloadIn : l'emport brut d'un import, converti ici et jamais gardé ; addPropIn : l'AddPropAircraft brut d'un import, rangé dans props ici et jamais gardé ; spot : la place de pont choisie d'un état d'avant, jamais gardée (DCS la choisit)
// Un vol de l'état : en v1 (fc_state_v1, fichier de travail d'avant) le type est au vol et chaque unité le prend ; en v2 chaque unité porte le sien.
// Un vol dont une unité a un type non vide hors de PAYLOAD_TYPES est écarté ; une unité sans type ('' : à choisir) et un groupe sans unité (né au Route Planner) sont valides.
function restoreFlight(f) {       // un groupe sans fcId en reçoit un par restoreState (gsLegacyIds) ; ici un identifiant au hasard seulement en dernier recours
  if (!isObj(f)) return null;
  const rawUnits = (Array.isArray(f.units) ? f.units : []).filter(isObj).slice(0, MAX_UNITS);
  const types = rawUnits.map(u => (typeof u.type === 'string' ? u.type : (typeof f.type === 'string' ? f.type : '')));
  if (types.some(x => x !== '' && PAYLOAD_TYPES.indexOf(x) < 0)) return null;
  const nf = newFlight();
  Object.keys(f).forEach(k => { if (uiKeyOk(k) && ['name', 'type', 'coalition', 'route', 'routeLink', 'units'].indexOf(k) < 0) nf[k] = f[k]; });
  if (Object.prototype.hasOwnProperty.call(f, 'kneeboard')) { const kl = kbCleanLines(f.kneeboard); if (kl.length) nf.kneeboard = kl; else delete nf.kneeboard; }       // les pages du kneeboard : des lignes lisibles seulement (un groupe sans page n'a pas la clé)
  if (typeof nf.fcId !== 'string' || nf.fcId === '') nf.fcId = newId();
  nf.name = str(f.name);
  nf.coalition = (f.coalition === 'blue' || f.coalition === 'red') ? f.coalition : '';
  nf.route = (isObj(f.route) && isObj(f.route.points)) ? gsRouteCopy(f.route.points, f.route.missionDate, f.route.times) : null;       // la date reçue avec la route (missionDate) et ses heures (times) la suivent
  if (nf.route && isObj(f.routeLink) && ridOk(f.routeLink.rid)) nf.routeLink = { rid: f.routeLink.rid, name: str(f.routeLink.name) };       // le lien avec le Route Planner ne se garde que s'il y a une route
  nf.base = Number.isInteger(f.base) && f.base >= 0 ? f.base : null;       // la base de départ (airdromeId) et le départ : une valeur illisible redevient le défaut
  nf.baseTh = nf.base !== null && thOk(f.baseTh) ? f.baseTh : '';       // le théâtre où la base a été choisie ('' : un groupe d'avant, lu comme le théâtre où l'on lit les bases)
  nf.start = FP_STARTS.indexOf(f.start) >= 0 ? f.start : 'air';
  if (nf.base === null && (nf.start === 'parking' || nf.start === 'parkingHot')) nf.start = 'air';
  else if (nf.base !== null && (nf.start === 'air' || nf.start === 'ground')) nf.start = 'parking';
  if (nf.ship !== undefined || nf.shipBack !== undefined) fpRestoreShip(nf, f.start);       // le navire de départ (ship, shipBack) : après la base, qui l'emporte
  nf.units = rawUnits.map((u, i) => {
    const nu = fcNewUnit(types[i]);
    nu.name = str(u.name); nu.callsign = str(u.callsign); nu.csRaw = u.csRaw; nu.onboard = str(u.onboard); nu.livery = str(u.livery);
    nu.stand = nf.base !== null && Number.isInteger(u.stand) && u.stand >= 0 ? u.stand : null;       // la place (parking) dans la base du groupe
    nu.folded = u.folded === true;          // carte repliée : un état d'écran, gardé avec le travail, jamais dans le paquet
    nu.radios = isObj(u.radios) ? u.radios : {};
    Object.keys(u).forEach(k => { if (uiKeyOk(k) && UNIT_KEYS.indexOf(k) < 0) nu[k] = u[k]; });       // une clé inconnue d'une unité est gardée telle quelle
    nu.props = fcPropsRead(nu.type, isObj(u.addPropIn) ? u.addPropIn : u.props);       // les options d'équipement : un import (addPropIn) remplace ; une valeur hors règle redevient le défaut, une clé hors table est gardée
    nu.loadout = (isObj(u.loadout) && isObj(u.loadout.pylons)) ? u.loadout : null;
    if (nu.loadout) loBring(nu.type, k => nu.loadout[k], (k, v) => { nu.loadout[k] = v; });       // un fichier de travail édité : jamais de valeur hors règle
    if (nu.loadout && !nu.loadout.base && !nu.loadout.modified && nu.loadout.key !== '~empty') nu.loadout.base = loSnap(nu.loadout);      // un emport d'avant le lot, non modifié : son contenu présent est sa source     // un fichier de travail édité : jamais de valeur négative
    if (isObj(u.payloadIn) && nu.type !== '') { const lo = loadoutFromPayload(nu.type, u.payloadIn); if (lo) nu.loadout = lo; }       // l'emport brut d'un import (bloc d'import commun) devient l'emport « importé », limites comprises
    return nu;
  });
  if (!nf.units.length && PAYLOAD_TYPES.indexOf(f.type) >= 0) nf.units.push(fcNewUnit(f.type));       // un vol d'avant (le type au vol, sans unité) reprend une unité ; un groupe sans unité en reste sans
  return nf;
}
function restoreState(st) {
  if (!isObj(st) || !Array.isArray(st.flights)) return false;
  S.flights = gsLegacyIds(st.flights).map(restoreFlight).filter(Boolean);       // un groupe sans fcId, ou au fcId déjà pris, reçoit le même identifiant ('fv1' + rang) qu'à la migration : aucun groupe n'est écarté
  foldLoad();       // le repli choisi des groupes, relu de fc_folds_v1
  const sel = st.sel;
  S.sel = (isObj(sel) && Number.isInteger(sel.f) && Number.isInteger(sel.u)) ? { f: sel.f, u: sel.u } : { f: 0, u: 0 };
  const sf = S.flights[S.sel.f];
  if (!sf) S.sel = { f: 0, u: 0 }; else if (!sf.units[S.sel.u]) S.sel.u = 0;
  return true;
}

// ---------- 2. Modèle : vols, unités, radios, emport, livrée, résumé ----------
function newId() { return gsNewId(); }       // l'identifiant d'un groupe est celui du bloc partagé
// Chaque vol porte un fcId stable, jamais écrit dans le paquet : un vol renommé reste le même vol pour les liens avec le Route Planner et le Datacard Generator.
const DEFAULT_TYPE = 'Mi-24P';      // la première unité d'un vol neuf ; une unité ajoutée prend le type de la dernière de son vol
// newUnit(type) et csText(v) sont définis par le bloc d'import commun ; sans type donné, le type par défaut (Mi-24P) ; '' : une unité sans type.
function fcNewUnit(type) { const u = newUnit(type); u.stand = null; u.props = {}; return u; }       // une unité du module porte toujours sa place (null : aucune) et ses options d'équipement (props : { id: valeur } ; {} : les défauts du jeu)
// Une unité créée dans le module (la première d'un groupe neuf, une unité ajoutée) part avec les canaux que l'éditeur de mission met par défaut à son type (fcRadioDefaults) ; une unité lue (restoreFlight) garde les siens.
function fcMadeUnit(type) { const u = fcNewUnit(type); u.radios = fcRadioDefaults(u.type); return u; }
function newFlight() { return { fcId: newId(), name: '', coalition: '', route: null, base: null, baseTh: '', start: 'air', units: [fcMadeUnit()] }; }

function flightLabel(f, fi) { return f.name.trim() || tf('fl.title', fi + 1); }
// Le type d'une unité d'un vol lu (paquet ou mission, v1 ou v2) : le sien, sinon, en v1, celui du vol (aircraftType) ; '' si aucun.
function unitTypeOf(f, u) { return isObj(u) && typeof u.type === 'string' && u.type !== '' ? u.type : (isObj(f) && typeof f.aircraftType === 'string' ? f.aircraftType : ''); }
// Les types d'un vol lu, distincts, dans l'ordre de ses unités (un vol v1 sans unité garde son aircraftType) ; leur texte : « Mi-24P + Mi-8MT » (vide si aucune unité n'a de type).
function flightTypes(f) {
  const out = [], us = (isObj(f) && Array.isArray(f.units) ? f.units : []).filter(isObj);
  us.forEach(u => { const x = unitTypeOf(f, u); if (x !== '' && out.indexOf(x) < 0) out.push(x); });
  if (!us.length && isObj(f) && typeof f.aircraftType === 'string' && f.aircraftType !== '') out.push(f.aircraftType);
  return out;
}
function flightTypesLabel(f) { return flightTypes(f).map(gameAircraftName).join(' + '); }
// Les types d'un vol du module, dans l'ordre des unités, distincts, avec le nom d'affichage de chacun.
function modTypes(f) { const out = []; f.units.forEach(u => { if (out.indexOf(u.type) < 0) out.push(u.type); }); return out; }
// Le nom d'un type ; '' (une unité sans type, à choisir) se dit « type à choisir ».
function typeLabel(x) { return x === '' ? t('sum.type.pick') : gameAircraftName(x); }
function modTypesLabel(f) { return modTypes(f).map(typeLabel).join(' + '); }
// Un nom de vol se compare rogné des deux côtés ; la casse compte (« Hind 1 » et « HIND 1 » sont deux vols).
function nameKey(s) { return String(s).trim(); }
function unitDefaultName(f, fi, ui) { return flightLabel(f, fi) + '-' + (ui + 1); }
function unitLabel(f, fi, u, ui) { return u.name.trim() || unitDefaultName(f, fi, ui); }
function selUnit() {
  const f = S.flights[S.sel.f], u = f && f.units[S.sel.u];
  return u ? { f: f, fi: S.sel.f, u: u, ui: S.sel.u } : null;
}

// Indicatif (csText est celui du bloc d'import) : un nombre s'écrit en nombre, un texte en { name } ; une table importée est gardée telle quelle tant que le champ ne change pas.
function csValue(u) {
  if (u.csRaw !== undefined && u.csRaw !== null && csText(u.csRaw) === u.callsign) return u.csRaw;
  const x = u.callsign.trim();
  if (x === '') return null;
  return /^\d+$/.test(x) ? Number(x) : { name: x };
}

// ----- Radios -----
function radioPosts(type) { return radioPostsOf(type); }
// Un poste que la mission ne pré-règle pas : ses entrées sont des fréquences, sans numéro de canal.
function radioIsFree(type, r) { return radioFreeCount(type, r) > 0; }
// Une saisie refusée (hors de la bande du poste, ou qui n'est pas un nombre) n'est jamais écrite dans la fiche : la fiche garde la valeur d'avant. Le texte refusé ne vit qu'ici, dans la page ouverte,
// attaché à l'objet de l'unité (jamais à un rang) : « poste|canal » → texte tapé. Le champ le montre, marqué, et l'export reste bloqué tant qu'il en montre un ; il disparaît avec l'unité, au rechargement,
// au changement de type, à « Recopier » (qui copie la fiche) et quand la fiche change ce canal ailleurs (import, Datacard Generator). Une fréquence hors bande déjà dans la fiche n'a rien à voir avec lui.
const REFUSED = new WeakMap();
function refusedGet(u, r, c) { const m = REFUSED.get(u); return m && has(m, r + '|' + c) ? m[r + '|' + c] : undefined; }
function refusedSet(u, r, c, text) { let m = REFUSED.get(u); if (!m) { m = {}; REFUSED.set(u, m); } m[r + '|' + c] = text; }
function refusedClear(u, r, c) { const m = REFUSED.get(u); if (m) { delete m[r + '|' + c]; if (!Object.keys(m).length) REFUSED.delete(u); } }
// Ce que le champ montre : le texte refusé s'il y en a un, sinon la valeur de la fiche.
function chanShown(u, r, c) { const t = refusedGet(u, r, c); return t !== undefined ? t : chanValue(u, r, c); }
// La fiche a été relue (un autre module l'a écrite) : les textes refusés d'une unité ne suivent que si le groupe a les mêmes unités, du même type, et que le canal n'a pas changé dans la fiche.
function refusedCarry(cur, nf) {
  if (cur.units.length !== nf.units.length) return;
  cur.units.forEach((cu, i) => {
    const m = REFUSED.get(cu), nu = nf.units[i];
    if (!m || cu.type !== nu.type) return;
    Object.keys(m).forEach(k => { const p = k.split('|'); if (chanValue(cu, p[0], p[1]) === chanValue(nu, p[0], p[1])) refusedSet(nu, p[0], p[1], m[k]); });
  });
}
function chanValue(u, r, c) { return (u.radios[r] && u.radios[r][c] !== undefined) ? String(u.radios[r][c]) : ''; }
function parseFreq(s) {
  const x = String(s).trim().replace(',', '.');
  if (x === '') return { empty: true };
  return /^\d+(\.\d+)?$/.test(x) ? { v: Number(x) } : { nan: true };
}
function fmtMHz(v) { return String(v).replace('.', CURRENT_LANG === 'fr' ? ',' : '.'); }
// La bande d'un poste : radioBand (radio_bands_block.py), [[bas, haut], …] ; dans la bande = dans l'un de ses intervalles (bornes comprises).
function inBand(band, v) { return radioInBand(band, v); }
// La bande en clair, comme sous le titre du poste, de la forme « bas–haut · bas–haut MHz ».
function bandText(type, r) { const b = radioBand(type, r); return b.length ? b.map(x => fmtMHz(x[0]) + '–' + fmtMHz(x[1])).join(' · ') + ' MHz' : t('rad.band.none'); }
// Les attributs min et max d'un champ : la bande la plus large du poste ; null (ni min ni max) quand la bande n'est pas connue.
function bandHull(type, r) {
  const b = radioBand(type, r);
  if (!b.length) return null;
  return [Math.min.apply(null, b.map(x => x[0])), Math.max.apply(null, b.map(x => x[1]))];
}
// Défauts d'un poste : { first (le premier message), bad (les canaux fautifs), block (ceux dont le champ montre un texte refusé : ils bloquent l'export) }. Une fréquence hors de la bande du poste ou non numérique est signalée ;
// celle de la fiche ne bloque pas, le texte refusé (jamais écrit) bloque.
// Un poste non pré-réglé nomme ses entrées « Fréquence n », jamais « Canal n ».
function radioIssues(f, u, r) {
  const ty = u.type, free = radioIsFree(ty, r);
  const bad = [], block = [];
  let first = '';
  for (let c = 1; c <= radioSlotsOf(ty, r); c++) {
    const ref = refusedGet(u, r, c), raw = ref !== undefined ? ref : chanValue(u, r, c), p = parseFreq(raw), ch = free ? c : radioCockpitChannel(ty, r, c);
    let msg = '';
    if (p.nan) msg = tf(free ? 'rad.err.nan.f' : 'rad.err.nan', ch, raw);
    else if (p.v !== undefined && !inBand(radioBand(ty, r), p.v)) msg = tf(free ? 'rad.err.range.f' : 'rad.err.range', ch, fmtMHz(p.v), bandText(ty, r));
    if (msg) {
      bad.push(c); first = first || msg;
      if (ref !== undefined) block.push(c);
    }
  }
  return { first: first, bad: bad, block: block };
}
function radioCount(f, u) {
  let n = 0;
  radioPosts(u.type).forEach(r => { for (let c = 1; c <= radioSlotsOf(u.type, r); c++) if (chanValue(u, r, c).trim() !== '') n++; });
  return n;
}
// Les canaux que l'éditeur de mission met par défaut à un type (RADIO_DEFAULTS, tirée de panel_radio au build) : une copie, réduite aux postes et aux canaux que radioSlotsOf connaît ; {} pour un type sans table. Un poste libre (RADIO_FREE) n'a pas de défaut.
function fcRadioDefaults(type) {
  const out = {};
  if (!Object.prototype.hasOwnProperty.call(RADIO_DEFAULTS, type)) return out;
  Object.keys(RADIO_DEFAULTS[type]).forEach(r => {
    const src = RADIO_DEFAULTS[type][r], n = radioSlotsOf(type, r), post = {};
    if (radioIsFree(type, r)) return;
    for (let c = 1; c <= n; c++) if (src[c] !== undefined) post[c] = src[c];
    if (Object.keys(post).length) out[r] = post;
  });
  return out;
}
// Les radios d'une unité sont-elles encore exactement les défauts de son type ? Comparaison par valeur numérique ; un canal vide ou absent n'égale pas un défaut, et une valeur là où le défaut n'en a pas diffère.
function fcRadiosAreDefault(u) {
  const def = fcRadioDefaults(u.type);
  return radioPosts(u.type).every(r => {
    for (let c = 1; c <= radioSlotsOf(u.type, r); c++) {
      const p = parseFreq(chanValue(u, r, c)), d = def[r] && def[r][c] !== undefined ? Number(def[r][c]) : undefined;
      if (d === undefined ? p.v !== undefined || p.nan : p.v !== d) return false;
    }
    return true;
  });
}

// ----- Emport : réglages (carburant, leurres, paillettes, canon) -----
// Carburant : de 0 à fuel_max ; canon : un entier de 0 à 100 ; leurres et paillettes : des entiers dont la charge tient dans le plafond de l'appareil
// (leurres × taille + paillettes × taille ≤ charge_total : chargeLimit, la règle du Loadout Editor) ; sans plafond dans la table, aucune borne.
function loLimit(type, k) { return payloadDefaults(type)[k]; }     // le maximum du carburant et du canon ; le nombre par défaut de leurres et de paillettes
function loLim(type) { return has(AIRCRAFT_LIMITS, type) ? AIRCRAFT_LIMITS[type] : null; }
// La borne HTML d'un champ : le plus grand nombre de leurres ou de paillettes que l'appareil porte à lui seul (payloadCountMax), le maximum du carburant, 100 pour le canon.
function loFieldMax(type, k) {
  if (k === 'gun') return 100;
  if (k === 'fuel') return payloadDefaults(type).fuel;
  return payloadCountMax(type, k);
}
// « leurres + paillettes ≤ 192 » ; quand une charge pèse plus d'une unité : « leurres × 2 + paillettes ≤ 180 »
// Une charge de taille nulle (un type sans paillettes, ou sans leurres) ne s'écrit jamais « × 0 » : la règle ne parle que de l'autre ; les deux nulles : « max 0 ».
function chargeRule(cl) {
  const w = k => k === 1 ? '' : ' × ' + k;
  if (cl.fs === 0 && cl.cs === 0) return tf('lo.max', 0);
  if (cl.cs === 0 || cl.fs === 0) {
    const k = cl.cs === 0 ? cl.fs : cl.cs;
    return k === 1 ? tf('lo.max', cl.total) : t(cl.cs === 0 ? 'set.charge.fl' : 'set.charge.ch').replace('{k}', k).replace('{n}', cl.total);
  }
  return t('set.charge').replace('{fs}', w(cl.fs)).replace('{cs}', w(cl.cs)).replace('{n}', cl.total);
}
// Un type porte des paillettes quand la charge qu'on en donne (chargeLimit) pèse quelque chose (cs > 0) ; sans plafond dans la table, quand son nombre par défaut est au-dessus de 0.
// Le canon : un type n'a de curseur et de champ canon que s'il a des obus (AmmoWeight de la table des masses > 0), comme l'éditeur de DCS ; le plein par défaut est payloadDefaults.gun (100).
function loHasGun(type) { return has(AIRCRAFT_MASSES, type) && AIRCRAFT_MASSES[type].ammo > 0; }
// ----- Équipement : les options d'appareil de l'éditeur de DCS (AddPropAircraft) -----
// La table des masses (data/aircraft_masses.json) porte, pour un type qui en a, la liste de ses options qui pèsent : une case (kind 'check', def : booléen, weight ou weightWhenOn) ou une liste (kind 'list', def : l'id d'une valeur,
// values : { id, label, weightWhenOn ou weightDependentOfFuel }). Une unité porte props = { id: valeur } : une case est un booléen, une liste l'id d'une valeur ; ce qui manque vaut le défaut du jeu.
// La masse est celle de payloadTakeoff (payload_block.py), le même calcul que l'éditeur et le Datacard Generator.
function eqOptions(type) { return has(AIRCRAFT_MASSES, type) && Array.isArray(AIRCRAFT_MASSES[type].options) ? AIRCRAFT_MASSES[type].options : []; }
// Une valeur lue (état, fichier de travail, import) : hors règle (case non booléenne, id de liste inconnu), l'option redevient son défaut (la clé s'en va) ; une clé que la table ne connaît pas est gardée telle quelle.
function fcPropsRead(type, raw) {
  const out = isObj(raw) ? clone(raw) : {};
  eqOptions(type).forEach(o => {
    if (!has(out, o.id)) return;
    const v = out[o.id];
    if (o.kind === 'list' ? !o.values.some(x => x.id === v) : typeof v !== 'boolean') delete out[o.id];
  });
  return out;
}
// Les options d'un type avec leur valeur : un booléen (case) ou l'id d'une valeur (liste) ; toutes, dans l'ordre du jeu.
function eqValue(o, props) { const c = payloadOptionChoice(o, props); return o.kind === 'list' ? (c.value ? c.value.id : o.def) : c.on; }
// L'AddPropAircraft d'une unité pour le paquet : toutes les options de la table avec leur valeur, puis les clés hors table gardées ; absent (null) pour un type sans option ni clé gardée (une unité dont props porte des clés hors table les exporte même si son type n'a pas d'option dans la table).
function unitPropsOut(u) {
  const opts = eqOptions(u.type);
  if (!opts.length && !Object.keys(isObj(u.props) ? u.props : {}).length) return null;
  const out = {}, ids = {};
  opts.forEach(o => { out[o.id] = eqValue(o, u.props); ids[o.id] = true; });
  Object.keys(isObj(u.props) ? u.props : {}).forEach(k => { if (uiKeyOk(k) && !has(ids, k)) out[k] = u.props[k]; });
  return out;
}
const EQ_FR = {
  ExhaustScreen: 'Écran IR des tuyères', AdditionalArmor: 'Blindage additionnel', CargoHalfdoor: 'Demi-porte cargo', DustProtectionDevices: 'Filtres à sable (EAPS)',
  'Remove doors': 'Portes retirées', PDU: 'Afficheur pilote (PDU)', 'MMS removal': 'Viseur de mât retiré (MMS)', ALQ144: 'Brouilleur IR AN/ALQ-144', LoadWater: 'Eau embarquée (500 lb)',
  MW50TankContents: 'Réservoir MW / carburant', FW_MW50TankContents: 'Réservoir MW / carburant', WaterTankContents: 'Réservoir d’eau', SoloFlight: 'Vol solo',
  needsGCAlign: 'Avion froid : alignement GC requis', InitAlertStatus: 'Avion froid en alerte', landingTorch: 'Phare d’atterrissage', AARProbe: 'Perche de ravitaillement retirée',
  MountSIRENA: 'Détecteur SPO-2 Sirena monté'
};
const EQ_VAL_FR = { Empty: 'Vide', 'MW-50 Mix': 'Mélange MW-50', 'B-4 Gasoline': 'Essence B-4', 'Additional fuel': 'Carburant supplémentaire', Water: 'Eau' };
function eqLabel(o) { return CURRENT_LANG === 'fr' && has(EQ_FR, o.id) ? EQ_FR[o.id] : o.label; }
function eqValLabel(v) { return CURRENT_LANG === 'fr' && has(EQ_VAL_FR, v.label) ? EQ_VAL_FR[v.label] : v.label; }
function eqMass(kg) { return (kg < 0 ? '−' : '') + massTxt(Math.abs(kg)); }       // signée : « −80 kg »
function eqHtml(f, ui) {
  const u = f.units[ui], opts = eqOptions(u.type);
  if (!opts.length) return '';
  const at = `data-u="${ui}"`, un = massU();
  const items = opts.map(o => {
    const val = eqValue(o, u.props);
    if (o.kind === 'check') {
      return `<label class="pk-chk"><input type="checkbox" data-eq="${esc(o.id)}" ${at}${val ? ' checked' : ''}> ${esc(eqLabel(o) + ' · ' + eqMass((o.weight || 0) + (o.weightWhenOn || 0)) + ' ' + un)}</label>`;
    }
    const choices = o.values.map(v => ({ v: String(v.id), l: eqValLabel(v) + ' · ' + eqMass(v.weightDependentOfFuel !== undefined ? v.weightDependentOfFuel : (v.weightWhenOn || 0)) + ' ' + un + (v.weightDependentOfFuel !== undefined ? ' ' + t('eq.full') : '') }));
    return fieldHtml(eqLabel(o), selectHtml(`data-eq="${esc(o.id)}" ${at}`, eqLabel(o), choices, String(val)));
  });
  return `<div class="ed-field fc-eq"><label>${esc(t('eq.title'))}</label><div class="fc-eq-list">${items.join('')}</div></div>`;
}
// Un geste sur une option : la valeur s'écrit dans les props de l'unité choisie ; la masse suit au même instant, le travail est gardé.
function eqChange(el) {
  const su = selUnit(), id = el.getAttribute('data-eq'), o = su ? eqOptions(su.u.type).filter(x => x.id === id)[0] : null;
  if (!o) return;
  if (!isObj(su.u.props)) su.u.props = {};
  su.u.props[id] = o.kind === 'list' ? Number(el.value) : el.checked;
  cmpUpdateTotal();
  refreshAll();
}
function loCarriesChaff(type) {
  const cl = chargeLimit(loLim(type));
  return cl ? cl.cs > 0 : payloadDefaults(type).chaff > 0;
}
// Leurres et paillettes au-dessus du plafond : { cl, used } ; null s'ils tiennent (ou si la table ne donne pas de plafond).
function loChargeOver(type, flare, chaff) {
  const cl = chargeLimit(loLim(type));
  if (!cl) return null;
  const used = flare * cl.fs + chaff * cl.cs;
  return used > cl.total ? { cl: cl, used: used } : null;
}
// Le nom d'un champ d'emport ; le carburant porte l'unité de masse choisie. Sa valeur s'affiche dans cette unité (loShow) ; l'emport la garde en kg.
function loName(k) { return k === 'fuel' ? tu('lo.fuel') : t('lo.' + k); }
// En kg, le plein (le carburant égal au maximum de la table pour ce type) s'affiche arrondi au kilo, comme la note et l'attribut max du champ ; toute autre valeur s'affiche telle quelle. Affichage seulement : l'emport garde le maximum exact.
function loShow(k, kgText, type) {
  if (k !== 'fuel') return kgText;
  const n = loNumber(kgText);
  if (UMASS !== 'lb') return type !== undefined && n !== undefined && n === loLimit(type, 'fuel') ? String(Math.round(n)) : kgText;
  return n === undefined ? kgText : String(Math.round(payloadMassIn(n, 'lb')));
}
// Lit la saisie d'un champ : { v: nombre } ou { bad: true } (illisible, négative ; non entière pour les leurres, les paillettes et le canon). Le carburant garde trois décimales.
function loRead(k, raw, badInput) {
  const x = String(raw).trim().replace(',', '.');
  if (badInput || !/^-?(\d+(\.\d*)?|\.\d+)(e[+-]?\d+)?$/i.test(x)) return { bad: true };
  const n = Number(x);
  if (!isFinite(n) || n < 0 || (k !== 'fuel' && !Number.isInteger(n))) return { bad: true };
  return { v: k === 'fuel' ? Math.round(n * 1000) / 1000 : n };
}
// La règle, pour la saisie `raw` du champ `k` de l'unité de type `type` dont l'emport est `lo` (null : les défauts) : { text } si elle est permise (le texte écrit dans le champ et l'emport),
// { err } sinon (le texte du toast : la règle, avec « ⚠ » en tête).
function loCheck(type, lo, k, raw, badInput) {
  const r = loRead(k, raw, badInput), d = payloadDefaults(type), name = loName(k);
  if (r.bad) return { err: tf('lo.refused.bad', name) };
  if (k === 'gun' && r.v > 100) return { err: tf('lo.refused.bad', name) };
  if (k === 'fuel') {
    const lim = loLim(type), lb = UMASS === 'lb', fmax = lim && typeof lim.fuel_max === 'number' ? lim.fuel_max : null;
    if (lb) {
      // en lb : la limite est celle qu'affichent la note et l'attribut max (le maximum en kg arrondi à la livre) ; une saisie qui ne la dépasse pas est permise et s'écrit en kg au dixième, sans passer le maximum
      const lbMax = fmax === null ? null : Math.round(payloadMassIn(fmax, 'lb'));
      if (lbMax !== null && r.v > lbMax) return { err: tfu('lo.refused.fuel', cmpNum(r.v), cmpNum(lbMax)) };
      const kg = Math.round(r.v * PAYLOAD_KG_PER_LB * 10) / 10;
      return { text: String(fmax === null ? kg : Math.min(kg, fmax)) };
    }
    // en kg, comme en lb : la limite est celle qu'affichent la note et l'attribut max (le maximum arrondi au kilogramme) ; une saisie qui ne la dépasse pas est permise et s'écrit sans passer le maximum exact
    // la borne permise : le plus grand du maximum arrondi (celui qu'affichent la note et l'attribut max) et du maximum exact ; le refus écrit la saisie avec ses décimales (trois au plus), la borne arrondie
    const kg = r.v, kgMax = fmax === null ? null : Math.max(Math.round(fmax), fmax);
    if (kgMax !== null && kg > kgMax) return { err: tfu('lo.refused.fuel', massDec(r.v), cmpNum(fmax)) };
    return { text: String(fmax === null ? kg : Math.min(kg, fmax)) };
  }
  if (k === 'flare' || k === 'chaff') {
    const other = k === 'flare' ? 'chaff' : 'flare', o = lo ? loNumber(lo[other]) : undefined, ov = o === undefined ? d[other] : o;
    const over = loChargeOver(type, k === 'flare' ? r.v : ov, k === 'flare' ? ov : r.v);
    if (over) {
      return { err: tf('lo.refused.charge', chargeRule(over.cl), String(Math.round(over.used * 100) / 100)) };
    }
  }
  return { text: String(r.v) };
}
// Ramène dans la règle les réglages d'un emport reçu (import, état rouvert, fichier de travail) : un fichier ne se discute pas, rien n'est refusé. Carburant et canon dans [0, limite de la table] ;
// leurres et paillettes gardés tels quels (entiers, jamais négatifs) s'ils tiennent dans le plafond, sinon tous deux aux valeurs par défaut du type ; les paillettes à 0 pour un type qui n'en porte pas. `get(k)` lit le brut, `set(k, texte)` l'écrit ;
// rend le nombre de réglages qui ont bougé (le couple leurres et paillettes compte pour un).
function loBring(type, get, set) {
  let moved = 0;
  ['fuel', 'gun'].forEach(k => { const c = clampNum(get(k), 0, loLimit(type, k), k !== 'fuel'); if (c.v !== null) { set(k, c.v); moved += c.n; } });
  const d = payloadDefaults(type);
  // une limite inconnue de la table (null) : le réglage vaut 0, jamais « null » ni un texte reçu ; il ne compte comme bougé que s'il portait un nombre non nul
  const zero = k => { const n = loNumber(get(k)); return { v: '0', n: (n !== undefined && n !== 0) ? 1 : 0 }; };
  const f = payloadKnown(type, 'flare') ? clampNum(get('flare'), 0, Infinity, true) : zero('flare');
  let h = payloadKnown(type, 'chaff') ? clampNum(get('chaff'), 0, Infinity, true) : zero('chaff');
  if (!loCarriesChaff(type) && h.v !== null) h = { v: '0', n: (h.n || h.v !== '0') ? 1 : 0 };       // un type sans paillettes n'en garde pas : l'emport et l'export disent la même valeur
  const cur = (c, k) => { if (c.v !== null) return Number(c.v); const n = loNumber(get(k)); return n === undefined ? d[k] : n; };
  if (loChargeOver(type, cur(f, 'flare'), cur(h, 'chaff'))) { set('flare', String(d.flare)); set('chaff', String(d.chaff)); moved += 1; }
  else { if (f.v !== null) { set('flare', f.v); moved += f.n; } if (h.v !== null) { set('chaff', h.v); moved += h.n; } }
  return moved;
}
// Ramène une valeur dans [min, max] : { v: texte, n: 1 si elle a bougé } ; { v: null } si ce n'est pas un nombre. Les décimales en trop s'arrondissent sans compter.
function clampNum(raw, min, max, int) {
  const x = String(raw).trim().replace(',', '.');
  if (!/^-?\d+(\.\d+)?$/.test(x)) return { v: null, n: 0 };
  let n = Number(x), moved = 0;
  if (n < min) { n = min; moved = 1; } else if (n > max) { n = max; moved = 1; }
  n = int ? Math.round(n) : Math.round(n * 1000) / 1000;
  return { v: String(n), n: moved };
}
function cleanPylons(pylons) {
  const out = {};
  Object.keys(pylons).forEach(n => { if (uiKeyOk(n) && isObj(pylons[n]) && typeof pylons[n].CLSID === 'string' && pylons[n].CLSID !== '') out[n] = clone(pylons[n]); });
  return out;
}
// Un emport d'unité : { key, label, src, modified, pylons, fuel, flare, chaff, gun } ; les réglages viennent de `prev` s'il y en a un, sinon des défauts de la table.
function makeLoadout(type, meta, pylons, prev) {
  const lo = { key: meta.key, label: meta.label, src: meta.src, modified: false, pylons: cleanPylons(pylons) };
  LO_FIELDS.forEach(k => { lo[k] = prev ? prev[k] : String(loLimit(type, k)); });
  if (meta.key !== '~empty') lo.base = loSnap(lo);
  return lo;
}
// « (modifié) » par comparaison : l'emport garde la photo de sa source (preset, copie, import) ; la puce dit qu'il en diffère (stations et réglages) et s'efface s'il lui redevient identique.
function loSnap(lo) { const o = { pylons: clone(cleanPylons(lo.pylons)) }; LO_FIELDS.forEach(k => { o[k] = lo[k]; }); return o; }
function stableJson(v) {
  if (Array.isArray(v)) return '[' + v.map(stableJson).join(',') + ']';
  if (isObj(v)) return '{' + Object.keys(v).sort().map(k => JSON.stringify(k) + ':' + stableJson(v[k])).join(',') + '}';
  return JSON.stringify(v);
}
function loSame(a, b) {
  if (stableJson(cleanPylons(a.pylons)) !== stableJson(cleanPylons(b.pylons))) return false;
  return LO_FIELDS.every(k => { const x = loNumber(a[k]), y = loNumber(b[k]); return (x !== undefined && y !== undefined) ? x === y : String(a[k]) === String(b[k]); });
}
// Recalcule la puce ; sans photo de la source (un état d'avant), elle garde ce qu'elle avait.
function loTouch(lo) { if (lo && lo.base) lo.modified = !loSame(lo, lo.base); }
function loadoutFromPayload(type, p) {
  if (!isObj(p) || !isObj(p.pylons)) return null;
  const pylons = {};
  Object.keys(p.pylons).forEach(k => { if (/^\d+$/.test(k)) pylons[k] = p.pylons[k]; });
  const lo = makeLoadout(type, { key: 'imp', label: t('lo.imported'), src: t('lo.src.imp') }, pylons, null);
  // hors règle : carburant et canon ramenés à la limite de la table ; leurres et paillettes gardés tels quels s'ils tiennent dans le plafond, sinon aux valeurs par défaut du type ; compté à la ligne d'état
  UI.clamped += loBring(type, k => (p[k] !== undefined ? p[k] : lo[k]), (k, v) => { lo[k] = v; });
  lo.base = loSnap(lo);
  return lo;
}
// L'étiquette d'un emport copié suit la langue (« copié de Franken 1-1 ») ; les autres gardent celle qu'ils ont reçue.
function loLabel(lo) { return lo.key === 'copy' && typeof lo.from === 'string' ? tf('cmp.copied', lo.from) : lo.label; }
function loSrc(lo) { return lo.key === 'copy' ? t('lo.src.copy') : (lo.src || ''); }
function loadoutName(lo) { return lo ? loLabel(lo) + (lo.modified ? ' · ' + t('cmp.mod') : '') : t('u.loadout.none'); }
// Dans le résumé du vol replié seulement : « emport importé », « emport <nom> », suivis de « (modifié) » s'il l'est (le mot « emport » est déjà dans l'étiquette de l'emport importé).
function loadoutSummary(lo) {
  const name = lo.key === 'imp' ? lo.label : (lo.key === '~empty' ? t('sum.loadout.custom') : tf('sum.loadout', loLabel(lo)));
  return lo.modified ? name + ' (' + t('cmp.mod') + ')' : name;
}

// ----- Mes presets : un nom, des stations, et les réglages de l'emport et les options d'équipement qu'ils ont gardés -----
function presetName(p) { return str(p.displayName) || str(p.name); }
// La clé d'un preset est son identifiant, donné à sa création (un preset ancien en reçoit un à la lecture) : elle ne dépend plus de son rang.
function newPresetId() { return 'p' + newId().slice(1); }
function presetsFor(type) {
  return (LIB.mine[type] || []).map(p => ({ key: 'm:' + p.id, label: presetName(p), preset: p, src: t('lo.src.mine') }));
}
// Le nom d'une arme tel qu'affiché : celui des tables (sans nom : le CLSID), suivi de son côté quand payloadWeaponSide en donne un (« Kord 12.7mm HMG (gauche) »).
function weaponLabel(type, clsid) {
  const nm = payloadWeaponName(clsid);
  if (nm === null) return String(clsid);      // une arme sans nom dans les tables : son CLSID, comme Mission Tools
  if (!nm) return nm;
  const side = payloadWeaponSide(type, clsid);
  return side ? nm + ' ' + t(side === 'L' ? 'w.left' : 'w.right') : nm;
}
function mineCount() { return PAYLOAD_TYPES.reduce((n, ty) => n + (LIB.mine[ty] || []).length, 0); }

// ----- Livrée : un <select>, jamais un texte libre -----
// La liste d'un type = les livrées du jeu (LIVERIES_DEFAULT, noms de DCS) et les livrées custom déclarées dans la fenêtre Wing de HQ
// (`liveries` de wing_config_v1) qui portent ce type ; sans doublon à la casse près (le nom du jeu l'emporte), triée sans casse.
const KEY_WING = 'wing_config_v1';
const WL = { stale: true, list: [], defs: {} };      // la lecture de wing_config_v1 (elle peut peser plusieurs Mo : logos) : faite au premier appel, refaite seulement après un évènement storage de sa clé (stale)
function wingRead() {
  if (!WL.stale) return WL;
  WL.stale = false;
  let o = null;
  try { o = JSON.parse(lsGet(KEY_WING) || 'null'); } catch (e) { o = null; }
  WL.list = isObj(o) && Array.isArray(o.liveries) ? o.liveries.filter(x => isObj(x) && typeof x.name === 'string' && Array.isArray(x.aircraft)) : [];
  WL.defs = isObj(o) && isObj(o.defaultLiveries) ? o.defaultLiveries : {};       // { type: nom } : la livrée par défaut de chaque type, déclarée dans la fenêtre Wing de HQ
  return WL;
}
function wingLiveries() { return wingRead().list; }
function liveriesFor(type) {
  const seen = new Set(), out = [];
  const add = n => { const k = n.toLowerCase(); if (n !== '' && !seen.has(k)) { seen.add(k); out.push(n); } };
  (impHas(LIVERIES_DEFAULT, type) ? LIVERIES_DEFAULT[type] : []).forEach(add);
  wingLiveries().forEach(x => { if (x.aircraft.indexOf(type) >= 0) add(x.name.trim()); });
  return out.sort(livCmp);
}
function livCmp(a, b) { const x = a.toLowerCase(), y = b.toLowerCase(); return x < y ? -1 : (x > y ? 1 : (a < b ? -1 : (a > b ? 1 : 0))); }
// Le nom que le champ affiche : toujours un nom (c'est lui que le paquet emporte). Celui que l'utilisateur a choisi (u.livery) ; sinon, tant qu'il n'a rien
// choisi (u.livery reste ''), liveryAuto, qui suit la mission ouverte dans HQ et la configuration Wing.
function liveryValue(u) { return u.livery.trim(); }
const MS = { stale: true, flights: [], theatre: '' };      // la lecture de mission_snapshot_v1 (la mission ouverte dans HQ) : faite au premier appel, refaite seulement après un évènement storage de sa clé (stale) ; theatre : celui de la mission lue ('' sans mission)
function missionFlights() {
  if (!MS.stale) return MS.flights;
  MS.stale = false;
  let o = null;
  try { o = JSON.parse(lsGet(KEY_HQ_MISSION) || 'null'); } catch (e) { o = null; }
  const ok = isObj(o) && o.schema === 'dcs-mission-snapshot-v2' && Array.isArray(o.flights);
  MS.flights = ok ? o.flights.filter(isObj) : [];
  MS.theatre = ok && isObj(o.sourceMission) && typeof o.sourceMission.theatre === 'string' ? o.sourceMission.theatre : '';
  return MS.flights;
}
// La livrée de l'unité dans la mission ouverte dans HQ, comme HQ la retrouve à l'application du paquet : le groupe Client de même nom (rogné, casse exacte) et, si le vol
// a une coalition, de même coalition — un seul, sinon rien ; les unités du groupe d'abord par nom exact (celui que le paquet emporte), puis par rang parmi les restantes.
// Elle ne vaut que si l'unité de la mission a le même type et une livrée non vide.
function missionLivery(f, fi, u, ui) {
  const fname = f.name.trim();
  if (fname === '') return '';
  const groups = missionFlights().filter(g => typeof g.groupName === 'string' && g.groupName.trim() === fname && (f.coalition === '' || g.coalition === f.coalition));
  if (groups.length !== 1) return '';
  if (MS.theatre !== rTh()) return '';       // la mission d'HQ n'est d'un autre théâtre que celui de la fiche : ses livrées ne sont pas celles de cette fiche (la ligne de la mission d'HQ dit alors qu'elle n'est pas utilisée ici)
  const tus = Array.isArray(groups[0].units) ? groups[0].units.filter(isObj) : [], used = new Set(), map = new Array(f.units.length).fill(null);
  f.units.forEach((x, i) => {
    const j = tus.findIndex((tu, k) => !used.has(k) && tu.name === unitLabel(f, fi, x, i));
    if (j >= 0) { used.add(j); map[i] = tus[j]; }
  });
  f.units.forEach((x, i) => {
    if (map[i]) return;
    const j = tus.findIndex((tu, k) => !used.has(k));
    if (j >= 0) { used.add(j); map[i] = tus[j]; }
  });
  const mu = map[ui];
  return mu && mu.type === u.type && typeof mu.liveryId === 'string' && mu.liveryId.trim() !== '' ? mu.liveryId.trim() : '';
}
// La livrée par défaut d'une unité qui a un type, dans l'ordre : celle de la mission d'HQ ; la livrée par défaut du type déclarée dans Wing (si elle est dans la liste du type,
// à la casse près : le nom s'écrit alors comme la liste) ; la première de la liste du type. '' sans type, ou si la liste est vide.
function liveryAuto(f, fi, u, ui) {
  if (u.type === '') return '';
  const m = missionLivery(f, fi, u, ui);
  if (m !== '') return m;
  const names = liveriesFor(u.type), defs = wingRead().defs, w = impHas(defs, u.type) && typeof defs[u.type] === 'string' ? defs[u.type].trim().toLowerCase() : '';
  const hit = w === '' ? undefined : names.find(n => n.toLowerCase() === w);
  return hit !== undefined ? hit : (names.length ? names[0] : '');
}
function liveryShown(f, fi, u, ui) { const v = liveryValue(u); return v !== '' ? v : liveryAuto(f, fi, u, ui); }
// Les options du champ d'une unité : la liste du type, sans « Inchangée » ; la valeur courante est le nom affiché. Le jeu lit les livrées sans tenir compte de la casse : une valeur égale
// à un nom de la liste à la casse près prend la place de ce nom (sa valeur, son libellé, à sa place dans le tri) : un seul nom, et l'export garde l'écriture de l'unité.
// Une valeur qu'aucun nom n'égale à la casse près reste une option hors liste, telle quelle, en tête. Seule une liste vide sans valeur garde « Inchangée » (repli).
function liveryOptions(f, fi, u, ui) {
  let names = liveriesFor(u.type);
  const cur = liveryShown(f, fi, u, ui), opts = [];
  if (cur !== '') {
    const k = names.findIndex(n => n.toLowerCase() === cur.toLowerCase());
    if (k >= 0) { names = names.slice(); names[k] = cur; names.sort(livCmp); }
    else opts.push({ v: cur, l: cur });
  } else opts.push({ v: '', l: t('u.livery.keep') });
  return opts.concat(names.map(n => ({ v: n, l: n })));
}
// La mission d'HQ, wing_config_v1 ou un nom a changé : les listes de livrées se refont sur place (celles de root, sinon de la page), le nom affiché suit ; une liste ouverte sur un champ refait se ferme.
function refreshLiveryLists(root) {
  (root || document.getElementById('col-left')).querySelectorAll('select[data-k="livery"]').forEach(sel => {
    const fe = sel.closest('.fc-flight'), fi = fe ? Number(fe.getAttribute('data-f')) : -1, f = S.flights[fi], ui = Number(sel.getAttribute('data-u')), u = f && f.units[ui];
    if (!u || u.type === '') return;
    if (TBM.cur && TBM.cur.sel === sel) tbmClose(false);
    fillLiverySelect(sel, f, fi, u, ui);
  });
}
// Les options d'un champ Livrée, refaites sur place : le nom affiché y reste choisi.
function fillLiverySelect(sel, f, fi, u, ui) { sel.innerHTML = optionsHtml(liveryOptions(f, fi, u, ui), liveryShown(f, fi, u, ui)); }

// ----- Les points d'une route du groupe (le paquet les porte tels quels) -----
function routeKeys(points) { return isObj(points) ? Object.keys(points).filter(k => /^\d+$/.test(k)).sort((a, b) => a - b) : []; }
function routePoints(points) {
  return routeKeys(points).map(k => {
    const p = isObj(points[k]) ? points[k] : {};
    return { name: (typeof p.name === 'string' && p.name !== '') ? p.name.replace(/\s+/g, ' ') : 'WP' + k, alt: p.alt };
  });
}
// ----- La route : choisie parmi celles du Route Planner, dessinée en croquis, suivie quand elle change là-bas -----
// Un groupe garde sa route (route: { points }, les points d'un paquet, inchangés) et, si elle vient du Route Planner, routeLink: { rid, name } (le nom au dernier passage).
// routeLink vit dans fc_state_v1 et le fichier de travail, jamais dans le paquet. Un groupe n'a qu'une route ; une même route du Route Planner peut servir à plusieurs groupes.
const KEY_RP_SET = 'route_set_v1', KEY_RP_STATE = 'route_state_v1', RP_SET_FORMAT = 'dcs-route-set-v1', RP_GS_DEFAULT = 220;
const ridOk = v => typeof v === 'string' && /^[a-z0-9]{6,32}$/.test(v);
function lsJson(k) { try { return JSON.parse(lsGet(k) || 'null'); } catch (e) { return null; } }
function hasRoute(f) { return !!(f && f.route && isObj(f.route.points) && routeKeys(f.route.points).some(k => { const p = f.route.points[k]; return isObj(p) && isNum(p.x) && isNum(p.y); })); }       // une route : au moins un point aux coordonnées lisibles (le test du Route Planner)
function ptsLabel(n) { return tf(n < 2 ? 'route.pts.one' : 'route.pts.many', n); }
// Les unités partagées : mp_units_v1 = { mass, distance, altitude } (kg|lb, km|nm, m|ft), que le Route Planner, le Datacard Generator et ce module lisent. Ce module en règle la masse et la distance (menu « Affichage ») et garde l'altitude que la clé porte ;
// il l'écrit seulement si un champ diffère, sans horodatage, et ne la réécrit jamais quand le changement vient d'un autre module (évènement « storage »). Un champ absent ou invalide vaut kg, km, m.
// Les données ne changent pas d'unité : fc_state_v1, flight_set_v1 et le paquet restent en kg ; l'unité ne règle que l'affichage.
const KEY_UNITS = 'mp_units_v1';
let UMASS = 'kg', UDIST = 'km';
function ukRead() {
  let o = null;
  try { o = JSON.parse(lsGet(KEY_UNITS) || 'null'); } catch (e) { o = null; }
  const ok = isObj(o);
  return { mass: ok && (o.mass === 'kg' || o.mass === 'lb') ? o.mass : 'kg', distance: ok && (o.distance === 'km' || o.distance === 'nm') ? o.distance : 'km', altitude: ok && (o.altitude === 'm' || o.altitude === 'ft') ? o.altitude : 'm' };
}
function udLabel() { return UDIST === 'km' ? 'km' : 'NM'; }
function fmtDist(nm) { return fmtNm(UDIST === 'km' ? nm * NAV_NM_KM : nm); }
// Les unités affichées changent (un choix ici, ou la clé écrite ailleurs) : le point ambre, le panneau ouvert, puis ce qui les montre se redessine ; rien ne s'écrit dans fc_state_v1 ni dans la fiche
function ukApply(mass, dist) {
  const dm = mass !== UMASS, dd = dist !== UDIST;
  UMASS = mass; UDIST = dist;
  dspSync();
  if (dm) renderRight(); else if (dd) renderRouteBlock();
  if (dd) { paintRouteLines(); fpSync(); }
}
// Un choix du menu « Affichage » : la clé s'écrit, avec l'altitude qu'elle porte, seulement si un champ diffère ; choisir la valeur en cours n'écrit rien
function ukChoose(g, v) {
  const cur = { mass: UMASS, distance: UDIST };
  if (!has(cur, g) || cur[g] === v) return;
  const n = { mass: UMASS, distance: UDIST, altitude: ukRead().altitude };
  n[g] = v;
  let raw = null;
  try { raw = JSON.parse(lsGet(KEY_UNITS) || 'null'); } catch (e) { raw = null; }
  if (!(isObj(raw) && raw.mass === n.mass && raw.distance === n.distance && raw.altitude === n.altitude)) lsSet(KEY_UNITS, JSON.stringify({ mass: n.mass, distance: n.distance, altitude: n.altitude }));
  ukApply(n.mass, n.distance);
}
// Un autre module a écrit la clé : les unités affichées la suivent, rien ne s'écrit
function ukFollow() { const k = ukRead(); ukApply(k.mass, k.distance); }
// L'unité de masse affichée, kg ou lb (les données restent en kg ; le kg converti : payloadMassIn)
function massU() { return t(UMASS === 'lb' ? 'u.lb' : 'u.kg'); }
// L'entier arrondi : la masse d'une station.
function massInt(kg) { return cmpNum(payloadMassIn(kg, UMASS)); }
// Une masse à l'écran : en kg, au dixième près (207,5 ; 12 399,5), en lb entière ; l'espace des milliers et la virgule suivent la langue.
function massTxt(kg) {
  const v = payloadMassIn(kg, UMASS), r = UMASS === 'lb' ? Math.round(v) : Math.round(v * 10) / 10, neg = r < 0, a = Math.abs(r);
  const ip = Math.floor(a), fp = Math.round((a - ip) * 10);
  return (neg ? '-' : '') + cmpNum(ip) + (fp > 0 ? (CURRENT_LANG === 'fr' ? ',' : '.') + fp : '');
}
// Une masse saisie, avec ses décimales (trois au plus, sans zéro de fin) : l'espace des milliers et la virgule suivent la langue.
function massDec(v) {
  const x = Number(v).toFixed(3).replace(/\.?0+$/, ''), i = x.indexOf('.');
  return cmpNum(i < 0 ? x : x.slice(0, i)) + (i < 0 ? '' : (CURRENT_LANG === 'fr' ? ',' : '.') + x.slice(i + 1));
}
// Un texte à « {u} » : l'unité de masse choisie
function tu(key) { return t(key).replace(/\{u\}/g, massU()); }
function tfu(key, ...args) { return tf(key, ...args).replace(/\{u\}/g, massU()); }
function fmtNm(v) { const s = (Math.round(v * 10) / 10).toFixed(1); return CURRENT_LANG === 'fr' ? s.replace('.', ',') : s; }
function routeTitle(f) { return f.routeLink ? (f.routeLink.name.trim() !== '' ? f.routeLink.name : t('route.unnamed')) : t('route.imported'); }

// Ce que le Route Planner a rangé : ses routes (rid vide quand elle n'en a pas encore : le Route Planner en donne un à la prochaine ouverture) et ses réglages (théâtre, vitesse sol, affichage des caps)
// L'affichage des caps du Route Planner (mode, déclinaison saisie, année, Forcer), normalisé : une seule écriture pour rpRead et pour la ligne de la mission d'HQ
function rpNavOf(st) {
  const nd = isObj(st) && isObj(st.navDisplay) ? st.navDisplay : {};
  return { mode: (nd.mode === 'calc' || nd.mode === 'manual') ? nd.mode : (parseDecl(str(nd.decl)) !== null ? 'manual' : 'calc'), decl: str(nd.decl), year: (typeof nd.year === 'string' && /^\d{1,4}$/.test(nd.year)) ? nd.year : '', force: nd.force === true };
}
function rpNav() { return rpNavOf(lsJson(KEY_RP_STATE)); }       // seulement route_state_v1 : sans lire route_set_v1 ni refaire les routes
function rpRead() {
  const st = lsJson(KEY_RP_STATE), set = lsJson(KEY_RP_SET);
  const state = {
    theatre: isObj(st) && typeof st.theatre === 'string' ? st.theatre : '',       // aucun théâtre par défaut : '' = le Route Planner n'a pas encore été ouvert ici
    gs: isObj(st) && isNum(st.groundSpeed) && st.groundSpeed > 0 ? st.groundSpeed : RP_GS_DEFAULT,       // la vitesse des points écrits (220 quand le champ du Route Planner est vide)
    gsRaw: gsRawSpeed(st),       // la vitesse par défaut telle qu'elle est (0 : vide), pour les heures
    margin: rtmMargin(isObj(st) ? st.speedMargin : null),
    nav: rpNavOf(st)
  };
  const routes = [];
  if (isObj(set) && (set.format === undefined || set.format === RP_SET_FORMAT) && Array.isArray(set.routes)) {
    set.routes.forEach(r => {
      if (!isObj(r) || !Array.isArray(r.points)) return;
      const pts = r.points.filter(p => isObj(p) && packValidCoord(p.lat, p.lon));
      routes.push({ rid: ridOk(r.rid) ? r.rid : '', theatre: routeTheatre(r, thOk(state.theatre) ? state.theatre : S.theatre), name: str(r.name), points: pts, flight: (isObj(r.flight) && typeof r.flight.groupName === 'string') ? r.flight : null, missionDate: magRouteDate(r.missionDate) });       // une route d'avant le lot (sans theatre) : le théâtre de route_state_v1 s'il est valide, sinon le commun (mp_theatre_v1, Caucasus par défaut), comme le Route Planner l'écrira ; jamais écrite ici
    });
  }
  return { state: state, routes: routes };
}
// Les points d'un paquet pour une route du Route Planner : ceux que son paquet écrirait (même bloc packPoint)
function rpPack(rt, theatre, gs) {
  const o = {};
  rt.points.forEach((p, k) => { o[String(k + 1)] = packPoint(p, k, theatre, gs); });
  return o;
}
function rpUsable(rp) { return routesOfTheatre(rp.routes, S.theatre).filter(r => r.points.length >= 2); }       // seulement les routes du théâtre commun
// Une route du Route Planner est « liée à ce groupe » : même nom (rogné, sans casse) et, si le groupe a un camp, le même
function rtMatches(rt, f) {
  const fl = rt.flight, name = f.name.trim().toLowerCase();
  return !!fl && name !== '' && fl.groupName.trim().toLowerCase() === name && (f.coalition === '' || fl.coalition === f.coalition);
}

// Les points du groupe en latitude / longitude (ils se lisent de la route du groupe, jamais de route_set_v1) ; null sans théâtre lisible
// Le théâtre dans lequel les points d'un groupe sont écrits : celui de la fiche (F) tant que le bandeau est là, sinon le théâtre commun
function rTh() { const tc = tcConflict(); return tc ? tc.F : S.theatre; }
function routeGeo(f) {
  if (!f || !f.route || !has(TM_PARAMS, rTh())) return null;
  const pts = [], rp = fpRouteOut(f);
  if (!rp) return null;
  routeKeys(rp).forEach(k => {
    const p = rp[k];
    if (!isObj(p) || !isNum(p.x) || !isNum(p.y)) return;
    const ll = dcsToLl(rTh(), p.x, p.y);
    pts.push({ name: (typeof p.name === 'string' && p.name.trim() !== '') ? p.name.replace(/\s+/g, ' ').trim() : 'WP' + k, lat: ll.lat, lon: ll.lon });
  });
  return pts.length ? pts : null;
}
function routeNm(pts) { let km = 0; for (let i = 0; i + 1 < pts.length; i++) km += legCalc(pts[i], pts[i + 1]).km; return km / NAV_NM_KM; }
// La déclinaison : la valeur saisie au Route Planner (mode « manual », lisible), sinon le calcul de WMM et d'IGRF à la date de la mission ou à l'année du Route Planner
function declSource(nav, routeDate) {
  if (nav.mode === 'manual') { const v = parseDecl(nav.decl); if (v !== null) return { manual: true, v: v }; }
  return { manual: false, ys: magYearSource(rTh(), nav.year, nav.force, routeDate) };
}
// La date reçue avec la route d'un groupe (paquet ou mission de HQ) : '' sans date lisible
function routeDateOf(f) { return f && f.route ? magRouteDate(f.route.missionDate) : ''; }
// La ligne de la mission d'HQ (mission_line_block.py) : le théâtre de l'appel de la déclinaison (rTh), la src de cet appel (declSource, que la mission d'HQ ne fait jamais dépendre de la date d'une route) ; la déclinaison n'est calculée (et la ligne ne la dit) que si un groupe a une route et que sa valeur n'est pas saisie (manual) : sans route, le croquis ne prend rien de la déclinaison
function fcMissionLine() { const ds = declSource(rpNav(), ''); return { theatre: rTh(), src: ds.manual ? '' : ds.ys.src, calc: !ds.manual && S.flights.some(hasRoute) }; }
function declAt(ds, lat, lon) { if (ds.manual) return ds.v; const d = magVar(lat, lon, ds.ys.y); return d === null ? 0 : d; }
// Les branches : distance par legCalc (grand cercle), cap vrai = cap grille (depuis le nord de la grille du théâtre), cap magnétique = cap grille − déclinaison au départ de la branche (toujours magnétique ici)
function routeLegs(pts, ds) {
  const legs = [];
  let total = 0;
  for (let i = 0; i + 1 < pts.length; i++) {
    const L = legCalc(pts[i], pts[i + 1]), d = declAt(ds, pts[i].lat, pts[i].lon), nm = L.km / NAV_NM_KM;
    total += nm;
    legs.push({ from: pts[i].name, to: pts[i + 1].name, hdg: fmtHdg(((gridBrg(rTh(), pts[i], pts[i + 1]) - d) % 360 + 360) % 360), nm: nm });
  }
  return { legs: legs, total: total };
}
function declText(v) { return fmtNm(Math.abs(v)) + '° ' + (v < 0 ? 'W' : 'E'); }
function declNote(ds, pts) {
  let v;
  if (ds.manual) v = declText(ds.v);
  else {
    const all = pts.map(p => declAt(ds, p.lat, p.lon)), lo = Math.min.apply(null, all), hi = Math.max.apply(null, all);
    if (hi - lo < 0.2) v = declText(all[0]);
    else if ((lo < 0) === (hi < 0)) v = fmtNm(Math.min(Math.abs(lo), Math.abs(hi))) + '°' + t('route.decl.to') + declText(Math.abs(lo) > Math.abs(hi) ? lo : hi);
    else v = declText(lo) + t('route.decl.to') + declText(hi);
  }
  const src = ds.manual ? t('route.src.manual') : ds.ys.year + ', ' + t(ds.ys.src === 'mission' ? 'route.src.mission' : (ds.ys.src === 'route' ? 'route.src.route' : (ds.ys.src === 'default' ? 'route.src.default' : 'route.src.rp')));
  return tf('route.note', v, src);
}

// ----- Le croquis : une feuille de papier, un trait à main levée (graine fixe : le même croquis à chaque rendu) -----
const RT = { w: 0, ro: null, timer: 0 };
const RT_SEED = 20261106, RT_LBL_W = 7.2, RT_LBL_H = 14, RT_HD_W = 6.6, RT_HD_H = 13, RT_NM_PER_DEG = 60.04;
function rtRng(seed) {
  let a = seed >>> 0;
  return () => { a = (a + 0x6D2B79F5) >>> 0; let x = a; x = Math.imul(x ^ (x >>> 15), x | 1); x ^= x + Math.imul(x ^ (x >>> 7), x | 61); return ((x ^ (x >>> 14)) >>> 0) / 4294967296; };
}
const rn = v => String(Math.round(v * 10) / 10);
function rtCircle(x, y, r, rnd) {
  const n = 8, pts = [], ctl = [];
  for (let i = 0; i < n; i++) {
    const a = i * 2 * Math.PI / n, b = (i + 0.5) * 2 * Math.PI / n, ra = r * (1 + (rnd() * 2 - 1) * 0.08), rb = r / Math.cos(Math.PI / n) * (1 + (rnd() * 2 - 1) * 0.08);
    pts.push([x + ra * Math.cos(a), y + ra * Math.sin(a)]);
    ctl.push([x + rb * Math.cos(b), y + rb * Math.sin(b)]);
  }
  let d = 'M' + rn(pts[0][0]) + ' ' + rn(pts[0][1]);
  for (let i = 0; i < n; i++) { const q = pts[(i + 1) % n]; d += 'Q' + rn(ctl[i][0]) + ' ' + rn(ctl[i][1]) + ' ' + rn(q[0]) + ' ' + rn(q[1]); }
  return d + 'Z';
}
// Une branche à main levée : 4 courbes quadratiques, écarts perpendiculaires de ± amp px
function rtHand(a, b, rnd, amp) {
  const dx = b.x - a.x, dy = b.y - a.y, len = Math.hypot(dx, dy) || 1, nx = -dy / len, ny = dx / len;
  const off = () => (rnd() * 2 - 1) * amp, knot = [];
  for (let i = 1; i <= 4; i++) { const e = i === 4 ? 0 : off(); knot.push([a.x + dx * i / 4 + nx * e, a.y + dy * i / 4 + ny * e]); }
  let d = 'M' + rn(a.x) + ' ' + rn(a.y);
  for (let i = 1; i <= 4; i++) { const e = off(), tt = (i - 0.5) / 4; d += 'Q' + rn(a.x + dx * tt + nx * e) + ' ' + rn(a.y + dy * tt + ny * e) + ' ' + rn(knot[i - 1][0]) + ' ' + rn(knot[i - 1][1]); }
  return d;
}
const rtHit = (a, b) => a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;
function rtBoxAround(x, y, r) { return { x0: x - r, y0: y - r, x1: x + r, y1: y + r }; }
function rtFree(box, res, W, H) {
  if (box.x0 < 3 || box.y0 < 3 || box.x1 > W - 3 || box.y1 > H - 3) return false;
  const g = { x0: box.x0 - 1, y0: box.y0 - 1, x1: box.x1 + 1, y1: box.y1 + 1 };
  return !res.some(r => rtHit(g, r));
}
// Le croquis d'une route (pts : { name, lat, lon }) en <svg> ; mini : sans texte (vignette, carte du groupe) ; sinon la feuille entière.
// o : W (largeur, 1 unité = 1 px), title, phone, texts (« 044° · 10,9 » par branche) ; en mini aussi H, mx, my.
function rtSketch(pts, o) {
  const mini = !!o.mini, W = o.W, rnd = rtRng(RT_SEED), phone = !!o.phone;
  const mx = mini ? o.mx : (phone ? 60 : 100), my = mini ? o.my : 56, EPS = 1e-7;
  const lm = pts.reduce((a, p) => a + p.lat, 0) / pts.length, ck = Math.cos(lm * Math.PI / 180);
  const xs = pts.map(p => p.lon * ck), ys = pts.map(p => -p.lat);
  const x0 = Math.min.apply(null, xs), x1 = Math.max.apply(null, xs), y0 = Math.min.apply(null, ys), y1 = Math.max.apply(null, ys), dx = x1 - x0, dy = y1 - y0;
  let H, s;
  if (mini) { H = o.H; s = Math.min(dx > EPS ? (W - 2 * mx) / dx : Infinity, dy > EPS ? (H - 2 * my) / dy : Infinity); }
  else {
    const sw = dx > EPS ? (W - 2 * mx) / dx : Infinity, hMin = phone ? 230 : 300, hMax = phone ? 420 : 440;
    H = (dy > EPS && isFinite(sw)) ? Math.max(hMin, Math.min(hMax, dy * sw + 2 * my)) : hMin;
    s = Math.min(sw, dy > EPS ? (H - 2 * my) / dy : Infinity);
  }
  if (!isFinite(s)) s = 0;
  const ox = (W - dx * s) / 2 - x0 * s, oy = (H - dy * s) / 2 - y0 * s;
  const P = pts.map((p, i) => ({ x: xs[i] * s + ox, y: ys[i] * s + oy }));
  const amp = mini ? 0.7 : 1.5, rPt = mini ? 2.6 : 5.5, rStart = mini ? 3.4 : 7;
  // les branches, puis une flèche de sens aux 72 % de chacune
  let legs = '', arrows = '';
  for (let i = 0; i + 1 < P.length; i++) {
    const a = P[i], b = P[i + 1], d = rtHand(a, b, rnd, amp);
    legs += '<path class="rt-leg2" transform="translate(1.2 1)" d="' + d + '"/><path class="rt-leg" d="' + d + '"/>';
    const len = Math.hypot(b.x - a.x, b.y - a.y);
    if (len > (mini ? 6 : 24)) {
      const th = Math.atan2(b.y - a.y, b.x - a.x), tx = a.x + (b.x - a.x) * 0.72, ty = a.y + (b.y - a.y) * 0.72, al = mini ? 3 : 8, k = 25 * Math.PI / 180;
      arrows += '<path class="rt-arr" d="M' + rn(tx - al * Math.cos(th - k)) + ' ' + rn(ty - al * Math.sin(th - k)) + 'L' + rn(tx) + ' ' + rn(ty) + 'L' + rn(tx - al * Math.cos(th + k)) + ' ' + rn(ty - al * Math.sin(th + k)) + '"/>';
    }
  }
  // les points : un point qui retombe à moins de 4 px d'un point déjà dessiné ne se redessine pas, son nom s'ajoute à l'étiquette
  const drawn = [];
  P.forEach((p, i) => {
    const hit = drawn.filter(q => Math.hypot(q.x - p.x, q.y - p.y) < 4)[0];
    if (hit) { if (hit.names.indexOf(pts[i].name) < 0) hit.names.push(pts[i].name); }
    else drawn.push({ x: p.x, y: p.y, start: i === 0, names: [pts[i].name] });
  });
  let dots = '';
  drawn.forEach(q => {
    dots += '<path class="rt-pt" d="' + rtCircle(q.x, q.y, q.start ? rStart : rPt, rnd) + '"/>';
    if (q.start) dots += '<circle class="rt-start" cx="' + rn(q.x) + '" cy="' + rn(q.y) + '" r="' + (mini ? 1.3 : 2.6) + '"/>';
  });
  let extra = '', labels = '', numbers = '', heads = '';
  if (!mini) {
    const res = [];
    // le titre de la feuille, le nord et l'échelle
    const title = o.title || '';
    extra += '<text class="rt-gn" x="16" y="30">' + esc(title) + '</text>';
    res.push({ x0: 8, y0: 12, x1: 22 + title.length * 13, y1: 38 });
    extra += '<g class="rt-north"><line x1="' + (W - 32) + '" y1="64" x2="' + (W - 32) + '" y2="28"/><path d="M' + (W - 38) + ' 36L' + (W - 32) + ' 28L' + (W - 26) + ' 36"/></g><text class="rt-nn" x="' + (W - 32) + '" y="86">N</text>';
    res.push({ x0: W - 48, y0: 18, x1: W - 14, y1: 94 });
    const pxNm = UDIST === 'km' ? s / RT_NM_PER_DEG / NAV_NM_KM : s / RT_NM_PER_DEG, sizes = [1, 2, 5, 10, 20, 50, 100, 200, 500];
    let nm = 0;
    if (pxNm > 0) for (let i = 0; i < sizes.length; i++) if (sizes[i] * pxNm > 50) { nm = sizes[i]; break; }
    if (nm) {
      const L = nm * pxNm, yb = H - 20;
      extra += '<g class="rt-scale"><path d="M16 ' + (yb - 6) + 'V' + yb + 'H' + rn(16 + L) + 'V' + (yb - 6) + '"/><text x="' + rn(16 + L + 8) + '" y="' + (yb + 4) + '">' + nm + ' ' + udLabel() + '</text></g>';
      res.push({ x0: 10, y0: yb - 14, x1: 16 + L + 16 + String(nm).length * 7.2 + 24, y1: yb + 10 });
    }
    drawn.forEach(q => res.push(rtBoxAround(q.x, q.y, (q.start ? rStart : rPt) + 1.5)));
    // les numéros de branche (tablette) : au milieu de chaque branche, avant les étiquettes pour qu'elles les évitent
    const mids = [];
    for (let i = 0; i + 1 < P.length; i++) mids.push({ x: (P[i].x + P[i + 1].x) / 2, y: (P[i].y + P[i + 1].y) / 2 });
    if (!phone) mids.forEach((m, i) => {
      numbers += '<g class="rt-num"><circle cx="' + rn(m.x) + '" cy="' + rn(m.y) + '" r="8"/><text x="' + rn(m.x) + '" y="' + rn(m.y + 3.5) + '">' + (i + 1) + '</text></g>';
      res.push(rtBoxAround(m.x, m.y, 9));
    });
    // les noms : à l'opposé du centre de la route, à 14, 24 puis 36 px, dix directions ; un nom sans place libre se pose quand même
    const cx = drawn.reduce((a, q) => a + q.x, 0) / drawn.length, cy = drawn.reduce((a, q) => a + q.y, 0) / drawn.length;
    const offs = [0, 36, -36, 72, -72, 108, -108, 144, -144, 180].map(d => d * Math.PI / 180);
    const place = (q, ang, dist, w) => {
      const c = Math.cos(ang), sn = Math.sin(ang), ax = q.x + c * dist, ay = q.y + sn * dist;
      const bx = c > 0.35 ? ax : (c < -0.35 ? ax - w : ax - w / 2), by = sn > 0.35 ? ay : (sn < -0.35 ? ay - RT_LBL_H : ay - RT_LBL_H / 2);
      return { box: { x0: bx, y0: by, x1: bx + w, y1: by + RT_LBL_H }, anchor: c > 0.35 ? 'start' : (c < -0.35 ? 'end' : 'middle'), ax: ax, ay: ay };
    };
    const labelBoxes = [];
    drawn.forEach(q => {
      const text = q.names.join(' / ').toUpperCase(), w = text.length * RT_LBL_W + 2;
      const base = Math.hypot(q.x - cx, q.y - cy) < 1 ? -Math.PI / 2 : Math.atan2(q.y - cy, q.x - cx);
      let best = null, bd = 0;
      for (let di = 0; di < 3 && !best; di++) for (let oi = 0; oi < offs.length && !best; oi++) {
        const c = place(q, base + offs[oi], [14, 24, 36][di], w);
        if (rtFree(c.box, res, W, H)) { best = c; bd = [14, 24, 36][di]; }
      }
      if (!best) {
        best = place(q, base, 14, w); bd = 14;
        const b = best.box, shx = Math.max(3 - b.x0, Math.min(0, W - 3 - b.x1)), shy = Math.max(3 - b.y0, Math.min(0, H - 3 - b.y1));
        best.box = { x0: b.x0 + shx, y0: b.y0 + shy, x1: b.x1 + shx, y1: b.y1 + shy };
      }
      const b = best.box, tx = best.anchor === 'start' ? b.x0 : (best.anchor === 'end' ? b.x1 : (b.x0 + b.x1) / 2);
      if (bd >= 24) { const ang = Math.atan2(best.ay - q.y, best.ax - q.x), r = q.start ? rStart : rPt; labels += '<line class="rt-con" x1="' + rn(q.x + Math.cos(ang) * r) + '" y1="' + rn(q.y + Math.sin(ang) * r) + '" x2="' + rn(best.ax) + '" y2="' + rn(best.ay) + '"/>'; }
      labels += '<text class="rt-lbl" text-anchor="' + best.anchor + '" x="' + rn(tx) + '" y="' + rn(b.y0 + 11) + '">' + esc(text) + '</text>';
      res.push(b);
      labelBoxes.push(b);
    });
    // cap et distance au long de la branche (tablette), s'il y a une place libre à 12 ou 20 px ; sinon rien : la table le dit
    if (!phone && o.texts) {
      const samples = [];
      for (let i = 0; i + 1 < P.length; i++) {
        const a = P[i], b = P[i + 1], n = Math.max(1, Math.ceil(Math.hypot(b.x - a.x, b.y - a.y) / 5));
        for (let k = 0; k <= n; k++) samples.push({ x: a.x + (b.x - a.x) * k / n, y: a.y + (b.y - a.y) * k / n });
      }
      mids.forEach((m, i) => {
        const a = P[i], b = P[i + 1], len = Math.hypot(b.x - a.x, b.y - a.y) || 1, text = o.texts[i] || '';
        if (!text) return;
        const w = text.length * RT_HD_W + 4, nx = -(b.y - a.y) / len, ny = (b.x - a.x) / len, out = ((m.x - cx) * nx + (m.y - cy) * ny) >= 0 ? 1 : -1;
        const tries = [[12, out], [12, -out], [20, out], [20, -out]];
        for (let k = 0; k < tries.length; k++) {
          const d = tries[k][0], sd = tries[k][1], px = m.x + nx * sd * d, py = m.y + ny * sd * d;
          const cxx = px + nx * sd * w / 2 * Math.abs(nx), cyy = py + ny * sd * RT_HD_H / 2 * Math.abs(ny) + (Math.abs(ny) < 0.35 ? 0 : 0);
          const box = { x0: cxx - w / 2, y0: cyy - RT_HD_H / 2, x1: cxx + w / 2, y1: cyy + RT_HD_H / 2 };
          if (!rtFree(box, res, W, H)) continue;
          if (samples.some(sp => sp.x > box.x0 - 1 && sp.x < box.x1 + 1 && sp.y > box.y0 - 1 && sp.y < box.y1 + 1)) continue;
          heads += '<text class="rt-hd" x="' + rn(cxx) + '" y="' + rn(cyy + 4) + '">' + esc(text) + '</text>';
          res.push(box);
          break;
        }
      });
    }
  }
  return '<svg class="rt-svg' + (mini ? ' rt-m' : '') + '" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ' + rn(W) + ' ' + rn(H) + '" width="' + rn(W) + '" height="' + rn(H) + '"' + (o.label ? ' role="img" aria-label="' + esc(o.label) + '"' : ' aria-hidden="true"') + '>'
    + extra + legs + arrows + dots + numbers + labels + heads + '</svg>';
}

// ----- Le bloc ROUTE de la colonne droite : le choix, ou la route (en-tête, croquis, table, note) -----
// Le groupe sans route est toujours au choix ; « Changer de route » ouvre le choix pour un groupe (UI.rtChoose = son fcId).
// L'état d'une route liée (copie gardée, théâtre) se calcule au rendu : rien de plus à garder.
function routeStatus(f, rp) {
  if (!f.routeLink) return null;
  if (rp.state.theatre === '') return { k: 'norp' };
  const rt = rp.routes.filter(r => r.rid === f.routeLink.rid)[0];
  if (!rt) return { k: 'gone' };
  if (rt.theatre !== rTh()) return { k: 'theatre', th: rt.theatre };       // la route est d'un autre théâtre (le Route Planner la garde masquée) : aucune reprise
  return rt.points.length < 2 ? { k: 'few' } : null;
}
function rpGeo(rt) { return rt.points.map((p, i) => ({ name: (p.name || '').replace(/\s+/g, ' ').trim() || 'WP' + (i + 1), lat: p.lat, lon: p.lon })); }
// Le carré de la lettre d'une route du Route Planner (k : son rang parmi les routes de son théâtre, dans l'ordre du jeu) ; toujours à la couleur de la palette : le FC n'a pas de route active
function rtChipHtml(k) {
  if (!(k >= 0)) return '';
  const m = routeMark(k);
  return `<span class="rt-chip" style="background:${m.color}" aria-hidden="true">${m.letter}</span>`;
}
function routeCardHtml(rt, f, off, th) {
  const geo = rpGeo(rt), on = f.routeLink && f.routeLink.rid === rt.rid && ridOk(rt.rid), linked = rtMatches(rt, f);
  off = off || !ridOk(rt.rid);
  const tcb = tcConflict(), tcTip = tcb ? ' title="' + esc(tf('tc.banner', theatreName(tcb.F), theatreName(tcb.C))) + '"' : '';
  const tag = rt.flight ? tf('route.tag.linked', rt.flight.groupName.trim()) : t('route.tag.free');
  const name = rt.name.trim() !== '' ? rt.name.trim() : t('route.unnamed');
  return `<button type="button" class="rt-card${on ? ' on' : ''}" data-act="route-pick" data-rid="${esc(rt.rid)}"${off ? ' disabled' : ''}${tcTip}>
    <span class="rt-mini">${rtSketch(geo, { mini: true, W: 160, H: 100, mx: 10, my: 10 })}</span>
    <span class="rt-cn">${rtChipHtml(th ? th.indexOf(rt) : -1)}${esc(name)}</span>
    <span class="rt-cm">${esc(ptsLabel(geo.length) + ' · ' + fmtDist(routeNm(geo)) + ' ' + udLabel())}</span>
    <span class="snap-flight-tag rt-tag${linked ? ' full' : ''}">${esc(tag)}</span></button>`;
}
function routeChooseHtml(f, rp) {
  const usable = rpUsable(rp), th = rp.state.theatre;
  let msg = '';
  if (th === '') return `<p class="rt-note">${esc(t('route.norp'))}</p>` + (hasRoute(f) ? `<div class="miz-btn-row" style="margin-top:0"><button type="button" class="miz-btn fc-small" data-act="route-keep">${esc(t('route.keep'))}</button></div>` : '');
  if (!has(TM_PARAMS, S.theatre)) msg = tf('route.th.nosupport', theatreName(S.theatre));
  const tcb = tcConflict();
  if (tcb && !msg) msg = tf('tc.banner', theatreName(tcb.F), theatreName(tcb.C));
  const off = msg !== '';
  let h = usable.length ? `<p class="rt-note">${esc(t(hasRoute(f) ? 'route.choose.other' : 'route.choose.none'))}</p>` : `<p class="rt-note">${esc(t('route.empty'))}</p>`;
  if (msg) h += `<p class="rt-note">${esc(msg)}</p>`;
  if (usable.some(r => !ridOk(r.rid))) h += `<p class="rt-note">${esc(t('route.noid'))}</p>`;
  const linked = usable.filter(r => rtMatches(r, f)), other = usable.filter(r => !rtMatches(r, f)), thr = routesOfTheatre(rp.routes, S.theatre);
  [['route.list.linked', linked], ['route.list.other', other]].forEach(g => {
    if (g[1].length) h += `<div class="rt-h">${esc(t(g[0]))}</div><div class="rt-grid">${g[1].map(r => routeCardHtml(r, f, off, thr)).join('')}</div>`;
  });
  if (hasRoute(f)) h += `<div class="miz-btn-row" style="margin-top:0"><button type="button" class="miz-btn fc-small" data-act="route-keep">${esc(t('route.keep'))}</button></div>`;
  return h;
}
function routeViewHtml(f, fi, rp) {
  const geo = routeGeo(f), pts = routeKeys(f.route.points).length, st = routeStatus(f, rp);
  let sub = t(f.routeLink ? 'route.from.rp' : 'route.from.pkg') + ' · ' + ptsLabel(pts);
  let table = '';
  if (geo) {
    const ds = declSource(rp.state.nav, routeDateOf(f)), L = routeLegs(geo, ds);
    sub += ' · ' + fmtDist(L.total) + ' ' + udLabel();
    const rows = L.legs.map((l, i) => `<tr><td class="rt-n">${i + 1}</td><td>${esc(l.from)} → ${esc(l.to)}</td><td class="rt-r">${esc(l.hdg)}°</td><td class="rt-r">${esc(fmtDist(l.nm))} ${udLabel()}</td></tr>`).join('');
    table = `<table class="rt-tab"><thead><tr><th class="rt-n"></th><th>${esc(t('route.col.leg'))}</th><th class="rt-r">${esc(t('route.col.hdg'))}</th><th class="rt-r">${esc(t('route.col.dist'))}</th></tr></thead><tbody>${rows}<tr class="rt-tot"><td></td><td>${esc(t('route.total'))}</td><td></td><td class="rt-r">${esc(fmtDist(L.total))} ${udLabel()}</td></tr></tbody></table><p class="rt-note">${esc(declNote(ds, geo))}</p>`;
  }
  let note = '';
  if (st) note = `<p class="rt-note rt-warn">${esc(st.k === 'theatre' ? tf('route.theatre.other', theatreName(st.th), theatreName(rTh())) : t(st.k === 'norp' ? 'route.norp' : (st.k === 'gone' ? 'route.gone' : 'route.few')))}</p>`;
  return `<div class="rt-head"><div class="rt-hl"><span class="rt-name">${f.routeLink ? rtChipHtml(routesOfTheatre(rp.routes, S.theatre).findIndex(r => r.rid === f.routeLink.rid && ridOk(r.rid))) : ''}${esc(routeTitle(f))}</span><span class="rt-sub">${esc(sub)}</span></div>
      <div class="rt-hb"><button type="button" class="miz-btn fc-small" data-act="route-change">${esc(t('route.change'))}</button><button type="button" class="miz-btn fc-small" data-act="route-remove">${esc(t('route.remove'))}</button></div></div>
    ${note}${geo ? '<div class="rt-paper" id="rt-paper"></div>' + table : `<p class="rt-note">${esc(t('route.nosketch'))}</p>`}`;
}
function routeBlockHtml(su) {
  const f = su.f, rp = rpRead(), choosing = !hasRoute(f) || UI.rtChoose === f.fcId;
  return boxHtml('route', t('sec.route'), ` <span class="fc-count">· ${esc(flightLabel(f, su.fi))}</span>`, choosing ? routeChooseHtml(f, rp) : routeViewHtml(f, su.fi, rp));
}
// ----- Replier les boîtes : « Groupes » et la boîte Kneeboard à gauche, la route, l'emport et les presets à droite -----
// L'état se garde dans fc_folds_v1 : { groups, kb, route, cmp, pr } (true = ouverte ; profil neuf : toutes ouvertes), hors de l'état du travail : replier n'est pas un changement du travail.
// Le repli commun (ui_block) : triangle, en-tête de 44 px, et replié une ligne de résumé ; un redessin de la colonne garde le repli.
const FC_FOLDS = 'fc_folds_v1';
const BOX_ID = { groups: 'blk-groups', kb: 'blk-kb', route: 'blk-route', cmp: 'blk-cmp', pr: 'blk-pr' };       // groups et kb : la colonne de gauche (« Groupes » et la boîte Kneeboard), repliables comme les trois de droite
function boxOpen(id) { return uiFoldOpen(FC_FOLDS, id, true); }
// Le résumé de « Groupes » replié : un groupe, « CAESAR · 2 × Mi-24P » (un « n × type » par type, séparés par « , ») ; plusieurs, « 3 groupes »
function groupsSum() {
  if (S.flights.length > 1) return tf('sum.groups.many', S.flights.length);
  const f = S.flights[0];
  if (!f) return '';
  const counts = [];
  f.units.forEach(u => { const c = counts.filter(x => x[0] === u.type)[0]; if (c) c[1]++; else counts.push([u.type, 1]); });
  return uiJoin([flightLabel(f, 0), counts.map(c => c[1] + ' × ' + typeLabel(c[0])).join(', ')]);
}
function boxSum(id) {
  if (id === 'groups') return groupsSum();
  if (id === 'kb') return kbSum();
  const su = selUnit();
  if (id === 'route') {
    if (!su || !hasRoute(su.f)) return '';
    const f = su.f, geo = routeGeo(f);
    return uiJoin([routeTitle(f), ptsLabel(routeKeys(f.route.points).length), geo ? fmtDist(routeNm(geo)) + ' ' + udLabel() : '']);
  }
  if (id === 'cmp') return su ? uiJoin([unitLabel(su.f, su.fi, su.u, su.ui), su.u.loadout ? loadoutName(su.u.loadout) : '']) : '';
  const n = mineCount();
  return n ? tf(n === 1 ? 'sum.presets.one' : 'sum.presets.many', n) : '';
}
/* Le titre d'une boîte : celui du dictionnaire ; sous Salle des cartes, en casse de phrase (« Groupes », « Emport »), calculé à l'affichage : le dictionnaire ne change pas */
const BOX_TITLE_KEY = { groups: 'sec.flights', route: 'sec.route', cmp: 'sec.cmp', kb: 'sec.kb', pr: 'sec.presets' };
function boxTitle(id, title) { return uiCartes() ? uiPanelTitle(title) : title; }
/* Au changement de thème : les titres déjà posés prennent leur forme du nouveau thème, sans redessiner les colonnes. Sous Archives, chaque boîte présente est lettrée à son rang (colonne de gauche, puis celle de droite) */
function boxTitlesSync() {
  boxEls().forEach((d, i) => {
    const h = d.querySelector(':scope > summary.fc-bh'), key = BOX_TITLE_KEY[d.dataset.box], n = h && h.firstChild;
    if (!key || !n || n.nodeType !== 3) return;
    const title = boxTitle(d.dataset.box, t(key));
    const s = (uiArchives() ? uiArTitle(i, title) : title) + (/\s$/.test(n.nodeValue) ? ' ' : '');       // l'espace qui précède le compteur reste
    if (n.nodeValue !== s) n.nodeValue = s;
  });
}
/* Une boîte apparaît, s'en va ou se redessine : sous Archives, les lettres suivent */
function boxArSync() { if (uiArchives()) boxTitlesSync(); }
function boxHtml(id, title, extra, inner) {
  const open = boxOpen(id), sum = open ? '' : boxSum(id);
  return `<details class="fc-block" id="${BOX_ID[id]}" data-box="${id}" data-fold="${open}"${open ? ' open' : ''}><summary class="fc-bh ui-fold-head" aria-expanded="${open}">${esc(boxTitle(id, title))}${extra}${sum ? `<span class="ui-sum">${esc(sum)}</span>` : ''}</summary>
    <div class="fc-bc">${inner}</div></details>`;
}
function boxEls() { return Array.prototype.slice.call(document.querySelectorAll('#col-left details.fc-block, #col-right details.fc-block')); }
// Les résumés des boîtes repliées et les icônes « Tout replier » : après un geste, un redessin, un changement du travail
function boxSync() {
  const ds = boxEls();
  ds.forEach(d => {
    const h = d.querySelector(':scope > summary');
    h.setAttribute('aria-expanded', String(d.open));
    uiSum(h, d.open ? '' : boxSum(d.dataset.box));
  });
  uiFoldAll(ds.map(d => d.querySelector(':scope > summary')), { any: ds.some(d => d.open), label: uiFoldAllLabel, go: boxAll });
}
function boxAll() {
  const ds = boxEls(), open = !ds.some(d => d.open), map = {};
  Object.keys(BOX_ID).forEach(k => { map[k] = open; });
  uiFoldSaveAll(FC_FOLDS, map);
  ds.forEach(d => { d.dataset.fold = String(open); if (d.open !== open) d.open = open; });
  boxSync();
}
function boxToggled(d) {
  if (d.dataset.fold !== String(d.open)) { uiFoldSave(FC_FOLDS, d.dataset.box, d.open); d.dataset.fold = String(d.open); }       // un geste (le rendu pose l'état qu'il lit : rien à écrire)
  boxSync();
}
// La largeur du contenu d'une colonne : sans les marges intérieures de sa feuille (Archives ; elles sont à zéro sous les autres thèmes)
function colW(col) { const c = getComputedStyle(col); return col.clientWidth - (parseFloat(c.paddingLeft) || 0) - (parseFloat(c.paddingRight) || 0); }
// Le croquis se dessine à la largeur de la feuille ; la feuille masquée (module caché du shell) a 0 px : le ResizeObserver redessine à son retour.
function rtDraw() {
  const paper = document.getElementById('rt-paper'), su = selUnit();
  if (!paper || !su) return;
  const geo = routeGeo(su.f), w = Math.floor(paper.clientWidth), col = document.getElementById('col-right');
  RT.w = w;
  if (!geo || w < 120) { paper.innerHTML = ''; return; }
  const rp = rpRead(), L = routeLegs(geo, declSource(rp.state.nav, routeDateOf(su.f)));
  paper.innerHTML = rtSketch(geo, { W: w, phone: colW(col) <= 520, title: flightLabel(su.f, su.fi), label: tf('route.sketch', routeTitle(su.f)), texts: L.legs.map(l => l.hdg + '° · ' + fmtDist(l.nm)) });
}
function renderRouteBlock() {
  const host = document.getElementById('col-route'), su = selUnit();
  if (!host) return;
  if (RT.ro) { RT.ro.disconnect(); RT.ro = null; }
  host.innerHTML = su ? routeBlockHtml(su) : '';
  boxArSync();
  boxSync();
  const paper = document.getElementById('rt-paper');
  if (!paper) return;
  rtDraw();
  if (typeof ResizeObserver === 'function') {
    RT.ro = new ResizeObserver(() => { if (Math.floor(paper.clientWidth) !== RT.w) rtDraw(); });
    RT.ro.observe(paper);
  }
}
// La ligne de la carte du groupe : sans route « Aucune route. » et un lien ; avec route un mini-croquis, « Route : nom — n points, d NM » et le lien « Voir la route ↓ »
function routeHtml(f) {
  const see = key => f.units.length ? `<button type="button" class="fc-see" data-act="see-route">${esc(t(key))}</button>` : '';       // le bloc Route de la colonne de droite attend une unité
  if (!hasRoute(f)) return `<div class="fc-route none"><span class="fc-route-t">${esc(t('route.none'))}</span>${see('route.pick')}</div>`;
  const geo = routeGeo(f), n = routeKeys(f.route.points).length;
  const text = geo ? tf('route.line', routeTitle(f), ptsLabel(n), fmtDist(routeNm(geo)) + ' ' + udLabel()) : tf('route.line.nod', routeTitle(f), ptsLabel(n));
  const thumb = geo ? `<span class="rt-thumb">${rtSketch(geo, { mini: true, W: 64, H: 40, mx: 7, my: 7 })}</span>` : '';
  return `<div class="fc-route">${thumb}<span class="fc-route-t">${esc(text)}</span>${see('route.see')}</div>`;
}
function paintRouteLines() {
  S.flights.forEach((f, fi) => {
    const el = flightEl(fi), line = el && el.querySelector('.fc-route');
    if (line) line.outerHTML = routeHtml(f);
  });
}
// Un geste sur la route (choisir, retirer, changer…) ou un nom, un camp, un théâtre qui change : le bloc, les lignes des cartes, les résumés et l'état suivent
function routeChanged() { renderRouteBlock(); paintRouteLines(); refreshAll(); commitNow(); }

function routePick(rid) {
  const su = selUnit(), rp = rpRead(), rt = ridOk(rid) ? rp.routes.filter(r => r.rid === rid)[0] : null;
  if (!su || !rt || rt.points.length < 2 || !has(TM_PARAMS, S.theatre)) return;
  const f = su.f;
  if (rt.theatre !== S.theatre || tcConflict()) return;       // seulement une route du théâtre commun, et rien pendant le bandeau
  const pts = rpPack(rt, S.theatre, rp.state.gs);
  gsDepMark(f, f, pts);       // avant de remplacer la copie : un départ qui bouge est marqué
  f.route = gsRouteCopy(pts, rt.missionDate, gsRouteTimes(rt.points, rp.state.gsRaw));       // la date et les heures de la route du Route Planner la suivent
  f.routeLink = { rid: rt.rid, name: rt.name };
  UI.rtChoose = null;
  const said = fpFollowAll() || [];
  routeChanged();
  fpSay([], said);
}
// La reprise : chaque groupe lié dont la route du Route Planner existe (deux points au moins, même théâtre) reprend ses points s'ils diffèrent et le nom de la route
// Rend { said (ce qu'il y a à en dire, fpSay), changed } sans rien dessiner ; une route absente, trop courte ou sur un autre théâtre ne touche pas la copie du groupe.
function routeSync() {
  const out = { said: [], changed: false };
  if (!S.flights.some(f => f.routeLink)) return out;
  if (tcConflict()) return out;       // le bandeau est là : aucune reprise, aucune écriture de la fiche (elle reste sur son théâtre)
  const rp = rpRead(), done = [];
  S.flights.forEach((f, fi) => {
    if (!f.routeLink || routeStatus(f, rp)) return;
    const rt = rp.routes.filter(r => r.rid === f.routeLink.rid)[0], pts = rpPack(rt, S.theatre, rp.state.gs);
    const times = gsRouteTimes(rt.points, rp.state.gsRaw);
    const same = JSON.stringify(pts) === JSON.stringify(f.route ? f.route.points : null) && rt.name === f.routeLink.name && routeDateOf(f) === rt.missionDate;
    if (same && gsStable((f.route && f.route.times) || null) === gsStable(times)) return;
    gsDepMark(f, f, pts);
    f.route = gsRouteCopy(pts, rt.missionDate, times);
    f.routeLink = { rid: rt.rid, name: rt.name };
    out.changed = true;
    if (!same) done.push(fpTaken(f, fi, rt.name));       // des heures seules : la copie les prend sans le dire
  });
  out.said = done;
  return out;
}
function routeTakeover() {
  if (document.visibilityState !== 'visible') return;       // un onglet resté en arrière-plan n'écrit rien : à son retour (visibilitychange), il reprend
  const held = { routes: [], bases: [] };
  gsPull({ held: held });       // la copie que le Route Planner tient à jour dans la fiche d'abord : s'il n'y a plus rien à reprendre, rien ne s'écrit
  const r = routeSync();
  if (r.changed) { clearTimeout(_saveTimer); writeState(); held.routes.push(...r.said); fpSync(); }
  held.bases.push(...fpFollowNow());       // les départs que la reprise vient de marquer
  renderRouteBlock();
  paintRouteLines();
  if (r.changed) refreshSummaries();
  fpSay(held.routes, held.bases);
}
function routeStorage(e) {
  if (e.key !== null && e.key !== KEY_RP_SET && e.key !== KEY_RP_STATE && e.key !== KEY_HQ_MISSION) return;
  clearTimeout(RT.timer);
  RT.timer = setTimeout(routeTakeover, 80);      // le Route Planner écrit route_set_v1 puis route_state_v1 : un seul passage pour les deux
}

// ----- Le résumé d'un vol, sur une ligne, pour son en-tête replié : une partie absente se tait -----
function commonOrVaried(values, textOne, textVaried) {
  return values.every(x => x === values[0]) ? textOne(values[0]) : textVaried;
}
function clipText(s, max) { return s.length > max ? s.slice(0, max) + '…' : s; }
function flightSummary(f, fi) {
  const counts = [];       // [type, nombre], dans l'ordre des unités
  f.units.forEach(u => { const c = counts.filter(x => x[0] === u.type)[0]; if (c) c[1]++; else counts.push([u.type, 1]); });
  const parts = [counts.length ? counts.map(c => c[1] + ' × ' + typeLabel(c[0])).join(' + ') : t('fl.nounit')];
  const points = f.route ? routePoints(f.route.points).length : 0;
  if (points) parts.push(tf('sum.route', points));
  const radios = f.units.map(u => radioCount(f, u));
  if (radios.some(n => n > 0)) parts.push(commonOrVaried(radios, n => tf(n === 1 ? 'sum.radios.one' : 'sum.radios', n), t('sum.radios.var')));
  const loadouts = f.units.map(u => (u.loadout ? loadoutSummary(u.loadout) : ''));
  if (loadouts.some(x => x !== '')) parts.push(commonOrVaried(loadouts, x => x, t('sum.loadout.var')));
  const liveries = f.units.map((u, ui) => liveryShown(f, fi, u, ui));
  if (liveries.some(x => x !== '')) parts.push(commonOrVaried(liveries, x => tf('sum.livery', clipText(x, SUMMARY_LIVERY_MAX)), t('sum.livery.var')));
  return parts.join(' · ');
}

// Le résumé d'une unité repliée : nom (ou son défaut), indicatif, livrée (coupée comme au résumé du groupe), emport ; une partie vide se tait.
function unitSummary(f, fi, u, ui) {
  const parts = [unitLabel(f, fi, u, ui), typeLabel(u.type)];
  if (u.callsign.trim() !== '') parts.push(u.callsign.trim());
  const lv = liveryShown(f, fi, u, ui);
  if (lv !== '') parts.push(tf('sum.livery', clipText(lv, SUMMARY_LIVERY_MAX)));
  if (u.loadout) parts.push(loadoutSummary(u.loadout));
  return parts.join(' · ');
}
function unitFoldLabel(f, fi, u, ui) { return `${t(u.folded ? 'u.unfold' : 'u.fold')} : ${unitLabel(f, fi, u, ui)}`; }

// ----- Le paquet -----
function pkStamp(d) {
  d = d || new Date();
  const p = n => String(n).padStart(2, '0');
  return d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + '-' + p(d.getHours()) + p(d.getMinutes()) + p(d.getSeconds());
}
// Le nom par défaut, sans extension : préfixe, premier groupe, « _+n » pour les autres, horodatage
function packageFileName(prefix) {
  const en = CURRENT_LANG === 'en', grp = en ? 'group' : 'groupe';       // en anglais, « package » et « group » dans le nom du fichier
  const first = S.flights.length ? fnPart(S.flights[0].name, grp) : grp;
  return (prefix || (en ? 'package' : 'paquet')) + '_' + first + (S.flights.length > 1 ? '_+' + (S.flights.length - 1) : '') + '_' + pkStamp();
}
// Les noms de vol en double : deux vols de même nom rogné (casse exacte) et de même camp, ou dont l'un n'a pas de camp ; chaque nom une fois.
function duplicateNames() {
  const out = [], seen = new Set();
  S.flights.forEach((f, i) => {
    const k = nameKey(f.name);
    if (k === '' || seen.has(k)) return;
    for (let j = 0; j < i; j++) {
      const g = S.flights[j];
      if (nameKey(g.name) === k && (f.coalition === g.coalition || f.coalition === '' || g.coalition === '')) { seen.add(k); out.push(g.name.trim()); return; }
    }
  });
  return out;
}
// Ce qui empêche l'export : [{ key, args }] ; la liste vide = prêt. Une fréquence qu'on vient de saisir hors bande bloque ; celle qui était déjà dans la fiche (importée, ou saisie avant un changement de bande) est signalée sans bloquer ; un réglage d'emport hors limites est ramené, il ne bloque rien.
function exportIssues() {
  const out = [];
  const tc = tcConflict();
  if (tc) out.push({ key: 'bar.theatre.conflict', args: [theatreName(tc.F), theatreName(tc.C)] });
  else if (S.flights.some(f => f.routeLink)) {       // un groupe lié à une route du Route Planner qui est d'un autre théâtre que le commun : son paquet porterait des points d'une autre carte
    const rp = rpRead();
    S.flights.forEach((f, fi) => {
      const rt = f.routeLink ? rp.routes.filter(r => r.rid === f.routeLink.rid)[0] : null;
      if (rt && rt.theatre !== S.theatre) out.push({ key: 'bar.route.theatre', args: [flightLabel(f, fi), theatreName(rt.theatre), theatreName(S.theatre)] });
    });
  }
  if (!S.flights.length) out.push({ key: 'bar.no.flight', args: [] });
  let badFreq = 0, noType = null;
  S.flights.forEach((f, fi) => {
    if (!f.name.trim()) out.push({ key: 'bar.no.name', args: [fi + 1] });
    f.units.forEach(u => radioPosts(u.type).forEach(r => { badFreq += radioIssues(f, u, r).block.length; }));
    if (!noType) { const k = f.units.findIndex(u => u.type === ''); if (k >= 0) noType = { key: 'bar.no.type', args: [flightLabel(f, fi), k + 1] }; }       // une unité sans type : le paquet ne s'exporte pas
  });
  if (noType) out.push(noType);
  const dups = duplicateNames();
  if (dups.length) out.push({ key: 'bar.dup', args: [dups.join(', ')] });
  if (badFreq) out.push({ key: 'bar.bad.freq', args: [badFreq] });
  const kd = kbDupNames();
  if (kd) out.push({ key: 'bar.kb.dup', args: kd });       // les pages de deux groupes porteraient le même nom
  return out;
}
function unitRadiosOut(f, u) {
  const out = [];
  radioPosts(u.type).forEach(r => {
    const channels = {};
    for (let c = 1; c <= radioSlotsOf(u.type, r); c++) {
      const p = parseFreq(chanValue(u, r, c));
      if (p.v !== undefined) channels[String(c)] = p.v;
    }
    if (Object.keys(channels).length) out.push({ radioIndex: r, channels: channels });
  });
  return out.length ? out : null;
}
// Un réglage d'emport pour le paquet : un nombre, négatif compris (buildPayload le ramène à 0) ; undefined si ce n'en est pas un (valeur par défaut de la table).
function loNumber(raw) {
  const x = String(raw).trim().replace(',', '.');
  return /^-?\d+(\.\d+)?$/.test(x) ? Number(x) : undefined;
}
function unitPayloadOut(f, u) {
  const lo = u.loadout;
  if (!lo) return null;
  const settings = {};
  LO_FIELDS.forEach(k => { settings[k] = loNumber(lo[k]); });
  return buildPayload(u.type, lo.pylons, settings);     // buildPayload ramène chaque valeur dans la table de l'appareil
}
// Les heures du paquet (route.times) : ce que le pilote a posé (la copie du groupe), plus l'heure calculée de chaque autre point, celle qu'il lit au Route Planner. Groupe lié à une route lisible qui a autant de points
// que la copie : sur les points de cette route, avec sa vitesse par défaut brute, comme au Route Planner ; sinon sur la copie du groupe, sans la base de départ, à la vitesse de chaque point, vitesse par défaut 0.
// La marge est celle de route_state_v1. null sans heure posée ni libellé : le paquet n'a pas la clé.
function fpTimesOut(f, rp) {
  const pts = f.route && f.route.points, posed = f.route ? gsTimesClean(f.route.times, pts) : null;
  if (!posed) return null;
  const rt = f.routeLink && !routeStatus(f, rp) ? rp.routes.filter(r => r.rid === f.routeLink.rid)[0] : null;
  let keys = routeKeys(pts), calc = null, gs = 0;
  if (rt && rt.points.length === keys.length) { calc = rt.points; gs = rp.state.gsRaw; }
  else if (has(TM_PARAMS, rTh())) {
    keys = keys.filter(k => isObj(pts[k]) && isNum(pts[k].x) && isNum(pts[k].y));
    calc = keys.map(k => {
      const p = pts[k], ll = dcsToLl(rTh(), p.x, p.y), e = posed[k], q = { lat: ll.lat, lon: ll.lon };
      if (!(e && (e.speed === 'auto' || e.speed === 'unset')) && isNum(p.speed)) q.gs = p.speed * 3.6;
      return gsTimeApply(q, e);
    });
  }
  const tm = calc ? rtmCompute(calc, gs, rp.state.margin) : null, out = {};
  routeKeys(pts).forEach(k => {
    const i = keys.indexOf(k), e = posed[k] || {};
    const sec = !e.fixed && tm && i >= 0 ? tm.t[i] : null;
    const o = Object.assign(sec === null ? {} : { t: rtmClock(sec) }, e);
    if (Object.keys(o).length) out[k] = o;
  });
  return out;
}
function fpRouteExport(f, rp) {
  const r = { points: fpRouteOut(f) }, times = fpTimesOut(f, rp);
  if (times) r.times = times;
  return r;
}
// Le paquet dcs-flight-package-v2 : une partie non renseignée sort en null (HQ n'y touche pas). Ni fcId, ni sourceMission.
function buildPackage() {
  const rp = rpRead();
  // missionDate (facultatif, racine) : la date de la mission d'où viennent les routes ; écrite si tous les groupes dont la route porte une date portent la même, sinon absente
  const dates = [];
  S.flights.forEach(f => { const d = routeDateOf(f); if (d !== '' && dates.indexOf(d) < 0) dates.push(d); });
  const pkg = { format: PACKAGE_FORMAT, createdAt: new Date().toISOString(), createdBy: 'Flight Configurator', theatre: S.theatre };
  if (dates.length === 1) pkg.missionDate = dates[0];
  return Object.assign(pkg, {
    flights: S.flights.map((f, fi) => ({
      groupName: f.name.trim(), coalition: f.coalition || null, groupFrequency: null,
      route: f.route ? fpRouteExport(f, rp) : null,
      departure: Object.assign(fpDepartureOut(f), fpMissionKept(f) ? { mission: true } : {}),       // mission : le départ repris de la mission d'HQ, inchangé ; HQ garde celui du vol
      units: f.units.map((u, ui) => {
        const o = { name: unitLabel(f, fi, u, ui), type: u.type, callsign: csValue(u), liveryId: liveryShown(f, fi, u, ui) || null, radios: unitRadiosOut(f, u), payload: unitPayloadOut(f, u) };
        if (u.onboard.trim()) o.onboardNum = u.onboard.trim();
        o.stand = fpStandOut(f, u);
        const ap = unitPropsOut(u);
        if (ap) o.AddPropAircraft = ap;       // les options d'équipement de l'éditeur de DCS : toutes celles du type, valeur explicite, puis les clés hors table gardées
        return o;
      })
    }))
  });
}

// ----- Replier les vols -----
// Sans choix de la personne, tout vol est déplié tant qu'il y en a deux ou moins ; au-delà, seul le vol sur lequel on travaille l'est.
// Un choix (plier, déplier) fige l'état de tous les vols affichés à cet instant : rien ne se replie tout seul ensuite.
function flightOpen(f, fi) {
  const m = UI.fold.get(f);
  if (m) return m === 'open';
  return S.flights.length <= 2 || S.sel.f === fi;
}
function foldFreeze() { S.flights.forEach((f, fi) => { if (!UI.fold.has(f)) UI.fold.set(f, flightOpen(f, fi) ? 'open' : 'closed'); }); }
function setFold(f, open) { foldFreeze(); UI.fold.set(f, open ? 'open' : 'closed'); foldSave(); }
// Le repli des groupes se garde dans fc_folds_v1, à côté des boîtes, sous « g:<fcId> » (true : ouvert, false : replié) : hors de l'état du travail, comme les boîtes (replier n'est pas un changement du travail).
// Un groupe sans clé suit la règle ci-dessus. Une écriture retire les clés des groupes qui n'existent plus.
function foldLoad() {
  const o = uiFoldRead(FC_FOLDS);
  S.flights.forEach(f => { const v = o['g:' + f.fcId]; if (typeof v === 'boolean') UI.fold.set(f, v ? 'open' : 'closed'); });
}
function foldSave() {
  const o = uiFoldRead(FC_FOLDS), live = {};
  S.flights.forEach(f => { live['g:' + f.fcId] = true; });
  Object.keys(o).forEach(k => { if (k.indexOf('g:') === 0 && !live[k]) delete o[k]; });
  S.flights.forEach(f => { if (UI.fold.has(f)) o['g:' + f.fcId] = UI.fold.get(f) === 'open'; });
  try { localStorage.setItem(FC_FOLDS, JSON.stringify(o)); } catch (e) { /* l'écran marche sans */ }
}
function anyFlightOpen() { return S.flights.some((f, fi) => flightOpen(f, fi)); }


// ---------- Base de départ et place de chaque appareil (lot mp-hq-vol-parking) ----------
// PARKINGS (data/parkings.json, de DCS Airfield Charts) : les places de chaque base de chaque théâtre. Un groupe porte base (l'airdromeId d'une base du théâtre, ou null) et start (air, ground, parking,
// parkingHot) ; une unité porte stand (le parking d'une place de cette base, ou null). Tout reste dans le groupe : le stockage, la fiche des groupes et le fichier de travail les portent comme le reste.
// Une valeur illisible redevient le défaut (restoreFlight), jamais une erreur ; une base ou une place que le théâtre n'a pas est lue comme « aucune » (fpBaseOf, fpStandOf).
const FP_STARTS = ['air', 'ground', 'parking', 'parkingHot'];
const FP = { th: {}, ships: {}, plan: null, idx: new Map(), svg: new Map(), seqN: 0 };
// Les bases d'un théâtre, rangées une fois : { list, byId } ; une base : { id, name, x, y, st: [place], byN } ; une place : { n (parking), id (parking_id), x, y, m (marques : 1 hélico, 2 avion), l, w, h (null si inconnue) }
function fpTheatre(th) {
  if (has(FP.th, th)) return FP.th[th];
  const raw = has(PARKINGS.theatres, th) ? PARKINGS.theatres[th] : [], T = { list: [], byId: {} };
  raw.forEach(r => {
    const b = { id: r[0], name: r[1], x: r[2], y: r[3], st: [], byN: {} };
    r[4].forEach(p => { const s = { n: p[0], id: p[1], x: p[2], y: p[3], m: p[4], l: p[5], w: p[6], h: p[7] }; b.st.push(s); b.byN[s.n] = s; });
    T.list.push(b); T.byId[b.id] = b;
  });
  FP.th[th] = T;
  return T;
}
// Une base ne vaut que dans le théâtre où elle a été choisie (baseTh) ; un groupe d'avant le lot (baseTh vide) se lit comme choisi dans le théâtre courant. Une base d'un autre théâtre : le groupe est lu sans base.
function fpBaseOf(f) { return isObj(f) && Number.isInteger(f.base) && (!thOk(f.baseTh) || f.baseTh === rTh()) ? (fpTheatre(rTh()).byId[f.base] || null) : null; }
function fpStartOf(f) {       // le départ qui vaut : avec une base, sur la place (à froid par défaut) ; sans base, en vol ou au sol
  if (fpBaseOf(f) || (f.ship !== undefined && fpShipOf(f))) return f.start === 'parkingHot' ? 'parkingHot' : 'parking';
  return f.start === 'ground' ? 'ground' : 'air';
}
function fpStandOf(f, u) { const b = fpBaseOf(f), s = b && Number.isInteger(u.stand) && has(b.byN, u.stand) ? b.byN[u.stand] : null; return s && fpFits(s, u.type) ? s : null; }       // une place que le type de l'unité ne prend pas ne compte pas : sans place
function fpAc(type) { return has(PARKINGS.aircraft, type) ? PARKINGS.aircraft[type] : null; }       // [hélico 0/1, longueur, largeur, hauteur]
function fpIsHeli(type) { const a = fpAc(type); return a ? a[0] === 1 : GAME_AIRCRAFT_TYPES.helicopters.indexOf(type) >= 0; }
// La règle de pydcs : un hélicoptère sur une place marquée hélico, un avion sur une place marquée avion, l'appareil plus petit que la place en longueur, largeur et hauteur (hauteur inconnue : non comparée) ;
// un type que la table ne connaît pas : les seules marques.
function fpFits(s, type) {
  if (typeof type !== 'string' || type === '') return false;
  if (!(s.m & (fpIsHeli(type) ? 1 : 2))) return false;
  const a = fpAc(type);
  return !a || (s.l > a[1] && s.w > a[2] && (s.h === null || a[3] === null || s.h > a[3]));
}
function fpNat(a, b) { return a.id.localeCompare(b.id, 'en', { numeric: true }); }
function fpKind(s) { return t(s.m === 3 ? 'fp.kind.both' : (s.m === 1 ? 'fp.kind.heli' : 'fp.kind.plane')); }
function fpStandLabel(s) { return tf('fp.place.opt', s.id, fpKind(s), Math.round(s.l)); }
// « d'Akrotiri », « de Paphos » : la préposition du français (aucune en anglais, où le texte dit « of » lui-même)
function fpPre(name) { return t(/^[AEIOUY]/.test(String(name).normalize('NFD').charAt(0).toUpperCase()) ? 'fp.of.v' : 'fp.of.c'); }
function fpArt(type) { return t(/^[AEFHILMNORSX](?![a-z])/.test(gameAircraftName(type)) ? 'fp.art.an' : 'fp.art.a'); }
function fpOne(n) { return CURRENT_LANG === 'fr' ? n < 2 : n === 1; }
// Le point 1 de la route du groupe (x nord, y est, en mètres du jeu), ou null
function fpP1(f) {
  if (!f.route || !isObj(f.route.points)) return null;
  const k = routeKeys(f.route.points)[0], p = k === undefined ? null : f.route.points[k];
  return isObj(p) && isNum(p.x) && isNum(p.y) ? p : null;
}
// Les places d'une base que tous les types du groupe prennent
function fpGroupStands(f, b) { const ty = flightTypes(f); return ty.length ? b.st.filter(s => ty.every(x => fpFits(s, x))) : []; }
// Les places de b prises par une autre unité (de n'importe quel groupe) : n → { f, fi, ui }
function fpTakenBy(b, u) {
  const m = new Map();
  S.flights.forEach((g, gi) => {
    if (fpBaseOf(g) !== b) return;
    g.units.forEach((v, vi) => { const s = v === u ? null : fpStandOf(g, v); if (s && !m.has(s.n)) m.set(s.n, { f: g, fi: gi, ui: vi }); });
  });
  return m;
}
function fpBaseOptions(f) {
  const T = fpTheatre(rTh()), p1 = fpP1(f), opts = [{ v: '', l: t('fp.base.none') }];
  const list = T.list.filter(b => b.st.length), g = t('fp.base.fields');
  if (p1) {
    list.map(b => ({ b: b, d: Math.hypot(b.x - p1.x, b.y - p1.y) / 1000 })).sort((a, c) => a.d - c.d || fpNat(a.b, c.b))
      .forEach(x => opts.push({ g: g, v: String(x.b.id), l: tf('fp.base.opt', x.b.name, fmtNm(x.d)) }));
  } else list.slice().sort((a, c) => a.name.localeCompare(c.name, 'en', { numeric: true }) || a.id - c.id).forEach(b => opts.push({ g: g, v: String(b.id), l: b.name }));
  return opts.concat(fpShipOptions(f));
}
function fpStartOptions(hasBase, ship) {
  if (ship) return [{ v: 'parking', l: t('fp.start.deck') }, { v: 'parkingHot', l: t('fp.start.deckHot') }];
  return hasBase ? [{ v: 'parking', l: t('fp.start.parking') }, { v: 'parkingHot', l: t('fp.start.hot') }] : [{ v: 'air', l: t('fp.start.air') }, { v: 'ground', l: t('fp.start.ground') }];
}
// Les options de « Place » d'une unité (sur un aérodrome seulement) : À choisir, les places libres qui lui conviennent (celle qu'elle tient en tout cas), puis, inactives, celles que d'autres unités ont prises
function fpPlaceOptions(f, fi, u, ui) {
  const b = fpBaseOf(f), opts = [{ v: '', l: t('fp.place.pick') }];
  if (!b) return opts;
  const taken = fpTakenBy(b, u), cur = fpStandOf(f, u);
  b.st.filter(s => (fpFits(s, u.type) && !taken.has(s.n)) || (cur && s.n === cur.n)).sort(fpNat).forEach(s => opts.push({ g: t('fp.place.free'), v: String(s.n), l: fpStandLabel(s) }));
  const mine = [], other = [];
  b.st.filter(s => taken.has(s.n) && fpFits(s, u.type) && !(cur && s.n === cur.n)).sort(fpNat).forEach(s => { const o = taken.get(s.n); (o.f === f ? mine : other).push({ s: s, o: o }); });
  mine.forEach(x => opts.push({ g: t('fp.place.mine'), v: '~' + x.s.n, off: true, l: tf('fp.place.by', x.s.id, x.o.ui + 1) }));
  other.forEach(x => opts.push({ g: t('fp.place.other'), v: '~' + x.s.n, off: true, l: tf('fp.place.byg', x.s.id, flightLabel(x.o.f, x.o.fi), x.o.ui + 1) }));
  return opts;
}
// La ligne de compte sous le bouton du plan : « 32 places d'Akrotiri prennent un Mi-24P · 2 choisies : H1, H2 »
function fpSummary(f) {
  if (fpShipOf(f)) return fpShipSummary(f);
  const b = fpBaseOf(f), ty = flightTypes(f);
  if (!b || !ty.length) return '';
  const n = fpGroupStands(f, b).length, one = fpOne(n);
  const head = ty.length === 1 ? tf(one ? 'fp.sum.one' : 'fp.sum.many', n, fpPre(b.name), b.name, fpArt(ty[0]) + gameAircraftName(ty[0])) : tf(one ? 'fp.sum.all.one' : 'fp.sum.all.many', n, fpPre(b.name), b.name);
  const ids = f.units.map(u => fpStandOf(f, u)).filter(Boolean).map(s => s.id);
  return head + (ids.length ? tf(ids.length === 1 ? 'fp.sum.chosen.one' : 'fp.sum.chosen.many', ids.length, ids.join(', ')) : t('fp.sum.none'));
}
// La valeur choisie de « Base de départ » : l'airdromeId d'un aérodrome, « ship:<type> » d'un navire, '' pour aucune
function fpBaseValue(f) { const b = fpBaseOf(f), s = fpShipOf(f); return b ? String(b.id) : (s ? 'ship:' + s.id : ''); }
// Le texte du bouton du plan d'un groupe ; '' : pas de bouton (ni base, ni navire qui a un plan)
function fpPlanBtnText(f) {
  const b = fpBaseOf(f), s = fpShipOf(f);
  return b ? tf('fp.planBtn', fpPre(b.name), b.name) : (s && s.plan ? t('fp.deckBtn') : '');
}
function fpGroupHtml(f, fi) {
  const b = fpBaseOf(f), s = fpShipOf(f), sum = fpSummary(f), btn = fpPlanBtnText(f);
  return `<div class="fc-row3 fp-row">${fieldHtml(t('fp.base'), selectHtml(`data-k="fbase" data-search data-tbm-cats="${esc(t('cmp.cat.all'))}" data-search-empty="${esc(t('fp.base.nores'))}"`, t('fp.base'), fpBaseOptions(f), fpBaseValue(f)))}
    ${fieldHtml(t('fp.start'), selectHtml('data-k="fstart"', t('fp.start'), fpStartOptions(!!b, !!s), fpStartOf(f)))}
    <div class="ed-field fp-places"${btn ? '' : ' hidden'}><label>${esc(t(s ? 'fp.deck' : 'fp.places'))}</label><button type="button" class="ui-btn fp-btn fp-planbtn" data-act="fp-plan-g">${esc(btn)}</button></div></div>
    <label class="fp-back"${s ? '' : ' hidden'}><input type="checkbox" data-k="fback"${f.shipBack === false ? '' : ' checked'}><span>${esc(t('fp.back'))}</span></label>
    ${fpGapHtml(f)}<p class="ui-note fp-sum"${(b || s) && sum ? '' : ' hidden'}>${esc(sum)}</p><p class="ui-note fp-mis"${fpMissionKept(f) ? '' : ' hidden'}>${esc(t('fp.mis.kept'))}</p>`;
}
function fpUnitHtml(f, fi, u, ui) {
  if (u.type === '') return '';
  const b = fpBaseOf(f), cur = fpStandOf(f, u);       // sur un navire, la place ne se choisit pas
  return `<div class="ed-field fp-unit"${b ? '' : ' hidden'}><label>${esc(t('fp.place'))}</label><div class="fp-pl"><div class="fp-pl-sel">${selectHtml(`data-u="${ui}" data-k="fstand"`, t('fp.place'), fpPlaceOptions(f, fi, u, ui), cur ? String(cur.n) : '')}</div>`
    + `<button type="button" class="ui-btn fp-btn" data-act="fp-plan-u" data-u="${ui}">${esc(t('fp.plan'))}</button></div></div>`;
}
// Une liste dont les options changent : réécrite seulement si son texte a changé (le bouton thémé et son focus restent en place)
function fpSetOptions(sel, opts, value) {
  const html = optionsHtml(opts, value);
  if (sel.getAttribute('data-sig') !== html) { sel.innerHTML = html; sel.setAttribute('data-sig', html); }
  if (sel.value !== value) sel.value = value;
}
// Après tout geste : les listes, le bouton et la ligne de compte de chaque groupe, et la « Place » de chaque unité (sur un aérodrome), relues de l'état (une place prise par une unité d'un autre groupe n'est plus offerte)
function fpSync() {
  S.flights.forEach((f, fi) => {
    const el = flightEl(fi);
    if (!el) return;
    const b = fpBaseOf(f), s = fpShipOf(f), sum = fpSummary(f), btn = fpPlanBtnText(f);
    const bs = el.querySelector('select[data-k="fbase"]'), ss = el.querySelector('select[data-k="fstart"]');
    if (bs) fpSetOptions(bs, fpBaseOptions(f), fpBaseValue(f));
    if (ss) fpSetOptions(ss, fpStartOptions(!!b, !!s), fpStartOf(f));
    const pf = el.querySelector('.fp-places'), pb = pf && pf.querySelector('button');
    if (pf) pf.hidden = !btn;
    const pl = pf && pf.querySelector('label'), head = t(s ? 'fp.deck' : 'fp.places');
    if (pl && pl.textContent !== head) pl.textContent = head;
    if (pb && btn && pb.textContent !== btn) pb.textContent = btn;
    const back = el.querySelector('.fp-back');
    if (back) { back.hidden = !s; back.querySelector('input').checked = f.shipBack !== false; }
    const sm = el.querySelector('.fp-sum');
    if (sm) { sm.hidden = !((b || s) && sum); if (sm.textContent !== sum) sm.textContent = sum; }
    const mis = el.querySelector('.fp-mis');
    if (mis) mis.hidden = !fpMissionKept(f);
    const gp = el.querySelector('.fp-gap'), gap = fpGapOf(f);
    if (gp) gp.hidden = !gap;
    if (gp && gap) { const p = gp.querySelector('p'), go = gp.querySelector('button'); if (p.textContent !== gap.text) p.textContent = gap.text; if (go.textContent !== gap.go) go.textContent = gap.go; }
    f.units.forEach((u, ui) => {
      const ue = unitEl(fi, ui), fld = ue && ue.querySelector('.fp-unit'), sel = fld && fld.querySelector('select[data-k="fstand"]');
      if (!fld) return;
      fld.hidden = !b;
      const cur = fpStandOf(f, u);
      if (sel && b) fpSetOptions(sel, fpPlaceOptions(f, fi, u, ui), cur ? String(cur.n) : '');
    });
  });
}
// Choisir une base : le départ passe sur la place s'il était en vol ou au sol ; « Aucune » le remet en vol ; les places du groupe sont vidées
function fpSetBase(f, v) {
  const id = v === '' ? null : Number(v);
  if (id !== null && !Number.isInteger(id)) return;
  if (id === (Number.isInteger(f.base) ? f.base : null) && f.ship === undefined) return;
  if (f.ship !== undefined) fpDropShip(f);       // un aérodrome, ou « Aucune » : le navire et la case s'en vont
  f.base = id;
  f.baseTh = id === null ? '' : rTh();
  f.units.forEach(u => { u.stand = null; });
  if (id === null) f.start = 'air'; else if (f.start === 'air' || f.start === 'ground') f.start = 'parking';
  delete f.depFrom;       // le dernier choix gagne : un départ marqué avant ce choix ne le défait pas
  refreshAll();
  if (id !== null && f.route) fpRouteToBase(f);
}
function fpSetStart(f, v) {
  const ok = fpBaseOf(f) || (f.ship !== undefined && fpShipOf(f)) ? ['parking', 'parkingHot'] : ['air', 'ground'];
  if (ok.indexOf(v) < 0) return;
  f.start = v;
  refreshAll();
}
function fpSetStand(f, u, v) {
  if (/^\d+$/.test(v)) { const b = fpBaseOf(f), n = Number(v); if (b && has(b.byN, n)) u.stand = n; } else if (v === '') u.stand = null;
  refreshAll();
}
// Une unité dont l'appareil change garde sa place seulement si elle prend encore ce type
function fpKeepStand(f, u) { const b = fpBaseOf(f), s = b && Number.isInteger(u.stand) && has(b.byN, u.stand) ? b.byN[u.stand] : null; if (s && !fpFits(s, u.type)) u.stand = null; }
// Un groupe d'avant le lot porte une base sans théâtre : avant que le théâtre où se lisent les bases change, la base prend celui d'aujourd'hui (elle sera alors lue pour ce qu'elle est, d'un autre théâtre)
function fpStampBases() { S.flights.forEach(f => { if (f.base !== null && !thOk(f.baseTh)) f.baseTh = rTh(); }); }
// Les groupes dont la base a été choisie dans un autre théâtre que celui où l'on lit les bases (rTh) perdent base et places (celles d'un théâtre ne valent pas pour un autre) ; rend vrai si un groupe a changé
function fpDropStale(th) {       // th : le théâtre contre lequel on juge (rTh() par défaut) ; « Ouvrir » juge les groupes du fichier contre le théâtre du fichier
  const here = th === undefined ? rTh() : th;
  let any = false;
  S.flights.forEach(f => {
    if (f.base === null || !thOk(f.baseTh) || f.baseTh === here) return;
    f.base = null; f.baseTh = '';
    if (f.start === 'parking' || f.start === 'parkingHot') f.start = 'air';
    f.units.forEach(u => { u.stand = null; });
    any = true;
  });
  return any;
}
// Ce que le paquet porte du départ : { start, airdromeId, airdrome, x, y, stands } ; sans base les quatre autres clés à null et stands []
function fpDepartureOut(f) {
  if (f.ship !== undefined && fpShipOf(f)) return fpShipDeparture(f);
  const b = fpBaseOf(f), start = fpStartOf(f);
  if (!b) return { start: start, airdromeId: null, airdrome: null, x: null, y: null, stands: [] };
  return { start: start, airdromeId: b.id, airdrome: b.name, x: b.x, y: b.y, stands: fpGroupStands(f, b).map(s => ({ parking: s.n, parking_id: s.id, x: s.x, y: s.y })) };
}
// Les points de la route que le Flight Configurator montre et exporte : une copie de f.route.points (la route elle-même n'est jamais modifiée) ; avec une base, le point 1 est posé sur la base, sous son nom
function fpRouteOut(f) {
  if (!isObj(f) || !isObj(f.route) || f.route.points === undefined || f.route.points === null) return null;
  const pts = clone(f.route.points), b = fpBaseOf(f), k = routeKeys(pts)[0];
  if (!b || k === undefined || !isObj(pts[k])) return pts;
  const p = pts[k], hot = fpStartOf(f) === 'parkingHot';
  p.x = b.x; p.y = b.y; p.airdromeId = b.id; p.name = b.name;
  p.type = hot ? 'TakeOffParkingHot' : 'TakeOffParking';
  p.action = hot ? 'From Parking Area Hot' : 'From Parking Area';
  delete p.helipadId; delete p.linkUnit;
  return pts;
}
function fpStandOut(f, u) { const s = fpStandOf(f, u); return s ? { parking: s.n, parking_id: s.id, x: s.x, y: s.y } : null; }

// ----- Partir d'un navire -----
// SHIPS (data/ships.json, écrit par tools/gen_ships.py d'après DCS Airfield Charts et dcs-mission-generator) : les navires de DCS qui ont un pont, leur sorte de pont, les avions qu'il admet et, pour
// dix plans, le pont et ses places. Un groupe porte ship (le type DCS du navire de départ ; base est alors null) et shipBack (false seulement quand la case « Retour sur le navire » est décochée).
// La place de pont ne se choisit pas : DCS remplit le pont dans l'ordre des appareils de la mission, et le module montre la place prévue (fpDeckOrder).
// Aucun théâtre n'y compte. La route ne bouge pas : c'est HQ qui posera le navire sur son point 1.
function fpShip(ty) {       // { id, fr, en, kind, plan (le dessin, ou null), st: [place], byN } ; une place : { n, id (son nom), a (mètres vers l'avant), s (vers tribord), h (hélicoptère) }
  if (typeof ty !== 'string' || !has(SHIPS.types, ty)) return null;
  if (!has(FP.ships, ty)) {
    const d = SHIPS.types[ty], plan = d.plan && has(SHIPS.plans, d.plan) ? SHIPS.plans[d.plan] : null, s = { id: ty, fr: d.fr, en: d.en, kind: d.kind, plan: plan, st: [], byN: {} };
    if (plan) [['heli', true], ['plane', false]].forEach(k => plan[k[0]].forEach(p => { const sp = { n: p[0], id: p[0], a: p[1], s: p[2], h: k[1] }; s.st.push(sp); s.byN[sp.n] = sp; }));
    FP.ships[ty] = s;
  }
  return FP.ships[ty];
}
// Le navire de départ d'un groupe (une base l'emporte), ou null
function fpShipOf(f) { return isObj(f) && !Number.isInteger(f.base) && typeof f.ship === 'string' ? fpShip(f.ship) : null; }
function fpShipName(s) { return CURRENT_LANG === 'fr' ? s.fr : s.en; }
// Un hélicoptère va sur tous les ponts ; un avion sur les ponts de sa sorte
function fpShipTakes(s, type) { return fpIsHeli(type) || (has(SHIPS.planes, s.kind) && SHIPS.planes[s.kind].indexOf(type) >= 0); }
// Les places prévues sur le navire de départ du groupe f : DCS remplit les places de chaque sorte (hélicoptères, avions) dans l'ordre de leurs noms, avec les appareils des groupes partis de ce type de navire et du même camp, dans l'ordre
// de l'écran, puis des unités. Une unité sans type, ou d'un type que le pont ne prend pas, ne compte pas ; ni un Mi-24P là où DCS n'en a posé aucun, ni le deuxième là où il n'en a posé qu'un. Rend : nom de place → { f, ui }.
function fpDeckOrder(f) {
  const s = fpShipOf(f), out = new Map();
  if (!s) return out;
  const heli = s.st.filter(p => p.h).sort(fpNat), plane = s.st.filter(p => !p.h).sort(fpNat);
  let mi24 = 0;
  S.flights.forEach(g => {
    if (fpShipOf(g) !== s || g.coalition !== f.coalition) return;
    g.units.forEach((u, ui) => {
      if (u.type === '' || !fpShipTakes(s, u.type)) return;
      if (u.type === 'Mi-24P') { if (SHIPS.mi24.none.indexOf(s.id) >= 0 || (mi24 > 0 && SHIPS.mi24.one.indexOf(s.id) >= 0)) return; mi24++; }
      const sp = (fpIsHeli(u.type) ? heli : plane).shift();       // au-delà de la dernière place : pas de place connue
      if (sp) out.set(sp.id, { f: g, ui: ui });
    });
  });
  return out;
}
// Les navires offerts à un groupe (tous ses types doivent y aller ; sans type, tous), en trois groupes ; le navire choisi reste listé même si un type a changé et que le pont ne le prend plus
function fpShipOptions(f) {
  const ty = flightTypes(f), list = Object.keys(SHIPS.types).map(fpShip).filter(s => f.ship === s.id || ty.every(x => fpShipTakes(s, x)));
  list.sort((a, c) => fpShipName(a).localeCompare(fpShipName(c), CURRENT_LANG, { numeric: true }));
  const out = [];
  [['fp.base.helos', ['flat']], ['fp.base.carriers', ['catapult', 'arrested', 'ramp']], ['fp.base.pads', ['pad']]].forEach(x => {
    list.filter(s => x[1].indexOf(s.kind) >= 0).forEach(s => out.push({ g: t(x[0]), v: 'ship:' + s.id, l: fpShipName(s) }));
  });
  return out;
}
// La ligne sous la case : la place prévue de chaque unité typée du groupe, le point 1, puis ce qui vaut d'être su de ce pont
function fpShipSummary(f) {
  const s = fpShipOf(f), ty = flightTypes(f);
  if (!s || !ty.length) return '';
  const mine = new Map(), said = [];       // rang de l'unité → sa place
  fpDeckOrder(f).forEach((h, id) => { if (h.f === f) mine.set(h.ui, id); });
  f.units.forEach((u, ui) => { if (u.type !== '') said.push(mine.has(ui) ? tf('fp.deck.at', ui + 1, mine.get(ui)) : tf('fp.deck.noSpot', ui + 1)); });
  const out = [mine.size ? tf('fp.deck.order', said.join(', ')) : t('fp.deck.dcs'), t('fp.deck.wp1')];
  if (ty.indexOf('Mi-24P') >= 0 && SHIPS.mi24.one.indexOf(s.id) >= 0 && S.flights.filter(g => fpShipOf(g) === s).reduce((c, g) => c + g.units.filter(u => u.type === 'Mi-24P').length, 0) > 1) out.push(t('fp.deck.mi24.one'));
  return out.concat(fpDeckWhy(s, ty)).join(' ');
}
// Le navire s'en va (un aérodrome, « Aucune », un départ au sol repris) : la case aussi
function fpDropShip(f) { delete f.ship; delete f.shipBack; }
// Choisir un navire : la base et les places s'en vont, le départ passe sur le pont (à froid depuis l'air ou le sol). La route ne bouge pas, ni au Route Planner.
function fpSetShip(f, id) {
  const s = fpShip(id);
  if (!s || fpShipOf(f) === s) return;
  if (f.ship === undefined) delete f.shipBack;
  f.ship = s.id; f.base = null; f.baseTh = '';
  f.units.forEach(u => { u.stand = null; });
  if (f.start !== 'parkingHot' && f.start !== 'parking') f.start = 'parking';
  delete f.depFrom;
  if (f.route) routeChanged(); else refreshAll();
}
// Le filtre par sorte de base de la liste n'est pas gardé d'une ouverture à l'autre : le geste qui l'ouvre le remet à « tout », avant que la liste au thème se dessine (écoute en capture)
function fpFilterReset(e) {
  if (e.type === 'keydown' && ['Enter', ' ', 'ArrowDown', 'ArrowUp'].indexOf(e.key) < 0) return;
  const tr = e.target && e.target.closest ? e.target.closest('.tbm-trigger') : null, sel = tr && tr.nextElementSibling;
  const m = sel && sel.getAttribute('data-k') === 'fbase' ? TBM.map.get(sel) : null;
  if (m && !m.panel) m.cat = '';
}
// « Base de départ » : un navire (« ship:<type> »), ou une base, ou « Aucune »
function fpChooseBase(f, v) { if (v.indexOf('ship:') === 0) fpSetShip(f, v.slice(5)); else fpSetBase(f, v); }
function fpSetBack(f, on) { if (on) delete f.shipBack; else f.shipBack = false; refreshAll(); }
// Un groupe lu : ship et shipBack ne valent que sans base et pour un navire connu ; illisible, inconnu ou sans navire, c'est comme absent. start : le départ lu (« à froid » par défaut)
function fpRestoreShip(nf, start) {
  if (nf.base !== null || !fpShip(nf.ship)) { delete nf.ship; delete nf.shipBack; return; }
  nf.start = start === 'parkingHot' ? 'parkingHot' : 'parking';
  if (nf.shipBack !== false) delete nf.shipBack;
}
// Ce que le paquet porte d'un départ d'un navire : pas d'aérodrome, pas de places d'aérodrome, et ship { type, name (en anglais), back }
function fpShipDeparture(f) {
  const s = fpShipOf(f);
  return { start: fpStartOf(f), airdromeId: null, airdrome: null, x: null, y: null, stands: [], ship: { type: s.id, name: s.en, back: f.shipBack !== false } };
}
// Reprendre le navire d'un vol d'un paquet : un navire inconnu, ou un départ qui n'est pas sur le pont, laisse au groupe son départ
function fpCarryShip(g, d) {
  const s = fpShip(d.ship.type);
  if (!s || (d.start !== 'parking' && d.start !== 'parkingHot')) return;
  g.units.forEach(u => { u.stand = null; });
  g.ship = s.id; g.base = null; g.baseTh = ''; g.start = d.start; delete g.depFrom;
  if (d.ship.back === false) g.shipBack = false; else delete g.shipBack;
}

// Importer un paquet : le départ et les places que ses vols portent passent aux groupes que l'import commun vient d'écrire (lus d'après le théâtre du paquet ; ce qui ne s'y trouve pas est laissé aux défauts)
function fpCarryDepartures(flights, src, pkg) {
  if (!Array.isArray(pkg.flights)) return;
  const known = has(PARKINGS.theatres, src.theatre), T = known ? fpTheatre(src.theatre) : null, raws = pkg.flights.filter(isObj), used = new Set(), side = c => (c === 'red' || c === 'blue' ? c : '');
  src.rows.filter(r => r.managed).forEach(row => {
    const raw = raws.find(r => r.groupName === row.name && (!row.units.length || (Array.isArray(r.units) && r.units.indexOf(row.units[0]) >= 0)));
    const bare = src.bare ? src.bare.get(row) : undefined;       // un vol sans route : le groupe que l'import vient de créer pour lui, et lui seul
    const id = src.ids ? src.ids.get(row) : bare;       // src.ids (la mission d'HQ) : le groupe que l'import vient d'écrire pour ce vol
    const g = flights.find(x => (id !== undefined ? x.fcId === id : x.name === row.name.trim() && side(x.coalition) === side(row.coalition)) && !used.has(x.fcId));       // le nom et le camp : deux groupes de même nom et de camps différents ne s'échangent pas leur départ
    if (!raw || !g || !isObj(raw.departure)) return;
    if (isObj(raw.departure.ship)) { used.add(g.fcId); fpCarryShip(g, raw.departure); return; }       // un navire ne dépend d'aucun théâtre
    if (!known || bare !== undefined) return;       // sans route, un aérodrome ou le sol ne suivent pas
    used.add(g.fcId);
    const d = raw.departure, b = Number.isInteger(d.airdromeId) && has(T.byId, d.airdromeId) && (d.start === 'parking' || d.start === 'parkingHot') ? T.byId[d.airdromeId] : null;
    if (b) {
      if (g.base !== b.id || g.baseTh !== src.theatre) g.units.forEach(u => { u.stand = null; });       // un groupe complété qui change de base laisse ses places d'avant
      if (g.ship !== undefined) fpDropShip(g);
      g.base = b.id; g.baseTh = src.theatre; g.start = d.start; delete g.depFrom;
      row.units.forEach((ru, k) => { const st = isObj(ru) && isObj(ru.stand) ? ru.stand : null; if (g.units[k] && st && Number.isInteger(st.parking) && has(b.byN, st.parking)) g.units[k].stand = st.parking; });
    } else if (d.start === 'ground') {       // au sol : sans base ni places (sinon restoreFlight rendrait le groupe « sur la place »)
      if (g.ship !== undefined) fpDropShip(g);
      g.base = null; g.baseTh = ''; g.units.forEach(u => { u.stand = null; }); g.start = 'ground'; delete g.depFrom;
    }       // « en vol » ou sans départ : le groupe garde le sien
  });
}

// ----- Le départ d'un vol de la mission d'HQ -----
// L'empreinte lisible du départ d'un groupe : le nom et le camp (comme HQ retrouve le vol), puis base ou navire, départ, case du retour, nombre d'unités et, sur un aérodrome, la place de chaque unité
// dans l'ordre ; '' : en vol, le groupe n'a pas de départ
function fpDepPrint(f) {
  const s = fpShipOf(f), b = fpBaseOf(f), start = fpStartOf(f), n = 'units ' + f.units.length;
  const print = dep => [gsNameKey(f.name), gsSide(f.coalition)].concat(dep).join(' · ');
  if (s) return print(['ship ' + s.id, start, f.shipBack === false ? 'no return' : 'return', n]);
  if (b) return print(['base ' + rTh() + ' ' + b.id, start, n, 'stands ' + f.units.map(u => { const p = fpStandOf(f, u); return p ? p.n : '-'; }).join(' ')]);
  return start === 'ground' ? print([start, n]) : '';
}
// depMission (l'empreinte du départ repris de la mission) vaut tant que le départ du groupe la redonne : y revenir la rend
function fpMissionKept(f) { return typeof f.depMission === 'string' && f.depMission !== '' && fpDepPrint(f) === f.depMission; }
// Le départ d'un vol de la mission (depart, le point 1 de sa route), tel que fpCarryDepartures le lit d'un paquet : { dep } ; { why } : non repris, à dire ; {} : en vol
function fpMissionDeparture(row, T) {
  const d = isObj(row.depart) ? row.depart : {}, how = d.how;
  if (how === 'ground' || how === 'groundHot') return { dep: { start: 'ground' } };
  if (how !== 'cold' && how !== 'hot' && how !== 'runway') return {};
  const keys = routeKeys(row.points), p1 = row.points[keys[0]] || {}, last = row.points[keys[keys.length - 1]] || {};
  const field = Number.isInteger(p1.airdromeId), b = field && T && has(T.byId, p1.airdromeId) ? T.byId[p1.airdromeId] : null;
  const why = { why: t(field ? 'fp.mis.field' : 'fp.mis.pad') };
  if (how === 'runway') {
    const name = typeof d.name === 'string' && d.name !== '' ? d.name : (b ? b.name : '');
    return name ? { why: tf('fp.mis.runway', name) } : why;
  }
  const start = how === 'hot' ? 'parkingHot' : 'parking';
  if (d.deck) {
    const s = fpShip(d.ship);
    if (!s) return { why: t('fp.mis.pad') };
    // « Retour sur le navire » : le dernier point est un atterrissage lié au même navire que le point 1
    const ids = [p1.helipadId, p1.linkUnit].filter(x => x !== undefined && x !== null);
    const back = keys.length > 1 && (last.type === 'Land' || last.type === 'LandingReFuAr') && [last.helipadId, last.linkUnit].some(x => ids.indexOf(x) >= 0);
    return { dep: { start: start, ship: { type: s.id, back: back } } };
  }
  return b ? { dep: { start: start, airdromeId: b.id } } : why;
}
// Le groupe revient à l'état d'un groupe sans départ
function fpClearDeparture(g) {
  fpDropShip(g);
  g.base = null; g.baseTh = ''; g.start = 'air'; g.units.forEach(u => { u.stand = null; }); delete g.depFrom;
}
// Les groupes de la fiche dont le départ, repris de la mission, n'a pas été touché (leurs fcId) : lus avant que l'import écrive la route
function fpKeptIds() {
  const g = gsRead();
  return new Set((g ? g.flights : []).map(restoreFlight).filter(f => f && fpMissionKept(f)).map(f => f.fcId));
}
// Les groupes dont la route vient de la mission d'HQ (routed : fcId → son vol) prennent le départ de ce vol et en gardent l'empreinte. La mission n'en donne pas à reprendre : un groupe de kept
// (repris et non touché) perd le sien, un départ choisi ou retouché reste. Rend ce qu'il y a à dire
function fpCarryMission(th, routed, kept) {
  const T = has(PARKINGS.theatres, th) ? fpTheatre(th) : null, said = [];
  routed.forEach((row, id) => {
    const fi = S.flights.findIndex(x => x.fcId === id), g = S.flights[fi];
    if (!g || !row.managed) return;
    const m = fpMissionDeparture(row, T);
    if (!m.dep) {
      if (kept.has(id)) fpClearDeparture(g);       // il suit la mission, qui n'en donne plus
      // « HQ l'appliquera » seulement pour une base ou un navire : HQ n'applique jamais « au sol » à un vol déjà dans la mission, il y garde le sien
      if (m.why) said.push(tf(fpShipOf(g) || fpBaseOf(g) ? 'fp.mis.own' : 'fp.mis.other', flightLabel(g, fi), m.why));
      return;
    }
    if (m.dep.airdromeId !== undefined) g.units.forEach(u => { u.stand = null; });       // les places sont celles de la mission, aucune d'avant
    const units = row.units.map(u => ({ stand: Number.isInteger(u.parking) ? { parking: u.parking } : null }));
    const one = { name: row.name, coalition: row.coalition, managed: true, units: units };
    fpCarryDepartures([g], { theatre: th, rows: [one], ids: new Map([[one, id]]) }, { flights: [{ groupName: one.name, units: units, departure: m.dep }] });
    g.depMission = fpDepPrint(g);
  });
  return said;
}

// ----- La base de départ et le premier point de la route vont ensemble -----
// Le premier point de la route fait foi. La route suit le FC (fpRouteToBase) : choisir une base y pose ce point. Le FC suit la route (fpFollow) : un groupe dont le départ a bougé porte depFrom (gsDepMark, bloc
// des groupes) ; posé sur un autre aérodrome, il en prend la base ; loin de tout, il n'a plus de base et part au sol. Sans marque, rien ne bouge : un travail d'avant qui se contredit est seulement signalé (fpGapOf).
const fpFields = () => fpTheatre(rTh()).list.filter(b => b.st.length);       // les bases qui ont des places
const fpBaseId = f => (Number.isInteger(f.base) ? f.base : null);
// Un groupe marqué : la marque part ; si sa base change, rend ce qu'il y a à en dire { id, was, now (la base d'avant et la nouvelle), text }, sinon null
function fpFollow(f, fi) {
  if (!has(f, 'depFrom')) return null;
  const from = f.depFrom, p = fpP1(f), was = fpBaseId(f);
  delete f.depFrom;
  if (f.ship !== undefined) return null;       // un départ d'un navire ne suit pas la route : la marque part, rien ne se dit
  if (!p) return null;
  const b = fpBaseOf(f), list = fpFields();
  // d'où vient le départ : de la base du groupe s'il en était à 3 000 m au plus, sinon de l'aérodrome le plus proche de lui
  const o = b && from && Math.hypot(b.x - from.x, b.y - from.y) <= GS_AF_REACH_M ? b : gsAirfield(list, from);
  const to = gsDepField(list, p, o);
  if (to === o || to === b) return null;       // le même aérodrome (un voisin ne l'emporte que si le départ est posé dessus), ou rien à changer
  f.units.forEach(u => { u.stand = null; });
  if (to) {       // la règle de fpSetBase
    f.base = to.id; f.baseTh = rTh();
    if (f.start === 'air' || f.start === 'ground') f.start = 'parking';
  } else { f.base = null; f.baseTh = ''; f.start = 'ground'; }
  return { id: f.fcId, was: was, now: fpBaseId(f), text: to ? tf('fp.follow.base', flightLabel(f, fi), to.name) : tf('fp.follow.none', flightLabel(f, fi)) };
}
// Tous les groupes marqués, sauf pendant le bandeau de théâtre (la marque attend). null : aucun groupe marqué, rien à écrire ; sinon ce qu'il y a à en dire ([] : aucune base n'a changé)
function fpFollowAll() {
  if (tcConflict() || !S.flights.some(f => has(f, 'depFrom'))) return null;
  return S.flights.map(fpFollow).filter(Boolean);
}
// Le même, sur un écran déjà là : il se redessine et la fiche s'écrit. Rend ce qu'il y a à dire
function fpFollowNow() {
  const said = fpFollowAll();
  if (said === null) return [];
  routeChanged();
  return said;
}

// ----- Ce qui se dit d'un passage : les reprises de route et les bases suivies, en un seul message -----
// Rien ne se dit dans un écran que personne ne voit : un onglet en arrière-plan, ou un cadre que le shell cache (sa visibilityState reste « visible »). Ce qui attend est gardé par groupe, le dernier l'emporte,
// et se dit au réaffichage ; un groupe retiré entre-temps, ou revenu à la base d'avant, ne dit rien.
const FPS = { routes: new Map(), bases: new Map() };       // fcId → ce qu'il reste à dire du groupe
const fpUnseen = () => document.visibilityState === 'hidden' || (!!window.frameElement && !window.frameElement.getClientRects().length);
const fpTaken = (f, fi, name) => ({ id: f.fcId, name: name.trim() !== '' ? name : t('route.unnamed'), label: flightLabel(f, fi) });       // un groupe dont la route a été reprise
function fpSay(routes, bases) {
  if (GS_FAILED) return;       // la fiche n'a pas pu s'écrire : le message d'échec reste seul
  routes.forEach(x => FPS.routes.set(x.id, x));
  bases.forEach(x => { const before = FPS.bases.get(x.id); FPS.bases.set(x.id, before ? Object.assign({}, x, { was: before.was }) : x); });
  if (fpUnseen()) return;
  const here = id => S.flights.filter(f => f.fcId === id)[0];
  const r = Array.from(FPS.routes.values()).filter(x => here(x.id));
  const b = Array.from(FPS.bases.values()).filter(x => { const f = here(x.id); return f && x.now !== x.was && fpBaseId(f) === x.now; });
  FPS.routes.clear(); FPS.bases.clear();
  const taken = !r.length ? '' : r.length === 1 ? tf('route.toast.one', r[0].name, r[0].label) : tf('route.toast.many', r.map(x => x.label).join(', '));
  const text = [taken].concat(b.map(x => x.text)).filter(Boolean).join(' · ');
  if (text) showToast(text, b.length ? 6000 : 4500);
}
function mpOnShow() { fpSay([], []); }       // le shell l'appelle à chaque réaffichage du cadre

// La route suit le FC : le premier point de la route du groupe est posé sur sa base, sous son nom. Une route du Route Planner y est écrite (les autres groupes qui la suivent prennent la base par la marque) ;
// sans lien, ou quand la route liée ne peut pas s'écrire (absente du jeu, d'un autre théâtre, moins de deux points lisibles), c'est la copie du groupe qui change (le lien reste), et le point redevient un point de passage.
// Sans route : rien.
function fpRouteToBase(f) {
  const b = fpBaseOf(f);
  if (!b || !f.route) return;
  const th = rTh();
  let rt = null;
  if (f.routeLink) {
    commitNow();       // ce que l'écran a en attente s'écrit d'abord
    rt = rpRead().routes.filter(r => r.rid === f.routeLink.rid && r.theatre === th && r.points.length >= 2)[0] || null;
  }
  if (!rt) {
    if (!fpP1(f)) return;
    const pts = clone(f.route.points), p = pts[routeKeys(pts)[0]];
    Object.assign(p, { x: b.x, y: b.y, name: b.name, type: 'Turning Point', action: 'Turning Point' });
    delete p.airdromeId; delete p.helipadId; delete p.linkUnit;
    f.route = gsRouteCopy(pts, f.route.missionDate, f.route.times);
    routeChanged();
    return;
  }
  const rid = rt.rid;
  const ll = dcsToLl(th, b.x, b.y), r7 = v => Math.round(v * 1e7) / 1e7;       // l'arrondi du Route Planner
  const done = rwUpdateRoute(rid, route => {
    const p = route.points.filter(q => rwObj(q) && rwValidCoord(q.lat, q.lon))[0];
    if (!p) return false;
    p.lat = r7(ll.lat); p.lon = r7(ll.lon); p.name = b.name;
  });
  if (!done.ok) { if (done.why === 'full') gsOnSaveFail(); return; }
  gsPull({ own: rid });
}
// L'écart entre la base et le premier point de la route, au-delà de 3 000 m : les deux textes de la ligne sous la base, ou null
function fpGapOf(f) {
  const b = fpBaseOf(f), p = fpP1(f), d = b && p ? Math.hypot(b.x - p.x, b.y - p.y) : 0;
  if (d <= GS_AF_REACH_M) return null;
  const name = str(p.name).replace(/\s+/g, ' ').trim() || 'Point 1';
  return { text: tf('fp.gap', name, fmtDist(d / 1000 / NAV_NM_KM) + ' ' + udLabel()), go: tf('fp.gap.go', b.name) };
}
function fpGapHtml(f) {
  const g = fpGapOf(f);
  return `<div class="fp-gap"${g ? '' : ' hidden'}><p class="ui-note">${esc(g ? g.text : '')}</p><button type="button" class="ui-btn fp-btn" data-act="fp-gap">${esc(g ? g.go : '')}</button></div>`;
}

// ----- Le plan d'une base -----
// Une fenêtre : le plan de DCS Airfield Charts dessous (servi par l'hôte de la suite, contrat dcs-plans-v1 : PUBLIC_TILES + « plans/<théâtre>/index.json » et les plans à côté), les places dessus ; une place se touche pour la prendre.
// Le plan est lu une fois par session (un échec n'est pas retenu), filtré (aucun texte, aucun lien, aucun script) et posé sous les places ; sans plan, les places seules.
const FP_PLANS = PUBLIC_TILES + 'plans/', FP_PLANS_FORMAT = 'dcs-plans-v1';
const FP_WHEEL = 1.15, FP_TAP = 6, FP_HIT = 22, FP_KMAX = 12, FP_FIT_MAX = 6, FP_NEAR = 330, FP_SVG_MAX = 3000000, FP_NODES_MAX = 60000;
const FP_OK_EL = ['svg', 'g', 'path', 'polygon', 'polyline', 'rect', 'circle', 'line'];
const FP_OK_AT = ['d', 'points', 'x', 'y', 'width', 'height', 'cx', 'cy', 'r', 'rx', 'ry', 'x1', 'y1', 'x2', 'y2', 'fill', 'stroke', 'stroke-width', 'fill-rule', 'opacity', 'transform'];
const FP_INK = '#2b2a22', FP_RED = '#a8382c', FP_DIM = '#6f6955', FP_PAPER = '#e7dcc1';
const FP_NS = 'http://www.w3.org/2000/svg';
function fpPlanIndex(th) {
  if (FP.idx.has(th)) return FP.idx.get(th);
  let p;
  try {
    p = fetch(FP_PLANS + encodeURIComponent(th) + '/index.json', { cache: 'no-cache' })
      .then(r => { if (!r.ok) throw new Error('http'); return r.json(); })
      .then(j => { if (!isObj(j) || j.format !== FP_PLANS_FORMAT || !isObj(j.plans)) throw new Error('format'); return j; });
  } catch (e) { p = Promise.reject(e); }
  FP.idx.set(th, p);
  p.catch(() => { if (FP.idx.get(th) === p) FP.idx.delete(th); });
  return p;
}
// Le SVG lu, ne gardant que les formes et les attributs de dessin : un <g> neuf, ou null
function fpCleanSvg(text) {
  if (typeof text !== 'string' || text.length > FP_SVG_MAX) return null;
  let doc;
  try { doc = new DOMParser().parseFromString(text, 'image/svg+xml'); } catch (e) { return null; }
  const root = doc.documentElement;
  if (!root || root.localName !== 'svg' || root.namespaceURI !== FP_NS || doc.getElementsByTagName('parsererror').length) return null;
  const g = document.createElementNS(FP_NS, 'g');
  let n = 0;
  const walk = (src, dst) => {
    Array.prototype.forEach.call(src.children, c => {
      if (c.namespaceURI !== FP_NS || FP_OK_EL.indexOf(c.localName) < 0 || ++n > FP_NODES_MAX) return;
      const e = document.createElementNS(FP_NS, c.localName);
      Array.prototype.forEach.call(c.attributes, a => { if (a.namespaceURI === null && FP_OK_AT.indexOf(a.name) >= 0 && !/url\s*\(|javascript:|[<>]/i.test(a.value)) e.setAttribute(a.name, a.value); });
      dst.appendChild(e);
      walk(c, e);
    });
  };
  walk(root, g);
  return g.firstChild ? g : null;
}
// Le plan d'une base : { g, S, OX, OY } ou null (pas d'index, pas d'entrée, une erreur : les points seuls)
function fpPlanFor(th, baseId) {
  return fpPlanIndex(th).then(idx => {
    const e = has(idx.plans, String(baseId)) ? idx.plans[String(baseId)] : null;
    if (!isObj(e) || typeof e.fichier !== 'string' || !/^[\w.\-]+\.svg$/.test(e.fichier) || !isNum(e.S) || e.S <= 0 || !isNum(e.OX) || !isNum(e.OY)) return null;
    const url = FP_PLANS + encodeURIComponent(th) + '/' + e.fichier;
    if (!FP.svg.has(url)) {
      const p = fetch(url).then(r => { if (!r.ok) throw new Error('http'); return r.text(); }).then(x => { const g = fpCleanSvg(x); if (!g) throw new Error('svg'); return g; });
      FP.svg.set(url, p);
      p.catch(() => { if (FP.svg.get(url) === p) FP.svg.delete(url); });
    }
    return FP.svg.get(url).then(g => ({ g: g.cloneNode(true), S: e.S, OX: e.OX, OY: e.OY }));
  }).catch(() => null);
}
// Le repère du plan : E = y (est), D = −x (sud), en mètres du jeu ; le nord est en haut. Un point (E, D) tombe à l'écran en (mx + (E − cE)·k, my + (D − cD)·k), k en pixels par mètre.
function fpPlanFit(PL, pts) {
  const es = pts.map(p => p.y), ds = pts.map(p => -p.x);
  const e0 = Math.min.apply(null, es), e1 = Math.max.apply(null, es), d0 = Math.min.apply(null, ds), d1 = Math.max.apply(null, ds);
  const aw = PL.W - 30 - 2 * PL.pad, ah = PL.H - 40 - 2 * PL.pad - 26;
  PL.k = Math.min(aw / Math.max(e1 - e0, 1), ah / Math.max(d1 - d0, 1), FP_FIT_MAX);
  PL.cE = (e0 + e1) / 2; PL.cD = (d0 + d1) / 2;
  fpPlanClamp(PL);
}
function fpPlanClamp(PL) {
  PL.k = Math.max(PL.kMin, Math.min(Math.max(FP_KMAX, PL.kAll), PL.k));
  PL.cE = Math.max(PL.bb[0] - 150, Math.min(PL.bb[1] + 150, PL.cE));
  PL.cD = Math.max(PL.bb[2] - 150, Math.min(PL.bb[3] + 150, PL.cD));
}
function fpPlanView(PL, mode) {
  const b = PL.b, cur = PL.cur;
  PL.mode = mode;
  if (mode === 'mine' && cur) fpPlanFit(PL, b.st.filter(s => Math.hypot(s.x - cur.x, s.y - cur.y) < FP_NEAR));
  else { PL.mode = 'all'; fpPlanFit(PL, PL.deck ? PL.frame : b.st); }
}
// Le cadre de ce qui est à voir (« Tout ») : les places d'une base, le contour du pont d'un navire ; il borne aussi le zoom et le déplacement
function fpPlanFrame0(PL) {
  const pts = PL.deck ? PL.frame : PL.b.st, es = pts.map(p => p.y), ds = pts.map(p => -p.x);
  PL.bb = [Math.min.apply(null, es), Math.max.apply(null, es), Math.min.apply(null, ds), Math.max.apply(null, ds)];
  PL.kMin = 0.1; PL.kAll = 1;
  fpPlanFit(PL, pts);
  PL.kAll = PL.k; PL.kMin = PL.k * 0.6;
}
function fpPlanZoomAt(PL, sx, sy, ratio) {
  const E = PL.cE + (sx - PL.mx) / PL.k, D = PL.cD + (sy - PL.my) / PL.k;
  PL.k = Math.max(PL.kMin, Math.min(Math.max(FP_KMAX, PL.kAll), PL.k * ratio));
  PL.cE = E - (sx - PL.mx) / PL.k; PL.cD = D - (sy - PL.my) / PL.k;
  PL.mode = 'free';
  fpPlanClamp(PL);
}
function fpPlanSize(PL) {
  const wrap = PL.el.querySelector('.fp-map');
  PL.W = Math.max(240, Math.round(wrap.clientWidth || 360));
  PL.H = Math.max(260, Math.min(PL.W < 600 ? 470 : 500, window.innerHeight - 380));
  PL.pad = PL.W < 600 ? 24 : 40;
  PL.mx = 30 + (PL.W - 30) / 2; PL.my = 40 + (PL.H - 40) / 2;
  if (PL.deck) fpDeckSize(PL);
}
const fpNum = (v, d) => String(Math.round(v * Math.pow(10, d)) / Math.pow(10, d));
// Les boutons du plan : la vue courante est appuyée, « Ma place » demande une place, « Prendre » une place touchée (le plan d'un pont se consulte : ni l'un ni l'autre)
function fpPlanBtns(PL) {
  PL.el.querySelectorAll('.fp-zoom [data-z="all"], .fp-zoom [data-z="mine"]').forEach(b => b.setAttribute('aria-pressed', String(PL.mode === b.getAttribute('data-z'))));
  const mine = PL.el.querySelector('.fp-zoom [data-z="mine"]');
  if (mine) mine.disabled = !PL.cur;
  if (PL.deck) return;
  const sel = PL.pick !== null ? PL.b.byN[PL.pick] : PL.cur, take = PL.el.querySelector('.fp-take');
  take.textContent = sel ? tf('fp.take', sel.id) : t('fp.take.none');
  take.disabled = PL.pick === null;
}
function fpPlanDraw() {
  const PL = FP.plan;
  if (!PL) return;
  if (PL.deck) { fpDeckPlanDraw(PL); return; }
  const { W, H, k } = PL, sx = s => PL.mx + (s.y - PL.cE) * k, sy = s => PL.my + (-s.x - PL.cD) * k;
  const svg = PL.svg;
  svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H); svg.setAttribute('height', String(H));
  if (PL.chart) {
    const a = k / PL.chart.S;
    PL.chartG.setAttribute('transform', 'matrix(' + fpNum(a, 6) + ',0,0,' + fpNum(a, 6) + ',' + fpNum(PL.mx - (PL.chart.OX / PL.chart.S + PL.cE) * k, 4) + ',' + fpNum(PL.my - (PL.chart.OY / PL.chart.S + PL.cD) * k, 4) + ')');
  }
  const taken = PL.taken, mark = PL.pick !== null ? PL.pick : (PL.cur ? PL.cur.n : null), big = k > 1.5, R = big ? 1.6 : 1;
  const inView = (x, y) => x > 4 && x < W - 4 && y > 34 && y < H - 4;
  const others = {};
  PL.f.units.forEach((v, vi) => { const s = v === PL.u ? null : fpStandOf(PL.f, v); if (s) others[s.n] = vi + 1; });
  const boxes = [], pts = [];
  boxes.push([6, 8, 220, 32]);
  const lbl = (x, y, txt, fs, col) => {
    const w = txt.length * fs * 0.62, h = fs;
    const tries = [[9, -6], [9, h + 2], [-9 - w, -6], [-9 - w, h + 2], [-w / 2, -12], [-w / 2, h + 12]];
    for (let i = 0; i < tries.length; i++) {
      const d = tries[i], b = [x + d[0], y + d[1] - h, x + d[0] + w, y + d[1]];
      if (b[0] > 2 && b[2] < W - 4 && b[1] > 34 && b[3] < H - 4 && !boxes.some(o => b[0] < o[2] && b[2] > o[0] && b[1] < o[3] && b[3] > o[1])) { boxes.push(b); return '<text x="' + fpNum(x + d[0], 1) + '" y="' + fpNum(y + d[1], 1) + '" font-size="' + fs + '" fill="' + col + '">' + esc(txt) + '</text>'; }
    }
    return '';
  };
  // les places : rouge (cette unité), noire numérotée (une autre unité du vol), claire touchable (libre et compatible), grise (incompatible ou prise)
  const view = PL.b.st.map(s => {
    const x = sx(s), y = sy(s);
    let kind = 'no';
    if (s.n === mark) kind = 'cur';
    else if (has(others, s.n)) kind = 'unit';
    else if (fpFits(s, PL.u.type) && !taken.has(s.n)) kind = 'free';
    return { s: s, x: x, y: y, kind: kind };
  }).filter(v => inView(v.x, v.y));
  view.forEach(v => boxes.push([v.x - 7 * R, v.y - 7 * R, v.x + 7 * R, v.y + 7 * R]));
  let marks = '', labels = '';
  ['cur', 'unit', 'free', 'no'].forEach(kd => view.filter(v => v.kind === kd).forEach(v => {
    if (kd === 'cur') labels += lbl(v.x + 6 * R, v.y, tf('fp.place.by', v.s.id, PL.ui + 1), 16, FP_RED);
    else if (kd === 'unit') labels += lbl(v.x + 3 * R, v.y, v.s.id, 13, FP_INK);
    else if (kd === 'free') labels += lbl(v.x + 2 * R, v.y, v.s.id, big ? 13 : 12, FP_INK);
    else if (big) labels += lbl(v.x, v.y, v.s.id, 12, FP_DIM);
  }));
  ['no', 'free', 'unit', 'cur'].forEach(kd => view.filter(v => v.kind === kd).forEach(v => {
    const a = 'data-n="' + v.s.n + '" data-id="' + esc(v.s.id) + '" data-kind="' + kd + '"', cx = fpNum(v.x, 2), cy = fpNum(v.y, 2);
    if (kd === 'no') marks += '<g class="fp-st" ' + a + '><circle cx="' + cx + '" cy="' + cy + '" r="' + (4 * R) + '" fill="none" stroke="' + FP_DIM + '" stroke-width="1.2"/></g>';
    else if (kd === 'free') { marks += '<g class="fp-st" ' + a + ' style="cursor:pointer"><circle class="fp-hit" cx="' + cx + '" cy="' + cy + '" r="' + FP_HIT + '" fill="transparent"/><circle cx="' + cx + '" cy="' + cy + '" r="' + (5.5 * R) + '" fill="' + FP_PAPER + '" stroke="' + FP_INK + '" stroke-width="2"/></g>'; pts.push({ n: v.s.n, x: v.x, y: v.y }); }
    else if (kd === 'unit') marks += '<g class="fp-st" ' + a + '><circle cx="' + cx + '" cy="' + cy + '" r="' + (9 * R) + '" fill="' + FP_INK + '"/><text x="' + cx + '" y="' + fpNum(v.y + 4 * R, 1) + '" font-size="' + fpNum(11 * R, 1) + '" fill="' + FP_PAPER + '" text-anchor="middle">' + others[v.s.n] + '</text></g>';
    else { marks += '<g class="fp-st" ' + a + '><circle cx="' + cx + '" cy="' + cy + '" r="' + (13 * R) + '" fill="' + FP_RED + '" fill-opacity=".18" stroke="' + FP_RED + '" stroke-width="2.4"/><circle cx="' + cx + '" cy="' + cy + '" r="' + (6.5 * R) + '" fill="' + FP_RED + '"/></g>'; }
  }));
  PL.hits = pts;
  const steps = [5, 10, 20, 50, 100, 200, 500, 1000, 2000], sc = steps.filter(m => m * k >= 50).concat([2000])[0], msc = sc * k;
  const head = tf('fp.plan.head', PL.b.name, PL.b.st.length).toUpperCase();
  PL.over.innerHTML = '<rect x="6" y="8" width="' + fpNum(Math.min(W - 12, head.length * 8.4 + 16), 1) + '" height="24" fill="' + FP_PAPER + '" opacity=".92"/><rect x="10" y="' + (H - 34) + '" width="' + fpNum(msc + 64, 1) + '" height="26" fill="' + FP_PAPER + '" opacity=".92"/>'
    + '<text x="14" y="24" font-size="13" fill="' + FP_INK + '">' + esc(head) + '</text>'
    + '<g transform="translate(26,44)"><line x1="0" y1="34" x2="0" y2="2" stroke="' + FP_INK + '" stroke-width="1.5"/><path d="M-5,10 L0,0 L5,10" fill="none" stroke="' + FP_INK + '" stroke-width="1.5"/><text x="0" y="52" font-size="13" text-anchor="middle" fill="' + FP_INK + '">N</text></g>'
    + marks + labels
    + fpScaleSvg(H, sc, msc);
  fpPlanBtns(PL);
}
// La barre d'échelle, en bas à gauche : sc mètres, msc pixels
function fpScaleSvg(H, sc, msc) {
  return '<g class="fp-scale" transform="translate(14,' + (H - 16) + ')"><line x1="0" y1="0" x2="' + fpNum(msc, 1) + '" y2="0" stroke="' + FP_INK + '" stroke-width="2"/><line x1="0" y1="-5" x2="0" y2="0" stroke="' + FP_INK + '"/><line x1="' + fpNum(msc, 1) + '" y1="-5" x2="' + fpNum(msc, 1) + '" y2="0" stroke="' + FP_INK + '"/><text x="' + fpNum(msc + 8, 1) + '" y="4" font-size="12" fill="' + FP_INK + '">' + sc + ' m</text></g>';
}
function fpPlanFrame() { const PL = FP.plan; if (!PL || PL.raf) return; PL.raf = requestAnimationFrame(() => { if (FP.plan === PL) { PL.raf = 0; fpPlanDraw(); } }); }
function fpPlanOpen(fi, ui) {       // un aérodrome : la place de l'unité ui ; un pont : le groupe entier, sans unité à choisir (même sans type)
  const f = S.flights[fi], deck = f ? fpShipOf(f) : null, u = f && !deck ? f.units[ui] : null, b = deck ? (deck.plan ? fpDeckBase(deck) : null) : (f && fpBaseOf(f));
  if (!b || (!deck && (!u || u.type === '')) || !b.st.length) return;
  fpPlanClose();
  const cur = deck ? null : fpStandOf(f, u), opener = document.activeElement;
  const el = document.createElement('div');
  el.className = 'ui-modal'; el.id = 'fp-plan'; el.setAttribute('role', 'dialog'); el.setAttribute('aria-modal', 'true'); el.setAttribute('aria-labelledby', 'fp-plan-title');
  const heliU = !deck && fpIsHeli(u.type), title = deck ? tf('fp.deck.title', b.name) : tf('fp.plan.title', b.name, ui + 1, gameAircraftName(u.type));
  const dot = inner => '<svg width="22" height="22" viewBox="-11 -11 22 22" aria-hidden="true">' + inner + '</svg>';
  const lg = (d, txt) => '<span>' + dot(d) + esc(txt) + '</span>';
  const taken = '<circle r="4" fill="none" stroke="' + FP_DIM + '" stroke-width="1.2"/><path d="M-3,-3 L3,3 M3,-3 L-3,3" stroke="' + FP_DIM + '" stroke-width="1.2"/>';
  const grey = '<circle r="4" fill="none" stroke="' + FP_DIM + '" stroke-width="1.2"/>';
  const free = '<circle r="5.5" fill="' + FP_PAPER + '" stroke="' + FP_INK + '" stroke-width="2"/>';
  const num = n => '<circle r="8" fill="' + FP_INK + '"/><text y="4" font-size="10" fill="' + FP_PAPER + '" text-anchor="middle">' + n + '</text>';
  let legend = '', help = t(deck ? 'fp.deck.hint' : 'fp.plan.hint');
  if (deck) {       // la légende ne dit que ce qui est sur le plan
    const shown = fpDeckMarks(f, deck);
    if (shown.none) help = fpDeckWhy(deck, flightTypes(f)).join(' ');       // aucune sorte en plein : la phrase d'aide dit pourquoi
    const marks = shown.marks, any = (kind, heli) => marks.some(m => m.kind === kind && (heli === undefined || m.p.h === heli));
    legend = (any('free') ? lg(free, t('fp.lg.next')) : '') + (any('unit') ? lg(num(1), t('fp.lg.units')) : '') + (any('no', false) ? lg(grey, t('fp.lg.plane')) : '') + (any('no', true) ? lg(grey, t('fp.lg.heli')) : '')
      + (any('taken') ? lg(taken, t('fp.lg.taken')) : '');
  } else {
    const anyOther = S.flights.some(g => g !== f && fpBaseOf(g) === b && g.units.some(v => fpStandOf(g, v)));
    legend = lg(free, t('fp.lg.free'))
      + lg('<circle r="9" fill="' + FP_RED + '" fill-opacity=".25" stroke="' + FP_RED + '" stroke-width="2"/><circle r="4.5" fill="' + FP_RED + '"/>', t('fp.lg.cur'))
      + lg(num(2), t('fp.lg.other'))
      + lg(grey, t(heliU ? 'fp.lg.no' : 'fp.lg.no.p'))       // les places que l'appareil ne prend pas
      + (anyOther ? lg(taken, t('fp.lg.taken')) : '');
  }
  el.innerHTML = '<div class="ui-backdrop"></div><div class="ui-panel ui-wide" role="document"><button type="button" class="ui-close" aria-label="' + esc(t('ui.close')) + '">×</button><h2 class="ui-title" id="fp-plan-title">' + esc(title) + '</h2>'
    + '<div class="fp-zoom"><button type="button" class="ui-btn" data-z="out" aria-label="' + esc(t('fp.plan.out')) + '">−</button><button type="button" class="ui-btn" data-z="in" aria-label="' + esc(t('fp.plan.in')) + '">+</button>'
    + '<button type="button" class="ui-btn" data-z="all" aria-pressed="false">' + esc(t('fp.plan.all')) + '</button>' + (deck ? '' : '<button type="button" class="ui-btn" data-z="mine" aria-pressed="false">' + esc(t('fp.plan.mine')) + '</button>') + '</div>'
    + '<div class="fp-map"><svg class="fp-svg" width="100%" role="img" aria-label="' + esc(title) + '" font-family="\'Roboto Mono\', monospace"><g class="fp-chart" opacity=".9"></g><g class="fp-over"></g></svg></div>'
    + '<div class="fp-legend">' + legend
    + '</div><p class="ui-note fp-help">' + esc(help) + '</p><p class="ui-note fp-credit" hidden></p>'
    + '<div class="ui-actions">' + (deck ? '<button type="button" class="ui-btn fp-cancel">' + esc(t('ui.close')) + '</button>'
      : '<button type="button" class="ui-btn fp-cancel">' + esc(t('ui.cancel')) + '</button><button type="button" class="ui-btn primary fp-take" disabled></button>') + '</div></div>';
  document.body.appendChild(el);
  const PL = FP.plan = { el: el, f: f, u: u, ui: ui, b: b, deck: deck, cur: cur, pick: null, taken: deck ? null : fpTakenBy(b, u), opener: opener, seq: 0, raf: 0, chart: null, chartG: el.querySelector('.fp-chart'), over: el.querySelector('.fp-over'), svg: el.querySelector('.fp-svg'),
    ptrs: new Map(), g: null, mode: 'all', k: 1, cE: 0, cD: 0, kAll: 1, kMin: 0.1, bb: [0, 0, 0, 0], hits: [], land: false, frame: [] };
  if (deck) PL.chartG.appendChild(fpDeckDraw(deck.plan));       // le pont vient de la table : rien à demander au réseau
  fpPlanSize(PL);
  fpPlanFrame0(PL);
  fpPlanView(PL, cur ? 'mine' : 'all');       // le plan d'un pont s'ouvre toujours en entier
  fpPlanDraw();
  fpPlanBind(PL);
  el.querySelector('.fp-cancel').focus({ preventScroll: true });
  if (deck) {
    const credit = el.querySelector('.fp-credit'), ty = f.units.map(v => v.type).filter(x => x !== '');
    credit.textContent = tf('fp.deck.credit', !ty.length || ty.some(fpIsHeli) ? 'Mi-24P' : (deck.plan.aircraft || 'Mi-24P')) + (fpDeckMarks(f, deck).dots.length ? ' ' + t('fp.deck.dots') : '');
    credit.hidden = false;
    return;
  }
  // le plan de Charts : demandé à l'ouverture ; les places seules tant qu'il n'est pas là, ou s'il ne vient pas
  const seq = ++FP.seqN;
  PL.seq = seq;
  fpPlanFor(rTh(), b.id).then(c => {
    if (FP.plan !== PL || PL.seq !== seq) return;
    const credit = PL.el.querySelector('.fp-credit');
    if (c) { PL.chart = c; PL.chartG.appendChild(c.g); credit.textContent = t('fp.plan.credit'); fpPlanDraw(); }
    else credit.textContent = t('fp.plan.nochart');
    credit.hidden = false;
  });
}
function fpPlanClose() {
  const PL = FP.plan;
  if (!PL) return;
  FP.plan = null;
  if (PL.raf) cancelAnimationFrame(PL.raf);
  window.removeEventListener('resize', PL.onResize);
  PL.el.remove();
  if (PL.opener && PL.opener.focus && PL.opener.isConnected && !PL.opener.disabled) { try { PL.opener.focus({ preventScroll: true }); } catch (e) { /* ignore */ } }
}
function fpPlanTake() {
  const PL = FP.plan;
  if (!PL || PL.pick === null) return;
  const f = PL.f, u = PL.u, b = PL.b, n = PL.pick;
  if (S.flights.indexOf(f) < 0 || f.units.indexOf(u) < 0 || fpBaseOf(f) !== b || fpTakenBy(b, u).has(n)) { fpPlanClose(); return; }
  fpPlanClose();
  u.stand = n;
  refreshAll();
}
function fpPlanBind(PL) {
  const el = PL.el, svg = PL.svg;
  const at = e => { const r = svg.getBoundingClientRect(); return { x: (e.clientX - r.left) * (PL.W / (r.width || PL.W)), y: (e.clientY - r.top) * (PL.H / (r.height || PL.H)) }; };
  el.querySelector('.ui-close').addEventListener('click', fpPlanClose);
  el.querySelector('.fp-cancel').addEventListener('click', fpPlanClose);
  el.querySelector('.ui-backdrop').addEventListener('click', fpPlanClose);
  const take = el.querySelector('.fp-take');
  if (take) take.addEventListener('click', fpPlanTake);
  el.querySelector('.fp-zoom').addEventListener('click', e => {
    const b = e.target.closest ? e.target.closest('[data-z]') : null;
    if (!b || b.disabled) return;
    const z = b.getAttribute('data-z');
    if (z === 'in') fpPlanZoomAt(PL, PL.mx, PL.my, 1.4); else if (z === 'out') fpPlanZoomAt(PL, PL.mx, PL.my, 1 / 1.4); else fpPlanView(PL, z);
    fpPlanDraw();
  });
  svg.addEventListener('wheel', e => {
    e.preventDefault();
    const p = at(e);
    fpPlanZoomAt(PL, p.x, p.y, e.deltaY < 0 ? FP_WHEEL : 1 / FP_WHEEL);
    fpPlanFrame();
  }, { passive: false });
  svg.addEventListener('pointerdown', e => {
    if (e.pointerType === 'mouse' && e.button !== 0) return;
    try { svg.setPointerCapture(e.pointerId); } catch (x) { /* ignore */ }
    const p = at(e);
    PL.ptrs.set(e.pointerId, p);
    PL.g = PL.ptrs.size === 1 ? { x0: p.x, y0: p.y, moved: false, target: e.target } : { moved: true };
    if (PL.ptrs.size === 2) { const q = Array.from(PL.ptrs.values()); PL.pinch = { d: Math.hypot(q[0].x - q[1].x, q[0].y - q[1].y), x: (q[0].x + q[1].x) / 2, y: (q[0].y + q[1].y) / 2 }; }
  });
  svg.addEventListener('pointermove', e => {
    if (!PL.ptrs.has(e.pointerId)) return;
    const p = at(e), old = PL.ptrs.get(e.pointerId);
    PL.ptrs.set(e.pointerId, p);
    if (PL.ptrs.size === 2 && PL.pinch) {
      const q = Array.from(PL.ptrs.values()), d = Math.hypot(q[0].x - q[1].x, q[0].y - q[1].y), mx = (q[0].x + q[1].x) / 2, my = (q[0].y + q[1].y) / 2;
      PL.cE -= (mx - PL.pinch.x) / PL.k; PL.cD -= (my - PL.pinch.y) / PL.k;
      if (PL.pinch.d > 0 && d > 0) fpPlanZoomAt(PL, mx, my, d / PL.pinch.d);
      PL.mode = 'free';
      PL.pinch = { d: d, x: mx, y: my };
      fpPlanClamp(PL); fpPlanFrame();
      return;
    }
    if (PL.ptrs.size !== 1 || !PL.g) return;
    if (!PL.g.moved && Math.hypot(p.x - PL.g.x0, p.y - PL.g.y0) <= FP_TAP) return;
    PL.g.moved = true;
    PL.cE -= (p.x - old.x) / PL.k; PL.cD -= (p.y - old.y) / PL.k;
    PL.mode = 'free';
    fpPlanClamp(PL); fpPlanFrame();
  });
  const up = e => {
    if (!PL.ptrs.has(e.pointerId)) return;
    const p = at(e), tap = PL.ptrs.size === 1 && PL.g && !PL.g.moved && e.type === 'pointerup';
    PL.ptrs.delete(e.pointerId);
    if (PL.ptrs.size < 2) PL.pinch = null;
    if (!PL.ptrs.size) PL.g = null;
    if (!tap) return;
    let best = null, bd = FP_HIT + 0.01;
    PL.hits.forEach(h => { const d = Math.hypot(h.x - p.x, h.y - p.y); if (d < bd) { bd = d; best = h; } });
    if (best) { PL.pick = best.n; fpPlanDraw(); }
  };
  svg.addEventListener('pointerup', up);
  svg.addEventListener('pointercancel', up);
  PL.onResize = () => {
    if (FP.plan !== PL) return;
    const k0 = PL.k, e0 = PL.cE, d0 = PL.cD, m0 = PL.mode, land = PL.land;
    fpPlanSize(PL);
    if (PL.deck) fpPlanFrame0(PL);       // l'étrave tourne avec la largeur : le cadre est à refaire
    if (m0 === 'free' && land === PL.land) { PL.k = k0; PL.cE = e0; PL.cD = d0; } else fpPlanView(PL, m0);
    fpPlanDraw();
  };
  window.addEventListener('resize', PL.onResize);
}


// ----- Le plan d'un pont -----
// La même fenêtre et les mêmes gestes que le plan d'une base, mais il se consulte : rien ne s'y prend. Le pont est dessiné d'après la table (mètres depuis le point du navire : avant, tribord), sans rien demander au réseau.
// Étrave à droite quand le plan a au moins 600 px de large, vers le haut sinon : les places et le dessin tournent ensemble.
const FP_DECK_LAND = 600;
function fpDeckBase(s) { const st = s.st.map(p => ({ n: p.n, id: p.id, a: p.a, s: p.s, h: p.h, x: 0, y: 0 })), byN = {}; st.forEach(p => { byN[p.n] = p; }); return { name: fpShipName(s), st: st, byN: byN }; }
// Un point du navire (avant a, tribord s) dans le repère du plan d'une base : x vers le haut, y vers la droite
function fpDeckXY(land, a, s) { return land ? { x: -s, y: a } : { x: a, y: s }; }
function fpDeckSize(PL) {
  const plan = PL.deck.plan, pts = plan.outline.concat(plan.runway ? plan.runway.polygon : [], ...plan.island);
  PL.land = PL.W >= FP_DECK_LAND;
  PL.pad = PL.land ? 16 : 12;
  PL.frame = pts.map(p => fpDeckXY(PL.land, p[0], p[1]));
  PL.b.st.forEach(p => Object.assign(p, fpDeckXY(PL.land, p.a, p.s)));
  if (PL.land) {       // étrave à droite : la hauteur suit le pont, 340 px au moins
    const es = PL.frame.map(p => p.y), ds = PL.frame.map(p => -p.x), k = Math.min((PL.W - 30 - 2 * PL.pad) / (Math.max.apply(null, es) - Math.min.apply(null, es)), FP_FIT_MAX);
    PL.H = Math.max(260, Math.min(500, window.innerHeight - 380, Math.max(340, Math.ceil((Math.max.apply(null, ds) - Math.min.apply(null, ds)) * k) + 66 + 2 * PL.pad)));
  }
  PL.mx = PL.W / 2; PL.my = 40 + (PL.H - 40) / 2;
}
// Le dessin du pont, en (avant, tribord) : contour, piste oblique et son axe, ascenseurs, cercles peints, catapultes, brins et tremplin, îlot
function fpDeckDraw(plan) {
  const g = document.createElementNS(FP_NS, 'g');
  const el = (tag, at) => { const e = document.createElementNS(FP_NS, tag); Object.keys(at).forEach(k => e.setAttribute(k, at[k])); e.setAttribute('vector-effect', 'non-scaling-stroke'); g.appendChild(e); };
  const pts = l => l.map(p => p[0] + ',' + p[1]).join(' '), poly = (l, fill, stroke, w) => el('polygon', { points: pts(l), fill: fill, stroke: stroke, 'stroke-width': w, 'stroke-linejoin': 'round' });
  poly(plan.outline, '#d3c7ab', FP_INK, 1.5);
  if (plan.runway) {
    poly(plan.runway.polygon, '#ded3b9', FP_DIM, 1);
    el('polyline', { points: pts(plan.runway.centerline), fill: 'none', stroke: FP_DIM, 'stroke-width': 1, 'stroke-dasharray': '8 6' });
  }
  plan.lifts.forEach(l => poly(l, '#c5ba9f', FP_DIM, 1));
  plan.pads.forEach(c => el('circle', { cx: c[0], cy: c[1], r: c[2], fill: 'none', stroke: FP_DIM, 'stroke-width': 1.2 }));
  plan.lines.forEach(l => el('polyline', { points: pts(l[1]), fill: 'none', stroke: FP_DIM, 'stroke-width': l[0] === 'wire' ? 1 : 1.5 }));
  plan.island.forEach(l => poly(l, '#958d76', FP_INK, 1));
  return g;
}
// Ce que le plan montre du pont pour le groupe f. marks : par place { p, kind, ui } ; kind : 'unit' (une unité du groupe, ui son rang) | 'taken' (tenue par un autre groupe) | 'free' (suivante, libre, d'une sorte que le groupe
// peut y mettre) | 'no' (des autres sortes). Un groupe peut mettre une sorte quand le pont prend un de ses types (un Mi-24P : pas là où DCS n'en a posé aucun) ; sans type, les deux. none : aucune des deux.
// dots : les petits points, là où DCS met les avions suivants.
function fpDeckMarks(f, deck) {
  const held = fpDeckOrder(f), ty = f.units.map(u => u.type).filter(x => x !== '');
  const fits = x => fpShipTakes(deck, x) && !(x === 'Mi-24P' && SHIPS.mi24.none.indexOf(deck.id) >= 0);
  const has_ = heli => !ty.length || ty.some(x => fpIsHeli(x) === heli && fits(x)), helis = has_(true), planes = has_(false);
  const marks = deck.st.map(p => {
    const h = held.get(p.id);
    if (h) return { p: p, kind: h.f === f ? 'unit' : 'taken', ui: h.ui };
    return { p: p, kind: (p.h ? helis : planes) ? 'free' : 'no' };
  });
  return { marks: marks, dots: planes ? deck.plan.other : [], none: !helis && !planes };
}
// Pourquoi ce pont ne prend rien du groupe : le Mi-24P que DCS n'y pose pas, puis chaque type que le pont ne prend pas
function fpDeckWhy(s, ty) {
  const out = ty.indexOf('Mi-24P') >= 0 && SHIPS.mi24.none.indexOf(s.id) >= 0 ? [t('fp.deck.mi24.none')] : [];
  return out.concat(ty.filter(x => !fpShipTakes(s, x)).map(x => tf('fp.deck.notake', gameAircraftName(x))));
}
// Le trait s = [x1, y1, x2, y2] traverse la boîte o = [x0, y0, x1, y1] (découpe par les quatre bords) ; fpSegDisc : la marque ronde c
function fpSegBox(s, o) {
  const dx = s[2] - s[0], dy = s[3] - s[1];
  let t0 = 0, t1 = 1;
  return [[-dx, s[0] - o[0]], [dx, o[2] - s[0]], [-dy, s[1] - o[1]], [dy, o[3] - s[1]]].every(([p, q]) => {
    if (!p) return q >= 0;
    if (p < 0) t0 = Math.max(t0, q / p); else t1 = Math.min(t1, q / p);
    return t0 <= t1;
  });
}
function fpSegDisc(s, c) {
  const dx = s[2] - s[0], dy = s[3] - s[1], u = Math.max(0, Math.min(1, ((c.x - s[0]) * dx + (c.y - s[1]) * dy) / (dx * dx + dy * dy || 1)));
  return Math.hypot(s[0] + u * dx - c.x, s[1] + u * dy - c.y) < c.r + 1;
}
// Un nom ne couvre ni une marque ni un autre nom : autour de sa marque, huit côtés puis les huit entre eux, de plus en plus loin (un trait le relie quand il s'en écarte). Rend le texte posé, ou '' s'il n'y a pas de place.
// lay : { boxes (tout ce qui est posé), names (les seuls noms et cartouches), marks (les marques rondes), lines (les traits posés) }. Un nom ne se pose ni sur une boîte ni sur un trait ;
// un trait ne traverse ni une autre marque ni un nom : sinon la position suivante
function fpDeckLabel(lay, W, H, m, txt, fs, col, far) {
  const w = txt.length * fs * 0.62, up = fs * 1.1, down = fs * 0.32, steps = far ? [2, 8, 16, 22, 28, 36, 44, 54, 64, 76, 90, 108, 130, 155, 180, 220, 260, 300] : [2, 8];
  for (let i = 0; i < steps.length; i++) {
    const d = m.r + steps[i], dg = d * 0.7;
    const tries = [[d, fs * 0.35], [-d - w, fs * 0.35], [-w / 2, -d - down], [-w / 2, d + up], [dg, -dg - down], [dg, dg + up], [-dg - w, -dg - down], [-dg - w, dg + up]];
    for (let g = 0; g < 64; g++) { const c = Math.cos((g + 0.5) * Math.PI / 32), n = Math.sin((g + 0.5) * Math.PI / 32); tries.push([c * d - w * (1 - c) / 2, n * d - (up + down) * (1 - n) / 2 + up, c, n]); }
    for (let j = 0; j < tries.length; j++) {
      const x = m.x + tries[j][0], y = m.y + tries[j][1], b = [x, y - up, x + w, y + down];
      if (b[0] < 2 || b[2] > W - 2 || b[1] < 2 || b[3] > H - 2 || lay.boxes.some(o => b[0] < o[2] && b[2] > o[0] && b[1] < o[3] && b[3] > o[1]) || lay.lines.some(l => fpSegBox(l, b))) continue;
      let lead = '';
      if (steps[i] > 8) {       // le trait va au point du nom le plus proche, sinon le long de la direction essayée jusqu'au bord du nom
        const c = tries[j][2], n = tries[j][3], ends = [[Math.max(b[0], Math.min(b[2], m.x)), Math.max(b[1], Math.min(b[3], m.y))]];
        if (c !== undefined) { const t = Math.max(((c > 0 ? b[0] : b[2]) - m.x) / c, ((n > 0 ? b[1] : b[3]) - m.y) / n); ends.push([m.x + c * t, m.y + n * t]); }
        const seg = ends.map(e => { const l = Math.hypot(e[0] - m.x, e[1] - m.y) || 1; return [m.x + (e[0] - m.x) * m.r / l, m.y + (e[1] - m.y) * m.r / l, e[0], e[1]]; })
          .find(q => !lay.marks.some(o => o !== m && fpSegDisc(q, o)) && !lay.names.some(o => fpSegBox(q, o)));
        if (!seg) continue;
        lay.lines.push(seg);
        lead = '<line data-id="' + esc(m.s.id) + '" x1="' + fpNum(seg[0], 1) + '" y1="' + fpNum(seg[1], 1) + '" x2="' + fpNum(seg[2], 1) + '" y2="' + fpNum(seg[3], 1) + '" stroke="' + col + '" stroke-width="1"/>';
      }
      lay.boxes.push(b); lay.names.push(b);
      return lead + '<text class="fp-name" x="' + fpNum(x, 1) + '" y="' + fpNum(y, 1) + '" font-size="' + fs + '" fill="' + col + '">' + esc(txt) + '</text>';
    }
  }
  return '';
}
function fpDeckPlanDraw(PL) {
  const { W, H, k } = PL, deck = PL.deck;
  const sx = p => PL.mx + (p.y - PL.cE) * k, sy = p => PL.my + (-p.x - PL.cD) * k;
  PL.svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H); PL.svg.setAttribute('height', String(H));
  const e = fpNum(PL.mx - PL.cE * k, 4), f = fpNum(PL.my - PL.cD * k, 4), kk = fpNum(k, 6);
  PL.chartG.setAttribute('transform', 'matrix(' + (PL.land ? [kk, 0, 0, kk] : [0, '-' + kk, kk, 0]).concat([e, f]).join(',') + ')');
  const inView = (x, y) => x > 4 && x < W - 4 && y > 34 && y < H - 4;
  // les marques grossissent avec la vue, tant que deux places voisines ne se touchent pas
  let near = Infinity;
  PL.b.st.forEach((p, i) => PL.b.st.slice(i + 1).forEach(q => { near = Math.min(near, Math.hypot(p.a - q.a, p.s - q.s)); }));
  const R = Math.max(1, Math.min(1.6, near * k / 14)), RAD = { unit: 9 * R, free: 5.5 * R, taken: 4 * R, no: 4 * R };
  const shown = fpDeckMarks(PL.f, deck), view = [];
  shown.marks.forEach(m => {
    const p = PL.b.byN[m.p.n], x = sx(p), y = sy(p);
    if (inView(x, y)) view.push({ s: p, x: x, y: y, r: RAD[m.kind], kind: m.kind, ui: m.ui });
  });
  const dots = shown.dots.map(p => { const q = fpDeckXY(PL.land, p[0], p[1]); return { x: sx(q), y: sy(q), r: 2.5 }; }).filter(d => inView(d.x, d.y));
  const steps = [5, 10, 20, 50, 100, 200, 500], sc = steps.filter(m => m * k >= 50).concat([500])[0], msc = sc * k;
  const head = PL.b.name.toUpperCase(), bow = t(PL.land ? 'fp.bow.right' : 'fp.bow.up'), headW = Math.min(W - 12, head.length * 8.4 + 16), bowW = bow.length * 8.4;
  const bowX = PL.land ? W - 14 : 14, bowY = PL.land ? 24 : 48;
  const names = [[6, 8, 6 + headW, 32], PL.land ? [bowX - bowW - 4, 8, W - 6, 32] : [6, 34, bowX + bowW + 4, 54], [10, H - 34, 10 + msc + 64, H - 8]];
  // les places à nommer (celles du groupe d'abord, puis les suivantes) : si un nom ne trouve plus de place, on recommence en posant ceux-là avant les autres, et l'essai qui en perd le moins l'emporte
  const want = v => v.kind === 'unit' ? [v.s.id, 15, FP_INK] : [v.s.id, 12, FP_DIM];
  const crowd = v => view.reduce((n, o) => n + (o !== v && Math.hypot(o.x - v.x, o.y - v.y) < 40 ? 1 : 0), 0);
  let order = view.filter(v => v.kind === 'unit').concat(view.filter(v => v.kind === 'free').sort((a, b) => crowd(b) - crowd(a))), best = null;
  const cost = lost => lost.reduce((n, v) => n + (v.kind === 'unit' ? 100 : 1), 0);
  for (let tour = 0; tour < 24 && (!best || best.lost.length); tour++) {
    const lay = { boxes: names.concat(view.concat(dots).map(v => [v.x - v.r - 1, v.y - v.r - 1, v.x + v.r + 1, v.y + v.r + 1])), names: names.slice(), marks: view.concat(dots), lines: [] };
    let out = '';
    const lost = [];
    order.forEach(v => { const x = fpDeckLabel(lay, W, H, v, ...want(v), true); if (!x) lost.push(v); out += x; });
    if (!best || cost(lost) < cost(best.lost)) best = { lay: lay, out: out, lost: lost };
    order = lost.concat(order.filter(v => lost.indexOf(v) < 0));
  }
  let marks = '', labels = best.out;
  dots.forEach(d => { marks += '<circle class="fp-dot" cx="' + fpNum(d.x, 2) + '" cy="' + fpNum(d.y, 2) + '" r="' + d.r + '" fill="' + FP_DIM + '" opacity=".6"/>'; });
  ['taken', 'no'].forEach(kd => view.filter(v => v.kind === kd).forEach(v => { labels += fpDeckLabel(best.lay, W, H, v, v.s.id, 12, FP_DIM, false); }));
  ['no', 'taken', 'free', 'unit'].forEach(kd => view.filter(v => v.kind === kd).forEach(v => {
    const a = 'data-n="' + v.s.n + '" data-id="' + esc(v.s.id) + '" data-kind="' + kd + '"', cx = fpNum(v.x, 2), cy = fpNum(v.y, 2), r = fpNum(v.r, 2);
    if (kd === 'no') marks += '<g class="fp-st" ' + a + '><circle cx="' + cx + '" cy="' + cy + '" r="' + r + '" fill="none" stroke="' + FP_DIM + '" stroke-width="1.2"/></g>';
    else if (kd === 'taken') marks += '<g class="fp-st" ' + a + '><circle cx="' + cx + '" cy="' + cy + '" r="' + r + '" fill="none" stroke="' + FP_DIM + '" stroke-width="1.2"/><path d="M' + fpNum(v.x - v.r * .7, 2) + ',' + fpNum(v.y - v.r * .7, 2) + ' L' + fpNum(v.x + v.r * .7, 2) + ',' + fpNum(v.y + v.r * .7, 2) + ' M' + fpNum(v.x + v.r * .7, 2) + ',' + fpNum(v.y - v.r * .7, 2) + ' L' + fpNum(v.x - v.r * .7, 2) + ',' + fpNum(v.y + v.r * .7, 2) + '" stroke="' + FP_DIM + '" stroke-width="1.2"/></g>';
    else if (kd === 'free') marks += '<g class="fp-st" ' + a + '><circle cx="' + cx + '" cy="' + cy + '" r="' + r + '" fill="' + FP_PAPER + '" stroke="' + FP_INK + '" stroke-width="2"/></g>';
    else marks += '<g class="fp-st" ' + a + '><circle cx="' + cx + '" cy="' + cy + '" r="' + r + '" fill="' + FP_INK + '"/><text x="' + cx + '" y="' + fpNum(v.y + 4 * R, 1) + '" font-size="' + fpNum(11 * R, 1) + '" fill="' + FP_PAPER + '" text-anchor="middle">' + (v.ui + 1) + '</text></g>';
  }));
  PL.hits = [];       // le plan se consulte : toucher une place ne fait rien
  PL.over.innerHTML = '<rect x="6" y="8" width="' + fpNum(headW, 1) + '" height="24" fill="' + FP_PAPER + '" opacity=".92"/><rect x="10" y="' + (H - 34) + '" width="' + fpNum(msc + 64, 1) + '" height="26" fill="' + FP_PAPER + '" opacity=".92"/>'
    + marks + labels
    + '<text x="14" y="24" font-size="13" fill="' + FP_INK + '">' + esc(head) + '</text><text class="fp-bow" x="' + bowX + '" y="' + bowY + '" font-size="13" fill="' + FP_INK + '"' + (PL.land ? ' text-anchor="end"' : '') + '>' + esc(bow) + '</text>'
    + fpScaleSvg(H, sc, msc);
  fpPlanBtns(PL);
}

// ---------- 3. Colonne des vols ----------
// Une option peut porter `g` (le titre de son groupe) : les options consécutives de même `g` sont rendues dans un <optgroup>.
function optionsHtml(options, value) {
  let out = '', open = null;
  options.forEach(o => {
    const g = o.g || null;
    if (g !== open) { if (open !== null) out += '</optgroup>'; if (g !== null) out += `<optgroup label="${esc(g)}">`; open = g; }
    out += `<option value="${esc(o.v)}"${String(o.v) === String(value) ? ' selected' : ''}${o.off ? ' disabled' : ''}>${esc(o.l)}</option>`;
  });
  return out + (open !== null ? '</optgroup>' : '');
}
function selectHtml(attrs, label, options, value) {
  return `<select class="fc-sel" aria-label="${esc(label)}" ${attrs}>${optionsHtml(options, value)}</select>`;
}
function fieldHtml(label, inner) { return `<div class="ed-field"><label>${esc(label)}</label>${inner}</div>`; }
function inputHtml(attrs, value, placeholder) {
  return `<input type="text" autocomplete="off" spellcheck="false" ${attrs} value="${esc(value)}"${placeholder ? ` placeholder="${esc(placeholder)}"` : ''}>`;
}
function numberInputHtml(attrs, value, min, max, step) {
  return `<input type="number" autocomplete="off" inputmode="${step === '1' ? 'numeric' : 'decimal'}"${min === null ? '' : ` min="${min}"`}${max === null ? '' : ` max="${max}"`} step="${step}" ${attrs} value="${esc(value)}">`;
}
function openAttr(key) { return UI.open.has(key) ? ' open' : ''; }
function unitsLabel(n) { return tf(n < 2 ? 'fl.units.one' : 'fl.units.many', n); }
function flightEl(fi) { return document.querySelector(`#col-left .fc-flight[data-f="${fi}"]`); }
function unitEl(fi, ui) { return document.querySelector(`#col-left .fc-flight[data-f="${fi}"] .fc-unit[data-u="${ui}"]`); }

// « Groupes » est une boîte repliable comme les autres (boxHtml : triangle, en-tête de 44 px, état gardé dans fc_folds_v1) ; la boîte Kneeboard du groupe choisi la suit (#col-kb)
function renderLeft() {
  const impF = uiImpFocus();
  document.getElementById('col-flights').innerHTML = boxHtml('groups', t('sec.flights'), ` <span class="fc-count">(${S.flights.length})</span>`, `
      ${S.flights.length ? '' : `<p class="ui-note">${esc(t('fl.empty'))}</p>`}
      <div class="fc-list" id="fc-list">${S.flights.map(flightHtml).join('')}</div>
      <div class="miz-btn-row" style="margin-top:0"><button type="button" class="miz-btn primary" data-act="add-flight">${esc(t('fl.add'))}</button></div>
      <details class="ui-impbox" id="fc-imp"${uiImpState('fc-imp', !S.flights.length) ? ' open' : ''}><summary class="ui-fold-head"><span>${esc(t('fx.title'))}</span></summary>
        <button type="button" class="tb-btn ui-impbtn" id="fc-imp-groups" data-act="imp-groups"><span class="ui-imp-t">${esc(t('fx.groups'))}</span><span class="ui-imp-h">${esc(t('fx.groups.n'))}</span></button>
      </details>`) + '<div id="col-kb"></div>';
  uiImpRefocus(impF);
  S.flights.forEach((f, fi) => f.units.forEach((u, ui) => radioPosts(u.type).forEach(r => paintRadioMsg(fi, ui, r))));
  fcFlightIcons();
  S.flights.forEach((f, fi) => fcUnitIcons(fi));
  renderKb();
}
// « Tout replier » : une icône à droite de l'en-tête de chaque groupe, dès un groupe (min : 1 ; les sous-blocs d'une unité n'en portent pas)
function fcFlightIcons() {
  uiFoldAll(Array.prototype.slice.call(document.querySelectorAll('#col-flights .fc-flight > .fc-fhead')), { min: 1, any: anyFlightOpen(), label: any => t(any ? 'fl.foldall' : 'fl.unfoldall'), go: foldAllFlights });
}
// « Tout replier » d'un groupe : la même icône à droite de l'en-tête de chaque carte d'unité, dès deux unités dans le groupe (une unité seule n'en porte pas) ; elle replie ou déplie les unités de ce groupe seulement
function anyUnitOpen(f) { return f.units.some(u => !u.folded); }
function fcUnitIcons(fi) {
  const f = S.flights[fi], el = f && flightEl(fi);
  if (!el) return;
  uiFoldAll(f.units.length > 1 ? Array.prototype.slice.call(el.querySelectorAll('.fc-unit > .fc-uhead')) : [], { any: anyUnitOpen(f), label: any => t(any ? 'u.foldall' : 'u.unfoldall'), go: () => foldAllUnits(fi) });
}
function foldAllUnits(fi) {
  const f = S.flights[fi];
  if (!f) return;
  const fold = anyUnitOpen(f);
  f.units.forEach(u => { u.folded = fold; });
  f.units.forEach((u, ui) => paintUnitFold(fi, ui));
  saveWork();
}
function foldAllFlights() { const open = !anyFlightOpen(); foldFreeze(); S.flights.forEach(f => UI.fold.set(f, open ? 'open' : 'closed')); foldSave(); paintFold(); }
function foldLabel(f, fi, open) { return `${t(open ? 'fl.fold' : 'fl.unfold')} : ${flightLabel(f, fi)}`; }

function flightHtml(f, fi) {
  const open = flightOpen(f, fi);
  return `<div class="fc-flight${open ? '' : ' folded'}" data-f="${fi}">
    <div class="fc-fhead">
      <button type="button" class="fc-fold" data-act="fold" aria-expanded="${open}" aria-label="${esc(foldLabel(f, fi, open))}"><span class="fc-chev" aria-hidden="true"></span><span class="fc-ftitle">${esc(flightLabel(f, fi))}</span></button>
      ${f.units.length ? `<span class="snap-flight-tag">${esc(modTypesLabel(f))}</span>` : ''}<span class="snap-flight-tag">${esc(f.units.length ? unitsLabel(f.units.length) : t('fl.nounit'))}</span>
      <button type="button" class="pk-x" data-act="rm-flight" aria-label="${esc(t('fl.remove'))}" title="${esc(t('fl.remove'))}">✕</button>
      <div class="fc-fsum">${esc(flightSummary(f, fi))}</div>
    </div>
    <div class="fc-fbody"${open ? '' : ' hidden'}>
      ${flightFieldsHtml(f)}${routeHtml(f)}${kbLineHtml(f)}${fpGroupHtml(f, fi)}
      <div class="fc-units">${f.units.length ? f.units.map((u, ui) => unitHtml(f, fi, u, ui)).join('') : `<div class="fc-nounit${S.sel.f === fi ? ' sel' : ''}" data-nounit="1">${esc(t('fl.nounit'))}</div>`}</div>
      ${f.units.length < MAX_UNITS ? `<div class="miz-btn-row"><button type="button" class="miz-btn" data-act="add-unit">${esc(tf('u.add', f.units.length))}</button></div>` : ''}
    </div></div>`;
}
function flightFieldsHtml(f) {
  const coalitions = [{ v: '', l: t('fl.coalition.any') }, { v: 'blue', l: t('fl.coalition.blue') }, { v: 'red', l: t('fl.coalition.red') }];
  return `<div class="fc-row3">${fieldHtml(t('fl.name'), inputHtml('data-k="name"', f.name, t('fl.name.ph')))}
    ${fieldHtml(t('fl.coalition'), selectHtml('data-k="coalition"', t('fl.coalition'), coalitions, f.coalition))}</div>`;
}

// Les options de la liste des types : « à choisir » en tête pour une unité sans type, puis deux groupes (hélicoptères, avions : l'ordre de PAYLOAD_TYPES), chaque option au nom de gameAircraftName ; la valeur est le nom du .miz.
function typeOptions(cur) {
  const heli = GAME_AIRCRAFT_TYPES.helicopters;
  return (cur === '' ? [{ v: '', l: t('u.type.pick') }] : []).concat(PAYLOAD_TYPES.map(x => ({ g: t(heli.indexOf(x) >= 0 ? 'ac.helis' : 'ac.planes'), v: x, l: gameAircraftName(x) })));
}
function unitHtml(f, fi, u, ui) {
  const at = `data-u="${ui}"`, rk = `f${fi}u${ui}r`, n = radioCount(f, u);
  return `<div class="fc-unit${S.sel.f === fi && S.sel.u === ui ? ' sel' : ''}${u.folded ? ' folded' : ''}" data-u="${ui}">
    <div class="fc-uhead"><button type="button" class="fc-ufold" data-act="fold-unit" aria-expanded="${!u.folded}" aria-label="${esc(unitFoldLabel(f, fi, u, ui))}"><span class="fc-chev" aria-hidden="true"></span></button><span class="fc-utitle">${esc(tf('u.title', ui + 1))}</span>
      ${f.units.length > 1 ? `<button type="button" class="pk-x" data-act="rm-unit" aria-label="${esc(t('u.remove'))}" title="${esc(t('u.remove'))}">✕</button>` : ''}</div>
    <div class="fc-usum" data-sum="unit">${esc(unitSummary(f, fi, u, ui))}</div>
    <div class="fc-ubody"${u.folded ? ' hidden' : ''}><div class="fc-row4">
      ${fieldHtml(t('u.type'), selectHtml(`${at} data-k="utype" data-search data-search-empty="${esc(t('u.type.none'))}"`, t('u.type'), typeOptions(u.type), u.type))}
      ${fieldHtml(t('u.name'), inputHtml(`${at} data-k="uname"`, u.name, tf('hint.default', unitDefaultName(f, fi, ui))))}
      ${fieldHtml(t('u.callsign'), inputHtml(`${at} data-k="callsign"`, u.callsign, t('u.opt')))}
      ${fieldHtml(t('u.onboard'), inputHtml(`${at} data-k="onboard"`, u.onboard, t('u.opt')))}
      ${u.type === '' ? '' : fieldHtml(t('u.livery'), selectHtml(`${at} data-k="livery" data-repick`, t('u.livery'), liveryOptions(f, fi, u, ui), liveryShown(f, fi, u, ui)))}
      ${fpUnitHtml(f, fi, u, ui)}
    </div>
    ${u.type === '' ? `<p class="ui-note fc-notype">${esc(t('u.notype'))}</p>` : (impHas(LIVERIES_DEFAULT, u.type) ? '' : `<p class="ui-note fc-noliv">${esc(t('u.livery.none'))}</p>`) + unitSettingsHtml(f, fi, u, ui, rk, at)}
  </div></div>`;
}
function unitSettingsHtml(f, fi, u, ui, rk, at) {
  // Un type sans poste programmable dans l'éditeur de mission (radioPosts vide) n'a pas de boîte Radios : une ligne le dit à sa place.
  const radios = radioPosts(u.type).length
    ? `<details class="fc-sub" data-key="${rk}"${openAttr(rk)}><summary class="ui-fold-head" aria-expanded="${UI.open.has(rk)}">${esc(t('u.radios'))} <span class="fc-sum" data-sum="radios">${esc(radiosSummary(f, u))}</span></summary>
      <div class="fc-subc">${radiosHtml(f, fi, u, ui)}</div></details>`
    : `<p class="ui-note fc-norad">${esc(t('rad.none'))}</p>`;
  return `${radios}
    <div class="fc-lo-sum"><span class="fc-lo-k">${esc(t('u.loadout'))}</span><span class="fc-lo-v" data-sum="loadout">${esc(loadoutName(u.loadout))}</span>
      <button type="button" class="fc-see" ${at} data-act="see-cmp">${esc(t('u.see'))}</button></div>`;
}
function radiosSummary(f, u) {
  const n = radioCount(f, u);
  return n ? tf(n === 1 ? 'u.radios.set.one' : 'u.radios.set', n) : (radioPosts(u.type).length === 1 ? tf('u.radios.sum.one', 1) : tf('u.radios.sum', radioPosts(u.type).length));
}
function radiosHtml(f, fi, u, ui) {
  const ty = u.type;
  const posts = radioPosts(ty).map(r => {
    const pk = `f${fi}u${ui}p${r}`, n = radioSlotsOf(ty, r), hull = bandHull(ty, r), free = radioIsFree(ty, r);
    let chans = '';
    for (let c = 1; c <= n; c++) {
      const pk2 = printKey(ty, r, c), pon = printOn(f, pk2), pshow = printShown(f, ty, r, c);
      chans += `<div class="fc-ch"><div class="pk-chk${pon || pshow ? '' : ' off'}"><label title="${esc(t('rad.print'))}"><input type="checkbox" data-u="${ui}" data-r="${r}" data-c="${c}" data-k="prn" aria-label="${esc(t('rad.print'))}"${pon ? ' checked' : ''}${free || !(pon || pshow) ? ' disabled' : ''}></label><label style="cursor:default">${esc(free ? tf('rad.freq', c) : tf('rad.ch', radioCockpitChannel(ty, r, c)))}</label></div>`
        + numberInputHtml(`data-u="${ui}" data-r="${r}" data-c="${c}" data-k="chan"${free ? ' disabled' : ''} placeholder="${esc(t('hint.freq'))}"`, chanShown(u, r, c), hull ? hull[0] : null, hull ? hull[1] : null, '0.001') + '</div>';
    }
    return `<details class="fc-post" data-key="${pk}"${openAttr(pk)}><summary class="ui-fold-head" aria-expanded="${UI.open.has(pk)}"><span class="fc-ptop">${esc(radioPostLabel(ty, r) || 'R' + r)} ${free ? '' : `<span class="fc-sum">${esc(tf(n === 1 ? 'rad.chans.one' : 'rad.chans', n))}</span>`}<span class="fc-sum fc-flag" data-flag="${r}"></span></span><span class="fc-band" data-band="${r}">${esc(bandText(ty, r))}</span></summary>
      <div class="fc-postc"><div class="fc-chans">${chans}</div>${free ? `<p class="ui-note fc-free-note">${esc(t('rad.free.note'))}</p>` : ''}<div class="fc-msg" id="rm-${fi}-${ui}-${r}"></div></div></details>`;
  }).join('');
  const sameType = f.units.some((x, k) => k !== ui && x.type === ty);       // « Recopier » ne va qu'aux unités du même type : sans elles, le bouton est inactif
  const copy = f.units.length > 1 ? `<div class="miz-btn-row" style="margin-top:0"><button type="button" class="miz-btn" data-u="${ui}" data-act="copy-radios"${sameType ? '' : ' disabled'}>${esc(t('rad.copy'))}</button></div>` : '';
  return `<div class="fc-posts">${posts}</div><p class="ui-note">${esc(t('rad.hint'))}</p><p class="ui-note">${esc(t('rad.print.note'))}</p>${copy}`;
}
// Les canaux à imprimer sur la datacard du groupe : f.radioPrint (« type|poste|canal » → { on, label, mod }), une clé de groupe que le Datacard Generator lit aussi ; ici on ne touche qu'à « on » (label et mod sont à lui).
// Le paquet de vol ne la porte pas ; le fichier de travail la garde avec le groupe.
function printKey(ty, r, c) { return ty + '|' + r + '|' + c; }
function printOn(f, key) { return isObj(f.radioPrint) && isObj(f.radioPrint[key]) && f.radioPrint[key].on === true; }
// La case n'est active que si le Datacard Generator montrerait la ligne : une unité de ce type au moins a une fréquence sur ce canal (une case déjà cochée reste active, pour pouvoir la décocher)
function printShown(f, ty, r, c) { return f.units.some(x => x.type === ty && chanValue(x, r, c).trim() !== ''); }
function printSet(f, key, on) {
  const cur = gsPrintBase(f), e = isObj(cur[key]) ? cur[key] : { on: false, label: '', mod: '' };       // le groupe, plus les canaux de sa datacard qu'il n'a pas encore : cocher une case ne fait disparaître aucun autre canal
  const nx = {};
  Object.keys(cur).forEach(k => { if (uiKeyOk(k)) nx[k] = cur[k]; });
  const ne = {};
  Object.keys(e).forEach(k => { if (uiKeyOk(k)) ne[k] = e[k]; });
  ne.on = on;
  nx[key] = ne;
  f.radioPrint = nx;
}
function paintPrintBoxes() {
  document.querySelectorAll('#col-left .fc-flight').forEach(fe => {
    const f = S.flights[Number(fe.getAttribute('data-f'))];
    if (!f) return;
    fe.querySelectorAll('input[data-k="prn"]').forEach(inp => {
      const u = f.units[Number(inp.getAttribute('data-u'))];
      if (!u) return;
      const r = Number(inp.getAttribute('data-r')), c = Number(inp.getAttribute('data-c'));
      const on = printOn(f, printKey(u.type, r, c)), act = on || printShown(f, u.type, r, c);
      if (inp.checked !== on) inp.checked = on;
      inp.disabled = !act || radioIsFree(u.type, r);       // un poste que la mission ne règle pas : sa case est grisée
      const w = inp.closest('.pk-chk'); if (w) w.classList.toggle('off', !act);
      if (inp.parentNode) inp.parentNode.classList.toggle('off', !act);
    });
  });
}

// ----- Mises à jour ciblées (sans redessiner) -----
function paintRadioMsg(fi, ui, r) {
  const f = S.flights[fi], u = f && f.units[ui], root = unitEl(fi, ui);
  if (!u || !root) return;
  const iss = radioIssues(f, u, r);
  root.querySelectorAll(`input[data-r="${r}"]`).forEach(inp => inp.classList.toggle('bad', iss.bad.indexOf(Number(inp.getAttribute('data-c'))) >= 0));
  const el = document.getElementById(`rm-${fi}-${ui}-${r}`);
  if (el) el.textContent = iss.first ? iss.first + (iss.bad.length > 1 ? tf('rad.err.more', iss.bad.length - 1) : '') : '';
  const flag = root.querySelector(`[data-flag="${r}"]`);      // le poste replié le dit aussi : « ⚠ 2 hors bande »
  if (flag) flag.textContent = iss.bad.length ? '⚠ ' + tf('rad.bad.n', iss.bad.length) : '';
}
function paintFold() {
  S.flights.forEach((f, fi) => {
    const el = flightEl(fi);
    if (!el) return;
    const open = flightOpen(f, fi), btn = el.querySelector('.fc-fold');
    el.classList.toggle('folded', !open);
    el.querySelector('.fc-fbody').hidden = !open;
    btn.setAttribute('aria-expanded', String(open));
    btn.setAttribute('aria-label', foldLabel(f, fi, open));
  });
  fcFlightIcons();
}
// Replier ou déplier une carte d'unité : sans redessiner (la frappe et les volets ouverts restent), l'emport affiché ne change pas.
function paintUnitFold(fi, ui) {
  const f = S.flights[fi], u = f && f.units[ui], el = unitEl(fi, ui);
  if (!u || !el) return;
  el.classList.toggle('folded', u.folded);
  el.querySelector('.fc-ubody').hidden = u.folded;
  const btn = el.querySelector('.fc-ufold');
  btn.setAttribute('aria-expanded', String(!u.folded));
  btn.setAttribute('aria-label', unitFoldLabel(f, fi, u, ui));
  fcUnitIcons(fi);
}
function refreshSummaries() {
  boxEls().forEach(d => { if (!d.open) uiSum(d.querySelector(':scope > summary'), boxSum(d.dataset.box)); });       // le résumé d'une boîte repliée suit le travail
  S.flights.forEach((f, fi) => {
    const head = flightEl(fi);
    if (!head) return;
    head.querySelector('.fc-fsum').textContent = flightSummary(f, fi);
    f.units.forEach((u, ui) => {
      const root = unitEl(fi, ui);
      if (!root) return;
      const lo = root.querySelector('[data-sum="loadout"]'), rd = root.querySelector('[data-sum="radios"]');
      if (lo) lo.textContent = loadoutName(u.loadout);
      root.querySelector('[data-sum="unit"]').textContent = unitSummary(f, fi, u, ui);
      if (rd) rd.textContent = radiosSummary(f, u);
    });
  });
}
function refreshBar() {
  const issues = exportIssues(), btn = document.getElementById('btn-export'), bar = document.getElementById('fc-status');
  if (issues.length === 0) UI.exportTried = false;
  if (btn && !btn.hasAttribute('aria-busy')) { btn.disabled = false; btn.setAttribute('aria-disabled', 'false'); }       // Exporter reste actif : un clic avec des manques n'exporte rien, il dit ce qui manque
  if (!bar) return;
  bar.classList.toggle('ok', issues.length === 0);
  bar.classList.toggle('err', issues.length > 0 && UI.exportTried);
  const empty = !S.flights.length;
  const kc = kbCount(), kz = kc.n - kc.k > 0;       // des pages de kneeboard : le paquet est un .zip (sauf si toutes manquent)
  let msg = issues.length ? (empty && !UI.exportTried ? t('bar.start') : issues.map(i => tf(i.key, ...i.args)).join(' '))
    : (kc.n ? tf(kc.n === 1 ? 'bar.ok.kb.one' : 'bar.ok.kb.many', packageFileName() + (kz ? '.zip' : '.json'), kc.n) + kbMissingText(kc.k) : tf('bar.ok', packageFileName() + '.json'));
  if (UI.clamped > 0) msg += ' · ' + tf('bar.clamped', UI.clamped);
  // Un vol sans route (le paquet porterait route: null) : HQ ne pourra pas le créer s'il manque à la mission ; l'export n'est pas bloqué. Le message n'est dit que quand l'export est possible, à la suite du message « Prêt à exporter » : jamais à côté d'un message qui le bloque
  if (issues.length === 0) S.flights.forEach((f, fi) => { if (!fpBaseOf(f) && !fpShipOf(f) && (!f.route || !f.route.points || !f.route.points['1'])) msg += ' · ' + tf('bar.noroute', flightLabel(f, fi)); });
  if (issues.length === 0) S.flights.forEach((f, fi) => { if (fpBaseOf(f)) f.units.forEach((u, ui) => { if (u.type !== '' && !fpStandOf(f, u)) msg += ' · ' + tf('bar.nostand', flightLabel(f, fi), unitLabel(f, fi, u, ui)); }); });       // une unité sans place sur un groupe à base : l'export passe, HQ prendra une place libre
  bar.textContent = msg;
  tcPaint();
  mlRefresh();       // la ligne de la mission d'HQ suit le bandeau de théâtre (rTh) comme le reste de la barre
}
function refreshAll() { fpSync(); refreshBar(); refreshSummaries(); paintPrintBoxes(); saveWork(); }
function renderAll() { renderLeft(); renderRight(); refreshBar(); applyI18nStatic(); saveWork(); }

function selectUnit(fi, ui) {
  const changed = !(S.sel.f === fi && S.sel.u === ui);
  if (!changed) return;
  if (S.sel.f !== fi) UI.rtChoose = null;
  S.sel = { f: fi, u: ui };
  document.querySelectorAll('#col-left .fc-flight').forEach(fe => {
    fe.querySelectorAll('.fc-unit').forEach(ue => ue.classList.toggle('sel', Number(fe.getAttribute('data-f')) === fi && Number(ue.getAttribute('data-u')) === ui));
    fe.querySelectorAll('.fc-nounit').forEach(ue => ue.classList.toggle('sel', Number(fe.getAttribute('data-f')) === fi));
  });
  if (changed) { Object.assign(UI.cmp, { saving: false, err: '', st: null, oneOf: null }); renderRight(); saveWork(); }
}


// ---------- 4. Emport (la vue de face de Mission Tools) et mes presets ----------
// Le composeur reprend celui du Loadout Editor : un panneau dans la page, sur l'unité choisie. Large : une case par station (numéro et arme)
// sous le dessin ; étroit (colonne de moins de 900 px) : la même rangée, de numéros seuls. Un trait pointillé relie chaque case à son point d'attache.
// pyl : les stations de la table du type (les règles et la masse au décollage ne lisent que celles-là) ; extra : { station: true } pour un emport posé sur une station que la table ne connaît plus ; rows : pyl et extra, dans l'ordre des numéros (les lignes du composeur)
const CMP = { type: '', view: null, pairs: {}, pyl: [], extra: {}, rows: [], small: false, ro: null };

// Deux stations sont jumelles quand leurs points d'attache sont symétriques par rapport au milieu du dessin (à 2 % près).
function cmpPairs(view) {
  const W = view.viewBox[0], H = view.viewBox[1], ids = Object.keys(view.stations), out = {};
  ids.forEach(a => {
    let best = null, bestDx = Infinity;
    ids.forEach(b => {
      if (a === b) return;
      const A = view.stations[a], B = view.stations[b], dx = Math.abs(W - A.x - B.x), dy = Math.abs(A.y - B.y);
      if (dx <= 0.02 * W && dy <= 0.02 * H && dx < bestDx) { best = b; bestDx = dx; }
    });
    if (best !== null) out[a] = best;
  });
  Object.keys(out).forEach(a => { if (out[out[a]] !== a) delete out[a]; });
  return out;
}
// Nom court d'une arme pour sa case : jusqu'au premier « - », sans les parenthèses ; « UnGd Rkts » garde le mot après « mm ».
function cmpShort(clsid) {
  if (!clsid) return '—';
  const full = payloadWeaponName(clsid) || clsid;
  let head = full.split(' - ')[0].replace(/\s*\([^)]*\)/g, '').replace(/\s+/g, ' ').trim();
  const k = full.indexOf('UnGd Rkts'), m = k >= 0 ? /\bmm\s+(\S+)/.exec(full.slice(k)) : null;
  if (m) head += ' · ' + m[1];
  const side = payloadWeaponSide(CMP.type, clsid);       // le côté vient après le nom court, que les parenthèses de la table n'effacent pas
  return (head || full) + (side ? ' ' + t(side === 'L' ? 'w.left' : 'w.right') : '');
}
function cmpNum(n) { return String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, CURRENT_LANG === 'fr' ? ' ' : ','); }
// Une station dont l'arme en place n'a pas de miroir sur la jumelle (calculé de l'état : choix, preset ou import) ; la ligne ne paraît que case cochée.
function cmpNoMirror(lo, n, clsid) {
  if (clsid === '' || !CMP.view || !has(CMP.pairs, n) || has(CMP.extra, n)) return false;
  const twin = CMP.pyl.filter(x => x.n === CMP.pairs[n])[0];
  return !!twin && payloadMirrorClsid(clsid, twin.allowed) === '';
}
function cmpClsid(lo, n) { return lo && lo.pylons[n] && lo.pylons[n].CLSID ? String(lo.pylons[n].CLSID) : ''; }

// ----- Règles d'emport (payload_rules_block.py, recopié du Loadout Editor) : la porte unique, les incompatibilités, les exigences -----
// Les stations de l'emport comme le bloc des règles les lit : { station: CLSID, '' si vide } pour chaque station du type.
function cmpStations(lo) {
  const st = {};
  CMP.pyl.forEach(p => { st[p.n] = cmpClsid(lo, p.n); });
  return st;
}
// Le type a des règles, écrites (PAYLOAD_RULES) ou du jeu (PAYLOAD_GAME_RULES)
const cmpRuled = () => has(PAYLOAD_RULES, CMP.type) || has(PAYLOAD_GAME_RULES, CMP.type);
// Les stations en conflit, jointes par « , »
const cmpStationsOf = cl => cl.map(x => stationLabel(CMP.type, x.st)).filter((m, i, a) => a.indexOf(m) === i).join(', ');
// Le libellé d'une option avant que sa raison d'être grisée n'y soit ajoutée
const cmpOptBase = new WeakMap();
// La station jumelle de `n` quand « Symétrique » est coché (et que le type a une vue), sinon null.
function cmpTwin(n) {
  return (UI.cmp.sym && CMP.view && has(CMP.pairs, n) && !has(CMP.extra, n)) ? (CMP.pyl.filter(x => x.n === CMP.pairs[n])[0] || null) : null;
}
// Les conflits d'un choix, sans la porte unique (« oneof ») : le choix d'une porte vide l'autre (cmpChoose), il ne se refuse ni ne se grise jamais pour elle ; seul un emport reçu la porte (cmpRuleText, cmpBlocked).
const cmpConflicts = (st, n, c) => payloadRuleConflicts(CMP.type, st, n, c).filter(x => x.rule !== 'oneof');
// Les conflits de la situation (A) : `c` en `n` ET le miroir `m` sur la jumelle `tw` (emport simulé) : [{ st, rule }]
function cmpClashPair(st, n, c, tw, m) {
  const sim = uiCopy(st);
  sim[n] = c; sim[tw.n] = m;
  const out = cmpConflicts(sim, n, c);
  // un conflit du miroir avec le choix lui-même est porté par la jumelle
  cmpConflicts(sim, tw.n, m).forEach(x => {
    const e = { st: x.st === String(n) ? tw.n : x.st, rule: x.rule };
    if (!out.some(y => y.st === e.st && y.rule === e.rule)) out.push(e);
  });
  return out.sort((a, b) => (Number(a.st) - Number(b.st)) || (a.rule < b.rule ? -1 : a.rule > b.rule ? 1 : 0));
}
// Les conflits qu'entraînerait le choix `c` à la station `n` de l'emport `st` : [{ st, rule }] ; [] s'il est permis. Le grisé de cmpUpdate et le refus de cmpChoose font ce même calcul.
// Symétrique coché, si `n` a une jumelle où `c` a un miroir `m` (payloadMirrorClsid), le choix est permis si l'une des deux situations est sans conflit :
// (A) `c` en `n` ET `m` sur la jumelle ; (B) `c` en `n`, la jumelle inchangée. Si (A) et (B) ont des conflits, ceux de (A) sont rendus ; sinon [].
// Sans « Symétrique », ou sans miroir : `c` seul en `n`.
function cmpChoiceClash(st, n, c) {
  if (c === '' || !cmpRuled()) return [];
  const tw = cmpTwin(n);
  const m = tw ? payloadMirrorClsid(c, tw.allowed) : '';
  if (!tw || m === '') return cmpConflicts(st, n, c);
  const a = cmpClashPair(st, n, c, tw, m);
  if (!a.length) return [];
  return cmpConflicts(st, n, c).length ? a : [];
}
// Une exigence : la station et les armes dont l'une est exigée (trois au plus ; au-delà, les deux premières et le nombre des autres)
function cmpNeedText(m) {
  const ws = m.need.map(c => weaponLabel(CMP.type, c));
  const list = ws.length <= 3 ? ws.join(t('cmp.or')) : ws.slice(0, 2).join(t('cmp.or')) + t('cmp.or') + t('cmp.others').replace('{0}', ws.length - 2);
  return t('cmp.need').replace(/\{(\d)\}/g, (x, k) => k === '0' ? stationLabel(CMP.type, m.st) : list);
}
// Les règles de la station `n` : son contenu seul, avec les autres stations — une phrase par règle en conflit, puis une par exigence
function cmpRuleText(st, n) {
  const cl = payloadRuleConflicts(CMP.type, st, n, st[n]);
  const ids = cl.map(x => x.rule).filter((r, i, a) => a.indexOf(r) === i);
  return ids.map(id => t('cmp.rule').replace(/\{(\d)\}/g, (m, k) => k === '0' ? cmpStationsOf(cl.filter(x => x.rule === id)) : t('rule.' + id)))
    .concat(payloadRuleMissing(CMP.type, st, n).map(cmpNeedText)).join(CURRENT_LANG === 'fr' ? ' ; ' : '; ');
}
// Vrai si une station porte un contenu en conflit avec une autre, ou une exigence que rien ne satisfait
function cmpBlocked(st) {
  return cmpRuled() && CMP.pyl.some(p => st[p.n] !== '' && (payloadRuleConflicts(CMP.type, st, p.n, st[p.n]).length > 0 || payloadRuleMissing(CMP.type, st, p.n).length > 0));
}
// Dans la liste d'une station : une option qui entrerait en conflit est grisée, avec les stations en cause (jamais la raison) ; l'option vide et celle en place ne le sont jamais.
// Sous la ligne, les règles que le contenu en place enfreint (un emport reçu d'un fichier, d'un preset ou d'une copie : rien n'est vidé).
function cmpUpdateRules(row, sel, st, n) {
  const c = st[n];
  for (const o of sel.options) {
    if (o.value === '') continue;
    if (!cmpOptBase.has(o)) cmpOptBase.set(o, o.textContent);
    const cl = o.value === c ? [] : cmpChoiceClash(st, n, o.value);
    const dis = cl.length > 0;
    const txt = cmpOptBase.get(o) + (dis ? ' — ' + t('cmp.clash').replace('{0}', cmpStationsOf(cl)) : '');
    if (o.disabled !== dis) o.disabled = dis;
    if (o.textContent !== txt) o.textContent = txt;
  }
  const msg = c !== '' ? cmpRuleText(st, n) : '';
  let rl = row.querySelector('.cmp-rule');
  if (msg && !rl) { rl = document.createElement('span'); rl.className = 'cmp-rule'; row.appendChild(rl); }
  if (rl) { if (msg) { if (rl.textContent !== msg) rl.textContent = msg; } else rl.remove(); }
}

function renderRight() {
  const col = document.getElementById('col-right'), su = selUnit();
  UI.loPrev = null;       // une saisie interrompue par le redessin n'a plus de valeur d'avant à rendre
  CMP.small = colW(col) < 900;
  col.innerHTML = `<div class="ar-form"><span data-i18n="ar.form2">${esc(t('ar.form2'))}</span><small data-i18n="ar.formSub2">${esc(t('ar.formSub2'))}</small></div><div id="col-route"></div>${boxHtml('cmp', t('sec.cmp'), '', su && su.u.type === '' ? `<p class="ui-note fc-notype">${esc(t('u.notype'))}</p>` : su ? cmpHtml(su) : `<p class="ui-note">${esc(t(S.flights[S.sel.f] && !S.flights[S.sel.f].units.length ? 'cmp.nounit' : 'cmp.pick'))}</p>`)}<div id="col-presets"></div>`;
  if (CMP.ro) { CMP.ro.disconnect(); CMP.ro = null; }
  const wrap = document.getElementById('cmp-wrap');
  if (su && su.u.type !== '' && wrap && typeof ResizeObserver === 'function') {      // si la colonne passe de part et d'autre de 900 px (rotation d'une tablette), l'emport se redessine dans l'autre mode
    CMP.ro = new ResizeObserver(() => { if ((colW(col) < 900) !== CMP.small) renderRight(); else cmpDraw(); });
    CMP.ro.observe(wrap);
  }
  cmpUpdate();
  document.getElementById('col-presets').innerHTML = presetsHtml();
  renderRouteBlock();
  renderKb();       // la boîte Kneeboard suit le groupe choisi
}

// ---------- La boîte Kneeboard (lot mp-kneeboard) : posée sous « Groupes », propre au groupe choisi ----------
// Une ligne = une page : { id, src, …, title }, dans f.kneeboard (la fiche partagée flight_set_v1 : le fichier de travail, l'exemple et « Restaurer » la portent comme routeLink ; un groupe sans page n'a pas la clé).
// src : 'bg' (une page du Briefing Generator, { page }) et 'dg' (une page d'une datacard, { card : gsId ou rang, cs : l'indicatif, page }), faites à l'export, par l'outil, au travers du shell (MP_KB_TOOL) ;
//       'ac' (une page de DCS Airfield Charts, { theatre, edition, fiche, fichier }), 'pdf' et 'img' : leur image est gardée dans ce navigateur (IndexedDB mp_kneeboard_v1, magasin pages, { id, jpeg, title }) ;
//       'sent' (envoyée du BG, du DG ou du Route Planner par « Vers le kneeboard », { tool }) : l'image en mémoire de ce module seulement (KB.mem), perdue au rechargement.
// Aucun geste de ce module n'efface une image : le shell fait le ménage à son démarrage (suiteKbClean, suite_file_block.py). Toutes les pages partent en JPEG 1 414 × 2 000 (A4 portrait), qualité 0,9.
const KB_SRCS = ['bg', 'dg', 'ac', 'pdf', 'img', 'sent'], KB_KEPT = ['ac', 'pdf', 'img'];
const KB_W = 1414, KB_H = 2000, KB_Q = 0.9, KB_PDF_MAX = 40, KB_TITLE_MAX = 40;
const KB_DB = 'mp_kneeboard_v1', KB_STORE = 'pages';
const KB_TOOL_NAME = { bg: 'Briefing Generator', dg: 'Datacard Generator', rp: 'Route Planner' };
const KB_SIGLE = { bg: 'BG', dg: 'DG', rp: 'RP', ac: 'AC', pdf: 'PDF', img: 'IMG' };
// « + Charts… » : la fenêtre des pages de DCS Airfield Charts (adresse, index, recherche, terrains, textes) est le bloc commun charts_pick_block.py (cp*), que le Briefing Generator partage
// mem : id → JPEG des pages envoyées ; have : id → true (l'image est dans ce navigateur) | false (absente), sans entrée tant qu'elle n'est pas lue ; url : id → URL de la vignette ;
// reading : les lectures en cours ; busy : l'export du paquet ; dgBusy : un rendu de vignette de datacard en cours ; md : la fenêtre ouverte (pour « + Charts… », l'index est celui du bloc commun : cpIndex, mis en cache une fois par session)
const KB = { db: null, mem: new Map(), have: new Map(), url: new Map(), reading: new Set(), busy: false, dgBusy: false, md: null, paint: 0, pdf: null };

// Le nom d'une page dans le paquet et dans la mission : <groupe>_<nn>_<titre>.jpg, en ASCII (accents retirés, tout autre caractère qu'une lettre, un chiffre, - ou _ devient _ ; le titre coupé à 40 caractères)
function kbAscii(s) { return String(s).normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^A-Za-z0-9_-]/gu, '_'); }
function kbFileName(g, nn, title) { return kbAscii(g) + '_' + String(nn).padStart(2, '0') + '_' + kbAscii(title).slice(0, KB_TITLE_MAX) + '.jpg'; }
function kbLines(f) { return isObj(f) && Array.isArray(f.kneeboard) ? f.kneeboard : []; }
function kbSetLines(f, lines) { if (lines.length) f.kneeboard = lines; else delete f.kneeboard; }
// Les lignes d'un groupe lu (fiche, fichier de travail) : un tableau d'objets d'identifiant non vide et de source connue ; une clé de plus sur une ligne est gardée
function kbCleanLines(raw) {
  if (!Array.isArray(raw)) return [];
  return raw.filter(l => isObj(l) && typeof l.id === 'string' && l.id !== '' && KB_SRCS.indexOf(l.src) >= 0).map(l => {
    const o = {};
    Object.keys(l).forEach(k => { if (uiKeyOk(k)) o[k] = l[k]; });
    o.title = str(l.title);
    return o;
  });
}
function kbNewId() {
  try { const a = new Uint32Array(3); crypto.getRandomValues(a); return 'kb' + Array.prototype.map.call(a, x => x.toString(36)).join(''); }
  catch (e) { return 'kb' + Date.now().toString(36) + Math.random().toString(36).slice(2); }
}
function kbSel() { const f = S.flights[S.sel.f]; return f ? { f: f, fi: S.sel.f } : null; }
function kbTypes(f) { return flightTypes(f).map(gameAircraftName).join(', '); }
function kbInShell() { try { return window.parent !== window && typeof window.parent.MP_KB_TOOL === 'function'; } catch (e) { return false; } }

// ----- Le stockage des images gardées (IndexedDB) : jamais requis, une erreur se lit comme une image absente -----
function kbDb() {
  if (KB.db) return KB.db;
  const p = new Promise((res, rej) => {
    let rq;
    try { rq = indexedDB.open(KB_DB, 1); } catch (e) { rej(e); return; }
    rq.onupgradeneeded = () => { const db = rq.result; if (!db.objectStoreNames.contains(KB_STORE)) db.createObjectStore(KB_STORE, { keyPath: 'id' }); };
    rq.onsuccess = () => { const db = rq.result; db.onversionchange = () => { db.close(); if (KB.db === p) KB.db = null; }; res(db); };
    rq.onerror = () => rej(rq.error || new Error('idb'));
    rq.onblocked = () => rej(new Error('idb'));
  });
  KB.db = p;
  p.catch(() => { if (KB.db === p) KB.db = null; });
  return p;
}
function kbIdb(mode, fn) {
  return kbDb().then(db => new Promise((res, rej) => {
    const tx = db.transaction(KB_STORE, mode), rq = fn(tx.objectStore(KB_STORE));
    let out;
    rq.onsuccess = () => { out = rq.result; };
    tx.oncomplete = () => res(out);
    tx.onerror = tx.onabort = () => rej(tx.error || new Error('idb'));
  }));
}
function kbGet(id) { return kbIdb('readonly', st => st.get(id)).then(v => (isObj(v) && v.jpeg instanceof Blob ? v : null), () => null); }
function kbPut(id, jpeg, title) { return kbIdb('readwrite', st => st.put({ id: id, jpeg: jpeg, title: title })).then(() => true, () => false); }
function kbSetImage(id, blob) {
  const old = KB.url.get(id);
  if (old) URL.revokeObjectURL(old);
  if (blob) KB.url.set(id, URL.createObjectURL(blob)); else KB.url.delete(id);
}
// Les images gardées des lignes de tous les groupes qui ne sont pas encore lues : lues une fois ; à la fin, la boîte, les cartes et la barre suivent
function kbCheck() {
  S.flights.forEach(f => kbLines(f).forEach(l => {
    if (KB_KEPT.indexOf(l.src) < 0 || KB.have.has(l.id) || KB.reading.has(l.id)) return;
    KB.reading.add(l.id);
    kbGet(l.id).then(v => {
      KB.reading.delete(l.id);
      KB.have.set(l.id, !!v);
      kbSetImage(l.id, v ? v.jpeg : null);
      kbPaintSoon();
    });
  }));
}
function kbPaintSoon() {
  if (KB.paint) return;
  KB.paint = setTimeout(() => { KB.paint = 0; renderKb(); paintKbLines(); refreshBar(); if (RV.on) rvPaintSummary(); }, 0);
}
// Une ligne sans son image : gardée mais absente de ce navigateur, ou envoyée et perdue (rechargement)
function kbMissing(l) { return KB_KEPT.indexOf(l.src) >= 0 ? KB.have.get(l.id) === false : (l.src === 'sent' && !KB.mem.has(l.id)); }
function kbMissingText(k) { return k ? (k === 1 ? t('kb.missing.one') : tf('kb.missing', k)) : ''; }
// Deux groupes dont les pages porteraient le même nom (« Élan » et « Elan ») : [a, b, g] pour le premier couple dont l'un au moins a des pages, sinon null
function kbDupNames() {
  const seen = {};
  for (let fi = 0; fi < S.flights.length; fi++) {
    const f = S.flights[fi], lab = flightLabel(f, fi), g = kbAscii(lab);
    if (has(seen, g) && (kbLines(f).length || kbLines(seen[g].f).length)) return [seen[g].lab, lab, g];
    if (!has(seen, g) || !kbLines(seen[g].f).length) seen[g] = { f: f, lab: lab };
  }
  return null;
}
// Les pages du paquet : n lignes en tout, k sans leur image (exportées sans elles)
function kbCount() {
  let n = 0, k = 0;
  S.flights.forEach(f => kbLines(f).forEach(l => { n++; if (kbMissing(l)) k++; }));
  return { n: n, k: k };
}

// ----- Le dessin de la boîte et de la ligne de la carte du groupe -----
function kbSum() {
  const s = kbSel();
  if (!s) return '';
  const n = kbLines(s.f).length;
  return uiJoin([n === 1 ? t('kb.pages.one') : tf('kb.pages.many', n), kbTypes(s.f)]);
}
function kbDest(f, fi) {
  const n = kbLines(f).length, g = kbAscii(flightLabel(f, fi)), ty = kbTypes(f);
  return n === 0 ? t('kb.dest.none') : (n === 1 ? tf('kb.dest.one', ty, g) : tf('kb.dest.many', ty, g, String(n).padStart(2, '0')));
}
// L'état d'une ligne : { sigle, text, warn, url, dashed }
function kbState(l) {
  if (l.src === 'bg' || l.src === 'dg') return { sigle: KB_SIGLE[l.src], text: tf('kb.s.export', KB_TOOL_NAME[l.src]), warn: false, url: '', dashed: false };
  if (l.src === 'sent') {
    const tool = KB_TOOL_NAME[l.tool] || KB_TOOL_NAME.bg, mem = KB.mem.has(l.id);
    return { sigle: KB_SIGLE[l.tool] || 'BG', text: tf(mem ? 'kb.s.sent' : 'kb.s.lost', tool), warn: true, url: mem ? (KB.url.get(l.id) || '') : '', dashed: true };
  }
  const src = t('kb.src.' + l.src);
  if (KB.have.get(l.id) === false) return { sigle: KB_SIGLE[l.src], text: tf('kb.s.absent', src), warn: true, url: '', dashed: false };
  return { sigle: KB_SIGLE[l.src], text: tf(l.src === 'img' ? 'kb.s.kept.f' : 'kb.s.kept', src), warn: false, url: KB.url.get(l.id) || '', dashed: false };
}
function kbRowHtml(l, i, n) {
  const st = kbState(l), off1 = KB.busy ? ' aria-disabled="true"' : '', b = (act, key, glyph, off) => `<button type="button" class="kb-b" data-act="${act}" aria-label="${esc(t(key))}" title="${esc(t(key))}"${off ? ' disabled' : ''}>${glyph}</button>`;
  return `<li class="kb-row" data-kb="${esc(l.id)}"><span class="kb-n">${pad2(i + 1)}</span><span class="kb-th${st.dashed ? ' mem' : ''}" data-act="kb-view"${off1}>${st.url ? `<img src="${esc(st.url)}" alt="">` : esc(st.sigle)}</span>
      <div class="kb-tx" data-act="kb-view" role="button" tabindex="0"${off1}><div class="kb-t">${esc(l.title)}</div><div class="kb-s${st.warn ? ' warn' : ''}">${esc(st.text)}</div></div>
      <div class="kb-ctl">${b('kb-up', 'kb.up', '↑', i === 0)}${b('kb-down', 'kb.down', '↓', i === n - 1)}${b('kb-rm', 'kb.rm', '✕', false)}</div></li>`;
}
function kbInner(f, fi) {
  const L = kbLines(f), shell = kbInShell(), busy = KB.busy ? ' disabled' : '';
  const add = (act, key) => `<button type="button" class="miz-btn fc-small" data-act="${act}"${busy}>${esc(t(key))}</button>`;
  return `<div class="kb-dest">${esc(kbDest(f, fi))}</div>${L.length ? `<ol class="kb-list">${L.map((l, i) => kbRowHtml(l, i, L.length)).join('')}</ol>` : ''}
    <div class="kb-add">${shell ? add('kb-bg', 'kb.add.bg') + add('kb-dg', 'kb.add.dg') : ''}${add('kb-ac', 'kb.add.ac')}${add('kb-file', 'kb.add.file')}</div>
    <p class="kb-note">${esc(t('kb.note'))}</p>`;
}
function renderKb() {
  const host = document.getElementById('col-kb');
  if (!host) return;
  const s = kbSel();
  kbCheck();
  host.innerHTML = s ? boxHtml('kb', t('sec.kb'), ` <span class="fc-count">· ${esc(flightLabel(s.f, s.fi))}</span>`, kbInner(s.f, s.fi)) : '';
  boxArSync();
  boxSync();
  kbvFollow();
}
function kbLineHtml(f) {
  const n = kbLines(f).length;
  return `<div class="fc-route fc-kbline${n ? '' : ' none'}"><span class="kb-mini" aria-hidden="true"></span><span class="fc-route-t">${esc(n === 0 ? t('kb.line.none') : (n === 1 ? t('kb.line.one') : tf('kb.line.many', n)))}</span><button type="button" class="fc-see" data-act="see-kb">${esc(t('kb.see'))}</button></div>`;
}
function paintKbLines() {
  S.flights.forEach((f, fi) => {
    const el = flightEl(fi), line = el && el.querySelector('.fc-kbline');
    if (line) line.outerHTML = kbLineHtml(f);
  });
}
// Un geste sur les lignes : la boîte, la ligne de la carte, la barre ; la fiche s'écrit sans attendre ; focus : le bouton à reprendre (même ligne, même geste)
function kbChanged(focus) {
  renderKb();
  paintKbLines();
  refreshBar();
  commitNow();
  if (focus) {
    const row = document.querySelector(`#blk-kb .kb-row[data-kb="${focus.id}"]`), b = row && row.querySelector(`[data-act="${focus.act}"]`);
    const el = b && !b.disabled ? b : (row ? row.querySelector('.kb-b:not([disabled])') : document.querySelector('#blk-kb .kb-add .miz-btn'));
    if (el) try { el.focus({ preventScroll: true }); } catch (e) { /* le focus est facultatif */ }
  }
}
function kbRowAct(b, act) {
  const s = kbSel(), row = b.closest('.kb-row');
  if (!s || !row || KB.busy) return;
  const L = kbLines(s.f).slice(), i = L.findIndex(l => l.id === row.getAttribute('data-kb'));
  if (i < 0) return;
  if (act === 'kb-rm') {       // ✕ retire la ligne ; l'image gardée reste (le ménage du shell, au démarrage suivant)
    const next = L[i + 1] || L[i - 1];
    L.splice(i, 1);
    kbSetLines(s.f, L);
    kbChanged(next ? { id: next.id, act: 'kb-rm' } : { id: '', act: '' });
    return;
  }
  const j = act === 'kb-up' ? i - 1 : i + 1;
  if (j < 0 || j >= L.length) return;
  const x = L[i]; L[i] = L[j]; L[j] = x;
  kbSetLines(s.f, L);
  kbChanged({ id: x.id, act: act });
}
// De nouvelles lignes au bout de la liste du groupe choisi
function kbAppend(f, lines) {
  if (!lines.length) return;
  kbSetLines(f, kbLines(f).concat(lines));
  kbChanged(null);
}

// ----- L'aperçu d'une page : toucher la vignette ou le titre d'une ligne ouvre la page telle qu'elle partira dans le paquet (JPEG 1 414 × 2 000), dans une fenêtre de suite (.ui-modal) ; Précédente / Suivante
// (et les flèches ← →) parcourent les pages du groupe. Les pages gardées et envoyées montrent leur image (celle de la vignette, KB.url) ; celles du BG et du DG sont rendues à l'ouverture par le shell (MP_KB_TOOL, op 'render'),
// puis mises en JPEG comme à l'export : leur URL d'objet n'est pas gardée (révoquée au changement de page et à la fermeture). Rien ne change dans le travail. Échap, la croix et le retour du téléphone ferment (ui_block, le shell).
// Un seul rendu à la fois (KBV.busy) : un rendu en cours n'est jamais doublé ; à son retour, s'il n'est plus celui de la page courante, seule la page courante est rendue ; fermer l'aperçu n'en lance aucun.
// L'aperçu suit la boîte (kbvFollow, depuis renderKb) : il retrouve sa page par son id, se redessine, ou se ferme si elle a disparu.
// md : { el, f (le groupe), i (le rang de la page), id (l'id de la page montrée), from (l'id de la ligne d'où l'on vient), opener, at, url (l'URL d'objet de la page rendue), sig (ce que la scène montre), need (un rendu attend la page courante) }
const KBV = { md: null, busy: false };
function kbvFree() {
  const md = KBV.md;
  if (md && md.url) { URL.revokeObjectURL(md.url); md.url = ''; }
}
// Une page du BG ou du DG, rendue par le shell : le PNG, ou la raison pour laquelle elle ne se rend pas ('nothing', 'page', 'card')
async function kbvRender(l) {
  try {
    if (l.src === 'bg') {
      const r = await window.parent.MP_KB_TOOL('bg', { op: 'render', pages: [Number(l.page)] });
      if (!r || r.err || !Array.isArray(r.pngs)) return { why: 'nothing' };
      return r.pngs[0] ? { png: r.pngs[0] } : { why: 'page' };
    }
    const r = await window.parent.MP_KB_TOOL('dg', { op: 'render', items: [{ card: l.card, cs: l.cs, page: Number(l.page) }] });
    if (!r || r.err || !Array.isArray(r.pngs)) return { why: 'nothing' };
    if (r.pngs[0]) return { png: r.pngs[0] };
    const e = Array.isArray(r.res) ? r.res[0] : null;
    return { why: e === 'card' ? 'card' : (e === 'page' ? 'page' : 'nothing') };
  } catch (e) { return { why: 'nothing' }; }
}
// Ce que la scène montre d'une ligne : change quand la page, son état ou son image change (pas quand seul le texte de l'en-tête change)
function kbvSig(l) {
  return [l.id, l.src, l.page, l.card, l.cs, kbInShell() ? 1 : 0, kbMissing(l) ? 1 : 0, KB.url.get(l.id) || ''].join('|');
}
function kbvMsg(md, text) { const p = document.createElement('p'); p.className = 'kbv-msg'; p.textContent = text; md.el.querySelector('.kbv-stage').replaceChildren(p); }
function kbvPic(md, l, url) { const im = document.createElement('img'); im.alt = l.title; im.src = url; md.el.querySelector('.kbv-stage').replaceChildren(im); }
// Le rendu de la page courante du BG ou du DG : un seul à la fois ; s'il revient périmé, on rend la page courante, et elle seule
async function kbvRun() {
  if (KBV.busy || !KBV.md) return;
  const md = KBV.md, l0 = kbLines(md.f)[md.i], sig = md.sig;
  if (!l0) return;
  KBV.busy = true;
  let jpeg = null, why = 'nothing';
  try {
    const r = await kbvRender(l0);
    why = r.why || 'nothing';
    if (r.png && KBV.md === md && md.sig === sig) { try { jpeg = await kbJpegOf(r.png); } catch (e) { why = 'nothing'; } }
  } finally { KBV.busy = false; }
  if (!KBV.md) return;                            // fermé : rien n'est lancé
  if (KBV.md !== md || md.sig !== sig) { if (KBV.md.need) kbvRun(); return; }       // périmé : la page courante seulement
  md.need = false;
  if (!jpeg) { kbvMsg(md, tf('kb.v.fail', t('kb.why.' + why))); return; }
  md.url = URL.createObjectURL(jpeg);
  kbvPic(md, l0, md.url);
}
// Dessine l'aperçu : l'en-tête et la navigation toujours ; la scène seulement si ce qu'elle montre a changé
function kbvShow() {
  const md = KBV.md;
  if (!md) return;
  const L = kbLines(md.f);
  if (S.flights.indexOf(md.f) < 0 || md.i < 0 || md.i >= L.length) { kbvClose(); return; }
  const l = L[md.i], st = kbState(l), el = md.el, prev = el.querySelector('.kbv-prev'), next = el.querySelector('.kbv-next');
  md.id = l.id;
  el.querySelector('.kbv-n').textContent = pad2(md.i + 1);
  el.querySelector('.kbv-t').textContent = l.title;
  el.querySelector('.kbv-s').textContent = st.text + t('kb.v.pkg');
  prev.textContent = t('kb.v.prev'); next.textContent = t('kb.v.next');
  prev.disabled = md.i === 0; next.disabled = md.i === L.length - 1;
  el.querySelector('.kbv-pos').textContent = (md.i + 1) + ' / ' + L.length;
  el.querySelector('.ui-close').setAttribute('aria-label', t('fn.close'));
  if (!prev.disabled || !next.disabled) { const a = document.activeElement; if (a && a.disabled) (prev.disabled ? next : prev).focus({ preventScroll: true }); }
  const sig = kbvSig(l);
  if (sig === md.sig) return;
  md.sig = sig; md.need = false;
  kbvFree();
  if (l.src === 'bg' || l.src === 'dg') {
    if (!kbInShell()) { kbvMsg(md, t('kb.v.shell')); return; }
    kbvMsg(md, t('kb.v.render'));
    md.need = true;
    kbvRun();
    return;
  }
  if (kbMissing(l)) { kbvMsg(md, t(l.src === 'sent' ? 'kb.v.lost' : 'kb.v.absent')); return; }
  const url = KB.url.get(l.id);
  if (url) { kbvPic(md, l, url); return; }
  kbvMsg(md, t('kb.v.render'));       // une page gardée dont l'image n'est pas encore lue (kbCheck) : posé une fois ; l'image arrivée, renderKb (kbPaintSoon) redessine par kbvFollow
}
// La boîte a changé (lignes, langue, page reçue, image lue) : l'aperçu ouvert retrouve sa page par son id ; elle a disparu : il se ferme
function kbvFollow() {
  const md = KBV.md;
  if (!md) return;
  const L = kbLines(md.f), i = S.flights.indexOf(md.f) < 0 ? -1 : L.findIndex(l => l.id === md.id);
  if (i < 0) { kbvClose(); return; }
  md.i = i;
  kbvShow();
}
function kbvStep(d) {
  const md = KBV.md;
  if (!md) return;
  const n = kbLines(md.f).length, j = md.i + d;
  if (j < 0 || j >= n) return;
  md.i = j;
  kbvShow();
}
function kbvKey(e) {
  if (!KBV.md || e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
  if (e.key === 'ArrowLeft') { e.preventDefault(); kbvStep(-1); } else if (e.key === 'ArrowRight') { e.preventDefault(); kbvStep(1); }
}
function kbvClose() {
  const md = KBV.md;
  if (!md) return;
  kbvFree();
  KBV.md = null;
  window.removeEventListener('keydown', kbvKey);
  md.el.remove();
  const row = document.querySelector(`#blk-kb .kb-row[data-kb="${CSS.escape(md.from)}"] .kb-tx`), o = row || md.opener;       // la ligne d'où l'on est venu (la boîte a pu être redessinée)
  if (o && o.isConnected && o.focus && !o.disabled) { try { o.focus({ preventScroll: true }); } catch (e) { /* le focus est facultatif */ } }
}
function kbvOpen(id, opener) {
  const s = kbSel();
  if (!s || KB.busy || KBV.md) return;
  const i = kbLines(s.f).findIndex(l => l.id === id);
  if (i < 0) return;
  const el = document.createElement('div');
  el.className = 'ui-modal'; el.id = 'kbv-modal';
  el.setAttribute('role', 'dialog'); el.setAttribute('aria-modal', 'true'); el.setAttribute('aria-labelledby', 'kbv-head');
  el.innerHTML = `<div class="ui-backdrop"></div><div class="ui-panel kbv-panel" role="document"><button type="button" class="ui-close" aria-label="">&times;</button>
    <div class="kbv-head" id="kbv-head"><span class="kbv-n"></span><span class="kbv-t"></span><span class="kbv-s"></span></div>
    <div class="kbv-stage" aria-live="polite"></div>
    <div class="kbv-nav"><button type="button" class="ui-btn kbv-prev"></button><span class="kbv-pos"></span><button type="button" class="ui-btn kbv-next"></button></div></div>`;
  document.body.appendChild(el);
  KBV.md = { el: el, f: s.f, i: i, id: id, from: id, opener: opener || document.activeElement, at: performance.now(), url: '', sig: '', need: false };
  el.querySelector('.ui-close').addEventListener('click', kbvClose);
  el.querySelector('.ui-backdrop').addEventListener('click', () => { if (KBV.md && performance.now() - KBV.md.at > 400) kbvClose(); });
  el.querySelector('.kbv-prev').addEventListener('click', () => kbvStep(-1));
  el.querySelector('.kbv-next').addEventListener('click', () => kbvStep(1));
  window.addEventListener('keydown', kbvKey);
  kbvShow();
  const first = el.querySelector('.kbv-next:not(:disabled)') || el.querySelector('.kbv-prev:not(:disabled)') || el.querySelector('.ui-close');
  first.focus({ preventScroll: true });
}

// ----- Les images : tout part en JPEG 1 414 × 2 000, la page entière tenue dans le format, centrée sur fond blanc -----
function kbJpeg(src, w, h) {
  const c = document.createElement('canvas');
  c.width = KB_W; c.height = KB_H;
  const x = c.getContext('2d');
  x.fillStyle = '#ffffff';
  x.fillRect(0, 0, KB_W, KB_H);
  const s = Math.min(KB_W / w, KB_H / h), dw = Math.max(1, Math.round(w * s)), dh = Math.max(1, Math.round(h * s));
  x.imageSmoothingEnabled = true;
  x.imageSmoothingQuality = 'high';
  x.drawImage(src, Math.round((KB_W - dw) / 2), Math.round((KB_H - dh) / 2), dw, dh);
  return new Promise((res, rej) => c.toBlob(b => (b ? res(b) : rej(new Error('jpeg'))), 'image/jpeg', KB_Q));
}
// Une image décodée par le navigateur : un ImageBitmap, ou à défaut une <img> ; une erreur si rien ne se décode
async function kbDecode(blob) {
  try { const bm = await createImageBitmap(blob); return { img: bm, w: bm.width, h: bm.height }; } catch (e) { /* l'<img> en second */ }
  const url = URL.createObjectURL(blob);
  try {
    const img = new Image();
    await new Promise((res, rej) => { img.onload = res; img.onerror = rej; img.src = url; });
    if (!(img.naturalWidth > 0 && img.naturalHeight > 0)) throw new Error('image');
    return { img: img, w: img.naturalWidth, h: img.naturalHeight };
  } finally { URL.revokeObjectURL(url); }
}
async function kbJpegOf(blob) { const d = await kbDecode(blob); return kbJpeg(d.img, d.w, d.h); }

// ----- PDF.js, embarqué inerte (<script type="text/plain">, fin de page) : la bibliothèque et son travailleur importés par blob: au premier PDF ; le travailleur tourne dans la page (globalThis.pdfjsWorker), sans Worker -----
function kbLibText(id) { const el = document.getElementById(id); if (!el) throw new Error('pdf.js'); return el.textContent; }
function kbPdfLib() {
  if (KB.pdf) return KB.pdf;
  const p = (async () => {
    const lu = URL.createObjectURL(new Blob([kbLibText('lib-pdfjs')], { type: 'text/javascript' }));
    let L;
    try { L = await import(lu); } finally { URL.revokeObjectURL(lu); }
    const wu = URL.createObjectURL(new Blob([kbLibText('lib-pdfjs-worker')], { type: 'text/javascript' }));
    globalThis.pdfjsWorker = await import(wu);
    L.GlobalWorkerOptions.workerSrc = wu;
    return L;
  })();
  KB.pdf = p;
  p.catch(() => { if (KB.pdf === p) KB.pdf = null; });
  return p;
}
// Les pages d'un PDF, en JPEG : { pages: [Blob], n } (les 40 premières au plus) ; une erreur si le PDF ne se lit pas
async function kbPdfPages(buf) {
  const L = await kbPdfLib();
  const doc = await L.getDocument({ data: new Uint8Array(buf), isEvalSupported: false }).promise;
  try {
    const n = doc.numPages, out = [];
    for (let i = 1; i <= Math.min(n, KB_PDF_MAX); i++) {
      const pg = await doc.getPage(i), v0 = pg.getViewport({ scale: 1 }), vp = pg.getViewport({ scale: Math.min(KB_W / v0.width, KB_H / v0.height) });
      const c = document.createElement('canvas');
      c.width = Math.max(1, Math.round(vp.width)); c.height = Math.max(1, Math.round(vp.height));
      await pg.render({ canvas: c, viewport: vp }).promise;
      out.push(await kbJpeg(c, c.width, c.height));
    }
    return { pages: out, n: n };
  } finally { try { doc.destroy(); } catch (e) { /* rien à libérer */ } }
}

// ----- « + Fichier… » : des images et des PDF, plusieurs à la fois ; aucune requête -----
async function kbFiles(files) {
  const s = kbSel();
  if (!s || !files.length) return;
  const f = s.f;
  for (const file of files) {
    const lines = [];       // les lignes d'un fichier s'écrivent dès qu'il est lu
    let buf = null;
    try { buf = await file.arrayBuffer(); } catch (e) { buf = null; }
    const head = buf ? new Uint8Array(buf, 0, Math.min(5, buf.byteLength)) : null;
    const isPdf = /\.pdf$/i.test(file.name) || (head && String.fromCharCode.apply(null, Array.from(head)) === '%PDF-');
    try {
      if (!buf) throw new Error('read');
      if (isPdf) {
        const r = await kbPdfPages(buf);
        for (let i = 0; i < r.pages.length; i++) {
          const id = kbNewId(), title = tf('kb.t.pdf', file.name, i + 1, r.n);
          if (!await kbPut(id, r.pages[i], title)) { showToast(tf('kb.put.fail', title), { type: 'err', ms: 6000 }); continue; }
          KB.have.set(id, true); kbSetImage(id, r.pages[i]);
          lines.push({ id: id, src: 'pdf', title: title });
        }
        if (r.n > KB_PDF_MAX) showToast(tf('kb.pdf.max', file.name, r.n), { type: 'err', ms: 6000 });
      } else {
        const jpeg = await kbJpegOf(new Blob([buf], { type: file.type || 'application/octet-stream' })), id = kbNewId();
        if (await kbPut(id, jpeg, file.name)) {
          KB.have.set(id, true); kbSetImage(id, jpeg);
          lines.push({ id: id, src: 'img', title: file.name });
        } else showToast(tf('kb.put.fail', file.name), { type: 'err', ms: 6000 });
      }
    } catch (e) {
      console.warn('[FC] kneeboard : fichier illisible', file.name, e);
      showToast(tf('kb.file.bad', file.name), { type: 'err', ms: 6000 });
    }
    if (S.flights.indexOf(f) >= 0) kbAppend(f, lines);
  }
}

// ----- La fenêtre du kneeboard (une .ui-modal) : + Briefing, + Datacard, + Charts… -----
function kbModalOpen(o) {
  const m = document.getElementById('kb-modal');
  KB.md = Object.assign(o, { opener: document.activeElement, at: performance.now(), busy: false });       // la fenêtre est l'objet même de l'appelant : ses fonctions (body, count, go) lisent ce que les gestes y écrivent
  document.getElementById('kb-title').textContent = o.title;
  document.getElementById('kb-close').setAttribute('aria-label', t('fn.close'));
  document.getElementById('kb-cancel').textContent = t('fn.cancel');
  document.querySelector('#kb-modal .ui-panel').classList.toggle('kb-acp', o.kind === 'ac');
  kbModalRender();
  m.hidden = false;
  const first = o.kind === 'ac' ? document.getElementById('kb-q') : document.getElementById('kb-go');
  if (first && !first.disabled) first.focus({ preventScroll: true }); else document.getElementById('kb-cancel').focus({ preventScroll: true });
}
function kbModalClose() {
  const m = document.getElementById('kb-modal'), md = KB.md;
  if (!m || m.hidden) return;
  m.hidden = true;
  KB.md = null;
  document.getElementById('kb-body').textContent = '';
  if (md && md.seen) md.seen.forEach(urls => urls.forEach(u => { if (u) URL.revokeObjectURL(u); }));
  const o = md && md.opener;
  if (o && o.isConnected && o.focus && !o.disabled) { try { o.focus({ preventScroll: true }); } catch (e) { /* le focus est facultatif */ } }
}
function kbGoSync() {
  const md = KB.md, go = document.getElementById('kb-go');
  if (!md || !go) return;
  const n = md.count();
  go.textContent = n === 1 ? t('kb.go.one') : tf('kb.go.many', n);
  go.disabled = n === 0 || md.busy;
}
function kbModalRender() {
  const md = KB.md;
  if (!md) return;
  const body = document.getElementById('kb-body');
  body.innerHTML = md.body();
  if (md.kind === 'ac') cpThumbs(md, body);
  else if (md.kind === 'dg') kbDgThumbs(md);
  kbGoSync();
}
// « + Briefing » : la liste des pages du BG, lue par le shell ; « Toutes │ Choisir… », une ligne par page choisie
async function kbAddBg(btn) {
  const s = kbSel();
  if (!s || !kbInShell()) return;
  btn.disabled = true;
  const r = await window.parent.MP_KB_TOOL('bg', { op: 'list' });
  btn.disabled = false;
  if (!r || r.err || !Array.isArray(r.pages) || !r.pages.length) { showToast(tf('kb.list.none', KB_TOOL_NAME.bg), { type: 'err' }); return; }
  const name = str(r.name).trim() || t('kb.untitled');
  const md = { kind: 'bg', title: t('kb.bg.title'), all: true, pick: new Set(r.pages.map((p, i) => i + 1)), f: s.f };
  md.count = () => md.all ? r.pages.length : md.pick.size;
  md.body = () => `<div class="ui-field"><span class="ui-lbl" id="kb-pg-lbl">${esc(t('kb.pages'))}</span><div class="ui-seg" role="group" aria-labelledby="kb-pg-lbl">
      <button type="button" class="ui-seg-btn" data-kbm="all" aria-pressed="${md.all}">${esc(t('kb.all'))}</button><button type="button" class="ui-seg-btn" data-kbm="pick" aria-pressed="${!md.all}">${esc(t('kb.pick'))}</button></div>
      <div class="kb-pick"${md.all ? ' hidden' : ''}>${r.pages.map((p, i) => `<label class="kb-pk"><input type="checkbox" data-kbp="${i + 1}"${md.pick.has(i + 1) ? ' checked' : ''}><span class="kb-pk-n">${pad2(i + 1)}</span><span>${esc(str(p.hint) || '—')}</span></label>`).join('')}</div></div>`;
  md.go = () => {
    const pages = md.all ? r.pages.map((p, i) => i + 1) : Array.from(md.pick).sort((a, b) => a - b);
    return pages.map(i => ({ id: kbNewId(), src: 'bg', page: i, title: tf('kb.t.bg', name, i) }));
  };
  kbModalOpen(md);
}
// « + Datacard » : la carte d'un vol du DG (celle que la fiche lie au groupe, sinon la première), toutes ses pages, dans le mode qu'affiche le DG
async function kbAddDg(btn) {
  const s = kbSel();
  if (!s || !kbInShell()) return;
  btn.disabled = true;
  const r = await window.parent.MP_KB_TOOL('dg', { op: 'list' });
  btn.disabled = false;
  const cards = r && Array.isArray(r.cards) ? r.cards.filter(c => c.n > 0) : [];
  if (!cards.length) { showToast(tf('kb.list.none', KB_TOOL_NAME.dg), { type: 'err' }); return; }
  const k0 = cards.findIndex(c => c.gsId !== '' && c.gsId === s.f.fcId);
  const md = { kind: 'dg', title: t('kb.dg.title'), k: k0 >= 0 ? k0 : 0, f: s.f, cards: cards, seen: new Map() };
  md.count = () => cards[md.k].n;
  md.body = () => `<div class="ui-field"><span class="ui-lbl" id="kb-dg-lbl">${esc(t('kb.dg.card'))}</span><div class="kb-cards" role="radiogroup" aria-labelledby="kb-dg-lbl">${cards.map((c, i) =>
      `<label class="kb-pk"><input type="radio" name="kb-dg" data-kbc="${i}"${i === md.k ? ' checked' : ''}><span>${esc(c.n === 1 ? tf('kb.dg.opt.one', c.label) : tf('kb.dg.opt', c.label, c.n))}</span></label>`).join('')}</div></div>`;
  md.go = () => {
    const c = cards[md.k], out = [];
    for (let i = 1; i <= c.n; i++) out.push({ id: kbNewId(), src: 'dg', card: c.ref, cs: c.cs, page: i, title: tf('kb.t.dg', c.label, i, c.n) });
    return out;
  };
  kbModalOpen(md);
}
// Les vignettes de la datacard choisie, sous sa rangée : md.seen : rang de la carte → une entrée par page, undefined (à rendre), null (en échec) ou l'URL d'objet de son image (révoquée à la fermeture)
function kbDgThumbs(md) {
  const body = document.getElementById('kb-body'), row = body.querySelector(`[data-kbc="${md.k}"]`);
  const old = body.querySelector('.kb-dgp');
  if (old) old.remove();
  if (!row) return;
  const n = md.cards[md.k].n;
  if (!md.seen.has(md.k)) md.seen.set(md.k, new Array(n).fill(undefined));
  const box = document.createElement('div');
  box.className = 'kb-acp-l kb-dgp';
  box.innerHTML = md.seen.get(md.k).map((u, i) => `<div class="kb-acpg"><span class="kb-acpp">${i + 1}</span><span class="kb-acpc">${esc(tf('kb.dg.page', i + 1))}</span></div>`).join('');
  row.closest('label').after(box);
  md.seen.get(md.k).forEach((u, i) => { if (u) box.querySelectorAll('.kb-acpp')[i].appendChild(cpImg(u)); });
  kbDgRun();
}
// Les pages de la carte choisie, rendues par le shell une à une ; la fenêtre fermée ou la carte changée, le rendu en cours s'ignore
async function kbDgRun() {
  if (KB.dgBusy) return;
  KB.dgBusy = true;
  try {
    for (;;) {
      const md = KB.md;
      if (!md || md.kind !== 'dg') return;
      const k = md.k, c = md.cards[k], urls = md.seen.get(k), i = urls ? urls.findIndex(u => u === undefined) : -1;
      if (i < 0) return;
      const r = await kbvRender({ src: 'dg', card: c.ref, cs: c.cs, page: i + 1 });
      if (KB.md !== md || md.k !== k) continue;
      urls[i] = r.png ? URL.createObjectURL(r.png) : null;
      const frame = document.querySelectorAll('#kb-body .kb-dgp .kb-acpp')[i];
      if (urls[i] && frame) frame.appendChild(cpImg(urls[i]));
    }
  } finally { KB.dgBusy = false; }
}
// « + Charts… » : les pages que sert l'hôte de la suite (dcs-fiches-v1), au théâtre commun ; la fenêtre et la recherche sont celles du bloc commun (cp*)
function kbAddAc() {
  const s = kbSel();
  if (!s) return;
  const th = S.theatre;
  const md = Object.assign(cpNew(th), { kind: 'ac', title: cpT('kb.ac.title'), f: s.f });
  md.count = () => cpCount(md);
  md.body = () => cpBody(md);
  md.go = async () => {
    const edition = cpEdition(md), out = [];
    for (const x of cpSelected(md)) {
      const p = x.p, i = x.i;
      const jpeg = await kbJpegOf(await cpBlob(md.th, p)), id = kbNewId(), title = md.fiche + ' — ' + cpPageTitle(p, i);
      if (!await kbPut(id, jpeg, title)) { showToast(tf('kb.put.fail', title), { type: 'err', ms: 6000 }); continue; }       // pas gardée : pas de ligne
      KB.have.set(id, true); kbSetImage(id, jpeg);
      out.push({ id: id, src: 'ac', theatre: md.th, edition: edition, fiche: md.fiche, fichier: p.fichier, title: title });
    }
    return out;
  };
  kbModalOpen(md);
  cpLoad(md, () => KB.md === md, kbModalRender);
}
async function kbGo() {
  const md = KB.md;
  if (!md || md.busy || md.count() === 0) return;
  md.busy = true;
  kbGoSync();
  let lines = [];
  try { lines = await md.go(); }
  catch (e) {
    console.warn('[FC] kneeboard :', e);
    md.busy = false;
    if (KB.md === md) kbGoSync();
    showToast(md.kind === 'ac' ? cpT('kb.ac.fail') : t('kb.fail'), { type: 'err', ms: 6000 });
    return;
  }
  if (KB.md !== md) return;       // la fenêtre a été fermée pendant l'ajout : rien n'est ajouté (les images déjà gardées partiront au prochain ménage)
  kbModalClose();
  if (S.flights.indexOf(md.f) >= 0) kbAppend(md.f, lines);
}
function kbBind() {
  document.getElementById('kb-close').addEventListener('click', kbModalClose);
  document.getElementById('kb-cancel').addEventListener('click', kbModalClose);
  document.getElementById('kb-backdrop').addEventListener('click', () => { if (KB.md && performance.now() - KB.md.at > 400) kbModalClose(); });
  document.getElementById('kb-go').addEventListener('click', kbGo);
  const body = document.getElementById('kb-body');
  body.addEventListener('click', e => {
    const md = KB.md, b = e.target.closest ? e.target.closest('[data-kbm]') : null;
    if (!md || !b || md.busy) return;
    md.all = b.getAttribute('data-kbm') === 'all'; kbModalRender(); body.querySelector(`[data-kbm="${md.all ? 'all' : 'pick'}"]`).focus({ preventScroll: true });
  });
  body.addEventListener('change', e => {
    const md = KB.md, el = e.target;
    if (!md) return;
    if (el.hasAttribute('data-kbp')) { const i = Number(el.getAttribute('data-kbp')); if (el.checked) md.pick.add(i); else md.pick.delete(i); }
    else if (el.hasAttribute('data-kbc')) { md.k = Number(el.getAttribute('data-kbc')); kbDgThumbs(md); }
    kbGoSync();
  });
  cpBind(body, { md: () => KB.md, render: kbModalRender, change: kbGoSync });       // les gestes de « + Charts… » : le terrain, une page, la recherche (bloc commun)
  document.getElementById('fc-in-kb').addEventListener('change', e => { const files = Array.prototype.slice.call(e.target.files); e.target.value = ''; kbFiles(files); });
}

// ----- « Vers le kneeboard » : le shell porte ici les pages envoyées par le BG et le DG (en PNG) et les bandes de carte du Route Planner (en JPEG) ; elles vont au groupe choisi, en mémoire seulement.
// MP_KB_RECEIVE(null, null) dit seulement le groupe choisi : { group } ou { err: 'nogroup' }. Sinon { n, group }.
window.MP_KB_RECEIVE = function (tool, pages) {
  const s = kbSel();
  if (!s) return { err: 'nogroup' };
  const group = flightLabel(s.f, s.fi);
  if (!Array.isArray(pages)) return { group: group };
  return (async () => {
    const lines = [];
    for (const p of pages) {
      const jpeg = await kbJpegOf(p.png), id = kbNewId();
      KB.mem.set(id, jpeg); kbSetImage(id, jpeg);
      lines.push({ id: id, src: 'sent', tool: ['bg', 'dg', 'rp'].indexOf(tool) >= 0 ? tool : 'bg', title: str(p.title) });
    }
    if (S.flights.indexOf(s.f) >= 0) kbAppend(s.f, lines);
    return { n: lines.length, group: group };
  })();
};

// ----- L'export du paquet avec ses pages : un .zip (package.json à la racine, kneeboard/<nom>.jpg) -----
// Le plan : les lignes de chaque groupe, dans l'ordre ; n lignes, k sans image
function kbPlan() {
  const c = kbCount();
  return { n: c.n, k: c.k, zip: c.n - c.k > 0 };
}
// `over` : le texte se pose sur le bouton sans changer sa largeur, la barre garde son palier (le décompte d'avant s'efface)
function kbBusy(text, over) {
  const b = document.getElementById('btn-export');
  if (!b) return;
  const lbl = b.querySelector('.tb-btn-label');
  let top = b.querySelector('.tb-over');
  if (text && over) {
    if (lbl && b.hasAttribute('data-kb-label')) { lbl.textContent = b.getAttribute('data-kb-label'); b.removeAttribute('data-kb-label'); }
    if (!top) { top = document.createElement('span'); top.className = 'tb-over'; b.appendChild(top); }
    top.textContent = text;
    b.classList.add('tb-over-on');
    b.disabled = true; b.setAttribute('aria-busy', 'true');
    return;
  }
  if (top) { top.remove(); b.classList.remove('tb-over-on'); }
  if (text) {
    if (!b.hasAttribute('data-kb-label') && lbl) b.setAttribute('data-kb-label', lbl.textContent);
    if (lbl) lbl.textContent = text;
    b.disabled = true; b.setAttribute('aria-busy', 'true');
  } else {
    if (lbl && b.hasAttribute('data-kb-label')) lbl.textContent = b.getAttribute('data-kb-label');
    b.removeAttribute('data-kb-label'); b.removeAttribute('aria-busy'); b.disabled = false;
  }
}
// Le motif d'un arrêt, nommé par le groupe et la page
function kbStop(x, why) { return tf('kb.stop', x.g.label, pad2(x.nn), x.l.title, t('kb.why.' + why)); }
// La fabrication, commune au .zip et à la remise : le paquet, ses pages ([nom, image], dans l'ordre du paquet) et le compte des absentes ; null quand un arrêt ou « Annuler » n'écrit rien
async function kbMake() {
  // ce qui part est figé ici, avant la première attente : le paquet, les groupes et leurs lignes (un geste pendant le rendu ne change rien à ce paquet)
  const pkg = buildPackage(), groups = S.flights.map((f, fi) => ({ fcId: f.fcId, label: flightLabel(f, fi), lines: kbLines(f).map(l => Object.assign({}, l)) }));
  const all = [];       // { g, l, nn } : chaque ligne, dans l'ordre du paquet
  groups.forEach(g => g.lines.forEach((l, i) => all.push({ g: g, l: l, nn: i + 1 })));
  const total = all.length;
  let done = 0;
  kbBusy(tf('kb.busy', 0, total));
  // une Datacard à heure rouge : la question du DG, une fois par carte de chaque groupe ; « Annuler » n'écrit rien
  const dgs = all.filter(x => x.l.src === 'dg'), asked = new Set();
  if (dgs.length && kbInShell()) {       // hors du shell, la page ne se rend pas : l'arrêt plus bas le dit
    const r = await window.parent.MP_KB_TOOL('dg', { op: 'red', items: dgs.map(x => ({ card: x.l.card, cs: x.l.cs })) });
    const red = r && Array.isArray(r.red) ? r.red : [];
    for (let i = 0; i < dgs.length; i++) {
      const x = dgs[i], key = x.g.fcId + '|' + String(x.l.card);
      if (!Array.isArray(red[i]) || !red[i].length || asked.has(key)) continue;
      asked.add(key);
      if (!await askConfirm({ title: tf('kb.red.q', x.g.label, pad2(x.nn), red[i].join(', ')), verb: t('kb.red.go') })) return null;
    }
  }
  // les pages faites à l'export, rendues par leur outil (le shell les rend hors de l'écran) ; une page qui ne se rend plus arrête tout
  const png = new Map();       // la ligne → son PNG
  const bgs = all.filter(x => x.l.src === 'bg');
  if (bgs.length) {
    const nums = Array.from(new Set(bgs.map(x => Number(x.l.page)))).sort((a, b) => a - b);
    const r = kbInShell() ? await window.parent.MP_KB_TOOL('bg', { op: 'render', pages: nums }) : null;
    for (const x of bgs) {
      if (!r || r.err || !Array.isArray(r.pngs)) { showToast(kbStop(x, 'nothing'), { type: 'err', ms: 8000 }); return null; }
      const b = r.pngs[nums.indexOf(Number(x.l.page))];
      if (!b) { showToast(kbStop(x, 'page'), { type: 'err', ms: 8000 }); return null; }
      png.set(x.l, b);
    }
  }
  if (dgs.length) {
    const r = kbInShell() ? await window.parent.MP_KB_TOOL('dg', { op: 'render', items: dgs.map(x => ({ card: x.l.card, cs: x.l.cs, page: Number(x.l.page) })) }) : null;
    for (let i = 0; i < dgs.length; i++) {
      const x = dgs[i], e = r && Array.isArray(r.res) ? r.res[i] : null;
      if (!r || r.err || !Array.isArray(r.pngs)) { showToast(kbStop(x, 'nothing'), { type: 'err', ms: 8000 }); return null; }
      if (!r.pngs[i]) { showToast(kbStop(x, e === 'card' ? 'card' : (e === 'page' ? 'page' : 'nothing')), { type: 'err', ms: 8000 }); return null; }
      png.set(x.l, r.pngs[i]);
    }
  }
  // chaque page en JPEG ; une page gardée absente ou envoyée perdue part sans elle
  const pages = [];
  let missing = 0;
  for (let fi = 0; fi < groups.length; fi++) {
    const out = [], g = groups[fi].label;
    for (const l of groups[fi].lines) {
      let jpeg = null;
      if (png.has(l)) jpeg = await kbJpegOf(png.get(l));
      else if (l.src === 'sent') jpeg = KB.mem.get(l.id) || null;
      else if (KB_KEPT.indexOf(l.src) >= 0) { const v = await kbGet(l.id); jpeg = v ? v.jpeg : null; KB.have.set(l.id, !!v); }
      kbBusy(tf('kb.busy', ++done, total));
      if (!jpeg) { missing++; continue; }
      const file = kbFileName(g, out.length + 1, l.title);
      pages.push([file, jpeg]);
      out.push({ file: file, title: l.title });
    }
    if (out.length) pkg.flights[fi].kneeboard = out;
  }
  return { pkg: pkg, pages: pages, missing: missing };
}
// Une fabrication, puis son écriture (`write`) ; la boîte et le bouton de la barre restent occupés jusqu'à la fin
async function kbRun(write) {
  KB.busy = true;
  renderKb();
  try {
    const made = await kbMake();
    if (made) await write(made);
  } catch (e) {
    console.warn('[FC] export du kneeboard :', e);
    showToast(t('kb.fail'), { type: 'err' });
  } finally {
    KB.busy = false;
    kbBusy('');
    renderKb();
    refreshBar();
  }
}
// L'écriture du fichier : le .zip ; toutes les pages manquantes, le .json d'aujourd'hui
async function kbWriteFile(name, made) {
  const text = JSON.stringify(made.pkg, null, 1), tail = kbMissingText(made.missing);
  if (!made.pages.length) {
    shareOrDownload(new Blob([text], { type: 'application/json' }), name + '.json', 'application/json', 'Flight Configurator', fcDownload);
    fcTrameDone();
    showToast(tf('export.done', name + '.json') + tail, { type: 'ok' });
    return;
  }
  const zip = new JSZip();
  made.pages.forEach(p => zip.file('kneeboard/' + p[0], p[1], { createFolders: false }));
  zip.file('package.json', text);
  const blob = await zip.generateAsync({ type: 'blob', mimeType: 'application/zip' });
  shareOrDownload(blob, name + '.zip', 'application/zip', 'Flight Configurator', fcDownload);
  fcTrameDone();
  showToast(tf('export.done', name + '.zip') + tail, { type: 'ok', ms: made.missing ? 6000 : undefined });
}
function kbExport(name) { return kbRun(made => kbWriteFile(name, made)); }

// Un emport est « armé » dès qu'une station porte une arme : « Garder dans mes presets » et « Vider l'emport » n'agissent qu'alors.
function cmpArmed(lo) { return !!lo && Object.keys(cleanPylons(lo.pylons)).length > 0; }
function cmpLineHtml(lo) {
  if (!lo) return '';
  const src = loSrc(lo);
  return (src ? `<span class="snap-flight-tag">${esc(src)}</span>` : '') + (lo.modified ? `<span class="snap-flight-tag">${esc(t('cmp.mod'))}</span>` : '');
}
// Les lignes du composeur : les stations de la table, plus une ligne par emport que `lo` porte sur une station que la table ne connaît plus (le .miz le garde ; la liste n'y propose rien, hors « vide »)
function cmpSetRows(lo) {
  const inTable = {};
  CMP.pyl.forEach(p => { inTable[p.n] = true; });
  CMP.extra = {};
  if (CMP.pyl.length && lo && lo.pylons) Object.keys(lo.pylons).forEach(k => { if (!has(inTable, k) && /^\d+$/.test(k) && cmpClsid(lo, k) !== '') CMP.extra[k] = true; });
  CMP.rows = CMP.pyl.concat(Object.keys(CMP.extra).map(k => ({ n: k, allowed: [], extra: true }))).sort((a, b) => Number(a.n) - Number(b.n));
}
// La colonne du nom de station s'élargit au nom le plus long, au-delà de trois caractères (--sn, lu par .cmp-row)
function cmpListStyle() {
  const len = Math.max.apply(null, [0].concat(CMP.rows.map(p => stationLabel(CMP.type, p.n).length)));
  return len > 3 ? ` style="--sn:${len}"` : '';
}
function cmpHtml(su) {
  const f = su.f, lo = su.u.loadout, ty = su.u.type;
  CMP.type = ty;
  CMP.pyl = payloadPylons(ty) || [];
  cmpSetRows(lo);
  CMP.view = has(AIRCRAFT_VIEWS, ty) ? AIRCRAFT_VIEWS[ty] : null;
  CMP.pairs = CMP.view ? cmpPairs(CMP.view) : {};
  const armed = cmpArmed(lo);
  return `<button type="button" class="fc-back" data-act="back-unit">${esc(t('cmp.back'))}</button>
    <div class="cmp-top"><div class="cmp-for"><span id="cmp-for-t">${esc(tf('cmp.for', flightLabel(f, su.fi), unitLabel(f, su.fi, su.u, su.ui)))}</span> <span class="snap-flight-tag">${esc(gameAircraftName(ty))}</span></div>
</div>
    <div class="fc-lo-line" id="cmp-lo-line">${cmpLineHtml(lo)}</div>
    ${CMP.pyl.length === 0 ? `<p class="ui-note cmp-nopylon">${esc(t('cmp.nopylon'))}</p>` : (CMP.view ? cmpDrawingHtml() : `<p class="ui-note">${esc(t('cmp.noview'))}</p>`)}
    <div class="cmp-list" id="cmp-list"${cmpListStyle()}>${CMP.rows.map(p => cmpRowHtml(p, lo)).join('')}</div>
    <div class="cmp-foot">${CMP.view ? `<label class="pk-chk"><input type="checkbox" id="cmp-sym"${UI.cmp.sym ? ' checked' : ''}> ${esc(t('cmp.sym'))}</label>` : ''}<span class="cmp-tot" id="cmp-total"></span></div>
    <div class="cmp-tot cmp-detail" id="cmp-detail"></div>
    ${cmpSettingsHtml(f, su.ui, lo)}
    <p class="ui-note" id="cmp-empty-note"${lo && lo.key === '~empty' && !armed ? '' : ' hidden'}>${esc(t('cmp.emptyNote'))}</p>
    <div class="miz-btn-row cmp-acts" style="margin-top:0">${fieldHtml(t('cmp.from'), selectHtml('id="cmp-from"', t('cmp.from'), cmpFromOptions(f, lo, su.u), cmpFromValue(lo)))}<button type="button" class="miz-btn primary" data-act="cmp-save"${armed ? '' : ' disabled'}>${esc(t('cmp.save'))}</button>
      <button type="button" class="miz-btn" data-act="cmp-clear"${armed ? '' : ' disabled'}>${esc(t('cmp.clear'))}</button>${cmpCopyHtml(su)}</div>
    ${UI.cmp.saving && lo ? cmpSaveHtml() : ''}
    <p class="ui-note">${esc(t('cmp.note'))}</p>`;
}
// « Partir de » : l'emport en place s'il est composé (des armes sous la clé « ~empty »), rien, l'emport importé ou copié en place, mes presets, « Vide », puis le groupe « Unités du module » :
// chaque autre unité du même type, tous vols confondus, qui a un emport (clé « u:groupe:unité »). « Emport composé » n'est qu'un affichage (valeur CMP_CUSTOM, sans effet si on la reprend, rien dans l'état) ;
// « Vide (poser des armes) » reste le geste, toujours dans la liste : le choisir vide l'emport.
const CMP_CUSTOM = '~custom';
function cmpFromValue(lo) { return lo && lo.key === '~empty' && cmpArmed(lo) ? CMP_CUSTOM : (lo ? lo.key : ''); }
function cmpFromOptions(f, lo, unit) {
  const opts = [];
  if (cmpFromValue(lo) === CMP_CUSTOM) opts.push({ v: CMP_CUSTOM, l: t('cmp.custom') });
  opts.push({ v: '', l: t('cmp.from.none') });
  if (lo && lo.key === 'imp') opts.push({ v: 'imp', l: t('cmp.from.imp') });
  if (lo && lo.key === 'copy') opts.push({ v: 'copy', l: loLabel(lo) });
  presetsFor(unit.type).forEach(p => opts.push({ v: p.key, l: p.label }));
  opts.push({ v: '~empty', l: t('cmp.from.empty') });
  S.flights.forEach((g, gi) => {
    g.units.forEach((x, xi) => {
      if (x !== unit && x.type === unit.type && x.loadout) opts.push({ g: t('cmp.from.units'), v: 'u:' + gi + ':' + xi, l: tf('cmp.from.copy', flightLabel(g, gi), unitLabel(g, gi, x, xi)) });
    });
  });
  return opts;
}
// Les noms ont changé (frappe dans un nom de groupe ou d'unité) : l'en-tête du panneau et les libellés de « Partir de » les suivent sans autre geste.
function paintCmpNames() {
  const su = selUnit();
  if (!su) return;
  const el = document.getElementById('cmp-for-t');
  if (el) el.textContent = tf('cmp.for', flightLabel(su.f, su.fi), unitLabel(su.f, su.fi, su.u, su.ui));
  const sel = document.getElementById('cmp-from');
  if (sel) sel.innerHTML = optionsHtml(cmpFromOptions(su.f, su.u.loadout, su.u), cmpFromValue(su.u.loadout));
}
function cmpDrawingHtml() {
  const view = CMP.view, W = view.viewBox[0], H = view.viewBox[1], small = CMP.small;
  const ids = Object.keys(view.stations).sort((a, b) => view.stations[a].x - view.stations[b].x);
  const credit = `<div class="cmp-credit">${window.mpcButton('art')}</div>`;
  const cells = ids.map((k, i) => `<div class="cmp-st" data-st="${esc(k)}"${small ? '' : ' role="button" tabindex="0"'} style="left:${((i + 0.5) / ids.length * 100).toFixed(3)}%"><span class="n">${esc(stationLabel(CMP.type, k))}</span><span class="w"></span></div>`).join('');
  return `<div id="cmp-wrap" class="${small ? 'cmp-wrap-flat' : 'cmp-wrap-strip'}"><div class="cmp-view"><div class="cmp-svgbox" style="--r:${W / H}">${view.svg}</div>${credit}</div>
    <svg id="cmp-leads" aria-hidden="true"></svg><div class="cmp-strip" style="--n:${ids.length}">${cells}</div></div>`;
}
// Une ligne : numéro de la station, liste d'armes (pleine largeur), masse (colonne fixe, à droite) ; dessous, la station jumelle en clair et les réglages.
// La catégorie d'une arme (la table de Mission Tools, WEAPON_CATEGORIES) : son id (BOMBS, MISSILES, ROCKETS, AIR-TO-AIR, FUEL TANKS, PODS, CLEAN), « » si la table ne la connaît pas (OTHER). La Map est faite une fois.
let CMP_CATS = null;
function cmpCat(clsid) {
  if (!CMP_CATS) CMP_CATS = new Map(Object.entries(WEAPON_CATEGORIES.clsids));
  return CMP_CATS.has(clsid) ? CMP_CATS.get(clsid) : '';
}
// Les catégories d'une station, dans l'ordre du menu de l'éditeur de DCS (CLEAN, qui n'a pas de groupe, mis à part), puis OTHER : [{ label, items }], sans les vides.
function cmpGroups(clsids) {
  const order = WEAPON_CATEGORIES.categories.filter(k => k.id !== 'CLEAN').map(k => ({ id: k.id, label: k.editor })).concat([{ id: '', label: t('cmp.cat.other') }]);
  return order.map(k => ({ label: k.label, items: clsids.filter(c => cmpCat(c) === k.id) })).filter(g => g.items.length > 0);
}
function cmpRowHtml(p, lo) {
  const current = cmpClsid(lo, p.n), pair = (has(CMP.pairs, p.n) && !p.extra) ? CMP.pairs[p.n] : null, sl = stationLabel(CMP.type, p.n);
  let opts = '', n = p.allowed.length;
  if (current !== '' && p.allowed.indexOf(current) < 0) { opts += `<option value="${esc(current)}">${esc((weaponLabel(CMP.type, current) || current) + ' ' + t(payloadOffMenu(current) ? 'cmp.offMenu' : 'cmp.offTable'))}</option>`; n++; }
  opts += `<option value="">${esc(t('cmp.none'))}</option>`;
  // « Retirer le pylône » (CLEAN) vient d'abord, hors groupe ; les autres armes, par catégorie quand elles en mêlent deux au moins (un <optgroup> chacune), sinon à plat
  const optHtml = c => `<option value="${esc(c)}">${esc(weaponLabel(CMP.type, c) || c)}</option>`;
  const rest = p.allowed.filter(c => cmpCat(c) !== 'CLEAN'), groups = cmpGroups(rest), grouped = groups.length >= 2;
  opts += p.allowed.filter(c => cmpCat(c) === 'CLEAN').map(optHtml).join('');
  opts += grouped ? groups.map(g => `<optgroup label="${esc(g.label)}">${g.items.map(optHtml).join('')}</optgroup>`).join('') : rest.map(optHtml).join('');
  const attrs = (grouped ? ` data-tbm-cats="${esc(t('cmp.cat.all'))}"` : '') + (n > 12 ? ` data-search data-search-empty="${esc(t('cmp.search.none'))}"` : '');
  return `<div class="cmp-row" data-st="${esc(p.n)}"><span class="sn">${esc(sl)}</span>
    <select class="fc-sel cmp-sel" data-st="${esc(p.n)}" aria-label="${esc(tf('lo.pylon', sl))}"${attrs}>${opts}</select>
    <span class="cmp-kg"></span><div class="cmp-sub">${pair !== null ? `<span class="cmp-mirror">${esc(tf('cmp.mirror', stationLabel(CMP.type, pair)))}</span><span class="cmp-nomirror" hidden>${esc(tf('cmp.noMirror', stationLabel(CMP.type, pair)))}</span>` : ''}</div><span class="cmp-oneof" hidden></span></div>`;
}
// Carburant, leurres, paillettes, canon : toujours montrés dès qu'une unité est choisie — aux valeurs de son emport, sinon aux défauts de la table.
// Sous le champ en kg, la barre du carburant (0 à 100 %) et sa valeur.
function fuelPct(raw, max) {
  const x = String(raw).trim().replace(',', '.');
  if (!/^-?\d+(\.\d+)?$/.test(x) || !(max > 0)) return null;
  return Math.max(0, Math.min(100, Math.round(Number(x) / max * 100)));
}
function fuelKg(pct, max) { return pct >= 100 ? String(max) : String(Math.round(max * pct / 100)); }
// Les barres : le carburant (kg, le maximum de la table à 100 %) et le canon (0 à 100, la barre dit la valeur elle-même). Une seule fonction pour les deux.
const BAR_KEYS = ['fuel', 'gun'];
function barPct(type, k, raw) { return k === 'gun' ? fuelPct(raw, 100) : fuelPct(raw, loLimit(type, 'fuel')); }
function barValue(type, k, pct) { return k === 'gun' ? String(pct) : fuelKg(pct, loLimit(type, 'fuel')); }
function cmpSettingsHtml(f, ui, lo) {
  const type = f.units[ui].type, d = payloadDefaults(type), at = `data-u="${ui}"`, val = k => (lo ? lo[k] : String(d[k]));
  const bar = k => {
    const pct = barPct(type, k, val(k)), p0 = pct === null ? 0 : pct;
    return `<div class="fc-bar"><input type="range" class="fc-range" min="0" max="100" step="1" value="${p0}" style="--p:${p0}%" data-k="${k}-bar" ${at} aria-label="${esc(t(k === 'fuel' ? 'lo.fuelbar' : 'lo.gun'))}" aria-valuetext="${esc(tf('lo.pct', p0))}"><span class="fc-pct" id="${k}-pct">${esc(tf('lo.pct', p0))}</span></div>`;
  };
  const cl = chargeLimit(loLim(type));
  const note = k => k === 'fuel' ? tf('lo.max', UMASS === 'lb' ? fmtMHz(Math.round(payloadMassIn(d.fuel, 'lb'))) : cmpNum(d.fuel)) : (k === 'gun' ? tf('lo.max', d.gun) : (cl ? chargeRule(cl) : tf('lo.max', d[k])));
  const field = (k, step, disabled) => fieldHtml(k === 'gun' ? tfu('lo.gunfull', massTxt(AIRCRAFT_MASSES[type].ammo)) : `${loName(k)} · ${disabled ? t('lo.notcarried') : note(k)}`,
    numberInputHtml(`${at} data-k="${k}"${disabled ? ' disabled' : ''}`, loShow(k, val(k), type), 0, k === 'fuel' ? (UMASS === 'lb' ? loShow(k, String(loFieldMax(type, k))) : String(Math.round(loFieldMax(type, k)))) : loFieldMax(type, k), step) + (BAR_KEYS.indexOf(k) >= 0 ? bar(k) : ''));
  // Une limite inconnue (null dans la table) : le champ n'apparaît pas et une note le dit ; l'emport y écrit 0 (payloadDefaults)
  const unk = ['flare', 'chaff'].filter(k => !payloadKnown(type, k));
  const none = unk.length === 2 ? t('lo.none.cm') : (unk.length === 1 ? tf('lo.none.one', loName(unk[0])) : '');
  return `<div class="fc-set">${payloadKnown(type, 'fuel') ? field('fuel', 'any') : ''}${payloadKnown(type, 'flare') ? field('flare', '1') : ''}${payloadKnown(type, 'chaff') ? field('chaff', '1', !loCarriesChaff(type)) : ''}${loHasGun(type) ? field('gun', '1') : ''}</div>`
    + (none ? `<p class="ui-note fc-nocm">${esc(none)}</p>` : '') + eqHtml(f, ui);
}
function cmpSaveHtml() {
  const C = UI.cmp;
  return `<div class="fc-editor"><div class="fc-row">${fieldHtml(t('cmp.save.name'), inputHtml('data-k="cmp-name"', C.name, t('cmp.save.ph')))}<p class="ui-note cmp-keeps">${esc(t('cmp.save.keeps'))}</p>
    <div class="ed-field fc-actions"><button type="button" class="miz-btn primary" data-act="cmp-save-go">${esc(t('cmp.save.go'))}</button></div>
    <div class="ed-field fc-actions"><button type="button" class="miz-btn" data-act="cmp-save-cancel">${esc(t('cmp.save.cancel'))}</button></div></div>
    <div class="fc-msg" id="cmp-save-msg">${esc(C.err)}</div></div>`;
}

// ----- Valeurs affichées : listes, masses, cases, total, station jumelle -----
function cmpUpdate() {
  const su = selUnit(), blk = document.getElementById('blk-cmp');
  if (!su || !blk || su.u.type === '') return;
  const lo = su.u.loadout, C = UI.cmp, ruled = cmpRuled(), st = cmpStations(lo);
  if (lo && CMP.pyl.length && Object.keys(lo.pylons).some(k => /^\d+$/.test(k) && cmpClsid(lo, k) !== '' && !CMP.rows.some(p => p.n === k))) { renderRight(); return; }       // un emport reçu sur une station que la table ne connaît pas : sa ligne paraît
  CMP.rows.forEach(({ n, extra }) => {
    const clsid = extra ? cmpClsid(lo, n) : st[n], row = blk.querySelector(`.cmp-row[data-st="${n}"]`);
    if (!row) return;
    const sel = row.querySelector('select');
    if (sel.value !== clsid) sel.value = clsid;
    if (ruled && !extra) cmpUpdateRules(row, sel, st, n);
    const oo = row.querySelector('.cmp-oneof');       // la porte unique : « retiré de la station 8 », jusqu'au choix suivant
    if (oo) {
      const on = !!C.oneOf && C.oneOf.lo === lo && C.oneOf.n === n;
      oo.textContent = on ? tf('cmp.oneOf', C.oneOf.removed.map(m => stationLabel(CMP.type, m)).filter((m, i, a) => a.indexOf(m) === i).join(', ')) : '';
      oo.hidden = !on;
    }
    const mass = clsid === '' ? 0 : payloadWeaponMass(clsid);
    row.querySelector('.cmp-kg').textContent = clsid === '' ? '' : (mass === null ? '—' : massInt(mass) + ' ' + massU());
    row.classList.toggle('sel', C.st === n);
    cmpUpdateSub(row, lo && lo.pylons[n] && lo.pylons[n].settings !== undefined, cmpNoMirror(lo, n, clsid));
    cmpUpdateCell(blk.querySelector(`.cmp-st[data-st="${n}"]`), clsid, C.st === n);
  });
  cmpUpdateTotal();
  // l'étiquette de l'emport, « Partir de », la ligne « emport vide » et les deux boutons suivent l'état (un emport créé par un réglage, un « modifié » qui paraît)
  const armed = cmpArmed(lo), line = document.getElementById('cmp-lo-line'), from = document.getElementById('cmp-from'), note = document.getElementById('cmp-empty-note');
  const want = cmpFromValue(lo);
  if (line) line.innerHTML = cmpLineHtml(lo);
  if (from && (from.options.length > 0 && from.options[0].value === CMP_CUSTOM) !== (want === CMP_CUSTOM)) from.innerHTML = optionsHtml(cmpFromOptions(su.f, lo, su.u), want);       // « Emport composé » paraît avec la première arme, s'efface avec la dernière
  else if (from && from.value !== want && Array.prototype.some.call(from.options, o => o.value === want)) from.value = want;
  if (note) note.hidden = !(lo && lo.key === '~empty' && !armed);
  const blocked = cmpBlocked(st);       // une station qui porte un conflit ou une exigence non tenue : « Garder dans mes presets » est désactivé, l'export ne l'est pas
  blk.querySelectorAll('[data-act="cmp-save"], [data-act="cmp-clear"]').forEach(b => { b.disabled = !armed || (blocked && b.getAttribute('data-act') === 'cmp-save'); });
  cmpCopySync(blk, su);
  const keep = blk.querySelector('[data-act="cmp-save"]');
  if (keep) { if (blocked) keep.title = t('cmp.blocked'); else if (keep.hasAttribute('title')) keep.removeAttribute('title'); }
  cmpDraw();
}
// Le carburant de l'unité pour la masse au décollage : son champ (l'emport) s'il se lit comme un nombre ; sinon rien, et payloadTakeoff prend le plein du type (une unité sans emport).
function cmpFuelIn(u) { return u.loadout ? loNumber(u.loadout.fuel) : undefined; }
// Sous la liste : la masse des emports de l'unité choisie (une arme sans masse connue rend la somme incertaine : « + ? ») puis la masse au décollage, comme l'éditeur de mission de DCS : à vide (avec les options
// d'équipement de l'unité) + carburant de l'unité + emports + obus du canon (au pourcentage de l'emport) + masse liée au carburant (cuve du Bf 109) ; les leurres ne pèsent rien. En orange au-dessus du maximum
// recommandé, sans jamais rien bloquer. La ligne de détail dessous reste toujours visible. Un type absent de AIRCRAFT_MASSES : pas de masse au décollage. Le calcul est payloadTakeoff (payload_block.py), le même qu'au
// Datacard Generator ; il se fait en kg, sans arrondi, et l'unité choisie ne change que le texte (le orange se juge en kg, comme toujours : il ne dépend pas de l'unité).
function cmpUpdateTotal() {
  const su = selUnit(), el = document.getElementById('cmp-total'), det = document.getElementById('cmp-detail');
  if (!su || !el || su.u.type === '') return;
  const lo = su.u.loadout, w = payloadTakeoff(su.u.type, cmpFuelIn(su.u), cmpStations(lo), AIRCRAFT_MASSES, { gun: lo ? loNumber(lo.gun) : undefined, props: su.u.props });
  const u = massU(), q = w.unknown ? ' + ?' : '';
  let takeoff = '';
  if (w.takeoff !== null) {
    takeoff = `<span class="${Math.round(w.takeoff) > w.max ? 'cmp-over' : ''}">` + esc(t('cmp.takeoff')).replace('{y}', esc(massTxt(w.takeoff) + ' ' + u + q)).replace('{max}', esc(massTxt(w.max))).replace(/\{u\}/g, esc(u)) + '</span>';
  }
  el.innerHTML = `${esc(t('cmp.mass'))} <b>${esc(massTxt(w.loadout) + ' ' + u + q)}</b>${takeoff}`;
  if (!det) return;
  det.textContent = w.takeoff === null ? '' : t('cmp.d.empty') + ' ' + massTxt(w.empty) + (eqOptions(su.u.type).length ? t('cmp.d.eq') : '') + ' + ' + t('cmp.d.fuel') + ' ' + massTxt(w.fuel) + ' + ' + t('cmp.d.stores') + ' ' + massTxt(w.loadout) + q
    + (loHasGun(su.u.type) ? ' + ' + t('cmp.d.rounds') + ' ' + massTxt(w.ammo) : '') + (w.wdf > 0 ? ' + ' + t('cmp.d.tank') + ' ' + massTxt(w.wdf) : '') + t('cmp.d.tail');
}
// La ligne sous la liste : la station jumelle n'y figure que si « Symétrique » est cochée ; la puce « réglages » quand l'arme en porte.
function cmpUpdateSub(row, hasSettings, noMirror) {
  const mirror = row.querySelector('.cmp-mirror'), none = row.querySelector('.cmp-nomirror'), sub = row.querySelector('.cmp-sub');
  let chip = row.querySelector('.fc-chip');
  if (mirror) mirror.hidden = !UI.cmp.sym || !!noMirror;
  if (none) none.hidden = !UI.cmp.sym || !noMirror;
  if (hasSettings && !chip) { chip = document.createElement('span'); chip.className = 'fc-chip'; chip.textContent = t('cmp.settings'); sub.appendChild(chip); }
  else if (!hasSettings && chip) chip.remove();
  sub.hidden = !Array.prototype.some.call(sub.children, e => !e.hidden);
}
function cmpUpdateCell(cell, clsid, selected) {
  if (!cell) return;
  cell.querySelector('.w').textContent = cmpShort(clsid);
  cell.title = clsid ? (weaponLabel(CMP.type, clsid) || clsid) : '';
  cell.classList.toggle('sel', selected);
  cell.classList.toggle('has', clsid !== '');
  if (cell.hasAttribute('role')) cell.setAttribute('aria-pressed', String(selected));
}
// Un trait pointillé par station : du point d'attache (petit rond) vers le bas, puis jusqu'à sa case.
function cmpDraw() {
  const svg = document.getElementById('cmp-leads');
  if (!svg || !CMP.view) return;
  const wrap = document.getElementById('cmp-wrap');
  const wr = wrap.getBoundingClientRect(), br = wrap.querySelector('.cmp-svgbox').getBoundingClientRect(), vr = wrap.querySelector('.cmp-view').getBoundingClientRect();
  const W = CMP.view.viewBox[0], H = CMP.view.viewBox[1], knee = vr.bottom - wr.top - (CMP.small ? 10 : 22);
  svg.setAttribute('viewBox', `0 0 ${wr.width} ${wr.height}`);
  svg.innerHTML = Object.keys(CMP.view.stations).map(k => {
    const s = CMP.view.stations[k], cell = wrap.querySelector(`.cmp-st[data-st="${k}"]`);
    if (!cell) return '';
    const cr = cell.getBoundingClientRect();
    const x = br.left - wr.left + s.x / W * br.width, y = br.top - wr.top + s.y / H * br.height;
    const ky = Math.max(knee, y + 4), cx = cr.left - wr.left + cr.width / 2, cy = cr.top - wr.top;
    return `<path data-st="${k}"${UI.cmp.st === k ? ' class="on"' : ''} d="M${x.toFixed(1)} ${y.toFixed(1)} L${x.toFixed(1)} ${ky.toFixed(1)} L${cx.toFixed(1)} ${cy.toFixed(1)}"/><circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="5"/>`;
  }).join('');
}

// ----- Choisir une arme, partir d'un preset, garder un preset -----
// Un choix sur une station ; « Symétrique » pose aussi sur sa jumelle l'arme miroir (payloadMirrorClsid : même CLSID, Left↔Right, même nom), et dit quand il n'y en a pas.
// « Vide » ne se pose sur la jumelle que si elle portait, juste avant ce choix, le miroir de l'arme d'avant. Un `settings` suit sa station tant que l'arme ne change pas.
// Un choix qui entrerait en conflit (cmpChoiceClash, avec la jumelle si Symétrique est coché) est refusé, quel que soit le chemin : rien ne change.
// Un choix non vide vide les autres stations de son groupe (payloadOneOfOthers : le Kord du Mi-24P, une porte) et le dit sur la station choisie ;
// la jumelle ne reçoit le miroir que s'il n'y crée aucun conflit (situation A), sinon l'arme se pose seule (situation B).
function cmpChoose(n, clsid) {
  const su = selUnit();
  if (!su) return;
  const was = su.u.loadout, before = cmpClsid(was, n);
  if (clsid !== '' && clsid !== before && cmpChoiceClash(cmpStations(was), n, clsid).length) { cmpUpdate(); return; }
  const created = !was;                          // premier choix sur une unité sans emport : le panneau se redessine (réglages, boutons)
  if (created) su.u.loadout = makeLoadout(su.u.type, { key: '~empty', label: t('cmp.custom'), src: '' }, {}, null);
  const lo = su.u.loadout;
  const put = (k, v) => {
    if (v === '') delete lo.pylons[k];
    else if (cmpClsid(lo, k) !== v) lo.pylons[k] = { CLSID: v };
  };
  put(n, clsid);
  UI.cmp.st = n;
  UI.cmp.oneOf = null;
  if (clsid !== '') {
    const removed = payloadOneOfOthers(su.u.type, n).filter(m => cmpClsid(lo, m) !== '');
    removed.forEach(m => put(m, ''));
    if (removed.length) UI.cmp.oneOf = { lo: lo, n: n, removed: removed };
  }
  const twin = cmpTwin(n);
  if (twin) {
    if (clsid === '') {
      const prev = payloadMirrorClsid(before, twin.allowed);
      if (prev !== '' && cmpClsid(lo, twin.n) === prev) put(twin.n, '');
    } else {
      const m = payloadMirrorClsid(clsid, twin.allowed);
      if (m !== '' && !cmpClashPair(cmpStations(lo), n, clsid, twin, m).length) put(twin.n, m);
    }
  }
  loTouch(lo);
  if (created) {
    renderRight();
    const trigger = document.querySelector(`#blk-cmp .cmp-row[data-st="${n}"] .tbm-trigger`);
    if (trigger) trigger.focus({ preventScroll: true });
  } else cmpUpdate();
  refreshAll();
}
// Copie l'emport d'une autre unité : stations (avec leurs settings), carburant, leurres, paillettes, canon. `from` : le nom de l'unité source.
function copyLoadout(type, src, from) {
  const lo = { key: 'copy', label: tf('cmp.copied', from), from: from, src: t('lo.src.copy'), modified: false, pylons: cleanPylons(src.pylons) };
  LO_FIELDS.forEach(k => { lo[k] = src[k] !== undefined && src[k] !== null ? String(src[k]) : String(loLimit(type, k)); });
  lo.base = loSnap(lo);
  return lo;
}
// « Recopier sur les autres unités du groupe » : l'emport de l'unité choisie (stations, réglages) et ses options d'équipement vont aux autres unités du même type du groupe, qui n'en gardent rien d'autre changé
// (radios, livrée, place, nom). Le bouton n'est dans la boîte que pour un groupe de plus d'une unité ; il est inactif sans autre unité du même type, ou sans emport.
function cmpCopyTargets(su) {
  return su.f.units.map((u, k) => ({ u: u, k: k })).filter(x => x.u !== su.u && x.u.type === su.u.type);
}
// Le bouton suit le groupe choisi sans redessiner la boîte (une saisie en cours, le nom d'un preset, n'y perd rien) : il paraît avec la deuxième unité, s'en va avec la première, et son état suit le type des autres unités et l'emport.
function cmpCopySync(blk, su) {
  const acts = blk.querySelector('.cmp-acts');
  let cp = blk.querySelector('[data-act="cmp-copy"]');
  if (acts && su.f.units.length > 1 && !cp) { acts.insertAdjacentHTML('beforeend', cmpCopyHtml(su)); cp = blk.querySelector('[data-act="cmp-copy"]'); }
  else if (cp && su.f.units.length < 2) { cp.remove(); cp = null; }
  if (cp) cp.disabled = !cmpCopyTargets(su).length || !su.u.loadout;       // sans autre unité du même type, ou sans emport : rien à recopier
}
function cmpCopyHtml(su) {
  if (su.f.units.length < 2) return '';
  const off = !su.u.loadout || !cmpCopyTargets(su).length;
  return `<button type="button" class="miz-btn" data-act="cmp-copy" title="${esc(t('cmp.copy.tip'))}"${off ? ' disabled' : ''}>${esc(t('cmp.copy'))}</button>`;
}
// La copie de « Restaurer » : les emports et les options des unités de TOUS les groupes, par identifiant du groupe et rang de l'unité (jamais autre chose : radios, livrée, place, nom restent ce qu'ils sont) ;
// un second geste lancé pendant que le toast du premier est à l'écran garde la copie du premier : elle doit couvrir le groupe de l'un comme de l'autre.
// Ces deux fonctions ont leur texte propre : replaceWithRestore reconnaît le geste du module par le texte de `back`.
function cmpCopyMem() {
  return { flights: S.flights.map(f => ({ fcId: f.fcId, units: f.units.map(u => ({ loadout: u.loadout ? clone(u.loadout) : null, props: has(u, 'props') ? clone(u.props) : undefined })) })) };
}
function cmpCopyBack(m) {
  m.flights.forEach(mf => {
    const f = S.flights.filter(x => x.fcId === mf.fcId)[0];
    if (!f) return;
    mf.units.forEach((x, k) => {
      const u = f.units[k];
      if (!u) return;
      u.loadout = x.loadout ? clone(x.loadout) : null;
      if (x.props === undefined) delete u.props; else u.props = clone(x.props);
    });
    const g = gsRead(), raw = g ? g.flights.filter(x => x.fcId === mf.fcId)[0] : null;
    const nf = raw ? restoreFlight(raw) : null;       // le groupe tel que la clé le porte maintenant (la photo du premier geste), lu comme le module lit la fiche (gsPull) : ce que la mémoire a de plus, un nom écrit depuis, s'écrit encore
    if (nf) GS.seen[f.fcId] = gsStable(nf);
  });
  renderLeft(); renderRight(); refreshAll();       // refreshAll garde le travail (saveWork) : ce qui diffère de la clé s'écrit ; rien à écrire, la fiche reste à l'octet
}
function cmpCopy() {
  const su = selUnit();
  if (!su || !su.u.loadout) return;
  flushWork();       // ce que l'on a tapé part dans la fiche avant la copie : « Restaurer » rend l'état d'avant, frappe comprise
  // la fiche n'est plus celle que la recopie d'avant a laissée (un groupe ou une unité ajouté ou retiré, un nom changé) : sa photo est oubliée, comme uiRestore la refuserait ; cette recopie prend la sienne et « Restaurer » ne défait qu'elle
  const prev = UIK.restore;
  if (prev && prev.after && prev.after[KEY_FLIGHT_SET] !== lsGet(KEY_FLIGHT_SET)) UIK.restore = null;
  const fcId = su.f.fcId;
  let n = 0;
  replaceWithRestore({
    keys: [KEY_FLIGHT_SET],
    mem: cmpCopyMem,
    back: cmpCopyBack,
    msg: () => tf(n === 1 ? 'cmp.copy.done.one' : 'cmp.copy.done.many', n),
    run: () => {
      const s = selUnit();
      if (!s || s.f.fcId !== fcId || !s.u.loadout) return false;
      const targets = cmpCopyTargets(s);
      if (!targets.length) return false;
      const from = unitLabel(s.f, s.fi, s.u, s.ui);
      targets.forEach(x => { x.u.loadout = copyLoadout(x.u.type, s.u.loadout, from); x.u.props = clone(isObj(s.u.props) ? s.u.props : {}); });
      n = targets.length;
      renderLeft(); renderRight(); refreshAll();
      commitNow();       // la fiche est écrite avant que « Restaurer » prenne sa photo de fin : elle ne vaut que tant que la clé est celle-là
      return true;
    }
  });
}
function cmpBase(key) {
  if (key === CMP_CUSTOM) return;                // « Emport composé » : l'emport en place, rien à faire
  const su = selUnit();
  if (!su) return;
  const type = su.u.type, prev = su.u.loadout;
  if (key === '') su.u.loadout = null;
  else if (key === '~empty') su.u.loadout = makeLoadout(type, { key: key, label: t('cmp.custom'), src: '' }, {}, prev);
  else if (key.indexOf('u:') === 0) {            // « Copier : groupe · unité » : une copie, plus aucun lien avec l'unité source
    const a = key.split(':'), gi = Number(a[1]), xi = Number(a[2]), g = S.flights[gi], x = g && g.units[xi];
    if (x && x !== su.u && x.loadout && x.type === type) su.u.loadout = copyLoadout(type, x.loadout, unitLabel(g, gi, x, xi));
  }
  else if (key !== 'imp' && key !== 'copy') {    // 'imp', 'copy' : déjà l'emport importé, déjà la copie
    const hit = presetsFor(type).filter(p => p.key === key)[0];
    if (hit) {
      const lo = su.u.loadout = makeLoadout(type, { key: key, label: hit.label, src: hit.src }, hit.preset.pylons, prev);
      const ps = hit.preset;
      if (isObj(ps.set)) {            // un preset qui garde ses réglages : ramenés dans la règle (loBring), et c'est cette photo qui est la source (pas de « modifié » à la pose) ; sans eux (un preset d'avant, un .lua), les réglages en place restent
        loBring(type, k => (has(ps.set, k) ? ps.set[k] : lo[k]), (k, v) => { lo[k] = v; });
        lo.base = loSnap(lo);
      }
      if (isObj(ps.props)) su.u.props = fcPropsRead(type, ps.props);       // ses options remplacent celles de l'unité
    }
  }
  Object.assign(UI.cmp, { saving: false, err: '' });
  renderRight();
  refreshAll();
}
// Les options d'une unité telles qu'un preset les garde : les clés que uiKeyOk admet, de valeur booléenne, nombre ou texte (ce que presetsMerge relit).
function presetProps(props) {
  const out = {};
  Object.keys(isObj(props) ? props : {}).forEach(k => { const v = props[k]; if (uiKeyOk(k) && (typeof v === 'boolean' || typeof v === 'string' || (typeof v === 'number' && isFinite(v)))) out[k] = v; });
  return out;
}
function cmpSaveGo() {
  const su = selUnit(), C = UI.cmp;
  if (!su || !su.u.loadout) return;
  const name = C.name.trim(), type = su.u.type, lo = su.u.loadout;
  if (cmpBlocked(cmpStations(lo))) return;       // un emport qui porte un conflit ou une exigence non tenue ne se garde pas
  const fail = msg => { C.err = msg; const e = document.getElementById('cmp-save-msg'); if (e) e.textContent = msg; };
  const pylons = cleanPylons(lo.pylons);
  if (!name) return fail(t('cmp.save.err.name'));
  if ((LIB.mine[type] || []).some(p => presetName(p) === name)) return fail(tf('cmp.save.err.dup', gameAircraftName(type)));
  if (!Object.keys(pylons).length) return fail(t('cmp.save.err.none'));
  // un preset garde les stations, les réglages de l'emport (set) et les options d'équipement de l'unité (props, pour un type qui en a) ; ni la livrée, ni les radios
  const preset = { id: newPresetId(), name: name, pylons: pylons, set: {} };
  LO_FIELDS.forEach(k => { preset.set[k] = String(lo[k]); });
  if (eqOptions(type).length) preset.props = presetProps(su.u.props);
  (LIB.mine[type] = LIB.mine[type] || []).push(preset);
  Object.assign(lo, { key: 'm:' + preset.id, label: name, src: t('lo.src.mine'), modified: false });
  lo.base = loSnap(lo);
  Object.assign(C, { saving: false, err: '', name: '' });
  renderRight();
  refreshAll();
  showToast(tf('cmp.save.ok', name), { type: 'ok' });
}

// ----- Mes presets : la liste (on en supprime, on ne les renomme pas) et le bouton qui charge des .lua -----
// Un preset est un emport gardé sous un nom (stations seules) ; il sert de point de départ. Ce qui part dans le paquet est l'emport, jamais le preset.
function presetsHtml() {
  const rep = LIB.report, lines = [];
  if (rep) {
    lines.push(`<div class="ui-note">${esc(tf('pr.report', rep.added))}${rep.skipped ? esc(' · ' + tf('pr.skipped', rep.skipped)) : ''}</div>`);
    rep.errors.forEach(e => lines.push(`<div class="ui-avert">⚠ ${esc(e)}</div>`));
  }
  const rows = [];
  PAYLOAD_TYPES.forEach(ty => (LIB.mine[ty] || []).forEach((p, i) => rows.push(`<div class="fc-file"><span class="fc-file-n">${esc(presetName(p))}</span><span class="snap-flight-tag">${esc(gameAircraftName(ty))}</span>
    <button type="button" class="pk-x" data-act="rm-mine" data-ty="${esc(ty)}" data-i="${i}" aria-label="${esc(t('pr.delete'))}" title="${esc(t('pr.delete'))}">✕</button></div>`)));
  return boxHtml('pr', t('sec.presets'), '', `<div class="miz-btn-row" style="margin-top:0"><button type="button" class="miz-btn" data-act="load-lua">${esc(t('pr.load'))}</button></div>${lines.join('')}
    <div class="fc-h" style="margin-top:0">${esc(tf('pr.mine', mineCount()))}</div>
    <div class="fc-lib">${rows.length ? rows.join('') : `<p class="ui-note">${esc(t('pr.none'))}</p>`}</div>`);
}
// Des .lua d'exemple : leurs presets rejoignent « Mes presets » sans écran intermédiaire ; un nom déjà pris est ignoré, et le bloc le dit.
async function loadLuaFiles(files) {
  const report = { added: 0, skipped: 0, errors: [] };
  for (const file of files) {
    let parsed;
    try { parsed = parseUnitPayloads(await file.text()); }
    catch (e) { report.errors.push(e.line ? tf('pr.err', file.name, e.line, t('err.code.' + e.code)) : file.name); continue; }
    if (!parsed.supported) { report.errors.push(tf('pr.unsup', file.name, parsed.unitType)); continue; }
    const list = (LIB.mine[parsed.unitType] = LIB.mine[parsed.unitType] || []);
    parsed.presets.forEach(p => {
      const name = presetName(p).trim(), pylons = cleanPylons(p.pylons);
      if (!name || !Object.keys(pylons).length) return;
      if (list.some(q => presetName(q) === name)) { report.skipped++; return; }
      list.push({ id: newPresetId(), name: name, pylons: pylons });
      report.added++;
    });
  }
  LIB.report = report;
  saveWork();
  renderRight();
  showToast(tf('pr.added', report.added), { type: 'ok' });
}


// ---------- 5. Import : la fenêtre est celle du bloc commun (import_block.py) ; ici seulement ses rappels ----------
// Le bloc lit HQ, le briefing en cours ou un fichier et écrit dans la fiche partagée en une fois, l'emport déjà converti (loadoutFrom : loadoutFromPayload). Le module relit la fiche à son rappel,
// puis choisit la première unité du premier groupe importé. Un emport brut (payloadIn) ne vient que du Route Planner : gsFixRaw le convertit sans toucher au reste du groupe.
function fcImportBefore() {
  flushWork();         // ce que l'on a tapé part dans la fiche avant que le bloc la lise
  UI.impKept = fpKeptIds();       // avant que l'import écrive la route (et avant le compte des réglages ramenés, que la lecture d'un groupe peut toucher)
  UI.clamped = 0;      // le compte des réglages ramenés à la limite est celui de cet import
  UI.impRefused = false;
  const cur = (typeof impCur === 'function') ? impCur() : null;
  if (cur && typeof cur.theatre === 'string' && cur.theatre !== '' && !thOk(cur.theatre)) {
    // une source sur un théâtre hors des quatorze : refusée, rien n'est importé (la fenêtre n'a pas d'annulation : les lignes et le théâtre de la source sont vidés avant son écriture)
    UI.impRefused = true;
    const th = cur.theatre;
    cur.theatre = '';
    cur.rows.forEach(r => { r.managed = false; if (r.kind !== 'bg') r.chk = Object.assign({}, r.chk, { route: false }); r.kind = r.kind === 'bg' ? 'x' : r.kind; });
    showToast(tf('open.theatre.unknown', th), { type: 'err' });
  }
  const g = gsRead();
  UI.impPre = !g || !g.theatre || !g.flights.length;      // la fiche était vide ou sans théâtre : l'import peut lui en poser un
}
function fcImported(res) {
  if (UI.impRefused) { UI.impRefused = false; UI.impPre = false; renderAll(); return; }
  if (res.failed && !res.fcIds.length) { renderAll(); return; }
  const gi = gsRead();       // le théâtre que l'import a posé, lu avant gsPull (qui rend la fiche au théâtre commun quand aucun groupe ne porte de route)
  gsPull();
  if (UI.impPre) {       // l'import a posé le théâtre de la fiche : le théâtre commun le prend, sans question (le Route Planner et le Datacard Generator suivent)
    if (gi && thOk(gi.theatre) && gi.theatre !== S.theatre) thSet(gi.theatre);
  }
  UI.impPre = false;
  const routed = new Map();       // fcId → le dernier vol dont la route est passée au groupe
  res.rows.forEach((row, i) => { if (res.routed.indexOf(row) >= 0) routed.set(res.fcIds[i], row); });
  S.flights.forEach(f => { if (routed.has(f.fcId)) delete f.depMission; });       // une route importée remplace ou retire la marque du départ de la mission
  let said = [];
  if (res.src && res.src.kind === 'hq') said = fpCarryMission(res.src.theatre, routed, UI.impKept);       // la mission d'HQ : le départ de chaque vol dont la route est importée
  if (res.src && res.src.what === 'pkg' && res.src.pkg) {       // un paquet : sa base de départ, son départ et ses places suivent la route importée de chaque groupe (le groupe complété sans départ dans le paquet garde le sien) ; un groupe créé sans route ne prend qu'un départ d'un navire
    const rows = res.rows.filter(r => res.routed.indexOf(r) >= 0 || res.bare.has(r));
    if (rows.length) fpCarryDepartures(S.flights.filter(f => res.fcIds.indexOf(f.fcId) >= 0), { theatre: res.src.theatre, rows: rows, bare: res.bare }, res.src.pkg);
  }
  const k = S.flights.findIndex(f => f.fcId === res.fcIds[0]);
  S.sel = { f: Math.max(0, k), u: 0 };       // la première unité du premier groupe importé
  Object.assign(UI.cmp, { saving: false, err: '', st: null });
  renderAll();
  commitNow();
  const text = [res.text].concat(said).join(' · ');
  showToast(res.failed ? '\u26a0 ' + text + ' · ' + t('toast.gsFull').replace(/^\u26a0\s*/, '') : text, { type: res.failed ? 'err' : 'ok', ms: res.failed ? 6000 : (said.length ? 7000 : res.ms) });
}


// ---------- 6. Fichiers : Ouvrir, Sauvegarder, Exporter, Effacer ----------
// La trame de l'accueil de la suite : un paquet de vol exporté fait l'étape 4 du Flight Leader ; hors de la suite, rien
function fcTrameDone() { try { if (window.parent !== window && typeof window.parent.MP_TRAME_MARK === 'function') window.parent.MP_TRAME_MARK('fl', 4); } catch (e) { /* hors de la suite : rien à dire */ } }
function fcDownload(blob, name) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = name;
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
/* Le nom d'un fichier choisi : sans « .json », accents ôtés, tout ce qui n'est pas lettre, chiffre, _ + - devient « _ » ; vide si rien ne reste */
function cleanFname(v) {
  return str(v).trim().replace(/\.json$/i, '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^A-Za-z0-9_+-]+/g, '_').replace(/_{2,}/g, '_').replace(/^_+|_+$/g, '').slice(0, 100);
}
const FN = { name: '', opener: null, run: null, titleKey: '', goKey: '', at: 0, bodyFn: null, bodyEl: null, headFn: null, headEl: null, wide: false, blocked: false };
// Un nom par défaut : la partie variable est nettoyée et coupée à 40 caractères ; l'horodatage s'ajoute ensuite, en fin de nom
function fnPart(v, fallback) { return cleanFname(v).slice(0, 40) || fallback; }
function fnSync() {
  document.getElementById('fn-go').disabled = cleanFname(FN.name) === '' || FN.blocked;
}
function fnRender() {
  document.getElementById('fn-title').textContent = t(FN.titleKey);
  document.getElementById('fn-go').textContent = t(FN.goKey);
  document.getElementById('fn-close').setAttribute('aria-label', t('fn.close'));
  fnBodyMount();
  if (RV.on) rvPaint();
}
/* Un corps facultatif (liste de ce que l'écriture touche) entre le titre et le champ du nom ; absent, le DOM de la fenêtre ne change pas */
function fnBodyMount() {
  if (FN.bodyEl) { FN.bodyEl.remove(); FN.bodyEl = null; }
  if (FN.headEl) { FN.headEl.remove(); FN.headEl = null; }
  if (!FN.bodyFn) return;
  const el = document.createElement('div');
  el.className = 'fn-del';
  el.innerHTML = FN.bodyFn();
  const panel = document.querySelector('#fn-modal .ui-panel');
  if (FN.headFn) {
    const hd = document.createElement('div');   // un texte en tête, hors du corps qui défile
    hd.className = 'snap-meta fn-head';
    hd.textContent = FN.headFn();
    panel.insertBefore(hd, panel.querySelector('.ui-field'));
    FN.headEl = hd;
  }
  panel.insertBefore(el, panel.querySelector('.ui-field'));
  FN.bodyEl = el;
}
/* o : titleKey, goKey, ext, name (le défaut, sans extension), opener, run(nom nettoyé), body (facultatif : () => HTML), blocked (facultatif : le bouton qui écrit reste inactif) */
function fnAsk(o) {
  rvReset();
  FN.name = cleanFname(o.name);
  FN.first = FN.name;
  FN.run = o.run;
  FN.opener = o.opener || document.activeElement;
  FN.at = performance.now();
  FN.titleKey = o.titleKey; FN.goKey = o.goKey;
  FN.bodyFn = o.body || null;
  FN.headFn = o.head || null;
  FN.wide = !!o.wide;
  document.querySelector('#fn-modal .ui-panel').classList.toggle('ui-wide', FN.wide);
  FN.blocked = !!o.blocked;
  const inp = document.getElementById('fn-name');
  inp.value = FN.name;
  document.getElementById('fn-ext').textContent = o.ext;
  fnRender();
  fnSync();
  document.getElementById('fn-modal').hidden = false;
  const br = o.hand ? rvBridge() : null;
  if (!br || !br.on()) { inp.focus({ preventScroll: true }); inp.select(); }       // dans une Ready Room, le focus va à la mission : le clavier du téléphone ne s'ouvre pas pour rien
  if (o.hand) rvOpen();
}
function fnClose() {
  document.getElementById('fn-modal').hidden = true;
  rvReset();
  const o = FN.opener;
  FN.opener = null; FN.run = null; FN.bodyFn = null; FN.headFn = null; FN.blocked = false;
  document.querySelector('#fn-modal .ui-panel').classList.remove('ui-wide');
  if (FN.bodyEl) { FN.bodyEl.remove(); FN.bodyEl = null; }
  if (FN.headEl) { FN.headEl.remove(); FN.headEl = null; }
  if (o && o.focus && !o.disabled) { try { o.focus({ preventScroll: true }); } catch (e) {} }
}
function fnGo() {
  const name = cleanFname(FN.name), run = FN.run;
  if (name === '' || !run || FN.blocked) return;
  fnClose();
  run(name);
}
/* ----- « Remettre mon vol » : la fenêtre du nom, avec le résumé du paquet et, dans une Ready Room, la mission où le remettre -----
   Le pont du shell (window.parent.MP_RR_PAQUET) porte la liste et l'envoi ; ce qui vient du serveur ne passe que par textContent. RV.tok change à chaque ouverture et à chaque fermeture : ce qui revient d'une autre fenêtre est ignoré.
   RV.on : le résumé est posé ; RV.br : le pont, dans une Ready Room ; RV.res : la réponse de missions() (undefined : en cours) ; RV.sel : la mission choisie ; RV.els : les nœuds ajoutés à la fenêtre, retirés à la fermeture */
const RV = { tok: 0, on: false, br: null, res: undefined, sel: 0, els: [], sending: false };
function rvBridge() { try { return (window.parent !== window && window.parent.MP_RR_PAQUET) || null; } catch (e) { return null; } }
function rvEl(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
function rvPanel() { return document.querySelector('#fn-modal .ui-panel'); }
function rvAdd(el, before) { rvPanel().insertBefore(el, before); RV.els.push(el); return el; }
function rvReset() {
  RV.tok++;
  if (RV.br) {
    const go = document.getElementById('fn-go'), no = document.getElementById('fn-cancel');
    go.parentNode.insertBefore(no, go);
    go.classList.add('primary');
  }
  RV.els.forEach(e => e.remove());
  RV.els = []; RV.on = false; RV.br = null; RV.res = undefined; RV.sel = 0;
}
// Hors Ready Room, sous le résumé : à qui va le fichier, et le lien vers Mission Map (des nœuds, pas de HTML)
function rvTo() {
  rvAdd(rvEl('p', 'rv-note rv-to'), rvPanel().querySelector('.ui-field'));
  rvPaintTo();
}
function rvPaintTo() {
  const p = document.querySelector('#fn-modal .rv-to');
  if (!p) return;
  const parts = t('rv.to').split('{0}'), a = rvEl('a', '', 'Mission Map ↗');
  a.href = 'https://mirabellebenou.github.io/dcs-mission-map/';
  a.target = '_blank';
  a.rel = 'noopener';
  p.textContent = '';
  p.append(parts[0], a, parts[1]);
}
// Après fnAsk : le résumé ; puis, dès que la Ready Room est reconnue, les missions ; la détection finie sans Ready Room, la ligne « à qui va le fichier »
function rvOpen() {
  RV.on = true;
  rvAdd(rvEl('div', 'rv-pk'), rvPanel().querySelector('.ui-field'));
  rvPaintSummary();
  const br = rvBridge(), tok = RV.tok;
  if (!br) { rvTo(); return; }
  if (br.on()) rvShow(br);
  else br.ready().then(() => { if (tok !== RV.tok) return; if (br.on()) rvShow(br); else rvTo(); });
}
function rvShow(br) {
  RV.br = br;
  const field = rvPanel().querySelector('.ui-field'), go = document.getElementById('fn-go'), inp = document.getElementById('fn-name');
  rvAdd(rvEl('h3', 'rv-h rv-h-to'), field).id = 'rv-h';
  rvAdd(rvEl('div', 'rv-mission'), field).id = 'rv-mission';
  const act = rvAdd(rvEl('div', 'ui-actions'), field), send = rvEl('button', 'ui-btn primary');
  send.type = 'button'; send.id = 'rv-go';
  send.addEventListener('click', rvGo);
  act.appendChild(document.getElementById('fn-cancel'));
  act.appendChild(send);
  rvAdd(rvEl('h3', 'rv-h rv-f'), field);
  go.classList.remove('primary');
  // le focus attend la liste : le champ du nom ne le prend que s'il n'y en a pas (un nom déjà retouché le garde)
  const a = document.activeElement;
  if (!rvPanel().contains(a) || (a === inp && inp.value === FN.first)) document.getElementById('fn-close').focus({ preventScroll: true });
  rvPaint();
  rvLoad(br, RV.tok);
}
async function rvLoad(br, tok) {
  let res = null;
  try { res = await br.missions(); } catch (e) { console.warn('[FC] missions :', e); }
  if (tok !== RV.tok) return;
  RV.res = res || { msg: t('kb.fail') };
  RV.sel = RV.res.rows && RV.res.rows[0] && RV.res.rows[0].off ? -1 : 0;       // la mission préparée où l'on n'est pas inscrit présent : rien n'est coché d'avance
  rvPaintMissions();
  const a = document.activeElement, idle = a === document.getElementById('fn-close') || a === document.body;
  if (!idle) return;
  const radio = document.querySelector('#rv-mission input:checked'), inp = document.getElementById('fn-name');
  if (radio) radio.focus({ preventScroll: true });
  else { inp.focus({ preventScroll: true }); inp.select(); }
}
function rvPaint() {
  rvPaintSummary();
  if (!RV.br) return;
  document.getElementById('fn-go').textContent = t('fn.export.go');
  document.getElementById('rv-h').textContent = t('rv.mission');
  document.querySelector('#fn-modal .rv-f').textContent = t('rv.file');
  document.getElementById('rv-go').textContent = t('rv.go');
  rvPaintMissions();
}
// Une ligne par groupe : son nom, puis les appareils et ce que le paquet porte
function rvSummary() {
  return buildPackage().flights.map((p, fi) => {
    const n = new Map();
    p.units.forEach(u => n.set(u.type, (n.get(u.type) || 0) + 1));
    const parts = [t(p.route ? 'rv.route' : 'rv.noroute')];
    if (p.units.some(u => u.radios)) parts.push(t('rv.radios'));
    if (p.units.some(u => u.payload)) parts.push(t('rv.loadouts'));
    const kb = kbLines(S.flights[fi]).filter(l => !kbMissing(l)).length;
    if (kb) parts.push(kb === 1 ? t('rv.kb.one') : tf('rv.kb.many', kb));
    const types = Array.from(n, x => x[1] + ' ' + gameAircraftName(x[0])).join(', ');
    return { name: p.groupName, what: (types ? types + ' · ' : '') + parts.join(', ') };
  });
}
function rvPaintSummary() {
  const box = document.querySelector('#fn-modal .rv-pk');
  if (!box) return;
  box.textContent = '';
  rvSummary().forEach(g => { box.appendChild(rvEl('b', '', g.name)); box.appendChild(rvEl('span', 'w', g.what)); });
}
// Le nom du dépôt : les noms des groupes joints par « + », 120 caractères au plus, sans demi-caractère (encodeURIComponent le refuserait)
function rvName() {
  let out = '';
  for (const c of Array.from(S.flights.map(f => f.name.trim()).join(' + '))) {
    if (/^[\uD800-\uDFFF]$/.test(c)) continue;
    if (out.length + c.length > 120) break;
    out += c;
  }
  return out.trim();
}
function rvSync() {
  document.querySelectorAll('#rv-mission .rr-row').forEach((li, i) => { const c = li.querySelector('input').checked; li.setAttribute('aria-checked', String(c)); if (c) RV.sel = i; });
  const go = document.getElementById('rv-go');
  if (go) go.disabled = !(RV.res && RV.res.rows && RV.res.rows[RV.sel]) || RV.sending;
}
// La liste des missions, ou son message (recherche, aucune, illisible)
function rvPaintMissions() {
  const body = document.getElementById('rv-mission'), res = RV.res;
  if (!body) return;
  const held = body.contains(document.activeElement);
  body.textContent = '';
  if (!res || res.msg || !res.rows.length) {
    const p = rvEl('p', 'ui-note', !res ? RV.br.loadText : (res.msg || res.none));
    p.setAttribute('role', 'status');
    body.appendChild(p);
    rvSync();
    return;
  }
  const ul = rvEl('ul', 'rr-list'), nom = rvName();
  ul.setAttribute('role', 'radiogroup');
  ul.setAttribute('aria-labelledby', 'rv-h');
  res.rows.forEach((o, i) => {
    const li = rvEl('li', 'rr-row'), rd = rvEl('input'), when = rvEl('span', 'rr-when', o.when), what = rvEl('span', 'rr-what');
    li.setAttribute('role', 'radio');
    rd.type = 'radio'; rd.name = 'rv-occ'; rd.checked = i === RV.sel;
    what.appendChild(rvEl('span', '', o.title));
    if (o.map !== '') { what.appendChild(document.createTextNode(' ')); what.appendChild(rvEl('small', '', '· ' + o.map)); }
    rd.setAttribute('aria-label', o.when + ' — ' + what.textContent + (o.attText ? ' — ' + o.attText : ''));
    li.appendChild(rd); li.appendChild(when); li.appendChild(what);
    if (o.attText) li.appendChild(rvEl('span', 'rr-att', o.attText));       // la mission préparée : le texte vient du shell
    const same = o.mine.filter(d => d.nom === nom)[0], others = o.mine.filter(d => d !== same);
    if (same) li.appendChild(rvEl('span', 'rr-mine', tf('rv.mine', nom)));
    if (others.length) li.appendChild(rvEl('span', 'rr-also', tf('rv.also', others.map(d => d.nom).join(', '))));
    if (o.off) { rd.disabled = true; li.setAttribute('aria-disabled', 'true'); li.classList.add('rr-off'); }       // la ligne se lit, elle ne se choisit pas
    else li.addEventListener('click', e => { if (e.target !== rd) rd.checked = true; rvSync(); rd.focus({ preventScroll: true }); });
    rd.addEventListener('change', rvSync);
    ul.appendChild(li);
  });
  body.appendChild(ul);
  body.appendChild(rvEl('p', 'rv-note', res.note));
  rvSync();
  const back = held && (body.querySelector('input:checked') || body.querySelector('input:not(:disabled)'));
  if (back) back.focus({ preventScroll: true });
}
// « Remettre » : la fenêtre se ferme, les pages se fabriquent comme à l'export, le paquet part
function rvGo() {
  const o = RV.res && RV.res.rows && RV.res.rows[RV.sel], br = RV.br;
  if (!o || !br || RV.sending || KB.busy) return;
  const nom = rvName();
  fnClose();
  rvSend(br, { id: o.id, date: o.date, title: o.title, nom: nom });
}
// Des octets en base64, par tranches (String.fromCharCode a une limite d'arguments)
async function rvBase64(blob) {
  const b = new Uint8Array(await blob.arrayBuffer());
  let s = '';
  for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode.apply(null, b.subarray(i, i + 32768));
  return btoa(s);
}
async function rvSend(br, dest) {
  RV.sending = true;
  // l'étape 4 est marquée sans toucher à l'indicateur de sauvegarde : un dépôt n'est pas un fichier gardé
  const post = async (pkg, tail) => {
    kbBusy(t('rv.busy'), true);      // la fabrication a fini son décompte : le bouton dit l'envoi, avec ou sans pages
    const res = await br.send(Object.assign({ text: JSON.stringify(pkg, null, 1) }, dest));
    if (!res || !res.ok) { showToast(res && res.msg ? res.msg : t('kb.fail'), { type: 'err', ms: 8000 }); return; }
    try { window.parent.MP_TRAME_MARK('fl', 4, true); } catch (e) { console.warn('[FC] trame :', e); }
    showToast(res.msg + tail, { type: 'ok', ms: tail ? 6000 : undefined });
  };
  try {
    if (!kbCount().n) await post(buildPackage(), '');
    else await kbRun(async made => {
      if (made.pages.length) {
        const images = {};
        for (const p of made.pages) images[p[0]] = await rvBase64(p[1]);
        made.pkg.kneeboardImages = images;
      }
      await post(made.pkg, kbMissingText(made.missing));
    });
  } catch (e) {
    console.warn('[FC] remise du vol :', e);
    showToast(t('kb.fail'), { type: 'err' });
  } finally {
    RV.sending = false;
    kbBusy('');
    refreshBar();
  }
}
function fnBind() {
  ['fn-close', 'fn-cancel'].forEach(id => document.getElementById(id).addEventListener('click', fnClose));
  // le fond ignore les clics des 400 ms qui suivent l'ouverture : le 2e clic d'un double-clic sur le bouton qui ouvre ne ferme pas la fenêtre
  document.getElementById('fn-backdrop').addEventListener('click', () => { if (performance.now() - FN.at > 400) fnClose(); });
  document.getElementById('fn-go').addEventListener('click', fnGo);
  const inp = document.getElementById('fn-name');
  inp.addEventListener('input', e => { FN.name = e.target.value; fnSync(); });
  inp.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); if (!e.repeat) fnGo(); } });
  /* Échap, ✕ et le piège du focus : le bloc d'interface commun (la fenêtre est une .ui-modal) */
}

/* Un fichier remis à la personne : le partage du système (un File) quand il le permet, sinon un téléchargement ; un partage rejeté conduit au téléchargement.
   download(blob, nom) est le téléchargement de l'appelant. */
function shareOrDownload(blob, fname, mime, title, download) {
  if (navigator.share && navigator.canShare) {
    try {
      const file = new File([blob], fname, { type: mime });
      if (navigator.canShare({ files: [file] })) {
        navigator.share({ files: [file], title: title, text: fname })
          .catch(() => download(blob, fname));
        return;
      }
    } catch (e) {}
  }
  download(blob, fname);
}

// Mes presets d'un fichier de travail ou d'un état d'avant rejoignent les miens : la règle est celle du shell (presetsMerge, bloc de fusion des presets) — ajout seul, un nom déjà pris est ignoré, l'identifiant est gardé ou donné.
function mergeMine(mine) {
  if (!isObj(mine)) return;
  presetsMerge(LIB.mine, mine, PAYLOAD_TYPES, newPresetId);
}
// Un emport d'un état d'avant garde la clé « m:<rang> » de son preset : elle est remplacée par l'identifiant du preset de ce rang dans `mine` (retrouvé par son nom).
function remapPresetKeys(mine) {
  S.flights.forEach(f => f.units.forEach(u => {
    const lo = u.loadout, m = lo && typeof lo.key === 'string' ? /^m:(\d+)$/.exec(lo.key) : null;
    if (!m) return;
    const p = isObj(mine) && Array.isArray(mine[u.type]) ? mine[u.type][Number(m[1])] : null;
    const hit = isObj(p) ? (LIB.mine[u.type] || []).filter(q => presetName(q) === presetName(p))[0] : null;
    if (hit) lo.key = 'm:' + hit.id;
  }));
}
// Le fichier de travail de la suite : le shell l'écrit (Sauvegarder), l'ouvre (Ouvrir un travail…) et le restaure ; le module ne fait que le lui demander.
function workSave() { try { parent.MP_WORK_SAVE(); } catch (e) { console.warn('[FC] sauvegarde du travail indisponible', e); } }
function workOpen() { try { parent.MP_WORK_OPEN(); } catch (e) { console.warn('[FC] ouverture du travail indisponible', e); } }
// Le shell écrit le travail de toute la suite : il demande d'abord à chaque module d'écrire ce qu'il garde en attente (ici, la frappe regroupée sur 400 ms : flushWork).
window.MP_FLUSH = function () { flushWork(); };
/* L'étape 4 de la trame (le shell) : le chemin d'« Exporter », sauf sous une fenêtre déjà ouverte */
window.MP_REMETTRE = function () { if (!uiModalsOpen().length) exportFile(); };
function exportFile() {
  if (KB.busy || RV.sending) return;
  if (exportIssues().length) {
    UI.exportTried = true;
    refreshBar();
    const bar = document.getElementById('fc-status');
    if (bar && bar.scrollIntoView) bar.scrollIntoView({ block: 'nearest' });
    return;
  }
  const plan = kbPlan();       // des pages de kneeboard : un .zip, fait par kbExport ; sans page, le .json d'aujourd'hui
  fnAsk({
    titleKey: 'fn.export.title', goKey: 'fn.export.go', ext: plan.n ? (plan.zip ? '.zip' : '.json') : '.json',
    name: packageFileName(),
    opener: document.getElementById('btn-export'),
    hand: true,
    run: name => {
      if (kbCount().n) { kbExport(name); return; }
      const text = JSON.stringify(buildPackage(), null, 1);
      shareOrDownload(new Blob([text], { type: 'application/json' }), name + '.json', 'application/json', 'Flight Configurator', fcDownload);
      fcTrameDone();
      showToast(tf('export.done', name + '.json'), { type: 'ok' });
    }
  });
}
// « Tout effacer » : le même pour le Flight Configurator, le Route Planner et le Datacard Generator (gsClearAll, bloc des groupes partagés) ; ici l'écran se vide, les presets et le théâtre restent.
async function clearAll() {
  if (!await askConfirm({ title: t('ft.clear.title'), text: t('ft.clear.text'), verb: t('ft.clear.verb'), danger: true })) return;
  clearTimeout(_saveTimer); _saveTimer = 0;       // une écriture en attente rendrait les groupes à la fiche
  const ok = gsClearAll();
  S.flights = []; S.sel = { f: 0, u: 0 };       // le théâtre commun reste
  GS.removed = [];
  gsMarkAll();       // la fiche est vide : ce que le module a lu d'elle
  UI.clamped = 0;
  UI.exportTried = false;
  UI.rtChoose = null;
  Object.assign(UI.cmp, { saving: false, err: '', st: null });
  renderAll();
  commitNow();
  if (ok) showToast(t('ft.clear.toast'), { type: 'ok' });
}
// ---------- 7. Événements ----------
function addFlight() {
  // le vol sur lequel on travaille garde son état, les autres se replient dès qu'il y a plus de deux vols, le nouveau est déplié
  foldFreeze();
  const prev = S.flights[S.sel.f], nf = newFlight();
  S.flights.push(nf);
  if (S.flights.length > 2) S.flights.forEach(x => { if (x !== prev && x !== nf) UI.fold.set(x, 'closed'); });
  UI.fold.set(nf, 'open');
  S.sel = { f: S.flights.length - 1, u: 0 };
  renderAll();
  commitNow();
}
// Un groupe déjà dans la fiche commune des groupes se retire de tous les modules : une question d'abord ; un groupe qui n'y est pas encore se retire sans question.
async function askRemoveFlight(fi) {
  const f = S.flights[fi], g = gsRead();
  if (f && g && g.flights.some(x => x.fcId === f.fcId)) {
    if (!await askConfirm({ title: tf('fl.remove.confirm.title', flightLabel(f, fi)), text: t('fl.remove.confirm.text'), verb: t('ui.verb.remove'), danger: true })) return;
  }
  const i = S.flights.indexOf(f);
  if (i >= 0) removeFlight(i);
}
function removeFlight(fi) {
  if (S.flights[fi] && GS.removed.indexOf(S.flights[fi].fcId) < 0) GS.removed.push(S.flights[fi].fcId);
  const was = S.sel.f === fi;
  S.flights.splice(fi, 1);
  if (was) { S.sel = { f: 0, u: 0 }; Object.assign(UI.cmp, { saving: false, err: '', st: null }); }
  else if (S.sel.f > fi) S.sel.f--;
  renderAll();
  commitNow();
}
function removeUnit(fi, ui) {
  S.flights[fi].units.splice(ui, 1);
  if (S.sel.f === fi && S.sel.u === ui) { S.sel = { f: fi, u: 0 }; Object.assign(UI.cmp, { saving: false, err: '', st: null }); }
  else if (S.sel.f === fi && S.sel.u > ui) S.sel.u--;
  renderAll();
}
function startSavePreset() {
  Object.assign(UI.cmp, { saving: true, err: '', name: '' });
  renderRight();
  const input = document.querySelector('#blk-cmp input[data-k="cmp-name"]');
  if (input) input.focus();
}
function backToUnit() {
  const su = selUnit();
  if (!su) return;
  const gb = document.getElementById('blk-groups');
  if (gb && !gb.open) gb.open = true;       // « Groupes » repliée s'ouvre pour montrer l'unité
  if (!flightOpen(su.f, su.fi)) { setFold(su.f, true); paintFold(); }
  if (su.u.folded) { su.u.folded = false; paintUnitFold(su.fi, su.ui); saveWork(); }      // une unité repliée se déplie pour y revenir
  const el = unitEl(su.fi, su.ui);
  if (!el) return;
  el.scrollIntoView({ block: 'start', behavior: 'smooth' });
  const btn = el.querySelector('[data-act="see-cmp"]');
  if (btn) btn.focus({ preventScroll: true });
}
// Les actions des boutons, par data-act ; c = { b (le bouton), fi (vol), ui (unité) }.
const ACTIONS = {
  'add-flight': () => addFlight(),
  'imp-groups': ({ b }) => impOpen({ opener: b }),
  'rm-flight': c => askRemoveFlight(c.fi),
  'fold': c => { setFold(S.flights[c.fi], !flightOpen(S.flights[c.fi], c.fi)); paintFold(); },
  'add-unit': c => {
    const us = S.flights[c.fi].units, first = !us.length;
    us.push(fcMadeUnit(first ? DEFAULT_TYPE : us[us.length - 1].type));
    if (first && S.sel.f === c.fi) { S.sel.u = 0; renderAll(); } else { renderLeft(); refreshAll(); if (S.sel.f === c.fi) cmpUpdate(); }       // la première unité d'un groupe choisi : la colonne de droite change aussi ; une unité de plus, le bouton « Recopier » de la boîte de l'emport seul
  },
  'rm-unit': c => removeUnit(c.fi, c.ui),
  'fp-plan-g': c => fpPlanOpen(c.fi, S.sel.f === c.fi ? S.sel.u : 0),
  'fp-plan-u': c => fpPlanOpen(c.fi, c.ui),
  'fold-unit': c => { const u = S.flights[c.fi].units[c.ui]; u.folded = !u.folded; paintUnitFold(c.fi, c.ui); saveWork(); },
  'route-pick': c => routePick(c.b.getAttribute('data-rid')),
  'route-change': () => { const su = selUnit(); if (su) { UI.rtChoose = su.f.fcId; renderRouteBlock(); } },
  'route-keep': () => { UI.rtChoose = null; renderRouteBlock(); },
  'route-remove': () => { const su = selUnit(); if (su) { su.f.route = null; delete su.f.routeLink; delete su.f.depFrom; UI.rtChoose = null; routeChanged(); } },
  'fp-gap': c => fpRouteToBase(S.flights[c.fi]),
  'see-route': c => {
    if (S.sel.f !== c.fi) selectUnit(c.fi, 0);
    const b = document.getElementById('blk-route');
    if (b) { if (!b.open) b.open = true; b.scrollIntoView({ block: 'start', behavior: 'smooth' }); }       // « Voir la route » : la boîte repliée s'ouvre
  },
  'copy-radios': c => {
    const f = S.flights[c.fi], src = f.units[c.ui];
    f.units.forEach((u, k) => { if (k !== c.ui && u.type === src.type) { u.radios = clone(src.radios); REFUSED.delete(u); } });       // « Recopier » copie la fiche : jamais un texte refusé, et celui des autres unités s'efface avec leurs valeurs
    renderLeft(); refreshAll();
  },
  'see-kb': c => {
    if (S.sel.f !== c.fi) selectUnit(c.fi, 0);
    const b = document.getElementById('blk-kb');
    if (b) { if (!b.open) b.open = true; b.scrollIntoView({ block: 'start', behavior: 'smooth' }); }       // « Voir le kneeboard » : la boîte repliée s'ouvre
  },
  'kb-view': c => { const row = c.b.closest('.kb-row'); if (row) kbvOpen(row.getAttribute('data-kb'), c.b.closest('.kb-tx') || c.b.closest('.kb-th')); },
  'kb-up': c => kbRowAct(c.b, 'kb-up'),
  'kb-down': c => kbRowAct(c.b, 'kb-down'),
  'kb-rm': c => kbRowAct(c.b, 'kb-rm'),
  'kb-bg': c => kbAddBg(c.b),
  'kb-dg': c => kbAddDg(c.b),
  'kb-ac': () => kbAddAc(),
  'kb-file': () => document.getElementById('fc-in-kb').click(),
  'see-cmp': c => { selectUnit(c.fi, c.ui); const b = document.getElementById('blk-cmp'); if (b && !b.open) b.open = true; if (b && window.matchMedia('(max-width: 1023.98px)').matches) b.scrollIntoView({ block: 'start', behavior: 'smooth' }); },
  'back-unit': () => backToUnit(),
  'cmp-save': () => startSavePreset(),
  'cmp-copy': () => cmpCopy(),
  'cmp-save-cancel': () => { UI.cmp.saving = false; renderRight(); },
  'cmp-save-go': () => cmpSaveGo(),
  'cmp-clear': () => { const su = selUnit(); if (su) { su.u.loadout = null; UI.cmp.saving = false; renderRight(); refreshAll(); } },
  'load-lua': () => document.getElementById('fc-in-lua').click(),
  'rm-mine': c => { (LIB.mine[c.b.getAttribute('data-ty')] || []).splice(Number(c.b.getAttribute('data-i')), 1); saveWork(); renderRight(); }
};
function onClick(e) {
  const b = e.target.closest ? e.target.closest('[data-act]') : null;
  const card = e.target.closest ? e.target.closest('#col-left .fc-unit') : null;
  const empty = e.target.closest ? e.target.closest('#col-left .fc-nounit') : null;
  if (empty) selectUnit(Number(empty.closest('.fc-flight').getAttribute('data-f')), 0);
  if (card && !(b && ['rm-unit', 'rm-flight', 'fold-unit'].indexOf(b.getAttribute('data-act')) >= 0)) selectUnit(Number(card.closest('.fc-flight').getAttribute('data-f')), Number(card.getAttribute('data-u')));
  if (!b || b.disabled || !has(ACTIONS, b.getAttribute('data-act'))) return;
  const fe = b.closest('.fc-flight'), ue = b.closest('.fc-unit');
  ACTIONS[b.getAttribute('data-act')]({
    b: b,
    fi: fe ? Number(fe.getAttribute('data-f')) : -1,
    ui: ue ? Number(ue.getAttribute('data-u')) : (b.hasAttribute('data-u') ? Number(b.getAttribute('data-u')) : -1)
  });
}

// Saisie : on met l'état à jour à chaque touche ; les bornes s'appliquent à la validation du champ (onChange).
function onInput(e) {
  const el = e.target, k = el.getAttribute && el.getAttribute('data-k');
  if (!k) return;
  if (k === 'cmp-name') { UI.cmp.name = el.value; return; }
  if (k === 'prn') return;       // la case s'écrit au « change » (onChange)
  if (k === 'fbase' || k === 'fstart' || k === 'fstand' || k === 'fback') return;       // une liste de la base et des places, la case du retour : au « change »
  const fe = el.closest('.fc-flight'), fi = fe ? Number(fe.getAttribute('data-f')) : -1, f = S.flights[fi];
  const u = f && el.hasAttribute('data-u') ? f.units[Number(el.getAttribute('data-u'))] : null;
  if (k === 'name') { f.name = el.value; paintFlightName(f, fi, fe); paintCmpNames(); if (fi === S.sel.f) renderRouteBlock(); refreshLiveryLists(fe); }
  else if (k === 'uname') { u.name = el.value; paintCmpNames(); refreshLiveryLists(fe); }
  else if (k === 'callsign') u.callsign = el.value;
  else if (k === 'onboard') u.onboard = el.value;
  else if (k === 'chan') {
    const r = Number(el.getAttribute('data-r'));
    const c = Number(el.getAttribute('data-c')), p = parseFreq(el.value);
    if (p.empty || (p.v !== undefined && inBand(radioBand(u.type, r), p.v))) { (u.radios[r] = u.radios[r] || {})[c] = el.value; refusedClear(u, r, c); }       // une saisie valide (un champ vidé aussi) s'écrit
    else refusedSet(u, r, c, el.value);       // refusée : jamais écrite, la fiche garde la valeur d'avant ; le champ garde le texte tapé, marqué, et l'export est bloqué
    paintRadioMsg(fi, Number(el.getAttribute('data-u')), r);
  } else if (LO_FIELDS.indexOf(k) >= 0) {
    const su = selUnit();
    if (su) loTyping(su, k, el);
  } else if (k === 'fuel-bar' || k === 'gun-bar') onBar(k.slice(0, -4), el);
  refreshAll();
}
// Le nom d'un groupe change : son titre, l'étiquette de son bouton de repli et les noms par défaut de ses unités (affichés en grisé) suivent la frappe.
function paintFlightName(f, fi, fe) {
  fe.querySelector('.fc-ftitle').textContent = flightLabel(f, fi);
  const btn = fe.querySelector('.fc-fold');
  if (btn) btn.setAttribute('aria-label', foldLabel(f, fi, flightOpen(f, fi)));
  f.units.forEach((x, ui) => {
    const inp = fe.querySelector(`.fc-unit[data-u="${ui}"] input[data-k="uname"]`);
    if (inp) inp.placeholder = tf('hint.default', unitDefaultName(f, fi, ui));
  });
}
// Un réglage (carburant, leurres, paillettes, canon) de l'unité choisie. Une unité « non renseigné » qu'on règle reçoit un emport « Vide » qui porte ces
// réglages (HQ les posera sans arme) ; tant que la valeur est celle de la table, rien n'est créé. Rend l'emport, ou null.
function loSetting(k, raw) {
  const su = selUnit();
  if (!su) return null;
  if (!su.u.loadout) {
    const c = clampNum(raw, 0, Infinity, k !== 'fuel');
    if (c.v === null || Number(c.v) === loLimit(su.u.type, k)) return null;
    su.u.loadout = makeLoadout(su.u.type, { key: '~empty', label: t('cmp.custom'), src: '' }, {}, null);
    cmpUpdate();       // « Partir de », la ligne et les boutons ; le panneau n'est pas redessiné : le champ garde le focus
  }
  su.u.loadout[k] = raw;
  const was = su.u.loadout.modified;
  loTouch(su.u.loadout);
  if (su.u.loadout.modified !== was) { const line = document.getElementById('cmp-lo-line'); if (line) line.innerHTML = cmpLineHtml(su.u.loadout); }      // la puce « modifié » paraît ou s'efface
  return su.u.loadout;
}
// La valeur d'avant d'un champ : prise à la première frappe (l'emport, ou rien, tel qu'il était), rendue si la saisie est refusée à la validation.
function loRemember(su, k) {
  const p = UI.loPrev;
  if (p && p.u === su.u && p.k === k) return p;
  return (UI.loPrev = { u: su.u, k: k, lo: su.u.loadout, v: su.u.loadout ? su.u.loadout[k] : String(loLimit(su.u.type, k)) });
}
// Une frappe dans un champ : une valeur dans la règle s'écrit tout de suite (la barre, la masse au décollage et le fichier de travail la suivent) ; une valeur hors règle ne s'écrit pas :
// elle est refusée à la validation du champ (commitLoadoutField).
function loTyping(su, k, el) {
  loRemember(su, k);
  const q = loCheck(su.u.type, su.u.loadout, k, el.value, el.validity && el.validity.badInput);
  if (q.err) return;
  loSetting(k, q.text);
  if (BAR_KEYS.indexOf(k) >= 0) paintBar(k, barPct(su.u.type, k, q.text), true);
  cmpUpdateTotal();
}
// La barre bouge (carburant ou canon) : elle écrit sa valeur dans le champ et dans l'emport ; une saisie la replace (loTyping).
function paintBar(k, pct, moveBar) {
  const bar = document.querySelector(`#blk-cmp input[data-k="${k}-bar"]`), out = document.getElementById(k + '-pct');
  if (!bar || pct === null) return;
  if (moveBar) bar.value = String(pct);
  bar.style.setProperty('--p', pct + '%');
  bar.setAttribute('aria-valuetext', tf('lo.pct', pct));
  if (out) out.textContent = tf('lo.pct', pct);
}
function onBar(k, el) {
  const su = selUnit();
  if (!su) return;
  const pct = Number(el.value), v = barValue(su.u.type, k, pct);
  UI.loPrev = null;       // la barre ne sort jamais de la règle : elle n'a pas de valeur d'avant à rendre
  loSetting(k, v);
  const num = document.querySelector(`#blk-cmp input[data-k="${k}"]`);
  if (num) num.value = loShow(k, v, su.u.type);
  paintBar(k, pct, false);
  cmpUpdateTotal();
}
// Validation d'un champ : une valeur hors règle est refusée — la valeur d'avant revient dans le champ et dans l'emport, et un toast dit la règle ; une valeur dans la règle se range (texte normalisé).
function commitLoadoutField(k, el) {
  const su = selUnit();
  if (!su) return;
  const prev = loRemember(su, k), q = loCheck(su.u.type, su.u.loadout, k, el.value, el.validity && el.validity.badInput);
  UI.loPrev = null;
  const emptied = String(el.value).trim() === '' && !(el.validity && el.validity.badInput);       // un champ vidé : comme au Loadout Editor, il n'a pas été touché ; la valeur d'avant revient, sans message
  if (q.err) {
    if (!prev.lo && su.u.loadout) su.u.loadout = null;                      // l'unité n'avait pas d'emport : celui que la frappe a créé s'en va avec elle
    else if (su.u.loadout) { su.u.loadout[k] = prev.v; loTouch(su.u.loadout); }
    el.value = loShow(k, prev.v, su.u.type);
    if (!emptied) showToast(q.err, { type: 'err' });
    if (BAR_KEYS.indexOf(k) >= 0) paintBar(k, barPct(su.u.type, k, prev.v), true);
    cmpUpdate();
  } else {
    loSetting(k, q.text);
    el.value = loShow(k, q.text, su.u.type);
    if (BAR_KEYS.indexOf(k) >= 0) paintBar(k, barPct(su.u.type, k, q.text), true);
    cmpUpdateTotal();
  }
  refreshAll();
}
// Le type d'une unité change : ses radios prennent les défauts du nouveau type et son emport ne vaut plus (ils suivent le type) ; la livrée choisie reste si le nouveau type l'a, sinon l'unité reprend sa livrée par défaut. S'il y en a à perdre (des radios saisies autres que les défauts du type d'avant, un emport, des options), une confirmation ; refusée, la liste revient à l'ancien type.
async function changeUnitType(f, fi, ui, el) {
  const u = f.units[ui], nt = el.value;
  if (!u || nt === u.type || PAYLOAD_TYPES.indexOf(nt) < 0) return;
  if (((radioCount(f, u) > 0 && !fcRadiosAreDefault(u)) || !!u.loadout || (isObj(u.props) && Object.keys(u.props).length > 0)) && !await askConfirm({ title: tf('u.type.confirm.title', unitLabel(f, fi, u, ui)), text: t('u.type.confirm.text'), verb: t('ui.verb.change'), danger: true })) { el.value = u.type; return; }
  if (u.type === nt || f.units[ui] !== u) return;
  u.type = nt; u.radios = fcRadioDefaults(nt); u.loadout = null; u.props = {}; REFUSED.delete(u); fpKeepStand(f, u);
  const lv = u.livery.trim().toLowerCase();
  if (!liveriesFor(nt).some(n => n.toLowerCase() === lv)) u.livery = '';       // une livrée choisie que le nouveau type n'a pas (à la casse et aux espaces de bout près) s'efface : l'unité reprend son défaut
  Object.assign(UI.cmp, { saving: false, err: '', st: null });
  renderAll();
}
function onChange(e) {
  const el = e.target, k = el.getAttribute && el.getAttribute('data-k');
  if (el.id === 'cmp-from') { cmpBase(el.value); return; }
  if (el.id === 'cmp-sym') { UI.cmp.sym = el.checked; cmpUpdate(); return; }
  if (el.hasAttribute && el.hasAttribute('data-eq')) { eqChange(el); return; }
  if (el.classList && el.classList.contains('cmp-sel')) { cmpChoose(el.getAttribute('data-st'), el.value); return; }
  if (!k) return;
  if (k === 'fuel-bar' || k === 'gun-bar') return;
  if (LO_FIELDS.indexOf(k) >= 0) { commitLoadoutField(k, el); return; }
  const fe = el.closest('.fc-flight'), f = fe && S.flights[Number(fe.getAttribute('data-f'))];
  if (k === 'prn') {
    const pu = f && f.units[Number(el.getAttribute('data-u'))];
    if (pu) { printSet(f, printKey(pu.type, Number(el.getAttribute('data-r')), Number(el.getAttribute('data-c'))), el.checked); paintPrintBoxes(); refreshAll(); }
  }
  else if (k === 'fbase') fpChooseBase(f, el.value);
  else if (k === 'fback') fpSetBack(f, el.checked);
  else if (k === 'fstart') fpSetStart(f, el.value);
  else if (k === 'fstand') { const fu = f.units[Number(el.getAttribute('data-u'))]; if (fu) fpSetStand(f, fu, el.value); }
  else if (k === 'utype') changeUnitType(f, Number(fe.getAttribute('data-f')), Number(el.getAttribute('data-u')), el);
  else if (k === 'livery') { const u = f.units[Number(el.getAttribute('data-u'))]; if (u) { const ui = Number(el.getAttribute('data-u')); u.livery = el.value; fillLiverySelect(el, f, Number(fe.getAttribute('data-f')), u, ui); refreshAll(); } }
  else if (k === 'coalition') { f.coalition = el.value; if (S.flights.indexOf(f) === S.sel.f) renderRouteBlock(); refreshLiveryLists(fe); refreshAll(); }
}
function onToggle(e) {
  if (e.target && e.target.matches && e.target.matches('details.fc-block')) { boxToggled(e.target); return; }
  const d = e.target, key = d && d.getAttribute && d.tagName === 'DETAILS' ? d.getAttribute('data-key') : null;
  if (!key) return;
  const was = UI.open.has(key);
  if (d.open) UI.open.add(key); else UI.open.delete(key);
  const h = d.querySelector(':scope > summary');
  if (h) h.setAttribute('aria-expanded', String(d.open));
  if (d.open && !was && d.classList.contains('fc-sub')) openFirstPost(d);
}
// Ouvrir « Radios » d'une unité ouvre aussi son premier poste quand aucun poste de cette unité n'est ouvert ; la refermer ne referme pas les postes (l'état de chacun se garde).
// Seule une ouverture à la main compte (was : la clé n'était pas ouverte) : un redessin qui rend « Radios » ouvert, ses postes fermés par l'utilisateur, ne les rouvre pas.
function openFirstPost(sub) {
  const ps = Array.prototype.slice.call(sub.querySelectorAll('details.fc-post'));
  if (!ps.length || ps.some(p => UI.open.has(p.getAttribute('data-key')))) return;
  UI.open.add(ps[0].getAttribute('data-key'));
  ps[0].open = true;
  const h = ps[0].querySelector(':scope > summary');
  if (h) h.setAttribute('aria-expanded', 'true');
}
function onFocusIn(e) {
  const ue = e.target.closest ? e.target.closest('.fc-unit') : null;
  if (ue && !(e.target.matches && e.target.matches('[data-act="rm-unit"], [data-act="fold-unit"], .ui-foldic'))) selectUnit(Number(ue.closest('.fc-flight').getAttribute('data-f')), Number(ue.getAttribute('data-u')));
}

// ----- Barre, langue, thème -----
function loadTheme() {
  const saved = lsGet(KEY_THEME) || 'cw-nato';
  document.body.setAttribute('data-theme', saved);
  document.getElementById('theme-select').value = saved;
}
function loadLang() {
  const saved = lsGet(KEY_LANG);
  CURRENT_LANG = (saved === 'fr' || saved === 'en') ? saved : ((navigator.language || 'fr').startsWith('fr') ? 'fr' : 'en');
  document.documentElement.lang = CURRENT_LANG;
}
/* Drapeaux dessinés (ils ne s'affichent pas en lettres sous Windows) ; le bouton montre la langue vers laquelle il bascule */
const FLAG_FR = '<svg viewBox="0 0 20 14" width="22" height="15" xmlns="http://www.w3.org/2000/svg"><rect width="7" height="14" fill="#002395"/><rect x="7" width="6" height="14" fill="#fff"/><rect x="13" width="7" height="14" fill="#ED2939"/></svg>';
const FLAG_EN = '<svg viewBox="0 0 20 14" width="22" height="15" xmlns="http://www.w3.org/2000/svg"><rect width="20" height="14" fill="#012169"/><path d="M0,0 L20,14 M20,0 L0,14" stroke="#fff" stroke-width="2.8"/><path d="M0,0 L20,14 M20,0 L0,14" stroke="#C8102E" stroke-width="1.6"/><rect x="8" width="4" height="14" fill="#fff"/><rect y="5" width="20" height="4" fill="#fff"/><rect x="9" width="2" height="14" fill="#C8102E"/><rect y="6" width="20" height="2" fill="#C8102E"/></svg>';
/* Au téléphone, dans la suite (sous 720 px) : le théâtre s'abrège dans le bouton de sa liste, comme au Route Planner et au Datacard Generator (la liste ouverte garde les noms entiers) */
const TH_SHORT = {
  fr: { GermanyCW: 'All. GF', PersianGulf: 'Golfe', MarianaIslandsWWII: 'Mar. 1944', Falklands: 'Atl. Sud', Afghanistan: 'Afgh.' },
  en: { GermanyCW: 'CW Germany', PersianGulf: 'Gulf', TheChannel: 'Channel', MarianaIslands: 'Marianas', MarianaIslandsWWII: 'Marianas 44', Falklands: 'S. Atlantic', Afghanistan: 'Afgh.' }
};
function uiBarChanged() {
  const sel = document.getElementById('theatre'), m = sel && TBM.map.get(sel);
  if (m) tbmSync(m);
}
function applyI18nStatic() {
  thFill();
  document.querySelectorAll('[data-i18n]').forEach(el => { el.textContent = t(el.getAttribute('data-i18n')); });
  document.querySelectorAll('[data-i18n-title]').forEach(el => { el.title = t(el.getAttribute('data-i18n-title')); });
  const lang = document.getElementById('btn-lang');
  lang.innerHTML = CURRENT_LANG === 'fr' ? FLAG_EN : FLAG_FR;
  lang.title = t('toolbar.lang.tooltip');
  lang.setAttribute('aria-label', t('toolbar.lang.tooltip'));
  ['open', 'save', 'export', 'clear'].forEach(k => document.getElementById('btn-' + k).setAttribute('aria-label', t(k === 'open' ? 'tb.open.tip' : (k === 'save' ? 'work.save.tip' : (k === 'clear' ? 'tb.clear.tip' : 'tb.' + k)))));
}
/* La langue : le drapeau la change ; le shell l'appelle aussi (un module déjà chargé suit la langue de la suite) */
function setLang(lang) {
  if (lang !== 'fr' && lang !== 'en') return;
  CURRENT_LANG = lang;
  lsSet(KEY_LANG, CURRENT_LANG);
  document.documentElement.lang = CURRENT_LANG;
  if (impIsOpen()) impRender();
  renderAll();
  rvPaintTo();       // la ligne « à qui va le fichier », si la fenêtre est ouverte
}
function bindColumns() {
  const left = document.getElementById('col-left'), right = document.getElementById('col-right');
  [left, right].forEach(root => {
    root.addEventListener('click', onClick);
    root.addEventListener('input', onInput);
    root.addEventListener('change', onChange);
    root.addEventListener('toggle', onToggle, true);
  });
  document.getElementById('fc-tc').addEventListener('click', e => {
    const b = e.target.closest ? e.target.closest('[data-act]') : null, a = b ? b.getAttribute('data-act') : '';
    if (a === 'tc-back') tcBack(); else if (a === 'tc-keep') tcKeep();
  });
  left.addEventListener('focusin', onFocusIn);
  left.addEventListener('keydown', e => {       // le titre d'une page du kneeboard est un bouton : Entrée et Espace ouvrent l'aperçu
    const tx = e.target.closest ? e.target.closest('.kb-tx[role="button"]') : null;
    if (tx && e.target === tx && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); tx.click(); }
  });
  right.addEventListener('click', e => {      // une case du dessin désigne sa station
    const cell = e.target.closest ? e.target.closest('.cmp-st') : null;
    if (cell) { UI.cmp.st = cell.getAttribute('data-st'); cmpUpdate(); }
  });
  right.addEventListener('focusin', e => {
    const row = e.target.closest ? e.target.closest('.cmp-row') : null;
    if (row && UI.cmp.st !== row.getAttribute('data-st')) { UI.cmp.st = row.getAttribute('data-st'); cmpUpdate(); }
  });
}
// Les imports (lot mp-lde-fichiers) : « Ouvrir… » de la barre ne fait plus que le travail entier ; des groupes de HQ, du briefing, d'un paquet ou d'une sauvegarde du travail (la fenêtre d'import commune) se prennent dans la boîte « Importer » de la section Groupes.
function bindToolbar() {
  const on = (id, ev, fn) => document.getElementById(id).addEventListener(ev, fn);
  on('theme-select', 'change', e => { document.body.setAttribute('data-theme', e.target.value); lsSet(KEY_THEME, e.target.value); });
  on('theatre', 'change', e => thSet(e.target.value));
  on('btn-lang', 'click', () => setLang(CURRENT_LANG === 'fr' ? 'en' : 'fr'));
  mnBind();       // le menu « Affichage » ; « Ouvrir… » est un bouton simple, les imports sont dans la boîte « Importer » de la section Groupes
  on('btn-open', 'click', workOpen);
  on('btn-save', 'click', workSave);
  on('btn-export', 'click', exportFile);
  on('btn-clear', 'click', clearAll);
  const fileIn = (id, fn) => on(id, 'change', e => { const files = Array.prototype.slice.call(e.target.files); e.target.value = ''; fn(files); });
  fileIn('fc-in-lua', loadLuaFiles);
  /* Ctrl+S (Cmd+S) : le geste du bouton « Sauvegarder », sauf fenêtre ou menu ouvert */
  document.addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
      e.preventDefault();
      if (!uiModalsOpen().length && !MN.cur && !TBM.cur) document.getElementById('btn-save').click();
    }
  });
}
function init() {
  loadTheme();
  loadLang();
  let saved = null, adoptFailed = false;
  try { saved = JSON.parse(lsGet(KEY_STATE) || 'null'); } catch (e) { saved = null; }
  const ok = isObj(saved) && (saved.v === 1 || saved.v === 2);
  const sel0 = ok ? (saved.v === 2 ? saved.sel : (isObj(saved.state) ? saved.state.sel : undefined)) : undefined;
  try { presetsLoad(ok ? saved : null); } catch (e) { /* l'écran marche sans */ }
  try {
    if (ok && saved.gsMigrateFailed === true) GS.mf = true;
    gsPrintMerge();       // la fusion : les canaux d'une datacard liée que son groupe n'a pas encore passent au groupe (radioPrint), avant que le module ne lise la fiche
    const had = gsRead() !== null;       // la fiche existait avant ce chargement (sinon la migration vient de la bâtir avec les groupes de l'état d'avant)
    gsMigrate(gsPackFn);       // la fiche naît ici si le Route Planner ne l'a pas fait avant : les groupes de l'état d'avant, puis les routes liées par nom
    const gs = gsRead();
    if (gs && had && ok && saved.v === 1 && isObj(saved.state)) {
      // l'état d'avant porte encore ses groupes : la fiche n'est adoptée qu'avec eux
      restoreState(saved.state);
      GS.base = {}; S.flights.forEach(f => { GS.base[f.fcId] = gsStable(f); });
      GS.live = false;
      adoptFailed = !gsAdopt(true);
    } else if (gs) restoreState({ theatre: gs.theatre, flights: gs.flights, sel: sel0 });
    else if (ok && saved.v === 1) { restoreState(saved.state); GS.base = {}; S.flights.forEach(f => { GS.base[f.fcId] = gsStable(f); }); }       // le stockage a refusé la fiche : l'état d'avant, tel qu'il est
    if (ok) remapPresetKeys(saved.mine);
  } catch (e) { /* l'écran marche sans */ }
  if (gsRead() !== null && !adoptFailed) { gsMarkAll(); if (gsMarkRaw()) gsFixRaw(); } else { GS.seen = {}; GS.theatre = ''; GS.live = false; if (gsRead() === null) GS.mf = true; }       // sans fiche (stockage plein), les groupes restent dans fc_state_v1 jusqu'à ce qu'elle puisse être écrite
  S.theatre = thInitial();       // toujours un théâtre : la clé partagée, la fiche, la route enregistrée, le Caucase
  { const k0 = ukRead(); UMASS = k0.mass; UDIST = k0.distance; dspSync(); }
  thFill();
  tcAdopt();
  fpDropStale();       // une base choisie dans un autre théâtre que celui où l'on lit les bases (le théâtre commun a changé le module fermé) tombe : elle n'est lue nulle part, et rien ne la ramène
  TBM.cfg = { others: () => mnClose(false), trig: MENU_TRIG, fitTitle: true, short: (sel, o) => sel.id === 'theatre' && uiBarCompact() ? (TH_SHORT[CURRENT_LANG] || {})[o.value] : '' };       // ce que ce module ajoute à la liste commune
  initToolbarMenus([['theme-select', () => t('toolbar.theme.tooltip')], ['theatre', () => t('tb.theatre'), undefined, true]]);       // la liste du théâtre : le bouton prend la largeur de l'option choisie, comme au Datacard Generator
  initFormMenus(sel => sel.getAttribute('aria-label') || '');
  bindColumns();
  bindToolbar();
  impSetup({ lang: () => CURRENT_LANG, before: fcImportBefore, onImported: fcImported, toast: msg => showToast('\u26a0 ' + msg, { type: 'err' }), loadoutFrom: loadoutFromPayload });       // la fenêtre d'import du bloc commun
  fnBind();                 // la fenêtre « Nom du fichier »
  kbBind();                 // la fenêtre du kneeboard et « + Fichier… »
  const taken = routeSync();      // à l'ouverture : les routes liées reprennent ce que le Route Planner a changé depuis
  const followed = fpFollowAll();       // puis les départs marqués depuis la dernière fois ; sans marque, rien ne s'écrit
  if (taken.changed || followed !== null) writeState();
  renderAll();
  uiThemeWatch((now, was) => { if (/^(cartes|archives)-/.test(now) || /^(cartes|archives)-/.test(was)) boxTitlesSync(); });       // Salle des cartes : le shell pose le thème lui-même, sans redessiner
  fpSay(taken.said, followed || []);
  mlSetup({ lang: () => CURRENT_LANG, read: fcMissionLine, theatreName: theatreName, livery: true });       // la ligne de la mission d'HQ (bloc commun) : ce que le module en prend
  window.addEventListener('pagehide', flushWork);
  window.addEventListener('storage', e => {
    if (e.key === KEY_WING || e.key === null) WL.stale = true;       // les sources de livrée ne se relisent qu'après un évènement de leur clé (ou de clé null), avant de refaire les listes
    if (e.key === KEY_HQ_MISSION || e.key === null) MS.stale = true;
    routeStorage(e); gsStorage(e); if (e.key === KEY_THEATRE) thFollow(); if (e.key === KEY_UNITS) ukFollow(); if (e.key === KEY_PRESETS) presetsFollow();
    if (e.key === KEY_WING || e.key === KEY_HQ_MISSION || e.key === null) { refreshLiveryLists(); refreshSummaries(); }
    if (e.key === KEY_RP_STATE || e.key === null) mlRefresh();       // l'année et « Forcer » du Route Planner : la ligne de la mission d'HQ les suit
  });
  ['click', 'keydown'].forEach(k => document.addEventListener(k, fpFilterReset, true));
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') flushWork(); else routeTakeover(); });       // routeTakeover relit la fiche d'abord
  PR.loud = true;
}
init();
"""

FONTS = """
@font-face { font-family: 'Roboto Mono'; font-weight: 400; font-display: swap; src: url('data:font/woff2;base64,@@ROBOTO_MONO_400@@') format('woff2'); }
@font-face { font-family: 'Stardos Stencil'; font-weight: 400; font-display: swap; src: url('data:font/woff2;base64,@@STARDOS_400@@') format('woff2'); }
@font-face { font-family: 'Stardos Stencil'; font-weight: 700; font-display: swap; src: url('data:font/woff2;base64,@@STARDOS_700@@') format('woff2'); }
@font-face { font-family: 'Oswald'; font-weight: 500; font-display: swap; src: url('data:font/woff2;base64,@@OSWALD_500@@') format('woff2'); }
@font-face { font-family: 'Oswald'; font-weight: 700; font-display: swap; src: url('data:font/woff2;base64,@@OSWALD_700@@') format('woff2'); }
@font-face { font-family: 'B612'; font-weight: 400; font-display: swap; src: url('data:font/woff2;base64,@@B612_400@@') format('woff2'); }
@font-face { font-family: 'B612'; font-weight: 700; font-display: swap; src: url('data:font/woff2;base64,@@B612_700@@') format('woff2'); }
@font-face { font-family: 'B612 Mono'; font-weight: 400; font-display: swap; src: url('data:font/woff2;base64,@@B612_MONO_400@@') format('woff2'); }
@font-face { font-family: 'Barlow Condensed'; font-weight: 500; font-display: swap; src: url('data:font/woff2;base64,@@BARLOW_COND_500@@') format('woff2'); }
@font-face { font-family: 'Barlow Condensed'; font-weight: 600; font-display: swap; src: url('data:font/woff2;base64,@@BARLOW_COND_600@@') format('woff2'); }
"""


def tables_js():
    """Les tables de data/, recopiées telles quelles entre leurs marqueurs : `const NOM = <fichier>;`."""
    out = ''
    for name, fn in TABLES:
        with open(os.path.join(HERE, 'data', fn), encoding='utf-8', newline='') as f:
            txt = f.read()
        assert '</script' not in txt.lower()
        out += '/* %s:BEGIN */\nconst %s = %s;\n/* %s:END */\n' % (name, name, txt.rstrip('\n'), name)
    return out


def radio_defaults_js():
    """Les canaux que l'éditeur de mission met par défaut à chaque type : seulement panel_radio de data/aircraft_templates.json (pydcs), seulement les types qui en ont un ; `const RADIO_DEFAULTS = { "<type>": <panel_radio> };` entre ses marqueurs."""
    with open(os.path.join(HERE, 'data', 'aircraft_templates.json'), encoding='utf-8') as f:
        types = json.load(f)['types']
    obj = {k: v['panel_radio'] for k, v in types.items() if v.get('panel_radio')}
    txt = json.dumps(obj, ensure_ascii=False, separators=(',', ':'))
    assert '</' not in txt
    return '/* RADIO_DEFAULTS:BEGIN */\nconst RADIO_DEFAULTS = %s;\n/* RADIO_DEFAULTS:END */\n' % txt


# Salle des cartes : le Flight Configurator. Les deux colonnes deviennent deux listes à filets (groupes, route, kneeboard, emport) ; une unité : un filet de 3 px à gauche, l'unité choisie un filet or sur un fond or à 6 % ;
# les têtes de boîte en B612 gras, en casse de phrase (le titre, voir fcBoxTitle) ; plus de filet à la couleur de l'outil sur les champs. La fiche de la route (.rt-paper) et les vignettes gardent la palette de document.
CARTES_FC_CSS = r"""
/* ============ SALLE DES CARTES : le Flight Configurator ============ */
body[data-theme^="cartes-"] .fc-cols { gap: 28px; }
body[data-theme^="cartes-"] .editor :is(.fc-block, .fc-flight, .fc-post) { background: transparent !important; border: 0 !important; border-bottom: 1px solid var(--c-filet) !important; border-radius: 0 !important; margin: 0 !important; box-shadow: none !important; }
body[data-theme^="cartes-"] .editor .fc-block > summary.fc-bh { background: transparent !important; background-image: none !important; border: 0 !important; }
body[data-theme^="cartes-"] .editor :is(.fc-bh, .fc-utitle, .fc-ptop) { font-family: 'B612', sans-serif !important; font-weight: 700 !important; font-size: 16px !important; letter-spacing: 0 !important; text-transform: none !important; color: var(--c-tx) !important; }
body[data-theme^="cartes-"] .editor .fc-bh * { text-transform: none !important; letter-spacing: 0 !important; }
body[data-theme^="cartes-"] .editor :is(.fc-count, .fc-sum, .fc-band) { font: 400 12px/1.2 'B612', sans-serif !important; color: var(--c-tx2) !important; letter-spacing: 0 !important; text-transform: none !important; }
body[data-theme^="cartes-"] .editor .fc-unit { background: transparent !important; border: 0 !important; border-left: 3px solid var(--c-filet) !important; border-radius: 0 !important; box-shadow: none !important; }
body[data-theme^="cartes-"] .editor .fc-unit.sel { border-left-color: var(--c-or) !important; background: color-mix(in srgb, var(--c-or) 6%, transparent) !important; }
body[data-theme^="cartes-"] .editor :is(.fc-ch input, .fc-set input, .fc-sel.tbm-trigger):focus { box-shadow: none !important; }
"""



# Archives : le panneau en formulaire (ui_block.archives_form_css), deux feuilles côte à côte ; ici ce qui est propre au Flight Configurator (@E : l'éditeur). La fiche de la route (.rt-paper) garde sa palette de document.
ARCHIVES_FC_FORM_CSS = r"""/* ============ ARCHIVES : le Flight Configurator ============ */
@E :is(#col-left, #col-right) { align-self: start; }
@E #fc-status { background: var(--ar-kraft) !important; border: 0 !important; color: var(--ar-encre) !important; font: 400 14px/1.3 var(--ar-type) !important; }
@E #fc-status.err { border-left: 4px solid var(--ar-rouge) !important; }
/* les boîtes : un filet entre elles ; un groupe au trait */
@E .fc-block { background: none !important; border: 0 !important; border-bottom: 1px solid var(--ar-regle2) !important; margin: 0 !important; box-shadow: none !important; }
@E .fc-bh { font: 600 18px/1 var(--ar-form) !important; letter-spacing: .06em !important; text-transform: uppercase !important; color: var(--ar-encre) !important; }
@E :is(.fc-count, .fc-sum, .fc-band) { font: 400 13px/1.2 var(--ar-type) !important; letter-spacing: 0 !important; text-transform: none !important; }
@E .fc-flight { background: none !important; border: 1px solid var(--ar-encre) !important; padding: 10px 14px 14px !important; }
@E .pk-chk.off { opacity: 1 !important; }       /* la case sans objet reste désactivée ; le nom du canal se lit à 4,5 : 1 */
@E .pk-chk.off input:disabled:not(#_):not(#_) { opacity: .55; }       /* le libellé n'est pas atténué ici : la case l'est */
@E .fc-ftitle { font: 800 24px/1 var(--ar-sten) !important; letter-spacing: .03em !important; }
/* la tête d'un groupe : son titre, sa croix et son repli sur une ligne ; les étiquettes passent dessous si la place manque */
@E .fc-fhead { position: relative; min-height: 44px; padding-right: 92px !important; }
@E .fc-fhead > .pk-x { position: absolute; right: 46px; top: 0; margin: 0 !important; }
@E .fc-fold { max-width: 100%; }
@E .fc-fhead > .ui-foldic { bottom: auto !important; height: 44px !important; }       /* des étiquettes passées dessous ne font pas descendre l'icône de repli */
/* une unité : un filet d'encre en tête ; l'unité choisie sur kraft, avec un filet plus épais à gauche */
@E .fc-unit { background: none !important; border: 0 !important; border-top: 2px solid var(--ar-encre) !important; border-left: 1px solid var(--ar-regle) !important; margin: 12px 0 0 !important; padding: 10px 12px 12px 15px !important; box-shadow: none !important; }
@E .fc-unit.sel { border-left: 4px solid var(--ar-encre) !important; padding-left: 12px !important; background: color-mix(in srgb, var(--ar-kraft) 46%, var(--ar-bond)) !important; }
@E .fc-utitle { font: 600 16px/1 var(--ar-form) !important; letter-spacing: .06em !important; text-transform: uppercase !important; color: var(--ar-encre) !important; }
@E .fc-usum { font: 400 13px/1.4 var(--ar-type) !important; }
@E .fc-sub > .ui-fold-head { font: 600 14px/1.2 var(--ar-form) !important; letter-spacing: .02em !important; text-transform: none !important; border-top: 1px dotted var(--ar-regle) !important; }
/* la « Place » d'une unité : la même case que les autres, la liste puis le bouton du plan derrière un trait */
@E .fp-unit > .fp-pl { gap: 0; }
@E .fp-pl-sel > :is(select, .tbm-trigger) { width: 100% !important; height: 60px !important; padding: 24px 10px 6px !important; border: 0 !important; background-color: transparent !important; }
@E .fp-pl > .fp-btn { height: auto; border: 0 !important; border-left: 1px solid var(--ar-encre) !important; }
@E .fp-places > .fp-btn { height: 60px !important; padding: 24px 10px 6px !important; border: 0 !important; }       /* « Places » du groupe : le libellé est dans la case, le bouton la remplit sans passer dessous */
/* la route : la ligne du groupe, la fiche (sans rotation) et son tableau */
@E .fc-route { background: none !important; border: 0 !important; border-bottom: 1px dotted var(--ar-regle) !important; font: 400 14px/1.3 var(--ar-type) !important; }
@E .fc-route-t { font: 400 14px/1.3 var(--ar-type) !important; color: var(--ar-encre) !important; }
@E .rt-name { font: 800 24px/1 var(--ar-sten) !important; letter-spacing: .03em !important; }
@E .rt-sub { font: 400 13px/1.3 var(--ar-type) !important; }
@E .rt-tab th { font: 600 13px/1 var(--ar-form) !important; letter-spacing: .08em !important; border-top: 1px solid var(--ar-encre) !important; border-bottom: 1px solid var(--ar-encre) !important; }
@E .rt-tab td { font: 400 14px/1.3 var(--ar-type) !important; border-bottom: 1px solid var(--ar-regle2) !important; }
@E .rt-paper { transform: none !important; border: 1px solid var(--ar-encre) !important; box-shadow: none !important; }
@E :where(.fc-small, .fc-msg, .rt-chip, .fc-lo-line, .cmp-sub, .cmp-row > .cmp-oneof, .cmp-row > .cmp-rule, .fc-chip, .kb-acpp, .fc-h) { font-size: 12px !important; }       /* rien sous 12 px (I3) ; :where : une règle du formulaire qui donne une taille garde la main */
"""


def app_js():
    """Le script du module : les textes (JSON) sont posés dans JS_APP."""
    return JS_APP.replace('@@I18N@@', json.dumps({'fr': I18N_FR, 'en': I18N_EN}, ensure_ascii=False, indent=1))


# PDF.js (pdfjs-dist 6.5.438 de npm, Apache-2.0) : les deux fichiers embarqués tels quels (assets.json), vérifiés par leur sha256 ; inertes en fin de page, lus au premier PDF (kbPdfLib)
PDFJS_LIBS = [('lib_pdfjs', 'lib-pdfjs', '3a88402882cfa3e7e72c2c9b5149f52f0f88baf1c5b62aa11a41abdbc2072440'),                 # build/pdf.min.mjs
              ('lib_pdfjs_worker', 'lib-pdfjs-worker', '1e64c8240e54735ec5913b37acd5134747799cb8c6bb3777c70adbc01232d2aa')]  # build/pdf.worker.min.mjs


def pdfjs_html():
    out = '<!-- PDF.js 6.5.438 — Apache 2.0 — embarqué pour les pages PDF du kneeboard -->\n'
    for key, el_id, sha in PDFJS_LIBS:
        txt = A[key]
        if hashlib.sha256(txt.encode('utf-8')).hexdigest() != sha:
            raise SystemExit(f"[ERREUR] {key} : le sha256 ne correspond pas au fichier de pdfjs-dist 6.5.438")
        if '</script' in txt.lower() or '<!--' in txt or '\r' in txt or '\0' in txt:
            raise SystemExit(f"[ERREUR] {key} : texte impossible à embarquer à l'octet dans un <script type=\"text/plain\">")
        out += '<script type="text/plain" id="%s">%s</script>\n' % (el_id, txt)
    return out


def build_html():
    fonts = (FONTS.replace('@@ROBOTO_MONO_400@@', A['ROBOTO_MONO_400'])
                  .replace('@@STARDOS_400@@', A['STARDOS_400'])
                  .replace('@@STARDOS_700@@', A['STARDOS_700'])
                  .replace('@@OSWALD_500@@', A['OSWALD_500'])
                  .replace('@@OSWALD_700@@', A['OSWALD_700'])
                  .replace('@@B612_400@@', A['B612_400'])
                  .replace('@@B612_700@@', A['B612_700'])
                  .replace('@@B612_MONO_400@@', A['B612_MONO_400'])
                  .replace('@@BARLOW_COND_500@@', A['BARLOW_COND_500'])
                  .replace('@@BARLOW_COND_600@@', A['BARLOW_COND_600']))
    js = (build_radio_block() + '\n' + build_radio_bands_block() + '\n' + build_aircraft_types_block() + '\n' + tables_js() + radio_defaults_js() + '\n' + build_payload_block() + '\n' + build_payload_rules_block() + '\n' + PAD2_JS + '\n' + COORD_BLOCK + READNUM_BLOCK + build_magvar_block() + '\n' + build_projection_block() + '\n'
          + build_route_pack_block() + '\n' + build_route_theatre_block() + '\n' + build_group_store_block() + '\n' + build_route_timing_block() + '\n' + build_route_write_block() + '\n' + build_presets_merge() + '\n' + build_work_part_block() + '\n' + build_import_block() + '\n' + build_mission_line_block() + '\n' + build_messages_block() + '\n' + build_credits_block() + '\n' + build_ui_block() + '\n' + JS_TBM.replace('@@TBM_JS@@\n', build_tbm_block()) + '\n' + build_public_host_block() + '\n' + build_charts_pick_block() + '\n' + app_js())
    return brand_tab_icons('<!DOCTYPE html>\n<html lang="fr">\n<head>\n<meta charset="UTF-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0, viewport-fit=cover">\n'
            '<meta name="theme-color" content="#1a1e10">\n<title>Flight Configurator — Mission Plan</title>\n<style>\n'
            + fonts + CSS_COMMON.replace('@@TBM_CSS@@\n', build_tbm_css()) + CSS_FC.replace('@@CP_CSS@@\n', build_charts_pick_css()) + build_messages_css() + build_ui_css() + build_import_css() + build_mission_line_css() + CONTRAST_CSS + build_charte_css() + cartes_panel_css() + CARTES_FC_CSS + archives_de(CARTES_FC_CSS) + cartes_doc_css(['.rt-paper', '.rt-mini', '.rt-thumb', '.kb-mini', '.cmp-view', '.cmp-credit', '.cmp-strip', '.cmp-st']) + archives_form_css('#editor-panel', propre=ARCHIVES_FC_FORM_CSS, deux=('@E', '#col-left, #col-right', '.fc-cols')) + '\n</style>\n'
            '<!-- JSZip v3.10.1 — embarqué pour lire un paquet .zip -->\n<script>' + A['lib_jszip'] + '</script>\n</head>\n'
            + BODY.replace('<body data-theme="cw-nato">\n', '<body data-theme="cw-nato">\n' + SHELL_ONLY_TAG, 1) + '\n<script>\n' + js + '\n</script>\n' + pdfjs_html() + '</body>\n</html>\n')


def main():
    html = build_html()
    out = os.path.join(HERE, 'dist', 'dcs_flight_configurator.html')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write(html)
    print('[OK] dcs_flight_configurator.html written (%d KB)' % (os.path.getsize(out) // 1024))
    check(html)


# Les sept warbirds qui n'ont aucune livrée du jeu dans data/liveries_default.json (le module n'est pas installé là où la table a été relevée) : la liste de leurs livrées ne porte que celles de la fenêtre Wing de HQ.
NO_GAME_LIVERIES = ['MosquitoFBMkVI', 'P-47D-30', 'P-47D-30bl1', 'P-47D-40', 'P-51D-30-NA', 'SpitfireLFMkIX', 'SpitfireLFMkIXCW']

# Familles de textes choisies par programme : « lo.* », « tb.* », « theme.* », « err.code.* », « th.* » (les théâtres)
DYNAMIC_KEY_PREFIXES = ('lo.', 'tb.', 'theme.', 'err.code.', 'th.', 'rule.', 'kb.src.', 'kb.why.')


def check(html):
    """Vérifications du build : parité FR/EN, textes utilisés et sans reste, tables égales à leurs fichiers, syntaxe des scripts, aucune requête réseau, graisses."""
    bad = 0

    def ok(cond, label):
        nonlocal bad
        print('  [%s] %s' % ('OK' if cond else 'ÉCHEC', label))
        if not cond:
            bad += 1

    ok(set(I18N_FR) == set(I18N_EN), 'parité FR/EN : %d clés, écart %s' % (len(I18N_FR), sorted(set(I18N_FR) ^ set(I18N_EN))))
    code = JS_APP + JS_TBM + BODY + build_ui_block() + build_tbm_block()      # les textes des blocs communs (ui.*, f.search) comptent comme utilisés
    used = set(re.findall(r"\bt(?:f)?\('([a-zA-Z0-9_.\-]+)'", code)) | set(re.findall(r'data-i18n(?:-title)?="([^"]+)"', code))
    used |= set(re.findall(r"key: '([a-z]+\.[a-zA-Z0-9_.]+)'", code))
    prefixed = lambda k: k.startswith(DYNAMIC_KEY_PREFIXES)
    ok({k for k in used if not prefixed(k)} <= set(I18N_FR), 'toute clé de texte utilisée existe : manque %s' % sorted(k for k in used - set(I18N_FR) if not prefixed(k)))
    quoted = lambda k: ("'%s'" % k) in code or ('"%s"' % k) in code
    ok(all(quoted(k) or prefixed(k) for k in I18N_FR), 'aucun texte sans usage : reste %s' % sorted(k for k in I18N_FR if not quoted(k) and not prefixed(k)))
    ok(all(any(k in I18N_FR for k in [('work.save.tip' if (a, s) == ('save', '.tip') else 'tb.%s%s' % (a, s))]) for a in ('open', 'save', 'export', 'clear') for s in ('', '.tip')), 'textes de la barre présents')
    # les quatre tables : la copie de la page égale le fichier de data/
    for name, fn in TABLES:
        mm = re.search(r'/\* %s:BEGIN \*/\nconst %s = (.*);\n/\* %s:END \*/' % (name, name, name), html, re.S)
        with open(os.path.join(HERE, 'data', fn), encoding='utf-8', newline='') as f:
            txt = f.read().rstrip('\n')
        ok(bool(mm) and mm.group(1) == txt, 'table %s égale à data/%s' % (name, fn))
    # les canaux par défaut : la copie de la page est la seule table panel_radio de data/aircraft_templates.json, une fois
    ok(html.count(radio_defaults_js()) == 1, 'RADIO_DEFAULTS : panel_radio des types qui en ont un (data/aircraft_templates.json), recopié une fois')
    # les règles d'emport recopiées du Loadout Editor : le bloc est inséré tel quel, chacune de ses dix déclarations est dans la page, et rien d'autre ne les redéfinit
    rules_blk = build_payload_rules_block()
    ok(rules_blk in html and html.count(rules_blk) == 1, "bloc des règles d'emport inséré tel quel, une fois")
    missing = [n for n in PAYLOAD_RULES_NAMES if not re.search(r'^(?:function %s\(|(?:const|let) %s =)' % (n, n), html, re.M)]
    ok(not missing, "les dix déclarations recopiées du Loadout Editor sont dans la page : manque %s" % missing)
    ok(all(len(re.findall(r'^(?:function %s\(|(?:const|let) %s =)' % (n, n), html, re.M)) == 1 for n in PAYLOAD_RULES_NAMES), "chaque déclaration recopiée n'est déclarée qu'une fois")
    ok(not re.search(r'\bpayloadPylonNumbers\b|\bpayloadLureLimits\b', html), "payloadPylonNumbers et payloadLureLimits (jamais appelées) ne sont plus dans la page")
    ok(html.index(rules_blk) > html.index(build_payload_block()) and html.index('const PAYLOAD_GAME_RULES =') < html.index(rules_blk), "les règles viennent après le bloc de l'emport et après leur table")
    # les textes « rule.* » : exactement l'id « game » et les ids des règles écrites (PAYLOAD_RULES), en FR comme en EN
    mrules = re.search(r'const PAYLOAD_RULES = (\{.*?\})\n;', rules_blk, re.S)
    rules = json.loads(mrules.group(1)) if mrules else {}
    ids = {'game', 'oneof'}
    for lst in rules.values():
        for r in lst:
            if r.get('k') == 'rack':       # la règle de rack ne rend que les ids de ses matrices (sym, asym, bombs), jamais le sien
                ids |= set(r['sym'].values()) | set(r['asym'].values()) | {r['bombs']['id']}
            else:
                ids.add(r['id'])
    for lang, tx in (('FR', I18N_FR), ('EN', I18N_EN)):
        have = {k[5:] for k in tx if k.startswith('rule.')}
        ok(have == ids, "textes rule.* (%s) : un par règle, aucun de trop (écart %s)" % (lang, sorted(have ^ ids)))
    # les livrées par défaut : chaque type du FC a sa liste (la table peut porter d'autres types, HQ s'en sert), des noms de texte, sans doublon à la casse près
    with open(os.path.join(HERE, 'data', 'liveries_default.json'), encoding='utf-8') as f:
        liv = json.load(f)
    ptm = re.search(r"const PAYLOAD_TYPES = \[(.*?)\];", html)
    ptypes = re.findall(r"'([^']+)'", ptm.group(1)) if ptm else []
    nolv = [k for k in ptypes if not (isinstance(liv.get(k), list) and liv[k])]
    ok(bool(ptypes) and sorted(nolv) == sorted(NO_GAME_LIVERIES), 'livrées par défaut : chaque type de PAYLOAD_TYPES (%d) a sa liste, sauf les sept warbirds sans livrée du jeu (%s) ; %d types dans la table' % (len(ptypes), ', '.join(sorted(nolv)), len(liv)))
    ok(all(isinstance(v, list) and v and all(isinstance(n, str) and n.strip() == n and n for n in v) and len({n.lower() for n in v}) == len(v) for v in liv.values()), 'livrées par défaut : des noms non vides, sans espace de bout ni doublon à la casse près')
    ok('input[data-k="livery"]' not in html and 'data-k="livery" role="combobox"' not in html, 'le champ Livrée est une liste, plus un texte libre')
    ok(not re.search(r'\blvOpen\b|\blvItems\b|\blvChoose\b|\blvClose\b|\bisLiveryField\b|\bseenLiv\b|u\.livery\.ph', html), 'plus de panneau de suggestions de livrée ni de suggestions tirées des paquets, de la mission d\'HQ ou des autres unités')
    ok('n.toLowerCase() === cur.toLowerCase()' in html and 'names[k] = cur' in html, 'une livrée égale à un nom de la liste à la casse près prend la place de ce nom (un seul nom, son écriture à elle)')
    ok(not re.search(r'\bhqMission\b|\breadHqMission\b|\bHQ_MISSION_SCHEMAS\b|\bUI\.hq\b', html), 'plus de lecteur de la mission d\'HQ sous ses anciens noms (hqMission, readHqMission, UI.hq)')
    fns = re.findall(r'^function (\w+)\(', JS_APP, re.M)
    def fn_body(name):
        mm = re.search(r'^function %s\(.*?^}' % name, JS_APP, re.S | re.M)
        return mm.group(0) if mm else ''
    ok(JS_APP.count('lsGet(KEY_HQ_MISSION)') == 1 and 'lsGet(KEY_HQ_MISSION)' in fn_body('missionFlights'), 'la mission d\'HQ n\'est lue que par missionFlights (le bloc d\'import commun lit la sienne pour l\'import)')
    ok(len(re.findall(r'\bmissionFlights\(', JS_APP)) == 2 and 'missionFlights()' in fn_body('missionLivery'), 'missionFlights n\'est appelée que par missionLivery, que liveryAuto seule appelle : ' + ', '.join(f for f in fns if 'missionLivery(' in fn_body(f)))
    ok([f for f in fns if 'missionLivery(' in fn_body(f) and f != 'missionLivery'] == ['liveryAuto'], 'missionLivery n\'est appelée que par liveryAuto')
    ok("if (!liveriesFor(nt).some(n => n.toLowerCase() === lv)) u.livery = '';" in html, "changer le type d'une unité efface sa livrée choisie si le nouveau type ne l'a pas (l'unité reprend alors son défaut)")
    ok('data-k="livery" data-repick' in html and html.replace(build_tbm_block(), '').count('data-repick') == 1 and "if (!changed && !sel.hasAttribute('data-repick')) return;" in build_tbm_block(), 'seul le champ Livrée porte data-repick, et tbmChoose du module re-lance input puis change pour lui seul')
    ok('raw ===' not in fn_body('wingRead') + fn_body('missionFlights') and 'if (!WL.stale) return WL;' in fn_body('wingRead') and 'if (!MS.stale) return MS.flights;' in fn_body('missionFlights'), 'wingRead et missionFlights ne relisent leur clé qu\'une fois marquées à relire (plus de comparaison de la chaîne entière)')
    ok(JS_APP.index('WL.stale = true') < JS_APP.index('refreshLiveryLists(); refreshSummaries();') and 'MS.stale = true' in JS_APP and JS_APP.count('WL.stale = true') == 1 and JS_APP.count('MS.stale = true') == 1, 'l\'écouteur storage marque les sources à relire (clé ou clé null) avant de refaire les listes')
    ok(JS_APP.index('WL.stale = true') < JS_APP.index('routeStorage(e); gsStorage(e);') and JS_APP.index('MS.stale = true') < JS_APP.index('routeStorage(e); gsStorage(e);'), 'l\'écouteur storage marque les sources à relire avant tout autre suivi (route, fiche, théâtre, unités)')
    lo = fn_body('liveryOptions')
    ok("u.livery.keep" in lo and lo.count("t('u.livery.keep')") == 1 and re.search(r"else opts\.push\(\{ v: '', l: t\('u\.livery\.keep'\) \}\)", lo) is not None, "« Inchangée » n'est plus en tête : seul le repli d'une liste vide sans valeur la garde")
    ok("const v = liveryValue(u); return v !== '' ? v : liveryAuto(f, fi, u, ui);" in html, 'liveryShown : le choix de l\'utilisateur, sinon liveryAuto')
    ok("liveryId: liveryShown(f, fi, u, ui) || null" in html and 'liveryId: u.livery' not in html, 'l\'export écrit le nom affiché')
    ok(all(not re.search(r'\bu\.livery(?![.\w])', fn_body(n)) for n in ('flightSummary', 'unitSummary', 'buildPackage', 'liveryOptions', 'liveryAuto', 'missionLivery')), 'les résumés, l\'export et les options ne lisent pas u.livery : ils lisent liveryShown')
    ok(all(k in html for k in ("e.key === KEY_WING || e.key === KEY_HQ_MISSION || e.key === null", "refreshLiveryLists(fe)")), 'les listes de livrées suivent wing_config_v1, la mission d\'HQ, et un nom ou une coalition changés')
    ok("const KEY_WING = 'wing_config_v1';" in html and 'refreshLiveryLists' in html, 'les listes de livrées lisent wing_config_v1 et suivent son changement')
    scripts = re.findall(r'<script(?![^>]*\bsrc=)(?![^>]*type="text/plain")[^>]*>(.*?)</script>', html, re.S)
    for i, s in enumerate(scripts):
        tmp = os.path.join(HERE, '.fc_check_%d.js' % i)
        with open(tmp, 'w', encoding='utf-8') as f:
            f.write(s)
        r = subprocess.run(['node', '--check', tmp], capture_output=True, text=True)
        os.remove(tmp)
        ok(r.returncode == 0, 'node --check du script %d%s' % (i + 1, '' if r.returncode == 0 else ' : ' + r.stderr[:300]))
    # PDF.js : les deux textes de npm, inertes (type text/plain), une fois chacun, en fin de page après le commentaire de sa licence ; leur syntaxe de module vérifiée par node
    for key, el_id, sha in PDFJS_LIBS:
        tag = '<script type="text/plain" id="%s">%s</script>' % (el_id, A[key])
        ok(html.count(tag) == 1 and html.index(tag) > html.index('<!-- PDF.js 6.5.438 — Apache 2.0 — embarqué pour les pages PDF du kneeboard -->') and A[key].startswith('/**\n * @licstart'), 'PDF.js : %s embarqué tel quel (sha256 %s…), inerte, avec son en-tête de licence' % (key, sha[:12]))
        tmp = os.path.join(HERE, '.fc_check_%s.mjs' % key)
        with open(tmp, 'w', encoding='utf-8') as f:
            f.write(A[key])
        r = subprocess.run(['node', '--check', tmp], capture_output=True, text=True)
        os.remove(tmp)
        ok(r.returncode == 0, 'node --check de %s (module)%s' % (key, '' if r.returncode == 0 else ' : ' + r.stderr[:300]))
    own = html.replace(A['lib_jszip'], '').replace(A['lib_pdfjs'], '').replace(A['lib_pdfjs_worker'], '')
    ok(not re.search(r'XMLHttpRequest|WebSocket|sendBeacon|<script[^>]*\bsrc=|<link[^>]*href=["\']http', own), 'aucune requête réseau (hors JSZip et PDF.js, qui n\'en font pas : PDF.js lit les octets du fichier choisi)')
    # deux lectures du réseau, au même hôte (l'adresse publique de la suite) : les plans des aérodromes (dcs-plans-v1), par fpPlanIndex (l'index) et fpPlanFor (le plan), rien avant l'ouverture d'un plan ;
    # et les pages de DCS Airfield Charts pour le kneeboard (dcs-fiches-v1), par kbAcIndex (l'index, à l'ouverture de « + Charts… ») et kbAddAc (chaque page ajoutée)
    nf = re.findall(r'\bfetch\(', own)
    ok(len(nf) == 4 and 'fetch(FP_PLANS + encodeURIComponent(th)' in fn_body('fpPlanIndex') and 'fetch(url)' in fn_body('fpPlanFor') and "const url = FP_PLANS + encodeURIComponent(th) + '/' + e.fichier;" in fn_body('fpPlanFor')
       and "const FP_PLANS = PUBLIC_TILES + 'plans/'" in own, 'accès au réseau : fetch des plans de DCS Airfield Charts (fpPlanIndex, fpPlanFor), sous PUBLIC_TILES + « plans/ »')
    ok(len(re.findall(r'\bfetch\(', build_charts_pick_block())) == 2 and "fetch(CP_FICHES + encodeURIComponent(th) + '/index.json', { cache: 'no-cache' })" in build_charts_pick_block() and "const CP_FICHES = PUBLIC_TILES + 'fiches/'" in own
       and 'cpLoad(md, () => KB.md === md, kbModalRender)' in fn_body('kbAddAc') and 'await cpBlob(md.th, p)' in fn_body('kbAddAc') and 'fetch(' not in fn_body('kbAddAc'),
       'second accès au réseau : les pages de DCS Airfield Charts du kneeboard, par le bloc commun (cpIndex à l\'ouverture de « + Charts… », cpBlob pour chaque page ajoutée), sous PUBLIC_TILES + « fiches/ »')
    ok(JS_APP.count('fpPlanFor(') == 2 and 'fpPlanFor(rTh(), b.id)' in fn_body('fpPlanOpen') and JS_APP.count('fpPlanIndex(') == 2 and 'fpPlanIndex(th).then' in fn_body('fpPlanFor'), "les plans ne sont demandés que par l'ouverture d'un plan (fpPlanOpen → fpPlanFor → fpPlanIndex)")
    own_w = re.sub(r"font:\s*600\b[^;}]*'Barlow Condensed'", '', re.sub(r'@font-face\s*\{[^}]*\}', '', own))       # les déclarations des faces ne sont pas des emplois ; Barlow Condensed a sa face 600 (Salle des cartes)
    own_w = re.sub(r'font:\s*(600\b[^;}]*var\(--ar-form\)|800\b[^;}]*var\(--ar-sten\))', '', own_w)       # de même sous Archives : Barlow Condensed a sa face 600, Big Shoulders Stencil Display sa seule face, la 800 (posées par le shell)
    ok(not re.search(r'font-weight:\s*(600|800|900|bold)|font:\s*(600|800|900|bold)\b', own_w), 'aucune graisse sans sa face (R295)')
    ok('/* ===== POSTES RADIO (COMME AU COCKPIT) ===== */' in html and '/* ===== EMPORT (PRESETS ET PAYLOAD) ===== */' in html, 'blocs partagés présents')
    for label, blk in (('bandes et postes non pré-réglés', build_radio_bands_block()), ('déclinaison', build_magvar_block()), ('projections', build_projection_block()), ('points de paquet', build_route_pack_block()), ('théâtre d\'une route', build_route_theatre_block()), ('groupes partagés', build_group_store_block()), ('écriture d\'une route', build_route_write_block()), ('heures d\'une route', build_route_timing_block()), ('fusion des presets (celle du shell)', build_presets_merge()),
                       ('lecture d\'une sauvegarde (script)', build_work_part_block()), ('import commun (script)', build_import_block()), ('import commun (feuille)', build_import_css()), ('import commun (fenêtre)', build_import_html()),
                       ('ligne de la mission d\'HQ (script)', build_mission_line_block()), ('ligne de la mission d\'HQ (feuille)', build_mission_line_css()),
                       ('messages communs (script)', build_messages_block()), ('messages communs (feuille)', build_messages_css()),
                       ('interface commune (script)', build_ui_block()), ('interface commune (feuille)', build_ui_css()),
                       ('charts à choisir (script)', build_charts_pick_block()), ('charts à choisir (feuille)', build_charts_pick_css())):
        ok(blk in html, 'bloc %s inséré tel quel' % label)
    ok(build_aircraft_types_block() in html and html.count('const GAME_AIRCRAFT_NAMES') == 1 and 'TYPE_LABEL' not in html, "table des types et des noms du jeu insérée tel quel, une fois ; plus de TYPE_LABEL")
    ok(True, "empreinte du bloc d'interface commun : %s" % ui_fingerprint())
    ui_verify_bar(html)
    charts_pick_verify(html, {k[3:]: v for k, v in I18N_FR.items() if k.startswith('th.')}, {k[3:]: v for k, v in I18N_EN.items() if k.startswith('th.')})
    ok(not re.search(r"'kb\.ac\.", ''.join(I18N_FR) + ''.join(I18N_EN)) and not re.search(r"\bt\('kb\.ac\.|\bkbAc[A-Z]|\bKB_FICHES|\bKB_AF\b|\bkbNorm", JS_APP) and re.search(r'\bcpNew\(S\.theatre\)|cpNew\(th\)', fn_body('kbAddAc')) is not None,
       "la fenêtre « + Charts… » vient du bloc commun : plus de clé kb.ac.* dans le dictionnaire du module, plus de kbAc*, KB_FICHES, KB_AF ni kbNorm dans son script")
    credits_verify(html)
    mission_line_verify(html, 'fcMissionLine', 'declSource(', 3)
    fcl = re.search(r'^function fcMissionLine\(\).*$', JS_APP, re.M).group(0)
    ok('rpRead(' not in fcl and 'rpNav()' in fcl and 'rpNavOf(st)' in fn_body('rpRead'), "la ligne de la mission d'HQ lit seulement l'affichage des caps (rpNav), dont rpRead partage la normalisation (rpNavOf)")
    ok('rTh()' in fn_body('missionLivery') and 'MS.theatre' in fn_body('missionLivery') and 'MS.theatre' in fn_body('missionFlights'), "missionLivery ne prend la mission d'HQ que si son théâtre est celui de la fiche (rTh)")
    pt, it = re.search(r"const PAYLOAD_TYPES = \[(.*?)\];", build_payload_block()), re.search(r"const IMP_TYPES = \[(.*?)\];", build_import_block())
    ok(bool(pt) and bool(it) and pt.group(1) == it.group(1), 'les types du bloc d\'import sont ceux de PAYLOAD_TYPES')
    ok(COORD_BLOCK + READNUM_BLOCK in html and hashlib.sha256(COORD_BLOCK.encode('utf-8')).hexdigest()[:16] == COORD_SHA16, 'bloc de coordonnées inséré tel quel, empreinte %s' % COORD_SHA16)
    ok(re.search(r"function fcFlightIcons\(\) \{\s*uiFoldAll\(Array\.prototype\.slice\.call\(document\.querySelectorAll\('#col-flights \.fc-flight > \.fc-fhead'\)\), \{ min: 1, ", JS_APP) is not None, "« Tout replier » des groupes : l'icône dès un groupe (fcFlightIcons passe min: 1, sans condition sur le nombre de groupes)")
    ok(re.search(r"function fcUnitIcons\(fi\) \{.*?uiFoldAll\(f\.units\.length > 1 \? [^\n]*\{ any: anyUnitOpen\(f\)", JS_APP, re.S) is not None and 'cfg.min || 2' in build_ui_block(), "« Tout replier » : deux par défaut (uiFoldAll), les unités d'un groupe gardent deux (aucun min)")
    if bad:
        sys.exit(1)


if __name__ == '__main__':
    main()
