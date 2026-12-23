"""Le point 1 de la route suit la base de départ (Flight Configurator) : ce que l'écran montre (routeGeo) et ce que le paquet porte (buildPackage) partent de la base choisie ;
choisir une base pose aussi ce point sur la route du groupe (ici sans lien avec le Route Planner : sa copie), où il reste quand la base redevient « Aucune ». Joué sur le fichier de l'outil construit (dist/dcs_flight_configurator.html, chromium), sans réseau ; état seulement, jamais une durée."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT))
import banc_outil  # noqa: E402
from test_rp_menaces import browser, needs_pw  # noqa: E402,F401

PARKINGS = json.loads((ROOT / 'data' / 'parkings.json').read_text(encoding='utf-8'))
BASE = PARKINGS['theatres']['Syria'][0]        # [airdromeId, nom, x, y, places]
BASE_ID, BASE_NAME, BASE_X, BASE_Y = BASE[0], BASE[1], BASE[2], BASE[3]

# un groupe à une unité, une route de trois points dont le point 1 est à 50 km de la base ; le groupe est posé dans l'état de l'outil
SET = """([th, bid, x, y]) => {
  S.theatre = th; if (typeof GS !== 'undefined') GS.theatre = th;
  const f = newFlight(); f.name = 'CAESAR'; f.units[0].type = 'Mi-24P';
  f.route = { points: { '1': { x: x + 50000, y: y + 50000, name: 'Loin', alt: 100, speed: 40 }, '2': { x: x + 60000, y: y + 55000, name: 'WP2' }, '3': { x: x + 70000, y: y + 65000, name: 'WP3' } } };
  S.flights = [f];
  return JSON.stringify(f.route.points);
}"""
READ = """([th, bid, x, y]) => {
  const f = S.flights[0], pkg = buildPackage(), pf = pkg.flights[0], g = routeGeo(f), ll = dcsToLl(th, x, y);
  return { pkgP1: pf.route.points['1'], pkgP2: pf.route.points['2'], dep: pf.departure, npts: Object.keys(pf.route.points).length, g0: g[0], gn: g.length, ll: ll, route1: f.route.points['1'], base: f.base };
}"""


@needs_pw
def test_point1_follows_the_departure_base_on_screen_and_in_the_package(browser):
    pg, fr = banc_outil.ouvert(browser, 'fc', 1280, 900, groupe='fl', lang='fr')
    assert fr.evaluate("typeof fpSetBase !== 'undefined' && typeof routeGeo !== 'undefined' && typeof buildPackage !== 'undefined'")
    arg = ['Syria', BASE_ID, BASE_X, BASE_Y]
    avant = json.loads(fr.evaluate(SET, arg))

    # sans base : le point 1 est celui de la route
    r = fr.evaluate(READ, arg)
    assert r['base'] is None and r['pkgP1']['x'] == BASE_X + 50000 and r['pkgP1']['name'] == 'Loin' and r['dep']['x'] is None
    assert abs(r['g0']['lat'] - r['ll']['lat']) > 0.01 and r['gn'] == 3

    # une base choisie par fpSetBase : le point 1 y est, à l'écran comme dans le paquet
    fr.evaluate("([id]) => fpSetBase(S.flights[0], String(id))", [BASE_ID])
    r = fr.evaluate(READ, arg)
    assert r['base'] == BASE_ID
    p1 = r['pkgP1']
    assert (p1['x'], p1['y'], p1['airdromeId'], p1['name']) == (BASE_X, BASE_Y, BASE_ID, BASE_NAME)
    assert p1['type'] == 'TakeOffParking' and p1['action'] == 'From Parking Area' and p1['alt'] == 100 and p1['speed'] == 40
    assert r['dep']['x'] == BASE_X and r['dep']['y'] == BASE_Y and r['dep']['airdromeId'] == BASE_ID
    assert r['pkgP2'] == {'x': BASE_X + 60000, 'y': BASE_Y + 55000, 'name': 'WP2'} and r['npts'] == 3
    assert abs(r['g0']['lat'] - r['ll']['lat']) < 1e-9 and abs(r['g0']['lon'] - r['ll']['lon']) < 1e-9 and r['g0']['name'] == BASE_NAME and r['gn'] == 3
    moved = dict(avant['1'], x=BASE_X, y=BASE_Y, name=BASE_NAME, type='Turning Point', action='Turning Point')
    assert r['route1'] == moved          # la route du groupe (sans lien) prend la base : position et nom, un point de passage ; altitude et vitesse gardées
    assert json.loads(fr.evaluate("() => JSON.stringify(S.flights[0].route.points)")) == dict(avant, **{'1': moved})

    # « Aucune » base : le point ne bouge pas, il reste là où la base l'a posé
    fr.evaluate("() => fpSetBase(S.flights[0], '')")
    r = fr.evaluate(READ, arg)
    assert r['base'] is None and r['pkgP1'] == moved and r['dep']['x'] is None
    assert abs(r['g0']['lat'] - r['ll']['lat']) < 1e-9 and r['g0']['name'] == BASE_NAME

    # un groupe sans route : la barre ne dit « sans route » que sans base (HQ crée le vol sur ses places, avec le seul point de la place)
    BAR = """() => { const f = S.flights[0]; f.route = null; refreshBar(); return { bar: document.getElementById('fc-status').textContent, warn: tf('bar.noroute', flightLabel(f, 0)), base: f.base, issues: exportIssues().length }; }"""
    fr.evaluate("([id]) => fpSetBase(S.flights[0], String(id))", [BASE_ID])
    r = fr.evaluate(BAR)
    assert r['base'] == BASE_ID and r['issues'] == 0 and r['warn'] and r['warn'] not in r['bar']
    fr.evaluate("() => fpSetBase(S.flights[0], '')")
    r = fr.evaluate(BAR)
    assert r['base'] is None and r['issues'] == 0 and r['warn'] in r['bar']
    assert pg.errs == []
    pg.context.close()
