#!/usr/bin/env python3
"""Bloc « AÉRODROMES DE DCS » : la table AIRFIELDS (airfields.json), airfieldsOf, et la règle des extrémités d'une route appliquée à ses points, une seule source pour le Route Planner et le Datacard Generator.

airfields.json : { "format": "dcs-airfields-v1", "theatres": { "<théâtre>": [ ["Nom", lat, lon, "a" | "h"], … ] } } (noms et positions, pydcs, LGPL-3.0).
Le texte JavaScript exige dans la page llToDcs et TM_PARAMS (bloc des projections) et gsEndName, gsPassName, nextName (bloc des groupes partagés).

Usage (par les builds) : from airfields_block import build_block ; texte = build_block()
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
AIRFIELDS_PATH = os.path.join(HERE, 'airfields.json')

BLOCK_BEGIN = '/* ===== AÉRODROMES DE DCS ===== */'
BLOCK_END = '/* ===== FIN DES AÉRODROMES DE DCS ===== */'

_JS = r"""
const AIRFIELDS = __AIRFIELDS__;       /* par théâtre : [ nom, lat, lon, 'a' (aérodrome) | 'h' (hélistation) ] */
function airfieldsOf(theatre) { return Object.prototype.hasOwnProperty.call(AIRFIELDS, theatre) ? AIRFIELDS[theatre] : null; }
/* Tous les aérodromes du théâtre, avec ou sans place, aux coordonnées du jeu : { name, x, y } ; null sans projection du théâtre ou sans aérodromes */
function afGamePoints(theatre) {
  const list = airfieldsOf(theatre);
  if (!list || !Object.prototype.hasOwnProperty.call(TM_PARAMS, theatre)) return null;
  return list.map(a => { const c = llToDcs(theatre, a[1], a[2]); return { name: a[0], x: c.x, y: c.y }; });
}
/* points : ceux d'une route, { name, lat, lon }. Le point i vient d'être posé ou déplacé (was : sa position d'avant { lat, lon }, null s'il est neuf) : au premier et au dernier rang, il prend le nom que gsEndName lui donne */
function afNameEnd(theatre, points, i, was) {
  const p = points[i], list = p && (i === 0 || i === points.length - 1) ? afGamePoints(theatre) : null;
  if (!list) return;
  const name = gsEndName(list, p.name, was ? llToDcs(theatre, was.lat, was.lon) : null, llToDcs(theatre, p.lat, p.lon), nextName(points, i));
  if (name !== p.name) p.name = name;
}
/* Le point i était le dernier et la route continue après lui (gsPassName) ; jamais le premier */
function afNamePass(theatre, points, i) {
  const p = points[i], list = p && i > 0 ? afGamePoints(theatre) : null;
  if (!list) return;
  const name = gsPassName(list, p.name, llToDcs(theatre, p.lat, p.lon), nextName(points, i));
  if (name !== p.name) p.name = name;
}
"""


def airfields():
    """La table « theatres » d'airfields.json, vérifiée."""
    if not os.path.isfile(AIRFIELDS_PATH):
        raise SystemExit(f"[ERREUR] Entrée manquante : {AIRFIELDS_PATH} (airfields.json attendu à la racine du dépôt)")
    with open(AIRFIELDS_PATH, encoding='utf-8') as f:
        af = json.load(f)
    if not isinstance(af, dict) or af.get('format') != 'dcs-airfields-v1' or not isinstance(af.get('theatres'), dict):
        raise SystemExit("[ERREUR] airfields.json : le format doit être « dcs-airfields-v1 » avec une table « theatres »")
    for th, lst in af['theatres'].items():
        for a in lst:
            if not (isinstance(a, list) and len(a) == 4 and isinstance(a[0], str) and isinstance(a[1], (int, float))
                    and isinstance(a[2], (int, float)) and a[3] in ('a', 'h')):
                raise SystemExit(f"[ERREUR] airfields.json : entrée illisible dans {th} : {a!r}")
    return af['theatres']


def build_block():
    """Le texte du bloc, délimité par ses deux commentaires, terminé par un saut de ligne."""
    table = json.dumps(airfields(), ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    return BLOCK_BEGIN + _JS.replace('__AIRFIELDS__', table) + BLOCK_END + '\n'


if __name__ == '__main__':
    txt = build_block()
    print(f"[OK] bloc des aérodromes : {len(txt)} caractères")
