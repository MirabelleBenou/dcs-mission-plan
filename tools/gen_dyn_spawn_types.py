#!/usr/bin/env python3
"""Rend data/dyn_spawn_types.json : la table des appareils d'origine du jeu que HQ écrit dans la liste d'appareils d'un aérodrome ou d'un FARP
quand il active son Dynamic Spawn. Pour chaque type : sa catégorie (planes, helicopters) et son wsType (4 entiers), dans l'ordre du relevé.

Le relevé est la liste d'appareils (`aircrafts`) d'une base de `warehouses`, telle que l'éditeur de mission de DCS l'écrit : un .miz (le fichier
`warehouses` de l'archive) ou le fichier `warehouses` seul. Sont gardés les types dont l'id est une classe de pydcs 1.0.0 (dcs/planes.py et
dcs/helicopters.py, lus en texte, jamais importés ni exécutés) rangée dans la même catégorie ; les autres (des mods) sont écartés. `linkDynTempl` est ignoré.

Le générateur refuse, avec un message, un code de sortie non nul et sans rien écrire : une entrée dont la forme sort de initialAmount /
linkDynTempl facultatif / wsType à 4 entiers / unlimited ; un type présent deux fois ; un type de pydcs rangé dans l'autre catégorie ;
une base absente ou sans liste.

Usage : python3 tools/gen_dyn_spawn_types.py <dossier racine de pydcs 1.0.0> <relevé : .miz ou fichier warehouses> <airports|warehouses>:<id> <sortie>
"""
import io
import json
import re
import sys
import zipfile

SOURCE = ("Aircraft list of one airfield in a Syria mission saved by the DCS World 2.9 mission editor (November 2026), stock types only: "
          "pydcs 1.0.0 (LGPL-3.0-or-later), dcs/planes.py and dcs/helicopters.py, read as text.")

CATS = ('helicopters', 'planes')


class Refus(Exception):
    pass


def pydcs_ids(root):
    """{id du type: catégorie} d'après les classes de pydcs : `class …(PlaneType|HelicopterType):` puis `id = "…"`."""
    ids = {}
    for cat, name in (('planes', 'planes.py'), ('helicopters', 'helicopters.py')):
        with open(root + '/dcs/' + name, encoding='utf-8') as f:
            text = f.read()
        for m in re.finditer(r'^class \w+\((?:PlaneType|HelicopterType)\):\n    id = "([^"]+)"', text, re.M):
            ids[m.group(1)] = cat
    return ids


def read_text(path):
    with open(path, 'rb') as f:
        raw = f.read()
    if zipfile.is_zipfile(io.BytesIO(raw)):
        z = zipfile.ZipFile(io.BytesIO(raw))
        if 'warehouses' not in z.namelist():
            raise Refus("le .miz n'a pas de fichier warehouses")
        raw = z.read('warehouses')
    return raw.decode('utf-8').replace('\r\n', '\n')


def base_lines(text, section, ident):
    """Les lignes de la base `ident` de la section `section`, de sa ligne `[id] = ` à son `}, -- end of [id]` (au format de l'éditeur : tabulations)."""
    lines = text.split('\n')
    try:
        s = next(i for i, l in enumerate(lines) if re.fullmatch(r'\t\["%s"\] = ?' % re.escape(section), l))
    except StopIteration:
        raise Refus('section %s absente' % section)
    head = '\t\t[%s] = ' % ident
    for i in range(s + 1, len(lines)):
        if lines[i].rstrip() == head.rstrip():
            e = next((j for j in range(i + 1, len(lines)) if lines[j] == '\t\t}, -- end of [%s]' % ident), None)
            if e is None:
                raise Refus('base %s:%s : fin introuvable' % (section, ident))
            return lines[i:e + 1]
        if lines[i] == '\t}, -- end of ["%s"]' % section:
            break
    raise Refus('base %s:%s absente' % (section, ident))


def aircraft_lines(block, label):
    """Les lignes de `["aircrafts"]` de la base : refus si elle est absente, vide (`{},`) ou si elle n'a pas la forme de l'éditeur."""
    for i, l in enumerate(block):
        if re.fullmatch(r'\t\t\t\["aircrafts"\] = \{\},', l):
            raise Refus('base %s : liste d\'appareils vide' % label)
        if re.fullmatch(r'\t\t\t\["aircrafts"\] = ?', l):
            try:
                e = block.index('\t\t\t}, -- end of ["aircrafts"]', i)
            except ValueError:
                raise Refus('base %s : fin de la liste d\'appareils introuvable' % label)
            if block[i + 1] != '\t\t\t{':
                raise Refus('base %s : forme inattendue de la liste d\'appareils' % label)
            return block[i + 2:e]
    raise Refus('base %s : pas de liste d\'appareils' % label)


def parse_list(lines, label):
    """[(catégorie, type, [4 entiers])…] dans l'ordre du texte ; refus de toute forme hors de celle de l'éditeur."""
    out, seen, i, n = [], set(), 0, len(lines)

    def want(pattern, what):
        nonlocal i
        if i >= n:
            raise Refus('base %s : %s attendu, fin de la liste' % (label, what))
        m = re.fullmatch(pattern, lines[i])
        if not m:
            raise Refus('base %s : %s attendu, lu « %s »' % (label, what, lines[i].strip()))
        i += 1
        return m

    while i < n:
        cat = want(r'\t\t\t\t\["(planes|helicopters)"\] = ?', 'catégorie')
        cat = cat.group(1)
        want(r'\t\t\t\t\{', '{ de la catégorie')
        while i < n and lines[i] != '\t\t\t\t}, -- end of ["%s"]' % cat:
            typ = want(r'\t\t\t\t\t\["([^"\\]+)"\] = ?', 'type').group(1)
            want(r'\t\t\t\t\t\{', '{ du type')
            want(r'\t\t\t\t\t\t\["initialAmount"\] = -?\d+,', 'initialAmount')
            if i < n and re.fullmatch(r'\t\t\t\t\t\t\["linkDynTempl"\] = \d+,', lines[i]):
                i += 1
            want(r'\t\t\t\t\t\t\["wsType"\] = ?', 'wsType')
            want(r'\t\t\t\t\t\t\{', '{ de wsType')
            ws = [int(want(r'\t\t\t\t\t\t\t\[%d\] = (\d+),' % k, 'wsType[%d]' % k).group(1)) for k in (1, 2, 3, 4)]
            want(r'\t\t\t\t\t\t\}, -- end of \["wsType"\]', 'fin de wsType à 4 entiers')
            want(r'\t\t\t\t\t\t\["unlimited"\] = (?:true|false),', 'unlimited')
            want(r'\t\t\t\t\t\}, -- end of \["%s"\]' % re.escape(typ), 'fin du type %s' % typ)
            if typ in seen:
                raise Refus('base %s : type %s présent deux fois' % (label, typ))
            seen.add(typ)
            out.append((cat, typ, ws))
        want(r'\t\t\t\t\}, -- end of \["%s"\]' % cat, 'fin de la catégorie %s' % cat)
    return out


def build(root, releve, ref):
    m = re.fullmatch(r'(airports|warehouses):(\d+)', ref)
    if not m:
        raise Refus('base à lire : <airports|warehouses>:<id>')
    section, ident = m.group(1), m.group(2)
    label = ref
    entries = parse_list(aircraft_lines(base_lines(read_text(releve), section, ident), label), label)
    ids = pydcs_ids(root)
    types = []
    for cat, typ, ws in entries:
        if typ not in ids:
            continue
        if ids[typ] != cat:
            raise Refus('type %s : rangé dans %s par le relevé, dans %s par pydcs' % (typ, cat, ids[typ]))
        types.append([cat, typ, ws])
    if not types:
        raise Refus('aucun type d\'origine dans la liste de %s' % label)
    return {'source': SOURCE, 'types': types}, len(entries)


def main(argv):
    if len(argv) != 4:
        raise SystemExit(__doc__)
    root, releve, ref, out_path = argv
    try:
        d, n = build(root, releve, ref)
    except Refus as e:
        raise SystemExit('[REFUS] %s' % e)
    except (OSError, UnicodeDecodeError, zipfile.BadZipFile) as e:
        raise SystemExit('[REFUS] lecture impossible : %s' % e)
    with open(out_path, 'w', encoding='utf-8', newline='') as f:
        f.write(json.dumps(d, ensure_ascii=False, indent=1) + '\n')
    cats = [t[0] for t in d['types']]
    print('%d types lus, %d d\'origine (%d hélicoptères, %d avions)' % (n, len(d['types']), cats.count('helicopters'), cats.count('planes')))


if __name__ == '__main__':
    main(sys.argv[1:])
