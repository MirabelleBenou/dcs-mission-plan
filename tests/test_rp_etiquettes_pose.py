"""La pose des étiquettes de la carte du Route Planner dans les trois réglages des boîtes de branche : les noms des points et des références, les boîtes que personne n'a déplacées.
Au navigateur (le shell construit, chromium, aucun réseau ; 390 × 844 au doigt et 1 366 × 800 à la souris), sur la route d'exemple. Les contrôles passent par le DOM, jamais par une capture."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_mise_en_page, attendre_rp, attendre_shell, cadre_export, exemple  # noqa: E402
import banc_stockage  # noqa: E402
from _changelog import section_contenant  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
SEED = "(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', 'fr'); } catch (e) {} })();"
SIZES = [pytest.param(390, 844, True, id='phone'), pytest.param(1366, 800, False, id='desktop')]
MODES = ('min', 'full', 'none')


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


def show_map(fr, touch):
    if touch:
        fr.evaluate("() => document.querySelector('#tab-bar [data-tab=\"map\"]').click()")
        attendre(fr, "document.body.dataset.activeTab === 'map'", "l'onglet Carte")
    attendre_mise_en_page(fr)
    attendre(fr, "document.fonts.status === 'loaded'", 'les polices chargées')


def open_rp(br, w, h, touch):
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
    pg.evaluate("() => MP_OPEN_MODULE('rp')")
    fr = attendre_rp(pg)
    fr.add_style_tag(content='.toast, #toast, [class*="toast"] { display: none !important; }')
    show_map(fr, touch)
    return pg, fr


def mode(fr, m):
    """Le réglage « Boîtes de branche », par son bouton."""
    fr.evaluate("(m) => document.querySelector('[data-lbx=\"' + m + '\"]').click()", m)
    attendre(fr, "S.legBoxes === arg", 'le réglage des boîtes', arg=m, lu='S.legBoxes')
    attendre_mise_en_page(fr)


# les textes (noms, heures, références) qui se couvrent de plus de 1 px, ceux qui passent sous une boîte, les disques de points sous une boîte
COVER = """() => {
  const q = [...document.querySelectorAll('#map .wp-icon .wp-name, #map .wp-icon .wp-time, #map .rf-icon .wp-name')].filter(e => e.getBoundingClientRect().width > 0);
  const R = q.map(e => e.getBoundingClientRect()), out = { n: q.length, pairs: [], under: [], discs: [] };
  for (let i = 0; i < q.length; i++) for (let j = i + 1; j < q.length; j++) {
    const w = Math.min(R[i].right, R[j].right) - Math.max(R[i].left, R[j].left), h = Math.min(R[i].bottom, R[j].bottom) - Math.max(R[i].top, R[j].top);
    if (w > 1 && h > 1) out.pairs.push([q[i].textContent, q[j].textContent]);
  }
  const boxes = [...document.querySelectorAll('#map .lb')].map(b => { const r = b.getBoundingClientRect(), a = parseFloat(b.dataset.rot) * Math.PI / 180;
    return { leg: b.dataset.leg, x: (r.left + r.right) / 2, y: (r.top + r.bottom) / 2, w: parseFloat(b.style.width) / 2, h: parseFloat(b.style.height) / 2, c: Math.cos(a), s: Math.sin(a) }; });
  boxes.forEach(b => {
    q.forEach((e, i) => {        /* les axes séparateurs : la plus petite pénétration sur les quatre axes */
      const r = R[i], cx = (r.left + r.right) / 2, cy = (r.top + r.bottom) / 2, hw = r.width / 2, hh = r.height / 2;
      const depth = Math.min(...[[1, 0], [0, 1], [b.c, b.s], [-b.s, b.c]].map(([x, y]) =>
        hw * Math.abs(x) + hh * Math.abs(y) + b.w * Math.abs(x * b.c + y * b.s) + b.h * Math.abs(-x * b.s + y * b.c) - Math.abs((cx - b.x) * x + (cy - b.y) * y)));
      if (depth > 1) out.under.push([e.textContent, b.leg]);
    });
    document.querySelectorAll('#map .wp-dot').forEach(d => {
      const r = d.getBoundingClientRect(), dx = (r.left + r.right) / 2 - b.x, dy = (r.top + r.bottom) / 2 - b.y;
      const u = Math.abs(dx * b.c + dy * b.s), v = Math.abs(-dx * b.s + dy * b.c);
      if (Math.hypot(Math.max(u - b.w, 0), Math.max(v - b.h, 0)) < 14) out.discs.push([d.textContent, b.leg]);
    });
  });
  return out;
}"""
# la place de chaque bloc par rapport à son repère, de chaque boîte par rapport au milieu de sa branche
PLACES = """() => {
  const base = map.getContainer().getBoundingClientRect(), out = { lbl: {}, box: {} };
  const rel = (e, c) => { const r = e.getBoundingClientRect(); return [r.left - base.left - c.x, r.top - base.top - c.y]; };
  ptMarkers.forEach((m, k) => { const c = map.latLngToContainerPoint(m.getLatLng()); out.lbl['wp' + k] = rel(m.getElement().querySelector('.wp-lbl'), c); });
  let k = 0; refGroup.eachLayer(m => { out.lbl['rf' + k++] = rel(m.getElement().querySelector('.wp-name'), map.latLngToContainerPoint(m.getLatLng())); });
  document.querySelectorAll('#map .lb').forEach(b => { const i = +b.dataset.leg, p = map.latLngToContainerPoint([S.points[i - 1].lat, S.points[i - 1].lon]), q = map.latLngToContainerPoint([S.points[i].lat, S.points[i].lon]);
    const r = b.getBoundingClientRect(); out.box[i] = [(r.left + r.right) / 2 - base.left - (p.x + q.x) / 2, (r.top + r.bottom) / 2 - base.top - (p.y + q.y) / 2]; });
  return out;
}"""
STYLES = """() => [...document.querySelectorAll('#map .wp-lbl, #map .rf-icon .wp-name')].map(e => [e.style.left, e.style.top])"""
LEADS = "() => document.querySelectorAll('#map path.rp-lead').length"
# les traits de rappel comptés par les repères qui les portent : un trait de plus à l'écran serait orphelin
OWNED = "() => { let n = 0; ptMarkers.concat(refGroup.getLayers()).forEach(m => { if (m._nlLead) n++; }); return n; }"


def same_places(a, b, tol=1):
    assert a['lbl'].keys() == b['lbl'].keys() and a['box'].keys() == b['box'].keys(), (a, b)
    for kind in ('lbl', 'box'):
        for k in a[kind]:
            assert abs(a[kind][k][0] - b[kind][k][0]) <= tol and abs(a[kind][k][1] - b[kind][k][1]) <= tol, (kind, k, a[kind][k], b[kind][k])


def zoom(fr, dz):
    fr.evaluate("(dz) => map.setZoom(map.getZoom() + dz, { animate: false })", dz)
    attendre_mise_en_page(fr)


def clear_of_each_other(fr, m):
    r = fr.evaluate(COVER)
    assert r['pairs'] == [] and r['under'] == [], (m, r)
    if m == 'min':
        assert r['discs'] == [], (m, r)
    return r


@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_no_text_covers_another_or_sits_under_a_box_in_the_three_settings(browser, w, h, touch):
    pg, fr = open_rp(browser, w, h, touch)
    for m in MODES:
        mode(fr, m)
        r = clear_of_each_other(fr, m)
        assert r['n'] == 6 * 2 + fr.evaluate("() => S.refs.length")
        assert fr.evaluate("() => document.querySelectorAll('#map .lb').length") == (0 if m == 'none' else 5)
        assert fr.evaluate(LEADS) == fr.evaluate(OWNED)
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_a_pan_a_resize_and_a_zoom_round_trip_keep_the_places(browser, w, h, touch):
    pg, fr = open_rp(browser, w, h, touch)
    for m in MODES:
        mode(fr, m)
        a, z = fr.evaluate(PLACES), fr.evaluate("() => map.getZoom()")
        fr.evaluate("() => map.panBy([120, 0], { animate: false })")
        attendre_mise_en_page(fr)
        same_places(a, fr.evaluate(PLACES))
        size = fr.evaluate("() => [map.getSize().x, map.getSize().y]")
        pg.set_viewport_size({'width': w - 30, 'height': h - 90})
        attendre(fr, "map.getSize().x !== arg[0] || map.getSize().y !== arg[1]", 'la carte redimensionnée', arg=size)
        attendre_mise_en_page(fr)
        assert fr.evaluate("() => map.getZoom()") == z
        same_places(a, fr.evaluate(PLACES))
        pg.set_viewport_size({'width': w, 'height': h})
        attendre_mise_en_page(fr)
        for dz in (1, -1):
            zoom(fr, dz)
        same_places(a, fr.evaluate(PLACES))
    assert pg.errs == []


REFS_ONLY = """() => { const names = [...document.querySelectorAll('#map .rf-icon .wp-name')], dots = [...document.querySelectorAll('#map .rf-dot')], on = [];
  names.forEach((e, i) => dots.forEach((d, j) => { const a = e.getBoundingClientRect(), b = d.getBoundingClientRect();
    if (i !== j && Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1) on.push([e.textContent, j]); }));
  return [document.querySelectorAll('#map .wp-lbl').length, document.querySelectorAll('#map .lb').length, names.length, on]; }"""


@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_with_the_route_hidden_the_reference_names_still_place_themselves(browser, w, h, touch):
    pg, fr = open_rp(browser, w, h, touch)
    for m in MODES:
        mode(fr, m)
        before, shown = fr.evaluate(PLACES), fr.evaluate("() => DISP.routes")
        fr.evaluate("() => dspSetRoutes('none')")                  # Afficher : Routes sur « Aucune »
        attendre_mise_en_page(fr)
        assert fr.evaluate(REFS_ONLY) == [0, 0, 3, []], m          # ni points ni boîtes ; aucun nom sur le losange d'une autre référence
        r = fr.evaluate(COVER)
        assert r['n'] == 3 and r['pairs'] == [], (m, r)
        assert fr.evaluate(LEADS) == fr.evaluate(OWNED)
        fr.evaluate("(v) => dspSetRoutes(v)", shown)
        attendre_mise_en_page(fr)
        same_places(before, fr.evaluate(PLACES))                   # la route revenue, la pose d'avant
    assert pg.errs == []


# les textes sous une étiquette orange (sous sa boîte, ou seule au milieu de sa branche)
UNDER_ORANGE = """() => { const texts = [...document.querySelectorAll('#map .wp-icon .wp-name, #map .wp-icon .wp-time, #map .rf-icon .wp-name')];
  return [...document.querySelectorAll('#map .amb-box, #map .amb-solo')].flatMap(a => { const b = a.closest('.lb'), r = a.getBoundingClientRect(), t = b ? +b.dataset.rot * Math.PI / 180 : 0;
    const label = boxPoly((r.left + r.right) / 2, (r.top + r.bottom) / 2, Math.sin(t), -Math.cos(t), a.offsetWidth / 2, a.offsetHeight / 2, -0.5).p;
    return texts.filter(e => { const q = e.getBoundingClientRect(); return nlClipArea(nlRectPoly({ l: q.left, t: q.top, r: q.right, b: q.bottom }).p, label) > 1; }).map(e => e.textContent); }); }"""


@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_an_orange_leg_covers_no_text_with_its_box_or_its_label(browser, w, h, touch):
    pg, fr = open_rp(browser, w, h, touch)
    # deux heures gardées aux bouts de la branche 1, à 9 % de sa vitesse : elle seule passe à l'orange
    fr.evaluate("() => { S.points[0].t = '09:45:00'; S.points[0].tLock = true; S.points[1].t = '09:54:00'; S.points[1].tLock = true; timesChanged(); }")
    for m in MODES:
        mode(fr, m)
        assert fr.evaluate("() => document.querySelectorAll('#map .amb-lab').length") == 1
        clear_of_each_other(fr, m)
        assert fr.evaluate(UNDER_ORANGE) == [], m
    assert pg.errs == []


def box_centre(pg, fr, leg):
    off = pg.evaluate("() => { const r = document.getElementById('iframe-rp').getBoundingClientRect(); return [r.left, r.top]; }")
    b = fr.evaluate("(i) => { const r = document.querySelector('#map .lb[data-leg=\"' + i + '\"]').getBoundingClientRect(); return [(r.left + r.right) / 2, (r.top + r.bottom) / 2]; }", leg)
    return off[0] + b[0], off[1] + b[1]


def drag(pg, x, y, dx, dy, during=None):
    pg.mouse.move(x, y)
    pg.mouse.down()
    for i in range(1, 7):
        pg.mouse.move(x + dx * i / 6, y + dy * i / 6)
    got = during() if during else None
    pg.mouse.up()
    return got


@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_a_box_moved_by_hand_stays_to_the_pixel_and_the_others_avoid_it(browser, w, h, touch):
    pg, fr = open_rp(browser, w, h, touch)
    # la boîte de la branche 2 glissée là où le calcul avait posé celle de la branche 5
    x, y = box_centre(pg, fr, 2)
    tx, ty = box_centre(pg, fr, 5)
    recall = "() => document.querySelectorAll('#map path.rp-recall.rp-leg2').length"
    before = fr.evaluate(STYLES)
    got = drag(pg, x, y, tx - x, ty - y, during=lambda: [fr.evaluate(recall), fr.evaluate(STYLES)])
    assert got == [0, before], got                                          # pendant le glisser : le trait de rappel caché, rien de reposé
    attendre(fr, "!!S.points[2].box", 'la place de la boîte écrite')
    attendre_mise_en_page(fr)
    box = fr.evaluate("() => S.points[2].box")
    a = fr.evaluate(PLACES)['box']['2']
    assert abs(box_centre(pg, fr, 2)[0] - tx) <= 2 and abs(box_centre(pg, fr, 2)[1] - ty) <= 2
    assert box_centre(pg, fr, 5) != pytest.approx((tx, ty), abs=20)         # la boîte 5 est partie
    assert fr.evaluate("() => S.points.map(p => !!p.box)") == [False, False, True, False, False, False]
    overlap = """() => { const P = [...document.querySelectorAll('#map .lb')].map(b => { const r = b.getBoundingClientRect(), t = parseFloat(b.dataset.rot) * Math.PI / 180;
        const c = map.getContainer().getBoundingClientRect(), x = (r.left + r.right) / 2 - c.left, y = (r.top + r.bottom) / 2 - c.top;
        return { leg: +b.dataset.leg, poly: boxPoly(x, y, Math.sin(t), -Math.cos(t), parseFloat(b.style.width) / 2, parseFloat(b.style.height) / 2, 0).p }; });
      const me = P.find(o => o.leg === 2).poly; return P.filter(o => o.leg !== 2 && nlClipArea(o.poly, me) > 1).map(o => o.leg); }"""
    assert fr.evaluate(overlap) == []

    def unchanged():       # en « Minimale » : les autres boîtes, qui ont la place, ne la couvrent pas
        now = fr.evaluate(PLACES)['box']['2']
        assert abs(now[0] - a[0]) <= 1 and abs(now[1] - a[1]) <= 1, (a, now)
        assert fr.evaluate("() => S.points[2].box") == box
        if fr.evaluate("() => S.legBoxes") == 'min':
            assert fr.evaluate(overlap) == []

    for dz in (1, -1):
        zoom(fr, dz)
    unchanged()
    for m in ('full', 'none', 'min'):
        mode(fr, m)
        if m != 'none':
            unchanged()
    banc_stockage.reopen(pg, lambda p: p.wait_for_function("() => { const f = document.getElementById('iframe-rp'); return !!f && !!f.contentWindow && !!f.contentWindow.__RP; }", timeout=90000), outil='rp')
    fr = attendre_rp(pg, 60000)
    show_map(fr, touch)
    unchanged()
    assert pg.errs == []


@needs_pw
def test_a_computed_place_is_never_written(browser):
    pg, fr = open_rp(browser, 1366, 800, False)
    for m in MODES:
        mode(fr, m)
        zoom(fr, 1)
        zoom(fr, -1)
    mode(fr, 'min')
    assert fr.evaluate("() => Object.keys(boxAuto).length") == 5
    assert fr.evaluate("() => { persistState(); return S.points.some(p => 'box' in p); }") is False
    # les points de toutes les routes du stockage et du travail exporté (d'autres outils ont leurs propres clés « box »)
    stored = pg.evaluate("""() => { const pts = []; const walk = v => { if (typeof v === 'string') { if (v[0] === '{' || v[0] === '[') { try { walk(JSON.parse(v)); } catch (e) {} } return; }
        if (!v || typeof v !== 'object') return; if (Array.isArray(v.points)) v.points.forEach(p => pts.push(p)); Object.values(v).forEach(walk); };
        Object.keys(localStorage).forEach(k => walk(localStorage.getItem(k))); return pts; }""")
    assert len(stored) >= 6 and not [p for p in stored if 'box' in p]
    pg.evaluate("() => MP_WORK_SAVE()")
    pg.locator('#mp-work-go').wait_for(state='visible')
    with pg.expect_download() as dl:
        pg.click('#mp-work-go')
    pts = []

    def walk(v):
        if isinstance(v, str):
            if v[:1] in ('{', '['):
                try:
                    walk(json.loads(v))
                except ValueError:
                    pass
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, dict):
            if isinstance(v.get('points'), list):
                pts.extend(p for p in v['points'] if isinstance(p, dict))
            for x in v.values():
                walk(x)

    walk(Path(dl.value.path()).read_text(encoding='utf-8'))
    assert 'KARAVOSTASI' in [p.get('name') for p in pts] and not [p for p in pts if 'box' in p]
    assert pg.errs == []


@needs_pw
def test_dragging_a_point_or_a_reference_recomputes_nothing_until_the_release(browser):
    pg, fr = open_rp(browser, 1366, 800, False)
    fr.evaluate("() => { document.querySelectorAll('.tapmode .tb-btn')[0].click(); }")       # un mode où les repères se glissent
    attendre(fr, "tapMode !== 'read' && ptMarkers[1].options.draggable", 'les repères glissables', lu='tapMode')
    attendre_mise_en_page(fr)
    # neuf références serrées à l'écart de la route : les dernières posées prennent un anneau plus loin, avec leur trait
    fr.evaluate("""() => { const q = map.latLngToContainerPoint([S.points[1].lat, S.points[1].lon]);
      for (let k = 0; k < 9; k++) { const ll = map.containerPointToLatLng([q.x + 60 + 26 * (k % 3), q.y + 110 + 26 * Math.floor(k / 3)]); S.refs.push({ name: 'REFERENCE ' + k, lat: ll.lat, lon: ll.lng, alt: 0 }); }
      drawRefs(); }""")
    attendre_mise_en_page(fr)
    off = pg.evaluate("() => { const r = document.getElementById('iframe-rp').getBoundingClientRect(); return [r.left, r.top]; }")
    for kind, arr, coords in (('point', 'ptMarkers', 'S.points'), ('reference', 'refGroup.getLayers()', 'S.refs')):
        # un repère qui a son trait de rappel et que rien ne couvre en son centre (pour le saisir)
        k = fr.evaluate("""() => %s.findIndex(m => { const e = m.getElement().querySelector('.wp-dot, .rf-dot'), r = e.getBoundingClientRect(), t = document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2);
            return !!m._nlLead && !!t && m.getElement().contains(t); })""" % arr)
        assert k >= 0, kind
        sel, owner, moved = '%s[%d]' % (arr, k), kind, '[%s[%d].lat, %s[%d].lon]' % (coords, k, coords, k)
        at = fr.evaluate("() => { const e = %s.getElement().querySelector('.wp-dot, .rf-dot'), r = e.getBoundingClientRect(); return [(r.left + r.right) / 2, (r.top + r.bottom) / 2]; }" % sel)
        before, auto, leads, ll = fr.evaluate(STYLES), fr.evaluate("() => JSON.stringify(boxAuto)"), fr.evaluate(LEADS), fr.evaluate("() => " + moved)
        got = drag(pg, off[0] + at[0], off[1] + at[1], 30, 50, during=lambda: [fr.evaluate("() => twHold"), fr.evaluate(STYLES), fr.evaluate("() => JSON.stringify(boxAuto)"), fr.evaluate(LEADS)])
        assert got == [True, before, auto, leads - 1], (owner, got)
        attendre(fr, "!twHold && %s.join() !== arg.join()" % moved, 'le repère lâché', arg=ll, lu=moved)
        attendre(fr, "document.querySelectorAll('#map path.rp-lead').length === ptMarkers.concat(refGroup.getLayers()).filter(m => m._nlLead).length", 'la pose refaite, traits rendus')
        attendre_mise_en_page(fr)
        placed = fr.evaluate(PLACES)
        fr.evaluate("() => { drawRoute(); drawRefs(); }")
        same_places(placed, fr.evaluate(PLACES))
        assert fr.evaluate("() => S.points.some(p => 'box' in p)") is False
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_long_and_empty_names_two_points_at_one_place_no_point_and_one_point(browser, w, h, touch):
    pg, fr = open_rp(browser, w, h, touch)
    long = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    fr.evaluate("(n) => { S.points[1].name = n; S.refs[0].name = n; S.refs[1].name = 'ABCDEFGHIJKLMNOP'; S.points[3].name = ''; S.refs[2].name = ''; drawRoute(); drawRefs(); }", long)
    assert fr.evaluate("() => { const a = S.points[2], b = S.points[5]; return a.lat === b.lat && a.lon === b.lon; }")
    for m in MODES:
        mode(fr, m)
        got = fr.evaluate("""() => { const p = document.querySelectorAll('#map .wp-lbl')[1], r = [...document.querySelectorAll('#map .rf-icon .wp-name')];
            return [p.querySelector('.wp-name').textContent, p.getAttribute('title'), r[0].textContent, r[0].getAttribute('title'), r[1].textContent, r[1].getAttribute('title')]; }""")
        assert got == ['ABCDEFGHIJKLMNO\u2026', long, 'ABCDEFGHIJKLMNO\u2026', long, 'ABCDEFGHIJKLMNOP', None], (m, got)
        clear_of_each_other(fr, m)
    fr.evaluate("() => { window.__pts = S.points; S.points = [window.__pts[0]]; drawRoute(); drawRefs(); }")
    for m in MODES:
        mode(fr, m)
        assert clear_of_each_other(fr, m)['n'] == 2 + fr.evaluate("() => S.refs.length")
    fr.evaluate("() => { S.points = []; drawRoute(); drawRefs(); }")
    for m in MODES:
        mode(fr, m)
        assert clear_of_each_other(fr, m)['n'] == fr.evaluate("() => S.refs.length")
        assert fr.evaluate(LEADS) == fr.evaluate(OWNED)
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('m', MODES)
def test_the_briefing_image_carries_the_screen_places_and_leaves_no_orphan_leader(browser, m):
    pg, fr = open_rp(browser, 1366, 800, False)
    mode(fr, m)
    screen, leads = fr.evaluate(PLACES), fr.evaluate(LEADS)
    assert leads >= 1
    fr.evaluate("""() => { window.__shot = null; window.html2canvas = function () {
        window.__shot = { places: (%s)(), leads: document.querySelectorAll('#map canvas.leaflet-zoom-animated').length, plain: TMX.plain };
        const c = document.createElement('canvas'); c.width = 30; c.height = 20; return Promise.resolve(c); }; }""" % PLACES)
    cadre_export(fr, True)
    framed = fr.evaluate(PLACES)
    fr.evaluate('() => { expGo(); }')
    attendre(fr, 'window.__shot !== null && EXP.busy === false', "l'image prise et l'export terminé")
    shot = fr.evaluate('() => window.__shot')
    assert shot['plain'] is True
    same_places(framed, shot['places'])
    pg.evaluate("() => MP_OPEN_MODULE('rp')")            # l'image est partie au briefing : retour à la carte, cadre fermé
    fr = attendre_rp(pg)
    attendre_mise_en_page(fr)
    same_places(screen, fr.evaluate(PLACES))
    assert fr.evaluate(LEADS) == fr.evaluate(OWNED) == leads
    assert fr.evaluate("() => nlLeads.getLayers().filter(l => map.hasLayer(l)).length") == leads
    assert pg.errs == []


# 30 points en lacets, des branches de 62 px (toutes ont leur boîte), et 12 références entre elles : le plus serré que la carte montre avec toutes les boîtes
TIGHT = """() => { const size = map.getSize(), ll = (x, y) => map.containerPointToLatLng([size.x / 2 - 155 + x, size.y / 2 - 124 + y]);
  S.points = Array.from({ length: 30 }, (x, k) => { const r = Math.floor(k / 6), c = r % 2 ? 5 - k % 6 : k % 6, q = ll(c * 62, r * 62); return { lat: q.lat, lon: q.lng, name: 'POINT ' + k, alt: 100 }; });
  S.refs = Array.from({ length: 12 }, (x, k) => { const q = ll(31 + (k % 4) * 78, 31 + Math.floor(k / 4) * 93); return { lat: q.lat, lon: q.lng, name: 'REFERENCE ' + k, alt: 0 }; });
  drawRoute(); drawRefs(); }"""


@needs_pw
def test_thirty_points_and_twelve_references_are_placed(browser):
    pg, fr = open_rp(browser, 1366, 800, False)
    mode(fr, 'full')
    fr.evaluate(TIGHT)
    assert fr.evaluate("() => [document.querySelectorAll('#map .wp-lbl').length, document.querySelectorAll('#map .rf-icon .wp-name').length, document.querySelectorAll('#map .lb').length, Object.keys(boxAuto).length]") == [30, 12, 29, 29]
    a = fr.evaluate(PLACES)
    fr.evaluate("() => { drawRoute(); drawRefs(); }")
    same_places(a, fr.evaluate(PLACES), 0.01)
    assert pg.errs == []


def test_the_texts_say_it():
    log = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
    line = '- Route Planner: point names, reference names and leg boxes no longer cover each other; a box moved by hand stays in place.'
    assert log.count(line) == 1
    assert section_contenant(log, line)
    fm = (ROOT / 'build_field_manual.py').read_text(encoding='utf-8')
    assert fm.count('Les noms et les boîtes de branche se placent d’eux-mêmes pour ne pas se couvrir ; une boîte déplacée à la main reste où vous l’avez mise.') == 1
    assert fm.count('Names and leg boxes place themselves so that they do not cover each other; a box moved by hand stays where you put it.') == 1
