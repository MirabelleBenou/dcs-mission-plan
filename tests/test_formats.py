"""Les formats partagés (formats/) : les modèles sont ceux que la suite écrit, chaque lecteur les ouvre, et la page nomme leurs clés.
Au navigateur, sur le shell construit, en file:, sans réseau, une fenêtre de 1 280 × 900. Un échec veut dire que le format a changé : ceux qui le lisent hors de la suite le découvriraient sinon chez eux."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_outil, attendre_rp, attendre_shell  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
DIR = ROOT / 'formats'
MSG = 'le format a changé : mettre à jour formats/ et prévenir ceux qui le lisent'


def text(name):
    return (DIR / name).read_text(encoding='utf-8')


def model(name):
    return json.loads(text(name))


def without(txt, *keys):
    """Le texte d'un fichier, les valeurs de ces clés de la racine remplacées : le reste se compare à l'octet (l'ordre des clés compris)."""
    for k in keys:
        txt, n = re.subn(r'^( +)"%s": "[^"]*"' % k, r'\1"%s": "-"' % k, txt, count=1, flags=re.M)
        assert n == 1, '%s : clé %s absente (%s)' % (MSG, k, txt[:200])
    return txt


def same(got, want, what):
    assert got == want, '%s (%s)\nlu : %s\nattendu : %s' % (MSG, what, json.dumps(got)[:1500], json.dumps(want)[:1500])


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


@pytest.fixture
def pg(browser):
    ctx = browser.new_context(viewport={'width': 1280, 'height': 900}, locale='en-GB', accept_downloads=True)
    ctx.add_init_script("(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', 'en'); } catch (e) {} })();")
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    page = ctx.new_page()
    errs = []
    page.on('pageerror', lambda e: errs.append(str(e)[:300]))
    page.goto(SHELL, wait_until='commit')
    attendre_shell(page, 60000)
    yield page
    ctx.close()
    assert errs == []


def open_work(pg):
    assert pg.evaluate("(t) => window.MP_WORK_OPEN_TEXT(t, 'work-v1.json')", text('work-v1.json')) is True, MSG + ' (la sauvegarde modèle est refusée)'


def tool(pg, tid, ready):
    pg.evaluate('(t) => openModule(t)', tid)
    fr = attendre_rp(pg, 30000) if tid == 'rp' else attendre_outil(pg, tid, 30000)
    attendre(fr, ready, "l'outil %s prêt" % tid, delai=30000)
    return fr


def downloaded(pg, click):
    with pg.expect_download() as dl:
        click()
    return Path(dl.value.path()).read_text(encoding='utf-8')


def test_the_model_work_file_opens_and_saves_as_itself(pg):
    open_work(pg)
    pg.evaluate('() => window.MP_WORK_SAVE()')
    pg.wait_for_selector('#mp-work-go:not([disabled])')
    got = downloaded(pg, lambda: pg.click('#mp-work-go'))
    same(without(got, 'createdAt', 'version'), without(text('work-v1.json'), 'createdAt', 'version'), 'Sauvegarder')


def test_the_flight_configurator_exports_the_model_package_from_the_model_work(pg):
    open_work(pg)
    fc = tool(pg, 'fc', "typeof S !== 'undefined' && S.flights.length === 2 && !!document.getElementById('btn-export')")
    fc.click('#btn-export')
    fc.wait_for_selector('#fn-go:not([disabled])')
    got = downloaded(pg, lambda: fc.click('#fn-go'))
    same(without(got, 'createdAt'), without(text('flight-package-v2.json'), 'createdAt'), 'Exporter')


# ce que la fenêtre d'import commune tire d'un fichier : une ligne par vol
ROWS = """(o) => { const r = impReadAny(o, 'model.json'); if (r.reject) return r;
  return r.src.rows.map(x => ({ name: x.name, side: x.coalition, types: x.types, count: x.count, points: x.points ? impRouteKeys(x.points).length : 0,
    times: x.times || null, parts: Object.keys(x.avail).filter(k => x.avail[k]).sort() })); }"""
POSED = {'4': {'t': '09:45:00', 'fixed': 'locked', 'label': 'IP'}, '5': {'speed': 'locked'}}
ALL_TIMES = {'1': {'t': '09:28:58'}, '2': {'t': '09:33:34'}, '3': {'t': '09:39:02'}, '4': {'t': '09:45:00', 'fixed': 'locked', 'label': 'IP'}, '5': {'t': '09:48:33', 'speed': 'locked'}, '6': {'t': '10:05:19'}}
FULL = ['livery', 'loadout', 'radios', 'route']


def row(name, types, points, times, parts):
    return {'name': name, 'side': 'blue', 'types': types, 'count': 2, 'points': points, 'times': times, 'parts': parts}


def test_the_import_window_reads_the_models(pg):
    fc = tool(pg, 'fc', "typeof impReadAny === 'function'")
    same(fc.evaluate(ROWS, model('flight-package-v2.json')),
         [row('HAMMER', ['Mi-24P'], 6, ALL_TIMES, FULL), row('ANVIL', ['Mi-8MT'], 4, None, ['livery', 'radios', 'route'])], 'paquet v2')
    same(fc.evaluate(ROWS, model('flight-package-v1.json')), [row('HAMMER', ['Mi-24P'], 4, None, FULL)], 'paquet v1')
    same(fc.evaluate(ROWS, model('work-v1.json')),
         [row('HAMMER', ['Mi-24P'], 6, POSED, FULL), row('ANVIL', ['Mi-8MT'], 4, None, ['radios', 'route'])], 'sauvegarde')


# ce que HQ tire d'un paquet (pkNormalize)
HQ = """(o) => { const r = pkNormalize(o, 'model.json'); if (!r.pk) return r;
  return { theatre: r.pk.theatre, skipped: r.pk.skipped, flights: r.pk.flights.map(f => ({ name: f.groupName, side: f.coalition, types: f.types, points: f.route ? Object.keys(f.route).length : 0,
    start: f.dep ? f.dep.start : null, base: f.dep && f.dep.airdromeId !== undefined ? f.dep.airdromeId : null,
    units: f.units.map(u => [u.name, u.type, u.callsign, u.onboardNum, u.liveryId, u.radios.map(x => Object.keys(x.channels).length), u.payload ? Object.keys(u.payload.pylons).length : null,
      u.stand ? u.stand.id : null, u.addProp ? Object.keys(u.addProp).length : null]) })) }; }"""


def test_hq_reads_the_model_packages(pg):
    hq = tool(pg, 'hq', "typeof pkNormalize === 'function'")
    hammer = lambda n, stand: ['HAMMER-%d' % n, 'Mi-24P', 100 + n, '0%d' % n, 'AF USSR', [20, 10], 4, stand, 1]
    anvil = lambda n: ['ANVIL-%d' % n, 'Mi-8MT', None, '', 'Abkhazia', [20, 10], None, None, 3]
    same(hq.evaluate(HQ, model('flight-package-v2.json')), {'theatre': 'Syria', 'skipped': 0, 'flights': [
        {'name': 'HAMMER', 'side': 'blue', 'types': ['Mi-24P'], 'points': 6, 'start': 'parking', 'base': 44, 'units': [hammer(1, 'C1'), hammer(2, 'C2')]},
        {'name': 'ANVIL', 'side': 'blue', 'types': ['Mi-8MT'], 'points': 4, 'start': 'air', 'base': None, 'units': [anvil(1), anvil(2)]}]}, 'paquet v2')
    old = lambda n: ['HAMMER-%d' % n, 'Mi-24P', 100 + n, '', 'AF USSR', [2, 1], 4, None, None]
    same(hq.evaluate(HQ, model('flight-package-v1.json')), {'theatre': 'Syria', 'skipped': 0, 'flights': [
        {'name': 'HAMMER', 'side': 'blue', 'types': ['Mi-24P'], 'points': 4, 'start': None, 'base': None, 'units': [old(1), old(2)]}]}, 'paquet v1')


def test_the_route_planner_reads_the_model_layers_and_the_routes_of_the_model_work(pg):
    rp = tool(pg, 'rp', "typeof cfLayer === 'function' && typeof workRoutes === 'function'")
    layers = model('layers-v1.json')
    rp.evaluate('(o) => openLayersFile(o)', layers)
    same(rp.evaluate('() => CF_LAYERS'), layers['layers'], 'calques : chaque objet lu tel quel')
    kinds = sorted({i['type'] for l in layers['layers'] for i in l['items']})
    same(kinds, sorted(rp.evaluate('() => CF_ITEM_TYPES')), 'calques : un objet de chaque sorte')
    got = rp.evaluate("""(o) => { const set = workRoutes(o), r = readRoutes(set.routes, set.theatre);
        return r.routes.map(x => ({ name: x.name, theatre: x.theatre, dropped: r.dropped, points: x.points.length,
          timed: x.points.map((p, i) => [i + 1, p.t || null, p.tLock === true, p.tl || null, p.gsLock === true ? p.gs : null]).filter(v => v.slice(1).some(Boolean)) })); }""",
                      model('work-v1.json'))
    same(got, [{'name': 'HAMMER', 'theatre': 'Syria', 'dropped': 0, 'points': 6, 'timed': [[4, '09:45:00', True, 'IP', None], [5, None, False, None, 180]]},
               {'name': 'ANVIL', 'theatre': 'Syria', 'dropped': 0, 'points': 4, 'timed': []}], 'routes de la sauvegarde')


def test_the_flight_configurator_reads_and_rewrites_the_ship_model(pg, tmp_path):
    fc = tool(pg, 'fc', "typeof S !== 'undefined' && !!document.getElementById('btn-export')")
    fc.evaluate("() => { document.getElementById('fc-imp').open = true; }")
    fc.click('#fc-imp-groups')
    attendre(fc, "!document.getElementById('imp-modal').hidden", 'la fenêtre d’import ouverte')
    fc.set_input_files('#imp-file-in', str(DIR / 'flight-package-v2-ship.json'))
    attendre(fc, "document.querySelectorAll('#imp-list .imp-flight').length === 1 && !document.getElementById('imp-go').disabled", 'le modèle lu', delai=15000)
    fc.click('#imp-go')
    attendre(fc, "document.getElementById('imp-modal').hidden && S.flights.some(f => f.ship === 'LHA_Tarawa')", 'le navire repris', lu='S.flights.map(f => [f.name, f.ship])', delai=15000)
    fc.click('#btn-export')
    fc.wait_for_selector('#fn-go:not([disabled])')
    got = downloaded(pg, lambda: fc.click('#fn-go'))
    same(without(got, 'createdAt'), without(text('flight-package-v2-ship.json'), 'createdAt'), 'Exporter un départ d’un navire')


def test_every_key_of_the_models_is_named_in_the_page(pg):
    page = text('README.md')
    named = set()
    for code in re.findall(r'```.*?```|`[^`\n]+`', page, flags=re.S):
        named.update(re.findall(r'[A-Za-z0-9_-]+', code))
    keys = {}

    def see(where, obj):
        for k in obj or {}:
            keys.setdefault(k, where)

    for name in ('flight-package-v2.json', 'flight-package-v2-ship.json', 'flight-package-v1.json'):
        pkg = model(name)
        see(name + ' racine', pkg)
        for f in pkg['flights']:
            see(name + ' vol', f)
            see(name + ' route', f['route'])
            see(name + ' départ', f.get('departure'))
            for p in f['route']['points'].values():
                see(name + ' point', p)
            for e in f['route'].get('times', {}).values():
                see(name + ' times', e)
            see(name + ' navire', f.get('departure', {}).get('ship'))
            for u in f['units']:
                see(name + ' unité', u)
                see(name + ' place de pont', u.get('spot'))
    work = model('work-v1.json')
    see('sauvegarde racine', work)
    see('sauvegarde keys', work['keys'])
    flights = json.loads(work['keys']['flight_set_v1'])
    see('flight_set_v1', flights)
    for f in flights['flights']:
        see('vol', f)
        see('route', f['route'])
        for e in f['route'].get('times', {}).values():
            see('times', e)
        for u in f['units']:
            see('unité', u)
    routes = json.loads(work['keys']['route_set_v1'])
    state = json.loads(work['keys']['route_state_v1'])
    see('route_set_v1', routes)
    see('route_state_v1', state)
    for r in routes['routes']:
        see('route', r)
        for p in r['points']:
            see('point', p)
    see('briefing_state_v2', json.loads(work['keys']['briefing_state_v2']))
    layers = model('layers-v1.json')
    see('calques racine', layers)
    for layer in layers['layers']:
        see('calque', layer)
        see('source', layer['source'])
        for item in layer['items']:
            see('objet', item)
    missing = {k: w for k, w in keys.items() if k not in named}
    assert not missing, '%s (clés que formats/README.md ne nomme pas : %s)' % (MSG, missing)
    for name in ('flight-package-v2.json', 'flight-package-v2-ship.json', 'flight-package-v1.json', 'work-v1.json', 'layers-v1.json'):
        assert model(name)['format'] in named and name in page, '%s (%s)' % (MSG, name)
    rows = set(re.findall(r'^\| `([a-z0-9_]+)` \|', page, flags=re.M))
    suite = set(pg.evaluate('() => SUITE_KEYS'))
    assert suite <= rows, '%s (clés de la sauvegarde sans ligne : %s)' % (MSG, sorted(suite - rows))
