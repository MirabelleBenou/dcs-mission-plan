#!/usr/bin/env python3
"""Bloc « TRAIT DE CÔTE » : data/coast.json lu et embarqué par le Route Planner (const COAST).

COAST = { théâtre: [ [ [lat, lon], … ], … ] } : les lignes de côte de chaque théâtre qui en a une (Nevada et Afghanistan n'en ont pas ;
MarianaIslandsWWII lit celle de MarianaIslands, dans le code du Route Planner). Le fichier est produit par tools/gen_coast.py ;
la provenance de chaque théâtre reste dans le fichier et n'est pas embarquée.
Pour tenir le budget du shell, chaque ligne est embarquée en différences (millièmes de degré, entiers : lat, lon, lat, lon…) et relue au chargement ;
COAST a la forme ci-dessus, aux mêmes valeurs que le fichier.

Usage (par le build) : from coast_block import build_block ; texte = build_block()
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, 'data', 'coast.json')


def load(path=PATH):
    if not os.path.isfile(path):
        raise SystemExit(f"[ERREUR] Entrée manquante : {path} (data/coast.json attendu)")
    with open(path, encoding='utf-8') as f:
        d = json.load(f)
    if not isinstance(d, dict) or not isinstance(d.get('lines'), dict) or not isinstance(d.get('provenance'), dict):
        raise SystemExit("[ERREUR] data/coast.json : « provenance » et « lines » attendus")
    for th, ls in d['lines'].items():
        if th not in d['provenance'] or not isinstance(ls, list) or not ls:
            raise SystemExit(f"[ERREUR] data/coast.json : {th} sans provenance ou sans ligne")
        for l in ls:
            if not (isinstance(l, list) and len(l) >= 3 and all(isinstance(p, list) and len(p) == 2 and all(isinstance(v, (int, float)) for v in p) for p in l)):
                raise SystemExit(f"[ERREUR] data/coast.json : ligne illisible dans {th}")
    return d


def delta(line):
    """[[lat, lon], …] → entiers en millièmes de degré, chaque couple en différence du précédent (le premier en différence de 0)."""
    out, pa, po = [], 0, 0
    for la, lo in line:
        a, o = round(la * 1000), round(lo * 1000)
        out += [a - pa, o - po]
        pa, po = a, o
    return out


_JS = """const COAST = (() => {
  const D = %s;
  const out = {};
  Object.keys(D).forEach(th => { out[th] = D[th].map(s => { let a = 0, o = 0; const l = []; for (let i = 0; i + 1 < s.length; i += 2) { a += s[i]; o += s[i + 1]; l.push([a / 1000, o / 1000]); } return l; }); });
  return out;
})();
"""


def build_block(d=None):
    d = d or load()
    packed = {th: [delta(l) for l in ls] for th, ls in d['lines'].items()}
    return _JS % json.dumps(packed, ensure_ascii=False, separators=(',', ':'))
