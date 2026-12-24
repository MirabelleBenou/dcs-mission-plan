"""Le premier et le dernier point d'une route prennent le nom de l'aérodrome où on les pose.
Sans navigateur (node, sur le bloc des groupes) : gsEndName, gsPassName et nextName. Au navigateur (les fichiers construits du Route Planner et du Datacard Generator, un seul chromium, aucun réseau ;
1 280 × 900 à la souris, 390 × 844 au doigt) : les gestes qui posent ou déplacent une extrémité, et ceux qui ne renomment rien. L'exemple : le groupe CAESAR (Syrie) suit une route qui part d'Akrotiri.
État et DOM seulement, jamais une capture."""
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT))
import banc_outil  # noqa: E402
from banc_attente import attendre  # noqa: E402
from group_store_block import build_block  # noqa: E402
from test_rp_menaces import browser, needs_pw  # noqa: E402,F401

needs_node = pytest.mark.skipif(shutil.which('node') is None, reason='node absent')

SYRIA = {b[1]: (b[2], b[3]) for b in json.loads((ROOT / 'data' / 'parkings.json').read_text(encoding='utf-8'))['theatres']['Syria']}       # nom : (x, y)
NORTH, SOUTH = 'Marj as Sultan North', 'Marj as Sultan South'       # deux terrains de Syrie à moins de 3 km l'un de l'autre


def node(js):
    prog = build_block() + '\nlet __o; const out = v => { __o = v; };\n' + js + '\nprocess.stdout.write(JSON.stringify(__o));\n'
    r = subprocess.run(['node', '-e', prog], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# ---------------------------------------------------------------------------------------------------- la règle, sans navigateur
@needs_node
def test_the_name_of_an_end_point():
    r = node("""
const A = { name: 'Akrotiri', x: 0, y: 0 }, P = { name: 'Paphos', x: 48000, y: 0 }, L = [A, P];
const at = x => ({ x: x, y: 0 }), end = (name, was, now) => gsEndName(L, name, was === null ? null : at(was), at(now), 'WP9');
out({
  born: end('WP3', null, 48100), bornFar: end('WP3', null, 20000), bornEdge: end('WP3', null, 51000), bornOut: end('WP3', null, 51001),
  typed: end('IP', 0, 48000), typedNew: end('IP', null, 48000), empty: end('', null, 48000),
  notMine: end('PAPHOS', 0, 20000),
  moved: end('AKROTIRI', 0, 48000), sea: end('AKROTIRI', 0, 20000), seaNumbered: end('WP3', 0, 20000), fromNumbered: end('WP3', 0, 48000),
  tableCase: end('Paphos', 48000, 48200), tableSea: end('Paphos', 48000, 20000), tableMoved: end('Paphos', 48000, 100),
  folded: end('  akrotiri ', 100, 48000), lower: end('wp3', null, 48000),
  wpStays: end('WP3', 0, 100)
});
""")
    assert r == {'born': 'PAPHOS', 'bornFar': 'WP3', 'bornEdge': 'PAPHOS', 'bornOut': 'WP3', 'typed': 'IP', 'typedNew': 'IP', 'empty': '', 'notMine': 'PAPHOS',
                 'moved': 'PAPHOS', 'sea': 'WP9', 'seaNumbered': 'WP3', 'fromNumbered': 'PAPHOS', 'tableCase': 'Paphos', 'tableSea': 'WP9', 'tableMoved': 'AKROTIRI',
                 'folded': 'PAPHOS', 'lower': 'PAPHOS', 'wpStays': 'AKROTIRI'}, r


@needs_node
def test_two_airfields_within_3_km():
    (nx, ny), (sx, sy) = SYRIA[NORTH], SYRIA[SOUTH]
    gap = math.hypot(sx - nx, sy - ny)
    assert 1000 < gap <= 3000, gap
    r = node("""
const L = [{ name: %s, x: %f, y: %f }, { name: %s, x: %f, y: %f }], N = L[0], S = L[1];
const toward = k => ({ x: S.x + (N.x - S.x) * k / %f, y: S.y + (N.y - S.y) * k / %f });       /* à k mètres du second, vers le premier */
const end = (name, was, k) => gsEndName(L, name, was, toward(k), 'WP9');
out({ stays: end(%s, N, 700), takes: end(%s, N, 400), numbered: end('WP2', N, 700), bornNear: end('WP2', null, 400) });
""" % (json.dumps(NORTH), nx, ny, json.dumps(SOUTH), sx, sy, gap, gap, json.dumps(NORTH.upper()), json.dumps(NORTH.upper())))
    assert r == {'stays': NORTH.upper(), 'takes': SOUTH.upper(), 'numbered': NORTH.upper(), 'bornNear': SOUTH.upper()}, r


@needs_node
def test_a_point_that_is_no_longer_the_last_keeps_the_name_at_500_m_only():
    r = node("""
const L = [{ name: 'Paphos', x: 0, y: 0 }];
const pass = (name, x) => gsPassName(L, name, { x: x, y: 0 }, 'WP9');
out({ on: pass('PAPHOS', 0), near: pass('PAPHOS', 500), far: pass('PAPHOS', 501), table: pass(' Paphos ', 2000), edge: pass('PAPHOS', 3000), out: pass('PAPHOS', 3001), typed: pass('IP', 2000),
  free: [nextName([{ name: 'WP0' }, { name: 'IP' }, { name: 'WP2' }], 2), nextName([{ name: 'WP0' }], 1), nextName([], 0)] });
""")
    assert r == {'on': 'PAPHOS', 'near': 'PAPHOS', 'far': 'WP9', 'table': 'WP9', 'edge': 'WP9', 'out': 'PAPHOS', 'typed': 'IP', 'free': ['WP3', 'WP1', 'WP0']}, r


# ---------------------------------------------------------------------------------------------------- au navigateur
AF = {a[0]: (a[1], a[2]) for a in json.loads((ROOT / 'airfields.json').read_text(encoding='utf-8'))['theatres']['Syria']}
AKROTIRI, PAPHOS, LARNACA = AF['Akrotiri'], AF['Paphos'], AF['Larnaca']
SEA, SEA2 = (34.55, 32.55), (34.52, 32.62)       # en mer, loin de tout aérodrome


def north(ll, m):
    return (ll[0] + m / 111000, ll[1])


POINTS = "() => S.points.map(p => Object.assign({}, p))"
NAMES = "() => S.points.map(p => p.name)"
ROWS = "() => Array.from(document.querySelectorAll('#pts .pt-row input[data-k=\"name\"]'), e => e.value)"
COPY = "() => Object.values(JSON.parse(localStorage.getItem('flight_set_v1')).flights[0].route.points).map(p => p.name)"
ROUTE = "() => JSON.parse(localStorage.getItem('route_set_v1')).routes[0].points.map(p => p.name)"


def kept(points):
    """Ce qu'un changement de nom ou de position laisse : heures, cadenas, libellés, vitesses, pid…"""
    return [{k: v for k, v in p.items() if k not in ('name', 'lat', 'lon')} for p in points]


def names_everywhere(fr, names):
    attendre(fr, "JSON.stringify(Array.from(document.querySelectorAll('#pts .pt-row input[data-k=\"name\"]'), e => e.value)) === arg", 'les rangées : %s' % names, arg=json.dumps(names, separators=(',', ':')),
             lu="JSON.stringify(Array.from(document.querySelectorAll('#pts .pt-row input[data-k=\"name\"]'), e => e.value))")
    assert fr.evaluate(NAMES) == names and fr.evaluate(ROUTE) == names and fr.evaluate(COPY) == names, (fr.evaluate(NAMES), fr.evaluate(ROUTE), fr.evaluate(COPY))


def look(fr, ll, zoom):
    fr.evaluate("([la, lo, z]) => { map.setView([la, lo], z, { animate: false }); drawRoute(); }", [ll[0], ll[1], zoom])


def screen(pg, fr, ll):
    """La position à l'écran (de la page du banc) d'un lieu de la carte"""
    x, y = fr.evaluate("([la, lo]) => { const q = map.latLngToContainerPoint([la, lo]), r = map.getContainer().getBoundingClientRect(); return [r.left + q.x, r.top + q.y]; }", list(ll))
    b = pg.query_selector('#iframe-rp').bounding_box()
    return x + b['x'], y + b['y']


def drag_point(pg, fr, i, to):
    """Le marqueur du point i glissé à la souris jusqu'au lieu to"""
    at = fr.evaluate("(i) => { const r = ptMarkers[i].getElement().querySelector('.wp-dot').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }", i)
    b = pg.query_selector('#iframe-rp').bounding_box()
    x0, y0 = at[0] + b['x'], at[1] + b['y']
    x1, y1 = screen(pg, fr, to)
    pg.mouse.move(x0, y0)
    pg.mouse.down()
    for k in range(1, 9):
        pg.mouse.move(x0 + (x1 - x0) * k / 8, y0 + (y1 - y0) * k / 8)
    pg.mouse.up()


def touch_map(pg, fr, ll, tap=False):
    look(fr, ll, 13)
    n = fr.evaluate('() => S.points.length')
    x, y = screen(pg, fr, ll)
    (pg.touchscreen.tap if tap else pg.mouse.click)(x, y)
    attendre(fr, 'S.points.length === arg', 'un point posé', arg=n + 1, lu='S.points.length')


def type_position(fr, i, ll):
    f = fr.locator('#pts .pt-pos[data-i="%d"] [data-pk="coord"]' % i)
    f.scroll_into_view_if_needed()
    f.fill(fr.evaluate("([la, lo]) => toMGRS(la, lo)", list(ll)))
    f.press('Tab')


def open_nav(fr):
    fr.evaluate("() => { const d = document.querySelector('#panel > .ed-section[data-section=\"nav\"]'); if (d.dataset.open !== 'true') d.querySelector('.ed-head').click(); }")


@needs_pw
def test_the_route_planner_names_the_ends_of_the_route(browser):
    pg, fr = banc_outil.ouvert(browser, 'rp', 1280, 900, groupe='fl')
    open_nav(fr)
    fr.evaluate("() => { Object.assign(S.points[0], { t: '10:00:00', tLock: true }); Object.assign(S.points[3], { t: '10:30:00', tLock: true }); rtmSetTl(S.points, 3, 'TGT'); timesChanged(); setTapMode('wp'); }")
    base = fr.evaluate(NAMES)
    assert base == ['AKROTIRI', 'WP1', 'POLIS', 'IP', 'KARAVOSTASI', 'POLIS']
    before = fr.evaluate(POINTS)
    assert before[0]['t'] == '10:00:00' and before[0]['tLock'] and before[3]['tLock'] and before[3]['tl'] == 'TGT' and before[1]['pid']

    # le premier point glissé d'Akrotiri à Paphos, puis au large
    look(fr, ((AKROTIRI[0] + PAPHOS[0]) / 2, (AKROTIRI[1] + PAPHOS[1]) / 2), 10)
    drag_point(pg, fr, 0, PAPHOS)
    attendre(fr, "S.points[0].name === 'PAPHOS'", 'le départ nommé Paphos', lu='S.points[0]')
    names_everywhere(fr, ['PAPHOS'] + base[1:])
    assert kept(fr.evaluate(POINTS)) == kept(before)
    attendre(fr, "document.getElementById('nav-body').textContent.indexOf('PAPHOS') >= 0 && ptMarkers[0].getElement().textContent.indexOf('PAPHOS') >= 0", 'la Navigation et la carte au nouveau nom')
    look(fr, ((SEA[0] + PAPHOS[0]) / 2, (SEA[1] + PAPHOS[1]) / 2), 10)
    drag_point(pg, fr, 0, SEA)
    attendre(fr, "S.points[0].name === 'WP0'", 'le départ au large reprend un numéro', lu='S.points[0]')
    names_everywhere(fr, ['WP0'] + base[1:])
    assert kept(fr.evaluate(POINTS)) == kept(before)

    # la position tapée : le nom de l'aérodrome ; un nom tapé reste
    type_position(fr, 0, AKROTIRI)
    names_everywhere(fr, base)
    fr.locator('#pts .pt-row[data-i="0"] input[data-k="name"]').fill('DEPART')
    type_position(fr, 0, PAPHOS)
    attendre(fr, "Math.abs(S.points[0].lat - arg) < 0.001", 'le point à Paphos', arg=PAPHOS[0])
    assert fr.evaluate(NAMES)[0] == 'DEPART'
    # un point du milieu ne prend aucun nom
    type_position(fr, 2, LARNACA)
    attendre(fr, "Math.abs(S.points[2].lat - arg) < 0.001", 'le point du milieu déplacé', arg=LARNACA[0])
    assert fr.evaluate(NAMES)[2] == 'POLIS'
    assert kept(fr.evaluate(POINTS)) == kept(before)

    # à 2 km d'un terrain : son nom ; la route continue : un numéro
    touch_map(pg, fr, north(PAPHOS, 2000))
    assert fr.evaluate(NAMES)[6] == 'PAPHOS'
    touch_map(pg, fr, SEA)
    names_everywhere(fr, ['DEPART'] + base[1:] + ['WP6', 'WP7'])
    # à 300 m : il garde le nom
    touch_map(pg, fr, north(PAPHOS, 300))
    touch_map(pg, fr, SEA2)
    names_everywhere(fr, ['DEPART'] + base[1:] + ['WP6', 'WP7', 'PAPHOS', 'WP9'])

    # « + Point » : le point neuf reste numéroté, l'ancien dernier à 2 km perd le nom ; sa position tapée le nomme
    type_position(fr, 9, north(LARNACA, 2000))
    attendre(fr, "S.points[9].name === 'LARNACA'", 'le dernier nommé Larnaca', lu='S.points[9]')
    fr.evaluate("() => selectPoint(9)")
    fr.click('#btn-add-wp')
    attendre(fr, "S.points.length === 11", 'le point de « + Point »')
    assert fr.evaluate(NAMES)[9:] == ['WP9', 'WP10']
    type_position(fr, 10, SEA)
    type_position(fr, 10, PAPHOS)
    attendre(fr, "S.points[10].name === 'PAPHOS'", 'le dernier nommé Paphos', lu='S.points[10]')

    # un aérodrome touché donne son nom ; l'ancien dernier, à 2 km du sien, reprend un numéro
    type_position(fr, 10, north(PAPHOS, 2000))
    attendre(fr, "Math.abs(S.points[10].lat - arg) < 0.001", 'le dernier à 2 km de Paphos', arg=north(PAPHOS, 2000)[0])
    assert fr.evaluate(NAMES)[10] == 'PAPHOS'
    look(fr, AKROTIRI, 13)
    pg.mouse.click(*screen(pg, fr, AKROTIRI))
    attendre(fr, "S.points.length === 12", "l'aérodrome touché")
    assert fr.evaluate(NAMES)[10:] == ['WP10', 'AKROTIRI']

    # une suppression et une insertion ne renomment rien
    names = fr.evaluate(NAMES)
    fr.evaluate("() => { deletePoint(11); }")
    assert fr.evaluate(NAMES) == names[:11]
    fr.evaluate("() => { insertPoint(1, 34.718152, 32.484789); }")
    assert fr.evaluate(NAMES)[:3] == ['DEPART', 'WP2', 'WP1']       # inséré à Paphos, au milieu : un numéro

    # « Restaurer » après un remplacement, et l'ouverture d'un jeu de routes : aucun nom ne change
    now = fr.evaluate(NAMES)
    fr.evaluate("([la, lo]) => { const set = JSON.parse(localStorage.getItem('route_set_v1')); const p = set.routes[0].points[0]; p.name = 'AKROTIRI'; p.lat = la; p.lon = lo; openRouteSet(set); }", list(PAPHOS))
    attendre(fr, "!!document.querySelector('#toast button.toast-action') && S.points[0].name === 'AKROTIRI'", 'le jeu ouvert, ses noms tels quels')
    assert fr.evaluate(NAMES) == ['AKROTIRI'] + now[1:]
    fr.click('#toast button.toast-action')
    attendre(fr, "S.points[0].name === 'DEPART'", "la route d'avant rendue")
    assert fr.evaluate(NAMES) == now and pg.errs == []
    pg.context.close()


@needs_pw
def test_by_touch(browser):
    pg, fr = banc_outil.ouvert(browser, 'rp', 390, 844, groupe='fl', touch=True)
    fr.evaluate("() => { dspSetBase('grid'); setTapMode('wp'); }")
    n = fr.evaluate('() => S.points.length')
    touch_map(pg, fr, north(PAPHOS, 2000), tap=True)
    assert fr.evaluate(NAMES)[n] == 'PAPHOS'
    touch_map(pg, fr, SEA, tap=True)
    assert fr.evaluate(NAMES)[n:] == ['WP%d' % n, 'WP%d' % (n + 1)] and pg.errs == []
    pg.context.close()


# ---------------------------------------------------------------------------------------------------- le Datacard Generator
def nav_names(fr):
    return fr.evaluate("() => Array.from(document.querySelectorAll('#editor .li[data-list=\"nav\"] [data-path$=\".name\"]'), e => e.value)")


def type_nav(fr, i, ll):
    f = fr.locator('#editor [data-path="nav.%d.coord"]' % i)
    f.scroll_into_view_if_needed()
    f.fill(fr.evaluate("([la, lo]) => toMGRS(la, lo)", list(ll)))
    f.press('Tab')


def open_dg_nav(fr):
    fr.evaluate("() => { const d = document.querySelector('#ed-sections > details.ed-section[data-section=\"nav\"]'); if (d) d.open = true; }")


@needs_pw
def test_the_datacard_generator_names_the_ends_of_the_linked_route(browser):
    pg, fr = banc_outil.ouvert(browser, 'dg', 1280, 900, groupe='fl')
    attendre(fr, "!!document.querySelector('#preview .dc-page')", "l'aperçu du Datacard Generator", delai=30000)
    open_dg_nav(fr)
    base = ['AKROTIRI', 'WP1', 'POLIS', 'IP', 'KARAVOSTASI', 'POLIS']
    assert fr.evaluate(ROUTE) == base
    before = fr.evaluate("() => JSON.parse(localStorage.getItem('route_set_v1')).routes[0].points")

    type_nav(fr, 0, PAPHOS)
    attendre(fr, "JSON.parse(localStorage.getItem('route_set_v1')).routes[0].points[0].name === 'PAPHOS'", 'le premier point nommé Paphos')
    assert fr.evaluate(ROUTE) == ['PAPHOS'] + base[1:] and fr.evaluate(COPY) == ['PAPHOS'] + base[1:] and nav_names(fr) == ['PAPHOS'] + base[1:]
    after = fr.evaluate("() => JSON.parse(localStorage.getItem('route_set_v1')).routes[0].points")
    assert kept(after) == kept(before)

    # le dernier : un nom tapé reste, un numéro prend le nom de l'aérodrome
    type_nav(fr, 5, LARNACA)
    attendre(fr, "Math.abs(JSON.parse(localStorage.getItem('route_set_v1')).routes[0].points[5].lat - arg) < 0.001", 'le dernier à Larnaca', arg=LARNACA[0])
    assert fr.evaluate(ROUTE)[5] == 'POLIS'
    name = fr.locator('#editor [data-path="nav.5.name"]')
    fr.evaluate("() => { rwUpdateRoute(JSON.parse(localStorage.getItem('route_set_v1')).routes[0].rid, r => { r.points[5].name = 'WP5'; }); dgAfterRouteWrite(true); }")
    open_dg_nav(fr)
    attendre(fr, "document.querySelector('#editor [data-path=\"nav.5.name\"]').value === 'WP5'", 'le dernier numéroté')
    type_nav(fr, 5, north(LARNACA, 2000))
    attendre(fr, "document.querySelector('#editor [data-path=\"nav.5.name\"]').value === 'LARNACA'", 'le dernier nommé Larnaca')
    assert name.input_value() == 'LARNACA' and fr.evaluate(ROUTE)[5] == 'LARNACA' and fr.evaluate(COPY)[5] == 'LARNACA'

    # une ligne sans nom qui devient le dernier point ; l'ancien dernier, à 2 km de son terrain, reprend un numéro
    fr.click('#editor [data-act="add"][data-list="nav"]')
    type_nav(fr, 6, north(PAPHOS, 2000))
    attendre(fr, "JSON.parse(localStorage.getItem('route_set_v1')).routes[0].points.length === 7", 'le point ajouté')
    assert fr.evaluate(ROUTE) == ['PAPHOS'] + base[1:5] + ['WP5', 'PAPHOS'] and fr.evaluate(COPY) == fr.evaluate(ROUTE), fr.evaluate(ROUTE)
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_a_route_born_from_the_lines_of_a_card(browser):
    pg, fr = banc_outil.ouvert(browser, 'dg', 1280, 900, groupe=None, graine={'mp_theatre_v1': json.dumps({'theatre': 'Syria'})})
    attendre(fr, "!!document.querySelector('#preview .dc-page')", "l'aperçu du Datacard Generator", delai=30000)
    got = fr.evaluate("""(lls) => {
      const c = curCard();
      c.nav = lls.map((ll, i) => ({ name: i === 2 ? 'RTB' : '', course: '', distance: '', altitude: '', tos: '', note: '', coord: toMGRS(ll[0], ll[1]) }));
      const born = dgCreateFromLines(c);
      return [born, JSON.parse(localStorage.getItem('route_set_v1')).routes[0].points.map(p => p.name)]; }""", [list(PAPHOS), list(AKROTIRI), list(LARNACA)])
    assert got == [True, ['PAPHOS', 'WP1', 'RTB']] and pg.errs == [], got
    pg.context.close()
