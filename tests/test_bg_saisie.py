"""Saisir sur les pages du Briefing Generator : un clic sur un texte de l'aperçu l'ouvre sur place (court : Entrée valide ; long : Entrée = nouvelle ligne, Ctrl+Entrée valide), la valeur va dans l'état et dans le champ
de l'éditeur, Échap ne change rien, Tab passe d'une valeur à l'autre d'une case composée, une liste dont une ligne vide est sautée écrit au bon rang, un état remplacé pendant la saisie n'écrit rien, une case que
l'éditeur seul change quitte le plein écran et ouvre sa section, la vue suit un bloc qui change de page, le titre de l'opération s'imprime dans le bandeau de la couverture, l'aperçu ne porte, hors repères, rien de plus que
sans repères, rien n'entre dans l'aperçu pendant la saisie, et au téléphone (412 × 915, au doigt) rien ne s'écrit sur place : « ✎ Modifier … » ouvre l'onglet et le champ.
Brief complet et brief rapide, à 1 280 × 800 et sur toute la fenêtre à 1 920 × 1 080. Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) ; les contrôles passent par le DOM et les fichiers,
jamais par une capture, et chaque geste attend un état (tests/banc_attente.py), jamais une durée ; des règles, pas des faits du lot."""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_images, attendre_outil, attendre_shell, exemple  # noqa: E402
from _navigateur import CHROMIUM
import banc_outil  # noqa: E402
import banc_stockage  # noqa: E402
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
pytestmark = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
SEED = "(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', '@@'); } catch (e) {} })();"
STATE = '() => JSON.stringify(state)'
PREVIEW = "() => document.getElementById('preview').outerHTML"
OVERLAY = "() => document.querySelectorAll('.bge-ed, .bge-tip, .bge-box, .bge-go').length"
VIEWS = [('normal', 1280, 800, False), ('plein', 1920, 1080, True)]
VIEW_IDS = [v[0] for v in VIEWS]
FMTS = ['full', 'simple']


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


def open_bg_shell(br, w, h, lang='fr', touch=False):
    # Garde le shell : le test recharge le shell et attend que l'outil se rouvre par l'adresse ("rechargement")
    kw = dict(has_touch=True, is_mobile=True) if touch else {}
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper(), **kw)
    ctx.add_init_script(SEED.replace('@@', lang))
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    CONTEXTS.append(ctx)
    pg = ctx.new_page()
    pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    exemple(pg, 'mc')
    card = pg.locator('#card-bg')
    card.scroll_into_view_if_needed()
    card.tap() if touch else card.click()
    fr = attendre_outil(pg, 'bg', delai=30000)
    attendre_images(fr, 2)
    return pg, fr


def open_bg(br, w, h, fmt='full', full=False, touch=False, lang='fr', shell=False):
    # Le Briefing Generator s'ouvre par son fichier (banc_outil), sans décoder les outils du shell ; shell=True garde le shell (un test qui recharge le shell)
    if shell:
        pg, fr = open_bg_shell(br, w, h, lang, touch)
    else:
        pg, fr = banc_outil.ouvrir(br, 'bg', w, h, 'mc', lang, touch, CONTEXTS)
        attendre_images(fr, 2)
    if fmt != fr.evaluate("() => state.meta.format"):
        fr.evaluate("(f) => setFormat(f)", fmt)
    if touch or w <= 1100:
        fr.evaluate("() => setActiveTab('preview')")
    attendre(fr, "document.querySelectorAll('#preview .page').length >= 1 && document.getElementById('preview-wrap').clientWidth > 0 && !previewTimer", "l'aperçu affiché")
    css = '.toast, #toast, [class*="toast"] { display: none !important; }'
    pg.add_style_tag(content=css)
    fr.add_style_tag(content=css)
    if full:
        fr.evaluate("() => bgFullSet(true)")
        attendre(fr, "BG_FULL === true && !previewTimer", 'plein écran')
    return pg, fr


def settle(fr):
    """La saisie est fermée, son calque retiré, l'aperçu refait"""
    attendre(fr, "!BGE.ed && !previewTimer && document.querySelectorAll('.bge-ed, .bge-tip').length === 0", 'la saisie validée, le calque retiré, l’aperçu refait',
             lu="[!!BGE.ed, !!previewTimer, document.querySelectorAll('.bge-ed, .bge-tip').length]")


def set_state(fr, js, arg=None):
    """Prépare l'état comme le ferait l'éditeur, puis l'aperçu se refait"""
    fr.evaluate("(a) => { (%s)(a); renderEditorBindings(); renderPreview(); }" % js, arg)
    attendre(fr, '!previewTimer', "l'aperçu refait")


def open_case(fr, sel, n=None):
    loc = fr.locator(sel).first
    loc.scroll_into_view_if_needed()
    loc.click()
    attendre(fr, "!!BGE.ed && !!document.activeElement.closest('.bge-ed')", 'une saisie sur place ouverte, le focus dans son champ', lu="[!!BGE.ed, document.activeElement.tagName]")


def case_sel(path, kind=None):
    return '#preview [data-bgp="%s"]%s' % (path, '[data-bgk="%s"]' % kind if kind else '')


# les valeurs de l'éditeur d'un chemin, toutes les cases qui le portent (un champ lié existe aux deux formats)
EDITOR_VALUES = """(path) => {
  let m;
  const val = e => e ? e.value : null;
  if ((m = /^phases\\.(\\d+)\\.(.+)$/.exec(path))) {
    const r = m[2], d = document.getElementById('phase-editor'); let x;
    if (/^(title|objective|flightPlan|notes|subgroup)$/.test(r)) return [val(document.getElementById('pf-' + r))];
    if ((x = /^execution\\.(\\d+)\\.text$/.exec(r))) return [val(d.querySelectorAll('#phase-exec-list > div')[+x[1]].querySelector('.ed-list-item input'))];
    if ((x = /^execution\\.(\\d+)\\.subtasks\\.(\\d+)$/.exec(r))) return [val(d.querySelectorAll('#phase-exec-list > div')[+x[1]].querySelectorAll('.ed-subtask-row input')[+x[2]])];
    return [];
  }
  if ((m = /^(.+)\\.(\\d+)$/.exec(path)) && document.querySelector('[data-list="' + m[1] + '"]'))
    return Array.from(document.querySelectorAll('[data-list="' + m[1] + '"]'), c => val(c.children[+m[2]].querySelector('textarea')));
  return Array.from(document.querySelectorAll('[data-bind="' + path + '"]'), val);
}"""
GET = "(path) => path.split('.').reduce((o, k) => o == null ? undefined : o[k], state)"


def value_is(fr, path, value):
    attendre(fr, "(%s)(arg[0]) === arg[1] && (%s)(arg[0]).length > 0 && (%s)(arg[0]).every(v => v === arg[1])" % (GET, EDITOR_VALUES, EDITOR_VALUES), '%s = %r (état et éditeur)' % (path, value),
             lu="[(%s)(arg[0]), (%s)(arg[0])]" % (GET, EDITOR_VALUES), arg=[path, value])


# (le chemin, sa nature) : les valeurs t et m de chaque format, sur l'exemple « mc »
COMMON = [('meta.docRef', 't'), ('meta.date', 't'), ('meta.time', 't'), ('meta.operation', 't'), ('meta.mission', 't'), ('sitac.metar', 't'), ('sitac.points.1', 'm'), ('mission.objectives.2', 'm'),
          ('mission.threats.tanks', 't'), ('mission.threats.apc', 't'), ('mission.threats.aaa', 't'), ('mission.threats.sam', 't'), ('mission.threats.note', 'm')]
CASES = {
    'full': COMMON + [('cover.title', 't'), ('cover.narrative', 'm'), ('sitac.date', 't'), ('phases.2.title', 't'), ('phases.2.subgroup', 't'), ('phases.2.objective', 'm'), ('phases.2.notes', 'm'),
                      ('phases.2.execution.1.text', 't'), ('phases.2.execution.2.subtasks.1', 't'), ('phases.2.flightPlan', 't'), ('phases.0.title', 't')],
    'simple': COMMON,
}


@pytest.mark.parametrize('view,w,h,full', VIEWS, ids=VIEW_IDS)
@pytest.mark.parametrize('fmt', FMTS)
def test_every_short_and_long_text_is_typed_in_place_and_reaches_the_state_and_the_editor(browser, fmt, view, w, h, full):
    pg, fr = open_bg(browser, w, h, fmt, full)
    assert not fr.evaluate("() => BGE_TABS.matches")
    for k, (path, kind) in enumerate(CASES[fmt]):
        sel = case_sel(path, kind)
        assert fr.locator(sel).count() >= 1, 'pas de case %s dans l’aperçu (%s)' % (path, fmt)
        before = fr.evaluate(STATE)
        open_case(fr, sel)
        info = fr.evaluate("""() => { const e = BGE.ed, a = e.a, ia = getComputedStyle(e.input), ca = getComputedStyle(a), pg = a.closest('.page'), s = pg.getBoundingClientRect().width / pg.offsetWidth;
          return { tag: e.input.tagName, kind: e.kind, inWrap: e.box.parentElement.id === 'preview-wrap', inPreview: document.querySelectorAll('#preview .bge-ed, #preview .bge-box, #preview .bge-tip, #preview .bge-go').length,
                   fs: parseFloat(ia.fontSize), want: parseFloat(ca.fontSize) * s, fam: ia.fontFamily === ca.fontFamily, tip: e.tip.textContent, value: e.input.value, scale: s }; }""")
        assert info['tag'] == ('TEXTAREA' if kind == 'm' else 'INPUT') and info['kind'] == kind, (path, info)
        assert info['inWrap'] and info['inPreview'] == 0, (path, info)                          # le champ est posé hors des .page
        assert abs(info['fs'] - info['want']) < 0.6 and info['fam'], (path, info)               # police et taille de la case × l'échelle de la page
        composed = path.startswith('meta.')                                                     # la ligne du document (référence, date, heure) et le sous-titre (opération, mission) : des cases composées ; un point, une étape, une sous-tâche : chacun sa ligne
        want_tip = 'Entrée : valider · Tab : case suivante · Échap : annuler' if composed else {'t': 'Entrée : valider · Échap : annuler', 'm': 'Ctrl+Entrée : valider · Échap : annuler'}[kind]
        assert info['tip'] == want_tip, (path, info)
        assert info['value'] == fr.evaluate(GET, path), (path, info)                           # le champ montre la valeur de l'état, jamais le texte de la page
        value = 'Saisie %d é' % k
        pg.keyboard.press('Control+A')
        pg.keyboard.type(value)
        pg.keyboard.press('Control+Enter' if kind == 'm' else 'Enter')
        settle(fr)
        value_is(fr, path, value)
        m = re.match(r'phases\.(\d+)\.', path)
        if m:                                                                                  # une case d'une mission : l'éditeur passe à cette mission
            assert fr.evaluate("() => currentPhaseIdx") == int(m.group(1)), path
        assert fr.evaluate(STATE) != before, path
        assert fr.evaluate("() => !!JSON.parse(localStorage.getItem('briefing_state_v2'))") is True
    assert pg.errs == []


@pytest.mark.parametrize('fmt', FMTS)
def test_escape_changes_nothing_and_a_value_left_as_it_was_writes_nothing(browser, fmt):
    pg, fr = open_bg(browser, 1280, 800, fmt)
    before = fr.evaluate(STATE)
    for path, kind in [('sitac.points.1', 'm'), ('meta.docRef', 't')]:
        open_case(fr, case_sel(path, kind))
        pg.keyboard.press('Control+A')
        pg.keyboard.type('à jeter')
        pg.keyboard.press('Escape')
        settle(fr)
        assert fr.evaluate(STATE) == before
    assert fr.evaluate("() => BG_FULL") is False
    open_case(fr, case_sel('meta.operation', 't'))
    pg.keyboard.press('Enter')                                                                 # rien tapé : la valeur est celle d'origine
    settle(fr)
    assert fr.evaluate(STATE) == before
    assert fr.evaluate("() => previewTimer") is None
    assert pg.errs == []


def test_escape_in_the_whole_window_cancels_the_field_first_and_leaves_the_window_the_second_time(browser):
    pg, fr = open_bg(browser, 1920, 1080, 'full', full=True)
    open_case(fr, case_sel('sitac.points.1', 'm'))
    pg.keyboard.press('Escape')
    settle(fr)
    assert fr.evaluate("() => BG_FULL") is True
    fr.evaluate("() => document.body.focus()")
    pg.keyboard.press('Escape')
    attendre(fr, 'BG_FULL === false', 'le second Échap rend l’éditeur')
    assert pg.errs == []


@pytest.mark.parametrize('fmt', FMTS)
def test_a_long_text_keeps_its_lines_enter_is_a_new_line_and_the_field_grows_over_the_page(browser, fmt):
    pg, fr = open_bg(browser, 1280, 800, fmt)
    sel = case_sel('mission.threats.note', 'm')
    open_case(fr, sel)
    h0 = fr.evaluate("() => BGE.ed.box.getBoundingClientRect().height")
    pg.keyboard.press('Control+A')
    pg.keyboard.type('Ligne un')
    pg.keyboard.press('Enter')
    assert fr.evaluate("() => !!BGE.ed") is True                                              # Entrée ne valide pas un texte long
    pg.keyboard.type('Ligne deux')
    pg.keyboard.press('Enter')
    pg.keyboard.type('Ligne trois')
    h1 = fr.evaluate("() => BGE.ed.box.getBoundingClientRect().height")
    assert h1 > h0 + 10                                                                        # le champ grandit avec le texte
    assert fr.evaluate("() => document.querySelectorAll('#preview .bge-ed').length") == 0
    assert fr.evaluate("(p) => (%s)(p)" % GET, 'mission.threats.note') != 'Ligne un\nLigne deux\nLigne trois'      # rien n'est écrit pendant la saisie
    pg.keyboard.press('Control+Enter')
    settle(fr)
    value_is(fr, 'mission.threats.note', 'Ligne un\nLigne deux\nLigne trois')
    lines = fr.evaluate("() => document.querySelector('#preview [data-bgp=\"mission.threats.note\"]').closest('.p-ml').innerText.split('\\n').filter(Boolean)")
    assert len(lines) >= 3                                                                     # les lignes s'impriment
    assert pg.errs == []


@pytest.mark.parametrize('view,w,h,full', VIEWS, ids=VIEW_IDS)
@pytest.mark.parametrize('fmt', FMTS)
def test_tab_goes_through_the_values_of_a_composed_box_then_leaves(browser, fmt, view, w, h, full):
    pg, fr = open_bg(browser, w, h, fmt, full)
    open_case(fr, '#preview .p-sub [data-bgp="meta.operation"]')
    assert fr.evaluate("() => BGE.ed.tip.textContent") == 'Entrée : valider · Tab : case suivante · Échap : annuler'
    pg.keyboard.press('Control+A')
    pg.keyboard.type('OP TAB')
    pg.keyboard.press('Tab')
    attendre(fr, "!!BGE.ed && BGE.ed.path === 'meta.mission' && !!document.activeElement.closest('.bge-ed')", 'la valeur suivante ouverte, le focus dans son champ', lu='BGE.ed && BGE.ed.path')
    assert fr.evaluate("() => BGE.ed.input.selectionStart === 0 && BGE.ed.input.selectionEnd === BGE.ed.input.value.length")        # Tab sélectionne la valeur
    value_is(fr, 'meta.operation', 'OP TAB')                                                    # la première est déjà écrite
    pg.keyboard.type('M TAB')
    pg.keyboard.press('Shift+Tab')
    attendre(fr, "!!BGE.ed && BGE.ed.path === 'meta.operation'", 'Maj+Tab revient à la valeur précédente')
    pg.keyboard.press('Tab')
    attendre(fr, "!!BGE.ed && BGE.ed.path === 'meta.mission'", 'Tab : la valeur suivante')
    pg.keyboard.press('Tab')                                                                   # pas de valeur après la dernière : la saisie se ferme
    settle(fr)
    value_is(fr, 'meta.operation', 'OP TAB')
    value_is(fr, 'meta.mission', 'M TAB')
    assert pg.errs == []


@pytest.mark.parametrize('fmt', FMTS)
def test_a_list_with_a_skipped_empty_line_writes_at_the_right_index(browser, fmt):
    pg, fr = open_bg(browser, 1280, 800, fmt)
    set_state(fr, "() => { state.sitac.points = ['a', '', 'c', '', 'e']; state.mission.objectives = ['', 'o1', '', 'o3']; }")
    rendered = fr.evaluate("() => Array.from(document.querySelectorAll('#preview li[data-bgp^=\"sitac.points.\"]'), li => [li.dataset.bgp, li.textContent])")
    assert rendered == [['sitac.points.0', 'a'], ['sitac.points.2', 'c'], ['sitac.points.4', 'e']], rendered       # l'index réel, pas le rang montré
    open_case(fr, case_sel('sitac.points.4', 'm'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('E modifié')
    pg.keyboard.press('Control+Enter')
    settle(fr)
    assert fr.evaluate("() => state.sitac.points") == ['a', '', 'c', '', 'E modifié']
    value_is(fr, 'sitac.points.4', 'E modifié')
    open_case(fr, case_sel('mission.objectives.3', 'm'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('O3 modifié')
    pg.keyboard.press('Control+Enter')
    settle(fr)
    assert fr.evaluate("() => state.mission.objectives") == ['', 'o1', '', 'O3 modifié']
    assert pg.errs == []


def test_an_empty_step_and_an_empty_subtask_are_skipped_without_shifting_the_next_ones(browser):
    pg, fr = open_bg(browser, 1280, 800, 'full')
    set_state(fr, "() => { const p = state.phases[2]; p.execution = [{ text: 's0', subtasks: ['', 'a1'] }, { text: '', subtasks: [] }, { text: 's2', subtasks: ['b0', '', 'b2'] }]; }")
    paths = fr.evaluate("() => Array.from(document.querySelectorAll('#preview [data-bgp^=\"phases.2.execution.\"]'), e => e.dataset.bgp)")
    assert paths == ['phases.2.execution.0.text', 'phases.2.execution.0.subtasks.1', 'phases.2.execution.2.text', 'phases.2.execution.2.subtasks.0', 'phases.2.execution.2.subtasks.2'], paths
    open_case(fr, case_sel('phases.2.execution.2.subtasks.2', 't'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('B2 modifié')
    pg.keyboard.press('Enter')
    settle(fr)
    assert fr.evaluate("() => state.phases[2].execution.map(s => [s.text, s.subtasks])") == [['s0', ['', 'a1']], ['', []], ['s2', ['b0', '', 'B2 modifié']]]
    assert pg.errs == []


@pytest.mark.parametrize('fmt', FMTS)
def test_a_state_replaced_during_the_typing_writes_nothing(browser, fmt):
    pg, fr = open_bg(browser, 1280, 800, fmt)
    # 1. l'état remplacé (fichier ouvert, exemple, Effacer) : le nouvel état n'est pas touché
    open_case(fr, case_sel('sitac.points.1', 'm'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('Perdu')
    fr.evaluate("() => { state = structuredClone(DEFAULTS); state.sitac.points = ['x', 'y']; state.meta.format = '%s'; }" % fmt)
    pg.keyboard.press('Control+Enter')
    settle(fr)
    assert fr.evaluate("() => state.sitac.points") == ['x', 'y']
    assert 'Perdu' not in fr.evaluate(STATE)
    # 2. la valeur d'origine a changé ailleurs : la saisie est abandonnée, la valeur d'ailleurs reste
    fr.evaluate("() => { state = structuredClone(DEFAULTS); state.sitac.points = ['p0', 'p1']; state.meta.format = '%s'; renderEditorBindings(); renderPreview(); }" % fmt)
    attendre(fr, '!previewTimer')
    open_case(fr, case_sel('sitac.points.1', 'm'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('Perdu aussi')
    fr.evaluate("() => { state.sitac.points[1] = 'changé ailleurs'; }")
    pg.keyboard.press('Control+Enter')
    settle(fr)
    assert fr.evaluate("() => state.sitac.points[1]") == 'changé ailleurs'
    assert fr.evaluate(OVERLAY) == 0
    assert pg.errs == []


def test_a_mission_removed_during_the_typing_writes_nothing_to_another_one(browser):
    pg, fr = open_bg(browser, 1280, 800, 'full')
    titles = fr.evaluate("() => state.phases.map(p => p.title)")
    open_case(fr, case_sel('phases.0.title', 't'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('Perdue')
    fr.evaluate("() => { state.phases.splice(0, 1); }")                                         # la mission visée disparaît : les autres changent de rang
    pg.keyboard.press('Enter')
    settle(fr)
    assert fr.evaluate("() => state.phases.map(p => p.title)") == titles[1:]
    # la mission est retrouvée par l'objet, pas par son rang : elle a changé de rang, la saisie va bien à elle
    open_case(fr, case_sel('phases.1.title', 't'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('Suivie')
    fr.evaluate("() => { state.phases.unshift({ title: 'Nouvelle', objective: '', execution: [], flightPlan: '', threatLevel: 'low', notes: '', images: [], squadron: '', aircraft: '', subgroup: '', guestSquadron: { name: '', subgroup: '', aircraft: '' } }); }")
    pg.keyboard.press('Enter')
    settle(fr)
    assert fr.evaluate("() => state.phases.map(p => p.title)") == ['Nouvelle', titles[1], 'Suivie']
    assert fr.evaluate("() => currentPhaseIdx") == 2
    assert pg.errs == []


@pytest.mark.parametrize('view,w,h,full', VIEWS, ids=VIEW_IDS)
@pytest.mark.parametrize('fmt', FMTS)
def test_an_editor_only_case_leaves_the_whole_window_and_opens_its_section_and_field(browser, fmt, view, w, h, full):
    pg, fr = open_bg(browser, w, h, fmt, full)
    before = fr.evaluate(STATE)
    cases = [('meta.classification', 'meta')]
    for path, sec in cases:
        if full:
            fr.evaluate("() => bgFullSet(true)")
        fr.evaluate("() => document.querySelectorAll('#editor > details.ed-section').forEach(d => { d.open = false; })")
        loc = fr.locator('#preview [data-bgk="ed"][data-bgp="%s"]' % path).first
        loc.scroll_into_view_if_needed()
        loc.click()
        attendre(fr, "BG_FULL === false && document.querySelector('#editor > details.ed-section[data-section=\"%s\"]').open" % sec, 'le plein écran quitté, la section %s ouverte' % sec)
        assert fr.evaluate("() => document.querySelectorAll('.bge-ed').length") == 0
        attendre(fr, "!!document.querySelector('#editor .bge-flash')", 'la case ou la section entourée')
    # le titre d'un bloc ouvre sa section
    if full:
        fr.evaluate("() => bgFullSet(true)")
    fr.evaluate("() => document.querySelectorAll('#editor > details.ed-section').forEach(d => { d.open = false; })")
    sec = 'sitac' if fmt == 'full' else 's-situation'
    loc = fr.locator('#preview .p-subsection[data-bgk="ed"][data-bgz="%s"]' % sec).first
    loc.scroll_into_view_if_needed()
    loc.click()
    attendre(fr, "BG_FULL === false && document.querySelector('#editor > details.ed-section[data-section=\"%s\"]').open" % sec, 'la section du titre ouverte')
    assert fr.evaluate(STATE) == before
    assert pg.errs == []


def test_a_click_on_a_case_of_a_mission_opens_the_editor_on_that_mission(browser):
    pg, fr = open_bg(browser, 1280, 800, 'full')
    assert fr.evaluate("() => currentPhaseIdx") == 0
    loc = fr.locator('#preview [data-bgk="ed"][data-bgp="phases.2.threatLevel"]').first
    loc.scroll_into_view_if_needed()
    loc.click()
    attendre(fr, "currentPhaseIdx === 2 && document.activeElement === document.getElementById('pf-threatLevel').previousElementSibling && document.activeElement.classList.contains('tbm-trigger')",
             'la mission 3 à l’éditeur, le bouton de sa case Niveau de menace focalisé', lu='[currentPhaseIdx, document.activeElement.outerHTML.slice(0, 80)]')
    assert pg.errs == []


def pagination_fixture(fr, fmt):
    """Remplit la page du bloc qui sera allongé jusqu'à la limite, sans la dépasser : un texte plus long fait passer ce bloc à la page « suite » ; rend le chemin du bloc"""
    if fmt == 'full':
        fill = "() => { state.mission.objectives.push('Objectif de remplissage'); }"
        pages = "() => buildPages().length"
        path = 'mission.threats.note'
    else:
        fill = "() => { state.sitac.points.push('Point de remplissage'); }"
        pages = "() => buildSimplePages().length"
        path = 'sitac.metar'
    fr.evaluate("() => { state.mission.threats.note = 'courte'; state.sitac.metar = 'LCRA 221000Z 18002KT'; }")
    n0 = fr.evaluate(pages)
    for _ in range(80):
        fr.evaluate(fill)
        if fr.evaluate(pages) > n0:
            break
    else:
        raise AssertionError('la page ne déborde jamais')
    fr.evaluate("(fmt) => { if (fmt === 'full') state.mission.objectives.pop(); else state.sitac.points.pop(); }", fmt)
    assert fr.evaluate(pages) == n0
    fr.evaluate("() => { renderEditorBindings(); renderPreview(); }")
    attendre(fr, '!previewTimer')
    return path


@pytest.mark.parametrize('view,w,h,full', VIEWS, ids=VIEW_IDS)
@pytest.mark.parametrize('fmt', FMTS)
def test_after_a_typing_that_moves_a_block_to_the_next_page_the_view_follows_the_case(browser, fmt, view, w, h, full):
    pg, fr = open_bg(browser, w, h, fmt, full)
    path = pagination_fixture(fr, fmt)
    page_of = "(p) => Array.from(document.querySelectorAll('#preview .page')).indexOf(document.querySelector('#preview [data-bgp=\"' + p + '\"]').closest('.page'))"
    p0 = fr.evaluate(page_of, path)
    # d'abord une saisie qui ne change rien à la page : rien ne bouge, rien n'est entouré
    open_case(fr, case_sel(path))
    top0 = fr.evaluate("() => document.getElementById('preview-wrap').scrollTop")
    pg.keyboard.press('Control+A')
    pg.keyboard.type('autre')
    pg.keyboard.press('Control+Enter' if path == 'mission.threats.note' else 'Enter')
    settle(fr)
    assert fr.evaluate(page_of, path) == p0
    assert fr.evaluate("() => document.getElementById('preview-wrap').scrollTop") == top0
    assert fr.evaluate("() => document.querySelectorAll('.bge-box.follow').length") == 0
    # puis un texte long : le bloc passe à la page suivante, la vue le suit, il est entouré 1,6 s
    open_case(fr, case_sel(path))
    long_text = '\n'.join('Ligne %d : texte assez long pour remplir la page' % i for i in range(1, 9)) if path == 'mission.threats.note' else ' '.join(['METAR très long'] * 40)
    fr.locator('.bge-ed textarea, .bge-ed input').fill(long_text)
    pg.keyboard.press('Control+Enter' if path == 'mission.threats.note' else 'Enter')
    settle(fr)
    assert fr.evaluate(page_of, path) == p0 + 1, 'le bloc est passé à la page suivante'
    attendre(fr, "document.querySelectorAll('.bge-box.follow').length === 1", 'la case entourée')
    vis = fr.evaluate("""(p) => { const w = document.getElementById('preview-wrap'), r = document.querySelector('#preview [data-bgp="' + p + '"]').getBoundingClientRect(), wr = w.getBoundingClientRect();
      return { top: r.top >= wr.top - 1, bottom: r.top < wr.bottom, mid: Math.abs((r.top + r.height / 2) - (wr.top + wr.height / 2)) < wr.height / 2 }; }""", path)
    assert vis['top'] and vis['bottom'] and vis['mid'], vis                                    # la case est en vue
    attendre(fr, "document.querySelectorAll('.bge-box.follow').length === 0", "l'entourage retiré après 1,6 s", delai=5000)
    assert pg.errs == []


COVER_PAGE = "() => document.querySelector('#preview .page .p-section').textContent"


def test_the_cover_banner_prints_the_title_in_capitals_alone_and_keeps_the_operation_when_empty(browser):
    pg, fr = open_bg(browser, 1280, 800, 'full')
    set_state(fr, "() => { state.cover.title = ''; }")
    empty = fr.evaluate("() => document.querySelector('#preview .page .p-section').outerHTML")
    assert 'data-bgp="meta.operation"' in empty and 'cover.title' not in empty
    assert re.sub(r'<[^>]+>', '', empty).strip() == fr.evaluate("() => t('simple.hdr.operation') + ' ' + state.meta.operation")
    set_state(fr, "() => { state.cover.title = '  Bouclier de Chypre  '; }")
    filled = fr.evaluate("() => { const e = document.querySelector('#preview .page .p-section'); return { text: e.textContent, path: e.dataset.bgp, kind: e.dataset.bgk, kids: e.children.length }; }")
    assert filled == {'text': 'BOUCLIER DE CHYPRE', 'path': 'cover.title', 'kind': 't', 'kids': 0}      # trim, capitales, seul
    open_case(fr, '#preview .page .p-section[data-bgp="cover.title"]')
    assert fr.evaluate("() => BGE.ed.input.value") == '  Bouclier de Chypre  '                  # le champ montre la valeur de l'état
    pg.keyboard.press('Escape')
    settle(fr)
    others = fr.evaluate("() => Array.from(document.querySelectorAll('#preview .page'), p => p.querySelector('.p-section').textContent).slice(1)")
    set_state(fr, "() => { state.cover.title = ''; }")
    assert fr.evaluate("() => Array.from(document.querySelectorAll('#preview .page'), p => p.querySelector('.p-section').textContent).slice(1)") == others     # aucune autre page ne change
    fr.evaluate("(f) => setFormat(f)", 'simple')
    attendre(fr, '!previewTimer')
    set_state(fr, "() => { state.cover.title = 'Titre invisible'; }")
    assert 'TITRE INVISIBLE' not in fr.evaluate("() => document.getElementById('preview').textContent").upper()          # le brief rapide n'imprime pas le titre
    assert pg.errs == []


def unmarked_equal(fr):
    """Le HTML de l'aperçu, sans les attributs data-bg* (et sans les <span> que les repères ajoutent), est celui d'un rendu sans aucun repère"""
    return fr.evaluate("""() => {
      const strip = h => { h = h.replace(/<span( data-bg[a-z]+="[^"]*")+>(.*?)<\\/span>/gs, '$2').replace(/<span class="p-imglab">[^<]*<\\/span>/g, ''); return h.replace(/ data-bg[a-z]+="[^"]*"/g, ''); };       /* le libellé en vrai nœud d'un cadre dont le titre se saisit sur place est ôté comme le fait bgStripMarks */
      const marked = strip(document.getElementById('preview').innerHTML);
      const mk = bgMk, sp = bgSpan;
      let plain;
      try { bgMk = () => ''; bgSpan = (p, k, inner) => inner; renderPreview(); plain = document.getElementById('preview').innerHTML; }
      finally { bgMk = mk; bgSpan = sp; renderPreview(); }
      const spans = Array.from(document.querySelectorAll('#preview span[data-bgk]:not([class]):not([style])')).filter(s => s.attributes.length !== 3 && s.attributes.length !== 2);
      return { same: marked === plain, n: marked.length, plain: plain.length, badSpans: spans.length, marks: document.querySelectorAll('#preview [data-bgk]').length };
    }""")


@pytest.mark.parametrize('fmt', FMTS)
def test_the_preview_html_without_the_marks_is_that_of_a_render_without_marks(browser, fmt):
    pg, fr = open_bg(browser, 1280, 800, fmt)
    set_state(fr, "() => { state.cover.title = ''; }")
    r = unmarked_equal(fr)
    assert r['same'] and r['marks'] > 20 and r['badSpans'] == 0, r
    # l'exemple complété : toutes les pages du brief complet
    set_state(fr, "() => { state.mission.targets = [{ num: '1', nature: 'SAM', position: 'N35', remark: 'r' }]; state.roster = { groups: [{ missionKey: getMissionGroups()[0] ? getMissionGroups()[0].key : '', pilots: [{ name: 'A', callsign: 'a1' }, { name: '', callsign: '' }, { name: 'B', callsign: 'b2' }] }] }; state.photos = [{ title: 'p', img: '', caption: 'c' }]; }")
    r = unmarked_equal(fr)
    assert r['same'] and r['badSpans'] == 0, r
    assert pg.errs == []


def test_the_marks_carry_a_real_index_a_nature_and_a_section_and_every_text_resolves_in_the_state(browser):
    pg, fr = open_bg(browser, 1280, 800, 'full')
    for fmt in FMTS:
        fr.evaluate("(f) => setFormat(f)", fmt)
        attendre(fr, '!previewTimer')
        r = fr.evaluate("""() => {
          const out = { t: 0, m: 0, ed: 0, bad: [], noz: [] };
          document.querySelectorAll('#preview [data-bgk]').forEach(e => {
            const k = e.dataset.bgk, p = e.dataset.bgp;
            out[k] = (out[k] || 0) + 1;
            if (k !== 't' && k !== 'm' && k !== 'ed') out.bad.push(['kind', k]);
            if (k === 'ed' && !e.dataset.bgz) out.noz.push(p);
            if (k !== 'ed') {
              const r = bgeResolve(p);
              if (!r || !e.dataset.bgz || !document.querySelector('#editor > details.ed-section[data-section="' + e.dataset.bgz + '"]')) out.bad.push([k, p, !!r, e.dataset.bgz]);
            } else if (e.dataset.bgz && !document.querySelector('#editor > details.ed-section[data-section="' + e.dataset.bgz + '"]')) out.bad.push(['ed', p, e.dataset.bgz]);
          });
          return out; }""")
        assert r['bad'] == [] and r['noz'] == [] and r['t'] > 0 and r['m'] > 0 and r['ed'] > 0, (fmt, r)
    assert pg.errs == []


@pytest.mark.parametrize('fmt', FMTS)
def test_nothing_is_added_to_the_preview_while_hovering_typing_or_cancelling(browser, fmt):
    pg, fr = open_bg(browser, 1280, 800, fmt)
    ref = fr.evaluate(PREVIEW)
    loc = fr.locator(case_sel('sitac.points.1', 'm')).first
    loc.scroll_into_view_if_needed()
    loc.hover()
    attendre(fr, 'document.querySelectorAll(".bge-box .bge-pen").length === 1', 'le contour et le ✎ du survol posés')
    assert fr.evaluate(PREVIEW) == ref
    assert fr.evaluate("() => document.querySelector('.bge-box').parentElement.id") == 'preview-wrap'
    pg.mouse.move(2, 2)
    attendre(fr, 'document.querySelectorAll(".bge-box").length === 0', 'le survol retiré')
    open_case(fr, case_sel('sitac.points.1', 'm'))
    assert fr.evaluate(PREVIEW) == ref
    pg.keyboard.press('Control+A')
    pg.keyboard.type('Une frappe')
    assert fr.evaluate(PREVIEW) == ref                                                          # rien ne se redessine pendant la saisie
    assert fr.evaluate("() => document.querySelectorAll('#preview .bge-ed, #preview .bge-box, #preview .bge-tip').length") == 0
    pg.keyboard.press('Escape')
    settle(fr)
    assert fr.evaluate(PREVIEW) == ref
    assert pg.errs == []


def test_hovering_a_case_the_editor_alone_changes_says_so_and_a_text_gets_its_pen(browser):
    pg, fr = open_bg(browser, 1280, 800, 'full')
    loc = fr.locator('#preview [data-bgk="ed"][data-bgp="meta.classification"]').first
    loc.scroll_into_view_if_needed()
    loc.hover()
    attendre(fr, 'document.querySelectorAll(".bge-tip").length === 1', "l'infobulle d'une case de l'éditeur")
    assert fr.evaluate("() => document.querySelector('.bge-tip').textContent") == 'Se change dans l’éditeur — un clic l’y ouvre'
    assert fr.evaluate("() => document.querySelectorAll('.bge-pen').length") == 0
    assert fr.evaluate("() => getComputedStyle(document.querySelector('#preview [data-bgk=\"ed\"]')).cursor") == 'pointer'
    assert fr.evaluate("() => getComputedStyle(document.querySelector('#preview [data-bgk=\"t\"]')).cursor") == 'text'
    assert pg.errs == []


def test_one_click_commits_the_open_box_and_opens_the_next_one(browser):
    pg, fr = open_bg(browser, 1280, 800, 'full')
    open_case(fr, case_sel('mission.threats.tanks', 't'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('T-72')
    fr.locator(case_sel('mission.threats.apc', 't')).first.click()
    attendre(fr, "!!BGE.ed && BGE.ed.path === 'mission.threats.apc' && !!document.activeElement.closest('.bge-ed')", 'la case suivante ouverte du même clic', lu='BGE.ed && BGE.ed.path')
    value_is(fr, 'mission.threats.tanks', 'T-72')
    assert fr.evaluate("() => BGE.ed.input.value") == fr.evaluate("() => state.mission.threats.apc")
    pg.keyboard.press('Escape')
    settle(fr)
    assert pg.errs == []


def test_a_click_elsewhere_commits_and_a_redraw_from_elsewhere_commits_first(browser):
    pg, fr = open_bg(browser, 1280, 800, 'full')
    open_case(fr, case_sel('mission.threats.sam', 't'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('SA-6')
    pg.mouse.click(5, 300)                                                                      # le fond de la page de l'outil, hors de l'aperçu
    settle(fr)
    value_is(fr, 'mission.threats.sam', 'SA-6')
    for what, js in [('langue', "() => setLang('en')"), ('format', "() => setFormat('simple')"), ('plein écran', "() => bgFullSet(true)")]:
        open_case(fr, case_sel('mission.threats.tanks', 't'))
        v = 'T-%s' % what
        pg.keyboard.press('Control+A')
        pg.keyboard.type(v)
        fr.evaluate(js)
        attendre(fr, '!BGE.ed', 'la saisie validée avant le redessin (%s)' % what)
        assert fr.evaluate("() => state.mission.threats.tanks") == v
        assert fr.evaluate("() => document.querySelectorAll('.bge-ed, .bge-tip').length") == 0                # (le contour du survol peut revenir sous la souris)
    assert pg.errs == []


def test_the_typed_value_is_stored_and_survives_a_reload(browser):
    pg, fr = open_bg(browser, 1280, 800, 'full', shell=True)
    open_case(fr, case_sel('meta.docRef', 't'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('REF-RELOAD')
    pg.keyboard.press('Enter')
    settle(fr)
    attendre(fr, "JSON.parse(localStorage.getItem('briefing_state_v2')).meta.docRef === 'REF-RELOAD'", 'la valeur écrite au stockage')
    banc_stockage.reopen(pg, lambda p: p.wait_for_function("(t) => { const f = document.getElementById('iframe-' + t); return !!f && !!f.contentDocument && !!f.contentDocument.querySelector('.ui-vsplit'); }", arg='bg', timeout=90000), gone=(), outil='bg')
    fr = attendre_outil(pg, 'bg', delai=60000)
    attendre(fr, "state.meta.docRef === 'REF-RELOAD' && document.querySelector('#preview .p-footer span span, #preview .p-footer span').textContent.indexOf('REF-RELOAD') >= 0", 'la valeur après le rechargement')
    assert pg.errs == []


@pytest.mark.parametrize('fmt', FMTS)
def test_on_a_phone_nothing_is_written_in_place_and_edit_opens_the_tab_the_section_and_the_field(browser, fmt):
    pg, fr = open_bg(browser, 412, 915, fmt, touch=True)
    assert fr.evaluate("() => BGE_TABS.matches")
    before = fr.evaluate(STATE)
    sec = 'sitac' if fmt == 'full' else 's-situation'
    fr.locator(case_sel('sitac.points.1', 'm')).first.tap()
    attendre(fr, "!!document.querySelector('.bge-go')", 'le bouton paru')
    assert fr.evaluate("() => document.querySelectorAll('.bge-ed').length") == 0 and fr.evaluate("() => !BGE.ed")          # rien ne s'écrit sur place
    btn = fr.evaluate("""() => { const b = document.querySelector('.bge-go'), r = b.getBoundingClientRect(), z = document.querySelector('#preview [data-bgp="sitac.points.1"]').closest('ul').getBoundingClientRect();
      return { text: b.textContent, h: r.height, below: r.top >= z.bottom - 1, framed: document.querySelectorAll('.bge-box.on').length }; }""")
    assert btn['text'] == '✎ Modifier ' + ('SITAC' if fmt == 'full' else fr.evaluate("(s) => bgeSecName(s)", sec)) and btn['h'] >= 44 and btn['below'] and btn['framed'] == 1, btn
    assert fr.evaluate(STATE) == before
    fr.locator('.bge-go').tap()
    tab = fr.evaluate("(a) => BG_TABS[a[0]].filter(x => x[1].indexOf(a[1]) >= 0)[0][0]", [fmt, sec])
    attendre(fr, "document.body.dataset.activeTab === arg[0] && Array.from(document.querySelectorAll('#editor [data-list=\"sitac.points\"]')).some(c => { const f = c.children[1] && c.children[1].querySelector('textarea'); return f === document.activeElement && f.getClientRects().length > 0; })",
             "l'onglet de la section, la section ouverte et le champ de la ligne visible et focalisé", lu='[document.body.dataset.activeTab, document.activeElement.outerHTML.slice(0, 80)]', arg=[tab])
    assert fr.evaluate("(s) => document.querySelector('#editor > details.ed-section[data-section=\"' + s + '\"]').open", sec)
    assert fr.evaluate(OVERLAY) == 0
    assert fr.evaluate(STATE) == before
    # règle 10 : un second toucher, ailleurs que sur une case, retire la marque et le bouton
    fr.evaluate("() => setActiveTab('preview')")
    attendre(fr, "document.body.dataset.activeTab === 'preview' && document.getElementById('preview-wrap').clientWidth > 0", "l'aperçu revenu")
    fr.locator(case_sel('sitac.points.1', 'm')).first.tap()
    attendre(fr, "!!document.querySelector('.bge-go') && document.querySelectorAll('.bge-box.on').length === 1", 'la marque et le bouton')
    foot = fr.locator('#preview .p-footer').first
    foot.scroll_into_view_if_needed()
    box = foot.bounding_box()
    pg.touchscreen.tap(box['x'] + 3, box['y'] + 1)
    attendre(fr, "!document.querySelector('.bge-go') && document.querySelectorAll('.bge-box.on').length === 0", 'la marque et le bouton retirés')
    assert fr.evaluate(STATE) == before
    assert pg.errs == []


TOUCH_ON = {'enabled': True, 'maxTouchPoints': 5}
FIELD = "(a) => { const f = bgeField(a.p, a.z); return !!f && document.activeElement === f && !!f.closest('#editor'); }"


@pytest.mark.parametrize('path,kind', [('meta.docRef', 't'), ('sitac.points.1', 'm'), ('mission.objectives.2', 'm'), ('meta.operation', 't')])
@pytest.mark.parametrize('fmt', FMTS)
def test_side_by_side_on_a_touch_screen_a_tap_on_a_text_opens_the_editor_field_and_nothing_in_the_preview(browser, fmt, path, kind):
    """Côte à côte, au doigt (1 280 × 800) : un appui sur un texte de l'aperçu n'ouvre rien sur place (BGE.ed nul, aucun calque) et met le focus sur le champ de l'éditeur de même chemin, sa section ouverte"""
    pg, fr = open_bg(browser, 1280, 800, fmt, touch=True)
    assert not fr.evaluate("() => BGE_TABS.matches") and not fr.evaluate("() => uiFinePointer()")
    fr.evaluate("() => document.querySelectorAll('#editor > details.ed-section').forEach(d => { d.open = false; })")
    before = fr.evaluate(STATE)
    loc = fr.locator(case_sel(path, kind)).first
    loc.scroll_into_view_if_needed()
    z = loc.get_attribute('data-bgz')
    loc.tap()
    attendre(fr, '(%s)({ p: arg[0], z: arg[1] })' % FIELD, "le champ de l'éditeur de même chemin focalisé", lu='[document.activeElement.tagName, document.activeElement.id]', arg=[path, z])
    assert fr.evaluate("(s) => document.querySelector('#editor > details.ed-section[data-section=\"' + s + '\"]').open", z)
    assert fr.evaluate("() => BGE.ed === null && BGE.mark === null") and fr.evaluate(OVERLAY) == 0
    assert fr.evaluate(STATE) == before
    assert pg.errs == []


def test_on_a_touch_screen_every_text_of_the_preview_has_its_editor_field_by_its_path(browser):
    """Pour chaque texte court ou long de l'aperçu (brief complet et rapide), bgeGo ouvre la section et focalise le champ de même chemin"""
    pg, fr = open_bg(browser, 1280, 800, 'full', touch=True)
    for fmt in FMTS:
        fr.evaluate("(f) => setFormat(f)", fmt)
        attendre(fr, '!previewTimer')
        r = fr.evaluate("""() => {
          const out = { n: 0, bad: [] };
          document.querySelectorAll('#preview [data-bgk="t"], #preview [data-bgk="m"]').forEach(a => {
            out.n++;
            bgeGo(a);
            const e = document.activeElement, f = bgeField(a.dataset.bgp, a.dataset.bgz);
            if (!f || e !== f || !e.closest('#editor')) out.bad.push([a.dataset.bgp, a.dataset.bgz, !!f, e.tagName]);
          });
          return out; }""")
        assert r['n'] > 20 and r['bad'] == [], (fmt, r)
    assert pg.errs == []


def test_when_the_pointer_criterion_stops_matching_an_open_text_is_committed_and_its_layer_removed(browser):
    """Une saisie sur place ouverte (souris) quand le critère cesse de correspondre : la frappe est écrite, le calque retiré, le survol effacé ; au doigt, un appui ouvre l'éditeur"""
    pg, fr = open_bg(browser, 1280, 800, 'full')
    assert fr.evaluate("() => uiFinePointer()")
    sel = case_sel('meta.docRef', 't')
    open_case(fr, sel)
    pg.keyboard.press('Control+A')
    pg.keyboard.type('REF-77')
    cdp = pg.context.new_cdp_session(pg)
    cdp.send('Emulation.setTouchEmulationEnabled', TOUCH_ON)
    attendre(fr, '!uiFinePointer() && !BGE.ed', 'le critère perdu, la saisie fermée', lu='[uiFinePointer(), !!BGE.ed]')
    settle(fr)
    assert fr.evaluate(OVERLAY) == 0
    value_is(fr, 'meta.docRef', 'REF-77')
    fr.locator(sel).first.click()
    attendre(fr, "!!document.activeElement.closest('#editor') && document.activeElement === bgeField('meta.docRef', document.querySelector('#preview [data-bgp=\"meta.docRef\"]').dataset.bgz)", "au doigt, le champ de l'éditeur", lu='document.activeElement.id')
    assert fr.evaluate("() => BGE.ed === null") and fr.evaluate(OVERLAY) == 0
    box = fr.locator(case_sel('meta.operation', 't')).first.bounding_box()
    pg.mouse.move(box['x'] + 2, box['y'] + 2)
    pg.mouse.move(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
    attendre_images(fr, 4)
    assert fr.evaluate(OVERLAY) == 0                                                           # pas de survol sans le critère
    assert pg.errs == []


@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_the_five_keys_and_the_field_manual_paragraph_are_the_words_of_the_brief(browser, lang):
    KEYS = {
        'bg.edit.tip': ('Entrée : valider · Échap : annuler', 'Enter: confirm · Esc: cancel'),
        'bg.edit.tipm': ('Ctrl+Entrée : valider · Échap : annuler', 'Ctrl+Enter: confirm · Esc: cancel'),
        'bg.edit.tipc': ('Entrée : valider · Tab : case suivante · Échap : annuler', 'Enter: confirm · Tab: next box · Esc: cancel'),
        'bg.edit.go': ('✎ Modifier {bloc}', '✎ Edit {block}'),
        'bg.edit.ed': ('Se change dans l’éditeur — un clic l’y ouvre', 'Changed in the editor — a click opens it there'),
    }
    i = 0 if lang == 'fr' else 1
    pg, fr = open_bg(browser, 1280, 800, 'full', lang=lang)
    for k, v in KEYS.items():
        assert fr.evaluate("(k) => I18N['%s'][k]" % lang, k) == v[i], k
        assert fr.evaluate("(k) => t(k)", k) == v[i], k
    fm = (ROOT / 'dist' / 'dcs_field_manual.html').read_text(encoding='utf-8')
    head = {'fr': 'Saisir sur les pages', 'en': 'Typing on the pages'}[lang]
    para = {
        'fr': 'Un clic sur un texte de l’aperçu — la ligne du document, la date, l’heure, un titre, le récit, un point de la SITAC, un objectif, une étape de mission, une menace, une ligne d’un tableau (cible, terrain, fréquence, pilote, canal, vol), le titre ou la légende d’une image — l’ouvre sur place, aussi en plein écran. '
              'À côté d’un texte, dans la même ligne ou le même bloc, le clic ouvre la valeur la plus proche. Une valeur encore vide est proposée sur la page au passage de la souris (<strong>+ Opération</strong>, <strong>+ Situation</strong>…) ; ces étiquettes ne s’impriment pas. '
              'Entrée valide un texte court, Ctrl+Entrée un texte long, Échap annule, Tab passe à la valeur suivante d’une même ligne, et l’éditeur suit. Les images, les choix (modulation, ATC, poste radio), un canal relié au plan radio et les valeurs calculées '
              's’ouvrent dans l’éditeur, sur leur section ; on ajoute, retire ou déplace une ligne par le titre de son bloc. Le titre de l’opération, rempli, remplace le code dans le bandeau de la couverture. '
              'La saisie sur place demande une souris ou un pavé tactile : sur un écran tactile, toucher un texte de l’aperçu l’ouvre dans l’éditeur. '
              'Au téléphone, on touche un bloc, puis <strong>Modifier</strong>.' + ' En plein écran au téléphone, la page s’ouvre à une taille lisible : faites-la glisser, zoomez à deux doigts ou par la barre du bas.',
        'en': 'A click on a text of the preview — the document line, the date, the time, a title, the narrative, a SITAC point, an objective, a mission step, a threat, a table line (target, airfield, frequency, pilot, channel, flight), the title or caption of an image — opens it right there, also on the whole window. '
              'Beside a text, in the same line or the same block, the click opens the nearest value. A value still empty is offered on the page while the mouse is over it (<strong>+ Operation</strong>, <strong>+ Situation</strong>…); these labels are never printed. '
              'Enter confirms a short text, Ctrl+Enter a long one, Esc cancels, Tab moves to the next value of the same line, and the editor follows. Images, choices (modulation, ATC, radio set), a channel linked to the radio plan and computed values open in the editor, '
              'at their section; a line is added, removed or moved through the title of its block. The operation title, when filled in, replaces the code in the cover banner. '
              'Typing in place needs a mouse or a trackpad: on a touch screen, touching a text of the preview opens it in the editor. '
              'On a phone, touch a block, then <strong>Edit</strong>. In full screen on a phone, the page opens at a readable size: drag it, zoom with two fingers or with the bar at the bottom.'}[lang]
    para = para.replace(' ;', '\u202f;').replace(' :', '\u202f:') if lang == 'fr' else para          # le constructeur du manuel met une fine insécable avant « ; » et « : » (comme partout dans son texte français)
    h = '<h4 class="lang-block" data-lang="%s">%s</h4>' % (lang, head)
    p = '<div class="lang-block" data-lang="%s"><p>%s</p></div>' % (lang, para)
    assert fm.count(h) == 1 and fm.count(p) == 1
    assert fm.index(p) > fm.index(h) and fm.index(h) > fm.index('<h4 class="lang-block" data-lang="%s">%s</h4>' % (lang, {'fr': 'Vers le kneeboard', 'en': 'To the kneeboard'}[lang]))
    assert pg.errs == []


def test_the_exports_carry_no_mark_and_the_page_png_is_the_same_whatever_is_typed_in_the_marks(browser):
    """Le clone d'une page pour l'export PNG ou le kneeboard ne porte ni repère ni <span> de saisie : son HTML est celui d'un rendu sans repères"""
    pg, fr = open_bg(browser, 1280, 800, 'full')
    set_state(fr, "() => { state.cover.title = ''; }")
    r = fr.evaluate("""() => {
      const pages = Array.from(document.querySelectorAll('#preview .page'));
      const clones = pages.map(p => { const c = p.cloneNode(true); bgStripMarks(c); return c.innerHTML; });
      const mk = bgMk, sp = bgSpan;
      let plain;
      try { bgMk = () => ''; bgSpan = (p, k, inner) => inner; renderPreview(); plain = Array.from(document.querySelectorAll('#preview .page'), p => p.innerHTML); }
      finally { bgMk = mk; bgSpan = sp; renderPreview(); }
      return { n: pages.length, same: clones.every((h, i) => h === plain[i]), marks: clones.filter(h => /data-bg/.test(h)).length }; }""")
    assert r['n'] >= 5 and r['same'] and r['marks'] == 0, r
    assert pg.errs == []


def test_a_value_printed_as_a_dash_opens_in_place_and_writes_the_state(browser):
    """Une valeur vide que la page imprime « — » (ou un texte de remplacement) a sa case : le champ s'ouvre vide, et la saisie écrit dans l'état"""
    pg, fr = open_bg(browser, 1280, 800, 'full')
    paths = [('mission.threats.tanks', 't'), ('mission.threats.sam', 't'), ('sitac.metar', 't'), ('sitac.date', 't'), ('phases.1.objective', 'm'), ('phases.1.flightPlan', 't'), ('phases.1.title', 't')]
    set_state(fr, "() => { state.mission.threats.tanks = ''; state.mission.threats.sam = ''; state.sitac.metar = ''; state.sitac.date = ''; const p = state.phases[1]; p.objective = ''; p.flightPlan = ''; p.title = ''; }")
    for k, (path, kind) in enumerate(paths):
        sel = case_sel(path, kind)
        assert fr.locator(sel).count() >= 1, path
        assert fr.evaluate("(s) => Array.from(document.querySelectorAll(s)).every(e => /—/.test(e.textContent))", sel), path     # la page imprime bien un tiret ou son texte de remplacement, jamais une case vide
        open_case(fr, sel)
        assert fr.evaluate("() => BGE.ed.input.value") == '', path                                 # le champ s'ouvre vide, jamais sur le tiret
        value = 'Rempli %d' % k
        pg.keyboard.type(value)
        pg.keyboard.press('Control+Enter' if kind == 'm' else 'Enter')
        settle(fr)
        value_is(fr, path, value)
    # une valeur vide laissée vide n'écrit rien
    set_state(fr, "() => { state.mission.threats.apc = ''; }")
    before = fr.evaluate(STATE)
    open_case(fr, case_sel('mission.threats.apc', 't'))
    pg.keyboard.press('Enter')
    settle(fr)
    assert fr.evaluate(STATE) == before
    assert pg.errs == []


def test_a_value_the_quick_brief_does_not_print_has_no_case(browser):
    pg, fr = open_bg(browser, 1280, 800, 'simple')
    set_state(fr, "() => { state.mission.threats.tanks = ''; state.mission.threats.sam = ''; }")
    assert fr.locator(case_sel('mission.threats.tanks')).count() == 0 and fr.locator(case_sel('mission.threats.sam')).count() == 0
    assert pg.errs == []


# ---------------------------------------------------------------------------------------------------------------------------------------------------
# addendum 2 : la validation ne détruit pas le champ de l'éditeur actif ; MP_FLUSH, pagehide, beforeprint ; Tab d'une même ligne ; retour à la ligne ; l'étape par son objet


def open_section(fr, sec):
    fr.evaluate("(s) => { const d = document.querySelector('#editor > details.ed-section[data-section=\"' + s + '\"]'); if (d) d.open = true; }", sec)
    attendre(fr, "document.querySelector('#editor > details.ed-section[data-section=\"' + arg + '\"]').open", 'la section %s ouverte' % sec, arg=sec)


@pytest.mark.parametrize('first,target', [
    ('sitac.points.1', '#pf-title'),                                                 # un point de la SITAC, puis le titre d'une mission de l'éditeur
    ('mission.objectives.2', '#phase-exec-list .ed-list-item input'),                 # un objectif, puis une étape de mission de l'éditeur
    ('mission.threats.sam', '[data-list="sitac.points"] textarea'),                    # une menace, puis une ligne de liste de l'éditeur
])
def test_a_click_in_the_editor_right_after_an_in_place_entry_keeps_the_field_and_the_typing(browser, first, target):
    pg, fr = open_bg(browser, 1280, 800, 'full')
    open_section(fr, 'phases')
    open_section(fr, 'sitac')
    kind = 'm' if first.startswith(('sitac.points', 'mission.objectives')) else 't'
    open_case(fr, case_sel(first, kind))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('XX')
    fld = fr.locator(target + ':visible').first
    fld.scroll_into_view_if_needed()
    fld.evaluate("(e) => { window.__fld = e; }")
    fld.click()                                                                                 # un vrai clic : la saisie sur place se valide au focusout
    attendre(fr, "!BGE.ed && document.activeElement === window.__fld", 'la saisie validée et le focus dans le champ cliqué', lu='[!!BGE.ed, document.activeElement.tagName + "#" + document.activeElement.id]')
    assert fr.evaluate("() => document.activeElement === window.__fld && window.__fld.isConnected")        # le champ n'a pas été recréé
    pg.keyboard.press('Control+A')
    pg.keyboard.type('ZZ')
    value_is(fr, first, 'XX')                                                                   # la valeur sur place est écrite, et l'éditeur la montre
    pf = fr.evaluate("() => ({ title: state.phases[currentPhaseIdx].title, step0: (state.phases[currentPhaseIdx].execution[0] || {}).text, p0: state.sitac.points[0], focus: document.activeElement === window.__fld })")
    if target == '#pf-title':
        assert pf['title'] == 'ZZ'
    elif target.startswith('#phase-exec-list'):
        assert pf['step0'] == 'ZZ'
    else:
        assert pf['p0'] == 'ZZ'
    assert pf['focus'] and fr.evaluate("() => document.activeElement === window.__fld")         # et la frappe est allée dans le champ cliqué
    assert pg.errs == []


def test_the_value_goes_into_the_editor_field_without_recreating_it_and_the_roster_follows_a_subgroup(browser):
    pg, fr = open_bg(browser, 1280, 800, 'full')
    open_section(fr, 'sitac')
    fr.evaluate("""() => { window.__marks = Array.from(document.querySelectorAll('#editor [data-bind], #editor [data-list] textarea, #editor #phase-editor input, #editor #phase-editor textarea')); window.__n = window.__marks.length; }""")
    open_case(fr, case_sel('sitac.points.1', 'm'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('Sans recréer')
    pg.keyboard.press('Control+Enter')
    settle(fr)
    value_is(fr, 'sitac.points.1', 'Sans recréer')
    assert fr.evaluate("() => window.__marks.every(e => e.isConnected)")                         # aucun champ de l'éditeur n'est recréé par la validation
    assert fr.evaluate("() => document.querySelector('#editor > details.ed-section[data-section=\"sitac\"] .bge-flash') !== null")        # l'éditeur suit : le champ est entouré
    # le sous-groupe d'une mission : l'effectif de l'éditeur le suit, et le champ du sous-groupe n'est pas recréé
    open_section(fr, 'phases')
    fr.evaluate("() => { window.__rr = 0; const o = renderRoster; renderRoster = function () { window.__rr++; return o.apply(this, arguments); }; }")        # l'éditeur redessine l'effectif quand le sous-groupe change
    open_case(fr, case_sel('phases.2.subgroup', 't'))
    fr.evaluate("() => { window.__sg = document.getElementById('pf-subgroup'); }")
    pg.keyboard.press('Control+A')
    pg.keyboard.type('ZULU')
    pg.keyboard.press('Enter')
    settle(fr)
    value_is(fr, 'phases.2.subgroup', 'ZULU')
    assert fr.evaluate("() => document.getElementById('pf-subgroup') === window.__sg")
    assert fr.evaluate("() => window.__rr") == 1
    assert pg.errs == []


@pytest.mark.parametrize('evt', ['flush', 'pagehide', 'beforeprint'])
def test_an_open_typing_is_validated_by_the_flush_the_page_hide_and_the_print(browser, evt):
    pg, fr = open_bg(browser, 1280, 800, 'full')
    open_case(fr, case_sel('meta.docRef', 't'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('REF-' + evt.upper())
    assert fr.evaluate("() => JSON.parse(localStorage.getItem('briefing_state_v2')).meta.docRef") != 'REF-' + evt.upper()
    fr.evaluate({'flush': "() => window.MP_FLUSH()", 'pagehide': "() => window.dispatchEvent(new Event('pagehide'))", 'beforeprint': "() => window.dispatchEvent(new Event('beforeprint'))"}[evt])
    assert fr.evaluate("() => !BGE.ed")
    assert fr.evaluate("() => state.meta.docRef") == 'REF-' + evt.upper()
    if evt == 'beforeprint':                                                                    # la page imprimée porte la nouvelle valeur
        assert 'REF-BEFOREPRINT' in fr.evaluate("() => document.getElementById('preview').textContent")
    else:
        assert fr.evaluate("() => JSON.parse(localStorage.getItem('briefing_state_v2')).meta.docRef") == 'REF-' + evt.upper()
    assert fr.evaluate(OVERLAY) == 0
    assert pg.errs == []


@pytest.mark.parametrize('fmt', FMTS)
def test_tab_stays_on_its_own_line_a_subtask_a_step_and_a_point_are_each_a_line(browser, fmt):
    pg, fr = open_bg(browser, 1280, 800, fmt)
    if fmt == 'full':
        set_state(fr, "() => { state.phases[2].execution = [{ text: 's0', subtasks: ['a0', 'a1', 'a2'] }, { text: 's1', subtasks: [] }]; }")
        cases = [('phases.2.execution.0.subtasks.0', 't'), ('phases.2.execution.1.text', 't'), ('sitac.points.1', 'm')]
    else:
        cases = [('sitac.points.1', 'm'), ('mission.objectives.1', 'm')]
    for path, kind in cases:
        open_case(fr, case_sel(path, kind))
        info = fr.evaluate("() => ({ cell: BGE.ed.cell.length, tip: BGE.ed.tip.textContent })")
        assert info['cell'] == 0 and 'Tab' not in info['tip'], (path, info)
        if kind == 't':
            pg.keyboard.press('Tab')
            settle(fr)                                                                          # Tab quitte le champ, ne passe pas à la ligne suivante
            assert fr.evaluate("() => !BGE.ed")
        else:
            pg.keyboard.press('Escape')
            settle(fr)
    # la case composée existe toujours : le sous-titre
    open_case(fr, '#preview .p-sub [data-bgp="meta.operation"]')
    assert fr.evaluate("() => BGE.ed.cell.length") == 2
    pg.keyboard.press('Escape')
    settle(fr)
    assert pg.errs == []


@pytest.mark.parametrize('orig', ['WP1\nWP2', 'WP1\r\nWP2'])
def test_a_value_with_a_line_break_opens_as_a_long_text_and_leaving_it_untouched_writes_nothing(browser, orig):
    pg, fr = open_bg(browser, 1280, 800, 'full')
    set_state(fr, "(v) => { state.phases[2].flightPlan = v; }", orig)
    open_case(fr, case_sel('phases.2.flightPlan', 't'))
    info = fr.evaluate("() => ({ tag: BGE.ed.input.tagName, tip: BGE.ed.tip.textContent, multi: BGE.ed.multi })")
    assert info == {'tag': 'TEXTAREA', 'tip': 'Ctrl+Entrée : valider · Échap : annuler', 'multi': True}, info
    before = fr.evaluate(STATE)
    pg.mouse.click(5, 300)                                                                      # quitter sans rien taper
    settle(fr)
    assert fr.evaluate(STATE) == before
    assert fr.evaluate("() => state.phases[2].flightPlan") == orig
    # une valeur courte ouverte puis quittée sans frappe n'écrit rien non plus, même d'un clic ailleurs
    open_case(fr, case_sel('meta.operation', 't'))
    pg.mouse.click(5, 300)
    settle(fr)
    assert fr.evaluate(STATE) == before
    assert pg.errs == []


def test_a_step_is_found_by_its_object_and_a_removed_step_or_array_receives_nothing(browser):
    pg, fr = open_bg(browser, 1280, 800, 'full')
    base = "() => { state.phases[2].execution = [{ text: 'A', subtasks: ['x'] }, { text: 'B', subtasks: ['x'] }, { text: 'C', subtasks: ['y'] }]; }"
    # l'étape B est visée ; l'étape A est retirée pendant la saisie : B change de rang, la saisie va à B
    set_state(fr, base)
    open_case(fr, case_sel('phases.2.execution.1.subtasks.0', 't'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('vers B')
    fr.evaluate("() => { state.phases[2].execution.splice(0, 1); }")
    pg.keyboard.press('Enter')
    settle(fr)
    assert fr.evaluate("() => state.phases[2].execution.map(s => [s.text, s.subtasks])") == [['B', ['vers B']], ['C', ['y']]]
    # l'étape visée est retirée : une autre étape de même rang portant la même valeur ne reçoit rien
    set_state(fr, base)
    open_case(fr, case_sel('phases.2.execution.1.subtasks.0', 't'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('perdu')
    fr.evaluate("() => { state.phases[2].execution.splice(1, 1); state.phases[2].execution.splice(1, 0, { text: 'D', subtasks: ['x'] }); }")
    pg.keyboard.press('Enter')
    settle(fr)
    assert fr.evaluate("() => state.phases[2].execution.map(s => [s.text, s.subtasks])") == [['A', ['x']], ['D', ['x']], ['C', ['y']]]
    assert 'perdu' not in fr.evaluate(STATE)
    # le tableau des sous-tâches a été remplacé : rien n'est écrit
    set_state(fr, base)
    open_case(fr, case_sel('phases.2.execution.2.subtasks.0', 't'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('perdu aussi')
    fr.evaluate("() => { state.phases[2].execution[2].subtasks = ['y']; }")
    pg.keyboard.press('Enter')
    settle(fr)
    assert 'perdu aussi' not in fr.evaluate(STATE)
    assert pg.errs == []


@pytest.mark.parametrize('field', ['.rp-name', '.rp-callsign'])
def test_a_click_in_the_roster_right_after_a_subgroup_typed_in_place_keeps_the_field_and_the_typing(browser, field):
    """Le sous-groupe d'une mission redessine l'effectif de l'éditeur : le champ qu'on clique juste après (le focus n'est encore que la cible du focusout) est recréé, le champ équivalent reçoit le focus et la frappe"""
    pg, fr = open_bg(browser, 1280, 800, 'full')
    set_state(fr, """() => { const p = state.phases[0]; p.squadron = '__guest__'; p.guestSquadron = { name: 'WOLF', subgroup: '', aircraft: 'Mi-24P' }; p.aircraft = 'Mi-24P'; p.subgroup = 'SG1';
        state.roster = { groups: [{ missionKey: getMissionGroups()[0].key, pilots: [{ name: 'P1', callsign: 'c1' }, { name: 'P2', callsign: 'c2' }] }] }; }""")
    assert fr.evaluate("() => state.roster.groups.length") == 1
    open_section(fr, 'phases')
    open_section(fr, 'roster')
    attendre(fr, "document.querySelectorAll('#roster-groups-list .roster-pilot-row').length === 2", "l'effectif de l'éditeur : deux pilotes")
    open_case(fr, case_sel('phases.0.subgroup', 't'))
    pg.keyboard.press('Control+A')
    pg.keyboard.type('SG2')
    fld = fr.locator('#roster-groups-list .roster-pilot-row ' + field).nth(1)
    fld.scroll_into_view_if_needed()
    fld.evaluate("(e) => { window.__old = e; }")
    fld.click()
    attendre(fr, "!BGE.ed && document.activeElement.matches('#roster-groups-list .roster-pilot-row:nth-child(2) ' + arg)", 'la saisie validée et le focus dans le champ équivalent de l’effectif', arg=field,
             lu='[!!BGE.ed, document.activeElement.tagName + "." + document.activeElement.className]')
    pg.keyboard.press('Control+A')
    pg.keyboard.type('QQ')
    key = 'name' if field == '.rp-name' else 'callsign'
    attendre(fr, "state.roster.groups[0].pilots[1][arg] === 'QQ' && state.phases[0].subgroup === 'SG2' && document.activeElement.value === 'QQ'", 'la frappe dans le pilote, le sous-groupe écrit', arg=key,
             lu='[JSON.stringify(state.roster.groups[0].pilots), state.phases[0].subgroup, document.activeElement.tagName]')
    assert fr.evaluate("() => document.getElementById('pf-subgroup').value") == 'SG2'
    assert pg.errs == []
