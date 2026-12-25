"""Route Planner : nos captures de la carte F10 sur Syria (« Carte DCS » et « Sat DCS »), et « Sat réel » (Esri), jouées sur le shell construit (chromium, 1 280 x 800).
Aucun réseau : les requêtes hors file:/data:/blob: sont notées puis servies (nos tuiles, leur fichier tuiles.json, les tuiles des autres théâtres) ou refusées. Les contrôles
passent par le DOM et les requêtes. Deux cas pour les deux fonds : sans fichier tuiles.json (404) la couche de base (THEATRE_TILES), sans « ?e= » ; avec le fichier que le banc sert (un passage z8-z15,
l'emprise de la couche de base) les mêmes zooms et la même emprise, avec l'édition du fichier dans l'adresse des tuiles."""
import json
import math
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT / 'tests' / 'fixtures' / 'rp_papier'))
from banc_attente import attendre, attendre_images, attendre_theatre, viser  # noqa: E402
import fabriquer as FAB  # noqa: E402
import test_rp_papier as TP  # noqa: E402
from test_rp_papier import PT, needs_pw, close, set_theatre, choose, attribution  # noqa: E402,F401


TOPO_A_L_OUVERTURE = """(() => { const w = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) {
  if (k === 'route_state_v1' && typeof v === 'string') v = v.replace('"layer":"dcs"', '"layer":"topo"'); return w.call(this, k, v); }; })();"""


def open_rp(br, *a, **k):
    """Le Route Planner sur l'exemple, au fond Topographique dès l'ouverture : l'exemple s'ouvre sur la Carte DCS (fond par défaut), ces tests contrôlent ce qui suit le choix d'un fond."""
    pg, fr = TP.open_rp(br, *a, avant=TOPO_A_L_OUVERTURE, **k)
    assert fr.evaluate("S.ui.layer") == 'topo'
    return pg, fr

browser = TP.browser
ALT = PT + 'alt-syria/'
SAT = PT + 'sat-syria/'
BOUNDS = (31.00, 32.10, 38.25, 41.15)              # sud, ouest, nord, est
MIRROR_HOST = 'https://miroir.test'
MIRROR_CFG = '{"configSchemaVersion":1,"dcs":{"url":"/dcs/{key}/{z}/{x}/{y}.png"}}'
OLYMPUS = 'https://maps.dcsolympus.com/'
ESRI = 'https://server.arcgisonline.com/'
ED_FR = 'Carte DCS © Eagle Dynamics'
ED_EN = 'DCS map © Eagle Dynamics'
TILE = FAB.png(256, 256, (40, 120, 200))
CORS = {'Access-Control-Allow-Origin': '*', 'Content-Type': 'image/png'}
JSON_CORS = {'Access-Control-Allow-Origin': '*', 'Content-Type': 'application/json'}
# le fichier tuiles.json que le banc sert, par couche (les éditions sont celles de ce fichier de banc, pas celles de l'hôte de nos tuiles) : un passage z8-z15, l'emprise de la couche de base
SERVED = {'alt-syria': ('20261121', 'png'), 'sat-syria': ('20261128', 'webp'), 'alt-germanycoldwar': ('20261218', 'png')}
GCW = PT + 'alt-germanycoldwar/'
GCW_BOUNDS = [[47.5742, 4.6260], [56.3497, 17.5297]]


def tuiles_json(layer):
    ed, ext = SERVED[layer]
    if layer == 'alt-germanycoldwar':
        return json.dumps({'format': 'dcs-tiles-layer-v1', 'couche': 'alt', 'theatre': 'germanycoldwar', 'edition': ed, 'ext': ext,
                           'passages': [{'nom': 'z8-z13', 'minNativeZoom': 8, 'maxNativeZoom': 13, 'bounds': GCW_BOUNDS},
                                        {'nom': 'z14-z15', 'minNativeZoom': 14, 'maxNativeZoom': 15, 'bounds': GCW_BOUNDS}]})
    return json.dumps({'format': 'dcs-tiles-layer-v1', 'couche': layer.split('-')[0], 'theatre': 'syria', 'edition': ed, 'ext': ext,
                       'passages': [{'nom': 'z8-z15', 'minNativeZoom': 8, 'maxNativeZoom': 15, 'bounds': [[31.0, 32.1], [38.25, 41.15]]}]})


def tile_box(z, x, y):
    n = 2.0 ** z
    lat = lambda yy: math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * yy / n))))
    return lat(y + 1), x / n * 360 - 180, lat(y), (x + 1) / n * 360 - 180


def inside(u):
    m = re.search(r'/(\d+)/(\d+)/(\d+)\.(?:png|webp)(?:\?e=\d{8}(?:-[a-z])?)?$', u)
    z, x, y = map(int, m.groups())
    s, w, n, e = tile_box(z, x, y)
    return 8 <= z <= 15 and s < BOUNDS[2] and n > BOUNDS[0] and w < BOUNDS[3] and e > BOUNDS[1]


def serve_tiles(pg, files=False):
    """Sert toute tuile demandée (la nôtre, celles de l'hôte, d'Olympus, d'Esri) pour que la page l'affiche ; tout est noté dans pg.bench.log.
    files : le fichier tuiles.json de chaque couche est servi (le fichier du banc, SERVED) ; sinon il manque (404)."""
    base = pg.bench.handler

    def h(route):
        url = route.request.url
        if url.endswith('/tuiles.json') and url.startswith((PT + 'alt-', PT + 'sat-')):
            pg.bench.log.append(url)
            layer = url[len(PT):].split('/')[0]
            if files and layer in SERVED:
                return route.fulfill(status=200, headers=JSON_CORS, body=tuiles_json(layer))
            return route.fulfill(status=404, headers={'Access-Control-Allow-Origin': '*'}, body='')
        if url.startswith((PT + 'alt-', PT + 'sat-', MIRROR_HOST, OLYMPUS, ESRI)):
            pg.bench.log.append(url)
            return route.fulfill(status=200, headers=CORS, body=TILE)
        return base(route)
    pg.unroute('**/*')
    pg.route('**/*', h)


def tile_urls(log, start=0):
    """Les adresses de tuiles notées (hors fichiers tuiles.json)."""
    return [u for u in log[start:] if not u.endswith('/tuiles.json')]


def tiles_seen(fr):
    return fr.evaluate("__RP.baseLayers.reduce((n, l) => n + l.getContainer().querySelectorAll('img.leaflet-tile-loaded').length, 0)")


def pose(fr, lat, lon, z, attend=True):
    viser(fr, lat, lon, z)
    attendre_images(fr, 4)
    if attend:
        attendre(fr, "__RP.baseLayers.every(l => l.getContainer().querySelectorAll('img.leaflet-tile:not(.leaflet-tile-loaded)').length === 0) && __RP.baseLayers.some(l => l.getContainer().querySelectorAll('img.leaflet-tile-loaded').length > 0)",
                 'les tuiles de la vue chargées', lu="__RP.baseLayers.map(l => l.getContainer().querySelectorAll('img.leaflet-tile').length)", delai=20000)


@needs_pw
@pytest.mark.parametrize('files', [False, True], ids=['sans-fichier', 'avec-fichier'])
@pytest.mark.parametrize('mirror', [False, True])
@pytest.mark.parametrize('fond', ['dcs', 'sat'])
def test_syria_shows_only_our_tiles_in_their_zone_with_their_credit(browser, fond, mirror, files):
    pg, fr = open_rp(browser)
    serve_tiles(pg, files)
    if mirror:
        fr.evaluate("(c) => localStorage.setItem('map_layers_v1', c)", MIRROR_CFG)
        assert fr.evaluate("readMirrorUrl()") == '/dcs/{key}/{z}/{x}/{y}.png'
    assert fr.evaluate("S.theatre") == 'Syria'
    prefix, ext = (ALT, '.png') if fond == 'dcs' else (SAT, '.webp')
    layer = 'alt-syria' if fond == 'dcs' else 'sat-syria'
    suffix = ('?e=' + SERVED[layer][0]) if files else ''          # l'édition du fichier, quand il est servi ; sinon la couche de base, sans « ?e= »
    n0 = n_choose = len(pg.bench.log)
    choose(fr, fond)
    if files:       # les tuiles demandées avant la lecture du fichier sont celles de la couche de base, sans « ?e= » : on compte à partir de la lecture
        attendre(fr, "OT.got.has('%s') && __RP.baseLayers.length === 1 && __RP.baseLayers[0]._url.indexOf('?e=') !== -1" % layer, 'le fichier tuiles.json lu, la couche refaite', lu='[[...OT.got.keys()], __RP.baseLayers.map(l => l._url)]')
        n0 = len(pg.bench.log)
    pose(fr, 34.8, 35.8, 7)
    pose(fr, 33.5, 36.3, 12)
    pose(fr, 36.2, 37.2, 15)
    got = tile_urls(pg.bench.log, n0)
    assert got and all(u.startswith(prefix) and u.endswith(ext + suffix) for u in got), got
    assert all(inside(u) for u in got), [u for u in got if not inside(u)]
    zs = {int(u[len(prefix):].split('/')[0]) for u in got}
    assert min(zs) == 8 and max(zs) == 15, zs
    # la couche : une seule, avec les options de la règle
    assert fr.evaluate("__RP.baseLayers.length") == 1
    o = fr.evaluate("(() => { const l = __RP.baseLayers[0], b = l.options.bounds; return [l.options.minNativeZoom, l.options.maxNativeZoom, l.options.maxZoom, !!l.options.mirrorOnly, [b[0][0], b[0][1], b[1][0], b[1][1]]]; })()")
    assert o == [8, 15, 18, False, list(BOUNDS)], o
    assert fr.evaluate("__RP.baseLayers[0]._url") == prefix + '{z}/{x}/{y}' + ext + suffix
    # le fichier de ce fond : une seule lecture depuis le choix du fond
    assert pg.bench.log[n_choose:].count(prefix + 'tuiles.json') == 1, pg.bench.log[n_choose:]
    # hors de l'emprise : aucune demande
    n1 = len(pg.bench.log)
    pose(fr, 29.0, 45.5, 10, attend=False)
    pose(fr, 28.5, 46.0, 12, attend=False)
    assert tile_urls(pg.bench.log, n1) == [], pg.bench.log[n1:]
    # ni miroir, ni Olympus, ni Esri, tout du long
    assert not [u for u in pg.bench.log if u.startswith((MIRROR_HOST, OLYMPUS, ESRI))], pg.bench.log
    assert not [u for u in pg.bench.log if '/outils/tuiles/' in u]
    # la mention, puis le changement de langue
    assert ED_FR in attribution(fr).replace(' ', ' '), attribution(fr)
    assert 'Olympus' not in attribution(fr) and 'Esri' not in attribution(fr)
    assert fr.evaluate("document.querySelector('.leaflet-control-attribution a[href=\"https://www.digitalcombatsimulator.com/\"]').textContent") == 'Eagle Dynamics'
    fr.evaluate("setLang('en'); 0")
    attendre(fr, "__RP.map.attributionControl.getContainer().textContent.indexOf('DCS map') !== -1", 'la mention en anglais', lu="__RP.map.attributionControl.getContainer().textContent")
    assert ED_EN in attribution(fr).replace(' ', ' '), attribution(fr)
    assert pg.errs == []
    close(pg)


@needs_pw
def test_the_menu_keeps_its_rows_and_the_other_theatres_are_as_before(browser):
    pg, fr = open_rp(browser)
    serve_tiles(pg)
    syria = [(r['id'], r['txt']) for r in TP.rows(fr)]
    assert [i for i, _ in syria][:3] == ['dcs', 'topo', 'sat'] or {'dcs', 'topo', 'sat'} <= {i for i, _ in syria}, syria
    set_theatre(fr, 'Caucasus')
    cau = [(r['id'], r['txt']) for r in TP.rows(fr)]
    assert {'dcs', 'topo', 'sat', 'sat-reel'} <= {i for i, _ in cau}
    assert all(dict(syria)[k] == dict(cau)[k] for k in ('dcs', 'sat', 'sat-reel'))
    # Caucase : « Carte DCS » (copie publique, puis Olympus) et « Sat réel » (Esri), attributions d'origine
    n0 = len(pg.bench.log)
    choose(fr, 'dcs')
    pose(fr, 43.0, 41.6, 8)
    got = pg.bench.log[n0:]
    assert got and all(u.startswith((PT + 'alt-caucasus/', OLYMPUS)) for u in got), got
    assert not [u for u in got if u.startswith((ALT, SAT))]
    assert 'DCS Olympus' in attribution(fr) and 'Eagle Dynamics' not in attribution(fr)
    n1 = len(pg.bench.log)
    choose(fr, 'sat-reel')
    pose(fr, 43.0, 41.6, 8)
    got = pg.bench.log[n1:]
    assert got and all(u.startswith(ESRI) for u in got), got
    assert 'Esri' in attribution(fr) and 'Eagle Dynamics' not in attribution(fr)
    # GermanyCW : Carte DCS avec ses niveaux de la base (5 couches avec le miroir) ; sans notre couche : le chemin du miroir reste dans le code (DCS_EXTRA), on le teste en retirant l'entrée de THEATRE_TILES
    fr.evaluate("delete THEATRE_TILES.GermanyCW")
    set_theatre(fr, 'GermanyCW')
    choose(fr, 'dcs')
    attendre(fr, "__RP.baseLayers.length === 5", 'les cinq couches de GermanyCW', lu="__RP.baseLayers.length")
    assert fr.evaluate("__RP.baseLayers.map(l => [l.options.minNativeZoom, l.options.maxNativeZoom, l.options.minZoom, !!l.options.mirrorOnly])") == \
        [[1, 11, 1, False], [13, 13, 11, False], [14, 14, 14, True], [15, 15, 13, False], [16, 16, 16, True]]
    assert pg.errs == []
    close(pg)


@needs_pw
def test_cold_war_germany_shows_only_our_tiles_with_their_credit_and_real_satellite_is_esri(browser):
    pg, fr = open_rp(browser)
    serve_tiles(pg, True)
    set_theatre(fr, 'GermanyCW')
    n_choose = len(pg.bench.log)
    choose(fr, 'dcs')
    attendre(fr, "OT.got.has('alt-germanycoldwar') && __RP.baseLayers.length === 2 && __RP.baseLayers.every(l => l._url.indexOf('?e=20261218') !== -1)",
             'le fichier tuiles.json lu, deux couches', lu='[[...OT.got.keys()], __RP.baseLayers.map(l => l._url)]')
    n0 = len(pg.bench.log)
    pose(fr, 52.4, 11.8, 10)
    pose(fr, 52.4, 11.8, 14)
    got = tile_urls(pg.bench.log, n0)
    assert got and all(u.startswith(GCW) and u.endswith('.png?e=20261218') for u in got), got
    assert not [u for u in pg.bench.log[n_choose:] if u.startswith((MIRROR_HOST, OLYMPUS, ESRI)) or '/alt-GermanyCW/' in u], pg.bench.log[n_choose:]
    assert pg.bench.log[n_choose:].count(GCW + 'tuiles.json') == 1
    assert ED_FR in attribution(fr).replace(' ', ' '), attribution(fr)
    assert 'Olympus' not in attribution(fr)
    assert fr.evaluate("theatreTiles('sat')") is None
    n1 = len(pg.bench.log)
    choose(fr, 'sat-reel')
    pose(fr, 52.4, 11.8, 10)
    got = tile_urls(pg.bench.log, n1)
    assert got and all(u.startswith(ESRI) for u in got), got
    assert 'Esri' in attribution(fr) and 'Eagle Dynamics' not in attribution(fr)
    assert pg.errs == []
    close(pg)


@needs_pw
def test_on_syria_real_satellite_asks_esri_only_and_dcs_satellite_ours_only(browser):
    pg, fr = open_rp(browser)
    serve_tiles(pg)
    for fond, chez, credit, autre in (('sat-reel', ESRI, 'Esri', 'Eagle Dynamics'), ('sat', SAT, 'Eagle Dynamics', 'Esri')):
        choose(fr, 'topo')
        n0 = len(pg.bench.log)
        choose(fr, fond)
        pose(fr, 34.8, 35.8, 9)
        got = tile_urls(pg.bench.log, n0)
        assert got and all(u.startswith(chez) for u in got), (fond, got)
        assert credit in attribution(fr) and autre not in attribution(fr), (fond, attribution(fr))
    assert pg.errs == []
    close(pg)


@needs_pw
@pytest.mark.parametrize('theatre,kept', [('Caucasus', 'sat-reel'), ('Syria', 'sat')])
def test_a_saved_satellite_opens_with_the_same_picture(browser, theatre, kept):
    pg, fr = open_rp(browser)
    saved = fr.evaluate("Object.fromEntries(Object.entries(localStorage))")
    close(pg)
    st = json.loads(saved['route_state_v1'])
    st['theatre'] = theatre
    st['ui']['layer'] = 'sat'
    seed = dict(saved, route_state_v1=json.dumps(st), mp_theatre_v1=json.dumps({'theatre': theatre}))
    pg, fr = TP.open_rp(browser, seed=seed)
    attendre_theatre(fr, theatre)
    attendre(fr, 'S.ui.layer === arg', 'le fond %s' % kept, lu='S.ui.layer', arg=kept)
    assert json.loads(fr.evaluate("localStorage.getItem('route_state_v1')"))['ui']['layer'] == kept
    assert pg.errs == []
    close(pg)


@needs_pw
def test_leaving_syria_on_dcs_satellite_lays_real_satellite(browser):
    pg, fr = open_rp(browser)
    serve_tiles(pg)
    choose(fr, 'sat')
    set_theatre(fr, 'Caucasus')
    attendre(fr, "S.ui.layer === 'sat-reel'", 'le fond Sat réel', lu='S.ui.layer')
    n0 = len(pg.bench.log)
    pose(fr, 43.0, 41.6, 9)
    got = tile_urls(pg.bench.log, n0)
    assert got and all(u.startswith(ESRI) for u in got), got
    assert fr.evaluate("__RP.baseLayers.map(l => l._url)") == [fr.evaluate("SAT_URL")]
    assert 'Esri' in attribution(fr) and 'Eagle Dynamics' not in attribution(fr)
    assert json.loads(fr.evaluate("localStorage.getItem('route_state_v1')"))['ui']['layer'] == 'sat-reel'
    assert pg.errs == []
    close(pg)


@needs_pw
def test_dcs_satellite_is_greyed_out_where_there_is_no_capture(browser):
    pg, fr = open_rp(browser)
    serve_tiles(pg)
    sat = lambda: next(r for r in TP.rows(fr) if r['id'] == 'sat')
    assert not sat()['off']
    for th in ('Caucasus', 'GermanyCW', 'Iraq'):
        set_theatre(fr, th)
        r = sat()
        assert r['off'] and r['title'] == fr.evaluate("t('bm.sat.off')"), (th, r)
        assert not next(x for x in TP.rows(fr) if x['id'] == 'sat-reel')['off']
        avant = fr.evaluate("S.ui.layer")
        TP.menu(fr, True)
        fr.evaluate("document.querySelector('#dsp-panel [data-base=sat]').click()")
        TP.menu(fr, False)
        assert fr.evaluate("S.ui.layer") == avant != 'sat', th
    set_theatre(fr, 'Syria')
    assert not sat()['off']
    assert pg.errs == []
    close(pg)


LARGEUR = """() => { const p = document.getElementById('dsp-panel'), b = [...p.querySelectorAll('[data-base]')], r = p.getBoundingClientRect();
  return { n: b.length, panel: [r.left >= -0.5, r.right <= innerWidth + 0.5, p.scrollWidth <= p.clientWidth],
    hors: b.filter(x => { const q = x.getBoundingClientRect(); return q.left < r.left - 0.5 || q.right > r.right + 0.5; }).map(x => x.textContent),
    coupes: b.filter(x => x.scrollWidth > x.clientWidth || x.scrollHeight > x.clientHeight).map(x => x.textContent) }; }"""


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
@pytest.mark.parametrize('w,h,touch', [(1366, 768, False), (390, 844, True)])
def test_the_base_map_buttons_fit_the_menu(browser, w, h, touch, lang):
    pg, fr = open_rp(browser, w, h, touch, lang)
    serve_tiles(pg)
    set_theatre(fr, 'Caucasus')
    for th in ('cw-nato', 'cartes-jour', 'archives-jour'):
        pg.evaluate('(t) => setTheme(t)', th)
        attendre(fr, "document.body.getAttribute('data-theme') === arg", 'le thème ' + th, arg=th)
        fr.evaluate("document.fonts.ready.then(() => true)")
        TP.menu(fr, True)
        g = fr.evaluate(LARGEUR)
        TP.menu(fr, False)
        assert g['n'] == 8 and g['panel'] == [True, True, True] and g['hors'] == [] and g['coupes'] == [], (th, g)
    assert pg.errs == []
    close(pg)
