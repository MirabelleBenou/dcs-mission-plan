"""La fenêtre des charts d'un aérodrome (Route Planner) prend la hauteur de l'écran et la forme de la page (lot mp-charts-fenetre-grand-ecran) : à partir de 600 px de large, 94 % de la hauteur sans
plafond, une largeur qui suit la page (520 px au moins, 96vw au plus) et qui ne rétrécit pas d'une page à l'autre ; sous 600 px, plein écran.
Au navigateur (le shell construit, chromium ; aucun réseau : le banc sert l'index de Syria et des pages dessinées ici). Les contrôles passent par le DOM, jamais par une capture ; chaque geste
attend un état (tests/banc_attente.py)."""
import json
import struct
import sys
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_shell  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
from test_kneeboard import SHELL, KbBench, open_tool  # noqa: E402
from test_rp_menaces import PT  # noqa: E402

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')


def page_png(w, h):
    """Une page unie, claire, de w × h."""
    rows = (b'\x00' + b'\xfa\xf8\xf0' * w) * h

    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b'')


PORTRAIT, PAYSAGE = page_png(1240, 1754), page_png(1754, 1240)
# sept onglets, comme une grande fiche : deux rangées dans 520 px ; la dernière page est en paysage
TITRES = ['10-8', '10-8A', '10-8B', '10-9', '10-9A', '10-9B', '10-9C']
INDEX = {'format': 'dcs-fiches-v1', 'theatre': 'Syria', 'edition': 'AC-V1.9.0',
         'fiches': {'Akrotiri': {'pages': [{'titre': t, 'fichier': ('paysage' if t == '10-9C' else 'portrait%d' % i) + '.png'} for i, t in enumerate(TITRES)]}}}


class Banc(KbBench):
    def handler(self, route):
        url = route.request.url
        if url.startswith(PT + 'fiches/'):
            rest = url[len(PT + 'fiches/'):]
            cors = {'Access-Control-Allow-Origin': '*'}
            if rest == 'Syria/index.json':
                return route.fulfill(status=200, headers={**cors, 'Content-Type': 'application/json'}, body=json.dumps(INDEX))
            return route.fulfill(status=200, headers={**cors, 'Content-Type': 'image/png'}, body=PAYSAGE if 'paysage' in rest else PORTRAIT)
        return super().handler(route)


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


# la page affichée est ajustée à la scène telle qu'elle est maintenant
AJUSTEE = "!!FI.img && FI.img.style.visibility === '' && Math.abs(FI.s - ficheOpenView().s) < 1e-9"
MESURE = """() => { const r = e => e.getBoundingClientRect(), p = r(document.querySelector('#fiche .rt-panel')), sc = document.getElementById('fiche-scene'), i = r(FI.img);
  return { vw: innerWidth, vh: innerHeight, x: p.left, y: p.top, w: p.width, h: p.height, sh: sc.clientHeight, sw: sc.clientWidth, iw: i.width, ih: i.height,
    rangees: new Set(Array.from(document.querySelectorAll('#fiche-pages button'), b => b.offsetTop)).size }; }"""


def ouvrir(br, w, h, doigt=False):
    ctx = br.new_context(viewport={'width': w, 'height': h}, has_touch=doigt, is_mobile=doigt)
    ctx.add_init_script("try{ localStorage.setItem('lang_v1','fr'); }catch(e){}")
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:300]))
    pg.route('**/*', Banc().handler)
    pg.goto('about:blank')
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    rp = open_tool(pg, 'rp')
    rp.evaluate("() => { S.theatre = 'Syria'; ficheOpen('Akrotiri', false); }")
    attendre(rp, AJUSTEE, 'la première page ajustée', delai=30000)
    return ctx, pg, rp


def mesurer(rp, nom):
    m = rp.evaluate(MESURE)
    print('MESURES', nom, {k: round(v) for k, v in m.items()})
    return m


def onglet(rp, i):
    rp.locator('#fiche-pages button').nth(i).click()
    attendre(rp, "FI.cur === arg && " + AJUSTEE, 'la page %d ajustée' % i, arg=i)


def dans_l_ecran(m):
    return m['x'] >= 0 and m['y'] >= 0 and m['x'] + m['w'] <= m['vw'] + 0.5 and m['y'] + m['h'] <= m['vh'] + 0.5


@needs_pw
def test_a_large_screen_the_window_takes_its_height_and_the_shape_of_the_page_then_goes_back(browser):
    ctx, pg, rp = ouvrir(browser, 2560, 1440)
    m = mesurer(rp, '2560x1440 portrait')
    assert abs(m['h'] - 0.94 * m['vh']) < 1 and m['w'] > 520 and dans_l_ecran(m)
    assert m['sh'] - 2 * 10 - 1 <= m['ih'] <= m['sh']
    assert (m['w'] - m['iw']) / 2 < 40
    # une page paysage : la fenêtre ne rétrécit pas (elle s'élargit), puis le retour au portrait la garde
    onglet(rp, 6)
    p = mesurer(rp, '2560x1440 paysage')
    assert p['w'] >= m['w'] and dans_l_ecran(p) and p['iw'] <= p['sw'] and p['ih'] <= p['sh']
    onglet(rp, 0)
    assert mesurer(rp, '2560x1440 retour au portrait')['w'] == p['w']
    # l'écran redimensionné, fiche ouverte : la largeur se recalcule sur la page affichée
    pg.set_viewport_size({'width': 1280, 'height': 800})
    attendre(rp, "innerWidth === 1280 && document.querySelector('#fiche .rt-panel').offsetWidth === 520 && " + AJUSTEE, 'retour à 520 px')
    r = mesurer(rp, '2560x1440 puis 1280x800')
    assert r['w'] == 520 and abs(r['h'] - 752) < 1 and dans_l_ecran(r)
    # fermée puis rouverte : la largeur repart de la page affichée
    pg.set_viewport_size({'width': 2560, 'height': 1440})
    attendre(rp, "innerWidth === 2560 && document.querySelector('#fiche .rt-panel').offsetWidth > 520 && " + AJUSTEE, 'la fenêtre élargie')
    onglet(rp, 6)
    rp.evaluate("() => { rtHide('fiche'); ficheOpen('Akrotiri', false); }")
    attendre(rp, "FI.cur === 0 && " + AJUSTEE, 'la fiche rouverte')
    assert mesurer(rp, '2560x1440 fiche rouverte')['w'] == m['w']
    assert pg.errs == []
    ctx.close()


@needs_pw
def test_1280_by_800_the_window_stays_520_px_wide_and_the_page_as_before(browser):
    ctx, pg, rp = ouvrir(browser, 1280, 800)
    m = mesurer(rp, '1280x800 portrait')
    assert m['w'] == 520 and abs(m['h'] - 752) < 1 and dans_l_ecran(m)
    assert abs(m['iw'] - 368) <= 2 and abs(m['ih'] - 521) <= 2
    assert pg.errs == []
    ctx.close()


@needs_pw
def test_touch_tablet_at_least_520_px_within_the_screen(browser):
    ctx, pg, rp = ouvrir(browser, 820, 1180, doigt=True)
    m = mesurer(rp, '820x1180 portrait')
    assert m['w'] >= 520 and abs(m['h'] - 0.94 * m['vh']) < 1 and dans_l_ecran(m)
    onglet(rp, 6)
    p = mesurer(rp, '820x1180 paysage')
    assert p['w'] >= m['w'] and p['w'] <= 0.96 * p['vw'] + 0.5 and dans_l_ecran(p)
    assert pg.errs == []
    ctx.close()


@needs_pw
def test_phone_the_window_is_still_full_screen(browser):
    ctx, pg, rp = ouvrir(browser, 390, 844, doigt=True)
    m = mesurer(rp, '390x844 portrait')
    assert [m['x'], m['y'], m['w'], m['h']] == [0, 0, 390, 844]
    onglet(rp, 6)
    p = mesurer(rp, '390x844 paysage')
    assert [p['x'], p['y'], p['w'], p['h']] == [0, 0, 390, 844]
    assert pg.errs == []
    ctx.close()
