"""Les cibles au doigt (44 px), les champs à 16 px, la barre de l'accueil qui se replie sous « ⋯ », la raison d'une ligne grisée.
Les textes (CHANGELOG, numéro de dev) et le CSS commun, lus dans les sources ; puis le shell construit (dist/dcs_mission_plan.html, chromium, aucun réseau),
joué au doigt et à la souris. Les contrôles passent par le DOM."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from _navigateur import CHROMIUM
import banc_outil  # noqa: E402
from banc_attente import attendre, attendre_images, attendre_lecture_stable, attendre_menu, attendre_outil, attendre_shell, exemple
from _changelog import section_contenant  # noqa: E402
from test_route_heures import dg_show, open_dg, open_rp, route_open, shell as shell_route  # noqa: E402
try:
    import playwright.sync_api  # noqa: F401
    HAS_PW = CHROMIUM.exists()
except ImportError:
    HAS_PW = False
needs_pw = pytest.mark.skipif(not HAS_PW, reason='playwright ou chromium absent')

SHELL = 'file://' + str(ROOT / 'dist' / 'dcs_mission_plan.html')

TEXT_TOUCH = ("**Easier to touch with a finger**\n"
              "- On a touch screen, every button, list and field is at least 44 px tall and wide; with a mouse nothing changes.\n"
              "- On a touch screen, the tool's name and its ▾ at the start of the toolbar are at least 44 px wide too.\n"
              "- On a phone, fields use 16 px text, so the page no longer zooms in when you type (between 520 and 760 px wide, the Route Planner’s waypoint rows still use smaller text).\n")
TEXT_WHY = ("**Greyed-out commands say why**\n"
            "- In the “⋯” menu, a command that cannot be used shows the reason under it, such as HQ’s Example when the Wing configuration is provided by another tool.\n")
TEXT_HOME = ("### Home screen\n\n"
             "**The top bar fits on a phone**\n"
             "- What does not fit, theme and language, moves into a “⋯” menu at its right end, as in the tools; the theme name is no longer cut.\n")
TEXT_RP = ("**Map controls for the finger**\n"
           "- On a touch screen, zoom, search and the Point · Ref. · Read · Draw · Ruler modes are 44 px, and so is the handle between map and panel.\n")
TEXT_RP_TABS = ("**Tabs at the bottom on a phone**\n"
                "- On a phone or tablet, the map stays in view above the panel, which now has four tabs at the bottom of the screen — Route, Ref., Layers and Nav. — in the same bar as the Briefing and Datacard Generators; map and panel start at about half the screen each, and the handle still resizes them.\n"
                "- Below 520 px wide, a waypoint row takes two lines, the name on the first, altitude, speed and reference on the second; with a finger, its text is 16 px.\n")


def _unreleased():
    log = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
    return section_contenant(log, '**Easier to touch with a finger**')


def _section(text, title):
    return text.split('\n### %s\n' % title, 1)[1].split('\n### ', 1)[0]


def test_the_changelog_says_what_the_lot_says_where_it_says_it():
    u = _unreleased()
    all_tools = _section(u, 'All tools')
    assert TEXT_TOUCH.rstrip('\n') in all_tools and TEXT_WHY.rstrip('\n') in all_tools                 # chaque entrée est là, sous sa rubrique
    assert '\n' + TEXT_HOME in u and u.count(TEXT_HOME) == 1
    rp = _section(u, 'Route Planner')
    assert TEXT_RP.rstrip('\n') in rp and TEXT_RP_TABS.rstrip('\n') in rp                 # chaque entrée est là, sous sa rubrique
    assert u.count(TEXT_TOUCH) == 1 and u.count(TEXT_WHY) == 1 and u.count(TEXT_RP) == 1


def test_the_common_stylesheet_has_the_finger_rules_under_coarse_pointers_only():
    src = (ROOT / 'ui_block.py').read_text(encoding='utf-8')
    i = src.index('@media (pointer: coarse) {\n  :where(')
    block44 = src[i:src.index('}\n}', i)]
    assert 'min-width: 44px; min-height: 44px' in block44 and ':where(' in block44
    j = src.index('@media (pointer: coarse) and (max-width: 719.98px) {')
    block16 = src[j:src.index('}\n}', j)]
    assert 'font-size: 16px' in block16 and ':is(' in block16
    # la règle des 44 px n'existe qu'une fois, dans la requête « pointeur grossier » (l'autre 44 px de la feuille est le bouton « ⋯ », déjà là avant le lot)
    assert src.count('{ min-width: 44px; min-height: 44px; }') == 1 and src.index('{ min-width: 44px; min-height: 44px; }') < src.index('@media (pointer: coarse) and (max-width: 719.98px)')
    assert '.tb-more-why' in src and 'color: var(--paper)' in src[src.index('.tb-more-why'):src.index('.tb-more-why') + 300]      # la raison se lit : la couleur du texte du menu
    assert ':not(.leaflet-container *)' in block44 and block44.startswith('@media (pointer: coarse) {\n  :where(')           # rien dans une carte Leaflet, à spécificité nulle
    assert 'getAttribute(\'data-mp-why\')' in src and 'u.el.title' not in src[src.index('function uiBarMoreWhy'):src.index('function uiBarMoreWhy') + 400]


def test_the_route_planner_rules_are_for_the_finger_alone():
    src = (ROOT / 'build_route_planner.py').read_text(encoding='utf-8')
    i = src.index('@media (pointer: coarse) {\n  .in { min-height: 44px; }')
    j = src.index('"""\nCSS = CSS.replace(', i)
    block = src[i:j]
    assert '.rp-split { height: 44px; }' in block and 'minmax(0, 1fr)' in block
    assert block.count('@media (pointer: coarse)') == block.count('@media')
    # la ligne de point : la hauteur seule, aucun 16 px sous 720 px, la police d'avant (le reste est listé au rapport du lot)
    assert '(max-width: 719.98px)' in block and 'font-size: 16px' not in block


# ---------- le shell construit ----------
@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=str(CHROMIUM), args=['--no-sandbox'])
        yield br
        br.close()


def new_page(br, w, h, touch, lang='fr', seed=''):
    ctx = br.new_context(viewport={'width': w, 'height': h}, has_touch=touch, is_mobile=touch, locale=lang + '-' + lang.upper())
    ctx.add_init_script("(() => { try { if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); localStorage.clear(); localStorage.setItem('lang_v1', '%s'); } } catch (e) {} })();" % lang)
    if seed:
        ctx.add_init_script(seed)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(('file:', 'data:', 'blob:')) else r.abort())
    pg.goto('about:blank')
    pg.goto(SHELL, wait_until='commit')
    attendre_shell(pg, 60000)        # un état (le shell chargé), plus 1,5 s fixes
    pg.errs = errs
    return pg


RAIL = """() => {
  const vis = e => { if (!e) return false; const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && !e.hasAttribute('data-mp-off'); };
  const R = e => { const r = e.getBoundingClientRect(); return [Math.round(r.width * 10) / 10, Math.round(r.height * 10) / 10]; };
  const ctrl = document.querySelector('.rail .ctrl'), more = document.getElementById('tb-more-btn');
  const theme = ctrl.querySelector('.tbm-trigger'), flag = document.getElementById('flag-btn');
  return { more: vis(more), moreSize: more ? R(more) : null, theme: vis(theme), flag: vis(flag), fm: vis(document.getElementById('btn-fm')),
    open: vis(document.getElementById('btn-work-open')), save: vis(document.getElementById('btn-work-save')), example: vis(document.getElementById('btn-example')),
    scroll: [ctrl.scrollWidth, ctrl.clientWidth], pageOverflow: document.documentElement.scrollWidth > innerWidth + 1,
    sizes: Object.fromEntries(['btn-work-open', 'btn-work-save', 'btn-example', 'btn-fm', 'flag-btn'].map(id => [id, vis(document.getElementById(id)) ? R(document.getElementById(id)) : null])) }; }"""

ROWS = """() => { const p = document.querySelector('.tb-more-panel'); if (!p) return null;
  return [...p.querySelectorAll('.tbm-opt')].map(li => ({ txt: li.innerText.replace(/\\s+/g, ' ').trim(), chev: !!li.querySelector('.tb-more-chev'), why: !!li.querySelector('.tb-more-why') })); }"""


@needs_pw
@pytest.mark.parametrize('w,h', [(345, 590), (412, 915)])
def test_on_a_phone_the_home_bar_folds_the_language_and_the_theme_under_more(browser, w, h):
    pg = new_page(browser, w, h, True)
    r = pg.evaluate(RAIL)
    assert r['more'] and r['moreSize'] == [44, 44]
    assert not r['theme'] and not r['flag']
    assert r['open'] and r['save'] and r['example']                          # les fichiers restent (« Ouvrir un .miz… » avec eux : jamais sous « ⋯ »)
    assert r['fm'] or w == 345                                               # le Manuel reste, sauf à 345 px : le bouton du .miz prend sa place, il part sous « ⋯ » (étape 8 de la séquence)
    assert r['scroll'][0] <= r['scroll'][1] + 1 and not r['pageOverflow']      # la barre ne défile plus, la page non plus
    for k, size in r['sizes'].items():
        if size:
            assert size[0] >= 43.5 and size[1] >= 43.5, (k, size)
    pg.locator('#tb-more-btn').tap()
    attendre_menu(pg, '.tb-more-panel')
    rows = pg.evaluate(ROWS)
    names = [x['txt'].upper() for x in rows]
    assert len(rows) == (4 if w == 345 else 3)                                # le thème (une liste), « Tout effacer… » (R1633 : « Tout effacer » sous « ⋯ ») et la langue ; à 345 px, le Manuel en plus
    assert sum(1 for x in rows if x['chev']) == 1                             # « Thème ▸ » ouvre une liste
    assert any('THÈME' in n or 'THEME' in n for n in names) and any('LANGUE' in n or 'LANGUAGE' in n for n in names)
    assert pg.errs == []


@needs_pw
def test_on_a_phone_a_theme_is_chosen_from_the_menu_and_the_language_toggles(browser):
    pg = new_page(browser, 345, 590, True)
    pg.locator('#tb-more-btn').tap()
    attendre_menu(pg, '.tb-more-panel')
    rows = pg.evaluate(ROWS)
    t = [i for i, x in enumerate(rows) if x['chev']][0]
    pg.locator('.tb-more-panel .tbm-opt').nth(t).tap()
    attendre_menu(pg, '.tbm-panel'); attendre_menu(pg, '.tb-more-panel', ouvert=False)
    assert pg.evaluate(ROWS) is None                                          # la liste remplace le menu
    pg.locator('.tbm-panel .tbm-opt').nth(2).tap()
    attendre(pg, "document.body.getAttribute('data-theme') === 'modern-nato'", 'le thème modern-nato posé', lu="document.body.getAttribute('data-theme')")
    assert pg.evaluate("() => document.body.getAttribute('data-theme')") == 'modern-nato'
    pg.locator('#tb-more-btn').tap()
    attendre_menu(pg, '.tb-more-panel')
    before = pg.evaluate("() => document.documentElement.lang")
    lang = [i for i, x in enumerate(pg.evaluate(ROWS)) if not x['chev'] and x['txt'].upper().startswith(('LANGUE', 'LANGUAGE'))][0]
    pg.locator('.tb-more-panel .tbm-opt').nth(lang).tap()
    attendre(pg, 'document.documentElement.lang !== arg', 'la langue changée', lu='document.documentElement.lang', arg=before)
    assert pg.evaluate("() => document.documentElement.lang") != before
    pg.locator('#tb-more-btn').tap()
    attendre_menu(pg, '.tb-more-panel')
    assert pg.evaluate(ROWS) is not None
    pg.mouse.click(172, 570)                                                  # un toucher dehors ferme le menu
    attendre_menu(pg, '.tb-more-panel', ouvert=False)
    assert pg.evaluate(ROWS) is None
    assert pg.errs == []


@needs_pw
def test_with_a_mouse_the_home_bar_keeps_everything_in_view(browser):
    pg = new_page(browser, 1280, 800, False)
    r = pg.evaluate(RAIL)
    assert not r['more'] and r['theme'] and r['flag'] and r['fm'] and r['open'] and r['save'] and r['example']
    assert pg.evaluate("() => document.querySelectorAll('.rail [data-mp-off]').length") == 0
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_a_command_that_cannot_be_used_says_why_under_its_text(browser, lang):
    seed = "try { localStorage.setItem('wing_config_v1', JSON.stringify({ managedBy: 'Another Tool', shortName: 'TST' })); } catch (e) {}"
    pg = new_page(browser, 345, 590, True, lang, seed)
    pg.evaluate("() => openModule('hq')")
    pg.wait_for_selector('#iframe-hq', state='attached')
    attendre_images(attendre_outil(pg, 'hq', delai=30000), 2)        # un état (cadre chargé, barre posée, deux images), plus 2600 ms fixes
    f = pg.query_selector('#iframe-hq').content_frame()
    f.evaluate("() => document.getElementById('tb-more-btn').click()")
    attendre_menu(f, '.tb-more-panel')
    rows = f.evaluate("""() => [...document.querySelectorAll('.tb-more-panel .tbm-opt')].map(li => ({ txt: li.innerText.replace(/\\s+/g, ' ').trim().toUpperCase(),
        off: li.getAttribute('aria-disabled') === 'true', why: (li.querySelector('.tb-more-why') || {}).innerText || '',
        size: li.querySelector('.tb-more-why') ? getComputedStyle(li.querySelector('.tb-more-why')).fontSize : '',
        color: li.querySelector('.tb-more-why') ? getComputedStyle(li.querySelector('.tb-more-why')).color : '' }))""")
    pap = f.evaluate("() => { const t = document.createElement('span'); t.style.color = 'var(--paper)'; document.body.appendChild(t); const c = getComputedStyle(t).color; t.remove(); return c; }")
    ex = [x for x in rows if x['txt'].startswith(('EXEMPLE', 'EXAMPLE'))][0]
    assert ex['off'] and ex['size'] == '12px'
    assert ex['color'] == pap                                                   # la raison prend la couleur du texte du menu, pas le gris des lignes grisées
    assert ex['why'] == ('Configuration fournie par Another Tool' if lang == 'fr' else 'Configuration provided by Another Tool')
    # un toucher sur la ligne grisée n'ouvre rien et laisse le menu ouvert
    idx = rows.index(ex)
    f.locator('.tb-more-panel .tbm-opt').nth(idx).dispatch_event('click')
    attendre_images(f, 3)       # la ligne grisée ne doit rien ouvrir : les images de rendu sont passées
    assert f.evaluate("() => [...document.querySelectorAll('.ui-modal')].filter(m => m.getBoundingClientRect().height > 0).length") == 0
    assert f.evaluate("() => !!document.querySelector('.tb-more-panel')")
    # les lignes actives n'ont pas de seconde ligne
    assert all(not x['why'] for x in rows if not x['off'])
    # « Effacer » grisé (aucune mission) a un title mais aucune raison donnée : pas de seconde ligne
    clear = [x for x in rows if x['txt'].startswith(('EFFACER', 'CLEAR'))][0]
    assert clear['off'] and clear['why'] == ''
    assert pg.errs == []


@needs_pw
def test_without_a_managed_wing_the_example_row_is_active_and_has_no_second_line(browser):
    pg = new_page(browser, 345, 590, True)
    pg.evaluate("() => openModule('hq')")
    pg.wait_for_selector('#iframe-hq', state='attached')
    attendre_images(attendre_outil(pg, 'hq', delai=30000), 2)        # un état (cadre chargé, barre posée, deux images), plus 2600 ms fixes
    f = pg.query_selector('#iframe-hq').content_frame()
    f.evaluate("() => document.getElementById('tb-more-btn').click()")
    attendre_menu(f, '.tb-more-panel')
    rows = f.evaluate("""() => [...document.querySelectorAll('.tb-more-panel .tbm-opt')].map(li => ({ txt: li.innerText.replace(/\\s+/g, ' ').trim().toUpperCase(),
        off: li.getAttribute('aria-disabled') === 'true', col: !!li.querySelector('.tb-more-col') }))""")
    ex = [x for x in rows if x['txt'].startswith(('EXEMPLE', 'EXAMPLE'))][0]
    assert not ex['off'] and not ex['col'] and ex['txt'] in ('EXEMPLE', 'EXAMPLE')
    assert pg.errs == []


@needs_pw
def test_the_route_planner_map_controls_and_the_handle_are_44_px_with_a_finger(browser):
    pg, f = banc_outil.ouvert(browser, 'rp', 412, 915, touch=True)
    m = f.evaluate("""() => { const R = e => { const r = e.getBoundingClientRect(); return [Math.round(r.width * 10) / 10, Math.round(r.height * 10) / 10]; };
        const search = [...document.querySelectorAll('button, a, [role=button]')].find(e => /Rechercher sur la carte|Search the map/i.test(e.getAttribute('aria-label') || e.title || ''));
        return { nozoom: document.querySelectorAll('#map .leaflet-control-zoom').length, search: R(search),
          modes: [...document.querySelectorAll('#tapmode .tb-btn')].map(R) }; }""")
    assert m['nozoom'] == 0 and m['search'] == [44, 44]      # ni « + » ni « − » sur la carte (K15) ; la loupe à 44 px
    assert len(m['modes']) == 5 and all(h == 44 and w >= 43.5 for w, h in m['modes'])
    # la poignée n'existe qu'à partir de 720 px
    pg2, f2 = banc_outil.ouvert(browser, 'rp', 720, 915, touch=True)
    m2 = f2.evaluate("""() => { const sp = document.getElementById('rp-split'), a = sp.getBoundingClientRect(), b = sp.querySelector('.grip').getBoundingClientRect();
        return { h: Math.round(a.height * 10) / 10, centered: Math.abs((b.top + b.height / 2) - (a.top + a.height / 2)) <= 3 }; }""")
    assert m2['h'] == 44 and m2['centered']
    assert pg.errs == [] and pg2.errs == []


@needs_pw
def test_on_a_phone_fields_are_16_px_and_with_a_mouse_they_are_not_touched(browser):
    pg, f = banc_outil.ouvert(browser, 'bg', 345, 590, touch=True)
    small = f.evaluate("""() => [...document.querySelectorAll('input:not([type=checkbox]):not([type=radio]):not([type=hidden]):not([type=range]):not([type=file]):not([type=color]), select, textarea')]
        .filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && parseFloat(getComputedStyle(e).fontSize) < 16; }).length""")
    assert small == 0
    pg2, g = banc_outil.ouvert(browser, 'bg', 1280, 800, touch=False)
    sizes = g.evaluate("""() => [...document.querySelectorAll('input[type=text], select')].filter(e => e.getBoundingClientRect().width > 0).map(e => parseFloat(getComputedStyle(e).fontSize))""")
    assert sizes and max(sizes) < 16
    assert pg.errs == [] and pg2.errs == []


def _open(pg, tid, wait=2600):
    pg.evaluate("(id) => openModule(id)", tid)
    pg.wait_for_selector('#iframe-' + tid, state='attached')
    fr = attendre_outil(pg, tid, delai=30000)        # un état (le cadre chargé, sa barre posée, deux images), plus `wait` ms fixes
    attendre_images(fr, 2)
    return fr


@needs_pw
@pytest.mark.parametrize('w,h', [(345, 590), (412, 915)])
def test_the_briefing_generator_bottom_tabs_keep_their_content_floor_and_the_phase_bar_has_44_px_columns(browser, w, h):
    pg, f = banc_outil.ouvert(browser, 'bg', w, h, touch=True)
    r = f.evaluate("""() => { const bs = [...document.querySelectorAll('.tab-bar button')].filter(b => b.getBoundingClientRect().width > 0);
        return { n: bs.length, floor: [...new Set(bs.map(b => getComputedStyle(b).minWidth))],
          spill: bs.filter(b => { const r = b.getBoundingClientRect(), g = document.createRange(); g.selectNodeContents(b); return [...g.getClientRects()].some(q => q.width > 0 && (r.left - q.left > 1 || q.right - r.right > 1)); }).map(b => b.innerText.trim()),
          widths: bs.map(b => Math.round(b.getBoundingClientRect().width * 10) / 10) }; }""")
    assert r['n'] >= 4 and r['floor'] == ['auto'] and r['spill'] == []             # le texte reste dans sa case ; les onglets ne sont pas égalisés par un plancher de 44 px
    f.evaluate("() => { setFormat('full'); }")
    attendre(f, "state.meta.format === 'full' && !previewTimer && !!document.querySelector('.tab-bar button[data-tab=\"mission\"]')", 'le format complet posé, ses onglets affichés', lu="[state.meta.format, !!previewTimer]")
    f.evaluate("() => { document.querySelector('.tab-bar button[data-tab=\"mission\"]').click(); }")
    attendre(f, "[...document.querySelectorAll('.phase-bar')].some(b => b.getBoundingClientRect().width > 0)", "la barre de phases de l'onglet Mission affichée", lu="[...document.querySelectorAll('.phase-bar')].map(b => b.getBoundingClientRect().width)")
    attendre_lecture_stable(f, "() => [...document.querySelectorAll('.phase-bar')].filter(b => b.getBoundingClientRect().width > 0).map(b => [getComputedStyle(b).gridTemplateColumns, [...b.children].map(c => c.getBoundingClientRect().width)])", 'la barre de phases au repos (colonnes, largeurs)')
    p = f.evaluate("""() => { const bar = [...document.querySelectorAll('.phase-bar')].find(b => b.getBoundingClientRect().width > 0);
        const cols = getComputedStyle(bar).gridTemplateColumns.split(' ').map(parseFloat);
        return { cols: cols, over: [...bar.children].some((c, i) => i < cols.length && c.getBoundingClientRect().width > cols[i] + 0.5) }; }""")
    assert p['cols'][0] == 44 and p['cols'][2:] == [44, 44, 44, 44] and p['cols'][1] >= 40 and not p['over']
    assert pg.errs == []


@needs_pw
def test_the_recon_station_sliders_are_44_px_tall_and_draw_their_rail_on_the_track(browser):
    pg, f = banc_outil.ouvert(browser, 'rs', 412, 915, touch=True)
    r = f.evaluate("""() => { const e = document.getElementById('contrast-slider'); const cs = getComputedStyle(e); return { minH: cs.minHeight, bg: cs.backgroundColor }; }""")
    assert r['minH'] == '44px' and r['bg'] == 'rgba(0, 0, 0, 0)'                      # l'élément ne porte plus le dessin
    # la piste (4 px, khaki, 2 px d'arrondi) et le pouce recentré : le CSS du module (le rendu est comparé au pixel près à la base par le banc du lot)
    src = (ROOT / 'build_recon_station.py').read_text(encoding='utf-8')
    blk = src[src.index('@media (pointer: coarse) {{\n  .ed-slider {{ background: transparent; }}'):]
    blk = blk[:blk.index('}}\n\n')]
    assert '::-webkit-slider-runnable-track {{ height: 4px; background: var(--khaki); border-radius: 2px; }}' in blk
    assert '::-moz-range-track {{ height: 4px; background: var(--khaki); border-radius: 2px; }}' in blk
    assert '::-webkit-slider-thumb {{ margin-top: -5px; }}' in blk
    pg2, g = banc_outil.ouvert(browser, 'rs', 1280, 800, touch=False)                  # à la souris, la base : le rail est sur l'élément, 4 px
    m = g.evaluate("""() => { const e = document.getElementById('contrast-slider'); const cs = getComputedStyle(e); return { h: cs.height, minH: cs.minHeight, bg: cs.backgroundColor }; }""")
    assert m['h'] == '4px' and m['minH'] != '44px' and m['bg'] != 'rgba(0, 0, 0, 0)'
    assert pg.errs == [] and pg2.errs == []


@needs_pw
def test_the_44_px_rule_does_not_reach_inside_a_map_except_the_controls_the_route_planner_asks_for(browser):
    pg, f = banc_outil.ouvert(browser, 'rp', 412, 915, touch=True)
    r = f.evaluate("""() => { const m = document.querySelector('.leaflet-container');
        const mk = (tag, role) => { const e = document.createElement(tag); if (role) e.setAttribute('role', role); e.textContent = 'x'; m.appendChild(e); const h = getComputedStyle(e).minHeight; e.remove(); return h; };
        const out = document.createElement('button'); out.textContent = 'x'; document.body.appendChild(out); const outside = getComputedStyle(out).minHeight; out.remove();
        const R = e => { const q = e.getBoundingClientRect(); return [Math.round(q.width), Math.round(q.height)]; };
        return { inButton: mk('button'), inRole: mk('a', 'button'), inSelect: mk('select'), outside: outside,
          search: R(document.querySelector('.rp-search-btn')), modes: [...document.querySelectorAll('#tapmode .tb-btn')].map(b => R(b)[1]) }; }""")
    assert r['inButton'] != '44px' and r['inRole'] != '44px' and r['inSelect'] != '44px'      # un bouton, une croix de fiche (a role=button) ou une liste dans la carte : la règle ne les atteint pas
    assert r['outside'] == '44px'                                                              # hors de la carte, elle joue
    assert r['search'] == [44, 44] and r['modes'] == [44] * 5       # les commandes que le RP demande
    assert pg.errs == []


# ---------- le verrou de vitesse, la ligne d'une référence, la poignée entre les deux colonnes ----------
_LOCK = """(sel) => { const r = document.querySelectorAll(sel)[2]; r.scrollIntoView({ block: 'center' }); const e = r.querySelector('.gs-wrap input'), b = r.querySelector('.gs-lock');
  return { w: b.getBoundingClientRect().width, on: b.classList.contains('on'), focus: document.activeElement === e }; }"""
_FIT = """([sel, key, v]) => { const r = document.querySelectorAll(sel)[2], e = r.querySelector(key), old = e.value; e.value = v; const ok = e.scrollWidth <= e.clientWidth; e.value = old; return ok; }"""


@needs_pw
@pytest.mark.parametrize('w,h', [(360, 740), (390, 844), (480, 900), (768, 1024)])
def test_the_speed_lock_is_wide_and_leaves_the_middle_of_the_field_to_the_finger(browser, w, h):
    pg = shell_route(browser, w, h, touch=True)
    for tool, rows in (('rp', '#pts .pt-row.pts'), ('dg', '#editor .pt-row.pts')):
        if tool == 'rp':
            f = open_rp(pg)
            route_open(f)
        else:
            f = open_dg(pg)
            dg_show(f, 'nav')
        attendre_lecture_stable(f, "() => [...document.querySelectorAll('%s')].map(r => r.getBoundingClientRect().width)" % rows, 'les rangées de points posées')
        before = f.evaluate(_LOCK, rows)
        assert before['w'] >= (38 if w == 360 else 43.5) and before['w'] <= 44.5, (tool, before)
        attendre_images(f, 3)
        field = f.locator(rows).nth(2).locator('.gs-wrap input')
        box = field.bounding_box()
        pg.touchscreen.tap(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
        attendre(f, "document.activeElement === document.querySelectorAll(arg)[2].querySelector('.gs-wrap input')", 'le champ de vitesse a le focus (%s)' % tool, arg=rows, lu='document.activeElement.className')
        assert f.evaluate(_LOCK, rows)['on'] == before['on'], tool                       # le verrou n'a pas bougé
        if w == 360:                                                                     # sous Cold War OTAN, le thème par défaut
            for key, v in (('[data-k="alt"]', '8888'), ('[data-k="alt"]', '28888'), ('.gs-wrap input', '888')):
                assert f.evaluate(_FIT, [rows, key, v]), (tool, key, v)
        f.evaluate("() => document.activeElement.blur()")
    assert pg.errs == []


@needs_pw
@pytest.mark.parametrize('w,h', [(390, 844), (768, 1024)])
def test_a_reference_row_has_a_44_px_number_and_cross(browser, w, h):
    pg = shell_route(browser, w, h, touch=True)
    f = open_rp(pg)
    f.evaluate("() => { const b = document.querySelector('#tab-bar [data-tab=\"refs\"]'); if (b) b.click(); }")
    attendre(f, "!!document.querySelector('#refs .pt-row') && document.querySelector('#refs .pt-row').getBoundingClientRect().width > 0", "une ligne de référence affichée")
    m = f.evaluate("""() => { const R = e => { const r = e.getBoundingClientRect(); return [r.width, r.height, r.left, r.right]; }; const row = document.querySelector('#refs .pt-row');
      return { num: R(row.querySelector('.pt-num')), del: R(row.querySelector('.pt-del')), row: R(row), gap: getComputedStyle(row).columnGap, cols: getComputedStyle(row).gridTemplateColumns.split(' ').map(parseFloat) }; }""")
    assert all(abs(v - 44) <= .5 for v in m['num'][:2] + m['del'][:2]), m
    assert m['gap'] == '4px' and m['cols'][0] == 44 and m['cols'][2:] == [58, 66, 44] and m['del'][3] <= m['row'][3] + .5, m
    assert pg.errs == []


@needs_pw
def test_the_handle_between_the_two_columns_is_44_px_wide_and_covers_no_control(browser):
    pg = shell_route(browser, 1024, 768, touch=True)
    f = open_rp(pg)
    attendre_lecture_stable(f, "() => document.querySelector('.ui-vsplit').getBoundingClientRect().left", 'la poignée posée')
    m = f.evaluate("""() => { const s = document.querySelector('.ui-vsplit'), g = s.querySelector('.grip').getBoundingClientRect(), cx = g.left + g.width / 2, cy = g.top + g.height / 2;
      const hit = []; for (let dx = -26; dx <= 26; dx++) if (s.contains(document.elementFromPoint(cx + dx, cy))) hit.push(dx);
      const zone = [cx - 22, cx + 22, cy - 66, cy + 66];
      const vis = [...document.querySelectorAll('.rp-search-btn, .rp-full-btn, .ui-foldic, .ui-fold-head, .ed-head')].filter(e => e.getBoundingClientRect().width > 0);
      const covered = vis.filter(e => { const r = e.getBoundingClientRect(); return r.right > zone[0] && r.left < zone[1] && r.bottom > zone[2] && r.top < zone[3]; }).map(e => e.className);
      const folds = vis.filter(e => e.matches('.ui-foldic, .ui-fold-head, .ed-head')).map(e => e.getBoundingClientRect().right);
      return { w: hit.length, h: getComputedStyle(s, '::before').height, grip: getComputedStyle(s).width, covered: covered, search: vis.some(e => e.matches('.rp-search-btn')), foldRight: Math.max(...folds), left: zone[0] }; }""")
    assert 43 <= m['w'] <= 45 and m['h'] == '132px' and m['grip'] == '12px', m
    assert m['search'] and m['covered'] == [] and m['foldRight'] <= m['left'], m        # ni la loupe, ni un bouton de repli (à aucun défilement du panneau : ils finissent à gauche de la zone)
    assert pg.errs == []
