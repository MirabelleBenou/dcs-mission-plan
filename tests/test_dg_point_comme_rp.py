"""Au Datacard Generator, un point de la route se saisit comme au Route Planner, vitesse comprise ; la vitesse remplace la note au tableau (lot mp-dg-point-comme-rp).
Au navigateur (le shell construit, chromium, aucun réseau ; 1 280 × 860 à la souris et 390 × 844 au doigt) : la même route aux deux outils, la vitesse d'un point, la vitesse par défaut, l'unité de la carte,
le tableau dans ses quatre affichages, la note gardée au document, la largeur du téléphone. Les contrôles passent par le DOM, jamais par une capture."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from banc_attente import attendre, attendre_outil, attendre_shell  # noqa: E402
from banc_stockage import reopen  # noqa: E402
from test_route_heures import browser, dg_show, dg_type, nav_open, needs_pw, open_dg, open_rp, route_open, shell, tm_lock, tm_type  # noqa: E402,F401
from test_import_travail import importer_une_carte, prepare_origine  # noqa: E402

SIZES = [pytest.param(1280, 860, False, id='1280'), pytest.param(390, 844, True, id='390')]
ROUTE = "() => rwReadSet().routes[rwReadSet().active].points"
SPEEDS = "() => rwReadSet().routes[rwReadSet().active].points.map(p => [p.gs === undefined ? null : p.gs, p.gsLock === true, p.gsAuto === true])"
GSDEF = "() => rwReadState().groundSpeed"

# Les champs d'un point, dans l'ordre de l'écran : [rôle, valeur] ; les listes au thème ont un bouton devant le <select>, qui ne compte pas
ROWS = """(sel) => [...document.querySelectorAll(sel)].map(b => [...b.querySelectorAll('.pt-row > *, .pt-row .gs-wrap > *, .pt-pos > input, .pt-tm > input, .pt-tm > button, .pt-tm > .pt-role')]
  .filter(e => !e.classList.contains('tbm-trigger') && !e.classList.contains('gs-wrap'))
  .map(e => e.matches('.pt-num') ? ['num', e.textContent] : e.matches('.pt-role') ? ['role', e.textContent] : e.matches('.pt-del') ? ['del', e.textContent]
    : e.matches('.gs-lock') ? ['gslock', e.disabled + ' ' + e.classList.contains('on')] : e.matches('.tm-lock') ? ['tmlock', e.disabled + ' ' + e.getAttribute('aria-pressed')]
    : [e.tagName + (e.disabled ? ' off' : ''), e.value]))"""
HEADS = "(sel) => [...document.querySelectorAll(sel)].map(h => [...h.children].map(c => c.textContent))"
# les largeurs des colonnes fixes de la rangée (le nom, qui prend le reste, mis à part)
WIDTHS = """(sel) => [...document.querySelectorAll(sel)].slice(1, 3).map(r => [...r.children].filter(e => getComputedStyle(e).display !== 'none' && e.tagName !== 'SELECT' && !e.matches('[data-k="name"], [data-path$=".name"]'))
  .map(e => Math.round(e.getBoundingClientRect().width)))"""


def same_route_with_times(pg):
    """L'exemple : la route du Route Planner avec une vitesse, des heures et un verrou ; rend le cadre du Route Planner"""
    fr = open_rp(pg)
    nav_open(fr)
    tm_type(fr, pg, 0, '09:45')
    tm_type(fr, pg, 4, '10:17')
    tm_lock(fr, 4)
    route_open(fr)
    f = fr.locator('#pts .pt-row[data-i="2"] input[data-k="gs"]')
    f.scroll_into_view_if_needed()
    f.fill('130')
    f.press('Tab')
    attendre(fr, 'S.points[2].gs > 0', 'la vitesse du point 2 saisie au Route Planner')
    return fr


def untenable(pg):
    """Deux heures verrouillées que la marge de 15 % ne tient pas (le Décollage à 09:45, le point 4 à 10:17, le point 2 à 130) ; rend le cadre du Route Planner"""
    fr = open_rp(pg)
    nav_open(fr)
    tm_type(fr, pg, 0, '09:45')
    tm_lock(fr, 0)
    tm_type(fr, pg, 4, '10:17')
    tm_lock(fr, 4)
    route_open(fr)
    f = fr.locator('#pts .pt-row[data-i="2"] input[data-k="gs"]')
    f.scroll_into_view_if_needed()
    f.fill('130')
    f.press('Tab')
    attendre(fr, 'S.points[2].gs > 0', 'la vitesse du point 2 saisie au Route Planner')
    return fr


def nav_dg(pg):
    dg = open_dg(pg)
    dg_show(dg, 'nav')
    return dg


def gs(dg, i):
    return dg.locator('#editor [data-path="nav.%d.gs"]' % i)


def shown(dg, i):
    """[valeur, classe de vitesse, en italique, en gras] du champ VIT. du point i"""
    return dg.evaluate("""(i) => { const e = document.querySelector('#editor [data-path="nav.' + i + '.gs"]'), s = getComputedStyle(e);
      return [e.value, ['gs-dflt', 'gs-own', 'gs-auto', 'gs-err'].filter(n => e.classList.contains(n)).join(' '), s.fontStyle === 'italic', s.fontWeight === '700']; }""", i)


def tos(dg):
    return dg.evaluate("() => [...document.querySelectorAll('#editor [data-path$=\".tos\"]')].map(e => e.value)")


def put(dg, pg, i, text):
    f = gs(dg, i)
    f.scroll_into_view_if_needed()
    f.click()
    pg.keyboard.press('Control+A')
    pg.keyboard.type(text) if text else pg.keyboard.press('Backspace')
    pg.keyboard.press('Tab')


@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_the_same_route_has_the_same_fields_in_the_same_order_in_both_tools(browser, w, h, touch):
    pg = shell(browser, w, h, touch)
    fr = same_route_with_times(pg)
    rp_rows = fr.evaluate(ROWS, '#pts .pt-blk')
    rp_heads = fr.evaluate(HEADS, '#pts .pt-head')
    rp_widths = fr.evaluate(WIDTHS, '#pts .pt-row')
    rp_def = fr.evaluate("() => document.getElementById('gs-def').value")
    dg = nav_dg(pg)
    dg_rows = dg.evaluate(ROWS, '#editor .li.pt-blk')
    assert len(dg_rows) == 6 == len(rp_rows)
    for i, (a, b) in enumerate(zip(rp_rows, dg_rows)):
        # au Route Planner le n° est un bouton, au DG un simple texte : même valeur
        assert a == b, (i, a, b)
    assert dg.evaluate(HEADS, '#editor .pt-head') == rp_heads
    got = dg.evaluate(WIDTHS, '#editor .pt-row')
    if w > 520:       # les mêmes colonnes fixes ; le nom prend le reste (le panneau de l'éditeur n'a pas la largeur de celui du Route Planner)
        assert got == rp_widths
    else:             # sur deux lignes : n° et croix de 44 px, l'altitude, la vitesse et la référence en 1, 1,5 et 1, des deux côtés ; 2 px d'écart au plus d'un outil à l'autre
        assert all(r[0] == r[-1] == 44 and abs(r[1] - r[3]) <= 1 and abs(r[2] - 1.5 * r[1]) <= 1.5 for r in got + rp_widths), (got, rp_widths)
        assert all(abs(x - y) <= 2 for a, b in zip(got, rp_widths) for x, y in zip(a, b)), (got, rp_widths)
    assert dg.evaluate("() => document.querySelector('#editor [data-gsdef]').value") == rp_def
    # ni flèches, ni note, ni cadre autour d'un point
    assert dg.evaluate("() => [document.querySelectorAll('#editor [data-list=\"nav\"][data-act=\"up\"], #editor [data-list=\"nav\"][data-act=\"down\"]').length, document.querySelectorAll('#editor [data-path$=\".note\"][data-path^=\"nav.\"]').length, getComputedStyle(document.querySelector('#editor .li.pt-blk')).borderTopStyle]") == [0, 0, 'none']
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_a_speed_typed_here_is_at_the_route_planner_with_the_rules_of_the_route_planner(browser, w, h, touch):
    pg = shell(browser, w, h, touch)
    fr = open_rp(pg)
    nav_open(fr)
    tm_type(fr, pg, 0, '09:45')
    dg = nav_dg(pg)
    base = shown(dg, 2)
    assert base[1] == 'gs-dflt' and not base[2] and not base[3]
    assert dg.evaluate("() => document.querySelector('#editor .li.pt-blk[data-i=\"0\"] [data-k=\"gs\"]').value") == '\u2014'
    before = tos(dg)
    put(dg, pg, 2, '150')
    attendre(dg, "Math.abs(rwReadSet().routes[rwReadSet().active].points[2].gs - 150 * (dgU.distance === 'nm' ? 1.852 : 1)) < 0.01", 'la vitesse 150 au point 2')
    assert shown(dg, 2) == ['150', 'gs-own', False, True]
    after = tos(dg)
    assert after[:2] == before[:2] and all(x != y for x, y in zip(after[2:], before[2:])), (before, after)       # les heures des points suivants la suivent
    assert after == dg.evaluate("() => { const rt = dgRTcalc(curCard()); return rt.tm.t.map(x => rtmClock(x)); }")
    assert dg.evaluate("() => document.querySelector('#preview table.dc-nav tbody tr:nth-child(3)').children[5].textContent") == '150'
    # la même au Route Planner
    fr = open_rp(pg)
    route_open(fr)
    attendre(fr, "document.querySelector('#pts .pt-row[data-i=\"2\"] input[data-k=\"gs\"]').value === '150'", 'le Route Planner montre 150')
    # vidée : la vitesse par défaut revient
    dg = nav_dg(pg)
    put(dg, pg, 2, '')
    attendre(dg, "rwReadSet().routes[rwReadSet().active].points[2].gs === undefined", 'la vitesse vidée')
    assert shown(dg, 2) == base and tos(dg) == before
    # le cadenas : la vitesse par défaut s'écrit et se verrouille, puis se libère
    lock = dg.locator('#editor .li.pt-blk[data-i="2"] .gs-lock')
    lock.scroll_into_view_if_needed()
    lock.click()
    attendre(dg, "rwReadSet().routes[rwReadSet().active].points[2].gsLock === true", 'la vitesse verrouillée')
    assert dg.evaluate(SPEEDS)[2][0] > 0 and shown(dg, 2)[1] == 'gs-own'
    assert dg.evaluate("() => { const b = document.querySelector('#editor .li.pt-blk[data-i=\"2\"] .gs-lock'); return [b.classList.contains('on'), b.getAttribute('aria-label')]; }") == [True, 'Déverrouiller la vitesse']
    lock.click()
    attendre(dg, "rwReadSet().routes[rwReadSet().active].points[2].gsLock === undefined", 'la vitesse libérée')
    # une saisie hors règle n'écrit rien, le champ reprend la valeur en quittant
    stored = dg.evaluate(SPEEDS)
    f = gs(dg, 3)
    f.fill('abc')
    f.press('Tab')
    assert dg.evaluate(SPEEDS) == stored and gs(dg, 3).input_value() == base[0]
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_a_speed_computed_from_two_times_is_in_amber_italics(browser, w, h, touch):
    pg = shell(browser, w, h, touch)
    fr = open_rp(pg)
    route_open(fr)
    d = fr.locator('#gs-def')
    d.scroll_into_view_if_needed()
    d.fill('')                                                             # aucune vitesse par défaut : deux heures donnent la vitesse des branches entre elles
    d.press('Tab')
    nav_open(fr)
    tm_type(fr, pg, 0, '09:45'); tm_lock(fr, 0)
    tm_type(fr, pg, 3, '10:15'); tm_lock(fr, 3)
    dg = nav_dg(pg)
    v = shown(dg, 2)
    assert v[0].isdigit() and v[1:3] == ['gs-auto', True], v
    assert dg.evaluate(SPEEDS)[2][2] is True
    assert shown(dg, 5)[1] == 'gs-err'                                     # au-delà de la dernière heure : sans vitesse, en rouge
    assert dg.evaluate("() => document.querySelector('#preview table.dc-nav tbody tr:nth-child(6)').children[5].textContent") == '\u2014'
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_the_default_speed_is_one_value_for_both_tools(browser, w, h, touch):
    pg = shell(browser, w, h, touch)
    fr = open_rp(pg)
    keep = fr.evaluate("() => { const s = JSON.parse(JSON.stringify(rwReadState())); delete s.groundSpeed; delete s.points; return JSON.stringify(s); }")
    dg = nav_dg(pg)
    before = dg.evaluate("() => document.querySelector('#preview table.dc-nav tbody tr:nth-child(3)').children[5].textContent")
    d = dg.locator('#editor [data-gsdef]')
    d.scroll_into_view_if_needed()
    d.fill('100')
    d.press('Tab')
    attendre(dg, "Math.abs(rwReadState().groundSpeed - 100 * (dgU.distance === 'nm' ? 1.852 : 1)) < 0.01", 'la vitesse par défaut 100', lu='rwReadState().groundSpeed')
    assert shown(dg, 2)[:2] == ['100', 'gs-dflt'] and before != '100'
    assert dg.evaluate("() => document.querySelector('#preview table.dc-nav tbody tr:nth-child(3)').children[5].textContent") == '100'
    fr = open_rp(pg)
    route_open(fr)
    attendre(fr, "document.getElementById('gs-def').value === '100'", 'le Route Planner montre 100')
    assert fr.evaluate("() => { const s = JSON.parse(JSON.stringify(rwReadState())); delete s.groundSpeed; delete s.points; return JSON.stringify(s); }") == keep       # aucun autre réglage du Route Planner n'a bougé
    r = fr.locator('#gs-def')
    r.scroll_into_view_if_needed()
    r.fill('90')
    r.press('Tab')
    dg = nav_dg(pg)
    attendre(dg, "document.querySelector('#editor [data-gsdef]').value === '90'", 'le Datacard Generator montre 90')
    assert shown(dg, 2)[:2] == ['90', 'gs-dflt']
    d = dg.locator('#editor [data-gsdef]')
    d.fill('')
    d.press('Tab')
    attendre(dg, "rwReadState().groundSpeed === 0", 'aucune vitesse par défaut')
    assert shown(dg, 2)[0] == ''
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_the_speed_unit_follows_the_distance_of_the_card(browser, w, h, touch):
    pg = shell(browser, w, h, touch)
    dg = nav_dg(pg)
    put(dg, pg, 2, '150')
    kmh = dg.evaluate("() => rwReadSet().routes[rwReadSet().active].points[2].gs")
    for unit, label, head in (('km', 'Vit. km/h', 'VIT km/h'), ('nm', 'Vit. kt', 'VIT kt')):
        dg.evaluate("(u) => { dgUnitsSet(Object.assign({}, dgU, { distance: u })); renderEditor(true); renderPreview(); }", unit)
        dg_show(dg, 'nav')
        want = str(int(kmh / (1.852 if unit == 'nm' else 1) + 0.5))
        assert shown(dg, 2)[0] == want
        assert dg.evaluate("() => document.querySelector('#editor .pt-head').children[3].textContent") == label
        assert dg.evaluate("() => document.querySelector('#editor .gs-def-u').textContent") == ('kt' if unit == 'nm' else 'km/h')
        assert dg.evaluate("() => document.querySelector('#preview table.dc-nav thead tr').children[5].textContent") == head
        assert dg.evaluate("() => document.querySelector('#preview table.dc-nav tbody tr:nth-child(3)').children[5].textContent") == want
    assert pg.errs == []


TABLE = """() => { const t = document.querySelector('#preview table.dc-nav:not(.dc-refs)'), th = [...t.querySelectorAll('thead th')], page = t.closest('.dc-page');
  const box = t.getBoundingClientRect(), bl = t.closest('.dc-block').getBoundingClientRect();
  const cut = [...t.querySelectorAll('th, tbody td:not(.nm)')].filter(e => e.scrollWidth > e.clientWidth + 1).map(e => e.textContent);
  return { head: th.map(e => e.textContent), rows: [...t.querySelectorAll('tbody tr')].map(r => r.children.length), cut: cut, out: box.right > bl.right + 1, name: th[1].offsetWidth,
    cols: th.map(e => e.offsetWidth), over: [...page.querySelectorAll('.dc-block')].some(b => b.scrollWidth > b.clientWidth + 1) }; }"""


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_the_printed_table_has_a_speed_column_and_no_note_in_the_four_displays(browser, lang):
    pg = shell(browser, 1280, 860, lang=lang)
    dg = nav_dg(pg)
    # le pire : unités pieds et nœuds, référence AGL, altitude à cinq chiffres, vitesse à quatre
    dg.evaluate("() => { dgUnitsSet({ distance: 'nm', altitude: 'ft', fuel: dgU.fuel, mass: dgU.mass }); renderEditor(true); renderPreview(); }")
    dg_show(dg, 'nav')
    dg.evaluate("() => { const s = document.querySelector('#editor select[data-nref=\"2\"]'); s.value = 'AGL'; s.dispatchEvent(new Event('change', { bubbles: true })); }")
    dg_type(dg, pg, 'nav.2.altitude', '32000')
    put(dg, pg, 2, '2000')
    spd = 'VIT kt' if lang == 'fr' else 'SPD kt'
    for mode, n, at in (('course', 7, 5), ('diss', 9, 7), ('mgrs', 6, 4), ('dms', 6, 4)):
        dg.evaluate("(m) => { const s = document.querySelector('#editor select[data-path=\"navDisplay.mode\"]'); s.value = m; s.dispatchEvent(new Event('change', { bubbles: true })); }", mode)
        attendre(dg, "dgNavMode(curCard()) === arg && !!document.querySelector('#preview section[data-block=\"nav\"] tbody tr')", "l'affichage %s" % mode, arg=mode)
        r = dg.evaluate(TABLE)
        assert len(r['head']) == n and r['head'][at] == spd and 'NOTE' not in r['head'], (mode, r)
        assert all(x == n for x in r['rows']), (mode, r)
        assert r['cut'] == [] and r['out'] is False and r['over'] is False, (mode, r)
        assert dg.evaluate("(at) => [...document.querySelectorAll('#preview table.dc-nav:not(.dc-refs) tbody tr')].slice(0, 3).map(t => t.children[at].textContent)", at) == ['\u2014', dg.evaluate("() => document.querySelector('#editor [data-path=\"nav.1.gs\"]').value"), '2000']
        assert dg.evaluate("() => document.querySelector('#preview table.dc-nav tbody tr:nth-child(3) .alr') !== null")
        # les points de référence gardent leur note
        assert dg.evaluate("() => { const t = document.querySelector('#preview table.dc-refs'); return !t || [...t.querySelectorAll('thead th')].pop().textContent === 'NOTE'; }")
    assert pg.errs == []


@needs_pw
def test_a_note_typed_before_stays_in_the_document_after_an_edit_and_a_reload(browser):
    pg = shell(browser, 1280, 860)
    dg = nav_dg(pg)
    dg.evaluate("() => { const c = curCard(); c.nav[2].note = 'ANCIENNE NOTE'; c.nav.push({ name: '', course: '', distance: '', altitude: '', tos: '', note: 'NOTE SEULE', coord: '' }); persistState(); renderEditor(true); renderPreview(); }")
    rows = dg.evaluate("() => [...document.querySelectorAll('#preview table.dc-nav:not(.dc-refs) tbody tr:not(.dc-bl)')].length")
    assert rows == 6                                                       # la ligne qui n'avait qu'une note ne s'imprime plus
    assert 'ANCIENNE NOTE' not in dg.evaluate("() => document.getElementById('preview').textContent + document.getElementById('editor').textContent")
    dg_type(dg, pg, 'nav.2.name', 'RENOMME')
    put(dg, pg, 2, '140')
    attendre(dg, "curCard().nav[2].name === 'RENOMME' && rwReadSet().routes[rwReadSet().active].points[2].gs > 0", 'la carte modifiée')
    notes = "() => curCard().nav.map(l => l.note).filter(x => x)"
    assert dg.evaluate(notes) == ['ANCIENNE NOTE', 'NOTE SEULE']

    def back(page):
        attendre_shell(page, 60000)
        attendre_outil(page, 'dg', delai=30000)
    reopen(pg, back, outil='dg')
    dg = open_dg(pg)
    assert dg.evaluate(notes) == ['ANCIENNE NOTE', 'NOTE SEULE']
    assert pg.errs == []


@needs_pw
def test_on_a_phone_nothing_overflows_and_the_fields_are_44_px(browser):
    pg = shell(browser, 390, 844, True)
    dg = nav_dg(pg)
    r = dg.evaluate("""() => { const ed = document.getElementById('editor'), vw = document.documentElement.clientWidth;
      const out = [...ed.querySelectorAll('.pt-blk *, .gs-def-row *')].filter(e => { const b = e.getBoundingClientRect(); return b.width > 0 && (b.right > vw + 0.5 || b.left < -0.5); }).map(e => e.className);
      const small = [...ed.querySelectorAll('.pt-blk .pt-row .in, .pt-blk .pt-row .pt-num, .pt-blk .pt-del, .pt-blk .pt-pos .in, .pt-blk .pt-tm .in, .gs-def-row input')]
        .filter(e => e.getClientRects().length && e.getBoundingClientRect().height < 43.5).map(e => (e.getAttribute('data-path') || e.className) + ' ' + e.getBoundingClientRect().height);
      return { out: out, small: small, sx: [ed.scrollWidth - ed.clientWidth, document.documentElement.scrollWidth - vw] }; }""")
    assert r['out'] == [] and r['small'] == [] and r['sx'][0] <= 0 and r['sx'][1] <= 0, r
    assert pg.errs == []


GREY = """() => [...document.querySelectorAll('#editor .li.pt-blk')].map(b => ['gs', 'altRef'].map(k => { const e = b.querySelector('.pt-row [data-k="' + k + '"]'); return e ? (e.disabled ? e.value : 'saisie') : 'saisie'; }))"""
SPD_COL = "() => [...document.querySelectorAll('#preview table.dc-nav:not(.dc-refs) tbody tr:not(.dc-bl)')].map(r => r.children[r.children.length - 2].textContent)"


@needs_pw
def test_a_line_of_the_card_types_its_speed_as_free_text_and_keeps_the_reference_greyed(browser):
    pg = shell(browser, 1280, 860)
    dg = nav_dg(pg)
    add = dg.locator('#editor [data-act="add"][data-list="nav"]')
    add.scroll_into_view_if_needed()
    add.click()
    attendre(dg, "document.querySelectorAll('#editor .li.pt-blk').length === 7", 'une ligne de plus')
    g = dg.evaluate(GREY)
    assert g[6] == ['saisie', '\u2014'] and g[1] == ['saisie', 'saisie']
    assert dg.evaluate("() => { const b = document.querySelectorAll('#editor .li.pt-blk')[6]; return [[...b.children].map(c => c.className.split(' ')[0]), !!b.querySelector('.gs-lock'), !!curCard().nav[6].pid]; }") == [['pt-head', 'pt-row', 'pt-pos', 'ed-coord', 'pt-tm'], False, False]
    route = dg.evaluate(ROUTE)
    dg_type(dg, pg, 'nav.6.speed', '195')
    attendre(dg, "curCard().nav[6].speed === '195'", 'la vitesse de la ligne propre')
    assert dg.evaluate(SPD_COL)[6] == '195' and dg.evaluate(ROUTE) == route
    assert dg.evaluate("() => curCard().nav.filter(l => l.pid).every(l => !('speed' in l))")       # un point de la route n'écrit jamais speed
    # la route passe à un autre théâtre : ses points gardent la rangée, vitesse et référence grisées, et la position figée ; la ligne propre garde son texte, figé
    dg.evaluate("() => { const rs = JSON.parse(localStorage.getItem('route_set_v1')), st = JSON.parse(localStorage.getItem('route_state_v1')); rs.routes[rs.active].theatre = 'Caucasus'; st.theatre = 'Caucasus'; localStorage.setItem('route_set_v1', JSON.stringify(rs)); localStorage.setItem('route_state_v1', JSON.stringify(st)); dgSyncRoutes(); renderEditor(); renderPreview(); }")
    assert dg.evaluate("() => dgRouteInfo(curCard()).state") == 'other'
    g = dg.evaluate(GREY)
    assert all(x == ['\u2014', '\u2014'] for x in g[:6]) and g[6] == ['saisie', '\u2014'], g
    assert dg.evaluate("() => { const e = document.querySelector('#editor [data-path=\"nav.6.speed\"]'); return [e.value, e.readOnly]; }") == ['195', True]
    assert dg.evaluate("() => [...document.querySelectorAll('#editor .li.pt-blk .pt-del')].every(b => b.disabled) && [...document.querySelectorAll('#editor .li.pt-blk .pt-pos input')].every(e => e.readOnly || e.disabled)")
    assert pg.errs == []


@needs_pw
def test_an_imported_card_keeps_its_speeds_through_a_change_of_unit_and_a_reload(browser, tmp_path):
    pg = shell(browser, 1280, 860)
    dg = nav_dg(pg)
    sauvegarde, _vue, _rid = prepare_origine(dg)
    before = dg.evaluate(SPD_COL)
    assert before[0] == '\u2014' and all(v.isdigit() for v in before[1:]), before
    # ici la carte est en nœuds : la vitesse de la sauvegarde (km/h) est convertie avec la distance, à l'entier
    dg.evaluate("() => { dgUnitsSet(Object.assign({}, dgU, { distance: 'nm' })); renderEditor(true); renderPreview(); }")
    c = importer_une_carte(pg, dg, tmp_path, sauvegarde)
    want = [str(int(int(v) / 1.852 + 0.5)) for v in before[1:]]
    assert [l.get('speed') for l in c['nav']] == [None] + want and not any(l.get('pid') for l in c['nav'])
    assert dg.evaluate(SPD_COL) == ['\u2014'] + want
    dg_show(dg, 'nav')
    assert dg.evaluate("() => [...document.querySelectorAll('#editor [data-path$=\".speed\"]')].map(e => e.value)") == [''] + want
    # l'unité change ensuite : le texte de la ligne reste, comme sa distance et son altitude ; rechargée, la carte le porte encore
    dg.evaluate("() => { dgUnitsSet(Object.assign({}, dgU, { distance: 'km' })); renderEditor(true); renderPreview(); persistState(); }")

    def back(page):
        attendre_shell(page, 60000)
        attendre_outil(page, 'dg', delai=30000)
    reopen(pg, back, outil='dg')
    dg = open_dg(pg)
    assert dg.evaluate("() => doc.cards[doc.cards.length - 1].nav.map(l => l.speed || '')") == [''] + want
    assert pg.errs == []


ORDER = """() => [...document.querySelector('#editor details[data-section="nav"] .gs-def-row').parentNode.children].map(e => e.matches('.gs-def-row') ? 'defaut' : e.matches('[data-nav-red]') ? 'rouge'
  : e.matches('[data-nav-amb]') ? 'orange' : e.matches('.nav-pts') ? 'points' : e.matches('.nav-route') ? 'route' : '').filter(x => x)"""


@needs_pw
def test_the_route_banners_stand_under_the_default_speed_as_in_the_route_planner(browser):
    pg = shell(browser, 1280, 860)
    untenable(pg)
    dg = nav_dg(pg)
    want = ['route', 'defaut', 'rouge', 'points']
    assert dg.evaluate(ORDER) == want
    dg.evaluate("() => { renderEditor(true); }")
    dg_show(dg, 'nav')
    dg.evaluate("() => { syncNavEditor(true); }")       # la mise à jour sur place garde la même place
    assert dg.evaluate(ORDER) == want
    put(dg, pg, 1, '300')
    put(dg, pg, 1, '')
    assert dg.evaluate(ORDER) == want
    assert pg.errs == []


@needs_pw
def test_the_red_time_keeps_its_margin_in_the_four_displays(browser):
    pg = shell(browser, 1280, 860)
    untenable(pg)
    dg = nav_dg(pg)
    for mode in ('course', 'diss', 'mgrs', 'dms'):
        dg.evaluate("(m) => { const s = document.querySelector('#editor select[data-path=\"navDisplay.mode\"]'); s.value = m; s.dispatchEvent(new Event('change', { bubbles: true })); }", mode)
        attendre(dg, "dgNavMode(curCard()) === arg && !!document.querySelector('#preview table.dc-nav .tm-red')", "l'affichage %s" % mode, arg=mode)
        gap = dg.evaluate("() => { const e = document.querySelector('#preview table.dc-nav .tm-red'), t = e.closest('table'), R = t.getBoundingClientRect(); return (R.right - e.getBoundingClientRect().right) / (R.width / t.offsetWidth); }")
        assert gap >= 5, (mode, gap)
    assert pg.errs == []


MARGIN = "() => rwReadState().speedMargin"


def margin_at_dg(dg, pg, text):
    f = dg.locator('#editor [data-mgdef]')
    f.scroll_into_view_if_needed()
    f.click()
    pg.keyboard.press('Control+A')
    pg.keyboard.type(text) if text else pg.keyboard.press('Backspace')
    pg.keyboard.press('Tab')


@needs_pw
@pytest.mark.parametrize('w,h,touch', SIZES)
def test_the_speed_margin_is_one_value_for_both_tools(browser, w, h, touch):
    pg = shell(browser, w, h, touch)
    fr = open_rp(pg)
    nav_open(fr)
    dg = nav_dg(pg)
    assert dg.evaluate("() => [document.querySelector('#editor [data-mgdef]').value, document.querySelector('#editor .gs-mg label').textContent, !!document.querySelector('#editor .gs-def-row .gs-mg')]") == ['15', 'Marge (± %)', True]
    box = dg.evaluate("() => ['[data-gsdef]', '[data-mgdef]'].map(s => { const b = document.querySelector('#editor ' + s).getBoundingClientRect(); return [b.left, b.right, b.top]; })")
    assert (abs(box[0][2] - box[1][2]) < 1 and box[1][0] > box[0][1]) or box[1][2] > box[0][2], box       # à sa droite, ou dessous
    margin_at_dg(dg, pg, '32')
    attendre(dg, 'rwReadState().speedMargin === 32', 'la marge écrite')
    fr = open_rp(pg)
    attendre(fr, 'S.speedMargin === 32', 'la marge au Route Planner')
    nav_open(fr)
    assert fr.evaluate("() => document.getElementById('mg-def').value") == '32'
    f = fr.locator('#mg-def')
    f.scroll_into_view_if_needed()
    f.fill('8')
    f.press('Tab')
    attendre(fr, 'S.speedMargin === 8', 'la marge changée au Route Planner')
    dg = nav_dg(pg)
    attendre(dg, "document.querySelector('#editor [data-mgdef]').value === '8'", 'la marge au DG')
    assert dg.evaluate(MARGIN) == 8
    assert pg.errs == []


@needs_pw
def test_a_margin_out_of_bounds_or_empty_gives_back_the_margin_before(browser):
    pg = shell(browser, 1280, 860)
    dg = nav_dg(pg)
    margin_at_dg(dg, pg, '20')
    attendre(dg, 'rwReadState().speedMargin === 20', 'la marge 20')
    for text in ('60', '0', '', 'abc'):
        margin_at_dg(dg, pg, text)
        assert [dg.evaluate("() => document.querySelector('#editor [data-mgdef]').value"), dg.evaluate(MARGIN)] == ['20', 20], text
    margin_at_dg(dg, pg, '3')       # un chiffre de 1 à 5 attend la sortie du champ (il peut devenir 30 à 39)
    assert dg.evaluate(MARGIN) == 3
    assert pg.errs == []


@needs_pw
def test_apply_here_writes_the_speeds_that_apply_writes_at_the_route_planner(browser):
    def prepare(pg):
        fr = untenable(pg)
        fr.locator('#pts .pt-row[data-i="1"] .gs-lock').click()       # une branche verrouillée : « Appliquer » la laisse
        attendre(fr, 'S.points[1].gsLock === true', 'la vitesse du point 1 verrouillée')
        return fr

    # au Route Planner
    pg = shell(browser, 1280, 860)
    fr = prepare(pg)
    nav_open(fr)
    f = fr.locator('#mg-def')
    f.scroll_into_view_if_needed()
    f.fill('45')
    f.press('Tab')
    route_open(fr)
    fr.locator('#pts-bans [data-apply]').first.click()
    attendre(fr, 'S.points[3].gs > 0', 'les vitesses appliquées au Route Planner')
    want = fr.evaluate(SPEEDS)
    pg.context.close()
    # au Datacard Generator, sur la même route
    pg = shell(browser, 1280, 860)
    prepare(pg)
    dg = nav_dg(pg)
    assert dg.evaluate("() => [!!document.querySelector('#editor [data-nav-red]'), document.querySelectorAll('#editor [data-apply]').length]") == [True, 0]
    margin_at_dg(dg, pg, '45')
    attendre(dg, "!document.querySelector('#editor [data-nav-red]') && !!document.querySelector('#editor [data-apply]')", "l'heure hors marge passe à l'orange")
    before = [dg.evaluate(SPEEDS), tos(dg)]
    ap = dg.locator('#editor [data-apply]').first
    ap.scroll_into_view_if_needed()
    ap.click()
    attendre(dg, 'rwReadSet().routes[rwReadSet().active].points[3].gs > 0', 'les vitesses appliquées au DG')
    got = dg.evaluate(SPEEDS)
    assert got == want and got != before[0] and got[1] == before[0][1], (got, want, before[0])       # les mêmes vitesses ; la branche verrouillée ne bouge pas
    assert dg.evaluate("() => [1, 2, 3, 4].map(i => document.querySelector('#editor [data-path=\"nav.' + i + '.gs\"]').value)") == [str(int(s[0] + 0.5)) for s in got[1:5]]
    assert dg.evaluate("() => document.activeElement.matches('[data-mgdef], [data-apply]')")
    after = tos(dg)
    assert after[2] != before[1][2] and after[0] == before[1][0], (before[1], after)       # les heures sont à jour aussitôt ; le Décollage verrouillé ne bouge pas
    fr = open_rp(pg)
    attendre(fr, 'S.points[3].gs > 0', 'les vitesses au Route Planner')
    assert fr.evaluate(SPEEDS) == want
    assert pg.errs == []


GS_BY_NAME = "() => Object.fromEntries(rwReadSet().routes.find(r => r.rid === curCard().rid).points.map(p => [p.name, p.gs === undefined ? null : p.gs]))"


@needs_pw
@pytest.mark.parametrize('typed,stored', [('195', 195), ('220', None), ('abc', None)], ids=['une-vitesse', 'celle-par-defaut', 'illisible'])
def test_the_speed_of_a_line_goes_to_the_route_with_its_position(browser, typed, stored):
    pg = shell(browser, 1280, 860)
    dg = nav_dg(pg)
    add = dg.locator('#editor [data-act="add"][data-list="nav"]')
    add.scroll_into_view_if_needed()
    add.click()
    attendre(dg, "document.querySelectorAll('#editor .li.pt-blk').length === 7", 'une ligne de plus')
    dg_type(dg, pg, 'nav.6.name', 'NOUVEAU')
    dg_type(dg, pg, 'nav.6.speed', typed)
    attendre(dg, "curCard().nav[6].speed === arg", 'la vitesse de la ligne', arg=typed)
    dg_type(dg, pg, 'nav.6.coord', '36S VD 50000 80000')
    attendre(dg, '!!curCard().nav[6].pid', 'la ligne devenue point de la route')
    assert dg.evaluate(GS_BY_NAME)['NOUVEAU'] == stored
    assert 'speed' not in dg.evaluate("() => curCard().nav[6]")
    want = str(stored or 220)
    assert shown(dg, 6)[:2] == [want, 'gs-own' if stored else 'gs-dflt']
    fr = open_rp(pg)
    route_open(fr)
    attendre(fr, 'S.points.length === 7', 'le point au Route Planner')
    assert fr.evaluate("() => document.querySelector('#pts .pt-row[data-i=\"6\"] input[data-k=\"gs\"]').value") == want
    assert pg.errs == []


@needs_pw
def test_an_imported_card_that_gets_a_route_again_keeps_its_speeds(browser, tmp_path):
    pg = shell(browser, 1280, 860)
    dg = nav_dg(pg)
    dg.evaluate("""() => { const st = JSON.parse(localStorage.getItem('route_state_v1')), rs = JSON.parse(localStorage.getItem('route_set_v1'));
      st.points[2].gs = 150; rs.routes[rs.active].points = st.points;
      localStorage.setItem('route_state_v1', JSON.stringify(st)); localStorage.setItem('route_set_v1', JSON.stringify(rs)); dgSyncRoutes(); }""")
    sauvegarde, _vue, _rid = prepare_origine(dg)
    # ici la vitesse par défaut reste 220 : après l'import, la carte n'a pas de route
    c = importer_une_carte(pg, dg, tmp_path, sauvegarde)
    assert [l.get('speed') for l in c['nav']] == [None, '220', '150', '220', '220', '220'] and 'rid' not in c
    dg_show(dg, 'nav')
    dg_type(dg, pg, 'nav.3.coord', '36S VD 64100 86500')
    attendre(dg, '!!curCard().rid && curCard().nav.every(l => l.pid)', 'la route créée des lignes')
    got = dg.evaluate("() => rwReadSet().routes.find(r => r.rid === curCard().rid).points.map(p => p.gs === undefined ? null : p.gs)")
    assert got == [None, None, 150, None, None, None], got
    assert dg.evaluate("() => [1, 2, 3].map(i => document.querySelector('#editor [data-path=\"nav.' + i + '.gs\"]').value)") == ['220', '150', '220']
    assert pg.errs == []


@needs_pw
def test_a_speed_typed_on_a_group_card_without_route_is_kept_when_the_route_is_born(browser):
    pg = shell(browser, 1280, 860)
    dg = nav_dg(pg)
    # le groupe garde ses points mais plus sa route : la carte les montre en lignes
    dg.evaluate("() => { const c = curCard(); dgPut(c.gsId, f => { delete f.routeLink; }); delete c.rid; c.nav = []; gsApplyAll(); dgSyncRoutes(); persistState(); renderEditor(); renderPreview(); }")
    dg_show(dg, 'nav')
    assert dg.evaluate("() => [dgRouteInfo(curCard()).state, curCard().nav.length > 3, curCard().nav.some(l => l.pid)]") == ['none', True, False]
    dg_type(dg, pg, 'nav.2.speed', '180')
    attendre(dg, "curCard().nav[2].speed === '180'", 'la vitesse de la ligne')
    dg_type(dg, pg, 'nav.3.name', 'RENOMME')
    attendre(dg, "!!curCard().rid && curCard().nav.every(l => l.pid) && curCard().nav[3].name === 'RENOMME'", 'la route née du groupe')
    got = dg.evaluate("() => rwReadSet().routes.find(r => r.rid === curCard().rid).points.map(p => p.gs === undefined ? null : p.gs)")
    assert got[2] == 180 and [v for i, v in enumerate(got) if i != 2] == [None] * (len(got) - 1), got
    assert shown(dg, 2)[:2] == ['180', 'gs-own']
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('field,typed,key', [('[data-gsdef]', '9', 'groundSpeed'), ('[data-mgdef]', '4', 'speedMargin')], ids=['vitesse-par-defaut', 'marge'])
def test_a_redraw_while_typing_keeps_the_field_and_what_is_typed(browser, field, typed, key):
    pg = shell(browser, 1280, 860)
    dg = nav_dg(pg)
    f = dg.locator('#editor ' + field)
    f.scroll_into_view_if_needed()
    f.click()
    pg.keyboard.press('Control+A')
    pg.keyboard.type(typed)
    dg.evaluate("(s) => { window._node = document.querySelector('#editor ' + s); renderEditor(true); }", field)
    assert dg.evaluate("(s) => { const e = document.querySelector('#editor ' + s); return [e === window._node, document.activeElement === e, e.value]; }", field) == [True, True, typed]
    pg.keyboard.press('Tab')
    attendre(dg, 'rwReadState()[arg[0]] === arg[1]', 'la saisie écrite en quittant', arg=[key, int(typed)])
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('leave', ['Enter', 'Tab'])
def test_opening_and_leaving_the_empty_speed_cell_of_a_line_changes_nothing(browser, leave):
    pg = shell(browser, 1280, 860)
    dg = nav_dg(pg)
    add = dg.locator('#editor [data-act="add"][data-list="nav"]')
    add.scroll_into_view_if_needed()
    add.click()
    attendre(dg, "document.querySelectorAll('#editor .li.pt-blk').length === 7", 'une ligne de plus')
    dg_type(dg, pg, 'nav.6.name', 'NOUVEAU')
    attendre(dg, "document.querySelectorAll('#preview table.dc-nav:not(.dc-refs) tbody tr:not(.dc-bl)').length === 7", 'la ligne au tableau')
    pg.wait_for_timeout(500)
    state = "() => [localStorage.getItem('datacard_state_v1'), JSON.stringify(doc)]"
    before = dg.evaluate(state)
    assert not dg.evaluate("() => 'speed' in curCard().nav[6]")
    cell = dg.locator('#preview table.dc-nav:not(.dc-refs) tbody tr:not(.dc-bl)').nth(6).locator('td').nth(5)
    cell.scroll_into_view_if_needed()
    cell.click()
    attendre(dg, "!!DGE.ed && DGE.ed.paths[0] === 'nav.6.speed'", 'la case VIT ouverte')
    pg.keyboard.press(leave)
    attendre(dg, "!DGE.ed || DGE.ed.paths[0] !== 'nav.6.speed'", 'la case quittée')
    if dg.evaluate('() => !!DGE.ed'):
        pg.keyboard.press('Escape')
    pg.wait_for_timeout(500)
    assert dg.evaluate(state) == before
    assert pg.errs == []


UNLINKED = "() => { const c = curCard(); dgPut(c.gsId, f => { delete f.routeLink; }); delete c.rid; c.nav = []; gsApplyAll(); dgSyncRoutes(); persistState(); renderEditor(); renderPreview(); }"
# la même, sans l'ancienne route : celle qui naîtra sera la route active du Route Planner
ALONE = "() => { const rs = JSON.parse(localStorage.getItem('route_set_v1')), st = JSON.parse(localStorage.getItem('route_state_v1')); rs.routes = []; rs.active = 0; st.points = []; localStorage.setItem('route_set_v1', JSON.stringify(rs)); localStorage.setItem('route_state_v1', JSON.stringify(st)); }"
FOCUS = "() => (document.activeElement.dataset || {}).path || document.activeElement.tagName"
BORN = "() => dgRouteInfo(curCard()).state === 'linked' && curCard().nav.filter(l => l.pid).length >= curCard().nav.length - 1"


def group_without_route(browser):
    pg = shell(browser, 1280, 860)
    dg = nav_dg(pg)
    dg.evaluate(ALONE)
    dg.evaluate(UNLINKED)
    dg_show(dg, 'nav')
    assert dg.evaluate("() => [dgRouteInfo(curCard()).state, !!document.querySelector('#editor [data-path=\"nav.2.speed\"]')]") == ['none', True]
    return pg, dg


def type_in(dg, pg, path, text, key):
    f = dg.locator('#editor [data-path="%s"]' % path)
    f.scroll_into_view_if_needed()
    f.click()
    pg.keyboard.press('Control+A')
    pg.keyboard.type(text)
    pg.keyboard.press(key)
    attendre(dg, BORN, 'la route née du groupe')
    attendre(dg, "!!document.querySelector('#editor [data-path=\"nav.2.gs\"]')", 'les rangées refaites en points de route')


@needs_pw
@pytest.mark.parametrize('field,text,key,lands', [('name', 'RENOMME', 'Tab', 'altitude'), ('name', 'RENOMME', 'Enter', 'name'), ('altitude', '120', 'Tab', 'gs'),
                                                   ('coord', 'abc', 'Tab', 'course')], ids=['nom-tab', 'nom-entree', 'altitude', 'coordonnee-refusee'])
def test_a_route_born_from_a_typed_field_redraws_the_rows_and_keeps_the_typing(browser, field, text, key, lands):
    pg, dg = group_without_route(browser)
    type_in(dg, pg, 'nav.3.%s' % field, text, key)
    # le focus est au champ suivant (ou au même, à Entrée) et le texte tapé est là ; la ligne à la coordonnée refusée, sans position, reste une ligne propre
    assert dg.evaluate(FOCUS) == 'nav.3.%s' % lands
    assert dg.evaluate("(p) => document.querySelector('#editor [data-path=\"' + p + '\"]').value", 'nav.3.%s' % field) == text
    assert dg.evaluate("() => [...document.querySelectorAll('#editor [data-path$=\".speed\"]')].map(e => e.dataset.path)") == (['nav.3.speed'] if field == 'coord' else [])
    # sans autre geste : une vitesse tapée va au point de la route
    put(dg, pg, 2, '180')
    attendre(dg, "rwReadSet().routes.find(r => r.rid === curCard().rid).points[2].gs === 180", 'la vitesse au point de la route')
    assert dg.evaluate("() => curCard().nav.filter(l => l.pid).every(l => !('speed' in l))")
    assert shown(dg, 2)[:2] == ['180', 'gs-own']
    fr = open_rp(pg)
    route_open(fr)
    attendre(fr, 'S.points.length > 3 && S.points[2].gs === 180', 'la vitesse au Route Planner')
    assert fr.evaluate("() => document.querySelector('#pts .pt-row[data-i=\"2\"] input[data-k=\"gs\"]').value") == '180'

    def back(page):
        attendre_shell(page, 60000)
        attendre_outil(page, 'rp', delai=30000)
    reopen(pg, back, outil='rp')
    dg = nav_dg(pg)
    assert shown(dg, 2)[:2] == ['180', 'gs-own']
    assert pg.errs == []


@needs_pw
def test_a_route_born_from_a_cell_of_the_datacard_redraws_the_rows(browser):
    pg, dg = group_without_route(browser)
    cell = dg.locator('#preview table.dc-nav:not(.dc-refs) tbody tr:not(.dc-bl)').nth(3).locator('td').nth(1)
    cell.scroll_into_view_if_needed()
    cell.click()
    attendre(dg, "!!DGE.ed && DGE.ed.paths[0] === 'nav.3.name'", 'la case du nom ouverte')
    pg.keyboard.press('Control+A')
    pg.keyboard.type('RENOMME')
    pg.keyboard.press('Tab')       # la case voisine s'ouvre, et le reste
    attendre(dg, BORN, 'la route née du groupe')
    pg.wait_for_timeout(500)
    assert dg.evaluate("() => [!!document.querySelector('#editor [data-path=\"nav.2.gs\"]'), !!DGE.ed && DGE.ed.paths[0]]") == [True, 'nav.3.altitude']
    pg.keyboard.press('Escape')
    assert pg.errs == []


@needs_pw
def test_a_removal_cancelled_on_a_card_without_route_redraws_the_rows_and_keeps_the_speed_typed_next(browser):
    pg, dg = group_without_route(browser)
    cross = dg.locator('#editor [data-act="remove"][data-list="nav"][data-i="4"]')
    cross.scroll_into_view_if_needed()
    cross.click()       # la route naît de ce geste, puis la confirmation demande
    attendre(dg, "(() => { const c = document.getElementById('ui-confirm'); return !!c && !c.hidden; })()", 'la confirmation ouverte')
    dg.click('#ui-confirm-cancel')
    attendre(dg, "document.getElementById('ui-confirm').hidden", 'la confirmation fermée')
    attendre(dg, BORN, 'la route née du groupe')
    assert dg.evaluate("""() => [!!document.querySelector('#editor [data-path="nav.2.gs"]'), document.querySelectorAll('#editor [data-path$=".speed"]').length]""") == [True, 0]
    put(dg, pg, 2, '180')
    attendre(dg, "rwReadSet().routes.find(r => r.rid === curCard().rid).points[2].gs === 180", 'la vitesse au point de la route')
    assert shown(dg, 2)[:2] == ['180', 'gs-own']
    assert pg.errs == []
