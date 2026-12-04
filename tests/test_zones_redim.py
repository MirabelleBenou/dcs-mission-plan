"""La poignée entre la saisie et l'aperçu (Briefing Generator, Datacard Generator, Recon Station) ou la carte (Route Planner), au-delà de 1 100 px, et la carte du Route Planner sur toute la fenêtre.
Joué sur le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau) ; les contrôles passent par le DOM, jamais par une capture.
MP_ZR_TABLE=<fichier> : le tableau des gestes (largeurs, clés, aria-value*) y est écrit en JSON."""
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
         'rp': dict(left='#panel', right='.mapwrap', key='rp_cols_v1', d=440), 'rs': dict(left='#editor-panel', right='#preview-panel', key='rs_cols_v1', d=420)}
KEYS = [t['key'] for t in TOOLS.values()]
SPLIT = {'fr': 'Largeur des zones — glisser ; double-clic : largeur d’origine', 'en': 'Pane widths — drag; double-click: original width'}
FULL = {'fr': ('Carte sur toute la fenêtre', 'Revenir au panneau (Échap)'), 'en': ('Map on the whole window', 'Back to the panel (Esc)')}

HANDLE_FR = ('sur grand écran : la glisser élargit l’un et réduit l’autre ; au clavier, Tab puis les flèches, Début et Fin ; un double-clic rend la largeur d’origine, qui est aussi la plus étroite.')
HANDLE_EN = ('on a big screen: dragging it widens one and narrows the other; from the keyboard, Tab then the arrows, Home and End; a double-click restores the original width, which is also the narrowest.')
RS_HANDLE_FR = 'entre l’éditeur et la photo, ' + HANDLE_FR + ' La photo et ses annotations suivent la place.'
RS_HANDLE_EN = 'between the editor and the photo, ' + HANDLE_EN + ' The photo and its annotations follow the space.'
SCALE_FR, SCALE_EN = ' L’aperçu se met à l’échelle quand la page n’y tient plus.', ' The preview scales down when the page no longer fits.'
FULL_FR = ('masque le panneau : la carte prend toute la fenêtre, sous la barre du haut, à toutes les tailles d’écran ; le même bouton ou Échap rend le panneau.')
FULL_EN = ('hides the panel: the map takes the whole window, under the top bar, at every screen size; the same button or Esc brings the panel back.')
FM_RP_FR = ('la carte se réduit le temps de la saisie. La poignée entre le panneau et la carte règle leur largeur sur grand écran ; le bouton sous la loupe donne à la carte toute la fenêtre, à toutes les tailles d’écran.')
FM_RP_EN = ('the map shrinks for the time of the entry. On a big screen, the handle between the panel and the map sets their widths; the button under the magnifier gives the map the whole window, at every screen size.')
CHANGELOG_LINES = ['**Resize the editor and the preview**',
                   '- On a screen wider than 1,100 px, the Briefing Generator, the Datacard Generator, the Route Planner and Recon Station have a handle between the editor and the preview (or the map): drag it, or use the arrow keys; a double-click restores the original width. Each tool keeps its own width.',
                   '- The briefing preview scales down when the page no longer fits.',
                   '**The map on the whole window**',
                   '- A button under the magnifier hides the panel and gives the map the whole window, at every screen size; the same button or Esc brings the panel back.']


def test_the_texts_are_where_the_lot_says():
    import cols_block
    # les entrées du lot sont dans « Unreleased » du CHANGELOG (pas l'empreinte du fichier : le lot suivant l'écrit aussi)
    unreleased = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8').split('\n## Unreleased', 1)[1].split('\n## ', 1)[0].split('\n')
    for line in CHANGELOG_LINES:
        assert unreleased.count(line) == 1, line
    # le pied de l'accueil du shell construit porte le numéro de version_block.py
    build = int(re.search(r'^DEV_BUILD = (\d+)$', (ROOT / 'version_block.py').read_text(encoding='utf-8'), re.M).group(1))
    suite = re.search(r'^SUITE_VERSION = "([^"]+)"$', (ROOT / 'version_block.py').read_text(encoding='utf-8'), re.M).group(1)
    foot = '<span id="foot-version" data-dev-build>MP-V%s+%d</span>' % (suite, build) if build else '<span id="foot-version">v%s</span>' % suite
    assert (ROOT / 'dist' / 'dcs_mission_plan.html').read_text(encoding='utf-8').count(foot) == 1
    for f, tools in (('build_briefing_generator.py', ('ui.split',)), ('build_datacard_generator.py', ('ui.split',)), ('build_route_planner.py', ('ui.split', 'map.full', 'map.fullOff')), ('build_recon_station.py', ('ui.split',))):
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
    assert pl.count("(14, [M('La poignée', 'The handle')],\n         '" + RS_HANDLE_FR + "',\n         '" + RS_HANDLE_EN + "'),") == 1
    assert pl.count("_vsplit(P, 14, 300, CT, PE - CT)") == 1 and pl.count("_rs_canvas(P, 312, CT, X1 - 312, PE - CT)") == 1
    assert pl.count("[L('rp', 'map.full')],\n         '" + FULL_FR + "',\n         '" + FULL_EN + "'),") == 1
    assert pl.count("M('La poignée', 'The handle')") == 4
    fm = (ROOT / 'build_field_manual.py').read_text(encoding='utf-8')
    assert fm.count(FM_RP_FR) == 1 and fm.count(FM_RP_EN) == 1
    assert 'Sur grand écran, le panneau est à gauche et la carte à droite. Au téléphone' in fm      # le début du paragraphe est celui d'avant le lot
    # le texte du bloc des colonnes : le même, à l'octet, dans les trois dist
    for f in ('dcs_briefing_generator.html', 'dcs_datacard_generator.html', 'dcs_route_planner.html', 'dcs_recon_station.html'):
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
    """Le shell à la taille donnée, les exemples posés, les clés des colonnes vidées (ou posées : keys = {clé: valeur})."""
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
    pg.evaluate("(ks) => { ['bg_cols_v1', 'dg_cols_v1', 'rp_cols_v1', 'rs_cols_v1'].forEach(k => localStorage.removeItem(k)); Object.keys(ks).forEach(k => localStorage.setItem(k, ks[k])); }", keys or {})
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
# la perte : une clé de l'instantané pris avant le rechargement manque après (l'application n'en efface aucune au rechargement, sauf celles dont le test attend le retrait : `gone`)
RELOAD_RETRIES = 5
LS_LOST = "([d, gone]) => JSON.parse(d).some(kv => gone.indexOf(kv[0]) < 0 && localStorage.getItem(kv[0]) === null)"


def reopen(pg, tid, gone=()):
    """Recharge le shell ; il rouvre l'outil par l'adresse. Le contexte du banc est en mémoire : Chromium (sans tête) y perd parfois tout ou partie de localStorage à un rechargement, environ une fois sur dix,
    quelle que soit l'attente (l'application n'efface rien) ; un vrai navigateur garde le stockage. Dès qu'une clé de l'instantané manque (hors `gone`, les clés que l'application doit retirer), l'instantané entier
    est remis et le shell rechargé, jusqu'à 5 fois ; la sixième perte de suite fait échouer le test. Chaque perte rattrapée est un avertissement ;
    MP_ZR_LOSSLOG=<fichier> : une ligne « série <n> <outil> » y est ajoutée quand un rechargement a eu des pertes (n = les pertes de suite)."""
    snap = pg.evaluate(LS_DUMP)
    for essai in range(RELOAD_RETRIES + 1):
        pg.reload(wait_until='commit')
        pg.wait_for_function("(t) => { const f = document.getElementById('iframe-' + t); return !!f && !!f.contentDocument && !!f.contentDocument.querySelector('.ui-vsplit'); }", arg=tid, timeout=90000)
        if not pg.evaluate(LS_LOST, [snap, list(gone)]):
            break
        assert essai < RELOAD_RETRIES, 'bench: localStorage lost on %d reloads in a row (a key of the snapshot is still missing after %d restores)' % (RELOAD_RETRIES + 1, RELOAD_RETRIES)
        pg.evaluate(LS_PUT, snap)
        warnings.warn('bench: localStorage lost across a reload, restored (%d in a row)' % (essai + 1))
    if essai:
        log = os.environ.get('MP_ZR_LOSSLOG')
        if log:
            with open(log, 'a') as f:
                f.write('serie %d %s\n' % (essai, tid))
    return ready(pg, tid)


READ = """([l, r]) => { const q = s => document.querySelector(s), h = q('.ui-vsplit'), app = q('.app'), rc = e => { const b = e.getBoundingClientRect(); return { x: b.x, y: b.y, w: b.width, h: b.height }; };
  const cs = h ? getComputedStyle(h) : null;
  return { app: rc(app), left: rc(q(l)), right: rc(q(r)), handle: h && h.getClientRects().length ? rc(h) : null, display: cs && cs.display, grid: getComputedStyle(app).gridTemplateColumns,
    now: h && h.getAttribute('aria-valuenow'), min: h && h.getAttribute('aria-valuemin'), max: h && h.getAttribute('aria-valuemax'), label: h && h.getAttribute('aria-label'), title: h && h.title,
    role: h && h.getAttribute('role'), orient: h && h.getAttribute('aria-orientation'), tab: h && h.tabIndex, keys: ['bg_cols_v1', 'dg_cols_v1', 'rp_cols_v1', 'rs_cols_v1'].map(k => localStorage.getItem(k)) }; }"""


def read(fr, tid):
    t = TOOLS[tid]
    return fr.evaluate(READ, [t['left'], t['right']])


def settled(fr, tid):
    """Deux lectures égales de la géométrie et des clés (la poignée lâchée, la touche passée) ; rend la dernière."""
    t = TOOLS[tid]
    attendre_lecture_stable(fr, "() => { const q = s => document.querySelector(s); return [q('%s').getBoundingClientRect().width, q('%s').getBoundingClientRect().width, ['bg_cols_v1', 'dg_cols_v1', 'rp_cols_v1', 'rs_cols_v1'].map(k => localStorage.getItem(k))]; }" % (t['left'], t['right']),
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
    assert (s['min'], s['max'], s['now']) == (str(d), str(hi), str(d)) and s['keys'] == [None] * len(KEYS)
    assert s['grid'].replace('px', '').split() == [str(d), '12', str(W - 12 - d)]
    row('départ', s)
    # glisser à +260 : la largeur suit en direct, la clé n'est écrite qu'au lâcher
    def pendant():
        attendre(fr, "Math.abs(document.querySelector(arg[0]).getBoundingClientRect().width - arg[1]) < 0.01", 'la saisie suit le pointeur en direct', lu="document.querySelector(arg[0]).getBoundingClientRect().width", arg=[t['left'], d + 260])
        m = read(fr, tid)
        assert abs(m['right']['w'] - (W - 12 - d - 260)) < 0.01 and m['keys'] == [None] * len(KEYS) and m['now'] == str(d + 260)
    drag(pg, tid, fr, handle_xy(pg, tid, fr)[0] + 260, pendant)
    s = settled(fr, tid)
    assert abs(s['left']['w'] - (d + 260)) < 0.01 and abs(s['right']['w'] - (W - 12 - s['left']['w'])) < 0.01 and s['keys'][key] == str(d + 260) and [k for i, k in enumerate(s['keys']) if i != key] == [None] * (len(KEYS) - 1)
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
    fr = reopen(pg, tid, gone=(t['key'],))      # le retrait de la clé invalide est ce que l'application doit faire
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
    for tid in ('bg', 'dg', 'rp', 'rs'):
        fr = open_tool(pg, tid)
        fr = gestures(pg, fr, tid, lang, 1440, rows)
        back(pg)
    write_table(rows)
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('key,shown', [('900', 708), ('700', 700)])
def test_the_displayed_width_is_clamped_at_1200_and_the_key_is_left_alone(browser, key, shown):
    pg = shell(browser, 1200, 800, keys={k: key for k in KEYS})
    for tid in ('bg', 'dg', 'rp', 'rs'):
        fr = open_tool(pg, tid)
        s = settled(fr, tid)
        t = TOOLS[tid]
        assert abs(s['app']['w'] - 1200) < 0.01 and abs(s['left']['w'] - shown) < 0.01 and abs(s['right']['w'] - (1200 - 12 - shown)) < 0.01
        assert s['now'] == str(shown) and s['max'] == '708' and s['min'] == str(t['d']) and s['keys'] == [key] * len(KEYS)       # affiché borné, la clé intacte
        back(pg)
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('w,h,touch', [(1100, 800, False), (390, 844, True)])
def test_nothing_changes_at_1100_and_below(browser, w, h, touch):
    pg = shell(browser, w, h, touch=touch, keys={k: '700' for k in KEYS})
    for tid in ('bg', 'dg', 'rp', 'rs'):
        fr = open_tool(pg, tid)
        s = read(fr, tid)
        assert s['handle'] is None and s['display'] == 'none'                                   # la poignée est invisible
        assert s['grid'].replace('px', '').split() == [str(w)] or s['grid'].replace('px', '').split() == ['%g' % w], s['grid']        # une colonne : la disposition d'aujourd'hui
        assert s['keys'] == ['700'] * len(KEYS)
        if tid == 'rp':
            sp = fr.evaluate("() => { const e = document.getElementById('rp-split'), c = getComputedStyle(e); return { d: c.display, h: e.getBoundingClientRect().height, tab: !!document.getElementById('tab-bar') && getComputedStyle(document.getElementById('tab-bar')).display !== 'none' }; }")
            assert sp['d'] == 'flex' and sp['tab'] and abs(sp['h'] - (44 if touch else 26)) < 0.01
        elif tid == 'rs':
            DISP = "(id) => getComputedStyle(document.getElementById(id)).display"
            assert fr.evaluate("() => getComputedStyle(document.querySelector('.tab-bar')).display") != 'none'                                # les onglets d'aujourd'hui : l'onglet Éditeur masque l'aperçu, l'onglet Aperçu masque l'éditeur
            assert fr.evaluate(DISP, 'preview-panel') == 'none' and fr.evaluate(DISP, 'editor-panel') != 'none'
            fr.evaluate("() => document.getElementById('tab-preview').click()")
            attendre(fr, "getComputedStyle(document.getElementById('editor-panel')).display === 'none' && getComputedStyle(document.getElementById('preview-panel')).display !== 'none'", "l'onglet Aperçu masque l'éditeur", lu="[getComputedStyle(document.getElementById('editor-panel')).display, getComputedStyle(document.getElementById('preview-panel')).display]")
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


@needs_pw
def test_the_rp_map_keeps_its_centre_and_zoom_when_the_handle_is_dragged_and_with_the_arrow_keys(browser):
    pg = shell(browser, 1440, 900)
    fr = open_tool(pg, 'rp')
    viser(fr, 34.75, 32.45, 10)
    attendre_vue_stable(fr)
    VIEW = "() => { const c = __RP.map.getCenter(); return { lat: c.lat, lng: c.lng, zoom: __RP.map.getZoom() }; }"
    v0 = fr.evaluate(VIEW)
    drag(pg, 'rp', fr, handle_xy(pg, 'rp', fr)[0] + 200)
    s = settled(fr, 'rp')
    assert abs(s['left']['w'] - 640) < 0.01 and s['keys'][2] == '640'
    attendre_vue_stable(fr)
    v1 = fr.evaluate(VIEW)
    assert v1['zoom'] == v0['zoom'] and px(fr, v0, v1) <= 1, (v0, v1)                      # glissé de +200 puis lâché : le centre de la carte, en pixels projetés, à 1 px près
    focus_handle(fr)
    for want in (600, 560, 520):
        pg.keyboard.press('ArrowLeft')
        attendre(fr, "localStorage.getItem('rp_cols_v1') === String(arg) && Math.abs(document.querySelector('#panel').getBoundingClientRect().width - arg) < 0.01", 'la touche ← écrit %d' % want, lu="localStorage.getItem('rp_cols_v1')", arg=want)
    attendre_vue_stable(fr)
    v2 = fr.evaluate(VIEW)
    assert v2['zoom'] == v0['zoom'] and px(fr, v0, v2) <= 1, (v0, v2)                      # puis ← trois fois
    assert pg.errs == []


CANCELS = {
    'pointercancel': "(id) => document.querySelector('.ui-vsplit').dispatchEvent(new PointerEvent('pointercancel', { pointerId: id, bubbles: true }))",
    'lostpointercapture': "(id) => document.querySelector('.ui-vsplit').releasePointerCapture(id)",
    'blur': "() => window.dispatchEvent(new Event('blur'))",
}


@needs_pw
def test_a_cancelled_drag_writes_nothing_and_gives_the_width_back_in_each_tool(browser):
    pg = shell(browser, 1440, 900)
    for tid in ('bg', 'dg', 'rp', 'rs'):
        fr = open_tool(pg, tid)
        t = TOOLS[tid]
        d, key = t['d'], KEYS.index(t['key'])
        fr.evaluate("() => document.querySelector('.ui-vsplit').addEventListener('pointerdown', e => { window.__pid = e.pointerId; })")
        focus_handle(fr)
        pg.keyboard.press('ArrowRight')                                                        # une largeur voulue écrite : d + 40
        attendre(fr, "localStorage.getItem(arg[0]) === String(arg[1])", 'd + 40 écrit', lu="localStorage.getItem(arg[0])", arg=[t['key'], d + 40])
        want = d + 40
        for kind, js in CANCELS.items():
            before = settled(fr, tid)
            assert abs(before['left']['w'] - want) < 0.01 and before['keys'][key] == str(want), (tid, kind, before['left'], before['keys'])
            x, y = handle_xy(pg, tid, fr)
            pg.mouse.move(x, y)
            pg.mouse.down()
            for i in range(1, 9):
                pg.mouse.move(x + 150 * i / 8, y)
            attendre(fr, "Math.abs(document.querySelector(arg[0]).getBoundingClientRect().width - arg[1]) < 0.01 && document.querySelector('.ui-vsplit').classList.contains('on')", 'le glissé suit le pointeur', lu="document.querySelector(arg[0]).getBoundingClientRect().width", arg=[t['left'], want + 150])
            fr.evaluate(js, fr.evaluate("() => window.__pid"))
            pg.mouse.move(x + 156, y + 4)                                                          # Chromium rend la capture (lostpointercapture) au prochain événement du pointeur
            attendre(fr, "Math.abs(document.querySelector(arg[0]).getBoundingClientRect().width - arg[1]) < 0.01 && !document.querySelector('.ui-vsplit').classList.contains('on')", '%s : la largeur revient, la poignée est lâchée' % kind,
                     lu="[document.querySelector(arg[0]).getBoundingClientRect().width, document.querySelector('.ui-vsplit').className]", arg=[t['left'], want])
            pg.mouse.up()
            s = settled(fr, tid)
            assert abs(s['left']['w'] - want) < 0.01 and s['now'] == str(want) and s['keys'][key] == str(want), (tid, kind, s['left'], s['now'], s['keys'])      # rien d'écrit, la largeur d'avant
            # les touches repartent de la largeur affichée
            focus_handle(fr)
            pg.keyboard.press('ArrowRight')
            want += 40
            attendre(fr, "localStorage.getItem(arg[0]) === String(arg[1]) && Math.abs(document.querySelector(arg[2]).getBoundingClientRect().width - arg[1]) < 0.01", '%s : → repart de la largeur affichée (%d)' % (kind, want), lu="localStorage.getItem(arg[0])", arg=[t['key'], want, t['left']])
        back(pg)
    assert pg.errs == []


@needs_pw
def test_nothing_is_written_when_the_window_is_resized_or_the_tool_is_hidden_and_shown(browser):
    pg = shell(browser, 1440, 900, keys={k: '948' for k in KEYS})
    NOW = "() => document.querySelector('.ui-vsplit').getAttribute('aria-valuenow')"
    KEYS_NOW = "() => ['bg_cols_v1', 'dg_cols_v1', 'rp_cols_v1', 'rs_cols_v1'].map(k => localStorage.getItem(k))"
    for tid in ('bg', 'dg', 'rp', 'rs'):
        fr = open_tool(pg, tid)
        attendre(fr, "document.querySelector('.ui-vsplit').getAttribute('aria-valuenow') === '948'", 'la largeur voulue, 948', lu=NOW)
        assert fr.evaluate(KEYS_NOW) == ['948'] * len(KEYS)
        # la fenêtre 1 440 → 1 200 → 1 440 : l'affichage est borné puis rendu, la clé n'est pas touchée
        pg.set_viewport_size({'width': 1200, 'height': 800})
        attendre(fr, "document.querySelector('.ui-vsplit').getAttribute('aria-valuenow') === '708'", 'la largeur bornée à 1 200, 708', lu=NOW)
        assert fr.evaluate(KEYS_NOW) == ['948'] * len(KEYS)
        pg.set_viewport_size({'width': 1440, 'height': 900})
        attendre(fr, "document.querySelector('.ui-vsplit').getAttribute('aria-valuenow') === '948'", 'la largeur rendue à 1 440, 948', lu=NOW)
        assert fr.evaluate(KEYS_NOW) == ['948'] * len(KEYS)
        # l'outil caché par le shell, la fenêtre changée pendant l'absence, puis l'outil montré
        back(pg)
        assert fr.evaluate(NOW) == '948' and fr.evaluate(KEYS_NOW) == ['948'] * len(KEYS)
        pg.set_viewport_size({'width': 1200, 'height': 800})
        pg.wait_for_timeout(300)
        assert fr.evaluate(NOW) == '948' and fr.evaluate(KEYS_NOW) == ['948'] * len(KEYS)        # caché : rien ne change
        fr = open_tool(pg, tid)
        attendre(fr, "document.querySelector('.ui-vsplit').getAttribute('aria-valuenow') === '708'", 'la largeur bornée au retour, 708', lu=NOW)
        assert fr.evaluate(KEYS_NOW) == ['948'] * len(KEYS)
        pg.set_viewport_size({'width': 1440, 'height': 900})
        attendre(fr, "document.querySelector('.ui-vsplit').getAttribute('aria-valuenow') === '948'", 'la largeur rendue, 948', lu=NOW)
        assert fr.evaluate(KEYS_NOW) == ['948'] * len(KEYS)
        back(pg)
    assert pg.errs == []


@needs_pw
def test_the_briefing_preview_rendered_while_the_tool_is_hidden_is_scaled_when_it_is_shown_again(browser):
    pg = shell(browser, 1440, 900)
    fr = open_tool(pg, 'bg')
    PAGE = "() => { const p = document.querySelector('#preview .page'), w = document.getElementById('preview-wrap'); return { tf: p.style.transform, right: p.getBoundingClientRect().right, wrapRight: w.getBoundingClientRect().left + w.clientWidth }; }"
    focus_handle(fr)
    pg.keyboard.press('End')
    attendre(fr, "document.querySelector('#preview .page').style.transform !== ''", 'la page mise à l’échelle à la borne haute', lu="document.querySelector('#preview .page').style.transform")
    back(pg)
    fr.evaluate("() => renderPreview()")                                                     # un rendu forcé pendant que le Briefing Generator est caché : la largeur lue est nulle
    fr = open_tool(pg, 'bg')
    attendre(fr, "(() => { const p = document.querySelector('#preview .page'), w = document.getElementById('preview-wrap'); return /^scale\\(/.test(p.style.transform) && p.getBoundingClientRect().right <= w.getBoundingClientRect().left + w.clientWidth + 0.5; })()",
             'la page entière dans l’aperçu au retour', lu='(%s)()' % PAGE)
    p = fr.evaluate(PAGE)
    assert p['right'] <= p['wrapRight'] + 0.5, p
    assert pg.errs == []


# ---------- Recon Station : la photo et ses annotations suivent la place ----------

RS_GEO = """() => { const a = STATE.annotations.find(x => x.id === RSD.sel), cv = document.getElementById('preview-canvas').getBoundingClientRect(), pn = document.getElementById('preview-panel').getBoundingClientRect(),
  hs = RSD.hs.filter(h => h.el.classList.contains('corner')).map(h => { const b = h.el.getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; });
  const xs = hs.map(p => p[0]), ys = hs.map(p => p[1]);
  const want = [cv.x + a.x * cv.width, cv.y + a.y * cv.height, cv.x + (a.x + a.w) * cv.width, cv.y + (a.y + a.h) * cv.height];
  const got = hs.length === 4 ? [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)] : null;
  return { cv: [cv.x, cv.y, cv.width, cv.height], panel: [pn.x, pn.y, pn.width, pn.height], want: want, got: got, dev: got ? Math.max(...want.map((v, i) => Math.abs(v - got[i]))) : null, n: RSD.hs.length }; }"""
RS_PNG = """async () => {
  window.__png = null;
  const o = URL.createObjectURL.bind(URL);
  URL.createObjectURL = b => { window.__png = b; return o(b); };
  await exportPNG('banc');
  for (let i = 0; i < 200 && !window.__png; i++) await new Promise(r => setTimeout(r, 100));
  URL.createObjectURL = o;
  if (!window.__png) return null;
  const buf = await window.__png.arrayBuffer(), h = await crypto.subtle.digest('SHA-256', buf);
  return { size: buf.byteLength, sha: Array.from(new Uint8Array(h)).map(x => x.toString(16).padStart(2, '0')).join('') };
}"""


@needs_pw
def test_the_rs_photo_and_a_selected_annotation_follow_the_handle(browser):
    pg = shell(browser, 1440, 900)
    fr = open_tool(pg, 'rs')
    attendre(fr, "SOURCE_READY === true && !document.getElementById('preview-canvas').hidden", 'une photo chargée', lu="[SOURCE_READY, document.getElementById('preview-canvas').hidden]")
    fr.evaluate("() => { const a = STATE.annotations.find(x => x.type === 'rect' && !x.angle); rsdSelect(a.id); if (RSD.ro) RSD.ro.disconnect(); }")        # une annotation choisie (l'observateur de taille de RS coupé : le recalage ne peut venir que de onWidth) : ses poignées sont sur elle
    hi = 1440 - 12 - 480
    seen, sizes, shas = {}, {}, {}
    for name, act in (('420', None), ('+260', 'drag'), ('haute', 'End')):
        if act == 'drag':
            drag(pg, 'rs', fr, handle_xy(pg, 'rs', fr)[0] + 260)
        elif act == 'End':
            focus_handle(fr)
            pg.keyboard.press('End')
        want = {'420': 420, '+260': 680, 'haute': hi}[name]
        attendre(fr, "(() => { const g = (%s)(); return Math.abs(document.getElementById('editor-panel').getBoundingClientRect().width - %d) < 0.01 && g.dev !== null && g.dev <= 1; })()" % (RS_GEO.strip(), want),
                 'les poignées sur l’annotation à 1 px près (%s)' % name, lu="(%s)()" % RS_GEO.strip())
        g = fr.evaluate(RS_GEO)
        seen[name] = g
        assert g['got'] is not None and g['dev'] <= 1, (name, g)
        assert abs(g['panel'][2] - (1440 - 12 - want)) < 0.01
        # le canevas reste dans l'aperçu
        assert g['cv'][0] >= g['panel'][0] - 0.01 and g['cv'][0] + g['cv'][2] <= g['panel'][0] + g['panel'][2] + 0.01 and g['cv'][1] + g['cv'][3] <= g['panel'][1] + g['panel'][3] + 0.01, (name, g)
        shas[name] = fr.evaluate(RS_PNG)
        assert shas[name] is not None, name
    assert seen['+260']['cv'][2] != seen['420']['cv'][2] or seen['haute']['cv'][2] != seen['420']['cv'][2]      # le canevas a bien changé de place d'un cas à l'autre
    assert shas['420'] == shas['+260'] == shas['haute'], shas                                                  # l'export ne dépend pas de la largeur de l'aperçu
    assert fr.evaluate("() => RSD.sel !== null") is True
    assert pg.errs == []
