"""Un vol pris dans la mission d'HQ garde sa base, ses places ou son navire : HQ partage le type du navire et les places d'aérodrome, le Flight Configurator reprend le départ à l'import
de la mission et en garde l'empreinte (depMission), le paquet le dit (departure.mission), HQ garde alors le départ de la mission.
Le .miz est fabriqué (tests/miz_fixture.py) puis complété ici : des vols bleus sur une base (à froid, moteurs en route, piste), au sol, sur le pont de navires, d'un FARP, d'un aérodrome inconnu ;
HQ et le Flight Configurator s'ouvrent par le shell, sans réseau et sans Ready Room ; le .miz sauvegardé est relu en texte."""
import json
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import miz_fixture  # noqa: E402
from banc_attente import attendre, attendre_outil  # noqa: E402
from test_hq_depart_navire import cards, check_create, hq_frame  # noqa: E402
from test_hq_depart_paquet import apply, load_package, parse_lua, save  # noqa: E402

from _navigateur import CHROMIUM  # noqa: E402
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

# --- la base (Incirlik) et ses places, de data/parkings.json ---
BASE = next(a for a in json.loads((ROOT / 'data' / 'parkings.json').read_text(encoding='utf-8'))['theatres']['Syria'] if a[1] == 'Incirlik')
BASE_ID = BASE[0]
PLACE = {p[0]: p for p in BASE[4]}      # parking -> [parking, parking_id, x, y, marques, longueur, largeur, hauteur]
REFUSEE = 5                              # une place trop étroite pour un Mi-24P
OTHER_BASE = 44                          # Akrotiri

# --- les navires et le FARP : unitId -> (nom, type, x, y) ---
TARAWA, STENNIS, PERRY, MOD, FARP = 801, 802, 803, 804, 810
SHIPS_IN = {TARAWA: ('Tarawa-1', 'LHA_Tarawa', 1000, 2000), STENNIS: ('Stennis-1', 'Stennis', 5000, 6000), PERRY: ('Perry-1', 'PERRY', 3000, 4000), MOD: ('Mod-1', 'NavireDeMod', 7000, 8000)}

HOW = {'air': ('Turning Point', 'Turning Point'), 'cold': ('TakeOffParking', 'From Parking Area'), 'hot': ('TakeOffParkingHot', 'From Parking Area Hot'), 'runway': ('TakeOff', 'From Runway'),
       'ground': ('TakeOffGround', 'From Ground Area'), 'groundHot': ('TakeOffGroundHot', 'From Ground Area Hot')}

# nom -> (départ, lien du point 1, places (None : sans les clés), lien du dernier point)
GROUPS = {
    'FROID': ('cold', {'airdromeId': BASE_ID}, [4, 3], None),
    'CHAUD': ('hot', {'airdromeId': BASE_ID}, [2, 1], None),
    'REFUS': ('cold', {'airdromeId': BASE_ID}, [REFUSEE], None),
    'PISTE': ('runway', {'airdromeId': BASE_ID}, [None], None),
    'SOL': ('ground', {}, [None], None),
    'SOLCHAUD': ('groundHot', {}, [None], None),
    'PONT': ('cold', {'helipadId': TARAWA, 'linkUnit': TARAWA}, [1, 2], {'helipadId': TARAWA, 'linkUnit': TARAWA}),
    'PONTAUTRE': ('hot', {'helipadId': STENNIS, 'linkUnit': STENNIS}, [3], {'helipadId': TARAWA, 'linkUnit': TARAWA}),
    'SANSPLAN': ('cold', {'linkUnit': PERRY}, [1], None),
    'MODSHIP': ('cold', {'helipadId': MOD, 'linkUnit': MOD}, [1], None),
    'FARPVOL': ('cold', {'helipadId': FARP, 'linkUnit': FARP}, [1], None),
    'LOIN': ('cold', {'airdromeId': 9999}, [1], None),
}
MARKED = ['FROID', 'CHAUD', 'REFUS', 'SOL', 'SOLCHAUD', 'PONT', 'PONTAUTRE', 'SANSPLAN']
SAID = {'PISTE': 'piste, Incirlik', 'MODSHIP': 'FARP ou navire hors de la table', 'FARPVOL': 'FARP ou navire hors de la table', 'LOIN': 'aérodrome hors de la table'}
KEPT = 'Départ repris de la mission d’HQ. Tant que vous n’y touchez pas, HQ le garde tel quel.'
HQ_KEPT = 'Départ : celui de la mission, inchangé'


# --- le .miz ---
def lua(v):
    if isinstance(v, dict):
        return '{ %s}' % ''.join('[%s] = %s, ' % (k if isinstance(k, int) else '"%s"' % k, lua(x)) for k, x in v.items())
    if isinstance(v, bool):
        return 'true' if v else 'false'
    return '"%s"' % v if isinstance(v, str) else repr(v)


def _point(typ, action, x, y, link=None, **kw):
    return dict({'type': typ, 'action': action, 'x': x, 'y': y, 'alt': 0, 'alt_type': 'BARO', 'speed': 50, 'task': {'id': 'ComboTask', 'params': {'tasks': {}}}}, **(link or {}), **kw)


def _group(i, name, text, spec):
    how, link, places, land = spec
    sid = link.get('helipadId', link.get('linkUnit'))
    x, y = SHIPS_IN[sid][2:] if sid in SHIPS_IN else PLACE[places[0]][2:4] if link.get('airdromeId') == BASE_ID and places[0] is not None else (400 + i, 500 + i)
    route = {1: _point(*HOW[how], x, y, link), 2: _point('Turning Point', 'Turning Point', 9000, 9000 + i, name='WP2'),
             3: _point('Land', 'Landing', x, y, land) if land else _point('Turning Point', 'Turning Point', 12000, 9000 + i, name='WP3')}
    units = {}
    for k, p in enumerate(places):
        u = {'unitId': 1000 + 10 * i + k, 'name': '%s-%d' % (name, k + 1), 'type': 'Mi-24P', 'skill': 'Client', 'x': x, 'y': y, 'alt': 0, 'alt_type': 'BARO', 'speed': 0, 'heading': 1.5, 'psi': -1.5,
             'callsign': {1: 1, 2: 1 + i % 8, 3: k + 1, 'name': 'Enfield%d%d' % (1 + i % 8, k + 1)}, 'onboard_num': '%03d' % (100 + 10 * i + k), 'livery_id': 'standard',
             'payload': {'pylons': {}, 'fuel': '1000', 'flare': 128, 'chaff': 0, 'gun': 100}}
        if p is not None:
            u['parking'] = str(p) if text else p
            u['parking_id'] = PLACE[p][1] if p in PLACE else str(p)
        units[k + 1] = u
    return {'groupId': 10 + i, 'name': name, 'task': 'Transport', 'frequency': 251, 'modulation': 0, 'x': x, 'y': y, 'route': {'points': route}, 'units': units}


def make_miz(path, text=True, groups=GROUPS):
    """text : les places d'aérodrome écrites en texte, sinon en nombre ; groups : les vols de la mission (comme GROUPS)."""
    miz_fixture.make(str(path))
    with zipfile.ZipFile(path) as src:
        items = {n: src.read(n) for n in src.namelist()}
    t = items['mission'].decode('utf-8')
    tail = '                        },\n                    },\n                },\n            },\n        },\n        ["red"] ='
    assert t.count(tail) == 1
    add = ''.join('[%d] = %s,\n' % (3 + i, lua(_group(i, n, text, spec))) for i, (n, spec) in enumerate(groups.items()))
    t = t.replace(tail, add + tail)
    ships = {'group': {1: {'groupId': 800, 'name': 'NAVY', 'units': {i + 1: {'unitId': u, 'name': s[0], 'type': s[1], 'x': s[2], 'y': s[3], 'heading': 0} for i, (u, s) in enumerate(SHIPS_IN.items())}}}}
    static = {'group': {1: {'groupId': 850, 'name': 'FARP', 'units': {1: {'unitId': FARP, 'name': 'FARP-1', 'type': 'FARP', 'category': 'Heliports', 'x': 450, 'y': 550}}}}}
    head = '["name"] = "USA",\n'
    assert t.count(head) == 1
    t = t.replace(head, head + '["ship"] = %s,\n["static"] = %s,\n' % (lua(ships), lua(static)))
    items['mission'] = t.encode('utf-8')
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, d in items.items():
            z.writestr(n, d)


def flight_groups(text):
    out = {}
    for side in parse_lua(text)['coalition'].values():
        for country in side.get('country', {}).values():
            for g in country.get('helicopter', {}).get('group', {}).values():
                out[g['name']] = g
    return out


def departure_keys(g):
    """Le point 1 et, par unité, les clés de son départ."""
    return g['route']['points'][1], [{k: u.get(k) for k in ('parking', 'parking_id', 'x', 'y', 'heading')} for _, u in sorted(g['units'].items())]


def landing(g):
    """Le dernier point : sa sorte et les unités auxquelles il est lié."""
    p = g['route']['points'][max(g['route']['points'])]
    return p['type'], p.get('helipadId'), p.get('linkUnit')


def taken_off(g):
    """Le départ écrit : la sorte du point 1, son aérodrome, les places des unités."""
    p = g['route']['points'][1]
    return p['type'], p.get('airdromeId'), [u.get('parking') for _, u in sorted(g['units'].items())]


def other(name, why):
    return '%s : départ de la mission non repris (%s)\u202f; HQ le garde' % (name, why)


def own(name, why):
    return '%s : départ de la mission non repris (%s)\u202f; le groupe garde le sien, et HQ l’appliquera' % (name, why)


def notes(said):
    """Les messages de fin d'import qui parlent d'un départ non repris."""
    return sorted(s for s in said.split(' · ') if 'départ de la mission' in s)


# --- le navigateur ---
@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


class Bench:
    """Le shell, HQ une mission ouverte, le Flight Configurator."""
    def __init__(self, browser, tmp_path, text=True, groups=GROUPS):
        self.tmp = tmp_path
        self.miz = tmp_path / 'mission.miz'
        self.change_mission(groups, text)
        self.pg, self.hq = hq_frame(browser)
        self.errors = []
        self.pg.on('pageerror', lambda e: self.errors.append(str(e)))
        self.fc = None

    def change_mission(self, groups, text=True):
        """Le .miz sur le disque devient celui de ces vols ; open_mission l'ouvre."""
        make_miz(self.miz, text, groups)
        with zipfile.ZipFile(self.miz) as z:
            self.mission = z.read('mission').decode('utf-8')

    def tool(self, tid):
        self.pg.evaluate('t => openModule(t)', tid)
        return attendre_outil(self.pg, tid, 60000)

    def open_mission(self):
        """Le .miz d'origine, neuf dans HQ."""
        hq = self.hq = self.tool('hq')
        hq.evaluate("() => { if (_HQ_MIZ_CONTEXT) hqClearRun(true); setLang('fr'); }")
        attendre(hq, '!_HQ_MIZ_CONTEXT && _PK_LIST.length === 0', 'HQ sans mission ni paquet')
        hq.set_input_files('#miz-file-input', str(self.miz))
        attendre(hq, '!!_HQ_MIZ_CONTEXT && !!HQ_SNAPSHOT && !_mizLoading', 'le .miz ouvert')
        return hq

    def snapshot(self):
        return {f['groupName']: f for f in json.loads(self.pg.evaluate("localStorage.getItem('mission_snapshot_v1')"))['flights']}

    def open_fc(self):
        fc = self.fc = self.tool('fc')
        fc.wait_for_function("typeof S !== 'undefined' && !!S && typeof fpCarryMission === 'function'")
        return fc

    def import_mission(self, route=True):
        """La fenêtre d'import, source HQ, tous les vols cochés ; route False : la case Route décochée. Rend le message de fin."""
        fc = self.open_fc()
        fc.evaluate("() => impOpen({})")
        attendre(fc, "!document.getElementById('imp-modal').hidden && !!IMP.I.hq", 'la fenêtre d’import, la mission d’HQ lue')
        fc.evaluate("() => document.querySelector('#imp-body [data-act=\"imp-check-shown\"]').click()")
        if not route:
            fc.evaluate("() => document.querySelectorAll('#imp-body input[data-imp-part=\"route\"]:checked').forEach(x => x.click())")
        fc.evaluate("() => document.getElementById('imp-go').click()")
        attendre(fc, "document.getElementById('imp-modal').hidden", 'la fenêtre fermée')
        return fc.evaluate("() => { const e = document.querySelector('.toast span'); return e ? e.textContent : ''; }")

    def group(self, name):
        return self.fc.evaluate("""name => { const i = S.flights.findIndex(f => f.name === name), f = S.flights[i], line = flightEl(i).querySelector('.fp-mis');
            return { base: f.base, ship: f.ship === undefined ? null : f.ship, back: f.shipBack !== false, start: fpStartOf(f), stands: f.units.map(u => { const s = fpStandOf(f, u); return s ? s.n : null; }),
                     mark: f.depMission === undefined ? null : f.depMission, kept: fpMissionKept(f), line: line.hidden ? null : line.textContent }; }""", name)

    def act(self, name, body):
        """Un geste sur le groupe `name` : f le groupe, i son rang, el son cadre."""
        self.fc.evaluate("([name]) => { const i = S.flights.findIndex(f => f.name === name), f = S.flights[i], el = flightEl(i); %s; }" % body, [name])

    def package(self, *names):
        pkg = self.fc.evaluate('() => buildPackage()')
        if names:
            pkg['flights'] = [f for n in names for f in pkg['flights'] if f['groupName'] == n]
        return pkg

    def departures(self):
        return {f['groupName']: f['departure'] for f in self.package()['flights']}

    def apply_package(self, pkg, tag):
        """Le paquet appliqué à la mission d'origine : (texte du .miz sauvegardé, groupes, cartes d'avant l'application)."""
        hq = self.open_mission()
        load_package(hq, self.tmp, tag + '.json', pkg)
        seen = cards(hq)
        report = self.report = apply(hq)
        assert not any(l.startswith('err') for l in report), report
        text, _ = save(self.pg, hq, self.tmp, tag)
        return text, flight_groups(text), seen


def ready(browser, tmp_path, text=True):
    b = Bench(browser, tmp_path, text)
    b.open_mission()
    said = b.import_mission()
    return b, said


# ================= §1 et §2 : ce qu'HQ partage, ce que le Flight Configurator reprend =================
@pytest.mark.parametrize('text', [True, False], ids=['texte', 'nombre'])
def test_the_departure_of_the_mission_is_taken_over(browser, tmp_path, text):
    b, said = ready(browser, tmp_path, text)
    snap = b.snapshot()
    parking = {n: [u.get('parking') for u in snap[n]['units']] for n in GROUPS}
    assert parking == {'FROID': [4, 3], 'CHAUD': [2, 1], 'REFUS': [REFUSEE], 'PISTE': [None], 'SOL': [None], 'SOLCHAUD': [None], 'PONT': [None, None], 'PONTAUTRE': [None],
                       'SANSPLAN': [None], 'MODSHIP': [None], 'FARPVOL': [None], 'LOIN': [1]}
    assert all('parking' not in u for n in ('PISTE', 'PONT', 'PONTAUTRE', 'SANSPLAN', 'FARPVOL') for u in snap[n]['units'])
    assert {n: snap[n]['depart'].get('ship') for n in GROUPS} == dict({n: None for n in GROUPS}, PONT='LHA_Tarawa', PONTAUTRE='Stennis', SANSPLAN='PERRY', MODSHIP='NavireDeMod')

    got = {n: b.group(n) for n in list(GROUPS) + ['HIND', 'CAESAR']}
    view = lambda n: tuple(got[n][k] for k in ('base', 'ship', 'start', 'stands', 'back'))
    assert view('FROID') == (BASE_ID, None, 'parking', [4, 3], True)
    assert view('CHAUD') == (BASE_ID, None, 'parkingHot', [2, 1], True)
    assert view('REFUS') == (BASE_ID, None, 'parking', [None], True)             # la place que la table refuse à un Mi-24P n'est pas montrée
    assert view('SOL') == view('SOLCHAUD') == (None, None, 'ground', [None], True)
    assert view('PONT') == (None, 'LHA_Tarawa', 'parking', [None, None], True)       # atterrissage sur le même navire
    assert view('PONTAUTRE') == (None, 'Stennis', 'parkingHot', [None], False)       # atterrissage sur un autre navire
    assert view('SANSPLAN') == (None, 'PERRY', 'parking', [None], False)             # pas d'atterrissage
    for n in ('PISTE', 'MODSHIP', 'FARPVOL', 'LOIN', 'HIND', 'CAESAR'):
        assert view(n) == (None, None, 'air', [None] * len(got[n]['stands']), True), n
    for n in got:
        assert (got[n]['kept'], got[n]['line'], got[n]['mark'] is not None) == ((True, KEPT, True) if n in MARKED else (False, None, False)), (n, got[n])
    assert got['FROID']['mark'] == 'FROID · blue · base Syria %d · parking · units 2 · stands 4 3' % BASE_ID and got['PONT']['mark'] == 'PONT · blue · ship LHA_Tarawa · parking · return · units 2'
    for n, why in SAID.items():
        assert '%s : départ de la mission non repris (%s)\u202f; HQ le garde' % (n, why) in said, (n, said)
    assert said.count('non repris') == len(SAID), said

    deps = b.departures()
    assert {n for n, d in deps.items() if 'mission' in d} == set(MARKED) and all(deps[n]['mission'] is True for n in MARKED)
    assert deps['PONT']['ship'] == {'type': 'LHA_Tarawa', 'name': 'LHA-1 Tarawa', 'back': True} and deps['PONT']['stands'] == []
    assert all(u['stand'] is None for f in b.package('PONT', 'PONTAUTRE', 'SANSPLAN')['flights'] for u in f['units'])
    assert b.errors == []


# ================= §3 : l'aller-retour =================
def test_round_trip_untouched_writes_what_the_mission_had(browser, tmp_path):
    b, _ = ready(browser, tmp_path)
    snap = b.snapshot()
    pkg = b.package()
    # le même paquet sans reprise du départ : en vol, le point 1 tel que la mission le porte
    plain = json.loads(json.dumps(pkg))
    for f in plain['flights']:
        f['departure'] = {'start': 'air', 'airdromeId': None, 'airdrome': None, 'x': None, 'y': None, 'stands': []}
        for u in f['units']:
            u['stand'] = None
        f['route']['points']['1'] = snap[f['groupName']]['route']['points']['1']
    text, grp, seen = b.apply_package(pkg, 'kept')
    plain_text, _, _ = b.apply_package(plain, 'plain')
    assert text == plain_text
    before = flight_groups(b.mission)
    for n in GROUPS:
        assert departure_keys(grp[n]) == departure_keys(before[n]), n
    assert landing(grp['PONT']) == ('Land', TARAWA, TARAWA)        # l'atterrissage lié au navire, au retour comme à l'aller
    for n in before:
        assert (HQ_KEPT in seen[n]['lines']) == (n in MARKED), (n, seen[n])
    assert b.errors == []


def test_a_change_applies_and_coming_back_restores_the_mark(browser, tmp_path):
    b, _ = ready(browser, tmp_path)
    before = flight_groups(b.mission)
    mark = b.group('FROID')['mark']

    # une place d'aérodrome changée, puis reprise
    b.act('FROID', "fpSetStand(f, f.units[0], '0')")
    g = b.group('FROID')
    assert (g['kept'], g['line'], g['mark']) == (False, None, mark) and 'mission' not in b.departures()['FROID']
    _, grp, seen = b.apply_package(b.package('FROID'), 'moved')
    assert [u['parking'] for _, u in sorted(grp['FROID']['units'].items())] == [0, 3] and HQ_KEPT not in seen['FROID']['lines']
    b.open_fc()
    b.act('FROID', "fpSetStand(f, f.units[0], '4')")
    assert b.group('FROID')['line'] == KEPT and b.departures()['FROID']['mission'] is True

    # la base, une unité ajoutée puis retirée
    b.act('FROID', 'fpSetBase(f, String(%d))' % OTHER_BASE)
    assert b.group('FROID')['kept'] is False
    b.act('SOL', "el.querySelector('[data-act=\"add-unit\"]').click()")
    assert len(b.group('SOL')['stands']) == 2 and b.group('SOL')['kept'] is False and 'mission' not in b.departures()['SOL']
    b.act('SOL', 'f.units.pop(); refreshAll()')
    assert b.group('SOL')['kept'] is True

    # sur un pont : les clés de place restent tant que rien n'est touché, et partent si le départ change
    b.act('PONT', "el.querySelector('[data-k=\"fback\"]').click()")
    assert b.group('PONT')['kept'] is False
    b.act('PONT', "el.querySelector('[data-k=\"fback\"]').click()")
    assert b.group('PONT')['kept'] is True
    _, grp, _ = b.apply_package(b.package('PONT'), 'deck')
    assert departure_keys(grp['PONT']) == departure_keys(before['PONT']) and all('parking' in u for u in grp['PONT']['units'].values())
    b.open_fc()
    b.act('PONT', "fpSetStart(f, 'parkingHot')")
    _, grp, seen = b.apply_package(b.package('PONT'), 'deckhot')
    assert grp['PONT']['route']['points'][1]['type'] == 'TakeOffParkingHot' and HQ_KEPT not in seen['PONT']['lines']
    assert not any('parking' in u or 'parking_id' in u for u in grp['PONT']['units'].values())
    assert landing(grp['PONT']) == ('Land', TARAWA, TARAWA)
    assert b.errors == []


def test_ship_without_plan_and_flight_missing_from_the_mission(browser, tmp_path):
    b, _ = ready(browser, tmp_path)
    before = flight_groups(b.mission)
    assert b.fc.evaluate("() => { const i = S.flights.findIndex(f => f.name === 'SANSPLAN'), el = flightEl(i); return [el.querySelector('select[data-k=\"fbase\"]').value, el.querySelector('.fp-places').hidden]; }") == ['ship:PERRY', True]
    _, grp, seen = b.apply_package(b.package('SANSPLAN'), 'noplan')
    assert departure_keys(grp['SANSPLAN']) == departure_keys(before['SANSPLAN']) and HQ_KEPT in seen['SANSPLAN']['lines']

    # absent de la mission ouverte : le départ du paquet s'applique, « mission » est ignoré
    b.open_fc()
    pkg = b.package('FROID')
    pkg['flights'][0]['groupName'] = 'NEUF'
    for i, u in enumerate(pkg['flights'][0]['units']):
        u['name'] = 'NEUF-%d' % (i + 1)
    assert pkg['flights'][0]['departure']['mission'] is True
    hq = b.open_mission()
    load_package(hq, tmp_path, 'new.json', pkg)
    check_create(hq)
    card = cards(hq)['NEUF']
    assert 'Départ (Flight Configurator) : Incirlik, sur la place, à froid' in card['lines'] and HQ_KEPT not in card['lines'], card
    report = apply(hq)
    assert any(l.startswith('ok|') and 'NEUF' in l for l in report), report
    text, _ = save(b.pg, hq, tmp_path, 'new')
    new = flight_groups(text)['NEUF']
    assert new['route']['points'][1]['airdromeId'] == BASE_ID
    assert [u['parking'] for _, u in sorted(new['units'].items())] not in ([], [None, None])
    assert all('parking' in u for u in new['units'].values())
    assert b.errors == []


# ================= la case Route, les groupes déjà dans la fiche, le travail sauvegardé =================
def test_route_box_and_groups_already_there(browser, tmp_path):
    b = Bench(browser, tmp_path)
    b.open_mission()
    fc = b.open_fc()
    fc.evaluate("""base => { thSet('Syria'); S.flights = ['FROID', 'HIND', 'PISTE'].map(n => { const f = newFlight(); f.name = n; f.coalition = 'blue'; f.units = [fcMadeUnit(n === 'HIND' ? 'Mi-8MT' : 'Mi-24P')]; return f; });
        renderAll(); S.flights.forEach(f => fpSetBase(f, String(base))); commitNow(); }""", OTHER_BASE)
    # Route décochée : aucun départ repris
    b.import_mission(route=False)
    for n in ('FROID', 'HIND', 'PISTE'):
        g = b.group(n)
        assert (g['base'], g['mark'], g['line']) == (OTHER_BASE, None, None), (n, g)
    # Route cochée : la base de la mission ; en vol ou sur la piste, le groupe garde la sienne, sans marque
    said = b.import_mission()
    assert b.group('FROID')['base'] == BASE_ID and b.group('FROID')['kept'] is True
    for n in ('HIND', 'PISTE'):
        g = b.group(n)
        assert (g['base'], g['mark']) == (OTHER_BASE, None), (n, g)
    assert own('PISTE', 'piste, Incirlik') in said and 'HIND :' not in said, said
    # ce que le message dit est vrai du .miz : HQ applique le départ gardé, et garde celui de la mission pour le vol repris
    _, grp, _ = b.apply_package(b.package(), 'there')
    assert departure_keys(grp['FROID']) == departure_keys(flight_groups(b.mission)['FROID'])
    for n in ('HIND', 'PISTE'):
        assert taken_off(grp[n])[:2] == ('TakeOffParking', OTHER_BASE), (n, grp[n])
    # une route importée d'un paquet retire la marque
    b.open_fc()
    pkg = b.package('FROID')
    del pkg['flights'][0]['departure']
    f = tmp_path / 'route.json'
    f.write_text(json.dumps(pkg), encoding='utf-8')
    fc = b.fc
    fc.evaluate("() => impOpen({})")
    fc.set_input_files('#imp-file-in', str(f))
    attendre(fc, "!!IMP.I && IMP.I.src === 'file' && !document.getElementById('imp-go').disabled", 'le paquet lu')
    fc.evaluate("() => document.getElementById('imp-go').click()")
    attendre(fc, "document.getElementById('imp-modal').hidden", 'la fenêtre fermée')
    g = b.group('FROID')
    assert (g['base'], g['mark'], g['line']) == (BASE_ID, None, None), g
    assert b.errors == []


def test_the_mark_follows_a_saved_work_file(browser, tmp_path):
    b, _ = ready(browser, tmp_path)
    marks = {n: b.group(n)['mark'] for n in MARKED}
    b.pg.evaluate('() => window.MP_WORK_SAVE()')
    attendre(b.pg, "!document.getElementById('mp-work-go').disabled && !suiteModal().hidden", 'la fenêtre du nom du travail')
    with b.pg.expect_download(timeout=30000) as dl:
        b.pg.evaluate("() => document.getElementById('mp-work-go').click()")
    work = Path(dl.value.path()).read_text(encoding='utf-8')
    other = Bench(browser, tmp_path)
    assert other.pg.evaluate('t => window.MP_WORK_OPEN_TEXT(t, "essai.json")', work) is True
    other.open_fc()
    attendre(other.fc, "S.flights.some(f => f.name === 'PONT')", 'le travail rouvert')
    assert {n: other.group(n)['mark'] for n in MARKED} == marks and all(other.group(n)['line'] == KEPT for n in MARKED)
    assert {n for n, d in other.departures().items() if 'mission' in d} == set(MARKED)
    assert other.errors == [] and b.errors == []


# ================= un départ repris suit la mission : l'état du groupe avant l'import, ce que la mission donne =================
AIR = ('air', {}, [None], None)
ON_BASE = ('cold', {'airdromeId': BASE_ID}, [4], None)
NOW = {'PLACE': ('hot', {'airdromeId': BASE_ID}, [2], None), 'PISTE': ('runway', {'airdromeId': BASE_ID}, [None], None),
       'FARP': ('cold', {'helipadId': FARP, 'linkUnit': FARP}, [1], None), 'VOL': AIR}
FARP_WHY = 'FARP ou navire hors de la table'


def test_the_state_before_the_import_decides(browser, tmp_path):
    states = ('AUCUN', 'REPRIS', 'CHOISI')
    cells = [(s, m) for s in states for m in NOW]
    first = {s + m: AIR if s == 'AUCUN' else ON_BASE for s, m in cells}
    first.update(REPRISPONT=('cold', {'helipadId': STENNIS, 'linkUnit': STENNIS}, [1], None), REPRISSOL=('ground', {}, [None], None))
    second = {s + m: NOW[m] for s, m in cells}
    second.update(REPRISPONT=NOW['PISTE'], REPRISSOL=AIR)
    # « au sol » choisi au Flight Configurator sur un vol en l'air, puis la mission le fait partir de la piste
    first['CHOISIAUSOL'], second['CHOISIAUSOL'] = AIR, NOW['PISTE']
    b = Bench(browser, tmp_path, groups=first)
    b.open_mission()
    b.import_mission()
    for m in NOW:
        assert b.group('AUCUN' + m)['mark'] is None and b.group('REPRIS' + m)['kept'] is True
        # choisi (une autre base) ou retouché (une autre place de la base de la mission)
        b.act('CHOISI' + m, "fpSetStand(f, f.units[0], '0')" if m == 'FARP' else 'fpSetBase(f, String(%d))' % OTHER_BASE)
        assert b.group('CHOISI' + m)['kept'] is False
    b.act('CHOISIAUSOL', "fpSetStart(f, 'ground')")
    assert b.group('CHOISIAUSOL')['start'] == 'ground' and b.group('CHOISIAUSOL')['kept'] is False
    assert b.group('REPRISPONT')['ship'] == 'Stennis' and b.group('REPRISPONT')['back'] is False and b.group('REPRISSOL')['start'] == 'ground'

    b.change_mission(second)
    b.open_mission()
    said = b.import_mission()
    assert notes(said) == sorted([other('AUCUNPISTE', 'piste, Incirlik'), other('AUCUNFARP', FARP_WHY), other('REPRISPISTE', 'piste, Incirlik'), other('REPRISFARP', FARP_WHY),
                                  other('REPRISPONT', 'piste, Incirlik'), other('CHOISIAUSOL', 'piste, Incirlik'), own('CHOISIPISTE', 'piste, Incirlik'), own('CHOISIFARP', FARP_WHY)]), said
    got = {n: b.group(n) for n in second}
    view = lambda n: tuple(got[n][k] for k in ('base', 'ship', 'back', 'start', 'stands'))
    nothing = (None, None, True, 'air', [None])
    for s in states:
        assert view(s + 'PLACE') == (BASE_ID, None, True, 'parkingHot', [2]) and got[s + 'PLACE']['kept'] is True, s
    for n in [s + m for s in ('AUCUN', 'REPRIS') for m in ('PISTE', 'FARP', 'VOL')] + ['REPRISPONT', 'REPRISSOL']:
        assert view(n) == nothing and got[n]['mark'] is None, (n, got[n])
    assert view('CHOISIPISTE') == view('CHOISIVOL') == (OTHER_BASE, None, True, 'parking', [None]) and view('CHOISIFARP') == (BASE_ID, None, True, 'parking', [0])
    assert all(got['CHOISI' + m]['mark'] is None for m in ('PISTE', 'FARP', 'VOL'))
    assert view('CHOISIAUSOL') == (None, None, True, 'ground', [None]) and got['CHOISIAUSOL']['mark'] is None
    assert b.departures()['CHOISIAUSOL']['start'] == 'ground' and 'mission' not in b.departures()['CHOISIAUSOL']

    _, grp, _ = b.apply_package(b.package(), 'second')
    before = flight_groups(b.mission)
    for n in second:
        if n in ('CHOISIPISTE', 'CHOISIVOL'):
            kind, field, places = taken_off(grp[n])
            assert (kind, field) == ('TakeOffParking', OTHER_BASE) and None not in places, (n, grp[n])
        elif n == 'CHOISIFARP':
            assert taken_off(grp[n]) == ('TakeOffParking', BASE_ID, [0]), grp[n]
        else:
            assert departure_keys(grp[n]) == departure_keys(before[n]), n
    assert b.errors == []


def test_the_mark_follows_the_flight(browser, tmp_path):
    """Le nom et le camp sont dans l'empreinte : un groupe renommé comme un autre vol de la mission donne son départ à cet autre vol."""
    b, _ = ready(browser, tmp_path)
    assert b.group('FROID')['mark'].startswith('FROID · blue · base Syria ')
    rename = """([id, v]) => { const i = S.flights.findIndex(f => f.fcId === id), inp = flightEl(i).querySelector('input[data-k="name"]'); inp.value = v;
        inp.dispatchEvent(new Event('input', { bubbles: true })); return [fpMissionKept(S.flights[i]), flightEl(i).querySelector('.fp-mis').hidden]; }"""
    side = """([id, v]) => { const i = S.flights.findIndex(f => f.fcId === id), sel = flightEl(i).querySelector('select[data-k="coalition"]'); sel.value = v;
        sel.dispatchEvent(new Event('change', { bubbles: true })); return [fpMissionKept(S.flights[i]), flightEl(i).querySelector('.fp-mis').hidden]; }"""
    fid = b.fc.evaluate("() => S.flights.find(f => f.name === 'FROID').fcId")
    assert b.fc.evaluate(side, [fid, 'red']) == [False, True]
    assert b.fc.evaluate(side, [fid, 'blue']) == [True, False]
    assert b.fc.evaluate(rename, [fid, ' FROID ']) == [True, False]      # comme HQ : le nom rogné
    assert b.fc.evaluate(rename, [fid, 'CHAUD']) == [False, True]
    pkg = b.package()
    pkg['flights'] = [f for f in pkg['flights'] if f['groupName'] == 'CHAUD' and 'mission' not in f['departure']]
    assert len(pkg['flights']) == 1
    assert b.fc.evaluate(rename, [fid, 'FROID']) == [True, False]
    assert b.departures()['FROID']['mission'] is True
    _, grp, _ = b.apply_package(pkg, 'renamed')
    # CHAUD partait moteurs en route des places 2 et 1 : il prend le départ de FROID, à froid ; la place 4, que FROID occupe toujours dans la mission, est remplacée par la libre la plus proche
    assert taken_off(grp['CHAUD']) == ('TakeOffParking', BASE_ID, [2, 3]), grp['CHAUD']
    assert b.errors == []


def test_no_base_note_for_a_ground_departure_taken_from_the_mission(browser, tmp_path):
    b, _ = ready(browser, tmp_path)
    pkg = b.package('SOL')
    assert pkg['flights'][0]['departure'] == {'start': 'ground', 'airdromeId': None, 'airdrome': None, 'x': None, 'y': None, 'stands': [], 'mission': True}
    pkg['flights'][0]['route']['points']['1']['x'] += 5000      # le point 1 du paquet n'est plus celui de la mission ouverte
    said = lambda: [l for l in b.report if 'pas de base de départ' in l]
    b.apply_package(pkg, 'ground')
    assert said() == [], b.report
    del pkg['flights'][0]['departure']['mission']      # le même paquet sans la marque le dit
    b.apply_package(pkg, 'plain')
    assert len(said()) == 1, b.report
