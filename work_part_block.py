#!/usr/bin/env python3
"""Bloc « LIRE UNE PARTIE D'UNE SAUVEGARDE » : lire, sans rien écrire, une clé du fichier de travail de la suite (dcs-mission-plan-work-v1).

Un fichier de travail est { format, …, keys: { <clé de stockage>: <texte JSON> } } (suite_file_block.py, écrit par le shell seul).
  workIs(o)        — vrai pour un objet de ce format dont keys est un objet
  workPart(o, key) — la valeur de keys[key] lue en JSON ; null si le fichier n'est pas un travail, si la clé manque ou si son texte ne se lit pas.
                     Pour le briefing (briefing_state_v2), à défaut l'ancien nom (khr26_briefing_state_v2), comme la règle de suiteFileKeys du shell.
  workRoutes(o)    — le jeu de routes d'une sauvegarde, sous la forme d'un fichier dcs-route-set-v1 : { format, active, theatre, units, navDisplay, groundSpeed, speedMargin, legBoxes, turnBank, routes } ;
                     les routes sont celles de route_set_v1 (ou la seule route de route_state_v1 sans jeu), la route active y prend le nom, les points et la date de route_state_v1 quand il s'y lit
                     (route_state_v1 fait foi pour elle), les unités et les réglages de cap sont ceux de route_state_v1, en tête. Les références et l'interface n'y sont pas. null sans route à points.
  workBriefing(o)  — le briefing d'une sauvegarde (briefing_state_v2) ; null s'il manque, ne se lit pas comme un briefing, ou est vide (ni opération, mission, date, objectif, ni phase).
Le bloc n'écrit jamais rien (ni stockage, ni écran) ; il est identique à l'octet dans le Route Planner, le Datacard Generator, le Flight Configurator et le Briefing Generator,
et se place avant le bloc d'import commun (import_block.py), qui s'en sert (le Briefing Generator, qui n'a pas ce bloc, le porte seul).

Usage (par les builds) : from work_part_block import build_block ; texte = build_block()
"""

BLOCK_BEGIN = '/* ===== PARTIE D\'UNE SAUVEGARDE DU TRAVAIL ===== */'
BLOCK_END = '/* ===== FIN DE LA PARTIE D\'UNE SAUVEGARDE ===== */'

_JS = r"""
const WORK_PART_FORMAT = 'dcs-mission-plan-work-v1';
const WORK_PART_BRIEFING = 'briefing_state_v2', WORK_PART_OLD_BRIEFING = 'khr26_briefing_state_v2';
function workIs(o) {
  return !!o && typeof o === 'object' && !Array.isArray(o) && o.format === WORK_PART_FORMAT && !!o.keys && typeof o.keys === 'object' && !Array.isArray(o.keys);
}
function workPart(o, key) {
  if (!workIs(o)) return null;
  const has = k => Object.prototype.hasOwnProperty.call(o.keys, k);
  let raw = has(key) ? o.keys[key] : undefined;
  if (typeof raw !== 'string' && key === WORK_PART_BRIEFING && has(WORK_PART_OLD_BRIEFING)) raw = o.keys[WORK_PART_OLD_BRIEFING];
  if (typeof raw !== 'string') return null;
  try { return JSON.parse(raw); } catch (e) { return null; }
}
function workObj(x) { return !!x && typeof x === 'object' && !Array.isArray(x); }
function workRoutes(o) {
  const set = workPart(o, 'route_set_v1'), st = workPart(o, 'route_state_v1');
  const stOk = workObj(st) && st.format === 'dcs-route-v1' && Array.isArray(st.points);
  let routes = workObj(set) && set.format === 'dcs-route-set-v1' && Array.isArray(set.routes) ? set.routes.map(r => workObj(r) ? Object.assign({}, r) : r) : [];
  let active = Number.isInteger(set && set.active) && set.active >= 0 && set.active < routes.length ? set.active : 0;
  if (!routes.length && stOk) { routes = [{ name: st.name, points: st.points, theatre: st.theatre }]; active = 0; }
  if (stOk && workObj(routes[active])) {
    const a = routes[active];
    a.name = st.name; a.points = st.points;
    if (typeof st.missionDate === 'string' && st.missionDate !== '') a.missionDate = st.missionDate;
  }
  if (!routes.some(r => workObj(r) && Array.isArray(r.points) && r.points.length)) return null;
  const out = { format: 'dcs-route-set-v1', active: active, routes: routes };
  if (stOk) ['theatre', 'units', 'navDisplay', 'groundSpeed', 'speedMargin', 'legBoxes', 'turnBank'].forEach(k => { if (st[k] !== undefined) out[k] = st[k]; });
  return out;
}
function workBriefing(o) {
  const b = workPart(o, WORK_PART_BRIEFING);
  if (!workObj(b) || !workObj(b.meta) || !Array.isArray(b.phases)) return null;
  const txt = v => typeof v === 'string' && v.trim() !== '';
  const objs = workObj(b.mission) && Array.isArray(b.mission.objectives) ? b.mission.objectives.length : 0;
  return txt(b.meta.operation) || txt(b.meta.mission) || txt(b.meta.date) || b.phases.length || objs ? b : null;
}
"""


def build_block():
    """Le script du bloc, délimité par ses deux commentaires, terminé par un saut de ligne."""
    return BLOCK_BEGIN + _JS + BLOCK_END + '\n'


if __name__ == '__main__':
    print(f"[OK] bloc de lecture d'une sauvegarde : {len(build_block())} caractères")
