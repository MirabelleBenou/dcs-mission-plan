#!/usr/bin/env python3
"""Rend data/threats.json : les systèmes de défense aérienne du jeu, rangés par tools/threat_systems.json (la table tenue à la main),
avec pour chacun la portée de tir et de détection la plus grande de ses pièces, lues dans pydcs 1.0.0 (dcs/vehicles.py, classe AirDefence :
detection_range et threat_range de chaque type, en mètres), et la portée et le plafond de la fiche du DCS Threats Guide de Goldwolf.
pydcs se lit en texte, jamais importé ni exécuté.

Puis tools/threats_jeu.json (format dcs-threats-game-v1, les valeurs que déclare le jeu) : pour chaque système qu'il porte, detect_m, fire_m,
ceiling_m et floor_m sont les siens ; un système qu'il ne porte pas garde le calcul ci-dessus et floor_m null. Les blocs goldwolf, whiskey et gap
restent ceux du calcul ci-dessus (le recoupement ; gap se mesure sur la portée de pydcs).

Usage : python3 tools/gen_threats.py <dossier racine de pydcs 1.0.0> tools/threat_systems.json data/threats.json [tools/threats_jeu.json]
"""
import ast
import json
import os
import sys

GAME_FORMAT = 'dcs-threats-game-v1'
GAME_KEYS = ('detect_m', 'fire_m', 'ceiling_m', 'floor_m')
DEFAULT_GAME = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'threats_jeu.json')
SOURCE_REST = ("pydcs 1.0.0 (LGPL-3.0-or-later) — dcs/vehicles.py, AirDefence: the grouping of the unit types into systems, and the "
               "detection_range and threat_range of the systems the game table does not hold; Goldwolf, DCS Threats Guide (beta v1, 17 August 2026), "
               "the ceiling of the Flak 38, credited to its author.")
SENSOR_HEIGHT_M = {"search": 10, "fire-control": 5, "shooter": 2}
GAP_THRESHOLD = 0.1
KINDS = ('sam', 'aaa', 'radar')
BASE_CLASS = 'unittype.VehicleType'


def _dotted(node):
    """Le nom pointé d'une base de classe (« unittype.VehicleType »), ou None si ce n'est ni un nom ni un attribut de noms."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    parts.append(node.id)
    return '.'.join(reversed(parts))


def _int_literal(node):
    return isinstance(node, ast.Constant) and type(node.value) is int


WATCHED = ('id', 'detection_range', 'threat_range')
BLOCKS = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try, getattr(ast, 'TryStar', ast.Try), ast.Match if hasattr(ast, 'Match') else ast.If)


def _watched_in(node):
    """Les noms surveillés qu'un nœud (cible d'affectation) nomme, où que ce soit : tuple, liste, étoile."""
    return sorted({n.id for n in ast.walk(node) if isinstance(n, ast.Name) and n.id in WATCHED})


def _refuse_unreadable(cls_name, st):
    """Refuse toute forme d'affectation de id, detection_range ou threat_range que la lecture simple (une cible, un nom, au niveau de la classe) ne sait pas lire."""
    if isinstance(st, ast.Assign):
        names = sorted({w for t in st.targets for w in _watched_in(t)})
        if names and not (len(st.targets) == 1 and isinstance(st.targets[0], ast.Name)):
            raise SystemExit('[ERREUR] type %s : %s affecté par une affectation à plusieurs cibles ou à un tuple, qu\'on ne sait pas lire' % (cls_name, ', '.join(names)))
    elif isinstance(st, ast.AugAssign):
        names = _watched_in(st.target)
        if names:
            raise SystemExit('[ERREUR] type %s : %s modifié par une affectation augmentée, qu\'on ne sait pas lire' % (cls_name, ', '.join(names)))
    elif isinstance(st, BLOCKS):
        names = set()
        for n in ast.walk(st):
            if isinstance(n, ast.Assign):
                names.update(w for t in n.targets for w in _watched_in(t))
            elif isinstance(n, (ast.AugAssign, ast.AnnAssign)):
                names.update(_watched_in(n.target))
            elif isinstance(n, ast.NamedExpr):
                names.update(_watched_in(n.target))
        if names:
            raise SystemExit('[ERREUR] type %s : %s affecté dans un bloc (if, for, while, with, try, match), qu\'on ne sait pas lire' % (cls_name, ', '.join(sorted(names))))


def read_air_defence(root):
    """Lit dcs/vehicles.py par ast.parse (jamais exécuté) : la classe de tête AirDefence et ses classes imbriquées ; refuse ce qu'il ne sait pas lire."""
    with open(root + '/dcs/vehicles.py', encoding='utf-8') as f:
        text = f.read()
    try:
        tree = ast.parse(text)
    except SyntaxError as e:
        raise SystemExit('[ERREUR] dcs/vehicles.py illisible : %s' % e)
    head = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'AirDefence'), None)
    if head is None:
        raise SystemExit('[ERREUR] classe AirDefence introuvable dans dcs/vehicles.py')
    types = {}
    owner = {}
    for cls in head.body:
        if not isinstance(cls, ast.ClassDef):
            continue
        bases = [_dotted(b) for b in cls.bases]
        if bases != [BASE_CLASS]:
            raise SystemExit('[ERREUR] type %s : sa base (%s) n\'est pas %s, un héritage qu\'on ne sait pas lire' % (cls.name, ', '.join(str(b) for b in bases) or 'aucune', BASE_CLASS))
        seen = {}
        for st in cls.body:
            _refuse_unreadable(cls.name, st)
            if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
                key, val = st.targets[0].id, st.value
            elif isinstance(st, ast.AnnAssign) and isinstance(st.target, ast.Name) and st.value is not None:
                key, val = st.target.id, st.value
            else:
                continue
            if key in seen:
                raise SystemExit('[ERREUR] type %s : la clé %s est affectée deux fois' % (cls.name, key))
            seen[key] = val
        if 'id' not in seen or not (isinstance(seen['id'], ast.Constant) and isinstance(seen['id'].value, str)):
            raise SystemExit('[ERREUR] type %s : id absent ou qui n\'est pas une chaîne littérale' % cls.name)
        tid = seen['id'].value
        vals = {}
        for key in ('detection_range', 'threat_range'):
            if key in seen and not _int_literal(seen[key]):
                raise SystemExit('[ERREUR] type %s : %s n\'est pas un entier littéral (flottant, expression ou nom)' % (tid, key))
            vals[key] = seen[key].value if key in seen else 0
        if tid in types:
            raise SystemExit('[ERREUR] type %s : deux classes portent cet id (%s et %s)' % (tid, owner[tid], cls.name))
        types[tid] = vals
        owner[tid] = cls.name
    if not types:
        raise SystemExit('[ERREUR] aucune classe lue dans AirDefence de dcs/vehicles.py')
    return types


def _int_or_none(v, minimum=0):
    return v is None or (type(v) is int and v >= minimum)


def read_game(path):
    """Lit la table du jeu (dcs-threats-game-v1) ; refuse un autre format ou une valeur illisible. Rend (phrase source, {id: {les quatre valeurs}})."""
    try:
        with open(path, encoding='utf-8') as f:
            g = json.load(f)
    except (OSError, ValueError) as e:
        raise SystemExit('[ERREUR] table du jeu illisible (%s) : %s' % (path, e))
    if not isinstance(g, dict) or g.get('format') != GAME_FORMAT:
        raise SystemExit('[ERREUR] %s : le format doit être « %s »' % (path, GAME_FORMAT))
    src = g.get('source')
    if not isinstance(src, str) or not src.strip():
        raise SystemExit('[ERREUR] %s : la phrase source est absente' % path)
    systems = g.get('systems')
    if not isinstance(systems, dict):
        raise SystemExit('[ERREUR] %s : systems doit être un objet' % path)
    for sid, v in systems.items():
        if not isinstance(v, dict) or sorted(v) != sorted(GAME_KEYS):
            raise SystemExit('[ERREUR] %s : système %s : les clés doivent être exactement %s' % (path, sid, ', '.join(GAME_KEYS)))
        for k in GAME_KEYS:
            if not _int_or_none(v[k]):
                raise SystemExit('[ERREUR] %s : système %s : %s doit être un entier >= 0 ou null (%r)' % (path, sid, k, v[k]))
        for k in ('detect_m', 'fire_m'):
            if v[k] is None:
                raise SystemExit('[ERREUR] %s : système %s : %s ne peut pas être null' % (path, sid, k))
    return src.strip(), systems


def main(root, table_path, out_path, game_path=DEFAULT_GAME):
    types = read_air_defence(root)
    game_source, game = read_game(game_path)
    with open(table_path, encoding='utf-8') as f:
        table = json.load(f)
    excluded = table.get('excluded', [])
    systems = table['systems']
    seen = set()
    used = set(excluded)
    out_systems = []
    for s in systems:
        sid = s['id']
        if sid in seen:
            raise SystemExit('[ERREUR] id de système en double : %s' % sid)
        seen.add(sid)
        if s['kind'] not in KINDS:
            raise SystemExit('[ERREUR] nature inconnue (%r) pour le système %s' % (s['kind'], sid))
        if s['sensor'] not in SENSOR_HEIGHT_M:
            raise SystemExit('[ERREUR] capteur inconnu (%r) pour le système %s' % (s['sensor'], sid))
        if not s['pieces']:
            raise SystemExit('[ERREUR] le système %s n\'a aucune pièce' % sid)
        missing = [p for p in s['pieces'] if p not in types]
        if missing:
            raise SystemExit('[ERREUR] pièces absentes de pydcs pour le système %s : %s' % (sid, missing))
        used.update(s['pieces'])
        fire_m = max(types[p]['threat_range'] for p in s['pieces'])
        detect_m = max(types[p]['detection_range'] for p in s['pieces'])
        g = s.get('goldwolf')
        goldwolf = None
        ceiling_m = None
        gap = False
        whiskey = None
        if 'whiskey' in s:
            w = s['whiskey']
            if not isinstance(w, dict):
                raise SystemExit('[ERREUR] système %s : whiskey n\'est pas un objet' % sid)
            extra = sorted(k for k in w if k not in ('ceiling_ft', 'page'))
            if extra:
                raise SystemExit('[ERREUR] système %s : clé inconnue dans whiskey (%s)' % (sid, ', '.join(extra)))
            for key in ('ceiling_ft', 'page'):
                v = w.get(key)
                if type(v) is not int or v <= 0:
                    raise SystemExit('[ERREUR] système %s : whiskey.%s absent, non entier ou <= 0 (%r)' % (sid, key, v))
            whiskey = {'ceiling_m': round(w['ceiling_ft'] * 0.3048), 'page': w['page']}
        if g:
            goldwolf = {'range_m': round(g['range_km'] * 1000), 'ceiling_m': round(g['ceiling_km'] * 1000), 'page': g['page']}
            ceiling_m = goldwolf['ceiling_m']
            ref = detect_m if s['kind'] == 'radar' else fire_m
            if ref <= 0:
                raise SystemExit('[ERREUR] portée de référence nulle pour le système %s : écart non calculable' % sid)
            gap = abs(goldwolf['range_m'] - ref) / ref > GAP_THRESHOLD
        if whiskey:
            ceiling_m = whiskey['ceiling_m']
        floor_m = None
        if sid in game:
            gv = game[sid]
            fire_m, detect_m, ceiling_m, floor_m = gv['fire_m'], gv['detect_m'], gv['ceiling_m'], gv['floor_m']
        out_systems.append({
            'id': sid, 'name_en': s['name_en'], 'name_fr': s['name_fr'], 'kind': s['kind'], 'sensor': s['sensor'],
            'pieces': list(s['pieces']), 'fire_m': fire_m, 'detect_m': detect_m, 'ceiling_m': ceiling_m, 'floor_m': floor_m,
            'goldwolf': goldwolf, 'whiskey': whiskey, 'gap': gap,
        })
    unknown = sorted(g for g in game if g not in seen)
    if unknown:
        raise SystemExit('[ERREUR] table du jeu : systèmes inconnus de la table d\'entrée : %s' % ', '.join(unknown))
    orphans = sorted(t for t, v in types.items() if (v['detection_range'] or v['threat_range']) and t not in used)
    if orphans:
        raise SystemExit('[ERREUR] types AirDefence à portée non nulle rangés dans aucun système ni dans excluded : %s' % orphans)
    out = {'format': 'dcs-threats-v1', 'source': game_source + ' Then ' + SOURCE_REST, 'sensor_height_m': SENSOR_HEIGHT_M,
           'gap_threshold': GAP_THRESHOLD, 'systems': out_systems}
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
        f.write('\n')
    print('%d systèmes, %d en écart avec Goldwolf' % (len(out_systems), sum(1 for s in out_systems if s['gap'])))


if __name__ == '__main__':
    main(*sys.argv[1:5])
