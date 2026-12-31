#!/usr/bin/env python3
"""Génère data/ships.json : les navires de DCS où un vol peut partir, pour le Flight Configurator.

Usage : python3 -B tools/gen_ships.py <dossier downloads/ships de DCS Airfield Charts> <data/tables/ships.json de dcs-mission-generator> [data/ships.json]
                                   [--charts-commit <sha>] [--generator-commit <sha>]

Deux dépôts publics, lus tels quels : DCS Airfield Charts donne les ponts (`decks.json`, format `dcs-decks-v1` : contours, places relevées en jeu), dcs-mission-generator les types de navires à pont
(noms FR et EN, sorte de pont, avions admis par sorte, nombre de places). Les avions volables viennent de data/aircraft_types.json du dépôt. Le commit de chaque dépôt est celui du dépôt qui porte le
fichier (git rev-parse HEAD), ou celui que dit l'option. L'outil s'arrête sur ce qu'il ne sait pas lire (un format, un champ, une sorte, un nom de place inconnus) : une table à moitié lue n'est pas écrite.

Le fichier rendu est compact et stable (clés triées, aucun espace, nombres écrits comme les sources les donnent) : deux fabrications de suite donnent le même fichier, à l'octet.
  { "source": "<la ligne source de Charts> ; dcs-airfield-charts <commit> ; dcs-mission-generator <commit>",
    "types":  { "<type DCS>": { "fr", "en", "kind": "catapult" | "arrested" | "ramp" | "flat" | "pad", "places": <nombre>, "plan": "<id du plan>" (absent : pas de plan) }, … },
    "planes": { "<sorte>": [ <les types d'avions volables admis sur cette sorte de pont> ], … },     un hélicoptère va sur tous les ponts
    "mi24":   { "none": [ <types où DCS n'a posé aucun Mi-24P> ], "one": [ <types où il n'en a posé qu'un> ] },
    "plans":  { "<id>": { "outline": [[avant, tribord], …], "island": [ … ], "runway": { "polygon", "centerline" } (si le pont en a une), "lines": [ [sorte, points], … ], "lifts": [ … ],
                          "pads": [ [avant, tribord, rayon], … ], "aircraft": "<l'avion avec lequel les places d'avion ont été relevées>" (absent : aucune),
                          "heli": [ [nom, avant, tribord, numéro de mission | null], … ], "plane": [ … ], "other": [ [avant, tribord], … ] }, … } }
  Les positions sont en mètres depuis le point du navire : avant positif vers l'étrave, tribord positif à tribord.
"""
import json
import os
import re
import subprocess
import sys

FORMAT_DECKS = 'dcs-decks-v1'
KINDS = ('catapult', 'arrested', 'ramp', 'flat', 'pad')
LINE_KINDS = ('tram', 'ski_jump', 'catapult', 'wire')
DECK_KEYS = {'id', 'dcs_types', 'code', 'title', 'deck_height', 'length', 'outline', 'island', 'runway', 'lines', 'lifts', 'pads', 'labels', 'helicopter_spots', 'aircraft', 'aircraft_spots', 'other_aircraft_spots'}
DECK_OPTIONAL = {'runway'}
SPOT_KEYS = {'spot', 'ahead', 'starboard', 'mission_number', 'heading'}
F14_AS = 'F-14B'       # les variantes volables du F-14 sont admises comme lui

# Ce que DCS a montré avec le Mi-24P : vu dans DCS 2.9.32.30490, le 31 décembre 2026. Aucun posé sur ces navires ; un seul à la fois sur ceux de MI24_ONE. Les types sont nommés un à un :
# un type de plus dans une source n'a pas été essayé, et rien ne s'en dit.
MI24_NONE = ('Essex', 'Type_071',
             'CHAP_Project22160', 'CastleClass_01', 'HandyWind', 'MOSCOW', 'NEUSTRASH', 'PERRY', 'PIOTR', 'Seawise_Giant', 'Ship_Tilde_Supply', 'TICONDEROG', 'Type_052B', 'Type_052C', 'Type_054A',
             'USS_Arleigh_Burke_IIa', 'leander-gun-achilles', 'leander-gun-andromeda', 'leander-gun-ariadne', 'leander-gun-condell', 'leander-gun-lynch')
MI24_ONE = ('atconveyor',)


def die(msg):
    sys.stderr.write('[ERREUR] ' + msg + '\n')
    sys.exit(1)


def git_commit(path):
    r = subprocess.run(['git', '-C', os.path.dirname(os.path.abspath(path)), 'rev-parse', 'HEAD'], capture_output=True, text=True)
    sha = r.stdout.strip()
    return sha if r.returncode == 0 and re.fullmatch(r'[0-9a-f]{40}', sha) else ''


def read_json(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def num(v, where):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        die('%s : nombre attendu, %r' % (where, v))
    return v


def point(v, where):
    if not isinstance(v, list) or len(v) != 2:
        die('%s : point [avant, tribord] attendu, %r' % (where, v))
    return [num(v[0], where), num(v[1], where)]


def points(v, where, least=2):
    if not isinstance(v, list) or len(v) < least:
        die('%s : au moins %d points attendus' % (where, least))
    return [point(p, where) for p in v]


def spots(v, letter, where):
    if not isinstance(v, list):
        die(where + ' : liste de places attendue')
    out, names, numbers = [], set(), set()
    for s in v:
        if not isinstance(s, dict) or set(s) - SPOT_KEYS:
            die('%s : place illisible, %r' % (where, s))
        name, n = s.get('spot'), s.get('mission_number')
        if not isinstance(name, str) or not re.fullmatch(letter + r'[1-9][0-9]*', name) or name in names:
            die('%s : nom de place %r' % (where, name))
        if n is not None and (isinstance(n, bool) or not isinstance(n, int) or n < 1 or n in numbers):
            die('%s : numéro de mission %r (%s)' % (where, n, name))
        names.add(name)
        if n is not None:
            numbers.add(n)
        out.append([name, num(s.get('ahead'), where), num(s.get('starboard'), where), n])
    return out


def plan_of(d, where):
    unknown = set(d) - DECK_KEYS
    missing = DECK_KEYS - DECK_OPTIONAL - set(d)
    if unknown or missing:
        die('%s : champs inconnus %s, champs absents %s' % (where, sorted(unknown), sorted(missing)))
    lines = []
    for ln in d['lines']:
        if not isinstance(ln, dict) or set(ln) != {'kind', 'points'} or ln['kind'] not in LINE_KINDS:
            die('%s : ligne illisible, %r' % (where, ln))
        lines.append([ln['kind'], points(ln['points'], where)])
    pads = []
    for p in d['pads']:
        if not isinstance(p, list) or len(p) != 3:
            die('%s : cercle [avant, tribord, rayon] attendu, %r' % (where, p))
        pads.append([num(p[0], where), num(p[1], where), num(p[2], where)])
    out = {'outline': points(d['outline'], where, 3), 'island': [points(p, where, 3) for p in d['island']], 'lines': lines, 'lifts': [points(p, where, 3) for p in d['lifts']], 'pads': pads,
           'heli': spots(d['helicopter_spots'], 'H', where), 'plane': spots(d['aircraft_spots'], 'A', where), 'other': [point(p, where) for p in d['other_aircraft_spots']]}
    if 'runway' in d:
        r = d['runway']
        if not isinstance(r, dict) or set(r) != {'polygon', 'centerline'}:
            die(where + ' : piste oblique illisible')
        out['runway'] = {'polygon': points(r['polygon'], where, 3), 'centerline': points(r['centerline'], where)}
    if d['aircraft'] is not None:
        if not isinstance(d['aircraft'], str) or not d['aircraft'].strip():
            die('%s : appareil %r' % (where, d['aircraft']))
        out['aircraft'] = d['aircraft']
    elif out['plane']:
        die(where + ' : des places d\'avion sans appareil')
    return out


def build(charts, generator, flyable, charts_commit, generator_commit):
    decks = read_json(os.path.join(charts, 'decks.json'))
    if decks.get('format') != FORMAT_DECKS or not isinstance(decks.get('decks'), list) or not isinstance(decks.get('source'), str) or not decks['source'].strip():
        die('decks.json : format %r ou ligne source inattendus' % decks.get('format'))
    gen = read_json(generator)
    if not isinstance(gen.get('types'), dict) or not isinstance(gen.get('decks'), dict):
        die('ships.json du générateur : « types » et « decks » attendus')
    if set(gen['decks']) != set(KINDS):
        die('sortes de pont inattendues : %s' % sorted(gen['decks']))
    fly = read_json(flyable)
    planes = fly['planes']
    types = {}
    for ty, t in gen['types'].items():
        if 'deck' not in t:
            continue
        kind, places, name = t['deck'], t.get('places'), t.get('name')
        if kind not in KINDS:
            die('%s : sorte de pont inconnue %r' % (ty, kind))
        if isinstance(places, bool) or not isinstance(places, int) or places < 1:
            die('%s : nombre de places %r' % (ty, places))
        if not isinstance(name, dict) or not all(isinstance(name.get(k), str) and name[k].strip() for k in ('fr', 'en')):
            die('%s : noms FR et EN attendus, %r' % (ty, name))
        types[ty] = {'fr': name['fr'], 'en': name['en'], 'kind': kind, 'places': places}
    admitted = {}
    for kind in KINDS:
        out = [p for p in planes if p in gen['decks'][kind]]
        if F14_AS in out:
            out += [p for p in planes if p.startswith('F-14') and p not in out]
        admitted[kind] = sorted(out)
    plans = {}
    for d in decks['decks']:
        pid = d.get('id')
        if not isinstance(pid, str) or not pid or pid in plans:
            die('plan sans identifiant ou en double : %r' % pid)
        if not isinstance(d.get('dcs_types'), list) or not d['dcs_types']:
            die(pid + ' : dcs_types attendu')
        for ty in d['dcs_types']:
            if ty not in types:
                die('%s : le type %s n\'est pas un navire à pont du générateur' % (pid, ty))
            if 'plan' in types[ty]:
                die('%s : le type %s a déjà un plan' % (pid, ty))
            types[ty]['plan'] = pid
        plans[pid] = plan_of(d, pid)
    missing = [ty for ty in MI24_NONE + MI24_ONE if ty not in types]
    if missing:
        die('types essayés avec le Mi-24P absents de la source : %s' % missing)
    src = '%s ; dcs-airfield-charts %s ; dcs-mission-generator %s' % (decks['source'], charts_commit, generator_commit)
    return {'source': src, 'types': types, 'planes': admitted, 'mi24': {'none': sorted(MI24_NONE), 'one': sorted(MI24_ONE)}, 'plans': plans}


def main(argv):
    opts, args, i = {}, [], 0
    while i < len(argv):
        if argv[i] in ('--charts-commit', '--generator-commit'):
            opts[argv[i]] = argv[i + 1] if i + 1 < len(argv) else ''
            i += 2
            continue
        args.append(argv[i])
        i += 1
    if len(args) < 2 or len(args) > 3:
        die('usage : gen_ships.py <dossier downloads/ships> <ships.json du générateur> [sortie] [--charts-commit <sha>] [--generator-commit <sha>]')
    charts, generator = args[0], args[1]
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = args[2] if len(args) > 2 else os.path.join(root, 'data', 'ships.json')
    commits = []
    for flag, path, what in (('--charts-commit', os.path.join(charts, 'decks.json'), 'Charts'), ('--generator-commit', generator, 'dcs-mission-generator')):
        c = opts.get(flag) or git_commit(path)
        if not c:
            die('commit de %s introuvable : le fichier n\'est pas dans un dépôt git, donnez %s <sha>' % (what, flag))
        commits.append(c)
    doc = build(charts, generator, os.path.join(root, 'data', 'aircraft_types.json'), commits[0], commits[1])
    text = json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n'
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    print('[OK] %s : %d types de navires, %d plans, %d octets' % (out, len(doc['types']), len(doc['plans']), len(text.encode('utf-8'))))


if __name__ == '__main__':
    main(sys.argv[1:])
