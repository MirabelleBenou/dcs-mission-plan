"""Le générateur de la table des appareils d'origine (tools/gen_dyn_spawn_types.py) sur de faux relevés et un faux pydcs écrits par le test : une liste lue, l'ordre gardé,
les mods écartés, linkDynTempl ignoré, chacun des refus ; et la table livrée (data/dyn_spawn_types.json) cohérente. Aucun .miz ni dossier de pydcs du dépôt : données fabriquées."""
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GEN = ROOT / 'tools' / 'gen_dyn_spawn_types.py'
TABLE = ROOT / 'data' / 'dyn_spawn_types.json'


def entry(typ, ws, amount=100, link=None, extra_key=None):
    t = '\t' * 5
    s = '%s["%s"] = \n%s{\n' % (t, typ, t) + '\t' * 6 + '["initialAmount"] = %d,\n' % amount
    if link is not None:
        s += '\t' * 6 + '["linkDynTempl"] = %d,\n' % link
    s += '\t' * 6 + '["wsType"] = \n' + '\t' * 6 + '{\n'
    s += ''.join('\t' * 7 + '[%d] = %d,\n' % (i + 1, v) for i, v in enumerate(ws))
    s += '\t' * 6 + '}, -- end of ["wsType"]\n'
    if extra_key:
        s += '\t' * 6 + '["%s"] = 1,\n' % extra_key
    s += '\t' * 6 + '["unlimited"] = false,\n' + t + '}, -- end of ["%s"]\n' % typ
    return s


def category(cat, entries):
    return '\t' * 4 + '["%s"] = \n' % cat + '\t' * 4 + '{\n' + ''.join(entries) + '\t' * 4 + '}, -- end of ["%s"]\n' % cat


def base(ident, cats, section_name='airports', inactive_empty=False):
    head = '\t\t[%s] = \n\t\t{\n\t\t\t["dynamicSpawn"] = true,\n' % ident
    ac = '\t\t\t["aircrafts"] = {},\n' if inactive_empty else '\t\t\t["aircrafts"] = \n\t\t\t{\n' + ''.join(cats) + '\t\t\t}, -- end of ["aircrafts"]\n'
    return head + ac + '\t\t}, -- end of [%s]\n' % ident


def warehouses(*bases, other=''):
    return 'warehouses = \n{\n\t["airports"] = \n\t{\n' + ''.join(bases) + '\t}, -- end of ["airports"]\n' + other + '} -- end of warehouses\n'


GOOD = [
    category('helicopters', [entry('Mi-24P', [1, 2, 6, 296], link=77), entry('ModHeli', [1, 2, 6, 999]), entry('UH-1H', [1, 2, 6, 166])]),
    category('planes', [entry('MiG-21Bis', [1, 1, 1, 288]), entry('ModPlane', [1, 1, 1, 998]), entry('F-5E', [1, 1, 1, 46])]),
]


@pytest.fixture
def pydcs(tmp_path):
    """Un faux pydcs : deux fichiers, des classes dans la forme de pydcs 1.0.0 (id juste sous la ligne de la classe) et d'autres choses autour."""
    d = tmp_path / 'pydcs' / 'dcs'
    d.mkdir(parents=True)
    (d / 'planes.py').write_text('from x import y\n\n\nclass PlaneType(FlyingType):\n    plane = True\n\n\nclass MiG_21Bis(PlaneType):\n    id = "MiG-21Bis"\n    height = 4\n\n\n'
                                 'class F_5E(PlaneType):\n    id = "F-5E"\n\n\nclass NotAType(object):\n    id = "ModPlane"\n', encoding='utf-8')
    (d / 'helicopters.py').write_text('class HelicopterType(FlyingType):\n    helicopter = True\n\n\nclass Mi_24P(HelicopterType):\n    id = "Mi-24P"\n\n\nclass UH_1H(HelicopterType):\n    id = "UH-1H"\n', encoding='utf-8')
    return str(tmp_path / 'pydcs')


def gen(pydcs, releve, ref, out):
    return subprocess.run([sys.executable, '-I', str(GEN), pydcs, str(releve), ref, str(out)], capture_output=True, text=True, timeout=60)


def write(tmp_path, text, name='warehouses', miz=False):
    p = tmp_path / ('essai.miz' if miz else name)
    if miz:
        with zipfile.ZipFile(p, 'w') as z:
            z.writestr('mission', 'mission = {}\n')
            z.writestr('warehouses', text)
    else:
        p.write_text(text, encoding='utf-8', newline='')
    return p


def test_a_list_is_read_in_order_with_mods_dropped_and_links_ignored(tmp_path, pydcs):
    out = tmp_path / 'table.json'
    for miz in (False, True):                                   # le fichier warehouses seul, puis le même dans un .miz
        r = gen(pydcs, write(tmp_path, warehouses(base(5, GOOD)), miz=miz), 'airports:5', out)
        assert r.returncode == 0, r.stderr
        d = json.loads(out.read_text(encoding='utf-8'))
        assert d['types'] == [['helicopters', 'Mi-24P', [1, 2, 6, 296]], ['helicopters', 'UH-1H', [1, 2, 6, 166]],
                              ['planes', 'MiG-21Bis', [1, 1, 1, 288]], ['planes', 'F-5E', [1, 1, 1, 46]]]      # l'ordre du relevé ; les mods écartés
        assert 'link' not in out.read_text(encoding='utf-8').lower()
        assert out.read_text(encoding='utf-8') == json.dumps(d, ensure_ascii=False, indent=1) + '\n'           # l'écriture : indent 1, une fin de ligne
        assert '6 types lus, 4' in r.stdout


def test_crlf_text_is_read_like_lf(tmp_path, pydcs):
    out = tmp_path / 'table.json'
    r = gen(pydcs, write(tmp_path, warehouses(base(5, GOOD)).replace('\n', '\r\n')), 'airports:5', out)
    assert r.returncode == 0, r.stderr
    assert len(json.loads(out.read_text(encoding='utf-8'))['types']) == 4


def test_the_named_base_is_the_one_read(tmp_path, pydcs):
    other = [category('planes', [entry('F-5E', [1, 1, 1, 46])])]
    out = tmp_path / 'table.json'
    r = gen(pydcs, write(tmp_path, warehouses(base(4, other), base(5, GOOD))), 'airports:5', out)
    assert r.returncode == 0 and len(json.loads(out.read_text(encoding='utf-8'))['types']) == 4
    r = gen(pydcs, write(tmp_path, warehouses(base(4, other), base(5, GOOD))), 'airports:4', out)
    assert r.returncode == 0 and json.loads(out.read_text(encoding='utf-8'))['types'] == [['planes', 'F-5E', [1, 1, 1, 46]]]


REFUSALS = {
    'unknown key in an entry': (lambda: [category('planes', [entry('F-5E', [1, 1, 1, 46], extra_key='surprise')])], 'airports:5'),
    'wsType with three integers': (lambda: [category('planes', [entry('F-5E', [1, 1, 1])])], 'airports:5'),
    'wsType with five integers': (lambda: [category('planes', [entry('F-5E', [1, 1, 1, 46, 7])])], 'airports:5'),
    'a type twice': (lambda: [category('planes', [entry('F-5E', [1, 1, 1, 46]), entry('F-5E', [1, 1, 1, 46])])], 'airports:5'),
    'a type in both categories': (lambda: [category('helicopters', [entry('Mi-24P', [1, 2, 6, 296])]), category('planes', [entry('Mi-24P', [1, 2, 6, 296])])], 'airports:5'),
    'a plane filed as a helicopter': (lambda: [category('helicopters', [entry('F-5E', [1, 1, 1, 46])])], 'airports:5'),
    'a helicopter filed as a plane': (lambda: [category('planes', [entry('Mi-24P', [1, 2, 6, 296])])], 'airports:5'),
    'a base that is not there': (lambda: GOOD, 'airports:6'),
    'a base of another section': (lambda: GOOD, 'warehouses:5'),
    'a reference that is not section:id': (lambda: GOOD, '5'),
}


@pytest.mark.parametrize('name', sorted(REFUSALS))
def test_refusals_leave_nothing_written(tmp_path, pydcs, name):
    cats, ref = REFUSALS[name]
    out = tmp_path / 'table.json'
    out.write_text('avant', encoding='utf-8')
    r = gen(pydcs, write(tmp_path, warehouses(base(5, cats()))), ref, out)
    assert r.returncode != 0 and '[REFUS]' in r.stderr, (r.returncode, r.stderr)
    assert out.read_text(encoding='utf-8') == 'avant'              # rien d'écrit


def test_a_base_without_a_list_or_with_an_empty_one_is_refused(tmp_path, pydcs):
    out = tmp_path / 'table.json'
    r = gen(pydcs, write(tmp_path, warehouses(base(5, [], inactive_empty=True))), 'airports:5', out)
    assert r.returncode != 0 and not out.exists() and "vide" in r.stderr
    no_list = warehouses('\t\t[5] = \n\t\t{\n\t\t\t["dynamicSpawn"] = true,\n\t\t}, -- end of [5]\n')
    r = gen(pydcs, write(tmp_path, no_list), 'airports:5', out)
    assert r.returncode != 0 and not out.exists() and "pas de liste" in r.stderr
    r = gen(pydcs, write(tmp_path, 'rien du tout\n'), 'airports:5', out)
    assert r.returncode != 0 and not out.exists()
    r = gen(pydcs, tmp_path / 'absent', 'airports:5', out)
    assert r.returncode != 0 and not out.exists()


def test_a_miz_without_warehouses_is_refused(tmp_path, pydcs):
    p = tmp_path / 'sans.miz'
    with zipfile.ZipFile(p, 'w') as z:
        z.writestr('mission', 'mission = {}\n')
    r = gen(pydcs, p, 'airports:5', tmp_path / 'table.json')
    assert r.returncode != 0 and 'warehouses' in r.stderr


def test_no_stock_type_left_is_refused(tmp_path, pydcs):
    r = gen(pydcs, write(tmp_path, warehouses(base(5, [category('planes', [entry('ModPlane', [1, 1, 1, 998])])]))), 'airports:5', tmp_path / 'table.json')
    assert r.returncode != 0 and not (tmp_path / 'table.json').exists()


# ---------- la table livrée ----------
def test_the_shipped_table_is_coherent():
    d = json.loads(TABLE.read_text(encoding='utf-8'))
    assert sorted(d) == ['source', 'types']
    assert TABLE.read_text(encoding='utf-8') == json.dumps(d, ensure_ascii=False, indent=1) + '\n'
    t = d['types']
    assert len(t) == 167
    assert all(len(x) == 3 and x[0] in ('planes', 'helicopters') and isinstance(x[1], str) and len(x[2]) == 4 and all(isinstance(v, int) and v >= 0 for v in x[2]) for x in t)
    assert len({x[1] for x in t}) == len(t)                                      # un type n'y est qu'une fois
    cats = [x[0] for x in t]
    assert cats == sorted(cats, key=lambda c: c != 'helicopters')                # les hélicoptères d'abord, comme le relevé
    assert [x for x in t if x[1] == 'Mi-24P'] == [['helicopters', 'Mi-24P', [1, 2, 6, 296]]]
    assert 'pydcs 1.0.0' in d['source'] and 'DCS World' in d['source']
