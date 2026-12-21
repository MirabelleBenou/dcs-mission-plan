#!/usr/bin/env python3
"""Bloc « LIRE UNE PARTIE D'UNE SAUVEGARDE » : lire, sans rien écrire, une clé du fichier de travail de la suite (dcs-mission-plan-work-v1).

Un fichier de travail est { format, …, keys: { <clé de stockage>: <texte JSON> } } (suite_file_block.py, écrit par le shell seul).
  workIs(o)        — vrai pour un objet de ce format dont keys est un objet
  workPart(o, key) — la valeur de keys[key] lue en JSON ; null si le fichier n'est pas un travail, si la clé manque ou si son texte ne se lit pas.
                     Pour le briefing (briefing_state_v2), à défaut l'ancien nom (khr26_briefing_state_v2), comme la règle de suiteFileKeys du shell.
Le bloc n'écrit jamais rien (ni stockage, ni écran) ; il est identique à l'octet dans le Route Planner, le Datacard Generator et le Flight Configurator,
et se place avant le bloc d'import commun (import_block.py), qui s'en sert.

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
"""


def build_block():
    """Le script du bloc, délimité par ses deux commentaires, terminé par un saut de ligne."""
    return BLOCK_BEGIN + _JS + BLOCK_END + '\n'


if __name__ == '__main__':
    print(f"[OK] bloc de lecture d'une sauvegarde : {len(build_block())} caractères")
