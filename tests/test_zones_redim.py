"""La poignée entre la saisie et l'aperçu (Briefing Generator, Datacard Generator) ou la carte (Route Planner), au-delà de 1 100 px, et la carte du Route Planner sur toute la fenêtre.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) ; les contrôles passent par le DOM, jamais par une capture.
MP_ZR_TABLE=<fichier> : le tableau des gestes (largeurs, clés, aria-value*) y est écrit en JSON."""
import hashlib
import json
import os
import re
import sys
import warnings
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT))
from banc_attente import (attendre, attendre_images, attendre_lecture_stable, attendre_mise_en_page, attendre_outil, attendre_rp, attendre_shell,  # noqa: E402
                          attendre_vue_stable, cadre_export, exemple, poser_mode, quitter_rp, revenir_rp, viser)
from _navigateur import CHROMIUM
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')
SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')
# Le contexte neuf a un stockage vide : l'amorce pose la langue si elle manque et n'efface rien (un rechargement garde le reste).
SEED = "(() => { try { if (localStorage.getItem('lang_v1') === null) localStorage.setItem('lang_v1', '@@'); } catch (e) {} })();"

TOOLS = {'bg': dict(left='#editor', right='#preview-wrap', key='bg_cols_v1', d=460), 'dg': dict(left='#editor', right='#preview-wrap', key='dg_cols_v1', d=460),
         'rp': dict(left='#panel', right='.mapwrap', key='rp_cols_v1', d=440)}
KEYS = [t['key'] for t in TOOLS.values()]
SPLIT = {'fr': 'Largeur des zones — glisser ; double-clic : largeur d’origine', 'en': 'Pane widths — drag; double-click: original width'}
FULL = {'fr': ('Carte sur toute la fenêtre', 'Revenir au panneau (Échap)'), 'en': ('Map on the whole window', 'Back to the panel (Esc)')}

HANDLE_FR = ('sur grand écran : la glisser élargit l’un et réduit l’autre ; au clavier, Tab puis les flèches, Début et Fin ; un double-clic rend la largeur d’origine, qui est aussi la plus étroite.')
HANDLE_EN = ('on a big screen: dragging it widens one and narrows the other; from the keyboard, Tab then the arrows, Home and End; a double-click restores the original width, which is also the narrowest.')
SCALE_FR, SCALE_EN = ' L’aperçu se met à l’échelle quand la page n’y tient plus.', ' The preview scales down when the page no longer fits.'
FULL_FR = ('masque le panneau : la carte prend toute la fenêtre, sous la barre du haut, à toutes les tailles d’écran ; le même bouton ou Échap rend le panneau.')
FULL_EN = ('hides the panel: the map takes the whole window, under the top bar, at every screen size; the same button or Esc brings the panel back.')
FM_RP_FR = ('la carte se réduit le temps de la saisie. La poignée entre le panneau et la carte règle leur largeur sur grand écran ; le bouton sous la loupe donne à la carte toute la fenêtre, à toutes les tailles d’écran.')
FM_RP_EN = ('the map shrinks for the time of the entry. On a big screen, the handle between the panel and the map sets their widths; the button under the magnifier gives the map the whole window, at every screen size.')
CHANGELOG_SHA = 'ee898cb351f4ac0f2396dd32aa550ca1eb90ac1d303f08e2e6cdce31e8d79e51'


def test_the_texts_are_where_the_lot_says():
    import cols_block
    assert hashlib.sha256((ROOT / 'CHANGELOG.md').read_bytes()).hexdigest() == CHANGELOG_SHA
    assert re.search(r'^DEV_BUILD = 45$', (ROOT / 'version_block.py').read_text(encoding='utf-8'), re.M)
    for f, tools in (('build_briefing_generator.py', ('ui.split',)), ('build_datacard_generator.py', ('ui.split',)), ('build_route_planner.py', ('ui.split', 'map.full', 'map.fullOff'))):
        src = (ROOT / f).read_text(encoding='utf-8')
        for k in tools:
            vals = {'ui.split': SPLIT, 'map.full': {'fr': FULL['fr'][0], 'en': FULL['en'][0]}, 'map.fullOff': {'fr': FULL['fr'][1], 'en': FULL['en'][1]}}[k]
            for lang in ('fr', 'en'):
                assert src.count("    '%s': '%s'," % (k, vals[lang])) == 1, (f, k, lang)
    pl = (ROOT / 'fm_planches_block.py').read_text(encoding='utf-8')
    for who, a_fr, a_en, tail in (('BG', 'entre l’éditeur et l’aperçu, ', 'between the editor and the preview, ', True), ('DG', 'entre l’éditeur et l’aperçu, ', 'between the editor and the preview, ', False),
                                  ('RP', 'entre le panneau et la carte, ', 'between the panel and the map, ', False)):
        assert pl.count("'" + a_fr + HANDLE_FR + (SCALE_FR if tail else '') + "',") == 1, who
        assert pl.count("'" + a_en + HANDLE_EN + (SCALE_EN if tail else '') + "'),") == 1, who
    assert pl.count("[L('rp', 'map.full')],\n         '" + FULL_FR + "',\n         '" + FULL_EN + "'),") == 1
    assert pl.count("M('La poignée', 'The handle')") == 3
    fm = (ROOT / 'build_field_manual.py').read_text(encoding='utf-8')
    assert fm.count(FM_RP_FR) == 1 and fm.count(FM_RP_EN) == 1
    assert 'Sur grand écran, le panneau est à gauche et la carte à droite. Au téléphone' in fm and 'handle between them sets' not in fm      # le début du paragraphe est celui d'avant le lot
    # le texte du bloc des colonnes : le même, à l'octet, dans les trois dist
    for f in ('dcs_briefing_generator.html', 'dcs_datacard_generator.html', 'dcs_route_planner.html'):
        d = (ROOT / 'dist' / f).read_text(encoding='utf-8')
        assert d.count(cols_block.build_css()) == 1 and d.count(cols_block.build_block()) == 1, f


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


def shell(br, w, h, touch=False, lang='fr', keys=None):
    """Le shell à la taille donnée, les exemples posés, les trois clés des colonnes vidées (ou posées : keys = {clé: valeur})."""
    kw = dict(has_touch=True, is_mobile=True) if touch else {}
    ctx = br.new_context(viewport={'width': w, 'height': h}, locale=lang + '-' + lang.upper(), **kw)
    ctx.add_init_script(SEED.replace('@@', lang))
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)
    for g in ('mc', 'fl'):
        exemple(pg, g)
    pg.evaluate("(ks) => { ['bg_cols_v1', 'dg_cols_v1', 'rp_cols_v1'].forEach(k => localStorage.removeItem(k)); Object.keys(ks).forEach(k => localStorage.setItem(k, ks[k])); }", keys or {})
    pg.errs = errs
    return pg


def open_tool(pg, tid):
    """Ouvre l'outil depuis l'accueil du shell ; rend son cadre, la poignée posée."""
    card = pg.locator('#card-' + tid)
    card.scroll_into_view_if_needed()
    card.click()
    pg.wait_for_selector('#iframe-' + tid, state='attached')
    return ready(pg, tid)


def ready(pg, tid):
    if tid == 'rp':
        fr = attendre_rp(pg)
        attendre_mise_en_page(fr)
    else:
        fr = attendre_outil(pg, tid)
        attendre_images(fr, 3)
    fr.wait_for_selector('.ui-vsplit', state='attached')
    return fr


def back(pg):
    pg.evaluate("() => { const f = document.querySelector('iframe:not([style*=\"display: none\"])'); f.contentDocument.querySelector('.mp-back-injected').click(); }")
    attendre(pg, "document.getElementById('landing').style.display !== 'none' && activeModule === null", 'le mur affiché, aucun outil ouvert',
             lu="[document.getElementById('landing').style.display, activeModule]")


LS_DUMP = "() => JSON.stringify(Object.keys(localStorage).map(k => [k, localStorage.getItem(k)]))"
LS_PUT = "(d) => { JSON.parse(d).forEach(kv => localStorage.setItem(kv[0], kv[1])); }"
LS_LOST = "(d) => { const had = JSON.parse(d).map(kv => kv[0]).filter(k => /^(briefing_state_v2|datacard_state_v1|fc_state_v1|recon_state_v1)$/.test(k)); return had.length > 0 && had.every(k => localStorage.getItem(k) === null); }"


def reopen(pg, tid):
    """Recharge le shell ; il rouvre l'outil par l'adresse. Le contexte du banc est en mémoire : Chromium y perd parfois tout localStorage à un rechargement (l'application n'efface rien) ;
    un vrai navigateur garde le stockage : on le remet comme il était et on recharge, au plus trois fois, avant de juger l'outil."""
    snap = pg.evaluate(LS_DUMP)
    for _ in range(3):
        pg.reload(wait_until='commit')
        pg.wait_for_function("(t) => { const f = document.getElementById('iframe-' + t); return !!f && !!f.contentDocument && !!f.contentDocument.querySelector('.ui-vsplit'); }", arg=tid, timeout=90000)
        if not pg.evaluate(LS_LOST, snap):
            break
        pg.evaluate(LS_PUT, snap)
        warnings.warn('bench: localStorage lost across a reload, restored')
    assert not pg.evaluate(LS_LOST, snap), 'localStorage lost three reloads in a row'
    return ready(pg, tid)


READ = """([l, r]) => { const q = s => document.querySelector(s), h = q('.ui-vsplit'), app = q('.app'), rc = e => { const b = e.getBoundingClientRect(); return { x: b.x, y: b.y, w: b.width, h: b.height }; };
  const cs = h ? getComputedStyle(h) : null;
  return { app: rc(app), left: rc(q(l)), right: rc(q(r)), handle: h && h.getClientRects().length ? rc(h) : null, display: cs && cs.display, grid: getComputedStyle(app).gridTemplateColumns,
    now: h && h.getAttribute('aria-valuenow'), min: h && h.getAttribute('aria-valuemin'), max: h && h.getAttribute('aria-valuemax'), label: h && h.getAttribute('aria-label'), title: h && h.title,
    role: h && h.getAttribute('role'), orient: h && h.getAttribute('aria-orientation'), tab: h && h.tabIndex, keys: ['bg_cols_v1', 'dg_cols_v1', 'rp_cols_v1'].map(k => localStorage.getItem(k)) }; }"""


def read(fr, tid):
    t = TOOLS[tid]
    return fr.evaluate(READ, [t['left'], t['right']])


def settled(fr, tid):
    """Deux lectures égales de la géométrie et des clés (la poignée lâchée, la touche passée) ; rend la dernière."""
    t = TOOLS[tid]
    attendre_lecture_stable(fr, "() => { const q = s => document.querySelector(s); return [q('%s').getBoundingClientRect().width, q('%s').getBoundingClientRect().width, ['bg_cols_v1', 'dg_cols_v1', 'rp_cols_v1'].map(k => localStorage.getItem(k))]; }" % (t['left'], t['right']),
                            'les largeurs et les clés au repos')
    return read(fr, tid)


def handle_xy(pg, tid, fr):
    off = pg.evaluate("(t) => { const r = document.getElementById('iframe-' + t).getBoundingClientRect(); return [r.left, r.top]; }", tid)
    b = fr.evaluate("() => { const r = document.querySelector('.ui-vsplit').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }")
    return b[0] + off[0], b[1] + off[1]


def drag(pg, tid, fr, to_x, before_up=None):
    """Glisse la poignée jusqu'à l'abscisse to_x de la fenêtre, en huit pas ; before_up(): lu pendant que le bouton est encore enfoncé."""
    x, y = handle_xy(pg, tid, fr)
    pg.mouse.move(x, y)
    pg.mouse.down()
    for i in range(1, 9):
        pg.mouse.move(x + (to_x - x) * i / 8, y)
    if before_up:
        before_up()
    pg.mouse.up()
    return x


def focus_handle(fr):
    fr.evaluate("() => document.querySelector('.ui-vsplit').focus()")


def gestures(pg, fr, tid, lang, W, rows):
    """Tous les gestes de la règle 10 pour un outil, à W de large : les largeurs, la clé et les aria-value* après chacun (rows reçoit le tableau)."""
    t = TOOLS[tid]
    d, hi = t['d'], W - 12 - 480
    key = KEYS.index(t['key'])

    def row(gesture, s):
        rows.append(dict(tool=tid, lang=lang, W=W, gesture=gesture, left=round(s['left']['w'], 2), right=round(s['right']['w'], 2), key=s['keys'][key], now=s['now'], min=s['min'], max=s['max']))

    s = read(fr, tid)
    assert s['handle'] is not None and abs(s['handle']['w'] - 12) < 0.01 and s['display'] != 'none'
    assert s['role'] == 'separator' and s['orient'] == 'vertical' and s['tab'] == 0
    assert s['label'] == SPLIT[lang] and s['title'] == SPLIT[lang]
    assert abs(s['app']['w'] - W) < 0.01 and abs(s['left']['w'] - d) < 0.01 and abs(s['right']['w'] - (W - 12 - d)) < 0.01
    assert (s['min'], s['max'], s['now']) == (str(d), str(hi), str(d)) and s['keys'] == [None, None, None]
    assert s['grid'].replace('px', '').split() == [str(d), '12', str(W - 12 - d)]
    row('départ', s)
    # glisser à +260 : la largeur suit en direct, la clé n'est écrite qu'au lâcher
    def pendant():
        attendre(fr, "Math.abs(document.querySelector(arg[0]).getBoundingClientRect().width - arg[1]) < 0.01", 'la saisie suit le pointeur en direct', lu="document.querySelector(arg[0]).getBoundingClientRect().width", arg=[t['left'], d + 260])
        m = read(fr, tid)
        assert abs(m['right']['w'] - (W - 12 - d - 260)) < 0.01 and m['keys'] == [None, None, None] and m['now'] == str(d + 260)
    drag(pg, tid, fr, handle_xy(pg, tid, fr)[0] + 260, pendant)
    s = settled(fr, tid)
    assert abs(s['left']['w'] - (d + 260)) < 0.01 and abs(s['right']['w'] - (W - 12 - s['left']['w'])) < 0.01 and s['keys'][key] == str(d + 260) and [k for i, k in enumerate(s['keys']) if i != key] == [None, None]
    row('glisser +260', s)
    # recharger le shell : la largeur revient
    fr = reopen(pg, tid)
    s = read(fr, tid)
    assert abs(s['left']['w'] - (d + 260)) < 0.01 and s['keys'][key] == str(d + 260)
    row('rechargement', s)
    # au-delà des bornes : W − 12 − 480, puis def
    drag(pg, tid, fr, W - 5)
    s = settled(fr, tid)
    assert abs(s['left']['w'] - hi) < 0.01 and s['keys'][key] == str(hi) and s['now'] == str(hi)
    row('glisser au-delà (haute)', s)
    drag(pg, tid, fr, 2)
    s = settled(fr, tid)
    assert abs(s['left']['w'] - d) < 0.01 and s['keys'][key] == str(d) and s['now'] == str(d)
    row('glisser au-delà (basse)', s)
    # le clavier : → → ← Fin Début
    focus_handle(fr)
    for k, want in (('ArrowRight', d + 40), ('ArrowRight', d + 80), ('ArrowLeft', d + 40), ('End', hi), ('Home', d), ('ArrowLeft', d)):
        pg.keyboard.press(k)
        attendre(fr, "Math.abs(document.querySelector(arg[0]).getBoundingClientRect().width - arg[1]) < 0.01 && localStorage.getItem(arg[2]) === String(arg[1])", 'la touche %s écrit %d' % (k, want),
                 lu="[document.querySelector(arg[0]).getBoundingClientRect().width, localStorage.getItem(arg[2])]", arg=[t['left'], want, t['key']])
        s = read(fr, tid)
        assert s['now'] == str(want) and s['keys'][key] == str(want)
        row('touche ' + k, s)
    # le double-clic : def, la clé retirée
    pg.keyboard.press('ArrowRight')
    attendre(fr, "localStorage.getItem(arg) === String(%d)" % (d + 40), 'une largeur écrite avant le double-clic', arg=t['key'])
    x, y = handle_xy(pg, tid, fr)
    pg.mouse.dblclick(x, y)
    attendre(fr, "localStorage.getItem(arg) === null", 'le double-clic retire la clé', lu='localStorage.getItem(arg)', arg=t['key'])
    s = settled(fr, tid)
    assert abs(s['left']['w'] - d) < 0.01 and s['keys'][key] is None and s['now'] == str(d)
    row('double-clic', s)
    # une clé invalide : retirée, def
    fr.evaluate("(k) => localStorage.setItem(k, 'abc')", t['key'])
    fr = reopen(pg, tid)
    s = read(fr, tid)
    assert abs(s['left']['w'] - d) < 0.01 and s['keys'][key] is None
    row('clé « abc »', s)
    return fr


def write_table(rows):
    p = os.environ.get('MP_ZR_TABLE')
    if p:
        old = json.loads(Path(p).read_text()) if Path(p).exists() else []
        Path(p).write_text(json.dumps(old + rows, ensure_ascii=False, indent=1))


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_the_handle_in_each_tool_at_1440(browser, lang):
    pg = shell(browser, 1440, 900, lang=lang)
    rows = []
    for tid in ('bg', 'dg', 'rp'):
        fr = open_tool(pg, tid)
        fr = gestures(pg, fr, tid, lang, 1440, rows)
        back(pg)
    write_table(rows)
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('key,shown', [('900', 708), ('700', 700)])
def test_the_displayed_width_is_clamped_at_1200_and_the_key_is_left_alone(browser, key, shown):
    pg = shell(browser, 1200, 800, keys={k: key for k in KEYS})
    for tid in ('bg', 'dg', 'rp'):
        fr = open_tool(pg, tid)
        s = settled(fr, tid)
        t = TOOLS[tid]
        assert abs(s['app']['w'] - 1200) < 0.01 and abs(s['left']['w'] - shown) < 0.01 and abs(s['right']['w'] - (1200 - 12 - shown)) < 0.01
        assert s['now'] == str(shown) and s['max'] == '708' and s['min'] == str(t['d']) and s['keys'] == [key, key, key]       # affiché borné, la clé intacte
        back(pg)
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('w,h,touch', [(1100, 800, False), (390, 844, True)])
def test_nothing_changes_at_1100_and_below(browser, w, h, touch):
    pg = shell(browser, w, h, touch=touch, keys={k: '700' for k in KEYS})
    for tid in ('bg', 'dg', 'rp'):
        fr = open_tool(pg, tid)
        s = read(fr, tid)
        assert s['handle'] is None and s['display'] == 'none'                                   # la poignée est invisible
        assert s['grid'].replace('px', '').split() == [str(w)] or s['grid'].replace('px', '').split() == ['%g' % w], s['grid']        # une colonne : la disposition d'aujourd'hui
        assert s['keys'] == ['700', '700', '700']
        if tid == 'rp':
            sp = fr.evaluate("() => { const e = document.getElementById('rp-split'), c = getComputedStyle(e); return { d: c.display, h: e.getBoundingClientRect().height, tab: !!document.getElementById('tab-bar') && getComputedStyle(document.getElementById('tab-bar')).display !== 'none' }; }")
            assert sp['d'] == 'flex' and sp['tab'] and abs(sp['h'] - (44 if touch else 26)) < 0.01
        else:
            assert fr.evaluate("() => !!document.body.dataset.activeTab && getComputedStyle(document.getElementById('tab-bar')).display !== 'none'")        # les onglets d'aujourd'hui
        back(pg)
    assert pg.errs == []


@needs_pw
def test_the_briefing_page_scales_to_the_room_and_stays_unscaled_at_the_original_width(browser):
    pg = shell(browser, 1440, 900)
    fr = open_tool(pg, 'bg')
    PAGE = "() => { const w = document.getElementById('preview-wrap'), p = document.querySelector('#preview .page'), wr = w.getBoundingClientRect(), pr = p.getBoundingClientRect(); return { tf: p.style.transform, mb: p.style.marginBottom, right: pr.right, wrapRight: wr.left + w.clientWidth, left: pr.left, wrapLeft: wr.left, w: pr.width, wrapW: w.clientWidth }; }"
    p0 = fr.evaluate(PAGE)
    assert p0['tf'] == '' and p0['mb'] == '' and abs(p0['w'] - 794) < 0.01                      # à def : aucune échelle
    focus_handle(fr)
    pg.keyboard.press('End')
    attendre(fr, "document.querySelector('#preview .page').style.transform !== ''", 'la page mise à l’échelle à la borne haute', lu="document.querySelector('#preview .page').style.transform")
    p1 = fr.evaluate(PAGE)
    m = re.match(r'scale\(([\d.]+)\)$', p1['tf'])
    assert m and 0.2 < float(m.group(1)) < 1 and p1['right'] <= p1['wrapRight'] + 0.01 and p1['left'] >= p1['wrapLeft'] - 0.01 and p1['w'] < 794
    pg.keyboard.press('Home')
    attendre(fr, "document.querySelector('#preview .page').style.transform === ''", 'la page revenue à sa taille à def', lu="document.querySelector('#preview .page').style.transform")
    assert fr.evaluate(PAGE)['mb'] == ''
    assert pg.errs == []


BTN = """() => { const c = document.querySelector('.rp-full'), a = document.querySelector('.rp-full-btn'), z = document.querySelector('.leaflet-control-zoom'), l = document.querySelector('.rp-search'), r = e => e.getBoundingClientRect();
  return { outer: [r(c).width, r(c).height], a: [r(a).width, r(a).height], pressed: a.getAttribute('aria-pressed'), title: a.title, label: a.getAttribute('aria-label'), role: a.getAttribute('role'), svg: a.querySelector('svg') ? [r(a.querySelector('svg')).width, r(a.querySelector('svg')).height] : null,
    below: r(c).top >= r(l).bottom - 0.01, sameColumn: Math.abs(r(c).left - r(l).left) < 0.01, bg: getComputedStyle(a).backgroundColor, amber: getComputedStyle(document.body).getPropertyValue('--amber') }; }"""
STATE = """() => { const b = document.body.classList, app = document.querySelector('.app').getBoundingClientRect(), mw = document.querySelector('.mapwrap').getBoundingClientRect(), p = document.getElementById('panel'), m = __RP.map, c = m.getCenter(), s = m.getSize();
  const tb = document.getElementById('tab-bar'), sp = document.getElementById('rp-split'), v = document.querySelector('.ui-vsplit');
  return { full: b.contains('rp-mapfull'), user: !!SP.full.user, panel: getComputedStyle(p).display, app: [app.width, app.height], mapwrap: [mw.width, mw.height], map: [s.x, s.y], zoom: m.getZoom(), lat: c.lat, lng: c.lng,
    tabbar: tb ? getComputedStyle(tb).display : null, split: sp ? getComputedStyle(sp).display : null, vsplit: v ? getComputedStyle(v).display : null, pressed: document.querySelector('.rp-full-btn').getAttribute('aria-pressed'),
    title: document.querySelector('.rp-full-btn').title, keys: ['rp_cols_v1', 'rp_split_v1', 'rp_split_land_v1'].map(k => localStorage.getItem(k)), exp: b.contains('rp-mapfull-exp') }; }"""


def px(fr, a, b):
    return fr.evaluate("([a, b, z]) => __RP.map.project({ lat: a.lat, lng: a.lng }, z).distanceTo(__RP.map.project({ lat: b.lat, lng: b.lng }, z))", [a, b, a['zoom']])


def click_full(pg, fr, touch):
    pos = fr.evaluate("() => { const r = document.querySelector('.rp-full-btn').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }")
    off = pg.evaluate("() => { const r = document.getElementById('iframe-rp').getBoundingClientRect(); return [r.left, r.top]; }")
    (pg.touchscreen.tap if touch else pg.mouse.click)(pos[0] + off[0], pos[1] + off[1])


def wait_full(fr, on):
    attendre(fr, "document.body.classList.contains('rp-mapfull') === arg && !!SP.full.user === arg && __RP.map.getSize().x === Math.round(document.getElementById('map').clientWidth) && __RP.map.getSize().y === Math.round(document.getElementById('map').clientHeight)",
             'la carte pleine %s' % ('posée' if on else 'rendue au panneau'), lu="[document.body.classList.contains('rp-mapfull'), SP.full.user, __RP.map.getSize(), document.getElementById('map').clientWidth]", arg=on)
    attendre_images(fr, 3)
    attendre_vue_stable(fr)


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_the_map_on_the_whole_window_at_1440(browser, lang):
    pg = shell(browser, 1440, 900, lang=lang)
    fr = open_tool(pg, 'rp')
    b = fr.evaluate(BTN)
    assert abs(b['outer'][0] - 34) < 0.01 and abs(b['outer'][1] - 34) < 0.01 and b['pressed'] == 'false' and b['role'] == 'button' and b['below'] and b['sameColumn']
    assert b['title'] == FULL[lang][0] and b['label'] == FULL[lang][0] and b['svg'] == [18, 18]
    viser(fr, 34.75, 32.45, 10)
    s0 = fr.evaluate(STATE)
    assert not s0['full'] and s0['vsplit'] == 'flex' and abs(s0['app'][0] - 1440) < 0.01
    keys0 = s0['keys']
    click_full(pg, fr, False)
    wait_full(fr, True)
    s1 = fr.evaluate(STATE)
    assert s1['full'] and s1['user'] and s1['panel'] == 'none' and s1['vsplit'] == 'none' and s1['pressed'] == 'true' and s1['title'] == FULL[lang][1]
    assert abs(s1['mapwrap'][0] - s1['app'][0]) < 0.01 and abs(s1['mapwrap'][1] - s1['app'][1]) < 0.01 and s1['map'][0] == round(s1['app'][0]) and s1['keys'] == keys0 and s1['exp'] is False
    assert s1['zoom'] == s0['zoom'] and px(fr, s0, s1) <= 1
    assert fr.evaluate(BTN)['bg'] == fr.evaluate("() => { const e = document.createElement('i'); e.style.color = getComputedStyle(document.body).getPropertyValue('--amber'); document.body.appendChild(e); const c = getComputedStyle(e).color; e.remove(); return c; }")     # pressé : fond ambre
    # Échap : le panneau revient
    pg.keyboard.press('Escape')
    wait_full(fr, False)
    s2 = fr.evaluate(STATE)
    assert not s2['full'] and s2['panel'] != 'none' and s2['pressed'] == 'false' and s2['zoom'] == s0['zoom'] and px(fr, s0, s2) <= 1 and s2['keys'] == keys0 and abs(s2['mapwrap'][0] - s0['mapwrap'][0]) < 0.01
    # le même bouton rend le panneau
    click_full(pg, fr, False)
    wait_full(fr, True)
    click_full(pg, fr, False)
    wait_full(fr, False)
    assert px(fr, s0, fr.evaluate(STATE)) <= 1
    # le dessin ouvert : Échap garde sa tâche (il ne ferme pas la carte), à sa fermeture la carte reste pleine
    click_full(pg, fr, False)
    wait_full(fr, True)
    fr.evaluate("() => setTapMode('draw')")
    attendre(fr, "tapMode === 'draw' && drOn()", 'le dessin ouvert pendant la carte pleine', lu='tapMode')
    fr.evaluate("() => document.querySelector('.rp-full-btn').blur()")
    fr.evaluate("() => { DR.tool = 'line'; drSyncUi(); }")
    pg.keyboard.press('Escape')
    attendre(fr, "DR.tool === 'select'", 'Échap annule l’outil du dessin', lu='DR.tool')
    assert fr.evaluate("() => SP.full.user === true && document.body.classList.contains('rp-mapfull')") is True
    pg.keyboard.press('Escape')
    assert fr.evaluate("() => SP.full.user === true && drOn()") is True                          # rien d'autre à fermer : le dessin garde la touche, la carte reste pleine
    fr.evaluate("() => setTapMode('read')")
    attendre(fr, "tapMode === 'read' && !drOn()", 'le dessin fermé', lu='tapMode')
    assert fr.evaluate("() => SP.full.user === true && document.body.classList.contains('rp-mapfull')") is True        # à la fermeture du dessin la carte reste pleine
    # le cadre d'export ouvert : Échap le ferme, pas la carte pleine
    fr.evaluate('expOpen()')
    attendre(fr, 'EXP.on === true', "le cadre d'export ouvert", lu='EXP.on')
    # au-delà de 1 100 px l'export se place comme sans la carte pleine : pas de classe rp-mapfull-exp, le cadre au calcul de la base, la barre flottante centrée
    ex = fr.evaluate("""() => { const m = document.getElementById('map'), f = document.getElementById('export-frame'), b = document.getElementById('export-bar'), W = m.clientWidth, H = m.clientHeight, mr = m.getBoundingClientRect(), br = b.getBoundingClientRect();
      const r = EXP.orient === 'portrait' ? 2 / 3 : 3 / 2, fw = Math.floor(Math.min(W * 0.92, H * 0.86 * r)), fh = Math.floor(fw / r);
      return { cls: document.body.classList.contains('rp-mapfull-exp'), want: [Math.round((W - fw) / 2), Math.round((H - fh) / 2), fw, fh], got: [parseFloat(f.style.left), parseFloat(f.style.top), parseFloat(f.style.width), parseFloat(f.style.height)],
        bot: b.style.getPropertyValue('--exp-bot'), pos: getComputedStyle(b).position, off: (br.left + br.width / 2) - (mr.left + mr.width / 2), W: W }; }""")
    assert ex['cls'] is False and ex['want'] == ex['got'] and ex['bot'] == '' and ex['pos'] == 'absolute' and abs(ex['off']) <= 1 and ex['W'] == 1440, ex
    pg.keyboard.press('Escape')
    attendre(fr, 'EXP.on === false', "Échap ferme le cadre d'export", lu='EXP.on')
    assert fr.evaluate("() => SP.full.user === true && document.body.classList.contains('rp-mapfull')") is True
    # un autre outil puis le retour : l'état est gardé
    fr2 = quitter_rp(pg, 'dg')
    revenir_rp(pg, fr, )
    assert fr.evaluate("() => SP.full.user === true && document.body.classList.contains('rp-mapfull')") is True
    pg.keyboard.press('Escape')
    wait_full(fr, False)
    s3 = fr.evaluate(STATE)
    assert s3['keys'] == keys0 and not s3['full'] and s3['panel'] != 'none'
    # un rechargement revient au panneau
    click_full(pg, fr, False)
    wait_full(fr, True)
    fr = reopen(pg, 'rp')
    s4 = fr.evaluate(STATE)
    assert not s4['full'] and not s4['user'] and s4['panel'] != 'none'
    assert pg.errs == []


@needs_pw
def test_the_map_on_the_whole_window_at_390(browser):
    pg = shell(browser, 390, 844, touch=True)
    fr = open_tool(pg, 'rp')
    b = fr.evaluate(BTN)
    assert abs(b['a'][0] - 44) < 0.01 and abs(b['a'][1] - 44) < 0.01 and b['pressed'] == 'false' and b['below'] and b['sameColumn']
    viser(fr, 34.75, 32.45, 10)
    s0 = fr.evaluate(STATE)
    assert not s0['full'] and s0['split'] == 'flex' and s0['tabbar'] != 'none' and s0['vsplit'] == 'none'
    keys0 = s0['keys']
    click_full(pg, fr, True)
    wait_full(fr, True)
    s1 = fr.evaluate(STATE)
    assert s1['full'] and s1['user'] and s1['panel'] == 'none' and s1['split'] == 'none' and s1['tabbar'] == 'none' and s1['pressed'] == 'true' and s1['keys'] == keys0
    assert abs(s1['mapwrap'][0] - s1['app'][0]) < 0.01 and s1['zoom'] == s0['zoom'] and px(fr, s0, s1) <= 1
    click_full(pg, fr, True)                                                                      # le retour par le bouton
    wait_full(fr, False)
    s2 = fr.evaluate(STATE)
    assert not s2['full'] and s2['split'] == 'flex' and s2['tabbar'] != 'none' and s2['panel'] != 'none' and s2['keys'] == keys0 and s2['zoom'] == s0['zoom'] and px(fr, s0, s2) <= 1
    assert abs(s2['mapwrap'][1] - s0['mapwrap'][1]) <= 1
    assert pg.errs == []


@needs_pw
def test_the_keys_are_display_preferences_outside_the_work_file(browser):
    pg = shell(browser, 1440, 900)
    keys = pg.evaluate("() => ({ suite: typeof SUITE_KEYS !== 'undefined' ? SUITE_KEYS : null, gs: typeof GS_CONTENT_KEYS !== 'undefined' ? GS_CONTENT_KEYS : null })")
    assert keys['suite'] and 'rp_split_v1' not in keys['suite']
    for k in KEYS:
        assert k not in keys['suite'] and k not in (keys['gs'] or [])
    fr = open_tool(pg, 'rp')
    assert fr.evaluate("() => GS_CONTENT_KEYS").__class__ is list
    assert not any(k in fr.evaluate("() => GS_CONTENT_KEYS") for k in KEYS)
    assert pg.errs == []
