"""La mission d'exemple au téléphone : le titre du menu, et le bouton « Charger un exemple » de l'accueil (sous 720 px, tant que le travail est vide).
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) ; les contrôles passent par le DOM, et chaque geste attend un état (tests/banc_attente.py)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_accueil_stable, attendre_element_stable, attendre_shell  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
THEMES = ('cw-nato', 'cw-soviet', 'modern-nato', 'modern-east', 'cartes-jour', 'cartes-nuit', 'archives-jour', 'archives-nuit')
TEXT = {'fr': 'Charger un exemple', 'en': 'Load an example'}
HOME = '#btn-example-home'
VISIBLE = "(() => { const b = document.getElementById('btn-example-home'); return !b.hidden && getComputedStyle(b).display !== 'none' && b.getBoundingClientRect().width > 0; })()"
# Ce que le bouton couvre : les éléments dessinés de l'accueil (titre, écusson, tampon, cartouche, mission préparée, onglets et fiches) dont le rectangle croise le sien, et les points du bouton qu'un autre élément recouvre
COVERS = """() => { const b = document.getElementById('btn-example-home'), r = b.getBoundingClientRect();
  const hit = [...document.querySelectorAll('.rail, .wall-head .tab, #mp-crest, #bigstamp, .ar-cartouche, #mp-ev, .mp-tab, .print, .tr-num, .ar-titre')].filter(e => {
    const x = e.getBoundingClientRect(); return x.width > 0 && x.height > 0 && x.left < r.right && x.right > r.left && x.top < r.bottom && x.bottom > r.top; }).map(e => e.id || e.className);
  const over = [[.05, .5], [.5, .1], [.5, .5], [.5, .9], [.95, .5]].filter(([a, c]) => !b.contains(document.elementFromPoint(r.left + a * r.width, r.top + c * r.height))).length;
  return { hit, over, left: r.left, right: r.right, top: r.top, bottom: r.bottom, w: r.width, h: r.height, vw: document.documentElement.clientWidth, vh: window.innerHeight,
           text: b.innerText.trim(), cut: b.scrollWidth > b.clientWidth }; }"""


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
    errs = []
    while CONTEXTS:
        ctx, pg = CONTEXTS.pop()
        errs += pg.errs
        ctx.close()
    assert errs == []


def shell(br, w, h, lang='fr', touch=True):
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper(), has_touch=touch, is_mobile=touch)
    ctx.add_init_script("if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', '%s');" % lang)
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
    CONTEXTS.append((ctx, pg))
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    return pg


def open_menu(pg, sel, gesture):
    getattr(pg.locator(sel), gesture)()
    attendre(pg, "!!document.getElementById('ex-panel')", 'le menu des exemples ouvert')
    attendre_element_stable(pg, '#ex-panel')


def check_title(pg, lang):
    lu = pg.evaluate("""() => { const p = document.getElementById('ex-panel'), h = p.firstElementChild, cs = getComputedStyle(h);
      return { label: p.getAttribute('aria-label'), text: h.textContent, role: h.getAttribute('role'), tab: h.getAttribute('tabindex'), size: cs.fontSize, line: cs.borderBottomStyle,
               rows: [...p.querySelectorAll('[role=menuitem]')].map(e => e.getAttribute('data-g')), n: p.children.length }; }""")
    assert lu == {'label': TEXT[lang], 'text': TEXT[lang], 'role': 'presentation', 'tab': None, 'size': '13px', 'line': 'solid', 'rows': ['mc', 'fl'], 'n': 3}


@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_button_on_a_phone_in_every_theme(browser, lang):
    pg = shell(browser, 390, 844, lang)
    for theme in THEMES:
        pg.evaluate('(t) => { setTheme(t); }', theme)
        attendre(pg, VISIBLE, 'le bouton visible (%s)' % theme)
        attendre_accueil_stable(pg)
        attendre_element_stable(pg, HOME)
        lu = pg.evaluate(COVERS)
        assert lu['hit'] == [] and lu['over'] == 0, (theme, lu)
        assert lu['left'] >= 0 and lu['right'] <= lu['vw'] and lu['top'] >= 0 and lu['bottom'] <= lu['vh'], (theme, lu)
        assert lu['w'] >= 44 and lu['h'] >= 44 and not lu['cut'], (theme, lu)
        assert abs((lu['left'] + lu['right']) / 2 - lu['vw'] / 2) <= 2, (theme, lu)
        assert lu['text'].lower() == TEXT[lang].lower(), (theme, lu)


def test_load_then_clear_all(browser):
    pg = shell(browser, 390, 844)
    attendre(pg, VISIBLE, 'le bouton visible, travail vide')
    open_menu(pg, HOME, 'tap')
    check_title(pg, 'fr')
    assert pg.get_attribute(HOME, 'aria-expanded') == 'true'
    # le menu est sous le bouton
    assert pg.evaluate("() => document.getElementById('ex-panel').getBoundingClientRect().top >= document.getElementById('btn-example-home').getBoundingClientRect().bottom")
    pg.locator('#ex-panel [data-g=fl]').tap()
    attendre(pg, "document.getElementById('btn-example-home').hidden", 'le bouton parti')
    assert pg.evaluate("() => localStorage.getItem('fc_state_v1') !== null && !document.getElementById('ex-panel')")
    assert not pg.locator(HOME).is_visible()
    assert pg.evaluate('() => document.activeElement.id') == 'btn-example'
    pg.evaluate("() => document.getElementById('btn-work-clear').click()")
    attendre(pg, "!document.getElementById('ui-confirm').hidden", 'la confirmation ouverte')
    pg.click('#ui-confirm-ok')
    attendre(pg, "SUITE.sv.st === 's' && !SUITE.restore.pending", 'le travail vidé pris comme référence, l’indicateur retombé', lu="[SUITE.sv.st, !!(SUITE.restore && SUITE.restore.pending)]", delai=30000, polling=100)
    attendre(pg, VISIBLE, 'le bouton toujours là après « Tout effacer »')


def test_work_arriving_closes_the_home_menu(browser):
    """Le travail arrive pendant que le menu du bouton est ouvert (un autre onglet) : le menu se ferme, le focus va au bouton de la barre."""
    pg = shell(browser, 390, 844)
    attendre(pg, VISIBLE, 'le bouton visible, travail vide')
    open_menu(pg, HOME, 'tap')
    pg.evaluate("() => window.MP_WORK_EXAMPLE('mc')")
    attendre(pg, "document.getElementById('btn-example-home').hidden && !document.getElementById('ex-panel')", 'le bouton et son menu partis')
    assert pg.evaluate('() => document.activeElement.id') == 'btn-example'


def test_wide_screen_has_no_button_and_a_titled_menu(browser):
    pg = shell(browser, 1366, 768, touch=False)
    attendre_accueil_stable(pg)
    assert not pg.locator(HOME).is_visible()
    open_menu(pg, '#btn-example', 'click')
    check_title(pg, 'fr')
    focused = "() => document.activeElement.getAttribute('data-g') || document.activeElement.id"
    seen = []
    for key in ('ArrowDown', 'ArrowDown', 'ArrowDown', 'ArrowUp', 'ArrowUp', 'Home', 'End'):
        pg.keyboard.press(key)
        seen.append(pg.evaluate(focused))
    assert seen == ['mc', 'fl', 'fl', 'mc', 'mc', 'mc', 'fl']


@pytest.mark.parametrize('w,shown', [(360, True), (719, True), (720, False)])
def test_threshold(browser, w, shown):
    pg = shell(browser, w, 800)
    attendre_accueil_stable(pg)
    assert pg.locator(HOME).is_visible() is shown
