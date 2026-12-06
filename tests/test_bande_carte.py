"""Les bandes de carte du Route Planner (« Exporter ▾ › Bandes de carte… ») : une planche A4 de 1 414 × 2 000 px par branche, cap en haut, à l'échelle.
Hors navigateur (node, sur les fonctions extraites du Route Planner construit, et la route de tests/fixtures/route.json) : le découpage aux trois échelles, le zoom du rendu,
les noms des planches et de l'archive (la règle ASCII de kbAscii du Flight Configurator).
Au navigateur (le shell construit, chromium ; aucun réseau : le banc sert des tuiles fabriquées sous les adresses des fonds, et, pour CORS, un vrai serveur HTTP d'une autre
origine), à 1 280 × 800 et 345 × 590 : deux branches rendues (une entière, une en deux morceaux), l'échelle, la verticale, le nord de la grille et les minutes, lus dans les
planches du .zip et dans les canevas ; l'état de la carte et la console après le rendu, après Annuler et après un échec ; la fenêtre (la liste défile, les actions restent
visibles, 44 px au doigt, contraste dans les quatre thèmes) ; un hôte sans CORS ; l'envoi au kneeboard du Flight Configurator. Les contrôles passent par le DOM, les canevas
et les fichiers, jamais par une capture ; chaque geste attend un état (tests/banc_attente.py)."""
import base64
import http.server
import io
import json
import math
import re
import shutil
import socketserver
import struct
import subprocess
import sys
import threading
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
from banc_attente import attendre, attendre_images, attendre_rp, attendre_shell, exemple  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
from test_rp_menaces import Bench, PT, png  # noqa: E402

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
NODE = shutil.which('node')
needs_node = pytest.mark.skipif(NODE is None, reason='node absent')

SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
RP = (ROOT / 'dist' / 'dcs_route_planner.html').read_text(encoding='utf-8')
FC = (ROOT / 'dist' / 'dcs_flight_configurator.html').read_text(encoding='utf-8')
ROUTE = json.loads((ROOT / 'tests' / 'fixtures' / 'route.json').read_text(encoding='utf-8'))
SIZES = [(1280, 800), (345, 590)]
THEMES = ['cw-nato', 'cw-soviet', 'modern-nato', 'modern-east']
R_KM = 6371.0088
PX_PER_M = lambda den: 1414 / 210 * 1000 / den  # noqa: E731
ROOM_M = lambda den: (2000 - 170 - 46) / PX_PER_M(den) - 3000  # noqa: E731


def gc_m(a, b):
    """Le grand cercle entre deux points de la route (haversine), en mètres : écrit ici, sans le code du module."""
    p1, p2, dl = math.radians(a['lat']), math.radians(b['lat']), math.radians(b['lon'] - a['lon'])
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R_KM * 1000 * math.asin(min(1, math.sqrt(h)))


LEGS = [gc_m(ROUTE['points'][i - 1], ROUTE['points'][i]) for i in range(1, len(ROUTE['points']))]


# ---------------------------------------------------------------------------------------------------- hors navigateur
def fn(src, name):
    i = src.index('function %s(' % name)
    j = src.index('{', src.index(')', i))
    depth, k = 0, j
    while True:
        c = src[k]
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return src[i:k + 1]
        k += 1


def consts(src, names):
    return '\n'.join(re.search(r'^const %s = .*$' % n, src, re.M).group(0) for n in names)


def node(js):
    r = subprocess.run([NODE, '-e', js], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


BND_JS = (consts(RP, ['BND_W', 'BND_SCALES', 'BND_END_M', 'BND_FACTOR']) + '\nconst NAV_R_KM = 6371.0088;\n' +
          '\n'.join(fn(RP, n) for n in ('bndPxPerM', 'bndMPerPx', 'bndZoom', 'bndCut', 'bndAscii', 'bndFileName', 'bndZipName', 'legCalc')) + '\n')


@needs_node
def test_the_cut_of_each_leg_at_the_three_scales():
    js = BND_JS + 'const R = %s;\n' % json.dumps(ROUTE)
    js += """const out = {};
BND_SCALES.forEach(den => { out[den] = []; for (let i = 1; i < R.points.length; i++) { const m = legCalc(R.points[i - 1], R.points[i]).km * 1000; out[den].push([m, bndCut(m, den)]); } });
process.stdout.write(JSON.stringify(out));"""
    out = node(js)
    assert [len(x[1]) for x in out['100000']] == [2, 2, 1, 1, 1, 3]          # la règle du cadrage, 10 planches
    for den in (50000, 100000, 250000):
        got = out[str(den)]
        assert [len(x[1]) for x in got] == [max(1, math.ceil(m / ROOM_M(den))) for m in LEGS], den
        for (m, parts), m0 in zip(got, LEGS):
            assert abs(m - m0) < 0.5                                              # la longueur, celle du grand cercle
            n = len(parts)
            assert [p['k'] for p in parts] == list(range(1, n + 1)) and all(p['n'] == n for p in parts)
            assert parts[0]['s0'] == 0 and abs(parts[-1]['s1'] - m) < 1e-6
            assert all(abs((p['s1'] - p['s0']) - m / n) < 1e-6 for p in parts)    # n morceaux égaux
            assert all(abs(parts[k]['s1'] - parts[k + 1]['s0']) < 1e-9 for k in range(n - 1))
            assert m / n <= ROOM_M(den) + 1e-6                                    # chacun tient, 1,5 km de marge à chaque bout


@needs_node
def test_the_zoom_of_the_render_is_the_smallest_whose_factor_is_at_most_1_25():
    lats = [0, 20, 33.8, 34, 42, 51, 60]
    js = BND_JS + 'process.stdout.write(JSON.stringify(%s.map(l => BND_SCALES.map(d => bndZoom(l, d)))));' % json.dumps(lats)
    out = node(js)
    assert out[lats.index(34)] == [14, 13, 12]                                # à 34° N : 14, 13 et 12
    for lat, zs in zip(lats, out):
        for den, z in zip((50000, 100000, 250000), zs):
            f = lambda zz: 40075016.686 * math.cos(math.radians(lat)) / (256 * 2 ** zz) * PX_PER_M(den)  # noqa: E731
            assert f(z) <= 1.25 and (z == 3 or f(z - 1) > 1.25), (lat, den, z)


@needs_node
def test_the_names_of_the_sheets_and_of_the_archive():
    cases = [['BEKAA · CAS', 2, 'COL', 'IP', 1, 2], ['BEKAA · CAS', 6, 'SORTIE', 'RETOUR', 3, 3], ['BEKAA · CAS', 1, 'DÉPART', 'COL', 1, 1],
             ['Élan/2', 12, 'Ça « ü »', 'A B', 1, 1]]
    words = ['BEKAA · CAS', 'DÉPART', 'Élan 2', 'A/B', 'Ça « ü » ✈', 'x' * 50]
    js = BND_JS + 'const KB_TITLE_MAX = 40;\n' + fn(FC, 'kbAscii') + '\n'
    js += 'const C = %s, W = %s;\n' % (json.dumps(cases), json.dumps(words))
    js += """process.stdout.write(JSON.stringify({ files: C.map(c => bndFileName.apply(null, c)), same: W.map(w => bndAscii(w) === kbAscii(w)),
  zip: bndZipName('BEKAA · CAS', new Date(2026, 10, 29, 9, 5, 7)) }));"""
    out = node(js)
    assert out['files'] == ['BEKAA___CAS_02_COL-IP_1-2.jpg', 'BEKAA___CAS_06_SORTIE-RETOUR_3-3.jpg', 'BEKAA___CAS_01_DEPART-COL.jpg', 'Elan_2_12_Ca___u__-A_B.jpg']
    assert out['same'] == [True] * len(words)
    assert out['zip'] == 'bandes_BEKAA___CAS_20261129-090507.zip'


# ---------------------------------------------------------------------------------------------------- au navigateur
TILE = png(256, 256, lambda x, y: (60, 60, 140, 255) if (x % 64 < 2 or y % 64 < 2) else (226, 218, 192, 255))


class StripBench(Bench):
    """Le banc des menaces (le relief de Syria), plus des tuiles fabriquées, lisibles (CORS), sous les adresses des fonds ; un hôte local (127.0.0.1) passe au réseau."""
    def handler(self, route):
        url = route.request.url
        if url.startswith('http://127.0.0.1:'):
            return route.continue_()
        if url.startswith(PT + 'alt-syria/') or url.startswith(PT + 'sat-syria/') or 'tile.opentopomap.org/' in url:
            self.log.append(url)
            return route.fulfill(status=200, headers={'Access-Control-Allow-Origin': '*', 'Content-Type': 'image/png'}, body=TILE)
        return super().handler(route)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


def open_shell(br, w, h, lang='fr', groups=('fl',), dpr=1):
    touch = w < 700
    ctx = br.new_context(viewport={'width': w, 'height': h}, has_touch=touch, is_mobile=touch, accept_downloads=True, device_scale_factor=dpr)
    ctx.add_init_script("try{ if (!sessionStorage.getItem('bc-seeded')) { localStorage.setItem('lang_v1','%s'); sessionStorage.setItem('bc-seeded','1'); } }catch(e){}" % lang)
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append('pageerror ' + str(e)[:300]))
    pg.on('console', lambda m: pg.errs.append('console.%s %s @%s' % (m.type, m.text[:300], (m.location or {}).get('url', ''))) if m.type == 'error' else None)
    pg.bench = StripBench()
    pg.route('**/*', pg.bench.handler)
    pg.goto('about:blank')
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    for g in groups:
        exemple(pg, g)
    return pg


def open_rp(pg, zoom=11):
    pg.evaluate("openModule('rp')")
    fr = attendre_rp(pg, 30000)
    fr.evaluate("""(R) => { S.points = R.points.map((p, i) => { const q = { pid: 'p' + i, name: p.nom, lat: p.lat, lon: p.lon, alt: p.alt, altRef: p.ref }; if (p.gs) q.gs = p.gs; return q; });
      S.name = R.name; S.groundSpeed = R.gs; persistState(); renderAll(); map.setView([33.80, 36.35], R.zoom, { animate: false }); }""", dict(ROUTE, zoom=zoom))
    attendre(fr, "S.theatre === 'Syria' && S.points.length === 7 && !__RP.map._animatingZoom", 'la route de la maquette posée, sur la Syrie')
    attendre_tiles(fr)
    pg.errs[:] = [e for e in pg.errs if e.startswith('pageerror')]          # la console se juge à partir d'ici : le chargement du banc (les adresses qu'il refuse) n'en est pas
    return fr


def attendre_tiles(fr):
    attendre(fr, "(() => { let busy = false; __RP.map.eachLayer(l => { if (l instanceof L.GridLayer && l.isLoading && l.isLoading()) busy = true; }); return !busy; })()", 'les tuiles chargées', delai=30000)
    attendre_images(fr, 3)


# l'état de la carte : la vue, le zoom, la taille, les couches et les volets, les noms, les tracés en SVG, le dpr, la grille
STATE = """() => { const m = __RP.map, c = m.getCenter(), s = m.getSize(), b = m.getPixelBounds(), box = m.getContainer();
  const panes = {}; Object.keys(m._panes).sort().forEach(k => { panes[k] = m.getPane(k).childElementCount; });
  let n = 0, paths = 0; m.eachLayer(l => { n++; if (l instanceof L.Path) paths++; });
  const cp = m.project(c, m.getZoom());
  return { c: [c.lat, c.lng], cp: [cp.x, cp.y], z: m.getZoom(), size: [s.x, s.y], pb: [b.min.x, b.min.y, b.max.x, b.max.y], style: box.getAttribute('style'), rect: [box.getBoundingClientRect().left, box.getBoundingClientRect().top],
    dpr: window.devicePixelRatio, own: !!Object.getOwnPropertyDescriptor(window, 'devicePixelRatio') && typeof Object.getOwnPropertyDescriptor(window, 'devicePixelRatio').get === 'function',
    retina: L.Browser.retina, grid: [gridCanvas.width, gridCanvas.height, gridCanvas.style.width, gridCanvas.style.height], layers: n, paths: paths, panes: panes,
    svg: box.querySelectorAll('svg path').length, canvas: m.getPane('overlayPane').querySelectorAll('canvas').length + m.getPane('layers').querySelectorAll('canvas').length,
    names: Array.from(box.querySelectorAll('.wp-name, .tw-nm, .af-name, .rp-tickn')).map(e => e.textContent).sort().join('|'),
    groups: [routeGroup, decorGroup, refGroup, twLayer, cfGroup, othersGroup].map(g => m.hasLayer(g)),
    popup: (() => { let p = null; m.eachLayer(l => { if (!p && l instanceof L.Popup) p = l; }); const el = p && p.getElement(); return p ? [p.getLatLng().lat, p.getLatLng().lng, el ? el.textContent : null, el ? el.isConnected : null] : null; })() }; }"""


def same_state(a, b):
    # la vue : les mêmes pixels (l'origine et les bords de la carte, au pixel près, entiers) ; le centre lu à moins d'un pixel (Leaflet le relit des pixels après un invalidateSize)
    assert abs(a['cp'][0] - b['cp'][0]) < 1 and abs(a['cp'][1] - b['cp'][1]) < 1, (a['c'], b['c'])
    for k in ('z', 'size', 'pb', 'style', 'rect', 'dpr', 'own', 'retina', 'grid', 'layers', 'paths', 'panes', 'svg', 'canvas', 'names', 'groups', 'popup'):
        assert a[k] == b[k], (k, a[k], b[k])


def menu_and_window(fr):
    """« Exporter ▾ » : la troisième entrée, puis la fenêtre"""
    fr.evaluate("() => document.getElementById('btn-export-menu').click()")
    attendre(fr, "!!document.getElementById('ex-panel')", 'le menu Exporter')
    rows = fr.evaluate("() => Array.from(document.querySelectorAll('#ex-panel .tbm-opt')).map(r => [r.dataset.k, r.querySelector('.tbm-txt').textContent, (r.querySelector('.mn-hint') || {}).textContent, r.getAttribute('aria-disabled')])")
    fr.evaluate("() => document.querySelector('#ex-panel .tbm-opt[data-k=band]').click()")
    attendre(fr, "!document.getElementById('bnd-modal').hidden && !document.getElementById('ex-panel')", 'la fenêtre des bandes')
    return rows


def only(fr, legs, den=100000):
    fr.evaluate("""([legs, den]) => { document.getElementById('bnd-none').click(); legs.forEach(i => { const c = document.querySelector('#bnd-list input[data-i="' + i + '"]'); c.click(); });
      document.querySelector('#bnd-scales [data-den="' + den + '"]').click(); }""", [legs, den])


def sheets_of(path):
    with zipfile.ZipFile(path) as z:
        return [(i.filename, i.compress_type, z.read(i.filename)) for i in z.infolist()]


def jpeg_size(b):
    assert b[:2] == b'\xff\xd8'
    i = 2
    while i < len(b):
        assert b[i] == 0xff
        mk, ln = b[i + 1], struct.unpack('>H', b[i + 2:i + 4])[0]
        if mk in (0xc0, 0xc1, 0xc2):
            h, w = struct.unpack('>HH', b[i + 5:i + 9])
            return w, h
        i += 2 + ln
    raise AssertionError('pas de SOF')


# les pixels d'une planche : décodée dans la page, lue sur un canevas
PIXELS = """async ([b64, pts]) => { const bin = atob(b64), u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
  const bm = await createImageBitmap(new Blob([u], { type: 'image/jpeg' })), c = document.createElement('canvas'); c.width = bm.width; c.height = bm.height;
  const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(bm, 0, 0);
  return pts.map(p => Array.from(g.getImageData(Math.round(p[0]), Math.round(p[1]), 1, 1).data).slice(0, 3)); }"""


# le long de chaque ligne de la planche, les passages sur le bleu du motif des tuiles du banc : [[début, fin], …] en px le long de la ligne
RUNS = """async ([b64, lines]) => { const bin = atob(b64), u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
  const bm = await createImageBitmap(new Blob([u], { type: 'image/jpeg' })), c = document.createElement('canvas'), W = c.width = bm.width, H = c.height = bm.height;
  const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(bm, 0, 0); const d = g.getImageData(0, 0, W, H).data;
  return lines.map(L => { const out = []; let run = null;
    for (let t = -700; t <= 700; t += 0.5) { const x = Math.round(L.x + t * L.ux), y = Math.round(L.y + t * L.uy);
      if (x < 0 || y < 175 || x >= W || y >= 1950) { if (run) { out.push(run); run = null; } continue; }
      const i = (y * W + x) * 4, blue = d[i + 2] - d[i] > 12 && d[i + 2] - d[i + 1] > 8;
      if (blue) { if (!run) run = [t, t]; else run[1] = t; } else if (run) { out.push(run); run = null; } }
    if (run) out.push(run); return out; }); }"""


def near(c, ref, tol=48):
    return all(abs(a - b) <= tol for a, b in zip(c, ref))


def rgb(hexa):
    return [int(hexa[i:i + 2], 16) for i in (1, 3, 5)]


@needs_pw
@pytest.mark.parametrize('w,h', SIZES)
def test_a_whole_leg_and_a_leg_in_two_pieces_to_scale_track_up_with_grid_north_and_minutes(browser, w, h, tmp_path):
    pg = open_shell(browser, w, h)
    fr = open_rp(pg)
    before = fr.evaluate(STATE)
    rows = menu_and_window(fr)
    assert rows == [['bg', 'Image pour le briefing…', 'JPEG', None], ['band', 'Bandes de carte…', 'kneeboard · .zip', None], ['rt', 'Route Tool…', '.lua', None]]
    assert fr.evaluate("() => document.getElementById('btn-export-menu').title") == 'Exporter l’image pour le briefing, les bandes de carte ou le fichier du Route Tool'
    only(fr, [2, 3])
    assert fr.evaluate("() => document.getElementById('bnd-total').textContent") == '3 planches · 1 414 × 2 000 px · JPEG'
    with pg.expect_download(timeout=120000) as dl:
        fr.locator('#bnd-zip').click()
        attendre(fr, "BND.busy && /^Planche [123] sur 3…$/.test(document.getElementById('bnd-zip').textContent)", 'le rendu en cours', delai=30000)
    path = tmp_path / dl.value.suggested_filename
    dl.value.save_as(path)
    attendre(fr, "!BND.busy && document.getElementById('bnd-modal').hidden", 'la fenêtre fermée', delai=30000)
    attendre(fr, "/3 planches téléchargées\\./.test(document.getElementById('toast').textContent)", 'le toast', lu="document.getElementById('toast').textContent")
    assert re.fullmatch(r'bandes_BEKAA___CAS_\d{8}-\d{6}\.zip', path.name)
    files = sheets_of(path)
    assert [f[0] for f in files] == ['BEKAA___CAS_02_COL-IP_1-2.jpg', 'BEKAA___CAS_02_COL-IP_2-2.jpg', 'BEKAA___CAS_03_IP-OBJ.jpg']
    assert all(f[1] == zipfile.ZIP_STORED and jpeg_size(f[2]) == (1414, 2000) for f in files)
    info = fr.evaluate('() => BND.info')
    assert [(x['i'], x['k'], x['n']) for x in info] == [(2, 1, 2), (2, 2, 2), (3, 1, 1)] and all(x['z'] == 13 for x in info)
    assert all(max(x['map']) <= 4000 for x in info)
    nav = fr.evaluate("() => { const tm = timing(); return [2, 3].map(i => ({ sec: tm.legs[i].sec, cap: tm.legs[i].cap, grid: gridBrg(S.theatre, S.points[i - 1], S.points[i]) })); }")
    col = rgb(fr.evaluate('() => routeColor()'))
    for x, f in zip(info, files):
        i = x['i']
        lg = nav[i - 2]
        a, b = x['pts'][i - 1], x['pts'][i]
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        assert abs(d / (LEGS[i - 1] * PX_PER_M(100000)) - 1) <= 0.005, (i, d)          # l'échelle, à 0,5 % du grand cercle
        assert abs(b[0] - a[0]) <= 1 and abs(a[0] - 707) <= 1 and b[1] < a[1], (a, b)     # verticale à 1 px, au milieu, montante
        north = (360 - x['north']['deg']) % 360
        assert abs((north - lg['grid'] + 180) % 360 - 180) <= 0.5, (north, lg)            # la flèche du nord : le cap grille du tableau, à 0,5°
        assert '%03d' % (round(lg['grid']) % 360) == lg['cap'] or lg['cap'] == '360'
        for m, tx, ty, num in x['ticks']:                                               # les minutes, à 1 px
            assert abs(ty - (a[1] + (b[1] - a[1]) * m * 60 / lg['sec'])) <= 1 and abs(tx - a[0]) <= 1
        ys = {m: a[1] + (b[1] - a[1]) * m * 60 / lg['sec'] - 170 for m in range(1, int(lg['sec'] // 60) + 1) if lg['sec'] / 60 - m >= 0.05}
        assert [t[0] for t in x['ticks']] == [m for m, y in ys.items() if -40 <= y <= 1784 + 40] and x['ticks']     # chaque minute de la branche que la bande montre
        assert abs(x['bar']['w'] - x['bar']['len'] * 1000 * PX_PER_M(100000)) < 1e-6
        # dans la planche : le tracé le long de la branche, rien à 14 px de part et d'autre, un trait de minute, la flèche du nord dorée
        on = [(a[0], a[1] + (b[1] - a[1]) * f) for f in (0.15, 0.4, 0.6, 0.85) if 190 < a[1] + (b[1] - a[1]) * f < 1930]
        off = [(p[0] + dx, p[1]) for p in on for dx in (-14, 14)]
        ticks = [(tx - 11, ty) for m, tx, ty, num in x['ticks'] if 190 < ty < 1930]
        ang = math.radians(x['north']['deg'])
        gold = [(x['north']['x'] - 3 * math.cos(ang) + 16 * math.sin(ang), x['north']['y'] - 3 * math.sin(ang) - 16 * math.cos(ang))]
        px = fr.evaluate(PIXELS, [base64.b64encode(f[2]).decode(), on + off + ticks + gold])
        n1, n2, n3 = len(on), len(off), len(ticks)
        assert on and all(near(c, col) for c in px[:n1]), px[:n1]
        assert not any(near(c, col, 30) for c in px[n1:n1 + n2]), px[n1:n1 + n2]
        assert all(near(c, col) for c in px[n1 + n2:n1 + n2 + n3]), px[n1 + n2:n1 + n2 + n3]
        assert near(px[-1], rgb('#f2c14e'), 60), px[-1]
    # l'échelle du fond, mesurée dans les pixels de la planche de la branche 3 : le motif des tuiles du banc (un trait bleu tous les 64 px de carte) se répète tous
    # les 64 · s px le long de l'axe x de la carte ; s et l'angle sont calculés ici (Web Mercator), sans BND.info
    a3, b3 = ROUTE['points'][2], ROUTE['points'][3]
    merc = lambda p: (math.radians(p['lon']), math.log(math.tan(math.pi / 4 + math.radians(p['lat']) / 2)))  # noqa: E731
    (ax, ay), (bx, by) = merc(a3), merc(b3)
    ang = math.atan2(bx - ax, by - ay)                                                  # le cap à l'écran (0 vers le haut) : le y de l'écran descend, celui de Mercator monte
    lat_mid = math.degrees(2 * math.atan(math.exp((ay + by) / 2)) - math.pi / 2)
    s_exp = 40075016.686 * math.cos(math.radians(lat_mid)) / (256 * 2 ** 13) * PX_PER_M(100000)
    ux, uy = math.cos(-ang), math.sin(-ang)
    lines = [{'x': 707 - uy * o, 'y': 1062 + ux * o, 'ux': ux, 'uy': uy} for o in range(-700, 701, 100)]
    runs = fr.evaluate(RUNS, [base64.b64encode(files[2][2]).decode(), lines])
    slopes = []
    for rr in runs:
        if not rr or any(b - a > 10 for a, b in rr):
            continue
        cs = [(a + b) / 2 for a, b in rr]
        if len(cs) < 6:
            continue
        d0 = sorted(y - x for x, y in zip(cs, cs[1:]))[(len(cs) - 1) // 2]
        ks = [round((c - cs[0]) / d0) for c in cs]
        n, mk, mc = len(cs), sum(ks) / len(cs), sum(cs) / len(cs)
        slopes.append(sum((k - mk) * (c - mc) for k, c in zip(ks, cs)) / sum((k - mk) ** 2 for k in ks))
    assert len(slopes) >= 4, runs
    period = sorted(slopes)[len(slopes) // 2]
    assert abs(period / (64 * s_exp) - 1) <= 0.005, (period, 64 * s_exp, slopes)
    # l'en-tête et le pied de la planche de la branche 3
    x = info[2]
    tm3 = fr.evaluate("() => { const tm = timing(); return [tm.legs[3].cap, speedText(tm.legs[3].v), fmtEte(tm.legs[3].sec), fmtDist(tm.legs[3].km), altText(S.points[3]), fmtElapsed(tm.el[3])]; }")
    assert x['headText'] == ['BRANCHE 3', 'IP → OBJ', '%s° · %s · ETE %s · %s · %s · T %s' % tuple(tm3)]
    assert info[0]['headText'][0] == 'BRANCHE 2 · 1/2' and info[1]['headText'][0] == 'BRANCHE 2 · 2/2'
    assert x['foot'] == 'BEKAA · CAS · SYRIE · cap en haut · nord grille · 1:100 000'
    # la carte est revenue exactement, sans erreur dans la console ; l'échelle est gardée
    attendre_images(fr, 3)
    same_state(before, fr.evaluate(STATE))
    assert json.loads(fr.evaluate("localStorage.getItem('rp_display_v1')"))['bandScale'] == 100000
    assert pg.errs == []


@needs_pw
def test_at_dpr_3_from_the_zoom_of_the_render_with_a_window_open_the_map_comes_back_whole(browser):
    pg = open_shell(browser, 345, 590, dpr=3)
    fr = open_rp(pg, zoom=13)
    fr.evaluate("() => { L.popup({ autoPan: false }).setLatLng([33.80, 36.35]).setContent('banc : une fenêtre ouverte').openOn(map); }")
    attendre_images(fr, 3)
    before = fr.evaluate(STATE)
    assert before['dpr'] == 3 and before['own'] is True and before['z'] == 13 and before['grid'][0] == 3 * before['size'][0] and before['popup'][2].startswith('banc : une fenêtre ouverte')
    menu_and_window(fr)
    only(fr, [3, 4])
    with pg.expect_download(timeout=120000) as dl:
        fr.locator('#bnd-zip').click()
    dl.value.path()
    attendre(fr, "!BND.busy && document.getElementById('bnd-modal').hidden", 'la fenêtre des bandes fermée', delai=60000)
    assert [x['z'] for x in fr.evaluate('() => BND.info')] == [13, 13]
    attendre_images(fr, 3)
    after = fr.evaluate(STATE)
    same_state(before, after)
    assert after['popup'][3] is True
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('w,h', SIZES)
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_the_window_its_texts_its_list_that_scrolls_its_targets_and_its_contrast(browser, w, h, lang):
    pg = open_shell(browser, w, h, lang=lang)
    fr = open_rp(pg)
    menu_and_window(fr)
    T = {'fr': ['BANDES DE CARTE', 'Une planche A4 par branche, cap en haut, à l’échelle ; une branche trop longue continue sur la planche suivante.', 'Échelle',
                ['1:50 000', '1:100 000', '1:250 000'], 'Branches', ['Toutes', 'Aucune'],
                ['1 · DÉPART → COL', '30,0 km · 2 planches'], '10 planches · 1 414 × 2 000 px · JPEG',
                'Le fond, la grille et les calques sont ceux de la carte. Les noms imprimés dans le fond tournent avec lui.', ['Vers le kneeboard', 'Télécharger (.zip)', 'Annuler'],
                '3 · IP → OBJ', '9,1 km · 1 planche'],
         'en': ['MAP STRIPS', 'One A4 sheet per leg, track up, to scale; a leg too long continues on the next sheet.', 'Scale',
                ['1:50,000', '1:100,000', '1:250,000'], 'Legs', ['All', 'None'],
                ['1 · DÉPART → COL', '30.0 km · 2 sheets'], '10 sheets · 1,414 × 2,000 px · JPEG',
                'The base map, grid and layers are those of the map. Names printed in the base map turn with it.', ['To the kneeboard', 'Download (.zip)', 'Cancel'],
                '3 · IP → OBJ', '9.1 km · 1 sheet']}[lang]
    got = fr.evaluate("""() => { const m = document.getElementById('bnd-modal'), tx = s => m.querySelector(s).textContent;
      return [getComputedStyle(m.querySelector('.ui-title')).textTransform === 'uppercase' ? tx('.ui-title').toUpperCase() : tx('.ui-title'), tx('.bnd-lead'), tx('#bnd-scale-lbl'),
        Array.from(m.querySelectorAll('#bnd-scales button')).map(b => b.textContent), tx('#bnd-legs-lbl'), [tx('#bnd-all'), tx('#bnd-none')],
        [tx('#bnd-list .rt-row .rt-nm'), tx('#bnd-list .rt-row .rt-n')], tx('#bnd-total'), tx('.bnd-note'),
        Array.from(m.querySelectorAll('.ui-actions .ui-btn')).map(b => b.textContent), m.querySelectorAll('#bnd-list .rt-nm')[2].textContent, m.querySelectorAll('#bnd-list .rt-n')[2].textContent]; }""")
    assert got == T
    assert fr.evaluate("() => [document.querySelector('#bnd-scales [aria-pressed=true]').dataset.den, document.getElementById('bnd-kb').classList.contains('primary'), document.getElementById('bnd-zip').classList.contains('primary')]") == ['100000', True, False]
    # l'échelle recalcule les lignes et le total ; Aucune rend les actions inactives ; Toutes les rend
    fr.locator('#bnd-scales [data-den="250000"]').click()
    assert fr.evaluate("() => [document.querySelectorAll('#bnd-list .rt-n')[0].textContent, document.getElementById('bnd-total').textContent]")[1].startswith('6 ')
    fr.locator('#bnd-none').click()
    assert fr.evaluate("() => [document.getElementById('bnd-kb').disabled, document.getElementById('bnd-zip').disabled, document.querySelectorAll('#bnd-list input:checked').length]") == [True, True, 0]
    fr.locator('#bnd-all').click()
    assert fr.evaluate("() => [document.getElementById('bnd-kb').disabled, document.getElementById('bnd-zip').disabled, document.querySelectorAll('#bnd-list input:checked').length]") == [False, False, 6]
    # la liste défile, le reste non ; les actions sont dans la fenêtre, visibles
    geo = fr.evaluate("""() => { const m = document.getElementById('bnd-modal'), p = m.querySelector('.ui-panel'), l = document.getElementById('bnd-list'), pr = p.getBoundingClientRect();
      const acts = Array.from(m.querySelectorAll('.ui-actions .ui-btn')).filter(b => !b.hidden).map(b => b.getBoundingClientRect());
      return { panelScroll: p.scrollHeight - p.clientHeight, listOverflow: getComputedStyle(l).overflowY, listH: l.clientHeight, listScroll: l.scrollHeight - l.clientHeight,
        acts: acts.every(r => r.top >= pr.top - 0.5 && r.bottom <= pr.bottom + 0.5 && r.bottom <= window.innerHeight && r.top >= 0), panelBottom: pr.bottom, vh: window.innerHeight }; }""")
    assert geo['panelScroll'] <= 0 and geo['listOverflow'] == 'auto' and geo['acts'] and geo['listH'] >= 44, geo
    if h < 700:
        assert geo['listScroll'] > 0, geo                                             # au téléphone, les six branches ne tiennent pas : la liste défile
        fr.evaluate("() => { document.getElementById('bnd-list').scrollTop = 10000; }")
        assert fr.evaluate("() => document.getElementById('bnd-list').scrollTop") > 0
    # 44 px au doigt
    if w < 700:
        small = fr.evaluate("""() => Array.from(document.querySelectorAll('#bnd-modal button, #bnd-modal .rt-row')).filter(e => !e.hidden && e.getClientRects().length).map(e => { const r = e.getBoundingClientRect(); return [e.id || e.className, r.width, r.height]; }).filter(x => x[1] < 44 || x[2] < 44)""")
        assert small == [], small
    # le contraste des textes, dans les quatre thèmes (au repos : le pointeur hors de la fenêtre)
    pg.mouse.move(1, 1)
    for th in THEMES:
        fr.evaluate('(t) => document.body.setAttribute("data-theme", t)', th)
        cs = fr.evaluate("""() => { const rgba = s => { const m = s.match(/rgba?\\(([^)]+)\\)/); if (!m) return null; const v = m[1].split(',').map(Number); return [v[0], v[1], v[2], v.length > 3 ? v[3] : 1]; };
          const lum = c => { const f = x => { x /= 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
          const sel = '#bnd-modal .ui-title, #bnd-modal .rt-note, #bnd-modal .rt-lbl, #bnd-modal .ui-seg-btn, #bnd-modal .ui-btn:not([hidden]):not(:disabled), #bnd-modal .rt-nm, #bnd-modal .rt-n, #bnd-modal .bnd-total';
          return Array.from(document.querySelectorAll(sel)).map(e => { const chain = []; for (let p = e; p; p = p.parentElement) chain.unshift(p);
            let bg = [255, 255, 255]; chain.forEach(p => { const c = rgba(getComputedStyle(p).backgroundColor); if (c && c[3] > 0) bg = bg.map((v, i) => v * (1 - c[3]) + c[i] * c[3]); });
            const fg = rgba(getComputedStyle(e).color), a = fg[3], col = bg.map((v, i) => v * (1 - a) + fg[i] * a), l1 = lum(col), l2 = lum(bg);
            return [e.id || e.className, Math.round((Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05) * 100) / 100]; }); }""")
        assert cs and all(x[1] >= 4.5 for x in cs), (th, [x for x in cs if x[1] < 4.5])
    # Échap ferme la fenêtre, le focus revient au bouton du menu
    fr.evaluate('() => document.body.setAttribute("data-theme", "cw-nato")')
    pg.keyboard.press('Escape')
    attendre(fr, "document.getElementById('bnd-modal').hidden", 'la fenêtre fermée')
    assert pg.errs == []


@needs_pw
def test_the_entry_is_off_below_two_points(browser):
    pg = open_shell(browser, 1280, 800)
    fr = open_rp(pg)
    fr.evaluate("() => { S.points = S.points.slice(0, 1); renderAll(); }")
    fr.evaluate("() => document.getElementById('btn-export-menu').click()")
    attendre(fr, "!!document.getElementById('ex-panel')", 'le menu Exporter')
    assert fr.evaluate("() => { const r = document.querySelector('#ex-panel .tbm-opt[data-k=band]'); return [r.getAttribute('aria-disabled'), r.title]; }") == ['true', 'Il faut au moins deux points.']
    fr.evaluate("() => document.querySelector('#ex-panel .tbm-opt[data-k=band]').click()")
    attendre_images(fr, 3)
    assert fr.evaluate("() => document.getElementById('bnd-modal').hidden") is True
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('w,h', SIZES)
def test_cancel_during_the_render_and_a_failure_give_the_map_back(browser, w, h):
    pg = open_shell(browser, w, h)
    fr = open_rp(pg)
    before = fr.evaluate(STATE)
    menu_and_window(fr)
    downloads = []
    pg.on('download', lambda d: downloads.append(d))
    fr.locator('#bnd-zip').click()
    attendre(fr, "BND.busy && document.getElementById('bnd-zip').textContent === 'Planche 1 sur 10…'", 'la première planche en cours', delai=30000)
    fr.locator('#bnd-cancel').click()
    attendre(fr, "!BND.busy && document.getElementById('bnd-modal').hidden", 'le rendu arrêté, la fenêtre fermée', delai=60000)
    assert 1 <= fr.evaluate('() => BND.info.length') <= 2                               # arrêté après la planche en cours
    attendre_images(fr, 3)
    same_state(before, fr.evaluate(STATE))
    assert downloads == [] and 'téléchargée' not in fr.evaluate("() => document.getElementById('toast').textContent")
    # Échap pendant le rendu : comme Annuler
    menu_and_window(fr)
    fr.locator('#bnd-zip').click()
    attendre(fr, "BND.busy && document.getElementById('bnd-zip').textContent === 'Planche 1 sur 10…'", 'la première planche en cours', delai=30000)
    pg.keyboard.press('Escape')
    attendre(fr, "!BND.busy && document.getElementById('bnd-modal').hidden", 'le rendu arrêté par Échap, la fenêtre fermée', delai=60000)
    assert 1 <= fr.evaluate('() => BND.info.length') <= 2
    attendre_images(fr, 3)
    same_state(before, fr.evaluate(STATE))
    assert downloads == []
    # un échec (html2canvas refuse) : le message, la carte revenue, la fenêtre reste ouverte
    menu_and_window(fr)
    only(fr, [4])
    fr.evaluate("() => { window.__h2c = window.html2canvas; window.html2canvas = () => Promise.reject(new Error('banc : échec voulu')); }")
    fr.locator('#bnd-zip').click()
    attendre(fr, "!BND.busy && /Les bandes n’ont pas pu être faites\\./.test(document.getElementById('toast').textContent)", 'le toast d\'échec', delai=30000)
    fr.evaluate("() => { window.html2canvas = window.__h2c; }")
    assert fr.evaluate("() => [document.getElementById('bnd-modal').hidden, document.getElementById('bnd-zip').disabled, document.getElementById('bnd-zip').textContent]") == [False, False, 'Télécharger (.zip)']
    attendre_images(fr, 3)
    same_state(before, fr.evaluate(STATE))
    assert downloads == [] and pg.errs == []


class TileServer:
    """Un vrai serveur HTTP d'une autre origine (127.0.0.1, un port libre) : il envoie Access-Control-Allow-Origin ou non (le banc de Playwright ne contrôle pas CORS)."""
    def __init__(self, acao):
        hits = self.hits = []

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                hits.append((self.path, self.headers.get('Origin')))
                self.send_response(200)
                self.send_header('Content-Type', 'image/png')
                self.send_header('Content-Length', str(len(TILE)))
                if acao:
                    self.send_header('Access-Control-Allow-Origin', '*')
                self.end_headers()
                self.wfile.write(TILE)

        class TS(socketserver.ThreadingMixIn, http.server.HTTPServer):
            daemon_threads = True
        self.srv = TS(('127.0.0.1', 0), H)
        self.port = self.srv.server_address[1]
        self.th = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.th.start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


@needs_pw
@pytest.mark.parametrize('w,h', SIZES)
def test_a_base_map_host_without_cors_gives_a_partial_sheet_and_the_message(browser, w, h, tmp_path):
    for acao in (False, True):
        srv = TileServer(acao)
        try:
            pg = open_shell(browser, w, h)
            fr = open_rp(pg)
            fr.evaluate("""(u) => { baseLayers.forEach(l => map.removeLayer(l)); baseLayers = [L.tileLayer(u, { maxZoom: 18, attribution: 'banc' }).addTo(map)]; }""",
                        'http://127.0.0.1:%d/{z}/{x}/{y}.png' % srv.port)
            attendre_tiles(fr)
            pg.errs[:] = [e for e in pg.errs if e.startswith('pageerror')]
            before = fr.evaluate(STATE)
            menu_and_window(fr)
            only(fr, [4])
            n0 = len(srv.hits)
            with pg.expect_download(timeout=60000) as dl:
                fr.locator('#bnd-zip').click()
            dl.value.save_as(tmp_path / ('cors_%d.zip' % acao))
            attendre(fr, "!BND.busy && document.getElementById('bnd-modal').hidden", 'la fenêtre fermée', delai=30000)
            toast = fr.evaluate("() => document.getElementById('toast').textContent")
            info = fr.evaluate('() => BND.info')
            files = sheets_of(tmp_path / ('cors_%d.zip' % acao))
            assert len(files) == 1 and jpeg_size(files[0][2]) == (1414, 2000)
            host = '127.0.0.1:%d' % srv.port
            with_origin = [p for p, o in srv.hits[n0:] if o]
            if acao:
                assert info[0]['partial'] is False and toast == '1 planche téléchargée.' and pg.errs == []
            else:
                assert info[0]['partial'] is True
                assert toast == '1 planche téléchargée. Une partie du fond n’a pas pu être lue (%s) : 1 planche incomplète.' % host
                assert len(with_origin) == 1                                           # une seule lecture avec CORS : la lecture d'essai, aucune requête de html2canvas
                # la console : pour l'hôte refusé, au plus les deux erreurs de la lecture d'essai (le message CORS et son échec réseau, tous deux sur l'adresse
                # de la tuile lue), aucune erreur venant du rendu
                probe_url = 'http://%s%s' % (host, with_origin[0])
                per_host = [e for e in pg.errs if host in e]
                assert per_host == pg.errs and 1 <= len(per_host) <= 2, pg.errs
                assert all(probe_url in e for e in per_host), (probe_url, pg.errs)
                assert any('CORS' in e for e in per_host), pg.errs
                # sans le fond, la planche garde la route : le tracé au milieu de la branche
                x = info[0]
                a, b = x['pts'][3], x['pts'][4]
                px = fr.evaluate(PIXELS, [base64.b64encode(files[0][2]).decode(), [(a[0], (a[1] + b[1]) / 2), (200, 400)]])
                assert near(px[0], rgb(fr.evaluate('() => routeColor()'))) and near(px[1], rgb('#e6dcc2'), 12), px
            attendre_images(fr, 3)
            same_state(before, fr.evaluate(STATE))
            pg.context.close()
        finally:
            srv.close()


def fc_rows(fc):
    return fc.evaluate("() => Array.from(document.querySelectorAll('#blk-kb .kb-row')).map(r => [r.querySelector('.kb-t').textContent, r.querySelector('.kb-s').textContent, r.querySelector('.kb-th').textContent])")


@needs_pw
@pytest.mark.parametrize('w,h', SIZES)
def test_to_the_kneeboard_of_the_flight_configurator_in_the_shell(browser, w, h):
    pg = open_shell(browser, w, h)
    fr = open_rp(pg)
    menu_and_window(fr)
    only(fr, [4, 3])
    fr.locator('#bnd-kb').click()
    attendre(fr, "!BND.busy && /2 planches envoyées au kneeboard de CAESAR\\./.test(document.getElementById('toast').textContent)", 'le toast de l\'envoi', delai=60000,
             lu="document.getElementById('toast').textContent")
    assert fr.evaluate("() => document.getElementById('bnd-modal').hidden") is True
    pg.evaluate("openModule('fc')")
    fc = pg.query_selector('#iframe-fc').content_frame()
    attendre(fc, "typeof KB === 'object' && document.querySelectorAll('#blk-kb .kb-row').length >= 2", 'les pages au Flight Configurator', delai=30000)
    r = fc_rows(fc)[-2:]
    assert [x[0] for x in r] == ['Bande 3 IP→OBJ', 'Bande 4 OBJ→BREAK']                      # dans l'ordre des branches
    assert all(x[1] == 'Envoyée du Route Planner · perdue au rechargement' for x in r)
    assert fc.evaluate("() => { const f = S.flights[S.sel.f], l = f.kneeboard.slice(-2); return l.map(x => [x.src, x.tool]).concat(l.map(x => [KB.mem.get(x.id).type, KB.mem.get(x.id).size > 0])); }") == \
        [['sent', 'rp'], ['sent', 'rp'], ['image/jpeg', True], ['image/jpeg', True]]
    fc.evaluate("() => { KB.mem.clear(); renderAll(); }")
    attendre(fc, "Array.from(document.querySelectorAll('#blk-kb .kb-th')).slice(-2).every(e => e.textContent === 'RP')", 'le sigle RP')
    assert [x[1] for x in fc_rows(fc)[-2:]] == ['Envoyée du Route Planner · perdue : à renvoyer'] * 2
    assert pg.errs == []


@needs_pw
def test_to_the_kneeboard_without_a_group_renders_nothing(browser):
    pg = open_shell(browser, 1280, 800, groups=('fl',))
    pg.evaluate("() => { localStorage.removeItem('flight_set_v1'); }")
    fr = open_rp(pg)
    pg.evaluate("() => { if (iframes.fc) { iframes.fc.remove(); delete iframes.fc; } }")
    menu_and_window(fr)
    only(fr, [4])
    fr.locator('#bnd-kb').click()
    attendre(fr, "!BND.busy && /Créez d’abord un groupe dans le Flight Configurator\\./.test(document.getElementById('toast').textContent)", 'le toast sans groupe', delai=30000,
             lu="document.getElementById('toast').textContent")
    assert fr.evaluate('() => [BND.info.length, document.getElementById("bnd-modal").hidden]') == [0, False]
    assert pg.errs == []
