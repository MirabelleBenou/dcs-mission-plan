"""Les étiquettes de la carte du Route Planner en mode « Aucune » (boîtes de branche), et le garde des deux autres modes.
Au navigateur (le shell construit, chromium, aucun réseau ; 1 280 × 800 à la souris, 390 × 844 au doigt). Les contrôles passent par le DOM, jamais par une capture.
Le garde : en « Complète » et en « Minimale », le panneau des boîtes de branche et les icônes des points sont, à l'octet, ceux du commit de base ; leur référence est
tests/data/etiquettes_base.json, produite une fois par ce test au commit de base (MP_ETIQUETTES_BASE=ecrire) et jamais régénérée ensuite."""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_mise_en_page, attendre_rp, attendre_shell, exemple  # noqa: E402

from _navigateur import CHROMIUM
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
SEED = "(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', 'fr'); } catch (e) {} })();"
BASE = Path(__file__).resolve().parent / 'data' / 'etiquettes_base.json'


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


def shell(br, w, h, touch=False):
    kw = dict(has_touch=True, is_mobile=True) if touch else {}
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale='fr-FR', **kw)
    ctx.add_init_script(SEED)
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    for g in ('mc', 'fl'):
        exemple(pg, g)
    pg.add_style_tag(content='.toast, #toast, [class*="toast"] { display: none !important; }')
    return pg


def open_rp(pg):
    pg.evaluate("() => MP_OPEN_MODULE('rp')")
    fr = attendre_rp(pg)
    attendre_mise_en_page(fr)
    fr.add_style_tag(content='.toast, #toast, [class*="toast"] { display: none !important; }')
    return fr


def mode(fr, m):
    """Le réglage « Boîtes de branche » à `m`, la route redessinée, la carte au repos."""
    fr.evaluate("(m) => { S.legBoxes = m; persistState(); drawRoute(); }", m)
    attendre_mise_en_page(fr)


PRISE = """() => ({ legboxes: map.getPane('legboxes').outerHTML, points: [...document.querySelectorAll('.wp-icon')].map(e => e.outerHTML) })"""


@needs_pw
def test_guard_full_and_minimal_leg_boxes_and_waypoint_icons_are_the_base_ones(browser):
    pg = shell(browser, 1280, 800)
    fr = open_rp(pg)
    got = {}
    for m in ('full', 'min'):
        mode(fr, m)
        got[m] = fr.evaluate(PRISE)
        assert len(got[m]['points']) >= 2 and got[m]['legboxes'].count('lb-icon') >= 1
    if os.environ.get('MP_ETIQUETTES_BASE') == 'ecrire':
        BASE.write_text(json.dumps(got, ensure_ascii=False, indent=1, sort_keys=True), encoding='utf-8')
    ref = json.loads(BASE.read_text(encoding='utf-8'))
    assert got == ref
    assert pg.errs == []


def test_guard_full_and_minimal_come_back_to_the_base_after_a_visit_to_none(browser):
    pg = shell(browser, 1280, 800)
    fr = open_rp(pg)
    ref = json.loads(BASE.read_text(encoding='utf-8'))
    mode(fr, 'none')
    assert fr.evaluate("() => document.querySelectorAll('.wp-lbl').length") == len(ref['full']['points'])
    for m in ('full', 'min'):
        mode(fr, m)
        assert fr.evaluate(PRISE) == ref[m]
        assert fr.evaluate("() => [document.querySelectorAll('.wp-lbl').length, document.querySelectorAll('path.rp-lead').length]") == [0, 0]
    assert pg.errs == []


# ------------------------------------------------------------------------------------------------ « Aucune » : la pose
# Les recouvrements, en pixels de la carte : pour chaque bloc de point, ce qu'il recouvre (hors marge : l'intersection stricte)
OVER = """() => {
  const base = map.getContainer().getBoundingClientRect();
  const rc = e => { const b = e.getBoundingClientRect(); return { l: b.left - base.left, t: b.top - base.top, r: b.right - base.left, b: b.bottom - base.top }; };
  const hit = (a, b) => a.l < b.r && a.r > b.l && a.t < b.b && a.b > b.t;
  const blocks = [...document.querySelectorAll('.wp-lbl')].map(rc);
  const legs = [...document.querySelectorAll('.leg-label, .amb-solo')].map(rc);
  const px = S.points.map(p => map.latLngToContainerPoint([p.lat, p.lon]));
  const dots = px.map(q => ({ l: q.x - 15, t: q.y - 15, r: q.x + 15, b: q.y + 15 }));
  const refs = []; refGroup.eachLayer(m => m.getElement().querySelectorAll('.rf-dot, .wp-name').forEach(e => refs.push(rc(e))));
  const onRoute = r => { for (let i = 1; i < px.length; i++) { const a = px[i - 1], b = px[i], n = Math.max(1, Math.ceil(Math.hypot(b.x - a.x, b.y - a.y)));
      for (let s = 0; s <= n; s++) { const x = a.x + (b.x - a.x) * s / n, y = a.y + (b.y - a.y) * s / n; if (x > r.l - 4 && x < r.r + 4 && y > r.t - 4 && y < r.b + 4) return true; } } return false; };
  const out = { blocks: [], legs: [] };
  blocks.forEach((r, i) => {
    const o = [];
    blocks.forEach((s, j) => { if (j !== i && hit(r, s)) o.push('bloc ' + j); });
    legs.forEach((s, j) => { if (hit(r, s)) o.push('cap ' + j); });
    dots.forEach((s, j) => { if (hit(r, s)) o.push('point ' + j); });
    refs.forEach((s, j) => { if (hit(r, s)) o.push('ref ' + j); });
    if (onRoute(r)) o.push('tracé');
    out.blocks.push(o);
  });
  legs.forEach((r, i) => {
    const o = [];
    legs.forEach((s, j) => { if (j !== i && hit(r, s)) o.push('cap ' + j); });
    dots.forEach((s, j) => { if (hit(r, s)) o.push('point ' + j); });
    if (onRoute(r)) o.push('tracé');
    out.legs.push(o);
  });
  return out;
}"""
# Les blocs qui en recouvrent un autre alors qu'une des seize places aurait été libre (les autres blocs, les repères et le tracé, tels qu'ils sont posés)
UNJUSTIFIED = """() => {
  const base = map.getContainer().getBoundingClientRect(), lbls = [...document.querySelectorAll('.wp-lbl')];
  const rc = e => { const b = e.getBoundingClientRect(); return { l: b.left - base.left, t: b.top - base.top, r: b.right - base.left, b: b.bottom - base.top }; };
  const rects = lbls.map(rc), bad = [];
  rects.forEach((r, i) => {
    const O = nlObstacles(true); rects.forEach((s, j) => { if (j !== i) O.rects.push(s); });
    const c = map.latLngToContainerPoint([S.points[i].lat, S.points[i].lon]), w = r.r - r.l, h = r.b - r.t;
    const cands = nlSpots(c.x, c.y, w, h, NL_GAPS[0]).concat(nlSpots(c.x, c.y, w, h, NL_GAPS[1]));
    const over = nlArea(r, O) > 0;
    if (over && cands.some(q => nlArea(q, O) === 0)) bad.push(i);
  });
  return bad;
}"""
RECTS = """() => [...document.querySelectorAll('.wp-lbl')].map(e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.width, b.height]; })"""


@needs_pw
def test_none_the_blocks_sit_clear_of_the_route_each_other_the_labels_the_points_and_the_references(browser):
    pg = shell(browser, 1280, 800)
    fr = open_rp(pg)
    # une référence là où le bloc d'un point se poserait d'abord : il va ailleurs
    fr.evaluate("""() => { const q = map.latLngToContainerPoint([S.points[1].lat, S.points[1].lon]); const ll = map.containerPointToLatLng([q.x + 60, q.y + 8]);
      S.refs.push({ name: 'REFERENCE', lat: ll.lat, lon: ll.lng, alt: 0 }); drawRefs(); }""")
    mode(fr, 'none')
    names = fr.evaluate("() => [...document.querySelectorAll('.wp-lbl')].map(e => [e.children[0].className, e.children[1].className.split(' ')[0], e.children[0].textContent])")
    assert len(names) == 6 and all(n[0] == 'wp-name' and n[1] == 'wp-time' for n in names)            # le nom au-dessus de l'heure, d'un seul tenant
    assert fr.evaluate("() => document.querySelectorAll('.leg-label').length") >= 1
    r = fr.evaluate(OVER)
    assert r['blocks'] == [[]] * 6, r                                                                  # les deux POLIS (premier et dernier points, au même endroit) compris
    assert r['legs'] == [[]] * len(r['legs']), r
    pts = fr.evaluate("() => S.points.map(p => p.name)")
    assert pts[2] == pts[5] == 'POLIS' and fr.evaluate("() => { const a = S.points[2], b = S.points[5]; return a.lat === b.lat && a.lon === b.lon; }")
    assert pg.errs == []


@needs_pw
def test_none_a_threat_circle_through_the_usual_place_is_avoided(browser):
    pg = shell(browser, 1280, 800)
    fr = open_rp(pg)
    mode(fr, 'none')
    r = fr.evaluate("""() => { const p = S.points[0], c = map.latLngToContainerPoint([p.lat, p.lon]), e = map.containerPointToLatLng([c.x + 40, c.y]);
      const rad = map.distance([p.lat, p.lon], e);       /* un cercle de 40 px de rayon : il coupe la place d'aujourd'hui (à droite) */
      L.circle([p.lat, p.lon], { pane: 'threats', radius: rad, interactive: false, fill: false, color: '#c0392b', className: 'thr-circle' }).addTo(THR.circ);
      placeNoneLabels();
      const base = map.getContainer().getBoundingClientRect(), b = document.querySelectorAll('.wp-lbl')[0].getBoundingClientRect();
      const l = b.left - base.left, t = b.top - base.top, rr = b.right - base.left, bb = b.bottom - base.top;
      const near = Math.hypot(Math.max(l - c.x, 0, c.x - rr), Math.max(t - c.y, 0, c.y - bb)), far = Math.hypot(Math.max(Math.abs(l - c.x), Math.abs(rr - c.x)), Math.max(Math.abs(t - c.y), Math.abs(bb - c.y)));
      return [near, far]; }""")
    assert not (r[0] <= 40 + 1 and r[1] >= 40 - 1), r                                                  # le bloc ne coupe pas le cercle
    assert fr.evaluate(UNJUSTIFIED) == []
    assert pg.errs == []


@needs_pw
def test_none_a_long_name_is_cut_at_16_characters_and_whole_in_the_tooltip_the_other_modes_keep_it(browser):
    pg = shell(browser, 1280, 800)
    fr = open_rp(pg)
    long = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    fr.evaluate("(n) => { S.points[1].name = n; S.points[3].name = 'ABCDEFGHIJKLMNOP'; S.points[4].name = 'ABCDEFGHIJKLMNOPQ'; drawRoute(); }", long)
    mode(fr, 'none')
    got = fr.evaluate("() => [1, 3, 4].map(k => { const l = document.querySelectorAll('.wp-lbl')[k]; return [l.querySelector('.wp-name').textContent, l.getAttribute('title')]; })")
    assert got == [['ABCDEFGHIJKLMNO\u2026', long], ['ABCDEFGHIJKLMNOP', None], ['ABCDEFGHIJKLMNO\u2026', 'ABCDEFGHIJKLMNOPQ']], got
    assert fr.evaluate("() => LBL_MAX_CHARS") == 16
    for m in ('min', 'full'):
        mode(fr, m)
        assert fr.evaluate("() => [...document.querySelectorAll('.wp-icon .wp-name')][1].textContent") == long
    assert pg.errs == []


@needs_pw
def test_none_a_block_at_the_second_ring_has_its_leader_line(browser):
    pg = shell(browser, 1280, 800)
    fr = open_rp(pg)
    # dix points au même endroit : les huit places proches ne suffisent pas, les suivants vont au second anneau
    fr.evaluate("""() => { const p = S.points[0]; S.points = Array.from({ length: 10 }, (x, k) => ({ lat: p.lat, lon: p.lon, name: 'P' + k, alt: 100 })); drawRoute(); }""")
    mode(fr, 'none')
    r = fr.evaluate("""() => { const c = map.latLngToContainerPoint([S.points[0].lat, S.points[0].lon]), base = map.getContainer().getBoundingClientRect();
      const far = [...document.querySelectorAll('.wp-lbl')].map(e => { const b = e.getBoundingClientRect(); const x = Math.min(Math.max(c.x, b.left - base.left), b.right - base.left), y = Math.min(Math.max(c.y, b.top - base.top), b.bottom - base.top); return Math.hypot(x - c.x, y - c.y); });
      const lead = document.querySelector('path.rp-lead'), st = lead && getComputedStyle(lead);
      return { far: far.map(d => d > 30), leads: document.querySelectorAll('path.rp-lead').length, inter: lead && [lead.getAttribute('stroke'), lead.getAttribute('stroke-width'), lead.getAttribute('stroke-opacity'), lead.getAttribute('stroke-dasharray'), st.pointerEvents] }; }""")
    n2 = sum(r['far'])
    assert 1 <= n2 <= 9 and r['leads'] == n2, r
    assert r['inter'] == ['#1a1a1a', '1', '0.7', None, 'none'], r['inter']
    assert pg.errs == []


def plan_40(fr):
    fr.evaluate("""() => { const p = S.points[0]; S.points = Array.from({ length: 40 }, (x, k) => ({ lat: p.lat + 0.045 * Math.sin(k * 0.7) + k * 0.002, lon: p.lon + 0.06 * Math.cos(k * 0.9) + k * 0.003, name: 'POINT ' + k, alt: 100 })); drawRoute(); }""")


@needs_pw
def test_none_the_pose_is_deterministic_and_fast(browser):
    pg = shell(browser, 1280, 800)
    fr = open_rp(pg)
    mode(fr, 'none')
    a = fr.evaluate(RECTS)
    fr.evaluate("() => placeNoneLabels()")
    assert fr.evaluate(RECTS) == a                                                                    # deux poses de suite : les mêmes rectangles
    fr.evaluate("() => { map.panBy([30, 0], { animate: false }); map.panBy([-30, 0], { animate: false }); }")
    assert fr.evaluate(RECTS) == a
    ex = fr.evaluate("() => { const t = []; for (let i = 0; i < 20; i++) { const s = performance.now(); placeNoneLabels(); t.push(performance.now() - s); } return t.sort((x, y) => x - y); }")
    plan_40(fr)
    b = fr.evaluate(RECTS)
    assert len(b) == 40 and fr.evaluate(UNJUSTIFIED) == []
    fr.evaluate("() => placeNoneLabels()")
    assert fr.evaluate(RECTS) == b
    t40 = fr.evaluate("() => { const t = []; for (let i = 0; i < 20; i++) { const s = performance.now(); placeNoneLabels(); t.push(performance.now() - s); } return t.sort((x, y) => x - y); }")
    print('placeNoneLabels : exemple (6 points) médiane %.2f ms, max %.2f ms ; 40 points médiane %.2f ms, max %.2f ms' % (ex[10], ex[-1], t40[10], t40[-1]))
    assert t40[10] < 50 and ex[10] < 50
    assert pg.errs == []


@needs_pw
def test_none_nothing_is_recomputed_while_a_point_is_dragged_and_the_marker_stays_on_its_point(browser):
    pg = shell(browser, 1280, 800)
    fr = open_rp(pg)
    mode(fr, 'none')
    pos = "() => [...document.querySelectorAll('.wp-lbl')].map(e => [e.style.left, e.style.top])"
    before = fr.evaluate(pos)
    # ce que fait un glisser : twHold, le point change, drawDecor à chaque mouvement
    r = fr.evaluate("""() => { twDragStart(); const a = ptMarkers[1].getLatLng(); S.points[1].lat += 0.06; S.points[1].lon += 0.05; ptMarkers[1].setLatLng([S.points[1].lat, S.points[1].lon]); drawDecor();
      return [twHold, a.lat !== S.points[1].lat]; }""")
    assert r == [True, True]
    assert fr.evaluate(pos) == before                                                                  # rien n'est recalculé pendant le glisser
    fr.evaluate("() => twDragEnd()")
    fr.evaluate("() => { drawRoute(); }")
    ll = fr.evaluate("() => [ptMarkers[1].getLatLng().lat === S.points[1].lat, ptMarkers[1].getLatLng().lng === S.points[1].lon]")
    assert ll == [True, True]                                                                          # le marqueur reste sur son point : seul le bloc se pose, en pixels
    assert fr.evaluate(OVER)['blocks'] == [[]] * 6
    assert pg.errs == []


# ------------------------------------------------------------------------------------------------ K9 et la bande
@needs_pw
def test_k9_topo_names_the_towns_so_the_town_layer_keeps_only_dots_and_the_dcs_map_does_not(browser):
    pg = shell(browser, 1366, 820)
    fr = open_rp(pg)
    town = fr.evaluate("() => { const l = twList(S.theatre).find(c => c.n === 'TEMRYUK') || twList(S.theatre)[0]; return [l.lat, l.lon]; }")
    fr.evaluate("(t) => { S.ui.towns = true; __RP.map.setView(t, 11, { animate: false }); }", town)
    for fond, sans_nom in (('topo', True), ('dcs', False), ('sat', False), ('sat-reel', False), ('grid', False), ('papier', True)):
        fr.evaluate("(f) => { S.ui.layer = f; twSig = ''; syncTowns(); }", fond)
        attendre(fr, "document.querySelectorAll('.tw-dot').length > 0", 'des villes sur %s' % fond, delai=15000, polling=100)
        n = fr.evaluate("() => [document.querySelectorAll('.tw-dot').length, document.querySelectorAll('.tw-nm').length, townsNameless()]")
        assert n[2] is sans_nom, (fond, n)
        assert (n[1] == 0) if sans_nom else (n[1] == n[0]), (fond, n)
    assert pg.errs == []


@needs_pw
def test_the_exported_band_draws_the_route_in_ink_on_a_cream_edge_14_and_7_px(browser):
    pg = shell(browser, 1280, 800)
    fr = open_rp(pg)
    r = fr.evaluate("""() => { const cv = document.createElement('canvas'); cv.width = 800; cv.height = 600; const g = cv.getContext('2d'), rec = [], st = g.stroke;
      g.stroke = function () { rec.push([this.lineWidth, this.strokeStyle]); return st.call(this); };
      const z = map.getZoom(), geo = { z: z, ang: 0, s: 1, c: map.project(map.getCenter(), z), w: 800, h: 600 };
      bndDrawRoute(g, geo, { i: 1 }, timing(), []); return rec.slice(0, 2); }""")
    assert r == [[14, '#f4ecd8'], [7, '#1a1a1a']], r
    assert pg.errs == []


# ------------------------------------------------------------------------------------------------ au doigt
@needs_pw
def test_none_at_the_finger_the_blocks_are_placed_and_a_visible_time_still_reaches_its_point(browser):
    pg = shell(browser, 390, 844, touch=True)
    fr = open_rp(pg)
    mode(fr, 'none')
    fr.evaluate("() => document.querySelector('#tab-bar [data-tab=\"map\"]').click()")       # au téléphone, la carte a son onglet
    attendre(fr, "document.body.dataset.activeTab === 'map'", "l'onglet Carte")
    attendre_mise_en_page(fr)
    r = fr.evaluate(OVER)
    assert fr.evaluate(UNJUSTIFIED) == [], r        # un recouvrement n'est permis que si aucune des seize places n'était libre
    ok = fr.evaluate("""() => [...document.querySelectorAll('.wp-time')].map((e, k) => { const b = e.getBoundingClientRect(); if (!b.width || b.left < 0 || b.top < 0 || b.right > innerWidth || b.bottom > innerHeight) return -1;
      const top = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return top && (top === e || e.contains(top)) ? k : -1; }).filter(k => k >= 0)""")
    assert ok, "aucune heure visible et libre"
    k = ok[0]
    b = fr.locator('.wp-time').nth(k).bounding_box()
    pg.touchscreen.tap(b['x'] + b['width'] / 2, b['y'] + b['height'] / 2)
    # lot B : la saisie d'une heure vit dans l'onglet Route (champ .pt-t du point), plus dans l'onglet Nav.
    attendre(fr, "document.body.dataset.activeTab === 'route' && document.activeElement.classList.contains('pt-t') && document.activeElement.dataset.tmi === String(arg)", "l'onglet Route et le champ de l'heure du point ouverts", arg=k, lu='[document.body.dataset.activeTab, document.activeElement.className, document.activeElement.dataset.tmi]')
    assert pg.errs == []
