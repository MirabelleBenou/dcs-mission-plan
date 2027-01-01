#!/usr/bin/env python3
"""Bloc « INSCRITS DE LA MISSION » : les inscrits d'une mission de la Ready Room, proposés là où un nom de pilote se tape.
Écrit une fois, injecté tel quel dans le Datacard Generator (équipage d'une carte) et le Briefing Generator (« Équipage »).

Deux textes, identiques à l'octet dans les deux dist/ :
  build_block() — le script : les textes FR et EN, la table des appareils à plusieurs places, le bouton au bout du champ, la liste, l'écriture du nom
  build_css()   — la feuille : le bouton, la rangée du champ, la liste
  verify(html)  — le garde-fou de build

La liste vient du shell (window.parent.MP_RR_INSCRITS, suite_file_block.py) : hors Ready Room, sans mission rattachée ou sans inscrit, il n'y a pas de bouton et les champs sont ceux
d'avant. Elle reste en mémoire : elle ne s'écrit dans aucun travail, aucune clé, aucun fichier. Ce qui vient du serveur ne passe que par textContent et des attributs.
Le bouton est posé à côté du champ, qui n'est ni redessiné ni déplacé ; la liste est le composant commun (tbm, ui_block.py), sur un <select> que le bloc remplit à l'ouverture.

Le module appelle, après initFormMenus, insSetup({ lang, root, fields, places }) :
  lang()      'fr' | 'en'
  root        l'élément de l'éditeur qui contient les champs (il reste dans la page ; son contenu se redessine)
  fields()    les champs du pilote à l'écran : { input, label (le libellé de l'unité ou de la ligne), place (ce que la liste dit d'un nom placé là), type (l'appareil, ou '') }
  places(f)   les autres champs, remplis ou non, ceux de la même carte d'abord : { value, place }

Il lit aircraft_types_block.py (gameAircraftName).

Usage (par les builds) : from inscrits_block import build_block, build_css, verify
"""

import json
import os

BLOCK_BEGIN = '/* ===== INSCRITS DE LA MISSION ===== */'
BLOCK_END = '/* ===== FIN DES INSCRITS DE LA MISSION ===== */'
CSS_BEGIN = '/* ===== INSCRITS DE LA MISSION : feuille ===== */'
CSS_END = '/* ===== FIN DE LA FEUILLE DES INSCRITS ===== */'
TYPES_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'aircraft_types.json')

# Les textes, au caractère près. ins.mine0 : « Mon escadrille » sans indicatif ni désignation.
TEXTS = {
    'fr': {
        'ins.btn': 'Choisir parmi les inscrits',
        'ins.title': 'Inscrits · {0}',
        'ins.mine': 'Mon escadrille · {0}',
        'ins.mine0': 'Mon escadrille',
        'ins.others': 'Autres présents',
        'ins.present': 'Présents',
        'ins.maybe': 'Peut-être',
        'ins.unit': 'unité {0}',
        'ins.group': 'groupe {0}',
        'ins.here': '✓ {0}',
    },
    'en': {
        'ins.btn': 'Pick from the sign-ups',
        'ins.title': 'Sign-ups · {0}',
        'ins.mine': 'My squadron · {0}',
        'ins.mine0': 'My squadron',
        'ins.others': 'Others present',
        'ins.present': 'Present',
        'ins.maybe': 'Maybe',
        'ins.unit': 'unit {0}',
        'ins.group': 'group {0}',
        'ins.here': '✓ {0}',
    },
}

# Les appareils à plusieurs places (le nom du type dans un .miz) : un champ de la datacard y reçoit plusieurs noms
MULTI_SEAT = [
    'AH-64D_BLK_II', 'CH-47Fbl1', 'Mi-24P', 'Mi-8MT', 'OH58D', 'SA342L', 'SA342M', 'SA342Minigun', 'SA342Mistral', 'UH-1H',
    'C-101CC', 'C-101EB', 'C-130J-30', 'Christen Eagle II', 'F-14A-135-GR', 'F-14A-135-GR-Early', 'F-14A-95-GR', 'F-14B', 'F-14BU', 'F-15ESE',
    'F-4E-45MC', 'Hawk', 'L-39C', 'L-39ZA', 'MB-339A', 'MB-339APAN', 'Mirage-F1BE', 'MosquitoFBMkVI', 'TF-51D', 'Yak-52',
]

_CSS = r"""
/* le champ et son bouton : le champ n'est ni enveloppé ni déplacé, son parent devient une grille */
.ed-field.ins-f { display: grid; grid-template-columns: minmax(0, 1fr) 44px; column-gap: 6px; align-content: start; }
.ed-field.ins-f > label { grid-column: 1 / -1; }
.ed-field.ins-f > input { width: 100%; min-width: 0; }
.roster-pilot-row.ins-f { grid-template-columns: minmax(0, 2fr) 44px minmax(0, 1.5fr) 44px; align-items: center; }
@media (max-width: 479.98px) {
  .roster-pilot-row.ins-f { grid-template-columns: minmax(0, 1fr) 44px 44px; margin-bottom: 12px; }
  .roster-pilot-row.ins-f > .rp-callsign { grid-column: 1 / -1; grid-row: 2; }
  .roster-pilot-row.ins-f > [data-pilot-rm] { grid-column: 3; grid-row: 1; }
}
body #editor .ins-f.ins-f > button.ins-b.tbm-trigger.tbm-field {
  box-sizing: border-box !important; display: inline-flex; align-items: center; justify-content: center; align-self: center; justify-self: center;
  width: 44px !important; min-width: 44px !important; max-width: 44px; height: 44px !important; min-height: 44px !important;
  margin: 0 !important; padding: 0 !important; background-image: none !important; cursor: pointer;
}
body #editor .ins-f.ins-f > button.ins-b.tbm-trigger.tbm-field::before, body #editor .ins-f.ins-f > button.ins-b.tbm-trigger.tbm-field::after { content: none !important; display: none !important; }
button.ins-b > .tbm-lbl { display: none !important; }
button.ins-b > svg { width: 18px; height: 18px; flex: none; pointer-events: none; }
/* la liste : un titre de mission ou un nom de groupe long passe à la ligne ; un nom ne se coupe pas, c'est la note de droite qui passe à la ligne (!important : la liste commune écrit sa largeur minimale en ligne) */
.tbm-panel.tbm-p-field[id^="tbm-panel-ins-"] { min-width: min(300px, calc(100vw - 16px)) !important; max-width: min(340px, calc(100vw - 16px)); }
.tbm-panel[id^="tbm-panel-ins-"] .tbm-opt { white-space: normal; padding-top: 4px; padding-bottom: 4px; }
.tbm-panel[id^="tbm-panel-ins-"] :is(.tbm-txt, .tbm-note, .tbm-head) { min-width: 0; overflow-wrap: anywhere; }
.tbm-panel[id^="tbm-panel-ins-"] .tbm-txt { flex: 0 0 auto; max-width: 60%; }
"""

_ICON = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">'
         '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c0-3.6 2.9-6 6.5-6s6.5 2.4 6.5 6"/><path d="M16 4.8a3.5 3.5 0 010 6.4M18 14.4c2.1.8 3.5 2.8 3.5 5.6"/></svg>')

_JS = r"""
const INS_KEY = 'mp_mission_v1';
const INS_SEATS_MAX = 4;       /* les noms d'un champ d'appareil à plusieurs places, au plus : ensuite le nouveau remplace le dernier */
const INS = { cfg: null, data: null, tok: 0, n: 0 };       /* data : { titre, inscrits } du shell, ou null (pas de bouton) */
function insT(key, v) {
  const s = INS_TEXTS[INS.cfg.lang() === 'en' ? 'en' : 'fr']['ins.' + key];
  return s.replace('{0}', () => (v === undefined ? '' : String(v)));
}
/* Reconnaître un nom : espaces resserrés, sans la casse ; un champ se découpe sur « / » entouré d'espaces, seulement là */
function insTight(s) { return String(s).replace(/\s+/g, ' ').trim(); }
function insNorm(s) { return insTight(s).toLowerCase(); }
function insParts(value) { return (' ' + insTight(value) + ' ').split(/ \/(?= )/).map(x => x.trim()).filter(x => x !== ''); }
function insHas(value, nom) { const n = insNorm(nom); return insNorm(value) === n || insParts(value).some(p => insNorm(p) === n); }
/* Ce que le champ devient quand un nom est touché */
function insWrite(value, nom, multi) {
  const n = insNorm(nom);
  if (insNorm(value) === n) return '';
  if (!multi) return nom;
  const parts = insParts(value), rest = parts.filter(p => insNorm(p) !== n);
  if (rest.length !== parts.length) return rest.join(' / ');
  return (parts.length >= INS_SEATS_MAX ? parts.slice(0, -1) : parts).concat(nom).join(' / ');
}
/* Les groupes de la liste, dans l'ordre de la fiche ; un groupe vide ne paraît pas */
function insGroups(list) {
  const me = list.find(p => p.moi), sq = me && me.escadrille;
  const present = list.filter(p => p.etat === 'present'), maybe = list.filter(p => p.etat === 'maybe');
  let out;
  if (!sq) out = [[insT('present'), present], [insT('maybe'), maybe]];
  else {
    const mine = p => !!p.escadrille && p.escadrille.callsign === sq.callsign && p.escadrille.designation === sq.designation, name = sq.callsign || sq.designation;
    out = [[name ? insT('mine', name) : insT('mine0'), present.filter(mine)], [insT('others'), present.filter(p => !mine(p))], [insT('maybe'), maybe]];
  }
  return out.filter(g => g[1].length);
}
/* À droite d'un nom, le premier qui vaut : « ✓ » et la place (il est dans ce champ), la place (il est ailleurs), ses appareils, rien */
function insRight(p, f) {
  if (insHas(f.input.value, p.nom)) return insT('here', f.place);
  const other = INS.cfg.places(f).find(x => insHas(x.value, p.nom));
  if (other) return other.place;
  return p.types.slice(0, 2).map(gameAircraftName).join(' · ') + (p.types.length > 2 ? ' +' + (p.types.length - 2) : '');
}
function insField(input) { return INS.cfg.fields().find(f => f.input === input) || null; }
/* Les options du <select>, refaites à chaque ouverture : les textes de droite suivent ce qui est tapé */
function insFill(sel) {
  const f = insField(sel._insInput);
  sel.textContent = '';
  if (!f || !INS.data) return;
  insGroups(INS.data.inscrits).forEach(g => {
    const group = document.createElement('optgroup');
    group.label = g[0];
    g[1].forEach(p => {
      const o = document.createElement('option'), right = insRight(p, f);
      o.value = p.nom;
      o.textContent = p.nom;
      if (right) o.setAttribute('data-right', right);
      group.appendChild(o);
    });
    sel.appendChild(group);
  });
  sel.selectedIndex = -1;       /* rien de choisi : le même nom se touche de nouveau */
}
/* Toucher un nom écrit dans le champ comme une frappe : l'enregistrement et l'aperçu suivent leur chemin */
function insPick(sel) {
  const k = sel.selectedIndex, nom = k >= 0 && sel.options[k] ? sel.options[k].value : '';
  sel.selectedIndex = -1;
  const input = sel._insInput, f = nom && input.isConnected ? insField(input) : null;
  if (!f) return;
  input.value = insWrite(input.value, nom, INS_MULTI.indexOf(f.type) >= 0);
  input.dispatchEvent(new Event('input', { bubbles: true }));
  input.dispatchEvent(new Event('change', { bubbles: true }));
}
function insAdd(f) {
  const sel = document.createElement('select'), host = f.input.parentNode;
  sel.id = 'ins-' + (++INS.n);
  sel.className = 'ins-b';
  sel.setAttribute('data-ins', '');
  sel._insInput = f.input;
  sel.addEventListener('input', e => e.stopPropagation());       /* les écouteurs de l'éditeur ne voient que le champ */
  sel.addEventListener('change', e => { e.stopPropagation(); insPick(sel); });
  host.classList.add('ins-f');
  host.insertBefore(sel, f.input.nextSibling);
  tbmAttach(sel, () => insT('title', INS.data ? INS.data.titre : ''), 'field');       /* le titre de la liste ; le nom du bouton est à part */
  const btn = TBM.map.get(sel).btn, name = document.createElement('span');
  name.id = sel.id + '-name';
  name.hidden = true;
  btn.insertAdjacentHTML('beforeend', INS_ICON);
  btn.appendChild(name);
  btn.setAttribute('aria-labelledby', name.id);
  return sel;
}
function insDrop(sel) {
  const m = TBM.map.get(sel), host = sel.parentNode;
  if (m) tbmForget(m);
  sel.remove();
  if (host) host.classList.remove('ins-f');
}
/* Les boutons suivent les champs à l'écran et la liste : ils paraissent et partent sans toucher aux champs (la frappe, le focus et le curseur restent) */
function insPaint() {
  const kept = new Set();
  (INS.data ? INS.cfg.fields() : []).forEach(f => {
    let sel = Array.prototype.find.call(f.input.parentNode.children, x => x.hasAttribute('data-ins') && x._insInput === f.input);
    if (!sel) sel = insAdd(f);
    kept.add(sel);
    const name = document.getElementById(sel.id + '-name'), text = insT('btn') + ' — ' + f.label;
    if (name && name.textContent !== text) name.textContent = text;
  });
  INS.cfg.root.querySelectorAll('select[data-ins]').forEach(sel => { if (!kept.has(sel)) insDrop(sel); });
}
function insSet(data) {
  if (JSON.stringify(data) === JSON.stringify(INS.data)) return;
  if (TBM.cur && TBM.cur.sel.hasAttribute('data-ins')) tbmClose(false);
  INS.data = data;
  insPaint();
}
/* La liste du shell ; une réponse arrivée après un changement de mission est ignorée */
async function insLoad() {
  if (!INS.cfg) return;       /* avant insSetup : sans effet */
  const tok = ++INS.tok;
  let data = null;
  try { if (window.parent !== window && window.parent.MP_RR_INSCRITS) data = await window.parent.MP_RR_INSCRITS.list(); } catch (e) { data = null; }
  if (tok === INS.tok) insSet(data);
}
function insSetup(cfg) {
  INS.cfg = cfg;
  new MutationObserver(() => insPaint()).observe(cfg.root, { childList: true, subtree: true });
  ['click', 'keydown'].forEach(ev => cfg.root.addEventListener(ev, e => {       /* en capture : les options sont là avant que la liste s'ouvre */
    const btn = e.target.closest ? e.target.closest('button.ins-b') : null;
    if (btn) insFill(btn.nextElementSibling);
  }, true));
  cfg.root.addEventListener('input', () => { if (INS.data) insPaint(); });       /* le nom d'un bouton suit l'indicatif de sa ligne */
  window.addEventListener('storage', e => { if (e.key === INS_KEY || e.key === null) { insSet(null); insLoad(); } });
  insLoad();
}
"""


def _check_types():
    """La table des appareils à plusieurs places ne nomme que des types de data/aircraft_types.json ; SystemExit sinon."""
    with open(TYPES_PATH, encoding='utf-8') as f:
        data = json.load(f)
    unknown = [t for t in MULTI_SEAT if t not in data['helicopters'] + data['planes']]
    if unknown:
        raise SystemExit('[ERREUR] inscrits_block : des appareils à plusieurs places ne sont pas dans data/aircraft_types.json : %s' % ', '.join(unknown))


def _js(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')


def build_block():
    """Le script du bloc, délimité par ses deux commentaires, terminé par un saut de ligne."""
    _check_types()
    head = '\nconst INS_TEXTS = %s;\nconst INS_MULTI = %s;\nconst INS_ICON = %s;' % (_js(TEXTS), _js(MULTI_SEAT), _js(_ICON))
    return BLOCK_BEGIN + head + _JS + BLOCK_END + '\n'


def build_css():
    """La feuille du bloc, délimitée par ses deux commentaires, terminée par un saut de ligne."""
    return CSS_BEGIN + _CSS + CSS_END + '\n'


def verify(html):
    """Garde-fou de build, par module : le bloc (feuille et script) est dans le livrable, tel quel et une fois ; insSetup y est appelée une fois ; textes FR et EN de mêmes clés."""
    if html.count(build_css()) != 1 or html.count(build_block()) != 1:
        raise SystemExit('[ERREUR] inscrits de la mission : bloc absent du livrable, modifié ou en double')
    if html.count('insSetup({') != build_block().count('insSetup({') + 1:
        raise SystemExit("[ERREUR] inscrits de la mission : insSetup n'est pas appelée exactement une fois")
    if sorted(TEXTS['fr']) != sorted(TEXTS['en']):
        raise SystemExit("[ERREUR] inscrits de la mission : les textes FR et EN n'ont pas les mêmes clés")
    print('[OK] inscrits de la mission : bloc identique (%d caractères), %d appareils à plusieurs places' % (len(build_block()), len(MULTI_SEAT)))


if __name__ == '__main__':
    print(f'[OK] bloc des inscrits : {len(build_block())} caractères, feuille {len(build_css())} caractères')
