"""Une règle dans toutes les boîtes de la datacard : un clic n'importe où ouvre sur place la valeur la plus proche ; le titre ouvre la section ; le calculé ne s'ouvre pas (Datacard Generator).

Côte à côte (1 280 × 800, fr et en), exemple « fl » (carte liée) et une carte libre remplie par l'éditeur : chaque valeur (case texte d'une liste, champ du groupe, coordonnée, liste à choix, valeur simple) s'ouvre sur place et donne
le même état qu'une saisie dans la case de l'éditeur ; Échap ne change rien ; trois clics hors du texte ouvrent la valeur la plus proche ; le titre ouvre la section ; une valeur calculée n'ouvre rien et une bulle le dit ;
une liste s'ouvre avec le composant de la suite, aux couleurs de la saisie sur place ; une coordonnée illisible met le champ en rouge ; le survol suit la même table. Tab et Maj+Tab passent de case texte en case texte de la ligne ;
le champ se cale dans sa boîte. Le bouton « Datacard sur toute la fenêtre » : l'échelle, les zones cachées, rien d'écrit, Échap et ses exceptions, la sortie vers l'éditeur. Joué sur le shell construit
(dist/dcs_mission_plan.html, chromium, aucun réseau) ; les contrôles passent par le DOM, jamais par une capture, et chaque geste attend un état (tests/banc_attente.py), jamais une durée."""
import re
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
DOC_ROUTE = '() => JSON.stringify([doc, rwReadSet()])'       # la carte et la route : l'heure d'un point de la route s'écrit dans la route, pas dans la carte
TOS_RE = re.compile(r'^nav\.\d+\.tos$')
PT_TIME = "(p) => { const c = curCard(), i = +p.split('.')[1], pid = c.nav[i].pid, r = rwReadSet(), q = r.routes[r.active].points.find(x => x.pid === pid); return q && q.t ? q.t : ''; }"       # l'heure du point de la route (nav.i.tos d'une ligne à pid)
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


def editor_value(fr, path):
    return fr.evaluate("(p) => document.querySelector('#editor [data-path=\"' + p + '\"]').value", path)


def on_route(fr, path):
    """La TOS d'une ligne de navigation à pid (un point de la route) : son heure est celle du point de la route"""
    return bool(TOS_RE.match(path)) and fr.evaluate("(p) => !!curCard().nav[+p.split('.')[1]].pid", path)


def value_is(fr, path, value):
    if on_route(fr, path):       # l'heure d'un point de la route : celle du point, et le champ de l'éditeur
        attendre(fr, "(() => { const p = arg[0], c = curCard(), i = +p.split('.')[1], pid = c.nav[i].pid, r = rwReadSet(), q = r.routes[r.active].points.find(x => x.pid === pid); return !!q && (q.t || '') === arg[1] && document.querySelector('#editor [data-path=\"' + p + '\"]').value === arg[1]; })()",
                 '%s = %r (route et éditeur)' % (path, value), lu="document.querySelector('#editor [data-path=\"' + arg[0] + '\"]').value", arg=[path, value])
        return
    if path.endswith('.gs'):     # la vitesse d'un point de la route : dans la route et dans le champ, jamais dans la carte
        attendre(fr, "document.querySelector('#editor [data-path=\"' + arg[0] + '\"]').value === arg[1]", '%s = %r (éditeur)' % (path, value), arg=[path, value])
        return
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
             ('nav.0.name', 'DEP'), ('nav.0.altitude', '10'), ('nav.1.name', 'WPA'), ('nav.1.altitude', '120'), ('nav.1.course', '90'), ('nav.1.distance', '12'),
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
    DOCX = DOC_ROUTE if on_route(fr, path) else DOC       # la TOS d'un point de la route : l'état compare aussi la route
    before = fr.evaluate(DOCX)
    old = editor_value(fr, path)
    assert old != value
    open_cell(fr, selector, path)
    shown = fr.evaluate("() => document.querySelector('.dge-ed input').value")
    assert shown == old, 'le champ montre la valeur de l’éditeur'
    pg.keyboard.press('Control+A')
    pg.keyboard.type(value)
    pg.keyboard.press('Escape')
    closed(fr, 'la case annulée')
    assert fr.evaluate(DOCX) == before
    open_cell(fr, selector, path)
    pg.keyboard.press('Control+A')
    pg.keyboard.type(value)
    pg.keyboard.press('Enter')
    closed(fr, 'la case validée')
    value_is(fr, path, value if on_route(fr, path) else fr.evaluate("(p) => getPath(curCard(), p)", path))
    after = fr.evaluate(DOCX)
    assert after != before
    editor_type(fr, path, old)
    assert fr.evaluate(DOCX) == before, 'la valeur d’avant, par l’éditeur, rend l’état d’avant'
    editor_type(fr, path, value)
    assert fr.evaluate(DOCX) == after, 'la même frappe dans l’éditeur donne le même état'
    return [path, 'champ ouvert', 'doc égal', 'Échap sans effet']


def td(box, row, col):
    return (BOX % box) + ' tbody tr >> nth=%d >> td >> nth=%d' % (row, col)


# (la boîte, la case, le chemin, la valeur) — carte liée « fl », cap vrai
LINKED_CELLS = [
    ('mission', BOX % 'mission' + ' .dc-steps > li >> nth=1', 'mission.execution.1', 'Transit par X'),
    ('crew', td('crew', 0, 1), 'crew.0.pilot', 'VIPER 2'),
    ('nav', td('nav', 2, 1), 'nav.2.name', 'POINT X'),
    ('nav', td('nav', 2, 4), 'nav.2.altitude', '45'),
    ('nav', td('nav', 2, 6), 'nav.2.tos', '10:40:00'),
    ('refs', td('refs', 1, 1), 'refs.1.name', 'PONT X'),
    ('refs', td('refs', 1, 3), 'refs.1.altitude', '33'),
    ('refs', td('refs', 1, 4), 'refs.1.note', 'note ref'),
    ('fields', td('fields', 1, 1), 'fields.1.icao', 'LCXX'),
    ('fields', td('fields', 1, 2), 'fields.1.name', 'POLIS 2'),
    ('fields', td('fields', 1, 3), 'fields.1.runway', '28'),
    ('fields', td('fields', 1, 4), 'fields.1.frequency', '128.00'),
    ('threats', BOX % 'threats' + ' .dc-chips > .dc-chip >> nth=2', 'threats.2', 'SA-8'),
]
STATE = "() => JSON.stringify([doc, gsRead(), document.getElementById('preview').innerHTML])"
PANEL = '.tbm-panel.dge-list'


def settle(fr):
    attendre_images(fr, 3)


def set_editor(fr, sel, value, lst):
    """La même saisie dans la case de l'éditeur : un champ texte (le texte tapé, puis la sortie du champ), une liste (la valeur, input puis change, comme le composant de la suite)"""
    fr.evaluate("(s) => { const e = document.querySelector('#editor ' + s), d = e.closest('details'); if (d && !d.open) d.open = true; }", sel)
    if lst:
        fr.evaluate("([s, v]) => { const e = document.querySelector('#editor ' + s); e.value = v; e.dispatchEvent(new Event('input', { bubbles: true })); e.dispatchEvent(new Event('change', { bubbles: true })); }", [sel, value])
    else:
        f = fr.locator('#editor ' + sel).first
        f.scroll_into_view_if_needed()
        f.fill(value)
        f.press('Tab')
    settle(fr)


def confirm_change(fr):
    """Un changement de type qui perd des fréquences ou un emport demande confirmation, à l'éditeur comme sur la datacard : si elle est posée, on la valide"""
    asked = fr.evaluate("() => { const b = document.getElementById('ui-confirm-ok'); return !!b && b.getClientRects().length > 0; }")
    if asked:
        fr.locator('#ui-confirm-ok').click()
    settle(fr)


def open_value(fr, selector, lst=False, paths=None):
    fr.locator(selector).first.scroll_into_view_if_needed()
    fr.locator(selector).first.click()
    if lst:
        attendre(fr, '!!DGE.ed && !!DGE.ed.g.list && !!document.querySelector(arg)', 'la liste ouverte sur la case', lu='[!!DGE.ed, !!document.querySelector(arg)]', arg=PANEL)
    else:
        attendre(fr, '!!DGE.ed && !DGE.ed.g.list && !!document.activeElement.closest(".dge-ed")', 'la case ouverte sur place, le focus dans son champ', lu='[!!DGE.ed, document.activeElement.tagName]')
    if paths:
        got = fr.evaluate('() => DGE.ed.paths')
        assert got == paths, 'la case ouverte : %r, attendue %r' % (got, paths)


def pick(fr, value):
    """Choisir dans la liste ouverte sur la case l'option de cette valeur"""
    txt = fr.evaluate("(v) => { const o = Array.prototype.find.call(DGE.ed.inputs[0].options, x => x.value === v); return o ? o.textContent.trim() : null; }", value)
    assert txt, 'option %r absente' % value
    fr.locator(PANEL + ' .tbm-opt').filter(has=fr.locator('.tbm-txt', has_text=txt)).first.click()


def other_option(fr, ed_sel):
    """Une valeur de la liste de l'éditeur, autre que la courante, vide et « Autre … » exclus"""
    return fr.evaluate("""(s) => { const e = document.querySelector('#editor ' + s); return Array.prototype.filter.call(e.options, o => o.value !== '' && !o.hasAttribute('data-keep') && o.value !== e.value)[0].value; }""", ed_sel)


def try_value(pg, fr, preview, ed_sel, new=None, lst=False, tip=None, confirm=False, back=True):
    """Une valeur du tableau : un clic ouvre la valeur (champ ou liste) qui montre celle de la case de l'éditeur, l'infobulle est la décidée, Échap ne change rien ; la frappe ou le choix puis Entrée
    donnent le même état (doc et groupe de la fiche) que la même saisie dans la case de l'éditeur."""
    before = fr.evaluate(STATE)
    old = fr.evaluate("(s) => document.querySelector('#editor ' + s).value", ed_sel)
    if lst and new is None:
        new = other_option(fr, ed_sel)
    assert old != new, (ed_sel, old, new)
    open_value(fr, preview, lst)
    assert fr.evaluate('() => DGE.ed.inputs[0].value') == old, 'la valeur ouverte est celle de la case de l’éditeur (%s)' % ed_sel
    if tip:
        assert fr.evaluate('() => DGE.ed.tip.textContent') == tip, ed_sel
    pg.keyboard.press('Escape')
    closed(fr, 'la saisie annulée')
    assert fr.evaluate('() => document.querySelectorAll(".tbm-panel").length') == 0
    assert fr.evaluate(STATE) == before, 'Échap ne change rien (%s)' % ed_sel
    open_value(fr, preview, lst)
    if lst:
        pick(fr, new)
    else:
        pg.keyboard.press('Control+A')
        pg.keyboard.type(new)
        pg.keyboard.press('Enter')
    closed(fr, 'la saisie validée')
    if confirm:
        confirm_change(fr)
    settle(fr)
    after = fr.evaluate(STATE)
    assert after != before, ed_sel
    set_editor(fr, ed_sel, old, lst)
    if confirm:
        confirm_change(fr)
    if back:      # une coordonnée se relit en degrés arrondis : la valeur d'avant ne rend pas l'état au bit près
        assert fr.evaluate(STATE) == before, 'la valeur d’avant, par l’éditeur, rend l’état d’avant (%s)' % ed_sel
    set_editor(fr, ed_sel, new, lst)
    if confirm:
        confirm_change(fr)
    assert fr.evaluate(STATE) == after, 'la même saisie dans l’éditeur donne le même état (%s)' % ed_sel
    return [ed_sel, 'liste' if lst else 'champ', 'état égal', 'Échap sans effet']


def calc_value(fr, selector, why):
    """Une valeur calculée : aucun champ, la bulle dit où la changer, contour pointillé, aucune section ouverte, l'état ne bouge pas"""
    before = fr.evaluate(STATE)
    opened = fr.evaluate("() => [...document.querySelectorAll('#ed-sections > details')].map(d => d.open)")
    fr.locator(selector).first.scroll_into_view_if_needed()
    fr.locator(selector).first.click()
    attendre(fr, '!!DGE.calc && !DGE.ed', 'la bulle de la valeur calculée (%s)' % why)
    m = fr.evaluate("""() => ({ tip: DGE.calc.tip.textContent, style: getComputedStyle(DGE.calc.frame).borderTopStyle, cls: DGE.calc.frame.className,
      editor: !!(document.activeElement && document.activeElement.closest('#editor')), opened: [...document.querySelectorAll('#ed-sections > details')].map(d => d.open), edits: document.querySelectorAll('.dge-ed').length })""")
    assert m['tip'] == fr.evaluate("() => t('dg.edit.calc')") and m['style'] == 'dashed' and 'on' in m['cls'].split(), (why, m)
    assert m['opened'] == opened and not m['editor'] and m['edits'] == 0, (why, m)
    assert fr.evaluate(STATE) == before
    return m['tip']


def calc_gone(fr, why):
    attendre(fr, '!DGE.calc && document.querySelectorAll(".dge-tip").length === 0', 'la bulle retirée (%s)' % why)


def linked_values():
    S = lambda b: BOX % b
    return [
        ('bandeau : la classification', '#preview .dc-top > span >> nth=0', '[data-path="meta.classification"]', True, None, False),
        ('en-tête : l’indicatif (nom du groupe)', '#preview .dc-cs >> nth=0', '[data-gs="name"]', False, 'ZULU', False),
        ('en-tête : la tâche', '#preview .dc-sub >> nth=0', '[data-path="flight.task"]', False, 'RECCE', False),
        ('en-tête : la menace', '#preview .dc-pill >> nth=0', '[data-path="flight.threat"]', True, None, False),
        ('équipage lié : l’indicatif', td('crew', 1, 0), '[data-gs="u.1.callsign"]', False, 'MAGPIE 1-2', False),
        ('équipage lié : le n° de bord', td('crew', 1, 3), '[data-gs="u.1.onboard"]', False, '58', False),
        ('radio liée : l’usage', S('radio') + ' tbody tr >> nth=2 >> td >> nth=1', '[data-rs="Mi-24P|1|2"][data-rk="label"]', False, 'TAC X', False),
        ('radio liée : la fréquence', S('radio') + ' tbody tr >> nth=2 >> td >> nth=2', '[data-gs="f.Mi-24P|1|2"]', False, '136.250', False),
        ('radio liée : la modulation', S('radio') + ' tbody tr >> nth=2 >> td >> nth=3', '[data-rs="Mi-24P|1|2"][data-rk="mod"]', False, 'FM', False),
        ('références : la coordonnée', td('refs', 1, 2), '[data-path="refs.1.coord"]', False, '36S VD 84200 88600', False),
        ('terrains : le rôle', td('fields', 0, 0), '[data-path="fields.0.role"]', True, None, False),
        ('terrains : le nom (liste du théâtre)', td('fields', 0, 2), '[data-af="0"]', True, None, False),
        ('terrains : la piste (liste des sens)', td('fields', 2, 3), '[data-afr="2"]', True, None, False),
        ('navigation : AGL ou MSL', td('nav', 2, 4) + ' >> .alr', '[data-nref="2"]', True, None, False),
        ('références : AGL ou MSL', td('refs', 1, 3) + ' >> .alr', '[data-rref="1"]', True, None, False),
    ]


@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_linked_crew_type_list(browser, lang):
    """Le type d'un appareil du groupe lié (liste, confirmation du changement) : le choix sur la datacard et la même valeur dans la case de l'éditeur, chacun sur une fiche neuve, donnent le même état ; Échap ne change rien ; « Autre… » n'est pas proposé"""
    sel, ed_sel = td('crew', 1, 2), '[data-gs="u.1.type"]'
    pg, fr = open_dg(browser, 1280, 800, lang=lang)
    before = fr.evaluate(STATE)
    new = other_option(fr, ed_sel)
    open_value(fr, sel, True)
    assert fr.evaluate('() => DGE.ed.inputs[0].value') == 'Mi-24P'
    pg.keyboard.press('Escape')
    closed(fr)
    assert fr.evaluate(STATE) == before
    open_value(fr, sel, True)
    pick(fr, new)
    closed(fr)
    settle(fr)
    confirm_change(fr)
    after = fr.evaluate(STATE)
    assert after != before and fr.evaluate("(s) => document.querySelector('#editor ' + s).value", ed_sel) == new
    pg2, fr2 = open_dg(browser, 1280, 800, lang=lang)
    set_editor(fr2, ed_sel, new, True)
    confirm_change(fr2)
    assert fr2.evaluate(STATE) == after, 'la même valeur dans l’éditeur donne le même état'
    assert pg.errs == [] and pg2.errs == []


@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_linked_card_values(browser, lang):
    """Carte liée : chaque valeur du tableau (le nom et la piste d'un terrain à liste et AGL / MSL compris) : champ ou liste ouvert, même état que l'éditeur, Échap sans effet"""
    pg, fr = open_dg(browser, 1280, 800, lang=lang)
    assert not fr.evaluate('() => DG_TABS.matches') and fr.evaluate('() => !!curCard().gsId')
    tipl, tipg, tipgc = (fr.evaluate("(k) => t(k)", k) for k in ('dg.edit.tipl', 'dg.edit.tipg', 'dg.edit.tipgc'))
    n = 0
    for label, sel, ed_sel, lst, new, conf in linked_values():
        grp = ed_sel.startswith(('[data-gs', '[data-rs'))
        tip = tipl if lst else (tipg if sel.startswith('#preview .dc-') else tipgc) if grp else None       # J1 : un champ du groupe dit qu'il est partagé ; en case de tableau, Tab aussi
        try_value(pg, fr, sel, ed_sel, new, lst, tip, conf, back='coord' not in ed_sel)
        n += 1
    assert n == len(linked_values())
    for _b, sel, path, v in LINKED_CELLS:
        try_cell(pg, fr, sel, path, v)
    assert pg.errs == []


def test_linked_card_nav_displays(browser):
    """Les affichages de la navigation : le texte de chaque colonne s'ouvre ; « mgrs » et « dms » : la coordonnée aussi (même état que l'éditeur)"""
    pg, fr = open_dg(browser, 1280, 800)
    assert fr.evaluate("() => dgDiss(curCard()).ok")
    for n, (mode, cells) in enumerate((('diss', {'name': 1, 'altitude': 6, 'tos': 8}),
                                       ('mgrs', {'name': 1, 'altitude': 3, 'tos': 5}),
                                       ('dms', {'name': 1, 'altitude': 3, 'tos': 5}))):
        fr.evaluate("(m) => { const s = document.querySelector('#editor select[data-path=\"navDisplay.mode\"]'); s.value = m; s.dispatchEvent(new Event('change', { bubbles: true })); }", mode)
        attendre(fr, "dgNavMode(curCard()) === arg && !!document.querySelector('#preview section[data-block=\"nav\"] tbody tr')", "l'affichage %s" % mode, lu='dgNavMode(curCard())', arg=mode)
        for key, col in cells.items():
            try_cell(pg, fr, td('nav', 3, col), 'nav.3.' + key, ('7%d' % n if key == 'altitude' else '10:4%d:00' % n if key == 'tos' else 'x%s%d' % (key, n)))
        if mode != 'diss':
            try_value(pg, fr, td('nav', 3, 2), '[data-path="nav.3.coord"]', '36S VD 6410%d 86500' % n, False, back=False)
    assert pg.errs == []


def test_unreadable_coordinate_turns_the_field_red(browser):
    """un texte illisible met le champ en rouge (⚠, infobulle « Format non reconnu ») ; un texte lisible le retire ; Entrée écrit le texte tel quel"""
    pg, fr = open_dg(browser, 1280, 800)
    fr.evaluate("() => { const s = document.querySelector('#editor select[data-path=\"navDisplay.mode\"]'); s.value = 'mgrs'; s.dispatchEvent(new Event('change', { bubbles: true })); }")
    attendre(fr, "dgNavMode(curCard()) === 'mgrs' && !!document.querySelector('#preview section[data-block=\"nav\"] tbody tr')", "l'affichage mgrs")
    open_value(fr, td('nav', 3, 2), False, ['nav.3.coord'])
    assert fr.evaluate('() => !DGE.ed.box.classList.contains("bad")')
    pg.keyboard.press('Control+A')
    pg.keyboard.type('XYZ 12')
    attendre(fr, 'DGE.ed.box.classList.contains("bad")', 'le champ en rouge')
    m = fr.evaluate("""() => ({ bg: getComputedStyle(DGE.ed.inputs[0]).backgroundColor, tip: DGE.ed.tip.textContent, bad: t('nav.coord.bad'), warn: getComputedStyle(DGE.ed.box.querySelector('.dge-warn')).display })""")
    assert m['tip'] == m['bad'] and m['warn'] != 'none', m
    assert m['bg'] == 'rgb(192, 57, 43)', m
    pg.keyboard.press('Control+A')
    pg.keyboard.type('36S VD 64008 86422')
    attendre(fr, '!DGE.ed.box.classList.contains("bad")', 'le rouge retiré')
    pg.keyboard.press('Control+A')
    pg.keyboard.type('XYZ 12')
    pg.keyboard.press('Enter')
    closed(fr)
    value_is(fr, 'nav.3.coord', 'XYZ 12')
    assert pg.errs == []


LINKED_CALC = [
    ('cap lié', td('nav', 2, 2)), ('distance liée', td('nav', 2, 3)), ('emport du FC', BOX % 'fuel' + ' .dc-lo'),
    ('canal d’une rangée du groupe', BOX % 'radio' + ' tbody tr >> nth=2 >> td >> nth=0'),
]


@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_calculated_values_open_nothing(browser, lang):
    """une valeur calculée n'ouvre ni champ ni section ; la bulle dit où la changer, contour pointillé ; elle part au clic suivant, à Échap, au redessin ; le plein écran reste"""
    pg, fr = open_dg(browser, 1280, 800, lang=lang)
    want = 'Valeur calculée — elle se change dans l’éditeur, par le titre de la boîte' if lang == 'fr' else 'Calculated value — change it in the editor, from the box title'
    for why, sel in LINKED_CALC:
        assert calc_value(fr, sel, why) == want
        pg.keyboard.press('Escape')
        calc_gone(fr, 'Échap')
    calc_value(fr, LINKED_CALC[0][1], 'cap')
    fr.locator(td('nav', 3, 1)).click()
    attendre(fr, '!DGE.calc && !!DGE.ed', 'la bulle retirée par le clic suivant')
    pg.keyboard.press('Escape')
    closed(fr)
    calc_value(fr, LINKED_CALC[0][1], 'cap')
    fr.evaluate('() => renderAll(true)')
    calc_gone(fr, 'le redessin')
    go_full(fr)
    calc_value(fr, td('nav', 2, 2), 'plein écran')
    pg.keyboard.press('Escape')
    calc_gone(fr, 'Échap en plein écran')
    assert fr.evaluate('() => DG_FULL'), 'le premier Échap retire la bulle seulement'
    assert pg.errs == []


def test_a_box_title_opens_its_section(browser):
    """le titre d'une boîte ouvre sa section dans l'éditeur, sans champ sur place, sans bulle, sans changer l'état ; en plein écran il rend d'abord l'éditeur"""
    pg, fr = open_dg(browser, 1280, 800)
    n = fr.evaluate("() => document.querySelectorAll('#preview .dc-bh').length")
    assert n >= 8
    for i in range(n):
        fr.evaluate("() => { document.querySelectorAll('#ed-sections > details').forEach(d => { d.open = false; }); }")
        before = fr.evaluate(STATE)
        h = fr.locator('#preview .dc-bh').nth(i)
        h.scroll_into_view_if_needed()
        h.click()
        attendre(fr, "[...document.querySelectorAll('#ed-sections > details')].filter(d => d.open).length >= 1", 'une section ouverte par le titre %d' % i)
        assert fr.evaluate('() => document.querySelectorAll(".dge-ed, .dge-tip").length') == 0 and not fr.evaluate('() => !!DGE.calc')
        assert fr.evaluate(STATE) == before
    go_full(fr)
    fr.locator(BOX % 'nav' + ' .dc-bh').first.click()
    leave_full(fr)
    attendre(fr, "document.querySelector('#ed-sections > details[data-section=\"nav\"]').open", 'la section Navigation ouverte')
    assert pg.errs == []


def click_at(pg, x, y):
    """Un clic au point (px du cadre) : le cadre est un iframe du shell, le clic part de la page"""
    off = pg.evaluate("() => { const r = document.querySelector('#iframe-dg').getBoundingClientRect(); return [r.left, r.top]; }")
    pg.mouse.click(off[0] + x, off[1] + y)


def test_clicks_outside_the_text_open_the_nearest_value(browser):
    """sous les étapes de la Mission, dans le blanc à droite d'un n° de bord, dans la colonne du rang d'une ligne de Navigation, 2 px sous son bord haut : la valeur ouverte est celle que donne dx + 3 × dy"""
    pg, fr = open_dg(browser, 1280, 800)
    fr.locator(BOX % 'mission').scroll_into_view_if_needed()
    r = fr.evaluate("""() => { const b = document.querySelector('#preview section[data-block="mission"]').getBoundingClientRect(), s = document.querySelectorAll('#preview section[data-block="mission"] .dc-steps > li'), l = s[s.length - 1].getBoundingClientRect(); return [b.left + b.width * 0.9, Math.min(b.bottom - 3, l.bottom + 8), s.length]; }""")
    click_at(pg, r[0], r[1])
    attendre(fr, '!!DGE.ed', 'une valeur ouverte sous les étapes')
    assert fr.evaluate('() => DGE.ed.paths[0]') == 'mission.execution.%d' % (r[2] - 1), fr.evaluate('() => DGE.ed.paths')
    pg.keyboard.press('Escape')
    closed(fr)
    fr.locator(BOX % 'crew').scroll_into_view_if_needed()
    r = fr.evaluate("""() => { const t = document.querySelector('#preview section[data-block="crew"] tbody').children[1], c = t.children[3].getBoundingClientRect(), b = document.querySelector('#preview section[data-block="crew"]').getBoundingClientRect(); return [(c.right + b.right) / 2, c.top + c.height / 2]; }""")
    click_at(pg, r[0], r[1])
    attendre(fr, '!!DGE.ed', 'une valeur ouverte à droite du n° de bord')
    assert fr.evaluate('() => DGE.ed.paths[0]') == 'gs:u.1.onboard', fr.evaluate('() => DGE.ed.paths')
    pg.keyboard.press('Escape')
    closed(fr)
    fr.locator(BOX % 'nav').scroll_into_view_if_needed()
    r = fr.evaluate("""() => { const t = document.querySelector('#preview section[data-block="nav"] tbody').children, c = t[3].children[0].getBoundingClientRect(); return [c.left + c.width / 2, t[3].getBoundingClientRect().top + 2]; }""")
    assert fr.evaluate("([x, y]) => { const e = document.elementFromPoint(x, y); return !!e && e.closest('td') === document.querySelector('#preview section[data-block=\"nav\"] tbody').children[3].children[0]; }", r), 'le point est dans la colonne du rang, qui n’est pas une valeur'
    click_at(pg, r[0], r[1])
    attendre(fr, '!!DGE.ed', 'une valeur ouverte depuis la colonne du rang')
    assert fr.evaluate('() => DGE.ed.paths[0]') == 'nav.3.name', fr.evaluate('() => DGE.ed.paths')
    pg.keyboard.press('Escape')
    closed(fr)
    assert pg.errs == []


def test_every_box_background_opens_a_value_or_a_calculated_one(browser):
    """un clic dans le coin bas-droit de chaque boîte (bandeau, en-tête, blocs) ouvre une valeur sur place ou la bulle d'une valeur calculée, jamais l'éditeur"""
    pg, fr = open_dg(browser, 1280, 800)
    n = fr.evaluate("() => document.querySelectorAll('#preview .dc-block, #preview .dc-head, #preview .dc-top').length")
    assert n >= 10
    seen = {'edit': 0, 'calc': 0}
    for i in range(n):
        fr.evaluate('() => { dgeClose(false); dgeUncalc(); }')
        z = fr.locator('#preview .dc-block, #preview .dc-head, #preview .dc-top').nth(i)
        z.scroll_into_view_if_needed()
        box = z.bounding_box()
        z.click(position={'x': box['width'] - 4, 'y': box['height'] - 3})
        attendre(fr, '!!DGE.ed || !!DGE.calc', 'une valeur ouverte ou une valeur calculée (boîte %d)' % i)
        m = fr.evaluate("() => ({ ed: !!DGE.ed, inEditor: !!(document.activeElement && document.activeElement.closest('#editor')) })")
        assert not m['inEditor'], i
        seen['edit' if m['ed'] else 'calc'] += 1
    fr.evaluate('() => { dgeClose(false); dgeUncalc(); }')
    assert seen['edit'] > 0, seen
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


@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_free_card_cells(browser, lang):
    """Carte libre, fr et en : équipage avec indicatif, cap et distance saisis, postes radio propres (nom et canaux), emport saisi ; l'indicatif d'en-tête ; le type d'équipage en liste ; « Autre… » du type vers l'éditeur"""
    pg, fr = open_dg(browser, 1280, 800, lang=lang)
    free_card(fr)
    for sel, path, v in FREE_CELLS:
        try_cell(pg, fr, sel, path, v)
    try_value(pg, fr, '#preview .dc-cs >> nth=0', '[data-path="flight.callsign"]', 'ZULU 9', False)
    set_editor(fr, '[data-dg-type="0"]', other_option(fr, '[data-dg-type="0"]'), True)
    confirm_change(fr)
    attendre(fr, "!!document.querySelector('#preview section[data-block=\"crew\"] tbody tr td:nth-child(3)').textContent.trim()", 'le type posé, montré sur la carte')
    tipl = fr.evaluate("() => t('dg.edit.tipl')")
    try_value(pg, fr, td('crew', 0, 2), '[data-dg-type="0"]', None, True, tipl, True, back=False)
    open_value(fr, td('crew', 0, 2), True)
    fr.locator(PANEL + ' .tbm-opt').last.click()
    attendre(fr, '!DGE.ed && document.querySelectorAll(".tbm-panel, .dge-ed").length === 0 && !!document.activeElement.closest("#editor") && document.activeElement.matches("[data-dg-other=\\"0\\"]")', '« Autre… » du type : la saisie fermée, le focus sur le champ libre',
             lu='[!!DGE.ed, document.activeElement.outerHTML.slice(0, 80)]')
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
    typed = lambda k, path: '9%d' % (k + 1) if re.search(r'(altitude|course|distance|board|channel|gs)$', path) else '10:4%d:00' % (k + 1) if TOS_RE.match(path) else 'v%d' % (k + 1)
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
    """Tab et Maj+Tab sur une ligne de navigation liée : nom, altitude, vitesse, TOS (le cap et la distance liés sautés) ; en fin de ligne la saisie se ferme"""
    pg, fr = open_dg(browser, 1280, 800)
    tab_chain(pg, fr, td('nav', 3, 1), 'nav.3.name', ['nav.3.altitude', 'nav.3.gs', 'nav.3.tos'])
    tab_chain(pg, fr, td('nav', 4, 6), 'nav.4.tos', ['nav.4.gs', 'nav.4.altitude', 'nav.4.name'], back=True)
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
    open_cell(fr, td('nav', 2, 5), 'nav.2.gs')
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
    """Tab sur une ligne d'équipage (indicatif, pilote, n°), sur une ligne de navigation sans lien (nom, cap, distance, altitude, vitesse, TOS) et sur une ligne de canal (canal, usage, fréquence, modulation) ; Maj+Tab en sens inverse"""
    pg, fr = open_dg(browser, 1280, 800)
    free_card(fr)
    tab_chain(pg, fr, td('crew', 1, 0), 'crew.1.callsign', ['crew.1.pilot', 'crew.1.board'])
    tab_chain(pg, fr, td('crew', 1, 2), 'crew.1.board', ['crew.1.pilot', 'crew.1.callsign'], back=True)
    tab_chain(pg, fr, td('nav', 1, 1), 'nav.1.name', ['nav.1.course', 'nav.1.distance', 'nav.1.altitude', 'nav.1.speed', 'nav.1.tos'])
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
    """C4, règle 2 : la colonne VIT. et la piste ; largeur min(max(case, minW × échelle), boîte), le champ dans sa boîte, le bord gardé quand la borne le permet"""
    pg, fr = open_dg(browser, 1280, 800)
    for sel, path in ((td('nav', 3, 5), 'nav.3.gs'), (td('fields', 1, 3), 'fields.1.runway'), (td('nav', 3, 4), 'nav.3.altitude')):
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
    # la colonne VIT. est plus étroite que son minimum : le champ la déborde sans sortir de la boîte
    open_cell(fr, td('nav', 3, 5), 'nav.3.gs')
    r = rects(fr, '')
    assert r['f']['w'] > r['c']['w'] + 1 and r['f']['x'] + r['f']['w'] <= r['z']['x'] + r['z']['w'] + 1
    pg.keyboard.press('Escape')
    closed(fr)
    assert pg.errs == []


def test_hover_outlines_the_cell(browser):
    """sur une case simple, le contour entoure la case (2 px de marge horizontale, 1 px verticale, rayon 2 px) ; sur un titre le titre ; sur une valeur calculée sa valeur ; le contour suit la valeur sous le pointeur"""
    pg, fr = open_dg(browser, 1280, 800)
    cell = fr.locator(td('nav', 2, 1))
    cell.hover()
    attendre(fr, 'document.querySelectorAll(".dge-box").length === 1 && document.querySelectorAll(".dge-box .dge-pen").length === 1', 'le contour de la case posé')
    m = fr.evaluate("""() => { const b = document.querySelector('.dge-box'), a = document.querySelectorAll('#preview section[data-block="nav"] tbody tr')[2].children[1], br = dgeRect(b), ar = dgeRect(a);
      return { dx: ar.x - br.x, dy: ar.y - br.y, dw: br.w - ar.w, dh: br.h - ar.h, radius: b.style.borderRadius }; }""")
    assert abs(m['dx'] - 2) <= 1 and abs(m['dy'] - 1) <= 1 and abs(m['dw'] - 4) <= 1 and abs(m['dh'] - 2) <= 1 and m['radius'] == '2px', m
    fr.locator(td('nav', 2, 4)).hover()
    attendre(fr, 'document.querySelectorAll(".dge-box").length === 1 && DGE.hovA === document.querySelectorAll("#preview section[data-block=\\"nav\\"] tbody tr")[2].children[4]', 'le contour passé à la case voisine')
    fr.locator(td('nav', 2, 2)).hover()      # le cap lié, calculé : le contour de sa valeur, comme les autres
    attendre(fr, 'document.querySelectorAll(".dge-box").length === 1 && !!DGE.hovA && DGE.hovA.closest("td") === document.querySelectorAll("#preview section[data-block=\\"nav\\"] tbody tr")[2].children[2]', 'le contour du cap lié')
    fr.locator(BOX % 'nav' + ' .dc-bh').first.hover()      # le titre : le contour du titre
    attendre(fr, 'document.querySelectorAll(".dge-box").length === 1 && !!DGE.hovA && DGE.hovA.classList.contains("dc-bh")', 'le contour du titre')
    pg.mouse.move(2, 2)
    attendre(fr, 'document.querySelectorAll(".dge-box").length === 0', 'le survol retiré')
    assert pg.errs == []


def test_hover_follows_the_same_table_nested_anchor_and_once_per_frame(browser):
    """Le survol suit la table du clic : AGL ou MSL (ancre emboîtée) a son contour, l'altitude à côté le sien ; le calcul se fait au plus une fois par image, et seulement si le point a bougé"""
    pg, fr = open_dg(browser, 1280, 800)
    fr.locator(td('nav', 2, 4) + ' >> .alr').hover()
    attendre(fr, 'document.querySelectorAll(".dge-box").length === 1 && !!DGE.hovA && DGE.hovA.classList.contains("alr")', 'le contour de AGL ou MSL')
    fr.locator(td('nav', 2, 4)).hover(position={'x': 2, 'y': 2})
    attendre(fr, 'document.querySelectorAll(".dge-box").length === 1 && !!DGE.hovA && !DGE.hovA.classList.contains("alr")', 'le contour de l’altitude')
    n = fr.evaluate("""() => new Promise(done => {
      const raf = window.requestAnimationFrame; let calls = 0; window.requestAnimationFrame = f => { calls++; return raf.call(window, f); };
      const t = document.querySelector('#preview section[data-block="nav"] tbody tr:nth-child(3) td:nth-child(2)'), r = t.getBoundingClientRect();
      const mv = (x, y) => t.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, clientX: x, clientY: y, pointerType: 'mouse' }));
      for (let k = 0; k < 25; k++) mv(r.left + 2 + k % 7, r.top + 3);
      const first = calls;
      requestAnimationFrame(() => requestAnimationFrame(() => { const before = calls; mv(DGE.mp.x, DGE.mp.y); mv(DGE.mp.x, DGE.mp.y); window.requestAnimationFrame = raf; done([first, calls - before]); }));
    })""")
    assert n[0] <= 1 and n[1] == 0, n
    assert pg.errs == []


def test_a_list_opens_in_the_colours_of_the_in_place_entry_and_other_goes_to_the_free_field(browser):
    """La liste est celle de la suite, aux couleurs de la saisie sur place (fond, texte, filet) ; « Autre… » ferme la liste et ouvre l'éditeur sur le champ libre du terrain (nom, piste)"""
    pg, fr = open_dg(browser, 1280, 800)
    for sel, row in ((td('fields', 0, 2), 0), (td('fields', 2, 3), 2)):
        open_value(fr, sel, True)
        m = fr.evaluate("""() => { const cs = getComputedStyle(document.querySelector('.tbm-panel.dge-list')), a = document.querySelector('.tbm-panel.dge-list .tbm-opt.active'), ac = a && getComputedStyle(a);
          return [cs.backgroundColor, cs.color, cs.borderTopColor, !!a && ac.backgroundColor, !!a && ac.color]; }""")
        assert m == ['rgb(251, 241, 210)', 'rgb(20, 19, 15)', 'rgb(192, 137, 42)', 'rgb(192, 137, 42)', 'rgb(20, 19, 15)'], m       # fond, texte, filet ambre, option active
        fr.locator(PANEL + ' .tbm-opt').last.click()
        attendre(fr, '!DGE.ed && document.querySelectorAll(".tbm-panel, .dge-ed").length === 0 && document.activeElement.classList.contains("af-free") && !!document.activeElement.closest("#editor")', 'la liste fermée, l’éditeur sur le champ libre',
                 lu='[!!DGE.ed, document.activeElement.className]')
        assert fr.evaluate("(i) => i !== 0 || curCard().fields[i].icao === ''", row), 'comme « Autre… » du nom dans l’éditeur : l’OACI est vidé'
        fr.evaluate('() => { document.activeElement.blur(); }')
    assert pg.errs == []


def test_linked_card_radios_page(browser):
    """La page Radios d'une carte liée : tous les canaux des postes du groupe cochés et leurs rangées montrées ; l'usage et la fréquence d'un canal de la deuxième colonne s'ouvrent sur place, même état que l'éditeur"""
    pg, fr = open_dg(browser, 1280, 800)
    ok = fr.evaluate("""() => { const c = curCard(), f = dgFlightOf(c), keys = [];
      dgRadioModel(f).forEach(m => m.posts.forEach(po => { DG_UI.free[m.type + '|' + po.r] = true; po.rows.forEach(r => keys.push(dgRsKey(m.type, po.r, r.c))); }));
      const ok = dgPut(c.gsId, nf => { const o = gsIsObj(nf.radioPrint) ? nf.radioPrint : gsPrintNorm(c.radioSel); keys.forEach(k => { const cur = gsIsObj(o[k]) ? o[k] : { on: false, label: '', mod: '' }; cur.on = true; if (!cur.label) cur.label = 'U' + k.split('|').slice(1).join('.'); o[k] = cur; }); nf.radioPrint = o; });
      touch(); renderAll(true); renderEditor(true); return ok; }""")
    assert ok
    attendre(fr, "!!document.querySelector('#preview .dc-rposte') && dgMeasurable() && !DG_UI.needLayout && !!document.querySelector('#editor [data-rs=\"Mi-24P|1|9\"][data-rk=\"label\"]')", 'la page Radios et les cases de ses canaux', delai=30000)
    row = '#preview .dc-rposte >> nth=0 >> .dc-radio3 >> nth=1 >> tbody tr >> nth=1 >> td >> nth=%d'
    tipgc = fr.evaluate("() => t('dg.edit.tipgc')")
    try_value(pg, fr, row % 1, '[data-rs="Mi-24P|1|9"][data-rk="label"]', 'VOIE X', False, tipgc)
    try_value(pg, fr, row % 2, '[data-gs="f.Mi-24P|1|9"]', '141.250', False, tipgc, back=False)       # une fréquence vidée n'est plus une clé absente
    assert pg.errs == []


def test_choosing_the_chosen_option_closes_and_a_click_on_the_field_keeps_the_list(browser):
    """Re-choisir l'option déjà choisie (Entrée sur l'option active, ou un clic sur elle) ferme la saisie sans rien écrire ni émettre de change dans l'éditeur ; un appui sur le champ lui-même ne ferme pas la saisie"""
    pg, fr = open_dg(browser, 1280, 800)
    fr.evaluate("() => { window.__chg = 0; document.querySelectorAll('#editor select').forEach(e => e.addEventListener('change', () => { window.__chg++; })); }")
    before = fr.evaluate(STATE)
    for sel in ('#preview .dc-top > span >> nth=0', td('fields', 0, 2)):
        open_value(fr, sel, True)           # Entrée sur l'option active à l'ouverture : la valeur courante
        pg.keyboard.press('Enter')
        closed(fr, 'la saisie fermée par Entrée sur l’option courante')
        assert fr.evaluate('() => document.querySelectorAll(".tbm-panel").length') == 0
        open_value(fr, sel, True)           # un clic sur l'option courante
        cur = fr.evaluate("() => DGE.ed.inputs[0].options[DGE.ed.inputs[0].selectedIndex].textContent.trim()")
        fr.locator(PANEL + ' .tbm-opt').filter(has=fr.locator('.tbm-txt', has_text=cur)).first.click()
        closed(fr, 'la saisie fermée par un clic sur l’option courante')
    assert fr.evaluate('() => window.__chg') == 0, 'aucun change dans l’éditeur'
    assert fr.evaluate(STATE) == before
    open_value(fr, '#preview .dc-pill >> nth=0', True)
    fr.locator('.dge-ed .tbm-trigger').click(force=True)
    attendre_images(fr, 3)
    attendre(fr, '!!DGE.ed', 'la saisie reste ouverte après un appui sur le champ', lu='[!!DGE.ed, document.querySelectorAll(".dge-ed").length]')
    pg.keyboard.press('Escape')
    closed(fr)
    assert fr.evaluate(STATE) == before and pg.errs == []


def test_an_outside_click_validates_a_list_and_tab_skips_lists(browser):
    """Un clic hors de la liste la valide sans changement ; Tab et Maj+Tab sautent la liste du type de la ligne liée (indicatif, pilote, [type], n° de bord)"""
    pg, fr = open_dg(browser, 1280, 800)
    before = fr.evaluate(STATE)
    open_value(fr, td('crew', 1, 2), True)
    pg.mouse.click(5, 5)
    attendre(fr, '!DGE.ed && document.querySelectorAll(".tbm-panel").length === 0', 'la liste fermée par le clic au dehors')
    assert fr.evaluate(STATE) == before
    open_cell(fr, td('crew', 1, 1), 'crew.1.pilot')
    pg.keyboard.press('Tab')
    attendre(fr, '!!DGE.ed && DGE.ed.paths[0] === "gs:u.1.onboard" && !!document.activeElement.closest(".dge-ed")', 'Tab saute la liste du type', lu='DGE.ed && DGE.ed.paths')
    pg.keyboard.press('Shift+Tab')
    attendre(fr, '!!DGE.ed && DGE.ed.paths[0] === "crew.1.pilot" && !!document.activeElement.closest(".dge-ed")', 'Maj+Tab saute la liste du type', lu='DGE.ed && DGE.ed.paths')
    pg.keyboard.press('Escape')
    closed(fr)
    assert fr.evaluate(STATE) == before and pg.errs == []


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
    """C5 : l'échelle (1 920 : 1,5 ; au doigt sous 720 px : 0,62, la taille d'ouverture ; sinon la place sur 1 000), les zones cachées, aria-pressed, rien d'écrit, le bouton (34 ou 44 px, à 12 px des bords ; au doigt sous 720 px, en plein écran, la sortie de la barre le remplace), Échap rend l'éditeur"""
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
    want = 0.62 if touch else round(max(0.2, min(1.5, s1['avail'] / 1000)), 4)
    assert abs(s1['s'] - want) < 0.0006 and (cap is None or s1['s'] == cap), (s1, want)
    if touch:
        assert s1['tabs'] == 'none'
    else:
        assert s1['editor'] == 'none' and s1['split'] == 'none' and s1['wrapW'] >= w - 2
    assert s1['cols'] == s0['cols'] and s1['keys'] == s0['keys'], 'rien n’est écrit'
    if touch:
        assert not fr.locator('#dg-full-btn').is_visible() and fr.locator('.az-bar [data-az="exit"]').is_visible(), 'la sortie de la barre remplace le bouton de la page'
    else:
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
    pg, fr = open_dg(browser, 1920, 1080, shell=True)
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
    """Échap dans une case : la case annulée, le plein écran reste ; menu ouvert puis Échap : le menu se ferme, le plein écran reste ; un clic sur un cap lié : la bulle, le plein écran reste ; sur le titre : retour à l'éditeur, section ouverte"""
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
    # un clic sur un cap lié (calculé) : la bulle, le plein écran reste ; sur le titre : retour à l'éditeur, section ouverte
    fr.locator(td('nav', 2, 2)).click()
    attendre(fr, '!!DGE.calc', 'la bulle du cap lié')
    assert fr.evaluate('() => DG_FULL')
    fr.locator(BOX % 'nav' + ' .dc-bh').first.click()
    leave_full(fr)
    attendre(fr, "document.querySelector('#ed-sections > details[data-section=\"nav\"]').open && !!document.activeElement.closest('#ed-sections > details[data-section=\"nav\"]')",
             'la section Navigation ouverte, le focus dedans', lu='document.activeElement.tagName')
    assert fr.evaluate("() => getComputedStyle(document.getElementById('editor')).display") != 'none'
    assert fr.evaluate(NOEDIT) == 0 and not fr.evaluate('() => !!DGE.calc') and fr.evaluate(DOC) == before      # le contour de survol peut rester sous le pointeur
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
    for key, fr, en in (('dg.edit.calc', 'Valeur calculée — elle se change dans l’éditeur, par le titre de la boîte', 'Calculated value — change it in the editor, from the box title'),
                        ('dg.edit.toEditor', '↗ ouvrir dans l’éditeur', '↗ open in the editor'),
                        ('dg.edit.tipl', '↑ ↓ : choisir · Entrée : valider · Échap : annuler', '↑ ↓: choose · Enter: confirm · Esc: cancel'),
                        ('dg.edit.tipg', 'Champ du groupe, partagé avec le Flight Configurator · Entrée : valider · Échap : annuler', 'Group field, shared with the Flight Configurator · Enter: confirm · Esc: cancel'),
                        ('dg.edit.tipgc', 'Champ du groupe, partagé avec le Flight Configurator · Entrée : valider · Tab : case suivante · Échap : annuler', 'Group field, shared with the Flight Configurator · Enter: confirm · Tab: next cell · Esc: cancel'),
                        ('dg.edit.tipc', 'Entrée : valider · Tab : case suivante · Échap : annuler', 'Enter: confirm · Tab: next cell · Esc: cancel'),
                        ('dg.full', 'Datacard sur toute la fenêtre', 'Datacard on the whole window'),
                        ('dg.fullOff', 'Revenir à l’éditeur (Échap)', 'Back to the editor (Esc)')):
        assert entries(key) == [fr, en], key
    pat = r"const %s_FULL_ICON\s*=\s*\{\s*on:\s*'(.*?)'\s*,\s*off:\s*'(.*?)'\s*\}"
    icon, mine = re.search(pat % 'RP', rp, flags=re.S), re.search(pat % 'DG', dg, flags=re.S)
    assert icon and mine and icon.groups() == mine.groups()
    fm = (ROOT / 'dist' / 'dcs_field_manual.html').read_text(encoding='utf-8').replace('\u202f', ' ').replace('\u00a0', ' ')       # la typographie française du manuel : espaces fines et insécables
    for frag in ('un clic n’importe où dans une boîte de la datacard ouvre sur place la valeur la plus proche, sur son texte ou à côté',
                 'une liste à choix s’ouvre en liste sur la case. Entrée valide, Échap annule, Tab passe à la case suivante de la ligne, et l’éditeur suit. Une valeur calculée ne s’ouvre pas : une bulle dit où la changer. Le titre d’une boîte ouvre sa section dans l’éditeur, pour ajouter, retirer ou déplacer une ligne.',
                 'a click anywhere in a box of the datacard opens the nearest value in place, on its text or beside it',
                 'a choice list opens as a list on the cell. Enter confirms, Esc cancels, Tab moves to the next cell of the row, and the editor follows. A calculated value does not open: a tooltip says where to change it. The title of a box opens its section in the editor, to add, remove or move a row.',
                 'Le bouton en haut à gauche de l’aperçu donne à la datacard toute la fenêtre ; le même bouton ou Échap rend l’éditeur.',
                 'The button at the top left of the preview gives the datacard the whole window; the same button or Esc brings the editor back.',
                 'masque l’éditeur : la datacard prend toute la fenêtre, plus grande sur un grand écran ; le même bouton ou Échap rend l’éditeur.',
                 'hides the editor: the datacard takes the whole window, larger on a big screen; the same button or Esc brings the editor back.'):
        assert frag in fm, frag
