"""Datacard Generator : des points de référence vides ne font jamais une page à eux seuls. Le shell construit, l'exemple Flight Leader (chromium, aucun réseau,
1 280 × 800) ; les contrôles passent par le DOM, jamais par une capture."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_outil, attendre_shell, exemple  # noqa: E402
from _navigateur import CHROMIUM

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
ROOT = Path(__file__).resolve().parent.parent
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
SEED = "(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', 'fr'); } catch (e) {} })();"
PAGES = ("() => [...document.querySelectorAll('#preview .dc-page')].map(p => [p.querySelector('.dc-top span:last-child').textContent, "
         "[...p.querySelectorAll('.dc-block')].map(b => b.dataset.block)])")


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


def open_dg(br):
    ctx = br.new_context(viewport={'width': 1280, 'height': 800}, locale='fr-FR')
    ctx.add_init_script(SEED)
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, delai=60000)
    exemple(pg, 'fl')
    pg.locator('#card-dg').click()
    fr = attendre_outil(pg, 'dg', delai=30000)
    attendre(fr, "!!document.querySelector('#preview .dc-page') && dgMeasurable() && !DG_UI.needLayout && curCard().fields.length > 0", "l'aperçu de l'exemple mesuré", delai=30000)
    return ctx, pg, fr


def set_theatre(fr, th):
    fr.evaluate("(th) => { const s = document.getElementById('theatre'); s.value = th; s.dispatchEvent(new Event('change', { bubbles: true })); }", th)
    attendre(fr, 'dgTheatre() === arg', 'le théâtre %s' % th, lu='dgTheatre()', arg=th)


def variante(fr, js):
    """Remet la carte telle qu'elle était, applique js (fonction de la carte), refait l'aperçu, rend les pages."""
    fr.evaluate("([b, js]) => { const c = curCard(), o = JSON.parse(b); Object.keys(o).forEach(k => { c[k] = o[k]; }); (eval(js))(c); layoutCache.clear(); renderPreview(); }", [fr.base, js])
    return fr.evaluate(PAGES)


@needs_pw
def test_empty_reference_points_never_make_a_page_of_their_own(browser):
    ctx, pg, fr = open_dg(browser)
    try:
        set_theatre(fr, 'Nevada')
        fr.base = fr.evaluate("() => JSON.stringify(curCard())")
        # navigation de deux lignes, références vidées : une page, la navigation en page 1, aucun bloc des références
        p = variante(fr, "(c) => { c.nav = c.nav.slice(0, 2); c.refs = []; }")
        assert len(p) == 1 and 'nav' in p[0][1] and 'refs' not in p[0][1] and p[0][0].replace(' ', '') == '1/1', p
        # les mêmes avec les références de l'exemple : deux pages, les références en page 2
        p = variante(fr, "(c) => { c.nav = c.nav.slice(0, 2); }")
        assert len(p) == 2 and 'nav' in p[0][1] and 'refs' not in p[0][1] and p[1][1] == ['refs'] and p[1][0].replace(' ', '') == '2/2', p
        # navigation et références vidées : la page 2 porte la navigation puis les références (inchangé)
        p = variante(fr, "(c) => { c.nav = []; c.refs = []; }")
        assert len(p) == 2 and p[1][1][-2:] == ['nav', 'refs'] and 'nav' not in p[0][1] and 'refs' not in p[0][1], p
        assert pg.errs == []
    finally:
        ctx.close()


@needs_pw
def test_with_beacons_the_empty_references_leave_and_the_beacons_follow_the_navigation(browser):
    ctx, pg, fr = open_dg(browser)
    try:
        assert fr.evaluate("() => dgTheatre()") == 'Syria'
        fr.base = fr.evaluate("() => JSON.stringify(curCard())")
        p = variante(fr, "(c) => { c.nav = c.nav.slice(0, 2); c.refs = []; }")
        blocs = [b for page in p for b in page[1]]
        assert 'refs' not in blocs and 'beacons' in blocs and 'nav' in blocs, p
        i = next(k for k, page in enumerate(p) if 'beacons' in page[1])
        j = next(k for k, page in enumerate(p) if 'nav' in page[1])
        assert i >= j and (i > j or p[i][1].index('beacons') > p[i][1].index('nav')), p
        assert len(p) in (1, 2) and p[-1][0].replace(' ', '').split('/')[1] == str(len(p)), p
        assert pg.errs == []
    finally:
        ctx.close()
