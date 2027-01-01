#!/usr/bin/env python3
"""Bloc « FICHIER DE TRAVAIL DE LA SUITE » : un seul fichier JSON pour tout le travail de Mission Plan, écrit et lu par le shell seul.

Les outils n'en ont qu'un appel (window.parent.MP_WORK_SAVE(), MP_WORK_OPEN(), MP_WORK_OPEN_TEXT(texte, nom), MP_WORK_EXAMPLE(groupe)) et, s'ils diffèrent l'écriture d'une clé du fichier, une fonction
window.MP_FLUSH() que le shell appelle avant de lire le stockage. Le bloc ne s'insère que dans le shell (build_mission_plan.py) ; il ne touche pas au DOM des outils.

Quatre textes :
  build_block() — le script : SUITE_KEYS, le format, MP_WORK_SAVE (la fenêtre du nom, puis le téléchargement), MP_WORK_OPEN / MP_WORK_OPEN_TEXT (le remplacement du travail, sans question,
                  suivi du toast « Restaurer » 12 s), la restauration, le calme du stockage (les constantes et la règle de gsSettled, group_store_block.py),
                  « Ouvrir sans perdre » (la question Ajouter ou Remplacer, et le travail d'avant)
  build_html()  — la fenêtre du nom, la question « Tout effacer », la question « Ajouter ou Remplacer » et la fenêtre « Ouvrir un travail » : des .ui-modal, de la forme de celles des outils (feuille de ui_block.build_css(), insérée telle quelle dans le shell)
  build_css()   — les variables de couleur de ces deux feuilles (ui_block et messages_block) et la feuille du toast : la valeur qu'elles ont dans les six outils, thème par thème, posées sur la fenêtre
                  et sur #toast seulement (le shell garde ses propres --paper, --amber… pour le mur)
  THEME_VARS    — la table de ces valeurs, que le build de la suite compare au CSS de chacun des six outils

Le format (un JSON) :
  { "format": "dcs-mission-plan-work-v1", "createdAt": "<ISO 8601>", "version": "<APP_VERSION du shell>", "theatre": "<théâtre de mp_theatre_v1, ou null>",
    "keys": { "<clé>": "<la valeur au stockage, chaîne telle quelle>" },
    "kneeboard": { "<id>": { "title": "<titre>", "jpeg": "<base64 des octets du Blob gardé>" } } }
Une clé absente du stockage n'est pas écrite ; les valeurs sont les chaînes du stockage, à l'octet. Le fichier est indenté de deux espaces.
Le champ « kneeboard », facultatif et après « keys », porte les images des pages gardées dans le navigateur (IndexedDB mp_kneeboard_v1) que citent les lignes de flight_set_v1 (src ac, pdf ou img) ; sans image à écrire, il est absent.
SUITE_KEYS = les clés de contenu des outils du Flight Leader (GS_CONTENT_KEYS de group_store_block.py, dans son ordre) + celle du briefing + celle de Recon Station (sans l'image source) + les deux trames + mp_mission_v1 + SUITE_LIBS.
mp_mission_v1 ({ event_id, occ_date, titre, debut }) : la mission de la Ready Room pour laquelle le travail est préparé ; elle voyage comme le théâtre, hors du contenu et des deux groupes de l'exemple, et « Tout effacer » la retire.
SUITE_LIBS = les bibliothèques personnelles qui voyagent dans le fichier de travail et ne sont jamais retirées (bg_templates_v1, les gabarits du Briefing Generator, puis fc_presets_v1, les presets d'emport du Flight Configurator) : dans aucun groupe, hors de GS_CONTENT_KEYS.
L'exemple : un seul, chargé par groupe d'outils (SUITE_GROUPS : « mc », le Mission Commander, et « fl », le Flight Leader). Le build du shell embarque les deux fichiers d'exemple (samples/example_work_fr.json et _en.json,
au format ci-dessus) dans SUITE_EXAMPLES ({ fr, en }) ; MP_WORK_EXAMPLE(g) remplace les clés du groupe par celles de l'exemple de la langue du shell et rouvre les seuls outils du groupe.
Hors du fichier : les préférences d'écran (langue, thème, replis, affichage, partages d'écran, calques de carte), la mission d'HQ (mission_snapshot_v1) et la configuration Wing (wing_config_v1).
Ouvrir : une clé de la suite que le fichier ne porte pas est retirée, sauf mp_units_v1 et mp_nav_v1 (les réglages) et celles de SUITE_LIBS (les bibliothèques), qui restent telles quelles ; une clé dont la valeur n'est pas un JSON lisible est écrite, et le toast le dit.
Une clé de SUITE_LIBS que le fichier porte est AJOUTÉE à la vôtre, jamais écrasée (une fusion par bibliothèque, SUITE_LIB_MERGE : suiteLibMerge pour les gabarits, suitePresetsMerge pour les presets) ; ni Exemple, ni Tout effacer, ni Effacer n'y touchent ;
Restaurer défait l'ouverture, bibliothèques ajoutées comprises. Un fichier qui ne porte que des bibliothèques les ajoute et garde le travail (toast work.libs).
Ouvrir remet aussi dans le navigateur les images du champ « kneeboard » que le fichier cite et que le magasin n'a pas déjà ; un échec d'écriture n'arrête pas l'ouverture (le toast le dit). Aucun geste n'efface une image.
Ouvrir sans perdre : MP_WORK_OPEN_TEXT reste le remplacement sans question ; les deux entrées de l'utilisateur (le fichier choisi, le lien d'un partage) passent par suiteOpenUser, qui demande d'abord, quand il y a quelque chose à perdre, d'ajouter les vols
du fichier aux vôtres (suiteAddPlan, un calcul sans stockage ni écran) ou de remplacer le travail. Le travail d'avant (le dernier remplacé ou effacé) est gardé dans la base mp_work_prev_v1, une seule entrée ; la clé mp_work_prev_v1, hors du fichier
de travail, le décrit ; « Ouvrir… » le propose. Le shell porte aussi les blocs work_part_block (workRoutes) et aircraft_types_block (gameAircraftName), que build_mission_plan.py insère avant celui-ci.
Le briefing vit sous briefing_state_v2 ; le shell migre l'ancien nom au démarrage, par déplacement (suiteMigrateBriefing), et lit un fichier d'avant sous le nom neuf (suiteFileKeys).
Les presets qu'un état d'avant garde dans fc_state_v1.mine migrent au démarrage vers fc_presets_v1 (suiteMigratePresets) ; tant qu'ils y sont, Ouvrir et l'exemple les reportent (suiteCarryMine) ; Sauvegarder n'écrit jamais mine.

La règle de fusion des presets (presetsMerge) est UNE seule fonction, écrite ici (PRESETS_MERGE_JS) : le shell la porte dans ce bloc, le Flight Configurator la reprend par build_presets_merge() et son mergeMine l'appelle.

Usage (par le build) : from suite_file_block import build_block, build_html, build_css, build_presets_merge, THEME_VARS
"""
import re

import json

import payload_block
from charts_pick_block import TH_NAMES

BLOCK_BEGIN = '/* ===== FICHIER DE TRAVAIL DE LA SUITE ===== */'
BLOCK_END = '/* ===== FIN DU FICHIER DE TRAVAIL DE LA SUITE ===== */'
CSS_BEGIN = '/* ===== FICHIER DE TRAVAIL : couleurs de la fenêtre du nom et du toast ===== */'
CSS_END = '/* ===== FIN DES COULEURS DE LA FENÊTRE DU NOM ET DU TOAST ===== */'
HTML_BEGIN = '<!-- ===== FENÊTRE : SAUVEGARDER LE TRAVAIL — CHOISIR LE NOM DU FICHIER ===== -->'

# Les valeurs des variables des feuilles de ui_block et de messages_block dans les six outils (HQ, Briefing Generator, Datacard Generator, Route Planner, Flight Configurator, Recon Station),
# thème par thème : les mêmes dans les six (mesurées). Le build de la suite les retrouve dans le CSS de chacun.
_F_UI = "'Oswald', 'Arial Narrow', sans-serif"
_F_STENCIL = "'Stardos Stencil', 'Impact', 'Arial Narrow Bold', sans-serif"
THEME_VARS = {
    'cw-nato': {'--amber': '#c0892a', '--amber-dark': '#8a5e15', '--green-radar': '#4f6b3a', '--khaki': '#807454', '--khaki-light': '#a89a72', '--mp-warn': '#e8806a', '--mp-sig-orange': '#e07a12', '--mp-sig-orange-line': '#a95604', '--mp-sig-red': '#c0392b',
                '--olive': '#4a5230', '--olive-dark': '#2c321e', '--paper': '#d8c9a5', '--paper-light': '#e3d6b5', '--f-ui': _F_UI, '--f-stencil': _F_STENCIL},
    'cw-soviet': {'--amber': '#c0892a', '--amber-dark': '#8a5e15', '--green-radar': '#4f6b3a', '--khaki': '#3a4a2e', '--khaki-light': '#5a6a48', '--mp-warn': '#e8806a', '--mp-sig-orange': '#e07a12', '--mp-sig-orange-line': '#a95604', '--mp-sig-red': '#c0392b',
                  '--olive': '#2f3a26', '--olive-dark': '#222b1b', '--paper': '#d9cfb0', '--paper-light': '#e6ddc4', '--f-ui': _F_UI, '--f-stencil': _F_STENCIL},
    'modern-nato': {'--amber': '#c0892a', '--amber-dark': '#8a5e15', '--green-radar': '#4f6b3a', '--khaki': '#5c6b7a', '--khaki-light': '#7a8a98', '--mp-warn': '#e8806a', '--mp-sig-orange': '#e07a12', '--mp-sig-orange-line': '#a95604', '--mp-sig-red': '#c0392b',
                    '--olive': '#2a3038', '--olive-dark': '#1c2026', '--paper': '#e8e3d8', '--paper-light': '#f0ece2', '--f-ui': _F_UI, '--f-stencil': _F_STENCIL},
    'modern-east': {'--amber': '#c0892a', '--amber-dark': '#8a5e15', '--green-radar': '#4f6b3a', '--khaki': '#4a5238', '--khaki-light': '#6a7256', '--mp-warn': '#e8806a', '--mp-sig-orange': '#e07a12', '--mp-sig-orange-line': '#a95604', '--mp-sig-red': '#c0392b',
                    '--olive': '#3d3024', '--olive-dark': '#2a2018', '--paper': '#cdc6b8', '--paper-light': '#ddd6c8', '--f-ui': _F_UI, '--f-stencil': _F_STENCIL},
}
# Salle des cartes : les deux thèmes tirent leurs jetons de leurs variables --c-* (ui_block.py, cartes_tokens_css) ; la fenêtre du nom et le toast, posés dans la page du shell, portent les mêmes variables
_CARTES_VARS = {'--amber': 'var(--c-or)', '--amber-dark': 'var(--c-filet)', '--green-radar': 'var(--c-bleu)', '--khaki': 'var(--c-filet)', '--khaki-light': 'var(--c-tx2)', '--mp-warn': '#e8806a', '--mp-sig-orange': '#e07a12',
                '--mp-sig-orange-line': '#a95604', '--mp-sig-red': '#c0392b', '--olive': 'var(--c-surf2)', '--olive-dark': 'var(--c-surf)', '--paper': 'var(--c-tx)', '--paper-light': 'var(--c-tx)',
                '--f-ui': "'B612', Arial, sans-serif", '--f-stencil': "'Barlow Condensed', 'Arial Narrow', sans-serif"}
THEME_VARS['cartes-nuit'] = dict(_CARTES_VARS)
THEME_VARS['cartes-jour'] = dict(_CARTES_VARS)
# Archives : de même, leurs jetons sont tirés des variables --ar-* (ui_block.py, archives_tokens_css)
_ARCHIVES_VARS = {'--amber': 'var(--ar-encre)', '--amber-dark': 'var(--ar-encre)', '--green-radar': 'var(--ar-od)', '--khaki': 'var(--ar-regle)', '--khaki-light': 'var(--ar-encre2)', '--mp-warn': '#e8806a', '--mp-sig-orange': '#e07a12',
                  '--mp-sig-orange-line': '#a95604', '--mp-sig-red': '#c0392b', '--olive': 'var(--ar-kraft)', '--olive-dark': 'var(--ar-bond)', '--paper': 'var(--ar-encre)', '--paper-light': 'var(--ar-encre)',
                  '--f-ui': "'Barlow Condensed', 'Arial Narrow', sans-serif", '--f-stencil': "'Big Shoulders Stencil Display', 'Impact', sans-serif"}
THEME_VARS['archives-jour'] = dict(_ARCHIVES_VARS)
THEME_VARS['archives-nuit'] = dict(_ARCHIVES_VARS)

# Les types d'appareil dont les presets se gardent : ceux du Flight Configurator (PAYLOAD_TYPES de payload_block.py), lus là pour que le shell et le module n'aient qu'une liste.
_PT = re.search(r"const PAYLOAD_TYPES = (\[[^\]]*\]);", payload_block.build_block())
if not _PT:
    raise SystemExit("[ERREUR] PAYLOAD_TYPES introuvable dans payload_block.py")
PRESET_TYPES_JS = _PT.group(1)

PM_BEGIN = '/* ===== FUSION DES PRESETS D\'EMPORT ===== */'
PM_END = '/* ===== FIN DE LA FUSION DES PRESETS D\'EMPORT ===== */'
PRESETS_MERGE_JS = r"""
/* « Mes presets » d'emport : { <type>: [ { id, name, pylons, set?, props? } ] }. La règle de fusion, la même pour le shell (migration au démarrage) et le Flight Configurator (mergeMine) : les presets de src s'ajoutent à dst sans rien remplacer ;
   un nom déjà pris pour ce type est ignoré (celui de dst reste tel quel) ; un preset garde son identifiant, ou en reçoit un (newId) s'il n'en a pas ou s'il est déjà pris. dst gagne une liste (vide au besoin) par type de `types`.
   set (les textes de l'emport : fuel, flare, chaff, gun) et props (les options d'équipement de l'unité) ne sont gardés que s'ils sont des objets simples : set se réduit à ses quatre clés de valeur texte ou nombre fini, props aux clés
   de valeur booléenne, nombre fini ou texte, sans __proto__, constructor ni prototype (le shell n'a pas uiKeyOk). Un preset sans eux reste sans eux. */
function presetsMerge(dst, src, types, newId) {
  const isO = o => !!o && typeof o === 'object' && !Array.isArray(o);
  const sx = v => (typeof v === 'string' ? v : '');
  const nm = p => sx(p.displayName) || sx(p.name);
  const okV = v => typeof v === 'string' || (typeof v === 'number' && isFinite(v));
  const okK = k => k !== '__proto__' && k !== 'constructor' && k !== 'prototype';
  types.forEach(ty => {
    const list = (dst[ty] = dst[ty] || []);
    (isO(src) && Array.isArray(src[ty]) ? src[ty] : []).forEach(p => {
      if (isO(p) && isO(p.pylons) && nm(p) !== '' && !list.some(q => nm(q) === nm(p))) {
        const id = (typeof p.id === 'string' && p.id !== '' && !list.some(q => q.id === p.id)) ? p.id : newId();
        const out = { id: id, name: nm(p), pylons: p.pylons };
        if (isO(p.set)) { out.set = {}; ['fuel', 'flare', 'chaff', 'gun'].forEach(k => { if (Object.prototype.hasOwnProperty.call(p.set, k) && okV(p.set[k])) out.set[k] = p.set[k]; }); }
        if (isO(p.props)) { out.props = {}; Object.keys(p.props).forEach(k => { if (okK(k) && (typeof p.props[k] === 'boolean' || okV(p.props[k]))) out.props[k] = p.props[k]; }); }
        list.push(out);
      }
    });
  });
  types.forEach(ty => (dst[ty] || []).forEach(p => { if (typeof p.id !== 'string' || p.id === '') p.id = newId(); }));
}
"""

_JS = r"""
const SUITE_FORMAT = 'dcs-mission-plan-work-v1';
/* Les clés que le fichier de travail porte, que « Ouvrir » remplace et que « Restaurer » rend. fc_presets_v1 (« Mes presets » d'emport du Flight Configurator) n'est PAS une clé de contenu : c'est une bibliothèque personnelle (SUITE_LIBS), comme bg_templates_v1 ;
   elle part dans le fichier et s'y ajoute à la vôtre à l'ouverture, mais reste hors de GS_CONTENT_KEYS (group_store_block.py) et des groupes ci-dessous : ni Exemple, ni Tout effacer, ni Effacer n'y touchent. */
const SUITE_KEYS = ['fc_state_v1', 'flight_set_v1', 'flight_set_v1_illisible', 'route_set_v1', 'route_state_v1', 'route_layers_v1', 'datacard_state_v1', 'mp_theatre_v1', 'mp_units_v1', 'mp_nav_v1', 'briefing_state_v2', 'recon_state_v1', 'trame_mc_v1', 'trame_fl_v1', 'mp_mission_v1', 'bg_templates_v1', 'fc_presets_v1'];
/* Les réglages (unités, cap) : un fichier qui les porte les écrit ; un fichier qui ne les porte pas les laisse tels qu'ils sont au stockage (ils ne sont ni retirés, ni photographiés pour « Restaurer »). */
const SUITE_SETTINGS = ['mp_units_v1', 'mp_nav_v1'];
/* Les bibliothèques personnelles qui voyagent dans le fichier et ne sont jamais retirées : une clé que le fichier ne porte pas reste telle quelle ; celle qu'il porte est fusionnée à la vôtre (SUITE_LIB_MERGE). Aucun groupe de l'exemple ne les porte, GS_CONTENT_KEYS non plus. */
const SUITE_LIBS = ['bg_templates_v1', 'fc_presets_v1'];
/* L'ancien nom de la clé du briefing : il ne sert qu'à deux reprises, le démarrage du shell (suiteMigrateBriefing) et la lecture d'un fichier de travail d'avant (suiteFileKeys). Rien ne l'écrit plus. */
const SUITE_PRESET_TYPES = @@PRESET_TYPES@@;       /* les types du Flight Configurator (PAYLOAD_TYPES) */
/* « Le contenu » : SUITE_KEYS sans les bibliothèques, ni les réglages, ni le théâtre, ni le rattachement : ce que « Tout effacer » retire (avec le rattachement), et ce qui fait qu'il y a un travail à perdre */
const SUITE_MISSION_KEY = 'mp_mission_v1';
const SUITE_CONTENT_KEYS = SUITE_KEYS.filter(k => SUITE_LIBS.indexOf(k) < 0 && SUITE_SETTINGS.indexOf(k) < 0 && k !== 'mp_theatre_v1' && k !== SUITE_MISSION_KEY);
/* Les noms des théâtres de la suite (la table de charts_pick_block.py, prise au build) */
const SUITE_TH_NAMES = @@TH_NAMES@@;
const SUITE_OLD_BRIEFING_KEY = 'khr26_briefing_state_v2', SUITE_BRIEFING_KEY = 'briefing_state_v2';
/* Qui montre une clé illisible, pour le toast d'ouverture : l'outil, ou 'settings' pour les réglages communs (unités, cap) ; le théâtre commun est dit au Route Planner ; l'ordre des outils est celui de l'accueil.
   flight_set_v1_illisible n'y est pas : c'est, par construction, la copie d'une fiche qui ne se lit pas. */
const SUITE_KEY_TOOL = { fc_state_v1: 'fc', flight_set_v1: 'fc', route_set_v1: 'rp', route_state_v1: 'rp', route_layers_v1: 'rp', datacard_state_v1: 'dg', mp_theatre_v1: 'rp', mp_units_v1: 'settings', mp_nav_v1: 'settings', briefing_state_v2: 'bg', recon_state_v1: 'rs', bg_templates_v1: 'bg', fc_presets_v1: 'fc' };
const SUITE_TOOL_ORDER = ['rs', 'bg', 'fc', 'rp', 'dg'];
const SUITE_TOOL_NAME = { bg: 'Briefing Generator', rs: 'Recon Station', rp: 'Route Planner', dg: 'Datacard Generator', fc: 'Flight Configurator' };
/* Les deux groupes de l'exemple : leurs outils et leurs clés. mp_units_v1 et mp_nav_v1 (des réglages) ne sont d'aucun groupe : un exemple ne les écrit ni ne les retire ; les clés de SUITE_LIBS non plus. Le build vérifie que les deux listes de clés sont disjointes et que leur union avec SUITE_SETTINGS et SUITE_LIBS est SUITE_KEYS, sans recouvrement. */
const SUITE_GROUPS = {
  mc: { tools: ['bg', 'rs'], keys: ['briefing_state_v2', 'recon_state_v1', 'trame_mc_v1'] },
  fl: { tools: ['rp', 'dg', 'fc'], keys: ['fc_state_v1', 'flight_set_v1', 'flight_set_v1_illisible', 'route_set_v1', 'route_state_v1', 'route_layers_v1', 'datacard_state_v1', 'mp_theatre_v1', 'trame_fl_v1'] }
};
/* Les outils dont l'iframe est retirée quand le travail est remplacé (ils lisent les clés ci-dessus) ; HQ et le Field Manual n'en lisent aucune : ils restent (le .miz d'HQ reste chargé) */
const SUITE_DROP = ['bg', 'dg', 'rp', 'fc', 'rs'];
/* Le calme du stockage, mesuré comme gsSettled (group_store_block.py) : aucune écriture des clés pendant SUITE_CALM_MS, constaté à deux relectures de suite (toutes les SUITE_CALM_STEP_MS), au plus SUITE_CALM_MAX_MS */
const SUITE_CALM_MS = 400, SUITE_CALM_MAX_MS = 3000, SUITE_CALM_STEP_MS = 50;
const SUITE = { restore: null, toastN: 0, name: '', at: 0, from: null, busy: false, give: {}, kbClean: null, rr: false, rrReady: Promise.resolve(), shareTok: 0, shareOcc: [], shareSel: -1, me: 0, evUrl: null, ev: new Map(), evq: null };

function suiteGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
/* Au démarrage du shell, avant qu'un outil s'ouvre : le briefing vit sous son nom neutre. Il se DÉPLACE, sans copie (un briefing lourd ne tient pas deux fois au stockage) : la valeur est lue, l'ancienne clé retirée, la neuve écrite et relue ;
   si cette écriture est refusée (ou ne se relit pas à l'identique), l'ancienne clé est réécrite avec la valeur (la place vient d'être libérée) et l'essai est repris au démarrage suivant. Si les deux clés existent, la neuve gagne et l'ancienne est retirée. */
function suiteMigrateBriefing() {
  let v = null;
  try { v = localStorage.getItem(SUITE_OLD_BRIEFING_KEY); } catch (e) { return; }
  if (v === null) return;
  try {
    if (localStorage.getItem(SUITE_BRIEFING_KEY) !== null) { localStorage.removeItem(SUITE_OLD_BRIEFING_KEY); return; }
    localStorage.removeItem(SUITE_OLD_BRIEFING_KEY);
    try { localStorage.setItem(SUITE_BRIEFING_KEY, v); if (localStorage.getItem(SUITE_BRIEFING_KEY) === v) return; } catch (e) { /* refusée : l'ancienne revient */ }
    try { localStorage.removeItem(SUITE_BRIEFING_KEY); } catch (e) { /* rien à défaire */ }
    localStorage.setItem(SUITE_OLD_BRIEFING_KEY, v);
  } catch (e) { console.error('[M·P] migration du briefing : l\'ancienne clé n\'a pas pu être remise : ' + e); }
}
/* Les presets d'emport vivent dans fc_presets_v1 (une bibliothèque personnelle). Au démarrage du shell, avant qu'un outil s'ouvre : les presets qu'un état d'avant porte encore (fc_state_v1.mine) s'ajoutent à fc_presets_v1 par presetsMerge ;
   la clé est écrite puis relue ; seulement si la relecture est juste, fc_state_v1 est réécrite sans mine. Une écriture refusée ne change rien (retenté au démarrage suivant). Une fc_presets_v1 illisible n'est pas touchée.
   Un emport d'avant les identifiants (clé « m:<rang> ») se retrouve par le rang dans mine, que le Flight Configurator seul sait lire : tant qu'il y en a un, mine reste dans fc_state_v1 (la migration n'écrit que la bibliothèque). */
/* Un identifiant de preset (préfixe p) */
function suitePresetId() {
  return 'p' + (function () { try { const a = new Uint32Array(3); crypto.getRandomValues(a); return Array.prototype.map.call(a, x => x.toString(36)).join(''); } catch (e) { return Date.now().toString(36) + Math.random().toString(36).slice(2); } })();
}
function suiteMigratePresets() {
  try {
    const raw = localStorage.getItem('fc_state_v1');
    if (raw === null) return;
    let st = null;
    try { st = JSON.parse(raw); } catch (e) { return; }
    if (!st || typeof st !== 'object' || Array.isArray(st) || !('mine' in st)) return;
    const rawP = localStorage.getItem('fc_presets_v1');
    let lib = null;
    if (rawP !== null) { try { lib = JSON.parse(rawP); } catch (e) { return; } if (!lib || typeof lib !== 'object' || Array.isArray(lib)) return; }
    const id = suitePresetId;
    const dst = {};
    presetsMerge(dst, lib ? lib.mine : null, SUITE_PRESET_TYPES, id);
    const base = JSON.stringify({ v: 1, mine: dst });
    presetsMerge(dst, st.mine, SUITE_PRESET_TYPES, id);
    const text = JSON.stringify({ v: 1, mine: dst });
    if (text !== base) {
      localStorage.setItem('fc_presets_v1', text);
      if (localStorage.getItem('fc_presets_v1') !== text) return;
    }
    if (/"m:\d+"/.test(raw) || /"m:\d+"/.test(localStorage.getItem('flight_set_v1') || '')) return;
    delete st.mine;
    localStorage.setItem('fc_state_v1', JSON.stringify(st));
  } catch (e) { console.warn('[M·P] migration des presets : ' + e); }
}
/* Tant que fc_state_v1 porte encore mine (la migration ci-dessus n'a pas pu se faire), ce que « Ouvrir » ou l'exemple écrivent dans fc_state_v1 le reporte : les presets ne se perdent pas avec la clé remplacée.
   `val` est la valeur que le geste écrit (texte, ou null si elle manque) ; rend le texte à écrire. */
function suiteCarryMine(val) {
  try {
    const cur = JSON.parse(localStorage.getItem('fc_state_v1') || 'null');
    if (!cur || typeof cur !== 'object' || Array.isArray(cur) || !cur.mine || typeof cur.mine !== 'object') return val;
    let o = null;
    if (typeof val === 'string') { try { o = JSON.parse(val); } catch (e) { return val; } if (!o || typeof o !== 'object' || Array.isArray(o)) return val; }
    else o = { v: 2 };
    const id = () => 'p' + Date.now().toString(36) + Math.random().toString(36).slice(2);
    const dst = {};
    presetsMerge(dst, cur.mine, SUITE_PRESET_TYPES, id);
    presetsMerge(dst, o.mine, SUITE_PRESET_TYPES, id);
    if (!SUITE_PRESET_TYPES.some(ty => dst[ty].length > 0)) return val;       /* aucun preset à reporter : la valeur reste celle du geste */
    o.mine = dst;
    return JSON.stringify(o);
  } catch (e) { return val; }
}
/* Le kneeboard du Flight Configurator (lot mp-kneeboard) : les images gardées (pages de Charts et de fichiers) vivent dans l'IndexedDB mp_kneeboard_v1, magasin pages, une entrée { id, jpeg, title } par ligne ;
   les lignes (le champ kneeboard de chaque groupe de flight_set_v1) sont dans le fichier de travail, les images n'y sont pas. Aucun geste n'efface une image (✕, retrait d'un groupe, Tout effacer, Exemple, Ouvrir) :
   « Restaurer » retrouve donc toujours ses pages. Au démarrage du shell, avant qu'un outil s'ouvre, toute image qu'aucune ligne ne cite est effacée : les lignes de flight_set_v1 et celles d'un fc_state_v1 d'avant (v1, state.flights).
   Rien n'est effacé si flight_set_v1 est absente mais flight_set_v1_illisible présente, ou si flight_set_v1 ne se lit pas. La base n'est jamais créée ici (une base absente n'a rien à effacer). SUITE.kbClean : la promesse du ménage (le nombre d'images effacées). */
const SUITE_KB_DB = 'mp_kneeboard_v1', SUITE_KB_STORE = 'pages';
function suiteKbCited() {
  const ids = new Set(), raw = suiteGet('flight_set_v1');
  const take = flights => { if (Array.isArray(flights)) flights.forEach(f => { if (f && typeof f === 'object' && Array.isArray(f.kneeboard)) f.kneeboard.forEach(l => { if (l && typeof l === 'object' && typeof l.id === 'string') ids.add(l.id); }); }); };
  if (raw === null && suiteGet('flight_set_v1_illisible') !== null) return null;
  if (raw !== null) {
    let o = null;
    try { o = JSON.parse(raw); } catch (e) { return null; }
    if (!o || typeof o !== 'object' || Array.isArray(o) || o.format !== 'dcs-flight-set-v1' || !Array.isArray(o.flights)) return null;
    take(o.flights);
  }
  try { const st = JSON.parse(suiteGet('fc_state_v1') || 'null'); if (st && typeof st === 'object' && st.v === 1 && st.state && typeof st.state === 'object') take(st.state.flights); } catch (e) { /* un état illisible ne cite rien */ }
  const prev = suitePrevInfo();       /* les images que cite le travail d'avant sont gardées aussi : « Revenir » les retrouve */
  if (prev && Array.isArray(prev.kb)) prev.kb.forEach(id => { if (typeof id === 'string') ids.add(id); });
  return ids;
}
/* Les images que le fichier de travail emporte : les id des lignes de flight_set_v1 (texte donné) dont la src est une image gardée (KB_KEPT du Flight Configurator), dans l'ordre des groupes puis des lignes, sans doublon ;
   [] si le texte manque ou ne se lit pas (même lecture que suiteKbCited). */
const SUITE_KB_KEPT = ['ac', 'pdf', 'img'];
function suiteKbFileIds(flightSetText) {
  const out = [], seen = new Set();
  if (typeof flightSetText !== 'string') return out;
  let o = null;
  try { o = JSON.parse(flightSetText); } catch (e) { return out; }
  if (!o || typeof o !== 'object' || Array.isArray(o) || o.format !== 'dcs-flight-set-v1' || !Array.isArray(o.flights)) return out;
  o.flights.forEach(f => {
    if (f && typeof f === 'object' && Array.isArray(f.kneeboard)) f.kneeboard.forEach(l => {
      if (l && typeof l === 'object' && typeof l.id === 'string' && l.id !== '' && SUITE_KB_KEPT.indexOf(l.src) >= 0 && !seen.has(l.id)) { seen.add(l.id); out.push(l.id); }
    });
  });
  return out;
}
/* Sauvegarder : lit au magasin les images de `ids` (celles dont jpeg est un Blob de taille non nulle) ; { id: { title, blob } }. La base n'est jamais créée en lisant ; une erreur ou une base absente donnent une table vide, sans message. */
function suiteKbRead(ids) {
  return new Promise(res => {
    if (!ids.length || typeof indexedDB === 'undefined') { res({}); return; }
    let rq;
    try { rq = indexedDB.open(SUITE_KB_DB, 1); } catch (e) { res({}); return; }
    rq.onupgradeneeded = e => { if (e.oldVersion === 0) { try { rq.transaction.abort(); } catch (err) { /* déjà close */ } } };
    rq.onerror = e => { if (e && e.preventDefault) e.preventDefault(); res({}); };
    rq.onblocked = () => res({});
    rq.onsuccess = () => {
      const db = rq.result, got = {};
      try {
        if (!db.objectStoreNames.contains(SUITE_KB_STORE)) { db.close(); res({}); return; }
        const tx = db.transaction(SUITE_KB_STORE, 'readonly'), st = tx.objectStore(SUITE_KB_STORE);
        ids.forEach(id => {
          const g = st.get(id);
          g.onsuccess = () => { const v = g.result; if (v && typeof v === 'object' && v.jpeg instanceof Blob && v.jpeg.size > 0) got[id] = { title: typeof v.title === 'string' ? v.title : '', blob: v.jpeg }; };
        });
        tx.oncomplete = () => { db.close(); res(got); };
        tx.onerror = tx.onabort = () => { db.close(); res({}); };
      } catch (e) { try { db.close(); } catch (err) { /* déjà close */ } res({}); }
    };
  });
}
/* Le base64 standard (avec remplissage, sans retour à la ligne) des octets exacts d'un Blob */
async function suiteBlobB64(blob) {
  const buf = new Uint8Array(await blob.arrayBuffer());
  let s = '';
  for (let i = 0; i < buf.length; i += 0x8000) s += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
  return btoa(s);
}
/* La table du champ « kneeboard » du fichier, dans l'ordre de `ids` : { id: { title, jpeg } } ; vide s'il n'y a rien à écrire */
async function suiteKbTable(ids) {
  const got = await suiteKbRead(ids), out = {};
  for (let i = 0; i < ids.length; i++) {
    const g = got[ids[i]];
    if (!g) continue;
    try { out[ids[i]] = { title: g.title, jpeg: await suiteBlobB64(g.blob) }; } catch (e) { /* une image illisible n'est pas écrite */ }
  }
  return out;
}
/* Ouvrir : les images que le champ « kneeboard » d'un fichier porte sous une forme valide (objet ; jpeg une chaîne base64 non vide qui se décode ; title une chaîne, sinon '') pour les id que cite le flight_set_v1 du fichier (suiteKbFileIds) ;
   les autres entrées sont laissées. Rend [ { id, bytes, title } ] dans l'ordre des lignes. */
function suiteKbIncoming(kb, flightSetText) {
  const out = [];
  if (!kb || typeof kb !== 'object' || Array.isArray(kb)) return out;
  suiteKbFileIds(flightSetText).forEach(id => {
    if (!Object.prototype.hasOwnProperty.call(kb, id)) return;
    const e = kb[id];
    if (!e || typeof e !== 'object' || Array.isArray(e) || typeof e.jpeg !== 'string' || e.jpeg === '') return;
    let bin = '';
    try { bin = atob(e.jpeg); } catch (err) { return; }
    if (bin.length === 0) return;
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    out.push({ id: id, bytes: bytes, title: typeof e.title === 'string' ? e.title : '' });
  });
  return out;
}
/* Ouvrir : écrit ces images au magasin, dans une seule transaction (base et magasin créés s'ils manquent, comme kbDb du Flight Configurator) ; un id déjà au magasin garde l'image qui y est.
   Rend le nombre d'images qui n'ont pas été écrites (0 si tout est écrit ou déjà là) : une base refusée, une transaction en erreur ou abandonnée, un stockage plein n'en écrivent aucune. */
function suiteKbWrite(items) {
  return new Promise(res => {
    const all = items.length;
    let done = false, todo = all;
    const fin = n => { if (!done) { done = true; res(n); } };
    if (typeof indexedDB === 'undefined') { fin(all); return; }
    let rq;
    try { rq = indexedDB.open(SUITE_KB_DB, 1); } catch (e) { fin(all); return; }
    rq.onupgradeneeded = () => {
      try { const db = rq.result; if (!db.objectStoreNames.contains(SUITE_KB_STORE)) db.createObjectStore(SUITE_KB_STORE, { keyPath: 'id' }); }
      catch (e) { try { rq.transaction.abort(); } catch (err) { /* déjà close */ } }
    };
    rq.onerror = e => { if (e && e.preventDefault) e.preventDefault(); fin(all); };
    rq.onblocked = () => fin(all);
    rq.onsuccess = () => {
      const db = rq.result;
      db.onversionchange = () => { try { db.close(); } catch (e) { /* déjà close */ } };
      if (done) { db.close(); return; }
      try {
        if (!db.objectStoreNames.contains(SUITE_KB_STORE)) { db.close(); fin(all); return; }
        const tx = db.transaction(SUITE_KB_STORE, 'readwrite'), st = tx.objectStore(SUITE_KB_STORE), keys = st.getAllKeys();
        keys.onsuccess = () => {
          try {
            const have = new Set(keys.result || []), fresh = items.filter(x => !have.has(x.id));
            todo = fresh.length;
            fresh.forEach(x => { st.put({ id: x.id, jpeg: new Blob([x.bytes], { type: 'image/jpeg' }), title: x.title }); });
          } catch (e) { try { tx.abort(); } catch (err) { /* déjà close */ } }
        };
        tx.oncomplete = () => { db.close(); fin(0); };
        tx.onerror = tx.onabort = () => { try { db.close(); } catch (e) { /* déjà close */ } fin(todo); };
      } catch (e) { try { db.close(); } catch (err) { /* déjà close */ } fin(all); }
    };
  });
}
function suiteKbClean() {
  const ids = suiteKbCited();
  if (!ids || typeof indexedDB === 'undefined') return Promise.resolve(0);
  return new Promise(res => {
    let rq;
    try { rq = indexedDB.open(SUITE_KB_DB, 1); } catch (e) { res(0); return; }
    rq.onupgradeneeded = e => { if (e.oldVersion === 0) { try { rq.transaction.abort(); } catch (err) { /* déjà close */ } } };       /* pas de base : rien à effacer, et le shell ne la crée pas */
    rq.onerror = e => { if (e && e.preventDefault) e.preventDefault(); res(0); };
    rq.onblocked = () => res(0);
    rq.onsuccess = () => {
      const db = rq.result;
      let n = 0;
      try {
        if (!db.objectStoreNames.contains(SUITE_KB_STORE)) { db.close(); res(0); return; }
        const tx = db.transaction(SUITE_KB_STORE, 'readwrite'), st = tx.objectStore(SUITE_KB_STORE), keys = st.getAllKeys();
        keys.onsuccess = () => { (keys.result || []).forEach(k => { if (!ids.has(k)) { st.delete(k); n++; } }); };
        tx.oncomplete = () => { db.close(); res(n); };
        tx.onerror = tx.onabort = () => { db.close(); res(0); };
      } catch (e) { db.close(); res(0); }
    };
  });
}
/* Les clés d'un fichier de travail, sous les noms d'aujourd'hui : le briefing d'un fichier d'avant (ancien nom) est lu comme la clé neuve ; si le fichier porte les deux, la neuve gagne. */
function suiteFileKeys(keys) {
  const k = Object.assign({}, keys);
  if (typeof k[SUITE_BRIEFING_KEY] !== 'string' && typeof k[SUITE_OLD_BRIEFING_KEY] === 'string') k[SUITE_BRIEFING_KEY] = k[SUITE_OLD_BRIEFING_KEY];
  delete k[SUITE_OLD_BRIEFING_KEY];
  return k;
}
/* Ce que le toast d'ouverture dit d'un fichier : les clés dont la valeur n'est pas un JSON lisible (elles sont écrites telles quelles, l'outil repart à vide) — les noms des outils sans doublon, dans l'ordre de l'accueil,
   puis « réglages » pour une clé de réglage commune ; '' si tout se lit. Les bibliothèques (SUITE_LIBS) n'y sont pas : leur fusion les ignore, suiteBadLibs le dit. */
function suiteBadNames(keys) {
  const who = {};
  SUITE_KEYS.forEach(k => {
    if (typeof keys[k] !== 'string' || !SUITE_KEY_TOOL[k] || SUITE_LIBS.indexOf(k) >= 0) return;
    try { JSON.parse(keys[k]); } catch (e) { who[SUITE_KEY_TOOL[k]] = true; }
  });
  const names = SUITE_TOOL_ORDER.filter(id => who[id]).map(id => SUITE_TOOL_NAME[id]);
  if (who.settings) names.push(t('work.bad.settings'));
  return names.join(' · ');
}
/* Ce que le toast d'ouverture dit des bibliothèques DU FICHIER que leur fusion ignore parce qu'elles ne se lisent pas : gabarits (suiteLibList === null) puis presets (suitePresetsRead === null), joints par « · » ;
   '' si tout se lit ou si le fichier n'en porte pas. La vôtre illisible n'y est pas. */
function suiteBadLibs(keys) {
  const names = [];
  if (typeof keys.bg_templates_v1 === 'string' && suiteLibList(keys.bg_templates_v1) === null) names.push(t('work.bad.tpl'));
  if (typeof keys.fc_presets_v1 === 'string' && suitePresetsRead(keys.fc_presets_v1) === null) names.push(t('work.bad.presets'));
  return names.join(' · ');
}
/* Le texte du toast : le message, puis les clauses « illisible, repris à vide » (bad) et « illisible, ignoré » (libs) quand elles existent */
function suiteOpenMsg(msg, bad, libs) {
  return msg + (bad ? ' — ' + t('work.bad').replace('{0}', bad) : '') + (libs ? ' — ' + t('work.bad.lib').replace('{0}', libs) : '');
}
/* Les gabarits du Briefing Generator : la clé bg_templates_v1 est { v: 1, items: [ { id, name, at, data } ] }, le plus récent (at) d'abord ; sans gabarit, la clé n'existe pas.
   suiteLibMerge(mine, theirs) : la fusion de la vôtre et de celle d'un fichier, UNE seule fonction ; rend la chaîne à écrire, ou null (aucun gabarit : la clé est retirée).
   Vide ou illisible (JSON, ou forme ci-dessus) : la vôtre est une liste vide ; celle du fichier illisible : la vôtre est rendue telle quelle. Pour chaque gabarit du fichier, dans son ordre : même id qu'un des vôtres,
   le plus récent prend sa place (à égalité, le vôtre) ; sinon il s'ajoute après les vôtres. Son nom est d'abord nettoyé (espaces de bord retirés, vide : « Gabarit »), puis, s'il est déjà pris par un AUTRE gabarit (sans casse), prend « (2) », « (3) »… le premier libre : aucun nom deux fois. Tri par at décroissant, à égalité l'ordre d'arrivée. */
function suiteLibList(raw) {
  if (typeof raw !== 'string') return null;
  let o = null;
  try { o = JSON.parse(raw); } catch (e) { return null; }
  if (!o || typeof o !== 'object' || Array.isArray(o) || o.v !== 1 || !Array.isArray(o.items)) return null;
  const out = [];
  o.items.forEach(g => {
    if (g && typeof g === 'object' && !Array.isArray(g) && typeof g.id === 'string' && g.id !== '' && typeof g.name === 'string' && typeof g.at === 'number' && isFinite(g.at) && g.data && typeof g.data === 'object' && !Array.isArray(g.data)) {
      out.push({ id: g.id, name: g.name, at: g.at, data: g.data });
    }
  });
  return out;
}
function suiteLibMerge(mine, theirs) {
  const list = suiteLibList(mine) || [], add = suiteLibList(theirs);
  if (add === null) return typeof mine === 'string' ? mine : null;
  const nm = n => String(n).trim().toLowerCase();
  /* le nom d'un gabarit du fichier : nettoyé comme au BG (espaces de bord retirés, vide → Gabarit), puis libre : le premier « (2) », « (3) »… parmi les noms des AUTRES gabarits ; après la fusion, aucun nom n'apparaît deux fois */
  const free = (raw, id) => {
    const base = String(raw).trim() === '' ? 'Gabarit' : String(raw).trim();
    const taken = s => list.some(x => x.id !== id && nm(x.name) === nm(s));
    if (!taken(base)) return base;
    let n = 2;
    while (taken(base + ' (' + n + ')')) n++;
    return base + ' (' + n + ')';
  };
  add.forEach(g => {
    const i = list.findIndex(x => x.id === g.id);
    if (i >= 0) { if (g.at > list[i].at) list[i] = { id: g.id, name: free(g.name, g.id), at: g.at, data: g.data }; return; }
    list.push({ id: g.id, name: free(g.name, g.id), at: g.at, data: g.data });
  });
  if (!list.length) return null;
  const order = list.map((g, i) => [g, i]).sort((a, b) => (b[0].at - a[0].at) || (a[1] - b[1])).map(x => x[0]);
  return JSON.stringify({ v: 1, items: order });
}
/* Les presets d'emport : la clé fc_presets_v1 est { v: 1, mine: { <type>: [ { id, name, pylons, set?, props? } ] } }. suitePresetsMerge(mine, theirs) : la fusion de la vôtre et de celle d'un fichier (presetsMerge, la seule règle : un nom déjà pris pour le même type garde le vôtre) ;
   rend la chaîne à écrire, ou null (aucune des deux clés : rien à écrire). Celle du fichier illisible (JSON, ou pas un objet) ou la vôtre illisible : la vôtre est rendue telle quelle (une bibliothèque illisible n'est jamais écrasée) ;
   si rien ne s'ajoute, la vôtre est rendue telle quelle aussi (chaîne d'origine ou null : rien ne bouge). */
function suitePresetsRead(s) { try { const o = JSON.parse(s); return !!o && typeof o === 'object' && !Array.isArray(o) ? o : null; } catch (e) { return null; } }
function suitePresetsMerge(mine, theirs) {
  const read = suitePresetsRead;
  const keep = typeof mine === 'string' ? mine : null;
  const add = typeof theirs === 'string' ? read(theirs) : null;
  if (add === null) return keep;
  let mineLib = null;
  if (keep !== null) { mineLib = read(keep); if (mineLib === null) return keep; }
  const dst = {};
  presetsMerge(dst, mineLib ? mineLib.mine : null, SUITE_PRESET_TYPES, suitePresetId);
  const base = JSON.stringify({ v: 1, mine: dst });
  presetsMerge(dst, add.mine, SUITE_PRESET_TYPES, suitePresetId);
  const text = JSON.stringify({ v: 1, mine: dst });
  return text === base ? keep : text;
}
/* Une fusion par bibliothèque de SUITE_LIBS (le build compare cette table à SUITE_LIBS) */
const SUITE_LIB_MERGE = { bg_templates_v1: suiteLibMerge, fc_presets_v1: suitePresetsMerge };
function suiteRead(keys) { const o = {}; (keys || SUITE_KEYS).forEach(k => { o[k] = suiteGet(k); }); return o; }
/* Écrit la table clé → texte ou null, pour les clés de la portée (toutes les clés par défaut) : les clés absentes sont retirées d'abord (de la place se libère), puis les autres sont écrites.
   Une clé hors de la portée n'est ni écrite ni retirée. Faux si une écriture a échoué (stockage plein). */
function suiteWriteAll(map, keys) {
  const ks = keys || SUITE_KEYS;
  let ok = true;
  ks.forEach(k => { if (typeof map[k] !== 'string') { try { localStorage.removeItem(k); } catch (e) { ok = false; } } });
  ks.forEach(k => { if (typeof map[k] === 'string') { try { localStorage.setItem(k, map[k]); } catch (e) { ok = false; } } });
  return ok;
}
/* Chaque outil vivant écrit d'abord sa saisie en attente (MP_FLUSH), puis le stockage est lu */
function suiteFlush(id) {
  const ids = id ? [id] : Object.keys(iframes);
  ids.forEach(i => {
    try { const w = iframes[i] && iframes[i].contentWindow; if (w && typeof w.MP_FLUSH === 'function') w.MP_FLUSH(); }
    catch (e) { console.warn('[M·P] écriture en attente de ' + i + ' : ' + e); }
  });
}
/* Le nom d'un fichier choisi : la règle des noms de fichier des outils (cleanFname) — sans « .json », accents ôtés, tout ce qui n'est pas lettre, chiffre, _ + - devient « _ » ; vide si rien ne reste */
function suiteCleanName(v) {
  return String(v === undefined || v === null ? '' : v).trim().replace(/\.json$/i, '').normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^A-Za-z0-9_+-]+/g, '_').replace(/_{2,}/g, '_').replace(/^_+|_+$/g, '').slice(0, 100);
}
function suiteDefaultName() {
  const d = new Date(), p = n => String(n).padStart(2, '0');
  return 'mission_plan_' + d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate());
}
/* Les clés du fichier, d'une table clé → texte ou null (suiteRead) : les clés non nulles de SUITE_KEYS ; fc_state_v1 part sans mine (les presets partent dans fc_presets_v1 ; c'est le seul texte qui ne part pas à l'octet). Le texte du fichier et la signature de l'indicateur de sauvegarde la prennent. */
function suiteKeysOf(now) {
  const keys = {};
  SUITE_KEYS.forEach(k => { if (now[k] !== null && now[k] !== undefined) keys[k] = now[k]; });
  if (keys[SUITE_MISSION_KEY] !== undefined && !suiteMissionRead(keys[SUITE_MISSION_KEY])) delete keys[SUITE_MISSION_KEY];       /* invalide : absent */
  if (typeof keys.fc_state_v1 === 'string') {
    try { const o = JSON.parse(keys.fc_state_v1); if (o && typeof o === 'object' && !Array.isArray(o) && 'mine' in o) { delete o.mine; keys.fc_state_v1 = JSON.stringify(o); } } catch (e) { /* illisible : tel quel */ }
  }
  return keys;
}
function suiteWorkKeys() { return suiteKeysOf(suiteRead()); }
/* Le texte du fichier : les clés sont lues à ce moment (ou données par l'appelant, qui en tient la signature), chaînes du stockage à l'octet ; kb, facultatif, la table { id: { title, jpeg } } des images (suiteKbTable) :
   le champ « kneeboard » vient après « keys », et n'existe pas sans image. */
function suiteWorkText(keys, kb) {
  keys = keys || suiteWorkKeys();
  let th = null;
  try { const o = JSON.parse(keys.mp_theatre_v1); if (o && typeof o.theatre === 'string' && o.theatre !== '') th = o.theatre; } catch (e) { th = null; }
  const doc = { format: SUITE_FORMAT, createdAt: new Date().toISOString(), version: APP_VERSION, theatre: th, keys: keys };
  if (kb && typeof kb === 'object' && Object.keys(kb).length > 0) doc.kneeboard = kb;
  return JSON.stringify(doc, null, 2);
}

/* ---- la fenêtre du nom (une .ui-modal) ---- */
function suiteModal() { return document.getElementById('mp-work-modal'); }
function suiteFrom() {
  if (activeModule && iframes[activeModule]) {
    try { return { win: iframes[activeModule].contentWindow, el: iframes[activeModule].contentDocument.activeElement }; } catch (e) { /* le module garde le clavier */ }
  }
  return { win: null, el: document.activeElement };
}
function suiteSaveSync() { document.getElementById('mp-work-go').disabled = SUITE.busy || suiteCleanName(SUITE.name) === ''; suiteShareSync(); }
function suiteModalClose() {
  const m = suiteModal();
  if (!m || m.hidden) return;
  m.hidden = true;
  SUITE.shareTok++;       /* un chargement ou un partage en cours de cette fenêtre n'a plus rien à y montrer ni à y fermer */
  const f = SUITE.from;
  SUITE.from = null;
  try {
    if (f && f.win) { f.win.focus(); if (f.el && f.el.isConnected && f.el.focus) f.el.focus({ preventScroll: true }); }
    else if (f && f.el && f.el.isConnected && f.el.focus && f.el !== document.body && !f.el.disabled) f.el.focus({ preventScroll: true });
    else { const l = document.getElementById('landing'); if (l && activeModule === null) l.focus({ preventScroll: true }); }
  } catch (e) { /* le focus est facultatif */ }
}
/* Le rassemblement commun à « Sauvegarder » et à « Partager avec la mission » : le fichier est lu après le calme : chaque outil vivant écrit sa saisie en attente (MP_FLUSH), le shell attend que les clés ne bougent plus (suiteSettled, 3 s au plus),
   puis lit les clés et, sous le même SUITE.busy, les images du kneeboard que cite flight_set_v1 (suiteKbTable). Le bouton reste désactivé pendant l'attente ; fermer la fenêtre l'annule (pendant le calme ou pendant la lecture des images : rien n'est écrit).
   Rend { keys, kb }, ou null si la fenêtre s'est fermée. */
async function suiteGather() {
  SUITE.busy = true;
  suiteSaveSync();
  suiteFlush();
  let keys = null, kb = {};
  try {
    await suiteSettled();
    const m0 = suiteModal();
    if (m0 && !m0.hidden) {
      keys = suiteWorkKeys();
      try { kb = await suiteKbTable(suiteKbFileIds(keys.flight_set_v1)); } catch (e) { kb = {}; }
    }
  } finally { SUITE.busy = false; }
  const m = suiteModal();
  if (!keys || !m || m.hidden) return null;
  suiteSaveSync();
  return { keys: keys, kb: kb };
}
async function suiteSaveGo() {
  const name = suiteCleanName(SUITE.name);
  if (name === '' || SUITE.busy) return;
  const g = await suiteGather();
  if (!g) return;
  const keys = g.keys, text = suiteWorkText(keys, g.kb);
  suiteRefTake(keys, Date.now());       /* la référence de l'indicateur de sauvegarde : le travail que ce fichier porte */
  suiteModalClose();
  const url = URL.createObjectURL(new Blob([text], { type: 'application/json' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = name + '.json';
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
/* « Sauvegarder » (le bouton de l'accueil, celui de chaque outil, Ctrl+S) : chaque outil vivant écrit sa saisie en attente, puis la fenêtre du nom s'ouvre */
window.MP_WORK_SAVE = function () {
  const m = suiteModal();
  if (!m || !m.hidden) return;
  suiteFlush();
  SUITE.from = suiteFrom();
  const em = SUITE.rr ? suiteMission() : null;
  SUITE.name = (em && suiteCleanName(em.titre)) || suiteCleanName(suiteDefaultName());
  SUITE.at = performance.now();
  const f = document.getElementById('mp-work-name');
  f.value = SUITE.name;
  suiteSaveSync();
  m.hidden = false;
  f.focus({ preventScroll: true });
  f.select();
  suiteShareOpen();
};
function suiteBind() {
  ['mp-work-close', 'mp-work-cancel'].forEach(id => document.getElementById(id).addEventListener('click', suiteModalClose));
  /* le fond ignore les clics des 400 ms qui suivent l'ouverture : le 2e clic d'un double-clic sur « Sauvegarder » ne ferme pas la fenêtre */
  document.getElementById('mp-work-backdrop').addEventListener('click', () => { if (performance.now() - SUITE.at > 400) suiteModalClose(); });
  document.getElementById('mp-work-go').addEventListener('click', suiteSaveGo);
  suiteClearBind();
  suiteWinBind();
  document.getElementById('btn-work-clear').addEventListener('click', suiteClearGo);
  document.getElementById('mp-share-go').addEventListener('click', suiteShareGo);
  const f = document.getElementById('mp-work-name');
  f.addEventListener('input', e => { SUITE.name = e.target.value; suiteSaveSync(); });
  f.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); if (!e.repeat) suiteSaveGo(); } });
  /* Échap (= la croix) et le piège du focus de la fenêtre */
  window.addEventListener('keydown', e => {
    const m = suiteModal();
    if (!m || m.hidden || e.defaultPrevented) return;
    if (e.key === 'Escape') { e.preventDefault(); suiteModalClose(); }
    else if (e.key === 'Tab') {
      const els = Array.prototype.filter.call(m.querySelectorAll('button, input'), x => !x.disabled && x.getClientRects().length > 0);
      if (!els.length) return;
      const first = els[0], last = els[els.length - 1], a = document.activeElement;
      if (e.shiftKey && (a === first || !m.contains(a))) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && (a === last || !m.contains(a))) { e.preventDefault(); first.focus(); }
    }
  }, true);
}

/* ---- la Ready Room : partager le travail avec une mission, ouvrir un partage par son lien ----
   Le mode Ready Room (SUITE.rr) : Mission Plan servi sous /outils/mission-plan d'une Ready Room (même origine, cookie de session) ; /api/me répond 200. Ailleurs (file:, un autre chemin), aucune requête, jamais.
   SUITE.rrReady : la promesse de la détection (résolue tout de suite hors Ready Room). Les seuls appels : /api/me, /api/events, /api/events/<id>/occurrences/<date>/depots, /api/depots/<id> (lu, et remplacé par PUT), et /api/calques/battleground (MP_RR_CALQUE, pour le Route Planner). */
const SHARE_MAX = 10 * 1024 * 1024, SHARE_UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
function suiteRrDetect() {
  SUITE.rr = false;
  const p = location.pathname;
  if ((location.protocol !== 'http:' && location.protocol !== 'https:') || (p !== '/outils/mission-plan' && p.indexOf('/outils/mission-plan/') !== 0)) { SUITE.rrReady = Promise.resolve(); return; }
  SUITE.rrReady = fetch('/api/me', { credentials: 'same-origin', cache: 'no-store' }).then(r => { SUITE.me = r.status; SUITE.rr = r.status === 200; if (SUITE.rr) { try { trameRefresh(); } catch (e) { console.warn('[M·P] trame : ' + e); } } }, () => { /* une erreur réseau : pas de Ready Room, sans toast */ });
}
/* Les paramètres « partage », « event » et « occ » de l'adresse : lus puis retirés tout de suite, ensemble (les autres paramètres et le « # gardés), avant que l'historique du shell prenne l'adresse pour base (navInit) : un rechargement
   ne rouvre pas le partage et ne prépare pas une seconde fois. Rend la valeur de « partage », ou null s'il n'y est pas ; « event » et « occ » restent dans SUITE.evUrl. */
function suiteSharePop() {
  let id = null;
  SUITE.evUrl = null;
  try {
    const q = new URLSearchParams(location.search);
    id = q.get('partage');
    if (q.get('event') !== null && q.get('occ') !== null) SUITE.evUrl = { event: q.get('event'), occ: q.get('occ') };
    if (id === null && q.get('event') === null && q.get('occ') === null) return null;
  } catch (e) { return null; }
  try {
    const keep = location.search.replace(/^\?/, '').split('&').filter(x => {
      if (x === '') return false;
      let k = x.split('=')[0];
      try { k = decodeURIComponent(k.replace(/\+/g, ' ')); } catch (e) { /* la clé telle quelle */ }
      return k !== 'partage' && k !== 'event' && k !== 'occ';
    });
    history.replaceState(history.state, '', location.pathname + (keep.length ? '?' + keep.join('&') : '') + location.hash);
  } catch (e) { /* l'adresse reste : le partage ne s'ouvre qu'une fois par chargement */ }
  return id;
}
/* La taille d'un partage (share.done et share.err.size) : sous 1 Mio (1 024 × 1 024 octets), des Ko entiers arrondis, 1 au moins (48 Ko / 48 KB) ; à partir de 1 Mio, des Mo à une décimale (1,8 Mo / 1.8 MB) */
function suiteShareSize(b) {
  const en = CURRENT_LANG === 'en';
  if (b < 1048576) return Math.max(1, Math.round(b / 1024)) + (en ? ' KB' : ' Ko');
  const s = (b / 1048576).toFixed(1);
  return en ? s + ' MB' : s.replace('.', ',') + ' Mo';
}
function suiteShareNet(status) { return t('share.err.net').replace('{0}', status === null || status === undefined ? t('share.net') : String(status)); }
/* Ouvrir un partage (le lien de la fiche de la mission) : le même chemin que « Ouvrir… » (suiteOpenUser, puis MP_WORK_OPEN_TEXT), après la détection et le ménage du démarrage ; l'accueil reste affiché, aucun outil n'est ouvert */
async function suiteShareOpenLink(id) {
  try { await SUITE.rrReady; } catch (e) { /* la détection ne rejette pas */ }
  const err = key => showToast(t(key), { type: 'err' });
  if (!SHARE_UUID.test(id)) { err('share.open.gone'); return; }
  if (!SUITE.rr) { err('share.open.rr'); return; }
  let r, text;
  try {
    r = await fetch('/api/depots/' + id, { credentials: 'same-origin' });
    if (r.status === 200) text = await r.text();
  } catch (e) { showToast(suiteShareNet(null), { type: 'err' }); return; }
  if (r.status === 401) { err('share.err.auth'); return; }
  if (r.status === 403) { err('share.open.denied'); return; }
  if (r.status === 404) { err('share.open.gone'); return; }
  if (r.status !== 200) { showToast(suiteShareNet(r.status), { type: 'err' }); return; }
  if (SUITE.kbClean) { try { await SUITE.kbClean; } catch (e) { /* le ménage n'a rien à dire */ } }
  await suiteOpenUser(text, t('share.name'), true);
}
function suiteRrInit() {
  suiteRrDetect();
  const id = suiteSharePop();
  if (id !== null) suiteShareOpenLink(id);       /* « partage » présent : « event » et « occ » sont ignorés */
  else if (SUITE.evUrl) suiteEvArrive(SUITE.evUrl.event, SUITE.evUrl.occ);
  else suiteRecvInit();
}

/* ---- recevoir un travail d'une autre page (formats/README.md, « Send a work file from another page ») ----
   L'adresse « #recevoir=<outil> », ouverte par une autre page (window.opener) : la suite lui dit « prêt », reçoit un seul fichier de travail par message, répond s'il est pris, et l'ouvre par le même chemin que « Ouvrir… », avec la
   question dès qu'il y a un travail ; puis l'outil demandé s'ouvre. Sans page ouvrante, ou avec une autre adresse, rien : aucun écouteur n'est posé. navBoot nettoie l'adresse. */
const RECV_TOOLS = ['bg'], RECV_ORIGIN = 'https://mirabellebenou.github.io', RECV_NAME_MAX = 80;
/* 80 caractères au plus, sans couper une paire de substitution */
function suiteRecvName(name) { return Array.from(suiteSpaces(name).slice(0, 2 * RECV_NAME_MAX)).slice(0, RECV_NAME_MAX).join('').trim(); }
function suiteRecvInit() {
  const m = /^#recevoir=([a-z]+)$/.exec(location.hash), tool = m && RECV_TOOLS.indexOf(m[1]) >= 0 ? m[1] : '', from = window.opener;
  if (!tool || !from || from === window) return;
  const say = (o, origin) => { try { from.postMessage(o, origin); } catch (e) { /* la page ouvrante est partie */ } };
  const onMsg = e => {
    const d = e.data;
    if (e.source !== from || !suiteIsObj(d) || d.type !== 'dcs-mission-plan-work') return;
    /* la même origine, ou nos pages publiques ; « null » (un fichier ouvert du disque) n'est l'origine de personne */
    if (e.origin === 'null' || (e.origin !== location.origin && e.origin !== RECV_ORIGIN)) { say({ type: 'dcs-mission-plan-received', ok: false, reason: 'origin' }, '*'); return; }
    let p = typeof d.text !== 'string' ? { err: 'work.err.format' } : (d.text.length > SHARE_MAX || new Blob([d.text]).size > SHARE_MAX) ? { err: 'recv.err.size' } : suiteParseWork(d.text);
    if (!p.err && suiteLibsOnly(p.fk)) p = { err: 'work.err.empty' };       /* des bibliothèques seules ne sont pas un travail à recevoir : rien n'est fusionné (« Ouvrir… » les ajoute) */
    say(p.err ? { type: 'dcs-mission-plan-received', ok: false, reason: 'work' } : { type: 'dcs-mission-plan-received', ok: true }, e.origin);
    if (p.err) { showToast(t(p.err), { type: 'err' }); return; }
    window.removeEventListener('message', onMsg);
    suiteModalClose();                       /* comme suiteEvArrive : un « Tout effacer » confirmé après l'arrivée effacerait le travail reçu */
    if (SUITE.cf) SUITE.cf(false);
    suiteOpenUser(d.text, suiteRecvName(d.name) || t('recv.name'), true, tool);
  };
  window.addEventListener('message', onMsg);
  say({ type: 'dcs-mission-plan-ready', tool: tool }, '*');       /* rien de l'utilisateur n'est dans ce message : l'origine de la page ouvrante ne se connaît pas encore */
}

/* « Partager avec la mission » dans la fenêtre du nom : SUITE.shareOcc, les missions proposées [{ id, date, title, mine }] ; SUITE.shareSel, l'index choisi (−1 : aucun) ; SUITE.shareTok, le jeton de la fenêtre
   (change à chaque ouverture et à chaque fermeture : ce qui revient d'une autre fenêtre est ignoré) */
function suiteShareSync() {
  const rows = document.querySelectorAll('#mp-share-list .mp-share-row');
  let sel = -1;
  rows.forEach((li, i) => { const c = li.querySelector('input').checked; li.setAttribute('aria-checked', c ? 'true' : 'false'); if (c) sel = i; });
  SUITE.shareSel = sel;
  const go = document.getElementById('mp-share-go');
  if (go) go.disabled = SUITE.busy || sel < 0 || suiteCleanName(SUITE.name) === '';
}
/* « mar. 9 déc. · 20 h 30 » / « Tue 9 Dec · 20:30 » : la date et l'heure locales ; l'heure comme suiteSaveTime */
function suiteShareWhen(ms) {
  const d = new Date(ms), en = CURRENT_LANG === 'en', p = n => (n < 10 ? '0' : '') + n;
  const hm = en ? p(d.getHours()) + ':' + p(d.getMinutes()) : d.getHours() + ' h ' + p(d.getMinutes());
  return t('share.days').split(' ')[d.getDay()] + ' ' + d.getDate() + ' ' + t('sv.months').split(' ')[d.getMonth()] + ' · ' + hm;
}
/* L'état de la section : load, none, err (un message seul) ou rows (la liste, la note, le bouton) */
function suiteSharePaint(kind) {
  const s = document.getElementById('mp-share'), msg = document.getElementById('mp-share-msg'), ul = document.getElementById('mp-share-list'), note = document.getElementById('mp-share-note'), act = document.getElementById('mp-share-act');
  s.hidden = false;
  if (kind === 'rows') {
    msg.hidden = true; ul.hidden = false; note.hidden = false; act.hidden = false;
  } else {
    msg.textContent = t(kind === 'load' ? 'share.load' : kind === 'none' ? 'share.none' : 'share.err.list');
    msg.hidden = false; ul.hidden = true; ul.textContent = ''; note.hidden = true; act.hidden = true;
  }
  suiteShareSync();
}
function suiteShareRows() {
  const ul = document.getElementById('mp-share-list');
  ul.textContent = '';
  SUITE.shareOcc.forEach((o, i) => {
    const li = document.createElement('li'), rd = document.createElement('input'), when = document.createElement('span'), what = document.createElement('span'), ti = document.createElement('span');
    li.className = 'mp-share-row';
    li.setAttribute('role', 'radio');
    rd.type = 'radio'; rd.name = 'mp-share-occ'; rd.value = String(i); rd.checked = i === 0 && !o.off;
    when.className = 'mp-share-when'; when.textContent = suiteShareWhen(o.at);
    what.className = 'mp-share-what';
    ti.textContent = o.title;
    what.appendChild(ti);
    if (o.map !== '') { const sm = document.createElement('small'); sm.textContent = '· ' + o.map; what.appendChild(document.createTextNode(' ')); what.appendChild(sm); }
    rd.setAttribute('aria-label', when.textContent + ' — ' + what.textContent + (o.att ? ' — ' + suiteAttText(o) : ''));
    li.appendChild(rd); li.appendChild(when); li.appendChild(what);
    if (o.att) { const at = document.createElement('span'); at.className = 'mp-share-att'; at.textContent = suiteAttText(o); li.appendChild(at); }
    if (o.mine) { const mi = document.createElement('span'); mi.className = 'mp-share-mine'; mi.textContent = t('share.mine'); li.appendChild(mi); }
    if (o.off) { rd.disabled = true; li.setAttribute('aria-disabled', 'true'); li.classList.add('mp-share-off'); }       /* pas inscrit présent : la ligne se lit, elle ne se choisit pas */
    else li.addEventListener('click', e => { if (e.target !== rd) rd.checked = true; suiteShareSync(); try { rd.focus({ preventScroll: true }); } catch (err) { /* le focus est facultatif */ } });
    rd.addEventListener('change', suiteShareSync);
    ul.appendChild(li);
  });
}
/* À chaque ouverture de la fenêtre : la section reste cachée tant que la détection (SUITE.rrReady) n'a pas répondu, et hors Ready Room ; sinon elle cherche les missions à venir où je suis présent, et pour chacune si mon travail y est déjà */
function suiteShareOpen() {
  const s = document.getElementById('mp-share');
  SUITE.shareTok++;
  SUITE.shareOcc = [];
  if (!s) return;
  s.hidden = true;
  const tok = SUITE.shareTok;
  /* la section attend la détection : cachée tant qu'elle n'est pas résolue ; une fenêtre fermée ou rouverte entre-temps (jeton changé) ne peint rien, un seul chargement par ouverture */
  const go = () => {
    if (tok !== SUITE.shareTok) return;
    if (!SUITE.rr) { s.hidden = true; return; }
    suiteSharePaint('load');
    suiteShareLoad(tok);
  };
  SUITE.rrReady.then(go, go);
}
/* Les missions à venir où je suis présent (de −12 h à 7 jours), dans l'ordre ; « own » : mes dépôts du genre `kind` ({ id, nom }), « mine » : il y en a. La même lecture pour « Partager avec la mission » (travail), pour le briefing
   du Briefing Generator (briefing, MP_RR_BRIEF) et pour les paquets de vol (paquet, MP_RR_PAQUET). Rend null si la liste ne se lit pas. `live` (facultatif) : une fois faux, l'appelant n'attend plus rien et les dépôts ne sont pas demandés. */
async function suiteShareList(kind, live) {
  const now = Date.now(), day = ms => new Date(ms).toISOString().slice(0, 10), lo = now - 12 * 3600000, hi = now + 7 * 86400000;
  let list;
  try {
    const r = await fetch('/api/events?from=' + day(now - 86400000) + '&to=' + day(now + 8 * 86400000), { credentials: 'same-origin' });
    if (r.status !== 200) throw new Error('statut ' + r.status);
    list = await r.json();
    if (!Array.isArray(list)) throw new Error('pas un tableau');
  } catch (e) { return null; }
  if (live && !live()) return null;
  const occ = [];
  list.forEach(o => {
    if (!o || typeof o !== 'object' || o.my_state !== 'present' || (typeof o.event_id !== 'string' && typeof o.event_id !== 'number') || typeof o.occ_date !== 'string' || o.occ_date === '') return;
    const at = Date.parse(o.start_at_utc);
    if (!isFinite(at) || at < lo || at > hi) return;
    occ.push({ id: String(o.event_id), date: o.occ_date, at: at, title: typeof o.title === 'string' ? o.title : '', map: typeof o.map_name === 'string' ? o.map_name.trim() : '', mine: false, own: [], n: occ.length });
  });
  occ.sort((a, b) => (a.at - b.at) || (a.n - b.n));
  /* la mission rattachée passe en tête, marquée `att` ; absente de la liste, son contexte est relu (une réponse autre qu'un 200 : elle ne s'ajoute pas, sans message) */
  const m = suiteMission();
  if (m) {
    const i = occ.findIndex(o => suiteSameMission(m, o.id, o.date));
    if (i >= 0) { const o = occ.splice(i, 1)[0]; o.att = true; occ.unshift(o); }
    else {
      const c = (await suiteEvRead(m.event_id, m.occ_date)).ctx;
      if (live && !live()) return null;
      if (c) {
        const at = Date.parse(c.debut), end = at + (typeof c.duree_min === 'number' && c.duree_min > 0 ? c.duree_min * 60000 : 0);
        if (end >= lo) occ.unshift({ id: m.event_id, date: m.occ_date, at: at, title: c.titre, map: typeof c.map_name === 'string' ? c.map_name.trim() : '', mine: false, own: [], att: true, off: c.peut_deposer === false });
      }
    }
  }
  /* mes dépôts : une liste qui échoue (403, réseau, JSON illisible) n'ajoute rien, sans message */
  await Promise.all(occ.map(async o => {
    try {
      const r = await fetch('/api/events/' + encodeURIComponent(o.id) + '/occurrences/' + encodeURIComponent(o.date) + '/depots', { credentials: 'same-origin' });
      if (r.status !== 200) return;
      const j = await r.json();
      if (j && Array.isArray(j.depots)) o.own = j.depots.filter(d => !!d && d.kind === kind && d.mien === true).map(d => ({ id: String(d.id), nom: String(d.nom) }));
      o.mine = o.own.length > 0;
    } catch (e) { /* aucune mention */ }
  }));
  return occ;
}
async function suiteShareLoad(tok) {
  const live = () => tok === SUITE.shareTok;
  const occ = await suiteShareList('travail', live);
  if (!live()) return;
  if (!occ) { suiteSharePaint('err'); return; }
  SUITE.shareOcc = occ;
  if (!occ.length) { suiteSharePaint('none'); return; }
  suiteShareRows();
  suiteSharePaint('rows');
}
/* « Partager » : le même rassemblement que « Sauvegarder » (suiteGather), puis un POST du texte du fichier ; rien n'est téléchargé et l'indicateur de sauvegarde ne bouge pas (un partage n'est pas un fichier gardé par le pilote) */
async function suiteShareGo() {
  const o = SUITE.shareOcc[SUITE.shareSel], name = suiteCleanName(SUITE.name);
  if (!o || name === '' || SUITE.busy) return;
  const tok = SUITE.shareTok;
  const g = await suiteGather();
  if (!g || tok !== SUITE.shareTok) return;
  const text = suiteWorkText(g.keys, g.kb), bytes = new Blob([text]).size, err = (key, v) => showToast(t(key).replace('{0}', v === undefined ? '' : v), { type: 'err' });
  if (bytes > SHARE_MAX) { err('share.err.size', suiteShareSize(bytes)); return; }
  SUITE.busy = true;
  suiteSaveSync();
  let r = null;
  try {
    r = await fetch('/api/events/' + encodeURIComponent(o.id) + '/occurrences/' + encodeURIComponent(o.date) + '/depots?kind=travail&nom=' + encodeURIComponent(name),
                    { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: text });
  } catch (e) { r = null; }
  SUITE.busy = false;
  suiteSaveSync();
  if (r === null) { showToast(suiteShareNet(null), { type: 'err' }); return; }
  if (r.status === 200 || r.status === 201) {
    if (tok === SUITE.shareTok) suiteModalClose();
    showToast(t('share.done').replace('{0}', () => o.title).replace('{1}', suiteShareSize(bytes)));
    return;
  }
  if (r.status === 401) err('share.err.auth');
  else if (r.status === 403) err('share.err.denied');
  else if (r.status === 404) err('share.err.gone');
  else if (r.status === 413) err('share.err.size', suiteShareSize(bytes));
  else showToast(suiteShareNet(r.status), { type: 'err' });
}

/* La mention de la mission rattachée, et une ligne d'un pont : « attText » et « off » n'existent que sur elle (les outils n'ont pas ces textes) */
function suiteAttText(o) { return t(o.off ? 'share.att.off' : 'share.att'); }
function suiteRrRow(o, mine) {
  const row = { id: o.id, date: o.date, when: suiteShareWhen(o.at), title: o.title, map: o.map, mine: mine };
  if (o.att) { row.attText = suiteAttText(o); row.off = !!o.off; }
  return row;
}

/* ---- la Ready Room : le briefing en PDF sur la fiche d'une mission ----
   window.parent.MP_RR_BRIEF, pour le Briefing Generator ; ses textes sont dans la langue du shell, l'outil les affiche tels quels.
     on()        vrai dans une Ready Room (sans requête, sans attendre la détection)
     missions()  { rows: [{ id, date, when, title, map, mine }], note, none, mineText }, ou { msg } si la liste ne se lit pas ; loadText : le texte de l'attente
     send({ id, date, title, name, pdf })  le dépôt `briefing` : { ok: true, msg }, ou { msg }. Un PDF de plus de `max` octets n'est pas envoyé.
   Un envoi de briefing ne marque aucune étape de la trame. */
window.MP_RR_BRIEF = {
  max: 8 * 1024 * 1024,       /* le PDF entier, au plus : le serveur en prend 10, la marge est pour la pièce jointe Discord */
  on: () => SUITE.rr === true,
  get loadText() { return t('share.load'); },
  missions: async function () {
    const occ = await suiteShareList('briefing');
    if (!occ) return { msg: t('share.err.list') };
    return { rows: occ.map(o => suiteRrRow(o, o.mine)), note: t('share.note'), none: t('share.none'), mineText: t('share.brief.mine') };
  },
  send: async function (b) {
    const err = (key, v) => ({ msg: t(key).replace('{0}', v === undefined ? '' : v) });
    const body = new Blob([await b.pdf.arrayBuffer()], { type: 'application/pdf' });       /* le Blob vient d'une iframe : refait ici, comme MP_KB_SEND */
    if (body.size > window.MP_RR_BRIEF.max) return err('share.brief.size', suiteShareSize(body.size));
    let r = null;
    try {
      r = await fetch('/api/events/' + encodeURIComponent(b.id) + '/occurrences/' + encodeURIComponent(b.date) + '/depots?kind=briefing&nom=' + encodeURIComponent(b.name),
                      { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/pdf' }, body: body });
    } catch (e) { r = null; }
    if (r === null) return { msg: suiteShareNet(null) };
    if (r.status === 200 || r.status === 201) return { ok: true, msg: t('share.brief.done').replace('{1}', suiteShareSize(body.size)).replace('{0}', () => b.title) };
    if (r.status === 401) return err('share.err.auth');
    if (r.status === 403) return err('share.brief.denied');
    if (r.status === 404) return err('share.err.gone');
    if (r.status === 413) return err('share.brief.size', suiteShareSize(body.size));
    if (r.status === 422) return err('share.brief.old');
    return { msg: suiteShareNet(r.status) };
  }
};

/* ---- la Ready Room : le paquet de vol remis à une mission ----
   window.parent.MP_RR_PAQUET, pour le Flight Configurator (remettre) et HQ (lire ce qui est remis) ; l'outil n'appelle jamais le serveur, ses textes sont dans la langue du shell et il les affiche tels quels.
     on()        vrai dans une Ready Room ; ready() la promesse de la détection ; max, le poids d'un paquet au plus ; loadText, le texte de l'attente
     missions()  { rows: [{ id, date, when, title, map, mine: [{ id, nom }] }], note, none }, ou { msg } si la liste ne se lit pas
     send({ id, date, title, nom, text })  le dépôt `paquet` : la liste de la mission est relue juste avant ; mon paquet de même nom y est-il, il est remplacé (PUT ; retiré entre-temps, 404 : POST) ; sinon POST.
                 { ok: true, msg } ou { msg } ; liste illisible, ou plus de `max` octets : rien ne part ; chaque requête s'arrête à SEND_TIMEOUT.
     list(id, date)  { rows: [{ id, nom, by, when, size, sha }] }, les paquets de la mission dans l'ordre du serveur, ou { msg }
     read(depotId)   { text } ou { msg } */
function suiteShareFail(r) {
  if (r && r.status === 401) return { msg: t('share.err.auth') };
  if (r && r.status === 404) return { msg: t('share.err.gone') };
  return { msg: suiteShareNet(r ? r.status : null) };
}
const SEND_TIMEOUT = 120000;       /* chaque requête d'une remise, au plus : ensuite, comme un réseau coupé */
/* `ms` : la requête, et la lecture de sa réponse, s'arrêtent à ce délai */
async function suiteShareFetch(url, init, ms) {
  const stop = ms ? new AbortController() : null;
  if (stop) setTimeout(() => stop.abort(), ms);
  try { return await fetch(url, Object.assign({ credentials: 'same-origin' }, init, stop ? { signal: stop.signal } : null)); } catch (e) { return null; }
}
const suiteDepotsUrl = (id, date) => '/api/events/' + encodeURIComponent(id) + '/occurrences/' + encodeURIComponent(date) + '/depots';
/* les dépôts d'une mission : { depots }, ou { msg } si la liste ne se lit pas */
async function suiteDepotsRead(id, date, ms) {
  const r = await suiteShareFetch(suiteDepotsUrl(id, date), {}, ms);
  if (!r || r.status !== 200) return suiteShareFail(r);
  let j = null;
  try { j = await r.json(); } catch (e) { if (e && e.name === 'AbortError') return suiteShareFail(null); }
  return j && Array.isArray(j.depots) ? { depots: j.depots } : suiteShareFail(r);
}
window.MP_RR_PAQUET = {
  max: SHARE_MAX,
  on: () => SUITE.rr === true,
  ready: () => SUITE.rrReady,
  get loadText() { return t('share.load'); },
  missions: async function () {
    const occ = await suiteShareList('paquet');
    if (!occ) return { msg: t('share.err.list') };
    return { rows: occ.map(o => suiteRrRow(o, o.own)), note: t('share.note'), none: t('share.none') };
  },
  send: async function (b) {
    const body = new Blob([b.text], { type: 'application/json' }), size = suiteShareSize(body.size), say = key => ({ msg: t(key).replace('{0}', () => size) });
    if (body.size > window.MP_RR_PAQUET.max) return say('share.hand.size');
    const nom = 'nom=' + encodeURIComponent(b.nom), as = method => ({ method: method, headers: { 'Content-Type': 'application/json' }, body: body });
    /* la mission est relue juste avant l'envoi, quoi qu'ait su la fenêtre : pas de second paquet du même nom */
    const got = await suiteDepotsRead(b.id, b.date, SEND_TIMEOUT);
    if (!got.depots) return got;
    const same = got.depots.find(d => !!d && d.kind === 'paquet' && d.mien === true && String(d.nom) === b.nom);
    let r = null;
    if (same) r = await suiteShareFetch('/api/depots/' + encodeURIComponent(same.id) + '?' + nom, as('PUT'), SEND_TIMEOUT);
    if (!same || (r && r.status === 404)) r = await suiteShareFetch(suiteDepotsUrl(b.id, b.date) + '?kind=paquet&' + nom, as('POST'), SEND_TIMEOUT);
    if (r && (r.status === 200 || r.status === 201)) return { ok: true, msg: t('share.hand.done').replace('{1}', () => size).replace('{0}', () => b.title) };
    if (r && r.status === 403) return say('share.hand.denied');
    if (r && r.status === 409) return say('share.hand.full');
    if (r && r.status === 413) return say('share.hand.size');
    return suiteShareFail(r);
  },
  list: async function (id, date) {
    const j = await suiteDepotsRead(id, date);
    if (!j.depots) return j;
    const str = v => (typeof v === 'string' ? v : '');
    return { rows: j.depots.filter(d => !!d && d.kind === 'paquet' && (typeof d.id === 'string' || typeof d.id === 'number')).map(d => {
      const at = Date.parse(d.le);
      return { id: String(d.id), nom: str(d.nom), by: str(d.par && d.par.nom), when: isFinite(at) ? suiteShareWhen(at) : '', size: typeof d.taille === 'number' && isFinite(d.taille) ? suiteShareSize(d.taille) : '', sha: str(d.sha256) };
    }) };
  },
  read: async function (depotId) {
    const r = await suiteShareFetch('/api/depots/' + encodeURIComponent(depotId));
    if (!r || r.status !== 200) return suiteShareFail(r);
    try { return { text: await r.text() }; } catch (e) { return suiteShareFail(null); }
  }
};

/* ---- la Ready Room : préparer depuis un évènement ----
   Une adresse avec « event » et « occ » (suiteSharePop) : une fois la Ready Room reconnue, le contexte de la mission est lu (GET …/contexte), puis le travail est rattaché à elle (mp_mission_v1 : { event_id, occ_date, titre, debut },
   les identifiants de l'adresse). Rien en cours : le titre et le théâtre sont posés ; sinon la fenêtre #mp-evq-modal demande (reprendre mon travail partagé, garder le travail en cours, en commencer un neuf).
   L'étiquette #mp-ev de l'accueil dit la mission ; hors Ready Room, ni requête, ni message, ni étiquette. L'étiquette ne montre aucun nom d'inscrit (ils sont comptés) ; les noms ne sont proposés qu'au champ du pilote (MP_RR_INSCRITS).
   SUITE.ev : le contexte lu une fois par rattachement et par chargement de page ; SUITE.evq : la question ouverte. */
const SUITE_CTX_FORMAT = 'dcs-mission-context-v1', SUITE_DATE = /^\d{4}-\d{2}-\d{2}$/;
function suiteSpaces(s) { return typeof s === 'string' ? s.replace(/\s+/g, ' ').trim() : ''; }
/* Le rattachement d'un texte, ou null : une valeur invalide vaut absente partout */
function suiteMissionRead(text) {
  const o = suiteJson(text);
  return suiteIsObj(o) && typeof o.event_id === 'string' && SHARE_UUID.test(o.event_id) && typeof o.occ_date === 'string' && SUITE_DATE.test(o.occ_date)
    && suiteSpaces(o.titre) !== '' && typeof o.debut === 'string' && isFinite(Date.parse(o.debut)) ? o : null;
}
function suiteMission() { return suiteMissionRead(suiteGet(SUITE_MISSION_KEY)); }
function suiteSameMission(m, event, occ) { return !!m && m.event_id.toLowerCase() === String(event).toLowerCase() && m.occ_date === occ; }
function suiteKnownTh(id) { return typeof id === 'string' && Object.prototype.hasOwnProperty.call(SUITE_TH_NAMES.fr, id); }
function suiteThName(id) { return SUITE_TH_NAMES[CURRENT_LANG === 'en' ? 'en' : 'fr'][id]; }
function suiteEvTheatre(ctx) { return suiteKnownTh(ctx.theatre) ? ctx.theatre : ''; }
/* GET du contexte : { ctx } (titre aux espaces resserrés) ou { err: 'auth' | 'denied' | 'gone' | 'net' | 'read', status } */
async function suiteEvRead(event, occ) {
  const r = await suiteShareFetch('/api/events/' + encodeURIComponent(event) + '/occurrences/' + encodeURIComponent(occ) + '/contexte', { cache: 'no-store' }, SEND_TIMEOUT);
  if (!r) return { err: 'net', status: null };
  if (r.status === 401) return { err: 'auth' };
  if (r.status === 403) return { err: 'denied' };
  if (r.status === 404) return { err: 'gone' };
  if (r.status !== 200) return { err: 'net', status: r.status };
  let o = null;
  try { o = await r.json(); } catch (e) { return e && e.name === 'AbortError' ? { err: 'net', status: null } : { err: 'read' }; }
  if (!suiteIsObj(o) || o.format !== SUITE_CTX_FORMAT || suiteSpaces(o.titre) === '' || typeof o.debut !== 'string' || !isFinite(Date.parse(o.debut))) return { err: 'read' };
  return { ctx: Object.assign({}, o, { titre: suiteSpaces(o.titre) }) };
}
/* Le contexte d'un rattachement, demandé une fois par chargement : { p (la promesse), res (la réponse, null tant qu'elle n'est pas là) } */
function suiteEvEntry(event, occ) {
  const k = event.toLowerCase() + '/' + occ;
  let e = SUITE.ev.get(k);
  if (!e) {
    e = { res: null, p: null };
    SUITE.ev.set(k, e);
    e.p = suiteEvRead(event, occ).then(r => { e.res = r; suiteEvPaint(); return r; });
  }
  return e;
}
/* Les inscrits du contexte, pour le Datacard Generator et le Briefing Generator (inscrits_block.py) : window.parent.MP_RR_INSCRITS.list() rend { titre, inscrits: [{ nom, etat, moi, escadrille, types }] }, ou null
   (hors Ready Room, sans mission rattachée, contexte illisible ou en erreur, aucun inscrit lisible). C'est le contexte de l'étiquette (suiteEvEntry) : ni message, ni requête de plus. La liste ne s'écrit nulle part. */
function suiteSignUp(x) {
  if (!suiteIsObj(x) || suiteSpaces(x.nom) === '' || (x.etat !== 'present' && x.etat !== 'maybe')) return null;
  const sq = x.escadrille;
  return { nom: suiteSpaces(x.nom), etat: x.etat, moi: x.moi === true, escadrille: suiteIsObj(sq) ? { designation: suiteSpaces(sq.designation), callsign: suiteSpaces(sq.callsign) } : null,
           types: Array.isArray(x.types) ? x.types.filter(v => typeof v === 'string' && v !== '') : [] };
}
window.MP_RR_INSCRITS = {
  list: async function () {
    try { await SUITE.rrReady; } catch (e) { /* la détection ne rejette pas */ }
    const m = SUITE.rr ? suiteMission() : null;
    if (!m) return null;
    const r = await suiteEvEntry(m.event_id, m.occ_date).p, ctx = r && r.ctx;
    const list = ctx && Array.isArray(ctx.inscrits) ? ctx.inscrits.map(suiteSignUp).filter(Boolean) : [];
    return list.length ? { titre: ctx.titre, inscrits: list } : null;
  }
};
/* L'arrivée par l'adresse */
async function suiteEvArrive(event, occ) {
  try { await SUITE.rrReady; } catch (e) { /* la détection ne rejette pas */ }
  const err = key => showToast(t(key), { type: 'err' });
  if (!SUITE.rr) { if (SUITE.me === 401) err('share.err.auth'); return; }
  if (!SHARE_UUID.test(event) || !SUITE_DATE.test(occ)) { err('ev.err.gone'); return; }
  const r = await suiteEvEntry(event, occ).p;
  if (!r.ctx) {
    if (r.err === 'net') showToast(suiteShareNet(r.status), { type: 'err' });
    else err({ auth: 'share.err.auth', denied: 'ev.err.denied', gone: 'ev.err.gone', read: 'ev.err.read' }[r.err]);
    return;
  }
  if (suiteSameMission(suiteMission(), event, occ)) return;       /* déjà préparé pour elle : rien ne se demande, rien ne s'écrit */
  suiteFlush();       /* ce qui est « en cours » se relit maintenant, quand la réponse est là */
  const mission = { event_id: event, occ_date: occ, titre: r.ctx.titre, debut: r.ctx.debut }, work = suiteHasWork(suiteRead()), m = r.ctx.mon_travail;
  const mine = suiteIsObj(m) && (typeof m.id === 'string' || typeof m.id === 'number') && String(m.id) !== '' ? { id: String(m.id), nom: typeof m.nom === 'string' ? m.nom : '', at: Date.parse(m.le) } : null;
  if (!work && !mine) { suiteEvFill(mission, r.ctx); return; }
  suiteModalClose();
  suiteWinClose();
  if (SUITE.cf) SUITE.cf(false);
  SUITE.evq = { mission: mission, ctx: r.ctx, mine: mine, work: work, busy: false };
  suiteEvqPaint();
  suiteWinShow('mp-evq-modal');
  document.querySelector('#mp-evq-modal .ui-panel').scrollTop = 0;
}
/* Le briefing que l'arrivée écrit : le titre de la mission, en brief simplifié (sans meta.format, le Briefing Generator lit « complet »). C'est, à l'octet, le seul briefing « vide » (SUITE_EMPTY) */
function suiteEvBriefing(title) { return JSON.stringify({ meta: { format: 'simple' }, cover: { title: title }, phases: [] }); }
/* Les clés que l'arrivée pose : le rattachement, le titre, et le théâtre s'il est des nôtres */
function suiteEvKeys(mission, theatre) {
  const next = { mp_mission_v1: JSON.stringify(mission), briefing_state_v2: suiteEvBriefing(mission.titre) };
  if (theatre) next.mp_theatre_v1 = JSON.stringify({ theatre: theatre });
  return next;
}
function suiteEvDone(mission, theatre) { return suiteFill(t(theatre ? 'ev.done' : 'ev.done.noth'), [mission.titre]); }
/* Un travail vide ne garde pas la référence d'un fichier d'avant : l'indicateur resterait « vide », pas « non sauvegardé » */
function suiteRefForget() { try { localStorage.removeItem(SUITE_REF_KEY); } catch (e) { /* rien à faire */ } SUITE.sv.mem = null; }
/* Ni travail en cours, ni travail partagé : un seul suiteDo ; l'indicateur de sauvegarde ne change pas d'état */
function suiteEvFill(mission, ctx) {
  const theatre = suiteEvTheatre(ctx), next = suiteEvKeys(mission, theatre), st = suiteSaveState();
  if (st === 'vide') suiteRefForget();
  if (suiteDo(next, Object.keys(next), SUITE_DROP, suiteEvDone(mission, theatre), st === 's') && st !== 's') suiteSaveSoon();
}
/* Une écriture du rattachement seul, sans rien rouvrir : l'indicateur de sauvegarde ne change pas d'état (comme trameMark avec quiet) */
function suiteEvQuiet(write) {
  suiteFlush();
  const st = suiteSaveState(), ref = st === 's' ? suiteRefRead() : null;
  if (st === 'vide') suiteRefForget();
  try { write(); } catch (e) { showToast(t('work.err.full'), { type: 'err' }); return false; }
  if (ref) suiteRefWrite({ sig: suiteSig(suiteWorkKeys()), at: ref.at, dirtyAt: null });
  suiteSaveRecalc();
  return true;
}
/* La question : son rendu, dans la langue du moment. Ce qui vient du serveur ne passe que par textContent. */
function suiteEvqPaint() {
  const a = SUITE.evq;
  if (!a) return;
  const el = id => document.getElementById(id), now = suiteRead(), myTh = suiteTheatreIn(now.mp_theatre_v1), th = suiteEvTheatre(a.ctx);
  el('mp-evq-title').textContent = suiteFill(t('evq.title'), [a.mission.titre]);
  let has = t('evq.only');
  if (a.work) {
    const n = suiteFlightList(suiteFlightDoc(now.flight_set_v1)).length, parts = [];
    if (n) parts.push(suiteFlightsText(n));
    if (workBriefing({ format: SUITE_FORMAT, keys: now })) parts.push(t('ask.b'));
    const what = parts.join(' ' + t('ask.and') + ' ');
    has = !what ? t('evq.has.none') : suiteKnownTh(myTh) ? suiteFill(t('evq.has'), [what, suiteThName(myTh)]) : suiteFill(t('evq.has.noth'), [what]);
    const other = suiteMissionRead(now.mp_mission_v1);
    if (other && !suiteSameMission(other, a.mission.event_id, a.mission.occ_date)) has += ' ' + suiteFill(t('evq.for'), [suiteSpaces(other.titre)]);
  }
  el('mp-evq-has').textContent = has;
  const mine = el('mp-evq-mine'), keep = el('mp-evq-keep'), fresh = el('mp-evq-new');
  mine.hidden = !a.mine;
  keep.hidden = !a.work;
  const first = a.mine ? mine : a.work ? keep : fresh;
  [mine, keep, fresh].forEach(b => { b.classList.toggle('primary', b === first); b.disabled = a.busy; });
  if (a.mine) {
    const tm = isFinite(a.mine.at) ? suiteSaveTime(a.mine.at) : null;       /* sans date lisible : le nom seul */
    el('mp-evq-mine2').textContent = tm ? suiteFill(t(tm.date ? 'evq.mine2d' : 'evq.mine2'), [a.mine.nom, tm.text]) : suiteFill(t('evq.mine2').split(' · ')[0], [a.mine.nom]);
  }
  el('mp-evq-keep2').textContent = t('evq.keep2') + (th && suiteKnownTh(myTh) && th !== myTh ? ' ' + suiteFill(t('evq.keep.th'), [suiteThName(th)]) : '');
  el('mp-evq-new2').textContent = t(th ? 'evq.new2' : 'evq.new2.noth');
  el('mp-evq-note').hidden = !a.work;
}
/* « Garder » : le rattachement seul */
function suiteEvqKeep() {
  const a = SUITE.evq;
  if (!a || a.busy) return;
  suiteWinClose();
  if (suiteEvQuiet(() => localStorage.setItem(SUITE_MISSION_KEY, JSON.stringify(a.mission)))) showToast(suiteFill(t('ev.kept'), [a.mission.titre]));
}
/* La mise de côté d'avant un remplacement, comme suiteAskReplace : rend { undo, sig }, ou null quand la fenêtre a été fermée pendant l'attente ou que rien ne peut être gardé (rien n'a changé) */
async function suiteEvAside(a) {
  suiteFlush();
  const prev = suitePrevEntry('replaced');
  let undo = null;
  if (prev) {
    undo = await suitePrevSave(prev);
    if (SUITE.evq !== a) { if (undo) suitePrevUndo(undo); return null; }
    if (!undo) { suiteWinClose(); showToast(t('prev.fail'), { type: 'err' }); return null; }
  }
  return { undo: undo, sig: undo ? suiteContentSig(prev.keys) : null };
}
/* « Commencer un travail neuf » : le travail en place est gardé, puis un seul suiteDo (le contenu vidé, les presets d'avant reportés, le titre, le théâtre, le rattachement) ; le .miz ouvert dans HQ reste */
async function suiteEvqNew() {
  const a = SUITE.evq;
  if (!a || a.busy) return;
  a.busy = true;
  suiteEvqPaint();
  const pre = await suiteEvAside(a);
  if (!pre) return;
  suiteWinClose();
  const theatre = suiteEvTheatre(a.ctx), next = {};
  SUITE_CONTENT_KEYS.forEach(k => { next[k] = null; });
  const carried = suiteCarryMine(null);
  if (typeof carried === 'string') next.fc_state_v1 = carried;
  Object.assign(next, suiteEvKeys(a.mission, theatre));
  if (!suiteDo(next, Object.keys(next), SUITE_DROP, suiteEvDone(a.mission, theatre), true, 'replaced', pre) && pre.undo) suitePrevUndo(pre.undo);
}
/* « Reprendre mon travail partagé » : le dépôt est lu (mêmes refus que le lien d'un partage ; la fenêtre reste), puis le chemin de « Remplacer mon travail », le rattachement posé dans les clés du fichier avant l'ouverture */
async function suiteEvqMine() {
  const a = SUITE.evq;
  if (!a || a.busy || !a.mine) return;
  a.busy = true;
  suiteEvqPaint();
  const fail = msg => {
    if (SUITE.evq !== a) return;       /* fermée pendant l'attente : rien */
    a.busy = false;
    suiteEvqPaint();
    document.getElementById('mp-evq-mine').focus({ preventScroll: true });
    showToast(msg, { type: 'err' });
  };
  let r = null, text = '';
  try {
    r = await fetch('/api/depots/' + encodeURIComponent(a.mine.id), { credentials: 'same-origin' });
    if (r.status === 200) text = await r.text();
  } catch (e) { fail(suiteShareNet(null)); return; }
  if (SUITE.evq !== a) return;
  if (r.status !== 200) { fail(r.status === 401 ? t('share.err.auth') : r.status === 403 ? t('share.open.denied') : r.status === 404 ? t('share.open.gone') : suiteShareNet(r.status)); return; }
  const p = suiteParseWork(text);
  if (p.err) { fail(t(p.err)); return; }
  const pre = await suiteEvAside(a);
  if (!pre) return;
  suiteWinClose();
  const libs = suiteLibsOnly(p.fk);       /* des bibliothèques seules s'ajoutent et gardent le travail : le rattachement s'écrit à part */
  if (!libs) { p.o.keys[SUITE_MISSION_KEY] = JSON.stringify(a.mission); text = JSON.stringify(p.o); }
  const ok = await suiteOpenText(text, t('share.name'), pre);
  if (!ok && pre.undo) suitePrevUndo(pre.undo);
  else if (ok && libs) suiteEvQuiet(() => localStorage.setItem(SUITE_MISSION_KEY, JSON.stringify(a.mission)));
}
/* La croix de l'étiquette. Un travail en cours : la clé est retirée, rien d'autre. Aucun : le titre posé par l'arrivée part avec le rattachement (le briefing est à l'octet celui que l'arrivée a écrit), par un seul suiteDo ;
   le théâtre reste, et l'indicateur de sauvegarde garde son état */
function suiteEvDetach() {
  if (!suiteMission()) return;
  const off = suiteFill(t('ev.off'), [document.querySelector('#mp-ev b').textContent]);
  suiteFlush();
  if (suiteHasWork(suiteRead())) {
    if (!suiteEvQuiet(() => localStorage.removeItem(SUITE_MISSION_KEY))) return;
    showToast(off);
  } else {
    const next = { mp_mission_v1: null }, st = suiteSaveState();
    if (suiteGet(SUITE_BRIEFING_KEY) !== null) next.briefing_state_v2 = null;
    if (st === 'vide') suiteRefForget();
    if (!suiteDo(next, Object.keys(next), SUITE_DROP, off, st === 's')) return;
    if (st !== 's') suiteSaveSoon();
  }
  const l = document.getElementById('landing');
  if (l) { if (!l.hasAttribute('tabindex')) l.setAttribute('tabindex', '-1'); l.focus({ preventScroll: true }); }
}
/* Les inscrits, comptés : présents puis peut-être ; un compte nul n'est pas dit */
function suiteEvPeople(ctx) {
  const list = Array.isArray(ctx.inscrits) ? ctx.inscrits : [], count = state => list.filter(x => suiteIsObj(x) && x.etat === state).length;
  const p = count('present'), m = count('maybe'), out = [];
  if (p) out.push(p === 1 ? t('ev.p1') : suiteFill(t('ev.p'), [String(p)]));
  if (m) out.push(suiteFill(t('ev.m'), [String(m)]));
  return out.length ? out : [t('ev.none')];
}
/* L'étiquette de l'accueil, repeinte avec la trame : le titre, le moment, les inscrits, l'écart de théâtre. Elle n'écrit dans le DOM que ce qui change. */
function suiteEvPaint() {
  const box = document.getElementById('mp-ev');
  if (!box) return;
  const m = SUITE.rr ? suiteMissionRead(trameRaw(SUITE_MISSION_KEY)) : null;
  trameSet(box, 'hidden', !m);
  if (!m) return;
  const r = suiteEvEntry(m.event_id, m.occ_date).res, ctx = r && r.ctx;
  const title = ctx ? ctx.titre : suiteSpaces(m.titre), when = suiteShareWhen(Date.parse(ctx ? ctx.debut : m.debut));
  const more = ctx ? suiteEvPeople(ctx) : (r && r.err === 'gone' ? [t('ev.gone')] : []);
  const b = box.querySelector('b'), line = box.querySelector('.ev-l'), w = box.querySelector('.ev-w'), sig = JSON.stringify([when, more]);
  trameSet(b, 'textContent', title);
  trameAttr(b, 'title', title);
  if (line.getAttribute('data-sig') !== sig) {
    line.setAttribute('data-sig', sig);
    line.textContent = '';
    const add = text => { const i = document.createElement('i'); i.textContent = text; line.appendChild(i); };
    add(when);
    more.forEach((x, i) => { line.appendChild(document.createTextNode(i ? ' ' : ' — ')); add(x + (i < more.length - 1 ? ',' : '')); });
  }
  let warn = '';
  if (ctx) {
    const th = suiteEvTheatre(ctx), mine = suiteTheatreIn(trameRaw('mp_theatre_v1'));
    if (th && suiteKnownTh(mine) && th !== mine && suiteHasWork(suiteRead())) warn = suiteFill(t('ev.th'), [suiteThName(mine), suiteThName(th)]);
  }
  trameSet(w, 'textContent', warn);
  trameSet(w, 'hidden', warn === '');
}

/* ---- le calme du stockage ---- */
function suiteSettled() {
  return new Promise(res => {
    const t0 = Date.now(), vals = SUITE_KEYS.map(suiteGet);
    let last = t0, calm = 0, tm = 0;
    const onSt = e => { if (e.key === null || SUITE_KEYS.indexOf(e.key) >= 0) last = Date.now(); };
    window.addEventListener('storage', onSt);
    const tick = () => {
      const now = Date.now();
      SUITE_KEYS.forEach((k, i) => { const v = suiteGet(k); if (v !== vals[i]) { vals[i] = v; last = now; } });
      calm = now - last >= SUITE_CALM_MS ? calm + 1 : 0;
      if (calm >= 2 || now - t0 >= SUITE_CALM_MAX_MS) { window.removeEventListener('storage', onSt); res(); return; }
      tm = setTimeout(tick, SUITE_CALM_STEP_MS);
    };
    tm = setTimeout(tick, SUITE_CALM_STEP_MS);
  });
}

/* ---- remplacer le travail : on fait, on garde l'ancien, un toast « Restaurer » 12 s, jamais de question ---- */
/* b. les iframes des outils retirés (les cinq par défaut, ceux d'un groupe pour un exemple) partent (leurs écritures en attente d'abord, par MP_FLUSH puis à pagehide) ; c. les clés de la portée (toutes par défaut) sont photographiées ;
   d. elles sont écrites (celles qui manquent sont retirées ; un stockage plein remet la photographie à l'octet) ; e. si l'on était dans l'un de ces outils, il est rouvert, iframe neuve. Rend { ok, snap }. */
function suiteReplace(next, tools, keys, give) {
  const was = activeModule, drop = tools || SUITE_DROP, ks = keys || SUITE_KEYS, mem = {};
  drop.forEach(id => {
    const f = iframes[id];
    if (!f) return;
    suiteFlush(id);
    /* l'image source d'un outil qui la garde hors du stockage (le Recon Station) : prise en mémoire avant le retrait, pour « Restaurer » */
    try { const w = f.contentWindow; if (w && typeof w.MP_IMG_TAKE === 'function') { const m = w.MP_IMG_TAKE(); if (m) mem[id] = m; } }
    catch (e) { console.warn('[M·P] image de ' + id + ' : ' + e); }
    f.remove();
    delete iframes[id];
    delete barSync[id];
  });
  if (give) Object.keys(give).forEach(id => { SUITE.give[id] = give[id]; });       /* rendue à l'outil rouvert, à son « load » (suiteOnLoad) */
  const snap = suiteRead(ks);
  const ok = suiteWriteAll(next, ks);
  if (!ok) { suiteWriteAll(snap, ks); suiteWriteAll(snap, ks); }
  if (was && drop.indexOf(was) >= 0) openModule(was);
  trameOpenReset(ks);       /* le travail ouvert fait foi : les marques à la main des étapes qui se déduisent tombent */
  trameRefresh();       /* les étapes faites suivent le travail remplacé (ouverture, exemple, « Restaurer ») */
  return { ok: ok, snap: snap, mem: mem };
}
/* La restauration en attente, si son toast est encore à l'écran */
function suiteLive() {
  const toastEl = document.getElementById('toast');
  return SUITE.restore && SUITE.toastN === showToast._n && toastEl && toastEl.classList.contains('show') ? SUITE.restore : null;
}
/* Le remplacement du travail, de l'exemple d'un groupe ou d'un fichier, sans question : { keys, tools } sa portée, next la table des clés de cette portée.
   Une seule restauration en attente : tant que le toast « Restaurer » d'un premier remplacement est à l'écran, la photographie reste celle d'avant le premier (comme replaceWithRestore) ;
   la portée de « Restaurer » devient l'union des deux (toutes les clés et les cinq outils si l'un est un fichier). Rend la restauration, ou null si l'écriture a échoué.
   cause ('replaced' ou 'cleared', facultative) : le geste garde le travail d'avant (suitePrevEntry), sans attente et sans bruit ; sans elle (un exemple, des bibliothèques, un ajout qui ne remplace rien), rien n'est gardé.
   cause 'added' : un ajout qui ne remplace rien ; 'back' : « Revenir ». pre (facultatif) : { undo, sig }, la mise de côté déjà faite par une fenêtre (« Remplacer », « Revenir ») : une seule par geste.
   La restauration retient, pour toute la suite des gestes sous le même toast : kept (la signature du travail que la suite a gardé, ou null), moved (le travail en place a bougé depuis le dernier remplacement : une saisie, un ajout),
   back (ce geste est « Revenir »), written (la signature du contenu écrit), undo (de quoi remettre l'entrée d'avant, suitePrevSave). */
function suiteDo(next, keys, tools, toast, file, cause, pre) {
  const keep = suiteLive(), replaces = cause === 'replaced' || cause === 'cleared';
  if (!pre) suiteFlush();
  const moved = !!keep && (keep.moved || !suiteUnmoved(keep, suiteRead(SUITE_PREV_KEYS)));       /* avant ce geste */
  const after = suiteAfter(next, keys);
  const prev = replaces && !pre ? suitePrevEntry(cause, after) : null;
  const res = suiteReplace(next, tools, keys);
  if (!res.ok) { showToast(t('work.err.full'), { type: 'err' }); return null; }
  const saved = pre ? pre.undo : (prev ? suitePrevSave(prev) : null);
  const before = keep ? keep.kept : null, kept = !saved ? before : (pre ? pre.sig : suiteContentSig(prev.keys));
  const r = { snap: res.snap, keys: keys.slice(), tools: tools.slice(), ref: null, pending: null, n: 0, mem: res.mem, file: !!file, at: Date.now(), kept: kept, moved: cause === 'added' || (!replaces && cause !== 'back' && moved), back: cause === 'back', written: suiteContentSig(after), undo: saved };       /* file : l'ouverture d'un fichier de travail (la référence de l'indicateur de sauvegarde suit sa prise) */
  if (prev) saved.then(u => { if (!u) r.kept = before; });
  if (keep && keep.undo) r.undo = saved ? Promise.all([keep.undo, saved]).then(v => v[0] || v[1]) : keep.undo;       /* « Restaurer » défait toute la suite des gestes : l'entrée d'avant le premier */
  if (keep) {
    SUITE_KEYS.forEach(k => { if (keep.keys.indexOf(k) >= 0 && r.keys.indexOf(k) < 0) r.keys.push(k); });
    tools = SUITE_DROP.filter(id => keep.tools.indexOf(id) >= 0 || r.tools.indexOf(id) >= 0);
    r.tools = tools;
    keep.keys.forEach(k => { r.snap[k] = keep.snap[k]; });
    r.mem = Object.assign({}, res.mem, keep.mem);       /* la photographie reste celle d'avant le premier remplacement : ses images aussi */
  }
  SUITE.restore = r;
  /* la référence de « Restaurer » : le stockage relu une fois les outils rouverts calmes */
  suiteTake(r);
  showToast(toast + ' ·', { action: { label: t('ui.restore'), fn: () => suiteRestore(r) }, ms: 12000 });
  SUITE.toastN = showToast._n;
  return r;
}
/* La référence de « Restaurer » : prise après le calme, compté à partir de l'appel ; une prise plus récente remplace la précédente (r.n). r.pending est vrai tant qu'une prise est en cours. */
function suiteTake(r) {
  const n = ++r.n;
  r.pending = suiteSettled().then(() => { if (r.n === n) { r.ref = suiteRead(); r.pending = null; if (r.file && SUITE.restore === r) suiteRefTake(suiteKeysOf(r.ref), r.at); } });
}
/* Au « load » de l'iframe d'un des outils de la restauration en attente (rouverte par l'ouverture ou ouverte ensuite) : ses écritures de démarrage différées partent tout de suite (MP_FLUSH), puis la référence est reprise,
   calme compté depuis ce load. Un outil d'un autre groupe ne touche aucune clé de la portée : il ne reprend rien. */
function suiteOnLoad(id) {
  suiteSavePushTool(id);
  const gm = SUITE.give[id];
  if (gm) {
    delete SUITE.give[id];
    try { const w = iframes[id] && iframes[id].contentWindow; if (w && typeof w.MP_IMG_GIVE === 'function') w.MP_IMG_GIVE(gm); }
    catch (e) { console.warn('[M·P] image de ' + id + ' : ' + e); }
  }
  const r = suiteLive();
  if (!r || r.tools.indexOf(id) < 0) return;
  suiteFlush(id);
  r.ref = null;
  suiteTake(r);
}
/* Un fichier qui ne porte que des bibliothèques (aucune clé de SUITE_KEYS hors de SUITE_LIBS) ajoute et garde le travail : la portée est celle des seules bibliothèques que la fusion change, les outils retirés et rouverts sont ceux de ces clés (SUITE_KEY_TOOL),
   le champ « kneeboard » est ignoré, l'indicateur de sauvegarde ne prend pas ce fichier pour le travail (file = false). Rien à ajouter : le même toast, sans « Restaurer », et rien n'est retiré ni rouvert. */
function suiteOpenLibs(fk, name) {
  const keys = SUITE_LIBS.filter(k => typeof fk[k] === 'string' && SUITE_LIB_MERGE[k](suiteGet(k), fk[k]) !== suiteGet(k)), next = {};
  const msg = suiteOpenMsg(t('work.libs').replace('{0}', () => String(name || '')), suiteBadNames(fk), suiteBadLibs(fk));
  if (!keys.length) { showToast(msg); return true; }
  keys.forEach(k => { next[k] = SUITE_LIB_MERGE[k](suiteGet(k), fk[k]); });
  return !!suiteDo(next, keys, SUITE_DROP.filter(id => keys.some(k => SUITE_KEY_TOOL[k] === id)), msg, false);
}
/* L'ouverture du travail entier : `failed` est le nombre d'images du fichier que suiteKbWrite n'a pas pu écrire (le toast le dit) */
function suiteOpenWork(fk, name, failed, pre, recv) {
  /* Les réglages que le fichier ne porte pas restent au stockage : ils sortent de la portée (ni écrits, ni retirés) ; les autres clés absentes sont retirées */
  /* Une bibliothèque (SUITE_LIBS) que le fichier ne porte pas sort de la portée comme un réglage ; celle qu'il porte est écrite fusionnée à la vôtre (SUITE_LIB_MERGE), et sort de la portée si rien ne change au stockage */
  const keys = SUITE_KEYS.filter(k => {
    if (SUITE_LIBS.indexOf(k) >= 0) return typeof fk[k] === 'string' && SUITE_LIB_MERGE[k](suiteGet(k), fk[k]) !== suiteGet(k);
    return typeof fk[k] === 'string' || SUITE_SETTINGS.indexOf(k) < 0;
  }), next = {};
  keys.forEach(k => { next[k] = SUITE_LIBS.indexOf(k) >= 0 ? SUITE_LIB_MERGE[k](suiteGet(k), fk[k]) : (typeof fk[k] === 'string' ? fk[k] : null); });
  const carried = suiteCarryMine(next.fc_state_v1);
  if (typeof carried === 'string') next.fc_state_v1 = carried;
  const kbFail = failed > 0 ? ' — ' + (failed === 1 ? t('work.kb.fail.one') : t('work.kb.fail').replace('{0}', String(failed))) : '';
  const done = !!suiteDo(next, keys, SUITE_DROP, suiteOpenMsg(t('work.opened').replace('{0}', () => String(name || '')), suiteBadNames(fk), suiteBadLibs(fk)) + kbFail, !recv, 'replaced', pre);
  if (done && recv) { suiteRefForget(); suiteSaveSoon(); openModule(recv); }       /* reçu d'une page, il n'est dans aucun fichier : « pas encore sauvegardé » */
  return done;
}
/* async : sans image utile dans le fichier, aucune attente, tout se fait dans le tour de l'appel ; avec des images (ouverture du travail entier seulement), le ménage du démarrage (SUITE.kbClean) finit d'abord, puis les images s'écrivent,
   puis le travail s'ouvre. Rend une promesse de vrai (ouvert) ou de faux (refusé). */
/* Le fichier lu : { o, fk } (fk : ses clés, suiteFileKeys), ou { err } : la clé du message du refus */
function suiteParseWork(text) {
  let o;
  try { o = JSON.parse(text); } catch (e) { console.warn('[M·P] fichier de travail : JSON illisible', e); return { err: 'work.err.json' }; }
  if (!suiteIsObj(o) || o.format !== SUITE_FORMAT || !suiteIsObj(o.keys) || Object.keys(o.keys).some(k => typeof o.keys[k] !== 'string')) return { err: 'work.err.format' };
  const fk = suiteFileKeys(o.keys);
  if (!SUITE_KEYS.some(k => typeof fk[k] === 'string')) return { err: 'work.err.empty' };
  return { o: o, fk: fk };
}
/* Un fichier qui ne porte que des bibliothèques */
function suiteLibsOnly(fk) { return !SUITE_KEYS.some(k => SUITE_LIBS.indexOf(k) < 0 && typeof fk[k] === 'string'); }
window.MP_WORK_OPEN_TEXT = function (text, name) { return suiteOpenText(text, name); };
/* pre : la mise de côté déjà faite par « Remplacer mon travail » (voir suiteDo) */
async function suiteOpenText(text, name, pre, recv) {
  const p = suiteParseWork(text);
  if (p.err) { showToast(t(p.err), { type: 'err' }); return false; }
  const o = p.o, fk = p.fk;
  if (suiteLibsOnly(fk)) return suiteOpenLibs(fk, name);
  const imgs = suiteKbIncoming(o.kneeboard, fk.flight_set_v1);
  let failed = 0;
  if (imgs.length) {
    if (SUITE.kbClean) { try { await SUITE.kbClean; } catch (e) { /* le ménage n'a rien à dire */ } }
    failed = await suiteKbWrite(imgs);
  }
  return suiteOpenWork(fk, name, failed, pre, recv);
}
/* L'exemple d'un groupe : les clés du groupe prennent la valeur de l'exemple de la langue du shell (ou sont retirées si l'exemple ne les porte pas), les outils du groupe seuls sont rouverts ;
   les autres outils gardent leur iframe et leurs clés. */
window.MP_WORK_EXAMPLE = function (g) {
  const grp = SUITE_GROUPS[g];
  if (!grp) { console.warn('[M·P] exemple : groupe inconnu ' + g); return false; }
  if (typeof adoptStoredLang === 'function') adoptStoredLang();       /* la langue se lit au clic : le drapeau d'un outil n'est relu par le shell qu'à l'ouverture d'un outil */
  const ex = SUITE_EXAMPLES[CURRENT_LANG === 'en' ? 'en' : 'fr'], next = {};
  grp.keys.forEach(k => { next[k] = typeof ex.keys[k] === 'string' ? ex.keys[k] : null; });
  if (grp.keys.indexOf('fc_state_v1') >= 0) { const carried = suiteCarryMine(next.fc_state_v1); if (typeof carried === 'string') next.fc_state_v1 = carried; }
  const r = !!suiteDo(next, grp.keys, grp.tools, t('work.example.' + g));
  suiteSaveSoon();
  return r;
};
function suitePickFile() {
  const inp = document.createElement('input');
  inp.type = 'file';
  inp.accept = '.json,application/json';
  inp.addEventListener('change', () => {
    const f = inp.files && inp.files[0];
    if (!f) return;
    const rd = new FileReader();
    rd.onload = () => suiteOpenUser(String(rd.result), f.name, false);
    rd.onerror = () => showToast(t('work.err.json'), { type: 'err' });
    rd.readAsText(f);
  });
  inp.click();
}
/* « Ouvrir… » : la fenêtre « Ouvrir un travail » s'il y a un travail d'avant qui n'est pas celui en place ; sinon le sélecteur de fichier, tout de suite (tout reste dans le geste du clic) */
window.MP_WORK_OPEN = function () {
  if (suiteWinTop()) return;
  const info = suitePrevInfo();
  if (info) {
    suiteFlush();
    if (info.sig !== suiteContentSig(suiteRead(SUITE_PREV_KEYS))) { suitePrevOpen(info); return; }
  }
  suitePickFile();
};
/* Lot « shell-tout-effacer » : « Tout effacer » de la barre de l'accueil = ouvrir un travail vide, par le chemin de l'ouverture (suiteDo : photographie, toast « Restaurer », trame, indicateur de sauvegarde).
   La portée : les clés de contenu de SUITE_KEYS, ni SUITE_LIBS, ni SUITE_SETTINGS, ni le théâtre (mp_theatre_v1) ; trame_mc_v1 et trame_fl_v1 en sont (leurs marques partent). fc_state_v1 reporte ses presets d'un état d'avant (suiteCarryMine).
   Le .miz ouvert est fermé par HQ (MP_HQ.clear, même geste que « Effacer » d'HQ) et mission_snapshot_v1 s'en va avec lui : « Restaurer » rend le travail, pas le .miz. Hors du travail rien d'autre ne bouge : la langue, le thème. */
function suiteClearAll() {
  const keys = SUITE_CONTENT_KEYS.concat([SUITE_MISSION_KEY]), next = {};
  keys.forEach(k => { next[k] = null; });
  const carried = suiteCarryMine(null);
  if (typeof carried === 'string') next.fc_state_v1 = carried;
  const r = !!suiteDo(next, keys, SUITE_DROP, t('wc.toast'), true, 'cleared');
  const hq = mizHq();
  if (hq && mizName() !== '') { try { hq.MP_HQ.clear(); } catch (e) { /* HQ garde sa mission */ } mizSync(); }
  suiteSaveSoon();
  return r;
}
/* La question : le shell n'a pas askConfirm (le script de ui_block n'y entre pas) ; cette fenêtre prend la feuille .ui-modal et les identifiants ui-confirm* que la navigation (navTopEl) reconnaît. Rend une promesse de vrai (le verbe) ou de faux. */
function suiteClearAsk() {
  const m = document.getElementById('ui-confirm'), opener = document.activeElement, nm = mizName(), mz = document.getElementById('ui-confirm-miz');
  if (SUITE.cf) SUITE.cf(false);
  if (mz) {
    const w = mizHq(), n = nm !== '' && w ? Number(w.MP_HQ.dirty()) || 0 : 0;
    mz.textContent = nm === '' ? '' : t('wc.miz').replace('{0}', nm) + (n > 0 ? ' ' + (n === 1 ? t('wc.miz.dirty.one') : t('wc.miz.dirty.many').replace('{0}', String(n))) : '');
    mz.hidden = nm === '';
  }
  return new Promise(resolve => {
    SUITE.cfAt = performance.now();
    SUITE.cf = v => {
      SUITE.cf = null; m.hidden = true;
      if (opener && opener.focus && opener.isConnected && !opener.disabled) { try { opener.focus({ preventScroll: true }); } catch (e) { /* rien */ } }
      resolve(!!v);
    };
    m.hidden = false;
    document.getElementById('ui-confirm-cancel').focus({ preventScroll: true });
  });
}
async function suiteClearGo() {
  if (SUITE.busy || SUITE.cf) return;
  const hq = mizHq();
  if (MIZ.busy || (hq && hq.MP_HQ.busy())) { showToast(t('miz.busy')); return; }
  if (!(await suiteClearAsk())) return;
  suiteClearAll();
}
function suiteClearBind() {
  const end = v => { if (SUITE.cf) SUITE.cf(v); };
  document.getElementById('ui-confirm-close').addEventListener('click', () => end(false));
  document.getElementById('ui-confirm-cancel').addEventListener('click', () => end(false));
  document.getElementById('ui-confirm-ok').addEventListener('click', () => end(true));
  document.getElementById('ui-confirm-backdrop').addEventListener('click', e => { if (e.detail >= 2 && performance.now() - SUITE.cfAt < 400) return; end(false); });
  window.addEventListener('keydown', e => {
    const m = document.getElementById('ui-confirm');
    if (!m || m.hidden || e.defaultPrevented) return;
    if (e.key === 'Escape') { e.preventDefault(); end(false); }
    else if (e.key === 'Tab') {
      const els = Array.prototype.filter.call(m.querySelectorAll('button'), x => !x.disabled && x.getClientRects().length > 0), a = document.activeElement;
      if (!els.length) return;
      if (e.shiftKey && (a === els[0] || !m.contains(a))) { e.preventDefault(); els[els.length - 1].focus(); }
      else if (!e.shiftKey && (a === els[els.length - 1] || !m.contains(a))) { e.preventDefault(); els[0].focus(); }
    }
  }, true);
}
/* « Restaurer » : refusé si une clé a changé depuis la référence (une saisie, un autre geste) ; sinon la photographie revient, par le même chemin que l'ouverture, sans nouveau « Restaurer » */
async function suiteRestore(r) {
  if (SUITE.restore !== r) return;
  while (r.pending) { await r.pending; if (SUITE.restore !== r) return; }
  const now = suiteRead(r.keys);
  if (r.keys.some(k => now[k] !== r.ref[k])) { SUITE.restore = null; showToast(t('ui.restore.refused'), { type: 'err' }); return; }
  SUITE.restore = null;
  const back = suiteRead(SUITE_PREV_KEYS);       /* le travail que la restauration rend */
  SUITE_PREV_KEYS.forEach(k => { if (r.keys.indexOf(k) >= 0) back[k] = r.snap[k]; });
  if (!suiteReplace(r.snap, r.tools, r.keys, r.mem).ok) showToast(t('work.err.full'), { type: 'err' });
  else if (r.undo) suitePrevUnkeep(r.undo, suiteContentSig(back));
  suiteSaveSoon();
}

/* ---- ouvrir sans perdre : le travail d'avant ----
   Le dernier travail remplacé ou effacé, gardé dans une base du navigateur à lui (jamais celle du kneeboard), une seule entrée : { keys (le contenu et le théâtre, à l'octet), at, cause, ref (la référence de l'indicateur de sauvegarde) }.
   La clé mp_work_prev_v1, hors du fichier de travail, la décrit : { v, at, cause, op, n, sig, kb } ; elle ne s'écrit qu'une fois l'entrée écrite ; suiteKbClean garde les images qu'elle cite (kb). */
const SUITE_PREV_KEY = 'mp_work_prev_v1', SUITE_PREV_DB = 'mp_work_prev_v1', SUITE_PREV_STORE = 'work';
const SUITE_PREV_KEYS = SUITE_CONTENT_KEYS.concat(['mp_theatre_v1', SUITE_MISSION_KEY]);
SUITE.prevQ = Promise.resolve();       /* les écritures passent une à une */
SUITE.prevSoon = null;                 /* la signature de l'entrée en cours d'écriture */

function suiteIsObj(v) { return !!v && typeof v === 'object' && !Array.isArray(v); }
function suiteJson(text) { if (typeof text !== 'string') return null; try { return JSON.parse(text); } catch (e) { return null; } }
/* Il y a un travail : une clé du contenu existe et n'est pas vide par son contenu (map : clé → texte ou null) */
function suiteHasWork(map) { return SUITE_CONTENT_KEYS.some(k => typeof map[k] === 'string' && !suiteKeyEmptyText(k, map[k], map[SUITE_MISSION_KEY])); }
function suiteContentOf(map) { const o = {}; SUITE_CONTENT_KEYS.forEach(k => { o[k] = map[k]; }); return suiteKeysOf(o); }
function suiteContentSig(map) { return suiteSig(suiteContentOf(map)); }
/* Le travail tel qu'il sera une fois `next` écrit sur les clés `keys` */
function suiteAfter(next, keys) {
  const map = suiteRead(SUITE_PREV_KEYS);
  keys.forEach(k => { map[k] = next[k]; });
  return map;
}
/* La signature de l'entrée : celle qui s'écrit, sinon celle que dit la petite clé */
function suitePrevSigNow() { const i = suitePrevInfo(); return SUITE.prevSoon !== null ? SUITE.prevSoon : (i ? i.sig : null); }
/* Le travail en place (now) n'a pas bougé depuis le dernier geste : son contenu est celui qui a été écrit ou celui de la référence de « Restaurer » (prise encore en cours : tenu pour inchangé) */
function suiteUnmoved(keep, now) {
  if (keep.pending) return true;
  const sig = suiteContentSig(now);
  return sig === keep.written || (!!keep.ref && sig === suiteContentSig(keep.ref));
}
/* La seule exception, pendant le toast « Restaurer » (keep) : le geste précédent n'était pas « Revenir », un geste de la suite a réellement gardé un travail qui est toujours l'entrée, et le travail en place n'a pas bougé.
   Le travail en place n'est alors pas gardé, et celui d'avant le reste. */
function suitePrevHeld(keep, now) {
  return !!keep && !keep.back && !keep.moved && !!keep.kept && keep.kept === suitePrevSigNow() && suiteUnmoved(keep, now);
}
/* Ce qui est à garder avant un remplacement : le travail en place, sauf le cas de suitePrevHeld. after : le travail après le geste ; echange : « Revenir », qui garde toujours.
   null : rien à garder (le cas ci-dessus, pas de travail, ou le geste ne change rien au contenu). */
function suitePrevEntry(cause, after, echange) {
  const now = suiteRead(SUITE_PREV_KEYS);
  if (!echange && suitePrevHeld(suiteLive(), now)) return null;
  if (!suiteHasWork(now) || (after && suiteContentSig(now) === suiteContentSig(after))) return null;
  const keys = {};
  SUITE_PREV_KEYS.forEach(k => { if (typeof now[k] === 'string') keys[k] = now[k]; });
  return { keys: keys, at: Date.now(), cause: cause, ref: suiteRefRead() };
}
/* La base : run(magasin, rendre) dans une transaction ; rend une promesse de la valeur rendue, ou undefined si quoi que ce soit échoue (jamais de rejet) */
function suitePrevTx(mode, run) {
  return new Promise(res => {
    if (typeof indexedDB === 'undefined') { res(undefined); return; }
    let rq;
    try { rq = indexedDB.open(SUITE_PREV_DB, 1); } catch (e) { res(undefined); return; }
    rq.onupgradeneeded = () => { try { if (!rq.result.objectStoreNames.contains(SUITE_PREV_STORE)) rq.result.createObjectStore(SUITE_PREV_STORE); } catch (e) { try { rq.transaction.abort(); } catch (err) { /* déjà close */ } } };
    rq.onerror = e => { if (e && e.preventDefault) e.preventDefault(); res(undefined); };
    rq.onblocked = () => res(undefined);
    rq.onsuccess = () => {
      const db = rq.result;
      db.onversionchange = () => { try { db.close(); } catch (e) { /* déjà close */ } };
      try {
        let out;
        const tx = db.transaction(SUITE_PREV_STORE, mode);
        run(tx.objectStore(SUITE_PREV_STORE), v => { out = v; });
        tx.oncomplete = () => { db.close(); res(out); };
        tx.onerror = tx.onabort = () => { try { db.close(); } catch (e) { /* déjà close */ } res(undefined); };
      } catch (e) { try { db.close(); } catch (err) { /* déjà close */ } res(undefined); }
    };
  });
}
/* La petite clé, lue : { at, cause, op, n, sig, kb }, ou null */
function suitePrevInfo() {
  const o = suiteJson(suiteGet(SUITE_PREV_KEY));
  return suiteIsObj(o) && typeof o.sig === 'string' && typeof o.at === 'number' && typeof o.cause === 'string' ? o : null;
}
function suitePrevNote(ent) {
  const br = suiteJson(ent.keys.briefing_state_v2), op = br && suiteIsObj(br.meta) && typeof br.meta.operation === 'string' ? br.meta.operation.trim() : '';
  const ids = new Set(), take = list => { if (Array.isArray(list)) list.forEach(f => { if (suiteIsObj(f) && Array.isArray(f.kneeboard)) f.kneeboard.forEach(l => { if (suiteIsObj(l) && typeof l.id === 'string') ids.add(l.id); }); }); };
  const fs = suiteFlightDoc(ent.keys.flight_set_v1), fc = suiteJson(ent.keys.fc_state_v1);
  if (fs) take(fs.flights);
  if (suiteIsObj(fc) && suiteIsObj(fc.state)) take(fc.state.flights);
  const note = { v: 1, at: ent.at, cause: ent.cause, op: op, n: suiteFlightList(fs).length, sig: suiteContentSig(ent.keys), kb: Array.from(ids) };
  try { localStorage.setItem(SUITE_PREV_KEY, JSON.stringify(note)); return true; }
  catch (e) { return false; }
}
/* Remet l'entrée et la petite clé d'avant une écriture : undo = { old (l'entrée, undefined s'il n'y en avait pas), note (le texte de la clé, ou null) } */
async function suitePrevRevert(undo) {
  await suitePrevTx('readwrite', (st, out) => { if (undo.old === undefined) st.delete('prev'); else st.put(undo.old, 'prev'); out(true); });
  if (suiteGet(SUITE_PREV_KEY) === undo.note) return;
  try { if (undo.note === null) localStorage.removeItem(SUITE_PREV_KEY); else localStorage.setItem(SUITE_PREV_KEY, undo.note); }
  catch (e) {
    try { localStorage.removeItem(SUITE_PREV_KEY); localStorage.setItem(SUITE_PREV_KEY, undo.note); } catch (err) { console.warn('[M·P] travail d\'avant : ' + err); }
  }
}
function suitePrevQueue(job) {
  SUITE.prevQ = SUITE.prevQ.then(job).catch(e => { console.warn('[M·P] travail d\'avant : ' + e); return null; });
  return SUITE.prevQ;
}
/* Garde l'entrée, puis écrit la petite clé ; l'entrée d'avant se lit dans la transaction qui écrit la neuve. Rend une promesse : undo (suitePrevRevert) si c'est gardé, sinon null, et rien n'a changé */
function suitePrevSave(ent) {
  const sig = suiteContentSig(ent.keys);
  SUITE.prevSoon = sig;
  const job = suitePrevQueue(async () => {
    const got = await suitePrevTx('readwrite', (st, out) => { const g = st.get('prev'); g.onsuccess = () => { try { st.put(ent, 'prev'); out({ old: g.result }); } catch (e) { st.transaction.abort(); } }; });       /* un put qui lève, dans un gestionnaire, ne doit pas remonter à la page */
    if (!got) return null;
    const undo = { old: got.old, note: suiteGet(SUITE_PREV_KEY) };
    if (suitePrevNote(ent)) return undo;
    await suitePrevRevert(undo);
    return null;
  });
  job.then(() => { if (SUITE.prevSoon === sig) SUITE.prevSoon = null; });
  return job;
}
/* Une mise de côté abandonnée (fenêtre fermée pendant l'attente, travail suivant non écrit) */
function suitePrevUndo(undo) { return suitePrevQueue(() => suitePrevRevert(undo)); }
/* Après « Restaurer » : si le travail rendu (sa signature) est celui qui est gardé, l'entrée redevient celle d'avant le geste ; s'il est autre, elle reste */
function suitePrevUnkeep(saved, sig) {
  return suitePrevQueue(async () => {
    const undo = await saved;
    if (!undo) return;
    const cur = await suitePrevTx('readonly', (st, out) => { const g = st.get('prev'); g.onsuccess = () => out(g.result); });
    if (suiteIsObj(cur) && suiteIsObj(cur.keys) && suiteContentSig(cur.keys) === sig) await suitePrevRevert(undo);
  });
}
/* L'entrée relue et vérifiée, ou null */
async function suitePrevLoad() {
  await SUITE.prevQ;
  const e = await suitePrevTx('readonly', (st, out) => { const g = st.get('prev'); g.onsuccess = () => out(g.result); });
  if (!suiteIsObj(e) || !suiteIsObj(e.keys)) return null;
  const ks = Object.keys(e.keys);
  return ks.length && ks.every(k => SUITE_PREV_KEYS.indexOf(k) >= 0 && typeof e.keys[k] === 'string') ? e : null;
}

/* ---- ouvrir sans perdre : ajouter les vols d'un fichier aux vôtres (calcul : ni stockage, ni écran) ---- */
const SUITE_ADD_KEYS = ['flight_set_v1', 'route_set_v1', 'route_state_v1', 'datacard_state_v1', 'mp_theatre_v1'];
const SUITE_ADD_TOOLS = SUITE_DROP.filter(id => SUITE_GROUPS.fl.tools.indexOf(id) >= 0);
const SUITE_MAX_ROUTES = 12;       /* par théâtre (MAX_ROUTES du Route Planner) */
function suiteFlightDoc(text) {
  const o = suiteJson(text);
  return suiteIsObj(o) && o.format === 'dcs-flight-set-v1' && Array.isArray(o.flights) ? o : null;
}
/* Les vols lus comme gsRead (group_store_block.py) : sans fcId, ou au fcId déjà pris, un vol est écarté */
function suiteFlightList(doc) {
  const seen = new Set(), out = [];
  if (doc) doc.flights.forEach(f => { if (suiteIsObj(f) && typeof f.fcId === 'string' && f.fcId !== '' && !seen.has(f.fcId)) { seen.add(f.fcId); out.push(f); } });
  return out;
}
function suiteNameFold(s) { return typeof s === 'string' ? s.trim().toLowerCase() : ''; }
function suiteTheatreIn(text) { const o = suiteJson(text); return suiteIsObj(o) && typeof o.theatre === 'string' ? o.theatre : ''; }
function suiteLinkRid(f) { return suiteIsObj(f) && suiteIsObj(f.routeLink) && typeof f.routeLink.rid === 'string' ? f.routeLink.rid : ''; }
function suiteRandId(prefix) {
  const abc = 'abcdefghijklmnopqrstuvwxyz0123456789';
  let out = '';
  try { const a = new Uint8Array(48); crypto.getRandomValues(a); for (let i = 0; i < a.length && out.length < 12; i++) if (a[i] < 252) out += abc[a[i] % 36]; } catch (e) { out = ''; }
  while (out.length < 12) out += abc[Math.floor(Math.random() * 36)];
  return prefix + out;
}
function suiteFreshId(prefix, taken) { let id = suiteRandId(prefix); while (taken.has(id)) id = suiteRandId(prefix); return id; }
function suiteStable(v) { return JSON.stringify(v, (k, x) => { if (!suiteIsObj(x)) return x; const o = {}; Object.keys(x).sort().forEach(n => { if (n !== '__proto__') o[n] = x[n]; }); return o; }); }
/* Ce qu'on peut ajouter : cur = { flight_set_v1, fc_state_v1, mp_theatre_v1 } (les vôtres), fk les clés du fichier.
   { flights (du fichier), fileTh, myTh, other (un autre théâtre), can, taken (par vol : un des vôtres porte ce nom) } */
function suiteAddState(cur, fk) {
  const theirs = suiteFlightDoc(fk.flight_set_v1), flights = suiteFlightList(theirs);
  const raw = typeof cur.flight_set_v1 === 'string' ? cur.flight_set_v1 : null, mineDoc = suiteFlightDoc(raw), mine = suiteFlightList(mineDoc), old = suiteJson(cur.fc_state_v1);
  const legacy = raw === null && suiteIsObj(old) && suiteIsObj(old.state) && Array.isArray(old.state.flights) && old.state.flights.length > 0;
  const fileTh = (theirs && typeof theirs.theatre === 'string' ? theirs.theatre : '') || suiteTheatreIn(fk.mp_theatre_v1);
  const myTh = (mine.length && typeof mineDoc.theatre === 'string' ? mineDoc.theatre : '') || suiteTheatreIn(cur.mp_theatre_v1);
  const other = myTh !== '' && fileTh !== '' && myTh !== fileTh;
  const names = new Set(mine.map(f => suiteNameFold(f.name)).filter(n => n !== ''));
  return { flights: flights, fileTh: fileTh, myTh: myTh, other: other, can: flights.length > 0 && !(raw !== null && !mineDoc) && !legacy && !other, taken: flights.map(f => names.has(suiteNameFold(f.name))) };
}
/* Le calcul de l'ajout : cur = les textes des clés SUITE_ADD_KEYS (et fc_state_v1), fk les clés du fichier, picked les rangs cochés.
   { next (les seules clés qui changent), names, replaced (nombre de vos vols remplacés), leftOut (routes non reprises), flightsText (les vols ajoutés, pour leurs images) }, ou null s'il n'y a rien à ajouter. */
function suiteAddPlan(cur, fk, picked) {
  const st = suiteAddState(cur, fk);
  const chosen = st.flights.filter((f, i) => picked.indexOf(i) >= 0);
  if (!st.can || !chosen.length) return null;
  const th = st.myTh || st.fileTh;
  const myDoc = suiteFlightDoc(cur.flight_set_v1) || { format: 'dcs-flight-set-v1', theatre: '', flights: [] };
  const mine = suiteFlightList(myDoc);
  if (!mine.length && th !== '') myDoc.theatre = th;
  /* qui remplace qui : le premier des vôtres de ce nom, pas encore remplacé */
  const gone = new Set();
  const slot = chosen.map(f => {
    const key = suiteNameFold(f.name), old = key === '' ? undefined : mine.find(x => !gone.has(x) && suiteNameFold(x.name) === key);
    if (old) gone.add(old);
    return old ? myDoc.flights.indexOf(old) : -1;
  });
  const goneIds = new Set(Array.from(gone, f => f.fcId));
  const dgRaw = typeof cur.datacard_state_v1 === 'string' ? cur.datacard_state_v1 : null;
  let dg = suiteJson(dgRaw);
  if (!suiteIsObj(dg) || !Array.isArray(dg.cards)) dg = null;
  const dgBad = dgRaw !== null && !dg;
  const myCards = dg ? dg.cards.filter(c => !(suiteIsObj(c) && goneIds.has(c.gsId))) : [];
  /* vos routes ; route_state_v1 fait foi pour la route active : sans jeu, sa route devient la route 1 */
  const rsRaw = typeof cur.route_set_v1 === 'string' ? cur.route_set_v1 : null;
  let rs = suiteJson(rsRaw);
  if (!suiteIsObj(rs) || rs.format !== 'dcs-route-set-v1' || !Array.isArray(rs.routes)) rs = null;
  const rsBad = rsRaw !== null && !rs;       /* un jeu illisible n'est pas touché : les vols gardent leur copie de route */
  let state = suiteJson(cur.route_state_v1);
  if (!suiteIsObj(state) || state.format !== 'dcs-route-v1' || !Array.isArray(state.points)) state = null;
  const refTh = (state && state.theatre) || suiteTheatreIn(cur.mp_theatre_v1) || 'Caucasus';
  const thOf = r => (suiteIsObj(r) && r.theatre) || refTh;
  const routes = rs ? rs.routes.slice() : [];
  const taken = new Set(routes.filter(suiteIsObj).map(r => r.rid).concat(mine.map(suiteLinkRid), myCards.map(c => suiteIsObj(c) ? c.rid : '')));
  let active = rs && Number.isInteger(rs.active) && rs.active >= 0 && rs.active < routes.length ? rs.active : 0;
  if (!routes.length && state && !rsBad) {
    const first = { rid: suiteFreshId('', taken), name: state.name, points: state.points, flight: null, theatre: refTh };
    if (state.missionDate !== undefined) first.missionDate = state.missionDate;
    routes.push(first);
    taken.add(first.rid);
    active = 0;
  }
  const act = routes[active];
  const actView = state || act;
  let free = !!act && suiteRouteEmpty({ name: actView.name, points: actView.points }) && !mine.some(f => suiteLinkRid(f) === act.rid);
  const content = (r, isActive) => { const v = isActive && state ? state : r; return suiteStable([v.name, v.points, v.missionDate || '', thOf(r)]); };
  const fileSet = workRoutes({ format: SUITE_FORMAT, keys: fk }), fileRoutes = fileSet ? fileSet.routes : [];
  const fileRef = suiteTheatreIn(fk.route_state_v1) || st.fileTh || th || 'Caucasus';
  const done = new Map();       /* rid du fichier → rid chez vous, ou null (au-delà de 12) */
  let routesChanged = false, stateChanged = false, leftOut = 0;
  const own = routes.slice();
  const destOf = rid => {
    if (rid === '' || rsBad) return null;
    if (done.has(rid)) return done.get(rid);
    const src = fileRoutes.find(r => suiteIsObj(r) && r.rid === rid && Array.isArray(r.points));
    if (!src) return null;       /* introuvable au fichier : le vol garde sa copie, rien n'est compté */
    const route = Object.assign({}, src, { theatre: src.theatre || fileRef });
    const same = own.find(r => suiteIsObj(r) && r.rid === rid);
    let dest = null;
    if (same && content(same, same === act) === suiteStable([route.name, route.points, route.missionDate || '', route.theatre])) dest = rid;
    else {
      route.rid = taken.has(rid) ? suiteFreshId('', taken) : rid;
      if (free && thOf(act) === route.theatre) {
        routes[active] = route;
        free = false;
        if (state) {
          state.name = route.name; state.points = route.points;
          if (route.missionDate !== undefined) state.missionDate = route.missionDate; else delete state.missionDate;
          stateChanged = true;
        }
        dest = route.rid;
      } else if (routes.filter(r => thOf(r) === route.theatre).length < SUITE_MAX_ROUTES) {
        routes.push(route);
        dest = route.rid;
      } else leftOut++;
      if (dest !== null) { routesChanged = true; taken.add(dest); }
    }
    done.set(rid, dest);
    return dest;
  };
  /* les vols, leurs routes et leurs cartes */
  const ids = new Set(mine.filter(f => !gone.has(f)).map(f => f.fcId).concat(myCards.map(c => suiteIsObj(c) && typeof c.gsId === 'string' ? c.gsId : '')));       /* une carte restée sans son vol garde aussi son identifiant pour elle */
  const theirIds = st.flights.map(f => f.fcId);
  const fileDg = suiteJson(fk.datacard_state_v1), fileCards = suiteIsObj(fileDg) && Array.isArray(fileDg.cards) ? fileDg.cards : [];
  const added = [], cards = [];
  chosen.forEach((src, i) => {
    const f = Object.assign({}, src);
    if (ids.has(f.fcId)) f.fcId = suiteFreshId('f', new Set(Array.from(ids).concat(theirIds)));
    ids.add(f.fcId);
    const rid = destOf(suiteLinkRid(src));
    if (rid !== null) f.routeLink = Object.assign({}, src.routeLink, { rid: rid });
    else delete f.routeLink;
    const card = fileCards.find(c => suiteIsObj(c) && c.gsId === src.fcId);
    if (card) {
      const k = Object.assign({}, card, { gsId: f.fcId });
      if ('rid' in k) { if (rid !== null) k.rid = rid; else delete k.rid; }
      cards.push(k);
    }
    added.push(f);
    if (slot[i] >= 0) myDoc.flights[slot[i]] = f; else myDoc.flights.push(f);
  });
  const out = {}, put = (k, v) => { if (v !== cur[k]) out[k] = v; };
  put('flight_set_v1', JSON.stringify(myDoc));
  if (routesChanged) put('route_set_v1', JSON.stringify(rs ? Object.assign({}, rs, { active: active, routes: routes }) : { format: 'dcs-route-set-v1', active: active, routes: routes }));
  if (stateChanged) put('route_state_v1', JSON.stringify(state));
  if (!dgBad && (cards.length || (dg && myCards.length !== dg.cards.length))) {
    let doc = dg;
    if (!doc) {
      doc = { format: 'dcs-datacard-v1', cards: [] };
      if (fileDg.mode !== undefined) doc.mode = fileDg.mode;
      if (fileDg.theatre !== undefined) doc.theatre = fileDg.theatre;
    }
    doc.cards = myCards.concat(cards);
    put('datacard_state_v1', JSON.stringify(doc));
  }
  if (suiteTheatreIn(cur.mp_theatre_v1) === '' && th !== '') put('mp_theatre_v1', JSON.stringify({ theatre: th }));
  return { next: out, names: added.map(f => (typeof f.name === 'string' ? f.name.trim() : '')), replaced: gone.size, leftOut: leftOut, flightsText: JSON.stringify({ format: 'dcs-flight-set-v1', flights: added }) };
}

/* ---- ouvrir sans perdre : les deux fenêtres ---- */
const SUITE_WINS = ['mp-ask-modal', 'mp-prev-modal', 'mp-evq-modal'];
SUITE.ask = null;       /* la question ouverte : { text, name, link, kb, fk, picked, busy } */
SUITE.prevWin = null;   /* la fenêtre « Ouvrir un travail » ouverte : { info, busy } */
SUITE.winAt = 0;
SUITE.winFrom = null;
function suiteWinTop() { return SUITE_WINS.map(id => document.getElementById(id)).find(m => m && !m.hidden) || null; }
function suiteWinShow(id) {
  SUITE.winFrom = suiteFrom();
  SUITE.winAt = performance.now();
  document.getElementById(id).hidden = false;
  document.getElementById(id.replace('-modal', '-cancel')).focus({ preventScroll: true });
}
/* Annuler, ✕, Échap, le fond, le retour du téléphone : rien n'est écrit */
function suiteWinClose() {
  const m = suiteWinTop();
  SUITE.ask = null;
  SUITE.prevWin = null;
  SUITE.evq = null;
  if (!m) return;
  m.hidden = true;
  const f = SUITE.winFrom;
  SUITE.winFrom = null;
  try {
    if (f && f.win) { f.win.focus(); if (f.el && f.el.isConnected && f.el.focus) f.el.focus({ preventScroll: true }); }
    else if (f && f.el && f.el.isConnected && f.el.focus && f.el !== document.body && !f.el.disabled) f.el.focus({ preventScroll: true });
    else { const l = document.getElementById('landing'); if (l && activeModule === null) l.focus({ preventScroll: true }); }
  } catch (e) { /* le focus est facultatif */ }
}
function suiteFill(text, values) { return text.replace(/\{(\d)\}/g, (m, i) => (values[i] === undefined ? m : values[i])); }
function suiteFlightsText(n) { return n === 1 ? t('ask.f.one') : suiteFill(t('ask.f'), [String(n)]); }
/* Les appareils d'un vol comptés par type, puis ce que le fichier apporte avec lui */
function suiteFlightDetail(f, fk) {
  const units = (Array.isArray(f.units) ? f.units : []).filter(suiteIsObj), types = [], count = {};
  units.forEach(u => { if (typeof u.type === 'string' && u.type !== '') { if (!count[u.type]) types.push(u.type); count[u.type] = (count[u.type] || 0) + 1; } });
  const parts = [], rid = suiteLinkRid(f), set = workRoutes({ format: SUITE_FORMAT, keys: fk }), dg = suiteJson(fk.datacard_state_v1);
  const linked = rid !== '' && !!set && set.routes.some(r => suiteIsObj(r) && r.rid === rid && Array.isArray(r.points) && r.points.length > 0);
  if (linked || (suiteIsObj(f.route) && suiteIsObj(f.route.points) && Object.keys(f.route.points).length > 0)) parts.push(t('ask.p.route'));
  if (units.some(u => suiteIsObj(u.radios) && Object.keys(u.radios).some(p => suiteIsObj(u.radios[p]) && Object.keys(u.radios[p]).some(c => String(u.radios[p][c]).trim() !== '')))) parts.push(t('ask.p.radios'));
  if (units.some(u => suiteIsObj(u.loadout) || suiteIsObj(u.payloadIn))) parts.push(t('ask.p.loadout'));
  if (suiteIsObj(dg) && Array.isArray(dg.cards) && dg.cards.some(c => suiteIsObj(c) && c.gsId === f.fcId)) parts.push(t('ask.p.card'));
  return [types.map(ty => count[ty] + ' × ' + gameAircraftName(ty)).join(' + '), parts.join(', ')].filter(x => x !== '').join(' · ');
}
function suiteAddNow() { return suiteRead(SUITE_ADD_KEYS.concat(['fc_state_v1'])); }
/* Le rendu de la question, dans la langue du moment ; les cases gardent leur état. Tout texte venu du fichier passe par textContent. */
function suiteAskPaint() {
  const a = SUITE.ask;
  if (!a) return;
  const st = suiteAddState(suiteAddNow(), a.fk), name = a.link && !a.recv ? t('share.name') : a.name;
  const has = [];
  if (st.flights.length) has.push(suiteFlightsText(st.flights.length));
  if (workBriefing({ format: SUITE_FORMAT, keys: a.fk })) has.push(t('ask.b'));
  const names = SUITE_TH_NAMES[CURRENT_LANG === 'en' ? 'en' : 'fr'], thName = id => names[id] || id;
  const what = has.join(' ' + t('ask.and') + ' ');
  document.getElementById('mp-ask-has').textContent = !has.length ? suiteFill(t('ask.has.none'), [name]) : st.fileTh !== '' ? suiteFill(t('ask.has'), [name, what, thName(st.fileTh)]) : suiteFill(t('ask.has.noth'), [name, what]);
  const list = document.getElementById('mp-ask-list');
  list.textContent = '';
  list.hidden = !st.can;
  if (st.can) {
    if (!a.picked) a.picked = st.flights.map((f, i) => !st.taken[i]);
    st.flights.forEach((f, i) => {
      const li = document.createElement('li'), lab = document.createElement('label'), box = document.createElement('input'), col = document.createElement('span'), b = document.createElement('b'), sm = document.createElement('small');
      box.type = 'checkbox';
      box.checked = a.picked[i] === true;
      lab.className = box.checked ? '' : 'mp-ask-off';
      b.textContent = (typeof f.name === 'string' ? f.name.trim() : '') || t('ask.unnamed');
      sm.className = st.taken[i] ? 'mp-ask-w' : 'mp-ask-k';
      sm.textContent = st.taken[i] ? t('ask.taken') : suiteFlightDetail(f, a.fk);
      box.addEventListener('change', () => { a.picked[i] = box.checked; lab.className = box.checked ? '' : 'mp-ask-off'; suiteAskSync(); });
      col.appendChild(b); col.appendChild(sm);
      lab.appendChild(box); lab.appendChild(col);
      li.appendChild(lab);
      list.appendChild(li);
    });
  }
  a.can = st.can;
  document.getElementById('mp-ask-note').textContent = st.can ? t('ask.note') : (st.other && st.flights.length ? suiteFill(t('ask.noth'), [thName(st.myTh)]) + ' ' : '') + t('ask.note.only');
  suiteAskSync();
}
/* Les boutons : le primaire compte les cases cochées */
function suiteAskSync() {
  const a = SUITE.ask;
  if (!a) return;
  const n = a.can && a.picked ? a.picked.filter(x => x === true).length : 0, add = document.getElementById('mp-ask-add');
  add.hidden = !a.can;
  add.textContent = n === 0 ? t('ask.add0') : n === 1 ? t('ask.add1') : suiteFill(t('ask.add'), [String(n)]);
  add.disabled = a.busy || n === 0;
  document.getElementById('mp-ask-replace').disabled = a.busy;
  document.querySelectorAll('#mp-ask-list input').forEach(box => { box.disabled = a.busy; });
}
function suiteAskOpen(p, text, name, link, recv) {
  SUITE.ask = { text: text, name: String(name || ''), link: link, recv: recv, kb: p.o.kneeboard, fk: p.fk, picked: null, can: false, busy: false };
  suiteAskPaint();
  suiteWinShow('mp-ask-modal');
  document.querySelector('#mp-ask-modal .ui-panel').scrollTop = 0;
}
/* Les deux entrées de l'utilisateur (le fichier choisi, le lien d'un partage) : la question se pose avant MP_WORK_OPEN_TEXT, et seulement s'il y a quelque chose à perdre.
   Par le lien : dès qu'il y a un travail ; par un fichier : s'il y en a un et qu'il n'est pas sauvegardé. Jamais : un fichier refusé, des bibliothèques seules, un contenu égal au vôtre. */
async function suiteOpenUser(text, name, link, recv) {
  const p = suiteParseWork(text);
  if (!p.err && !suiteLibsOnly(p.fk)) {
    suiteFlush();
    const mine = suiteContentOf(suiteRead());
    if (suiteHasWork(mine) && (link || suiteSaveState() !== 's') && SUITE_CONTENT_KEYS.some(k => mine[k] !== p.fk[k])) {
      suiteWinClose();
      suiteAskOpen(p, text, name, link, recv);
      return false;
    }
  }
  return recv ? suiteOpenText(text, name, undefined, recv) : window.MP_WORK_OPEN_TEXT(text, name);
}
function suitePicked(a) { return (a.picked || []).map((v, i) => (v === true ? i : -1)).filter(i => i >= 0); }
/* « Ajouter » : les images des vols cochés d'abord, puis un seul suiteDo sur les seules clés qui changent */
async function suiteAskAdd() {
  const a = SUITE.ask;
  if (!a || a.busy) return;
  a.busy = true;
  suiteAskSync();
  const picked = suitePicked(a);
  suiteFlush();
  let plan = suiteAddPlan(suiteAddNow(), a.fk, picked), failed = 0;
  const imgs = plan ? suiteKbIncoming(a.kb, plan.flightsText) : [];
  if (imgs.length) {
    if (SUITE.kbClean) { try { await SUITE.kbClean; } catch (e) { /* le ménage n'a rien à dire */ } }
    if (SUITE.ask !== a) return;
    failed = await suiteKbWrite(imgs);
    if (SUITE.ask !== a) return;
    suiteFlush();
    plan = suiteAddPlan(suiteAddNow(), a.fk, picked);
  }
  suiteWinClose();
  if (!plan) return;
  const names = plan.names.map(n => n || t('ask.unnamed'));
  let msg = names.length === 1 ? suiteFill(t('ask.done1'), [names[0]]) : suiteFill(t('ask.done'), [String(names.length), names.join(', ')]);
  if (plan.leftOut) msg += ' — ' + (plan.leftOut === 1 ? t('ask.max1') : suiteFill(t('ask.max'), [String(plan.leftOut)]));
  if (failed > 0) msg += ' — ' + (failed === 1 ? t('work.kb.fail.one') : suiteFill(t('work.kb.fail'), [String(failed)]));
  suiteDo(plan.next, Object.keys(plan.next), SUITE_ADD_TOOLS, msg, false, plan.replaced ? 'replaced' : 'added');
  suiteSaveSoon();
}
/* « Remplacer mon travail » : le travail en place est gardé d'abord ; s'il ne peut pas l'être, rien ne change */
async function suiteAskReplace() {
  const a = SUITE.ask;
  if (!a || a.busy) return;
  a.busy = true;
  suiteAskSync();
  suiteFlush();
  const prev = suitePrevEntry('replaced');
  let undo = null;
  if (prev) {
    undo = await suitePrevSave(prev);
    if (SUITE.ask !== a) { if (undo) suitePrevUndo(undo); return; }       /* fermée pendant l'attente : rien n'a changé */
    if (!undo) { suiteWinClose(); showToast(t('prev.fail'), { type: 'err' }); return; }
  }
  const name = a.link && !a.recv ? t('share.name') : a.name;
  suiteWinClose();
  if (!(await suiteOpenText(a.text, name, { undo: undo, sig: undo ? suiteContentSig(prev.keys) : null }, a.recv)) && undo) suitePrevUndo(undo);
}
/* La deuxième ligne de « Revenir » : l'opération, les vols, le moment ; ce qui manque n'y est pas */
function suitePrevPaint() {
  const w = SUITE.prevWin;
  if (!w) return;
  const i = w.info, tm = suiteSaveTime(i.at), key = (i.cause === 'cleared' ? 'prev.clr' : 'prev.rep') + (tm.date ? 'd' : '');
  document.getElementById('mp-prev-what').textContent = [typeof i.op === 'string' ? i.op : '', i.n > 0 ? suiteFlightsText(i.n) : '', suiteFill(t(key), [tm.text])].filter(x => x !== '').join(' · ');
  document.getElementById('mp-prev-back').disabled = w.busy;
}
function suitePrevOpen(info) {
  SUITE.prevWin = { info: info, busy: false };
  suitePrevPaint();
  suiteWinShow('mp-prev-modal');
}
/* « Revenir au travail d'avant » : un échange, sans question ; la référence de l'indicateur de sauvegarde redevient celle du travail repris */
async function suitePrevBack() {
  const w = SUITE.prevWin;
  if (!w || w.busy) return;
  w.busy = true;
  suitePrevPaint();
  const ent = await suitePrevLoad();
  if (SUITE.prevWin !== w) return;
  if (!ent) {
    suiteWinClose();
    try { localStorage.removeItem(SUITE_PREV_KEY); } catch (e) { /* rien à faire */ }
    showToast(t('prev.bad'), { type: 'err' });
    return;
  }
  const info = suitePrevInfo();
  if (!info || info.sig !== suiteContentSig(ent.keys)) {       /* la page a été fermée entre les deux écritures : la clé est réécrite d'après l'entrée, la fenêtre se repeint, rien d'autre ne bouge */
    suitePrevNote(ent);
    w.info = suitePrevInfo() || w.info;
    w.busy = false;
    suitePrevPaint();
    return;
  }
  const next = {};
  SUITE_PREV_KEYS.forEach(k => { next[k] = typeof ent.keys[k] === 'string' ? ent.keys[k] : null; });
  const carried = suiteCarryMine(next.fc_state_v1);
  if (typeof carried === 'string') next.fc_state_v1 = carried;
  suiteFlush();
  const mine = suitePrevEntry('replaced', next, true);
  let undo = null;
  if (mine) {
    undo = await suitePrevSave(mine);
    if (SUITE.prevWin !== w) { if (undo) suitePrevUndo(undo); return; }
    if (!undo) { suiteWinClose(); showToast(t('prev.fail'), { type: 'err' }); return; }
  }
  suiteWinClose();
  if (!suiteDo(next, SUITE_PREV_KEYS.slice(), SUITE_DROP.slice(), t('prev.done'), false, 'back', { undo: undo, sig: undo ? suiteContentSig(mine.keys) : null })) { if (undo) suitePrevUndo(undo); return; }
  if (ent.ref) suiteRefWrite(ent.ref);
  else { try { localStorage.removeItem(SUITE_REF_KEY); } catch (e) { /* rien à faire */ } SUITE.sv.mem = null; }
  suiteSaveRecalc();
}
/* La langue a changé sous une fenêtre ouverte */
function suiteWinLang() { suiteAskPaint(); suitePrevPaint(); suiteEvqPaint(); }
function suiteWinBind() {
  const on = (id, fn) => document.getElementById(id).addEventListener('click', fn);
  ['mp-ask-close', 'mp-ask-cancel', 'mp-prev-close', 'mp-prev-cancel', 'mp-evq-close', 'mp-evq-cancel'].forEach(id => on(id, suiteWinClose));
  /* le fond ignore les 400 premières millisecondes, comme les deux fenêtres du shell */
  ['mp-ask-backdrop', 'mp-prev-backdrop', 'mp-evq-backdrop'].forEach(id => on(id, () => { if (performance.now() - SUITE.winAt > 400) suiteWinClose(); }));
  on('mp-ask-add', suiteAskAdd);
  on('mp-ask-replace', suiteAskReplace);
  on('mp-prev-file', () => { suiteWinClose(); suitePickFile(); });       /* le sélecteur s'ouvre dans le même geste */
  on('mp-prev-back', suitePrevBack);
  on('mp-evq-mine', suiteEvqMine);
  on('mp-evq-keep', suiteEvqKeep);
  on('mp-evq-new', suiteEvqNew);
  document.querySelector('#mp-ev .ev-x').addEventListener('click', suiteEvDetach);
  window.addEventListener('keydown', e => {
    const m = suiteWinTop();
    if (!m || e.defaultPrevented) return;
    if (e.key === 'Escape') { e.preventDefault(); suiteWinClose(); }
    else if (e.key === 'Tab') {
      const els = Array.prototype.filter.call(m.querySelectorAll('button, input'), x => !x.disabled && x.getClientRects().length > 0), a = document.activeElement;
      if (!els.length) return;
      if (e.shiftKey && (a === els[0] || !m.contains(a))) { e.preventDefault(); els[els.length - 1].focus(); }
      else if (!e.shiftKey && (a === els[els.length - 1] || !m.contains(a))) { e.preventDefault(); els[0].focus(); }
    }
  }, true);
}

/* ---- l'indicateur de sauvegarde : le travail est-il celui du dernier fichier sauvegardé ou ouvert ? ----
   La référence (mp_work_saved_v1, hors du fichier de travail) porte la signature des clés du fichier à ce moment (suiteSig) ; l'état compare la signature courante à elle : vide, s (sauvegardé), u (non sauvegardé), n (jamais sauvegardé).
   Il se pose sur l'accueil (l'état en mots sous « Sauvegarder ») et se pousse aux outils qui sauvegardent le travail (MP_SAVE_STATE). */
const SUITE_REF_KEY = 'mp_work_saved_v1', SUITE_SAVE_TOOLS = ['bg', 'rs', 'rp', 'dg', 'fc'];
SUITE.sv = { st: 'vide', mem: null, last: null, tm: 0 };
/* FNV-1a 32 bits (hexadécimal sur 8 caractères) de JSON.stringify(keys), puis « : » et la longueur de cette chaîne */
function suiteSig(keys) {
  const s = JSON.stringify(keys);
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0; }
  return ('00000000' + (h >>> 0).toString(16)).slice(-8) + ':' + s.length;
}
function suiteRefRead() {
  let o = null;
  try { o = JSON.parse(localStorage.getItem(SUITE_REF_KEY)); } catch (e) { o = null; }
  if (!o || typeof o !== 'object' || typeof o.sig !== 'string') o = SUITE.sv.mem;
  if (!o || typeof o !== 'object' || typeof o.sig !== 'string') return null;
  return { sig: o.sig, at: typeof o.at === 'number' ? o.at : null, dirtyAt: typeof o.dirtyAt === 'number' ? o.dirtyAt : null };
}
/* Écrite en try/catch : si le stockage est plein, la référence reste en mémoire et l'indicateur garde son état, sans message */
function suiteRefWrite(o) {
  try { localStorage.setItem(SUITE_REF_KEY, JSON.stringify(o)); SUITE.sv.mem = null; } catch (e) { SUITE.sv.mem = o; }
}
/* La prise de la référence : les clés du fichier (suiteKeysOf), l'heure ; l'état est recalculé aussitôt */
function suiteRefTake(keys, at) {
  suiteRefWrite({ sig: suiteSig(keys), at: at, dirtyAt: null });
  suiteSaveRecalc();
}
/* Une clé « vide par son contenu » : ce qu'un outil écrit à l'ouverture, sans que l'utilisateur ait rien saisi ni chargé (un jeu de vols sans vol, une route sans nom, sans point ni référence, la sélection seule du Flight Configurator, une datacard intacte, le théâtre).
   Un test par clé, écrit ici une fois ; pas d'aléa (le rid d'une route n'y entre pas). Une clé sans test, ou dont le texte ne se lit pas, ou dont une forme est inattendue, compte comme du contenu. */
const SUITE_DG_CARD_KEYS = ['meta', 'flight', 'units', 'mission', 'times', 'crew', 'nav', 'navDisplay', 'refs', 'radios', 'fields', 'weather', 'fuel', 'loadout', 'threats', 'notes'];
function suiteTxt(v) { return typeof v === 'string' && v.trim() !== ''; }
function suiteArr(v) { return Array.isArray(v) && v.length > 0; }
function suiteDgCardEmpty(c) {
  if (!c || typeof c !== 'object' || Object.keys(c).some(k => SUITE_DG_CARD_KEYS.indexOf(k) < 0)) return false;
  const m = c.meta || {}, f = c.flight || {}, w = c.weather || {}, fu = c.fuel || {}, ms = c.mission || {};
  return !(suiteTxt(m.docRef) || suiteTxt(m.operation) || suiteTxt(m.mission) || suiteTxt(m.date) || suiteTxt(m.time) || (m.classification !== undefined && m.classification !== 'confidential')
    || suiteTxt(f.callsign) || suiteTxt(f.aircraft) || (f.count !== null && f.count !== undefined) || suiteTxt(f.task) || suiteTxt(f.threat)
    || suiteTxt(ms.objective) || suiteArr(ms.execution) || (Array.isArray(c.times) && c.times.some(x => x && suiteTxt(x.value)))
    || suiteArr(c.crew) || suiteArr(c.nav) || suiteArr(c.refs) || suiteArr(c.radios) || suiteArr(c.fields) || suiteArr(c.loadout) || suiteArr(c.threats)
    || suiteTxt(w.metar) || suiteTxt(w.wind) || suiteTxt(w.visibility) || suiteTxt(w.qnh) || suiteTxt(w.clouds)
    || suiteTxt(fu.amount) || suiteTxt(fu.weight) || suiteTxt(fu.joker) || suiteTxt(fu.bingo) || suiteTxt(c.notes));
}
function suiteRouteEmpty(r) { return !!r && typeof r === 'object' && !suiteTxt(r.name) && !suiteArr(r.points) && !suiteArr(r.refs); }
const SUITE_EMPTY = {
  flight_set_v1: o => Array.isArray(o.flights) && o.flights.length === 0,
  route_set_v1: o => Array.isArray(o.routes) && o.routes.every(suiteRouteEmpty),
  route_layers_v1: o => !Array.isArray(o.layers) || o.layers.length === 0,       /* le RP écrit { format, layers: [] } dès qu'on l'ouvre : sans calque, pas de travail */
  route_state_v1: o => suiteRouteEmpty(o),
  fc_state_v1: o => Object.keys(o).every(k => k === 'v' || k === 'sel'),
  datacard_state_v1: o => Array.isArray(o.cards) && o.cards.length <= 1 && o.cards.every(suiteDgCardEmpty),
  mp_theatre_v1: o => true,
  mp_mission_v1: o => true,
  briefing_state_v2: (o, mission, txt) => { const m = suiteMissionRead(mission); return !!m && txt === suiteEvBriefing(m.titre); },       /* à l'octet ce que l'arrivée a écrit ; la moindre saisie en fait un travail */
  trame_mc_v1: o => !o.marks || typeof o.marks !== 'object' || Object.keys(o.marks).length === 0,       /* une trame sans geste ne dit rien */
  trame_fl_v1: o => !o.marks || typeof o.marks !== 'object' || Object.keys(o.marks).length === 0
};
/* mission (facultatif) : le texte de mp_mission_v1 qui va avec `txt` ; à défaut, celui du stockage. Un rattachement illisible ou invalide vaut absent : il n'est jamais un travail. */
function suiteKeyEmptyText(k, txt, mission) {
  const f = SUITE_EMPTY[k];
  if (k === SUITE_MISSION_KEY) return true;
  if (!f) return false;
  try { const o = JSON.parse(txt); return !!o && typeof o === 'object' && !Array.isArray(o) && !!f(o, mission === undefined ? suiteGet(SUITE_MISSION_KEY) : mission, txt); } catch (e) { return false; }
}
/* Le briefing ne dit-il rien d'autre qu'un cover.title égal au titre du rattachement (au sens de trameBgText, et sans image) ? */
function suiteHasImage(v) {
  if (typeof v === 'string') return v.indexOf('data:') === 0;
  return !!v && typeof v === 'object' && Object.keys(v).some(k => suiteHasImage(v[k]));
}
function suiteTitleOnly(o, mission) {
  const m = suiteMissionRead(mission);
  if (!m || !suiteIsObj(o) || !suiteIsObj(o.cover) || typeof o.cover.title !== 'string' || suiteSpaces(o.cover.title) !== suiteSpaces(m.titre) || suiteHasImage(o)) return false;
  return !trameBgText(Object.assign({}, o, { cover: Object.assign({}, o.cover, { title: '' }) }));
}
function suiteKeyEmpty(k) { return suiteKeyEmptyText(k, suiteGet(k)); }
function suiteSaveState() {
  const live = SUITE_KEYS.filter(k => SUITE_SETTINGS.indexOf(k) < 0 && SUITE_LIBS.indexOf(k) < 0 && suiteGet(k) !== null);
  if (!live.length) return 'vide';
  const ref = suiteRefRead();
  if (!ref) return live.every(suiteKeyEmpty) ? 'vide' : 'n';
  if (suiteSig(suiteWorkKeys()) === ref.sig) {
    if (ref.dirtyAt !== null) { ref.dirtyAt = null; suiteRefWrite(ref); }
    return 's';
  }
  if (ref.dirtyAt === null) { ref.dirtyAt = Date.now(); suiteRefWrite(ref); }
  return 'u';
}
/* L'heure d'un instant : celle du jour (14 h 32 / 14:32), ou, un autre jour, avec la date (6 déc., 14 h 32 / Dec 6, 14:32) */
function suiteSaveTime(ms) {
  const d = new Date(ms), now = new Date(), en = CURRENT_LANG === 'en', p = n => (n < 10 ? '0' : '') + n;
  const hm = en ? p(d.getHours()) + ':' + p(d.getMinutes()) : d.getHours() + ' h ' + p(d.getMinutes());
  if (d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth() && d.getDate() === now.getDate()) return { date: false, text: hm };
  const mon = t('sv.months').split(' ')[d.getMonth()];
  return { date: true, text: en ? mon + ' ' + d.getDate() + ', ' + hm : d.getDate() + ' ' + mon + ', ' + hm };
}
/* La phrase en deux parties (la seconde est vide pour « jamais sauvegardé ») */
function suiteSaveLines(st) {
  if (st === 'n') return [t('sv.n'), ''];
  const ref = suiteRefRead() || {};
  if (st === 'u') { const tm = suiteSaveTime(ref.dirtyAt === null || ref.dirtyAt === undefined ? Date.now() : ref.dirtyAt); return [t('sv.u'), t(tm.date ? 'sv.u2d' : 'sv.u2').replace('{0}', tm.text)]; }
  const tm = suiteSaveTime(ref.at === null || ref.at === undefined ? Date.now() : ref.at);
  return [t('sv.s'), t(tm.date ? 'sv.s2d' : 'sv.s2').replace('{0}', tm.text)];
}
function suiteSavePhrase(st) { return st === 'vide' ? '' : suiteSaveLines(st).filter(x => x !== '').join(' '); }
/* L'accueil : l'état en mots sous le nom de « Sauvegarder » (.mp-sv-word, la feuille de ui_block.py) et, quand le bouton n'a plus son nom (étape 5 de la barre du rail, ou téléphone), sur une ligne sous la barre ; l'infobulle et le nom accessible gardent la phrase en tête */
function suiteSaveNarrow() {
  const bar = document.querySelector('.rail .ctrl');
  return !!bar && (bar.classList.contains('tb-st5') || (!!window.matchMedia && window.matchMedia('(max-width: 719.98px)').matches));
}
function suiteSaveLine() {
  const ln = document.getElementById('mp-sv-hub'), st = SUITE.sv.st, phrase = suiteSavePhrase(st);
  if (!ln) return;
  ln.dataset.st = st;
  ln.textContent = phrase;
  ln.hidden = !(phrase !== '' && suiteSaveNarrow());
}
/* La région annoncée de l'accueil (#mp-sv-live, role="status" aria-live="polite", masquée à l'œil) : la phrase quand l'état ou la phrase change, jamais à chaque recalcul ; vide pour « vide » */
function suiteSaySave() {
  const r = document.getElementById('mp-sv-live'), key = SUITE.sv.st + '|' + suiteSavePhrase(SUITE.sv.st);
  if (!r || SUITE.sv.said === key) return;
  SUITE.sv.said = key;
  r.textContent = suiteSavePhrase(SUITE.sv.st);
}
function suiteSavePaint() {
  const st = SUITE.sv.st, b = document.getElementById('btn-work-save');
  if (!b) return;
  suiteSaySave();
  const base = t('work.save.tip'), phrase = suiteSavePhrase(st), tip = phrase ? phrase + ' — ' + base : base;
  if (b.title !== tip) b.title = tip;
  if (b.getAttribute('aria-label') !== tip) b.setAttribute('aria-label', tip);
  let w = b.querySelector('.mp-sv-word');
  if (!w) {
    const lab = b.querySelector('[data-i18n="work.save.btn"]');
    if (!lab) return;
    const col = document.createElement('span');
    col.className = 'mp-sv-col';
    lab.parentNode.insertBefore(col, lab);
    col.appendChild(lab);
    w = document.createElement('span');
    w.className = 'mp-sv-word';
    w.setAttribute('aria-hidden', 'true');
    col.appendChild(w);
    const bar = document.querySelector('.rail .ctrl');
    if (bar && window.MutationObserver) new MutationObserver(suiteSaveLine).observe(bar, { attributes: true, attributeFilter: ['class'] });
    window.addEventListener('resize', suiteSaveLine);
  }
  w.dataset.st = st;
  w.textContent = phrase;
  w.hidden = phrase === '';
  suiteSaveLine();
}
/* Les outils qui sauvegardent le travail (pas HQ, dont « Sauvegarder » écrit le .miz ; pas le Field Manual) */
function suiteSavePushTool(id) {
  if (SUITE_SAVE_TOOLS.indexOf(id) < 0) return;
  try {
    const w = iframes[id] && iframes[id].contentWindow;
    if (w && typeof w.MP_SAVE_STATE === 'function') w.MP_SAVE_STATE(SUITE.sv.st, suiteSavePhrase(SUITE.sv.st));
  } catch (e) { /* l'outil n'est pas (encore) lisible */ }
}
function suiteSaveRefresh() {
  suiteSavePaint();
  SUITE_SAVE_TOOLS.forEach(suiteSavePushTool);
}
function suiteSaveRecalc() {
  const sv = SUITE.sv;
  clearTimeout(sv.tm);
  sv.last = SUITE_KEYS.map(suiteGet);
  sv.st = suiteSaveState();
  suiteSaveRefresh();
  trameRefresh();       /* chaque écriture des clés du travail relit la trame (évènement storage, relecture de 2 s, démarrage) */
}
function suiteSaveSoon() {
  clearTimeout(SUITE.sv.tm);
  SUITE.sv.tm = setTimeout(suiteSaveRecalc, 300);
}
/* Au démarrage du shell : une fois ; puis à chaque évènement « storage » d'une clé du fichier (différé de 300 ms) et, toutes les 2 s, si l'une des chaînes des clés a changé (les écritures du shell lui-même ne font pas d'évènement) */
function suiteSaveInit() {
  suiteSaveRecalc();
  window.addEventListener('storage', e => { if (e.key === null || SUITE_KEYS.indexOf(e.key) >= 0) suiteSaveSoon(); });
  setInterval(() => {
    const cur = SUITE_KEYS.map(suiteGet), last = SUITE.sv.last || [];
    if (cur.some((v, i) => v !== last[i])) suiteSaveRecalc();
  }, 2000);
}
/* ---- la trame par rôle (lot mp-retex-lde-trame) : les étapes de chaque rôle, numérotées, faites ou à faire ; l'étape à faire maintenant (data-etat « suivante ») ; l'avancement sur l'onglet du rôle ----
   Mission Commander : 1 Recon Station (facultative), 2 Briefing Generator, 3 HQ. Flight Leader : 1 Flight Configurator, 2 Route Planner, 3 Datacard Generator (si besoin, comme Recon Station), 4 la remise du vol (une bande, sans outil à elle). Une étape « si besoin » faite est « Fait » (carte, liste) mais n'entre pas dans le compte (« N / M faites » : les obligatoires seulement).
   « Fait » se DÉDUIT du travail quand il se lit (1, 2 du MC ; 1, 2 du FL), ou se MARQUE par un geste de l'outil (le .miz écrit par HQ, une datacard exportée, un paquet de vol remis : window.MP_TRAME_MARK) ; il se coche et se décoche à la main.
   Gardé dans deux clés du travail, trame_mc_v1 et trame_fl_v1 : { format: 1, marks: { "<n>": true | false } } ; une clé sans marque n'existe pas. Pour une étape déduite, une marque ne vaut que si elle DIFFÈRE de la déduction
   (cochée à la main alors que le travail ne le dit pas, décochée alors qu'il le dit) : tant que la déduction garde sa valeur, la marque l'emporte ; dès que la déduction prend la valeur de la marque, la marque est retirée
   (une route effacée rend l'étape 2 du FL à « à faire », même cochée à la main). Pour une étape marquée par un geste, la marque est vraie, ou absente. */
const TRAME = {
  mc: { n: 3, opt: [1], tools: { 1: 'rs', 2: 'bg', 3: 'hq' } },
  fl: { n: 4, opt: [3], tools: { 1: 'fc', 2: 'rp', 3: 'dg' } }
};
const TRAME_KEYS = { mc: 'trame_mc_v1', fl: 'trame_fl_v1' };
const TRAME_LAST = { mc: null, fl: null };       /* le dernier résultat de trameSteps de chaque rôle (trameRefresh) */
let TRAME_SIG = '';       /* la signature des états de la dernière relecture : la liste des outils et le menu Check-list se refont quand elle change */
const TRAME_ETATS = ['fait', 'suivante', 'afaire', 'option'], TRAME_ICO = { fait: '✓', afaire: '○', suivante: '●', option: '◇' };       /* « à faire maintenant » (data-etat « suivante ») : un point plein, sans direction, de la famille de ✓ ○ ◇ */
/* MC 2 : ce que BG compte pour une saisie : une chaîne non vide, hors images (data:), parmi tout le briefing sauf les clés que le briefing vide porte déjà ou qui ne sont pas du texte tapé
   (meta.format, meta.classification, meta.mode, threatLevel, les images) et les photos (celles de l'étape 1) */
const TRAME_BG_SKIP = ['format', 'classification', 'mode', 'threatLevel', 'mapImage', 'img', 'image', 'images', 'photos'];
function trameBgText(v) {
  if (typeof v === 'string') return v.trim() !== '' && v.indexOf('data:') !== 0;
  if (Array.isArray(v)) return v.some(trameBgText);
  if (v && typeof v === 'object') return Object.keys(v).some(k => TRAME_BG_SKIP.indexOf(k) < 0 && trameBgText(v[k]));
  return false;
}
/* FL 1 : au moins un groupe de la fiche a un nom (non vide après les espaces) ; l'appareil, l'emport et les radios sont facultatifs, la route est une autre étape */
function trameFlightDone(o) { return Array.isArray(o.flights) && o.flights.some(f => !!f && typeof f.name === 'string' && f.name.trim() !== ''); }
/* Ce qui rend l'étape n du rôle faite, dit en infobulle (liste des outils, menu Check-list, état de la fiche de l'accueil) */
function trameHow(role, n) {
  const r = TRAME_LAST[role], st = r ? r.steps[n - 1] : null;
  return t('tr.how.' + role + '.' + n) + t('tr.how.hand') + (st && st.hand ? ' · ' + t('tr.hand.' + st.hand) : '');       /* une étape tenue par une coche à la main le dit */
}
/* Une lecture de chaque clé par passage : trameRefresh, trameMark et trameToggle ouvrent un passage (TRAME_RAW), toutes les lectures de ce passage (le briefing pèse lourd) se servent de la même chaîne */
let TRAME_RAW = null;
function trameRaw(key) {
  if (!TRAME_RAW) return suiteGet(key);
  if (!(key in TRAME_RAW)) TRAME_RAW[key] = suiteGet(key);
  return TRAME_RAW[key];
}
function trameWithPass(fn) {
  if (TRAME_RAW) return fn();
  TRAME_RAW = {};
  try { return fn(); } finally { TRAME_RAW = null; }
}
/* La déduction d'une clé, mémorisée tant que son texte ne change pas (le briefing n'est analysé que s'il a changé). Une clé absente ou illisible ne dit rien : undefined (« absente » n'est pas « fausse ») */
const TRAME_MEMO = {};
function trameDeduce(key, fn, id, with_) {
  const raw = trameRaw(key), more = with_ ? trameRaw(with_) : null, mk = id || key, m = TRAME_MEMO[mk];
  if (m && m.raw === raw && m.more === more) return m.v;
  let v;
  if (raw !== null) { try { const o = JSON.parse(raw); if (!!o && typeof o === 'object' && !Array.isArray(o)) v = !!fn(o, more); } catch (e) { v = undefined; } }
  TRAME_MEMO[mk] = { raw: raw, more: more, v: v };
  return v;
}
/* La déduction de l'étape n du rôle : vrai, faux, null quand l'étape ne se déduit pas (un geste la marque), undefined quand sa clé est absente ou illisible (rien n'est su : aucune marque n'est retirée) */
function trameDeduced(role, n) {
  if (role === 'mc' && n === 1) return trameDeduce('briefing_state_v2', o => Array.isArray(o.photos) && o.photos.some(p => !!p && typeof p.img === 'string' && p.img !== ''), 'mc1');
  if (role === 'mc' && n === 2) return trameDeduce('briefing_state_v2', (o, mission) => !suiteTitleOnly(o, mission) && trameBgText(o), 'mc2', SUITE_MISSION_KEY);
  if (role === 'fl' && n === 1) return trameDeduce('flight_set_v1', trameFlightDone, 'fl1');
  if (role === 'fl' && n === 2) {
    const v = trameDeduce('route_set_v1', o => Array.isArray(o.routes) && o.routes.some(r => !!r && Array.isArray(r.points) && r.points.length >= 2), 'fl2');
    if (v !== undefined) return v;
    return trameDeduce('route_state_v1', o => Array.isArray(o.points) && o.points.length >= 2, 'fl2s');       /* un travail d'avant le jeu de routes : la route n'est que dans l'état du Route Planner */
  }
  return null;
}
/* Les marques d'un rôle, lues au stockage : { "<n>": booléen } (une clé illisible ou une valeur qui n'est pas un booléen ne marque rien) */
function trameMarks(role) {
  const out = {};
  let o = null;
  try { o = JSON.parse(trameRaw(TRAME_KEYS[role])); } catch (e) { o = null; }
  const mk = o && typeof o === 'object' && !Array.isArray(o) && o.marks && typeof o.marks === 'object' && !Array.isArray(o.marks) ? o.marks : {};
  Object.keys(mk).forEach(k => { const n = Number(k); if (n >= 1 && n <= TRAME[role].n && String(n) === k && typeof mk[k] === 'boolean') out[k] = mk[k]; });
  /* base : pour une marque contraire à la déduction, la déduction qu'elle contredisait ({ "<n>": booléen }) ; propriété non énumérable (hors du compte des marques). Une marque d'avant, sans base, contredit la déduction courante (trameSteps la fixe) */
  const bs = o && typeof o === 'object' && o.base && typeof o.base === 'object' && !Array.isArray(o.base) ? o.base : {}, base = {};
  Object.keys(out).forEach(k => { if (typeof bs[k] === 'boolean') base[k] = bs[k]; });
  Object.defineProperty(out, 'base', { value: base, enumerable: false, writable: true });
  return out;
}
/* Un travail remplacé (ouverture, exemple, « Restaurer ») : les marques des étapes qui se déduisent (MC 1, 2 ; FL 1, 2) sont retirées ; celles d'un geste (export, .miz, partage) restent */
function trameOpenReset(ks) {
  ['mc', 'fl'].forEach(role => {
    if (ks.indexOf(TRAME_KEYS[role]) < 0) return;
    const marks = trameMarks(role);
    let any = false;
    Object.keys(marks).forEach(k => { if (trameDeduced(role, Number(k)) !== null) { delete marks[k]; delete marks.base[k]; any = true; } });
    if (any) trameWrite(role, marks);
  });
}
function trameWrite(role, marks) {
  try {
    const base = {};
    Object.keys(marks).forEach(k => { if (marks.base && typeof marks.base[k] === 'boolean') base[k] = marks.base[k]; });
    if (Object.keys(marks).length === 0) localStorage.removeItem(TRAME_KEYS[role]);
    else localStorage.setItem(TRAME_KEYS[role], JSON.stringify(Object.keys(base).length ? { format: 1, marks: marks, base: base } : { format: 1, marks: marks }));
  } catch (e) { return false; }
  if (TRAME_RAW) delete TRAME_RAW[TRAME_KEYS[role]];
  return true;
}
function trameDone(role, n, marks) {
  const d = trameDeduced(role, n), m = marks[String(n)];
  if (d === null) return m === true;
  if (d === undefined) return m === true;       /* le travail ne dit rien : seule une coche à la main compte */
  return m === undefined || m === d ? d : m;
}
/* Les étapes d'un rôle : [{ n, done, etat }], l'étape suivante (la première ni faite ni facultative, 0 si aucune), le nombre d'étapes faites parmi les obligatoires et leur nombre */
function trameSteps(role) {
  const T = TRAME[role], marks = trameMarks(role), steps = [];
  let clean = false, next = 0, nDone = 0, nReq = 0;
  for (let n = 1; n <= T.n; n++) {
    const d = trameDeduced(role, n);
    const m0 = marks[String(n)];
    if (typeof d === 'boolean' && m0 === d) { delete marks[String(n)]; delete marks.base[String(n)]; clean = true; }       /* la déduction a rejoint la marque : la marque est devenue inutile (une clé absente ou illisible ne la rejoint pas) */
    else if (typeof d === 'boolean' && typeof m0 === 'boolean') {       /* une marque contraire ne vit que tant que la déduction qu'elle contredit ne change pas : elle la garde (base) ; la déduction change, la marque tombe */
      const b = marks.base[String(n)];
      if (b === undefined) { marks.base[String(n)] = d; clean = true; }
      else if (b !== d) { delete marks[String(n)]; delete marks.base[String(n)]; clean = true; }
    }
    const mk = marks[String(n)], hand = typeof d === 'boolean' ? (typeof mk === 'boolean' ? (mk ? 'ticked' : 'unticked') : '') : (d === undefined && mk === true ? 'ticked' : '');
    steps.push({ n: n, done: trameDone(role, n, marks), hand: hand });
  }
  if (clean) trameWrite(role, marks);
  steps.forEach(st => {
    const opt = T.opt.indexOf(st.n) >= 0;
    if (!opt) { nReq++; if (st.done) nDone++; }
    if (!next && !st.done && !opt) next = st.n;
  });
  steps.forEach(st => { st.etat = st.done ? 'fait' : (st.n === next ? 'suivante' : (T.opt.indexOf(st.n) >= 0 ? 'option' : 'afaire')); });
  return { steps: steps, next: next, nDone: nDone, nReq: nReq };
}
/* Un geste d'un outil : l'étape n du rôle est faite (window.MP_TRAME_MARK('fl', 3) depuis le cadre de l'outil). quiet : l'indicateur de sauvegarde ne bouge pas (la marque d'une remise à la mission : le dépôt n'est pas un fichier gardé) ;
   la référence de l'indicateur, si le travail était sauvegardé, reprend la clé neuve, et le recalcul est immédiat (aucun passage par « non sauvegardé ») */
function trameMark(role, n, quiet) {
  if (!TRAME[role] || !(n >= 1 && n <= TRAME[role].n)) return false;
  return trameWithPass(() => {
    if (trameDeduced(role, n) !== null) return false;
    const marks = trameMarks(role);
    if (marks[String(n)] === true) return true;
    marks[String(n)] = true;
    const ref = quiet ? suiteRefRead() : null, saved = !!ref && suiteSig(suiteWorkKeys()) === ref.sig;       /* « sauvegardé » d'après la signature relue maintenant, avant l'écriture, pas d'après l'état en cache (le sondage n'est peut-être pas passé) */
    const ok = trameWrite(role, marks);
    if (quiet) {
      if (saved && ok) suiteRefWrite({ sig: suiteSig(suiteWorkKeys()), at: ref.at, dirtyAt: null });
      suiteSaveRecalc();
    } else { trameRefresh(); suiteSaveSoon(); }
    return ok;
  });
}
window.MP_TRAME_MARK = trameMark;
/* Cocher ou décocher à la main : l'étape prend la valeur contraire de ce qu'elle montre ; la marque n'est gardée que si elle diffère de la déduction (étape déduite) ou si elle est vraie (étape à geste ou dont la clé est absente) */
function trameToggle(role, n) {
  trameWithPass(() => {
    const marks = trameMarks(role), want = !trameDone(role, n, marks), d = trameDeduced(role, n);
    if (typeof d === 'boolean' ? want === d : !want) { delete marks[String(n)]; delete marks.base[String(n)]; }
    else { marks[String(n)] = want; if (typeof d === 'boolean') marks.base[String(n)] = d; }
    trameWrite(role, marks);
  });
  trameRefresh();
  suiteSaveSoon();
}
function trameSet(el, prop, val) { if (el && el[prop] !== val) el[prop] = val; }
function trameAttr(el, name, val) { if (el && el.getAttribute(name) !== val) el.setAttribute(name, val); }
/* Le rendu de l'accueil : data-etat et classe de chaque étape, sa ligne « Étape N · … », son état (le bouton à bascule), le bouton de la fiche, la bande du FL, l'avancement sur l'onglet de chaque rôle */
function trameRefresh() {
  trameWithPass(() => ['mc', 'fl'].forEach(role => {
    const r = trameSteps(role);
    TRAME_LAST[role] = r;       /* la liste des outils (▾) et le menu Check-list lisent ce dernier résultat : ni lecture du stockage, ni écriture */
    r.steps.forEach(st => {
      const card = role === 'fl' && st.n === 4 ? document.getElementById('tr-band-fl') : document.getElementById('card-' + TRAME[role].tools[st.n]);
      if (!card) return;
      TRAME_ETATS.forEach(e => card.classList.toggle('tr-' + e, e === st.etat));
      trameAttr(card, 'data-etat', st.etat);
      const what = t('tr.' + role + '.' + st.n).replace(/ \(.*\)$/, ''), quoi = t('tr.step').replace('{0}', st.n) + ' · ' + what;       /* le titre sans sa parenthèse « (si besoin) » : l'état, sous le titre, le dit ; les infobulles la gardent */
      const q = card.querySelector('.tr-quoi');       /* le numéro d'étape dans sa balise : Archives le masque sur les fiches */
      if (q && (q.textContent !== quoi || !q.firstElementChild)) { q.textContent = what; const num = document.createElement('span'); num.className = 'tr-quoi-n'; num.textContent = quoi.slice(0, quoi.length - what.length); q.prepend(num); }
      const b = card.querySelector('.tr-etat');
      if (b) {
        trameAttr(b, 'aria-pressed', st.done ? 'true' : 'false');
        trameAttr(b, 'aria-label', t('tr.state.name'));       /* un nom constant : seul aria-pressed dit l'état (le libellé visible, lui, le dit aussi) */
        trameSet(b.querySelector('.tr-ico'), 'textContent', TRAME_ICO[st.etat]);
        trameSet(b.querySelector('.tr-txt'), 'textContent', t('tr.st.' + st.etat));
        trameAttr(b, 'title', trameHow(role, st.n) + '\n' + t(st.done ? 'tr.tip.untick' : 'tr.tip.tick'));       /* ce qui rend l'étape faite, puis le geste de la ligne */
        trameAttr(b, 'data-n', String(st.n)); trameAttr(b, 'data-role', role);
      }
      if (card.classList.contains('print')) trameSet(card.querySelector('.cta'), 'textContent', st.etat === 'suivante' ? t('tr.cta.start').replace('{0}', st.n) : t('cta'));
      else { trameSet(card.querySelector('.tr-band-txt'), 'textContent', t(SUITE.rr ? 'tr.band.txt.rr' : 'tr.band.txt')); trameSet(card.querySelector('.tr-band-cta'), 'textContent', t('tr.band.cta')); }
    });
    const prog = r.nDone === r.nReq ? t('tr.ready') : t('tr.prog').replace('{0}', r.nDone).replace('{1}', r.nReq);
    trameSet(document.getElementById('tr-prog-' + role), 'textContent', prog);
    trameSet(document.getElementById('ar-prog-' + role), 'textContent', prog);       /* le cartouche de la couverture (Archives) */
  }));
  const sig = ['mc', 'fl'].map(role => TRAME_LAST[role] ? TRAME_LAST[role].steps.map(st => st.etat + st.hand).join(',') + '/' + TRAME_LAST[role].nDone + '/' + TRAME_LAST[role].nReq : '').join('|');
  if (sig !== TRAME_SIG) { TRAME_SIG = sig; if (typeof mpListsRefresh === 'function') mpListsRefresh(); }       /* les listes ne se refont que quand un état change : jamais à chaque relecture */
  suiteEvPaint();       /* l'étiquette de la mission préparée */
}
function trameBind() {
  document.querySelectorAll('.tr-etat').forEach(b => b.addEventListener('click', e => {
    e.stopPropagation();
    trameToggle(b.getAttribute('data-role'), Number(b.getAttribute('data-n')));
  }));
  const band = document.getElementById('tr-band-cta');
  if (band) band.addEventListener('click', () => mpRemettre());
  trameRefresh();
}
/* L'étape 4 : le Flight Configurator, puis sa fenêtre « Remettre mon vol » (MP_REMETTRE, le chemin d'« Exporter » : un vol incomplet montre le bandeau) quand le cadre est prêt. Quitter le Flight Configurator avant la fin abandonne
   (viewSeq change à chaque outil affiché et à chaque retour à l'accueil) */
async function mpRemettre() {
  openModule('fc');
  const seq = viewSeq, t0 = Date.now();
  while (seq === viewSeq && activeModule === 'fc') {
    const f = iframes.fc;
    if (!f || Date.now() - t0 > 60000) return;
    let w = null;
    try { w = f.mpState === 'ready' && f.contentWindow && typeof f.contentWindow.MP_REMETTRE === 'function' ? f.contentWindow : null; } catch (e) { w = null; }
    if (w) { w.MP_REMETTRE(); return; }
    await new Promise(r => setTimeout(r, 100));
  }
}

/* « Wing », sur la fiche d'HQ : HQ, puis sa fenêtre « Configuration du wing » (MP_WING, posé par HQ) quand le cadre est prêt ; quitter HQ avant la fin abandonne, comme mpRemettre */
async function mpWing() {
  openModule('hq');
  const seq = viewSeq, t0 = Date.now();
  while (seq === viewSeq && activeModule === 'hq') {
    const f = iframes.hq;
    if (!f || Date.now() - t0 > 60000) return;
    let w = null;
    try { w = f.mpState === 'ready' && f.contentWindow && typeof f.contentWindow.MP_WING === 'function' ? f.contentWindow : null; } catch (e) { w = null; }
    if (w) { w.MP_WING(); return; }
    await new Promise(r => setTimeout(r, 100));
  }
}

/* ---- le .miz de DCS, ouvert depuis la barre de l'accueil ----
   Le fichier part à HQ SANS l'afficher : le cadre de HQ est créé caché s'il n'existe pas (mpMakeFrame), attendu prêt (MP_HQ posé en fin de démarrage de HQ), puis HQ lit le fichier par son chemin habituel (handleFile).
   Si HQ a des modifications non sauvegardées (MP_HQ.dirty() > 0), HQ s'affiche et reçoit le fichier par hqOpenFile : sa question « perdre les modifications ? » paraît comme à l'ordinaire. Pendant l'ouverture, les toasts de HQ caché
   (chargement, erreur) passent par ceux du shell : ils se voient depuis l'accueil. La mission n'est gardée qu'en mémoire de HQ : le bouton montre le nom du fichier ouvert (sans « .miz », 18 caractères au plus, puis « … »)
   et revient à « Ouvrir un .miz… » quand la mission est retirée ou la page rechargée. Les autres outils la voient par mission_snapshot_v1, que HQ écrit, comme quand on l'ouvre dans HQ. */
const MIZ = { busy: false, fwd: false, waitMs: 20000, graceMs: 8000 };
function mizHq() {
  const f = iframes.hq;
  try { return f && f.mpState === 'ready' && f.contentWindow && f.contentWindow.MP_HQ && typeof f.contentWindow.handleFile === 'function' ? f.contentWindow : null; } catch (e) { return null; }
}
/* Attend HQ prêt (MP_HQ posé en fin de démarrage). S'arrête dès que le cadre est en erreur : retiré (le décodage a échoué), ou chargé sans que HQ ait démarré (MP_HQ ne vient pas dans les graceMs qui suivent le chargement) */
async function mizWait() {
  const t0 = Date.now();
  let loaded = 0;
  for (;;) {
    const w = mizHq();
    if (w) return w;
    const f = iframes.hq;
    if (!f || Date.now() - t0 > MIZ.waitMs) return null;
    if (f.mpState === 'ready') { if (!loaded) loaded = Date.now(); else if (Date.now() - loaded > MIZ.graceMs) return null; }
    await new Promise(r => setTimeout(r, 100));
  }
}
function mizName() {
  const w = mizHq();
  let name = '';
  if (w) { try { name = String(w.MP_HQ.name() || ''); } catch (e) { name = ''; } }
  return name.replace(/\.miz$/i, '');
}
/* Le bouton : son texte (le nom de la mission, 18 caractères au plus puis « … »), son infobulle et son nom accessible, qui commence par le libellé visible */
function mizSync() {
  const b = document.getElementById('btn-miz-open'), l = document.getElementById('btn-miz-label');
  if (!b || !l) return;
  const name = mizName(), shown = name === '' ? t('miz.btn') : (name.length > 18 ? name.slice(0, 18) + '…' : name);
  const tip = name === '' ? t('miz.tip') : name + ' — ' + t('miz.change');
  trameSet(l, 'textContent', shown);
  trameAttr(b, 'title', tip);
  trameAttr(b, 'aria-label', name === '' ? shown + ' — ' + tip : shown + ' — ' + t('miz.change'));       /* le nom une seule fois */
  if (name === '') b.removeAttribute('data-miz'); else trameAttr(b, 'data-miz', name);
}
window.MP_MIZ_OPEN_FILE = async function (file) {
  if (!file) return false;
  if (MIZ.busy) { showToast(t('miz.busy')); return false; }
  MIZ.busy = true;
  try {
    showToast(t('miz.loading'));       /* tout de suite : HQ caché peut mettre du temps à venir */
    if (!iframes.hq) mpMakeFrame('hq', true);
    const w = await mizWait();
    if (!w) {
      const bad = iframes.hq;
      if (bad && bad.mpState !== 'decoding') { bad.remove(); delete iframes.hq; delete barSync.hq; }       /* le cadre en erreur n'est pas gardé : le clic suivant en crée un neuf, au lieu d'échouer en boucle jusqu'au rechargement */
      showToast(t('miz.err.hq'), { type: 'err' });
      return false;
    }
    if (!w.__mpToast) {
      const orig = w.showToast;
      w.showToast = function (m, o) { return MIZ.fwd ? showToast(m, o) : orig.apply(this, arguments); };
      w.__mpToast = true;
    }
    /* le fichier est recréé dans la fenêtre de HQ : JSZip y reconnaît les ArrayBuffer de sa propre fenêtre, pas ceux d'une autre */
    const mine = new w.File([file], file.name, { type: file.type, lastModified: file.lastModified });
    if (w.MP_HQ.dirty() > 0) { openModule('hq'); await w.hqOpenFile(mine); return true; }
    MIZ.fwd = true;
    await w.handleFile(mine);
    return true;
  } catch (e) {
    console.warn('[M·P] ouverture du .miz : ' + e);
    return false;
  } finally { MIZ.fwd = false; MIZ.busy = false; mizSync(); }
};
window.MP_MIZ_OPEN = function () {
  const inp = document.createElement('input');
  inp.type = 'file';
  inp.accept = '.miz';
  inp.addEventListener('change', () => { const f = inp.files && inp.files[0]; if (f) window.MP_MIZ_OPEN_FILE(f); });
  inp.click();
};
"""

_HTML = r"""<div class="ui-modal" id="mp-work-modal" hidden role="dialog" aria-labelledby="mp-work-title" aria-modal="true">
  <div class="ui-backdrop" id="mp-work-backdrop"></div>
  <div class="ui-panel" role="document">
    <button type="button" class="ui-close" id="mp-work-close" data-i18n-aria="ui.close" aria-label="Fermer">×</button>
    <h2 class="ui-title" id="mp-work-title" data-i18n="work.name.title">Sauvegarder le travail</h2>
    <div class="ui-field"><label class="ui-lbl" for="mp-work-name" data-i18n="work.name.label">Nom du fichier</label><div class="ui-row"><input class="ui-in" id="mp-work-name" type="text" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="100"><span class="ui-ext">.json</span></div></div>
    <div class="ui-actions">
      <button type="button" class="ui-btn" id="mp-work-cancel" data-i18n="ui.cancel">Annuler</button>
      <button type="button" class="ui-btn primary" id="mp-work-go" data-i18n="work.save.btn">Sauvegarder</button>
    </div>
    <section id="mp-share" class="mp-share" hidden aria-labelledby="mp-share-h">
      <h3 class="mp-share-h" id="mp-share-h" data-i18n="share.h">Partager avec la mission</h3>
      <p class="mp-share-none" id="mp-share-msg" role="status" hidden></p>
      <ul class="mp-share-list" id="mp-share-list" role="radiogroup" aria-labelledby="mp-share-h" hidden></ul>
      <p class="mp-share-note" id="mp-share-note" data-i18n="share.note" hidden>Visible des pilotes inscrits à la mission (présent ou peut-être) ; effacé 30 jours après la mission.</p>
      <div class="ui-actions" id="mp-share-act" hidden><button type="button" class="ui-btn" id="mp-share-go" data-i18n="share.go" disabled>Partager</button></div>
    </section>
  </div>
</div>
<div class="ui-modal" id="ui-confirm" hidden role="dialog" aria-labelledby="ui-confirm-title" aria-modal="true">
  <div class="ui-backdrop" id="ui-confirm-backdrop"></div>
  <div class="ui-panel" role="document">
    <button type="button" class="ui-close" id="ui-confirm-close" data-i18n-aria="ui.close" aria-label="Fermer">×</button>
    <h2 class="ui-title" id="ui-confirm-title" data-i18n="wc.title">Effacer tout le travail ?</h2>
    <p class="ui-note" id="ui-confirm-text" data-i18n="wc.text">Le travail du Mission Commander et du Flight Leader est effacé : groupes, routes, calques, datacards, briefing, Recon Station, étapes de la check-list. Vos gabarits, vos presets, vos réglages et le théâtre restent ; « Restaurer » le rend.</p>
    <p class="ui-note" id="ui-confirm-miz" hidden></p>
    <div class="ui-actions">
      <button type="button" class="ui-btn" id="ui-confirm-cancel" data-i18n="ui.cancel">Annuler</button>
      <button type="button" class="ui-btn primary danger" id="ui-confirm-ok" data-i18n="wc.verb">Tout effacer</button>
    </div>
  </div>
</div>
<div class="ui-modal" id="mp-ask-modal" hidden role="dialog" aria-labelledby="mp-ask-title" aria-modal="true">
  <div class="ui-backdrop" id="mp-ask-backdrop"></div>
  <div class="ui-panel" role="document">
    <button type="button" class="ui-close" id="mp-ask-close" data-i18n-aria="ui.close" aria-label="Fermer">×</button>
    <h2 class="ui-title" id="mp-ask-title" data-i18n="ask.title">Vous avez déjà un travail en cours</h2>
    <p class="ui-note" id="mp-ask-has"></p>
    <ul class="mp-ask-l" id="mp-ask-list"></ul>
    <p class="ui-note" id="mp-ask-note"></p>
    <div class="ui-actions">
      <button type="button" class="ui-btn" id="mp-ask-cancel" data-i18n="ui.cancel">Annuler</button>
      <button type="button" class="ui-btn" id="mp-ask-replace" data-i18n="ask.replace">Remplacer mon travail</button>
      <button type="button" class="ui-btn primary" id="mp-ask-add"></button>
    </div>
  </div>
</div>
<div class="ui-modal" id="mp-prev-modal" hidden role="dialog" aria-labelledby="mp-prev-title" aria-modal="true">
  <div class="ui-backdrop" id="mp-prev-backdrop"></div>
  <div class="ui-panel" role="document">
    <button type="button" class="ui-close" id="mp-prev-close" data-i18n-aria="ui.close" aria-label="Fermer">×</button>
    <h2 class="ui-title" id="mp-prev-title" data-i18n="prev.title">Ouvrir un travail</h2>
    <button type="button" class="ui-btn primary mp-prev-b" id="mp-prev-file"><span data-i18n="prev.file">Choisir un fichier…</span><small data-i18n="prev.file2">Un travail sauvegardé (.json)</small></button>
    <button type="button" class="ui-btn mp-prev-b" id="mp-prev-back"><span data-i18n="prev.back">Revenir au travail d’avant</span><small id="mp-prev-what"></small></button>
    <div class="ui-actions"><button type="button" class="ui-btn" id="mp-prev-cancel" data-i18n="ui.cancel">Annuler</button></div>
  </div>
</div>
<div class="ui-modal" id="mp-evq-modal" hidden role="dialog" aria-labelledby="mp-evq-title" aria-modal="true">
  <div class="ui-backdrop" id="mp-evq-backdrop"></div>
  <div class="ui-panel" role="document">
    <button type="button" class="ui-close" id="mp-evq-close" data-i18n-aria="ui.close" aria-label="Fermer">×</button>
    <h2 class="ui-title" id="mp-evq-title"></h2>
    <p class="ui-note" id="mp-evq-has"></p>
    <button type="button" class="ui-btn mp-prev-b" id="mp-evq-mine"><span data-i18n="evq.mine">Reprendre mon travail partagé</span><small id="mp-evq-mine2"></small></button>
    <button type="button" class="ui-btn mp-prev-b" id="mp-evq-keep"><span data-i18n="evq.keep">Garder le travail en cours</span><small id="mp-evq-keep2"></small></button>
    <button type="button" class="ui-btn mp-prev-b" id="mp-evq-new"><span data-i18n="evq.new">Commencer un travail neuf</span><small id="mp-evq-new2"></small></button>
    <p class="ui-note" id="mp-evq-note" data-i18n="evq.note">Si vous le remplacez, le travail en cours reste sous « Ouvrir… ».</p>
    <div class="ui-actions"><button type="button" class="ui-btn" id="mp-evq-cancel" data-i18n="ui.cancel">Annuler</button></div>
  </div>
</div>
"""


# La section « Partager avec la mission » de la fenêtre du nom (visible dans une Ready Room seulement) : les classes et les valeurs de la maquette ; couleurs, police et rayon par les variables du thème du shell.
_SHARE_CSS = r"""
.mp-share[hidden], .mp-share [hidden] { display: none !important; }
.mp-share { margin-top: 18px; padding-top: 14px; border-top: 1px solid rgba(185,173,140,.28); }
.mp-share-h { font-family: var(--f-disp); text-transform: uppercase; letter-spacing: .12em; font-size: 13px; margin: 0 0 8px; opacity: .92; }
.mp-share-list { display: flex; flex-direction: column; gap: 6px; margin: 0 0 8px; padding: 0; list-style: none; }
.mp-share-row { display: grid; grid-template-columns: 24px 1fr; gap: 4px 10px; align-items: start; padding: 8px 10px; border: 1px solid rgba(185,173,140,.25); border-radius: var(--rad); cursor: pointer; }
.mp-share-row[aria-checked="true"] { border-color: var(--mp-sig-orange); background: rgba(0,0,0,.18); }
.mp-share-row input { grid-row: 1 / span 2; }       /* la case de 24 px sur les deux premières lignes : la rangée ne grandit pas */
.mp-share-when { font-size: 12px; opacity: .8; }
.mp-share-what { grid-column: 2; font-weight: 600; overflow-wrap: anywhere; }
.mp-share-what small { font-size: 12px; font-weight: 400; opacity: .75; }
.mp-share-mine { grid-column: 2; font-size: 12px; color: var(--mp-sig-orange); }
.mp-share-att { grid-column: 2; font-size: 12px; color: #f0a35a; }
[data-theme="cartes-jour"] .mp-share-att, [data-theme="archives-jour"] .mp-share-att { color: #7a3c02; }
.mp-share-row.mp-share-off { cursor: default; }
.mp-share-row.mp-share-off .mp-share-what { opacity: .75; }
.mp-share-note { font-size: 12px; opacity: .75; margin: 0 0 10px; }
.mp-share-none { font-size: 13px; opacity: .8; margin: 4px 0 0; }
.mp-share .ui-actions { margin-top: 0; }
"""


# Les deux fenêtres d'« Ouvrir sans perdre » : la feuille de la maquette, sous des noms propres. Quatre valeurs sont celles de la charte (C14) : le nom d'un vol en 16 px, la ligne décochée à .7, l'avertissement #8a4503 sous les deux thèmes de jour,
# la deuxième ligne des grands boutons à pleine opacité.
_OPEN_CSS = r"""
#mp-ask-modal .ui-panel { display: flex; flex-direction: column; }
#mp-ask-modal .ui-panel > * { flex: none; }
#mp-ask-modal [hidden] { display: none !important; }
#mp-ask-modal .ui-panel > .mp-ask-l { flex: 0 1 auto; min-height: 54px; overflow-y: auto; }       /* la liste défile, les boutons restent visibles */
.mp-ask-l { list-style: none; margin: 10px 0 0; padding: 0; border: 1px solid var(--rule, rgba(200,170,100,.35)); }
.mp-ask-l li + li { border-top: 1px solid rgba(200,170,100,.25); }
.mp-ask-l label { display: flex; gap: 12px; align-items: center; min-height: 52px; padding: 6px 12px; cursor: pointer; }
.mp-ask-l input { width: 22px; height: 22px; flex: none; margin: 0; }
.mp-ask-l b { display: block; font-size: 16px; letter-spacing: .5px; }
.mp-ask-l small { display: block; font-size: 13px; opacity: .85; margin-top: 2px; }
.mp-ask-l .mp-ask-off b, .mp-ask-l .mp-ask-off small.mp-ask-k { opacity: .7; }
.mp-ask-l .mp-ask-w { color: #f0a35a; opacity: 1; }
[data-theme="cartes-jour"] .mp-ask-l .mp-ask-w, [data-theme="archives-jour"] .mp-ask-l .mp-ask-w { color: #8a4503; }
#mp-ask-modal .mp-ask-l[hidden] + .ui-note { margin-top: 10px; }
#mp-prev-modal .mp-prev-b, #mp-evq-modal .mp-prev-b { display: block; width: 100%; text-align: left; margin-top: 10px; min-height: 56px; padding: 8px 14px !important; height: auto !important; white-space: normal; }
#mp-prev-modal .mp-prev-b small, #mp-evq-modal .mp-prev-b small { display: block; font-weight: 400; letter-spacing: 0; text-transform: none; font-size: 13px; opacity: 1; margin-top: 3px; }
#mp-evq-modal .mp-prev-b[hidden], #mp-evq-modal .ui-note[hidden] { display: none; }
#mp-evq-modal .mp-prev-b + .ui-note { margin-top: 12px; }
#mp-evq-modal .ui-title, #mp-evq-modal .ui-note, #mp-evq-modal .mp-prev-b small { overflow-wrap: anywhere; }       /* un titre de mission peut n'avoir aucune espace */
"""


def build_presets_merge():
    """La fonction de fusion des presets, délimitée par ses deux commentaires, terminée par un saut de ligne (le shell la porte dans build_block(), le Flight Configurator la reprend telle quelle)."""
    return PM_BEGIN + PRESETS_MERGE_JS + PM_END + '\n'


def build_block():
    """Le script du bloc, délimité par ses deux commentaires, terminé par un saut de ligne."""
    js = _JS.replace('@@PRESET_TYPES@@', PRESET_TYPES_JS).replace('@@TH_NAMES@@', json.dumps(TH_NAMES, ensure_ascii=False, separators=(',', ':')))
    return BLOCK_BEGIN + '\n' + build_presets_merge() + js + BLOCK_END + '\n'


def build_html():
    """La fenêtre du nom, précédée de son commentaire, terminée par un saut de ligne."""
    return HTML_BEGIN + '\n' + _HTML


def build_css():
    """Les variables de couleur et de police de ui_block et messages_block, thème par thème, posées sur les fenêtres du shell et sur #toast ; la feuille de la section de partage et celle des fenêtres d'« Ouvrir sans perdre »."""
    out = [CSS_BEGIN]
    for th, vs in THEME_VARS.items():
        out.append(', '.join('[data-theme="%s"] %s' % (th, sel) for sel in ('#mp-work-modal', '#ui-confirm', '#mp-ask-modal', '#mp-prev-modal', '#mp-evq-modal', '#toast')) + ' {')
        out.append('  ' + ' '.join('%s: %s;' % (k, v) for k, v in vs.items()))
        out.append('}')
    out.append(_SHARE_CSS.strip('\n'))
    out.append(_OPEN_CSS.strip('\n'))
    out.append(CSS_END)
    return '\n'.join(out) + '\n'


if __name__ == '__main__':
    print(f"[OK] bloc du fichier de travail : script {len(build_block())} caractères, fenêtre {len(build_html())}, feuille {len(build_css())}")
