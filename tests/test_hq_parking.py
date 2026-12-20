"""HQ crée un vol sur sa place (lot vol-parking) : la lecture du départ et des places du paquet, les appareils de la mission qui prennent une place, le plan des places (ordre du paquet, places retenues,
places demandées par les unités d'après), et l'écriture du groupe (TakeOffParking / TakeOffParkingHot, parking des unités) comme pydcs.
Les fonctions sont lues dans dist/dcs_hq.html et jouées par node, avec de faux accessoires (aucun .miz, aucune page) ; données fabriquées."""
import json
import math
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HQ = (ROOT / 'dist' / 'dcs_hq.html').read_text(encoding='utf-8')
NODE = shutil.which('node')
pytestmark = pytest.mark.skipif(NODE is None, reason='node absent')


def fn(name):
    i = HQ.index('function %s(' % name)
    j = HQ.index('{', i)
    depth, k = 0, j
    while True:
        c = HQ[k]
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return HQ[i:k + 1]
        k += 1


def const_line(name):
    m = re.search(r'^const %s = .*$' % name, HQ, re.M)
    assert m, name
    return m.group(0)


PRELUDE = '\n'.join([
    fn('uiKeyOk'),       # la garde commune de ui_block.py, telle que la page la porte
    "function t(k) { return k; }", "function escapeHtml(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\"/g, '&quot;'); }",
    "function tf(k) { return [k].concat(Array.prototype.slice.call(arguments, 1)).join('|'); }",
    const_line('PK_STAND_R'), const_line('PK_REPLACE_FIRST_M'), const_line('PK_CALLSIGNS'), const_line('PK_CS_RE'), const_line('DEL_ALL_CATS'), const_line('PK_SPEED_HELI'),
    fn('pkNum'), fn('pkStandOf'), fn('pkDepartureOf'), fn('pkOnStand'), fn('pkStandKey'), fn('pkStandTaken'), fn('pkStandNat'), fn('pkStandPlan'), fn('pkStandLinesHtml'),
    fn('pkNameKey'), fn('pkIsNum'), fn('pkRoutePoint'), fn('pkClean'), fn('pkUnitName'), fn('pkAirStart'), fn('pkReplaceFirst'), fn('pkPassPoint'), fn('pkGroupFlags'), fn('pkCsOfNode'),
    fn('_astGetKey'), fn('dynNum'), fn('dynStr'), fn('delRoot'), fn('delEachList'), fn('pkMissionScan'), fn('pkBuildGroup'),
    # une arborescence Lua fabriquée : des tables, des nombres et des chaînes, comme le lecteur du .miz les donne
    """function N(v) {
      if (typeof v === 'number') return { kind: 'number', value: v };
      if (typeof v === 'string') return { kind: 'string', value: v };
      return { kind: 'table', entries: Object.keys(v).map(k => ({ key: /^\\d+$/.test(k) ? { kind: 'int', value: Number(k) } : { kind: 'string', value: k }, value: N(v[k]) })) };
    }""",
    "function unitsOf(arr) { const o = {}; arr.forEach((u, i) => { o[i + 1] = u; }); return o; }",
    "function groupsOf(arr) { const o = {}; arr.forEach((g, i) => { o[i + 1] = g; }); return o; }",
    # les accessoires de pkBuildGroup
    "function pkTpl(type) { return { heli: true, width: 4, task_default: 'CAS', radio_frequency: 251, property_defaults: {}, fuel_max: 500, flare: 192, chaff: 0 }; }",
    "function pkSideCountries() { return [{ name: 'Russia', node: N({}) }]; }",
    "function pkCountryCsForm() { return 'number'; }",
    "function pkCallsigns(fl) { return fl.units.map((u, i) => 100 + i); }",
    "function pkWingLivery() { return ''; }",
    "function pkRadioArg() { return ''; }", "function pkChanArg() { return ''; }",
])


def run(body):
    r = subprocess.run([NODE, '-e', PRELUDE + '\n' + body], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_departure_and_stand_are_read_or_ignored():
    out = run("""
      const st = (n, id, x, y) => ({ parking: n, parking_id: id, x: x, y: y });
      const r = {};
      r.air = pkDepartureOf({ start: 'air', airdromeId: null, stands: [] });
      r.ground = pkDepartureOf({ start: 'ground' });
      r.parking = pkDepartureOf({ start: 'parking', airdromeId: 44, airdrome: 'Akrotiri', x: 1, y: 2, stands: [st(36, 'H1', 10, 20), st(36, 'dup', 0, 0), { parking: 'x' }, null, st(35, 'H2', 11, 21)] });
      r.hot = pkDepartureOf({ start: 'parkingHot', airdromeId: 44, x: 1, y: 2 });                     // sans nom : l'identifiant
      r.junk = [pkDepartureOf(null), pkDepartureOf([]), pkDepartureOf({}), pkDepartureOf({ start: 'fly' }), pkDepartureOf({ start: 'parking', airdromeId: '44', x: 1, y: 2 }), pkDepartureOf({ start: 'parking', airdromeId: 44, x: 1 })];
      r.stand = [pkStandOf(st(36, 'H1', 1, 2)), pkStandOf(null), pkStandOf(st(-1, 'H1', 1, 2)), pkStandOf(st(1.5, 'H1', 1, 2)), pkStandOf({ parking: 1, parking_id: '', x: 1, y: 2 }), pkStandOf({ parking: 1, parking_id: 'A', x: 'a', y: 2 })];
      r.on = [pkOnStand({ dep: r.parking }), pkOnStand({ dep: r.hot }), pkOnStand({ dep: r.air }), pkOnStand({ dep: null })];
      console.log(JSON.stringify(r));
    """)
    assert out['air'] == {'start': 'air'} and out['ground'] == {'start': 'ground'}
    assert out['parking']['airdromeId'] == 44 and out['parking']['airdrome'] == 'Akrotiri'
    assert [s['id'] for s in out['parking']['stands']] == ['H1', 'H2']        # un doublon de parking, une place illisible : écartés
    assert out['hot']['airdrome'] == '44' and out['hot']['start'] == 'parkingHot' and out['hot']['stands'] == []
    assert out['junk'] == [None] * 6                                           # illisible ou absent : le lot A
    assert out['stand'][0] == {'n': 36, 'id': 'H1', 'x': 1, 'y': 2} and out['stand'][1:] == [None] * 5
    assert out['on'] == [True, True, False, False]


def test_mission_scan_reads_aircraft_positions_only():
    out = run("""
      const u = (x, y, extra) => Object.assign({ x: x, y: y, name: 'n' + x, unitId: 1 }, extra || {});
      const mission = N({ coalition: {
        blue: { country: { 1: { name: 'USA',
          plane: { group: groupsOf([{ groupId: 1, name: 'P', units: unitsOf([u(1, 1, { skill: 'Client' }), u(2, 2)]) }]) },
          helicopter: { group: groupsOf([{ groupId: 2, name: 'H', units: unitsOf([u(3, 3)]) }]) },
          vehicle: { group: groupsOf([{ groupId: 3, name: 'V', units: unitsOf([u(4, 4)]) }]) },
          static: { group: groupsOf([
            { groupId: 4, name: 'S1', units: unitsOf([u(5, 5, { category: 'Planes' })]) },
            { groupId: 5, name: 'S2', units: unitsOf([u(6, 6, { category: 'Helicopters' })]) },
            { groupId: 6, name: 'S3', units: unitsOf([u(7, 7, { category: 'Fortifications' })]) },
            { groupId: 7, name: 'S4', units: unitsOf([u(8, 8)]) } ]) } } } },
        red: { country: { 1: { name: 'Russia', ship: { group: groupsOf([{ groupId: 8, name: 'B', units: unitsOf([u(9, 9)]) }]) } } } } } });
      const sc = pkMissionScan({ ast: mission });
      console.log(JSON.stringify({ air: sc.air.map(a => a.x).sort((a, b) => a - b), maxG: sc.maxG, units: sc.units.size }));
    """)
    assert out['air'] == [1, 2, 3, 5, 6]       # les unités avion et hélicoptère, les statiques avion et hélicoptère ; ni véhicule, ni navire, ni fortification, ni statique sans catégorie
    assert out['maxG'] == 8 and out['units'] == 9


def test_stand_is_taken_within_ten_meters_of_its_center():
    out = run("""
      const sc = { air: [{ x: 100, y: 100 }] };
      const at = (dx, dy) => pkStandTaken(sc, { x: 100 + dx, y: 100 + dy });
      console.log(JSON.stringify([at(0, 0), at(9.9, 0), at(0, -9.9), at(10, 0), at(7.1, 7.1), at(15, 0)]));
    """)
    assert out == [True, True, True, False, False, False]


STANDS = """
  const S = [['H1', 36, 0, 0], ['H2', 35, 40, 0], ['H3', 34, 0, 60], ['H4', 33, 50, 63.6], ['H5', 32, 200, 0], ['A1', 43, 500, 0]].map(a => ({ id: a[0], n: a[1], x: a[2], y: a[3] }));
  const byId = id => S.find(s => s.id === id);
  const dep = (start) => ({ start: start || 'parking', airdromeId: 44, airdrome: 'Akrotiri', x: 0, y: 0, stands: S.slice() });
  const U = (req, pick) => ({ name: '', type: 'Mi-24P', stand: req ? byId(req) : null, pick: pick === undefined ? null : pick });
  const F = (name, units, o) => Object.assign({ groupName: name, dep: dep(), units: units, create: true, canCreate: true, side: 'red', supBy: null, why: null, whyArgs: [], offer: true, sp: null }, o || {});
  const ids = f => f.sp ? f.sp.map(e => e.chosen && e.chosen.id) : null;
  const seqOf = fs => fs.map(fl => ({ pk: {}, fl: fl }));
"""


def test_plan_keeps_free_places_and_replaces_taken_ones_by_the_nearest_free():
    out = run(STANDS + """
      const sc = { air: [{ x: 0, y: 0 }] };       // un appareil de la mission sur H1
      const a = F('A', [U('H1'), U('H2')]), b = F('B', [U('H3')]);
      pkStandPlan(seqOf([a, b]), sc);
      const r = { a: ids(a), b: ids(b), taken: a.sp.map(e => e.taken), lists: a.sp.map(e => e.cands && e.cands.map(c => [c.s.id, Math.round(c.d)])) };
      console.log(JSON.stringify(r));
    """)
    # A-1 : H1 prise ; les candidates : ni H1 (mission), ni H2 (demandée plus loin), ni H3 (demandée par B) : H4 à 81 m en tête, puis H5 (200 m), A1 (500 m)
    assert out['a'] == ['H4', 'H2'] and out['b'] == ['H3']
    assert out['taken'] == [True, False]
    assert out['lists'][0] == [['H4', 81], ['H5', 200], ['A1', 500]] and out['lists'][1] is None


def test_plan_variant_unchecked_flight_frees_its_places():
    out = run(STANDS + """
      const sc = { air: [{ x: 0, y: 0 }] };
      const a = F('A', [U('H1'), U('H2')]), b = F('B', [U('H3')], { create: false });
      pkStandPlan(seqOf([a, b]), sc);
      console.log(JSON.stringify({ a: ids(a), b: b.sp, first: a.sp[0].cands.map(c => [c.s.id, Math.round(c.d)]) }));
    """)
    assert out['a'] == ['H3', 'H2'] and out['b'] is None            # H3 n'est plus demandée : elle devient la plus proche, à 60 m
    assert out['first'][0] == ['H3', 60]


def test_plan_places_taken_by_earlier_units_and_flights():
    out = run(STANDS + """
      const sc = { air: [] };
      // B demande H1 que A garde (A passe d'abord) ; C n'a pas de place : la plus proche de la base, puis de celle de l'unité d'avant
      const a = F('A', [U('H1')]), b = F('B', [U('H1')]), c = F('C', [U(null), U(null)]);
      pkStandPlan(seqOf([a, b, c]), sc);
      console.log(JSON.stringify({ a: ids(a), b: ids(b), c: ids(c), bt: b.sp[0].taken, cTaken: c.sp.map(e => e.taken), cReq: c.sp.map(e => e.req) }));
    """)
    assert out['a'] == ['H1'] and out['b'] == ['H2'] and out['bt'] is True
    assert out['c'] == ['H3', 'H4']                                  # H1 et H2 retenues plus haut ; de la base : H3 (60 m) ; de H3 : H4 (à 50 m) plutôt que H5
    assert out['cTaken'] == [False, False] and out['cReq'] == [None, None]


def test_plan_user_pick_is_followed_and_recalculated():
    out = run(STANDS + """
      const sc = { air: [{ x: 0, y: 0 }] };
      const a = F('A', [U('H1', 32), U('H2')]), b = F('B', [U('H3')]);
      pkStandPlan(seqOf([a, b]), sc);
      const r1 = ids(a), b1 = ids(b);
      const a2 = F('A', [U('H1', 99), U('H2')]);       // une place qui n'est plus offerte : la plus proche
      pkStandPlan(seqOf([a2]), sc);
      console.log(JSON.stringify({ r1: r1, b1: b1, r2: ids(a2) }));
    """)
    assert out['r1'] == ['H5', 'H2'] and out['b1'] == ['H3']
    assert out['r2'] == ['H3', 'H2']


def test_plan_without_free_stand_refuses_the_flight_and_returns_its_places():
    out = run(STANDS + """
      const sc = { air: S.map(s => ({ x: s.x, y: s.y })) };      // toutes prises
      const a = F('A', [U('H1')]);
      pkStandPlan(seqOf([a]), sc);
      const sc2 = { air: [{ x: 0, y: 0 }] };
      // A garde H2 puis n'a plus rien pour sa 2e unité (sans place) ; son H2 doit revenir à B
      const dd = dep(); dd.stands = [byId('H1'), byId('H2')];
      const p = F('P', [U('H2'), U('H1')], { dep: dd }), q = F('Q', [U('H2')], { dep: dd });
      pkStandPlan(seqOf([p, q]), sc2);
      console.log(JSON.stringify({ why: a.why, args: a.whyArgs, can: a.canCreate, offer: a.offer, chosen: ids(a), p: [p.why, p.canCreate, ids(p)], q: [q.why, q.canCreate, ids(q)] }));
    """)
    assert out['why'] == 'noStand' and out['args'] == ['Akrotiri'] and out['can'] is False and out['offer'] is True and out['chosen'] == [None]
    # P : H2 libre, H1 prise (mission) et aucune autre place : P est refusé ; Q retrouve H2 que P a rendue
    assert out['p'][0] == 'noStand' and out['p'][1] is False
    assert out['q'] == [None, True, ['H2']]


def test_plan_ignores_what_is_not_a_flight_to_create_on_a_stand():
    out = run(STANDS + """
      const sc = { air: [] };
      const air = F('Air', [U('H1')], { dep: { start: 'air' } });
      const lotA = F('LotA', [U('H1')], { dep: null });
      const off = F('Off', [U('H1')], { create: false });
      const sup = F('Sup', [U('H1')], { supBy: {} });
      const bad = F('Bad', [U('H1')], { canCreate: false });
      const ok = F('Ok', [U('H1')]);
      pkStandPlan(seqOf([air, lotA, off, sup, bad, ok]), sc);
      console.log(JSON.stringify({ sp: [air, lotA, off, sup, bad].map(f => f.sp), ok: ids(ok) }));
    """)
    assert out['sp'] == [None] * 5 and out['ok'] == ['H1']      # aucun d'eux ne retient H1


# ----- Addendum 1 : place hors du paquet (Q3), vol sans coalition (Q4), place retenue par un vol du paquet (Q5) -----
def test_plan_a_requested_stand_the_package_does_not_list_is_no_stand():
    out = run(STANDS + """
      const sc = { air: [] };
      const dd = dep(); dd.stands = S.filter(s => s.id !== 'A1');       // la liste du paquet : le vol n'a plus A1 (le type ne la prend pas)
      const a = F('A', [U('H1'), U('A1')], { dep: dd });
      pkStandPlan(seqOf([a]), sc);
      console.log(JSON.stringify({ ids: ids(a), req: a.sp.map(e => e.req && e.req.id), taken: a.sp.map(e => e.taken), cands: a.sp[1].cands.map(c => c.s.id) }));
    """)
    assert out['ids'] == ['H1', 'H2']          # A1 n'est pas demandée : « sans place », la plus proche de la place de l'unité d'avant (H1 retenue : H2)
    assert out['req'] == ['H1', None] and out['taken'] == [False, False] and 'A1' not in out['cands']


def test_plan_a_flight_without_a_side_holds_nothing_and_excludes_nothing():
    out = run(STANDS + """
      const sc = { air: [{ x: 0, y: 0 }] };
      const a = F('A', [U('H1'), U('H2')]), b = F('B', [U('H3')], { side: '' });       // B est coché mais sans coalition : l'application ne le crée pas
      pkStandPlan(seqOf([a, b]), sc);
      const r = { a: ids(a), first: a.sp[0].cands.map(c => [c.s.id, Math.round(c.d)]), b: ids(b) };
      const c = F('C', [U('H3')], { side: '' }), d = F('D', [U('H3')]);       // C passe avant D : ne retient pas H3
      pkStandPlan(seqOf([c, d]), sc);
      r.d = ids(d); r.dTaken = d.sp[0].taken; r.c = ids(c);
      console.log(JSON.stringify(r));
    """)
    assert out['a'] == ['H3', 'H2'] and out['first'][0] == ['H3', 60]       # H3 n'est plus demandée par B : la variante du cadrage
    assert out['b'] == ['H4']                                                 # son plan est montré : H3 est retenue par A, qui sera créé, B s'en voit proposer une autre
    assert out['d'] == ['H3'] and out['dTaken'] is False and out['c'] == ['H3']


def test_plan_a_stand_held_by_an_earlier_flight_of_the_package_says_so():
    out = run(STANDS + """
      const sc = { air: [{ x: 0, y: 0 }] };
      const a = F('CAESAR', [U('H3')]), b = F('HIND 2', [U('H3')]), c = F('MIS', [U('H1')]);
      pkStandPlan(seqOf([a, b, c]), sc);
      const lines = fl => fl.sp.map((e, ui) => [e.req && e.req.id, e.heldBy, e.taken]);
      const html = fl => pkStandLinesHtml(fl, '', false).replace(/<select.*?<\\/select>/g, '');
      console.log(JSON.stringify({ b: lines(b), c: lines(c), hb: html(b), hc: html(c), hok: html(a) }));
    """)
    assert out['b'] == [['H3', 'CAESAR', True]] and out['c'] == [['H1', None, True]]      # H1 : prise dans la mission, H3 : retenue par CAESAR
    assert 'pk.st.held|' in out['hb'] and 'CAESAR' in out['hb'] and 'pk.st.taken' not in out['hb']
    assert 'pk.st.taken|' in out['hc'] and 'pk.st.held' not in out['hc']
    assert 'pk.st.ok|' in out['hok']


def test_plan_a_flight_without_a_side_does_not_put_two_of_its_units_on_one_stand():
    out = run(STANDS + """
      const sc = { air: [{ x: 0, y: 0 }] };       // un appareil de la mission sur H1
      const mk = side => [F('A', [U('H1'), U('H2')], { side: side }), F('B', [U('H3')])];
      const r = {};
      [ '', 'red' ].forEach(side => {
        const [a, b] = mk(side);
        pkStandPlan(seqOf([a, b]), sc);
        r[side || 'none'] = { a: ids(a), b: ids(b), first: a.sp[0].cands.map(c => [c.s.id, Math.round(c.d)]) };
      });
      const x = F('X', [U('H2'), U('H2')], { side: '' }), y = F('Y', [U('H2')]);      // deux unités de X demandent H2 : la seconde ne la prend pas, et X ne la retient pas pour Y
      pkStandPlan(seqOf([x, y]), sc);
      r.same = { x: ids(x), y: ids(y), held: x.sp[1].heldBy, taken: x.sp.map(e => e.taken) };
      console.log(JSON.stringify(r));
    """)
    assert out['none'] == out['red']                                  # sans coalition ou avec : les mêmes propositions
    assert out['none']['a'] == ['H4', 'H2'] and out['none']['first'][0] == ['H4', 81]
    assert out['same']['x'] == ['H2', 'H4'] and out['same']['y'] == ['H2'] and out['same']['held'] == 'X' and out['same']['taken'] == [False, True]


# ----- l'écriture -----
BUILD = """
  const fl = (o) => Object.assign({ groupName: 'CAESAR', side: 'red', country: 'Russia', heli: true, start: 'parking', dep: { start: 'parking', airdromeId: 44, airdrome: 'Akrotiri', x: -35778.63, y: -268906.12, stands: [] },
    chk: { route: true, radios: true, loadout: true, livery: true }, avail: { route: true, radios: false, loadout: false, livery: false }, groupFrequency: null,
    route: { 1: { x: -35775.78, y: -268903.87, alt: 0, alt_type: 'BARO', type: 'Turning Point', action: 'Turning Point', speed: 61.11, name: 'AKROTIRI' }, 2: { x: -26026.17, y: -297606.2, alt: 30, alt_type: 'RADIO', speed: 61.11, name: 'WP1' } },
    units: [{ name: '', type: 'Mi-24P', onboardNum: '', radios: [], liveryId: null, addProp: null, payload: null }, { name: '', type: 'Mi-24P', onboardNum: '', radios: [], liveryId: null, addProp: null, payload: null }],
    sp: [{ chosen: { n: 33, id: 'H4', x: -35850.55, y: -269570.47 } }, { chosen: { n: 35, id: 'H2', x: -35829.12, y: -269466.06 } }] }, o || {});
  const work = { ast: N({ coalition: { red: { country: { 1: { name: 'Russia' } } } } }) };
  const pt = (g, k) => { const p = g.route.points[k]; return p ? { type: p.type, action: p.action, airdromeId: p.airdromeId === undefined ? null : p.airdromeId, x: p.x, y: p.y, alt: p.alt, alt_type: p.alt_type, speed: p.speed, ETA_locked: p.ETA_locked, name: p.name } : null; };
  const un = u => ({ parking: u.parking, parking_id: u.parking_id, x: u.x, y: u.y, alt: u.alt, alt_type: u.alt_type, speed: u.speed, heading: u.heading, psi: u.psi });
"""


def test_build_group_on_the_stand_faces_the_first_leg():
    out = run(BUILD + """
      const g = pkBuildGroup(work, fl()).group, r = {};
      r.n = Object.keys(g.route.points).length; r.p1 = pt(g, 1); r.p2 = pt(g, 2);
      r.units = Object.values(g.units).map(un); r.gxy = [g.x, g.y];
      console.log(JSON.stringify(r));
    """)
    assert out['n'] == 2                       # le point AKROTIRI du paquet, à 4 m de la base, est remplacé
    assert out['p1'] == {'type': 'TakeOffParking', 'action': 'From Parking Area', 'airdromeId': 44, 'x': -35850.55, 'y': -269570.47, 'alt': 0, 'alt_type': 'BARO', 'speed': 0, 'ETA_locked': True, 'name': ''}
    assert out['p2']['name'] == 'WP1' and out['p2']['airdromeId'] is None and out['p2']['ETA_locked'] is False
    hd = math.atan2(out['p2']['y'] - out['p1']['y'], out['p2']['x'] - out['p1']['x'])      # le cap de l'éditeur de DCS : point 1 -> point 2, le même pour tout le groupe
    assert len(out['units']) == 2
    for u, (n, sid, x, y) in zip(out['units'], [(33, 'H4', -35850.55, -269570.47), (35, 'H2', -35829.12, -269466.06)]):
        assert (u['parking'], u['parking_id'], u['x'], u['y'], u['alt'], u['alt_type'], u['speed']) == (n, sid, x, y, 0, 'BARO', 0)
        assert abs(u['heading'] - hd) < 1e-12 and abs(u['psi'] + hd) < 1e-12
    assert out['gxy'] == [-35850.55, -269570.47]       # le groupe est au point 1


def test_build_group_on_the_stand_without_a_second_point_keeps_heading_0():
    out = run(BUILD + """
      const o = fl(); delete o.route[2];
      const g = pkBuildGroup(work, o).group;
      console.log(JSON.stringify({ n: Object.keys(g.route.points).length, units: Object.values(g.units).map(un) }));
    """)
    assert out['n'] == 1
    assert [(u['heading'], u['psi']) for u in out['units']] == [(0, 0), (0, 0)]


def test_build_group_on_the_stand_without_a_route_has_the_stand_as_its_only_point():
    out = run(BUILD + """
      const r = {};
      [['cold', 'parking', 'TakeOffParking', 'From Parking Area'], ['hot', 'parkingHot', 'TakeOffParkingHot', 'From Parking Area Hot']].forEach(([k, start, ty, ac]) => {
        const o = fl({ start, route: null, avail: { route: false, radios: false, loadout: false, livery: false } });
        o.dep.start = start;
        const g = pkBuildGroup(work, o).group;
        r[k] = { n: Object.keys(g.route.points).length, p1: pt(g, 1), units: Object.values(g.units).map(un), gxy: [g.x, g.y] };
      });
      console.log(JSON.stringify(r));
    """)
    for k, ty, ac in [('cold', 'TakeOffParking', 'From Parking Area'), ('hot', 'TakeOffParkingHot', 'From Parking Area Hot')]:
        o = out[k]
        assert o['n'] == 1                     # le seul point : la place choisie
        assert o['p1'] == {'type': ty, 'action': ac, 'airdromeId': 44, 'x': -35850.55, 'y': -269570.47, 'alt': 0, 'alt_type': 'BARO', 'speed': 0, 'ETA_locked': True, 'name': ''}
        assert [(u['parking'], u['parking_id'], u['heading']) for u in o['units']] == [(33, 'H4', 0), (35, 'H2', 0)]
        assert o['gxy'] == [-35850.55, -269570.47]


def test_build_group_hot_start_and_a_first_point_far_from_the_base_is_kept_as_point_2():
    out = run(BUILD + """
      const o = fl({ start: 'parkingHot', route: { 1: { x: -20000, y: -280000, alt: 100, alt_type: 'RADIO', speed: 61.11, name: 'IP', airdromeId: 44 }, 2: { x: -15000, y: -285000, alt: 100, alt_type: 'RADIO', speed: 61.11, name: 'OBJ' } } });
      o.dep.start = 'parkingHot'; o.units.pop(); o.sp.pop();
      const g = pkBuildGroup(work, o).group, r = {};
      r.n = Object.keys(g.route.points).length; r.p1 = pt(g, 1); r.p2 = pt(g, 2); r.p3 = pt(g, 3); r.units = Object.values(g.units).map(un);
      console.log(JSON.stringify(r));
    """)
    assert out['n'] == 3
    assert out['p1']['type'] == 'TakeOffParkingHot' and out['p1']['action'] == 'From Parking Area Hot' and out['p1']['airdromeId'] == 44
    assert out['p2'] == {'type': 'Turning Point', 'action': 'Turning Point', 'airdromeId': None, 'x': -20000, 'y': -280000, 'alt': 100, 'alt_type': 'RADIO', 'speed': 61.11, 'ETA_locked': False, 'name': 'IP'}
    assert out['p3']['name'] == 'OBJ' and len(out['units']) == 1


def test_build_group_in_the_air_and_on_the_ground_stay_as_before():
    out = run(BUILD + """
      const air = pkBuildGroup(work, fl({ start: 'air', dep: null, sp: null })).group, gnd = pkBuildGroup(work, fl({ start: 'ground', dep: { start: 'ground' }, sp: null })).group;
      console.log(JSON.stringify({ air: [pt(air, 1), air.units[1].parking, air.units[1].heading !== 0 || air.units[1].alt > 0], gnd: [pt(gnd, 1), Object.keys(gnd.route.points).length] }));
    """)
    air, gnd = out['air'], out['gnd']
    assert air[0]['type'] == 'Turning Point' and air[0]['airdromeId'] is None and air[0]['ETA_locked'] is True and air[0]['alt'] > 0
    assert air[1] is None and air[2] is True          # une unité en vol : aucune place, une altitude
    assert gnd[0]['type'] == 'TakeOffGround' and gnd[0]['action'] == 'From Ground Area' and gnd[1] == 2


def test_build_group_on_the_stand_refuses_a_plan_without_a_place():
    r = subprocess.run([NODE, '-e', PRELUDE + '\n' + BUILD + """
      try { pkBuildGroup(work, fl({ sp: null })); console.log('no error'); } catch (e) { console.log('error ' + JSON.stringify(e.pkErrors)); }
      try { const o = fl(); o.sp[1].chosen = null; pkBuildGroup(work, o); console.log('no error'); } catch (e) { console.log('error ' + JSON.stringify(e.pkErrors)); }
    """], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines() == ['error [{"key":"pk.e.created","args":[]}]'] * 2


def test_plan_existing_flight_takes_part_keeps_its_places_and_is_not_blocked_by_its_own_aircraft():
    out = run(STANDS + """
      // NEUF est déjà dans la mission (gid 7) : ses deux appareils sont sur H1 et H2 ; un appareil d'un autre groupe (gid 9) est sur H3
      const sc = { air: [{ x: 0, y: 0, gid: 7 }, { x: 40, y: 0, gid: 7 }, { x: 0, y: 60, gid: 9 }] };
      const ex = F('NEUF', [U('H4'), U('H2'), U('H5')], { found: true, gid: 7, depOn: true, inMiz: [true, true, false], create: undefined, canCreate: false, side: undefined, offer: false });
      const nw = F('AUTRE', [U('H4')]);       // un vol à créer qui demande H4 : NEUF la retient avant lui
      pkStandPlan(seqOf([ex, nw]), sc);
      const idsN = f => f.sp.map(e => e && e.chosen && e.chosen.id);
      console.log(JSON.stringify({ ex: idsN(ex), exTaken: ex.sp.map(e => e && e.taken), nw: ids(nw), nwHeld: nw.sp[0].heldBy, depNoStand: ex.depNoStand, why: ex.why }));
    """)
    assert out['ex'] == ['H4', 'H2', None] and out['exTaken'][:2] == [False, False]       # ses propres appareils ne prennent pas les places ; la 3e unité n'a pas d'unité dans la mission : pas de place
    assert out['ex'][2] is None and out['nwHeld'] == 'NEUF' and out['nw'] == ['H5'] and not out.get('depNoStand') and out.get('why') is None


def test_plan_existing_flight_without_a_free_stand_keeps_the_mission_departure_and_returns_its_places():
    out = run(STANDS + """
      const sc = { air: S.filter(s => s.id !== 'H2').map(s => ({ x: s.x, y: s.y, gid: 3 })) };      // toutes prises par le groupe 3, sauf H2
      const dd = dep(); dd.stands = [byId('H1'), byId('H2')];
      const ex = F('EXIST', [U('H2'), U('H1')], { found: true, gid: 7, depOn: true, inMiz: [true, true], dep: dd, create: undefined, canCreate: false, side: undefined });
      const nw = F('NOUVEAU', [U('H2')], { dep: dd });
      pkStandPlan(seqOf([ex, nw]), sc);
      console.log(JSON.stringify({ noStand: ex.depNoStand, why: ex.why, nw: ids(nw), nwWhy: nw.why, nwDepNoStand: nw.depNoStand }));
    """)
    assert out['noStand'] is True and out.get('why') is None        # un vol existant : le départ de la mission est gardé, rien n'est « refusé »
    assert out['nw'] == ['H2'] and out['nwWhy'] is None         # H2, qu'il retenait, est rendue


def test_no_stand_for_a_created_flight_never_says_mission_departure_kept():
    out = run(STANDS + """
      const sc = { air: S.map(s => ({ x: s.x, y: s.y, gid: 3 })) };
      const a = F('ABSENT', [U('H1')]);
      pkStandPlan(seqOf([a]), sc);
      console.log(JSON.stringify({ why: a.why, args: a.whyArgs, depNoStand: !!a.depNoStand, can: a.canCreate }));
    """)
    assert out == {'why': 'noStand', 'args': ['Akrotiri'], 'depNoStand': False, 'can': False}
    # pk.w.noStandDep ne s'écrit que sous la condition du vol existant (fl.depOn) : jamais pour un vol créé
    lines = HQ.splitlines()
    uses = [i for i, ln in enumerate(lines) if "pk.w.noStandDep" in ln and "'pk.w.noStandDep':" not in ln]
    assert len(uses) == 2 and all('fl.found && fl.depOn' in ' '.join(lines[max(0, i - 3):i + 1]) or 'fl.depOn' in lines[i] for i in uses), uses
    fr = re.search(r"'pk\.why\.noStand': '([^']*)'", HQ).group(1)
    assert 'Départ' not in fr and 'gardé' not in fr
