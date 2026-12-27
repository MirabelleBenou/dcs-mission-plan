"""Les heures d'une route suivent le vol : route.times, à côté de route.points, dans la copie du groupe et dans le paquet de vol.
Sous node : les fonctions pures du bloc des groupes (tirer, nettoyer, reposer, recopier).
Au navigateur, sur le shell construit, en file:, sans réseau, une fenêtre de 1 280 × 900 : l'aller-retour d'une route à heures (paquet, travail vidé, import par chacun des trois outils, points du Route Planner),
les heures du paquet égales à celles que le Route Planner affiche (base de départ choisie puis départ déplacé ; vitesses en nœuds importées puis réexportées), une heure changée au Route Planner, un import sans heure,
la route née d'une datacard. À part : un .miz écrit par HQ depuis un paquet à heures égale celui du même paquet sans."""
import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_outil, attendre_rp, attendre_shell, exemple  # noqa: E402
from banc_stockage import reopen  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
from group_store_block import build_block as group_block  # noqa: E402
from route_pack_block import build_block as pack_block  # noqa: E402
from route_timing_block import build_block as timing_block  # noqa: E402

NODE = shutil.which('node')
needs_node = pytest.mark.skipif(NODE is None, reason='node absent')
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
AKROTIRI = next(b for b in json.loads((ROOT / 'data' / 'parkings.json').read_text(encoding='utf-8'))['theatres']['Syria'] if b[0] == 44)


# ---------------------------------------------------------------------------------------------------- les fonctions pures, sous node
def node(js):
    prog = ("const magRouteDate = d => (typeof d === 'string' && /^\\d{4}-\\d{2}-\\d{2}$/.test(d)) ? d : '';\n" + timing_block() + pack_block() + group_block()
            + '\nlet __o; const out = v => { __o = v; };\n' + js + '\nprocess.stdout.write(JSON.stringify(__o));\n')
    r = subprocess.run([NODE, '-e', prog], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@needs_node
def test_times_are_taken_from_the_points_with_the_numbering_of_the_package():
    r = node("""
const P = (lat, more) => Object.assign({ lat: lat, lon: 33 }, more || {});
const pts = [P(34, { t: '06:00:00', gs: 300 }), P(999, { t: '01:00:00' }), P(34.1, { gs: 200 }), P(34.2, { gs: 180, gsLock: true, tl: 'IP' }),
  P(34.3, { gs: 190, gsAuto: true, t: '06:30:00', tLock: true, tl: 'PUSH' }), P(34.4), P(34.5, { t: 'nope', tl: 'x'.repeat(13) })];
out({ none: gsRouteTimes(pts, 0), dflt: gsRouteTimes(pts, 250), empty: gsRouteTimes([P(34), P(34.1, { gs: 100, gsLock: true })], 0), bad: gsRouteTimes(null, 0),
      raw: [gsRawSpeed({ groundSpeed: 0 }), gsRawSpeed({ groundSpeed: 250 }), gsRawSpeed({}), gsRawSpeed(null), gsRawSpeed({ groundSpeed: -1 })] });
""")
    want = {'1': {'t': '06:00:00', 'fixed': 'reference'}, '3': {'speed': 'locked', 'label': 'IP'}, '4': {'t': '06:30:00', 'fixed': 'locked', 'label': 'PUSH', 'speed': 'auto'},
            '5': {'speed': 'unset'}, '6': {'speed': 'unset'}}
    assert r['none'] == want, r['none']       # le point aux coordonnées illisibles est écarté, les clés sont celles du paquet ; le point 1 n'a pas de vitesse
    assert r['dflt'] == {k: v for k, v in want.items() if k not in ('5', '6')}       # une vitesse par défaut : aucune branche n'est « unset »
    assert r['empty'] is None and r['bad'] is None       # ni heure ni libellé : pas de times
    assert r['raw'] == [0, 250, 220, 220, 220]


@needs_node
def test_reading_times_keeps_only_valid_values_of_existing_points():
    r = node("""
const pts = { '1': {}, '2': {}, '3': {}, '4': {} };
const junk = JSON.parse('{"1": {"t": "25:00:00", "fixed": "locked", "label": "   ", "speed": "locked"}, "2": {"t": "06:00:00", "fixed": "reference", "speed": "fast", "extra": 1},'
  + '"3": {"t": "07:00:00", "fixed": "reference", "label": " IP "}, "4": {"t": "08:00:00"}, "9": {"t": "09:00:00", "fixed": "locked"}, "__proto__": {"t": "09:00:00", "fixed": "locked"}, "constructor": 3}');
const o = gsTimesClean(junk, pts);
out({ o: o, proto: Object.getPrototypeOf(o) === Object.prototype, computed: gsTimesClean({ '2': { t: '06:00:00' } }, pts), speedOnly: gsTimesClean({ '2': { speed: 'locked' } }, pts),
      not: [gsTimesClean(null, pts), gsTimesClean([], pts), gsTimesClean('x', pts), gsTimesClean({ '1': { label: 'A' } }, null), gsTimesClean({ '1': null, '2': 'x' }, pts)] });
""")
    assert r['o'] == {'2': {'t': '06:00:00', 'fixed': 'reference'}, '3': {'label': 'IP'}}, r['o']       # un seul « reference », le premier ; une heure calculée (sans fixed) est écartée
    assert r['proto'] is True and r['computed'] is None and r['speedOnly'] is None and r['not'] == [None] * 5


@needs_node
def test_an_entry_goes_back_on_its_point_and_the_copy_carries_it():
    r = node("""
const a = gsTimeApply({ gs: 200 }, { t: '06:00:00', fixed: 'reference', speed: 'locked' });
const b = gsTimeApply({ gs: 190 }, { t: '06:30:00', fixed: 'locked', label: 'PUSH', speed: 'auto' });
const c = gsTimeApply({ gs: 220, gsLock: true, gsAuto: true }, { speed: 'unset' });
const d = gsTimeApply({}, { speed: 'locked' });
const pts = { '1': { x: 1 }, '2': { x: 2 } };
out({ a: a, b: b, c: c, d: d, e: gsTimeApply({ gs: 5 }, undefined),
      bare: JSON.stringify(gsRouteCopy(pts, '')), dated: JSON.stringify(gsRouteCopy(pts, '1985-06-15', { '1': { speed: 'locked' } })),
      timed: gsRouteCopy(pts, '', { '2': { t: '06:00:00', fixed: 'locked' }, '7': { label: 'Z' } }).times });
""")
    assert r['a'] == {'gs': 200, 't': '06:00:00', 'gsLock': True}
    assert r['b'] == {'gs': 190, 't': '06:30:00', 'tLock': True, 'tl': 'PUSH', 'gsAuto': True}
    assert r['c'] == {} and r['d'] == {} and r['e'] == {'gs': 5}
    assert r['bare'] == '{"points":{"1":{"x":1},"2":{"x":2}}}'       # sans heure, la copie est celle d'avant, à l'octet
    assert r['dated'] == '{"points":{"1":{"x":1},"2":{"x":2}},"missionDate":"1985-06-15"}'
    assert r['timed'] == {'2': {'t': '06:00:00', 'fixed': 'locked'}}


# ---------------------------------------------------------------------------------------------------- au navigateur
SPY = """(() => {
  window.__toasts = [];
  const add = Node.prototype.appendChild;
  Node.prototype.appendChild = function (c) { if (this.id === 'toast' && c.tagName === 'SPAN') window.__toasts.push(c.textContent.trim()); return add.call(this, c); };
})();"""
PTS = "() => S.points.map(p => ({ t: p.t || null, tLock: p.tLock === true, tl: p.tl || null, gsLock: p.gsLock === true, gsAuto: p.gsAuto === true }))"
SHOWN = "() => [...document.querySelectorAll('#pts input.pt-t')].map(e => e.value)"
STORED = "(() => { const g = JSON.parse(localStorage.getItem('flight_set_v1') || 'null'); return g && g.flights[0] ? g.flights[0].route : null; })()"


def secs(t):
    h, m, s = t.split(':')
    return int(h) * 3600 + int(m) * 60 + int(s)


def near(a, b):
    d = abs(secs(a) - secs(b))
    return min(d, 86400 - d) <= 1


class Suite:
    """La fenêtre du shell : un cadre par outil, ouvert à la demande."""

    def __init__(self, pg):
        self.pg = pg
        self.errs = []
        pg.on('pageerror', lambda e: self.errs.append(str(e)[:300]))

    def open(self, tid):
        self.pg.evaluate('(t) => openModule(t)', tid)
        fr = attendre_rp(self.pg, 30000) if tid == 'rp' else attendre_outil(self.pg, tid, 30000)
        if tid == 'fc':
            attendre(fr, "typeof buildPackage === 'function' && typeof S !== 'undefined' && !!document.getElementById('btn-clear')", 'le Flight Configurator prêt')
        elif tid == 'dg':
            attendre(fr, "!!document.querySelector('#preview .dc-page')", "l'aperçu du Datacard Generator", delai=30000)
        return fr

    def route(self, pts, speed):
        """La route active du Route Planner (celle que CAESAR suit) reçoit ces points et cette vitesse par défaut, comme un enregistrement du module."""
        rp = self.open('rp')
        rp.evaluate("""([pts, speed]) => { S.groundSpeed = speed; S.points.length = 0;
          pts.forEach((p, i) => S.points.push(Object.assign({ name: 'N' + i, alt: 100, altRef: 'AGL', pid: newPid() }, p)));
          persistState(); renderAll(); }""", [pts, speed])
        return rp

    def copy_read(self):
        """Le Flight Configurator a la copie de route que la fiche porte. Chromium sans tête perd parfois tous les évènements « storage » d'un contexte : le module relit comme à son retour au premier plan."""
        fc = self.open('fc')
        fc.evaluate('() => routeTakeover()')
        attendre(fc, "S.flights.length > 0 && gsStable(S.flights[0].route) === gsStable(%s)" % STORED, 'la copie de route de la fiche relue', lu='[S.flights.length, S.flights[0] && S.flights[0].route]')
        return fc

    def package(self):
        return self.copy_read().evaluate('() => buildPackage()')

    def shown(self, n):
        rp = self.open('rp')
        attendre(rp, "S.points.length === arg && document.querySelectorAll('#pts input.pt-t').length === arg", 'les champs d’heure du Route Planner', arg=n, lu="[S.points.length, document.querySelectorAll('#pts input.pt-t').length]")
        return rp.evaluate(SHOWN)

    def wipe(self):
        """« Tout effacer » au Flight Configurator, puis la page rechargée : un travail vidé."""
        fc = self.open('fc')
        fc.click('#btn-clear')
        fc.click('#ui-confirm-ok')
        attendre(fc, "S.flights.length === 0 && !localStorage.getItem('route_set_v1')", 'le travail vidé')
        reopen(self.pg, attendre_shell, outil='fc')

    def take(self, tool, pkg):
        """Le paquet importé par la fenêtre d'import commune de l'outil."""
        fr = self.open(tool)
        assert fr.evaluate("(p) => impOpen({ parsed: p, name: 'paquet.json' }) !== false", pkg)
        fr.click('#imp-go')
        attendre(fr, "document.getElementById('imp-modal').hidden && !!(%s)" % STORED, 'le vol importé dans la fiche')
        return fr


@pytest.fixture(scope='module')
def playwright():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        yield p


@pytest.fixture(scope='module')
def browser(playwright):
    br = playwright.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
    yield br
    br.close()


@pytest.fixture
def suite(browser):
    ctx = browser.new_context(viewport={'width': 1280, 'height': 900}, locale='fr-FR')
    ctx.add_init_script("(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', 'fr'); } catch (e) {} })();")
    ctx.add_init_script(SPY)
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg = ctx.new_page()
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    exemple(pg, 'fl')
    s = Suite(pg)
    yield s
    ctx.close()


def akrotiri(suite):
    ll = suite.open('rp').evaluate("([x, y]) => dcsToLl('Syria', x, y)", [AKROTIRI[2], AKROTIRI[3]])
    return round(ll['lat'], 7), round(ll['lon'], 7)


def timed_route(lat, lon):
    """Six points vers le sud : un pivot au départ, une vitesse libre, une verrouillée avec un libellé, une heure verrouillée au 4e (sa branche sans vitesse : déduite), une libre, une branche sans vitesse."""
    extra = [{'t': '06:00:00'}, {'gs': 200}, {'gs': 180, 'gsLock': True, 'tl': 'IP'}, {'t': '06:06:40', 'tLock': True, 'tl': 'PUSH'}, {'gs': 220}, {}]
    return [dict(e, lat=round(lat - 0.06 * i, 7), lon=round(lon + 0.02 * i, 7)) for i, e in enumerate(extra)]


def same_as_shown(pkg, shown):
    """Chaque heure du paquet est celle que le Route Planner affiche, à une seconde près ; un point sans heure n'en a pas."""
    times = pkg['flights'][0]['route']['times']
    for i, text in enumerate(shown):
        got = times.get(str(i + 1), {}).get('t')
        assert (got is None) == (text == ''), (i, got, text)
        assert got is None or near(got, text), (i, got, text, times, shown)


@needs_pw
def test_round_trip_through_a_package_and_each_of_the_three_tools(suite):
    lat, lon = akrotiri(suite)
    rp = suite.route(timed_route(lat, lon), 0)
    origin = rp.evaluate(PTS)
    assert origin[3] == {'t': '06:06:40', 'tLock': True, 'tl': 'PUSH', 'gsLock': False, 'gsAuto': True} and origin[2]['gsLock'] is True, origin
    shown = suite.shown(6)
    assert shown[0] == '06:00:00' and shown[3] == '06:06:40' and shown[5] == '', shown

    # la copie du groupe ne porte que ce qui a été posé ; le paquet, chaque heure ; aucune heure dans un point
    posed = {'1': {'t': '06:00:00', 'fixed': 'reference'}, '3': {'label': 'IP', 'speed': 'locked'}, '4': {'t': '06:06:40', 'fixed': 'locked', 'label': 'PUSH', 'speed': 'auto'}, '6': {'speed': 'unset'}}
    suite.copy_read()
    assert suite.open('fc').evaluate('() => %s.times' % STORED) == posed
    pkg = suite.package()
    route = pkg['flights'][0]['route']
    assert {k: v for k, v in route['times'].items() if k in ('1', '4', '6')} == {k: posed[k] for k in ('1', '4', '6')}, route['times']
    assert sorted(route['times']) == ['1', '2', '3', '4', '5', '6'] and set(route['times']['2']) == {'t'} and set(route['times']['5']) == {'t'}, route['times']
    assert not any(k in p for p in route['points'].values() for k in ('t', 'tLock', 'tl', 'gsLock', 'gsAuto'))
    same_as_shown(pkg, shown)

    for tool in ('fc', 'rp', 'dg'):
        suite.wipe()
        suite.take(tool, pkg)
        rp = suite.open('rp')
        attendre(rp, 'S.points.length === 6', 'la route du paquet reprise au Route Planner (import par %s)' % tool, lu='S.points.length')
        assert rp.evaluate('() => S.groundSpeed') == 0
        assert rp.evaluate(PTS) == origin, (tool, rp.evaluate(PTS), origin)
        assert suite.shown(6) == shown, tool
        again = suite.package()
        same_as_shown(again, shown)
        assert sorted(again['flights'][0]['route']['times']) == sorted(route['times'])
    assert suite.errs == []


@needs_pw
def test_a_time_changed_in_the_route_planner_reaches_the_package_and_an_import_without_times_leaves_none(suite):
    lat, lon = akrotiri(suite)
    pts = [{'lat': round(lat - 0.06 * i, 7), 'lon': lon} for i in range(4)]
    pts[0]['t'] = '06:00:00'
    pts[2]['tl'] = 'IP'
    suite.route(pts, 200)
    before = suite.package()
    fc = suite.open('fc')
    fc.evaluate('() => { window.__toasts.length = 0; }')
    rp = suite.open('rp')
    field = rp.locator('#pts input.pt-t[data-tmi="0"]')
    field.fill('07:30:00')
    field.press('Tab')
    attendre(rp, "((%s || {}).times || {})['1'].t === '07:30:00'" % STORED, 'la copie du groupe prend la nouvelle heure')
    fc = suite.copy_read()
    attendre(fc, "S.flights[0].route.times['1'].t === '07:30:00'", 'le Flight Configurator a la nouvelle heure')
    # des heures seules : aucun départ marqué, aucun message
    assert fc.evaluate("() => !('depFrom' in JSON.parse(localStorage.getItem('flight_set_v1')).flights[0]) && window.__toasts.length === 0"), fc.evaluate('() => window.__toasts')
    after = suite.package()
    assert after['flights'][0]['route']['times']['1']['t'] == '07:30:00' and after['flights'][0]['route']['points'] == before['flights'][0]['route']['points']
    same_as_shown(after, suite.shown(4))

    # le même vol sans times : la route remplacée n'en garde aucune
    bare = copy.deepcopy(after)
    del bare['flights'][0]['route']['times']
    fc = suite.take('fc', bare)
    attendre(fc, "!('times' in %s) && !('times' in S.flights[0].route)" % STORED, 'la copie sans heure')
    assert 'times' not in fc.evaluate('() => buildPackage()')['flights'][0]['route']
    rp = suite.open('rp')
    linked = "(() => { const f = JSON.parse(localStorage.getItem('flight_set_v1')).flights[0]; return f.routeLink ? RSET.routes.find(r => r.rid === f.routeLink.rid) : null; })()"
    attendre(rp, '!!%s' % linked, 'la route importée reprise au Route Planner')
    assert not any(k in p for p in rp.evaluate('() => %s.points' % linked) for k in ('t', 'tLock', 'tl'))
    assert suite.errs == []


@needs_pw
def test_the_package_keeps_the_times_the_route_planner_shows_with_a_departure_base(suite):
    lat, lon = akrotiri(suite)
    suite.route(timed_route(lat, lon), 0)
    fc = suite.copy_read()
    fc.evaluate("(id) => fpSetBase(S.flights[0], String(id))", AKROTIRI[0])
    rp = suite.open('rp')
    attendre(rp, 'S.points[0].name === arg', 'la base posée au point 1 de la route', arg=AKROTIRI[1])
    rp.evaluate("() => { S.points[0].lat += 0.0045; persistState(); renderAll(); }")       # le départ déplacé de 500 m sur le même aérodrome
    pkg = suite.package()
    f = pkg['flights'][0]
    assert f['departure']['airdromeId'] == AKROTIRI[0] and (f['route']['points']['1']['x'], f['route']['points']['1']['y']) == (AKROTIRI[2], AKROTIRI[3])
    off = suite.open('rp').evaluate("([x, y]) => { const c = llToDcs('Syria', S.points[0].lat, S.points[0].lon); return Math.hypot(c.x - x, c.y - y); }", [AKROTIRI[2], AKROTIRI[3]])
    assert 400 < off < 600, off
    shown = suite.shown(6)
    same_as_shown(pkg, shown)

    # le paquet importé, avant que le Route Planner reprenne la route : les heures sont calculées sur la copie, sans la base
    suite.wipe()
    fc = suite.take('fc', pkg)
    attendre(fc, "S.flights.length === 1 && S.flights[0].base === arg && !S.flights[0].routeLink", 'le vol importé avec sa base, sans route liée', arg=AKROTIRI[0])
    again = fc.evaluate('() => buildPackage()')
    # la base changée au Flight Configurator sur cette copie (sans route liée) garde les heures posées
    posed = fc.evaluate('() => S.flights[0].route.times')
    fc.evaluate("() => fpSetBase(S.flights[0], '46')")
    assert fc.evaluate('() => [S.flights[0].base, S.flights[0].route.times]') == [46, posed]
    fc.evaluate("(id) => fpSetBase(S.flights[0], String(id))", AKROTIRI[0])
    # ce que le paquet porte alors est ce que le Route Planner affiche quand il reprend la route (son point 1 est celui du paquet, sur la base)
    unlinked = fc.evaluate('() => buildPackage()')
    assert sorted(unlinked['flights'][0]['route']['times']) == sorted(again['flights'][0]['route']['times'])
    rp = suite.open('rp')
    attendre(rp, 'S.points.length === 6', 'la route reprise', lu='S.points.length')
    same_as_shown(unlinked, suite.shown(6))
    same_as_shown(again, suite.shown(6))
    assert suite.errs == []


@needs_pw
def test_speeds_in_knots_imported_from_a_package_and_exported_again(suite):
    lat, lon = akrotiri(suite)
    kmh = round(120 * 1.852, 4)
    pts = [{'lat': round(lat - 0.3 * i, 7), 'lon': lon} for i in range(5)]
    pts[0]['t'] = '06:00:00'
    for p in pts[1:]:
        p['gs'] = kmh
    suite.route(pts, 220)
    first = suite.package()
    same_as_shown(first, suite.shown(5))
    suite.wipe()
    fc = suite.take('fc', first)
    unlinked = fc.evaluate('() => buildPackage()')['flights'][0]['route']['times']       # pas encore de route liée : la copie, à la vitesse de ses points
    assert all(near(unlinked[k]['t'], v['t']) for k, v in first['flights'][0]['route']['times'].items()), unlinked
    rp = suite.open('rp')
    attendre(rp, 'S.points.length === 5', 'la route reprise', lu='S.points.length')
    assert rp.evaluate('() => S.points[1].gs') == 222       # le Route Planner arrondit à l'import
    again = suite.package()
    assert abs(again['flights'][0]['route']['points']['2']['speed'] * 3.6 - kmh) < 1e-6       # le paquet garde la vitesse de la source
    same_as_shown(again, suite.shown(5))
    assert suite.errs == []


@needs_pw
def test_a_route_born_from_a_datacard_takes_the_times_of_the_group_copy(suite):
    lat, lon = akrotiri(suite)
    rp = suite.route(timed_route(lat, lon), 0)
    origin = rp.evaluate(PTS)
    pkg = suite.package()
    suite.wipe()
    dg = suite.take('dg', pkg)
    attendre(dg, "doc.cards.some(c => c.gsId && c.nav.length === 6)", 'la datacard du vol, ses six points')
    assert dg.evaluate("() => { const c = doc.cards.find(x => x.gsId); const born = dgGrpRoute(c); if (born) dgAfterRouteWrite(true); return born; }")
    got = dg.evaluate("() => JSON.parse(localStorage.getItem('route_set_v1')).routes.filter(r => r.points.length)[0].points")
    assert [(p.get('t'), p.get('tLock', False), p.get('tl')) for p in got] == [(p['t'], p['tLock'], p['tl']) for p in origin], got
    assert got[2].get('gsLock') is True and got[2]['gs'] == 180 and got[3].get('gsAuto') is True and 'gs' not in got[5], got
    assert dg.evaluate('() => %s.times' % STORED)['4'] == {'t': '06:06:40', 'fixed': 'locked', 'label': 'PUSH', 'speed': 'auto'}
    assert suite.errs == []


# ---------------------------------------------------------------------------------------------------- HQ : les heures ne passent pas au .miz
@needs_pw
def test_hq_writes_the_same_miz_with_or_without_times(playwright, tmp_path):
    from test_hq_depart_paquet import flight, launch, package, run_one
    times = {'1': {'t': '06:00:00', 'fixed': 'reference'}, '2': {'t': '06:12:40', 'fixed': 'locked', 'label': 'PUSH', 'speed': 'locked'}}
    br, pg, hq = launch(playwright, tmp_path)
    try:
        def create(h):
            h.evaluate("document.querySelector('#pk-list input[data-pkc=create]').click()")
            attendre(h, '_PK_LIST[0].flights[0].create === true', 'la case Créer cochée', lu='_PK_LIST[0].flights[0].create')

        for tag, name, before in (('there', 'HIND', None), ('new', 'NEUF', create)):
            bare = package(flight(name, name + '-1'))
            timed = copy.deepcopy(bare)
            timed['flights'][0]['route']['times'] = times
            report_a, text_a, grp_a = run_one(pg, hq, tmp_path, tag + '_a', bare, before=before)
            report_b, text_b, grp_b = run_one(pg, hq, tmp_path, tag + '_b', timed, before=before)
            assert any(l.startswith('ok|') for l in report_b) and report_a == report_b, (report_a, report_b)
            assert name in grp_b and len(grp_b[name]['route']['points']) >= 2
            assert text_a == text_b and '06:12:40' not in text_b and 'PUSH' not in text_b, tag
    finally:
        br.close()
