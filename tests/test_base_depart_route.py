"""La base de départ d'un groupe et le premier point de sa route ne font qu'un.
Sans navigateur (node, sur le bloc des groupes) : la marque d'un départ qui a bougé (depFrom). Au navigateur (les fichiers construits du Flight Configurator, du Route Planner et du Datacard Generator,
un seul chromium, aucun réseau ; 1 280 × 900, 390 × 844 au doigt pour la ligne de l'écart, et le shell construit pour un Flight Configurator caché) : la route suit la base choisie, la base suit le départ déplacé, l'écart d'un travail d'avant est signalé.
L'exemple : le groupe CAESAR (Syrie) suit une route dont le premier point est sur Akrotiri. État et DOM seulement, jamais une capture."""
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT))
import banc_outil  # noqa: E402
from banc_attente import attendre, attendre_ecoute_storage, attendre_outil, attendre_rp, attendre_shell, exemple  # noqa: E402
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


@needs_node
def test_a_neighbour_takes_over_only_when_the_start_is_put_on_it():
    r = node("""
const o = { n: 'o', x: 0, y: 0 }, v = { n: 'v', x: 1700, y: 0 }, loin = { n: 'loin', x: 20000, y: 0 }, L = [o, v, loin];
const at = (x, from) => { const a = gsDepField(L, { x: x, y: 0 }, from); return a ? a.n : null; };
out({ same: at(100, o), far: at(1000, o), on: at(1200, o), edge: at(1199, o), gone: at(19000, o), none: at(1000, null), back: at(0, v), nowhere: at(9000, o), nowhere2: at(9000, null) });
""")
    assert r['same'] == 'o'
    assert r['far'] == 'o' and r['edge'] == 'o'                  # le voisin est plus proche, mais à plus de 500 m
    assert r['on'] == 'v' and r['back'] == 'o'                    # posé à 500 m au plus de l'autre
    assert r['gone'] == 'loin'                                    # l'aérodrome d'où il vient est à plus de 3 000 m
    assert r['none'] == 'v'                                      # sans aérodrome d'origine : le plus proche
    assert r['nowhere'] is None and r['nowhere2'] is None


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


# ---------------------------------------------------------------------------------------------------- dans le shell : un Flight Configurator caché
def shell(br):
    """La suite, l'exemple du Flight Leader posé, les messages notés dans chaque cadre"""
    ctx = br.new_context(viewport={'width': 1280, 'height': 900}, locale='fr-FR')
    ctx.add_init_script("(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', 'fr'); } catch (e) {} })();")
    ctx.add_init_script(SPY)
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg = ctx.new_page()
    ctx.errs = []
    pg.on('pageerror', lambda e: ctx.errs.append(str(e)[:200]))
    pg.goto(banc_outil.SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    exemple(pg, 'fl')
    return ctx, pg


def module(pg, tool):
    pg.evaluate("(t) => openModule(t)", tool)
    fr = attendre_rp(pg, 60000) if tool == 'rp' else attendre_outil(pg, tool, 60000)
    if tool == 'fc':
        attendre(fr, "typeof mpOnShow === 'function' && typeof S !== 'undefined'", 'le Flight Configurator prêt', delai=30000)
    return fr


def base_said(fc):
    return [t for t in toasts(fc) if 'base de départ' in t or 'plus de base' in t]


@needs_pw
def test_a_base_followed_while_the_flight_configurator_is_hidden_is_said_when_the_shell_shows_it_again(browser):
    for n in range(1, 11):       # un cadre sourd aux évènements storage (voir attendre_ecoute_storage) ne suivrait rien : contexte fermé, ouverture refaite
        ctx, pg = shell(browser)
        fc = module(pg, 'fc')
        if attendre_ecoute_storage(pg, fc):
            break
        ctx.close()
        warnings.warn('bench: Flight Configurator frame deaf to storage events, reopened (attempt %d of 10)' % n)
    else:
        raise AssertionError('le cadre du Flight Configurator est resté sourd aux évènements storage en 10 ouvertures')
    choose_base(fc, A_ID)

    def move(rp, x, y, base):
        type_start(rp, pg, *ll_of(rp, x, y))
        attendre(rp, "JSON.parse(localStorage.getItem('flight_set_v1')).flights[0].base === arg", 'la base suivie, le Flight Configurator caché', arg=base)

    def far(rp):
        type_start(rp, pg, *FAR)
        attendre(rp, "JSON.parse(localStorage.getItem('flight_set_v1')).flights[0].base === null", 'la base effacée, le Flight Configurator caché')

    rp = module(pg, 'rp')
    move(rp, B_X, B_Y, B_ID)       # l'écriture n'attend pas
    pg.wait_for_timeout(600)
    assert base_said(fc) == [], base_said(fc)       # rien dans un cadre que personne ne voit
    fc = module(pg, 'fc')
    said(fc, 'CAESAR : base de départ %s, comme sa route' % B_NAME)
    first = base_said(fc)
    assert len(first) == 1 and 'reprise du Route Planner' in first[0], first       # la reprise de la route suit le même chemin, dans le même message

    rp = module(pg, 'rp')       # partie et revenue à sa base : rien à dire de la base
    move(rp, A_X, A_Y, A_ID)
    move(rp, B_X, B_Y, B_ID)
    fc = module(pg, 'fc')
    pg.wait_for_timeout(600)
    assert base_said(fc) == first, base_said(fc)

    rp = module(pg, 'rp')       # deux changements : seul le dernier se dit
    move(rp, A_X, A_Y, A_ID)
    far(rp)
    fc = module(pg, 'fc')
    attendre(fc, "window.__toasts.some(t => t.indexOf('plus de base') >= 0)", 'la base effacée dite au retour')
    last = base_said(fc)[1:]
    assert len(last) == 1 and 'CAESAR : plus de base, départ au sol' in last[0] and A_NAME not in last[0], last

    rp = module(pg, 'rp')       # un groupe retiré entre-temps : rien
    move(rp, A_X, A_Y, A_ID)
    gone = groups(rp)[0]['fcId']
    rp.evaluate("(id) => gsRemoveFlight(id)", gone)
    attendre(fc, "S.flights.every(f => f.fcId !== arg)", 'le groupe retiré de l\'écran caché', arg=gone)
    fc = module(pg, 'fc')
    pg.wait_for_timeout(600)
    assert len(base_said(fc)) == 2 and ctx.errs == [], base_said(fc)
    ctx.close()


# ---------------------------------------------------------------------------------------------------- les vitesses déduites, une route qui ne s'écrit pas, les messages
# deux heures verrouillées à 30 minutes, la vitesse par défaut vide : la vitesse de la première branche se déduit de sa longueur
TIMES = """() => { S.groundSpeed = 0; S.points[0].t = '08:00:00'; S.points[0].tLock = true; delete S.points[1].gs; delete S.points[1].gsLock; S.points[1].t = '08:30:00'; S.points[1].tLock = true; persistState(); renderAll(); }"""


def timed(br):
    """L'exemple, la route aux deux heures. Rend le contexte, le Route Planner refermé"""
    ctx = context(br, example(br))
    pr, rp = open_tool(ctx, 'rp')
    rp.evaluate(TIMES)
    close(ctx, pr, rp)
    return ctx


@needs_pw
def test_the_speed_drawn_from_two_times_follows_a_base_picked_here_as_a_move_at_the_route_planner(browser):
    ctx = timed(browser)
    pg, fc = open_tool(ctx, 'fc')
    before = route_points(fc)
    assert before[1]['gsAuto'] is True
    choose_base(fc, B_ID)
    after = route_points(fc)
    assert after[1]['gsAuto'] is True and abs(after[1]['gs'] - before[1]['gs']) > 20
    assert [p.get('t') for p in after] == [p.get('t') for p in before] and after[2:] == before[2:]       # les heures et les autres points tels quels
    copy = groups(fc)[0]['route']['points']['2']['speed'] * 3.6
    package = fc.evaluate("() => buildPackage().flights[0].route.points['2'].speed * 3.6")
    assert round(copy) == after[1]['gs'] and round(package) == after[1]['gs'], (copy, package, after[1]['gs'])
    ctx.close()
    ctx = timed(browser)
    pr, rp = open_tool(ctx, 'rp')
    type_start(rp, pr, *ll_of(rp, B_X, B_Y))
    attendre(rp, 'S.points[1].gs !== arg', 'la vitesse refaite au Route Planner', arg=before[1]['gs'])
    assert abs(route_points(rp)[1]['gs'] - after[1]['gs']) <= 1 and ctx.errs == []
    ctx.close()


@needs_pw
@pytest.mark.parametrize('case', ['one-point', 'gone', 'other-theatre'])
def test_a_linked_route_that_cannot_take_the_start_leaves_it_to_the_copy_of_the_group(browser, case):
    keys = disagreeing(browser)
    routes = json.loads(keys['route_set_v1'])
    route = routes['routes'][0]
    if case == 'one-point':
        route['points'] = route['points'][:1]
    elif case == 'gone':
        route['rid'] = 'zzzzzzzzzzzz'
    else:
        route['theatre'] = 'Caucasus'
    keys['route_set_v1'] = compact(routes)
    st = json.loads(keys['route_state_v1'])
    st['points'] = route['points']
    keys['route_state_v1'] = compact(st)
    ctx = context(browser, keys)
    pg, fc = open_tool(ctx, 'fc')
    linked, kept = groups(fc)[0]['routeLink'], fc.evaluate("() => localStorage.getItem('route_set_v1')")
    fc.click('.fp-gap button')
    attendre(fc, "document.querySelector('.fp-gap').hidden", "la ligne de l'écart partie")
    g = groups(fc)[0]
    p1 = g['route']['points']['1']
    assert (p1['x'], p1['y'], p1['name']) == (B_X, B_Y, B_NAME) and g['routeLink'] == linked and g['base'] == B_ID
    assert fc.evaluate("() => localStorage.getItem('route_set_v1')") == kept and ctx.errs == []
    ctx.close()


BOTH = """(arg) => { const e = document.getElementById('toast'); return !!e && e.classList.contains('show') && arg.every(t => e.textContent.indexOf(t) >= 0) && !!e.querySelector('button.toast-action'); }"""


@needs_pw
def test_the_departure_message_and_the_restore_of_an_opened_route_set_are_both_read(browser):
    ctx = context(browser, example(browser))
    pr, rp = open_tool(ctx, 'rp')
    before = rp.evaluate("() => [S.points[0].lat, S.points[0].lon]")
    rp.evaluate("([la, lo]) => { const set = JSON.parse(localStorage.getItem('route_set_v1')); set.routes[0].points[0].lat = la; set.routes[0].points[0].lon = lo; openRouteSet(set); }", list(ll_of(rp, B_X, B_Y)))
    attendre(rp, BOTH, 'le message de départ et « Restaurer » ensemble', arg=['Route importée', 'Base de départ : %s (CAESAR)' % B_NAME], lu="(document.getElementById('toast') || {}).textContent")
    pr.wait_for_timeout(600)
    assert rp.evaluate(BOTH, ['Route importée', 'Base de départ : %s (CAESAR)' % B_NAME])
    rp.click('#toast button.toast-action')
    attendre(rp, "S.points[0].lat === arg[0] && S.points[0].lon === arg[1]", 'la route d\'avant rendue', arg=before)
    assert ctx.errs == []
    ctx.close()


# le stockage refuse la fiche, dans les cadres des outils
FULL = """(() => { const set = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (window.frameElement && k === 'flight_set_v1' && this.getItem('__full')) throw new DOMException('full', 'QuotaExceededError'); return set.call(this, k, v); }; })();"""


@needs_pw
def test_when_the_sheet_cannot_be_written_the_failure_message_stands_alone(browser):
    keys = disagreeing(browser)
    sheet = json.loads(keys['flight_set_v1'])
    f = sheet['flights'][0]
    f.update(base=A_ID, depFrom={'x': A_X, 'y': A_Y})       # un départ marqué, à Paphos : le FC le suivrait
    f['route']['points']['1'].update(x=B_X, y=B_Y)
    del f['routeLink']
    keys['flight_set_v1'] = compact(sheet)
    keys['__full'] = '1'
    ctx = context(browser, keys)
    ctx.add_init_script(FULL)
    pg, fc = open_tool(ctx, 'fc')
    pg.wait_for_timeout(900)
    assert toasts(fc) and toasts(fc)[-1].startswith('⚠ Stockage du navigateur plein'), toasts(fc)
    assert base_said(fc) == [] and ctx.errs == []
    ctx.close()


@needs_pw
def test_the_route_planner_does_not_name_an_airfield_without_a_stand(browser):
    ctx = context(browser, example(browser))
    pr, rp = open_tool(ctx, 'rp')
    got = rp.evaluate("""() => { const th = S.theatre; S.theatre = 'Nevada';
      const at = n => { const a = airfieldsOf('Nevada').filter(x => x[0] === n)[0], f = gsAirfield(depFields(), llToDcs('Nevada', a[1], a[2])); return f ? f.name : ''; };
      const out = [at('Mina'), at('Nellis')]; S.theatre = th; return out; }""")
    assert got == ['', 'Nellis'] and ctx.errs == [], got
    ctx.close()


@needs_pw
def test_a_group_created_in_the_window_of_the_route_takes_the_base_of_its_start(browser):
    ctx = context(browser, example(browser))
    pr, rp = open_tool(ctx, 'rp')
    rp.evaluate("() => document.getElementById('rs-assign').click()")
    rp.locator('#ga-new-name').fill('NOUVEAU')
    rp.click('#ga-go')
    want = 'Base de départ : %s (NOUVEAU)' % A_NAME
    said(rp, want)
    assert any(want in t and 'Groupes de la route mis à jour' in t for t in toasts(rp)), toasts(rp)
    new = [g for g in groups(rp) if g['name'] == 'NOUVEAU'][0]
    assert 'depFrom' in new and new['depFrom'] is None
    close(ctx, pr, rp)
    pg, fc = open_tool(ctx, 'fc')
    said(fc, 'NOUVEAU : base de départ %s, comme sa route' % A_NAME)
    got = {g['name']: (g.get('base'), 'depFrom' in g) for g in groups(fc)}
    assert got['NOUVEAU'] == (A_ID, False) and got['CAESAR'][0] is None and ctx.errs == []
    ctx.close()


# ---------------------------------------------------------------------------------------------------- ce qui retire la marque, ce qui la fait attendre
@needs_pw
def test_the_mark_leaves_with_the_route_removed_and_with_an_import(browser):
    ctx = context(browser, example(browser))
    pg, fc = open_tool(ctx, 'fc')
    got = fc.evaluate("""([a, b]) => {
      const mark = () => ({ x: 1, y: 2 }), out = {};
      let t = { base: a, baseTh: 'Syria', units: [], depFrom: mark() };
      impCarryDeparture(t, { flight: { base: b, baseTh: 'Syria', start: 'parking' }, units: [] }); out.base = 'depFrom' in t;
      t = { base: a, baseTh: 'Syria', units: [], depFrom: mark() };
      impCarryDeparture(t, { flight: { start: 'ground' }, units: [] }); out.ground = 'depFrom' in t;
      const g = { fcId: 'x', name: 'CAESAR', coalition: 'red', units: [], depFrom: mark() };
      fpCarryDepartures([g], { theatre: 'Syria', rows: [{ managed: true, name: 'CAESAR', coalition: 'red', units: [] }] }, { flights: [{ groupName: 'CAESAR', departure: { airdromeId: b, start: 'parking' } }] });
      out.pack = 'depFrom' in g;
      gsPutFlight(Object.assign(gsRead().flights[0], { depFrom: mark() }));
      impWrite({ theatre: 'Syria', what: 'work', kind: 'file' }, [{ kind: 'file', name: 'CAESAR', coalition: 'red', managed: false, chk: { route: true }, points: { '1': { x: 5, y: 5 } }, units: [], flight: {} }], '');
      out.route = ['depFrom' in gsRead().flights[0], gsRead().flights[0].route.points['1'].x];
      gsPull();
      S.flights[0].depFrom = mark(); ACTIONS['route-remove']();
      out.removed = ['depFrom' in S.flights[0], 'depFrom' in gsRead().flights[0], !!gsRead().flights[0].route];
      return out; }""", [A_ID, B_ID])
    assert got == {'base': False, 'ground': False, 'pack': False, 'route': [False, 5], 'removed': [False, False, False]}, got
    assert ctx.errs == []
    ctx.close()


@needs_pw
@pytest.mark.parametrize('answer', ['tc-back', 'tc-keep'])
def test_the_mark_waits_under_the_theatre_banner(browser, answer):
    ctx = prepare_at_a(browser, example(browser))
    pr, rp = open_tool(ctx, 'rp')
    type_start(rp, pr, *ll_of(rp, B_X, B_Y))
    attendre(rp, "!!JSON.parse(localStorage.getItem('flight_set_v1')).flights[0].depFrom", 'le départ marqué')
    close(ctx, pr, rp)
    ctx.anchor.evaluate("() => localStorage.setItem('mp_theatre_v1', JSON.stringify({ theatre: 'Caucasus' }))")
    pg, fc = open_tool(ctx, 'fc')
    pg.wait_for_timeout(600)
    g = groups(fc)[0]
    assert g['base'] == A_ID and g['depFrom'] and base_said(fc) == []       # la marque attend
    fc.click('[data-act="%s"]' % answer)
    if answer == 'tc-back':
        said(fc, 'CAESAR : base de départ %s, comme sa route' % B_NAME)
        assert state(fc) == {'base': B_ID, 'start': 'parking', 'stands': [None, None], 'mark': False}
    else:
        attendre(fc, "!JSON.parse(localStorage.getItem('flight_set_v1')).flights[0].route", 'la route retirée')
    assert 'depFrom' not in groups(fc)[0] and ctx.errs == []
    ctx.close()


@needs_pw
def test_a_start_moved_on_the_same_airfield_keeps_the_base_and_the_stands(browser):
    ctx = prepare_at_a(browser, example(browser))
    pr, rp = open_tool(ctx, 'rp')
    type_start(rp, pr, *ll_of(rp, A_X + 500, A_Y))
    attendre(rp, "!!JSON.parse(localStorage.getItem('flight_set_v1')).flights[0].depFrom", 'le départ marqué')
    close(ctx, pr, rp)
    pg, fc = open_tool(ctx, 'fc')
    assert state(fc) == {'base': A_ID, 'start': 'parking', 'stands': STANDS, 'mark': False} and toasts(fc) == [] and ctx.errs == []
    ctx.close()


# ---------------------------------------------------------------------------------------------------- les aérodromes voisins
BY_NAME = {b[1]: b for b in PARKINGS.values()}
H, M = BY_NAME['Herzliya'], BY_NAME['HMed20']       # à 1 709 m l'un de l'autre


@needs_pw
@pytest.mark.parametrize('choice', ['base', 'none'])
def test_a_start_moved_towards_a_neighbouring_field_keeps_its_base_until_it_is_put_on_it(browser, choice):
    ctx = context(browser, example(browser))
    pg, fc = open_tool(ctx, 'fc')
    choose_base(fc, H[0])
    stands = [p[0] for p in H[4][:2]]
    fc.evaluate("(st) => { S.flights[0].units.forEach((u, k) => { u.stand = st[k]; }); refreshAll(); commitNow(); }", stands)
    if choice == 'none':
        choose_base(fc, '')
        fc.evaluate('() => commitNow()')
    close(ctx, pg, fc)
    kept = {'base': H[0], 'start': 'parking', 'stands': stands, 'mark': False} if choice == 'base' else {'base': None, 'start': 'air', 'stands': [None, None], 'mark': False}
    part = 1000 / math.hypot(M[2] - H[2], M[3] - H[3])       # à 1 000 m de Herzliya vers HMed20 : HMed20 est plus proche, à 709 m
    pr, rp = open_tool(ctx, 'rp')
    type_start(rp, pr, *ll_of(rp, H[2] + (M[2] - H[2]) * part, H[3] + (M[3] - H[3]) * part))
    attendre(rp, "!!JSON.parse(localStorage.getItem('flight_set_v1')).flights[0].depFrom", 'le départ marqué')
    pr.wait_for_timeout(300)
    assert not any('ase de départ' in t for t in toasts(rp)), toasts(rp)
    close(ctx, pr, rp)
    pg, fc = open_tool(ctx, 'fc')
    assert state(fc) == kept and toasts(fc) == [], (state(fc), toasts(fc))
    if choice == 'base':       # posé sur HMed20 : sa base devient HMed20
        close(ctx, pg, fc)
        pr, rp = open_tool(ctx, 'rp')
        type_start(rp, pr, *ll_of(rp, M[2], M[3]))
        attendre(rp, "!!JSON.parse(localStorage.getItem('flight_set_v1')).flights[0].depFrom", 'le départ marqué')
        close(ctx, pr, rp)
        pg, fc = open_tool(ctx, 'fc')
        said(fc, 'CAESAR : base de départ HMed20, comme sa route')
        assert state(fc)['base'] == M[0]
    assert ctx.errs == []
    ctx.close()


@needs_pw
def test_a_start_put_on_the_neighbouring_field_is_announced_at_the_route_planner(browser):
    ctx = context(browser, example(browser))
    pg, fc = open_tool(ctx, 'fc')
    choose_base(fc, H[0])
    close(ctx, pg, fc)
    pr, rp = open_tool(ctx, 'rp')
    type_start(rp, pr, *ll_of(rp, M[2], M[3]))
    said(rp, 'Base de départ : HMed20 (CAESAR)')
    assert ctx.errs == []
    ctx.close()
