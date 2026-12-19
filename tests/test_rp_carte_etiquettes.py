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
