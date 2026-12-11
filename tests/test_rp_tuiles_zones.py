"""Route Planner : les tuiles fines de nos captures ne sont demandées que dans les zones réellement capturées (champ `zones` d'un passage de tuiles.json), jouées sur le shell construit
(chromium, 1 280 x 800). Aucun réseau : le banc de test_retours_train_2 sert les tuiles et les fichiers tuiles.json. Les contrôles passent par le DOM et les requêtes, jamais par une capture."""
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
from banc_attente import attendre  # noqa: E402
import test_retours_train_2 as TR  # noqa: E402
from test_retours_train_2 import Files, serve, layers, doc, WIDE, FINE  # noqa: E402
from test_rp_tuiles_syria import open_rp, close, choose, pose, tile_urls, tile_box, ALT, SAT, needs_pw, browser  # noqa: E402,F401

ZA = [[36.9990, 35.4240], [37.0010, 35.4260]]          # deux petites zones : une fraction de la vue au z17
ZB = [[33.3990, 36.4990], [33.4010, 36.5010]]
IN = (37.0, 35.4250)                                    # au centre de ZA
OUT = (35.0, 38.0)                                      # dans l'emprise du passage de détail, hors de toute zone
DETAIL = {'nom': 'detail', 'minNativeZoom': 16, 'maxNativeZoom': 17, 'bounds': FINE}


def passages(zones=True):
    d = dict(DETAIL)
    if zones:
        d['zones'] = [ZA, ZB]
    return [{'nom': 'large', 'minNativeZoom': 8, 'maxNativeZoom': 13, 'bounds': WIDE},
            {'nom': 'fin', 'minNativeZoom': 14, 'maxNativeZoom': 15, 'bounds': FINE}, d]


def served(layer_ext, zones=True):
    f = Files()
    for k, (ed, ext) in TR.EDITIONS.items():
        f.docs[k] = (200, json.dumps(doc(k, ed, ext, passages(zones))))
    return f


def addr(u):
    m = re.search(r'/(\d+)/(\d+)/(\d+)\.(?:png|webp)', u)
    return tuple(map(int, m.groups()))


def fine_asked(log, start):
    return {addr(u) for u in tile_urls(log, start) if addr(u)[0] >= 16}


def mercator(lat, lon, z):
    n = 256 * 2.0 ** z
    return (lon + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n


def view_tiles(fr, z):
    """Les tuiles du zoom z que Leaflet demande pour la vue posée : la taille de la carte et son centre lus dans la page, la projection de Web Mercator calculée ici."""
    w, h, lat, lng = fr.evaluate("(() => { const s = __RP.map.getSize(), c = __RP.map.getCenter(); return [s.x, s.y, c.lat, c.lng]; })()")
    cx, cy = mercator(lat, lng, z)
    x0, y0 = round(cx - w / 2), round(cy - h / 2)
    return [(z, x, y) for x in range(math.floor(x0 / 256), math.ceil((x0 + w) / 256)) for y in range(math.floor(y0 / 256), math.ceil((y0 + h) / 256))]


def touches(t, zones):
    s, w, n, e = tile_box(*t)
    return any(s <= zn and n >= zs and w <= ze and e >= zw for (zs, zw), (zn, ze) in zones)


# ------------------------------------------------------------------------------------------------------------------ la lecture
GOOD = [[[36.0, 35.0], [37.0, 36.0]], [[33.0, 36.0], [34.0, 37.0]]]


@needs_pw
def test_the_zones_of_a_pass_are_read_with_the_rules_of_bounds(browser):
    pg, fr = open_rp(browser)
    serve(pg, Files())
    clean = "(d) => ownTilesClean(d, THEATRE_TILES.Syria.alt)"
    ps = [{'nom': 'large', 'minNativeZoom': 8, 'maxNativeZoom': 13, 'bounds': WIDE},
          {'nom': 'fin', 'minNativeZoom': 14, 'maxNativeZoom': 15, 'bounds': FINE},
          {'nom': 'detail', 'minNativeZoom': 16, 'maxNativeZoom': 17, 'bounds': FINE, 'zones': GOOD}]
    ok = fr.evaluate(clean, doc('alt-syria', '20261121', 'png', ps))
    assert [('zones' in p) for p in ok['passages']] == [False, False, True], ok
    assert ok['passages'][2]['zones'] == GOOD and ok['passages'][2]['bounds'] == FINE
    assert ok['passages'][0] == {'minNativeZoom': 8, 'maxNativeZoom': 13, 'bounds': WIDE}
    bad = {'pas un tableau': {'a': 1}, 'chaîne': 'x', 'tableau vide': [], 'zone renversée': [[[37.0, 35.0], [36.0, 36.0]]],
           'zone hors du globe': [[[36.0, 35.0], [99.0, 36.0]]], 'zone sans nombres': [[['a', 35.0], [37.0, 36.0]]],
           'zone sans second coin': [[[36.0, 35.0]]], 'bonne puis mauvaise': GOOD + [[[1, 2]]], 'zone nulle': [None]}
    for name, z in bad.items():
        p2 = json.loads(json.dumps(ps))
        p2[2]['zones'] = z
        assert fr.evaluate(clean, doc('alt-syria', '20261121', 'png', p2)) is None, name
    assert pg.errs == []
    close(pg)


# ------------------------------------------------------------------------------------------------------------------ les requêtes
@needs_pw
def test_close_up_tiles_are_asked_only_where_a_zone_touches_them(browser):
    pg, fr = open_rp(browser)
    serve(pg, served('png'))
    choose(fr, 'dcs')
    got = layers(fr, 3)
    assert [g[:2] for g in got] == [[8, 13], [14, 15], [16, 17]], got
    attendre(fr, "__RP.baseLayers[2]._zones && __RP.baseLayers[2]._zones.length === 2 && !__RP.baseLayers[0]._zones", 'zones sur le seul passage de détail',
             lu="__RP.baseLayers.map(l => l._zones && l._zones.length)")
    # dans une zone, au z17 : exactement les tuiles de la vue qui touchent une zone
    n0 = len(pg.bench.log)
    pose(fr, IN[0], IN[1], 17)
    allv = view_tiles(fr, 17)
    want = {t for t in allv if touches(t, [ZA, ZB])}
    assert want and len(want) < len(allv), (len(want), len(allv))
    assert fine_asked(pg.bench.log, n0) == want, (sorted(fine_asked(pg.bench.log, n0)), sorted(want))
    # hors de toute zone (dans l'emprise du détail), au z17 puis au z16 : aucune tuile z16-z17, et les passages du dessous comme sans zones
    n1 = len(pg.bench.log)
    pose(fr, OUT[0], OUT[1], 17)
    assert fine_asked(pg.bench.log, n1) == set()
    assert {addr(u)[0] for u in tile_urls(pg.bench.log, n1)} == {13, 15}
    n2 = len(pg.bench.log)
    pose(fr, OUT[0], OUT[1], 16)
    assert fine_asked(pg.bench.log, n2) == set()
    assert pg.errs == []
    close(pg)


@needs_pw
def test_without_zones_the_pass_asks_for_all_its_tiles_as_before(browser):
    pg, fr = open_rp(browser)
    serve(pg, served('png', zones=False))
    choose(fr, 'dcs')
    layers(fr, 3)
    assert fr.evaluate("__RP.baseLayers.every(l => !l._zones)")
    n0 = len(pg.bench.log)
    pose(fr, OUT[0], OUT[1], 17)
    asked = fine_asked(pg.bench.log, n0)
    assert asked and all(a[0] == 17 for a in asked), asked
    assert asked == set(view_tiles(fr, 17)), (len(asked), len(view_tiles(fr, 17)))
    assert pg.errs == []
    close(pg)


@needs_pw
def test_the_satellite_also_asks_for_close_up_tiles_only_in_the_zones(browser):
    pg, fr = open_rp(browser)
    serve(pg, served('webp'))
    choose(fr, 'sat')
    layers(fr, 3)
    n0 = len(pg.bench.log)
    pose(fr, OUT[0], OUT[1], 17)
    assert fine_asked(pg.bench.log, n0) == set()
    ts = tile_urls(pg.bench.log, n0)
    assert ts and all(u.startswith(SAT) and '.webp?e=' in u for u in ts), ts[:3]
    n1 = len(pg.bench.log)
    pose(fr, IN[0], IN[1], 17)
    want = {t for t in view_tiles(fr, 17) if touches(t, [ZA, ZB])}
    assert want and fine_asked(pg.bench.log, n1) == want
    assert pg.errs == []
    close(pg)
