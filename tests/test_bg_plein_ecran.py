"""Le Briefing Generator sur toute la fenêtre (bouton hors de l'aperçu, échelle jusqu'à × 1,5, éditeur ou onglets cachés, Échap et ses exceptions, rien d'écrit).
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) ; les contrôles passent par le DOM, jamais par une capture ; des règles, pas des faits du lot."""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_images, attendre_outil, attendre_shell, exemple  # noqa: E402
from _navigateur import CHROMIUM
import banc_stockage  # noqa: E402
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
SEED = "(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', '@@'); } catch (e) {} })();"
SIZES = [(1280, 800, False), (1920, 1080, False), (412, 915, True)]
FULL = {'fr': ('Briefing sur toute la fenêtre', 'Revenir à l’éditeur (Échap)'), 'en': ('Briefing on the whole window', 'Back to the editor (Esc)')}
# le DOM de l'aperçu, attributs style compris
DOM = "() => document.getElementById('preview').outerHTML"
STORE = "() => JSON.stringify(Object.keys(localStorage).sort().map(k => [k, localStorage.getItem(k)]))"


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


CONTEXTS = []


@pytest.fixture(autouse=True)
def close_contexts():
    yield
    while CONTEXTS:
        try:
            CONTEXTS.pop().close()
        except Exception:
            pass


def open_bg(br, w, h, touch=False, lang='fr', fmt='full', ctx=None, pg=None):
    if pg is None:
        kw = dict(has_touch=True, is_mobile=True) if touch else {}
        ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper(), **kw)
        ctx.add_init_script(SEED.replace('@@', lang))
        ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
        CONTEXTS.append(ctx)
        pg = ctx.new_page()
        pg.goto(SHELL, wait_until='commit')
        attendre_shell(pg, 60000)
        exemple(pg, 'mc')
    card = pg.locator('#card-bg')
    card.scroll_into_view_if_needed()
    card.tap() if touch else card.click()
    fr = attendre_outil(pg, 'bg', delai=30000)
    attendre_images(fr, 2)
    if fmt != 'full':
        fr.evaluate("(f) => setFormat(f)", fmt)
    if touch or w <= 1100:
        fr.evaluate("() => setActiveTab('preview')")
    attendre(fr, "document.querySelectorAll('#preview .page').length >= 1 && document.getElementById('preview-wrap').clientWidth > 0", "l'aperçu affiché")
    return pg, fr


def metrics(fr):
    return fr.evaluate("""() => {
      const w = document.getElementById('preview-wrap'), cs = getComputedStyle(w), wr = w.getBoundingClientRect();
      const avail = w.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
      const pages = [...document.querySelectorAll('#preview .page')].map(p => { const r = p.getBoundingClientRect(); return { l: r.left, r: r.right, t: r.top, b: r.bottom, h: r.height, w: r.width }; });
      const vis = id => { const e = document.getElementById(id); return !!e && getComputedStyle(e).display !== 'none' && e.getBoundingClientRect().width > 0; };
      const b = document.getElementById('bg-full-btn');
      return { avail, wl: wr.left + w.clientLeft, wr: wr.left + w.clientLeft + w.clientWidth, pages, editor: vis('editor'), tabbar: vis('tab-bar'), btn: vis('bg-full-btn'),
               pressed: b.getAttribute('aria-pressed'), inPreview: !!b.closest('#preview'), cls: document.body.classList.contains('bg-full'), scroll: w.scrollTop,
               bw: b.getBoundingClientRect().width }; }""")


def expected_scale(avail):
    return max(0.2, min(1.5, avail / 794))


def set_full(fr, on):
    fr.evaluate("(o) => bgFullSet(o)", on)
    attendre(fr, "BG_FULL === arg && document.getElementById('bg-full-btn').getAttribute('aria-pressed') === String(arg)", 'plein écran %s' % on, arg=on)


@pytest.mark.parametrize('w,h,touch', SIZES)
@pytest.mark.parametrize('fmt', ['full', 'simple'])
def test_the_whole_window_rules(browser, w, h, touch, fmt):
    pg, fr = open_bg(browser, w, h, touch, fmt=fmt)
    tabs = w <= 1100
    phone = w < 720          # sous 720 px le plein écran a sa barre et son zoom (test_apercu_zoom.py) : pas de bouton sur la page, la page s'ouvre à 0,80
    store0 = fr.evaluate(STORE)
    m0 = metrics(fr)
    assert m0['btn'] and m0['pressed'] == 'false' and not m0['inPreview'] and not m0['cls']
    assert m0['bw'] == (44 if touch else 34)
    assert fr.evaluate("() => document.getElementById('bg-full-btn').title") == FULL['fr'][0]
    assert fr.evaluate("() => document.getElementById('bg-full-btn').getAttribute('aria-label')") == FULL['fr'][0]
    assert fr.evaluate("() => document.querySelectorAll('#preview .bg-full-btn, #preview #bg-full-btn').length") == 0
    dom0 = fr.evaluate(DOM)
    set_full(fr, True)
    m = metrics(fr)
    assert m['cls'] and m['pressed'] == 'true' and m['btn'] == (not phone) and not m['inPreview']
    assert fr.evaluate("() => document.getElementById('bg-full-btn').getAttribute('aria-label')") == FULL['fr'][1]
    assert (not m['tabbar']) if tabs else (not m['editor'])
    assert fr.evaluate("() => !document.querySelector('.ui-vsplit') || getComputedStyle(document.querySelector('.ui-vsplit')).display === 'none' || innerWidth <= 1100")
    s = max(0.8, m['avail'] / 794) if phone else expected_scale(m['avail'])
    pw = m['pages'][0]['w']
    assert abs(pw - 794 * s) < 1.5, (pw, 794 * s)
    if w >= 1900:
        assert abs(s - 1.5) < 1e-9
    # la page entière dans la largeur de la zone ; au téléphone elle part du bord gauche et déborde à droite
    for p in m['pages']:
        assert (p['l'] >= m['wl'] - 1 and p['r'] > m['wr']) if phone else (p['l'] >= m['wl'] - 1 and p['r'] <= m['wr'] + 1), (p, m['wl'], m['wr'])
    # deux pages ne se chevauchent pas
    for a, b in zip(m['pages'], m['pages'][1:]):
        assert b['t'] >= a['b'] - 0.5, (a, b)
    assert fr.evaluate(STORE) == store0          # rien d'écrit
    # Échap : retour
    fr.evaluate("() => document.body.focus()")
    pg.keyboard.press('Escape')
    attendre(fr, "BG_FULL === false", 'Échap rend l’éditeur')
    m1 = metrics(fr)
    assert not m1['cls'] and m1['pressed'] == 'false' and (m1['tabbar'] if tabs else m1['editor'])
    assert fr.evaluate(DOM) == dom0              # hors plein écran, le DOM de l'aperçu revient à l'identique
    assert fr.evaluate(STORE) == store0
    # le bouton lui-même
    fr.locator('#bg-full-btn').click()
    attendre(fr, "BG_FULL === true", 'le bouton ouvre')
    fr.locator('.az-bar [data-az="exit"]' if phone else '#bg-full-btn').click()
    attendre(fr, "BG_FULL === false", 'le bouton ferme')
    assert fr.evaluate(DOM) == dom0


def test_a_menu_takes_escape_and_the_full_window_stays(browser):
    pg, fr = open_bg(browser, 1920, 1080)
    set_full(fr, True)
    fr.locator('#btn-display').click()
    attendre(fr, "!!MN.cur", 'le menu Affichage ouvert')
    pg.keyboard.press('Escape')
    attendre(fr, "!MN.cur", 'le menu fermé')
    assert fr.evaluate("() => BG_FULL") is True
    assert metrics(fr)['cls']
    pg.keyboard.press('Escape')
    attendre(fr, "BG_FULL === false", 'Échap suivant : retour')


def test_a_reload_comes_back_to_the_editor_and_the_state_survives_another_tool(browser):
    pg, fr = open_bg(browser, 1280, 800)
    set_full(fr, True)
    pg.evaluate("() => { const f = document.querySelector('iframe:not([style*=\"display: none\"])'); f.contentDocument.querySelector('.mp-back-injected').click(); }")
    attendre(pg, "document.getElementById('landing').style.display !== 'none' && activeModule === null", 'le mur affiché')
    pg, fr = open_bg(browser, 1280, 800, pg=pg)
    assert fr.evaluate("() => BG_FULL") is True and metrics(fr)['cls']      # un autre outil puis le retour gardent l'état
    banc_stockage.reopen(pg, lambda p: p.wait_for_function("(t) => { const f = document.getElementById('iframe-' + t); return !!f && !!f.contentDocument && !!f.contentDocument.querySelector('.ui-vsplit'); }", arg='bg', timeout=90000), gone=(), outil='bg')
    fr = attendre_outil(pg, 'bg', delai=30000)
    attendre_images(fr, 2)
    assert fr.evaluate("() => BG_FULL") is False
    m = metrics(fr)
    assert m['editor'] and not m['cls']
    assert fr.evaluate("() => localStorage.getItem('bg_cols_v1')") is None


def test_the_texts_in_both_languages(browser):
    for lang in ('fr', 'en'):
        pg, fr = open_bg(browser, 1280, 800, lang=lang)
        assert fr.evaluate("() => document.getElementById('bg-full-btn').title") == FULL[lang][0]
        set_full(fr, True)
        assert fr.evaluate("() => document.getElementById('bg-full-btn').title") == FULL[lang][1]


def test_the_print_stylesheet_hides_the_button_and_the_sources_hold_the_texts():
    src = (ROOT / 'build_briefing_generator.py').read_text(encoding='utf-8')
    assert '@media print { .bg-full-btn { display: none !important; } }' in src
    for k, (fr_, en_) in (('ui.full', (FULL['fr'][0], FULL['en'][0])), ('ui.fullOff', (FULL['fr'][1], FULL['en'][1]))):
        assert src.count("    '%s': '%s'," % (k, fr_)) == 1 and src.count("    '%s': '%s'," % (k, en_)) == 1
    pl = (ROOT / 'fm_planches_block.py').read_text(encoding='utf-8')
    assert pl.count("(11, [L('bg', 'ui.full')],\n         'masque l’éditeur : les pages du briefing prennent toute la fenêtre, plus grandes sur un grand écran ; le même bouton ou Échap rend l’éditeur.',\n"
                    "         'hides the editor: the briefing pages take the whole window, larger on a big screen; the same button or Esc brings the editor back.'),") == 1
    d = (ROOT / 'dist' / 'dcs_briefing_generator.html').read_text(encoding='utf-8')
    assert d.count('id="bg-full-btn"') == 1
