"""Saisir sur la datacard (Datacard Generator) : côte à côte (1 280 × 800), une case simple se modifie sur place et donne le même état qu'une saisie dans l'éditeur, Échap ne change rien,
une ligne de liste ouvre sa section au rang, une valeur que l'éditeur ne permet pas d'écrire ne devient pas un champ ; le HTML de l'aperçu ne porte rien de la saisie (S0) ; au doigt, un appui ouvre l'éditeur sur le champ et rien sur place ; le survol et la saisie ouverte suivent le critère « souris » ; un redessin venu d'ailleurs la valide d'abord ; un seul clic valide et ouvre la case suivante ; au téléphone (412 × 915, au doigt), toucher une boîte fait paraître
« ✎ Modifier … », qui ouvre l'onglet et focalise le champ. Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) ; les contrôles passent par le DOM, jamais par une
capture, et chaque geste attend un état (tests/banc_attente.py), jamais une durée."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import banc_outil  # noqa: E402
from banc_attente import attendre, attendre_images, attendre_outil, attendre_shell, exemple  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
from _navigateur import CHROMIUM
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
SEED = "(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', '@@'); } catch (e) {} })();"
DOC = '() => JSON.stringify(doc)'
OVERLAY = "() => document.querySelectorAll('.dge-ed, .dge-tip, .dge-box, .dge-go').length"
TV = '#preview section[data-block="times"] .dc-tv'
# le HTML de l'aperçu, la rangée du bloc des balises retirée
NOB = """() => { const c = document.getElementById('preview').cloneNode(true);
  c.querySelectorAll('section.dc-block[data-block="beacons"]').forEach(b => b.closest('.dc-row').remove()); return c.innerHTML; }"""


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


def open_dg(br, w, h, touch=False, lang='fr', shell=False):
    if not shell:        # l'outil par son fichier ; shell=True : le test porte sur ce qui relie l'outil au shell
        pg, fr = banc_outil.ouvrir(br, 'dg', w, h, 'fl', lang, touch, CONTEXTS)
    else:
        kw = dict(has_touch=True, is_mobile=True) if touch else {}
        ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper(), **kw)
        ctx.add_init_script(SEED.replace('@@', lang))
        ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
        CONTEXTS.append(ctx)
        pg = ctx.new_page()
        pg.errs = []
        pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
        pg.goto(SHELL, wait_until='commit')
        attendre_shell(pg, delai=60000)
        exemple(pg, 'fl')
        card = pg.locator('#card-dg')
        card.scroll_into_view_if_needed()
        card.tap() if touch else card.click()
        fr = attendre_outil(pg, 'dg', delai=30000)
    attendre(fr, "!!document.querySelector('#preview .dc-page') && dgMeasurable() && !DG_UI.needLayout && curCard().times.some(x => hasText(x.value))",
             "l'aperçu de l'exemple mesuré", delai=30000)
    css = '.toast, #toast, [class*="toast"] { display: none !important; }'
    pg.add_style_tag(content=css)
    fr.add_style_tag(content=css)
    return pg, fr


def value_is(fr, path, value):
    attendre(fr, "getPath(curCard(), arg[0]) === arg[1] && document.querySelector('#editor [data-path=\"' + arg[0] + '\"]').value === arg[1]",
             '%s = %r (état et éditeur)' % (path, value), lu="[getPath(curCard(), arg[0]), document.querySelector('#editor [data-path=\"' + arg[0] + '\"]').value]", arg=[path, value])


def editor_type(fr, path, value):
    """Une saisie dans le champ de l'éditeur : le texte tapé, puis la sortie du champ"""
    fr.evaluate("(p) => { const d = document.querySelector('#editor [data-path=\"' + p + '\"]').closest('details'); if (d && !d.open) d.open = true; }", path)
    f = fr.locator('#editor [data-path="%s"]' % path)
    f.scroll_into_view_if_needed()
    f.fill(value)
    f.press('Tab')
    value_is(fr, path, value)


def open_in_place(fr, target, n=None):
    fr.locator(target).first.click()
    attendre(fr, '!!DGE.ed && !!document.activeElement.closest(".dge-ed")', 'une saisie sur place ouverte, le focus dans son champ', lu='[!!DGE.ed, document.activeElement.tagName]')
    if n is not None:
        assert fr.evaluate("() => document.querySelectorAll('.dge-ed input, .dge-ed textarea').length") == n


def in_place(pg, fr, target, values, paths):
    """Un clic sur la case de l'aperçu, la saisie dans ses champs (Tab de l'un à l'autre), Entrée"""
    open_in_place(fr, target, len(values))
    for k, v in enumerate(values):
        if k:
            pg.keyboard.press('Tab')
            assert fr.evaluate("() => !!document.activeElement.closest('.dge-ed')")
        pg.keyboard.press('Control+A')
        pg.keyboard.type(v)
    pg.keyboard.press('Enter')
    attendre(fr, '!DGE.ed && document.querySelectorAll(".dge-ed, .dge-tip").length === 0', 'la saisie validée, le calque retiré')
    for p, v in zip(paths, values):
        value_is(fr, p, v)


CASES = [
    # (la case de l'aperçu, les chemins de l'éditeur, les valeurs saisies)
    (TV + ' >> nth=3', ['times.3.value'], ['10:19']),
    ('#preview section[data-block="weather"] .dc-wgrid .wp:nth-child(3) .wv', ['weather.qnh'], ['1009 hPa']),
    ('#preview .dc-head .dc-op', ['meta.operation', 'meta.mission'], ['DESERT FOX', 'M4']),
]


@pytest.mark.parametrize('target,paths,values', CASES, ids=['times', 'weather', 'operation-mission'])
def test_a_simple_value_changed_in_place_gives_the_editor_state(browser, target, paths, values):
    pg, fr = open_dg(browser, 1280, 800)
    assert not fr.evaluate("() => DG_TABS.matches")
    before = fr.evaluate(DOC)
    old = [fr.evaluate("(p) => document.querySelector('#editor [data-path=\"' + p + '\"]').value", p) for p in paths]
    in_place(pg, fr, target, values, paths)
    after = fr.evaluate(DOC)
    assert after != before
    for p, v in zip(paths, old):         # la valeur d'avant, puis la même saisie, par l'éditeur
        editor_type(fr, p, v)
    assert fr.evaluate(DOC) == before
    for p, v in zip(paths, values):
        editor_type(fr, p, v)
    assert fr.evaluate(DOC) == after
    assert pg.errs == []


def test_escape_changes_nothing(browser):
    pg, fr = open_dg(browser, 1280, 800)
    before = fr.evaluate(DOC)
    open_in_place(fr, TV + ' >> nth=1')
    pg.keyboard.press('Control+A')
    pg.keyboard.type('23:59')
    pg.keyboard.press('Escape')
    attendre(fr, '!DGE.ed && document.querySelectorAll(".dge-ed, .dge-tip").length === 0', 'la saisie annulée, le calque retiré')
    assert fr.evaluate(DOC) == before
    assert pg.errs == []


def test_the_preview_html_carries_nothing_of_the_editing(browser):
    """S0 : #preview, sans la rangée des balises, a le même HTML avant un survol, pendant et après, pendant une saisie, après une saisie annulée, après une saisie validée puis remise"""
    pg, fr = open_dg(browser, 1280, 800)
    ref = fr.evaluate(NOB)
    fr.locator('#preview section[data-block="times"]').hover()
    attendre(fr, 'document.querySelectorAll(".dge-box .dge-pen").length === 1', 'le contour et le ✎ du survol posés')
    assert fr.evaluate(NOB) == ref
    pg.mouse.move(2, 2)
    attendre(fr, 'document.querySelectorAll(".dge-box").length === 0', 'le survol retiré')
    assert fr.evaluate(NOB) == ref
    open_in_place(fr, TV + ' >> nth=0')
    assert fr.evaluate(NOB) == ref
    pg.keyboard.press('Control+A')
    pg.keyboard.type('23:59')
    pg.keyboard.press('Escape')
    attendre(fr, '!DGE.ed', 'la saisie annulée')
    assert fr.evaluate(NOB) == ref
    old = fr.evaluate("() => curCard().times[0].value")
    in_place(pg, fr, TV + ' >> nth=0', ['23:59'], ['times.0.value'])
    assert fr.evaluate(NOB) != ref
    in_place(pg, fr, TV + ' >> nth=0', [old], ['times.0.value'])
    pg.mouse.move(2, 2)
    attendre(fr, 'document.querySelectorAll(".dge-box").length === 0', 'le survol retiré')
    assert fr.evaluate(NOB) == ref
    assert pg.errs == []


def test_a_list_line_opens_its_section_at_its_row(browser):
    """Le cap d'une ligne de navigation liée à la route (calculé) n'ouvre ni champ ni section : une bulle dit où le changer ; le titre de la boîte ouvre la section dans l'éditeur"""
    pg, fr = open_dg(browser, 1280, 800)
    before = fr.evaluate(DOC)
    fr.locator('#preview section[data-block="nav"] tbody tr').nth(2).locator('td').nth(2).click()
    attendre(fr, '!!DGE.calc && !DGE.ed', 'la bulle de la valeur calculée')
    assert fr.evaluate("() => document.querySelectorAll('.dge-ed').length") == 0
    fr.evaluate("() => { document.querySelectorAll('#ed-sections > details').forEach(d => { d.open = false; }); }")
    fr.locator('#preview section[data-block="nav"] .dc-bh').first.click()
    attendre(fr, "document.querySelector('#ed-sections > details[data-section=\"nav\"]').open", 'la section Navigation ouverte par le titre')
    assert fr.evaluate("() => document.querySelectorAll('.dge-ed, .dge-tip').length") == 0
    assert fr.evaluate(DOC) == before
    assert pg.errs == []


def test_a_read_only_value_does_not_become_a_field(browser):
    """Le carburant calculé d'après le FC n'est pas un champ : la bulle ; le titre du bloc ouvre la section Carburant"""
    pg, fr = open_dg(browser, 1280, 800)
    assert fr.evaluate("() => dgFuelView(curCard()) !== null")             # l'exemple : carburant et poids calculés d'après le FC
    before = fr.evaluate(DOC)
    fr.locator('#preview section[data-block="fuel"] .dc-fuel .fv').first.click()
    attendre(fr, '!!DGE.calc && !DGE.ed', 'la bulle de la valeur calculée')
    assert fr.evaluate("() => document.querySelectorAll('.dge-ed').length") == 0
    fr.locator('#preview section[data-block="fuel"] .dc-bh').first.click()
    attendre(fr, "document.querySelector('#ed-sections > details[data-section=\"fuel\"]').open", 'la section Carburant ouverte par le titre')
    assert fr.evaluate(DOC) == before
    assert pg.errs == []


TOUCH_ON = {'enabled': True, 'maxTouchPoints': 5}


@pytest.mark.parametrize('target,path', [(TV + ' >> nth=0', 'times.0.value'), (TV + ' >> nth=3', 'times.3.value'),
                                         ('#preview section[data-block="weather"] .dc-wgrid .wp:nth-child(3) .wv', 'weather.qnh'),
                                         ('#preview .dc-head .dc-op', 'meta.operation')], ids=['time-0', 'time-3', 'weather', 'operation-mission'])
def test_side_by_side_on_a_touch_screen_a_tap_opens_the_editor_field_and_nothing_in_the_preview(browser, target, path):
    """Côte à côte, au doigt (1 280 × 800) : un appui sur une valeur de la datacard n'ouvre aucun champ dans l'aperçu (DGE.ed nul, aucun calque) et met le focus sur le champ de l'éditeur du même chemin"""
    pg, fr = open_dg(browser, 1280, 800, touch=True)
    assert not fr.evaluate("() => DG_TABS.matches") and not fr.evaluate("() => uiFinePointer()")
    fr.evaluate("() => { document.querySelectorAll('#ed-sections > details').forEach(d => { d.open = false; }); }")
    before = fr.evaluate(DOC)
    fr.locator(target).first.tap()
    attendre(fr, "document.activeElement.dataset.path === arg && !!document.activeElement.closest('#editor')", "le champ de l'éditeur de même chemin focalisé", lu='[document.activeElement.tagName, document.activeElement.dataset.path]', arg=path)
    assert fr.evaluate("(p) => document.activeElement.closest('details.ed-section').open && !!document.querySelector('#editor [data-path=\"' + p + '\"]')", path)       # sa section est ouverte
    assert fr.evaluate("() => DGE.ed === null && DGE.mark === null")
    assert fr.evaluate(OVERLAY) == 0
    assert fr.evaluate(DOC) == before
    assert pg.errs == []


def test_side_by_side_on_a_touch_screen_the_whole_window_is_left_and_a_calculated_value_keeps_its_bubble(browser):
    """Au doigt, le plein écran de l'aperçu est quitté avant l'éditeur ; une valeur calculée garde sa bulle ; le titre d'une boîte ouvre toujours sa section"""
    pg, fr = open_dg(browser, 1280, 800, touch=True)
    fr.evaluate("() => dgFullSet(true)")
    attendre(fr, 'DG_FULL', "l'aperçu sur toute la fenêtre")
    fr.locator(TV).nth(1).tap()
    attendre(fr, "!DG_FULL && document.activeElement.dataset.path === 'times.1.value'", "le plein écran quitté, le champ de l'éditeur focalisé", lu='[DG_FULL, document.activeElement.dataset.path]')
    assert fr.evaluate("() => DGE.ed === null") and fr.evaluate(OVERLAY) == 0
    fr.locator('#preview section[data-block="fuel"] .dc-fuel .fv').first.tap()
    attendre(fr, '!!DGE.calc && !DGE.ed', 'la bulle de la valeur calculée')
    fr.evaluate("() => { document.querySelectorAll('#ed-sections > details').forEach(d => { d.open = false; }); }")
    fr.locator('#preview section[data-block="nav"] .dc-bh').first.tap()
    attendre(fr, "document.querySelector('#ed-sections > details[data-section=\"nav\"]').open", 'la section Navigation ouverte par le titre')
    assert fr.evaluate("() => DGE.ed === null") and fr.evaluate("() => document.querySelectorAll('.dge-ed').length") == 0
    assert pg.errs == []


def test_on_a_touch_screen_every_value_of_the_datacard_has_its_editor_field_by_its_path(browser):
    """Pour chaque valeur de l'aperçu qui se saisit sur place (toutes les boîtes de l'exemple), dgeOpen ouvre la section et focalise le champ de l'éditeur de même chemin"""
    pg, fr = open_dg(browser, 1280, 800, touch=True)
    r = fr.evaluate("""() => {
      const out = { n: 0, bad: [] };
      document.querySelectorAll('#preview .dc-top, #preview .dc-head, #preview section.dc-block').forEach(z => {
        dgeValues(curCard(), z).forEach(o => {
          const g = dgeValueTarget(z, o);
          if (g.calc || !g.paths || !g.paths.length) return;
          out.n++;
          dgeOpen(g, true);
          const f = dgeFocusable(document.querySelector('#editor ' + dgeSel(g.paths[0])));
          if (!f || document.activeElement !== f || !f.closest('#editor')) out.bad.push([g.paths[0], g.sec, !!f, document.activeElement.tagName]);
        });
      });
      return out; }""")
    assert r['n'] > 25 and r['bad'] == [], r
    assert pg.errs == []


def test_hovering_with_a_mouse_outlines_a_value_only_while_the_pointer_criterion_matches(browser):
    """Le survol (contour, ✎) suit le critère : à la souris il paraît ; quand le critère cesse de correspondre, le contour est retiré et il ne revient pas"""
    pg, fr = open_dg(browser, 1280, 800)
    assert fr.evaluate("() => uiFinePointer()")
    box = fr.locator(TV).nth(0).bounding_box()
    pg.mouse.move(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
    attendre(fr, "document.querySelectorAll('.dge-box').length === 1", 'le contour du survol')
    cdp = pg.context.new_cdp_session(pg)
    cdp.send('Emulation.setTouchEmulationEnabled', TOUCH_ON)
    attendre(fr, "!uiFinePointer() && document.querySelectorAll('.dge-box').length === 0", 'le critère perdu, le contour retiré', lu='[uiFinePointer(), document.querySelectorAll(".dge-box").length]')
    pg.mouse.move(box['x'] + 2, box['y'] + 2)
    pg.mouse.move(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
    attendre_images(fr, 4)
    assert fr.evaluate("() => document.querySelectorAll('.dge-box, .dge-ed').length") == 0
    assert pg.errs == []


def test_when_the_pointer_criterion_stops_matching_an_open_field_is_committed_and_its_layer_removed(browser):
    """Une saisie sur place ouverte (souris) quand le critère cesse de correspondre : la frappe est écrite, le calque retiré ; au doigt, un appui ouvre l'éditeur"""
    pg, fr = open_dg(browser, 1280, 800)
    assert fr.evaluate("() => uiFinePointer()")
    open_in_place(fr, TV + ' >> nth=0')
    pg.keyboard.press('Control+A')
    pg.keyboard.type('05:45')
    cdp = pg.context.new_cdp_session(pg)
    cdp.send('Emulation.setTouchEmulationEnabled', TOUCH_ON)
    attendre(fr, '!uiFinePointer() && !DGE.ed', 'le critère perdu, la saisie fermée', lu='[uiFinePointer(), !!DGE.ed]')
    assert fr.evaluate(OVERLAY) == 0
    value_is(fr, 'times.0.value', '05:45')
    assert fr.evaluate("() => JSON.parse(localStorage.getItem('datacard_state_v1')).cards[curIdx].times[0].value") == '05:45'
    fr.locator(TV).nth(1).click()
    attendre(fr, "document.activeElement.dataset.path === 'times.1.value' && !!document.activeElement.closest('#editor')", "au doigt, le champ de l'éditeur", lu='document.activeElement.dataset.path')
    assert fr.evaluate("() => DGE.ed === null") and fr.evaluate(OVERLAY) == 0
    assert pg.errs == []


def test_the_field_manual_says_that_typing_in_place_needs_a_mouse():
    fm = (ROOT / 'dist' / 'dcs_field_manual.html').read_text(encoding='utf-8')
    fr_ = 'La saisie sur place demande une souris ou un pavé tactile\u202f: sur un écran tactile, toucher une valeur de la datacard l’ouvre dans l’éditeur. Au téléphone, on touche une boîte, puis <strong>Modifier</strong>.'
    en = 'Typing in place needs a mouse or a trackpad: on a touch screen, touching a value of the datacard opens it in the editor. On a phone, touch a box, then <strong>Edit</strong>.'
    assert fm.count(fr_) == 1 and fm.count(en) == 1


def test_a_redraw_from_elsewhere_commits_the_field_first(browser):
    """Le shell change la langue pendant une saisie sur place : la frappe est écrite, le calque retiré"""
    pg, fr = open_dg(browser, 1280, 800)
    open_in_place(fr, TV + ' >> nth=0')
    pg.keyboard.press('Control+A')
    pg.keyboard.type('05:55')
    fr.evaluate("() => setLang('en')")
    attendre(fr, "CURRENT_LANG === 'en' && !DGE.ed", 'la langue changée, la saisie fermée')
    assert fr.evaluate(OVERLAY) == 0
    value_is(fr, 'times.0.value', '05:55')
    assert fr.evaluate("() => JSON.parse(localStorage.getItem('datacard_state_v1')).cards[curIdx].times[0].value") == '05:55'
    assert pg.errs == []


def test_one_click_commits_and_opens_the_next_box(browser):
    pg, fr = open_dg(browser, 1280, 800)
    # la ligne IP (rang 2, sans rôle) : Décollage et RTB suivent leur point, une saisie y va au point
    open_in_place(fr, TV + ' >> nth=2')
    pg.keyboard.press('Control+A')
    pg.keyboard.type('09:46')
    fr.locator('#preview section[data-block="weather"] .dc-wgrid .wp:nth-child(1)').click()
    attendre(fr, "!!DGE.ed && DGE.ed.paths[0] === 'weather.wind' && !!document.activeElement.closest('.dge-ed')", 'la case Vent ouverte sur place, du même clic',
             lu='DGE.ed && DGE.ed.paths')
    value_is(fr, 'times.2.value', '09:46')
    assert pg.errs == []


def test_on_a_phone_a_touched_box_gets_its_button(browser):
    pg, fr = open_dg(browser, 412, 915, touch=True)
    assert fr.evaluate("() => DG_TABS.matches")
    fr.locator('#tab-bar button[data-tab="preview"]').tap()
    attendre(fr, "document.body.dataset.activeTab === 'preview'", "l'onglet Aperçu")
    before = fr.evaluate(DOC)
    fr.locator(TV).nth(2).tap()
    attendre(fr, "!!document.querySelector('.dge-go')", 'le bouton paru')
    assert fr.evaluate("() => document.querySelectorAll('.dge-ed').length") == 0          # rien ne s'écrit sur place
    btn = fr.evaluate("() => { const b = document.querySelector('.dge-go'); const r = b.getBoundingClientRect(), z = document.querySelector('#preview section[data-block=\"times\"]').getBoundingClientRect(); return { text: b.textContent, h: r.height, below: r.top >= z.bottom - 1 }; }")
    assert btn['text'] == '✎ Modifier HORAIRES' and btn['h'] >= 44 and btn['below']
    fr.locator('.dge-go').tap()
    attendre(fr, "document.body.dataset.activeTab === 'mission' && document.activeElement.dataset.path === 'times.2.value'", "l'onglet Mission, le champ focalisé",
             lu='[document.body.dataset.activeTab, document.activeElement.dataset.path]')
    assert fr.evaluate(OVERLAY) == 0
    assert fr.evaluate(DOC) == before
    assert pg.errs == []
