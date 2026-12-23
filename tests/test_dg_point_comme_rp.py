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
    else:             # sur deux lignes : n° et croix de 44 px, l'altitude, la vitesse et la référence en trois colonnes égales, des deux côtés
        assert all(r[0] == r[-1] == 44 and max(r[1:-1]) - min(r[1:-1]) <= 1 for r in got + rp_widths), (got, rp_widths)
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
    for unit, label, head in (('km', 'Vit. km/h', 'VIT. (KM/H)'), ('nm', 'Vit. kt', 'VIT. (KT)')):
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
    spd = 'VIT. (KT)' if lang == 'fr' else 'SPD (KT)'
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


@needs_pw
def test_a_line_that_is_not_a_computed_route_point_has_the_same_row_with_speed_and_reference_greyed(browser):
    pg = shell(browser, 1280, 860)
    dg = nav_dg(pg)
    add = dg.locator('#editor [data-act="add"][data-list="nav"]')
    add.scroll_into_view_if_needed()
    add.click()
    attendre(dg, "document.querySelectorAll('#editor .li.pt-blk').length === 7", 'une ligne de plus')
    g = dg.evaluate(GREY)
    assert g[6] == ['\u2014', '\u2014'] and g[1] != g[6]
    assert dg.evaluate("() => { const b = document.querySelectorAll('#editor .li.pt-blk')[6]; return [...b.children].map(c => c.className.split(' ')[0]); }") == ['pt-head', 'pt-row', 'pt-pos', 'ed-coord', 'pt-tm']
    # la route passe à un autre théâtre : ses points gardent la rangée, vitesse et référence grisées, et la position figée
    dg.evaluate("() => { const rs = JSON.parse(localStorage.getItem('route_set_v1')), st = JSON.parse(localStorage.getItem('route_state_v1')); rs.routes[rs.active].theatre = 'Caucasus'; st.theatre = 'Caucasus'; localStorage.setItem('route_set_v1', JSON.stringify(rs)); localStorage.setItem('route_state_v1', JSON.stringify(st)); dgSyncRoutes(); renderEditor(); renderPreview(); }")
    assert dg.evaluate("() => dgRouteInfo(curCard()).state") == 'other'
    g = dg.evaluate(GREY)
    assert all(x == ['\u2014', '\u2014'] for x in g), g
    assert dg.evaluate("() => [...document.querySelectorAll('#editor .li.pt-blk .pt-del')].every(b => b.disabled) && [...document.querySelectorAll('#editor .li.pt-blk .pt-pos input')].every(e => e.readOnly || e.disabled)")
    assert pg.errs == []
