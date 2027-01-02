"""Un nom ou une heure de la carte du Route Planner se lit comme celui de son point ou de sa référence, pas d'un autre.
Au navigateur (le shell construit, chromium, aucun réseau). La mesure est la sienne, lue à l'écran : elle n'appelle aucune fonction de la pose.
Un texte est compté ambigu quand son bloc est à moins de 12 px du bord d'un autre repère et que ce repère est aussi près ou plus près que le sien ; un repère à moins de
16 px du sien ne compte pas (les deux sont au même endroit). Deux textes se couvrent quand leurs rectangles se croisent de plus de 1 px."""
import math
import random
import statistics

import pytest

from banc_attente import attendre, attendre_mise_en_page, attendre_rp, cadre_export
from test_rp_etiquettes_pose import LEADS, MODES, OWNED, PLACES, browser, mode, needs_pw, open_rp, same_places, zoom  # noqa: F401

# les repères à l'écran et leurs textes ; rend le nombre de textes, les ambigus et le nombre de paires de textes qui se couvrent
MEASURE = """() => {
  const rc = e => e.getBoundingClientRect(), marks = [];
  const add = (icon, dot, texts) => { const d = icon.querySelector(dot), r = rc(d); marks.push({ id: d.textContent, x: (r.left + r.right) / 2, y: (r.top + r.bottom) / 2, t: texts.map(s => icon.querySelector(s)) }); };
  document.querySelectorAll('#map .wp-icon').forEach(e => add(e, '.wp-dot', ['.wp-name', '.wp-time']));
  document.querySelectorAll('#map .rf-icon').forEach(e => add(e, '.rf-dot', ['.wp-name']));
  const gap = (r, m) => Math.hypot(Math.max(r.left - m.x, 0, m.x - r.right), Math.max(r.top - m.y, 0, m.y - r.bottom)) - 15;
  const out = { n: 0, bad: [], cov: 0 }, blocks = [];
  marks.forEach(m => {
    const R = m.t.map(rc).filter(r => r.width > 0);
    if (!R.length) return;
    const u = { left: Math.min(...R.map(r => r.left)), right: Math.max(...R.map(r => r.right)), top: Math.min(...R.map(r => r.top)), bottom: Math.max(...R.map(r => r.bottom)) };
    out.n++;
    const others = marks.filter(o => o !== m && Math.hypot(o.x - m.x, o.y - m.y) >= 16);
    const near = Math.min(...others.map(o => gap(u, o)));
    if (near < 12 && near <= gap(u, m)) out.bad.push([m.id, others.find(o => gap(u, o) === near).id]);
    blocks.push(u);
  });
  blocks.forEach((a, i) => blocks.slice(i + 1).forEach(b => { if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1) out.cov++; }));
  return out;
}"""
NAMES = ['AKROTIRI', 'IP NORD', 'WP', 'POLIS', 'HOLDING EST', 'TGT', 'FARP LIMA', 'EGRESS', 'KARAVOSTASI', 'PONT', 'ENTRÉE', 'SORTIE']
SET = """([P, R]) => { S.points = P.map(([n, a, o], i) => Object.assign({}, JSON.parse(JSON.stringify(newPointFrom(S.points[0], a, o, i))), { name: n, lat: a, lon: o }));
  S.refs = R.map(([n, a, o]) => ({ name: n, lat: a, lon: o })); sel = selR = -1; afterEdit(true); }"""
FIT = "() => map.fitBounds(S.points.map(p => [p.lat, p.lon]), { padding: [40, 40], animate: false })"


def route(seed, n, step=0.12):
    """Une route de n points en marche au hasard et 4 références autour d'elle : la même à chaque fois pour une graine."""
    r = random.Random(seed)
    lat, lon, heading, points = 35, 33, r.uniform(0, 360), []
    for i in range(n):
        points.append([r.choice(NAMES) + (' %d' % i if r.random() < .6 else ''), lat, lon])
        heading += r.uniform(-50, 50)
        d = step * r.uniform(.6, 1.4)
        lat += d * math.cos(math.radians(heading))
        lon += d * math.sin(math.radians(heading)) / math.cos(math.radians(lat))
    refs = [[r.choice(['TGT', 'SA-9', 'PONT', 'VILLE', 'CIBLE PRINCIPALE']) + ' %d' % k,
             points[r.randrange(n)][1] + r.uniform(-step, step) * .7, points[r.randrange(n)][2] + r.uniform(-step, step) * .7] for k in range(4)]
    return [points, refs]


def show(fr, data):
    fr.evaluate(SET, data)
    fr.evaluate(FIT)
    attendre_mise_en_page(fr)


# ---------- 1 · la route d'exemple ----------

@needs_pw
@pytest.mark.parametrize('w,h,touch,most', [pytest.param(390, 844, True, 1, id='phone'), pytest.param(667, 375, True, 2, id='landscape'), pytest.param(1366, 800, False, 1, id='desktop')])
def test_the_example_route_reads_each_text_with_its_own_mark(browser, w, h, touch, most):
    pg, fr = open_rp(browser, w, h, touch)
    z, c = fr.evaluate("() => map.getZoom()"), fr.evaluate("() => [map.getCenter().lat, map.getCenter().lng]")
    bad = []
    for m in MODES:
        mode(fr, m)
        for dz in (0, 1, 2):
            fr.evaluate("([c, z]) => map.setView(c, z, { animate: false })", [c, z + dz])
            attendre_mise_en_page(fr)
            got = fr.evaluate(MEASURE)
            assert got['n'] == 6 + 3 and got['cov'] == 0, (m, dz, got)
            bad += [(m, dz, b) for b in got['bad']]
    assert len(bad) <= most, bad
    assert pg.errs == []


# ---------- 2 · des routes denses ----------

# par écran et nombre de points, sur 12 routes (6 graines, boîtes « Minimale » puis « Complète ») : au plus tant de textes ambigus, au plus tant de paires qui se couvrent
@needs_pw
@pytest.mark.parametrize('w,h,touch,n,most_bad,most_cov', [
    pytest.param(390, 844, True, 8, 4, 1, id='phone-8'), pytest.param(390, 844, True, 12, 4, 6, id='phone-12'),
    pytest.param(1366, 800, False, 8, 5, 2, id='desktop-8'), pytest.param(1366, 800, False, 12, 20, 8, id='desktop-12')])
def test_dense_routes_stay_under_the_ceilings(browser, w, h, touch, n, most_bad, most_cov):
    pg, fr = open_rp(browser, w, h, touch)
    bad, cov = [], 0
    for m in ('min', 'full'):
        mode(fr, m)
        for seed in range(6):
            show(fr, route(seed, n))
            got = fr.evaluate(MEASURE)
            assert got['n'] == n + 4, got
            bad += [(m, seed, b) for b in got['bad']]
            cov += got['cov']
    assert len(bad) <= most_bad and cov <= most_cov, (len(bad), cov, bad)
    assert pg.errs == []


# ---------- 3 · deux points au même endroit ----------

# l'écart entre le bord du disque d'un point et son bloc
OWN_GAPS = """() => [...document.querySelectorAll('#map .wp-icon')].map(e => { const d = e.querySelector('.wp-dot').getBoundingClientRect(), r = e.querySelector('.wp-lbl').getBoundingClientRect();
  const x = (d.left + d.right) / 2, y = (d.top + d.bottom) / 2; return Math.hypot(Math.max(r.left - x, 0, x - r.right), Math.max(r.top - y, 0, y - r.bottom)) - 15; })"""


@needs_pw
@pytest.mark.parametrize('w,h,touch', [pytest.param(390, 844, True, id='phone'), pytest.param(1366, 800, False, id='desktop')])
def test_two_points_at_one_place_keep_their_names_close_and_apart(browser, w, h, touch):
    pg, fr = open_rp(browser, w, h, touch)
    mode(fr, 'min')
    show(fr, [[['ALPHA', 35.0, 33.0], ['BRAVO', 35.3, 33.3], ['CHARLIE', 35.3, 33.3]], []])
    got = fr.evaluate(MEASURE)
    assert got['n'] == 3 and got['cov'] == 0 and got['bad'] == [], got
    # ils ne se gênent pas l'un l'autre : leurs blocs restent contre leur disque, sans trait de rappel
    assert max(fr.evaluate(OWN_GAPS)) < 12 and fr.evaluate(LEADS) == 0, fr.evaluate(OWN_GAPS)
    assert pg.errs == []


# ---------- 4 · déplacer la carte, zoomer et revenir ----------

@needs_pw
@pytest.mark.parametrize('w,h,touch', [pytest.param(390, 844, True, id='phone'), pytest.param(1366, 800, False, id='desktop')])
def test_a_pan_and_a_zoom_round_trip_give_the_same_places(browser, w, h, touch):
    pg, fr = open_rp(browser, w, h, touch)
    mode(fr, 'min')
    for seed, n in ((0, 12), (2, 22)):
        show(fr, route(seed, n))
        before = fr.evaluate(PLACES)
        for dx, dy in ((97, 0), (-41, 63)):
            fr.evaluate("([x, y]) => map.panBy([x, y], { animate: false })", [dx, dy])
            fr.evaluate("() => placeNoneLabels()")        # le calcul refait sur la carte déplacée, pas seulement les places gardées
            attendre_mise_en_page(fr)
            same_places(before, fr.evaluate(PLACES))
        for dz in (1, -1):
            zoom(fr, dz)
        same_places(before, fr.evaluate(PLACES))
    assert pg.errs == []


# ---------- 5 · l'image du briefing ----------

@needs_pw
def test_the_briefing_image_carries_the_screen_places_of_a_dense_route(browser):
    pg, fr = open_rp(browser, 1366, 800, False)
    mode(fr, 'min')
    show(fr, route(2, 12))
    screen, leads = fr.evaluate(PLACES), fr.evaluate(LEADS)
    assert leads >= 1
    fr.evaluate("""() => { window.__shot = null; window.html2canvas = function () {
        window.__shot = { places: (%s)(), plain: TMX.plain };
        const c = document.createElement('canvas'); c.width = 30; c.height = 20; return Promise.resolve(c); }; }""" % PLACES)
    cadre_export(fr, True)
    framed = fr.evaluate(PLACES)
    fr.evaluate('() => { expGo(); }')
    attendre(fr, 'window.__shot !== null && EXP.busy === false', "l'image prise et l'export terminé")
    shot = fr.evaluate('() => window.__shot')
    assert shot['plain'] is True
    same_places(framed, shot['places'])
    pg.evaluate("() => MP_OPEN_MODULE('rp')")
    fr = attendre_rp(pg)
    attendre_mise_en_page(fr)
    same_places(screen, fr.evaluate(PLACES))
    assert fr.evaluate(LEADS) == fr.evaluate(OWNED) == leads
    assert pg.errs == []


# ---------- 6 · le temps de la pose ----------

@needs_pw
def test_placing_the_names_of_22_points_and_4_references_stays_quick(browser):
    pg, fr = open_rp(browser, 390, 844, True)
    mode(fr, 'min')
    times = []
    for seed in range(6):
        show(fr, route(seed, 22))
        times += fr.evaluate("() => Array.from({ length: 5 }, () => { const t = performance.now(); placeNoneLabels(); return performance.now() - t; })")
    assert statistics.median(times) < 15, sorted(times)
    assert pg.errs == []
