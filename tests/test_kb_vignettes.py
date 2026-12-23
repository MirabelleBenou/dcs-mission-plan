"""Les vignettes des fenêtres « + Charts… » et « + Datacard » (lot mp-fc-kneeboard-vignettes) : la fenêtre des charts (le bloc commun charts_pick_block.py, Flight Configurator et Briefing Generator) montre
chaque page du terrain choisi, celle de la datacard montre ses pages.
Au navigateur (un seul lancement : le shell construit, chromium ; aucun réseau : sous l'adresse publique, le banc sert un index dcs-fiches-v1 et ses pages) : rien n'est demandé avant le choix, une image par page,
aucune requête de plus au redessin, une page en erreur garde son titre, le cadre de 84 × 119, la datacard, 412 × 860 au doigt, le Briefing Generator. Les contrôles passent par le DOM, jamais par une capture ;
chaque geste attend un état (tests/banc_attente.py)."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
from banc_attente import attendre, attendre_outil, attendre_shell, exemple  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
from test_rp_menaces import Bench, PT, png  # noqa: E402

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
PORT = png(150, 212, lambda x, y: (30, 30, 200, 255))
INDEX = {'format': 'dcs-fiches-v1', 'theatre': 'Syria', 'edition': 'AC-V1.9.0',
         'fiches': {'Akrotiri': {'pages': [{'titre': t, 'fichier': 'akrotiri_%s.png' % t.lower()} for t in ('10-8', '10-9', '10-9A')]},
                    'Ramat David': {'pages': [{'titre': '10-9', 'fichier': 'ramat_10-9.png'}, {'titre': '10-9A', 'fichier': 'ramat_absente.png'}]}}}
AKROTIRI = [PT + 'fiches/Syria/akrotiri_%s.png' % t for t in ('10-8', '10-9', '10-9a')]
LOADED = "document.querySelectorAll(arg[0] + ' .kb-acpp img.kb-acok').length === arg[1]"
STATE = """(root) => Array.from(document.querySelectorAll(root + ' .kb-acpp'), box => { const im = box.querySelector('img'), r = box.getBoundingClientRect();
  return { title: box.textContent, size: [Math.round(r.width), Math.round(r.height)],
    img: im ? [im.getAttribute('alt'), im.getAttribute('loading'), im.getAttribute('decoding'), getComputedStyle(im).objectFit, im.complete && im.naturalWidth > 0] : null }; })"""
IMG_OK = ['', 'lazy', 'async', 'contain', True]


class Host(Bench):
    """Le banc du Route Planner, plus l'index dcs-fiches-v1 de Syria et ses pages ; une page « absente » répond 404."""
    def handler(self, route):
        url = route.request.url
        if not url.startswith(PT + 'fiches/'):
            return super().handler(route)
        self.log.append(url)
        cors = {'Access-Control-Allow-Origin': '*'}
        if url == PT + 'fiches/Syria/index.json':
            return route.fulfill(status=200, headers={**cors, 'Content-Type': 'application/json'}, body=json.dumps(INDEX))
        if url.endswith('.png') and 'absente' not in url:
            return route.fulfill(status=200, headers={**cors, 'Content-Type': 'image/png'}, body=PORT)
        return route.fulfill(status=404, headers=cors, body='')

    def fiches(self):
        return [u for u in self.log if '/fiches/' in u]


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


def open_tool(br, w, h, tid):
    touch = w < 700
    ctx = br.new_context(viewport={'width': w, 'height': h}, has_touch=touch, is_mobile=touch)
    ctx.add_init_script("try{ localStorage.setItem('lang_v1','fr'); }catch(e){}")
    pg = ctx.new_page()
    pg.errs, pg.bench = [], Host()
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:300]))
    pg.route('**/*', pg.bench.handler)
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    exemple(pg, 'mc')
    exemple(pg, 'fl')
    pg.evaluate("() => localStorage.setItem('mp_theatre_v1', JSON.stringify({ theatre: 'Syria' }))")
    pg.evaluate('(t) => openModule(t)', tid)
    return ctx, pg, attendre_outil(pg, tid, delai=30000)


def choose(fr, root, name, pages):
    fr.locator(root + ' [data-kbf="%s"]' % name).click()
    attendre(fr, "document.querySelectorAll(arg[0] + ' [data-kbap]').length === arg[1]", 'les pages de ' + name, arg=[root, pages])


def open_charts(fr):
    fr.locator('[data-act="kb-ac"]').click()
    attendre(fr, "!!document.getElementById('kb-q') && document.activeElement.id === 'kb-q'", 'la fenêtre des charts')


@pytest.mark.parametrize('w,h', [(1280, 860), (412, 860)])
def test_the_charts_window_shows_each_page_once_and_keeps_its_images(browser, w, h):
    ctx, pg, fc = open_tool(browser, w, h, 'fc')
    open_charts(fc)
    assert pg.bench.fiches() == [PT + 'fiches/Syria/index.json'] and fc.evaluate("() => document.querySelectorAll('#kb-body img').length") == 0      # rien avant le choix
    choose(fc, '#kb-body', 'Akrotiri', 3)
    attendre(fc, LOADED, 'les trois vignettes chargées', arg=['#kb-body', 3])
    assert sorted(pg.bench.fiches()[1:]) == sorted(AKROTIRI)                  # une requête par page, du seul terrain choisi
    assert fc.evaluate(STATE, '#kb-body') == [{'title': t, 'size': [84, 119], 'img': IMG_OK} for t in ('10-8', '10-9', '10-9A')]
    if w < 700:
        r = fc.evaluate("() => { const p = document.querySelector('#kb-modal .ui-panel'), r = p.getBoundingClientRect(); return [r.left >= 0, r.right <= innerWidth + 0.5, p.scrollWidth <= p.clientWidth + 1]; }")
        assert r == [True, True, True], r
    # la vignette coche et décoche ; le redessin (recherche, terrain rechoisi) garde les mêmes éléments, sans requête de plus
    fc.evaluate("() => { window.__imgs = Array.from(document.querySelectorAll('#kb-body .kb-acpp img')); }")
    same = "() => { const a = Array.from(document.querySelectorAll('#kb-body .kb-acpp img')); return a.length === 3 && a.every((x, i) => x === window.__imgs[i]); }"
    box = fc.locator('#kb-body .kb-acpp').nth(1)
    box.tap() if w < 700 else box.click()
    assert fc.evaluate("() => [Array.from(document.querySelectorAll('#kb-body [data-kbap]'), c => c.checked), document.getElementById('kb-go').textContent]") == [[True, False, True], 'Ajouter 2 pages']
    fc.locator('#kb-q').fill('akr')
    attendre(fc, "document.querySelectorAll('#kb-body .kb-acf').length === 1", 'la recherche')
    assert fc.evaluate(same)
    choose(fc, '#kb-body', 'Akrotiri', 3)
    assert fc.evaluate(same) and len(pg.bench.fiches()) == 4
    # une page en erreur garde son titre, son image se retire, et le redessin ne la redemande pas
    fc.locator('#kb-q').fill('')
    choose(fc, '#kb-body', 'Ramat David', 2)
    attendre(fc, "document.querySelectorAll('#kb-body .kb-acpp img').length === 1 && !!document.querySelector('#kb-body .kb-acpp img.kb-acok')", "l'image en échec retirée")
    assert fc.evaluate(STATE, '#kb-body') == [{'title': '10-9', 'size': [84, 119], 'img': IMG_OK}, {'title': '10-9A', 'size': [84, 119], 'img': None}]
    n = len(pg.bench.fiches())
    fc.locator('#kb-q').fill('ramat')
    attendre(fc, "document.querySelectorAll('#kb-body .kb-acf').length === 1", 'la recherche')
    assert fc.evaluate("() => document.querySelectorAll('#kb-body .kb-acpp img').length") == 1 and len(pg.bench.fiches()) == n
    assert pg.errs == []
    ctx.close()


@pytest.mark.parametrize('w,h', [(1280, 860), (412, 860)])
def test_the_datacard_window_shows_its_pages_and_add_does_not_wait_for_them(browser, w, h):
    ctx, pg, fc = open_tool(browser, w, h, 'fc')
    # le rendu d'une page est retenu jusqu'à ce que le test le lâche
    pg.evaluate("""() => { const o = window.MP_KB_TOOL; window.__renders = []; window.__hold = []; window.MP_KB_TOOL = (id, req) => { if (req.op !== 'render') return o(id, req);
      window.__renders.push([id, req.items[0].page]); return new Promise(r => window.__hold.push(r)).then(() => o(id, req)); }; }""")
    release = lambda: pg.evaluate("() => window.__hold.shift()()")
    open_dg = lambda: (fc.locator('[data-act="kb-dg"]').click(), attendre(fc, "!document.getElementById('kb-modal').hidden", 'la fenêtre + Datacard', delai=30000))
    thumbs = """() => Array.from(document.querySelectorAll('#kb-body .kb-dgp .kb-acpg'), g => [g.querySelector('.kb-acpp').textContent, g.querySelector('.kb-acpc').textContent, !!g.querySelector('img')])"""
    open_dg()
    assert fc.evaluate(thumbs) == [['1', 'p. 1', False], ['2', 'p. 2', False]]
    assert fc.evaluate("() => [document.getElementById('kb-go').disabled, document.getElementById('kb-go').textContent, document.querySelectorAll('#kb-body input[type=checkbox]').length]") == [False, 'Ajouter 2 pages', 0]
    attendre(pg, "window.__hold.length === 1", 'le premier rendu parti')
    assert pg.evaluate('() => window.__renders') == [['dg', 1]]              # une page à la fois
    release()
    attendre(pg, "window.__hold.length === 1 && window.__renders.length === 2", 'le second rendu parti', delai=30000)
    release()
    attendre(fc, LOADED, 'les deux vignettes chargées', arg=['#kb-body', 2], delai=30000)
    assert fc.evaluate(STATE, '#kb-body') == [{'title': t, 'size': [84, 119], 'img': IMG_OK} for t in ('1', '2')]
    assert fc.evaluate("() => { const p = document.querySelector('#kb-modal .ui-panel'); return p.scrollWidth <= p.clientWidth + 1 && p.getBoundingClientRect().right <= innerWidth + 0.5; }")
    # la carte déjà vue, redessinée : rien n'est rendu de nouveau ; la fermeture libère les adresses d'objet
    url = fc.evaluate("() => document.querySelector('#kb-body .kb-dgp img').src")
    fc.evaluate('() => kbModalRender()')
    attendre(fc, LOADED, 'les vignettes reprises', arg=['#kb-body', 2])
    assert url.startswith('blob:') and pg.evaluate('() => window.__renders.length') == 2
    fc.locator('#kb-cancel').click()
    assert fc.evaluate("(u) => fetch(u).then(() => 'lue', () => 'libérée')", url) == 'libérée'
    # « Ajouter » avant les vignettes ; la fenêtre fermée, le rendu en cours s'ignore et rien d'autre ne part
    open_dg()
    attendre(pg, "window.__hold.length === 1", 'un rendu en cours')
    fc.locator('#kb-go').click()
    attendre(fc, "document.querySelectorAll('#blk-kb .kb-row').length === 2", 'les deux pages ajoutées')
    release()
    attendre(fc, 'KB.dgBusy === false', 'le rendu en cours achevé', delai=30000)
    assert pg.evaluate('() => window.__renders.length') == 3
    assert pg.errs == []
    ctx.close()


def test_the_briefing_generator_shows_one_image_per_page(browser):
    ctx, pg, bg = open_tool(browser, 1280, 860, 'bg')
    bg.evaluate("() => { document.querySelector('#editor > details.ed-section[data-section=\"charts\"]').open = true; }")
    bg.locator('#chart-ac').click()
    attendre(bg, "!!document.getElementById('kb-q') && document.activeElement.id === 'kb-q'", 'la fenêtre des charts')
    assert pg.bench.fiches() == [PT + 'fiches/Syria/index.json']
    choose(bg, '#ac-body', 'Akrotiri', 3)
    attendre(bg, LOADED, 'les trois vignettes chargées', arg=['#ac-body', 3])
    assert sorted(pg.bench.fiches()[1:]) == sorted(AKROTIRI)
    assert bg.evaluate(STATE, '#ac-body') == [{'title': t, 'size': [84, 119], 'img': IMG_OK} for t in ('10-8', '10-9', '10-9A')]
    assert pg.errs == []
    ctx.close()
