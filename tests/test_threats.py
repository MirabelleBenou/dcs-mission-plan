"""Tests de tools/gen_threats.py et de data/threats.json : un faux arbre pydcs fabriqué dans un dossier temporaire
(aucune copie de pydcs, aucun import), puis la table livrée et son accord avec la table d'entrée tools/threat_systems.json."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import gen_threats as gen  # noqa: E402

VEHICLES_PY = '''
class Armor:

    class Tank(unittype.VehicleType):
        id = "Tank"
        detection_range = 9000
        threat_range = 9000


class AirDefence:

    class Big_ln(unittype.VehicleType):
        id = "big ln"
        name = "big launcher"
        detection_range = 0
        threat_range = 25000
        air_weapon_dist = 25000

    class Big_sr(unittype.VehicleType):
        id = "big sr"
        name = "big search radar"
        detection_range = 70000
        threat_range = 0

    class Small_ln(unittype.VehicleType):
        id = "small \\"ln\\""
        detection_range = 10000
        threat_range = 5000

    class Gun(unittype.VehicleType):
        id = "gun"
        detection_range = 0
        threat_range = 2000

    class Radar(unittype.VehicleType):
        id = "radar"
        detection_range = 200000
        threat_range = 0

    class Light(unittype.VehicleType):
        id = "light"
        detection_range = 0
        threat_range = 0

    class Silent(unittype.VehicleType):
        id = "silent"


class Fortification:

    class Bunker(unittype.VehicleType):
        id = "bunker"
        detection_range = 1
        threat_range = 1
'''


def system(sid, pieces, kind='sam', sensor='fire-control', goldwolf=None, whiskey=None):
    s = {'id': sid, 'name_en': sid.upper(), 'name_fr': sid.upper(), 'kind': kind, 'sensor': sensor,
         'pieces': pieces, 'goldwolf': goldwolf}
    if whiskey is not None:
        s['whiskey'] = whiskey
    return s


def base_table():
    return {'source': 'x', 'excluded': ['light'], 'systems': [
        system('big', ['big ln', 'big sr'], goldwolf={'range_km': 35, 'ceiling_km': 8.5, 'page': 8}, whiskey={'ceiling_ft': 26247, 'page': 4}),
        system('small', ['small "ln"'], goldwolf={'range_km': 5.5, 'ceiling_km': 3.6, 'page': 9}),
        system('gun', ['gun'], kind='aaa', sensor='shooter'),
        system('radar', ['radar'], kind='radar', sensor='search', goldwolf={'range_km': 220, 'ceiling_km': 20, 'page': 8}),
    ]}


def game_table(systems=None, **over):
    g = {'format': 'dcs-threats-game-v1', 'dcs': '0.0.0', 'source': 'The game table.', 'systems': systems or {}}
    g.update(over)
    return g


def run(tmp_path, table, name='out.json', vehicles=VEHICLES_PY, game=None):
    root = tmp_path / 'pydcs'
    (root / 'dcs').mkdir(parents=True, exist_ok=True)
    (root / 'dcs' / 'vehicles.py').write_text(vehicles, encoding='utf-8')
    tpath = tmp_path / 'table.json'
    tpath.write_text(json.dumps(table), encoding='utf-8')
    gpath = tmp_path / 'game.json'
    gpath.write_text(json.dumps(game if game is not None else game_table()), encoding='utf-8')
    out = tmp_path / name
    gen.main(str(root), str(tpath), str(out), str(gpath))
    return out


def systems(tmp_path, table, game=None):
    return {s['id']: s for s in json.loads(run(tmp_path, table, game=game).read_text(encoding='utf-8'))['systems']}


def test_largest_of_the_pieces_and_the_goldwolf_values(tmp_path):
    s = systems(tmp_path, base_table())
    assert (s['big']['fire_m'], s['big']['detect_m'], s['big']['ceiling_m']) == (25000, 70000, 8000)
    assert s['big']['goldwolf'] == {'range_m': 35000, 'ceiling_m': 8500, 'page': 8}
    assert s['big']['pieces'] == ['big ln', 'big sr']
    assert (s['small']['fire_m'], s['small']['detect_m']) == (5000, 10000)
    assert s['gun']['goldwolf'] is None and s['gun']['ceiling_m'] is None and s['gun']['gap'] is False


def test_ceiling_is_whiskeys_converted_else_goldwolfs_else_null(tmp_path):
    s = systems(tmp_path, base_table())
    assert s['big']['ceiling_m'] == 8000 and s['big']['goldwolf']['ceiling_m'] == 8500       # les deux : Whiskey
    assert s['big']['whiskey'] == {'ceiling_m': 8000, 'page': 4}
    assert s['small']['ceiling_m'] == 3600 and s['small']['whiskey'] is None                  # Goldwolf seul
    assert s['gun']['ceiling_m'] is None and s['gun']['whiskey'] is None                      # ni l'un ni l'autre
    assert s['big']['gap'] is True                       # l'écart reste mesuré sur la portée de Goldwolf (35 km contre 25 km)


def test_whiskey_feet_are_converted_and_rounded_to_the_metre(tmp_path):
    t = base_table()
    t['systems'][0]['whiskey'] = {'ceiling_ft': 82021, 'page': 1}
    assert systems(tmp_path, t)['big']['whiskey'] == {'ceiling_m': 25000, 'page': 1}
    t['systems'][0]['whiskey'] = {'ceiling_ft': 9843, 'page': 20}
    w = systems(tmp_path, t)['big']['whiskey']
    assert w['ceiling_m'] == 3000 and isinstance(w['ceiling_m'], int)
    t['systems'][0]['whiskey'] = {'ceiling_ft': 1, 'page': 1}
    assert systems(tmp_path, t)['big']['whiskey']['ceiling_m'] == 0


def test_km_are_rounded_to_the_metre(tmp_path):
    s = systems(tmp_path, base_table())
    assert s['small']['goldwolf'] == {'range_m': 5500, 'ceiling_m': 3600, 'page': 9}
    t = base_table()
    t['systems'][1]['goldwolf'] = {'range_km': 4.6, 'ceiling_km': 0.0015, 'page': 9}
    g = systems(tmp_path, t)['small']['goldwolf']
    assert g['range_m'] == 4600 and g['ceiling_m'] == 2 and isinstance(g['range_m'], int)


@pytest.mark.parametrize('km,expected', [(27.5, False), (27.6, True), (22.5, False), (22.4, True), (35, True), (25, False)])
def test_gap_on_both_sides_of_10_percent(tmp_path, km, expected):
    t = base_table()
    t['systems'][0]['goldwolf'] = {'range_km': km, 'ceiling_km': 8.5, 'page': 8}
    # ref = fire_m = 25000 : 27.5 km est exactement à 10 %, donc pas un écart
    assert systems(tmp_path, t)['big']['gap'] is expected


def test_gap_of_a_radar_is_measured_on_the_detection_range(tmp_path):
    t = base_table()
    s = systems(tmp_path, t)['radar']
    assert s['fire_m'] == 0 and s['detect_m'] == 200000
    assert s['gap'] is False                      # 220 km contre 200 km : exactement 10 %
    for km, expected in ((221, True), (180, False), (179, True)):
        t['systems'][3]['goldwolf'] = {'range_km': km, 'ceiling_km': 20, 'page': 8}
        assert systems(tmp_path, t)['radar']['gap'] is expected, km


def test_output_layout_and_two_runs_are_byte_identical(tmp_path):
    a = run(tmp_path, base_table(), 'a.json').read_bytes()
    b = run(tmp_path, base_table(), 'b.json').read_bytes()
    assert a == b and a.endswith(b'}\n') and not a.endswith(b'\n\n')
    d = json.loads(a)
    assert list(d) == ['format', 'source', 'sensor_height_m', 'gap_threshold', 'systems']
    assert d['format'] == 'dcs-threats-v1' and d['gap_threshold'] == 0.1
    assert d['sensor_height_m'] == {'search': 10, 'fire-control': 5, 'shooter': 2}
    assert list(d['systems'][0]) == ['id', 'name_en', 'name_fr', 'kind', 'sensor', 'pieces', 'fire_m', 'detect_m', 'ceiling_m', 'floor_m', 'goldwolf', 'whiskey', 'gap']
    assert [s['id'] for s in d['systems']] == ['big', 'small', 'gun', 'radar']
    assert b'\\u' not in a


def refuse(tmp_path, table, text):
    with pytest.raises(SystemExit) as e:
        run(tmp_path, table)
    assert text in str(e.value)


@pytest.mark.parametrize('whiskey, needle', [
    ({'page': 4}, 'ceiling_ft'),
    ({'ceiling_ft': 26247}, 'page'),
    ({'ceiling_ft': 26247.5, 'page': 4}, 'ceiling_ft'),
    ({'ceiling_ft': '26247', 'page': 4}, 'ceiling_ft'),
    ({'ceiling_ft': True, 'page': 4}, 'ceiling_ft'),
    ({'ceiling_ft': 0, 'page': 4}, 'ceiling_ft'),
    ({'ceiling_ft': -5, 'page': 4}, 'ceiling_ft'),
    ({'ceiling_ft': 26247, 'page': 4.0}, 'page'),
    ({'ceiling_ft': 26247, 'page': '4'}, 'page'),
    ({'ceiling_ft': 26247, 'page': 0}, 'page'),
    ({'ceiling_ft': 26247, 'page': -1}, 'page'),
    ({'ceiling_ft': 26247, 'page': 4, 'range_km': 3}, 'range_km'),
    ({'ceiling_ft': 26247, 'page': 4, 'ceiling_m': 8000}, 'ceiling_m'),
])
def test_refuses_a_bad_whiskey_block(tmp_path, whiskey, needle):
    t = base_table()
    t['systems'][0]['whiskey'] = whiskey
    with pytest.raises(SystemExit) as e:
        run(tmp_path, t)
    assert 'big' in str(e.value) and needle in str(e.value)


def test_refuses_a_piece_missing_from_pydcs(tmp_path):
    t = base_table()
    t['systems'][2]['pieces'] = ['gun', 'nowhere']
    refuse(tmp_path, t, 'nowhere')


def test_refuses_a_ranged_type_in_no_system(tmp_path):
    t = base_table()
    t['systems'].pop(2)
    refuse(tmp_path, t, 'gun')


def test_a_type_without_range_needs_no_system_and_a_ranged_one_may_be_excluded(tmp_path):
    t = base_table()
    t['systems'].pop(2)
    t['excluded'].append('gun')
    assert 'gun' not in systems(tmp_path, t)
    # 'silent' n'a aucune portée, 'Tank' et 'bunker' ne sont pas des AirDefence : aucun n'est exigé


def test_refuses_a_duplicate_id(tmp_path):
    t = base_table()
    t['systems'][2]['id'] = 'big'
    refuse(tmp_path, t, 'big')


def test_refuses_an_unknown_kind_or_sensor(tmp_path):
    t = base_table()
    t['systems'][0]['kind'] = 'missile'
    refuse(tmp_path, t, 'missile')
    t = base_table()
    t['systems'][0]['sensor'] = 'eyes'
    refuse(tmp_path, t, 'eyes')


# ---------- la table du jeu (R1) ----------
GAME_BIG = {'detect_m': 90000, 'fire_m': 30000, 'ceiling_m': 12000, 'floor_m': 25}


def test_the_game_table_comes_first_and_the_absent_keep_the_computation_with_a_null_floor(tmp_path):
    s = systems(tmp_path, base_table(), game=game_table({'big': GAME_BIG}))
    assert (s['big']['fire_m'], s['big']['detect_m'], s['big']['ceiling_m'], s['big']['floor_m']) == (30000, 90000, 12000, 25)
    # les blocs de recoupement et l'écart ne changent pas : l'écart se mesure sur la portée de pydcs (25 km contre 35 km), non sur celle du jeu
    assert s['big']['goldwolf'] == {'range_m': 35000, 'ceiling_m': 8500, 'page': 8}
    assert s['big']['whiskey'] == {'ceiling_m': 8000, 'page': 4} and s['big']['gap'] is True
    # un système que la table ne porte pas : le calcul d'avant, et floor_m null
    assert (s['small']['fire_m'], s['small']['detect_m'], s['small']['ceiling_m'], s['small']['floor_m']) == (5000, 10000, 3600, None)
    assert all(v['floor_m'] is None for k, v in s.items() if k != 'big')


def test_a_game_value_of_zero_or_a_null_floor_is_kept(tmp_path):
    g = game_table({'gun': {'detect_m': 0, 'fire_m': 0, 'ceiling_m': 0, 'floor_m': 0}, 'big': dict(GAME_BIG, floor_m=None)})
    s = systems(tmp_path, base_table(), game=g)
    assert (s['gun']['fire_m'], s['gun']['detect_m'], s['gun']['ceiling_m'], s['gun']['floor_m']) == (0, 0, 0, 0)
    assert s['big']['floor_m'] is None


def test_the_source_begins_with_the_game_sentence(tmp_path):
    d = json.loads(run(tmp_path, base_table(), game=game_table(source='  A sentence.  ')).read_text(encoding='utf-8'))
    assert d['source'].startswith('A sentence. ') and 'pydcs 1.0.0' in d['source'] and 'Goldwolf' in d['source']


def test_refuses_a_game_table_of_another_format(tmp_path):
    for bad in (game_table(format='dcs-threats-game-v2'), game_table(format=None), [1]):
        with pytest.raises(SystemExit) as e:
            run(tmp_path, base_table(), game=bad)
        assert 'dcs-threats-game-v1' in str(e.value)


def test_refuses_a_game_system_unknown_to_the_input_table(tmp_path):
    with pytest.raises(SystemExit) as e:
        run(tmp_path, base_table(), game=game_table({'big': GAME_BIG, 'nowhere': GAME_BIG}))
    assert 'nowhere' in str(e.value) and 'big' not in str(e.value).split(':', 1)[1]


@pytest.mark.parametrize('system', [
    {'detect_m': 1, 'fire_m': 1, 'ceiling_m': 1},
    dict(GAME_BIG, extra=1),
    dict(GAME_BIG, floor_m=-1),
    dict(GAME_BIG, floor_m=2.5),
    dict(GAME_BIG, floor_m='25'),
    dict(GAME_BIG, floor_m=True),
    dict(GAME_BIG, ceiling_m=-5),
    dict(GAME_BIG, fire_m=None),
    dict(GAME_BIG, detect_m=None),
    dict(GAME_BIG, fire_m=1.5),
    [],
])
def test_refuses_an_unreadable_game_value(tmp_path, system):
    with pytest.raises(SystemExit) as e:
        run(tmp_path, base_table(), game=game_table({'big': system}))
    assert 'big' in str(e.value)


def test_refuses_a_game_table_without_source_or_systems(tmp_path):
    with pytest.raises(SystemExit):
        run(tmp_path, base_table(), game=game_table(source=''))
    with pytest.raises(SystemExit):
        run(tmp_path, base_table(), game=game_table([1]))


def test_the_default_game_table_is_the_delivered_one():
    assert Path(gen.DEFAULT_GAME) == ROOT / 'tools' / 'threats_jeu.json'


# ---------- la lecture de vehicles.py par ast.parse : ce qu'elle refuse, et un cas commenté ----------
def one_type(body, extra=''):
    return 'class AirDefence:\n\n    class Gun(unittype.VehicleType):\n' + body + '\n' + extra


def gun_table():
    return {'source': 'x', 'excluded': [], 'systems': [system('gun', ['gun'], kind='aaa', sensor='shooter')]}


def refuse_text(tmp_path, vehicles, *needles):
    with pytest.raises(SystemExit) as e:
        run(tmp_path, gun_table(), vehicles=vehicles)
    msg = str(e.value)
    for n in needles:
        assert n in msg, (n, msg)
    return msg


GOOD = '        id = "gun"\n        detection_range = 0\n        threat_range = 2000\n'


def test_a_commented_range_is_read(tmp_path):
    v = one_type('        id = "gun"\n        detection_range = 0  # m\n        threat_range = 4000  # m\n')
    out = json.loads(run(tmp_path, gun_table(), vehicles=v).read_text(encoding='utf-8'))
    assert out['systems'][0]['fire_m'] == 4000 and out['systems'][0]['detect_m'] == 0


def test_the_file_is_read_as_text_and_never_run(tmp_path):
    v = 'raise RuntimeError("executed")\n' + one_type(GOOD)
    assert json.loads(run(tmp_path, gun_table(), vehicles=v).read_text(encoding='utf-8'))['systems'][0]['fire_m'] == 2000


def test_refuses_a_type_without_id(tmp_path):
    refuse_text(tmp_path, one_type('        detection_range = 0\n        threat_range = 2000\n'), 'Gun', 'id absent')


def test_refuses_an_id_that_is_not_a_literal_string(tmp_path):
    refuse_text(tmp_path, one_type('        id = NAME\n        threat_range = 2000\n'), 'Gun', 'id')
    refuse_text(tmp_path, one_type('        id = 12\n        threat_range = 2000\n'), 'Gun', 'id')
    refuse_text(tmp_path, one_type('        id = "a" + "b"\n        threat_range = 2000\n'), 'Gun', 'id')


@pytest.mark.parametrize('line', ['threat_range = 2000.0', 'threat_range = 2 * 1000', 'threat_range = RANGE', 'threat_range = "2000"', 'threat_range = -5.5', 'threat_range = True'])
def test_refuses_a_threat_range_that_is_not_an_integer_literal(tmp_path, line):
    refuse_text(tmp_path, one_type('        id = "gun"\n        ' + line + '\n'), 'gun', 'threat_range', 'entier littéral')


@pytest.mark.parametrize('line', ['detection_range = 9000.5', 'detection_range = 3 * 3000', 'detection_range = DET'])
def test_refuses_a_detection_range_that_is_not_an_integer_literal(tmp_path, line):
    refuse_text(tmp_path, one_type('        id = "gun"\n        ' + line + '\n        threat_range = 2000\n'), 'gun', 'detection_range', 'entier littéral')


def test_an_absent_range_is_zero(tmp_path):
    v = one_type('        id = "gun"\n        threat_range = 2000\n')
    assert json.loads(run(tmp_path, gun_table(), vehicles=v).read_text(encoding='utf-8'))['systems'][0]['detect_m'] == 0


def test_refuses_a_key_assigned_twice(tmp_path):
    refuse_text(tmp_path, one_type(GOOD + '        threat_range = 3000\n'), 'Gun', 'threat_range', 'deux fois')
    refuse_text(tmp_path, one_type(GOOD + '        id = "gun2"\n'), 'Gun', 'id', 'deux fois')


def test_refuses_an_inherited_type(tmp_path):
    refuse_text(tmp_path, one_type(GOOD, '    class Other(Gun):\n        id = "other"\n        threat_range = 1000\n'), 'Other', 'héritage')
    refuse_text(tmp_path, one_type(GOOD, '    class Two(unittype.VehicleType, Mixin):\n        id = "two"\n'), 'Two', 'héritage')
    refuse_text(tmp_path, one_type(GOOD, '    class Plain:\n        id = "plain"\n'), 'Plain', 'héritage')


def test_refuses_two_classes_with_the_same_id(tmp_path):
    refuse_text(tmp_path, one_type(GOOD, '    class Gun2(unittype.VehicleType):\n        id = "gun"\n        threat_range = 1\n'), 'gun', 'deux classes')


def test_refuses_when_no_class_is_read(tmp_path):
    refuse_text(tmp_path, 'class AirDefence:\n    pass\n', 'aucune classe')
    refuse_text(tmp_path, 'class Other:\n    pass\n', 'AirDefence')


def test_refuses_a_system_with_no_pieces(tmp_path):
    t = gun_table()
    t['systems'][0]['pieces'] = []
    with pytest.raises(SystemExit) as e:
        run(tmp_path, t, vehicles=one_type(GOOD))
    assert 'gun' in str(e.value) and 'aucune pièce' in str(e.value)


# ---------- la table livrée ----------
DATA = json.loads((ROOT / 'data' / 'threats.json').read_text(encoding='utf-8'))
INPUT = json.loads((ROOT / 'tools' / 'threat_systems.json').read_text(encoding='utf-8'))
GAME = json.loads((ROOT / 'tools' / 'threats_jeu.json').read_text(encoding='utf-8'))
KEYS = ['id', 'name_en', 'name_fr', 'kind', 'sensor', 'pieces', 'fire_m', 'detect_m', 'ceiling_m', 'floor_m', 'goldwolf', 'whiskey', 'gap']


def test_delivered_table_format():
    assert DATA['format'] == 'dcs-threats-v1' and DATA['gap_threshold'] == 0.1
    assert DATA['sensor_height_m'] == {'search': 10, 'fire-control': 5, 'shooter': 2}
    assert DATA['source'].startswith(GAME['source'] + ' ') and 'pydcs 1.0.0' in DATA['source'] and 'Goldwolf' in DATA['source']
    ids = [s['id'] for s in DATA['systems']]
    assert len(ids) == len(INPUT['systems']) and len(set(ids)) == len(ids)
    for s in DATA['systems']:
        assert s['kind'] in ('sam', 'aaa', 'radar') and s['sensor'] in DATA['sensor_height_m']
        assert isinstance(s['fire_m'], int) and isinstance(s['detect_m'], int) and s['pieces']
        assert s['floor_m'] is None or (type(s['floor_m']) is int and s['floor_m'] >= 0)
        if s['id'] not in GAME['systems']:
            assert s['floor_m'] is None
            if s['whiskey']:
                assert s['ceiling_m'] == s['whiskey']['ceiling_m']
            elif s['goldwolf']:
                assert s['ceiling_m'] == s['goldwolf']['ceiling_m']
            else:
                assert s['ceiling_m'] is None
        if not s['goldwolf']:
            assert s['gap'] is False


def test_game_table_and_delivered_table_agree():
    """La table du jeu fait foi pour ses systèmes (les quatre valeurs) ; les autres gardent le calcul et un plancher null. Aucune valeur écrite ici."""
    assert GAME['format'] == 'dcs-threats-game-v1'
    by = {s['id']: s for s in DATA['systems']}
    assert set(GAME['systems']) <= set(by)
    for sid, v in GAME['systems'].items():
        for k in ('detect_m', 'fire_m', 'ceiling_m', 'floor_m'):
            assert by[sid][k] == v[k], (sid, k)
    for sid, s in by.items():
        if sid not in GAME['systems']:
            assert s['floor_m'] is None, sid


def test_delivered_gap_is_recomputed_from_the_goldwolf_range_and_the_reference_range():
    """L'écart se mesure sur la portée de pydcs : relue ici pour les seuls systèmes que la table du jeu ne porte pas (leur portée est celle de pydcs)."""
    for s in DATA['systems']:
        g = s['goldwolf']
        if g is None:
            assert s['gap'] is False, s['id']
            continue
        if s['id'] in GAME['systems']:
            assert isinstance(s['gap'], bool), s['id']
            continue
        ref = s['detect_m'] if s['kind'] == 'radar' else s['fire_m']
        assert ref > 0, s['id']
        assert s['gap'] is (abs(g['range_m'] - ref) / ref > DATA['gap_threshold']), s['id']


def test_input_and_delivered_tables_agree():
    assert [s['id'] for s in INPUT['systems']] == [s['id'] for s in DATA['systems']]
    for i, d in zip(INPUT['systems'], DATA['systems']):
        for k in ('name_en', 'name_fr', 'kind', 'sensor', 'pieces'):
            assert i[k] == d[k], (i['id'], k)
        g = i.get('goldwolf')
        if g is None:
            assert d['goldwolf'] is None
        else:
            assert d['goldwolf'] == {'range_m': round(g['range_km'] * 1000), 'ceiling_m': round(g['ceiling_km'] * 1000), 'page': g['page']}
        w = i.get('whiskey')
        if w is None:
            assert d['whiskey'] is None
        else:
            assert d['whiskey'] == {'ceiling_m': round(w['ceiling_ft'] * 0.3048), 'page': w['page']}
        if i['id'] not in GAME['systems']:
            if w is not None:
                assert d['ceiling_m'] == d['whiskey']['ceiling_m']
            elif g is not None:
                assert d['ceiling_m'] == d['goldwolf']['ceiling_m']
            else:
                assert d['ceiling_m'] is None
        assert list(d) == KEYS


def test_the_whiskey_blocks_are_kept_for_the_cross_check():
    got = {s['id']: s['whiskey'] for s in DATA['systems'] if s['whiskey']}
    assert got == {i['id']: {'ceiling_m': round(i['whiskey']['ceiling_ft'] * 0.3048), 'page': i['whiskey']['page']} for i in INPUT['systems'] if i.get('whiskey')}


def test_no_page_embeds_the_threats_yet():
    for p in (ROOT / 'dist').glob('*.html'):
        assert 'dcs-threats-v1' not in p.read_text(encoding='utf-8'), p.name


# ---------- les formes d'affectation qu'on ne sait pas lire (addendum 2) ----------
@pytest.mark.parametrize('lines, name', [
    ('        id = "gun"\n        detection_range = threat_range = 2000\n', 'detection_range'),
    ('        id = "gun"\n        threat_range, detection_range = 2000, 0\n', 'detection_range'),
    ('        id = "gun"\n        (threat_range, other) = (2000, 1)\n', 'threat_range'),
    ('        id = "gun"\n        [detection_range, threat_range] = [0, 2000]\n', 'detection_range'),
    ('        id = other = "gun"\n        threat_range = 2000\n', 'id'),
    ('        id, extra = "gun", 1\n        threat_range = 2000\n', 'id'),
    ('        a = b = threat_range = 2000\n        id = "gun"\n', 'threat_range'),
])
def test_refuses_a_multi_target_or_tuple_assignment_naming_a_watched_key(tmp_path, lines, name):
    refuse_text(tmp_path, one_type(lines), 'Gun', name, 'plusieurs cibles ou à un tuple')


@pytest.mark.parametrize('lines, name', [
    (GOOD + '        threat_range += 1000\n', 'threat_range'),
    (GOOD + '        detection_range -= 1\n', 'detection_range'),
    (GOOD + '        id += "x"\n', 'id'),
])
def test_refuses_an_augmented_assignment_of_a_watched_key(tmp_path, lines, name):
    refuse_text(tmp_path, one_type(lines), 'Gun', name, 'affectation augmentée')


@pytest.mark.parametrize('block', [
    '        if True:\n            threat_range = 3000\n',
    '        for _ in range(1):\n            detection_range = 3000\n',
    '        while False:\n            threat_range = 3000\n',
    '        with ctx():\n            threat_range = 3000\n',
    '        try:\n            threat_range = 3000\n        except Exception:\n            pass\n',
    '        try:\n            pass\n        finally:\n            detection_range = 1\n',
    '        if True:\n            pass\n        else:\n            id = "other"\n',
    '        if True:\n            threat_range += 1\n',
    '        if True:\n            (threat_range, x) = (1, 2)\n',
])
def test_refuses_a_watched_key_assigned_in_a_block(tmp_path, block):
    refuse_text(tmp_path, one_type('        id = "gun"\n        threat_range = 2000\n' + block), 'Gun', 'dans un bloc')


def test_a_block_that_assigns_other_names_is_not_refused(tmp_path):
    v = one_type(GOOD + '        if True:\n            other = 1\n        tag = other_tag = 3\n        count += 1\n')
    assert json.loads(run(tmp_path, gun_table(), vehicles=v).read_text(encoding='utf-8'))['systems'][0]['fire_m'] == 2000
