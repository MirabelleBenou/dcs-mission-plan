"""Les valeurs vides du Briefing Generator et le clic à côté d'un texte : à la souris, côte à côte, une valeur que la page n'imprime pas est proposée par une étiquette (« + Opération ») posée hors des pages ; la valider
écrit l'état et l'éditeur ; ni le HTML de l'aperçu ni un export ne change ; un clic à côté d'un texte, dans sa ligne ou son bloc, ouvre la valeur la plus proche ; une image et le blanc de la page gardent leur
comportement ; aucune étiquette ne couvre un texte, sous les huit thèmes, à la colonne par défaut et à la colonne la plus large ; au doigt et en onglets, rien ne change.
Joué à 1 280 × 800 et 412 × 915 sur l'outil construit ; chaque geste attend un état (tests/banc_attente.py), jamais une durée ; des règles, pas des faits d'un lot."""
import pytest

from banc_attente import attendre, attendre_lecture_stable
from test_bg_saisie import (FMTS, HAS_PW, STATE, browser, close_contexts, open_bg, set_state, settle)  # noqa: F401

pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
THEMES = ('cw-nato', 'cw-soviet', 'modern-nato', 'modern-east', 'cartes-nuit', 'cartes-jour', 'archives-jour', 'archives-nuit')
BLANK = ("const m = state.meta; ['operation', 'mission', 'date', 'time', 'docRef'].forEach(k => m[k] = ''); state.sitac.points = []; state.sitac.metar = ''; "
         "state.mission.objectives = []; state.radioPlan.items = []; state.mission.farp = [];")
VIERGE = '() => { %s }' % BLANK
LABELS = "() => Array.from(document.querySelectorAll('.bgv button'), b => b.textContent)"
HEAD = {'fr': ['+ Opération', '+ Mission', '+ Date', '+ Heure (L)', '+ Référence'], 'en': ['+ Operation', '+ Mission', '+ Date', '+ Time (L)', '+ Reference']}
BODY = {'fr': ['+ Situation', '+ Objectif', '+ METAR', 'Fréquences ↗', 'Terrains ↗'], 'en': ['+ Situation', '+ Objective', '+ METAR', 'Frequencies ↗', 'Airfields ↗']}
PIXEL = 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'


def label(fr, key):
    return fr.locator('.bgv button[data-bgv="%s"]' % key)


def opened(fr, path):
    attendre(fr, "!!BGE.ed && BGE.ed.path === arg && document.activeElement === BGE.ed.input", 'la saisie de %s ouverte' % path, arg=path,
             lu="[BGE.ed && BGE.ed.path, document.activeElement.tagName]")


@pytest.mark.parametrize('lang', ['fr', 'en'])
@pytest.mark.parametrize('fmt', FMTS)
def test_a_blank_briefing_offers_its_empty_values_and_a_value_typed_reaches_the_state_and_the_editor(browser, fmt, lang):
    pg, fr = open_bg(browser, 1280, 800, fmt, lang=lang)
    assert fr.evaluate(LABELS) == []                                                           # l'exemple est rempli
    set_state(fr, VIERGE)
    assert fr.evaluate(LABELS) == HEAD[lang] + (BODY[lang] if fmt == 'simple' else [])
    opacity = "() => getComputedStyle(document.querySelector('.bgv')).opacity"
    pg.mouse.move(2, 400)
    attendre(fr, "getComputedStyle(document.querySelector('.bgv')).opacity === '0'", 'la souris hors de l’aperçu : les étiquettes cachées', lu='1')
    fr.locator('#preview .page').first.hover()
    assert fr.evaluate(opacity) == '1'
    for key, value in (('meta.operation', 'STEPPE WIND'), ('meta.date', '1989-04-01')):
        label(fr, key).click()
        opened(fr, key)
        pg.keyboard.type(value)
        pg.keyboard.press('Enter')
        settle(fr)
        assert fr.evaluate("(k) => state.meta[k]", key.split('.')[1]) == value
        assert fr.evaluate("(k) => Array.from(document.querySelectorAll('[data-bind=\"' + k + '\"]'), e => e.value)", key) == [value]
        assert label(fr, key).count() == 0 and fr.locator('#preview [data-bgp="%s"]' % key).count() >= 1
    assert pg.errs == []


def test_escape_writes_nothing_and_the_first_point_of_an_empty_list_gets_its_editor_row(browser):
    pg, fr = open_bg(browser, 1280, 800, 'simple')
    set_state(fr, VIERGE)
    before = fr.evaluate(STATE)
    label(fr, 'sitac.points.0').click()
    opened(fr, 'sitac.points.0')
    pg.keyboard.type('à jeter')
    pg.keyboard.press('Escape')
    settle(fr)
    assert fr.evaluate(STATE) == before and fr.evaluate("() => state.sitac.points") == []
    label(fr, 'sitac.points.0').click()
    opened(fr, 'sitac.points.0')
    assert fr.evaluate("() => BGE.ed.input.tagName") == 'TEXTAREA'
    assert fr.evaluate("() => BGE.ed.box.offsetWidth >= document.querySelector('#preview .page').getBoundingClientRect().width * .8")
    pg.keyboard.type('La FARP a été prise')
    pg.keyboard.press('Control+Enter')
    settle(fr)
    assert fr.evaluate("() => state.sitac.points") == ['La FARP a été prise']
    rows = fr.evaluate("() => Array.from(document.querySelectorAll('[data-list=\"sitac.points\"]'), c => Array.from(c.querySelectorAll('textarea'), t => t.value))")
    assert rows and all(r == ['La FARP a été prise'] for r in rows), rows
    assert pg.errs == []


@pytest.mark.parametrize('fmt', FMTS)
def test_the_labels_change_neither_the_preview_nor_an_exported_page(browser, fmt):
    pg, fr = open_bg(browser, 1280, 800, fmt)
    set_state(fr, VIERGE)
    r = fr.evaluate("""() => {
      const read = () => [document.getElementById('preview').outerHTML,
        Array.from(document.querySelectorAll('#preview .page'), p => { const c = p.cloneNode(true); bgStripMarks(c); return c.outerHTML; }).join(''), document.querySelectorAll('.bgv').length];
      const put = bgvPut;
      renderPreview();
      const avec = read();
      let sans;
      try { bgvPut = () => {}; document.querySelectorAll('.bgv').forEach(e => e.remove()); renderPreview(); sans = read(); }
      finally { bgvPut = put; renderPreview(); }
      return { avec: avec[2], sans: sans[2], html: avec[0] === sans[0], export: avec[1] === sans[1] }; }""")
    assert r['avec'] > 0 and r['sans'] == 0 and r['html'] and r['export'], r
    assert pg.errs == []


def click_at(pg, fr, sel, dx=None, dy=None):
    """Un clic dans le rectangle de sel : dx, dy depuis la gauche et le haut (négatifs : depuis la droite et le bas) ; à défaut le milieu"""
    loc = fr.locator(sel).first
    loc.scroll_into_view_if_needed()
    b = loc.bounding_box()
    x = b['x'] + (b['width'] / 2 if dx is None else dx if dx >= 0 else b['width'] + dx)
    y = b['y'] + (b['height'] / 2 if dy is None else dy if dy >= 0 else b['height'] + dy)
    pg.mouse.click(x, y)


def test_a_click_beside_a_text_opens_the_nearest_value_of_its_line_or_block_and_the_blank_of_the_page_does_nothing(browser):
    pg, fr = open_bg(browser, 1280, 800, 'simple')
    for sel, path in (('#preview li[data-bgp="sitac.points.0"]', 'sitac.points.0'), ('#preview .p-section[data-bgz="header"]', 'meta.time')):
        click_at(pg, fr, sel, dx=-4)
        opened(fr, path)
        pg.keyboard.press('Escape')
        settle(fr)
    set_state(fr, VIERGE)
    before = fr.evaluate(STATE)
    fr.evaluate("() => document.querySelectorAll('#editor > details.ed-section').forEach(d => { d.open = false; })")
    click_at(pg, fr, '#preview .page')
    attendre(fr, '!previewTimer')
    assert fr.evaluate("() => BGE.ed === null && Array.from(document.querySelectorAll('#editor > details.ed-section')).every(d => !d.open)") and fr.evaluate(STATE) == before
    assert pg.errs == []


def test_a_click_in_the_blank_of_a_mission_block_opens_a_value_of_that_block(browser):
    pg, fr = open_bg(browser, 1280, 800, 'full')
    fr.locator('#preview .phase-block').first.scroll_into_view_if_needed()
    click_at(pg, fr, '#preview .phase-block .phase-block-label', dx=-4)
    attendre(fr, "!!BGE.ed && /^phases\\.0\\./.test(BGE.ed.path)", 'une valeur de la première mission ouverte', lu='BGE.ed && BGE.ed.path')
    assert pg.errs == []


def test_a_click_on_a_photo_opens_the_editor_and_not_its_caption(browser):
    pg, fr = open_bg(browser, 1280, 800, 'simple')
    set_state(fr, "(src) => { state.photos = [{ img: src, title: 'Vallée', caption: 'Une légende' }]; }", PIXEL)
    fr.evaluate("() => document.querySelectorAll('#editor > details.ed-section').forEach(d => { d.open = false; })")
    fr.locator('#preview .p-photo .p-imgframe').first.scroll_into_view_if_needed()
    click_at(pg, fr, '#preview .p-photo .p-imgframe img')
    attendre(fr, "document.querySelector('#editor > details.ed-section[data-section=\"s-photos\"]').open", 'la section des photos ouverte')
    assert fr.evaluate("() => BGE.ed === null && !document.querySelector('.bge-ed')")
    assert pg.errs == []


def test_a_label_clicked_during_a_typing_commits_it_and_opens_the_label_aimed_at(browser):
    pg, fr = open_bg(browser, 1280, 800, 'simple')
    set_state(fr, VIERGE)
    label(fr, 'sitac.points.0').click()
    opened(fr, 'sitac.points.0')
    covered = fr.evaluate("""() => { const f = BGE.ed.box.getBoundingClientRect(); return Array.from(document.querySelectorAll('.bgv button')).filter(b => { const r = b.getBoundingClientRect();
      return Math.min(r.right, f.right) - Math.max(r.left, f.left) > 1 && Math.min(r.bottom, f.bottom) - Math.max(r.top, f.top) > 1; }).map(b => b.textContent); }""")
    assert covered == []                                                # le champ ne couvre aucune étiquette
    pg.keyboard.type('Un point')
    label(fr, 'mission.objectives.0').click()                          # la validation ajoute un bloc : l'étiquette visée se déplace
    opened(fr, 'mission.objectives.0')
    assert fr.evaluate("() => state.sitac.points") == ['Un point'] and label(fr, 'sitac.points.0').count() == 0
    pg.keyboard.press('Escape')
    settle(fr)
    assert fr.evaluate("() => state.mission.objectives") == []
    assert pg.errs == []


# les recouvrements : chaque étiquette contre chaque ligne de texte des pages, les autres étiquettes, sa page (sauf sous une page pleine) et, sous Archives, sa case du cartouche
PLACES = """(name) => {
  const bad = [], pages = Array.from(document.querySelectorAll('#preview .page')), rects = [];
  pages.forEach(p => { const it = document.createTreeWalker(p, NodeFilter.SHOW_TEXT); for (let n = it.nextNode(); n; n = it.nextNode()) { if (!n.textContent.trim()) continue;
    const g = document.createRange(); g.selectNodeContents(n); Array.from(g.getClientRects()).forEach(r => rects.push([r, n.textContent.trim().slice(0, 20)])); } });
  const hit = (a, b) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
  const btns = Array.from(document.querySelectorAll('.bgv button')), cart = document.querySelector('#preview .op-cart');
  btns.forEach((b, i) => {
    const r = b.getBoundingClientRect(), k = ['meta.operation', 'meta.mission', 'meta.date', 'meta.time'].indexOf(b.dataset.bgv);
    rects.forEach(t => { if (hit(r, t[0])) bad.push([b.textContent, 'couvre', t[1]]); });
    btns.slice(i + 1).forEach(o => { if (hit(r, o.getBoundingClientRect())) bad.push([b.textContent, 'couvre', o.textContent]); });
    const inside = q => r.left >= q.left - 1 && r.right <= q.right + 1 && r.top >= q.top - 1 && r.bottom <= q.bottom + 1;
    const under = pages.some(p => { const q = p.getBoundingClientRect(); return r.top >= q.bottom && r.top < q.bottom + 40; });
    if (!pages.some(p => inside(p.getBoundingClientRect())) && !(under && name === 'pleine')) bad.push([b.textContent, 'hors de sa page']);
    if (cart && k >= 0 && !inside(cart.children[k].getBoundingClientRect())) bad.push([b.textContent, 'hors de sa case']);
  });
  return { n: btns.length, bad: bad }; }"""
STATES = {
    'vierge': BLANK,
    'titre': BLANK + "state.meta.operation = 'OPERATION STEPPE WIND'; state.meta.mission = 'M3';",
    'date': BLANK + "state.meta.date = '1989-03-22'; state.meta.time = '08:00'; state.meta.docRef = 'SW-M3-1989';",
    'pleine': "state.meta.operation = ''; state.sitac.points = Array.from({ length: 31 }, (_, i) => 'point ' + i);",
}


@pytest.mark.parametrize('wide', [False, True], ids=['colonne', 'colonne_large'])
@pytest.mark.parametrize('fmt', FMTS)
def test_under_the_eight_themes_no_label_covers_a_text_or_leaves_its_place(browser, fmt, wide):
    """colonne_large : la poignée poussée à fond, l'aperçu au plus étroit, la page la plus réduite"""
    pg, fr = open_bg(browser, 1280, 800, fmt)
    if wide:
        fr.focus('.ui-vsplit')
        pg.keyboard.press('End')
    for theme in THEMES:
        for name, js in STATES.items():
            fr.evaluate("(t) => { applyTheme(t); }", theme)
            set_state(fr, '() => { %s }' % js)
            fr.evaluate("() => document.fonts.ready.then(() => true)")
            attendre_lecture_stable(fr, "() => [document.getElementById('preview').innerHTML.length, document.querySelector('#preview .page').offsetHeight, document.fonts.status, !!previewTimer]", "l'aperçu au repos")
            pg.mouse.move(2, 400)
            fr.locator('#preview .page').first.hover(position={'x': 5, 'y': 5})          # l'entrée de la souris repose les étiquettes
            r = fr.evaluate(PLACES, name)
            assert r['n'] >= 1 and r['bad'] == [], (theme, name, r)
    assert pg.errs == []


@pytest.mark.parametrize('w,h', [(1280, 800), (412, 915)], ids=['cote_a_cote', 'onglets'])
def test_at_the_finger_and_in_tabs_there_is_no_label_and_a_tap_beside_a_value_does_what_it_did(browser, w, h):
    pg, fr = open_bg(browser, w, h, 'simple', touch=True)
    set_state(fr, "() => { state.meta.operation = ''; }")
    assert fr.evaluate("() => !uiFinePointer()") and fr.evaluate("() => document.querySelectorAll('.bgv').length") == 0
    fr.evaluate("() => document.querySelectorAll('#editor > details.ed-section').forEach(d => { d.open = false; })")
    before = fr.evaluate(STATE)
    loc = fr.locator('#preview .p-section[data-bgz="header"]').first
    loc.scroll_into_view_if_needed()
    b = loc.bounding_box()
    pg.touchscreen.tap(b['x'] + b['width'] - 4, b['y'] + b['height'] / 2)
    if fr.evaluate("() => BGE_TABS.matches"):
        attendre(fr, "!!BGE.mark && BGE.mark.a.dataset.bgk === 'ed'", 'le bandeau marqué', lu='!!BGE.mark')
    else:                                                                              # la case du bandeau : sa section, aucun champ d'une valeur voisine
        attendre(fr, "document.querySelector('#editor > details.ed-section[data-section=\"header\"]').open", "la section de l'en-tête ouverte")
        assert fr.evaluate("() => document.activeElement.getAttribute('data-bind')") is None
    assert fr.evaluate("() => BGE.ed === null") and fr.evaluate(STATE) == before
    assert pg.errs == []
