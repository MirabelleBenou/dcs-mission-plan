"""Le chapitre « Carte », lot ③ du Route Planner (autres vols, légende, commandes de carte), joué sur le shell construit :
K6 une lettre, une couleur et un motif par route (sur la carte, au panneau, au Flight Configurator), la légende qui est le filtre, K15 ni « + » ni « − » et les sources sous un « i ».
Aucun réseau (le banc de test_rp_menaces) ; deux fenêtres au plus : 1 280 × 800 à la souris, 390 × 844 au doigt. Les contrôles passent par le DOM, jamais par une capture."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
from test_rp_menaces import browser, needs_pw, open_rp, setup, sym  # noqa: E402,F401
import banc_stockage  # noqa: E402
from banc_attente import attendre, attendre_images, attendre_outil, attendre_rp, attendre_shell, attendre_toast_parti, poser_mode  # noqa: E402

INK = 'rgb(26, 26, 26)'
COLS = ['#7f5000', '#1f6b45', '#7a2f5a', '#4f5a10', '#5a4632', '#2f5f5f', '#9a3d00', '#6b2f8f']
DASH = ['9 5', '12 4 2.5 4', '2.5 4.5', '20 6', '8 3 8 9', '10 4 2.5 4 2.5 4', '5 4', '16 4 2.5 4 2.5 4']


def rgb(h):
    return 'rgb(%d, %d, %d)' % (int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16))


ADD = """(n) => { const p0 = RSET.routes[0].points[0];
  for (let k = 0; k < n; k++) {
    const i = RSET.routes.length;
    addRoute();
    S.name = 'Route ' + 'ABCDEFGHIJKL'[i]; persistState();
    addPoint(p0.lat + 0.05 + 0.025 * (i % 5), p0.lon - 0.12 + 0.03 * i);
    addPoint(p0.lat + 0.12 + 0.025 * (i % 5), p0.lon - 0.02 + 0.03 * i);
  }
  activateRoute(0); renderAll(); return RSET.routes.length; }"""
OTHERS = """() => [...document.querySelectorAll('#map path.rp-other')].map(p => [p.getAttribute('stroke'), p.getAttribute('stroke-dasharray')])"""
LETTERS = """() => [...document.querySelectorAll('#map .rp-letter')].map(e => [e.textContent, getComputedStyle(e).backgroundColor])"""
LEG = """() => { const e = document.querySelector('#map .rp-leg'); if (!e) return null; const r = e.getBoundingClientRect(), m = __RP.map.getContainer().getBoundingClientRect();
  return { hidden: e.hidden || getComputedStyle(e).display === 'none', folded: !!e.querySelector('.rp-leg-tab'), rows: [...e.querySelectorAll('.rp-leg-row')].map(w => { const i = w.querySelector('input');
      return { name: w.querySelector('.rp-leg-nm').textContent, letter: w.querySelector('.tbm-chip').textContent, checked: i.checked, disabled: i.disabled, h: w.getBoundingClientRect().height, act: !!w.querySelector('.rp-leg-act'),
        sw: w.querySelector('svg').getBoundingClientRect().width }; }),
    rect: [r.left - m.left, r.top - m.top, m.right - r.right, m.bottom - r.bottom], title: (e.querySelector('.rp-leg-t') || {}).textContent, fold: (e.querySelector('.rp-leg-fold, .rp-leg-tab') || {}).getAttribute && e.querySelector('.rp-leg-fold, .rp-leg-tab').getAttribute('aria-expanded') }; }"""


CHIP_TXT = """(s) => { const lb = document.querySelector(s), c = lb.querySelector('.tbm-chip'), n = [...lb.childNodes].filter(x => x.nodeType === 3).pop() || lb.querySelector('.tbm-txt').firstChild;
  const r = document.createRange(); r.setStart(n, 0); r.setEnd(n, 1); const t = r.getBoundingClientRect(), q = c.getBoundingClientRect(), l = lb.getBoundingClientRect();
  return { gap: t.left - q.right, ring: q.left - 1 - l.left, dy: Math.abs((q.top + q.bottom) / 2 - (t.top + t.bottom) / 2), text: n.textContent.slice(0, 4) }; }"""


GRID_CLEAR = """() => { const m = __RP.map.getContainer().getBoundingClientRect(), l = document.querySelector('#map .rp-leg').getBoundingClientRect();
  return { grid: !!S.ui.grid, legL: l.left - m.left, legB: m.bottom - l.bottom, colR: 16 + 13, rowH: 20 }; }"""


def xy(fr, x, y):
    """Un point du conteneur de la carte, dans la fenêtre de la page."""
    b = fr.frame_element().bounding_box()
    m = fr.evaluate("(() => { const r = __RP.map.getContainer().getBoundingClientRect(); return [r.left, r.top]; })()")
    return b['x'] + m[0] + x, b['y'] + m[1] + y


def routes_n(fr):
    return fr.evaluate("RSET.routes.length")


@needs_pw
def test_k6_k15_a_letter_a_colour_and_a_pattern_per_route_the_legend_filter_no_plus_minus_and_the_i_at_1280(browser):
    pg, fr = open_rp(browser, 1280, 800, shell=True)
    attendre_images(fr, 2)
    # K6 : sur l'exemple, plus trois routes ajoutées
    assert routes_n(fr) == 1
    assert fr.evaluate(ADD, 3) == 4
    assert fr.evaluate("RSET.active") == 0
    marks = fr.evaluate("RSET.routes.map((r, i) => routeMark(i))")
    assert [m['letter'] for m in marks] == list('ABCD') and [m['color'] for m in marks] == COLS[:4] and [m['dash'] for m in marks] == DASH[:4]
    assert fr.evaluate(OTHERS) == [[COLS[k], DASH[k]] for k in (1, 2, 3)]                                   # les rangs 1 à 3
    assert fr.evaluate("linePair[1].options.color") == '#1a1a1a'                                            # ma route garde son encre
    assert fr.evaluate("document.querySelectorAll('#map path.rp-other-halo').length") == 3
    assert fr.evaluate("document.querySelectorAll('#map .rp-other-pt, #map path.rp-other-pt').length") == 6   # deux points par route
    lt = dict(fr.evaluate(LETTERS))
    assert lt == {'A': INK, 'B': rgb(COLS[1]), 'C': rgb(COLS[2]), 'D': rgb(COLS[3])}, lt
    assert fr.evaluate("document.querySelectorAll('#map .leaflet-letters-pane .rp-letter').length") == 4
    box = fr.evaluate("(() => { const e = document.querySelector('#map .rp-letter'); const r = e.getBoundingClientRect(); return [r.width, r.height, getComputedStyle(e).borderTopWidth]; })()")
    assert box == [20, 20, '2px'], box
    # la distance du carré au premier point : 17 px pour une autre route, 30 px pour la mienne
    d = fr.evaluate("""() => { const m = __RP.map, c = m.getContainer().getBoundingClientRect(), out = {};
      [...document.querySelectorAll('#map .rp-letter')].forEach(e => { const k = e.textContent.charCodeAt(0) - 65, p = m.latLngToContainerPoint([RSET.routes[k].points[0].lat, RSET.routes[k].points[0].lon]), r = e.getBoundingClientRect();
        out[e.textContent] = Math.hypot(r.left + r.width / 2 - c.left - p.x, r.top + r.height / 2 - c.top - p.y); });
      return out; }""")
    assert abs(d['A'] - 30) <= 1.5 and all(abs(d[k] - 17) <= 1.5 for k in 'BCD'), d
    z0 = fr.evaluate("__RP.map.getZoom()")
    fr.evaluate("__RP.map.setZoom(%d, { animate: false })" % (z0 - 1))
    d = fr.evaluate("""() => { const m = __RP.map, c = m.getContainer().getBoundingClientRect(), e = [...document.querySelectorAll('#map .rp-letter')].find(x => x.textContent === 'B'), p = m.latLngToContainerPoint([RSET.routes[1].points[0].lat, RSET.routes[1].points[0].lon]), r = e.getBoundingClientRect();
      return Math.hypot(r.left + r.width / 2 - c.left - p.x, r.top + r.height / 2 - c.top - p.y); }""")
    assert abs(d - 17) <= 1.5, d                                                                              # à tout zoom
    fr.evaluate("__RP.map.setZoom(%d, { animate: false })" % z0)
    # rendre active la route B : A prend l'ocre et son motif, B l'encre
    fr.evaluate("activateRoute(1)")
    assert fr.evaluate(OTHERS) == [[COLS[k], DASH[k]] for k in (0, 2, 3)]
    assert fr.evaluate("linePair[1].options.color") == '#1a1a1a'
    lt = dict(fr.evaluate(LETTERS))
    assert lt == {'A': rgb(COLS[0]), 'B': INK, 'C': rgb(COLS[2]), 'D': rgb(COLS[3])}, lt
    fr.evaluate("activateRoute(0)")

    # le panneau : le bouton de la liste et chaque option ouverte portent le carré de la bonne lettre et de la bonne couleur
    btn = "[aria-controls='tbm-list-route-list']"
    assert fr.evaluate("(s) => { const c = document.querySelector(s + ' .tbm-chip'); return c ? [c.textContent, c.style.background, getComputedStyle(c).width] : null; }", btn) == ['A', 'rgb(26, 26, 26)', '18px']
    assert fr.evaluate("(s) => document.querySelector(s + ' .tbm-lbl').textContent", btn).endswith('1 · ' + fr.evaluate("RSET.routes[0].name"))
    cb = fr.evaluate(CHIP_TXT, btn + ' .tbm-lbl')
    assert cb['text'] == '1 · ' and 7 <= cb['gap'] <= 9.5 and cb['ring'] >= -0.01 and cb['dy'] <= 3, cb          # le carré ne recouvre pas « 1 · », anneau compris dans le libellé
    fr.evaluate("(s) => { const l = document.querySelector(s + ' .tbm-lbl'); l.style.maxWidth = '120px'; }", btn)       # un nom long se coupe par « … », après le carré
    assert fr.evaluate("(s) => { const l = document.querySelector(s + ' .tbm-lbl'); return [l.scrollWidth > l.clientWidth, getComputedStyle(l).textOverflow]; }", btn) == [True, 'ellipsis']
    fr.evaluate("(s) => { document.querySelector(s + ' .tbm-lbl').style.maxWidth = ''; }", btn)
    fr.evaluate("(s) => document.querySelector(s).click()", btn)
    attendre(fr, "!!document.querySelector('#tbm-list-route-list .tbm-opt')", 'la liste des routes ouverte')
    opts = fr.evaluate("[...document.querySelectorAll('#tbm-list-route-list .tbm-opt')].map(o => { const c = o.querySelector('.tbm-chip'); return [c.textContent, c.style.background, o.querySelector('.tbm-txt').textContent.slice(0, 4)]; })")
    assert [o[0] for o in opts] == list('ABCD') and [o[1] for o in opts] == ['rgb(26, 26, 26)'] + [rgb(COLS[k]) for k in (1, 2, 3)], opts
    co = fr.evaluate(CHIP_TXT, '#tbm-list-route-list .tbm-opt')
    assert 7 <= co['gap'] <= 9.5 and co['ring'] >= -0.01 and co['dy'] <= 3, co
    assert [o[2] for o in opts] == ['1 · ', '2 · ', '3 · ', '4 · '], opts                                   # le « 1 · » reste
    pg.keyboard.press('Escape')
    attendre(fr, "!document.querySelector('#tbm-list-route-list .tbm-opt')", 'la liste fermée')

    # la légende : quatre lignes dans l'ordre, cases cochées, celle de ma route inactive
    lg = fr.evaluate(LEG)
    assert lg and lg['hidden'] is False and lg['folded'] is False and lg['title'] == 'Routes', lg
    assert [r['letter'] for r in lg['rows']] == list('ABCD') and [r['name'] for r in lg['rows']] == ['Route %s' % c if k else fr.evaluate("RSET.routes[0].name") for k, c in enumerate('ABCD')]
    assert [r['checked'] for r in lg['rows']] == [True] * 4 and [r['disabled'] for r in lg['rows']] == [True, False, False, False] and [r['act'] for r in lg['rows']] == [True, False, False, False]
    assert all(r['h'] >= 28 and r['sw'] == 34 for r in lg['rows']), lg
    assert lg['rect'][0] <= 40 and lg['rect'][3] <= 40, lg['rect']                                           # en bas à gauche
    assert fr.evaluate("document.querySelector('.rp-leg input[disabled]').title") == 'Montrer %s sur la carte' % fr.evaluate("RSET.routes[0].name")
    # décocher C retire son trait, ses points et son carré
    fr.locator('.rp-leg-row:nth-of-type(3) input').uncheck()
    assert fr.evaluate(OTHERS) == [[COLS[1], DASH[1]], [COLS[3], DASH[3]]]
    assert fr.evaluate("document.querySelectorAll('#map .rp-other-pt').length") == 4
    assert sorted(dict(fr.evaluate(LETTERS)).keys()) == ['A', 'B', 'D']
    assert fr.evaluate("document.querySelectorAll('#map .rp-other-hit').length") == 0                           # en mode Lire : pas de zone de toucher
    poser_mode(fr, 'wp')
    assert fr.evaluate("document.querySelectorAll('#map path.rp-other-hit').length") == 2
    poser_mode(fr, 'read')
    assert fr.evaluate("JSON.stringify([...LEG.off])") == json.dumps([fr.evaluate("RSET.routes[2].rid")])
    assert 'off' not in json.loads(fr.evaluate("localStorage.getItem('rp_display_v1')") or '{}')                   # l'ensemble n'est jamais enregistré
    # une route décochée qui devient active sort de l'ensemble
    fr.evaluate("activateRoute(2)")
    assert fr.evaluate("[LEG.off.size, document.querySelector('.rp-leg input[data-rid=\"' + RSET.routes[2].rid + '\"]').checked, document.querySelector('.rp-leg input[data-rid=\"' + RSET.routes[2].rid + '\"]').disabled]") == [0, True, True]
    fr.evaluate("activateRoute(0)")
    fr.locator('.rp-leg-row:nth-of-type(3) input').uncheck()
    fr.locator('.rp-leg-row:nth-of-type(3) input').check()
    assert fr.evaluate(OTHERS) == [[COLS[k], DASH[k]] for k in (1, 2, 3)]
    # Routes sur « Sélectionnée » : légende cachée, ma lettre seule ; sur « Aucune » : aucun carré
    fr.evaluate("dspSetRoutes('active')")
    assert fr.evaluate(LEG)['hidden'] is True and fr.evaluate(OTHERS) == [] and [x[0] for x in fr.evaluate(LETTERS)] == ['A']
    fr.evaluate("dspSetRoutes('none')")
    assert fr.evaluate(LEG)['hidden'] is True and fr.evaluate(LETTERS) == []
    fr.evaluate("dspSetRoutes('all')")
    assert fr.evaluate(LEG)['hidden'] is False and len(fr.evaluate(LETTERS)) == 4
    # les carrés sont des obstacles des étiquettes
    assert fr.evaluate("twObstacles().filter(o => o.kind === 'letter').length") == 4
    # replier : repliée, gardée en rp_display_v1 (jamais le Set), et au rechargement
    fr.locator('.rp-leg-fold').click()
    lg = fr.evaluate(LEG)
    assert lg['folded'] is True and lg['fold'] == 'false' and fr.evaluate("DISP.legFold") is True
    assert json.loads(fr.evaluate("localStorage.getItem('rp_display_v1')"))['legFold'] is True
    assert fr.evaluate("[...document.querySelectorAll('.rp-leg-sq')].map(e => e.style.background)") == [INK] + [rgb(COLS[k]) for k in (1, 2, 3)]
    assert fr.evaluate("document.querySelector('.rp-leg-tab').getBoundingClientRect().height") == 44
    assert abs(fr.evaluate("document.querySelector('#map .rp-leg').getBoundingClientRect().height") - 44) <= 1       # repliée : 44 px, rien d'autre
    gr = fr.evaluate(GRID_CLEAR)
    assert gr['grid'] is True and gr['legL'] >= gr['colR'] + 5 and gr['legB'] >= gr['rowH'] + 5, gr       # la grille affichée : la légende ne recouvre aucun chiffre
    fr.evaluate("S.ui.grid = false; drawGrid()")
    gr = fr.evaluate(GRID_CLEAR)
    assert gr['grid'] is False and abs(gr['legL'] - 10) <= 1 and abs(gr['legB'] - 10) <= 1, gr          # grille cachée : à 10 px des bords comme avant
    fr.evaluate("S.ui.grid = true; drawGrid()")
    banc_stockage.reopen(pg, attendre_shell, outil='rp')
    pg.evaluate("openModule('rp')")
    fr = attendre_rp(pg)
    attendre(fr, "!!document.querySelector('#map .rp-leg .rp-leg-tab')", 'la légende repliée au rechargement', lu="document.querySelector('#map .rp-leg') && document.querySelector('#map .rp-leg').innerHTML.slice(0, 80)")
    fr.locator('.rp-leg-tab').click()
    lg = fr.evaluate(LEG)
    assert lg['folded'] is False and len(lg['rows']) == 4 and fr.evaluate("DISP.legFold") is False

    # la légende monte au-dessus du cartouche des menaces (8 px d'écart)
    setup(fr, [sym(0, 'sa-8')])
    g = fr.evaluate("""() => { const t = document.getElementById('rp-thr'), l = document.querySelector('.rp-leg').getBoundingClientRect(), r = t.getBoundingClientRect();
      return { pill: t.classList.contains('thr-pill'), hidden: t.hidden, gap: r.top - l.bottom, ls: l.left - r.left }; }""")
    assert g['pill'] is False and g['hidden'] is False and 7 <= g['gap'] <= 9, g
    fr.evaluate("DISP.threats = false; thrSync();")
    attendre(fr, "document.getElementById('rp-thr').hidden === true", 'le cartouche caché')
    attendre(fr, "LEG.el.style.marginBottom === '26px'", 'la légende redescendue sans le cartouche', lu='LEG.el.style.marginBottom')
    assert abs(fr.evaluate(LEG)['rect'][3] - 26) <= 1       # la grille est affichée : au-dessus de la rangée des chiffres

    # douze routes : la lettre L existe, la route I a la couleur et le motif de A
    fr.evaluate("DISP.threats = true; saveDisplay(); thrSync();")
    assert fr.evaluate(ADD, 8) == 12
    assert 'L' in [x[0] for x in fr.evaluate(LETTERS)] and len(fr.evaluate(LETTERS)) == 12
    mk = fr.evaluate("[routeMark(8), routeMark(0), routeMark(11)]")
    assert mk[0]['color'] == mk[1]['color'] == COLS[0] and mk[0]['dash'] == mk[1]['dash'] == DASH[0] and mk[0]['letter'] == 'I' and mk[2]['letter'] == 'L'
    assert dict(fr.evaluate(LETTERS))['I'] == rgb(COLS[0])
    assert fr.evaluate("(arg) => [...document.querySelectorAll('#map path.rp-other')].filter(p => p.getAttribute('stroke') === arg[0] && p.getAttribute('stroke-dasharray') === arg[1]).length", [COLS[0], DASH[0]]) == 1
    rows = fr.evaluate(LEG)['rows']
    assert len(rows) == 12 and rows[8]['letter'] == 'I'
    # le panneau de la légende ne dépasse pas la carte moins la colonne du haut à gauche moins 16 px
    mh = fr.evaluate("""() => { const m = __RP.map.getContainer().getBoundingClientRect(), l = document.querySelector('.rp-leg').getBoundingClientRect(), f = document.querySelector('.rp-full').getBoundingClientRect();
      return [l.height <= m.height - (f.bottom - m.top) - 16 + 0.5, l.top >= f.bottom + 16 - 0.5 - 1]; }""")
    assert mh[0] is True, mh
    fr.evaluate("""() => { RSET.routes.splice(4); RSET.active = 0; S.name = RSET.routes[0].name; S.points = RSET.routes[0].points; persistState(); renderAll(); }""")
    assert routes_n(fr) == 4

    # K15 : ni « + » ni « − » ; la loupe en tête de la colonne, puis le plein écran
    assert fr.evaluate("document.querySelectorAll('.leaflet-control-zoom, .leaflet-control-zoom-in, .leaflet-control-zoom-out').length") == 0
    assert fr.evaluate("[...document.querySelectorAll('.leaflet-top.leaflet-left > .leaflet-control')].map(e => e.className.replace('leaflet-control', '').replace('leaflet-bar', '').trim())") == ['rp-search', 'rp-full']
    assert fr.evaluate("__RP.map.options.zoomControl") is False
    # la touche « + » sur la carte focalisée zoome d'un cran
    z0 = fr.evaluate("__RP.map.getZoom()")
    fr.evaluate("__RP.map.getContainer().focus()")
    pg.keyboard.press('+')
    attendre(fr, "__RP.map.getZoom() === arg", 'un cran de plus à la touche « + »', lu='__RP.map.getZoom()', arg=z0 + 1)
    pg.keyboard.press('-')
    attendre(fr, "__RP.map.getZoom() === arg", 'un cran de moins à la touche « − »', lu='__RP.map.getZoom()', arg=z0)
    # un double clic zoome en mode Lire, pas en mode Point (il pose)
    poser_mode(fr, 'read')
    assert fr.evaluate("__RP.map.doubleClickZoom.enabled()") is True
    x, y = xy(fr, 300, 160)
    pg.mouse.dblclick(x, y)
    attendre(fr, "__RP.map.getZoom() === arg", 'le double clic zoome en mode Lire', lu='__RP.map.getZoom()', arg=z0 + 1)
    fr.evaluate("__RP.map.setZoom(%d, { animate: false })" % z0)
    poser_mode(fr, 'wp')
    assert fr.evaluate("__RP.map.doubleClickZoom.enabled()") is False
    n0 = fr.evaluate("S.points.length")
    pg.mouse.dblclick(x, y)
    attendre(fr, "S.points.length > arg", 'un double clic pose un point en mode Point', lu='S.points.length', arg=n0)
    assert fr.evaluate("__RP.map.getZoom()") == z0                                                               # et ne zoome pas
    poser_mode(fr, 'read')

    # les sources sous un « i » : crédits cachés au départ, « i » en bas à droite
    at = "document.querySelector('#map .leaflet-control-attribution')"
    i0 = fr.evaluate("""(() => { const b = document.querySelector('#map .rp-info'), r = b.getBoundingClientRect(), m = __RP.map.getContainer().getBoundingClientRect();
      return { w: r.width, h: r.height, right: m.right - r.right, bottom: m.bottom - r.bottom, exp: b.getAttribute('aria-expanded'), ctl: b.getAttribute('aria-controls'), title: b.title, label: b.getAttribute('aria-label'), text: b.textContent,
        radius: getComputedStyle(b).borderTopLeftRadius, shown: getComputedStyle(document.querySelector('#map .leaflet-control-attribution')).display }; })()""")
    assert i0['w'] == 28 and i0['h'] == 28 and i0['exp'] == 'false' and i0['shown'] == 'none' and i0['text'] == 'i' and i0['title'] == i0['label'] == 'Sources et crédits' and i0['ctl'], i0
    assert 0 <= i0['right'] <= 20 and 0 <= i0['bottom'] <= 20, i0
    assert fr.evaluate("(id) => document.getElementById(id) === " + at, i0['ctl']) is True
    txt = fr.evaluate(at + '.textContent')
    assert 'Leaflet' in txt and len(txt) > 20
    fr.locator('#map .rp-info').click()
    assert fr.evaluate("[document.querySelector('#map .rp-info').getAttribute('aria-expanded'), getComputedStyle(" + at + ").display, __RP.map.getContainer().classList.contains('rp-attr-open')]") == ['true', 'block', True]
    assert fr.evaluate(at + '.textContent') == txt
    pg.keyboard.press('Escape')
    assert fr.evaluate("[document.querySelector('#map .rp-info').getAttribute('aria-expanded'), getComputedStyle(" + at + ").display]") == ['false', 'none']
    fr.locator('#map .rp-info').click()
    x, y = xy(fr, 300, 200)
    pg.mouse.click(x, y)                                                                                         # un clic sur la carte ferme
    assert fr.evaluate("document.querySelector('#map .rp-info').getAttribute('aria-expanded')") == 'false'
    assert fr.evaluate(at + '.textContent') == txt
    # la langue change sans recharger
    fr.evaluate("setLang('en')")
    assert fr.evaluate("[document.querySelector('#map .rp-info').title, document.querySelector('#map .rp-leg .rp-leg-fold, #map .rp-leg .rp-leg-tab').getAttribute('aria-label')]") == ['Sources and credits', 'Fold the legend']
    assert fr.evaluate("document.querySelector('.rp-leg input:not([disabled])').title").endswith('on the map') and fr.evaluate("document.querySelector('.rp-leg-act').textContent") == '· active'
    fr.evaluate("setLang('fr')")

    # le Flight Configurator : les cartes de route portent le carré (la lettre et la couleur de la palette)
    pg.evaluate("openModule('fc')")
    fc = attendre_outil(pg, 'fc', delai=60000)
    attendre(fc, "typeof routeBlockHtml === 'function' && S.flights.length > 0", 'le Flight Configurator prêt', delai=60000)
    fc.evaluate("() => { UI.rtChoose = S.flights[S.sel.f].fcId; renderAll(); }")
    attendre(fc, "document.querySelectorAll('.rt-card .rt-chip').length >= 3", 'les cartes de route', lu="document.querySelectorAll('.rt-card').length", delai=30000)
    chips = fc.evaluate("[...document.querySelectorAll('.rt-card .rt-chip')].map(c => [c.textContent, getComputedStyle(c).backgroundColor, getComputedStyle(c).width, c.closest('.rt-card').querySelector('.rt-cn').textContent])")
    byl = {c[0]: c for c in chips}
    assert sorted(byl) == ['A', 'B', 'C', 'D'] and all(byl[l][1] == rgb(COLS[k]) and byl[l][2] == '18px' for k, l in enumerate('ABCD')), chips
    assert byl['B'][3].endswith('Route B') and byl['C'][3].endswith('Route C'), chips
    assert fc.evaluate("document.querySelectorAll('.rt-card .rt-sketch .rt-chip, .rt-mini .rt-chip').length") == 0
    assert pg.errs == []
    pg.context.close()


@needs_pw
def test_the_legend_and_the_i_with_a_finger_at_390(browser):
    pg, fr = open_rp(browser, 390, 844, shell=True)
    attendre_images(fr, 2)
    assert fr.evaluate(ADD, 3) == 4
    attendre(fr, "!!document.querySelector('#map .rp-leg .rp-leg-tab')", 'la légende repliée sur une carte étroite', lu="document.querySelector('#map .rp-leg') && document.querySelector('#map .rp-leg').innerHTML.slice(0, 60)")
    assert fr.evaluate("__RP.map.getSize().x") < 500
    lg = fr.evaluate(LEG)
    assert lg['hidden'] is False and lg['folded'] is True and fr.evaluate("DISP.legFold") is False       # repliée sans rien écrire
    assert fr.evaluate("document.querySelector('.rp-leg-tab').getBoundingClientRect().height") == 44
    assert fr.evaluate("document.querySelectorAll('.rp-leg-sq').length") == 4
    # un toucher l'ouvre (pour la séance) ; chaque ligne répond sur 44 px
    attendre_toast_parti(pg, fr)       # la carte a toute la hauteur : le toast du shell passe sur la légende repliée tant qu'il est affiché
    box = fr.evaluate("(() => { const r = document.querySelector('.rp-leg-tab').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
    off = pg.evaluate("(() => { const f = document.getElementById('iframe-rp').getBoundingClientRect(); return [f.left, f.top]; })()")
    pg.touchscreen.tap(off[0] + box[0], off[1] + box[1])
    attendre(fr, "!!document.querySelector('#map .rp-leg .rp-leg-fold')", 'la légende ouverte au toucher')
    lg = fr.evaluate(LEG)
    assert lg['folded'] is False and len(lg['rows']) == 4 and all(r['h'] >= 44 for r in lg['rows']), lg
    assert fr.evaluate("DISP.legFold") is False and json.loads(fr.evaluate("localStorage.getItem('rp_display_v1')") or '{}').get('legFold') is not True
    assert fr.evaluate("document.querySelector('.rp-leg-fold').getBoundingClientRect().width") == 44
    row = fr.evaluate("(() => { const r = document.querySelectorAll('.rp-leg-row')[2].getBoundingClientRect(); return [r.left + 20, r.top + r.height / 2]; })()")
    pg.touchscreen.tap(off[0] + row[0], off[1] + row[1])
    attendre(fr, "LEG.off.size === 1", 'une case répond au toucher', lu='[...LEG.off]')
    assert fr.evaluate(OTHERS) == [[COLS[1], DASH[1]], [COLS[3], DASH[3]]]
    # la hauteur : la légende ne passe pas sous la colonne du haut à gauche
    mh = fr.evaluate("(() => { const m = __RP.map.getContainer().getBoundingClientRect(), l = document.querySelector('.rp-leg').getBoundingClientRect(), f = document.querySelector('.rp-full').getBoundingClientRect(); return l.top >= f.bottom + 16 - 1; })()")
    assert mh is True
    # le « i » : 28 px visibles, 44 px de zone de toucher
    hit = fr.evaluate("""() => { const b = document.querySelector('#map .rp-info'), r = b.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2, out = [];
      [[-21, -21], [21, 21], [-21, 21], [21, -21], [0, 0]].forEach(d => { const e = document.elementFromPoint(cx + d[0], cy + d[1]); out.push(e === b); });
      const far = document.elementFromPoint(cx + 27, cy); return { w: r.width, out: out, far: far === b }; }""")
    assert hit['w'] == 28 and hit['out'] == [True] * 5 and hit['far'] is False, hit
    ix = fr.evaluate("(() => { const r = document.querySelector('#map .rp-info').getBoundingClientRect(); return [r.left + 14, r.top - 15]; })()")
    pg.touchscreen.tap(off[0] + ix[0], off[1] + ix[1])                                                         # sur la zone de toucher, au-dessus du rond
    attendre(fr, "document.querySelector('#map .rp-info').getAttribute('aria-expanded') === 'true'", 'les crédits ouverts au toucher')
    assert fr.evaluate("getComputedStyle(document.querySelector('#map .leaflet-control-attribution')).display") == 'block'
    assert fr.evaluate("document.querySelectorAll('.leaflet-control-zoom').length") == 0
    # la loupe et les modes à 44 px comme avant
    assert fr.evaluate("[document.querySelector('.rp-search-btn'), document.querySelector('.rp-full-btn')].map(e => [e.getBoundingClientRect().width, e.getBoundingClientRect().height])") == [[44, 44], [44, 44]]
    assert pg.errs == []
    pg.context.close()
