"""La base de départ d'un groupe et le premier point de sa route ne font qu'un (lot mp-base-depart-point0).
Sans navigateur (node, sur le bloc des groupes) : la marque d'un départ qui a bougé (depFrom). Au navigateur (les fichiers construits du Flight Configurator, du Route Planner et du Datacard Generator,
un seul chromium, aucun réseau ; 1 280 × 900, et 390 × 844 au doigt pour la ligne de l'écart) : la route suit la base choisie, la base suit le départ déplacé, l'écart d'un travail d'avant est signalé.
L'exemple : le groupe CAESAR (Syrie) suit une route dont le premier point est sur Akrotiri. État et DOM seulement, jamais une capture."""
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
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

PARKINGS = {b[0]: b for b in json.loads((ROOT / 'data' / 'parkings.json').read_text(encoding='utf-8'))['theatres']['Syria']}       # [airdromeId, nom, x, y, places]
A, B = PARKINGS[44], PARKINGS[46]       # Akrotiri (le départ de l'exemple), Paphos (48 km plus loin)
A_ID, A_NAME, A_X, A_Y = A[:4]
B_ID, B_NAME, B_X, B_Y = B[:4]
FAR = (34.3, 33.0)       # en mer, au sud de Chypre : loin de tout aérodrome
STANDS = [A[4][0][0], A[4][1][0]]


# ---------------------------------------------------------------------------------------------------- la marque, sans navigateur
def node(js):
    prog = build_block() + '\nlet __o; const out = v => { __o = v; };\n' + js + '\nprocess.stdout.write(JSON.stringify(__o));\n'
    r = subprocess.run(['node', '-e', prog], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@needs_node
def test_the_mark_keeps_the_first_departure_and_leaves_when_the_start_comes_back():
    r = node("""
const pts = (x, y) => ({ '1': { x: x, y: y }, '2': { x: 9000, y: 9000 } });
const take = (f, to) => { const nf = JSON.parse(JSON.stringify(f)); gsDepMark(nf, f, to); nf.route = { points: to }; return nf; };
const bare = take({}, pts(100, 100)), f0 = { route: { points: pts(0, 0) } };
const near = take(f0, pts(10, 0)), m1 = take(f0, pts(500, 0)), m2 = take(m1, pts(900, 0)), back = take(m2, pts(6, 8)), born = take(bare, pts(700, 0));
out({ bare: bare.depFrom, near: 'depFrom' in near, m1: m1.depFrom, m2: m2.depFrom, back: 'depFrom' in back, born: born.depFrom, none: 'depFrom' in take(f0, {}) });
""")
    assert r['bare'] is None                                    # un groupe sans route : la marque dit « pas de départ avant »
    assert r['near'] is False and r['none'] is False            # 10 m au plus, ou plus de premier point : rien
    assert r['m1'] == {'x': 0, 'y': 0} and r['m2'] == {'x': 0, 'y': 0}       # déplacé deux fois : le premier départ reste
    assert r['back'] is False                                   # revenu à 10 m : la marque part
    assert r['born'] is None


# ---------------------------------------------------------------------------------------------------- le banc
# chaque message affiché est noté (showToast pose son texte dans un <span> ajouté à #toast), et chaque écriture des clés partagées comptée ; les prototypes survivent au document que le cadre remplace
SPY = """(() => {
  window.__toasts = []; window.__writes = 0;
  const set = Storage.prototype.setItem, add = Node.prototype.appendChild;
  Storage.prototype.setItem = function (k, v) { if (k === 'flight_set_v1' || k === 'route_set_v1') window.__writes++; return set.call(this, k, v); };
  Node.prototype.appendChild = function (c) { if (this.id === 'toast' && c.tagName === 'SPAN') window.__toasts.push(c.textContent.trim()); return add.call(this, c); };
})();"""


ANCHOR = Path(tempfile.gettempdir()) / ('mp_base_depart_%d.html' % os.getpid())


def context(br, keys, w=1280, h=900, touch=False):
    opts = dict(has_touch=True, is_mobile=True) if touch else {}
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale='fr-FR', **opts)
    ctx.add_init_script(SPY)
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    ctx.errs = []
    # une page vide du même origine reste ouverte : entre deux outils, le stockage d'un contexte sans page se perd parfois (Chromium sans tête)
    ANCHOR.write_text('<!DOCTYPE html><title>ancre</title>', encoding='utf-8')
    ctx.anchor = ctx.new_page()
    ctx.anchor.goto(ANCHOR.as_uri())
    ctx.anchor.evaluate("(d) => Object.keys(d).forEach(k => localStorage.setItem(k, d[k]))", keys)       # les clés de l'exemple, posées une fois : les outils s'ouvrent ensuite sur le même stockage
    return ctx


def open_tool(ctx, tool):
    pg = ctx.new_page()
    pg.on('pageerror', lambda e: ctx.errs.append(str(e)[:200]))
    pg.goto(banc_outil.url(tool), wait_until='commit')
    pg.wait_for_function("(t) => { const f = document.getElementById('iframe-' + t), d = f && f.contentDocument; return !!d && d.readyState === 'complete' && f.contentWindow.location.href !== 'about:blank'; }", arg=tool, timeout=30000)
    fr = pg.query_selector('#iframe-' + tool).content_frame()
    if tool == 'fc':
        attendre(fr, "typeof fpSetBase === 'function' && !!document.querySelector('.fp-row')", 'le Flight Configurator prêt', delai=30000)
    elif tool == 'rp':
        banc_outil.attendre_rp_ouvert(pg, fr, 30000)
    else:
        attendre(fr, "!!document.querySelector('#preview .dc-page') && dgMeasurable() && !DG_UI.needLayout", "l'aperçu du Datacard Generator", delai=30000)
    return pg, fr


_EXAMPLE = {}


def close(ctx, pg, fr):
    """Referme un outil une fois que le reste du contexte voit ce qu'il a écrit (fermé aussitôt, sa dernière écriture peut manquer à la page suivante)"""
    wrote = fr.evaluate(banc_outil.LS_SEULEMENT)
    attendre(ctx.anchor, "(s) => Object.keys(s).every(k => localStorage.getItem(k) === s[k])", 'les écritures vues par le contexte', arg=wrote)
    pg.close()


def example(br):
    """Le stockage de l'exemple, ses copies de route à jour (il est passé une fois par le Flight Configurator, qui reprend au premier chargement ce que l'exemple a écrit à un bit près)"""
    if not _EXAMPLE:
        keys = dict(banc_outil.stockage_exemple(br, 'fl', 'fr'))
        keys['lang_v1'] = 'fr'
        ctx = context(br, keys)
        pg, fc = open_tool(ctx, 'fc')
        pg.wait_for_timeout(900)
        _EXAMPLE.update(fc.evaluate(banc_outil.LS_SEULEMENT))
        ctx.close()
    return dict(_EXAMPLE)


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'))


def groups(fr):
    return fr.evaluate("() => JSON.parse(localStorage.getItem('flight_set_v1')).flights")


def route_points(fr):
    return fr.evaluate("() => JSON.parse(localStorage.getItem('route_set_v1')).routes[0].points")


def metres(fr, lat, lon, x, y):
    return fr.evaluate("([la, lo, x, y]) => { const c = llToDcs('Syria', la, lo); return Math.hypot(c.x - x, c.y - y); }", [lat, lon, x, y])


def state(fc, i=0):
    return fc.evaluate("(i) => { const f = S.flights[i]; return { base: f.base, start: f.start, stands: f.units.map(u => u.stand === undefined ? null : u.stand), mark: 'depFrom' in f }; }", i)


def choose_base(fc, base_id, i=0):
    fc.evaluate("([i, id]) => fpSetBase(S.flights[i], String(id))", [i, base_id])


def take_stands(fc):
    fc.evaluate("(st) => { S.flights[0].units.forEach((u, k) => { u.stand = st[k]; }); refreshAll(); commitNow(); }", STANDS)


def type_start(rp, pg, lat, lon):
    """Le premier point déplacé au Route Planner : ses coordonnées saisies sur sa ligne Position, à la Navigation"""
    rp.evaluate("() => { const d = document.querySelector('#panel > .ed-section[data-section=\"nav\"]'); if (d && d.dataset.open !== 'true') d.querySelector('.ed-head').click(); }")
    f = rp.locator('.pt-pos[data-i="0"] [data-pk="coord"]').first
    f.scroll_into_view_if_needed()
    f.fill(rp.evaluate("([la, lo]) => toMGRS(la, lo)", [lat, lon]))
    f.press('Tab')


def ll_of(fr, x, y):
    ll = fr.evaluate("([x, y]) => dcsToLl('Syria', x, y)", [x, y])
    return ll['lat'], ll['lon']


def said(fr, text):
    attendre(fr, "window.__toasts.some(t => t.indexOf(arg) >= 0)", 'le message « %s »' % text, arg=text, lu='JSON.stringify(window.__toasts)')


def toasts(fr):
    return fr.evaluate("() => window.__toasts")


def settled(*frames):
    """Aucune boucle d'écriture : après une pause, plus rien ne s'écrit"""
    frames[0].wait_for_timeout(900)
    before = [f.evaluate('() => window.__writes') for f in frames]
    frames[0].wait_for_timeout(1200)
    assert [f.evaluate('() => window.__writes') for f in frames] == before


def prepare_at_a(br, keys):
    """CAESAR parti d'Akrotiri, sur ses places ; le Flight Configurator refermé. Rend le contexte."""
    ctx = context(br, keys)
    pg, fc = open_tool(ctx, 'fc')
    choose_base(fc, A_ID)
    take_stands(fc)
    assert state(fc) == {'base': A_ID, 'start': 'parking', 'stands': STANDS, 'mark': False}
    close(ctx, pg, fc)
    return ctx


# ---------------------------------------------------------------------------------------------------- la route suit le Flight Configurator
@needs_pw
def test_picking_a_base_moves_the_first_point_of_the_route_and_nothing_else(browser):
    ctx = context(browser, example(browser))
    pg, fc = open_tool(ctx, 'fc')
    pr, rp = open_tool(ctx, 'rp')
    rp.evaluate("() => { const d = document.querySelector('#panel > .ed-section[data-section=\"nav\"]'); if (d.dataset.open !== 'true') d.querySelector('.ed-head').click(); }")
    dist = "() => document.querySelector('.pt-pos[data-i=\"1\"] [data-pk=\"dist\"]').value"
    attendre(rp, "!!document.querySelector('.pt-pos[data-i=\"1\"] [data-pk=\"dist\"]')", 'la distance de la première branche')
    before, d0 = route_points(fc), rp.evaluate(dist)
    choose_base(fc, B_ID)
    after = route_points(fc)
    assert metres(fc, after[0]['lat'], after[0]['lon'], B_X, B_Y) < 0.1 and after[0]['name'] == B_NAME
    rest = lambda p: {k: v for k, v in p.items() if k not in ('lat', 'lon', 'name')}
    assert rest(after[0]) == rest(before[0]) and after[1:] == before[1:]       # altitude, vitesse, heure, et les autres points : tels quels
    g = groups(fc)[0]
    assert math.hypot(g['route']['points']['1']['x'] - B_X, g['route']['points']['1']['y'] - B_Y) < 0.1 and g['base'] == B_ID and 'depFrom' not in g
    attendre(rp, "S.points[0].name === arg", 'le Route Planner ouvert a relu le point', arg=B_NAME)
    attendre(rp, "(() => { const e = document.querySelector('.pt-pos[data-i=\"1\"] [data-pk=\"dist\"]'); return !!e && e.value !== arg; })()", 'la distance de la première branche recalculée', arg=d0)
    settled(fc, rp)
    assert toasts(fc) == [] and toasts(rp) == [] and ctx.errs == []       # un choix au FC ne s'annonce pas
    ctx.close()


@needs_pw
def test_the_other_groups_of_the_route_take_the_base_and_the_message_names_them(browser):
    keys = example(browser)
    sheet = json.loads(keys['flight_set_v1'])
    other = json.loads(json.dumps(sheet['flights'][0]))
    other.update(fcId=other['fcId'][::-1], name='COLT')
    sheet['flights'].append(other)
    keys['flight_set_v1'] = compact(sheet)
    ctx = context(browser, keys)
    pg, fc = open_tool(ctx, 'fc')
    assert fc.evaluate('() => S.flights.map(f => f.name)') == ['CAESAR', 'COLT']
    choose_base(fc, B_ID)
    said(fc, 'COLT : base de départ %s, comme sa route' % B_NAME)
    assert [state(fc, 0)['base'], state(fc, 1)['base'], state(fc, 1)['start'], state(fc, 1)['mark']] == [B_ID, B_ID, 'parking', False]
    assert not any('CAESAR : base' in t or 'reprise' in t for t in toasts(fc)), toasts(fc)
    settled(fc)
    assert ctx.errs == []
    ctx.close()


# ---------------------------------------------------------------------------------------------------- le Flight Configurator suit la route
@needs_pw
def test_a_start_moved_in_the_route_planner_to_another_airfield_changes_the_base(browser):
    ctx = prepare_at_a(browser, example(browser))
    pr, rp = open_tool(ctx, 'rp')
    type_start(rp, pr, *ll_of(rp, B_X, B_Y))
    said(rp, 'Base de départ : %s (CAESAR)' % B_NAME)
    g = groups(rp)[0]
    assert g['base'] == A_ID and g['depFrom']       # le Route Planner marque ; la base change au Flight Configurator
    close(ctx, pr, rp)
    pg, fc = open_tool(ctx, 'fc')
    said(fc, 'CAESAR : base de départ %s, comme sa route' % B_NAME)
    assert state(fc) == {'base': B_ID, 'start': 'parking', 'stands': [None, None], 'mark': False}
    g = groups(fc)[0]
    assert g['base'] == B_ID and 'depFrom' not in g
    assert ctx.errs == []
    ctx.close()


@needs_pw
def test_a_start_moved_far_from_any_airfield_clears_the_base(browser):
    ctx = prepare_at_a(browser, example(browser))
    pr, rp = open_tool(ctx, 'rp')
    type_start(rp, pr, *FAR)
    said(rp, 'Plus de base de départ (CAESAR) : la route part loin d’un aérodrome')
    close(ctx, pr, rp)
    pg, fc = open_tool(ctx, 'fc')
    said(fc, 'CAESAR : plus de base, départ au sol ; sa route part loin d’un aérodrome')
    assert state(fc) == {'base': None, 'start': 'ground', 'stands': [None, None], 'mark': False}
    assert ctx.errs == []
    ctx.close()


@needs_pw
def test_a_start_moved_on_the_same_airfield_touches_nothing(browser):
    ctx = context(browser, example(browser))
    pr, rp = open_tool(ctx, 'rp')       # base « Aucune » (celle de l'exemple) : un choix, qu'un départ resté sur le même aérodrome ne défait pas
    type_start(rp, pr, *ll_of(rp, A_X + 500, A_Y))
    attendre(rp, "!!JSON.parse(localStorage.getItem('flight_set_v1')).flights[0].depFrom", 'le départ marqué')
    pr.wait_for_timeout(300)
    assert not any('Base de départ' in t or 'base de départ' in t for t in toasts(rp)), toasts(rp)
    close(ctx, pr, rp)
    pg, fc = open_tool(ctx, 'fc')
    s = state(fc)
    assert s['base'] is None and s['mark'] is False and s['stands'] == [None, None]
    assert 'depFrom' not in groups(fc)[0] and toasts(fc) == [] and ctx.errs == []
    ctx.close()


@needs_pw
def test_a_start_moved_from_the_datacard_generator_changes_the_base_too(browser):
    ctx = prepare_at_a(browser, example(browser))
    pd, dg = open_tool(ctx, 'dg')
    lat, lon = ll_of(dg, B_X, B_Y)
    dg.evaluate("() => { const bar = document.getElementById('tab-bar'), d = document.querySelector('#ed-sections > details.ed-section[data-section=\"nav\"]'); if (d) d.open = true; }")
    f = dg.locator('#editor [data-path="nav.0.coord"]')
    f.scroll_into_view_if_needed()
    f.fill(dg.evaluate("([la, lo]) => toMGRS(la, lo)", [lat, lon]))
    f.press('Tab')
    attendre(dg, "!!JSON.parse(localStorage.getItem('flight_set_v1')).flights[0].depFrom", 'le départ marqué par le Datacard Generator')
    assert not any('départ' in t for t in toasts(dg)), toasts(dg)
    close(ctx, pd, dg)
    pg, fc = open_tool(ctx, 'fc')
    said(fc, 'CAESAR : base de départ %s, comme sa route' % B_NAME)
    assert state(fc) == {'base': B_ID, 'start': 'parking', 'stands': [None, None], 'mark': False}
    assert ctx.errs == []
    ctx.close()


@needs_pw
def test_a_route_removed_from_the_group_takes_the_mark_with_it(browser):
    ctx = prepare_at_a(browser, example(browser))
    pr, rp = open_tool(ctx, 'rp')
    type_start(rp, pr, *ll_of(rp, B_X, B_Y))
    attendre(rp, "!!JSON.parse(localStorage.getItem('flight_set_v1')).flights[0].depFrom", 'le départ marqué')
    fc_id = groups(rp)[0]['fcId']
    rp.evaluate("() => document.getElementById('rs-assign').click()")
    box = rp.locator('#ga-list input[data-fc="%s"]' % fc_id)
    box.uncheck()
    rp.click('#ga-go')
    attendre(rp, "!JSON.parse(localStorage.getItem('flight_set_v1')).flights[0].routeLink", 'la route retirée du groupe')
    assert 'depFrom' not in groups(rp)[0]
    close(ctx, pr, rp)
    pg, fc = open_tool(ctx, 'fc')
    assert state(fc) == {'base': A_ID, 'start': 'parking', 'stands': STANDS, 'mark': False} and toasts(fc) == [] and ctx.errs == []
    ctx.close()


@needs_pw
def test_a_route_taken_over_and_a_followed_base_are_said_in_one_message(browser):
    ctx = context(browser, example(browser))
    pg, fc = open_tool(ctx, 'fc')
    choose_base(fc, A_ID)
    pr, rp = open_tool(ctx, 'rp')
    type_start(rp, pr, *ll_of(rp, B_X, B_Y))
    both = 'Route « STEPPE WIND M3 » reprise du Route Planner pour CAESAR. · CAESAR : base de départ %s, comme sa route' % B_NAME
    said(fc, both)
    assert toasts(fc) == [both], toasts(fc)
    assert state(fc)['base'] == B_ID and state(fc)['mark'] is False
    settled(fc, rp)
    assert toasts(fc) == [both] and ctx.errs == []
    ctx.close()


# ---------------------------------------------------------------------------------------------------- un travail d'avant qui se contredit, un groupe sans lien, le paquet
def disagreeing(br):
    """L'exemple où CAESAR a Paphos pour base alors que sa route part d'Akrotiri, sans marque : un travail d'avant"""
    keys = example(br)
    sheet = json.loads(keys['flight_set_v1'])
    sheet['flights'][0].update(base=B_ID, baseTh='Syria', start='parking')
    keys['flight_set_v1'] = compact(sheet)
    return keys


GAP = """() => { const g = document.querySelector('.fp-gap'), p = g.querySelector('p'), b = g.querySelector('button'), r = b.getBoundingClientRect(), q = p.getBoundingClientRect();
  return { shown: !g.hidden && b.offsetParent !== null, text: p.textContent, button: b.textContent, h: r.height, left: Math.min(r.left, q.left), right: Math.max(r.right, q.right), cut: b.scrollWidth - b.clientWidth,
    page: document.documentElement.scrollWidth, width: document.documentElement.clientWidth }; }"""


@needs_pw
def test_an_older_work_that_disagrees_is_left_as_it_is_flagged_and_fixed_by_the_button(browser):
    keys = disagreeing(browser)
    ctx = context(browser, keys)
    pg, fc = open_tool(ctx, 'fc')
    pg.wait_for_timeout(900)
    read = "(k) => localStorage.getItem(k)"
    assert [fc.evaluate(read, k) for k in ('flight_set_v1', 'route_set_v1')] == [keys['flight_set_v1'], keys['route_set_v1']]       # rien ne bouge à l'ouverture
    assert toasts(fc) == []
    gap = fc.evaluate(GAP)
    nm = fc.evaluate("([x, y]) => { const p = S.flights[0].route.points['1']; return fmtDist(Math.hypot(x - p.x, y - p.y) / 1000 / NAV_NM_KM) + ' ' + udLabel(); }", [B_X, B_Y])
    assert gap['shown'] and gap['text'] == 'La route part de AKROTIRI, à %s de la base.' % nm and gap['button'] == 'Poser le départ sur %s' % B_NAME and gap['h'] >= 44, gap
    fc.click('.fp-gap button')
    after = route_points(fc)
    assert metres(fc, after[0]['lat'], after[0]['lon'], B_X, B_Y) < 0.1 and after[0]['name'] == B_NAME
    attendre(fc, "document.querySelector('.fp-gap').hidden", "la ligne de l'écart partie")
    assert state(fc)['base'] == B_ID and state(fc)['mark'] is False and ctx.errs == []
    ctx.close()


@needs_pw
def test_on_a_phone_the_gap_line_and_its_button_do_not_overflow(browser):
    ctx = context(browser, disagreeing(browser), 390, 844, True)
    pg, fc = open_tool(ctx, 'fc')
    fc.locator('.fp-gap button').scroll_into_view_if_needed()
    gap = fc.evaluate(GAP)
    assert gap['shown'] and gap['h'] >= 44 and gap['left'] >= 0 and gap['right'] <= gap['width'] and gap['page'] <= gap['width'] and gap['cut'] <= 0, gap
    assert ctx.errs == []
    ctx.close()


@needs_pw
def test_an_unlinked_group_takes_the_base_on_its_own_copy(browser):
    keys = example(browser)
    sheet = json.loads(keys['flight_set_v1'])
    del sheet['flights'][0]['routeLink']
    sheet['flights'][0]['route']['points']['1'].update(airdromeId=A_ID, helipadId=7, linkUnit=7, type='TakeOff', action='From Runway')
    keys['flight_set_v1'] = compact(sheet)
    ctx = context(browser, keys)
    pg, fc = open_tool(ctx, 'fc')
    routes, before = fc.evaluate("() => localStorage.getItem('route_set_v1')"), groups(fc)[0]['route']['points']
    choose_base(fc, B_ID)
    fc.evaluate('() => commitNow()')
    pts = groups(fc)[0]['route']['points']
    want = dict(before['1'], x=B_X, y=B_Y, name=B_NAME, type='Turning Point', action='Turning Point')
    for k in ('airdromeId', 'helipadId', 'linkUnit'):
        del want[k]
    assert pts['1'] == want and {k: v for k, v in pts.items() if k != '1'} == {k: v for k, v in before.items() if k != '1'}
    assert fc.evaluate("() => localStorage.getItem('route_set_v1')") == routes and state(fc)['mark'] is False and ctx.errs == []
    ctx.close()


@needs_pw
def test_the_package_does_not_carry_the_mark(browser):
    ctx = context(browser, example(browser))
    pg, fc = open_tool(ctx, 'fc')
    pack = fc.evaluate("() => { S.flights[0].depFrom = { x: 1, y: 2 }; const p = JSON.stringify(buildPackage()); delete S.flights[0].depFrom; return p; }")
    assert 'CAESAR' in pack and 'depFrom' not in pack and ctx.errs == []
    ctx.close()
