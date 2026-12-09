"""« + Charts… » ouvre la liste de tous les terrains du théâtre (lot mp-fc-charts-liste) : les terrains sans chart grisés et marqués « sans chart », la recherche qui filtre, un index absent (404) qui veut
dire « pas encore de charts » (un 503 reste un échec), dans le Flight Configurator, le Briefing Generator (le bloc commun charts_pick_block.py) et la fiche d'un aérodrome du Route Planner.
Au navigateur (le shell construit, chromium ; aucun réseau : le banc sert l'index de Syria, les autres théâtres répondent 404). Les contrôles passent par le DOM, jamais par une capture ; chaque geste
attend un état (tests/banc_attente.py). Aucun nombre de terrains n'est figé : ils se lisent dans airfields.json."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_outil  # noqa: E402
from _navigateur import CHROMIUM  # noqa: E402
from test_bg_charts import Host, close_contexts, open_bg, open_window  # noqa: E402,F401
from test_kneeboard import CONTRAST, KbBench, open_shell, open_tool  # noqa: E402

try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

AF = json.loads((ROOT / 'airfields.json').read_text(encoding='utf-8'))['theatres']
N_SYRIA, N_CW = len(AF['Syria']), len(AF['GermanyCW'])
THEMES = ['cw-nato', 'cw-soviet', 'modern-nato', 'modern-east']
TXT = {
    'fr': {'af': 'aérodrome', 'nochart': 'sans chart', 'count': '%d terrains, %d avec charts', 'none': 'Allemagne (guerre froide) · pas encore de charts pour ce théâtre', 'go': 'Ajouter 0 pages'},
    'en': {'af': 'airfield', 'nochart': 'no chart', 'count': '%d fields, %d with charts', 'none': 'Cold War Germany · no charts for this theatre yet', 'go': 'Add 0 pages'},
}
# la ligne d'un terrain à chart, telle que la base (a0517e5) la rend pour la saisie « akrotiri »
AKROTIRI_ROW = '<li><button type="button" class="kb-acf" data-kbf="Akrotiri" aria-pressed="false"><span class="kb-acn">Akrotiri</span><span class="kb-ack">aérodrome · 10-9, 10-9A</span></button></li>'


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


def open_fc_window(browser, w=1280, h=800, lang='fr', bench=None, theatre=None):
    pg = open_shell(browser, w, h, lang=lang, bench=bench)
    fc = open_tool(pg, 'fc')
    if theatre:
        fc.evaluate('(t) => { S.theatre = t; }', theatre)
    fc.locator('[data-act="kb-ac"]').click()
    return pg, fc


ROWS = """() => Array.from(document.querySelectorAll('#kb-body ul.kb-acl > li'), li => li.querySelector('.kb-acn').textContent)"""
CHARTED = """() => Array.from(document.querySelectorAll('#kb-body .kb-acf .kb-acn'), e => e.textContent)"""


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_fc_lists_every_airfield_of_the_theatre_the_search_narrows_and_a_greyed_row_chooses_nothing(browser, lang):
    T = TXT[lang]
    pg, fc = open_fc_window(browser, lang=lang)
    attendre(fc, "!!document.getElementById('kb-q')", 'le champ Terrain')
    attendre(fc, "document.querySelectorAll('#kb-body ul.kb-acl > li').length === arg", 'la liste entière', arg=N_SYRIA, lu="document.querySelectorAll('#kb-body ul.kb-acl > li').length")
    names = fc.evaluate(ROWS)
    assert len(names) == N_SYRIA
    assert fc.evaluate("(n) => n.slice().sort((a, b) => a.localeCompare(b)).join('|') === n.join('|')", names)
    assert sorted(fc.evaluate(CHARTED)) == ['Akrotiri', 'At Tanf']
    assert fc.evaluate("() => document.querySelector('#kb-body .kb-account').textContent") == T['count'] % (N_SYRIA, 2)
    assert fc.evaluate("() => document.querySelector('#kb-body .kb-achead').nextElementSibling.className") == 'ui-note kb-account'
    if lang == 'fr':
        assert fc.evaluate("() => Array.from(document.querySelectorAll('#kb-body .kb-acl > li')).find(li => li.textContent.startsWith('Akrotiri')).outerHTML") == AKROTIRI_ROW
        fc.locator('#kb-q').fill('akrotiri')
        attendre(fc, "document.querySelectorAll('#kb-body ul.kb-acl > li').length === 1", 'Akrotiri seul')
        assert fc.evaluate("() => document.querySelector('#kb-body ul.kb-acl > li').outerHTML") == AKROTIRI_ROW
        fc.locator('#kb-q').fill('')
        attendre(fc, "document.querySelectorAll('#kb-body ul.kb-acl > li').length === arg", 'la liste entière de nouveau', arg=N_SYRIA)
    # une ligne sans chart
    row = fc.evaluate("""() => { const li = Array.from(document.querySelectorAll('#kb-body .kb-acl > li')).find(l => l.querySelector('.kb-acn').textContent === 'Ramat David'), x = li.firstElementChild;
      return [x.tagName, x.className, x.getAttribute('aria-disabled'), x.hasAttribute('data-kbf'), x.hasAttribute('tabindex'), li.querySelector('.kb-acn').textContent, li.querySelector('.kb-ack').textContent]; }""")
    assert row == ['DIV', 'kb-acx', 'true', False, False, 'Ramat David', '%s · LLRD · %s' % (T['af'], T['nochart'])]
    fc.locator('#kb-body .kb-acx', has_text='Ramat David').click()
    assert fc.evaluate("() => [document.querySelectorAll('#kb-body [data-kbap]').length, document.getElementById('kb-go').textContent, document.getElementById('kb-go').disabled]") == [0, T['go'], True]
    fc.locator('#kb-q').fill('ram')
    attendre(fc, "document.querySelectorAll('#kb-body ul.kb-acl > li').length === 2", 'deux terrains pour « ram »')
    assert fc.evaluate(ROWS) == ['Kahramanmaras', 'Ramat David'] and fc.evaluate(CHARTED) == []
    fc.locator('#kb-q').fill('a')
    attendre(fc, "document.querySelectorAll('#kb-body ul.kb-acl > li').length > 30", 'plus de trente lignes')
    # le terrain à chart se choisit toujours
    fc.locator('#kb-q').fill('akr')
    attendre(fc, "document.querySelectorAll('#kb-body .kb-acf').length === 1", 'Akrotiri')
    fc.locator('#kb-body .kb-acf').click()
    attendre(fc, "document.querySelectorAll('#kb-body [data-kbap]').length === 2", 'ses pages')
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_fc_an_absent_index_is_no_charts_yet_and_a_503_is_a_failure_not_retained(browser, lang):
    T = TXT[lang]
    pg, fc = open_fc_window(browser, lang=lang, theatre='GermanyCW')
    attendre(fc, "!!document.getElementById('kb-q')", 'le champ Terrain')
    assert fc.evaluate("() => document.querySelector('#kb-body .kb-achead').textContent") == T['none']
    assert fc.evaluate("() => document.querySelector('#kb-body .kb-account').textContent") == T['count'] % (N_CW, 0)
    assert fc.evaluate("() => [document.querySelectorAll('#kb-body .kb-acl > li').length, document.querySelectorAll('#kb-body .kb-acx').length, document.querySelectorAll('#kb-body .kb-acerr').length, document.querySelectorAll('#kb-body .kb-acf').length]") == [N_CW, N_CW, 0, 0]
    fc.locator('#kb-cancel').click()
    # Irak : aucun terrain, pas d'index
    fc.evaluate("() => { S.theatre = 'Iraq'; }")
    fc.locator('[data-act="kb-ac"]').click()
    attendre(fc, "!!document.getElementById('kb-q')", 'le champ Terrain')
    assert fc.evaluate("() => [document.querySelector('#kb-body .kb-achead').textContent, document.querySelectorAll('#kb-body .kb-account').length, document.querySelectorAll('#kb-body ul.kb-acl').length]") == \
        [('Irak · pas encore de charts pour ce théâtre' if lang == 'fr' else 'Iraq · no charts for this theatre yet'), 0, 0]
    fc.locator('#kb-cancel').click()
    # 503 : l'échec, non retenu
    bench = KbBench(fiches=False)
    pg2, fc2 = open_fc_window(browser, lang=lang, bench=bench)
    attendre(fc2, "!!document.querySelector('#kb-body .kb-acerr')", "l'échec dit dans la fenêtre")
    assert fc2.evaluate("() => [document.querySelector('#kb-body .kb-acerr').textContent, document.querySelectorAll('#kb-body .kb-acl, #kb-body .kb-account').length]") == \
        [('Les pages de Charts ne se lisent pas (hôte injoignable ou index illisible).' if lang == 'fr' else 'The Charts pages cannot be read (host unreachable or unreadable index).'), 0]
    fc2.locator('#kb-cancel').click()
    bench.fiches = True
    fc2.locator('[data-act="kb-ac"]').click()
    attendre(fc2, "document.querySelectorAll('#kb-body ul.kb-acl > li').length === arg", "l'index relu, la liste", arg=N_SYRIA)
    assert pg.errs == [] and pg2.errs == []


@needs_pw
def test_bg_the_same_list_in_its_window_and_the_same_absent_index(browser):
    pg, fr = open_bg(browser, 1280, 800, 'simple', host=Host(), theatre='{"theatre":"Syria"}')
    open_window(fr)
    attendre(fr, "document.querySelectorAll('#ac-body ul.kb-acl > li').length === arg", 'la liste entière', arg=N_SYRIA, lu="document.querySelectorAll('#ac-body ul.kb-acl > li').length")
    assert fr.evaluate("() => Array.from(document.querySelectorAll('#ac-body .kb-acf .kb-acn'), e => e.textContent).sort().join('|')") == 'Akrotiri|Ramat David'
    assert fr.evaluate("() => document.querySelector('#ac-body .kb-account').textContent") == '%d terrains, 2 avec charts' % N_SYRIA
    assert fr.evaluate("() => Array.from(document.querySelectorAll('#ac-body ul.kb-acl > li')).find(li => li.textContent.startsWith('Akrotiri')).outerHTML") == AKROTIRI_ROW.replace('10-9, 10-9A', '10-9')
    fr.locator('#ac-cancel').click()
    pg2, fr2 = open_bg(browser, 1280, 800, 'simple', host=Host(), theatre='{"theatre":"GermanyCW"}')
    open_window(fr2)
    attendre(fr2, "!!document.getElementById('kb-q')", 'le champ Terrain')
    assert fr2.evaluate("() => [document.querySelector('#ac-body .kb-achead').textContent, document.querySelector('#ac-body .kb-account').textContent, document.querySelectorAll('#ac-body .kb-acx').length, document.querySelectorAll('#ac-body .kb-acerr').length]") == \
        [TXT['fr']['none'], '%d terrains, 0 avec charts' % N_CW, N_CW, 0]
    assert pg.errs == [] and pg2.errs == []


@needs_pw
@pytest.mark.parametrize('w,h', [(390, 844), (360, 800)])
def test_phone_every_row_is_44_px_tall_stays_in_the_panel_and_the_list_scrolls(browser, w, h):
    pg, fc = open_fc_window(browser, w, h)
    attendre(fc, "document.querySelectorAll('#kb-body ul.kb-acl > li').length === arg", 'la liste entière', arg=N_SYRIA)
    m = fc.evaluate("""() => { const p = document.getElementById('kb-body').closest('.ui-panel').getBoundingClientRect(), ul = document.querySelector('#kb-body ul.kb-acl'), u = ul.getBoundingClientRect();
      const lis = Array.from(ul.children), hs = lis.map(l => l.getBoundingClientRect().height), rs = lis.map(l => l.getBoundingClientRect().right);
      return { minH: Math.min(...hs), maxRight: Math.max(...rs), panelRight: p.right, listRight: u.right, vw: innerWidth, sh: ul.scrollHeight, ch: ul.clientHeight, ov: getComputedStyle(ul).overflowY, st: (ul.scrollTop = 200, ul.scrollTop) }; }""")
    print('MESURES', w, h, m)
    assert m['minH'] >= 44 and m['maxRight'] <= m['panelRight'] + 0.5 and m['listRight'] <= m['panelRight'] + 0.5 and m['maxRight'] <= m['vw']
    assert m['ov'] == 'auto' and m['sh'] > m['ch'] and m['st'] > 0
    assert pg.errs == []


@needs_pw
def test_contrast_of_the_greyed_rows_in_the_four_themes(browser):
    pg, fc = open_fc_window(browser)
    attendre(fc, "document.querySelectorAll('#kb-body .kb-acx').length > 0", 'les lignes grisées')
    out = {}
    for th in THEMES:
        fc.evaluate('(t) => document.body.setAttribute("data-theme", t)', th)
        for sel in ('#kb-body .kb-acx .kb-acn', '#kb-body .kb-acx .kb-ack'):
            cs = fc.evaluate(CONTRAST, sel)
            out[(th, sel)] = min(cs)
            assert cs and min(cs) >= 4.5, (th, sel, min(cs))
    print('CONTRASTES', out)
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_rp_a_missing_index_is_no_sheet_yet_and_a_503_is_unavailable(browser, lang):
    want = {'fr': ('Pas de fiche', 'Ce terrain n’a pas encore de fiche.', 'Fiches indisponibles'), 'en': ('No sheet', 'This airfield has no sheet yet.', 'Sheets unavailable')}[lang]
    pg = open_shell(browser, 1280, 800, lang=lang, bench=KbBench())
    rp = open_tool(pg, 'rp')
    rp.evaluate("() => { S.theatre = 'Caucasus'; ficheOpen('Batumi', false); }")
    attendre(rp, "FI.phase === 'none'", 'pas de fiche', lu='FI.phase')
    assert rp.evaluate("() => [document.querySelector('#fiche-msg b').textContent, document.querySelector('#fiche-msg span').textContent, document.getElementById('fiche-msg').hidden, document.getElementById('fiche-credit').textContent]") == \
        [want[0], want[1], False, 'Airfield Charts']
    pg2 = open_shell(browser, 1280, 800, lang=lang, bench=KbBench(fiches=False))
    rp2 = open_tool(pg2, 'rp')
    rp2.evaluate("() => { S.theatre = 'Caucasus'; ficheOpen('Batumi', false); }")
    attendre(rp2, "FI.phase === 'down'", 'fiches indisponibles', lu='FI.phase')
    assert rp2.evaluate("() => document.querySelector('#fiche-msg b').textContent") == want[2]
    assert pg.errs == [] and pg2.errs == []


@needs_pw
def test_the_count_line_keeps_10_px_below_it_in_the_fc_and_the_bg(browser):
    pg, fc = open_fc_window(browser)
    attendre(fc, "!!document.querySelector('#kb-body .kb-account')", 'la ligne de compte')
    assert fc.evaluate("() => getComputedStyle(document.querySelector('#kb-body .kb-account')).marginBottom") == '10px'
    pg2, fr = open_bg(browser, 1280, 800, 'simple', host=Host(), theatre='{"theatre":"Syria"}')
    open_window(fr)
    attendre(fr, "!!document.querySelector('#ac-body .kb-account')", 'la ligne de compte')
    assert fr.evaluate("() => getComputedStyle(document.querySelector('#ac-body .kb-account')).marginBottom") == '10px'
    assert pg.errs == [] and pg2.errs == []
