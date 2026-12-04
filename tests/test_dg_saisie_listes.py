"""Les cases texte des listes de la datacard se modifient sur place ; la datacard sur toute la fenêtre (Datacard Generator).

Côte à côte (1 280 × 800, fr et en), exemple « fl » (carte liée) et une carte libre remplie par l'éditeur : une case texte d'une liste (étape, équipage, navigation, points de référence, terrains, postes radio, emport saisi,
menaces) s'ouvre sur place et donne le même état qu'une saisie dans le champ de l'éditeur ; Échap ne change rien ; ce qui n'a pas de champ (le calculé, la coordonnée, le rang, le rôle, une liste au thème, les postes du groupe)
ouvre sa section au rang. Tab et Maj+Tab passent de case en case de la ligne ; le champ se cale dans sa boîte ; le contour du survol entoure la case. Le bouton « Datacard sur toute la fenêtre » : l'échelle,
les zones cachées, rien d'écrit, Échap et ses exceptions, la sortie vers l'éditeur. Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) ; les contrôles passent par le DOM, jamais par une
capture, et chaque geste attend un état (tests/banc_attente.py), jamais une durée."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_outil, attendre_shell, exemple  # noqa: E402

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
NOEDIT = "() => document.querySelectorAll('.dge-ed, .dge-tip, .dge-go').length"
CLOSED = '!DGE.ed && document.querySelectorAll(".dge-ed, .dge-tip").length === 0'
BOX = '#preview section[data-block="%s"]'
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


def open_dg(br, w, h, touch=False, lang='fr'):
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


def editor_value(fr, path):
    return fr.evaluate("(p) => document.querySelector('#editor [data-path=\"' + p + '\"]').value", path)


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


def add_row(fr, lst):
    """Le bouton « Ajouter » d'une liste de l'éditeur ; la ligne neuve est attendue"""
    n0 = fr.evaluate("(l) => getPath(curCard(), l).length", lst)
    fr.evaluate("(l) => { const d = document.querySelector('#editor [data-act=\"add\"][data-list=\"' + l + '\"]').closest('details'); if (d && !d.open) d.open = true; }", lst)
    b = fr.locator('#editor [data-act="add"][data-list="%s"]' % lst).first
    b.scroll_into_view_if_needed()
    b.click()
    attendre(fr, "getPath(curCard(), arg[0]).length === arg[1] + 1", 'une ligne de plus à %s' % lst, lu='getPath(curCard(), arg[0]).length', arg=[lst, n0])


def free_card(fr):
    """Une carte libre remplie par l'éditeur : un équipage avec indicatif, deux postes propres avec canaux, une route, des références, un terrain libre, un emport saisi, des étapes et des menaces"""
    fr.evaluate("() => packAct('newfree')")
    attendre(fr, "!curCard().gsId && !!document.querySelector('#editor [data-act=\"add\"][data-list=\"crew\"]')", 'une carte libre ouverte')
    fill = []
    for lst, n in (('crew', 2), ('nav', 3), ('refs', 2), ('fields', 1), ('loadout', 2), ('mission.execution', 2), ('threats', 2), ('radios', 2)):
        for _ in range(n):
            add_row(fr, lst)
    for j in range(2):
        add_row(fr, 'radios.0.channels')
    add_row(fr, 'radios.1.channels')
    fill += [('crew.0.callsign', 'RAVEN 1-1'), ('crew.0.pilot', 'CAPT A'), ('crew.0.board', '31'), ('crew.1.callsign', 'RAVEN 1-2'), ('crew.1.pilot', 'CAPT B'),
             ('nav.0.name', 'DEP'), ('nav.0.altitude', '10'), ('nav.1.name', 'WPA'), ('nav.1.altitude', '120'), ('nav.1.course', '90'), ('nav.1.distance', '12'), ('nav.1.note', 'LONGUE NOTE DE TEST'),
             ('nav.2.name', 'ARR'), ('nav.2.altitude', '30'),
             ('refs.0.name', 'REF1'), ('refs.0.altitude', '40'), ('refs.0.note', 'NOTE R'), ('refs.1.name', 'REF2'),
             ('fields.0.icao', 'LCRA'), ('fields.0.runway', '10'), ('fields.0.frequency', '127.50'),
             ('loadout.0', '2 x UB-32'), ('loadout.1', '4 x 9M114'),
             ('mission.execution.0', 'Décoller'), ('mission.execution.1', 'Rentrer'),
             ('threats.0', 'SA-9'), ('threats.1', 'MANPADS'),
             ('radios.0.name', 'R-863'), ('radios.0.channels.0.channel', '1'), ('radios.0.channels.0.label', 'GROUPE'), ('radios.0.channels.0.frequency', '127.500'), ('radios.0.channels.0.modulation', 'AM'),
             ('radios.0.channels.1.channel', '2'), ('radios.0.channels.1.label', 'TAC'), ('radios.0.channels.1.frequency', '135.000'),
             ('radios.1.name', 'R-828'), ('radios.1.channels.0.channel', '1'), ('radios.1.channels.0.label', 'FM'), ('radios.1.channels.0.frequency', '21.500')]
    for p, v in fill:
        editor_type(fr, p, v)
    attendre(fr, "!!document.querySelector('#preview section[data-block=\"radio\"] .dc-radio') && dgMeasurable() && !DG_UI.needLayout", "l'aperçu de la carte libre mesuré", delai=30000)
    return fill


def open_cell(fr, selector, path):
    fr.locator(selector).first.click()
    attendre(fr, '!!DGE.ed && !!document.activeElement.closest(".dge-ed") && DGE.ed.paths.length === 1 && DGE.ed.paths[0] === arg', 'la case %s ouverte sur place, le focus dans son champ' % path,
             lu='[!!DGE.ed, DGE.ed && DGE.ed.paths, document.activeElement.tagName]', arg=path)
    assert fr.evaluate("() => DGE.ed.g.cell && document.querySelectorAll('.dge-ed input, .dge-ed textarea').length") == 1


def closed(fr, why='la saisie fermée, le calque retiré'):
    attendre(fr, CLOSED, why)


def try_cell(pg, fr, selector, path, value):
    """Une case : un clic ouvre un champ, la frappe puis Entrée donne le même état que la même frappe dans l'éditeur ; Échap ne change rien. Rend la ligne du tableau C2."""
    before = fr.evaluate(DOC)
    old = editor_value(fr, path)
    assert old != value
    open_cell(fr, selector, path)
    shown = fr.evaluate("() => document.querySelector('.dge-ed input').value")
    assert shown == old, 'le champ montre la valeur de l’éditeur'
    pg.keyboard.press('Control+A')
    pg.keyboard.type(value)
    pg.keyboard.press('Escape')
    closed(fr, 'la case annulée')
    assert fr.evaluate(DOC) == before
    open_cell(fr, selector, path)
    pg.keyboard.press('Control+A')
    pg.keyboard.type(value)
    pg.keyboard.press('Enter')
    closed(fr, 'la case validée')
    value_is(fr, path, fr.evaluate("(p) => getPath(curCard(), p)", path))
    after = fr.evaluate(DOC)
    assert after != before
    editor_type(fr, path, old)
    assert fr.evaluate(DOC) == before, 'la valeur d’avant, par l’éditeur, rend l’état d’avant'
    editor_type(fr, path, value)
    assert fr.evaluate(DOC) == after, 'la même frappe dans l’éditeur donne le même état'
    return [path, 'champ ouvert', 'doc égal', 'Échap sans effet']


def excluded(fr, selector, sec, row=None):
    """Une case sans champ : aucun champ sur place, la section s'ouvre, le focus y est, au rang cliqué quand la section a des lignes ; l'état ne bouge pas.
    row : [data-unit, data-list, data-i] de la ligne où le focus doit tomber (None : la section seule, sans ligne)"""
    before = fr.evaluate(DOC)
    fr.locator(selector).first.click()
    attendre(fr, "document.querySelector('#ed-sections > details[data-section=\"' + arg + '\"]').open && !!document.activeElement.closest('#ed-sections > details[data-section=\"' + arg + '\"]')",
             'la section %s ouverte, le focus dedans' % sec, lu='document.activeElement.tagName', arg=sec)
    assert fr.evaluate(NOEDIT) == 0
    if row is not None:
        got = fr.evaluate("() => { const li = document.activeElement.closest('#editor .li'); return li ? [li.dataset.unit || null, li.dataset.list || null, li.dataset.i || null] : null; }")
        assert got == row, 'la ligne ouverte : %r, attendue %r' % (got, row)
    assert fr.evaluate(DOC) == before


def td(box, row, col):
    return (BOX % box) + ' tbody tr >> nth=%d >> td >> nth=%d' % (row, col)


# (la boîte, la case, le chemin, la valeur) — carte liée « fl », cap vrai
LINKED_CELLS = [
    ('mission', BOX % 'mission' + ' .dc-steps > li >> nth=1', 'mission.execution.1', 'Transit par X'),
    ('crew', td('crew', 0, 1), 'crew.0.pilot', 'VIPER 2'),
    ('nav', td('nav', 2, 1), 'nav.2.name', 'POINT X'),
    ('nav', td('nav', 2, 4), 'nav.2.altitude', '45'),
    ('nav', td('nav', 2, 5), 'nav.2.tos', 'T9'),
    ('nav', td('nav', 2, 6), 'nav.2.note', 'a noter'),
    ('refs', td('refs', 1, 1), 'refs.1.name', 'PONT X'),
    ('refs', td('refs', 1, 3), 'refs.1.altitude', '33'),
    ('refs', td('refs', 1, 4), 'refs.1.note', 'note ref'),
    ('fields', td('fields', 1, 1), 'fields.1.icao', 'LCXX'),
    ('fields', td('fields', 1, 2), 'fields.1.name', 'POLIS 2'),
    ('fields', td('fields', 1, 3), 'fields.1.runway', '28'),
    ('fields', td('fields', 1, 4), 'fields.1.frequency', '128.00'),
    ('threats', BOX % 'threats' + ' .dc-chips > .dc-chip >> nth=2', 'threats.2', 'SA-8'),
]
# ce qui n'a pas de champ (la section au rang) : le rang, le cap et la distance liés, l'indicatif, le type et le n° de l'équipage lié, la lettre et la coordonnée d'une référence, le rôle,
# le nom et la piste d'un terrain à liste, l'emport du FC, un poste radio du groupe
LINKED_EXCLUDED = [
    ('nav', td('nav', 2, 0), 'nav', [None, 'nav', '2']), ('nav', td('nav', 2, 2), 'nav', [None, 'nav', '2']), ('nav', td('nav', 2, 3), 'nav', [None, 'nav', '2']),
    ('crew', td('crew', 1, 0), 'group', ['1', None, None]), ('crew', td('crew', 1, 2), 'group', ['1', None, None]), ('crew', td('crew', 1, 3), 'group', ['1', None, None]),
    ('refs', td('refs', 1, 0), 'refs', [None, 'refs', '1']), ('refs', td('refs', 1, 2), 'refs', [None, 'refs', '1']),
    ('fields', td('fields', 0, 0), 'fields', [None, 'fields', '0']), ('fields', td('fields', 0, 2), 'fields', [None, 'fields', '0']), ('fields', td('fields', 0, 3), 'fields', [None, 'fields', '0']),
    ('fuel', BOX % 'fuel' + ' .dc-lo', 'fuel', None),
    ('radio', BOX % 'radio' + ' tbody tr >> nth=2 >> td >> nth=1', 'radio', None),
]


@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_linked_card_cells(browser, lang):
    """C2, carte liée : chaque case de la règle 1 qui a un champ s'ouvre sur place (même état que l'éditeur, Échap sans effet) ; chaque exclu ouvre la section au rang"""
    pg, fr = open_dg(browser, 1280, 800, lang=lang)
    assert not fr.evaluate("() => DG_TABS.matches") and fr.evaluate("() => !!curCard().gsId")
    rows = [try_cell(pg, fr, sel, path, v) for _b, sel, path, v in LINKED_CELLS]
    assert len(rows) == len(LINKED_CELLS)
    for _b, sel, sec, row in LINKED_EXCLUDED:
        excluded(fr, sel, sec, row)
    assert pg.errs == []


def test_linked_card_nav_displays(browser):
    """Les quatre affichages de la navigation : « course » et « diss » (le cap et la distance liés sont exclus ; en « diss » les deux colonnes DISS aussi), « mgrs » et « dms » (la coordonnée exclue)"""
    pg, fr = open_dg(browser, 1280, 800)
    assert fr.evaluate("() => dgDiss(curCard()).ok")
    for n, (mode, cells, ex) in enumerate((('diss', {'name': 1, 'altitude': 6, 'tos': 7, 'note': 8}, (0, 2, 3, 4, 5)),
                            ('mgrs', {'name': 1, 'altitude': 3, 'tos': 4, 'note': 5}, (0, 2)),
                            ('dms', {'name': 1, 'altitude': 3, 'tos': 4, 'note': 5}, (0, 2)))):
        fr.evaluate("(m) => { const s = document.querySelector('#editor select[data-path=\"navDisplay.mode\"]'); s.value = m; s.dispatchEvent(new Event('change', { bubbles: true })); }", mode)
        attendre(fr, "dgNavMode(curCard()) === arg && !!document.querySelector('#preview section[data-block=\"nav\"] tbody tr')", "l'affichage %s" % mode, lu='dgNavMode(curCard())', arg=mode)
        for key, col in cells.items():
            try_cell(pg, fr, td('nav', 3, col), 'nav.3.' + key, ('7%d' % n if key == 'altitude' else 'x%s%d' % (key, n)))       # un texte neuf à chaque affichage
        for col in ex:
            excluded(fr, td('nav', 3, col), 'nav', [None, 'nav', '3'])
    assert pg.errs == []


# (la case, le chemin, la valeur) — carte libre
FREE_CELLS = [
    (td('crew', 0, 0), 'crew.0.callsign', 'RAVEN 9'),
    (td('crew', 0, 1), 'crew.0.pilot', 'CAPT Z'),
    (td('crew', 0, 2), 'crew.0.board', '77'),
    (td('nav', 1, 2), 'nav.1.course', '135'),
    (td('nav', 1, 3), 'nav.1.distance', '15'),
    (td('nav', 1, 1), 'nav.1.name', 'WPB'),
    (BOX % 'radio' + ' tbody tr >> nth=0 >> td >> nth=0', 'radios.0.name', 'R-863A'),
    (BOX % 'radio' + ' tbody tr >> nth=1 >> td >> nth=0', 'radios.0.channels.0.channel', '5'),
    (BOX % 'radio' + ' tbody tr >> nth=1 >> td >> nth=1', 'radios.0.channels.0.label', 'USAGE X'),
    (BOX % 'radio' + ' tbody tr >> nth=1 >> td >> nth=2', 'radios.0.channels.0.frequency', '133.250'),
    (BOX % 'radio' + ' tbody tr >> nth=1 >> td >> nth=3', 'radios.0.channels.0.modulation', 'FM'),
    (BOX % 'fuel' + ' .dc-load > li >> nth=1', 'loadout.1', '4 x S-8'),
]


def test_free_card_cells(browser):
    """C2, carte libre : équipage avec indicatif, cap et distance saisis, postes radio propres (nom et canaux), emport saisi"""
    pg, fr = open_dg(browser, 1280, 800)
    free_card(fr)
    for sel, path, v in FREE_CELLS:
        try_cell(pg, fr, sel, path, v)
    assert pg.errs == []


def test_free_card_radios_page(browser):
    """Les postes propres sur la page Radios (trois colonnes de canaux, lues colonne par colonne) : le nom du poste et une case de canal"""
    pg, fr = open_dg(browser, 1280, 800)
    free_card(fr)
    fr.evaluate("""() => { const c = curCard(); const mk = (n, m) => ({ name: 'POSTE ' + n, channels: Array.from({ length: m }, (_, j) => ({ channel: String(j), label: 'USAGE ' + n + '.' + j, frequency: '1' + n + '0.' + j + '00', modulation: 'AM' })) });
      c.radios = [mk(0, 20), mk(1, 20), mk(2, 20)]; c.crew = [0, 1, 2, 3].map(i => ({ callsign: 'C' + i, pilot: 'P' + i, type: '', board: String(i) }));
      c.nav = Array.from({ length: 14 }, (_, i) => ({ pid: 'p' + i, name: 'WP' + i, coord: '', course: '90', distance: '10', altitude: '100', tos: '', note: 'n' + i })); renderAll(); }""")
    attendre(fr, "!!document.querySelector('#preview .dc-rposte') && dgMeasurable() && !DG_UI.needLayout", 'la page Radios', delai=30000)
    assert fr.evaluate("() => document.querySelectorAll('#preview .dc-rposte').length") == 3
    try_cell(pg, fr, '#preview .dc-rposte >> nth=1 >> .dc-rname', 'radios.1.name', 'AUTRE POSTE')
    # le canal 8 du poste 1 : colonne 2 (sept rangées par colonne : 20 canaux sur trois colonnes), rangée 2 → rang 7 + 1
    j = fr.evaluate("() => { const o = 20, per = Math.ceil(o / 3); return 1 * per + 1; }")
    try_cell(pg, fr, '#preview .dc-rposte >> nth=1 >> .dc-radio3 >> nth=1 >> tbody tr >> nth=1 >> td >> nth=1', 'radios.1.channels.%d.label' % j, 'VOIE X')
    assert pg.errs == []


def tab_chain(pg, fr, selector, first, expect, back=False):
    """Une chaîne de Tab (ou de Maj+Tab) : la première case, ouverte au clic, a son curseur au bout du texte (Ctrl+A pour la retaper) ; les suivantes, ouvertes par Tab, arrivent avec tout leur texte sélectionné
    (aucun Ctrl+A : la frappe remplace la valeur) ; la valeur frappée est celle de la case validée ; la dernière : la saisie se ferme"""
    open_cell(fr, selector, first)
    seq = [first] + expect
    typed = lambda k, path: '9%d' % (k + 1) if re.search(r'(altitude|course|distance|board|channel)$', path) else 'v%d' % (k + 1)
    for k, path in enumerate(seq):
        attendre(fr, '!!DGE.ed && DGE.ed.paths[0] === arg && !!document.activeElement.closest(".dge-ed")', 'la case %s ouverte' % path, lu='DGE.ed && DGE.ed.paths', arg=path)
        if k == 0:
            pg.keyboard.press('Control+A')
        else:
            assert fr.evaluate("() => { const i = document.activeElement; return i.selectionStart === 0 && i.selectionEnd === i.value.length; }"), 'la case ouverte par Tab a tout son texte sélectionné'
        pg.keyboard.type(typed(k, path))
        pg.keyboard.press('Shift+Tab' if back else 'Tab')
    closed(fr, 'la saisie fermée : pas de case de ce côté')
    for k, path in enumerate(seq):
        value_is(fr, path, typed(k, path))


def test_tab_linked_nav_row(browser):
    """Tab et Maj+Tab sur une ligne de navigation liée : nom, altitude, TOS, note (le cap et la distance liés sautés) ; en fin de ligne la saisie se ferme"""
    pg, fr = open_dg(browser, 1280, 800)
    tab_chain(pg, fr, td('nav', 3, 1), 'nav.3.name', ['nav.3.altitude', 'nav.3.tos', 'nav.3.note'])
    tab_chain(pg, fr, td('nav', 4, 6), 'nav.4.note', ['nav.4.tos', 'nav.4.altitude', 'nav.4.name'], back=True)
    # une ligne d'une seule case : Tab valide et ferme ; une menace de même
    old = fr.evaluate("() => getPath(curCard(), 'threats.1')")
    open_cell(fr, BOX % 'threats' + ' .dc-chips > .dc-chip >> nth=1', 'threats.1')
    pg.keyboard.press('Control+A')
    pg.keyboard.type('SA-X')
    pg.keyboard.press('Tab')
    closed(fr, 'la menace validée et fermée')
    value_is(fr, 'threats.1', 'SA-X')
    assert old != 'SA-X' and pg.errs == []


def test_tab_selects_the_whole_text_and_a_click_keeps_the_caret_at_the_end(browser):
    """Tab ouvre la case suivante avec tout son texte sélectionné : l'altitude « 30 » suivie de la frappe « 77 » donne « 77 » ; un clic laisse le curseur au bout du texte"""
    pg, fr = open_dg(browser, 1280, 800)
    assert fr.evaluate("() => curCard().nav[2].altitude") == '30'
    open_cell(fr, td('nav', 2, 1), 'nav.2.name')
    assert fr.evaluate("() => { const i = document.activeElement; return i.selectionStart === i.value.length && i.selectionEnd === i.value.length; }")
    pg.keyboard.press('Control+A')
    pg.keyboard.type('PT')
    pg.keyboard.press('Tab')
    attendre(fr, '!!DGE.ed && DGE.ed.paths[0] === "nav.2.altitude" && document.activeElement.value === "30"', 'l’altitude « 30 » ouverte par Tab')
    assert fr.evaluate("() => { const i = document.activeElement; return i.selectionStart === 0 && i.selectionEnd === 2; }")
    pg.keyboard.type('77')
    pg.keyboard.press('Enter')
    closed(fr)
    value_is(fr, 'nav.2.altitude', '77')
    value_is(fr, 'nav.2.name', 'PT')
    # Maj+Tab de même
    open_cell(fr, td('nav', 2, 5), 'nav.2.tos')
    pg.keyboard.press('Shift+Tab')
    attendre(fr, '!!DGE.ed && DGE.ed.paths[0] === "nav.2.altitude"', 'l’altitude ouverte par Maj+Tab')
    assert fr.evaluate("() => { const i = document.activeElement; return i.selectionStart === 0 && i.selectionEnd === i.value.length && i.value === '77'; }")
    pg.keyboard.press('Escape')
    closed(fr)
    assert pg.errs == []


def test_a_cell_keeps_its_route_point_when_the_state_is_read_again_during_the_typing(browser):
    """Une relecture de l'état pendant la saisie (un point de plus avant le point ouvert) : le texte tapé arrive sur le point ouvert (par son pid), pas sur celui qui a pris son rang ; un point disparu : rien n'est écrit"""
    pg, fr = open_dg(browser, 1280, 800)
    pid = fr.evaluate("() => curCard().nav[2].pid")
    other = fr.evaluate("() => [curCard().nav[2].name, curCard().nav[1].name]")
    assert pid and other[0] != other[1]
    open_cell(fr, td('nav', 2, 1), 'nav.2.name')
    pg.keyboard.press('Control+A')
    pg.keyboard.type('SAISI SUR LE BON POINT')
    fr.evaluate("() => { const c = curCard(); c.nav.splice(1, 0, { name: 'NEW', coord: '', course: '', distance: '', altitude: '', tos: '', note: '' }); renderAll(true); }")
    attendre(fr, CLOSED, 'la saisie validée par le redessin')
    got = fr.evaluate("() => curCard().nav.map(x => [x.pid || '', x.name])")
    assert got[3] == [pid, 'SAISI SUR LE BON POINT'], got       # le point ouvert a pris le rang 3 : le texte y est arrivé
    assert got[2][1] == other[1] and got[1][1] == 'NEW', 'le point qui a pris le rang 2 est inchangé'
    # le point disparaît pendant la saisie : abandon
    n = fr.evaluate("(p) => curCard().nav.findIndex(x => x.pid === p)", pid)
    open_cell(fr, td('nav', n, 1), 'nav.%d.name' % n)
    pg.keyboard.press('Control+A')
    pg.keyboard.type('PERDU')
    before = fr.evaluate("(p) => JSON.stringify(curCard().nav.filter(x => x.pid !== p))", pid)
    fr.evaluate("(p) => { const c = curCard(); c.nav = c.nav.filter(x => x.pid !== p); renderAll(true); }", pid)
    attendre(fr, CLOSED, 'la saisie abandonnée par le redessin')
    assert fr.evaluate("() => JSON.stringify(curCard().nav).indexOf('PERDU')") == -1
    assert pg.errs == []


def test_tab_free_card_rows(browser):
    """Tab sur une ligne d'équipage (indicatif, pilote, n°), sur une ligne de navigation sans lien (nom, cap, distance, altitude, TOS, note) et sur une ligne de canal (canal, usage, fréquence, modulation) ; Maj+Tab en sens inverse"""
    pg, fr = open_dg(browser, 1280, 800)
    free_card(fr)
    tab_chain(pg, fr, td('crew', 1, 0), 'crew.1.callsign', ['crew.1.pilot', 'crew.1.board'])
    tab_chain(pg, fr, td('crew', 1, 2), 'crew.1.board', ['crew.1.pilot', 'crew.1.callsign'], back=True)
    tab_chain(pg, fr, td('nav', 1, 1), 'nav.1.name', ['nav.1.course', 'nav.1.distance', 'nav.1.altitude', 'nav.1.tos', 'nav.1.note'])
    tab_chain(pg, fr, BOX % 'radio' + ' tbody tr >> nth=1 >> td >> nth=0', 'radios.0.channels.0.channel',
              ['radios.0.channels.0.label', 'radios.0.channels.0.frequency', 'radios.0.channels.0.modulation'])
    tab_chain(pg, fr, BOX % 'radio' + ' tbody tr >> nth=2 >> td >> nth=3', 'radios.0.channels.1.modulation',
              ['radios.0.channels.1.frequency', 'radios.0.channels.1.label', 'radios.0.channels.1.channel'], back=True)
    assert pg.errs == []


def test_tab_in_a_non_cell_target_is_today_tab(browser):
    """Une cible qui n'est pas une case de liste (le couple Opération / Mission) : Tab passe d'un champ à l'autre du même cadre, comme avant"""
    pg, fr = open_dg(browser, 1280, 800)
    fr.locator('#preview .dc-head .dc-op').first.click()
    attendre(fr, '!!DGE.ed && DGE.ed.paths.length === 2 && !DGE.ed.g.cell', 'le couple Opération / Mission ouvert')
    pg.keyboard.press('Tab')
    assert fr.evaluate("() => !!DGE.ed && document.activeElement === DGE.ed.inputs[1]")
    pg.keyboard.press('Escape')
    closed(fr)
    assert pg.errs == []


def rects(fr, anchor_sel):
    """Le champ ouvert, sa boîte et la case : les rectangles dans la zone de l'aperçu (px)"""
    return fr.evaluate("""(a) => { const ed = DGE.ed, w = dgeWrap(), el = ed.g.anchor, f = dgeRect(ed.box), z = dgeRect(ed.g.zone), c = dgeRect(el);
      return { f: f, z: z, c: c, s: dgeScale(), minW: ed.g.minW, align: ed.g.align }; }""", anchor_sel)


def test_field_stays_in_its_box(browser):
    """C4, règle 2 : la note de la dernière colonne et la piste ; largeur min(max(case, minW × échelle), boîte), le champ dans sa boîte, le bord gardé quand la borne le permet"""
    pg, fr = open_dg(browser, 1280, 800)
    for sel, path in ((td('nav', 3, 6), 'nav.3.note'), (td('fields', 1, 3), 'fields.1.runway'), (td('nav', 3, 4), 'nav.3.altitude')):
        open_cell(fr, sel, path)
        r = rects(fr, sel)
        f, z, c = r['f'], r['z'], r['c']
        want_w = min(max(c['w'], r['minW'] * r['s']), z['w'])
        assert abs(f['w'] - want_w) <= 1, (path, f, z, c, r['s'])
        assert f['x'] >= z['x'] - 1 and f['x'] + f['w'] <= z['x'] + z['w'] + 1, (path, f, z)
        if r['align'] == 'r':
            if c['x'] + c['w'] - f['w'] >= z['x']:
                assert abs((f['x'] + f['w']) - (c['x'] + c['w'])) <= 1, (path, f, c)
        elif c['x'] + f['w'] <= z['x'] + z['w']:
            assert abs(f['x'] - c['x']) <= 1, (path, f, c)
        pg.keyboard.press('Escape')
        closed(fr)
    # la note de la dernière colonne est plus étroite que son minimum : le champ la déborde sans sortir de la boîte
    open_cell(fr, td('nav', 3, 6), 'nav.3.note')
    r = rects(fr, '')
    assert r['f']['w'] > r['c']['w'] + 1 and r['f']['x'] + r['f']['w'] <= r['z']['x'] + r['z']['w'] + 1
    pg.keyboard.press('Escape')
    closed(fr)
    assert pg.errs == []


def test_hover_outlines_the_cell(browser):
    """C4, règle 3 : sur une case simple, le contour entoure la case (2 px de marge horizontale, 1 px verticale, rayon 2 px) ; ailleurs la boîte entière ; le contour suit la case sous le pointeur"""
    pg, fr = open_dg(browser, 1280, 800)
    cell = fr.locator(td('nav', 2, 1))
    cell.hover()
    attendre(fr, 'document.querySelectorAll(".dge-box").length === 1 && document.querySelectorAll(".dge-box .dge-pen").length === 1', 'le contour de la case posé')
    m = fr.evaluate("""() => { const b = document.querySelector('.dge-box'), a = document.querySelectorAll('#preview section[data-block="nav"] tbody tr')[2].children[1], br = dgeRect(b), ar = dgeRect(a);
      return { dx: ar.x - br.x, dy: ar.y - br.y, dw: br.w - ar.w, dh: br.h - ar.h, radius: b.style.borderRadius }; }""")
    assert abs(m['dx'] - 2) <= 1 and abs(m['dy'] - 1) <= 1 and abs(m['dw'] - 4) <= 1 and abs(m['dh'] - 2) <= 1 and m['radius'] == '2px', m
    fr.locator(td('nav', 2, 4)).hover()
    attendre(fr, 'document.querySelectorAll(".dge-box").length === 1 && DGE.hovA === document.querySelectorAll("#preview section[data-block=\\"nav\\"] tbody tr")[2].children[4]', 'le contour passé à la case voisine')
    fr.locator(td('nav', 2, 2)).hover()      # le cap lié : pas de champ, le contour de la boîte
    attendre(fr, 'document.querySelectorAll(".dge-box").length === 1 && DGE.hovA === null', 'le contour de la boîte')
    m = fr.evaluate("""() => { const b = document.querySelector('.dge-box'), z = document.querySelector('#preview section[data-block="nav"]'), br = dgeRect(b), zr = dgeRect(z); return { dx: zr.x - br.x, dw: br.w - zr.w }; }""")
    assert abs(m['dx'] - 3) <= 1 and abs(m['dw'] - 6) <= 1, m
    pg.mouse.move(2, 2)
    attendre(fr, 'document.querySelectorAll(".dge-box").length === 0', 'le survol retiré')
    assert pg.errs == []


def test_the_night_outline_keeps_the_night_colours(browser):
    pg, fr = open_dg(browser, 1280, 800)
    fr.evaluate("() => setMode('night')")
    attendre(fr, "!!document.querySelector('#preview .dc-page[data-mode=\"night\"]')", 'la datacard de nuit')
    fr.locator(td('nav', 2, 1)).hover()
    attendre(fr, 'document.querySelectorAll(".dge-box.night").length === 1', 'le contour de nuit')
    assert pg.errs == []


def test_preview_html_untouched_by_the_cells(browser):
    """Règle 9 : hors survol et hors saisie, #preview est le même, avant, pendant le survol d'une case, pendant la saisie d'une case, après Échap"""
    pg, fr = open_dg(browser, 1280, 800)
    ref = fr.evaluate(NOB)
    fr.locator(td('nav', 2, 1)).hover()
    attendre(fr, 'document.querySelectorAll(".dge-box").length === 1', 'le contour posé')
    assert fr.evaluate(NOB) == ref
    open_cell(fr, td('nav', 2, 1), 'nav.2.name')
    assert fr.evaluate(NOB) == ref
    pg.keyboard.press('Escape')
    closed(fr)
    pg.mouse.move(2, 2)
    attendre(fr, 'document.querySelectorAll(".dge-box").length === 0', 'le survol retiré')
    assert fr.evaluate(NOB) == ref
    assert pg.errs == []


def state(fr):
    return fr.evaluate("""() => { const b = document.getElementById('dg-full-btn'), wrap = document.getElementById('preview-wrap'), wr = wrap.getBoundingClientRect(), r = b.getBoundingClientRect(), cs = id => getComputedStyle(document.getElementById(id)).display;
      return { s: parseFloat(document.getElementById('preview').style.getPropertyValue('--s')), full: DG_FULL, cls: document.body.classList.contains('dg-full'), pressed: b.getAttribute('aria-pressed'), title: b.title, label: b.getAttribute('aria-label'),
               editor: cs('editor'), tabs: cs('tab-bar'), split: document.querySelector('.ui-vsplit') ? getComputedStyle(document.querySelector('.ui-vsplit')).display : null,
               bx: r.left - wr.left, by: r.top - wr.top, bw: r.width, bh: r.height, wrapW: wrap.clientWidth, avail: wrap.clientWidth - parseFloat(getComputedStyle(wrap).paddingLeft) - parseFloat(getComputedStyle(wrap).paddingRight),
               cols: localStorage.getItem('dg_cols_v1'), keys: JSON.stringify(Object.keys(localStorage).sort().map(k => [k, localStorage.getItem(k)])) }; }""")


def go_full(fr, touch=False):
    b = fr.locator('#dg-full-btn')
    b.tap() if touch else b.click()
    attendre(fr, "DG_FULL && document.body.classList.contains('dg-full') && document.getElementById('dg-full-btn').getAttribute('aria-pressed') === 'true'", 'le plein écran posé')


def leave_full(fr):
    attendre(fr, "!DG_FULL && !document.body.classList.contains('dg-full') && document.getElementById('dg-full-btn').getAttribute('aria-pressed') === 'false'", "le plein écran rendu à l'éditeur")


@pytest.mark.parametrize('w,h,touch,cap', [(1280, 800, False, None), (1920, 1080, False, 1.5), (412, 915, True, None)])
def test_full_window(browser, w, h, touch, cap):
    """C5 : l'échelle (1 920 : 1,5 ; sinon la place sur 1 000), les zones cachées, aria-pressed, rien d'écrit, le bouton (34 ou 44 px, à 12 px des bords), Échap rend l'éditeur"""
    pg, fr = open_dg(browser, w, h, touch)
    if touch:
        assert fr.evaluate("() => DG_TABS.matches")
        fr.locator('#tab-bar button[data-tab="preview"]').tap()
        attendre(fr, "document.body.dataset.activeTab === 'preview'", "l'onglet Aperçu")
    s0 = state(fr)
    assert not s0['full'] and s0['pressed'] == 'false' and s0['title'] == s0['label'] == ('Datacard sur toute la fenêtre')
    assert abs(s0['bx'] - 12) <= 1 and abs(s0['by'] - 12) <= 1 and s0['bw'] == s0['bh'] == (44 if touch else 34), s0
    ref = fr.evaluate(NOB)
    go_full(fr, touch)
    s1 = state(fr)
    assert s1['pressed'] == 'true' and s1['title'] == s1['label'] == 'Revenir à l’éditeur (Échap)'
    want = round(max(0.2, min(1.5, s1['avail'] / 1000)), 4)
    assert abs(s1['s'] - want) < 0.0006 and (cap is None or s1['s'] == cap), (s1, want)
    if touch:
        assert s1['tabs'] == 'none'
    else:
        assert s1['editor'] == 'none' and s1['split'] == 'none' and s1['wrapW'] >= w - 2
    assert s1['cols'] == s0['cols'] and s1['keys'] == s0['keys'], 'rien n’est écrit'
    assert abs(s1['bx'] - 12) <= 1 and abs(s1['by'] - 12) <= 1, 'le bouton ne bouge pas'
    assert fr.evaluate(NOB) == ref, 'l’aperçu est le même (règle 9)'
    pg.keyboard.press('Escape')
    leave_full(fr)
    s2 = state(fr)
    assert s2['s'] == s0['s'] and s2['cols'] == s0['cols'] and s2['keys'] == s0['keys']
    assert (s2['tabs'] != 'none') if touch else (s2['editor'] != 'none' and s2['split'] != 'none')
    assert pg.errs == []


def test_full_window_keeps_the_page_in_view_and_survives_a_tool_change(browser):
    """L'entrée et la sortie gardent la même partie de la page en vue (scrollTop × rapport des échelles) ; un autre outil puis le retour gardent l'état ; le rechargement revient à l'éditeur"""
    pg, fr = open_dg(browser, 1920, 1080)
    fr.evaluate("() => { document.getElementById('preview-wrap').scrollTop = 200; }")
    attendre(fr, "document.getElementById('preview-wrap').scrollTop === 200", 'le défilement posé')
    s0 = state(fr)['s']
    go_full(fr)
    s1 = state(fr)['s']
    assert s1 > s0
    attendre(fr, "Math.abs(document.getElementById('preview-wrap').scrollTop - arg) <= 1", 'le défilement mis à l’échelle', lu="document.getElementById('preview-wrap').scrollTop", arg=200 * s1 / s0)
    pg.evaluate("openModule('fc')")
    attendre_outil(pg, 'fc', delai=30000)
    pg.evaluate("openModule('dg')")
    fr = attendre_outil(pg, 'dg', delai=30000)
    attendre(fr, "DG_FULL && document.body.classList.contains('dg-full') && getComputedStyle(document.getElementById('editor')).display === 'none'", 'le plein écran gardé au retour')
    attendre(fr, "Math.abs(parseFloat(document.getElementById('preview').style.getPropertyValue('--s')) - arg) < 0.0006", "l'échelle du plein écran", lu="document.getElementById('preview').style.getPropertyValue('--s')", arg=s1)
    pg.keyboard.press('Escape')
    leave_full(fr)
    go_full(fr)
    pg.reload(wait_until='commit')
    attendre_shell(pg, delai=60000)
    fr = attendre_outil(pg, 'dg', delai=30000)
    attendre(fr, "!!document.querySelector('#preview .dc-page')", "l'aperçu")
    st = state(fr)
    assert not st['full'] and not st['cls'] and st['editor'] != 'none'
    assert pg.errs == []


def test_escape_in_full_window_and_its_exceptions(browser):
    """Échap dans une case : la case annulée, le plein écran reste ; menu ouvert puis Échap : le menu se ferme, le plein écran reste ; un clic sur un cap lié : retour à l'éditeur, section au rang"""
    pg, fr = open_dg(browser, 1280, 800)
    go_full(fr)
    before = fr.evaluate(DOC)
    # une case simple s'ouvre sur place en plein écran ; Échap l'annule
    open_cell(fr, td('nav', 2, 1), 'nav.2.name')
    pg.keyboard.press('Control+A')
    pg.keyboard.type('NOPE')
    pg.keyboard.press('Escape')
    closed(fr)
    assert fr.evaluate('() => DG_FULL') and fr.evaluate(DOC) == before
    # un menu de la barre
    fr.locator('#btn-display').click()
    attendre(fr, '!!MN.cur', 'le menu Affichage ouvert')
    pg.keyboard.press('Escape')
    attendre(fr, '!MN.cur', 'le menu fermé')
    assert fr.evaluate('() => DG_FULL')
    # un clic sur un cap lié : retour à l'éditeur, section au rang
    fr.locator(td('nav', 2, 2)).click()
    leave_full(fr)
    attendre(fr, "document.querySelector('#ed-sections > details[data-section=\"nav\"]').open && !!document.activeElement.closest('#ed-sections > details[data-section=\"nav\"]')",
             'la section Navigation ouverte, le focus dedans', lu='document.activeElement.tagName')
    assert fr.evaluate("() => getComputedStyle(document.getElementById('editor')).display") != 'none'
    assert fr.evaluate(OVERLAY) == 0 and fr.evaluate(DOC) == before
    assert pg.errs == []


def test_open_theme_list_keeps_its_escape_in_full_window(browser):
    """Une liste au thème ouverte (le théâtre, dans la barre qui reste), même quand le focus n'y est plus : Échap ne rend pas l'éditeur"""
    pg, fr = open_dg(browser, 1280, 800)
    go_full(fr)
    fr.locator('#theatre ~ .tbm-trigger, .tbm-trigger:has(+ #theatre)').first.click()
    attendre(fr, '!!TBM.cur', 'la liste du théâtre ouverte')
    fr.evaluate("() => document.getElementById('dg-full-btn').focus()")
    assert fr.evaluate("() => document.activeElement.id") == 'dg-full-btn'
    pg.keyboard.press('Escape')
    assert fr.evaluate('() => DG_FULL')
    fr.evaluate('() => tbmClose(false)')
    attendre(fr, '!TBM.cur', 'la liste fermée')
    pg.keyboard.press('Escape')
    leave_full(fr)
    assert pg.errs == []


def test_modal_keeps_its_escape_in_full_window(browser):
    """Une fenêtre de la suite ouverte garde Échap : elle se ferme, le plein écran reste"""
    pg, fr = open_dg(browser, 1280, 800)
    go_full(fr)
    before = fr.evaluate(DOC)
    fr.locator('#btn-reset').click()
    attendre(fr, 'uiModalsOpen().length > 0', 'la fenêtre « Tout effacer » ouverte')
    pg.keyboard.press('Escape')
    attendre(fr, 'uiModalsOpen().length === 0', 'la fenêtre fermée')
    assert fr.evaluate(DOC) == before
    assert fr.evaluate('() => DG_FULL')
    pg.keyboard.press('Escape')
    leave_full(fr)
    assert pg.errs == []


def test_phone_edit_button_leaves_the_full_window(browser):
    """Au doigt, en onglets : « ✎ Modifier … » quitte le plein écran, puis ouvre l'onglet et le champ"""
    pg, fr = open_dg(browser, 412, 915, touch=True)
    fr.locator('#tab-bar button[data-tab="preview"]').tap()
    attendre(fr, "document.body.dataset.activeTab === 'preview'", "l'onglet Aperçu")
    go_full(fr, touch=True)
    before = fr.evaluate(DOC)
    fr.locator(td('nav', 2, 2)).tap()
    attendre(fr, "!!document.querySelector('.dge-go')", 'le bouton paru')
    assert fr.evaluate("() => document.querySelectorAll('.dge-ed').length") == 0
    fr.locator('.dge-go').tap()
    leave_full(fr)
    attendre(fr, "document.body.dataset.activeTab === 'nav' && !!document.activeElement.closest('#editor .li')", "l'onglet Navigation, le focus dans une ligne", lu='[document.body.dataset.activeTab, document.activeElement.tagName]')
    assert fr.evaluate(OVERLAY) == 0 and fr.evaluate(DOC) == before
    assert pg.errs == []


def test_full_window_button_label_follows_the_language(browser):
    pg, fr = open_dg(browser, 1280, 800)
    go_full(fr)
    fr.evaluate("() => setLang('en')")
    attendre(fr, "CURRENT_LANG === 'en' && document.getElementById('dg-full-btn').title === 'Back to the editor (Esc)'", 'le libellé du bouton en anglais', lu="document.getElementById('dg-full-btn').title")
    pg.keyboard.press('Escape')
    leave_full(fr)
    assert fr.evaluate("() => document.getElementById('dg-full-btn').title") == 'Datacard on the whole window'
    assert pg.errs == []


def test_texts_and_button_icon_are_the_decided_ones():
    """Règle 6 et 5 : les trois textes au caractère près (les valeurs du dictionnaire, pas leur mise en forme) ; l'icône est celle du Route Planner (le contenu de RP_FULL_ICON) ; le Field Manual : le paragraphe et la ligne de légende"""
    dg = (ROOT / 'build_datacard_generator.py').read_text(encoding='utf-8')
    rp = (ROOT / 'build_route_planner.py').read_text(encoding='utf-8')

    def entries(key):
        return re.findall(r"^\s*'" + re.escape(key) + r"'\s*:\s*'((?:[^'\\]|\\.)*)'", dg, flags=re.M)       # une entrée du dictionnaire (début de ligne) : le français d'abord, l'anglais ensuite
    for key, fr, en in (('dg.edit.tipc', 'Entrée : valider · Tab : case suivante · Échap : annuler', 'Enter: confirm · Tab: next cell · Esc: cancel'),
                        ('dg.full', 'Datacard sur toute la fenêtre', 'Datacard on the whole window'),
                        ('dg.fullOff', 'Revenir à l’éditeur (Échap)', 'Back to the editor (Esc)')):
        assert entries(key) == [fr, en], key
    pat = r"const %s_FULL_ICON\s*=\s*\{\s*on:\s*'(.*?)'\s*,\s*off:\s*'(.*?)'\s*\}"
    icon, mine = re.search(pat % 'RP', rp, flags=re.S), re.search(pat % 'DG', dg, flags=re.S)
    assert icon and mine and icon.groups() == mine.groups()
    fm = (ROOT / 'dist' / 'dcs_field_manual.html').read_text(encoding='utf-8').replace('\u202f', ' ').replace('\u00a0', ' ')       # la typographie française du manuel : espaces fines et insécables
    for frag in ('et les cases texte des listes — équipage, navigation, points de référence, radios, terrains, étapes, menaces, emport. Entrée valide, Échap annule, Tab passe à la case suivante de la ligne, et l’éditeur suit.',
                 'Le bouton en haut à gauche de l’aperçu donne à la datacard toute la fenêtre ; le même bouton ou Échap rend l’éditeur.',
                 'the text cells of the lists — crew, navigation, reference points, radios, airfields, steps, threats, loadout. Enter confirms, Esc cancels, Tab moves to the next cell of the row, and the editor follows.',
                 'The button at the top left of the preview gives the datacard the whole window; the same button or Esc brings the editor back.',
                 'masque l’éditeur : la datacard prend toute la fenêtre, plus grande sur un grand écran ; le même bouton ou Échap rend l’éditeur.',
                 'hides the editor: the datacard takes the whole window, larger on a big screen; the same button or Esc brings the editor back.'):
        assert frag in fm, frag
