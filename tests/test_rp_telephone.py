"""Route Planner on a phone (under 720 px): the map or the panel, never both. A fifth tab, « Carte », gives the whole screen to the map; the other tabs give it to the panel, and the map keeps its view.
Played on the built shell (dist/dcs_mission_plan.html, chromium, no network); everything is read through the DOM."""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
from test_onglets_rp import BAR, browser, needs_pw, rp  # noqa: E402,F401
from banc_attente import (attendre, attendre_fenetre, attendre_images, attendre_mise_en_page, attendre_outil, quitter_rp, revenir_rp, viser)  # noqa: E402

PHONE = (390, 844)
PANEL_TABS = ('route', 'refs', 'layers', 'nav')
LABELS = {'fr': ['Carte', 'Route', 'Réf.', 'Calques', 'Nav.'], 'en': ['Map', 'Route', 'Ref.', 'Layers', 'Nav.']}

STATE = """() => { const vu = s => { const e = document.querySelector(s); return !!e && e.getClientRects().length > 0; };
  const h = s => vu(s) ? document.querySelector(s).getBoundingClientRect().height : 0;
  return { tab: document.body.dataset.activeTab, map: h('.mapwrap'), panel: h('#panel'), split: h('#rp-split'), bar: h('#tab-bar'), app: h('#app'), mapTab: vu('#tab-bar [data-tab="map"]'),
    secs: [...document.querySelectorAll('#panel > .ed-section')].filter(s => s.getClientRects().length > 0).map(s => s.dataset.section) }; }"""
VIEW = "() => { const c = __RP.map.getCenter(); return { lat: c.lat, lng: c.lng, z: __RP.map.getZoom() }; }"
# per axis, in screen pixels: after a resize Leaflet reads the centre back from a whole-pixel origin, half a pixel on each axis at most
DRIFT = "([a, b]) => { const p = __RP.map.project([a.lat, a.lng], a.z), q = __RP.map.project([b.lat, b.lng], a.z); return Math.max(Math.abs(p.x - q.x), Math.abs(p.y - q.y)); }"
DECOR = """() => [...document.querySelectorAll('#map .leaflet-marker-icon, #map .wp-lbl')].filter(e => e.getClientRects().length)
  .map(e => { const r = e.getBoundingClientRect(); return [e.className.split(' ')[0], e.textContent, Math.round(r.x), Math.round(r.y), Math.round(r.width)].join('|'); }).sort()"""
STORE = "() => JSON.stringify(Object.keys(localStorage).sort().map(k => [k, localStorage.getItem(k)]))"


def state(fr):
    return fr.evaluate(STATE)


def go(fr, tid):
    """The user taps a tab of the bottom bar."""
    fr.locator('#tab-bar [data-tab="%s"]' % tid).click()
    attendre(fr, 'document.body.dataset.activeTab === arg', 'l\'onglet %s ouvert' % tid, lu='document.body.dataset.activeTab', arg=tid)
    attendre_images(fr, 2)
    attendre_mise_en_page(fr)


def assert_map_only(fr):
    s = state(fr)
    assert s['tab'] == 'map' and s['panel'] == 0 and s['split'] == 0 and abs(s['map'] - s['app']) <= 1 and s['map'] > 0, s


def assert_panel_only(fr, tid):
    s = state(fr)
    assert s['tab'] == tid and s['map'] == 0 and s['split'] == 0 and abs(s['panel'] - s['app']) <= 1 and s['secs'] == [tid], s


def same(fr, before, what='', tol=0.5):
    now = fr.evaluate(VIEW)
    d = fr.evaluate(DRIFT, [before, now])
    assert now['z'] == before['z'] and d <= tol + 1e-6, (what, before, now, d)


def aim(fr):
    viser(fr, 34.9137, 33.0471, 10)
    return fr.evaluate(VIEW)


def resize(pg, fr, w, h):
    pg.set_viewport_size({'width': w, 'height': h})
    attendre_fenetre(pg, w, h)
    attendre_images(fr, 3)
    attendre_mise_en_page(fr)


def centred_on(fr, kind, i, tol=0.5):
    p = fr.evaluate("([k, i]) => { const p = (k === 'ref' ? S.refs : S.points)[i]; return { lat: p.lat, lng: p.lon, z: __RP.map.getZoom() }; }", [kind, i])
    d = fr.evaluate(DRIFT, [p, fr.evaluate(VIEW)])
    assert d <= tol + 1e-6, (kind, i, p, fr.evaluate(VIEW), d)


# ---------- each tab and its place ----------
@needs_pw
@pytest.mark.parametrize('w,h', [PHONE, (719, 800)])
def test_on_a_phone_the_tool_opens_on_the_map_and_each_tab_takes_the_whole_place(browser, w, h):
    pg, fr = rp(browser, w, h)
    assert fr.evaluate("() => [...document.querySelectorAll('#tab-bar [role=tab]')].map(b => b.dataset.tab)") == ['map'] + list(PANEL_TABS)
    assert state(fr)['mapTab']
    assert_map_only(fr)
    for tid in PANEL_TABS:
        go(fr, tid)
        assert_panel_only(fr, tid)
        go(fr, 'map')
        assert_map_only(fr)
    assert fr.evaluate("() => document.getElementById('tab-map').getAttribute('aria-controls') === document.querySelector('.mapwrap').id")
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_from_720_px_there_is_no_map_tab_and_the_map_stays_above_the_panel(browser):
    pg, fr = rp(browser, 720, 800)
    s = state(fr)
    assert s['tab'] == 'route' and not s['mapTab'] and s['split'] == 44 and s['secs'] == ['route'], s
    assert abs(s['map'] - 0.52 * (s['app'] - 44)) <= 1 and abs(s['panel'] - 0.48 * (s['app'] - 44)) <= 1, s
    ws = [t['w'] for t in fr.evaluate(BAR)['tabs'] if t['id'] != 'map']
    assert len(ws) == 4 and max(ws) - min(ws) <= 0.5 and abs(sum(ws) - (720 - 8 - 3 * 2)) <= 1, ws       # the hidden tab takes no room and no gap
    # neither visible nor reachable from the keyboard: the arrows go round the four others
    fr.evaluate("() => document.querySelector('#tab-bar [data-tab=route]').focus()")
    for key, want in (('ArrowLeft', 'nav'), ('ArrowRight', 'route'), ('End', 'nav'), ('Home', 'route')):
        pg.keyboard.press(key)
        attendre(fr, 'document.body.dataset.activeTab === arg', 'onglet %s après %s' % (want, key), lu='document.body.dataset.activeTab', arg=want)
    assert fr.evaluate("() => document.querySelector('#tab-bar [data-tab=map]').tabIndex") == -1
    assert pg.errs == []
    pg.context.close()


@needs_pw
@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_the_five_labels_are_whole_at_360_px(browser, lang):
    pg, fr = rp(browser, 360, 780, True, lang)
    b = fr.evaluate(BAR)
    assert b['shown'] and not b['scrolls'] and [t['label'] for t in b['tabs']] == LABELS[lang]
    assert all(t['fits'] for t in b['tabs']), b['tabs']
    ws = [t['w'] for t in b['tabs']]
    assert max(ws) - min(ws) <= 0.5
    assert pg.errs == []
    pg.context.close()


# ---------- the view does not move ----------
@needs_pw
@pytest.mark.parametrize('w,h', [PHONE, (719, 800), (360, 641)])
def test_going_to_the_panel_and_back_gives_the_same_centre_and_zoom(browser, w, h):
    pg, fr = rp(browser, w, h)
    v0 = aim(fr)
    for tid in PANEL_TABS:
        go(fr, tid)
        go(fr, 'map')
        same(fr, v0, tid)
    go(fr, 'route')
    go(fr, 'nav')                                      # from a panel tab to another, then back
    go(fr, 'map')
    same(fr, v0, 'two tabs')
    # the window changes height while the map is hidden: Leaflet reads a map without a size, the view comes back all the same
    v1 = fr.evaluate(VIEW)
    go(fr, 'refs')
    resize(pg, fr, w, h - 131)
    resize(pg, fr, w, h)
    go(fr, 'map')
    same(fr, v1, 'resized while hidden')
    v2 = fr.evaluate(VIEW)
    go(fr, 'refs')
    resize(pg, fr, w, h - 101)
    go(fr, 'map')
    same(fr, v2, 'another height on the way back')
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_a_position_validated_with_the_map_hidden_wins_when_the_map_comes_back(browser):
    pg, fr = rp(browser, *PHONE)
    v0 = aim(fr)
    go(fr, 'route')
    field = fr.locator('#pts .pt-pos[data-i="1"] [data-pk="coord"]')
    field.fill('34.80137 33.20471')
    field.press('Enter')
    attendre(fr, 'Math.abs(S.points[1].lat - 34.80137) < 1e-6 && Math.abs(S.points[1].lon - 33.20471) < 1e-6', 'le point 1 déplacé')
    assert_panel_only(fr, 'route')
    go(fr, 'map')
    assert fr.evaluate('__RP.map.getZoom()') == v0['z']
    centred_on(fr, 'wp', 1)
    # what was redrawn with the map hidden (labels measured and placed) is as if drawn on the visible map
    drawn = fr.evaluate(DECOR)
    fr.evaluate('() => { drawLayers(); drawRoute(); drawRefs(); }')
    attendre_images(fr, 3)
    assert drawn == fr.evaluate(DECOR) and drawn
    assert pg.errs == []
    pg.context.close()


@needs_pw
@pytest.mark.parametrize('from_tab', ['map', 'route'])
def test_after_another_tool_the_map_has_the_same_view(browser, from_tab):
    pg, fr = rp(browser, *PHONE)
    v0 = aim(fr)
    if from_tab != 'map':
        go(fr, from_tab)
    quitter_rp(pg, 'dg')
    revenir_rp(pg, fr)
    assert state(fr)['tab'] == from_tab                # the open tab is kept
    go(fr, 'map')
    assert_map_only(fr)
    same(fr, v0, from_tab)
    assert pg.errs == []
    pg.context.close()


# ---------- what leads to the map opens it ----------
@needs_pw
def test_tapping_a_waypoint_number_or_a_reference_letter_opens_the_map_centred_on_it(browser):
    pg, fr = rp(browser, *PHONE)
    v0 = aim(fr)
    go(fr, 'route')
    fr.locator('#pts .pt-row[data-i="2"] [data-act="select"]').click()
    attendre(fr, "document.body.dataset.activeTab === 'map' && sel === 2", 'la Carte, le point 2 choisi', lu='[document.body.dataset.activeTab, sel]')
    attendre_mise_en_page(fr)
    assert_map_only(fr)
    assert fr.evaluate('__RP.map.getZoom()') == v0['z']
    centred_on(fr, 'wp', 2)
    # « + Réf. » with the map hidden: at the centre the map will show
    seen = fr.evaluate(VIEW)
    go(fr, 'refs')
    n = fr.evaluate('S.refs.length')
    fr.locator('#btn-add-ref').click()
    attendre(fr, 'S.refs.length === arg', 'une référence de plus', lu='S.refs.length', arg=n + 1)
    assert fr.evaluate(DRIFT, [seen, fr.evaluate("({ lat: S.refs[S.refs.length - 1].lat, lng: S.refs[S.refs.length - 1].lon, z: __RP.map.getZoom() })")]) <= 0.5
    assert_panel_only(fr, 'refs')
    go(fr, 'map')
    fr.evaluate('() => __RP.map.panBy([90, 60], { animate: false })')
    go(fr, 'refs')
    fr.locator('#refs .pt-row[data-i="%d"] [data-act="select"]' % n).click()
    attendre(fr, "document.body.dataset.activeTab === 'map' && selR === arg", 'la Carte, la référence choisie', lu='[document.body.dataset.activeTab, selR]', arg=n)
    attendre_mise_en_page(fr)
    centred_on(fr, 'ref', n)
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_a_view_asked_with_the_map_hidden_wins_and_gives_its_centre_to_a_new_reference(browser):
    pg, fr = rp(browser, *PHONE)
    aim(fr)
    go(fr, 'refs')
    fr.evaluate("() => setTheatre('Syria')" if fr.evaluate('S.theatre') != 'Syria' else "() => setTheatre('Caucasus')")
    attendre(fr, 'pendingView !== null', 'une vue en attente')
    want = fr.evaluate('theatreOf(S.theatre)')
    fr.locator('#btn-add-ref').click()
    p = fr.evaluate('S.refs[S.refs.length - 1]')
    assert abs(p['lat'] - want['c'][0]) < 1e-5 and abs(p['lon'] - want['c'][1]) < 1e-5, (p, want)
    go(fr, 'map')
    assert fr.evaluate('pendingView') is None and fr.evaluate('__RP.map.getZoom()') == want['z']
    assert pg.errs == []
    pg.context.close()


@needs_pw
@pytest.mark.parametrize('kind', ['image', 'strips'])
def test_the_export_opens_the_map_first(browser, kind):
    pg, fr = rp(browser, *PHONE)
    v0 = aim(fr)
    go(fr, 'nav')
    fr.locator('#btn-export-menu').click()
    fr.locator('#ex-panel [data-k="%s"]' % ('bg' if kind == 'image' else 'band')).click()
    if kind == 'image':
        attendre(fr, "EXP.on && document.body.classList.contains('rp-mapfull-exp')", 'le cadre d\'export ouvert')
        attendre_mise_en_page(fr)
        s = state(fr)
        assert s['tab'] == 'map' and s['bar'] == 0 and s['panel'] == 0 and abs(s['map'] - s['app']) <= 1 and s['app'] > 700, s
        same(fr, v0, 'export frame')
        fr.locator('#exp-cancel').click()
        attendre(fr, '!EXP.on', 'le cadre fermé')
    else:
        attendre(fr, "!document.getElementById('bnd-modal').hidden", 'la fenêtre des bandes')
        assert state(fr)['tab'] == 'map' and fr.evaluate('__RP.map.getSize().y') > 600
        fr.locator('#bnd-close').click()
        attendre(fr, "document.getElementById('bnd-modal').hidden", 'la fenêtre fermée')
    attendre_mise_en_page(fr)
    assert_map_only(fr)
    assert state(fr)['bar'] == 68
    same(fr, v0, kind)
    assert pg.errs == []
    pg.context.close()


@needs_pw
@pytest.mark.parametrize('how', ['draw', 'button'])
def test_the_large_map_from_the_map_tab_comes_back_to_it(browser, how):
    pg, fr = rp(browser, *PHONE)
    v0 = aim(fr)
    enter = '#tapmode [data-tap="draw"]' if how == 'draw' else '.rp-full-btn'
    fr.locator(enter).click()
    attendre(fr, "document.body.classList.contains('rp-mapfull')", 'la carte en grand')
    attendre_mise_en_page(fr) if how == 'draw' else attendre_images(fr, 3)
    s = state(fr)
    assert s['tab'] == 'map' and s['bar'] == 0 and s['panel'] == 0 and abs(s['map'] - s['app']) <= 1 and s['map'] > 700, s
    same(fr, v0, how + ' open')
    # touching a time under a point of the large map: the map stays
    fr.evaluate('openTimeEdit(1)')
    assert state(fr)['tab'] == 'map' and state(fr)['map'] > 700
    if how == 'draw':
        fr.evaluate("setTapMode('read')")
    else:
        fr.locator('.rp-full-btn').click()
    attendre(fr, "!document.body.classList.contains('rp-mapfull')", 'la carte revenue')
    attendre_images(fr, 3)
    attendre_mise_en_page(fr)
    assert_map_only(fr)
    assert state(fr)['bar'] == 68
    same(fr, v0, how + ' closed')
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_time_under_a_point_opens_the_route_tab_and_a_tap_mode_changes_no_tab(browser):
    pg, fr = rp(browser, *PHONE)
    v0 = aim(fr)
    for mode in ('wp', 'ref', 'ruler', 'read'):
        fr.locator('#tapmode [data-tap="%s"]' % mode).click()
        attendre(fr, 'tapMode === arg', 'le mode %s' % mode, lu='tapMode', arg=mode)
        assert state(fr)['tab'] == 'map'
    fr.evaluate('openTimeEdit(2)')
    attendre(fr, "document.body.dataset.activeTab === 'route' && document.activeElement.dataset.tmi === '2'", 'l\'onglet Route, le champ d\'heure du point 2',
             lu='[document.body.dataset.activeTab, document.activeElement.className]')
    assert_panel_only(fr, 'route')
    go(fr, 'map')
    same(fr, v0, 'after the time field')
    assert pg.errs == []
    pg.context.close()


# ---------- the on-screen keyboard ----------
@needs_pw
def test_the_keyboard_on_a_panel_field_leaves_the_whole_place_to_the_panel(browser):
    pg, fr = rp(browser, *PHONE)
    v0 = aim(fr)
    go(fr, 'route')
    fr.evaluate("() => { const e = document.querySelector('#pts .pt-pos[data-i=\"2\"] [data-pk=\"coord\"]'); e.id = 'kb-probe'; e.focus(); }")
    pg.set_viewport_size({'width': 390, 'height': 500})
    attendre_fenetre(pg, 390, 500)
    attendre(fr, "document.documentElement.classList.contains('ui-kb')", 'le clavier ouvert')
    attendre_images(fr, 4)
    s = state(fr)
    assert s['tab'] == 'route' and s['map'] == 0 and s['split'] == 0 and s['bar'] == 0 and abs(s['panel'] - s['app']) <= 1, s
    r = fr.evaluate("() => { const f = document.getElementById('kb-probe').getBoundingClientRect(), p = document.getElementById('panel').getBoundingClientRect(); return [f.top, f.bottom, p.top, p.bottom]; }")
    assert r[0] >= r[2] - 1 and r[1] <= r[3] + 1, r
    fr.evaluate('() => document.activeElement.blur()')
    resize(pg, fr, *PHONE)
    assert_panel_only(fr, 'route')
    go(fr, 'map')
    same(fr, v0, 'after the keyboard on a panel field')
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_keyboard_on_the_map_search_keeps_the_map_and_gives_it_back(browser):
    pg, fr = rp(browser, *PHONE)
    v0 = aim(fr)
    fr.locator('.rp-search-btn').click()
    attendre(fr, "document.activeElement.id === 'sr-in'", 'le champ de recherche')
    pg.set_viewport_size({'width': 390, 'height': 500})
    attendre_fenetre(pg, 390, 500)
    attendre(fr, "document.documentElement.classList.contains('ui-kb')", 'le clavier ouvert')
    attendre_images(fr, 4)
    s = state(fr)
    assert s['tab'] == 'map' and s['panel'] == 0 and s['bar'] == 0 and abs(s['map'] - s['app']) <= 1 and s['map'] > 300, s
    fr.evaluate('() => srClose()')
    resize(pg, fr, *PHONE)
    assert_map_only(fr)
    same(fr, v0, 'after the search', tol=1)
    assert pg.errs == []
    pg.context.close()


# ---------- the window crosses 720 px ----------
@needs_pw
def test_the_window_crossing_720_px_both_ways(browser):
    # a resize keeps the view to a whole pixel on each axis, as a turned tablet does
    pg, fr = rp(browser, 719, 800)
    v0 = aim(fr)
    resize(pg, fr, 720, 800)                           # no panel tab opened yet: Route
    s = state(fr)
    assert s['tab'] == 'route' and not s['mapTab'] and s['split'] == 44 and s['map'] > 0 and s['panel'] > 0, s
    same(fr, v0, 'wider', tol=1)
    v0 = fr.evaluate(VIEW)
    resize(pg, fr, 719, 800)
    assert_map_only(fr)
    same(fr, v0, 'narrower', tol=1)
    go(fr, 'nav')
    go(fr, 'map')
    resize(pg, fr, 720, 800)                           # from the map: the last panel tab
    assert state(fr)['tab'] == 'nav' and state(fr)['secs'] == ['nav']
    v1 = fr.evaluate(VIEW)
    resize(pg, fr, 719, 800)                           # from a wide window: the map
    assert_map_only(fr)
    same(fr, v1, 'narrower from nav', tol=1)
    go(fr, 'layers')
    v1 = fr.evaluate("() => ({ lat: SP.hold.c.lat, lng: SP.hold.c.lng, z: SP.hold.z })")
    resize(pg, fr, 720, 800)                           # from a panel tab: it stays, the map comes back above it
    s = state(fr)
    assert s['tab'] == 'layers' and s['map'] > 0 and s['split'] == 44, s
    same(fr, v1, 'wider from a panel tab', tol=1)
    resize(pg, fr, 1280, 800)
    assert not state(fr)['mapTab'] and state(fr)['bar'] == 0
    resize(pg, fr, 390, 844)
    assert_map_only(fr)
    assert pg.errs == []
    pg.context.close()


# ---------- nothing is written ----------
@needs_pw
def test_no_key_is_written(browser):
    pg, fr = rp(browser, *PHONE)
    aim(fr)
    before = fr.evaluate(STORE)
    assert 'rp_split_v1' not in before and 'rp_split_land_v1' not in before
    for tid in PANEL_TABS + ('map',):
        go(fr, tid)
    fr.locator('.rp-full-btn').click()
    fr.locator('.rp-full-btn').click()
    resize(pg, fr, 720, 800)
    resize(pg, fr, *PHONE)
    go(fr, 'route')
    go(fr, 'map')
    assert fr.evaluate(STORE) == before
    assert pg.errs == []
    pg.context.close()


# ---------- the profile pages have no tab bar: nothing changes for them ----------
@needs_pw
def test_a_profile_page_keeps_the_map_and_the_split_on_a_phone(browser, tmp_path):
    out = tmp_path / 'mission_map.html'
    r = subprocess.run([sys.executable, '-B', str(ROOT / 'build_route_planner.py'), '--profile', 'mission-map', '--out', str(out)], capture_output=True, text=True, cwd=str(tmp_path))
    assert r.returncode == 0, r.stderr[-600:]
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
    ctx.route('**/*', lambda route: route.continue_() if route.request.url.startswith(('file:', 'data:', 'blob:')) else route.abort())
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(out.as_uri())
    attendre(pg, "typeof mapCreated !== 'undefined' && mapCreated === true && document.body.dataset.activeTab === 'route'", 'la page de profil prête')
    attendre_images(pg, 3)
    h = pg.evaluate("() => ['.mapwrap', '#rp-split', '#panel'].map(s => document.querySelector(s).getBoundingClientRect().height)")
    assert h[0] > 200 and h[1] == 44 and h[2] > 100, h
    assert errs == []
    ctx.close()


# ---------- Recon Station on the common bar ----------
RS_BOXES = """() => { const R = s => { const e = document.querySelector(s); if (!e || !e.getClientRects().length) return null; const b = e.getBoundingClientRect(); return { top: b.top, bottom: b.bottom, h: b.height }; };
  const b = document.getElementById('tab-bar'); return { cls: b.className, bar: R('#tab-bar'), editor: R('#editor-panel'), tools: R('#rsd-bar'), hint: R('#rsd-hint'), sheet: R('#rsd-sheet'),
    tabs: [...b.querySelectorAll('[role=tab]')].map(t => [t.dataset.tab, t.getAttribute('aria-selected'), !!t.querySelector('.tab-ico svg')]) }; }"""


@needs_pw
@pytest.mark.parametrize('w,h', [PHONE, (915, 412)])
def test_recon_station_keeps_its_editor_and_its_drawing_tools_above_the_common_bar(browser, w, h):
    pg, _ = rp(browser, w, h)
    pg.evaluate("() => openModule('rs')")
    fr = attendre_outil(pg, 'rs')
    attendre(fr, 'typeof SOURCE_READY !== "undefined" && SOURCE_READY === true', 'la photo d\'exemple chargée')
    s = fr.evaluate(RS_BOXES)
    assert s['cls'] == 'ui-tabbar' and s['bar']['h'] == 68 and s['tabs'] == [['editor', 'true', True], ['preview', 'false', True]], s
    assert s['editor']['bottom'] <= s['bar']['top'] + 0.5, s
    fr.locator('#tab-preview').click()
    attendre(fr, "!!document.getElementById('rsd-bar').getClientRects().length", 'la barre de dessin')
    fr.locator('#rsd-bar .dr-tool').nth(1).click()
    fr.locator('#rsd-hint .mq-props').click()
    attendre(fr, "!!document.getElementById('rsd-sheet').getClientRects().length", 'la fiche ouverte')
    attendre_images(fr, 4)
    s = fr.evaluate(RS_BOXES)
    assert s['tabs'] == [['editor', 'false', True], ['preview', 'true', True]], s
    assert s['tools']['bottom'] <= s['bar']['top'] - 8 and s['hint']['bottom'] <= s['tools']['top'] + 0.5 and s['sheet']['bottom'] <= s['hint']['top'] + 0.5, s
    assert pg.errs == []
    pg.context.close()
